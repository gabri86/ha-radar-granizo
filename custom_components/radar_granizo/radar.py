"""Lectura de las imágenes del radar y cálculo de riesgo (sin Home Assistant).

Todo se calcula en kilómetros sobre la grilla de la imagen, que cubre 500 x 700 km:
x crece hacia el este e y hacia el sur.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

WIDTH_KM, HEIGHT_KM = 500, 700

# Límites geográficos, iguales a los del visor oficial.
_KM_LAT, _KM_LON = 110.924, 92.425
_LAT0, _LON0, _NUDGE = -34.0, -68.0, 0.046
SOUTH = _LAT0 - 250 / _KM_LAT + _NUDGE
NORTH = _LAT0 + 450 / _KM_LAT + _NUDGE
WEST = _LON0 - 250 / _KM_LON
EAST = _LON0 + 250 / _KM_LON

DBZ_PALETTE = [
    ((211, 211, 211), 70), ((128, 128, 128), 65), ((253, 52, 28), 60),
    ((254, 95, 5), 57), ((254, 154, 88), 54), ((254, 250, 3), 51),
    ((250, 196, 49), 48), ((210, 136, 59), 45), ((192, 100, 135), 42),
    ((200, 15, 134), 39), ((110, 13, 198), 36), ((28, 71, 232), 35),
    ((8, 127, 219), 30), ((0, 112, 0), 20), ((0, 90, 0), 10), ((72, 61, 139), 5),
]  # fmt: skip
HAIL_PALETTE = [
    ((255, 0, 0), 90), ((255, 69, 0), 80), ((255, 127, 80), 70),
    ((154, 205, 50), 60), ((0, 100, 0), 50),
]  # fmt: skip

MIN_CELL_KM2 = 1.0
ARRIVE_KM = 3.0  # a esta distancia o menos, el granizo está "encima"  # ignora puntitos sueltos
HORIZON_MIN = 45.0  # más allá, la trayectoria deja de ser confiable
MIN_SPEED_KMH = 8.0
MAX_SPEED_KMH = 110.0
STORM_DBZ = 35
WINDOW_KM = 40  # entorno de cada célula que se usa para medir su movimiento
CARDINALS = ("N", "NE", "E", "SE", "S", "SO", "O", "NO")


class RadarFormatError(Exception):
    """La imagen no tiene el formato esperado (pudo cambiar el sitio)."""


def _merc(lat: float) -> float:
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def to_km(lat: float, lon: float) -> tuple[float, float]:
    """Posición en la grilla, con la misma proyección que el visor oficial."""
    x = (lon - WEST) / (EAST - WEST) * WIDTH_KM
    y = (_merc(NORTH) - _merc(lat)) / (_merc(NORTH) - _merc(SOUTH)) * HEIGHT_KM
    return x, y


def to_latlon(x: float, y: float) -> tuple[float, float]:
    """Inversa de to_km."""
    m = _merc(NORTH) - y / HEIGHT_KM * (_merc(NORTH) - _merc(SOUTH))
    lat = math.degrees(2 * math.atan(math.exp(m)) - math.pi / 2)
    return lat, WEST + x / WIDTH_KM * (EAST - WEST)


def inside(lat: float, lon: float) -> bool:
    """Si el punto está dentro de la cobertura de la imagen."""
    return SOUTH <= lat <= NORTH and WEST <= lon <= EAST


def bearing(dx: float, dy: float) -> float:
    """Rumbo en grados (0 = norte, 90 = este)."""
    return math.degrees(math.atan2(dx, -dy)) % 360


def cardinal(degrees: float) -> str:
    return CARDINALS[round(degrees / 45) % 8]


def decode(png: bytes, palette: list) -> np.ndarray:
    """Convierte un PNG en una grilla de valores (0 = sin eco)."""
    try:
        with Image.open(io.BytesIO(png)) as img:
            width, height = img.size
            if not 250 <= width <= 4000 or abs(height / width - HEIGHT_KM / WIDTH_KM) > 0.02:
                raise RadarFormatError(f"tamaño inesperado: {width}x{height}")
            rgba = np.asarray(img.convert("RGBA"))
    except (OSError, SyntaxError, ValueError) as err:
        raise RadarFormatError(f"imagen ilegible: {err}") from err
    out = np.zeros(rgba.shape[:2], np.uint8)
    ys, xs = np.nonzero(rgba[..., 3] > 127)
    if len(ys):
        pixels = rgba[ys, xs, :3].astype(np.int32)
        colors = np.array([c for c, _ in palette], np.int32)
        values = np.array([v for _, v in palette], np.uint8)
        dist = ((pixels[:, None, :] - colors[None]) ** 2).sum(2)
        best = dist.argmin(1)
        known = dist[np.arange(len(best)), best] <= 300
        if len(ys) > 50 and known.mean() < 0.8:
            raise RadarFormatError("la escala de colores cambió")
        out[ys[known], xs[known]] = values[best[known]]
    return out


def storm_grid(png: bytes) -> np.ndarray:
    """Zonas de lluvia fuerte en una grilla de 1 km."""
    grid = decode(png, DBZ_PALETTE) >= STORM_DBZ
    ys, xs = np.nonzero(grid)
    out = np.zeros((HEIGHT_KM, WIDTH_KM), bool)
    out[ys * HEIGHT_KM // grid.shape[0], xs * WIDTH_KM // grid.shape[1]] = True
    return out


def hail_points(png: bytes) -> np.ndarray:
    """Puntos con granizo probable: filas (x km, y km, probabilidad, área km²)."""
    grid = decode(png, HAIL_PALETTE)
    ys, xs = np.nonzero(grid)
    sx, sy = WIDTH_KM / grid.shape[1], HEIGHT_KM / grid.shape[0]
    return np.column_stack(
        [(xs + 0.5) * sx, (ys + 0.5) * sy, grid[ys, xs], np.full(len(ys), sx * sy)]
    ).astype(float)


def clusters(points: np.ndarray, gap_km: float = 3.0) -> list[np.ndarray]:
    """Agrupa puntos cercanos en células."""
    cells: dict[tuple[int, int], list[int]] = {}
    for i, (x, y) in enumerate(points[:, :2]):
        cells.setdefault((int(x // gap_km), int(y // gap_km)), []).append(i)
    result = []
    while cells:
        start = next(iter(cells))
        stack, members = [(start, cells.pop(start))], []
        while stack:
            (cx, cy), idx = stack.pop()
            members += idx
            for nx in (cx - 1, cx, cx + 1):
                for ny in (cy - 1, cy, cy + 1):
                    if (nx, ny) in cells:
                        stack.append(((nx, ny), cells.pop((nx, ny))))
        result.append(points[members])
    return result


def _window(grid: np.ndarray, cx: int, cy: int) -> np.ndarray:
    pad = np.zeros((2 * WINDOW_KM, 2 * WINDOW_KM), np.float32)
    y0, x0 = cy - WINDOW_KM, cx - WINDOW_KM
    ya, yb = max(0, y0), min(HEIGHT_KM, cy + WINDOW_KM)
    xa, xb = max(0, x0), min(WIDTH_KM, cx + WINDOW_KM)
    if ya < yb and xa < xb:
        pad[ya - y0 : yb - y0, xa - x0 : xb - x0] = grid[ya:yb, xa:xb]
    return pad


def motion(
    storms: list[tuple[float, np.ndarray]], x: float, y: float, clutter: np.ndarray | None
) -> tuple[float, float] | None:
    """Velocidad (km/min) de la tormenta alrededor de un punto.

    Busca el desplazamiento que mejor superpone las imágenes anteriores con la
    última. storms: lista ordenada de (minuto, grilla de 1 km).
    """
    if len(storms) < 2:
        return None
    now, last = storms[-1]
    keep = None if clutter is None else ~clutter
    cx, cy = int(x), int(y)
    cur = _window(last if keep is None else last & keep, cx, cy)
    if cur.sum() < 8:
        return None
    size = 4 * WINDOW_KM
    # Los ecos fijos se tapan; "valid" evita que esos huecos quietos frenen el cálculo.
    valid = _window(np.ones_like(last) if keep is None else keep, cx, cy)
    fcur = np.fft.rfft2(cur, (size, size))
    fvalid = np.fft.rfft2(valid, (size, size))
    # Suma, en el espacio de velocidades, el parecido con cada imagen previa.
    speeds = np.arange(-MAX_SPEED_KMH, MAX_SPEED_KMH + 1, 4) / 60
    vx, vy = np.meshgrid(speeds, speeds)
    score = np.zeros_like(vx)
    used = 0
    for when, grid in storms[:-1]:
        dt = now - when
        if not 5 <= dt <= 18:
            continue
        prev = _window(grid if keep is None else grid & keep, cx, cy)
        if prev.sum() < 8:
            continue
        fprev = np.conj(np.fft.rfft2(prev, (size, size)))
        corr = np.fft.irfft2(fcur * fprev, (size, size))
        cur_seen = np.fft.irfft2(fcur * np.conj(fvalid), (size, size))
        prev_seen = np.fft.irfft2(fvalid * fprev, (size, size))
        enough = (cur_seen > cur.sum() * 0.4) & (prev_seen > prev.sum() * 0.4)
        corr = np.where(enough, corr / np.sqrt(np.maximum(cur_seen * prev_seen, 1)), 0)
        dx = np.rint(vx * dt).astype(int) % size
        dy = np.rint(vy * dt).astype(int) % size
        score += corr[dy, dx]
        used += 1
    if used < 2:
        return None
    score /= used
    score[np.hypot(vx, vy) * 60 > MAX_SPEED_KMH] = 0
    peak = score.max()
    if peak < 0.25:
        return None
    near = score >= peak * 0.97
    weight = score[near]
    return (
        float((vx[near] * weight).sum() / weight.sum()),
        float((vy[near] * weight).sum() / weight.sum()),
    )


def tolerance(minutes: float) -> float:
    """Margen (km) a cada lado de la trayectoria; crece con la anticipación."""
    return 3.0 + 0.2 * minutes


@dataclass
class Cell:
    """Una célula con granizo probable, vista desde la ubicación elegida."""

    lat: float
    lon: float
    distance: float
    bearing: float
    probability: int
    area: float
    speed: float | None = None
    heading: float | None = None
    approaching: bool | None = None
    hits: bool = False
    eta: float | None = None
    track: list[list[float]] = field(default_factory=list)
    id: int = 0  # identifica la misma célula entre imágenes


def analyze(
    hail: np.ndarray,
    storms: list[tuple[float, np.ndarray]],
    clutter: np.ndarray | None,
    home: tuple[float, float],
    min_probability: int,
) -> list[Cell]:
    """Células con granizo probable, de la más cercana a la más lejana."""
    hx, hy = home
    cells = []
    for pts in clusters(hail[hail[:, 2] >= min_probability]):
        if pts[:, 3].sum() < MIN_CELL_KM2:
            continue
        dist = np.hypot(pts[:, 0] - hx, pts[:, 1] - hy)
        i = int(dist.argmin())
        cx, cy = pts[:, 0].mean(), pts[:, 1].mean()
        lat, lon = to_latlon(cx, cy)
        cell = Cell(
            lat=round(lat, 4),
            lon=round(lon, 4),
            distance=round(float(dist[i]), 1),
            bearing=bearing(pts[i, 0] - hx, pts[i, 1] - hy),
            probability=int(pts[:, 2].max()),
            area=round(float(pts[:, 3].sum()), 1),
        )
        vel = motion(storms, cx, cy, clutter)
        if vel is not None:
            speed = math.hypot(*vel)
            cell.speed = round(speed * 60)
            if speed * 60 >= MIN_SPEED_KMH:
                cell.heading = bearing(*vel)
                _project(cell, pts, dist, vel, home)
                cell.track = [
                    [round(v, 4) for v in to_latlon(cx + vel[0] * t, cy + vel[1] * t)]
                    for t in (0, 10, 20, 30)
                ]
            else:
                cell.approaching = False
        if cell.distance <= tolerance(0):
            cell.hits, cell.eta = True, 0.0
        cells.append(cell)
    return sorted(cells, key=lambda c: c.distance)


def _project(cell: Cell, pts: np.ndarray, dist: np.ndarray, vel, home) -> None:
    """Mueve la célula en línea recta y mira si pasa por la ubicación."""
    best = dist.min()
    later = np.hypot(pts[:, 0] + vel[0] * 10 - home[0], pts[:, 1] + vel[1] * 10 - home[1]).min()
    cell.approaching = bool(later < best - 0.5)
    for minute in range(0, int(HORIZON_MIN) + 1):
        d = np.hypot(
            pts[:, 0] + vel[0] * minute - home[0], pts[:, 1] + vel[1] * minute - home[1]
        ).min()
        if d <= tolerance(minute):
            cell.hits, cell.eta = True, float(minute)
            break
    if cell.hits:
        # La llegada es cuando el granizo queda a ARRIVE_KM o menos (lo mismo que "encima");
        # si el paso no se acerca tanto, cuando pasa más cerca.
        times = np.arange(0, HORIZON_MIN + 16)
        path = [
            np.hypot(pts[:, 0] + vel[0] * t - home[0], pts[:, 1] + vel[1] * t - home[1]).min()
            for t in times
        ]
        limit = ARRIVE_KM if min(path) <= ARRIVE_KM else min(path) + 0.5
        cell.eta = float(next(t for t, d in zip(times, path) if d <= limit))
