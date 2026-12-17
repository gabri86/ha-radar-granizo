"""Configuración desde la interfaz."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    LocationSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import (
    CONF_PROBABILITY,
    CONF_RADIUS,
    DEFAULT_PROBABILITY,
    DEFAULT_RADIUS,
    DOMAIN,
    MAX_PROBABILITY,
    MAX_RADIUS,
    MIN_PROBABILITY,
    MIN_RADIUS,
)
from .radar import inside


def _slider(low: int, high: int, step: int, unit: str) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=low, max=high, step=step, unit_of_measurement=unit, mode=NumberSelectorMode.SLIDER
        )
    )


def _schema(hass: HomeAssistant, current: dict[str, Any]) -> vol.Schema:
    location = {
        "latitude": current.get(CONF_LATITUDE, hass.config.latitude),
        "longitude": current.get(CONF_LONGITUDE, hass.config.longitude),
    }
    return vol.Schema(
        {
            vol.Required(CONF_LOCATION, default=location): LocationSelector(),
            vol.Required(CONF_RADIUS, default=current.get(CONF_RADIUS, DEFAULT_RADIUS)): _slider(
                MIN_RADIUS, MAX_RADIUS, 5, "km"
            ),
            vol.Required(
                CONF_PROBABILITY, default=current.get(CONF_PROBABILITY, DEFAULT_PROBABILITY)
            ): _slider(MIN_PROBABILITY, MAX_PROBABILITY, 10, "%"),
        }
    )


def _options(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        CONF_LATITUDE: user_input[CONF_LOCATION]["latitude"],
        CONF_LONGITUDE: user_input[CONF_LOCATION]["longitude"],
        CONF_RADIUS: int(user_input[CONF_RADIUS]),
        CONF_PROBABILITY: int(user_input[CONF_PROBABILITY]),
    }


class RadarConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ubicación, radio y probabilidad mínima."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> RadarOptionsFlow:
        return RadarOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        current: dict[str, Any] = {}
        if user_input is not None:
            current = _options(user_input)
            if inside(current[CONF_LATITUDE], current[CONF_LONGITUDE]):
                return self.async_create_entry(
                    title="Radar Granizo Mendoza", data={}, options=current
                )
            errors[CONF_LOCATION] = "outside"
        return self.async_show_form(
            step_id="user", data_schema=_schema(self.hass, current), errors=errors
        )


class RadarOptionsFlow(OptionsFlow):
    """Los mismos valores, después de instalada."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        current = dict(self.config_entry.options)
        if user_input is not None:
            current = _options(user_input)
            if inside(current[CONF_LATITUDE], current[CONF_LONGITUDE]):
                return self.async_create_entry(data=current)
            errors[CONF_LOCATION] = "outside"
        return self.async_show_form(
            step_id="init", data_schema=_schema(self.hass, current), errors=errors
        )
