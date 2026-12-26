"""The gumball machine: an original art deco design in cast iron, enamel, and brass.

It is sized for gumball-scene.ts, which puts the name plate, the crank, the
chute, the tray, and the gum where this puts their fittings. It stands at the
origin and faces -Y.
"""

import math

import bmesh
import bpy
import materials as M
import numpy as np
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

GLOBE_Z = 2.15
GLOBE_RADIUS = 0.55
GUM_RADIUS = 0.058
GUMS = 330
CRANK = (0, -0.44, 1.24)


# ----------------------------------------------------------------- materials
def make_materials():
    return {
        "enamel": M.worn("Enamel", "#6e120f", "#77706a", coat_rough=0.16, metal_rough=0.34, chips=0.36, tarnish="#24080a", tarnish_amount=0.75, rust=0.75),
        "iron": M.worn("CastIron", "#1d1b1d", "#5d5854", coat_rough=0.36, metal_rough=0.42, chips=0.32, tarnish="#0c0a0a", tarnish_amount=0.6, rust=1.0),
        "brass": M.worn("WornBrass", "#c08a3e", "#e2b468", coat_rough=0.23, metal_rough=0.14, chips=0.3, tarnish="#3a2a12", tarnish_amount=0.72, coat_metal=1.0, rust=0.0),
        "nickel": M.worn("WornNickel", "#a39c92", "#d8d2c8", coat_rough=0.17, metal_rough=0.12, chips=0.3, tarnish="#26211c", tarnish_amount=0.85, coat_metal=1.0, rust=0.15),
        "bronze": M.worn("Bronze", "#7c5224", "#d6a052", coat_rough=0.27, metal_rough=0.16, chips=0.38, tarnish="#14160f", tarnish_amount=1.0, coat_metal=1.0, rust=0.0),
        "cream": M.worn("CreamEnamel", "#cfc2a0", "#77706a", coat_rough=0.13, metal_rough=0.35, chips=0.27, tarnish="#5b4a30", tarnish_amount=0.7, rust=0.8),
        # A thin plate is all edge to the wear, so its paint holds on better.
        "badge": M.worn("BadgeEnamel", "#eadfbf", "#77706a", coat_rough=0.15, metal_rough=0.35, chips=-0.7, tarnish="#8a744c", tarnish_amount=0.3, rust=0.4),
        "price": M.worn("PriceEnamel", "#8c1410", "#77706a", coat_rough=0.15, metal_rough=0.35, chips=-1.0, tarnish="#4a0c0a", tarnish_amount=0.3, rust=0.0),
        "banner": M.worn("BannerEnamel", "#6e120f", "#77706a", coat_rough=0.16, metal_rough=0.34, chips=-0.42, tarnish="#24080a", tarnish_amount=0.75, rust=0.75),
        "hole": M.simple("MachineHole", "#050404", 0.7),
    }


# --------------------------------------------------------------- the gumballs
def pack_gums():
    """Settles the gumballs into the globe under their own weight: each falls, then
    neighbors, glass, and floor push it clear until nothing overlaps."""
    rng = np.random.default_rng(7)
    room = GLOBE_RADIUS - 0.012 - GUM_RADIUS
    floor = 1.785 - GLOBE_Z + GUM_RADIUS
    at = rng.normal(0, 0.24, (GUMS, 3))
    at[:, 2] = rng.uniform(floor, 0.5, GUMS)
    for step in range(420):
        at[:, 2] -= 0.0065 * max(0.0, 1 - step / 300)
        for _ in range(2):
            gap = at[:, None] - at[None]
            far = np.linalg.norm(gap, axis=2) + np.eye(GUMS)
            push = np.maximum(2 * GUM_RADIUS - far, 0) * (1 - np.eye(GUMS))
            at += (gap / far[..., None] * push[..., None]).sum(axis=1) * 0.38
            away = np.linalg.norm(at, axis=1, keepdims=True)
            at *= np.minimum(1, room / np.maximum(away, 1e-6))
            at[:, 2] = np.maximum(at[:, 2], floor)
    return at + (0, 0, GLOBE_Z)


# ------------------------------------------------------------------ the crest
def _beast(p):
    """The horned beast's head, sculpted in one piece."""
    x = np.abs(p[:, 0])
    q = np.stack([x, p[:, 1], p[:, 2]], axis=1)
    d = S.ellipsoid(q, (0, 0.0, 2.955), (0.128, 0.1, 0.135))
    d = S.union(d, S.ellipsoid(q, (0.088, -0.045, 2.925), (0.05, 0.05, 0.036)), 0.04)  # cheekbones
    d = S.union(d, S.ellipsoid(q, (0, -0.1, 2.885), (0.062, 0.075, 0.05)), 0.045)  # muzzle
    d = S.union(d, S.ellipsoid(q, (0, -0.05, 2.822), (0.066, 0.06, 0.034)), 0.02)  # jaw
    d = S.union(d, S.capsule(q, (0.012, -0.112, 2.982), (0.115, -0.066, 3.036), 0.02, 0.013), 0.018)  # brow
    d = S.union(d, S.capsule(q, (0, -0.1, 3.0), (0, -0.168, 2.915), 0.013, 0.021), 0.024)  # nose
    d = S.union(d, S.ellipsoid(q, (0.021, -0.166, 2.906), (0.018, 0.017, 0.014)), 0.01)
    d = S.subtract(d, S.ellipsoid(q, (0.019, -0.187, 2.901), (0.0075, 0.014, 0.0055)), 0.005)  # nostrils
    d = S.subtract(d, S.ellipsoid(q, (0.058, -0.112, 2.968), (0.03, 0.03, 0.017)), 0.012)  # sockets
    d = S.union(d, S.capsule(q, (0.03, -0.103, 2.949), (0.09, -0.083, 2.956), 0.0075, 0.006), 0.008)  # lower lids
    for k in range(3):  # furrows over the muzzle
        z = 2.94 + k * 0.012
        d = S.subtract(d, S.capsule(q, (0.0, -0.148 + k * 0.012, z), (0.04, -0.128 + k * 0.012, z + 0.012), 0.0035), 0.005)
    # A snarling mouth, with teeth.
    d = S.subtract(d, S.capsule(q, (0.0, -0.162, 2.861), (0.062, -0.084, 2.856), 0.0135, 0.011), 0.005)
    for tx, ty, long, r in ((0.012, -0.16, 0.017, 0.006), (0.03, -0.149, 0.034, 0.0085), (0.047, -0.126, 0.018, 0.006), (0.058, -0.104, 0.015, 0.0055)):
        d = S.union(d, S.capsule(q, (tx, ty, 2.876), (tx * 0.97, ty - 0.003, 2.876 - long), r, 0.0012), 0.003)
    for tx, ty, long, r in ((0.02, -0.148, 0.018, 0.006), (0.04, -0.129, 0.026, 0.0075)):
        d = S.union(d, S.capsule(q, (tx, ty, 2.84), (tx, ty - 0.004, 2.84 + long), r, 0.0012), 0.003)
    for k in range(4):  # a beard of locks
        a = 0.012 + k * 0.022
        d = S.union(d, S.capsule(q, (a, -0.07 + k * 0.012, 2.815), (a * 1.25, -0.078 + k * 0.014, 2.752 + k * 0.014), 0.014, 0.0035), 0.009)
    # Ears, and horns that sweep out, back, and up, ringed along their length.
    d = S.union(d, S.capsule(q, (0.118, 0.0, 2.975), (0.19, -0.012, 2.945), 0.022, 0.005), 0.016)
    last, thick = None, None
    for k in range(19):
        t = k / 18
        a = -0.45 + t * 3.55
        spot = (0.185 + 0.098 * math.sin(a) + 0.028 * t, 0.012 - 0.075 * math.sin(t * math.pi), 3.085 - 0.092 * math.cos(a) + 0.03 * t)
        wide = 0.041 * (1 - t) ** 0.75 + 0.0045
        if last is not None:
            d = S.union(d, S.capsule(q, last, spot, thick, wide), 0.004)
        else:
            d = S.union(d, S.capsule(q, (0.085, -0.01, 3.03), spot, 0.04, wide), 0.02)
        if 0 < k < 16:
            d = S.union(d, S.ellipsoid(q, spot, (wide * 1.12, wide * 1.12, wide * 1.12)), 0.003)
        last, thick = spot, wide
    # A smaller pair on the forehead, and a ridge between them.
    d = S.union(d, S.capsule(q, (0.045, -0.055, 3.06), (0.066, -0.085, 3.125), 0.016, 0.003), 0.012)
    for k in range(4):
        d = S.union(d, S.ellipsoid(q, (0, -0.075 + k * 0.03, 3.04 + k * 0.02), (0.011, 0.02, 0.022)), 0.01)
    return d


def _crest(add, mats):
    beast = S.solid("MachineBeast", _beast, (-0.36, -0.22, 2.72), (0.36, 0.13, 3.25), 0.0042, 34_000, lambda p: S.noise(p, 0.02, 2, 5) * 0.0009)
    beast.data.materials.append(mats["bronze"])
    parts = [beast]
    # A sunburst of rays behind the head, long and short by turns.
    bm = bmesh.new()
    for k in range(13):
        a = math.radians(-78 + k * 13)
        long = (0.47, 0.37, 0.42)[0 if k % 2 == 0 else 1] - 0.06 * abs(math.sin(a)) ** 2
        at = Matrix.Translation((0, 0.075, 2.74)) @ Matrix.Rotation(a, 4, "Y")
        # Each widens as it goes, to a pointed tip, with a faceted ridge down the middle.
        rings = []
        for t, wide in ((0.0, 0.3), (0.5, 0.62), (0.9, 0.95), (0.93, 1.0), (0.95, 0.96), (0.985, 0.55), (1.0, 0.12)):
            half, z, back = 0.036 * wide, t * long, 0.014 + 0.004 * (k % 2)
            face = -0.008 + 0.004 * (k % 2)
            rings.append([at @ Vector(v) for v in ((half - 0.003, back, z), (-half + 0.003, back, z), (-half, back - 0.004, z), (-half, face + 0.003, z), (-half + 0.003, face, z), (-half * 0.52, face - 0.002, z), (0, face - 0.017 * min(1.0, wide), z), (half * 0.52, face - 0.002, z), (half - 0.003, face, z), (half, face + 0.003, z), (half, back - 0.004, z))])
        shapes.skin(bm, rings)
        shapes.lathe(bm, shapes.curve([(0.0, -0.008), (0.017, -0.004), (0.021, 0.004), (0.012, 0.014), (0.0, 0.017)], 3), at @ Matrix.Translation((0, 0, long + 0.004)), 14)
    parts.append(add("MachineRays", bm, mats["brass"]))

    # The banner below: a bent plate with its ends folded back, and raised lettering.
    def bend(v):
        a = v.x / 0.36
        return Vector((math.sin(a) * 0.36, v.y - 0.105 - 0.05 * math.cos(a), v.z + 2.742 + (1 - math.cos(a)) * 0.13))

    bm = bmesh.new()
    n = 28
    section = [(-0.05, 0.0), (-0.054, -0.006), (-0.05, -0.012), (-0.04, -0.0125), (-0.037, -0.009), (0.037, -0.009), (0.04, -0.0125), (0.05, -0.012), (0.054, -0.006), (0.05, 0.0)]
    shapes.skin(bm, [[bend(Vector((-0.27 + 0.54 * i / n, y, z))) for z, y in section] for i in range(n + 1)])
    for side in (-1, 1):
        shapes.skin(bm, [[bend(Vector((side * (0.235 + 0.09 * i / 6), y + 0.02 + 0.012 * math.sin(i * 0.9), z * (1 - 0.04 * i / 6) - 0.022))) for z, y in section] for i in range(7)])
    parts.append(add("MachineBanner", bm, mats["banner"]))
    return parts, bend


# --------------------------------------------------------------- the machine
def _foot_and_column(add, mats):
    parts = []
    # The foot: one casting that sweeps up from the ground through an ogee.
    bm = bmesh.new()
    shapes.molding(bm, [
        (0.5, 0.5, 0.09, -0.06), (0.5, 0.5, 0.09, 0.05), (0.496, 0.496, 0.088, 0.062), (0.484, 0.484, 0.084, 0.07),
        (0.455, 0.455, 0.08, 0.072), (0.447, 0.447, 0.08, 0.078), (0.444, 0.444, 0.08, 0.09), (0.444, 0.444, 0.08, 0.125),
        (0.44, 0.44, 0.08, 0.137), (0.43, 0.43, 0.08, 0.145), (0.41, 0.41, 0.08, 0.15), (0.385, 0.385, 0.08, 0.16),
        (0.362, 0.362, 0.08, 0.178), (0.345, 0.345, 0.08, 0.202), (0.335, 0.335, 0.08, 0.23), (0.331, 0.331, 0.08, 0.262),
        (0.329, 0.329, 0.08, 0.288), (0.322, 0.322, 0.08, 0.3), (0.31, 0.31, 0.08, 0.306),
    ])
    parts.append(add("MachineFoot", bm, mats["iron"]))
    bm = bmesh.new()
    shapes.molding(bm, [(0.316, 0.316, 0.08, 0.3), (0.324, 0.324, 0.08, 0.306), (0.328, 0.328, 0.08, 0.316), (0.324, 0.324, 0.08, 0.326), (0.31, 0.31, 0.08, 0.333), (0.27, 0.27, 0.08, 0.336)])
    for sx in (-1, 1):
        for sy in (-1, 1):
            shapes.bolt(bm, Matrix.Translation((sx * 0.415, sy * 0.415, 0.146)) @ Matrix.Rotation(0.4 * sx + sy, 4, "Z"), 0.016)
    parts.append(add("MachineFootTrim", bm, mats["brass"]))

    # The column: sixteen flutes that die into its flared ends.
    def flute(a, t):
        depth = min(1, max(0, (t - 0.14) / 0.08)) * min(1, max(0, (0.88 - t) / 0.08))
        depth = depth * depth * (3 - 2 * depth)
        hollow = abs(math.sin(a * 8)) ** 0.7
        return 1 - 0.085 * depth * hollow

    bm = bmesh.new()
    outline = shapes.curve([(0.285, 0.33), (0.283, 0.35), (0.25, 0.385), (0.226, 0.44), (0.215, 0.56), (0.215, 0.68), (0.226, 0.77), (0.255, 0.82), (0.295, 0.842), (0.3, 0.86)], 7)
    shapes.lathe(bm, outline, None, 192, flute)
    parts.append(add("MachineColumn", bm, mats["enamel"]))
    # The price, on an enamel shield.
    bm = bmesh.new()
    shapes.lathe(bm, [(0.0, -0.03), (0.095, -0.03), (0.095, 0.004), (0.0915, 0.0095), (0.086, 0.0095), (0.083, 0.005), (0.08, 0.004), (0.0, 0.006)], Matrix.Translation((0, -0.222, 0.6)) @ shapes.FRONT, 64)
    parts.append(add("MachinePrice", bm, mats["badge"]))
    bm = bmesh.new()
    shapes.lathe(bm, [(0.094, -0.03), (0.106, -0.03), (0.107, 0.004), (0.103, 0.011), (0.097, 0.012), (0.094, 0.006), (0.094, -0.03)], Matrix.Translation((0, -0.222, 0.6)) @ shapes.FRONT, 64)
    parts.append(add("MachinePriceRim", bm, mats["brass"]))
    return parts


def _coin_box(add, mats):
    parts = []
    bm = bmesh.new()
    r = 0.055
    shapes.molding(bm, [
        (0.29, 0.29, 0.05, 0.84), (0.34, 0.34, 0.05, 0.846), (0.385, 0.385, r, 0.858), (0.405, 0.405, r, 0.876), (0.411, 0.411, r, 0.9),
        (0.411, 0.411, r, 0.92), (0.406, 0.406, r, 0.932), (0.394, 0.394, r, 0.94), (0.386, 0.39, r, 0.944), (0.38, 0.388, r, 0.952),
        (0.38, 0.388, r, 0.96), (0.38, 0.388, r, 1.58), (0.382, 0.39, r, 1.588), (0.39, 0.394, r, 1.594), (0.404, 0.404, r, 1.6),
        (0.412, 0.412, r, 1.612), (0.412, 0.412, r, 1.632), (0.405, 0.405, r, 1.645), (0.39, 0.39, r, 1.652), (0.3, 0.3, r, 1.664),
    ])
    # The door: a raised panel on the front, its corners rounded.
    shapes.skin(bm, [[Vector((x, -y, z + 1.262)) for x, z, _ in shapes.round_rect(hx, hz, rr, 0, 7)] for hx, hz, rr, y in ((0.338, 0.292, 0.03, 0.38), (0.338, 0.292, 0.03, 0.394), (0.3355, 0.2895, 0.0285, 0.3985), (0.331, 0.285, 0.026, 0.4))])
    # Speed lines around the sides: three stepped shells, as on a streamlined car.
    for sx in (-1, 1):
        for k in range(3):
            shapes.block(bm, (sx * (0.385 + k * 0.024), 0.0, 1.262), (0.06, 0.54 - k * 0.13, 0.5 - k * 0.12), 0.024, None, 5)
    parts.append(add("MachineBox", bm, mats["enamel"]))

    bm = bmesh.new()
    for z, half in ((0.9, 0.411), (1.622, 0.412)):
        shapes.molding(bm, [(half - 0.01, half - 0.01, r, z - 0.0095), (half + 0.002, half + 0.002, r, z - 0.0085), (half + 0.0065, half + 0.0065, r, z - 0.004), (half + 0.0065, half + 0.0065, r, z + 0.004), (half + 0.002, half + 0.002, r, z + 0.0085), (half - 0.01, half - 0.01, r, z + 0.0095)])
    for sx in (-1, 1):
        for k in range(3):  # brass strips along each shell's crest
            shapes.block(bm, (sx * (0.416 + k * 0.024), 0, 1.262), (0.008, 0.012, 0.44 - k * 0.12), 0.0035)
    # The name plate's frame: plate 0.66 by 0.2, its face at y = -0.425.
    shapes.frame(bm, 0.33, 0.1, 0.008, [(-0.007, 0.39), (-0.007, 0.428), (-0.003, 0.434), (0.004, 0.437), (0.011, 0.434), (0.015, 0.426), (0.018, 0.418), (0.022, 0.414), (0.022, 0.39)], Matrix.Translation((0, 0, 1.47)))
    for sx in (-1, 1):
        for z in (1.0, 1.335):
            shapes.screw(bm, Matrix.Translation((sx * 0.308, -0.4, z)) @ shapes.FRONT, 0.0095, 0.5 + sx + z)
    parts.append(add("MachineTrim", bm, mats["brass"]))

    # Behind the name plate, so its frame isn't hollow from the side.
    bm = bmesh.new()
    shapes.block(bm, (0, -0.405, 1.47), (0.655, 0.03, 0.195), 0.002)
    parts.append(add("MachinePlateBack", bm, mats["hole"]))
    return parts


def _coin_works(add, mats):
    """The dial the crank turns on, the coin slot, and the lock."""
    parts = []
    hub = Matrix.Translation((0, -0.398, 1.24)) @ shapes.FRONT
    bm = bmesh.new()
    shapes.lathe(bm, [(0.0, 0.0), (0.112, 0.0), (0.1125, 0.004), (0.11, 0.009), (0.104, 0.0115), (0.099, 0.0095), (0.096, 0.007), (0.066, 0.008), (0.063, 0.0105), (0.059, 0.012), (0.055, 0.011), (0.052, 0.009), (0.0, 0.01)], hub, 96)
    # Ticks around the dial.
    for k in range(24):
        a = 2 * math.pi * k / 24
        shapes.block(bm, (0.081, 0, 0.0085), (0.016 if k % 6 else 0.024, 0.0032, 0.004), 0.0011, hub @ Matrix.Rotation(a, 4, "Z"), 2)
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        shapes.screw(bm, hub @ Matrix.Translation((0.081 * math.cos(a), 0.081 * math.sin(a), 0.0075)), 0.0065, a * 1.7)
    # The coin slot's housing, right of the dial, and the lock, left.
    slot = Matrix.Translation((0.232, -0.398, 1.255)) @ shapes.FRONT
    shapes.block(bm, (0, 0, 0.008), (0.066, 0.125, 0.03), 0.009, slot, 4)
    shapes.block(bm, (0, 0.012, 0.021), (0.034, 0.078, 0.016), 0.006, slot, 3)
    for z in (-0.049, 0.054):
        shapes.screw(bm, slot @ Matrix.Translation((0, z, 0.0225)), 0.005, z * 40)
    lock = Matrix.Translation((-0.242, -0.398, 1.255)) @ shapes.FRONT
    shapes.lathe(bm, [(0.031, 0.0), (0.031, 0.005), (0.028, 0.009), (0.022, 0.01), (0.0205, 0.016), (0.0185, 0.0185), (0.0, 0.0185)], lock, 40)
    parts.append(add("MachineWorks", bm, mats["nickel"]))
    bm = bmesh.new()
    shapes.block(bm, (0, 0.012, 0.027), (0.0048, 0.052, 0.006), 0.001, slot, 1)
    shapes.block(bm, (0, -0.003, 0.0165), (0.0034, 0.013, 0.006), 0.0008, lock, 1)
    shapes.lathe(bm, [(0.004, 0.013), (0.004, 0.0195), (0.0, 0.0195)], lock @ Matrix.Translation((0, 0.004, 0)), 14)
    parts.append(add("MachineSlots", bm, mats["hole"]))
    return parts


def _chute(add, mats):
    """The spout the gum rolls out of, and the cup that catches it, cast in one."""

    def field(p):
        # A hood with a round top over the mouth.
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        arch = np.hypot(x, np.maximum(z - 1.03, 0)) - 0.108
        arch = np.maximum(arch, 0.93 - z)
        hood = np.maximum(arch, np.maximum(-0.49 - y + 0.3 * np.maximum(z - 1.03, 0), y + 0.37))
        # The cup: half round in front.
        plan = np.hypot(x, np.minimum(y + 0.575, 0)) - 0.142
        cup = np.maximum(plan, np.maximum(0.905 - z, z - 0.985 - 0.09 * np.maximum(y + 0.6, 0)))
        cup = np.maximum(cup, y + 0.38)
        d = S.union(hood, cup, 0.022)
        # A bead around the cup's lip and the mouth.
        lip = np.hypot(plan + 0.004, z - 0.982 - 0.09 * np.maximum(y + 0.6, 0)) - 0.0085
        d = S.union(d, np.maximum(lip, y + 0.47), 0.006)
        ring = np.hypot(np.hypot(x, np.maximum(z - 1.03, 0)) - 0.092, y + 0.49) - 0.0085
        d = S.union(d, np.maximum(ring, 0.985 - z), 0.006)
        hollow = S.ellipsoid(p, (0, -0.565, 0.995), (0.126, 0.132, 0.062))
        mouth = np.maximum(np.hypot(x, np.maximum(z - 1.03, 0)) - 0.081, np.maximum(0.955 - z, y + 0.41))
        mouth = np.maximum(mouth, -0.7 - y)
        return S.subtract(S.subtract(d, hollow, 0.012), mouth, 0.006)

    cup = S.solid("MachineChute", field, (-0.17, -0.74, 0.88), (0.17, -0.36, 1.16), 0.0034, 16_000)
    cup.data.materials.append(mats["brass"])
    # The flap at the back of the mouth, hung from a pin.
    bm = bmesh.new()
    shapes.block(bm, (0, -0.43, 1.035), (0.158, 0.006, 0.15), 0.0025, None, 2)
    for k in range(3):
        shapes.block(bm, (0, -0.4345, 1.0 + k * 0.026), (0.12, 0.004, 0.008), 0.0018, None, 2)
    return [cup, add("MachineFlap", bm, mats["nickel"])]


def _globe_fittings(add, mats):
    parts = []
    bm = bmesh.new()
    seat = shapes.curve([(0.32, 1.65), (0.345, 1.654), (0.36, 1.668), (0.372, 1.69), (0.402, 1.708), (0.43, 1.722), (0.439, 1.742), (0.434, 1.762), (0.424, 1.772), (0.42, 1.782), (0.409, 1.79), (0.402, 1.786), (0.4, 1.775)], 5)
    # Gadroons: the lobes around a silver bowl.
    shapes.lathe(bm, seat, None, 240, lambda a, t: 1 + 0.02 * max(0.0, 1 - abs(t - 0.4) / 0.17) * (abs(math.cos(a * 20)) ** 0.6 - 0.5))
    # The floor under the gum: a wheel with pockets.
    shapes.lathe(bm, [(0.4, 1.77), (0.4, 1.782), (0.3, 1.783), (0.12, 1.787), (0.05, 1.8), (0.0, 1.803)], None, 64)
    parts.append(add("MachineSeat", bm, mats["brass"]))

    bm = bmesh.new()
    shapes.lathe(bm, shapes.curve([(0.31, 2.578), (0.333, 2.582), (0.341, 2.592), (0.338, 2.604), (0.325, 2.612), (0.318, 2.62), (0.314, 2.632)], 4), None, 128)
    parts.append(add("MachineCapRim", bm, mats["brass"]))
    bm = bmesh.new()
    # The lid: stepped like a dome on a picture palace.
    lid = [(0.316, 2.615), (0.318, 2.636), (0.313, 2.644), (0.3, 2.648), (0.268, 2.654), (0.262, 2.66), (0.26, 2.676), (0.255, 2.684), (0.243, 2.688), (0.212, 2.694), (0.206, 2.7), (0.204, 2.716), (0.198, 2.724), (0.18, 2.73), (0.1, 2.744), (0.0, 2.75)]
    shapes.lathe(bm, lid, None, 128)
    parts.append(add("MachineLid", bm, mats["enamel"]))
    return parts


def _crank(mats):
    """The handle, modeled about the dial's center, which it turns around."""
    bm = bmesh.new()
    shapes.lathe(bm, shapes.curve([(0.0, -0.036), (0.043, -0.034), (0.046, -0.02), (0.04, -0.008), (0.035, 0.0), (0.037, 0.012), (0.03, 0.022), (0.014, 0.027), (0.0, 0.028)], 4), shapes.FRONT, 56)
    # The arm: a flat bar that swells at both ends and steps out toward the knob.
    rings = []
    for k in range(25):
        t = k / 24
        x = 0.012 + t * 0.158
        tall = 0.0135 + 0.012 * (1 - t) ** 3 + 0.0075 * max(0.0, 1 - abs(t - 0.94) / 0.17)
        out = 0.004 + 0.011 * (3 * t * t - 2 * t**3)
        rings.append([Vector((x, -out - 0.0075 * math.sin(a) * (abs(math.sin(a)) ** -0.4 if abs(math.sin(a)) > 1e-3 else 0), tall * math.cos(a))) for a in (2 * math.pi * j / 20 for j in range(20))])
    shapes.skin(bm, rings)
    end = Matrix.Translation((0.165, -0.015, 0)) @ shapes.FRONT
    shapes.lathe(bm, [(0.021, -0.008), (0.021, 0.008), (0.018, 0.011), (0.011, 0.013), (0.011, 0.021), (0.0, 0.021)], end, 36)
    metal = shapes.finished("CrankMetal", bm, mats["nickel"])
    bm = bmesh.new()
    shapes.lathe(bm, shapes.curve([(0.0, 0.018), (0.014, 0.019), (0.0185, 0.026), (0.024, 0.04), (0.0285, 0.056), (0.026, 0.071), (0.016, 0.08), (0.0, 0.082)], 5), end, 40)
    return [metal, shapes.finished("CrankKnob", bm, mats["cream"])]


def _drop_hidden(parts):
    """Removes the faces nothing can see, such as where castings sit inside each other,
    so that they take no texture from those that show."""
    trees = [BVHTree.FromObject(part, bpy.context.evaluated_depsgraph_get()) for part in parts]
    turns = [math.pi * (3 - math.sqrt(5)) * k for k in range(40)]
    ways = [Vector((math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z)) for k, a in enumerate(turns) for z in [1 - (2 * k + 1) / 40]]

    def seen(point, normal):
        for way in ways:
            if way.dot(normal) > 0.08 and point.z + way.z * 3 > -0.5 and all(tree.ray_cast(point, way, 3.0)[0] is None for tree in trees):
                return True
        return False

    for part in parts:
        bm = bmesh.new()
        bm.from_mesh(part.data)
        hidden = []
        for face in bm.faces:
            middle = face.calc_center_median()
            spots = [middle] + [middle.lerp(vert.co, 0.92) for vert in list(face.verts)[:: max(1, len(face.verts) // 8)]]
            if all(spot.z < -0.005 or not seen(spot + face.normal * 0.0008, face.normal) for spot in spots):
                hidden.append(face)
        bmesh.ops.delete(bm, geom=hidden, context="FACES")
        bm.to_mesh(part.data)
        bm.free()


def machine(text_mesh, eyes, glass):
    """Builds the machine. `text_mesh` letters it. Its body and crank are baked;
    the eyes and the glass are drawn live. Returns the gumballs' centers."""
    mats = make_materials()
    parts = []
    parts += _foot_and_column(shapes.finished, mats)
    parts += _coin_box(shapes.finished, mats)
    parts += _coin_works(shapes.finished, mats)
    parts += _chute(shapes.finished, mats)
    parts += _globe_fittings(shapes.finished, mats)
    crest, bend = _crest(shapes.finished, mats)
    parts += crest

    # Lettering: the price on its shield, and the word along the banner.
    price = text_mesh("5¢", "Teko", 0.17, extrude=0.004, bevel=0.0012)
    price.data.transform(Matrix.Translation((0, -0.2305, 0.594)) @ price.matrix_world.to_3x3().to_4x4())
    word = text_mesh("GUM", "Teko", 0.1, extrude=0.004, bevel=0.0012)
    word.data.transform(word.matrix_world.to_3x3().to_4x4())
    for vert in word.data.vertices:
        spot = Vector(vert.co)
        spot.x *= 1.8
        spot.y -= 0.012
        spot.z += 0.008
        vert.co = bend(spot)
    for letters, material in ((price, mats["price"]), (word, mats["brass"])):
        letters.rotation_euler = (0, 0, 0)
        letters.data.materials.clear()
        letters.data.materials.append(material)
        parts.append(letters)
    bpy.context.view_layer.update()
    _drop_hidden(parts)
    for part in parts:
        if S.LAYOUT not in part.data.uv_layers:
            S.unfold(part)
        part["bake"] = "Machine"
        part["laid_out"] = True
    for part in _crank(mats):
        part.location = CRANK
        part["bake"] = "Crank"
        part["laid_out"] = True

    bm = bmesh.new()
    for sx in (-1, 1):
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=1, matrix=Matrix.Translation((sx * 0.057, -0.092, 2.967)) @ Matrix.Rotation(sx * -0.22, 4, "Y") @ Matrix.Diagonal((0.0215, 0.014, 0.0105, 1)))
    shapes.finished("Machine_Eyes", bm, eyes)["bake"] = "Machine_Live"

    gums = pack_gums()
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=64, radius=GLOBE_RADIUS, location=(0, 0, GLOBE_Z))
    globe = bpy.context.active_object
    globe.name = "Machine_Globe"
    globe.data.materials.append(glass)
    globe.data.shade_smooth()
    globe["bake"] = "Machine_Live"
    # For gumball-scene.ts, in three.js's axes.
    globe["gums"] = [round(float(v), 4) for x, y, z in gums for v in (x, z, -y)]
    globe["gumRadius"] = GUM_RADIUS
    return gums
