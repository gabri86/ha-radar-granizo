"""Avisos de granizo.

No usan la clase "safety" a propósito: Home Assistant mostraría "Seguro" cuando
están apagados, y que no se detecte granizo no garantiza que no haya peligro.
"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RadarConfigEntry, RadarCoordinator
from .entity import FreshEntity, RadarEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: RadarConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities([InRadius(c), Incoming(c), Stale(c)])


class InRadius(FreshEntity, BinarySensorEntity):
    """Hay granizo probable dentro del radio (no depende del pronóstico)."""

    def __init__(self, coordinator: RadarCoordinator) -> None:
        super().__init__(coordinator, "binary_sensor", "en_radio")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.in_radius


class Incoming(FreshEntity, BinarySensorEntity):
    """La trayectoria estimada pasa por la ubicación."""

    def __init__(self, coordinator: RadarCoordinator) -> None:
        super().__init__(coordinator, "binary_sensor", "viene_hacia_casa")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.incoming


class Stale(RadarEntity, BinarySensorEntity):
    """El radar dejó de publicar imágenes."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: RadarCoordinator) -> None:
        super().__init__(coordinator, "binary_sensor", "radar_sin_datos")

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return not self.coordinator.data.fresh
