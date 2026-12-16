"""JANCTION Render example 31: three balls bouncing in place with squash and stretch, losing height each bounce (48 frames, EEVEE, MP4).

Reproduce: render_final(scene_url="https://render.janction.jp/samples/ex31_bouncing_balls.py",
                        frame_start=1, frame_end=48, width=1280, height=720, engine="eevee", output="mp4",
                        environment="studio", environment_visible=False)
The animation principle in code: each ball rises and falls with ease in/out at the top, hits the floor with a
sharp (vector) key, squashes on contact and stretches on the way down; each bounce is 60% of the last.
"""
import math

import bpy

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 48
scene.render.fps = 24
R = 0.35
BALLS = [((0.9, 0.12, 0.08), 3.2, 0), ((0.06, 0.35, 0.9), 2.6, 4), ((0.95, 0.6, 0.02), 2.1, 8)]   # 色・最初の高さ・遅れ


def material(name, color, roughness=0.25):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = 0.6
    return mat


for i, (color, height, delay) in enumerate(BALLS):
    x0 = (i - 1) * 2.6                                  # 横に並べて、その場で弾ませる
    y = 0.0
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=R, location=(x0, y, height))
    ball = bpy.context.active_object
    ball.name = f"Ball{i + 1}"
    ball.data.materials.append(material(f"Ball{i + 1}", color))
    bpy.ops.object.shade_smooth()
    frame, h, x = 1 + delay, height, x0
    keys = []                                           # (コマ, 高さ, 横, 形: top / fall / hit)
    while frame <= 48 + 12:
        keys.append((frame, h, x, "top"))
        fall = max(4, int(round(6 * math.sqrt(h))))      # 高いほど落ちる時間が長い
        keys.append((frame + fall - 1, R + 0.35 * h, x, "fall"))
        keys.append((frame + fall, R * 0.75, x, "hit"))
        frame, h = frame + 2 * fall, max(R * 1.4, h * 0.6)
    prefs = bpy.context.preferences.edit
    for f, z, xx, kind in keys:
        # 床に当たるコマだけ角のあるキー（VECTOR）で跳ね返りを鋭く、ほかは頂上でゆっくり（AUTO_CLAMPED）
        prefs.keyframe_new_handle_type = "VECTOR" if kind == "hit" else "AUTO_CLAMPED"
        ball.location = (xx, y, z)
        ball.scale = {"top": (1, 1, 1), "fall": (0.88, 0.88, 1.2), "hit": (1.3, 1.3, 0.7)}[kind]
        ball.keyframe_insert("location", frame=f)
        ball.keyframe_insert("scale", frame=f)
    prefs.keyframe_new_handle_type = "AUTO_CLAMPED"

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
floor = bpy.context.active_object
floor.data.materials.append(material("Floor", (0.32, 0.33, 0.35), roughness=0.5))

bpy.ops.object.light_add(type="AREA", location=(-2, -4, 6))
key = bpy.context.active_object
key.data.energy = 900
key.data.size = 5
key.rotation_euler = (math.radians(35), math.radians(-20), 0)

bpy.ops.object.camera_add(location=(0, -11.0, 2.0), rotation=(math.radians(88), 0, 0))
cam = bpy.context.active_object
cam.data.lens = 38
scene.camera = cam
