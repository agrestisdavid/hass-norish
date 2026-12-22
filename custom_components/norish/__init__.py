"""Norish Home Assistant Integration.

v1.6.10 – Catch TimeoutError during startup validation so HA retries via ConfigEntryNotReady.
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.update_coordinator import UpdateFailed

from .const import CONF_NORISH_EMAIL, CONF_NORISH_PASSWORD, DEFAULT_URL, DOMAIN
from .coordinator import NorishCoordinator
from .websocket import (
    add_ingredients,
    discard_import,
    import_recipes,
    notify_cards,
    plan_recipe,
    retry_import,
    subscribe,
)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_LOGGER = logging.getLogger(__name__)
PLATFORMS: list[str] = ["sensor", "todo", "calendar", "camera", "media_player"]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the bundled module and websocket commands once, not per entry."""
    path = Path(__file__).parent / "www" / "norish-recipes-card.js"
    url = f"/{DOMAIN}/{path.name}"
    version = hashlib.sha256(
        await hass.async_add_executor_job(path.read_bytes)
    ).hexdigest()[:12]
    await hass.http.async_register_static_paths(
        [StaticPathConfig(url, str(path), True)]
    )
    frontend.add_extra_js_url(hass, f"{url}?v={version}")
    websocket_api.async_register_command(hass, subscribe)
    websocket_api.async_register_command(hass, add_ingredients)
    websocket_api.async_register_command(hass, plan_recipe)
    websocket_api.async_register_command(hass, import_recipes)
    websocket_api.async_register_command(hass, retry_import)
    websocket_api.async_register_command(hass, discard_import)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Norish from a config entry."""
    raw_url: str = entry.data.get(CONF_URL) or DEFAULT_URL
    base_url = raw_url.rstrip("/")
    api_key: str = entry.data.get(CONF_API_KEY, "")
    norish_email: str = entry.data.get(CONF_NORISH_EMAIL, "")
    norish_password: str = entry.data.get(CONF_NORISH_PASSWORD, "")

    coordinator = NorishCoordinator(
        hass, entry, base_url, api_key,
        norish_email=norish_email,
        norish_password=norish_password,
    )

    # Use the same rate-limit state for the startup check and subsequent polls.
    try:
        valid = await coordinator.async_validate_key()
    except UpdateFailed as err:
        if not coordinator._cooldown_active():
            raise ConfigEntryNotReady(str(err)) from err
        # The first refresh observes the cooldown without another request.
    else:
        if valid is None:
            raise ConfigEntryNotReady("Cannot connect to Norish during setup")
        if not valid:
            raise ConfigEntryAuthFailed("Norish API key invalid or expired")

    try:
        await coordinator.async_config_entry_first_refresh()
        _LOGGER.info("Norish integration loaded successfully")
    except ConfigEntryAuthFailed:
        raise
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning(
            "Norish: initial data fetch failed (%s) – loading integration anyway",
            err,
        )

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    @callback
    def publish() -> None:
        notify_cards(hass)

    entry.async_on_unload(coordinator.async_add_listener(publish))
    publish()

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(
        entry, PLATFORMS
    ):
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.imports.async_close()
        notify_cards(hass)
    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
