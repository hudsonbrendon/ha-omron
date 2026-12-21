"""OMRON: local BLE integration for OMRON HEM-7156T blood pressure monitors."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import OmronCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]

type OmronConfigEntry = ConfigEntry[OmronCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: OmronConfigEntry) -> bool:
    coordinator = OmronCoordinator(hass, entry)
    await coordinator.async_start()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: OmronConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: OmronConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
