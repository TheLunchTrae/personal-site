"""Materials for the street's props: weathered timber, canvas and sacking, rubber, rope,
zinc, fruit, and what is painted or chalked on them. It has rained for hours, so tops
are wet, hollows hold dirt, and the road has splashed up what stands on it.

Boards, cloth, and rope carry a "grain" attribute, (along, across, through) in meters,
and a "piece" that tells one from the next; props.py sets both.
"""

import bpy
import materials as M
from nodes import Tree, rgba

GREEN = "#4b8470"  # the truck's coat
BLACK, WHITE = (0, 0, 0, 1), (1, 1, 1, 1)


def _start(name):
    mat = bpy.data.materials.new(name)
    t = Tree(mat)
    geo = t.node("ShaderNodeNewGeometry")
    return mat, t, geo.outputs["Position"], t.separate(geo.outputs["Normal"])


def _fade(t, value, low, high):
    return t.ramp(value, [(low, BLACK), (high, WHITE)])


def _shut_in(t, reach, inside=False):
    """How much a spot is hemmed in by what is within `reach`, or how much it sticks out."""
    open_ = t.node("ShaderNodeAmbientOcclusion", samples=10, inside=inside, inputs={"Distance": reach}).outputs["AO"]
    return t.sub(1.0, open_)


def ink(t, image):
    """The lettering's three inks at a spot."""
    drawn = t.node("ShaderNodeTexImage", interpolation="Linear", extension="CLIP")
    drawn.image = image
    t.set(drawn, "Vector", t.node("ShaderNodeUVMap", uv_map="Print").outputs[0])
    split = t.node("ShaderNodeSeparateColor")
    t.set(split, 0, drawn.outputs["Color"])
    return split.outputs


def lettered(image, coat, *inks, hold=0.62):
    """Paint with lettering on it, for the `coat` of materials.worn. The lettering is
    older and thinner than the paint under it."""

    def paint(t):
        pos = t.node("ShaderNodeNewGeometry").outputs["Position"]
        thin = t.add(t.mul(t.noise(pos, 26.0, detail=8.0, roughness=0.7).outputs["Fac"], 0.6), t.mul(t.noise(pos, 5.0, detail=4.0).outputs["Fac"], 0.4))
        left = t.ramp(thin, [(hold - 0.07, WHITE), (hold, (0.25, 0.25, 0.25, 1))])
        tone = rgba(coat)
        for drawn, color in zip(ink(t, image), inks):
            tone = t.mix_color(t.mul(t.mul(drawn, left), 0.94), tone, rgba(color))
        return tone

    return paint


def _finish(t, tone, rough, height, metallic=0.0, **extra):
    bump = t.node("ShaderNodeBump", inputs={"Strength": 1.0, "Distance": 1.0})
    t.set(bump, "Height", height)
    bsdf = t.principled(**{"Base Color": tone, "Roughness": rough, "Metallic": metallic, **extra})
    t.set(bsdf, "Normal", bump.outputs["Normal"])
    t.output(bsdf.outputs[0])


def timber(name, light, dark, *, paint=None, hold=0.5, wet=0.5, image=None, inks=(), foot=0.35):
    """Sawn boards, gray and split with weather. With `paint`, a coat that has held on
    to a share of about `hold` of them, and with an `image`, stenciled lettering."""
    mat, t, pos, normal = _start(name)
    fiber = t.separate(t.node("ShaderNodeAttribute", attribute_name="grain").outputs["Vector"])
    piece = t.node("ShaderNodeAttribute", attribute_name="piece").outputs["Fac"]
    # The fiber runs along the board; growth rings make long loops across it.
    along = t.add(fiber[0], t.mul(piece, 23.0))
    fine = t.noise(t.combine(t.mul(along, 5.0), t.mul(fiber[1], 190.0), t.mul(fiber[2], 190.0)), 1.0, detail=5.0, roughness=0.65).outputs["Fac"]
    growth = t.noise(t.combine(t.mul(along, 0.9), t.mul(fiber[1], 11.0), t.mul(fiber[2], 11.0)), 1.0, detail=2.0, roughness=0.4).outputs["Fac"]
    ring = t.fract(t.mul(growth, 9.0))
    ring = t.ramp(ring, [(0.0, (0.75, 0.75, 0.75, 1)), (0.6, BLACK), (0.93, WHITE), (1.0, (0.75, 0.75, 0.75, 1))])
    split = _fade(t, t.noise(t.combine(t.mul(along, 2.0), t.mul(fiber[1], 60.0), t.mul(fiber[2], 60.0)), 1.0, detail=3.0).outputs["Fac"], 0.66, 0.7)
    broad = t.noise(pos, 4.0, detail=6.0, roughness=0.6).outputs["Fac"]
    speck = t.noise(pos, 60.0, detail=6.0, roughness=0.7).outputs["Fac"]
    edge = _shut_in(t, 0.008, inside=True)
    hollow = _shut_in(t, 0.07)

    tone = t.mix_color(t.add(t.mul(fine, 0.55), t.mul(ring, 0.4)), rgba(light), rgba(dark))
    tone = t.mix_color(t.mul(piece, 0.42), tone, rgba(dark))
    tone = t.mix_color(t.mul(edge, 0.35), tone, rgba(light))
    bare = 1.0
    height = t.add(t.mul(fine, 0.0011), t.mul(ring, -0.0004))
    if paint is not None:
        flake = t.add(t.add(t.mul(fine, 0.3), t.mul(speck, 0.35)), t.add(t.mul(broad, 0.35), t.mul(edge, 0.32)))
        bare = _fade(t, flake, hold + 0.03, hold + 0.05)
        coat = t.mix_color(t.mul(_fade(t, broad, 0.35, 0.7), 0.4), rgba(paint), t.mix_color(0.6, rgba(paint), rgba(dark)))
        tone = t.mix_color(bare, coat, tone)
        height = t.sub(height, t.mul(bare, 0.0007))
    if image is not None:
        left = t.ramp(t.add(t.mul(speck, 0.6), t.mul(fine, 0.4)), [(0.5, WHITE), (0.62, (0.2, 0.2, 0.2, 1))])
        for drawn, color in zip(ink(t, image), inks):
            tone = t.mix_color(t.mul(t.mul(drawn, left), 0.9), tone, rgba(color))
    tone = t.mix_color(t.mul(split, 0.8), tone, rgba("#0c0806"))
    height = t.sub(height, t.mul(split, 0.002))
    # Wet: dark on top, in runs down the sides, and up from the ground.
    top = _fade(t, normal[2], 0.3, 0.8)
    run = t.noise(t.combine(t.mul(t.separate(pos)[0], 26.0), t.mul(t.separate(pos)[1], 26.0), t.mul(t.separate(pos)[2], 1.6)), 1.0, detail=4.0).outputs["Fac"]
    soaked = t.math("MAXIMUM", t.mul(top, t.add(0.45, t.mul(broad, 0.7))), _fade(t, run, 0.48, 0.64))
    soaked = t.mul(soaked, wet)
    tone = t.mix_color(t.mul(soaked, 0.62), tone, rgba("#0f0906"))
    dirt = t.mul(_fade(t, t.add(hollow, t.mul(t.sub(speck, 0.5), 0.7)), 0.3, 0.85), 0.75)
    tone = t.mix_color(dirt, tone, rgba("#0b0806"))
    tone = _splash(t, tone, pos, speck, foot)
    rough = t.mix_float(bare, 0.42, 0.78)
    rough = t.mix_float(soaked, rough, 0.26)
    rough = t.add(rough, t.mul(t.sub(fine, 0.5), 0.2))
    _finish(t, tone, rough, height)
    return mat


def _splash(t, tone, pos, speck, foot):
    """Road dirt thrown up to the height `foot`."""
    if not foot:
        return tone
    low = t.math("DIVIDE", t.sub(foot, t.separate(pos)[2]), foot, clamp=True)
    return t.mix_color(t.mul(t.mul(t.math("POWER", low, 1.3), _fade(t, speck, 0.34, 0.6)), 0.85), tone, rgba("#17110d"))


def cloth(name, colors, *, thread=420.0, stain="#1a120c", stripes=None, soak=0.6, sheen=0.25, image=None, inks=()):
    """Woven cloth, stained and rained on. `stripes` is the width of the bands that two
    colors make, across the grain."""
    mat, t, pos, normal = _start(name)
    fiber = t.separate(t.node("ShaderNodeAttribute", attribute_name="grain").outputs["Vector"])
    broad = t.noise(pos, 3.2, detail=7.0, roughness=0.62).outputs["Fac"]
    speck = t.noise(pos, 45.0, detail=6.0, roughness=0.7).outputs["Fac"]
    warp = t.math("SINE", t.mul(fiber[0], thread * 3.1))
    weft = t.math("SINE", t.mul(fiber[1], thread * 3.1))
    weave = t.mul(t.add(t.mul(warp, weft), 1.0), 0.5)
    slub = t.noise(t.combine(t.mul(fiber[0], 14.0), t.mul(fiber[1], 260.0), 0.0), 1.0, detail=3.0).outputs["Fac"]
    tone = rgba(colors[0])
    if stripes is not None:
        wander = t.mul(t.sub(speck, 0.5), 0.006)
        band = _fade(t, t.abs(t.sub(t.fract(t.math("DIVIDE", t.add(fiber[1], wander), stripes * 2)), 0.5)), 0.24, 0.26)
        tone = t.mix_color(band, rgba(colors[0]), rgba(colors[1]))
    if image is not None:
        left = t.ramp(speck, [(0.5, WHITE), (0.68, (0.15, 0.15, 0.15, 1))])
        for drawn, color in zip(ink(t, image), inks):
            tone = t.mix_color(t.mul(t.mul(drawn, left), 0.85), tone, rgba(color))
    tone = t.mix_color(t.mul(slub, 0.4), tone, rgba(stain))
    tone = t.mix_color(t.mul(_fade(t, t.add(t.mul(broad, 0.7), t.mul(speck, 0.3)), 0.42, 0.66), 0.6), tone, rgba(stain))
    hollow = _shut_in(t, 0.06)
    tone = t.mix_color(t.mul(_fade(t, hollow, 0.25, 0.85), 0.7), tone, rgba("#0d0906"))
    damp = t.mul(_fade(t, t.add(t.mul(broad, 0.8), t.mul(_fade(t, normal[2], 0.0, 0.9), 0.25)), 0.35, 0.62), soak)
    tone = t.mix_color(t.mul(damp, 0.45), tone, rgba("#100b08"))
    rough = t.mix_float(damp, 0.9, 0.62)
    height = t.add(t.mul(weave, 0.0002), t.add(t.mul(slub, 0.0005), t.mul(speck, 0.0006)))
    _finish(t, tone, rough, height, **{"Sheen Weight": sheen, "Specular IOR Level": 0.25})
    return mat


def leather(name, color):
    """Seat hide, cracked and shiny where it is sat on."""
    mat, t, pos, normal = _start(name)
    crack = t.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE", inputs={"Scale": 70.0})
    t.set(crack, "Vector", pos)
    crack = t.ramp(crack.outputs["Distance"], [(0.0, WHITE), (0.09, BLACK)])
    broad = t.noise(pos, 6.0, detail=6.0).outputs["Fac"]
    tone = t.mix_color(t.mul(broad, 0.6), rgba(color), rgba("#120a07"))
    tone = t.mix_color(t.mul(crack, 0.4), tone, rgba("#0a0605"))
    tone = t.mix_color(t.mul(_shut_in(t, 0.06), 0.8), tone, rgba("#080504"))
    _finish(t, tone, t.mix_float(broad, 0.3, 0.6), t.mul(crack, -0.0006))
    return mat


def rubber(name="Tire", tone="#1c1a19"):
    """Tires: gray with age, brown with the road, and wet."""
    mat, t, pos, normal = _start(name)
    broad = t.noise(pos, 8.0, detail=6.0, roughness=0.65).outputs["Fac"]
    speck = t.noise(pos, 70.0, detail=6.0, roughness=0.7).outputs["Fac"]
    hollow = _shut_in(t, 0.03)
    color = t.mix_color(broad, rgba(tone), rgba("#2e2b28"))
    mud = t.math("MAXIMUM", _fade(t, t.add(hollow, t.mul(t.sub(speck, 0.5), 1.0)), 0.3, 0.7), _fade(t, t.add(t.mul(broad, 0.6), t.mul(speck, 0.4)), 0.52, 0.62))
    color = t.mix_color(t.mul(mud, 0.8), color, rgba("#3b2f25"))
    rough = t.mix_float(mud, 0.36, 0.8)
    _finish(t, color, rough, t.add(t.mul(speck, 0.0006), t.mul(mud, 0.0005)), **{"Specular IOR Level": 0.4})
    return mat


def hemp(name="Hemp", color="#7d6646"):
    """Rope: three strands, drawn along its grain."""
    mat, t, pos, normal = _start(name)
    fiber = t.separate(t.node("ShaderNodeAttribute", attribute_name="grain").outputs["Vector"])
    lay = t.fract(t.add(t.math("DIVIDE", fiber[0], 0.022), t.mul(fiber[1], 3.0)))
    groove = t.ramp(lay, [(0.0, WHITE), (0.28, BLACK), (0.72, BLACK), (1.0, WHITE)])
    speck = t.noise(pos, 90.0, detail=5.0, roughness=0.7).outputs["Fac"]
    tone = t.mix_color(t.mul(speck, 0.7), rgba(color), rgba("#2a1d12"))
    tone = t.mix_color(t.mul(groove, 0.8), tone, rgba("#120b07"))
    tone = t.mix_color(t.mul(_shut_in(t, 0.04), 0.5), tone, rgba("#0d0906"))
    _finish(t, tone, 0.7, t.mul(groove, -0.002))
    return mat


def zinc(name="Zinc", foot=0.5):
    """Galvanized sheet: a dull patchwork of crystals, gone white where water sits and
    rusty where the zinc has worn through."""
    mat, t, pos, normal = _start(name)
    p = t.separate(pos)
    cell = t.node("ShaderNodeTexVoronoi", feature="F1", inputs={"Scale": 85.0})
    t.set(cell, "Vector", pos)
    crystal = t.separate(cell.outputs["Color"])[0]
    broad = t.noise(pos, 4.5, detail=7.0, roughness=0.62).outputs["Fac"]
    speck = t.noise(pos, 60.0, detail=6.0, roughness=0.7).outputs["Fac"]
    run = t.noise(t.combine(t.mul(p[0], 24.0), t.mul(p[1], 24.0), t.mul(p[2], 1.8)), 1.0, detail=5.0, roughness=0.6).outputs["Fac"]
    edge = _shut_in(t, 0.012, inside=True)
    hollow = _shut_in(t, 0.05)
    tone = t.mix_color(crystal, rgba("#6f716f"), rgba("#868782"))
    chalk = t.mul(_fade(t, t.add(t.mul(run, 0.6), t.mul(broad, 0.4)), 0.5, 0.64), 0.55)
    tone = t.mix_color(chalk, tone, rgba("#a19c90"))
    low = t.math("DIVIDE", t.sub(foot, p[2]), foot, clamp=True)
    worn = t.add(t.add(t.mul(broad, 0.5), t.mul(speck, 0.35)), t.add(t.mul(edge, 0.12), t.add(t.mul(low, 0.12), t.mul(hollow, 0.1))))
    rust = _fade(t, worn, 0.55, 0.62)
    tone = t.mix_color(rust, tone, t.ramp(speck, [(0.35, rgba("#24100a")), (0.5, rgba("#5a270f")), (0.65, rgba("#8a4a1f"))]))
    streak = t.mul(_fade(t, run, 0.53, 0.68), _fade(t, broad, 0.42, 0.6))
    tone = t.mix_color(t.mul(streak, 0.55), tone, rgba("#3a1c0f"))
    dirt = t.mul(_fade(t, t.add(hollow, t.mul(t.sub(speck, 0.5), 0.6)), 0.25, 0.8), 0.75)
    tone = t.mix_color(dirt, tone, rgba("#14100d"))
    tone = _splash(t, tone, pos, speck, foot)
    dull = t.math("MAXIMUM", t.math("MAXIMUM", rust, dirt), chalk)
    # Zinc this old is more gray film than mirror.
    metallic = t.mul(t.sub(1.0, dull), 0.55)
    rough = t.mix_float(dull, t.mix_float(crystal, 0.34, 0.46), 0.7)
    _finish(t, tone, rough, t.add(t.mul(speck, 0.0004), t.mul(rust, t.mul(speck, 0.001))), metallic)
    return mat


def fruit(name="Fruit"):
    """The skin of whatever fruit a vertex's "tint" colors, with rain on it. The tint's
    alpha is how waxy it is."""
    mat, t, pos, normal = _start(name)
    tint = t.node("ShaderNodeAttribute", attribute_name="tint")
    speck = t.noise(pos, 130.0, detail=4.0, roughness=0.7).outputs["Fac"]
    broad = t.noise(pos, 24.0, detail=4.0).outputs["Fac"]
    tone = t.mix_color(t.mul(_fade(t, broad, 0.45, 0.75), 0.35), tint.outputs["Color"], rgba("#2a1206"))
    tone = t.mix_color(t.mul(_fade(t, speck, 0.6, 0.66), 0.35), tone, rgba("#d8b070"))
    tone = t.mix_color(t.mul(_shut_in(t, 0.03), 0.6), tone, rgba("#080402"))
    rough = t.mix_float(tint.outputs["Alpha"], 0.6, 0.2)
    _finish(t, tone, rough, t.mul(speck, 0.0004), **{"Subsurface Weight": 0.0})
    return mat


def slate(name, image, inks, ground="#22262a"):
    """A chalkboard: rubbed gray with old chalk, and the day's writing on it, which the
    rain has started on."""
    mat, t, pos, normal = _start(name)
    p = t.separate(pos)
    smear = t.noise(t.combine(t.mul(p[0], 3.0), t.mul(p[1], 3.0), t.mul(p[2], 7.0)), 1.6, detail=6.0, roughness=0.62).outputs["Fac"]
    grit = t.noise(pos, 170.0, detail=4.0, roughness=0.7).outputs["Fac"]
    run = t.noise(t.combine(t.mul(p[0], 40.0), t.mul(p[1], 40.0), t.mul(p[2], 0.9)), 1.0, detail=3.0).outputs["Fac"]
    tone = t.mix_color(t.mul(_fade(t, smear, 0.4, 0.75), 0.3), rgba(ground), rgba("#8a8880"))
    left = t.mul(t.ramp(grit, [(0.38, WHITE), (0.7, (0.3, 0.3, 0.3, 1))]), t.ramp(run, [(0.56, WHITE), (0.68, (0.25, 0.25, 0.25, 1))]))
    for drawn, color in zip(ink(t, image), inks):
        tone = t.mix_color(t.mul(drawn, left), tone, rgba(color))
    wet = _fade(t, run, 0.52, 0.62)
    tone = t.mix_color(t.mul(wet, 0.22), tone, rgba("#0a0a0b"))
    _finish(t, tone, t.mix_float(wet, 0.62, 0.22), t.mul(grit, 0.0002))
    return mat


def card(name, image, paper, inks, strength=0.0, rubbed=0.6):
    """Printed card or enameled tin, its ink `rubbed` in specks. With `strength`, it is
    lit from behind."""
    mat, t, pos, normal = _start(name)
    blotch = t.noise(pos, 9.0, detail=7.0, roughness=0.65).outputs["Fac"]
    speck = t.noise(pos, 80.0, detail=6.0, roughness=0.7).outputs["Fac"]
    tone = rgba(paper)
    for drawn, color in zip(ink(t, image), inks):
        tone = t.mix_color(t.mul(drawn, t.ramp(speck, [(0.52, WHITE), (0.7, (1 - rubbed,) * 3 + (1,))])), tone, rgba(color))
    aged = t.mix_color(t.mul(_fade(t, t.add(t.mul(blotch, 0.7), t.mul(speck, 0.3)), 0.42, 0.68), 0.55), tone, rgba("#3a2917"))
    extra = {}
    if strength:
        extra = {"Emission Color": aged, "Emission Strength": t.mul(t.mix_float(blotch, 1.3, 0.6), strength)}
    _finish(t, aged, t.mix_float(blotch, 0.35, 0.65), t.mul(speck, 0.0003), **extra)
    return mat


def palette(lettering, lamp_glass):
    """The materials the props share, by name. `lettering` is a props.Lettering, which the
    props draw their words into as they are built."""
    page = lettering.image
    return {
        "lettering": lettering,
        "lampglass": lamp_glass,
        "cast_iron": M.worn("PostIron", "#2c3a34", "#5d5854", coat_rough=0.34, metal_rough=0.45, chips=-0.2, tarnish="#0f1210", tarnish_amount=0.7, rust=1.0, size=1.8, foot=0.7),
        "hoop": M.worn("HoopIron", "#4a4440", "#5c544c", coat_rough=0.42, metal_rough=0.45, chips=-0.3, tarnish="#24160e", tarnish_amount=0.9, coat_metal=0.6, rust=1.0, size=1.5),
        "soot": M.simple("Soot", "#060505", 0.8),
        "zinc": zinc(),
        "newsprint": cloth("Newsprint", ["#8c8570"], stain="#3d3424", sheen=0.0),
        "oak": timber("Oak", "#6f4f33", "#2c1c11", wet=0.6),
        "crate": timber("CrateWood", "#8a6a45", "#3c2817", wet=0.5, image=page, inks=("#1a120d", "#6a1c14")),
        "burlap": cloth("Burlap", ["#80705a"], stain="#2c1f13", thread=260.0, image=page, inks=("#23262e", "#5a1a14")),
        "hemp": hemp(),
        "cafe_wood": timber("CafeWood", "#7a5a3a", "#2f1f14", paint="#7c2f22", hold=0.5),
        "slate": slate("Slate", page, ("#cfcabb", "#d6a94e")),
            # The truck: a faded green that still reads as green under warm lamps.
        "body": M.worn("TruckPaint", GREEN, "#6b645c", coat_rough=0.2, metal_rough=0.42, chips=0.08, tarnish="#15211d", tarnish_amount=0.6, rust=0.9, size=2.6, foot=0.8),
        "door": M.worn("TruckDoor", lettered(page, GREEN, "#d9cba4"), "#6b645c", coat_rough=0.2, metal_rough=0.42, chips=0.08, tarnish="#15211d", tarnish_amount=0.6, rust=0.9, size=2.6, foot=0.8),
        # Thin sheet is all edge to the wear, so its paint holds on better.
        "body_thin": M.worn("TruckTrimPaint", GREEN, "#6b645c", coat_rough=0.2, metal_rough=0.42, chips=-0.42, tarnish="#15211d", tarnish_amount=0.7, rust=0.9, size=2.0, foot=0.8),
        "fender": M.worn("FenderPaint", "#294a42", "#6b645c", coat_rough=0.18, metal_rough=0.42, chips=-0.5, tarnish="#0e1413", tarnish_amount=0.7, rust=1.0, size=2.6, foot=0.9),
        "wheel": M.worn("WheelPaint", "#b3a78a", "#6b645c", coat_rough=0.3, metal_rough=0.45, chips=0.0, tarnish="#3a2c1c", tarnish_amount=0.85, rust=1.0, size=1.8, foot=0.8),
        "chrome": M.worn("TruckChrome", "#b9b4aa", "#d8d2c8", coat_rough=0.16, metal_rough=0.14, chips=0.18, tarnish="#2a241e", tarnish_amount=0.7, coat_metal=1.0, rust=0.5, size=1.6),
        "chrome_thin": M.worn("TruckTrimChrome", "#b9b4aa", "#8a7f70", coat_rough=0.16, metal_rough=0.3, chips=-0.42, tarnish="#2a241e", tarnish_amount=0.75, coat_metal=1.0, rust=0.8, size=1.6),
        "bumper": M.worn("BumperChrome", "#b0aba2", "#6b5a4a", coat_rough=0.17, metal_rough=0.45, chips=-0.4, tarnish="#2a211a", tarnish_amount=0.8, coat_metal=1.0, rust=1.1, size=2.2),
        "chassis": M.worn("Chassis", "#1b1a1a", "#4a443e", coat_rough=0.45, metal_rough=0.5, chips=0.24, tarnish="#1f1712", tarnish_amount=0.9, rust=1.1, size=2.4, foot=1.0),
        "lining": M.worn("CabLining", "#3d443c", "#5f5850", coat_rough=0.45, metal_rough=0.5, chips=0.05, tarnish="#1a1a16", tarnish_amount=0.6, rust=0.3, size=2.4, beads=0.0),
        "plate": M.worn("NumberPlate", lettered(page, "#a8873c", "#17120d", hold=0.7), "#6b645c", coat_rough=0.3, metal_rough=0.4, chips=-0.75, tarnish="#3a2a14", tarnish_amount=0.6, rust=0.8),
        "tire": rubber(),
        "tread": rubber("StepRubber", "#161514"),
        "bakelite": M.simple("Bakelite", "#120d0b", 0.25),
        "seat": leather("SeatHide", "#5a2a1a"),
        "dial": M.simple("Dial", "#d8c79a", 0.3, 0.0, "#ffbf72", 0.25),
        "tail_glass": M.simple("TailGlass", "#5a0a05", 0.15, 0.0, "#ff1606", 0.9),
        "headlamp": M.neon("Headlamp", "#ffe2b0", 20.0),
        "window": M.simple("PropWindow", "#101312", 0.05),
        "deck": timber("DeckWood", "#7a5d41", "#2f2015", wet=0.75, foot=0.0),
        "stake": timber("StakeWood", "#7a5d41", "#2f2015", paint=GREEN, hold=0.5, wet=0.5, foot=0.0),
        "tarp": cloth("Tarpaulin", ["#6f6a4c"], stain="#231d12", soak=0.8, sheen=0.1),
            # The barrow.
        "cart_paint": timber("CartPaint", "#7a5d41", "#2f2015", paint="#2f5c3a", hold=0.56, wet=0.45, image=page, inks=("#e0d0a4", "#c98f34")),
        "cart_paint_plain": timber("CartFrame", "#7a5d41", "#2f2015", paint="#2f5c3a", hold=0.52, wet=0.45),
        "cart_wood": timber("CartWood", "#7d5f42", "#33220f", wet=0.55),
        "cart_wheel": timber("CartWheel", "#7a5d41", "#2f2015", paint="#a8321f", hold=0.53, wet=0.45, foot=0.6),
        "cart_sign": timber("CartSign", "#7a5d41", "#2f2015", paint="#7c1f18", hold=0.6, wet=0.4, image=page, inks=("#ead9ae", "#d29a3a")),
        "canopy_cloth": cloth("CanopyCloth", ["#9c2b1f", "#cdbb92"], stripes=0.2, soak=0.6),
        "price_card": card("PriceCard", page, "#d9caa0", ("#1d1512", "#8c1a14")),
        "scale_brass": M.worn("ScaleBrass", "#b07c34", "#e2b468", coat_rough=0.25, metal_rough=0.16, chips=-0.4, tarnish="#2c2010", tarnish_amount=0.75, coat_metal=1.0, rust=0.0),
        "lantern_tin": M.worn("LanternTin", "#7a2418", "#77706a", coat_rough=0.3, metal_rough=0.4, chips=-0.35, tarnish="#1a0c08", tarnish_amount=0.7, rust=0.8),
        "flame": M.simple("LanternFlame", "#ffb45a", 0.5, 0.0, "#ff9a3c", 60.0),
        "fruit": fruit(),
        # The telephone booth.
        "booth_paint": timber("BoothPaint", "#7a5d41", "#2f2015", paint="#7d2015", hold=0.565, wet=0.4, foot=0.5),
        "booth_varnish": timber("BoothVarnish", "#8a5a30", "#3a2212", wet=0.3, foot=0.0),
        "booth_boards": timber("BoothBoards", "#7a5d41", "#2f2015", paint="#b3a27c", hold=0.58, wet=0.15, foot=0.5),
        "booth_inside": M.worn("BoothCeiling", "#b8a47c", "#77706a", coat_rough=0.4, metal_rough=0.4, chips=-0.3, tarnish="#5b4a30", tarnish_amount=0.7, rust=0.2, beads=0.0),
        "booth_sign": card("BoothSignGlass", page, "#ffe2ac", ("#1c0704",), strength=5.0, rubbed=0.1),
        "booth_lamp": M.simple("BoothLamp", "#ffe6b8", 0.3, 0.0, "#ffd9a0", 12.0),
        "phone_black": M.worn("PhoneEnamel", "#1a1817", "#8a8278", coat_rough=0.18, metal_rough=0.3, chips=0.05, tarnish="#0a0908", tarnish_amount=0.5, rust=0.1, beads=0.0),
    }
