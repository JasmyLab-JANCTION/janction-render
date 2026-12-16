"""JANCTION AI 3D Recipes 02: a sunlit living room (one still).

Everything is built from code: no textures, no downloads, nothing to license. This script only builds the
scene, the camera and the frame range; the size, the samples and the output are set by whoever renders it.

Render on JANCTION Render (no local Blender or GPU):
    uvx janction-render render recipes/interior/scene.py --frames 1 --size 1920x1080 --samples 256 --wait
or ask your AI agent: "Render a preview of recipes/interior/scene.py with janction-render."

Render with your own Blender instead (run on Blender 5.0 and 5.2):
    blender -b -P recipes/interior/scene.py -P recipes/render_local.py -- --out out/interior.png

Prompt, real output and measured GPU time: recipes/interior/README.md
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector, noise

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


def sphere(name, radius, loc, mat, scale=(1, 1, 1), segments=48):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=segments // 2, radius=radius)
    ob = link_mesh(name, bm, mat, loc, smooth=True)
    ob.scale = scale
    return ob


def blob(name, radius, loc, mat, scale=(1, 1, 1), lumps=0.15, subdiv=4):
    """A lumpy ball (foliage, rocks): an icosphere pushed in and out by smooth noise."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    seed = Vector((random.uniform(0, 50), random.uniform(0, 50), random.uniform(0, 50)))
    for v in bm.verts:
        v.co *= 1.0 + lumps * (noise.noise(v.co * 1.7 + seed) + 0.5 * noise.noise(v.co * 4.1 + seed))
        v.co.x *= radius * scale[0]
        v.co.y *= radius * scale[1]
        v.co.z *= radius * scale[2]
    return link_mesh(name, bm, mat, loc, smooth=True)


def group(name, parts, loc=(0, 0, 0), rot_z=0.0):
    """Parent parts (built around the origin) to an empty, then place and turn the empty."""
    empty = bpy.data.objects.new(name, None)
    scene.collection.objects.link(empty)
    for part in parts:
        part.parent = empty
    empty.location = loc
    empty.rotation_euler = (0, 0, math.radians(rot_z))
    return empty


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


def point_light(name, loc, power, color=(1.0, 1.0, 1.0), radius=0.1):
    data = bpy.data.lights.new(name, "POINT")
    data.energy = power
    data.color = color
    data.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.location = loc
    return ob


def sun_light(name, direction, strength, color=(1.0, 1.0, 1.0), angle_deg=1.0):
    data = bpy.data.lights.new(name, "SUN")
    data.energy = strength
    data.color = color
    data.angle = math.radians(angle_deg)
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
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


def world_sky(sun_elevation_deg, sun_rotation_deg, strength=1.0, sun_disc=False):
    nt, bg = world_nodes("Sky")
    sky = nt.nodes.new("ShaderNodeTexSky")
    for kind in ("MULTIPLE_SCATTERING", "NISHITA"):   # Blender 5.x, then 4.x
        try:
            sky.sky_type = kind
            break
        except TypeError:
            continue
    sky.sun_elevation = math.radians(sun_elevation_deg)
    sky.sun_rotation = math.radians(sun_rotation_deg)
    sky.sun_disc = sun_disc
    bg.inputs["Strength"].default_value = strength
    nt.links.new(sky.outputs[0], bg.inputs["Color"])
    return bg


def view(look="AgX - Medium High Contrast", exposure=0.0):
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = look
    except Exception:
        pass
    scene.view_settings.exposure = exposure


# ---------- the scene ----------
random.seed(11)
scene.frame_start = scene.frame_end = 1


def plank_floor(name, c1, c2):
    mat, bsdf = new_material(name)
    nt = mat.node_tree
    coord = nt.nodes.new("ShaderNodeTexCoord")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.5
    brick.inputs["Color1"].default_value = (*c1, 1.0)
    brick.inputs["Color2"].default_value = (*c2, 1.0)
    brick.inputs["Mortar"].default_value = (c1[0] * 0.3, c1[1] * 0.3, c1[2] * 0.3, 1.0)
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = 0.003
    brick.inputs["Brick Width"].default_value = 1.35
    brick.inputs["Row Height"].default_value = 0.14
    nt.links.new(coord.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(brick.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.32
    return add_noise_bump(mat, scale=40.0, strength=0.03, detail=6.0)


def sheer(name):
    """A thin curtain that glows when the sun hits it."""
    mat, _ = new_material(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix_a = nt.nodes.new("ShaderNodeMixShader")
    mix_b = nt.nodes.new("ShaderNodeMixShader")
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    diffuse = nt.nodes.new("ShaderNodeBsdfDiffuse")
    through = nt.nodes.new("ShaderNodeBsdfTranslucent")
    for node in (diffuse, through):
        node.inputs["Color"].default_value = (0.95, 0.93, 0.88, 1.0)
    mix_b.inputs[0].default_value = 0.6
    nt.links.new(diffuse.outputs[0], mix_b.inputs[1])
    nt.links.new(through.outputs[0], mix_b.inputs[2])
    mix_a.inputs[0].default_value = 0.6
    nt.links.new(clear.outputs[0], mix_a.inputs[1])
    nt.links.new(mix_b.outputs[0], mix_a.inputs[2])
    nt.links.new(mix_a.outputs[0], out.inputs["Surface"])
    return mat


# ---------- materials ----------
WARM = (1.0, 0.78, 0.52)
plaster = add_noise_bump(pbr("Plaster", (0.86, 0.83, 0.78), rough=0.9), scale=60.0, strength=0.03)
ceiling_mat = pbr("Ceiling", (0.9, 0.89, 0.87), rough=0.95)
oak = plank_floor("Oak floor", (0.50, 0.33, 0.19), (0.40, 0.25, 0.14))
walnut = pbr("Walnut", (0.20, 0.11, 0.06), rough=0.4)
light_wood = pbr("Light wood", (0.56, 0.40, 0.25), rough=0.45)
fabric = add_noise_bump(pbr("Linen", (0.80, 0.74, 0.64), rough=0.95, **{"Sheen Weight": 0.4}), scale=220.0, strength=0.15)
terracotta = add_noise_bump(pbr("Terracotta", (0.60, 0.25, 0.14), rough=0.9, **{"Sheen Weight": 0.4}), scale=200.0, strength=0.15)
sage = add_noise_bump(pbr("Sage", (0.36, 0.42, 0.30), rough=0.9, **{"Sheen Weight": 0.4}), scale=200.0, strength=0.15)
rug_mat = add_noise_bump(pbr("Rug", (0.78, 0.73, 0.66), rough=1.0, **{"Sheen Weight": 0.6}), scale=90.0, strength=0.5)
black = pbr("Black metal", (0.02, 0.02, 0.022), rough=0.4, metal=1.0)
brass = pbr("Brass", (0.80, 0.58, 0.26), rough=0.28, metal=1.0)
ceramic = pbr("Ceramic", (0.90, 0.88, 0.84), rough=0.25)
clay = pbr("Clay pot", (0.55, 0.30, 0.20), rough=0.8)
leaf = pbr("Leaf", (0.07, 0.20, 0.06), rough=0.45)
leaf_dark = pbr("Leaf dark", (0.04, 0.13, 0.05), rough=0.45)
canvas = pbr("Canvas", (0.90, 0.87, 0.80), rough=0.9)
window_glass = clear_glass("Window glass", blend=0.05)
curtain = sheer("Sheer curtain")
shade = emission("Lamp shade", WARM, 2.2)
book_colors = [(0.62, 0.25, 0.16), (0.16, 0.28, 0.36), (0.80, 0.72, 0.55), (0.25, 0.33, 0.24), (0.86, 0.84, 0.80),
               (0.12, 0.12, 0.13), (0.70, 0.50, 0.24)]
books = [pbr(f"Book {i}", c, rough=0.7) for i, c in enumerate(book_colors)]

# ---------- the room: 6.6 x 5.2 x 2.8 m, a wall of glass on the west side ----------
W, D, H = 6.6, 5.2, 2.8
box("Floor", (W, D, 0.1), (0, 0, -0.05), oak)
box("Ceiling", (W + 0.4, D + 0.4, 0.1), (0, 0, H + 0.05), ceiling_mat)
box("Wall north", (W + 0.4, 0.2, H), (0, D / 2 + 0.1, H / 2), plaster)
box("Wall south", (W + 0.4, 0.2, H), (0, -D / 2 - 0.1, H / 2), plaster)
box("Wall east", (0.2, D, H), (W / 2 + 0.1, 0, H / 2), plaster)
box("Wall west pier S", (0.2, 0.9, H), (-W / 2 - 0.1, -2.15, H / 2), plaster)
box("Wall west pier N", (0.2, 0.5, H), (-W / 2 - 0.1, 2.35, H / 2), plaster)
box("Wall west header", (0.2, 3.8, 0.3), (-W / 2 - 0.1, 0.2, H - 0.15), plaster)
box("Skirting north", (W, 0.02, 0.09), (0, D / 2 - 0.01, 0.045), ceiling_mat)
box("Skirting east", (0.02, D, 0.09), (W / 2 - 0.01, 0, 0.045), ceiling_mat)
# window: 3.8 m wide, floor to header
box("Window glass", (0.02, 3.8, 2.5), (-W / 2 - 0.1, 0.2, 1.25), window_glass)
for y in (-1.7, -0.43, 0.83, 2.1):
    box(f"Mullion {y}", (0.06, 0.05, 2.5), (-W / 2 - 0.1, y, 1.25), black)
for z in (0.03, 2.47):
    box(f"Window rail {z}", (0.06, 3.8, 0.06), (-W / 2 - 0.1, 0.2, z), black)


def curtain_sheet(name, y0, width):
    bm = bmesh.new()
    cols = 60
    lower, upper = [], []
    for i in range(cols + 1):
        t = i / cols
        x = 0.06 * math.sin(t * width * 11.0) + 0.02 * math.sin(t * width * 29.0)
        lower.append(bm.verts.new((x, y0 + t * width, 0.03)))
        upper.append(bm.verts.new((x * 0.6, y0 + t * width, 2.5)))
    for i in range(cols):
        bm.faces.new((lower[i], lower[i + 1], upper[i + 1], upper[i]))
    return link_mesh(name, bm, curtain, (-W / 2 + 0.12, 0, 0), smooth=True)


curtain_sheet("Curtain S", -1.75, 0.95)
curtain_sheet("Curtain N", 1.35, 0.8)
cylinder("Curtain rod", 0.012, 4.0, (-W / 2 + 0.12, 0.2, 2.53), black, segments=12, rot=(math.radians(90), 0, 0))

# outside: a terrace and a tree whose leaves break the sun into patches
box("Terrace", (9.0, 14.0, 0.1), (-W / 2 - 4.7, 0, -0.06), pbr("Terrace", (0.24, 0.17, 0.12), rough=0.7))
box("Garden", (80, 80, 0.1), (-W / 2 - 30, 0, -0.2), pbr("Garden", (0.10, 0.19, 0.06), rough=1.0))
for i in range(150):   # the crown of a tree over the terrace: hidden from the camera, only its shadow shows
    crown = blob(f"Outside leaves {i}", random.uniform(0.07, 0.2),
                 (-W / 2 - random.uniform(3.2, 6.4), random.uniform(-3.6, 1.2), random.uniform(3.3, 5.6)),
                 leaf if i % 2 else leaf_dark, lumps=0.25, subdiv=2)
    crown.visible_camera = False
box("Hedge", (1.0, 16.0, 1.0), (-W / 2 - 9.6, 0, 0.5), add_noise_bump(pbr("Hedge", (0.03, 0.09, 0.03), rough=0.9),
                                                                      scale=30.0, strength=1.0), 0.12)
garden_green = [pbr(f"Garden green {i}", c, rough=0.9) for i, c in enumerate(((0.05, 0.14, 0.05), (0.07, 0.17, 0.06), (0.04, 0.11, 0.05)))]
for i in range(40):   # a band of shrubs behind the hedge: overlapping shapes, so it reads as one mass
    blob(f"Shrub {i}", random.uniform(1.0, 1.9),
         (-W / 2 - random.uniform(13.0, 18.0), -22 + i * 1.1 + random.uniform(-0.4, 0.4), random.uniform(0.5, 1.5)),
         garden_green[i % 3], scale=(1.0, 1.0, random.uniform(0.8, 1.2)), lumps=0.2, subdiv=4)
for i, y in enumerate((-9.5, -1.5, 3.2, 11.0)):   # a few tall slim trees for the skyline
    height = random.uniform(5.5, 7.5)
    blob(f"Tall tree {i}", 1.0, (-W / 2 - random.uniform(20.0, 24.0), y, height / 2), garden_green[i % 3],
         scale=(1.0, 1.0, height / 2), lumps=0.12, subdiv=4)

# ---------- sofa against the north wall ----------
def sofa():
    parts = [box("Sofa base", (2.5, 0.98, 0.2), (0, 0, 0.27), fabric, 0.04)]
    for sx in (-0.6, 0.6):
        parts.append(box(f"Seat {sx}", (1.17, 0.8, 0.2), (sx, -0.06, 0.47), fabric, 0.07))
        parts.append(box(f"Back {sx}", (1.15, 0.22, 0.52), (sx, 0.36, 0.72), fabric, 0.09, rot=(math.radians(-9), 0, 0)))
    for sx in (-1.2, 1.2):
        parts.append(box(f"Arm {sx}", (0.2, 0.98, 0.42), (sx, 0, 0.5), fabric, 0.08))
    for sx in (-1.1, 1.1):
        for sy in (-0.38, 0.38):
            parts.append(cylinder(f"Sofa leg {sx}{sy}", 0.022, 0.17, (sx, sy, 0.085), light_wood, segments=16))
    parts.append(box("Pillow 1", (0.44, 0.15, 0.44), (-0.85, 0.12, 0.76), terracotta, 0.07, rot=(math.radians(-20), 0, math.radians(8))))
    parts.append(box("Pillow 2", (0.40, 0.14, 0.40), (-0.42, 0.16, 0.74), sage, 0.07, rot=(math.radians(-16), 0, math.radians(-10))))
    parts.append(box("Pillow 3", (0.42, 0.15, 0.42), (0.88, 0.13, 0.75), canvas, 0.07, rot=(math.radians(-18), 0, math.radians(-6))))
    return parts


group("Sofa", sofa(), (-0.45, 2.02, 0))

# ---------- armchair in the foreground, turned to the table ----------
def armchair():
    parts = [box("Chair seat", (0.72, 0.72, 0.24), (0, 0, 0.36), terracotta, 0.1),
             box("Chair back", (0.72, 0.2, 0.55), (0, 0.3, 0.62), terracotta, 0.09, rot=(math.radians(-12), 0, 0))]
    for sx in (-0.4, 0.4):
        parts.append(box(f"Chair arm {sx}", (0.12, 0.74, 0.3), (sx, 0.0, 0.48), terracotta, 0.055))
    for sx in (-0.33, 0.33):
        for sy in (-0.3, 0.3):
            parts.append(cylinder(f"Chair leg {sx}{sy}", 0.018, 0.26, (sx, sy, 0.13), walnut, segments=16,
                                  rot=(math.radians(8 * (1 if sy > 0 else -1)), math.radians(-8 * (1 if sx > 0 else -1)), 0)))
    return parts


group("Armchair", armchair(), (1.55, 0.05, 0), rot_z=118.0)

# ---------- rug, nesting tables, things on them ----------
box("Rug", (3.3, 2.3, 0.025), (-0.5, 0.55, 0.0125), rug_mat, 0.01)
cylinder("Table top", 0.48, 0.035, (-0.55, 0.6, 0.40), walnut, bevel_width=0.008)
for k in range(3):
    a = math.radians(90 + k * 120)
    cylinder(f"Table leg {k}", 0.014, 0.4, (-0.55 + 0.32 * math.cos(a), 0.6 + 0.32 * math.sin(a), 0.2), black, segments=12)
cylinder("Side table top", 0.3, 0.03, (0.05, 0.25, 0.3), pbr("Travertine", (0.76, 0.70, 0.62), rough=0.5), bevel_width=0.008)
cylinder("Side table stem", 0.1, 0.29, (0.05, 0.25, 0.145), pbr("Travertine base", (0.72, 0.66, 0.58), rough=0.55))
for i, (dx, dy, sz, rz) in enumerate(((0.0, 0.0, (0.30, 0.22, 0.03), 12), (0.01, 0.0, (0.27, 0.2, 0.025), -6),
                                      (0.0, 0.01, (0.24, 0.17, 0.02), 20))):
    box(f"Table book {i}", sz, (-0.72 + dx, 0.72 + dy, 0.432 + i * 0.028), books[(i * 2) % len(books)], 0.003,
        rot=(0, 0, math.radians(rz)))
cylinder("Vase", 0.07, 0.24, (-0.38, 0.46, 0.54), ceramic, radius_top=0.035, bevel_width=0.01)
for k in range(5):
    a = k * 1.3
    cylinder(f"Branch {k}", 0.004, 0.62, (-0.38 + 0.05 * math.cos(a), 0.46 + 0.05 * math.sin(a), 0.94), walnut, segments=6,
             rot=(math.radians(9 * math.sin(a)), math.radians(9 * math.cos(a)), 0))
    sphere(f"Seed head {k}", 0.022, (-0.38 + 0.1 * math.cos(a), 0.46 + 0.1 * math.sin(a), 1.24), canvas, segments=12)
cylinder("Cup", 0.04, 0.07, (0.1, 0.2, 0.35), ceramic, radius_top=0.045, segments=24)

# ---------- art above the sofa ----------
box("Art frame", (1.5, 0.03, 1.0), (-0.45, D / 2 - 0.02, 1.62), light_wood, 0.004)
box("Art canvas", (1.4, 0.01, 0.9), (-0.45, D / 2 - 0.04, 1.62), canvas)
cylinder("Art sun", 0.26, 0.008, (-0.72, D / 2 - 0.05, 1.72), terracotta, rot=(math.radians(90), 0, 0))
box("Art hill", (0.9, 0.008, 0.3), (-0.2, D / 2 - 0.05, 1.33), sage)
box("Art line", (1.1, 0.008, 0.012), (-0.45, D / 2 - 0.052, 1.5), black)

# ---------- shelves and a lamp on the right ----------
for z in (1.05, 1.5, 1.95):
    box(f"Shelf {z}", (1.5, 0.24, 0.035), (2.3, D / 2 - 0.12, z), light_wood, 0.004)
    x = 1.62
    while x < 2.9:
        if random.random() < 0.72:
            w, h = random.uniform(0.025, 0.05), random.uniform(0.18, 0.28)
            box(f"Book {z}{x:.2f}", (w, 0.17, h), (x, D / 2 - 0.13, z + 0.018 + h / 2), random.choice(books),
                rot=(0, math.radians(random.choice((0, 0, 0, 7))), 0))
            x += w + 0.004
        else:
            x += 0.16
sphere("Shelf ball", 0.07, (2.85, D / 2 - 0.13, 1.59), brass)
cylinder("Shelf pot", 0.06, 0.1, (1.72, D / 2 - 0.13, 2.02), clay, radius_top=0.07, segments=24)
for k in range(7):
    a = k * 0.9
    sphere(f"Shelf leaf {k}", 0.07, (1.72 + 0.09 * math.cos(a), D / 2 - 0.13 + 0.05 * math.sin(a), 2.1 + 0.03 * (k % 3) - 0.04 * k / 7),
           leaf, scale=(1.0, 0.5, 0.25), segments=16)
cylinder("Lamp base", 0.14, 0.02, (1.35, 2.15, 0.01), black, segments=32)
cylinder("Lamp stem", 0.012, 1.42, (1.35, 2.15, 0.72), brass, segments=12)
cylinder("Lamp shade", 0.2, 0.28, (1.35, 2.15, 1.52), shade, radius_top=0.15)
point_light("Lamp light", (1.35, 2.15, 1.42), 28, WARM, radius=0.08)

# ---------- a tall plant by the window ----------
PX, PY = -2.55, 1.85
cylinder("Planter", 0.24, 0.42, (PX, PY, 0.21), ceramic, radius_top=0.27, bevel_width=0.012)
cylinder("Soil", 0.25, 0.02, (PX, PY, 0.4), pbr("Soil", (0.05, 0.035, 0.03), rough=1.0), segments=24)
for k in range(15):
    a = k * 2.399
    reach = 0.12 + 0.45 * ((k * 7) % 10) / 10.0
    height = 0.75 + 1.1 * k / 14.0
    tip = Vector((PX + reach * math.cos(a), PY + reach * math.sin(a), height))
    root = Vector((PX + 0.03 * math.cos(a), PY + 0.03 * math.sin(a), 0.4))
    mid = (tip + root) / 2
    stem = cylinder(f"Stem {k}", 0.007, (tip - root).length, mid, leaf_dark, segments=6)
    stem.rotation_euler = (tip - root).to_track_quat("Z", "Y").to_euler()
    size = 0.2 + 0.06 * (k % 3)
    blade = sphere(f"Leaf {k}", size, tip, leaf if k % 3 else leaf_dark, scale=(1.0, 0.62, 0.035), segments=24)
    blade.rotation_euler = (math.radians(18 * math.sin(k * 1.7)), math.radians(-28 - 22 * ((k * 3) % 5) / 5.0), a)

# ---------- light: low morning sun through the leaves, sky for the fill ----------
world_sky(sun_elevation_deg=24.0, sun_rotation_deg=250.0, strength=0.14)
sun_light("Sun", direction=(1.0, 0.42, -0.5), strength=7.0, color=(1.0, 0.84, 0.64), angle_deg=1.2)
area_light("Window fill", (-W / 2 + 0.25, 0.2, 1.4), (0.0, 0.2, 1.2), 45, 3.4, (0.86, 0.92, 1.0), size_y=2.2)

camera((2.5, -2.3, 1.22), (-1.05, 1.5, 0.9), lens=21.0)
view(exposure=0.0)
