"""Sensor platform for the IDSJMK integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.loader import async_get_integration
from homeassistant.const import UnitOfTime

from .const import CONF_DIRECTION_NAME, CONF_LINE, CONF_STOP_ID, DOMAIN
from .coordinator import IdsjmkDataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the delay sensor for a config entry."""
    coordinator: IdsjmkDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    integration = await async_get_integration(hass, DOMAIN)
    async_add_entities([IdsjmkDelaySensor(coordinator, entry, integration.version)])


class IdsjmkDelaySensor(CoordinatorEntity[IdsjmkDataUpdateCoordinator], SensorEntity):
    """Delay (in minutes) of the next vehicle of a line heading to a given stop."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_icon = "mdi:bus-clock"
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: IdsjmkDataUpdateCoordinator,
        entry: ConfigEntry,
        version: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._line = int(entry.data[CONF_LINE])
        self._stop_id = int(entry.data[CONF_STOP_ID])
        self._direction_name = entry.data.get(CONF_DIRECTION_NAME)
        self._attr_unique_id = f"{self._line}_{self._stop_id}_delay"
        self._attr_name = "Delay"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(self._line))},
            name=f"IDSJMK line {self._line}",
            manufacturer="IDSJMK",
            sw_version=version,
        )

    def _matching_cars(self) -> list[dict[str, Any]]:
        """Return cars whose final stop is the configured stop."""
        return [
            car
            for car in self.coordinator.data.get("cars", [])
            if car.get("finalStop", {}).get("id") == self._stop_id
        ]

    @property
    def native_value(self) -> int | None:
        """Return the delay of the first car heading to the stop, if any."""
        cars = self._matching_cars()
        if not cars:
            return None
        return cars[0].get("delayInMins")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose additional details about the line and the matched car."""
        data = self.coordinator.data or {}
        cars = self._matching_cars()
        car = cars[0] if cars else {}
        direction = None
        if car:
            destination = car.get("finalStop", {}).get("fullName")
            direction = f"{data.get('lineName', self._line)} → {destination}"
        return {
            "line": self._line,
            "stop_id": self._stop_id,
            "direction": direction,
            "direction_name": self._direction_name,
            "stop_name": car.get("finalStop", {}).get("fullName"),
            "car_number": car.get("carNum"),
            "last_stop": car.get("lastStop", {}).get("fullName"),
            "cars_to_stop": len(cars),
            "average_delay": data.get("averageDelay"),
            "median_delay": data.get("medianDelay"),
            "line_color": data.get("color"),
        }
