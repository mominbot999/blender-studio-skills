---
name: blender-landscape
description: Use when asked for a procedural 3D landscape, terrain, nature scene, mountains, hills, dunes, a lake, forest or a drone-style fly-over in Blender — generated entirely from code with no downloaded assets.
---

# Landscape

Procedural terrain with height- and slope-based colouring (grass → rock → snow), a lake, scattered low-poly trees and rocks, a physical sky with a real sun position, bounded volumetric haze, and a still or fly-over camera. Everything comes from `--seed`. Builds on `blender-core` (read it first).

## Quick start

```bash
python ../blender-core/scripts/brun.py scripts/landscape.py -- --terrain hills --time golden --quality draft --out renders/valley
python ../blender-core/scripts/brun.py scripts/landscape.py -- --terrain mountains --time morning --flyover 8 --aspect 21:9 --quality preview
```

## Options

| Option | Values | Notes |
|---|---|---|
| `--terrain` | `hills`, `mountains` (ridged, snow caps), `dunes`, `plains` | Sets noise type, scale, height and colours. |
| `--time` | `dawn`, `morning`, `noon`, `golden`, `sunset` | Sun elevation/direction/colour + sky. `golden` and `morning` look best. |
| `--seed` | int | Same seed = same world. Try several seeds at draft quality and pick the best composition. |
| `--trees` / `--tree-kind` / `--rocks` | counts, `mixed` `pine` `round` | Instances are linked duplicates (cheap). Trees avoid steep slopes, water and the snow line. |
| `--water` | `lake`, `none` | Water level sits in the valleys. |
| `--fog` | 0–0.01 | Haze density inside a bounded box. 0.002–0.004 adds depth; 0 for crisp air. |
| `--flyover` | seconds | Eased camera move across the terrain; still image otherwise. |
| `--size` | metres | World size (default 320). |

## Workflow

1. Explore seeds fast: `--quality draft --res 960` for 3–5 seeds, pick the one with the best composition (a clear foreground, a middle ground and a horizon).
2. Tune `--time` and `--fog` for mood. Check exposure: sky not white, shadows not black.
3. Preview the camera move by rendering a few frames (or the still at frame 1 and the last frame); then render the whole fly-over — for long ones save with `--save-blend` and use `blender-render-queue`.
4. To customise beyond the options (rivers, buildings, paths, different trees), copy `scripts/landscape.py` and edit it — keep using `bstudio` helpers and keep the script idempotent.

## Notes

- Volumetric haze is the slowest part of a render; disable it (`--fog 0`) while exploring.
- Never put volume fog on the World for outdoor scenes — it blocks the sun (the helper `fog_box` exists for that).
