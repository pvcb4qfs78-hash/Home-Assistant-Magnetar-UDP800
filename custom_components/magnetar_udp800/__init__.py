"""The Magnetar UDP800 integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import MagnetarConfigEntry, MagnetarCoordinator

PLATFORMS = [Platform.BUTTON, Platform.MEDIA_PLAYER, Platform.REMOTE]


async def async_setup_entry(hass: HomeAssistant, entry: MagnetarConfigEntry) -> bool:
    """Set up a player. It does not have to be on."""
    coordinator = MagnetarCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        manufacturer=MANUFACTURER,
        model=MODEL,
        name=entry.title,
    )
    # Replace rather than add, so a changed MAC address does not linger.
    registry.async_update_device(
        device.id, new_connections={(dr.CONNECTION_NETWORK_MAC, coordinator.mac)}
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MagnetarConfigEntry) -> bool:
    """Unload a player."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
