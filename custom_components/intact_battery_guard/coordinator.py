"""Coordinator: opens a GATT connection per cycle, reads once and disconnects.

Home Assistant (habluetooth) picks the adapter or ESPHome proxy with the best
signal and a free connection slot. Between polls the slot stays free and the
vendor app can connect.
"""

from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import timedelta
import logging

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    BleakNotFoundError,
    establish_connection,
)

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_ADDRESS,
    CONF_BATTERY_TYPE,
    CONF_KEY,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    NOTIFY_TIMEOUT,
    UPDATE_TIMEOUT,
)
from .parser import (
    NOTIFY_UUID,
    SKIP_MEASUREMENTS,
    WRITE_UUID,
    BatteryGuardData,
    build_handshake,
    decrypt_block,
    handshake_plaintext,
    has_valid_header,
    parse_key,
    parse_measurement,
)

_LOGGER = logging.getLogger(__name__)

type BatteryGuardConfigEntry = ConfigEntry[BatteryGuardCoordinator]


class BatteryGuardCoordinator(DataUpdateCoordinator[BatteryGuardData]):
    """Polls the Battery Guard periodically."""

    config_entry: BatteryGuardConfigEntry

    def __init__(self, hass: HomeAssistant, entry: BatteryGuardConfigEntry) -> None:
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.data[CONF_ADDRESS]}",
            update_interval=timedelta(seconds=interval),
        )
        self.address: str = entry.data[CONF_ADDRESS]
        self._key = parse_key(entry.data[CONF_KEY])
        self._battery_type: int = entry.data[CONF_BATTERY_TYPE]
        self._lock = asyncio.Lock()

    def _ble_device(self):
        return bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )

    async def _async_update_data(self) -> BatteryGuardData:
        ble_device = self._ble_device()
        if ble_device is None:
            raise UpdateFailed(
                f"{self.address} is not visible to any adapter/proxy "
                "that supports connections"
            )
        async with self._lock:
            try:
                async with asyncio.timeout(UPDATE_TIMEOUT):
                    return await self._read_once(ble_device)
            except (TimeoutError, BleakError) as err:
                raise UpdateFailed(f"Poll failed: {err!r}") from err

    async def _read_once(self, ble_device) -> BatteryGuardData:
        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                ble_device,
                self.name,
                ble_device_callback=self._ble_device,
                max_attempts=3,
            )
        except BleakNotFoundError as err:
            raise UpdateFailed(f"Device not reachable: {err}") from err

        result: asyncio.Future[BatteryGuardData] = (
            asyncio.get_running_loop().create_future()
        )
        seen = 0
        header_ok = 0
        measurements = 0

        def _on_notify(_char, data: bytearray) -> None:
            nonlocal seen, header_ok, measurements
            seen += 1
            if result.done() or len(data) != 16:
                return
            plain = decrypt_block(self._key, bytes(data))
            parsed = parse_measurement(plain)
            if has_valid_header(plain):
                header_ok += 1
            if parsed is not None:
                measurements += 1
            _LOGGER.debug(
                "%s notification #%d plain=%s (%s)",
                self.address,
                seen,
                plain.hex(" "),
                "measurement"
                if parsed is not None
                else "ack/other"
                if has_valid_header(plain)
                else "invalid header",
            )
            if parsed is not None and measurements > SKIP_MEASUREMENTS:
                result.set_result(parsed)

        try:
            await client.start_notify(NOTIFY_UUID, _on_notify)
            if _LOGGER.isEnabledFor(logging.DEBUG):
                char = client.services.get_characteristic(WRITE_UUID)
                _LOGGER.debug(
                    "%s write characteristic properties=%s, battery type=0x%02X",
                    self.address,
                    char.properties if char else "not found",
                    self._battery_type,
                )
            await asyncio.sleep(0.1)  # the reference firmware also pauses here
            plain = handshake_plaintext(self._battery_type)
            for index, command in enumerate(build_handshake(self._key, self._battery_type), 1):
                _LOGGER.debug("%s handshake write #%d plain=%s", self.address, index, plain[index - 1].hex(" "))
                await client.write_gatt_char(WRITE_UUID, command, response=False)
                await asyncio.sleep(0.05)
            try:
                async with asyncio.timeout(NOTIFY_TIMEOUT):
                    return await result
            except TimeoutError as err:
                if header_ok == 0:
                    raise UpdateFailed(
                        "No frame with a valid header - wrong AES key?"
                    ) from err
                raise UpdateFailed(
                    f"No measurement frame received ({seen} notifications)"
                ) from err
        finally:
            await self._close(client)

    @staticmethod
    async def _close(client: BleakClient) -> None:
        with suppress(BleakError, TimeoutError, EOFError):
            await client.stop_notify(NOTIFY_UUID)
        with suppress(BleakError, TimeoutError, EOFError):
            await client.disconnect()
