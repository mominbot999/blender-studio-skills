# Contributing

Thanks for helping! New skills, rigs, materials, terrains and fixes for other Blender versions are all welcome.

## Setup

```bash
git clone https://github.com/<you>/blender-studio-skills.git
cd blender-studio-skills
pip install bpy numpy pillow        # or have Blender 4.2+ installed (brun.py finds it)
python tests/test_bridge.py
python tests/smoke.py
```

## Guidelines

- **Use `bstudio`.** Put anything reusable (a light rig, a material preset, a camera move) in `skills/blender-core/scripts/bstudio.py` with a docstring, and call it from skill scripts.
- **Idempotent scripts.** Every scene script starts with `bs.reset(...)` and builds everything from scratch, driven by CLI options and a seed.
- **No downloaded assets** in the default path. Optional `--model`/`--svg`/`--hdri` inputs are fine.
- **Show your result.** Add a draft render (and a contact sheet for animations) to the PR description.
- **Test on your Blender version** and mention it in the PR. If you hit an API difference, handle it in `bstudio` (look at `fcurves()` and `world_sky()` for examples).
- **Add a smoke case** in `tests/smoke.py` for new skills (tiny resolution, draft quality).

## New skill checklist

1. `skills/blender-<name>/SKILL.md` with a clear `description` (when to use it), quick start, options table, workflow and quality checks.
2. `skills/blender-<name>/scripts/<name>.py` with `argparse` options and a JSON line of outputs at the end.
3. A smoke test case and a README row + image.

Be kind and constructive in reviews.
