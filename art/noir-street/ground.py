"""The street's ground: setts laid in courses, worn round and chipped, that dip below
the waterline where the puddles are; curbs and sidewalks along the walls; and the
iron let into them.

Each patch of ground is sculpted as an image of heights. A light mesh follows it, and
its true slope and coloring ride along as images laid flat over the patch, so the bake
sees every chip that the mesh leaves out. All the patches cut the same ground out of
one plane, so they meet along the edges of the same stones. The corner around the
gumball machine is a patch of its own, two millimeters to a pixel.
"""

import math
from dataclasses import dataclass

import bpy
import materials as M
import numpy as np
import sculpt as S
from nodes import Tree, rgba

# The street between the walls: its near and far end, and half its width up to where
# the curb's face begins and to where the sidewalk ends, under the walls.
NEAR, MIDDLE, FAR = -9.0, 10.0, 38.0
CURB, WALL = 9.2, 11.35
# The corner around the machine: its near-left corner, and its side.
CORNER, SIDE = (-4.0, -4.7), 8.0
# How far inside the corner's edge its stones begin, give or take.
BORDER = 0.22
# The least and greatest width of a course, and how far the courses turn from the street's line.
COURSE = (0.092, 0.152)
SLANT = -19
JOINT = 0.011
# Longer setts line the gutters, this far out from the curb.
GUTTER = 0.44
# Where stones are numbered from: farther out than any patch reaches.
REACH = 52.0
# The scale of the noise that shapes the puddles, and the level it floods at.
PUDDLES = (0.2, 0.52)
# The tar repairs: middle, half the length and width, and turn in degrees.
REPAIRS = ((-2.35, -1.75, 0.95, 0.34, 31), (5.6, -1.2, 1.5, 0.45, 82), (-5.4, 13.4, 1.9, 0.5, 14), (4.2, 20.6, 1.1, 0.6, -24), (-2.0, 31.8, 2.3, 0.42, 4))
# The painted ring on the plaza: its middle and outer radius.
RING = (3.2, 13.5, 3.4)
MANHOLES = ((2.4, 6.0), (-3.6, 24.5))
# The drains in the gutters: which side, and how far along.
DRAINS = ((-1, 1.8), (1, 2.6), (-1, 20.5), (1, 22.4), (-1, 34.0), (1, 35.2))


class Patch:
    """A piece of ground, as an image: where each column and row of its pixels is.

    `across` measures along the ground's surface, so a curb's face has pixels of its
    own. It is 0 along the street's middle and matches x over the road.
    """

    def __init__(self, low, high, pixels, level=0.0, curbs=False):
        self.low, self.high, self.pixels, self.level = low, high, pixels, level
        columns, rows = pixels
        self.up = low[1] + (np.arange(rows) + 0.5) * (high[1] - low[1]) / rows
        if curbs:
            line = self._profile()
            steps = np.hypot(*np.diff(line, axis=0).T)
            far = np.concatenate([[0], np.cumsum(steps)])
            self.across = (np.arange(columns) + 0.5) * far[-1] / columns - far[-1] / 2
            self.x, self.z = (np.interp(self.across, far - far[-1] / 2, line[:, k]) for k in (0, 1))
            lean = np.arctan2(*np.diff(line, axis=0).T[::-1])
            self.lean = np.interp(self.across, (far[:-1] + far[1:]) / 2 - far[-1] / 2, lean)
        else:
            self.across = self.x = low[0] + (np.arange(columns) + 0.5) * (high[0] - low[0]) / columns
            self.z = np.full(columns, level)
            self.lean = np.zeros(columns)
        self.walks = curbs

    @staticmethod
    def _profile():
        """The street's cross section as (x, z) points: sidewalk, curb, road, and back up."""
        round_, top = 0.028, M.WALK_TOP
        edge = [(CURB + round_ * (1 - math.sin(a)), top - round_ * (1 - math.cos(a))) for a in np.linspace(0, math.pi / 2, 8)]
        right = [(CURB - 0.022, 0.0), *reversed(edge), (WALL, top)]
        return np.array([(-x, z) for x, z in reversed(right)] + right)

    def noise(self, size, octaves=1, seed=0):
        return S.grid_noise(self.across, self.up, size, octaves, seed)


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


def dressed(u, v, tops, wobble, seed, stones):
    """Setts in courses that run along u: `tops` are the courses' edges, and `stones`
    the widths to lay along each."""
    rows, _ = stones.shape
    course = np.searchsorted(tops, v.ravel()).reshape(v.shape)
    deep = np.diff(tops, prepend=tops[0] - (tops[1] - tops[0]))[course].astype(np.float32)
    along = (v - tops[course] + deep / 2).astype(np.float32)
    ends = np.cumsum(stones, axis=1) - np.random.default_rng(seed).uniform(0, 0.2, (rows, 1))
    # One long line of stone ends, course after course, so one search finds every pixel's stone.
    length = float(ends.max()) + 1.0
    line = (ends + np.arange(rows)[:, None] * length).ravel()
    number = np.maximum(np.searchsorted(line, (u.astype(np.float64) + course * length).ravel()).reshape(u.shape), 1)
    half = ((line[number] - line[number - 1]) / 2).astype(np.float32)
    across = (u - ((line[number] + line[number - 1]) / 2 - course * length)).astype(np.float32)
    setts = Setts(across, across, across, number)
    # Each stone sits a little turned, and is a little smaller than its place.
    turn = setts.each(7, -0.1, 0.1)
    a = across + along * turn + wobble[0] + setts.each(8, -0.005, 0.005)
    b = along - across * turn + wobble[1] + setts.each(9, -0.006, 0.006)
    gap = JOINT / 2 + setts.each(10, 0.0, 1.0) ** 2 * 0.011
    radius = setts.each(11, 0.012, 0.042)
    qx = np.abs(a) - (half - gap) + radius
    qy = np.abs(b) - (deep / 2 - gap) + radius
    outside = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - radius
    return Setts(-outside, a, b, number)


def lay(p, x, y):
    """Courses of setts across the street, laid by eye and shifted since: they run at a
    slant to the street, bend, and pinch, and no two are the same width. Along the
    curbs, two courses of longer stones carry the rain to the drains."""
    slant = math.radians(SLANT)
    bend = p.noise(4.0, 2, 1) * 0.2 + p.noise(0.9, 2, 6) * 0.03 + p.noise(17.0, 1, 13) * 0.8
    drift = p.noise(2.7, 2, 12) * 0.1
    # Hand-dressed edges wobble; a finer wobble breaks them up.
    wobble = [p.noise(0.073, 2, seed) * 0.0075 + p.noise(0.013, 1, seed + 1) * 0.0015 for seed in (2, 4)]
    rng = np.random.default_rng(1942)
    u = x * math.cos(slant) + y * math.sin(slant) + drift + REACH
    v = y * math.cos(slant) - x * math.sin(slant) + bend + REACH
    tops = np.cumsum(rng.uniform(*COURSE, int(2 * REACH / COURSE[0])))
    shape = (len(tops), int(2 * REACH / 0.1))
    # Mostly oblongs, with squares and a few long ones to close up a course.
    widths = np.where(rng.random(shape) < 0.22, rng.uniform(0.085, 0.115, shape), rng.uniform(0.115, 0.235, shape))
    setts = dressed(u, v, tops, wobble, 1943, widths)
    if not p.walks:
        return setts
    out = CURB - np.abs(x)
    side = np.where(x > 0, 1, 0)
    tops = np.array([0.0, 0.2, GUTTER, 1.0, 1.2, 1.0 + GUTTER, 9.0])
    gutter = dressed(y + REACH + bend * 0.1, np.clip(out, 0.001, GUTTER) + side, tops, wobble, 1944, rng.uniform(0.2, 0.34, (len(tops), int(2 * REACH / 0.18))))
    inside = out < GUTTER
    # The slanted courses are cut to fit against the gutter.
    cut = np.minimum(setts.edge, np.abs(out - GUTTER) - JOINT / 2)
    edge = np.where(inside, gutter.edge, cut)
    return Setts(edge, np.where(inside, gutter.across, setts.across), np.where(inside, gutter.along, setts.along), np.where(inside, gutter.stone + setts.stone.max() + 1, setts.stone))


def repairs(p, x, y):
    """How far inside an old tar repair each pixel is, in meters: where the street was
    dug up for a pipe, and filled by someone in a hurry."""
    ragged = p.noise(1.14, 3, 76) * 0.2 + p.noise(0.36, 4, 70) * 0.12 + p.noise(0.05, 2, 71) * 0.012
    best = np.full(x.shape, -9.0, dtype=np.float32)
    for cx, cy, long, wide, degrees in REPAIRS:
        turn = math.radians(degrees)
        dx, dy = x - cx, y - cy
        u, v = dx * math.cos(turn) + dy * math.sin(turn), dy * math.cos(turn) - dx * math.sin(turn)
        best = np.maximum(best, np.minimum(long - np.abs(u), wide - np.abs(v)))
    return best + ragged


def puddle_field(p):
    """The noise that decides where the street's puddles are, sampled over the patch."""
    size = 512
    middle = [(a + b) / 2 for a, b in zip(p.low, p.high)]
    bpy.ops.mesh.primitive_plane_add(size=1, location=(*middle, 0))
    plane = bpy.context.active_object
    plane.scale = (p.high[0] - p.low[0], p.high[1] - p.low[1], 1)
    mat = bpy.data.materials.new("PuddleField")
    t = Tree(mat)
    field = t.noise(t.node("ShaderNodeNewGeometry").outputs["Position"], PUDDLES[0], detail=3.0, roughness=0.55)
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
    cells, shares = [], []
    for at, low, high in ((p.x, p.low[0], p.high[0]), (p.up, p.low[1], p.high[1])):
        at = np.clip((at - low) / (high - low) * size - 0.5, 0, size - 1.001)
        cells.append(at.astype(int))
        shares.append((at - at.astype(int)).astype(np.float32))
    (column, row), (tx, ty) = cells, shares
    rows = field[row] * (1 - ty)[:, None] + field[row + 1] * ty[:, None]
    return rows[:, column] * (1 - tx) + rows[:, column + 1] * tx


def mix(a, b, share):
    return a + (b - a) * share[..., None]


def color(value):
    return np.array(rgba(value)[:3], dtype=np.float32)


@dataclass
class Look:
    """What a piece of ground is: how high it stands, and what it is made of."""

    height: np.ndarray
    tone: np.ndarray
    rough: np.ndarray

    def cover(self, other, where):
        self.height = np.where(where, other.height, self.height)
        self.tone = np.where(where[..., None], other.tone, self.tone)
        self.rough = np.where(where, other.rough, self.rough)


def ironwork(p, x, y, look):
    """Manhole covers and drains, cast with a grip and polished by traffic."""
    rust = p.noise(0.05, 3, 80)
    wear = p.noise(0.4, 3, 81)
    metal = mix(color("#2b221d") * (1 + 0.35 * rust)[..., None], color("#4b3a2c"), S.smoothstep(0.0, 0.7, rust) * 0.7)
    for mx, my in MANHOLES:
        dx, dy = x - mx, y - my
        r = np.hypot(dx, dy)
        near = r < 0.43
        if not near.any():
            continue
        # Studs in a grid, a rim, and two holes for the lifting key, in a frame of its own.
        grid = np.maximum(np.abs(np.mod(dx, 0.05) - 0.025), np.abs(np.mod(dy, 0.05) - 0.025))
        raised = S.smoothstep(0.0195, 0.015, grid) * S.smoothstep(0.268, 0.258, r) * S.smoothstep(0.085, 0.095, r)
        raised = np.maximum(raised, S.smoothstep(0.276, 0.284, r) * S.smoothstep(0.322, 0.314, r))
        raised = np.maximum(raised, S.smoothstep(0.075, 0.067, r) * S.smoothstep(0.03, 0.038, r))
        raised = np.maximum(raised, S.smoothstep(0.341, 0.349, r))
        height = 0.004 + 0.007 * raised - 0.02 * S.smoothstep(0.32, 0.326, r) * S.smoothstep(0.341, 0.335, r)
        for side in (-1, 1):
            height -= 0.03 * S.smoothstep(0.016, 0.012, np.hypot(dx - side * 0.2, dy))
        height -= 0.02 * S.smoothstep(0.41, 0.43, r)
        tone = mix(metal * 0.45, metal, raised)
        tone = mix(tone, color("#6d6258"), raised * S.smoothstep(-0.2, 0.5, wear) * 0.6)
        look.cover(Look(height + rust * 0.0008, tone, 0.42 - 0.2 * raised - 0.05 * wear), near)
    for side, dy in DRAINS:
        u, v = np.abs(x - side * (CURB - 0.25)), np.abs(y - dy)
        inside = np.minimum(0.2 - u, 0.34 - v)
        near = inside > 0
        if not near.any():
            continue
        bar = np.abs(np.mod(y - dy + 0.0225, 0.045) - 0.0225)
        slot = S.smoothstep(0.012, 0.009, bar) * S.smoothstep(0.024, 0.03, inside) * S.smoothstep(0.006, 0.012, u)
        height = -0.004 - 0.07 * slot - 0.012 * S.smoothstep(0.008, 0.0, inside)
        look.cover(Look(height, mix(metal, color("#030303"), slot), 0.35 + 0.4 * slot), near)


def road(p, x, y):
    """The setts and what lies between them."""
    s = lay(p, x, y)
    # Where the stones' tops lie: proud where it is dry, sunk under the puddles. The
    # street falls to its gutters, which run with rain.
    wetness = puddle_field(p) - PUDDLES[1]
    if p.walks:
        wetness = np.maximum(wetness, wetness * 0.4 + 0.075 * S.smoothstep(0.75, 0.15, CURB - np.abs(x)) + p.noise(1.7, 2, 14) * 0.02)
    lie = np.interp(wetness, [-0.12, -0.03, 0.03, 0.1, 0.16], [0.017, 0.012, 0.005, -0.003, -0.012]).astype(np.float32)
    # The bed has settled into hollows, and single stones have sunk, risen, or gone.
    lie += p.noise(0.9, 2, 20) * 0.013 + p.noise(2.0, 2, 19) * 0.008
    sunk = s.each(21) < 0.06
    gone = s.each(18) < 0.018
    settle = s.each(22, -0.009, 0.006) - 0.011 * sunk - 0.06 * gone

    # A sett: shoulders worn round, a crowned top, a tilt, and a dressed face.
    lumps = p.noise(0.042, 3, 23)
    shoulder = s.each(24, 0.014, 0.03)
    t = np.clip(s.edge / shoulder, 0, 1)
    height = 0.026
    top = height * (np.sqrt(1 - (1 - t) ** 2) - 1)
    top += 0.0035 * np.clip(s.edge / 0.06, 0, 1)
    top += s.across * s.each(25, -0.1, 0.1) + s.along * s.each(26, -0.12, 0.12)
    top += lumps * 0.0023 * s.each(27, 0.4, 1.9)
    # Bites out of the edges, flat-floored and sharp-lipped, as granite breaks.
    bites = p.noise(0.084, 2, 28) + s.each(29, -0.35, 0.18)
    bite = S.smoothstep(0.32, 0.4, bites) * S.smoothstep(0.036, 0.012, s.edge)
    top -= bite * (0.0055 + 0.0025 * p.noise(0.019, 2, 30))
    # A few stones have cracked through.
    lean = s.each(31, -1.2, 1.2)
    line = np.abs(s.across + s.along * lean + s.each(32, -0.025, 0.025) + p.noise(0.033, 3, 33) * 0.006)
    crack = np.where(s.each(34) < 0.07, S.smoothstep(0.0032, 0.0006, line), 0)
    top -= crack * 0.007
    pits = S.smoothstep(0.42, 0.75, p.noise(0.006, 1, 35))
    top -= pits * 0.0008
    grain = np.random.default_rng(36).normal(0, 1, x.shape).astype(np.float32)
    grain = (grain + np.roll(grain, 1, 0) + np.roll(grain, 1, 1) + np.roll(grain, (1, 1), (0, 1))) / 2
    top += grain * 0.00005

    # The joints: grit and silt, packed high in some places and washed out in others.
    packed = p.noise(0.31, 3, 40)
    grit = p.noise(0.009, 2, 41)
    pebbles = S.smoothstep(0.3, 0.7, p.noise(0.0125, 1, 42))
    silt = -0.0165 + packed * 0.0065 + grit * 0.0013 + pebbles * 0.0028
    stone_top = lie + settle + top
    silt_top = lie + silt
    is_stone = stone_top > silt_top
    ground = np.maximum(stone_top, silt_top)
    # Tar laps over the stones' tops at its edge, sags in the middle, and has cracked.
    tar = repairs(p, x, y)
    split = S.smoothstep(0.03, 0.0, np.abs(p.noise(0.27, 3, 72))) * S.smoothstep(0.02, 0.1, tar)
    chippings = p.noise(0.0105, 2, 73)
    tar_top = lie + 0.0025 - 0.01 * S.smoothstep(0.0, 0.3, tar) + p.noise(0.235, 3, 74) * 0.0035 + chippings * 0.002 - split * 0.005
    is_tar = (tar > 0) & (tar_top > ground - 0.008 * S.smoothstep(0.0, 0.06, tar) - 0.0005)
    ground = np.where(is_tar, tar_top, ground)
    is_stone &= ~is_tar

    # Color. Setts from a few quarries, dark with rain.
    quarry = np.stack([color(c) for c in ("#4a4643", "#3b3a3d", "#54483f", "#4b3d38", "#605a53", "#2f2e31")])
    base = quarry[(s.each(50) * len(quarry)).astype(int)]
    base = base * s.each(51, 0.72, 1.18)[..., None]
    base *= (1 + 0.38 * p.noise(0.133, 4, 52) + 0.2 * lumps)[..., None]
    speck = p.noise(0.004, 1, 53)
    base = mix(base, base * 0.35, S.smoothstep(0.45, 0.8, speck) * 0.6)
    base = mix(base, base * 1.7 + 0.01, S.smoothstep(0.55, 0.85, -speck) * 0.55)
    # Traffic polishes the crowns pale; bites show fresh stone.
    crown = S.smoothstep(0.012, 0.045, s.edge)
    base = mix(base * 0.62, base, crown)
    base = mix(base, base * 1.35 + 0.012, np.clip(bite, 0, 1) * 0.55)
    base = mix(base, base * 0.2, crack)
    # The painted ring: two circles and a dial's ticks, worn off the crowns by traffic.
    dx, dy = x - RING[0], y - RING[1]
    around = np.hypot(dx, dy)
    if (around < RING[2]).any():
        band = (np.abs(around - RING[2] + 0.11) < 0.11) | (np.abs(around - RING[2] + 0.9) < 0.05)
        band |= (np.abs(around - RING[2] + 0.55) < 0.25) & (np.mod(np.arctan2(dy, dx) * 6 / math.pi, 1) < 0.06)
        paint = band * S.smoothstep(-0.15, 0.2, p.noise(0.3, 5, 82) + 0.35 * p.noise(0.02, 2, 83)) * S.smoothstep(0.0, 0.01, s.edge)
        base = mix(base, color("#5e1710"), paint * 0.8)
    soil = color("#1c1511") * (1 + 0.5 * grit + 0.45 * packed)[..., None]
    soil = mix(soil, color("#4a4238"), pebbles * 0.45)
    moss = S.smoothstep(0.05, 0.4, p.noise(0.47, 4, 54)) * S.smoothstep(-0.25, 0.35, p.noise(0.024, 2, 55))
    soil = mix(soil, color("#28301a") * (1 + 0.4 * grit)[..., None], moss * 0.8)
    base = mix(base, color("#28301a"), moss * S.smoothstep(0.014, 0.0, s.edge) * 0.6)
    # Silt washes over the low stones and dries in the hollows.
    grime = S.smoothstep(-0.05, 0.55, p.noise(0.9, 5, 56) + 0.25 * lumps)
    base = mix(base, color("#17110d"), grime * 0.5)
    tone = np.where(is_stone[..., None], base, soil)
    pitch = color("#1d1a19") * (1 + 0.3 * p.noise(0.16, 3, 75))[..., None]
    pitch = mix(pitch, color("#5a534b"), S.smoothstep(0.1, 0.9, chippings) * 0.35)
    pitch = mix(pitch, pitch * 0.25, split)
    tone = np.where(is_tar[..., None], pitch, tone)

    # Gloss: a film of rain on the crowns, pooled in the hollows, thin on the edges.
    film = p.noise(0.235, 4, 57) * 0.5 + 0.5
    rough = np.where(is_stone, 0.16 + 0.24 * film + 0.12 * s.each(58) + 0.05 * grit, 0.5 + 0.1 * grit)
    rough = np.where(is_stone, rough + 0.12 * pits, rough)
    # Smooth and level, tar would mirror the sky as one pale sheet, so its grit keeps it dull.
    rough = np.where(is_tar, 0.56 + 0.16 * film + 0.1 * chippings, rough)
    look = Look(ground, tone, rough)
    ironwork(p, x, y, look)
    # Beside a puddle everything is soaked, but still rougher than water, which the
    # site's shader tells from stone by its smoothness.
    ground = look.height
    near = S.smoothstep(0.009, 0.0, ground)
    rough = look.rough * (1 - near) + near * np.minimum(look.rough, np.where(is_stone, 0.18, 0.3))
    tone = mix(look.tone, look.tone * 0.62, near)

    # Water: silty, so the ground under it fades with depth.
    depth = -ground
    water = S.smoothstep(-0.0006, 0.0022, depth)
    murk = 1 - np.exp(-np.maximum(depth, 0) * 85)
    under = mix(tone * 0.55, color("#0b0908"), murk)
    tone = mix(tone, under, water)
    rough = rough * (1 - water) + 0.012 * water
    # Water climbs a little up whatever stands in it, so its edge is a curve and not a crease.
    seen = 0.5 * (ground + np.sqrt(ground * ground + 0.0014**2))
    return Look(seen, tone, rough), s.stone


def gum(p, look):
    """Wads of gum trodden flat, thickest where people wait by a door."""
    rng = np.random.default_rng(1951)
    for _ in range(420):
        side, reach = rng.choice((-1, 1)), rng.uniform(0.25, 2.1)
        at = side * (CURB + reach), rng.uniform(NEAR, FAR)
        wide = rng.uniform(0.009, 0.019) * rng.uniform(0.9, 1.35)
        columns, rows = (np.flatnonzero(np.abs(line - middle) < 0.04) for line, middle in ((p.x, at[0]), (p.up, at[1])))
        if not len(columns) or not len(rows):
            continue
        spot = np.ix_(rows, columns)
        dx, dy = p.x[columns][None, :] - at[0], p.up[rows][:, None] - at[1]
        round_, lobes = np.arctan2(dy, dx), rng.uniform(0, math.tau, 2)
        ragged = wide * (1 + 0.16 * np.sin(2 * round_ + lobes[0]) + 0.1 * np.sin(5 * round_ + lobes[1]))
        inside = S.smoothstep(0.004, -0.003, np.hypot(dx, dy) - ragged)
        # Fresh wads are pale; most are years old and black.
        shade = color("#6d6258") if rng.random() < 0.2 else color("#17130f")
        look.tone[spot] = mix(look.tone[spot], shade, inside * rng.uniform(0.45, 0.85))
        look.rough[spot] = look.rough[spot] * (1 - inside) + 0.42 * inside
        look.height[spot] += inside * 0.0012


def walks(p, x, y):
    """The sidewalks: flags of poured concrete behind a curb of long granite blocks,
    settled, cracked, and spotted with old gum, with rain lying in their dips.
    `height` stands out from the profile."""
    side = np.where(x > 0, 1, 0)
    out = np.abs(p.across)[None, :] - np.interp(CURB, np.sort(np.abs(p.x)), np.sort(np.abs(p.across)))
    out = np.broadcast_to(out, x.shape)
    wobble = p.noise(0.12, 2, 100) * 0.004 + p.noise(0.02, 2, 101) * 0.0012
    # `out` is 0 at the curb's edge and grows toward the wall. The curb is 0.17 wide.
    behind = out - 0.17
    rng = np.random.default_rng(1950)
    # Flags in two rows, the joints of one off from the other's.
    row = (behind > 0.92).astype(int)
    ends = np.cumsum(rng.uniform(0.95, 1.35, (4, 60)), axis=1) + NEAR - 2 - rng.uniform(0, 1, (4, 1))
    blocks = np.cumsum(rng.uniform(0.9, 1.7, (2, 60)), axis=1) + NEAR - 2
    flag = np.zeros(x.shape, dtype=int)
    along = np.zeros(x.shape, dtype=np.float32)
    run = np.zeros(x.shape, dtype=np.float32)
    for k in range(4):
        mine = side * 2 + row == k
        at = np.searchsorted(ends[k], y[mine])
        run[mine] = y[mine] - (ends[k][at] + ends[k][at - 1]) / 2
        flag[mine] = k * 60 + at
        along[mine] = np.minimum(ends[k][at] - y[mine], y[mine] - ends[k][at - 1])
    away = np.minimum(np.abs(behind), np.abs(behind - 0.92))
    edge = np.minimum(along, away) + wobble - 0.005
    slabs = Setts(edge, x, y, flag)
    tilt = slabs.each(110, -0.004, 0.004) * (y - np.round(y)) + slabs.each(111, -0.004, 0.002)
    height = -0.012 * S.smoothstep(0.012, -0.002, edge) + tilt
    height += p.noise(0.5, 3, 112) * 0.002 + p.noise(0.014, 2, 113) * 0.0006
    aggregate = p.noise(0.011, 1, 114)
    worn = S.smoothstep(-0.1, 0.5, p.noise(1.3, 3, 115))
    height += aggregate * 0.0007 * worn
    # A crack runs right across a third of the flags, and corners have broken off and sunk.
    turn = slabs.each(116, 0.0, math.pi)
    line = np.cos(turn) * (behind - np.where(row == 1, 1.5, 0.46)) + np.sin(turn) * run + slabs.each(138, -0.2, 0.2)
    line = np.abs(line + p.noise(0.4, 3, 139) * 0.09 + p.noise(0.05, 2, 140) * 0.008)
    crack = np.where(slabs.each(117) < 0.36, S.smoothstep(0.007, 0.001, line - 0.0025 * p.noise(0.2, 2, 141)), 0)
    height -= crack * 0.006
    spall = S.smoothstep(0.34, 0.42, p.noise(0.2, 3, 118) + slabs.each(119, -0.3, 0.12)) * S.smoothstep(0.1, 0.03, edge)
    height -= spall * (0.007 + 0.003 * aggregate)
    tone = color("#4a4640") * slabs.each(120, 0.78, 1.2)[..., None] * (1 + 0.22 * p.noise(0.35, 4, 121))[..., None]
    tone = mix(tone, tone * 1.3 + 0.01, np.clip(aggregate, 0, 1) * worn * 0.5)
    tone = mix(tone, color("#241d18"), S.smoothstep(0.0, 0.6, p.noise(0.8, 5, 122)) * 0.55)
    tone = mix(tone, tone * 0.25, np.maximum(crack, S.smoothstep(0.012, 0.0, edge)))
    # Sand shows where feet have worn the skin off, and dirt gathers along the wall.
    grit = p.noise(0.007, 1, 123)
    tone = tone * (1 + (0.1 + 0.16 * worn) * grit)[..., None]
    foot = S.smoothstep(0.45, 0.0, WALL - np.abs(x) - 0.12 * p.noise(0.3, 3, 124))
    tone = mix(tone, color("#15110e"), foot * 0.6)
    film = p.noise(0.6, 4, 125) - 2.0 * np.clip(-tilt * 100, -0.2, 0.3)
    rough = 0.38 - 0.16 * S.smoothstep(0.0, 0.35, -film) + 0.05 * aggregate + 0.04 * grit + 0.1 * crack
    look = Look(height, tone, rough)
    gum(p, look)
    # Rain lies in each flag's dips and fills the joints between them. It darkens the
    # concrete around it, which drinks some up.
    dip = 0.5 * p.noise(1.1, 3, 126) + 0.22 * p.noise(0.24, 3, 127) + slabs.each(128, -0.16, 0.12) + 0.03 * grit
    dip += 0.3 * S.smoothstep(0.03, 0.0, edge) * S.smoothstep(-0.1, 0.4, p.noise(0.7, 2, 129))
    water = S.smoothstep(0.15, 0.2, dip)
    damp = S.smoothstep(-0.12, 0.15, dip)
    look.tone = look.tone * (1 - 0.42 * damp)[..., None]
    look.tone = mix(look.tone, look.tone * 0.42 + color("#0b0908") * 0.3, water)
    look.rough = look.rough * (1 - damp) + np.minimum(look.rough, 0.24) * damp
    look.rough = look.rough * (1 - water) + 0.012 * water
    look.height = look.height * (1 - water) + (tilt - 0.0015) * water

    # The curb: tooled granite, its edge knocked about by a century of cartwheels.
    is_curb = behind < 0
    number = np.zeros(x.shape, dtype=int)
    joint = np.ones(x.shape, dtype=np.float32)
    for k in range(2):
        mine = is_curb & (side == k)
        at = np.searchsorted(blocks[k], y[mine])
        number[mine] = k * 60 + at
        joint[mine] = np.minimum(blocks[k][at] - y[mine], y[mine] - blocks[k][at - 1])
    stones = Setts(joint, x, y, number)
    joint = joint + wobble - 0.004
    corner = S.smoothstep(0.05, 0.0, np.abs(out + 0.012))
    bite = S.smoothstep(0.16, 0.3, p.noise(0.13, 3, 130) + stones.each(131, -0.2, 0.1)) * corner
    granite = -0.02 * S.smoothstep(0.014, -0.002, joint) - bite * 0.013 + p.noise(0.03, 3, 132) * 0.0018 + stones.each(133, -0.004, 0.003)
    speck = p.noise(0.007, 1, 134)
    stone = color("#5b5650") * stones.each(135, 0.8, 1.15)[..., None] * (1 + 0.2 * p.noise(0.1, 3, 136) + 0.25 * speck)[..., None]
    stone = mix(stone, color("#1b1613"), S.smoothstep(-0.02, -0.14, out) * 0.75)
    stone = mix(stone, color("#171310"), S.smoothstep(0.014, 0.0, joint) * 0.9)
    look.cover(Look(granite, stone, 0.3 + 0.1 * speck + 0.12 * p.noise(0.3, 2, 137)), is_curb)
    return look


def sculpt(p):
    x, y = (np.broadcast_to(a, (len(p.up), len(p.x))).astype(np.float32) for a in (p.x[None, :], p.up[:, None]))
    look, stone = road(p, x, y)
    if p.walks:
        look.cover(walks(p, x, y), np.broadcast_to(np.abs(p.x) > CURB - 0.0225, x.shape))
    return look, stone


def surface(p, height):
    """Where each pixel is once its height stands out from the patch's profile."""
    x = p.x[None, :] - np.sin(p.lean)[None, :] * height
    z = p.z[None, :] + np.cos(p.lean)[None, :] * height
    return np.stack([x, np.broadcast_to(p.up[:, None], x.shape), z], axis=2).astype(np.float32)


def slopes(at):
    """The unit normal at each pixel of a surface."""
    normal = np.cross(np.gradient(at, axis=1), np.gradient(at, axis=0))
    return normal / np.linalg.norm(normal, axis=2, keepdims=True)


def material(name, look, normal):
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    uv = t.node("ShaderNodeUVMap", uv_map="Ground").outputs[0]

    def texture(kind, pixels, holds):
        n = t.node("ShaderNodeTexImage", interpolation="Linear", extension="EXTEND")
        n.image = S.image(name + kind, pixels, holds)
        t.set(n, "Vector", uv)
        return n.outputs["Color"]

    turned = t.node("ShaderNodeNormalMap", space="WORLD", inputs={"Strength": 1.0})
    # Blender's world-space normal maps store y and z facing the other way.
    t.set(turned, "Color", texture("Slope", normal * 0.5 + 0.5, "vectors"))
    rough = t.separate(texture("Gloss", np.repeat(look.rough[..., None], 3, axis=2), "numbers"))[0]
    bsdf = t.principled(**{"Base Color": texture("Tone", np.clip(look.tone, 0.002, 1), "colors"), "Roughness": rough, "Specular IOR Level": 0.5})
    t.set(bsdf, "Normal", turned.outputs[0])
    t.output(bsdf.outputs[0])
    return mat


def patch(name, p, triangles, every, bake, area=((0, 0), (1, 1)), keep=None):
    """Sculpts a patch and lays its mesh over it, a vertex every few pixels. `area` is its
    place in its atlas. `keep` takes the patch and each pixel's stone, and returns the
    pixels to keep and how far to push each down."""
    look, stone = sculpt(p)
    at = surface(p, look.height)
    mat = material(name, look, slopes(at))
    kept, push = keep(p, stone) if keep else (np.ones(stone.shape, bool), None)
    rows, columns = (np.arange(n // every) * every + every // 2 for n in stone.shape)
    # The last row and column reach the patch's edge, where the next patch begins.
    rows[[0, -1]], columns[[0, -1]] = (0, stone.shape[0] - 1), (0, stone.shape[1] - 1)
    spot = np.ix_(rows, columns)
    verts = at[spot].copy()
    if push is not None:
        verts[..., 2] -= push[spot]
    kept = kept[spot]
    ids = np.arange(kept.size).reshape(kept.shape)
    quads = np.stack([ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1]], axis=2)
    quads = quads[kept[:-1, :-1] & kept[1:, 1:] & kept[:-1, 1:] & kept[1:, :-1]]
    # Its place in the image goes along as each vertex's position until the mesh is thinned.
    flat = np.stack(np.meshgrid((columns + 0.5) / stone.shape[1], (rows + 0.5) / stone.shape[0]), axis=2).reshape(-1, 2)
    obj = S.mesh(name, verts.reshape(-1, 3), quads.reshape(-1, 4))
    corner = np.empty(len(obj.data.loops), dtype=np.int32)
    obj.data.loops.foreach_get("vertex_index", corner)
    layer = obj.data.uv_layers.new(name="Ground")
    layer.data.foreach_set("uv", flat[corner].astype(np.float32).ravel())
    S.apply_modifier(obj, "TRIANGULATE")
    S.thin(obj, triangles / len(obj.data.polygons))
    uv = np.empty(len(obj.data.loops) * 2, dtype=np.float32)
    obj.data.uv_layers["Ground"].data.foreach_get("uv", uv)
    low, high = np.array(area[0]), np.array(area[1])
    obj.data.uv_layers.new(name="Bake").data.foreach_set("uv", (uv.reshape(-1, 2) * (high - low) + low).astype(np.float32).ravel())
    obj.data.materials.append(mat)
    obj["bake"] = bake
    obj["unwrapped"] = True
    return obj


def inside_corner(p, stone):
    """Which of a patch's stones belong to the corner: whole ones, by where their middles are."""
    x, y = np.meshgrid(p.x, p.up)
    count = np.bincount(stone.ravel())
    middle = [np.bincount(stone.ravel(), at.ravel()) / np.maximum(count, 1) for at in (x, y)]
    inset = np.minimum.reduce([middle[0] - CORNER[0], CORNER[0] + SIDE - middle[0], middle[1] - CORNER[1], CORNER[1] + SIDE - middle[1]])
    ragged = BORDER + np.random.default_rng(60).uniform(-0.1, 0.1, len(count))
    return (inset > ragged) & (count > 0)


def corner():
    p = Patch(CORNER, (CORNER[0] + SIDE, CORNER[1] + SIDE), (4096, 4096))
    kept = []

    def keep(p, stone):
        kept.append(np.flatnonzero(inside_corner(p, stone)))
        return np.isin(stone, kept[0]), None

    patch("Corner", p, 260_000, 5, "Corner", keep=keep)
    return kept[0]


def near(corners):
    """The street from the near wall to the middle, around the corner's own patch."""

    def keep(p, stone):
        taken = np.isin(stone, corners)
        # It runs on a little way under the corner's edge, so that no gap shows between them.
        reach = 6
        edge = taken.copy()
        for axis in (0, 1):
            for step in range(-reach, reach + 1):
                edge &= np.roll(taken, step, axis)
        return ~edge, taken * 0.008

    patch("GroundNear", Patch((-WALL, NEAR), (WALL, MIDDLE), (4096, 4096), curbs=True), 190_000, 5, "GroundNear", keep=keep)


def far():
    """The rest of the way to the quay, with the two lanes in a strip beside it."""
    patch("GroundFar", Patch((-WALL, MIDDLE - 0.02), (WALL, FAR), (3440, 4096), curbs=True), 120_000, 6, "GroundFar", ((0, 0), (0.84, 1)))
    for k, (x0, x1, y0, y1) in enumerate(((-21.0, -WALL + 0.02, 11.7, 16.3), (WALL - 0.02, 21.0, 14.7, 19.3))):
        p = Patch((x0, y0), (x1, y1), (1400, 640), level=M.WALK_TOP - 0.012)
        lane = patch(f"Lane{k}", p, 9_000, 8, "GroundFar")
        # Turned a quarter, to stand in the strip.
        uv = np.empty(len(lane.data.loops) * 2, dtype=np.float32)
        lane.data.uv_layers["Ground"].data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)
        lane.data.uv_layers["Bake"].data.foreach_set("uv", np.stack([1 - uv[:, 1] * 0.155, 0.01 + 0.48 * k + uv[:, 0] * 0.34], axis=1).astype(np.float32).ravel())


def ground():
    corners = corner()
    near(corners)
    far()
