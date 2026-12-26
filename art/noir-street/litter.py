"""What the wind and the market leave on the street: soaked newspapers, some balled up,
leaves in the gutters, bottles, and broken slats."""

import math
import random

import bmesh
import shapes
from materials import _attribute, _new, _step
from mathutils import Matrix, Vector, noise
from nodes import rgba


def newsprint():
    """Wet newspaper. The `Page` layout runs across a sheet and up it, in meters."""
    mat, t = _new("Newsprint")
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    page = t.separate(t.node("ShaderNodeUVMap", uv_map="Page").outputs[0])
    x, y = page[0], page[1]
    column = t.fract(t.math("DIVIDE", x, 0.062))
    in_column = t.mul(_step(t, column, 0.05, 0.08), _step(t, column, 0.95, 0.92))
    line = _step(t, t.abs(t.sub(t.fract(t.math("DIVIDE", y, 0.0048)), 0.5)), 0.2, 0.3)
    words = t.noise(t.combine(t.mul(x, 420.0), t.mul(t.math("FLOOR", t.math("DIVIDE", y, 0.0048)), 7.3)), 1.0, detail=1.0).outputs["Fac"]
    text = t.mul(t.mul(in_column, line), _step(t, words, 0.38, 0.46))
    # Headlines and a picture take whole blocks out of the columns.
    block = t.noise(t.combine(t.math("FLOOR", t.math("DIVIDE", x, 0.124)), t.math("FLOOR", t.math("DIVIDE", y, 0.09))), 3.7, detail=0.0).outputs["Fac"]
    picture = _step(t, block, 0.62, 0.63)
    shade = t.noise(t.combine(t.mul(x, 28.0), t.mul(y, 28.0)), 1.0, detail=3.0).outputs["Fac"]
    letters = t.noise(t.combine(t.mul(x, 75.0), t.mul(t.math("FLOOR", t.math("DIVIDE", y, 0.03)), 5.1)), 1.0, detail=0.0).outputs["Fac"]
    head = t.mul(t.mul(_step(t, block, 0.4, 0.39), _step(t, letters, 0.42, 0.45)), _step(t, t.abs(t.sub(t.fract(t.math("DIVIDE", y, 0.03)), 0.5)), 0.36, 0.33))
    ink = t.math("MAXIMUM", t.math("MAXIMUM", t.mul(text, t.sub(1.0, picture)), head), t.mul(picture, _step(t, shade, 0.35, 0.65)))
    broad = t.noise(pos, 5.0, detail=6.0, roughness=0.6).outputs["Fac"]
    fine = t.noise(pos, 40.0, detail=4.0, roughness=0.6).outputs["Fac"]
    paper = t.mix_color(_step(t, broad, 0.35, 0.7), rgba("#8f8468"), rgba("#5f5542"))
    tone = t.mix_color(t.mul(ink, 0.8), paper, rgba("#17130f"))
    tone = t.mix_color(t.mul(_step(t, fine, 0.52, 0.66), 0.55), tone, rgba("#241c14"))
    bsdf = t.principled(**{"Base Color": tone, "Roughness": t.mix_float(_step(t, broad, 0.4, 0.62), 0.55, 0.24)})
    t.output(bsdf.outputs[0])
    return mat


def scraps():
    """Small things, each face carrying its own `tint`."""
    mat, t = _new("Scraps")
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    fine = t.noise(pos, 60.0, detail=5.0, roughness=0.65).outputs["Fac"]
    tint = t.node("ShaderNodeAttribute", attribute_name="tint").outputs["Vector"]
    tone = t.mix_color(t.mul(_step(t, fine, 0.4, 0.68), 0.6), tint, rgba("#120d09"))
    t.output(t.principled(**{"Base Color": tone, "Roughness": t.mix_float(_attribute(t, "gloss"), 0.45, 0.12)}).outputs[0])
    return mat


def sheet(bm, at, wide, tall, crumple, seed):
    """One soaked page: it clings where it lies flat, and stands up in creases where it was folded."""
    layer = bm.loops.layers.uv.get("Page") or bm.loops.layers.uv.new("Page")
    own = shapes._uv(bm)
    nx, ny = 26, 20
    shift = Vector((seed * 7.1, seed * 3.3, 0))
    grid = []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = (i / nx - 0.5) * wide, (j / ny - 0.5) * tall
            p = Vector((x, y, 0))
            creases = abs(noise.noise((p + shift) * 7.0)) + 0.5 * abs(noise.noise((p + shift) * 17.0))
            swell = 0.5 + 0.5 * noise.noise((p + shift) * 3.0 + Vector((9, 0, 0)))
            edge = max(abs(i / nx - 0.5), abs(j / ny - 0.5)) * 2
            lift = crumple * (0.055 * creases * swell + 0.05 * swell * max(0, edge - 0.6))
            tear = 0.012 * noise.noise((p + shift) * 40) if edge == 1 else 0
            pull = 1 - 0.16 * crumple * swell
            grid.append(bm.verts.new(at @ Vector((x * pull + tear, y * pull + tear, 0.009 + lift))))
    for j in range(ny):
        for i in range(nx):
            corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            face = bm.faces.new([grid[b * (nx + 1) + a] for a, b in corners])
            for corner, (a, b) in zip(face.loops, corners):
                corner[own].uv = (a / nx * wide, b / ny * tall)
                corner[layer].uv = (a / nx * wide + seed, b / ny * tall + seed * 0.37)


def ball(bm, at, radius, seed):
    """A page someone balled up and threw."""
    layer = bm.loops.layers.uv.get("Page") or bm.loops.layers.uv.new("Page")
    rings = []
    for j in range(1, 12):
        a = math.pi * j / 12
        ring = []
        for i in range(18):
            b = math.tau * i / 18
            way = Vector((math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), -math.cos(a)))
            r = radius * (0.78 + 0.6 * abs(noise.noise(way * 2.1 + Vector((seed, 0, 0)))) + 0.25 * abs(noise.noise(way * 5 + Vector((0, seed, 0)))))
            ring.append(at @ (way * r + Vector((0, 0, radius * 0.72))))
        rings.append(ring)
    first = len(bm.faces)
    shapes.skin(bm, rings)
    bm.faces.ensure_lookup_table()
    own = shapes._uv(bm)
    for face in bm.faces[first:]:
        for corner in face.loops:
            corner[layer].uv = corner[own].uv + Vector((seed, 0))


def leaf(bm, at, size, curl):
    points = [(0, -1.0, 0), (0.5, -0.3, 1), (0.42, 0.45, 1), (0, 1.0, 0.3), (-0.42, 0.45, 1), (-0.5, -0.3, 1)]
    verts = [bm.verts.new(at @ (Vector((x, y, curl * z)) * size + Vector((0, 0, 0.004)))) for x, y, z in points]
    layer = shapes._uv(bm)
    for order in ((0, 1, 2, 3), (0, 3, 4, 5)):
        face = bm.faces.new([verts[k] for k in order])
        for corner, k in zip(face.loops, order):
            corner[layer].uv = (points[k][0] * size, points[k][1] * size)


def litter(clear, walk_top, curb):
    """Scatters it all. `clear(x, y)` says whether a place on the ground is free."""
    rnd = random.Random(19)
    pages = bmesh.new()

    def spot(x, y, z=0.0):
        return Matrix.Translation((x, y, z)) @ Matrix.Rotation(rnd.uniform(0, math.tau), 4, "Z")

    left = 15
    while left:
        x, y = rnd.uniform(-8.6, 8.6), rnd.uniform(-4, 27)
        if not clear(x, y):
            continue
        left -= 1
        spread = rnd.random() < 0.35
        sheet(pages, spot(x, y), 0.74 if spread else 0.37, 0.55, rnd.choice((0.25, 0.4, 0.8, 1.3)), rnd.uniform(0, 40))
    for x, y in ((-7.7, 1.2), (6.9, 2.4), (-3.1, 9.8), (8.4, 13.0), (1.9, 8.3)):
        ball(pages, spot(x, y), rnd.uniform(0.045, 0.075), rnd.uniform(0, 40))
    made = [shapes.finished("Papers", pages, newsprint(), 50, closed=False)]

    bits = bmesh.new()
    tint = bits.faces.layers.float_vector.new("tint")
    gloss = bits.faces.layers.float.new("gloss")
    shapes._uv(bits)

    def dye(first, value, shine):
        bits.faces.ensure_lookup_table()
        for face in bits.faces[first:]:
            face[tint], face[gloss] = rgba(value)[:3], shine

    for _ in range(420):
        # Leaves wash along the gutters and catch at the curbs.
        side = rnd.choice((-1, 1))
        x = side * (curb - 0.06 - abs(rnd.gauss(0, 0.22))) if rnd.random() < 0.75 else rnd.uniform(-curb, curb)
        y = rnd.uniform(-8, 36)
        if abs(x) < curb and clear(x, y):
            first = len(bits.faces)
            tilt = Matrix.Rotation(rnd.uniform(-0.3, 0.3), 4, "X")
            leaf(bits, spot(x, y, 0.006) @ tilt, rnd.uniform(0.022, 0.045), rnd.uniform(-0.05, 0.35))
            dye(first, rnd.choice(("#5a3414", "#6e4a1a", "#3e2410", "#75551f", "#4a2c12")), 0.5)
    for x, y, z in ((-10.6, 5.1, walk_top), (-10.75, 5.3, walk_top), (10.7, 9.2, walk_top), (-8.9, 2.7, 0.0), (8.95, 5.9, 0.0), (10.6, 1.1, walk_top)):
        first = len(bits.faces)
        bottle = [(0.0, 0.004), (0.034, 0.0), (0.037, 0.01), (0.037, 0.15), (0.03, 0.18), (0.014, 0.205), (0.013, 0.262), (0.016, 0.264), (0.016, 0.276), (0.01, 0.276), (0.0, 0.25)]
        lying = Matrix.Translation((0, 0, 0.037)) @ Matrix.Rotation(math.pi / 2, 4, "X") if rnd.random() < 0.7 else Matrix.Identity(4)
        shapes.lathe(bits, bottle, spot(x, y, z) @ lying, 20)
        dye(first, rnd.choice(("#16230f", "#2c1708", "#1a2a1c")), 1.0)
    for x, y in ((-6.9, 6.4), (-6.5, 6.9), (7.6, 4.0), (5.2, 11.4), (-8.2, 16.6), (-7.9, 16.9)):
        first = len(bits.faces)
        long = rnd.uniform(0.35, 0.95)
        shapes.block(bits, (0, 0, 0.016), (long, rnd.uniform(0.07, 0.11), 0.014), 0.003, spot(x, y) @ Matrix.Rotation(rnd.uniform(-0.03, 0.03), 4, "Y"), 2)
        dye(first, rnd.choice(("#4a3524", "#5c4630", "#382818")), 0.25)
    made.append(shapes.finished("Scraps", bits, scraps(), 40, closed=False))
    for obj in made:
        obj["bake"], obj["laid_out"] = "Props", "rectangles"
