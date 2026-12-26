"""Shapes made from arrays: noise, distance fields, and the meshes they become.

A distance field is a function that takes points, an array of (n, 3), and
returns how far each is outside a solid, negative inside. Fields add and
subtract with rounded joins, which is what makes cast metal and broken
concrete look like one piece rather than parts pushed together.
"""

import bpy
import numpy as np


# --------------------------------------------------------------------- noise
def _hash(i, j, k, seed):
    """Whole numbers to an even spread over 0..1."""
    h = (i * 374761393 + j * 668265263 + k * 2147483647 + seed * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 16)) * 2246822519) & 0xFFFFFFFF
    return ((h ^ (h >> 13)) & 0xFFFFFF).astype(np.float32) / 0xFFFFFF


def noise(points, size, octaves=1, seed=0, gain=0.5):
    """Smooth noise from about -1 to 1, with features about `size` meters across."""
    total = np.zeros(len(points), dtype=np.float32)
    weight, height = 1.0, 0.0
    for octave in range(octaves):
        at = points * (2.03**octave / size) + 17.31 * octave
        cell = np.floor(at).astype(np.int64)
        t = (at - cell).astype(np.float32)
        t = t * t * t * (t * (t * 6 - 15) + 10)
        value = 0.0
        for dx in (0, 1):
            wx = t[:, 0] if dx else 1 - t[:, 0]
            for dy in (0, 1):
                wy = t[:, 1] if dy else 1 - t[:, 1]
                for dz in (0, 1):
                    wz = t[:, 2] if dz else 1 - t[:, 2]
                    value = value + wx * wy * wz * _hash(cell[:, 0] + dx, cell[:, 1] + dy, cell[:, 2] + dz, seed + octave)
        total += weight * (value * 2 - 1)
        height += weight
        weight *= gain
    return total / height


def grid_noise(across, up, size, octaves=1, seed=0, gain=0.5):
    """The same kind of noise on a grid, given where its columns and rows are, as an
    image of (rows, columns). Grids that overlap agree where they do. Features finer
    than two steps of the grid are left out."""
    finest = 2 * max(np.ptp(across) / len(across), np.ptp(up) / len(up))
    total = np.zeros((len(up), len(across)), dtype=np.float32)
    weight, height = 1.0, 0.0
    for octave in range(octaves):
        step = max(size / 2**octave, finest)
        cells, shares = [], []
        for at in (across, up):
            place = np.asarray(at, dtype=np.float64) / step + 31.7 * octave
            cell = np.floor(place).astype(np.int64)
            t = (place - cell).astype(np.float32)
            cells.append(cell)
            shares.append(t * t * t * (t * (t * 6 - 15) + 10))
        low = [cell.min() for cell in cells]
        i = np.arange(low[0], cells[0].max() + 2)[None, :]
        j = np.arange(low[1], cells[1].max() + 2)[:, None]
        lattice = _hash(i, j, 0, seed * 101 + octave) * 2 - 1
        (column, row), (tx, ty) = [cell - start for cell, start in zip(cells, low)], shares
        # Between lattice points along one axis, then the other.
        rows = lattice[row] * (1 - ty)[:, None] + lattice[row + 1] * ty[:, None]
        total += weight * (rows[:, column] * (1 - tx) + rows[:, column + 1] * tx)
        height += weight
        weight *= gain
    return total / height


def smoothstep(low, high, x):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


# ----------------------------------------------------------- distance fields
def union(a, b, blend=0.0):
    if blend <= 0:
        return np.minimum(a, b)
    h = np.maximum(blend - np.abs(a - b), 0) / blend
    return np.minimum(a, b) - h * h * blend / 4


def subtract(a, b, blend=0.0):
    return -union(-a, b, blend)


def rounded_box(p, center, size, radius):
    q = np.abs(p - np.asarray(center, dtype=np.float32)) - np.asarray(size, dtype=np.float32) / 2 + radius
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(axis=1), 0) - radius


def ellipsoid(p, center, radii):
    radii = np.asarray(radii, dtype=np.float32)
    q = (p - np.asarray(center, dtype=np.float32)) / radii
    near = np.linalg.norm(q, axis=1)
    return near * (near - 1) / np.maximum(np.linalg.norm(q / radii, axis=1), 1e-6)


def capsule(p, a, b, radius_a, radius_b=None):
    """A rod from a to b with round ends, tapering if it has two radii."""
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    t = np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
    radius = radius_a if radius_b is None else radius_a + (radius_b - radius_a) * t
    return np.linalg.norm(p - a - t[:, None] * (b - a), axis=1) - radius


# -------------------------------------------------------------------- meshes
CORNERS = np.array([(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)])
EDGES = [(a, b) for a in range(8) for b in range(a + 1, 8) if np.abs(CORNERS[a] - CORNERS[b]).sum() == 1]


def solid(name, field, low, high, step, triangles=None, detail=None):
    """The surface of a distance field inside a box, as a mesh object.

    The field is sampled every `step` meters. `detail` returns a distance to add,
    such as noise; it is asked only about points near the surface, since most of
    the box isn't. `triangles` is about how many to keep: flat areas lose theirs
    first.
    """
    low = np.asarray(low, dtype=np.float32)
    # Look at the middle of each block of samples first: most blocks are far from
    # the surface, and one distance settles all of theirs.
    block = 8
    blocks = np.ceil(((np.asarray(high) - low) / step + 1) / block).astype(int)
    index = np.stack(np.meshgrid(*(np.arange(n) for n in blocks), indexing="ij"), axis=3).reshape(-1, 3)
    middle = low + (index * block + (block - 1) / 2).astype(np.float32) * step
    far = field(middle)
    values = np.repeat(np.repeat(np.repeat(far.reshape(blocks), block, 0), block, 1), block, 2).astype(np.float32)
    close = index[np.abs(far) < block * step * 0.87 * 1.5 + 0.03]
    inside = np.stack(np.meshgrid(*(np.arange(block),) * 3, indexing="ij"), axis=3).reshape(-1, 3)
    for some in np.array_split(close, max(1, len(close) // 1000)):
        at = (some[:, None] * block + inside[None]).reshape(-1, 3)
        p = low + at.astype(np.float32) * step
        d = field(p).astype(np.float32)
        if detail is not None:
            near = np.abs(d) < 0.05
            d[near] += detail(p[near])
        values[tuple(at.T)] = d
    verts, quads = _surface(values)
    obj = mesh(name, verts * step + low, quads)
    if triangles is not None and len(quads) * 2 > triangles:
        thin(obj, triangles / (len(quads) * 2))
    return obj


def _surface(values):
    """Surface nets: one vertex in each cell the surface crosses, joined across the edges it crosses."""
    inside = values < 0
    count = np.zeros(np.array(values.shape) - 1, dtype=np.int8)
    for x, y, z in CORNERS:
        count += inside[x : x + count.shape[0], y : y + count.shape[1], z : z + count.shape[2]]
    cells = np.argwhere((count > 0) & (count < 8))
    number = np.full(count.shape, -1, dtype=np.int64)
    number[tuple(cells.T)] = np.arange(len(cells))
    at = np.stack([values[tuple((cells + c).T)] for c in CORNERS], axis=1)
    total = np.zeros((len(cells), 3), dtype=np.float32)
    crossings = np.zeros(len(cells), dtype=np.float32)
    for a, b in EDGES:
        crossed = (at[:, a] < 0) != (at[:, b] < 0)
        t = at[crossed, a] / (at[crossed, a] - at[crossed, b])
        total[crossed] += CORNERS[a] + t[:, None] * (CORNERS[b] - CORNERS[a])
        crossings[crossed] += 1
    verts = cells + total / crossings[:, None]
    quads = []
    for axis in range(3):
        u, v = np.eye(3, dtype=int)[[(axis + 1) % 3, (axis + 2) % 3]]
        along = np.eye(3, dtype=int)[axis]
        first = inside[tuple(slice(0, n - a) for n, a in zip(inside.shape, along))]
        second = inside[tuple(slice(a, None) for a in along)]
        edges = np.argwhere(first != second)
        # Edges on the box's own sides have no cells around them.
        fits = np.all((edges >= u + v) & (edges < np.array(count.shape)), axis=1)
        edges = edges[fits]
        ring = np.stack([number[tuple((edges - s).T)] for s in (u + v, v, along * 0, u)], axis=1)
        outward = first[tuple(edges.T)]
        quads.append(np.where(outward[:, None], ring, ring[:, ::-1]))
    return verts, np.concatenate(quads)


def mesh(name, verts, faces):
    me = bpy.data.meshes.new(name)
    corners = faces.shape[1]
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", np.asarray(verts, dtype=np.float32).ravel())
    me.loops.add(faces.size)
    me.loops.foreach_set("vertex_index", faces.astype(np.int32).ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.arange(0, faces.size, corners, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    me.shade_smooth()
    return obj


def apply_modifier(obj, kind, **settings):
    modifier = obj.modifiers.new(kind, kind)
    for key, value in settings.items():
        setattr(modifier, key, value)
    with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
        bpy.ops.object.modifier_apply(modifier=modifier.name)


def thin(obj, share):
    """Keeps a share of the triangles, spending them where the surface bends."""
    apply_modifier(obj, "DECIMATE", ratio=share)


def image(name, pixels, holds):
    """An image from an array of (rows from the bottom, columns, 3 channels), packed in the
    .blend. It `holds` "colors", "numbers" from 0 to 1, or "vectors", which alone need
    more than 8 bits, and take four times the memory of the rest."""
    h, w = pixels.shape[:2]
    img = bpy.data.images.new(name, w, h, float_buffer=holds == "vectors", alpha=False)
    full = np.ones((h, w, 4), dtype=np.float32)
    if holds == "colors":
        pixels = np.where(pixels <= 0.0031308, pixels * 12.92, 1.055 * np.maximum(pixels, 0.0031308) ** (1 / 2.4) - 0.055)
    else:
        img.colorspace_settings.name = "Non-Color"
    full[..., :3] = pixels
    img.pixels.foreach_set(full.ravel())
    img.update()
    img.pack()
    return img


# ------------------------------------------------------------ texture layouts
LAYOUT = "Bake"


def unfold(obj):
    """Lays a mesh out automatically, for shapes with no layout of their own."""
    me = obj.data
    me.uv_layers.active = me.uv_layers.get(LAYOUT) or me.uv_layers.new(name=LAYOUT)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")


def layout(obj):
    uv = np.empty(len(obj.data.loops) * 2, dtype=np.float32)
    obj.data.uv_layers[LAYOUT].data.foreach_get("uv", uv)
    return uv.reshape(-1, 2)


def set_layout(obj, uv):
    layer = obj.data.uv_layers.get(LAYOUT) or obj.data.uv_layers.new(name=LAYOUT)
    layer.data.foreach_set("uv", np.asarray(uv, dtype=np.float32).ravel())
    layer.active_render = True
    obj["unwrapped"] = True


def fit(obj, low, high):
    """Moves and scales a layout, keeping its proportions, into a corner of the image."""
    uv = layout(obj)
    start = uv.min(axis=0)
    scale = ((np.array(high) - low) / np.maximum(uv.max(axis=0) - start, 1e-6)).min()
    set_layout(obj, (uv - start) * scale + low)
