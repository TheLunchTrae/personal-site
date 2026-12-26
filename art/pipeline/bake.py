"""Bakes a scene's light into textures.

blender-python bake.py <scene> <draft|full> [atlas...]

Each atlas in scene.json gathers the objects tagged with its name into one
mesh with a fresh UV layout. Every pass bakes from above the surface, never
from a camera, so the result holds wherever the camera goes:

- <atlas>.exr: diffuse and emitted light. Gloss is left out: it depends on
  where the viewer stands, so the web scene draws reflections live.
- <atlas>_roughness.exr and <atlas>_reflectance.exr: what those live
  reflections need. Reflectance is the surface seen straight on.
- <atlas>_albedo.exr and <atlas>_normal.exr: guides for develop.py's denoiser.
  The normals are in tangent space, as glTF has them, for the web scene to use too.

- <atlas>_open.exr: how open each spot is to its surroundings, for the atlases
  that scene.json lists under close.

The joined scene is saved as baked.blend before the first bake. Naming atlases
bakes only those again, into the layout baked.blend already has.
"""

import math
import sys
import time

import bpy
import numpy as np
import workspace

# How far off something can be, in meters, and still shut out a close surface's reflections.
REACH = 0.25
LIGHT = {"DIFFUSE", "TRANSMISSION", "EMIT", "DIRECT", "INDIRECT"}


def select_only(objs):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def join_atlas(name):
    objs = [o for o in bpy.data.objects if o.type == "MESH" and o.get("bake") == name]
    if not objs:
        sys.exit(f"No mesh is tagged for the atlas {name}.")
    if len({o.get("laid_out") for o in objs}) > 1:
        sys.exit(f"Give every mesh of the atlas {name} the same laid_out: {[o.name for o in objs if 'laid_out' not in o]} have none.")
    select_only(objs)
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = f"Baked_{name}"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj


def weigh(mesh):
    """Scales each face's place in the layout by its "texels" attribute."""
    weights = mesh.attributes.get("texels")
    if weights is None:
        return
    weight = np.empty(len(mesh.polygons), dtype=np.float32)
    weights.data.foreach_get("value", weight)
    corners = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("loop_total", corners)
    uv = np.empty(len(mesh.loops) * 2, dtype=np.float32)
    mesh.uv_layers["Bake"].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2) * np.repeat(np.where(weight > 0, weight, 1), corners)[:, None]
    mesh.uv_layers["Bake"].data.foreach_set("uv", uv.ravel())


def unwrap(obj):
    """Lays the mesh out in a layer named Bake. A mesh marked "unwrapped" brings its
    own, and one marked "laid_out" brings islands that only need packing: every
    surface gets texels by its size, times the faces' "texels" attribute where one
    is above 0. Other layers stay, for the materials that read them."""
    layers = obj.data.uv_layers
    if "Bake" not in layers:
        layers.new(name="Bake")
    layers.active = layers["Bake"]
    layers["Bake"].active_render = True
    if "unwrapped" in obj:
        return
    select_only([obj])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    if "laid_out" in obj:
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.average_islands_scale()
        bpy.ops.object.mode_set(mode="OBJECT")
        weigh(obj.data)
        bpy.ops.object.mode_set(mode="EDIT")
        # Close packing takes too long for the thousands of rectangles in a wall, and gains nothing there.
        shape, margin = ("AABB", 0.0005) if obj["laid_out"] == "rectangles" else ("CONCAVE", 0.0012)
        bpy.ops.uv.pack_islands(udim_source="CLOSEST_UDIM", rotate=True, margin_method="FRACTION", margin=margin, shape_method=shape)
        bpy.ops.object.mode_set(mode="OBJECT")
        return
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.002, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(udim_source="CLOSEST_UDIM", rotate=True, margin_method="FRACTION", margin=0.003, shape_method="AABB")
    bpy.ops.object.mode_set(mode="OBJECT")


def bake_pass(obj, path, kind, size, samples, **settings):
    img = bpy.data.images.new(path.stem, size, size, float_buffer=True, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    targets = []
    for slot in obj.material_slots:
        nodes = slot.material.node_tree.nodes
        target = nodes.new("ShaderNodeTexImage")
        target.image = img
        nodes.active = target
        targets.append((nodes, target))
    scene = bpy.context.scene
    scene.cycles.samples = samples
    scene.render.bake.view_from = "ABOVE_SURFACE"
    scene.render.bake.margin = 6
    scene.render.bake.margin_type = "EXTEND"
    select_only([obj])
    started = time.time()
    bpy.ops.object.bake(type=kind, **settings)
    print(f"baked {path.stem} at {size}px, {samples} samples, in {time.time() - started:.0f}s", flush=True)
    img.filepath_raw = str(path)
    img.file_format = "OPEN_EXR"
    img.save()
    bpy.data.images.remove(img)
    for nodes, target in targets:
        nodes.remove(target)


def main():
    space = workspace.Workspace(sys.argv[1])
    quality = workspace.QUALITIES[sys.argv[2]]
    atlases = space.config["atlases"]
    again = sys.argv[3:]
    scene = workspace.open_blend(space.baked if again else space.built)
    scene.cycles.use_denoising = False
    if not again:
        for name in atlases:
            unwrap(join_atlas(name))
        bpy.ops.wm.save_as_mainfile(filepath=str(space.baked))
    out = space.folder("bake")
    for name in again or atlases:
        obj = bpy.data.objects[f"Baked_{name}"]
        size = int(quality.atlas * atlases[name])
        bake_pass(obj, out / f"{name}.exr", "COMBINED", size, quality.light, pass_filter=LIGHT)
        bake_pass(obj, out / f"{name}_albedo.exr", "DIFFUSE", size, 4, pass_filter={"COLOR"})
        bake_pass(obj, out / f"{name}_normal.exr", "NORMAL", size, 4, normal_space="TANGENT")
        bake_pass(obj, out / f"{name}_roughness.exr", "ROUGHNESS", size, 4)
        bake_pass(obj, out / f"{name}_reflectance.exr", "GLOSSY", size, 4, pass_filter={"COLOR"})
        if name in space.config["close"]:
            scene.world.light_settings.distance = REACH
            bake_pass(obj, out / f"{name}_open.exr", "AO", size, quality.light)


main()
