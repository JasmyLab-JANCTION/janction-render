# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Last inspection of a finished video: really decodes every frame.   python probe.py file.mp4 frames width height fps [black]

black = where black frames are wanted, in seconds: '29.3' from there to the end, '27-27.2' only inside this window, several with commas.
"""
import json
import re
import subprocess
import sys


def run(*a):
    return subprocess.run(a, capture_output=True, text=True, encoding='utf-8', errors='replace')


def wanted_black(a, b, where):
    if a < 0.1:                                          # the first frame may fade in
        return True
    for q in str(where).split(',') if where else []:
        lo, _, hi = q.partition('-')
        if a >= float(lo) - 0.03 and (not hi or b <= float(hi) + 0.03):
            return True
    return False


def main(p, frames, w, h, fps, black=None):
    q = json.loads(run('ffprobe', '-v', 'error', '-count_frames', '-show_streams', '-show_format', '-of', 'json', p).stdout)
    v = next(s for s in q['streams'] if s['codec_type'] == 'video')
    a = next((s for s in q['streams'] if s['codec_type'] == 'audio'), None)
    n, d = (int(x) for x in v['r_frame_rate'].split('/'))
    flt = run('ffmpeg', '-hide_banner', '-nostats', '-i', p, '-vf', 'scale=480:-2,blackdetect=d=0.04:pic_th=0.995:pix_th=0.02,mpdecimate=hi=64:lo=64:frac=1,metadata=print:file=-', '-an', '-f', 'null', '-')
    blacks = re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', flt.stderr)
    errs = run('ffmpeg', '-v', 'error', '-i', p, '-f', 'null', '-').stderr.strip()
    out = dict(file=p.split('/')[-1], codec=v['codec_name'], profile=v.get('profile'), pixels=v['pix_fmt'], size=[v['width'], v['height']], fps=n / d, frames=int(v['nb_read_frames']),
               seconds=round(float(q['format']['duration']), 3), mbit_s=round(int(q['format']['bit_rate']) / 1e6, 1), megabytes=round(int(q['format']['size']) / 1e6, 1),
               colour=[v.get('color_primaries'), v.get('color_transfer'), v.get('color_space'), v.get('color_range')],
               sound=None if a is None else dict(codec=a['codec_name'], rate=int(a['sample_rate']), channels=a['channels'], seconds=round(float(a.get('duration', 0)), 3)),
               black=[[float(x), float(y)] for x, y in blacks], decode_errors=errs[:300])
    ok = dict(frames=out['frames'] == int(frames), size=out['size'] == [int(w), int(h)], fps=abs(out['fps'] - float(fps)) < 1e-6, decodes=not errs,
              duration=abs(out['seconds'] - int(frames) / float(fps)) < 0.05,
              black=all(wanted_black(float(x), float(y), black) for x, y in blacks))
    out['checks'], out['pass'] = ok, all(ok.values())
    print(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    main(*sys.argv[1:])
