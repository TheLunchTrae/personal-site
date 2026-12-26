"""Where a scene's sources and working files are, and what each quality costs.

A scene is a folder in art/ with a build.py, which models it, and a scene.json,
which tells this pipeline how to bake, render, and export it. docs/3d.md
describes both. Working files go to artifacts/art/<scene>/, which git ignores.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Quality:
    atlas: int  # pixels across an atlas whose share in scene.json is 1
    light: int  # samples per texel of baked light
    panorama: int  # pixels across the backdrop
    render: int  # samples per pixel of a panorama


QUALITIES = {
    "draft": Quality(atlas=1024, light=16, panorama=2048, render=16),
    "full": Quality(atlas=4096, light=32, panorama=4096, render=64),
}


class Workspace:
    def __init__(self, scene):
        self.source = ROOT / "art" / scene
        self.config = json.loads((self.source / "scene.json").read_text())
        self.out = ROOT / "artifacts" / "art" / scene
        self.out.mkdir(parents=True, exist_ok=True)
        self.built = self.out / "scene.blend"
        self.baked = self.out / "baked.blend"

    def folder(self, name):
        path = self.out / name
        path.mkdir(exist_ok=True)
        return path


def open_blend(path):
    """Opens a .blend for CPU rendering in Cycles and returns its scene."""
    bpy.ops.wm.open_mainfile(filepath=str(path))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.resolution_percentage = 100
    return scene


def blender_point(at):
    """A three.js position, Y-up, as Blender's Z-up."""
    x, y, z = at
    return Vector((x, -z, y))


def add_camera(scene, name="Pipeline"):
    camera = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    camera.data.clip_end = 1000
    scene.collection.objects.link(camera)
    scene.camera = camera
    return camera


def aim(camera, shot):
    """Points a camera as a scene.json camera says; fov is vertical, in degrees, as in three.js."""
    camera.location = blender_point(shot["at"])
    direction = blender_point(shot["look"]) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera.data.sensor_fit = "VERTICAL"
    camera.data.lens_unit = "FOV"
    camera.data.angle = math.radians(shot["fov"])
