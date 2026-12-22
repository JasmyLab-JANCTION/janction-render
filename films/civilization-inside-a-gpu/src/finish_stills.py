# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Finishes the still pictures.   bpy_python.sh finish_stills.py kind exr_dir out_dir [part/parts]      kind: stills, stills_hall, stills_key, stills_tall

The look is that of the film at the same moment, with less grain and without the fade from black. Writes NAME.png (8 bit, for print and web)
and NAME.jpg (for posts).
"""
import os
import sys

import imgio
import stills
from grade import frames_of, grade, look_of


def main(kind, src, dst, part='0/1'):
    p, n = (int(q) for q in part.split('/'))
    os.makedirs(dst, exist_ok=True)
    L, fs = stills.choose(kind), frames_of(src)
    if len(fs) != len(L):
        sys.exit(f'{kind}: {len(fs)} pictures in {src}, {len(L)} expected')
    for k in sorted(fs)[p::n]:
        q = L[k - 1]
        f = q['f'] if 'f' in q else round(q['T'] * 24 + 1)
        a = grade(imgio.read(fs[k]), f, grain=0.004, look=look_of(f), fades=False, air='f' in q)
        name = q['name'].replace('key_visual_tall', 'poster_tall_4K').replace('key_visual', 'key_visual_4K')
        if name == 'key_visual_4K_tall':
            name = 'poster_tall_4K'
        imgio.write(os.path.join(dst, name + '.png'), a, 8)
        imgio.write(os.path.join(dst, name + '.jpg'), a, 8, CompressionQuality=95, **{'jpeg:subsampling': '4:4:4'})
        print(name, a.shape, 'film frame', f)


main(*sys.argv[1:])
