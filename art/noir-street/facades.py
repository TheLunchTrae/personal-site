"""The buildings around the plaza: brick and stucco fronts with windows set into them,
rooms behind the glass, shopfronts, and stone trim.

A wall is built facing -Y with its foot at the origin: x runs along it, z up it, and
-y out into the street. `Wall` gathers its parts by material and `Wall.finish` stands
it in its place. Parts carry their own texture layouts, in meters, as strips and
rectangles that pack tightly; faces that no one can see are never made.
"""

import math
import random
from dataclasses import dataclass

import bmesh
import bpy
import materials as M
import sculpt as S
import shapes
from mathutils import Matrix, Vector
from nodes import rgba

GROUND_FLOOR = M.GROUND_FLOOR
FLOOR = M.FLOOR
OUT = Vector((0, -1, 0))
# How deep the windows sit in the wall.
REVEAL = 0.16


# -------------------------------------------------------------------- shapes
def _uv(bm):
    return bm.loops.layers.uv.get(S.LAYOUT) or bm.loops.layers.uv.new(S.LAYOUT)


def quad(bm, corners):
    """A flat rectangle from its corners, counterclockwise as seen from its front."""
    a, b, c, d = (Vector(p) for p in corners)
    layer = _uv(bm)
    face = bm.faces.new([bm.verts.new(p) for p in (a, b, c, d)])
    wide, tall = (b - a).length, (d - a).length
    for corner, uv in zip(face.loops, ((0, 0), (wide, 0), (wide, tall), (0, tall))):
        corner[layer].uv = uv
    return face


def panel(bm, x0, x1, z0, z1, y):
    """A rectangle that faces the street."""
    return quad(bm, ((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)))


def sweep(bm, profile, start, end, out=OUT, ends=(True, True)):
    """A molding from start to end. Its profile is an open line of (out, up) points, from
    the wall and back to it, so nothing is made where it meets the wall."""
    start, end = Vector(start), Vector(end)
    along = (end - start).normalized()
    out = Vector(out)
    up = out.cross(along)
    layer = _uv(bm)
    rings = [[bm.verts.new(at + out * o + up * u) for o, u in profile] for at in (start, end)]
    length = (end - start).length
    down = 0.0
    for k in range(len(profile) - 1):
        step = math.hypot(profile[k + 1][0] - profile[k][0], profile[k + 1][1] - profile[k][1])
        face = bm.faces.new([rings[0][k], rings[0][k + 1], rings[1][k + 1], rings[1][k]])
        for loop, uv in zip(face.loops, ((0, down), (0, down + step), (length, down + step), (length, down))):
            loop[layer].uv = uv
        down += step
    for ring, wanted, flip in ((rings[0], ends[0], True), (rings[1], ends[1], False)):
        if wanted and len(profile) > 2:
            face = bm.faces.new(list(reversed(ring)) if flip else ring)
            for loop in face.loops:
                k = ring.index(loop.vert)
                loop[layer].uv = (profile[k][0] * (-1 if flip else 1), profile[k][1])


def bar_profile(wide, deep, bevel):
    """A bar's front and sides, `wide` across and `deep` out from what it is fixed to."""
    half = wide / 2
    b = min(bevel, half * 0.9, deep * 0.9)
    return [(0, half), (deep - b, half), (deep - b * 0.3, half - b * 0.3), (deep, half - b), (deep, -half + b), (deep - b * 0.3, -half + b * 0.3), (deep - b, -half), (0, -half)]


def bar(bm, start, end, wide, deep, bevel=0.006, out=OUT, ends=(True, True)):
    sweep(bm, bar_profile(wide, deep, bevel), start, end, out, ends)


def loop(bm, x0, x1, z0, z1, y, section):
    """A frame around a rectangle, mitered at its corners. `section` is a line of
    (inward, out) points across the frame, from its outer edge to its inner one."""
    layer = _uv(bm)
    rings = []
    for inward, out in section:
        rings.append([bm.verts.new((x, y - out, z)) for x, z in ((x0 + inward, z0 + inward), (x1 - inward, z0 + inward), (x1 - inward, z1 - inward), (x0 + inward, z1 - inward))])
    down = 0.0
    for k, (a, b) in enumerate(zip(rings, rings[1:])):
        step = math.hypot(section[k + 1][0] - section[k][0], section[k + 1][1] - section[k][1])
        for side in range(4):
            n = (side + 1) % 4
            face = bm.faces.new([a[side], a[n], b[n], b[side]])
            wide = (a[n].co - a[side].co).length
            narrow = (b[n].co - b[side].co).length
            shift = (wide - narrow) / 2 + section[k][0]
            for corner, uv in zip(face.loops, ((section[k][0], down), (section[k][0] + wide, down), (shift + narrow, down + step), (shift, down + step))):
                # Each side of the frame is an island.
                corner[layer].uv = (uv[0], uv[1] + 40 * side)
        down += step


# ------------------------------------------------------------------ materials
def make_materials():
    def coat(name, tone, dirt, **more):
        return M.worn(name, tone, "#5b4f45", **{"coat_rough": 0.3, "metal_rough": 0.6, "chips": 0.17, "tarnish": dirt, "tarnish_amount": 0.75, "rust": 0.0, "size": 2.0, "foot": 0.6, "beads": 0.15, "rays": 4, **more})

    return {
        "masonry": M.masonry(),
        "stone": M.trim(),
        "inside": M.inside(),
        "sash_dark": coat("SashDark", "#2c2a26", "#0f0d0b"),
        "sash_cream": coat("SashCream", "#9c8f74", "#3a3024"),
        "sash_green": coat("SashGreen", "#2c4034", "#101812"),
        "front_red": coat("FrontRed", "#5c1a14", "#1c0908", coat_rough=0.22),
        "front_green": coat("FrontGreen", "#1f4030", "#0a140f", coat_rough=0.22),
        "front_blue": coat("FrontBlue", "#22384a", "#0a1016", coat_rough=0.22),
        "front_black": coat("FrontBlack", "#24201d", "#0b0a09", coat_rough=0.2),
        "front_cream": coat("FrontCream", "#a39271", "#3d3022", coat_rough=0.24),
        # Lettering is thin, so marks of a wall's size would eat it whole.
        "gold": M.worn("SignGold", "#c2913e", "#d8ac5c", coat_rough=0.3, metal_rough=0.2, chips=0.02, tarnish="#5a4220", tarnish_amount=0.35, coat_metal=0.6, rust=0.0, size=0.45, rays=6),
        "letter": coat("SignCream", "#dccda6", "#8a7650", chips=0.02, tarnish_amount=0.35, size=0.45, rays=6),
        "iron": M.worn("StreetIron", "#26221f", "#5d5148", coat_rough=0.42, metal_rough=0.5, chips=0.34, tarnish="#0f0c0b", tarnish_amount=0.7, rust=1.0, size=2.2, rays=4),
        "timber": coat("TankTimber", "#5a4630", "#1f1710", coat_rough=0.6, chips=0.05),
        "zinc": M.worn("Zinc", "#6f706c", "#8b8a84", coat_rough=0.4, metal_rough=0.42, chips=0.2, tarnish="#2a2826", tarnish_amount=0.85, rust=0.6, size=3.0, foot=0.8, rays=4),
        "tile": M.tile(),
        "canvas_red": M.canvas("CanvasRed", "#6d1d17", "#b9a27c"),
        "canvas_green": M.canvas("CanvasGreen", "#22452e", "#b5a682"),
        "canvas_blue": M.canvas("CanvasBlue", "#24394f", "#b5a682"),
    }


# ----------------------------------------------------------------------- walls
SHARES = {"front": 1.5, "gold": 4.5, "letter": 4.5, "tile": 1.3, "canvas": 1.2, "stone": 0.85, "sash": 0.8, "zinc": 0.6, "timber": 0.6, "iron": 0.55}


class Wall:
    """One face of a building, from its foot up. `at` stands it in the street."""

    def __init__(self, name, at, wide, tall, mats, bake, seed, *, plaster=0.0, sharp=1.0):
        self.name, self.at, self.wide, self.tall = name, at, wide, tall
        self.mats, self.bake, self.seed, self.plaster, self.sharp = mats, bake, seed, plaster, sharp
        self.rnd = random.Random(int(seed * 1e6) + 5)
        self.parts = {}
        self.glass = bmesh.new()
        self.holes = []
        self.lights = []

    def part(self, material):
        bm = self.parts.get(material)
        if bm is None:
            bm = self.parts[material] = bmesh.new()
            # Adding a layer later would drop every hold on what the mesh already has.
            _uv(bm)
            if material == "masonry":
                bm.loops.layers.uv.new("Wall")
                for name in ("paint", "texels"):
                    bm.faces.layers.float.new(name)
            if material.startswith("canvas"):
                bm.loops.layers.uv.new("Stripes")
            if material == "inside":
                for name in ("tint", "lamp"):
                    bm.faces.layers.float_vector.new(name)
                for name in ("glow", "own", "texels"):
                    bm.faces.layers.float.new(name)
        return bm

    def cut(self, x0, x1, z0, z1, deep=REVEAL):
        """Takes an opening out of the wall and lines its sides."""
        self.holes.append((x0, x1, z0, z1))
        bm = self.part("masonry")
        layer = bm.loops.layers.uv["Wall"]
        for corners, across in (
            (((x0, 0, z0), (x0, deep, z0), (x0, deep, z1), (x0, 0, z1)), True),
            (((x1, deep, z0), (x1, 0, z0), (x1, 0, z1), (x1, deep, z1)), True),
            (((x0, deep, z1), (x1, deep, z1), (x1, 0, z1), (x0, 0, z1)), False),
        ):
            face = quad(bm, corners)
            for corner in face.loops:
                x, y, z = corner.vert.co
                corner[layer].uv = (y + 0.12, z) if across else (x, y)

    def skin(self, low=0.0):
        """The wall itself around its openings, as bands and piers that each lay out as a rectangle."""
        bm = self.part("masonry")
        layer = bm.loops.layers.uv["Wall"]
        levels = sorted({low, self.tall, *(z for hole in self.holes for z in hole[2:])})
        levels = [z for z in levels if low <= z <= self.tall]
        for z0, z1 in zip(levels, levels[1:]):
            if z1 - z0 < 1e-4:
                continue
            taken = sorted((h[0], h[1]) for h in self.holes if h[2] < z1 - 1e-4 and h[3] > z0 + 1e-4)
            x = 0.0
            for a, b in [*taken, (self.wide, self.wide)]:
                if a - x > 1e-3:
                    face = panel(bm, x, a, z0, z1, 0)
                    for corner in face.loops:
                        corner[layer].uv = (corner.vert.co.x, corner.vert.co.z)
                x = max(x, b)

    def window_glass(self, x0, x1, z0, z1, y):
        # A pane is never quite true, so each catches the street at its own angle.
        lean = [self.rnd.uniform(-0.004, 0.004) for _ in range(2)]
        quad(self.glass, ((x0, y, z0), (x1, y + lean[0], z0), (x1, y + lean[0] + lean[1], z1), (x0, y + lean[1], z1)))

    def letters(self, word, material):
        """Moves lettering into one of the wall's parts."""
        S.unfold(word)
        self.part(material).from_mesh(word.data)
        bpy.data.objects.remove(word)

    def advertise(self, text, font, x, z, size, text_mesh):
        """Paints words on the brick, centered on x, for time to wear off again. They stand
        off it far enough to stay in front when the web files round their corners."""
        word = text_mesh(text, font, size, fine=False)
        word.data.transform(Matrix.Translation((x, -0.015, z)) @ word.matrix_world.to_3x3().to_4x4())
        S.unfold(word)
        bm = self.part("masonry")
        first = len(bm.faces)
        bm.from_mesh(word.data)
        bpy.data.objects.remove(word)
        layer, painted, texels = bm.loops.layers.uv["Wall"], bm.faces.layers.float["paint"], bm.faces.layers.float["texels"]
        bm.faces.ensure_lookup_table()
        for face in bm.faces[first:]:
            face[painted], face[texels] = 1.0, 2.0
            for corner in face.loops:
                corner[layer].uv = (corner.vert.co.x, corner.vert.co.z)

    def finish(self):
        done = []
        for key, bm in self.parts.items():
            if not bm.faces:
                bm.free()
                continue
            # How much of the texture each face gets, for how close by it is seen.
            texels = bm.faces.layers.float.get("texels") or bm.faces.layers.float.new("texels")
            for face in bm.faces:
                share = face[texels] or SHARES.get(key.split("_")[0], 1.0)
                if key == "masonry":
                    # A wall is made of loose bands, so each can have its own.
                    share *= 1.2 if face.calc_center_median().z < GROUND_FLOOR else 0.9
                face[texels] = share * self.sharp
            obj = shapes.finished(f"{self.name}_{key}", bm, self.mats[key], closed=False)
            obj.matrix_world = self.at
            obj["bake"] = self.bake
            obj["laid_out"] = "rectangles"
            for name, value in (("bseed", self.seed), ("plaster", self.plaster)):
                attribute = obj.data.attributes.new(name, "FLOAT", "FACE")
                attribute.data.foreach_set("value", [value] * len(attribute.data))
            done.append(obj)
        if self.glass.faces:
            me = bpy.data.meshes.new(f"Glass_{self.name}")
            self.glass.to_mesh(me)
            obj = bpy.data.objects.new(me.name, me)
            bpy.context.scene.collection.objects.link(obj)
            obj.matrix_world = self.at
            obj["bake"] = "Glass"
            obj.hide_render = True
        self.glass.free()
        return done

    def light(self, at, wide, tall, power, out=False):
        """A light for the street: a bulb, or a panel that faces the wall, or `out` from it."""
        self.lights.append((self.lamp_at(*at), self.at.to_euler().z + math.pi * out, wide, tall, power))

    def lamp_at(self, x, y, z):
        return tuple(self.at @ Vector((x, y, z)))

    def paint(self, first, tint, glow, lamp, own=0.0):
        """Colors the faces of the "inside" part made since there were `first` of them."""
        bm = self.part("inside")
        layers = bm.faces.layers
        color, spot = layers.float_vector["tint"], layers.float_vector["lamp"]
        bright, alone, texels = layers.float["glow"], layers.float["own"], layers.float["texels"]
        bm.faces.ensure_lookup_table()
        for face in bm.faces[first:]:
            face[color], face[spot] = rgba(tint)[:3], lamp
            face[bright], face[alone] = glow, own
            # A room upstairs is glimpsed; a shop's goods are there to be looked at.
            face[texels] = 0.7 if face.calc_center_median().z < SIGN[1] else 0.36


# --------------------------------------------------------------------- insides
WALLPAPERS = ("#8a7347", "#6d7a5a", "#8c5f4a", "#9a8a6c", "#5d6f70", "#a07a4c")
TINTS = {
    "bottles": ("#2f4722", "#5e3514", "#80602c", "#46200f", "#6b7a66"),
    "tins": ("#742a1c", "#96803e", "#2f4a5e", "#a09674", "#3c5233", "#6b4426"),
    "hats": ("#5a4a3a", "#3a3630", "#7a6242", "#4a2a20", "#6a6a62"),
    "books": ("#5c2519", "#264034", "#75613a", "#33334a", "#8a7656", "#40291e"),
    "loaves": ("#9a6430", "#7c4a20", "#b98544"),
    "boxes": ("#6b482a", "#4a3020", "#8a704c", "#585848", "#743f25"),
}
# What labels are printed on, and with.
PAPERS = ("#c9bc98", "#b89a5c", "#a8442e", "#cfc6ae", "#7f8a5c")
INKS = ("#5a1c14", "#1f2f3c", "#2a2119", "#8a6a28", "#24402c")
CLOTHS = ("#c9b083", "#b98e5a", "#a8553a", "#7d8a62", "#d6c6a0")


def room(w, x0, x1, z0, z1, y0, deep, tint, glow, lamp, floor=False):
    """Three walls and a ceiling, seen from in front."""
    bm = w.part("inside")
    first = len(bm.faces)
    y1 = y0 + deep
    panel(bm, x0, x1, z0, z1, y1)
    quad(bm, ((x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)))
    quad(bm, ((x1, y1, z0), (x1, y0, z0), (x1, y0, z1), (x1, y1, z1)))
    w.paint(first, tint, glow, lamp)
    first = len(bm.faces)
    quad(bm, ((x0, y1, z1), (x1, y1, z1), (x1, y0, z1), (x0, y0, z1)))
    if floor:
        quad(bm, ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)))
    w.paint(first, "#a08c6a", glow, lamp)


def dress(w, x, side, y0, deep, paper, glow, lamp):
    """What a shop's side wall wears, on the wall at x that faces along `side`: striped
    paper between a panelled dado and a pale frieze, and framed notices."""
    bm, rnd = w.part("inside"), w.rnd

    def patch(tint, a, b, low, high, out, bright=1.0):
        """A board that stands `out` from the wall, from a to b into the room."""
        first = len(bm.faces)
        face, wall = x + side * out, x
        near, far = y0 + a, y0 + b
        for corners in (
            ((face, near, low), (face, far, low), (face, far, high), (face, near, high)),
            ((wall, near, low), (face, near, low), (face, near, high), (wall, near, high)),
            ((wall, near, high), (face, near, high), (face, far, high), (wall, far, high)),
        ):
            quad(bm, corners if side > 0 else corners[::-1])
        w.paint(first, tint, glow * bright, lamp)

    stripe = 0.11
    for k in range(int(deep / stripe / 2)):
        patch(paper, (2 * k + 1) * stripe, (2 * k + 2) * stripe, 1.08, 2.46, 0.002, 0.72)
    patch("#4e3120", 0, deep, 0.02, 1.02, 0.012)
    for k in range(5):
        a = (k + 0.12) * deep / 5
        patch("#64422a", a, a + 0.76 * deep / 5, 0.24, 0.9, 0.024)
    patch("#3a2417", 0, deep, 0.02, 0.15, 0.03)
    patch("#3a2417", 0, deep, 1.02, 1.08, 0.04)
    patch("#b3a27c", 0, deep, 2.5, 3.1, 0.006)
    patch("#4e3120", 0, deep, 2.45, 2.51, 0.03)
    at = rnd.uniform(0.3, 0.5)
    while at < deep - 0.7:
        wide, tall = rnd.uniform(0.34, 0.56), rnd.uniform(0.42, 0.66)
        low = 1.78 - tall / 2 + rnd.uniform(-0.06, 0.06)
        ink = rnd.choice(INKS)
        patch("#2a1a10", at, at + wide, low, low + tall, 0.03)
        patch(rnd.choice(PAPERS), at + 0.03, at + wide - 0.03, low + 0.03, low + tall - 0.03, 0.033)
        patch(ink, at + 0.07, at + wide - 0.07, low + tall * 0.68, low + tall * 0.86, 0.035)
        for k in range(3):
            patch(ink, at + 0.08, at + wide - 0.08 - 0.05 * k, low + tall * (0.5 - 0.13 * k), low + tall * (0.545 - 0.13 * k), 0.035)
        at += wide + rnd.uniform(0.25, 0.6)


def pendant(w, x, y, z, drop, glow, lamp):
    """A lamp on a cord: a shade, dark outside and bright within, over a bulb."""
    bm = w.part("inside")
    first = len(bm.faces)
    shapes.lathe(bm, [(0.15, 0.0), (0.09, 0.075), (0.03, 0.11), (0.008, 0.13), (0.006, drop)], Matrix.Translation((x, y, z)), 12, caps=False)
    w.paint(first, "#3c5a48", glow, lamp)
    first = len(bm.faces)
    shapes.lathe(bm, [(0.0, -0.045), (0.035, -0.03), (0.05, 0.005), (0.14, 0.004)], Matrix.Translation((x, y, z)), 12, caps=False)
    w.paint(first, "#ffe2b0", 5.0 if glow > 0 else 0.05, lamp, 1.0)


def drape(w, x0, x1, z0, z1, y, tint, glow, folds, sway=0.03):
    """Hanging cloth with a room's light behind it."""
    bm = w.part("inside")
    layer = _uv(bm)
    first = len(bm.faces)
    n = max(4, int(folds * 4))
    turn = w.rnd.uniform(0, 6)
    rows = []
    for z, spread in ((z1, 0.6), ((z0 + z1) / 2, 1.0), (z0, 1.15)):
        rows.append([bm.verts.new((x0 + (x1 - x0) * k / n, y + sway * spread * math.sin(turn + k * math.pi / 2 + 0.3 * math.sin(k)), z)) for k in range(n + 1)])
    for r in range(2):
        for k in range(n):
            face = bm.faces.new([rows[r + 1][k], rows[r + 1][k + 1], rows[r][k + 1], rows[r][k]])
            for corner, (a, b) in zip(face.loops, ((k, r + 1), (k + 1, r + 1), (k + 1, r), (k, r))):
                corner[layer].uv = ((x1 - x0) * a / n, (z1 - z0) * (1 - b / 2))
    middle = ((x0 + x1) / 2, y - 30, (z0 + z1) / 2)
    w.paint(first, tint, glow, w.lamp_at(*middle), 1.0)


def _oval(bm, sections, at, turns=16, square=0.86):
    """A rounded form through sections from the lowest up, each its height, half its
    width, half its depth, and how far back its middle is."""
    around = [2 * math.pi * k / turns for k in range(turns)]

    def ring(z, wide, deep, back):
        return [at @ Vector((wide * math.copysign(abs(math.cos(a)) ** square, math.cos(a)), back + deep * math.copysign(abs(math.sin(a)) ** square, math.sin(a)), z)) for a in around]

    shapes.skin(bm, [ring(*section) for section in sections])


SKINS = ("#9a6b4e", "#7a4e36", "#b4805e", "#4f3222")
HAIRS = ("#1d1512", "#3a2417", "#57504a", "#5c3318")
SHIRTS = ("#a89c80", "#8d8268", "#59483a", "#46505a", "#7a4334")
VESTS = ("#241d1c", "#33281f", "#232a30", "#3d1f18")
TORSO = (
    (0.84, 0.172, 0.118, 0.01),
    (0.94, 0.176, 0.122, 0.012),
    (1.04, 0.158, 0.106, 0.0),
    (1.16, 0.17, 0.114, 0.0),
    (1.28, 0.188, 0.124, 0.008),
    (1.37, 0.194, 0.118, 0.018),
    (1.42, 0.18, 0.1, 0.022),
    (1.455, 0.132, 0.078, 0.02),
    (1.485, 0.078, 0.062, 0.012),
)


def figure(w, x, y, floor, tall, glow, lamp, hat=True):
    """Someone at work in the room, with their back to the street, in a waistcoat, an
    apron, or braces over rolled sleeves."""
    bm, rnd = w.part("inside"), w.rnd
    at = Matrix.Translation((x, y, floor)) @ Matrix.Rotation(math.pi + rnd.uniform(-0.6, 0.6), 4, "Z") @ Matrix.Scale(tall / 1.78, 4)
    skin, hair, shirt = rnd.choice(SKINS), rnd.choice(HAIRS), rnd.choice(SHIRTS)
    wears = rnd.choice(("vest", "vest", "apron", "braces"))

    def colored(tint, shape, bright=0.7):
        first = len(bm.faces)
        shape()
        w.paint(first, tint, glow * bright, lamp)

    def cord(tint, path, thick, sides=6):
        colored(tint, lambda: shapes.tube(bm, [at @ Vector(p) for p in path], thick, sides))

    def hug(z, across, off=0.004):
        """The point on the back at the height z, so far across it."""
        low = max((s for s in TORSO if s[0] <= z), key=lambda s: s[0])
        high = min((s for s in TORSO if s[0] >= z), key=lambda s: s[0])
        t = (z - low[0]) / max(high[0] - low[0], 1e-6)
        _, wide, deep, back = (a + (b - a) * t for a, b in zip(low, high))
        return (across, back + deep * math.sqrt(max(0.0, 1 - (across / wide) ** 2)) + off, z)

    for side in (-1, 1):
        colored("#2c231e", lambda s=side: _oval(bm, [(0.0, 0.066, 0.078, 0), (0.45, 0.074, 0.084, 0.01), (0.88, 0.094, 0.112, 0.01)], at @ Matrix.Translation((s * 0.084, 0, 0)), 10))
    colored(rnd.choice(VESTS) if wears == "vest" else shirt, lambda: _oval(bm, TORSO, at))
    if wears == "vest":  # with its strap and buckle
        cord("#4a4038", [hug(1.09, u) for u in (-0.1, -0.05, 0.0, 0.05, 0.1)], 0.009)
    elif wears == "apron":
        tie = [(z, wide + 0.004, deep + 0.005, back) for z, wide, deep, back in ((1.02, 0.161, 0.108, 0.002), (1.055, 0.16, 0.107, 0.0))]
        colored("#c4b698", lambda: _oval(bm, tie, at))
        for s in (-1, 1):  # its bow, and the strings that hang from it
            knot = hug(1.04, 0.0, 0.012)
            cord("#c4b698", [knot, (s * 0.04, knot[1] + 0.012, 1.065), (s * 0.068, knot[1] + 0.006, 1.05), (s * 0.04, knot[1] + 0.012, 1.025), knot], 0.008)
            cord("#c4b698", [knot, (s * 0.022, knot[1] + 0.006, 0.96), (s * 0.034, knot[1] + 0.012, 0.87)], 0.008)
            cord("#c4b698", [hug(1.43, s * 0.075), hug(1.47, s * 0.066)], 0.008)
    else:
        for s in (-1, 1):
            cord("#3a2018", [hug(z, u) for z, u in ((0.98, 0.012 * s), (1.12, 0.016 * s), (1.24, 0.04 * s), (1.34, 0.066 * s), (1.41, 0.084 * s), (1.45, 0.092 * s))], 0.012)
    for side in (-1, 1):
        reach, lift = rnd.uniform(0.0, 0.12), rnd.uniform(-0.02, 0.12)
        shoulder, elbow = Vector((side * 0.168, 0.016, 1.385)), Vector((side * 0.236, 0.03, 1.13))
        wrist = Vector((side * 0.15, -0.21 - reach, 1.06 + lift))
        cuff = elbow.lerp(wrist, 0.3)
        sleeve = [at @ p for p in shapes.curve([shoulder, shoulder.lerp(elbow, 0.55) + Vector((side * 0.014, 0.004, 0)), elbow, cuff], 3)]
        colored(shirt, lambda line=sleeve: shapes.tube(bm, line, lambda t: 0.064 - 0.02 * t, 10))
        colored(shirt, lambda a=cuff, b=elbow.lerp(wrist, 0.42): shapes.tube(bm, [at @ a, at @ b], 0.049, 10), 0.85)
        fore = [at @ p for p in (cuff, wrist, wrist + Vector((-side * 0.02, -0.075, -0.01)), wrist + Vector((-side * 0.03, -0.12, -0.03)))]
        colored(skin, lambda line=fore: shapes.tube(bm, line, lambda t: 0.036 - 0.01 * math.sin(math.pi * min(1.0, t * 1.3)) - 0.008 * t, 8))
    colored("#c9bfa6" if wears == "vest" else shirt, lambda: _oval(bm, [(1.468, 0.076, 0.066, 0.01), (1.505, 0.064, 0.064, 0.004), (1.522, 0.06, 0.06, 0.0)], at, 14), 0.85)
    turn = at @ Matrix.Translation((0, 0, 1.5)) @ Matrix.Rotation(rnd.uniform(-0.5, 0.5), 4, "Z") @ Matrix.Rotation(rnd.uniform(-0.05, 0.28), 4, "X") @ Matrix.Translation((0, 0, -1.5))
    colored(skin, lambda: _oval(bm, [(1.47, 0.054, 0.056, 0.006), (1.55, 0.052, 0.056, 0.004), (1.575, 0.058, 0.078, -0.012), (1.62, 0.071, 0.092, -0.004), (1.67, 0.076, 0.098, 0.0), (1.72, 0.072, 0.092, 0.0), (1.76, 0.05, 0.066, 0.0)], turn, 14, 1.0))
    bun = not hat and rnd.random() < 0.45
    low = 1.575 if bun else 1.592
    colored(hair, lambda: _oval(bm, [(low, 0.05, 0.036, 0.046), (1.615, 0.068, 0.06, 0.04), (1.655, 0.081, 0.085, 0.022), (1.7, 0.083, 0.098, 0.012), (1.745, 0.072, 0.09, 0.008), (1.775, 0.046, 0.06, 0.006), (1.786, 0.012, 0.016, 0.004)], turn, 14, 1.0))
    if bun:
        colored(hair, lambda: shapes.lathe(bm, [(0.002, -0.044), (0.034, -0.03), (0.046, 0.0), (0.036, 0.028), (0.002, 0.042)], turn @ Matrix.Translation((0, 0.118, 1.69)), 10))
    for s in (-1, 1):
        colored(skin, lambda s=s: _oval(bm, [(-0.03, 0.004, 0.008, 0), (-0.012, 0.009, 0.015, 0), (0.014, 0.011, 0.02, 0.004), (0.032, 0.005, 0.012, 0.006)], turn @ Matrix.Translation((s * 0.083, 0.002, 1.65)) @ Matrix.Rotation(s * 0.25, 4, "Y"), 8, 1.0))
    if hat and rnd.random() < 0.5:  # a flat cap
        colored("#40362c", lambda: _oval(bm, [(1.693, 0.086, 0.104, 0.006), (1.715, 0.098, 0.12, -0.002), (1.75, 0.104, 0.128, -0.008), (1.778, 0.086, 0.106, -0.012), (1.79, 0.02, 0.03, -0.012)], turn, 16, 1.0))
    elif hat:  # a felt hat, with its band
        brim = [(1.712, 0.09, 0.106, 0.004), (1.7, 0.134, 0.156, 0.0), (1.706, 0.136, 0.158, 0.0), (1.722, 0.093, 0.109, 0.004)]
        colored("#4a4037", lambda: _oval(bm, brim, turn, 18, 1.0))
        colored("#17110e", lambda: _oval(bm, [(1.72, 0.0925, 0.1085, 0.004), (1.748, 0.0895, 0.105, 0.004)], turn, 18, 1.0))
        colored("#4a4037", lambda: _oval(bm, [(1.746, 0.0885, 0.104, 0.004), (1.8, 0.08, 0.096, 0.002), (1.826, 0.056, 0.082, 0.0), (1.812, 0.012, 0.05, 0.0)], turn, 18, 1.0))


def goods(w, kind, x0, x1, z, y, glow, lamp, sides=9):
    """A shelf of things for sale, standing at height z along y: a few of one, then of another."""
    bm, rnd = w.part("inside"), w.rnd
    x = x0 + 0.06
    while x < x1 - 0.16:
        size, tint, paper, ink = rnd.uniform(0.8, 1.2), rnd.choice(TINTS[kind]), rnd.choice(PAPERS), rnd.choice(INKS)
        tins = 0.115 * rnd.choice((1, 1, 1, 2, 3))
        for _ in range(rnd.randint(2, 6) if kind != "hats" else 1):
            if x > x1 - 0.1 or rnd.random() < 0.07:
                break
            spot = Matrix.Translation((x, y + rnd.uniform(-0.03, 0.03), z)) @ Matrix.Rotation(rnd.uniform(-0.15, 0.15), 4, "Z") @ Matrix.Scale(size, 4)
            bright = glow * rnd.uniform(0.75, 1.1)

            def ring(color, profile, turns=sides, spot=spot, bright=bright):
                first = len(bm.faces)
                shapes.lathe(bm, profile, spot, turns)
                w.paint(first, color, bright, lamp)

            def front(color, wide, low, high, off, spot=spot, bright=bright):
                """A label across the front, `off` from the middle."""
                first = len(bm.faces)
                quad(bm, [spot @ Vector((px, -off, pz)) for px, pz in ((-wide / 2, low), (wide / 2, low), (wide / 2, high), (-wide / 2, high))])
                w.paint(first, color, bright, lamp)

            if kind == "bottles":
                ring(tint, [(0.036, 0), (0.038, 0.006), (0.038, 0.15), (0.032, 0.172), (0.016, 0.2), (0.013, 0.215)])
                ring(paper, [(0.0386, 0.045), (0.0386, 0.115)])
                ring(ink, [(0.0392, 0.085), (0.0392, 0.1)])
                ring(ink, [(0.0135, 0.215), (0.0145, 0.222), (0.0135, 0.262), (0, 0.266)])
                step = 0.095
            elif kind == "tins":
                ring("#8d8878", [(0.047, 0.0), (0.0495, 0.003), (0.047, 0.007), (0.047, tins - 0.007), (0.0495, tins - 0.003), (0.045, tins), (0.043, tins - 0.005), (0, tins - 0.005)])
                ring(tint, [(0.0476, 0.01), (0.0476, tins - 0.01)])
                ring(paper, [(0.0482, tins * 0.38), (0.0482, tins * 0.68)])
                ring(ink, [(0.0486, tins * 0.48), (0.0486, tins * 0.58)])
                step = 0.115
            elif kind == "hats":
                ring("#6b4a2c", [(0.055, 0), (0.05, 0.012), (0.012, 0.02), (0.012, 0.165)], 12)
                ring(tint, [(0.0, 0.16), (0.09, 0.163), (0.145, 0.158), (0.158, 0.168), (0.15, 0.176), (0.1, 0.178), (0.096, 0.185)], 20)
                ring(ink, [(0.0975, 0.18), (0.0965, 0.205)], 20)
                ring(tint, [(0.096, 0.2), (0.093, 0.265), (0.075, 0.292), (0.05, 0.288), (0.0, 0.272)], 20)
                step = 0.36
            elif kind == "loaves":
                first = len(bm.faces)
                shapes.block(bm, (0, 0, 0.045), (0.2, 0.12, 0.09), 0.04, spot, 2)
                w.paint(first, tint, bright, lamp)
                step = 0.212
            else:
                wide, tall, deep = {"books": (0.036, 0.22, 0.16), "boxes": (0.24, 0.2, 0.2)}[kind]
                tall *= rnd.uniform(0.85, 1.15)
                first = len(bm.faces)
                corners = [spot @ Vector((sx * wide / 2, sy * deep / 2, sz * tall)) for sz in (0, 1) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                for face in ((0, 1, 5, 4), (3, 0, 4, 7), (1, 2, 6, 5), (4, 5, 6, 7)):
                    quad(bm, [corners[k] for k in face])
                w.paint(first, tint, bright, lamp)
                if kind == "books":
                    for low, high in ((0.12, 0.15), (0.62, 0.84)):
                        front("#b08a48", wide * 0.96, tall * low, tall * high, deep / 2 + 0.001)
                    front(tint, wide * 0.8, tall * 0.65, tall * 0.81, deep / 2 + 0.002)
                else:
                    front(paper, wide * 0.8, tall * 0.2, tall * 0.74, deep / 2 + 0.001)
                    front(ink, wide * 0.62, tall * 0.5, tall * 0.65, deep / 2 + 0.002)
                    front(ink, wide * 0.4, tall * 0.3, tall * 0.36, deep / 2 + 0.002)
                step = wide + 0.012
            x += step * size * rnd.uniform(1.0, 1.08)
        x += rnd.uniform(0.02, 0.09)


def crate(bm, x0, x1, z0, z1, y0, y1):
    """A box standing on something, without its back and underside."""
    panel(bm, x0, x1, z0, z1, y0)
    quad(bm, ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)))
    quad(bm, ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)))
    quad(bm, ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)))


# --------------------------------------------------------------------- windows
def sash(w, material, x0, x1, z0, z1, y, panes):
    """One glazed frame: rails and stiles, glazing bars, and glass."""
    bm = w.part(material)
    rail = 0.046
    loop(bm, x0, x1, z0, z1, y, [(0.0, 0.0), (0.0, 0.022), (rail - 0.014, 0.022), (rail, 0.008), (rail, -0.004)])
    across, up = panes
    for k in range(1, across):
        x = x0 + rail + (x1 - x0 - 2 * rail) * k / across
        bar(bm, (x, y, z0 + rail), (x, y, z1 - rail), 0.022, 0.018, 0.005, ends=(False, False))
    for k in range(1, up):
        z = z0 + rail + (z1 - z0 - 2 * rail) * k / up
        bar(bm, (x0 + rail, y, z), (x1 - rail, y, z), 0.022, 0.018, 0.005, ends=(False, False))
    w.window_glass(x0 + rail, x1 - rail, z0 + rail, z1 - rail, y)


def head(w, x, z, wide, kind):
    """What carries the wall over an opening whose top is at z."""
    a, b = x - wide / 2, x + wide / 2
    if kind == "arch":
        # Bricks on end, fanned, with a stone at the crown.
        bm = w.part("masonry")
        layer = bm.loops.layers.uv["Wall"]
        count = int(wide / 0.085) | 1
        for k in range(count):
            t = (k + 0.5) / count * 2 - 1
            at = Matrix.Translation((x + t * wide * 0.53, -0.012, z - 0.02 + 0.055 * (1 - t * t))) @ Matrix.Rotation(t * 0.32, 4, "Y")
            first = len(bm.verts)
            sweep(bm, bar_profile(0.074, 0.012 + 0.008 * w.rnd.random(), 0.004), (0, 0.012, 0), (0, 0.012, 0.25))
            bm.verts.ensure_lookup_table()
            shift = w.rnd.randrange(40)
            for vert in bm.verts[first:]:
                for corner in vert.link_loops:
                    # Laid lengthwise along the wall's brick pattern, in the middle of one brick.
                    corner[layer].uv = (0.236 * shift + 0.02 + vert.co.z * 0.78, 0.0745 * 1.5 + vert.co.x * 0.8)
                vert.co = at @ vert.co
        if count > 5:
            bar(w.part("stone"), (x, 0, z - 0.015), (x, 0, z + 0.3), 0.13, 0.05, 0.012)
        return
    bm = w.part("stone")
    if kind == "hood":
        sweep(bm, [(0, 0.2), (0.03, 0.2), (0.035, 0.0), (0, 0.0)], (a - 0.12, 0, z), (b + 0.12, 0, z))
        sweep(bm, [(0, 0.34), (0.13, 0.325), (0.145, 0.315), (0.145, 0.29), (0.12, 0.275), (0.085, 0.262), (0.06, 0.235), (0.045, 0.2), (0, 0.2)], (a - 0.17, 0, z), (b + 0.17, 0, z))
        for side in (a - 0.07, b + 0.07):
            corbel(bm, side, z + 0.2, 0.09, 0.09, 0.24)
    else:
        sweep(bm, [(0, 0.23), (0.018, 0.23), (0.028, 0.22), (0.028, 0.012), (0.02, 0.002), (-REVEAL + 0.03, 0.0)], (a - 0.14, 0, z), (b + 0.14, 0, z))


def corbel(bm, x, top, wide, deep, tall):
    """A bracket that curls back into the wall beneath a ledge."""
    line = [(0, 0), (deep, 0), (deep, -tall * 0.12)]
    for k in range(1, 7):
        t = k / 6
        line.append((deep * (0.95 - 0.7 * t + 0.16 * math.sin(t * math.pi * 2)), -tall * (0.12 + 0.88 * t)))
    line.append((0, -tall))
    half = wide / 2
    layer = _uv(bm)
    sides = [[bm.verts.new((x + s * half, -o, top + u)) for o, u in line] for s in (-1, 1)]
    down = 0.0
    for k in range(1, len(line) - 1):
        step = math.hypot(line[k + 1][0] - line[k][0], line[k + 1][1] - line[k][1])
        face = bm.faces.new([sides[0][k], sides[0][k + 1], sides[1][k + 1], sides[1][k]])
        for corner, uv in zip(face.loops, ((0, down), (0, down + step), (wide, down + step), (wide, down))):
            corner[layer].uv = uv
        down += step
    for ring, flip in ((sides[0], False), (sides[1], True)):
        face = bm.faces.new(ring if not flip else list(reversed(ring)))
        for corner in face.loops:
            corner[layer].uv = (-corner.vert.co.y, corner.vert.co.z)


def window(w, x, z, wide=1.08, tall=1.78, *, top="flat", panes=(2, 1), material="sash_dark", glow=None, near=True, beyond=0.42):
    """A sash window in a stone-silled opening, with someone's room behind it, which runs on
    `beyond` it to each side. x is its middle, z its sill."""
    rnd = w.rnd
    x0, x1, z1 = x - wide / 2, x + wide / 2, z + tall
    w.cut(x0, x1, z, z1)
    head(w, x, z1, wide, top)
    # The sill slopes to shed rain, and has a drip under its lip.
    sweep(w.part("stone"), [(-REVEAL + 0.02, 0.012), (0.075, -0.018), (0.085, -0.028), (0.085, -0.1), (0.07, -0.108), (0.06, -0.1), (0, -0.1)], (x0 - 0.09, 0, z), (x1 + 0.09, 0, z))
    bm = w.part(material)
    y = REVEAL
    loop(bm, x0, x1, z, z1, y, [(0.0, 0.07), (0.042, 0.07), (0.052, 0.058), (0.052, -0.04)])
    a, b, low, high = x0 + 0.05, x1 - 0.05, z + 0.03, z1 - 0.05
    middle = (low + high) / 2
    lift = rnd.choice((0, 0, 0, 0, 0.12, 0.3, 0.5)) if near else 0
    sash(w, material, a, b, middle - 0.02, high, y - 0.03, panes)
    sash(w, material, a, b, low + lift, middle + 0.03 + lift, y + 0.012, panes)

    lit = rnd.random() < 0.42 if glow is None else glow > 0
    glow = (rnd.uniform(0.9, 2.1) if lit else 0.012) if glow is None else glow
    deep = rnd.uniform(1.6, 2.6)
    lamp = (x + rnd.uniform(-0.4, 0.4), y + deep * 0.5, z1 - 0.28)
    at = w.lamp_at(*lamp)
    back = y + 0.05
    room(w, max(0.1, x0 - beyond), min(w.wide - 0.1, x1 + beyond), z - 0.1, z1 + 0.35, back, deep, rnd.choice(WALLPAPERS), glow, at)
    if lit and rnd.random() < 0.7:
        pendant(w, *lamp, 0.55, glow, at)
    if lit and rnd.random() < 0.45:
        inside_ = w.part("inside")
        first = len(inside_.faces)
        px, pz = x + rnd.uniform(-0.5, 0.3), z + rnd.uniform(0.5, 0.9)
        crate(inside_, px, px + rnd.uniform(0.25, 0.5), pz, pz + rnd.uniform(0.3, 0.55), back + deep - 0.04, back + deep)
        w.paint(first, rnd.choice(("#5a4030", "#3c4a42", "#8a6a3a")), glow, at)
    if lit and near and rnd.random() < 0.2:
        figure(w, x + rnd.uniform(-0.2, 0.2), y + 0.55, z - 0.85, rnd.uniform(1.62, 1.8), glow * 0.5, at, rnd.random() < 0.6)
    cover = rnd.choices(("none", "drapes", "nets", "shade", "slats"), (0.8, 3, 2, 2.6, 1.2))[0]
    cloth = rnd.choice(CLOTHS)
    behind = min(glow, 1.4) * 0.42 if lit else 0.006
    hang = back + 0.05
    if cover == "drapes":
        gather = rnd.uniform(0.2, 0.36)
        drape(w, a - 0.03, a + wide * gather, z, z1, hang, cloth, behind, 3.5)
        drape(w, b - wide * gather, b + 0.03, z, z1, hang, cloth, behind, 3.5)
    elif cover == "nets":
        drape(w, a - 0.03, b + 0.03, z, z + tall * rnd.uniform(0.5, 1.0), hang, "#d8ccb0", behind * 1.1, 7, 0.018)
    elif cover == "shade":
        drape(w, a, b, z1 - tall * rnd.choice((0.3, 0.45, 0.55, 0.9)), z1, hang - 0.02, rnd.choice(("#c8a868", "#b98f52", "#8a8a5a")), behind * 1.3, 1, 0.004)
    elif cover == "slats" and near:
        inside_ = w.part("inside")
        first = len(inside_.faces)
        bottom = z1 - tall * rnd.uniform(0.55, 1.0)
        sz = z1
        while sz > bottom:
            quad(inside_, ((a, hang, sz - 0.036), (b, hang, sz - 0.036), (b, hang + 0.022, sz), (a, hang + 0.022, sz)))
            sz -= 0.052
        w.paint(first, "#c4ae84", behind * 1.2, at, 1.0)
    if near and rnd.random() < 0.16:
        flowerpot(w, x + rnd.uniform(-0.3, 0.3), -0.02, z)


def flowerpot(w, x, y, z):
    shapes.lathe(w.part("stone"), [(0.055, 0), (0.075, 0.13), (0.085, 0.13), (0.085, 0.155), (0.07, 0.155), (0.066, 0.135), (0.0, 0.135)], Matrix.Translation((x, y, z)), 14)
    bm = w.part("sash_green")
    for _ in range(9):
        a, out, up = w.rnd.uniform(0, 6.3), w.rnd.uniform(0.05, 0.14), w.rnd.uniform(0.1, 0.3)
        root = Vector((x, y, z + 0.13))
        tip = root + Vector((math.cos(a) * out, math.sin(a) * out * 0.7, up))
        side = Vector((-math.sin(a), math.cos(a), 0)) * 0.022
        bend = root.lerp(tip, 0.6) + Vector((0, 0, 0.04))
        quad(bm, (root - side * 0.3, root + side * 0.3, bend + side, bend - side))
        quad(bm, (bend - side, bend + side, tip + side * 0.15, tip - side * 0.15))


# ------------------------------------------------------------------- shopfronts
@dataclass
class Shop:
    """What a shopfront is. `door` is how far along it the door stands, from 0 to 1."""

    sign: str
    front: str  # the woodwork's paint, one of make_materials
    sells: str = "tins"  # one of TINTS, or a playhouse's seats
    door: float = 0.5
    glow: float = 1.2  # 0 when it is closed for the night
    font: str = "Teko"
    letters: str = "gold"
    pane: str = ""  # gilt lettering on the glass
    riser: str = "panels"
    shutter: bool = False
    awning: str = ""  # its canvas, one of make_materials


SIGN = (3.12, 3.72)  # the sign board's foot and top
HEAD = 2.98  # the top of the glass
SILL = 0.6
RECESS = 0.95
DOOR = 1.02


def shopfront(w, x0, x1, shop, text_mesh):
    """A shop at the foot of the wall: pilasters, a sign over them, windows on a panelled
    base, a door set back between them, and the shop inside."""
    w.holes.append((x0, x1, 0, SIGN[1] + 0.02))
    wood = w.part(shop.front)
    for x, side in ((x0 + 0.14, -1), (x1 - 0.14, 1)):
        pilaster(w, shop.front, x)
        corbel(wood, x, SIGN[1] + 0.02, 0.17, 0.2, 0.52)
        # Boards behind them keep the lit shop from showing past their edges.
        panel(wood, x - 0.14, x + 0.145, 0, SIGN[0], 0.004)
    panel(wood, x0, x1, SIGN[0], SIGN[1] + 0.02, 0.004)
    a, b = x0 + 0.28, x1 - 0.28
    middle = a + 0.72 + (b - a - 1.44) * shop.door
    d0, d1 = middle - DOOR / 2 - 0.1, middle + DOOR / 2 + 0.1
    # A sliver of window beside the door would be too narrow to be one.
    d0, d1 = (a if d0 - a < 0.5 else d0), (b if b - d1 < 0.5 else d1)
    lamp = ((a + b) / 2, 1.4, 2.42)
    at = w.lamp_at(*lamp)
    # A head beam runs across under the sign.
    sweep(wood, [(0, SIGN[0]), (0.05, SIGN[0]), (0.055, SIGN[0] - 0.02), (0.03, HEAD + 0.05), (0.03, HEAD), (-0.1, HEAD)], (a, 0, 0), (b, 0, 0), ends=(False, False))
    if shop.shutter:
        shutter(w, a, b, 0.02, HEAD + 0.02)
    else:
        for s0, s1 in ((a, d0), (d1, b)):
            if s1 - s0 > 0.3:
                display(w, s0, s1, shop, at, text_mesh)
        doorway(w, d0, d1, shop, at, s0=d0 > a, s1=d1 < b)
        interior(w, a, b, shop, lamp, at, text_mesh)
        if shop.glow > 0.3:
            power = 95 * shop.glow * (b - a) / 4
            w.light((middle, -0.12, 1.9), b - a, 2.2, power)
            # What falls out through the glass, across the wet sidewalk.
            w.light((middle, -0.14, 1.7), b - a, 1.6, power * 1.6, out=True)
    signboard(w, x0, x1, shop, text_mesh)
    if shop.awning:
        awning(w, x0 + 0.1, x1 - 0.1, shop.awning)


def pilaster(w, material, x):
    bm = w.part(material)
    half = 0.13
    face = [(0, half), (0.085, half), (0.095, half - 0.01), (0.095, half - 0.035), (0.075, half - 0.05), (0.075, -half + 0.05), (0.095, -half + 0.035), (0.095, -half + 0.01), (0.085, -half), (0, -half)]
    sweep(bm, face, (x, 0, 0.3), (x, 0, 2.82), ends=(False, False))
    plinth = [(0, 0.34), (0.1, 0.33), (0.125, 0.3), (0.125, 0.0), (0, 0.0)]
    crown = [(0, 3.12), (0.15, 3.12), (0.155, 3.1), (0.155, 3.05), (0.135, 3.02), (0.13, 2.95), (0.105, 2.9), (0.115, 2.88), (0.11, 2.84), (0.095, 2.82), (0, 2.82)]
    for profile in (plinth, crown):
        sweep(bm, profile, (x - 0.15, 0, 0), (x + 0.15, 0, 0))


def display(w, x0, x1, shop, lamp, text_mesh):
    """A window onto the street, with its goods on a stage behind the glass."""
    rnd = w.rnd
    wood = w.part(shop.front)
    if shop.riser == "tile":
        panel(w.part("tile"), x0, x1, 0.12, SILL - 0.05, 0.02)
        sweep(wood, [(-0.02, 0.13), (0.03, 0.13), (0.035, 0.12), (0.035, 0.0), (0, 0.0)], (x0, 0, 0), (x1, 0, 0), ends=(False, False))
    else:
        count = max(1, round((x1 - x0) / 0.75))
        for k in range(count):
            p0, p1 = (x0 + (x1 - x0) * (k + t) / count for t in (0, 1))
            loop(wood, p0, p1, 0.05, SILL - 0.05, 0.02, [(0.0, 0.0), (0.05, 0.0), (0.058, 0.022), (0.08, 0.022), (0.095, 0.006), (0.125, 0.006), (0.145, 0.018)])
            panel(wood, p0 + 0.145, p1 - 0.145, 0.195, SILL - 0.195, 0.002)
        sweep(wood, [(-0.02, 0.09), (0.02, 0.085), (0.026, 0.0), (0, 0.0)], (x0, 0, 0), (x1, 0, 0), ends=(False, False))
    sweep(wood, [(-0.06, SILL + 0.012), (0.075, SILL - 0.004), (0.088, SILL - 0.016), (0.088, SILL - 0.04), (0.06, SILL - 0.055), (0, SILL - 0.06)], (x0, 0, 0), (x1, 0, 0), ends=(False, False))
    y = 0.06
    loop(wood, x0, x1, SILL, HEAD, y, [(0.0, 0.06), (0.035, 0.06), (0.05, 0.045), (0.05, -0.03)])
    count = max(1, round((x1 - x0) / 1.25))
    transom = 2.36
    bar(wood, (x0 + 0.05, y, transom), (x1 - 0.05, y, transom), 0.07, 0.05, 0.012, ends=(False, False))
    for k in range(count):
        p0, p1 = (x0 + (x1 - x0) * (k + t) / count for t in (0, 1))
        if k:
            bar(wood, (p0, y, SILL + 0.05), (p0, y, HEAD - 0.05), 0.05, 0.045, 0.01, ends=(False, False))
        w.window_glass(p0 + 0.03, p1 - 0.03, SILL + 0.04, transom - 0.03, y)
        lights = max(2, round((p1 - p0) / 0.36))
        for n in range(1, lights):
            x = p0 + (p1 - p0) * n / lights
            bar(wood, (x, y, transom + 0.03), (x, y, HEAD - 0.05), 0.024, 0.022, 0.006, ends=(False, False))
        w.window_glass(p0 + 0.03, p1 - 0.03, transom + 0.03, HEAD - 0.04, y)
    if shop.pane:
        # Centered on one pane, so that no frame cuts through it.
        pane = (x1 - x0) / count
        middle = x0 + pane * (rnd.randrange(count) + 0.5)
        word = text_mesh(shop.pane, "Teko", 0.23, fine=False)
        fit = min(1.0, (pane - 0.24) / word.dimensions.x)
        word.data.transform(Matrix.Translation((middle, y - 0.006, 2.05)) @ Matrix.Scale(fit, 4) @ word.matrix_world.to_3x3().to_4x4())
        w.letters(word, "gold")
    # The stage, and a low back to it.
    stage = w.part("inside")
    first = len(stage.faces)
    quad(stage, ((x0, y + 0.02, SILL), (x1, y + 0.02, SILL), (x1, 0.8, SILL), (x0, 0.8, SILL)))
    panel(stage, x0, x1, SILL, SILL + 0.36, 0.8)
    w.paint(first, "#7a5c3a", shop.glow, lamp)
    if shop.sells == "seats":
        playbill(w, (x0 + x1) / 2, SILL + 0.02, min(0.66, x1 - x0 - 0.16), text_mesh, shop.glow, lamp)
        return
    goods(w, shop.sells, x0 + 0.08, x1 - 0.08, SILL, 0.34, shop.glow * 1.5, lamp)
    goods(w, shop.sells, x0 + 0.05, x1 - 0.05, SILL + 0.16, 0.62, shop.glow * 1.3, lamp)
    first = len(stage.faces)
    crate(stage, x0 + 0.03, x1 - 0.03, SILL, SILL + 0.16, 0.52, 0.74)
    w.paint(first, "#94734a", shop.glow, lamp)
    if rnd.random() < 0.6:
        show_card(w, rnd.uniform(x0 + 0.3, x1 - 0.4), SILL + 0.02, shop, text_mesh, lamp)


def playbill(w, x, z, wide, text_mesh, glow, lamp):
    """Tonight's bill in a gilt frame, stood in the window: an owl over the band's name."""
    stage = w.part("inside")
    tall = 1.52
    lean = Matrix.Translation((x, 0.3, z)) @ Matrix.Rotation(-0.1, 4, "X")

    def lay(tint, bright, shape):
        first = len(stage.faces)
        shape()
        w.paint(first, tint, glow * bright, lamp)

    def plate(half, low, high, out):
        quad(stage, [lean @ Vector(p) for p in ((-half, -out, low), (half, -out, low), (half, -out, high), (-half, -out, high))])

    def write(text, font, size, up):
        word = text_mesh(text, font, size, fine=False)
        fit = min(1.0, (wide - 0.14) / word.dimensions.x)
        word.data.transform(lean @ Matrix.Translation((0, -0.034, up)) @ Matrix.Scale(fit, 4) @ word.matrix_world.to_3x3().to_4x4())
        S.unfold(word)
        stage.from_mesh(word.data)
        bpy.data.objects.remove(word)

    def disc(across, up, radius, out, tall=1.0):
        shapes.lathe(stage, [(radius, 0.0), (radius, 0.003), (0.0, 0.003)], lean @ Matrix.Translation((across, -out, up)) @ shapes.FRONT @ Matrix.Diagonal((1, tall, 1, 1)), 20)

    lay("#b98a3c", 1.0, lambda: shapes.block(stage, (0, -0.008, tall / 2), (wide, 0.036, tall), 0.01, lean, segments=1))
    lay("#cdbb90", 1.5, lambda: plate(wide / 2 - 0.035, 0.035, tall - 0.035, 0.028))
    lay("#4a1610", 0.6, lambda: plate(wide / 2 - 0.05, 0.66, tall - 0.05, 0.03))
    owl = 1.08
    lay("#7d4413", 0.5, lambda: disc(0, owl, 0.2, 0.031, 1.15))
    for s in (-1, 1):
        tuft = [(s * 0.17, owl + 0.12), (s * 0.05, owl + 0.2), (s * 0.19, owl + 0.31)]
        lay("#7d4413", 0.5, lambda t=tuft[::s]: stage.faces.new([stage.verts.new(lean @ Vector((a, -0.032, b))) for a, b in t]))
        for radius, tint, out in ((0.088, "#2a1710", 0.034), (0.074, "#e2c682", 0.037), (0.034, "#17100c", 0.04)):
            lay(tint, 0.9, lambda s=s, r=radius, o=out: disc(s * 0.085, owl + 0.04, r, o))
    beak = [(-0.03, owl - 0.02), (0.0, owl - 0.1), (0.03, owl - 0.02)]
    lay("#2a1710", 1.6, lambda: stage.faces.new([stage.verts.new(lean @ Vector((a, -0.042, b))) for a, b in beak]))
    lay("#5a1c14", 1.4, lambda: write("The Brass", "Pacifico", 0.13, 0.55))
    lay("#2a1710", 1.4, lambda: write("OWLS", "Teko", 0.34, 0.36))
    lay("#5a1c14", 1.4, lambda: write("STALLS 10¢", "Teko", 0.14, 0.17))
    lay("#2a1710", 1.4, lambda: plate(wide / 2 - 0.1, 0.085, 0.095, 0.03))


def show_card(w, x, z, shop, text_mesh, lamp):
    """A hand-lettered price card, leaning in the window. Its layers stand far enough
    apart to keep their order when the web files round their corners."""
    stage = w.part("inside")
    glow = max(shop.glow, 0.1)
    lean = Matrix.Translation((x + 0.12, 0.16, z)) @ Matrix.Rotation(-0.185, 4, "X")
    ink = w.rnd.choice(INKS)
    texels = stage.faces.layers.float["texels"]

    def lay(shape, tint, bright):
        first = len(stage.faces)
        shape()
        w.paint(first, tint, glow * bright, lamp)
        # The lettering is small, and it is there to be read.
        for face in stage.faces[first:]:
            face[texels] = 3.0

    def plate(x0, x1, z0, z1, out):
        quad(stage, [lean @ Vector(p) for p in ((x0, -out, z0), (x1, -out, z0), (x1, -out, z1), (x0, -out, z1))])

    def write(text, size, up):
        word = text_mesh(text, "Teko", size, fine=False)
        word.data.transform(lean @ Matrix.Translation((0, -0.008, up)) @ word.matrix_world.to_3x3().to_4x4())
        S.unfold(word)
        stage.from_mesh(word.data)
        bpy.data.objects.remove(word)

    lay(lambda: plate(-0.13, 0.13, 0.0, 0.34, 0.0), "#cdbb90", 0.9)
    lay(lambda: plate(-0.118, 0.118, 0.245, 0.328, 0.004), ink, 0.9)
    lay(lambda: write(w.rnd.choice(("SALE", "NEW", "TODAY", "BEST")), 0.085, 0.287), "#cdbb90", 0.9)
    lay(lambda: write(w.rnd.choice(("10¢", "25¢", "50¢", "$1", "$2")), 0.17, 0.14), ink, 0.9)
    lay(lambda: plate(-0.08, 0.08, 0.034, 0.042, 0.004), ink, 0.9)


def doorway(w, x0, x1, shop, lamp, s0, s1):
    """The door, back from the street between the windows' returns."""
    wood = w.part(shop.front)
    y = RECESS
    for x, side, glazed in ((x0, 1, s0), (x1, -1, s1)):
        if not glazed:
            corners = ((x, 0, 0), (x, y, 0), (x, y, HEAD), (x, 0, HEAD))
            quad(wood, corners if side > 0 else [corners[k] for k in (1, 0, 3, 2)])
            continue
        # The window turns the corner on a post, over the same base.
        corners = ((x, 0.02, 0), (x, y, 0), (x, y, SILL), (x, 0.02, SILL))
        quad(wood, corners if side > 0 else [corners[k] for k in (1, 0, 3, 2)])
        out = Vector((side, 0, 0))
        for along, wide in ((0.035, 0.07), (y - 0.03, 0.06)):
            bar(wood, (x, along, SILL), (x, along, HEAD), wide, 0.03, 0.008, out, ends=(False, False))
        for z in (SILL + 0.03, 2.36, HEAD - 0.03):
            ends = ((x, 0.05, z), (x, y, z))
            bar(wood, *(ends if side > 0 else reversed(ends)), 0.06, 0.028, 0.008, out, ends=(False, False))
        pane = ((x, 0.07, SILL + 0.06), (x, y - 0.05, SILL + 0.06), (x, y - 0.05, 2.33), (x, 0.07, 2.33))
        quad(w.glass, pane if side > 0 else [pane[k] for k in (1, 0, 3, 2)])
    quad(w.part("tile"), ((x0, 0, 0.01), (x1, 0, 0.01), (x1, y, 0.02), (x0, y, 0.02)))
    quad(wood, ((x0, y, HEAD), (x1, y, HEAD), (x1, 0, HEAD), (x0, 0, HEAD)))
    # The frame fills what the door leaves of the opening.
    a, b = (x0 + x1 - DOOR) / 2, (x0 + x1 + DOOR) / 2
    for p0, p1 in ((x0, a - 0.05), (b + 0.05, x1)):
        if p1 - p0 > 0.01:
            panel(wood, p0, p1, 0, HEAD, y)
    loop(wood, a - 0.06, b + 0.06, 0.0, HEAD, y, [(0.0, 0.0), (0.0, 0.04), (0.05, 0.04), (0.06, 0.028), (0.06, -0.05)])
    bar(wood, (a, y, 2.3), (b, y, 2.3), 0.08, 0.04, 0.01, ends=(False, False))
    w.window_glass(a, b, 2.34, HEAD - 0.06, y + 0.02)
    door(w, shop.front, a, b, 0.03, 2.26, y + 0.03, glazed=0.95)


def door(w, material, x0, x1, z0, z1, y, glazed):
    """A door with a panel below, glass from the height `glazed` up, and brass on it."""
    wood = w.part(material)
    low = z0 + glazed
    step = [(0.0, 0.0), (0.0, 0.02), (0.1, 0.02), (0.112, 0.004), (0.112, -0.012)]
    loop(wood, x0, x1, z0, low, y, step)
    loop(wood, x0, x1, low, z1, y, step)
    loop(wood, x0 + 0.11, x1 - 0.11, z0 + 0.11, low - 0.11, y - 0.004, [(0.0, 0.0), (0.06, 0.0), (0.09, 0.014), (0.13, 0.014)])
    panel(wood, x0 + 0.24, x1 - 0.24, z0 + 0.24, low - 0.24, y - 0.018)
    w.window_glass(x0 + 0.11, x1 - 0.11, low + 0.11, z1 - 0.11, y)
    brass = w.part("gold")
    panel(brass, x0 + 0.03, x1 - 0.03, z0 + 0.02, z0 + 0.09, y - 0.022)
    hold = x1 - 0.055
    bar(brass, (hold, y - 0.02, 0.92), (hold, y - 0.02, 1.2), 0.05, 0.006, 0.002)
    shapes.lathe(brass, [(0.012, 0.0), (0.012, 0.03), (0.026, 0.04), (0.03, 0.054), (0.022, 0.068), (0.0, 0.072)], Matrix.Translation((hold, y - 0.026, 1.06)) @ shapes.FRONT, 14)


def foyer(w, x0, x1, back, glow, at, text_mesh):
    """A playhouse's foyer: red carpet up to velvet curtains, and a box to buy a seat from."""
    bm = w.part("inside")

    def lay(tint, bright, shape, own=0.0):
        first = len(bm.faces)
        shape()
        w.paint(first, tint, glow * bright, at, own)

    middle = (x0 + x1) / 2
    lay("#6a1712", 1.2, lambda: quad(bm, ((middle - 0.9, 0.2, 0.03), (middle + 0.9, 0.2, 0.03), (middle + 0.9, back, 0.03), (middle - 0.9, back, 0.03))))
    for a, b in ((x0 - 0.05, middle - 0.24), (middle + 0.24, x1 + 0.05)):
        drape(w, a, b, 0.03, 2.62, back - 0.12, "#8a1c16", glow * 0.75, (b - a) * 4.5, 0.07)
    lay("#3a120c", 0.5, lambda: panel(bm, middle - 0.5, middle + 0.5, 0.03, 2.6, back - 0.02))
    # The pelmet over them, with a gilt fringe.
    drape(w, x0 - 0.05, x1 + 0.05, 2.36, 2.92, back - 0.26, "#741712", glow * 0.8, (x1 - x0) * 3, 0.04)
    lay("#c2913e", 1.3, lambda: panel(bm, x0 - 0.05, x1 + 0.05, 2.33, 2.38, back - 0.31))
    # The ticket box stands to one side, lit within.
    box, half = x0 + 0.62, 0.46
    y = back - 1.25
    lay("#5c1812", 1.3, lambda: crate(bm, box - half, box + half, 0.03, 1.02, y, y + 0.7))
    lay("#c2913e", 1.5, lambda: crate(bm, box - half - 0.03, box + half + 0.03, 1.02, 1.07, y - 0.04, y + 0.74))
    lay("#5c1812", 1.3, lambda: crate(bm, box - half - 0.03, box + half + 0.03, 1.98, 2.3, y - 0.04, y + 0.74))
    for s in (-1, 1):
        lay("#c2913e", 1.4, lambda s=s: crate(bm, box + s * half - 0.025, box + s * half + 0.025, 1.07, 1.98, y, y + 0.05))
    lay("#d9b070", 0.8, lambda: panel(bm, box - half, box + half, 1.07, 1.98, y + 0.66), 1.0)
    figure(w, box, y + 0.42, 0.02, 1.62, glow * 0.7, at, False)
    word = text_mesh("TICKETS", "Teko", 0.26, fine=False)
    word.data.transform(Matrix.Translation((box, y - 0.045, 2.13)) @ word.matrix_world.to_3x3().to_4x4())
    S.unfold(word)
    lay("#ffdf9c", 1.0, lambda: bm.from_mesh(word.data), 1.0)
    bpy.data.objects.remove(word)
    for k in range(3):
        pendant(w, x0 + (x1 - x0) * (k + 0.5) / 3, 1.5, 2.45, 0.6, glow, at)


def interior(w, x0, x1, shop, lamp, at, text_mesh):
    """The shop itself: shelves of stock along its back wall, a counter, and its lamps."""
    glow, rnd = shop.glow, w.rnd
    deep = 3.0
    paper = rnd.choice(WALLPAPERS)
    room(w, x0 - 0.1, x1 + 0.1, 0.02, HEAD + 0.12, 0.12, deep, paper, glow, at, floor=True)
    for side in (-1, 1):
        dress(w, x0 - 0.1 if side < 0 else x1 + 0.1, -side, 0.12, deep, paper, glow, at)
    bm = w.part("inside")
    back = 0.12 + deep
    if shop.sells == "seats":
        foyer(w, x0, x1, back, glow, at, text_mesh)
        return
    for z in (0.95, 1.38, 1.8, 2.2):
        first = len(bm.faces)
        sweep(bm, [(0, 0.0), (0.26, 0.0), (0.26, -0.03), (0, -0.03)], (x0, back, z), (x1, back, z), ends=(False, False))
        w.paint(first, "#6b4a2c", glow, at)
        goods(w, shop.sells if rnd.random() < 0.6 else rnd.choice(("tins", "bottles", "boxes")), x0, x1, z, back - 0.15, glow, at, 6)
    first = len(bm.faces)
    c0 = x0 + (x1 - x0) * rnd.uniform(0.05, 0.2)
    crate(bm, c0, c0 + (x1 - x0) * 0.62, 0.02, 1.0, 2.0, 2.5)
    w.paint(first, "#5c3c24", glow, at)
    count = max(1, round((x1 - x0) / 1.7))
    for k in range(count):
        pendant(w, x0 + (x1 - x0) * (k + 0.5) / count, lamp[1] + rnd.uniform(-0.2, 0.2), lamp[2], 0.7, glow, at)
    if glow > 0:
        figure(w, c0 + (x1 - x0) * rnd.uniform(0.15, 0.5), 2.72, 0.02, rnd.uniform(1.65, 1.8), glow, at, rnd.random() < 0.3)
        if rnd.random() < 0.7:
            figure(w, x0 + (x1 - x0) * rnd.uniform(0.2, 0.8), 1.5, 0.02, rnd.uniform(1.65, 1.82), glow * 0.7, at)


def signboard(w, x0, x1, shop, text_mesh):
    """The board over a shop, its raised lettering, and the ledge that keeps the rain off."""
    wood = w.part(shop.front)
    low, high = SIGN
    a, b = x0 + 0.26, x1 - 0.26
    panel(wood, a, b, low, high, -0.03)
    loop(wood, a, b, low, high, -0.03, [(0.0, 0.0), (0.01, 0.03), (0.035, 0.03), (0.05, 0.012), (0.062, 0.016), (0.07, 0.0)])
    ledge = [(0, 0.23), (0.27, 0.17), (0.29, 0.16), (0.29, 0.125), (0.26, 0.105), (0.245, 0.075), (0.2, 0.05), (0.12, 0.04), (0.11, 0.0), (0, 0.0)]
    sweep(wood, ledge, (x0 - 0.05, 0, high), (x1 + 0.05, 0, high))
    # Lead flashing dresses the ledge into the wall.
    sweep(w.part("zinc"), [(0, 0.3), (0.012, 0.295), (0.012, 0.245), (0.285, 0.176), (0.297, 0.16), (0.297, 0.14)], (x0 - 0.06, 0, high), (x1 + 0.06, 0, high), ends=(False, False))
    # Block capitals stand well apart; a script's letters have to join.
    size, spacing = (0.62, 1.22) if shop.font == "Teko" else (0.52, 1.0)
    word = text_mesh(shop.sign, shop.font, size, extrude=0.01, bevel=0.003, fine=False, spacing=spacing)
    wide = word.dimensions.x
    fit = min(1.0, (b - a - 0.5) / wide)
    word.data.transform(Matrix.Translation(((a + b) / 2, -0.044, (low + high) / 2)) @ Matrix.Diagonal((fit, 1, min(1, fit * 1.15), 1)) @ word.matrix_world.to_3x3().to_4x4())
    w.letters(word, shop.letters)
    if shop.glow > 0 and not shop.shutter:
        # Swan-necked lamps lean out over the sign.
        count = max(2, round((b - a) / 1.7))
        for k in range(count):
            x = a + (b - a) * (k + 0.5) / count
            sign_lamp(w, x, high + 0.13)


def sign_lamp(w, x, z, power=14, root=0.29):
    """A swan-necked lamp that leans out from something `root` in front of the wall."""
    bm = w.part("iron")
    neck = [(x, -root - 0.42 * math.sin(t * math.pi * 0.62), z + 0.02 + 0.2 * math.sin(t * math.pi)) for t in (k / 9 for k in range(10))]
    shapes.tube(bm, neck, 0.011, 7)
    tip = Matrix.Translation(neck[-1]) @ Matrix.Rotation(-0.75, 4, "X")
    shapes.lathe(bm, [(0.0, 0.03), (0.03, 0.025), (0.035, -0.01), (0.1, -0.075), (0.105, -0.075), (0.105, -0.082), (0.1, -0.08)], tip, 24, caps=False)
    # White enamel lines the shade, clear of it so that rounding cannot cross them. The bulb
    # lights it less toward the rim, ring by ring.
    inner = w.part("inside")
    lining = [(0.1, -0.081), (0.091, -0.076), (0.08, -0.069), (0.068, -0.06), (0.056, -0.051), (0.044, -0.043), (0.02, -0.034)]
    for ring, glow in zip(zip(lining, lining[1:]), (0.55, 0.75, 1.0, 1.4, 1.9, 2.6)):
        first = len(inner.faces)
        shapes.lathe(inner, ring, tip, 24, caps=False)
        w.paint(first, "#ffd9a0", glow, w.lamp_at(x, 0, z), 1.0)
    first = len(inner.faces)
    shapes.lathe(inner, [(0.0, -0.085), (0.026, -0.075), (0.032, -0.05), (0.02, -0.025)], tip, 10)
    w.paint(first, "#ffe0a8", 9.0, w.lamp_at(x, 0, z), 1.0)
    w.light((x, neck[-1][1] + 0.03, neck[-1][2] - 0.1), 0, 0, power)


def shutter(w, x0, x1, z0, z1):
    """A roller shutter, pulled down for the night, with a dent where someone kicked it."""
    bm = w.part("zinc")
    count = int((z1 - z0) / 0.082)
    line = []
    for k in range(count):
        z = z1 - k * 0.082
        line += [(0.0, z), (0.012, z - 0.012), (0.018, z - 0.04), (0.012, z - 0.068)]
    line.append((0.0, z1 - count * 0.082))
    first = len(bm.verts)
    n = 14
    for k in range(n):
        sweep(bm, line, (x0 + (x1 - x0) * k / n, 0.02, 0), (x0 + (x1 - x0) * (k + 1) / n, 0.02, 0), ends=(False, False))
    bm.verts.ensure_lookup_table()
    cx, cz = x0 + (x1 - x0) * w.rnd.uniform(0.3, 0.7), w.rnd.uniform(0.5, 0.9)
    for vert in bm.verts[first:]:
        away = math.hypot((vert.co.x - cx) / 0.42, (vert.co.z - cz) / 0.3)
        vert.co.y += 0.05 * max(0.0, 1 - away * away) ** 2
    bar(bm, (x0, 0.0, z0 + 0.03), (x1, 0.0, z0 + 0.03), 0.06, 0.035, 0.008, ends=(False, False))
    for x in (x0, x1):
        bar(bm, (x, 0.02, z0), (x, 0.02, z1), 0.07, 0.05, 0.008, ends=(False, False))


# ------------------------------------------------------------- the rest of a wall
def awning(w, x0, x1, material):
    """A canvas awning on an iron frame: wet, sagging between its ribs, with a scalloped edge."""
    top, front, out = (2.98, 2.18, 1.35)
    ribs = max(2, round((x1 - x0) / 0.95))
    across, down = ribs * 6, 6
    cloth = w.part(material)
    layer, stripes = _uv(cloth), cloth.loops.layers.uv.get("Stripes")
    turn = w.rnd.uniform(0, 6)

    def spot(i, j, under=0.0):
        s, t = i / across, j / down
        sag = (0.055 + 0.02 * math.sin(turn + 5 * s)) * math.sin(math.pi * (s * ribs % 1)) * math.sin(math.pi * min(1, t * 1.02))
        return Vector((x0 + (x1 - x0) * s, -0.06 - (out - 0.06) * t, top + (front - top) * t - sag - under))

    def hem(i, j, under=0.0):
        # The edge hangs in scallops, one to a stripe, and stirs in the wind.
        s = i / across
        drop = 0.24 - 0.07 * abs(math.cos(math.pi * s * (x1 - x0) / 0.21)) ** 2
        sway = 0.02 * math.sin(turn + 9 * s) * j
        return spot(i, down, under) + Vector((0, -0.012 - sway + under, -drop * j))

    slope = (out * out + (top - front) ** 2) ** 0.5
    for place, rows, tall, first in ((spot, down, slope / down, 0.0), (hem, 1, 0.24, slope)):
        fine = 1 if place is spot else 4
        for under in (0.0, 0.012):
            grid = [[cloth.verts.new(place(i / fine, j, under)) for i in range(across * fine + 1)] for j in range(rows + 1)]
            for j in range(rows):
                for i in range(across * fine):
                    corners = [(i, j + 1), (i + 1, j + 1), (i + 1, j), (i, j)]
                    face = cloth.faces.new([grid[b][a] for a, b in (corners if under == 0.0 else reversed(corners))])
                    for corner, (a, b) in zip(face.loops, corners if under == 0.0 else reversed(corners)):
                        along = (x1 - x0) * a / (across * fine)
                        corner[layer].uv = (along + (20 if under else 0), first + b * tall)
                        corner[stripes].uv = (along, first + b * tall)
    iron = w.part("iron")
    shapes.tube(iron, [(x0 - 0.02, -out, front), (x1 + 0.02, -out, front)], 0.018, 8)
    bar(iron, (x0 - 0.05, 0, top + 0.03), (x1 + 0.05, 0, top + 0.03), 0.1, 0.1, 0.02)
    for x in (x0, x1):
        shapes.tube(iron, [(x, 0, front - 0.02), (x, -out, front - 0.01)], 0.014, 7)
        shapes.tube(iron, [(x, -0.05, top), (x, -out, front)], 0.012, 6)


def entrance(w, x, material, glow=0.9):
    """The door to the rooms upstairs, up two steps, in a surround of cut stone."""
    x0, x1, top = x - 0.62, x + 0.62, 2.85
    w.cut(x0, x1, 0, top, 0.42)
    stone = w.part("stone")
    for side in (-1, 1):
        px = x + side * 0.78
        bar(stone, (px, 0, 0.0), (px, 0, 0.45), 0.36, 0.13, 0.015)
        bar(stone, (px, 0, 0.45), (px, 0, top), 0.3, 0.09, 0.02, ends=(False, False))
        corbel(stone, px, top + 0.34, 0.2, 0.24, 0.42)
    sweep(stone, [(0, 0.34), (0.05, 0.34), (0.05, 0.02), (0.04, 0.0), (-0.1, 0.0)], (x0 - 0.02, 0, top), (x1 + 0.02, 0, top))
    sweep(stone, [(0, 0.56), (0.34, 0.5), (0.36, 0.49), (0.36, 0.44), (0.32, 0.42), (0.3, 0.38), (0.26, 0.34), (0, 0.34)], (x - 1.05, 0, top), (x + 1.05, 0, top))
    for k, (deep, z) in enumerate(((0.62, 0.16), (0.3, 0.32))):
        sweep(stone, [(-0.42, z), (deep - 0.02, z - 0.006), (deep, z - 0.025), (deep, z - 0.16)], (x - 0.95 + k * 0.12, 0, 0), (x + 0.95 - k * 0.12, 0, 0))
    y = 0.42
    wood = w.part(material)
    loop(wood, x0, x1, 0.32, top, y, [(0.0, 0.0), (0.0, 0.06), (0.06, 0.06), (0.075, 0.045), (0.075, -0.06)])
    bar(wood, (x0 + 0.07, y, 2.44), (x1 - 0.07, y, 2.44), 0.08, 0.05, 0.012, ends=(False, False))
    w.window_glass(x0 + 0.075, x1 - 0.075, 2.48, top - 0.075, y + 0.01)
    door(w, material, x0 + 0.08, x1 - 0.08, 0.34, 2.4, y + 0.02, glazed=1.1)
    lamp = (x, y + 1.0, 2.6)
    at = w.lamp_at(*lamp)
    room(w, x0 - 0.1, x1 + 0.1, 0.33, top + 0.1, y + 0.06, 2.2, "#8a6a42", glow, at)
    if glow > 0:
        pendant(w, *lamp, 0.4, glow, at)
    # Stairs climb away from the door, beside a banister.
    bm = w.part("inside")
    left, right = x - 0.3, x + 0.7
    for part, tint in (("tread", "#6b4a2c"), ("riser", "#94805c")):
        first = len(bm.faces)
        for k in range(9):
            near, up = y + 0.62 + 0.22 * k, 0.33 + 0.19 * (k + 1)
            if part == "tread":
                shapes.block(bm, ((left + right) / 2, near + 0.1, up - 0.015), (right - left, 0.26, 0.03), 0.006, segments=1)
            else:
                quad(bm, ((left, near, up - 0.19), (right, near, up - 0.19), (right, near, up - 0.03), (left, near, up - 0.03)))
        w.paint(first, tint, glow, at)
    first = len(bm.faces)
    for k in range(9):
        near, up = y + 0.7 + 0.22 * k, 0.33 + 0.19 * (k + 1)
        shapes.tube(bm, [(left, near, up), (left, near, up + 0.82)], 0.014, 6)
    shapes.tube(bm, [(left, y + 0.6, 1.24), (left, y + 2.1, 1.24 + 1.5 * 0.19 / 0.22)], 0.03, 8)
    shapes.lathe(bm, [(0.05, 0.0), (0.045, 0.9), (0.065, 0.93), (0.05, 0.97), (0.0, 1.0)], Matrix.Translation((left, y + 0.56, 0.33)), 10)
    w.paint(first, "#4a2c18", glow, at)


def ledge(w, z, kind="course"):
    """Stone along the whole wall: a course between floors, or the cornice that crowns it."""
    bm = w.part("stone")
    if kind == "course":
        sweep(bm, [(0, 0.2), (0.07, 0.185), (0.085, 0.17), (0.085, 0.12), (0.06, 0.095), (0.05, 0.05), (0.02, 0.035), (0.02, 0.0), (0, 0.0)], (-0.02, 0, z), (w.wide + 0.02, 0, z))
        return
    sweep(bm, [(0, 0.95), (0.52, 0.86), (0.545, 0.84), (0.545, 0.76), (0.51, 0.74), (0.49, 0.66), (0.43, 0.6), (0.34, 0.58), (0.33, 0.5), (0.16, 0.48), (0.14, 0.36), (0.08, 0.3), (0.06, 0.06), (0.03, 0.03), (0.03, 0.0), (0, 0.0)], (-0.04, 0, z), (w.wide + 0.04, 0, z))
    count = max(2, round(w.wide / 0.98))
    for k in range(count):
        corbel(bm, (k + 0.5) * w.wide / count, z + 0.58, 0.16, 0.34, 0.5)
    teeth = round(w.wide / 0.21)
    for k in range(teeth):
        x = (k + 0.5) * w.wide / teeth
        bar(bm, (x, -0.08, z + 0.49), (x, -0.08, z + 0.37), 0.1, 0.075, 0.006, ends=(False, True))


def quoins(w, top):
    """Alternating blocks up the wall's corners."""
    bm = w.part("stone")
    z, k = GROUND_FLOOR + 0.12, 0
    while z < top - 0.35:
        long = 0.52 if k % 2 else 0.32
        for x in (long / 2, w.wide - long / 2):
            bar(bm, (x, 0, z + 0.012), (x, 0, z + 0.318), long, 0.035, 0.014)
        z += 0.33
        k += 1


def downpipe(w, x, top):
    """A rain pipe from the gutter to the ground, strapped to the wall and kicked out at its foot."""
    bm = w.part("iron")
    shapes.tube(bm, [(x, -0.09, top - 0.2), (x, -0.09, 0.3), (x, -0.1, 0.2), (x, -0.16, 0.1), (x, -0.24, 0.05)], 0.048, 10)
    z = 0.7
    while z < top - 0.6:
        shapes.lathe(bm, [(0.05, 0.0), (0.06, 0.004), (0.06, 0.055), (0.05, 0.06)], Matrix.Translation((x, -0.09, z)), 12)
        bar(bm, (x - 0.075, 0, z + 0.03), (x + 0.075, 0, z + 0.03), 0.03, 0.06, 0.004)
        z += 1.62
    shapes.molding(bm, [(0.06, 0.06, 0.015, top - 0.42), (0.13, 0.1, 0.02, top - 0.2), (0.14, 0.11, 0.02, top - 0.17), (0.14, 0.11, 0.02, top - 0.12)], 3)
    for vert in bm.verts[-48:]:
        vert.co.x += x
        vert.co.y -= 0.09


def loading_bay(w, x, floors):
    """A column of plank doors, one to a floor, under the beam and tackle that hoist the
    goods up to them. One stands open, with a light on inside."""
    rnd = w.rnd
    half = 0.8
    wood, iron = w.part("timber"), w.part("iron")
    open_ = rnd.randrange(-1, floors - 1)
    for f in range(-1, floors):
        z, tall = (0.04, 2.5) if f < 0 else (GROUND_FLOOR + f * FLOOR + 0.5, 2.15)
        w.cut(x - half, x + half, z, z + tall)
        bar(w.part("stone"), (x - half - 0.16, 0, z + tall + 0.13), (x + half + 0.16, 0, z + tall + 0.13), 0.26, 0.04, 0.012)
        shapes.block(iron, (x, -0.04, z - 0.03), (2 * half + 0.2, 0.3, 0.06), 0.01, segments=1)
        lit = f == open_
        lamp = (x + 0.2, 1.3, z + tall - 0.35)
        at = w.lamp_at(*lamp)
        if lit:
            room(w, x - half - 0.04, x + half + 0.04, z - 0.02, z + tall + 0.3, REVEAL + 0.02, 2.6, "#7a6242", 1.7, at, floor=True)
            pendant(w, *lamp, 0.5, 1.7, at)
            inside_ = w.part("inside")
            for cx, wide, up in ((x - 0.42, 0.7, 0.62), (x - 0.35, 0.5, 1.06), (x + 0.5, 0.6, 0.5)):
                first = len(inside_.faces)
                crate(inside_, cx - wide / 2, cx + wide / 2, z, z + up, 1.7, 2.3)
                w.paint(first, rnd.choice(("#7a5c36", "#5e4426")), 1.7, at)
        for s in (-1, 1):
            # Each leaf: planks on ledges, shut in the opening or folded back on the wall.
            y = -0.05 if lit else REVEAL - 0.03
            for k in range(4):
                px = x + s * (half * (k + 0.5) / 4 + (half + 0.03 if lit else 0.006))
                shapes.block(wood, (px, y, z + tall / 2), (half / 4 - 0.008, 0.04, tall - 0.03), 0.006, segments=1)
            middle = x + s * (half / 2 + (half + 0.03 if lit else 0.0))
            for up in (0.3, tall / 2, tall - 0.3):
                shapes.block(iron, (middle, y - 0.026, z + up), (half - 0.06, 0.012, 0.07), 0.004, segments=1)
    # The beam runs out of the wall over the top doors, under a hood of boards.
    top = GROUND_FLOOR + (floors - 1) * FLOOR + 0.5 + 2.15 + 0.42
    shapes.block(wood, (x, -0.62, top), (0.17, 1.4, 0.22), 0.015, segments=1)
    for s in (-1, 1):
        lean = Matrix.Translation((x + s * 0.36, -0.6, top + 0.42)) @ Matrix.Rotation(s * 0.62, 4, "Y")
        shapes.block(wood, (0, 0, 0), (0.94, 1.36, 0.045), 0.008, lean, segments=1)
        shapes.tube(iron, [(x, -1.15, top - 0.06), (x + s * 0.5, -0.02, top - 0.75)], 0.022, 6)
    shapes.lathe(iron, [(0.0, -0.035), (0.13, -0.035), (0.1, 0.0), (0.13, 0.035), (0.0, 0.035)], Matrix.Translation((x, -1.12, top - 0.26)) @ Matrix.Rotation(math.pi / 2, 4, "Y"), 14)
    foot = GROUND_FLOOR + 0.7
    shapes.tube(iron, [(x, -1.24, top - 0.26), (x, -1.24, foot)], 0.016, 5)
    shapes.tube(iron, [(x, -1.24, foot + 0.02), (x, -1.24, foot - 0.12), (x + 0.09, -1.24, foot - 0.22), (x + 0.03, -1.24, foot - 0.32), (x - 0.07, -1.24, foot - 0.26)], 0.024, 6)


def fire_escape(w, x0, floors, long=3.4, deep=1.0):
    """Slatted balconies at each floor, joined by steep stairs, with a drop ladder at the foot."""
    bm = w.part("iron")
    x1 = x0 + long
    for f in range(floors):
        z = GROUND_FLOOR + f * FLOOR + 0.06
        for k in range(9):
            y = -0.06 - (deep - 0.1) * k / 8
            bar(bm, (x0, y, z), (x1, y, z), 0.045, 0.02, 0.003, Vector((0, 0, 1)))
        for x in (x0, (x0 + x1) / 2, x1):
            bar(bm, (x, 0, z), (x, -deep, z), 0.05, 0.05, 0.004, Vector((0, 0, -1)))
            # Struts back to the wall.
            shapes.tube(bm, [(x, -deep + 0.08, z - 0.04), (x, -deep * 0.55, z - 0.4), (x, -0.02, z - 0.78)], 0.014, 6)
        for level, r in ((z + 0.98, 0.02), (z + 0.55, 0.011)):
            shapes.tube(bm, [(x0, 0, level), (x0, -deep, level), (x1, -deep, level), (x1, 0, level)], r, 7)
        count = int(long / 0.17)
        for k in range(count + 1):
            x = x0 + long * k / count
            shapes.tube(bm, [(x, -deep, z), (x, -deep, z + 0.98)], 0.0085, 5)
        for x in (x0, x1):
            for k in range(1, 5):
                shapes.tube(bm, [(x, -deep * k / 5, z), (x, -deep * k / 5, z + 0.98)], 0.0085, 5)
        if f < floors - 1:
            way = 1 if f % 2 else -1
            foot, top = (x0 + x1) / 2 - way * 1.35, (x0 + x1) / 2 + way * 1.1
            for y in (-0.22, -0.72):
                a, b = Vector((foot, y, z + 0.02)), Vector((top, y, z + FLOOR))
                side = (b - a).normalized().cross(Vector((0, 1, 0)))
                bar(bm, a, b, 0.012, 0.12, 0.003, side if side.z > 0 else -side)
                shapes.tube(bm, [a + Vector((0, 0, 0.85)), b + Vector((0, 0, 0.85))], 0.014, 6)
            for k in range(1, 13):
                p = Vector((foot, 0, z)).lerp(Vector((top, 0, z + FLOOR)), k / 13)
                bar(bm, (p.x, -0.22, p.z), (p.x, -0.72, p.z), 0.15, 0.018, 0.003, Vector((0, 0, 1)))
    z = GROUND_FLOOR + 0.06
    for x in (x0 + 0.5, x0 + 0.92):
        shapes.tube(bm, [(x, -deep * 0.5, z + 0.9), (x, -deep * 0.5, z - 1.7)], 0.016, 6)
    for k in range(9):
        shapes.tube(bm, [(x0 + 0.5, -deep * 0.5, z + 0.6 - k * 0.28), (x0 + 0.92, -deep * 0.5, z + 0.6 - k * 0.28)], 0.01, 5)


# --------------------------------------------------------------- the buildings
WALL_X = 11.0


@dataclass
class Front:
    """One building along the plaza."""

    start: float  # where it begins along the street, and how wide it is
    wide: float
    floors: int  # above the shops
    seed: float  # its brick: see masonry()
    shops: tuple = ()  # (from, to, Shop) along the wall, as seen from the street
    door: float | None = None  # where the door upstairs is
    paint: str = "front_black"  # the color of that door
    windows: int = 4
    size: tuple = (1.08, 1.78)
    top: str = "flat"
    panes: tuple = (2, 1)
    sash: str = "sash_dark"
    plaster: float = 0.0
    corners: bool = False
    set_back: float = 0.0
    pipe: float | None = None
    escape: float | None = None
    bays: tuple = ()  # where a warehouse's columns of loading doors stand
    painted: tuple = ()  # (text, font, x, z, size) on the brick

    @property
    def tall(self):
        return GROUND_FLOOR + self.floors * FLOOR + 1.0


CIGARS = Shop("CIGARS & NEWS", "front_green", "tins", 0.5, 1.25, pane="TOBACCO")
LOANS = Shop("LOANS", "front_black", "boxes", 0.85, 0.9, letters="letter", pane="WATCHES  JEWELRY", awning="canvas_red")
CAFE = Shop("Night Owl Cafe", "front_red", "loaves", 0.12, 1.6, "Pacifico", "letter", riser="tile", pane="COFFEE  5¢", awning="canvas_red")
HATS = Shop("HATTER", "front_blue", "hats", 0.5, 1.1, pane="FELTS & STRAWS", awning="canvas_blue")
GROCER = Shop("GROCER", "front_green", "tins", 0.9, 1.2, letters="letter", riser="tile", pane="FRESH DAILY", awning="canvas_green")
BAR = Shop("BAR & GRILL", "front_red", "bottles", 0.5, 1.0, pane="COLD BEER")
BOOKS = Shop("BOOKS", "front_blue", "books", 0.15, 1.05, pane="BOUGHT & SOLD")
DRUGS = Shop("DRUGS", "front_cream", "bottles", 0.5, 1.4, letters="gold", riser="tile", pane="PRESCRIPTIONS", awning="canvas_blue")
BAKER = Shop("Bakery", "front_cream", "loaves", 0.85, 1.3, "Pacifico", "gold", pane="HOT ROLLS")
TAILOR = Shop("TAILOR", "front_black", "boxes", 0.5, 0.0)
SHUT = Shop("HARDWARE", "front_green", shutter=True, glow=0.0, letters="letter")
CLOSED = Shop("PRINTING", "front_black", shutter=True, glow=0.0, letters="letter")
STORES = Shop("SHIP STORES", "front_blue", "boxes", 0.5, 0.8, letters="letter")

# What is painted high on the walls that stand over their neighbors.
ADVERTISEMENTS = (
    (("Halloran's", "Pacifico", 1.15), ("LAUNDRY SOAP", "Teko", 0.95)),
    (("ROOMS", "Teko", 1.5), ("BY THE WEEK", "Teko", 0.85)),
    (("Red Anchor", "Pacifico", 1.05), ("COAL & ICE", "Teko", 1.05)),
)

# The rows, from the near end to past the quay. A gap is a lane.
LEFT = (
    Front(-11.0, 7.0, 3, 0.55, ((0.3, 5.4, TAILOR),), 6.2, windows=3, top="arch"),
    Front(-4.0, 6.6, 4, 0.9, ((0.2, 4.7, BOOKS),), 5.6, "front_blue", windows=3, top="hood", panes=(1, 1), sash="sash_cream", plaster=1.0, set_back=0.3),
    Front(2.6, 9.4, 3, 0.12, ((0.3, 4.6, CIGARS), (6.0, 9.2, LOANS)), 5.3, "front_green", windows=4, corners=True, escape=0.9, pipe=0.12),
    Front(16.0, 8.4, 2, 0.33, ((1.9, 8.2, GROCER),), 0.95, windows=4, top="arch", panes=(3, 2), size=(1.2, 1.8), pipe=8.28),
    Front(24.4, 7.4, 3, 0.7, ((0.2, 5.2, SHUT),), 6.3, windows=3, escape=0.3, panes=(1, 1)),
    Front(31.8, 6.0, 2, 0.95, ((0.3, 5.7, DRUGS),), windows=3, top="hood", sash="sash_cream", plaster=1.0, set_back=0.3),
    Front(37.8, 9.2, 3, 0.45, windows=4, top="arch", panes=(3, 2), size=(1.3, 1.8)),
)
RIGHT = (
    Front(-11.0, 6.6, 3, 0.2, ((0.3, 5.0, CLOSED),), 5.9, windows=3),
    Front(-4.4, 6.8, 2, 0.62, ((1.8, 6.6, BAKER),), 0.95, "front_red", windows=3, top="arch", panes=(3, 2)),
    Front(2.4, 7.0, 3, 0.05, ((0.2, 6.8, BAR),), windows=3, top="hood", corners=True, size=(1.2, 1.85), panes=(1, 1), sash="sash_green", pipe=6.88),
    Front(9.4, 5.6, 4, 0.82, ((0.2, 4.0, HATS),), 4.85, "front_green", windows=2, size=(1.3, 1.8), plaster=1.0, escape=0.3),
    Front(19.0, 7.6, 2, 0.38, ((0.2, 7.4, CAFE),), windows=4, top="flat", sash="sash_cream", set_back=0.3, pipe=7.5),
    Front(26.6, 7.2, 3, 0.15, ((1.9, 7.0, STORES),), 1.0, "front_blue", windows=3, top="arch"),
    Front(33.8, 6.4, 2, 0.75, windows=3, top="flat", panes=(3, 2), size=(1.3, 1.9)),
    Front(40.2, 6.8, 3, 0.5, windows=3, top="hood"),
)


# The doors under the marquee: see theatre.py.
PALACE = Shop("PALACE", "front_red", "seats", 0.5, 1.7)
RECORDS = Shop("RECORDS", "front_blue", "books", 0.85, 1.0, pane="NEEDLES")
AUTOMAT = Shop("Automat", "front_cream", "loaves", 0.5, 1.5, "Pacifico", "gold", riser="tile", pane="OPEN ALL NIGHT")
BARBER = Shop("BARBER", "front_red", "bottles", 0.15, 1.1, letters="letter", pane="SHAVE 15¢")
# The row that closes the near end. It starts at the right side's corner.
NEAR = (
    Front(0.0, 7.8, 3, 0.28, ((1.2, 6.0, RECORDS),), 7.0, windows=3, corners=True),
    Front(7.8, 8.4, 4, 0.66, ((0.3, 8.1, AUTOMAT),), windows=4, top="hood", panes=(1, 1), sash="sash_cream", plaster=1.0, size=(1.1, 1.9)),
    Front(16.2, 7.8, 3, 0.08, ((1.9, 6.9, BARBER),), 1.0, "front_green", windows=3, top="arch", panes=(3, 2), size=(1.25, 1.8), pipe=0.14),
)


def stand(x, y, turn):
    """Stands a wall's foot at (x, y). It faces the near end, turned by so many degrees."""
    return Matrix.Translation((x, y, M.WALK_TOP)) @ Matrix.Rotation(math.radians(turn), 4, "Z")


def clear(at):
    """Whether a window can go here: the railway runs into the walls at its own height."""
    x, y, z = at
    return not (abs(x) < WALL_X + 1 and 27.4 < y < 32.6 and 6.0 < z < 12.4)


def chimney(w, x, y, wide, deep, tall):
    """A brick stack that stands on the roof, with a stone cap and its pots."""
    bm = w.part("masonry")
    layer = bm.loops.layers.uv["Wall"]
    x0, x1, y0, y1, z0, z1 = x - wide / 2, x + wide / 2, y - deep / 2, y + deep / 2, w.tall - 0.3, w.tall + tall
    around = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    run = 0.0
    for (ax, ay), (bx, by) in zip(around, around[1:] + around[:1]):
        face = quad(bm, ((ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)))
        far = run + math.hypot(bx - ax, by - ay)
        for corner, along in zip(face.loops, (run, far, far, run)):
            corner[layer].uv = (along, corner.vert.co.z)
        run = far
    shapes.block(w.part("stone"), (x, y, z1 + 0.06), (wide + 0.16, deep + 0.16, 0.14), 0.02, segments=1)
    pots = max(1, round(wide / 0.42))
    for k in range(pots):
        at = Matrix.Translation((x0 + (k + 0.5) * wide / pots, y, z1 + 0.12))
        high = w.rnd.uniform(0.34, 0.6)
        shapes.lathe(w.part("zinc"), [(0.13, 0.0), (0.12, 0.05), (0.095, high - 0.08), (0.12, high - 0.05), (0.12, high), (0.085, high), (0.08, 0.05)], at, 12)


def water_tank(w, x, y, legs):
    """A timber tank on iron legs, hooped, under a cone of sheet metal."""
    iron, foot, radius, tall = w.part("iron"), w.tall - 0.2, 1.15, 2.3
    top = w.tall + legs
    corners = [(x + sx * 0.78, y + sy * 0.78) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        bar(iron, (ax, ay, foot), (ax, ay, top), 0.13, 0.13, 0.01)
        shapes.tube(iron, [(ax, ay, w.tall + 0.25), (bx, by, top - 0.15)], 0.018, 5)
        shapes.tube(iron, [(bx, by, w.tall + 0.25), (ax, ay, top - 0.15)], 0.018, 5)
        shapes.tube(iron, [(ax, ay, top - 0.06), (bx, by, top - 0.06)], 0.06, 6)
    staves = 26
    for k in range(staves):
        turn = Matrix.Translation((x, y, top)) @ Matrix.Rotation(math.tau * k / staves, 4, "Z")
        wide = math.tau * radius / staves - 0.012
        shapes.block(w.part("timber"), (0, -radius, tall / 2), (wide, 0.06, tall + w.rnd.uniform(-0.03, 0.03)), 0.01, turn, segments=1)
    shapes.lathe(w.part("timber"), [(0.0, 0.05), (radius - 0.02, 0.05), (radius - 0.02, tall - 0.05)], Matrix.Translation((x, y, top)), 26)
    for z in (0.12, 0.38, 0.7, 1.1, 1.6, 2.15):
        shapes.lathe(iron, [(radius + 0.02, z - 0.02), (radius + 0.05, z - 0.02), (radius + 0.05, z + 0.02), (radius + 0.02, z + 0.02)], Matrix.Translation((x, y, top)), 26)
    shapes.lathe(w.part("zinc"), [(radius + 0.16, tall - 0.04), (radius + 0.18, tall), (0.12, tall + 0.85), (0.1, tall + 0.98), (0.0, tall + 1.0)], Matrix.Translation((x, y, top)), 26)
    shapes.tube(iron, [(x, y, top + 0.05), (x, y, foot)], 0.07, 8)


def roofline(w):
    """What stands on a roof seen from across the water: a coping, chimneys, and at
    times a water tank or a vent. All of it stands back from the edge."""
    rnd = w.rnd
    sweep(w.part("stone"), [(0, 0.12), (0.06, 0.1), (0.07, 0.08), (0.07, 0.02), (0.05, 0.0), (0, 0.0)], (0, 0, w.tall - 0.05), (w.wide, 0, w.tall - 0.05))
    tank = w.wide > 7 and rnd.random() < 0.4
    if tank:
        water_tank(w, w.wide * rnd.uniform(0.35, 0.65), 2.6, rnd.uniform(1.5, 2.6))
    chimney(w, rnd.choice((0.8, w.wide - 0.8)), 0.9, rnd.choice((0.86, 1.3)), 0.5, rnd.uniform(0.9, 1.9))
    if not tank:
        x = w.wide * rnd.uniform(0.3, 0.7)
        shapes.lathe(w.part("zinc"), [(0.13, -0.3), (0.13, 0.7), (0.17, 0.72), (0.17, 0.78), (0.1, 0.8), (0.1, 0.9), (0.34, 0.92), (0.33, 0.96), (0.05, 1.12), (0.0, 1.13)], Matrix.Translation((x, 1.3, w.tall)), 14)


def put_up(name, at, front, mats, bake, text_mesh, sharp=1.0, near=True, roof=False):
    """Builds one building's front, and its `roof` where that shows. Returns the lights its shops throw into the street."""
    w = Wall(name, at, front.wide, front.tall, mats, bake, front.seed, plaster=front.plaster, sharp=sharp)
    for a, b, shop in front.shops:
        shopfront(w, a, b, shop, text_mesh)
    if front.door is not None:
        entrance(w, front.door, front.paint)
    wide, tall = front.size
    step = front.wide / front.windows
    # Without shops, the ground floor has windows like the rest.
    levels = [GROUND_FLOOR + f * FLOOR + 0.78 for f in range(front.floors)] + ([] if front.shops else [1.0])
    for z in levels:
        for k in range(front.windows):
            x = (k + 0.5) * step
            if any(abs(x - bay) < 0.9 + wide / 2 for bay in front.bays) or not clear(at @ Vector((x, 0, z + tall / 2))):
                continue
            # Most of the city across the water has gone to bed.
            glow = None if near else w.rnd.uniform(0.7, 1.5) * (w.rnd.random() < 0.3)
            beyond = 0.03 if any(abs(x - bay) < 2.8 for bay in front.bays) else 0.42
            window(w, x, z, wide, tall, top=front.top, panes=front.panes if near else (1, 1), material=front.sash, glow=glow, near=near, beyond=beyond)
    for x in front.bays:
        loading_bay(w, x, front.floors)
    for words in front.painted:
        w.advertise(*words, text_mesh)
    ledge(w, GROUND_FLOOR)
    ledge(w, front.tall - 0.95, "cornice" if near else "course")
    if roof:
        roofline(w)
    if front.corners:
        quoins(w, front.tall - 0.95)
    if front.pipe is not None:
        downpipe(w, front.pipe, front.tall - 0.9)
    if front.escape is not None:
        fire_escape(w, front.escape, front.floors)
    w.skin()
    w.finish()
    return w.lights


def blank(name, at, wide, front, mats, bake, sharp, from_street):
    """A side wall on a lane: bare brick with a few windows, a lamp, and nothing to
    sell. Its windows keep clear of the rooms behind the building's front. Returns its lights."""
    w = Wall(name, at, wide, front.tall, mats, bake, front.seed, plaster=front.plaster, sharp=sharp)
    for f in range(front.floors):
        for x in (4.0, 6.0, 8.0):
            if w.rnd.random() < 0.8:
                window(w, x if from_street else wide - x, GROUND_FLOOR + f * FLOOR + 0.78, 1.0, 1.6, near=False)
    sweep(w.part("stone"), [(0, 0.3), (0.1, 0.28), (0.12, 0.26), (0.12, 0.1), (0.08, 0.08), (0.06, 0.0), (0, 0.0)], (0, 0, front.tall - 0.3), (wide, 0, front.tall - 0.3))
    downpipe(w, 0.4 if from_street else wide - 0.4, front.tall - 0.3)
    sign_lamp(w, 5.0 if from_street else wide - 5.0, 3.3, 90, 0.0)
    w.skin()
    w.finish()
    return w.lights


def face_at(side, y):
    """How far from the street's middle the wall on one side stands at y."""
    for front in LEFT if side < 0 else RIGHT:
        if front.start <= y < front.start + front.wide:
            return WALL_X + front.set_back
    return WALL_X


def row(side, mats, text_mesh):
    """One side of the plaza."""
    bake, fronts = ("Left", LEFT) if side < 0 else ("Right", RIGHT)
    lights = []
    for k, front in enumerate(fronts):
        x = side * face_at(side, front.start)
        end = front.start + front.wide
        # What stands past the quay is seen from farther off, and at a slant.
        sharp = min(1.0, max(0.45, 1.25 - 0.02 * abs((front.start + end) / 2 - 14)))
        lights += put_up(f"{bake}{k}", stand(x, front.start if side < 0 else end, -90 * side), front, mats, bake, text_mesh, sharp)
        for y, turn in ((front.start, 0), (end, 180)):
            beside = next((f for f in fronts if abs((f.start + f.wide if turn == 0 else f.start) - y) < 0.01), None)
            if -10 < y < 46:
                lights += flank(f"{bake}{k}{'Near' if turn == 0 else 'Far'}", side, x, y, turn, front, beside, mats, bake, k, text_mesh)
    return lights


def flank(name, side, x, y, turn, front, beside, mats, bake, k, text_mesh):
    """A building's side: all of it beside a lane, or else what stands clear of its neighbor."""
    deep = 9.0
    # A wall that faces the near end runs toward +x, and one that faces the quay runs back.
    from_street = (side > 0) == (turn == 0)
    at = stand(x if from_street else x + side * deep, y, turn)
    if beside is None:
        return blank(name, at, deep, front, mats, bake, 0.6, from_street)
    low = min(front.tall, beside.tall)
    w = Wall(name, at, deep, front.tall, mats, bake, front.seed, plaster=front.plaster, sharp=0.5)
    if front.tall - low > 0.3:
        w.skin(low=low - 0.1)
    if front.tall - low > 3.0 and not front.plaster:
        middle = 3.6 if from_street else deep - 3.6
        for (text, font, size), up in zip(ADVERTISEMENTS[k % len(ADVERTISEMENTS)], (2.0, 0.75)):
            w.advertise(text, font, middle, low + up, size, text_mesh)
    if front.set_back < beside.set_back:
        # The strip that stands forward of its neighbor.
        w.holes.append((0.31, deep, 0.0, low) if from_street else (0.0, deep - 0.31, 0.0, low))
        w.tall = low
        w.skin()
    w.finish()
    return []


def buildings(mats, text_mesh):
    """Everything that walls the plaza in. Returns the shops' lights: for each, a place,
    a turn, a width and height, or 0 for a bare bulb, and a power."""
    lights = row(-1, mats, text_mesh) + row(1, mats, text_mesh)
    for k, front in enumerate(NEAR):
        lights += put_up(f"Near{k}", stand(12.0 - front.start, -9.0, 180), front, mats, "Back", text_mesh)
    # The middle one's sides show above its neighbors.
    middle, low = NEAR[1], NEAR[0].tall
    for at in (stand(12.0 - middle.start, -18.0, 90), stand(12.0 - middle.start - middle.wide, -9.0, -90)):
        w = Wall("NearSide", at, 9.0, middle.tall, mats, "Back", middle.seed, plaster=middle.plaster, sharp=0.4)
        w.skin(low=low - 0.1)
        w.finish()
    for side, start, seed in ((-1, 10.0, 0.42), (1, 13.0, 0.88)):
        # The walls that close the lanes.
        front = Front(start, 8.0, 3, seed, ((2.3, 5.7, PALACE),), windows=2) if side < 0 else Front(start, 8.0, 3, seed, windows=3)
        lights += put_up(f"LaneEnd{side}", stand(side * 21.0, start if side < 0 else start + 8.0, -90 * side), front, mats, "Left" if side < 0 else "Right", text_mesh, 0.5, near=False)
    return lights


INN = Shop("THE MARINER", "front_red", "bottles", 0.5, 1.5, letters="gold", pane="ALES & STOUT")
CHANDLER = Shop("ROPE & TAR", "front_blue", "boxes", 0.85, 0.7, letters="letter", pane="OILSKINS")
# What faces the quay from across the canal, from left to right.
WHARF = (
    Front(0, 8.8, 4, 0.31, windows=4, top="arch", size=(1.2, 1.9), bays=(4.4,), painted=(("HARKER & SONS", "Teko", 4.4, GROUND_FLOOR + 2 * FLOOR + 0.12, 1.05),), pipe=0.15),
    Front(0, 7.4, 2, 0.87, ((0.4, 5.6, INN),), 6.5, windows=3, top="hood", sash="sash_cream", plaster=1.0),
    Front(0, 9.6, 3, 0.52, windows=5, escape=5.6, painted=(("ROOMS", "Teko", 2.9, GROUND_FLOOR + FLOOR + 0.12, 1.1),), pipe=9.45),
    Front(0, 12.4, 3, 0.07, windows=6, top="arch", size=(1.3, 1.9), bays=(3.1, 9.3), painted=(("COLD STORAGE", "Teko", 6.2, GROUND_FLOOR + 2 * FLOOR + 0.12, 1.25), ("Red Anchor", "Pacifico", 6.2, GROUND_FLOOR + FLOOR + 0.12, 0.9))),
    Front(0, 6.6, 2, 0.93, ((0.3, 4.6, CHANDLER),), 5.6, "front_blue", windows=3, sash="sash_cream", plaster=1.0, pipe=6.45),
    Front(0, 8.0, 4, 0.7, windows=4, escape=0.4, size=(1.1, 1.8)),
)


def far_bank(y, mats, text_mesh):
    """The wharf across the canal: warehouses, an inn, and walk-ups, seen no closer than from
    the quay. Returns the lights its shops throw across the wharf."""
    rnd = random.Random(77)
    lights = []

    def some(x, end):
        """Plainer fronts, for what the plaza hides or shows from far off."""
        while x < end:
            windows = rnd.choice((3, 4, 5))
            front = Front(0, windows * rnd.uniform(2.1, 2.5), rnd.choice((1, 2, 2, 3, 3, 4)), rnd.random(), windows=windows, top=rnd.choice(("flat", "arch", "flat")), size=rnd.choice(((1.08, 1.78), (1.3, 1.9))), plaster=float(rnd.random() < 0.25), sash=rnd.choice(("sash_dark", "sash_cream")))
            yield front
            x += front.wide

    row = [*some(-58.0, -24.0), *WHARF, *some(28.0, 58.0)]
    x = -24.0 - sum(front.wide for front in row[: row.index(WHARF[0])])
    for k, front in enumerate(row):
        lights += put_up(f"Bank{k}", stand(x, y, 0), front, mats, "Bank", text_mesh, near=False, roof=True)
        # Its sides, which show where it stands above its neighbors.
        for at in (stand(x, y + 6.0, -90), stand(x + front.wide, y, 90)):
            w = Wall(f"BankSide{k}", at, 6.0, front.tall, mats, "Bank", front.seed, plaster=front.plaster, sharp=0.4)
            w.skin(low=GROUND_FLOOR + FLOOR)
            w.finish()
        x += front.wide
    return lights
