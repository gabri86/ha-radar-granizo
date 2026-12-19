"""Sensores de la célula principal (la que viene hacia casa, o la más cercana)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfLength,
    UnitOfSpeed,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RadarConfigEntry, RadarCoordinator, RadarData
from .entity import FreshEntity, RadarEntity
from .radar import Cell, cardinal


@dataclass(frozen=True, kw_only=True)
class RadarSensorDescription(SensorEntityDescription):
    value: Callable[[RadarData], float | str | None]


def _near(fn: Callable[[Cell], float | str | None]) -> Callable[[RadarData], float | str | None]:
    return lambda data: fn(data.main) if data.main else None


SENSORS = (
    RadarSensorDescription(
        key="distancia",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=_near(lambda c: c.distance),
    ),
    RadarSensorDescription(key="direccion", value=_near(lambda c: cardinal(c.bearing))),
    RadarSensorDescription(
        key="rumbo", value=_near(lambda c: None if c.heading is None else cardinal(c.heading))
    ),
    RadarSensorDescription(
        key="velocidad",
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        device_class=SensorDeviceClass.SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=_near(lambda c: c.speed),
    ),
    RadarSensorDescription(
        key="probabilidad",
        native_unit_of_measurement=PERCENTAGE,
        value=_near(lambda c: c.probability),
    ),
    RadarSensorDescription(
        key="tormentas_en_radio",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda data: data.count_in_radius,
    ),
    RadarSensorDescription(
        key="llegada",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        suggested_display_precision=0,
        value=lambda data: data.eta,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: RadarConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities([Status(c), LastImage(c), *(RadarSensor(c, d) for d in SENSORS)])


class RadarSensor(FreshEntity, SensorEntity):
    """Un dato de la célula principal: la que viene y llega antes, o la más cercana."""

    entity_description: RadarSensorDescription

    def __init__(self, coordinator: RadarCoordinator, description: RadarSensorDescription) -> None:
        super().__init__(coordinator, "sensor", description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | str | None:
        return self.entity_description.value(self.coordinator.data)


class Status(RadarEntity, SensorEntity):
    """Resumen en una palabra. Siempre disponible, para poder decir "sin datos"."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["sin_datos", "sin_granizo", "lejos", "en_radio", "viene", "encima"]

    def __init__(self, coordinator: RadarCoordinator) -> None:
        super().__init__(coordinator, "sensor", "estado")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        return self.coordinator.data.status


class LastImage(RadarEntity, SensorEntity):
    """Hora de la última imagen."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: RadarCoordinator) -> None:
        super().__init__(coordinator, "sensor", "ultima_imagen")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.data.time
