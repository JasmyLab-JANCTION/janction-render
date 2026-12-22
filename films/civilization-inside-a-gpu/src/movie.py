# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Graded film as video parts, without a folder full of pictures in between. Runs on Blender's own Python.

  bpy_python.sh movie.py exr_dir[,exr_dir2..] out_dir first last [part/parts] [png]      -> part_<first>_<last>.mov (ProRes 422 HQ, 10 bit, BT.709)

Every part covers one unbroken run of frames, so that parts can run side by side and be joined without encoding again.
'png' additionally keeps every graded frame as a 16 bit PNG. Frames that are already PNG (titles) go in with titles=folder.
look=exposure,glow,flare uses one constant grade without the fade at the start.
"""
import os
import sys
import time

import numpy as np

import grade as G
import imgio
from prores import writer

def main():
    a = [q for q in sys.argv[1:] if '=' not in q and q != 'png']
    opt = dict(q.split('=', 1) for q in sys.argv[1:] if '=' in q)
    src, dst, first, last = a[0].split(','), a[1], int(a[2]), int(a[3])
    part, parts = (int(q) for q in (a[4] if len(a) > 4 else '0/1').split('/'))
    keep = 'png' in sys.argv
    look = tuple(float(q) for q in opt['look'].split(',')) if 'look' in opt else None
    os.makedirs(dst, exist_ok=True)
    fs = {}
    for d in src:
        fs.update(G.frames_of(d))
    if 'titles' in opt:
        for f in range(first, last + 1):
            p = os.path.join(opt['titles'], f'g{f:04d}.png')
            if os.path.exists(p):
                fs[f] = p
    miss = [f for f in range(first, last + 1) if f not in fs]
    if miss:
        sys.exit(f'missing frames: {miss[:12]}{"..." if len(miss) > 12 else ""}')
    cut = np.linspace(first, last + 1, parts + 1).round().astype(int)
    lo, hi = int(cut[part]), int(cut[part + 1]) - 1
    out, t0, pipe = os.path.join(dst, f'part_{lo:04d}_{hi:04d}.mov'), time.time(), None
    for f in range(lo, hi + 1):
        x = imgio.read(fs[f])
        y = x if fs[f].endswith('.png') else G.grade(x, f, look=look, fades=look is None)
        if keep:
            imgio.write(os.path.join(dst, f'g{f:04d}.png'), y, 16)
        if pipe is None:
            pipe = writer(out, y.shape[1], y.shape[0])
        pipe.stdin.write((np.clip(y, 0, 1) * 65535 + 0.5).astype('<u2').tobytes())
    pipe.stdin.close()
    if pipe.wait():
        sys.exit('ffmpeg failed')
    print(f'{os.path.basename(out)}: {hi - lo + 1} frames, {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
