"""Base class for Battery Guard entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import BatteryGuardCoordinator


class BatteryGuardEntity(CoordinatorEntity[BatteryGuardCoordinator]):
    """Shared device information."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BatteryGuardCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address)},
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            manufacturer="intAct",
            model="Battery-Guard",
            name=coordinator.config_entry.title,
        )
