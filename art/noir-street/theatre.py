"""The Palace, the playhouse at the end of Theatre Row: a marquee over its doors, lit
from inside and rimmed with bulbs, and its name in lights up the wall."""

import math
import random

import bpy
import ironwork as I
import materials as M
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from nodes import rgba

# The middle of the wall that closes the lane. Its -y faces the plaza.
AT = Matrix.Translation((-21.0, 14.0, M.WALK_TOP)) @ Matrix.Rotation(math.pi / 2, 4, "Z")
HALF, OUT, LOW, HIGH = 1.74, 1.7, 3.12, 4.36
BILL = (("TONIGHT", 0.27, 0.35), ("THE BRASS OWLS", 0.47, 0.02), ("LATE AND LOUD", 0.27, -0.32))
NAME = "PALACE"
BLADE = (0.44, 5.0, 9.3)  # half its width, its foot, and its top


def _bulbs(yard, rnd, path, facing, spacing):
    """A row of bulbs in brass sockets along a line of points, a few of them dead."""
    for a, b in zip(path, path[1:]):
        count = max(1, round((b - a).length / spacing))
        for k in range(count):
            spot = AT @ Matrix.Translation(a.lerp(b, k / count)) @ facing
            shapes.lathe(yard("gold", 60), [(0.03, 0.0), (0.018, 0.02)], spot, 5)
            shapes.lathe(yard("dead" if rnd.random() < 0.09 else "bulb", 80), [(0.015, 0.016), (0.029, 0.042), (0.025, 0.064), (0.0, 0.076)], spot, 6)


def _around(half, low, high, y):
    corners = [Vector((x, y, z)) for x, z in ((-half, low), (half, low), (half, high), (-half, high))]
    return [*corners, corners[0]]


def _marquee(yard, rnd):
    middle, tall = (LOW + HIGH) / 2, HIGH - LOW
    red, gold, iron = yard("enamel", 50), yard("gold", 60), yard("iron")
    shapes.block(red, (0, -OUT / 2, middle), (2 * HALF, OUT, tall), 0.05, AT)
    for z, more in ((LOW + 0.03, 0.05), (HIGH - 0.02, 0.07), (HIGH + 0.06, 0.03)):
        shapes.block(gold, (0, -OUT / 2 - more / 2, z), (2 * HALF + more, OUT + more, 0.07), 0.02, AT)
    # A stepped crest over the middle.
    for half, up in ((0.95, 0.2), (0.62, 0.38), (0.3, 0.54)):
        shapes.block(red, (0, -OUT + 0.1, HIGH + up / 2), (2 * half, 0.14, up), 0.02, AT)
        shapes.block(gold, (0, -OUT + 0.1, HIGH + up), (2 * half + 0.05, 0.18, 0.04), 0.012, AT)
    shapes.block(yard("opal"), (0, -OUT - 0.008, middle), (2 * HALF - 0.4, 0.03, tall - 0.36), 0.008, AT)
    for _, _, up in BILL:
        # The rails that the letters hang on.
        for z in (up - 0.13, up + 0.13):
            I.pipe(iron, [AT @ Vector((s * (HALF - 0.2), -OUT - 0.03, middle + z)) for s in (-1, 1)], 0.005, 5)
    _bulbs(yard, rnd, _around(HALF - 0.1, LOW + 0.13, HIGH - 0.11, -OUT - 0.002), shapes.FRONT, 0.17)
    # The soffit: stamped tin, set with more bulbs.
    shapes.block(yard("tin"), (0, -OUT / 2, LOW - 0.012), (2 * HALF - 0.1, OUT - 0.1, 0.02), 0.005, AT)
    down = Matrix.Rotation(math.pi, 4, "X")
    for row in range(5):
        y = -0.2 - row * (OUT - 0.4) / 4
        _bulbs(yard, rnd, [Vector((-HALF + 0.22, y, LOW - 0.022)), Vector((HALF - 0.05, y, LOW - 0.022))], down, 0.36)
    for s in (-1, 1):
        I.pipe(iron, [AT @ Vector((s * (HALF - 0.15), -OUT + 0.15, HIGH + 0.05)), AT @ Vector((s * (HALF - 0.15), -0.02, HIGH + 1.5))], 0.018, 7)


def _blade(yard, rnd):
    half, low, high = BLADE
    red, gold = yard("enamel", 50), yard("gold", 60)
    shapes.block(red, (0, -0.2, (low + high) / 2), (2 * half, 0.3, high - low), 0.05, AT)
    for z, wide in ((low - 0.03, 2 * half + 0.1), (high + 0.03, 2 * half + 0.1), (high + 0.16, 1.2 * half), (high + 0.27, 0.6 * half)):
        shapes.block(gold, (0, -0.2, z), (wide, 0.34, 0.09), 0.02, AT)
    _bulbs(yard, rnd, _around(half - 0.075, low + 0.09, high - 0.09, -0.352), shapes.FRONT, 0.15)


def _light(name, at, wide, tall, power, down=0.0):
    """A soft light that faces the plaza, or tips toward the ground by so many degrees."""
    light = bpy.data.lights.new(name, "AREA")
    light.shape, light.size, light.size_y = "RECTANGLE", wide, tall
    light.energy, light.color = power, rgba("#ffc27a")[:3]
    obj = bpy.data.objects.new(name, light)
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = AT @ Matrix.Translation(at) @ Matrix.Rotation(math.radians(down - 90), 4, "X")
    obj.visible_camera = obj.visible_glossy = False


def theatre(text_mesh):
    """The marquee and the sign over it. The doors are a shopfront of the wall behind."""
    mats = {
        "enamel": I.paint("PalaceEnamel", "#7a1a14", size=0.4, worn=0.25, rust=0.4, dirt=0.35, rough=0.16),
        "gold": I.paint("PalaceGold", "#c0923e", size=0.3, worn=0.3, rust=0.2, dirt=0.5, rough=0.28),
        "iron": I.paint("PalaceIron", "#2c2824", size=0.3, worn=0.4, rust=0.7, dirt=0.5, rough=0.4),
        "tin": I.paint("PalaceTin", "#b9a27a", size=0.4, worn=0.2, rust=0.3, dirt=0.4, rough=0.35),
        "opal": M.simple("PalaceOpal", "#fff0d2", 0.3, 0.0, "#ffdca0", 0.95),
        "bulb": M.simple("PalaceBulb", "#ffe6b8", 0.3, 0.0, "#ffc67a", 5.0),
        "dead": M.simple("PalaceBulbDead", "#8a7a5c", 0.15),
        "black": M.simple("PalaceLetters", "#0b0908", 0.4),
        "lit": M.simple("PalaceName", "#fff0d2", 0.3, 0.0, "#ffcf86", 2.4),
    }
    rnd = random.Random(31)
    yard = I.Yard()
    _marquee(yard, rnd)
    _blade(yard, rnd)
    parts = yard.finish("Palace", mats, "Left", near=12.0)

    half, low, high = BLADE
    step = (high - low - 0.35) / len(NAME)
    words = [(text, size, (0, -OUT - 0.03, (LOW + HIGH) / 2 + up - size * 0.02), "black", 0.006) for text, size, up in BILL]
    words += [(letter, 0.86, (0, -0.36, high - 0.2 - (k + 0.5) * step), "lit", 0.012) for k, letter in enumerate(NAME)]
    for text, size, at, material, thick in words:
        word = text_mesh(text, "Teko", size, extrude=thick, fine=False)
        word.data.transform(AT @ Matrix.Translation(at) @ word.matrix_world.to_3x3().to_4x4())
        word.rotation_euler = (0, 0, 0)
        word.data.materials.clear()
        word.data.materials.append(mats[material])
        S.unfold(word)
        word["bake"], word["laid_out"] = "Left", "rectangles"
        parts.append(word)

    _light("PalaceBill", (0, -OUT - 0.12, (LOW + HIGH) / 2), 3.0, 0.9, 95)
    _light("PalaceSoffit", (0, -OUT / 2, LOW - 0.14), 3.0, 1.4, 60, down=90)
    _light("PalaceName", (0, -0.5, (low + high) / 2), 0.6, 3.8, 55)
    return parts
