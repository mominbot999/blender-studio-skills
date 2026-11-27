#!/usr/bin/env python3
"""Render queue for long Blender renders: resumable, chunked, with ETA, sample benchmarking, encoding and QA sheets.

  python rq.py info   scene.blend                         # frames, resolution, engine, samples
  python rq.py bench  scene.blend --frame 60 --samples 32 64 128 256
                                                          # time + quality (PSNR vs the highest) per sample count
  python rq.py render scene.blend --out frames/ [--chunk 25] [--samples 96] [--start 1 --end 240]
                                                          # resumable: re-run after a crash and it continues
  python rq.py encode frames/ --out film.mp4 --fps 30 [--audio music.wav]
  python rq.py sheet  frames/ --out sheet.jpg [--count 12]   # contact sheet for frame-by-frame QA

Rendering runs in fresh Blender processes per chunk (memory leaks can't accumulate) through brun.py.
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRUN = HERE.parents[1] / "blender-core" / "scripts" / "brun.py"
WORKER = HERE / "rq_worker.py"

INFO_SNIPPET = r'''
import bpy, json, sys
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
if "--blend" in argv:
    bpy.ops.wm.open_mainfile(filepath=argv[argv.index("--blend") + 1], load_ui=False, use_scripts=False)
s = bpy.context.scene
r = s.render
print("RQ_INFO " + json.dumps({"frame_start": s.frame_start, "frame_end": s.frame_end, "fps": r.fps,
      "resolution": [r.resolution_x * r.resolution_percentage // 100, r.resolution_y * r.resolution_percentage // 100],
      "engine": r.engine, "samples": getattr(s.cycles, "samples", None) if r.engine == "CYCLES" else None,
      "camera": s.camera.name if s.camera else None}))
'''


def run_blender(script, blend, args, stream=False):
    cmd = [sys.executable, str(BRUN), "--blend", str(blend), str(script), "--", *map(str, args)]
    if not stream:
        return subprocess.run(cmd, capture_output=True, text=True)
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)


def info(blend):
    tmp = HERE / "_rq_info.py"
    tmp.write_text(INFO_SNIPPET, encoding="utf-8")
    try:
        r = run_blender(tmp, blend, [])
    finally:
        tmp.unlink(missing_ok=True)
    m = re.search(r"RQ_INFO (\{.*\})", r.stdout)
    if not m:
        sys.exit("Could not read scene info:\n" + r.stdout[-2000:] + r.stderr[-2000:])
    return json.loads(m.group(1))


def cmd_info(a):
    print(json.dumps(info(a.blend), indent=2))


def cmd_render(a):
    meta = info(a.blend)
    start, end = a.start or meta["frame_start"], a.end or meta["frame_end"]
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    todo = [f for f in range(start, end + 1) if not (out / f"frame_{f:04d}.png").exists()]
    print(f"[rq] {len(todo)} of {end - start + 1} frames to render → {out}")
    times, t_all = [], time.time()
    for c0 in range(0, len(todo), a.chunk):
        chunk = todo[c0:c0 + a.chunk]
        args = ["--out", out, "--start", chunk[0], "--end", chunk[-1]]
        if a.samples:
            args += ["--samples", a.samples]
        if a.percent:
            args += ["--percent", a.percent]
        proc = run_blender(WORKER, a.blend, args, stream=True)
        for line in proc.stdout:
            m = re.match(r"RQ_FRAME (\d+) ([\d.]+)", line)
            if m:
                times.append(float(m.group(2)))
                done = len(times)
                avg = sum(times[-20:]) / len(times[-20:])
                eta = (len(todo) - done) * avg
                print(f"[rq] frame {m.group(1)}  {float(m.group(2)):.1f}s  {done}/{len(todo)}  ETA {eta / 60:.1f} min", flush=True)
            elif a.verbose:
                print(line, end="")
        if proc.wait() != 0:
            sys.exit(f"[rq] Blender exited with {proc.returncode}. Re-run the same command to resume.")
    print(f"[rq] done in {(time.time() - t_all) / 60:.1f} min")


def psnr(a_path, b_path):
    from PIL import Image
    import numpy as np
    a = np.asarray(Image.open(a_path).convert("RGB"), dtype=np.float64)
    b = np.asarray(Image.open(b_path).convert("RGB"), dtype=np.float64)
    mse = np.mean((a - b) ** 2)
    return float("inf") if mse == 0 else 20 * math.log10(255 / math.sqrt(mse))


def cmd_bench(a):
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for n in sorted(a.samples):
        name = f"bench_s{n:04d}.png"
        t = time.time()
        r = run_blender(WORKER, a.blend, ["--out", out, "--start", a.frame, "--end", a.frame, "--samples", n,
                                          "--name", name, "--force",
                                          *(["--percent", a.percent] if a.percent else [])])
        if r.returncode != 0:
            sys.exit(r.stdout[-2000:] + r.stderr[-2000:])
        m = re.search(r"RQ_FRAME \d+ ([\d.]+)", r.stdout)
        rows.append({"samples": n, "seconds": float(m.group(1)) if m else time.time() - t, "file": str(out / name)})
    ref = rows[-1]["file"]
    print(f"{'samples':>8} {'sec/frame':>10} {'PSNR vs ' + str(rows[-1]['samples']):>14}")
    for r in rows:
        r["psnr"] = psnr(r["file"], ref) if r["file"] != ref else None
        print(f"{r['samples']:>8} {r['seconds']:>10.1f} {('%.1f dB' % r['psnr']) if r['psnr'] else 'reference':>14}")
    good = [r for r in rows if r["psnr"] and r["psnr"] >= a.target] or rows[-1:]
    best = min(good, key=lambda r: r["seconds"])
    print(f"\n→ recommended: {best['samples']} samples ({best['seconds']:.1f}s/frame; ≥{a.target} dB counts as visually identical)")


def cmd_encode(a):
    ff = shutil.which("ffmpeg") or sys.exit("ffmpeg not found on PATH")
    frames = Path(a.frames).resolve()
    cmd = [ff, "-y", "-loglevel", "error", "-framerate", str(a.fps), "-pattern_type", "glob", "-i", str(frames / "frame_*.png")]
    if a.audio:
        cmd += ["-i", a.audio, "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "slow" if a.best else "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", a.out]
    subprocess.run(cmd, check=True)
    print(f"[rq] → {a.out}")


def cmd_sheet(a):
    from PIL import Image, ImageDraw
    files = sorted(Path(a.frames).glob("frame_*.png"))
    if not files:
        sys.exit("no frame_*.png found")
    picks = [files[round(i * (len(files) - 1) / max(1, a.count - 1))] for i in range(min(a.count, len(files)))]
    first = Image.open(picks[0])
    tw = a.thumb
    th = round(tw * first.height / first.width)
    cols = a.cols or math.ceil(math.sqrt(len(picks) * 16 / 9 * th / tw))
    rows = math.ceil(len(picks) / cols)
    sheet = Image.new("RGB", (cols * (tw + 8) + 8, rows * (th + 30) + 8), "#111")
    d = ImageDraw.Draw(sheet)
    for i, f in enumerate(picks):
        r, c = divmod(i, cols)
        x, y = 8 + c * (tw + 8), 8 + r * (th + 30)
        sheet.paste(Image.open(f).convert("RGB").resize((tw, th)), (x, y))
        d.text((x + 4, y + th + 6), f.stem.replace("frame_", "f"), fill="#ddd")
    sheet.save(a.out, quality=88)
    print(f"[rq] → {a.out}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info"); s.add_argument("blend"); s.set_defaults(fn=cmd_info)
    s = sub.add_parser("render"); s.add_argument("blend"); s.add_argument("--out", required=True)
    s.add_argument("--chunk", type=int, default=25); s.add_argument("--start", type=int); s.add_argument("--end", type=int)
    s.add_argument("--samples", type=int); s.add_argument("--percent", type=int); s.add_argument("-v", "--verbose", action="store_true")
    s.set_defaults(fn=cmd_render)
    s = sub.add_parser("bench"); s.add_argument("blend"); s.add_argument("--frame", type=int, default=1)
    s.add_argument("--samples", type=int, nargs="+", default=[32, 64, 128, 256]); s.add_argument("--percent", type=int)
    s.add_argument("--target", type=float, default=38.0, help="PSNR (dB) treated as visually identical")
    s.add_argument("--out", default="bench"); s.set_defaults(fn=cmd_bench)
    s = sub.add_parser("encode"); s.add_argument("frames"); s.add_argument("--out", required=True)
    s.add_argument("--fps", type=int, default=30); s.add_argument("--crf", type=int, default=18)
    s.add_argument("--audio"); s.add_argument("--best", action="store_true"); s.set_defaults(fn=cmd_encode)
    s = sub.add_parser("sheet"); s.add_argument("frames"); s.add_argument("--out", required=True)
    s.add_argument("--count", type=int, default=12); s.add_argument("--cols", type=int); s.add_argument("--thumb", type=int, default=320)
    s.set_defaults(fn=cmd_sheet)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
