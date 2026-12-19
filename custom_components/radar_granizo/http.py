"""API interna que usa la tarjeta del mapa."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

import voluptuous as vol
from aiohttp import web

from homeassistant.components import websocket_api
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from . import radar
from .const import DOMAIN
from .coordinator import RadarCoordinator

_STAMP = "%Y%m%d%H%M%S"


@callback
def _coordinator(hass: HomeAssistant) -> RadarCoordinator | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


@callback
def async_register_api(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_subscribe)
    hass.http.register_view(FrameView)


@callback
def _payload(coordinator: RadarCoordinator) -> dict[str, Any]:
    data = coordinator.data
    lat, lon = coordinator.location
    return {
        "bounds": [[radar.SOUTH, radar.WEST], [radar.NORTH, radar.EAST]],
        "home": [lat, lon],
        "radius": coordinator.radius,
        "status": data.status,
        "time": data.time.isoformat() if data.time else None,
        "eta": data.eta,
        "cells": [asdict(c) for c in data.cells] if data.fresh else [],
        "main": data.cells.index(data.main) if data.fresh and data.main in data.cells else 0,
        "frames": {
            kind: [w.strftime(_STAMP) for w in sorted(frames)]
            for kind, frames in coordinator.frames.items()
        },
    }


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Envía la situación actual y cada cambio."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_ready", "La integración no está lista")
        return

    @callback
    def push() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], _payload(coordinator)))

    connection.subscriptions[msg["id"]] = coordinator.async_add_listener(push)
    connection.send_result(msg["id"])
    push()


class FrameView(HomeAssistantView):
    """Entrega una imagen del radar ya descargada (requiere sesión iniciada)."""

    url = f"/api/{DOMAIN}/{{kind}}/{{stamp}}.png"
    name = f"api:{DOMAIN}:frame"

    async def get(self, request: web.Request, kind: str, stamp: str) -> web.Response:
        coordinator = _coordinator(request.app["hass"])
        try:
            when = datetime.strptime(stamp, _STAMP).replace(tzinfo=UTC)
        except ValueError:
            return web.Response(status=HTTPStatus.BAD_REQUEST)
        frame = coordinator.frames.get(kind, {}).get(when) if coordinator else None
        if frame is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(
            body=frame.png,
            content_type="image/png",
            headers={"Cache-Control": "private, max-age=3600"},
        )
