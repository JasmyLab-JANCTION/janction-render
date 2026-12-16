"""JANCTION AI 3D Recipes 04: a wristwatch on a turning stand (96 frames, a seamless loop).

Everything is built from code: no textures, no downloads, nothing to license. This script only builds the
scene, the camera and the frame range; the size, the samples and the output are set by whoever renders it.

Render on JANCTION Render (no local Blender or GPU):
    uvx janction-render render recipes/turntable/scene.py --frames 1-96 --size 1280x720 --samples 96 --output mp4 --test --wait
or ask your AI agent: "Render a preview of recipes/turntable/scene.py with janction-render."

Render with your own Blender instead (run on Blender 5.0 and 5.2):
    blender -b -P recipes/turntable/scene.py -P recipes/render_local.py -- --out out/turntable.mp4 --size 1280x720

Prompt, real output and measured GPU time: recipes/turntable/README.md
"""
import math

import bmesh
import bpy
from mathutils import Vector

scene = bpy.context.scene
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)


# ---------- small kit ----------
def new_material(name):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None or mat.node_tree.nodes.get("Principled BSDF") is None:
        try:
            mat.use_nodes = True
        except Exception:
            pass
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        nt.nodes.clear()
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs[0], out.inputs[0])
    return mat, bsdf


def pbr(name, color, rough=0.5, metal=0.0, **extra):
    """A Principled material. extra: any Principled input by name, e.g. **{"Coat Weight": 1.0}."""
    mat, bsdf = new_material(name)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    for key, value in extra.items():
        bsdf.inputs[key].default_value = value
    return mat


def clear_glass(name, tint=(1.0, 1.0, 1.0), blend=0.1, rough=0.0):
    """Window glass: see through it, with reflections that grow at grazing angles (no refraction noise)."""
    mat, _ = new_material(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    weight = nt.nodes.new("ShaderNodeLayerWeight")
    weight.inputs["Blend"].default_value = blend
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    clear.inputs["Color"].default_value = (*tint, 1.0)
    gloss = nt.nodes.new("ShaderNodeBsdfGlossy")
    gloss.inputs["Roughness"].default_value = rough
    nt.links.new(weight.outputs["Fresnel"], mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(gloss.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return mat


def add_noise_bump(mat, scale=8.0, strength=0.2, detail=4.0):
    nt = mat.node_tree
    target = nt.nodes.get("Principled BSDF") or nt.nodes.get("Glossy BSDF")
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = scale
    tex.inputs["Detail"].default_value = detail
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    nt.links.new(tex.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], target.inputs["Normal"])
    return mat


def link_mesh(name, bm, mat=None, loc=(0, 0, 0), rot=(0, 0, 0), smooth=False):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    ob = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = rot
    if mat is not None:
        mesh.materials.append(mat)
    return ob


def bevel(ob, width, segments=3):
    mod = ob.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.harden_normals = True
    for poly in ob.data.polygons:
        poly.use_smooth = True
    return ob


def box(name, size, loc, mat, bevel_width=0.0, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    ob = link_mesh(name, bm, mat, loc, rot)
    if bevel_width > 0.0:
        bevel(ob, bevel_width)
    return ob


def cylinder(name, radius, depth, loc, mat, segments=48, rot=(0, 0, 0), radius_top=None, bevel_width=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius,
                          radius2=radius if radius_top is None else radius_top, depth=depth)
    ob = link_mesh(name, bm, mat, loc, rot, smooth=True)
    if bevel_width > 0.0:
        bevel(ob, bevel_width)
    else:
        edge = ob.modifiers.new("Edges", "EDGE_SPLIT")
        edge.split_angle = math.radians(40)
    return ob


def torus(name, major, minor, loc, mat, rot=(0, 0, 0), major_segments=96, minor_segments=24):
    bm = bmesh.new()
    rings = []
    for i in range(major_segments):
        a = 2 * math.pi * i / major_segments
        ring = []
        for j in range(minor_segments):
            b = 2 * math.pi * j / minor_segments
            r = major + minor * math.cos(b)
            ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), minor * math.sin(b))))
        rings.append(ring)
    for i in range(major_segments):
        for j in range(minor_segments):
            bm.faces.new((rings[i][j], rings[(i + 1) % major_segments][j],
                          rings[(i + 1) % major_segments][(j + 1) % minor_segments], rings[i][(j + 1) % minor_segments]))
    return link_mesh(name, bm, mat, loc, rot, smooth=True)


def group(name, parts, loc=(0, 0, 0), rot_z=0.0):
    """Parent parts (built around the origin) to an empty, then place and turn the empty."""
    empty = bpy.data.objects.new(name, None)
    scene.collection.objects.link(empty)
    for part in parts:
        part.parent = empty
    empty.location = loc
    empty.rotation_euler = (0, 0, math.radians(rot_z))
    return empty


def cyclorama(name, mat, width=40.0, depth=10.0, height=12.0, radius=3.0, steps=24):
    """A studio backdrop: floor and wall joined by a curve, so there is no horizon line."""
    bm = bmesh.new()
    profile = [(-depth, 0.0)]
    for i in range(steps + 1):
        a = math.pi / 2 * i / steps
        profile.append((depth - radius + radius * math.sin(a), radius - radius * math.cos(a)))
    profile.append((depth, height))
    left = [bm.verts.new((-width / 2, y, z)) for y, z in profile]
    right = [bm.verts.new((width / 2, y, z)) for y, z in profile]
    for i in range(len(profile) - 1):
        bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
    return link_mesh(name, bm, mat, smooth=True)


def text(name, body, size, loc, mat, rot=(0, 0, 0), extrude=0.0, align="CENTER", spacing=1.0):
    data = bpy.data.curves.new(name, "FONT")
    data.body = body
    data.size = size
    data.extrude = extrude
    data.align_x = align
    data.align_y = "CENTER"
    data.space_character = spacing
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = rot
    data.materials.append(mat)
    return ob


def look_at(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def area_light(name, loc, target, power, size, color=(1.0, 1.0, 1.0), size_y=None):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.color = color
    data.size = size
    if size_y is not None:
        data.shape = "RECTANGLE"
        data.size_y = size_y
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.location = loc
    look_at(ob, target)
    return ob


def camera(loc, target, lens=50.0, shift_y=0.0, fstop=None, focus=None, ortho_scale=None):
    data = bpy.data.cameras.new("Camera")
    data.lens = lens
    data.shift_y = shift_y
    if ortho_scale is not None:
        data.type = "ORTHO"
        data.ortho_scale = ortho_scale
    cam = bpy.data.objects.new("Camera", data)
    scene.collection.objects.link(cam)
    cam.location = loc
    look_at(cam, target)
    if fstop is not None:
        data.dof.use_dof = True
        data.dof.aperture_fstop = fstop
        data.dof.focus_distance = (Vector(focus if focus is not None else target) - Vector(loc)).length
    scene.camera = cam
    return cam


def world_nodes(name="World"):
    world = bpy.data.worlds.new(name)
    scene.world = world
    if world.node_tree is None:
        try:
            world.use_nodes = True
        except Exception:
            pass
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    return nt, bg


def world_color(color, strength=1.0):
    nt, bg = world_nodes()
    bg.inputs["Color"].default_value = (*color, 1.0)
    bg.inputs["Strength"].default_value = strength
    return bg


def view(look="AgX - Medium High Contrast", exposure=0.0):
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = look
    except Exception:
        pass
    scene.view_settings.exposure = exposure


def linear_keys(*ids):
    """Constant speed: turn every key of these objects (or datablocks) to LINEAR (Blender 4.4+ slots, then older)."""
    for item in ids:
        ad = item.animation_data
        if ad is None or ad.action is None:
            continue
        curves = []
        try:
            from bpy_extras import anim_utils
            curves = list(anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves)
        except Exception:
            curves = list(getattr(ad.action, "fcurves", []))
        for fc in curves:
            for key in fc.keyframe_points:
                key.interpolation = "LINEAR"


# ---------- the scene ----------
FRAMES = 96                       # one full turn; frame 97 would repeat frame 1, so the loop is seamless
scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.fps = 24

# ---------- materials ----------
steel = pbr("Brushed steel", (0.62, 0.63, 0.65), rough=0.30, metal=1.0)
polished = pbr("Polished steel", (0.78, 0.79, 0.80), rough=0.07, metal=1.0)
dial_blue = pbr("Dial", (0.015, 0.06, 0.20), rough=0.32, metal=0.75)
white = pbr("Lume", (0.92, 0.92, 0.88), rough=0.5)
accent = pbr("Seconds hand", (0.85, 0.22, 0.05), rough=0.4)
leather = add_noise_bump(pbr("Leather", (0.15, 0.065, 0.028), rough=0.5), scale=160.0, strength=0.25)
stitch = pbr("Stitching", (0.86, 0.80, 0.68), rough=0.8)
crystal = clear_glass("Crystal", blend=0.06)
stone = add_noise_bump(pbr("Stand", (0.16, 0.16, 0.17), rough=0.45), scale=18.0, strength=0.03)
backdrop = pbr("Backdrop", (0.25, 0.28, 0.33), rough=0.9)

Y90 = (math.radians(90), 0, 0)     # lay a cylinder on its side so its axis runs front to back
CZ = 0.43                          # height of the middle of the dial


def on_dial(angle_deg, radius, y):
    """A point on the dial: 0 degrees is 12 o'clock, clockwise as seen from the front."""
    a = math.radians(angle_deg)
    return (radius * math.sin(a), y, CZ + radius * math.cos(a))


def hand(name, angle_deg, length, width, y, mat, tail=0.02):
    a = math.radians(angle_deg)
    ob = box(name, (width, 0.004, length), on_dial(angle_deg, length / 2 - tail, y), mat, 0.0015)
    ob.rotation_euler = (0, a, 0)
    return ob


# ---------- the watch, built facing the camera (-Y) ----------
parts = [
    cylinder("Case", 0.215, 0.085, (0, 0, CZ), steel, segments=96, rot=Y90, bevel_width=0.012),
    torus("Bezel", 0.198, 0.022, (0, -0.045, CZ), polished, rot=Y90),
    cylinder("Dial", 0.186, 0.004, (0, -0.043, CZ), dial_blue, segments=96, rot=Y90),
    cylinder("Crystal", 0.188, 0.004, (0, -0.062, CZ), crystal, segments=96, rot=Y90),
    cylinder("Crown", 0.03, 0.04, (0.238, 0, CZ), polished, segments=18, rot=(0, math.radians(90), 0)),
    cylinder("Crown stem", 0.014, 0.03, (0.218, 0, CZ), steel, segments=16, rot=(0, math.radians(90), 0)),
    cylinder("Hand cap", 0.013, 0.014, (0, -0.052, CZ), polished, segments=32, rot=Y90),
    box("Date window", (0.034, 0.002, 0.024), on_dial(90, 0.118, -0.046), white, 0.002),
    text("Date", "17", 0.019, on_dial(90, 0.118, -0.0475), dial_blue, rot=Y90, extrude=0.0005),
    text("Dial text", "AUTOMATIC", 0.0125, (0, -0.0458, CZ - 0.075), white, rot=Y90, extrude=0.0004, spacing=1.3),
]
for i in range(12):                # hour markers, longer at 12 / 6 / 9 (3 o'clock has the date)
    if i == 3:
        continue
    long = i % 3 == 0
    marker = box(f"Marker {i}", (0.016 if long else 0.01, 0.006, 0.05 if long else 0.034),
                 on_dial(i * 30, 0.15 if long else 0.157, -0.047), polished, 0.002)
    marker.rotation_euler = (0, math.radians(i * 30), 0)
    parts.append(marker)
for i in range(60):                # minute track
    if i % 5:
        tick = box(f"Tick {i}", (0.003, 0.002, 0.012), on_dial(i * 6, 0.174, -0.0455), white)
        tick.rotation_euler = (0, math.radians(i * 6), 0)
        parts.append(tick)
parts += [hand("Hour hand", 305, 0.105, 0.017, -0.049, polished), hand("Minute hand", 52, 0.155, 0.012, -0.0515, polished),
          hand("Hour lume", 305, 0.07, 0.007, -0.0512, white, tail=-0.02),
          hand("Minute lume", 52, 0.11, 0.005, -0.0537, white, tail=-0.02),
          hand("Second hand", 208, 0.19, 0.0035, -0.054, accent, tail=0.045)]
for sx in (-0.104, 0.104):         # lugs
    for sz in (-0.2, 0.2):
        parts.append(box(f"Lug {sx}{sz}", (0.04, 0.06, 0.085), (sx, 0.004, CZ + sz), steel, 0.014))

# the strap: a rectangle swept around an ellipse behind the case, so the watch stands on its own
CY, RY, RZ, HALF_W, THICK, N = 0.37, 0.32, 0.41, 0.082, 0.03, 120
bm = bmesh.new()
rings = []
for i in range(N):
    t = 2 * math.pi * i / N
    c = Vector((0, CY - RY * math.cos(t), CZ + RZ * math.sin(t)))
    n = Vector((0, (c.y - CY) / RY ** 2, (c.z - CZ) / RZ ** 2)).normalized()
    rings.append([bm.verts.new(c + n * s * THICK / 2 + Vector((x, 0, 0))) for s, x in
                  ((-1, -HALF_W), (-1, HALF_W), (1, HALF_W), (1, -HALF_W))])
for i in range(N):
    a, b = rings[i], rings[(i + 1) % N]
    for j in range(4):
        bm.faces.new((a[j], a[(j + 1) % 4], b[(j + 1) % 4], b[j]))
strap = link_mesh("Strap", bm, leather)
bevel(strap, 0.007)
parts.append(strap)
for i in range(0, N, 2):           # two rows of stitches on the outside
    t = 2 * math.pi * (i + 0.5) / N
    c = Vector((0, CY - RY * math.cos(t), CZ + RZ * math.sin(t)))
    n = Vector((0, (c.y - CY) / RY ** 2, (c.z - CZ) / RZ ** 2)).normalized()
    tangent_angle = math.atan2(RZ * math.cos(t), RY * math.sin(t))
    for x in (-HALF_W + 0.014, HALF_W - 0.014):
        parts.append(box(f"Stitch {i}{x}", (0.004, 0.013, 0.003), c + n * (THICK / 2 + 0.0005) + Vector((x, 0, 0)),
                         stitch, rot=(tangent_angle, 0, 0)))
parts.append(box("Buckle", (0.205, 0.028, 0.07), (0, CY + RY + 0.012, CZ), polished, 0.01))
parts.append(box("Keeper", (0.18, 0.012, 0.03), (0, CY + RY * 0.94, CZ + 0.16), leather, 0.004))

watch = group("Watch", parts)
watch.rotation_euler = (math.radians(-10), 0, 0)      # lean back a little, like on a display stand
watch.location = (0, -0.32, 0.052)

# ---------- the stand turns; camera, lights and backdrop stay ----------
stand = cylinder("Stand", 0.72, 0.07, (0, 0, -0.035), stone, segments=128, bevel_width=0.01)
turntable = bpy.data.objects.new("Turntable", None)
scene.collection.objects.link(turntable)
watch.parent = turntable
stand.parent = turntable
turntable.rotation_euler = (0, 0, 0)
turntable.keyframe_insert("rotation_euler", frame=1)
turntable.rotation_euler = (0, 0, 2 * math.pi)
turntable.keyframe_insert("rotation_euler", frame=FRAMES + 1)
linear_keys(turntable)             # constant speed: no slowing down at the loop point

cyclorama("Backdrop", backdrop, width=40, depth=6, height=12, radius=3.5).location = (0, 0, -0.07)
world_color((0.55, 0.56, 0.58), 0.22)
area_light("Key", (-2.2, -2.6, 2.4), (0, 0, 0.4), 210, 2.4, (1.0, 0.97, 0.93))
area_light("Rim", (2.4, 2.2, 1.6), (0, 0, 0.45), 240, 0.5, (0.9, 0.95, 1.0), size_y=2.6)
area_light("Fill", (2.6, -2.4, 0.8), (0, 0, 0.4), 45, 2.5)
area_light("Top strip", (0, -0.4, 3.0), (0, 0, 0.4), 80, 3.0, size_y=0.5)

camera((0.0, -3.9, 0.95), (0, 0.0, 0.44), lens=85.0, fstop=9.0, focus=(0, -0.3, 0.45))
view(exposure=0.0)
