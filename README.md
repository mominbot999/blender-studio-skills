# blender-studio-skills

**Agent skills that let Claude Code (or Codex, Cursor…) build and render production-quality Blender scenes — product shots, 3D logo reveals, procedural landscapes — with zero downloaded assets.**

<table>
<tr>
<td><img src="docs/img/product-softbox.jpg" alt="Product shot, softbox"></td>
<td><img src="docs/img/product-dramatic.jpg" alt="Product shot, dramatic"></td>
</tr>
<tr>
<td><img src="docs/img/logo-chrome.jpg" alt="Chrome logo reveal"></td>
<td><img src="docs/img/logo-gold.jpg" alt="Gold logo reveal"></td>
</tr>
<tr>
<td><img src="docs/img/landscape-hills.jpg" alt="Procedural hills at golden hour"></td>
<td><img src="docs/img/landscape-mountains.jpg" alt="Procedural mountain lake"></td>
</tr>
</table>

<p align="center"><img src="docs/img/logo-reveal.gif" width="640" alt="Logo reveal animation"></p>

*Every image above was rendered by the scripts in this repo from a single command — no models, textures or HDRIs downloaded.*

## Skills

| Skill | What it does |
|---|---|
| [`blender-core`](skills/blender-core/SKILL.md) | The foundation: run Blender headless on any OS (or with `pip install bpy`), a **token-protected live bridge** into your open Blender, and **`bstudio`**, a tested helper library (scene reset, Cycles quality presets with GPU auto-detect, materials, studio light rigs, seamless backdrop, physical sky, haze, model import + normalise, animation helpers that work with Blender 4.4+ layered actions, resumable frame rendering, MP4 encoding). Plus the build → draft → look → fix → final loop. |
| [`blender-product-shot`](skills/blender-product-shot/SKILL.md) | Packshots and seamless 360° turntables of any `.glb/.fbx/.obj/.stl/.usd/.blend` (or a procedural demo product) with 5 lighting rigs, multiple angles, transparent PNGs. |
| [`blender-logo-reveal`](skills/blender-logo-reveal/SKILL.md) | 3D wordmark or SVG logo: extruded, bevelled letters animate in one by one, a brand-coloured light sweeps across, camera dolly, tagline. 16:9, 9:16, 1:1. |
| [`blender-landscape`](skills/blender-landscape/SKILL.md) | Procedural hills, ridged mountains with snow, dunes or plains; lake; scattered trees and rocks; physical sky for any time of day; bounded volumetric haze; still or fly-over. Seeded and reproducible. |
| [`blender-render-queue`](skills/blender-render-queue/SKILL.md) | For long renders: **sample benchmarking with PSNR** (pick the cheapest sample count that looks identical), chunked **resumable** rendering with ETA and atomic frame writes, contact sheets for QA, MP4 encoding with audio. |

## Install

```bash
git clone https://github.com/mominbot999/blender-studio-skills
cp -r blender-studio-skills/skills/* ~/.claude/skills/          # macOS / Linux
# Windows (PowerShell): Copy-Item -Recurse blender-studio-skills\skills\* $HOME\.claude\skills\
```

Restart Claude Code; the skills load automatically when you ask for something they cover.

**Requirements:** Blender 4.2+ (tested on 5.3) — or no Blender at all: `pip install bpy` gives you Blender as a Python module (CPU rendering). Python 3, ffmpeg for videos, Pillow + numpy for the render-queue QA tools. A GPU makes Cycles much faster (OptiX/CUDA/HIP/Metal/oneAPI are detected automatically) but isn't required.

## Use

Just ask:

> Make e-commerce shots of `sneaker.glb` — hero, front, side and top — on a warm grey backdrop, plus a 6-second turntable.

> Animate our logo `acme.svg` in gold with an orange light sweep, 9:16 for Reels.

> Render a drone fly-over of misty mountains at sunrise, 21:9, 10 seconds.

> This render will take all night — benchmark the samples and set up a resumable render.

Or run the scripts yourself:

```bash
B=skills/blender-core/scripts/brun.py
python $B skills/blender-product-shot/scripts/product_shot.py -- --model shoe.glb --rig softbox --turntable 6
python $B skills/blender-logo-reveal/scripts/logo_reveal.py -- --text "ACME" --tagline "Built to last" --material chrome
python $B skills/blender-landscape/scripts/landscape.py -- --terrain mountains --time morning --flyover 8
python skills/blender-render-queue/scripts/rq.py bench renders/landscape/scene.blend --frame 120
```

### Watch it build live (optional)

In Blender: *Scripting* tab → open `skills/blender-core/scripts/bridge.py` → *Run Script*. Then:

```bash
python skills/blender-core/scripts/send.py --ping
python skills/blender-core/scripts/send.py my_scene.py
python skills/blender-core/scripts/send.py --render preview.png
```

The bridge listens on `127.0.0.1` only and requires a random token that it writes to `~/.blender_bridge_token` (user-only permissions) on every start; the token is deleted when the bridge stops.

## What makes it different

- **Zero assets.** Every skill works out of the box — products, letters, terrain, trees and rocks are generated from code. Bring your own models/logos when you have them.
- **Reusable, not one-off.** Parameterised scripts (colours, rigs, angles, styles, time of day, seeds, aspect ratios) instead of a single hard-coded film.
- **Tested across Blender versions.** The library absorbs API changes (layered actions, renamed sky models, nodes-always-on) and CI renders every skill on every push.
- **Safer by default.** Token-authenticated localhost bridge, `--disable-autoexec` for downloaded `.blend` files, no add-ons or API keys needed.
- **Built for agents.** Each SKILL.md gives the agent a draft → inspect → fix loop and concrete quality checks, so results get better on every iteration instead of "render and hope".

## Repo layout

```
skills/
  blender-core/          SKILL.md · scripts/bstudio.py, brun.py, bridge.py, send.py
  blender-product-shot/  SKILL.md · scripts/product_shot.py
  blender-logo-reveal/   SKILL.md · scripts/logo_reveal.py
  blender-landscape/     SKILL.md · scripts/landscape.py
  blender-render-queue/  SKILL.md · scripts/rq.py, rq_worker.py
tests/                   smoke.py (renders every skill) · test_bridge.py
docs/img/                README images (rendered by the scripts)
```

## Credits

Inspired by [mromidev/claude-blender-skills](https://github.com/mromidev/claude-blender-skills), which packages the workflows behind specific films. This repo is an independent implementation focused on reusable, asset-free building blocks.

## License

MIT © Momin
