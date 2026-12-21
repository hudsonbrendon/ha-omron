from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import OmronConfigEntry
from .coordinator import OmronCoordinator, bp_category
from .entity import OmronEntity

DIAG = EntityCategory.DIAGNOSTIC
TS = SensorDeviceClass.TIMESTAMP
CATEGORIES = ["normal", "elevada", "hipertensao_1", "hipertensao_2", "crise"]


def _ts(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _last(field: str) -> Callable[[OmronCoordinator], Any]:
    return lambda c: c.latest[field] if c.latest else None


@dataclass(frozen=True, kw_only=True)
class OmronSensorDescription(SensorEntityDescription):
    value: Callable[[OmronCoordinator], Any]


SENSORS = (
    OmronSensorDescription(
        key="systolic", native_unit_of_measurement="mmHg", state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:heart-pulse", value=_last("systolic"),
    ),
    OmronSensorDescription(
        key="diastolic", native_unit_of_measurement="mmHg", state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:heart-pulse", value=_last("diastolic"),
    ),
    OmronSensorDescription(
        key="pulse", native_unit_of_measurement="bpm", state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:heart", value=_last("pulse"),
    ),
    OmronSensorDescription(
        key="mean_arterial_pressure", native_unit_of_measurement="mmHg", state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0, icon="mdi:heart-pulse",
        value=lambda c: round(c.latest["diastolic"] + (c.latest["systolic"] - c.latest["diastolic"]) / 3, 1)
        if c.latest else None,
    ),
    OmronSensorDescription(
        key="category", device_class=SensorDeviceClass.ENUM, options=CATEGORIES, icon="mdi:clipboard-pulse",
        value=lambda c: bp_category(c.latest["systolic"], c.latest["diastolic"]) if c.latest else None,
    ),
    OmronSensorDescription(key="measured_at", device_class=TS, value=lambda c: _ts(c.latest and c.latest["time"])),
    OmronSensorDescription(
        key="records", state_class=SensorStateClass.TOTAL, icon="mdi:database", value=lambda c: len(c.records),
    ),
    OmronSensorDescription(
        key="on_device", entity_category=DIAG, icon="mdi:memory", value=lambda c: c.data.get("on_device"),
    ),
    OmronSensorDescription(
        key="last_sync", device_class=TS, entity_category=DIAG, value=lambda c: _ts(c.data.get("last_sync")),
    ),
    OmronSensorDescription(
        key="device_time", device_class=TS, entity_category=DIAG, value=lambda c: _ts(c.data.get("device_time")),
    ),
    OmronSensorDescription(
        key="rssi", device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT, entity_category=DIAG,
        entity_registry_enabled_default=False, value=lambda c: c.data.get("rssi"),
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: OmronConfigEntry, add: AddEntitiesCallback) -> None:
    add(OmronSensor(entry.runtime_data, d) for d in SENSORS)


class OmronSensor(OmronEntity, SensorEntity):
    entity_description: OmronSensorDescription

    def __init__(self, coordinator: OmronCoordinator, description: OmronSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        key = self.entity_description.key
        if key == "systolic" and (rec := self.coordinator.latest):
            return {k: rec[k] for k in ("time", "irregular_heartbeat", "body_movement", "cuff_flag", "sequence")}
        if key == "last_sync":
            return {k: self.coordinator.data.get(k) for k in ("last_error", "unsent", "clock_set")}
        if key == "records":
            return {"ultimas": [
                {k: r[k] for k in ("time", "systolic", "diastolic", "pulse", "irregular_heartbeat", "body_movement")}
                for r in self.coordinator.records[-10:]
            ]}
        return None
