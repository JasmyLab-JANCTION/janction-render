"""JANCTION Render example 33: a generic smartphone mockup with a glowing gradient screen (product shot, one still).

Reproduce: render_final(scene_url="https://render.janction.jp/samples/ex33_phone_mockup.py",
                        width=1440, height=1440, samples=128, environment="studio", environment_visible=False)
A rounded body (a cube with a deep bevel), a glass screen with an emissive gradient you can swap for your app's
screenshot (an image texture on SCREEN), a camera bump, standing at an angle on a pale surface. No logo, no brand.
"""
import math

import bpy
import jr_assets
from mathutils import Euler, Vector

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 1
W, H, D = 0.72, 1.5, 0.08          # 端末の幅・高さ・厚み
TOP, BOTTOM = (0.28, 0.08, 0.85), (0.0, 0.55, 0.7)   # 画面のグラデーションの上と下の色


def material(name, color, roughness=0.4, metallic=0.0, coat=0.0):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Coat Weight"].default_value = coat
    return mat


def screen_material():
    """生成座標の縦方向でグラデーション → 発光。アプリの画面にするなら Image Texture に差し替える。"""
    mat = bpy.data.materials.new("Screen")
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*BOTTOM, 1.0)
    ramp.color_ramp.elements[1].color = (*TOP, 1.0)
    nt.links.new(coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])        # 縦方向（端末の高さは Z）
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.9
    bsdf.inputs["Roughness"].default_value = 0.05
    bsdf.inputs["Coat Weight"].default_value = 1.0
    return mat


phone = bpy.data.objects.new("Phone", None)
scene.collection.objects.link(phone)

bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
body = bpy.context.active_object
body.name = "Body"
body.scale = (W, D, H)
bpy.ops.object.transform_apply(scale=True)
bev = body.modifiers.new("Bevel", "BEVEL")
bev.width = 0.1
bev.segments = 12
bev.limit_method = "NONE"
body.data.materials.append(material("Frame", (0.08, 0.085, 0.1), roughness=0.25, metallic=0.8))
bpy.ops.object.shade_smooth()
body.parent = phone

bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -D / 2 - 0.001, 0))
screen = bpy.context.active_object
screen.name = "Screen"
screen.scale = (W - 0.07, 0.004, H - 0.08)
bpy.ops.object.transform_apply(scale=True)
sb = screen.modifiers.new("Bevel", "BEVEL")
sb.width = 0.07
sb.segments = 10
sb.limit_method = "NONE"
screen.data.materials.append(screen_material())
bpy.ops.object.shade_smooth()
screen.parent = phone

bpy.ops.mesh.primitive_cube_add(size=1, location=(-W / 2 + 0.17, D / 2 + 0.01, H / 2 - 0.2))
bump = bpy.context.active_object
bump.name = "CameraBump"
bump.scale = (0.24, 0.03, 0.24)
bpy.ops.object.transform_apply(scale=True)
bb = bump.modifiers.new("Bevel", "BEVEL")
bb.width = 0.05
bb.segments = 8
bump.data.materials.append(material("Bump", (0.05, 0.05, 0.06), roughness=0.2, metallic=0.6))
bump.parent = phone

phone.location = (0, 0, H / 2 * math.cos(math.radians(12)) + 0.02)
phone.rotation_euler = (math.radians(-12), 0, math.radians(-28))   # 少し後ろにもたれて、斜めを向く

# 12/16: 支えなしで後ろに傾いて立っていた → 後ろの箱にもたれる（箱の前の面が端末の背の上の方に触れる）
bpy.context.view_layer.update()
touch = phone.matrix_world @ Vector((0, D / 2 + 0.035, H / 2 - 0.35))
back = Vector((0, 1, 0))
back.rotate(Euler((0, 0, math.radians(-28))))
BOX_D = 0.9
bpy.ops.mesh.primitive_cube_add(size=1, location=(touch.x + back.x * BOX_D / 2, touch.y + back.y * BOX_D / 2, (touch.z + 0.08) / 2))
box = bpy.context.active_object
box.name = "Box"
box.scale = (W * 2.2, BOX_D, touch.z + 0.08)
box.rotation_euler = (0, 0, math.radians(-28))
bpy.ops.object.transform_apply(scale=True)
bxb = box.modifiers.new("Bevel", "BEVEL")
bxb.width = 0.03
bxb.segments = 4
box.data.materials.append(material("Box", (0.72, 0.6, 0.46), roughness=0.6))

bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
floor = bpy.context.active_object
floor.data.materials.append(material("Surface", (0.82, 0.8, 0.78), roughness=0.45))

bpy.ops.object.light_add(type="AREA", location=(-2.5, -3.0, 3.5))
key = bpy.context.active_object
key.data.energy = 500
key.data.size = 3
key.rotation_euler = (math.radians(40), math.radians(-35), 0)

bpy.ops.object.camera_add(location=(1.2, -4.5, 1.3))
cam = bpy.context.active_object
cam.data.lens = 65
scene.camera = cam
jr_assets.frame_camera(margin=1.2, objects=[body])
