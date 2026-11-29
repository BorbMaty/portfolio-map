"""Landmark site layouts in plain Python (no bpy): what goes where at each landmark.

landmarks.py builds the models in Blender from these numbers; tests/test_sites.py checks them against the
generated terrain. Parts are laid out in real-world metres around the site centre (x east, y north, z up), as a
builder would measure them, and the whole site is then drawn DIORAMA times larger: at 8192 px one pixel is ~8 m,
so a real-size barn would be 2 x 3 px (decided 2026-11-29: ~20x, so a site is ~1-1.5 km and ~100 px at the
fly-to zoom).
"""

from __future__ import annotations

import math
import random
from itertools import pairwise

DIORAMA = 20.0
# Scene units are km (scene.py), so one model metre is DIORAMA / 1000 scene units.
KM_PER_M = DIORAMA / 1000

# Rect = (x0, y0, x1, y1) in model metres around the site centre.
Rect = tuple[float, float, float, float]

# --- Homestead: the Tractor VR farmyard, taken from the sim -------------------------------------------------------
# The FBXs are Mara's own generated models from the public TractorVR repo (tools/blender/*.py), downloaded at this
# pinned commit (they are Git LFS objects, hence the media.githubusercontent.com host).
TRACTORVR_COMMIT = "a92d128dd25a452cc10070229a82528b2f978b67"
TRACTORVR_FBX_URL = "https://media.githubusercontent.com/media/BorbMaty/TractorVR/{commit}/Assets/Models/Env/{name}.fbx"

# (asset, x, y) of each asset's origin, from WorldLayout in TractorVR's Assets/Scripts/Ground.cs (Unity x east,
# z north = y here). Fences.fbx is in world coordinates (origin 0, 0) and holds the Székely yard gate (GateX 28).
# The plough stands at the head of the furrows it just made (in the sim it parks in the shed, where the roof would
# hide it from the map's view). No trailer: its parts are assembled by the sim's code, not in the FBX.
FARM: list[tuple[str, float, float]] = [
    ("Barn", -37.0, 0.0),
    ("Shed", 0.0, -37.0),
    ("Farmhouse", 35.5, 13.5),
    ("Silos", 25.0, -38.0),
    ("Fences", 0.0, 0.0),
    ("BaleStack", -37.0, 16.5),
    ("ImplPlough", -20.0, 25.0),
]
# Footprints (WorldLayout areas, plus the fences' extent), for the site checks.
FARM_FOOTPRINT: list[Rect] = [
    (-26.0, -42.0, 26.0, 22.0),  # concrete yard
    (-44.0, -12.0, -30.0, 12.0),  # barn
    (-18.0, -42.0, 18.0, -32.0),  # machine shed
    (31.0, 6.0, 40.0, 21.0),  # farmhouse
    (17.0, -44.0, 33.0, -32.0),  # silos
    (25.5, -25.1, 44.1, 22.1),  # fences and the gate
]
# Concrete yard, drawn as a slab (the sim's Ground.Concrete area).
YARD: Rect = FARM_FOOTPRINT[0]
# Freshly ploughed field north of the yard: the sim's plough lesson. Furrow ridges run east-west.
FIELD: Rect = (-28.0, 28.0, 28.0, 60.0)
# Stylised furrow spacing (a real one is ~0.3 m, invisible at map scale): 3 m x 20 = 60 m, ~8 px at full size.
FURROW_SPACING_M = 3.0


def furrows(field: Rect = FIELD, spacing_m: float = FURROW_SPACING_M) -> list[float]:
    """y of each furrow ridge across the field, evenly spaced and inside it.

    Args:
        field: the field rect, model metres.
        spacing_m: centre-to-centre ridge distance, model metres.

    Returns:
        Ridge y positions in model metres, south to north.
    """
    _, y0, _, y1 = field
    n = int((y1 - y0) // spacing_m)
    margin = (y1 - y0 - (n - 1) * spacing_m) / 2  # centre the ridges in the field
    return [y0 + margin + i * spacing_m for i in range(n)]


# --- Watchtower: PrinterMonitor --------------------------------------------------------------------------------------
# A watch over machines that raises the alarm, in the style of the Transylvanian fortified-church towers: a stone
# shaft, an overhanging timber watch gallery and a steep tiled pyramid roof (the red square that reads from above).
# Three lit lantern windows in the gallery face west, south and east (the three cameras); the north side faces the
# mountains. The beacon basket on the roof's apex is the alarm.
TOWER_BASE_M = 12.0  # plinth side
TOWER_SIDE_M = 8.0  # shaft side
TOWER_HEIGHT_M = 18.0  # top of the shaft (the gallery floor)
COURSE_M = 1.5  # stone course height: the horizontal bands, like print layer lines
GALLERY_SIDE_M, GALLERY_HEIGHT_M = 10.0, 4.0
ROOF_SIDE_M, ROOF_HEIGHT_M = 11.0, 12.0  # eaves overhang the gallery by 0.5 m
LANTERN_FACES = ("west", "south", "east")
TOWER_FOOTPRINT: list[Rect] = [(-6.0, -6.0, 6.0, 6.0)]

# Signal beacons beside the road from the Watchtower down to the Capital: the edge device reporting to the cloud,
# passed along the route. Distances along the road from the tower, km of ground; set off to the left-hand
# (south-east) side walking down from the tower, so they stand at the roadside rather than on it.
BEACON_STEPS_KM = (1.2, 2.4, 3.6)
BEACON_OFFSET_KM = 0.12


def beacon_spots(road: list[tuple[float, float]], width_km: float, height_km: float) -> list[tuple[float, float]]:
    """Heightmap positions of the signal beacons along the Watchtower road, walking from the tower.

    Args:
        road: the road's waypoints as (x, y) heightmap fractions (x east, y south), Capital first, tower last
            (gen_island.ROADS["watchtower"]).
        width_km, height_km: ground size of the map, km (fractions are not square).

    Returns:
        (x, y) heightmap fractions, one per BEACON_STEPS_KM entry, nearest the tower first.

    Raises:
        ValueError: if a step lies beyond the end of the road.
    """
    # Work in km (x east, y south), from the tower down.
    pts = [(x * width_km, y * height_km) for x, y in reversed(road)]
    spots = []
    for step in BEACON_STEPS_KM:
        walked = 0.0
        for (x0, y0), (x1, y1) in pairwise(pts):
            seg = math.hypot(x1 - x0, y1 - y0)
            if walked + seg >= step:
                t = (step - walked) / seg
                ux, uy = (x1 - x0) / seg, (y1 - y0) / seg
                # (uy, -ux) is the walking direction turned to its left, in this y-south frame.
                ox, oy = uy * BEACON_OFFSET_KM, -ux * BEACON_OFFSET_KM
                spots.append(((x0 + t * (x1 - x0) + ox) / width_km, (y0 + t * (y1 - y0) + oy) / height_km))
                break
            walked += seg
        else:
            raise ValueError(f"beacon step {step} km is beyond the road's end")
    return spots


# --- Observatory: the Solar System digital twin --------------------------------------------------------------------
# A model of the sky that tracks the real one: a domed observatory on the highest peak with an orrery (the model)
# on its terrace, beside the telescope (the real sky), and three signal lamps for the twin's ok / warning / fault.
# The dome is verdigris copper, not white: white would vanish into the snow on the peak.
# Sized up from the first draft (dome 6.4 m): at the fly-to zoom that dome was a 12 px dot. The terrace cannot grow
# further: its flat pad must stop short of the map's highest point (gen_island.PADS).
TERRACE_RADIUS_M, TERRACE_HEIGHT_M = 16.0, 2.0  # octagonal stone terrace (corner radius)
TERRACE_INNER_M = TERRACE_RADIUS_M * math.cos(math.pi / 8)  # the octagon's edge midpoints: the usable radius
DRUM_RADIUS_M, DRUM_HEIGHT_M = 8.5, 10.0
DOME_RADIUS_M = 9.0
SLIT_WIDTH_M = 2.0  # the open shutter, facing south (toward the map's viewer)
ORRERY_CENTRE_M = (10.6, -4.7)  # midway between the drum (8.5) and the terrace edge (14.8)
ORRERY_PLINTH_M = 6.0  # diameter of its stone plinth
# (ring radius, planet radius, planet angle in degrees) for each orbit, inner first.
ORRERY_ORBITS = [(1.2, 0.30, 40.0), (1.85, 0.40, 160.0), (2.5, 0.45, 280.0)]
LAMPS = ("Lit_Ok", "Lit_Warn", "Lit_Fault")  # south to north on the terrace's west side
LAMP_SPOTS_M = [(-12.0, -4.0 + 2.0 * i) for i in range(len(LAMPS))]


# --- Capital: About (education and skills) ----------------------------------------------------------------------------
# The crossroads where everything meets: a walled town with the academy hall and its clock tower (the degree) on the
# market square, and a gate in the wall for each road out to a landmark (gen_island.ROADS).
WALL_RADIUS_M, WALL_HEIGHT_M, WALL_THICK_M = 38.0, 7.0, 2.2
WALL_SEGMENTS = 32
GATE_TOWER_M = 8.0  # side of a gate tower
GATE_GAP_M = 5.0  # street width at each gate (100 m on the map); wider streets emptied the town between close gates
SQUARE: Rect = (-11.0, -9.0, 11.0, 5.0)  # market square, south of the hall
HALL: Rect = (-10.0, 5.5, 10.0, 11.5)  # academy hall on the square's north side
# Side 6.4: wider than the hall's 6 m depth, so the tower's faces are not in the same planes as the hall's walls.
CLOCK_TOWER_M = (6.4, 28.0)  # side, height to the foot of the spire
HALL_EAVE_M = 0.5  # the hall roof's overhang past its walls
# Farthest point of the square, or of the hall's roof, from the town centre.
CORE_REACH_M = max(
    math.hypot(max(abs(x0), abs(x1)) + pad, max(abs(y0), abs(y1)) + pad)
    for (x0, y0, x1, y1), pad in ((SQUARE, 0.0), (HALL, HALL_EAVE_M))
)
# Rings of houses between the core and the wall: centre radius of each ring. Houses stand with their long side to
# the ring street (ridge along the street), HOUSE_DEPTH_M deep, HOUSE_LENGTHS_M long, HOUSE_GAP_M apart. Their roofs
# overhang by HOUSE_ROOF_EXTRA_M (along, across); the rings are spaced so the roofs clear the core, each other and
# the wall.
HOUSE_RINGS_M = (19.5, 26.2, 33.0)
HOUSE_DEPTH_M = 6.0
HOUSE_LENGTHS_M = (6.0, 7.0, 8.0)
HOUSE_GAP_M = 1.2
HOUSE_ROOF_EXTRA_M = (0.6, 0.6)


def gate_yaws(roads: dict[str, list], width_km: float, height_km: float) -> list[float]:
    """Direction of each road as it leaves the Capital: where the gates go.

    Args:
        roads: road name -> waypoints as (x, y) heightmap fractions, each starting at the Capital.
        width_km, height_km: ground size of the map, km.

    Returns:
        Scene yaw of each road's first leg, degrees counter-clockwise from east, in the roads' order.
    """
    return [leg_yaw(points[0], points[1], width_km, height_km) for points in roads.values()]


def angle_gap_deg(a: float, b: float) -> float:
    """Smallest angle between two directions.

    Args:
        a, b: directions, degrees (any range).

    Returns:
        The angle between them, degrees, 0-180.
    """
    return abs((a - b + 180) % 360 - 180)


def houses(gates_deg: list[float], seed: int = 7) -> list[tuple[float, float, float, float]]:
    """Houses in rings around the square, leaving a street open at each gate.

    Args:
        gates_deg: gate directions (gate_yaws), degrees.
        seed: fixed, so the town is the same on every render.

    Returns:
        (x, y, yaw_deg, length_m) per house: centre in model metres, the long side (ridge) along yaw_deg.
    """
    rng = random.Random(seed)
    out = []
    for r in HOUSE_RINGS_M:
        inner = r - HOUSE_DEPTH_M / 2  # tightest radius: neighbours are spaced along it, so their corners never touch
        a = rng.uniform(0, 360)
        end = a + 360
        while True:
            length = rng.choice(HOUSE_LENGTHS_M)
            step = math.degrees((length + HOUSE_GAP_M) / inner)
            if a + step > end:
                break
            mid = a + step / 2
            # Leave the street to each gate clear: half the gap plus half the house, as an angle at this ring.
            if all(angle_gap_deg(mid, g) > math.degrees((GATE_GAP_M + length) / 2 / inner) for g in gates_deg):
                t = math.radians(mid)
                out.append((r * math.cos(t), r * math.sin(t), mid + 90, length))
            a += step
    return out


# --- Harbor: Contact -----------------------------------------------------------------------------------------------
# Reaching out: messages leave from here. A stone quay on the harbour basin with a timber pier, one boat moored and
# one under sail heading out, a breakwater ending in a lighthouse (its lamp lit at night), and the harbour master's
# house with its flag. Laid out in a frame turned toward the water: x runs out to sea along HARBOR_SEA_YAW_DEG (the
# bearing of the nearest water from the landmark, measured on the seed-21 map), y to its left.
HARBOR_SEA_YAW_DEG = -137.0
HARBOR_QUAY: Rect = (-12.0, -14.0, 38.0, 14.0)  # runs out past the shore (~35 m) into the basin
HARBOR_PIER: Rect = (38.0, -8.0, 62.0, -4.0)  # timber deck on posts
HARBOR_HOUSE: Rect = (-10.5, 4.0, -1.5, 12.0)  # the harbour master's house
HARBOR_FLAG_M = (1.0, 12.0)  # flagpole beside it
HARBOR_WAREHOUSES: list[Rect] = [(-1.0, -12.5, 17.0, -5.5), (8.0, 6.0, 20.0, 12.0)]
# (x, y, heading in the harbour frame in degrees, sailing): moored at the pier, and one leaving under sail.
HARBOR_BOATS = [(52.0, -11.5, 0.0, False), (84.0, 4.0, 10.0, True)]
HARBOR_BREAKWATER = [(38.0, 14.0), (56.0, 22.0), (74.0, 26.0)]  # rubble arm from the quay's corner
HARBOR_LIGHTHOUSE_M = (77.0, 27.0)
HARBOR_FOOTING_M = 30.0  # quay, pier posts, breakwater and lighthouse reach this far below sea level, model metres


def harbor_to_frac(
    spot: tuple[float, float], xy_m: tuple[float, float], width_km: float, height_km: float
) -> tuple[float, float]:
    """Heightmap position of a point given in the Harbor's frame.

    Args:
        spot: (x, y) heightmap fractions of the Harbor (x east, y south).
        xy_m: point in the harbour frame (x out to sea, y to its left), model metres.
        width_km, height_km: ground size of the map, km.

    Returns:
        (x, y) heightmap fractions.
    """
    t = math.radians(HARBOR_SEA_YAW_DEG)
    x_m, y_m = xy_m
    east_km = (x_m * math.cos(t) - y_m * math.sin(t)) * KM_PER_M
    north_km = (x_m * math.sin(t) + y_m * math.cos(t)) * KM_PER_M
    return spot[0] + east_km / width_km, spot[1] - north_km / height_km


# --- Village: Sapi-Foglalo ------------------------------------------------------------------------------------------
# Booking rooms in one building: a Mezőség village along a winding street (the Village road running on through it),
# dominated by a four-storey hall (the app's four floor plans) whose windows are booked (lit at night) or free (dark),
# with three houses round its yard (the team of three). Frame: x along the street (the road's arrival direction),
# y to its left.
STREET_SWAY_M, STREET_WAVE_M = 4.0, 25.0  # the street's S-bend: y = sway * sin(x / wave)
STREET_HALF_M = 46.0  # houses from -46 to +46 m along the street
VILLAGE_HOUSE_STEP_M = 11.5
VILLAGE_HOUSE_M = (6.5, 10.0)  # width along the street, depth (gable end to the street)
VILLAGE_HOUSE_SET_M = 9.0  # street centre to house centre
HALL_RECT: Rect = (-12.0, -27.0, 12.0, -15.0)  # south of the street (right-hand side): its long face to the street
HALL_FLOORS, HALL_FLOOR_M = 4, 3.6
HALL_WINDOWS_PER_FLOOR = 8  # on each long side
HALL_YARD: Rect = (-12.0, -14.0, 12.0, -5.0)
HALL_CLEAR_M = 24.0  # no street houses on the hall's side within this distance along the street
YARD_HOUSES = [(-19.0, -20.0, 90.0), (19.0, -20.0, 90.0), (0.0, -36.0, 0.0)]  # (x, y, yaw): the team of three


def street_y(x_m: float) -> float:
    """The street's centre line across the village.

    Args:
        x_m: position along the street, model metres (village frame).

    Returns:
        The street centre's y at x_m, model metres.
    """
    return STREET_SWAY_M * math.sin(x_m / STREET_WAVE_M)


def village_houses() -> list[tuple[float, float, float]]:
    """Houses along both sides of the street, gable ends to it, leaving the hall's side clear around the hall.

    Returns:
        (x, y, yaw_deg) per house in the village frame: centre in model metres; the house's depth (and ridge) along
        yaw_deg, its gable end facing the street.
    """
    out = []
    n = int(2 * STREET_HALF_M // VILLAGE_HOUSE_STEP_M)
    for i in range(n + 1):
        x = -STREET_HALF_M + i * VILLAGE_HOUSE_STEP_M
        slope = math.degrees(math.atan(STREET_SWAY_M / STREET_WAVE_M * math.cos(x / STREET_WAVE_M)))
        for side in (1, -1):
            if side == -1 and abs(x) < HALL_CLEAR_M:
                continue
            out.append((x, street_y(x) + side * VILLAGE_HOUSE_SET_M, slope + 90))
    return out


def bookings(seed: int = 4) -> list[bool]:
    """Which of the hall's windows are booked (lit at night): one per window, in build_village's order: per long
    side (street side first), then floor (ground floor first), then window along x.

    Args:
        seed: fixed, so the night render shows the same bookings every time.

    Returns:
        HALL_FLOORS * HALL_WINDOWS_PER_FLOOR * 2 flags; True = booked.
    """
    rng = random.Random(seed)
    return [rng.random() < 0.55 for _ in range(HALL_FLOORS * HALL_WINDOWS_PER_FLOOR * 2)]


# Crop k (1-8) is stored as k * FIELD_CODE_STEP in fields.png (gen_island.field_mask); scene.py's colour ramp reads
# the bands back. Here, not in gen_island, because Blender's Python (scene.py) cannot import gen_island (PIL).
FIELD_CODE_STEP = 28

# --- Harvest Fields: AgriCulture CNN ----------------------------------------------------------------------------------
# The field patchwork is painted into the terrain (gen_island.field_mask); at the landmark itself, the sim's haystacks
# and a bale stack (TractorVR's Haystack and BaleStack FBXs): (asset, x, y, yaw) in model metres.
HAY: list[tuple[str, float, float, float]] = [
    ("Haystack", -6.0, 4.0, 0.0),
    ("Haystack", 2.0, 9.0, 30.0),
    ("Haystack", 9.0, 2.0, 60.0),
    ("Haystack", 3.0, -6.0, 15.0),
    ("BaleStack", -8.0, -7.0, 20.0),
]


def leg_yaw(p0: tuple[float, float], p1: tuple[float, float], width_km: float, height_km: float) -> float:
    """Scene direction from one heightmap point to another.

    Args:
        p0, p1: (x, y) heightmap fractions (x east, y south).
        width_km, height_km: ground size of the map, km (fractions are not square).

    Returns:
        Direction from p0 to p1, degrees counter-clockwise from east (scene y north).
    """
    return math.degrees(math.atan2(-(p1[1] - p0[1]) * height_km, (p1[0] - p0[0]) * width_km))  # map y runs south


# --- All sites -------------------------------------------------------------------------------------------------------


def reach_m(rects: list[Rect]) -> float:
    """Farthest corner of any rect from the site centre.

    Args:
        rects: footprint rects, model metres around the site centre.

    Returns:
        Distance of the farthest corner, model metres.
    """
    return max(math.hypot(x, y) for x0, y0, x1, y1 in rects for x in (x0, x1) for y in (y0, y1))


# How far each modelled site reaches from its centre, model metres; tests check it stays on its flat pad
# (gen_island.PADS). The round sites use their radius: their bounding rects would overstate it by 40 %.
REACH_M: dict[str, float] = {
    "homestead": reach_m([*FARM_FOOTPRINT, FIELD]),
    "watchtower": reach_m(TOWER_FOOTPRINT),
    "capital": WALL_RADIUS_M + GATE_TOWER_M / 2 * math.sqrt(2),
    "observatory": TERRACE_RADIUS_M,
    "village": max(
        math.hypot(
            STREET_HALF_M + VILLAGE_HOUSE_M[1] / 2, STREET_SWAY_M + VILLAGE_HOUSE_SET_M + VILLAGE_HOUSE_M[1] / 2
        ),
        reach_m([HALL_RECT]) + 2.0,
        max(math.hypot(x, y) for x, y, _ in YARD_HOUSES) + VILLAGE_HOUSE_M[1] / 2,
    ),
    # The Harbor's buildings only: the quay, pier and breakwater run on into the water, which no pad flattens.
    "harbor": reach_m([HARBOR_HOUSE, *HARBOR_WAREHOUSES]),
}
