# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Camera moves. Every shot is an array per frame, made from a few keys with a C2 spline, so speed never jumps.

S1 + S3a is one take (studio -> through the fan -> over the city) and S5b + S6 + S7 is one take (canyon -> roofs -> card -> data hall).
"""
import math

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

import config as C
from kit import bake, smooth, smoother


def cspline(ts, ys, t, v0=None, v1=None):
    """Cubic spline through (ts, ys); clamped to the end speeds when they are given, natural otherwise."""
    ts, ys, t = np.asarray(ts, float), np.asarray(ys, float), np.asarray(t, float)
    one = ys.ndim == 1
    if one:
        ys = ys[:, None]
    n = len(ts)
    h = np.diff(ts)
    A, B = np.zeros((n, n)), np.zeros((n, ys.shape[1]))
    for i in range(1, n - 1):
        A[i, i - 1:i + 2] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        B[i] = 6 * ((ys[i + 1] - ys[i]) / h[i] - (ys[i] - ys[i - 1]) / h[i - 1])
    if v0 is None:
        A[0, 0] = 1
    else:
        A[0, :2] = 2 * h[0], h[0]
        B[0] = 6 * ((ys[1] - ys[0]) / h[0] - np.asarray(v0, float))
    if v1 is None:
        A[-1, -1] = 1
    else:
        A[-1, -2:] = h[-1], 2 * h[-1]
        B[-1] = 6 * (np.asarray(v1, float) - (ys[-1] - ys[-2]) / h[-1])
    M = np.linalg.solve(A, B)
    i = np.clip(np.searchsorted(ts, t, side='right') - 1, 0, n - 2)
    a, b, hh = (ts[i + 1] - t)[:, None], (t - ts[i])[:, None], h[i][:, None]
    r = (M[i] * a ** 3 + M[i + 1] * b ** 3) / (6 * hh) + (ys[i] / hh - M[i] * hh / 6) * a + (ys[i + 1] / hh - M[i + 1] * hh / 6) * b
    return r[:, 0] if one else r


def blur1(x, s):
    k = np.exp(-0.5 * (np.arange(-int(4 * s), int(4 * s) + 1) / s) ** 2)
    k /= k.sum()
    p = len(k) // 2
    y = np.pad(np.asarray(x, float), [(p, p)] + [(0, 0)] * (np.ndim(x) - 1), mode='reflect', reflect_type='odd')
    if y.ndim == 1:
        return np.convolve(y, k, 'valid')
    return np.column_stack([np.convolve(y[:, i], k, 'valid') for i in range(y.shape[1])])


def wobble(t, seed, amp):
    """Slow hand-held drift: sum of a few sines."""
    rng = np.random.default_rng(seed)
    o = np.zeros((len(t), 3))
    for f in (0.31, 0.73, 1.37, 2.3):
        o += np.sin(2 * math.pi * f * t[:, None] + rng.uniform(0, 6.28, 3)) / (1 + 2 * f)
    return o * amp


def basis(pos, tgt, up=None, right=None):
    """Quaternions of cameras at pos that look at tgt."""
    q = []
    last = None
    for i in range(len(pos)):
        f = Vector(tgt[i]) - Vector(pos[i])
        f.normalize()
        if right is not None:
            r = Vector(right)
        else:
            u = Vector(up[i]) if up is not None else Vector((0, 0, 1))
            r = f.cross(u)
        r.normalize()
        u = r.cross(f)
        u.normalize()
        m = Matrix((r, u, -f)).transposed()
        k = m.to_quaternion()
        if last is not None and k.dot(last) < 0:
            k.negate()
        last = k.copy()
        q.append(tuple(k))
    return np.array(q)


def fr(name):
    a, b = C.SHOTS[name]
    return np.arange(a, b + 1)


# --------------------------------------------------------------------------- the moves

def take_in():
    """Frames 1-174: studio, dive through the eye of the fan, glide over the sleeping city."""
    f = np.arange(1, 175)
    t = C.sec(f)
    K = [  # t      x      y      z       tx     ty    tz     lens
        (0.00, -236, -176, 92.0, -62, -14, 34.0, 46),
        (0.90, -214, -170, 101.0, -48, -11, 34.0, 45),
        (1.70, -178, -152, 120.0, -26, -6, 32.0, 41),
        (2.40, -112, -108, 134.0, -9, -3, 26.0, 34),
        (3.00, -48.0, -50.0, 104.0, -1.0, 0, 16.0, 28),
        (3.50, -17.0, -17.5, 60.0, 2.0, 0.5, 6.0, 24),
        (3.90, -9.2, -8.0, 30.0, 3.5, 0.6, 2.0, 22),
        (4.35, -9.6, -4.4, 13.0, 3.8, 0.4, 2.0, 22),
        (4.90, -11.2, -2.3, 5.6, 2.0, 0.1, 2.6, 23),
        (5.60, -10.6, -1.00, 2.70, 0.6, 0.0, 2.7, 24),
        (6.40, -8.85, -0.36, 1.72, 0.0, 0.0, 2.55, 25),
        (7.25, -7.05, -0.10, 1.36, 0.0, 0.0, 2.75, 26)]
    K = np.array(K, float)
    s = cspline(K[:, 0], np.column_stack([K[:, 1:3], np.log(K[:, 3]), K[:, 4:]]), t, v0=np.zeros(7), v1=np.r_[2.0, 0.2, -0.16, np.zeros(4)])
    pos = np.column_stack([s[:, 0], s[:, 1], np.exp(s[:, 2])])
    tgt = s[:, 3:6]
    d = np.linalg.norm(tgt - pos, axis=1)
    pos = pos + wobble(t, 3, 1.0) * (0.0022 * d)[:, None]
    A = 5.5 * np.exp(-((t - 0.0) / 1.9) ** 2) + 0.9 * np.exp(-((t - 2.9) / 0.6) ** 2) + 0.0045
    foc = np.where(t < 3.4, d * (0.80 + 0.20 * smooth(t, 0.4, 2.2)), d)
    foc = np.exp(blur1(np.log(foc), 4))
    return f, pos, tgt, basis(pos, tgt), s[:, 6], A, foc


def look_up():
    """Frames 175-222: over the boulevard, tilt from the avenue to the turning sky."""
    f = fr('S3b')
    k = (f - f[0]) / (f[-1] - f[0])
    e = smoother(k)
    pos = np.column_stack([-5.75 + 1.15 * k, 0.0 * k, 0.80 + 0.10 * e])
    pitch = np.radians(10 + 46 * smooth(k, 0.04, 0.96))
    yaw = np.radians(21 * smooth(k, 0.18, 1.0))
    d = np.column_stack([np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw) + 0.004, np.sin(pitch)])
    pos = pos + wobble(C.sec(f), 5, 0.004)
    tgt = pos + d * 4.0
    return f, pos, tgt, basis(pos, tgt), np.full(len(f), 15.5), np.full(len(f), 0.0016), np.full(len(f), 4.2)


def job_run():
    """Frames 223-258: the packet shoots past and runs into the city."""
    f = fr('S4a')
    t = C.sec(f)
    k = (f - f[0]) / (f[-1] - f[0])
    from city import packet_track
    p, _ = packet_track(f)
    y = -25.6 + 11.6 * (0.75 * k + 0.25 * k * k)
    pos = np.column_stack([0.44 - 0.06 * k, y, 0.20 + 0.78 * smooth(k)])
    aim = np.column_stack([p[:, 0] * 0 + 0.10 * (1 - k), p[:, 1] * 0.72, 0.30 + 1.45 * smooth(k)])
    aim[:, 1] = np.maximum(aim[:, 1], pos[:, 1] + 2.6)
    aim = blur1(aim, 3)
    pos = pos + wobble(t, 7, 0.012)
    return f, pos, aim, basis(pos, aim), 25 - 2 * k, np.full(len(f), 0.004), np.linalg.norm(aim - pos, axis=1)


def spire_wakes():
    """Frames 259-294: along the last mile, the light climbs, the core fires."""
    f = fr('S4b')
    t = C.sec(f)
    k = (f - f[0]) / (f[-1] - f[0])
    pos = np.column_stack([0.015 + 0 * k, -5.55 + 0.75 * k, 0.80 + 0.50 * smooth(k)])
    z = cspline([0, 0.18, 0.45, 0.70, 1.0], [1.35, 1.65, 3.15, 3.80, 3.72], k)
    aim = np.column_stack([0 * k, 0 * k, z])
    shake = wobble(t * 3.1, 11, 0.030) * (np.exp(-np.maximum(t - C.T_BOOT, 0) / 0.22) * (t >= C.T_BOOT - 0.02))[:, None]
    pos = pos + wobble(t, 9, 0.005) + shake
    return f, pos, aim, basis(pos, aim), 23 - 2.2 * smooth(k, 0.6, 1), np.full(len(f), 0.003), np.full(len(f), 5.2)


def boot_wave():
    """Frames 295-354: from the corner of the well the whole city comes on."""
    f = fr('S5a')
    t = C.sec(f)
    k = (f - f[0]) / (f[-1] - f[0])
    e = smooth(k) * 0.4 + 0.6 * k
    pos = np.column_stack([-12.6 + 1.7 * e, -9.6 + 1.2 * e, 4.5 + 1.1 * e])
    aim = np.column_stack([0.6 + 0.8 * e, 0.6 + 0 * e, 2.25 + 0.1 * e])
    pos = pos + wobble(t, 13, 0.02)
    return f, pos, aim, basis(pos, aim), 19.5 + 1.0 * e, np.full(len(f), 0.006), np.full(len(f), 15.0)


def take_out():
    """Frames 355-648: through the gate, up the canyon, over the roofs, out of the eye of the fan, into the hall."""
    f = np.arange(C.SHOTS['S5b'][0], C.LAST + 1)
    t = C.sec(f)
    H = C.EYE_H
    # part 1, in the plane x = 0: y and height, and the point it looks at
    K = np.array([  # t      y      z      ty     tz    lens
        (14.70, -16.6, 0.62, -9.0, 0.95, 19.0),
        (15.30, -12.7, 0.70, -5.0, 1.15, 18.5),
        (15.82, -9.10, 0.79, -1.0, 1.70, 18.0),
        (16.10, -7.35, 1.02, -0.3, 1.95, 18.0),
        (16.45, -5.55, 1.55, 0.0, 2.10, 18.0),
        (17.00, -4.05, 3.40, 0.0, 1.55, 19.0),
        (17.60, -3.10, 7.20, 0.0, 0.60, 21.0),
        (18.30, -1.75, 12.6, 0.0, 0.10, 23.0),
        (19.10, -0.50, 18.6, 0.0, 0.00, 24.3),
        (19.70, -0.06, 21.0, 0.0, 0.00, 24.3),
        (20.15, 0.00, H, 0.0, 0.00, 24.3),
        (20.55, 0.00, 23.6, 0.0, 0.00, 24.3),
        (21.10, 0.00, 41.0, 0.0, 0.00, 24.3),
        (21.75, 0.00, 104.0, 0.0, 0.00, 24.3),
        (22.70, 0.00, H * C.DROSTE, 0.0, 0.00, 24.3),
        (23.60, 0.00, 640.0, 0.0, 0.0, 24.3)], float)
    s = cspline(K[:, 0], np.column_stack([K[:, 1], np.log(K[:, 2]), K[:, 3:]]), t, v0=[6.2, 0.2, 6.2, 0.2, 0])
    y, z = s[:, 0], np.exp(s[:, 1])
    y = np.where(t > 19.7, y * (1 - smooth(t, 19.7, 20.1)), y)
    ty = np.where(t > 18.6, s[:, 2] * (1 - smooth(t, 18.6, 19.4)), s[:, 2])
    tz = s[:, 3]
    pos = np.column_stack([np.zeros_like(t), y, z])
    aim = np.column_stack([np.zeros_like(t), ty, tz])
    lens = s[:, 4]
    A = np.full(len(f), 0.0035)
    foc = np.linalg.norm(aim - pos, axis=1)
    w = wobble(t, 17, 1.0) * (0.0016 * np.minimum(foc, 8.0) * (1 - smooth(t, 18.6, 19.6)))[:, None]
    pos = pos + w
    q = basis(pos, aim, right=(1, 0, 0))
    # part 2: back into the hall. The card hangs on a wall, y is up there.
    import hall
    i = t > 22.70
    p2, a2, l2 = hall.camera(t[i])
    pos[i], aim[i], lens[i] = p2, a2, l2
    q2 = basis(p2, a2, up=np.tile([0, 1, 0], (i.sum(), 1)))
    if np.dot(q2[0], q[~i][-1]) < 0:
        q2 = -q2
    q[i] = q2
    foc = np.linalg.norm(aim - pos, axis=1)
    return f, pos, aim, q, lens, A, foc


def camera(name, data, coll):
    f, pos, tgt, q, lens, A, foc = data
    cd = bpy.data.cameras.new(name)
    cd.sensor_width = 36
    ob = bpy.data.objects.new(name, cd)
    coll.objects.link(ob)
    ob.rotation_mode = 'QUATERNION'
    # one extra frame on both sides so that motion blur at the ends has something to look at
    f2 = np.r_[f[0] - 1, f, f[-1] + 1]
    ext = lambda v: np.concatenate([[2 * v[0] - v[1]], v, [2 * v[-1] - v[-2]]])
    bake(ob, 'location', f2, ext(pos))
    bake(ob, 'rotation_quaternion', f2, ext(q))
    bake(cd, 'lens', f2, ext(lens))
    d = np.linalg.norm(pos, axis=1)
    bake(cd, 'clip_start', f2, ext(np.clip(foc * 0.002, 0.002, 1.0)))
    cd.clip_end = 400000.0
    cd.dof.use_dof = True
    bake(cd.id_data, 'dof.aperture_fstop', f2, np.maximum(ext(lens * 1e-3 / (2 * np.maximum(A, 1e-5))), 1e-3))
    bake(cd.id_data, 'dof.focus_distance', f2, np.maximum(ext(foc), 0.01))
    cd.dof.aperture_blades = 9
    return ob


def film(coll, takes):
    """All takes in one camera, so that any frame renders without choosing one. Half a frame before and after every cut there is an extra key
    that continues the take: motion blur never looks across a cut."""
    cd = bpy.data.cameras.new('CAM_FILM')
    cd.sensor_width = 36
    ob = bpy.data.objects.new('CAM_FILM', cd)
    coll.objects.link(ob)
    ob.rotation_mode = 'QUATERNION'
    K = []
    for f, pos, tgt, q, lens, A, foc in takes:
        h = 0.48                                             # keys closer than 0.01 frame would be merged by Blender
        ends = lambda v: np.concatenate([[v[0] + (v[0] - v[1]) * h], v, [v[-1] + (v[-1] - v[-2]) * h]])
        lens = np.broadcast_to(lens, len(f)).astype(float)
        K.append((np.r_[f[0] - h, f, f[-1] + h], ends(pos), ends(q), ends(lens), ends(np.clip(foc * 0.002, 0.002, 1.0)),
                  np.maximum(ends(lens * 1e-3 / (2 * np.maximum(A, 1e-5))), 1e-3), np.maximum(ends(foc), 0.01)))
    F, P, Q, L, N, S, D = (np.concatenate(v) for v in zip(*K))
    bake(ob, 'location', F, P)
    bake(ob, 'rotation_quaternion', F, Q)
    bake(cd, 'lens', F, L)
    bake(cd, 'clip_start', F, N)
    cd.clip_end = 400000.0
    cd.dof.use_dof = True
    bake(cd, 'dof.aperture_fstop', F, S)
    bake(cd, 'dof.focus_distance', F, D)
    cd.dof.aperture_blades = 9
    return ob


def check_cuts(ob, takes):
    """The film camera must follow each take through the whole shutter time, also on the frames next to a cut."""
    from kit import curves
    fcs = [curves(ob).find('location', index=i) for i in range(3)]
    worst = 0.0
    for f, pos, *_ in takes:
        for q in np.r_[f[:3], f[-3:]]:
            i = int(q - f[0])
            for dt in (-0.25, 0.25):
                n = i + (1 if dt > 0 else -1)
                if 0 <= n < len(f):
                    step = (pos[n] - pos[i]) * abs(dt)
                else:                                            # outside the take: it goes on as it came
                    step = (pos[i] - pos[2 * i - n]) * abs(dt)
                got = np.array([c.evaluate(float(q) + dt) for c in fcs])
                size = np.linalg.norm(pos[i] - pos[i - 1 if i else 1]) + 1e-3
                worst = max(worst, float(np.linalg.norm(got - pos[i] - step) / size))
    print(f'film camera: {len(takes)} takes, largest error next to a cut {worst:.4f} of a frame step')
    assert worst < 0.05, 'the film camera looks across a cut'


def build(coll, which=None):
    cams, takes = {}, []
    for nm, fn in (('CAM_IN', take_in), ('CAM_UP', look_up), ('CAM_JOB', job_run), ('CAM_SPIRE', spire_wakes), ('CAM_WAVE', boot_wave),
                   ('CAM_OUT', take_out)):
        if which and nm not in which:
            continue
        d = fn()
        takes.append(d)
        cams[nm] = camera(nm, d, coll)
    if not which:
        cams['CAM_FILM'] = film(coll, takes)
        check_cuts(cams['CAM_FILM'], takes)
    return cams


CAM_OF = {'S1': 'CAM_IN', 'S3a': 'CAM_IN', 'S3b': 'CAM_UP', 'S4a': 'CAM_JOB', 'S4b': 'CAM_SPIRE', 'S5a': 'CAM_WAVE', 'S5b': 'CAM_OUT',
          'S6': 'CAM_OUT', 'S7': 'CAM_OUT'}


def cam_at(frame):
    for k, (a, b) in C.SHOTS.items():
        if a <= frame <= b:
            return CAM_OF[k]
    return 'CAM_OUT'
