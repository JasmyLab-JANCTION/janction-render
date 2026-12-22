# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Small local frames for checking. {"out": folder, "w": 640, "spp": 24, "frames": [..]} or "views": [{name, f, cam, tgt, lens, ev}]"""
import math
import os
import time

import bpy
from mathutils import Vector


def run(sc, job):
    w = job.get('w', 640)
    sc.render.resolution_x, sc.render.resolution_y = job.get('size') or (w, w * 9 // 16)
    c = sc.cycles
    if not job.get('final'):                                   # "final": 1 keeps the settings of the film
        c.samples, c.adaptive_threshold, c.adaptive_min_samples = job.get('spp', 24), 0.03, 0
        c.denoising_prefilter = 'FAST'
    sc.render.use_motion_blur = job.get('blur', True)
    os.makedirs(job['out'], exist_ok=True)
    pre = job.get('prefix', 'f')
    for f in job.get('frames', []):
        t = time.time()
        sc.camera = bpy.data.objects[job.get('camera') or 'CAM_FILM']
        sc.frame_set(f)
        exr = job.get('exr')
        sc.render.image_settings.file_format = 'OPEN_EXR' if exr else 'PNG'
        sc.render.filepath = os.path.join(job['out'], f'{pre}{f:04d}' + ('.exr' if exr else '.png'))
        bpy.ops.render.render(write_still=True)
        print(f'LOOK {pre}{f:04d} {time.time() - t:.1f}s')
    for v in job.get('views', []):
        t = time.time()
        cd = bpy.data.cameras.new('v')
        co = bpy.data.objects.new('v', cd)
        sc.collection.objects.link(co)
        cd.lens, cd.clip_start, cd.clip_end = v.get('lens', 28), 0.001, 400000
        co.location = v['cam']
        co.rotation_euler = (Vector(v['tgt']) - Vector(v['cam'])).to_track_quat('-Z', v.get('up', 'Y')).to_euler()
        sc.camera = co
        if 'ortho' in v:
            cd.type, cd.ortho_scale = 'ORTHO', v['ortho']
        if 'size' in v:
            sc.render.resolution_x, sc.render.resolution_y = v['size']
        for o in v.get('hide', []):
            bpy.data.objects[o].hide_render = True
        sc.view_settings.exposure = v.get('ev', 0)
        sc.frame_set(v['f'])
        exr = v.get('exr')
        sc.render.image_settings.file_format = 'OPEN_EXR' if exr else 'PNG'
        sc.render.filepath = os.path.join(job['out'], v['name'] + ('.exr' if exr else '.png'))
        bpy.ops.render.render(write_still=True)
        print(f"LOOK {v['name']} {time.time() - t:.1f}s")
