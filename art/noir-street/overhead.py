"""What hangs over the plaza: the iron arch into Theatre Row, strings of wet pennants,
the wires, and the boxes and brackets that carry the neon."""

import math
import random

import bpy
import ironwork as I
import materials as M
import numpy as np
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from nodes import Tree, rgba

# The arch over the left lane: where it stands, the lane's middle, and half the span between its posts.
GATE_X, GATE_Y, SPAN = -10.9, 14.0, 1.85
SPRING, RISE = 4.62, 0.95


def scroll(kind, turns=1.15, power=2.4, steps=28):
    """A wrought scroll as (x, y) points: a "C" curls both ends the same way, an "S" opposite ways.
    It is 1 long and centered."""
    # Steps shorten as the curl tightens, so that it stays round.
    fine = np.linspace(0, 1, 200)
    stops = np.interp(np.linspace(0, 1, steps // 2 + 1), 0.4 * fine + 0.6 * fine**power, fine)
    stops = [*(-stops[:0:-1]), *stops]
    points = [Vector((0, 0))]
    for a, b in zip(stops, stops[1:]):
        t = (a + b) / 2
        turn = turns * 2 * math.pi * abs(t) ** power * (1 if kind == "S" else math.copysign(1, t))
        points.append(points[-1] + Vector((math.cos(turn), math.sin(turn))) * (b - a))
    low = Vector((min(p.x for p in points), min(p.y for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points)))
    return [(p - (low + high) / 2) / (high.x - low.x) for p in points]


def ribbon(bm, points, normal, wide, thick):
    """A flat bar forged along a line, on edge: its width stands along `normal`. It thins toward its ends."""
    rings = []
    for i, p in enumerate(points):
        ahead = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        out = ahead.cross(normal)
        t = thick / 2 * (1 - 0.45 * abs(2 * i / (len(points) - 1) - 1) ** 3)
        rings.append([p + normal * u * wide / 2 + out * v * t for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    shapes.skin(bm, rings)


# ------------------------------------------------------------------ the arch
def _gate_post(iron, brass, at):
    """A cast post: a paneled pedestal, a fluted shaft, a leafy cap, and a ball with a spike."""
    shapes.skin(iron, [[at @ Vector(v) for v in shapes.round_rect(*step, per_corner=4)] for step in ((0.2, 0.2, 0.02, 0.0), (0.2, 0.2, 0.02, 0.16), (0.185, 0.185, 0.02, 0.18), (0.16, 0.16, 0.015, 0.2), (0.155, 0.155, 0.015, 0.95), (0.175, 0.175, 0.015, 0.98), (0.185, 0.185, 0.015, 1.02), (0.175, 0.175, 0.015, 1.06), (0.12, 0.12, 0.015, 1.1))])
    for quarter in range(4):
        face = at @ Matrix.Rotation(quarter * math.pi / 2, 4, "Z") @ Matrix.Translation((0, -0.157, 0.575)) @ shapes.FRONT
        shapes.skin(iron, [[face @ Vector((x, y, z)) for x, y, _ in shapes.round_rect(hx, hy, 0.03, 0, 3)] for hx, hy, z in ((0.105, 0.3, 0.0), (0.105, 0.3, 0.012), (0.09, 0.285, 0.018), (0.08, 0.275, 0.004))])
    shaft = [(0.12, 1.08), (0.12, 1.12), (0.095, 1.15), (0.1, 1.2), (0.078, 1.24), (0.068, 1.3), (0.0675, 1.36), (0.0625, 3.54), (0.062, 3.6), (0.075, 3.63), (0.08, 3.67), (0.06, 3.7), (0.06, 4.3), (0.075, 4.34), (0.105, 4.44), (0.125, 4.52), (0.13, 4.6), (0.12, 4.66), (0.1, 4.68), (0.1, 5.02), (0.13, 5.05), (0.13, 5.09), (0.08, 5.13), (0.05, 5.17)]
    # Ten flutes run between plain ends, each drawn with four of the forty sides.
    ends = [t / (len(shaft) - 1) for t in (5.5, 7.5)]
    shapes.lathe(iron, shaft, at, 40, lambda a, t: 1 - 0.13 * abs(math.sin(a * 5)) * (ends[0] < t < ends[1]))
    shapes.lathe(brass, [(0.05, 5.16), (0.034, 5.19), (0.06, 5.22), (0.085, 5.27), (0.092, 5.32), (0.08, 5.38), (0.045, 5.42), (0.022, 5.46), (0.03, 5.49), (0.014, 5.54), (0.0, 5.72)], at, 20)


def _on_arch(u, inset=0.0):
    return SPRING + (RISE - inset) * math.sqrt(max(0.0, 1 - (u / (SPAN - inset)) ** 2))


def arch_gate(text_mesh):
    """The arch, facing the plaza, with its enamel board lit by a rim of small bulbs."""
    mats = {
        "iron": I.paint("GateIron", "#5d6654", size=0.3, worn=0.45, rust=0.8, dirt=0.5, rough=0.3),
        "gold": I.paint("GateGold", "#b88a3c", size=0.25, worn=0.4, rust=0.3, dirt=0.6, rough=0.3),
        "enamel": I.paint("GateEnamel", "#6a1712", size=0.3, worn=0.28, rust=0.5, dirt=0.35, rough=0.14),
        "letters": I.paint("GateLetters", "#e6d8b0", size=0.25, worn=0.22, rust=0.6, dirt=0.3, rough=0.16),
        "bulb": M.simple("GateBulb", "#ffe6b8", 0.3, 0.0, "#ffbe6a", 3.5),
        "dead": M.simple("GateBulbDead", "#8a7a5c", 0.15),
    }
    yard = I.Yard()
    iron, fine, gold = yard("iron"), yard("iron", 70), yard("gold", 60)
    stand = Matrix.Translation((GATE_X, GATE_Y, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Z")
    normal = stand.to_3x3() @ Vector((0, 1, 0))

    def at(u, z, back=0.0):
        return stand @ Vector((u, back, z))

    def curl(kind, middle, size, turn, flip=1, wide=0.045, thick=0.017, **shape):
        """A scroll about a point, `size` long, turned by degrees, and mirrored if `flip` is -1."""
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        points = []
        for p in scroll(kind, **shape):
            x, y = p.x * size, p.y * size
            points.append(at(middle[0] + flip * (x * c - y * s), middle[1] + x * s + y * c))
        ribbon(fine, points, normal, wide, thick)

    for s in (-1, 1):
        _gate_post(fine, gold, stand @ Matrix.Translation((s * SPAN, 0, 0)))
    # Two arches, one inside the other, with rings between, and the bar they stand on.
    for inset, wide in ((0.0, 0.07), (0.17, 0.05)):
        turns = [math.pi * k / 36 for k in range(37)]
        ribbon(fine, [at(-(SPAN - inset) * math.cos(a), SPRING + (RISE - inset) * math.sin(a)) for a in turns], normal, wide, 0.03)
    for k in range(1, 20):
        a = math.pi * k / 20
        middle = at(-(SPAN - 0.085) * math.cos(a), SPRING + (RISE - 0.085) * math.sin(a))
        ring = [middle + (stand.to_3x3() @ Vector((math.cos(q), 0, math.sin(q)))) * 0.068 for q in (2 * math.pi * j / 9 for j in range(9))]
        shapes.skin(fine, [[middle + (p - middle) * r + normal * w for r, w in ((1.0, -0.018), (1.0, 0.018), (0.8, 0.018), (0.8, -0.018))] for p in ring], closed=True)
    for z in (SPRING - 0.05, SPRING - 0.24):
        I.bar(iron, I.timber(0.06, 0.035, 0.008), at(-SPAN, z), at(SPAN, z), normal)
    for k in range(23):
        u = -SPAN + 2 * SPAN * (k + 0.5) / 23
        I.bar(fine, I.flat(0.03, 0.012), at(u, SPRING - 0.23), at(u, SPRING - 0.06), normal)
    for s in (-1, 1):
        # Brackets into the posts, spandrels beside the board, and the crest over the arch.
        curl("C", (s * 1.28, SPRING - 0.63), 1.12, 42, s, 0.05, 0.02, turns=0.95, power=1.9)
        curl("C", (s * 1.62, SPRING - 0.52), 0.42, 45, s, 0.04, 0.015)
        curl("C", (s * 1.5, SPRING + 0.2), 0.36, 80, s, 0.04, 0.015)
        curl("S", (s * 0.66, _on_arch(0.66) + 0.2), 0.95, -24, s, 0.05, 0.019, turns=1.2)
        curl("C", (s * 1.28, _on_arch(1.28) + 0.13), 0.5, -46, s, 0.045, 0.016)
        curl("C", (s * 0.2, SPRING + RISE + 0.33), 0.5, 88, -s, 0.045, 0.016)
        for u in (0.32, 1.02, 1.5):  # collars
            shapes.block(iron, at(s * u, _on_arch(u) + 0.03), (0.075, 0.075, 0.06), 0.01, None, 1)
    shapes.lathe(gold, shapes.curve([(0.0, -0.02), (0.05, 0.0), (0.03, 0.04), (0.07, 0.1), (0.075, 0.15), (0.04, 0.2), (0.02, 0.25), (0.035, 0.29), (0.012, 0.35), (0.0, 0.62)], 2), stand @ Matrix.Translation((0, 0, SPRING + RISE + 0.03)), 12)

    # The board: an enameled pan with a rolled rim, hung in front of the bars.
    z, half, tall = SPRING + 0.44, 1.32, 0.235
    board = stand @ Matrix.Translation((0, -0.03, z))
    pan = yard("enamel", 60)
    shapes.skin(pan, [[board @ Vector((x, -y, v)) for x, v, _ in shapes.round_rect(half + e, tall + e, 0.07 + e, 0, 5)] for e, y in ((-0.004, 0.0), (0.0, 0.004), (0.0, 0.07), (-0.004, 0.078), (-0.014, 0.08), (-0.022, 0.076), (-0.026, 0.066), (-0.03, 0.062))])
    for s in (-1, 1):
        I.bar(iron, I.flat(0.04, 0.012), at(s * 0.9, SPRING - 0.05, 0.02), at(s * 0.9, _on_arch(0.9, 0.17), 0.02), stand.to_3x3() @ Vector((1, 0, 0)))
    rnd = random.Random(15)
    edge = shapes.round_rect(half - 0.055, tall - 0.055, 0.03, 0, 2)
    path = [Vector((x, 0, v)) for x, v, _ in edge]
    path.append(path[0])
    for a, b in zip(path, path[1:]):
        count = round((b - a).length / 0.105)
        for k in range(count):
            spot = board @ Matrix.Translation(a.lerp(b, k / count) + Vector((0, -0.062, 0))) @ shapes.FRONT
            shapes.lathe(gold, [(0.017, 0.0), (0.011, 0.012)], spot, 5)
            shapes.lathe(yard("dead" if rnd.random() < 0.14 else "bulb", 80), [(0.009, 0.01), (0.0165, 0.024), (0.0145, 0.036), (0.0, 0.043)], spot, 6)
    # The bulbs are too small to bake their own light onto the board, so this stands in for them.
    light = bpy.data.lights.new("GateBoard", "AREA")
    light.shape, light.size, light.size_y = "RECTANGLE", 2 * half, 0.3
    light.energy, light.color = 9, rgba("#ffbe6a")[:3]
    lamp = bpy.data.objects.new("GateBoard", light)
    bpy.context.scene.collection.objects.link(lamp)
    lamp.matrix_world = board @ Matrix.Translation((0, -0.6, 0)) @ Matrix.Rotation(math.pi / 2, 4, "X")
    lamp.visible_camera = lamp.visible_glossy = False
    parts = yard.finish("Gate", mats, "Left", near=9.0)
    word = text_mesh("THEATRE ROW", "Teko", 0.45, extrude=0.007)
    word.data.transform(board @ Matrix.Translation((0, -0.066, -0.012)) @ word.matrix_world.to_3x3().to_4x4())
    word.rotation_euler = (0, 0, 0)
    word.data.materials.clear()
    word.data.materials.append(mats["letters"])
    S.unfold(word)
    word["bake"], word["laid_out"] = "Left", "rectangles"
    return [*parts, word]


# -------------------------------------------------------- pennants and wires
STRINGS = (((-11.0, 6.0, 7.2), (11.0, 9.0, 7.6), 1.3), ((-11.0, 22.0, 8.6), (11.3, 14.5, 8.0), 1.1))
FLAGS = 29


def _hook(yard, at, side):
    """An eye bolted to a wall, for a line to tie to."""
    iron = yard("iron", 60)
    wall = Matrix.Translation(at) @ Matrix.Rotation(side * math.pi / 2, 4, "Y")
    I.plate(iron, [(x, y) for x, y, _ in shapes.round_rect(0.05, 0.07, 0.02, 0, 3)], 0.012, wall @ Matrix.Translation((0, 0, -0.012)) @ Matrix.Rotation(math.pi, 4, "X"), 0.003)
    ring = [Vector((-side * (0.05 + 0.035 * math.cos(a)), 0, 0.035 * math.sin(a))) for a in (2 * math.pi * k / 12 for k in range(13))]
    I.pipe(iron, [Vector(at) + p for p in ring], 0.008, 6)


def pennants():
    """Two strings of faded pennants, hemmed over a cord, heavy with rain, and a few torn."""
    mats = {"iron": I.paint("PennantIron", "#4c4a42", size=0.2, worn=0.6), "cord": M.grimy("PennantCord", "#7a6848", 0.85, scale=20.0)}
    for key, dye in (("a", "#a63a26"), ("b", "#cb9640"), ("c", "#54754f"), ("d", "#cdbb98")):
        mats[key] = _cloth(f"Pennant{key.upper()}", dye)
    yard = I.Yard()
    rnd = random.Random(21)
    for a, b, drop in STRINGS:
        a, b = Vector(a), Vector(b)
        line = I.sag(a, b, drop, 60)
        I.pipe(yard("cord", 80), line, 0.009, 4)
        for end, side in ((a, -1), (b, 1)):
            _hook(yard, end, side)
            tail = [end + Vector((-side * (0.06 + 0.02 * math.sin(k)), 0.01 * k, -0.07 * k)) for k in range(6)]
            I.pipe(yard("cord", 80), tail, 0.008, 5)
        for i in range(1, FLAGS):
            _pennant(yard, "abcabd"[i % 6], line[2 * i], line[2 * i + 2], rnd, i)
    return yard.finish("Pennant", mats, "Far", near=9.0)


def _pennant(yard, cloth, p, q, rnd, seed):
    """One triangle of cloth. Its folds deepen toward the tip, which the rain has curled."""
    rows, columns = 6, 5
    along = q - p
    out = along.cross(I.UP).normalized()
    long = rnd.uniform(0.36, 0.44)
    lean, curl, fold = rnd.uniform(-0.1, 0.1), rnd.choice((-1, 1)) * rnd.uniform(0.5, 1.6), rnd.uniform(0.6, 1.4)
    phase, blow = rnd.uniform(0, 6.3), rnd.uniform(-0.12, 0.16)
    torn = rnd.random() < 0.2
    points = np.zeros((rows + 1, columns + 1, 3))
    for r in range(rows + 1):
        t = r / rows
        # Down the cloth's middle: it hangs, swings out a little, and curls at the tip.
        bend = curl * max(0.0, t - 0.55) ** 2 * 4
        down = long * (t - 0.18 * abs(bend) * t)
        away = long * (blow * t + 0.45 * bend * t)
        for c in range(columns + 1):
            u = c / columns
            across = (0.5 + (u - 0.5) * (0.97 - 0.93 * t)) * (1 - 0.06 * t) + lean * t + 0.03 * t
            wave = 0.028 * fold * t**0.7 * math.sin(u * 7.5 + phase + t * 2) * min(1.0, 2.2 * (1.05 - t))
            slack = 0.012 * math.sin(math.pi * u) * (1 - t)
            points[r, c] = p + along * across + out * (away + wave) - I.UP * (down + slack)
    gone = set()
    if torn:
        r0, c0 = rnd.choice(((rows - 1, 2), (rows - 2, 3), (2, 4), (2, 0)))
        gone = {(r, c) for r in range(rows) for c in range(columns) if math.hypot((r - r0) * 0.8, c - c0) < rnd.uniform(1.1, 2.0)}
        points[1:, :, 2] += S.noise(points[1:].reshape(-1, 3).astype(np.float32), 0.05, 2, seed).reshape(rows, -1) * 0.02
    bm = yard(cloth, 80, sheet=True)
    layer = I.layout(bm)
    normals = np.cross(np.gradient(points, axis=1), np.gradient(points, axis=0))
    normals /= np.maximum(np.linalg.norm(normals, axis=2, keepdims=True), 1e-9)
    for face in (1, -1):
        skin = points + normals * 0.0022 * face
        verts = [[bm.verts.new(skin[r, c]) for c in range(columns + 1)] for r in range(rows + 1)]
        for r in range(rows):
            for c in range(columns):
                if (r, c) in gone:
                    continue
                ring = [(r, c), (r, c + 1), (r + 1, c + 1), (r + 1, c)]
                made = bm.faces.new([verts[i][j] for i, j in (ring if face > 0 else ring[::-1])])
                for loop, (i, j) in zip(made.loops, ring if face > 0 else ring[::-1]):
                    t = i / rows
                    loop[layer].uv = ((0.5 + (j / columns - 0.5) * (1 - 0.95 * t)) * along.length + 2 * face, t * long)
        for vert in [v for line in verts for v in line if not v.link_faces]:
            bm.verts.remove(vert)
    # The hem, stitched around the cord.
    I.pipe(yard(cloth, 80), [p + along * 0.02 - I.UP * 0.004, p + along * 0.5 - I.UP * 0.007, p + along * 0.98 - I.UP * 0.004], 0.0165, 6)


def _cloth(name, dye):
    """Cotton whose dye has run: pale where the sun got it, dark where water hangs, spotted with soot."""
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    p = t.separate(pos)
    broad = t.noise(pos, 2.6, detail=5.0, roughness=0.6).outputs["Fac"]
    fine = t.noise(pos, 24.0, detail=5.0, roughness=0.7).outputs["Fac"]
    streak = t.noise(t.combine(t.mul(p[0], 22.0), t.mul(p[1], 22.0), t.mul(p[2], 2.0)), 1.0, detail=4.0).outputs["Fac"]
    tone = t.mix_color(t.ramp(broad, [(0.35, (0, 0, 0, 1)), (0.7, (0.55, 0.55, 0.55, 1))]), rgba(dye), rgba("#c4b490"))
    tone = t.mix_color(t.ramp(streak, [(0.45, (0, 0, 0, 1)), (0.7, (0.6, 0.6, 0.6, 1))]), tone, t.mix_color(0.7, rgba(dye), rgba("#120d0a")))
    tone = t.mix_color(t.ramp(fine, [(0.58, (0, 0, 0, 1)), (0.7, (0.6, 0.6, 0.6, 1))]), tone, rgba("#2a2018"))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 0.4, "Distance": 0.01})
    t.set(bump, "Height", fine)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": t.mix_float(broad, 0.42, 0.7)})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    return mat


# Each span's ends, on the buildings' faces, and how far it hangs.
WIRES = (((-11.0, 4.0, 9.0), (11.0, 5.5, 8.4), 0.9), ((-11.0, 11.5, 10.5), (11.0, 11.5, 9.4), 0.9), ((-11.0, 26.0, 10.0), (11.3, 25.0, 10.2), 0.9))


def wires():
    """Power and telephone lines strung between the walls on porcelain insulators."""
    mats = {"iron": I.paint("WireIron", "#4c4a42", size=0.2, worn=0.6), "cable": M.simple("WireCable", "#16130f", 0.5), "porcelain": M.simple("WirePorcelain", "#b9ab92", 0.15)}
    yard = I.Yard()
    iron, cable, white = yard("iron", 60), yard("cable", 80), yard("porcelain", 60)
    rnd = random.Random(33)
    for a, b, drop in WIRES:
        ends = []
        for end, side in ((Vector(a), -1), (Vector(b), 1)):
            # A bracket off the wall carries three insulators on a crossarm.
            wall = end + Vector((0, 0, 0.1))
            I.plate(iron, [(x, y) for x, y, _ in shapes.round_rect(0.06, 0.16, 0.015, 0, 2)], 0.012, Matrix.Translation(wall) @ Matrix.Rotation(-side * math.pi / 2, 4, "Y") @ Matrix.Rotation(math.pi / 2, 4, "Z"))
            arm = wall + Vector((-side * 0.3, 0, -0.06))
            I.bar(iron, I.flat(0.05, 0.02), wall + Vector((0, 0, -0.06)), arm + Vector((-side * 0.03, 0, 0)), Vector((0, 1, 0)))
            I.pipe(iron, [wall + Vector((0, 0, 0.12)), arm], 0.009, 6)
            I.bar(iron, I.angle(0.055, 0.008), arm + Vector((0, -0.36, 0.0)), arm + Vector((0, 0.36, 0.0)), Vector((-side, 0, 0)))
            spots = []
            for dy in (-0.3, 0.02, 0.3):
                at = Matrix.Translation(arm + Vector((-side * 0.02, dy, 0.0)))
                shapes.lathe(white, [(0.02, 0.01), (0.045, 0.025), (0.047, 0.045), (0.03, 0.06), (0.03, 0.068), (0.04, 0.08), (0.04, 0.1), (0.025, 0.112), (0.0, 0.118)], at, 8)
                spots.append(at.translation + Vector((0, 0, 0.066)))
            ends.append(spots)
        for k, (start, finish) in enumerate(zip(*ends)):
            thick = (0.013, 0.009, 0.0075)[k]
            I.pipe(cable, I.sag(start, finish, drop * (1.0, 0.88, 1.12)[k] + rnd.uniform(-0.05, 0.05), 24), thick, 4)
    return yard.finish("Wire", mats, "Far", near=9.0)


# ------------------------------------------------------------ the neon's boxes
def sign_box(page, cx, y, z, width, height, side, wall, bake, tube):
    """The sheet-iron box behind a neon sign, whose front is at y - 0.01, and what holds it to
    the wall at x = side * wall. `tube` is the lettering, which the box's glass posts reach."""
    paint = {"about": "#1f3a3c", "projects": "#3a1c2c", "home": "#46281e", "story": "#3b3226"}.get(page, "#2c2a28")
    mats = {
        "pan": I.paint(f"SignPan_{page}", paint, size=0.35, worn=0.36, rust=0.75, dirt=0.4, rough=0.24),
        "iron": I.paint(f"SignIron_{page}", "#4f4c43", size=0.22, worn=0.55, rust=0.8, dirt=0.5),
        "cable": M.simple(f"SignCable_{page}", "#14110e", 0.5),
        "glass": M.simple(f"SignPost_{page}", "#b9ab92", 0.12),
    }
    yard = I.Yard()
    pan, iron, fine = yard("pan", 60), yard("iron"), yard("iron", 70)
    front = Matrix.Translation((cx, y, z))
    hx, hz, corner = width / 2, height / 2, min(0.07, height / 6)

    def ring(inset, depth):
        return [front @ Vector((x, depth, v)) for x, v, _ in shapes.round_rect(hx - inset, hz - inset, max(0.004, corner - inset), 0, 5)]

    # A pan with a rolled lip in front, pressed a little in the middle, and a flanged back.
    shapes.skin(pan, [ring(i, d) for i, d in ((0.04, 0.012), (0.034, 0.006), (0.03, -0.004), (0.024, -0.02), (0.015, -0.026), (0.006, -0.022), (0.0, -0.01), (0.0, 0.128), (-0.006, 0.132), (-0.006, 0.142), (0.0, 0.146), (0.03, 0.146))])
    # Ribs across the back stiffen it.
    for k in range(1, max(2, round(height / 0.45))):
        v = -hz + height * k / max(2, round(height / 0.45))
        I.bar(pan, I.timber(0.035, 0.014, 0.004), front @ Vector((-hx + 0.05, 0.15, v)), front @ Vector((hx - 0.05, 0.15, v)), Vector((0, 0, 1)))
    # Screws around the lip.
    for a, b in (((-hx, -hz), (hx, -hz)), ((-hx, hz), (hx, hz)), ((-hx, -hz), (-hx, hz)), ((hx, -hz), (hx, hz))):
        for p in I.between((*a, 0), (*b, 0), 0.3, 0.12):
            way = Vector((p.x if abs(p.x) == hx else 0, 0, p.y if abs(p.y) == hz else 0)).normalized()
            I.rivets(fine, [front @ Vector((p.x, 0.06, p.y))], way, 0.011, 6)

    # Glass posts hold the tube off the pan: some of its own points, spread as far apart as they go.
    co = np.array([tuple(tube.matrix_world @ v.co) for v in tube.data.vertices])
    chosen = [0]
    away = np.linalg.norm(co - co[0], axis=1)
    while away.max() > 0.24 and len(chosen) < 40:
        chosen.append(int(away.argmax()))
        away = np.minimum(away, np.linalg.norm(co - co[chosen[-1]], axis=1))
    for k in chosen:
        px, py, pz = co[k]
        shapes.lathe(yard("glass", 70), [(0.013, 0.0), (0.013, 0.006), (0.006, 0.012), (0.006, 0.05), (0.009, 0.056), (0.009, max(0.06, y + 0.012 - py))], Matrix.Translation((px, y + 0.012, pz)) @ shapes.FRONT, 5)

    # The transformer behind, with its louvers, and its cable to the wall.
    bx = cx + side * (hx - min(0.24, hx * 0.55))
    bz = z - hz + min(0.26, hz * 0.6)
    shapes.block(iron, (bx, y + 0.215, bz), (0.3, 0.13, 0.2), 0.012, None, 1)
    for k in range(4):
        shapes.block(iron, (bx, y + 0.283, bz - 0.05 + k * 0.034), (0.2, 0.012, 0.012), 0.003, None, 1)
    root = side * wall
    loop = [(bx, y + 0.22, bz + 0.1), (bx, y + 0.23, bz + 0.2), (bx + side * 0.12, y + 0.25, bz + 0.26), ((bx + root) / 2 + side * 0.06, y + 0.24, bz + 0.12), (root - side * 0.05, y + 0.22, bz + 0.2), (root - side * 0.03, y + 0.22, bz + 0.5)]
    I.pipe(yard("cable", 80), shapes.curve(loop, 4), 0.011, 7)

    # Two arms from the wall, the upper one stayed from above and below by scrolls.
    outer, inner = cx - side * (hx + 0.05), root
    for level, v in ((1, z + hz + 0.045), (-1, z - hz - 0.045)):
        I.bar(iron, I.timber(0.036, 0.036, 0.006), (inner, y + 0.07, v), (outer, y + 0.07, v), Vector((0, 1, 0)))
        shapes.lathe(fine, [(0.02, 0.0), (0.012, 0.012), (0.026, 0.03), (0.026, 0.045), (0.0, 0.075)], Matrix.Translation((outer, y + 0.07, v)) @ Matrix.Rotation(-side * math.pi / 2, 4, "Y"), 8)
        plate = Matrix.Translation((inner - side * 0.012, y + 0.07, v)) @ Matrix.Rotation(side * math.pi / 2, 4, "Y")
        I.plate(iron, [(px, py) for px, py, _ in shapes.round_rect(0.13, 0.05, 0.02, 0, 2)], 0.012, plate @ Matrix.Rotation(math.pi, 4, "X"), 0.003)
        for dz in (-0.09, 0.09):
            I.rivets(fine, [(inner - side * 0.022, y + 0.07, v + dz)], (-side, 0, 0), 0.017, 6)
        for t in (0.18, 0.82):  # hangers
            sx = cx - hx + width * t
            I.bar(iron, I.flat(0.04, 0.008), (sx, y + 0.045, v + level * 0.022), (sx, y + 0.045, v - level * 0.1), Vector((1, 0, 0)))
    high = z + hz + 0.045
    reach = abs(inner - outer)
    lift = min(0.9, reach * 0.55)
    anchor, tip = Vector((inner, y + 0.07, high + lift)), Vector((inner - side * reach * 0.93, y + 0.07, high + 0.02))
    I.pipe(fine, [anchor, tip], 0.009, 6)
    shapes.lathe(fine, [(0.05, 0.0), (0.05, 0.01), (0.022, 0.018), (0.02, 0.04), (0.0, 0.045)], Matrix.Translation(anchor) @ Matrix.Rotation(-side * math.pi / 2, 4, "Y"), 8)
    # A turnbuckle takes up the stay's slack.
    way = (tip - anchor).normalized()
    I.bar(fine, I.timber(0.03, 0.03, 0.008), anchor.lerp(tip, 0.42) - way * 0.07, anchor.lerp(tip, 0.42) + way * 0.07, Vector((0, 1, 0)))
    size = min(0.5, reach * 0.4, lift * 0.9)
    points = [Vector((inner - side * (0.03 + size * (0.48 + (p.x * 0.72 - p.y * 0.69))), y + 0.07, high + 0.03 + size * (0.42 + (-p.x * 0.69 - p.y * 0.72)))) for p in scroll("C", 0.9, 1.9, 26)]
    ribbon(fine, points, Vector((0, 1, 0)), 0.03, 0.012)
    return yard.finish(f"SignBoard_{page}", mats, bake, near=8.0)
