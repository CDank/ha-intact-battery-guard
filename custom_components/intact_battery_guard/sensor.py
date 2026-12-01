"""Battery Guard sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import BatteryGuardConfigEntry, BatteryGuardCoordinator
from .entity import BatteryGuardEntity
from .parser import BatteryGuardData


@dataclass(frozen=True, kw_only=True)
class BatteryGuardSensorDescription(SensorEntityDescription):
    """Sensor description with a value function."""

    value_fn: Callable[[BatteryGuardData], float | int]


SENSORS: tuple[BatteryGuardSensorDescription, ...] = (
    BatteryGuardSensorDescription(
        key="voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda d: d.voltage,
    ),
    BatteryGuardSensorDescription(
        key="soc",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.soc,
    ),
    BatteryGuardSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.temperature,
    ),
    BatteryGuardSensorDescription(
        key="voltage_rises",
        translation_key="voltage_rises",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.voltage_rises,
    ),
    BatteryGuardSensorDescription(
        key="voltage_drops",
        translation_key="voltage_drops",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.voltage_drops,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BatteryGuardConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the sensors."""
    coordinator = entry.runtime_data
    async_add_entities(BatteryGuardSensor(coordinator, d) for d in SENSORS)


class BatteryGuardSensor(BatteryGuardEntity, SensorEntity):
    """One measurement of the Battery Guard."""

    entity_description: BatteryGuardSensorDescription

    def __init__(
        self,
        coordinator: BatteryGuardCoordinator,
        description: BatteryGuardSensorDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | int:
        return self.entity_description.value_fn(self.coordinator.data)
