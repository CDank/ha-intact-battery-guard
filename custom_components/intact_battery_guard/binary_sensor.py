"""Binary sensor: charging voltage detected."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import BatteryGuardConfigEntry, BatteryGuardCoordinator
from .entity import BatteryGuardEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BatteryGuardConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([BatteryGuardCharging(entry.runtime_data)])


class BatteryGuardCharging(BatteryGuardEntity, BinarySensorEntity):
    """On when the voltage is above roughly 13.3 V (alternator or charger)."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, coordinator: BatteryGuardCoordinator) -> None:
        super().__init__(coordinator, "charging")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.charging
