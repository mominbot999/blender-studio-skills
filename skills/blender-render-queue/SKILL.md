---
name: blender-render-queue
description: Use when a Blender render is long (animations, high-res, overnight) — benchmarking sample counts, rendering resumably in chunks with an ETA, recovering after crashes, encoding frames to MP4 with audio, and making contact sheets for frame-by-frame QA.
---

# Render queue

Tools for renders that take more than a few minutes. Works with any saved `.blend` (from the other skills via `--save-blend`, or the user's own). Builds on `blender-core`.

```bash
RQ=scripts/rq.py
python $RQ info  scene.blend                                   # what will be rendered
python $RQ bench scene.blend --frame 60 --samples 32 64 128 256 # pick the cheapest sample count that looks identical
python $RQ render scene.blend --out frames/ --samples 96 --chunk 25
python $RQ sheet frames/ --out sheet.jpg --count 16           # look at this before encoding
python $RQ encode frames/ --out film.mp4 --fps 30 [--audio score.wav] [--best]
```

## Why each step

- **bench** renders one representative frame at several sample counts and compares each to the highest with PSNR. ≥ 38 dB is visually identical after denoising; the tool recommends the fastest count above that. Typical saving: 2–4× render time. Pick a hard frame (motion blur, glass, haze, dark areas).
- **render** runs a fresh Blender process per chunk (no memory build-up), writes frames atomically (a half-written frame never counts as done), skips frames that exist, and prints per-frame time and ETA. If anything crashes — power cut, sleep, out of memory — **run the same command again** and it continues.
- **sheet** samples frames evenly into a labelled grid so you can spot flicker, popping objects, exposure jumps or a broken frame without watching the whole video.
- **encode** makes an H.264 MP4 (even dimensions, faststart, optional AAC audio). `--best` uses a slower, smaller encode for delivery.

## Workflow for a long render

1. `info` — confirm frame range, resolution, engine, camera.
2. `bench` on a hard frame → choose samples. Tell the user the estimated total time (`sec/frame × frames`).
3. Render a short slice first (`--start/--end`, e.g. 10 frames spread around the hard part) and check it.
4. Full `render`. For overnight renders tell the user to keep the computer awake and plugged in; they can re-run the command after any interruption.
5. `sheet` → check → `encode`. Deliver the MP4 and mention where the frames are.
