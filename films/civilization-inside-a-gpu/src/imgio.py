# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""EXR/PNG access, blur and resize through the image library that ships with Blender. Run with Blender's own python.exe."""
import os
import sys

import numpy as np

_B = os.path.normpath(os.path.join(os.path.dirname(sys.executable), '..', '..', '..'))
if os.path.isdir(os.path.join(_B, 'blender.shared')):
    os.add_dll_directory(os.path.join(_B, 'blender.shared'))
import OpenImageIO as oi

BLENDER = _B


def threads(n):
    oi.attribute('threads', n)


def read(p, channels=3):
    b = oi.ImageBuf(p)
    if b.has_error:
        raise IOError(b.geterror())
    a = np.asarray(b.get_pixels(oi.FLOAT), np.float32)
    if a.ndim == 2:
        a = a[..., None]
    return a[..., :channels] if channels else a


def write(p, a, bits=8, **attr):
    a = np.asarray(a, np.float32)
    h, w, c = a.shape
    ty = {8: 'uint8', 16: 'uint16', 'half': 'half'}[bits]
    sp = oi.ImageSpec(w, h, c, ty)
    for k, v in attr.items():
        sp.attribute(k, v)
    o = oi.ImageOutput.create(p)
    o.open(p, sp)
    if bits == 8:
        a = np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)
    elif bits == 16:
        a = np.clip(a * 65535 + 0.5, 0, 65535).astype(np.uint16)
    else:
        a = a.astype(np.float16)
    o.write_image(a)
    o.close()


def _buf(a):
    a = np.ascontiguousarray(a, np.float32)
    b = oi.ImageBuf(oi.ImageSpec(a.shape[1], a.shape[0], a.shape[2], 'float'))
    b.set_pixels(oi.ROI(), a)
    return b


def resize(a, w, h, filt='triangle'):
    d = oi.ImageBufAlgo.resize(_buf(a), filtername=filt, roi=oi.ROI(0, w, 0, h, 0, 1, 0, a.shape[2]))
    if d.has_error:
        raise ValueError(d.geterror())
    return np.asarray(d.get_pixels(oi.FLOAT), np.float32).reshape(h, w, a.shape[2])


def gauss1(a, s, axis):
    r = max(1, int(3 * s + 0.5))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2).astype(np.float32)
    k /= k.sum()
    p = [(0, 0)] * a.ndim
    p[axis] = (r, r)
    b = np.pad(a, p, mode='edge')
    n = a.shape[axis]
    out = np.zeros_like(a)
    for i, w in enumerate(k):
        out += w * (b[i:i + n] if axis == 0 else b[:, i:i + n])
    return out


def gauss(a, s):
    """Gaussian blur; wide ones are done on a smaller copy."""
    h, w = a.shape[:2]
    f = 1
    while s / f > 5 and min(h, w) / (f * 2) > 24:
        f *= 2
    if f > 1:
        q = resize(a, -(-w // f), -(-h // f))
        q = gauss1(gauss1(q, s / f, 0), s / f, 1)
        return resize(q, w, h, 'bspline' if f >= 4 else 'triangle')
    return gauss1(gauss1(a, s, 0), s, 1)
