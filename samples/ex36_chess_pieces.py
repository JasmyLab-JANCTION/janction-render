"""JANCTION Render example 36: chess pawns and rooks turned from 2D profiles with the Screw modifier (one still).

Reproduce: render_final(scene_url="https://render.janction.jp/samples/ex36_chess_pieces.py",
                        width=1920, height=1080, samples=128, environment="studio", environment_visible=False)
Each piece is a half outline (a list of radius, height points) spun 360 degrees around Z, like a lathe; the board is
one plane with a checker texture. Shallow depth of field on the front pawn. Edit PAWN or ROOK to turn other shapes.
"""
import math

import bpy

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 1
S = 0.9                                            # 駒の大きさ（マス 1 m に対して）
PAWN = [(0.0, 0.0), (0.32, 0.0), (0.32, 0.06), (0.26, 0.1), (0.18, 0.17), (0.12, 0.42), (0.2, 0.46), (0.2, 0.5),
        (0.11, 0.53), (0.0, 0.53)]
ROOK = [(0.0, 0.0), (0.36, 0.0), (0.36, 0.07), (0.28, 0.12), (0.21, 0.2), (0.19, 0.6), (0.27, 0.65), (0.27, 0.86),
        (0.0, 0.86)]


def material(name, color, roughness=0.3, coat=0.0):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat
    return mat


def turned(name, profile, location, mat, head=0.0):
    """輪郭（半径, 高さ）を Z 軸のまわりに 1 周させた駒。head > 0 なら上に球（ポーンの頭）。"""
    verts = [(r * S, 0.0, z * S) for r, z in profile]
    edges = [(i, i + 1) for i in range(len(verts) - 1)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, edges, [])
    ob = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(ob)
    ob.location = location
    screw = ob.modifiers.new("Lathe", "SCREW")
    screw.angle = 2 * math.pi
    screw.steps = 64
    screw.render_steps = 64
    screw.use_merge_vertices = True
    screw.use_smooth_shade = True
    ob.data.materials.append(mat)
    parts = [ob]
    if head:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=head * S,
                                             location=(location[0], location[1], location[2] + (profile[-1][1] + head * 0.8) * S))
        h = bpy.context.active_object
        h.name = name + "Head"
        h.data.materials.append(mat)
        bpy.ops.object.shade_smooth()
        parts.append(h)
    return parts


ivory = material("Ivory", (0.92, 0.88, 0.8), roughness=0.25, coat=0.6)
ebony = material("Ebony", (0.04, 0.035, 0.03), roughness=0.2, coat=0.8)

# 盤: 1 枚の板に市松模様（8×8 マス、1 マス 1 m）
bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, 0))
board = bpy.context.active_object
board.name = "Board"
bm = bpy.data.materials.new("Board")
nt = bm.node_tree
checker = nt.nodes.new("ShaderNodeTexChecker")
checker.inputs["Scale"].default_value = 8.0
checker.inputs["Color1"].default_value = (0.62, 0.45, 0.28, 1.0)
checker.inputs["Color2"].default_value = (0.2, 0.12, 0.07, 1.0)
coord = nt.nodes.new("ShaderNodeTexCoord")
nt.links.new(coord.outputs["Generated"], checker.inputs["Vector"])
nt.links.new(checker.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
nt.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.35
board.data.materials.append(bm)

front = []
for i, x in enumerate((-1.5, -0.5, 0.5, 1.5)):
    parts = turned(f"WhitePawn{i}", PAWN, (x, -1.5, 0), ivory, head=0.14)
    if x == -0.5:
        front = parts
for x in (-2.5, 2.5):
    turned(f"WhiteRook{int(x)}", ROOK, (x, -2.5, 0), ivory)
for i, x in enumerate((-1.5, 0.5, 1.5)):
    turned(f"BlackPawn{i}", PAWN, (x, 1.5, 0), ebony, head=0.14)
turned("BlackRook", ROOK, (-2.5, 2.5, 0), ebony)

bpy.ops.object.light_add(type="AREA", location=(-3, -3, 5))
key = bpy.context.active_object
key.data.energy = 700
key.data.size = 3
key.rotation_euler = (math.radians(35), math.radians(-30), 0)

bpy.ops.object.camera_add(location=(0.8, -11.5, 6.2))   # 12/16: 奥の駒が上で切れていた → 引いて盤の駒が全部入るように
cam = bpy.context.active_object
cam.data.lens = 42
target = front[0].location.copy()
target.z = 0.35
aim = target.copy()
aim.y = 0.0          # 盤の中ほどを向く（ピントは手前のポーンのまま）
aim.x = 0.0
cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.dof.use_dof = True
cam.data.dof.focus_distance = (target - cam.location).length
cam.data.dof.aperture_fstop = 2.8
scene.camera = cam
