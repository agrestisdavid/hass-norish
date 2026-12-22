"""A bounded, serial recipe import queue owned by one Norish config entry."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import aiohttp
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import UpdateFailed
from yarl import URL

from .const import DOMAIN
from .recipes import prepare_recipe

if TYPE_CHECKING:
    from .coordinator import NorishCoordinator

SIGNAL_RECIPES_UPDATED = f"{DOMAIN}_recipes_updated"
MAX_IMPORTS = 10
MAX_URL_LENGTH = 2048
IMPORT_TIMEOUT = 300
STATUS_WAIT = 25
MIN_POLL_INTERVAL = 10


def _site(url: str) -> str:
    """Validate before forwarding to Norish. Only the host goes to other cards."""
    if not 1 <= len(url) <= MAX_URL_LENGTH or re.search(
        r'[\s\x00-\x1f\x7f\\<>"\ud800-\udfff]', url
    ):
        return ""
    try:
        parsed = URL(url)
        host = parsed.raw_host
        if (
            parsed.scheme not in ("http", "https")
            or parsed.user is not None
            or parsed.password is not None
            or not parsed.port
            or not host
            or not re.fullmatch(r"[a-zA-Z0-9._:-]+", host)
        ):
            return ""
        return host.removeprefix("www.") or host
    except (ValueError, UnicodeError):
        return ""


def _error_code(error: Any) -> str:
    """Translate known upstream failures into stable codes, never return its text."""
    text = str(error).lower().replace("_", " ").replace("-", " ")
    if any(
        s in text for s in ("disabled", "not enabled", "not configured", "turned off")
    ):
        if "video" in text:
            return "video_disabled"
        if re.search(r"\bai\b", text):
            return "ai_disabled"
    if "timeout" in text or "timed out" in text:
        return "timeout"
    if any(
        s in text
        for s in (
            "no recipe",
            "recipe not found",
            "extract recipe",
            "extract a recipe",
            "not a recipe",
        )
    ):
        return "no_recipe"
    if any(
        s in text
        for s in (
            "fetch",
            "unreachable",
            "enotfound",
            "econn",
            "network",
            "download",
            "access the page",
            "access the website",
            "reach the page",
            "reach the website",
        )
    ):
        return "unreachable"
    return "failed"


class _Failure(Exception):
    """An allowlisted error code, not a server message."""


@dataclass
class _Job:
    url: str = field(repr=False)
    site: str
    force_ai: bool
    id: str = field(default_factory=lambda: uuid4().hex)
    error: str | None = None
    # Once Norish accepts a job, retry only the read that is still outstanding.
    remote_id: str | None = None
    recipe_id: str | None = None
    exists: bool = False

    @property
    def retryable(self) -> bool:
        return self.error not in (None, "uncertain", "invalid_url")


class RecipeImports:
    """Keep private URLs and task state out of HA entity data and the recorder."""

    def __init__(self, coordinator: NorishCoordinator) -> None:
        self._coordinator = coordinator
        self._jobs: dict[str, _Job] = {}
        self._task: asyncio.Task | None = None
        self.last_result: dict | None = None

    def snapshot(self) -> list[dict]:
        """Return detached values so subscriptions detect in-place changes."""
        return [
            {
                "id": job.id,
                "site": job.site,
                "error": job.error,
                "retryable": job.retryable,
            }
            for job in self._jobs.values()
        ]

    def start(self, urls: list[str], force_ai: bool) -> str | None:
        """Accept a whole paste in one turn, even if the submitting card disappears."""
        if not 1 <= len(urls) <= MAX_IMPORTS:
            return "import_limit"
        known = {job.url for job in self._jobs.values()}
        new = [url for url in dict.fromkeys(urls) if url not in known]
        if not new:
            return "import_duplicate"
        if len(new) + len(self._jobs) > MAX_IMPORTS:
            return "import_limit"
        for url in new:
            site = _site(url)
            if not site and len(new) == 1:
                return "invalid_url"
            job = _Job(
                url if site else "",
                site,
                force_ai,
                error=None if site else "invalid_url",
            )
            self._jobs[job.id] = job
        self._schedule()
        return None

    def change(self, job_id: str, *, retry: bool) -> bool:
        """Only a failed job in this entry can be retried or discarded."""
        job = self._jobs.get(job_id)
        if not job or not job.error or (retry and not job.retryable):
            return False
        if retry:
            job.error = None
            self._schedule()
        else:
            del self._jobs[job_id]
            self._notify()
        return True

    def _notify(self) -> None:
        async_dispatcher_send(self._coordinator.hass, SIGNAL_RECIPES_UPDATED)

    def _schedule(self) -> None:
        self._notify()
        if self._task is None or self._task.done():
            c = self._coordinator
            self._task = c.config_entry.async_create_background_task(
                c.hass, self._drain(), "Norish recipe imports", eager_start=False
            )

    async def async_close(self) -> None:
        """Stop a long poll before releasing the entry and its private links."""
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        self._jobs.clear()
        self.last_result = None

    async def _drain(self) -> None:
        while job := next((j for j in self._jobs.values() if not j.error), None):
            try:
                async with asyncio.timeout(IMPORT_TIMEOUT):
                    await self._run(job)
            except _Failure as err:
                job.error = str(err)
            except (UpdateFailed, ConfigEntryAuthFailed):
                job.error = (
                    "rate_limit" if self._coordinator._cooldown_active() else "failed"
                )
            except TimeoutError:
                job.error = "timeout" if job.remote_id else "uncertain"
            except Exception:  # noqa: BLE001 - isolate bad replies, never log URLs or bodies
                job.error = "failed" if job.remote_id else "uncertain"
            else:
                self.last_result = {
                    "id": job.id,
                    "recipe_id": job.recipe_id,
                    "exists": job.exists,
                }
                del self._jobs[job.id]
            if job.error and job.recipe_id:
                # The write succeeded. Retrying must only reload the catalog.
                job.error = "refresh_failed"
            if job.error == "rate_limit":
                # Even without a usable Retry-After, don't hammer the server
                # with the rest of this paste. They can be retried explicitly.
                for waiting in self._jobs.values():
                    if not waiting.error:
                        waiting.error = "rate_limit"
            self._notify()

    async def _run(self, job: _Job) -> None:
        if not job.remote_id and not job.recipe_id:
            result = await self._request(
                "recipes.importFromUrl", {"url": job.url, "forceAI": job.force_ai}
            )
            rid = result.get("recipeId")
            if (
                not isinstance(rid, str)
                or not rid
                or result.get("status") not in ("queued", "exists")
            ):
                raise _Failure("uncertain")
            if result["status"] == "exists":
                job.exists = True
                job.recipe_id = rid
            else:
                job.remote_id = rid

        detail = None
        while not job.recipe_id:
            start = asyncio.get_running_loop().time()
            result = await self._request(
                "recipes.importStatus", {"recipeId": job.remote_id, "wait": STATUS_WAIT}
            )
            status = result.get("status")
            if status == "completed":
                recipe = result.get("recipe") or {}
                rid = recipe.get("id") or result.get("recipeId") or job.remote_id
                if not isinstance(rid, str) or not rid:
                    raise _Failure("failed")
                job.recipe_id = rid
                if (
                    recipe.get("id") == rid
                    and recipe.get("name")
                    and isinstance(recipe.get("recipeIngredients"), list)
                    and isinstance(recipe.get("steps"), list)
                ):
                    detail = recipe
            elif status == "failed":
                # Only a definitive failure permits another user-initiated POST.
                job.remote_id = None
                raise _Failure(_error_code(result.get("error")))
            elif status in ("waiting", "active"):
                # Some servers return early on progress instead of waiting.
                elapsed = asyncio.get_running_loop().time() - start
                await asyncio.sleep(max(0, MIN_POLL_INTERVAL - elapsed))
            else:
                raise _Failure("failed")

        if job.recipe_id not in self._coordinator.recipes:
            if detail is None:
                detail = await self._request("recipes.get", {"id": job.recipe_id})
            prepared = prepare_recipe({**detail, "id": job.recipe_id}, detail)
            await self._coordinator.async_add_imported_recipe(prepared)

    async def _request(self, procedure: str, payload: dict) -> dict:
        """One tRPC call. Import errors can echo the private URL, even on HTTP 200."""
        c = self._coordinator
        if c._cooldown_active():
            raise _Failure("rate_limit")
        post = procedure == "recipes.importFromUrl"
        body = {"0": {"json": payload}}
        options = {"json": body} if post else {"params": {"input": json.dumps(body)}}
        session = async_get_clientsession(c.hass)
        async with session.request(
            "POST" if post else "GET",
            f"{c.base_url}/api/trpc/{procedure}?batch=1",
            headers=c._get_headers(),
            allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=STATUS_WAIT + 10),
            **options,
        ) as resp:
            if resp.status == 401:
                await c._handle_unauthorized(procedure)
            try:
                c.check_rate_limit(resp)
            except UpdateFailed:
                raise _Failure("rate_limit") from None
            if resp.status == 409:
                raise _Failure("conflict")
            if resp.status == 404:
                raise _Failure("not_found")
            if resp.status in (200, 201, 207):
                c._consecutive_auth_failures = 0
            elif resp.status != 412:
                raise _Failure("uncertain" if post else "failed")
            batch = await resp.json()
            item = batch[0]
            if "error" in item:
                error = item["error"].get("json", item["error"])
                code = error.get("data", {}).get("code")
                if code == "CONFLICT":
                    raise _Failure("conflict")
                if code == "PRECONDITION_FAILED" or resp.status == 412:
                    reason = _error_code(error.get("message"))
                    raise _Failure(
                        reason
                        if reason in ("ai_disabled", "video_disabled")
                        else "disabled"
                    )
                if code == "NOT_FOUND":
                    raise _Failure("not_found")
                raise _Failure("uncertain" if post else "failed")
            if resp.status == 412:
                raise _Failure("disabled")
            return item["result"]["data"]["json"]
