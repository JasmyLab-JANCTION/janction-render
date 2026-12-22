# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Does the camera ever touch something? Casts rays from the camera on every n-th frame and measures the free space around it.

  blender -b ../blend/civ_core.blend --factory-startup -P clearance.py -- first last step out.json          free space (step 1 for every frame)
  blender -b ../blend/civ_core.blend --factory-startup -P clearance.py -- first last path out.json          surfaces between one frame and the next

For every frame: the nearest surface in all directions, the nearest surface inside the picture, the near clipping plane and the way the
camera travels until the next frame. The camera is free when the nearest surface in the picture is farther than the near clipping plane.
"""
import json
import math
import sys

import bpy
from mathutils import Vector

a, b, step, out = sys.argv[sys.argv.index('--') + 1:][:4]
sc = bpy.context.scene
cam = sc.camera
N = 160                                                  # directions around the camera
GA = math.pi * (3 - math.sqrt(5))
BALL = [Vector((math.sqrt(1 - z * z) * math.cos(i * GA), math.sqrt(1 - z * z) * math.sin(i * GA), z)) for i, z in ((i, 1 - (2 * i + 1) / N) for i in range(N))]
rows, old = [], None
if step == 'path':                                       # does the way from one frame to the next go through a surface? (eight steps per frame)
    K, hits, P = 8, [], []
    for i in range((int(b) - int(a)) * K + 1):
        f = int(a) + i / K
        sc.frame_set(int(f), subframe=f - int(f))
        P.append((f, cam.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.copy()))
        if len(P) > 1:
            (f0, p0), (f1, p1) = P[-2:]
            v = p1 - p0
            if v.length > 1e-7:
                ok, p, n, j, ob, m = sc.ray_cast(bpy.context.evaluated_depsgraph_get(), p0, v.normalized(), distance=v.length)
                if ok:
                    hits.append(dict(f=round(f0, 3), ob=ob.name, way=round(v.length, 3)))
    json.dump(hits, open(out, 'w'), indent=0)
    print('PATH', a, b, 'surfaces on the way:', hits)
    sys.exit()
for f in range(int(a), int(b) + 1, int(step)):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    ce = cam.evaluated_get(dg)
    M = ce.matrix_world.copy()
    o = M.translation.copy()
    R = M.to_3x3().normalized()
    d = ce.data
    tx = d.sensor_width / 2 / d.lens
    ty = tx * 9 / 16
    view = [(R @ Vector((x / 6 * tx, y / 4 * ty, -1))).normalized() for x in range(-6, 7) for y in range(-4, 5)]
    near = dict(d=1e9)
    for where, dirs in (('around', BALL), ('picture', view)):
        for v in dirs:
            ok, p, n, i, ob, m = sc.ray_cast(dg, o, v)
            if ok:
                q = (p - o).length
                if where == 'picture':
                    q *= -(R.inverted() @ v).z                      # depth along the view axis, that is what the clipping plane cuts
                    if q < near.get('pic', 1e9):
                        near['pic'], near['pic_ob'] = q, ob.name
                elif q < near['d']:
                    near['d'], near['ob'] = q, ob.name
    rows.append(dict(f=f, around=round(near['d'], 4), at=near.get('ob'), picture=round(near.get('pic', 1e9), 4), picture_at=near.get('pic_ob'), clip=round(d.clip_start, 4), step=round((o - old).length / int(step), 4) if old else 0.0))
    old = o
json.dump(rows, open(out, 'w'), indent=0)
bad = [r for r in rows if r['picture'] <= r['clip']]
print('CLEAR', a, b, 'frames', len(rows), 'nearest around', min(rows, key=lambda r: r['around']), 'nearest in the picture', min(rows, key=lambda r: r['picture'] / max(r['clip'], 1e-9)), 'cut by the near plane:', [r['f'] for r in bad])
