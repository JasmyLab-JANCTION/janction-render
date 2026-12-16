"""JANCTION AI 3D Recipes 03: a perfume bottle hero shot (one still).

Everything is built from code: no textures, no downloads, nothing to license. This script only builds the
scene, the camera and the frame range; the size, the samples and the output are set by whoever renders it.

Render on JANCTION Render (no local Blender or GPU):
    uvx janction-render render recipes/product/scene.py --frames 1 --size 1920x1080 --samples 384 --wait
or ask your AI agent: "Render a preview of recipes/product/scene.py with janction-render."

Render with your own Blender instead (run on Blender 5.0 and 5.2):
    blender -b -P recipes/product/scene.py -P recipes/render_local.py -- --out out/product.png

Prompt, real output and measured GPU time: recipes/product/README.md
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


def emission(name, color, strength):
    mat, bsdf = new_material(name)
    bsdf.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def glass(name, color=(1.0, 1.0, 1.0), rough=0.0, ior=1.5):
    return pbr(name, color, rough=rough, **{"Transmission Weight": 1.0, "IOR": ior})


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


def sphere(name, radius, loc, mat, scale=(1, 1, 1), segments=48):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=segments // 2, radius=radius)
    ob = link_mesh(name, bm, mat, loc, smooth=True)
    ob.scale = scale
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


# ---------- the scene ----------
random.seed(3)
scene.frame_start = scene.frame_end = 1

# ---------- materials ----------
GOLD = (1.0, 0.74, 0.32)
gold = pbr("Gold", GOLD, rough=0.16, metal=1.0)
gold_soft = pbr("Brushed gold", GOLD, rough=0.34, metal=1.0)
bottle_glass = glass("Bottle glass", (1.0, 1.0, 1.0), rough=0.0, ior=1.5)
perfume = glass("Perfume", (1.0, 0.50, 0.12), rough=0.0, ior=1.36)
onyx = add_noise_bump(pbr("Onyx", (0.012, 0.012, 0.014), rough=0.26, **{"Coat Weight": 0.35}), scale=3.0, strength=0.015)
floor_mat = pbr("Black mirror", (0.008, 0.008, 0.01), rough=0.07)
wall_mat = pbr("Backdrop", (0.02, 0.016, 0.014), rough=0.8)
halo = emission("Halo", (1.0, 0.42, 0.10), 0.95)

# ---------- set: a black mirror floor, a backdrop, a glowing disc ----------
box("Floor", (40, 40, 0.1), (0, 6, -0.05), floor_mat)
box("Backdrop", (40, 0.2, 20), (0, 9.0, 8), wall_mat)
cylinder("Halo", 1.75, 0.02, (0.35, 4.2, 1.55), halo, segments=128, rot=(math.radians(90), 0, 0))
torus("Halo ring", 2.2, 0.012, (0.35, 4.15, 1.55), gold, rot=(math.radians(90), 0, 0), major_segments=160, minor_segments=12)

# podiums
cylinder("Podium", 1.15, 0.22, (0, 0, 0.11), onyx, segments=128, bevel_width=0.012)
cylinder("Podium ring", 1.17, 0.02, (0, 0, 0.03), gold, segments=128)
cylinder("Podium small", 0.42, 0.62, (-1.5, 0.9, 0.31), onyx, segments=96, bevel_width=0.01)
cylinder("Podium low", 0.55, 0.1, (1.55, 0.5, 0.05), onyx, segments=96, bevel_width=0.008)
sphere("Gold sphere L", 0.2, (-1.5, 0.9, 0.82), gold, segments=64)
sphere("Gold sphere R", 0.13, (1.5, 0.45, 0.23), gold, segments=64)
sphere("Gold sphere S", 0.07, (0.8, -0.62, 0.29), gold, segments=48)
sphere("Gold sphere T", 0.045, (-0.72, -0.7, 0.265), gold, segments=48)

# ---------- the bottle (about 1.5 units tall), built around the origin and turned a little ----------
Z = 0.22
parts = [
    box("Bottle", (0.86, 0.36, 1.02), (0, 0, 0.51), bottle_glass, 0.07),
    box("Perfume", (0.72, 0.22, 0.70), (0, 0, 0.47), perfume, 0.045),
    cylinder("Neck", 0.105, 0.12, (0, 0, 1.07), bottle_glass, segments=48),
    cylinder("Collar", 0.14, 0.05, (0, 0, 1.135), gold, segments=64, bevel_width=0.008),
    cylinder("Cap", 0.2, 0.34, (0, 0, 1.33), gold, segments=8, bevel_width=0.012),
    cylinder("Cap top", 0.15, 0.02, (0, 0, 1.505), gold_soft, segments=8),
    cylinder("Tube", 0.012, 0.74, (0, 0, 0.6), pbr("Tube", (0.9, 0.9, 0.9), rough=0.3), segments=12),
    box("Label frame", (0.46, 0.006, 0.30), (0, -0.183, 0.56), gold_soft, 0.002),
    box("Label", (0.43, 0.008, 0.27), (0, -0.184, 0.56), pbr("Label", (0.012, 0.011, 0.011), rough=0.6)),
    text("Label title", "No. 7", 0.105, (0, -0.19, 0.60), gold, rot=(math.radians(90), 0, 0), extrude=0.003),
    text("Label sub", "EAU DE PARFUM", 0.031, (0, -0.19, 0.50), gold, rot=(math.radians(90), 0, 0), extrude=0.002, spacing=1.25),
]
for part in parts:   # the cap is an octagon: keep its facets flat
    if part.name in ("Cap", "Cap top"):
        for poly in part.data.polygons:
            poly.use_smooth = False
group("Perfume bottle", parts, (0, 0, Z), rot_z=-17.0)

# ---------- light: two strips for the glass edges, a soft top, the halo does the rest ----------
world_color((0.01, 0.01, 0.012), 1.0)
area_light("Strip left", (-2.6, -1.6, 1.5), (0, 0, 0.9), 520, 0.5, (1.0, 0.96, 0.9), size_y=3.2)
area_light("Strip right", (2.7, 1.5, 1.7), (0, 0, 0.9), 700, 0.45, (1.0, 0.9, 0.78), size_y=3.4)
area_light("Top", (0.2, -0.3, 4.2), (0, 0, 0.8), 260, 2.4)
area_light("Front fill", (0.8, -5.0, 1.0), (0, 0, 0.8), 70, 3.0, (1.0, 0.95, 0.9))

camera((0.85, -9.0, 1.2), (0.08, 0, 0.9), lens=85.0, fstop=6.3, focus=(0, -0.2, 0.9))
view(exposure=0.0)
