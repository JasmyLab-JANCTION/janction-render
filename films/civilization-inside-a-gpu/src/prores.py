# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Pipe into ffmpeg: 16 bit RGB in, ProRes 422 HQ (10 bit, BT.709) out."""
import os
import subprocess

FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')
# RGB full range to YUV limited range with the BT.709 matrix, with dithering; the display curve of the picture is left as it is
YUV = 'zscale=rangein=full:range=limited:matrixin=gbr:matrix=709:primariesin=709:primaries=709:transferin=709:transfer=709:dither=error_diffusion'
TAGS = ['-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv']


def writer(path, w, h, fps=24):
    cmd = [FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb48le', '-s', f'{w}x{h}', '-r', str(fps), '-i', '-',
           '-vf', 'format=gbrp16le,' + YUV + ',format=yuv422p10le', '-c:v', 'prores_ks', '-profile:v', '3', '-vendor', 'apl0', '-qscale:v', '8', '-r', str(fps), *TAGS, path]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)
