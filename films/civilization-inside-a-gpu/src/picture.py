# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Turns rendered frames into the two pictures the scenes need.

  python picture.py roofs  <frame 546 as .exr>      -> assets/picture.npy  (480 x 270, what the roofs show)
  python picture.py citytop <top view .exr>         -> assets/citytop.npy  (the die for the other cards)
"""
import os
import sys

import numpy as np

import imgio

A = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets')


def main(kind, src):
    a = np.nan_to_num(np.maximum(imgio.read(src), 0))
    if kind == 'roofs':
        # lift the dark metal so that the card reads on 480 x 270 lamps, keep the hue
        L = (a @ np.array([.2126, .7152, .0722], np.float32))[..., None]
        T = 1.12 * (1 - np.exp(-L * 3.4)) ** 1.02
        c = a / np.maximum(L, 1e-4)
        c = np.clip(1 + (c - 1) * 1.55, 0, 4)
        b = c * T
        # local contrast on brightness only: done per colour it draws red edges beside the cyan rings
        M = (b @ np.array([.2126, .7152, .0722], np.float32))[..., None]
        b = b * np.clip(1 + 0.65 * (1 - imgio.gauss(M, a.shape[1] / 960 * 5) / np.maximum(M, 1e-3)), 0.15, 1.65)
        b = np.clip(b, 0, 3)
        b = imgio.resize(b, 480, 270, 'box')
        out = np.clip(b * np.array([0.80, 0.98, 1.18], np.float32), 0.0, 2.0)
    else:
        out = imgio.resize(a, 960, 960, 'box')
    os.makedirs(A, exist_ok=True)
    np.save(os.path.join(A, {'roofs': 'picture', 'citytop': 'citytop'}[kind] + '.npy'), out.astype(np.float32))
    print(kind, out.shape, 'mean %.4f max %.3f' % (out.mean(), out.max()))
    imgio.write(os.path.join(A, kind + '_view.png'), np.clip(out / (1 + out) * 1.6, 0, 1) ** (1 / 2.2))


main(*sys.argv[1:3])
