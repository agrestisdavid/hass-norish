"""Batched Norish polling, incremental recipe sync and checked mutations.

Respect the server's 429 Retry-After delay and retain the legacy 401 cooldown.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import urllib.parse
import uuid
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Any, NoReturn

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from yarl import URL

from .const import (
    CONF_POLL_INTERVAL,
    DEFAULT_POLL_INTERVAL,
    RATE_LIMIT_COOLDOWN_SECONDS,
)
from .imports import RecipeImports
from .recipes import Ingredient, Recipe, prepare_recipe, revision

_LOGGER = logging.getLogger(__name__)

MAX_RETRIES = 3
RETRY_DELAY_BASE = 2
IMAGE_CACHE_DIR = "www/norish_images"

# How often to re-fetch the store list (it basically never changes).
STORE_REFRESH_HOURS = 24

# How many consecutive 401 responses before we give up and ask the user to
# re-authenticate.  A single transient 401 is treated as a temporary failure
# (UpdateFailed) so HA retries on the next poll interval instead of stopping
# all polling immediately.
MAX_AUTH_FAILURES = 3

# Exponential reconnect backoff: seconds to wait after consecutive failures.
# Index 0 → 1st failure, index 1 → 2nd failure, last entry used for all
# subsequent failures until MAX_AUTH_FAILURES is reached.
RECONNECT_BACKOFF_SECONDS: list[int] = [60, 300, 600]


class NorishCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator for the Norish API with API key authentication."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        base_url: str,
        api_key: str,
        *,
        norish_email: str = "",
        norish_password: str = "",
    ) -> None:
        """Initialize the coordinator."""
        poll_interval: int = entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
        _LOGGER.debug("Norish: poll interval set to %d seconds", poll_interval)

        super().__init__(
            hass,
            _LOGGER,
            name="Norish API",
            update_interval=timedelta(seconds=poll_interval),
            config_entry=entry,
        )
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._norish_email = norish_email
        self._norish_password = norish_password
        # Guard: only one renewal attempt at a time
        self._renewal_in_progress: bool = False
        self.store_map: dict[str, str] = {}
        self._last_successful_update: date | None = None
        self._image_cache_path = os.path.join(
            hass.config.config_dir, IMAGE_CACHE_DIR
        )

        # --- Caches to avoid redundant API calls ---
        # Store cache: fetch once, refresh every STORE_REFRESH_HOURS
        self._cached_stores: dict[str, str] = {}
        self._stores_last_fetched: datetime | None = None

        # Separate from HA state: only the card sees the full ingredient lists.
        self.recipes: dict[str, Recipe] = {}
        self.imports = RecipeImports(self)
        self._catalog_lock = asyncio.Lock()
        # An empty dict alone cannot distinguish startup, failure and a confirmed
        # empty catalog. If we have any cached recipes they remain usable.
        self._empty_recipe_status = "loading"
        # Pending downloads survive a timeout/429 without fetching details again.
        self._pending_images: set[str] = set()

        # Consecutive 401 counter.  Resets to 0 on any successful request.
        # ConfigEntryAuthFailed is only raised once this reaches MAX_AUTH_FAILURES.
        self._consecutive_auth_failures: int = 0

        # Reconnect backoff: counts any type of failure across update cycles.
        # Resets to 0 on the first successful _async_update_data call.
        self._consecutive_failures: int = 0
        # Remember the user-configured interval so we can restore it after backoff.
        self._normal_update_interval = timedelta(seconds=poll_interval)

        # A server-requested pause must not count as a failed 401 recheck.
        self._cooldown_until: datetime | None = None
        self._cooldown_used: bool = False
        # Set while refreshing right after a user action (see mutations).
        self._force_refresh: bool = False
        self._planning: set[tuple[str, str, str]] = set()

    @property
    def recipe_status(self) -> str:
        """Return the card's loading state without exposing it through HA entities."""
        return "ready" if self.recipes else self._empty_recipe_status

    def _get_headers(self) -> dict[str, str]:
        """Return headers for authenticated API requests."""
        return {
            "x-api-key": self._api_key,
            "User-Agent": "HomeAssistant/Norish",
            "Accept": "application/json",
        }

    async def async_validate_key(self) -> bool | None:
        """Perform a direct API-key validation request.

        Returns:
            True  – key is valid (200 response)
            False – key is invalid/expired (401 response)
            None  – network/server error (cannot determine key status)
        """
        url = (
            f"{self.base_url}/api/trpc/groceries.list"
            "?batch=1&input=%7B%220%22%3A%7B%22json%22%3Anull%7D%7D"
        )
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                url,
                headers=self._get_headers(),
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                self.check_rate_limit(resp)
                return None if resp.status >= 500 else resp.status != 401
        except (TimeoutError, aiohttp.ClientError):
            return None

    def _apply_reconnect_backoff(self) -> None:
        """Adjust update_interval based on consecutive failure count.

        Called after every _async_update_data completion (success or failure).
        On success (failures == 0) the normal interval is restored.
        On failure the interval is increased exponentially so HA waits longer
        before the next retry, reducing wasted API requests against a dead key.
        A server delay can extend the backoff, never shorten it.
        """
        idx = min(max(self._consecutive_failures - 1, 0), len(RECONNECT_BACKOFF_SECONDS) - 1)
        backoff = RECONNECT_BACKOFF_SECONDS[idx]
        if self._cooldown_active():
            remaining = self._cooldown_until - dt_util.utcnow()  # type: ignore[operator]
            self.update_interval = max(remaining, timedelta(seconds=backoff))
            return

        if self._consecutive_failures <= 0:
            if self.update_interval != self._normal_update_interval:
                _LOGGER.info(
                    "Norish: connection restored – resuming normal poll interval (%ds)",
                    int(self._normal_update_interval.total_seconds()),
                )
            self.update_interval = self._normal_update_interval
            return

        new_interval = timedelta(seconds=backoff)
        if self.update_interval != new_interval:
            _LOGGER.warning(
                "Norish: failure #%d – slowing down reconnect, next attempt in %ds",
                self._consecutive_failures,
                backoff,
            )
        self.update_interval = new_interval

    async def _async_renew_api_key(self) -> bool:
        """Silently renew the Norish API key using stored credentials.

        Returns True on success (self._api_key updated, config entry persisted),
        False if renewal is not possible or fails.

        Flow:
          1. POST /api/auth/sign-in/email  → session token
          2. POST /api/auth/api-key/create → new API key
          3. hass.config_entries.async_update_entry → persisted
        """
        if self._renewal_in_progress:
            _LOGGER.debug("Norish: API key renewal already in progress, skipping")
            return False

        if not self._norish_email or not self._norish_password:
            _LOGGER.debug(
                "Norish: no Norish credentials stored – skipping auto-renewal. "
                "Enter email + password in the integration settings to enable this."
            )
            return False

        self._renewal_in_progress = True
        try:
            session = async_get_clientsession(self.hass)
            timeout = aiohttp.ClientTimeout(total=30)

            # --- Step 1: sign in and get a session token ---
            # Better Auth supports both email-based and username-based login.
            # Detect which one to use by checking for "@" in the credential.
            credential = self._norish_email  # may be an e-mail or a plain username
            if "@" in credential:
                sign_in_url = f"{self.base_url}/api/auth/sign-in/email"
                sign_in_payload = {
                    "email": credential,
                    "password": self._norish_password,
                    "rememberMe": False,
                }
            else:
                sign_in_url = f"{self.base_url}/api/auth/sign-in/username"
                sign_in_payload = {
                    "username": credential,
                    "password": self._norish_password,
                    "rememberMe": False,
                }
            _LOGGER.info("Norish: attempting automatic API key renewal …")
            async with session.post(
                sign_in_url,
                json=sign_in_payload,
                timeout=timeout,
            ) as resp:
                if resp.status != 200:
                    _LOGGER.warning("Norish: sign-in failed (status %d)", resp.status)
                    return False
                sign_in_data: dict[str, Any] = await resp.json()

            # Better Auth returns the token either at top-level or under "token"
            token: str = (
                sign_in_data.get("token")
                or (sign_in_data.get("data") or {}).get("token", "")
            )
            if not token:
                _LOGGER.warning("Norish: sign-in response contained no token")
                return False

            # --- Step 2: create a new API key ---
            create_url = f"{self.base_url}/api/auth/api-key/create"
            async with session.post(
                create_url,
                json={"name": "HomeAssistant"},
                headers={"Authorization": f"Bearer {token}"},
                timeout=timeout,
            ) as resp:
                if resp.status != 200:
                    _LOGGER.warning(
                        "Norish: API key creation failed (status %d)", resp.status
                    )
                    return False
                key_data: dict[str, Any] = await resp.json()

            new_key: str = (
                key_data.get("key")
                or (key_data.get("data") or {}).get("key", "")
            )
            if not new_key:
                _LOGGER.warning("Norish: API key creation response contained no key")
                return False

            # --- Step 3: persist and apply the new key ---
            self._api_key = new_key
            self._consecutive_auth_failures = 0
            self._consecutive_failures = 0

            new_data = {
                **self.config_entry.data,
                CONF_API_KEY: new_key,
            }
            self.hass.config_entries.async_update_entry(
                self.config_entry, data=new_data
            )
            _LOGGER.info("Norish: API key renewed automatically ✓")
            return True

        except aiohttp.ClientError as err:
            _LOGGER.warning(
                "Norish: API key renewal network error: %s", type(err).__name__
            )
            return False
        except TimeoutError:
            _LOGGER.warning("Norish: API key renewal timed out")
            return False
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Norish: API key renewal failed unexpectedly: %s", type(err).__name__
            )
            return False
        finally:
            self._renewal_in_progress = False

    # ------------------------------------------------------------------
    # Rate-limit helpers
    # ------------------------------------------------------------------

    def _cooldown_active(self) -> bool:
        """Return True while a rate-limit cooldown is running."""
        return (
            self._cooldown_until is not None
            and dt_util.utcnow() < self._cooldown_until
        )

    def check_rate_limit(self, response: aiohttp.ClientResponse) -> None:
        """Share Norish's 429 delay across polls, user actions and image requests."""
        if response.status != 429:
            return
        try:
            delay = int(response.headers.get("Retry-After", ""))
            if delay > 0:
                until = dt_util.utcnow() + timedelta(seconds=delay)
                if self._cooldown_until is None or until > self._cooldown_until:
                    self._cooldown_until = until
                self._apply_reconnect_backoff()
        except (ValueError, OverflowError):
            # Missing or malformed header: let the normal retry policy apply.
            pass
        raise UpdateFailed("Norish API rate limit reached (429)")

    async def _handle_unauthorized(self, context: str) -> NoReturn:
        """Decide how to react to a 401 from Norish. Always raises.

        Older servers can answer 401 for both invalid and rate-limited keys,
        so a 401 alone never proves the key is dead:
          1. Fewer than MAX_AUTH_FAILURES in a row → transient, retry later.
          2. Stored credentials → renew the key silently.
          3. Direct validation succeeds → transient burst, retry later.
          4. Key still rejected → 65-minute cooldown (lets the rate-limit
             window reset). Only if the key is STILL rejected after the
             cooldown is ConfigEntryAuthFailed raised.
        """
        self._consecutive_auth_failures += 1
        _LOGGER.warning(
            "Norish: 401 for %s – consecutive auth failures: %d/%d",
            context, self._consecutive_auth_failures, MAX_AUTH_FAILURES,
        )
        if self._consecutive_auth_failures < MAX_AUTH_FAILURES:
            raise UpdateFailed(
                f"Norish: transient 401 for {context} "
                f"({self._consecutive_auth_failures}/{MAX_AUTH_FAILURES}, will retry)"
            )

        if await self._async_renew_api_key():
            raise UpdateFailed(f"Norish: API key renewed, retrying {context}")

        key_valid = await self.async_validate_key()
        if key_valid is True:
            _LOGGER.warning(
                "Norish: 401 burst but direct validation succeeded – "
                "treating as transient, resetting auth counter."
            )
            self._consecutive_auth_failures = 0
            raise UpdateFailed(f"Norish: transient 401 burst for {context}")
        if key_valid is None:
            raise UpdateFailed(
                f"Norish: cannot reach server after 401 burst for {context}"
            )

        if not self._cooldown_used:
            self._cooldown_used = True
            self._consecutive_auth_failures = 0
            self._cooldown_until = dt_util.utcnow() + timedelta(
                seconds=RATE_LIMIT_COOLDOWN_SECONDS
            )
            _LOGGER.warning(
                "Norish: repeated API key rejection, possibly a legacy rate limit. "
                "Pausing all requests for %d minutes before re-checking.",
                RATE_LIMIT_COOLDOWN_SECONDS // 60,
            )
            raise UpdateFailed("Norish: API key rate-limited, cooling down")

        _LOGGER.error(
            "Norish: API key still rejected after the rate-limit cooldown – "
            "key is invalid or expired. Re-authentication required."
        )
        raise ConfigEntryAuthFailed("Norish API key invalid or expired")

    # ------------------------------------------------------------------
    # tRPC helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_get_trpc_result(
        data: list[Any] | None,
        default: Any = None,
        index: int = 0,
    ) -> Any:
        """Safely extract one tRPC result from a batch response."""
        if not data or not isinstance(data, list) or len(data) <= index:
            return default
        try:
            element = data[index]
            if "error" in element:
                error = element["error"].get("json", element["error"])
                _LOGGER.error(
                    "tRPC error in response: %s",
                    error.get("message", "unknown error"),
                )
                return default
            return element.get("result", {}).get("data", {}).get("json", default)
        except (KeyError, AttributeError, IndexError, TypeError) as err:
            _LOGGER.warning("Failed to extract tRPC result: %s", err)
            return default

    async def _fetch_trpc(
        self,
        procedure: str,
        payload: dict[str, Any] | None = None,
    ) -> list[Any] | None:
        """Fetch a single tRPC query (see _fetch_trpc_batch)."""
        return await self._fetch_trpc_batch([(procedure, payload)])

    async def _fetch_trpc_batch(
        self,
        calls: list[tuple[str, dict[str, Any] | None]],
    ) -> list[Any] | None:
        """Fetch several tRPC queries in ONE HTTP request, with retry.

        Norish verifies the API key once per HTTP request, so batching
        directly reduces rate-limit usage. Result i belongs to calls[i].
        """
        procedures = ",".join(procedure for procedure, _ in calls)
        trpc_input = {
            str(i): {"json": payload} for i, (_, payload) in enumerate(calls)
        }
        encoded = urllib.parse.quote(
            json.dumps(trpc_input, separators=(",", ":"))
        )
        url = f"{self.base_url}/api/trpc/{procedures}?batch=1&input={encoded}"
        session = async_get_clientsession(self.hass)
        headers = self._get_headers()

        for attempt in range(MAX_RETRIES):
            try:
                async with session.get(
                    url,
                    headers=headers,
                    allow_redirects=False,
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as resp:
                    if resp.status == 401:
                        await self._handle_unauthorized(procedures)

                    self.check_rate_limit(resp)

                    if resp.status == 404:
                        _LOGGER.error(
                            "Norish: endpoint not found (404): %s", procedures
                        )
                        return None

                    if resp.status >= 500:
                        if attempt < MAX_RETRIES - 1:
                            delay = RETRY_DELAY_BASE * (2 ** attempt)
                            _LOGGER.warning(
                                "Norish: server error %s for %s, retry %d/%d in %ds",
                                resp.status, procedures,
                                attempt + 1, MAX_RETRIES, delay,
                            )
                            await asyncio.sleep(delay)
                            continue
                        _LOGGER.error(
                            "Norish: server error %s for %s after %d attempts",
                            resp.status, procedures, MAX_RETRIES,
                        )
                        return None

                    # 207 = tRPC batch where only some calls failed; the
                    # per-call errors are handled by _safe_get_trpc_result.
                    if resp.status not in (200, 207):
                        text = await resp.text()
                        _LOGGER.error(
                            "Norish: unexpected status %s for %s: %s",
                            resp.status, procedures, text[:200],
                        )
                        return None

                    # Successful response – reset the auth failure counter
                    self._consecutive_auth_failures = 0
                    return await resp.json()  # type: ignore[no-any-return]

            except (ConfigEntryAuthFailed, UpdateFailed):
                raise  # Never swallow auth failures or explicit rate-limit errors

            except TimeoutError:
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY_BASE * (2 ** attempt)
                    _LOGGER.warning(
                        "Norish: timeout for %s, retry %d/%d in %ds",
                        procedures, attempt + 1, MAX_RETRIES, delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                _LOGGER.error(
                    "Norish: timeout for %s after %d attempts",
                    procedures, MAX_RETRIES,
                )
                return None

            except (
                aiohttp.ServerDisconnectedError,
                aiohttp.ClientConnectorError,
            ) as err:
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY_BASE * (2 ** attempt)
                    _LOGGER.warning(
                        "Norish: connection dropped for %s (%s), retry %d/%d in %ds",
                        procedures, type(err).__name__,
                        attempt + 1, MAX_RETRIES, delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                _LOGGER.error(
                    "Norish: connection failed for %s after %d attempts: %s",
                    procedures, MAX_RETRIES, err,
                )
                return None

            except aiohttp.ClientError as err:
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY_BASE * (2 ** attempt)
                    _LOGGER.warning(
                        "Norish: network error for %s: %s, retry %d/%d in %ds",
                        procedures, err, attempt + 1, MAX_RETRIES, delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                _LOGGER.error(
                    "Norish: network error for %s: %s", procedures, err
                )
                return None

        return None

    async def _post_trpc(
        self,
        procedure: str,
        payload: Any,
    ) -> list[Any] | None:
        """POST a mutation to a tRPC endpoint."""
        url = f"{self.base_url}/api/trpc/{procedure}?batch=1"
        headers = {
            **self._get_headers(),
            "Content-Type": "application/json",
        }
        body = json.dumps({"0": {"json": payload}})
        session = async_get_clientsession(self.hass)

        try:
            async with session.post(
                url,
                headers=headers,
                data=body,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status == 401:
                    await self._handle_unauthorized(f"POST {procedure}")
                self.check_rate_limit(resp)
                if resp.status not in (200, 201):
                    text = await resp.text()
                    _LOGGER.error(
                        "Norish: POST %s failed with status %s: %s",
                        procedure, resp.status, text[:200],
                    )
                    return None
                self._consecutive_auth_failures = 0
                return await resp.json()  # type: ignore[no-any-return]
        except aiohttp.ClientError as err:
            _LOGGER.error("Norish: POST %s network error: %s", procedure, err)
            return None
        except TimeoutError:
            _LOGGER.error("Norish: POST %s timed out", procedure)
            return None

    # ------------------------------------------------------------------
    # Public mutation helpers
    # ------------------------------------------------------------------

    async def _async_refresh_after_mutation(self) -> None:
        """Refresh core data immediately so follow-up actions use current versions."""
        self._force_refresh = True
        try:
            await self.async_refresh()
        finally:
            self._force_refresh = False

    def _grocery_refs(self, grocery_ids: list[str]) -> list[dict[str, Any]]:
        """Return [{id, version}] for the given IDs from the last poll.

        Norish uses optimistic locking: every grocery mutation must send the
        item's current version, otherwise the change is rejected as stale.
        """
        groceries: list[dict[str, Any]] = (
            self.data.get("groceries", []) if self.data else []
        )
        version_by_id = {g.get("id"): g.get("version") for g in groceries}
        refs = []
        for grocery_id in grocery_ids:
            version = version_by_id.get(grocery_id)
            if not isinstance(version, int) or version < 1:
                raise HomeAssistantError(
                    "Unknown Norish grocery version; refresh the list."
                )
            refs.append({"id": grocery_id, "version": version})
        return refs

    async def _mutation_result(self, procedure: str, payload: Any) -> dict:
        """Send a mutation exactly once and check transport and tRPC errors."""
        if self._cooldown_active():
            raise HomeAssistantError("Norish is rate limited; try again later.")
        try:
            batch = await self._post_trpc(procedure, payload)
        except (
            ConfigEntryAuthFailed,
            UpdateFailed,
            ValueError,
            aiohttp.ClientError,
            TimeoutError,
        ) as err:
            raise HomeAssistantError(f"Norish request failed: {procedure}") from err
        result = self._safe_get_trpc_result(batch)
        if not isinstance(result, dict):
            raise HomeAssistantError(f"Norish request failed: {procedure}")
        return result

    async def async_plan_recipe(self, recipe_id: str, day: str, slot: str) -> bool:
        """Create one item. Never report a failed read-back as a failed write."""
        key = (recipe_id, day, slot)
        if key in self._planning:
            raise HomeAssistantError("This meal is already being planned.")
        payload = {
            "id": str(uuid.uuid4()),
            "date": day,
            "slot": slot,
            "itemType": "recipe",
            "recipeId": recipe_id,
        }
        self._planning.add(key)
        try:
            result = await self._mutation_result("calendar.createItem", payload)
            # tRPC returns {id, item}, not the grocery mutations' success flag.
            item = result.get("item")
            if (
                result.get("id") != payload["id"]
                or not isinstance(item, dict)
                or any(item.get(k) != v for k, v in payload.items())
                or result.get("success") is False
                or result.get("stale")
            ):
                raise HomeAssistantError("Norish did not confirm the planned meal.")
            try:
                await self._async_refresh_after_mutation()
            except (HomeAssistantError, UpdateFailed, TimeoutError):
                return False
            return self.last_update_success
        finally:
            self._planning.discard(key)

    async def _mutate_groceries(self, procedure: str, payload: Any) -> None:
        """Check optimistic locking before reporting success."""
        result = await self._mutation_result(procedure, payload)
        if result.get("stale"):
            # A reorder/delete may have applied only part of the batch.
            await self._async_refresh_after_mutation()
            raise HomeAssistantError(
                "The Norish list changed. Check the list and try again."
            )
        if procedure == "groceries.create" and "ids" in result:
            ids = result["ids"]
            success = isinstance(ids, list) and len(ids) == len(payload) and all(ids)
        else:
            success = result.get("success") is True
        if not success or result.get("success") is False:
            raise HomeAssistantError(f"Norish rejected the change: {procedure}")
        await self._async_refresh_after_mutation()

    async def async_delete_groceries(self, grocery_ids: list[str]) -> None:
        """Delete grocery items from Norish."""
        await self._mutate_groceries(
            "groceries.delete", {"groceries": self._grocery_refs(grocery_ids)}
        )

    async def async_toggle_grocery(self, grocery_id: str, is_done: bool) -> None:
        """Toggle a grocery item's done state."""
        await self._mutate_groceries(
            "groceries.toggle",
            {"groceries": self._grocery_refs([grocery_id]), "isDone": is_done},
        )

    async def async_create_groceries(
        self, ingredients: list[Ingredient], store_id: str | None
    ) -> None:
        """Keep the original amounts, unit IDs and order in one mutation."""
        if not ingredients or any(
            line.heading or not line.name.strip() for line in ingredients
        ):
            raise HomeAssistantError("Select at least one valid ingredient.")
        await self._mutate_groceries(
            "groceries.create",
            [
                {
                    "id": str(uuid.uuid4()),
                    "name": line.name,
                    "unit": line.unit,
                    "amount": line.amount,
                    "isDone": False,
                    "storeId": store_id,
                }
                for line in ingredients
            ],
        )

    async def async_create_grocery(self, text: str, store_id: str | None) -> None:
        """Use the same checked create path for manual HA items."""
        await self.async_create_groceries(
            [Ingredient(text, None, None, False)], store_id
        )

    async def async_rename_grocery(self, grocery_id: str, text: str) -> None:
        """Change a grocery item's text; Norish parses amount/unit from it."""
        ref = self._grocery_refs([grocery_id])[0]
        await self._mutate_groceries(
            "groceries.update",
            {"groceryId": grocery_id, "raw": text, "version": ref["version"]},
        )

    async def async_reorder_groceries(self, grocery_ids: list[str]) -> None:
        """Reorder inside a store only. Do not assign stores or save preferences."""
        refs = self._grocery_refs(grocery_ids)
        await self._mutate_groceries(
            "groceries.reorderInStore",
            {
                "updates": [
                    {**ref, "sortOrder": index} for index, ref in enumerate(refs)
                ],
                "savePreference": False,
            },
        )

    # ------------------------------------------------------------------
    # Core data update
    # ------------------------------------------------------------------

    async def async_add_imported_recipe(self, recipe: Recipe) -> None:
        """Publish just the new detail without a full calendar or paginated poll."""
        if recipe.image and not self._cooldown_active():
            try:
                local = await self._cache_image(recipe)
                recipe = replace(recipe, local_image=local)
            except (aiohttp.ClientError, OSError, UpdateFailed, ConfigEntryAuthFailed):
                # The text is already available; retry the image on the next poll.
                pass
        async with self._catalog_lock:
            if recipe.id not in self.recipes:
                self.recipes = {recipe.id: recipe, **self.recipes}
                if recipe.image and not recipe.local_image:
                    self._pending_images.add(recipe.id)

    async def _async_update_data(self) -> dict[str, Any]:
        """Do not let an older recipes.list snapshot erase a completed import."""
        async with self._catalog_lock:
            return await self._poll()

    async def _poll(self) -> dict[str, Any]:
        """Fetch all Norish data.

        On 401: see _handle_unauthorized (cooldown first, re-auth only after).
        On 429: wait for Retry-After or fall back to normal backoff.
        On network errors: raises UpdateFailed so HA retries on next poll.
        Backoff: update_interval grows after each failure and resets on success.
        """
        # Keep serving the last data while requests are paused.
        if self._cooldown_active():
            self._apply_reconnect_backoff()
            if self.data:
                return self.data
            self._empty_recipe_status = "unavailable"
            raise UpdateFailed("Norish: API key rate-limited, cooling down")

        data: dict[str, Any] = {
            "calendar": [],
            "groceries": [],
            "stores": {},
        }

        try:
            first_page = await self._fetch_calendar_and_groceries(data)
            await self._fetch_stores_cached(data)
        except Exception as err:
            self._empty_recipe_status = "unavailable"
            self._consecutive_failures += 1
            self._apply_reconnect_backoff()
            if isinstance(err, (ConfigEntryAuthFailed, UpdateFailed)):
                raise
            raise UpdateFailed(f"Error fetching Norish data: {err}") from err

        # Core data is available. Don't reset a cooldown started by a later request.
        self._consecutive_failures = 0
        self._consecutive_auth_failures = 0
        self._cooldown_used = False
        if not self._cooldown_active():
            self._cooldown_until = None

        if first_page is not None:
            try:
                # A large import or a stalled image must not hold up the core
                # entities indefinitely. Completed details survive into the next poll.
                async with asyncio.timeout(15):
                    calendar_images = {
                        event["recipeId"]: event["recipeImage"]
                        for event in data["calendar"]
                        if event.get("recipeId") and event.get("recipeImage")
                    }
                    await self._sync_recipes(first_page, calendar_images)
            except Exception as err:  # noqa: BLE001
                self._empty_recipe_status = "unavailable"
                _LOGGER.warning(
                    "Norish: keeping cached recipes (%s)", type(err).__name__
                )
        elif not self._force_refresh:
            # Missing/failed recipes.list in a partial tRPC response.
            self._empty_recipe_status = "unavailable"

        for event in data["calendar"]:
            if recipe := self.recipes.get(event.get("recipeId")):
                event["_recipe"] = {
                    "name": recipe.name,
                    "image": recipe.image,
                    "video": recipe.video,
                }
                event["_local_image"] = recipe.local_image

        self._apply_reconnect_backoff()

        self._last_successful_update = date.today()
        _LOGGER.info(
            "Norish: loaded %d calendar events, %d grocery items",
            len(data.get("calendar", [])),
            len(data.get("groceries", [])),
        )
        return data

    # ------------------------------------------------------------------
    # Data fetch methods
    # ------------------------------------------------------------------

    async def _fetch_calendar_and_groceries(self, data: dict[str, Any]) -> dict | None:
        """Share one rate-limit slot with the first recipe page on regular polls."""
        today = date.today()
        start_date = (today - timedelta(days=1)).strftime("%Y-%m-%d")
        end_date = (today + timedelta(days=14)).strftime("%Y-%m-%d")

        _LOGGER.debug(
            "Norish: fetching calendar %s → %s + groceries", start_date, end_date
        )

        calls = [
            ("calendar.listItems", {"startISO": start_date, "endISO": end_date}),
            ("groceries.list", None),
        ]
        include_recipes = not self._force_refresh
        if include_recipes:
            calls.append(("recipes.list", {"cursor": 0, "limit": 100}))
        batch = await self._fetch_trpc_batch(calls)
        if not batch and include_recipes:
            # Older servers may reject the whole batch for an unknown procedure.
            # 401/429 raise instead; never bypass their normal backoff.
            batch = await self._fetch_trpc_batch(calls[:2])
        calendar = self._safe_get_trpc_result(batch, index=0)
        groceries = self._safe_get_trpc_result(batch, index=1)
        if calendar is None or groceries is None:
            raise UpdateFailed("Norish: missing calendar or grocery data")
        self._parse_calendar(data, calendar)
        self._parse_groceries(data, groceries)
        return self._safe_get_trpc_result(batch, index=2) if include_recipes else None

    @staticmethod
    def _parse_calendar(data: dict[str, Any], items: Any) -> None:
        """Store calendar.listItems result (recipes and notes)."""
        if isinstance(items, list):
            data["calendar"] = items
            _LOGGER.debug("Norish: loaded %d calendar items", len(items))
        else:
            _LOGGER.warning("Norish: unexpected calendar format: %s", type(items))

    @staticmethod
    def _parse_groceries(data: dict[str, Any], result: Any) -> None:
        """Store groceries.list result ({groceries, recurringGroceries, ...})."""
        if isinstance(result, list):
            items: list[Any] = result
        elif isinstance(result, dict):
            items = result.get("groceries", [])
        else:
            _LOGGER.warning("Norish: unexpected grocery format: %s", type(result))
            return

        if not isinstance(items, list):
            _LOGGER.warning(
                "Norish: unexpected groceries list format: %s", type(items)
            )
            return

        data["groceries"] = items

        recurring = (
            result.get("recurringGroceries", [])
            if isinstance(result, dict) else []
        )
        data["recurring_groceries"] = (
            recurring if isinstance(recurring, list) else []
        )

        _LOGGER.debug(
            "Norish: loaded %d grocery items, %d recurring",
            len(items), len(data["recurring_groceries"]),
        )

    async def _fetch_stores_cached(self, data: dict[str, Any]) -> None:
        """Fetch the store list, using the in-memory cache when possible.

        Stores almost never change, so we only call the API once every
        STORE_REFRESH_HOURS hours instead of on every poll.
        """
        now = datetime.now()
        cache_expired = (
            self._stores_last_fetched is None
            or (now - self._stores_last_fetched).total_seconds()
            > STORE_REFRESH_HOURS * 3600
        )

        # An empty store list is a valid cache entry too (users without stores)
        if not cache_expired:
            _LOGGER.debug("Norish: using cached store list (%d stores)", len(self._cached_stores))
            data["stores"] = dict(self._cached_stores)
            self.store_map = dict(self._cached_stores)
            return

        _LOGGER.debug("Norish: fetching store list from API")
        s_data = await self._fetch_trpc("stores.list")
        if not s_data:
            # Fall back to cache if we have one
            if self._cached_stores:
                _LOGGER.warning("Norish: stores.list returned no data, using cached store list")
                data["stores"] = dict(self._cached_stores)
                self.store_map = dict(self._cached_stores)
            return

        stores = self._safe_get_trpc_result(s_data, [])
        new_store_map: dict[str, str] = {}
        if isinstance(stores, list):
            for store in stores:
                store_id = store.get("id")
                store_name = store.get("name")
                if store_id and store_name:
                    new_store_map[store_id] = store_name

        self._cached_stores = new_store_map
        self._stores_last_fetched = now
        data["stores"] = dict(new_store_map)
        self.store_map = dict(new_store_map)
        _LOGGER.debug("Norish: fetched and cached %d stores", len(new_store_map))

    async def _sync_recipes(self, page: dict, calendar_images: dict[str, str]) -> None:
        """Read a complete index before removing anything, then fetch deltas only."""
        summaries: dict[str, dict] = {}
        cursor = 0
        while True:
            if not isinstance(page, dict) or not isinstance(page.get("recipes"), list):
                raise UpdateFailed("Invalid recipe list")
            for summary in page["recipes"]:
                summaries[summary["id"]] = summary
            next_cursor = page["nextCursor"]
            if next_cursor is None:
                if page.get("total", len(summaries)) != len(summaries):
                    raise UpdateFailed("Incomplete recipe list")
                break
            if (
                not isinstance(next_cursor, int)
                or next_cursor <= cursor
                or not page["recipes"]
            ):
                raise UpdateFailed("Invalid recipe cursor")
            cursor = next_cursor
            self._check_recipe_poll()
            page = self._safe_get_trpc_result(
                await self._fetch_trpc("recipes.list", {"cursor": cursor, "limit": 100})
            )

        pending = [
            summary
            for rid, summary in summaries.items()
            if rid not in self.recipes
            or revision(summary) != self.recipes[rid].revision
        ]
        updated = self.recipes.copy()
        self._pending_images.intersection_update(summaries)
        try:
            # Bound URL length and avoid one HTTP request per changed recipe.
            for start in range(0, len(pending), 10):
                self._check_recipe_poll()
                chunk = pending[start : start + 10]
                results = await self._fetch_trpc_batch(
                    [("recipes.get", {"id": summary["id"]}) for summary in chunk]
                )
                if not results:
                    raise UpdateFailed("Missing recipe details")
                for index, summary in enumerate(chunk):
                    detail = self._safe_get_trpc_result(results, index=index)
                    if not detail:
                        continue
                    try:
                        recipe = prepare_recipe(summary, detail)
                    except (AttributeError, KeyError, TypeError, ValueError):
                        _LOGGER.warning("Norish: ignoring malformed recipe details")
                        continue
                    if not recipe.image and recipe.id in calendar_images:
                        recipe = replace(recipe, image=calendar_images[recipe.id])
                    if recipe.image:
                        self._pending_images.add(recipe.id)
                        previous = self.recipes.get(recipe.id)
                        if previous and previous.image == recipe.image:
                            recipe = replace(recipe, local_image=previous.local_image)
                    else:
                        self._pending_images.discard(recipe.id)
                    updated[recipe.id] = recipe

            # Images are lower priority than text. Finish interrupted downloads
            # on a subsequent regular poll; never refetch a completed revision.
            for rid in summaries:
                if rid not in self._pending_images:
                    continue
                self._check_recipe_poll()
                try:
                    local = await self._cache_image(updated[rid])
                except (aiohttp.ClientError, OSError) as err:
                    _LOGGER.debug("Norish image unavailable (%s)", type(err).__name__)
                    continue
                if local:
                    updated[rid] = replace(updated[rid], local_image=local)
                self._pending_images.remove(rid)
        finally:
            # Preserve the last good detail on partial failures, in server order.
            self.recipes = {rid: updated[rid] for rid in summaries if rid in updated}
            # A nonempty index with no usable details is not an empty library.
            self._empty_recipe_status = "unavailable" if summaries else "ready"

    def _check_recipe_poll(self) -> None:
        """A concurrent request may have started a rate-limit pause."""
        if self._cooldown_active():
            raise UpdateFailed("Recipe polling paused")

    def image_url(self, path: str) -> str | None:
        """Never forward the key to a host supplied by a recipe."""
        try:
            base = URL(self.base_url + "/")
            url = base.join(URL(path))
            if url.origin() == base.origin() and url.user is None:
                return str(url)
        except (TypeError, ValueError):
            pass
        return None

    async def _cache_image(self, recipe: Recipe) -> str | None:
        """Use the calendar's image cache, invalidating even stable URLs on edits."""
        image_url = self.image_url(recipe.image or "")
        if not image_url:
            return None
        key = f"{recipe.id}:{recipe.revision}:{image_url}"
        filename = hashlib.sha256(key.encode()).hexdigest() + ".jpg"
        path = os.path.join(self._image_cache_path, filename)
        local = f"/local/norish_images/{filename}"
        if await self.hass.async_add_executor_job(os.path.isfile, path):
            return local
        session = async_get_clientsession(self.hass)
        async with session.get(
            image_url,
            headers={**self._get_headers(), "Accept": "image/*"},
            allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=10),
        ) as resp:
            if resp.status == 401:
                await self._handle_unauthorized("recipe image")
            self.check_rate_limit(resp)
            if resp.status >= 500:
                raise aiohttp.ClientError("Image server unavailable")
            if resp.status != 200 or not resp.content_type.lower().startswith(
                "image/"
            ):
                return None
            image_data = await resp.read()
        if image_data:
            await self.hass.async_add_executor_job(
                self._write_image, path, image_data
            )
            return local
        return None

    @staticmethod
    def _write_image(path: str, data: bytes) -> None:
        """Write image bytes to disk (runs in executor)."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
