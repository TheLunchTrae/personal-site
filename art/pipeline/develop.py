"""Turns bake.py's float bakes into the images the web scene draws.

blender-python develop.py <scene> [atlas...]

- <atlas>.png: the light, denoised with OpenImageDenoise and given the scene's
  AgX look, so the web scene shows it as it is.
- <atlas>_surface.png: roughness in red and green, and the square root of
  reflectance in blue, so that a dark dielectric keeps its steps in 8 bits. For
  the atlases that scene.json lists under close, red is how open each spot is.
- <atlas>_normal.png: bumps, for the atlases that scene.json lists under bumps.
- <atlas>_tint.png: reflectance in color, for those listed under metals.
"""

import sys

import bpy
import numpy as np
import workspace


def load(path, data=False):
    img = bpy.data.images.load(str(path))
    if data:
        img.colorspace_settings.name = "Non-Color"
    return img


def denoised(scene, light, albedo, normal):
    """Runs the light through the compositor's Denoise node; albedo and normals keep its detail."""
    tree = bpy.data.node_groups.new("Denoise", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    denoise = tree.nodes.new("CompositorNodeDenoise")
    out = tree.nodes.new("NodeGroupOutput")
    for img, socket in ((light, "Image"), (albedo, "Albedo"), (normal, "Normal")):
        source = tree.nodes.new("CompositorNodeImage")
        source.image = img
        tree.links.new(source.outputs["Image"], denoise.inputs[socket])
    tree.links.new(denoise.outputs["Image"], out.inputs[0])
    scene.compositing_node_group = tree
    scene.render.resolution_x, scene.render.resolution_y = light.size
    bpy.ops.render.render()
    return bpy.data.images["Render Result"]


def channels(path):
    """A bake's pixels, as rows from the bottom up."""
    img = load(path, data=True)
    pixels = np.empty(len(img.pixels), dtype=np.float32)
    img.pixels.foreach_get(pixels)
    return pixels.reshape(img.size[1], img.size[0], -1)


def save_data(pixels, path):
    h, w, _ = pixels.shape
    img = bpy.data.images.new(path.stem, w, h, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(pixels.ravel())
    img.filepath_raw = str(path)
    img.file_format = "PNG"
    img.save()


def surface(roughness, reflectance, openness=None):
    pixels = roughness.copy()
    if openness is not None:
        pixels[..., 0] = openness[..., 0]
    pixels[..., 2] = np.sqrt(np.clip(reflectance[..., 0], 0, 1))
    return pixels


def srgb(rgb):
    return np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.maximum(rgb, 1e-6) ** (1 / 2.4) - 0.055)


def main():
    space = workspace.Workspace(sys.argv[1])
    bakes = space.folder("bake")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    # The render only runs the compositor: an empty scene at one sample. On
    # the GPU, its default, the compositor needs EGL, which cloud sessions lack.
    scene.render.engine = "CYCLES"
    scene.render.compositor_device = "CPU"
    scene.cycles.samples = 1
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = space.config["look"]
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.collection.objects.link(bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera")))
    scene.camera = bpy.data.objects["Camera"]
    for name in sys.argv[2:] or space.config["atlases"]:
        result = denoised(scene, load(bakes / f"{name}.exr"), load(bakes / f"{name}_albedo.exr"), load(bakes / f"{name}_normal.exr", data=True))
        result.save_render(str(bakes / f"{name}.png"), scene=scene)
        openness = channels(bakes / f"{name}_open.exr") if name in space.config["close"] else None
        save_data(surface(channels(bakes / f"{name}_roughness.exr"), channels(bakes / f"{name}_reflectance.exr"), openness), bakes / f"{name}_surface.png")
        if name in space.config["bumps"]:
            save_data(channels(bakes / f"{name}_normal.exr"), bakes / f"{name}_normal.png")
        if name in space.config["metals"]:
            tint = channels(bakes / f"{name}_reflectance.exr")
            tint[..., :3] = srgb(np.clip(tint[..., :3], 0, 1))
            save_data(tint, bakes / f"{name}_tint.png")
        # At full size, an atlas's images take gigabytes, so they go before the next one's load.
        scene.compositing_node_group = None
        bpy.data.batch_remove([*bpy.data.node_groups, *(img for img in bpy.data.images if img.type == "IMAGE")])
        print("developed", name, flush=True)


main()
