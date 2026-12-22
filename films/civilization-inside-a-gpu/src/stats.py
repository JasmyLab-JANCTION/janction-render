# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Counts what is really in a scene.   blender -b file.blend -P stats.py -- out.json [frame]"""
import json
import sys
import time

import bpy

a = sys.argv[sys.argv.index('--') + 1:]
sc = bpy.context.scene
sc.frame_set(int(a[1]) if len(a) > 1 else 345)
dg = bpy.context.evaluated_depsgraph_get()
t0 = time.time()
tri, own, inst, rows = {}, {}, {}, {}


def count(me):
    k = me.as_pointer()
    if k not in tri:
        me.calc_loop_triangles()
        tri[k] = len(me.loop_triangles)
    return tri[k]


where = {}
for c in bpy.data.collections:
    for o in c.objects:
        if c.name not in ('KEY_RECEIVERS', 'FAR_WALLS', 'OWN_CARD'):
            where[o.name] = c.name
for i in dg.object_instances:
    o = i.object
    if o.type != 'MESH' or not o.data:
        continue
    src = i.parent.original.name if i.is_instance and i.parent else o.original.name
    n = count(o.data)
    r = rows.setdefault(src, dict(collection=where.get(src, ''), instances=0, triangles_seen=0, meshes=set(), triangles_stored=0))
    if i.is_instance:
        r['instances'] += 1
    r['triangles_seen'] += n
    k = o.data.as_pointer()
    if k not in r['meshes']:
        r['meshes'].add(k)
        r['triangles_stored'] += n
for r in rows.values():
    r['meshes'] = len(r['meshes'])
tot = dict(objects=len([o for o in sc.objects if o.type == 'MESH']), lights=len([o for o in sc.objects if o.type == 'LIGHT']), materials=len(bpy.data.materials),
           instances=sum(r['instances'] for r in rows.values()), triangles_seen=sum(r['triangles_seen'] for r in rows.values()),
           triangles_stored=sum(tri.values()), different_meshes=len(tri))
json.dump(dict(file=bpy.data.filepath.replace('\\', '/').split('/')[-1], frame=sc.frame_current, total=tot, parts=rows), open(a[0], 'w'), indent=1)
print('TOTAL', tot, f'{time.time() - t0:.1f}s')
for k, r in sorted(rows.items(), key=lambda q: -q[1]['triangles_seen']):
    print(f"PART {k:<22}{r['collection']:<12}{r['meshes']:>6} meshes {r['instances']:>9,} instances {r['triangles_stored']:>11,} stored {r['triangles_seen']:>14,} seen")
