"""The elevated railway across the plaza.

Two riveted plate girders stand on laced columns. Between them, beams and stringers
carry sleepers with daylight between them, so the underside is as much to look at as
the sides. A timber walkway hangs off each girder.
"""

import math
import random

import bmesh
import bpy
import ironwork as I
import materials as M
import numpy as np
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from nodes import rgba

Y = 30.0
DECK = 8.0
ENDS = 11.05  # the building faces it runs into
GIRDER = 1.5  # from the middle of the track to each girder
BAY = 1.4  # between stiffeners, crossbeams, and brackets
BENTS = (-5.6, 5.6)
LEGS = 1.3
FOOT = 6.95  # the underside of the girders
RAIL = 8.312
WALK = 2.12

X_AXIS, Y_AXIS, Z_AXIS = (Vector(axis) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))


def _girders(yard):
    iron, heads = yard("steel"), yard("steel", 80)
    rnd = random.Random(31)
    stops = [k * BAY for k in range(-7, 8)]
    for s in (-1, 1):
        y = Y + s * GIRDER
        out = Vector((0, s, 0))
        # The web, dished a little between its stiffeners, as thin plate is.
        dish = [rnd.uniform(-0.009, 0.009) for _ in range(20)]
        for x0, x1 in ((-ENDS, 0.0), (0.0, ENDS)):
            rings = []
            count = 32
            for k in range(count + 1):
                x = x0 + (x1 - x0) * k / count
                panel = (x + 20 * BAY) / BAY
                bulge = dish[int(panel) % 20] * math.sin(math.pi * (panel % 1)) ** 2
                line = [(z, bulge * math.sin(math.pi * (z - FOOT) / (DECK - FOOT)) ** 2) for z in (FOOT, FOOT + 0.35, FOOT + 0.7, DECK)]
                rings.append([(x, y + s * (0.012 + b), z) for z, b in line] + [(x, y + s * (b - 0.012), z) for z, b in reversed(line)])
            shapes.skin(iron, rings)
            for face in (-1, 1):
                skin = Vector((0, y + s * face * 0.012, 0))
                for z, way in ((DECK, -1), (FOOT, 1)):
                    at = skin + Z_AXIS * z
                    I.angle_bar(iron, at + X_AXIS * x0, at + X_AXIS * x1, out * face, Z_AXIS * way, 0.15, 0.018)
            for z in (DECK + 0.012, FOOT - 0.012):
                I.bar(iron, I.flat(0.48, 0.024), (x0, y, z), (x1, y, z), Y_AXIS)
        # A second plate where the girder works hardest, over the columns and at midspan.
        for a, b in ((-7.2, -4.0), (-2.3, 2.3), (4.0, 7.2)):
            I.bar(iron, I.flat(0.42, 0.02), (a, y, FOOT - 0.034), (b, y, FOOT - 0.034), Y_AXIS)
        # Stiffeners outside, closer together over the columns, and the rivets that hold it all.
        extra = [x + dx for x in BENTS for dx in (-0.24, 0.24)]
        for x in stops + extra:
            for dx in (-1, 1) if x in BENTS else (1,):
                base = Vector((x, y + s * 0.012, 0))
                I.angle_bar(iron, base + Z_AXIS * (FOOT + 0.02), base + Z_AXIS * (DECK - 0.02), out, X_AXIS * dx, 0.1, 0.016)
                I.rivets(heads, I.between(base + Vector((dx * 0.06, s * 0.016, FOOT + 0.24)), base + Vector((dx * 0.06, s * 0.016, DECK - 0.24)), 0.17), out)
        for z in (DECK - 0.085, FOOT + 0.085):
            spots = [p for p in I.between((-ENDS + 0.1, y + s * 0.03, z), (ENDS - 0.1, y + s * 0.03, z), 0.175)]
            I.rivets(heads, spots, out)
        for dy in (-0.16, 0.16):
            I.rivets(heads, [p - Z_AXIS * (0.02 if any(a < p.x < b for a, b in ((-7.2, -4.0), (-2.3, 2.3), (4.0, 7.2))) else 0) for p in I.between((-ENDS + 0.1, y + dy, FOOT - 0.024), (ENDS - 0.1, y + dy, FOOT - 0.024), 0.21)], -Z_AXIS)
        # Splice plates where the web's lengths meet.
        at = Matrix.Translation((0, y + s * 0.012, (DECK + FOOT) / 2)) @ Matrix.Rotation(math.pi / 2 if s < 0 else -math.pi / 2, 4, "X")
        I.plate(iron, [(-0.3, -0.36), (0.3, -0.36), (0.3, 0.36), (-0.3, 0.36)], 0.018, at, 0.005)
        I.rivets(heads, [at @ Vector((dx, dz * 0.15, 0.018)) for dx in (-0.23, -0.1, 0.1, 0.23) for dz in range(-2, 3)], out)


def _floor(yard):
    """Crossbeams and stringers, the bracing under them, the sleepers, and the rails."""
    iron, heads, wood = yard("steel"), yard("steel", 80), yard("timber")
    rnd = random.Random(9)
    for k in range(-7, 8):
        x = k * BAY
        I.bar(iron, I.beam(0.36, 0.2, 0.014, 0.02), (x, Y - GIRDER + 0.02, 7.36), (x, Y + GIRDER - 0.02, 7.36), X_AXIS)
        for s in (-1, 1):
            for dx in (-1, 1):
                corner = Vector((x + dx * 0.007, Y + s * (GIRDER - 0.013), 0))
                I.angle_bar(iron, corner + Z_AXIS * 7.2, corner + Z_AXIS * 7.52, X_AXIS * dx, -Y_AXIS * s, 0.09, 0.014)
            # A gusset from the beam down to the bottom flange.
            at = Matrix.Translation((x - 0.006, Y + s * (GIRDER - 0.02), 7.18)) @ Matrix.Rotation(math.pi / 2, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "X")
            I.plate(iron, [(0, 0), (-s * 0.42, 0), (-s * 0.06, -0.2), (0, -0.2)][:: -s], 0.012, at)
    for y in (Y - 0.72, Y + 0.72):
        for x0, x1 in ((-ENDS, 0), (0, ENDS)):
            I.bar(iron, I.beam(0.46, 0.18, 0.014, 0.02), (x0, y, 7.79), (x1, y, 7.79), Y_AXIS)
    # Flat bracing crosses each pair of bays just above the bottom flanges.
    for k in range(-7, 7, 2):
        a, b = k * BAY, (k + 2) * BAY
        for s, lift in ((-1, 0.0), (1, 0.03)):
            I.angle_bar(iron, (a + 0.12, Y - s * 1.36, 7.0 + lift), (b - 0.12, Y + s * 1.36, 7.0 + lift), Z_AXIS, Y_AXIS, 0.075, 0.012)
        I.plate(iron, [(0.24 * math.cos(q), 0.24 * math.sin(q)) for q in (math.pi / 4 * j + math.pi / 8 for j in range(8))], 0.012, Matrix.Translation(((a + b) / 2, Y, 6.985)))
        I.rivets(heads, [((a + b) / 2 + q * dx, Y + r * dx * 0.95, 6.985) for q, r in ((1, 1), (-1, 1), (1, -1), (-1, -1)) for dx in (0.08, 0.16)], -Z_AXIS, 0.017)
        for x in (a, b):
            for s in (-1, 1):
                I.plate(iron, [(-0.24, -0.13), (0.24, -0.13), (0.12, 0.13), (-0.12, 0.13)][::1], 0.012, Matrix.Translation((x, Y + s * 1.33, 6.988)) @ Matrix.Rotation(0 if s < 0 else math.pi, 4, "Z"))
    # Sleepers, none quite square to the track, with the sky between them.
    x = -ENDS + 0.12
    while x < ENDS:
        turn = rnd.uniform(-0.02, 0.02)
        reach = 1.92 + rnd.uniform(-0.05, 0.05)
        high = 8.104 + rnd.uniform(-0.006, 0.004)
        I.bar(wood, I.timber(rnd.uniform(0.19, 0.225), 0.16, 0.014), (x - turn * reach, Y - reach, high), (x + turn * reach, Y + reach, high), X_AXIS)
        x += 0.43 + rnd.uniform(-0.02, 0.02)
    section = [(-0.065, 0), (0.065, 0), (0.065, 0.01), (0.011, 0.024), (0.011, 0.088), (0.034, 0.1), (0.034, 0.124), (0.026, 0.13), (-0.026, 0.13), (-0.034, 0.124), (-0.034, 0.1), (-0.011, 0.088), (-0.011, 0.024), (-0.065, 0.01)]
    for s in (-1, 1):
        I.bar(yard("rail"), section, (-ENDS, Y + s * 0.72, 8.182), (ENDS, Y + s * 0.72, 8.182), Y_AXIS)
        for x0, x1 in ((-ENDS, -3.9), (-3.88, 3.4), (3.42, ENDS)):
            I.bar(wood, I.timber(0.14, 0.11), (x0, Y + s * 1.2, 8.236), (x1, Y + s * 1.2, 8.236), Y_AXIS)


def _walkway(yard, s):
    """Planks along one side, on brackets off the girder, with a pipe railing."""
    iron, heads, wood, pipes = yard("steel"), yard("steel", 80), yard("timber"), yard("pipe", 70)
    rnd = random.Random(40 + s)
    y = Y + s * GIRDER
    out = Vector((0, s, 0))
    for k in range(4):
        x = -ENDS
        while x < ENDS:
            end = min(ENDS, x + rnd.uniform(2.6, 4.4))
            edge = Y + s * (1.6 + k * 0.155)
            high = 8.205 + rnd.uniform(-0.007, 0.007)
            tilt = rnd.uniform(-0.006, 0.006)
            I.bar(wood, I.timber(rnd.uniform(0.134, 0.146), 0.04, 0.007), (x + 0.006, edge, high), (end - 0.006, edge + tilt, high + rnd.uniform(-0.005, 0.005)), Y_AXIS)
            x = end
    for k in range(-7, 8):
        x = k * BAY
        I.angle_bar(iron, (x, y + s * 0.02, 8.18), (x, Y + s * WALK, 8.18), X_AXIS, -Z_AXIS, 0.075, 0.012)
        I.angle_bar(iron, (x, y + s * 0.03, 7.3), (x, Y + s * (WALK - 0.03), 8.12), X_AXIS, (0, s * 0.8, -0.6), 0.07, 0.012)
        at = Matrix.Translation((x - 0.012, Y + s * (WALK - 0.02), 8.17)) @ Matrix.Rotation(math.pi / 2, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "X")
        I.plate(iron, [(0, 0), (-s * 0.26, 0), (-s * 0.2, -0.11), (0, -0.17)][::-s], 0.012, at)
        # A post, bolted through the edge channel.
        post = Vector((x, Y + s * (WALK + 0.02), 0))
        lean = rnd.uniform(-0.012, 0.012)
        I.angle_bar(iron, post + Z_AXIS * 7.96, post + Vector((lean, 0, 9.26)), X_AXIS, -out, 0.055, 0.009)
        for z in (8.76, 9.24):
            I.ball(pipes, post + Vector((0.02, s * 0.02, z)), 0.036, 8)
        I.rivets(heads, [post + Vector((0.03, 0.002 * s, z)) for z in (8.02, 8.12)], out, 0.014)
    I.bar(iron, I.channel(0.17, 0.05, 0.01), (-ENDS, Y + s * (WALK + 0.012), 8.09), (ENDS, Y + s * (WALK + 0.012), 8.09), (0, 0, s))
    for z, r in ((8.76, 0.019), (9.24, 0.024)):
        line = []
        for k in range(-7, 8):
            line += [(k * BAY + 0.02, Y + s * (WALK + 0.04), z), (k * BAY + 0.02 + BAY / 2, Y + s * (WALK + 0.04) + rnd.uniform(-0.012, 0.012), z - rnd.uniform(0.0, 0.016))]
        line = [(-ENDS, line[0][1], z), *line[:-1], (ENDS, line[-2][1], z)]
        I.pipe(pipes, line, r, 8)
    # Conduits under the planks, and a cable slung from bracket to bracket.
    for dy, z, r in ((0.1, 8.02, 0.026), (0.17, 8.03, 0.017), (0.23, 8.03, 0.017)):
        I.pipe(pipes, [(-ENDS, y + s * dy, z), (-3.0, y + s * dy, z), (3.0, y + s * dy, z), (ENDS, y + s * dy, z)], r, 7)
    line = []
    for k in range(-7, 7):
        line += I.sag((k * BAY, y + s * 0.34, 7.95), ((k + 1) * BAY, y + s * 0.34, 7.95), 0.07 * rnd.uniform(0.6, 1.25), 5)[:-1]
    I.pipe(yard("cable", 70), [(-ENDS, y + s * 0.34, 7.9), *line, (7 * BAY, y + s * 0.34, 7.95), (ENDS, y + s * 0.34, 7.9)], 0.016, 6)


def _bent(yard, x):
    """Two laced columns, the lattice girder across their heads, and the bracing between."""
    iron, heads, cast = yard("steel"), yard("steel", 80), yard("cast", 60)
    column, bolts = yard("column"), yard("column", 80)
    top = 6.16
    for s in (-1, 1):
        y = Y + s * LEGS
        for side in (-1, 1):
            I.bar(column, I.channel(0.4, 0.1, 0.016), (x + side * 0.2, y, 0.4), (x + side * 0.2, y, top), (0, side, 0))
            skin = x + side * 0.2
            I.rivets(bolts, [p for dy in (-0.15, 0.15) for p in I.between((skin, y + dy, 0.7), (skin, y + dy, 6.05), 0.24)], (side, 0, 0))
            # A splice halfway up, where two lengths of channel meet.
            turn = Matrix.Translation((skin, y, 3.4)) @ Matrix.Rotation(side * math.pi / 2, 4, "Y") @ Matrix.Rotation(side * math.pi / 2, 4, "Z")
            I.plate(column, [(-0.11, -0.3), (0.11, -0.3), (0.11, 0.3), (-0.11, 0.3)], 0.014, turn, 0.004)
            I.rivets(bolts, [turn @ Vector((dx, dz * 0.12, 0.014)) for dx in (-0.06, 0.06) for dz in (-2, -1, 1, 2)], (side, 0, 0))
        for face in (-1, 1):
            out = Vector((0, face, 0))
            skin = y + face * 0.2
            # Lacing: crossed flats between the channels' flanges.
            pitch = 0.29
            for k in range(16):
                z = 1.06 + k * pitch
                for way, lift in ((-1, 0.006), (1, 0.018)):
                    I.bar(column, I.flat(0.058, 0.011), (x - way * 0.15, skin + face * lift, z - 0.012), (x + way * 0.15, skin + face * lift, z + pitch + 0.012), Vector((pitch, 0, -way * 0.3)))
            I.rivets(bolts, [(x + side * 0.15, skin + face * 0.022, 1.06 + k * pitch) for k in range(17) for side in (-1, 1)], out, 0.02)
            for low, high in ((0.42, 1.02), (5.72, 6.14)):
                turn = Matrix.Translation((x, skin, (low + high) / 2)) @ Matrix.Rotation(math.pi / 2 if face < 0 else -math.pi / 2, 4, "X")
                half = (high - low) / 2
                I.plate(column, [(-0.2, -half), (0.2, -half), (0.2, half), (-0.2, half)], 0.014, turn, 0.004)
                I.rivets(bolts, [(x + dx, skin + face * 0.014, z) for dx in (-0.15, 0.15) for z in np.linspace(low + 0.07, high - 0.07, 4)], out, 0.02)
        # The shoe: a casting that flares to its bolted flange, ribbed on every side.
        shape = [(0.43, 0.43, 0.03, 0.3), (0.43, 0.43, 0.03, 0.34), (0.422, 0.422, 0.03, 0.35), (0.3, 0.3, 0.03, 0.362), (0.268, 0.268, 0.03, 0.385), (0.258, 0.258, 0.03, 0.43), (0.256, 0.256, 0.03, 0.52), (0.268, 0.268, 0.03, 0.535), (0.268, 0.268, 0.03, 0.56), (0.25, 0.25, 0.03, 0.572), (0.21, 0.21, 0.02, 0.574)]
        at = Matrix.Translation((x, y, 0))
        shapes.skin(cast, [[at @ Vector(v) for v in shapes.round_rect(*step, per_corner=4)] for step in shape])
        for quarter in range(4):
            turn = at @ Matrix.Rotation(quarter * math.pi / 2, 4, "Z")
            for dx in (-0.14, 0.14):
                rib = turn @ Matrix.Translation((dx + 0.012, -0.25, 0.345)) @ Matrix.Rotation(-math.pi / 2, 4, "Y") @ Matrix.Rotation(math.pi, 4, "X")
                I.plate(cast, [(0, 0), (0, 0.15), (0.03, 0.155), (0.09, 0.05), (0.17, 0.0)], 0.024, rib)
            shapes.bolt(cast, turn @ Matrix.Translation((0.35, -0.35, 0.348)) @ Matrix.Rotation(quarter + x, 4, "Z"), 0.034)
        # Knee braces along the street, one to each side, up to the girder.
        for side in (-1, 1):
            _knee(yard, Vector((x + side * 0.21, y + s * 0.14, FOOT - 0.045)), Vector((side, 0, 0)), 1.55, 1.75)
    # The lattice girder that caps the pair.
    low, high = top + 0.02, FOOT - 0.07
    ends = (Y - 1.98, Y + 1.98)
    for face in (-1, 1):
        for z, way in ((low, 1), (high, -1)):
            I.angle_bar(iron, (x + face * 0.13, ends[0], z), (x + face * 0.13, ends[1], z), (face, 0, 0), Z_AXIS * way, 0.1, 0.014)
        skin = x + face * 0.144
        step = 0.44
        for k in range(9):
            y0 = ends[0] + k * step
            for up, lift in ((False, 0.006), (True, 0.016)):
                a, b = (y0, low + 0.05), (y0 + step, high - 0.05)
                if up:
                    a, b = (y0, high - 0.05), (y0 + step, low + 0.05)
                I.bar(iron, I.flat(0.062, 0.01), (skin + face * lift, *a), (skin + face * lift, *b), Vector((0, b[1] - a[1], a[0] - b[0])))
        I.rivets(heads, [(skin + face * 0.02, ends[0] + k * step, z) for k in range(10) for z in (low + 0.05, high - 0.05)], (face, 0, 0), 0.02)
        for s in (-1, 1):
            at = Matrix.Translation((skin, Y + s * LEGS, (low + high) / 2)) @ Matrix.Rotation(face * math.pi / 2, 4, "Y") @ Matrix.Rotation(face * math.pi / 2, 4, "Z")
            half = (high - low) / 2
            I.plate(iron, [(-0.24, -half - 0.1), (0.24, -half - 0.1), (0.3, half), (-0.3, half)], 0.02, at, 0.004)
            I.rivets(heads, [at @ Vector((dx, dz, 0.02)) for dx in (-0.18, -0.06, 0.06, 0.18) for dz in (-0.3, -0.1, 0.1, 0.24)], (face, 0, 0), 0.02)
    for z in (low, high):
        I.bar(iron, I.flat(0.42, 0.018), (x, ends[0] - 0.02, z - 0.009 if z == low else z + 0.009), (x, ends[1] + 0.02, z - 0.009 if z == low else z + 0.009), X_AXIS)
    for s in (-1, 1):  # the girders' bearings
        shapes.block(cast, (x, Y + s * GIRDER, high + 0.03), (0.36, 0.44, 0.05), 0.008, None, 1)
    # Crossed bracing between the columns, with a turned plate where it meets.
    for s, lift in ((-1, -0.02), (1, 0.02)):
        I.angle_bar(iron, (x + lift, Y - s * 1.1, 1.5), (x + lift, Y + s * 1.1, 5.5), (math.copysign(1, lift), 0, 0), Y_AXIS, 0.085, 0.012)
        for z, way in ((1.5, -1), (5.5, 1)):
            at = Matrix.Translation((x - 0.006, Y + s * way * 1.1, z)) @ Matrix.Rotation(math.pi / 2, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "X")
            k = s * way
            I.plate(iron, [(0.02 * k, 0.2 * way), (-0.12 * k, 0.12 * way), (-0.2 * k, -0.14 * way), (0.02 * k, -0.26 * way)][:: -k * way], 0.012, at)
    middle = Matrix.Translation((x, Y, 3.5)) @ Matrix.Rotation(math.pi / 2, 4, "Y")
    shapes.lathe(iron, [(0.19, -0.034), (0.19, 0.034)], middle, 20)
    for face in (-1, 1):
        I.rivets(heads, [middle @ Vector((0.12 * math.cos(a), 0.12 * math.sin(a), face * 0.034)) for a in (math.pi / 3 * k for k in range(6))], (face, 0, 0), 0.02)


def _knee(yard, corner, along, reach, drop):
    """A curved brace from a column up to what it carries: a riveted arch with a ring in its corner."""
    iron, heads = yard("steel"), yard("steel", 80)
    side = along.cross(Z_AXIS)

    def spot(a, inward=0.0):
        """On the arch, `a` from 0 at the column to a quarter turn at the girder."""
        r = 1 + inward / reach
        return corner + along * (reach - reach * r * math.cos(a)) + Z_AXIS * (drop * r * math.sin(a) - drop)

    turns = [math.pi / 2 * k / 14 for k in range(15)]
    # The web follows the curve, with a flange along its open side.
    ring = [[spot(a) + side * 0.008, spot(a) - side * 0.008, spot(a, 0.2) - side * 0.008, spot(a, 0.2) + side * 0.008] for a in turns]
    shapes.skin(iron, ring)
    rings = []
    for a in turns:
        away = (spot(a) - spot(a, 0.2)).normalized()
        rings.append([spot(a) + side * u + away * v for u, v in ((-0.09, 0), (0.09, 0), (0.09, 0.016), (-0.09, 0.016))])
    shapes.skin(iron, rings)
    for face in (-1, 1):
        I.rivets(heads, [spot(math.pi / 2 * (k + 0.5) / 11, 0.14) + side * face * 0.008 for k in range(11)], side * face, 0.018)
    # Legs up the column and along the girder, and the ring.
    for a, b in ((corner + Z_AXIS * (-drop - 0.1), corner), (corner, corner + along * (reach + 0.12))):
        for face in (-1, 1):
            down = along if a.x == b.x else -Z_AXIS
            I.angle_bar(iron, a + side * face * 0.008, b + side * face * 0.008, side * face, down, 0.075, 0.012)
    middle = corner + along * 0.32 - Z_AXIS * 0.34
    circle = [middle + along * math.cos(a) * 0.23 + Z_AXIS * math.sin(a) * 0.23 for a in (2 * math.pi * k / 18 for k in range(18))]
    shapes.skin(iron, [[middle + (p - middle) * r + side * u for r, u in ((1.03, -0.035), (1.03, 0.035), (0.97, 0.035), (0.97, -0.035))] for p in circle], closed=True)


def _lamps(yard):
    """The railway's own lamps: an enamel shade out from each bent, and a glass well under the deck."""
    pipes, shade, bulb = yard("pipe", 70), yard("shade", 60), yard("bulb", 80)
    for x in BENTS:
        root = Vector((x, Y - LEGS - 0.21, 5.92))
        neck = [root + Vector((0, -0.62 * math.sin(a), 0.2 * math.sin(a * 2))) for a in (math.pi / 2 * k / 9 for k in range(10))]
        I.pipe(pipes, [*neck, neck[-1] + Vector((0, -0.03, -0.05)), neck[-1] + Vector((0, -0.035, -0.12))], 0.017, 8)
        shapes.lathe(pipes, [(0.06, -0.01), (0.06, 0.012), (0.045, 0.022), (0.0, 0.024)], Matrix.Translation(root) @ shapes.FRONT, 12)
        at = Matrix.Translation(neck[-1] + Vector((0, -0.035, -0.14)))
        shapes.lathe(shade, [(0.0, 0.045), (0.035, 0.04), (0.04, -0.03), (0.06, -0.05), (0.13, -0.075), (0.2, -0.13), (0.235, -0.18), (0.24, -0.192), (0.232, -0.196), (0.19, -0.14), (0.12, -0.09), (0.0, -0.075)], at, 24)
        shapes.lathe(bulb, shapes.curve([(0.0, -0.08), (0.022, -0.085), (0.03, -0.11), (0.042, -0.145), (0.03, -0.18), (0.0, -0.192)], 2), at, 12)
        yield f"ViaductLamp{x:.0f}", at @ Vector((0, 0, -0.21)), 90
    # Glass wells: one under the deck, and two under the walkway that rake the girder's face.
    for name, spot, power in (("ViaductLampDeck", (1.4, Y, 7.17), 55), ("ViaductLampLeft", (-2.8 - 0.35, Y - GIRDER - 0.45, 8.12), 16), ("ViaductLampRight", (2.8 + 0.35, Y - GIRDER - 0.45, 8.12), 16)):
        at = Matrix.Translation(spot)
        shapes.lathe(pipes, [(0.0, 0.02), (0.1, 0.02), (0.1, -0.005), (0.07, -0.03), (0.062, -0.08), (0.075, -0.085), (0.075, -0.105), (0.0, -0.107)], at, 14)
        shapes.lathe(bulb, [(0.0, -0.105), (0.05, -0.107), (0.055, -0.15), (0.048, -0.21), (0.028, -0.245), (0.0, -0.252)], at, 12)
        for k in range(4):  # the cage around the glass
            a = math.pi / 4 + k * math.pi / 2
            I.pipe(pipes, [at @ Vector((r * math.cos(a), r * math.sin(a), z)) for r, z in ((0.07, -0.1), (0.074, -0.16), (0.066, -0.22), (0.035, -0.268), (0.0, -0.28))], 0.0045, 4)
        yield name, at @ Vector((0, 0, -0.34)), power


def _signal(yard, x):
    """A two-lens signal on the front railing, red showing."""
    pipes, cast = yard("pipe", 70), yard("cast", 60)
    y = Y - WALK - 0.16
    I.pipe(pipes, [(x, y, 7.7), (x, y, 9.2), (x, y, 10.95)], 0.045, 12)
    for z in (7.98, 9.24):
        shapes.block(cast, (x, y + 0.07, z), (0.16, 0.22, 0.06), 0.01, None, 1)
    shapes.lathe(cast, shapes.curve([(0.0, 0.0), (0.06, 0.0), (0.062, 0.03), (0.03, 0.06), (0.028, 0.08), (0.05, 0.11), (0.05, 0.14), (0.02, 0.18), (0.008, 0.26), (0.0, 0.3)], 2), Matrix.Translation((x, y, 10.93)), 14)
    # The head: a rounded case on a back plate, with a deep hood over each lens.
    front = Matrix.Translation((x, y - 0.08, 10.35)) @ shapes.FRONT
    shapes.skin(cast, [[front @ Vector((px, py, z)) for px, py, _ in shapes.round_rect(hx, hy, r, 0, 5)] for hx, hy, r, z in ((0.23, 0.46, 0.22, 0.0), (0.23, 0.46, 0.22, 0.016))])
    shapes.skin(cast, [[front @ Vector((px, py, z)) for px, py, _ in shapes.round_rect(hx, hy, r, 0, 5)] for hx, hy, r, z in ((0.15, 0.36, 0.14, -0.14), (0.15, 0.36, 0.14, 0.1), (0.135, 0.345, 0.125, 0.115))])
    for dz, lens in ((0.17, "signal_red"), (-0.17, "signal_dark")):
        at = front @ Matrix.Translation((0, dz, 0.112))
        shapes.lathe(yard(lens, 80), [(0.088, 0.0), (0.075, 0.018), (0.045, 0.032), (0.0, 0.037)], at, 18)
        rings = []
        for reach, r in ((0.0, 0.104), (0.24, 0.104), (0.24, 0.096), (0.0, 0.096)):
            rings.append([at @ Vector((r * math.cos(a), r * math.sin(a), reach * (0.42 + 0.58 * max(0.0, math.sin(a))))) for a in (math.radians(-28 + 236 * k / 14) for k in range(15))])
        shapes.skin(cast, rings, closed=True)
    # A ladder's worth of rungs up the post, and the cable that feeds the head.
    for k in range(5):
        I.pipe(pipes, [(x - 0.13, y, 9.35 + k * 0.2), (x + 0.13, y, 9.35 + k * 0.2)], 0.009, 6)
    I.pipe(yard("cable", 70), [(x + 0.05, y + 0.02, 7.95), (x + 0.075, y + 0.03, 8.6), (x + 0.06, y + 0.02, 9.6), (x + 0.1, y + 0.02, 10.1), (x + 0.05, y - 0.02, 10.2)], 0.012, 6)


def _portal(yard, side):
    """Where the line runs into a building: iron jambs and a lintel around the dark, on stone corbels."""
    iron, heads = yard("steel"), yard("steel", 80)
    x = side * (ENDS - 0.02)
    dark = yard("dark")
    low, high, half = DECK - 0.05, 11.62, 2.3
    shapes.skin(dark, [[(x + side * dx, Y + dy, z) for dy, z in ((-half, low), (half, low), (half, high), (-half, high))] for dx in (-0.02, 0.0)])
    I.spare(dark, 0.15)
    for s in (-1, 1):
        y = Y + s * (half + 0.05)
        I.bar(iron, I.beam(0.3, 0.34, 0.016, 0.022), (x - side * 0.12, y, 6.6), (x - side * 0.12, y, high + 0.12), X_AXIS)
        I.rivets(heads, [(x - side * 0.12 + dx, y - s * 0.15, z) for dx in (-0.11, 0.11) for z in np.linspace(6.75, high, 24)], (0, -s, 0))
        at = Matrix.Translation((x - side * 0.2, Y + s * GIRDER, 0))
        shapes.skin(yard("stone"), [[at @ Vector(v) for v in shapes.round_rect(*step, per_corner=3)] for step in ((0.1, 0.2, 0.02, 6.2), (0.14, 0.24, 0.02, 6.4), (0.2, 0.3, 0.02, 6.62), (0.22, 0.32, 0.02, 6.66), (0.22, 0.32, 0.02, 6.9), (0.2, 0.3, 0.02, 6.92))])
    I.bar(iron, I.channel(0.36, 0.12, 0.02), (x - side * 0.1, Y - half - 0.3, high + 0.1), (x - side * 0.1, Y + half + 0.3, high + 0.1), Z_AXIS * side)
    I.rivets(heads, [(x - side * 0.1, y, z) for y in np.linspace(Y - half - 0.2, Y + half + 0.2, 25) for z in (high - 0.02, high + 0.22)], (-side, 0, 0))


def _footing(at, seed):
    """A concrete block under a column, its edges knocked about by carts."""

    def field(p):
        slope = np.maximum(p[:, 2] - 0.2, 0) * 0.35
        q = p.copy()
        q[:, :2] *= (1 + slope)[:, None]
        return S.rounded_box(q, (0, 0, 0.1), (1.12, 1.12, 0.42), 0.02)

    def detail(p):
        edge = np.hypot(np.minimum(np.abs(p[:, 0]) - 0.55, 0), np.minimum(np.abs(p[:, 1]) - 0.55, 0))
        rim = np.hypot(np.minimum(np.maximum(np.abs(p[:, 0]), np.abs(p[:, 1])) - 0.54, 0), np.minimum(p[:, 2] - 0.3, 0))
        near = np.minimum(edge, rim)
        return S.smoothstep(0.1, 0.5, S.noise(p + seed, 0.13, 3, 21)) * S.smoothstep(0.1, 0.0, near) * 0.05 + S.noise(p + seed, 0.3, 3, 5) * 0.004

    obj = S.solid("Footing", field, (-0.62, -0.62, -0.06), (0.62, 0.62, 0.36), 0.018, 1500, detail)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(v.co.z < 0.0 for v in f.verts)], context="FACES")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.transform(Matrix.Translation(at))
    S.unfold(obj)
    obj["bake"] = "Far"
    obj["laid_out"] = "rectangles"
    return obj


def light(name, at, power, color="#ffc27a", size=0.06):
    lamp = bpy.data.lights.new(name, "POINT")
    lamp.energy = power
    lamp.color = rgba(color)[:3]
    lamp.shadow_soft_size = size
    obj = bpy.data.objects.new(name, lamp)
    obj.location = at
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_materials():
    return {
        "steel": I.paint("ViaductSteel", "#939c84", worn=0.55, rust=0.85, dirt=0.55),
        "column": I.paint("ViaductColumn", "#939c84", worn=0.5, rust=0.8, dirt=0.6),
        "cast": I.paint("ViaductCast", "#7c8272", size=0.6, worn=0.6, rust=0.8, dirt=0.8),
        "pipe": I.paint("ViaductPipe", "#828a76", size=0.4, worn=0.6, rust=0.7, dirt=0.5),
        "cable": M.simple("ViaductCable", "#15130f", 0.55),
        "rail": M.grimy("ViaductRail", "#5a4636", 0.35, scale=6.0),
        "shade": I.paint("ViaductShade", "#2f4a3a", size=0.25, worn=0.45, rust=0.6, dirt=0.4, rough=0.2),
        "bulb": M.simple("ViaductBulb", "#ffe2b0", 0.3, 0.0, "#ffc67c", 7.0),
        "signal_red": M.simple("ViaductSignalRed", "#5a0805", 0.12, 0.0, "#ff2a12", 3.2),
        "signal_dark": M.simple("ViaductSignalDark", "#0a2a18", 0.08),
        "dark": M.simple("ViaductDark", "#030303", 1.0),
        "stone": M.concrete("ViaductCorbel"),
        "timber": M.wood("ViaductTimber", "#4a3a2a", 0.3),
    }


def viaduct():
    mats = make_materials()
    yard = I.Yard()
    _girders(yard)
    _floor(yard)
    for s in (-1, 1):
        _walkway(yard, s)
    for x in BENTS:
        _bent(yard, x)
    _signal(yard, 7.7)
    for side in (-1, 1):
        _portal(yard, side)
    for name, at, power in _lamps(yard):
        light(name, at, power)
    parts = yard.finish("Viaduct", mats, "Far")
    footing = M.concrete("ViaductFooting")
    for i, (x, s) in enumerate((x, s) for x in BENTS for s in (-1, 1)):
        block = _footing((x, Y + s * LEGS, 0), i * 3.7)
        block.data.materials.append(footing)
        parts.append(block)
    return parts
