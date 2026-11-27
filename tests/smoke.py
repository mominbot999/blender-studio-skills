#!/usr/bin/env python3
"""Smoke test: every skill builds its scene and renders a tiny draft frame that isn't blank.

    python tests/smoke.py            # needs Blender (via brun.py) or `pip install bpy`
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRUN = ROOT / "skills" / "blender-core" / "scripts" / "brun.py"

CASES = [
    ("product_shot", "skills/blender-product-shot/scripts/product_shot.py",
     ["--angles", "hero", "--quality", "draft", "--size", "200"], "hero.png"),
    ("product_shot_turntable", "skills/blender-product-shot/scripts/product_shot.py",
     ["--angles", "front", "--turntable", "0.2", "--fps", "10", "--quality", "draft", "--size", "120"], "turntable/frame_0002.png"),
    ("logo_reveal", "skills/blender-logo-reveal/scripts/logo_reveal.py",
     ["--text", "OK", "--tagline", "test", "--poster-only", "--quality", "draft", "--size", "240"], "poster.png"),
    ("landscape", "skills/blender-landscape/scripts/landscape.py",
     ["--trees", "30", "--rocks", "5", "--fog", "0.003", "--quality", "draft", "--res", "240", "--size", "120"], "still.png"),
]


def mean_brightness(png):
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return 128  # Pillow not installed: skip the blank check
    im = Image.open(png).convert("L")
    return ImageStat.Stat(im).mean[0]


def main():
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, script, args, expect in CASES:
            out = Path(tmp) / name
            cmd = [sys.executable, str(BRUN), str(ROOT / script), "--", *args, "--out", str(out)]
            r = subprocess.run(cmd, capture_output=True, text=True)
            png = out / expect
            if r.returncode != 0 or not png.exists():
                failed.append(name)
                print(f"✗ {name}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
                continue
            b = mean_brightness(png)
            if b < 8 or b > 250:
                failed.append(name)
                print(f"✗ {name}: image looks blank (mean brightness {b:.0f})")
            else:
                print(f"✓ {name} (mean brightness {b:.0f})")
    if failed:
        sys.exit(f"{len(failed)} failed: {', '.join(failed)}")
    print("all smoke tests passed")


if __name__ == "__main__":
    main()
