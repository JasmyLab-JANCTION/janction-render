# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Shared numbers: world scale, timeline, fan motion. Plain Python so the compositor and the sound can use it too.

1 unit = 1 mm. The die (the city) is 32 x 18 units, its street level is z = 0, the fan side of the card is +z.
"""
import math

import numpy as np

FPS = 24
SEED = 20261222

# ---- die and city grid
DIE = (32.0, 18.0)
PITCH = 0.2
NX, NY = 160, 90

# ---- card
WELL_R = 28.5                       # inner radius of the radial fins at street level
FAN_Z, EYE_R, FAN_R, FAN_N = 40.5, 19.6, 45.0, 11
CARD = dict(x0=-152.0, x1=152.0, y0=-66.0, y1=66.0, zt=47.0, zb=-6.5)
FAN_X = 98.0                        # side fans

# ---- the picture the city computes: it is only right from this point in the eye of the fan
EYE_H = 21.6                        # camera height where the die fills a 16:9 frame at LENS_TOP
LENS_TOP = 24.3                     # mm on a 36 mm sensor: 32 units wide at EYE_H
DROSTE = 12.0                       # the picture shows the card 12 times wider than the die

# ---- key light that falls through the fan
KEY_POS = (118.0, 96.0, 330.0)
KEY_AIM = (1.6, 0.8, 0.0)            # the shaft of light stands on the core
BEAM = (3.6, 8.6)                   # radius where the shaft starts to fade, and where it ends
SKY_STRIP = 1.6                     # second softbox in the sky of the city (the key pictures leave it out)

# ---- shots: name -> (first frame, last frame)
SHOTS = {
    'S1': (1, 126),                 # object + dive into the eye of the fan
    'S3a': (127, 174),              # dormant city, glide over the boulevard
    'S3b': (175, 222),              # street level, look up at the fan
    'S4a': (223, 258),              # the job arrives over the golden arcs
    'S4b': (259, 294),              # the scheduler spire takes it
    'S5a': (295, 354),              # boot wave
    'S5b': (355, 396),              # flight through the computing city
    'S6': (397, 546),               # rise, the rooftops resolve, out through the eye of the fan
    'S7': (547, 648),               # wall of cards, data hall
}
LAST = 648
HALL_FROM = 501                     # from here on the frames come from hall.blend (the camera is inside the well, both scenes look the same)
END = 714


def sec(frame):
    return (np.asarray(frame, float) - 1.0) / FPS


def smooth(x, a=0.0, b=1.0):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---- events (seconds)
T_PKT = 9.30                        # the packet leaves the gate
T_HIT = 10.95                       # it reaches the foot of the spire
T_BOOT = 11.75                      # ignition
V_BOOT = 8.0                        # speed of the wave, units per second (Manhattan distance)
T_MEM = 12.6                        # memory districts start to fill
T_CONV0, T_CONV1 = 16.6, 19.9       # rooftops: first samples .. converged


def fan_rate(t):
    """Turns per second of the centre fan."""
    t = np.asarray(t, float)
    r = 0.42 * smooth(t, 0.2, 2.6)                 # wakes up in the first shot
    r = r + (0.055 - r) * smooth(t, 3.6, 5.2)      # seen from the city it is a slow sky
    r = r + (0.34 - r) * smooth(t, 11.6, 15.5)     # the machine answers the load
    r = r + (0.86 - r) * smooth(t, 18.6, 21.0)
    return r


_t = np.arange(0, 40, 1 / 240.0)
_a = np.concatenate([[0], np.cumsum(fan_rate(_t))[:-1] / 240.0]) * 2 * math.pi


def fan_angle(t):
    return np.interp(np.asarray(t, float), _t, _a)


def conv(t):
    """Share of rooftop pixels that carry a sample (1 = the picture is finished)."""
    x = np.clip((np.asarray(t, float) - T_CONV0) / (T_CONV1 - T_CONV0), 0, 1)
    return 0.05 + 0.95 * x ** 2.2


def key_level(t):
    """Relative level of the key light through the fan."""
    t = np.asarray(t, float)
    k = 0.62 - 0.36 * smooth(t, T_HIT - 0.1, T_BOOT - 0.05)      # the day dims while the job climbs the spire
    k = k * (1 - 0.92 * smooth(t, 16.8, 18.6))
    return k


def dim(t):
    """Level of windows, streets and roads: the city gives its power to the picture before it is finished."""
    return 1.0 - 0.80 * smooth(t, 17.9, 19.6)
