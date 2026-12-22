# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Builds the film's scenes.

  blender -b --factory-startup -P build.py -- core out.blend        studio, card, city (frames 1-500)
  blender -b --factory-startup -P build.py -- hall out.blend        the same card on a wall of the data hall (frames 501-648)
  blender -b --factory-startup -P build.py -- stills out.blend      still pictures, one per frame (see stills.py; stills_hall for the data hall)

Options after the file: preview=job.json renders small frames locally instead of (or after) saving.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

import card
import city
import config as C
import kit
import materials as M
import shots
import stage

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets')


def load(name, w, h):
    """Linear float picture from a .npy (h, w, 3); a plain test card when it does not exist yet."""
    p = os.path.join(ASSETS, name + '.npy')
    if os.path.exists(p):
        a = np.load(p).astype(np.float32)
        h, w = a.shape[:2]
    else:
        yy, xx = np.mgrid[0:h, 0:w]
        d = np.hypot((xx - w / 2) / w, (yy - h / 2) / w)
        a = np.stack([0.02 + 0.10 * (d < .12), 0.05 + 0.3 * (d < .12), 0.1 + 0.6 * (d < .12)], -1).astype(np.float32)
    im = bpy.data.images.new(name, w, h, float_buffer=True)
    im.colorspace_settings.name = 'Linear Rec.709'
    px = np.ones((h, w, 4), np.float32)
    px[..., :3] = a
    im.pixels.foreach_set(px[::-1].ravel())                    # Blender counts rows from the bottom
    im.update()
    im.pack()
    return im


def build(kind):
    if kind.startswith('stills'):
        import stills
        stills.choose(kind)
        stills.patch()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    M.reset()
    sc = bpy.context.scene
    sc.name = 'CIVILIZATION INSIDE A GPU'
    root = kit.collection('FILM')
    inside = kit.collection('INSIDE', root)
    m = city.build(inside, load('picture', 480, 270))
    card.well_materials(m)
    card.exterior_materials(m)
    card.well_only(inside, m)
    outside = card.exterior(root, m)
    lights = kit.collection('LIGHTS', root)
    stage.sky(sc)
    stage.sky_sheet(inside)
    lit = kit.collection('KEY_RECEIVERS', root)                  # everything in the well except the fins
    for cn in ('CITY', 'WELL'):
        for o in bpy.data.collections[cn].objects:
            if not o.name.startswith('fins'):
                lit.objects.link(o)
    stage.key(lights, lit)
    far = kit.collection('FAR_WALLS', root)                      # fins, power parts and fan, for the light of the valley
    for o in bpy.data.collections['WELL'].objects:
        if o.name != 'package':
            far.objects.link(o)
    stage.valley(lights, far)
    stage.studio(lights)
    cc = kit.collection('CAMERAS', root)
    if kind.startswith('stills'):
        cams = {'CAM_FILM': stills.camera(cc)}
    else:
        cams = shots.build(cc)
    if kind in ('hall', 'stills_hall'):
        import hall
        src = [o for o in outside.objects] + [bpy.data.objects['fan_main']]
        hall.build(root, src, load('citytop', 960, 960))
        own = kit.collection('OWN_CARD', root)                   # the studio lamps only light our card, not its neighbours
        for cn in ('CARD', 'CITY', 'WELL'):
            for o in bpy.data.collections[cn].objects:
                own.objects.link(o)
        for o in lights.objects:
            if o.name.startswith('st_'):
                o.light_linking.receiver_collection = own
    stage.settings(sc)
    if kind.startswith('stills'):
        stills.settings(sc)
        stills.open_card()
    sc.camera = cams['CAM_FILM']
    return sc


def main():
    a = sys.argv[sys.argv.index('--') + 1:]
    t0 = time.time()
    sc = build(a[0])
    opt = dict(q.split('=', 1) for q in a[2:])
    print(f'BUILD {a[0]} {time.time() - t0:.1f}s')
    if a[1] != '-':
        if a[0] == 'hall':
            import hall
            sc.frame_start, sc.frame_end = C.HALL_FROM, C.LAST
            hall.on_screen(sc, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'gate_screen.json'))
        os.makedirs(os.path.dirname(os.path.abspath(a[1])), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a[1]), compress=True)
        print(f'SAVED {a[1]} {os.path.getsize(a[1]) / 1e6:.1f} MB')
    if 'preview' in opt:
        import preview
        preview.run(sc, json.load(open(opt['preview'])))


main()
