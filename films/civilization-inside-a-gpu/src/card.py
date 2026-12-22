# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""The graphics card: board, package surroundings, radial fins (the mountains), fans (the sky), shroud, connectors."""
import math

import bpy
import numpy as np

import config as C
import materials as M
from kit import MB, bake, collection, hermite, obj, scatter, smooth

TAU = 2 * math.pi
FAN_BOLTS = 6


def ridge(th, seed, octaves=5, base=3):
    """Periodic ridged noise on a circle, 0..1: the skyline of the fins."""
    rng = np.random.default_rng(seed)
    out, amp, tot = np.zeros_like(th), 1.0, 0.0
    f = base
    for _ in range(octaves):
        ph = rng.uniform(0, TAU, 3)
        n = np.sin(f * th + ph[0]) + 0.6 * np.sin((f + 1) * th + ph[1]) + 0.4 * np.sin((2 * f + 1) * th + ph[2])
        out += amp * (1 - np.abs(n / 2.0))
        tot += amp
        amp *= 0.52
        f = int(f * 2.1) + 1
    return np.clip(out / tot, 0, 1)


def fins(coll, m):
    """Two rings of swirled fins. The inner ring is cut like a mountain range, the outer one is the full heatsink."""
    def plate(mb, th0, z, r_in, r_out, alpha, thick, nr=5, lip=0.8):
        """Fin on a logarithmic spiral (angle alpha to the radius): grid over height z and radius."""
        k = np.linspace(0, 1, nr)
        R = r_in[:, None] * (1 - k) + r_out * k
        t = th0 + math.tan(alpha) * np.log(R / 28.0)
        X = np.stack([R * np.cos(t), R * np.sin(t), np.broadcast_to(z[:, None], R.shape)], -1)
        q = t + alpha + math.pi / 2                         # normal of the plate
        N = np.stack([np.cos(q), np.sin(q), np.zeros_like(q)], -1) * thick / 2
        w = np.stack([R, np.broadcast_to(z[:, None], R.shape)], -1)
        mb.grid(X + N, 0, uv=w, flip=True)
        mb.grid(X - N, 0, uv=w)
        # rolled inner edge
        d = np.stack([np.cos(t[:, 0] + alpha), np.sin(t[:, 0] + alpha), np.zeros(len(z))], -1)
        E, n0 = X[:, 0] - d * 0.06, N[:, 0]
        k2 = 1 + lip
        mb.grid(np.stack([X[:, 0] - n0 * k2, E - n0 * k2, E + n0 * k2, X[:, 0] + n0 * k2], 1), 1, smooth=False)
        T = np.stack([X[-1] - N[-1] * 1.5, X[-1] + N[-1] * 1.5], 1)
        mb.grid(T, 1, smooth=False)
        mb.grid(np.stack([X[-1] - N[-1] * 1.5 - [0, 0, .12], X[-1] - N[-1] * 1.5], 1), 1, smooth=False)
        mb.grid(np.stack([X[-1] + N[-1] * 1.5, X[-1] + N[-1] * 1.5 - [0, 0, .12]], 1), 1, smooth=False)

    a, b = MB(), MB()
    n = 260
    th = np.arange(n) / n * TAU
    r1 = ridge(th, C.SEED + 21, 5, 4)
    r2 = ridge(th, C.SEED + 25, 4, 9)
    hh = 4.5 + 20.0 * np.clip((r1 - 0.30) / 0.62, 0, 1) ** 1.5 + 3.0 * r2
    for i in range(n):
        k = np.linspace(0, 1, 18)
        z = -1.9 + (hh[i] + 1.9) * k
        jag = 0.35 * np.sin(z * 1.9 + 9.0 * r2[i]) + 0.22 * np.sin(z * 4.3 + i * 0.7)
        r = C.WELL_R + 0.5 + 2.4 * (1 - r1[i]) + 7.2 * k ** 1.25 + jag * (1 - k)
        plate(a, th[i], z, np.minimum(r, 38.4), 39.0, math.radians(44), 0.16)
    n2 = 230
    th2 = np.arange(n2) / n2 * TAU
    q = ridge(th2, C.SEED + 23, 4, 4)
    for i in range(n2):
        k = np.linspace(0, 1, 7)
        z = -1.9 + 35.9 * k
        r = 39.6 + 1.1 * q[i] + 1.2 * k ** 2 + (0.5 if i % 2 else 0)
        plate(b, th2[i], z, r, 50.0, math.radians(-30), 0.22, nr=4)
    obj('fins_inner', a, [m['fin'], m['finedge']], coll)
    obj('fins_outer', b, [m['fin'], m['finedge']], coll)
    # collars that tie the fins
    c = MB()
    for z in (3.0, 9.0, 15.0, 21.0, 27.0, 33.0):
        c.lathe(0, 0, [(42.0, z), (49.6, z), (49.6, z + 0.18), (42.0, z + 0.18)], 180, 0, closed=True, smooth=False)
    # cornice that closes the gap under the fan
    c.lathe(0, 0, [(43.7, 34.4), (52.0, 34.4), (52.0, 36.4), (45.2, 36.4)], 192, 2, closed=True, smooth=False)
    # heat pipes that leave the core region through the ring
    for k in range(8):
        t = (k + 0.5) / 8 * TAU
        d = np.array([math.cos(t), math.sin(t), 0])
        e = np.array([-d[1], d[0], 0])
        for off in (-3.4, 0, 3.4):
            p = [d * 27.5 + e * off + [0, 0, -1.0], d * 31 + e * off + [0, 0, 0.6], d * 34.5 + e * off * 1.05 + [0, 0, 5.0],
                 d * 38.2 + e * off * 1.1 + [0, 0, 14.0], d * 41 + e * off * 1.15 + [0, 0, 24.0], d * 43 + e * off * 1.2 + [0, 0, 35.0]]
            p = np.array(p)
            t0 = np.linspace(0, 1, len(p))
            u = np.linspace(0, 1, 40)
            c.tube(hermite(t0, p, u), 1.15, 16, 1)
    obj('fin_collars', c, [m['fin'], m['pipe'], m['black']], coll)
    # soft light behind the outer ring: the slits glow
    g = MB()
    g.lathe(0, 0, [(50.6, -2.0), (50.6, 34.6)], 128, 0, smooth=True)
    ob = obj('slit_glow', g, [m['slit']], coll)
    ob.data.flip_normals()


def components(coll, m):
    """Power delivery around the package: chokes, cans, drivers. Seen from the city they are power plants."""
    rng = np.random.default_rng(C.SEED + 31)
    mb = MB()
    # package
    mb.box(0, 0, -2.0, 45.0, 45.0, 1.30, 0, ch=0.10)
    # stiffener frame
    for sg in (-1, 1):
        mb.box(sg * 21.6, 0, -0.7, 1.4, 44.4, 0.55, 1, ch=0.08)
        mb.box(0, sg * 21.6, -0.7, 44.4 - 2.9, 1.4, 0.55, 1, ch=0.08) if False else None
        for q in (-1, 1):
            mb.box(q * 12.0, sg * 21.6, -0.7, 17.0, 1.4, 0.55, 1, ch=0.08)
    obj('package', mb, [m['substrate'], m['titan']], coll)
    pcb = MB()
    pcb.cyl(0, 0, -2.6, -2.0, 52.0, 52.0, 96, 0)
    obj('pcb_well', pcb, [m['pcb']], coll)
    k = MB()
    spots = []
    for i in range(44):
        t = (i + 0.5) / 44 * TAU
        r = 26.0 + (0.5 if i % 2 else 0)
        x, y = r * math.cos(t), r * math.sin(t)
        if abs(x) < 23.6 and abs(y) < 23.6:
            continue
        if abs(x) < 3.0:
            continue
        spots.append((x, y, t))
    for i, (x, y, t) in enumerate(spots):
        if i % 3 == 1:                       # choke
            s = 2.9
            k.box(x, y, -2.0, s, s, 2.5, 0, ch=0.18, rz=t)
            for sg in (-1, 1):
                d = np.array([math.cos(t), math.sin(t)])
                e = np.array([-d[1], d[0]])
                p = np.array([x, y]) + e * sg * (s / 2 + 0.02)
                k.box(p[0], p[1], -1.9, 1.7, 0.16, 1.9, 2, ch=0.04, rz=t)
            for q in range(6):
                k.box(x, y, -1.7 + q * 0.38, s * 1.01, s * 1.01, 0.05, 5, rz=t)
        else:                                # can
            r = 1.32
            h = 3.6 if i % 3 else 4.6
            k.box(x, y, -2.0, 2.9, 2.9, 0.40, 3, ch=0.08, rz=t)
            k.lathe(x, y, [(r * 0.96, -1.6), (r, -1.45), (r, -1.10), (r * 0.94, -0.98), (r * 0.94, -0.90), (r, -0.78), (r, h - 0.25),
                           (r * 0.90, h - 0.02), (r * 0.86, h), (0.0, h - 0.03)], 36, 1)
            for q in range(3):
                a = t + q * math.pi / 3
                k.boxes([[x, y, h]], [[r * 1.35, 0.05, 0.05]], 3, rz=a, bottom=True)
            for z in np.arange(-0.4, h - 0.5, 0.55):
                k.lathe(x, y, [(r + 0.002, z), (r + 0.028, z + 0.012), (r + 0.002, z + 0.024)], 36, 4, smooth=False)
            for q in range(5):               # risers and ladders: the plant is lived in
                a = t + 2.2 + q * 0.42
                k.box(x + (r + 0.05) * math.cos(a), y + (r + 0.05) * math.sin(a), -1.6, 0.06, 0.06, h + 1.2 - q * 0.3, 5, rz=a)
    # small parts between them
    for i in range(900):
        t = rng.uniform(0, TAU)
        r = rng.uniform(23.6, 28.4)
        x, y = r * math.cos(t), r * math.sin(t)
        if max(abs(x), abs(y)) < 23.2 or any((x - a) ** 2 + (y - b) ** 2 < 4.6 for a, b, _ in spots) or abs(x) < 0.8:
            continue
        w, d = ((0.30, 0.60), (0.50, 1.0))[rng.integers(2)]
        a = float(rng.integers(2)) * math.pi / 2
        k.box(x, y, -2.0, w, d * 0.56, 0.26, 3 if rng.random() < 0.5 else 6, ch=0.02, rz=a)
        for sg in (-1, 1):
            k.box(x - math.sin(a) * sg * d * 0.39, y + math.cos(a) * sg * d * 0.39, -2.0, w * 1.02, d * 0.22, 0.27, 1, ch=0.02, rz=a)
    obj('components', k, [m['ferrite'], m['can'], m['copper'], m['black'], m['plantlight'], m['frame'], m['ceramic']], coll)


# --------------------------------------------------------------------------- fans

def blade(mb, r0, r1, z, chord0, chord1, pitch0, pitch1, sweep, th0, m=0, nr=22, nc=14, thick=0.9, camber=0.10):
    """One swept, twisted blade with an aerofoil section, from radius r0 to r1."""
    rr = np.linspace(r0, r1, nr)
    k = (rr - r0) / (r1 - r0)
    c = chord0 + (chord1 - chord0) * k
    p = np.radians(pitch0 + (pitch1 - pitch0) * k)
    t0 = th0 + sweep * k ** 1.3
    x = 0.5 * (1 - np.cos(np.linspace(0, math.pi, nc)))              # 0 leading .. 1 trailing
    yt = 5 * 0.12 * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4) * 2.2
    yc = camber * 4 * x * (1 - x)
    S = []
    for sg in (1, -1):
        s = (x[None] - 0.5) * c[:, None]
        n = (yc[None] * c[:, None]) + sg * yt[None] * thick
        ds = s * np.cos(p)[:, None] - n * np.sin(p)[:, None]
        dz = -s * np.sin(p)[:, None] - n * np.cos(p)[:, None] * -1
        a = t0[:, None] + ds / rr[:, None]
        S.append(np.stack([rr[:, None] * np.cos(a), rr[:, None] * np.sin(a), z + dz], -1))
    mb.grid(S[0], m, flip=True)
    mb.grid(S[1], m, flip=False)


def ring(mb, r0, r1, z0, z1, seg=192, m=0, bev=0.25):
    b = min(bev, (r1 - r0) * 0.45, (z1 - z0) * 0.45)
    mb.lathe(0, 0, [(r0 + b, z0), (r1 - b, z0), (r1, z0 + b), (r1, z1 - b), (r1 - b, z1), (r0 + b, z1), (r0, z1 - b), (r0, z0 + b)], seg, m,
             closed=True, smooth=False)


def main_fan(coll, m):
    """Rim-driven fan without a hub: the middle is open, so the die can be seen from the front of the card."""
    mb = MB()
    zf = C.FAN_Z
    for i in range(C.FAN_N):
        blade(mb, C.EYE_R + 0.9, C.FAN_R - 0.3, zf, 9.8, 17.0, 34, 24, 0.86, i / C.FAN_N * TAU, thick=1.0)
    ring(mb, C.EYE_R, C.EYE_R + 1.25, zf - 2.4, zf + 2.6, 192, 1)
    ring(mb, C.FAN_R - 0.6, C.FAN_R + 0.9, zf - 4.4, zf + 3.4, 192, 0)
    mb.lathe(0, 0, [(C.EYE_R - 0.02, zf - 0.30), (C.EYE_R - 0.05, zf), (C.EYE_R - 0.02, zf + 0.30)], 192, 2, smooth=False)
    mb.lathe(0, 0, [(C.EYE_R + 0.45, zf + 2.61), (C.EYE_R + 0.80, zf + 2.61)], 192, 2, smooth=False)
    # magnets of the rim drive
    for i in range(44):
        t = i / 44 * TAU
        mb.box((C.FAN_R + 0.2) * math.cos(t), (C.FAN_R + 0.2) * math.sin(t), zf + 3.3, 1.3, 3.6, 0.35, 3 if i % 2 else 1, ch=0.06, rz=t)
    ob = obj('fan_main', mb, [m['blade'], m['rimmetal'], m['eyeglow'], m['copper_x']], coll)
    fr = np.arange(1, C.END + 1)
    ang = C.fan_angle(C.sec(fr))
    bake(ob, 'rotation_euler', fr, np.column_stack([np.zeros_like(ang), np.zeros_like(ang), ang]))
    ob.cycles.use_motion_blur = True
    ob.cycles.motion_steps = 3
    return ob


def well_only(parent, m):
    c = collection('WELL', parent)
    fins(c, m)
    components(c, m)
    main_fan(c, m)
    return c


def well_materials(m):
    m['fin'] = M.metal('fin', (0.40, 0.42, 0.45), 0.42, grain=0.10, gscale=(0.6, 0.6, 26.0), nscale=0.6, noise=0.25)
    m['finedge'] = M.metal('finedge', (0.36, 0.38, 0.42), 0.50, nscale=1.0, noise=0.2)
    m['pipe'] = M.metal('pipe', M.COPPER, 0.24, nscale=0.8, noise=0.3)
    m['substrate'] = M.substrate('substrate')
    m['pcb'] = M.plain('pcb', (0.008, 0.010, 0.015), 0.36, noise=0.3, nscale=0.6, bump=0.3, bscale=2.0, bdist=0.03, coat=0.3)
    m['ferrite'] = M.plain('ferrite', (0.052, 0.055, 0.062), 0.55, metallic=0.4, nscale=1.4, bump=0.35, bscale=26.0, bdist=0.012)
    m['can'] = M.metal('can', (0.60, 0.62, 0.66), 0.25, grain=0.05, gscale=(8, 8, 60), nscale=0.8)
    m['black'] = M.plain('black', (0.010, 0.011, 0.013), 0.40, nscale=1.0)
    m['ceramic'] = M.plain('ceramic', (0.16, 0.115, 0.085), 0.42, nscale=2.0)
    m['plantlight'] = M.glow('plantlight', (1.0, 0.46, 0.12), 2.6)
    m['blade'] = M.metal('blade', (0.055, 0.060, 0.070), 0.34, nscale=0.15, noise=0.25, metallic=0.75, coat=0.35, fog=True)
    m['rimmetal'] = M.metal('rimmetal', M.TITANIUM, 0.24, nscale=0.3)
    m['copper_x'] = M.metal('copper_x', M.COPPER, 0.25, nscale=0.3)
    m['eyeglow'] = M.glow('eyeglow', (0.16, 0.66, 1.0), 5.0, boot=(0.35, 5.0))
    m['slit'] = M.slit('slit')
    return m


# --------------------------------------------------------------------------- exterior

def arc(cx, cy, r, a0, a1, n=48):
    a = np.radians(np.linspace(a0, a1, n))
    return np.column_stack([cx + r * np.cos(a), cy + r * np.sin(a)])


def circle(cx, cy, r, n=160):
    a = np.arange(n) / n * TAU
    return np.column_stack([cx + r * np.cos(a), cy + r * np.sin(a)])


def slab2d(name, loops, z0, z1, bevel, mat, coll, res=2, sharp=32):
    """Bevelled plate from closed 2D loops (first = outline, others = holes), via a filled curve."""
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '2D'
    cu.fill_mode = 'BOTH'
    cu.bevel_depth = bevel
    cu.bevel_resolution = res
    cu.offset = -bevel
    cu.extrude = (z1 - z0) / 2 - bevel
    for lp in loops:
        sp = cu.splines.new('POLY')
        sp.points.add(len(lp) - 1)
        sp.points.foreach_set('co', np.column_stack([lp, np.zeros(len(lp)), np.ones(len(lp))]).astype(np.float32).ravel())
        sp.use_cyclic_u = True
    tmp = bpy.data.objects.new(name + '_c', cu)
    bpy.context.scene.collection.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), depsgraph=dg)
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    me.name = name
    me.materials.clear()
    me.materials.append(mat)
    me.polygons.foreach_set('material_index', np.zeros(len(me.polygons), np.int32))
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(sharp))
    ob = bpy.data.objects.new(name, me)
    ob.location.z = (z0 + z1) / 2
    coll.objects.link(ob)
    return ob


def mirror(poly, sx=1, sy=1):
    p = np.asarray(poly, float) * [sx, sy]
    return p[::-1] if sx * sy < 0 else p


def outline(grow=0.0):
    """Card outline with cut corners and two shallow waists."""
    X, Y, c = 152 + grow, 66 + grow, 15
    q = [(-X + c, -Y), (-60, -Y), (-54, -Y + 5), (-40, -Y + 5), (-34, -Y), (34, -Y), (40, -Y + 5), (54, -Y + 5), (60, -Y), (X - c, -Y),
         (X, -Y + c), (X, -20), (X - 5, -14), (X - 5, 14), (X, 20), (X, Y - c),
         (X - c, Y), (60, Y), (54, Y - 5), (40, Y - 5), (34, Y), (-34, Y), (-40, Y - 5), (-54, Y - 5), (-60, Y), (-X + c, Y),
         (-X, Y - c), (-X, -Y + c)]
    return np.array(q, float)


def side_fan(coll, m, x, k):
    mb = MB()
    zf = C.FAN_Z
    for i in range(C.FAN_N):
        blade(mb, 19.0, C.FAN_R - 0.3, zf, 9.8, 17.0, 34, 24, 0.86, i / C.FAN_N * TAU, thick=1.0)
    ring(mb, C.FAN_R - 0.6, C.FAN_R + 0.9, zf - 4.4, zf + 3.4, 192, 0)
    # hub cap: turned titanium with a recessed ring
    for prof, mt in (([(19.6, zf - 5.0), (19.6, zf + 1.6)], 0), ([(19.6, zf + 1.6), (18.6, zf + 2.6)], 1), ([(18.6, zf + 2.6), (16.0, zf + 2.75)], 1),
                     ([(16.0, zf + 2.75), (15.9, zf + 2.2)], 0), ([(15.9, zf + 2.2), (15.0, zf + 2.2)], 2), ([(15.0, zf + 2.2), (14.9, zf + 2.85)], 0),
                     ([(14.9, zf + 2.85), (0.0, zf + 2.95)], 1)):
        mb.lathe(0, 0, prof, 160, mt, smooth=len(prof) > 2 or mt == 0)
    for i in range(FAN_BOLTS):
        t = i / FAN_BOLTS * TAU
        mb.cyl(11.2 * math.cos(t), 11.2 * math.sin(t), zf + 2.8, zf + 3.35, 1.0, 0.9, 6, 0)
    mb.cyl(0, 0, zf + 2.9, zf + 3.5, 4.2, 4.0, 6, 0, smooth=False)
    ob = obj(f'fan_side{k}', mb, [m['blade'], m['hub'], m['ringlight']], coll, (x, 0, 0))
    fr = np.arange(1, C.END + 1)
    ang = -C.fan_angle(C.sec(fr)) * 1.0 + k
    bake(ob, 'rotation_euler', fr, np.column_stack([np.zeros_like(ang), np.zeros_like(ang), -ang]))
    ob.cycles.motion_steps = 3
    return ob


def screw(mb, x, y, z, r=1.5):
    mb.lathe(x, y, [(r * 1.25, z - 0.05), (r * 1.25, z + 0.12), (r * 1.05, z + 0.55), (r * 0.62, z + 0.60), (r * 0.60, z + 0.05), (0, z + 0.05)], 24, 0,
             smooth=False)


def exterior(parent, m):
    c = collection('CARD', parent)
    R = 47.4
    FX = C.FAN_X
    o = outline()
    holes = [circle(x, 0, R) for x in (-FX, 0, FX)]
    slab2d('shroud', [o] + holes, 40.0, 44.6, 0.9, m['shroud'], c)
    slab2d('skirt', [o, outline(-2.4)], 19.0, 41.0, 0.5, m['shroud'], c)
    # rounded lips round the fans
    lip = MB()
    for x in (-FX, 0, FX):
        lip.lathe(x, 0, [(46.3, 37.0), (46.3, 44.4), (46.9, 45.3), (47.9, 45.6), (49.0, 45.2), (49.3, 44.4)], 192, 0)
    obj('fan_lips', lip, [m['armor']], c)
    # titanium cross between the fans, gunmetal plates at the corners
    y1 = 63.0
    tri = np.vstack([arc(FX, 0, 51.4, 163.0, 106.5, 40), [(77, y1), (57.5, y1), (52.5, y1 - 4.4), (45.5, y1 - 4.4), (40.5, y1), (21, y1)],
                     arc(0, 0, 51.4, 73.5, 17.0, 40)])
    tri[:40] = arc(FX, 0, 51.4, 163.0, 106.5, 40)
    corner = np.vstack([arc(FX, 0, 51.4, 98.0, 28.0, 44), [(149, 22.5), (149, 50), (136, y1), (88, y1)]])
    top = np.vstack([arc(0, 0, 51.4, 108.0, 72.0, 24), [(18.5, 62.6), (12, 63.4), (-12, 63.4), (-18.5, 62.6)]])
    n = 0
    for sx in (-1, 1):
        for sy in (-1, 1):
            slab2d(f'cross{n}', [mirror(tri, sx, sy)], 44.2, 48.4, 0.55, m['titan_x'], c)
            slab2d(f'corner{n}', [mirror(corner, sx, sy)], 44.2, 47.0, 0.55, m['armor'], c)
            n += 1
    for sy in (-1, 1):
        slab2d(f'bridge{sy}', [mirror(top, 1, sy)], 44.2, 46.4, 0.45, m['armor'], c)
    # details: screws, vents, light lines, engraved grooves
    d = MB()
    for sx in (-1, 1):
        for sy in (-1, 1):
            for x, y, z in ((49, 23.5, 48.4), (72.5, 58.8, 48.4), (25.5, 58.8, 48.4), (143.5, 27, 47.0), (131, 57.5, 47.0), (95, 57.5, 47.0)):
                screw(d, sx * x, sy * y, z)
    obj('screws', d, [m['steel']], c)
    g = MB()
    for sx in (-1, 1):
        for sy in (-1, 1):
            for i in range(6):                              # vent slots in the cross plates
                y = 33.0 + i * 3.6
                w = 3.5 + (y - 14) * 0.27
                g.box(sx * 49.0, sy * y, 48.36, w * 1.5, 1.25, 0.10, 0)
            for i in range(9):                              # louvres at the card ends
                g.box(sx * (112 + i * 3.1), sy * (57.0 - 0.0 * i), 46.96, 1.0, 6.4, 0.10, 0, rz=sx * sy * 0.35)
    obj('vents', g, [m['black_x']], c)
    # ring of light round the centre fan: the only thing that says the card is thinking
    r = MB()
    r.lathe(0, 0, [(49.45, 44.62), (50.35, 44.62), (50.35, 44.95), (49.45, 44.95)], 256, 0, closed=True, smooth=False)
    obj('status_ring', r, [m['ringlight']], c)
    s = MB()
    for sy in (-1, 1):
        s.box(0, sy * 65.4, 33.0, 60, 1.6, 0.9, 0)
        for sx in (-1, 1):
            s.box(sx * 100, sy * 65.4, 33.0, 62, 1.6, 0.9, 0)
    obj('edge_light', s, [m['ringlight']], c)
    # board, backplate, slot connector, bracket
    slab2d('pcb', [np.array([(-149, -66), (-98, -66), (-98, -75.6), (-9, -75.6), (-9, -66), (118, -66), (118, 60), (-149, 60)], float),
                   circle(0, 0, 51.6, 96)], -3.6, -2.0, 0.08, m['pcb_x'], c)
    slab2d('backplate', [outline(-1.0)], -7.4, -5.2, 0.5, m['armor'], c)
    f = MB()
    n = 0
    for i in range(82):
        x = -96.4 + i * 1.045 + (1.9 if i > 10 else 0)
        for z in (-3.62, -1.98):
            f.boxes([[x, -71.6, z]], [[0.72, 6.6, 0.05]], 0, bottom=True)
    f.box(-84.5, -73.2, -3.7, 1.9, 5.2, 1.8, 1)
    obj('contacts', f, [m['gold_x'], m['black_x']], c)
    b = MB()
    b.box(-155.2, 0, -12.0, 1.2, 121, 40, 0, ch=0.25)
    b.box(-159.4, 0, 27.2, 9.6, 121, 1.2, 0, ch=0.25)
    for i, y in enumerate((-41, -18, 5, 28)):
        b.box(-156.0, y, -7.0, 1.0, 17.5, 6.6, 1, ch=0.3)
        b.box(-156.6, y, -5.6, 0.4, 14.0, 3.6, 2, ch=0.1)
    for i in range(13):
        b.box(-155.9, -50 + i * 8.0, 8.0, 0.4, 4.6, 14.0, 1)
    obj('bracket', b, [m['bracket'], m['black_x'], m['gold_x']], c)
    # power socket
    p = MB()
    p.box(62, 63.0, 6.0, 21, 10, 9.5, 0, ch=0.6)
    for i in range(6):
        for j in range(2):
            p.box(62 + (i - 2.5) * 3.0, 67.9, 7.6 + j * 3.4, 2.1, 0.5, 2.6, 1)
    obj('socket', p, [m['black_x'], m['gold_x']], c)
    # straight fins under the side fans and in the corners around the well
    s = MB()
    xs = np.arange(-149, 149.1, 1.9)
    ctr, siz = [], []
    for x in xs:
        if abs(x) < 51.2:
            y0 = math.sqrt(51.2 ** 2 - x * x)
            for sy in (-1, 1):
                ctr.append((x, sy * (y0 + 61.5) / 2, 16.5))
                siz.append((0.34, 61.5 - y0, 35.0))
        else:
            ctr.append((x, 0, 16.5))
            siz.append((0.34, 123.0, 35.0))
    s.boxes(ctr, siz, 0)
    for y in np.arange(-60, 61, 12.0):                      # folded collars
        for x0, x1 in ((-149, -52), (52, 149)):
            s.box((x0 + x1) / 2, y, 33.6, x1 - x0, 0.5, 0.4, 0)
    obj('fins_side', s, [m['fin_x']], c)
    h = MB()
    for i, y in enumerate((-44, -27, -10, 10, 27, 44)):
        for sg in (-1, 1):
            z = 5.0 + 3.0 * (i % 2)
            pth = [(sg * 53, y, z), (sg * 120, y, z), (sg * 140, y, z), (sg * 146, y, z + 1.5), (sg * 148.6, y, z + 6), (sg * 148.6, y, z + 13),
                   (sg * 146, y, z + 17.5), (sg * 140, y, z + 19), (sg * 56, y, z + 19)]
            t = np.linspace(0, 1, len(pth))
            h.tube(hermite(t, np.array(pth, float), np.linspace(0, 1, 70)), 3.0, 18, 0)
    obj('heatpipes', h, [m['copper_x']], c)
    lettering(c, m)
    side_fan(c, m, -FX, 1)
    side_fan(c, m, FX, 2)
    return c


def lettering(coll, m):
    """Small engraved type on the armour. Set type, not a logo."""
    import os
    fp = os.environ.get('FILM_FONT', 'C:/Windows/Fonts/bahnschrift.ttf')       # without it: the font that comes with Blender
    f = bpy.data.fonts.load(fp) if os.path.exists(fp) else None
    for txt, size, x, y, z, al in (('CIVILIZATION INSIDE', 3.1, 0, -61.0, 46.41, 'CENTER'),
                                   ('32 x 18 mm   8,060 TOWERS   1 CITY', 1.7, 0, 58.6, 46.41, 'CENTER'),
                                   ('RENDER NODE 01', 2.6, 96, -61.2, 47.01, 'LEFT')):
        cu = bpy.data.curves.new('txt', 'FONT')
        cu.body = txt
        cu.size = size
        cu.align_x = al
        cu.space_character = 1.25
        cu.extrude = 0.012
        if f:
            cu.font = f
        tmp = bpy.data.objects.new('txt', cu)
        bpy.context.scene.collection.objects.link(tmp)
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), depsgraph=dg)
        bpy.data.objects.remove(tmp)
        bpy.data.curves.remove(cu)
        me.materials.clear()
        me.materials.append(m['letter'])
        ob = bpy.data.objects.new('type_' + txt.split()[0], me)
        ob.location = (x, y, z)
        coll.objects.link(ob)
    for q in list(bpy.data.fonts):                               # the type is mesh now, the file must not ask for a font
        bpy.data.fonts.remove(q)


def exterior_materials(m):
    m['shroud'] = M.plain('shroud', (0.0105, 0.0115, 0.0135), 0.44, fog=False, nscale=0.05, noise=0.12, bump=0.18, bscale=14.0, bdist=0.02)
    m['armor'] = M.metal('armor', (0.052, 0.057, 0.066), 0.40, fog=False, nscale=0.05, noise=0.18, bump=0.12, bscale=10.0, bdist=0.012)
    m['titan_x'] = M.metal('titan_x', (0.30, 0.285, 0.265), 0.33, fog=False, nscale=0.05, noise=0.16, grain=0.12, gscale=(0.16, 9.0, 1.0))
    m['hub'] = M.metal('hub', (0.26, 0.25, 0.235), 0.36, nscale=0.06, noise=0.15)
    m['steel'] = M.metal('steel', (0.55, 0.56, 0.58), 0.30, fog=False, nscale=0.1, grain=0.10, gscale=(1.0, 0.2, 12.0))
    m['bracket'] = M.metal('bracket', (0.16, 0.165, 0.175), 0.42, fog=False, nscale=0.1, noise=0.2)
    m['gold_x'] = M.metal('gold_x', M.GOLD, 0.22, fog=False, nscale=0.6)
    m['copper_x'] = M.metal('copper_x2', M.COPPER, 0.24, nscale=0.06, noise=0.25)
    m['black_x'] = M.plain('black_x', (0.006, 0.006, 0.007), 0.5, fog=False)
    m['pcb_x'] = M.plain('pcb_x', (0.007, 0.010, 0.016), 0.32, fog=False, nscale=0.2, coat=0.3)
    m['fin_x'] = M.metal('fin_x', (0.42, 0.44, 0.47), 0.34, fog=False, nscale=0.05, noise=0.2)
    m['ringlight'] = M.status('ringlight')
    m['letter'] = M.plain('letter', (0.30, 0.31, 0.33), 0.35, metallic=0.9, fog=False)
    return m
