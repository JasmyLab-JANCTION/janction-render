"""A seamless background loop for a website hero (Blender 5.0, bpy).

Builds the scene, camera and frame range only; resolution, samples and output are set by the renderer
(JANCTION Render or your own render call). Change the palette and layout below to match the site.
Frame 1 and frame FRAMES + 1 are the same pose, so FRAMES frames loop without a repeated frame.
"""
import math

import bpy

# --- match the site -------------------------------------------------------------------------------
BACKGROUND = "#0b1020"          # the page background behind the video (CSS hex)
COLORS = ["#4f7cff", "#9b6bff", "#2ed3b7", "#f4f6fb"]   # brand colours for the shapes
FRAMES, FPS = 120, 30           # 4 s at 30 fps
LAYOUT = "wide"                 # "wide" (16:9, shapes on the right) or "tall" (9:16 for phones, shapes centred)
SUBJECT_X = 1.6 if LAYOUT == "wide" else 0.0   # >0 leaves room for the headline on the left
CAMERA_DISTANCE = 11.0 if LAYOUT == "wide" else 17.0
# ----------------------------------------------------------------------------------------------------


def linear(hex_color):
    """CSS hex (sRGB) to Blender's linear RGBA, so the rendered background matches the page."""
    h = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


s = bpy.context.scene
for o in list(s.objects):
    bpy.data.objects.remove(o, do_unlink=True)
s.frame_start, s.frame_end = 1, FRAMES
s.render.fps, s.render.fps_base = FPS, 1.0
s.render.use_motion_blur = False
s.view_settings.view_transform = "Standard"     # AgX would shift the background away from the page's hex
s.view_settings.look = "None"

world = s.world or bpy.data.worlds.new("World")
s.world = world
bg = world.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = linear(BACKGROUND)
bg.inputs["Strength"].default_value = 1.0


def material(name, hex_color, roughness, metallic=0.0):
    m = bpy.data.materials.new(name)
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = linear(hex_color)
    p.inputs["Roughness"].default_value = roughness
    p.inputs["Metallic"].default_value = metallic
    return m


pivot = bpy.data.objects.new("Hero_Pivot", None)
s.collection.objects.link(pivot)
pivot.location = (SUBJECT_X, 0, 0)

shapes = []
bpy.ops.mesh.primitive_torus_add(major_radius=1.1, minor_radius=0.32, major_segments=96, minor_segments=32)
shapes.append(bpy.context.object)
bpy.ops.mesh.primitive_ico_sphere_add(radius=0.55, subdivisions=5, location=(0.0, 0.0, 0.0))
shapes.append(bpy.context.object)
bpy.ops.mesh.primitive_torus_add(major_radius=1.75, minor_radius=0.05, major_segments=128, minor_segments=12,
                                 rotation=(math.radians(70), 0, math.radians(20)))
shapes.append(bpy.context.object)
for i, ang in enumerate((0, 120, 240)):
    a = math.radians(ang)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.16, segments=48, ring_count=24,
                                         location=(2.1 * math.cos(a), 2.1 * math.sin(a), 0.35 * (i - 1)))
    shapes.append(bpy.context.object)

mats = [material("Hero_A", COLORS[0], 0.25, 0.6), material("Hero_B", COLORS[1], 0.35),
        material("Hero_C", COLORS[2], 0.2, 0.3), material("Hero_D", COLORS[3], 0.15)]
for i, o in enumerate(shapes):
    o.data.materials.append(mats[min(i, 3)])
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.shade_smooth()
    o.location.x += SUBJECT_X
    o.parent = pivot
    o.matrix_parent_inverse = pivot.matrix_world.inverted()

# Lights fixed to the world, so highlights travel across the shapes as they turn.
for name, loc, energy, size in (("Key", (SUBJECT_X - 3, -4, 4), 900, 4), ("Rim", (SUBJECT_X + 4, 3, 2), 600, 3),
                                ("Fill", (SUBJECT_X - 1, -5, -1), 150, 6)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy, ld.size = energy, size
    lo = bpy.data.objects.new(name, ld)
    s.collection.objects.link(lo)
    lo.location = loc
    lo.rotation_euler = (lo.location - pivot.location).to_track_quat("Z", "Y").to_euler()

cam_data = bpy.data.cameras.new("Hero_Camera")
cam_data.lens = 50
cam = bpy.data.objects.new("Hero_Camera", cam_data)
s.collection.objects.link(cam)
cam.location = (0, -CAMERA_DISTANCE, 1.2)
cam.rotation_euler = (math.radians(84), 0, 0)
s.camera = cam

# Exact loop: one full turn of the group and two turns of the inner ring land on frame FRAMES + 1.
bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
pivot.rotation_euler = (math.radians(12), 0, 0)
pivot.keyframe_insert("rotation_euler", frame=1)
pivot.rotation_euler = (math.radians(12), 0, math.tau)
pivot.keyframe_insert("rotation_euler", frame=FRAMES + 1)
ring = shapes[0]
ring.rotation_euler = (0, 0, 0)
ring.keyframe_insert("rotation_euler", frame=1)
ring.rotation_euler = (2 * math.tau, 0, 0)
ring.keyframe_insert("rotation_euler", frame=FRAMES + 1)
