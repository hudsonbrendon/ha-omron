from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_MODEL, DOMAIN
from .coordinator import OmronCoordinator


class OmronEntity(CoordinatorEntity[OmronCoordinator]):
    """The monitor is off almost all the time: entities keep the last synced reading."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: OmronCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.address}_{key}"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            identifiers={(DOMAIN, coordinator.address)},
            manufacturer="OMRON",
            model=coordinator.config_entry.data.get(CONF_MODEL) or "HEM-7156T",
            name=coordinator.name,
        )
