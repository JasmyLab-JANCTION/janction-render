# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Exposure of a finished video, every frame: how much is burnt out, how much is black without drawing.

  python exposure.py film.mp4-or-parts-folder out.json [cuts=127,175,...]
white = share of pixels with all three channels at 250 or more, black = share at 2 or less (8 bit, half size so that single stars do not count).
"""
import glob
import json
import os
import re
import subprocess
import sys

import numpy as np

W, H = 1920, 1080
FMT = f'scale={W}:{H}:flags=area+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24'


def main():
    a = [q for q in sys.argv[1:] if '=' not in q]
    opt = dict(q.split('=', 1) for q in sys.argv[1:] if '=' in q)
    src, out = a[0], a[1]
    cuts = [1] + [int(q) for q in opt['cuts'].split(',')] if 'cuts' in opt else [1]
    fs = sorted(glob.glob(src + '/part_*.mov'), key=lambda q: int(re.findall(r'part_(\d+)', q)[0])) if os.path.isdir(src) else [src]
    R = {}
    for q in fs:
        f = int(re.findall(r'part_(\d+)', q)[0]) if os.path.isdir(src) else 1
        P = subprocess.Popen(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', q, '-vf', FMT, '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
        while True:
            b = P.stdout.read(W * H * 3)
            if len(b) < W * H * 3:
                break
            x = np.frombuffer(b, np.uint8).reshape(-1, 3)
            R[f] = (float((x.min(1) >= 250).mean() * 100), float((x.max(1) <= 2).mean() * 100), float(x.mean()))
            f += 1
    k = np.array(sorted(R))
    v = np.array([R[i] for i in k])
    r2 = lambda q, n: round(float(q), n)
    rows = []
    for i, c in enumerate(cuts):
        e = (cuts[i + 1] - 1) if i + 1 < len(cuts) else int(k[-1])
        m = (k >= c) & (k <= e)
        if m.any():
            rows.append(dict(first=c, last=e, white_mean=r2(v[m, 0].mean(), 2), white_max=r2(v[m, 0].max(), 2), white_max_at=int(k[m][v[m, 0].argmax()]),
                             black_mean=r2(v[m, 1].mean(), 1), black_max=r2(v[m, 1].max(), 1), level_mean=r2(v[m, 2].mean(), 1)))
    json.dump(dict(source=src, frames=len(k), sections=rows, white=[round(q, 3) for q in v[:, 0]], black=[round(q, 2) for q in v[:, 1]], level=[round(q, 2) for q in v[:, 2]], first=int(k[0])),
              open(out, 'w', encoding='utf-8'))
    for r in rows:
        print(r)


main()
