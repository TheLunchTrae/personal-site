"""The bills pasted to the pillar: three designs of our own, printed side by side
on one sheet by rendering them flat."""

import math

import bmesh
import bpy
from nodes import Tree, rgba

# Each design: paper, ink, second ink, and lines of (text, font, size, height, ink).
DESIGNS = [
    ("#cdbf9c", "#1d1512", "#8a1f16", [("ONE NIGHT ONLY", "Teko", 0.13, 1.28, 0), ("The Brass", "Pacifico", 0.2, 1.06, 1), ("OWLS", "Teko", 0.48, 0.76, 0), ("LATE AND LOUD", "Teko", 0.13, 0.45, 1), ("CANAL ROOMS · SAT · 10", "Teko", 0.095, 0.2, 0)]),
    ("#c4b27c", "#231913", "#1d4a47", [("BOXING", "Teko", 0.36, 1.18, 1), ("KID LANTERN", "Teko", 0.2, 0.86, 0), ("v", "Pacifico", 0.13, 0.7, 1), ("IRON MOLLY", "Teko", 0.2, 0.52, 0), ("TWELVE ROUNDS · 25¢", "Teko", 0.1, 0.24, 0)]),
    ("#d2c8b0", "#1a1614", "#7a2c14", [("LOST", "Teko", 0.42, 1.18, 0), ("one black umbrella", "Pacifico", 0.115, 0.9, 1), ("LAST SEEN IN THE RAIN", "Teko", 0.12, 0.66, 0), ("REWARD: A DRY WALK HOME", "Teko", 0.095, 0.3, 0)]),
]


def _flat(name, value):
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    t.output(t.node("ShaderNodeEmission", inputs={"Color": rgba(value)}).outputs[0])
    return mat


def _print_sheet(text_mesh, path):
    main = bpy.context.window.scene if bpy.context.window else bpy.context.scene
    made = []
    for i, (paper, ink, second, lines) in enumerate(DESIGNS):
        sheet = bmesh.new()

        def bar(x0, x1, z0, z1, y, bm):
            bm.faces.new([bm.verts.new((i + x, y, z)) for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))])

        bar(0, 1, 0, 1.45, 0, sheet)
        rules = bmesh.new()
        for x0, x1, z0, z1 in ((0.05, 0.95, 0.05, 0.065), (0.05, 0.95, 1.385, 1.4), (0.05, 0.062, 0.05, 1.4), (0.938, 0.95, 0.05, 1.4), (0.14, 0.86, 0.36, 0.368)):
            bar(x0, x1, z0, z1, -0.01, rules)
        for bm, tone in ((sheet, paper), (rules, second)):
            me = bpy.data.meshes.new("Bill")
            bm.to_mesh(me)
            bm.free()
            me.materials.append(_flat("Bill", tone))
            obj = bpy.data.objects.new("Bill", me)
            main.collection.objects.link(obj)
            made.append(obj)
        for text, font, size, z, tone in lines:
            obj = text_mesh(text, font, size)
            obj.location = (i + 0.5, -0.02, z)
            wide = obj.dimensions.x
            if wide > 0.8:
                obj.scale.x = 0.8 / wide
            obj.data.materials.clear()
            obj.data.materials.append(_flat("Ink", (ink, second)[tone]))
            made.append(obj)
    # Everything else is not built yet, so the scene itself can take the picture.
    camera = bpy.data.objects.new("Press", bpy.data.cameras.new("Press"))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 3
    camera.location = (1.5, -5, 0.725)
    camera.rotation_euler = (math.pi / 2, 0, 0)
    main.collection.objects.link(camera)
    main.camera = camera
    main.render.resolution_x, main.render.resolution_y = 1536, 742
    main.cycles.samples = 8
    main.view_settings.view_transform = "Standard"
    main.render.image_settings.file_format = "PNG"
    main.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    main.view_settings.view_transform = "AgX"
    for obj in [*made, camera]:
        bpy.data.objects.remove(obj)


def paper(text_mesh, path):
    """Old newsprint with the bills printed on it: yellowed, soaked, and rubbed."""
    _print_sheet(text_mesh, path)
    img = bpy.data.images.load(str(path))
    img.pack()
    mat = bpy.data.materials.new("Handbill")
    t = Tree(mat)
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    printed = t.node("ShaderNodeTexImage")
    printed.image = img
    t.set(printed, "Vector", t.node("ShaderNodeUVMap", uv_map="Print").outputs[0])
    blotch = t.noise(pos, 7.0, detail=8.0, roughness=0.65).outputs["Fac"]
    fiber = t.noise(pos, 90.0, detail=6.0, roughness=0.7).outputs["Fac"]
    faded = t.mix_color(t.ramp(fiber, [(0.5, (0, 0, 0, 1)), (0.68, (0.75, 0.75, 0.75, 1))]), printed.outputs["Color"], rgba("#9c8f72"))
    tone = t.mix_color(t.mul(t.ramp(blotch, [(0.4, (0, 0, 0, 1)), (0.65, (1, 1, 1, 1))]), 0.6), faded, rgba("#3a2b1a"))
    tone = t.mix_color(0.3, tone, rgba("#221910"))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 0.6, "Distance": 0.003})
    t.set(bump, "Height", t.add(blotch, t.mul(fiber, 0.4)))
    rough = t.mix_float(t.ramp(blotch, [(0.4, (0, 0, 0, 1)), (0.6, (1, 1, 1, 1))]), 0.6, 0.24)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": rough})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    return mat
