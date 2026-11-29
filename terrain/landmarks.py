"""Build the landmark models in Blender at their generated spots (phase 3.1). Called by scene.py.

Each landmark hangs under an empty ("root") at its spot on the terrain, scaled by sites.KM_PER_M, so the parts
below are placed in plain model metres (x east, y north, z up). Layouts and their reasons live in sites.py;
this file only turns them into geometry. Materials are flat colours for now (real textures in 3.1b); every
`Lit_*` material is a light that the night render (3.1c) switches on through its emission strength.
"""

from __future__ import annotations

import logging
import math
import urllib.request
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
        kind: "box", "cyl" or "cone" (cone: apex up, base `size` x/y).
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
    else:
        raise ValueError(f"unknown part kind {kind}")
    ob = bpy.context.active_object
    ob.parent = root  # identity parent inverse: location, rotation and scale are in the root's (metre) space
    ob.location, ob.scale = centre, size
    ob.rotation_euler.z = math.radians(yaw_deg)
    ob.data.materials.append(material(mat))
    return ob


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
    path = cache / sites.TRACTORVR_COMMIT[:8] / f"{name}.fbx"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        url = sites.TRACTORVR_FBX_URL.format(commit=sites.TRACTORVR_COMMIT, name=name)
        # Download to .part and rename when complete: an interrupted run must not leave a truncated FBX in the cache.
        part_path = path.with_suffix(".part")
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                part_path.write_bytes(resp.read())
            part_path.replace(path)
        except OSError as e:
            part_path.unlink(missing_ok=True)
            raise RuntimeError(f"could not download {url}: {e}") from e
    return path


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
        holder = bpy.data.objects.new(f"Farm_{asset}", None)
        bpy.context.collection.objects.link(holder)
        holder.parent, holder.location = root, (x, y, 0)
        # TractorVR's FBX export maps Blender (x, y) to Unity (-x, -y): turn back 180 degrees (checked on the barn).
        holder.rotation_euler.z = math.pi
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
    # Roof: a four-sided cone is a pyramid; its corners sit on the radius, so the side is size / sqrt(2), and a
    # 45 degree turn squares it with the walls.
    r, rh = sites.ROOF_SIDE_M * math.sqrt(2), sites.ROOF_HEIGHT_M
    part(root, "cone", (0, 0, top + gh + rh / 2), (r, r, rh), "Env_RoofTiles", yaw_deg=45, verts=4)
    # Beacon basket on the apex.
    apex = top + gh + rh
    part(root, "cyl", (0, 0, apex + 0.5), (1.6, 1.6, 1.0), "Iron", verts=8)
    part(root, "cone", (0, 0, apex + 1.6), (1.4, 1.4, 1.6), "Lit_Beacon", verts=6)


def build_watchtower(
    terrain: bpy.types.Object, spot: tuple[float, float], capital: tuple[float, float], size_km: tuple[float, float]
) -> None:
    """PrinterMonitor: the tower on the ridge, and its signal beacons stepping down toward the Capital.

    Args:
        terrain: the displaced terrain object.
        spot, capital: (x, y) heightmap fractions of the Watchtower and the Capital.
        size_km: (width, height) of the ground, km.
    """
    tower(site_root("LM_watchtower", terrain, *spot, size_km))
    for i, (x, y) in enumerate(sites.beacon_spots(spot, capital, *size_km)):
        # Off the pad, on the slope: settle each cairn on the lowest ground under it.
        cairn = site_root(f"LM_watchtower_beacon{i}", terrain, x, y, size_km, half_m=2.0)
        part(cairn, "cyl", (0, 0, 1.0), (4.0, 4.0, 4.0), "StoneDark", verts=8)
        part(cairn, "cyl", (0, 0, 3.4), (2.0, 2.0, 0.8), "Iron", verts=8)
        part(cairn, "cone", (0, 0, 4.4), (1.6, 1.6, 1.6), "Lit_Beacon", verts=6)


def build_all(terrain: bpy.types.Object, meta: dict, cache: Path) -> None:
    """Build every modelled landmark at its spot in heightmap.json.

    Args:
        terrain: the displaced terrain object.
        meta: contents of heightmap.json (ground size, landmark spots).
        cache: folder for downloaded assets (git-ignored tiles-src/).
    """
    size_km = (meta["size_m"]["width"] / 1000, meta["size_m"]["height"] / 1000)
    spot = {name: (lm["x"], lm["y"]) for name, lm in meta["landmarks"].items()}
    build_homestead(terrain, spot["homestead"], size_km, cache)
    build_watchtower(terrain, spot["watchtower"], spot["capital"], size_km)
