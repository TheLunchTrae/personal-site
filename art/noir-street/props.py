"""What the street's props are put together with: sawn boards, sheets, openings cut in
them, rope, cloth that hangs, wheels' worth of small fittings, painted lettering, and
the finishing that every baked mesh needs.

shapes.py has the parts for cast and turned things. A prop is built about its own
origin, facing -Y, and `Prop.finish` puts it on the street.
"""

import math
import os

import bmesh
import bpy
import numpy as np
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

FONTS = os.path.join(os.path.dirname(__file__), "fonts")
PRINT = "Print"  # the texture layer that places lettering


# ------------------------------------------------------------ marks on a mesh
def mark(bm, since, grain=None, piece=None, texels=None):
    """Notes on what was added to a mesh `since` (verts, faces): `grain` takes a point to
    (along, across, through) for the materials that follow a fiber, `piece` tells one
    board or fruit from the next, and `texels` is the share of the texture it needs."""
    if grain is not None or piece is not None:
        fiber = bm.verts.layers.float_vector.get("grain") or bm.verts.layers.float_vector.new("grain")
        which = bm.verts.layers.float.get("piece") or bm.verts.layers.float.new("piece")
        for vert in list(bm.verts)[since[0] :]:
            if grain is not None:
                vert[fiber] = grain(vert.co)
            if piece is not None:
                vert[which] = piece
    if texels is not None:
        share = bm.faces.layers.float.get("texels") or bm.faces.layers.float.new("texels")
        for face in list(bm.faces)[since[1] :]:
            face[share] = texels


def so_far(bm):
    return len(bm.verts), len(bm.faces)


# --------------------------------------------------------------------- timber
def plank(bm, a, b, wide, thick, face=(0, 0, 1), seed=0, bevel=0.004, wear=1.0, mids=1, bow=0.0, texels=1.0, back=0.4):
    """A sawn board from a to b, `wide` across and `thick` along `face`. Its edges are
    knocked and rounded unevenly, and it can bow toward `face` by `bow` in the middle.
    Its texture has `texels` as much detail as usual, and its back `back` as much."""
    a, b = Vector(a), Vector(b)
    rng = np.random.default_rng(seed)
    long = (b - a).length
    along = (b - a) / long
    up = Vector(face)
    up = (up - along * up.dot(along)).normalized()
    side = up.cross(along)
    bevel = min(bevel, thick * 0.4, wide * 0.4)
    stops = [0.0, bevel, *(long * (k + 1) / (mids + 1) for k in range(mids)), long - bevel, long]
    rings = []
    for i, s in enumerate(stops):
        tip = i in (0, len(stops) - 1)
        lift = up * (bow * math.sin(math.pi * s / long) + rng.normal(0, 0.0006) * wear)
        w, t = (wide / 2 - bevel * 0.8, thick / 2 - bevel * 0.8) if tip else (wide / 2, thick / 2)
        c = [min(bevel * (1 + abs(rng.normal(0, 0.9)) * wear), w * 0.8, t * 0.8) for _ in range(4)]
        corners = ((w, t - c[0]), (w - c[0], t), (c[1] - w, t), (-w, t - c[1]), (-w, c[2] - t), (c[2] - w, -t), (w - c[3], -t), (w, c[3] - t))
        ring = [a + along * s + lift + side * x + up * y for x, y in corners]
        rings.append(ring)
    since = so_far(bm)
    shapes.skin(bm, rings)
    shift = 3.1 * seed
    mark(bm, since, lambda p: ((p - a).dot(along) + shift, (p - a).dot(side), (p - a).dot(up)), float(rng.random()), texels)
    share = bm.faces.layers.float["texels"]
    for face in list(bm.faces)[since[1] :]:
        face.normal_update()
        if face.normal.dot(up) < -0.8:
            face[share] = min(texels, back)


def nail(bm, at, normal, radius=0.005):
    """A nail's head, a little proud of the wood."""
    turn = Vector((0, 0, 1)).rotation_difference(Vector(normal)).to_matrix().to_4x4()
    m = Matrix.Translation(at) @ turn
    shapes.skin(bm, [[m @ Vector((r * math.cos(a), r * math.sin(a), z)) for a in (math.tau * k / 5 for k in range(5))] for r, z in ((radius, -0.001), (radius * 0.9, radius * 0.35))], cap_low=False)


# --------------------------------------------------------------------- sheets
def sheet(bm, rows, flip=False, around=False):
    """A surface through a grid of points, one row after the next, laid out as one
    piece. It faces the way (next in row) x (next row) points. Returns the grid's verts."""
    layer = bm.loops.layers.uv.get(S.LAYOUT) or bm.loops.layers.uv.new(S.LAYOUT)
    grid = [[bm.verts.new(p) for p in row] for row in rows]
    n = len(grid[0])
    count = n if around else n - 1
    across = [0.0]
    for k in range(count):
        across.append(across[-1] + max((row[k].co - row[(k + 1) % n].co).length for row in grid))
    down = [0.0]
    for a, b in zip(grid, grid[1:]):
        down.append(down[-1] + sum((p.co - q.co).length for p, q in zip(a, b)) / n)
    for i, (a, b) in enumerate(zip(grid, grid[1:])):
        for k in range(count):
            j = (k + 1) % n
            corners = [(a[k], across[k], down[i]), (a[j], across[k + 1], down[i]), (b[j], across[k + 1], down[i + 1]), (b[k], across[k], down[i + 1])]
            corners = [c for c, d in zip(corners, corners[1:] + corners[:1]) if (c[0].co - d[0].co).length > 1e-6]
            if len(corners) < 3:
                continue
            if flip:
                corners.reverse()
            face = bm.faces.new([c[0] for c in corners])
            for loop, (_, u, v) in zip(face.loops, corners):
                loop[layer].uv = (u, v)
    return grid


def shell(bm, rows, thick, inside=0.5):
    """A sheet with a back, `thick` behind it, whose texture has `inside` as much detail.
    It already faces the right way, so finish it with closed=False."""
    grid = np.array([[tuple(p) for p in row] for row in rows], dtype=float)
    along = np.gradient(grid, axis=0)
    across = np.gradient(grid, axis=1)
    normal = np.cross(across, along)
    normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-9)
    back = grid - normal * thick
    rings = [[*map(Vector, front), *map(Vector, behind[::-1])] for front, behind in zip(grid, back)]
    since = so_far(bm)
    shapes.skin(bm, rings, cap_low=False, cap_high=False)
    n = grid.shape[1]
    share = bm.faces.layers.float.get("texels") or bm.faces.layers.float.new("texels")
    faces = list(bm.faces)[since[1] :]
    for i, face in enumerate(faces):
        face[share] = 1.0 if i % (2 * n) < n else inside
    # The two open ends, closed with a strip each.
    for end in (0, -1):
        sheet(bm, [list(map(Vector, grid[end])), list(map(Vector, back[end]))], flip=end == 0)


def cut(bm, field, onto=None, reach=0.0):
    """Cuts a surface where `field`, a function of a point, crosses zero, and drops the
    part where it is negative. Returns the loops of points along the cut. With `reach`,
    faces that close to the cut are split finer first, and `onto` puts a new point back
    on the curved surface."""
    if reach:
        near = [f for f in bm.faces if min(abs(field(v.co)) for v in f.verts) < reach]
        edges = {e for f in near for e in f.edges}
        made = bmesh.ops.subdivide_edges(bm, edges=list(edges), cuts=1, use_grid_fill=True)
        if onto is not None:
            for v in made["geom_inner"]:
                if isinstance(v, bmesh.types.BMVert):
                    v.co = onto(v.co)
    faces = list(bm.faces)
    verts = {v for f in faces for v in f.verts}
    value = {v: field(v.co) for v in verts}
    for v, d in value.items():
        if abs(d) < 4e-4:
            value[v] = 0.0
    edges = {e for f in faces for e in f.edges}
    for edge in edges:
        a, b = edge.verts
        if value[a] * value[b] < 0:
            t = value[a] / (value[a] - value[b])
            _, new = bmesh.utils.edge_split(edge, a, t)
            value[new] = 0.0
    dropped = []
    for face in faces:
        on = [v for v in face.verts if value[v] == 0.0]
        sides = {math.copysign(1, value[v]) for v in face.verts if value[v] != 0.0}
        pieces = [face]
        if len(sides) == 2 and len(on) >= 2:
            pair = max(((p, q) for i, p in enumerate(on) for q in on[i + 1 :]), key=lambda pq: (pq[0].co - pq[1].co).length)
            made = bmesh.utils.face_split(face, *pair)
            pieces += [made[0]] if made and made[0] else []
        for piece in pieces:
            if sum(value[v] for v in piece.verts) < 0:
                dropped.append(piece)
    edge_of_cut = {e for f in dropped for e in f.edges if value[e.verts[0]] == 0.0 == value[e.verts[1]]}
    bmesh.ops.delete(bm, geom=dropped, context="FACES")
    ends = {}
    for edge in edge_of_cut:
        if edge.is_valid and len(edge.link_faces) == 1:
            for v in edge.verts:
                ends.setdefault(v, []).append(edge)
    loops, used = [], set()
    for start in ends:
        if start in used:
            continue
        line, here = [], start
        while here is not None and here not in used:
            used.add(here)
            line.append(here.co.copy())
            here = next((o for e in ends[here] for o in [e.other_vert(here)] if o not in used), None)
        loops.append(line)
    return [_even(line) for line in loops if len(line) > 2]


def _even(line, least=0.004):
    kept = [line[0]]
    for p in line[1:]:
        if (p - kept[-1]).length > least:
            kept.append(p)
    if (kept[-1] - kept[0]).length < least:
        kept.pop()
    return kept


def trim(bm, line, out, section, closed=True, texels=None):
    """Runs a strip along a line on a surface. `out` gives the way the surface faces at a
    point, and `section` is a list of (sideways, outward) points; sideways is to the
    right of the line's direction, seen from outside. A section that ends where it
    starts makes a solid bead."""
    line = [Vector(p) for p in line]
    n = len(line)
    solid = section[0] == section[-1]
    rings = []
    for i, p in enumerate(line):
        ahead = line[(i + 1) % n if closed else min(i + 1, n - 1)] - line[(i - 1) % n if closed else max(i - 1, 0)]
        ahead.normalize()
        normal = Vector(out(p)).normalized()
        side = ahead.cross(normal).normalized()  # to the right, seen from outside
        rings.append([p + side * s + normal * h for s, h in (section[:-1] if solid else section)])
    since = so_far(bm)
    if solid:
        shapes.skin(bm, rings, closed=closed)
    else:
        sheet(bm, [*rings, rings[0]] if closed else rings, flip=True)
    if texels is not None:
        mark(bm, since, texels=texels)


def around(line, middle, out):
    """A closed line turned to run counterclockwise about `middle`, seen from outside."""
    turn = sum(((p - middle).cross(q - middle)).dot(out) for p, q in zip(line, line[1:] + line[:1]))
    return line if turn > 0 else line[::-1]


def rounded(u, v, half_u, half_v, radius):
    """How far a point is outside a rounded rectangle about 0, 0."""
    x, y = abs(u) - half_u + radius, abs(v) - half_v + radius
    return math.hypot(max(x, 0), max(y, 0)) + min(max(x, y), 0) - radius


# --------------------------------------------------------------- rope and rods
def rope(bm, points, radius, seed=0, segments=6, step=0.05):
    """A laid rope through a line of points; its material draws the strands."""
    points = [Vector(p) for p in points]
    line = [points[0]]
    for a, b in zip(points, points[1:]):
        count = max(1, round((b - a).length / step))
        line += [a.lerp(b, (k + 1) / count) for k in range(count)]
    fiber = bm.verts.layers.float_vector.get("grain") or bm.verts.layers.float_vector.new("grain")
    layer = bm.loops.layers.uv.get(S.LAYOUT) or bm.loops.layers.uv.new(S.LAYOUT)
    side, down, rings = None, 0.0, []
    for i, p in enumerate(line):
        ahead = (line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)]).normalized()
        side = ahead.orthogonal().normalized() if side is None else (side - ahead * side.dot(ahead)).normalized()
        up = ahead.cross(side)
        down += (p - line[i - 1]).length if i else 0.0
        ring = []
        # One vertex more than the segments, so the strands' pattern meets itself.
        for k in range(segments + 1):
            a = math.tau * k / segments
            v = bm.verts.new(p + (side * math.cos(a) + up * math.sin(a)) * radius)
            v[fiber] = (down + seed * 0.37, k / segments, radius)
            ring.append((v, math.tau * radius * k / segments, down))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(segments):
            corners = (a[k], a[k + 1], b[k + 1], b[k])
            face = bm.faces.new([c[0] for c in corners])
            for loop, (_, u, v) in zip(face.loops, corners):
                loop[layer].uv = (u, v)


def rod(bm, points, radius, segments=8, caps=True):
    """A bar or pipe through a line of points, laid out as one strip. `radius` may be a
    function of the share of the way along."""
    points = [Vector(p) for p in points]
    rings, side = [], None
    for i, p in enumerate(points):
        ahead = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        side = ahead.orthogonal().normalized() if side is None else (side - ahead * side.dot(ahead)).normalized()
        up = ahead.cross(side)
        r = radius(i / (len(points) - 1)) if callable(radius) else radius
        rings.append([p + (side * math.cos(a) + up * math.sin(a)) * r for a in (math.tau * k / segments for k in range(segments))])
    shapes.skin(bm, rings, cap_low=caps, cap_high=caps)


def hoop(bm, section, at, segments=48):
    """A ring about the z axis of `at`, with a closed section of (radius, z) points."""
    shapes.skin(bm, [[at @ Vector((r * math.cos(a), r * math.sin(a), z)) for r, z in section] for a in (math.tau * k / segments for k in range(segments))], closed=True)


def smooth_line(points, steps=6):
    """A smooth line through points in space."""
    points = [Vector(p) for p in points]
    line = []
    for i in range(len(points) - 1):
        a, b, c, d = points[max(i - 1, 0)], points[i], points[i + 1], points[min(i + 2, len(points) - 1)]
        for k in range(steps):
            t = k / steps
            line.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t**3))
    return [*line, points[-1]]


# ---------------------------------------------------------------------- cloth
def hang(grid, held, field=None, rounds=220, weight=0.0009, stiff=0.25, slack=1.0, wind=None, seed=0):
    """Lets a sheet settle: a grid of points falls and keeps its lengths, except where
    `held`, and rests on whatever `field`, a distance field, describes. `slack` is how
    much bigger the cloth is than the grid it starts as."""
    at = np.array(grid, dtype=np.float64)
    start = at.copy()
    at += np.random.default_rng(seed).normal(0, 0.002, at.shape) * ~held[..., None]
    last = at.copy()
    links = []
    for (di, dj), give in (((1, 0), 1.0), ((0, 1), 1.0), ((1, 1), 0.7), ((1, -1), 0.7), ((2, 0), stiff), ((0, 2), stiff)):
        rows, cols = at.shape[:2]
        i, j = np.meshgrid(np.arange(rows - di), np.arange(max(0, -dj), cols - max(0, dj)), indexing="ij")
        a = (i * cols + j).ravel()
        b = ((i + di) * cols + j + dj).ravel()
        links.append((a, b, give))
    flat = at.reshape(-1, 3)
    before = last.reshape(-1, 3)
    fixed = held.ravel()
    home = start.reshape(-1, 3)
    rests = [np.linalg.norm(home[a] - home[b], axis=1) * slack for a, b, _ in links]
    share = np.zeros(len(flat))
    for a, b, _ in links:
        np.add.at(share, a, 1)
        np.add.at(share, b, 1)
    for step in range(rounds):
        moved = (flat - before) * 0.96
        before[:] = flat
        flat += moved
        flat[:, 2] -= weight
        if wind is not None:
            flat += wind(flat, step)
        for _ in range(12):
            push = np.zeros_like(flat)
            for (a, b, give), rest in zip(links, rests):
                gap = flat[b] - flat[a]
                far = np.maximum(np.linalg.norm(gap, axis=1), 1e-9)
                pull = gap * ((far - rest) / far * 0.5 * give)[:, None]
                np.add.at(push, a, pull)
                np.add.at(push, b, -pull)
            flat += push / share[:, None] * 1.9
            flat[fixed] = home[fixed]
        if field is not None:
            for _ in range(2):
                p = flat.astype(np.float32)
                d = field(p)
                near = d < 0.006
                if not near.any():
                    break
                q = p[near]
                e = 0.002
                slope = np.stack([field(q + np.eye(3, dtype=np.float32)[k] * e) - field(q - np.eye(3, dtype=np.float32)[k] * e) for k in range(3)], axis=1)
                slope /= np.maximum(np.linalg.norm(slope, axis=1, keepdims=True), 1e-6)
                flat[near] += slope * (0.006 - d[near])[:, None]
                # What touches drags rather than slides.
                before[near] = flat[near] - (flat[near] - before[near]) * 0.4
            flat[fixed] = home[fixed]
    return flat.reshape(at.shape)


# ------------------------------------------------------------------ lettering
class Lettering:
    """Words painted, stenciled, or chalked on the props, drawn into one image that their
    materials read. Each of its channels is an ink. The bottom left corner stays blank,
    which is where a surface with no lettering looks."""

    WIDE, TALL, SCALE = 2048, 2048, 640  # the image's pixels, and pixels to the meter

    def __init__(self):
        self.pixels = np.zeros((self.TALL, self.WIDE, 4), dtype=np.float32)
        self.pixels[..., 3] = 1
        self.shelf = [16, 8, 0]  # where the next design goes: x, y, and the height of its row
        self.places = {}
        self.image = bpy.data.images.new("Lettering", self.WIDE, self.TALL)
        self.image.colorspace_settings.name = "Non-Color"

    def design(self, name, width, height, lines=(), bars=()):
        """Draws a design `width` by `height` meters. Lines are (text, font, size, x, z, ink)
        and bars are (x0, x1, z0, z1, ink), measured from its middle."""
        w, h = round(width * self.SCALE), round(height * self.SCALE)
        x, y, tall = self.shelf
        if x + w + 8 > self.WIDE:
            x, y, tall = 16, y + tall + 8, 0
        if y + h > self.TALL:
            raise ValueError(f"No room is left for the lettering {name}.")
        fine = np.zeros((h * 3, w * 3, 3), dtype=np.float32)
        middle = np.array([w, h]) * 1.5
        for x0, x1, z0, z1, which in bars:
            a, c = (round(v * self.SCALE * 3 + middle[0]) for v in (x0, x1))
            b, d = (round(v * self.SCALE * 3 + middle[1]) for v in (z0, z1))
            fine[max(b, 0) : d, max(a, 0) : c, which] = 1
        for text, font, size, at_x, at_z, which in lines:
            for triangle in _outline(text, font, size, width * 0.96 - 2 * abs(at_x)):
                _fill(fine[..., which], (triangle + (at_x, at_z)) * self.SCALE * 3 + middle)
        self.pixels[y : y + h, x : x + w, :3] = fine.reshape(h, 3, w, 3, 3).mean(axis=(1, 3))
        self.places[name] = (x + w / 2, y + h / 2, width, height)
        self.shelf = [x + w + 8, y, max(tall, h)]
        self.image.pixels.foreach_set(self.pixels.ravel())
        self.image.update()
        self.image.pack()

    def place(self, bm, name, middle, right, up, facing=None, faces=None, stretch=1.0):
        """Puts a design on the faces that look its way, about the point `middle`."""
        x, y, width, height = self.places[name]
        layer = bm.loops.layers.uv.get(PRINT) or bm.loops.layers.uv.new(PRINT)
        middle, right, up = Vector(middle), Vector(right).normalized(), Vector(up).normalized()
        out = right.cross(up) if facing is None else Vector(facing)
        for face in bm.faces if faces is None else faces:
            face.normal_update()
            if face.normal.dot(out) < 0.35:
                continue
            spots = [((loop.vert.co - middle).dot(right) / stretch, (loop.vert.co - middle).dot(up) / stretch) for loop in face.loops]
            if any(all(sign * spot[axis] > half for spot in spots) for axis, half in enumerate((width / 2, height / 2)) for sign in (-1, 1)):
                continue
            for loop, (u, v) in zip(face.loops, spots):
                u = min(max(u, -width / 2), width / 2) * self.SCALE + x
                v = min(max(v, -height / 2), height / 2) * self.SCALE + y
                loop[layer].uv = (u / self.WIDE, v / self.TALL)


def _outline(text, font, size, widest):
    """The triangles of some lettering, centered, in the plane, and no wider than `widest`."""
    curve = bpy.data.curves.new("Letters", "FONT")
    curve.body = text
    curve.font = bpy.data.fonts.load(os.path.join(FONTS, "Pacifico.ttf" if font == "Pacifico" else "Teko-SemiBold.ttf"), check_existing=True)
    curve.size = size
    curve.resolution_u = 5
    obj = bpy.data.objects.new("Letters", curve)
    bpy.context.scene.collection.objects.link(obj)
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)[:, :2]
    corners = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("vertices", corners)
    bpy.data.objects.remove(obj)
    bpy.data.curves.remove(curve)
    bpy.data.meshes.remove(me)
    low, high = co.min(axis=0), co.max(axis=0)
    co = co - (low + high) / 2
    wide = high[0] - low[0]
    if wide > widest:
        co[:, 0] *= widest / wide
    return co[corners].reshape(-1, 3, 2)


def _fill(image, triangle):
    """Fills one triangle of an image, given in pixels."""
    low = np.maximum(np.floor(triangle.min(axis=0)).astype(int), 0)
    high = np.minimum(np.ceil(triangle.max(axis=0)).astype(int) + 1, image.shape[::-1])
    if (high <= low).any():
        return
    x, y = np.meshgrid(np.arange(low[0], high[0]) + 0.5, np.arange(low[1], high[1]) + 0.5)
    inside = [(q[0] - p[0]) * (y - p[1]) - (q[1] - p[1]) * (x - p[0]) for p, q in zip(triangle, np.roll(triangle, -1, axis=0))]
    hit = np.all([d >= -0.01 for d in inside], axis=0) | np.all([d <= 0.01 for d in inside], axis=0)
    image[low[1] : high[1], low[0] : high[0]][hit] = 1


# ------------------------------------------------------------------ finishing
def viewpoints(center, reach=3.5, heights=(0.95, 1.7, 3.0), count=16):
    """Places a viewer may stand around a prop, in its own axes."""
    spots = [Vector((center[0] + reach * math.cos(a), center[1] + reach * math.sin(a), z)) for z in heights for a in (math.tau * k / count for k in range(count))]
    return spots


class Prop:
    """The parts of one prop, built about its own origin."""

    def __init__(self, name, at, turn):
        self.name = name
        self.place = Matrix.Translation(at) @ Matrix.Rotation(turn, 4, "Z")
        self.parts = []

    def add(self, name, bm, material, smooth=50, closed=True, texels=None):
        """Finishes some shapes as a mesh in one material."""
        obj = shapes.finished(f"{self.name}{name}", bm, material, smooth, closed)
        if texels is not None:
            share = obj.data.attributes.get("texels") or obj.data.attributes.new("texels", "FLOAT", "FACE")
            share.data.foreach_set("value", [texels] * len(share.data))
        obj["bake"] = "Props"
        self.parts.append(obj)
        return obj

    def adopt(self, obj, material):
        """Takes in a mesh object made elsewhere, such as from a distance field."""
        obj.data.materials.append(material)
        if S.LAYOUT not in obj.data.uv_layers:
            S.unfold(obj)
        obj["bake"] = "Props"
        self.parts.append(obj)

    def live(self, name, bm, material, bake="Emissive"):
        """A mesh that the web scene draws with a material of its own."""
        obj = shapes.finished(name, bm, material, 60, closed=False)
        if S.LAYOUT not in obj.data.uv_layers:
            S.unfold(obj)
        obj.data.transform(self.place)
        obj["bake"] = bake
        obj.hide_render = bake == "Glass"
        return obj

    def light(self, name, kind, at, energy, color, **settings):
        lamp = bpy.data.lights.new(name, kind)
        lamp.energy = energy
        lamp.color = color
        for key, value in settings.items():
            setattr(lamp, key, value)
        obj = bpy.data.objects.new(name, lamp)
        bpy.context.scene.collection.objects.link(obj)
        obj.matrix_world = self.place @ (at if isinstance(at, Matrix) else Matrix.Translation(at))
        return obj

    def finish(self, viewers):
        """Drops what no viewer can see, lays out the rest, and puts it on the street."""
        _drop_hidden(self.parts, viewers)
        # A part no viewer can see has nothing left, and Cycles can't bake a mesh with no faces.
        for obj in [o for o in self.parts if not o.data.polygons]:
            self.parts.remove(obj)
            bpy.data.objects.remove(obj)
        for obj in self.parts:
            if S.LAYOUT not in obj.data.uv_layers:
                S.unfold(obj)
            obj.data.uv_layers.active = obj.data.uv_layers[S.LAYOUT]
            obj.data.transform(self.place)
            obj["laid_out"] = "rectangles"
        return self.parts


def _drop_hidden(parts, viewers):
    """Removes the faces that can't be seen from any of `viewers`, so that they take no
    texture from those that can. A small face that carries on smoothly from one that is
    seen stays too, in case a viewer between those sees it."""
    verts, polygons = [], []
    for part in parts:
        base = len(verts)
        verts += [v.co[:] for v in part.data.vertices]
        polygons += [[base + i for i in p.vertices] for p in part.data.polygons]
    tree = BVHTree.FromPolygons(verts, polygons)
    spots = np.array([tuple(v) for v in viewers])

    def seen(point, normal):
        way = spots - np.array(point)
        facing = way @ np.array(normal) / np.linalg.norm(way, axis=1)
        start = point + normal * 0.0012
        for k in np.argsort(-facing):
            if facing[k] < 0.02:
                return False
            to = Vector(way[k])
            if tree.ray_cast(start, to, to.length)[0] is None:
                return True
        return False

    for part in parts:
        bm = bmesh.new()
        bm.from_mesh(part.data)
        hidden = set()
        for face in bm.faces:
            middle = face.calc_center_median()
            corners = list(face.verts)
            some = corners[:: max(1, len(corners) // 6)]
            spread = [middle, *(middle.lerp(v.co, t) for t in ((0.85,) if face.calc_area() < 0.01 else (0.92, 0.5)) for v in some)]
            if not any(seen(p, face.normal) for p in spread):
                hidden.add(face)

        def carries_on(face):
            return face.calc_area() < 0.004 and any(o not in hidden and o.normal.dot(face.normal) > 0.75 for e in face.edges for o in e.link_faces if o is not face)

        hidden = [face for face in hidden if not carries_on(face)]
        bmesh.ops.delete(bm, geom=hidden, context="FACES")
        bm.to_mesh(part.data)
        bm.free()
