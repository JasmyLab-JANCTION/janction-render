# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""End titles on black. The letters are not faded in: they are sampled, like a render that converges.

  python title.py out_dir [width]      writes g0649.png .. g0714.png, 16 bit
"""
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import config as C

FONT = os.environ.get('FILM_FONT', 'C:/Windows/Fonts/bahnschrift.ttf')
L1 = [('What if every GPU contained a civilization?', 1.0)]
L2 = [('Rendered with ', 0.52), ('JANCTION Render.', 0.96)]
T1, T2 = 27.18, 28.18                                   # seconds; the sound has the same two notes
SS = 2


def line(parts, size, track, weight, W, H, cy):
    """Coverage picture (0..1) of one centred line with letter spacing, drawn twice as large and reduced."""
    f = ImageFont.truetype(FONT, int(round(size * SS)))
    try:
        f.set_variation_by_name(weight)
    except (OSError, ValueError):                       # a font with one weight only
        pass
    txt = ''.join(p for p, _ in parts)
    lev = np.concatenate([np.full(len(p), v) for p, v in parts])
    x, xs = 0.0, []
    for i, c in enumerate(txt):
        xs.append(x)
        pair = f.getlength(txt[i:i + 2]) - f.getlength(txt[i + 1:i + 2]) if i + 1 < len(txt) else f.getlength(c)
        x += pair + track * size * SS
    x -= track * size * SS
    im = Image.new('F', (W * SS, H * SS), 0.0)
    x0 = (W * SS - x) / 2
    for c, q, v in zip(txt, xs, lev):
        g = Image.new('L', (int(size * SS * 1.6), int(size * SS * 1.8)), 0)
        fx = x0 + q
        ix = int(np.floor(fx))
        ImageDraw.Draw(g).text((size * SS * 0.2 + fx - ix, size * SS * 1.3), c, font=f, fill=255, anchor='ls')
        a = np.asarray(g, np.float32) / 255 * v
        px, py = ix - int(size * SS * 0.2), int(cy * SS + size * SS * 0.36) - int(size * SS * 1.3)
        old = np.asarray(im.crop((px, py, px + g.width, py + g.height)), np.float32)
        im.paste(Image.fromarray(np.maximum(old, a)), (px, py))
    return cv2.resize(np.asarray(im, np.float32), (W, H), interpolation=cv2.INTER_AREA)


def converge(I, n, hits, rng, q=0.16):
    """n more samples per pixel; a pixel of the letter is hit with probability q. Returns the running average."""
    hits += rng.binomial(n, np.clip(I * q, 0, 1)).astype(np.float32)
    return hits


def main(dst, W=3840):
    H = W * 9 // 16
    k = W / 3840
    os.makedirs(dst, exist_ok=True)
    a = line(L1, 112 * k, 0.012, 'Light', W, H, 1016 * k)
    b = line(L2, 60 * k, 0.050, 'SemiLight', W, H, 1180 * k)
    h = [np.zeros((H, W), np.float32) for _ in range(2)]
    cnt = [0, 0]
    # samples that arrive on every frame after the start: few at first, so that the noise can be seen, then many
    plan = np.array([1, 1, 2, 2, 3, 4, 6, 8, 12, 18, 28, 44, 70, 110, 180, 300, 500, 900])
    tint = np.array([[0.955, 0.985, 1.0], [0.90, 0.965, 1.0]], np.float32)
    for f in range(C.LAST + 1, C.END + 1):
        t = float(C.sec(f))
        out = np.zeros((H, W, 3), np.float32)
        for j, (I, t0) in enumerate(((a, T1), (b, T2))):
            i = f - int(round(t0 * C.FPS)) - 1
            if i < 0:
                continue
            rng = np.random.default_rng(C.SEED + 100000 * (j + 1) + i)
            if i < len(plan):
                converge(I, int(plan[i]), h[j], rng)
                cnt[j] += int(plan[i])
                est = h[j] / (cnt[j] * 0.16)
                m = np.clip((i - 9) / (len(plan) - 9), 0, 1)
                y = np.clip(est, 0, 2.2) * (1 - m) + I * m
                y *= min(1.0, 0.30 + 0.14 * i)
            else:
                y = I
            out += y[..., None] * tint[j]
        if out.max() > 0:
            # the light of the letters spreads a little, as in the film
            s = cv2.resize(out, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
            g = cv2.GaussianBlur(s, (0, 0), 5 * k) * 0.10 + cv2.GaussianBlur(s, (0, 0), 26 * k) * 0.10
            out += cv2.resize(g, (W, H), interpolation=cv2.INTER_LINEAR) * np.array([0.6, 0.9, 1.15], np.float32)
        out *= 1.0 - float(C.smooth(f, C.END - 6, C.END))
        rng = np.random.default_rng(C.SEED * 1000 + f)
        out += (rng.standard_normal((H, W, 1), np.float32) * 0.0016) + rng.uniform(-0.5, 0.5, (H, W, 1)).astype(np.float32) / 1023
        cv2.imwrite(os.path.join(dst, f'g{f:04d}.png'), (np.clip(out[..., ::-1], 0, 1) * 65535 + 0.5).astype(np.uint16), [cv2.IMWRITE_PNG_COMPRESSION, 2])
    print('titles', C.LAST + 1, '-', C.END, W, 'x', H)


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3840)
