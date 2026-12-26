"""The train stopped on the viaduct: two riveted cars, lit inside, with late passengers.

The street looks up into it, so what shows through the windows is mostly ceiling:
lamps, straps on their rails, advertising cards, and the heads of those who stand.
"""

import math
import random

import bpy
import ironwork as I
import materials as M
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from nodes import Tree, rgba
from railway import RAIL, Y, light

CARS = (-6.4, 1.2)
HALF = 3.6  # half a car's length
SIDE = 1.3  # half its width
SILL, FLOOR, BELT = 0.68, 0.95, 1.42
GLASS_LOW, GLASS_HIGH = 1.52, 2.42
EAVE = 2.8
WINDOWS = (-2.0, -1.2, -0.4, 0.4, 1.2, 2.0)
PANE = 0.31  # half a window's width
DOORS = (-2.95, 2.95)
DOOR = 0.38
LAMPS = (-2.3, 0.0, 2.3)


def _wall(bm, xs, zs, holes, thick, place):
    """A sheet with openings. `place` takes (along, depth, up); `holes` are cells of the grid that xs and zs cut."""
    layer = I.layout(bm)
    verts = {}

    def vert(i, j, back):
        key = (i, j, back)
        if key not in verts:
            verts[key] = bm.verts.new(place(xs[i], thick * back, zs[j]))
        return verts[key]

    def face(corners, uvs):
        made = bm.faces.new([vert(*c) for c in corners])
        for loop, uv in zip(made.loops, uvs):
            loop[layer].uv = uv

    solid = {(i, j) for i in range(len(xs) - 1) for j in range(len(zs) - 1)} - set(holes)
    for i, j in solid:
        ring = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
        for back in (0, 1):
            corners = ring if not back else ring[::-1]
            face([(a, b, back) for a, b in corners], [(xs[a] + 40 * back, zs[b]) for a, b in corners])
        for (a, b), (c, d), beside in (((i, j), (i + 1, j), (i, j - 1)), ((i + 1, j), (i + 1, j + 1), (i + 1, j)), ((i + 1, j + 1), (i, j + 1), (i, j + 1)), ((i, j + 1), (i, j), (i - 1, j))):
            if beside not in solid:
                long = abs(xs[a] - xs[c]) + abs(zs[b] - zs[d])
                face([(c, d, 0), (a, b, 0), (a, b, 1), (c, d, 1)], [(80 + 3 * a, b * 5 + long), (80 + 3 * a, b * 5), (80 + 3 * a + thick, b * 5), (80 + 3 * a + thick, b * 5 + long)])


def _cuts(spans, low, high):
    """Grid lines through each span's ends, and which columns are open."""
    lines = sorted({low, high, *(v for span in spans for v in span)})
    return lines, [i for i, (a, b) in enumerate(zip(lines, lines[1:])) if any(s <= a and b <= e for s, e in spans)]


def _side(yard, panes, cx, s, rnd):
    """One side of a car: riveted plate below the belt rail, windows above it, and two pairs of doors."""
    body, band, heads, trim = yard("body"), yard("band"), yard("body", 80), yard("trim", 60)

    def at(x, depth, z):
        return Vector((cx + x, Y + s * (SIDE - depth), RAIL + z))

    turn = Matrix.Translation((cx, Y, RAIL)) @ Matrix.Rotation(0 if s < 0 else math.pi, 4, "Z")
    out = Vector((0, s, 0))
    end = HALF - 0.22
    doors = [(x - DOOR, x + DOOR) for x in DOORS]
    lines, open_ = _cuts(doors, -end, end)
    _wall(body, lines, [SILL, FLOOR, BELT], {(i, 1) for i in open_}, 0.06, at)
    lines, _ = _cuts(doors + [(x - PANE, x + PANE) for x in WINDOWS], -end, end)
    glazed = [i for i, a in enumerate(lines[:-1]) if any(abs(a - (x - PANE)) < 1e-6 for x in WINDOWS)]
    doorway = [i for i, a in enumerate(lines[:-1]) if any(abs(a - (x - DOOR)) < 1e-6 for x in DOORS)]
    _wall(band, lines, [BELT, GLASS_LOW, GLASS_HIGH, 2.5, EAVE], {(i, 1) for i in glazed} | {(i, j) for i in doorway for j in (0, 1, 2)}, 0.06, at)

    # Rails along the side: the sill's angle, the belt, a ledge under the windows, and the gutter.
    spans = [(-end, DOORS[0] - DOOR), (DOORS[0] + DOOR, DOORS[1] - DOOR), (DOORS[1] + DOOR, end)]
    I.bar(body, I.channel(0.17, 0.05, 0.012), at(-end, -0.012, 0.77), at(end, -0.012, 0.77), (0, 0, s))
    for a, b in spans:
        belt = [(-0.032, 0.0), (0.032, 0.0), (0.032, 0.014), (0.018, 0.03), (-0.018, 0.03), (-0.032, 0.014)]
        I.bar(body, belt, at(a, 0.0, BELT), at(b, 0.0, BELT), (0, 0, -s))
        I.bar(band, [(-0.012, 0), (0.012, 0), (0.012, 0.03), (0.0, 0.038), (-0.012, 0.034)], at(a, 0.0, GLASS_LOW - 0.03), at(b, 0.0, GLASS_LOW - 0.03), (0, 0, -s))
        for z in (0.9, 1.35) if s < 0 else ():  # too small to see from the quay, behind
            I.rivets(heads, I.between(at(a, 0, z), at(b, 0, z), 0.105, 0.04), out, 0.0105)
    for z in (2.5, 2.74):
        I.bar(band, I.flat(0.035, 0.016), at(-end, -0.006, z), at(end, -0.006, z), Vector((0, 0, 1)))
    I.rivets(yard("band", 80), [] if s > 0 else I.between(at(-end, 0, 2.7), at(end, 0, 2.7), 0.13, 0.05), out, 0.0095)
    seams = [-2.4, -1.6, -0.8, 0.0, 0.8, 1.6, 2.4]
    for x in seams:
        I.bar(body, I.flat(0.07, 0.012), at(x, -0.004, FLOOR - 0.02), at(x, -0.004, BELT - 0.03), Vector((1, 0, 0)))
        I.bar(band, I.timber(0.075, 0.03, 0.009), at(x, -0.006, GLASS_LOW - 0.02), at(x, -0.006, 2.49), Vector((1, 0, 0)))
        I.rivets(heads, [] if s > 0 else I.between(at(x, -0.01, FLOOR + 0.05), at(x, -0.01, BELT - 0.1), 0.09), out, 0.0095)

    for i, x in enumerate(WINDOWS):
        middle = turn @ Matrix.Translation((s * -x, -SIDE, (GLASS_LOW + GLASS_HIGH) / 2))
        tall = (GLASS_HIGH - GLASS_LOW) / 2
        I.window(trim, PANE - 0.035, tall - 0.035, 0.06, [(0.0, -0.05), (0.0, 0.002), (0.008, 0.011), (0.032, 0.011), (0.04, 0.0)], middle)
        # Two sashes, one behind the other: some are let down for air.
        down = rnd.choice((0.0, 0.0, 0.0, 0.16, 0.3))
        for low, high, depth in ((-tall + 0.03, 0.03, 0.028), (-0.02 - down, tall - 0.02 - down, 0.045)):
            for z in (low, high - 0.03):
                I.bar(trim, I.flat(0.036, 0.018), middle @ Vector((-PANE + 0.03, depth, z + 0.015)), middle @ Vector((PANE - 0.03, depth, z + 0.015)), Vector((0, 0, 1)))
            for side in (-1, 1):
                I.bar(trim, I.flat(0.03, 0.018), middle @ Vector((side * (PANE - 0.035), depth, low)), middle @ Vector((side * (PANE - 0.035), depth, high)), Vector((1, 0, 0)))
        panes.append([middle @ Vector((px, 0.02, pz)) for px, pz in ((-PANE + 0.03, -tall + 0.03), (PANE - 0.03, -tall + 0.03), (PANE - 0.03, tall - 0.03), (-PANE + 0.03, tall - 0.03))])
        # A roller blind, drawn as far as whoever sat there wanted.
        drawn = rnd.choice((0.06, 0.06, 0.14, 0.3, 0.5, 0.06))
        if drawn > 0.1:
            I.bar(yard("blind"), I.flat(2 * PANE + 0.02, 0.006), middle @ Vector((0, 0.09, tall)), middle @ Vector((0, 0.085, tall - drawn)), Vector((1, 0, 0)))
            I.pipe(trim, [middle @ Vector((k * PANE, 0.085, tall - drawn)) for k in (-1, 1)], 0.011, 6)

    for x in DOORS:
        # Paired leaves set back in the doorway, each with a tall window.
        for side in (-1, 1):
            a, b = sorted((x + side * 0.004, x + side * DOOR))
            grid = [a, a + 0.075, b - 0.075, b]
            _wall(yard("door"), grid, [FLOOR, 1.5, 2.36, 2.5], {(1, 1)}, 0.035, lambda px, depth, z: at(px, depth + 0.045, z))
            middle = turn @ Matrix.Translation((s * -(a + b) / 2, -SIDE, 1.93))
            half = (b - a) / 2 - 0.075
            I.window(trim, half - 0.012, 0.42, 0.05, [(0.0, -0.075), (0.0, -0.04), (0.006, -0.034), (0.02, -0.034), (0.026, -0.044)], middle)
            panes.append([middle @ Vector((px, 0.062, pz)) for px, pz in ((-half, -0.43), (half, -0.43), (half, 0.43), (-half, 0.43))])
            shapes.skin(yard("door"), [[middle @ Vector((px, -y, pz - 0.71)) for px, pz, _ in shapes.round_rect(hx, hz, 0.02, 0, 3)] for hx, hz, y in ((half - 0.005, 0.18, -0.047), (half - 0.005, 0.18, -0.038), (half - 0.02, 0.165, -0.034))])
            I.pipe(trim, [at(x + side * 0.05, 0.045 + dz, z) for dz, z in ((0.0, 1.44), (-0.03, 1.45), (-0.03, 1.56), (0.0, 1.57))], 0.007, 6)
        for side in (-1, 1):  # grab irons, and the post trim they stand on
            I.bar(trim, I.timber(0.045, 0.03, 0.008), at(x + side * (DOOR + 0.02), -0.004, FLOOR), at(x + side * (DOOR + 0.02), -0.004, 2.5), Vector((1, 0, 0)))
            gx = x + side * (DOOR + 0.085)
            I.pipe(yard("nickel", 70), [at(gx, d, z) for d, z in ((0.0, 1.05), (-0.05, 1.06), (-0.055, 1.1), (-0.055, 1.62), (-0.05, 1.66), (0.0, 1.67))], 0.011, 7)
        I.bar(yard("iron"), I.flat(0.26, 0.03), at(x - DOOR - 0.05, -0.08, FLOOR - 0.05), at(x + DOOR + 0.05, -0.08, FLOOR - 0.05), Vector((0, 1, 0)))


def _end(yard, panes, cx, s):
    """An end wall with a gangway door between two windows, and rounded corners into the sides."""
    band, body, trim = yard("band"), yard("body"), yard("trim", 60)
    edge = SIDE - 0.22

    def at(y, depth, z):
        return Vector((cx + s * (HALF - depth), Y + y, RAIL + z))

    ys = [-edge, -0.96, -0.48, -0.34, 0.34, 0.48, 0.96, edge]
    _wall(body, ys, [SILL, FLOOR, BELT], {(3, 1)}, 0.06, at)
    _wall(band, ys, [BELT, GLASS_LOW, GLASS_HIGH, 2.5, EAVE + 0.12], {(1, 1), (5, 1), (3, 0), (3, 1), (3, 2)}, 0.06, at)
    _wall(yard("door"), [-0.34, -0.2, 0.2, 0.34], [FLOOR, 1.5, 2.36, 2.5], {(1, 1)}, 0.035, lambda y, depth, z: at(y, depth + 0.045, z))
    turn = Matrix.Translation((cx, Y, RAIL)) @ Matrix.Rotation(s * math.pi / 2, 4, "Z")
    for y, half, low, high, back in ((-0.72, 0.24, GLASS_LOW, GLASS_HIGH, 0.0), (0.72, 0.24, GLASS_LOW, GLASS_HIGH, 0.0), (0.0, 0.2, 1.5, 2.36, 0.04)):
        middle = turn @ Matrix.Translation((y, -HALF + back, (low + high) / 2))
        tall = (high - low) / 2
        I.window(trim, half - 0.03, tall - 0.03, 0.05, [(0.0, -0.05), (0.0, 0.002), (0.008, 0.01), (0.026, 0.01), (0.034, 0.0)], middle)
        panes.append([middle @ Vector((px, 0.02, pz)) for px, pz in ((-half, -tall), (half, -tall), (half, tall), (-half, tall))])
    for side in (-1, 1):
        for bm, low, high in ((body, SILL, BELT), (band, BELT, EAVE)):
            rings = []
            for r in (0.22, 0.16):
                rings.append([Vector((cx + s * (HALF - 0.22 + r * math.cos(a)), Y + side * (SIDE - 0.22 + r * math.sin(a)), 0)) for a in (math.pi / 2 * k / 6 for k in range(7))])
            ring = rings[0] + rings[1][::-1]
            shapes.skin(bm, [[p + Vector((0, 0, RAIL + z)) for p in ring] for z in (low, high)])
        for z, r in ((BELT, 0.026), (0.77, 0.02)):  # the side's rails carry on around
            I.strap(body, [Vector((cx + s * (HALF - 0.22 + (0.22 + r / 2) * math.cos(a)), Y + side * (SIDE - 0.22 + (0.22 + r / 2) * math.sin(a)), RAIL + z)) for a in (math.pi / 2 * k / 6 for k in range(7))], r, 0.05 if r < 0.025 else 0.06, (0, 0, 1))
    I.bar(body, I.timber(0.05, 0.03, 0.01), at(-edge, -0.008, BELT), at(-0.36, -0.008, BELT), Vector((0, 0, 1)))
    I.bar(body, I.timber(0.05, 0.03, 0.01), at(0.36, -0.008, BELT), at(edge, -0.008, BELT), Vector((0, 0, 1)))
    for y in (-0.42, 0.42):
        I.pipe(yard("nickel", 70), [at(y, d, z) for d, z in ((0.0, 1.05), (-0.05, 1.07), (-0.05, 1.75), (0.0, 1.77))], 0.011, 7)
    # The coupler, under a buffer beam.
    iron = yard("iron")
    shapes.block(iron, at(0, 0.02, 0.62), (0.16, 1.5, 0.2), 0.02, None, 1)
    I.bar(iron, I.timber(0.13, 0.11, 0.02), at(0, 0.1, 0.5), at(0, -0.14, 0.5), Vector((0, 1, 0)))
    shapes.block(iron, at(0.03, -0.17, 0.5), (0.09, 0.2, 0.2), 0.03, None, 2)
    for y in (-0.3, 0.34):
        I.pipe(yard("cable", 70), [at(y, 0.0, 0.66), at(y, -0.08, 0.6), at(y * 0.9, -0.12, 0.42), at(y * 0.8, -0.18, 0.36)], 0.02, 7)


def _roof(yard, cx):
    """A canvas roof in two decks: the raised one has lights along its sides, and dips at the car's ends."""
    lower = [(1.4, 0.0), (1.41, 0.045), (1.37, 0.11), (1.22, 0.21), (0.95, 0.285), (0.7, 0.32)]
    upper = [(0.66, 0.325), (0.64, 0.5), (0.71, 0.52), (0.7, 0.55), (0.5, 0.6), (0.25, 0.63)]
    rings = []
    steps = [0.0, 0.02, 0.08, 0.2, 0.36, 0.55, 0.75, 0.95, 1.1]
    along = [-(HALF + 0.12) + d for d in steps] + [0.0] + [HALF + 0.12 - d for d in reversed(steps)]
    for x in along:
        t = min(1.0, (HALF + 0.12 - abs(x)) / 1.1)
        rise = math.sin(t * math.pi / 2) ** 0.8  # the raised deck swells from the end
        crown = 0.35 + 0.65 * min(1.0, math.sqrt(max(0.0, t * 4 - t * t * 4)) if t < 0.5 else 1.0)
        profile = [(y, z * crown) for y, z in lower] + [(y, 0.32 * crown + (z - 0.32) * rise) for y, z in upper]
        half = [(cx + x, Y + y, RAIL + EAVE + z) for y, z in profile]
        soffit = [(cx + x, Y + y, RAIL + EAVE + z * crown) for y, z in ((-1.24, 0.0), (-1.18, 0.07), (-0.8, 0.13), (0.0, 0.155), (0.8, 0.13), (1.18, 0.07), (1.24, 0.0))]
        rings.append(half + [(px, 2 * Y - py, pz) for px, py, pz in reversed(half)] + soffit)
    shapes.skin(yard("roof"), rings)
    for s in (-1, 1):
        for k in range(8):  # deck lights
            x = cx - 2.1 + k * 0.6
            I.bar(yard("decklight"), I.flat(0.09, 0.01), (x - 0.2, Y + s * 0.652, RAIL + EAVE + 0.415), (x + 0.2, Y + s * 0.652, RAIL + EAVE + 0.415), Vector((0, -s * 0.02, 0.15)))
        for x in (-2.7, -0.9, 0.9, 2.7):  # ventilators on the lower deck
            at = Matrix.Translation((cx + x, Y + s * 0.98, RAIL + EAVE + 0.27))
            shapes.lathe(yard("iron", 60), [(0.05, -0.03), (0.05, 0.06), (0.1, 0.065), (0.115, 0.085), (0.1, 0.11), (0.04, 0.13), (0.0, 0.135)], at, 12)
        I.bar(yard("band"), I.flat(0.05, 0.02), (cx - HALF - 0.08, Y + s * 1.405, RAIL + EAVE + 0.01), (cx + HALF + 0.08, Y + s * 1.405, RAIL + EAVE + 0.01), Vector((0, 0, 1)))


def _truck(yard, cx):
    """Four wheels in a riveted side frame, on coil springs."""
    iron, steel = yard("iron"), yard("tread", 60)
    for dx in (-0.72, 0.72):
        for s in (-1, 1):
            wheel = Matrix.Translation((cx + dx, Y + s * 0.72, RAIL + 0.35)) @ Matrix.Rotation(-s * math.pi / 2, 4, "X")
            shapes.lathe(steel, [(0.385, -0.05), (0.385, -0.03), (0.35, -0.022), (0.348, 0.05), (0.3, 0.035), (0.12, 0.015), (0.1, 0.07), (0.0, 0.07)], wheel, 22)
            shapes.block(iron, (cx + dx, Y + s * 0.98, RAIL + 0.36), (0.2, 0.2, 0.22), 0.03, None, 2)
            shapes.block(iron, (cx + dx, Y + s * 1.09, RAIL + 0.37), (0.15, 0.03, 0.16), 0.012, None, 1)
        I.pipe(iron, [(cx + dx, Y - 0.7, RAIL + 0.35), (cx + dx, Y + 0.7, RAIL + 0.35)], 0.055, 8)
    for s in (-1, 1):
        y = Y + s * 0.98
        for top, thick in (([(-1.0, 0.5), (-0.6, 0.5), (-0.32, 0.6), (0.32, 0.6), (0.6, 0.5), (1.0, 0.5)], 0.035), ([(-0.95, 0.24), (-0.55, 0.24), (-0.3, 0.16), (0.3, 0.16), (0.55, 0.24), (0.95, 0.24)], 0.03)):
            I.strap(iron, [(cx + x, y, RAIL + z) for x, z in top], 0.11, thick, (0, 0, 1))
        for x in (-0.32, 0.32):
            I.bar(iron, I.flat(0.05, 0.05), (cx + x, y, RAIL + 0.17), (cx + x, y, RAIL + 0.6), Vector((1, 0, 0)))
        for x in (-0.16, 0.0, 0.16):  # springs
            line = [(cx + x + 0.052 * math.cos(a), y + 0.052 * math.sin(a), RAIL + 0.2 + 0.34 * a / (6 * math.pi)) for a in (math.pi / 4 * k for k in range(25))]
            I.pipe(iron, line, 0.015, 4)
        shapes.block(iron, (cx, y, RAIL + 0.56), (0.5, 0.16, 0.05), 0.01, None, 1)
    shapes.block(iron, (cx, Y, RAIL + 0.55), (0.35, 1.9, 0.16), 0.02, None, 1)


def _under(yard, cx):
    """What hangs under the floor between the trucks: tanks, boxes, and a resistor's ribs."""
    iron = yard("iron")
    shapes.block(iron, (cx, Y, RAIL + SILL + 0.02), (2 * HALF - 0.1, 2 * SIDE - 0.1, 0.05), 0.01, None, 1)
    for s in (-1, 1):
        shapes.lathe(iron, [(0.0, -0.5), (0.08, -0.485), (0.13, -0.44), (0.13, 0.44), (0.08, 0.485), (0.0, 0.5)], Matrix.Translation((cx - 0.55, Y + s * 0.95, RAIL + 0.5)) @ Matrix.Rotation(math.pi / 2, 4, "Y"), 14)
        shapes.block(iron, (cx + 0.55, Y + s * 0.98, RAIL + 0.46), (0.62, 0.32, 0.36), 0.025, None, 1)
        for k in range(7):
            shapes.block(iron, (cx + 0.31 + k * 0.08, Y + s * 1.145, RAIL + 0.46), (0.018, 0.025, 0.3), 0.004, None, 1)


def _person(yard, at, face, seated, rnd):
    """Someone in a hat and coat, seen mostly from below and behind."""
    coat, skin, hat = yard(rnd.choice(("coat", "coat", "coat_tan")), 70), yard("skin", 80), yard("hat", 70)
    lean = Matrix.Rotation(rnd.uniform(-0.06, 0.06), 4, "X") @ Matrix.Rotation(rnd.uniform(-0.05, 0.05), 4, "Y")
    size = rnd.uniform(0.95, 1.05)
    body = Matrix.Translation(at) @ Matrix.Rotation(face, 4, "Z") @ lean @ Matrix.Scale(size, 4)
    drop = 0.42 if seated else 0.0
    outline = [(0.2, 0.15, 0.42), (0.22, 0.16, 0.7), (0.2, 0.14, 0.98), (0.225, 0.145, 1.2), (0.235, 0.13, 1.33), (0.2, 0.11, 1.41), (0.1, 0.085, 1.46), (0.065, 0.07, 1.5)]
    shapes.skin(coat, [[body @ Vector((rx * math.cos(a), ry * math.sin(a), z - drop)) for a in (2 * math.pi * k / 12 for k in range(12))] for rx, ry, z in outline])
    # The collar stands up against the rain.
    shapes.skin(coat, [[body @ Vector((r * math.cos(a), r * 0.9 * math.sin(a) + 0.01, z - drop + (0.015 * math.sin(a)))) for a in (2 * math.pi * k / 12 for k in range(12))] for r, z in ((0.1, 1.42), (0.105, 1.5), (0.092, 1.5), (0.085, 1.43))], closed=True)
    head = body @ Matrix.Translation((0, -0.015, 1.62 - drop)) @ Matrix.Rotation(rnd.uniform(-0.5, 0.5), 4, "Z") @ Matrix.Rotation(rnd.uniform(-0.05, 0.3), 4, "X")
    shapes.skin(skin, [[head @ Vector((r * 0.078 * math.cos(a), r * 0.098 * math.sin(a) - (0.012 if z < 0 else 0), z)) for a in (2 * math.pi * k / 10 for k in range(10))] for r, z in ((0.55, -0.16), (0.62, -0.12), (0.86, -0.08), (0.98, -0.02), (1.0, 0.04), (0.85, 0.1))])
    if rnd.random() < 0.72:  # a fedora, dented and turned down in front
        shape = [(1.0, 0.045), (1.02, 0.05), (0.62, 0.062), (0.6, 0.075), (0.585, 0.14), (0.5, 0.17), (0.25, 0.155), (0.02, 0.15)]
    else:  # a close felt hat
        shape = [(0.68, 0.0), (0.7, 0.02), (0.63, 0.06), (0.58, 0.11), (0.42, 0.155), (0.2, 0.17), (0.02, 0.172)]
    shapes.skin(hat, [[head @ Vector((r * 0.15 * math.cos(a), r * 0.178 * math.sin(a), z + (0.012 * abs(math.cos(a)) if r > 0.9 else 0) + (0.015 * math.sin(a) if r > 0.9 else 0))) for a in (2 * math.pi * k / 14 for k in range(14))] for r, z in shape])
    if not seated:  # an arm up to the rail
        shoulder = body @ Vector((0.2, 0, 1.33))
        I.pipe(coat, [shoulder, body @ Vector((0.33, -0.11, 1.43)), body @ Vector((0.27, -0.15, 1.64))], lambda t: 0.062 - 0.022 * t, 8)
        shapes.block(skin, body @ Vector((0.268, -0.15, 1.67)), (0.07, 0.07, 0.09), 0.02, None, 1)
    else:
        for side in (-1, 1):
            I.pipe(coat, [body @ Vector((side * 0.11, 0.0, 0.1)), body @ Vector((side * 0.12, -0.4, 0.12))], 0.085, 8)
            I.pipe(coat, [body @ Vector((side * 0.225, 0.0, 0.88)), body @ Vector((side * 0.25, -0.08, 0.58)), body @ Vector((side * 0.1, -0.3, 0.42))], lambda t: 0.062 - 0.015 * t, 8)


def _inside(yard, cx, rnd):
    """The saloon: a ribbed ceiling, lamps, straps, cards over the windows, benches, and people."""
    ceiling, brass = yard("ceiling"), yard("brass", 70)
    long = HALF - 0.08
    arch = [(1.235, 2.5), (1.23, 2.6), (1.12, 2.74), (0.85, 2.84), (0.45, 2.9), (0.0, 2.92)]
    half = [(Y + y, RAIL + z) for y, z in arch]
    inner = half + [(2 * Y - y, z) for y, z in reversed(half[:-1])]
    ring = inner + [(y, z + 0.02) for y, z in reversed(inner)]
    shapes.skin(ceiling, [[(cx + x, y, z) for y, z in ring] for x in (-long, 0, long)])
    for x in [-3.2 + k * 0.8 for k in range(9)]:
        ribs = [Vector((cx + x, y + (0.012 if y < Y else -0.012 if y > Y else 0), z - 0.012)) for y, z in inner]
        shapes.skin(ceiling, [[p + Vector((dx, 0, dz)) for dx, dz in ((-0.025, 0), (-0.015, -0.022), (0.015, -0.022), (0.025, 0))] for p in ribs])
    shapes.block(yard("floor"), (cx, Y, RAIL + FLOOR - 0.04), (2 * long, 2.44, 0.06), 0.005, None, 1)
    for s in (-1, 1):
        # Cards above the windows, tipped toward the seats.
        for k in range(7):
            x = -2.45 + k * 0.7
            card = yard(rnd.choice(("card_a", "card_b", "card_c")))
            I.bar(card, I.flat(0.17, 0.006), (cx + x, Y + s * 1.2, RAIL + 2.6), (cx + x + 0.62, Y + s * 1.2, RAIL + 2.6), Vector((0, -s * 0.09, 0.17)))
        # The rail and its straps.
        rail = [(cx - 2.4, Y + s * 0.62, RAIL + 2.62), (cx, Y + s * 0.62, RAIL + 2.62), (cx + 2.4, Y + s * 0.62, RAIL + 2.62)]
        I.pipe(brass, rail, 0.016, 8)
        for x in (-2.2, -0.75, 0.75, 2.2):
            I.pipe(brass, [(cx + x, Y + s * 0.62, RAIL + 2.62), (cx + x, Y + s * 0.62, RAIL + 2.86)], 0.011, 6)
        for k in range(10):
            x = cx - 2.1 + k * 0.46
            swing = rnd.uniform(-0.03, 0.03)
            I.bar(yard("strap"), I.flat(0.03, 0.006), (x, Y + s * 0.62, RAIL + 2.6), (x + swing, Y + s * 0.62, RAIL + 2.41), Vector((1, 0, 0)))
            grip = [Vector((x + swing + 0.05 * math.sin(a), Y + s * 0.62, RAIL + 2.36 + 0.05 * math.cos(a))) for a in (2 * math.pi * j / 9 for j in range(9))]
            middle = sum(grip, Vector()) / 9
            shapes.skin(yard("strap", 70), [[middle + (p - middle) * r + Vector((0, w, 0)) for r, w in ((1.14, 0), (1, 0.008), (0.86, 0), (1, -0.008))] for p in grip], closed=True)
        # A long bench of cane under the windows.
        for a, b in ((-2.45, 2.45),):
            I.bar(yard("cane"), I.timber(0.42, 0.12, 0.03), (cx + a, Y + s * 0.98, RAIL + 1.36), (cx + b, Y + s * 0.98, RAIL + 1.36), Vector((0, 1, 0)))
            I.bar(yard("cane"), I.timber(0.44, 0.08, 0.025), (cx + a, Y + s * 1.17, RAIL + 1.6), (cx + b, Y + s * 1.17, RAIL + 1.6), Vector((0, s * 0.12, 1)))
    for x in (-2.45, 2.45):
        for s in (-1, 1):
            I.pipe(brass, [(cx + x, Y + s * 0.7, RAIL + FLOOR), (cx + x, Y + s * 0.7, RAIL + 1.8), (cx + x, Y + s * 0.7, RAIL + 2.88)], 0.018, 8)
    for x in LAMPS:
        at = Matrix.Translation((cx + x, Y, RAIL + 2.9))
        shapes.lathe(brass, [(0.0, 0.0), (0.085, 0.0), (0.085, -0.02), (0.05, -0.035), (0.045, -0.055), (0.0, -0.056)], at, 14)
        shapes.lathe(yard("globe", 80), [(0.03, -0.05), (0.065, -0.075), (0.085, -0.115), (0.075, -0.155), (0.045, -0.185), (0.0, -0.195)], at, 14)
    # Seats along the near side turn their backs to the street.
    for s, share in ((-1, 0.55), (1, 0.45)):
        for k in range(7):
            if rnd.random() < share:
                _person(yard, (cx - 2.1 + k * 0.7 + rnd.uniform(-0.06, 0.06), Y + s * 0.95, RAIL + 1.03), 0 if s > 0 else math.pi, True, rnd)
    for x, y in rnd.sample([(-1.9, -0.45), (-1.0, 0.4), (-0.3, -0.4), (0.7, -0.45), (1.5, 0.35), (2.75, -0.2), (-2.8, 0.1)], 4):
        _person(yard, (cx + x, Y + y, RAIL + FLOOR), (0 if y < 0 else math.pi) + rnd.uniform(-0.5, 0.5), False, rnd)


def _signs(text_mesh, cx, s):
    """Lettering along the side, and the board that says where the car goes."""
    made = []
    for words, font, size, x, z, material in (("HARBOR ELEVATED", "Teko", 0.21, 0.0, 2.605, "ink"), ("THEATRE ROW", "Teko", 0.1, -2.0, 1.205, "board"), ("CANAL ST", "Teko", 0.1, -2.0, 1.11, "board"), ("41" if cx < 0 else "42", "Teko", 0.2, 2.2, 1.15, "gilt")):
        word = text_mesh(words, font, size, extrude=0.0)
        word.data.transform(Matrix.Translation((cx - s * x, Y + s * (SIDE + (0.0135 if material == "board" else 0.003)), RAIL + z)) @ Matrix.Rotation(0 if s < 0 else math.pi, 4, "Z") @ word.matrix_world.to_3x3().to_4x4())
        word.rotation_euler = (0, 0, 0)
        made.append((word, material))
    return made


def make_materials():
    mats = {
        "body": I.paint("TrainBody", "#a04c36", size=0.45, worn=0.38, rust=0.55, dirt=0.6, rough=0.26, primer="#5c4a3c"),
        "band": I.paint("TrainBand", "#cbb888", size=0.45, worn=0.36, rust=0.6, dirt=0.65, rough=0.28, primer="#6a3a26"),
        "door": I.paint("TrainDoor", "#94452f", size=0.4, worn=0.36, rust=0.5, dirt=0.55, rough=0.26, primer="#5c4a3c"),
        "trim": I.paint("TrainTrim", "#8a6f4a", size=0.3, worn=0.4, rust=0.4, dirt=0.4, rough=0.24, primer="#7a5a38"),
        "roof": I.paint("TrainRoof", "#7a7468", size=0.7, worn=0.2, rust=0.4, dirt=0.8, rough=0.5),
        "iron": I.paint("TrainIron", "#5d574d", size=0.35, worn=0.6, rust=0.8, dirt=0.8, rough=0.45),
        "tread": M.grimy("TrainTread", "#6b5a4a", 0.35, scale=9.0, dirt="#2a1a10"),
        "nickel": M.simple("TrainNickel", "#9a8f7c", 0.25),
        "cable": M.simple("TrainCable", "#15130f", 0.55),
        "blind": M.simple("TrainBlind", "#9a7f4c", 0.8, 0.0, "#d08a3c", 0.22),
        "ceiling": M.grimy("TrainCeiling", "#d8c79c", 0.45, scale=3.5, dirt="#8a7048"),
        "floor": M.grimy("TrainFloor", "#3a2a1c", 0.6),
        "cane": M.grimy("TrainCane", "#a07838", 0.6, scale=14.0, dirt="#54391a"),
        "brass": M.simple("TrainBrass", "#b8904a", 0.3),
        "strap": M.simple("TrainStrap", "#c9b48a", 0.5),
        "globe": M.simple("TrainGlobe", "#fff0d0", 0.3, 0.0, "#ffd08a", 3.2),
        "decklight": M.simple("TrainDeckLight", "#6a4a20", 0.2, 0.0, "#ff9a40", 0.7),
        "coat": M.grimy("TrainCoat", "#2c2621", 0.85, scale=1.4, dirt="#14110f"),
        "coat_tan": M.grimy("TrainCoatTan", "#6a5236", 0.85, scale=1.4, dirt="#3a2a1a"),
        "hat": M.grimy("TrainHat", "#2a221c", 0.8, scale=1.7, dirt="#4a3a28"),
        "skin": M.simple("TrainSkin", "#a8714c", 0.6),
        "gilt": M.simple("TrainGilt", "#c79a4c", 0.4),
        "ink": M.simple("TrainInk", "#24140e", 0.4),
        "board": M.simple("TrainBoard", "#e2d6b4", 0.35),
        "plate": I.paint("TrainPlate", "#1c2b2a", size=0.2, worn=0.3, rust=0.5, dirt=0.3, rough=0.16),
        "lens": M.simple("TrainLens", "#fff0d0", 0.2, 0.0, "#ffd9a0", 5.0),
        "marker": M.simple("TrainMarker", "#5a0805", 0.2, 0.0, "#ff3a18", 2.6),
    }
    for key, ground, ink in (("card_a", "#b03a24", "#ecdcae"), ("card_b", "#d9b45a", "#3a1f18"), ("card_c", "#3d6a62", "#ecdcae")):
        mats[key] = _card(f"TrainCard{key[-1].upper()}", ground, ink)
    return mats


def _card(name, ground, ink):
    """An advertising card, too far off to read: a band, a blot of a picture, and lines of type."""
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    p = t.separate(t.node("ShaderNodeNewGeometry").outputs["Position"])
    across = t.fract(t.math("DIVIDE", p[0], 0.7))
    lines = t.gt(t.fract(t.mul(p[2], 26.0)), 0.5)
    words = t.gt(t.noise(t.combine(t.mul(p[0], 26.0), t.floor(t.mul(p[2], 26.0)), 0.0), 1.0).outputs["Fac"], 0.45)
    blot = t.gt(t.noise(t.combine(t.mul(p[0], 5.0), t.mul(p[2], 9.0), 0.0), 1.0, detail=2.0).outputs["Fac"], 0.5)
    marks = t.mix_float(t.gt(across, 0.55), t.mul(lines, words), blot)
    bsdf = t.principled(**{"Base Color": t.mix_color(marks, rgba(ground), rgba(ink)), "Roughness": 0.7})
    t.output(bsdf.outputs[0])
    return mat


def _spill():
    """The windows' light on the walkway and the plaza below."""
    lamp = bpy.data.lights.new("TrainLight", "AREA")
    lamp.shape = "RECTANGLE"
    lamp.size = 14
    lamp.size_y = 1.2
    lamp.energy = 900
    lamp.color = rgba("#ffc27a")[:3]
    obj = bpy.data.objects.new("TrainLight", lamp)
    obj.location = (-2.6, Y - 1.6, 9.4)
    obj.rotation_euler = (math.radians(-70), 0, 0)
    bpy.context.scene.collection.objects.link(obj)


def train(text_mesh):
    """Builds the cars, the light inside them, and the light they throw on the plaza."""
    mats = make_materials()
    yard, panes, words = I.Yard(), [], []
    for i, cx in enumerate(CARS):
        rnd = random.Random(60 + i)
        for s in (-1, 1):
            _side(yard, panes, cx, s, rnd)
            _end(yard, panes, cx, s)
            _truck(yard, cx + s * 2.25)
            words += _signs(text_mesh, cx, s)
            at = Matrix.Translation((cx + s * 2.0, Y + s * SIDE, RAIL + 1.155)) @ Matrix.Rotation(0 if s < 0 else math.pi, 4, "Z") @ shapes.FRONT
            I.plate(yard("plate"), [(-0.34, -0.11), (0.34, -0.11), (0.34, 0.11), (-0.34, 0.11)], 0.012, at, 0.004)
        _under(yard, cx)
        _roof(yard, cx)
        _inside(yard, cx, rnd)
        for x in LAMPS:
            light(f"TrainLamp{i}{x:.0f}", (cx + x, Y, RAIL + 2.45), 24, "#ffc070", 0.15)
    # The front of the train: a headlamp over the door, and markers at its corners.
    front = Matrix.Translation((CARS[1] + HALF, Y, RAIL)) @ Matrix.Rotation(math.pi / 2, 4, "Y")
    lamp = front @ Matrix.Translation((-2.66, 0, 0))
    shapes.lathe(yard("iron", 60), [(0.0, -0.02), (0.1, 0.0), (0.15, 0.06), (0.165, 0.17), (0.175, 0.18), (0.175, 0.2), (0.155, 0.2), (0.15, 0.185)], lamp, 24)
    shapes.lathe(yard("lens", 80), [(0.152, 0.18), (0.1, 0.2), (0.0, 0.21)], lamp, 24)
    for s in (-1, 1):
        for end, name in ((CARS[1] + HALF, "marker"), (CARS[0] - HALF, "marker")):
            way = 1 if end > 0 else -1
            at = Matrix.Translation((end + way * 0.02, Y + s * 1.0, RAIL + 2.62)) @ Matrix.Rotation(way * math.pi / 2, 4, "Y")
            shapes.lathe(yard("iron", 60), [(0.0, -0.02), (0.06, 0.0), (0.065, 0.1), (0.055, 0.1)], at, 14)
            shapes.lathe(yard(name, 80), [(0.054, 0.09), (0.03, 0.108), (0.0, 0.112)], at, 14)
    parts = yard.finish("Train", mats, "Far")
    for word, material in words:
        word.data.materials.clear()
        word.data.materials.append(mats[material])
        S.unfold(word)
        word["bake"], word["laid_out"] = "Far", "rectangles"
        parts.append(word)

    glass = I.panes("Glass_train", panes)
    glass.data.materials.append(M.simple("TrainGlass", "#0c0d0e", 0.04))
    _spill()
    return [*parts, glass]
