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
SIGN_PUDDLE = (-1.5, -2.45)
COURSE = 0.118
JOINT = 0.011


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
    """Courses of setts across the patch, none of them quite straight or square."""
    n = PIXELS
    wander = S.image_noise(n, 3, 2, 1) * 0.045
    # Hand-dressed edges wobble; a finer wobble breaks them up.
    wx = S.image_noise(n, 150, 2, 2) * 0.0045 + S.image_noise(n, 620, 1, 3) * 0.0015
    wy = S.image_noise(n, 150, 2, 4) * 0.0045 + S.image_noise(n, 620, 1, 5) * 0.0015
    v = (y + wander + 1.0) / COURSE
    course = np.floor(v).astype(np.int32)
    rows = int(course.max()) + 2
    rng = np.random.default_rng(1942)
    span = SIDE + 1.0
    count = int(span / 0.1)
    widths = rng.uniform(0.108, 0.185, (rows, count))
    ends = np.cumsum(widths, axis=1) - rng.uniform(0, 0.2, (rows, 1))
    # One long line of stone ends, course after course, so one search finds every pixel's stone.
    reach = float(ends.max()) + 1.0
    line = (ends + np.arange(rows)[:, None] * reach).ravel()
    number = np.searchsorted(line, (x.astype(np.float64) + 0.3 + course * reach).ravel()).reshape(x.shape)
    number = np.maximum(number, 1)
    half = ((line[number] - line[number - 1]) / 2).astype(np.float32)
    middle = ((line[number] + line[number - 1]) / 2 - 0.3 - course * reach).astype(np.float32)
    stones = Setts(x, x, x, number)
    across = x - middle
    along = (v - course - 0.5) * COURSE
    # Each stone sits a little turned, and is a little smaller than its place.
    turn = stones.each(7, -0.045, 0.045)
    a = across + along * turn + wx + stones.each(8, -0.002, 0.002)
    b = along - across * turn + wy + stones.each(9, -0.003, 0.003)
    gap = JOINT / 2 + stones.each(10, 0.0, 0.0045)
    radius = stones.each(11, 0.014, 0.034)
    qx = np.abs(a) - (half - gap) + radius
    qy = np.abs(b) - (COURSE / 2 - gap) + radius
    outside = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - radius
    return Setts(-outside, a, b, number)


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
    lie += S.image_noise(n, 9, 2, 20) * 0.011 * inner
    # Deep water where the menu's camera sees the RESUME sign mirrored, so it reads.
    lie -= 0.024 * np.exp(-(((x + CORNER[0] - SIGN_PUDDLE[0]) / 0.62) ** 2) - ((y + CORNER[1] - SIGN_PUDDLE[1]) / 0.42) ** 2)
    sunk = s.each(21) < 0.035
    settle = s.each(22, -0.005, 0.004) - 0.01 * sunk

    # A sett: shoulders worn round, a crowned top, a tilt, and a dressed face.
    lumps = S.image_noise(n, 190, 3, 23)
    shoulder = s.each(24, 0.014, 0.03)
    t = np.clip(s.edge / shoulder, 0, 1)
    height = 0.026
    top = height * (np.sqrt(1 - (1 - t) ** 2) - 1)
    top += 0.0035 * np.clip(s.edge / 0.06, 0, 1)
    top += s.across * s.each(25, -0.05, 0.05) + s.along * s.each(26, -0.06, 0.06)
    top += lumps * 0.0019 * s.each(27, 0.5, 1.6)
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
    depth = -ground
    water = S.smoothstep(-0.0004, 0.0006, depth)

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

    # Gloss: a film of rain on the crowns, pooled in the hollows, thin on the edges.
    film = S.image_noise(n, 34, 4, 57) * 0.5 + 0.5
    rough = np.where(is_stone, 0.16 + 0.24 * film + 0.12 * s.each(58) + 0.05 * grit, 0.5 + 0.1 * grit)
    rough = np.where(is_stone, rough + 0.12 * pits, rough)
    # Beside a puddle everything is soaked.
    near = S.smoothstep(0.009, 0.0, ground)
    rough = rough * (1 - near) + near * np.minimum(rough, np.where(is_stone, 0.11, 0.3))
    tone = mix(tone, tone * 0.62, near)

    # Water: silty, so the ground under it fades with depth.
    murk = 1 - np.exp(-np.maximum(depth, 0) * 85)
    under = mix(tone * 0.55, color("#0b0908"), murk)
    tone = mix(tone, under, water)
    rough = rough * (1 - water) + 0.012 * water
    gloss = 0.5 * (1 - water) + 0.5 * water
    seen = np.maximum(ground, 0)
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
