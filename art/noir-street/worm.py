"""The gateworm: a colossal armored worm hanging out of the burning clouds.

It is one long sheet wrapped around a curve, rather than a solid: each segment is a
ring of plates whose torn rims overhang the folds of skin before them. The sheet
covers only the side that faces the street. The maw opens toward the plaza, a funnel
of wet folds ringed with teeth and lit from inside.
"""

import math
import random

import bmesh
import bpy
import ironwork as I
import numpy as np
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from nodes import Tree, rgba

TIP = np.array([10.5, 66.0, 18.5])
# The body hangs this far toward the street from the tip, clear of the far bank's roofs.
NECK = TIP - (0.0, 3.0, 0.0)
# The spine, from the neck up into the clouds.
SPINE = [(0, 0, 0), (0.9, 6.6, 6.2), (5.0, 13.0, 18.0), (13.0, 19.0, 39.0), (22.0, 29.0, 70.0), (26.0, 39.0, 100.0), (28.5, 46.0, 130.0)]
WATCHER = np.array([0.0, 26.0, 2.0])  # someone on the street, whom the finished side faces
REACH = math.radians(128)  # how far around from there the hide goes
COLUMNS = 230
PLATES = 10  # around a whole ring, most of which shows
# Across a segment, from under the plate behind it to the fold before it: how far
# along, how thick, and how much each point is plate (1) or skin (0).
PROFILE = [
    (0.0, 0.875, 1), (0.05, 0.915, 1), (0.13, 0.945, 1), (0.23, 0.965, 1), (0.34, 0.98, 1), (0.45, 0.995, 1), (0.56, 1.01, 1), (0.67, 1.025, 1), (0.78, 1.04, 1),
    (0.88, 1.052, 1), (0.96, 1.058, 1), (1.01, 1.05, 1), (1.025, 1.025, 1), (1.0, 0.99, 1), (0.93, 0.955, 0.6), (0.86, 0.91, 0.1), (0.85, 0.875, 0),
    (0.89, 0.865, 0), (0.925, 0.89, 0), (0.955, 0.865, 0), (0.985, 0.885, 0),
]
RIM = 9  # the point in PROFILE from which a plate's torn edge shifts all that follows


def _spine(steps=600):
    """Points along the spine, evenly spaced, with the direction at each."""
    knots = np.array(SPINE, dtype=float) + NECK
    knots = np.vstack([2 * knots[0] - knots[1], knots, 2 * knots[-1] - knots[-2]])
    points = []
    for i in range(1, len(knots) - 2):
        a, b, c, d = knots[i - 1 : i + 3]
        # Knots far apart pull harder, so that the curve doesn't kink where they are close.
        t0, t1, t2, t3 = np.cumsum([0, *(np.linalg.norm(q - p) ** 0.5 for p, q in ((a, b), (b, c), (c, d)))])
        t = np.linspace(t1, t2, 60, endpoint=False)[:, None]
        a1 = (t1 - t) / (t1 - t0) * a + (t - t0) / (t1 - t0) * b
        a2 = (t2 - t) / (t2 - t1) * b + (t - t1) / (t2 - t1) * c
        a3 = (t3 - t) / (t3 - t2) * c + (t - t2) / (t3 - t2) * d
        b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
        b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
        points.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    line = np.vstack([*points, knots[-2]])
    length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    even = np.linspace(0, length[-1], steps)
    line = np.stack([np.interp(even, length, line[:, k]) for k in range(3)], axis=1)
    along = np.gradient(line, axis=0)
    return even, line, along / np.linalg.norm(along, axis=1, keepdims=True)


class Body:
    """Places points on the worm by distance along it, angle around it, and radius."""

    def __init__(self):
        self.length, self.line, self.along = _spine()
        self.end = self.length[-1]

    def girth(self, s):
        """The radius of the hide. It narrows behind the mouth, as a neck does."""
        t = np.clip(s / self.end, 0, 1)
        return 4.15 + 8.2 * t**0.85 + 0.55 * np.exp(-((s / 2.4) ** 2))

    def frame(self, s):
        middle = np.stack([np.interp(s, self.length, self.line[:, k]) for k in range(3)], axis=-1)
        along = np.stack([np.interp(s, self.length, self.along[:, k]) for k in range(3)], axis=-1)
        middle = middle + along * np.minimum(s, 0)[..., None]
        along /= np.linalg.norm(along, axis=-1, keepdims=True)
        toward = WATCHER - middle
        toward -= along * (toward * along).sum(axis=-1, keepdims=True)
        toward /= np.linalg.norm(toward, axis=-1, keepdims=True)
        return middle, along, toward, np.cross(along, toward)

    def place(self, s, a, r):
        middle, _, toward, side = self.frame(s)
        return middle + (toward * np.cos(a)[..., None] + side * np.sin(a)[..., None]) * r[..., None]


def _segments(body):
    """Where each segment ends, by distance from the tip: they lengthen as it thickens."""
    ends = [0.35]
    while ends[-1] < body.end - 7:
        ends.append(ends[-1] + 0.6 * float(body.girth(ends[-1])))
    return ends


def _wound_marks():
    """Gashes: a segment and angle at each end, how wide, and how deep, in radii of the body."""
    return [((2.55, 0.62), (4.3, 0.2), 0.07, 0.085), ((2.9, 0.86), (4.4, 0.52), 0.05, 0.06), ((5.2, -0.75), (6.9, -0.3), 0.08, 0.09), ((1.5, -0.3), (2.3, -0.55), 0.05, 0.06), ((8.1, 0.3), (9.6, 0.75), 0.08, 0.08)]


def _hide(body, ends):
    """The sheet of plates and skin, with what each point is made of."""
    angles = np.linspace(-REACH, REACH, COLUMNS)
    rows, marks = [], []
    wounds = _wound_marks()
    rng = np.random.default_rng(5)
    for k in range(len(ends) - 2, -1, -1):
        low, high = ends[k], ends[k + 1]
        long, girth = high - low, float(body.girth((low + high) / 2))
        # Each ring's plates stand between those of the next, like roof tiles.
        spot = angles * PLATES / (2 * math.pi) + 0.5 * (k % 2) + 0.07 * math.sin(k * 2.7)
        plate = np.floor(spot).astype(int)
        across = (spot - plate - 0.5) * 2  # -1 to 1 over a plate
        size = rng.uniform(-1, 1, 64)[plate % 64]
        lift = rng.uniform(-1, 1, 64)[plate % 64]
        # The rim: pointed like a scale, cracked and chipped, with bites out of some.
        ring = np.stack([np.cos(angles) * girth, np.sin(angles) * girth, np.full(COLUMNS, k * 9.0)], axis=1)
        torn = S.noise(ring, 1.5, 3, 11, 0.62)
        fray = S.noise(ring, 0.42, 2, 12)
        bite = S.smoothstep(0.3, 0.38, S.noise(ring, 0.9, 2, 13))
        crack = np.exp(-(((across - 0.5 * lift) / 0.05) ** 2)) * (size > 0.1)
        rim = 0.16 - 0.62 * np.abs(across) ** 1.9 + 0.09 * size + 0.03 * torn + 0.05 * fray - 0.16 * bite - 0.22 * crack
        # One side of each plate slips under its neighbor.
        slope = 0.042 * across
        valley = np.exp(-(((1 - np.abs(across)) / 0.07) ** 2))
        keel = np.exp(-((across / 0.17) ** 2)) + 0.45 * np.exp(-(((np.abs(across) - 0.5) / 0.1) ** 2))
        for j, (along, thick, hard) in enumerate(PROFILE):
            t = min(1.0, along) if j <= RIM + 4 else 0.0
            shift = S.smoothstep(0.35, 1.0, np.full(COLUMNS, along)) * (1.0 if j <= RIM + 4 else 0.35 * hard)
            reach = along + rim * shift
            r = np.full(COLUMNS, thick)
            if j <= RIM + 4:
                r += (0.022 * lift + 0.04 * keel) * t + slope * (0.4 + 0.6 * t) - 0.05 * valley * (0.35 + 0.65 * t)
            else:
                # Folds of skin, gathered lengthwise.
                r += 0.012 * np.cos(angles * 46 + 2.4 * np.sin(angles * 7 + k)) * (1 - hard) + 0.008 * torn
            s = high - reach * long
            p = body.place(s, angles, r * girth)
            rough = S.noise(p, 0.17 * girth, 3, 21, 0.55)
            r += (0.009 * rough + 0.006 * S.noise(p, 0.05 * girth, 2, 22)) * (0.5 + 0.5 * hard)
            # Growth lines, closer together toward the rim.
            if hard == 1:
                r += 0.006 * np.sin((along**1.6 * 34 + 1.5 * across**2 * 2)) * S.smoothstep(0.1, 0.4, np.full(COLUMNS, along))
            flesh = np.zeros(COLUMNS)
            place = k + 1 - reach
            for (k0, a0), (k1, a1), wide, deep in wounds:
                way = np.array([(k1 - k0) * 0.6, a1 - a0])
                rel = np.stack([(place - k0) * 0.6, angles - a0], axis=1)
                t2 = np.clip(rel @ way / (way @ way), 0, 1)
                away = np.linalg.norm(rel - t2[:, None] * way, axis=1) / (wide * np.sqrt(np.maximum(0.03, 4 * t2 * (1 - t2)))) + 0.22 * torn
                r += -deep * S.smoothstep(1.0, 0.35, away) + 0.022 * np.exp(-(((away - 1.2) / 0.22) ** 2))
                flesh = np.maximum(flesh, S.smoothstep(1.05, 0.8, away))
            edge = S.smoothstep(0.8, 1.0, np.full(COLUMNS, along)) if RIM - 3 <= j <= RIM + 3 else np.zeros(COLUMNS)
            rows.append(body.place(s, angles, r * girth))
            marks.append(np.stack([np.full(COLUMNS, hard) * (1 - flesh), np.zeros(COLUMNS), np.maximum(edge, 0.5 * keel * t * (hard == 1)), flesh, np.full(COLUMNS, k)], axis=1))
    return np.array(rows), np.array(marks)


def _maw(body):
    """The lip and the gullet: rolled flesh, then folds that wind down into the glow."""
    columns = 220
    angles = np.linspace(-math.pi, math.pi, columns)
    # From the first plates' roots, out over the lip, and down inside: distance along the spine, and radius.
    outline = [(2.4, 3.6), (1.3, 3.8), (0.5, 3.95), (0.1, 4.05), (-0.4, 4.2), (-0.9, 4.4), (-1.35, 4.5), (-1.68, 4.38), (-1.75, 4.1), (-1.6, 3.8), (-1.2, 3.55), (-0.7, 3.4)]
    outline += [(-0.7 + 0.42 * k, 3.4 - 2.75 * (k / 25) ** 0.9) for k in range(1, 26)]
    rows, marks = [], []
    for i, (s, r) in enumerate(outline):
        inside = max(0.0, (i - 9) / (len(outline) - 10))
        around = np.stack([np.cos(angles) * 4, np.sin(angles) * 4, np.full(columns, s * 1.3)], axis=1)
        soft = S.noise(around, 1.3, 3, 31, 0.55)
        lobes = np.abs(np.sin(angles * 11 + 0.5 * np.sin(angles * 3 + s) + s * 0.35))
        ring = 0.5 + 0.5 * math.sin(s * 5.2)
        out = r * (1 + 0.035 * soft)
        if inside:
            out = out * (1 - 0.09 * ring - 0.1 * (lobes**0.5 - 0.5) * min(1, inside * 5))
        else:
            out = out * (1 + 0.05 * (lobes**0.6 - 0.6) * S.smoothstep(0.0, -1.2, np.array(s)))
        rows.append(body.place(np.full(columns, s) + 0.22 * soft + 0.12 * (lobes - 0.5) * (1 if i > 5 else 0), angles, out))
        glow = S.smoothstep(0.12, 0.95, np.array(inside)) * np.ones(columns)
        crease = (1 - lobes**0.5) * 0.5 + (1 - ring) * 0.5
        marks.append(np.stack([np.zeros(columns), glow, crease, np.full(columns, min(1.0, inside * 3 + 0.25)), np.full(columns, 60.0)], axis=1))
    return np.array(rows), np.array(marks)


def _sheet(name, rows, marks, triangles):
    """A mesh from a grid of points, thinned where it is flat, and unrolled for its texture."""
    m, n = rows.shape[:2]
    number = np.arange(m * n).reshape(m, n)
    # Wound so that the hide faces out, and the gullet, which doubles back, faces in.
    quads = np.stack([number[:-1, :-1], number[1:, :-1], number[1:, 1:], number[:-1, 1:]], axis=2).reshape(-1, 4)
    obj = S.mesh(name, rows.reshape(-1, 3), quads)
    along = np.concatenate([np.zeros((1, n)), np.cumsum(np.linalg.norm(np.diff(rows, axis=0), axis=2), axis=0)]).mean(axis=1)
    around = np.concatenate([np.zeros((m, 1)), np.cumsum(np.linalg.norm(np.diff(rows, axis=1), axis=2), axis=1)], axis=1)
    around = np.linspace(0, 1, n)[None] * around[:, -1:].max() * np.ones((m, 1))
    values = {"plate": marks[..., 0], "shine": marks[..., 1], "rim": marks[..., 2], "flesh": marks[..., 3], "segment": marks[..., 4], "along": np.repeat(along[:, None], n, axis=1), "around": around}
    for key, value in values.items():
        obj.data.attributes.new(key, "FLOAT", "POINT").data.foreach_set("value", value.astype(np.float32).ravel())
    S.apply_modifier(obj, "TRIANGULATE")
    _face_street(obj)
    S.thin(obj, triangles / len(obj.data.polygons))
    return obj


def _face_street(obj):
    """Drops the faces that turn their backs on everyone in the street."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    centers = np.array([tuple(face.calc_center_median()) for face in bm.faces])
    normals = np.array([tuple(face.normal) for face in bm.faces])
    away = np.ones(len(centers), dtype=bool)
    for eye in I.EYES:
        way = np.array(eye) - centers
        # A little past edge-on, because thinning turns faces.
        away &= (way * normals).sum(axis=1) < -0.12 * np.linalg.norm(way, axis=1)
    bmesh.ops.delete(bm, geom=[face for face, gone in zip(bm.faces, away) if gone], context="FACES")
    bm.to_mesh(obj.data)
    bm.free()


def _read(mesh, name, count=None):
    values = np.empty(count or len(mesh.vertices), dtype=np.float32)
    mesh.attributes[name].data.foreach_get("value", values)
    return values


def _unroll(obj, body, ends):
    """Lays each segment out flat as a strip, with more texture for those closer to the street."""
    me = obj.data
    corner = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", corner)
    corner = corner.reshape(-1, 3)
    part = np.round(np.median(_read(me, "segment")[corner], axis=1))
    u, v = _read(me, "around")[corner], _read(me, "along")[corner]
    girth = np.array([float(body.girth(ends[min(int(k), len(ends) - 1)])) if k < 60 else 1.0 for k in part])
    widest = float(body.girth(ends[-1]))
    u = np.where(part[:, None] < 60, u * (girth / widest)[:, None], u)
    layer = me.uv_layers.new(name=S.LAYOUT)
    layer.data.foreach_set("uv", np.stack([u + part[:, None] * 100, v], axis=2).astype(np.float32).ravel())
    share = np.array([1.0 if k >= 60 else (38 / (38 + max(0.0, ends[int(k)] - 8))) ** 1.1 * (0.4 if body.frame(np.array([ends[int(k)]]))[0][0][2] > 48 else 1.0) for k in part])
    me.attributes.new("texels", "FLOAT", "FACE").data.foreach_set("value", share.astype(np.float32))


def _horn(bm, root, way, bend, long, thick, rings=7, sides=8, ridged=0.0, swell=0.0):
    """A curved, tapering tooth or spine from `root` along `way`, hooking toward `bend`."""
    way, bend = Vector(way).normalized(), Vector(bend)
    bend = (bend - way * bend.dot(way)).normalized()
    line = []
    at = Vector(root)
    turn = 0.0
    for _ in range(rings + 1):
        line.append(at.copy())
        turn += 1.15 / rings
        at = at + (way * math.cos(turn) + bend * math.sin(turn)) * long / rings
    I.pipe(bm, line, lambda t: thick * (max(0.02, (1 - t) ** 0.8) * (1 + ridged * math.sin(t * 40)) + swell * math.exp(-t * 14)), sides)


def _teeth(body):
    """Five rings of teeth, each hooked down the gullet, and spines behind the lip."""
    bm = bmesh.new()
    rnd = random.Random(77)
    for s, r, count, long, thick in ((-1.5, 3.78, 27, 1.9, 0.17), (-0.8, 3.4, 31, 1.3, 0.12), (0.4, 2.95, 24, 1.0, 0.11), (1.7, 2.5, 18, 0.75, 0.12), (3.1, 2.05, 15, 0.6, 0.1)):
        for k in range(count):
            a = 2 * math.pi * (k + rnd.uniform(-0.22, 0.22)) / count
            size = long * rnd.choice((1.0, 0.7, 1.35, 0.5, 0.9, 0.3))
            at = body.place(np.array([s + rnd.uniform(-0.1, 0.1)]), np.array([a]), np.array([r + 0.18]))[0]
            _, along, _, _ = body.frame(np.array([s]))
            middle = body.place(np.array([s]), np.array([a]), np.array([0.0]))[0]
            inward = Vector(middle - at).normalized()
            out = -Vector(along[0])
            _horn(bm, at, inward * 0.75 + out * rnd.uniform(0.55, 0.85), -out, size, thick * (0.75 + 0.25 * size / long), 7 if long > 0.9 else 5, 8 if long > 0.9 else 6, 0.0, 0.55)
    return bm


def _spines(body, ends):
    """Horns along the plates' keels, and stiff bristles behind the mouth."""
    bm = bmesh.new()
    rnd = random.Random(78)
    for k in range(min(16, len(ends) - 1)):
        long, girth = ends[k + 1] - ends[k], float(body.girth(ends[k]))
        for plate in range(-PLATES // 2, PLATES // 2 + 1):
            a = _gap(k, plate + 0.5)
            if abs(a) > REACH - 0.1 or rnd.random() < (0.2 if abs(a) > 0.9 else 0.6):
                continue
            at = body.place(np.array([ends[k] + long * 0.12]), np.array([a]), np.array([girth * 1.05]))[0]
            middle, along, _, _ = body.frame(np.array([ends[k]]))
            out = Vector(at - middle[0]).normalized()
            size = girth * rnd.uniform(0.3, 0.62) * (1.2 if abs(a) > 0.9 else 0.75)
            _horn(bm, at - np.array(out) * 0.1, out * 0.75 - Vector(along[0]) * 0.9, out * -0.3 - Vector(along[0]), size, size * 0.15, 7, 7, 0.05, 0.4)
    for _ in range(130):
        a = rnd.uniform(-REACH, REACH)
        s = rnd.uniform(-0.75, 0.25)
        at = body.place(np.array([s]), np.array([a]), np.array([4.22]))[0]
        middle, along, _, _ = body.frame(np.array([s]))
        out = Vector(at - middle[0]).normalized()
        _horn(bm, at, out - Vector(along[0]) * rnd.uniform(0.2, 0.9), -Vector(along[0]) + Vector((0, 0, -0.5)), rnd.uniform(0.5, 1.25), 0.035, 4, 4)
    return bm


def _gap(k, plate):
    """The angle at which two of segment k's plates meet."""
    return (plate - 0.5 * (k % 2) - 0.07 * math.sin(k * 2.7)) * 2 * math.pi / PLATES


def _glands(body, ends):
    """Sacs that glow like lamp oil, swelling out between the plates down each flank."""
    bm = bmesh.new()
    rnd = random.Random(12)
    for k in range(1, min(18, len(ends) - 1)):
        long, girth = ends[k + 1] - ends[k], float(body.girth(ends[k]))
        for side in (-1, 1):
            a = min((_gap(k, plate) for plate in range(-PLATES, PLATES)), key=lambda a: abs(a - side * 0.72))
            for size, up, turn in ((0.105, 0.22, 0.0), (0.075, 0.0, side * 0.06), (0.06, 0.46, side * -0.03)):
                r = girth * size * rnd.uniform(0.82, 1.15)
                at = body.place(np.array([ends[k] + long * (up + rnd.uniform(-0.04, 0.04))]), np.array([a + turn]), np.array([girth * 0.955]))[0]
                first = len(bm.verts)
                I.ball(bm, at, r, 8)
                bm.verts.ensure_lookup_table()
                # Sacs hang a little, longer than they are wide.
                for vert in bm.verts[first:]:
                    vert.co.z = at[2] + (vert.co.z - at[2]) * 1.35 - 0.1 * r
    return bm


def _barnacles(body, ends):
    """Clusters of shells the size of cartwheels, on the plates that have been longest out of the wind."""
    bm = bmesh.new()
    rnd = random.Random(79)
    for k, along, a, count in ((1, 0.55, -0.28, 9), (2, 0.5, 1.02, 8), (3, 0.6, -0.95, 10), (4, 0.4, 0.02, 11), (5, 0.6, 0.95, 8), (6, 0.45, -0.1, 9), (7, 0.5, 0.42, 8), (8, 0.5, -0.5, 8)):
        long, girth = ends[k + 1] - ends[k], float(body.girth(ends[k]))
        for _ in range(count):
            s = ends[k] + long * (1 - along) + rnd.gauss(0, 0.42)
            b = a + rnd.gauss(0, 0.5) / girth
            at = body.place(np.array([s]), np.array([b]), np.array([girth * 1.005]))[0]
            middle, _, _, _ = body.frame(np.array([s]))
            out = Vector(at - middle[0]).normalized() + Vector((rnd.uniform(-0.25, 0.25), rnd.uniform(-0.25, 0.25), rnd.uniform(-0.25, 0.25)))
            r = rnd.uniform(0.09, 0.27)
            turn = Matrix.Translation(at) @ out.to_track_quat("Z", "X").to_matrix().to_4x4()
            wobble = [rnd.uniform(0.86, 1.14) for _ in range(9)]
            shapes.lathe(bm, [(r, -0.12), (r * 0.92, r * 0.25), (r * 0.62, r * 0.85), (r * 0.5, r * 0.9), (r * 0.36, r * 0.55), (0.0, r * 0.4)], turn, 9, lambda q, t, w=wobble: w[round(q / (2 * math.pi) * 9) % 9])
    return bm


def _slime(body):
    """Ropes of spit that hang from the upper lip."""
    bm = bmesh.new()
    rnd = random.Random(80)
    for _ in range(15):
        a = math.pi + rnd.uniform(-1.5, 1.5)
        at = Vector(body.place(np.array([-1.5]), np.array([a]), np.array([3.95]))[0])
        long = rnd.uniform(0.9, 3.2)
        line = [at + Vector((0.05 * math.sin(k), 0.05 * math.cos(k * 1.3), 0.2 - long * k / 9)) for k in range(10)]
        I.pipe(bm, line, lambda t: 0.012 + 0.05 * (1 - t) ** 6 + 0.045 * math.exp(-(((t - 0.96) / 0.05) ** 2)), 6)
    return bm


def _material():
    """Wet chitin over raw skin: horn-colored where it is worn, crusted in the hollows,
    with a gullet that glows from within."""
    mat = bpy.data.materials.new("Gateworm")
    t = Tree(mat)
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]

    def mark(name):
        return t.node("ShaderNodeAttribute", attribute_name=name).outputs["Fac"]

    plate, shine, rim, flesh = (mark(name) for name in ("plate", "shine", "rim", "flesh"))

    def step(value, low, high):
        return t.ramp(value, [(low, (0, 0, 0, 1)), (high, (1, 1, 1, 1))])

    broad = t.noise(pos, 0.16, detail=6.0, roughness=0.6).outputs["Fac"]
    middle = t.noise(pos, 0.75, detail=8.0, roughness=0.66).outputs["Fac"]
    fine = t.noise(pos, 4.2, detail=6.0, roughness=0.7).outputs["Fac"]
    hollow = t.sub(1.0, t.node("ShaderNodeAmbientOcclusion", samples=8, inputs={"Distance": 1.3}).outputs["AO"])

    # Along a plate, streaks run from its root to its rim.
    along, around = mark("along"), mark("around")
    grain = t.noise(t.combine(t.mul(around, 5.0), t.mul(along, 0.5), 0.0), 1.0, detail=6.0, roughness=0.65).outputs["Fac"]
    hide = t.ramp(t.add(t.mul(middle, 0.55), t.mul(grain, 0.45)), [(0.3, rgba("#2a261b")), (0.45, rgba("#544d35")), (0.58, rgba("#776846")), (0.72, rgba("#a08a5e"))])
    hide = t.mix_color(t.mul(step(broad, 0.45, 0.65), 0.55), hide, rgba("#3c2430"))
    worn = step(t.add(t.mul(rim, 0.62), t.add(t.mul(grain, 0.45), t.mul(t.sub(fine, 0.5), 0.5))), 0.52, 0.78)
    hide = t.mix_color(t.mul(worn, 0.8), hide, t.mix_color(fine, rgba("#8f7a50"), rgba("#cdb88a")))
    raw = t.mix_color(middle, rgba("#42221f"), rgba("#8a5c4c"))
    raw = t.mix_color(t.mul(step(fine, 0.5, 0.7), 0.5), raw, rgba("#a8806a"))
    gore = t.mix_color(step(fine, 0.4, 0.62), rgba("#1c0706"), rgba("#5a1a14"))
    tone = t.mix_color(step(plate, 0.3, 0.7), raw, hide)
    tone = t.mix_color(flesh, tone, gore)
    crust = t.mul(step(t.add(hollow, t.mul(t.sub(middle, 0.5), 0.7)), 0.4, 0.85), 0.75)
    tone = t.mix_color(crust, tone, rgba("#120d09"))
    lichen = t.mul(t.mul(step(t.noise(pos, 1.7, detail=8.0, roughness=0.75).outputs["Fac"], 0.6, 0.66), plate), 0.6)
    tone = t.mix_color(lichen, tone, rgba("#8b8458"))

    veins = t.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", inputs={"Scale": 2.6})
    t.set(veins, "Vector", pos)
    web = step(veins.outputs["Distance"], 0.01, 0.14)
    heat = t.mul(t.math("POWER", shine, 2.4), t.mix_float(web, 0.15, 1.0))
    heat = t.mul(heat, t.mix_float(middle, 0.55, 1.35))
    color = t.ramp(shine, [(0.0, rgba("#7a1a04")), (0.55, rgba("#d8500c")), (1.0, rgba("#ff9a2c"))])

    wet = step(t.noise(t.combine(t.mul(around, 2.2), t.mul(along, 0.35), 3.0), 1.0, detail=5.0).outputs["Fac"], 0.42, 0.62)
    gloss = t.mix_float(plate, 0.3, t.mix_float(wet, 0.55, 0.34))
    gloss = t.mix_float(t.math("MAXIMUM", crust, lichen), gloss, 0.62)
    height = t.add(t.mul(fine, 0.045), t.add(t.mul(middle, 0.11), t.mul(grain, 0.05)))
    height = t.add(height, t.mul(t.sub(1.0, web), t.mul(shine, 0.03)))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 0.9, "Distance": 1.0})
    t.set(bump, "Height", height)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": gloss, "Emission Color": color, "Emission Strength": t.mul(heat, 1.7)})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    plain = t.principled(**{"Base Color": rgba("#65573e"), "Roughness": 1.0, "Specular IOR Level": 0.0, "Emission Color": rgba("#ee8a18"), "Emission Strength": t.math("POWER", shine, 1.5)})
    t.output(bsdf.outputs[0], bounced=plain.outputs[0])
    # Lamps of its own light the street; its skin's many faces only have to look lit.
    mat.cycles.emission_sampling = "NONE"
    return mat


def _ivory(name, pale, dark, rough=0.3):
    """Horn and tooth: stained at the root, by how far each point is along its piece."""
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    middle = t.noise(pos, 1.6, detail=7.0, roughness=0.65).outputs["Fac"]
    fine = t.noise(pos, 7.0, detail=6.0, roughness=0.7).outputs["Fac"]
    hollow = t.node("ShaderNodeAmbientOcclusion", samples=8, inputs={"Distance": 0.9}).outputs["AO"]
    clean = t.ramp(t.add(hollow, t.mul(t.sub(middle, 0.5), 0.9)), [(0.3, (0, 0, 0, 1)), (0.95, (1, 1, 1, 1))])
    tone = t.mix_color(clean, rgba(dark), rgba(pale))
    tone = t.mix_color(t.ramp(fine, [(0.56, (0, 0, 0, 1)), (0.7, (0.6, 0.6, 0.6, 1))]), tone, rgba(dark))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 0.7, "Distance": 0.08})
    t.set(bump, "Height", fine)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": rough})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0], bounced=t.mix_color(0.4, rgba(pale), rgba(dark)))
    return mat


def _ember(name, cells, low, high):
    """Molten gold behind a net of dark membranes, `cells` to a meter."""
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    churn = t.noise(pos, cells * 0.76, detail=5.0, roughness=0.6)
    net = t.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", inputs={"Scale": cells})
    warp = t.separate(churn.outputs["Color"])
    t.set(net, "Vector", t.combine(*(t.add(p, t.mul(w, 1.0 / cells)) for p, w in zip(t.separate(pos), warp))))
    open_ = t.ramp(net.outputs["Distance"], [(0.02, (0, 0, 0, 1)), (0.22, (1, 1, 1, 1))])
    heat = t.mul(t.mix_float(open_, 0.35, 1.0), t.mix_float(churn.outputs["Fac"], low, high))
    color = t.ramp(t.mul(heat, 0.3), [(0.03, rgba("#8a2404")), (0.3, rgba("#e8640c")), (0.9, rgba("#ffc04a"))])
    bsdf = t.principled(**{"Base Color": rgba("#2a1206"), "Roughness": 0.3, "Emission Color": color, "Emission Strength": heat})
    t.output(bsdf.outputs[0])
    return mat


def _shine(name, at, power, size, worm, only):
    """A light that `only` the worm takes, or everything but the worm: its own light would burn out its lips."""
    lamp = bpy.data.lights.new(name, "POINT")
    lamp.energy = power
    lamp.color = rgba("#ff9a50" if only else "#ffb45c")[:3]
    lamp.shadow_soft_size = size
    obj = bpy.data.objects.new(name, lamp)
    obj.location = at
    bpy.context.scene.collection.objects.link(obj)
    lit = bpy.data.collections.new(name)
    for part in worm:
        lit.objects.link(part)
    obj.light_linking.receiver_collection = lit
    if not only:  # its teeth and slaver would throw shadows the size of houses
        obj.light_linking.blocker_collection = lit
    for child in lit.collection_objects:
        child.light_linking.link_state = "INCLUDE" if only else "EXCLUDE"


def worm():
    """Builds the worm, its glow, and its light. Returns its parts and where the web scene's glow belongs."""
    body = Body()
    ends = _segments(body)
    hide = _material()
    parts = []
    for name, (rows, marks), triangles in (("Gateworm", _hide(body, ends), 64_000), ("GatewormMaw", _maw(body), 12_000)):
        obj = _sheet(name, rows, marks, triangles)
        _unroll(obj, body, ends)
        obj.data.materials.append(hide)
        parts.append(obj)
    ivory = _ivory("GatewormTooth", "#a58c62", "#2c140c", 0.2)
    horn = _ivory("GatewormHorn", "#a08a5c", "#2a2016", 0.35)
    shell = _ivory("GatewormShell", "#b9ad8c", "#3a3424", 0.6)
    spit = _ivory("GatewormSpit", "#d8b870", "#8a6a34", 0.08)
    for name, bm, material, share in (("GatewormTeeth", _teeth(body), ivory, 1.3), ("GatewormSpines", _spines(body, ends), horn, 0.8), ("GatewormBarnacles", _barnacles(body, ends), shell, 0.8), ("GatewormGlands", _glands(body, ends), _ember("GatewormGland", 0.9, 0.5, 2.4), 0.7), ("GatewormSpit", _slime(body), spit, 0.7)):
        I.spare(bm, share)
        parts.append(shapes.finished(name, bm, material, 60))
    x, y, z = TIP
    bm = bmesh.new()
    I.ball(bm, body.place(np.array([8.8]), np.array([0.0]), np.array([0.0]))[0], 1.1, 20)
    parts.append(shapes.finished("GatewormGlow", bm, _ember("GatewormGlow", 1.7, 1.2, 5.0), 80))
    for part in parts:
        part["bake"] = "Worm"
        part["laid_out"] = "rectangles"
    _shine("GatewormLight", (x, y - 4.5, z - 3.0), 15_000, 2.0, parts, only=False)
    # What the burning city throws back up at it, from low on the left.
    _shine("GatewormUnder", (-9.0, 36.0, 3.0), 30_000, 3.0, parts, only=True)
    # The throat lights its teeth from behind, so that they stand dark against it.
    throat = body.place(np.array([4.6]), np.array([0.0]), np.array([0.0]))[0]
    _shine("GatewormThroat", throat, 650, 0.6, parts, only=True)
    return parts, throat.tolist()
