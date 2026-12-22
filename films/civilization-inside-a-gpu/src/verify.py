# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Checks a folder of frames: every number once, right size, no black, broken, repeated or odd one out.

  bpy_python.sh verify.py frames_dir first last [parts]     (EXR or PNG; parts processes at the same time)
"""
import json
import os
import re
import subprocess
import sys

import numpy as np

import imgio


def files(d):
    out = {}
    for n in sorted(os.listdir(d)):
        m = re.match(r'.*?(\d+)\.(exr|png)$', n)
        if m:
            out.setdefault(int(m[1]), []).append(os.path.join(d, n))
    return out


def measure(p):
    a = imgio.read(p)
    bad = int((~np.isfinite(a)).sum())
    a = np.nan_to_num(a)
    L = a @ np.array([.2126, .7152, .0722], np.float32)
    s = imgio.resize(np.minimum(a, 4.0), 96, 54, 'box')
    # fireflies: single pixels far above everything around them
    h, w = L.shape
    c = L[1:-1, 1:-1]
    ring = np.maximum.reduce([L[:-2, 1:-1], L[2:, 1:-1], L[1:-1, :-2], L[1:-1, 2:]])
    fly = int(((c > 2.0) & (c > 6 * ring + 0.5)).sum())
    return dict(w=w, h=h, bad=bad, mean=float(L.mean()), max=float(L.max()), dark=float((L < 0.002).mean()), fly=fly, size=os.path.getsize(p)), s


def part(d, a, b, i, n):
    fs = files(d)
    out = {}
    for f in list(range(a, b + 1))[i::n]:
        if f in fs:
            m, s = measure(fs[f][0])
            m['thumb'] = [round(float(x), 4) for x in s.reshape(-1)]
            out[f] = m
    print('PART' + json.dumps(out))


def main():
    d, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    fs = files(d)
    miss = [f for f in range(a, b + 1) if f not in fs]
    twice = [f for f in fs if len(fs[f]) > 1]
    ps = [subprocess.Popen([sys.executable, os.path.abspath(__file__), 'part', d, str(a), str(b), str(i), str(n)], stdout=subprocess.PIPE, text=True) for i in range(n)]
    M = {}
    for p in ps:
        for line in p.communicate()[0].splitlines():
            if line.startswith('PART'):
                M.update({int(k): v for k, v in json.loads(line[4:]).items()})
    ks = sorted(M)
    T = {k: np.array(M[k].pop('thumb')) for k in ks}
    sizes = {(M[k]['w'], M[k]['h']) for k in ks}
    step = {k: float(np.abs(T[k] - T[k - 1]).mean()) for k in ks if k - 1 in T}
    black = [k for k in ks if M[k]['mean'] < 1e-4]
    same = [k for k, v in step.items() if v < 1e-6]
    # a frame that differs from both neighbours while the neighbours agree with each other
    odd = [k for k in ks if k - 1 in T and k + 1 in T and min(step[k], step[k + 1]) > 3 * float(np.abs(T[k + 1] - T[k - 1]).mean()) + 0.004]
    rep = dict(folder=d, wanted=b - a + 1, found=len(ks), missing=miss, twice=twice, sizes=[list(s) for s in sizes], nan=[k for k in ks if M[k]['bad']], black=black, repeated=same,
               odd_one_out=odd, fireflies={k: M[k]['fly'] for k in ks if M[k]['fly']}, brightest=max(M[k]['max'] for k in ks), megabytes=round(sum(M[k]['size'] for k in ks) / 1e6, 1))
    rep['ok'] = not (miss or twice or rep['nan'] or same or odd or len(sizes) != 1)
    print(json.dumps(rep, indent=1))
    json.dump(dict(rep, frames=M), open(os.path.join(d, 'verify.json'), 'w'), indent=1)


if __name__ == '__main__':
    part(sys.argv[2], *map(int, sys.argv[3:7])) if sys.argv[1] == 'part' else main()
