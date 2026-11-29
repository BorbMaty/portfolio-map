"""Build the terrain scene from tiles-src/heightmap.png (gen_island.py) and render it.

Run inside Blender (needs bpy, so not part of the uv project):
  blender -b -P terrain/scene.py -- [--exaggeration 2.5] [--size 1024] [--tilt 25] [--out draft.png] [--save]
                                     [--only <landmark id>] [--span 3] [--no-landmarks] [--grid 1024] [--night]

Scale: 1 Blender unit = 1 km, so the camera and light numbers read as real distances.
Landmarks (landmarks.py) are built on the terrain; --only renders a close-up of one of them to
tiles-src/lm_<id>.png instead, for quick drafts.
Output: tiles-src/draft.png or --out name, tiles-src/landmarks.json (landmark positions on the render, the
format of src/map/regions.ts), and tiles-src/terrain.blend with --save.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

# Blender's Python does not see the uv project; framing.py is plain Python next to this file.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmarks
from framing import frame_size, project
from sites import FIELD_CODE_STEP

SRC = Path(__file__).resolve().parents[1] / "tiles-src"

# Poly Haven (CC0) aerial textures, photographed straight down: the right view for a map. 2k files, pinned by sha256
# (their URLs carry no version); their real size is 15-90 m, so they are stretched to TEXTURE_TILE_KM here, where they
# read as natural mottling at map scale.
_PH = "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k"
POLYHAVEN = {  # name: (url, sha256)
    "grass": (
        f"{_PH}/aerial_grass_rock/aerial_grass_rock_diff_2k.jpg",
        "1a2ddfa4652adbe00447b940c40019d46f4b88245bc1b341cdf622c2110b7bc5",
    ),
    "rock": (
        f"{_PH}/rocky_terrain_02/rocky_terrain_02_diff_2k.jpg",
        "9b042fe0618ffbc3650592456d7d8d265ba9a1cb5ce802f5f1d86b7ee79508a1",
    ),
    "snow": (
        f"{_PH}/snow_field_aerial/snow_field_aerial_col_2k.jpg",
        "aa52efea36819ea5bdbefad370cbcd587952f622eb526218bcfa0c72c3fd047a",
    ),
}
TEXTURE_TILE_KM = {"grass": 1.3, "rock": 0.9, "snow": 1.6}

# Night render (--night, the site's night theme): a dim cool moon from the sun's direction, and the landmarks' lights
# on. Emission strength is per surface, so the small lamps need a strong value to read at map scale.
NIGHT_MOON_ENERGY = 0.5
NIGHT_MOON_COLOUR = (0.65, 0.75, 1.0)
NIGHT_LIGHT_STRENGTH = 25.0
# A warm pool of light over each lit landmark, so it stands out on the dark map (its lamps alone are 1-2 px).
# Watts in a 1 unit = 1 km scene: Blender reads distances as metres, so a lamp 0.15 units up needs only a fraction
# of a watt; tuned by eye.
NIGHT_POOL_W = 0.6
NIGHT_POOL_HEIGHT_KM = 0.15


def parse_args() -> argparse.Namespace:
    """Read the options after Blender's `--` separator.

    Returns:
        Namespace with exaggeration (factor), size (px), tilt (degrees), out (file name), save (bool),
        only (landmark id or None), span (km), no_landmarks (bool), grid (cells) and night (bool).
    """
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="scene.py")
    p.add_argument("--exaggeration", type=float, default=2.5, help="vertical scale factor")
    p.add_argument("--size", type=int, default=1024, help="longer side of the render in px")
    p.add_argument("--tilt", type=float, default=25.0, help="camera angle from straight down, degrees")
    p.add_argument("--out", default="draft.png", help="output file name inside tiles-src/")
    p.add_argument("--save", action="store_true", help="also save terrain.blend for manual tweaking")
    p.add_argument("--only", help="render a close-up of this landmark id to lm_<id>.png")
    p.add_argument("--span", type=float, default=3.0, help="width of the --only close-up, km")
    p.add_argument("--no-landmarks", action="store_true", help="terrain only")
    p.add_argument("--night", action="store_true", help="moonlight, and the landmarks' lights on (night theme)")
    p.add_argument(
        "--grid", type=int, default=1024, help="terrain mesh cells along the longer side (1600 = every heightmap px)"
    )
    args = p.parse_args(argv)
    if args.grid < 1:
        p.error("--grid must be at least 1")
    return args


def build_terrain(meta: dict, exaggeration: float, grid_cells: int) -> tuple[bpy.types.Object, float]:
    """Make a displaced grid matching the heightmap's ground size.

    Args:
        meta: contents of heightmap.json (from gen_island.py).
        exaggeration: vertical scale factor (1 = true relief).
        grid_cells: mesh cells along the longer side (at most one per heightmap pixel).

    Returns:
        (terrain object, displaced relief height in km).
    """
    width_km = meta["size_m"]["width"] / 1000
    height_km = meta["size_m"]["height"] / 1000
    relief_km = (meta["elevation_m"]["max"] - meta["elevation_m"]["min"]) / 1000 * exaggeration

    # Half the heightmap resolution (the default 1024 cells) is plenty for a draft; the final 8192 px render uses every
    # pixel (--grid 1600: ~1.9M vertices), or the 40 m heightmap steps show as facets on the slopes.
    step = max(1, math.ceil(max(meta["pixels"]["width"], meta["pixels"]["height"]) / grid_cells))
    cols, rows = meta["pixels"]["width"] // step, meta["pixels"]["height"] // step
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=cols, y_subdivisions=rows, size=1, calc_uvs=True)
    terrain = bpy.context.active_object
    terrain.name = "Terrain"
    terrain.scale = (width_km, height_km, 1)

    # Non-Color: the PNG stores heights, so no sRGB curve may bend them.
    image = bpy.data.images.load(str(SRC / "heightmap.png"))
    image.colorspace_settings.name = "Non-Color"
    tex = bpy.data.textures.new("Heightmap", type="IMAGE")
    tex.image = image
    tex.extension = "EXTEND"  # no wrap-around spikes at the edges

    disp = terrain.modifiers.new("Displace", type="DISPLACE")
    disp.texture = tex
    disp.texture_coords = "UV"
    disp.mid_level = 0.0
    disp.strength = relief_km
    bpy.ops.object.shade_smooth()
    return terrain, relief_km


def terrain_material(relief_km: float, sea_km: float) -> bpy.types.Material:
    """Terrain material: sea coloured by depth, land by height, forest patches on the hills, rock on steep land,
    snow on the peaks, then the Harvest Fields and the roads.

    Land heights are normalised 0-1 from sea level to the top; slope comes from the surface normal's Z component
    (1 = flat, 0 = vertical). Grass, rock and snow carry Poly Haven aerial textures (POLYHAVEN); forests are
    procedural noise. The water surface itself is a separate plane (add_water); this colours the bed beneath it.

    Args:
        relief_km: displaced height range in km (top of the terrain).
        sea_km: displaced height of sea level in km.

    Returns:
        The material.
    """
    mat = bpy.data.materials.new("Terrain")
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]

    geo = nodes.new("ShaderNodeNewGeometry")
    pos = nodes.new("ShaderNodeSeparateXYZ")
    nrm = nodes.new("ShaderNodeSeparateXYZ")
    links.new(geo.outputs["Position"], pos.inputs[0])
    links.new(geo.outputs["Normal"], nrm.inputs[0])

    def aerial(name: str) -> bpy.types.ShaderNode:
        """Image texture node for a Poly Haven texture, tiled over the ground.

        Args:
            name: a POLYHAVEN key.

        Returns:
            The texture node, sampled at world position (km) scaled by 1 / TEXTURE_TILE_KM[name].
        """
        url, sha256 = POLYHAVEN[name]
        node = nodes.new("ShaderNodeTexImage")
        path = landmarks.fetch(url, SRC / "assets" / "polyhaven" / url.rsplit("/", 1)[1], sha256)
        node.image = bpy.data.images.load(str(path))
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        scale.inputs["Scale"].default_value = 1 / TEXTURE_TILE_KM[name]
        links.new(geo.outputs["Position"], scale.inputs[0])
        links.new(scale.outputs["Vector"], node.inputs["Vector"])
        return node

    def mix(a, b, factor, blend: str = "MIX") -> bpy.types.ShaderNode:
        """Colour mix node.

        Args:
            a, b: the colours: output sockets, or linear RGB tuples.
            factor: 0 = a, 1 = b; a socket, or a float.
            blend: Blender's mix blend type (MIX, OVERLAY, ...).

        Returns:
            The node; its colour is outputs["Result"].
        """
        node = nodes.new("ShaderNodeMix")
        node.data_type, node.blend_type = "RGBA", blend
        for slot, value in (("A", a), ("B", b)):
            if isinstance(value, tuple):
                node.inputs[slot].default_value = (*value, 1)
            else:
                links.new(value, node.inputs[slot])
        if isinstance(factor, float):
            node.inputs["Factor"].default_value = factor
        else:
            links.new(factor, node.inputs["Factor"])
        return node

    def band_of(socket, lo: float, hi: float) -> bpy.types.ShaderNode:
        """Smooth step of a value: 0 below lo, 1 above hi (lo > hi gives the reverse, 1 below hi).

        Args:
            socket: the value's output socket.
            lo, hi: the step's ends, in the value's units.

        Returns:
            The Map Range node; its value is outputs["Result"].
        """
        node = nodes.new("ShaderNodeMapRange")
        node.interpolation_type = "SMOOTHSTEP"
        node.inputs["From Min"].default_value, node.inputs["From Max"].default_value = lo, hi
        links.new(socket, node.inputs["Value"])
        return node

    def ramp(stops: list[tuple[float, tuple[float, float, float]]]) -> bpy.types.ShaderNode:
        """Colour ramp node with the given (position, RGB) stops."""
        node = nodes.new("ShaderNodeValToRGB")
        els = node.color_ramp.elements
        els[0].position, els[0].color = stops[0][0], (*stops[0][1], 1)
        els[1].position, els[1].color = stops[-1][0], (*stops[-1][1], 1)
        for p, c in stops[1:-1]:
            els.new(p).color = (*c, 1)
        return node

    # Land: beach sand at the waterline -> meadows -> forest -> bare tops -> pale peaks.
    height = nodes.new("ShaderNodeMapRange")
    height.inputs["From Min"].default_value = sea_km
    height.inputs["From Max"].default_value = relief_km
    links.new(pos.outputs["Z"], height.inputs["Value"])
    band = ramp(
        [
            (0.0, (0.76, 0.70, 0.50)),
            (0.012, (0.30, 0.42, 0.16)),
            (0.25, (0.12, 0.25, 0.08)),
            (0.65, (0.30, 0.30, 0.20)),
            (0.88, (0.80, 0.80, 0.78)),
        ]
    )
    links.new(height.outputs["Result"], band.inputs["Fac"])
    # Mottling from the grass-and-rock aerial over the whole land palette (overlay keeps the band's colour).
    land = mix(band.outputs["Color"], aerial("grass").outputs["Color"], 0.45, "OVERLAY")
    # Forest: noise patches on the hills (above the meadows, below the bare tops), dark canopy with its own fine grain.
    patches = nodes.new("ShaderNodeTexNoise")
    patches.inputs["Scale"].default_value = 0.35  # per km: patches a few km across
    patches.inputs["Detail"].default_value = 4.0
    links.new(geo.outputs["Position"], patches.inputs["Vector"])
    woods = band_of(patches.outputs["Fac"], 0.48, 0.56)
    in_hills = nodes.new("ShaderNodeMath")
    in_hills.operation = "MULTIPLY"
    links.new(band_of(height.outputs["Result"], 0.02, 0.05).outputs["Result"], in_hills.inputs[0])
    links.new(band_of(height.outputs["Result"], 0.62, 0.52).outputs["Result"], in_hills.inputs[1])  # fades out above
    forest_here = nodes.new("ShaderNodeMath")
    forest_here.operation = "MULTIPLY"
    links.new(woods.outputs["Result"], forest_here.inputs[0])
    links.new(in_hills.outputs[0], forest_here.inputs[1])
    canopy = nodes.new("ShaderNodeTexNoise")
    canopy.inputs["Scale"].default_value = 40.0  # per km: crowns of tree groups, ~25 m
    links.new(geo.outputs["Position"], canopy.inputs["Vector"])
    trees = mix((0.025, 0.06, 0.02), (0.06, 0.13, 0.04), canopy.outputs["Fac"])
    land = mix(land.outputs["Result"], trees.outputs["Result"], forest_here.outputs[0])
    # Snow on the peaks: the snowfield aerial as texture over a white base (on its own it is too dark and blue, and the
    # summit read as a grey blot).
    snow = mix((0.80, 0.82, 0.86), aerial("snow").outputs["Color"], 0.5, "OVERLAY")
    peaks = band_of(height.outputs["Result"], 0.82, 0.9)
    land = mix(land.outputs["Result"], snow.outputs["Result"], peaks.outputs["Result"])

    # Sea: turquoise shallows -> deep blue, by depth below sea level.
    depth = nodes.new("ShaderNodeMapRange")
    depth.inputs["From Min"].default_value = sea_km
    depth.inputs["From Max"].default_value = sea_km * 0.4  # 60 % of the way down to the deepest point
    links.new(pos.outputs["Z"], depth.inputs["Value"])
    water = ramp([(0.0, (0.22, 0.55, 0.58)), (0.35, (0.07, 0.25, 0.42)), (1.0, (0.03, 0.10, 0.26))])
    links.new(depth.outputs["Result"], water.inputs["Fac"])

    is_land = nodes.new("ShaderNodeMath")
    is_land.operation = "GREATER_THAN"
    is_land.inputs[1].default_value = sea_km
    links.new(pos.outputs["Z"], is_land.inputs[0])

    # Steep where normal Z drops below ~0.8 (about 37 degrees), fully rock below 0.6.
    slope = nodes.new("ShaderNodeMapRange")
    slope.inputs["From Min"].default_value = 0.8
    slope.inputs["From Max"].default_value = 0.6
    links.new(nrm.outputs["Z"], slope.inputs["Value"])
    rock_on_land = nodes.new("ShaderNodeMath")
    rock_on_land.operation = "MULTIPLY"
    links.new(slope.outputs["Result"], rock_on_land.inputs[0])
    links.new(is_land.outputs[0], rock_on_land.inputs[1])

    rocky = mix(land.outputs["Result"], aerial("rock").outputs["Color"], rock_on_land.outputs[0])

    # Harvest Fields (gen_island.py fields.png): each code band is one crop's colour. Closest interpolation, so
    # neighbouring codes never blend into a crop that is not there; a constant ramp maps each band to its colour.
    field_tex = nodes.new("ShaderNodeTexImage")
    field_tex.image = bpy.data.images.load(str(SRC / "fields.png"))
    field_tex.image.colorspace_settings.name = "Non-Color"
    field_tex.interpolation = "Closest"
    crops = nodes.new("ShaderNodeValToRGB")
    crops.color_ramp.interpolation = "CONSTANT"
    # Linear RGB, so about half the sRGB value they look like: brighter values read as a pastel quilt.
    crop_colours = [  # ripe wheat, barley, maize, sunflower, rapeseed, potato, fresh ploughing, clover
        (0.30, 0.22, 0.07), (0.33, 0.28, 0.15), (0.13, 0.18, 0.04), (0.30, 0.22, 0.02),
        (0.36, 0.32, 0.03), (0.06, 0.12, 0.03), (0.12, 0.07, 0.04), (0.08, 0.17, 0.05),
    ]  # fmt: skip
    els = crops.color_ramp.elements
    els[0].position, els[0].color = 0.0, (0, 0, 0, 1)
    els[1].position, els[1].color = (FIELD_CODE_STEP * 1 - FIELD_CODE_STEP / 2) / 255, (*crop_colours[0], 1)
    for k, c in enumerate(crop_colours[1:], start=2):
        els.new((FIELD_CODE_STEP * k - FIELD_CODE_STEP / 2) / 255).color = (*c, 1)
    links.new(field_tex.outputs["Color"], crops.inputs["Fac"])
    in_field = nodes.new("ShaderNodeMath")  # 1 where a crop code is set and on land
    in_field.operation = "GREATER_THAN"
    in_field.inputs[1].default_value = 0.5 * FIELD_CODE_STEP / 255
    links.new(field_tex.outputs["Color"], in_field.inputs[0])
    field_on_land = nodes.new("ShaderNodeMath")
    field_on_land.operation = "MULTIPLY"
    links.new(in_field.outputs[0], field_on_land.inputs[0])
    links.new(is_land.outputs[0], field_on_land.inputs[1])
    fields = nodes.new("ShaderNodeMix")
    fields.data_type = "RGBA"
    links.new(field_on_land.outputs[0], fields.inputs["Factor"])
    links.new(rocky.outputs["Result"], fields.inputs["A"])
    links.new(crops.outputs["Color"], fields.inputs["B"])

    # Roads (gen_island.py roads.png, same UV layout as the heightmap): packed earth, on land only (the bridge models
    # carry them over the river).
    road_tex = nodes.new("ShaderNodeTexImage")
    road_tex.image = bpy.data.images.load(str(SRC / "roads.png"))
    road_tex.image.colorspace_settings.name = "Non-Color"  # a mask, not a colour
    road_on_land = nodes.new("ShaderNodeMath")
    road_on_land.operation = "MULTIPLY"
    links.new(road_tex.outputs["Color"], road_on_land.inputs[0])
    links.new(is_land.outputs[0], road_on_land.inputs[1])
    road = nodes.new("ShaderNodeMix")
    road.data_type = "RGBA"
    road.inputs["B"].default_value = (0.36, 0.28, 0.18, 1)
    links.new(road_on_land.outputs[0], road.inputs["Factor"])
    links.new(fields.outputs["Result"], road.inputs["A"])

    land_or_sea = nodes.new("ShaderNodeMix")
    land_or_sea.data_type = "RGBA"
    links.new(is_land.outputs[0], land_or_sea.inputs["Factor"])
    links.new(water.outputs["Color"], land_or_sea.inputs["A"])
    links.new(road.outputs["Result"], land_or_sea.inputs["B"])
    links.new(land_or_sea.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.9  # matte ground; the water plane carries the sheen
    return mat


def add_water(meta: dict, sea_km: float) -> None:
    """A sea-level water surface over the whole map: sea, harbour basin and river channels (all cut below sea level).

    Semi-transparent, so the depth colours of the bed beneath (terrain_material) still read as shallows and deeps,
    and glossy, so the sea catches the sun. The harbour's footings stand in it and its boats float on it.

    Args:
        meta: contents of heightmap.json (ground size).
        sea_km: displaced height of sea level, km.
    """
    w_km, h_km = meta["size_m"]["width"] / 1000, meta["size_m"]["height"] / 1000
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, sea_km))
    water = bpy.context.active_object
    water.name = "Water"
    water.scale = (w_km, h_km, 1)
    mat = bpy.data.materials.new("Water")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.02, 0.09, 0.15, 1)
    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["Alpha"].default_value = 0.55
    # Blended, not dithered: dithered alpha leaves a fine grain on the water at any sample count.
    mat.surface_render_method = "BLENDED"
    water.data.materials.append(mat)


def add_camera(meta: dict, relief_km: float, tilt_deg: float) -> tuple[float, float]:
    """Orthographic camera south of centre, tilted north, framing the terrain edge to edge.

    The frame sits just inside the terrain, so no sky shows at any edge. Landmark positions are
    stored as fractions of this frame (src/map/regions.ts), so changing tilt or exaggeration
    moves every landmark: only the render size may change after they are placed.

    Args:
        meta: contents of heightmap.json (ground size in metres).
        relief_km: displaced relief height in km (Blender units).
        tilt_deg: camera angle from straight down, degrees.

    Returns:
        (width_km, height_km) of the framed area, for the render aspect ratio.
    """
    width_km = meta["size_m"]["width"] / 1000
    height_km = meta["size_m"]["height"] / 1000
    # Ortho, so distance does not change scale; it only has to keep the whole tilted map in front of the camera.
    dist_km = 2 * max(width_km, height_km) + relief_km
    t = math.radians(tilt_deg)
    target = Vector((0, 0, relief_km / 2))

    cam_data = bpy.data.cameras.new("Camera")
    cam_data.type = "ORTHO"
    # The frame that shows terrain at every edge (derivation in framing.py).
    try:
        frame_w, frame_h = frame_size(width_km, height_km, relief_km, tilt_deg)
    except ValueError as e:
        sys.exit(str(e))
    cam_data.ortho_scale = max(frame_w, frame_h)  # Blender fits ortho_scale to the longer render side
    cam_data.clip_end = 2 * dist_km
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.collection.objects.link(cam)
    cam.location = target + Vector((0, -math.sin(t), math.cos(t))) * dist_km
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    return frame_w, frame_h


def add_light(night: bool = False) -> None:
    """Add the sun (or the moon) and a flat sky colour.

    The light comes from the north-west (azimuth 315 degrees) at 35 degrees elevation, the
    cartographic hillshade convention, so valleys read as valleys and not as ridges. At night
    the same direction is kept, so the relief reads the same in both themes; only the light is
    a dim, cool moon and the sky a deep blue.

    Args:
        night: moonlight instead of sunlight.
    """
    sun_data = bpy.data.lights.new("Sun", type="SUN")
    sun_data.energy = NIGHT_MOON_ENERGY if night else 4.0
    sun_data.color = NIGHT_MOON_COLOUR if night else (1.0, 1.0, 1.0)
    sun_data.angle = math.radians(2)  # slightly soft shadows
    sun = bpy.data.objects.new("Sun", sun_data)
    bpy.context.collection.objects.link(sun)
    # Light travels along the sun's -Z; aim it from NW (azimuth 315) down at 35 degrees.
    az, el = math.radians(315), math.radians(35)
    to_sun = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    sun.rotation_euler = to_sun.to_track_quat("Z", "Y").to_euler()

    sky = (0.02, 0.03, 0.06) if night else (0.55, 0.62, 0.70)
    world = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    world.color = sky
    if world.node_tree:
        world.node_tree.nodes["Background"].inputs["Color"].default_value = (*sky, 1)
        world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6


def light_up() -> None:
    """Night: switch on every landmark light (the Lit_* materials, landmarks.py) and hang a warm light over each lit
    site (the LM_* site roots, except bridges and the Harvest Fields, which have no lamps)."""
    for mat in bpy.data.materials:
        if mat.name.startswith("LM_Lit_"):
            mat.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = NIGHT_LIGHT_STRENGTH
    roots = [o for o in bpy.data.objects if o.name.startswith("LM_") and o.parent is None and o.type == "EMPTY"]
    for root in roots:
        if root.name.startswith(("LM_bridge", "LM_harvest")):
            continue
        data = bpy.data.lights.new(f"Pool_{root.name}", type="POINT")
        data.energy, data.color = NIGHT_POOL_W, (1.0, 0.75, 0.45)
        data.shadow_soft_size = 0.05
        lamp = bpy.data.objects.new(f"Pool_{root.name}", data)
        bpy.context.collection.objects.link(lamp)
        lamp.location = root.location + Vector((0, 0, NIGHT_POOL_HEIGHT_KM))


def add_close_camera(spot_km: Vector, tilt_deg: float, span_km: float) -> None:
    """Replace the map camera with a close-up of one spot, seen from the same direction and tilt.

    Args:
        spot_km: the point to centre, scene km.
        tilt_deg: camera angle from straight down, degrees (as the map camera, so the draft shows the map's view).
        span_km: width of the view, km.
    """
    cam = bpy.context.scene.camera
    t = math.radians(tilt_deg)
    cam.data.ortho_scale = span_km
    cam.location = spot_km + Vector((0, -math.sin(t), math.cos(t))) * 20.0
    cam.rotation_euler = (spot_km - cam.location).to_track_quat("-Z", "Y").to_euler()


def main() -> None:
    """Reset the scene, build terrain, camera and light, render to tiles-src/<out>.

    Raises:
        SystemExit: if heightmap.json is missing (gen_island.py has not been run) or --only names no landmark.
    """
    args = parse_args()
    meta_path = SRC / "heightmap.json"
    if not meta_path.exists():
        sys.exit(f"{meta_path} not found: run `uv run --project terrain terrain/gen_island.py` first")
    meta = json.loads(meta_path.read_text())
    # Check --only before the slow part (terrain, landmarks, downloads), not after it.
    if args.only and args.only not in meta["landmarks"]:
        sys.exit(f"unknown landmark {args.only}: one of {', '.join(meta['landmarks'])}")
    lo_m = meta["elevation_m"]["min"]

    def displaced_km(elevation_m: float) -> float:
        """Height of an elevation in the scene: the lowest point sits at z = 0."""
        return (elevation_m - lo_m) / 1000 * args.exaggeration

    bpy.ops.wm.read_factory_settings(use_empty=True)
    terrain, relief_km = build_terrain(meta, args.exaggeration, args.grid)
    terrain.data.materials.append(terrain_material(relief_km, displaced_km(meta["sea_level_m"])))
    add_water(meta, displaced_km(meta["sea_level_m"]))
    frame_w, frame_h = add_camera(meta, relief_km, args.tilt)
    add_light(args.night)
    if not args.no_landmarks:
        landmarks.build_all(terrain, meta, SRC / "assets", displaced_km(meta["sea_level_m"]))
        if args.night:
            light_up()

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    # --size is the longer side; the other follows the framed area so the image has no empty bands.
    scale = args.size / max(frame_w, frame_h)
    scene.render.resolution_x, scene.render.resolution_y = round(frame_w * scale), round(frame_h * scale)
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(SRC / args.out)
    if args.only:
        lm = meta["landmarks"][args.only]
        w_km, h_km = meta["size_m"]["width"] / 1000, meta["size_m"]["height"] / 1000
        spot = Vector(((lm["x"] - 0.5) * w_km, (0.5 - lm["y"]) * h_km, displaced_km(lm["elevation_m"])))
        add_close_camera(spot, args.tilt, args.span)
        scene.render.resolution_x = scene.render.resolution_y = args.size
        scene.render.filepath = str(SRC / f"lm_{args.only}.png")
    bpy.ops.render.render(write_still=True)

    # Where each landmark lands on this render (tilt shifts high ground up the image), rounded to 0.1 % of the
    # image: copy these into src/map/regions.ts. Not for a close-up: the positions belong to the full render.
    if not args.only:
        width_km, height_km = meta["size_m"]["width"] / 1000, meta["size_m"]["height"] / 1000
        spots = {}
        for name, lm in meta["landmarks"].items():
            z_km = displaced_km(lm["elevation_m"])
            u, v = project(lm["x"], lm["y"], z_km, width_km, height_km, relief_km, args.tilt)
            spots[name] = {"x": round(u, 3), "y": round(v, 3)}
        (SRC / "landmarks.json").write_text(json.dumps(spots, indent=2))

    if args.save:
        bpy.ops.wm.save_as_mainfile(filepath=str(SRC / "terrain.blend"))


if __name__ == "__main__":
    main()
