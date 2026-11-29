"""Tests for the landmark site layouts: each fits its flat pad, and the beacons stand on dry land."""

from itertools import pairwise

import numpy as np
import pytest

import sites
from gen_island import HEIGHT_PX, LANDMARKS, PADS, PIXEL_M, ROADS, WIDTH_PX, generate, polyline_distance
from sites import (
    CORE_REACH_M,
    FIELD,
    GATE_GAP_M,
    HOUSE_DEPTH_M,
    HOUSE_GAP_M,
    KM_PER_M,
    REACH_M,
    WALL_RADIUS_M,
    WALL_THICK_M,
    angle_gap_deg,
    beacon_spots,
    furrows,
    gate_yaws,
    houses,
)

WIDTH_KM, HEIGHT_KM = WIDTH_PX * PIXEL_M / 1000, HEIGHT_PX * PIXEL_M / 1000


@pytest.fixture(scope="module")
def elev():
    # The real map (seed 21, full size, ~5 s): the beacons are checked against the render's own terrain.
    return generate(seed=21)


@pytest.mark.parametrize("name", REACH_M)
def test_site_fits_its_flat_pad(name):
    # Diorama scale: a site's reach, in km of ground, inside the flat disc gen_island levels for it.
    assert REACH_M[name] * KM_PER_M <= PADS[name][0] * WIDTH_KM


def test_furrows_fill_the_field():
    ys = furrows()
    _, y0, _, y1 = FIELD
    assert len(ys) >= 8
    assert y0 < ys[0] and ys[-1] < y1
    assert np.allclose(np.diff(ys), ys[1] - ys[0])


def test_beacons_stand_beside_the_watchtower_road_on_dry_land(elev):
    road = ROADS["watchtower"]
    spots = beacon_spots(road, WIDTH_KM, HEIGHT_KM)
    tx, ty = LANDMARKS["watchtower"]
    dist = [np.hypot((x - tx) * WIDTH_KM, (y - ty) * HEIGHT_KM) for x, y in spots]
    assert dist == sorted(dist) and dist[0] > 0  # stepping away from the tower
    # Beside the road: off its 25 m half width, but within a stone's throw of it.
    for x, y in spots:
        off_km = polyline_distance(np.array(x), np.array(y), road, HEIGHT_KM / WIDTH_KM) * WIDTH_KM
        assert sites.BEACON_OFFSET_KM * 0.9 < off_km < sites.BEACON_OFFSET_KM * 1.1
        # On the left walking down from the tower: in this y-south frame the cross product of the leg's direction
        # and the offset is negative on the left. Check against the leg nearest the beacon.
        legs = list(zip(road[::-1], road[::-1][1:]))
        (x0, y0), (x1, y1) = min(
            legs, key=lambda leg: polyline_distance(np.array(x), np.array(y), list(leg), HEIGHT_KM / WIDTH_KM)
        )
        cross = (x1 - x0) * WIDTH_KM * (y - y0) * HEIGHT_KM - (y1 - y0) * HEIGHT_KM * (x - x0) * WIDTH_KM
        assert cross < 0
    # Dry ground under each beacon and its neighbours (the river channel is cut below sea level).
    for x, y in spots:
        r, c = round(y * (HEIGHT_PX - 1)), round(x * (WIDTH_PX - 1))
        assert (elev[r - 1 : r + 2, c - 1 : c + 2] > 0).all(), (x, y)


def test_gates_face_the_roads():
    yaws = gate_yaws(ROADS, WIDTH_KM, HEIGHT_KM)
    assert len(yaws) == len(ROADS)
    # The Village lies north-west of the Capital, but its road leaves south-west (it crosses below the fork).
    assert angle_gap_deg(yaws[list(ROADS).index("village")], 225) < 45
    assert angle_gap_deg(yaws[list(ROADS).index("harbor")], 270) < 45  # due south
    assert all(angle_gap_deg(a, b) > 30 for i, a in enumerate(yaws) for b in yaws[i + 1 :])  # gates spread out


def test_houses_fit_between_the_core_and_the_wall_and_keep_the_streets_open():
    gates = gate_yaws(ROADS, WIDTH_KM, HEIGHT_KM)
    town = houses(gates)
    assert len(town) > 20
    wall_inner = WALL_RADIUS_M - WALL_THICK_M / 2
    along, across = sites.HOUSE_ROOF_EXTRA_M
    roof_depth = HOUSE_DEPTH_M + across
    for x, y, yaw, length in town:
        r = np.hypot(x, y)
        assert r - roof_depth / 2 > CORE_REACH_M  # roof clear of the square and the hall's roof
        assert np.hypot(r + roof_depth / 2, (length + along) / 2) < wall_inner  # roof corners inside the wall
        bearing = np.degrees(np.arctan2(y, x))
        assert angle_gap_deg(yaw, bearing + 90) < 1e-6  # long side along the ring street
        # The whole house, not just its centre, stays out of each gate street.
        inner = r - HOUSE_DEPTH_M / 2
        assert all(angle_gap_deg(bearing, g) * np.pi / 180 * inner >= (GATE_GAP_M + length) / 2 - 1e-6 for g in gates)
    rings = sites.HOUSE_RINGS_M
    assert all(b - a >= roof_depth for a, b in pairwise(rings))  # roofs of neighbouring rings clear
    # Neighbours on a ring: the gap at the inner edge is at least HOUSE_GAP_M (minus rounding).
    by_ring = {}
    for x, y, _, length in town:
        by_ring.setdefault(round(np.hypot(x, y), 3), []).append((np.degrees(np.arctan2(y, x)) % 360, length))
    for r, ring in by_ring.items():
        ring.sort()
        for (a0, l0), (a1, l1) in zip(ring, ring[1:] + [(ring[0][0] + 360, ring[0][1])]):
            arc = np.radians(a1 - a0) * (r - HOUSE_DEPTH_M / 2)
            assert arc >= (l0 + l1) / 2 + HOUSE_GAP_M - 1e-6


def test_houses_are_the_same_every_time():
    gates = gate_yaws(ROADS, WIDTH_KM, HEIGHT_KM)
    assert houses(gates) == houses(gates)


def test_observatory_parts_stand_on_the_terrace_clear_of_the_drum():
    ox, oy = sites.ORRERY_CENTRE_M
    d = np.hypot(ox, oy)
    assert d + sites.ORRERY_PLINTH_M / 2 <= sites.TERRACE_INNER_M  # the orrery fits on the terrace
    assert d - sites.ORRERY_PLINTH_M / 2 > sites.DRUM_RADIUS_M  # and clears the drum
    assert max(r + p for r, p, _ in sites.ORRERY_ORBITS) <= sites.ORRERY_PLINTH_M / 2  # orbits on the plinth
    for x, y in sites.LAMP_SPOTS_M:
        assert sites.DRUM_RADIUS_M < np.hypot(x, y) < sites.TERRACE_INNER_M


def test_beacon_steps_must_fit_on_the_road():
    with pytest.raises(ValueError):
        beacon_spots([(0.5, 0.5), (0.51, 0.5)], WIDTH_KM, HEIGHT_KM)  # a 0.64 km road: the 1.2 km step is off its end
