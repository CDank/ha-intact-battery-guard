"""Config flow: Bluetooth auto-discovery or manual setup."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_ADDRESS,
    CONF_BATTERY_TYPE,
    CONF_KEY,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAC_PREFIX,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .coordinator import BatteryGuardConfigEntry
from .parser import BATTERY_TYPES, parse_key

CONF_NAME = "name"
_MAC_RE = re.compile(r"^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$")


def _normalize_mac(value: str) -> str | None:
    """'50547b815afb' / '50-54-..' -> '50:54:7B:81:5A:FB', or None."""
    hex_only = re.sub(r"[^0-9A-Fa-f]", "", value).upper()
    if len(hex_only) != 12:
        return None
    mac = ":".join(hex_only[i : i + 2] for i in range(0, 12, 2))
    return mac if _MAC_RE.match(mac) else None


def _type_selector() -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=[
                SelectOptionDict(value=str(k), label=v) for k, v in BATTERY_TYPES.items()
            ],
            translation_key="battery_type",
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


class BatteryGuardConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up through the UI."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovery: BluetoothServiceInfoBleak | None = None

    def _known_key(self) -> str | None:
        """Suggest the key of an already configured device."""
        for entry in self._async_current_entries(include_ignore=False):
            if key := entry.data.get(CONF_KEY):
                return key
        return None

    # --- Auto-discovery -------------------------------------------------

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        address = discovery_info.address.upper()
        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()
        self._discovery = discovery_info
        self.context["title_placeholders"] = {"name": f"Battery Guard {address[-5:]}"}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._discovery is not None
        address = self._discovery.address.upper()
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                parse_key(user_input[CONF_KEY])
            except ValueError:
                errors[CONF_KEY] = "invalid_key"
            else:
                return self._create(address, user_input)

        schema = vol.Schema(
            {
                vol.Required(CONF_KEY, default=self._known_key() or vol.UNDEFINED): TextSelector(),
                vol.Required(CONF_BATTERY_TYPE, default="1"): _type_selector(),
                vol.Optional(CONF_NAME): TextSelector(),
            }
        )
        return self.async_show_form(
            step_id="confirm",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            description_placeholders={"address": address},
            errors=errors,
        )

    # --- Manual setup ----------------------------------------------------

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            address = _normalize_mac(user_input[CONF_ADDRESS])
            if address is None:
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                try:
                    parse_key(user_input[CONF_KEY])
                except ValueError:
                    errors[CONF_KEY] = "invalid_key"
            if not errors:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                return self._create(address, user_input)

        seen = bluetooth.async_discovered_service_info(self.hass, connectable=True)
        ranked = sorted(
            seen, key=lambda i: (not i.address.upper().startswith(MAC_PREFIX), i.address)
        )
        options = [
            SelectOptionDict(
                value=info.address.upper(),
                label=f"{info.name or '?'} ({info.address.upper()}, {info.rssi} dBm)",
            )
            for info in ranked
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_ADDRESS): SelectSelector(
                    SelectSelectorConfig(
                        options=options,
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(CONF_KEY, default=self._known_key() or vol.UNDEFINED): TextSelector(),
                vol.Required(CONF_BATTERY_TYPE, default="1"): _type_selector(),
                vol.Optional(CONF_NAME): TextSelector(),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    # --- Reconfigure (change key / battery type without deleting the entry) ---

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                parse_key(user_input[CONF_KEY])
            except ValueError:
                errors[CONF_KEY] = "invalid_key"
            else:
                # The update listener in __init__ reloads the entry afterwards.
                return self.async_update_and_abort(
                    entry,
                    data_updates={
                        CONF_KEY: user_input[CONF_KEY],
                        CONF_BATTERY_TYPE: int(user_input[CONF_BATTERY_TYPE]),
                    },
                    reason="reconfigure_successful",
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_KEY): TextSelector(),
                vol.Required(CONF_BATTERY_TYPE): _type_selector(),
            }
        )
        suggested = user_input or {
            CONF_KEY: entry.data[CONF_KEY],
            CONF_BATTERY_TYPE: str(entry.data[CONF_BATTERY_TYPE]),
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            description_placeholders={"address": entry.data[CONF_ADDRESS]},
            errors=errors,
        )

    def _create(self, address: str, user_input: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(
            title=user_input.get(CONF_NAME) or f"Battery Guard {address[-5:]}",
            data={
                CONF_ADDRESS: address,
                CONF_KEY: user_input[CONF_KEY],
                CONF_BATTERY_TYPE: int(user_input[CONF_BATTERY_TYPE]),
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: BatteryGuardConfigEntry) -> OptionsFlow:
        return BatteryGuardOptionsFlow()


class BatteryGuardOptionsFlow(OptionsFlow):
    """Adjust the polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL])}
            )
        current = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=5,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    )
                }
            ),
        )
