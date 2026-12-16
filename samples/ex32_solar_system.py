"""JANCTION Render example 32: a stylised solar system, planets orbiting at different speeds (48 frames, EEVEE, MP4).

Reproduce: render_final(scene_url="https://render.janction.jp/samples/ex32_solar_system.py",
                        frame_start=1, frame_end=48, width=1280, height=720, engine="eevee", output="mp4")
An emissive sun, six planets (one with a ring) each parented to an empty that turns at its own speed, thin orbit
rings and a dark starfield world. Speeds are stylised, not to scale; edit PLANETS to change sizes and periods.
"""
import math
import random

import bpy

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 48
scene.render.fps = 24
def linear_keys(ob):
    """Constant speed: set this object's keys to LINEAR after inserting them. In Blender 5.x the new-keyframe preference
    (keyframe_new_interpolation_type) does not reach keyframe_insert, and action.fcurves is gone: the curves are in the
    action's channelbag."""
    ad = ob.animation_data
    if ad is None or ad.action is None:
        return
    curves = getattr(ad.action, "fcurves", None)
    if not curves:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
        curves = bag.fcurves if bag else []
    for fc in curves:
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"


random.seed(32)
# 名前・軌道の半径・大きさ・色・48 コマで回る角度（度）
PLANETS = [("Mercury", 2.0, 0.2, (0.6, 0.55, 0.5), 200), ("Venus", 2.8, 0.32, (0.9, 0.75, 0.45), 150),
           ("Earth", 3.7, 0.36, (0.2, 0.45, 0.9), 120), ("Mars", 4.6, 0.28, (0.85, 0.35, 0.2), 95),
           ("Jupiter", 6.2, 0.75, (0.85, 0.65, 0.45), 55), ("Saturn", 7.9, 0.62, (0.9, 0.8, 0.55), 40)]


def material(name, color, roughness=0.6, emission=0.0):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission
    return mat


world = bpy.data.worlds.new("Space")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.004, 0.005, 0.012, 1.0)
scene.world = world

bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=1.0, location=(0, 0, 0))
sun = bpy.context.active_object
sun.name = "Sun"
sun.data.materials.append(material("Sun", (1.0, 0.6, 0.15), emission=5.0))
bpy.ops.object.shade_smooth()
bpy.ops.object.light_add(type="POINT", location=(0, 0, 0))
bpy.context.active_object.data.energy = 40000
bpy.context.active_object.data.shadow_soft_size = 1.0

orbit_mat = material("Orbit", (0.5, 0.55, 0.7), emission=0.6)
rings = []
for name, radius, size, color, degrees in PLANETS:
    bpy.ops.mesh.primitive_torus_add(major_radius=radius, minor_radius=0.008, major_segments=128, minor_segments=6)
    ring = bpy.context.active_object
    ring.name = name + "Orbit"
    ring.data.materials.append(orbit_mat)
    rings.append(ring)
    pivot = bpy.data.objects.new(name + "Pivot", None)
    scene.collection.objects.link(pivot)
    start = random.uniform(0, 2 * math.pi)
    pivot.rotation_euler = (0, 0, start)
    pivot.keyframe_insert("rotation_euler", frame=1)
    pivot.rotation_euler = (0, 0, start + math.radians(degrees))
    pivot.keyframe_insert("rotation_euler", frame=48)
    linear_keys(pivot)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=size, location=(radius, 0, 0))
    planet = bpy.context.active_object
    planet.name = name
    planet.data.materials.append(material(name, color, emission=0.12))   # 夜側も少し見えるように
    bpy.ops.object.shade_smooth()
    planet.parent = pivot
    if name == "Saturn":
        bpy.ops.mesh.primitive_torus_add(major_radius=size * 1.8, minor_radius=size * 0.35, major_segments=96, minor_segments=8,
                                         location=(radius, 0, 0), rotation=(math.radians(20), 0, 0))   # 輪はほぼ水平（傾き 20 度）
        band = bpy.context.active_object
        band.name = "SaturnRing"
        band.scale = (1, 1, 0.08)
        band.data.materials.append(material("SaturnRing", (0.85, 0.78, 0.6), emission=0.25))
        band.parent = pivot

# 遠くの星: 小さな発光の点を球面に
star = material("Star", (1.0, 1.0, 1.0), emission=8.0)
for i in range(220):
    d = random.uniform(30, 40)
    th, ph = random.uniform(0, 2 * math.pi), math.acos(random.uniform(-1, 1))
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=random.uniform(0.03, 0.08),
                                          location=(d * math.sin(ph) * math.cos(th), d * math.sin(ph) * math.sin(th), d * math.cos(ph)))
    bpy.context.active_object.data.materials.append(star)

# 斜め上から、いちばん外の軌道（半径 7.9）が横いっぱいに入る距離と画角
# 手前に来た惑星（土星の輪まで）が下で切れないよう、少し引いて視線を手前に下げる
bpy.ops.object.camera_add(location=(0.0, -16.5, 9.8))
cam = bpy.context.active_object
cam.data.lens = 30
cam.data.clip_end = 200
look = cam.location.copy()
look.x, look.y, look.z = 0.0, -1.4, 0.0
cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = cam
