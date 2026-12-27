"""Builds the Junction scene for the Call of Duty gumball menu.

`mise run art:build noir-street` runs this and saves the scene for the shared
pipeline in art/pipeline/, which bakes and exports it.

The view stands in a doorway looking across a wet cobbled plaza at a gumball
machine beside a tall concrete pillar. Around it: shops and flats, a fruit cart,
a parked truck, a playhouse at the end of a lane, an elevated railway with a stopped
train, a canal with a barge at its wharf, a skyline under a burning sky, and a giant
worm hanging out of the clouds. All of it is modeled here from code. Each thing has a module of its own, and this one places them.

Blender is Z-up; the glTF export turns it Y-up, so Blender +Y (away from the
camera) becomes three.js -Z. The machine stands at the origin and matches the
dimensions gumball-scene.ts expects.

Every mesh carries a "bake" tag:
- An atlas named in scene.json: baked, exported.
- Machine_Live, Emissive: exported with live materials.
- Backdrop: the skyline, rendered into the sky panorama. Only what is too far
  off to shift as the camera crosses the plaza belongs here.
- RenderOnly: seen in reflections and renders, never exported.
- LiveOnly: the windows' glass, exported but left out of the bake and the panoramas.
"""

import json
import math
import os
import random

import bpy  # noqa: I001  (bpy must load before bmesh and mathutils)
import barge
import bmesh
import booth
import cart
import facades
import furniture
import ground
import gumball_machine
import handbills
import litter
import materials as M
import overhead
import pillar as concrete_pillar
import prop_materials
import props
import quay
import railway
import sculpt
import shapes
import theatre
import train
import truck
import worm
from mathutils import Matrix, Vector
from nodes import rgba
from workspace import Workspace

FONTS = os.path.join(os.path.dirname(__file__), "fonts")
TOP = M.WALK_TOP
BANK_Y = 62.0  # where the far bank begins
PILLAR = (-1.18, 0.78, 1.3)  # center x, center y, width

# Page signs: id, text, font, neon color, side, y, z, size, vertical. The home and story
# signs' colors match GUM_COLORS in gumball-scene.ts; the others are scenery.
SIGNS = [
    ("about", "About", "Pacifico", "#3fd8c8", 1, 10.5, 4.6, 0.9, False),
    ("projects", "Projects", "Pacifico", "#ff4f9a", 1, 21.0, 6.4, 1.1, False),
    ("home", "HOME", "Teko", "#efe2c8", -1, 8.2, 6.0, 0.95, True),
    ("story", "OPEN", "Teko", "#e04a3f", 1, 6.4, 2.6, 0.55, False),
]


# ---------------------------------------------------------------- mesh utils
def link(obj, collection=None):
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def mesh_object(name, bm, material=None, bake=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    if material is not None:
        me.materials.append(material)
    if bake is not None:
        obj["bake"] = bake
    return link(obj)


def box(bm, center, size, drop=()):
    """Adds an axis-aligned box. drop names faces to leave out: -x +x -y +y -z +z."""
    cx, cy, cz = center
    sx, sy, sz = (s / 2 for s in size)
    v = [bm.verts.new((cx + x * sx, cy + y * sy, cz + z * sz)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]

    def idx(x, y, z):
        return v[(x > 0) * 4 + (y > 0) * 2 + (z > 0)]

    faces = {
        "-x": [idx(-1, -1, -1), idx(-1, -1, 1), idx(-1, 1, 1), idx(-1, 1, -1)],
        "+x": [idx(1, -1, -1), idx(1, 1, -1), idx(1, 1, 1), idx(1, -1, 1)],
        "-y": [idx(-1, -1, -1), idx(1, -1, -1), idx(1, -1, 1), idx(-1, -1, 1)],
        "+y": [idx(-1, 1, -1), idx(-1, 1, 1), idx(1, 1, 1), idx(1, 1, -1)],
        "-z": [idx(-1, -1, -1), idx(-1, 1, -1), idx(1, 1, -1), idx(1, -1, -1)],
        "+z": [idx(-1, -1, 1), idx(1, -1, 1), idx(1, 1, 1), idx(-1, 1, 1)],
    }
    return [bm.faces.new(f) for key, f in faces.items() if key not in drop]


def lathe(bm, profile, segments=48, center=(0, 0, 0), close_top=True, close_bottom=True):
    """Revolves (radius, z) points about the z axis."""
    cx, cy, cz = center
    rings = []
    for r, z in profile:
        rings.append([bm.verts.new((cx + r * math.cos(2 * math.pi * s / segments), cy + r * math.sin(2 * math.pi * s / segments), cz + z)) for s in range(segments)])
    for i in range(len(rings) - 1):
        for s in range(segments):
            n = (s + 1) % segments
            bm.faces.new([rings[i][s], rings[i][n], rings[i + 1][n], rings[i + 1][s]])
    if close_bottom and profile[0][0] > 1e-4:
        bm.faces.new(list(reversed(rings[0])))
    if close_top and profile[-1][0] > 1e-4:
        bm.faces.new(rings[-1])


def sphere(bm, center, radius, segments=10, rings=7):
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius, matrix=Matrix.Translation(center))


def to_mesh(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target="MESH")
    return bpy.context.view_layer.objects.active


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = name
    return obj


def shade_smooth(obj, angle=35):
    for poly in obj.data.polygons:
        poly.use_smooth = True
    obj.data.set_sharp_from_angle(angle=math.radians(angle))


def set_seed(obj, value):
    attr = obj.data.attributes.get("bseed") or obj.data.attributes.new("bseed", "FLOAT", "FACE")
    for i in range(len(attr.data)):
        attr.data[i].value = value


def text_mesh(text, font, size, extrude=0.0, bevel=0.0, fill=True, align="CENTER", fine=True, spacing=1.0):
    """Lettering as a mesh lying in the XZ plane, facing -Y, centered on the origin."""
    fnt = bpy.data.fonts.load(os.path.join(FONTS, "Pacifico.ttf" if font == "Pacifico" else "Teko-SemiBold.ttf"), check_existing=True)
    cu = bpy.data.curves.new(f"Text_{text}", "FONT")
    cu.body = text
    cu.font = fnt
    cu.size = size
    cu.space_character = spacing
    cu.align_x = align
    cu.align_y = "CENTER"
    cu.extrude = extrude
    cu.bevel_depth = bevel
    cu.bevel_resolution = 2 if fine else 0
    cu.resolution_u = 6 if fine else 3
    if not fill:
        cu.fill_mode = "NONE"
    obj = link(bpy.data.objects.new(cu.name, cu))
    obj.rotation_euler = (math.pi / 2, 0, 0)
    return to_mesh(obj)


# --------------------------------------------------------------- the plaza
def walls():
    """The plaza's buildings, the far bank's, and the light their shops throw on the street."""
    mats = facades.make_materials()
    lights = facades.buildings(mats, text_mesh) + facades.far_bank(BANK_Y + 6, mats, text_mesh)
    for i, (at, turn, wide, tall, power) in enumerate(lights):
        light = bpy.data.lights.new(f"Shop{i}", "AREA" if wide else "POINT")
        if wide:
            light.shape, light.size, light.size_y = "RECTANGLE", wide, tall
        else:
            light.shadow_soft_size = 0.04
        light.energy = power
        light.color = rgba("#ffb066")[:3]
        lo = link(bpy.data.objects.new(light.name, light))
        lo.location = at
        lo.rotation_euler = (math.radians(75), 0, turn)
        # The panorama shows the shop, not the light that stands in for it.
        lo.visible_camera = lo.visible_glossy = False


def backdrop(mats):
    """The city past the far bank: towers on a wide arc, which are rendered into the sky panorama."""
    rnd = random.Random(77)
    # Towers: stacked, stepped blocks on an arc from 80 m to 220 m. Their tops stay
    # low in the view (6 to 15 degrees up) so the sky stays open above them.
    for i in range(38):
        angle = math.radians(rnd.uniform(-70, 70))
        dist = rnd.uniform(80, 220)
        cx, cy = math.sin(angle) * dist, math.cos(angle) * dist
        w = rnd.uniform(12, 26)
        d = rnd.uniform(12, 24)
        h = dist * math.tan(math.radians(rnd.uniform(6, 13) if abs(angle) < math.radians(30) else rnd.uniform(8, 16)))
        bm = bmesh.new()
        z = 0.0
        tiers = rnd.choice((1, 2, 3, 3))
        for t in range(tiers):
            th = h * (0.7 if t == 0 else 0.15)
            box(bm, (cx, cy, z + th / 2), (w, d, th), drop=("-z",))
            z += th
            w *= 0.72
            d *= 0.72
        if rnd.random() < 0.35:
            # A spire on the top tier.
            lathe(bm, [(w * 0.18, 0), (w * 0.1, h * 0.1), (0.0, h * 0.22)], segments=8, center=(cx, cy, z))
        obj = mesh_object(f"Tower{i}", bm, mats["tower"], "Backdrop")
        set_seed(obj, rnd.random())


# ------------------------------------------------------------------ the pillar
def pillar(mats):
    """The concrete pillar beside the machine, and the lamp it carries out over it."""
    px, py, w = PILLAR
    paper = handbills.paper(text_mesh, Workspace("noir-street").out / "handbills.png")
    concrete_pillar.pillar((px, py), w, shapes.finished, mats["iron"], paper)
    wall = Vector((px + 0.32, py - w / 2, 3.1))
    lamp_at = Vector((px + 0.45, py - w / 2 - 0.85, 3.55))
    bm = bmesh.new()
    # A cast plate, and a pipe that swans up and over to the hood.
    box(bm, (wall.x, wall.y - 0.012, 3.1), (0.17, 0.03, 0.34))
    box(bm, (wall.x, wall.y - 0.035, 3.1), (0.1, 0.03, 0.22))
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.007, segments=2, affect="EDGES")
    out = lamp_at - wall
    neck = []
    for i in range(33):
        t = i / 32
        rise = math.sin(min(t / 0.72, 1.0) * math.pi / 2)
        drop = max(0.0, (t - 0.72) / 0.28)
        neck.append((wall.x + out.x * t, wall.y - 0.03 + (out.y + 0.03) * (t**0.8), 3.12 + 0.68 * rise - 0.13 * drop * drop))
    shapes.tube(bm, neck, 0.019, 14)
    for dz in (-0.13, 0.13):
        lathe(bm, [(0.0, 0.0), (0.016, 0.0), (0.014, 0.01), (0.0, 0.012)], segments=8, center=(wall.x + 0.055, wall.y - 0.034, 3.1 + dz))
        lathe(bm, [(0.0, 0.0), (0.016, 0.0), (0.014, 0.01), (0.0, 0.012)], segments=8, center=(wall.x - 0.055, wall.y - 0.034, 3.1 + dz))
    # The hood: a spun shade with a rolled lip under a collar.
    shade = [(0.0, 0.17), (0.034, 0.168), (0.045, 0.15), (0.045, 0.1), (0.056, 0.092), (0.072, 0.084), (0.13, 0.056), (0.2, 0.008), (0.26, -0.058), (0.292, -0.108), (0.302, -0.114), (0.302, -0.126), (0.29, -0.128), (0.27, -0.09), (0.19, -0.012), (0.1, 0.03), (0.0, 0.04)]
    lathe(bm, shade, segments=56, center=lamp_at)
    lamp = shapes.finished("PillarLamp", bm, mats["iron"])
    lamp["bake"] = "Pillar"
    sculpt.unfold(lamp)
    sculpt.fit(lamp, (0.865, 0.34), (0.996, 0.6))
    glass = bmesh.new()
    lathe(glass, [(0.0, -0.06), (0.1, -0.06), (0.125, -0.1), (0.13, -0.16), (0.12, -0.23), (0.09, -0.29), (0.045, -0.325), (0.0, -0.335)], segments=32, center=lamp_at)
    g = mesh_object("LampGlassPillar", glass, mats["lampglass"], "Emissive")
    shade_smooth(g, 80)
    g.visible_shadow = False  # or it would keep in the light of the lamp inside it
    light = bpy.data.lights.new("PillarLight", "POINT")
    light.energy = 110
    light.color = rgba("#ffc98a")[:3]
    light.shadow_soft_size = 0.12
    lo = link(bpy.data.objects.new("PillarLight", light))
    lo.location = (lamp_at.x, lamp_at.y, lamp_at.z - 0.25)
    lamps.append(tuple(lo.location))


# ---------------------------------------------------------------- props
def street_things(mats):
    """The lamp posts, the truck, the fruit cart, the phone booth, and what stands along the shops."""
    look = prop_materials.palette(props.Lettering(), mats["lampglass"])
    for k, (x, y) in enumerate(((-6.2, 4.2), (6.6, 8.6), (-7.0, 18.5), (7.2, 24.0), (-2.6, 35.5))):
        furniture.lamp_post(x, y, look, k)
        lamps.append((x, y, 4.55))
    cart.cart((-4.4, 3.4, 0.0), math.radians(18), look)
    truck.truck((4.7, 4.6, 0.0), math.radians(-28), look)
    booth.booth((-9.0, 9.4, TOP), math.radians(90), look)
    furniture.sandwich_board((8.6, 6.6, TOP), math.radians(20), look)
    furniture.stall(look)
    furniture.bins(look)


def debris():
    """Litter on the street, away from the machine and the pillar."""

    def clear(x, y):
        by_pillar = abs(x - PILLAR[0]) < 1.4 and abs(y - PILLAR[1]) < 1.4
        return not (by_pillar or (abs(x) < 2.2 and -3.0 < y < 3.0))

    litter.litter(clear, TOP, ground.CURB)


def neon_sign(spec, mats):
    """A page's sign: neon tube lettering on a dark board, hung out from a wall."""
    page, text, font, color, side, y, z, size, vertical = spec
    x_face = facades.face_at(side, y)
    letters = list(text) if vertical else [text]
    tubes = []
    max_w = 0.0
    step = size * 0.92
    for i, chunk in enumerate(letters):
        obj = text_mesh(chunk, font, size, bevel=0.014 if font == "Teko" else 0.012, fill=False)
        max_w = max(max_w, obj.dimensions.x)
        tubes.append(obj)
    height_text = (len(letters) - 1) * step + max(t.dimensions.y for t in tubes)
    width = max_w + 0.35
    height = (height_text if vertical else tubes[0].dimensions.y) + 0.3
    cx = side * (x_face - 0.25 - width / 2)
    stack_top = z + (height_text / 2 - size * 0.5 if vertical else 0)
    for i, obj in enumerate(tubes):
        obj.location = (cx, y - 0.09, stack_top - i * step)
    tube = join(tubes, f"Neon_{page}")
    tube.data.materials.clear()
    tube.data.materials.append(mats[f"neon_{page}"])
    tube["bake"] = "Emissive"
    tube["page"] = page
    bpy.context.view_layer.update()
    overhead.sign_box(page, cx, y, z, width, height, side, x_face, "Left" if side < 0 else "Right", tube)
    light = bpy.data.lights.new(f"NeonLight_{page}", "AREA")
    light.shape = "RECTANGLE"
    light.size = width * 0.9
    light.size_y = height * 0.8
    light.energy = 160 * width * height
    light.color = rgba(color)[:3]
    lo = link(bpy.data.objects.new(light.name, light))
    lo.location = (cx, y - 0.2, z)
    lo.rotation_euler = (-math.pi / 2, 0, 0)
    signs.append((page, cx, y, z, width, height, color))


# ------------------------------------------------------------ gumball machine
def machine(mats):
    gums = gumball_machine.machine(text_mesh, mats["machine_eyes"], mats["glass"])
    # The web scene makes its own gumballs; these light and shade the machine.
    bm = [bmesh.new(), bmesh.new()]
    for i, at in enumerate(gums):
        sphere(bm[i % 2], at, gumball_machine.GUM_RADIUS, 16, 10)
    for i, half in enumerate(bm):
        shade_smooth(mesh_object(f"RenderGum{i}", half, mats[f"gum{i}"], "RenderOnly"), 80)


def make_materials():
    mats = {
        "tower": M.tower(),
        "iron": M.simple("Iron", "#0e0d0f", 0.45, 0.6),
        "lampglass": M.simple("LampGlass", "#ffe6b8", 0.2, 0.0, "#ffd49a", 18.0),
        "machine_eyes": M.neon("MachineEyes", "#c46aff", 30.0),
    }
    mat = mats["glass"] = M.simple("Glass", "#e6f2ff", 0.02)
    mat.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 1.0
    for i, c in enumerate(["#efe2c8", "#e04a3f"]):
        mats[f"gum{i}"] = M.simple(f"Gum{i}", c, 0.3)
    for page, _, _, color, *_ in SIGNS:
        mats[f"neon_{page}"] = M.neon(f"Neon_{page}", color, 14.0)
    return mats


# ----------------------------------------------------------------- assemble
lamps = []
signs = []
meta = {}


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    M.world(0.85)
    mats = make_materials()

    pillar(mats)
    ground.ground()
    quay.quay(mats["lampglass"])
    barge.barge(text_mesh, mats["lampglass"])
    walls()
    backdrop(mats)
    _, meta["worm_tip"] = worm.worm()
    railway.viaduct()
    train.train(text_mesh)
    street_things(mats)
    for spec in SIGNS:
        neon_sign(spec, mats)
    overhead.arch_gate(text_mesh)
    theatre.theatre(text_mesh)
    debris()
    overhead.pennants()
    overhead.wires()
    machine(mats)

    # A warm key on the machine and the pillar's face, like a shop window behind the camera.
    key = bpy.data.lights.new("MachineKey", "AREA")
    key.size = 1.6
    key.energy = 140
    key.color = rgba("#ffcf96")[:3]
    ko = link(bpy.data.objects.new("MachineKey", key))
    ko.location = (1.8, -3.0, 3.2)
    ko.rotation_euler = (math.radians(58), 0, math.radians(32))
    # Fill: a dim warm wash from the sky's glow, so the dark sides of things read.
    fill = bpy.data.lights.new("SkyFill", "SUN")
    fill.energy = 0.12
    fill.color = rgba("#ff9a60")[:3]
    fo = link(bpy.data.objects.new("SkyFill", fill))
    fo.rotation_euler = (math.radians(72), 0, math.radians(200))

    for obj in bpy.data.objects:
        # Modules that lay out their own textures leave their meshes finished.
        if obj.type == "MESH" and "laid_out" not in obj and obj.get("bake") not in {"Corner", "GroundNear", "GroundFar", "Pillar", "Machine", "Crank", "Glass"}:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(obj.data)
            bm.free()
    # The web scene draws the glass, since what it mirrors depends on where it is seen from.
    panes = join([o for o in bpy.data.objects if o.get("bake") == "Glass"], "Panes")
    panes.data.materials.clear()
    panes.data.materials.append(M.simple("Panes", "#20201e", 0.1))
    panes["bake"] = "LiveOnly"
    panes.hide_render = True
    meta["manhole"] = [*ground.MANHOLES[0], 0.0]
    meta["lamps"] = [list(p) for p in lamps]
    meta["signs"] = signs
    print("META", json.dumps(meta))


if __name__ == "__main__":
    build()
    bpy.ops.wm.save_as_mainfile(filepath=str(Workspace("noir-street").built))
