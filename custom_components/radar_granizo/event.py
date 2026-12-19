"""Un aviso por cada célula que viene hacia la ubicación o llega encima."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import RadarConfigEntry, RadarCoordinator
from .entity import RadarEntity
from .radar import Cell, cardinal


async def async_setup_entry(
    hass: HomeAssistant, entry: RadarConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([Alert(entry.runtime_data)])


class Alert(RadarEntity, EventEntity):
    """Se dispara una sola vez por célula: "viene" y, si llega, "encima".

    Si llega otra tormenta mientras la primera sigue viniendo, se dispara de nuevo.
    """

    _attr_event_types = ["viene", "encima"]

    def __init__(self, coordinator: RadarCoordinator) -> None:
        super().__init__(coordinator, "event", "aviso")

    @property
    def available(self) -> bool:
        return True

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._fire()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._fire()
        super()._handle_coordinator_update()

    @callback
    def _fire(self) -> None:
        data = self.coordinator.data
        if not data or not data.fresh:
            return
        for kind, cell in data.events:
            self._trigger_event(kind, _attributes(cell))
        data.events = []
        self.async_write_ha_state()


def _attributes(c: Cell) -> dict:
    return {
        "celula": c.id,
        "distancia": c.distance,
        "direccion": cardinal(c.bearing),
        "rumbo": None if c.heading is None else cardinal(c.heading),
        "velocidad": c.speed,
        "probabilidad": c.probability,
        "llegada": c.eta,
        "latitud": c.lat,
        "longitud": c.lon,
    }
