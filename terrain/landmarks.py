"""Build the landmark models in Blender at their generated spots (phase 3.1). Called by scene.py.

Each landmark hangs under an empty ("root") at its spot on the terrain, scaled by sites.KM_PER_M, so the parts
below are placed in plain model metres (x east, y north, z up). Layouts and their reasons live in sites.py;
this file only turns them into geometry. Materials are flat colours for now (real textures in 3.1b); every
`Lit_*` material is a light that the night render (3.1c) switches on through its emission strength.
"""

from __future__ import annotations

import hashlib
import logging
import math
import urllib.request
from itertools import pairwise
from pathlib import Path

import bpy
from mathutils import Vector

import sites

log = logging.getLogger(__name__)

# name: (base colour, roughness, emission colour or None). Linear RGB.
MATERIALS: dict[str, tuple[tuple[float, float, float], float, tuple[float, float, float] | None]] = {
    "Stone": ((0.42, 0.39, 0.34), 0.9, None),
    "StoneDark": ((0.26, 0.24, 0.21), 0.9, None),
    "Iron": ((0.08, 0.08, 0.08), 0.5, None),
    "Concrete": ((0.50, 0.50, 0.47), 0.9, None),
    "Yard": ((0.13, 0.12, 0.10), 0.95, None),  # worn, dusty concrete: darker than the sim, so the buildings lead
    "Soil": ((0.16, 0.10, 0.06), 1.0, None),
    "SoilRidge": ((0.24, 0.16, 0.10), 1.0, None),
    "Lit_Lantern": ((0.75, 0.55, 0.25), 0.3, (1.0, 0.70, 0.35)),
    "Lit_Beacon": ((0.80, 0.30, 0.05), 0.6, (1.0, 0.45, 0.10)),
    "Lit_Window": ((0.10, 0.12, 0.15), 0.2, (1.0, 0.75, 0.40)),
    "Lit_Slit": ((0.06, 0.06, 0.08), 0.5, (1.0, 0.80, 0.50)),  # the dome's open shutter: dark by day, glows at night
    # The digital twin's status lamps: vivid by day too, so they read as signals and not as decoration.
    "Lit_Ok": ((0.10, 0.60, 0.15), 0.3, (0.2, 1.0, 0.3)),
    "Lit_Warn": ((0.85, 0.55, 0.05), 0.3, (1.0, 0.65, 0.1)),
    "Lit_Fault": ((0.75, 0.08, 0.05), 0.3, (1.0, 0.15, 0.1)),
    "Verdigris": ((0.20, 0.42, 0.34), 0.5, None),  # weathered copper dome: reads against the snow on the peak
    "Brass": ((0.55, 0.40, 0.12), 0.3, None),
    "Paving": ((0.48, 0.44, 0.38), 0.9, None),
    "Street": ((0.20, 0.17, 0.13), 0.95, None),  # the town's packed-earth floor, darker than the square
    "Slate": ((0.10, 0.11, 0.13), 0.6, None),  # the academy's roofs: dark, so they stand out among the red ones
    "ClockFace": ((0.85, 0.85, 0.80), 0.5, None),
    "Glass": ((0.10, 0.12, 0.15), 0.2, None),  # a free room's window: dark day and night
    "Lit_Lighthouse": ((0.85, 0.80, 0.60), 0.2, (1.0, 0.90, 0.60)),
    "LighthouseWhite": ((0.85, 0.85, 0.82), 0.5, None),
    "RedPaint": ((0.55, 0.06, 0.04), 0.5, None),
    "Flag": ((0.50, 0.05, 0.04), 0.8, None),  # the site's accent red
    "Hull": ((0.18, 0.12, 0.08), 0.7, None),
    "Sail": ((0.88, 0.85, 0.78), 0.9, None),
    "Env_HayStack": ((0.62, 0.52, 0.28), 1.0, None),
    "Env_HayGrey": ((0.45, 0.42, 0.35), 1.0, None),
    # TractorVR's Env_* materials (only names in the FBX), as flat colours close to their textures.
    "Env_Plaster": ((0.80, 0.79, 0.74), 0.9, None),
    "Env_PlasterBase": ((0.30, 0.35, 0.40), 0.9, None),
    "Env_PlasterHouse": ((0.75, 0.58, 0.30), 0.9, None),
    "Env_PlasterVillage": ((0.80, 0.79, 0.74), 0.9, None),
    "Env_Boards": ((0.33, 0.26, 0.19), 0.9, None),
    "Env_BoardsDark": ((0.17, 0.12, 0.09), 0.9, None),
    "Env_Timber": ((0.22, 0.15, 0.10), 0.9, None),
    "Env_RoofTiles": ((0.50, 0.17, 0.09), 0.8, None),
    "Env_Corrugated": ((0.42, 0.42, 0.40), 0.6, None),
    "Env_Concrete": ((0.50, 0.50, 0.47), 0.9, None),
    "Env_SiloSteel": ((0.62, 0.64, 0.65), 0.4, None),
    "Env_Steel": ((0.35, 0.36, 0.37), 0.4, None),
    "Env_PaintWhite": ((0.85, 0.85, 0.83), 0.6, None),
    "Env_PaintYellow": ((0.80, 0.60, 0.05), 0.6, None),
    "Env_PaintGreen": ((0.10, 0.28, 0.14), 0.6, None),
    "Env_Hay": ((0.62, 0.52, 0.28), 1.0, None),
    "Env_HayOld": ((0.45, 0.40, 0.26), 1.0, None),
    # The implements (Impl_*), in their sim paint: blue plough, green trailer.
    "Impl_Blue": ((0.03, 0.12, 0.45), 0.5, None),
    "Impl_Green": ((0.06, 0.25, 0.08), 0.5, None),
    "Impl_Yellow": ((0.80, 0.60, 0.05), 0.5, None),
    "Impl_White": ((0.85, 0.85, 0.83), 0.5, None),
    "Impl_Steel": ((0.35, 0.36, 0.37), 0.4, None),
    "Impl_Cast": ((0.20, 0.20, 0.20), 0.6, None),
    "Impl_Chrome": ((0.70, 0.70, 0.70), 0.2, None),
    "Impl_Polished": ((0.60, 0.60, 0.60), 0.25, None),
    "Impl_Rubber": ((0.03, 0.03, 0.03), 0.9, None),
    "Impl_Lamp": ((0.80, 0.10, 0.05), 0.3, None),
    "Impl_Amber": ((0.90, 0.50, 0.05), 0.3, None),
}
FALLBACK = "Concrete"  # an Env_* name not listed above: grey, and a warning in the log


def material(name: str) -> bpy.types.Material:
    """The flat-colour material `name` (created on first use).

    Args:
        name: a MATERIALS key; Blender's duplicate suffixes (".001") are ignored.

    Returns:
        The material. Lit_* materials (and window glass) get an emission colour at strength 0: off by day.
    """
    base = name.split(".")[0]
    if base == "Env_Glass":  # the sim's window glass: lit at night like the other windows
        base = "Lit_Window"
    if base not in MATERIALS:
        log.warning("no colour for material %s, using %s", name, FALLBACK)
        base = FALLBACK
    mat = bpy.data.materials.get(f"LM_{base}")
    if mat:
        return mat
    colour, rough, emit = MATERIALS[base]
    mat = bpy.data.materials.new(f"LM_{base}")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*colour, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1)
        bsdf.inputs["Emission Strength"].default_value = 0.0
    return mat


def ground_km(terrain: bpy.types.Object, x_km: float, y_km: float) -> float:
    """Height of the displaced terrain surface under a scene point.

    Args:
        terrain: the displaced terrain object.
        x_km, y_km: scene position, km (x east, y north).

    Returns:
        Ground height, km (scene z).

    Raises:
        RuntimeError: if the point is off the terrain (the downward ray misses it).
    """
    # Scene ray cast: world space (Object.ray_cast works in the terrain's scaled local space and misses). A landmark
    # already built above the point is skipped by casting again from just under it.
    depsgraph = bpy.context.evaluated_depsgraph_get()
    origin = Vector((x_km, y_km, 100.0))
    while True:
        hit, loc, _, _, ob, _ = bpy.context.scene.ray_cast(depsgraph, origin, Vector((0, 0, -1)))
        if not hit or ob.name == terrain.name:
            break
        origin = loc - Vector((0, 0, 1e-4))
    if not hit:
        raise RuntimeError(f"no terrain under ({x_km:.2f}, {y_km:.2f}) km")
    return loc.z


def site_root(
    name: str,
    terrain: bpy.types.Object,
    x_frac: float,
    y_frac: float,
    size_km: tuple[float, float],
    half_m: float = 0.0,
) -> bpy.types.Object:
    """Empty at a heightmap spot on the ground, scaled so its children are in model metres.

    Args:
        name: object name.
        terrain: the terrain object (for the ground height).
        x_frac, y_frac: spot as heightmap fractions (x east, y south).
        size_km: (width, height) of the ground, km.
        half_m: half the footprint, model metres: the root sits at the lowest ground under the footprint's corners,
            so nothing floats on a slope (the uphill side sinks in instead). 0 = ground at the spot itself.

    Returns:
        The empty (scale KM_PER_M), linked to the scene.
    """
    x_km, y_km = (x_frac - 0.5) * size_km[0], (0.5 - y_frac) * size_km[1]
    h = half_m * sites.KM_PER_M
    z_km = min(ground_km(terrain, x_km + dx, y_km + dy) for dx in (-h, 0, h) for dy in (-h, 0, h))
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.location = (x_km, y_km, z_km)
    root.scale = (sites.KM_PER_M,) * 3
    return root


def part(
    root: bpy.types.Object,
    kind: str,
    centre: tuple[float, float, float],
    size: tuple[float, float, float],
    mat: str,
    yaw_deg: float = 0.0,
    verts: int = 12,
) -> bpy.types.Object:
    """One primitive under `root`, in model metres.

    Args:
        root: parent empty (site_root).
        kind: "box", "cyl", "cone" (apex up, base `size` x/y), "sphere" or "ring" (a flat torus: `size` x is its
            outer diameter, z its thickness; x and y must match).
        centre: centre of the part's bounding box, model metres.
        size: full extent along x, y, z, model metres.
        mat: MATERIALS name.
        yaw_deg: turn about z, degrees.
        verts: sides of a cylinder or cone.

    Returns:
        The new mesh object.

    Raises:
        ValueError: on an unknown kind.
    """
    if kind == "box":
        bpy.ops.mesh.primitive_cube_add(size=1)
    elif kind == "cyl":
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=0.5, depth=1)
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=0.5, depth=1)
    elif kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=2 * verts, ring_count=verts, radius=0.5)
    elif kind == "ring":
        # Built at its true size: scaling a torus would squash its tube.
        bpy.ops.mesh.primitive_torus_add(
            major_segments=4 * verts, minor_segments=6, major_radius=(size[0] - size[2]) / 2, minor_radius=size[2] / 2
        )
    else:
        raise ValueError(f"unknown part kind {kind}")
    ob = bpy.context.active_object
    ob.parent = root  # identity parent inverse: location, rotation and scale are in the root's (metre) space
    ob.location, ob.scale = centre, (1, 1, 1) if kind == "ring" else size
    ob.rotation_euler.z = math.radians(yaw_deg)
    ob.data.materials.append(material(mat))
    return ob


def pyramid(root: bpy.types.Object, base: tuple[float, float, float], side: float, height: float, mat: str) -> None:
    """Square pyramid roof (or spire) under `root`.

    Args:
        root: parent empty (site_root).
        base: centre of the roof's base, model metres.
        side: side of the square base, model metres.
        height: base to apex, model metres.
        mat: MATERIALS name.
    """
    # A four-sided cone is a pyramid; its corners sit on the radius, so the side is size / sqrt(2), and a 45 degree
    # turn squares it with the walls.
    d = side * math.sqrt(2)
    part(root, "cone", (base[0], base[1], base[2] + height / 2), (d, d, height), mat, yaw_deg=45, verts=4)


def gable(
    root: bpy.types.Object,
    centre: tuple[float, float, float],
    length: float,
    width: float,
    rise: float,
    mat: str,
    yaw_deg: float = 0.0,
) -> None:
    """Pitched roof: a triangular prism with its ridge along the local x axis.

    Args:
        root: parent empty (site_root).
        centre: middle of the roof's base (the eaves level), model metres.
        length: along the ridge, model metres.
        width: eave to eave, model metres.
        rise: eaves to ridge, model metres.
        mat: MATERIALS name.
        yaw_deg: turn about z, degrees.
    """
    lx, wy = length / 2, width / 2
    verts = [(-lx, -wy, 0), (lx, -wy, 0), (lx, 0, rise), (-lx, 0, rise), (-lx, wy, 0), (lx, wy, 0)]
    faces = [(0, 1, 2, 3), (4, 3, 2, 5), (0, 3, 4), (1, 5, 2), (0, 4, 5, 1)]
    mesh = bpy.data.meshes.new("Gable")
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(material(mat))
    ob = bpy.data.objects.new("Gable", mesh)
    bpy.context.collection.objects.link(ob)
    ob.parent, ob.location = root, centre
    ob.rotation_euler.z = math.radians(yaw_deg)


def fetch(url: str, path: Path, sha256: str | None = None) -> Path:
    """Download `url` to `path`, once (an existing file is kept).

    Args:
        url: the file's URL.
        path: where to keep it.
        sha256: expected hex digest of the download, for files whose URL carries no version: a changed or broken
            file then fails here instead of quietly rendering a different map. None = trust the URL (a pinned commit).

    Returns:
        `path`.

    Raises:
        RuntimeError: if the download fails (offline, stalled, or not found) or its digest does not match.
    """
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        # Download to .part and rename when complete: an interrupted run must not leave a truncated file in the cache.
        part_path = path.with_suffix(".part")
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                data = resp.read()
        except OSError as e:
            raise RuntimeError(f"could not download {url}: {e}") from e
        if sha256 and hashlib.sha256(data).hexdigest() != sha256:
            raise RuntimeError(f"{url} changed: sha256 {hashlib.sha256(data).hexdigest()}, expected {sha256}")
        part_path.write_bytes(data)
        part_path.replace(path)
    return path


def fetch_fbx(name: str, cache: Path) -> Path:
    """Download a TractorVR asset FBX at the pinned commit, once.

    Args:
        name: asset name, e.g. "Barn" (Assets/Models/Env/<name>.fbx in TractorVR).
        cache: folder to keep the downloads in.

    Returns:
        Path of the cached FBX.

    Raises:
        RuntimeError: if the download fails (offline, stalled, or the asset is not at that commit).
    """
    url = sites.TRACTORVR_FBX_URL.format(commit=sites.TRACTORVR_COMMIT, name=name)
    return fetch(url, cache / sites.TRACTORVR_COMMIT[:8] / f"{name}.fbx")


def import_asset(
    asset: str, parent: bpy.types.Object, xy_m: tuple[float, float], cache: Path, yaw_deg: float = 0.0
) -> None:
    """Import a TractorVR asset (its Quest variant) under `parent`, placed in model metres.

    Args:
        asset: FBX name, e.g. "Barn".
        parent: the site's empty (site_root).
        xy_m: where the asset's origin goes, model metres.
        cache: folder for the downloaded FBXs.
        yaw_deg: extra turn about z, degrees.
    """
    holder = bpy.data.objects.new(f"Asset_{asset}", None)
    bpy.context.collection.objects.link(holder)
    holder.parent, holder.location = parent, (*xy_m, 0)
    # TractorVR's FBX export maps Blender (x, y) to Unity (-x, -y): turn back 180 degrees (checked on the barn).
    holder.rotation_euler.z = math.pi + math.radians(yaw_deg)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(fetch_fbx(asset, cache)))
    new = set(bpy.data.objects) - before
    # Each FBX holds a PC (_Full) and a Quest (_Light) variant: keep the light one. Remove whole _Full subtrees
    # first, so no child is left behind unparented (its metre-space transform would then be read as km).
    full = {o for o in new if "_Full" in o.name}
    full |= {c for o in full for c in o.children_recursive}
    for ob in full:
        bpy.data.objects.remove(ob)
    for ob in new - full:
        if ob.parent is None:
            ob.parent = holder
        if ob.type == "MESH":
            for slot in ob.material_slots:
                slot.material = material(slot.material.name if slot.material else FALLBACK)


def build_homestead(
    terrain: bpy.types.Object, spot: tuple[float, float], size_km: tuple[float, float], cache: Path
) -> None:
    """Tractor VR: the sim's own farmyard (barn, shed, silos, farmhouse, Székely gate) and a ploughed field.

    Args:
        terrain: the displaced terrain object.
        spot: (x, y) heightmap fractions of the Homestead.
        size_km: (width, height) of the ground, km.
        cache: folder for the downloaded FBXs.
    """
    root = site_root("LM_homestead", terrain, *spot, size_km)  # on its flat pad (gen_island.PADS)
    for asset, x, y in sites.FARM:
        import_asset(asset, root, (x, y), cache)

    # The yard slab, then the field: dark soil with lighter ridges, each ridge an east-west strip.
    x0, y0, x1, y1 = sites.YARD
    part(root, "box", ((x0 + x1) / 2, (y0 + y1) / 2, -0.15), (x1 - x0, y1 - y0, 0.5), "Yard")
    x0, y0, x1, y1 = sites.FIELD
    part(root, "box", ((x0 + x1) / 2, (y0 + y1) / 2, -0.2), (x1 - x0, y1 - y0, 0.6), "Soil")
    for y in sites.furrows():
        part(root, "box", ((x0 + x1) / 2, y, 0.2), (x1 - x0, sites.FURROW_SPACING_M * 0.45, 0.6), "SoilRidge")


def tower(root: bpy.types.Object) -> None:
    """The Watchtower itself, in model metres around its foot.

    Args:
        root: the site's empty (site_root).
    """
    side, top = sites.TOWER_SIDE_M, sites.TOWER_HEIGHT_M
    part(root, "box", (0, 0, 0), (sites.TOWER_BASE_M,) * 2 + (3.0,), "StoneDark")  # plinth, half sunk in
    part(root, "box", (0, 0, top / 2), (side, side, top), "Stone")
    # Courses: thin proud bands up the shaft, like the layer lines of a print.
    z = sites.COURSE_M
    while z < top - 0.5:
        part(root, "box", (0, 0, z), (side + 0.3, side + 0.3, 0.25), "StoneDark")
        z += sites.COURSE_M
    # Watch gallery: overhanging boards, with a lit lantern window on each watched side; the north stays blind.
    g, gh = sites.GALLERY_SIDE_M, sites.GALLERY_HEIGHT_M
    part(root, "box", (0, 0, top + gh / 2), (g, g, gh), "Env_BoardsDark")
    faces = {"west": (-1, 0), "south": (0, -1), "east": (1, 0)}
    for face in sites.LANTERN_FACES:
        fx, fy = faces[face]
        size = (0.3, 5.0, 2.0) if fx else (5.0, 0.3, 2.0)
        part(root, "box", (fx * g / 2, fy * g / 2, top + gh / 2), size, "Lit_Lantern")
    pyramid(root, (0, 0, top + gh), sites.ROOF_SIDE_M, sites.ROOF_HEIGHT_M, "Env_RoofTiles")
    # Beacon basket on the apex.
    apex = top + gh + sites.ROOF_HEIGHT_M
    part(root, "cyl", (0, 0, apex + 0.5), (1.6, 1.6, 1.0), "Iron", verts=8)
    part(root, "cone", (0, 0, apex + 1.6), (1.4, 1.4, 1.6), "Lit_Beacon", verts=6)


def build_watchtower(
    terrain: bpy.types.Object, spot: tuple[float, float], road: list, size_km: tuple[float, float]
) -> None:
    """PrinterMonitor: the tower on the ridge, and its signal beacons beside the road down to the Capital.

    Args:
        terrain: the displaced terrain object.
        spot: (x, y) heightmap fractions of the Watchtower.
        road: the Watchtower road's waypoints (heightmap.json "roads"), Capital first.
        size_km: (width, height) of the ground, km.
    """
    tower(site_root("LM_watchtower", terrain, *spot, size_km))
    for i, (x, y) in enumerate(sites.beacon_spots(road, *size_km)):
        # Off the pad, on the slope: settle each cairn on the lowest ground under it.
        cairn = site_root(f"LM_watchtower_beacon{i}", terrain, x, y, size_km, half_m=2.0)
        part(cairn, "cyl", (0, 0, 1.0), (4.0, 4.0, 4.0), "StoneDark", verts=8)
        part(cairn, "cyl", (0, 0, 3.4), (2.0, 2.0, 0.8), "Iron", verts=8)
        part(cairn, "cone", (0, 0, 4.4), (1.6, 1.6, 1.6), "Lit_Beacon", verts=6)


def build_observatory(terrain: bpy.types.Object, spot: tuple[float, float], size_km: tuple[float, float]) -> None:
    """Solar System digital twin: a domed observatory on the peak, an orrery beside it, three status lamps.

    Args:
        terrain: the displaced terrain object.
        spot: (x, y) heightmap fractions of the Observatory.
        size_km: (width, height) of the ground, km.
    """
    root = site_root("LM_observatory", terrain, *spot, size_km)  # on its pad (gen_island.PADS)
    th = sites.TERRACE_HEIGHT_M
    part(root, "cyl", (0, 0, th / 2 - 1.0), (2 * sites.TERRACE_RADIUS_M,) * 2 + (th + 2.0,), "StoneDark", verts=8)
    drum_top = th + sites.DRUM_HEIGHT_M
    drum = (2 * sites.DRUM_RADIUS_M,) * 2 + (sites.DRUM_HEIGHT_M,)
    part(root, "cyl", (0, 0, th + sites.DRUM_HEIGHT_M / 2), drum, "Stone", verts=24)
    # The dome is a whole sphere centred at the drum's top: its lower half sinks into the drum, a slightly wider
    # sphere than the drum, so its widest band shows as a lip over the drum's rim, as on a real observatory.
    part(root, "sphere", (0, 0, drum_top), (2 * sites.DOME_RADIUS_M,) * 3, "Verdigris", verts=16)
    # Open shutter: a dark band from the top of the dome down its south side, where the map's camera looks.
    r = sites.DOME_RADIUS_M
    part(root, "box", (0, -r / 2, drum_top + r * 0.62), (sites.SLIT_WIDTH_M, r * 1.1, r * 0.8), "Lit_Slit")
    # Orrery: brass orbits around a brass sun, a planet on each; on a low stone plinth.
    ox, oy = sites.ORRERY_CENTRE_M
    z = th + 0.9
    part(root, "cyl", (ox, oy, th + 0.4), (sites.ORRERY_PLINTH_M, sites.ORRERY_PLINTH_M, 0.8), "StoneDark", verts=16)
    part(root, "sphere", (ox, oy, z + 0.3), (1.2, 1.2, 1.2), "Brass", verts=8)
    for ring_r, planet_r, angle in sites.ORRERY_ORBITS:
        part(root, "ring", (ox, oy, z), (2 * ring_r + 0.12, 2 * ring_r + 0.12, 0.12), "Brass")
        a = math.radians(angle)
        planet = (ox + ring_r * math.cos(a), oy + ring_r * math.sin(a), z)
        part(root, "sphere", planet, (2 * planet_r,) * 3, "Brass", verts=8)
    # Status lamps on posts: ok, warning, fault.
    for (x, y), lamp in zip(sites.LAMP_SPOTS_M, sites.LAMPS, strict=True):
        part(root, "cyl", (x, y, th + 1.5), (0.25, 0.25, 3.0), "Iron", verts=6)
        part(root, "sphere", (x, y, th + 3.3), (1.0, 1.0, 1.0), lamp, verts=8)


def build_capital(
    terrain: bpy.types.Object, spot: tuple[float, float], roads: dict[str, list], size_km: tuple[float, float]
) -> None:
    """About: a walled town at the crossroads, the academy hall and clock tower on its square, a gate per road.

    Args:
        terrain: the displaced terrain object.
        spot: (x, y) heightmap fractions of the Capital.
        roads: road name -> waypoints (heightmap.json "roads"), for the gate directions.
        size_km: (width, height) of the ground, km.
    """
    root = site_root("LM_capital", terrain, *spot, size_km)  # on its pad (gen_island.PADS)
    gates = sites.gate_yaws(roads, *size_km)

    # Town floor inside the wall (the ring streets), then the square and the hall. The hall's windows face the square
    # (south), toward the camera; they light up at night.
    floor = (2 * sites.WALL_RADIUS_M,) * 2 + (0.6,)
    part(root, "cyl", (0, 0, -0.2), floor, "Street", verts=sites.WALL_SEGMENTS)
    x0, y0, x1, y1 = sites.SQUARE
    part(root, "box", ((x0 + x1) / 2, (y0 + y1) / 2, 0.1), (x1 - x0, y1 - y0, 0.4), "Paving")
    x0, y0, x1, y1 = sites.HALL
    hx, hy, hl, hw = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    part(root, "box", (hx, hy, 4.0), (hl, hw, 8.0), "Env_PlasterHouse")
    gable(root, (hx, hy, 8.0), hl + 2 * sites.HALL_EAVE_M, hw + 2 * sites.HALL_EAVE_M, 4.5, "Slate")
    for i in range(7):
        part(root, "box", (x0 + 2.0 + i * (hl - 4.0) / 6, y0 - 0.05, 5.0), (1.2, 0.2, 2.0), "Lit_Window")
    # Clock tower in the middle of the hall, rising through its roof; a clock face on each side; a slate spire.
    side, top = sites.CLOCK_TOWER_M
    part(root, "box", (hx, hy, top / 2), (side, side, top), "Stone")
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        size = (0.2, 3.0, 3.0) if dx else (3.0, 0.2, 3.0)
        part(root, "box", (hx + dx * side / 2, hy + dy * side / 2, top - 3.0), size, "ClockFace")
    pyramid(root, (hx, hy, top), side + 0.6, 12.0, "Slate")

    # Houses in rings, red roofs over plastered walls in the village colours.
    walls = ("Env_PlasterVillage", "Env_PlasterHouse", "Env_Plaster")
    d = sites.HOUSE_DEPTH_M
    for i, (x, y, yaw, length) in enumerate(sites.houses(gates)):
        part(root, "box", (x, y, 2.0), (length, d, 4.0), walls[i % len(walls)], yaw_deg=yaw)
        along, across = sites.HOUSE_ROOF_EXTRA_M
        gable(root, (x, y, 4.0), length + along, d + across, 3.5, "Env_RoofTiles", yaw_deg=yaw)

    # Ring wall in straight segments, open where a road leaves; a gate tower over each opening.
    r, n = sites.WALL_RADIUS_M, sites.WALL_SEGMENTS
    seg_len = 2 * r * math.sin(math.pi / n) + 0.3  # chord, plus a little overlap so the corners close
    seg = (seg_len, sites.WALL_THICK_M, sites.WALL_HEIGHT_M + 1.0)  # 1 m sunk into the ground
    towers = []
    for k in range(n):
        a = 360 * (k + 0.5) / n
        # Leave out only the segment each road passes through; its gate tower (8 m, wider than the 7.5 m segment)
        # stands in its place, at the segment's own angle: at the road's angle it left a strip of the hole open.
        if any(sites.angle_gap_deg(a, g) < 180 / n for g in gates):
            towers.append(a)
            continue
        t = math.radians(a)
        part(root, "box", (r * math.cos(t), r * math.sin(t), sites.WALL_HEIGHT_M / 2 - 0.5), seg, "StoneDark",
             yaw_deg=a + 90)  # fmt: skip
    g = sites.GATE_TOWER_M
    for a in towers:
        t = math.radians(a)
        x, y = r * math.cos(t), r * math.sin(t)
        part(root, "box", (x, y, 5.5), (g, g, 12.0), "Stone", yaw_deg=a)
        pyramid(root, (x, y, 11.5), g + 0.8, 7.0, "Env_RoofTiles")


def build_bridges(terrain: bpy.types.Object, bridges: list[dict], size_km: tuple[float, float]) -> None:
    """A stone bridge at each spot where a road crosses water (heightmap.json "bridges").

    Args:
        terrain: the displaced terrain object.
        bridges: dicts with x, y (heightmap fractions), span_m (map metres) and yaw_deg.
        size_km: (width, height) of the ground, km.
    """
    for i, b in enumerate(bridges):
        root = site_root(f"LM_bridge{i}", terrain, b["x"], b["y"], size_km)
        # span_m is in map metres; the model is drawn DIORAMA times larger, so it is span / DIORAMA model metres.
        span = b["span_m"] / sites.DIORAMA
        yaw = math.radians(b["yaw_deg"])
        half_km = span * sites.KM_PER_M / 2
        # Deck level: the higher bank, so neither end is buried in it.
        x, y = root.location.x, root.location.y
        root.location.z = max(
            ground_km(terrain, x + s * math.cos(yaw) * half_km, y + s * math.sin(yaw) * half_km) for s in (-1, 1)
        )
        part(root, "box", (0, 0, 0.3), (span + 2.0, 4.0, 1.0), "Stone", yaw_deg=b["yaw_deg"])
        for side in (-1, 1):  # parapets
            dx, dy = -math.sin(yaw) * side * 1.8, math.cos(yaw) * side * 1.8
            part(root, "box", (dx, dy, 1.2), (span + 2.0, 0.4, 0.8), "StoneDark", yaw_deg=b["yaw_deg"])
        for s in (-1 / 6, 1 / 6):  # two piers down into the water
            px, py = math.cos(yaw) * span * s, math.sin(yaw) * span * s
            part(root, "box", (px, py, -3.0), (1.6, 4.4, 6.0), "StoneDark", yaw_deg=b["yaw_deg"])


def build_harbor(
    terrain: bpy.types.Object, spot: tuple[float, float], size_km: tuple[float, float], sea_km: float
) -> None:
    """Contact: a quay on the harbour basin, a pier, two boats (one leaving under sail), a breakwater ending in a
    lighthouse, and the harbour master's house with its flag.

    Args:
        terrain: the displaced terrain object.
        spot: (x, y) heightmap fractions of the Harbor.
        size_km: (width, height) of the ground, km.
        sea_km: displaced height of sea level, km: the water plane (scene.py add_water) and the boats sit at it.
    """
    root = site_root("LM_harbor", terrain, *spot, size_km)  # on its pad (gen_island.PADS)
    root.rotation_euler.z = math.radians(sites.HARBOR_SEA_YAW_DEG)  # x out to sea (sites.py)
    sea = (sea_km - root.location.z) / sites.KM_PER_M  # sea level in the site's model metres
    # Footings go down to here: below the basin floor (up to ~24 model m down; tests/test_sites.py checks the margin).
    # The sea-level water plane (scene.py add_water) hides them and carries the boats.
    deep = sea - sites.HARBOR_FOOTING_M
    # The quay: a stone block from below the sea floor up to just above the ground.
    x0, y0, x1, y1 = sites.HARBOR_QUAY
    part(root, "box", ((x0 + x1) / 2, (y0 + y1) / 2, (0.3 + deep) / 2), (x1 - x0, y1 - y0, 0.3 - deep), "StoneDark")
    # Pier: a timber deck on posts, a little above the water.
    x0, y0, x1, y1 = sites.HARBOR_PIER
    part(root, "box", ((x0 + x1) / 2, (y0 + y1) / 2, sea + 1.2), (x1 - x0, y1 - y0, 0.4), "Env_Boards")
    for px in range(int(x0) + 2, int(x1), 5):
        for py in (y0 + 0.4, y1 - 0.4):
            part(root, "cyl", (px, py, (sea + 1.0 + deep) / 2), (0.4, 0.4, sea + 1.0 - deep), "Env_Timber", verts=6)
    # Breakwater: rubble blocks along its line; the lighthouse at the end.
    for (ax, ay), (bx, by) in pairwise(sites.HARBOR_BREAKWATER):
        length = math.hypot(bx - ax, by - ay)
        yaw = math.degrees(math.atan2(by - ay, bx - ax))
        mid = ((ax + bx) / 2, (ay + by) / 2, (sea + 1.5 + deep) / 2)
        part(root, "box", mid, (length + 4.0, 5.0, sea + 1.5 - deep), "StoneDark", yaw_deg=yaw)
    lx, ly = sites.HARBOR_LIGHTHOUSE_M
    part(root, "cyl", (lx, ly, (sea + 2.0 + deep) / 2), (8.0, 8.0, sea + 2.0 - deep), "StoneDark", verts=12)
    base, tower_h = sea + 2.0, 20.0
    part(root, "cyl", (lx, ly, base + tower_h / 2), (4.4, 4.4, tower_h), "LighthouseWhite", verts=16)
    for k in range(3):  # red bands
        part(root, "cyl", (lx, ly, base + 3.0 + k * 6.0), (4.6, 4.6, 2.4), "RedPaint", verts=16)
    part(root, "cyl", (lx, ly, base + tower_h + 1.4), (3.2, 3.2, 2.8), "Lit_Lighthouse", verts=12)
    part(root, "cone", (lx, ly, base + tower_h + 3.6), (4.0, 4.0, 1.6), "RedPaint", verts=12)
    # Harbour master's house, its flag, and the warehouses on the quay.
    x0, y0, x1, y1 = sites.HARBOR_HOUSE
    part(root, "box", ((x0 + x1) / 2, (y0 + y1) / 2, 2.5), (x1 - x0, y1 - y0, 5.0), "Env_Plaster")
    gable(root, ((x0 + x1) / 2, (y0 + y1) / 2, 5.0), x1 - x0 + 0.8, y1 - y0 + 0.8, 3.5, "Env_RoofTiles")
    for wx in (x0 + 2.0, (x0 + x1) / 2, x1 - 2.0):  # the master's windows: on the frame's -y side, toward the pier
        part(root, "box", (wx, y0 - 0.05, 2.8), (1.1, 0.2, 1.4), "Lit_Window")
    fx, fy = sites.HARBOR_FLAG_M
    part(root, "cyl", (fx, fy, 6.0), (0.3, 0.3, 12.0), "Env_Timber", verts=6)
    part(root, "box", (fx + 1.8, fy, 10.6), (3.4, 0.12, 2.0), "Flag")
    for x0, y0, x1, y1 in sites.HARBOR_WAREHOUSES:
        part(root, "box", ((x0 + x1) / 2, (y0 + y1) / 2, 2.8), (x1 - x0, y1 - y0, 5.6), "Env_Boards")
        gable(root, ((x0 + x1) / 2, (y0 + y1) / 2, 5.6), x1 - x0 + 0.6, y1 - y0 + 0.6, 2.6, "Env_RoofTiles")
    # Boats, floating at sea level: a hull and a mast; the one leaving has its sail set.
    for bx, by, heading, sailing in sites.HARBOR_BOATS:
        part(root, "box", (bx, by, sea + 0.5), (9.0, 3.0, 1.6), "Hull", yaw_deg=heading)
        part(root, "box", (bx - 1.5 * math.cos(math.radians(heading)), by - 1.5 * math.sin(math.radians(heading)),
                           sea + 1.8), (2.6, 2.0, 1.2), "Env_Boards", yaw_deg=heading)  # fmt: skip
        part(root, "cyl", (bx, by, sea + 5.5), (0.25, 0.25, 9.0), "Env_Timber", verts=6)
        if sailing:
            part(root, "box", (bx, by, sea + 5.8), (5.0, 0.15, 7.0), "Sail", yaw_deg=heading)


def build_village(
    terrain: bpy.types.Object, spot: tuple[float, float], road: list, size_km: tuple[float, float]
) -> None:
    """Sapi-Foglalo: a street village with a four-storey hall whose windows are booked (lit) or free.

    Args:
        terrain: the displaced terrain object.
        spot: (x, y) heightmap fractions of the Village.
        road: the Village road's waypoints (heightmap.json "roads"); its last leg sets the street's direction.
        size_km: (width, height) of the ground, km.
    """
    root = site_root("LM_village", terrain, *spot, size_km)  # on its pad (gen_island.PADS)
    root.rotation_euler.z = math.radians(sites.leg_yaw(road[-2], road[-1], *size_km))  # x along the street
    # The street: packed earth along the S-bend, in short straight pieces.
    step = 4.0
    x = -sites.STREET_HALF_M - 6.0
    while x < sites.STREET_HALF_M + 6.0:
        y0, y1 = sites.street_y(x), sites.street_y(x + step)
        yaw = math.degrees(math.atan2(y1 - y0, step))
        part(root, "box", (x + step / 2, (y0 + y1) / 2, -0.1), (step + 0.6, 6.0, 0.5), "Street", yaw_deg=yaw)
        x += step
    # Houses, gable ends to the street: white walls, red roofs (the Mezőség village of TractorVR's village.py).
    w, d = sites.VILLAGE_HOUSE_M
    for i, (hx, hy, yaw) in enumerate(sites.village_houses()):
        part(root, "box", (hx, hy, 1.8), (d, w, 3.6), ("Env_PlasterVillage", "Env_Plaster")[i % 2], yaw_deg=yaw)
        gable(root, (hx, hy, 3.6), d + 0.6, w + 0.8, 3.4, "Env_RoofTiles", yaw_deg=yaw)
    # The hall's yard and the team's three houses round it.
    x0, y0, x1, y1 = sites.HALL_YARD
    part(root, "box", ((x0 + x1) / 2, (y0 + y1) / 2, 0.0), (x1 - x0, y1 - y0, 0.4), "Paving")
    for hx, hy, yaw in sites.YARD_HOUSES:
        part(root, "box", (hx, hy, 1.8), (d, w, 3.6), "Env_PlasterHouse", yaw_deg=yaw)
        gable(root, (hx, hy, 3.6), d + 0.6, w + 0.8, 3.4, "Env_RoofTiles", yaw_deg=yaw)
    # The hall: four storeys, a steep dark roof, and a grid of windows on both long sides, booked or free.
    x0, y0, x1, y1 = sites.HALL_RECT
    hx, hy, hl, hw = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    height = sites.HALL_FLOORS * sites.HALL_FLOOR_M
    part(root, "box", (hx, hy, height / 2), (hl, hw, height), "Env_PlasterHouse")
    gable(root, (hx, hy, height), hl + 1.0, hw + 1.0, 6.0, "Slate")
    booked = iter(sites.bookings())
    n = sites.HALL_WINDOWS_PER_FLOOR
    for side_y in (y1 + 0.05, y0 - 0.05):  # street side first
        for floor in range(sites.HALL_FLOORS):
            z = (floor + 0.55) * sites.HALL_FLOOR_M
            for k in range(n):
                wx = x0 + hl * (k + 0.5) / n
                part(root, "box", (wx, side_y, z), (1.3, 0.2, 1.7), "Lit_Window" if next(booked) else "Glass")


def build_harvest(
    terrain: bpy.types.Object, spot: tuple[float, float], size_km: tuple[float, float], cache: Path
) -> None:
    """AgriCulture CNN: the sim's haystacks and a bale stack at the landmark; the fields are in the terrain.

    Args:
        terrain: the displaced terrain object.
        spot: (x, y) heightmap fractions of the Harvest Fields.
        size_km: (width, height) of the ground, km.
        cache: folder for the downloaded FBXs.
    """
    root = site_root("LM_harvest", terrain, *spot, size_km, half_m=10.0)  # the plain is flat; settle anyway
    for asset, x, y, yaw in sites.HAY:
        import_asset(asset, root, (x, y), cache, yaw_deg=yaw)


def build_all(terrain: bpy.types.Object, meta: dict, cache: Path, sea_km: float) -> None:
    """Build every modelled landmark at its spot in heightmap.json.

    Args:
        terrain: the displaced terrain object.
        meta: contents of heightmap.json (ground size, landmark spots, roads, bridges).
        cache: folder for downloaded assets (git-ignored tiles-src/).
        sea_km: displaced height of sea level, km (the boats float at it).
    """
    size_km = (meta["size_m"]["width"] / 1000, meta["size_m"]["height"] / 1000)
    spot = {name: (lm["x"], lm["y"]) for name, lm in meta["landmarks"].items()}
    build_homestead(terrain, spot["homestead"], size_km, cache)
    build_watchtower(terrain, spot["watchtower"], meta["roads"]["watchtower"], size_km)
    build_observatory(terrain, spot["observatory"], size_km)
    build_capital(terrain, spot["capital"], meta["roads"], size_km)
    build_bridges(terrain, meta["bridges"], size_km)
    build_harbor(terrain, spot["harbor"], size_km, sea_km)
    build_village(terrain, spot["village"], meta["roads"]["village"], size_km)
    build_harvest(terrain, spot["harvest-fields"], size_km, cache)
