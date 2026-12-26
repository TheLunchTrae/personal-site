"""Exports the baked scene's geometry to scene.glb: blender-python export.py <scene>

Meshes tagged for an atlas get one material, named after it, that web.mjs puts
the textures on. Other meshes keep their names and materials, for the web
scene to draw live, except those tagged Backdrop, which panorama.py draws, and
RenderOnly. A material whose node tree glTF can't carry is exported in the flat
color its flat_color property records.
"""

import sys

import bpy
import workspace

space = workspace.Workspace(sys.argv[1])
workspace.open_blend(space.baked)

for obj in list(bpy.data.objects):
    if obj.type != "MESH" or obj.get("bake") in {"RenderOnly", "Backdrop"}:
        bpy.data.objects.remove(obj)

for name in space.config["atlases"]:
    mesh = bpy.data.objects[f"Baked_{name}"].data
    for layer in [layer.name for layer in mesh.uv_layers if layer.name != "Bake"]:
        mesh.uv_layers.remove(mesh.uv_layers[layer])
    mesh.materials.clear()
    mesh.materials.append(bpy.data.materials.new(f"Baked_{name}"))
    mesh.polygons.foreach_set("material_index", [0] * len(mesh.polygons))

for mat in bpy.data.materials:
    if "flat_color" not in mat:
        continue
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    base = bsdf.inputs["Base Color"]
    for link in list(base.links):
        mat.node_tree.links.remove(link)
    base.default_value = tuple(mat["flat_color"])

bpy.ops.export_scene.gltf(
    filepath=str(space.out / "scene.glb"),
    export_format="GLB",
    export_apply=True,
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
    export_yup=True,
    export_extras=True,
)
