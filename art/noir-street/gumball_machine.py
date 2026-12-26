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
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from nodes import Tree, rgba

GLOBE_Z = 2.15
GLOBE_RADIUS = 0.55
GUM_RADIUS = 0.058
GUMS = 330
CRANK = (0, -0.44, 1.24)
FRONT = Matrix.Rotation(math.pi / 2, 4, "X")  # stands a lathe's axis along -Y


# ----------------------------------------------------------------- materials
def _worn(name, coat, metal, *, coat_rough, metal_rough, chips, tarnish, tarnish_amount, coat_metal=0.0, rust=0.5, beads=1.0):
    """Metal under a coat, both weathered: the coat chips along edges, down to
    primer and then bare metal that rusts; dirt fills the hollows; rain beads on
    top. For bare brass or nickel, the coat is the metal itself, with its tarnish."""
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    normal = t.separate(geo.outputs["Normal"])
    p = t.separate(pos)
    broad = t.noise(pos, 5.0, detail=8.0, roughness=0.62).outputs["Fac"]
    fine = t.noise(pos, 38.0, detail=8.0, roughness=0.68).outputs["Fac"]
    sand = t.noise(pos, 210.0, detail=4.0, roughness=0.65).outputs["Fac"]
    edge = t.node("ShaderNodeAmbientOcclusion", samples=12, inside=True, only_local=False, inputs={"Distance": 0.016}).outputs["AO"]
    edge = t.sub(1.0, edge)
    hollow = t.node("ShaderNodeAmbientOcclusion", samples=12, inputs={"Distance": 0.05}).outputs["AO"]
    hollow = t.sub(1.0, hollow)

    # Chips: where an edge sticks out and the noise is high; a few on open faces too.
    wear = t.add(t.mul(edge, 1.15), t.add(t.mul(t.sub(fine, 0.5), 1.5), t.mul(t.sub(broad, 0.5), 1.1)))
    low = t.math("DIVIDE", t.sub(0.5, p[2]), 0.5, clamp=True)
    wear = t.add(wear, t.mul(low, 0.12))
    level = 1.0 - chips
    chip = t.ramp(wear, [(level, (0, 0, 0, 1)), (level + 0.02, (1, 1, 1, 1))])
    bare = t.ramp(wear, [(level + 0.035, (0, 0, 0, 1)), (level + 0.06, (1, 1, 1, 1))])
    rusted = t.mul(bare, t.ramp(t.add(t.mul(broad, 0.7), t.mul(sand, 0.3)), [(0.62 - rust * 0.3, (0, 0, 0, 1)), (0.72 - rust * 0.3, (1, 1, 1, 1))]))
    rust_tone = t.ramp(t.add(t.mul(fine, 0.6), t.mul(sand, 0.4)), [(0.35, rgba("#1f0d07")), (0.5, rgba("#56230d")), (0.65, rgba("#96501f"))])

    tone = t.mix_color(t.mul(t.ramp(broad, [(0.35, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]), 0.35), rgba(coat), rgba(tarnish))
    stain = t.add(t.mul(hollow, 1.7), t.mul(t.sub(fine, 0.5), 0.9))
    stain = t.mul(t.ramp(stain, [(0.18, (0, 0, 0, 1)), (0.75, (1, 1, 1, 1))]), tarnish_amount)
    tone = t.mix_color(stain, tone, rgba(tarnish))
    primer = t.mix_color(fine, rgba("#3a2a20"), rgba("#5f4a3a"))
    tone = t.mix_color(chip, tone, primer)
    tone = t.mix_color(bare, tone, rgba(metal))
    tone = t.mix_color(rusted, tone, rust_tone)
    # Rust runs from the chips, and rain draws the dirt down with it.
    run = t.noise(t.combine(t.mul(p[0], 40.0), t.mul(p[1], 40.0), t.mul(p[2], 2.4)), 1.0, detail=5.0, roughness=0.6).outputs["Fac"]
    wall = t.lt(t.abs(normal[2]), 0.5)
    run = t.mul(t.mul(t.ramp(run, [(0.52, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]), wall), t.ramp(broad, [(0.4, (0, 0, 0, 1)), (0.6, (1, 1, 1, 1))]))
    tone = t.mix_color(t.mul(run, 0.6 * rust), tone, rgba("#2c130a"))
    # Road dirt splashed up the foot.
    splash = t.mul(t.math("POWER", t.math("DIVIDE", t.sub(0.42, p[2]), 0.42, clamp=True), 1.4), t.ramp(fine, [(0.36, (0, 0, 0, 1)), (0.6, (1, 1, 1, 1))]))
    tone = t.mix_color(t.mul(splash, 0.8), tone, rgba("#1b1410"))

    dull = t.math("MAXIMUM", stain, t.math("MAXIMUM", rusted, splash))
    metallic = t.mix_float(chip, coat_metal, 0.0)
    metallic = t.mix_float(bare, metallic, 0.9)
    metallic = t.mul(metallic, t.sub(1.0, t.mul(dull, 0.9)))
    rough = t.mix_float(broad, coat_rough * 0.65, coat_rough * 1.5)
    rough = t.add(rough, t.mul(t.sub(fine, 0.5), 0.14))
    rough = t.mix_float(chip, rough, 0.55)
    rough = t.mix_float(bare, rough, metal_rough)
    rough = t.mix_float(dull, rough, 0.68)

    # Rain: beads that stand on the metal, thick on top and sparse on the sides.
    def drops(scale, size, share):
        v = t.node("ShaderNodeTexVoronoi", feature="F1", inputs={"Scale": scale, "Randomness": 1.0})
        t.set(v, "Vector", pos)
        some = t.lt(t.separate(v.outputs["Color"])[0], share)
        body = t.math("DIVIDE", t.sub(size, v.outputs["Distance"]), size, clamp=True)
        return t.mul(t.math("SQRT", body), some)

    bead = t.math("MAXIMUM", drops(75.0, 0.26, 0.2), t.mul(drops(170.0, 0.3, 0.3), 0.45))
    bead = t.mul(t.mul(bead, t.sub(1.0, dull)), beads)
    rough = t.mix_float(t.ramp(bead, [(0.05, (0, 0, 0, 1)), (0.2, (1, 1, 1, 1))]), rough, 0.05)

    height = t.add(t.mul(sand, 0.00016), t.mul(fine, 0.0003))
    height = t.sub(height, t.mul(chip, 0.0005))
    height = t.sub(height, t.mul(bare, 0.0002))
    height = t.add(height, t.mul(rusted, t.mul(sand, 0.0012)))
    height = t.add(height, t.mul(bead, 0.0011))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", height)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": rough, "Metallic": metallic})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    return mat


def make_materials():
    return {
        "enamel": _worn("Enamel", "#6e120f", "#77706a", coat_rough=0.16, metal_rough=0.34, chips=0.36, tarnish="#24080a", tarnish_amount=0.75, rust=0.75),
        "iron": _worn("CastIron", "#1d1b1d", "#5d5854", coat_rough=0.36, metal_rough=0.42, chips=0.32, tarnish="#0c0a0a", tarnish_amount=0.6, rust=1.0),
        "brass": _worn("WornBrass", "#c08a3e", "#e2b468", coat_rough=0.23, metal_rough=0.14, chips=0.3, tarnish="#3a2a12", tarnish_amount=0.72, coat_metal=1.0, rust=0.0),
        "nickel": _worn("WornNickel", "#a39c92", "#d8d2c8", coat_rough=0.17, metal_rough=0.12, chips=0.3, tarnish="#26211c", tarnish_amount=0.85, coat_metal=1.0, rust=0.15),
        "bronze": _worn("Bronze", "#7c5224", "#d6a052", coat_rough=0.27, metal_rough=0.16, chips=0.38, tarnish="#14160f", tarnish_amount=1.0, coat_metal=1.0, rust=0.0),
        "cream": _worn("CreamEnamel", "#cfc2a0", "#77706a", coat_rough=0.13, metal_rough=0.35, chips=0.27, tarnish="#5b4a30", tarnish_amount=0.7, rust=0.8),
        # A thin plate is all edge to the wear, so its paint holds on better.
        "badge": _worn("BadgeEnamel", "#eadfbf", "#77706a", coat_rough=0.15, metal_rough=0.35, chips=-0.7, tarnish="#8a744c", tarnish_amount=0.3, rust=0.4),
        "price": _worn("PriceEnamel", "#8c1410", "#77706a", coat_rough=0.15, metal_rough=0.35, chips=-1.0, tarnish="#4a0c0a", tarnish_amount=0.3, rust=0.0),
        "banner": _worn("BannerEnamel", "#6e120f", "#77706a", coat_rough=0.16, metal_rough=0.34, chips=-0.42, tarnish="#24080a", tarnish_amount=0.75, rust=0.75),
        "hole": M.simple("MachineHole", "#050404", 0.7),
    }


# -------------------------------------------------------------------- shapes
def _round_rect(half_x, half_y, radius, z, per_corner=7):
    """The corners of a rounded rectangle, counterclockwise from +x."""
    ring = []
    for quarter, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for k in range(per_corner):
            a = (quarter + k / (per_corner - 1)) * math.pi / 2
            ring.append((sx * (half_x - radius) + radius * math.cos(a), sy * (half_y - radius) + radius * math.sin(a), z))
    return ring


def _uv(bm):
    return bm.loops.layers.uv.get(S.LAYOUT) or bm.loops.layers.uv.new(S.LAYOUT)


def _skin(bm, rings, cap_low=True, cap_high=True, closed=False):
    """Joins rings of points into a surface, laid out for its texture as one strip."""
    layer = _uv(bm)
    loops = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(loops[0])
    if closed:
        loops.append(loops[0])
    girth = [sum((ring[k].co - ring[(k + 1) % n].co).length for k in range(n)) for ring in loops]
    # Around by share of the widest ring's length, along by the distance between rings.
    widest = loops[girth.index(max(girth))]
    around = [0.0]
    for k in range(n):
        around.append(around[-1] + (widest[k].co - widest[(k + 1) % n].co).length)
    down = 0.0
    for a, b in zip(loops, loops[1:]):
        step = max((a[k].co - b[k].co).length for k in range(n))
        for k in range(n):
            face = bm.faces.new([a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]])
            for loop, uv in zip(face.loops, ((around[k], down), (around[k + 1], down), (around[k + 1], down + step), (around[k], down + step))):
                loop[layer].uv = uv
        down += step
    if closed:
        return
    for ring, wanted in ((list(reversed(loops[0])), cap_low), (loops[-1], cap_high)):
        if not wanted or min(girth[0] if ring[0] is loops[0][-1] else girth[-1], 1) < 2e-3:
            continue
        face = bm.faces.new(ring)
        face.normal_update()
        side = (ring[0].co - face.calc_center_median()).normalized()
        up = face.normal.cross(side)
        for loop in face.loops:
            loop[layer].uv = (loop.vert.co.dot(side) + 9, loop.vert.co.dot(up) + 9)


def _molding(bm, profile, per_corner=9):
    """A casting with rounded-square sections: (half x, half y, corner radius, z)."""
    _skin(bm, [_round_rect(*step, per_corner=per_corner) for step in profile])


def _curve(points, steps=6):
    """Rounds a profile's (radius, z) points into a smooth line through them."""
    points = [Vector(p) for p in points]
    out = []
    for i in range(len(points) - 1):
        a = points[max(i - 1, 0)]
        b, c = points[i], points[i + 1]
        d = points[min(i + 2, len(points) - 1)]
        for k in range(steps):
            t = k / steps
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t**3))
    return out + [points[-1]]


def _lathe(bm, profile, at=None, segments=72, wave=None):
    """Turns (radius, z) points about z. `wave` takes (angle, step along the profile) and scales the radius."""
    at = at or Matrix.Identity(4)
    rings = []
    last = max(len(profile) - 1, 1)
    for i, (r, z) in enumerate(profile):
        r = max(r, 1e-4)
        ring = []
        for k in range(segments):
            a = 2 * math.pi * k / segments
            size = r * (wave(a, i / last) if wave else 1)
            ring.append(at @ Vector((size * math.cos(a), size * math.sin(a), z)))
        rings.append(ring)
    _skin(bm, rings)


def _block(bm, center, size, bevel, at=None, segments=3):
    """A box with rounded edges."""
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1, matrix=Matrix.Diagonal((*size, 1)))
    bmesh.ops.bevel(tmp, geom=tmp.edges[:], offset=bevel, segments=segments, profile=0.5, affect="EDGES")
    # Each side is an island, with the rounding that leads into it.
    layer = _uv(tmp)
    tmp.normal_update()
    for face in tmp.faces:
        axis = max(range(3), key=lambda k, normal=face.normal: abs(normal[k]))
        u, v = (axis + 1) % 3, (axis + 2) % 3
        shift = 5 * (axis + 1) * (1 if face.normal[axis] > 0 else -1)
        for loop in face.loops:
            loop[layer].uv = (loop.vert.co[u] + shift, loop.vert.co[v] + shift)
    bmesh.ops.transform(tmp, matrix=(at or Matrix.Identity(4)) @ Matrix.Translation(center), verts=tmp.verts)
    _uv(bm)
    me = bpy.data.meshes.new("tmp")
    tmp.to_mesh(me)
    tmp.free()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)


def _frame(bm, half_x, half_z, radius, section, at):
    """A molding bent around a rounded rectangle that faces -Y: section is (outward, forward) points."""
    rings = []
    for out, forward in section:
        rings.append([at @ Vector((x, -forward, z)) for x, z, _ in _round_rect(half_x + out, half_z + out, radius + out, 0, 8)])
    _skin(bm, rings, closed=True)


def _screw(bm, at, radius, turn=0.6):
    """A domed screw with a slot, standing on the plane z = 0 of `at`."""
    _lathe(bm, [(radius * 1.25, -0.002), (radius * 1.25, 0.0012), (radius, 0.0016), (radius * 0.96, radius * 0.28), (radius * 0.7, radius * 0.5), (0, radius * 0.58)], at, 20)
    slot = at @ Matrix.Rotation(turn, 4, "Z")
    for side in (-1, 1):
        _block(bm, (0, side * radius * 0.36, radius * 0.56), (radius * 1.45, radius * 0.42, radius * 0.26), radius * 0.08, slot, 2)


def _bolt(bm, at, radius):
    """A hex bolt on a washer."""
    _lathe(bm, [(radius * 1.75, -0.003), (radius * 1.75, 0.003), (radius * 1.6, 0.0045), (0, 0.0045)], at, 24)
    rings = []
    for r, z in ((1.0, 0.0045), (1.0, 0.85 * radius), (0.86, 1.05 * radius)):
        rings.append([at @ Vector((r * radius * math.cos(a), r * radius * math.sin(a), z)) for a in (math.pi / 3 * k for k in range(6))])
    _skin(bm, rings)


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
        _skin(bm, rings)
        _lathe(bm, _curve([(0.0, -0.008), (0.017, -0.004), (0.021, 0.004), (0.012, 0.014), (0.0, 0.017)], 3), at @ Matrix.Translation((0, 0, long + 0.004)), 14)
    parts.append(add("MachineRays", bm, mats["brass"]))

    # The banner below: a bent plate with its ends folded back, and raised lettering.
    def bend(v):
        a = v.x / 0.36
        return Vector((math.sin(a) * 0.36, v.y - 0.105 - 0.05 * math.cos(a), v.z + 2.742 + (1 - math.cos(a)) * 0.13))

    bm = bmesh.new()
    n = 28
    section = [(-0.05, 0.0), (-0.054, -0.006), (-0.05, -0.012), (-0.04, -0.0125), (-0.037, -0.009), (0.037, -0.009), (0.04, -0.0125), (0.05, -0.012), (0.054, -0.006), (0.05, 0.0)]
    _skin(bm, [[bend(Vector((-0.27 + 0.54 * i / n, y, z))) for z, y in section] for i in range(n + 1)])
    for side in (-1, 1):
        _skin(bm, [[bend(Vector((side * (0.235 + 0.09 * i / 6), y + 0.02 + 0.012 * math.sin(i * 0.9), z * (1 - 0.04 * i / 6) - 0.022))) for z, y in section] for i in range(7)])
    parts.append(add("MachineBanner", bm, mats["enamel"]))
    return parts, bend


# --------------------------------------------------------------- the machine
def _foot_and_column(add, mats):
    parts = []
    # The foot: one casting that sweeps up from the ground through an ogee.
    bm = bmesh.new()
    _molding(bm, [
        (0.5, 0.5, 0.09, -0.06), (0.5, 0.5, 0.09, 0.05), (0.496, 0.496, 0.088, 0.062), (0.484, 0.484, 0.084, 0.07),
        (0.455, 0.455, 0.08, 0.072), (0.447, 0.447, 0.08, 0.078), (0.444, 0.444, 0.08, 0.09), (0.444, 0.444, 0.08, 0.125),
        (0.44, 0.44, 0.08, 0.137), (0.43, 0.43, 0.08, 0.145), (0.41, 0.41, 0.08, 0.15), (0.385, 0.385, 0.08, 0.16),
        (0.362, 0.362, 0.08, 0.178), (0.345, 0.345, 0.08, 0.202), (0.335, 0.335, 0.08, 0.23), (0.331, 0.331, 0.08, 0.262),
        (0.329, 0.329, 0.08, 0.288), (0.322, 0.322, 0.08, 0.3), (0.31, 0.31, 0.08, 0.306),
    ])
    parts.append(add("MachineFoot", bm, mats["iron"]))
    bm = bmesh.new()
    _molding(bm, [(0.316, 0.316, 0.08, 0.3), (0.324, 0.324, 0.08, 0.306), (0.328, 0.328, 0.08, 0.316), (0.324, 0.324, 0.08, 0.326), (0.31, 0.31, 0.08, 0.333), (0.27, 0.27, 0.08, 0.336)])
    for sx in (-1, 1):
        for sy in (-1, 1):
            _bolt(bm, Matrix.Translation((sx * 0.415, sy * 0.415, 0.146)) @ Matrix.Rotation(0.4 * sx + sy, 4, "Z"), 0.016)
    parts.append(add("MachineFootTrim", bm, mats["brass"]))

    # The column: sixteen flutes that die into its flared ends.
    def flute(a, t):
        depth = min(1, max(0, (t - 0.14) / 0.08)) * min(1, max(0, (0.88 - t) / 0.08))
        depth = depth * depth * (3 - 2 * depth)
        hollow = abs(math.sin(a * 8)) ** 0.7
        return 1 - 0.085 * depth * hollow

    bm = bmesh.new()
    outline = _curve([(0.285, 0.33), (0.283, 0.35), (0.25, 0.385), (0.226, 0.44), (0.215, 0.56), (0.215, 0.68), (0.226, 0.77), (0.255, 0.82), (0.295, 0.842), (0.3, 0.86)], 7)
    _lathe(bm, outline, None, 192, flute)
    parts.append(add("MachineColumn", bm, mats["enamel"]))
    # The price, on an enamel shield.
    bm = bmesh.new()
    _lathe(bm, [(0.0, -0.03), (0.095, -0.03), (0.095, 0.004), (0.0915, 0.0095), (0.086, 0.0095), (0.083, 0.005), (0.08, 0.004), (0.0, 0.006)], Matrix.Translation((0, -0.222, 0.6)) @ FRONT, 64)
    parts.append(add("MachinePrice", bm, mats["badge"]))
    bm = bmesh.new()
    _lathe(bm, [(0.094, -0.03), (0.106, -0.03), (0.107, 0.004), (0.103, 0.011), (0.097, 0.012), (0.094, 0.006)], Matrix.Translation((0, -0.222, 0.6)) @ FRONT, 64)
    parts.append(add("MachinePriceRim", bm, mats["brass"]))
    return parts


def _coin_box(add, mats):
    parts = []
    bm = bmesh.new()
    r = 0.055
    _molding(bm, [
        (0.29, 0.29, 0.05, 0.84), (0.34, 0.34, 0.05, 0.846), (0.385, 0.385, r, 0.858), (0.405, 0.405, r, 0.876), (0.411, 0.411, r, 0.9),
        (0.411, 0.411, r, 0.92), (0.406, 0.406, r, 0.932), (0.394, 0.394, r, 0.94), (0.386, 0.39, r, 0.944), (0.38, 0.388, r, 0.952),
        (0.38, 0.388, r, 0.96), (0.38, 0.388, r, 1.58), (0.382, 0.39, r, 1.588), (0.39, 0.394, r, 1.594), (0.404, 0.404, r, 1.6),
        (0.412, 0.412, r, 1.612), (0.412, 0.412, r, 1.632), (0.405, 0.405, r, 1.645), (0.39, 0.39, r, 1.652), (0.3, 0.3, r, 1.664),
    ])
    # The door: a raised panel on the front, its corners rounded.
    _skin(bm, [[Vector((x, -y, z + 1.262)) for x, z, _ in _round_rect(hx, hz, rr, 0, 7)] for hx, hz, rr, y in ((0.338, 0.292, 0.03, 0.38), (0.338, 0.292, 0.03, 0.394), (0.3355, 0.2895, 0.0285, 0.3985), (0.331, 0.285, 0.026, 0.4))])
    # Speed lines around the sides: three stepped shells, as on a streamlined car.
    for sx in (-1, 1):
        for k in range(3):
            _block(bm, (sx * (0.385 + k * 0.024), 0.0, 1.262), (0.06, 0.54 - k * 0.13, 0.5 - k * 0.12), 0.024, None, 5)
    parts.append(add("MachineBox", bm, mats["enamel"]))

    bm = bmesh.new()
    for z, half in ((0.9, 0.411), (1.622, 0.412)):
        _molding(bm, [(half - 0.01, half - 0.01, r, z - 0.0095), (half + 0.002, half + 0.002, r, z - 0.0085), (half + 0.0065, half + 0.0065, r, z - 0.004), (half + 0.0065, half + 0.0065, r, z + 0.004), (half + 0.002, half + 0.002, r, z + 0.0085), (half - 0.01, half - 0.01, r, z + 0.0095)])
    for sx in (-1, 1):
        for k in range(3):  # brass strips along each shell's crest
            _block(bm, (sx * (0.416 + k * 0.024), 0, 1.262), (0.008, 0.012, 0.44 - k * 0.12), 0.0035)
    # The name plate's frame: plate 0.66 by 0.2, its face at y = -0.425.
    _frame(bm, 0.33, 0.1, 0.008, [(-0.007, 0.39), (-0.007, 0.428), (-0.003, 0.434), (0.004, 0.437), (0.011, 0.434), (0.015, 0.426), (0.018, 0.418), (0.022, 0.414), (0.022, 0.39)], Matrix.Translation((0, 0, 1.47)))
    for sx in (-1, 1):
        for z in (1.0, 1.335):
            _screw(bm, Matrix.Translation((sx * 0.308, -0.4, z)) @ FRONT, 0.0095, 0.5 + sx + z)
    parts.append(add("MachineTrim", bm, mats["brass"]))

    # Behind the name plate, so its frame isn't hollow from the side.
    bm = bmesh.new()
    _block(bm, (0, -0.405, 1.47), (0.655, 0.03, 0.195), 0.002)
    parts.append(add("MachinePlateBack", bm, mats["hole"]))
    return parts


def _coin_works(add, mats):
    """The dial the crank turns on, the coin slot, and the lock."""
    parts = []
    hub = Matrix.Translation((0, -0.398, 1.24)) @ FRONT
    bm = bmesh.new()
    _lathe(bm, [(0.0, 0.0), (0.112, 0.0), (0.1125, 0.004), (0.11, 0.009), (0.104, 0.0115), (0.099, 0.0095), (0.096, 0.007), (0.066, 0.008), (0.063, 0.0105), (0.059, 0.012), (0.055, 0.011), (0.052, 0.009), (0.0, 0.01)], hub, 96)
    # Ticks around the dial.
    for k in range(24):
        a = 2 * math.pi * k / 24
        _block(bm, (0.081, 0, 0.0085), (0.016 if k % 6 else 0.024, 0.0032, 0.004), 0.0011, hub @ Matrix.Rotation(a, 4, "Z"), 2)
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        _screw(bm, hub @ Matrix.Translation((0.081 * math.cos(a), 0.081 * math.sin(a), 0.0075)), 0.0065, a * 1.7)
    # The coin slot's housing, right of the dial, and the lock, left.
    slot = Matrix.Translation((0.232, -0.398, 1.255)) @ FRONT
    _block(bm, (0, 0, 0.008), (0.066, 0.125, 0.03), 0.009, slot, 4)
    _block(bm, (0, 0.012, 0.021), (0.034, 0.078, 0.016), 0.006, slot, 3)
    for z in (-0.049, 0.054):
        _screw(bm, slot @ Matrix.Translation((0, z, 0.0225)), 0.005, z * 40)
    lock = Matrix.Translation((-0.242, -0.398, 1.255)) @ FRONT
    _lathe(bm, [(0.031, 0.0), (0.031, 0.005), (0.028, 0.009), (0.022, 0.01), (0.0205, 0.016), (0.0185, 0.0185), (0.0, 0.0185)], lock, 40)
    parts.append(add("MachineWorks", bm, mats["nickel"]))
    bm = bmesh.new()
    _block(bm, (0, 0.012, 0.027), (0.0048, 0.052, 0.006), 0.001, slot, 1)
    _block(bm, (0, -0.003, 0.0165), (0.0034, 0.013, 0.006), 0.0008, lock, 1)
    _lathe(bm, [(0.004, 0.013), (0.004, 0.0195), (0.0, 0.0195)], lock @ Matrix.Translation((0, 0.004, 0)), 14)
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
    _block(bm, (0, -0.43, 1.035), (0.158, 0.006, 0.15), 0.0025, None, 2)
    for k in range(3):
        _block(bm, (0, -0.4345, 1.0 + k * 0.026), (0.12, 0.004, 0.008), 0.0018, None, 2)
    return [cup, add("MachineFlap", bm, mats["nickel"])]


def _globe_fittings(add, mats):
    parts = []
    bm = bmesh.new()
    seat = _curve([(0.32, 1.65), (0.345, 1.654), (0.36, 1.668), (0.372, 1.69), (0.402, 1.708), (0.43, 1.722), (0.439, 1.742), (0.434, 1.762), (0.424, 1.772), (0.42, 1.782), (0.409, 1.79), (0.402, 1.786), (0.4, 1.775)], 5)
    # Gadroons: the lobes around a silver bowl.
    _lathe(bm, seat, None, 240, lambda a, t: 1 + 0.02 * max(0.0, 1 - abs(t - 0.4) / 0.17) * (abs(math.cos(a * 20)) ** 0.6 - 0.5))
    # The floor under the gum: a wheel with pockets.
    _lathe(bm, [(0.4, 1.77), (0.4, 1.782), (0.3, 1.783), (0.12, 1.787), (0.05, 1.8), (0.0, 1.803)], None, 64)
    parts.append(add("MachineSeat", bm, mats["brass"]))

    bm = bmesh.new()
    _lathe(bm, _curve([(0.31, 2.578), (0.333, 2.582), (0.341, 2.592), (0.338, 2.604), (0.325, 2.612), (0.318, 2.62), (0.314, 2.632)], 4), None, 128)
    parts.append(add("MachineCapRim", bm, mats["brass"]))
    bm = bmesh.new()
    # The lid: stepped like a dome on a picture palace.
    lid = [(0.316, 2.615), (0.318, 2.636), (0.313, 2.644), (0.3, 2.648), (0.268, 2.654), (0.262, 2.66), (0.26, 2.676), (0.255, 2.684), (0.243, 2.688), (0.212, 2.694), (0.206, 2.7), (0.204, 2.716), (0.198, 2.724), (0.18, 2.73), (0.1, 2.744), (0.0, 2.75)]
    _lathe(bm, lid, None, 128)
    parts.append(add("MachineLid", bm, mats["enamel"]))
    return parts


def _crank(mats):
    """The handle, modeled about the dial's center, which it turns around."""
    bm = bmesh.new()
    _lathe(bm, _curve([(0.0, -0.036), (0.043, -0.034), (0.046, -0.02), (0.04, -0.008), (0.035, 0.0), (0.037, 0.012), (0.03, 0.022), (0.014, 0.027), (0.0, 0.028)], 4), FRONT, 56)
    # The arm: a flat bar that swells at both ends and steps out toward the knob.
    rings = []
    for k in range(25):
        t = k / 24
        x = 0.012 + t * 0.158
        tall = 0.0135 + 0.012 * (1 - t) ** 3 + 0.0075 * max(0.0, 1 - abs(t - 0.94) / 0.17)
        out = 0.004 + 0.011 * (3 * t * t - 2 * t**3)
        rings.append([Vector((x, -out - 0.0075 * math.sin(a) * (abs(math.sin(a)) ** -0.4 if abs(math.sin(a)) > 1e-3 else 0), tall * math.cos(a))) for a in (2 * math.pi * j / 20 for j in range(20))])
    _skin(bm, rings)
    end = Matrix.Translation((0.165, -0.015, 0)) @ FRONT
    _lathe(bm, [(0.021, -0.008), (0.021, 0.008), (0.018, 0.011), (0.011, 0.013), (0.011, 0.021), (0.0, 0.021)], end, 36)
    metal = finished("CrankMetal", bm, mats["nickel"])
    bm = bmesh.new()
    _lathe(bm, _curve([(0.0, 0.018), (0.014, 0.019), (0.0185, 0.026), (0.024, 0.04), (0.0285, 0.056), (0.026, 0.071), (0.016, 0.08), (0.0, 0.082)], 5), end, 40)
    return [metal, finished("CrankKnob", bm, mats["cream"])]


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


def finished(name, bm, material, smooth=38, closed=True):
    """A mesh object with its shading settled. A sheet, which isn't closed, keeps the way it faces."""
    if closed:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(smooth))
    # Flat faces keep flat shading right up to their rounded edges.
    S.apply_modifier(obj, "WEIGHTED_NORMAL", keep_sharp=True, weight=80)
    return obj


def machine(text_mesh, eyes, glass):
    """Builds the machine. `text_mesh` letters it. Its body and crank are baked;
    the eyes and the glass are drawn live. Returns the gumballs' centers."""
    mats = make_materials()
    parts = []
    parts += _foot_and_column(finished, mats)
    parts += _coin_box(finished, mats)
    parts += _coin_works(finished, mats)
    parts += _chute(finished, mats)
    parts += _globe_fittings(finished, mats)
    crest, bend = _crest(finished, mats)
    parts += crest

    # Lettering: the price on its shield, and the word along the banner.
    price = text_mesh("5¢", "Teko", 0.17, extrude=0.004, bevel=0.0012)
    price.data.transform(Matrix.Translation((0, -0.2305, 0.594)) @ price.matrix_world.to_3x3().to_4x4())
    word = text_mesh("GUM", "Teko", 0.092, extrude=0.004, bevel=0.0012)
    word.data.transform(word.matrix_world.to_3x3().to_4x4())
    for vert in word.data.vertices:
        spot = Vector(vert.co)
        spot.x *= 1.9
        spot.y -= 0.012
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
    finished("Machine_Eyes", bm, eyes)["bake"] = "Machine_Live"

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
