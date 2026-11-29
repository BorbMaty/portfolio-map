"""Landmark site layouts in plain Python (no bpy): what goes where at each landmark.

landmarks.py builds the models in Blender from these numbers; tests/test_sites.py checks them against the
generated terrain. Parts are laid out in real-world metres around the site centre (x east, y north, z up), as a
builder would measure them, and the whole site is then drawn DIORAMA times larger: at 8192 px one pixel is ~8 m,
so a real-size barn would be 2 x 3 px (decided 2026-11-29: ~20x, so a site is ~1-1.5 km and ~100 px at the
fly-to zoom).
"""

from __future__ import annotations

import math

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

# Signal beacons stepping down from the tower toward the Capital: the edge device reporting to the cloud.
# Distances along the line from the Watchtower to the Capital, km of ground.
BEACON_STEPS_KM = (1.2, 2.4, 3.6)


def beacon_spots(
    tower: tuple[float, float], capital: tuple[float, float], width_km: float, height_km: float
) -> list[tuple[float, float]]:
    """Heightmap positions of the signal beacons on the line from the Watchtower to the Capital.

    Args:
        tower, capital: (x, y) heightmap fractions (x east, y south), as in gen_island.LANDMARKS.
        width_km, height_km: ground size of the map, km (fractions are not square).

    Returns:
        (x, y) heightmap fractions, one per BEACON_STEPS_KM entry, nearest the tower first.
    """
    dx_km, dy_km = (capital[0] - tower[0]) * width_km, (capital[1] - tower[1]) * height_km
    length_km = math.hypot(dx_km, dy_km)
    return [
        (tower[0] + dx_km * s / length_km / width_km, tower[1] + dy_km * s / length_km / height_km)
        for s in BEACON_STEPS_KM
    ]


# --- All sites -------------------------------------------------------------------------------------------------------
# Footprint of each modelled site, model metres; tests check these stay on their flat pad (gen_island.PADS).
FOOTPRINTS: dict[str, list[Rect]] = {
    "homestead": [*FARM_FOOTPRINT, FIELD],
    "watchtower": TOWER_FOOTPRINT,
}


def reach_m(rects: list[Rect]) -> float:
    """Farthest corner of any rect from the site centre.

    Args:
        rects: footprint rects, model metres around the site centre.

    Returns:
        Distance of the farthest corner, model metres.
    """
    return max(math.hypot(x, y) for x0, y0, x1, y1 in rects for x in (x0, x1) for y in (y0, y1))
