---
name: blender-logo-reveal
description: Use when asked for a 3D logo animation, title reveal, intro/outro, sting or animated wordmark in Blender — chrome, gold, glossy or glass letters flying in with a light sweep and camera move, for YouTube intros, Reels or presentations.
---

# Logo reveal

Extruded, bevelled 3D letters (from text or an SVG logo) animate in one by one, a coloured light sweeps across them, the camera dollies in, and an optional tagline appears. Builds on `blender-core` (read it first).

## Quick start

```bash
python ../blender-core/scripts/brun.py scripts/logo_reveal.py -- \
  --text "ACME" --tagline "Built to last" --material chrome --accent "#ff7a1a" --poster-only --quality draft --out renders/acme
```

Look at `poster.png` (the final frame). When it looks right, drop `--poster-only` to render the whole animation → `frames/` + `reveal.mp4`.

## Options

| Option | Values | Notes |
|---|---|---|
| `--text` / `--svg` / `--font` | text, logo SVG, .ttf/.otf | Use the brand's real font file or SVG when given. SVG must be paths (convert text to outlines). |
| `--material` | `chrome gold copper brushed_metal glossy_plastic ceramic glass …` | Metals reflect the scene's light cards; glass works best on lighter backgrounds. |
| `--style` | `rise` (default), `drop`, `spin`, `scale` | `drop` is playful; `rise` and `scale` feel premium. |
| `--accent` | hex | Colour of the sweeping light — use the brand colour. |
| `--bg` | hex | Background + reflective floor colour; near-black is the classic look. |
| `--aspect` | `16:9` (YouTube), `9:16` (Reels/Shorts), `1:1` | Camera distance adapts automatically. |
| `--seconds` | 3–6 | Letters finish in the first ~45 %, then the sweep and a hold. |

## Workflow

1. Confirm the exact wordmark, tagline, colours and where it will be used (aspect).
2. Draft the poster frame, check: letters fully in frame with margin, readable, highlights crisp, tagline not overlapping.
3. Render a preview animation at `--quality draft` and check the motion (stagger, ease-out, no letter clipping through the floor).
4. Final at `--quality final`. For 4K or long versions, save with `--save-blend` and use `blender-render-queue`.
5. Offer a music/sound suggestion only as an idea — don't add copyrighted audio.

## Notes

- Keep the wordmark under ~10 letters; for longer names use a short logo word plus `--tagline`.
- Letters with separate pieces (i, j, ä, Bangla vowel signs…) animate as separate parts — that usually looks good; if not, use `--style scale`.
- Only animate logos the user owns or is authorised to use.
