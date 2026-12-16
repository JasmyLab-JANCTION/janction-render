"""JANCTION AI 3D Recipes 01: a modern house with a pool at blue hour (one still).

Everything is built from code: no textures, no downloads, nothing to license. This script only builds the
scene, the camera and the frame range; the size, the samples and the output are set by whoever renders it.

Render on JANCTION Render (no local Blender or GPU):
    uvx janction-render render recipes/architecture/scene.py --frames 1 --size 1920x1080 --samples 256 --wait
or ask your AI agent: "Render a preview of recipes/architecture/scene.py with janction-render."

Render with your own Blender instead (run on Blender 5.0 and 5.2):
    blender -b -P recipes/architecture/scene.py -P recipes/render_local.py -- --out out/architecture.png

Prompt, real output and measured GPU time: recipes/architecture/README.md
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector, noise

random.seed(7)
scene = bpy.context.scene
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene.frame_start = scene.frame_end = 1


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


def clear_glass(name, tint=(1.0, 1.0, 1.0), blend=0.12, rough=0.0):
    """Architectural glass: see through it, with reflections that grow at grazing angles (no refraction noise)."""
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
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


def add_noise_bump(mat, scale=8.0, strength=0.2, detail=4.0, distortion=0.0):
    nt = mat.node_tree
    target = nt.nodes.get("Principled BSDF") or nt.nodes.get("Glossy BSDF")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = detail
    noise.inputs["Distortion"].default_value = distortion
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    nt.links.new(noise.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], target.inputs["Normal"])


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


def box(name, size, loc, mat, bevel=0.0, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    ob = link_mesh(name, bm, mat, loc, rot)
    if bevel > 0.0:
        mod = ob.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    return ob


def cylinder(name, radius, depth, loc, mat, segments=32, rot=(0, 0, 0), radius_top=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius,
                          radius2=radius if radius_top is None else radius_top, depth=depth)
    return link_mesh(name, bm, mat, loc, rot, smooth=True)


def blob(name, radius, loc, mat, scale=(1, 1, 1), lumps=0.18, subdiv=4, taper=0.0):
    """A lumpy ball for foliage: an icosphere pushed in and out by smooth noise; taper > 0 narrows the top."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    seed = Vector((random.uniform(0, 50), random.uniform(0, 50), random.uniform(0, 50)))
    for v in bm.verts:
        n = noise.noise(v.co * 1.7 + seed) + 0.5 * noise.noise(v.co * 4.1 + seed)
        v.co *= 1.0 + lumps * n
        if taper > 0.0:
            k = 1.0 - taper * min(1.0, max(0.0, (v.co.z + 1.0) * 0.5)) ** 1.4
            v.co.x *= k
            v.co.y *= k
        v.co.x *= radius * scale[0]
        v.co.y *= radius * scale[1]
        v.co.z *= radius * scale[2]
    return link_mesh(name, bm, mat, loc, smooth=True)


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


# ---------- materials ----------
WARM = (1.0, 0.72, 0.42)
concrete = pbr("Concrete", (0.62, 0.61, 0.59), rough=0.75)
add_noise_bump(concrete, scale=14.0, strength=0.06)
plaster = pbr("White plaster", (0.86, 0.85, 0.82), rough=0.6)
wood = pbr("Cedar slats", (0.30, 0.16, 0.08), rough=0.5)
dark_metal = pbr("Dark metal", (0.03, 0.03, 0.035), rough=0.35, metal=1.0)
deck_wood = pbr("Deck", (0.36, 0.23, 0.14), rough=0.55)
stone = pbr("Stone", (0.42, 0.41, 0.40), rough=0.7)
add_noise_bump(stone, scale=30.0, strength=0.08)
lawn = pbr("Lawn", (0.035, 0.075, 0.025), rough=0.9)
add_noise_bump(lawn, scale=220.0, strength=0.5, detail=2.0)
leaf = pbr("Leaves", (0.02, 0.06, 0.03), rough=0.8)
leaf_light = pbr("Leaves light", (0.05, 0.11, 0.04), rough=0.8)
bark = pbr("Bark", (0.07, 0.05, 0.04), rough=0.9)
glass = clear_glass("Glass", tint=(0.96, 0.98, 1.0), blend=0.07)
water = clear_glass("Water", tint=(0.5, 0.85, 0.9), blend=0.55, rough=0.0)
add_noise_bump(water, scale=2.2, strength=0.035, detail=1.0, distortion=0.2)
pool_tile = pbr("Pool tile", (0.05, 0.42, 0.52), rough=0.4)
floor_in = pbr("Interior floor", (0.33, 0.22, 0.14), rough=0.3)
wall_in = pbr("Interior wall", (0.62, 0.50, 0.38), rough=0.8)
sofa_mat = pbr("Sofa", (0.55, 0.50, 0.44), rough=0.9)
lamp_glow = emission("Lamp glow", WARM, 14.0)
strip_glow = emission("Strip glow", WARM, 6.0)
pool_glow = emission("Pool glow", (0.35, 0.95, 1.0), 3.0)

# ---------- site ----------
box("Ground", (220, 220, 0.2), (0, 20, -0.1), lawn)
box("Plinth", (24.0, 13.0, 0.45), (0.0, 1.5, 0.225), concrete, bevel=0.02)
box("Deck", (17.0, 3.6, 0.12), (-0.5, -4.9, 0.33), deck_wood)
for i in range(22):   # gaps between the deck boards
    box(f"Deck gap {i}", (0.02, 3.6, 0.005), (-8.6 + i * 0.77, -4.9, 0.392), dark_metal)

# pool: a basin with lit tiles under a sheet of water
box("Pool floor", (12.0, 4.2, 0.1), (0.0, -9.4, -0.95), pool_tile)
box("Pool wall N", (12.0, 0.15, 1.4), (0.0, -7.3, -0.3), pool_tile)
box("Pool wall S", (12.0, 0.15, 1.4), (0.0, -11.5, -0.3), pool_tile)
box("Pool wall W", (0.15, 4.2, 1.4), (-6.0, -9.4, -0.3), pool_tile)
box("Pool wall E", (0.15, 4.2, 1.4), (6.0, -9.4, -0.3), pool_tile)
box("Water", (11.9, 4.1, 0.02), (0.0, -9.4, 0.22), water)
box("Coping N", (12.9, 0.45, 0.12), (0.0, -7.08, 0.33), stone, bevel=0.015)
box("Coping S", (12.9, 0.45, 0.12), (0.0, -11.72, 0.33), stone, bevel=0.015)
box("Coping W", (0.45, 5.1, 0.12), (-6.22, -9.4, 0.33), stone, bevel=0.015)
box("Coping E", (0.45, 5.1, 0.12), (6.22, -9.4, 0.33), stone, bevel=0.015)
for i in range(5):
    box(f"Pool light {i}", (0.5, 0.05, 0.16), (-4.4 + i * 2.2, -7.4, -0.35), pool_glow)
box("Terrace", (26.0, 7.5, 0.1), (0.0, -9.4, 0.2), stone)
# the terrace is one slab; cut the pool out of it with a boolean so the water shows
cutter = box("Pool cutter", (12.0, 4.2, 2.0), (0.0, -9.4, 0.2), None)
cutter.hide_render = True
cutter.display_type = "WIRE"
cut = bpy.data.objects["Terrace"].modifiers.new("Pool", "BOOLEAN")
cut.operation = "DIFFERENCE"
cut.object = cutter
for i in range(7):   # stepping stones to the door
    box(f"Step stone {i}", (1.5, 0.75, 0.07), (10.6 + 0.25 * math.sin(i * 1.3), -14.0 + i * 1.25, 0.03), stone,
        bevel=0.02, rot=(0, 0, math.radians(random.uniform(-4, 4))))

# ---------- ground floor: a glass pavilion between two slabs ----------
Z0 = 0.45
box("Floor slab", (18.0, 8.0, 0.2), (0.0, 1.0, Z0 + 0.1), concrete)
box("Interior floor", (17.6, 7.6, 0.02), (0.0, 1.0, Z0 + 0.21), floor_in)
box("Roof slab 1", (19.4, 9.6, 0.32), (0.0, 0.6, Z0 + 3.36), plaster, bevel=0.02)
box("Back wall", (18.0, 0.3, 3.0), (0.0, 4.85, Z0 + 1.7), wall_in)
box("Side wall E", (0.3, 8.0, 3.0), (8.85, 1.0, Z0 + 1.7), plaster)
box("Core wall", (0.3, 5.0, 3.0), (3.2, 2.4, Z0 + 1.7), wood)
box("Glass front", (17.4, 0.04, 3.0), (-0.3, -2.9, Z0 + 1.7), glass)
box("Glass side W", (0.04, 7.6, 3.0), (-8.85, 1.0, Z0 + 1.7), glass)
for i in range(7):   # slim mullions
    box(f"Mullion {i}", (0.07, 0.1, 3.0), (-8.9 + i * 2.9, -2.9, Z0 + 1.7), dark_metal)
for i in range(3):
    box(f"Mullion W {i}", (0.1, 0.07, 3.0), (-8.85, -2.9 + i * 3.8, Z0 + 1.7), dark_metal)
box("Ceiling strip", (16.0, 0.12, 0.04), (-0.6, -2.2, Z0 + 3.17), strip_glow)
box("Ceiling strip back", (16.0, 0.12, 0.04), (-0.6, 4.5, Z0 + 3.17), strip_glow)

# furniture, kept simple: it reads as silhouettes behind the glass
box("Sofa base", (3.4, 1.1, 0.42), (-4.6, 0.9, Z0 + 0.43), sofa_mat, bevel=0.08)
box("Sofa back", (3.4, 0.3, 0.55), (-4.6, 1.4, Z0 + 0.85), sofa_mat, bevel=0.08)
box("Sofa arm", (0.3, 1.1, 0.35), (-6.15, 0.9, Z0 + 0.75), sofa_mat, bevel=0.08)
box("Coffee table", (1.5, 0.8, 0.06), (-4.6, -0.6, Z0 + 0.55), wood, bevel=0.01)
box("Coffee table leg", (1.1, 0.5, 0.3), (-4.6, -0.6, Z0 + 0.37), dark_metal)
box("Rug", (4.6, 3.0, 0.015), (-4.6, 0.1, Z0 + 0.225), pbr("Rug", (0.50, 0.32, 0.22), rough=1.0))
box("Dining table", (2.6, 1.0, 0.06), (6.0, 1.0, Z0 + 0.95), wood, bevel=0.01)
for sx in (-1.1, 1.1):
    box(f"Dining leg {sx}", (0.08, 0.9, 0.72), (6.0 + sx, 1.0, Z0 + 0.58), dark_metal)
for i in range(3):
    cylinder(f"Stool {i}", 0.19, 0.06, (5.1 + i * 0.9, 0.0, Z0 + 0.72), sofa_mat)
    cylinder(f"Stool stem {i}", 0.03, 0.5, (5.1 + i * 0.9, 0.0, Z0 + 0.45), dark_metal, segments=12)
for i in range(3):   # pendants over the dining table
    x = 5.2 + i * 0.8
    cylinder(f"Pendant cord {i}", 0.008, 1.0, (x, 1.0, Z0 + 2.7), dark_metal, segments=8)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.14)
    link_mesh(f"Pendant {i}", bm, lamp_glow, (x, 1.0, Z0 + 2.15), smooth=True)
cylinder("Floor lamp stem", 0.015, 1.6, (-6.9, 2.6, Z0 + 1.0), dark_metal, segments=12)
cylinder("Floor lamp shade", 0.22, 0.34, (-6.9, 2.6, Z0 + 1.95), lamp_glow, radius_top=0.16)
# a staircase core that reads as a warm vertical
for i in range(12):
    box(f"Tread {i}", (1.0, 0.27, 0.05), (1.9, 0.4 + i * 0.3, Z0 + 0.4 + i * 0.25), wood)

# ---------- upper floor: a cedar box that cantilevers over the deck ----------
Z1 = Z0 + 3.52
box("Upper floor", (12.0, 7.4, 0.25), (-3.4, -0.9, Z1 + 0.125), concrete)
box("Upper roof", (12.6, 8.0, 0.28), (-3.4, -0.9, Z1 + 3.3), plaster, bevel=0.02)
box("Upper back", (12.0, 0.3, 2.9), (-3.4, 2.65, Z1 + 1.7), wood)
box("Upper side E", (0.3, 7.4, 2.9), (2.45, -0.9, Z1 + 1.7), wood)
box("Upper inner wall", (11.4, 0.1, 2.9), (-3.4, 2.4, Z1 + 1.7), wall_in)
box("Upper glass S", (11.4, 0.04, 2.9), (-3.4, -4.45, Z1 + 1.7), glass)
box("Upper glass W", (0.04, 6.8, 2.9), (-9.25, -0.9, Z1 + 1.7), glass)
for i in range(5):
    box(f"Upper mullion {i}", (0.07, 0.1, 2.9), (-9.1 + i * 2.85, -4.45, Z1 + 1.7), dark_metal)
box("Upper frame W", (0.1, 0.1, 2.9), (-9.25, -4.45, Z1 + 1.7), dark_metal)
box("Upper strip", (10.5, 0.1, 0.04), (-3.6, -3.9, Z1 + 3.13), strip_glow)
# vertical cedar fins across the east third of the upper glass
for i in range(26):
    box(f"Fin {i}", (0.05, 0.22, 2.9), (-1.45 + i * 0.15, -4.62, Z1 + 1.7), wood)
box("Bed", (2.1, 2.3, 0.45), (-5.6, 0.9, Z1 + 0.5), sofa_mat, bevel=0.06)
box("Headboard", (2.3, 0.1, 1.0), (-5.6, 2.1, Z1 + 0.8), wood)
cylinder("Bedside shade", 0.14, 0.2, (-7.2, 1.9, Z1 + 0.85), lamp_glow, radius_top=0.1)
box("Railing glass", (6.6, 0.03, 1.0), (5.9, -3.6, Z1 + 0.5), glass)
box("Railing glass E", (0.03, 7.6, 1.0), (9.2, 0.2, Z1 + 0.5), glass)

# two slim columns under the cantilever
for x in (-8.9, -3.0):
    cylinder(f"Column {x}", 0.09, 3.1, (x, -4.2, Z0 + 1.65), dark_metal, segments=20)

# ---------- planting ----------
def cypress(x, y, height):
    cylinder(f"Trunk {x}", 0.08, 0.9, (x, y, 0.45), bark, segments=10)
    blob(f"Cypress {x}", 0.85, (x, y, 0.6 + height * 0.5), leaf if int(x) % 2 else leaf_light,
         scale=(1, 1, height * 0.5 / 0.85), lumps=0.10, taper=0.72)


def round_tree(x, y, size):
    cylinder(f"Tree trunk {x}", 0.16 * size, 3.2 * size, (x, y, 1.6 * size), bark, segments=12, radius_top=0.09 * size)
    for k in range(7):
        a = k * 2.4
        r = random.uniform(1.0, 1.5) * size
        blob(f"Canopy {x} {k}", r, (x + math.cos(a) * 1.2 * size * (k > 0), y + math.sin(a) * 1.2 * size * (k > 0),
                                   3.8 * size + random.uniform(-0.2, 0.9) * size), leaf if k % 3 else leaf_light,
             scale=(1, 1, 0.85), lumps=0.16)


for x, y, h in ((-13.4, 3.2, 7.6), (-15.3, 0.8, 6.0), (-11.9, 5.6, 8.6), (12.4, 5.8, 8.2), (14.3, 3.6, 6.4)):
    cypress(x, y, h)
round_tree(14.5, -3.5, 1.25)
point_light("Tree uplight", (13.6, -4.6, 0.3), 260, WARM, radius=0.15)
for x, y in ((-12.9, 2.2), (12.0, 4.6)):
    point_light(f"Cypress uplight {x}", (x, y, 0.3), 120, WARM, radius=0.15)
for i in range(9):   # low clipped shrubs along the west edge of the terrace
    blob(f"Shrub {i}", random.uniform(0.5, 0.7), (-13.6, -12.6 + i * 1.15, 0.38),
         leaf if i % 2 else leaf_light, scale=(1.1, 1.1, 0.8), lumps=0.08)
hill = pbr("Far hills", (0.012, 0.022, 0.03), rough=1.0)
for x, y, r, h in ((-70, 120, 60, 16), (10, 150, 90, 24), (95, 125, 70, 19), (-150, 140, 80, 22), (170, 150, 80, 15)):
    blob(f"Hill {x}", r, (x, y, -2.0), hill, scale=(1.0, 0.5, h / r), lumps=0.06)

# ---------- terrace life ----------
lounger = pbr("Lounger", (0.82, 0.80, 0.76), rough=0.8)
for i, x in enumerate((-4.6, -2.6)):
    box(f"Lounger {i}", (0.7, 1.9, 0.09), (x, -5.0, 0.62), lounger, bevel=0.03)
    box(f"Lounger back {i}", (0.7, 0.7, 0.09), (x, -3.85, 0.82), lounger, bevel=0.03, rot=(math.radians(38), 0, 0))
    box(f"Lounger frame {i}", (0.62, 1.8, 0.2), (x, -5.0, 0.48), dark_metal)
cylinder("Side table", 0.24, 0.03, (-3.6, -5.3, 0.72), stone, segments=32)
cylinder("Side table stem", 0.03, 0.32, (-3.6, -5.3, 0.55), dark_metal, segments=12)
for i in range(4):   # lanterns along the pool
    x = -5.4 + i * 3.6
    box(f"Lantern {i}", (0.16, 0.16, 0.3), (x, -12.3, 0.4), dark_metal)
    box(f"Lantern glow {i}", (0.12, 0.12, 0.18), (x, -12.3, 0.42), lamp_glow)
    point_light(f"Lantern light {i}", (x, -12.3, 0.6), 14, WARM, radius=0.08)
for i in range(7):   # bollards along the stepping stones
    box(f"Bollard {i}", (0.08, 0.08, 0.5), (11.6, -14.0 + i * 1.25, 0.25), dark_metal)
    box(f"Bollard glow {i}", (0.09, 0.09, 0.05), (11.6, -14.0 + i * 1.25, 0.47), lamp_glow)
    point_light(f"Bollard light {i}", (11.45, -14.0 + i * 1.25, 0.5), 6, WARM, radius=0.05)

# ---------- light ----------
world = bpy.data.worlds.new("Blue hour")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
nt = world.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputWorld")
bg = nt.nodes.new("ShaderNodeBackground")
sky = nt.nodes.new("ShaderNodeTexSky")
for kind in ("MULTIPLE_SCATTERING", "NISHITA"):   # Blender 5.x, then 4.x
    try:
        sky.sky_type = kind
        break
    except TypeError:
        continue
sky.sun_elevation = math.radians(0.6)
sky.sun_rotation = math.radians(78.0)
sky.sun_disc = False
bg.inputs["Strength"].default_value = 0.2
nt.links.new(sky.outputs[0], bg.inputs["Color"])
nt.links.new(bg.outputs[0], out.inputs["Surface"])

# warm light inside, cool pool light outside
area_light("Living light", (-3.5, 1.0, Z0 + 3.1), (-3.5, 1.0, 0.0), 430, 6.0, WARM, size_y=4.5)
area_light("Dining light", (6.0, 1.0, Z0 + 3.1), (6.0, 1.0, 0.0), 260, 3.5, WARM, size_y=3.0)
area_light("Bedroom light", (-4.0, -1.0, Z1 + 3.05), (-4.0, -1.0, 0.0), 360, 6.0, WARM, size_y=4.0)
area_light("Soffit wash", (-4.0, -4.0, Z0 + 3.3), (-4.0, -4.4, 0.0), 90, 7.0, WARM, size_y=0.6)
for i in range(4):
    point_light(f"Pool light {i}", (-4.5 + i * 3.0, -9.4, -0.3), 60, (0.45, 0.95, 1.0), radius=0.3)

# ---------- camera: level, with a lens shift so the verticals stay vertical ----------
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 22.0
cam_data.shift_y = 0.2
cam = bpy.data.objects.new("Camera", cam_data)
scene.collection.objects.link(cam)
cam.location = (-11.6, -16.4, 0.95)
look_at(cam, (0.2, -1.0, 0.95))
scene.camera = cam

try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass
scene.view_settings.exposure = 0.0
