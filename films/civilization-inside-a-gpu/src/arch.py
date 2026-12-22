# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Building prototypes. The forms come from chip parts: fins, gates, vias, metal decks, stacked dies.

Every prototype stands on z = 0 at the origin. Units: 0.011 = one floor.
"""
import math

import numpy as np

from kit import MB

FA, FB, FC, FR, RO, TI, CU, ST, BE, DK = range(10)      # material slots of every building
FLOOR = 0.0112


def ring_ribs(mb, x, y, w, d, z0, z1, nx, ny, dep, wid, m, skip=()):
    """Vertical ribs on the four sides of a box."""
    c, s = [], []
    h, zc = z1 - z0, (z0 + z1) / 2
    for k, sg in enumerate((-1, 1)):
        if nx > 1 and k not in skip:
            xs = x + np.linspace(-w / 2 + wid / 2, w / 2 - wid / 2, nx)
            c += [(q, y + sg * (d / 2 + dep / 2), zc) for q in xs]
            s += [(wid, dep, h)] * nx
        if ny > 1 and k + 2 not in skip:
            ys = y + np.linspace(-d / 2 + wid / 2, d / 2 - wid / 2, ny)
            c += [(x + sg * (w / 2 + dep / 2), q, zc) for q in ys]
            s += [(dep, wid, h)] * ny
    if c:
        mb.boxes(c, s, m)


def ledges(mb, x, y, w, d, zs, out, t, m):
    zs = np.asarray(zs, float)
    if len(zs):
        mb.boxes(np.column_stack([np.full(len(zs), x), np.full(len(zs), y), zs]), [[w + 2 * out, d + 2 * out, t]], m, bottom=True)


def roof(mb, x, y, w, d, z, rng, clutter=True, lip=0.005):
    """Flat roof with parapet and plant along its edge; the middle stays free for the pixel panels."""
    mb.boxes([[x, y, z + 0.001]], [[w, d, 0.004]], RO)
    t = 0.0028
    mb.boxes([[x, y - d / 2, z + lip / 2], [x, y + d / 2, z + lip / 2], [x - w / 2, y, z + lip / 2], [x + w / 2, y, z + lip / 2]],
             [[w + t, t, lip], [w + t, t, lip], [t, d + t, lip], [t, d + t, lip]], FR)
    if not clutter or min(w, d) < 0.05:
        return
    n = int(3 + 60 * w * d / 0.03 * 0.10)
    c, s, m = [], [], []
    for _ in range(min(n, 26)):
        a = rng.integers(4)
        bw, bd, bh = rng.uniform(0.006, 0.020), rng.uniform(0.006, 0.014), rng.uniform(0.004, 0.013)
        e = 0.5 - 0.10
        q = rng.uniform(-0.42, 0.42)
        px, py = [(q, -e), (q, e), (-e, q), (e, q)][a]
        c.append((x + px * w, y + py * d, z + 0.003 + bh / 2))
        s.append((bw, bd, bh))
        m.append(int(rng.choice([DK, FR, FR, TI])))
    mb.boxes(c, s, m, ch=0.0008)


def mast(mb, x, y, z, h, rng, w=0.006):
    mb.cyl(x, y, z, z + h * 0.42, w * 0.62, w * 0.5, 8, FR)
    mb.cyl(x, y, z + h * 0.42, z + h * 0.8, w * 0.36, w * 0.28, 6, TI)
    mb.cyl(x, y, z + h * 0.8, z + h, w * 0.18, w * 0.10, 5, TI)
    for k in (0.42, 0.6, 0.8):
        mb.cyl(x, y, z + h * k - 0.002, z + h * k + 0.002, w * 1.1, w * 1.1, 10, FR)
    mb.boxes([[x, y, z + h + 0.002]], [[0.0065, 0.0065, 0.0065]], BE, bottom=True)


def crown(mb, x, y, w, d, z, rng, kind):
    if kind == 0:                                   # comb of fins, like a gate array
        n = 7
        h = rng.uniform(0.035, 0.09)
        xs = np.linspace(-w / 2, w / 2, n)
        hh = h * (0.45 + 0.55 * np.abs(np.linspace(-1, 1, n)))
        mb.boxes(np.column_stack([x + xs, np.full(n, y - d / 2), z + hh / 2]), np.column_stack([np.full(n, .004), np.full(n, .010), hh]), TI)
        mb.boxes(np.column_stack([x + xs, np.full(n, y + d / 2), z + hh / 2]), np.column_stack([np.full(n, .004), np.full(n, .010), hh]), TI)
    elif kind == 1:                                 # open frame
        h = rng.uniform(0.04, 0.10)
        t = 0.006
        for sx in (-1, 1):
            for sy in (-1, 1):
                mb.box(x + sx * (w - t) / 2, y + sy * (d - t) / 2, z, t, t, h, FR)
        ledges(mb, x, y, w - 0.002, d - 0.002, [], 0, 0, FR)
        for sy in (-1, 1):
            mb.boxes([[x, y + sy * (d - t) / 2, z + h]], [[w, t, t]], FR, bottom=True)
            mb.boxes([[x + sy * (w - t) / 2, y, z + h]], [[t, d, t]], FR, bottom=True)
            mb.boxes([[x, y + sy * (d - t) / 2, z + h - 0.006]], [[w * 0.9, 0.002, 0.002]], ST, bottom=True)
    elif kind == 2:                                 # copper via cap
        r = min(w, d) * 0.30
        mb.cyl(x, y, z, z + 0.018, r, r, 20, CU)
        mb.cyl(x, y, z + 0.018, z + 0.022, r * 1.18, r * 1.18, 20, TI)
        mb.cyl(x, y, z + 0.022, z + 0.05, r * 0.62, r * 0.55, 20, CU)
    elif kind == 3:                                 # plant room
        mb.box(x, y, z, w * 0.55, d * 0.55, 0.030, FR, ch=0.002)
        n = 8
        ys = np.linspace(-d * 0.25, d * 0.25, n)
        mb.boxes(np.column_stack([np.full(n, x), y + ys, np.full(n, z + 0.036)]), [[w * 0.5, 0.003, 0.012]], TI)


# --------------------------------------------------------------------------- towers

def tower(w, d, h, rng, style):
    mb = MB()
    fac = [FA, FB, FC][rng.integers(3)] if style != 'twin' else FC
    big = min(w, d) > 0.3
    rw = 0.0042 if not big else 0.006
    # podium
    ph = min(0.10, h * 0.22) * rng.uniform(0.8, 1.2)
    mb.box(0, 0, 0, w, d, ph, fac)
    ring_ribs(mb, 0, 0, w, d, 0, ph, max(3, int(w / 0.034)), max(3, int(d / 0.034)), 0.003, 0.006, FR)
    ledges(mb, 0, 0, w, d, [0.013, ph], 0.0035, 0.0035, FR)
    mb.boxes([[0, 0, 0.0085]], [[w + 0.0015, d + 0.0015, 0.003]], ST, bottom=True)
    roof(mb, 0, 0, w, d, ph, rng, lip=0.004)
    if style == 'terrace':
        z, a, b = ph, w * 0.86, d * 0.86
        n = int(np.clip(round(h / 0.22), 2, 6))
        zs = ph + (h - ph) * np.cumsum(np.r_[0, rng.dirichlet(np.ones(n) * 5)])
        ox = oy = 0.0
        for i in range(n):
            z0, z1 = zs[i], zs[i + 1]
            mb.box(ox, oy, z0, a, b, z1 - z0, fac)
            nx, ny = max(3, int(a / (0.024 if not big else 0.040))), max(3, int(b / (0.024 if not big else 0.040)))
            ring_ribs(mb, ox, oy, a, b, z0, z1 + 0.004, nx, ny, 0.0042, rw, FR)
            k = max(3, int(rng.integers(5, 10))) * FLOOR
            ledges(mb, ox, oy, a, b, np.arange(z0 + k, z1 - k * 0.4, k), 0.0052, 0.0028, FR)
            ledges(mb, ox, oy, a, b, [z1], 0.0066, 0.0045, TI if i % 2 else FR)
            roof(mb, ox, oy, a, b, z1, rng)
            if i < n - 1:
                s1 = rng.uniform(0.80, 0.92)
                na, nb = a * s1, b * rng.uniform(0.80, 0.92)
                ox += rng.choice([-1, 0, 1]) * (a - na) / 2 * 0.9
                oy += rng.choice([-1, 0, 1]) * (b - nb) / 2 * 0.9
                a, b = na, nb
        crown(mb, ox, oy, a * 0.9, b * 0.9, h, rng, rng.integers(4))
        if h > 0.8:
            mast(mb, ox + a * 0.3, oy + b * 0.3, h, rng.uniform(0.12, 0.30) * min(1.4, h), rng)
    elif style == 'fin':                             # one shaft between long blades
        a, b = w * 0.66, d * 0.80
        mb.box(0, 0, ph, a, b, h - ph, fac)
        n = 4 if not big else 7
        for sg in (-1, 1):
            ys = np.linspace(-b / 2, b / 2, n)
            top = h + rng.uniform(-0.12, 0.10, n) * min(h, 1.0)
            dep = (w - a) / 2 + 0.004
            mb.boxes(np.column_stack([np.full(n, sg * (a / 2 + dep / 2)), ys, (ph + top) / 2]),
                     np.column_stack([np.full(n, dep), np.full(n, 0.0065 if not big else 0.012), top - ph]), FR)
            # light in the slots
            mb.boxes(np.column_stack([np.full(n - 1, sg * (a / 2 + 0.0012)), (ys[1:] + ys[:-1]) / 2, np.full(n - 1, ph + (h - ph) * 0.5)]),
                     [[0.0022, 0.0022, (h - ph) * 0.94]], ST)
        ring_ribs(mb, 0, 0, a, b, ph, h, max(3, int(a / 0.022)), 0, 0.0035, 0.004, FR)
        k = 8 * FLOOR
        ledges(mb, 0, 0, a, b, np.arange(ph + k, h, k), 0.0045, 0.003, FR)
        ledges(mb, 0, 0, a, b, [h], 0.005, 0.005, TI)
        roof(mb, 0, 0, a, b, h, rng)
        crown(mb, 0, 0, a * 0.8, b * 0.8, h, rng, rng.choice([1, 2, 3]))
    elif style == 'twin':                            # two slabs, a slot of light, bridges
        g = w * 0.16
        a = (w * 0.94 - g) / 2
        b = d * 0.90
        h2 = h * rng.uniform(0.72, 0.92)
        for sg, hh in ((-1, h), (1, h2)):
            x = sg * (g + a) / 2
            mb.box(x, 0, ph, a, b, hh - ph, fac)
            ring_ribs(mb, x, 0, a, b, ph, hh + 0.006, 3 if not big else 5, max(4, int(b / 0.022)), 0.0035, 0.0042, FR)
            k = int(rng.integers(6, 11)) * FLOOR
            ledges(mb, x, 0, a, b, np.arange(ph + k, hh, k), 0.0042, 0.003, FR)
            ledges(mb, x, 0, a, b, [hh], 0.0055, 0.005, TI)
            roof(mb, x, 0, a, b, hh, rng)
        zb = np.arange(ph + 0.09, h2 - 0.03, rng.uniform(0.12, 0.2))
        mb.boxes(np.column_stack([np.zeros(len(zb)), np.zeros(len(zb)), zb]), [[g + 0.004, b * 0.5, 0.010]], FR, bottom=True)
        mb.boxes(np.column_stack([np.zeros(len(zb)), np.full(len(zb), -b * 0.25), zb - 0.002]), [[g, 0.002, 0.003]], ST, bottom=True)
        mb.boxes([[0, 0, ph + (h2 - ph) * 0.48]], [[0.0022, 0.0022, (h2 - ph) * 0.92]], ST)
        if h > 0.9:
            mast(mb, -(g + a) / 2, b * 0.3, h, 0.22 * h, rng)
    elif style == 'via':                             # round core in a cage of four pillars
        r = min(w, d) * 0.36
        seg = 24 if not big else 40
        ox = w / 2 - r if w > d * 1.3 else 0
        oy = d / 2 - r if d > w * 1.3 else 0
        for q in ((-1, 1) if (ox or oy) else (0,)):
            hh = h if q <= 0 else h * 0.8
            X, Y = q * ox, q * oy
            mb.cyl(X, Y, ph, hh, r, r, seg, fac, mcap=RO, smooth=False)
            for zz in np.arange(ph + 0.06, hh, 0.11):
                mb.lathe(X, Y, [(r, zz - 0.004), (r + 0.007, zz - 0.002), (r + 0.007, zz + 0.002), (r, zz + 0.004)], seg, CU, smooth=False)
            for zz in np.arange(ph + 0.115, hh, 0.33):
                mb.lathe(X, Y, [(r, zz - 0.0012), (r + 0.003, zz), (r, zz + 0.0012)], seg, ST, smooth=False)
            t = 0.012 if not big else 0.024
            e = min(w, d) / 2 - t / 2
            for sx in (-1, 1):
                for sy in (-1, 1):
                    mb.box(X + sx * e, Y + sy * e, 0, t, t, hh + 0.02, FR, ch=0.002)
            for zz in np.arange(ph + 0.20, hh, 0.22):
                for sg in (-1, 1):
                    mb.boxes([[X, Y + sg * e, zz], [X + sg * e, Y, zz]], [[2 * e, 0.004, 0.005], [0.004, 2 * e, 0.005]], FR, bottom=True)
            mb.lathe(X, Y, [(r * 0.99, hh), (r * 1.10, hh + 0.004), (r * 1.10, hh + 0.012), (r * 0.94, hh + 0.012), (r * 0.94, hh + 0.001)], seg, TI, smooth=False)
        if h > 0.9 and not ox and not oy:
            mast(mb, 0, 0, h, 0.20 * h, rng, 0.009)
    elif style == 'brace':                           # glass shaft in a diagonal exoskeleton
        a, b = w * 0.80, d * 0.80
        mb.box(0, 0, ph, a, b, h - ph, fac)
        ea, eb = w * 0.93, d * 0.93
        n = max(2, int(round((h - ph) / (0.8 * max(a, b)))))
        zz = np.linspace(ph, h, n + 1)
        A, Bq = [], []
        for i in range(n):
            z0, z1 = zz[i], zz[i + 1]
            for sg in (-1, 1):
                fl = 1 if (i + (sg > 0)) % 2 else -1
                A += [(-ea / 2 * fl, sg * eb / 2, z0), (sg * ea / 2, -eb / 2 * fl, z0)]
                Bq += [(ea / 2 * fl, sg * eb / 2, z1), (sg * ea / 2, eb / 2 * fl, z1)]
        for sx in (-1, 1):
            for sy in (-1, 1):
                A.append((sx * ea / 2, sy * eb / 2, ph))
                Bq.append((sx * ea / 2, sy * eb / 2, h + 0.015))
        mb.beams(A, Bq, 0.0062 if not big else 0.012, TI if rng.random() < 0.5 else FR)
        for z in zz:
            for sg in (-1, 1):
                mb.boxes([[0, sg * eb / 2, z], [sg * ea / 2, 0, z]], [[ea, 0.005, 0.006], [0.005, eb, 0.006]], FR, bottom=True)
        ledges(mb, 0, 0, a, b, zz[1:], 0.008, 0.004, FR)
        k = 7 * FLOOR
        ledges(mb, 0, 0, a, b, np.arange(ph + k, h, k), 0.0035, 0.0025, FR)
        roof(mb, 0, 0, a, b, h, rng)
        crown(mb, 0, 0, a * 0.8, b * 0.8, h, rng, rng.choice([0, 2, 3]))
    return mb


def slab(w, d, h, rng):
    """Cache hall: a low deck carrying rows of cooling fins with light between them."""
    mb = MB()
    mb.box(0, 0, 0, w, d, h * 0.55, FB)
    ring_ribs(mb, 0, 0, w, d, 0, h * 0.55, int(w / 0.03), int(d / 0.03), 0.004, 0.006, FR)
    ledges(mb, 0, 0, w, d, [0.012, h * 0.30, h * 0.55], 0.005, 0.004, FR)
    mb.boxes([[0, 0, h * 0.55 + 0.003]], [[w, d, 0.004]], DK)
    n = max(3, int(d / 0.10))
    ys = np.linspace(-d / 2 + 0.05, d / 2 - 0.05, n)
    bw = (ys[1] - ys[0]) * 0.70
    z0 = h * 0.55
    for i, y in enumerate(ys):
        mb.box(0, y, z0, w * 0.90, bw, h * 0.40, FC, ch=0.0)
        ring_ribs(mb, 0, y, w * 0.90, bw, z0, h * 0.95, int(w / 0.022), 0, 0.003, 0.004, FR)
        roof(mb, 0, y, w * 0.90, bw, h * 0.95, rng, clutter=False)
        if i:
            mb.boxes([[0, (ys[i] + ys[i - 1]) / 2, z0 + 0.008]], [[w * 0.86, 0.003, 0.004]], ST, bottom=True)
    return mb


def mega(w, h, rng):
    """Four towers around a shaft of light, tied by decks; the scheduler of one cluster."""
    mb = MB()
    ph = 0.13
    mb.box(0, 0, 0, w, w, ph, FA)
    ring_ribs(mb, 0, 0, w, w, 0, ph, 15, 15, 0.005, 0.009, FR)
    ledges(mb, 0, 0, w, w, [0.013, 0.07, ph], 0.006, 0.005, FR)
    mb.boxes([[0, 0, 0.0085]], [[w + 0.002, w + 0.002, 0.0035]], ST, bottom=True)
    roof(mb, 0, 0, w, w, ph, rng)
    a = w * 0.36
    e = (w * 0.93 - a) / 2
    hs = h * np.array([1.0, 0.86, 0.93, 0.76])[rng.permutation(4)]
    for k, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        x, y, z, aa = sx * e, sy * e, ph, a
        n = 4
        zs = np.linspace(ph, hs[k], n + 1)
        for i in range(n):
            mb.box(x, y, zs[i], aa, aa, zs[i + 1] - zs[i], FC if i % 2 else FA)
            ring_ribs(mb, x, y, aa, aa, zs[i], zs[i + 1] + 0.006, 8, 8, 0.005, 0.0058, FR)
            kf = 7 * FLOOR
            ledges(mb, x, y, aa, aa, np.arange(zs[i] + kf, zs[i + 1] - 0.02, kf), 0.0062, 0.003, FR)
            ledges(mb, x, y, aa, aa, [zs[i + 1]], 0.0085, 0.006, TI)
            roof(mb, x, y, aa, aa, zs[i + 1], rng)
            na = aa * 0.93
            x += sx * (aa - na) / 2 * -0.6
            y += sy * (aa - na) / 2 * -0.6
            aa = na
        crown(mb, x, y, aa * 0.86, aa * 0.86, hs[k], rng, [1, 0, 2, 1][k])
        if hs[k] > h * 0.9:
            mast(mb, x, y, hs[k] + 0.03, 0.30 * h ** 0.7, rng, 0.012)
    # light shaft and decks
    r = w * 0.085
    top = hs.min() * 0.97
    mb.cyl(0, 0, ph, top, r * 0.42, r * 0.42, 16, ST)
    for q in range(8):
        t = q / 8 * 2 * math.pi
        mb.box(math.cos(t) * r, math.sin(t) * r, ph, 0.006, 0.006, top - ph + 0.03, CU, rz=t)
    for z in np.arange(ph + 0.24, top, 0.30):
        mb.lathe(0, 0, [(r * 1.15, z), (w * 0.44, z), (w * 0.44, z + 0.012), (r * 1.15, z + 0.012)], 8, FR, smooth=False, closed=True)
        mb.lathe(0, 0, [(w * 0.4405, z + 0.004), (w * 0.4425, z + 0.006), (w * 0.4405, z + 0.008)], 8, ST, smooth=False)
    return mb


def plant(w, d, h, rng):
    """Edge works: columns, tanks and pipes that drive the pads."""
    mb = MB()
    mb.box(0, 0, 0, w, d, h * 0.25, DK, ch=0.003)
    ledges(mb, 0, 0, w, d, [h * 0.12], 0.003, 0.003, FR)
    n = int(rng.integers(2, 4))
    for i in range(n):
        x = (i - (n - 1) / 2) * w / n
        r = min(w / n, d) * 0.34
        hh = h * rng.uniform(0.6, 1.0)
        mb.cyl(x, d * 0.12, h * 0.25, hh, r, r, 20, FR, mcap=RO)
        for z in np.arange(h * 0.32, hh, 0.035):
            mb.lathe(x, d * 0.12, [(r, z - 0.002), (r + 0.004, z), (r, z + 0.002)], 20, TI, smooth=False)
        mb.lathe(x, d * 0.12, [(r + 0.001, hh * 0.8 - 0.002), (r + 0.004, hh * 0.8), (r + 0.001, hh * 0.8 + 0.002)], 20, ST, smooth=False)
        mb.tube([(x, -d * 0.45, 0.02), (x, -d * 0.45, h * 0.45), (x, -d * 0.40, h * 0.5), (x, 0, h * 0.5)], 0.006, 8, CU)
    mb.beams([(-w / 2, -d * 0.36, h * 0.6)], [(w / 2, -d * 0.36, h * 0.6)], 0.006, FR)
    return mb


def bridge(L):
    mb = MB()
    mb.boxes([[0, 0, 0]], [[L, 0.016, 0.010]], FB, bottom=True)
    mb.boxes([[0, 0, 0.0062]], [[L, 0.019, 0.003]], FR, bottom=True)
    mb.boxes([[0, 0, -0.0062]], [[L, 0.019, 0.003]], FR, bottom=True)
    mb.boxes([[0, -0.0098, -0.0055]], [[L, 0.0012, 0.0014]], ST, bottom=True)
    return mb


def vault(w, h, rng):
    """Memory stack: ten dies with light between them (slot ST = strata)."""
    mb = MB()
    n = 10
    p = h / n
    mb.box(0, 0, 0, w, w, p * 0.6, DK, ch=0.006)
    for i in range(n):
        z = p * 0.6 + i * p * 0.93
        mb.box(0, 0, z, w * 0.955, w * 0.955, p * 0.36, ST)
        a = w * (1.0 if i % 3 else 1.02)
        mb.box(0, 0, z + p * 0.30, a, a, p * 0.62, FR, ch=0.007)
        mb.boxes([[0, 0, z + p * 0.60]], [[a + 0.004, a + 0.004, p * 0.10]], TI if i % 3 == 0 else DK, bottom=True)
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.cyl(sx * w * 0.47, sy * w * 0.47, 0, h * 0.99, 0.030, 0.030, 14, CU)
    for q in np.linspace(-0.3, 0.3, 4):
        for sg in (-1, 1):
            mb.box(q * w, sg * w * 0.515, 0, 0.016, 0.016, h * 0.97, FR)
            mb.box(sg * w * 0.515, q * w, 0, 0.016, 0.016, h * 0.97, FR)
    zt = p * 0.6 + n * p * 0.93
    mb.box(0, 0, zt - 0.004, w * 0.92, w * 0.92, 0.012, RO)
    ys = np.linspace(-0.36, 0.36, 9) * w
    mb.boxes(np.column_stack([np.zeros(9), ys, np.full(9, zt + 0.020)]), [[w * 0.80, 0.010, 0.028]], TI)
    return mb
