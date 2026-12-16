"""JANCTION Render example 35: open-ocean waves from Blender's Ocean modifier under a low sun (one still).

Reproduce: render_final(scene_url="https://render.janction.jp/samples/ex35_ocean_waves.py",
                        width=1920, height=1080, samples=128)
The Ocean modifier builds a displaced, choppy surface (resolution 14, 40 m tile); the water is a glossy deep-blue
shader with foam-free crests, lit by a low sun against a simple gradient sky. Raise WAVE_SCALE for rougher seas.
"""
import math

import bpy

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 1
WAVE_SCALE = 1.4


def gradient_sky():
    """地平線は明るく、上は濃い青の空（空の写真は使わない）。"""
    world = bpy.data.worlds.new("Sky")
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes["Background"]
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.95, 0.7, 0.45, 1.0)     # 地平線の近く
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.12, 0.28, 0.6, 1.0)     # 上の空
    nt.links.new(coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    return world


scene.world = gradient_sky()

bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, 0))
sea = bpy.context.active_object
sea.name = "Ocean"
ocean = sea.modifiers.new("Ocean", "OCEAN")
ocean.geometry_mode = "GENERATE"
ocean.resolution = 14
ocean.spatial_size = 40
ocean.repeat_x = 4
ocean.repeat_y = 4
ocean.wave_scale = WAVE_SCALE
ocean.choppiness = 1.4
ocean.wind_velocity = 18
ocean.time = 3.0
sea.location = (-80, -20, 0)                      # 4×4 枚の並びをカメラの前に広げる
mat = bpy.data.materials.new("Water")
bsdf = mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.01, 0.05, 0.09, 1.0)
bsdf.inputs["Roughness"].default_value = 0.04
bsdf.inputs["IOR"].default_value = 1.33
bsdf.inputs["Specular IOR Level"].default_value = 0.7
sea.data.materials.append(mat)
bpy.ops.object.shade_smooth()

bpy.ops.object.light_add(type="SUN", location=(0, 60, 10), rotation=(math.radians(82), 0, math.radians(180)))
sun = bpy.context.active_object
sun.data.energy = 4.0
sun.data.angle = math.radians(1.5)
sun.data.color = (1.0, 0.85, 0.65)

bpy.ops.object.camera_add(location=(0, -6, 3.2), rotation=(math.radians(82), 0, 0))
cam = bpy.context.active_object
cam.data.lens = 28
cam.data.clip_end = 1000
scene.camera = cam
