---
name: blender-product-shot
description: Use when asked for product renders, packshots, e-commerce images, a 360° turntable or studio shots of a 3D model (shoe, bottle, gadget, furniture, packaging) in Blender — including when the user has no model yet and wants a mockup.
---

# Product shot

Studio packshots and turntables from a model file (or a procedural demo product), on a seamless backdrop with classic lighting. Builds on `blender-core` (read it first).

## Quick start

```bash
python ../blender-core/scripts/brun.py scripts/product_shot.py -- \
  --model sneaker.glb --rig softbox --backdrop "#e9e4dc" --angles hero,front,side,top --quality draft --out renders/sneaker
```

Then add `--turntable 6` for a 6-second seamless 360° loop (`turntable.mp4`), `--transparent` for cut-out PNGs, `--aspect 4:5` for Instagram, `--quality final` for delivery, `--save-blend` to hand the scene over.

No model? Leave out `--model` and use `--color` / `--material` to restyle the demo bottle — useful for testing a look before the real model arrives.

## Options that matter

| Option | Values | Notes |
|---|---|---|
| `--rig` | `softbox` (clean e-commerce), `high_key` (white, bright), `dramatic` (dark, contrasty), `rim` (silhouette/edges), `sunset` (warm, lifestyle) | Start with `softbox`. |
| `--angles` | `hero front side top low detail` | The camera always faces the backdrop; the product rotates, like a real studio. |
| `--backdrop` | any hex colour | Pick a desaturated tone that contrasts with the product; avoid pure white (use `#efede9`). |
| `--material` / `--color` | presets from `bstudio.MATERIALS` | Applied to the demo product, or to the model with `--override-material`. |
| `--fstop` | 2–11 | Lower = shallower depth of field. 4 is a safe default. |

## Workflow

1. Get the model. Ask for the file; prefer `.glb` (materials included). For the user's own CAD/STEP files, ask them to export to `.glb`/`.obj` first.
2. Draft the hero angle only (`--angles hero --quality draft`) and look at it: is the product sharp, well exposed, filling ~60 % of the frame, with a soft ground shadow? Adjust `--rig`, `--backdrop`, `--fstop`.
3. Render all angles at `preview`, show the user, then `final`.
4. Turntable: preview a few frames before rendering the whole loop; for long or high-res turntables use the `blender-render-queue` skill on the saved `.blend`.

## Quality checks before delivering

- Edges of the product are not clipped; the backdrop fills the frame (no grey void).
- Highlights on glossy/metal parts are present but not blown out; logos/labels readable.
- Colours match what the user asked for (AgX shifts saturated colours slightly — compare with the reference and nudge `--color` if needed).
- Real products: only use the model and branding the user owns or supplied.
