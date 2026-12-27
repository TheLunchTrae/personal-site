"""Renders the panoramas a web scene draws around its baked geometry.

blender-python panorama.py <scene> <draft|full>

All are equirectangular and centered on three.js's +X, as three.js expects,
and each is rendered from the fixed point scene.json gives it:

- The environments: everything but the tags in "hide", for live reflections.
- backdrop.png: the sky and the meshes tagged Backdrop. Its distances are
  fogged the way the web scene fogs the baked geometry, so the two meet
  without a seam: toward the same soft sky, mixed in the same display colors
  (after AgX, sRGB encoded, which keeps dark silhouettes dark through the
  haze). Past the baked geometry the air thickens by "haze" for each meter, so
  what is far off sinks into the sky.
- sky.png: the sky alone, small and soft, which the web scene fogs toward.
"""

import math
import sys

import bpy
import numpy as np
import workspace

space = workspace.Workspace(sys.argv[1])
quality = workspace.QUALITIES[sys.argv[2]]
out_dir = space.folder("panoramas")
scene = workspace.open_blend(space.built)
camera = workspace.add_camera(scene)
camera.data.type = "PANO"
camera.data.panorama_type = "EQUIRECTANGULAR"
camera.rotation_euler = (math.pi / 2, 0, -math.pi / 2)


def show(predicate):
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            bake = obj.get("bake")
            obj.hide_render = bake == "LiveOnly" or not predicate(bake)


def set_look(transform, look):
    scene.view_settings.view_transform = transform
    scene.view_settings.look = look


def render_exr(name, size, samples, denoise):
    scene.render.resolution_x, scene.render.resolution_y = size, size // 2
    scene.cycles.samples = samples
    scene.cycles.use_denoising = denoise
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"
    scene.render.filepath = str(out_dir / f"{name}.exr")
    bpy.ops.render.render(write_still=True)
    print(f"rendered {name} at {size}px, {samples} samples", flush=True)
    img = bpy.data.images.load(scene.render.filepath)
    pixels = np.empty(size * (size // 2) * 4, dtype=np.float32)
    img.pixels.foreach_get(pixels)
    return pixels.reshape(size // 2, size, 4)


def save_png(name, rgba, depth="8"):
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(name, w, h, float_buffer=True, alpha=False)
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = depth
    scene.render.image_settings.color_mode = "RGB"
    path = str(out_dir / f"{name}.png")
    img.save_render(path, scene=scene)
    return path


def encode(rgb):
    """Linear to sRGB, as three.js's sRGBTransferOETF."""
    rgb = np.maximum(rgb, 0.0)
    return np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055)


def decode(rgb):
    """sRGB to linear, as three.js's sRGBTransferEOTF."""
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def displayed(name, rgba):
    """rgba as the web sees it: through AgX, then decoded from sRGB to linear."""
    h, w = rgba.shape[:2]
    img = bpy.data.images.load(save_png(name, rgba, depth="16"))
    img.colorspace_settings.name = "Non-Color"
    raw = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(raw)
    raw = raw.reshape(h, w, 4)
    raw[..., :3] = decode(raw[..., :3])
    return raw


def soft_sky(sky):
    """The sky small and blurred, as sky.webp: what the web fogs toward."""
    step = sky.shape[1] // 512
    small = sky[::step, ::step].copy()
    for _ in range(3):
        small[:, :, :3] = (np.roll(small[:, :, :3], 1, 1) + small[:, :, :3] * 2 + np.roll(small[:, :, :3], -1, 1)) / 4
        small[1:-1, :, :3] = (small[:-2, :, :3] + small[1:-1, :, :3] * 2 + small[2:, :, :3]) / 4
    return small


def upsample(small, w, h):
    """Bilinear, wrapping around in longitude, as the web samples sky.webp."""
    sh, sw = small.shape[:2]
    x = (np.arange(w) + 0.5) * sw / w - 0.5
    y = np.clip((np.arange(h) + 0.5) * sh / h - 0.5, 0, sh - 1)
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    fx = (x - x0)[None, :, None]
    fy = (y - y0)[:, None, None]
    x0 %= sw
    x1 = (x0 + 1) % sw
    y1 = np.minimum(y0 + 1, sh - 1)
    top = small[y0][:, x0] * (1 - fx) + small[y0][:, x1] * fx
    bottom = small[y1][:, x0] * (1 - fx) + small[y1][:, x1] * fx
    return top * (1 - fy) + bottom * fy


def distances(width):
    """How far each pixel's surface is, through an emission override; zero is the sky."""
    mat = bpy.data.materials.new("Distance")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    view = nodes.new("ShaderNodeCameraData")
    emit = nodes.new("ShaderNodeEmission")
    links.new(view.outputs["View Distance"], emit.inputs["Color"])
    links.new(emit.outputs[0], nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
    world, scene.world = scene.world, None
    lights = [o for o in bpy.data.objects if o.type == "LIGHT"]
    for light in lights:
        light.hide_render = True
    # A box filter a hair wide, so edge pixels take one surface's distance
    # rather than averaging it with the sky's zero, which fogs them too little.
    filter_width, scene.cycles.filter_width = scene.cycles.filter_width, 0.01
    scene.view_layers[0].material_override = mat
    depth = render_exr("backdrop-distance", width, 4, False)[..., 0]
    scene.view_layers[0].material_override = None
    scene.cycles.filter_width = filter_width
    scene.world = world
    for light in lights:
        light.hide_render = False
    return depth


def render_backdrop(backdrop):
    width = quality.panorama
    camera.location = workspace.blender_point(backdrop["from"])
    show(lambda tag: False)
    sky = render_exr("sky", width, 8, True)
    show(lambda tag: tag == "Backdrop")
    color = render_exr("backdrop", width, quality.render, True)
    depth = distances(width)
    small = soft_sky(sky)
    save_png("sky", small)
    soft = upsample(displayed("sky-soft", small), width, width // 2)
    result = displayed("backdrop-color", color)
    # The sky has no surface, so it stays as rendered, clouds and all.
    fog = backdrop["fog"]
    amount = np.where(depth > 0.01, 1.0 - (1.0 - np.minimum(1.0 - np.exp(-((fog["density"] * depth) ** 2)), fog["max"])) * np.exp(-backdrop["haze"] * depth), 0.0)[..., None]
    result[..., :3] = decode(encode(result[..., :3]) * (1.0 - amount) + encode(soft[..., :3]) * amount)
    result[..., 3] = 1.0
    # The mix is already display color: write it with only the sRGB encoding.
    set_look("Standard", "None")
    save_png("backdrop", result)
    set_look("AgX", space.config["look"])


set_look("AgX", space.config["look"])
for name, environment in space.config["environments"].items():
    show(lambda tag, hide=tuple(environment["hide"]): tag not in hide)
    camera.location = workspace.blender_point(environment["from"])
    save_png(name, render_exr(name, 1024, quality.render, True))
if "backdrop" in space.config:
    render_backdrop(space.config["backdrop"])
