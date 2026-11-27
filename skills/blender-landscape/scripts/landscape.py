"""Procedural landscape: terrain, water, scattered trees and rocks, physical sky and haze, static shot or fly-over.

    python brun.py landscape.py -- --terrain hills --time sunset --trees 400 --out renders/valley
    python brun.py landscape.py -- --terrain mountains --time morning --fog 0.006 --flyover 8 --aspect 21:9
    python brun.py landscape.py -- --terrain dunes --time noon --trees 0 --rocks 60 --water none

Everything is generated from --seed, so the same seed always gives the same world. No assets needed.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender-core" / "scripts"))
import bstudio as bs  # noqa: E402

bpy = bs.bpy

TERRAINS = {  # noise size, height, detail, grass colour, rock colour, ground colour
    "hills":     dict(scale=45.0, height=14.0, depth=4, grass="#5d8a3a", rock="#7a7266", low="#9a8b5e"),
    "mountains": dict(scale=80.0, height=30.0, depth=5, grass="#4f6f37", rock="#6f6a64", low="#7f7a5a", snow=True, ridged=True),
    "dunes":     dict(scale=30.0, height=8.0, depth=2, grass="#d8b47a", rock="#c49a5e", low="#e2c28d"),
    "plains":    dict(scale=80.0, height=4.0, depth=3, grass="#6f9a3e", rock="#7f776a", low="#8f9a52"),
}
TIMES = {  # sun elevation°, sun rotation°, sky strength, sun strength, sun temperature K
    # The physical sky is very bright in absolute units, so its strength is kept low; the sun lamp does the key light.
    "dawn":    (3, 80, 0.12, 1.6, 2600),
    "morning": (18, 120, 0.10, 2.6, 4500),
    "noon":    (60, 160, 0.08, 3.2, 5800),
    "sunset":  (4, 250, 0.12, 1.8, 2400),
    "golden":  (9, 230, 0.10, 2.4, 3200),
}


def terrain(t, size, seed):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=256, y_subdivisions=256, size=size)
    land = bpy.context.object
    land.name = "Terrain"
    if t.get("ridged"):
        tex = bpy.data.textures.new("TerrainNoise", "MUSGRAVE")
        tex.musgrave_type = "RIDGED_MULTIFRACTAL"
        tex.noise_scale = t["scale"]
        tex.octaves = t["depth"]
        tex.offset, tex.gain = 1.0, 2.0
        tex.noise_intensity = 0.45
    else:
        tex = bpy.data.textures.new("TerrainNoise", "CLOUDS")
        tex.noise_scale = t["scale"]
        tex.noise_depth = t["depth"]
        tex.noise_basis = "BLENDER_ORIGINAL"
    d = land.modifiers.new("Displace", "DISPLACE")
    d.texture = tex
    d.strength = t["height"]
    d.mid_level = 0.5
    d.texture_coords = "GLOBAL"
    tex_offset = bs.empty("NoiseOffset", ((seed * 37.1) % 500, (seed * 91.7) % 500, 0))
    d.texture_coords = "OBJECT"
    d.texture_coords_object = tex_offset
    land.modifiers.new("Smooth", "SUBSURF").levels = 1
    for p in land.data.polygons:
        p.use_smooth = True
    land.data.materials.append(terrain_material(t))
    bpy.context.view_layer.update()
    return land


def terrain_material(t):
    """Height + slope based shading: low ground → grass → rock on steep slopes → snow on peaks."""
    m = bpy.data.materials.new("TerrainMat")
    if hasattr(m, "use_nodes"):
        m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.9
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    nsep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], nsep.inputs[0])

    # height ramp: low → grass (→ snow)
    hmap = nt.nodes.new("ShaderNodeMapRange")
    hmap.inputs["From Min"].default_value = -t["height"] * 0.3
    hmap.inputs["From Max"].default_value = t["height"] * 0.6
    nt.links.new(sep.outputs["Z"], hmap.inputs["Value"])
    hramp = nt.nodes.new("ShaderNodeValToRGB")
    el = hramp.color_ramp.elements
    el[0].position, el[0].color = 0.15, bs.hex_color(t["low"])
    el[1].position, el[1].color = 0.4, bs.hex_color(t["grass"])
    if t.get("snow"):
        e = el.new(0.62)
        e.color = bs.hex_color(t["rock"])
        e = el.new(0.72)
        e.color = bs.hex_color("#f4f6f8")
    nt.links.new(hmap.outputs[0], hramp.inputs[0])

    # noise variation so large areas aren't flat colour
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.35
    vary = nt.nodes.new("ShaderNodeMixRGB")
    vary.blend_type = "MULTIPLY"
    vary.inputs["Fac"].default_value = 0.25
    nt.links.new(hramp.outputs[0], vary.inputs[1])
    nt.links.new(noise.outputs["Color"], vary.inputs[2])

    # slope: steep faces → rock
    slope = nt.nodes.new("ShaderNodeMapRange")
    slope.inputs["From Min"].default_value = 0.72
    slope.inputs["From Max"].default_value = 0.88
    slope.inputs["To Min"].default_value = 1.0
    slope.inputs["To Max"].default_value = 0.0
    nt.links.new(nsep.outputs["Z"], slope.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.inputs[2].default_value = bs.hex_color(t["rock"])
    nt.links.new(slope.outputs[0], mix.inputs["Fac"])
    nt.links.new(vary.outputs[0], mix.inputs[1])
    nt.links.new(mix.outputs[0], bsdf.inputs["Base Color"])
    return m


def tree_proto(kind, rng, mats):
    """Low-poly tree prototypes (instanced later)."""
    if kind == "pine":
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=0.9, depth=3.2, location=(0, 0, 2.4))
        crown = bpy.context.object
        bs.assign(crown, mats["pine"])
    else:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.1, location=(0, 0, 2.4))
        crown = bpy.context.object
        crown.scale = (1, 1, 1.2)
        bs.assign(crown, mats["leaf"])
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.12, depth=1.6, location=(0, 0, 0.8))
    trunk = bpy.context.object
    bs.assign(trunk, mats["bark"])
    bpy.ops.object.select_all(action="DESELECT")
    crown.select_set(True)
    trunk.select_set(True)
    bpy.context.view_layer.objects.active = crown
    bpy.ops.object.join()
    proto = bpy.context.object
    proto.name = f"Tree_{kind}"
    return proto


def rock_proto(i, mat):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.6)
    r = bpy.context.object
    r.name = f"Rock_{i}"
    tex = bpy.data.textures.new(f"RockNoise{i}", "VORONOI")
    tex.noise_scale = 0.5
    d = r.modifiers.new("Displace", "DISPLACE")
    d.texture = tex
    d.strength = 0.35
    r.scale = (1, 0.8, 0.55)
    bs.assign(r, mat)
    return r


def scatter(protos, land, count, rng, area, max_slope=0.8, min_z=None, max_z=None, scale=(0.7, 1.3), sink=0.1):
    """Drop instances onto the terrain with ray casts; skip steep slopes and water."""
    deps = bpy.context.evaluated_depsgraph_get()
    land_eval = land.evaluated_get(deps)
    inv = land.matrix_world.inverted()
    coll = bpy.data.collections.new("Scatter")
    bpy.context.scene.collection.children.link(coll)
    placed, tries = 0, 0
    while placed < count and tries < count * 8:
        tries += 1
        x, y = rng.uniform(-area, area), rng.uniform(-area, area)
        hit, loc, nor, _ = land_eval.ray_cast(inv @ bs.Vector((x, y, 500)), bs.Vector((0, 0, -1)))
        if not hit or nor.z < max_slope:
            continue
        loc = land.matrix_world @ loc
        if (min_z is not None and loc.z < min_z) or (max_z is not None and loc.z > max_z):
            continue
        src = rng.choice(protos)
        inst = bpy.data.objects.new(f"{src.name}_inst", src.data)  # linked duplicate = cheap
        coll.objects.link(inst)
        sc = rng.uniform(*scale)
        inst.scale = (sc, sc, sc * rng.uniform(0.9, 1.15))
        inst.rotation_euler = (rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), rng.uniform(0, 6.283))
        inst.location = (loc.x, loc.y, loc.z - sink)
        placed += 1
    for p in protos:
        p.hide_render = p.hide_viewport = True
    return placed


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--terrain", default="hills", choices=sorted(TERRAINS))
    p.add_argument("--time", default="golden", choices=sorted(TIMES))
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--size", type=float, default=320, help="terrain size in metres")
    p.add_argument("--water", default="lake", choices=["lake", "none"])
    p.add_argument("--trees", type=int, default=600)
    p.add_argument("--tree-kind", default="mixed", choices=["mixed", "pine", "round"])
    p.add_argument("--rocks", type=int, default=40)
    p.add_argument("--fog", type=float, default=0.003, help="volumetric haze density (0 = off)")
    p.add_argument("--flyover", type=float, default=0, help="fly-over length in seconds (0 = still)")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--aspect", default="16:9", choices=sorted(bs.ASPECTS))
    p.add_argument("--res", type=int, default=1920, help="long side in px")
    p.add_argument("--quality", default="preview", choices=sorted(bs.QUALITY))
    p.add_argument("--out", default="renders/landscape")
    p.add_argument("--save-blend", action="store_true")
    a = bs.parse_args(p)

    rng = bs.seeded(a.seed)
    t = TERRAINS[a.terrain]
    frames = max(1, int(a.flyover * a.fps))
    bs.reset(fps=a.fps, frames=frames, aspect=a.aspect, long_side=a.res)
    bs.render_quality(a.quality)
    s = bpy.context.scene
    s.cycles.max_bounces = min(s.cycles.max_bounces, 6)

    elev, rot, sky_k, sun_k, temp = TIMES[a.time]
    sky = bs.world_sky(elev, rot, strength=sky_k)
    if hasattr(sky, "sun_disc"):
        sky.sun_disc = False  # the sun lamp provides the sun; avoid double sun
    bs.sun("Sun", elevation=elev, rotation=rot, strength=sun_k, temp=temp)

    land = terrain(t, a.size, a.seed)
    # far ground beyond the terrain so the world doesn't end in a hard edge on the horizon
    bpy.ops.mesh.primitive_plane_add(size=a.size * 12, location=(0, 0, -t["height"] * 0.3))
    bs.assign(bpy.context.object, bs.material("FarGround", t["grass"], roughness=0.95))
    if a.fog > 0:
        # bounded haze box (a world volume would block the sun and sky completely)
        bs.fog_box(size=(a.size * 3, a.size * 3, t["height"] * 2 + 40), density=a.fog * (0.5 if t.get("snow") else 1.0),
                   color="#d8dee6" if a.time in ("noon", "morning") else "#f2cfaa")
    water_z = -t["height"] * 0.18
    if a.water == "lake":
        bpy.ops.mesh.primitive_plane_add(size=a.size, location=(0, 0, water_z))
        bs.assign(bpy.context.object, bs.material("Water", "#1d4e63", roughness=0.04, transmission=0.0, coat=1.0))

    mats = {"pine": bs.material("Pine", "#2f5a32", roughness=0.8), "leaf": bs.material("Leaf", "#5d8b34", roughness=0.75),
            "bark": bs.material("Bark", "#5a3f2a", roughness=0.9)}
    kinds = {"mixed": ["pine", "pine", "round"], "pine": ["pine"], "round": ["round"]}[a.tree_kind]
    protos = [tree_proto(k, rng, mats) for k in kinds]
    snow_line = t["height"] * 0.45 if t.get("snow") else None
    n_trees = scatter(protos, land, a.trees, rng, a.size * 0.3, max_slope=0.85,
                      min_z=water_z + 0.3 if a.water == "lake" else None, max_z=snow_line) if a.trees else 0
    rock_mat = bs.material("Rock", t["rock"], roughness=0.85)
    rocks = [rock_proto(i, rock_mat) for i in range(3)]
    n_rocks = scatter(rocks, land, a.rocks, rng, a.size * 0.3, max_slope=0.5, scale=(0.6, 2.4), sink=0.25) if a.rocks else 0
    bs.log(f"placed {n_trees} trees, {n_rocks} rocks")

    # camera: find a viewpoint above the terrain looking across it
    h = t["height"]
    start = bs.Vector((-a.size * 0.1, -a.size * 0.32, h * (1.4 if t.get("ridged") else 0.9) + 8))
    look = bs.empty("LookAt", (a.size * 0.02, a.size * 0.05, h * 0.1))
    cam = bs.camera("Camera", tuple(start), look, lens=30, fstop=16)
    cam.data.clip_end = a.size * 4
    if a.flyover:
        cam.keyframe_insert("location", frame=1)
        cam.location = start + bs.Vector((a.size * 0.1, a.size * 0.12, h * 0.1 + 2))
        cam.keyframe_insert("location", frame=frames)
        bs.ease_keys(cam, "EASE_IN_OUT")
        look.keyframe_insert("location", frame=1)
        look.location = look.location + bs.Vector((a.size * 0.06, a.size * 0.06, 0))
        look.keyframe_insert("location", frame=frames)
        bs.ease_keys(look, "EASE_IN_OUT")

    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    s.frame_set(1)
    result = {"still": bs.render_still(str(out / "still.png")), "video": None}
    if a.flyover:
        fdir = bs.render_frames(str(out / "frames"))
        result["video"] = bs.encode_mp4(str(fdir), str(out / "flyover.mp4"), a.fps)
    if a.save_blend:
        bs.save_blend(str(out / "scene.blend"))
    print(json.dumps(result, default=str))


if __name__ == "__main__":
    main()
