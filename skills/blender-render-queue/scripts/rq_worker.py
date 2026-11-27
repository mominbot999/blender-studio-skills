"""Runs inside Blender (launched by rq.py): render a frame range of the open scene, skipping frames that exist."""
import argparse
import sys
import time
from pathlib import Path

import bpy


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--blend")
    p.add_argument("--out", required=True)
    p.add_argument("--start", type=int)
    p.add_argument("--end", type=int)
    p.add_argument("--samples", type=int)
    p.add_argument("--percent", type=int)
    p.add_argument("--name", default="frame_{:04d}.png")
    p.add_argument("--force", action="store_true")
    a = p.parse_args(argv)

    if a.blend and Path(bpy.data.filepath or "").resolve() != Path(a.blend).resolve():
        bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()), load_ui=False, use_scripts=False)
    s = bpy.context.scene
    if a.samples and s.render.engine == "CYCLES":
        s.cycles.samples = a.samples
    if a.percent:
        s.render.resolution_percentage = a.percent
    s.render.image_settings.file_format = "PNG"
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    start = a.start or s.frame_start
    end = a.end or s.frame_end
    for f in range(start, end + 1):
        target = out / a.name.format(f)
        if target.exists() and target.stat().st_size > 0 and not a.force:
            continue
        t = time.time()
        s.frame_set(f)
        tmp = target.with_suffix(".part.png")
        s.render.filepath = str(tmp)
        bpy.ops.render.render(write_still=True)
        tmp.replace(target)  # atomic: a half-written frame never looks finished
        print(f"RQ_FRAME {f} {time.time() - t:.2f}", flush=True)


main()
