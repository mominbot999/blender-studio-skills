"""Studio product shot: hero stills from several angles + an optional seamless 360° turntable.

Run headless (see blender-core/scripts/brun.py, or call Blender directly):
    python brun.py product_shot.py -- --model shoe.glb --rig softbox --backdrop "#e9e4dc" --out renders/shoe
    python brun.py product_shot.py -- --color "#c8553d" --material ceramic --turntable 6 --quality preview

Without --model a procedural demo bottle is used, so the skill always works out of the box.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender-core" / "scripts"))
import bstudio as bs  # noqa: E402

ANGLES = {  # name: (product rotation°, camera elevation°, distance multiplier, lens)
    # The camera always faces the backdrop; the product turns (like a real studio turntable).
    "hero":   (-35, 18, 1.0, 70),
    "front":  (0, 8, 1.0, 85),
    "side":   (-90, 8, 1.0, 85),
    "top":    (-20, 62, 1.05, 60),
    "low":    (-25, -2, 0.95, 50),
    "detail": (-40, 25, 0.55, 100),
}


def build(a):
    bs.reset(fps=a.fps, frames=max(1, int(a.turntable * a.fps)), aspect=a.aspect, long_side=a.size)
    bs.render_quality(a.quality)
    s = bs.bpy.context.scene
    s.render.film_transparent = a.transparent

    if a.model:
        objs = bs.import_model(a.model)
        if a.override_material:
            mat = bs.material("Override", a.color, a.material)
            for o in objs:
                if o.type == "MESH":
                    bs.assign(o, mat)
    else:
        objs = bs.demo_bottle(a.color, a.material)
    pivot = bs.normalize(objs, size=1.0)
    lo, hi = bs.world_bbox(objs)
    height = hi.z - lo.z
    target = (0, 0, height * 0.45)

    if not a.transparent:
        bs.cyclorama(a.backdrop, roughness=0.65)
    bs.world_color(a.backdrop if not a.transparent else "#808080", 0.25)
    bs.light_rig(a.rig, target=target)

    cam = bs.camera("Camera", (0, -4, 1), target, lens=70, fstop=a.fstop)
    return cam, target, pivot


def place_camera(cam, target, angle, pivot=None):
    rot, el, dist, lens = ANGLES[angle]
    r = 2.9 * dist * (lens / 70)
    rs = bs.bpy.context.scene.render
    if rs.resolution_x > rs.resolution_y:  # wide frames: the sensor width fits the long side, so back off to keep the height in frame
        r *= rs.resolution_x / rs.resolution_y
    t = bs.Vector(target)
    cam.location = (t.x, t.y - r * math.cos(math.radians(el)), t.z + r * math.sin(math.radians(el)))
    cam.data.lens = lens
    if pivot is not None:
        pivot.rotation_euler.z = math.radians(rot)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", help="path to .glb/.gltf/.fbx/.obj/.stl/.usd/.blend (default: demo bottle)")
    p.add_argument("--material", default="glossy_plastic", choices=sorted(bs.MATERIALS), help="demo/override material")
    p.add_argument("--color", default="#2f7f7a", help="demo/override colour")
    p.add_argument("--override-material", action="store_true", help="replace the model's materials")
    p.add_argument("--rig", default="softbox", choices=bs.LIGHT_RIGS)
    p.add_argument("--backdrop", default="#e6e1d8", help="backdrop colour")
    p.add_argument("--transparent", action="store_true", help="transparent background PNGs (no backdrop)")
    p.add_argument("--angles", default="hero,front,side,top", help=f"comma list of {','.join(ANGLES)}")
    p.add_argument("--turntable", type=float, default=0, help="turntable length in seconds (0 = none)")
    p.add_argument("--aspect", default="1:1", choices=sorted(bs.ASPECTS))
    p.add_argument("--size", type=int, default=1600, help="long side in px")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--fstop", type=float, default=4.0)
    p.add_argument("--quality", default="preview", choices=sorted(bs.QUALITY))
    p.add_argument("--out", default="renders/product")
    p.add_argument("--save-blend", action="store_true")
    a = bs.parse_args(p)

    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    cam, target, pivot = build(a)
    s = bs.bpy.context.scene
    results = {"stills": [], "video": None}

    s.frame_set(1)
    for angle in [x.strip() for x in a.angles.split(",") if x.strip()]:
        if angle not in ANGLES:
            raise SystemExit(f"unknown angle {angle!r}")
        place_camera(cam, target, angle, pivot)
        results["stills"].append(bs.render_still(str(out / f"{angle}.png")))

    if a.turntable:
        place_camera(cam, target, "hero", pivot)
        bs.turntable(pivot, frames=int(a.turntable * a.fps))
        frames = bs.render_frames(str(out / "turntable"))
        results["video"] = bs.encode_mp4(str(frames), str(out / "turntable.mp4"), a.fps)
    if a.save_blend:
        place_camera(cam, target, "hero", pivot)
        bs.save_blend(str(out / "scene.blend"))
    print(json.dumps(results, default=str))


if __name__ == "__main__":
    main()
