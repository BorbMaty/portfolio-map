"""Tests for the fictional coast generator: reproducible, and each landmark gets the ground it needs."""

import re
from pathlib import Path

import numpy as np
import pytest

import gen_island
import sites
from framing import project
from gen_island import (
    FIELD_BEND,
    FIELD_CELL,
    FIELD_CROPS,
    FIELDS_RADIUS,
    FORK,
    HEIGHT_PX,
    LANDMARKS,
    PADS,
    PIXEL_M,
    RIVER,
    ROAD_MASK_SCALE,
    ROADS,
    WIDTH_PX,
    fbm,
    field_mask,
    generate,
    polyline_distance,
    road_mask,
    to_uint16,
    water_crossings,
)
from sites import FIELD_CODE_STEP

# Small grid keeps the tests fast; the layout is in fractions, so it holds at any size.
W, H = 400, 300


@pytest.fixture(scope="module")
def elev():
    return generate(seed=7, width_px=W, height_px=H)


def at(elev, name):
    x, y = LANDMARKS[name]
    return elev[round(y * (H - 1)), round(x * (W - 1))]


def test_same_seed_same_map(elev):
    assert np.array_equal(elev, generate(seed=7, width_px=W, height_px=H))
    assert not np.array_equal(elev, generate(seed=8, width_px=W, height_px=H))


def test_sea_west_and_south_land_north_and_east(elev):
    assert (elev[:, 0] < 0).mean() > 0.9  # west edge
    assert (elev[-1, :] < 0).mean() > 0.9  # south edge
    assert (elev[0, W // 4 :] > 0).mean() > 0.9  # north edge, east of the west coast
    assert (elev[: H * 3 // 4, -1] > 0).mean() > 0.9  # east edge, north of the south coast


def test_every_landmark_is_on_land(elev):
    for name in LANDMARKS:
        assert at(elev, name) > 0, name


def test_observatory_is_on_the_heights(elev):
    land = elev[elev > 0]
    assert at(elev, "observatory") >= np.quantile(land, 0.9)


# Regression: hand-picked seeds missed the river cutting through the Harbor (seeds 31, 60, 71, 98).
@pytest.mark.parametrize("seed", range(100))
def test_landmark_rules_hold_for_other_seeds(seed):
    e = generate(seed=seed, width_px=W, height_px=H)
    assert all(at(e, name) > 0 for name in LANDMARKS)
    assert 0 < at(e, "harbor") < 30
    assert at(e, "observatory") >= np.quantile(e[e > 0], 0.9)


def test_harbor_is_by_the_sea(elev):
    assert at(elev, "harbor") < 30  # a quay, not a cliff
    x, y = LANDMARKS["harbor"]
    r, c = round(y * (H - 1)), round(x * (W - 1))
    # Sea within 3 % of the map width around the Harbor.
    k = round(0.03 * W)
    assert (elev[r - k : r + k, c - k : c + k] < 0).any()


def test_harvest_fields_are_flat(elev):
    gy, gx = np.gradient(elev, 40.0)  # 40 m/px at full size; the ratio between spots is what matters here
    slope = np.hypot(gx, gy)
    x, y = LANDMARKS["harvest-fields"]
    land_slope = np.median(slope[elev > 0])
    assert slope[round(y * (H - 1)), round(x * (W - 1))] < land_slope


def test_capital_is_beside_the_river(elev):
    # In the generated map: river water within 4 % of the map width, but dry ground at the Capital itself.
    x, y = LANDMARKS["capital"]
    r, c = round(y * (H - 1)), round(x * (W - 1))
    k = round(0.04 * W)
    assert (elev[r - k : r + k, c - k : c + k] < 0).any()
    assert at(elev, "capital") > 0
    assert all(FORK in branch for branch in RIVER)


@pytest.mark.parametrize("name", PADS)
def test_landmark_pad_is_flat_and_keeps_the_centre(elev, monkeypatch, name):
    x, y = LANDMARKS[name]
    yy, xx = np.mgrid[0:H, 0:W]
    inner = np.hypot(xx / (W - 1) - x, (yy / (H - 1) - y) * H / W) < PADS[name][0] * 0.9
    assert np.ptp(elev[inner]) < 0.5  # metres: level ground for the models
    # Regression: the pad levels to the centre's own elevation, so landmarks.json (the map pins) does not move.
    monkeypatch.setattr(gen_island, "PADS", {})
    assert at(elev, name) == pytest.approx(at(generate(seed=7, width_px=W, height_px=H), name))


def test_pads_keep_heightmap_json(monkeypatch):
    # Regression: heightmap.json (every landmark's elevation and the min/max that normalise the PNG) feeds the map
    # pins in regions.ts, so the pads must not change any of it. Full size, the real seed: what main() writes.
    def meta(e):
        _, lo, hi = to_uint16(e)
        rows, cols = e.shape
        return lo, hi, [e[round(y * (rows - 1)), round(x * (cols - 1))] for x, y in LANDMARKS.values()]

    with_pads = meta(generate(seed=21))
    monkeypatch.setattr(gen_island, "PADS", {})
    assert with_pads == meta(generate(seed=21))


def test_roads_run_from_the_capital_to_their_landmarks():
    # Each road ends at its landmark, or inside a modelled site's reach (the Homestead's ends at the yard).
    for name, points in ROADS.items():
        assert points[0] == LANDMARKS["capital"]
        (ex, ey), (lx, ly) = points[-1], LANDMARKS[name]
        reach_km = sites.REACH_M.get(name, 0.0) * sites.KM_PER_M
        assert np.hypot((ex - lx) * 64.0, (ey - ly) * 48.0) <= reach_km + 1e-9


def test_road_mask_marks_the_roads_only():
    # The real mask size (20 m/px): a pixel centre is at most 14 m off the centreline, inside the 25 m half width.
    w, h = WIDTH_PX * ROAD_MASK_SCALE, HEIGHT_PX * ROAD_MASK_SCALE
    m = road_mask(w, h)
    assert m.dtype == np.uint8
    for points in ROADS.values():
        (x0, y0), (x1, y1) = points[0], points[1]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2  # the middle of each road's first leg is road
        assert m[round(my * (h - 1)), round(mx * (w - 1))] == 255
    assert m[5, 5] == 0 and 0.001 < (m > 0).mean() < 0.05  # the corner is not, and roads are a thin network


def test_water_crossings_finds_each_crossing():
    # A 1 x 50 px strip, 40 m/px: land, then water from px 20 to 29 (400 m), then land.
    elev = np.ones((1, 50))
    elev[0, 20:30] = -2
    (c,) = water_crossings(elev, [(0.0, 0.0), (1.0, 0.0)], step_m=10)
    assert c["x"] == pytest.approx(24.5 / 49, abs=0.01)
    assert 380 <= c["span_m"] <= 440  # bank to bank, plus a step at each end
    assert c["yaw_deg"] == pytest.approx(0)  # heading east
    assert water_crossings(np.ones((1, 50)), [(0.0, 0.0), (1.0, 0.0)]) == []


def test_real_roads_cross_only_rivers():
    # On the real map (seed 21): every crossing is a river, not the sea, and the Village road does cross.
    crossings = {name: water_crossings(generate(seed=21), points) for name, points in ROADS.items()}
    assert crossings["village"]
    assert all(c["span_m"] < 400 for cs in crossings.values() for c in cs)


def test_field_mask_codes_crops_near_the_harvest_fields():
    w, h = 800, 600
    m = field_mask(w, h)
    codes = set(np.unique(m).tolist())
    assert codes == {0} | {k * FIELD_CODE_STEP for k in range(1, FIELD_CROPS + 1)}  # all 8 crops, nothing else
    ys, xs = np.nonzero(m)
    cx, cy = LANDMARKS["harvest-fields"]
    d = np.hypot(xs / (w - 1) - cx, (ys / (h - 1) - cy) * h / w)
    # Whole parcels centred within the radius: a corner reaches half a diagonal past it, plus the bend at most.
    assert d.max() < FIELDS_RADIUS + (np.sqrt(2) / 2 + np.sqrt(2) * FIELD_BEND) * FIELD_CELL
    assert m[
        round(cy * (h - 1)) - 40 : round(cy * (h - 1)) + 40, round(cx * (w - 1)) - 40 : round(cx * (w - 1)) + 40
    ].any()


def test_pins_match_regions_ts():
    # The map pins (src/map/regions.ts) are the landmarks projected onto the render (scene.py, with the approved
    # exaggeration 2.5 and tilt 25, ROADMAP 2.1). Any generator change that moves them must update regions.ts too.
    elev = generate(seed=21)
    _, lo, hi = to_uint16(elev)
    rows, cols = elev.shape
    w_km, h_km = cols * PIXEL_M / 1000, rows * PIXEL_M / 1000
    relief_km = (hi - lo) / 1000 * 2.5
    ts = (Path(__file__).resolve().parents[2] / "src" / "map" / "regions.ts").read_text()
    for name, (x, y) in LANDMARKS.items():
        z_km = (elev[round(y * (rows - 1)), round(x * (cols - 1))] - lo) / 1000 * 2.5
        u, v = project(x, y, z_km, w_km, h_km, relief_km, 25.0)
        pin = re.search(rf"id: '{name}'.*?x: ([0-9.]+), y: ([0-9.]+)", ts)
        assert (round(u, 3), round(v, 3)) == (float(pin[1]), float(pin[2])), name


def test_polyline_distance():
    x, y = np.array([0.5, 0.0]), np.array([0.1, 0.0])
    d = polyline_distance(x, y, [(0.0, 0.0), (1.0, 0.0)], aspect=1.0)
    assert d == pytest.approx([0.1, 0.0])
    # Regression: a zero-length segment is a point, not a division by zero.
    assert polyline_distance(np.array(0.3), np.array(0.4), [(0.0, 0.0), (0.0, 0.0)], aspect=1.0) == pytest.approx(0.5)


def test_fbm_range_and_seed():
    a = fbm((30, 40), 4, 3, np.random.default_rng(1))
    assert a.shape == (30, 40) and 0 <= a.min() and a.max() <= 1
    assert np.array_equal(a, fbm((30, 40), 4, 3, np.random.default_rng(1)))


def test_to_uint16_stretch():
    hm, lo, hi = to_uint16(np.array([[-100.0, 0.0], [100.0, 900.0]]))
    assert (lo, hi) == (-100.0, 900.0) and hm.min() == 0 and hm.max() == 65535
    with pytest.raises(ValueError):
        to_uint16(np.zeros((2, 2)))
