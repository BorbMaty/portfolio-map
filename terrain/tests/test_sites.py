"""Tests for the landmark site layouts: each fits its flat pad, and the beacons stand on dry land."""

import numpy as np
import pytest

from gen_island import HEIGHT_PX, LANDMARKS, PADS, PIXEL_M, WIDTH_PX, generate
from sites import (
    FIELD,
    FOOTPRINTS,
    KM_PER_M,
    beacon_spots,
    furrows,
    reach_m,
)

WIDTH_KM, HEIGHT_KM = WIDTH_PX * PIXEL_M / 1000, HEIGHT_PX * PIXEL_M / 1000


@pytest.fixture(scope="module")
def elev():
    # The real map (seed 21, full size, ~5 s): the beacons are checked against the render's own terrain.
    return generate(seed=21)


@pytest.mark.parametrize("name", FOOTPRINTS)
def test_site_fits_its_flat_pad(name):
    # Diorama scale: a site's farthest corner, in km of ground, inside the flat disc gen_island levels for it.
    assert reach_m(FOOTPRINTS[name]) * KM_PER_M <= PADS[name][0] * WIDTH_KM


def test_furrows_fill_the_field():
    ys = furrows()
    _, y0, _, y1 = FIELD
    assert len(ys) >= 8
    assert y0 < ys[0] and ys[-1] < y1
    assert np.allclose(np.diff(ys), ys[1] - ys[0])


def test_beacons_step_toward_the_capital_on_dry_land(elev):
    spots = beacon_spots(LANDMARKS["watchtower"], LANDMARKS["capital"], WIDTH_KM, HEIGHT_KM)
    (tx, ty), (cx, cy) = LANDMARKS["watchtower"], LANDMARKS["capital"]
    dist = [np.hypot((x - tx) * WIDTH_KM, (y - ty) * HEIGHT_KM) for x, y in spots]
    assert dist == sorted(dist) and dist[0] > 0
    assert all(
        np.hypot((x - cx) * WIDTH_KM, (y - cy) * HEIGHT_KM) < np.hypot((tx - cx) * WIDTH_KM, (ty - cy) * HEIGHT_KM)
        for x, y in spots
    )
    # Dry ground under each beacon and its neighbours (the river channel is cut below sea level).
    for x, y in spots:
        r, c = round(y * (HEIGHT_PX - 1)), round(x * (WIDTH_PX - 1))
        assert (elev[r - 1 : r + 2, c - 1 : c + 2] > 0).all(), (x, y)
