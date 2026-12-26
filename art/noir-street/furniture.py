"""The street's own furniture: cast-iron lamp posts, zinc bins, barrels, crates, sacks,
and a café's chalkboard."""

import math
import random

import bmesh
import numpy as np
import sculpt as S
import shapes
from goods import cask, crate, potato_sack
from mathutils import Matrix, Vector
from props import Prop, mark, nail, plank, rod, rope, sheet, smooth_line, so_far, viewpoints


# --------------------------------------------------------------- lamp posts
def lamp_post(x, y, mats, number=0):
    """A fluted cast-iron post with a six-sided lantern. Its lamp is at z = 4.55, and the
    glass around it stays a mesh of its own, for the web scene to light."""
    prop = Prop(f"LampPost{number}", (x, y, 0), 0.35 + number * 1.3)
    bm = bmesh.new()
    shapes.molding(bm, [(0.17, 0.17, 0.02, -0.03), (0.17, 0.17, 0.02, 0.075), (0.165, 0.165, 0.02, 0.085), (0.15, 0.15, 0.02, 0.095), (0.142, 0.142, 0.02, 0.112), (0.137, 0.137, 0.03, 0.118)], per_corner=4)

    # The pedestal: eight panels between beads, swelling at the foot.
    def panels(a, t):
        inside = min(1, max(0, (t - 0.17) / 0.05)) * min(1, max(0, (0.83 - t) / 0.05))
        flat = math.cos(math.pi / 8) / math.cos((a + math.pi / 8) % (math.pi / 4) - math.pi / 8)
        ridge = abs(((a / (math.pi / 4)) + 0.5) % 1 - 0.5)
        return flat * (1 - 0.055 * inside * (1 if ridge < 0.34 else 0))

    shapes.lathe(bm, [(0.137, 0.115), (0.139, 0.135), (0.134, 0.155), (0.122, 0.17), (0.119, 0.18), (0.119, 0.195), (0.116, 0.4), (0.113, 0.555), (0.113, 0.57), (0.122, 0.585), (0.124, 0.6), (0.117, 0.612)], None, 48, panels)
    # Bell, collar, and the neck the shaft grows from.
    shapes.lathe(bm, shapes.curve([(0.112, 0.61), (0.1, 0.64), (0.079, 0.7), (0.071, 0.76)], 3) + shapes.curve([(0.071, 0.762), (0.084, 0.772), (0.088, 0.785), (0.084, 0.798), (0.07, 0.808)], 2) + [(0.066, 0.83)], None, 24)

    # The shaft: twelve flutes, stopped by plain bands.
    def flutes(a, t):
        plain = min(1, max(0, (t - 0.02) / 0.03)) * min(1, max(0, (0.98 - t) / 0.03))
        return 1 - 0.13 * plain * (0.5 - 0.5 * math.cos(a * 12))

    stops = [0.0, 0.02, 0.05, 0.36, 0.65, 0.95, 0.98, 1.0]
    even = [0.063 - 0.0195 * t for t in stops]
    # The lathe tells `flutes` which step it is on, so look up how far along that is.
    shapes.lathe(bm, [(r, 0.82 + 2.86 * t) for r, t in zip(even, stops)], None, 48, lambda a, i: flutes(a, stops[round(i * (len(stops) - 1))]))
    for z, r in ((1.55, 0.061), (2.75, 0.053)):
        shapes.lathe(bm, shapes.curve([(r - 0.004, z - 0.022), (r + 0.004, z - 0.014), (r + 0.007, z), (r + 0.004, z + 0.014), (r - 0.004, z + 0.022)], 2), None, 16)

    # The capital: a cup of leaves under the lantern's seat.
    def leaves(a, t):
        return 1 + 0.16 * math.sin(math.pi * min(1, t * 1.5)) * (abs(math.cos(a * 4)) ** 0.7 - 0.5)

    shapes.lathe(bm, shapes.curve([(0.044, 3.66), (0.06, 3.675), (0.062, 3.69), (0.05, 3.705), (0.046, 3.76), (0.072, 3.93), (0.08, 3.97), (0.066, 3.99), (0.046, 4.05), (0.06, 4.12), (0.1, 4.17), (0.142, 4.195)], 2), None, 24, leaves)
    # A bar to lean a ladder on, with balls at its ends.
    for s in (-1, 1):
        shapes.lathe(bm, [(0.02, 0.03), (0.013, 0.05), (0.011, 0.06), (0.0105, 0.28), (0.014, 0.287), (0.022, 0.298), (0.026, 0.314), (0.022, 0.33), (0.012, 0.339), (0.0, 0.341)], Matrix.Translation((0, 0, 3.74)) @ Matrix.Rotation(s * math.pi / 2, 4, "Y"), 8)
    # Scrolls that carry the lantern's corners.
    for k in range(3):
        turn = Matrix.Rotation(math.tau * k / 3 + math.pi / 6, 3, "Z")
        line = [(0.05, 0, 3.92), (0.085, 0, 3.9), (0.118, 0, 3.94), (0.112, 0, 4.0), (0.09, 0, 4.03), (0.1, 0, 4.09), (0.135, 0, 4.14), (0.15, 0, 4.2)]
        rod(bm, [turn @ p for p in smooth_line(line, 2)], lambda t: 0.0085 - 0.002 * t, 6)

    # The lantern: six leaning bars between two rings, under a cap with a vent.
    shapes.lathe(bm, [(0.06, 4.188), (0.15, 4.188), (0.166, 4.196), (0.17, 4.21), (0.166, 4.224), (0.158, 4.23), (0.158, 4.252), (0.13, 4.254), (0.0, 4.248)], None, 6)
    for k in range(6):
        a = math.tau * k / 6
        low, high = Vector((0.152 * math.cos(a), 0.152 * math.sin(a), 4.245)), Vector((0.217 * math.cos(a), 0.217 * math.sin(a), 4.835))
        plank(bm, low, high, 0.02, 0.016, (math.cos(a), math.sin(a), 0), 0, 0.004, wear=0, mids=0)
        # The ring of glazing bars.
        b = a + math.tau / 6
        t = 0.7
        r = 0.152 + 0.065 * t - 0.002
        z = 4.245 + 0.59 * t
        plank(bm, (r * math.cos(a), r * math.sin(a), z), (r * math.cos(b), r * math.sin(b), z), 0.011, 0.011, (math.cos((a + b) / 2), math.sin((a + b) / 2), 0), 0, 0.003, wear=0, mids=0)
        shapes.lathe(bm, [(0.016, 0.0), (0.017, 0.012), (0.01, 0.024), (0.007, 0.034), (0.0, 0.052)], Matrix.Translation((0.236 * math.cos(a), 0.236 * math.sin(a), 4.868)), 8)
    shapes.lathe(bm, [(0.19, 4.822), (0.226, 4.822), (0.246, 4.832), (0.252, 4.848), (0.248, 4.866), (0.228, 4.874), (0.19, 4.892), (0.15, 4.925), (0.12, 4.968), (0.102, 5.012), (0.098, 5.024)], None, 6)
    shapes.lathe(bm, [(0.098, 5.018), (0.106, 5.024), (0.106, 5.032), (0.082, 5.036), (0.08, 5.085), (0.1, 5.088), (0.103, 5.098), (0.092, 5.112), (0.06, 5.136), (0.03, 5.148), (0.022, 5.156), (0.02, 5.17), (0.034, 5.182), (0.038, 5.198), (0.03, 5.214), (0.014, 5.226), (0.009, 5.25), (0.0, 5.3)], None, 12)
    prop.add("Iron", bm, mats["cast_iron"], 42)

    # Slots in the vent, and the little door the fitter opens.
    bm = bmesh.new()
    for k in range(9):
        a = math.tau * k / 9
        at = Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((0.0815, 0, 5.061))
        sheet(bm, [[at @ Vector((0, y, z)) for y in (-0.01, 0.01)] for z in (-0.017, 0.017)])
    prop.add("Vent", bm, mats["soot"], closed=False)
    bm = bmesh.new()
    face = math.cos(math.pi / 8)
    at = Matrix.Translation((0, -0.1175 * face, 0.375)) @ shapes.FRONT
    shapes.skin(bm, [[at @ Vector(p) for p in shapes.round_rect(hx, hy, r, z, 4)] for hx, hy, r, z in ((0.034, 0.125, 0.012, -0.01), (0.034, 0.125, 0.012, 0.006), (0.0325, 0.1235, 0.011, 0.0085), (0.026, 0.117, 0.008, 0.0085), (0.0245, 0.1155, 0.007, 0.006))])
    shapes.lathe(bm, [(0.009, 0.0), (0.009, 0.01), (0.006, 0.012), (0.0, 0.012)], at @ Matrix.Translation((0.016, 0.0, 0.0)), 10)
    for z in (-0.08, 0.08):
        shapes.lathe(bm, [(0.006, -0.018), (0.006, 0.018), (0.0, 0.018)], at @ Matrix.Translation((-0.034, z, 0.006)) @ Matrix.Rotation(math.pi / 2, 4, "X"), 8)
    prop.add("Door", bm, mats["cast_iron"], 42)

    glass = bmesh.new()
    shapes.lathe(glass, [(0.0, 4.25), (0.136, 4.262), (0.2, 4.81), (0.0, 4.82)], None, 6)
    obj = prop.live(f"LampGlass{int(x)}_{int(y)}", glass, mats["lampglass"])
    obj.data.shade_flat()
    obj.visible_shadow = False  # or it would keep in the light of the lamp inside it
    prop.light(f"LampLight{int(x)}_{int(y)}", "POINT", (0, 0, 4.55), 380, (1.0, 0.584, 0.254), shadow_soft_size=0.12)
    return prop.finish(viewpoints((0, 0), 3.0, (0.95, 1.8, 3.5, 5.6), 12))


# --------------------------------------------------------------------- bins
def bin_(at, mats, seed, askew=False):
    """A zinc trash can, ribbed, dented, and lidded. Askew, its lid shows the trash."""
    rng = random.Random(seed)
    prop = Prop(f"Bin{seed}", at, rng.uniform(0, math.tau))
    dents = [(rng.uniform(0, math.tau), rng.uniform(0.2, 0.7), rng.uniform(0.09, 0.16), rng.uniform(0.025, 0.06)) for _ in range(6)]

    def dented(p):
        a, r = math.atan2(p.y, p.x), math.hypot(p.x, p.y)
        for turn, z, wide, deep in dents:
            off = math.hypot(((a - turn + math.pi) % math.tau - math.pi) * 0.27, p.z - z) / wide
            r -= deep * max(0.0, 1 - off * off) ** 2
        return Vector((r * math.cos(a), r * math.sin(a), p.z))

    zinc = bmesh.new()
    profile = [(0.0, 0.03), (0.236, 0.03), (0.242, 0.0), (0.25, 0.0), (0.255, 0.012), (0.25, 0.032), (0.2525, 0.07), (0.257, 0.25), (0.26, 0.34), (0.2665, 0.35), (0.267, 0.366), (0.261, 0.376), (0.265, 0.52), (0.27, 0.71), (0.2715, 0.73), (0.277, 0.74), (0.2775, 0.756), (0.272, 0.766), (0.2735, 0.805), (0.281, 0.813), (0.2815, 0.825), (0.2715, 0.8295), (0.262, 0.76), (0.255, 0.55)]
    ribbed = {6: 1, 7: 1, 8: 0.6, 11: 0.6, 12: 1, 13: 0.8}
    shapes.lathe(zinc, profile, None, 48, lambda a, t: 1 + 0.03 * ribbed.get(round(t * (len(profile) - 1)), 0) * math.sin(a * 16))
    for v in zinc.verts:
        v.co = dented(v.co)
    for s in (-1, 1):  # handles that hang from two ears
        hub = Vector((s * 0.272, 0, 0.64))
        for y in (-0.055, 0.055):
            shapes.block(zinc, hub + Vector((s * 0.004, y, 0)), (0.016, 0.028, 0.036), 0.004, segments=1)
        rod(zinc, smooth_line([hub + Vector((s * 0.014, -0.055, 0)), hub + Vector((s * 0.02, -0.056, -0.04)), hub + Vector((s * 0.018, -0.03, -0.062)), hub + Vector((s * 0.018, 0.03, -0.062)), hub + Vector((s * 0.02, 0.056, -0.04)), hub + Vector((s * 0.014, 0.055, 0))], 3), 0.005, 6)

    lid = bmesh.new()
    crown = [(0.27, -0.012), (0.292, -0.026), (0.297, -0.022), (0.296, 0.0), (0.291, 0.009), (0.278, 0.012), (0.262, 0.016), (0.256, 0.026), (0.2, 0.043), (0.12, 0.056), (0.1, 0.0545), (0.09, 0.059), (0.0, 0.063)]
    shapes.lathe(lid, crown, None, 28, lambda a, t: 1 + 0.004 * math.sin(a * 3 + seed) + 0.003 * math.sin(a * 5))
    for v in lid.verts:
        v.co.z += 0.004 * math.sin(math.atan2(v.co.y, v.co.x) * 2 + seed) - 0.02 * max(0, 1 - ((v.co.x - 0.1) ** 2 + (v.co.y + 0.08) ** 2) / 0.011) * (seed % 2)
    rod(lid, smooth_line([(-0.058, 0, 0.055), (-0.056, 0, 0.083), (-0.03, 0, 0.098), (0.03, 0, 0.098), (0.056, 0, 0.083), (0.058, 0, 0.055)], 3), 0.0065, 6)
    if askew:
        seat = Matrix.Translation((0.1, -0.045, 0.868)) @ Matrix.Rotation(0.5, 4, "Z") @ Matrix.Rotation(0.19, 4, "Y")
        trash = bmesh.new()
        for k in range(5):
            _crumple(trash, Vector((-0.15 + 0.07 * (k % 3), -0.14 + 0.075 * k, 0.775 + 0.012 * (k % 2))), 0.085, seed + k)
        prop.add("Trash", trash, mats["newsprint"], 30)
    else:
        seat = Matrix.Translation((0.003, 0.002, 0.832)) @ Matrix.Rotation(rng.uniform(-0.012, 0.012), 4, "X")
    bmesh.ops.transform(lid, matrix=seat, verts=lid.verts)
    prop.add("Body", zinc, mats["zinc"], 48)
    prop.add("Lid", lid, mats["zinc"], 48)
    return prop.finish(viewpoints((0, 0), 3.0, (0.95, 1.7, 2.6), 12))


def _crumple(bm, at, radius, seed):
    """A ball of screwed-up newspaper."""
    made = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=radius)["verts"]
    p = np.array([v.co for v in made], dtype=np.float32) + seed * 3.7
    push = 1 + 0.34 * S.noise(p, 0.05, 2, seed)
    for v, k in zip(made, push):
        v.co = v.co * float(k) + at


# ------------------------------------------------- barrels, crates, and sacks
def barrel(at, mats, seed):
    prop = Prop(f"Barrel{seed}", at, seed * 1.7)
    cask(prop, Matrix.Identity(4), mats, seed)
    return prop.finish(viewpoints((0, 0), 3.0, (0.95, 1.7, 2.6), 12))


def crates(mats):
    """Three crates by the lane, one on top of the others."""
    prop = Prop("LaneCrates", (-9.45, 10.9, 0.15), 0.0)
    wood, nails = bmesh.new(), bmesh.new()
    letters = mats["lettering"]
    letters.design("eggs", 0.5, 0.36, [("EGGS", "Teko", 0.2, 0, 0.06, 0), ("HANDLE GENTLY", "Teko", 0.075, 0, -0.08, 0)])
    letters.design("soap", 0.5, 0.36, [("GULLIVANT", "Teko", 0.1, 0, 0.1, 0), ("LYE SOAP", "Teko", 0.15, 0, -0.01, 0), ("48 BARS", "Teko", 0.07, 0, -0.12, 0)])
    letters.design("tea", 0.5, 0.36, [("TEA", "Teko", 0.27, 0, 0.03, 0), ("KEEP DRY", "Teko", 0.09, 0, -0.12, 0)])
    for k, (x, y, z, turn, name) in enumerate(((0.15, -0.36, 0, 0.09, "eggs"), (-0.12, 0.35, 0, -0.14, "tea"), (0.03, -0.02, 0.616, 0.42, "soap"))):
        at = Matrix.Translation((x, y, z)) @ Matrix.Rotation(turn, 4, "Z")
        since = so_far(wood)
        crate(wood, nails, at, (0.6, 0.6, 0.6 if z == 0 else 0.5), 4 if z == 0 else 3, 41 + k)
        faces = list(wood.faces)[since[1] :]
        way = at.to_3x3()
        for out, right in (((0, -1, 0), (1, 0, 0)), ((1, 0, 0), (0, 1, 0))):
            letters.place(wood, name, at @ (Vector(out) * 0.3 + Vector((0, 0, 0.3))), way @ Vector(right), (0, 0, 1), way @ Vector(out), faces)
    prop.add("Wood", wood, mats["crate"])
    prop.add("Nails", nails, mats["hoop"])
    return prop.finish(viewpoints((0, 0), 3.5, (0.95, 1.7, 2.8), 12))


def sack(at, mats, seed, turn, lean):
    prop = Prop(f"Sack{seed}", at, turn)
    potato_sack(prop, Matrix.Identity(4), mats, seed, lean)
    return prop.finish(viewpoints((0, 0), 3.0, (0.95, 1.7, 2.6), 12))


def stall(mats):
    """Barrels, crates, and sacks by the left lane."""
    for k, (x, y) in enumerate(((-9.6, 17.6), (-9.0, 18.4), (-9.7, 19.2))):
        barrel((x, y, 0.15), mats, 3 + k)
    crates(mats)
    for k, (x, y, turn, lean) in enumerate(((-9.9, 20.4, 1.5, 0.05), (-9.5, 20.9, 1.9, -0.12), (-9.9, 21.5, 1.2, 0.1))):
        sack((x, y, 0.15), mats, 11 + k, turn, lean)


def bins(mats):
    for k, (x, y) in enumerate(((9.7, 3.0), (9.6, 3.7), (-9.8, 5.0), (9.7, 12.8))):
        bin_((x, y, 0.15), mats, 21 + k, askew=k == 1)


# ---------------------------------------------------------- the chalkboard
def sandwich_board(at, turn, mats):
    """A café's two chalkboards, hinged at the top and held by a cord."""
    prop = Prop("SandwichBoard", at, turn)
    letters = mats["lettering"]
    lines = [("The Lantern", "Pacifico", 0.092, 0, 0.32, 0), ("ALL NIGHT CAFE", "Teko", 0.058, 0, 0.225, 1), ("PEA SOUP  10¢", "Teko", 0.068, 0, 0.12, 0), ("PIE & GRAVY  25¢", "Teko", 0.068, 0, 0.035, 0), ("EGGS ANY WAY  20¢", "Teko", 0.068, 0, -0.05, 0), ("COFFEE  5¢", "Teko", 0.1, 0, -0.17, 1), ("come in out of the rain", "Pacifico", 0.046, 0, -0.31, 0)]
    letters.design("menu", 0.5, 0.8, lines, [(-0.17, 0.17, 0.18, 0.1835, 0), (-0.12, 0.12, -0.245, -0.2415, 0)])
    letters.design("coffee", 0.5, 0.8, [("Hot", "Pacifico", 0.15, 0, 0.25, 1), ("COFFEE", "Teko", 0.19, 0, 0.06, 0), ("5¢", "Teko", 0.26, 0, -0.16, 0), ("next door", "Pacifico", 0.06, 0, -0.33, 1)])
    wood, board, metal = bmesh.new(), bmesh.new(), bmesh.new()
    for s, name in ((-1, "menu"), (1, "coffee")):
        # Each leans back from the foot; z runs up the board and -y faces out.
        lean = Matrix.Translation((0, s * 0.255, 0)) @ Matrix.Rotation(0 if s < 0 else math.pi, 4, "Z") @ Matrix.Rotation(-0.2, 4, "X")
        way = lean.to_3x3()
        for x in (-1, 1):
            plank(wood, lean @ Vector((x * 0.283, 0, 0.0)), lean @ Vector((x * 0.283, 0, 1.1)), 0.054, 0.03, way @ Vector((0, -1, 0)), 60 + x + s * 3, 0.004)
        for z, wide in ((0.2, 0.07), (1.068, 0.06)):
            plank(wood, lean @ Vector((-0.256, 0.001, z)), lean @ Vector((0.256, 0.001, z)), wide, 0.027, way @ Vector((0, -1, 0)), 70 + round(z * 9) + s, 0.004)
        sheet(board, [[lean @ Vector((x, -0.004, z)) for x in (-0.258, 0.258)] for z in (0.23, 1.04)])
        letters.place(board, name, lean @ Vector((0, -0.004, 0.635)), way @ Vector((1, 0, 0)), way @ Vector((0, 0, 1)), way @ Vector((0, -1, 0)))
        since = so_far(wood)
        sheet(wood, [[lean @ Vector((x, 0.006, z)) for x in (0.258, -0.258)] for z in (0.23, 1.04)])
        mark(wood, since, lambda p: (p.z, p.x, 0), 0.8, 0.5)
        for x in (-1, 1):
            for z in (0.2, 1.068):
                nail(metal, lean @ Vector((x * 0.283, -0.0152, z)), way @ Vector((0, -1, 0)), 0.007)
    for x in (-0.2, 0.2):
        shapes.block(metal, (x, 0, 1.092), (0.07, 0.075, 0.004), 0.0015, segments=1)
        shapes.lathe(metal, [(0.007, -0.036), (0.007, 0.036), (0.0, 0.036)], Matrix.Translation((x, 0, 1.097)) @ Matrix.Rotation(math.pi / 2, 4, "Y"), 8)
    cord = bmesh.new()
    for x in (-0.283, 0.283):
        rope(cord, [(x, y, 0.42 + 0.9 * (y * y) - 0.02) for y in np.linspace(-0.17, 0.17, 7)], 0.0045, 3, 5)
    prop.add("Frame", wood, mats["cafe_wood"])
    prop.add("Slate", board, mats["slate"], closed=False)
    prop.add("Hinges", metal, mats["hoop"])
    prop.add("Cord", cord, mats["hemp"], 80, closed=False)
    return prop.finish(viewpoints((0, 0), 3.0, (0.95, 1.7, 2.6), 12))
