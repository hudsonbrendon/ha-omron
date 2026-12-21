from __future__ import annotations

import logging
import secrets
from typing import Any

import voluptuous as vol
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback

from . import protocol as p
from .const import CONF_KEY, CONF_MODEL, CONF_SET_CLOCK, DOMAIN
from .coordinator import LocalClient, local_device

_LOGGER = logging.getLogger(__name__)


def _is_omron(info: BluetoothServiceInfoBleak) -> bool:
    return p.MANUFACTURER_ID in info.manufacturer_data or p.parse_name(info.name) is not None


def _title(info: BluetoothServiceInfoBleak) -> str:
    return f"OMRON {p.model_name(info.name) or 'HEM-7156T'}"


async def pair(hass: Any, address: str, key: bytes) -> None:
    """Bond + store our key in the monitor. Only works while it blinks "P"."""
    device = local_device(hass, address)
    if device is None:
        raise p.OmronError("not in range of a local Bluetooth adapter")
    client = await establish_connection(LocalClient, device, "OMRON", pair=True)
    try:
        await p.OmronLink(client).program_key(key)
    finally:
        await client.disconnect()


class OmronConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._found: dict[str, str] = {}
        self._address: str | None = None

    async def async_step_bluetooth(self, discovery_info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        if not _is_omron(discovery_info):
            return self.async_abort(reason="not_supported")
        self._found = {discovery_info.address: _title(discovery_info)}
        self.context["title_placeholders"] = {"name": self._found[discovery_info.address]}
        return await self.async_step_user()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(self._address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return await self.async_step_pair()
        if not self._found:
            current = self._async_current_ids()
            for info in async_discovered_service_info(self.hass, connectable=True):
                if info.address not in current and _is_omron(info):
                    self._found[info.address] = _title(info)
        if not self._found:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(self._found)})
        )

    async def async_step_pair(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            key = secrets.token_bytes(16)
            try:
                await pair(self.hass, self._address, key)
            except (BleakError, TimeoutError, p.OmronError) as err:
                _LOGGER.warning("Pairing %s failed: %s", self._address, err)
                errors["base"] = "pair_failed"
            else:
                info = bluetooth.async_last_service_info(self.hass, self._address, connectable=True)
                return self.async_create_entry(
                    title=self._found.get(self._address, "OMRON HEM-7156T"),
                    data={
                        CONF_ADDRESS: self._address,
                        CONF_KEY: key.hex(),
                        CONF_MODEL: p.model_name(info.name if info else None) or "HEM-7156T",
                    },
                )
        return self.async_show_form(step_id="pair", data_schema=vol.Schema({}), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return OmronOptionsFlow()


class OmronOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_SET_CLOCK, True)
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema({vol.Required(CONF_SET_CLOCK, default=current): bool})
        )
