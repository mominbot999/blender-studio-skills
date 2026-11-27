"""bstudio — a small, tested helper library for scripting Blender scenes (Blender 4.2+, tested on 5.3).

Import it from any skill script:

    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "blender-core" / "scripts"))
    import bstudio as bs

Everything is procedural and deterministic (seeded), so a scene script always rebuilds the same scene.
Works both inside Blender (`blender -b -P script.py -- args`) and with the `bpy` pip module (`python script.py args`).
"""
from __future__ import annotations

import argparse
import math
import os
import random
import shutil
import subprocess
import sys
import time
import warnings
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

warnings.filterwarnings("ignore", category=DeprecationWarning)

# --------------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------------

def parse_args(parser: argparse.ArgumentParser):
    """Parse arguments after `--` when run by Blender, or sys.argv when run with the bpy module."""
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else argv[1:]
    return parser.parse_args(argv)


def log(msg: str):
    print(f"[bstudio] {msg}", flush=True)

# --------------------------------------------------------------------------------------------
# Colour
# --------------------------------------------------------------------------------------------

def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_color(h: str, alpha: float = 1.0):
    """'#ff8800' → linear RGBA tuple for Blender colour inputs."""
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b), alpha)


def kelvin(temp: float):
    """Approximate colour of a black body at `temp` K (1000–12000) as linear RGB."""
    t = temp / 100
    r = 255 if t <= 66 else 329.698727446 * ((t - 60) ** -0.1332047592)
    g = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * ((t - 60) ** -0.0755148492)
    b = 255 if t >= 66 else (0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    return tuple(srgb_to_linear(max(0, min(255, v)) / 255) for v in (r, g, b))

# --------------------------------------------------------------------------------------------
# Scene setup
# --------------------------------------------------------------------------------------------

ASPECTS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:5": (4, 5), "21:9": (21, 9), "4:3": (4, 3)}


def reset(fps: int = 30, frames: int = 1, aspect: str = "16:9", long_side: int = 1920):
    """Empty the scene completely and set sane defaults (AgX colour, metric units, resolution)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.fps = fps
    s.frame_start, s.frame_end = 1, max(1, frames)
    s.unit_settings.system = "METRIC"
    set_resolution(aspect, long_side)
    try:
        s.view_settings.view_transform = "AgX"
    except TypeError:
        pass
    set_look("punchy")
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGBA" if s.render.film_transparent else "RGB"
    world = bpy.data.worlds.new("World")
    s.world = world
    world_color("#202024", 0.6)
    return s


LOOKS = {"punchy": "AgX - Punchy", "contrast": "AgX - Medium High Contrast", "base": "AgX - Base Contrast",
         "soft": "AgX - Medium Low Contrast", "none": "None"}


def set_look(look: str = "punchy"):
    """Colour 'look' on top of AgX. punchy = saturated marketing look; contrast; base; soft."""
    s = bpy.context.scene
    for name in (LOOKS.get(look, look), "AgX - Medium High Contrast", "None"):
        try:
            s.view_settings.look = name
            return name
        except TypeError:
            continue


def set_resolution(aspect: str = "16:9", long_side: int = 1920):
    w, h = ASPECTS.get(aspect, (16, 9))
    s = bpy.context.scene
    if w >= h:
        s.render.resolution_x, s.render.resolution_y = long_side, round(long_side * h / w / 2) * 2
    else:
        s.render.resolution_y, s.render.resolution_x = long_side, round(long_side * w / h / 2) * 2
    s.render.resolution_percentage = 100


QUALITY = {
    # samples, adaptive threshold, resolution %, light bounces
    "draft":   dict(samples=24,  threshold=0.1,  percent=50,  bounces=4),
    "preview": dict(samples=64,  threshold=0.05, percent=100, bounces=6),
    "final":   dict(samples=256, threshold=0.01, percent=100, bounces=12),
}


def render_quality(level: str = "preview", engine: str = "CYCLES"):
    """Configure Cycles (default) with adaptive sampling + OpenImageDenoise, GPU if available."""
    s = bpy.context.scene
    q = QUALITY[level]
    s.render.resolution_percentage = q["percent"]
    if engine.upper().startswith("EEVEE"):
        s.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in _engines() else "BLENDER_EEVEE_NEXT"
        return s
    s.render.engine = "CYCLES"
    c = s.cycles
    c.samples = q["samples"]
    c.use_adaptive_sampling = True
    c.adaptive_threshold = q["threshold"]
    c.use_denoising = True
    try:
        c.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        pass
    c.max_bounces = q["bounces"]
    c.caustics_reflective = c.caustics_refractive = False
    c.device = "GPU" if enable_gpu() else "CPU"
    s.render.use_persistent_data = True
    return s


def _engines():
    return [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]


def enable_gpu() -> bool:
    """Turn on the best available GPU backend for Cycles. Returns False when only CPU is available."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return False
    for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type != "CPU"]
        if gpus:
            for d in prefs.devices:
                d.use = d.type != "CPU"
            log(f"GPU rendering with {backend}: {', '.join(d.name for d in gpus)}")
            return True
    prefs.compute_device_type = "NONE"
    return False

# --------------------------------------------------------------------------------------------
# World
# --------------------------------------------------------------------------------------------

def _world_tree():
    w = bpy.context.scene.world
    if hasattr(w, "use_nodes"):
        w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    return nt, bg


def world_color(color: str = "#202024", strength: float = 1.0):
    nt, bg = _world_tree()
    bg.inputs["Color"].default_value = hex_color(color)
    bg.inputs["Strength"].default_value = strength


def world_sky(sun_elevation: float = 25, sun_rotation: float = 0, strength: float = 1.0, air: float = 1.0, dust: float = 1.0):
    """Physical sky. Elevation/rotation in degrees. Uses the newest sky model this Blender has."""
    nt, bg = _world_tree()
    sky = nt.nodes.new("ShaderNodeTexSky")
    types = [e.identifier for e in sky.bl_rna.properties["sky_type"].enum_items]
    for t in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING", "HOSEK_WILKIE"):
        if t in types:
            sky.sky_type = t
            break
    for prop, val in (("sun_elevation", math.radians(sun_elevation)), ("sun_rotation", math.radians(sun_rotation)),
                      ("air_density", air), ("aerosol_density", dust), ("sun_disc", True)):
        if hasattr(sky, prop):
            setattr(sky, prop, val)
    nt.links.new(sky.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    return sky


def world_hdri(path: str, strength: float = 1.0, rotation: float = 0):
    nt, bg = _world_tree()
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(path)
    mapping = nt.nodes.new("ShaderNodeMapping")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping.inputs["Rotation"].default_value[2] = math.radians(rotation)
    nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs[0], env.inputs["Vector"])
    nt.links.new(env.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength


def world_fog(density: float = 0.01, color: str = "#c9d3dd", anisotropy: float = 0.3):
    """Add a volume to the world (Cycles). WARNING: a world volume is infinite, so it absorbs the sun and the sky —
    only use it for interiors/night scenes lit by local lights. For outdoor haze use fog_box()."""
    w = bpy.context.scene.world
    nt = w.node_tree
    out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputWorld")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = density
    vol.inputs["Color"].default_value = hex_color(color)
    vol.inputs["Anisotropy"].default_value = anisotropy
    nt.links.new(vol.outputs[0], out.inputs["Volume"])

def fog_box(size=(300, 300, 80), density: float = 0.003, color: str = "#d8dee6", anisotropy: float = 0.3, center=(0, 0, 0)):
    """Bounded volumetric haze (Cycles): a cube with a Principled Volume. Unlike world_fog it doesn't block the sun."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(center[0], center[1], center[2] + size[2] / 2 - 10))
    box = bpy.context.object
    box.name = "Haze"
    box.scale = size
    m = bpy.data.materials.new("Haze")
    if hasattr(m, "use_nodes"):
        m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = density
    vol.inputs["Color"].default_value = hex_color(color)
    vol.inputs["Anisotropy"].default_value = anisotropy
    out = nt.nodes["Material Output"]
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    box.data.materials.append(m)
    box.visible_shadow = False
    return box


# --------------------------------------------------------------------------------------------
# Materials
# --------------------------------------------------------------------------------------------

MATERIALS = {
    "matte_plastic":  dict(roughness=0.55),
    "glossy_plastic": dict(roughness=0.18, coat=0.4),
    "satin":          dict(roughness=0.35, sheen=0.3),
    "rubber":         dict(roughness=0.85),
    "ceramic":        dict(roughness=0.08, coat=1.0),
    "brushed_metal":  dict(metallic=1.0, roughness=0.32, anisotropic=0.6),
    "chrome":         dict(metallic=1.0, roughness=0.04, color="#e9edf2"),
    "gold":           dict(metallic=1.0, roughness=0.18, color="#f2c35c"),
    "copper":         dict(metallic=1.0, roughness=0.22, color="#e0805a"),
    "glass":          dict(transmission=1.0, roughness=0.0, ior=1.45, color="#ffffff"),
    "frosted_glass":  dict(transmission=1.0, roughness=0.35, ior=1.45, color="#ffffff"),
    "fabric":         dict(roughness=0.9, sheen=1.0),
    "emissive":       dict(emission=6.0),
}


def material(name: str, color: str | None = None, preset: str | None = None, **kw):
    """Principled BSDF material. Use a preset from MATERIALS and/or override any of:
    color, metallic, roughness, coat, transmission, ior, sheen, anisotropic, emission.
    An explicit `color` wins over the preset's colour (gold, copper…); otherwise the preset colour is used."""
    p = dict(MATERIALS.get(preset or "", {}))
    p.update({k: v for k, v in kw.items() if v is not None})
    preset_color = p.pop("color", None)
    color = color or preset_color or "#bfbfbf"
    m = bpy.data.materials.new(name)
    if hasattr(m, "use_nodes"):
        m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    inputs = b.inputs
    rgba = hex_color(color)
    inputs["Base Color"].default_value = rgba
    inputs["Metallic"].default_value = p.get("metallic", 0.0)
    inputs["Roughness"].default_value = p.get("roughness", 0.5)
    if "ior" in p:
        inputs["IOR"].default_value = p["ior"]
    for key, sock in (("coat", "Coat Weight"), ("transmission", "Transmission Weight"),
                      ("sheen", "Sheen Weight"), ("anisotropic", "Anisotropic")):
        if key in p and sock in inputs:
            inputs[sock].default_value = p[key]
    if "emission" in p:
        inputs["Emission Color"].default_value = rgba
        inputs["Emission Strength"].default_value = p["emission"]
    m.diffuse_color = rgba  # viewport colour
    return m


def assign(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return obj

# --------------------------------------------------------------------------------------------
# Objects
# --------------------------------------------------------------------------------------------

def link(obj, collection=None):
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def empty(name: str = "Target", location=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    e.location = location
    return link(e)


def look_at(obj, target):
    """Point a camera or light at a location or object with a Track To constraint."""
    if not hasattr(target, "location"):
        target = empty(f"{obj.name}_target", target)
    c = obj.constraints.new("TRACK_TO")
    c.target = target
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"
    return target


def camera(name: str = "Camera", location=(0, -6, 2), target=(0, 0, 0.5), lens: float = 50,
           dof_distance: float | None = None, fstop: float = 2.8, sensor: float = 36):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.sensor_width = sensor
    cam = link(bpy.data.objects.new(name, data))
    cam.location = location
    tgt = look_at(cam, target)
    if dof_distance is not None or fstop:
        data.dof.use_dof = dof_distance is not None or fstop < 8
        data.dof.focus_object = tgt
        data.dof.aperture_fstop = fstop
    bpy.context.scene.camera = cam
    return cam


def area_light(name: str, location, target=(0, 0, 0), power: float = 500, size: float = 2, temp: float = 5600,
               shape: str = "RECTANGLE", spread: float = 180):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.shape = shape
    data.size = size
    data.size_y = size * 0.6 if shape == "RECTANGLE" else size
    data.color = kelvin(temp)
    if hasattr(data, "spread"):
        data.spread = math.radians(spread)
    light = link(bpy.data.objects.new(name, data))
    light.location = location
    look_at(light, target)
    return light


def sun(name: str = "Sun", elevation: float = 35, rotation: float = 30, strength: float = 4, temp: float = 5500, angle: float = 1.5):
    data = bpy.data.lights.new(name, "SUN")
    data.energy = strength
    data.color = kelvin(temp)
    data.angle = math.radians(angle)
    obj = link(bpy.data.objects.new(name, data))
    obj.rotation_euler = (math.radians(90 - elevation), 0, math.radians(rotation))
    return obj


LIGHT_RIGS = ("softbox", "dramatic", "high_key", "rim", "sunset")


def light_rig(rig: str = "softbox", target=(0, 0, 0.5), scale: float = 1.0):
    """Classic studio lighting setups around `target`, sized for an object ~1 m tall (scale for others)."""
    t = Vector(target)
    k = scale
    def at(x, y, z):
        return tuple(t + Vector((x, y, z)) * k)
    if rig == "softbox":
        area_light("Key", at(-3, -3, 3), t, 450 * k * k, 3 * k, 5200)
        area_light("Fill", at(3.5, -2, 1.5), t, 125 * k * k, 4 * k, 6000)
        area_light("Rim", at(1.5, 3.5, 3), t, 350 * k * k, 2 * k, 6500)
    elif rig == "dramatic":
        area_light("Key", at(-3.5, -1, 2.5), t, 380 * k * k, 1.2 * k, 4800, spread=60)
        area_light("Rim", at(2.5, 3, 2), t, 450 * k * k, 0.6 * k, 7000, shape="DISK")
    elif rig == "high_key":
        area_light("Top", at(0, -1, 5), t, 800 * k * k, 6 * k, 6000)
        area_light("Front", at(0, -5, 1.5), t, 250 * k * k, 5 * k, 6000)
        area_light("Back", at(0, 4, 2), t, 200 * k * k, 5 * k, 6000)
    elif rig == "rim":
        area_light("RimL", at(-2.5, 2.5, 2), t, 650 * k * k, 0.8 * k, 7000)
        area_light("RimR", at(2.5, 2.5, 2), t, 650 * k * k, 0.8 * k, 7000)
        area_light("Fill", at(0, -5, 1), t, 40 * k * k, 3 * k, 5000)
    elif rig == "sunset":
        area_light("Key", at(-4, -1.5, 0.9), t, 750 * k * k, 2 * k, 2800)
        area_light("Fill", at(3, -3, 3), t, 150 * k * k, 5 * k, 9000)
    else:
        raise ValueError(f"Unknown rig {rig!r}; choose from {LIGHT_RIGS}")


def cyclorama(color: str = "#d9d6d0", width: float = 12, depth: float = 8, height: float = 5, radius: float = 2,
              roughness: float = 0.6, segments: int = 16):
    """Seamless studio backdrop: floor that curves up into a back wall (infinite-background look)."""
    # profile in (y, z): floor → quarter circle → back wall
    prof = [(-depth, 0.0)]
    for i in range(segments + 1):
        a = math.pi * 1.5 + (math.pi / 2) * i / segments  # 270° → 360°
        prof.append((radius * math.cos(a), radius + radius * math.sin(a)))
    prof.append((radius, height))
    mesh = bpy.data.meshes.new("Cyclorama")
    bm = bmesh.new()
    rows = []
    for x in (-width / 2, width / 2):
        rows.append([bm.verts.new((x, y, z)) for y, z in prof])
    for i in range(len(prof) - 1):
        bm.faces.new((rows[0][i], rows[1][i], rows[1][i + 1], rows[0][i + 1]))
    bm.to_mesh(mesh)
    bm.free()
    obj = link(bpy.data.objects.new("Cyclorama", mesh))
    for p in obj.data.polygons:
        p.use_smooth = True
    obj.location.y = depth / 2 - radius
    assign(obj, material("Backdrop", color, roughness=roughness))
    return obj

# --------------------------------------------------------------------------------------------
# Import & normalise
# --------------------------------------------------------------------------------------------

def import_model(path: str):
    """Import .glb/.gltf/.fbx/.obj/.stl/.ply/.usd* or append all objects from a .blend. Returns new objects."""
    path = str(Path(path).expanduser().resolve())
    before = set(bpy.data.objects)
    ext = Path(path).suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=path)
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=path)
    elif ext in (".usd", ".usda", ".usdc", ".usdz"):
        bpy.ops.wm.usd_import(filepath=path)
    elif ext == ".blend":
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = src.objects
        for o in dst.objects:
            if o is not None and o.type in {"MESH", "CURVE", "EMPTY", "FONT"}:
                link(o)
    else:
        raise ValueError(f"Unsupported model format: {ext}")
    return [o for o in bpy.data.objects if o not in before]


def world_bbox(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type in {"MESH", "CURVE", "FONT"} for c in o.bound_box]
    if not pts:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def normalize(objs, size: float = 1.0):
    """Group objects under one pivot, scale the largest dimension to `size` m and stand them on the floor at the origin."""
    bpy.context.view_layer.update()
    pivot = empty("Pivot")
    roots = [o for o in objs if o.parent is None or o.parent not in objs]
    for o in roots:
        o.parent = pivot
    bpy.context.view_layer.update()
    lo, hi = world_bbox(objs)
    dim = max(hi - lo) or 1
    f = size / dim
    pivot.scale = (f, f, f)
    bpy.context.view_layer.update()
    lo, hi = world_bbox(objs)
    pivot.location -= Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    bpy.context.view_layer.update()
    return pivot

# --------------------------------------------------------------------------------------------
# Procedural demo objects (so every skill works with zero assets)
# --------------------------------------------------------------------------------------------

def lathe(name: str, profile, steps: int = 64):
    """Spin a 2-D profile [(radius, z), ...] around Z into a smooth mesh."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rings = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        rings.append([bm.verts.new((r * math.cos(a), r * math.sin(a), z)) for r, z in profile])
    for i in range(steps):
        r0, r1 = rings[i], rings[(i + 1) % steps]
        for j in range(len(profile) - 1):
            bm.faces.new((r0[j], r1[j], r1[j + 1], r0[j + 1]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(mesh)
    bm.free()
    obj = link(bpy.data.objects.new(name, mesh))
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def demo_bottle(color: str = "#2f7f7a", preset: str = "glossy_plastic", cap_preset: str = "brushed_metal"):
    """A cosmetic bottle with a metal cap — the default product when no model is given (~1 m tall)."""
    body = lathe("Bottle", [(0.0, 0.0), (0.19, 0.0), (0.215, 0.025), (0.215, 0.64), (0.19, 0.71), (0.1, 0.77), (0.085, 0.8), (0.0, 0.8)])
    m = body.modifiers.new("Bevel", "BEVEL")
    m.width, m.segments = 0.01, 3
    body.modifiers.new("Smooth", "SUBSURF").levels = 1
    assign(body, material("BottleMat", color, preset))
    cap = lathe("Cap", [(0.0, 0.79), (0.105, 0.79), (0.105, 1.0), (0.09, 1.02), (0.0, 1.02)])
    m = cap.modifiers.new("Bevel", "BEVEL")
    m.width, m.segments = 0.006, 2
    assign(cap, material("CapMat", "#d8d8d8", cap_preset))
    return [body, cap]

# --------------------------------------------------------------------------------------------
# Animation
# --------------------------------------------------------------------------------------------

def fcurves(obj):
    """All F-curves of an object's action — works with Blender 4.4+ layered actions and older ones."""
    ad = obj.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves") and not hasattr(act, "layers"):
        return list(act.fcurves)
    try:
        from bpy_extras import anim_utils
        cb = anim_utils.action_get_channelbag_for_slot(act, ad.action_slot)
        return list(cb.fcurves) if cb else []
    except Exception:
        return list(getattr(act, "fcurves", []))


def set_interpolation(obj, mode: str = "LINEAR"):
    for fc in fcurves(obj):
        for k in fc.keyframe_points:
            k.interpolation = mode


def ease_keys(obj, easing: str = "EASE_IN_OUT"):
    for fc in fcurves(obj):
        for k in fc.keyframe_points:
            k.interpolation = "BEZIER"
            k.easing = easing


def turntable(obj, frames: int, turns: float = 1.0, start: int = 1):
    """Rotate `obj` around Z at constant speed (seamless loop for turns=1)."""
    obj.rotation_euler.z = 0
    obj.keyframe_insert("rotation_euler", index=2, frame=start)
    obj.rotation_euler.z = 2 * math.pi * turns
    obj.keyframe_insert("rotation_euler", index=2, frame=start + frames)
    set_interpolation(obj, "LINEAR")


def orbit_rig(cam, center=(0, 0, 0)):
    """Parent the camera to an empty at `center` so rotating the empty orbits the camera."""
    rig = empty("CameraOrbit", center)
    cam.parent = rig
    cam.location = Vector(cam.location) - Vector(center)
    return rig


def key(obj, data_path: str, frame: int, value, index: int = -1):
    if index >= 0:
        getattr(obj, data_path)[index] = value
    else:
        setattr(obj, data_path, value)
    obj.keyframe_insert(data_path, index=index, frame=frame)

# --------------------------------------------------------------------------------------------
# Render & output
# --------------------------------------------------------------------------------------------

def render_still(path: str):
    s = bpy.context.scene
    s.render.filepath = str(Path(path).resolve())
    t = time.time()
    bpy.ops.render.render(write_still=True)
    log(f"still → {path} ({time.time() - t:.1f}s)")
    return path


def render_frames(out_dir: str, start: int | None = None, end: int | None = None, skip_existing: bool = True):
    """Render an animation frame by frame (resumable: existing frames are skipped). Prints progress + ETA."""
    s = bpy.context.scene
    start = start or s.frame_start
    end = end or s.frame_end
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    times = []
    for f in range(start, end + 1):
        target = out / f"frame_{f:04d}.png"
        if skip_existing and target.exists() and target.stat().st_size > 0:
            continue
        t = time.time()
        s.frame_set(f)
        s.render.filepath = str(target)
        bpy.ops.render.render(write_still=True)
        times.append(time.time() - t)
        left = (end - f) * (sum(times[-10:]) / len(times[-10:]))
        log(f"frame {f}/{end}  {times[-1]:.1f}s  ETA {left / 60:.1f} min")
    return out


def encode_mp4(frames_dir: str, out: str, fps: int = 30, crf: int = 18):
    """Encode frame_####.png to H.264 MP4 with ffmpeg (must be on PATH)."""
    ff = shutil.which("ffmpeg")
    if not ff:
        log("ffmpeg not found — frames are in " + str(frames_dir))
        return None
    subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", str(fps), "-pattern_type", "glob",
                    "-i", str(Path(frames_dir) / "frame_*.png"), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)
    log(f"video → {out}")
    return out


def save_blend(path: str):
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(path).resolve()), compress=True)
    log(f"scene saved → {path}")


def seeded(seed: int = 1):
    return random.Random(seed)
