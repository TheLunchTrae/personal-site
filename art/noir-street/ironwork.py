"""Rolled, riveted, and wrought ironwork, and its weathered paint.

A `Yard` gathers a structure's parts by material, drops what no one on the street
can see, and gives what they come close to a larger share of the texture.
"""

import math

import bmesh
import bpy
import numpy as np
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from nodes import Tree, rgba

UP = Vector((0, 0, 1))
# Where someone on the street can stand, from the plaza to the quay, and the perch the
# viaduct is seen from. The heights below the ground are for what the puddles mirror.
EYES = [Vector((x, y, z)) for x in (-9.0, -3.0, 3.0, 9.0) for y in (-4.0, 7.0, 16.0, 21.0, 25.5, 30.0, 34.0, 37.0) for z in (2.2, -2.5)]
EYES += [Vector((x, y, 5.5)) for x in (-9.0, -4.0, 3.0, 9.0) for y in (4.0, 14.0, 20.0)]


# ------------------------------------------------------------------ sections
def angle(leg, thick, other=None):
    """An L, its corner at the origin and its legs along x and y."""
    other = other or leg
    f = thick * 0.45
    return [(0, 0), (leg, 0), (leg, thick - f), (leg - f, thick), (thick, thick), (thick, other - f), (thick - f, other), (0, other)]


def channel(deep, flange, thick):
    """A C, its back along x and its flanges along +y."""
    h = deep / 2
    return [(-h, 0), (h, 0), (h, flange), (h - thick, flange), (h - thick, thick), (thick - h, thick), (thick - h, flange), (-h, flange)]


def beam(deep, wide, web, flange):
    """An I, its web along y."""
    h, w, t = deep / 2, wide / 2, web / 2
    half = [(-w, -h), (w, -h), (w, flange - h), (t, flange * 1.5 - h), (t, h - flange * 1.5), (w, h - flange)]
    return half + [(w, h), (-w, h), (-w, h - flange), (-t, h - flange * 1.5), (-t, flange * 1.5 - h), (-w, flange - h)]


def flat(wide, thick):
    w, t = wide / 2, thick / 2
    return [(-w, -t), (w, -t), (w, t), (-w, t)]


def timber(wide, tall, chamfer=0.012):
    w, t, c = wide / 2, tall / 2, chamfer
    return [(-w + c, -t), (w - c, -t), (w, -t + c), (w, t - c), (w - c, t), (-w + c, t), (-w, t - c), (-w, -t + c)]


def bar(bm, section, a, b, side=UP):
    """Rolls a section, whose x runs along `side`, from a to b."""
    a, b = Vector(a), Vector(b)
    along = (b - a).normalized()
    side = Vector(side)
    x = (side - along * side.dot(along)).normalized()
    y = along.cross(x)
    shapes.skin(bm, [[end + x * p + y * q for p, q in section] for end in (a, b)])


def angle_bar(bm, a, b, one, other, leg, thick, wide=None):
    """An L from a to b, its corner on that line and its legs toward `one` and `other`."""
    if (Vector(b) - Vector(a)).cross(Vector(one)).dot(Vector(other)) < 0:
        a, b = b, a
    bar(bm, angle(leg, thick, wide), a, b, one)


def pipe(bm, points, radius, segments=10):
    """A round bar or pipe through a line of points."""
    points = [Vector(p) for p in points]
    rings, side = [], None
    for i, p in enumerate(points):
        ahead = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        side = ahead.orthogonal().normalized() if side is None else (side - ahead * side.dot(ahead)).normalized()
        up = ahead.cross(side)
        r = radius(i / (len(points) - 1)) if callable(radius) else radius
        rings.append([p + (side * math.cos(a) + up * math.sin(a)) * r for a in (2 * math.pi * k / segments for k in range(segments))])
    shapes.skin(bm, rings)


def ball(bm, at, radius, segments=10):
    """A cast ball, laid out from its two poles."""
    shapes.lathe(bm, [(radius * math.sin(a), -radius * math.cos(a)) for a in (math.pi * k / 5 for k in range(6))], Matrix.Translation(at), segments)


def plate(bm, outline, thick, at, edge=0.0):
    """A plate cut to an outline of (x, y) points, standing on the plane z = 0 of `at`."""
    if not edge:
        shapes.skin(bm, [[at @ Vector((x, y, z)) for x, y in outline] for z in (0, thick)])
        return
    points = [Vector(p) for p in outline]
    inner = []
    for i, p in enumerate(points):
        before, after = (p - points[i - 1]).normalized(), (points[(i + 1) % len(points)] - p).normalized()
        turn = Vector((-before.y - after.y, before.x + after.x))
        inner.append(p + turn * (edge / max(0.3, 1 + before.dot(after))))
    shapes.skin(bm, [[at @ Vector((*p, z)) for p in ring] for ring, z in ((points, 0), (points, thick - edge), (inner, thick))])


def layout(bm):
    """The layer that holds a mesh's texture layout."""
    return bm.loops.layers.uv.get(S.LAYOUT) or bm.loops.layers.uv.new(S.LAYOUT)


def rivets(bm, spots, out, radius=0.019, sides=5):
    """Domed heads on a surface that faces `out`, each laid out as seen from above."""
    layer = layout(bm)
    out = Vector(out).normalized()
    x = out.orthogonal().normalized()
    y = out.cross(x)
    for i, spot in enumerate(spots):
        spot = Vector(spot)
        rings = []
        for reach, height in ((1.0, 0.0), (0.72, 0.56)):
            rings.append([(bm.verts.new(spot + (x * math.cos(a) + y * math.sin(a)) * radius * reach + out * radius * height), (radius * reach * 1.25 * math.cos(a) + i, radius * reach * 1.25 * math.sin(a))) for a in (2 * math.pi * k / sides for k in range(sides))])
        low, high = rings
        for k in range(sides):
            n = (k + 1) % sides
            ring = [low[k], low[n], high[n], high[k]]
            for loop, (_, uv) in zip(bm.faces.new([v for v, _ in ring]).loops, ring):
                loop[layer].uv = uv
        for loop, (_, uv) in zip(bm.faces.new([v for v, _ in high]).loops, high):
            loop[layer].uv = uv


def spare(bm, share):
    """Asks for this share of the texture for the faces that have not asked yet."""
    layer = bm.faces.layers.float.get("texels") or bm.faces.layers.float.new("texels")
    for face in bm.faces:
        face[layer] = face[layer] or share


def between(a, b, spacing, inset=0.0):
    """Points spaced evenly along a line, for a row of rivets."""
    a, b = Vector(a), Vector(b)
    long = (b - a).length
    if inset:
        a, b = a.lerp(b, inset / long), b.lerp(a, inset / long)
    count = max(1, round((b - a).length / spacing))
    return [a.lerp(b, k / count) for k in range(count + 1)]


def sag(a, b, drop, steps):
    """Points along a cable hung from a to b, lowest in the middle by `drop`."""
    a, b = Vector(a), Vector(b)
    return [a.lerp(b, k / steps) - UP * drop * 4 * (k / steps) * (1 - k / steps) for k in range(steps + 1)]


def strap(bm, points, wide, thick, face):
    """A flat bar bent through a line of points: `face` is what its broad side looks toward."""
    points = [Vector(p) for p in points]
    face = Vector(face).normalized()
    rings = []
    for i, p in enumerate(points):
        ahead = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        across = face.cross(ahead).normalized()
        rings.append([p + across * u * wide / 2 + face * v * thick / 2 for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    shapes.skin(bm, rings)


def chain(bm, points, wire, pitch):
    """Links along a line of points, each turned a quarter from the last."""
    points = [Vector(p) for p in points]
    lengths = [0.0]
    for a, b in zip(points, points[1:]):
        lengths.append(lengths[-1] + (b - a).length)
    count = int(lengths[-1] / pitch)
    for i in range(count):
        middle = (i + 0.5) * lengths[-1] / count
        k = max(j for j in range(len(points) - 1) if lengths[j] <= middle)
        ahead = (points[k + 1] - points[k]).normalized()
        at = points[k] + ahead * (middle - lengths[k])
        side = ahead.cross(UP).normalized()
        side = side if i % 2 else side.cross(ahead)
        normal = ahead.cross(side)
        rings = []
        for j in range(9):
            a = 2 * math.pi * j / 9
            out = ahead * math.cos(a) + side * math.sin(a)
            line = at + ahead * (math.cos(a) * pitch * 0.5 + math.copysign(pitch * 0.16, math.cos(a))) + side * math.sin(a) * pitch * 0.36
            rings.append([line + (out * math.cos(b) + normal * math.sin(b)) * wire for b in (2 * math.pi * n / 4 for n in range(4))])
        shapes.skin(bm, rings, closed=True)


def window(bm, half_x, half_z, radius, section, at):
    """A frame like shapes.frame, for windows too far off to need its smooth corners."""
    shapes.skin(bm, [[at @ Vector((x, -forward, z)) for x, z, _ in shapes.round_rect(half_x + out, half_z + out, radius + out, 0, 4)] for out, forward in section], closed=True)


def panes(name, corners):
    """Window glass: one quad to a pane, facing out. It is drawn live, and the bake sees through it."""
    bm = bmesh.new()
    layer = layout(bm)
    for ring in corners:
        face = bm.faces.new([bm.verts.new(p) for p in ring])
        for loop, uv in zip(face.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[layer].uv = uv
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj["bake"] = "Glass"
    obj.hide_render = True
    return obj


# ---------------------------------------------------------------------- yard
class Yard:
    """A structure's parts, one mesh to a material."""

    def __init__(self):
        self.parts = {}

    def __call__(self, material, smooth=50, sheet=False):
        """The mesh that takes parts in a material, by the angle its shading rounds. The parts
        of a `sheet` are open, so nothing but their own winding tells which way they face."""
        return self.parts.setdefault((material, smooth, sheet), bmesh.new())

    def finish(self, name, mats, bake, eyes=EYES, near=9.0, share=1.0):
        """Makes the objects. Faces no eye sees go, since they would take texture from the rest,
        and each piece gets a share of the texture by how close an eye comes to it: 1 at
        `near` meters, times `share` for the whole structure."""
        meshes = list(self.parts.values())
        for (_, _, sheet), bm in self.parts.items():
            if not sheet:
                bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.normal_update()
        for bm, seen in zip(meshes, _shares(meshes, eyes, near)):
            layer = bm.faces.layers.float.get("texels") or bm.faces.layers.float.new("texels")
            for face, part in zip(bm.faces, seen):
                # A part can ask for more or less with a share of its own.
                face[layer] = share * part * (face[layer] or 1)
            bmesh.ops.delete(bm, geom=[face for face, part in zip(bm.faces, seen) if part == 0], context="FACES")
        made = []
        for (material, smooth, _), bm in self.parts.items():
            if not bm.faces:
                bm.free()
                continue
            obj = shapes.finished(f"{name}{material.title().replace('_', '')}", bm, mats[material], smooth, closed=False)
            obj["bake"] = bake
            obj["laid_out"] = "rectangles"
            made.append(obj)
        return made


def _shares(meshes, eyes, near):
    """For each face of each mesh, 0 if no eye sees it, or its piece's share of the texture."""
    points, polygons = [], []
    for bm in meshes:
        bm.verts.index_update()
        start = len(points)
        points += [v.co.copy() for v in bm.verts]
        polygons += [[start + v.index for v in face.verts] for face in bm.faces]
    tree = BVHTree.FromPolygons(points, polygons)
    where = np.array([tuple(eye) for eye in eyes])
    out = []
    for bm in meshes:
        faces = list(bm.faces)
        centers = [face.calc_center_median() for face in faces]
        order = np.argsort(np.linalg.norm(np.array([tuple(c) for c in centers])[:, None] - where[None], axis=2), axis=1)
        far = []
        for face, center, closest in zip(faces, centers, order):
            corners = [center] + [center.lerp(v.co, 0.85) for v in list(face.verts)[:: max(1, len(face.verts) // 3)]]
            far.append(next(((eyes[k] - center).length for k in closest for at in corners if _sees(tree, at, face.normal, eyes[k])), None))
        # A piece holds together: all of it takes the share of its closest face.
        piece = _pieces(bm)
        closest = {}
        for face, way in zip(faces, far):
            if way is not None:
                key = piece[face.verts[0].index]
                closest[key] = min(closest.get(key, 1e9), way)
        out.append([0 if way is None else min(1.7, max(0.35, (near / closest[piece[face.verts[0].index]]) ** 0.7)) for face, way in zip(faces, far)])
    return out


def _sees(tree, at, normal, eye):
    way = eye - at
    if way.dot(normal) < 0.02 * way.length:
        return False
    return tree.ray_cast(at + normal * 0.002, way.normalized(), way.length)[0] is None


def _pieces(bm):
    """A number for each vertex, the same throughout each connected piece."""
    piece = [-1] * len(bm.verts)
    for first in bm.verts:
        if piece[first.index] >= 0:
            continue
        piece[first.index] = first.index
        waiting = [first]
        while waiting:
            for edge in waiting.pop().link_edges:
                for vert in edge.verts:
                    if piece[vert.index] < 0:
                        piece[vert.index] = first.index
                        waiting.append(vert)
    return piece


# --------------------------------------------------------------------- paint
def paint(name, coat, *, size=1.0, worn=0.5, rust=0.6, dirt=0.6, rough=0.36, primer="#7c3a22", drops=0.0):
    """Old paint on structural iron. It fades and chalks in patches, breaks at edges to
    red lead and then rust, and rust and soot run down from wherever water sits. `size`
    scales the marks; 1 suits a girder. `drops` beads rain on iron seen from close by."""
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    p = t.separate(pos)
    n = t.separate(geo.outputs["Normal"])
    broad = t.noise(pos, 0.9 / size, detail=7.0, roughness=0.62).outputs["Fac"]
    middle = t.noise(pos, 5.5 / size, detail=8.0, roughness=0.66).outputs["Fac"]
    fine = t.noise(pos, 42.0 / size, detail=6.0, roughness=0.7).outputs["Fac"]
    edge = t.sub(1.0, t.node("ShaderNodeAmbientOcclusion", samples=8, inside=True, inputs={"Distance": 0.03 * size}).outputs["AO"])
    hollow = t.sub(1.0, t.node("ShaderNodeAmbientOcclusion", samples=8, inputs={"Distance": 0.16 * size}).outputs["AO"])
    wall = t.lt(t.abs(n[2]), 0.6)
    under = t.gt(-0.5, n[2])

    def step(value, low, high):
        return t.ramp(value, [(low, (0, 0, 0, 1)), (high, (1, 1, 1, 1))])

    tone = t.mix_color(step(broad, 0.32, 0.7), rgba(coat), t.mix_color(0.45, rgba(coat), rgba("#8d8a78")))
    tone = t.mix_color(t.mul(step(middle, 0.45, 0.75), 0.4), tone, t.mix_color(0.6, rgba(coat), rgba("#1a1712")))

    # Water sits in corners, along edges, and under flanges, and that is where the paint goes first.
    wear = t.add(t.mul(t.sub(middle, 0.5), 1.5), t.mul(t.sub(fine, 0.5), 0.7))
    wear = t.add(wear, t.add(t.mul(edge, 0.42), t.mul(hollow, 0.38)))
    wear = t.add(wear, t.add(t.mul(under, 0.14), t.mul(t.sub(broad, 0.5), 0.9)))
    level = 0.88 - worn * 0.7
    chip = step(wear, level, level + 0.03)
    bare = step(wear, level + 0.07, level + 0.13)
    # Drawn-out noise for what runs down a wall.
    long = t.combine(t.mul(p[0], 11.0), t.mul(p[1], 11.0), t.mul(p[2], 0.55))
    run = t.noise(long, 1.0 / size, detail=6.0, roughness=0.62).outputs["Fac"]
    thin = t.noise(long, 3.1 / size, detail=4.0, roughness=0.6).outputs["Fac"]
    weep = t.mul(t.mul(step(t.add(t.mul(run, 0.7), t.mul(thin, 0.3)), 0.47, 0.64), wall), step(broad, 0.36, 0.58))
    soot = t.mul(t.mul(step(thin, 0.45, 0.68), wall), step(t.sub(1.0, broad), 0.4, 0.6))

    old = t.ramp(t.add(t.mul(fine, 0.6), t.mul(middle, 0.4)), [(0.34, rgba("#2a120a")), (0.48, rgba("#5c2a12")), (0.6, rgba("#8c4a1e")), (0.72, rgba("#b06a30"))])
    tone = t.mix_color(t.mul(weep, 0.75 * rust), tone, t.mix_color(middle, rgba("#4a2210"), rgba("#94501f")))
    tone = t.mix_color(t.mul(soot, 0.6 * dirt), tone, rgba("#14110e"))
    tone = t.mix_color(chip, tone, t.mix_color(middle, rgba(primer), t.mix_color(0.5, rgba(primer), rgba("#2a1610"))))
    tone = t.mix_color(bare, tone, old)
    grime = t.mul(step(t.add(hollow, t.mul(t.sub(middle, 0.5), 0.8)), 0.25, 0.85), dirt)
    tone = t.mix_color(grime, tone, rgba("#17110c"))

    gloss = t.add(t.mix_float(broad, rough * 0.75, rough * 1.4), t.mul(t.sub(fine, 0.5), 0.2))
    gloss = t.mix_float(t.math("MAXIMUM", bare, t.mul(grime, 0.7)), gloss, 0.72)
    # Rain sheets down the walls in tracks.
    gloss = t.mix_float(t.mul(step(run, 0.5, 0.62), 0.6), gloss, 0.16)
    height = t.add(t.mul(fine, 0.0009), t.mul(middle, 0.002))
    height = t.sub(height, t.mul(chip, 0.0012))
    height = t.add(height, t.mul(bare, t.mul(fine, 0.004)))
    if drops:
        v = t.node("ShaderNodeTexVoronoi", feature="F1", inputs={"Scale": 60.0, "Randomness": 1.0})
        t.set(v, "Vector", pos)
        bead = t.mul(t.math("SQRT", t.math("DIVIDE", t.sub(0.27, v.outputs["Distance"]), 0.27, clamp=True)), t.lt(t.separate(v.outputs["Color"])[0], drops))
        gloss = t.mix_float(step(bead, 0.05, 0.2), gloss, 0.05)
        height = t.add(height, t.mul(bead, 0.0018))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", t.mul(height, size))
    bsdf = t.principled(**{"Base Color": tone, "Roughness": gloss})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0], bounced=t.mix_color(0.35, rgba(coat), rgba("#2a1a10")))
    return mat
