# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""The sound of the film, made from nothing but numbers: no samples, no libraries of sounds.

It reads the same timeline as the pictures (config.py). The blades of the fan swish when they pass overhead, one click for each tower runs
through the city in the same wave as the light, noise turns into a chord while the picture on the roofs converges, and every card on the wall of
the data hall is one relay.

  python sound.py ../audio
"""
import math
import os
import sys

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, istft, sosfiltfilt, sosfilt, stft

import config as C

SR = 48000
DUR = C.END / C.FPS
N = int(round(DUR * SR))
T = np.arange(N) / SR
TAU = 2 * math.pi


def db(x):
    return 10 ** (x / 20)


def note(n):
    """MIDI number to Hz."""
    return 440.0 * 2 ** ((n - 69) / 12)


def ramp(pts, t=T):
    """Straight lines between (time, value)."""
    a, b = zip(*pts)
    return np.interp(t, a, b)


def sm(a, b, t=T):
    return C.smooth(t, a, b)


def out():
    return np.zeros((N, 2), np.float64)


def lay(dst, x, t0, gain=1.0):
    """Adds a short sound at a time."""
    i = int(round(t0 * SR))
    x = np.asarray(x)
    if x.ndim == 1:
        x = np.column_stack([x, x])
    a, b = max(i, 0), min(i + len(x), N)
    if b > a:
        dst[a:b] += x[a - i:b - i] * gain


def pan(x, p):
    """Equal power, p = -1 .. 1; p may be an array."""
    a = (np.clip(p, -1, 1) + 1) * math.pi / 4
    return np.column_stack([x * np.cos(a), x * np.sin(a)]) * math.sqrt(2)


def paint(t0, t1, mask, seed, n=2048, width=1.0):
    """Noise with any spectrum that moves: mask(t, f) is its amplitude over time (s) and frequency (Hz)."""
    m = int((t1 - t0) * SR)
    rng = np.random.default_rng(seed)
    ch = []
    mid = rng.standard_normal(m)
    for _ in range(2):
        w = mid * (1 - width) + rng.standard_normal(m) * width
        f, tt, S = stft(w, SR, nperseg=n, noverlap=n * 3 // 4)
        S = S * mask(tt[None, :] + t0, f[:, None])
        y = istft(S, SR, nperseg=n, noverlap=n * 3 // 4)[1][:m]
        ch.append(np.pad(y, (0, m - len(y))))
    y = np.column_stack(ch)
    k = min(480, m // 4)
    y[:k] *= np.linspace(0, 1, k)[:, None]
    y[-k:] *= np.linspace(1, 0, k)[:, None]
    return y


def band(f, fc, octaves):
    """Bell on a log frequency axis."""
    return np.exp(-0.5 * (np.log2(np.maximum(f, 1.0) / fc) / octaves) ** 2)


def osc(freq, phase=0.0):
    return np.sin(TAU * np.cumsum(freq) / SR + phase)


def saw(freq, phase=0.0):
    return 2 * ((np.cumsum(freq) / SR + phase) % 1.0) - 1


def lowpass(x, fc, order=2):
    return sosfilt(butter(order, fc, 'low', fs=SR, output='sos'), x, axis=0)


def highpass(x, fc, order=2):
    return sosfilt(butter(order, fc, 'high', fs=SR, output='sos'), x, axis=0)


def moving_lp(x, fc_pts, t0, slope=2.0):
    """Low pass whose corner moves along (time, Hz) points."""
    r = []
    for c in range(x.shape[1]):
        f, tt, S = stft(x[:, c], SR, nperseg=2048, noverlap=1536)
        fc = np.exp(np.interp(tt + t0, [p[0] for p in fc_pts], [math.log(p[1]) for p in fc_pts]))
        S = S / (1 + (f[:, None] / fc[None, :]) ** (2 * slope)) ** 0.5
        y = istft(S, SR, nperseg=2048, noverlap=1536)[1][:len(x)]
        r.append(np.pad(y, (0, len(x) - len(y))))
    return np.column_stack(r)


def room(t60_low, t60_high, seed, pre=0.02, length=None):
    """Impulse response of a space: noise that dies faster at the top."""
    L = length or t60_low * 1.1
    y = paint(0, L, lambda t, f: 10 ** (-3 * t / (t60_high + (t60_low - t60_high) / (1 + (f / 900.0) ** 1.2))) * (f > 40), seed, n=1024)
    y[:int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))[:, None]
    y = np.vstack([np.zeros((int(pre * SR), 2)), y])
    return y / math.sqrt((y ** 2).sum() / 2)


def reverb(x, ir):
    return np.column_stack([fftconvolve(x[:, c], ir[:, c])[:len(x)] for c in (0, 1)])


def pad(notes, t0, t1, att, rel, fc_pts, seed, voices=6, detune=0.0035, spread=0.9):
    """Warm detuned saws through a moving low pass."""
    m = int((t1 - t0) * SR)
    t = np.arange(m) / SR + t0
    rng = np.random.default_rng(seed)
    y = np.zeros((m, 2))
    for n in notes:
        for v in range(voices):
            d = 1 + rng.normal(0, detune) + 0.0012 * np.sin(TAU * rng.uniform(0.1, 0.35) * t + rng.uniform(0, 6))
            y += pan(saw(note(n) * d, rng.uniform()), (v / (voices - 1) * 2 - 1) * spread) / voices
    y = moving_lp(y, fc_pts, t0)
    e = np.clip((t - t0) / att, 0, 1) ** 1.5 * np.clip((t1 - t) / rel, 0, 1) ** 1.2
    return y * e[:, None] / math.sqrt(len(notes))


def bell(f, dur, seed, bright=1.0):
    """Struck glass: inharmonic partials with their own decay."""
    t = np.arange(int(dur * SR)) / SR
    rng = np.random.default_rng(seed)
    y = 0
    for r, a, d in ((1, 1, 1.0), (2.01, .45, .62), (2.99, .28, .42), (4.12, .2 * bright, .28), (5.43, .14 * bright, .2), (6.79, .09 * bright, .15)):
        y = y + a * np.sin(TAU * f * r * t + rng.uniform(0, 6)) * np.exp(-t / (dur * 0.22 * d))
    return y * np.minimum(t / 0.003, 1)


def felt(f, dur, seed):
    """Soft hammer on a string."""
    t = np.arange(int(dur * SR)) / SR
    y = 0
    for k in range(1, 9):
        y = y + np.sin(TAU * f * k * math.sqrt(1 + 0.0004 * k * k) * t + k) * np.exp(-t * (1.1 + 0.55 * k)) / k ** 1.9
    rng = np.random.default_rng(seed)
    y = y + lowpass(rng.standard_normal(len(t)), 900) * np.exp(-t / 0.012) * 0.25
    return y * np.minimum(t / 0.006, 1)


def drop(f0, f1, dur, bend=0.09):
    """Low hit: a sine that falls, with overtones so that small loudspeakers have something to play."""
    t = np.arange(int(dur * SR)) / SR
    f = f1 + (f0 - f1) * np.exp(-t / bend)
    x = osc(f)
    over = np.tanh(5 * x) - 1.18 * x                    # 3rd, 5th, 7th ... harmonic, the ground tone taken out
    return (0.88 * x + 0.75 * over * np.exp(-t / (dur * 0.16))) * np.exp(-t / (dur * 0.27)) * np.minimum(t / 0.002, 1)


def clicks(times, gains, pans, kinds, seed):
    """Thousands of tiny sounds at given times: impulses per kind, then one convolution per kind."""
    rng = np.random.default_rng(seed)
    y = out()
    for q, g in enumerate(kinds):
        s = rng.integers(0, len(kinds), len(times)) == q
        i = np.round(np.asarray(times)[s] * SR).astype(int)
        ok = (i >= 0) & (i < N)
        a = (np.asarray(pans)[s][ok] + 1) * math.pi / 4
        for c, w in ((0, np.cos(a)), (1, np.sin(a))):
            im = np.bincount(i[ok], np.asarray(gains)[s][ok] * w, N)
            y[:, c] += fftconvolve(im, g)[:N]
    return y


def tick(f, d, seed, noise=0.4):
    t = np.arange(int(d * 7 * SR)) / SR
    rng = np.random.default_rng(seed)
    return (np.sin(TAU * f * t) + noise * rng.standard_normal(len(t))) * np.exp(-t / d) * np.minimum(t / 0.0004, 1)


# --------------------------------------------------------------------------- the film

def fan(hall):
    """Rush of the blades. Near the card it is a whirr; from the streets every blade is a slow gust."""
    y = out()
    ph = C.fan_angle(T) * C.FAN_N / TAU
    rate = C.fan_rate(T)
    inside = sm(3.5, 4.0) * (1 - sm(21.0, 21.45))
    gust = np.clip(0.5 + 0.5 * np.cos(TAU * ph), 0, 1) ** 3
    w = paint(0, DUR, lambda t, f: band(f, 210, 0.95) + 0.35 * band(f, 700, 0.7), 11)
    lvl = ramp([(0, 0), (3.6, 0), (4.4, .30), (7.2, .34), (7.9, .95), (9.2, 1.0), (9.3, .35), (11.6, .30), (12.3, .55), (16, .60), (18.5, .55), (21.0, .6), (21.45, 0), (DUR, 0)])
    y += w * (gust * lvl * inside)[:, None] * 0.62
    low = osc(np.full(N, 41.2)) * gust * lvl * inside
    y += pan(low, 0) * 0.17
    # outside: blade noise and the motor
    whirr = paint(0, DUR, lambda t, f: band(f, 420 + 900 * np.interp(t, T[::480], rate[::480]), 0.75) + 0.25 * band(f, 3200, .5), 12)
    o = (1 - inside) * ramp([(0, .0), (0.4, .1), (2.6, .85), (3.5, 1.2), (4.05, 0), (21.05, 0), (21.45, .95), (22.6, .55), (23.6, .22), (26.9, .14), (27.0, 0), (DUR, 0)])
    y += whirr * (o * (0.72 + 0.28 * np.cos(TAU * ph)))[:, None] * 0.34
    mot = osc(55 + 150 * rate) * 0.5 + osc(110 + 300 * rate) * 0.28 + osc(3 * (55 + 150 * rate)) * 0.10
    y += pan(mot * o, 0) * 0.10
    hall += y * 0.10
    return y


def opening(big):
    y = out()
    lay(y, drop(60, 34, 3.2), 0.02, 0.50)
    y += pan(osc(np.full(N, 50.0)) + .5 * osc(np.full(N, 100.0)) + .22 * osc(np.full(N, 150.0)), 0) * (ramp([(0, 0), (.5, 1), (3, 1), (3.5, 0), (DUR, 0)]) * 0.022)[:, None]
    # the strip of light that runs over the metal
    s = paint(0, 3.2, lambda t, f: band(f, 2600 + 1700 * t, 0.42) * np.interp(t, [0, .7, 1.7, 3.0], [0, 1, .8, 0]), 21, width=1.0)
    lay(y, s, 0.0, 0.16)
    for i, (n, t0) in enumerate(((81, .35), (88, .8), (93, 1.25), (95, 1.75))):
        b = pan(bell(note(n), 4.0, 30 + i, .6), -0.6 + 0.4 * i)
        lay(big, b, t0, 0.028)
    # dive through the eye of the fan: loudest when the ring passes the lens (frames 87-91, 3.6-3.75 s)
    w = paint(1.9, 5.6, lambda t, f: band(f, np.interp(t, [1.9, 3.1, 3.68, 4.2, 5.6], [160, 420, 1500, 330, 120]), .85)
              * np.interp(t, [1.9, 2.9, 3.64, 3.82, 4.6, 5.6], [0, .25, 1.35, .75, .22, 0]), 22)
    lay(y, w, 1.9, 0.74)
    lay(big, w, 1.9, 0.16)
    lay(y, drop(95, 33, 2.4, .16), 3.66, 0.62)
    return y


def sleeping_city(big):
    y = out()
    # air of a very large place
    y += paint(0, DUR, lambda t, f: band(f, 170, .9) * np.interp(t, [0, 3.5, 4.6, 9.2, 11.7, 12.3, 20.4, 21.3, DUR], [0, 0, 1, 1, .8, .45, .35, 0, 0])
               * (1 + .35 * np.sin(t * 1.7) * np.sin(t * .63 + 1)), 41) * 0.085
    y += paint(0, DUR, lambda t, f: band(f, 5600, .9) * np.interp(t, [0, 3.6, 4.6, 11.0, 11.7, 20.6, 21.4, DUR], [0, 0, 1, 1, .4, .3, 0, 0]), 45) * 0.006
    p = pad([26, 38, 45, 52], 3.7, 11.72, 2.6, .35, [(3.7, 180), (7.2, 300), (8.9, 900), (9.3, 420), (10.9, 420), (11.6, 1600)], 42)
    lay(y, p, 3.7, 0.30)
    lay(big, p, 3.7, 0.10)
    # life: rare signals far away
    rng = np.random.default_rng(43)
    sc = [74, 76, 81, 83, 86, 88, 93]
    for i in range(22):
        t0 = 4.7 + 6.0 * (i + rng.uniform(-.35, .35)) / 22
        lay(big, pan(bell(note(rng.choice(sc)), 1.3, 60 + i, .4), rng.uniform(-.9, .9)), t0, 0.020 * rng.uniform(.4, 1.1))
    # a train on the high road
    tr = paint(5.4, 7.6, lambda t, f: band(f, 900 - 260 * (t - 5.4), .30) * np.exp(-((t - 6.35) / .42) ** 2), 44, width=.2)
    lay(y, tr * np.column_stack([np.linspace(1.3, .2, len(tr)), np.linspace(.2, 1.3, len(tr))]), 5.4, 0.055)
    return y


def the_job(big):
    y = out()
    a, b = C.T_PKT, C.T_HIT
    m = int((b - a + .05) * SR)
    t = np.arange(m) / SR
    k = t / (b - a)
    f = 150 * 2 ** (2.1 * k ** 1.3)
    mod = np.sin(TAU * np.cumsum(f * 2.01) / SR) * (2.5 + 3.5 * k)
    z = np.sin(TAU * np.cumsum(f) / SR + mod) * (.55 + .45 * np.sin(TAU * np.cumsum(14 + 26 * k) / SR))
    e = np.interp(t, [0, .04, .25, .9, 1.62, 1.70], [0, 1, .62, .42, .8, 0])
    lay(y, pan(z * e, np.interp(t, [0, .3, 1.7], [-.5, -.15, 0])), a, 0.15)
    lay(big, pan(z * e, 0), a, 0.05)
    w = paint(a - .35, b, lambda t, f: band(f, np.interp(t, [a - .35, a + .05, a + .5, b], [300, 2400, 1100, 2600]), .6)
              * np.interp(t, [a - .35, a, a + .12, a + .6, b], [0, .6, 1.3, .35, .55]), 51)
    lay(y, w, a - .35, 0.42)
    lay(y, drop(110, 46, .9), a, 0.45)
    # it reaches the foot of the spire
    for q, (fq, d, g) in enumerate(((190, .09, .8), (430, .06, .5), (1270, .05, .3), (2900, .03, .22))):
        lay(y, tick(fq, d, 52 + q, .5), b, g * 0.42)
        lay(big, tick(fq, d, 52 + q, .5), b, g * 0.16)
    lay(y, drop(120, 44, 1.2), b, 0.55)
    # charge
    c0, c1 = b, C.T_BOOT - 0.045
    r = paint(c0, c1, lambda t, f: band(f, 260 * 2 ** (3.9 * ((t - c0) / (c1 - c0)) ** 1.2), .8) * ((t - c0) / (c1 - c0)) ** 1.8, 56)
    lay(y, r, c0, 0.62)
    m = int((c1 - c0) * SR)
    t = np.arange(m) / SR
    k = t / (c1 - c0)
    g = 73.4 * 2 ** (2 * k ** 1.5)
    s = (saw(g) + saw(g * 1.4983, .3) + .6 * saw(g * 2.003, .6)) * (.5 + .5 * np.sin(TAU * np.cumsum(7 + 30 * k ** 2) / SR)) * k ** 1.4
    s = lowpass(s, 3800) * np.minimum(1, (m - np.arange(m)) / 300)
    lay(y, pan(s, 0), c0, 0.17)
    return y


def ignition(big):
    y = out()
    t0 = C.T_BOOT
    lay(y, drop(130, 34, 4.2, .11), t0, 1.05)
    n = paint(t0, t0 + 1.6, lambda t, f: (band(f, 900, 1.8) + .5 * band(f, 5200, .8)) * np.exp(-(t - t0) / .16), 71)
    lay(y, n, t0, 1.25)
    lay(big, n, t0, 0.42)
    p = pad([26, 38, 45, 50, 53, 57, 64], t0, t0 + 3.4, .012, 2.9, [(t0, 7500), (t0 + .6, 3400), (t0 + 2.0, 1200), (t0 + 3.4, 500)], 72, voices=7)
    lay(y, p, t0, 0.80)
    lay(big, p, t0, 0.32)
    # one click for each tower; near ones are louder. The wave is the one of the picture: Manhattan distance / V_BOOT + luck. The places are drawn
    # at random here: a click belongs to the wave, not to one certain tower
    rng = np.random.default_rng(73)
    x, yb, luck = rng.uniform(-16, 16, 8060), rng.uniform(-9, 9, 8060), rng.uniform(0, 1, 8060)
    ts = C.T_BOOT + (np.abs(x) + np.abs(yb)) / C.V_BOOT + 0.42 * luck
    dist = np.hypot(np.hypot(x + 11.7, yb + 9.0), 4.8)
    g = (5.0 / dist) ** 1.4 * rng.uniform(.25, 1, 8060)
    ks = [tick(f, d, 74 + i, .5) for i, (f, d) in enumerate(((1700, .004), (2600, .003), (3900, .0025), (5200, .002), (7100, .0016), (980, .006)))]
    c = clicks(ts, g, np.clip(x / 13, -1, 1), ks, 75)
    y += c * 0.085
    big += c * 0.022
    # relays of the roads and the memory districts filling up
    m0 = C.T_MEM
    for i, (n0, pn) in enumerate(((50, -.7), (57, .7), (62, -.4), (69, .4))):
        s0 = m0 + .22 * i
        m = int(2.6 * SR)
        t = np.arange(m) / SR
        f = note(n0) * (1 - .06 * np.exp(-t / .5))
        v = (osc(f) + .4 * osc(2 * f) + .22 * osc(3 * f)) * np.minimum(t / .9, 1) ** 1.6 * np.exp(-np.maximum(t - 1.1, 0) / .5)
        lay(y, pan(v, pn), s0, 0.055)
        lay(big, pan(v, pn), s0, 0.035)
    return y


BEAT0, BEAT = 12.25, 0.625
CH = [  # start, end, bass, chord, scale of the arpeggio
    (12.25, 14.75, 26, [50, 53, 57, 64], [62, 69, 76, 77, 81, 77, 76, 69]),
    (14.75, 16.63, 22, [50, 53, 58, 62], [65, 70, 74, 77, 81, 77, 74, 70]),
    (16.63, 18.50, 29, [48, 53, 57, 67], [65, 69, 72, 79, 81, 79, 72, 69]),
    (18.50, 19.95, 24, [50, 55, 60, 64], [67, 72, 74, 76, 79, 76, 74, 72]),
]


def running_city(big):
    y = out()
    rng = np.random.default_rng(81)
    for a, b, bass, ch, arp in CH:
        p = pad([bass + 12] + ch, a, b + .45, .10, .55, [(12.25, 800), (14.75, 1900), (16.0, 2700), (18.5, 1900), (19.9, 1000)], 82 + bass, voices=6)
        lay(y, p, a, 0.25)
        lay(big, p, a, 0.08)
        t = a
        i = 0
        while t < b - .01:
            v = np.interp(t, [12.25, 13.2, 14.75, 16.5, 18.2, 19.6], [.25, .7, 1, 1, .55, .15])
            f = note(arp[i % 8])
            d = np.arange(int(.32 * SR)) / SR
            s = (saw(np.full(len(d), f)) * .5 + np.sin(TAU * f * d) + .4 * np.sin(TAU * 2 * f * d)) * np.exp(-d / .055) * np.minimum(d / .002, 1)
            s = lowpass(s, 900 + 3200 * v)
            pn = .75 * math.sin(i * 1.9)
            lay(y, pan(s, pn), t, 0.085 * v * (1.0 if i % 4 == 0 else .72))
            lay(big, pan(s, -pn), t, 0.036 * v)
            t += BEAT / 4
            i += 1
    # heart of the machine
    t = BEAT0
    i = 0
    while t < 19.5:
        v = np.interp(t, [12.25, 14.7, 14.8, 17.8, 19.4], [.62, .62, 1.0, .85, .25])
        lay(y, drop(105, 43, .55, .035), t, 0.52 * v)
        if i % 2:
            lay(y, tick(2300, .018, 90 + i, 1.6), t, 0.040 * v)
        t += BEAT
        i += 1
    # flight: the arcs, the gate, the houses of the canyon
    for tt, g, f0 in ((15.42, .35, 900), (15.60, .45, 1100), (15.77, 1.0, 700), (16.05, .5, 1300), (16.30, .55, 1000), (16.52, .5, 1500)):
        w = paint(tt - .22, tt + .30, lambda t, f: band(f, f0 * (1.35 - 1.3 * np.clip(t - tt, -.2, .28)), .55) * np.exp(-(np.abs(t - tt) / .075) ** 1.2), int(tt * 100))
        lay(y, w * np.array([1.0, .7] if int(tt * 100) % 2 else [.7, 1.0]), tt - .22, 0.60 * g)
    return y


def converge(big):
    """Noise becomes a chord exactly as the picture on the roofs does (config.conv). A tile that is finished rings once."""
    y = out()
    a, b = C.T_CONV0 - .3, C.T_CONV1 + .2
    c = C.conv(T)
    rng = np.random.default_rng(101)
    hold = rng.uniform(.35, 1.0, (int(DUR * 9) + 2, 3))
    fl = np.stack([hold[(T * 9).astype(int), q] for q in range(3)], 1)
    e = ramp([(0, 0), (a, 0), (a + 1.2, .8), (18.9, 1), (b, 0), (DUR, 0)])
    for q, fc in enumerate((1200, 3000, 6800)):
        w = paint(a, b, lambda t, f: band(f, fc, .5), 102 + q)
        i = int(a * SR)
        w = w * (e * (1 - c) ** 1.1 * fl[:, q])[i:i + len(w), None]
        lay(y, w, a, 0.21)
    pa = pad([38, 50, 57, 62, 66, 69, 76], a, 22.6, 3.4, 2.0, [(a, 200), (18.5, 500), (19.9, 3600), (20.6, 2200), (22.6, 500)], 105, voices=7)
    lay(y, pa, a, 0.40)
    lay(big, pa, a, 0.17)
    # tiles 16 x 9 in the order of the shader
    for tx in range(16):
        for ty in range(9):
            dx, dy = tx - 7.5, ty - 4.0
            ring = max(abs(dx) * .56, abs(dy))
            order = (math.floor(ring) + (math.atan2(dy, dx) + math.pi) / TAU) / 5
            need = 1 / (1.35 - .35 * order)
            x = ((need - .05) / .95) ** (1 / 2.2)
            t0 = C.T_CONV0 + (C.T_CONV1 - C.T_CONV0) * min(x, 1)
            n = [74, 78, 81, 86, 88, 90, 93, 98, 100][ty]
            s = pan(bell(note(n), 1.6, 300 + tx * 9 + ty, .3), dx / 8)
            lay(y, s, t0 + rng.uniform(0, .02), 0.012)
            lay(big, s, t0, 0.010)
    lay(y, pan(bell(note(62), 4.5, 500), -.2), 19.92, 0.10)
    lay(y, pan(bell(note(69), 4.5, 501), .2), 19.92, 0.08)
    lay(big, pan(bell(note(78), 5, 502), 0), 19.92, 0.10)
    lay(y, drop(70, 36.7, 2.6, .05), 19.92, 0.42)
    return y


def way_out(big):
    y = out()
    w = paint(20.1, 22.9, lambda t, f: band(f, np.interp(t, [20.1, 20.9, 21.30, 21.8, 22.9], [120, 380, 1700, 480, 150]), .8)
              * np.interp(t, [20.1, 20.85, 21.12, 21.34, 21.52, 22.0, 22.9], [0, .35, .95, 1.40, .8, .25, 0]), 121)
    lay(y, w, 20.1, 0.74)
    lay(big, w, 20.1, 0.12)
    lay(y, drop(90, 33, 2.0, .14), 21.30, 0.60)
    # the card alone: ring light, nothing else
    r = (osc(np.full(N, note(57))) + .5 * osc(np.full(N, note(69) * 1.001)) + .2 * osc(np.full(N, note(81) * .9995)))
    y += pan(r * ramp([(0, 0), (21.6, 0), (22.4, 1), (23.2, .8), (24.5, 0), (DUR, 0)]), 0) * 0.020
    return y


def network(big):
    y = out()
    # one relay per card, at the time its ring comes on (same formula as hall._net)
    rng = np.random.default_rng(131)
    t0 = 22.95
    ts, gs, ps = [], [], []
    for z in (0, 1):
        for i in range(-14, 63):
            for j in range(-7, 17):
                if z == 0 and i == 0 and j == 0:
                    continue
                dx, dy = abs(i), abs(j)
                d = min((dx * dx + 1.6 * dy * dy) ** .30 * .42 + .16 * z, 1.75 + math.sqrt(max(dx - 6, 0)) * .150)
                ts.append(t0 - .10 + d + .42 * rng.random())
                r = math.hypot(math.hypot(i, j * .62), 3.0 + 3 * z)
                gs.append((3.0 / r) ** 1.15 * rng.uniform(.45, 1))
                ps.append(np.clip(i / 9 + (z * .5), -1, 1))
    ks = [tick(f, d, 132 + i, .35) for i, (f, d) in enumerate(((240, .022), (330, .018), (520, .014), (860, .009), (1500, .005), (2400, .004)))]
    c = clicks(ts, gs, ps, ks, 133)
    y += c * 0.115
    big += c * 0.050
    first = sorted(ts)[:14]
    for q, tt in enumerate(first):                     # the first ones are heard one by one
        s = pan(bell(note([69, 74, 76, 81, 78, 86][q % 6]), 1.4, 140 + q, .5), rng.uniform(-.7, .7))
        lay(y, s, tt, 0.030)
        lay(big, s, tt, 0.030)
    # swell
    for a, b, ch, sd in ((22.95, 24.40, [34, 46, 53, 58, 62], 151), (24.35, 25.35, [36, 48, 55, 60, 64], 152), (25.30, 25.92, [33, 45, 57, 61, 64], 153)):
        p = pad(ch, a, b + .25, .5 if a < 23 else .12, .28, [(22.95, 220), (24.4, 900), (25.4, 2300), (25.9, 3800)], sd, voices=7)
        lay(y, p, a, 0.36 * np.interp(a, [22.95, 25.3], [.55, 1.15]))
        lay(big, p, a, 0.13)
    r = paint(24.6, 25.88, lambda t, f: band(f, 500 * 2 ** (3.4 * (t - 24.6) / 1.28), .9) * ((t - 24.6) / 1.28) ** 2.4, 154)
    lay(y, r, 24.6, 0.62)
    # the great fan answers
    g = 25.92
    lay(y, drop(105, 36.7, 3.0, .10), g, 1.05)
    n = paint(g, g + 1.0, lambda t, f: (band(f, 700, 1.7) + .4 * band(f, 4800, .8)) * np.exp(-(t - g) / .14), 155)
    lay(y, n, g, 1.0)
    lay(big, n, g, 0.30)
    p = pad([26, 38, 45, 50, 54, 57, 62, 66, 76], g, 27.25, .015, .20, [(g, 7000), (g + .4, 3000), (27.0, 4200)], 156, voices=7)
    lay(y, p, g, 1.0)
    lay(big, p, g, 0.34)
    return y


def title(big):
    y = out()
    for n, t0, g in ((74, 27.22, .85), (81, 27.24, .5), (62, 27.22, .55), (69, 28.21, .55), (74, 28.22, .5), (78, 28.23, .42), (50, 28.21, .5)):
        s = pan(felt(note(n), 2.4, n), {74: -.1, 81: .2, 62: 0, 69: -.2, 78: .25, 50: 0}[n])
        lay(y, s, t0, 0.115 * g)
        lay(big, s, t0, 0.075 * g)
    return y


def limiter(x, ceiling=db(-2.0), look=0.004, rel=0.12):
    """Peak limiter with look-ahead."""
    from scipy.ndimage import maximum_filter1d
    k = int(look * SR)
    pk = maximum_filter1d(np.abs(x).max(1), 2 * k + 1)
    need = np.minimum(1.0, ceiling / np.maximum(pk, 1e-9))
    g = np.empty(N)
    a = math.exp(-1 / (rel * SR))
    s = 1.0
    for i in range(N):
        n = need[i]
        s = n if n < s else a * s + (1 - a) * n
        g[i] = s
    w = np.ones(k) / k
    g = np.minimum(np.convolve(np.pad(g, (k // 2, k - k // 2 - 1), 'edge'), w, 'valid'), 1)
    return x * g[:, None], g


def main(dst):
    os.makedirs(dst, exist_ok=True)
    big, hall = out(), out()                            # sends: the vast inside of the chip, the hall outside
    st = {'fan': fan(hall), 'opening': opening(big), 'sleeping_city': sleeping_city(big), 'job': the_job(big), 'ignition': ignition(big),
          'running_city': running_city(big), 'converge': converge(big), 'way_out': way_out(big)}
    st['network'] = network(hall)
    cut = 1 - sm(26.985, 27.015)                        # the picture goes black: everything stops, only the room rings on
    dry = sum(st.values()) * cut[:, None]
    t_send = title(big)
    wet = reverb(highpass(big, 90), room(4.6, 1.3, 201, .035)) * 0.95 + reverb(highpass(hall, 80), room(3.2, 1.1, 202, .06)) * 0.95
    wet *= ramp([(0, 1), (26.98, 1), (27.02, .62), (DUR, .5)])[:, None]
    x = dry + wet + t_send
    x = highpass(x, 26)
    x = np.tanh(x * 1.05) / 1.05
    x *= ramp([(0, 0), (.03, 1), (29.2, 1), (DUR - .01, 0), (DUR, 0)])[:, None]
    x *= db(float(sys.argv[2]) if len(sys.argv) > 2 else 0.4)
    x, g = limiter(x)
    rng = np.random.default_rng(7)
    pcm = np.clip(x + (rng.random(x.shape) - rng.random(x.shape)) / 2 ** 23, -1, 1)
    wavfile.write(os.path.join(dst, 'civilization_mix_48k.wav'), SR, (pcm * (2 ** 31 - 1)).astype(np.int32))
    print(f'mix {DUR:.2f} s, peak {20 * math.log10(np.abs(x).max()):.2f} dBFS, limiter works {100 * (g < .98).mean():.1f}% of the time, most {20 * math.log10(g.min()):.1f} dB')
    for k, v in st.items():
        e = np.sqrt((v ** 2).mean(1))
        print(f'  {k:14s} rms {20 * math.log10(np.sqrt((v ** 2).mean()) + 1e-9):6.1f} dB   loudest at {np.argmax(np.convolve(e, np.ones(4800) / 4800, "same")) / SR:5.2f} s')


if __name__ == '__main__':
    main(sys.argv[1])
