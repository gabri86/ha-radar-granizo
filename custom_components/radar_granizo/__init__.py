"""Radar Granizo Mendoza: avisa si se acerca una tormenta con granizo probable."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, VERSION
from .coordinator import STORE_VERSION, RadarConfigEntry, RadarCoordinator
from .http import async_register_api

PLATFORMS = [Platform.BINARY_SENSOR, Platform.EVENT, Platform.NUMBER, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Publica la tarjeta del mapa y la API que usa."""
    static = f"/{DOMAIN}/{VERSION}"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(static, str(Path(__file__).parent / "frontend"), True)]
    )
    add_extra_js_url(hass, f"{static}/radar-granizo-card.js")
    async_register_api(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RadarConfigEntry) -> bool:
    coordinator = RadarCoordinator(hass, entry)
    await coordinator.async_load_state()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_options_updated))
    coordinator.start_background()
    return True


async def _options_updated(hass: HomeAssistant, entry: RadarConfigEntry) -> None:
    """Recalcula con los nuevos valores, sin volver a descargar nada."""
    await entry.runtime_data.async_recompute()


async def async_unload_entry(hass: HomeAssistant, entry: RadarConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_save_now()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: RadarConfigEntry) -> None:
    """Al borrar la integración, borra también su estado guardado."""
    await Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
