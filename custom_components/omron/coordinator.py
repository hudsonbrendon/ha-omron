"""Coordinator: the monitor only advertises right after a measurement (or when its Bluetooth
button is pressed), so every advertisement burst triggers one connect -> read all -> set clock."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from datetime import datetime
from typing import Any

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection
from habluetooth import BaseHaRemoteScanner
from habluetooth.usage import (
    ORIGINAL_BLEAK_RETRY_CONNECTOR_CLIENT_WITH_SERVICE_CACHE as LocalClient,
)
from homeassistant.components import bluetooth
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import protocol as p
from .const import (
    CONF_KEY,
    CONF_SET_CLOCK,
    DOMAIN,
    EVENT_MEASUREMENT,
    MAX_RECORDS,
    RETRY_SECONDS,
    SYNC_COOLDOWN,
)

_LOGGER = logging.getLogger(__name__)

# statistic suffix, record field, unit, name
STATS = (
    ("systolic", "systolic", "mmHg", "Systolic pressure"),
    ("diastolic", "diastolic", "mmHg", "Diastolic pressure"),
    ("pulse", "pulse", "bpm", "Pulse"),
)



def local_device(hass: HomeAssistant, address: str) -> BLEDevice | None:
    """The monitor's BLE device as seen by a local adapter.

    The bond (and so the link encryption the monitor insists on) lives in BlueZ, so an
    ESPHome proxy can never talk to it. HA's client wrapper picks the path by RSSI and
    would happily choose a proxy, hence LocalClient (plain bleak) on a local device.
    ponytail: bypasses HA's connection-slot accounting; fine for one short session.
    """
    local = [
        d
        for d in bluetooth.async_scanner_devices_by_address(hass, address, connectable=True)
        if not isinstance(d.scanner, BaseHaRemoteScanner)
    ]
    return max(local, key=lambda d: d.advertisement.rssi).ble_device if local else None

class OmronCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Everything known about one monitor; records survive restarts via Store."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=entry.title, config_entry=entry)
        self.address: str = entry.data[CONF_ADDRESS]
        self.key = bytes.fromhex(entry.data[CONF_KEY])
        self.slug = self.address.replace(":", "").lower()
        self.data = {}
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}_{self.slug}")
        self._lock = asyncio.Lock()
        self._next_try = 0.0

    @property
    def records(self) -> list[dict[str, Any]]:
        return self.data.get("records", [])

    @property
    def latest(self) -> dict[str, Any] | None:
        return self.records[-1] if self.records else None

    async def async_start(self) -> None:
        self.data = await self._store.async_load() or {"records": []}
        if self.records:  # idempotent; keeps statistics complete if they were cleared or renamed
            self._import_statistics()
        self.config_entry.async_on_unload(
            bluetooth.async_register_callback(
                self.hass,
                self._on_advertisement,
                bluetooth.BluetoothCallbackMatcher(address=self.address, connectable=True),
                bluetooth.BluetoothScanningMode.ACTIVE,
            )
        )

    @callback
    def _on_advertisement(self, info: bluetooth.BluetoothServiceInfoBleak, _change: bluetooth.BluetoothChange) -> None:
        adv = p.parse_advertisement(info.manufacturer_data.get(p.MANUFACTURER_ID, b""))
        self.async_set_updated_data({**self.data, "rssi": info.rssi, "last_seen": dt_util.utcnow(), **adv})
        if self._lock.locked() or time.monotonic() < self._next_try or adv.get("pairing_mode"):
            return
        self._next_try = time.monotonic() + RETRY_SECONDS
        self.config_entry.async_create_background_task(self.hass, self.async_sync(), "omron_sync")

    async def async_sync(self) -> None:
        async with self._lock:
            device = local_device(self.hass, self.address)
            if device is None:
                return
            try:
                client = await establish_connection(
                    LocalClient,
                    device,
                    self.name,
                    ble_device_callback=lambda: local_device(self.hass, self.address) or device,
                )
                try:
                    now = dt_util.now().replace(tzinfo=None) if self.config_entry.options.get(CONF_SET_CLOCK, True) else None
                    info, measurements = await p.OmronLink(client).sync(self.key, now)
                finally:
                    await client.disconnect()
            except (BleakError, TimeoutError, p.OmronError) as err:
                _LOGGER.warning("Sync with %s failed: %s", self.address, err)
                self.async_set_updated_data({**self.data, "last_error": str(err)})
                return
        self._next_try = time.monotonic() + SYNC_COOLDOWN
        await self._merge(info, measurements)

    async def _merge(self, info: dict[str, Any], measurements: list[p.Measurement]) -> None:
        known = {r["key"] for r in self.records}
        tz = dt_util.get_default_time_zone()
        new = []
        for m in measurements:
            if m.key in known:
                continue
            rec = m.as_dict() | {"key": m.key}
            if m.time:
                rec["time"] = m.time.replace(tzinfo=tz).isoformat()
            new.append(rec)
        records = sorted([*self.records, *new], key=lambda r: (r["time"] or "", r["sequence"]))[-MAX_RECORDS:]
        device_time: datetime | None = info.get("device_time")
        data = {
            **self.data,
            "records": records,
            "on_device": len(measurements),
            "unsent": info.get("unsent"),
            "device_time": device_time.replace(tzinfo=tz).isoformat() if device_time else None,
            "clock_set": info["time_set"].replace(tzinfo=tz).isoformat() if info.get("time_set") else None,
            "last_sync": dt_util.utcnow().isoformat(),
            "last_error": info.get("clock_error"),
        }
        self.async_set_updated_data(data)
        await self._store.async_save({k: v for k, v in data.items() if k != "last_seen"})
        for rec in sorted(new, key=lambda r: r["time"] or ""):
            self.hass.bus.async_fire(EVENT_MEASUREMENT, {"address": self.address, **rec})
        if new:
            self._import_statistics()
        _LOGGER.debug("Synced %s: %d records, %d new", self.address, len(measurements), len(new))

    def _import_statistics(self) -> None:
        """Hourly mean/min/max at the real measurement time, so graphs don't show sync time."""
        buckets: dict[datetime, list[dict[str, Any]]] = defaultdict(list)
        for rec in self.records:
            if rec["time"]:
                start = dt_util.as_utc(datetime.fromisoformat(rec["time"])).replace(minute=0, second=0, microsecond=0)
                buckets[start].append(rec)
        for suffix, field, unit, name in STATS:
            meta = StatisticMetaData(
                mean_type=StatisticMeanType.ARITHMETIC,
                has_sum=False,
                name=f"{self.name} {name}",
                source=DOMAIN,
                statistic_id=f"{DOMAIN}:{self.slug}_{suffix}",
                unit_class=None,
                unit_of_measurement=unit,
            )
            stats = []
            for start, recs in sorted(buckets.items()):
                vals = [r[field] for r in recs]
                stats.append(
                    StatisticData(start=start, mean=sum(vals) / len(vals), min=min(vals), max=max(vals), state=vals[-1])
                )
            async_add_external_statistics(self.hass, meta, stats)


def bp_category(sys_: int, dia: int) -> str:
    """AHA/ACC 2017 categories (the ones OMRON connect shows for the US region)."""
    if sys_ > 180 or dia > 120:
        return "crisis"
    if sys_ >= 140 or dia >= 90:
        return "stage_2"
    if sys_ >= 130 or dia >= 80:
        return "stage_1"
    if sys_ >= 120:
        return "elevated"
    return "normal"

