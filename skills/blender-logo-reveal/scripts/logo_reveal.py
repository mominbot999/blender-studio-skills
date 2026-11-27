"""3D logo / title reveal: extruded, bevelled letters fly in one by one, a light sweeps across, the camera dollies in.

    python brun.py logo_reveal.py -- --text "ACME" --tagline "Built to last" --material chrome --out renders/acme
    python brun.py logo_reveal.py -- --svg logo.svg --material gold --aspect 9:16 --seconds 4
    python brun.py logo_reveal.py -- --text "LAUNCH" --style drop --bg "#0b1020" --accent "#ff7a1a"

Outputs: poster.png (final frame), frames/, reveal.mp4.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender-core" / "scripts"))
import bstudio as bs  # noqa: E402

bpy = bs.bpy
STYLES = ("rise", "drop", "spin", "scale")


def make_logo(a):
    if a.svg:
        before = set(bpy.data.objects)
        bpy.ops.import_curve.svg(filepath=str(Path(a.svg).resolve()))
        curves = [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]
        if not curves:
            raise SystemExit("No curves found in the SVG.")
        for c in curves:
            c.data.extrude = a.depth / 2
            c.data.bevel_depth = a.bevel
            c.data.bevel_resolution = 3
        bpy.ops.object.select_all(action="DESELECT")
        for c in curves:
            c.select_set(True)
        bpy.context.view_layer.objects.active = curves[0]
        bpy.ops.object.convert(target="MESH")
        bpy.ops.object.join()
        logo = bpy.context.object
        logo.rotation_euler.x = math.radians(90)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    else:
        bpy.ops.object.text_add()
        logo = bpy.context.object
        logo.data.body = a.text
        logo.data.align_x = "CENTER"
        logo.data.align_y = "CENTER"
        logo.data.extrude = a.depth / 2
        logo.data.bevel_depth = a.bevel
        logo.data.bevel_resolution = 3
        logo.data.space_character = 1.08
        if a.font:
            logo.data.font = bpy.data.fonts.load(str(Path(a.font).resolve()))
        logo.rotation_euler.x = math.radians(90)
        bpy.ops.object.convert(target="MESH")
    # fit to width, centre on origin, stand on the floor
    bs.bpy.context.view_layer.update()
    lo, hi = bs.world_bbox([logo])
    f = a.width / max(1e-6, (hi.x - lo.x))
    logo.scale = (f, f, f)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bs.bpy.context.view_layer.update()
    lo, hi = bs.world_bbox([logo])
    logo.location -= bs.Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z - a.lift))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    return logo


def split_parts(logo):
    """Separate into letters (loose parts), sorted left→right, each with its origin at its base centre."""
    bpy.ops.object.select_all(action="DESELECT")
    logo.select_set(True)
    bpy.context.view_layer.objects.active = logo
    bpy.ops.mesh.separate(type="LOOSE")
    parts = [o for o in bpy.context.selected_objects]
    # merge tiny pieces (dots, inner islands) into the nearest bigger part
    for o in parts:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    parts.sort(key=lambda o: o.location.x)
    for o in parts:
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
    return parts


def animate_parts(parts, style, start, stagger, dur, top=1.5):
    for i, o in enumerate(parts):
        f0 = start + i * stagger
        f1 = f0 + dur
        rest_loc, rest_rot, rest_scale = o.location.copy(), o.rotation_euler.copy(), o.scale.copy()
        if style == "rise":
            o.location = rest_loc + bs.Vector((0, 0, -(top + 0.4)))  # fully hidden under the floor
            o.rotation_euler = (rest_rot.x - math.radians(80), rest_rot.y, rest_rot.z)
        elif style == "drop":
            o.location = rest_loc + bs.Vector((0, 0, 2.5))
            o.rotation_euler = (rest_rot.x, rest_rot.y + math.radians(25), rest_rot.z)
        elif style == "spin":
            o.rotation_euler = (rest_rot.x, rest_rot.y, rest_rot.z - math.radians(180))
            o.scale = rest_scale * 0.01
        elif style == "scale":
            o.scale = rest_scale * 0.01
        for path in ("location", "rotation_euler", "scale"):
            o.keyframe_insert(path, frame=1)
            o.keyframe_insert(path, frame=f0)
        o.location, o.rotation_euler, o.scale = rest_loc, rest_rot, rest_scale
        for path in ("location", "rotation_euler", "scale"):
            o.keyframe_insert(path, frame=f1)
        bs.ease_keys(o, "EASE_OUT")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--text", default="STUDIO")
    p.add_argument("--svg", help="logo SVG instead of text")
    p.add_argument("--font", help=".ttf/.otf font for the text")
    p.add_argument("--tagline", default="", help="small line under the logo")
    p.add_argument("--material", default="chrome", choices=sorted(bs.MATERIALS))
    p.add_argument("--color", help="logo colour (default: the material's own colour, e.g. gold)")
    p.add_argument("--accent", default="#ff7a1a", help="colour of the sweeping light")
    p.add_argument("--bg", default="#07080b", help="background / floor colour")
    p.add_argument("--style", default="rise", choices=STYLES)
    p.add_argument("--seconds", type=float, default=5)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--aspect", default="16:9", choices=sorted(bs.ASPECTS))
    p.add_argument("--size", type=int, default=1920)
    p.add_argument("--depth", type=float, default=0.18, help="extrusion depth")
    p.add_argument("--bevel", type=float, default=0.02)
    p.add_argument("--width", type=float, default=4.0, help="logo width in metres")
    p.add_argument("--lift", type=float, default=0.0, help="height above the floor")
    p.add_argument("--quality", default="preview", choices=sorted(bs.QUALITY))
    p.add_argument("--poster-only", action="store_true", help="render only the final frame")
    p.add_argument("--out", default="renders/logo")
    p.add_argument("--save-blend", action="store_true")
    a = bs.parse_args(p)

    frames = int(a.seconds * a.fps)
    if a.tagline and a.lift == 0:
        a.lift = a.width * 0.12  # make room for the tagline under the logo
    bs.reset(fps=a.fps, frames=frames, aspect=a.aspect, long_side=a.size)
    bs.render_quality(a.quality)
    bs.world_color(a.bg, 0.15)

    logo = make_logo(a)
    bs.assign(logo, bs.material("Logo", a.color or ("#e9edf2" if "color" not in bs.MATERIALS[a.material] else None), a.material))
    lo, hi = bs.world_bbox([logo])
    center = bs.Vector((0, 0, (lo.z + hi.z) / 2))
    parts = split_parts(logo)

    # reflective floor
    bpy.ops.mesh.primitive_plane_add(size=60)
    floor = bpy.context.object
    bs.assign(floor, bs.material("Floor", a.bg, roughness=0.18, coat=0.6))

    if a.tagline:
        bpy.ops.object.text_add(location=(0, -0.3, 0.02))
        tag = bpy.context.object
        tag.data.body = a.tagline
        tag.data.align_x = "CENTER"
        tag.data.size = a.width * 0.065
        tag.data.extrude = 0.004
        tag.rotation_euler.x = math.radians(90)
        tag.location.z = 0.03
        tag.location.y = -0.25
        bs.assign(tag, bs.material("Tagline", "#ffffff", emission=2.5))
        tag.scale = (0.001, 0.001, 0.001)
        tag.keyframe_insert("scale", frame=int(frames * 0.55))
        tag.scale = (1, 1, 1)
        tag.keyframe_insert("scale", frame=int(frames * 0.7))
        bs.ease_keys(tag, "EASE_OUT")

    # lights: soft overhead + cool rims + a coloured light that sweeps across the letters
    bs.area_light("Top", (0, -1, 6), center, 900, 6, 6500)
    # big soft cards for metals to reflect (a metal only looks like metal if it has something to mirror)
    bs.area_light("FrontCard", (0, -12, center.z + 3), center, 500, 10, 6500)
    bs.area_light("BackCard", (0, 8, center.z + 4), center, 300, 12, 7500)
    bs.area_light("RimL", (-6, 3, 2), center, 900, 1.5, 9000)
    bs.area_light("RimR", (6, 3, 2), center, 900, 1.5, 9000)
    sweep = bs.area_light("Sweep", (-a.width * 1.4, -2.2, center.z + 0.6), center, 2200, 0.6, 5000)
    sweep.data.color = bs.hex_color(a.accent)[:3]
    sweep.constraints.clear()
    sweep.rotation_euler = (math.radians(70), 0, 0)
    s0, s1 = int(frames * 0.35), int(frames * 0.8)
    sweep.keyframe_insert("location", frame=s0)
    sweep.location.x = a.width * 1.4
    sweep.keyframe_insert("location", frame=s1)
    bs.ease_keys(sweep, "EASE_IN_OUT")

    # camera dolly-in with a gentle drift
    portrait = bs.ASPECTS[a.aspect][0] < bs.ASPECTS[a.aspect][1]
    dist = a.width * (3.2 if portrait else 1.85)
    cam = bs.camera("Camera", (-0.6, -dist * 1.15, center.z + 0.35), center, lens=50, fstop=5.6)
    cam.keyframe_insert("location", frame=1)
    cam.location = (0.15, -dist, center.z + 0.2)
    cam.keyframe_insert("location", frame=frames)
    bs.ease_keys(cam, "EASE_OUT")

    stagger = max(2, int(a.fps * 0.12))
    dur = int(a.fps * 0.8)
    animate_parts(parts, a.style, start=int(a.fps * 0.2), stagger=stagger, dur=dur, top=hi.z)

    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    s = bpy.context.scene
    s.frame_set(frames)
    result = {"poster": bs.render_still(str(out / "poster.png")), "video": None}
    if not a.poster_only:
        fdir = bs.render_frames(str(out / "frames"))
        result["video"] = bs.encode_mp4(str(fdir), str(out / "reveal.mp4"), a.fps)
    if a.save_blend:
        bs.save_blend(str(out / "scene.blend"))
    print(json.dumps(result, default=str))


if __name__ == "__main__":
    main()
