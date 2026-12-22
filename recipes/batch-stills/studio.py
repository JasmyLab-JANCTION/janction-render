"""JANCTION AI 3D Recipes: put every 3D model of a folder in the same photo studio, one .blend per model.

    blender -b --factory-startup -P recipes/batch-stills/studio.py -- models/ blends/

Each .blend gets the same backdrop, the same light and five cameras, framed from the model's own size, so a stool and a sofa
fill the picture the same way. The output settings travel in the file (1600x1600, Cycles, 128 samples) and the textures are
packed into it. Reads .glb and .gltf. It only builds the files, so any computer that opens Blender can run it; the rendering
is done afterwards by examples/batch-stills/render_many.py.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SIZE, SAMPLES, LENS = 1600, 128, 70.0
CAMERAS = (("1_three_quarter", -35, 12), ("2_front", 0, 5), ("3_side", 90, 5), ("4_back", 145, 12),
           ("5_from_above", 35, 40))                       # name, degrees around the model, degrees up
BACKDROP = (0.78, 0.77, 0.75, 1.0)


def direction(around, up):
    a, u = math.radians(around), math.radians(up)
    return Vector((math.sin(a) * math.cos(u), -math.cos(a) * math.cos(u), math.sin(u)))


def distance_to_fit(corners, target, d, margin=1.14):
    """How far back a camera looking along -d must stand for every corner to be inside a square picture."""
    q = d.to_track_quat("Z", "Y")
    right, over, t = q @ Vector((1, 0, 0)), q @ Vector((0, 1, 0)), 18.0 / LENS        # half of a 36 mm sensor
    return max((p - target).dot(d) + margin * max(abs((p - target).dot(right)), abs((p - target).dot(over))) / t
               for p in corners)


def backdrop(center, floor, radius):
    """A round studio: a flat floor that curves up into a wall, so every camera sees the same clean background."""
    bend, seg = 0.45 * radius, 96
    rings = [(0.0, 0.0), (radius - bend, 0.0)]
    rings += [(radius - bend + bend * math.sin(a), bend - bend * math.cos(a)) for a in (math.pi / 2 * i / 16 for i in range(1, 17))]
    rings += [(radius, 1.1 * radius)]
    verts = [(center.x + r * math.cos(2 * math.pi * k / seg), center.y + r * math.sin(2 * math.pi * k / seg), floor + z)
             for r, z in rings[1:] for k in range(seg)] + [(center.x, center.y, floor)]
    faces = [(len(verts) - 1, k, (k + 1) % seg) for k in range(seg)]
    faces += [(i * seg + k, (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg, i * seg + (k + 1) % seg)
              for i in range(len(rings) - 2) for k in range(seg)]
    me = bpy.data.meshes.new("Backdrop")
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    mat = bpy.data.materials.new("Backdrop")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value, bsdf.inputs["Roughness"].default_value = BACKDROP, 0.9
    me.materials.append(mat)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("Backdrop", me))


def softbox(name, target, d, dist, size, watts_at_1m):
    light = bpy.data.lights.new(name, "AREA")
    light.shape, light.size, light.energy = "DISK", size, watts_at_1m * dist * dist
    ob = bpy.data.objects.new(name, light)
    ob.location, ob.rotation_euler = target + d * dist, d.to_track_quat("Z", "Y").to_euler()
    ob.visible_camera = False
    bpy.context.scene.collection.objects.link(ob)


def build(model, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=str(model))
    bpy.context.view_layer.update()
    corners = [o.matrix_world @ Vector(c) for o in s.objects if o.type == "MESH" for c in o.bound_box]
    if not corners:
        print(f"SKIPPED {model.name}: there is no mesh in it")
        return
    lo, hi = (Vector([f(p[i] for p in corners) for i in range(3)]) for f in (min, max))
    box = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    target, r, far = (lo + hi) / 2, (hi - lo).length / 2, 0.0
    for name, around, up in CAMERAS:
        d = direction(around, up)
        dist = distance_to_fit(box, target, d)
        far = max(far, dist)
        cam = bpy.data.cameras.new(name)
        cam.lens, cam.clip_start, cam.clip_end = LENS, dist / 100, dist * 100
        ob = bpy.data.objects.new(name, cam)
        ob.location, ob.rotation_euler = target + d * dist, d.to_track_quat("Z", "Y").to_euler()
        s.collection.objects.link(ob)
    s.camera = s.objects[CAMERAS[0][0]]
    backdrop(target, lo.z, 1.35 * far)
    softbox("Key", target, direction(-50, 50), 4 * r, 2.6 * r, 9.0)
    softbox("Fill", target, direction(60, 35), 5 * r, 4.0 * r, 2.5)
    softbox("Rim", target, direction(160, 55), 4 * r, 2.0 * r, 6.0)
    s.world = bpy.data.worlds.new("Studio")
    s.world.use_nodes = True
    s.world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    s.world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    s.render.engine = "CYCLES"
    s.render.resolution_x = s.render.resolution_y = SIZE
    s.render.resolution_percentage = 100
    s.cycles.samples, s.cycles.use_denoising = SAMPLES, True
    s.render.image_settings.file_format = "PNG"
    s.view_settings.view_transform, s.view_settings.look = "Khronos PBR Neutral", "None"
    s.frame_start = s.frame_end = 1
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)
    size = hi - lo
    print(f"SAVED {out.name}: {size.x:.2f} x {size.y:.2f} x {size.z:.2f} m, {len(CAMERAS)} cameras, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    models, blends = (Path(p).resolve() for p in sys.argv[sys.argv.index("--") + 1:][:2])
    blends.mkdir(parents=True, exist_ok=True)
    found = sorted(p for p in models.rglob("*") if p.suffix.lower() in (".glb", ".gltf"))
    stems = [p.stem for p in found]
    for path in found:
        # Downloads often come as <model>/scene.gltf: add the folder's name when two files are called the same
        build(path, blends / f"{path.stem if stems.count(path.stem) == 1 else path.parent.name + '_' + path.stem}.blend")
    print(f"{len(found)} models -> {blends}")
