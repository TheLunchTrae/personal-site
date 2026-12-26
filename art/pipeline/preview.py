"""Renders a built scene from its scene.json cameras, small and cheap, to check before a bake.

blender-python preview.py <scene> [camera...]
"""

import sys

import workspace

space = workspace.Workspace(sys.argv[1])
cameras = space.config["cameras"]
scene = workspace.open_blend(space.built)
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 640, 360
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = space.config["look"]
camera = workspace.add_camera(scene)
out = space.folder("preview")
for name in sys.argv[2:] or cameras:
    workspace.aim(camera, cameras[name])
    scene.render.filepath = str(out / f"{name}.png")
    workspace.bpy.ops.render.render(write_still=True)
    print("rendered", scene.render.filepath, flush=True)
