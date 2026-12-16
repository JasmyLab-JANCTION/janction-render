"""JANCTION Render example 34: a neon sign on a dark wall at night, glowing tubes reflected in a wet floor (one still).

Reproduce: render_final(scene_url="https://render.janction.jp/samples/ex34_neon_sign.py",
                        width=1920, height=1080, samples=128)
The tubes are text curves turned into round tubes (bevel on the outline, no fill) with a strong emission;
each colour also gets an area light behind it so the wall and floor pick up the glow. Change LINES for your words.
"""
import math

import bpy

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 1
LINES = [("OPEN", (1.0, 0.15, 0.55), 1.15, 1.9), ("24/7", (0.1, 0.85, 1.0), 0.75, 0.75)]   # 文字・色・大きさ・高さ


def material(name, color, roughness=0.5, emission=0.0):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission
    return mat


world = bpy.data.worlds.new("Night")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.005, 0.006, 0.012, 1.0)
scene.world = world

bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0.3, 3), rotation=(math.radians(90), 0, 0))
wall = bpy.context.active_object
wall.name = "Wall"
wall.data.materials.append(material("Wall", (0.05, 0.055, 0.07), roughness=0.8))
bpy.ops.mesh.primitive_plane_add(size=12, location=(0, -5.7, 0))
floor = bpy.context.active_object
floor.name = "WetFloor"
floor.data.materials.append(material("WetFloor", (0.02, 0.02, 0.025), roughness=0.08))

for i, (text, color, size, z) in enumerate(LINES):
    curve = bpy.data.curves.new(f"Neon{i}", type="FONT")
    curve.body = text
    curve.align_x = "CENTER"
    curve.size = size
    curve.fill_mode = "NONE"          # 文字の輪郭だけ（中は抜く）
    curve.bevel_depth = 0.025         # 輪郭を丸い管に
    curve.bevel_resolution = 4
    sign = bpy.data.objects.new(f"Neon_{text}", curve)
    scene.collection.objects.link(sign)
    sign.location = (0, 0.15, z)
    sign.rotation_euler = (math.radians(90), 0, 0)
    sign.data.materials.append(material(f"Neon{i}", color, emission=18.0))
    # 文字の後ろに同じ色の面光源（壁と床に色が回る）
    bpy.ops.object.light_add(type="AREA", location=(0, -0.6, z + size * 0.35))
    glow = bpy.context.active_object
    glow.data.color = color
    glow.data.energy = 120
    glow.data.size = size * 2.4
    glow.rotation_euler = (math.radians(90), 0, 0)

bpy.ops.object.camera_add(location=(0.6, -8.6, 1.75), rotation=(math.radians(86), 0, math.radians(4)))   # 12/16: OPEN の上端が切れていた
cam = bpy.context.active_object
cam.data.lens = 40
scene.camera = cam
