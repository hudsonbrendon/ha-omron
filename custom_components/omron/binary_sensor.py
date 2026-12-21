from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import OmronConfigEntry
from .entity import OmronEntity

# key in the record -> icon
FLAGS = {"irregular_heartbeat": "mdi:heart-flash", "body_movement": "mdi:run"}


async def async_setup_entry(hass: HomeAssistant, entry: OmronConfigEntry, add: AddEntitiesCallback) -> None:
    add(OmronFlag(entry.runtime_data, key) for key in FLAGS)


class OmronFlag(OmronEntity, BinarySensorEntity):
    """Flags of the latest reading (on = the monitor showed the warning icon)."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self._key = key
        self._attr_icon = FLAGS[key]

    @property
    def is_on(self) -> bool | None:
        rec = self.coordinator.latest
        return rec[self._key] if rec else None
