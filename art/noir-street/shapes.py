"""Parts for things made of metal and wood: turned, cast, bent, and bolted shapes with
rounded edges. Each adds to a bmesh, with a texture layout of its own where it says
so, and `finished` makes the mesh an object.
"""

import math

import bmesh
import bpy
import sculpt as S
from mathutils import Matrix, Vector

FRONT = Matrix.Rotation(math.pi / 2, 4, "X")  # stands a lathe's axis along -Y


def round_rect(half_x, half_y, radius, z, per_corner=7):
    """The corners of a rounded rectangle, counterclockwise from +x."""
    ring = []
    for quarter, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for k in range(per_corner):
            a = (quarter + k / (per_corner - 1)) * math.pi / 2
            ring.append((sx * (half_x - radius) + radius * math.cos(a), sy * (half_y - radius) + radius * math.sin(a), z))
    return ring


def _uv(bm):
    return bm.loops.layers.uv.get(S.LAYOUT) or bm.loops.layers.uv.new(S.LAYOUT)


def skin(bm, rings, cap_low=True, cap_high=True, closed=False):
    """Joins rings of points into a surface, laid out for its texture as one strip."""
    layer = _uv(bm)
    loops = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(loops[0])
    if closed:
        loops.append(loops[0])
    girth = [sum((ring[k].co - ring[(k + 1) % n].co).length for k in range(n)) for ring in loops]
    # Around by share of the widest ring's length, along by the distance between rings.
    widest = loops[girth.index(max(girth))]
    around = [0.0]
    for k in range(n):
        around.append(around[-1] + (widest[k].co - widest[(k + 1) % n].co).length)
    down = 0.0
    for a, b in zip(loops, loops[1:]):
        step = max((a[k].co - b[k].co).length for k in range(n))
        for k in range(n):
            face = bm.faces.new([a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]])
            for loop, uv in zip(face.loops, ((around[k], down), (around[k + 1], down), (around[k + 1], down + step), (around[k], down + step))):
                loop[layer].uv = uv
        down += step
    if closed:
        return
    for ring, wanted in ((list(reversed(loops[0])), cap_low), (loops[-1], cap_high)):
        if not wanted or min(girth[0] if ring[0] is loops[0][-1] else girth[-1], 1) < 2e-3:
            continue
        face = bm.faces.new(ring)
        face.normal_update()
        side = (ring[0].co - face.calc_center_median()).normalized()
        up = face.normal.cross(side)
        for loop in face.loops:
            loop[layer].uv = (loop.vert.co.dot(side) + 9, loop.vert.co.dot(up) + 9)


def molding(bm, profile, per_corner=9):
    """A casting with rounded-square sections: (half x, half y, corner radius, z)."""
    skin(bm, [round_rect(*step, per_corner=per_corner) for step in profile])


def curve(points, steps=6):
    """Rounds a profile's (radius, z) points into a smooth line through them."""
    points = [Vector(p) for p in points]
    out = []
    for i in range(len(points) - 1):
        a = points[max(i - 1, 0)]
        b, c = points[i], points[i + 1]
        d = points[min(i + 2, len(points) - 1)]
        for k in range(steps):
            t = k / steps
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t**3))
    return out + [points[-1]]


def lathe(bm, profile, at=None, segments=72, wave=None):
    """Turns (radius, z) points about z. `wave` takes (angle, step along the profile) and scales the radius."""
    at = at or Matrix.Identity(4)
    rings = []
    last = max(len(profile) - 1, 1)
    for i, (r, z) in enumerate(profile):
        r = max(r, 1e-4)
        ring = []
        for k in range(segments):
            a = 2 * math.pi * k / segments
            size = r * (wave(a, i / last) if wave else 1)
            ring.append(at @ Vector((size * math.cos(a), size * math.sin(a), z)))
        rings.append(ring)
    skin(bm, rings)


def block(bm, center, size, bevel, at=None, segments=3):
    """A box with rounded edges."""
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1, matrix=Matrix.Diagonal((*size, 1)))
    bmesh.ops.bevel(tmp, geom=tmp.edges[:], offset=bevel, segments=segments, profile=0.5, affect="EDGES")
    # Each side is an island, with the rounding that leads into it.
    layer = _uv(tmp)
    tmp.normal_update()
    for face in tmp.faces:
        axis = max(range(3), key=lambda k, normal=face.normal: abs(normal[k]))
        u, v = (axis + 1) % 3, (axis + 2) % 3
        shift = 5 * (axis + 1) * (1 if face.normal[axis] > 0 else -1)
        for loop in face.loops:
            loop[layer].uv = (loop.vert.co[u] + shift, loop.vert.co[v] + shift)
    bmesh.ops.transform(tmp, matrix=(at or Matrix.Identity(4)) @ Matrix.Translation(center), verts=tmp.verts)
    _uv(bm)
    me = bpy.data.meshes.new("tmp")
    tmp.to_mesh(me)
    tmp.free()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)


def frame(bm, half_x, half_z, radius, section, at):
    """A molding bent around a rounded rectangle that faces -Y: section is (outward, forward) points."""
    rings = []
    for out, forward in section:
        rings.append([at @ Vector((x, -forward, z)) for x, z, _ in round_rect(half_x + out, half_z + out, radius + out, 0, 8)])
    skin(bm, rings, closed=True)


def screw(bm, at, radius, turn=0.6):
    """A domed screw with a slot, standing on the plane z = 0 of `at`."""
    lathe(bm, [(radius * 1.25, -0.002), (radius * 1.25, 0.0012), (radius, 0.0016), (radius * 0.96, radius * 0.28), (radius * 0.7, radius * 0.5), (0, radius * 0.58)], at, 20)
    slot = at @ Matrix.Rotation(turn, 4, "Z")
    for side in (-1, 1):
        block(bm, (0, side * radius * 0.36, radius * 0.56), (radius * 1.45, radius * 0.42, radius * 0.26), radius * 0.08, slot, 2)


def bolt(bm, at, radius):
    """A hex bolt on a washer."""
    lathe(bm, [(radius * 1.75, -0.003), (radius * 1.75, 0.003), (radius * 1.6, 0.0045), (0, 0.0045)], at, 24)
    rings = []
    for r, z in ((1.0, 0.0045), (1.0, 0.85 * radius), (0.86, 1.05 * radius)):
        rings.append([at @ Vector((r * radius * math.cos(a), r * radius * math.sin(a), z)) for a in (math.pi / 3 * k for k in range(6))])
    skin(bm, rings)


def tube(bm, points, radius, segments=10):
    """A pipe through a line of points."""
    points = [Vector(p) for p in points]
    rings = []
    side = None
    for i, p in enumerate(points):
        ahead = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        side = ahead.orthogonal().normalized() if side is None else (side - ahead * side.dot(ahead)).normalized()
        up = ahead.cross(side)
        r = radius(i / (len(points) - 1)) if callable(radius) else radius
        rings.append([bm.verts.new(p + (side * math.cos(a) + up * math.sin(a)) * r) for a in (2 * math.pi * k / segments for k in range(segments))])
    for a, b in zip(rings, rings[1:]):
        for k in range(segments):
            bm.faces.new([a[k], a[(k + 1) % segments], b[(k + 1) % segments], b[k]])
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def finished(name, bm, material, smooth=38, closed=True):
    """A mesh object with its shading settled. A sheet, which isn't closed, keeps the way it faces."""
    if closed:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(smooth))
    # Flat faces keep flat shading right up to their rounded edges.
    S.apply_modifier(obj, "WEIGHTED_NORMAL", keep_sharp=True, weight=80)
    return obj
