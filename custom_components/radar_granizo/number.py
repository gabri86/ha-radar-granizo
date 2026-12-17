"""Radio y probabilidad mínima, modificables desde cualquier tablero."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CONF_PROBABILITY,
    CONF_RADIUS,
    MAX_PROBABILITY,
    MAX_RADIUS,
    MIN_PROBABILITY,
    MIN_RADIUS,
)
from .coordinator import RadarConfigEntry, RadarCoordinator
from .entity import RadarEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RadarConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities([Radius(c), Probability(c)])


class _Option(RadarEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.SLIDER
    _option: str

    @property
    def available(self) -> bool:
        return True

    async def async_set_native_value(self, value: float) -> None:
        entry = self.coordinator.config_entry
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, self._option: int(value)}
        )


class Radius(_Option):
    _option = CONF_RADIUS
    _attr_native_min_value, _attr_native_max_value, _attr_native_step = MIN_RADIUS, MAX_RADIUS, 5
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_device_class = NumberDeviceClass.DISTANCE

    def __init__(self, coordinator: RadarCoordinator) -> None:
        super().__init__(coordinator, "number", "radio")

    @property
    def native_value(self) -> float:
        return self.coordinator.radius


class Probability(_Option):
    _option = CONF_PROBABILITY
    _attr_native_min_value, _attr_native_max_value = MIN_PROBABILITY, MAX_PROBABILITY
    _attr_native_step = 10
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: RadarCoordinator) -> None:
        super().__init__(coordinator, "number", "probabilidad_minima")

    @property
    def native_value(self) -> float:
        return self.coordinator.probability
