"""The barge moored across the canal: a tarred hull with a tarpaulin over its hold, a
wheelhouse with someone still in it, and lit portholes in the cabin aft."""

import math

import bmesh
import bpy
import ironwork as I
import materials as M
import props
import quay
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from nodes import Tree, rgba

LONG, BEAM = 20.0, 4.0
# Its stern and the middle of its deck. The bow points along +x.
AT = Vector((-9.5, quay.BANK - 0.5 - BEAM / 2, quay.WATER))
STATIONS = [0.0, 0.02, 0.05, 0.1, 0.17, 0.25, 0.35, 0.5, 0.62, 0.7, 0.75, 0.8, 0.85, 0.9, 0.94, 0.97, 0.99, 1.0]


def _half(t):
    """Half the beam, from the stern (t = 0) to the stem."""
    bow = max(0.0, (t - 0.74) / 0.26)
    stern = max(0.0, (0.14 - t) / 0.14)
    return BEAM / 2 * (1 - 0.95 * bow**2.3) * (1 - 0.38 * stern**2.2)


def _rail(t):
    """How high the rail stands over the water. The hull sheers up toward both ends."""
    return 0.98 + 0.85 * max(0.0, (t - 0.5) / 0.5) ** 2.2 + 0.3 * max(0.0, (0.3 - t) / 0.3) ** 1.8


def _deck(t):
    return _rail(t) - 0.24


def _spot(t, out, up):
    return AT + Vector((t * LONG, out, up))


def _hull(yard):
    rings = []
    for t in STATIONS:
        half, top, flare = _half(t), _rail(t), 0.92 - 0.25 * max(0.0, (t - 0.7) / 0.3) ** 2
        side = [(half, top), (half * 0.995, top - 0.3), (half * flare, -0.2)]
        inner = max(0.02, half - 0.09)
        ring = [(-y, z) for y, z in side] + [(y, z) for y, z in reversed(side)] + [(inner, top), (inner, _deck(t)), (-inner, _deck(t)), (-inner, top)]
        rings.append([_spot(t, y, z) for y, z in ring])
    shapes.skin(yard("hull", 40), rings)
    for down, radius, part in ((0.05, 0.055, "red"), (0.34, 0.04, "letters")):  # the rubbing strakes
        for s in (-1, 1):
            I.pipe(yard(part, 60), [_spot(t, s * (_half(t) + 0.015), _rail(t) - down) for t in STATIONS], radius, 7)
    I.pipe(yard("iron", 60), [_spot(1.0, 0, -0.2) + Vector((0.02, 0, 0)), _spot(1.0, 0, _rail(1.0) + 0.24) + Vector((0.08, 0, 0))], 0.09, 8)
    # Old tires, hung out as fenders.
    for t in (0.26, 0.42, 0.58, 0.68):
        middle = _spot(t, -_half(t) - 0.12, 0.42)
        rubber = yard("rubber", 60)
        shapes.lathe(rubber, [(0.19, -0.075), (0.3, -0.085), (0.345, -0.05), (0.345, 0.05), (0.3, 0.085), (0.19, 0.075), (0.17, 0.0), (0.19, -0.075)], Matrix.Translation(middle) @ shapes.FRONT, 18)
        I.pipe(yard("rope", 80), [middle + Vector((0, 0, 0.3)), _spot(t, -_half(t) - 0.02, _rail(t) + 0.02), _spot(t, -_half(t) + 0.1, _rail(t) + 0.02)], 0.014, 5)


def _hold(yard):
    """The hold's low walls under a tarpaulin that sags between its hoops and is roped down."""
    t0, t1, half, foot = 0.36, 0.74, 1.42, _deck(0.5)
    middle = _spot((t0 + t1) / 2, 0, foot + 0.24)
    shapes.block(yard("wood"), middle, ((t1 - t0) * LONG, 2 * half, 0.5), 0.03, segments=1)
    hoops, steps = 6, 8

    def cloth(k, v):
        """A spot on the tarpaulin: k hoops along, and v from -1 to 1 across."""
        along = t0 - 0.008 + (t1 - t0 + 0.016) * k / hoops
        slack = math.sin(math.pi * (k % 1)) ** 2 if k % 1 else 0.0
        over = min(1.0, abs(v) / 0.86)
        up = foot + 0.5 + 0.62 * (1 - over**1.7) - 0.1 * slack * (0.35 + math.sin(math.pi * over)) + 0.012 * math.sin(k * 17 + v * 9)
        out = math.copysign(min(1.0, abs(v) / 0.86) * (half + 0.03), v)
        if abs(v) > 0.86:
            hem = (abs(v) - 0.86) / 0.14
            up -= hem * (0.32 + 0.05 * math.sin(k * 5.3))
            out += math.copysign(0.03 + 0.04 * hem * math.sin(k * 8.1 + 1), v)
        return _spot(along, out, up)

    across = [-1.0, -0.93, -0.86, -0.72, -0.55, -0.36, -0.17, 0.0, 0.17, 0.36, 0.55, 0.72, 0.86, 0.93, 1.0]
    rows = [[cloth(k / steps, v) for v in across] for k in range(hoops * steps + 1)]
    props.sheet(yard("tarp", 70, sheet=True), rows, flip=True)
    for end, flip in ((rows[0], False), (rows[-1], True)):  # and its two ends
        low = [Vector((p.x, p.y, min(p.z, _spot(0, 0, foot + 0.2).z))) for p in end]
        props.sheet(yard("tarp", 70, sheet=True), [end, low], flip)
    for k in range(hoops + 1):
        I.pipe(yard("rope", 80), [cloth(k + (0.02 if k == 0 else -0.02 if k == hoops else 0), v) + Vector((0, 0, 0.014)) for v in across], 0.013, 5)


def _cabin(yard):
    """The cabin aft: a low house with round windows, all lit, and a stovepipe."""
    t0, t1, half, tall = 0.05, 0.235, 1.38, 1.12
    foot = _deck(0.15) - 0.04
    long = (t1 - t0) * LONG
    middle = _spot((t0 + t1) / 2, 0, foot + tall / 2)
    shapes.block(yard("house"), middle, (long, 2 * half, tall), 0.05, segments=2)
    shapes.block(yard("red"), middle + Vector((0, 0, tall / 2 + 0.03)), (long + 0.2, 2 * half + 0.2, 0.07), 0.03, segments=2)
    for k in range(4):
        at = Matrix.Translation(middle + Vector((long * ((k + 0.5) / 4 - 0.5), -half - 0.002, 0.1))) @ shapes.FRONT
        shapes.lathe(yard("brass", 60), [(0.165, 0.0), (0.225, 0.0), (0.225, 0.02), (0.205, 0.035), (0.175, 0.03), (0.165, 0.006)], at, 20)
        shapes.lathe(yard("port", 60), [(0.0, 0.012), (0.168, 0.012)], at, 20)
        if k % 3:  # a curtain on a rail across the lower half
            hem = [(-0.12, 0.02), (0.12, 0.02), (0.128, -0.02), (0.1, -0.088), (0.05, -0.122), (0.0, -0.132), (-0.05, -0.122), (-0.1, -0.088), (-0.128, -0.02)]
            shapes.skin(yard("cloth", 60), [[at @ Vector((x, y, 0.018)) for x, y in hem], [at @ Vector((x, y, 0.024)) for x, y in hem]])
            I.pipe(yard("brass", 60), [at @ Vector((x, 0.02, 0.028)) for x in (-0.15, 0.15)], 0.006, 5)
    top = middle + Vector((0, 0, tall / 2 + 0.06))
    pipe = Matrix.Translation(top + Vector((-long * 0.28, 0.5, 0)))
    shapes.lathe(yard("iron", 60), [(0.13, 0.0), (0.1, 0.04), (0.075, 0.06), (0.075, 0.8), (0.09, 0.82), (0.085, 0.86), (0.17, 0.9), (0.03, 1.02), (0.0, 1.03)], pipe, 14)
    for s in (-1, 1):  # handrails along the roof
        ends = [top + Vector((x, s * (half - 0.12), 0)) for x in (-long / 2 + 0.2, long / 2 - 0.2)]
        I.pipe(yard("brass", 60), [e + Vector((0, 0, 0.09)) for e in ends], 0.016, 6)
        for k in range(5):
            foot_ = ends[0].lerp(ends[1], k / 4)
            I.pipe(yard("brass", 60), [foot_, foot_ + Vector((0, 0, 0.09))], 0.012, 5)
    # A boathook and a plank lie on the roof, beside a water can.
    I.pipe(yard("wood", 60), [top + Vector((-long * 0.45, -0.55, 0.05)), top + Vector((long * 0.47, -0.4, 0.05))], 0.022, 6)
    I.bar(yard("wood"), I.timber(0.24, 0.04, 0.006), top + Vector((-long * 0.4, -0.95, 0.03)), top + Vector((long * 0.42, -0.9, 0.03)))
    can = Matrix.Translation(top + Vector((long * 0.16, 0.25, 0)))
    shapes.lathe(yard("red", 60), [(0.17, 0.0), (0.17, 0.02), (0.15, 0.05), (0.15, 0.3), (0.1, 0.4), (0.06, 0.42), (0.06, 0.48), (0.0, 0.49)], can, 16)


def _wheelhouse(yard):
    """A glazed box forward of the cabin, with a lamp on in it and the skipper at the wheel."""
    x0, x1, half = 0.247 * LONG, 0.335 * LONG, 0.95
    foot, sill, head = _deck(0.3) - 0.02, 1.22, 2.05
    house, iron = yard("house"), yard("iron", 60)
    middle = AT + Vector(((x0 + x1) / 2, 0, foot))
    wide = x1 - x0
    shapes.block(house, middle + Vector((0, 0, sill / 2)), (wide, 2 * half, sill), 0.03, segments=1)
    shapes.block(yard("red"), middle + Vector((0, 0, head + 0.05)), (wide + 0.36, 2 * half + 0.3, 0.09), 0.035, segments=2)
    for s in (-1, 1):
        for k in range(4):
            post = middle + Vector((wide * (k / 3 - 0.5) * 0.96, s * (half - 0.04), 0))
            I.bar(house, I.timber(0.07, 0.07, 0.008), post + Vector((0, 0, sill - 0.02)), post + Vector((0, 0, head + 0.02)), Vector((1, 0, 0)))
    # Lit boards along the far side, which the skipper stands dark against.
    shapes.block(yard("cabin"), middle + Vector((0, half - 0.1, (sill + head) / 2)), (wide - 0.1, 0.02, head - sill), 0.004, segments=1)
    shapes.lathe(yard("glow", 60), [(0.0, -0.05), (0.05, -0.03), (0.05, 0.03), (0.0, 0.05)], Matrix.Translation(middle + Vector((-0.35, 0.3, head - 0.12))), 10)
    dark = yard("coat", 70)
    body = Matrix.Translation(middle + Vector((-0.1, 0.15, sill - 0.35)))
    shapes.lathe(dark, [(0.2, 0.0), (0.23, 0.3), (0.21, 0.5), (0.1, 0.6), (0.06, 0.63), (0.06, 0.66), (0.09, 0.7), (0.105, 0.77), (0.1, 0.83), (0.13, 0.85), (0.125, 0.9), (0.06, 0.94), (0.0, 0.95)], body, 14)
    wheel = middle + Vector((0.42, 0.1, sill + 0.12))
    ring = [wheel + Vector((0, 0.33 * math.cos(a), 0.33 * math.sin(a))) for a in (math.tau * k / 20 for k in range(21))]
    I.pipe(yard("wood", 60), ring, 0.02, 6)
    for k in range(4):
        arm = Vector((0, math.cos(math.pi * k / 4), math.sin(math.pi * k / 4)))
        I.pipe(yard("wood", 60), [wheel - arm * 0.43, wheel + arm * 0.43], 0.013, 5)
    shapes.lathe(iron, [(0.0, 0.0), (0.09, 0.0), (0.07, 0.03), (0.07, 0.16), (0.11, 0.24), (0.0, 0.24)], Matrix.Translation(middle + Vector((0.1, -0.4, head + 0.09))) @ Matrix.Rotation(-0.5, 4, "Y"), 14)


def _foredeck(yard, glass):
    """A mast with its lamp and stays, the windlass, and the lines ashore."""
    iron, rope = yard("iron", 60), yard("rope", 80)
    t = 0.79
    foot, head = _spot(t, 0, _deck(t)), _spot(t, 0, _deck(t) + 4.3)
    I.pipe(yard("wood", 60), [foot, head], lambda u: 0.085 - 0.035 * u, 10)
    shapes.lathe(iron, [(0.1, 0.0), (0.1, 0.05), (0.06, 0.07), (0.0, 0.1)], Matrix.Translation(head), 10)
    for t1, out in ((0.985, 0.0), (0.7, 1.0), (0.7, -1.0), (0.34, 0.0)):
        end = _spot(t1, out * (_half(t1) - 0.05), _rail(t1) + (2.0 if t1 == 0.34 else 0.0))
        I.pipe(rope, [head, end], 0.012, 5)
    lamp = head + Vector((0.16, -0.05, -0.55))
    I.pipe(iron, [head + Vector((0, 0, -0.35)), lamp + Vector((0, 0, 0.2))], 0.014, 5)
    shapes.lathe(iron, [(0.11, 0.1), (0.12, 0.11), (0.05, 0.17), (0.0, 0.2)], Matrix.Translation(lamp), 12)
    shapes.lathe(iron, [(0.0, -0.14), (0.09, -0.14), (0.1, -0.1), (0.0, -0.1)], Matrix.Translation(lamp), 12)
    bm = bmesh.new()
    shapes.lathe(bm, [(0.0, -0.1), (0.08, -0.09), (0.095, 0.0), (0.08, 0.09), (0.0, 0.1)], Matrix.Translation(lamp), 12)
    bulb = shapes.finished("LampGlassBarge", bm, glass, 80)
    bulb["bake"] = "Emissive"
    bulb.visible_shadow = False
    light = bpy.data.lights.new("BargeLight", "POINT")
    light.energy, light.color, light.shadow_soft_size = 90, rgba("#ffc27a")[:3], 0.08
    obj = bpy.data.objects.new(light.name, light)
    obj.location = lamp
    bpy.context.scene.collection.objects.link(obj)
    drum = _spot(0.87, 0, _deck(0.87) + 0.32)
    shapes.lathe(iron, [(0.0, -0.6), (0.12, -0.6), (0.17, -0.5), (0.1, -0.42), (0.1, -0.3), (0.24, -0.28), (0.24, -0.22), (0.13, -0.2), (0.13, 0.2), (0.24, 0.22), (0.24, 0.28), (0.1, 0.3), (0.1, 0.42), (0.17, 0.5), (0.12, 0.6), (0.0, 0.6)], Matrix.Translation(drum) @ Matrix.Rotation(math.pi / 2, 4, "X"), 16)
    for s in (-1, 1):
        shapes.block(iron, drum + Vector((0, s * 0.35, -0.12)), (0.12, 0.07, 0.42), 0.015, segments=1)
    # Lines run to the bollards on the wharf.
    for t1, x in ((0.93, 11.4), (0.04, -11.1)):
        a = _spot(t1, _half(t1) - 0.05, _rail(t1) + 0.02)
        I.pipe(rope, I.sag(a, (x, quay.BANK + 0.3, 0.55), 0.22, 10), 0.022, 6)


def _porthole():
    """Lamplight through thick old glass: bright under the cabin's lamp, dim below it."""
    mat = bpy.data.materials.new("BargePort")
    t = Tree(mat)
    up = t.separate(t.node("ShaderNodeNewGeometry").outputs["Position"])[2]
    height = _deck(0.15) - 0.04 + 1.12 / 2 + 0.1 + quay.WATER
    t.output(t.principled(**{"Base Color": rgba("#2a1a0e"), "Roughness": 0.2, "Emission Color": rgba("#ff9a3c"), "Emission Strength": t.ramp(t.sub(up, height - 0.5), [(0.4, (0.35, 0.35, 0.35, 1)), (0.52, (0.8, 0.8, 0.8, 1)), (0.64, (1.0, 1.0, 1.0, 1))])}).outputs[0])
    return mat


def barge(text_mesh, lampglass):
    mats = {
        "hull": I.paint("BargeHull", "#34424a", size=0.8, worn=0.4, rust=0.7, dirt=0.6, rough=0.3),
        "red": I.paint("BargeRed", "#7a2318", size=0.5, worn=0.4, rust=0.5, dirt=0.5, rough=0.3),
        "house": I.paint("BargeHouse", "#8f8566", size=0.5, worn=0.35, rust=0.5, dirt=0.6, rough=0.35),
        "iron": M.grimy("BargeIron", "#2f2a26", 0.45, scale=4.0, dirt="#5a2c14"),
        "brass": I.paint("BargeBrass", "#a27a34", size=0.3, worn=0.3, rust=0.2, dirt=0.5, rough=0.25),
        "wood": M.wood("BargeWood", "#5a4028", 0.2),
        "tarp": M.grimy("BargeTarp", "#46513c", 0.38, scale=1.6, dirt="#1a1c14"),
        "rope": M.grimy("BargeRope", "#8a7248", 0.85, scale=30.0, dirt="#4a3a22"),
        "rubber": M.grimy("BargeRubber", "#191715", 0.6, scale=6.0),
        "coat": M.simple("BargeCoat", "#14110f", 0.8),
        "glow": M.simple("BargeGlow", "#ffe0a8", 0.4, 0.0, "#ffb860", 3.2),
        "port": _porthole(),
        "cloth": M.simple("BargeCloth", "#6a2a18", 0.8, 0.0, "#b8461a", 0.16),
        "cabin": M.simple("BargeCabin", "#c08a4c", 0.7, 0.0, "#ff9a44", 0.4),
        "letters": I.paint("BargeLetters", "#d8c9a2", size=0.4, worn=0.05, rust=0.2, dirt=0.4, rough=0.3),
    }
    yard = I.Yard()
    _hull(yard)
    _hold(yard)
    _cabin(yard)
    _wheelhouse(yard)
    _foredeck(yard, lampglass)
    parts = yard.finish("Barge", mats, "Bank", near=30.0, share=1.4)
    name = text_mesh("MARIGOLD", "Teko", 0.5, extrude=0.004, fine=False, spacing=1.15)
    name.data.transform(name.matrix_world.to_3x3().to_4x4())
    for v in name.data.vertices:  # bent round the hull's side
        t, up = 0.155 + v.co.x / LONG, _rail(0.155) - 0.6 + v.co.z
        fall = max(0.0, _rail(t) - 0.3 - up) / (_rail(t) - 0.1)
        v.co = _spot(t, -_half(t) * (0.995 - 0.075 * fall) - 0.018 + v.co.y, up)
    name.rotation_euler = (0, 0, 0)
    name.data.materials.clear()
    name.data.materials.append(mats["letters"])
    S.unfold(name)
    texels = name.data.attributes.new("texels", "FLOAT", "FACE")
    texels.data.foreach_set("value", [4.0] * len(texels.data))
    name["bake"], name["laid_out"] = "Bank", "rectangles"
    return [*parts, name]
