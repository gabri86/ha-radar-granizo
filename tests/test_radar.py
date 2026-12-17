"""Cálculo, sin Home Assistant."""

import numpy as np
import pytest

from custom_components.radar_granizo import radar

from .simulator import png, scene

HOME = radar.to_km(-34.6177, -68.3301)


def run(speed, start, home=HOME, minutes=14, prob=50, clutter=None):
    storms, hail = [], None
    for m in range(minutes, -1, -2):
        a, b = scene([(home[0] + start[0] - speed[0] * m, home[1] + start[1] - speed[1] * m, 66, 9)], m)
        storms.append((-m, radar.storm_grid(a)))
        hail = radar.hail_points(b)
    return radar.analyze(hail, storms, clutter, home, prob)


@pytest.fixture(scope="module")
def clutter():
    return np.mean([radar.storm_grid(scene([], i)[0]) for i in range(12)], axis=0) > 0.3


def test_projection_matches_official_viewer():
    x, y = radar.to_km(-34.0, -68.0)
    assert x == pytest.approx(250)
    assert y == pytest.approx(449.3, abs=0.1)
    assert radar.to_latlon(*HOME) == pytest.approx((-34.6177, -68.3301))


@pytest.mark.parametrize(
    ("speed", "start", "heading"),
    [((0.6, 0), (-30, 0), "E"), ((0, 0.6), (0, -30), "S"), ((-0.5, -0.5), (25, 25), "NO")],
)
def test_storm_coming(speed, start, heading, clutter):
    cell = run(speed, start, clutter=clutter)[0]
    kmh = np.hypot(*speed) * 60
    assert cell.hits and cell.approaching
    assert cell.speed == pytest.approx(kmh, abs=8)
    assert radar.cardinal(cell.heading) == heading
    assert cell.eta == pytest.approx(cell.distance / kmh * 60, abs=8)


@pytest.mark.parametrize(
    ("speed", "start"),
    [((-0.6, 0), (-30, 0)), ((0.6, 0), (-30, -30)), ((0.6, 0), (30, 0)), ((0, 0), (-30, 0))],
)
def test_storm_missing(speed, start, clutter):
    assert not run(speed, start, clutter=clutter)[0].hits


def test_mountains_do_not_freeze_storm(clutter):
    """Una tormenta sobre los cerros se mide bien gracias al filtro de ecos fijos."""
    home = (130.0, 350.0)
    cell = run((0.6, 0), (-35, 0), home=home, clutter=clutter)[0]
    assert cell.speed == pytest.approx(36, abs=10)
    assert cell.hits


def test_overhead_without_motion():
    _, hail = scene([(*HOME, 66, 6)])
    cell = radar.analyze(radar.hail_points(hail), [], None, HOME, 50)[0]
    assert cell.hits and cell.eta == 0


def test_probability_filter_and_empty():
    assert run((0.6, 0), (-30, 0), prob=90) != [] and run((0.6, 0), (-30, 0), prob=90)[0].area < run((0.6, 0), (-30, 0))[0].area
    assert radar.analyze(radar.hail_points(scene([])[1]), [], None, HOME, 50) == []


def test_both_resolutions_agree():
    a, b = (radar.hail_points(scene([(200, 300, 66, 9)], scale=s)[1]) for s in (1, 2))
    assert a[:, 3].sum() == pytest.approx(b[:, 3].sum())
    assert a[:, 0].mean() == pytest.approx(b[:, 0].mean(), abs=0.1)


@pytest.mark.parametrize("bad", [b"no es png", png(np.zeros((100, 100)), radar.DBZ_PALETTE)])
def test_bad_image(bad):
    with pytest.raises(radar.RadarFormatError):
        radar.hail_points(bad)


def test_palette_change_detected():
    weird = [((0, 200, 255), 50)]
    with pytest.raises(radar.RadarFormatError):
        radar.hail_points(png(np.full((700, 500), 60), weird))
