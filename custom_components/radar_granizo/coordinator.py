"""Descarga las imágenes del radar y calcula el riesgo para la ubicación."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import partial

import aiohttp
import numpy as np

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import radar
from .const import (
    CLUTTER_EVERY,
    CLUTTER_SAMPLES,
    CONF_PROBABILITY,
    CONF_RADIUS,
    DEFAULT_PROBABILITY,
    DEFAULT_RADIUS,
    DOMAIN,
    HISTORY,
    HOLD,
    SCAN_INTERVAL,
    STALE_AFTER,
    WEB_URL,
)

_LOGGER = logging.getLogger(__name__)
# Otro aviso "viene" a menos de esta distancia y tiempo de uno anterior se considera repetido.
REPEAT_KM = 15.0
REPEAT_WINDOW = timedelta(minutes=30)
STORE_VERSION = 1
_FILE_RE = re.compile(r"^(\d{6})_(dbz|granizo)\.png$")
_MAX_BYTES = 3_000_000
DBZ, HAIL = "dbz", "granizo"

type RadarConfigEntry = ConfigEntry[RadarCoordinator]
type Frames = dict[datetime, str]


@dataclass
class Frame:
    """Una imagen descargada y su lectura."""

    png: bytes
    grid: np.ndarray


@dataclass
class RadarData:
    """Situación vista desde la ubicación elegida."""

    time: datetime | None = None
    cells: list[radar.Cell] = field(default_factory=list)
    in_radius: bool = False
    incoming: bool = False
    eta: float | None = None
    main: radar.Cell | None = None
    count_in_radius: int = 0
    # Avisos nuevos de esta actualización: ("viene" | "encima", célula).
    events: list[tuple[str, radar.Cell]] = field(default_factory=list)

    @property
    def fresh(self) -> bool:
        return self.time is not None and dt_util.utcnow() - self.time <= STALE_AFTER


    @property
    def status(self) -> str:
        if not self.fresh:
            return "sin_datos"
        if self.cells and self.cells[0].distance <= 3:
            return "encima"
        if self.incoming:
            return "viene"
        if self.in_radius:
            return "en_radio"
        return "lejos" if self.cells else "sin_granizo"


def parse_list(payload: object) -> dict[str, Frames]:
    """Ordena por fecha los archivos publicados. Ignora nombres inesperados."""
    found: dict[str, Frames] = {DBZ: {}, HAIL: {}}
    if not isinstance(payload, dict):
        raise UpdateFailed("La lista de imágenes del radar cambió de formato")
    for folder, names in payload.items():
        if not re.fullmatch(r"\d{8}", str(folder)) or not isinstance(names, list):
            continue
        for name in names:
            if match := _FILE_RE.match(str(name)):
                try:
                    when = datetime.strptime(folder + match[1], "%Y%m%d%H%M%S")
                except ValueError:
                    continue
                found[match[2]][when.replace(tzinfo=UTC)] = f"{folder}/{name}"
    return {kind: dict(sorted(frames.items())) for kind, frames in found.items()}


class RadarCoordinator(DataUpdateCoordinator[RadarData]):
    """Revisa cada 2 minutos si hay imágenes nuevas."""

    config_entry: RadarConfigEntry

    def __init__(self, hass: HomeAssistant, entry: RadarConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL
        )
        self._session = async_get_clientsession(hass)
        self.frames: dict[str, dict[datetime, Frame]] = {DBZ: {}, HAIL: {}}
        self._listed: dict[str, Frames] = {DBZ: {}, HAIL: {}}
        self._etag: str | None = None
        self._clutter: np.ndarray | None = None
        self._clutter_at: datetime | None = None
        self._cache: dict[tuple, list[radar.Cell]] = {}
        self._bad: set[str] = set()
        self._lock = asyncio.Lock()
        self._filling = False
        self._failing = False
        # Seguimiento de células: (hora, x km, y km, vx, vy km/min, id).
        self._known: list[tuple[datetime, float, float, float, float, int]] = []
        self._next_id = 1
        self._alerted: dict[int, set[str]] = {}
        self._hit_frames: dict[int, set[datetime]] = {}
        self._spots: list[tuple[datetime, float, float]] = []  # dónde se avisó "viene"
        # Lo anterior se guarda en disco para no repetir avisos al reiniciar o actualizar.
        self._store: Store[dict] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._saved: dict | None = None

    # --- Estado guardado ----------------------------------------------------

    async def async_load_state(self) -> None:
        """Recupera las tormentas seguidas y avisadas antes de un reinicio."""
        try:
            saved = await self._store.async_load()
        except (OSError, ValueError) as err:
            _LOGGER.warning("No se pudo leer el estado guardado: %s", err)
            return
        if not isinstance(saved, dict):
            return
        cutoff = dt_util.utcnow() - HISTORY
        try:
            known = [
                (datetime.fromisoformat(t), x, y, vx, vy, int(i))
                for t, x, y, vx, vy, i in saved.get("known", [])
            ]
            self._known = [k for k in known if k[0] >= cutoff]
            live = {k[5] for k in self._known}
            self._alerted = {
                int(i): set(kinds) for i, kinds in saved.get("alerted", {}).items() if int(i) in live
            }
            self._hit_frames = {
                int(i): {datetime.fromisoformat(t) for t in times}
                for i, times in saved.get("hits", {}).items()
                if int(i) in live
            }
            self._spots = [
                (datetime.fromisoformat(t), x, y)
                for t, x, y in saved.get("spots", [])
                if datetime.fromisoformat(t) >= dt_util.utcnow() - REPEAT_WINDOW
            ]
            self._next_id = max(int(saved.get("next_id", 1)), max(live, default=0) + 1)
        except (TypeError, ValueError) as err:
            _LOGGER.warning("Estado guardado inválido, se ignora: %s", err)
            self._known, self._alerted, self._hit_frames, self._spots = [], {}, {}, []

    async def async_save_now(self) -> None:
        """Guarda ya, sin demora (al descargar la integración o apagar Home Assistant)."""
        await self._store.async_save(self._snapshot())

    def _snapshot(self) -> dict:
        return {
            "known": [(t.isoformat(), x, y, vx, vy, i) for t, x, y, vx, vy, i in self._known],
            "alerted": {str(i): sorted(k) for i, k in self._alerted.items()},
            "hits": {str(i): sorted(t.isoformat() for t in ts) for i, ts in self._hit_frames.items()},
            "spots": [(t.isoformat(), x, y) for t, x, y in self._spots],
            "next_id": self._next_id,
        }

    @callback
    def _save_state(self) -> None:
        """Guarda con demora, solo si cambió algo (cuida las tarjetas SD)."""
        snapshot = self._snapshot()
        if snapshot == self._saved:
            return
        self._saved = snapshot
        self._store.async_delay_save(self._snapshot, 30)

    # --- Opciones ----------------------------------------------------------

    @property
    def location(self) -> tuple[float, float]:
        options = self.config_entry.options
        return (
            options.get(CONF_LATITUDE, self.hass.config.latitude),
            options.get(CONF_LONGITUDE, self.hass.config.longitude),
        )

    @property
    def radius(self) -> float:
        return float(self.config_entry.options.get(CONF_RADIUS, DEFAULT_RADIUS))

    @property
    def probability(self) -> int:
        return int(self.config_entry.options.get(CONF_PROBABILITY, DEFAULT_PROBABILITY))

    # --- Descarga ----------------------------------------------------------

    async def _get(self, path: str, headers: dict | None = None) -> tuple[int, bytes, str | None]:
        async with self._session.get(
            WEB_URL + path, headers=headers, timeout=aiohttp.ClientTimeout(total=25)
        ) as resp:
            if resp.status == 304:
                return 304, b"", None
            resp.raise_for_status()
            body = await resp.read()
            if len(body) > _MAX_BYTES:
                raise aiohttp.ClientPayloadError("respuesta demasiado grande")
            return resp.status, body, resp.headers.get("ETag")

    async def _refresh_list(self) -> None:
        headers = {"If-None-Match": self._etag} if self._etag else None
        status, body, etag = await self._get("file_list.json", headers)
        if status != 304:
            self._listed = parse_list(await self.hass.async_add_executor_job(json.loads, body))
            self._etag = etag

    async def _download(self, kind: str, when: datetime, path: str) -> None:
        if when in self.frames[kind] or path in self._bad:
            return
        _, png, _ = await self._get(path)
        reader = radar.storm_grid if kind == DBZ else radar.hail_points
        try:
            grid = await self.hass.async_add_executor_job(reader, png)
        except radar.RadarFormatError as err:
            # Una imagen rota se saltea; si lo son todas, los datos quedan viejos
            # y las alertas pasan a "no disponible".
            if len(self._bad) > 500:
                self._bad.clear()
            self._bad.add(path)
            _LOGGER.warning("No se pudo leer la imagen %s del radar: %s", path, err)
            return
        self.frames[kind][when] = Frame(png, grid)

    async def _download_since(self, start: datetime) -> list[BaseException]:
        """Baja lo que falta desde una hora, de a pocas imágenes por vez."""
        todo = [
            (kind, when, path)
            for kind, frames in self._listed.items()
            for when, path in frames.items()
            if when >= start
        ]
        # Primero lo más nuevo.
        todo.sort(key=lambda item: item[1], reverse=True)
        errors: list[BaseException] = []
        for i in range(0, len(todo), 4):
            results = await asyncio.gather(
                *(self._download(*item) for item in todo[i : i + 4]), return_exceptions=True
            )
            for result in results:
                if isinstance(result, (aiohttp.ClientError, TimeoutError)):
                    errors.append(result)
                elif isinstance(result, BaseException):
                    raise result
        return errors

    async def _async_update_data(self) -> RadarData:
        try:
            data = await self._fetch()
        except UpdateFailed as err:
            if self.data is None:
                raise
            # Se conservan los datos y se sigue avisando a las entidades: si la
            # falla dura, la imagen envejece y las alertas pasan a "no disponible".
            if not self._failing:
                _LOGGER.warning("%s", err)
            self._failing = True
            return self.data
        if self._failing:
            _LOGGER.info("El radar volvió a responder")
        self._failing = False
        return data

    async def _fetch(self) -> RadarData:
        async with self._lock:
            try:
                await self._refresh_list()
                newest = max((max(f) for f in self._listed.values() if f), default=None)
                if newest is None:
                    raise UpdateFailed("El radar no publicó ninguna imagen")
                errors = await self._download_since(newest - 2 * HOLD)
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise UpdateFailed(f"No se pudo consultar el radar: {err!r}") from err
            if errors:
                _LOGGER.debug("Imágenes sin descargar: %s", errors)
                if not self.frames[HAIL]:
                    raise UpdateFailed(f"No se pudieron descargar imágenes: {errors[0]!r}")
            for frames in self.frames.values():
                for when in [w for w in frames if w < newest - HISTORY]:
                    del frames[when]
            if self._clutter_at and dt_util.utcnow() - self._clutter_at > CLUTTER_EVERY:
                self.start_background()
            return await self._compute()

    # --- Segundo plano: historial para la animación y ecos fijos -------------

    def start_background(self) -> None:
        if not self._filling:
            self._filling = True
            self.config_entry.async_create_background_task(
                self.hass, self._fill(), f"{DOMAIN}_historial"
            )

    async def _fill(self) -> None:
        try:
            listed = self._listed[DBZ]
            if listed:
                await self._download_since(max(listed) - HISTORY)
                await self._learn_clutter(list(listed.values()))
                await self.async_recompute()
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("No se completó el historial del radar: %s", err)
        finally:
            # Aunque falle, no se reintenta hasta dentro de varias horas.
            self._clutter_at = dt_util.utcnow()
            self._filling = False

    async def _learn_clutter(self, paths: list[str]) -> None:
        """Detecta los ecos fijos (cerros) comparando imágenes de varios días."""
        step = max(1, len(paths) // CLUTTER_SAMPLES)
        total = np.zeros((radar.HEIGHT_KM, radar.WIDTH_KM), np.uint16)
        count = 0
        for path in paths[::step]:
            try:
                _, png, _ = await self._get(path)
                total += await self.hass.async_add_executor_job(radar.storm_grid, png)
                count += 1
            except (aiohttp.ClientError, TimeoutError, radar.RadarFormatError):
                continue
            await asyncio.sleep(0.2)
        if count >= 10:
            self._clutter = total > count * 0.3
            self._cache.clear()

    # --- Cálculo -------------------------------------------------------------

    async def async_recompute(self) -> None:
        self.async_set_updated_data(await self._compute())

    async def _compute(self) -> RadarData:
        hail = dict(sorted(self.frames[HAIL].items()))
        if not hail:
            return RadarData()
        newest = max(hail)
        storms = [(w, self.frames[DBZ][w].grid) for w in sorted(self.frames[DBZ])]
        home = radar.to_km(*self.location)
        recent: list[list[radar.Cell]] = []
        cache = {}
        for when, frame in hail.items():
            if when < newest - HOLD:
                continue
            past = [
                ((w - newest).total_seconds() / 60, g)
                for w, g in storms
                if when - 2 * HOLD <= w <= when
            ]
            key = (when, home, self.probability, len(past), self._clutter_at)
            cells = self._cache.get(key)
            if cells is None:
                cells = await self.hass.async_add_executor_job(
                    partial(
                        radar.analyze, frame.grid, past, self._clutter, home, self.probability
                    )
                )
            cache[key] = cells
            self._track(when, cells)
            recent.append((when, cells))
        self._cache = cache
        latest = recent[-1][1]
        # Una célula "viene" cuando su trayectoria pasa por la ubicación en dos
        # imágenes, o cuando ya está encima. Se sostiene mientras siga en HOLD.
        for when, cells in recent:
            for c in cells:
                if c.hits:
                    self._hit_frames.setdefault(c.id, set()).add(when)
        confirmed = {
            c.id
            for _, cells in recent
            for c in cells
            if c.hits and (c.eta == 0 or len(self._hit_frames.get(c.id, ())) >= 2)
        }
        coming = sorted(
            (c for c in latest if c.id in confirmed and c.hits),
            key=lambda c: (c.eta if c.eta is not None else 999, c.distance),
        )
        main = coming[0] if coming else next(
            (c for c in latest if c.id in confirmed), latest[0] if latest else None
        )
        events = []
        self._spots = [s for s in self._spots if newest - s[0] <= REPEAT_WINDOW]
        for c in latest:
            done = self._alerted.setdefault(c.id, set())
            x, y = radar.to_km(c.lat, c.lon)
            if c.distance <= radar.ARRIVE_KM and "encima" not in done:
                events.append(("encima", c))
                done.update(("encima", "viene"))
            elif c.id in confirmed and c.hits and "viene" not in done:
                done.add("viene")
                # Una tormenta que se parte o se vuelve a identificar no avisa dos veces.
                if not any(math.hypot(x - sx, y - sy) <= REPEAT_KM for _, sx, sy in self._spots):
                    events.append(("viene", c))
                    self._spots.append((newest, x, y))
        self._save_state()
        return RadarData(
            time=newest,
            cells=latest,
            in_radius=any(c.distance <= self.radius for _, cells in recent for c in cells),
            incoming=bool(confirmed),
            eta=coming[0].eta if coming else None,
            main=main,
            count_in_radius=sum(c.distance <= self.radius for c in latest),
            events=events,
        )

    def _track(self, when: datetime, cells: list[radar.Cell]) -> None:
        """Asigna a cada célula el id de la que era en imágenes anteriores."""
        self._known = [k for k in self._known if when - k[0] <= HISTORY]
        live = {k[5] for k in self._known}
        for gone in [i for i in self._alerted if i not in live]:
            self._alerted.pop(gone, None)
            self._hit_frames.pop(gone, None)
        pairs = []
        for n, c in enumerate(cells):
            x, y = radar.to_km(c.lat, c.lon)
            for t0, x0, y0, vx, vy, ident in self._known:
                # También hacia atrás: las imágenes recientes se recalculan en cada
                # actualización y tienen que conservar el id que ya tenían.
                dt = (when - t0).total_seconds() / 60
                d = math.hypot(x0 + vx * dt - x, y0 + vy * dt - y)
                if d <= 6 + 0.3 * abs(dt):
                    pairs.append((d, dt, n, ident))
        used_cells, used_ids = set(), set()
        for _, _, n, ident in sorted(pairs):
            if n not in used_cells and ident not in used_ids:
                cells[n].id = ident
                used_cells.add(n)
                used_ids.add(ident)
        for n, c in enumerate(cells):
            if n not in used_cells:
                c.id = self._next_id
                self._next_id += 1
            vx = vy = 0.0
            if c.speed and c.heading is not None:
                vx = math.sin(math.radians(c.heading)) * c.speed / 60
                vy = -math.cos(math.radians(c.heading)) * c.speed / 60
            if any(k[5] == c.id and k[0] > when for k in self._known):
                continue  # ya hay una posición más nueva de esta célula
            x, y = radar.to_km(c.lat, c.lon)
            self._known = [k for k in self._known if k[5] != c.id]
            self._known.append((when, x, y, vx, vy, c.id))
