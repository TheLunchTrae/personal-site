"""The canal's edge: a coping of worn granite under a cast-iron railing, a landing gap
hung with chains, bollards and a lifebuoy, the water, and the far bank's wall."""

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
from nodes import Tree, rgba

EDGE = 38.0  # where the plaza ends
DEEP = 0.68  # the coping, from the plaza to the water's side
TOP = 0.24
WATER = -0.75
BANK = 62.0
ENDS = 11.35  # the building faces at each end
LINE = EDGE + 0.36  # the railing
POST = 1.8
# The landing: the bay without a railing, by its middle and half its width.
GAP = (4.5, 0.9)


def _joints():
    rnd = random.Random(23)
    xs = [-ENDS]
    while xs[-1] < ENDS - 1.2:
        xs.append(xs[-1] + rnd.uniform(1.0, 1.75))
    return [*xs[:-1], ENDS]


def _coping():
    """Blocks of granite, each settled a little its own way, with knocked edges and open joints."""
    rnd = random.Random(24)
    joints = _joints()
    blocks = [(a, b, rnd.uniform(-0.012, 0.012), rnd.uniform(-0.014, 0.01), rnd.uniform(-0.008, 0.008), rnd.uniform(-0.01, 0.01)) for a, b in zip(joints, joints[1:])]
    starts = np.array(joints[:-1])
    table = np.array(blocks)

    def which(p):
        return np.clip(np.searchsorted(starts, p[:, 0], side="right") - 1, 0, len(blocks) - 1)

    def field(p):
        a, b, out, lift, tilt, skew = table[which(p)].T
        half = (b - a) / 2 - 0.006
        x = p[:, 0] - (a + b) / 2
        y = p[:, 1] - EDGE - DEEP / 2 - out - skew * x
        z = p[:, 2] - lift - tilt * x / half
        # The street side is worn round by feet and ropes.
        round_ = 0.03 + 0.012 * np.sin(a * 5)
        q = np.stack([np.abs(x) - half + round_ * 0.7, np.abs(y) - DEEP / 2 + round_, np.maximum(z - TOP, -0.2 - z) + round_], axis=1)
        return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(axis=1), 0) - round_

    def detail(p):
        a, b = table[which(p)].T[:2]
        side = np.minimum(np.abs(p[:, 0] - a), np.abs(p[:, 0] - b))
        front = np.minimum(np.abs(p[:, 1] - EDGE), np.abs(p[:, 1] - EDGE - DEEP))
        above = np.abs(p[:, 2] - TOP)
        near = np.sort(np.stack([side, front, above], axis=1), axis=1)[:, 1]
        chips = S.smoothstep(0.14, 0.42, S.noise(p, 0.11, 3, 51)) * S.smoothstep(0.075, 0.0, near) * 0.042
        # Hammer-dressed faces, hollowed where people stand.
        worn = 0.012 * S.smoothstep(0.1, 0.6, S.noise(p * (1, 1, 0.2), 0.7, 2, 52)) * (above < 0.05)
        return chips + worn + 0.0035 * S.noise(p, 0.045, 2, 53) + 0.003 * S.noise(p, 0.16, 2, 54)

    obj = S.solid("QuayCoping", field, (-ENDS - 0.03, EDGE - 0.06, -0.08), (ENDS + 0.03, EDGE + DEEP + 0.06, TOP + 0.05), 0.0165, 11_500, detail)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    # The ground hides the foot, and nothing on the street sees the water's side below its lip.
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(v.co.z < -0.005 for v in f.verts) or (f.normal.y > 0.8 and f.calc_center_median().z < TOP - 0.08) or abs(f.calc_center_median().x) > ENDS - 0.02], context="FACES")
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    # Each block unrolls as one strip: up its face, over its top.
    layer = I.layout(bm)
    texels = bm.faces.layers.float.new("texels")
    for face in bm.faces:
        k = int(which(np.array([face.calc_center_median()]))[0])
        flat = abs(face.normal.x) > 0.8
        for loop in face.loops:
            x, y, z = loop.vert.co
            back = 1 if y > EDGE + DEEP / 2 else -1
            loop[layer].uv = (y + 40 + 3 * k, z + (20 if face.normal.x > 0 else 25)) if flat else (x - joints[k] + 3 * k, y - EDGE + back * (TOP - z))
        face[texels] = 2.6
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.materials.append(_granite())
    return obj


def _granite():
    """Wet speckled granite, dark in its joints, green where it never dries."""
    mat = bpy.data.materials.new("QuayGranite")
    t = Tree(mat)
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    p = t.separate(pos)
    n = t.separate(geo.outputs["Normal"])

    def step(value, low, high):
        return t.ramp(value, [(low, (0, 0, 0, 1)), (high, (1, 1, 1, 1))])

    broad = t.noise(pos, 1.1, detail=6.0, roughness=0.6).outputs["Fac"]
    middle = t.noise(pos, 7.0, detail=7.0, roughness=0.65).outputs["Fac"]
    grain = t.noise(pos, 95.0, detail=3.0, roughness=0.7).outputs["Fac"]
    hollow = t.sub(1.0, t.node("ShaderNodeAmbientOcclusion", samples=8, inputs={"Distance": 0.09}).outputs["AO"])
    tone = t.ramp(t.add(t.mul(broad, 0.5), t.mul(middle, 0.5)), [(0.34, rgba("#4a443d")), (0.5, rgba("#6b6359")), (0.66, rgba("#857a6c"))])
    tone = t.mix_color(t.mul(step(grain, 0.52, 0.62), 0.5), tone, rgba("#2b2622"))
    tone = t.mix_color(t.mul(step(t.sub(1.0, grain), 0.58, 0.66), 0.45), tone, rgba("#a89c8a"))
    wet = step(t.add(t.mul(broad, 0.75), t.mul(middle, 0.25)), 0.44, 0.56)
    tone = t.mix_color(t.mul(wet, 0.45), tone, rgba("#1d1915"))
    # Rust weeps from the railing's feet, along the middle of the top.
    foot = t.math("DIVIDE", t.sub(0.13, t.abs(t.sub(p[1], LINE))), 0.13, clamp=True)
    tone = t.mix_color(t.mul(t.mul(foot, step(middle, 0.42, 0.62)), 0.55), tone, rgba("#5a2c14"))
    moss = t.mul(step(t.add(t.mul(hollow, 0.6), t.mul(middle, 0.7)), 0.5, 0.66), step(broad, 0.42, 0.6))
    tone = t.mix_color(t.mul(moss, 0.6), tone, t.mix_color(grain, rgba("#1c2410"), rgba("#47502a")))
    tone = t.mix_color(step(hollow, 0.42, 0.8), tone, rgba("#0d0a08"))
    gloss = t.mix_float(wet, t.mix_float(middle, 0.5, 0.75), t.mix_float(t.gt(n[2], 0.7), 0.3, 0.1))
    gloss = t.mix_float(moss, gloss, 0.75)
    height = t.add(t.mul(grain, 0.0012), t.mul(middle, 0.004))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", height)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": gloss})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0], bounced=rgba("#5a5249"))
    return mat


def _post(bm, x):
    """A cast post: a square plinth, a waisted shaft with a collar, and a ball finial."""
    at = Matrix.Translation((x, LINE, TOP))
    shapes.skin(bm, [[at @ Vector(v) for v in shapes.round_rect(*step, per_corner=3)] for step in ((0.085, 0.085, 0.012, -0.01), (0.085, 0.085, 0.012, 0.022), (0.074, 0.074, 0.012, 0.032), (0.056, 0.056, 0.01, 0.036), (0.052, 0.052, 0.01, 0.15), (0.06, 0.06, 0.01, 0.16), (0.06, 0.06, 0.01, 0.178), (0.045, 0.045, 0.01, 0.19))])
    outline = [(0.036, 0.185), (0.05, 0.2), (0.05, 0.215), (0.034, 0.23), (0.03, 0.27), (0.027, 0.5), (0.03, 0.55), (0.044, 0.565), (0.046, 0.585), (0.03, 0.6), (0.026, 0.63), (0.025, 0.88), (0.032, 0.91), (0.05, 0.925), (0.055, 0.96), (0.05, 0.995), (0.03, 1.01), (0.026, 1.03), (0.036, 1.045), (0.02, 1.06), (0.018, 1.07), (0.036, 1.088), (0.047, 1.118), (0.044, 1.148), (0.028, 1.17), (0.012, 1.18), (0.011, 1.2), (0.0, 1.225)]
    shapes.lathe(bm, outline, at, 10)
    for sx, sy in ((-1, -1), (1, -1)):
        shapes.lathe(bm, [(0.012, 0.0), (0.01, 0.01), (0.0, 0.012)], at @ Matrix.Translation((sx * 0.066, sy * 0.066, 0.028)), 6)


def _baluster(bm, x):
    """A slim cast bar with a knop at its middle."""
    at = Matrix.Translation((x, LINE, TOP))
    outline = [(0.011, 0.12), (0.012, 0.462), (0.025, 0.495), (0.025, 0.525), (0.012, 0.558), (0.011, 0.94)]
    shapes.lathe(bm, outline, at, 6)


def _railing(yard):
    """Posts, a moulded top rail, and balusters between two lower rails, broken by the landing."""
    iron, fine = yard("iron", 55), yard("iron", 70)
    posts = [GAP[0] - GAP[1] - POST * k for k in range(0, 9)] + [GAP[0] + GAP[1] + POST * k for k in range(0, 4)]
    posts = sorted(x for x in posts if abs(x) < ENDS - 0.1)
    for x in posts:
        _post(fine, x)
    rail = [(-0.034, -0.012), (-0.02, -0.022), (0.02, -0.022), (0.034, -0.012), (0.036, 0.004), (0.026, 0.018), (0.0, 0.025), (-0.026, 0.018), (-0.036, 0.004)]
    stops = [-ENDS, *posts, ENDS]
    for a, b in zip(stops, stops[1:]):
        if abs((a + b) / 2 - GAP[0]) < 0.1:
            continue
        for z, section in ((0.96, rail), (0.8, I.flat(0.03, 0.012)), (0.135, I.flat(0.034, 0.016))):
            I.bar(iron, section, (a, LINE, TOP + z), (b, LINE, TOP + z), Vector((0, 1, 0)))
        count = max(1, round((b - a) / 0.15))
        for k in range(1, count):
            _baluster(fine, a + (b - a) * k / count)
        # Rings between the two upper rails.
        rings = max(1, round((b - a) / 0.15))
        for k in range(rings):
            middle = Vector((a + (b - a) * (k + 0.5) / rings, LINE, TOP + 0.869))
            circle = [Vector((math.cos(q), 0, math.sin(q))) for q in (2 * math.pi * j / 9 for j in range(9))]
            shapes.skin(fine, [[middle + d * r + Vector((0, w, 0)) for r, w in ((0.063, 0.007), (0.063, -0.007), (0.046, 0))] for d in circle], closed=True)


def _landing(yard):
    """Two chains across the gap, and the curled grab rails of the ladder down to the water."""
    x, half = GAP
    chain, iron = yard("chain", 70), yard("iron", 70)
    for z, drop in ((0.93, 0.2), (0.55, 0.16)):
        a, b = (Vector((x + s * (half - 0.05), LINE, TOP + z)) for s in (-1, 1))
        I.chain(chain, I.sag(a, b, drop, 16), 0.009, 0.072)
        for s, end in ((1, a), (-1, b)):
            shapes.lathe(iron, [(0.012, -0.02), (0.02, 0.0), (0.016, 0.02), (0.0, 0.024)], Matrix.Translation(end) @ Matrix.Rotation(s * math.pi / 2, 4, "Y"), 8)
    for s in (-1, 1):
        rx = x + s * 0.27
        line = [(rx, EDGE + 0.3, TOP - 0.01), (rx, EDGE + 0.3, TOP + 0.55), (rx, EDGE + 0.34, TOP + 0.74), (rx, EDGE + 0.45, TOP + 0.85), (rx, EDGE + 0.6, TOP + 0.85), (rx, EDGE + 0.72, TOP + 0.74), (rx, EDGE + 0.76, TOP + 0.55), (rx, EDGE + 0.76, WATER)]
        I.pipe(iron, shapes.curve(line, 3), 0.02, 9)
        shapes.lathe(iron, [(0.05, 0.0), (0.05, 0.012), (0.026, 0.024), (0.022, 0.04)], Matrix.Translation((rx, EDGE + 0.3, TOP - 0.004)), 12)


def _bollard(yard, x):
    """A cast mooring post on the plaza side, polished by rope, with a hawser left around it."""
    at = Matrix.Translation((x, EDGE - 0.42, 0))
    iron = yard("bollard", 60)
    shapes.lathe(iron, shapes.curve([(0.25, -0.01), (0.25, 0.035), (0.236, 0.05), (0.18, 0.06), (0.152, 0.09), (0.138, 0.16), (0.132, 0.3), (0.135, 0.4), (0.152, 0.45), (0.186, 0.475), (0.2, 0.505), (0.192, 0.54), (0.15, 0.572), (0.08, 0.588), (0.0, 0.592)], 2), at, 20)
    for k in range(6):
        a = k * math.pi / 3 + x
        shapes.bolt(iron, at @ Matrix.Translation((0.21 * math.cos(a), 0.21 * math.sin(a), 0.045)), 0.013)


def _rope(yard, x):
    rope = yard("rope", 80)
    line = []
    for k in range(76):
        a = 2 * math.pi * k / 24
        t = k / 75
        r = 0.158 + 0.008 * math.sin(a * 0.5)
        line.append((x + r * math.cos(a), EDGE - 0.42 + r * math.sin(a), 0.2 + 0.15 * t + 0.008 * math.sin(a + 1)))
    # The end falls to the ground and wanders off in a coil.
    for k in range(1, 58):
        a = 2 * math.pi * 3.125 + 2 * math.pi * k / 19
        t = min(1.0, k / 7)
        r = 0.158 + 0.13 * t + 0.0022 * k
        line.append((x - 0.36 * t + r * math.cos(a), EDGE - 0.42 - 0.1 * t + r * math.sin(a), 0.35 * (1 - t) ** 2 + 0.02 + 0.012 * (k / 19)))
    I.pipe(rope, line, 0.017, 6)


def _ring(yard, x):
    """A mooring ring on an eye, on the coping's face."""
    iron = yard("bollard", 60)
    at = Vector((x, EDGE - 0.012, 0.15))
    shapes.lathe(iron, [(0.045, -0.01), (0.045, 0.012), (0.03, 0.02), (0.022, 0.045), (0.0, 0.05)], Matrix.Translation(at) @ shapes.FRONT, 10)
    circle = [Vector((math.cos(q), -0.25 - 0.18 * math.sin(q), math.sin(q))) for q in (2 * math.pi * k / 18 for k in range(18))]
    middle = at + Vector((0, 0.0, -0.062))
    shapes.skin(iron, [[middle + d * 0.075 + (d.normalized() * math.cos(b) + Vector((0, 1, 0)) * math.sin(b)) * 0.012 for b in (2 * math.pi * j / 6 for j in range(6))] for d in circle], closed=True)


def _buoy(yard, x):
    """A cork lifebuoy on its board, hung from the railing, facing the plaza."""
    face = Matrix.Translation((x, LINE - 0.075, TOP + 0.6)) @ shapes.FRONT
    for k in range(24):
        a0, a1 = 2 * math.pi * k / 24, 2 * math.pi * (k + 1) / 24
        banded = k % 6 in (0,)
        bm = yard("buoy_red" if banded else "buoy", 80)
        r = 0.066 if banded else 0.062
        shapes.skin(bm, [[face @ Vector(((0.235 + r * math.cos(b)) * math.cos(a), (0.235 + r * math.cos(b)) * math.sin(a), 0.03 + r * 0.75 * math.sin(b))) for b in (2 * math.pi * j / 10 for j in range(10))] for a in (a0, a1)], False, False)
    for quarter in range(4):  # the grab line, looped between the bands
        a0 = math.pi / 2 * quarter + math.pi / 24
        line = []
        for k in range(7):
            a = a0 + (math.pi / 2) * k / 6
            r = 0.306 + 0.03 * math.sin(math.pi * k / 6)
            line.append(face @ Vector((r * math.cos(a), r * math.sin(a) - 0.02 * math.sin(math.pi * k / 6), 0.05)))
        I.pipe(yard("rope", 80), line, 0.008, 5)
    I.bar(yard("iron", 55), I.flat(0.04, 0.01), face @ Vector((-0.09, 0.0, -0.02)), face @ Vector((-0.09, 0.4, -0.02)), Vector((1, 0, 0)))
    I.bar(yard("iron", 55), I.flat(0.04, 0.01), face @ Vector((0.09, 0.0, -0.02)), face @ Vector((0.09, 0.4, -0.02)), Vector((1, 0, 0)))


def _water():
    """Black water under wind and rain, for the web scene to mirror the street in."""
    mat = bpy.data.materials.new("CanalWater")
    t = Tree(mat)
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    p = t.separate(pos)
    # Wind gets down between the walls along the canal, so the ripples run across it.
    bend = t.mul(t.sub(t.noise(pos, 0.22, detail=3.0).outputs["Fac"], 0.5), 3.0)
    swell = t.noise(t.combine(t.mul(p[0], 0.55), t.add(t.mul(p[1], 1.5), bend), 0.0), 1.0, detail=3.0, roughness=0.5).outputs["Fac"]
    ripple = t.noise(t.combine(t.mul(p[0], 1.3), t.add(t.mul(p[1], 3.2), bend), 4.0), 1.6, detail=4.0, roughness=0.55).outputs["Fac"]
    gusts = t.ramp(t.noise(pos, 0.11, detail=3.0).outputs["Fac"], [(0.38, (0.15, 0.15, 0.15, 1)), (0.62, (1, 1, 1, 1))])

    # Rings where drops land, each at its own age.
    def rings(scale, share):
        v = t.node("ShaderNodeTexVoronoi", feature="F1", inputs={"Scale": scale, "Randomness": 0.85})
        t.set(v, "Vector", t.combine(p[0], p[1], 0.0))
        chance = t.separate(v.outputs["Color"])
        reach = t.mul(t.add(chance[1], 0.25), 0.36)
        away = t.math("DIVIDE", t.abs(t.sub(v.outputs["Distance"], reach)), 0.05, clamp=True)
        return t.mul(t.sub(1.0, away), t.mul(t.lt(chance[0], share), t.sub(1.1, chance[1])))

    splash = t.add(rings(1.7, 0.55), t.mul(rings(3.1, 0.6), 0.7))
    height = t.add(t.mul(swell, 0.06), t.mul(t.mul(ripple, gusts), 0.035))
    height = t.add(height, t.mul(splash, 0.008))
    scum = t.ramp(t.noise(t.combine(t.mul(p[0], 0.35), p[1], 8.0), 0.7, detail=8.0, roughness=0.7).outputs["Fac"], [(0.6, (0, 0, 0, 1)), (0.72, (1, 1, 1, 1))])
    tone = t.mix_color(t.ramp(t.noise(pos, 0.18, detail=4.0).outputs["Fac"], [(0.35, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]), rgba("#0a0c09"), rgba("#17170e"))
    tone = t.mix_color(t.mul(scum, 0.35), tone, rgba("#2a2818"))
    gloss = t.add(t.mix_float(gusts, 0.05, 0.1), t.mul(scum, 0.05))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", height)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": gloss})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    return mat


def _bank_wall():
    """The far quay's masonry: coursed blocks, a dark band to the height of the last flood, and weed below."""
    mat = bpy.data.materials.new("BankWall")
    t = Tree(mat)
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    p = t.separate(pos)

    def step(value, low, high):
        return t.ramp(value, [(low, (0, 0, 0, 1)), (high, (1, 1, 1, 1))])

    brick = t.node("ShaderNodeTexBrick", offset=0.5, inputs={"Scale": 1.0, "Mortar Size": 0.014, "Mortar Smooth": 0.3, "Brick Width": 1.15, "Row Height": 0.36, "Color1": rgba("#6b6257"), "Color2": rgba("#4a433b"), "Mortar": rgba("#14110e")})
    t.set(brick, "Vector", t.combine(p[0], t.add(p[2], 0.02), 0.0))
    broad = t.noise(pos, 0.8, detail=6.0, roughness=0.62).outputs["Fac"]
    fine = t.noise(pos, 7.0, detail=6.0, roughness=0.7).outputs["Fac"]
    runs = t.noise(t.combine(t.mul(p[0], 5.0), 0.0, t.mul(p[2], 0.35)), 1.4, detail=5.0, roughness=0.65).outputs["Fac"]
    tone = t.mix_color(t.mul(fine, 0.6), brick.outputs["Color"], rgba("#2a2520"))
    tone = t.mix_color(t.mul(step(runs, 0.46, 0.62), 0.6), tone, rgba("#17130f"))
    tone = t.mix_color(t.mul(step(runs, 0.6, 0.66), t.mul(step(broad, 0.5, 0.6), 0.6)), tone, rgba("#6a3416"))
    tide = step(t.add(t.sub(-0.28, p[2]), t.mul(t.sub(runs, 0.5), 0.5)), 0.0, 0.08)
    tone = t.mix_color(t.mul(tide, 0.75), tone, rgba("#14140c"))
    weed = step(t.add(t.sub(-0.42, p[2]), t.mul(t.sub(runs, 0.5), 0.9)), 0.0, 0.05)
    tone = t.mix_color(t.mul(weed, 0.85), tone, t.mix_color(fine, rgba("#161d0b"), rgba("#4a5524")))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 0.8, "Distance": 0.03})
    t.set(bump, "Height", t.add(t.mul(brick.outputs["Fac"], -1.0), fine))
    bsdf = t.principled(**{"Base Color": tone, "Roughness": t.mix_float(tide, 0.6, 0.25)})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    return mat


def _canal(yard):
    """The water. The buildings hide most of it, and what is close to the railing gets the most texture."""
    bands = ((EDGE + 0.3, 44.0, 13.0, 2.6), (44.0, 51.0, 19.0, 1.5), (51.0, BANK + 0.1, 30.0, 0.85))
    water = yard("water")
    for y0, y1, wide, share in bands:
        _sheet(water, -90.0, -wide, y0, y1, WATER, 0.1)
        for k in range(4):  # squarish pieces pack closer than strips
            _sheet(water, wide * (k / 2 - 1), wide * (k / 2 - 0.5), y0, y1, WATER, share)
        _sheet(water, wide, 90.0, y0, y1, WATER, 0.1)


def _sheet(bm, x0, x1, y0, y1, z, share):
    layer = I.layout(bm)
    texels = bm.faces.layers.float.get("texels") or bm.faces.layers.float.new("texels")
    face = bm.faces.new([bm.verts.new(p) for p in ((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))])
    for loop in face.loops:
        loop[layer].uv = (loop.vert.co.x, loop.vert.co.y)
    face[texels] = share


def _bank(yard):
    """The far bank's wall, and the wharf on top of it."""
    stone, street = yard("bank_wall"), yard("street")
    for x0, x1, share in ((-90.0, -30.0, 0.1), (-30.0, 0.0, 1.0), (0.0, 30.0, 1.0), (30.0, 90.0, 0.1)):
        _sheet(street, x0, x1, BANK + 0.55, BANK + 6.0, 0.0, share * 0.35)
        for z0, z1, y, lip in ((WATER - 0.05, -0.13, BANK, 0.0), (-0.13, 0.13, BANK - 0.09, 0.03)):
            deep = 0.75 if lip else 0.3
            ring = [(y + 0.0, z0), (y, z1 - lip), (y + lip * 0.4, z1 - lip * 0.35), (y + lip * 1.2, z1), (y + deep, z1), (y + deep, z0)]
            shapes.skin(stone, [[(x, py, pz) for py, pz in ring] for x in (x0, x1)], False, False)
            I.spare(stone, share)


def _wharf_lamp(yard, x, glass):
    """An iron post with an opal globe under a tin hat."""
    y, iron = BANK + 1.1, yard("bank_iron", 60)
    at = Matrix.Translation((x, y, 0.0))
    shapes.lathe(iron, [(0.17, 0.0), (0.17, 0.1), (0.12, 0.16), (0.11, 0.5), (0.13, 0.54), (0.07, 0.62), (0.05, 1.0), (0.042, 3.5), (0.07, 3.54), (0.07, 3.6), (0.04, 3.64), (0.05, 3.72), (0.1, 3.76)], at, 12)
    shapes.lathe(iron, [(0.27, 4.03), (0.28, 4.04), (0.12, 4.14), (0.05, 4.22), (0.02, 4.32), (0.0, 4.34)], at, 14)
    bm = bmesh.new()
    shapes.lathe(bm, [(0.0, 3.76), (0.1, 3.77), (0.155, 3.85), (0.165, 3.93), (0.14, 4.02), (0.0, 4.06)], at, 14)
    globe = shapes.finished(f"LampGlassWharf{round(x)}", bm, glass, 80)
    globe["bake"] = "Emissive"
    globe.visible_shadow = False  # or it would keep in the light of the lamp inside it
    light = bpy.data.lights.new(f"WharfLight{round(x)}", "POINT")
    light.energy, light.color, light.shadow_soft_size = 300, rgba("#ffb872")[:3], 0.14
    obj = bpy.data.objects.new(light.name, light)
    obj.location = (x, y, 3.92)
    bpy.context.scene.collection.objects.link(obj)


def _crane(yard, x):
    """A hand crane that swings out over the water, with a crate left hanging from its hook."""
    iron, wood = yard("bank_iron", 60), yard("fender")
    foot = Vector((x, BANK + 1.3, 0.0))
    shapes.lathe(iron, [(0.75, 0.0), (0.75, 0.14), (0.62, 0.18), (0.6, 0.3), (0.34, 0.42), (0.26, 0.9), (0.2, 1.0), (0.17, 4.3), (0.24, 4.34), (0.24, 4.5), (0.1, 4.56), (0.0, 4.6)], Matrix.Translation(foot), 16)
    tip = foot + Vector((-2.3, -3.6, 6.4))
    out = (tip - foot).normalized()
    across = Vector((out.y, -out.x, 0)).normalized()
    heel = foot + Vector((0, 0, 1.1))
    for s in (-1, 1):
        I.bar(iron, I.channel(0.2, 0.07, 0.014), heel + across * s * 0.24, tip + across * s * 0.09, Vector((0, 0, 1)))
        I.pipe(iron, [foot + Vector((0, 0, 4.42)) + across * s * 0.12, tip + across * s * 0.1], 0.022, 6)
    for k in range(1, 8):  # the lattice between the jib's two sides
        a, b = (heel.lerp(tip, (k + d) / 8.5) for d in (0.0, 0.5))
        wide = 0.24 - 0.15 * k / 8.5
        I.bar(iron, I.flat(0.05, 0.012), a - across * wide, b + across * wide, out)
        I.bar(iron, I.flat(0.05, 0.012), b + across * wide, heel.lerp(tip, min(1.0, (k + 1) / 8.5)) - across * wide, out)
    turn = Vector((1, 0, 0)).rotation_difference(across).to_matrix().to_4x4()
    # The winch: a drum between two toothed wheels, and its crank.
    winch = Matrix.Translation(foot + Vector((0, 0, 1.55)) + out * 0.42) @ turn @ Matrix.Rotation(math.pi / 2, 4, "Y")
    shapes.lathe(iron, [(0.0, -0.3), (0.4, -0.3), (0.42, -0.28), (0.4, -0.24), (0.14, -0.23), (0.14, 0.23), (0.27, 0.24), (0.28, 0.28), (0.0, 0.3)], winch, 24, lambda a, t: 1 - 0.05 * (math.sin(a * 24) > 0) * (t < 0.4))
    I.pipe(iron, [winch @ Vector(p) for p in ((0, 0, -0.3), (0, 0, -0.42), (0.38, 0, -0.44), (0.38, 0, -0.7))], 0.02, 6)
    shapes.lathe(iron, [(0.0, -0.04), (0.17, -0.04), (0.13, 0.0), (0.17, 0.04), (0.0, 0.04)], Matrix.Translation(tip) @ turn @ Matrix.Rotation(math.pi / 2, 4, "Y"), 14)
    hook = tip + Vector((0, 0, -3.6))
    I.chain(yard("chain", 70), [tip + Vector((0, 0, -0.16)), hook], 0.014, 0.11)
    I.pipe(yard("chain", 70), [winch @ Vector((0.0, 0.14, 0)), tip + Vector((0, 0, 0.17))], 0.014, 5)
    box = hook + Vector((0, 0, -1.25))
    for dx in (-0.45, 0.45):
        for dy in (-0.35, 0.35):
            I.pipe(yard("rope", 80), [hook, box + Vector((dx, dy, 0.4))], 0.012, 5)
    for k in range(4):
        shapes.block(wood, box + Vector((0, 0, -0.3 + 0.2 * k)), (0.96, 0.76, 0.185), 0.012, segments=1)


def _bank_fittings(yard):
    """What breaks up the far wall: timber fenders, a ladder, and mooring rings."""
    wood, iron = yard("fender"), yard("bank_iron", 60)
    for x in (-21.0, -13.5, -6.0, 1.5, 9.0, 16.5, 24.0):
        I.bar(wood, I.timber(0.26, 0.24, 0.03), (x, BANK - 0.17, WATER - 0.1), (x, BANK - 0.17, 0.2), Vector((1, 0, 0)))
        shapes.lathe(iron, [(0.14, 0.0), (0.17, 0.05), (0.13, 0.2), (0.12, 0.42), (0.18, 0.47), (0.18, 0.53), (0.1, 0.58), (0.0, 0.59)], Matrix.Translation((x + 2.4, BANK + 0.3, 0.13)), 12)
    for x in (-9.2, 12.4):
        for s in (-1, 1):
            I.pipe(iron, [(x + s * 0.22, BANK - 0.16, WATER - 0.1), (x + s * 0.22, BANK - 0.16, 0.6), (x + s * 0.22, BANK + 0.1, 0.85), (x + s * 0.22, BANK + 0.4, 0.75), (x + s * 0.22, BANK + 0.45, 0.13)], 0.025, 6)
        for k in range(4):
            I.pipe(iron, [(x - 0.22, BANK - 0.16, WATER + 0.12 + k * 0.24), (x + 0.22, BANK - 0.16, WATER + 0.12 + k * 0.24)], 0.018, 5)


def make_materials():
    return {
        "iron": I.paint("QuayIron", "#56604f", size=0.22, worn=0.5, rust=0.75, dirt=0.5, rough=0.28, drops=0.25),
        "bollard": I.paint("QuayBollard", "#4a4e46", size=0.35, worn=0.6, rust=0.7, dirt=0.6, rough=0.28, drops=0.2),
        "chain": I.paint("QuayChain", "#6a5a48", size=0.15, worn=0.7, rust=0.8, dirt=0.5, rough=0.4),
        "rope": M.grimy("QuayRope", "#8a7248", 0.85, scale=30.0, dirt="#4a3a22"),
        "buoy": I.paint("QuayBuoy", "#d9ccb0", size=0.25, worn=0.35, rust=0.2, dirt=0.4, rough=0.35, primer="#a08a68"),
        "buoy_red": I.paint("QuayBuoyRed", "#a02c1c", size=0.25, worn=0.35, rust=0.2, dirt=0.4, rough=0.35, primer="#a08a68"),
        "water": _water(),
        "bank_wall": _bank_wall(),
        "street": M.sidewalk(),
        "fender": M.wood("BankFender", "#3a2c1e", 0.3),
        "bank_iron": M.grimy("BankIron", "#3a332c", 0.5, scale=4.0, dirt="#5a2c14"),
    }


def quay(lampglass):
    """Builds both sides of the canal and the water between."""
    mats = make_materials()
    yard = I.Yard()
    _railing(yard)
    _landing(yard)
    for x in (-7.4, 2.9, 6.2):
        _bollard(yard, x)
    _rope(yard, 2.9)
    for x in (-9.6, -4.9, 0.5, 8.6):
        _ring(yard, x)
    _buoy(yard, -4.5)
    parts = yard.finish("Quay", mats, "Far", near=6.0, share=1.6)
    coping = _coping()
    coping["bake"], coping["laid_out"] = "Far", "rectangles"
    canal, bank = I.Yard(), I.Yard()
    _canal(canal)
    _bank(bank)
    _bank_fittings(bank)
    for x in (-13.0, 4.6, 20.5):
        _wharf_lamp(bank, x, lampglass)
    _crane(bank, 13.2)
    return [*parts, coping, *canal.finish("Canal", mats, "Canal", near=30.0), *bank.finish("Wharf", mats, "Bank", near=30.0)]
