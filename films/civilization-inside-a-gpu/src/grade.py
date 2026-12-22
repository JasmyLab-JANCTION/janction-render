# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Finishing: linear EXR frames in, graded frames out. Runs on Blender's own Python (OpenImageIO, OpenColorIO).

  bpy_python.sh grade.py exr_dir out_dir first last [step] [scale] [part/parts]

Order of work, all on scene-linear light until the view transform:
  glow (six octaves, only from light that is really bright), thin horizontal flare, vignette, shot grade, AgX, grain, 16 bit PNG.
"""
import glob
import json
import math
import os
import re
import sys

import numpy as np

import imgio
import PyOpenColorIO as ocio

import config as C

LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)
_proc = None
_gate = None
SHAFTS = 5.0                     # strength of the light in the air of the hall


def view(a, display='sRGB', name='AgX', look='AgX - Medium High Contrast'):
    """The scene's own view transform (AgX with its look), applied to the finished linear picture; same steps as in Blender."""
    global _proc
    if _proc is None:
        cfg = ocio.Config.CreateFromFile(os.path.join(imgio.BLENDER, '5.2', 'datafiles', 'colormanagement', 'config.ocio'))
        src = ocio.ROLE_SCENE_LINEAR
        out = cfg.getLook(look).getProcessSpace()
        g = ocio.GroupTransform()
        g.appendTransform(ocio.LookTransform(src=src, dst=out, looks=look))
        g.appendTransform(ocio.DisplayViewTransform(src=out, display=display, view=name, looksBypass=True))
        _proc = cfg.getProcessor(g).getDefaultCPUProcessor()
    b = np.ascontiguousarray(a, np.float32).copy()
    _proc.applyRGB(b)
    return b


def soft_threshold(a, lo, hi):
    """Only light above lo takes part, with a smooth start; very hot pixels are held back so that they do not flicker."""
    L = (a @ LUM)[..., None]
    k = np.clip((L - lo) / (hi - lo), 0, 1)
    k = k * k * (3 - 2 * k)
    m = a * k
    M = m.max(-1, keepdims=True)
    return m * (np.minimum(M, 24.0) / np.maximum(M, 1e-4))


def octaves(a, n=6):
    """Gaussian pyramid, small to large."""
    out, cur = [], a
    for _ in range(n):
        h, w = cur.shape[:2]
        cur = imgio.resize(cur, max(2, (w + 1) // 2), max(2, (h + 1) // 2), 'triangle')
        out.append(cur)
    return out


def glow(a, weights=(0.30, 0.24, 0.18, 0.13, 0.09, 0.06)):
    lv = octaves(a, len(weights))
    acc = lv[-1] * weights[-1]
    for i in range(len(lv) - 2, -1, -1):
        h, w = lv[i].shape[:2]
        acc = imgio.resize(acc, w, h, 'bspline') + lv[i] * weights[i]
    return imgio.resize(acc, a.shape[1], a.shape[0], 'bspline')


def flare(a, lo=7.0):
    """Thin horizontal streak from the few brightest sources, as an anamorphic lens would draw it."""
    h, w = a.shape[:2]
    m = a if lo is None else soft_threshold(a, lo, lo * 2.5)
    s = imgio.resize(m, w // 8, h // 4, 'box')
    acc = 0
    for sg, k in ((4.0, 0.45), (14.0, 0.35), (44.0, 0.20)):
        acc = acc + imgio.gauss1(s, sg * w / 3840, 1) * k
    acc = imgio.gauss1(acc, 0.7, 0) * np.array([0.35, 0.75, 1.25], np.float32)
    return imgio.resize(acc, w, h, 'bspline')


def gate_of(f):
    """Where the big fan at the end of the hall stands in the picture: centre x, y and radius (x and radius as shares of the width, y of the height)."""
    global _gate
    if _gate is None:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'gate_screen.json')
        _gate = {int(k): v for k, v in json.load(open(p, encoding='utf-8')).items()} if os.path.exists(p) else {}
    return _gate.get(int(f))


def shafts(a, cx, cy, R, p=1.55, z=1.0125, n=8, W=960):
    """Light that falls through the turning blades into the air of the hall: what shines through the openings of the fan is drawn
    out along the lines that run from its lamp towards us, weaker with the distance. The blades turn, so the shafts turn."""
    h, w = a.shape[:2]
    H = round(W * h / w)
    s = imgio.resize(a, W, H, 'box')
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = (xx + 0.5) / W - cx, ((yy + 0.5) / H - cy) * h / w
    r = np.hypot(dx, dy) / R
    m = lambda q: np.clip(q, 0, 1) ** 2 * (3 - 2 * np.clip(q, 0, 1))
    # the openings between the blades shape the shafts, the open eye only adds a soft cone; not the ring of light round them
    k = m((0.95 - r) / 0.06) * (0.10 + 1.9 * m((r - 0.66) / 0.14))
    L = (s @ LUM)[..., None]                                         # openings against blades; hot spots do not draw a shaft of their own
    s = s * (0.62 * (1 - np.exp(-np.maximum(L - 0.10, 0) / 0.62)) / np.maximum(L, 1e-4)) * k[..., None]
    x0, y0, d = cx * W - 0.5, cy * H - 0.5, z ** -p
    for i in range(n):                                               # doubling: 2^n steps outwards in n passes
        q = z ** (2 ** i)
        X, Y = x0 + (xx - x0) / q, y0 + (yy - y0) / q
        i0, j0 = np.floor(X).astype(np.int32), np.floor(Y).astype(np.int32)
        u, v = (X - i0)[..., None], (Y - j0)[..., None]
        i0, j0, i1, j1 = np.clip(i0, 0, W - 1), np.clip(j0, 0, H - 1), np.clip(i0 + 1, 0, W - 1), np.clip(j0 + 1, 0, H - 1)
        t = (s[j0, i0] * (1 - u) + s[j0, i1] * u) * (1 - v) + (s[j1, i0] * (1 - u) + s[j1, i1] * u) * v
        s = s + t * np.float32(d ** (2 ** i))
    s = s * ((1 - d) * (0.22 + 0.78 * m((r - 0.80) / 0.55)))[..., None].astype(np.float32)      # the fan itself stays clear
    return imgio.resize(s.astype(np.float32), w, h, 'bspline')


def curve(t, keys):
    ts, vs = zip(*keys)
    return float(np.interp(t, ts, vs))


def look_of(f):
    """Small moves of exposure, glow and contrast along the film. Values change slowly inside a shot."""
    t = float(C.sec(f))
    ev = curve(t, [(0, 0.10), (2.0, 0.05), (4.0, 0.25), (5.2, 0.30), (7.2, 0.18), (9.2, 0.18), (9.25, 0.30), (10.7, 0.30), (10.75, 0.12), (12.2, 0.0),
                   (12.25, 0.10), (14.7, 0.05), (16.5, 0.0), (18.5, 0.0), (20.2, 0.0), (22.7, 0.05), (24.0, 0.15), (27.0, 0.05)])
    gl = curve(t, [(0, 0.10), (4, 0.10), (9.2, 0.12), (11.7, 0.15), (12.2, 0.16), (14.7, 0.13), (17.0, 0.11), (19.5, 0.09), (21.5, 0.10), (23.5, 0.12), (27, 0.14)])
    fl = curve(t, [(0, 0.02), (9.2, 0.04), (11.6, 0.07), (12.6, 0.06), (15, 0.03), (17, 0.01), (22.5, 0.01), (24.0, 0.03), (27, 0.05)])
    return ev, gl, fl


def fade(f):
    """First frames come up from black."""
    return float(C.smooth(f, 0.0, 12.0)) if f < 12 else 1.0


def rows(h, n=64):
    return [slice(i, min(i + n, h)) for i in range(0, h, n)]


def grade(a, f, seed=C.SEED, grain=0.0075, look=None, fades=True, air=None):
    """One finished frame (0..1, ready for the display). look = (exposure, glow, flare) instead of the values of the film at frame f.
    air: with the shafts of light in the hall (needs the camera of the film at frame f; on for film frames).
    Everything that works on single pixels runs over short strips, which stay in the processor's cache."""
    h, w = a.shape[:2]
    ev, gl, fl = look or look_of(f)
    fd = fade(f) if fades else 1.0
    a = np.nan_to_num(np.maximum(a, 0.0), nan=0.0, posinf=60.0).astype(np.float32) * np.float32(2.0 ** ev)
    T = rows(h)
    m = np.empty_like(a)
    for r in T:
        m[r] = soft_threshold(a[r], 0.55, 1.9)
    g1 = glow(m) * np.float32(gl * 2.2)
    if fl:
        for r in T:
            m[r] = soft_threshold(a[r], 7.0, 17.5)
        g1 += flare(m, None) * np.float32(fl)
    q = gate_of(f) if (fades if air is None else air) else None
    if q and q[0] - q[2] < 1.0:
        g1 += shafts(a, *q[:3]) * np.float32(SHAFTS)
    # grain: soft, strongest in the mid tones, one pattern per frame, the same on every run
    rng = np.random.default_rng(seed * 1000 + f)
    n = rng.standard_normal((h, w), np.float32)
    n = (n + imgio.gauss1(imgio.gauss1(n[..., None], 0.8, 0), 0.8, 1)[..., 0] * 1.4) * 0.72
    dither = rng.uniform(-0.5, 0.5, (h, w, 1)).astype(np.float32) / 1023
    yy, xx = np.ogrid[0:h, 0:w]
    vx = (((xx - w / 2 + 0.5) / (w / 2)) ** 2 * 0.76).astype(np.float32)
    vy = (((yy - h / 2 + 0.5) / (h / 2)) ** 2 * 0.24).astype(np.float32)
    tint = np.array([-0.07, -0.005, 0.10], np.float32)
    lift = np.array([0.00010, 0.00022, 0.00050], np.float32) * np.float32(fd)
    out = np.empty_like(a)
    for r in T:
        # vignette: cos^4 of a gentle lens, stronger in the corners
        r2 = vx + vy[r]
        b = (a[r] + g1[r]) * (np.float32(fd) / (1.0 + 0.16 * r2 + 0.10 * r2 * r2))[..., None]
        # shadows lean to blue, highlights stay clean
        k = np.exp((b @ LUM)[..., None] * np.float32(-9.0))
        b = b * (1 + k * tint) + k * lift
        d = np.clip(view(b), 0, 1)
        q = d @ LUM
        amp = grain * (0.35 + 1.3 * np.sqrt(np.clip(q, 0, 1)) * (1 - 0.65 * q))
        out[r] = np.clip(d + (n[r] * amp)[..., None] + dither[r], 0, 1)
    return out


def frames_of(d):
    out = {}
    for p in glob.glob(os.path.join(d, '*.exr')):
        m = re.findall(r'(\d+)(?=\.exr$)', p)
        if m:
            out[int(m[0])] = p
    return out


def main():
    src, dst, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    st = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    sc = float(sys.argv[6]) if len(sys.argv) > 6 else 1.0
    part, parts = (int(q) for q in (sys.argv[7] if len(sys.argv) > 7 else '0/1').split('/'))
    os.makedirs(dst, exist_ok=True)
    fs = frames_of(src)
    todo = [f for f in range(a, b + 1, st) if f in fs]
    for f in todo[part::parts]:
        x = imgio.read(fs[f])
        if sc != 1.0:
            x = imgio.resize(x, int(x.shape[1] * sc), int(x.shape[0] * sc), 'box')
        imgio.write(os.path.join(dst, f'g{f:04d}.png'), grade(x, f), 16)
    print('graded', len(todo[part::parts]), 'of', len(todo))


if __name__ == '__main__':
    main()
