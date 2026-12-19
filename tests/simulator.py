"""Tormentas inventadas, con el mismo formato que publica el radar."""

import io
import json
from datetime import timedelta

import numpy as np
from PIL import Image

from custom_components.radar_granizo import radar


def png(values, palette, scale=2):
    """Pinta una grilla de 1 km con los colores oficiales."""
    rgba = np.zeros((*values.shape, 4), np.uint8)
    for color, low in sorted(palette, key=lambda p: p[1]):
        rgba[values >= low] = (*color, 255)
    rgba = rgba.repeat(scale, 0).repeat(scale, 1)
    out = io.BytesIO()
    Image.fromarray(rgba).save(out, "PNG")
    return out.getvalue()


def scene(storms, seed=0, clutter=True, scale=2):
    """storms: lista de (x km, y km, dBZ máximo, tamaño km). Devuelve (dbz, granizo)."""
    ys, xs = np.mgrid[0:700, 0:500]
    rng = np.random.default_rng(seed)
    dbz = np.zeros((700, 500))
    for x, y, peak, size in storms:
        dbz = np.maximum(dbz, peak - 12 * (((xs - x) / size) ** 2 + ((ys - y) / (size * 0.7)) ** 2))
    dbz += np.where(dbz > 5, rng.normal(0, 2, dbz.shape), 0)
    hail = np.where(dbz >= 54, np.clip((dbz - 54) * 5 + 50, 50, 99), 0)
    if clutter:  # cerros: fijos, fuertes, sin granizo
        mount = (np.abs(xs - 90 - 10 * np.sin(ys / 30)) < 4) & (ys > 150) & (ys < 560)
        dbz = np.where(mount & (rng.random(dbz.shape) < 0.7), 57, dbz)
    return png(dbz, radar.DBZ_PALETTE, scale), png(hail, radar.HAIL_PALETTE, scale)


def publish(
    newest, home, speed=(0.6, 0.0), start=(-40.0, 0.0), minutes=60, old=True, peak=66, extra=()
):
    """Archivos de una tormenta que en `newest` está en home+start y se mueve a speed (km/min).

    extra: más tormentas, cada una como (speed, start).
    """
    files, listing = {}, {}
    hx, hy = home
    times = [(newest - timedelta(minutes=m), True) for m in range(minutes, -1, -2)]
    if old:
        times = [(newest - timedelta(hours=30, minutes=10 * i), False) for i in range(40)] + times
    for n, (when, active) in enumerate(times):
        back = (newest - when).total_seconds() / 60
        storm = (
            [
                (hx + st[0] - sp[0] * back, hy + st[1] - sp[1] * back, peak, 9)
                for sp, st in [(speed, start), *extra]
            ]
            if active and peak
            else []
        )
        day, hour = when.strftime("%Y%m%d"), when.strftime("%H%M%S")
        for kind, data in zip(("dbz", "granizo"), scene(storm, n), strict=True):
            files[f"{day}/{hour}_{kind}.png"] = data
            listing.setdefault(day, []).append(f"{hour}_{kind}.png")
    files["file_list.json"] = json.dumps(listing).encode()
    return files
