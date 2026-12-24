"""JANCTION AI 3D Recipes: one pair of headphones, every picture a product page needs.

One script, four stills, a 360-degree turn and an exploded view, in landscape and vertical.
Everything is built from code: no textures, no downloads, nothing to license. This script only builds the
scene, the cameras and the timeline; the size, the samples and the output are set by whoever renders it.

    frame 1            the stills: cameras Hero, Front, Side, Detail. Nothing moves until frame 200, so an
                       orbit camera can circle it (JANCTION Render: orbit=true, any aspect ratio)
    frames 201-344     the exploded view: cameras Wide (16:9) and Tall (9:16), loops

1 Blender unit = 10 cm. X = left / right ear, -Y = front, Z = up.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

scene = bpy.context.scene
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)

FILM = (201, 344)
FPS = 24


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
        bsdf.inputs[key.replace("_", " ")].default_value = value
    return mat


def add_bump(mat, height, strength, distance):
    """height: function(nodes, links, coord_socket) -> a height socket."""
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    coord = nt.nodes.new("ShaderNodeTexCoord")
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    nt.links.new(height(nt, coord.outputs["Object"]), bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def sgnpow(v, p):
    return math.copysign(abs(v) ** p, v)


def oval(t, a, b, n=2.5):
    """A point on a superellipse: n=2 is an ellipse, larger n is squarer."""
    return a * sgnpow(math.cos(t), 2.0 / n), b * sgnpow(math.sin(t), 2.0 / n)


def even(a, b, n, count):
    """Angles that put count points at equal distances along an oval (no visible corners)."""
    fine = 7200
    pts = [oval(math.tau * j / fine, a, b, n) for j in range(fine + 1)]
    run = [0.0]
    for p, q in zip(pts, pts[1:]):
        run.append(run[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    out, k = [], 0
    for i in range(count):
        goal = run[-1] * i / count
        while run[k + 1] < goal:
            k += 1
        out.append(math.tau * (k + (goal - run[k]) / max(1e-9, run[k + 1] - run[k])) / fine)
    return out


def walk(pts, stops):
    """Points at the given distances along a polyline."""
    run = [0.0]
    for p, q in zip(pts, pts[1:]):
        run.append(run[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    out, k = [], 0
    for d in stops:
        while k < len(run) - 2 and run[k + 1] < d:
            k += 1
        t = (d - run[k]) / (run[k + 1] - run[k])
        out.append((pts[k][0] + (pts[k + 1][0] - pts[k][0]) * t, pts[k][1] + (pts[k + 1][1] - pts[k][1]) * t))
    return out


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def mesh_object(name, verts, faces, mats, face_mat=None, parent=None, sharp=35.0, solid=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    for m in mats:
        me.materials.append(m)
    if face_mat:
        me.polygons.foreach_set("material_index", face_mat)
    if solid:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if hasattr(me, "set_sharp_from_angle"):
        me.set_sharp_from_angle(angle=math.radians(sharp))
    me.update()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.parent = parent
    return ob


def loft(name, rings, mats, seg_mat=None, loop=False, caps=(True, True), **kw):
    """Quads between rings of points. loop joins the last ring to the first (a torus)."""
    n = len(rings[0])
    verts = [p for r in rings for p in r]
    faces, idx = [], []
    count = len(rings) if loop else len(rings) - 1
    for i in range(count):
        a, b = i * n, ((i + 1) % len(rings)) * n
        for j in range(n):
            k = (j + 1) % n
            faces.append((a + j, a + k, b + k, b + j))
            idx.append(seg_mat[i] if seg_mat else 0)
    if not loop:
        last = (len(rings) - 1) * n
        if caps[0]:
            faces.append(tuple(range(n - 1, -1, -1)))
            idx.append(seg_mat[0] if seg_mat else 0)
        if caps[1]:
            faces.append(tuple(last + j for j in range(n)))
            idx.append(seg_mat[-1] if seg_mat else 0)
    return mesh_object(name, verts, faces, mats, idx, **kw)


def sweep(name, path, section, mats, loop=False, **kw):
    """path: list of (origin, u_axis, v_axis); section(i): list of (u, v) for that station."""
    rings = [[o + u * p + v * q for p, q in section(i)] for i, (o, u, v) in enumerate(path)]
    return loft(name, rings, mats, loop=loop, **kw)


def empty(name, parent=None):
    ob = bpy.data.objects.new(name, None)
    scene.collection.objects.link(ob)
    ob.parent = parent
    return ob


def cylinder(name, a, b, r, mat, parent, seg=48, bevel=0.15):
    """A bevelled cylinder from a to b (bevel as a share of its radius)."""
    a, b = Vector(a), Vector(b)
    axis = (b - a).normalized()
    side = axis.orthogonal().normalized()
    up = axis.cross(side)
    length = (b - a).length
    c = min(r * bevel, length * 0.45)
    stations = [(0.0, r - c), (c * 0.3, r - c * 0.3), (c, r), (length - c, r), (length - c * 0.3, r - c * 0.3), (length, r - c)]
    rings = [[a + axis * d + side * (rr * math.cos(math.tau * j / seg)) + up * (rr * math.sin(math.tau * j / seg))
              for j in range(seg)] for d, rr in stations]
    return loft(name, rings, [mat], parent=parent, sharp=50)


def box(name, center, size, mat, parent, bevel=0.12):
    """A box with rounded vertical corners and a small chamfer, thickness along X."""
    cx, cy, cz = center
    sx, sy, sz = (v / 2 for v in size)
    c = min(sx, sy, sz) * bevel * 2
    rings = []
    for x, inset in ((-sx, c), (-sx + c, 0.0), (sx - c, 0.0), (sx, c)):
        rings.append([Vector((cx + x, cy + y, cz + z)) for y, z in
                      (oval(math.tau * j / 40, sy - inset, sz - inset, 9.0) for j in range(40))])
    return loft(name, rings, [mat], parent=parent, sharp=40)


# ---------- materials ----------
def grain(scale, detail=3.0):
    def height(nt, co):
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        nt.links.new(co, n.inputs["Vector"])
        return n.outputs[0]
    return height


def leather_height(nt, co):
    """Pebbled grain: cells for the pores, noise for the soft waves under them."""
    v = nt.nodes.new("ShaderNodeTexVoronoi")
    v.feature = "SMOOTH_F1"
    v.inputs["Scale"].default_value = 105.0
    v.inputs["Smoothness"].default_value = 0.35
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 9.0
    n.inputs["Detail"].default_value = 4.0
    m = nt.nodes.new("ShaderNodeMath")
    m.operation = "MULTIPLY_ADD"
    nt.links.new(co, v.inputs["Vector"])
    nt.links.new(co, n.inputs["Vector"])
    nt.links.new(n.outputs[0], m.inputs[0])
    m.inputs[1].default_value = 0.8
    nt.links.new(v.outputs["Distance"], m.inputs[2])
    return m.outputs[0]


def weave_height(nt, co):
    """A fine speaker cloth: two crossed waves."""
    outs = []
    for axis in ("Y", "Z"):
        w = nt.nodes.new("ShaderNodeTexWave")
        w.bands_direction = axis
        w.inputs["Scale"].default_value = 26.0
        nt.links.new(co, w.inputs["Vector"])
        outs.append(w.outputs[1])
    m = nt.nodes.new("ShaderNodeMath")
    m.operation = "MULTIPLY"
    nt.links.new(outs[0], m.inputs[0])
    nt.links.new(outs[1], m.inputs[1])
    return m.outputs[0]


SHELL = pbr("Shell", (0.010, 0.050, 0.040), 0.40, Specular_IOR_Level=0.45)
add_bump(SHELL, grain(420.0, 1.0), 0.10, 0.0015)
METAL = pbr("Metal", (0.86, 0.70, 0.50), 0.17, 1.0)
SPUN = pbr("Spun metal", (0.86, 0.70, 0.50), 0.34, 1.0, Anisotropic=0.80)
circles = SPUN.node_tree.nodes.new("ShaderNodeTangent")
circles.direction_type, circles.axis = "RADIAL", "X"
SPUN.node_tree.links.new(circles.outputs[0], SPUN.node_tree.nodes["Principled BSDF"].inputs["Tangent"])
BRUSHED = pbr("Brushed metal", (0.86, 0.70, 0.50), 0.27, 1.0)
LEATHER = pbr("Leather", (0.185, 0.069, 0.026), 0.47, Specular_IOR_Level=0.45)
add_bump(LEATHER, leather_height, 0.55, 0.004)
THREAD = pbr("Thread", (0.78, 0.60, 0.38), 0.75)
BLACK = pbr("Black plastic", (0.014, 0.014, 0.015), 0.38)
CLOTH = pbr("Speaker cloth", (0.040, 0.040, 0.042), 0.85)
add_bump(CLOTH, weave_height, 0.6, 0.003)
STEEL = pbr("Steel", (0.62, 0.62, 0.63), 0.24, 1.0)
COPPER = pbr("Copper", (0.93, 0.46, 0.27), 0.25, 1.0)
CONE = pbr("Diaphragm", (0.80, 0.55, 0.22), 0.28, Coat_Weight=0.6)
BOARD = pbr("Circuit board", (0.010, 0.011, 0.016), 0.30, Coat_Weight=0.8)
CHIP = pbr("Chip", (0.012, 0.012, 0.013), 0.45)
FOIL = pbr("Battery foil", (0.70, 0.71, 0.73), 0.34, 1.0)
LABEL = pbr("Battery label", (0.86, 0.84, 0.78), 0.55)
GOLD = pbr("Contacts", (1.0, 0.74, 0.32), 0.22, 1.0)
TRACK = pbr("Tracks", (0.66, 0.40, 0.17), 0.35, 1.0)


# ---------- the headphones ----------
turn = empty("Headphones")
SEG = 240
CUP_A, CUP_B = 0.400, 0.475                   # half width and half height of a cup
CUP_X = 0.600                                 # where the shell starts, from the middle
FLOOR_Z = -CUP_B - 0.003
CUP_T = even(CUP_A, CUP_B, 2.5, SEG)
PAD_T = even(0.298, 0.372, 2.4, SEG)


def cup_ring(s, dx, scale):
    return [Vector((s * (CUP_X + dx), *oval(t, CUP_A * scale, CUP_B * scale, 2.5))) for t in CUP_T]


def profile(name, s, stations, mats, parent, seg_mat=None, **kw):
    return loft(name, [cup_ring(s, dx, sc) for dx, sc in stations], mats, seg_mat, parent=parent, **kw)


def traces(name, outer, inner, parent):
    """Copper tracks on both faces of the board: small buses with 45-degree bends and a pad at each end."""
    rnd, verts, faces = random.Random(11), [], []

    def inside(y, z):
        return abs(y / (CUP_A * 0.70)) ** 2.5 + abs(z / (CUP_B * 0.70)) ** 2.5 < 1.0
    for x in (outer, inner):
        used = []
        for attempt in range(400):
            n, gap = rnd.randint(2, 6), 0.0088
            y, z = rnd.uniform(-0.26, 0.24), rnd.uniform(-0.31, 0.10)
            d = rnd.choice((-1, 1)) * rnd.uniform(0.025, 0.075)
            r1, r2 = rnd.uniform(0.05, 0.16), rnd.uniform(0.05, 0.16)
            bus = []
            for i in range(n):
                k = -i * gap * 0.414 * math.copysign(1, d)
                bus.append([(y + i * gap, z), (y + i * gap, z + r1 + k), (y + i * gap + d, z + r1 + k + abs(d)), (y + i * gap + d, z + r1 + r2 + abs(d))])
            spots = [(p[0] + (q[0] - p[0]) * t / 6, p[1] + (q[1] - p[1]) * t / 6) for line in bus for p, q in zip(line, line[1:]) for t in range(7)]
            if not all(inside(*q) for q in spots) or any(abs(q[0] - u[0]) + abs(q[1] - u[1]) < 0.019 for q in spots for u in used):
                continue
            used += spots
            for line in bus:
                for (y0, z0), (y1, z1) in zip(line, line[1:]):
                    side = Vector((0, -(z1 - z0), y1 - y0)).normalized() * 0.0013
                    q = len(verts)
                    verts += [Vector((x, y0, z0)) - side, Vector((x, y1, z1)) - side, Vector((x, y1, z1)) + side, Vector((x, y0, z0)) + side]
                    faces.append((q, q + 1, q + 2, q + 3))
                for y0, z0 in (line[0], line[-1]):
                    q = len(verts)
                    verts += [Vector((x, y0 + 0.0031 * math.cos(math.tau * j / 12), z0 + 0.0031 * math.sin(math.tau * j / 12))) for j in range(12)]
                    faces.append(tuple(range(q, q + 12)))
    mesh_object(name, verts, faces, [TRACK], parent=parent, solid=False)


layers = {}                                   # (part, side) -> empty, moved by the exploded view


def build_cup(s):
    side = "R" if s > 0 else "L"
    part = {p: empty(f"{p}_{side}", turn) for p in ("Pad", "Baffle", "Driver", "Board", "Housing", "Face")}
    for p, e in part.items():
        layers[(p, s)] = e

    # the housing: a thin-walled bowl with a recess for the metal face
    bowl = [
        (0.170, 0.02), (0.170, 0.76), (0.166, 0.81), (0.155, 0.845), (0.120, 0.872), (0.050, 0.888), (0.006, 0.893),
        (0.000, 0.900), (0.000, 0.925), (0.003, 0.945), (0.011, 0.966), (0.027, 0.986), (0.050, 0.997), (0.080, 1.0),
        (0.130, 0.998), (0.165, 0.990), (0.193, 0.972), (0.213, 0.946), (0.226, 0.914), (0.232, 0.885), (0.234, 0.868),
        (0.2325, 0.860), (0.226, 0.857), (0.184, 0.856), (0.182, 0.850), (0.182, 0.844), (0.182, 0.02)]
    profile(f"Housing shell {side}", s, bowl, [SHELL, BLACK], part["Housing"], [1 if i < 6 else 0 for i in range(len(bowl) - 1)])
    # a thin metal line around the housing, where the two halves meet
    profile(f"Housing line {side}", s, [(0.0415, 0.990), (0.0415, 0.9985), (0.0430, 1.0015), (0.0470, 1.0030), (0.0490, 1.0010),
                                        (0.0490, 0.990)], [METAL], part["Housing"], loop=True)
    # the face: a polished ring around a spun plate
    profile(f"Face ring {side}", s, [(0.186, 0.852), (0.228, 0.852), (0.2355, 0.846), (0.2390, 0.834), (0.2385, 0.818), (0.2340, 0.806),
                                     (0.226, 0.801), (0.186, 0.801)], [METAL], part["Face"], loop=True)
    plate = [(0.186, 0.02), (0.186, 0.796), (0.2225, 0.796), (0.2250, 0.793), (0.2262, 0.786), (0.2262, 0.690), (0.2250, 0.684),
             (0.2215, 0.681), (0.2215, 0.668), (0.2245, 0.665), (0.2255, 0.658)]
    plate += [(0.2255 - 0.030 * math.cos(math.pi / 2 * k / 20) ** 2, 0.658 * k / 20) for k in range(19, 0, -1)]
    profile(f"Face plate {side}", s, plate, [SPUN], part["Face"])

    # the ear pad: an oval ring of leather with a seam on the outside
    path, seam = [], []
    for t in PAD_T:
        y, z = oval(t, 0.298, 0.372, 2.4)
        y1, z1 = oval(t + 1e-3, 0.298, 0.372, 2.4)
        y0, z0 = oval(t - 1e-3, 0.298, 0.372, 2.4)
        tang = Vector((0, y1 - y0, z1 - z0)).normalized()
        out = Vector((0, tang.z, -tang.y))
        if out.dot(Vector((0, y, z))) < 0:
            out.negate()
        o = Vector((s * 0.500, y, z))
        path.append((o, out, Vector((-s, 0, 0))))
        seam.append((o + out * 0.1005 + Vector((s * 0.018, 0, 0)), out, Vector((-s, 0, 0))))
    pad = [oval(math.tau * k / 40, 0.103, 0.086, 2.35) for k in range(40)]
    sweep(f"Pad {side}", path, lambda i: pad, [LEATHER], loop=True, parent=part["Pad"])
    cord = [(0.0055 * math.cos(math.tau * k / 10), 0.0055 * math.sin(math.tau * k / 10)) for k in range(10)]
    sweep(f"Pad piping {side}", seam, lambda i: cord, [LEATHER], loop=True, parent=part["Pad"])

    # the baffle: a black carrier with cloth inside
    profile(f"Baffle {side}", s, [(-0.018, 0.02), (-0.018, 0.892), (-0.018, 0.900), (-0.014, 0.915), (-0.004, 0.915), (-0.001, 0.905),
                                (-0.001, 0.897), (-0.001, 0.02)],
            [BLACK], part["Baffle"])
    profile(f"Cloth {side}", s, [(-0.0185, 0.700), (-0.0230, 0.690), (-0.0260, 0.660), (-0.0290, 0.300), (-0.0290, 0.02)],
            [CLOTH], part["Baffle"], caps=(False, True))
    curve = bpy.data.curves.new(f"Letter {side}", "FONT")       # L and R on the cloth, in Blender's own font
    curve.body, curve.size, curve.align_x, curve.align_y = side, 0.30, "CENTER", "CENTER"
    curve.extrude = 0.0006
    curve.materials.append(THREAD)
    letter = bpy.data.objects.new(f"Letter {side}", curve)
    scene.collection.objects.link(letter)
    letter.parent = part["Baffle"]
    letter.location = (s * (CUP_X - 0.0296), 0.0, 0.0)
    letter.rotation_euler = (math.pi / 2, 0.0, -s * math.pi / 2)

    # the driver: frame, cone, coil and magnet, all on the axis of the cup
    def disc(name, stations, mat, parent, **kw):
        rings = [[Vector((s * (CUP_X + dx), r * math.cos(math.tau * j / 96), r * math.sin(math.tau * j / 96))) for j in range(96)]
                 for dx, r in stations]
        return loft(name, rings, [mat], parent=parent, **kw)

    d = part["Driver"]
    disc(f"Driver frame {side}", [(0.006, 0.232), (0.006, 0.262), (0.010, 0.266), (0.026, 0.266), (0.030, 0.262), (0.030, 0.232)],
         STEEL, d, loop=True)
    cone = [(0.012, 0.236)] + [(0.0075 + 0.0045 * math.cos(math.pi * k / 8), 0.236 - 0.034 * k / 8) for k in range(1, 9)]
    cone += [(0.010 + 0.020 * (k / 10) ** 1.2, 0.200 - 0.110 * k / 10) for k in range(1, 11)]
    cone += [(0.030 - 0.024 * math.sin(math.pi / 2 * k / 9), 0.090 * math.cos(math.pi / 2 * k / 9) + 0.0006) for k in range(1, 10)]
    disc(f"Diaphragm {side}", cone, CONE, d, caps=(False, True), sharp=60)
    disc(f"Coil {side}", [(0.030, 0.088), (0.052, 0.088), (0.052, 0.098), (0.030, 0.098)], COPPER, d, loop=True)
    disc(f"Basket {side}", [(0.030, 0.240), (0.036, 0.236), (0.052, 0.150), (0.052, 0.110), (0.048, 0.110), (0.047, 0.148), (0.032, 0.230)],
         BLACK, d, loop=True)
    disc(f"Magnet {side}", [(0.050, 0.02), (0.050, 0.126), (0.053, 0.131), (0.078, 0.131), (0.082, 0.126), (0.082, 0.119), (0.082, 0.02)], STEEL, d)

    # the circuit board, its chips and the battery
    b = part["Board"]
    profile(f"Board {side}", s, [(0.100, 0.02), (0.100, 0.729), (0.100, 0.735), (0.102, 0.740), (0.108, 0.740), (0.110, 0.735),
                               (0.110, 0.729), (0.110, 0.02)], [BOARD], b)
    sx = s * (CUP_X + 0.110)
    for k, (y, z, w, h, t, mat) in enumerate((
            (-0.130, 0.150, 0.105, 0.105, 0.014, CHIP), (0.055, 0.205, 0.070, 0.055, 0.011, CHIP), (0.150, 0.150, 0.045, 0.060, 0.016, STEEL),
            (-0.030, 0.265, 0.060, 0.030, 0.010, CHIP), (-0.205, 0.035, 0.030, 0.060, 0.012, CHIP), (0.215, 0.040, 0.030, 0.075, 0.018, STEEL),
            (0.020, 0.115, 0.038, 0.038, 0.009, CHIP), (-0.215, -0.060, 0.026, 0.030, 0.010, GOLD), (0.215, -0.060, 0.026, 0.030, 0.010, GOLD))):
        box(f"Part {k} {side}", (sx + s * t / 2, y, z), (t, w, h), mat, b)
    for k in range(9):
        box(f"Contact {k} {side}", (sx + s * 0.002, -0.080 + 0.020 * k, 0.062), (0.004, 0.011, 0.020), GOLD, b, 0.05)
    traces(f"Tracks {side}", s * (CUP_X + 0.1104), s * (CUP_X + 0.0996), b)
    box(f"Battery {side}", (sx + s * 0.024, 0.0, -0.130), (0.044, 0.330, 0.250), FOIL, b, 0.10)
    box(f"Battery label {side}", (sx + s * 0.0468, 0.0, -0.130), (0.0014, 0.230, 0.130), LABEL, b, 0.05)

    # controls on the back edge of the right cup: a knurled volume wheel, a button and the charging port
    if s > 0:
        h = part["Housing"]

        def on_edge(deg):
            t = math.radians(deg)
            y, z = oval(t, CUP_A, CUP_B)
            y1, z1 = oval(t + 1e-3, CUP_A, CUP_B)
            tang = Vector((0, y1 - y, z1 - z)).normalized()
            return Vector((s * (CUP_X + 0.118), y, z)), Vector((0, tang.z, -tang.y)), tang
        p, nrm, tang = on_edge(-28)
        teeth = 44
        rings = []
        for dist, base in ((-0.010, 0.036), (0.004, 0.036), (0.006, 0.0385), (0.034, 0.0385), (0.037, 0.0365), (0.0385, 0.033)):
            ring = []
            for j in range(teeth * 4):
                r = base + (0.0011 if (j % 4) in (0, 1) and 0.004 < dist < 0.036 else 0.0)
                a = math.tau * j / (teeth * 4)
                ring.append(p + nrm * dist + tang * (r * math.cos(a)) + Vector((1, 0, 0)) * (r * math.sin(a)))
            rings.append(ring)
        loft("Volume wheel", rings, [METAL], parent=h, sharp=30)
        for name, deg, w, l, dist, mat in (("Button", -52, 0.017, 0.040, 0.0065, METAL), ("Charging port", -82, 0.013, 0.038, 0.0012, BLACK)):
            p, nrm, tang = on_edge(deg)
            rings = [[p + nrm * dd + tang * (l - ins) * u + Vector((1, 0, 0)) * (w - ins) * v
                      for u, v in ((sgnpow(math.cos(math.tau * j / 40), 0.55), sgnpow(math.sin(math.tau * j / 40), 0.9)) for j in range(40))]
                     for dd, ins in ((-0.012, 0.0), (dist - 0.002, 0.0), (dist, 0.002))]
            loft(name, rings, [mat], parent=h, sharp=40)


for s in (-1, 1):
    build_cup(s)

# the yokes: a flat metal arm around the top of each cup, a pivot at each end and a stem into the band
YOKE_X = 0.742
YOKE_R = 0.030                                # half width at the ends, which are half circles
curve_yz = [oval(math.radians(-7 + 194 * i / 6000), 0.458, 0.545, 2.35) for i in range(6001)]
yoke_len = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(curve_yz, curve_yz[1:]))
tip = [YOKE_R * (1 - math.cos(math.pi / 2 * k / 10)) for k in range(11)]
stops = tip + [YOKE_R + (yoke_len - 2 * YOKE_R) * k / 110 for k in range(1, 110)] + [yoke_len - d for d in reversed(tip)]
yoke_pts = walk(curve_yz, stops)
yoke_a = walk(curve_yz, [max(0.0, d - 0.002) for d in stops])
yoke_b = walk(curve_yz, [min(yoke_len, d + 0.002) for d in stops])


def yoke_section(i):
    d = min(stops[i], yoke_len - stops[i])
    top = smooth(1.0 - abs(stops[i] / yoke_len - 0.5) / 0.21)
    w = math.sqrt(max(0.0, YOKE_R ** 2 - max(0.0, YOKE_R - d) ** 2)) + 0.012 * top
    return [oval(math.tau * j / 40, 0.0125 * (0.6 + 0.4 * min(1.0, w / YOKE_R)), max(0.0012, w), 5.0) for j in range(40)]


for s in (-1, 1):
    side = "R" if s > 0 else "L"
    path = []
    for (y, z), p0, p1 in zip(yoke_pts, yoke_a, yoke_b):
        tang = Vector((0, p1[0] - p0[0], p1[1] - p0[1])).normalized()
        path.append((Vector((s * YOKE_X, y, z)), Vector((0, tang.z, -tang.y)), Vector((1, 0, 0))))
    sweep(f"Yoke {side}", path, yoke_section, [BRUSHED], parent=turn)
    for d in (-1, 1):
        cylinder(f"Pivot {side}{d}", (s * YOKE_X, d * 0.385, 0.0), (s * YOKE_X, d * 0.482, 0.0), 0.024, METAL, turn)
        cylinder(f"Pivot mark {side}{d}", (s * YOKE_X, d * 0.4815, 0.0), (s * YOKE_X, d * 0.4835, 0.0), 0.0125, BLACK, turn, bevel=0.05)

# the headband: a leather strap over a padded inside, stitched along both edges
BAND_A, BAND_B, BAND_Z = 0.745, 0.700, 0.735


def band(deg):
    t = math.radians(deg)
    p = Vector((BAND_A * math.sin(t), 0.0, BAND_Z + BAND_B * math.cos(t)))
    tang = Vector((BAND_A * math.cos(t), 0.0, -BAND_B * math.sin(t))).normalized()
    return p, Vector((-tang.z, 0.0, tang.x)), tang


def band_half_width(deg):
    return 0.068 + 0.036 * smooth(1.0 - abs(deg) / 80.0)


N = 160
ANG = [-85 + 170 * i / N for i in range(N + 1)]
strap = [(band(a)[0], Vector((0, 1, 0)), band(a)[1]) for a in ANG]
sweep("Band strap", strap, lambda i: [oval(math.tau * j / 40, band_half_width(ANG[i]), 0.0135, 4.0) for j in range(40)], [LEATHER], parent=turn)

ANG_P = [-64 + 128 * i / N for i in range(N + 1)]


def pad_section(i):
    a = ANG_P[i]
    e = math.cos(math.pi / 2 * abs(a) / 64.0) ** 1.25
    th = 0.0035 + 0.034 * e
    return [(u, v - 0.010 - th) for u, v in (oval(math.tau * j / 40, (band_half_width(a) - 0.010) * (0.86 + 0.14 * e), th, 3.0) for j in range(40))]


sweep("Band pad", [(band(a)[0], Vector((0, 1, 0)), band(a)[1]) for a in ANG_P], pad_section, [LEATHER], parent=turn)

verts, faces = [], []
for edge in (-1, 1):
    a = -79.0
    while a < 79.0:
        p, up, tang = band(a)
        c = p + Vector((0, edge * (band_half_width(a) - 0.016), 0)) + up * 0.0128
        base = len(verts)
        for k in range(5):
            x = -0.0062 + 0.0124 * k / 4
            r = 0.0021 * math.sqrt(max(0.05, 1.0 - (abs(x) / 0.0066) ** 2))
            for j in range(8):
                w = math.tau * j / 8
                verts.append(c + tang * x + Vector((0, 1, 0)) * (r * math.cos(w)) + up * (r * math.sin(w)))
        for k in range(4):
            for j in range(8):
                faces.append((base + k * 8 + j, base + k * 8 + (j + 1) % 8, base + (k + 1) * 8 + (j + 1) % 8, base + (k + 1) * 8 + j))
        a += math.degrees(0.0178 / 0.722)
mesh_object("Stitches", verts, faces, [THREAD], parent=turn, sharp=80, solid=False)

for s in (-1, 1):
    side = "R" if s > 0 else "L"
    # a metal sleeve closes the end of the strap, and a flat stem slides out of it down to the yoke
    sleeve = [(band(s * a)[0], Vector((0, 1, 0)), band(s * a)[1]) for a in (70.0, 70.4, 71.0, 72.5, 76, 80, 84, 87.0, 88.4, 89.0)]
    grow = (0.90, 0.97, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.97, 0.88)
    sweep(f"Sleeve {side}", sleeve, lambda i: [oval(math.tau * j / 48, 0.080 * grow[i], 0.0215 * grow[i], 4.5) for j in range(48)],
          [BRUSHED], parent=turn)
    stem = [(Vector((s * YOKE_X, 0, z)), Vector((0, 1, 0)), Vector((1, 0, 0))) for z in (0.535, 0.60, 0.68, 0.76)]
    sweep(f"Stem {side}", stem, lambda i: [oval(math.tau * j / 40, 0.043, 0.0105, 5.0) for j in range(40)], [METAL], parent=turn)
    cylinder(f"Hinge {side}", (s * YOKE_X - 0.030, 0, 0.560), (s * YOKE_X + 0.030, 0, 0.560), 0.040, BRUSHED, turn)
    for k in range(6):                        # length marks on the stem
        z = 0.622 + 0.017 * k
        box(f"Mark {k} {side}", (s * (YOKE_X + 0.0106), 0.0, z), (0.0010, 0.024 if k % 5 else 0.044, 0.0022), BLACK, turn, 0.02)


# ---------- animation ----------
def set_linear(ob):
    ad = ob.animation_data
    try:
        from bpy_extras import anim_utils
        curves = list(anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves)
    except Exception:
        curves = list(getattr(ad.action, "fcurves", []))
    for fc in curves:
        for key in fc.keyframe_points:
            key.interpolation = "LINEAR"


# the exploded view: every layer slides out along the axis of its cup, the outer ones first
TRAVEL = {"Pad": -0.12, "Baffle": 0.06, "Driver": 0.28, "Board": 0.56, "Housing": 0.98, "Face": 1.42}
ORDER = {"Face": 0.0, "Housing": 3.0, "Board": 6.0, "Driver": 9.0, "Baffle": 12.0, "Pad": 12.0}


def opened(part, f):
    """How far a layer is out at frame f of the film (0 to 1). The way back runs in the opposite order."""
    p = f - FILM[0]
    out = smooth((p - 20 - ORDER[part]) / 38.0)
    back = smooth((p - 94 - (12.0 - ORDER[part])) / 34.0)
    return out - back


for (part, s), e in layers.items():
    e.location = (0, 0, 0)
    e.keyframe_insert("location", index=0, frame=1)
    for f in range(FILM[0], FILM[1] + 1):
        e.location = (s * TRAVEL[part] * opened(part, f), 0, 0)
        e.keyframe_insert("location", index=0, frame=f)
    set_linear(e)

# ---------- floor, world and lights ----------
BACK = (0.66, 0.635, 0.60)
floor_mat, bsdf = new_material("Floor")
bsdf.inputs["Base Color"].default_value = (0.47, 0.452, 0.427, 1.0)
bsdf.inputs["Roughness"].default_value = 1.0
bsdf.inputs["Specular IOR Level"].default_value = 0.0
nt = floor_mat.node_tree
co = nt.nodes.new("ShaderNodeTexCoord")
ln = nt.nodes.new("ShaderNodeVectorMath")
ln.operation = "LENGTH"
rng = nt.nodes.new("ShaderNodeMapRange")      # the floor melts into the backdrop: no horizon from any side
rng.interpolation_type = "SMOOTHERSTEP"
rng.inputs["From Min"].default_value = 1.2
rng.inputs["From Max"].default_value = 5.0
clear = nt.nodes.new("ShaderNodeBsdfTransparent")
mix = nt.nodes.new("ShaderNodeMixShader")
nt.links.new(co.outputs["Object"], ln.inputs[0])
nt.links.new(ln.outputs["Value"], rng.inputs["Value"])
nt.links.new(rng.outputs[0], mix.inputs[0])
nt.links.new(bsdf.outputs[0], mix.inputs[1])
nt.links.new(clear.outputs[0], mix.inputs[2])
nt.links.new(mix.outputs[0], next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL").inputs[0])
R = 8.0
floor = mesh_object("Floor", [(R * math.cos(math.tau * j / 96), R * math.sin(math.tau * j / 96), 0.0) for j in range(96)],
                    [tuple(range(96))], [floor_mat], solid=False)
floor.location.z = FLOOR_Z
for f, seen_by_camera in ((1, True), (FILM[0] - 1, False)):      # in the film it only bounces light
    floor.visible_camera = seen_by_camera
    floor.keyframe_insert("visible_camera", frame=f)

world = bpy.data.worlds.new("Studio")
scene.world = world
if world.node_tree is None:
    world.use_nodes = True
nt = world.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputWorld")
co = nt.nodes.new("ShaderNodeTexCoord")       # what the metal sees: bright above, dim around, so the edges stay drawn
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
ramp = nt.nodes.new("ShaderNodeMapRange")
ramp.interpolation_type = "SMOOTHSTEP"
ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.05, 0.95
ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.10, 0.60
lit = nt.nodes.new("ShaderNodeBackground")
lit.inputs["Color"].default_value = (0.94, 0.96, 1.0, 1.0)
nt.links.new(co.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], ramp.inputs["Value"])
nt.links.new(ramp.outputs[0], lit.inputs["Strength"])
seen = nt.nodes.new("ShaderNodeBackground")
seen.inputs["Color"].default_value = (*BACK, 1.0)
seen.inputs["Strength"].default_value = 1.0
path_node = nt.nodes.new("ShaderNodeLightPath")
mix = nt.nodes.new("ShaderNodeMixShader")
nt.links.new(path_node.outputs["Is Camera Ray"], mix.inputs[0])
nt.links.new(lit.outputs[0], mix.inputs[1])
nt.links.new(seen.outputs[0], mix.inputs[2])
nt.links.new(mix.outputs[0], out.inputs[0])


def area(name, loc, target, size, power, color=(1, 1, 1)):
    data = bpy.data.lights.new(name, "AREA")
    data.shape = "RECTANGLE"
    data.size, data.size_y = size
    data.energy = power
    data.color = color
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    ob.visible_camera = False
    return ob


# the same set from the front and from the back, so an orbit camera finds good light on every side
area("Key", (-3.6, -3.4, 3.2), (0, 0, 0.45), (2.0, 2.4), 300, (1.0, 0.965, 0.92))
area("Key back", (3.6, 3.4, 3.2), (0, 0, 0.45), (2.0, 2.4), 190, (1.0, 0.975, 0.94))
area("Strip", (4.6, -1.6, 1.3), (0, 0, 0.35), (0.6, 3.4), 80, (0.94, 0.97, 1.0))
area("Strip back", (-4.6, 1.6, 1.3), (0, 0, 0.35), (0.6, 3.4), 80, (0.94, 0.97, 1.0))
area("Top", (0, 0, 5.0), (0, 0, 0.4), (3.0, 2.0), 90)


# ---------- cameras ----------
def camera(name, lens, dof=None):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.clip_start = 0.02
    if dof:
        data.dof.use_dof = True
        data.dof.focus_distance, data.dof.aperture_fstop = dof
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    return ob


def aim(ob, az, el, dist, target, roll=0.0):
    """az 0 = straight from the front, positive = towards the right ear (+X)."""
    a, e = math.radians(az), math.radians(el)
    t = Vector(target)
    loc = t + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist
    ob.location = loc
    q = (t - loc).to_track_quat("-Z", "Y")
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = q @ Matrix.Rotation(math.radians(roll), 4, "Z").to_quaternion()


MID = (0, 0, 0.485)
hero = camera("Hero", 90)
aim(hero, 38, 11, 11.4, MID)
aim(camera("Front", 90), 0, 3, 11.2, MID)
aim(camera("Side", 90), 90, 4, 11.2, MID)
aim(camera("Detail", 100, dof=(4.72, 2.8)), 52, 15, 5.25, (0.70, 0.0, 0.62))

wide, tall = camera("Wide", 70), camera("Tall", 70)
for f in range(FILM[0], FILM[1] + 1):
    p = (f - FILM[0]) / (FILM[1] + 1 - FILM[0])
    swing = math.sin(math.pi * p) ** 2        # there and back, so the last frame leads into the first
    out = opened("Face", f)                   # the camera steps back exactly as far as the parts need
    aim(wide, 34 + 8 * swing, 9 + 7 * swing, 8.7 + 1.1 * out, (0.12 * out, 0, 0.485 - 0.26 * out))
    aim(tall, 34 + 6 * swing, 9 + 7 * swing, 8.4 + 1.6 * out, (0.20 * out, 0, 0.485 - 0.20 * out), roll=90.0)
    for ob in (wide, tall):
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("rotation_quaternion", frame=f)
set_linear(wide)
set_linear(tall)

scene.camera = hero
scene.frame_start, scene.frame_end = FILM
scene.render.fps = FPS
try:
    scene.view_settings.view_transform = "Khronos PBR Neutral"
except TypeError:
    scene.view_settings.view_transform = "Standard"
