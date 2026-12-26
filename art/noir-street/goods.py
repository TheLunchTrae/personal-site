"""What the street's props carry and store: crates, barrels, and sacks."""

import math
import random

import bmesh
import numpy as np
import sculpt as S
import shapes
from mathutils import Vector
from props import mark, nail, plank, rope, sheet, so_far


def crate(wood, nails, at, size, slats=3, seed=0, lid=True, gap=0.012):
    """A slatted crate standing on the plane z = 0 of `at`, dark inside. Without a lid it
    is a tray for goods, with a floor to fill from."""
    w, d, h = size
    thick, post = 0.012, 0.03
    rng = np.random.default_rng(seed)
    turn = at.to_3x3()

    def put(x, y, z):
        return at @ Vector((x, y, z))

    tall = (h - gap * (slats - 1)) / slats
    count = seed * 100
    for sx in (-1, 1):
        for sy in (-1, 1):
            count += 1
            plank(wood, put(sx * (w / 2 - thick - post / 2), sy * (d / 2 - thick - post / 2), 0.004), put(sx * (w / 2 - thick - post / 2), sy * (d / 2 - thick - post / 2), h - 0.004), post, post, turn @ Vector((0, sy, 0)), count, 0.003, mids=0)
    for k in range(slats):
        z = tall / 2 + k * (tall + gap)
        for s in (-1, 1):
            tilt = rng.normal(0, 0.0025, 4)
            count += 2
            plank(wood, put(-w / 2, s * (d / 2 - thick / 2), z + tilt[0]), put(w / 2, s * (d / 2 - thick / 2), z + tilt[1]), tall, thick, turn @ Vector((0, s, 0)), count, 0.0025)
            plank(wood, put(s * (w / 2 - thick / 2 - 0.0005), -d / 2 + thick, z + tilt[2]), put(s * (w / 2 - thick / 2 - 0.0005), d / 2 - thick, z + tilt[3]), tall, thick, turn @ Vector((s, 0, 0)), count + 1, 0.0025)
            for side in (-1, 1):
                nail(nails, put(side * (w / 2 - thick - post * rng.uniform(0.35, 0.65)), s * d / 2, z + rng.uniform(-0.3, 0.3) * tall), turn @ Vector((0, s, 0)))
                nail(nails, put(s * w / 2, side * (d / 2 - thick - post * rng.uniform(0.35, 0.65)), z + rng.uniform(-0.3, 0.3) * tall), turn @ Vector((s, 0, 0)))
    # What shows between the slats.
    inner = [put(x * (w / 2 - thick - 0.001), y * (d / 2 - thick - 0.001), 0) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))]
    since = so_far(wood)
    if lid:
        sheet(wood, [inner, [p + turn @ Vector((0, 0, h - 0.01)) for p in inner]], flip=False)
    mark(wood, since, lambda p: (0, 0, 0), 0.9, 0.3)
    boards = max(2, round(d / 0.12))
    wide = (d - 0.006 * (boards - 1)) / boards
    for k in range(boards):
        y = -d / 2 + wide / 2 + k * (wide + 0.006)
        count += 1
        z = h + thick / 2 if lid else thick / 2 + 0.002
        half = w / 2 if lid else w / 2 - thick
        plank(wood, put(-half + rng.uniform(-0.002, 0.002), y, z), put(half + rng.uniform(-0.002, 0.002), y, z), wide, thick, turn @ Vector((0, 0, 1)), count, 0.0025, bow=rng.uniform(0, 0.003))
        if lid:
            for s in (-1, 1):
                nail(nails, put(s * (w / 2 - 0.022), y + rng.uniform(-0.2, 0.2) * wide, h + thick), turn @ Vector((0, 0, 1)))


STAVES = 18


def cask(prop, at, mats, seed):
    """An oak barrel standing on the plane z = 0 of `at`: staves that bulge between iron
    hoops, and a head sunk inside them."""
    rng = random.Random(seed)
    tall = 0.9

    def girth(z):
        return 0.292 + 0.066 * (1 - (2 * z / tall - 1) ** 2)

    wood = bmesh.new()
    heights = [0.0, 0.006, 0.12, 0.28, 0.45, 0.62, 0.78, 0.894, 0.9]
    proud = [rng.uniform(-0.0025, 0.0025) for _ in range(STAVES)]
    rings, edges = [], []
    for stave in range(STAVES):
        for share, sunk in ((0.0, 0.007), (0.07, 0.0), (0.5, 0.0), (0.93, 0.0)):
            edges.append((stave, share, sunk))
    for i, z in enumerate(heights):
        ring = []
        for stave, share, sunk in edges:
            a = math.tau * (stave + share) / STAVES
            r = girth(z) - sunk + (proud[stave] if share else 0) - (0.004 if i in (0, len(heights) - 1) else 0)
            lift = 0.004 * math.sin(stave * 2.3 + seed) if i > 6 else 0
            ring.append((r * math.cos(a), r * math.sin(a), z + lift))
        rings.append(ring)
    chime = [[(0.93 * x, 0.93 * y, z - 0.002) for x, y, z in rings[-1]], [(0.9 * x, 0.9 * y, tall - 0.05) for x, y, z in rings[-1]]]
    shapes.skin(wood, [list(map(Vector, r)) for r in rings + chime], cap_low=False, cap_high=False)
    which = wood.verts.layers.float.new("piece")
    fiber = wood.verts.layers.float_vector.new("grain")
    wood.verts.ensure_lookup_table()
    for i, v in enumerate(wood.verts):
        stave, share, _ = edges[i % len(edges)]
        v[which] = random.Random(stave * 7 + seed).random()
        v[fiber] = (v.co.z, share * 0.1, stave * 0.13)
    # The head: boards edge to edge, cut round.
    for k in range(6):
        x0, x1 = -0.268 + k * 0.0893 + 0.0015, -0.268 + (k + 1) * 0.0893 - 0.0015
        rows = [[(x, s * math.sqrt(max(0.27**2 - x * x, 0)), tall - 0.034 - 0.0015 * (k % 2)) for s in (-1, 1)] for x in np.linspace(x0, x1, 4)]
        since = so_far(wood)
        sheet(wood, rows, flip=True)
        mark(wood, since, lambda p: (p.y, p.x, 0), rng.random())
    bmesh.ops.transform(wood, matrix=at, verts=wood.verts)
    prop.add(f"Staves{seed}", wood, mats["oak"], 40, closed=False)

    iron = bmesh.new()
    for z, half in ((0.045, 0.024), (0.225, 0.019), (0.675, 0.019), (0.855, 0.024)):
        low, high = girth(z - half) + 0.001, girth(z + half) + 0.001
        lean = rng.uniform(-0.004, 0.004)
        shapes.skin(iron, [[Vector((r * math.cos(a), r * math.sin(a), h + lean * math.cos(a))) for a in (math.tau * k / 30 for k in range(30))] for r, h in ((low, z - half), (low + 0.0035, z - half + 0.001), (high + 0.0035, z + half - 0.001), (high, z + half))], cap_low=False, cap_high=False)
        for s in (-0.007, 0.007):
            a = rng.uniform(0, 0.4)
            nail(iron, Vector(((low + 0.0038) * math.cos(a), (low + 0.0038) * math.sin(a), z + s)), (math.cos(a), math.sin(a), 0), 0.006)
    bmesh.ops.transform(iron, matrix=at, verts=iron.verts)
    prop.add(f"Hoops{seed}", iron, mats["hoop"], 40)


def potato_sack(prop, at, mats, seed, lean):
    """A burlap sack on the plane z = 0 of `at`, slumped under its own weight and tied at
    the neck, which leans `lean` meters along x."""

    def body(p):
        z = p[:, 2]
        q = p.copy()
        q[:, 0] -= lean * np.clip(z, 0, 1) ** 1.5
        a = np.arctan2(q[:, 1], q[:, 0])
        low = S.ellipsoid(q, (0.02, 0, 0.17), (0.33, 0.265, 0.225))
        high = S.ellipsoid(q, (0.01, 0, 0.36), (0.225, 0.19, 0.2))
        d = S.union(low, high, 0.12)
        neck = np.maximum(np.hypot(q[:, 0], q[:, 1]) - 0.036 - 0.05 * np.clip(z - 0.585, 0, 1) ** 0.8 * 3, np.abs(z - 0.6) - 0.085)
        d = S.union(d, neck, 0.1)
        # Pleats that gather at the neck, and potatoes that push out below.
        gather = np.exp(-(((z - 0.58) / 0.12) ** 2))
        d = d + gather * 0.012 * np.sin(a * 9 + 2 * np.sin(a * 2 + seed)) * np.clip(np.hypot(q[:, 0], q[:, 1]) / 0.06, 0, 1)
        lumps = S.noise(p + seed * 5.0, 0.085, 1, seed) * 0.026 + S.noise(p * (1, 1, 1.6) + seed, 0.17, 2, seed + 4) * 0.03
        d = d - lumps * (1 - gather)
        return np.maximum(d, 0.004 - z)

    obj = S.solid(f"{prop.name}Sack{seed}", body, (-0.4, -0.36, -0.02), (0.55, 0.36, 0.75), 0.013, 1250)
    fiber = obj.data.attributes.new("grain", "FLOAT_VECTOR", "POINT")
    co = np.array([v.co for v in obj.data.vertices])
    a = np.arctan2(co[:, 1], co[:, 0])
    fiber.data.foreach_set("vector", np.stack([co[:, 2], a * 0.26, a * 0], axis=1).astype(np.float32).ravel())
    letters = mats["lettering"]
    if "spuds" not in letters.places:
        letters.design("spuds", 0.42, 0.34, [("POTATOES", "Teko", 0.13, 0, 0.06, 0), ("100 LB", "Teko", 0.11, 0, -0.05, 0)], [(-0.18, 0.18, -0.13, -0.122, 0), (-0.18, 0.18, 0.13, 0.138, 0)])
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    letters.place(bm, "spuds", (0, -0.25, 0.27), (1, 0, 0), (0, 0.2, 1), (0, -1, 0.1))
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.transform(at)
    prop.adopt(obj, mats["burlap"])
    # The seam up one side, sewn over and over, and the cord round the neck.
    cord = bmesh.new()
    middle = Vector((lean * 0.585**1.5, 0, 0))
    ring = [middle + Vector((0.05 * math.cos(a), 0.05 * math.sin(a), 0.585 + 0.007 * a / math.pi)) for a in np.linspace(0, math.tau * 2, 26)]
    rope(cord, [*ring, middle + Vector((0.075, 0.02, 0.57)), middle + Vector((0.1, 0.035, 0.5)), middle + Vector((0.125, 0.03, 0.44))], 0.006, seed, 5)
    bmesh.ops.transform(cord, matrix=at, verts=cord.verts)
    prop.add(f"Cord{seed}", cord, mats["hemp"], 80, closed=False)
