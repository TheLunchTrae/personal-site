"""The cobbles around the gumball machine: setts laid in courses, worn round and
chipped, in ground that dips below the waterline where the puddles are.

The ground is sculpted as a height image, two millimeters to a pixel. A light
mesh follows it, and its true slope and coloring ride along as images laid flat
over the patch, so the bake sees every chip that the mesh leaves out.
"""

from dataclasses import dataclass

import bpy
import materials as M
import numpy as np
import sculpt as S
from nodes import Tree, rgba

# The patch: a square of ground, its near-left corner and its side, in meters.
CORNER = (-4.0, -4.7)
SIDE = 8.0
PIXELS = 4096
# Around the patch the street's ground is flat. The patch overlaps it by this
# much and ends along the edges of its stones, so no straight seam shows.
OVERLAP = 0.45
HOLE = (CORNER[0] + OVERLAP, CORNER[1] + OVERLAP, CORNER[0] + SIDE - OVERLAP, CORNER[1] + SIDE - OVERLAP)
# The least and greatest width of a course, and how far the courses turn from the street's line.
COURSE = (0.092, 0.152)
SLANT = -19
JOINT = 0.011
# The tar repair: its middle, and half its length and width.
REPAIR = (-2.35, -1.75, 0.95, 0.34)


@dataclass
class Setts:
    """What each pixel knows of the stone it is in."""

    edge: np.ndarray  # meters in from the stone's edge; negative in the joint
    across: np.ndarray  # meters from its middle, along the course
    along: np.ndarray
    stone: np.ndarray  # its number

    def each(self, seed, low=0.0, high=1.0):
        """A random number per stone, spread over its pixels."""
        values = np.random.default_rng(seed).uniform(low, high, self.stone.max() + 1).astype(np.float32)
        return values[self.stone]


def lay(x, y):
    """Courses of setts across the patch, laid by eye and shifted since: they run at a
    slant to the street, bend, and pinch, and no two are the same width."""
    n = PIXELS
    slant = np.radians(SLANT)
    cx, cy = x - SIDE / 2, y - SIDE / 2
    bend = S.image_noise(n, 2, 2, 1) * 0.2 + S.image_noise(n, 9, 2, 6) * 0.03
    drift = S.image_noise(n, 3, 2, 12) * 0.1
    # Hand-dressed edges wobble; a finer wobble breaks them up.
    wx = S.image_noise(n, 110, 2, 2) * 0.0075 + S.image_noise(n, 620, 1, 3) * 0.0015
    wy = S.image_noise(n, 110, 2, 4) * 0.0075 + S.image_noise(n, 620, 1, 5) * 0.0015
    rng = np.random.default_rng(1942)
    # The turned patch reaches this far from its middle, with room for the bends.
    reach = SIDE * 0.75 + 0.5
    u = cx * np.cos(slant) + cy * np.sin(slant) + drift + reach
    v = cy * np.cos(slant) - cx * np.sin(slant) + bend + reach
    tops = np.cumsum(rng.uniform(*COURSE, int(2 * reach / COURSE[0])))
    course = np.searchsorted(tops, v.ravel()).reshape(v.shape)
    deep = np.diff(tops, prepend=0)[course].astype(np.float32)
    along = (v - tops[course] + deep / 2).astype(np.float32)
    # Mostly oblongs, with squares and a few long ones to close up a course.
    rows, count = len(tops), int(2 * reach / 0.1)
    widths = np.where(rng.random((rows, count)) < 0.22, rng.uniform(0.085, 0.115, (rows, count)), rng.uniform(0.115, 0.235, (rows, count)))
    ends = np.cumsum(widths, axis=1) - rng.uniform(0, 0.2, (rows, 1))
    # One long line of stone ends, course after course, so one search finds every pixel's stone.
    length = float(ends.max()) + 1.0
    line = (ends + np.arange(rows)[:, None] * length).ravel()
    number = np.maximum(np.searchsorted(line, (u.astype(np.float64) + course * length).ravel()).reshape(x.shape), 1)
    half = ((line[number] - line[number - 1]) / 2).astype(np.float32)
    across = (u - ((line[number] + line[number - 1]) / 2 - course * length)).astype(np.float32)
    stones = Setts(x, x, x, number)
    # Each stone sits a little turned, and is a little smaller than its place.
    turn = stones.each(7, -0.1, 0.1)
    a = across + along * turn + wx + stones.each(8, -0.005, 0.005)
    b = along - across * turn + wy + stones.each(9, -0.006, 0.006)
    gap = JOINT / 2 + stones.each(10, 0.0, 1.0) ** 2 * 0.011
    radius = stones.each(11, 0.012, 0.042)
    qx = np.abs(a) - (half - gap) + radius
    qy = np.abs(b) - (deep / 2 - gap) + radius
    outside = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - radius
    return Setts(-outside, a, b, number)


def repair(x, y):
    """How far inside the old tar repair each pixel is, in meters: where the street was
    dug up for a pipe, and filled by someone in a hurry."""
    n = PIXELS
    turn = np.radians(31)
    dx, dy = x + CORNER[0] - REPAIR[0], y + CORNER[1] - REPAIR[1]
    u, v = dx * np.cos(turn) + dy * np.sin(turn), dy * np.cos(turn) - dx * np.sin(turn)
    inside = np.minimum(REPAIR[2] - np.abs(u), REPAIR[3] - np.abs(v))
    return inside + S.image_noise(n, 7, 3, 76) * 0.2 + S.image_noise(n, 22, 4, 70) * 0.12 + S.image_noise(n, 160, 2, 71) * 0.012


def puddle_field():
    """The noise that decides where the street's puddles are, sampled over the patch,
    so the patch's puddles carry on into the painted ones around it."""
    size = 512
    bpy.ops.mesh.primitive_plane_add(size=SIDE, location=(CORNER[0] + SIDE / 2, CORNER[1] + SIDE / 2, 0))
    plane = bpy.context.active_object
    mat = bpy.data.materials.new("PuddleField")
    t = Tree(mat)
    field = t.noise(t.node("ShaderNodeNewGeometry").outputs["Position"], M.PLAZA_PUDDLES[0], detail=3.0, roughness=0.55)
    emit = t.node("ShaderNodeEmission")
    t.link(field.outputs["Fac"], emit.inputs["Color"])
    t.output(emit.outputs[0])
    img = bpy.data.images.new("PuddleField", size, size, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    target = t.node("ShaderNodeTexImage")
    target.image = img
    t.nt.nodes.active = target
    plane.data.materials.append(mat)
    bpy.context.scene.cycles.samples = 1
    bpy.ops.object.bake(type="EMIT")
    pixels = np.empty(size * size * 4, dtype=np.float32)
    img.pixels.foreach_get(pixels)
    field = pixels.reshape(size, size, 4)[..., 0]
    bpy.data.objects.remove(plane)
    bpy.data.images.remove(img)
    bpy.data.materials.remove(mat)
    at = np.clip((np.arange(PIXELS) + 0.5) * size / PIXELS - 0.5, 0, size - 1.001)
    cell = at.astype(int)
    t = (at - cell).astype(np.float32)
    rows = field[cell] * (1 - t)[:, None] + field[cell + 1] * t[:, None]
    return rows[:, cell] * (1 - t) + rows[:, cell + 1] * t


def mix(a, b, share):
    return a + (b - a) * share[..., None]


def color(value):
    return np.array(rgba(value)[:3], dtype=np.float32)


def sculpt():
    """The ground's height, and what it looks like: color, roughness, and gloss."""
    n = PIXELS
    at = (np.arange(n, dtype=np.float32) + 0.5) * SIDE / n
    x, y = np.meshgrid(at, at)
    s = lay(x, y)
    rim = np.minimum(np.minimum(x, SIDE - x), np.minimum(y, SIDE - y))
    inner = S.smoothstep(OVERLAP, OVERLAP + 0.7, rim)

    # Where the stones' tops lie: proud where it is dry, sunk under the puddles.
    wetness = puddle_field() - M.PLAZA_PUDDLES[1]
    lie = np.interp(wetness, [-0.12, -0.03, 0.03, 0.1, 0.16], [0.017, 0.012, 0.005, -0.003, -0.012]).astype(np.float32)
    lie = np.where(lie > 0, lie * (0.3 + 0.7 * inner), lie)
    # The bed has settled into hollows, and single stones have sunk, risen, or gone.
    lie += (S.image_noise(n, 9, 2, 20) * 0.013 + S.image_noise(n, 4, 2, 19) * 0.008) * inner
    sunk = s.each(21) < 0.06
    gone = (s.each(18) < 0.018) & (inner > 0.5)
    settle = s.each(22, -0.009, 0.006) - 0.011 * sunk - 0.06 * gone

    # A sett: shoulders worn round, a crowned top, a tilt, and a dressed face.
    lumps = S.image_noise(n, 190, 3, 23)
    shoulder = s.each(24, 0.014, 0.03)
    t = np.clip(s.edge / shoulder, 0, 1)
    height = 0.026
    top = height * (np.sqrt(1 - (1 - t) ** 2) - 1)
    top += 0.0035 * np.clip(s.edge / 0.06, 0, 1)
    top += s.across * s.each(25, -0.1, 0.1) + s.along * s.each(26, -0.12, 0.12)
    top += lumps * 0.0023 * s.each(27, 0.4, 1.9)
    # Bites out of the edges, flat-floored and sharp-lipped, as granite breaks.
    bites = S.image_noise(n, 95, 2, 28) + s.each(29, -0.35, 0.18)
    bite = S.smoothstep(0.32, 0.4, bites) * S.smoothstep(0.036, 0.012, s.edge)
    top -= bite * (0.0055 + 0.0025 * S.image_noise(n, 420, 2, 30))
    # A few stones have cracked through.
    lean = s.each(31, -1.2, 1.2)
    line = np.abs(s.across + s.along * lean + s.each(32, -0.025, 0.025) + S.image_noise(n, 240, 3, 33) * 0.006)
    cracked = s.each(34) < 0.07
    crack = np.where(cracked, S.smoothstep(0.0032, 0.0006, line), 0)
    top -= crack * 0.007
    pits = S.smoothstep(0.42, 0.75, S.image_noise(n, 1300, 1, 35))
    top -= pits * 0.0008
    grain = np.random.default_rng(36).normal(0, 1, (n, n)).astype(np.float32)
    grain = (grain + np.roll(grain, 1, 0) + np.roll(grain, 1, 1) + np.roll(grain, (1, 1), (0, 1))) / 2
    top += grain * 0.00005

    # The joints: grit and silt, packed high in some places and washed out in others.
    packed = S.image_noise(n, 26, 3, 40)
    grit = S.image_noise(n, 900, 2, 41)
    pebbles = S.smoothstep(0.3, 0.7, S.image_noise(n, 640, 1, 42))
    silt = -0.0165 + packed * 0.0065 + grit * 0.0013 + pebbles * 0.0028
    stone_top = lie + settle + top
    silt_top = lie + silt
    is_stone = stone_top > silt_top
    ground = np.maximum(stone_top, silt_top)
    # Tar laps over the stones' tops at its edge, sags in the middle, and has cracked.
    tar = repair(x, y)
    cells = np.abs(S.image_noise(n, 30, 3, 72))
    split = S.smoothstep(0.03, 0.0, cells) * S.smoothstep(0.02, 0.1, tar)
    chippings = S.image_noise(n, 760, 2, 73)
    tar_top = lie + 0.0025 - 0.01 * S.smoothstep(0.0, 0.3, tar) + S.image_noise(n, 34, 3, 74) * 0.0035 + chippings * 0.0011 - split * 0.005
    is_tar = (tar > 0) & (tar_top > ground - 0.008 * S.smoothstep(0.0, 0.06, tar) - 0.0005)
    ground = np.where(is_tar, tar_top, ground)
    is_stone &= ~is_tar
    depth = -ground
    water = S.smoothstep(-0.0006, 0.0022, depth)

    # Color. Setts from a few quarries, dark with rain.
    pick = s.each(50)[..., None]
    quarry = [color(c) for c in ("#4a4643", "#3b3a3d", "#54483f", "#4b3d38", "#605a53", "#2f2e31")]
    stops = np.linspace(0, 1, len(quarry) + 1)
    base = np.zeros((n, n, 3), dtype=np.float32)
    for i, tone in enumerate(quarry):
        base += np.where((pick >= stops[i]) & (pick <= stops[i + 1]), tone, 0)
    base *= s.each(51, 0.72, 1.18)[..., None]
    base *= (1 + 0.38 * S.image_noise(n, 60, 4, 52) + 0.2 * lumps)[..., None]
    speck = S.image_noise(n, 2000, 1, 53)
    base = mix(base, base * 0.35, S.smoothstep(0.45, 0.8, speck) * 0.6)
    base = mix(base, base * 1.7 + 0.01, S.smoothstep(0.55, 0.85, -speck) * 0.55)
    # Traffic polishes the crowns pale; bites show fresh stone.
    crown = S.smoothstep(0.012, 0.045, s.edge)
    base = mix(base * 0.62, base, crown)
    base = mix(base, base * 1.35 + 0.012, np.clip(bite, 0, 1) * 0.55)
    base = mix(base, base * 0.2, crack)
    soil = color("#1c1511") * (1 + 0.5 * grit + 0.45 * packed)[..., None]
    soil = mix(soil, color("#4a4238"), pebbles * 0.45)
    moss = S.smoothstep(0.05, 0.4, S.image_noise(n, 17, 4, 54)) * S.smoothstep(-0.25, 0.35, S.image_noise(n, 330, 2, 55))
    soil = mix(soil, color("#28301a") * (1 + 0.4 * grit)[..., None], moss * 0.8)
    creep = moss * S.smoothstep(0.014, 0.0, s.edge) * 0.6
    base = mix(base, color("#28301a"), creep)
    # Silt washes over the low stones and dries in the hollows.
    grime = S.smoothstep(-0.05, 0.55, S.image_noise(n, 9, 5, 56) + 0.25 * lumps)
    base = mix(base, color("#17110d"), grime * 0.5)
    tone = np.where(is_stone[..., None], base, soil)
    pitch = color("#1d1a19") * (1 + 0.3 * S.image_noise(n, 50, 3, 75))[..., None]
    pitch = mix(pitch, color("#5a534b"), S.smoothstep(0.1, 0.9, chippings) * 0.35)
    pitch = mix(pitch, pitch * 0.25, split)
    tone = np.where(is_tar[..., None], pitch, tone)

    # Gloss: a film of rain on the crowns, pooled in the hollows, thin on the edges.
    film = S.image_noise(n, 34, 4, 57) * 0.5 + 0.5
    rough = np.where(is_stone, 0.16 + 0.24 * film + 0.12 * s.each(58) + 0.05 * grit, 0.5 + 0.1 * grit)
    rough = np.where(is_stone, rough + 0.12 * pits, rough)
    rough = np.where(is_tar, 0.34 + 0.16 * film + 0.1 * chippings, rough)
    # Beside a puddle everything is soaked, but still rougher than water, which the
    # site's shader tells from stone by its smoothness.
    near = S.smoothstep(0.009, 0.0, ground)
    rough = rough * (1 - near) + near * np.minimum(rough, np.where(is_stone, 0.18, 0.3))
    tone = mix(tone, tone * 0.62, near)

    # Water: silty, so the ground under it fades with depth.
    murk = 1 - np.exp(-np.maximum(depth, 0) * 85)
    under = mix(tone * 0.55, color("#0b0908"), murk)
    tone = mix(tone, under, water)
    rough = rough * (1 - water) + 0.012 * water
    gloss = 0.5 * (1 - water) + 0.5 * water
    # Water climbs a little up whatever stands in it, so its edge is a curve and not a crease.
    seen = 0.5 * (ground + np.sqrt(ground * ground + 0.0014**2))
    # Outside the hole the patch must stay above the flat street.
    seen = np.where(rim < OVERLAP + 0.02, np.maximum(seen, 0.0016), seen)
    return seen, tone, rough, gloss, s, rim


def slopes(height):
    """The unit normal at each pixel of a height image."""
    step = SIDE / PIXELS
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * step)
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2 * step)
    size = np.sqrt(dx * dx + dy * dy + 1)
    return np.stack([-dx / size, -dy / size, 1 / size], axis=2)


def cobbles(bake):
    height, tone, rough, gloss, setts, rim = sculpt()
    mat = bpy.data.materials.new("Cobbles")
    t = Tree(mat)
    uv = t.node("ShaderNodeUVMap", uv_map="Bake").outputs[0]

    def texture(name, pixels):
        n = t.node("ShaderNodeTexImage", interpolation="Linear", extension="EXTEND")
        n.image = S.image(name, pixels)
        t.set(n, "Vector", uv)
        return n.outputs["Color"]

    data = t.separate(texture("CobbleGloss", np.stack([rough, gloss, rough], axis=2)))
    turned = t.node("ShaderNodeNormalMap", space="WORLD", inputs={"Strength": 1.0})
    # Blender's world-space normal maps store y and z facing the other way.
    t.set(turned, "Color", texture("CobbleSlope", slopes(height) * 0.5 + 0.5))
    bsdf = t.principled(**{"Base Color": texture("CobbleTone", np.clip(tone, 0.002, 1)), "Roughness": data[0], "Specular IOR Level": data[1]})
    t.set(bsdf, "Normal", turned.outputs[0])
    t.output(bsdf.outputs[0])

    # A grid over the patch, its rows ending along the edges of stones.
    every = 5
    n = PIXELS // every
    index = np.arange(n) * every + every // 2
    z = height[np.ix_(index, index)]
    at = (index + 0.5) * SIDE / PIXELS
    gx, gy = np.meshgrid(at, at)
    # Whole stones are kept or left out, by where in a ragged border they are.
    ragged = OVERLAP * 0.5 + setts.each(60, -0.16, 0.16)
    number = setts.stone[np.ix_(index, index)]
    distance = rim[np.ix_(index, index)]
    total = np.bincount(number.ravel(), distance.ravel())
    middle = total / np.maximum(np.bincount(number.ravel()), 1)
    kept = middle[number] > ragged[np.ix_(index, index)]
    verts = np.stack([gx.ravel() + CORNER[0], gy.ravel() + CORNER[1], z.ravel()], axis=1)
    ids = np.arange(n * n).reshape(n, n)
    quads = np.stack([ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1]], axis=2)
    quads = quads[kept[:-1, :-1] & kept[1:, 1:] & kept[:-1, 1:] & kept[1:, :-1]]
    obj = S.mesh("Cobbles", verts, quads.reshape(-1, 4))
    S.apply_modifier(obj, "TRIANGULATE")
    S.thin(obj, 260_000 / len(obj.data.polygons))
    layer = obj.data.uv_layers.new(name="Bake")
    corner = np.empty(len(obj.data.loops), dtype=np.int32)
    obj.data.loops.foreach_get("vertex_index", corner)
    co = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", co)
    flat = (co.reshape(-1, 3)[corner, :2] - np.array(CORNER)) / SIDE
    layer.data.foreach_set("uv", flat.astype(np.float32).ravel())
    obj.data.materials.append(mat)
    obj["bake"] = bake
    obj["unwrapped"] = True
    return obj
