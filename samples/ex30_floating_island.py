"""JANCTION Render example 30: a low-poly floating island with trees, a cabin and a waterfall (one still).

Reproduce: render_final(scene_url="https://render.janction.jp/samples/ex30_floating_island.py",
                        width=1600, height=1200, samples=128)
Flat-shaded low-poly style: an upside-down cone of rock under a grassy disc, cone trees, a small cabin, a pond and
a waterfall falling off the edge, with a few clouds, under a plain sky-blue world. Change SEED for another island.
"""
import math
import random

import bpy
import jr_assets

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 1
SEED = 30
random.seed(SEED)


def material(name, color, roughness=0.8, emission=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def jitter(ob, amount):
    """頂点を少し揺らしてローポリらしく（面は平らなまま）。"""
    for v in ob.data.vertices:
        v.co.x += random.uniform(-amount, amount)
        v.co.y += random.uniform(-amount, amount)
        v.co.z += random.uniform(-amount, amount) * 0.5


rock = material("Rock", (0.42, 0.36, 0.32))
grass = material("Grass", (0.33, 0.6, 0.25))
leaf = material("Leaves", (0.16, 0.45, 0.22))
trunk = material("Trunk", (0.38, 0.24, 0.14))
wood = material("Cabin", (0.62, 0.42, 0.26))
roof = material("Roof", (0.55, 0.18, 0.15))
water = material("Water", (0.25, 0.6, 0.85), roughness=0.1)
cloud = material("Cloud", (0.97, 0.97, 1.0), roughness=0.9)

bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=2.6, radius2=0.2, depth=3.2, location=(0, 0, -1.6),
                                rotation=(math.pi, 0, 0))
base = bpy.context.active_object
base.name = "Rock"
jitter(base, 0.18)
base.data.materials.append(rock)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=2.7, depth=0.35, location=(0, 0, 0.17))
top = bpy.context.active_object
top.name = "Grass"
jitter(top, 0.08)
top.data.materials.append(grass)

trees = [(-1.3, 0.6), (-0.8, 1.4), (0.2, 1.7), (1.4, 1.1), (-1.6, -0.5), (1.7, -0.2)]
for i, (x, y) in enumerate(trees):
    h = random.uniform(0.9, 1.4)
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.07, depth=0.4, location=(x, y, 0.55))
    bpy.context.active_object.data.materials.append(trunk)
    bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=0.38, radius2=0.0, depth=h, location=(x, y, 0.75 + h / 2))
    t = bpy.context.active_object
    t.name = f"Tree{i}"
    t.data.materials.append(leaf)

bpy.ops.mesh.primitive_cube_add(size=1, location=(0.5, -0.6, 0.65))
cabin = bpy.context.active_object
cabin.name = "Cabin"
cabin.scale = (0.8, 0.6, 0.6)
cabin.data.materials.append(wood)
bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=0.68, radius2=0.0, depth=0.5, location=(0.5, -0.6, 1.2),
                                rotation=(0, 0, math.radians(45)))
r = bpy.context.active_object
r.name = "Roof"
r.scale = (1.25, 0.95, 1.0)
r.data.materials.append(roof)

bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.55, depth=0.04, location=(-0.4, -1.4, 0.36))
pond = bpy.context.active_object
pond.name = "Pond"
pond.data.materials.append(water)
bpy.ops.mesh.primitive_cube_add(size=1, location=(-0.45, -2.65, -0.9))
fall = bpy.context.active_object
fall.name = "Waterfall"
fall.scale = (0.3, 0.06, 2.4)
fall.data.materials.append(water)

for i, (x, y, z, s) in enumerate(((-3.2, 1.5, 1.6, 0.6), (3.0, 0.8, 2.1, 0.5), (2.4, -2.0, -1.2, 0.45))):
    for k in range(3):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=s * (1 - 0.2 * k), location=(x + k * s * 0.8, y, z))
        bpy.context.active_object.data.materials.append(cloud)

for ob in scene.objects:
    if ob.type == "MESH":
        ob.data.polygons.foreach_set("use_smooth", [False] * len(ob.data.polygons))

world = bpy.data.worlds.new("Sky")
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (0.25, 0.5, 0.9, 1.0)      # 青い空。明るさを抑えて、陰影は太陽でつける
bg.inputs["Strength"].default_value = 0.55
scene.world = world

bpy.ops.object.light_add(type="SUN", location=(0, 0, 10), rotation=(math.radians(45), math.radians(20), math.radians(30)))
bpy.context.active_object.data.energy = 5.0

bpy.ops.object.camera_add(location=(6.5, -8.0, 3.5))
cam = bpy.context.active_object
cam.data.lens = 45
scene.camera = cam
jr_assets.frame_camera(margin=1.0, objects=[base, top])
