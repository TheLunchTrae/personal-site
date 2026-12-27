"""A haulier's flatbed of the late 1930s, parked with its headlamps on: a round-shouldered
cab, a tall barred grille, sweeping fenders, and a planked bed with a load roped down.
An original design; no real maker's or firm's.

It is built facing -Y, with the driver on +X.
"""

import math
import random

import bmesh
import bpy
import numpy as np
import sculpt as S
import shapes
from goods import cask, crate, potato_sack
from mathutils import Matrix, Vector
from props import Prop, around, cut, hang, nail, plank, rod, rope, rounded, sheet, shell, smooth_line, so_far, trim

FRONT_AXLE, REAR_AXLE = -1.3, 2.9
WHEEL = 0.42
SILL, BELT, EAVES, ROOF = 0.5, 1.5, 2.06, 2.29
BED_FRONT, BED_BACK, BED_TOP = 1.06, 4.18, 1.025
SHUT = 0.0045  # half the gap around a door


def _lerp(x, stops):
    """A smooth line through (x, value) stops."""
    for (a, p), (b, q) in zip(stops, stops[1:]):
        if x <= b:
            t = min(1, max(0, (x - a) / (b - a)))
            return p + (q - p) * t * t * (3 - 2 * t)
    return stops[-1][1]


# ---------------------------------------------------------------------- cab
def _half(z):
    """Half the cab's width at a height: fullest at the belt, leaning in to the roof."""
    return _lerp(z, ((SILL, 0.815), (1.3, 0.868), (BELT, 0.866), (EAVES, 0.79)))


def _front(z):
    return -0.5 + 0.17 * max(0.0, (z - 1.52) / 0.54) ** 1.1


def _back(z):
    return 0.93 - 0.05 * max(0.0, (z - 1.2) / 0.86) ** 2


def _cab_ring(z, inset=0.0, share=1.0, coarse=1):
    """The cab's outline at a height, counterclockwise from the middle of the right side.
    `share` draws it in toward the middle, for the roof."""
    x, y0, y1 = _half(z) - inset, _front(z) + inset, _back(z) - inset
    r0, r1 = 0.17 - inset * 0.5, 0.2 - inset * 0.5
    points = []

    def line(a, b, count):
        points.extend(tuple(p + (q - p) * k / count for p, q in zip(a, b)) for k in range(count))

    def corner(cx, cy, r, start, count):
        points.extend((cx + r * math.cos(start + math.pi / 2 * k / count), cy + r * math.sin(start + math.pi / 2 * k / count)) for k in range(count))

    n = lambda count: max(2, count // coarse)
    line((x, y0 + r0), (x, y1 - r1), n(22))
    corner(x - r1, y1 - r1, r1, 0, n(6))
    line((x - r1, y1), (r1 - x, y1), n(18))
    corner(r1 - x, y1 - r1, r1, math.pi / 2, n(6))
    line((-x, y1 - r1), (-x, y0 + r0), n(22))
    corner(r0 - x, y0 + r0, r0, math.pi, n(6))
    line((r0 - x, y0), (x - r0, y0), n(24))
    corner(x - r0, y0 + r0, r0, math.pi * 1.5, n(6))
    middle = (y0 + y1) / 2
    ring = []
    for px, py in points:
        # The windscreen's two halves meet in a shallow V.
        if py < y0 + r0:
            py -= 0.06 * (1 - abs(px) / x) * min(1, (y0 + r0 - py) / r0)
        ring.append(Vector((px * share, middle + (py - middle) * share, z)))
    return ring


def _cab_rings(inset=0.0, coarse=1):
    heights = [SILL + 0.02, *np.linspace(SILL + 0.06, BELT - 0.03, 14 // coarse), *np.linspace(BELT + 0.02, EAVES, 10 // coarse)]
    rings = [_cab_ring(z, inset, 1, coarse) for z in heights]
    # The roof rounds over from the walls and flattens toward the middle.
    for share in (0.997, 0.985, 0.955, 0.9, 0.82, 0.7, 0.52, 0.3, 0.1)[:: 1 if coarse == 1 else 2]:
        rise = (1 - share**2.7) ** (1 / 2.7)
        rings.append([Vector((p.x, p.y, EAVES + (ROOF - inset - EAVES) * rise)) for p in _cab_ring(EAVES, inset, share, coarse)])
    return rings


def _onto_cab(p):
    """Puts a point on the cab's side, front, or back, whichever wall it is by."""
    if p.z > EAVES:
        return p
    p = p.copy()
    x = _half(p.z)
    if _front(p.z) + 0.17 < p.y < _back(p.z) - 0.2:
        p.x = math.copysign(x, p.x)
    return p


def _door(p, grow=0.0):
    """How far a point is outside the doors' outline, on either side."""
    if abs(p.x) < 0.7:
        return 1.0
    y0, y1 = -0.325 + 0.13 * max(0, (p.z - 1.52) / 0.5), 0.56
    return rounded(p.y - (y0 + y1) / 2, p.z - 1.3, (y1 - y0) / 2 + grow, 0.725 + grow, 0.09 + grow)


def _side_window(p, grow=0.0):
    if abs(p.x) < 0.7:
        return 1.0
    y0, y1 = -0.235 + 0.13 * (p.z - 1.52) / 0.5, 0.475
    return rounded(p.y - (y0 + y1) / 2, p.z - 1.755, (y1 - y0) / 2 + grow, 0.195 + grow, 0.06 + grow)


def _windscreen(p, grow=0.0):
    if p.y > 0:
        return 1.0
    return rounded(abs(p.x) - 0.345, p.z - 1.8, 0.305 + grow, 0.185 + grow, 0.05 + grow)


def _back_window(p, grow=0.0):
    if p.y < 0.6:
        return 1.0
    return rounded(p.x, p.z - 1.76, 0.36 + grow, 0.135 + grow, 0.09 + grow)


def _outline(middle, half_u, half_v, radius, onto):
    """A rounded rectangle's corners and sides, put on the cab by `onto`."""
    ring = shapes.round_rect(half_u, half_v, radius, 0, 5)
    line = []
    for (u, v, _), (s, t, _) in zip(ring, ring[1:] + ring[:1]):
        count = max(1, round(math.hypot(s - u, t - v) / 0.09))
        line += [(u + (s - u) * k / count, v + (t - v) * k / count) for k in range(count)]
    return [onto(middle[0] + u, middle[1] + v) for u, v in line]


def _cab_side(side):
    return lambda y, z: Vector((side * _half(z), y, z))


def _cab_front(x, z):
    half = _half(z)
    return Vector((x, _front(z) - 0.06 * (1 - abs(x) / half), z))


def _window_line(side):
    """The door window's outline, whose front edge leans with the windscreen."""

    def onto(u, v):
        y0, y1 = -0.235 + 0.13 * (v - 1.52) / 0.5, 0.475
        return _cab_side(side)((y0 + y1) / 2 + u * (y1 - y0) / 0.7, v)

    return _outline((0, 1.755), 0.35, 0.195, 0.06, onto)


def _cab(prop, mats):
    body = bmesh.new()
    sheet(body, _cab_rings(), around=True)
    # Cut from the largest opening to the smallest: each cut refines the grid by it.
    for field in (_windscreen, _back_window, _side_window):
        cut(body, field)
    loops = cut(body, lambda p: _door(p, SHUT), _onto_cab, 0.03)
    doors = bmesh.new()
    sheet(doors, _cab_rings(), around=True)
    cut(doors, _side_window)
    loops_in = cut(doors, lambda p: -_door(p, -SHUT), _onto_cab, 0.03)

    # Every shut line has two rounded lips and goes in far enough to be dark.
    def out(p):
        return Vector((math.copysign(1, p.x), 0, 0.08))

    for bm, lines, way in ((body, loops, -1), (doors, loops_in, 1)):
        for line in lines:
            if len(line) < 20:
                continue
            middle = sum(line, Vector()) / len(line)
            trim(bm, around(line, middle, out(middle)), out, [(0, 0), (way * 0.0014, -0.0008), (way * 0.0022, -0.003), (way * 0.0022, -0.022)][:: way], texels=0.6)
    for s in (-1, 1):
        mats["lettering"].place(doors, "firm", (s * 0.868, 0.118, 1.1), (0, s, 0), (0, 0, 1))
    prop.add("Cab", body, mats["body"], 40, closed=False)
    prop.add("Doors", doors, mats["door"], 40, closed=False)

    frames, bright = bmesh.new(), bmesh.new()
    slim = [(-0.01, -0.03), (0.012, -0.03), (0.016, 0.0), (0.013, 0.005), (0.004, 0.0075), (-0.003, 0.0055), (-0.0045, -0.004), (-0.01, -0.006), (-0.01, -0.03)]
    for side in (-1, 1):
        line = _window_line(side)
        trim(frames, line if side > 0 else line[::-1], lambda p, s=side: (s, 0, 0.1), slim)
        line = _outline((side * 0.345, 1.8), 0.305, 0.185, 0.05, _cab_front)
        trim(bright, line, lambda p: (0, -1, 0.3), slim)
    line = _outline((0, 1.76), 0.36, 0.135, 0.09, lambda u, v: Vector((-u, _back(v), v)))
    trim(frames, line, lambda p: (0, 1, 0.05), slim)
    # The post between the windscreens, a raised belt around the cab, and the gutter.
    rod(bright, [_cab_front(0, z) + Vector((0, -0.002, 0)) for z in (1.6, 1.7, 1.8, 1.9, 2.0)], 0.011, 6)
    bead = [(-0.013, -0.004), (0.013, -0.004), (0.0115, 0.003), (0.006, 0.0065), (-0.006, 0.0065), (-0.0115, 0.003), (-0.013, -0.004)]
    ring = _cab_ring(BELT)
    for part in _broken(ring, lambda p: p.y < -0.42 or abs(_door(p)) < 0.012):
        trim(frames, part, lambda p: _cab_out(p), bead, closed=False)
    gutter = [(-0.004, -0.004), (0.012, -0.002), (0.014, 0.014), (0.01, 0.0165), (0.006, 0.006), (-0.006, 0.005), (-0.004, -0.004)]
    ring = _cab_ring(EAVES + 0.005)
    for part in _broken(ring, lambda p: p.y < -0.3 or (p.y > 0.8 and abs(p.x) < 0.5)):
        trim(frames, part, lambda p: _cab_out(p), gutter, closed=False)
    prop.add("Frames", frames, mats["body_thin"], 45)

    # A visor over the windscreen, bent down at the front and folded at its edge.
    visor = bmesh.new()
    rows = []
    for t in (0.0, 0.12, 0.4, 0.7, 0.93, 1.0):
        row = []
        for u in (1, 0.985, 0.95, 0.91, 0.87, *np.linspace(0.75, -0.75, 13), -0.87, -0.91, -0.95, -0.985, -1):
            x = u * (0.735 + 0.015 * t)
            # Its ends turn down into cheeks.
            wing = max(0, abs(u) - 0.88) / 0.12
            y = _cab_front(0, 2.07).y + 0.02 + 0.05 * abs(u) ** 1.6 + 0.03 * wing**2 - t * (0.215 - 0.05 * wing)
            z = 2.09 - 0.058 * t**1.4 - 0.012 * u * u - 0.045 * wing**2 - (0.014 if t == 1.0 else 0)
            row.append(Vector((x, y, z)))
        rows.append(row)
    shell(visor, rows, 0.005)
    for s in (-1, 1):
        rod(visor, [(s * 0.73, -0.36, 1.93), (s * 0.735, -0.45, 2.0), (s * 0.735, -0.515, 2.032)], 0.005, 6)
    prop.add("Visor", visor, mats["body_thin"], 45, closed=False)

    # Handles, hinges, mirrors, and wipers.
    steel = bmesh.new()
    for s in (-1, 1):
        x = _half(1.37)
        plate = Matrix.Translation((s * (x + 0.001), 0.485, 1.385)) @ Matrix.Rotation(s * math.pi / 2, 4, "Y")
        shapes.lathe(bright, [(0.024, -0.004), (0.024, 0.003), (0.019, 0.007), (0.01, 0.009), (0.0095, 0.03), (0.0, 0.031)], plate, 16)
        line = [(s * (x + 0.03), 0.5, 1.385), (s * (x + 0.036), 0.47, 1.386), (s * (x + 0.036), 0.42, 1.38), (s * (x + 0.03), 0.375, 1.367), (s * (x + 0.024), 0.36, 1.362)]
        rod(bright, smooth_line(line, 3), lambda t: 0.009 - 0.003 * abs(t - 0.3), 8)
        shapes.lathe(bright, [(0.012, -0.004), (0.012, 0.003), (0.009, 0.005), (0.0, 0.005)], plate @ Matrix.Translation((0.075, 0, 0)), 12)
        for z in (0.78, 1.36):
            y = -0.325
            shapes.lathe(steel, [(0.0, -0.045), (0.009, -0.043), (0.012, -0.038), (0.012, -0.013), (0.0105, -0.012), (0.0105, -0.01), (0.012, -0.009), (0.012, 0.038), (0.009, 0.043), (0.0, 0.045)], Matrix.Translation((s * (_half(z) + 0.007), y, z)), 10)
            for dy in (-0.035, 0.035):
                shapes.block(steel, (s * (_half(z) + 0.002), y + dy, z), (0.007, 0.055, 0.05), 0.0025, segments=1)
        # The mirror, on an arm from the upper hinge.
        arm = smooth_line([(s * 0.872, -0.33, 1.44), (s * 0.93, -0.36, 1.49), (s * 1.02, -0.39, 1.6), (s * 1.035, -0.385, 1.68)], 4)
        rod(bright, arm, 0.0065, 6)
        head = Matrix.Translation((s * 1.04, -0.375, 1.745)) @ Matrix.Rotation(-s * 0.28, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "X")
        shapes.lathe(bright, [(0.0, 0.03), (0.03, 0.027), (0.055, 0.019), (0.07, 0.006), (0.072, 0.0), (0.071, -0.005), (0.067, -0.006), (0.065, -0.002), (0.0, -0.002)], head, 24)
        # Wipers hang from above the glass and rest low.
        hub = _cab_front(s * 0.33, 2.008) + Vector((0, -0.012, 0))
        shapes.lathe(steel, [(0.013, -0.02), (0.013, 0.008), (0.009, 0.014), (0.0, 0.015)], Matrix.Translation(hub) @ shapes.FRONT, 10)
        tip = _cab_front(s * 0.33 + 0.12, 1.735) + Vector((0, -0.016, 0))
        rod(steel, [hub + Vector((0, -0.01, 0)), hub.lerp(tip, 0.4) + Vector((0, -0.012, 0)), tip], 0.0035, 5)
        blade = [_cab_front(s * 0.33 + 0.12 + d * 0.42, 1.735 - d) + Vector((0, -0.012, 0)) for d in (-0.115, 0.0, 0.1)]
        rod(steel, blade, 0.0045, 5)
    prop.add("Bright", bright, mats["chrome_thin"], 45)
    prop.add("Fittings", steel, mats["chassis"], 45)

    # A coat of paint inside: the same walls, set in, with the same openings.
    lining = bmesh.new()
    rings = _cab_rings(0.028, 2)
    sheet(lining, rings, flip=True, around=True)
    for field in (_windscreen, _back_window, _side_window):
        cut(lining, lambda p, f=field: f(p, 0.006))
    prop.add("Lining", lining, mats["lining"], 45, closed=False, texels=0.4)

    glass = bmesh.new()
    for s in (-1, 1):
        xs = np.linspace(s * 0.345 - 0.312, s * 0.345 + 0.312, 2)
        sheet(glass, [[_cab_front(x, z) + Vector((0, 0.01, 0)) for x in xs] for z in (1.61, 1.99)])
        rows = []
        for z in np.linspace(1.553, 1.957, 4):
            y0 = -0.242 + 0.13 * (z - 1.52) / 0.5
            rows.append([_cab_side(s)(y, z) - Vector((s * 0.01, 0, 0)) for y in ((y0, 0.482) if s > 0 else (0.482, y0))])
        sheet(glass, rows)
    sheet(glass, [[Vector((x, _back(z) - 0.01, z)) for x in (0.367, -0.367)] for z in (1.618, 1.902)])
    return glass


def _cab_out(p):
    """Which way the cab's walls face, near enough for trim."""
    y0, y1 = _front(p.z), _back(p.z)
    x = _half(p.z)
    return Vector((math.copysign(max(0.0, abs(p.x) - x + 0.2) / 0.2, p.x) if abs(p.x) > x - 0.2 else 0, min(0, p.y - y0 - 0.17) / 0.17 + max(0, p.y - y1 + 0.2) / 0.2, 0)) or Vector((0, 1, 0))


def _broken(ring, gap):
    """The runs of a closed line that are left once the points in a gap are out."""
    start = next((k for k, p in enumerate(ring) if gap(p)), 0)
    runs, run = [], []
    for p in ring[start:] + ring[:start]:
        if gap(p):
            runs.append(run)
            run = []
        else:
            run.append(p)
    runs.append(run)
    return [r for r in runs if len(r) > 2]


# ------------------------------------------------------------- hood and nose
NOSE = -1.8


def _lean(z):
    """How far the nose leans back at a height."""
    return 0.13 * max(0.0, (z - 0.6) / 0.9) ** 1.5


def _shield(a, wide, top, low, full, taper):
    """A point on the hood's outline, seen from the front, at an angle about its middle."""
    c, s = math.cos(a), math.sin(a)
    middle = 1.05
    if s >= 0:
        x = math.copysign(abs(c) ** (2 / full), c) * wide
        return x, middle + (top - middle) * s ** (2 / full)
    x = math.copysign(abs(c) ** (2 / 2.6), c) * wide
    down = (-s) ** (2 / 2.6)
    return x * (1 - taper * down**1.4), middle - (middle - low) * down


def _hood_shape(y):
    """Half width, top, fullness, and taper of the hood at a distance along it."""
    t = (y - NOSE) / (-0.62 - NOSE)
    if t <= 1:
        return _lerp(t, ((0, 0.355), (0.35, 0.44), (1, 0.565))), 1.49 + 0.095 * t, 2.5 + 0.5 * t, 0.3 * (1 - t)
    k = (y + 0.62) / 0.26
    return 0.565 + 0.27 * k * k * (3 - 2 * k) ** 0.8, 1.585 + 0.02 * k, 3.0 + 2.0 * k, 0.0


def _hood_point(a, y, inset=0.0):
    wide, top, full, taper = _hood_shape(y)
    x, z = _shield(a, wide - inset, top - inset, 0.56, full, taper)
    # The nose's lean dies out along the hood.
    ease = max(0.0, 1 - (y - NOSE) / 0.7) ** 2
    return Vector((x, y + _lean(z) * ease, z))


SPLIT = 0.42  # the angle at which the hood's side meets its top


def _hood(prop, mats):
    paint, bright = bmesh.new(), bmesh.new()
    low = -0.62
    # Points around the hood, with a groove where its side panels meet the top.
    turns = [low, -0.45, -0.3, -0.15, 0.0, 0.14, 0.28, SPLIT - 0.03]
    half = [(a, 0.0) for a in turns] + [(SPLIT - 0.012, 0.0), (SPLIT - 0.006, 0.009), (SPLIT + 0.006, 0.009), (SPLIT + 0.012, 0.0)]
    half += [(a, 0.0) for a in np.linspace(SPLIT + 0.05, math.pi / 2 - 0.045, 13)]
    line = half + [(math.pi / 2 - 0.0125, 0.0), (math.pi / 2, 0.004), (math.pi / 2 + 0.0125, 0.0)] + [(math.pi - a, d) for a, d in reversed(half)]
    stations = [(NOSE, 0.0), *((y, 0.0) for y in np.linspace(NOSE + 0.04, -0.68, 15)), (-0.6285, 0.0), (-0.626, 0.003), (-0.6255, 0.012), (-0.6195, 0.012), (-0.619, 0.003), (-0.6165, 0.0), *((y, 0.0) for y in np.linspace(-0.58, -0.37, 8))]
    rows = []
    for y, inset in stations:
        # The cowl reaches lower than the hood, to close the corner behind the fender.
        reach = 1 + 1.1 * max(0, (y + 0.62) / 0.25)
        rows.append([_hood_point(a if 0 <= a <= math.pi else a * reach if a < 0 else math.pi + (a - math.pi) * reach, y, d + inset) for a, d in line])
    sheet(paint, rows, flip=True)
    prop.add("Hood", paint, mats["body"], 40, closed=False)
    # The louvers in each side: pressed out along their back edges.
    louvers = bmesh.new()
    for side in (0, 1):
        for k in range(15):
            y0 = -1.56 + k * 0.054
            rows = []
            for dy, rise in ((0.0, 0.0), (0.012, 0.0035), (0.026, 0.0105), (0.034, 0.0135), (0.0365, 0.0115), (0.0365, -0.004)):
                row = []
                for t in np.linspace(0, 1, 7):
                    a = -0.22 + t * 0.46
                    lift = rise * (1 - abs(2 * t - 1) ** 4) - 0.0006
                    p = _hood_point(math.pi - a if side else a, y0 + dy)
                    row.append(p + Vector((-lift if side else lift, 0, 0)))
                rows.append(row)
            sheet(louvers, rows, flip=side == 0)
    prop.add("Louvers", louvers, mats["body_thin"], 40, closed=False)

    # The hinge along the crest, the spears along the sides, and the catches.
    crest = [_hood_point(math.pi / 2, y) + Vector((0, 0, 0.003)) for y in np.linspace(NOSE + 0.02, -0.635, 9)]
    rod(bright, crest, 0.0065, 8)
    for side in (0, 1):
        spear = [_hood_point(math.pi - SPLIT - 0.09 if side else SPLIT + 0.09, y) for y in np.linspace(-1.74, -0.65, 9)]
        s = -1 if side else 1
        rod(bright, spear, lambda t: 0.0045 + 0.006 * min(1, t * 6) * min(1, (1 - t) * 30), 6)
        for y in (-1.42, -0.86):
            a = -0.42
            p = _hood_point(math.pi - a if side else a, y)
            shapes.block(bright, p + Vector((s * 0.006, 0, 0)), (0.016, 0.028, 0.07), 0.005, segments=2)
            rod(bright, [p + Vector((s * 0.014, 0, 0.03)), p + Vector((s * 0.026, 0, 0.0)), p + Vector((s * 0.02, 0, -0.045))], 0.005, 6)
    _nose(prop, mats, bright)


def _nose(prop, mats, bright):
    """The shell around the grille, and the grille: bars that bulge and lean back."""
    turns = [math.tau * k / 72 for k in range(72)]
    wide, top, full, taper = _hood_shape(NOSE)

    def ring(share, forward):
        points = []
        for a in turns:
            x, z = _shield(a, wide, top, 0.56, full, taper)
            x, z = x * share, 1.05 + (z - 1.05) * share
            points.append(Vector((x, NOSE - forward + _lean(z), z)))
        return points

    paint = bmesh.new()
    sheet(paint, [ring(1.0, -0.03), ring(1.0, 0.0), ring(0.996, 0.035), ring(0.982, 0.065), ring(0.955, 0.088), ring(0.925, 0.097), ring(0.905, 0.097)], around=True)
    prop.add("Nose", paint, mats["body"], 40, closed=False)
    shapes.skin(bright, [ring(0.918, 0.092), ring(0.916, 0.1), ring(0.905, 0.106), ring(0.885, 0.107), ring(0.87, 0.101), ring(0.864, 0.09), ring(0.864, 0.05), ring(0.918, 0.05)], closed=True)

    def edge(x, sign):
        """Where the grille's opening is, above or below, at a distance from the middle."""
        low, high = 0.0, math.pi / 2
        for _ in range(24):
            a = (low + high) / 2
            low, high = (a, high) if _shield(sign * a, wide, top, 0.56, full, taper)[0] * 0.875 > x else (low, a)
        return 1.05 + (_shield(sign * low, wide, top, 0.56, full, taper)[1] - 1.05) * 0.875

    count = 8
    for k in range(-count, count + 1):
        x = k * 0.296 / count
        z0, z1 = edge(abs(x), -1), edge(abs(x), 1)
        section = [(-0.0055, 0.0), (-0.0068, -0.012), (-0.004, -0.026), (0.004, -0.026), (0.0068, -0.012), (0.0055, 0.0)]
        if k == 0:
            section = [(2.2 * a, b * 1.25) for a, b in section]
        rings = []
        for t in np.linspace(0, 1, 7):
            z = z0 + (z1 - z0) * t
            y = NOSE - 0.07 - 0.052 * (1 - (x / 0.33) ** 2) * math.sin(math.pi * min(1, max(0, t * 0.9 + 0.08))) ** 0.5 + _lean(z)
            rings.append([Vector((x + a, y + b, z)) for a, b in section])
        shapes.skin(bright, rings, cap_low=False, cap_high=False)
    # A badge over the bars, and a mascot: a plain bright fin.
    y = NOSE - 0.142 + _lean(1.36)
    badge = Matrix.Translation((0, y, 1.355)) @ Matrix.Rotation(math.pi / 2 - 0.2, 4, "X")
    shapes.lathe(bright, [(0.0, -0.01), (0.052, -0.01), (0.054, 0.004), (0.05, 0.009), (0.045, 0.008), (0.042, 0.005), (0.0, 0.007)], badge, 32)
    rings = []
    for t in np.linspace(0, 1, 9):
        high = 0.052 * math.sin(math.pi * min(1, t * 0.72 + 0.16)) ** 1.2 * (1 - 0.5 * t)
        half = 0.011 * (1 - t) ** 0.6 + 0.002
        p = _hood_point(math.pi / 2, NOSE - 0.03 + 0.27 * t)
        rings.append([p + Vector((half * math.cos(a), 0, max(-0.006, high * math.sin(a)))) for a in (math.tau * k / 10 for k in range(10))])
    shapes.skin(bright, rings)
    prop.add("Grille", bright, mats["chrome_thin"], 45)
    # The radiator behind the bars.
    core = bmesh.new()
    x, z = zip(*(_shield(a, wide * 0.9, top - 0.03, 0.6, full, taper) for a in turns[::3]))
    middle = Vector((0, NOSE + 0.05, 1.05))
    sheet(core, [[middle] * len(x), [Vector((a, NOSE + 0.02 + _lean(b), b)) for a, b in zip(x, z)]], around=True, flip=True)
    prop.add("Core", core, mats["soot"], closed=False, texels=0.3)


# ------------------------------------------------------------------ fenders
FENDER = [(-1.952, 0.53), (-1.945, 0.64), (-1.9, 0.79), (-1.79, 0.92), (-1.62, 1.0), (-1.42, 1.028), (-1.22, 1.0), (-1.02, 0.915), (-0.84, 0.785), (-0.68, 0.645), (-0.53, 0.545), (-0.38, 0.49), (-0.24, 0.468)]


def _fenders(prop, mats):
    path = [Vector((0, y, z)) for y, z in FENDER]
    path = smooth_line(path, 3)
    paint = bmesh.new()
    for s in (-1, 1):
        rows = []
        for i, p in enumerate(path):
            t = i / (len(path) - 1)
            ahead = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
            up = Vector((0, -ahead.z, ahead.y))
            if up.z < 0 and abs(ahead.y) > 0.05:
                up = -up
            inner = _lerp(t, ((0, 0.4), (0.25, 0.34), (0.6, 0.42), (1, 0.79)))
            outer = _lerp(t, ((0, 0.93), (0.22, 0.985), (0.7, 0.995), (1, 0.99)))
            skirt = _lerp(t, ((0, 0.07), (0.2, 0.15), (0.62, 0.15), (0.9, 0.05), (1, 0.03)))
            crown = _lerp(t, ((0, 0.05), (0.3, 0.075), (0.7, 0.05), (1, 0.004)))
            row = []
            for u in (0.0, 0.12, 0.26, 0.42, 0.58, 0.72, 0.83, 0.915, 0.965, 0.99, 1.0):
                x = inner + (outer - inner) * u
                across = (u - 0.52) / 0.48
                drop = crown * across * across if u > 0.52 else crown * 1.3 * across * across
                edge = max(0.0, (u - 0.72) / 0.28)
                drop += (skirt - crown) * (1 - math.sqrt(max(0.0, 1 - edge * edge)))
                row.append(p + Vector((s * x, 0, 0)) - up * drop)
            # A bead rolled around a wire at the edge.
            last = row[-1]
            for a in (0.0, 1.2, 2.4, 3.6):
                row.append(last + Vector((s * (0.008 * math.cos(a) - 0.004), 0, 0)) - up * (0.008 + 0.008 * math.sin(a)))
            rows.append(row if s > 0 else row[::-1])
        shell(paint, rows, 0.006, 0.35)
    prop.add("Fenders", paint, mats["fender"], 45, closed=False)

    # The running boards: ribbed rubber on steel, with an apron up to the cab.
    boards, steel, aprons = bmesh.new(), bmesh.new(), bmesh.new()
    for s in (-1, 1):
        ribs = []
        n = 9
        for k in range(n):
            x = 0.808 + k * 0.0205
            ribs += [(x, 0.0), (x + 0.004, 0.005), (x + 0.012, 0.005), (x + 0.016, 0.0)]
        rows = [[Vector((s * x, y, 0.468 + h)) for x, h in ribs] for y in (-0.29, 0.25, 0.78)]
        sheet(boards, rows, flip=s < 0)
        edge = [(0.795, 0.0), (0.795, 0.004), (0.992, 0.004), (1.0, 0.0), (1.002, -0.008), (1.0, -0.036), (0.994, -0.038), (0.99, -0.01), (0.8, -0.008)]
        shapes.skin(steel, [[Vector((s * x, y, 0.464 + h)) for x, h in (edge if s < 0 else edge[::-1])] for y in (-0.31, 0.25, 0.8)])
        apron = [(0.8, 0.462), (0.79, 0.475), (0.786, 0.52), (0.8, 0.56)]
        sheet(aprons, [[Vector((s * x, y, z)) for x, z in apron] for y in (-0.6, 0.0, 0.8)], flip=s < 0)
        for y in (-0.1, 0.6):
            shapes.block(steel, (s * 0.72, y, 0.43), (0.5, 0.045, 0.04), 0.006, segments=1)
    prop.add("Aprons", aprons, mats["fender"], closed=False)
    prop.add("Treads", boards, mats["tread"], 35, closed=False)
    prop.add("Steps", steel, mats["chassis"])


# --------------------------------------------------------------- wheels
def _wheel_disc():
    """A pressed-steel wheel: a dished disc with ten chunky spokes, facing +X, about the origin."""

    def field(p):
        x, r = p[:, 0], np.hypot(p[:, 1], p[:, 2])
        a = np.arctan2(p[:, 1], p[:, 2])
        rim = np.maximum(np.abs(r - 0.262) - 0.022, np.abs(x - 0.03) - 0.085)
        lip = np.hypot(r - 0.287, x - 0.108) - 0.009
        hub = np.maximum(r - 0.105 + 0.25 * np.maximum(x - 0.04, 0), np.abs(x - 0.02) - 0.055)
        near = (a + math.pi / 10) % (math.pi / 5) - math.pi / 10
        side = np.abs(near * r) - 0.029 + 0.05 * np.maximum(r - 0.12, 0)
        dish = 0.055 - 0.035 * np.clip((r - 0.1) / 0.16, 0, 1)
        spoke = np.maximum(np.hypot(np.maximum(side, -0.018) + 0.018, np.maximum(x - dish + 0.02, 0)) - 0.02, np.maximum(r - 0.27, -x - 0.02))
        d = S.union(rim, lip, 0.006)
        d = S.union(d, spoke, 0.03)
        return S.union(d, hub, 0.02)

    disc = S.solid("TruckWheel", field, (-0.075, -0.31, -0.31), (0.13, 0.31, 0.31), 0.0075, 3000)
    return disc


def _tire(bm, at, wide, segments=64):
    """A tire about the X axis, with lugs, a rib up each side, and a flat where it stands."""
    r = WHEEL
    # From one bead to the other: (radius, across as a share of the width, lug)
    side = [(0.284, 0.36, 0), (0.3, 0.45, 0), (0.35, 0.5, 0), (0.358, 0.513, 0), (0.366, 0.498, 0), (0.402, 0.472, 1), (r - 0.002, 0.42, 1), (r, 0.18, 1), (r - 0.01, 0.15, 0), (r - 0.01, 0.07, 0), (r, 0.045, 0)]
    profile = [(q, -x, lug) for q, x, lug in side] + [(q, x, lug) for q, x, lug in reversed(side)]
    rings = []
    for k in range(segments):
        a = math.tau * k / segments
        ring = []
        for radius, x, lug in profile:
            # Lugs on the two shoulders are out of step.
            q = radius - (0.009 if lug and (k + (x < 0)) % 2 else 0)
            y, z = q * math.sin(a), q * math.cos(a)
            floor = -(WHEEL - 0.012)
            spread = 1.0
            if z < floor + 0.05:
                spread += 0.09 * (1 - max(0, z - floor) / 0.05)
                z = max(z, floor)
            ring.append(at @ Vector((x * wide * spread, y, z)))
        rings.append(ring)
    shapes.skin(bm, rings, closed=True)


def _wheels(prop, mats):
    disc = _wheel_disc()
    S.unfold(disc)
    rubber, bright, drum = bmesh.new(), bmesh.new(), bmesh.new()
    rng = random.Random(5)
    for axle, x, wide in ((FRONT_AXLE, 0.86, 0.2), (REAR_AXLE, 0.885, 0.19)):
        for s in (-1, 1):
            # The tire has sunk by the depth of its flat.
            at = Matrix.Translation((s * x, axle, WHEEL - 0.012)) @ Matrix.Rotation(0 if s > 0 else math.pi, 4, "Z")
            if axle < 0:
                at = at @ Matrix.Rotation(0.05, 4, "Z")
            _tire(rubber, at, wide)
            wheel = bpy.data.objects.new("TruckWheel", disc.data.copy())
            bpy.context.scene.collection.objects.link(wheel)
            wheel.data.transform(at @ Matrix.Rotation(rng.uniform(0, math.tau), 4, "X"))
            prop.adopt(wheel, mats["wheel"])
            hub = at @ Matrix.Rotation(math.pi / 2, 4, "Y")
            shapes.lathe(bright, [(0.074, 0.06), (0.076, 0.078), (0.072, 0.092), (0.062, 0.1), (0.056, 0.101), (0.05, 0.108), (0.03, 0.118), (0.0, 0.121)], hub, 28)
            for k in range(6):
                a = math.tau * k / 6 + 0.2
                shapes.lathe(drum, [(0.0095, 0.066), (0.0095, 0.084), (0.006, 0.09), (0.0, 0.09)], hub @ Matrix.Translation((0.09 * math.cos(a), 0.09 * math.sin(a), 0)), 6)
            shapes.lathe(drum, [(0.0, -0.05), (0.19, -0.05), (0.2, -0.04), (0.2, 0.0), (0.0, 0.0)], hub @ Matrix.Translation((0, 0, -0.02)), 20)
            if axle > 0:  # the inner of each pair
                _tire(rubber, Matrix.Translation((s * 0.665, axle, WHEEL - 0.012)), 0.18, 28)
    bpy.data.objects.remove(disc)
    prop.add("Tires", rubber, mats["tire"], 35)
    prop.add("Hubcaps", bright, mats["chrome"], 40)
    prop.add("Drums", drum, mats["chassis"], 40)


# --------------------------------------------------------------- the rest
def _chassis(prop, mats):
    steel = bmesh.new()
    for s in (-1, 1):
        rail = [(-0.03, 0), (0.03, 0), (0.03, 0.008), (-0.022, 0.012), (-0.022, 0.128), (0.03, 0.132), (0.03, 0.14), (-0.03, 0.14)]
        rings = [[Vector((s * (0.42 + x), y, 0.6 + z)) for x, z in (rail if s < 0 else rail[::-1])] for y in (-1.86, 0.9, 4.02)]
        shapes.skin(steel, rings)
        # Springs: leaves, each shorter than the last, clipped at the axle.
        for axle, long, x in ((FRONT_AXLE, 0.42, 0.45), (REAR_AXLE, 0.55, 0.5)):
            for k in range(5):
                half = long * (1 - 0.17 * k)
                rows = []
                for t in np.linspace(-1, 1, 7):
                    z = 0.455 + 0.1 * (t * half / long) ** 2 - 0.0115 * k
                    rows.append([Vector((s * x + a, axle + t * half, z + b)) for a, b in ((0.028, 0.005), (-0.028, 0.005), (-0.028, -0.005), (0.028, -0.005))])
                shapes.skin(steel, rows)
            shapes.block(steel, (s * x, axle, 0.445), (0.08, 0.09, 0.1), 0.008, segments=1)
            for end in (-1, 1):
                shapes.lathe(steel, [(0.0, -0.036), (0.018, -0.036), (0.018, 0.036), (0.0, 0.036)], Matrix.Translation((s * x, axle + end * long, 0.563)) @ Matrix.Rotation(math.pi / 2, 4, "Y"), 10)
                shapes.block(steel, (s * x, axle + end * long, 0.6), (0.03, 0.05, 0.08), 0.006, segments=1)
    rod(steel, [(-0.8, FRONT_AXLE, 0.41), (-0.62, FRONT_AXLE, 0.4), (-0.5, FRONT_AXLE, 0.37), (0.5, FRONT_AXLE, 0.37), (0.62, FRONT_AXLE, 0.4), (0.8, FRONT_AXLE, 0.41)], 0.03, 8)
    axle = Matrix.Translation((0, REAR_AXLE, 0.41)) @ Matrix.Rotation(math.pi / 2, 4, "Y")
    shapes.lathe(steel, [(0.04, -0.8), (0.045, -0.3), (0.06, -0.2), (0.12, -0.14), (0.16, -0.06), (0.165, 0.0), (0.16, 0.06), (0.12, 0.14), (0.06, 0.2), (0.045, 0.3), (0.04, 0.8)], axle, 18)
    rod(steel, [(0, -0.3, 0.55), (0, REAR_AXLE - 0.1, 0.42)], 0.035, 8)
    for y in (0.95, 1.9, 2.4, 3.4, 4.0):
        shapes.block(steel, (0, y, 0.67), (0.84, 0.06, 0.1), 0.008, segments=1)
    # The fuel tank on one side, a toolbox on the other, and the exhaust.
    tank = Matrix.Translation((0.72, 1.65, 0.56)) @ Matrix.Rotation(math.pi / 2, 4, "X")
    shapes.lathe(steel, [(0.0, -0.36), (0.13, -0.36), (0.148, -0.352), (0.15, -0.34), (0.15, -0.2), (0.155, -0.198), (0.155, -0.16), (0.15, -0.158), (0.15, 0.158), (0.155, 0.16), (0.155, 0.198), (0.15, 0.2), (0.15, 0.34), (0.148, 0.352), (0.13, 0.36), (0.0, 0.36)], tank, 24)
    shapes.lathe(steel, [(0.03, 0.14), (0.03, 0.175), (0.036, 0.177), (0.036, 0.195), (0.03, 0.2), (0.0, 0.201)], Matrix.Translation((0.76, 1.42, 0.56)) @ Matrix.Rotation(0.5, 4, "Y"), 14)
    shapes.block(steel, (-0.74, 1.6, 0.58), (0.3, 0.62, 0.26), 0.012, segments=2)
    shapes.block(steel, (-0.745, 1.6, 0.705), (0.32, 0.64, 0.02), 0.006, segments=1)
    shapes.block(steel, (-0.9, 1.6, 0.67), (0.014, 0.05, 0.07), 0.004, segments=1)
    rod(steel, smooth_line([(-0.25, 0.0, 0.5), (-0.28, 1.2, 0.5), (-0.3, 1.3, 0.5)], 3), 0.022, 8)
    shapes.lathe(steel, [(0.022, 0.0), (0.07, 0.03), (0.07, 0.6), (0.022, 0.63)], Matrix.Translation((-0.3, 1.3, 0.5)) @ Matrix.Rotation(-math.pi / 2, 4, "X"), 14)
    rod(steel, smooth_line([(-0.3, 1.9, 0.5), (-0.3, 2.35, 0.5), (-0.28, 2.6, 0.6), (-0.28, 3.1, 0.6), (-0.3, 3.4, 0.5), (-0.36, 4.1, 0.46), (-0.37, 4.28, 0.44)], 4), 0.02, 8)
    prop.add("Chassis", steel, mats["chassis"], 45, texels=0.5)
    flaps = bmesh.new()
    for s in (-1, 1):
        shell(flaps, [[Vector((s * 0.775 + u * 0.2, 3.44 + 0.03 * (1 - z), 0.17 + 0.62 * z)) for u in (1, 0.4, -0.3, -1)] for z in (0.0, 0.25, 0.6, 1.0)], 0.008)
    prop.add("Flaps", flaps, mats["tread"], 45, closed=False)


def _bumper(prop, mats):
    bright = bmesh.new()
    face = [(-0.062, 0.012), (-0.066, 0.002), (-0.05, -0.012), (-0.02, -0.02), (0.02, -0.02), (0.05, -0.012), (0.066, 0.002), (0.062, 0.012), (0.045, 0.0), (0.0, -0.008), (-0.045, 0.0)]
    rings = []
    for t in np.linspace(-1, 1, 21):
        x = t * 0.95
        turn = max(0, abs(t) - 0.86) / 0.14
        y = -2.115 + 0.045 * t * t + 0.075 * turn**2
        rings.append([Vector((x, y + b, 0.6 + a)) for a, b in face[::-1]])
    shapes.skin(bright, rings)
    for s in (-1, 1):
        # Overriders: bright horns bolted over the bar.
        rows = []
        for t in np.linspace(0, 1, 9):
            z = 0.505 + 0.21 * t
            full = math.sin(math.pi * (0.1 + 0.84 * t)) ** 0.5
            rows.append([Vector((s * 0.36 + 0.024 * full * math.cos(a), -2.118 - 0.03 * full * max(-0.4, math.sin(a)), z)) for a in (math.tau * k / 12 for k in range(12))][::-1])
        shapes.skin(bright, rows)
        shapes.bolt(bright, Matrix.Translation((s * 0.62, -2.124, 0.6)) @ shapes.FRONT, 0.011)
    prop.add("Bumper", bright, mats["bumper"], 45)
    irons = bmesh.new()
    for s in (-1, 1):
        rod(irons, [(s * 0.42, -1.75, 0.66), (s * 0.44, -1.95, 0.64), (s * 0.5, -2.08, 0.6)], 0.018, 6)
        # Headlamp stalks: each rises from a foot on the fender and forks under its bucket.
        rod(irons, smooth_line([(s * 0.64, -1.79, 0.9), (s * 0.635, -1.83, 1.0), (s * 0.625, -1.865, 1.08), (s * 0.62, -1.88, 1.135)], 3), lambda t: 0.021 - 0.007 * t, 10)
        shapes.lathe(irons, [(0.052, -0.02), (0.05, 0.006), (0.036, 0.014), (0.026, 0.03)], Matrix.Translation((s * 0.64, -1.79, 0.915)) @ Matrix.Rotation(0.45, 4, "X"), 16)
    # A bar that steadies the lamps, and the horn on it.
    rod(irons, [(-0.6, -1.86, 1.2), (-0.38, -1.8, 1.18), (0.38, -1.8, 1.18), (0.6, -1.86, 1.2)], 0.011, 8)
    prop.add("Irons", irons, mats["chassis"], 45)
    plate = bmesh.new()
    since = so_far(plate)
    shapes.skin(plate, [[Vector((x - 0.64, y, z + 0.765)) for x, z, _ in shapes.round_rect(0.155 - i, 0.078 - i, 0.012, 0, 3)] for y, i in ((-2.08, 0), (-2.0835, 0), (-2.0845, 0.0012))], cap_low=True)
    mats["lettering"].place(plate, "plate", (-0.64, -2.0845, 0.765), (1, 0, 0), (0, 0, 1), (0, -1, 0), list(plate.faces)[since[1] :])
    since = so_far(plate)
    shapes.skin(plate, [[Vector((-x + 0.55, y, z + 0.79)) for x, z, _ in shapes.round_rect(0.155 - i, 0.078 - i, 0.012, 0, 3)] for y, i in ((4.25, 0), (4.2535, 0), (4.2545, 0.0012))], cap_low=True)
    mats["lettering"].place(plate, "plate", (0.55, 4.2545, 0.79), (-1, 0, 0), (0, 0, 1), (0, 1, 0), list(plate.faces)[since[1] :])
    prop.add("Plates", plate, mats["plate"], 40)


def _lamps(prop, mats):
    bright, paint, lens = bmesh.new(), bmesh.new(), bmesh.new()
    for s in (-1, 1):
        at = Matrix.Translation((s * 0.62, -1.96, 1.25)) @ shapes.FRONT
        bucket = shapes.curve([(0.0, -0.205), (0.03, -0.2), (0.07, -0.17), (0.1, -0.115), (0.117, -0.05), (0.122, 0.0), (0.123, 0.012)], 2)
        shapes.lathe(paint, bucket, at, 28)
        shapes.lathe(bright, [(0.121, -0.006), (0.131, -0.004), (0.136, 0.006), (0.137, 0.018), (0.133, 0.03), (0.126, 0.036), (0.119, 0.034), (0.1165, 0.026), (0.1165, 0.01)], at, 32)
        shapes.lathe(lens, [(0.119, 0.02), (0.115, 0.032), (0.1, 0.045), (0.078, 0.056), (0.05, 0.064), (0.022, 0.069), (0.0, 0.07)], at, 32)
        shapes.lathe(paint, [(0.012, -0.03), (0.012, 0.02), (0.0, 0.026)], at @ Matrix.Translation((0, 0.122, -0.03)) @ Matrix.Rotation(-math.pi / 2, 4, "X"), 8)
    prop.add("LampBuckets", paint, mats["body"], 45)
    for s in (-1, 1):  # tail lamps
        at = Matrix.Translation((s * 0.83, 4.235, 0.84)) @ Matrix.Rotation(-math.pi / 2, 4, "X")
        shapes.lathe(bright, [(0.0, -0.05), (0.03, -0.045), (0.044, -0.025), (0.048, 0.0), (0.05, 0.01), (0.046, 0.017), (0.041, 0.012), (0.04, 0.004)], at, 20)
        rod(bright, [(s * 0.83, 4.1, 0.8), (s * 0.83, 4.2, 0.82)], 0.01, 6)
    prop.add("LampRims", bright, mats["chrome"], 45)
    red = bmesh.new()
    for s in (-1, 1):
        at = Matrix.Translation((s * 0.83, 4.235, 0.84)) @ Matrix.Rotation(-math.pi / 2, 4, "X")
        shapes.lathe(red, [(0.0415, 0.006), (0.04, 0.014), (0.03, 0.022), (0.015, 0.027), (0.0, 0.028)], at, 16)
    prop.add("TailGlass", red, mats["tail_glass"], 60, closed=False)
    prop.live("LampGlassTruck", lens, mats["headlamp"])
    for s in (-1, 1):
        aim = Matrix.Translation((s * 0.62, -2.05, 1.25)) @ Matrix.Rotation(math.radians(-78), 4, "X")
        prop.light(f"Headlamp{s}", "SPOT", aim, 3500, (1.0, 0.694, 0.352), spot_size=math.radians(55), spot_blend=0.6, shadow_soft_size=0.08)


def _inside(prop, mats):
    """What shows through the glass: seat, wheel, dashboard, and floor."""
    hide, dash, black = bmesh.new(), bmesh.new(), bmesh.new()
    # The seat: rolls sewn side by side, over a back that leans.
    n = 12
    for a, b, deep in (((0.18, 0.98), (0.68, 0.94), 0.07), ((0.66, 0.98), (0.8, 1.6), 0.06)):
        rows = []
        for i in range(n * 4 + 1):
            u = i / (n * 4)
            puff = abs(math.sin(math.pi * u * n)) ** 0.5
            row = []
            for t in np.linspace(-0.14, 1.14, 11):
                k = min(1, max(0, t))
                round_ = math.sqrt(max(0.0, 1 - max(0, abs(t - 0.5) - 0.5) ** 2 / 0.0197))
                y, z = a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
                out = Vector((0, -(b[1] - a[1]), b[0] - a[0])).normalized()
                along = Vector((0, b[0] - a[0], b[1] - a[1])).normalized()
                bulge = deep * round_ * (0.72 + 0.28 * puff) + 0.012 * math.sin(math.pi * k)
                row.append(Vector((-0.76 + 1.52 * u, y, z)) + out * bulge + along * (t - k) * 0.3)
            rows.append(row)
        sheet(hide, rows, flip=True)
    prop.add("Seat", hide, mats["seat"], 80, closed=False, texels=0.6)
    # The dashboard rolls down from the glass, with a cluster of dials before the driver.
    ys = [(-0.52, 1.575), (-0.42, 1.575), (-0.34, 1.565), (-0.3, 1.535), (-0.295, 1.49), (-0.31, 1.4), (-0.33, 1.34), (-0.36, 1.325)]
    sheet(dash, [[Vector((x, y + 0.05 * (abs(x) / 0.8) ** 2, z)) for y, z in ys] for x in np.linspace(-0.8, 0.8, 9)], flip=True)
    prop.add("Dash", dash, mats["door"], 60, closed=False, texels=0.6)
    dials, bright = bmesh.new(), bmesh.new()
    for x, r in ((0.37, 0.062), (0.24, 0.036), (0.5, 0.036), (-0.42, 0.045)):
        at = Matrix.Translation((x, -0.293 + 0.05 * (x / 0.8) ** 2, 1.46)) @ Matrix.Rotation(-math.pi / 2 + 0.08, 4, "X")
        shapes.lathe(bright, [(r, -0.01), (r + 0.007, 0.004), (r + 0.004, 0.009), (r - 0.002, 0.008), (r - 0.003, 0.0)], at, 20)
        shapes.lathe(dials, [(r, 0.001), (0.0, 0.0015)], at, 20)
    prop.add("Dials", dials, mats["dial"], closed=False)
    hub = Matrix.Translation((0.37, -0.115, 1.42)) @ Matrix.Rotation(-0.62, 4, "X")
    ring = [hub @ Vector((0.205 * math.cos(a), 0.205 * math.sin(a), 0)) for a in (math.tau * k / 36 for k in range(37))]
    rod(black, ring, 0.0125, 8, caps=False)
    for k in range(3):
        a = math.pi / 2 + math.tau * k / 3
        rod(bright, [hub @ Vector((0.03 * math.cos(a), 0.03 * math.sin(a), -0.03)), hub @ Vector((0.2 * math.cos(a), 0.2 * math.sin(a), 0))], 0.0065, 6)
    shapes.lathe(black, [(0.0, 0.0), (0.028, -0.002), (0.036, -0.014), (0.034, -0.04), (0.02, -0.06), (0.019, -0.5), (0.0, -0.5)], hub, 16)
    rod(black, smooth_line([(0.02, 0.0, 0.8), (0.03, -0.02, 1.0), (0.05, 0.03, 1.16)], 3), 0.009, 6)
    shapes.lathe(black, shapes.curve([(0.0, -0.02), (0.02, -0.014), (0.026, 0.004), (0.018, 0.02), (0.0, 0.026)], 2), Matrix.Translation((0.05, 0.035, 1.17)), 12)
    prop.add("Steering", black, mats["bakelite"], 45, texels=0.7)
    prop.add("Spokes", bright, mats["chrome"], 45, texels=0.7)
    floor = bmesh.new()
    sheet(floor, [[Vector((x, y, 0.8)) for x in (-0.8, 0.8)] for y in (-0.5, 0.9)])
    sheet(floor, [[Vector((x, 0.17, z)) for x in (-0.8, 0.8)] for z in (0.8, 1.0)])
    prop.add("Floor", floor, mats["lining"], closed=False, texels=0.3)


# ----------------------------------------------------------- the bed and load
def _bed(prop, mats):
    wood, iron, painted = bmesh.new(), bmesh.new(), bmesh.new()
    count = 10
    wide = 1.9 / count
    for k in range(count):
        x = -0.95 + wide * (k + 0.5)
        plank(wood, (x, BED_FRONT + 0.01, BED_TOP - 0.02), (x, BED_BACK - 0.012, BED_TOP - 0.02), wide - 0.008, 0.04, (0, 0, 1), 100 + k, 0.005, mids=3, bow=0.003)
        for y in np.linspace(BED_FRONT + 0.12, BED_BACK - 0.12, 5):
            nail(iron, (x + (0.02 if k % 2 else -0.02), y, BED_TOP), (0, 0, 1), 0.008)
    for y in np.linspace(BED_FRONT + 0.12, BED_BACK - 0.12, 6):
        plank(wood, (-0.95, y, 0.9), (0.95, y, 0.9), 0.07, 0.09, (0, 0, 1), 130 + round(y * 10), 0.005, texels=0.5)
    for s in (-1, 1):
        plank(wood, (s * 0.42, BED_FRONT, 0.8), (s * 0.42, BED_BACK, 0.8), 0.07, 0.11, (0, 0, 1), 141 + s, 0.005, texels=0.4)
    # A steel channel around the edge.
    channel = [(0.0, -0.075), (0.014, -0.075), (0.016, -0.07), (0.016, -0.006), (0.012, 0.0), (0.0, 0.0)]
    line = [Vector((x, y, BED_TOP + 0.004)) for x, y in ((-0.955, BED_FRONT), (0.955, BED_FRONT), (0.955, BED_BACK), (-0.955, BED_BACK))]
    for a, b in zip(line, line[1:] + line[:1]):
        out = (b - a).normalized().cross(Vector((0, 0, 1)))
        shapes.skin(iron, [[p + out * h + Vector((0, 0, v)) for h, v in channel] for p in (a - (b - a).normalized() * 0.012, b + (b - a).normalized() * 0.012)])
    # Stakes in their pockets, and the slats between them.
    top = 1.56
    for s in (-1, 1):
        for k, y in enumerate(np.linspace(BED_FRONT + 0.06, BED_BACK - 0.06, 5)):
            plank(painted, (s * 0.93, y, 0.93), (s * 0.93, y, top), 0.07, 0.036, (s, 0, 0), 150 + k + 7 * s, 0.004)
            shapes.block(iron, (s * 0.973, y, 0.985), (0.012, 0.1, 0.085), 0.004, segments=1)
            for dy in (-0.036, 0.036):
                nail(iron, (s * 0.979, y + dy, 0.985), (s, 0, 0), 0.008)
        for k, z in enumerate((1.14, 1.31, 1.49)):
            plank(painted, (s * 0.96, BED_FRONT + 0.0, z), (s * 0.96, BED_BACK, z), 0.105, 0.022, (s, 0, 0), 170 + k + 5 * s, 0.004, mids=4, bow=0.006)
            for y in np.linspace(BED_FRONT + 0.06, BED_BACK - 0.06, 5):
                nail(iron, (s * 0.971, y, z + 0.02), (s, 0, 0), 0.008)
    # The headboard guards the cab, and the tail rack holds the load.
    for y, zs, face in ((BED_FRONT + 0.02, (1.14, 1.31, 1.49, 1.66), -1), (BED_BACK - 0.025, (1.14, 1.31), 1)):
        for x in (-0.86, -0.3, 0.3, 0.86):
            plank(painted, (x, y, BED_TOP), (x, y, zs[-1] + 0.06), 0.06, 0.034, (0, face, 0), 190 + round(x * 10) + face, 0.004)
        for k, z in enumerate(zs):
            plank(painted, (-0.915, y + face * 0.028, z), (0.915, y + face * 0.028, z), 0.105, 0.022, (0, face, 0), 200 + k + 6 * face, 0.004, mids=3, bow=0.005)
            for x in (-0.86, -0.3, 0.3, 0.86):
                nail(iron, (x, y + face * 0.039, z + 0.015), (0, face, 0), 0.008)
    prop.add("Deck", wood, mats["deck"])
    prop.add("Stakes", painted, mats["stake"])
    prop.add("BedIron", iron, mats["chassis"], 45)


def _load(prop, mats):
    """Crates and barrels, and a tarpaulin roped over the tall stack at the back."""
    wood, nails = bmesh.new(), bmesh.new()
    floor = BED_TOP + 0.003
    stacks = [((-0.5, 1.45, floor), (0.72, 0.6, 0.55), 0.04, "pears"), ((0.52, 1.92, floor), (0.62, 0.66, 0.5), -0.05, "eggs2"), ((-0.42, 1.5, floor + 0.57), (0.55, 0.45, 0.36), 0.16, "eggs2")]
    for k, (at, size, turn, name) in enumerate(stacks):
        m = Matrix.Translation(at) @ Matrix.Rotation(turn, 4, "Z")
        since = so_far(wood)
        crate(wood, nails, m, size, 4 if size[2] > 0.4 else 3, 81 + k)
        faces = list(wood.faces)[since[1] :]
        for out, right, reach in (((0, 1, 0), (-1, 0, 0), size[1] / 2), ((-1, 0, 0), (0, -1, 0), size[0] / 2), ((1, 0, 0), (0, 1, 0), size[0] / 2)):
            mats["lettering"].place(wood, name, m @ (Vector(out) * reach + Vector((0, 0, size[2] * 0.5))), m.to_3x3() @ Vector(right), (0, 0, 1), m.to_3x3() @ Vector(out), faces)
    prop.add("Crates", wood, mats["crate"])
    prop.add("CrateNails", nails, mats["hoop"])
    cask(prop, Matrix.Translation((0.5, 1.4, floor)) @ Matrix.Diagonal((0.72, 0.72, 0.74, 1)), mats, 61)
    cask(prop, Matrix.Translation((-0.56, 2.2, floor)) @ Matrix.Rotation(1.0, 4, "Z"), mats, 62)
    potato_sack(prop, Matrix.Translation((0.52, 1.95, floor + 0.52)) @ Matrix.Rotation(1.7, 4, "Z") @ Matrix.Diagonal((0.85, 0.85, 0.62, 1)), mats, 63, 0.16)

    # The covered stack: only its shape matters, under the canvas.
    boxes = [((-0.4, 3.12, floor + 0.34), (0.84, 0.84, 0.68)), ((0.43, 3.2, floor + 0.28), (0.76, 0.76, 0.56)), ((-0.16, 3.1, floor + 0.82), (0.8, 0.6, 0.3))]

    def field(p):
        d = p[:, 2] - floor - 0.002
        for middle, size in boxes:
            d = np.minimum(d, S.rounded_box(p, middle, size, 0.03))
        return d

    rows, cols = 44, 46
    grid = np.zeros((rows, cols, 3))
    grid[..., 0] = np.linspace(-1.36, 1.36, cols)[None]
    grid[..., 1] = np.linspace(1.98, 4.32, rows)[:, None]
    grid[..., 2] = floor + 1.02
    settled = hang(grid, np.zeros((rows, cols), bool), field, rounds=170, weight=0.002, stiff=0.04, slack=1.015, seed=4)
    # It is tucked inside the rack.
    settled[..., 0] = np.clip(settled[..., 0], -0.9, 0.9)
    settled[..., 1] = np.clip(settled[..., 1], 2.0, BED_BACK - 0.06)
    tarp = bmesh.new()
    shell(tarp, settled, 0.005, 0.3)
    fiber = tarp.verts.layers.float_vector.new("grain")
    tarp.verts.ensure_lookup_table()
    for v in tarp.verts:
        v[fiber] = (v.co.x + v.co.z * 0.5, v.co.y - v.co.z * 0.5, 0)
    prop.add("Tarp", tarp, mats["tarp"], 180, closed=False)
    ropes = bmesh.new()

    def over(x0, y0, x1, y1, seed):
        """A rope pulled tight over the canvas between two rails."""
        line = []
        for t in np.linspace(0, 1, 40):
            x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            near = ((settled[..., 0] - x) ** 2 + (settled[..., 1] - y) ** 2 < 0.0055)
            line.append([x, y, max(settled[..., 2][near].max() if near.any() else 0, 1.0)])
        # Tight: the line is the hull over what it crosses.
        line[0][2] = line[-1][2] = 1.49
        high = np.array(line)
        for i in range(1, 39):
            for a in range(i):
                for b in range(i + 1, 40):
                    t = (i - a) / (b - a)
                    high[i, 2] = max(high[i, 2], high[a, 2] + (high[b, 2] - high[a, 2]) * t)
        high[:, 2] += 0.009
        rope(ropes, [Vector(p) for p in high[::2]] + [Vector(high[-1])], 0.0075, seed, 5, 0.12)
        for end, s in ((high[0], x0), (high[-1], x1)):
            s = math.copysign(1, s)
            for k in range(4):
                middle = Vector((s * 0.962, end[1] + (k - 1.5) * 0.017, 1.49))
                rope(ropes, [middle + Vector((0.021 * math.cos(a), 0, 0.062 * math.sin(a))) for a in np.linspace(0, math.tau, 11)], 0.0075, seed + k, 5, 0.2)
            rope(ropes, [Vector((s * 0.985, end[1], 1.44)), Vector((s * 0.99, end[1] + 0.02, 1.32)), Vector((s * 0.988, end[1] - 0.01, 1.2))], 0.0075, seed + 9)

    over(-0.96, 2.86, 0.96, 3.02, 1)
    over(-0.96, 3.4, 0.96, 3.5, 2)
    over(-0.96, 3.35, 0.96, 2.9, 3)
    prop.add("Ropes", ropes, mats["hemp"], 80, closed=False)


def _letter(mats):
    """The firm's name on the doors, and the plates and crates. All of it is made up."""
    letters = mats["lettering"]
    letters.design("firm", 0.82, 0.5, [("Pellam & Dray", "Pacifico", 0.2, 0, 0.1, 0), ("HAULAGE", "Teko", 0.17, 0, -0.07, 0), ("CANAL STREET", "Teko", 0.085, 0, -0.18, 0)], [(-0.34, -0.22, -0.075, -0.068, 0), (0.22, 0.34, -0.075, -0.068, 0)])
    letters.design("plate", 0.31, 0.156, [("27C·418", "Teko", 0.125, 0, -0.012, 0), ("COMMERCIAL", "Teko", 0.03, 0, 0.058, 0)])
    letters.design("pears", 0.56, 0.36, [("BARTLOW", "Teko", 0.1, 0, 0.1, 0), ("PEARS", "Teko", 0.18, 0, -0.03, 0)], [(-0.2, 0.2, -0.14, -0.13, 0)])
    letters.design("eggs2", 0.44, 0.3, [("FRAGILE", "Teko", 0.14, 0, 0.045, 1), ("THIS SIDE UP", "Teko", 0.075, 0, -0.07, 1)])


def truck(at, turn, mats):
    prop = Prop("Truck", at, turn)
    _letter(mats)
    glass = _cab(prop, mats)
    _hood(prop, mats)
    _fenders(prop, mats)
    _wheels(prop, mats)
    _chassis(prop, mats)
    _bumper(prop, mats)
    _lamps(prop, mats)
    _inside(prop, mats)
    _bed(prop, mats)
    _load(prop, mats)
    prop.live("Glass_Truck", glass, mats["window"], "Glass")
    viewers = [Vector((x, y, z)) for z in (0.95, 1.7, 3.0) for x, y in ((0, -5), (-2.5, -4.5), (2.5, -4.5), (-4, -2.5), (4, -2.5), (-4, 0), (4, 0), (-4, 2), (4, 2), (-4, 4), (4, 4), (-3, 6.5), (3, 6.5), (0, 7.5))]
    return prop.finish(viewers)
