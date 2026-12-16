"""JANCTION Render example 29: the classic Blender donut with pink icing and sprinkles (one still).

Reproduce: render_final(scene_url="https://render.janction.jp/samples/ex29_donut.py",
                        width=1440, height=1440, samples=128, environment="studio", environment_visible=False)
The famous beginner scene built in code: a torus for the dough, the top half of a slightly larger torus for the
icing, and 120 short cylinders scattered on the icing as sprinkles, on a plate. No Blender needed on your side.
"""
import math
import random

import bpy
import jr_assets
from mathutils import Vector

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 1
random.seed(29)


def material(name, color, roughness=0.5, coat=0.0, sss=0.0):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Subsurface Weight"].default_value = sss
    return mat


R, r = 1.0, 0.45                   # ドーナツの大きな半径と管の半径
bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=96, minor_segments=48, location=(0, 0, r))
dough = bpy.context.active_object
dough.name = "Dough"
dough.data.materials.append(material("Dough", (0.72, 0.42, 0.18), roughness=0.6, sss=0.15))
bpy.ops.object.shade_smooth()

# アイシング: 少し太いトーラスの上半分だけ残す（下の頂点を消す）
bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r * 1.06, major_segments=96, minor_segments=48, location=(0, 0, r))
icing = bpy.context.active_object
icing.name = "Icing"
mesh = icing.data
keep_z = r - 0.02                  # 管の中心より少し下まで覆う
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="DESELECT")
bpy.ops.object.mode_set(mode="OBJECT")
for v in mesh.vertices:
    v.select = (icing.matrix_world @ v.co).z < keep_z
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.delete(type="VERT")
bpy.ops.object.mode_set(mode="OBJECT")
solid = icing.modifiers.new("Solidify", "SOLIDIFY")
solid.thickness = 0.03
icing.data.materials.append(material("Icing", (0.95, 0.45, 0.62), roughness=0.25, coat=0.5))
bpy.ops.object.shade_smooth()

# スプリンクル: アイシングの上の面に散らす（色は 5 色）
colors = [(0.95, 0.85, 0.2), (0.25, 0.6, 0.95), (0.98, 0.98, 0.95), (0.35, 0.8, 0.4), (0.9, 0.3, 0.25)]
sprinkle_mats = [material(f"Sprinkle{i}", c, roughness=0.3) for i, c in enumerate(colors)]
for i in range(120):
    a = random.uniform(0, 2 * math.pi)
    b = random.uniform(math.radians(15), math.radians(165))      # 管の上側の角度
    centre = Vector((R * math.cos(a), R * math.sin(a), r))
    out = Vector((math.cos(a), math.sin(a), 0))
    normal = (out * math.cos(b) + Vector((0, 0, 1)) * math.sin(b)).normalized()
    p = centre + normal * (r * 1.06 + 0.035)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.018, depth=0.11, location=p)
    s = bpy.context.active_object
    s.name = f"Sprinkle{i:03d}"
    s.rotation_euler = (random.uniform(0, math.pi), random.uniform(0, math.pi), random.uniform(0, math.pi))
    s.data.materials.append(sprinkle_mats[i % len(colors)])

bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=1.9, depth=0.06, location=(0, 0, -0.03))
plate = bpy.context.active_object
plate.name = "Plate"
plate.data.materials.append(material("Plate", (0.93, 0.93, 0.9), roughness=0.15, coat=0.8))
bpy.ops.object.shade_smooth()
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -0.06))
bpy.context.active_object.data.materials.append(material("Table", (0.45, 0.32, 0.22), roughness=0.55))

bpy.ops.object.light_add(type="AREA", location=(-2.5, -2.5, 4))
key = bpy.context.active_object
key.data.energy = 500
key.data.size = 3
key.rotation_euler = (math.radians(40), math.radians(-30), 0)

bpy.ops.object.camera_add(location=(2.8, -3.6, 3.0))
cam = bpy.context.active_object
cam.data.lens = 60
scene.camera = cam
jr_assets.frame_camera(margin=1.15, objects=[dough, icing])
