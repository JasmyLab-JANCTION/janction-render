"""JANCTION AI 3D Recipes: how the example file of this recipe, house_walkup.blend, was made.

You do not need this to use the recipe: bring your own .blend. It takes the house of the architecture recipe, adds a slow
camera move and stores the output settings in the file, the way a finished shot is saved:

    blender -b --factory-startup -P recipes/architecture/scene.py -P recipes/your-blend/make_example.py -- house_walkup.blend
"""
import sys

import bpy
from mathutils import Vector

scene = bpy.context.scene
camera = scene.camera
look_at = Vector((0.2, -1.0, 1.15))          # as high as the camera, so the walls stay upright
camera.data.shift_y = 0.105

scene.frame_start, scene.frame_end = 1, 125
for frame, place in ((1, (-14.6, -21.2, 1.15)), (125, (-10.0, -20.1, 1.15))):
    camera.location = place
    camera.rotation_euler = (look_at - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.keyframe_insert("location", frame=frame)
    camera.keyframe_insert("rotation_euler", frame=frame)
scene.frame_set(1)

# The output settings of the shot. The service keeps every one of them with --scene-settings.
scene.render.engine = "CYCLES"
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1920, 804, 100      # 2.39:1
scene.render.fps, scene.render.fps_base = 25, 1.0
scene.cycles.samples, scene.cycles.use_denoising = 96, True
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = "//render/"

# Keep this computer's folder names out of the file (Blender stores the last folder of its file browser).
for screen in bpy.data.screens:
    for space in (sp for area in screen.areas for sp in area.spaces if sp.type == "FILE_BROWSER"):
        if space.params:
            space.params.directory = b"/" * 1000              # overwrite the old name first, then set the real value
            space.params.directory = b"//"

bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--") + 1], compress=True)
