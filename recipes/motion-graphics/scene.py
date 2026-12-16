"""JANCTION AI 3D Recipes 06: liquid drops that merge and split (96 frames, a seamless loop).

Everything is built from code: no textures, no downloads, nothing to license. This script only builds the
scene, the camera and the frame range; the size, the samples and the output are set by whoever renders it.

Render on JANCTION Render (no local Blender or GPU):
    uvx janction-render render recipes/motion-graphics/scene.py --frames 1-96 --size 1280x720 --samples 96 --output mp4 --test --wait
or ask your AI agent: "Render a preview of recipes/motion-graphics/scene.py with janction-render."

Render with your own Blender instead (run on Blender 5.0 and 5.2):
    blender -b -P recipes/motion-graphics/scene.py -P recipes/render_local.py -- --out out/motion-graphics.mp4 --size 1280x720

Prompt, real output and measured GPU time: recipes/motion-graphics/README.md
"""
import math
import random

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


def sphere(name, radius, loc, mat, scale=(1, 1, 1), segments=48):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=segments // 2, radius=radius)
    ob = link_mesh(name, bm, mat, loc, smooth=True)
    ob.scale = scale
    return ob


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


# ---------- the scene ----------
FRAMES = 96                       # the loop: frame 97 would be frame 1 again
scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.fps = 24
random.seed(5)
TAU = 2 * math.pi


def pearl(name):
    """A liquid that shifts from pink to violet to cyan as the surface turns away from the camera."""
    mat, bsdf = new_material(name)
    nt = mat.node_tree
    weight = nt.nodes.new("ShaderNodeLayerWeight")
    weight.inputs["Blend"].default_value = 0.42
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    stops = ramp.color_ramp.elements
    stops[0].position, stops[0].color = 0.0, (0.10, 0.78, 0.95, 1.0)
    stops[1].position, stops[1].color = 1.0, (1.0, 0.24, 0.50, 1.0)
    middle = stops.new(0.5)
    middle.color = (0.50, 0.26, 0.95, 1.0)
    nt.links.new(weight.outputs["Facing"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.8
    bsdf.inputs["Roughness"].default_value = 0.16
    bsdf.inputs["Coat Weight"].default_value = 1.0
    return mat


# ---------- the liquid: metaballs that merge when they come close ----------
liquid_data = bpy.data.metaballs.new("Liquid")
liquid_data.resolution = 0.12            # viewport
liquid_data.render_resolution = 0.05     # render: smaller = smoother
liquid_data.threshold = 0.6
liquid = bpy.data.objects.new("Liquid", liquid_data)
scene.collection.objects.link(liquid)
liquid_data.materials.append(pearl("Pearl liquid"))

core = liquid_data.elements.new()
core.radius = 2.6
drops = []
for i in range(9):
    drops.append({
        "el": liquid_data.elements.new(),
        "turns": random.choice((1, -1, 2, -2, 1, -1)),          # whole turns per loop, so the motion closes
        "phase": random.random(),
        "rx": random.uniform(1.9, 3.3), "rz": random.uniform(1.1, 2.0),
        "bob": random.choice((1, 2, 3)), "bob_phase": random.random(),
        "radius": random.uniform(0.95, 1.5), "pulse": random.choice((1, 2)),
    })


def pose(u):
    """Set every element for loop position u in 0..1."""
    core.co = (0.25 * math.sin(TAU * u), 0.0, 0.2 * math.sin(TAU * 2 * u))
    core.radius = 2.6 + 0.18 * math.sin(TAU * 2 * u + 1.0)
    for d in drops:
        a = TAU * (d["turns"] * u + d["phase"])
        d["el"].co = (d["rx"] * math.cos(a), 0.7 * math.sin(TAU * (d["bob"] * u + d["bob_phase"])),
                      d["rz"] * math.sin(a) + 0.35 * math.sin(TAU * (d["bob"] * u + d["bob_phase"])))
        d["el"].radius = d["radius"] * (1.0 + 0.14 * math.sin(TAU * (d["pulse"] * u + d["phase"])))


for frame in range(-7, FRAMES + 10, 2):   # keys run past both ends so the curve is smooth at the loop point
    pose((frame - 1) / FRAMES)
    for el in [core] + [d["el"] for d in drops]:
        el.keyframe_insert("co", frame=frame)
        el.keyframe_insert("radius", frame=frame)

# small beads drifting the other way, for depth
bead_mats = [pbr("Bead white", (0.95, 0.95, 0.97), rough=0.2), pbr("Bead pink", (1.0, 0.35, 0.55), rough=0.25),
             pbr("Bead gold", (1.0, 0.75, 0.35), rough=0.2, metal=1.0)]
for i in range(14):
    bead = sphere(f"Bead {i}", random.uniform(0.07, 0.2), (0, 0, 0), bead_mats[i % 3], segments=32)
    turns, phase = random.choice((1, -1)), random.random()
    rx, rz, depth = random.uniform(3.4, 5.6), random.uniform(1.6, 2.7), random.uniform(-1.6, 1.6)
    for frame in range(-7, FRAMES + 10, 4):
        a = TAU * (turns * (frame - 1) / FRAMES + phase)
        bead.location = (rx * math.cos(a), depth + 0.5 * math.sin(a), rz * math.sin(a))
        bead.keyframe_insert("location", frame=frame)

# ---------- set and light: a soft pastel sweep, coloured lights from both sides ----------
sweep = cyclorama("Backdrop", pbr("Backdrop", (0.62, 0.52, 0.86), rough=0.85), width=60, depth=7, height=16, radius=5)
sweep.location = (0, 0, -3.3)
world_color((0.80, 0.72, 0.95), 0.45)
area_light("Key", (-5.5, -7.0, 6.0), (0, 0, 0), 2600, 6.0, (1.0, 0.86, 0.92))
area_light("Cyan side", (7.5, -3.0, 1.5), (0, 0, 0), 1700, 4.0, (0.45, 0.85, 1.0))
area_light("Pink side", (-7.5, -2.0, -1.0), (0, 0, 0), 1300, 4.0, (1.0, 0.45, 0.7))
area_light("Back glow", (0, 5.5, 3.0), (0, 0, 0), 900, 5.0, (1.0, 0.8, 0.6))

camera((0.0, -15.0, 0.4), (0.0, 0.0, 0.0), lens=50.0)
view(exposure=0.0)
