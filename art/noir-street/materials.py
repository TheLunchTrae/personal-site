"""Procedural Cycles materials for the Junction scene. Everything is generated
here; no image textures are used, so every pixel of the baked maps is original."""

import bpy

from nodes import Tree, rgba

GROUND_FLOOR = 4.0
FLOOR = 3.2
WALK_TOP = 0.15
# The direction of the glow behind the skyline.
SKY_GLOW = (0.02, 0.95, 0.31)


def _new(name):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    return mat, Tree(mat)


def _puddles(t, pos, scale=0.22, level=0.5):
    """A 0..1 puddle mask from low-frequency noise; 1 means standing water."""
    n = t.noise(pos, scale, detail=3.0, roughness=0.55)
    return t.ramp(n.outputs["Fac"], [(level, (0, 0, 0, 1)), (level + 0.06, (1, 1, 1, 1))])


def sidewalk():
    """Square concrete slabs, wet, with a few puddles."""
    mat, t = _new("Sidewalk")
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    brick = t.node(
        "ShaderNodeTexBrick",
        offset=0.0,
        inputs={
            "Scale": 1.0,
            "Mortar Size": 0.012,
            "Brick Width": 1.1,
            "Row Height": 1.1,
            "Color1": rgba("#2e2b2a"),
            "Color2": rgba("#3a3634"),
            "Mortar": rgba("#0d0c0c"),
        },
    )
    t.set(brick, "Vector", pos)
    stain = t.noise(pos, 2.4, detail=6.0)
    color = t.mix_color(t.mul(stain.outputs["Fac"], 0.5), brick.outputs["Color"], rgba("#161413"))
    puddle = _puddles(t, pos, 0.4)
    color = t.mix_color(t.mul(puddle, 0.8), color, rgba("#0a0909"))
    rough = t.mix_float(puddle, 0.34, 0.02)
    bump = t.node("ShaderNodeBump", inputs={"Strength": 0.3, "Distance": 0.01})
    t.set(bump, "Height", brick.outputs["Fac"])
    bsdf = t.principled(**{"Base Color": color, "Roughness": rough, "Specular IOR Level": 0.6})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    return mat


def _attribute(t, name, output="Fac"):
    return t.node("ShaderNodeAttribute", attribute_name=name, attribute_type="GEOMETRY").outputs[output]


def _step(t, value, low, high):
    """0 at low, 1 at high, and smooth between; either may be the greater."""
    return t.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", inputs={"Value": value, "From Min": low, "From Max": high}).outputs["Result"]


def _shelter(t, distance, samples=4):
    """How much stands over a spot: 0 under open sky, 1 deep below a ledge."""
    normal = t.separate(t.node("ShaderNodeNewGeometry").outputs["Normal"])
    up = t.node("ShaderNodeAmbientOcclusion", samples=samples, inputs={"Distance": distance})
    t.set(up, "Normal", t.combine(t.mul(normal[0], 0.8), t.mul(normal[1], 0.8), 1.0))
    return _step(t, up.outputs["AO"], 0.82, 0.35)


def _hollow(t, distance, samples=4, inside=False):
    """How shut in a spot is, or with `inside`, how much of an edge it is."""
    return t.sub(1.0, t.node("ShaderNodeAmbientOcclusion", samples=samples, inside=inside, inputs={"Distance": distance}).outputs["AO"])


def _runs(t, pos, scale=1.0):
    """Streaks that rain draws down a wall."""
    p = t.separate(pos)
    streak = t.noise(t.combine(t.mul(p[0], 9.0 * scale), t.mul(p[1], 9.0 * scale), t.mul(p[2], 0.35 * scale)), 1.0, detail=5.0, roughness=0.6)
    return streak.outputs["Fac"]


def masonry():
    """Old brickwork, some of it under stucco that has cracked and come away: sooty,
    streaked below its ledges, and damp at the foot. The `Wall` layout runs along
    and up the wall in meters; `bseed` picks a building's brick, `plaster` is 1 where
    it has a coat of stucco, and `paint` where a sign was painted on it."""
    mat, t = _new("Masonry")
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    p = t.separate(pos)
    wall = t.separate(t.node("ShaderNodeUVMap", uv_map="Wall").outputs[0])
    seed = _attribute(t, "bseed")
    plaster = _attribute(t, "plaster")
    broad = t.noise(pos, 0.7, detail=6.0, roughness=0.6).outputs["Fac"]
    middle = t.noise(pos, 5.0, detail=6.0, roughness=0.62).outputs["Fac"]
    fine = t.noise(pos, 60.0, detail=5.0, roughness=0.65).outputs["Fac"]

    # The bond: stretchers, with a course of headers every sixth. Hand-laid, so the joints waver.
    waver = t.node("ShaderNodeTexNoise", inputs={"Scale": 9.0, "Detail": 3.0})
    t.set(waver, "Vector", pos)
    waver = t.separate(waver.outputs["Color"])
    u = t.add(wall[0], t.mul(t.sub(waver[0], 0.5), 0.016))
    v = t.add(wall[1], t.mul(t.sub(waver[1], 0.5), 0.012))
    row = t.floor(t.math("DIVIDE", v, 0.0745))
    header = t.lt(t.math("FLOORED_MODULO", row, 6.0), 0.5)
    long = t.mix_float(header, 0.236, 0.118)
    place = t.add(t.math("DIVIDE", u, long), t.mul(t.math("FLOORED_MODULO", row, 2.0), 0.5))
    column = t.floor(place)
    across = t.mul(t.sub(0.5, t.abs(t.sub(t.fract(place), 0.5))), long)
    up = t.mul(t.sub(0.5, t.abs(t.sub(t.fract(t.math("DIVIDE", v, 0.0745)), 0.5))), 0.0745)
    edge = t.sub(t.math("MINIMUM", across, up), t.mul(fine, 0.005))
    brick = _step(t, edge, 0.0015, 0.0065)
    each = t.separate(t.white(t.combine(column, row, t.mul(seed, 91.0))).outputs["Color"])
    another = t.white(t.combine(row, column, t.add(t.mul(seed, 37.0), 4.0))).outputs["Value"]

    tint = t.ramp(seed, [(0.0, rgba("#7a3222")), (0.2, rgba("#8c4630")), (0.4, rgba("#5e3a30")), (0.6, rgba("#84452c")), (0.8, rgba("#8f6748")), (1.0, rgba("#6b2f24"))])
    fired = t.ramp(each[0], [(0.0, (0.42, 0.36, 0.36, 1)), (0.12, (0.72, 0.66, 0.64, 1)), (0.5, (1, 1, 1, 1)), (0.85, (1.2, 1.14, 1.05, 1)), (1.0, (1.5, 1.4, 1.22, 1))])
    face = t.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY", inputs={0: 1.0})
    t.set(face, 6, tint)
    t.set(face, 7, fired)
    face = t.mix_color(t.mul(_step(t, fine, 0.45, 0.75), 0.4), face.outputs[2], rgba("#2c1712"))
    mortar = t.mix_color(middle, rgba("#4a4138"), rgba("#7d7264"))
    # Where the mortar has washed out, the joints are deep and dark.
    washed = _step(t, middle, 0.5, 0.68)
    mortar = t.mix_color(t.mul(washed, 0.7), mortar, rgba("#1c1613"))
    spalled = t.gt(another, 0.965)
    face = t.mix_color(t.mul(spalled, 0.6), face, rgba("#9a5a3e"))
    tone = t.mix_color(brick, mortar, face)
    height = t.mul(brick, t.add(0.0055, t.mul(t.sub(each[1], 0.5), 0.003)))
    height = t.sub(height, t.mul(t.sub(1.0, brick), t.mul(washed, 0.005)))
    height = t.sub(height, t.mul(t.mul(spalled, brick), t.add(0.005, t.mul(middle, 0.008))))
    height = t.add(height, t.mul(fine, 0.0016))

    # Stucco, gone in patches down to the brick, and crazed around them.
    gone = t.add(t.mul(broad, 0.75), t.mul(middle, 0.35))
    coat = t.mul(plaster, _step(t, gone, 0.66, 0.65))
    lip = t.mul(plaster, t.mul(_step(t, gone, 0.6, 0.65), coat))
    crazed = t.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", inputs={"Scale": 1.6, "Randomness": 1.0})
    t.set(crazed, "Vector", t.node("ShaderNodeVectorMath", operation="ADD").outputs[0])
    warp = crazed.inputs["Vector"].links[0].from_node
    t.set(warp, 0, pos)
    t.set(warp, 1, t.combine(t.mul(middle, 0.5), t.mul(middle, 0.5), t.mul(broad, 0.4)))
    crack = t.mul(_step(t, crazed.outputs["Distance"], 0.012, 0.002), _step(t, broad, 0.42, 0.6))
    skin = t.mix_color(broad, rgba("#6f6350"), rgba("#968770"))
    skin = t.mix_color(t.mul(_step(t, middle, 0.4, 0.75), 0.4), skin, rgba("#4c4237"))
    skin = t.mix_color(t.mul(crack, 0.8), skin, rgba("#1d1713"))
    skin = t.mix_color(t.mul(lip, 0.35), skin, rgba("#b3a48c"))
    tone = t.mix_color(coat, tone, skin)
    height = t.mix_float(coat, height, t.add(0.017, t.sub(t.mul(t.add(middle, t.mul(fine, 0.35)), 0.004), t.mul(crack, 0.004))))

    # Advertisements painted on the wall long ago, worn to the brick.
    paint = t.mul(_attribute(t, "paint"), t.mul(brick, _step(t, t.add(t.mul(middle, 0.6), t.mul(each[2], 0.4)), 0.66, 0.4)))
    tone = t.mix_color(t.mul(paint, 0.62), tone, rgba("#b5a684"))

    # A century of soot, washed off where the rain reaches and streaked where a ledge sheds it.
    shelter = _shelter(t, 0.7)
    runs = _runs(t, pos)
    soot = t.mul(_step(t, broad, 0.38, 0.7), 0.42)
    soot = t.add(soot, t.mul(shelter, t.add(0.3, t.mul(_step(t, runs, 0.42, 0.62), 0.6))))
    soot = t.add(soot, t.mul(_step(t, runs, 0.56, 0.7), 0.3))
    foot = t.sub(1.0, _step(t, p[2], WALK_TOP, 1.5))
    damp = t.mul(foot, t.add(0.35, t.mul(middle, 0.9)))
    tone = t.mix_color(t.math("MINIMUM", soot, 0.85), tone, rgba("#15100e"))
    tone = t.mix_color(t.math("MINIMUM", t.mul(damp, 0.8), 0.85), tone, rgba("#120e0b"))
    # Salts bloom pale out of damp brick.
    salt = t.mul(t.mul(_step(t, middle, 0.56, 0.72), _step(t, broad, 0.52, 0.62)), t.sub(1.0, coat))
    tone = t.mix_color(t.mul(salt, 0.35), tone, rgba("#8f8578"))

    wet = t.math("MAXIMUM", _step(t, runs, 0.52, 0.66), damp)
    rough = t.mix_float(t.math("MINIMUM", wet, 1.0), 0.72, 0.34)
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", height)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": rough, "Specular IOR Level": 0.5})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0], bounced=t.mix_color(plaster, t.mix_color(0.4, tint, rgba("#15100e")), rgba("#5c5143")))
    return mat


def trim():
    """Cut stone: washed pale on top, black with soot beneath, its edges knocked about."""
    mat, t = _new("TrimStone")
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    normal = t.separate(geo.outputs["Normal"])
    seed = _attribute(t, "bseed")
    broad = t.noise(pos, 1.7, detail=6.0, roughness=0.6).outputs["Fac"]
    fine = t.noise(pos, 26.0, detail=7.0, roughness=0.66).outputs["Fac"]
    grain = t.noise(pos, 190.0, detail=3.0, roughness=0.6).outputs["Fac"]
    chip = _step(t, t.add(t.mul(_hollow(t, 0.05, inside=True), 1.0), t.mul(t.sub(fine, 0.5), 1.7)), 0.62, 0.7)
    tone = t.ramp(seed, [(0.0, rgba("#a89a80")), (0.35, rgba("#937a62")), (0.6, rgba("#b0a187")), (0.85, rgba("#7d5644")), (1.0, rgba("#a09380"))])
    tone = t.mix_color(t.mul(_step(t, broad, 0.35, 0.7), 0.4), tone, rgba("#4c4138"))
    tone = t.mix_color(t.mul(_step(t, grain, 0.5, 0.75), 0.25), tone, rgba("#b5a78f"))
    washed = _step(t, normal[2], 0.2, 0.8)
    under = _step(t, normal[2], -0.2, -0.8)
    dirt = t.add(t.mul(_shelter(t, 0.5), 0.55), t.add(t.mul(_hollow(t, 0.08), 0.9), t.mul(under, 0.5)))
    dirt = t.add(dirt, t.mul(_step(t, _runs(t, pos, 1.6), 0.5, 0.68), 0.45))
    dirt = t.mul(dirt, t.add(0.6, t.mul(broad, 0.8)))
    tone = t.mix_color(t.mul(t.math("MINIMUM", dirt, 0.92), t.sub(1.0, t.mul(washed, 0.6))), tone, rgba("#14100d"))
    tone = t.mix_color(t.mul(chip, 0.5), tone, rgba("#a4967e"))
    height = t.sub(t.add(t.mul(fine, 0.003), t.mul(grain, 0.0007)), t.mul(chip, 0.006))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", height)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": t.mix_float(washed, 0.62, 0.3), "Specular IOR Level": 0.5})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0], bounced=rgba("#5d5346"))
    return mat


def inside():
    """What is behind the windows, which are too many to light with lamps of their own.
    Each face carries its color in `tint`, how bright its room is in `glow`, and where
    the room's lamp hangs in `lamp`. Faces with `own` set glow by themselves, as
    curtains do with a room behind them."""
    mat, t = _new("Inside")
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    tint = _attribute(t, "tint", "Color")
    glow = _attribute(t, "glow")
    own = _attribute(t, "own")
    lamp = _attribute(t, "lamp", "Vector")
    to = t.node("ShaderNodeVectorMath", operation="SUBTRACT")
    t.set(to, 0, lamp)
    t.set(to, 1, pos)
    far = t.node("ShaderNodeVectorMath", operation="LENGTH")
    t.set(far, 0, to.outputs[0])
    way = t.node("ShaderNodeVectorMath", operation="NORMALIZE")
    t.set(way, 0, to.outputs[0])
    facing = t.node("ShaderNodeVectorMath", operation="DOT_PRODUCT")
    t.set(facing, 0, geo.outputs["Normal"])
    t.set(facing, 1, way.outputs[0])
    facing = facing.outputs["Value"]
    reach = far.outputs["Value"]
    lit = t.math("DIVIDE", t.math("MAXIMUM", facing, 0.0), t.add(0.35, t.mul(reach, reach)))
    open_ = t.sub(1.0, t.mul(_hollow(t, 0.4), 0.85))
    lit = t.mul(t.add(t.mul(lit, 1.1), 0.16), open_)
    folds = t.add(0.3, t.mul(t.mul(facing, facing), 0.7))
    light = t.mul(t.mix_float(own, lit, folds), glow)
    worn = t.noise(pos, 7.0, detail=6.0, roughness=0.65).outputs["Fac"]
    tone = t.mix_color(t.mul(_step(t, worn, 0.4, 0.75), 0.35), tint, rgba("#1c120b"))
    bsdf = t.principled(**{"Base Color": tone, "Roughness": 0.6, "Emission Strength": light})
    warm = t.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY", inputs={0: 1.0})
    t.set(warm, 6, tone)
    t.set(warm, 7, rgba("#ffb266"))
    t.set(bsdf, "Emission Color", warm.outputs[2])
    plain = t.principled(**{"Base Color": tint, "Roughness": 1.0, "Specular IOR Level": 0.0, "Emission Strength": t.mul(glow, t.mix_float(own, 0.35, 0.6))})
    t.set(plain, "Emission Color", tint)
    # The street's own lamps do the lighting. These rooms only have to look lit.
    mat.cycles.emission_sampling = "NONE"
    t.output(bsdf.outputs[0], bounced=plain.outputs[0])
    return mat


def tile():
    """Glazed shopfront tiles, crazed and grimy, with a dark one here and there."""
    mat, t = _new("Tile")
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    p = t.separate(pos)
    along = t.add(p[0], p[1])
    cells = [t.math("DIVIDE", along, 0.105), t.math("DIVIDE", p[2], 0.105)]
    away = [t.sub(0.5, t.abs(t.sub(t.fract(c), 0.5))) for c in cells]
    glaze = _step(t, t.math("MINIMUM", *away), 0.03, 0.07)
    each = t.separate(t.white(t.combine(t.floor(cells[0]), t.floor(cells[1]))).outputs["Color"])
    checker = t.math("FLOORED_MODULO", t.add(t.floor(cells[0]), t.floor(cells[1])), 2.0)
    tone = t.mix_color(checker, rgba("#1d3a34"), rgba("#a59a80"))
    tone = t.mix_color(t.mul(each[0], 0.35), tone, rgba("#2a2520"))
    tone = t.mix_color(glaze, rgba("#17120f"), tone)
    dirt = t.noise(pos, 4.0, detail=6.0, roughness=0.65).outputs["Fac"]
    low = t.sub(1.0, _step(t, p[2], WALK_TOP, 0.75))
    tone = t.mix_color(t.math("MINIMUM", t.add(t.mul(_step(t, dirt, 0.45, 0.7), 0.5), t.mul(low, 0.5)), 0.8), tone, rgba("#15100c"))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", t.add(t.mul(glaze, 0.0025), t.mul(each[1], 0.0008)))
    bsdf = t.principled(**{"Base Color": tone, "Roughness": t.mix_float(glaze, 0.6, 0.14)})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0], bounced=rgba("#3f3f38"))
    return mat


def concrete(name="Concrete"):
    """Weathered cast concrete: pour lines, rain streaks, chips, and grime near the ground."""
    mat, t = _new(name)
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    p = t.separate(pos)
    big = t.noise(pos, 0.9, detail=6.0, roughness=0.6)
    fine = t.noise(pos, 14.0, detail=8.0, roughness=0.7)
    tone = t.ramp(big.outputs["Fac"], [(0.3, rgba("#3c3833")), (0.55, rgba("#55504a")), (0.75, rgba("#625b52"))])
    lines = t.band(t.fract(t.math("DIVIDE", p[2], 0.6)), 0.0, 0.02)
    tone = t.mix_color(t.mul(lines, 0.6), tone, rgba("#24211e"))
    streak = t.noise(t.combine(t.mul(p[0], 5.0), t.mul(p[1], 5.0), t.mul(p[2], 0.15)), 2.5, detail=4.0)
    wet = t.ramp(streak.outputs["Fac"], [(0.45, (0, 0, 0, 1)), (0.72, (1, 1, 1, 1))])
    tone = t.mix_color(t.mul(wet, 0.55), tone, rgba("#16130f"))
    splash = t.mul(t.math("POWER", t.math("DIVIDE", t.sub(1.4, p[2]), 1.4, clamp=True), 1.5), 0.8)
    tone = t.mix_color(t.mul(splash, fine.outputs["Fac"]), tone, rgba("#0f0c0a"))
    chips = t.ramp(fine.outputs["Fac"], [(0.68, (0, 0, 0, 1)), (0.72, (1, 1, 1, 1))])
    tone = t.mix_color(t.mul(chips, 0.5), tone, rgba("#7a7166"))
    rough = t.mix_float(wet, 0.82, 0.38)
    bump = t.node("ShaderNodeBump", inputs={"Strength": 0.25, "Distance": 0.01})
    t.set(bump, "Height", t.add(fine.outputs["Fac"], t.mul(lines, -0.5)))
    bsdf = t.principled(**{"Base Color": tone, "Roughness": rough})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    return mat


def worn(name, coat, metal, *, coat_rough, metal_rough, chips, tarnish, tarnish_amount, coat_metal=0.0, rust=0.5, beads=1.0, size=1.0, foot=0.42, rays=12):
    """Metal under a coat, both weathered: the coat chips along edges, down to
    primer and then bare metal that rusts; dirt fills the hollows; rain beads on
    top. For bare brass or nickel, the coat is the metal itself, with its tarnish.
    A coat with lettering on it is a function that takes the node tree and returns its color.

    The marks suit something the size of the gumball machine; `size` scales them.
    Road dirt climbs to the height `foot`. `rays` is how carefully edges and hollows
    are found; a few are enough for what isn't seen from close by."""
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    normal = t.separate(geo.outputs["Normal"])
    p = t.separate(pos)
    broad = t.noise(pos, 5.0 / size, detail=8.0, roughness=0.62).outputs["Fac"]
    fine = t.noise(pos, 38.0 / size, detail=8.0, roughness=0.68).outputs["Fac"]
    sand = t.noise(pos, 210.0 / size, detail=4.0, roughness=0.65).outputs["Fac"]
    edge = t.node("ShaderNodeAmbientOcclusion", samples=rays, inside=True, only_local=False, inputs={"Distance": 0.016 * size}).outputs["AO"]
    edge = t.sub(1.0, edge)
    hollow = t.node("ShaderNodeAmbientOcclusion", samples=rays, inputs={"Distance": 0.05 * size}).outputs["AO"]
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

    base = coat(t) if callable(coat) else rgba(coat)
    tone = t.mix_color(t.mul(t.ramp(broad, [(0.35, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]), 0.35), base, rgba(tarnish))
    stain = t.add(t.mul(hollow, 1.7), t.mul(t.sub(fine, 0.5), 0.9))
    stain = t.mul(t.ramp(stain, [(0.18, (0, 0, 0, 1)), (0.75, (1, 1, 1, 1))]), tarnish_amount)
    tone = t.mix_color(stain, tone, rgba(tarnish))
    primer = t.mix_color(fine, rgba("#3a2a20"), rgba("#5f4a3a"))
    tone = t.mix_color(chip, tone, primer)
    tone = t.mix_color(bare, tone, rgba(metal))
    tone = t.mix_color(rusted, tone, rust_tone)
    # Rust runs from the chips, and rain draws the dirt down with it.
    run = t.noise(t.combine(t.mul(p[0], 40.0), t.mul(p[1], 40.0), t.mul(p[2], 2.4)), 1.0 / size, detail=5.0, roughness=0.6).outputs["Fac"]
    wall = t.lt(t.abs(normal[2]), 0.5)
    run = t.mul(t.mul(t.ramp(run, [(0.52, (0, 0, 0, 1)), (0.7, (1, 1, 1, 1))]), wall), t.ramp(broad, [(0.4, (0, 0, 0, 1)), (0.6, (1, 1, 1, 1))]))
    tone = t.mix_color(t.mul(run, 0.6 * rust), tone, rgba("#2c130a"))
    # Road dirt splashed up the foot.
    splash = t.mul(t.math("POWER", t.math("DIVIDE", t.sub(foot, p[2]), foot, clamp=True), 1.4), t.ramp(fine, [(0.36, (0, 0, 0, 1)), (0.6, (1, 1, 1, 1))]))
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
    t.output(bsdf.outputs[0], bounced=base)
    return mat


def simple(name, color, roughness=0.5, metallic=0.0, emission=None, strength=0.0):
    mat, t = _new(name)
    inputs = {"Base Color": rgba(color), "Roughness": roughness, "Metallic": metallic}
    if emission is not None:
        inputs["Emission Color"] = rgba(emission)
        inputs["Emission Strength"] = strength
    bsdf = t.principled(**inputs)
    t.output(bsdf.outputs[0])
    return mat


def grimy(name, color, roughness=0.6, metallic=0.0, scale=3.0, dirt="#0c0a09"):
    """A flat color broken up by grime, for painted wood, metal, and canvas."""
    mat, t = _new(name)
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    n = t.noise(pos, scale, detail=6.0, roughness=0.6)
    worn = t.ramp(n.outputs["Fac"], [(0.35, (0, 0, 0, 1)), (0.75, (1, 1, 1, 1))])
    color_out = t.mix_color(t.mul(worn, 0.65), rgba(color), rgba(dirt))
    rough = t.mix_float(worn, roughness, min(1.0, roughness + 0.25))
    bump = t.node("ShaderNodeBump", inputs={"Strength": 0.12, "Distance": 0.01})
    t.set(bump, "Height", n.outputs["Fac"])
    bsdf = t.principled(**{"Base Color": color_out, "Roughness": rough, "Metallic": metallic})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])
    # glTF can't carry the grime's node tree, so export.py uses this color instead.
    mat["flat_color"] = rgba(color)
    return mat


def wood(name, color, plank=0.18):
    """Weathered planks with dark gaps."""
    mat, t = _new(name)
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    p = t.separate(pos)
    across = t.add(t.add(p[0], p[1]), p[2])
    gaps = t.band(t.fract(t.math("DIVIDE", across, plank)), 0.0, 0.06)
    grain = t.noise(t.combine(t.mul(p[0], 0.3), t.mul(p[1], 0.3), t.mul(p[2], 8.0)), 6.0, detail=5.0)
    tone = t.mix_color(t.mul(grain.outputs["Fac"], 0.5), rgba(color), rgba("#140d08"))
    tone = t.mix_color(gaps, tone, rgba("#070504"))
    bsdf = t.principled(**{"Base Color": tone, "Roughness": 0.75})
    t.output(bsdf.outputs[0])
    return mat


def neon(name, color, strength):
    """A glowing glass tube. In the export it becomes an unlit, brightness-driven material."""
    mat, t = _new(name)
    emit = t.node("ShaderNodeEmission", inputs={"Color": rgba(color), "Strength": strength})
    t.output(emit.outputs[0])
    mat.diffuse_color = rgba(color)
    return mat


def canvas(name, a, b):
    """Striped awning cloth, soaked and mildewed. The `Stripes` layout runs along the
    awning and down it, in meters."""
    mat, t = _new(name)
    pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
    along = t.separate(t.node("ShaderNodeUVMap", uv_map="Stripes").outputs[0])
    stripe = t.abs(t.sub(t.fract(t.math("DIVIDE", along[0], 0.42)), 0.5))
    fine = t.noise(pos, 22.0, detail=6.0, roughness=0.65).outputs["Fac"]
    broad = t.noise(pos, 2.2, detail=6.0, roughness=0.6).outputs["Fac"]
    tone = t.mix_color(_step(t, t.add(stripe, t.mul(t.sub(fine, 0.5), 0.02)), 0.245, 0.255), rgba(a), rgba(b))
    tone = t.mix_color(t.mul(_step(t, broad, 0.4, 0.72), 0.5), tone, rgba("#1a1512"))
    # Dirt washes down the slope and gathers in the sags and along the hem.
    streak = t.noise(t.combine(t.mul(along[0], 14.0), t.mul(along[1], 0.8)), 1.0, detail=5.0, roughness=0.6).outputs["Fac"]
    tone = t.mix_color(t.mul(_step(t, streak, 0.5, 0.7), 0.45), tone, rgba("#15110e"))
    mildew = t.mul(_step(t, fine, 0.56, 0.68), _step(t, along[1], 0.7, 1.7))
    tone = t.mix_color(t.mul(mildew, 0.55), tone, rgba("#0f0e0b"))
    weave = t.noise(t.combine(t.mul(along[0], 300.0), t.mul(along[1], 300.0)), 1.0, detail=1.0).outputs["Fac"]
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", t.add(t.mul(weave, 0.0006), t.mul(broad, 0.008)))
    bsdf = t.principled(**{"Base Color": tone, "Roughness": t.mix_float(_step(t, streak, 0.45, 0.65), 0.6, 0.3)})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0], bounced=t.mix_color(0.5, rgba(a), rgba(b)))
    return mat


def tower():
    """Distant skyscrapers: dark masonry and a tight grid of windows, many lit."""
    mat, t = _new("Tower")
    geo = t.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    nrm = t.separate(geo.outputs["Normal"])
    p = t.separate(pos)
    seed = t.node("ShaderNodeAttribute", attribute_name="bseed", attribute_type="GEOMETRY").outputs["Fac"]
    wall = t.lt(t.abs(nrm[2]), 0.5)
    faces_x = t.gt(t.abs(nrm[0]), t.abs(nrm[1]))
    u = t.mix_float(faces_x, p[0], p[1])
    column, floor = t.math("DIVIDE", u, 1.5), t.math("DIVIDE", p[2], 3.1)
    window = t.mul(t.mul(t.band(t.fract(column), 0.3, 0.72), t.band(t.fract(floor), 0.28, 0.76)), wall)
    chance = t.white(t.combine(t.floor(column), t.floor(floor), seed))
    lit = t.ramp(chance.outputs["Value"], [(0.0, (1, 1, 1, 1)), (0.1, (0.45, 0.45, 0.45, 1)), (0.22, (0.12, 0.12, 0.12, 1)), (0.3, (0, 0, 0, 1))])
    hue = t.ramp(t.separate(chance.outputs["Color"])[0], [(0.0, rgba("#ff8a3c")), (0.6, rgba("#ffb868")), (1.0, rgba("#e0b080"))])
    tone = t.ramp(seed, [(0.0, rgba("#1e1916")), (0.5, rgba("#2a221d")), (1.0, rgba("#191719"))])
    color = t.mix_color(window, tone, rgba("#050506"))
    bsdf = t.principled(
        **{"Base Color": color, "Roughness": 0.7, "Emission Color": hue, "Emission Strength": t.mul(t.mul(window, lit), 1.6)}
    )
    t.output(bsdf.outputs[0])
    return mat


def world(strength=1.0):
    """A burning sky: a hot orange band on the horizon, deep red above, smoke, and a
    glow behind the skyline. Below the horizon a warm haze, so fog reads the same."""
    w = bpy.data.worlds.get("Junction") or bpy.data.worlds.new("Junction")
    w.use_nodes = True
    t = Tree.__new__(Tree)
    t.nt = w.node_tree
    t.nt.nodes.clear()
    t.x = 0
    coord = t.node("ShaderNodeTexCoord")
    d = coord.outputs["Generated"]
    s = t.separate(d)
    elev = s[2]
    up = t.math("MAXIMUM", elev, 0.0)
    band = t.ramp(
        up,
        [
            (0.0, rgba("#c8501f")),
            (0.04, rgba("#d2642a")),
            (0.1, rgba("#8a2a18")),
            (0.25, rgba("#4a1812")),
            (0.5, rgba("#24100e")),
            (1.0, rgba("#0e0a10")),
        ],
    )
    gx = t.node("ShaderNodeVectorMath", operation="DOT_PRODUCT")
    t.set(gx, 0, d)
    t.set(gx, 1, SKY_GLOW)
    dot = t.math("MAXIMUM", gx.outputs["Value"], 0.0)
    color = t.mix_color(t.mul(t.math("POWER", dot, 4.0), 0.45), band, rgba("#e0602a"))
    color = t.mix_color(t.mul(t.math("POWER", dot, 18.0), 0.9), color, rgba("#ffb070"))
    # Smoke: layered clouds, flattened toward the horizon, that darken the middle sky.
    lift = t.add(t.math("MAXIMUM", elev, 0.0), 0.25)
    clouds = t.noise(t.combine(t.math("DIVIDE", s[0], lift), t.math("DIVIDE", s[1], lift), 0.0), 1.4, detail=8.0, roughness=0.62)
    smoke = t.ramp(clouds.outputs["Fac"], [(0.38, (0, 0, 0, 1)), (0.68, (1, 1, 1, 1))])
    above = t.ramp(elev, [(0.02, (0, 0, 0, 1)), (0.12, (1, 1, 1, 1))])
    color = t.mix_color(t.mul(t.mul(smoke, above), 0.7), color, rgba("#120808"))
    below = t.ramp(elev, [(-0.2, (1, 1, 1, 1)), (0.0, (0, 0, 0, 1))])
    color = t.mix_color(below, color, rgba("#5a2a18"))
    bg = t.node("ShaderNodeBackground", inputs={"Strength": strength})
    t.set(bg, "Color", color)
    out = t.node("ShaderNodeOutputWorld")
    t.link(bg.outputs[0], out.inputs[0])
    bpy.context.scene.world = w
    return w
