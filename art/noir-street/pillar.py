"""The concrete pillar beside the gumball machine: cast in lifts between boards,
chipped along its edges, and broken open at a corner where the steel has rusted."""

import math
import random

import bmesh
import bpy
import materials as M
import numpy as np
import sculpt as S
from mathutils import Matrix, Vector
from nodes import Tree, rgba

# How high each pour of the shaft is, and how wide the boards that shaped it were.
LIFT = 0.62
BOARD = 0.108
# The carved part ends here, above anywhere a camera gets close to.
CARVED = 5.2
TOP = 30.8


def _shaft(p, w):
    """The square shaft with cut corners, its faces a little out of true at each pour."""
    lift = np.floor((p[:, 2] - 0.86) / LIFT)
    k = lift.astype(np.int64)
    zero = np.zeros_like(k)
    q = p.copy()
    q[:, 0] += (S._hash(k, zero, zero, 3) - 0.5) * 0.007
    q[:, 1] += (S._hash(k, zero, zero, 4) - 0.5) * 0.007
    d = np.maximum(np.abs(q[:, 0]), np.abs(q[:, 1])) - w / 2
    corner = (np.abs(q[:, 0]) + np.abs(q[:, 1]) - w + 0.075) / math.sqrt(2)
    d = S.subtract(d, -corner, 0.012)
    # A lip of grout squeezed out where two pours meet, broken off in places.
    seam = np.abs(p[:, 2] - 0.86 - np.round((p[:, 2] - 0.86) / LIFT) * LIFT)
    lip = S.noise(p, 0.16, 2, 5)
    d -= 0.005 * np.exp(-((seam / 0.006) ** 2)) * S.smoothstep(-0.1, 0.35, lip)
    d += 0.004 * np.exp(-((seam / 0.005) ** 2)) * S.smoothstep(0.0, -0.3, lip)
    return d


def _breaks(w):
    """Where the concrete has spalled: a middle, radii, and how ragged each is. The
    first three bare the steel: one over the machine, one behind it, and one above
    the handbills, so that the menu's camera sees two."""
    h = w / 2
    b = 0.8
    return [
        ((h - 0.01, -h + 0.01, 3.66), (0.25, 0.17, 0.46), 0.06),
        ((h - 0.01, -h + 0.01, 1.98), (0.16, 0.15, 0.37), 0.05),
        ((-h, -h, 2.72), (0.25, 0.14, 0.3), 0.05),
        ((h - 0.02, -h + 0.02, 1.52), (0.07, 0.08, 0.13), 0.03),
        ((-h + 0.02, -h, 1.12), (0.1, 0.08, 0.1), 0.03),
        ((b - 0.02, -b + 0.02, 0.74), (0.19, 0.16, 0.12), 0.04),
        ((-0.2, -b, 0.74), (0.34, 0.1, 0.12), 0.05),
        ((-b, -b, 0.66), (0.2, 0.2, 0.24), 0.055),
        ((b, 0.25, 0.73), (0.08, 0.2, 0.09), 0.035),
        ((h, 0.3, 2.9), (0.05, 0.14, 0.11), 0.03),
        ((-b, 0.5, 0.7), (0.1, 0.18, 0.12), 0.04),
        ((h - 0.02, h - 0.02, 1.5), (0.11, 0.1, 0.25), 0.04),
        ((b, b, 0.7), (0.16, 0.16, 0.13), 0.04),
        ((0.16, -b, 0.02), (0.22, 0.07, 0.12), 0.04),
    ]


def _concrete(w):
    breaks = _breaks(w)

    def field(p):
        base = S.rounded_box(p, (0, 0, 0.3), (w + 0.3, w + 0.3, 0.8), 0.016)
        # The plinth's shoulder slopes in to the shaft, so rain runs off it.
        shoulder = np.maximum(np.maximum(np.abs(p[:, 0]), np.abs(p[:, 1])) - (w / 2 + 0.15 - (p[:, 2] - 0.68) * 0.78), np.abs(p[:, 2] - 0.76) - 0.1)
        d = S.union(S.union(base, shoulder * 0.8, 0.012), _shaft(p, w), 0.02)
        near = d < 0.08
        q = p[near]
        if len(q):
            cut = d[near]
            rough = S.noise(q, 0.11, 4, 11, 0.6)
            grain = S.noise(q, 0.021, 2, 12)
            for middle, radii, ragged in breaks:
                hole = S.ellipsoid(q, middle, radii)
                close = hole < 0.12
                if close.any():
                    hole = hole[close] + rough[close] * ragged * 1.5 + grain[close] * 0.006
                    cut[close] = S.subtract(cut[close], hole, 0.003)
            d[near] = cut
        return d

    def detail(p):
        # Edges knocked and worn: the closer to a corner, the deeper the bites.
        x, y = np.abs(p[:, 0]), np.abs(p[:, 1])
        size = np.where(p[:, 2] < 0.7, w / 2 + 0.15, w / 2 - 0.02)
        edge = np.hypot(np.minimum(x - size, 0), np.minimum(y - size, 0))
        rim = np.where(p[:, 2] < 0.75, np.abs(p[:, 2] - 0.7), 1.0)
        edge = np.minimum(edge, rim + np.minimum(np.abs(np.maximum(x, y) - w / 2 - 0.15), 0.1))
        bites = S.smoothstep(0.14, 0.5, S.noise(p, 0.075, 3, 21)) * S.smoothstep(0.075, 0.0, edge) * 0.026
        warp = S.noise(p, 0.55, 2, 22) * 0.003
        return bites + warp

    return field, detail


def _material():
    """Cast concrete, wet: the print of the boards, stone showing where it broke,
    rust weeping from the steel, streaks of rain, and moss near the ground."""
    mat = bpy.data.materials.new("PillarConcrete")
    t = Tree(mat)
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    p = t.separate(pos)
    n = t.separate(geo.outputs["Normal"])
    broken = t.node("ShaderNodeAttribute", attribute_name="broken").outputs["Fac"]
    rust = t.node("ShaderNodeAttribute", attribute_name="rust").outputs["Fac"]
    whole = t.sub(1.0, broken)
    wall = t.lt(t.abs(n[2]), 0.6)
    across = t.mix_float(t.gt(t.abs(n[0]), t.abs(n[1])), p[0], p[1])
    shaft = t.mul(t.mul(t.gt(p[2], 0.87), wall), whole)

    # The boards: each stood a hair in or out, and left its grain behind.
    lift = t.floor(t.math("DIVIDE", t.sub(p[2], 0.86), LIFT))
    slot = t.math("DIVIDE", t.add(across, t.mul(lift, 0.031)), BOARD)
    board = t.combine(t.floor(slot), lift, 1.0)
    set_in = t.white(board).outputs["Value"]
    seam = t.math("MINIMUM", t.fract(slot), t.sub(1.0, t.fract(slot)))
    seam = t.ramp(seam, [(0.0, (1, 1, 1, 1)), (0.035, (0, 0, 0, 1))])
    grain = t.noise(t.combine(t.mul(across, 46.0), t.mul(set_in, 40.0), t.mul(p[2], 2.2)), 1.6, detail=5.0, roughness=0.65).outputs["Fac"]

    # Air holes against the boards, in two sizes.
    def holes(scale, size, share):
        v = t.node("ShaderNodeTexVoronoi", feature="F1", inputs={"Scale": scale, "Randomness": 1.0})
        t.set(v, "Vector", pos)
        some = t.lt(t.separate(v.outputs["Color"])[0], share)
        return t.mul(t.ramp(v.outputs["Distance"], [(size * 0.5, (1, 1, 1, 1)), (size, (0, 0, 0, 1))]), some)

    pits = t.math("MAXIMUM", t.math("MAXIMUM", holes(24.0, 0.14, 0.3), holes(75.0, 0.2, 0.3)), t.mul(holes(9.0, 0.07, 0.25), 1.0))
    pits = t.mul(pits, whole)
    sand = t.noise(pos, 260.0, detail=3.0, roughness=0.7).outputs["Fac"]
    blotch = t.noise(pos, 2.1, detail=8.0, roughness=0.62).outputs["Fac"]
    fine = t.noise(pos, 19.0, detail=8.0, roughness=0.68).outputs["Fac"]

    # Hairline cracks: the edges of large, warped cells, only where the noise lets them.
    bend = t.node("ShaderNodeVectorMath", operation="ADD")
    t.set(bend, 0, pos)
    wobble = t.node("ShaderNodeVectorMath", operation="SCALE", inputs={"Scale": 0.16})
    t.set(wobble, 0, t.noise(pos, 5.0, detail=6.0, roughness=0.65).outputs["Color"])
    t.set(bend, 1, wobble.outputs[0])
    cells = t.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", inputs={"Scale": 1.25})
    t.set(cells, "Vector", bend.outputs[0])
    where = t.ramp(t.noise(pos, 0.95, detail=2.0).outputs["Fac"], [(0.46, (0, 0, 0, 1)), (0.56, (1, 1, 1, 1))])
    crack = t.mul(t.ramp(cells.outputs["Distance"], [(0.0025, (1, 1, 1, 1)), (0.008, (0, 0, 0, 1))]), t.mul(where, whole))

    # Stones in the mix, seen where the face has come away.
    v = t.node("ShaderNodeTexVoronoi", feature="F1", inputs={"Scale": 44.0, "Randomness": 1.0})
    t.set(v, "Vector", pos)
    stone = t.ramp(v.outputs["Distance"], [(0.36, (1, 1, 1, 1)), (0.46, (0, 0, 0, 1))])
    stone = t.mul(stone, t.lt(t.separate(v.outputs["Color"])[1], 0.62))
    stone_tone = t.ramp(t.separate(v.outputs["Color"])[2], [(0.0, rgba("#3f3a36")), (0.35, rgba("#6d6257")), (0.65, rgba("#514842")), (1.0, rgba("#84786a"))])

    tone = t.ramp(blotch, [(0.3, rgba("#4b4640")), (0.5, rgba("#6a6359")), (0.7, rgba("#7f766a"))])
    tone = t.mix_color(t.mul(t.mul(t.sub(set_in, 0.35), 0.75), shaft), tone, rgba("#3f3a35"))
    tone = t.mix_color(t.mul(t.mul(grain, shaft), 0.4), tone, rgba("#38332e"))
    tone = t.mix_color(t.mul(seam, t.mul(shaft, 0.55)), tone, rgba("#2c2723"))
    tone = t.mix_color(t.mul(t.ramp(fine, [(0.45, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]), 0.4), tone, rgba("#2f2a26"))
    core = t.mix_color(stone, t.mix_color(sand, rgba("#5d5348"), rgba("#8a7d6c")), stone_tone)
    # Rain and boots have washed the paste off the foot in patches, down to the stones.
    foot = t.ramp(p[2], [(0.8, (1, 1, 1, 1)), (0.95, (0, 0, 0, 1))])
    patch = t.add(t.mul(blotch, 0.6), t.add(t.mul(fine, 0.4), t.math("DIVIDE", t.sub(0.25, p[2]), 4.0, clamp=True)))
    washed = t.mul(t.mul(foot, whole), t.ramp(patch, [(0.47, (0, 0, 0, 1)), (0.5, (1, 1, 1, 1))]))
    tone = t.mix_color(t.math("MAXIMUM", broken, t.mul(washed, 0.8)), tone, core)

    # Water: broad runs down the faces from above, and a dark tide at the foot.
    run = t.noise(t.combine(t.mul(p[0], 7.0), t.mul(p[1], 7.0), t.mul(p[2], 0.22)), 1.0, detail=6.0, roughness=0.62).outputs["Fac"]
    wet = t.ramp(run, [(0.46, (0, 0, 0, 1)), (0.6, (1, 1, 1, 1))])
    tide = t.math("ADD", t.math("DIVIDE", t.sub(0.62, p[2]), 0.5), t.mul(t.sub(blotch, 0.5), 2.0), clamp=True)
    wet = t.math("MAXIMUM", wet, tide)
    tone = t.mix_color(t.mul(wet, 0.62), tone, rgba("#191512"))
    # Lime carried out of the cracks and dried pale.
    lime = t.mul(t.ramp(t.noise(t.combine(t.mul(p[0], 9.0), t.mul(p[1], 9.0), t.mul(p[2], 0.5)), 1.0, detail=5.0).outputs["Fac"], [(0.62, (0, 0, 0, 1)), (0.72, (1, 1, 1, 1))]), t.sub(1.0, wet))
    tone = t.mix_color(t.mul(lime, 0.35), tone, rgba("#a39a8b"))
    # Dirt gathers where the air is still.
    hollow = t.node("ShaderNodeAmbientOcclusion", samples=8, inputs={"Distance": 0.12})
    dirt = t.ramp(hollow.outputs["AO"], [(0.35, (1, 1, 1, 1)), (0.9, (0, 0, 0, 1))])
    tone = t.mix_color(t.mul(dirt, t.mul(fine, 1.1)), tone, rgba("#120e0b"))
    mossy = t.mul(t.ramp(t.noise(pos, 5.5, detail=8.0, roughness=0.7).outputs["Fac"], [(0.5, (0, 0, 0, 1)), (0.6, (1, 1, 1, 1))]), t.math("ADD", t.math("DIVIDE", t.sub(0.55, p[2]), 0.6), t.mul(t.gt(n[2], 0.3), t.lt(p[2], 1.0)), clamp=True))
    tone = t.mix_color(t.mul(mossy, 0.75), tone, t.mix_color(sand, rgba("#1a2110"), rgba("#3c4522")))
    weep = t.mul(rust, t.ramp(t.noise(t.combine(t.mul(p[0], 30.0), t.mul(p[1], 30.0), t.mul(p[2], 1.6)), 1.0, detail=5.0).outputs["Fac"], [(0.3, (0, 0, 0, 1)), (0.65, (1, 1, 1, 1))]))
    tone = t.mix_color(t.mul(weep, 0.85), tone, t.mix_color(fine, rgba("#3a1507"), rgba("#7a3412")))
    tone = t.mix_color(crack, tone, rgba("#0b0908"))
    tone = t.mix_color(t.mul(pits, 0.8), tone, rgba("#14110e"))

    rough = t.mix_float(wet, t.mix_float(fine, 0.7, 0.9), t.mix_float(fine, 0.16, 0.42))
    rough = t.mix_float(mossy, rough, 0.75)
    height = t.add(t.mul(sand, 0.0005), t.mul(fine, 0.0012))
    height = t.add(height, t.mul(shaft, t.add(t.mul(grain, 0.0016), t.mul(set_in, 0.002))))
    height = t.sub(height, t.mul(t.mul(seam, shaft), 0.0025))
    height = t.sub(height, t.add(t.mul(pits, 0.004), t.mul(crack, 0.004)))
    crumble = t.noise(pos, 75.0, detail=7.0, roughness=0.75).outputs["Fac"]
    height = t.add(height, t.mul(broken, t.add(t.mul(stone, 0.0022), t.mul(crumble, 0.011))))
    height = t.add(height, t.mul(washed, t.sub(t.add(t.mul(stone, 0.0026), t.mul(crumble, 0.004)), 0.004)))
    height = t.add(height, t.mul(mossy, t.mul(sand, 0.003)))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", height)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": rough})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    return mat


def _rusty():
    """Steel that has been in the rain for years."""
    mat = bpy.data.materials.new("Rust")
    t = Tree(mat)
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    a = t.noise(pos, 60.0, detail=8.0, roughness=0.7).outputs["Fac"]
    tone = t.ramp(a, [(0.3, rgba("#1d0c06")), (0.5, rgba("#3b190b")), (0.7, rgba("#6a3416"))])
    bump = t.node("ShaderNodeBump", inputs={"Strength": 0.8, "Distance": 0.003})
    t.set(bump, "Height", a)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": 0.7})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    return mat


def _paint_masks(obj, w):
    """Marks each point that lies in a break, and how much rust runs down to it."""
    co = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", co)
    p = co.reshape(-1, 3)
    broken = np.zeros(len(p), dtype=np.float32)
    rough = S.noise(p, 0.11, 4, 11, 0.6)
    grain = S.noise(p, 0.021, 2, 12)
    for middle, radii, ragged in _breaks(w):
        hole = S.ellipsoid(p, middle, radii) + rough * ragged * 1.5 + grain * 0.006
        broken = np.maximum(broken, S.smoothstep(0.004, -0.002, hole))
    rust = np.zeros(len(p), dtype=np.float32)
    for (x, y, z), (rx, _, rz), _ in _breaks(w)[:3]:
        beside = np.hypot(p[:, 0] - x, p[:, 1] - y)
        below = z + rz * 0.5 - p[:, 2]
        stain = S.smoothstep(rx * 1.5, rx * 0.4, beside + 0.05 * S.noise(p * (1, 1, 0.12), 0.05, 3, 31)) * S.smoothstep(-0.1, 0.1, below) * np.exp(-np.maximum(below, 0) * 1.3)
        rust = np.maximum(rust, stain)
    for name, values in (("broken", broken), ("rust", rust)):
        obj.data.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", values)


def _unroll(obj, w):
    """Lays the pillar out as if its skin were cut down the back corner and rolled flat."""
    # The ends, buried in the ground and in the shaft above, have no place on the skin.
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    ends = [f for f in bm.faces if all(v.co.z < -0.05 for v in f.verts) or all(v.co.z > CARVED - 0.02 for v in f.verts)]
    bmesh.ops.delete(bm, geom=ends, context="FACES")
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()
    corner = np.empty(len(obj.data.loops), dtype=np.int32)
    obj.data.loops.foreach_get("vertex_index", corner)
    co = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", co)
    p = co.reshape(-1, 3)
    x, y = p[:, 0], p[:, 1]
    # Distance around a square, 0 to 4, starting from the corner no camera is near.
    flat = np.maximum(np.maximum(np.abs(x), np.abs(y)), 1e-6)
    around = np.select(
        [(x <= -flat + 1e-6), (y <= -flat + 1e-6), (x >= flat - 1e-6)],
        [0.5 - y / flat / 2, 1.5 + x / flat / 2, 2.5 + y / flat / 2],
        3.5 - x / flat / 2,
    )
    u = around[corner].reshape(-1, 3)
    # A face across the cut goes wholly to one side of it.
    u = np.where((u.max(axis=1) - u.min(axis=1) > 2)[:, None] & (u < 2), u + 4, u).ravel()
    # Up the skin goes by height, and over the shoulder also by how far that slopes in.
    ledge = 0.15
    out = ledge + (np.clip(flat - w / 2, 0, ledge) - ledge) * S.smoothstep(0.5, 0.62, p[:, 2])
    v = (np.clip(p[:, 2], -0.08, CARVED + 0.02) - out + 0.08 + ledge)[corner] / (CARVED + 0.1 + ledge)
    S.set_layout(obj, np.stack([0.004 + u / 4.03 * 0.8, 0.003 + v * 0.994], axis=1))


def _handbills(add, w, posters):
    """Bills pasted to the two faces the menu sees, buckled, torn, and peeling."""
    rnd = random.Random(12)
    bills = [
        # face, across, height, width, tall, tilt, which poster
        ("front", -0.3, 1.63, 0.36, 0.52, -2.0, 0),
        ("front", 0.17, 1.86, 0.3, 0.43, 3.0, 1),
        ("front", 0.06, 1.34, 0.32, 0.46, -1.0, 2),
        ("front", -0.36, 2.18, 0.3, 0.43, 2.0, 1),
        ("right", -0.02, 1.72, 0.36, 0.52, 1.5, 0),
        ("right", 0.34, 1.6, 0.32, 0.46, -2.5, 2),
    ]
    for i, (face, across, z, bw, bh, tilt, design) in enumerate(bills):
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new("Print")
        nx, nz = 30, 42
        ragged = [rnd.uniform(-1, 1) for _ in range(2 * (nx + nz) + 8)]
        peel = [rnd.random() < 0.6 for _ in range(4)]
        torn = [rnd.uniform(0.05, 0.2) if rnd.random() < 0.5 else 0 for _ in range(4)]
        grid = {}
        for a in range(nx + 1):
            for b in range(nz + 1):
                u, v = a / nx, b / nz
                point = np.array([[u * 3 + i * 9.0, v * 4, 0.0]], dtype=np.float32)
                out = 0.004 + 0.0032 * (1 + float(S.noise(point, 0.7, 2, 41)[0]))
                # Peeling corners lift away from the wall and curl over.
                for corner, (cu, cv) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
                    if peel[corner]:
                        away = max(0.0, 0.34 - math.hypot((u - cu), (v - cv) * bh / bw))
                        out += away * away * 0.5
                edge_u = 0.012 * ragged[b] if a in (0, nx) else 0
                edge_v = 0.012 * ragged[nz + a] if b in (0, nz) else 0
                grid[a, b] = (bm.verts.new(((u - 0.5) * bw + edge_u * bw, -out, (v - 0.5) * bh + edge_v * bh)), u, v)
        for a in range(nx):
            for b in range(nz):
                u, v = (a + 0.5) / nx, (b + 0.5) / nz
                gone = False
                for corner, (cu, cv) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
                    reach = torn[corner] * (1 + 0.5 * math.sin(a * 1.1 + i) + 0.3 * math.sin(b * 1.9))
                    gone = gone or abs(u - cu) + abs(v - cv) < reach * 1.5
                if gone:
                    continue
                ring = [grid[a, b], grid[a + 1, b], grid[a + 1, b + 1], grid[a, b + 1]]
                quad = bm.faces.new([r[0] for r in ring])
                quad.smooth = True
                for loop, (_, lu, lv) in zip(quad.loops, ring):
                    loop[uv].uv = ((design + 0.02 + lu * 0.96) / 3, 0.02 + lv * 0.96)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        # A tear wanders; it doesn't step from square to square.
        for _ in range(3):
            smooth = {}
            for vert in bm.verts:
                beside = [edge.other_vert(vert).co for edge in vert.link_edges if edge.is_boundary]
                if len(beside) == 2:
                    smooth[vert] = vert.co * 0.4 + (beside[0] + beside[1]) * 0.3
            for vert, co in smooth.items():
                vert.co = co
        turn = Matrix.Rotation(math.radians(tilt), 4, "Y")
        side = Matrix.Rotation(math.pi / 2, 4, "Z") if face == "right" else Matrix.Identity(4)
        bmesh.ops.transform(bm, matrix=side @ Matrix.Translation((across, -w / 2 - 0.001, z)) @ turn, verts=bm.verts)
        bmesh.ops.reverse_faces(bm, faces=[f for f in bm.faces if f.normal.dot(side @ Vector((0, -1, 0))) < 0])
        layer = bm.loops.layers.uv.new(S.LAYOUT)
        for quad in bm.faces:
            for loop in quad.loops:
                at = loop[uv].uv
                loop[layer].uv = (((at.x * 3) % 1) * bw, at.y * bh)
        bill = add(f"Handbill{i}", bm, posters, closed=False)
        low = 0.62 + (i // 2) * 0.127
        S.fit(bill, (0.813 + (i % 2) * 0.093, low), (0.901 + (i % 2) * 0.093, low + 0.123))


def tube(bm, points, radius, segments=10):
    """A pipe through a line of points."""
    points = [Vector(p) for p in points]
    rings = []
    side = None
    for i, p in enumerate(points):
        ahead = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        side = ahead.orthogonal().normalized() if side is None else (side - ahead * side.dot(ahead)).normalized()
        up = ahead.cross(side)
        r = radius(i / (len(points) - 1)) if callable(radius) else radius
        rings.append([bm.verts.new(p + (side * math.cos(a) + up * math.sin(a)) * r) for a in (2 * math.pi * k / segments for k in range(segments))])
    for a, b in zip(rings, rings[1:]):
        for k in range(segments):
            bm.faces.new([a[k], a[(k + 1) % segments], b[(k + 1) % segments], b[k]])
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def pillar(at, w, add, iron, posters):
    """Builds the pillar's parts at (x, y). add(name, bmesh, material) makes one part."""
    px, py = at
    field, detail = _concrete(w)
    reach = w / 2 + 0.19
    step = 0.0085
    obj = S.solid("Pillar", field, (-reach, -reach, -0.1), (reach, reach, CARVED), step, 110_000, detail)
    _paint_masks(obj, w)
    obj.data.materials.append(_material())
    _unroll(obj, w)
    parts = [obj]
    # Out of reach, the shaft is plain.
    bm = bmesh.new()
    c, h = 0.053, w / 2
    ring = [(h, -h + c), (h, h - c), (h - c, h), (-h + c, h), (-h, h - c), (-h, -h + c), (-h + c, -h), (h - c, -h)]
    low = [bm.verts.new((x, y, CARVED - 0.03)) for x, y in ring]
    high = [bm.verts.new((x, y, TOP)) for x, y in ring]
    for i in range(8):
        bm.faces.new([low[i], low[(i + 1) % 8], high[(i + 1) % 8], high[i]])
    parts.append(add("PillarAbove", bm, obj.data.materials[0]))

    # Steel in the breaks: two bars down the corner and the ties that hooped them.
    bm = bmesh.new()
    rnd = random.Random(8)
    for x, y, low_z, high_z in ((h - 0.085, -h + 0.075, 1.5, 2.45), (h - 0.15, -h + 0.06, 1.6, 2.4), (-h + 0.06, -h + 0.055, 2.3, 3.1), (-h + 0.15, -h + 0.05, 2.4, 3.05), (h - 0.06, -h + 0.058, 3.1, 4.25), (h - 0.16, -h + 0.05, 3.2, 4.1)):
        points = [(x + rnd.uniform(-0.004, 0.004), y + rnd.uniform(-0.004, 0.004), low_z + (high_z - low_z) * k / 40) for k in range(41)]
        # The ribs that key a bar into concrete.
        tube(bm, [points[0]] + [tuple(Vector(points[k // 4]).lerp(Vector(points[min(k // 4 + 1, 40)]), (k % 4) / 4)) for k in range(160)], lambda t: 0.0095 + 0.002 * (math.sin(t * 280) > 0.55), 9)
    for z in (1.78, 2.03, 2.27):
        tube(bm, [(h - 0.3, -h + 0.052, z), (h - 0.1, -h + 0.05, z + 0.004), (h - 0.058, -h + 0.062, z), (h - 0.05, -h + 0.1, z - 0.004), (h - 0.052, -h + 0.3, z)], 0.0045, 7)
    for z in (3.42, 3.68, 3.94):
        tube(bm, [(h - 0.34, -h + 0.052, z), (h - 0.1, -h + 0.05, z - 0.005), (h - 0.058, -h + 0.062, z), (h - 0.05, -h + 0.1, z + 0.004), (h - 0.052, -h + 0.3, z)], 0.0045, 7)
    for z in (2.6, 2.84):
        tube(bm, [(-h + 0.32, -h + 0.052, z), (-h + 0.1, -h + 0.05, z + 0.005), (-h + 0.058, -h + 0.062, z), (-h + 0.052, -h + 0.3, z)], 0.0045, 7)
    parts.append(add("Rebar", bm, _rusty()))

    # Conduit up the face to the lamp, held by saddles.
    bm = bmesh.new()
    x = 0.32
    face = -h - 0.018
    tube(bm, [(-0.52, face, 0.86), (-0.52, face, 3.02), (-0.505, face, 3.07), (-0.46, face, 3.09), (x - 0.07, face, 3.09)], 0.013, 12)
    for z in (1.05, 2.42, 2.95):
        transform = Matrix.Translation((-0.52, face + 0.012, z))
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1, matrix=transform @ Matrix.Diagonal((0.085, 0.014, 0.024, 1)))
        bmesh.ops.create_cube(tmp, size=1, matrix=transform @ Matrix.Translation((0, -0.016, 0)) @ Matrix.Diagonal((0.034, 0.03, 0.024, 1)))
        bmesh.ops.bevel(tmp, geom=tmp.edges[:], offset=0.003, segments=2, affect="EDGES")
        me = bpy.data.meshes.new("tmp")
        tmp.to_mesh(me)
        tmp.free()
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    parts.append(add("Conduit", bm, iron))

    def place(name, bm, material, closed):
        parts.append(add(name, bm, material, closed=closed))
        return parts[-1]

    # The rest shares the strip beside the pillar's skin; the plain shaft needs little of it.
    S.unfold(parts[1])
    S.fit(parts[1], (0.813, 0.004), (0.86, 0.6))
    for part, low, high in ((parts[2], 0.004, 0.16), (parts[3], 0.17, 0.33)):
        S.unfold(part)
        S.fit(part, (0.865, low), (0.996, high))

    _handbills(place, w, posters)
    for part in parts:
        part.data.transform(Matrix.Translation((px, py, 0)))
        part["bake"] = "Pillar"
    return parts
