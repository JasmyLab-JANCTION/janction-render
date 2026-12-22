# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Still pictures: every frame of this scene is one picture with its own moment of the film, its own lamps and its own camera. No motion blur.

  blender -b --factory-startup -P build.py -- stills out.blend          pictures inside and around the card
  blender -b --factory-startup -P build.py -- stills_hall out.blend     pictures in the data hall
  blender -b --factory-startup -P build.py -- stills_key out.blend      the key picture (stills_tall: the upright one, 2160 x 3840)
  blender -b --factory-startup -P build.py -- stills_trick out.blend    moving: the picture on the roofs from the side and from the eye
  blender -b --factory-startup -P build.py -- stills_explode out.blend  moving: the card opens along its axis
  blender -b --factory-startup -P build.py -- stills:list.json -        try other pictures (with preview=...)

A picture is taken from the film (key 'f') or set up freely: T = film second of the city, TL = film second of the lamps, cam, tgt, lens,
A = radius of the aperture (scene units), foc = point that is sharp, key = level of the light that falls through the fan.
"""
import json
import math

import numpy as np

import config as C

KEY = [
    dict(name='key_visual', T=14.3, key=0.5, cam=(-9.6, -6.9, 2.0), tgt=(0, 0, 7.6), lens=10, A=0.003, foc=(0, 0, 3)),
]
TALL = [
    dict(name='key_visual_tall', T=14.3, key=0.5, cam=(-7.0, -5.2, 1.6), tgt=(0, 0, 9.8), lens=14, A=0.003, foc=(0, 0, 3)),
]
CORE = [
    dict(name='01_object', f=33),
    dict(name='02_eye_of_the_fan', f=75),
    dict(name='03_sleeping_city', f=165),
    dict(name='04_mechanical_sky', f=213),
    dict(name='05_job_received', f=251),
    dict(name='06_before_ignition', f=275),
    dict(name='07_boot_wave', f=313),
    dict(name='08_computing', f=345),
    dict(name='09_data_gate', f=371),
    dict(name='10_roofs_show_the_card', f=497),
    dict(name='11_the_reveal', f=531),
]
HALL = [
    dict(name='12_wall_of_worlds', f=585),
    dict(name='13_one_machine', f=641),
]



def trick(n=120, hold=24):
    """How the picture on the roofs works: from the side it is torn, from one single point it is whole."""
    out = []
    for i in range(n):
        e = float(C.smooth(i, 6, n - hold))
        az, el = math.radians(-152 + 62 * float(C.smooth(i, 0, n - hold - 6))), math.radians(17 + 73 * e)
        r = 19.0 + (C.EYE_H - 19.0) * e
        out.append(dict(name=f'trick{i + 1:03d}', T=20.7 + i / 24, TL=20.7, cam=(r * math.cos(el) * math.cos(az), r * math.cos(el) * math.sin(az), max(r * math.sin(el), 0.5)),
                        tgt=(0, 0, 0.9 * (1 - e)), right=(-math.sin(az), math.cos(az), 0.0), lens=26 + (C.LENS_TOP - 26) * e, A=0.004, foc=(0, 0, 0.6)))
    return out


def explode(n=120):
    """The card opens along its axis; the city stays where it is."""
    out = []
    for i in range(n):
        k = float(C.smooth(i, 8, n - 30))
        az, el, d = math.radians(-129 + 16 * i / (n - 1)), math.radians(33 - 7 * k), 560 + 640 * k
        aim = np.array([-math.sin(az), math.cos(az), 0.0]) * 62 * k + (0, 0, 20 + 48 * k)       # apart, it stands left of the middle
        cam = aim + d * np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
        out.append(dict(name=f'explode{i + 1:03d}', T=22.0 + i / 24, TL=22.5, open=k, cam=tuple(cam), tgt=tuple(aim), up=(0, 0, 1), lens=50, A=0.4, foc=tuple(aim)))
    return out


items = CORE
_film = {}


def choose(kind):
    global items
    if ':' in kind:
        items = json.load(open(kind.split(':', 1)[1], encoding='utf-8'))
    else:
        items = {'stills': CORE, 'stills_hall': HALL, 'stills_key': KEY, 'stills_tall': TALL, 'stills_trick': trick(), 'stills_explode': explode()}[kind]
    return items


def film_camera(f):
    """Camera of the film at frame f: position, aim, quaternion, lens, aperture radius, focus distance."""
    if not _film:
        import shots
        for fn in (shots.take_in, shots.look_up, shots.job_run, shots.spire_wakes, shots.boot_wave, shots.take_out):
            fr, pos, aim, q, lens, A, foc = fn()
            lens = np.broadcast_to(lens, len(fr))
            for i, k in enumerate(fr):
                _film[int(k)] = (pos[i], aim[i], q[i], lens[i], A[i], foc[i])
    return _film[f]


def patch():
    import stage
    for q in items:
        if 'f' in q:
            film_camera(q['f'])                              # before the clock is changed
            q['T'] = q['TL'] = (q['f'] - 1) / C.FPS
    n = len(items)
    pick = lambda fr: np.clip(np.floor(np.asarray(fr, float) + 0.5).astype(int) - 1, 0, n - 1)
    T, TL = np.array([q['T'] for q in items], float), np.array([q.get('TL', q['T']) for q in items], float)
    C.sec = lambda fr: T[pick(fr)]
    f = np.arange(1, C.END + 1)
    stage.frames = lambda: (f, TL[pick(f)])
    if any('key' in q for q in items):                       # key pictures: their own amount of light through the fan, one sun in the sky
        old, K = C.key_level, np.array([q.get('key', np.nan) for q in items], float)
        C.key_level = lambda t: np.where(np.isnan(K[pick(f)]), old(t), K[pick(f)])
        C.SKY_STRIP = 0.0


def camera(coll):
    import bpy
    from shots import basis
    from kit import bake
    P, Q, L, A, D = [], [], [], [], []
    for q in items:
        if 'f' in q:
            pos, aim, quat, lens, a, foc = film_camera(q['f'])
        else:
            pos, aim = np.array(q['cam'], float), np.array(q['tgt'], float)
            up = q.get('up', (0, 1, 0) if abs((aim - pos)[2]) > 0.9 * np.linalg.norm(aim - pos) else (0, 0, 1))
            quat = basis([pos], [aim], up=[up], right=q.get('right'))[0]
            if Q and np.dot(quat, Q[-1]) < 0:
                quat = -quat
            lens, a = q['lens'], q.get('A', 0.0)
            v = (aim - pos) / np.linalg.norm(aim - pos)
            foc = float(np.dot(np.array(q.get('foc', q['tgt']), float) - pos, v))
        P.append(pos), Q.append(quat), L.append(lens), A.append(a), D.append(foc)
    f = np.arange(1, len(items) + 1)
    P, Q, L, A, D = (np.array(v, float) for v in (P, Q, L, A, D))
    cd = bpy.data.cameras.new('CAM_STILL')
    cd.sensor_width = 36
    ob = bpy.data.objects.new('CAM_STILL', cd)
    coll.objects.link(ob)
    ob.rotation_mode = 'QUATERNION'
    bake(ob, 'location', f, P)
    bake(ob, 'rotation_quaternion', f, Q)
    bake(cd, 'lens', f, L)
    bake(cd, 'clip_start', f, np.clip(D * 0.002, 0.002, 1.0))
    cd.clip_end = 400000.0
    cd.dof.use_dof = True
    bake(cd, 'dof.aperture_fstop', f, np.maximum(L * 1e-3 / (2 * np.maximum(A, 1e-5)), 1e-3))
    bake(cd, 'dof.focus_distance', f, np.maximum(D, 0.01))
    cd.dof.aperture_blades = 9
    return ob


def open_card():
    """Keys for the parts of the card, for pictures with the key 'open' (0 closed .. 1 apart)."""
    if not any('open' in q for q in items):
        return
    from breakdown import lifts
    from kit import bake
    k = np.array([q.get('open', 0.0) for q in items], float)
    for o, dz in lifts():
        bake(o, 'location', np.arange(1, len(items) + 1), (o.location.z + dz * k), index=2)


def settings(sc):
    moving = items[0]['name'].endswith('001')
    sc.render.use_motion_blur = moving
    sc.cycles.samples = 128 if moving else 512
    sc.cycles.adaptive_threshold = 0.01 if moving else 0.005
    if moving:
        sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    sc.cycles.use_animated_seed = True
    sc.frame_start, sc.frame_end = 1, len(items)
    if items is TALL:
        sc.render.resolution_x, sc.render.resolution_y = 2160, 3840
