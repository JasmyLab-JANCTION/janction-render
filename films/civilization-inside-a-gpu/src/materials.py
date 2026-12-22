# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""All materials of the film. Every light that moves reads one shared CLOCK node group, so no caches are needed
and any frame can be rendered alone on any machine.
"""
import math

import bpy
import numpy as np

import config as C
from kit import SH, bake

OBSIDIAN = (0.010, 0.012, 0.016)
GRAPHITE = (0.030, 0.033, 0.038)
GUNMETAL = (0.115, 0.125, 0.140)
TITANIUM = (0.50, 0.475, 0.445)
COPPER = (0.86, 0.40, 0.21)
GOLD = (1.0, 0.66, 0.26)
CYAN = (0.045, 0.56, 1.0)
DEEP = (0.012, 0.085, 0.30)
AMBER = (1.0, 0.43, 0.085)
WHITE = (0.80, 0.93, 1.0)

_G = {}


def _group(name, ins=(), outs=()):
    ng = bpy.data.node_groups.new(name, 'ShaderNodeTree')
    for n, t in ins:
        ng.interface.new_socket(n, in_out='INPUT', socket_type=t)
    for n, t in outs:
        ng.interface.new_socket(n, in_out='OUTPUT', socket_type=t)
    s = SH(ng, clear=False)
    gi = s.n('NodeGroupInput')
    go = s.n('NodeGroupOutput')
    _G[name] = ng
    return ng, s, gi.outputs, go.inputs


F, V3, RGB = 'NodeSocketFloat', 'NodeSocketVector', 'NodeSocketColor'


def reset():
    _G.clear()


# --------------------------------------------------------------------------- clock

def clock():
    """T seconds, FAN angle of the centre fan, CONV share of finished pixels, KEY level, FOG amount."""
    if 'CLOCK' in _G:
        return _G['CLOCK']
    names = ['T', 'FAN', 'CONV', 'KEY', 'FOG', 'DIM']
    ng, s, gi, go = _group('CLOCK', (), [(n, F) for n in names])
    fr = np.arange(1, C.END + 1)
    t = C.sec(fr)
    data = {'T': t, 'FAN': C.fan_angle(t), 'CONV': C.conv(t), 'KEY': C.key_level(t), 'FOG': np.ones_like(t), 'DIM': C.dim(t)}
    for n in names:
        nd = s.n('ShaderNodeValue', name=n, label=n)
        s.put(go[n], nd.outputs[0])
        bake(ng, f'nodes["{n}"].outputs[0].default_value', fr, data[n])
    return ng


def clk(s, name='T'):
    if not hasattr(s, '_clk'):
        s._clk = s.group(clock())
    return s._clk.outputs[name]


# --------------------------------------------------------------------------- boot state of a place

def boot_group():
    """On (0..1), Front (flash of the wave front), Age (seconds since switched on) of the place P."""
    if 'BOOT' in _G:
        return _G['BOOT']
    ng, s, gi, go = _group('BOOT', [('P', V3), ('R', F)], [('On', F), ('Front', F), ('Age', F)])
    T = clk(s)
    x, y, z = s.xyz(gi['P'])
    d = s.add(s.m('ABSOLUTE', x), s.m('ABSOLUTE', y))
    t_on = s.add(s.add(C.T_BOOT, s.div(d, C.V_BOOT)), s.mul(gi['R'], 0.42))
    age = s.sub(T, t_on)
    on = s.step(age, 0.0, 0.16)
    # lights stutter for a quarter of a second when they come on
    fl = s.white(s.vec(s.floor(s.mul(T, 24.0)), s.mul(gi['R'], 977.0), 1.0))[0]
    young = s.mul(s.gt(age, 0.0), s.inv(s.step(age, 0.05, 0.35)))
    on = s.mul(on, s.inv(s.mul(young, s.gt(fl, 0.55), 0.75)))
    g = s.div(s.sub(age, 0.12), 0.20)
    front = s.exp(s.mul(s.mul(g, g), -1.0))
    s.put(go['On'], on)
    s.put(go['Front'], front)
    s.put(go['Age'], age)
    return ng


# --------------------------------------------------------------------------- air: height fog, city glow, shafts through the fan

FOG_RHO, FOG_K = 0.060, 0.44


def _air_group():
    """Light scattered into the view at the point P, per unit of optical depth."""
    if 'AIR' in _G:
        return _G['AIR']
    ng, s, gi, go = _group('AIR', [('P', V3), ('Phase', F)], [('Color', V3)])
    x, y, z = s.xyz(gi['P'])
    r2 = s.add(s.mul(x, x), s.mul(y, y))
    # shaft: follow the ray to the lamp up to the plane of the fan
    L = C.KEY_POS
    k = s.div(s.sub(C.FAN_Z, z), s.sub(L[2], z))
    qx = s.add(x, s.mul(s.sub(L[0], x), k))
    qy = s.add(y, s.mul(s.sub(L[1], y), k))
    rq = s.m('SQRT', s.add(s.mul(qx, qx), s.mul(qy, qy)))
    th = s.sub(s.m('ARCTAN2', qy, qx), clk(s, 'FAN'))
    eye = s.inv(s.step(rq, C.EYE_R - 1.4, C.EYE_R + 1.0))
    sw = s.mul(s.sub(rq, C.EYE_R), 0.034)              # the blades are swept
    gap = s.step(s.m('SINE', s.mul(s.add(th, sw), float(C.FAN_N))), 0.62, 0.95)
    blades = s.mul(gap, s.mul(s.step(rq, C.EYE_R + 0.6, C.EYE_R + 3.0), s.inv(s.step(rq, 41.0, 44.0))))
    gobo = s.add(eye, s.mul(blades, 0.75))
    # the lamp is a narrow spot: distance from its axis
    ax = np.array(C.KEY_POS) - np.array(C.KEY_AIM)
    ax = ax / np.linalg.norm(ax)
    rel = s.v('SUBTRACT', gi['P'], C.KEY_AIM)
    off = s.v('SUBTRACT', rel, s.cscale(tuple(ax), s.v('DOT_PRODUCT', rel, tuple(ax))))
    beam = s.inv(s.step(s.v('LENGTH', off), C.BEAM[0], C.BEAM[1]))
    gobo = s.mul(gobo, s.add(s.mul(beam, 1.9), 0.13))
    # drifting banks of mist
    T = clk(s)
    drift = s.v('ADD', gi['P'], s.vec(s.mul(T, 0.16), s.mul(T, -0.07), s.mul(T, 0.02)))
    mist = s.noise(s.v('MULTIPLY', drift, (0.34, 0.34, 0.75)), 1.0, 2.0, 0.55)
    mist = s.lerp(0.30, 1.75, s.step(mist, 0.34, 0.68))
    key = s.mul(gobo, clk(s, 'KEY'), gi['Phase'])
    col = s.cscale((0.36, 0.62, 1.0), s.mul(key, s.lerp(1.05, 0.62, s.step(z, 0.5, 9.0))))
    # sky light that leaks in everywhere
    amb = s.cscale((0.0045, 0.014, 0.036), s.lerp(0.75, 1.6, s.step(z, 0.0, 24.0)))
    col = s.v('ADD', col, amb)
    # glow of the running city, low in the air
    d = s.add(s.m('ABSOLUTE', x), s.m('ABSOLUTE', y))
    age = s.sub(clk(s), s.add(C.T_BOOT, s.div(d, C.V_BOOT)))
    on = s.step(age, 0.0, 0.9)
    fr = s.exp(s.mul(s.pow(s.div(s.sub(age, 0.15), 0.28), 2.0), -1.0))
    die = s.mul(s.inv(s.step(s.m('ABSOLUTE', x), 13.0, 20.0)), s.inv(s.step(s.m('ABSOLUTE', y), 7.0, 11.5)))
    low = s.exp(s.mul(s.m('MAXIMUM', z, 0.0), -0.42))
    col = s.v('ADD', col, s.cscale((0.030, 0.30, 0.62), s.mul(s.mul(die, low), s.add(s.mul(on, 0.52), s.mul(fr, 1.5)))))
    # memory districts glow amber once they are filled
    mem = s.mul(s.band(s.m('ABSOLUTE', y), 10.5, 17.5, 1.6), s.inv(s.step(s.m('ABSOLUTE', x), 14.0, 19.0)))
    mon = s.step(clk(s), C.T_MEM + 0.2, C.T_MEM + 2.6)
    col = s.v('ADD', col, s.cscale((0.62, 0.20, 0.035), s.mul(mem, low, s.lerp(0.012, 0.26, mon))))
    # sleeping city: a breath of sodium light
    col = s.v('ADD', col, s.cscale((0.20, 0.085, 0.022), s.mul(die, s.exp(s.mul(s.m('MAXIMUM', z, 0.0), -1.3)), s.mul(s.inv(on), 0.16))))
    s.put(go['Color'], s.cscale(col, mist))
    return ng


def fog_group(K=4):
    """Fac = share of the surface that is hidden, Color = light of the air in front of it. K stratified samples per camera ray."""
    if 'FOG' in _G:
        return _G['FOG']
    ng, s, gi, go = _group('FOG', (), [('Fac', F), ('Color', V3)])
    geo = s.n('ShaderNodeNewGeometry')
    P, I = geo.outputs['Position'], geo.outputs['Incoming']
    D = s.n('ShaderNodeCameraData').outputs['View Distance']
    zp = s.xyz(P)[2]
    iz = s.xyz(I)[2]
    a0 = s.mul(s.mul(iz, D), FOG_K)
    small = s.lt(s.m('ABSOLUTE', a0), 0.002)
    a = s.m('MAXIMUM', s.m('MINIMUM', s.lerp(a0, 0.002, small), 60.0), -60.0)
    ea = s.inv(s.exp(s.mul(a, -1.0)))                     # 1 - exp(-a)
    tau = s.mul(s.mul(FOG_RHO, clk(s, 'FOG')), s.exp(s.mul(zp, -FOG_K)), D, s.div(ea, a))
    tau = s.m('MINIMUM', tau, 12.0)
    # Henyey-Greenstein phase towards the key light
    L = s.v('NORMALIZE', C.KEY_POS)
    cs = s.mul(s.v('DOT_PRODUCT', I, L), -1.0)
    g = 0.55
    ph = s.div(0.5, s.pow(s.sub(1 + g * g, s.mul(cs, 2 * g)), 1.5))
    u = s.white(s.cscale(P, 7919.13))[0]
    air = _air_group()
    acc = None
    for i in range(K):
        f = s.div(s.add(u, float(i)), float(K))
        q = s.div(s.mul(s.m('LOGARITHM', s.m('MAXIMUM', s.inv(s.mul(f, ea)), 1e-30), math.e), -1.0), a)
        p = s.v('ADD', P, s.cscale(I, s.mul(D, q)))
        c = s.group(air, P=p, Phase=ph).outputs[0]
        w = s.mul(s.div(tau, float(K)), s.exp(s.mul(tau, s.sub(f, 1.0))))
        c = s.cscale(c, w)
        acc = c if acc is None else s.v('ADD', acc, c)
    s.put(go['Fac'], s.inv(s.exp(s.mul(tau, -1.0))))
    s.put(go['Color'], acc)
    return ng


# --------------------------------------------------------------------------- finishing a material

def new(name, sampling='NONE'):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.cycles.emission_sampling = sampling
    m['_'] = 1
    return m, SH(m.node_tree)


def finish(s, shader, fog=True):
    out = s.n('ShaderNodeOutputMaterial')
    if fog:
        g = s.group(fog_group())
        cam = s.n('ShaderNodeLightPath').outputs['Is Camera Ray']
        veiled = s.addsh(s.mixsh(shader, None, g.outputs['Fac']), s.emission(g.outputs['Color'], 1.0))
        shader = s.mixsh(shader, veiled, cam)
    s.nt.links.new(shader, out.inputs[0])


# --------------------------------------------------------------------------- plain materials

def metal(name, col, rough=0.32, fog=True, grain=0.0, gscale=(1, 1, 1), metallic=1.0, noise=0.35, nscale=6.0, coat=0.0, bump=0.0,
          bscale=80.0, bdist=0.002):
    """Metal with uneven roughness and, optionally, brushed grain."""
    m, s = new(name)
    tc = s.n('ShaderNodeTexCoord').outputs['Object']
    n1 = s.noise(tc, nscale, 4.0, 0.62)
    r = s.mul(s.add(s.mul(s.sub(n1, 0.5), noise * 2), 1.0), rough)
    c = s.cmix(s.cscale(col, 0.72), col, s.step(n1, 0.30, 0.68))
    nrm = None
    if grain:
        g = s.noise(s.v('MULTIPLY', tc, gscale), 1.0, 3.0, 0.7)
        r = s.add(r, s.mul(s.sub(g, 0.5), grain))
        nrm = s.bump(g, 0.004, 0.35)
    if bump:
        nrm = s.bump(s.noise(tc, bscale, 3.0, 0.6), bdist, bump, nrm)
    finish(s, s.principled(base=c, metal=metallic, rough=r, normal=nrm, coat=coat, coat_r=0.12), fog)
    return m


def plain(name, col, rough=0.5, metallic=0.0, fog=True, spec=0.5, noise=0.2, nscale=8.0, bump=0.0, bscale=200.0, bdist=0.004, coat=0.0):
    m, s = new(name)
    tc = s.n('ShaderNodeTexCoord').outputs['Object']
    n1 = s.noise(tc, nscale, 4.0, 0.6)
    r = s.mul(s.add(s.mul(s.sub(n1, 0.5), noise * 2), 1.0), rough)
    c = s.cmix(s.cscale(col, 0.7), s.cscale(col, 1.2), n1)
    nrm = s.bump(s.noise(tc, bscale, 2.0, 0.6), bdist, bump) if bump else None
    finish(s, s.principled(base=c, metal=metallic, rough=r, spec=spec, normal=nrm, coat=coat, coat_r=0.08), fog)
    return m


def glow(name, col, strength, fog=True, boot=None, sampling='NONE'):
    """Plain light. boot=(asleep, awake) multiplies the strength with the state of the place."""
    m, s = new(name, sampling)
    st = strength
    if boot:
        oi = s.n('ShaderNodeObjectInfo')
        b = s.group(boot_group(), P=s.pos(), R=oi.outputs['Random'])
        st = s.mul(strength, s.add(s.lerp(boot[0], boot[1], b.outputs['On']), s.mul(b.outputs['Front'], boot[1] * 1.4)), clk(s, 'DIM'))
    finish(s, s.emission(col, st), fog)
    return m


# --------------------------------------------------------------------------- facades

def facade(name, U=0.0085, V=0.0112, mu=0.14, mv=0.20, base=OBSIDIAN, kind='grid', rough=0.16, sleep=0.055, awake=0.62, warm=0.25,
           gain=1.0):
    """Window wall. Windows are counted in world units, so a floor is the same height on every building."""
    m, s = new(name)
    T = clk(s)
    u, v, _ = s.xyz(s.uv())
    oi = s.n('ShaderNodeObjectInfo')
    R, loc = oi.outputs['Random'], oi.outputs['Location']
    nx, ny, nz = s.xyz(s.n('ShaderNodeTexCoord').outputs['Normal'])
    ax = s.floor(s.add(s.add(s.mul(nx, 2.0), s.mul(ny, 5.0)), 0.5))
    cu, cv = s.div(u, U), s.div(v, V)
    iu, iv = s.floor(cu), s.floor(cv)
    fu, fv = s.fract(cu), s.fract(cv)
    seed = s.add(s.mul(R, 917.0), s.mul(ax, 31.0))
    r1, c1 = s.white(s.vec(iu, iv, seed))
    c1x, c1y, c1z = s.xyz(c1)
    rf = s.white(s.vec(iv, seed, 3.0))[0]                  # one number per floor
    rc = s.white(s.vec(iu, seed, 9.0))[0]                  # one number per column
    b = s.group(boot_group(), P=loc, R=R)
    on, front, age = b.outputs['On'], b.outputs['Front'], b.outputs['Age']

    pane = s.mul(s.band(fu, mu, 1 - mu, 0.035), s.band(fv, mv, 1 - mv * 0.55, 0.035))
    # asleep: a few warm rooms, now and then a whole floor
    lit0 = s.m('MAXIMUM', s.lt(r1, sleep), s.mul(s.lt(rf, 0.030), s.lt(r1, 0.72)))
    # awake: load climbs through the building, single cells keep switching
    tick = s.floor(s.add(s.mul(T, 7.0), s.mul(c1x, 7.0)))
    flick = s.white(s.vec(iu, s.add(iv, s.mul(tick, 0.37)), seed))[0]
    climb = s.fract(s.add(s.sub(s.mul(v, 0.85), s.mul(T, s.add(0.45, s.mul(rc, 0.7)))), s.mul(rc, 5.0)))
    load = s.step(climb, 0.15, 0.95)
    hb, hc = s.white(s.vec(R, 21.0, 4.0))                  # how busy this house is, and its hue
    hc = s.xyz(hc)
    busy = s.lerp(0.10, 1.0, s.mul(hb, hb))
    lit1 = s.lt(s.add(s.mul(flick, 0.35), s.mul(r1, 0.65)), s.mul(s.lerp(awake * 0.45, awake * 1.20, load), s.lerp(0.45, 1.0, busy)))
    amt0 = s.mul(lit0, s.add(0.35, s.mul(c1y, 0.9)))
    # load wanders over the city in districts
    lx, ly, _z = s.xyz(loc)
    big = s.noise(s.vec(s.add(s.mul(lx, 0.30), s.mul(T, 0.35)), s.sub(s.mul(ly, 0.30), s.mul(T, 0.22)), 0.0), 1.0, 1.5, 0.5)
    big = s.lerp(0.22, 1.85, s.step(big, 0.36, 0.64))
    amt1 = s.mul(big, lit1, s.add(0.16, s.mul(load, load, 1.5)), s.add(0.14, s.mul(c1y, c1y, 1.35)), s.lerp(0.35, 1.5, busy))
    # rooms are brighter near the ceiling and one side
    room = s.mul(s.add(0.50, s.mul(fv, 0.62)), s.add(0.72, s.mul(fu, 0.42)))
    warm_c = s.cmix(AMBER, (1.0, 0.68, 0.34), c1z)
    cool_c = s.cmix(CYAN, WHITE, s.mul(s.mul(c1z, c1z), 0.85))
    cool_c = s.cmix(cool_c, (0.03, 0.30, 1.0), s.mul(s.lt(hc[0], 0.42), 0.75))
    cool_c = s.cmix(cool_c, (1.0, 0.55, 0.19), s.m('MAXIMUM', s.lt(c1x, warm * 0.25), s.mul(s.lt(hc[1], 0.10), 0.92)))
    em = s.v('ADD', s.cscale(warm_c, s.mul(amt0, s.lerp(1.55, 0.35, on))),
             s.cscale(cool_c, s.mul(amt1, on, 3.6)))
    em = s.v('ADD', em, s.cscale((0.55, 0.85, 1.0), s.mul(front, s.add(0.6, s.mul(r1, 1.9)))))
    em = s.cscale(em, s.mul(pane, room, s.mul(gain, clk(s, 'DIM'))))
    # glass and frame
    n1 = s.noise(s.vec(s.mul(u, 9.0), s.mul(v, 2.0), s.mul(R, 40.0)), 1.0, 3.0, 0.6)
    frame_c = s.cmix(s.cscale(GUNMETAL, 0.55), s.cscale(GUNMETAL, 1.15), n1)
    tone = s.add(0.55, s.mul(s.white(s.vec(R, 7.0, 2.0))[0], 1.1))
    bc = s.cmix(s.cscale(frame_c, tone), base, pane)
    rr = s.lerp(s.add(0.34, s.mul(n1, 0.24)), s.add(rough * 0.5, s.mul(c1y, rough)), pane)
    # panes are not perfectly flat, so each one catches the sky a little differently
    tilt = s.vec(s.mul(s.sub(c1x, 0.5), 0.05), s.mul(s.sub(c1y, 0.5), 0.05), s.mul(s.sub(c1z, 0.5), 0.05))
    nrm = s.v('NORMALIZE', s.v('ADD', s.n('ShaderNodeNewGeometry').outputs['Normal'], s.cscale(tilt, pane)))
    bs = s.principled(base=bc, metal=s.lerp(0.85, 0.0, pane), rough=rr, spec=s.lerp(0.5, 0.9, pane), normal=nrm)
    finish(s, s.addsh(bs, s.emission(em, 1.0)))
    return m


# --------------------------------------------------------------------------- rooftops: the pixels of the picture

def picture_nodes(s, P, img, nx, ny, gain=1.0):
    """Colour of the picture on the rooftop at P, seen from the eye of the fan, with path-tracing noise until CONV = 1.
    Returns (colour, pixel mask, per pixel random)."""
    T = clk(s)
    x, y, z = s.xyz(P)
    k = s.div(C.EYE_H, s.sub(C.EYE_H, z))
    u = s.add(s.div(s.mul(x, k), C.DIE[0]), 0.5)
    v = s.add(s.div(s.mul(y, k), C.DIE[1]), 0.5)
    pu, pv = s.mul(u, float(nx)), s.mul(v, float(ny))
    iu, iv = s.floor(pu), s.floor(pv)
    fu, fv = s.fract(pu), s.fract(pv)
    m = s.mul(s.band(fu, 0.13, 0.87, 0.05), s.band(fv, 0.13, 0.87, 0.05))
    tex = s.n('ShaderNodeTexImage', interpolation='Closest', extension='EXTEND')
    tex.image = img
    s.put(tex.inputs[0], s.vec(s.div(s.add(iu, 0.5), float(nx)), s.div(s.add(iv, 0.5), float(ny)), 0.0))
    # tiles start one after another from the centre, like render buckets
    tx, ty = s.floor(s.div(iu, nx / 16.0)), s.floor(s.div(iv, ny / 9.0))
    dx, dy = s.sub(tx, 7.5), s.sub(ty, 4.0)
    ring = s.m('MAXIMUM', s.mul(s.m('ABSOLUTE', dx), 0.56), s.m('ABSOLUTE', dy))
    ang = s.div(s.add(s.m('ARCTAN2', dy, dx), math.pi), 2 * math.pi)
    order = s.div(s.add(s.floor(ring), ang), 5.0)
    conv = clk(s, 'CONV')
    p = s.m('MINIMUM', s.mul(conv, s.lerp(1.35, 1.0, order)), 1.0)
    # each pixel gets a new sample several times a second until it is done
    r0, c0 = s.white(s.vec(iu, iv, 11.0))
    tick = s.floor(s.add(s.mul(T, 9.0), r0))
    r = s.white(s.vec(iu, iv, s.add(tick, 40.0)))[0]
    hit = s.m('MAXIMUM', s.lt(r, p), s.gt(p, 0.995))
    val = s.mul(hit, s.m('MINIMUM', s.div(1.0, s.m('MAXIMUM', p, 0.02)), 7.0))
    col = s.cscale(tex.outputs[0], s.mul(val, gain))
    return col, m, r0


def roof(name, img, nx=480, ny=270, gain=5.0):
    m, s = new(name)
    P = s.pos()
    oi = s.n('ShaderNodeObjectInfo')
    b = s.group(boot_group(), P=oi.outputs['Location'], R=oi.outputs['Random'])
    up = s.step(s.xyz(s.n('ShaderNodeNewGeometry').outputs['Normal'])[2], 0.85, 0.95)
    col, mask, r0 = picture_nodes(s, P, img, nx, ny, gain)
    idle = s.cscale((0.03, 0.22, 0.42), s.mul(0.10, s.add(0.2, r0)))       # the panels idle in dark blue before the job
    em = s.cscale(s.v('ADD', col, idle), s.mul(b.outputs['On'], mask, up))
    n1 = s.noise(P, 9.0, 4.0, 0.6)
    pan = s.mul(mask, up)
    bc = s.cmix(s.cscale(GRAPHITE, s.add(0.6, s.mul(n1, 1.2))), (0.006, 0.008, 0.013), pan)
    bs = s.principled(base=bc, metal=s.lerp(0.55, 0.0, pan), rough=s.lerp(s.add(0.32, s.mul(n1, 0.3)), 0.10, pan), spec=0.6)
    finish(s, s.addsh(bs, s.emission(em, 1.0)))
    return m


# --------------------------------------------------------------------------- streets and highways

def _traffic(s, along, lane_seed, spacing, speed, tail, dens, T):
    """Comets that run along a lane. Returns brightness 0..1 with a tail behind each head."""
    r = s.white(s.vec(lane_seed, 5.0, 1.0))[0]
    sp = s.mul(speed, s.add(0.7, s.mul(r, 0.6)))
    q = s.add(s.div(s.sub(along, s.mul(T, sp)), spacing), s.mul(r, 37.0))
    cell = s.floor(q)
    f = s.fract(q)
    rc = s.white(s.vec(cell, lane_seed, 2.0))[0]
    f = s.fract(s.add(f, s.mul(rc, 0.35)))
    body = s.m('MAXIMUM', s.div(s.sub(f, 1.0 - tail), tail), 0.0)
    return s.mul(s.pow(body, 2.6), s.lt(rc, dens))


def street(name):
    """The ground between the blocks: wet dark paving, lamps along the kerb, packets as traffic."""
    m, s = new(name)
    T = clk(s)
    P = s.pos()
    x, y, z = s.xyz(P)
    b = s.group(boot_group(), P=P, R=0.3)
    on, front = b.outputs['On'], b.outputs['Front']
    pitch = C.PITCH
    n1 = s.noise(P, 5.0, 5.0, 0.62)
    n2 = s.noise(P, 60.0, 3.0, 0.6)
    em = None
    line = None
    for a, c, sd in ((x, y, 0.0), (y, x, 500.0)):          # a = across the street, c = along it
        q = s.add(s.div(a, pitch), 0.5)
        lane = s.floor(q)
        da = s.mul(s.sub(s.fract(q), 0.5), pitch)          # signed distance from the centre line
        for side, off in ((1.0, 0.0065), (-1.0, -0.0065)):
            w = s.exp(s.mul(s.pow(s.div(s.sub(da, off), 0.0021), 2.0), -1.0))
            cm = s.mul(c, side)
            idc = s.add(s.add(s.mul(lane, 2.0), sd), side)
            slow = _traffic(s, cm, idc, 0.42, 0.10, 0.10, 0.30, T)
            fast = _traffic(s, cm, s.add(idc, 0.5), 0.50, 1.15, 0.55, 0.62, T)
            t0 = s.cscale((1.0, 0.50, 0.14) if side > 0 else (0.75, 0.80, 0.90), s.mul(w, slow, 1.6))
            t1 = s.cscale((0.10, 0.68, 1.0) if side > 0 else (0.72, 0.92, 1.0), s.mul(w, fast, 5.0))
            c2 = s.v('ADD', s.cscale(t0, s.inv(on)), s.cscale(t1, on))
            em = c2 if em is None else s.v('ADD', em, c2)
        kerb = s.band(s.m('ABSOLUTE', da), 0.0148, 0.0162, 0.0005)
        dash = s.lt(s.fract(s.div(c, 0.05)), 0.16)
        lamp = s.mul(kerb, dash)
        line = lamp if line is None else s.m('MAXIMUM', line, lamp)
    em = s.v('ADD', em, s.cscale(s.cmix(AMBER, (0.12, 0.70, 1.0), on), s.mul(line, s.lerp(0.9, 2.6, on))))
    em = s.v('ADD', em, s.cscale((0.25, 0.75, 1.0), s.mul(front, 0.55)))
    em = s.cscale(em, s.mul(clk(s, 'DIM'), 1.5))
    bc = s.cmix((0.010, 0.012, 0.016), (0.040, 0.044, 0.052), s.mul(n1, n2))
    rr = s.add(0.10, s.mul(s.step(n1, 0.35, 0.65), 0.32))   # puddles
    nrm = s.bump(n2, 0.0006, 0.35)
    finish(s, s.addsh(s.principled(base=bc, rough=rr, spec=0.7, metal=0.0, normal=nrm), s.emission(em, 1.0)))
    return m


def highway(name, lanes=6, base=(0.30, 0.15, 0.085), sleep=0.35, awake=1.0, hue=CYAN, speed=2.6, spacing=1.1, width_uv=1.0, gain=9.0,
            hero=False):
    """Copper trace that carries light. UV: u = length, v = -1..1 across."""
    m, s = new(name)
    T = clk(s)
    u, v, _ = s.xyz(s.uv())
    P = s.pos()
    oi = s.n('ShaderNodeObjectInfo')
    b = s.group(boot_group(), P=P, R=0.2)
    on, front = b.outputs['On'], b.outputs['Front']
    q = s.mul(s.add(s.mul(v, 0.5), 0.5), float(lanes))
    lane = s.floor(q)
    f = s.sub(s.fract(q), 0.5)
    w = s.exp(s.mul(s.pow(s.div(f, 0.16), 2.0), -1.0))
    side = s.sub(s.mul(s.gt(lane, lanes / 2 - 0.5), 2.0), 1.0)
    sd = s.add(lane, s.mul(oi.outputs['Random'], 300.0))
    slow = _traffic(s, s.mul(u, side), sd, spacing * 1.4, speed * 0.14, 0.16, sleep, T)
    fast = _traffic(s, s.mul(u, side), s.add(sd, 0.5), spacing, speed, 0.72, awake, T)
    c0 = s.cscale(AMBER, s.mul(slow, 2.0))
    r = s.white(s.vec(lane, sd, 8.0))[0]
    c1 = s.cscale(s.cmix(hue, WHITE, s.mul(fast, 0.55)), s.mul(fast, gain))
    em = s.v('ADD', s.cscale(c0, s.inv(on)), s.cscale(s.v('ADD', c1, s.cscale(hue, 1.0)), on))
    em = s.cscale(em, w)
    em = s.v('ADD', em, s.cscale((0.4, 0.85, 1.0), s.mul(front, w, 5.0)))
    em = s.cscale(em, clk(s, 'DIM'))
    edge = s.step(s.m('ABSOLUTE', v), 0.94, 0.97)
    n1 = s.noise(P, 14.0, 4.0, 0.6)
    bc = s.cmix(s.cscale(base, s.add(0.5, n1)), COPPER, edge)
    bs = s.principled(base=bc, metal=1.0, rough=s.lerp(s.add(0.22, s.mul(n1, 0.28)), 0.2, edge))
    finish(s, s.addsh(bs, s.emission(em, 1.0)))
    return m


def rail(name, hue=CYAN, gain=14.0, sleep=0.10, base=COPPER):
    """Clock tree and bond wires: metal with a pulse that leaves the spire (UV u = distance from the source)."""
    m, s = new(name)
    T = clk(s)
    u, v, _ = s.xyz(s.uv())
    P = s.pos()
    age = s.sub(s.sub(T, C.T_BOOT - 0.25), s.div(u, 15.0))
    head = s.mul(s.step(age, 0.0, 0.02), s.exp(s.mul(s.m('MAXIMUM', age, 0.0), -2.4)))
    run = s.mul(s.step(age, 0.0, 0.05), s.pow(s.fract(s.sub(s.mul(T, 1.9), s.div(u, 2.6))), 5.0))
    st = s.add(s.add(s.mul(head, gain * 1.8), s.mul(run, gain * 0.55)), s.lerp(sleep, 1.1, s.step(age, 0.0, 0.3)))
    core = s.band(v, 0.33, 0.67, 0.04)
    n1 = s.noise(P, 12.0, 4.0, 0.6)
    bs = s.principled(base=s.cscale(base, s.add(0.6, s.mul(n1, 0.7))), metal=1.0, rough=s.add(0.18, s.mul(n1, 0.25)))
    c = s.cmix(hue, WHITE, s.mul(head, 0.8))
    finish(s, s.addsh(bs, s.emission(s.cscale(c, s.mul(st, core, clk(s, 'DIM'))), 1.0)))
    return m


def arcs(name):
    """Golden wires over the city wall. The job runs up them; later data streams both ways (UV u = length)."""
    m, s = new(name)
    T = clk(s)
    u, v, _ = s.xyz(s.uv())
    oi = s.n('ShaderNodeObjectInfo')
    P = s.pos()
    pid = s.n('ShaderNodeAttribute', attribute_name='wire').outputs['Fac']
    r = s.white(s.vec(pid, 1.0, 4.0))[0]
    f = s.fract(s.add(s.sub(s.div(u, 3.4), s.mul(T, s.lerp(0.9, 1.7, r))), s.mul(r, 9.0)))
    on = s.step(s.sub(T, s.add(C.T_BOOT + 1.6, s.mul(r, 0.8))), 0.0, 0.4)
    pulse = s.pow(f, 9.0)
    em = s.cscale(s.cmix((1.0, 0.55, 0.16), WHITE, pulse), s.mul(on, s.add(s.mul(pulse, 11.0), 0.10)))
    n1 = s.noise(P, 6.0, 3.0, 0.6)
    bs = s.principled(base=s.cscale(GOLD, s.add(0.62, s.mul(n1, 0.6))), metal=1.0, rough=s.add(0.16, s.mul(n1, 0.2)))
    finish(s, s.addsh(bs, s.emission(em, 1.0)))
    return m


# --------------------------------------------------------------------------- memory districts

def strata(name):
    """Glowing gap between two memory layers: fills from the bottom like a gauge."""
    m, s = new(name)
    T = clk(s)
    P = s.pos()
    x, y, z = s.xyz(P)
    oi = s.n('ShaderNodeObjectInfo')
    R, loc = oi.outputs['Random'], oi.outputs['Location']
    lx, ly, _ = s.xyz(loc)
    far = s.mul(s.add(s.m('ABSOLUTE', lx), s.m('ABSOLUTE', ly)), 0.040)
    lvl = s.mul(s.step(s.sub(T, s.add(s.add(far, C.T_MEM - 0.2), s.mul(R, 0.5))), 0.0, 1.5), 1.75)
    lvl = s.add(lvl, s.mul(s.m('SINE', s.add(s.mul(T, s.add(1.2, s.mul(R, 2.0))), s.mul(R, 50.0))), 0.10))
    full = s.lt(z, s.sub(lvl, 0.25))
    edge = s.exp(s.mul(s.pow(s.div(s.sub(z, s.sub(lvl, 0.27)), 0.06), 2.0), -1.0))
    edge = s.mul(edge, s.step(T, C.T_MEM - 0.3, C.T_MEM))
    # cells along the shelf
    u = s.add(x, y)
    cid = s.floor(s.mul(u, 46.0))
    rr = s.white(s.vec(cid, s.floor(s.mul(z, 14.0)), s.add(s.floor(s.mul(T, 5.0)), s.mul(R, 90.0))))[0]
    r0 = s.white(s.vec(cid, s.floor(s.mul(z, 14.0)), s.mul(R, 90.0)))[0]
    gap = s.band(s.fract(s.mul(u, 46.0)), 0.12, 0.88, 0.04)
    st = s.add(s.mul(full, s.add(0.55, s.mul(rr, 1.5))), s.mul(s.lt(r0, 0.09), 0.40))
    st = s.add(s.mul(st, gap), s.mul(edge, 5.5))
    col = s.cmix(s.cmix((1.0, 0.36, 0.05), (1.0, 0.56, 0.17), rr), (1.0, 0.86, 0.62), edge)
    finish(s, s.emission(col, s.mul(st, 1.55)))
    return m


def bus(name, half=2.0):
    """Thousands of parallel lines between the memory and the die, light running both ways."""
    m, s = new(name)
    T = clk(s)
    P = s.pos()
    x, y, z = s.xyz(P)
    n = 11.0
    lane = s.floor(s.mul(x, n))
    f = s.sub(s.fract(s.mul(x, n)), 0.5)
    w = s.inv(s.step(s.m('ABSOLUTE', f), 0.15, 0.21))
    r = s.white(s.vec(lane, 3.0, 3.0))[0]
    side = s.sub(s.mul(s.gt(r, 0.5), 2.0), 1.0)
    act = s.step(s.sub(T, s.add(C.T_MEM - 0.2, s.mul(r, 1.2))), 0.0, 0.4)
    ph = s.fract(s.add(s.sub(s.div(s.mul(y, side), 2.3), s.mul(T, s.add(0.9, s.mul(r, 0.9)))), s.mul(r, 13.0)))
    pulse = s.pow(ph, 6.0)
    col = s.cmix((1.0, 0.50, 0.14), (0.25, 0.80, 1.0), s.gt(r, 0.62))
    em = s.cscale(col, s.mul(w, act, s.add(s.mul(pulse, 7.0), 0.22)))
    n1 = s.noise(P, 7.0, 4.0, 0.6)
    bc = s.cmix((0.012, 0.017, 0.026), s.cscale(COPPER, 0.55), w)
    finish(s, s.addsh(s.principled(base=bc, metal=w, rough=s.add(0.18, s.mul(n1, 0.25)), spec=0.6), s.emission(em, 1.0)))
    return m


def substrate(name):
    """Package around the die: dark solder mask with fan-out traces."""
    m, s = new(name)
    P = s.pos()
    x, y, z = s.xyz(P)
    n1 = s.noise(P, 3.0, 5.0, 0.6)
    ang = s.m('ARCTAN2', y, x)
    r = s.v('LENGTH', s.vec(x, y, 0.0))
    # traces leave the die straight and bend by 45 degrees further out
    k = s.step(r, 18.0, 26.0, smooth=False)
    a = s.sub(s.m('ABSOLUTE', x), s.mul(s.m('ABSOLUTE', y), 0.62))
    b1 = s.gt(s.fract(s.mul(s.sub(x, s.mul(s.m('MAXIMUM', s.sub(s.m('ABSOLUTE', y), 18.5), 0.0), s.m('SIGN', x))), 5.0)), 0.52)
    b2 = s.gt(s.fract(s.mul(s.sub(y, s.mul(s.m('MAXIMUM', s.sub(s.m('ABSOLUTE', x), 20.0), 0.0), s.m('SIGN', y))), 5.0)), 0.52)
    tr = s.lerp(b1, b2, s.gt(a, 4.0))
    vx, vy = s.sub(s.fract(s.mul(x, 1.7)), 0.5), s.sub(s.fract(s.mul(y, 1.7)), 0.5)
    via = s.lt(s.add(s.mul(vx, vx), s.mul(vy, vy)), 0.022)
    bc = s.cmix((0.006, 0.010, 0.018), (0.020, 0.030, 0.046), tr)
    bc = s.cmix(bc, s.cscale(GOLD, 0.8), via)
    h = s.add(s.mul(tr, 0.5), s.mul(n1, 0.2))
    finish(s, s.principled(base=bc, metal=via, rough=s.lerp(s.add(0.24, s.mul(n1, 0.2)), 0.25, via), spec=0.6, normal=s.bump(h, 0.02, 0.4)))
    return m


def beacon(name):
    m, s = new(name)
    oi = s.n('ShaderNodeObjectInfo')
    ph = s.fract(s.add(s.mul(clk(s), 0.55), oi.outputs['Random']))
    on = s.mul(s.step(ph, 0.0, 0.08), s.inv(s.step(ph, 0.16, 0.42)))
    finish(s, s.emission((1.0, 0.22, 0.05), s.add(0.5, s.mul(on, 22.0))))
    return m


def craft(name):
    """Couriers in the air lanes."""
    m, s = new(name)
    oi = s.n('ShaderNodeObjectInfo')
    c = s.cmix((1.0, 0.62, 0.25), (0.55, 0.88, 1.0), s.gt(oi.outputs['Random'], 0.45))
    finish(s, s.emission(c, 7.0))
    return m


# --------------------------------------------------------------------------- the job and the spire

def trunk(name):
    """The road into the city. The packet leaves a wake of light on it."""
    from city import packet_track
    ng = _G.get('PKT')
    if ng is None:
        ng, gs, gi, go = _group('PKT', (), [('S', F)])
        nd = gs.n('ShaderNodeValue', name='S')
        fr = np.arange(1, C.END + 1)
        bake(ng, 'nodes["S"].outputs[0].default_value', fr, packet_track(fr)[1])
        gs.put(go['S'], nd.outputs[0])
    m, s = new(name)
    T = clk(s)
    u, v, _ = s.xyz(s.uv())
    P = s.pos()
    head = s.group(ng).outputs[0]
    run = s.mul(s.gt(T, C.T_PKT), 1.0)
    back = s.sub(head, u)
    wake = s.mul(s.gt(back, -0.02), s.exp(s.mul(s.m('MAXIMUM', back, 0.0), -0.60)), run)
    wake = s.mul(wake, s.inv(s.step(T, C.T_HIT + 0.2, C.T_HIT + 1.0)))
    q = s.mul(s.add(s.mul(v, 0.5), 0.5), 6.0)
    lane = s.floor(q)
    f = s.sub(s.fract(q), 0.5)
    w = s.exp(s.mul(s.pow(s.div(f, 0.17), 2.0), -1.0))
    side = s.sub(s.mul(s.gt(lane, 2.5), 2.0), 1.0)
    on = s.step(T, C.T_BOOT + 0.4, C.T_BOOT + 1.6)
    slow = _traffic(s, s.mul(u, side), lane, 1.9, 0.35, 0.12, 0.40, T)
    fast = _traffic(s, s.mul(u, side), s.add(lane, 0.5), 2.0, 4.6, 0.75, 1.0, T)
    em = s.cscale(AMBER, s.mul(slow, w, s.mul(s.inv(on), 2.2)))
    em = s.v('ADD', em, s.cscale(s.cmix(CYAN, WHITE, s.mul(fast, 0.6)), s.mul(fast, w, s.mul(on, 9.0))))
    em = s.cscale(em, clk(s, 'DIM'))
    em = s.v('ADD', em, s.cscale((0.10, 0.62, 1.0), s.mul(wake, s.add(s.mul(w, 9.0), 0.9))))
    em = s.v('ADD', em, s.cscale((0.75, 0.93, 1.0), s.mul(s.mul(wake, wake), s.mul(wake, w, 9.0))))
    edge = s.step(s.m('ABSOLUTE', v), 0.94, 0.97)
    n1 = s.noise(P, 12.0, 4.0, 0.6)
    bc = s.cmix(s.cscale((0.30, 0.15, 0.085), s.add(0.45, n1)), COPPER, edge)
    bs = s.principled(base=bc, metal=1.0, rough=s.add(0.18, s.mul(n1, 0.25)))
    finish(s, s.addsh(bs, s.emission(em, 1.0)))
    return m


def spire(name, core=False, height=0.0, radius=1.0):
    """Light of the scheduler: a dim ember, then it charges from the foot to the core, then it runs."""
    m, s = new(name)
    T = clk(s)
    z = s.xyz(s.pos())[2]
    if core:
        ch = s.step(T, C.T_HIT + 0.15, C.T_BOOT)
        flash = s.exp(s.mul(s.pow(s.div(s.sub(T, C.T_BOOT + 0.05), 0.22), 2.0), -1.0))
        st = s.add(s.add(1.1, s.mul(s.mul(ch, ch), 16.0)), s.mul(flash, 70.0))
        c = s.cmix((1.0, 0.52, 0.16), (0.60, 0.90, 1.0), s.step(T, C.T_HIT, C.T_HIT + 0.35))
        # while it sleeps the camera sees a lantern: a hot filament behind frosted facets with dark seams. The light on the city does not change,
        # and once it is charged (T_BOOT) nothing of this is left.
        g = s.n('ShaderNodeNewGeometry')
        ox, oy, oz = s.xyz(s.n('ShaderNodeTexCoord').outputs['Object'])
        px, py, pz = s.xyz(g.outputs['Position'])
        dx, dy, dz = s.xyz(s.cscale(g.outputs['Incoming'], -1.0))
        dd = s.m('MAXIMUM', s.add(s.mul(dx, dx), s.mul(dy, dy)), 1e-4)
        miss = s.div(s.m('ABSOLUTE', s.sub(s.mul(dx, py), s.mul(dy, px))), s.mul(s.m('SQRT', dd), radius))        # how far the view passes the axis, 1 = rim
        near = s.div(s.sub(s.sub(pz, s.mul(dz, s.div(s.add(s.mul(px, dx), s.mul(py, dy)), dd))), height), radius)   # and how high
        hot = s.mul(s.exp(s.mul(s.pow(s.div(miss, 0.40), 2.0), -1.0)), s.exp(s.mul(s.pow(s.div(near, 1.25), 2.0), -1.0)))
        facet = s.pow(s.m('ABSOLUTE', s.v('DOT_PRODUCT', g.outputs['True Normal'], g.outputs['Incoming'])), 1.6)
        turn = s.div(s.m('ARCTAN2', oy, ox), math.pi / 3)
        seam = s.step(s.m('ABSOLUTE', s.sub(s.fract(s.add(turn, 0.5)), 0.5)), 0.035, 0.075)
        rim = s.step(s.m('ABSOLUTE', s.sub(s.m('ABSOLUTE', oz), 0.07)), 0.0035, 0.0075)
        plate = s.lerp(0.62, 1.0, s.band(s.fract(s.div(oz, 0.0235)), 0.16, 0.94, 0.05))
        look = s.mul(s.add(s.add(0.10, s.mul(facet, 0.34)), s.mul(hot, 3.4)), s.lerp(0.12, 1.0, s.mul(seam, rim)), plate)
        only = s.mul(s.n('ShaderNodeLightPath').outputs['Is Camera Ray'], s.inv(ch))
        st = s.mul(st, s.lerp(1.0, look, only))
        c = s.cmix(c, s.cmix((1.0, 0.36, 0.08), (1.0, 0.66, 0.32), hot), s.mul(only, s.inv(s.step(T, C.T_HIT, C.T_HIT + 0.35))))
    else:
        front = s.mul(s.sub(T, C.T_HIT), 3.2 / (C.T_BOOT - C.T_HIT))          # height the charge has reached
        lit = s.step(s.sub(front, z), 0.0, 0.10)
        edge = s.exp(s.mul(s.pow(s.div(s.sub(front, s.add(z, 0.05)), 0.16), 2.0), -1.0))
        flash = s.exp(s.mul(s.pow(s.div(s.sub(T, C.T_BOOT + 0.05), 0.22), 2.0), -1.0))
        beat = s.pow(s.fract(s.sub(s.mul(T, 1.6), s.mul(z, 0.9))), 4.0)
        st = s.add(s.add(0.30, s.mul(lit, s.add(2.2, s.mul(beat, 4.5)))), s.add(s.mul(edge, 20.0), s.mul(flash, 22.0)))
        c = s.cmix((1.0, 0.52, 0.16), (0.12, 0.62, 1.0), lit)
    finish(s, s.emission(c, st))
    return m


def slit(name):
    """Glow behind the outer fins, brighter towards the top where the studio light comes in."""
    m, s = new(name)
    z = s.xyz(s.pos())[2]
    k = s.step(z, -2.0, 34.0)
    T = clk(s)
    on = s.step(T, C.T_BOOT + 2.2, C.T_BOOT + 4.0)
    c = s.cmix((0.20, 0.42, 0.80), (0.10, 0.55, 1.0), on)
    finish(s, s.emission(c, s.mul(s.add(0.12, s.mul(k, k, 1.1)), s.lerp(1.0, 2.2, on))))
    return m


def status(name):
    """Light lines on the card: barely alive, a blink when the job lands, then full."""
    m, s = new(name)
    T = clk(s)
    on = s.step(T, C.T_BOOT + 1.6, C.T_BOOT + 3.4)
    breathe = s.add(0.75, s.mul(s.m('SINE', s.mul(T, 2.4)), 0.25))
    c = s.cmix((1.0, 0.42, 0.10), (0.14, 0.66, 1.0), on)
    finish(s, s.emission(c, s.lerp(s.mul(breathe, 0.9), 9.0, on)), fog=False)
    return m
