"""
Thailand Easy Pass – Home Assistant Custom Integration.

Entry-point called by HA when the integration is loaded.

LIFECYCLE
---------
async_setup_entry   → creates coordinator, does first refresh, forwards to platforms
async_unload_entry  → unloads platforms, shuts down coordinator
async_reload_entry  → called after re-auth succeeds (default HA behaviour)
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall

from .const import DOMAIN, SERVICE_REFRESH
from .coordinator import EasyPassCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["sensor", "select"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Easy Pass from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    coordinator = EasyPassCoordinator(hass, entry)

    # Raises ConfigEntryNotReady on connection failure (HA retries with back-off) and
    # ConfigEntryAuthFailed on a rejected password (HA stops and asks for a new one).
    # Do not wrap it: a wrapped auth failure retries the wrong password forever.
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Register a reload listener so option changes take effect immediately
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    # Register the refresh service once for the whole domain
    if not hass.services.has_service(DOMAIN, SERVICE_REFRESH):
        async def handle_refresh(call: ServiceCall) -> None:
            for coordinator in hass.data[DOMAIN].values():
                await coordinator.async_request_refresh()

        hass.services.async_register(DOMAIN, SERVICE_REFRESH, handle_refresh)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry cleanly."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unloaded:
        coordinator: EasyPassCoordinator = hass.data[DOMAIN].pop(entry.entry_id, None)
        if coordinator:
            await coordinator.async_shutdown()

        # Remove service when the last entry is gone
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_REFRESH)

    return unloaded


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the integration when the config entry is updated (e.g. re-auth)."""
    await hass.config_entries.async_reload(entry.entry_id)
