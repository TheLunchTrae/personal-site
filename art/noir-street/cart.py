"""A fruit seller's barrow: a painted body on two spoked wheels, trays of fruit stepped
up toward the back, and a striped canopy that sags with rain.

It is built facing -Y, with its handles toward +X.
"""

import math

import bmesh
import numpy as np
import shapes
from goods import crate, potato_sack
from mathutils import Euler, Matrix, Vector
from nodes import rgba
from props import Prop, hang, hoop, mark, nail, plank, rod, rope, sheet, shell, smooth_line, so_far, viewpoints

DECK = 0.84
HALF_X, HALF_Y = 1.2, 0.55
WHEEL, WHEEL_X, WHEEL_Y = 0.47, 0.3, 0.665
FRONT_RAIL, BACK_RAIL = (-0.95, 2.06), (0.75, 2.5)  # (y, z) of the canopy's two edges
CANOPY_X = 1.4
STRIPE = 0.2

APPLE, GREEN_APPLE, ORANGE, LEMON, PEAR, PLUM = "apple", "green apple", "orange", "lemon", "pear", "plum"
# Each fruit: size, two colors its skin runs between, the color at its stalk, and its wax.
SKINS = {
    APPLE: (0.041, "#7a0d0c", "#b0301a", "#7a6a20", 0.9),
    GREEN_APPLE: (0.04, "#6f8f22", "#a3a838", "#4c5a18", 0.9),
    ORANGE: (0.042, "#dc6a08", "#ee941c", "#6d7a20", 0.55),
    LEMON: (0.033, "#d8a818", "#e6c43c", "#8a8a26", 0.6),
    PEAR: (0.038, "#8c8a26", "#b8962e", "#5a4a1c", 0.5),
    PLUM: (0.031, "#3a1230", "#5c2244", "#2a1a24", 0.35),
}


# -------------------------------------------------------------------- fruit
def _outline(kind, a):
    """A fruit's profile: (radius, height) at an angle down from its stalk, for a size of 1."""
    r, z = math.sin(a), math.cos(a)
    top, bottom = math.exp(-((a / 0.42) ** 2)), math.exp(-(((math.pi - a) / 0.32) ** 2))
    if kind in (APPLE, GREEN_APPLE):
        return r * (1.03 + 0.07 * math.cos(a)), z * 0.92 - 0.36 * top + 0.17 * bottom
    if kind == PEAR:
        return r * (1.02 - 0.42 * max(0.0, math.cos(a)) ** 0.8), z * (1.62 if z > 0 else 0.95) - 0.1 * top + 0.1 * bottom
    if kind == LEMON:
        return r * (1 - 0.1 * abs(z)), z * 1.3 + 0.16 * math.exp(-((a / 0.3) ** 2)) - 0.22 * math.exp(-(((math.pi - a) / 0.3) ** 2))
    if kind == PLUM:
        return r * 0.95, z * 1.12 - 0.12 * top
    return r, z * 0.95 - 0.08 * top + 0.04 * bottom


def _fruit(bm, kind, at, seed):
    """One fruit, its middle at the origin of `at`. No two are quite the same shape."""
    rng = np.random.default_rng(seed)
    around, down = (8, 5) if kind in (LEMON, PLUM) else (9, 5) if kind == ORANGE else (9, 6)
    size, dark, light, stalk, wax = SKINS[kind]
    size *= rng.uniform(0.93, 1.05)
    lobes, phase, blush = rng.uniform(0.0, 0.035), rng.uniform(0, math.tau), rng.uniform(0, math.tau)
    tint = bm.verts.layers.float_color.get("tint") or bm.verts.layers.float_color.new("tint")
    dark, light, stalk = (np.array(rgba(c)[:3]) for c in (dark, light, stalk))
    rings = []
    for i in range(down + 1):
        a = math.pi * (0.03 + 0.94 * i / down)
        r, z = _outline(kind, a)
        ring = []
        for k in range(around):
            b = math.tau * k / around
            q = r * size * (1 + lobes * math.cos(b * 5 + phase) * (1 if kind in (APPLE, GREEN_APPLE) else 0.2))
            ring.append(at @ Vector((q * math.cos(b), q * math.sin(b), z * size)))
        rings.append(ring)
    since = so_far(bm)
    shapes.skin(bm, rings[::-1])
    verts = list(bm.verts)[since[0] :]
    home = at.inverted()
    for v in verts:
        p = home @ v.co
        a, b = math.atan2(math.hypot(p.x, p.y), p.z), math.atan2(p.y, p.x)
        # One side has had more sun; streaks run down from the stalk.
        sun = 0.5 + 0.5 * math.cos(b - blush) + rng.uniform(-0.18, 0.18)
        tone = dark + (light - dark) * min(1, max(0, sun * (0.85 if kind == APPLE else 0.7)))
        near = math.exp(-((a / 0.5) ** 2))
        tone = tone * (1 - near * 0.8) + stalk * near * 0.8
        v[tint] = (*tone, wax)
    if kind in (APPLE, GREEN_APPLE, PEAR) and rng.random() < 0.8:
        z = _outline(kind, 0.1)[1] * size
        since = so_far(bm)
        lean = Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), 1)) * 0.022
        rod(bm, [at @ Vector((0, 0, z - 0.004)), at @ (Vector((0, 0, z)) + lean * 1.15)], lambda t: 0.0016 + 0.0009 * t, 3)
        for v in list(bm.verts)[since[0] :]:
            v[tint] = (*rgba("#3a2614")[:3], 0.1)


def _settle(count, radius, half_x, half_y, seed):
    """Drops balls into a tray until they lie still on it and each other."""
    rng = np.random.default_rng(seed)
    p = np.stack([rng.uniform(-half_x, half_x, count) * 0.9, rng.uniform(-half_y, half_y, count) * 0.9, np.linspace(radius, radius * 9, count)], axis=1)
    size = radius * rng.uniform(0.95, 1.04, count)
    room = np.array([half_x, half_y])
    for step in range(500):
        p[:, 2] -= 0.0035 * max(0.0, 1 - step / 420)
        for _ in range(3):
            gap = p[:, None] - p[None]
            far = np.linalg.norm(gap, axis=2) + np.eye(count)
            push = np.maximum(size[:, None] + size[None] - far, 0) * (1 - np.eye(count))
            p += (gap / far[..., None] * push[..., None]).sum(axis=1) * 0.36
            p[:, :2] = np.clip(p[:, :2], -(room - radius), room - radius)
            p[:, 2] = np.maximum(p[:, 2], size)
    return p


def _heap(bm, kind, tray, count, half_x, half_y, floor, seed):
    """Fills a tray with one kind of fruit, each lying its own way."""
    size = SKINS[kind][0]
    # Long fruit lie on their sides, a little closer than balls would.
    reach = size * {PEAR: 1.16, LEMON: 1.1}.get(kind, 1.02)
    rng = np.random.default_rng(seed)
    for k, p in enumerate(_settle(count, reach, half_x, half_y, seed)):
        lean = rng.uniform(1.1, 1.9) if kind in (PEAR, LEMON) else rng.normal(0, 0.75)
        turn = Euler((lean, rng.normal(0, 0.5), rng.uniform(0, math.tau)), "XYZ").to_matrix().to_4x4()
        turn = Matrix.Rotation(rng.uniform(0, math.tau), 4, "Z") @ turn
        _fruit(bm, kind, tray @ Matrix.Translation((p[0], p[1], p[2] + floor)) @ turn, seed * 1000 + k)


def _bananas(bm, at, seed, count=7):
    """A hand of bananas hanging from the origin of `at`."""
    tint = bm.verts.layers.float_color.get("tint") or bm.verts.layers.float_color.new("tint")
    rng = np.random.default_rng(seed)
    ripe, green, tip = (np.array(rgba(c)[:3]) for c in ("#e8b81e", "#9a9a28", "#2a1c10"))
    for row in range(2):
        for k in range(count - row):
            spread = (k - (count - row - 1) / 2) * 0.23 + rng.uniform(-0.04, 0.04)
            turn = at @ Matrix.Rotation(row * math.pi * 0.94 + rng.uniform(-0.1, 0.1), 4, "Z") @ Matrix.Rotation(spread, 4, "X")
            long, bend = rng.uniform(0.18, 0.21), rng.uniform(1.0, 1.25)
            line, shares = [], (0, 0.08, 0.17, 0.32, 0.5, 0.68, 0.84, 0.94, 1.0)
            for t in shares:
                a = -0.25 + bend * t
                line.append(Vector((0.012 + long * (0.95 * math.sin(a * 0.9) * t + 0.12 * t), 0, -long * t * (1 - 0.18 * t))))
            thick = (0.0065, 0.007, 0.0135, 0.019, 0.0205, 0.0192, 0.0145, 0.0065, 0.005)
            rings = []
            for i, p in enumerate(line):
                ahead = (line[min(i + 1, 8)] - line[max(i - 1, 0)]).normalized()
                side = Vector((0, 1, 0))
                up = side.cross(ahead)
                # Five flat sides, their ridges softened.
                rings.append([turn @ (p + (side * math.cos(b) + up * math.sin(b)) * thick[i] * (1 + 0.09 * math.cos(b * 5))) for b in (math.tau * j / 10 for j in range(10))])
            since = so_far(bm)
            shapes.skin(bm, rings)
            for j, v in enumerate(list(bm.verts)[since[0] :]):
                t = shares[j // 10]
                tone = ripe * rng.uniform(0.85, 1.0)
                tone = tone + (green - tone) * max(0, 1 - t / 0.25) * 0.8
                tone = tone + (tip - tone) * (0.9 if t > 0.92 else 0.0)
                v[tint] = (*tone, 0.45)
    since = so_far(bm)
    rod(bm, [at @ Vector(p) for p in ((0, 0, 0.06), (0.003, 0, 0.02), (0, 0, -0.03))], lambda t: 0.009 + 0.006 * t, 6)
    for v in list(bm.verts)[since[0] :]:
        v[tint] = (*rgba("#4a4a1a")[:3], 0.2)


# --------------------------------------------------------------- the barrow
def _wheel(wood, iron, at, seed):
    """A wheelwright's wheel about the X axis turned to Y: hub, spokes, felloes, and tire."""
    stand = at @ shapes.FRONT  # its axle along z
    hub = [(0.0, -0.085), (0.034, -0.085), (0.04, -0.078), (0.044, -0.05), (0.058, -0.03), (0.062, 0.0), (0.058, 0.03), (0.044, 0.05), (0.04, 0.078), (0.034, 0.085), (0.0, 0.085)]
    since = so_far(wood)
    shapes.lathe(wood, hub, stand, 20)
    mark(wood, since, lambda p: tuple(stand.inverted() @ p)[::-1], 0.4)
    spokes = 12
    for k in range(spokes):
        turn = stand @ Matrix.Rotation(math.tau * (k + 0.25) / spokes, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "Y")
        since = so_far(wood)
        dish = 0.012
        rings = []
        for t, wide, deep in ((0.05, 0.015, 0.011), (0.12, 0.0165, 0.012), (0.15, 0.012, 0.011), (0.25, 0.0125, 0.0125), (0.34, 0.0105, 0.0105), (WHEEL - 0.05, 0.0145, 0.0115)):
            rings.append([turn @ Vector((wide * math.cos(a) + dish * (1 - t / WHEEL), deep * math.sin(a), t)) for a in (math.tau * j / 8 for j in range(8))])
        shapes.skin(wood, rings, cap_low=False, cap_high=False)
        mark(wood, since, lambda p, m=turn.inverted(): (lambda q: (q.z, q.x, q.y))(m @ p), (k * 0.37 + seed * 0.21) % 1)
    # Six felloes make the rim, with a joint between each.
    felloes = 6
    for k in range(felloes):
        since = so_far(wood)
        rings = []
        for t in np.linspace(0.006, 0.994, 8):
            a = math.tau * (k + t) / felloes
            wide = 0.021 - (0.002 if t in (0.006, 0.994) else 0)
            section = [(WHEEL - 0.009, wide), (WHEEL - 0.009, -wide), (WHEEL - 0.045, -wide), (WHEEL - 0.053, -wide + 0.008), (WHEEL - 0.053, wide - 0.008), (WHEEL - 0.045, wide)]
            rings.append([stand @ Vector((r * math.cos(a), r * math.sin(a), h)) for r, h in section])
        shapes.skin(wood, rings)
        mark(wood, since, lambda p, m=stand.inverted(): (lambda q: (math.atan2(q.y, q.x) * WHEEL, math.hypot(q.x, q.y), q.z))(m @ p), (k * 0.29 + seed * 0.13) % 1)
    w = 0.0235
    hoop(iron, [(WHEEL - 0.009, -w), (WHEEL - 0.001, -w), (WHEEL, -w + 0.003), (WHEEL, w - 0.003), (WHEEL - 0.001, w), (WHEEL - 0.009, w)], stand, 48)
    for z in (-0.066, 0.066):
        shapes.lathe(iron, [(0.036, z - 0.01), (0.046, z - 0.01), (0.047, z), (0.046, z + 0.01), (0.036, z + 0.01)], stand, 20)
    shapes.lathe(iron, [(0.022, 0.08), (0.022, 0.1), (0.016, 0.108), (0.0, 0.109)], stand, 12)


def _barrow(prop, mats):
    green, plain, iron = bmesh.new(), bmesh.new(), bmesh.new()
    # The deck, its sides in two boards each, and a rail along the top of them.
    for k in range(6):
        y = -HALF_Y + 0.095 + k * 0.1825
        plank(plain, (-HALF_X, y, DECK - 0.012), (HALF_X, y, DECK - 0.012), 0.178, 0.024, (0, 0, 1), 300 + k, texels=0.5)
    for s in (-1, 1):
        for k, z in enumerate((0.785, 0.915)):
            plank(green, (-HALF_X - 0.012, s * (HALF_Y + 0.012), z), (HALF_X + 0.012, s * (HALF_Y + 0.012), z), 0.127, 0.024, (0, s, 0), 310 + k + s, 0.004, mids=4, bow=0.003)
            plank(green, (s * (HALF_X + 0.013), -HALF_Y, z), (s * (HALF_X + 0.013), HALF_Y, z), 0.127, 0.024, (s, 0, 0), 320 + k + s, 0.004)
        plank(green, (-HALF_X - 0.035, s * (HALF_Y + 0.012), 0.99), (HALF_X + 0.035, s * (HALF_Y + 0.012), 0.99), 0.05, 0.024, (0, 0, 1), 330 + s, 0.007, mids=3)
        plank(green, (s * (HALF_X + 0.013), -HALF_Y + 0.014, 0.989), (s * (HALF_X + 0.013), HALF_Y - 0.014, 0.989), 0.05, 0.024, (0, 0, 1), 334 + s, 0.007)
        for x in (-1.0, -0.33, 0.33, 1.0):  # iron straps
            shapes.block(iron, (x, s * (HALF_Y + 0.0265), 0.85), (0.034, 0.005, 0.25), 0.0018, segments=1)
            for z in (0.755, 0.815, 0.885, 0.945):
                nail(iron, (x, s * (HALF_Y + 0.029), z), (0, s, 0), 0.0075)
        # Shafts run under the deck and out behind as handles.
        line = smooth_line([(-HALF_X, s * 0.36, 0.69), (0.4, s * 0.36, 0.69), (1.1, s * 0.36, 0.69), (1.42, s * 0.34, 0.71), (1.66, s * 0.31, 0.775), (1.9, s * 0.3, 0.8)], 3)
        since = so_far(plain)
        sizes = np.interp(np.arange(len(line)), (0, 8, 11, 13, len(line) - 3, len(line) - 1), (0.036, 0.036, 0.03, 0.022, 0.021, 0.0235))
        rings = []
        for i, p in enumerate(line):
            ahead = (line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)]).normalized()
            side = Vector((0, 0, 1)).cross(ahead).normalized()
            up = ahead.cross(side)
            square = 1.0 if i < 9 else 0.45 if i < 12 else 0.0
            ring = []
            for a in (math.tau * (j + 0.5) / 12 for j in range(12)):
                grow = 1 + square * (min(1 / max(abs(math.cos(a)), 1e-6), 1 / max(abs(math.sin(a)), 1e-6)) * 0.94 - 1)
                ring.append(p + (side * math.cos(a) + up * math.sin(a)) * float(sizes[i]) * grow)
            rings.append(ring)
        shapes.skin(plain, rings)
        mark(plain, since, lambda p: (p.x, p.y, p.z), 0.35 + 0.2 * s)
        # Legs that hold the barrow level, shod with iron.
        rod(plain, [(-0.98, s * 0.42, 0.7), (-1.0, s * 0.44, 0.45), (-1.02, s * 0.455, 0.03)], lambda t: 0.028 - 0.008 * t, 8)
        shapes.lathe(iron, [(0.0, -0.002), (0.026, 0.0), (0.026, 0.05), (0.022, 0.055)], Matrix.Translation((-1.02, s * 0.455, 0.0)), 10)
        rod(iron, [(-0.99, s * 0.43, 0.5), (-0.55, s * 0.38, 0.68)], 0.0085, 6)
    for x in (-1.0, -0.2, 0.8):
        plank(plain, (x, -0.5, 0.75), (x, 0.5, 0.75), 0.07, 0.07, (0, 0, 1), 340 + round(x * 10), texels=0.4)
    rod(iron, [(WHEEL_X, -WHEEL_Y - 0.07, WHEEL), (WHEEL_X, WHEEL_Y + 0.07, WHEEL)], 0.019, 10)
    for s in (-1, 1):
        for d in (-1, 1):  # what the axle hangs in
            rod(iron, [(WHEEL_X + d * 0.14, s * 0.4, 0.68), (WHEEL_X, s * 0.4, WHEEL)], 0.012, 6)
    wheels = bmesh.new()
    for s in (-1, 1):
        at = Matrix.Translation((WHEEL_X, s * WHEEL_Y, WHEEL)) @ Matrix.Rotation(0.5 + s, 4, "Y") @ Matrix.Rotation(0 if s < 0 else math.pi, 4, "Z")
        _wheel(wheels, iron, at, s + 2)
    letters = mats["lettering"]
    for s in (-1, 1):  # clear of the wheel on each side
        name = f"firm{s}"
        letters.design(name, 2.0, 0.25, [("ABELARD & DAUGHTER", "Teko", 0.125, 0.6 * s, 0.0, 0)], [(-0.95, 0.95, 0.092, 0.1, 1), (-0.95, 0.95, -0.1, -0.092, 1), (-0.95, -0.942, -0.1, 0.1, 1), (0.942, 0.95, -0.1, 0.1, 1)])
        letters.place(green, name, (0, s * (HALF_Y + 0.025), 0.85), (-s, 0, 0), (0, 0, 1), (0, s, 0))
    prop.add("Body", green, mats["cart_paint"])
    prop.add("Timber", plain, mats["cart_wood"])
    prop.add("Wheels", wheels, mats["cart_wheel"], 45)
    prop.add("Iron", iron, mats["hoop"], 45)


def _trays(prop, mats):
    """Six slatted trays, the back row raised and all tipped toward the buyer."""
    wood, nails, fruit, cards, sticks = (bmesh.new() for _ in range(5))
    letters = mats["lettering"]
    size, deep = (0.72, 0.5, 0.15), 0.055
    rows = [(-0.27, 1.0, 0.16, ((APPLE, "APPLES", "3 for 5¢"), (ORANGE, "ORANGES", "25¢ doz"), (PEAR, "PEARS", "4¢ each"))), (0.27, 1.22, 0.24, ((LEMON, "LEMONS", "2¢ each"), (GREEN_APPLE, "PIPPINS", "6¢ lb"), (PLUM, "PLUMS", "8¢ lb")))]
    number = 0
    for y, z, tip, kinds in rows:
        for x, (kind, name, price) in zip((-0.77, 0.0, 0.77), kinds):
            number += 1
            tray = Matrix.Translation((x, y, z)) @ Matrix.Rotation(tip, 4, "X") @ Matrix.Rotation(0.02 * (number % 3 - 1), 4, "Z") @ Matrix.Translation((0, 0, -size[2] / 2))
            crate(wood, nails, tray, size, 2, 350 + number, lid=False)
            half_x, half_y = size[0] / 2 - 0.016, size[1] / 2 - 0.016
            since = so_far(wood)
            sheet(wood, [[tray @ Vector((sx * half_x, sy * half_y, deep)) for sx in (-1, 1)] for sy in (-1, 1)])
            mark(wood, since, lambda p: (0, 0, 0), 0.95, 0.4)
            count = {LEMON: 52, PLUM: 60, PEAR: 34}.get(kind, 38)
            _heap(fruit, kind, tray, count, half_x, half_y, deep, 20 + number)
            # A price on a stick, leaning a little.
            letters.design(name, 0.17, 0.12, [(name, "Teko", 0.058, 0, 0.026, 0), (price, "Teko", 0.068, 0, -0.022, 1)], [(-0.079, 0.079, 0.05, 0.053, 1), (-0.079, 0.079, -0.053, -0.05, 1)])
            at = tray @ Matrix.Translation((0.2 - 0.17 * (number % 3), half_y * (0.5 if y < 0 else 0.62), 0.235)) @ Matrix.Rotation(-tip - 0.1, 4, "X") @ Matrix.Rotation(0.12 * (number % 3 - 1), 4, "Y")
            since = so_far(cards)
            sheet(cards, [[at @ Vector((px, -0.004 - 0.05 * px * px / 0.16, pz)) for px in (-0.084, -0.03, 0.03, 0.084)] for pz in (-0.059, 0.059)])
            letters.place(cards, name, at.translation, at.to_3x3() @ Vector((1, 0, 0)), at.to_3x3() @ Vector((0, 0, 1)), at.to_3x3() @ Vector((0, -1, 0)), list(cards.faces)[since[1] :])
            sheet(cards, [[at @ Vector((px, -0.002 - 0.05 * px * px / 0.16, pz)) for px in (0.084, -0.084)] for pz in (-0.059, 0.059)])
            rod(sticks, [at @ Vector((0, 0.003, 0.04)), at @ Vector((0, 0.003, -0.2))], 0.0045, 5)
    # What the back row stands on.
    for k, z in enumerate((1.02, 1.13)):
        plank(wood, (-1.16, 0.05, z), (1.16, 0.05, z), 0.1, 0.02, (0, -1, 0), 370 + k, texels=0.6)
        plank(wood, (-1.16, 0.5, z), (1.16, 0.5, z), 0.1, 0.02, (0, 1, 0), 374 + k)
    for x in (-1.14, 1.14):
        plank(wood, (x, 0.04, 1.075), (x, 0.51, 1.075), 0.2, 0.02, (x, 0, 0), 380 + round(x))
    for k, (x, turn) in enumerate(((-0.92, 0.3), (0.92, 2.2))):
        hook = Vector((x, -0.62, 2.03))
        rope(sticks, [hook, hook - Vector((0, 0, 0.12))], 0.004, k, 5)
        _bananas(fruit, Matrix.Translation(hook - Vector((0, 0, 0.17))) @ Matrix.Rotation(turn, 4, "Z"), 40 + k)
    prop.add("Trays", wood, mats["crate"])
    prop.add("TrayNails", nails, mats["hoop"])
    prop.add("Cards", cards, mats["price_card"], closed=False)
    return fruit, sticks


def _on_the_ground(prop, mats, fruit):
    """Spare stock behind the handles: two crates, one open, and a sack."""
    wood, nails = bmesh.new(), bmesh.new()
    low = Matrix.Translation((-1.82, 0.72, 0)) @ Matrix.Rotation(0.12, 4, "Z")
    crate(wood, nails, low, (0.62, 0.46, 0.34), 3, 401)
    high = Matrix.Translation((-1.79, 0.75, 0.355)) @ Matrix.Rotation(-0.16, 4, "Z")
    crate(wood, nails, high, (0.6, 0.44, 0.26), 2, 402, lid=False)
    since = so_far(wood)
    sheet(wood, [[high @ Vector((sx * 0.284, sy * 0.204, 0.14)) for sx in (-1, 1)] for sy in (-1, 1)])
    mark(wood, since, lambda p: (0, 0, 0), 0.95, 0.4)
    _heap(fruit, ORANGE, high, 22, 0.284, 0.204, 0.14, 33)
    letters = mats["lettering"]
    letters.design("grove", 0.5, 0.24, [("SALT CREEK", "Teko", 0.085, 0, 0.05, 1), ("ORANGES", "Teko", 0.12, 0, -0.035, 1)])
    for at, z in ((low, 0.17), (high, 0.13)):
        for out in (-1, 1):
            way = at.to_3x3()
            letters.place(wood, "grove", at @ Vector((0, out * 0.225, z)), way @ Vector((-out, 0, 0)), (0, 0, 1), way @ Vector((0, out, 0)))
    prop.add("Spares", wood, mats["crate"])
    prop.add("SpareNails", nails, mats["hoop"])
    potato_sack(prop, Matrix.Translation((-1.28, 0.95, 0)) @ Matrix.Rotation(2.4, 4, "Z") @ Matrix.Diagonal((0.85, 0.85, 0.85, 1)), mats, 71, 0.06)


# --------------------------------------------------------------- the canopy
def _canopy(prop, mats):
    wood, iron = bmesh.new(), bmesh.new()
    (y0, z0), (y1, z1) = FRONT_RAIL, BACK_RAIL

    def roof(y):
        return z0 + (z1 - z0) * (y - y0) / (y1 - y0)

    for x in (-1.15, 1.15):
        for y in (-0.5, 0.5):
            plank(wood, (x, y, 0.7), (x, y, roof(y) - 0.03), 0.052, 0.052, (0, -1, 0), 420 + round(x * 3 + y * 8), 0.007)
        plank(wood, (x, y0, z0 - 0.03), (x, y1, z1 - 0.03), 0.04, 0.045, (0, 0, 1), 430 + round(x), 0.006)
        rod(iron, [(x, -0.5, 1.8), (x, -0.8, roof(-0.8) - 0.06)], 0.007, 6)
    for y, z in ((y0 + 0.01, z0 - 0.028), (-0.1, roof(-0.1) - 0.03), (y1 - 0.01, z1 - 0.028)):
        plank(wood, (-CANOPY_X, y, z), (CANOPY_X, y, z), 0.04, 0.04, (0, 0, 1), 440 + round(y * 10), 0.007, mids=3)
    prop.add("Frame", wood, mats["cart_paint_plain"])

    # The cloth is tacked along three rails and holds rain between them.
    rows, cols = 17, 33
    grid = np.zeros((rows, cols, 3))
    grid[..., 0] = np.linspace(-CANOPY_X, CANOPY_X, cols)[None]
    grid[..., 1] = np.linspace(y0, y1, rows)[:, None]
    grid[..., 2] = roof(grid[..., 1])
    held = np.zeros((rows, cols), bool)
    held[[0, rows // 2, -1]] = True
    held[:, [0, -1]] = True
    sagging = hang(grid, held, None, rounds=60, weight=0.0012, stiff=0.1, slack=1.022, seed=6)
    sagging[..., 2] = np.minimum(sagging[..., 2], grid[..., 2] + 0.004) + 0.003
    cloth = bmesh.new()
    since = so_far(cloth)
    shell(cloth, sagging, 0.004, 0.5)
    mark(cloth, since, lambda p: (p.y * 1.04, p.x + CANOPY_X + STRIPE / 2, 0))

    # The valance: a scallop to each stripe, frayed, with one torn.
    rng = np.random.default_rng(9)
    edges = [((-CANOPY_X, y0), (CANOPY_X, y0), z0, z0), ((CANOPY_X, y0), (CANOPY_X, y1), z0, z1), ((CANOPY_X, y1), (-CANOPY_X, y1), z1, z1), ((-CANOPY_X, y1), (-CANOPY_X, y0), z1, z0)]
    for number, (a, b, za, zb) in enumerate(edges):
        long = math.dist(a, b)
        scallops = round(long / STRIPE)
        steps = scallops * 5
        out = Vector((b[1] - a[1], a[0] - b[0], 0)).normalized()
        phase = rng.uniform(0, 6)
        frays = rng.uniform(-0.006, 0.006, steps + 1)
        cut_short = {(0, 9): 0.075, (2, 3): 0.05}
        lines = []
        for v in (0.0, 0.15, 0.5, 0.85, 1.0):
            line = []
            for i in range(steps + 1):
                u = i / steps
                scallop = abs(math.sin(math.pi * u * scallops)) ** 0.62
                drop = 0.105 + 0.062 * scallop + frays[i] * (v == 1.0)
                torn = cut_short.get((number, int(u * scallops * 0.9999)), 0.0) * scallop
                drop -= torn * (0.6 + 0.4 * math.sin(i * 2.1))
                ripple = 0.016 * math.sin(u * long * 13 + phase) + 0.01 * math.sin(u * long * 29 + phase * 2)
                p = Vector((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, za + (zb - za) * u + 0.004))
                line.append(p + out * (0.004 + v * (0.012 + ripple)) - Vector((0, 0, drop * v)))
            lines.append(line)
        since = so_far(cloth)
        sheet(cloth, lines[::-1])
        # The stripes are as wide as the scallops, and meet between them.
        axis, start, span = (0, -CANOPY_X, 2 * CANOPY_X) if number in (0, 2) else (1, y0, y1 - y0)
        mark(cloth, since, lambda p, k=axis, low=start, each=span / scallops: (p.z, ((p[k] - low) / each + 0.5) * STRIPE, 0))
    prop.add("Canopy", cloth, mats["canopy_cloth"], 180, closed=False)

    # The sign stands on the front rail.
    letters = mats["lettering"]
    letters.design("fresh", 1.72, 0.33, [("FRESH FRUIT", "Teko", 0.36, 0.0, -0.018, 0)], [(-0.83, 0.83, 0.135, 0.143, 1), (-0.83, 0.83, -0.143, -0.135, 1), (-0.83, -0.822, -0.143, 0.143, 1), (0.822, 0.83, -0.143, 0.143, 1)])
    board = bmesh.new()
    lean = Matrix.Translation((0, y0 + 0.03, z0 + 0.2)) @ Matrix.Rotation(-0.05, 4, "X")
    for k, z in enumerate((-0.082, 0.082)):
        plank(board, lean @ Vector((-0.86, 0, z)), lean @ Vector((0.86, 0, z)), 0.162, 0.022, lean.to_3x3() @ Vector((0, -1, 0)), 460 + k, 0.003, mids=2)
    letters.place(board, "fresh", lean @ Vector((0, -0.011, 0)), (1, 0, 0), lean.to_3x3() @ Vector((0, 0, 1)), (0, -1, 0))
    for z in (-0.172, 0.172):
        plank(board, lean @ Vector((-0.885, -0.004, z)), lean @ Vector((0.885, -0.004, z)), 0.026, 0.034, lean.to_3x3() @ Vector((0, -1, 0)), 465 + round(z * 9), 0.006)
    for x in (-0.872, 0.872):
        plank(board, lean @ Vector((x, -0.004, -0.16)), lean @ Vector((x, -0.004, 0.16)), 0.026, 0.033, lean.to_3x3() @ Vector((0, -1, 0)), 468 + round(x), 0.006)
    for x in (-0.6, 0.6):
        rod(iron, [lean @ Vector((x, 0.016, 0.1)), lean @ Vector((x, 0.018, -0.17)), Vector((x, y0 + 0.02, z0 - 0.04))], 0.007, 6)
        rod(iron, [lean @ Vector((x, 0.016, 0.1)), Vector((x, y0 + 0.36, roof(y0 + 0.36) + 0.012))], 0.006, 6)
    prop.add("Sign", board, mats["cart_sign"])
    prop.add("CanopyIron", iron, mats["hoop"], 45)


def _scale(prop, mats, fruit):
    """A spring scale that hangs from the front rail, with a pan on three chains."""
    brass, face = bmesh.new(), bmesh.new()
    hang_at = Vector((0.5, -0.72, 0))
    dial = Matrix.Translation(hang_at + Vector((0, 0, 1.79))) @ shapes.FRONT
    shapes.lathe(brass, [(0.0, -0.032), (0.082, -0.032), (0.094, -0.026), (0.097, -0.01), (0.097, 0.018), (0.1, 0.024), (0.097, 0.03), (0.09, 0.031), (0.087, 0.026), (0.087, 0.02)], dial, 32)
    shapes.lathe(face, [(0.088, 0.0255), (0.0, 0.026)], dial, 24)
    mats["lettering"].design("dial", 0.18, 0.18, [("LB", "Teko", 0.03, 0, -0.035, 0), *((str(k * 2), "Teko", 0.026, 0.062 * math.sin(math.tau * k / 8), 0.062 * math.cos(math.tau * k / 8), 0) for k in range(8))])
    mats["lettering"].place(face, "dial", dial @ Vector((0, 0, 0.026)), (1, 0, 0), (0, 0, 1), (0, -1, 0))
    rod(brass, [dial @ Vector((0.01, 0.0, 0.03)), dial @ Vector((-0.045, 0.034, 0.03))], lambda t: 0.0045 - 0.003 * t, 5)
    rod(brass, smooth_line([hang_at + Vector(p) for p in ((0, 0, 1.88), (0, 0, 1.92), (0.018, 0, 1.945), (0.012, 0, 1.975), (0, 0, 1.985), (0, 0.05, 2.06))], 2), 0.005, 6)
    rod(brass, [hang_at + Vector((0, 0, 1.7)), hang_at + Vector((0, 0, 1.655))], 0.006, 6)
    pan = hang_at + Vector((0, 0, 1.4))
    for k in range(3):
        a = math.tau * k / 3 + 0.4
        rod(brass, [hang_at + Vector((0, 0, 1.655)), pan + Vector((0.145 * math.cos(a), 0.145 * math.sin(a), 0.028))], 0.0028, 4)
    shapes.lathe(brass, [(0.0, -0.016), (0.08, -0.012), (0.125, 0.004), (0.148, 0.026), (0.153, 0.028), (0.153, 0.032), (0.146, 0.031), (0.122, 0.01), (0.078, -0.007), (0.0, -0.011)], Matrix.Translation(pan), 32)
    for k in range(4):
        a = math.tau * k / 4 + 0.7
        _fruit(fruit, APPLE, Matrix.Translation(pan + Vector((0.05 * math.cos(a), 0.05 * math.sin(a), 0.036 + 0.002 * k))) @ Euler((0.4 * k, 0.3, k * 1.7)).to_matrix().to_4x4(), 900 + k)
    prop.add("Scale", brass, mats["scale_brass"], 45)
    prop.add("Dial", face, mats["price_card"], closed=False)


def _lantern(prop, mats):
    """Storm lanterns, burning: one on a hook at each front post, and one under the deck."""
    tin, glass, flame = bmesh.new(), bmesh.new(), bmesh.new()
    hooks = [((s * 1.24, -0.66, 1.5), [(s * 1.17, -0.53, 1.93), (s * 1.21, -0.6, 1.93), (s * 1.24, -0.66, 1.9), (s * 1.24, -0.665, 1.862), (s * 1.24, -0.65, 1.848)]) for s in (-1, 1)]
    hooks.append(((-0.42, -0.05, 0.33), [(-0.42, -0.05, 0.75), (-0.42, -0.055, 0.7), (-0.42, -0.065, 0.685), (-0.42, -0.05, 0.676)]))
    for place, hook in hooks:
        at = Matrix.Translation(place)
        shapes.lathe(tin, [(0.0, 0.0), (0.07, 0.0), (0.075, 0.006), (0.075, 0.04), (0.07, 0.052), (0.045, 0.06), (0.034, 0.066), (0.034, 0.08), (0.044, 0.084), (0.044, 0.09), (0.0, 0.092)], at, 24)
        shapes.lathe(tin, [(0.03, 0.212), (0.044, 0.213), (0.046, 0.22), (0.036, 0.228), (0.034, 0.25), (0.05, 0.254), (0.05, 0.26), (0.03, 0.275), (0.018, 0.29), (0.0, 0.292)], at, 20)
        for s in (-1, 1):
            rod(tin, smooth_line([at @ Vector((s * 0.068, 0, 0.05)), at @ Vector((s * 0.08, 0, 0.09)), at @ Vector((s * 0.08, 0, 0.2)), at @ Vector((s * 0.06, 0, 0.245)), at @ Vector((s * 0.034, 0, 0.255))], 3), 0.0065, 6)
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 4
            rod(tin, smooth_line([at @ Vector((r * math.cos(a), r * math.sin(a), z)) for r, z in ((0.04, 0.09), (0.062, 0.12), (0.062, 0.165), (0.04, 0.214))], 2), 0.002, 4)
        rod(tin, smooth_line([at @ Vector(p) for p in ((-0.078, 0, 0.19), (-0.07, 0, 0.28), (0, 0, 0.35), (0.07, 0, 0.28), (0.078, 0, 0.19))], 4), 0.0025, 5)
        rod(tin, smooth_line(hook, 3), 0.005, 6)
        shapes.lathe(glass, [(0.036, 0.09), (0.05, 0.11), (0.058, 0.14), (0.055, 0.17), (0.044, 0.195), (0.033, 0.213)], at, 20)
        shapes.lathe(flame, [(0.0, 0.092), (0.012, 0.1), (0.015, 0.113), (0.011, 0.13), (0.005, 0.15), (0.0, 0.165)], at, 8)
        # The flame is too small to light the fruit without noise, so a lamp inside it does.
        prop.light("CartLantern", "POINT", at @ Vector((0, 0, 0.125)), 80, rgba("#ffb46a")[:3], shadow_soft_size=0.02)
    prop.add("Lantern", tin, mats["lantern_tin"], 45)
    prop.add("Flame", flame, mats["flame"], 80).visible_shadow = False
    return glass


def cart(at, turn, mats):
    prop = Prop("Cart", at, turn)
    _barrow(prop, mats)
    fruit, sticks = _trays(prop, mats)
    _on_the_ground(prop, mats, fruit)
    _canopy(prop, mats)
    _scale(prop, mats, fruit)
    glass = _lantern(prop, mats)
    prop.add("Fruit", fruit, mats["fruit"], 80)
    prop.add("Sticks", sticks, mats["hemp"], 60)
    prop.live("Glass_Cart", glass, mats["window"], "Glass")
    return prop.finish(viewpoints((0, 0), 4.0, (0.95, 1.7, 3.0), 16))
