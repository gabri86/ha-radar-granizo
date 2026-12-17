"""Entidad base."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN, WEB_URL
from .coordinator import RadarCoordinator


class RadarEntity(CoordinatorEntity[RadarCoordinator]):
    """Base común: todas cuelgan de un solo dispositivo."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(self, coordinator: RadarCoordinator, platform: str, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{key}"
        self._attr_translation_key = key
        self.entity_id = f"{platform}.{DOMAIN}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.config_entry.entry_id)},
            name="Radar Granizo",
            manufacturer="Contingencias Climáticas de Mendoza (no oficial)",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=WEB_URL,
        )


class FreshEntity(RadarEntity):
    """Se vuelve "no disponible" si el radar deja de publicar imágenes."""

    @property
    def available(self) -> bool:
        # No depende de la última consulta: lo que vale es la edad de la imagen.
        return self.coordinator.data is not None and self.coordinator.data.fresh
