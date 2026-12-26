"""A telephone booth of the 1940s: painted timber on an iron foot, glazed on three
sides, with a folding door left ajar, a lit sign around the top, and a payphone inside.

It is built facing -Y.
"""

import math

import bmesh
import numpy as np
import shapes
from mathutils import Matrix, Vector
from nodes import rgba
from props import Prop, hoop, mark, plank, rod, sheet, smooth_line, so_far

FACE = 0.47  # from the middle to the plane of each wall
HALF = 0.43  # half the width between the posts
PANES = (0.725, 2.085)  # the glass, from bottom to top
CEILING = 2.36


def _bar(bm, a, b, wide, deep, face, seed):
    """A glazing bar: narrow, and round on its edges."""
    plank(bm, a, b, wide, deep, face, seed, min(wide, deep) * 0.32, wear=0.15, mids=0, back=0.8)


def _panel(bm, at, half_x, half_z, seed):
    """A raised panel: a bead, a sunk margin, and a field with sloping edges. It faces -Y."""
    since = so_far(bm)
    rings = []
    for inset, out in ((0.0, 0.0), (0.004, 0.006), (0.01, 0.007), (0.015, 0.002), (0.017, -0.008), (0.04, -0.008), (0.075, 0.004), (0.08, 0.0045)):
        x, z = half_x - inset, half_z - inset
        rings.append([at @ Vector((sx * x, -out, sz * z)) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    shapes.skin(bm, rings, cap_low=False)
    turn = at.inverted()
    mark(bm, since, lambda p: (lambda q: (q.z, q.x, 0))(turn @ p), (seed * 0.37) % 1)


def _leaf(wood, glass, at, half, columns, seed, low=0.12, high=2.17):
    """A framed leaf, panelled below and glazed above, standing on z = 0 of `at` and facing
    its -Y. Walls and door leaves are the same joinery."""
    way = at.to_3x3()
    out = way @ Vector((0, -1, 0))

    def put(x, y, z):
        return at @ Vector((x, y, z))

    stile = 0.05
    for s in (-1, 1):
        plank(wood, put(s * (half - stile / 2), 0, low), put(s * (half - stile / 2), 0, high), stile, 0.036, out, seed + s, 0.004, back=0.7)
    inner = half - stile
    for z, tall in ((low + 0.055, 0.11), (0.69, 0.07), (high - 0.042, 0.085)):
        plank(wood, put(-inner - 0.003, 0.001, z), put(inner + 0.003, 0.001, z), tall, 0.034, out, seed + round(z * 9), 0.004, back=0.7)
    z0, z1 = low + 0.11, 0.655
    middle = at @ Matrix.Translation((0, -0.008, (z0 + z1) / 2))
    _panel(wood, middle, inner, (z1 - z0) / 2, seed)
    since = so_far(wood)
    sheet(wood, [[put(x, 0.008, z) for x in (inner, -inner)] for z in (z0, z1)])
    mark(wood, since, lambda p: (p.z, p.x + p.y, 0), 0.5, 0.4)
    # The glass, in rounded bars.
    low_pane, high_pane = PANES
    rows = 4
    for c in range(1, columns):
        x = -inner + 2 * inner * c / columns
        _bar(wood, put(x, 0, low_pane), put(x, 0, high_pane), 0.02, 0.032, out, seed + 20 + c)
    tall = (high_pane - low_pane) / rows
    for r in range(1, rows):
        z = low_pane + tall * r
        _bar(wood, put(-inner, 0, z), put(inner, 0, z), 0.02, 0.03, out, seed + 30 + r)
    for r in range(rows):
        for c in range(columns):
            x0, x1 = (-inner + 2 * inner * (c + k) / columns for k in (0, 1))
            z = low_pane + tall * r
            sheet(glass, [[put(x, 0.0, h) for x in (x0, x1)] for h in (z, z + tall)])


def _shell(prop, mats):
    wood, glass, brass = bmesh.new(), bmesh.new(), bmesh.new()
    iron = bmesh.new()
    shapes.molding(iron, [(0.525, 0.525, 0.03, -0.02), (0.525, 0.525, 0.03, 0.075), (0.52, 0.52, 0.028, 0.086), (0.508, 0.508, 0.024, 0.09), (0.503, 0.503, 0.02, 0.098), (0.503, 0.503, 0.02, 0.118), (0.497, 0.497, 0.018, 0.122), (0.44, 0.44, 0.01, 0.123)], per_corner=4)
    prop.add("Foot", iron, mats["cast_iron"], 40)
    # Corner posts: square, with a reed down each outer corner.
    for sx in (-1, 1):
        for sy in (-1, 1):
            ring = []
            for x, y in ((-0.037, -0.037), (0.024, -0.037), (0.024, -0.031), (0.028, -0.036), (0.035, -0.038), (0.039, -0.035), (0.0385, -0.028), (0.031, -0.024), (0.037, -0.024), (0.037, 0.037), (-0.037, 0.037)):
                ring.append((sx * (0.468 + x), sy * (0.468 - y)))
            if sx * sy > 0:
                ring.reverse()
            since = so_far(wood)
            shapes.skin(wood, [[Vector((x, y, z)) for x, y in ring] for z in (0.11, 0.8, 1.5, 2.2)], cap_low=False, cap_high=False)
            mark(wood, since, lambda p: (p.z, p.x, p.y), 0.3 + 0.2 * sx + 0.1 * sy)
    for k in (1, 3):  # the sides; the back is boarded
        _leaf(wood, glass, Matrix.Rotation(k * math.pi / 2, 4, "Z") @ Matrix.Translation((0, -FACE, 0)), HALF, 2, 500 + k * 40)
    boards = bmesh.new()
    for k in range(6):
        x = -HALF + 0.86 * (k + 0.5) / 6
        plank(boards, (x, FACE - 0.01, 0.12), (x, FACE - 0.01, 2.2), 0.86 / 6 - 0.002, 0.022, (0, -1, 0), 700 + k, 0.003, back=0.3)

    prop.add("BackBoards", boards, mats["booth_boards"])

    # The folding door: two leaves, their fold pushed in by a hand's width.
    half, fold = 0.2125, math.radians(27)
    hinge = Vector((-HALF, -FACE, 0))
    first = Matrix.Translation(hinge) @ Matrix.Rotation(fold, 4, "Z")
    knee = first @ Vector((2 * half, 0, 0))
    second = Matrix.Translation(knee) @ Matrix.Rotation(-fold, 4, "Z")
    for at, seed in ((first, 800), (second, 850)):
        _leaf(wood, glass, at @ Matrix.Translation((half, 0, 0)), half - 0.002, 1, seed, 0.135, 2.165)
    for z in (0.35, 1.15, 1.95):
        rod(brass, [knee + Vector((0, 0.02, z - 0.045)), knee + Vector((0, 0.02, z + 0.045))], 0.0075, 8)
        rod(brass, [hinge + Vector((0, -0.02, z - 0.045)), hinge + Vector((0, -0.02, z + 0.045))], 0.0075, 8)
    # A pull and a push plate on the leading leaf, and a track over the door.
    pull = second @ Matrix.Translation((2 * half - 0.027, -0.018, 1.1))
    rod(brass, smooth_line([pull @ Vector(p) for p in ((0, 0.004, -0.085), (0, -0.03, -0.075), (0, -0.036, 0), (0, -0.03, 0.075), (0, 0.004, 0.085))], 3), 0.0075, 8)
    for z in (-0.085, 0.085):
        shapes.lathe(brass, [(0.015, -0.003), (0.015, 0.003), (0.011, 0.005), (0.0, 0.005)], pull @ Matrix.Translation((0, 0, z)) @ shapes.FRONT, 12)
    shapes.block(brass, (half, -0.0195, 0.19), (2 * half - 0.09, 0.004, 0.09), 0.0015, second, 1)
    shapes.block(brass, (half, -0.0195, 0.19), (2 * half - 0.09, 0.004, 0.09), 0.0015, first, 1)
    for k in range(4):  # a rail over each side, under the sign
        turn = Matrix.Rotation(k * math.pi / 2, 4, "Z")
        plank(wood, turn @ Vector((-HALF, -FACE, 2.194)), turn @ Vector((HALF, -FACE, 2.194)), 0.046, 0.05, turn.to_3x3() @ Vector((0, -1, 0)), 890 + k, 0.004, back=0.7)
    prop.add("Brass", brass, mats["scale_brass"], 45)
    return wood, glass


def _top(prop, mats, wood):
    """The lit sign on every side, under a roof that steps in like a picture palace's."""
    letters = mats["lettering"]
    letters.design("telephone", 0.84, 0.17, [("TELEPHONE", "Teko", 0.2, 0, -0.008, 0)], [(-0.4, -0.34, -0.006, 0.006, 0), (0.34, 0.4, -0.006, 0.006, 0)])
    lit = bmesh.new()
    for k in range(4):
        turn = Matrix.Rotation(k * math.pi / 2, 4, "Z")
        way = turn.to_3x3()
        for z in (2.232, 2.44):
            plank(wood, turn @ Vector((-0.49, -0.488, z)), turn @ Vector((0.49, -0.488, z)), 0.034, 0.05, way @ Vector((0, -1, 0)), 900 + k * 9 + round(z * 5), 0.007, mids=2)
        for x in (-0.462, 0.462):
            plank(wood, turn @ Vector((x, -0.487, 2.24)), turn @ Vector((x, -0.487, 2.43)), 0.06, 0.05, way @ Vector((0, -1, 0)), 950 + k * 9 + round(x), 0.006)
        since = so_far(lit)
        sheet(lit, [[turn @ Vector((x, -0.492 - 0.006 * (1 - (x / 0.44) ** 2), z)) for x in np.linspace(-0.436, 0.436, 5)] for z in (2.246, 2.426)])
        letters.place(lit, "telephone", turn @ Vector((0, -0.495, 2.336)), way @ Vector((1, 0, 0)), (0, 0, 1), way @ Vector((0, -1, 0)), list(lit.faces)[since[1] :])
    prop.add("Sign", lit, mats["booth_sign"], closed=False)
    since = so_far(wood)
    shapes.molding(wood, [
        (0.47, 0.47, 0.015, 2.452), (0.515, 0.515, 0.018, 2.455), (0.52, 0.52, 0.02, 2.462), (0.527, 0.527, 0.02, 2.478), (0.542, 0.542, 0.022, 2.492), (0.55, 0.55, 0.024, 2.498), (0.553, 0.553, 0.025, 2.508),
        (0.553, 0.553, 0.025, 2.536), (0.548, 0.548, 0.024, 2.545), (0.46, 0.46, 0.03, 2.56), (0.452, 0.452, 0.03, 2.566), (0.45, 0.45, 0.03, 2.578), (0.45, 0.45, 0.03, 2.622), (0.444, 0.444, 0.03, 2.632),
        (0.36, 0.36, 0.04, 2.644), (0.352, 0.352, 0.04, 2.65), (0.35, 0.35, 0.04, 2.662), (0.35, 0.35, 0.04, 2.7), (0.344, 0.344, 0.04, 2.71), (0.28, 0.28, 0.06, 2.724), (0.15, 0.15, 0.07, 2.742), (0.05, 0.05, 0.03, 2.748),
    ], per_corner=4)
    mark(wood, since, lambda p: (p.x, p.y, p.z), 0.35)
    vent = bmesh.new()
    shapes.lathe(vent, [(0.075, 2.735), (0.075, 2.765), (0.1, 2.77), (0.103, 2.778), (0.09, 2.79), (0.05, 2.803), (0.0, 2.808)], None, 24)
    prop.add("VentCap", vent, mats["cast_iron"], 45)

    inside = bmesh.new()
    sheet(inside, [[Vector((x, y, CEILING)) for x in (0.46, -0.46)] for y in (-0.46, 0.46)])
    for k in range(4):  # the back of each sign
        turn = Matrix.Rotation(k * math.pi / 2, 4, "Z")
        sheet(inside, [[turn @ Vector((x, -0.455, z)) for x in (0.46, -0.46)] for z in (2.19, CEILING)])
    prop.add("Ceiling", inside, mats["booth_inside"], closed=False, texels=0.5)
    lamp, rim = bmesh.new(), bmesh.new()
    at = Matrix.Translation((0, 0, CEILING)) @ Matrix.Rotation(math.pi, 4, "X")
    shapes.lathe(lamp, [(0.072, 0.004), (0.069, 0.02), (0.055, 0.04), (0.03, 0.052), (0.0, 0.056)], at, 20)
    prop.add("CeilingLamp", lamp, mats["booth_lamp"], 80, closed=False)
    hoop(rim, [(0.07, 0.0), (0.086, 0.0), (0.086, 0.008), (0.08, 0.014), (0.071, 0.014)], at, 24)
    prop.add("LampRing", rim, mats["scale_brass"], 45)
    prop.light("BoothLight", "POINT", (0, 0, 2.25), 60, rgba("#ffd9a0")[:3])


def _payphone(prop, mats):
    black, steel, holes = bmesh.new(), bmesh.new(), bmesh.new()
    wood = bmesh.new()
    y = FACE - 0.024  # the back boards' face
    plank(wood, (0, y - 0.012, 0.92), (0, y - 0.012, 1.93), 0.42, 0.024, (0, -1, 0), 980, 0.006)
    front = Matrix.Translation((0.0, y - 0.024, 1.36)) @ shapes.FRONT
    # Two castings: the coin works above, the vault below, both with rounded shoulders.
    for z, hx, hz, deep, r in ((0.075, 0.108, 0.165, 0.135, 0.045), (-0.165, 0.108, 0.078, 0.16, 0.018)):
        shapes.skin(black, [[front @ Vector((px, pz + z, d)) for px, pz, _ in shapes.round_rect(hx - i, hz - i, r, 0, 5)] for d, i in ((0.0, 0.0), (deep - 0.018, 0.0), (deep - 0.009, 0.0025), (deep - 0.003, 0.008), (deep, 0.018))], cap_low=False)
    top = front @ Matrix.Translation((0, 0.205, 0.135))
    shapes.skin(steel, [[top @ Vector((px, pz, d)) for px, pz, _ in shapes.round_rect(0.08 - i, 0.024 - i, 0.016, 0, 4)] for d, i in ((-0.006, 0.0), (0.004, 0.0), (0.006, 0.002))], cap_low=False)
    for x, w in ((-0.05, 0.0225), (0.0, 0.019), (0.05, 0.026)):
        shapes.block(holes, (x, 0, 0.0065), (w, 0.0035, 0.002), 0.0005, top, 1)
    # The dial, with ten finger holes.
    dial = front @ Matrix.Translation((0.028, 0.06, 0.135))
    shapes.lathe(steel, [(0.056, -0.002), (0.056, 0.006), (0.052, 0.012), (0.047, 0.013), (0.026, 0.0135), (0.022, 0.0145), (0.0, 0.0155)], dial, 32)
    for k in range(10):
        a = math.radians(62 + 28 * k)
        at = dial @ Matrix.Translation((0.0375 * math.cos(a), 0.0375 * math.sin(a), 0.0128))
        sheet(holes, [[at @ Vector((0, 0, 0.0008))] * 8, [at @ Vector((0.0062 * math.cos(b), 0.0062 * math.sin(b), 0.0008)) for b in (math.tau * j / 8 for j in range(8))]], around=True, flip=True)
    rod(steel, [dial @ Vector((0.045, -0.02, 0.014)), dial @ Vector((0.036, -0.026, 0.019)), dial @ Vector((0.03, -0.028, 0.014))], 0.002, 5)
    # A coin return, and the vault's lock.
    cup = front @ Matrix.Translation((-0.055, -0.155, 0.16))
    shapes.lathe(steel, [(0.028, -0.004), (0.028, 0.004), (0.024, 0.008), (0.02, 0.003), (0.0, 0.0)], cup, 20)
    shapes.lathe(steel, [(0.019, -0.004), (0.019, 0.004), (0.015, 0.007), (0.0, 0.007)], front @ Matrix.Translation((0.055, -0.165, 0.16)), 18)
    for x in (-0.09, 0.09):
        for z in (-0.225, 0.2):
            shapes.lathe(steel, [(0.007, -0.01), (0.007, 0.002), (0.004, 0.004), (0.0, 0.004)], front @ Matrix.Translation((x, z, 0.12)), 8)
    # The handset rests in a hook on the left, and its cord loops back to the box.
    hook = front @ Matrix.Translation((-0.135, 0.09, 0.075))
    shapes.block(steel, (0.012, 0.055, 0.0), (0.05, 0.014, 0.016), 0.004, hook, 1)
    rod(steel, smooth_line([hook @ Vector(p) for p in ((-0.03, 0.055, -0.024), (-0.034, 0.055, 0.0), (-0.03, 0.062, 0.028))], 2), 0.0045, 6)
    line = smooth_line([hook @ Vector(p) for p in ((-0.022, 0.095, 0.0), (-0.022, 0.075, 0.026), (-0.022, 0.03, 0.034), (-0.022, -0.05, 0.034), (-0.022, -0.098, 0.024), (-0.022, -0.115, 0.0))], 3)
    rod(black, line, lambda t: 0.0125 + 0.004 * abs(2 * t - 1) ** 3, 10)
    for z, tip in ((0.098, 0.35), (-0.118, -0.35)):
        ear = hook @ Matrix.Translation((-0.022, z, -0.002)) @ Matrix.Rotation(math.pi + tip, 4, "X")
        shapes.lathe(black, [(0.0, -0.022), (0.015, -0.02), (0.024, -0.008), (0.0285, 0.006), (0.029, 0.014), (0.026, 0.018), (0.0, 0.015)], ear, 20)
    cord = [hook @ Vector(p) for p in ((-0.022, -0.135, 0.0), (-0.03, -0.24, 0.01), (-0.01, -0.36, 0.03), (0.05, -0.4, 0.05), (0.09, -0.35, 0.05), (0.1, -0.27, 0.045))]
    rod(black, smooth_line(cord, 5), 0.0048, 6)

    # The shelf, and the directory chained to it.
    plank(wood, (-0.36, y - 0.13, 0.93), (0.36, y - 0.13, 0.93), 0.26, 0.026, (0, 0, 1), 985, 0.008, back=0.4)
    for x in (-0.27, 0.27):
        plank(wood, (x, y - 0.01, 0.86), (x, y - 0.21, 0.905), 0.022, 0.04, (0, 0, 1), 986 + round(x * 4), 0.004)
    book = Matrix.Translation((0.2, y - 0.145, 0.944)) @ Matrix.Rotation(-0.24, 4, "Z")
    letters = mats["lettering"]
    letters.design("directory", 0.19, 0.25, [("CITY", "Teko", 0.05, 0, 0.07, 0), ("DIRECTORY", "Teko", 0.05, 0, 0.025, 0), ("1946", "Teko", 0.045, 0, -0.06, 1)], [(-0.08, 0.08, -0.012, -0.007, 1)])
    cover, pages = bmesh.new(), bmesh.new()
    shapes.block(pages, (0, 0, 0.022), (0.186, 0.236, 0.036), 0.004, book, 1)
    rows = [[book @ Vector((x, sy * 0.122, z)) for x, z in ((0.097, 0.042), (0.03, 0.0435), (-0.09, 0.0425), (-0.099, 0.037), (-0.1015, 0.022), (-0.099, 0.006), (-0.09, 0.001))] for sy in (-1, 1)]
    sheet(cover, rows, flip=True)
    letters.place(cover, "directory", book @ Vector((0, 0, 0.043)), book.to_3x3() @ Vector((1, 0, 0)), book.to_3x3() @ Vector((0, 1, 0)), (0, 0, 1))
    rod(steel, smooth_line([book @ Vector((-0.09, 0.12, 0.03)), book @ Vector((-0.12, 0.15, 0.01)), Vector((-0.02, y - 0.03, 0.9)), Vector((0.02, y - 0.01, 0.95))], 3), 0.0025, 5)
    # The card that says how, and cards that cabmen left.
    letters.design("howto", 0.15, 0.2, [("LIFT RECEIVER", "Teko", 0.028, 0, 0.055, 0), ("DEPOSIT 5¢", "Teko", 0.036, 0, 0.018, 1), ("WAIT FOR TONE", "Teko", 0.028, 0, -0.02, 0), ("THEN DIAL", "Teko", 0.028, 0, -0.05, 0)], [(-0.066, 0.066, 0.083, 0.087, 1), (-0.066, 0.066, -0.087, -0.083, 1)])
    letters.design("taxi", 0.11, 0.07, [("CABS", "Teko", 0.04, 0, 0.012, 1), ("ANY HOUR", "Teko", 0.026, 0, -0.018, 0)])
    for name, x, z, w, h, tilt in (("howto", 0.29, 1.62, 0.15, 0.2, 0.01), ("taxi", 0.3, 1.42, 0.11, 0.07, -0.09), ("taxi", -0.31, 1.32, 0.11, 0.07, 0.13)):
        at = Matrix.Translation((x, y - 0.003, z)) @ Matrix.Rotation(tilt, 4, "Y")
        since = so_far(cover)
        sheet(cover, [[at @ Vector((sx * w / 2, 0, sz * h / 2)) for sx in (-1, 1)] for sz in (-1, 1)])
        letters.place(cover, name, at.translation, at.to_3x3() @ Vector((1, 0, 0)), at.to_3x3() @ Vector((0, 0, 1)), (0, -1, 0), list(cover.faces)[since[1] :])
    prop.add("PhoneBoard", wood, mats["booth_varnish"])
    prop.add("Phone", black, mats["phone_black"], 45)
    prop.add("PhoneSteel", steel, mats["chrome_thin"], 45)
    prop.add("PhoneHoles", holes, mats["soot"])
    prop.add("Pages", pages, mats["newsprint"])
    prop.add("Papers", cover, mats["price_card"], closed=False)
    floor = bmesh.new()
    sheet(floor, [[Vector((px, py, 0.124)) for px in (-0.46, 0.46)] for py in (-0.46, 0.46)])
    prop.add("Floor", floor, mats["tread"], closed=False, texels=0.6)


def booth(at, turn, mats):
    prop = Prop("Booth", at, turn)
    wood, glass = _shell(prop, mats)
    _top(prop, mats, wood)
    prop.add("Joinery", wood, mats["booth_paint"])
    _payphone(prop, mats)
    prop.live("Glass_Booth", glass, mats["window"], "Glass")
    # Its back is to a wall.
    ring = [Vector((r * math.cos(a), r * math.sin(a), z)) for z in (0.95, 1.7, 3.0) for r in (1.2, 2.0, 4.0) for a in np.linspace(-math.pi - 0.45, 0.45, 17)]
    return prop.finish(ring)
