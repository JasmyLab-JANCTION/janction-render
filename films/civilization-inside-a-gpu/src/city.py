# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""The city on the die: 8 x 6 clusters laid out like a die shot, a spire in the middle, metal decks above the streets,
memory districts across the channel."""
import math

import bpy
import numpy as np

import arch
import config as C
import materials as M
from kit import MB, bake, collection, hermite, obj, scatter, smooth

P = C.PITCH
X0, Y0 = -C.NX * P / 2, -C.NY * P / 2


def cell(i, j):
    return X0 + (i + 0.5) * P, Y0 + (j + 0.5) * P


# --------------------------------------------------------------------------- plan

def plan(rng):
    """One cluster is 19 x 14 cells and the same everywhere, mirrored about both axes, as on a real die."""
    A, B = 19, 14
    free = np.ones((A, B), bool)
    sites = []

    def put(a, b, w, d, kind):
        if a + w > A or b + d > B or not free[a:a + w, b:b + d].all():
            return False
        free[a:a + w, b:b + d] = False
        sites.append((a, b, w, d, kind))
        return True

    put(8, 5, 3, 3, 'mega')
    for a in (0, 4, 11, 15):
        put(a, 12, 4, 2, 'slab')
    put(3, 4, 2, 2, 'yard')
    put(14, 7, 2, 2, 'yard')
    for _ in range(26):
        put(int(rng.integers(A)), int(rng.integers(B)), 2, 2, 'block')
    for _ in range(46):
        w, d = ((1, 2), (2, 1))[rng.integers(2)]
        put(int(rng.integers(A)), int(rng.integers(B)), w, d, 'bar')
    for a in range(A):
        for b in range(B):
            put(a, b, 1, 1, 'tower')
    return sites


def envelope(x, y):
    d = np.hypot(x / 1.25, y)
    e = 0.30 + 1.55 * np.exp(-(d / 4.6) ** 2) + 0.30 * np.exp(-((d - 7.6) / 1.9) ** 2)
    e += 0.42 * np.exp(-np.abs(np.abs(y) - 0.45) / 0.35) * np.exp(-(x / 9.0) ** 2)      # canyon along the boulevard
    e *= 1 - 0.45 * smooth(np.maximum(np.abs(x) / 16.0, np.abs(y) / 9.0), 0.72, 1.0)
    return e


def lay_out(seed):
    rng = np.random.default_rng(seed)
    sites = plan(rng)
    out = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for ga in range(4):
                for gb in range(3):
                    for a, b, w, d, kind in sites:
                        aa, bb = ga * 20 + a, gb * 15 + b
                        i = 81 + aa if sx > 0 else 78 - aa - (w - 1)
                        j = 46 + bb if sy > 0 else 43 - bb - (d - 1)
                        x, y = X0 + (i + w / 2) * P, Y0 + (j + d / 2) * P
                        if math.hypot(x, y) < 1.50 + 0.5 * max(w, d) * P:
                            continue
                        out.append((x, y, w, d, kind))
    return out, rng


# --------------------------------------------------------------------------- prototypes

STYLES = ['terrace', 'fin', 'twin', 'via', 'brace']


def prototypes(mats, seed):
    """Returns the hidden collection and a table class -> [(height, index)]."""
    rng = np.random.default_rng(seed)
    coll = bpy.data.collections.new('PROTO_buildings')
    table, k = {}, 0

    def reg(cls, mb, h):
        nonlocal k
        ob = bpy.data.objects.new(f'b{k:03d}', mb.mesh(f'b{k:03d}', mats))
        coll.objects.link(ob)
        table.setdefault(cls, []).append((h, k))
        k += 1

    s = 0.166
    for h in (0.26, 0.36, 0.46, 0.58, 0.72, 0.90, 1.12, 1.40, 1.75, 2.15):
        for q in range(3 if h > 0.4 else 2):
            st = STYLES[int(rng.integers(5))] if h > 0.4 else ['terrace', 'via'][q]
            hh = h * rng.uniform(0.94, 1.08)
            reg('tower', arch.tower(s, s, hh, rng, st), hh)
    for h in (0.32, 0.50, 0.75, 1.05, 1.45):
        for q in range(2):
            st = STYLES[int(rng.integers(5))]
            hh = h * rng.uniform(0.94, 1.08)
            reg('bar', arch.tower(s, s + P, hh, rng, st), hh)
    for h in (0.36, 0.58, 0.90, 1.35, 1.90):
        for q in range(3):
            st = STYLES[(q * 2 + int(h * 10)) % 5]
            hh = h * rng.uniform(0.94, 1.08)
            reg('block', arch.tower(s + P, s + P, hh, rng, st), hh)
    for h in (0.24, 0.30, 0.36):
        reg('slab', arch.slab(s + 3 * P, s + P, h, rng), h)
    for h in (0.9, 1.3, 1.75, 2.3):
        for q in range(2):
            reg('mega', arch.mega(s + 2 * P, h, rng), h)
    for h in (0.10, 0.14):
        reg('yard', arch.plant(s + P, s + P, h * 2.2, rng), h)
    reg('bridge', arch.bridge(0.044), 0.0)
    return coll, table


# --------------------------------------------------------------------------- roads

def dense(path, step):
    path = np.asarray(path, float)
    out = [path[0]]
    for a, b in zip(path[:-1], path[1:]):
        n = max(1, int(np.linalg.norm(b - a) / step))
        out += [a + (b - a) * (i / n) for i in range(1, n + 1)]
    return np.array(out)


def viaduct(road, frame, path, w, t=0.018, every=0.62, zfoot=0.0, rail=0.010, foot=True):
    """Deck, kerbs and piers of one elevated road."""
    path = np.asarray(path, float)
    road.ribbon(path, w, t, 0)
    T = np.gradient(path, axis=0)
    T[:, 2] = 0
    T /= np.linalg.norm(T, axis=1)[:, None]
    S = np.column_stack([-T[:, 1], T[:, 0], np.zeros(len(T))])
    for sg in (-1, 1):
        e = path + S * (w / 2 + rail * 0.4) * sg
        a = e + [0, 0, rail * 0.6]
        frame.ribbon(a, rail, rail * 2.2, 0)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    if foot:
        for s in np.arange(every / 2, L[-1], every):
            q = np.array([np.interp(s, L, path[:, k]) for k in range(3)])
            d = np.array([np.interp(s, L, S[:, k]) for k in range(3)])
            ang = math.atan2(d[1], d[0])
            h = q[2] - t - zfoot
            if h < 0.03:
                continue
            frame.box(q[0], q[1], zfoot, w * 0.34, 0.022, h, 0, ch=0.003, rz=ang)
            frame.box(q[0], q[1], q[2] - t - 0.022, w * 1.02, 0.030, 0.022, 0, ch=0.003, rz=ang)


def roads(coll, m):
    ys = [Y0 + (46 + 14 + 0.5) * P, Y0 + (46 + 29 + 0.5) * P]
    xs = [X0 + (81 + q + 0.5) * P for q in (19, 39, 59)]
    r1, r2, fr = MB(), MB(), MB()
    for sg in (-1, 1):
        for x in xs:
            viaduct(r1, fr, dense([(sg * x, -8.95, 0.36), (sg * x, 8.95, 0.36)], 0.5), 0.090)
        for y in ys:
            viaduct(r2, fr, dense([(-15.9, sg * y, 0.60), (15.9, sg * y, 0.60)], 0.5), 0.100)
    obj('road_y', r1, [m['hw1']], coll)
    obj('road_x', r2, [m['hw2']], coll)
    # ring road round the core and the ramps into the boulevard
    r3 = MB()
    a = np.linspace(0, 2 * math.pi, 181)
    for R, z, w in ((2.02, 1.02, 0.13), (2.24, 1.02, 0.13)):
        e = 5.0                                   # superellipse: straight sides, wide curves
        c, s = np.cos(a), np.sin(a)
        q = (np.abs(c) ** e + np.abs(s) ** e) ** (-1 / e)
        pth = np.column_stack([R * q * c * 1.55, R * q * s * 0.80, np.full(len(a), z)])
        viaduct(r3, fr, pth, w, every=0.9, foot=(R < 2.1))
    for sx in (-1, 1):
        for off, z in ((0.105, 0.42), (-0.105, 0.42)):
            t = np.linspace(0, 1, 60)
            x = 15.9 - 14.9 * t
            zz = z + 0.25 * smooth(t, 0.25, 0.55) * (1 - smooth(t, 0.62, 0.95)) + 0.0
            viaduct(r3, fr, np.column_stack([sx * x, np.full(60, off), zz]), 0.085, every=0.8)
    obj('road_ring', r3, [m['hw3']], coll)
    obj('road_frames', fr, [m['frame']], coll)


TRUNK = np.array([(0, -46.0, -0.10), (0, -30.0, -0.10), (0, -20.0, -0.05), (0, -14.0, 0.05), (0, -11.0, 0.36), (0, -9.4, 0.58),
                  (0, -7.5, 0.50), (0, -4.0, 0.42), (0, -1.55, 0.40)])


def trunk_path(n=400):
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(TRUNK, axis=0), axis=1))])
    u = np.linspace(0, s[-1], n)
    return hermite(s, TRUNK, u), u


def trunk(coll, m):
    path, _ = trunk_path(420)
    r, fr = MB(), MB()
    viaduct(r, fr, path, 0.24, t=0.030, every=1.1, zfoot=-0.7, rail=0.016)
    north = path * [1, -1, 1]
    r2 = MB()
    viaduct(r2, fr, north, 0.24, t=0.030, every=1.1, zfoot=-0.7, rail=0.016)
    obj('trunk_s', r, [m['trunk']], coll)
    obj('trunk_n', r2, [m['hw3']], coll)
    # lamp masts along the approach
    mst = MB()
    for y in np.arange(-26, -1.6, 0.8):
        z = np.interp(y, path[:, 1], path[:, 2])
        for sg in (-1, 1):
            mst.box(sg * 0.150, y, z, 0.010, 0.010, 0.16, 0)
            mst.box(sg * 0.138, y, z + 0.155, 0.034, 0.010, 0.006, 0)
            mst.boxes([[sg * 0.128, y, z + 0.153]], [[0.016, 0.008, 0.003]], 1, bottom=True)
    obj('trunk_lamps', mst, [m['frame'], m['lamp']], coll)
    obj('road_frames2', fr, [m['frame']], coll)


# --------------------------------------------------------------------------- clock tree

def clock_tree(coll, m):
    """H-tree of light rails: every cluster is the same distance from the spire, as in a real clock network."""
    ya = Y0 + (46 + 14 + 0.5) * P
    yb = Y0 + (46 + 29 + 0.5) * P
    x1, x2, x3 = (X0 + (81 + q + 0.5) * P for q in (19, 39, 59))
    mb, fr = MB(), MB()
    zt = 1.16

    def seg(a, b, u0, r=0.015, wide=0.030):
        a, b = np.array(a, float), np.array(b, float)
        L = np.linalg.norm(b - a)
        n = max(2, int(L / 0.25))
        pth = a + (b - a) * np.linspace(0, 1, n)[:, None]
        k = len(mb.F)
        d = (b - a) / L
        side = np.array([-d[1], d[0], 0]) * wide
        for sg in (-1, 1):
            mb.tube(pth + side * sg, r, 8, 0)
        for q in range(k, len(mb.F)):
            F, mi, sm, uv = mb.F[q]
            uv = uv.copy()
            uv[..., 0] += u0
            mb.F[q] = (F, mi, sm, uv)
        for s in np.arange(0.4, L, 0.8):
            p = a + d * s
            ang = math.atan2(d[1], d[0])
            if wide > 0.1:                      # over the boulevard the rails hang on the houses, the middle stays open
                e = side / wide
                for sg in (-1, 1):
                    q = p + e * sg * 0.204
                    fr.box(q[0], q[1], zt - 0.016, 0.012, 0.040, 0.008, 0, rz=ang)
                    fr.box(q[0], q[1], zt - 0.060, 0.008, 0.028, 0.044, 0, rz=ang)
                w0 = p + e * 0.21 + [0, 0, 0.03]                  # a wire across, with a lamp in the middle
                w1 = p - e * 0.21 + [0, 0, 0.03]
                mid = p + [0, 0, 0.012]
                fr.beams([w0, mid], [mid, w1], 0.0016, 0)
                fr.boxes([mid - [0, 0, 0.006]], [[0.014, 0.014, 0.006]], 0, bottom=True)
                fr.boxes([mid - [0, 0, 0.0095]], [[0.010, 0.010, 0.0035]], 1, bottom=True)
                continue
            fr.box(p[0], p[1], 0.0, 0.020, 0.020, zt - 0.02, 0, rz=ang)
            fr.box(p[0], p[1], zt - 0.035, 0.022, 0.110, 0.016, 0, rz=ang)
            fr.box(p[0], p[1], zt + 0.018, 0.018, 0.090, 0.008, 0, rz=ang)
        return u0 + L

    for sx in (-1, 1):
        u1 = seg((sx * 1.25, 0, zt), (sx * x2, 0, zt), 1.25, r=0.0065, wide=0.186)
        for sy in (-1, 1):
            u2 = seg((sx * x2, 0, zt), (sx * x2, sy * ya, zt), u1)
            u3 = seg((sx * x2, sy * ya, zt), (sx * x2, sy * yb, zt), u2)
            for xx in (x1, x3):
                seg((sx * x2, sy * ya, zt), (sx * xx, sy * ya, zt), u2)
                e = seg((sx * x2, sy * yb, zt), (sx * xx, sy * yb, zt), u3)
                seg((sx * xx, sy * yb, zt), (sx * xx, sy * (yb + 2.7), zt), e)
    obj('clock_tree', mb, [m['rail']], coll)
    obj('clock_frames', fr, [m['frame'], m['lamp']], coll)


# --------------------------------------------------------------------------- spire

SP = 1.42                                   # size of the spire
CORE_Z = 3.10 * SP


def spire(coll, m):
    """The scheduler. Materials: 0 dark metal, 1 titanium, 2 copper, 3 light, 4 windows, 5 beacon."""
    mats = [m['frame'], m['titan'], m['copper'], m['spire'], m['fac_c'], m['beacon'], m['graphite']]
    mb = MB()
    # plinth: octagonal steps with a line of light under each
    for r, z, h in ((1.02, 0.0, 0.035), (0.86, 0.035, 0.045), (0.70, 0.080, 0.06), (0.54, 0.14, 0.10)):
        o = math.pi / 8
        k = 1 / math.cos(o)
        mb.cyl(0, 0, z, z + h, r * k, r * k, 8, 6, a0=o, smooth=False)
        mb.lathe(0, 0, [(r * k + 0.001, z + h - 0.010), (r * k + 0.006, z + h - 0.006), (r * k + 0.001, z + h - 0.002)], 8, 3, smooth=False)
        for q in range(8):
            t = q * math.pi / 4
            mb.box(math.cos(t) * (r + 0.01), math.sin(t) * (r + 0.01), z, 0.016, r * 0.34, h + 0.010, 1, ch=0.002, rz=t)
    # shaft
    zs = np.linspace(0.24, 2.50, 11)
    for i in range(10):
        w0 = 0.34 - 0.145 * smooth(i / 9.0)
        mb.box(0, 0, zs[i], w0, w0, zs[i + 1] - zs[i], 4)
        arch.ring_ribs(mb, 0, 0, w0, w0, zs[i], zs[i + 1] + 0.01, 9, 9, 0.010, 0.0075, 0)
        arch.ledges(mb, 0, 0, w0, w0, np.arange(zs[i] + 0.055, zs[i + 1], 0.055), 0.0095, 0.004, 0)
        arch.ledges(mb, 0, 0, w0, w0, [zs[i + 1]], 0.018, 0.012, 1)
        for sx in (-1, 1):
            for sy in (-1, 1):
                mb.box(sx * w0 / 2, sy * w0 / 2, zs[i], 0.026, 0.026, zs[i + 1] - zs[i], 1, ch=0.004)
    # four buttress blades
    for q in range(4):
        t = q * math.pi / 2 + math.pi / 4
        c, s = math.cos(t), math.sin(t)
        zz = np.linspace(0.10, 2.15, 34)
        out = 0.60 - 0.44 * smooth(zz, 0.10, 2.15) ** 0.62 + 0.03
        ins = np.full_like(zz, 0.13)
        for off, mat in ((0.020, 0), (-0.020, 0)):
            pass
        n = np.array([-s, c, 0])
        d = np.array([c, s, 0])
        A = d * out[:, None] + [0, 0, 1] * zz[:, None]
        Bq = d * ins[:, None] + [0, 0, 1] * zz[:, None]
        th = 0.017
        mb.grid(np.stack([A + n * th, Bq + n * th], 1), 0, smooth=False)
        mb.grid(np.stack([Bq - n * th, A - n * th], 1), 0, smooth=False)
        mb.grid(np.stack([A - n * th, A + n * th], 1), 1, smooth=False)
        # light set into the edge
        E = A + d * 0.004
        mb.grid(np.stack([E - n * 0.005, E + n * 0.005], 1), 3, smooth=False)
        for z in np.arange(0.25, 2.0, 0.14):
            o = 0.60 - 0.44 * smooth(z, 0.10, 2.15) ** 0.62 + 0.03
            mb.beams([d * o + [0, 0, z]], [d * 0.12 + [0, 0, z + 0.05]], 0.012, 1)
            mb.boxes([d * (o * 0.62) + [0, 0, z + 0.03]], [[0.05, 0.05, 0.010]], 0, bottom=True, rz=t)
    # prongs that hold the core
    for q in range(4):
        t = q * math.pi / 2
        c, s = math.cos(t), math.sin(t)
        zz = np.linspace(2.44, 3.78, 30)
        r = 0.09 + 0.135 * np.sin(np.clip((zz - 2.44) / 1.34, 0, 1) * math.pi) ** 0.8
        pth = np.column_stack([c * r, s * r, zz])
        mb.tube(pth, 0.017, 10, 1)
        pth2 = np.column_stack([c * (r + 0.021), s * (r + 0.021), zz])
        mb.tube(pth2, 0.0045, 6, 3)
    arch.ledges(mb, 0, 0, 0.17, 0.17, [2.50, 2.53, 2.56], 0.02, 0.012, 1)
    # needle
    mb.cyl(0, 0, 3.72, 3.86, 0.105, 0.075, 16, 1)
    mb.cyl(0, 0, 3.86, 4.35, 0.034, 0.022, 12, 0)
    mb.cyl(0, 0, 4.35, 4.95, 0.014, 0.004, 8, 1)
    for z, r in ((3.95, 0.075), (4.08, 0.062), (4.20, 0.050), (4.32, 0.040)):
        mb.lathe(0, 0, [(r - 0.012, z), (r, z + 0.004), (r - 0.012, z + 0.008)], 24, 2, closed=True)
    mb.boxes([[0, 0, 4.96]], [[0.02, 0.02, 0.02]], 5, bottom=True)
    big = MB()
    big.merge(mb, s=SP)
    obj('spire', big, mats, coll)
    # core: a crystal of light
    cr = MB()
    n = 6
    a = np.arange(n) / n * 2 * math.pi
    ring = np.column_stack([np.cos(a) * 0.092, np.sin(a) * 0.092])
    V = np.vstack([np.column_stack([ring, np.full(n, -0.07)]), np.column_stack([ring, np.full(n, 0.07)]), [[0, 0, -0.20], [0, 0, 0.20]]])
    Fq = [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)]
    Ft = [[(i + 1) % n, i, 2 * n] for i in range(n)] + [[i + n, (i + 1) % n + n, 2 * n + 1] for i in range(n)]
    cr.push(V, Fq, 0)
    cr.push(V, Ft, 0)
    core = obj('spire_core', cr, [m['core']], coll, (0, 0, CORE_Z))
    core.scale = (SP * 1.15,) * 3
    fr = np.arange(1, C.END + 1)
    t = C.sec(fr)
    rate = 0.05 + 0.75 * smooth(t, C.T_HIT, C.T_BOOT + 0.6)
    ang = np.cumsum(rate) / C.FPS * 2 * math.pi
    bake(core, 'rotation_euler', fr, np.column_stack([np.zeros_like(ang), np.zeros_like(ang), ang]))
    # three rings that wake up with the job
    for k, (R, w, h) in enumerate(((0.50, 0.040, 0.075), (0.66, 0.046, 0.088), (0.84, 0.054, 0.104))):
        g = MB()
        g.lathe(0, 0, [(R - w / 2, -h / 2), (R + w / 2, -h / 2), (R + w / 2, h / 2), (R - w / 2, h / 2)], 96, 1, smooth=False, closed=True)
        g.lathe(0, 0, [(R + w / 2 + 0.001, -0.005), (R + w / 2 + 0.003, 0), (R + w / 2 + 0.001, 0.005)], 96, 3, smooth=False)
        g.lathe(0, 0, [(R - w / 2 - 0.001, 0.005), (R - w / 2 - 0.003, 0), (R - w / 2 - 0.001, -0.005)], 96, 3, smooth=False)
        for q in range(24):
            t0 = q / 24 * 2 * math.pi
            g.box(math.cos(t0) * R, math.sin(t0) * R, -h * 0.62, w * 1.35, R * 0.10, h * 1.24, 0 if q % 6 else 2, ch=0.003, rz=t0)
        ob = obj(f'spire_ring{k}', g, mats, coll, (0, 0, CORE_Z))
        base = [(0.42, 0.10), (-0.55, 0.35), (0.16, -0.62)][k]
        sp = [1.0, -0.72, 0.55][k]
        rate = 0.018 + 0.62 * smooth(t, C.T_HIT + 0.1, C.T_BOOT + 0.8)
        ang = np.cumsum(rate) / C.FPS * 2 * math.pi * sp
        bake(ob, 'rotation_euler', fr, np.column_stack([base[0] + np.sin(ang) * 0.9, base[1] + ang * 0.8, ang]))


# --------------------------------------------------------------------------- edge of the die, wires, memory

def edge(coll, m):
    mats = [m['frame'], m['graphite'], m['copper'], m['strip'], m['gold']]
    mb = MB()
    hx, hy = 16.12, 9.12
    mb.box(0, 0, -0.72, 2 * hx + 0.30, 2 * hy + 0.30, 0.715, 1)
    gate = 0.55
    for sg in (-1, 1):
        for q in (-1, 1):
            L = hx - gate
            mb.box(q * (gate + L / 2), sg * hy, 0, L, 0.10, 0.20, 0, ch=0.006)
            mb.box(q * (gate + L / 2), sg * (hy + 0.052), 0.150, L, 0.006, 0.006, 3)
        mb.box(sg * hx, 0, 0, 0.10, 2 * hy, 0.20, 0, ch=0.006)
        mb.box(sg * (hx + 0.052), 0, 0.150, 0.006, 2 * hy, 0.006, 3)
    ys = np.arange(-8.75, 8.76, 0.25)
    xs = np.r_[np.arange(-15.75, -0.7, 0.5), np.arange(0.75, 15.8, 0.5)]
    for sg in (-1, 1):
        mb.boxes(np.column_stack([np.full(len(ys), sg * hx), ys, np.full(len(ys), 0.125)]), [[0.16, 0.10, 0.25]], 0, ch=0.006)
        mb.boxes(np.column_stack([xs, np.full(len(xs), sg * hy), np.full(len(xs), 0.125)]), [[0.10, 0.16, 0.25]], 0, ch=0.006)
        # strata of the die itself, seen from the channel
        for k, z in enumerate((-0.62, -0.50, -0.38, -0.26, -0.14)):
            mb.box(sg * (hx + 0.155), 0, z, 0.02, 2 * hy, 0.030, 2 if k % 2 else 0)
            mb.box(0, sg * (hy + 0.155), z, 2 * hx, 0.02, 0.030, 2 if k % 2 else 0)
        # gate towers on the trunk
        for q in (-1, 1):
            x = q * (gate - 0.07)
            for i, (w, z0, z1) in enumerate(((0.30, 0, 1.10), (0.24, 1.10, 2.00), (0.17, 2.00, 2.80))):
                mb.box(x, sg * hy, z0, w, w, z1 - z0, 0, ch=0.008)
                arch.ring_ribs(mb, x, sg * hy, w, w, z0 + 0.02, z1 - 0.02, 6, 6, 0.007, 0.010, 1)
                mb.box(x - q * (w / 2 + 0.002), sg * hy, z0 + 0.05, 0.006, 0.012, z1 - z0 - 0.1, 3)
        mb.box(0, sg * hy, 2.36, 2 * gate, 0.11, 0.10, 0, ch=0.01)
        mb.box(0, sg * hy, 2.58, 2 * gate, 0.06, 0.04, 1, ch=0.008)
        mb.box(0, sg * hy, 2.345, 2 * gate - 0.3, 0.02, 0.012, 3)
    obj('die_edge', mb, mats, coll)

    # golden wires: from pads on the wall down to the substrate
    w = MB()
    ids = []
    rng = np.random.default_rng(C.SEED + 5)

    def wire(p0, d, h, reach):
        d = np.array([*d, 0.0])
        a = np.array(p0, float)
        b = a + d * reach
        b[2] = -0.66
        up = np.array([0, 0, 1.0])
        q1 = a + up * h * 0.95 + d * reach * 0.02
        q2 = a + up * h * 1.12 + d * reach * 0.42
        t = np.linspace(0, 1, 30)[:, None]
        pth = (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * q1 + 3 * (1 - t) * t ** 2 * q2 + t ** 3 * b
        k = len(w.F)
        n0 = w.nv
        w.tube(pth, 0.026, 10, 0)
        w.cyl(a[0], a[1], a[2] - 0.02, a[2] + 0.040, 0.070, 0.060, 16, 0)
        w.cyl(a[0], a[1], a[2] + 0.040, a[2] + 0.09, 0.060, 0.026, 16, 0)
        w.box(b[0], b[1], -0.70, 0.14, 0.14, 0.035, 0, ch=0.01)
        ids.append(w.nv - n0)

    for sg in (-1, 1):
        for i, y in enumerate(ys):
            wire((sg * hx, y, 0.25), (sg, 0), (1.50 if i % 2 else 2.35) + rng.uniform(-0.05, 0.05), 3.3 if i % 2 else 4.7)
        for q in (-1, 1):
            for i, x in enumerate((0.75, 1.25, 1.75, 2.25)):
                wire((q * x, sg * hy, 0.25), (0, sg), (2.3 - 0.22 * i), 5.2 - 0.5 * i)
    me = w.mesh('wires', [m['arcs']])
    at = me.attributes.new('wire', 'FLOAT', 'POINT')
    at.data.foreach_set('value', np.repeat(np.arange(len(ids)), ids).astype(np.float32))
    obj('wires', me, None, coll)


def memory(coll, m, seed):
    rng = np.random.default_rng(seed)
    slots = [m['fac_a'], m['fac_b'], m['fac_c'], m['frame'], m['memroof'], m['titan'], m['copper'], m['strata'], m['beacon'], m['graphite']]
    pc = bpy.data.collections.new('PROTO_vaults')
    for k in range(5):
        mb = arch.vault(0.80, [1.30, 1.42, 1.52, 1.62, 1.75][k], rng)
        pc.objects.link(bpy.data.objects.new(f'v{k}', mb.mesh(f'v{k}', slots)))
    pts, pid = [], []
    base = MB()
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = sx * 9.1, sy * 14.2
            base.box(cx, cy, -0.70, 11.9, 7.0, 0.22, 0, ch=0.03)
            base.box(cx, cy, -0.50, 11.6, 6.7, 0.06, 1, ch=0.01)
            for i in range(12):
                for j in range(7):
                    pts.append((cx + (i - 5.5) * 0.96, cy + (j - 3) * 0.96, -0.45))
                    pid.append(int(rng.choice(5, p=[.3, .25, .2, .15, .1])))
    obj('mem_base', base, [m['graphite'], m['memfloor']], coll)
    scatter('mem_vaults', coll, pc, pts, pid)
    # the bus between memory and die
    b = MB()
    for sx in (-1, 1):
        for sy in (-1, 1):
            b.box(sx * 9.1, sy * 9.95, -0.70, 11.4, 1.45, 0.05, 0)
    obj('bus', b, [m['bus']], coll)


# --------------------------------------------------------------------------- couriers

def couriers(coll, m, seed, n=1500):
    """Small craft in fixed lanes over the avenues. Position = lane start + speed * time, so every frame stands alone."""
    rng = np.random.default_rng(seed)
    me = bpy.data.meshes.new('couriers')
    ya = [0.0, 0.0] + [s * (Y0 + (46 + q + 0.5) * P) for q in (14, 29) for s in (-1, 1)]
    xa = [0.0] + [s * (X0 + (81 + q + 0.5) * P) for q in (19, 39, 59) for s in (-1, 1)]
    st, ve, le, ph = [], [], [], []
    for _ in range(n):
        lvl = rng.choice([0.24, 0.48, 0.75, 0.88, 1.30, 1.45, 1.6])
        sg = rng.choice([-1, 1])
        if rng.random() < 0.55:
            y = ya[rng.integers(len(ya))] + sg * rng.uniform(0.02, 0.06)
            st.append((-sg * 15.8, y, lvl + rng.normal(0, 0.012)))
            ve.append((sg, 0, 0))
            le.append(31.6)
        else:
            x = xa[rng.integers(len(xa))] + sg * rng.uniform(0.02, 0.06)
            st.append((x, -sg * 8.9, lvl + rng.normal(0, 0.012)))
            ve.append((0, sg, 0))
            le.append(17.8)
        ph.append(rng.uniform(0, 1))
    st = np.array(st, np.float32)
    me.vertices.add(n)
    me.vertices.foreach_set('co', st.ravel())
    for nm, ty, key, d in (('dir', 'FLOAT_VECTOR', 'vector', np.array(ve, np.float32)), ('len', 'FLOAT', 'value', np.array(le, np.float32)),
                           ('ph', 'FLOAT', 'value', np.array(ph, np.float32)),
                           ('spd', 'FLOAT', 'value', rng.uniform(0.25, 0.5, n).astype(np.float32)),
                           ('rot', 'FLOAT_VECTOR', 'vector',
                            np.column_stack([np.zeros(n), np.zeros(n), np.arctan2(np.array(ve)[:, 1], np.array(ve)[:, 0])]).astype(np.float32))):
        a = me.attributes.new(nm, ty, 'POINT')
        a.data.foreach_set(key, d.ravel())
    ob = bpy.data.objects.new('couriers', me)
    coll.objects.link(ob)
    mb = MB()
    mb.boxes([[0, 0, 0]], [[0.016, 0.0042, 0.0030]], 0, bottom=True)
    mb.boxes([[0.0085, 0, 0]], [[0.0015, 0.0036, 0.0020]], 1, bottom=True)
    mb.boxes([[-0.0085, 0.0012, 0], [-0.0085, -0.0012, 0]], [[0.0015, 0.0010, 0.0014]], 2, bottom=True)
    pc = bpy.data.collections.new('PROTO_courier')
    pc.objects.link(bpy.data.objects.new('courier', mb.mesh('courier', [m['frame'], m['craft'], m['tail']])))
    ng = bpy.data.node_groups.new('couriers_gn', 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nd, lk = ng.nodes, ng.links
    gi, go = nd.new('NodeGroupInput'), nd.new('NodeGroupOutput')

    def named(nm, dt):
        a = nd.new('GeometryNodeInputNamedAttribute')
        a.data_type = dt
        a.inputs['Name'].default_value = nm
        return a.outputs['Attribute']

    def mth(op, a, b):
        q = nd.new('ShaderNodeMath')
        q.operation = op
        for s, v in zip(q.inputs, (a, b)):
            if hasattr(v, 'is_output'):
                lk.new(v, s)
            elif v is not None:
                s.default_value = v
        return q.outputs[0]

    # traffic is thin while the city sleeps and speeds up with the load: distance travelled is keyed, not simulated
    dist = nd.new('ShaderNodeValue')
    dist.name = 'dist'
    fr = np.arange(1, C.END + 1)
    t = C.sec(fr)
    v = 1.0 + 3.6 * smooth(t, C.T_BOOT + 0.4, C.T_BOOT + 2.6)
    bake(ng, 'nodes["dist"].outputs[0].default_value', fr, np.cumsum(v) / C.FPS)
    q = mth('MULTIPLY', dist.outputs[0], named('spd', 'FLOAT'))
    q = mth('ADD', mth('DIVIDE', q, named('len', 'FLOAT')), named('ph', 'FLOAT'))
    q = mth('MULTIPLY', mth('FRACT', q, None), named('len', 'FLOAT'))
    sc = nd.new('ShaderNodeVectorMath')
    sc.operation = 'SCALE'
    lk.new(named('dir', 'FLOAT_VECTOR'), sc.inputs[0])
    lk.new(q, sc.inputs[3])
    sp = nd.new('GeometryNodeSetPosition')
    lk.new(gi.outputs[0], sp.inputs['Geometry'])
    lk.new(sc.outputs[0], sp.inputs['Offset'])
    ci = nd.new('GeometryNodeCollectionInfo')
    ci.inputs['Collection'].default_value = pc
    ip = nd.new('GeometryNodeInstanceOnPoints')
    lk.new(sp.outputs[0], ip.inputs['Points'])
    lk.new(ci.outputs[0], ip.inputs['Instance'])
    lk.new(named('rot', 'FLOAT_VECTOR'), ip.inputs['Rotation'])
    lk.new(ip.outputs[0], go.inputs[0])
    ob.modifiers.new('gn', 'NODES').node_group = ng


# --------------------------------------------------------------------------- the job

def packet_track(frames):
    """Position of the packet: along the trunk, then up the spire."""
    path, u = trunk_path(1200)
    t = C.sec(frames)
    k = np.clip((t - C.T_PKT) / (C.T_HIT - C.T_PKT), 0, 1)
    s0, s1 = np.interp(-27.0, path[:, 1], u), u[-1]
    s = s0 + (s1 - s0) * (0.86 * k + 0.14 * k * k)
    p = np.column_stack([np.interp(s, u, path[:, i]) for i in range(3)])
    p[:, 2] += 0.055
    up = smooth(t, C.T_HIT, C.T_BOOT - 0.10) ** 1.4
    p[:, 1] = np.where(t > C.T_HIT, -1.55 + 1.25 * smooth(t, C.T_HIT, C.T_HIT + 0.22), p[:, 1])
    p[:, 2] = np.where(t > C.T_HIT, p[:, 2] + (CORE_Z - p[:, 2]) * up, p[:, 2])
    return p, s


def packet(coll, m):
    fr = np.arange(1, C.LAST + 1)
    pos, s = packet_track(fr)
    t = C.sec(fr)
    mb = MB()
    r = 0.030
    mb.boxes([[0, 0, 0]], [[r, r, r]], 0, ch=0.004, bottom=True)
    e = r * 1.75
    cs = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    A, Bq = [], []
    for i, a in enumerate(cs):
        for b in cs[i + 1:]:
            if sum(p != q for p, q in zip(a, b)) == 1:
                A.append(np.array(a) * e / 2 * 1.3)
                Bq.append(np.array(b) * e / 2 * 1.3)
    mb.beams(A, Bq, 0.0042, 0)
    ob = obj('job', mb, [m['job']], coll)
    bake(ob, 'location', fr, pos)
    bake(ob, 'rotation_euler', fr, np.column_stack([t * 2.1, t * 1.3, t * 2.9]))
    hide = (t < C.T_PKT - 0.05) | (t > C.T_BOOT)
    bake(ob, 'scale', fr, np.repeat(np.where(hide, 1e-4, 1.0)[:, None], 3, 1))
    ld = bpy.data.lights.new('job_light', 'POINT')
    ld.color = (0.45, 0.80, 1.0)
    ld.shadow_soft_size = 0.05
    lo = bpy.data.objects.new('job_light', ld)
    coll.objects.link(lo)
    bake(lo, 'location', fr, pos + [0, 0, 0.12])
    bake(ld, 'energy', fr, np.where(hide, 0.0, 26.0))
    # light of the core
    ld = bpy.data.lights.new('core_light', 'POINT')
    ld.color = (0.40, 0.78, 1.0)
    ld.shadow_soft_size = 0.16
    lo = bpy.data.objects.new('core_light', ld)
    coll.objects.link(lo)
    lo.location = (0, 0, CORE_Z)
    en = 3.0 + 60 * smooth(t, C.T_HIT + 0.2, C.T_BOOT) ** 2 + 900 * np.exp(-((t - C.T_BOOT - 0.06) / 0.20) ** 2)
    en += 330 * smooth(t, C.T_BOOT, C.T_BOOT + 0.7)
    bake(ld, 'energy', fr, en)


# --------------------------------------------------------------------------- everything

def build(parent, img, seed=C.SEED):
    m = {}
    m['fac_a'] = M.facade('fac_grid')
    m['fac_b'] = M.facade('fac_ribbon', U=0.030, V=0.0112, mu=0.03, mv=0.30, sleep=0.045, awake=0.66)
    m['fac_c'] = M.facade('fac_slot', U=0.0058, V=0.0224, mu=0.20, mv=0.08, sleep=0.05, awake=0.55)
    m['frame'] = M.metal('frame', (0.105, 0.115, 0.130), 0.36)
    m['titan'] = M.metal('titanium', M.TITANIUM, 0.28)
    m['copper'] = M.metal('copper', M.COPPER, 0.26)
    m['gold'] = M.metal('gold', M.GOLD, 0.22)
    m['graphite'] = M.plain('graphite', M.GRAPHITE, 0.42, metallic=0.4)
    m['roof'] = M.roof('roof', img)
    m['memroof'] = M.plain('memroof', (0.022, 0.024, 0.030), 0.30, metallic=0.5)
    m['memfloor'] = M.glow('memfloor', (1.0, 0.42, 0.10), 0.05, boot=(0.4, 2.6))
    m['strip'] = M.glow('strip', (0.20, 0.72, 1.0), 1.0, boot=(0.10, 7.0))
    m['beacon'] = M.beacon('beacon')
    m['strata'] = M.strata('strata')
    m['bus'] = M.bus('bus')
    m['street'] = M.street('street')
    m['hw1'] = M.highway('hw1', lanes=4, speed=2.3, spacing=1.2, gain=17.0)
    m['hw2'] = M.highway('hw2', lanes=4, speed=2.9, spacing=1.5, hue=(0.10, 0.62, 1.0), gain=17.0)
    m['hw3'] = M.highway('hw3', lanes=4, speed=3.4, spacing=1.7, hue=(0.50, 0.86, 1.0), sleep=0.5, gain=15.0)
    m['trunk'] = M.trunk('trunk')
    m['rail'] = M.rail('rail')
    m['arcs'] = M.arcs('arcs')
    m['lamp'] = M.glow('lamp', (1.0, 0.60, 0.26), 9.0)
    m['spire'] = M.spire('spire_light')
    m['core'] = M.spire('spire_core_light', core=True, height=CORE_Z, radius=0.092 * SP * 1.15)
    m['craft'] = M.craft('craft')
    m['tail'] = M.glow('tail', (1.0, 0.16, 0.04), 5.0)
    m['job'] = M.glow('job', (0.35, 0.80, 1.0), 26.0)

    c = collection('CITY', parent)
    slots = [m['fac_a'], m['fac_b'], m['fac_c'], m['frame'], m['roof'], m['titan'], m['copper'], m['strip'], m['beacon'], m['graphite']]
    protos, table = prototypes(slots, seed + 1)
    sites, rng = lay_out(seed)
    pts, pid, rot, scl = [], [], [], []
    tall = {}
    for x, y, w, d, kind in sites:
        env = float(envelope(x, y)) * rng.uniform(0.62, 1.28)
        if kind == 'tower':
            env *= 1.0 + 0.55 * (rng.random() < 0.10)
        if kind == 'mega':
            env = float(envelope(x, y)) * 1.35 + 0.25
        if kind in ('slab', 'yard'):
            env = rng.uniform(0.1, 0.36)
        opts = table[kind]
        hs = np.array([o[0] for o in opts])
        near = np.argsort(np.abs(hs - env))[:3]
        h, k = opts[int(rng.choice(near))]
        sz = np.clip(env / h, 0.86, 1.16)
        r = 0.0
        if kind == 'bar' and w > d:
            r = math.pi / 2
        r += rng.integers(4) * math.pi / 2 if w == d else rng.integers(2) * math.pi
        pts.append((x, y, 0.0))
        pid.append(k)
        rot.append((0, 0, r))
        scl.append((1, 1, sz))
        tall[(round(x / P * 2), round(y / P * 2))] = h * sz
    # bridges across the streets between tall neighbours
    keys = list(tall)
    kb = table['bridge'][0][1]
    nb = 0
    for q in rng.permutation(len(keys)):
        a = keys[q]
        for dx, dy in ((2, 0), (0, 2)):
            b = (a[0] + dx, a[1] + dy)
            if b in tall and min(tall[a], tall[b]) > 0.55 and rng.random() < 0.30:
                z = rng.uniform(0.25, 0.85) * min(tall[a], tall[b])
                pts.append(((a[0] + dx / 2) * P / 2, (a[1] + dy / 2) * P / 2, z))
                pid.append(kb)
                rot.append((0, 0, math.pi / 2 if dy else 0.0))
                scl.append((1, 1, 1))
                nb += 1
    scatter('buildings', c, protos, pts, pid, rot, scl)
    g = MB()
    g.push([[-16.1, -9.1, 0], [16.1, -9.1, 0], [16.1, 9.1, 0], [-16.1, 9.1, 0]], [[0, 1, 2, 3]], 0)
    obj('ground', g, [m['street']], c)
    roads(c, m)
    trunk(c, m)
    clock_tree(c, m)
    spire(c, m)
    edge(c, m)
    memory(c, m, seed + 2)
    couriers(c, m, seed + 3)
    packet(c, m)
    print(f'city: {len(sites)} buildings, {nb} bridges, {len(protos.objects)} prototypes, '
          f'{sum(len(o.data.polygons) for o in protos.objects)} prototype faces')
    return m
