#!/usr/bin/env python3
"""Run a Blender Python script headless, on any OS, with or without a Blender install.

    python brun.py path/to/script.py -- --any --script args
    python brun.py --blend scene.blend path/to/script.py -- args     # open a .blend first
    python brun.py --which                                           # show which Blender will be used

Finds Blender in this order: $BLENDER, `blender` on PATH, the standard install locations on
macOS/Windows/Linux (newest version first). If none is found but the `bpy` pip module is importable
(`pip install bpy`), the script runs with this Python instead.

Downloaded .blend files are opened with --disable-autoexec (embedded scripts don't run).
"""
import glob
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def find_blender():
    env = os.environ.get("BLENDER")
    if env and Path(env).exists():
        return env
    on_path = shutil.which("blender")
    if on_path:
        return on_path
    system = platform.system()
    if system == "Darwin":
        candidates = ["/Applications/Blender.app/Contents/MacOS/Blender",
                      *glob.glob("/Applications/Blender*.app/Contents/MacOS/Blender"),
                      *glob.glob(os.path.expanduser("~/Applications/Blender*.app/Contents/MacOS/Blender"))]
    elif system == "Windows":
        roots = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")]
        candidates = [p for r in roots if r for p in glob.glob(os.path.join(r, "Blender Foundation", "Blender*", "blender.exe"))]
        candidates += glob.glob(os.path.expanduser(r"~\AppData\Local\Programs\Blender Foundation\Blender*\blender.exe"))
    else:
        candidates = [*glob.glob("/opt/blender*/blender"), *glob.glob(os.path.expanduser("~/blender*/blender")),
                      "/snap/bin/blender", "/usr/bin/blender"]
    candidates = [c for c in candidates if Path(c).exists()]
    candidates.sort(key=lambda p: [int(x) if x.isdigit() else 0 for x in Path(p).parent.name.replace("-", ".").split(".")], reverse=True)
    return candidates[0] if candidates else None


def has_bpy():
    return importlib.util.find_spec("bpy") is not None


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if args[0] == "--which":
        b = find_blender()
        print(b or ("bpy module: " + sys.executable if has_bpy() else "not found"))
        return 0 if (b or has_bpy()) else 1

    blend = None
    if args[0] == "--blend":
        blend, args = args[1], args[2:]
    script, rest = args[0], args[1:]
    if rest and rest[0] == "--":
        rest = rest[1:]

    blender = find_blender()
    if blender:
        cmd = [blender, "-b"]
        if blend:
            cmd += ["--disable-autoexec", blend]
        cmd += ["--python-exit-code", "1", "-P", script, "--", *rest]
    elif has_bpy():
        if blend:
            rest = ["--blend", blend, *rest]
            print("[brun] note: with the bpy module, the script must open --blend itself (bstudio scripts do).", file=sys.stderr)
        cmd = [sys.executable, script, *rest]
    else:
        print("Blender not found. Install Blender 4.2+ (https://www.blender.org/download/) and/or set $BLENDER, "
              "or `pip install bpy` (Python version must match the bpy wheel).", file=sys.stderr)
        return 2
    print("[brun] " + " ".join(f'"{c}"' if " " in c else c for c in cmd), file=sys.stderr)
    return subprocess.call(cmd)


if __name__ == "__main__":
    sys.exit(main())
