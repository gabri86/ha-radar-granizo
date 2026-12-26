"""Pruebas con datos históricos: repite el cálculo de la integración sobre imágenes guardadas.

Uso:
    python tools/backtest.py CARPETA_IMAGENES [--lugares 200] [--procesos 2] [--salida res.json]

CARPETA_IMAGENES tiene subcarpetas por día (AAAAMMDD) con los PNG del radar, con los mismos
nombres que publica Contingencias (HHMMSS_dbz.png y HHMMSS_granizo.png).

Corre el código real de la integración (RadarCoordinator._compute) para cada lugar, imagen
por imagen, como si estuviera instalada ahí. La referencia es el propio radar: "llegó" quiere
decir que el radar marcó granizo probable a 3 km o menos. No mide si cayó granizo de verdad.
"""

from __future__ import annotations

import argparse
import asyncio
import bisect
import json
import math
import multiprocessing as mp
import pathlib
import random
import sys
import types
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from custom_components.radar_granizo import coordinator as co  # noqa: E402
from custom_components.radar_granizo import radar  # noqa: E402

ARRIVE_KM = 3.0  # "llegó"
NEAR_KM = 10.0  # para falsas alarmas: ni siquiera pasó cerca
LOOK_MIN = 60  # ventana de anticipación
GAP = timedelta(minutes=24)  # más que esto entre imágenes: se reinicia, como al quedar sin datos


# --- Carga -----------------------------------------------------------------------------


def load(folder: pathlib.Path):
    dbz, hail = {}, {}
    for p in sorted(folder.glob("2026*/*.png")):
        name = p.name
        if not name[:6].isdigit():
            continue
        when = datetime.strptime(p.parent.name + name[:6], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
        data = p.read_bytes()
        try:
            if name.endswith("_dbz.png"):
                dbz[when] = co.Frame(data, radar.storm_grid(data))
            elif name.endswith("_granizo.png"):
                hail[when] = co.Frame(data, radar.hail_points(data))
        except radar.RadarFormatError:
            continue
    return dbz, hail


def clutter_mask(dbz: dict) -> np.ndarray:
    keys = sorted(dbz)
    step = max(1, len(keys) // 120)
    sample = keys[::step]
    total = sum(dbz[k].grid.astype(np.uint16) for k in sample)
    return total > len(sample) * 0.3


def windows(times: list[datetime]) -> list[list[datetime]]:
    """Corta la serie donde falta más de GAP: cada tramo se corre como una instalación nueva."""
    out: list[list[datetime]] = []
    for t in times:
        if out and t - out[-1][-1] <= GAP:
            out[-1].append(t)
        else:
            out.append([t])
    return out


# --- El movimiento no depende del lugar: se calcula una vez por tormenta e imagen --------

_motion = radar.motion
_memo: dict = {}


def motion_memo(storms, x, y, clutter):
    key = (tuple(id(g) for _, g in storms), round(x, 2), round(y, 2))
    if key not in _memo:
        if len(_memo) > 200_000:
            _memo.clear()
        _memo[key] = _motion(storms, x, y, clutter)
    return _memo[key]


radar.motion = motion_memo


# --- Una "instalación" falsa que corre el código real ------------------------------------


class Fake:
    """Lo mínimo que RadarCoordinator._compute necesita."""

    _compute = co.RadarCoordinator._compute
    _track = co.RadarCoordinator._track

    def __init__(self, lat, lon, clutter):
        self.config_entry = types.SimpleNamespace(
            options={"latitude": lat, "longitude": lon, "radius": 30, "probability": 50}
        )
        self.hass = types.SimpleNamespace(async_add_executor_job=self._run, config=types.SimpleNamespace(latitude=lat, longitude=lon))
        self.frames = {co.DBZ: {}, co.HAIL: {}}
        self._cache = {}
        self._clutter = clutter
        self._clutter_at = 1
        self._known, self._next_id, self._alerted, self._hit_frames = [], 1, {}, {}
        self._spots = []

    def _save_state(self):
        """En la medición no se guarda nada en disco."""

    location = co.RadarCoordinator.location
    radius = co.RadarCoordinator.radius
    probability = co.RadarCoordinator.probability

    @staticmethod
    async def _run(fn, *args):
        return fn(*args)


def _between(keys, start, end):
    return keys[bisect.bisect_left(keys, start) : bisect.bisect_right(keys, end)]


async def replay(lat, lon, dbz, hail, clutter, spans):
    """Lo que habría mostrado la integración en (lat, lon), imagen por imagen."""
    rows = []
    hk, dk = sorted(hail), sorted(dbz)
    for span in spans:
        fake = Fake(lat, lon, clutter)
        for t in span:
            fake.frames[co.HAIL] = {w: hail[w] for w in _between(hk, t - co.HISTORY, t)}
            fake.frames[co.DBZ] = {w: dbz[w] for w in _between(dk, t - co.HISTORY, t)}
            data = await fake._compute()
            rows.append(
                {
                    "t": t,
                    "min_cell": min((c.distance for c in data.cells), default=None),
                    "incoming": data.incoming,
                    "eta": data.eta,
                    "events": [
                        (k, c.id, c.eta, c.lat, c.lon, c.distance) for k, c in data.events
                    ],
                }
            )
    return rows


def raw_distance(points: np.ndarray, home) -> float:
    """Distancia al granizo probable más cercano, píxel por píxel, sin filtros."""
    if not len(points):
        return math.inf
    return float(np.hypot(points[:, 0] - home[0], points[:, 1] - home[1]).min())


# --- Métricas por lugar ------------------------------------------------------------------


def score(rows, truth, clutter, home):
    times = [r["t"] for r in rows]
    by_t = {r["t"]: r for r in rows}
    out = defaultdict(list)
    # Llegadas: primera imagen con granizo a 3 km tras 60 min sin él, con datos previos.
    last_hit = None
    for t in times:
        if truth[t] <= ARRIVE_KM:
            fresh = last_hit is None or t - last_hit > timedelta(minutes=LOOK_MIN)
            covered = sum(1 for w in times if t - timedelta(minutes=LOOK_MIN) <= w < t) >= 20
            if fresh and covered:
                before = [w for w in times if t - timedelta(minutes=LOOK_MIN) <= w < t]
                for radius in (30, 50):
                    on = [
                        w
                        for w in before
                        if any(
                            by_t[v]["min_cell"] is not None and by_t[v]["min_cell"] <= radius
                            for v in times
                            if w - co.HOLD < v <= w
                        )
                    ]
                    out[f"llegada_r{radius}"].append((t - on[0]).total_seconds() / 60 if on else 0)
                viene = [
                    (w, e) for w in before for e in by_t[w]["events"] if e[0] == "viene"
                ]
                out["llegada_viene"].append(
                    (t - viene[0][0]).total_seconds() / 60 if viene else 0
                )
                for w, e in viene:
                    if e[2] is not None:
                        real = (t - w).total_seconds() / 60
                        out["error_llegada"].append(real - e[2])
                        out["pares_llegada"].append((real, e[2]))
            last_hit = t
    # Cada aviso "viene": ¿pasó a menos de 10 km en la hora siguiente? ¿a 3 km?
    sent = []
    for r in rows:
        for e in r["events"]:
            if e[0] != "viene":
                continue
            later = [truth[w] for w in times if r["t"] <= w <= r["t"] + timedelta(minutes=LOOK_MIN)]
            out["viene_cerca"].append(min(later) <= NEAR_KM)
            out["viene_llego"].append(min(later) <= ARRIVE_KM)
            x, y = radar.to_km(e[3], e[4])
            xi, yi = int(x), int(y)
            near = clutter[max(0, yi - 3) : yi + 4, max(0, xi - 3) : xi + 4]
            out["viene_en_cerros"].append(bool(near.size and near.mean() > 0.5))
            sent.append((r["t"], x, y))
    # Repetidos: otro aviso "viene" a menos de 15 km y 30 min de uno anterior.
    for i, (t, x, y) in enumerate(sent):
        out["viene_repetido"].append(
            any(
                timedelta(0) < t - t0 <= timedelta(minutes=30) and math.hypot(x - x0, y - y0) <= 15
                for t0, x0, y0 in sent[:i]
            )
        )
    return dict(out)


def work(args):
    folder, places, seed = args
    dbz, hail = load(pathlib.Path(folder))
    clutter = clutter_mask(dbz)
    spans = windows(sorted(hail))
    results = []
    for lat, lon in places:
        home = radar.to_km(lat, lon)
        truth = {t: raw_distance(hail[t].grid[hail[t].grid[:, 2] >= 50], home) for t in hail}
        rows = asyncio.run(replay(lat, lon, dbz, hail, clutter, spans))
        res = score(rows, truth, clutter, home)
        res["lugar"] = (lat, lon)
        # Lugar con ecos fijos de los cerros a menos de 10 km: ahí el radar no distingue bien.
        xi, yi = int(home[0]), int(home[1])
        near = clutter[max(0, yi - 10) : yi + 11, max(0, xi - 10) : xi + 11]
        res["zona_cerros"] = bool(near.size and near.any())
        res["primer_dia"] = min(hail).strftime("%Y%m%d")
        results.append(res)
    return results


def places_near_hail(folder: pathlib.Path, n: int, seed: int):
    """Lugares al azar a menos de 40 km de donde el radar marcó granizo este mes."""
    rng = random.Random(seed)
    pts = []
    for p in sorted(folder.glob("2026*/*_granizo.png"))[::3]:
        g = radar.hail_points(p.read_bytes())
        if len(g):
            pts.extend(g[rng.randrange(len(g))][:2] for _ in range(3))
    out = []
    while len(out) < n and pts:
        x, y = rng.choice(pts)
        a, d = rng.uniform(0, 2 * math.pi), 40 * math.sqrt(rng.random())
        lat, lon = radar.to_latlon(x + d * math.cos(a), y + d * math.sin(a))
        # Dentro de la provincia de Mendoza (los mismos límites que usa el visor oficial).
        if -37.65 <= lat <= -31.95 and -70.65 <= lon <= -66.40:
            out.append((round(lat, 4), round(lon, 4)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("carpeta")
    ap.add_argument("--lugares", type=int, default=200)
    ap.add_argument("--procesos", type=int, default=2)
    ap.add_argument("--dias", default="", help="AAAAMMDD,AAAAMMDD: solo esos días (carpetas)")
    ap.add_argument("--salida", default="backtest.json")
    a = ap.parse_args()
    folder = pathlib.Path(a.carpeta)
    places = places_near_hail(folder, a.lugares, 1)
    chunks = [places[i :: a.procesos] for i in range(a.procesos)]
    with mp.get_context("fork").Pool(a.procesos) as pool:
        parts = pool.map(work, [(str(folder), c, i) for i, c in enumerate(chunks)])
    results = [r for part in parts for r in part]
    json.dump(results, open(a.salida, "w"), default=str)
    print(f"{len(results)} lugares -> {a.salida}")


if __name__ == "__main__":
    main()
