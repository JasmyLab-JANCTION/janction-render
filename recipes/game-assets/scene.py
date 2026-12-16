"""JANCTION AI 3D Recipes 05: an isometric dungeon treasure room (one still).

Everything is built from code: no textures, no downloads, nothing to license. This script only builds the
scene, the camera and the frame range; the size, the samples and the output are set by whoever renders it.

Render on JANCTION Render (no local Blender or GPU):
    uvx janction-render render recipes/game-assets/scene.py --frames 1 --size 1920x1080 --samples 256 --wait
or ask your AI agent: "Render a preview of recipes/game-assets/scene.py with janction-render."

Render with your own Blender instead (run on Blender 5.0 and 5.2):
    blender -b -P recipes/game-assets/scene.py -P recipes/render_local.py -- --out out/game-assets.png

Prompt, real output and measured GPU time: recipes/game-assets/README.md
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
random.seed(21)
scene.frame_start = scene.frame_end = 1

# ---------- materials: a small flat palette, like a game's ----------
stones = [pbr(f"Stone {i}", c, rough=0.85) for i, c in enumerate(
    ((0.30, 0.31, 0.34), (0.24, 0.25, 0.29), (0.36, 0.36, 0.38), (0.27, 0.30, 0.30)))]
moss = pbr("Moss", (0.16, 0.30, 0.14), rough=0.9)
floor_stones = [pbr(f"Floor {i}", c, rough=0.8) for i, c in enumerate(
    ((0.40, 0.37, 0.34), (0.34, 0.32, 0.31), (0.45, 0.41, 0.36)))]
earth = pbr("Earth", (0.20, 0.13, 0.09), rough=0.95)
bedrock = pbr("Bedrock", (0.13, 0.13, 0.16), rough=0.9)
wood = pbr("Wood", (0.38, 0.22, 0.11), rough=0.7)
wood_dark = pbr("Dark wood", (0.22, 0.12, 0.06), rough=0.7)
iron = pbr("Iron", (0.10, 0.10, 0.12), rough=0.45, metal=0.9)
steel = pbr("Steel", (0.78, 0.80, 0.84), rough=0.42, metal=1.0)
gold = pbr("Gold", (1.0, 0.72, 0.22), rough=0.25, metal=1.0)
cloth = pbr("Banner", (0.55, 0.06, 0.07), rough=0.85)
wax = pbr("Wax", (0.90, 0.85, 0.72), rough=0.6)
flame_out = emission("Flame", (1.0, 0.24, 0.02), 3.2)
flame_in = emission("Flame core", (1.0, 0.55, 0.10), 6.0)
gems = [pbr(n, c, rough=0.05, **{"Emission Color": (*c, 1.0), "Emission Strength": 1.5, "Coat Weight": 1.0})
        for n, c in (("Ruby", (0.9, 0.03, 0.08)), ("Emerald", (0.03, 0.75, 0.25)), ("Sapphire", (0.05, 0.25, 0.95)))]
potions = [pbr(n, c, rough=0.08, **{"Emission Color": (*c, 1.0), "Emission Strength": 1.6, "Coat Weight": 1.0})
           for n, c in (("Health", (0.95, 0.08, 0.10)), ("Mana", (0.10, 0.35, 1.0)), ("Poison", (0.25, 0.95, 0.20)))]
shroom = pbr("Glow cap", (0.2, 0.8, 1.0), rough=0.4, **{"Emission Color": (0.15, 0.7, 1.0, 1.0), "Emission Strength": 1.6})
WARM = (1.0, 0.55, 0.22)

# ---------- the diorama base and a 6 x 6 floor of worn slabs ----------
box("Earth", (6.6, 6.6, 0.5), (0, 0, -0.45), earth, 0.06)
box("Bedrock", (6.3, 6.3, 0.7), (0, 0, -1.0), bedrock, 0.1)
for ix in range(6):
    for iy in range(6):
        tilt = (math.radians(random.uniform(-1.5, 1.5)), math.radians(random.uniform(-1.5, 1.5)), 0)
        box(f"Slab {ix}{iy}", (0.94, 0.94, 0.22), (-2.5 + ix, -2.5 + iy, -0.11 + random.uniform(-0.025, 0.025)),
            random.choice(floor_stones), 0.04, rot=tilt)


def brick_wall(along, fixed, start, end, rows=5, gap=None):
    """A wall of staggered blocks; the top row is broken. gap = (from, to, height) leaves a doorway."""
    for row in range(rows):
        pos = start - (0.5 if row % 2 else 0.0)
        while pos < end:
            a, b = max(pos, start), min(pos + 1.0, end)
            pos += 1.0
            mid, length, z = (a + b) / 2, b - a - 0.04, 0.25 + row * 0.5
            if length < 0.15:
                continue
            if gap and gap[0] - 0.05 < mid < gap[1] + 0.05 and z < gap[2]:
                continue
            if row == rows - 1 and random.random() < 0.4:
                continue
            mat = moss if random.random() < 0.08 else random.choice(stones)
            depth = 0.5 + random.uniform(-0.04, 0.04)
            size = (length, depth, 0.46) if along == "x" else (depth, length, 0.46)
            loc = (mid, fixed, z) if along == "x" else (fixed, mid, z)
            box(f"Block {along}{row}{mid:.1f}", size, loc, mat, 0.045)


brick_wall("y", -3.25, -3.0, 3.5)
brick_wall("x", 3.25, -3.0, 3.0, gap=(0.45, 1.75, 2.0))

# door in the north wall
for i in range(4):
    box(f"Door plank {i}", (0.31, 0.1, 1.95), (0.62 + i * 0.325, 3.12, 0.98), wood if i % 2 else wood_dark, 0.02)
for z in (0.45, 1.5):
    box(f"Door band {z}", (1.34, 0.04, 0.1), (1.1, 3.05, z), iron, 0.01)
torus("Door ring", 0.09, 0.018, (1.5, 3.02, 1.0), iron, rot=(math.radians(90), 0, 0), major_segments=24, minor_segments=8)
box("Lintel", (1.7, 0.56, 0.3), (1.1, 3.25, 2.15), stones[2], 0.05)


def torch(loc, toward):
    """A wall torch; toward = the direction it leans into the room."""
    x, y, z = loc
    dx, dy = toward
    box(f"Bracket {x}{y}", (0.16, 0.16, 0.1), (x, y, z - 0.25), iron, 0.02)
    stick = cylinder(f"Torch {x}{y}", 0.045, 0.6, (x + dx * 0.12, y + dy * 0.12, z), wood_dark, segments=8)
    stick.rotation_euler = (math.radians(-22) * dy, math.radians(22) * dx, 0)
    top = (x + dx * 0.24, y + dy * 0.24, z + 0.36)
    cylinder(f"Torch cup {x}{y}", 0.09, 0.12, (top[0], top[1], top[2] - 0.06), iron, segments=8, radius_top=0.12)
    blob(f"Flame {x}{y}", 0.13, (top[0], top[1], top[2] + 0.14), flame_out, scale=(1, 1, 1.9), lumps=0.25, subdiv=2)
    blob(f"Flame core {x}{y}", 0.07, (top[0], top[1], top[2] + 0.1), flame_in, scale=(1, 1, 1.6), lumps=0.2, subdiv=2)
    point_light(f"Torch light {x}{y}", (top[0] + dx * 0.25, top[1] + dy * 0.25, top[2] + 0.15), 260, WARM, radius=0.12)


torch((-2.95, 0.9, 1.55), (1, 0))
torch((-1.15, 2.95, 1.55), (0, -1))

# ---------- treasure chest, open, with a glow of its own ----------
def chest():
    parts = [box("Chest", (1.15, 0.72, 0.5), (0, 0, 0.25), wood, 0.03),
             box("Chest inside", (1.05, 0.62, 0.02), (0, 0, 0.5), wood_dark)]
    for sx in (-0.42, 0.0, 0.42):
        parts.append(box(f"Chest band {sx}", (0.1, 0.76, 0.54), (sx, 0, 0.25), iron, 0.012))
    parts.append(box("Lock", (0.16, 0.06, 0.18), (0, -0.39, 0.38), gold, 0.02))
    parts.append(blob("Gold pile", 0.42, (0, 0, 0.5), gold, scale=(1.15, 0.65, 0.45), lumps=0.2, subdiv=3))
    for i in range(46):
        a, r = random.uniform(0, 6.28), random.uniform(0.0, 0.42)
        parts.append(cylinder(f"Coin {i}", 0.055, 0.014, (r * math.cos(a) * 1.1, r * math.sin(a) * 0.6, 0.6 + 0.12 * (1 - r / 0.42)
                                                           + random.uniform(-0.02, 0.03)), gold, segments=12,
                              rot=(random.uniform(-0.6, 0.6), random.uniform(-0.6, 0.6), 0)))
    for i, (gx, gy) in enumerate(((-0.25, -0.1), (0.2, 0.08), (0.05, -0.18))):
        gem = blob(f"Gem {i}", 0.075, (gx, gy, 0.74), gems[i], lumps=0.0, subdiv=1)
        for poly in gem.data.polygons:
            poly.use_smooth = False
        parts.append(gem)
    return parts


chest_group = group("Treasure chest", chest(), (0.7, -0.45, 0.0), rot_z=-24.0)
lid_parts = [box("Lid", (1.15, 0.72, 0.24), (0, 0.36, 0.12), wood, 0.07)]
for sx in (-0.42, 0.0, 0.42):
    lid_parts.append(box(f"Lid band {sx}", (0.1, 0.76, 0.27), (sx, 0.36, 0.12), iron, 0.03))
lid = group("Chest lid", lid_parts, (0, 0.36, 0.5))
lid.parent = chest_group
lid.rotation_euler = (math.radians(72), 0, math.radians(180))
point_light("Chest glow", (0.7, -0.5, 1.1), 230, (1.0, 0.78, 0.3), radius=0.2)
point_light("Sword glint", (-0.5, -2.6, 1.5), 30, (0.6, 0.75, 1.0), radius=0.1)
for i in range(14):   # coins that rolled out
    a, r = random.uniform(-2.6, -0.4), random.uniform(0.75, 1.5)
    cylinder(f"Floor coin {i}", 0.055, 0.014, (0.7 + r * math.cos(a), -0.45 + r * math.sin(a), 0.012), gold, segments=12)

# ---------- barrels, crates, a table of potions ----------
def barrel(x, y):
    parts = [cylinder(f"Barrel {x}", 0.34, 0.9, (0, 0, 0.45), wood, segments=14),
             cylinder(f"Barrel belly {x}", 0.375, 0.42, (0, 0, 0.45), wood, segments=14),
             cylinder(f"Barrel top {x}", 0.3, 0.02, (0, 0, 0.9), wood_dark, segments=14)]
    for z in (0.12, 0.26, 0.64, 0.78):
        parts.append(cylinder(f"Hoop {x}{z}", 0.36 if z in (0.12, 0.78) else 0.385, 0.05, (0, 0, z), iron, segments=14))
    return group(f"Barrel group {x}", parts, (x, y, 0.0))


barrel(-2.25, 2.25)
barrel(-1.4, 2.4)
small = barrel(-2.3, 1.35)
small.scale = (0.75, 0.75, 0.75)


def crate(x, y, size, turn):
    parts = [box(f"Crate {x}", (size - 0.06,) * 3, (0, 0, size / 2), wood, 0.01)]
    half, beam = size / 2, 0.09
    for a in (-1, 1):
        for b in (-1, 1):
            parts.append(box(f"Beam x {x}{a}{b}", (size, beam, beam), (0, a * (half - beam / 2), size / 2 + b * (half - beam / 2)), wood_dark, 0.012))
            parts.append(box(f"Beam y {x}{a}{b}", (beam, size, beam), (a * (half - beam / 2), 0, size / 2 + b * (half - beam / 2)), wood_dark, 0.012))
            parts.append(box(f"Beam z {x}{a}{b}", (beam, beam, size), (a * (half - beam / 2), b * (half - beam / 2), size / 2), wood_dark, 0.012))
    return group(f"Crate group {x}", parts, (x, y, 0.0), rot_z=turn)


crate(2.2, 2.2, 0.85, 8)
crate(2.3, 1.2, 0.65, -14)
top_crate = crate(2.15, 2.15, 0.5, 30)
top_crate.location.z = 0.85

box("Table top", (1.2, 0.7, 0.07), (-2.15, -0.75, 0.72), wood, 0.02)
for sx in (-0.5, 0.5):
    for sy in (-0.27, 0.27):
        box(f"Table leg {sx}{sy}", (0.08, 0.08, 0.7), (-2.15 + sx, -0.75 + sy, 0.35), wood_dark, 0.01)
for i, px in enumerate((-2.5, -2.2, -1.9)):
    sphere(f"Potion {i}", 0.12, (px, -0.8 + 0.08 * (i % 2), 0.87), potions[i], segments=20)
    cylinder(f"Potion neck {i}", 0.04, 0.12, (px, -0.8 + 0.08 * (i % 2), 1.0), potions[i], segments=12)
    cylinder(f"Cork {i}", 0.045, 0.05, (px, -0.8 + 0.08 * (i % 2), 1.08), wood, segments=12)
    point_light(f"Potion light {i}", (px + 0.15, -0.95, 0.95), 5, potions[i].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value[:3], radius=0.05)
cylinder("Candle", 0.045, 0.2, (-1.72, -0.55, 0.855), wax, segments=12)
blob("Candle flame", 0.03, (-1.72, -0.55, 0.99), flame_in, scale=(1, 1, 1.8), lumps=0.1, subdiv=2)
point_light("Candle light", (-1.72, -0.6, 1.05), 18, WARM, radius=0.04)
box("Spell book", (0.34, 0.26, 0.07), (-2.5, -0.55, 0.79), cloth, 0.012, rot=(0, 0, math.radians(20)))

# ---------- sword in the stone, shield, banner, glowing mushrooms ----------
blob("Sword stone", 0.5, (-0.9, -2.1, 0.18), stones[1], scale=(1.1, 0.9, 0.6), lumps=0.2, subdiv=2)
sword = [box("Blade", (0.13, 0.03, 1.05), (0, 0, 0.72), steel, 0.01),
         box("Guard", (0.42, 0.06, 0.06), (0, 0, 1.27), gold, 0.015),
         cylinder("Grip", 0.03, 0.24, (0, 0, 1.42), wood_dark, segments=10),
         sphere("Pommel", 0.05, (0, 0, 1.57), gold, segments=16)]
sword_group = group("Sword", sword, (-0.9, -2.1, 0.0), rot_z=30)
sword_group.rotation_euler.x = math.radians(7)

SHIELD = (-0.05, 2.97, 1.55)
cylinder("Shield", 0.42, 0.07, SHIELD, wood, segments=24, rot=(math.radians(90), 0, 0))
torus("Shield rim", 0.42, 0.035, (SHIELD[0], SHIELD[1] - 0.02, SHIELD[2]), iron, rot=(math.radians(90), 0, 0), major_segments=24, minor_segments=8)
sphere("Shield boss", 0.1, (SHIELD[0], SHIELD[1] - 0.05, SHIELD[2]), steel, segments=16)
box("Shield bar", (0.8, 0.03, 0.07), (SHIELD[0], SHIELD[1] - 0.04, SHIELD[2]), iron)

box("Banner rod", (0.06, 1.1, 0.06), (-2.93, -1.6, 2.1), wood_dark, 0.01)
box("Banner", (0.03, 0.9, 1.25), (-2.93, -1.6, 1.45), cloth)
box("Banner trim", (0.035, 0.9, 0.08), (-2.92, -1.6, 0.86), gold)
box("Banner emblem", (0.035, 0.36, 0.36), (-2.915, -1.6, 1.5), gold, rot=(math.radians(45), 0, 0))

for i, (mx, my, s) in enumerate(((2.45, -2.3, 1.0), (2.15, -2.55, 0.7), (2.6, -1.95, 0.55), (-2.6, -2.6, 0.6))):
    cylinder(f"Mushroom stem {i}", 0.035 * s, 0.22 * s, (mx, my, 0.11 * s), wax, segments=8)
    sphere(f"Mushroom cap {i}", 0.13 * s, (mx, my, 0.22 * s), shroom, scale=(1, 1, 0.6), segments=14)
point_light("Mushroom light", (2.3, -2.3, 0.45), 14, (0.2, 0.75, 1.0), radius=0.1)
for i in range(7):   # loose rocks along the two open edges
    along = random.uniform(-2.8, 2.8)
    spot = (3.05, along, -0.12) if i % 2 else (along, -3.05, -0.12)
    blob(f"Rock {i}", random.uniform(0.1, 0.2), spot, random.choice(stones), lumps=0.25, subdiv=2)

# ---------- light: cool moon from the open side, warm fire inside ----------
world_color((0.012, 0.016, 0.035), 1.0)
area_light("Moon", (7.0, -9.0, 11.0), (0, 0, 0.5), 620, 7.0, (0.55, 0.70, 1.0))
area_light("Front fill", (9.0, -3.0, 2.5), (0, 0, 0.8), 70, 6.0, (0.6, 0.7, 1.0))

direction = Vector((1.0, -1.0, 0.82)).normalized()
camera(Vector((0.0, 0.25, 0.75)) + direction * 24.0, (0.0, 0.25, 0.75), ortho_scale=12.6)
view(exposure=0.0)
