---
name: blender-core
description: Use for any task that builds, edits or renders a Blender scene with Python — running scripts headless or in the user's open Blender, the shared bstudio helper library, render settings, and the build → preview → check → final render loop. Other blender-* skills build on this one.
---

# Blender core

Foundation for scripting Blender reliably. Read this before using any other `blender-*` skill.

## How to run Blender code

Pick the mode that fits the task:

| Mode | When | How |
|---|---|---|
| **Headless** (default) | Building scenes, rendering stills/animations, CI | `python scripts/brun.py my_scene.py -- --args` |
| **Live bridge** | The user wants to watch or tweak the scene in Blender while you build it | User runs `scripts/bridge.py` once in Blender's Scripting tab → you use `python scripts/send.py file.py`, `send.py -c "code"`, `send.py --ping`, `send.py --render preview.png` |

`brun.py` finds Blender automatically (`$BLENDER`, PATH, standard install folders on macOS/Windows/Linux) and falls back to the `bpy` pip module (`pip install bpy`) when no Blender is installed. Check with `python scripts/brun.py --which`. The bridge is token-protected and only listens on 127.0.0.1; never ask the user to disable that.

## The bstudio library

`scripts/bstudio.py` holds tested helpers so scene scripts stay short and correct across Blender 4.2–5.x. Import it at the top of a scene script:

```python
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "blender-core" / "scripts"))  # adjust to where you are
import bstudio as bs
```

Key functions (read the docstrings in the file for options):
- Scene: `reset(fps, frames, aspect, long_side)`, `set_resolution`, `render_quality("draft"|"preview"|"final")` (Cycles, adaptive sampling, OpenImageDenoise, GPU auto-detect), `save_blend`.
- World: `world_color`, `world_sky(sun_elevation, sun_rotation)` (newest physical sky model available), `world_hdri(path)`, `fog_box(...)` for outdoor haze.
- Look: `material(name, color, preset, **overrides)` with presets in `bs.MATERIALS` (plastics, metals, glass, ceramic, fabric, emissive), `hex_color`, `kelvin`.
- Objects: `camera(location, target, lens, fstop)`, `area_light`, `sun`, `light_rig("softbox"|"dramatic"|"high_key"|"rim"|"sunset")`, `cyclorama` (seamless backdrop), `lathe(profile)`, `demo_bottle()`.
- Assets: `import_model(path)` (.glb .gltf .fbx .obj .stl .ply .usd .blend), `normalize(objs, size)` (scale + centre + stand on floor), `world_bbox`.
- Animation: `turntable`, `orbit_rig`, `key`, `ease_keys`, `set_interpolation`, `fcurves` (works with Blender 4.4+ layered actions).
- Output: `render_still`, `render_frames` (resumable, ETA), `encode_mp4`.

## The loop (always)

1. **Write the scene as one idempotent script** that starts with `bs.reset(...)` and builds everything from scratch. Never rely on state left by a previous run; this makes every result reproducible and fixable.
2. **Draft render first:** `--quality draft` (24 samples, 50 % resolution). It takes seconds.
3. **Look at the image** (open the PNG). Check framing, exposure (no blown-out whites, no crushed blacks), scale, materials, and that nothing is cut off or floating. Fix and re-run. Expect 2–4 iterations.
4. **Preview, then final.** `preview` for client review, `final` only when the look is approved. For animations, render a few spread-out frames first (`--poster-only` / single frames) before committing to the whole sequence; for long renders use the `blender-render-queue` skill.
5. **Report** the output paths, render times and the command to re-render.

## Gotchas this library already handles (keep them in mind when writing raw bpy)

- Blender 4.4+ stores keyframes in layered actions: `action.fcurves` no longer exists — use `bs.fcurves(obj)`.
- Blender 5 renamed the sky models (`MULTIPLE_SCATTERING`/`SINGLE_SCATTERING` replace `NISHITA`); `bs.world_sky` picks what exists. The physical sky is very bright in absolute units — use strength ≈ 0.1 with a sun lamp.
- A volume on the **world** is infinite and absorbs the sun and sky (renders go black outdoors) — use `bs.fog_box`.
- Metals and chrome need something to reflect: add large soft light cards or an HDRI, otherwise they render black.
- H.264 needs even pixel dimensions — `encode_mp4` scales to even sizes automatically.
- Use `AgX` view transform (set by `reset`); don't switch to `Standard` unless the user asks for flat colours.

## Safety

- Read any script from the internet before running it. Open downloaded `.blend` files only with `--disable-autoexec` (`brun.py --blend` does this).
- Don't install add-ons or change the user's Blender preferences without asking.
