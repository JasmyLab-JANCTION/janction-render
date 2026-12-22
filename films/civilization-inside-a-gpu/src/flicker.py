# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Temporal stability of a finished video: moves every frame onto the next one (optical flow) and measures what is left.

  python flicker.py video-or-parts-folder out.json [first film frame] [cuts=127,175,...]
A steady picture leaves almost nothing. Boiling denoiser patches, popping lights or a brightness pump show up as spikes.
Reported per frame: res = median difference after the motion is taken out (0-255), p99 = the worst hundredth, pump = change of the whole brightness in percent.
"""
import glob
import json
import os
import re
import subprocess
import sys

import cv2
import numpy as np

W, H = 960, 540
FMT = f'scale={W}:{H}:flags=area+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv:out_range=pc,format=gray'


def frames(p):
    src = sorted(glob.glob(p + '/part_*.mov'), key=lambda q: int(re.findall(r'part_(\d+)', q)[0])) if os.path.isdir(p) else [p]
    for q in src:
        a = int(re.findall(r'part_(\d+)', q)[0]) if os.path.isdir(p) else 1
        P = subprocess.Popen(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', q, '-vf', FMT, '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
        while True:
            b = P.stdout.read(W * H)
            if len(b) < W * H:
                break
            yield a, np.frombuffer(b, np.uint8).reshape(H, W)
            a += 1


def main(p, out, *opt):
    cuts = [int(x) for o in opt if o.startswith('cuts=') for x in o[5:].split(',')]
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    prev, R = None, {}
    for f, g in frames(p):
        if prev is not None and prev[0] == f - 1 and f not in cuts:
            fl = dis.calc(g, prev[1], None)
            w = cv2.remap(prev[1], gx + fl[..., 0], gy + fl[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            d = np.abs(g.astype(np.float32) - w)[8:-8, 8:-8]
            m0, m1 = float(prev[1].mean()), float(g.mean())
            R[f] = dict(res=round(float(np.median(d)), 3), mean=round(float(d.mean()), 3), p99=round(float(np.percentile(d, 99)), 2), pump=round(100 * (m1 - m0) / max(m0, 1), 2), move=round(float(np.hypot(fl[..., 0], fl[..., 1]).mean()), 2))
        prev = (f, g)
    ks = sorted(R)
    v = np.array([R[k]['mean'] for k in ks])
    pump = np.array([R[k]['pump'] for k in ks])
    # a spike: more left over than twice the running median of the neighbourhood; a pump: brightness jumps up and straight down again
    med = np.array([np.median(v[max(0, i - 6):i + 7]) for i in range(len(v))])
    spikes = [ks[i] for i in range(len(v)) if v[i] > 2 * med[i] + 0.6]
    pumps = [ks[i] for i in range(len(v) - 1) if ks[i + 1] == ks[i] + 1 and pump[i] * pump[i + 1] < 0 and min(abs(pump[i]), abs(pump[i + 1])) > 1.5]
    rep = dict(source=p, frames=len(ks) + 1, left_over_median=round(float(np.median(v)), 3), left_over_max=[ks[int(v.argmax())], round(float(v.max()), 3)], spikes=spikes, brightness_pumps=pumps)
    print(json.dumps(rep, indent=1))
    json.dump(dict(rep, per_frame=R), open(out, 'w'), indent=0)


if __name__ == '__main__':
    main(*sys.argv[1:])
