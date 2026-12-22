"""Authenticated recipe subscriptions, shopping and meal planning."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import NorishCoordinator
from .imports import MAX_IMPORTS, SIGNAL_RECIPES_UPDATED
from .recipes import Recipe
from .sensor import next_recipe_id
from .todo import shopping_unique_id


@callback
def notify_cards(hass: HomeAssistant) -> None:
    """Wake subscriptions, including after entry reload, without firing recorder events."""
    async_dispatcher_send(hass, SIGNAL_RECIPES_UPDATED)


def _target(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    entity_id: str | None,
    *,
    write: bool = False,
) -> tuple[str, NorishCoordinator, str | None] | None:
    """Resolve a current Norish registry identity, never an assumed entity ID."""
    registry = er.async_get(hass)
    for entry_id, coordinator in hass.data.get(DOMAIN, {}).items():
        target = entity_id or registry.async_get_entity_id(
            "todo", DOMAIN, shopping_unique_id(entry_id)
        )
        if not target or not target.startswith("todo."):
            continue
        entity = registry.async_get(target)
        if (
            not entity
            or entity.disabled_by
            or entity.platform != DOMAIN
            or entity.config_entry_id != entry_id
        ):
            continue
        allowed = connection.user.permissions.check_entity
        if not allowed(target, POLICY_READ) or (
            write and not allowed(target, POLICY_CONTROL)
        ):
            continue
        if entity.unique_id == shopping_unique_id(entry_id):
            return target, coordinator, None
        for store_id, name in coordinator.store_map.items():
            if entity.unique_id == shopping_unique_id(entry_id, name):
                return target, coordinator, store_id
    return None


@websocket_api.websocket_command(
    {
        vol.Required("type"): "norish/recipes/subscribe",
        vol.Optional("entity_id"): cv.entity_id,
        vol.Optional("language", default="en"): vol.In(("en", "de")),
    }
)
@callback
def subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Send the initial catalog and changes, even when only the status changed."""
    previous = None

    @callback
    def publish() -> None:
        nonlocal previous
        target = _target(hass, connection, msg.get("entity_id"))
        entity_id = target[0] if target else None
        recipes = tuple(target[1].recipes.values()) if target else ()
        status = target[1].recipe_status if target else "invalid_target"
        if not target and not hass.data.get(DOMAIN):
            # A failed startup validation can leave HA retrying setup before
            # any coordinator or list entity has been registered.
            states = {
                entry.state for entry in hass.config_entries.async_entries(DOMAIN)
            }
            if ConfigEntryState.SETUP_RETRY in states:
                status = "unavailable"
            elif ConfigEntryState.SETUP_IN_PROGRESS in states:
                status = "loading"
        planned = next_recipe_id(target[1]) if target else None
        imports = target[1].imports.snapshot() if target else []
        result = target[1].imports.last_result if target else None
        # A completion is an edge, not a reason to navigate on a fresh subscription.
        completed = (
            result and previous and previous[0] == entity_id and previous[-1] != result
        )
        snapshot = (entity_id, status, recipes, planned, imports, result)
        if snapshot != previous:
            previous = snapshot
            connection.send_event(
                msg["id"],
                {
                    "entity_id": entity_id,
                    "status": status,
                    "recipes": [recipe.as_card(msg["language"]) for recipe in recipes],
                    **({"next_recipe_id": planned} if planned else {}),
                    **({"imports": imports} if imports else {}),
                    **({"import_result": result} if completed else {}),
                },
            )

    @callback
    def registry_changed(event) -> None:
        if event.data["entity_id"].startswith("todo."):
            publish()

    @callback
    def entry_changed(_change, entry) -> None:
        if entry.domain == DOMAIN:
            publish()

    remove_entry = async_dispatcher_connect(
        hass, SIGNAL_CONFIG_ENTRY_CHANGED, entry_changed
    )
    remove_signal = async_dispatcher_connect(hass, SIGNAL_RECIPES_UPDATED, publish)
    remove_registry = hass.bus.async_listen(
        er.EVENT_ENTITY_REGISTRY_UPDATED, registry_changed
    )

    @callback
    def unsubscribe() -> None:
        remove_signal()
        remove_registry()
        remove_entry()

    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    publish()


def _import_target(hass, connection, msg) -> NorishCoordinator | None:
    """Bind all queue operations to a list the caller may read and control."""
    target = _target(hass, connection, msg["entity_id"], write=True)
    if not target:
        connection.send_error(
            msg["id"], "invalid_target", "No accessible Norish shopping list."
        )
        return None
    return target[1]


@websocket_api.websocket_command(
    {
        vol.Required("type"): "norish/recipes/import",
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("urls"): vol.All(list, vol.Length(min=1, max=MAX_IMPORTS), [str]),
        vol.Optional("force_ai", default=False): bool,
    }
)
@callback
def import_recipes(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Enqueue links without binding the work to this connection."""
    if coordinator := _import_target(hass, connection, msg):
        if error := coordinator.imports.start(msg["urls"], msg["force_ai"]):
            connection.send_error(msg["id"], error, "Could not queue these links.")
        else:
            connection.send_result(msg["id"])


def _change_import(hass, connection, msg, *, retry: bool) -> None:
    if coordinator := _import_target(hass, connection, msg):
        if coordinator.imports.change(msg["job_id"], retry=retry):
            connection.send_result(msg["id"])
        else:
            connection.send_error(
                msg["id"], "invalid_job", "Import no longer available."
            )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "norish/recipes/import_retry",
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("job_id"): str,
    }
)
@callback
def retry_import(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Retry a failed import or resume its outstanding read."""
    _change_import(hass, connection, msg, retry=True)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "norish/recipes/import_discard",
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("job_id"): str,
    }
)
@callback
def discard_import(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Forget a failed import, never delete a Norish recipe."""
    _change_import(hass, connection, msg, retry=False)


def _write_recipe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> tuple[NorishCoordinator, Recipe, str | None] | None:
    """Bind writes to an accessible entry and the exact recipe on screen."""
    target = _target(hass, connection, msg["entity_id"], write=True)
    if not target:
        connection.send_error(
            msg["id"], "invalid_target", "No accessible Norish shopping list."
        )
        return None
    _, coordinator, store_id = target
    recipe = coordinator.recipes.get(msg["recipe_id"])
    if not recipe or msg["revision"] != recipe.revision:
        connection.send_error(
            msg["id"], "stale_recipe", "Recipe changed. Check your selection."
        )
        return None
    return coordinator, recipe, store_id


@websocket_api.websocket_command(
    {
        vol.Required("type"): "norish/recipes/plan",
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("recipe_id"): str,
        vol.Required("revision"): str,
        vol.Required("date"): str,
        vol.Required("slot"): vol.In(("Breakfast", "Lunch", "Dinner", "Snack")),
    }
)
@websocket_api.async_response
async def plan_recipe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Schedule an existing recipe in the Norish household behind this list."""
    target = _write_recipe(hass, connection, msg)
    if not target:
        return
    coordinator, recipe, _ = target
    try:
        # fromisoformat also accepts compact and week dates; require YYYY-MM-DD.
        day = date.fromisoformat(msg["date"])
        if day.isoformat() != msg["date"] or day < dt_util.now().date():
            raise ValueError
        if str(UUID(recipe.id)) != recipe.id:
            raise ValueError
    except ValueError:
        connection.send_error(msg["id"], "invalid_plan", "Invalid recipe or date.")
        return
    try:
        refreshed = await coordinator.async_plan_recipe(
            recipe.id, msg["date"], msg["slot"]
        )
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "plan_failed", str(err))
        return
    connection.send_result(msg["id"], {"refreshed": refreshed})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "norish/recipes/add",
        vol.Required("entity_id"): cv.entity_id,
        vol.Required("recipe_id"): str,
        vol.Required("revision"): str,
        vol.Required("indices"): vol.All(
            [vol.All(int, vol.Range(min=0))], vol.Length(min=1)
        ),
    }
)
@websocket_api.async_response
async def add_ingredients(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Resolve indices against the exact recipe the user saw, not arbitrary client text."""
    target = _write_recipe(hass, connection, msg)
    if not target:
        return
    coordinator, recipe, store_id = target
    indices = sorted(set(msg["indices"]))
    if any(
        i >= len(recipe.ingredients) or recipe.ingredients[i].heading for i in indices
    ):
        connection.send_error(
            msg["id"], "invalid_selection", "Invalid ingredient selection."
        )
        return
    try:
        await coordinator.async_create_groceries(
            [recipe.ingredients[i] for i in indices], store_id
        )
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "add_failed", str(err))
        return
    connection.send_result(msg["id"])
