# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""The data hall: walls of cards along aisles. The card's own axes are kept (y is up, z points into the aisle)."""
import math
import zlib

import bpy
import numpy as np

import config as C
import materials as M
from kit import MB, bake, collection, obj, scatter, smooth

PX, PY = 372.0, 232.0                 # pitch of the cards on a wall
ROWS = (-7, 16)                       # rows below and above our card
COLS = (-14, 62)
AISLE = 4200.0                        # wall to wall
T_NET = 22.95                         # neighbours start
T_GATE = 25.80                        # the fan at the end of the nave lights up
GATE = 45.0                           # it is our fan, this many times larger
GATE_SHAPE = 2.0e8                    # power of the lamp that shapes its blades
FLOOR_Y = (ROWS[0] - 0.75) * PY
TOP_Y = (ROWS[1] + 0.75) * PY
MID_Y = (ROWS[0] + ROWS[1]) / 2 * PY


C_T0 = T_NET + 0.15                   # the lamps of the hall come up with the cards


def camera(t):
    """Back from the card, then round into the nave: two walls of cards that run to the horizon."""
    from shots import cspline
    K = np.array([  # t     x      y      z      yaw    pitch   lens    (angles of the view: 0,0 = at the wall; yaw 90 = along the aisle)
        (22.70, 0.0, 0.0, 259.2, 0.0, 0.0, 24.3),
        (23.10, 0.0, 0.0, 400.0, 0.0, 0.0, 24.3),
        (23.60, 0.0, 6.0, 745.0, 0.5, 0.0, 24.3),
        (24.15, -60.0, 60.0, 1320.0, 6.0, 0.0, 24.2),
        (24.75, -330.0, 270.0, 1880.0, 27.0, -0.5, 23.6),
        (25.35, -760.0, 590.0, 2090.0, 58.0, -1.0, 22.4),
        (25.95, -1130.0, 860.0, 2100.0, 82.0, -0.6, 21.4),
        (26.50, -1180.0, 1010.0, 2100.0, 89.4, 0.0, 21.0),
        (27.10, -120.0, 1044.0, 2100.0, 90.0, 0.0, 21.0)], float)
    s = cspline(K[:, 0], np.column_stack([K[:, 1:3], np.log(K[:, 3]), K[:, 4:]]), t, v0=[0, 0, 1.12, 0, 0, 0], v1=[2900, 20, 0, 0, 0, 0])
    k = smooth(t, 22.9, 23.5)
    pos = np.column_stack([s[:, 0] * k, s[:, 1] * k, np.exp(s[:, 2])])
    yaw, pit = np.radians(s[:, 3] * k), np.radians(s[:, 4] * k)
    d = np.column_stack([np.sin(yaw) * np.cos(pit), np.sin(pit), -np.cos(yaw) * np.cos(pit)])
    foc = np.exp(s[:, 2]) * (1 + 1.6 * smooth(t, 24.2, 26.0))
    return pos, pos + d * foc[:, None], s[:, 5]


def _net(s, spread=1.0):
    """On-state of the card this part belongs to: the light spreads from our card along the walls."""
    oi = s.n('ShaderNodeObjectInfo')
    x, y, z = s.xyz(oi.outputs['Location'])
    dx = s.div(s.m('ABSOLUTE', x), PX)
    dy = s.div(s.m('ABSOLUTE', y), PY)
    dz = s.div(s.m('ABSOLUTE', z), AISLE)
    # rings round our card first, then a front that runs down the nave ever faster
    d = s.add(s.mul(s.pow(s.add(s.mul(dx, dx), s.mul(s.mul(dy, dy), 1.6)), 0.30), 0.42), s.mul(dz, 0.16))
    d = s.m('MINIMUM', d, s.add(1.75, s.mul(s.m('SQRT', s.m('MAXIMUM', s.sub(dx, 6.0), 0.0)), 0.150)))
    cell = s.white(s.vec(s.floor(s.add(s.div(x, PX), 0.5)), s.floor(s.add(s.div(y, PY), 0.5)), s.floor(s.div(z, 1500.0))))[0]
    T = M.clk(s)
    age = s.sub(T, s.add(s.add(d, T_NET - 0.10), s.mul(cell, 0.42)))
    on = s.step(age, 0.0, 0.12)
    flash = s.exp(s.mul(s.pow(s.div(s.sub(age, 0.10), 0.13), 2.0), -1.0))
    return on, flash, cell


def _haze(s, shader):
    """Air of the hall: distance haze on camera rays."""
    D = s.n('ShaderNodeCameraData').outputs['View Distance']
    cam = s.n('ShaderNodeLightPath').outputs['Is Camera Ray']
    T = M.clk(s)
    k = s.mul(s.inv(s.exp(s.mul(D, -1.0 / 34000.0))), s.step(D, 900.0, 4000.0), cam)
    glow = s.mul(s.step(T, 24.0, 26.4), 1.0)
    c = s.v('ADD', (0.0020, 0.0045, 0.0100), s.cscale((0.012, 0.062, 0.130), glow))
    out = s.n('ShaderNodeOutputMaterial')
    s.nt.links.new(s.mixsh(shader, s.emission(c, 1.0), k), out.inputs[0])


def materials(img_city):
    m = {}
    def body(name, col, rough, metallic=1.0):
        mt, s = M.new(name)
        n1 = s.noise(s.n('ShaderNodeTexCoord').outputs['Object'], 0.06, 3.0, 0.6)
        _haze(s, s.principled(base=col, metal=metallic, rough=s.mul(rough, s.add(0.8, s.mul(n1, 0.4)))))
        return mt
    m['armor'] = body('n_armor', (0.090, 0.097, 0.110), 0.36)
    m['shroud'] = body('n_shroud', (0.0105, 0.0115, 0.0135), 0.44, 0.0)
    m['titan_x'] = body('n_titan', (0.46, 0.435, 0.405), 0.28)
    m['hub'] = body('n_hub', (0.42, 0.40, 0.375), 0.26)
    m['blade'] = body('n_blade', (0.055, 0.060, 0.070), 0.34, 0.8)
    m['rimmetal'] = body('n_rim', M.TITANIUM, 0.26)
    m['steel'] = body('n_steel', (0.5, 0.52, 0.55), 0.32)
    m['bracket'] = body('n_bracket', (0.16, 0.165, 0.175), 0.42)
    m['copper_x'] = body('n_copper', M.COPPER, 0.26)
    m['fin_x'] = body('n_fin', (0.40, 0.42, 0.45), 0.36)
    m['black_x'] = body('n_black', (0.006, 0.006, 0.007), 0.5, 0.0)
    m['gold_x'] = body('n_gold', M.GOLD, 0.25)
    m['pcb_x'] = body('n_pcb', (0.007, 0.010, 0.016), 0.32, 0.0)
    m['letter'] = body('n_letter', (0.30, 0.31, 0.33), 0.35)
    m['rack'] = body('n_rack', (0.022, 0.024, 0.028), 0.42, 0.6)
    m['floor'] = _floor()
    m['gblade'] = body('n_gblade', (0.20, 0.215, 0.245), 0.30)
    mt, s = M.new('n_far')                       # behind the fan at the end: the studio again, with the softbox that is the sun of the city
    y, z = s.xyz(s.pos())[1:]
    a, b = s.sub(s.div(s.sub(z, AISLE / 2), 45.0 * GATE), 0.05), s.sub(s.div(s.sub(y, MID_Y), 45.0 * GATE), 0.05)
    on = s.step(M.clk(s), T_GATE, T_GATE + 0.75)

    def box(cx, cy, hx, hy, rot, rad, soft):
        c, n = math.cos(rot), math.sin(rot)
        u = s.add(s.mul(s.sub(a, cx), c), s.mul(s.sub(b, cy), n))
        v = s.sub(s.mul(s.sub(b, cy), c), s.mul(s.sub(a, cx), n))
        e = s.m('MAXIMUM', s.sub(s.m('ABSOLUTE', u), hx - rad), 0.0)
        g = s.m('MAXIMUM', s.sub(s.m('ABSOLUTE', v), hy - rad), 0.0)
        return s.inv(s.step(s.m('SQRT', s.add(s.mul(e, e), s.mul(g, g))), rad - soft, rad + soft)), u, v

    sun, u, v = box(0, 0, 0.200, 0.106, 0.5, 0.036, 0.005)
    strip, _, _ = box(-0.42, 0.50, 0.75, 0.034, 0.32, 0.03, 0.006)
    lamp = s.exp(s.mul(s.add(s.pow(s.div(s.m('ABSOLUTE', u), 0.105), 2.0), s.pow(s.div(s.m('ABSOLUTE', v), 0.056), 2.0)), -1.0))
    crate = s.mul(s.band(s.fract(s.add(s.div(u, 0.0667), 0.5)), 0.07, 0.93, 0.03), s.band(s.fract(s.add(s.div(v, 0.0707), 0.5)), 0.07, 0.93, 0.03))
    r = s.m('SQRT', s.add(s.mul(u, u), s.mul(v, v)))
    c = s.v('ADD', (0.010, 0.032, 0.075), s.cscale((0.22, 0.52, 1.0), s.add(s.mul(s.exp(s.div(r, -0.13)), 5.0), s.mul(s.exp(s.div(r, -0.50)), 1.7))))
    c = s.v('ADD', c, s.cscale((0.62, 0.82, 1.0), s.mul(strip, 6.0)))
    c = s.v('ADD', c, s.cscale((0.86, 0.95, 1.0), s.mul(sun, s.add(3.0, s.mul(lamp, 34.0)), s.lerp(0.42, 1.0, crate))))
    _haze(s, s.emission(c, s.lerp(0.003, 1.0, on)))
    m['far'] = mt
    mt, s = M.new('n_gatering')
    on = s.step(M.clk(s), T_GATE - 0.1, T_GATE + 0.35)
    fl = s.exp(s.mul(s.pow(s.div(s.sub(M.clk(s), T_GATE + 0.22), 0.16), 2.0), -1.0))
    _haze(s, s.emission((0.30, 0.76, 1.0), s.add(s.lerp(0.05, 7.0, on), s.mul(fl, 26.0))))
    m['gatering'] = mt
    mt, s = M.new('n_ring')
    on, flash, r = _net(s)
    c = s.cmix((1.0, 0.42, 0.10), s.cmix((0.10, 0.58, 1.0), (1.0, 0.50, 0.14), s.lt(r, 0.06)), on)
    _haze(s, s.emission(c, s.add(s.lerp(0.10, 5.0, on), s.mul(flash, 20.0))))
    m['ringlight'] = m['eyeglow'] = mt
    mt, s = M.new('n_city', 'FRONT')              # samples as a lamp: the city lights the blades from behind
    on, flash, r = _net(s)
    uv = s.uv()
    tex = s.n('ShaderNodeTexImage', interpolation='Cubic', extension='CLIP')
    tex.image = img_city
    s.put(tex.inputs[0], uv)
    col = s.cscale(tex.outputs[0], s.add(s.lerp(0.010, 3.2, on), s.mul(flash, 14.0)))
    _haze(s, s.emission(col, 1.0))
    m['city'] = mt
    mt, s = M.new('n_led')
    oi = s.n('ShaderNodeObjectInfo')
    T = M.clk(s)
    P = s.pos()
    x, y, z = s.xyz(P)
    d = s.add(0.9, s.mul(s.m('SQRT', s.div(s.m('ABSOLUTE', x), PX)), 0.21))
    on = s.step(s.sub(T, s.add(d, T_NET)), 0.0, 0.4)
    _haze(s, s.emission(s.cmix((1.0, 0.36, 0.08), (0.35, 0.80, 1.0), on), s.lerp(0.5, 5.0, on)))
    m['led'] = mt
    return m


def _floor():
    mt, s = M.new('n_floor')
    P = s.pos()
    x, y, z = s.xyz(P)
    tx, tz = s.div(x, 600.0), s.div(z, 600.0)
    ex = s.m('ABSOLUTE', s.sub(s.fract(tx), 0.5))
    ez = s.m('ABSOLUTE', s.sub(s.fract(tz), 0.5))
    seam = s.step(s.m('MAXIMUM', ex, ez), 0.4925, 0.496)
    r = s.white(s.vec(s.floor(tx), s.floor(tz), 1.0))[0]
    n1 = s.noise(P, 0.0016, 4.0, 0.6)
    bc = s.cmix((0.016, 0.018, 0.022), (0.004, 0.004, 0.005), seam)
    rr = s.add(s.add(0.11, s.mul(r, 0.05)), s.mul(s.step(n1, 0.4, 0.7), 0.10))
    _haze(s, s.principled(base=bc, rough=s.lerp(rr, 0.7, seam), spec=0.6))
    return mt


def card_proto(m, src):
    """Copy of the card's outside with the hall's materials; a picture of the lit city sits in the eye."""
    pc = bpy.data.collections.new('PROTO_card')
    swap = {}
    for ob in src:
        me = ob.data
        if me.name not in swap:
            nm = me.copy()
            for i, mt in enumerate(nm.materials):
                key = mt.name.split('.')[0]
                nm.materials[i] = m.get({'copper_x2': 'copper_x'}.get(key, key), m['armor'])
            swap[me.name] = nm
        cp = bpy.data.objects.new('n_' + ob.name, swap[me.name])
        cp.matrix_world = ob.matrix_world
        cp.location = ob.location
        cp.rotation_euler = (0, 0, (zlib.crc32(ob.name.encode()) % 7) * 0.13) if ob.name.startswith('fan') else ob.rotation_euler
        pc.objects.link(cp)
    e = MB()
    s = 26.0
    e.push([[-s, -s, 1.5], [s, -s, 1.5], [s, s, 1.5], [-s, s, 1.5]], [[0, 1, 2, 3]], 0, uv=np.array([[[0, 0], [1, 0], [1, 1], [0, 1]]], float))
    pc.objects.link(bpy.data.objects.new('n_city', e.mesh('n_city', [m['city']])))
    w = MB()
    w.lathe(0, 0, [(30.0, -2.0), (39.0, 34.0), (50.5, 34.2)], 96, 0)
    pc.objects.link(bpy.data.objects.new('n_well', w.mesh('n_well', [m['fin_x']])))
    return pc


def build(parent, src, img_city):
    c = collection('HALL', parent)
    m = materials(img_city)
    pc = card_proto(m, src)
    # one instance of the whole collection per card keeps Object Info per card
    pts, rot = [], []
    for z, sg in ((0.0, 1), (AISLE, -1)):
        for i in range(COLS[0], COLS[1] + 1):
            for j in range(ROWS[0], ROWS[1] + 1):
                if z == 0 and i == 0 and j == 0:
                    continue                 # our own card is the real one
                pts.append((i * PX, j * PY, z))
                rot.append((0, 0, 0) if sg > 0 else (0, math.pi, 0))
    ng_scatter_whole('cards', c, pc, pts, rot)
    r = MB()
    x0, x1 = (COLS[0] - 0.5) * PX, (COLS[1] + 0.5) * PX
    L, X = x1 - x0, (x0 + x1) / 2
    H, Y = TOP_Y - FLOOR_Y, (TOP_Y + FLOOR_Y) / 2
    for z, sg in ((0.0, 1), (AISLE, -1)):
        zb = z - sg * 60
        for j in range(ROWS[0], ROWS[1] + 2):
            y = (j - 0.5) * PY
            r.boxes([[X, y, zb - sg * 40]], [[L, 13, 170]], 0, bottom=True)
            if (j - ROWS[0]) % 8 == 0:
                r.boxes([[X, y - 8.0, zb + sg * 47]], [[L, 2.6, 2.6]], 1, bottom=True)
        xs = np.arange(COLS[0], COLS[1] + 2, 3) * PX - PX / 2
        r.boxes(np.column_stack([xs, np.full(len(xs), Y), np.full(len(xs), zb - sg * 10)]), [[24, H, 215]], 0, bottom=True)
        r.boxes(np.column_stack([xs, np.full(len(xs), Y), np.full(len(xs), zb + sg * 99.5)]), [[3.0, H, 2.0]], 0, bottom=True)
        r.boxes([[X, Y, z - sg * 190]], [[L, H, 20]], 0, bottom=True)
        # cornice and foot with a line of light, cable trays over it
        r.boxes([[X, TOP_Y + 40, z - sg * 60]], [[L, 90, 330]], 0, bottom=True)
        r.boxes([[X, TOP_Y - 8, z + sg * 95]], [[L, 7, 7]], 1, bottom=True)
        r.boxes([[X, FLOOR_Y + 40, z - sg * 40]], [[L, 80, 260]], 0, bottom=True)
        r.boxes([[X, FLOOR_Y + 84, z + sg * 80]], [[L, 5, 5]], 1, bottom=True)
        for q in range(3):
            r.boxes([[X, TOP_Y + 260 + q * 120, z + sg * (240 + q * 150)]], [[L, 14, 130]], 0, bottom=True)
    # ribs of the roof: portals every three bays, a light line down the middle
    xr = np.arange(COLS[0], COLS[1] + 2, 6) * PX - PX / 2
    for x in xr:
        r.boxes([[x, TOP_Y + 760, AISLE / 2]], [[70, 90, AISLE + 500]], 0, bottom=True)
        for sg, z in ((1, 0.0), (-1, AISLE)):
            r.boxes([[x, TOP_Y + 400, z - sg * 20]], [[70, 760, 90]], 0, bottom=True)
            r.beams([[x, TOP_Y + 420, z]], [[x, TOP_Y + 730, z + sg * 620]], 46, 0)
    r.boxes([[X, TOP_Y + 700, AISLE / 2]], [[L, 24, 150]], 0, bottom=True)
    r.boxes([[X, TOP_Y + 686, AISLE / 2 - 50], [X, TOP_Y + 686, AISLE / 2 + 50]], [[L, 5, 9]], 1, bottom=True)
    r.boxes([[X, TOP_Y + 860, AISLE / 2]], [[L, 20, AISLE + 1200]], 0, bottom=True)
    obj('racks', r, [m['rack'], m['led']], c)
    fl = MB()
    fl.push([[x0 - 3000, FLOOR_Y, AISLE + 900], [x1 + 4000, FLOOR_Y, AISLE + 900], [x1 + 4000, FLOOR_Y, -900], [x0 - 3000, FLOOR_Y, -900]],
            [[0, 1, 2, 3]], 0)
    obj('hall_floor', fl, [m['floor']], c)
    gate(c, m, x1 + 600)
    lamps(c, X, L, x1)
    print('hall:', len(pts), 'cards')
    return c


def gate(coll, m, x):
    """The far end of the nave is a fan like ours, only larger: the hall stands inside a machine as well."""
    ax = bpy.data.objects.new('gate_axis', None)
    ax.location = (x + C.FAN_Z * GATE, MID_Y, AISLE / 2)
    ax.rotation_euler = (0, -math.pi / 2, 0)                     # the front of the fan looks down the nave
    ax.scale = (GATE,) * 3
    coll.objects.link(ax)
    me = bpy.data.objects['fan_main'].data.copy()
    for i, k in enumerate(('gblade', 'rimmetal', 'gatering', 'copper_x')):
        me.materials[i] = m[k]
    fan = bpy.data.objects.new('gate_fan', me)
    fan.parent = ax
    coll.objects.link(fan)
    fr = np.arange(1, C.END + 1)
    ang = 0.13 * 2 * math.pi * C.sec(fr)
    bake(fan, 'rotation_euler', fr, np.column_stack([ang * 0, ang * 0, ang]))
    w = MB()
    w.lathe(0, 0, [(45.6, 30.0), (45.6, 38.4), (47.0, 40.0), (110.0, 40.0)], 192, 0, smooth=False)
    w.lathe(0, 0, [(46.6, 40.1), (47.4, 40.1)], 192, 1, smooth=False)
    # the wall is a machine part: flange with bolts, ribs over and under the fan
    w.lathe(0, 0, [(48.4, 40.0), (48.4, 41.5), (48.9, 42.0), (52.6, 42.0), (53.1, 41.5), (53.1, 40.0)], 192, 2, smooth=False)
    for i in range(36):
        t = (i + 0.5) / 36 * 2 * math.pi
        w.cyl(50.75 * math.cos(t), 50.75 * math.sin(t), 42.0, 43.2, 0.72, 0.66, 6, 3, a0=t, smooth=False)
    for sg in (-1, 1):
        w.boxes([[0, sg * q, 41.2] for q in (57.5, 61.5, 65.5, 69.5, 73.5)], [[96, 1.5, 2.4]], 2)
        w.boxes([[k, sg * 65.5, 41.8] for k in (-33, 0, 33)], [[2.2, 19, 3.6]], 2)
    pl = obj('gate_wall', w, [m['rack'], m['gatering'], m['bracket'], m['rimmetal']], coll)
    pl.parent = ax
    d = MB()
    d.cyl(0, 0, 6.0, 6.1, 60.0, 60.0, 96, 0)
    dk = obj('gate_light', d, [m['far']], coll)
    dk.parent = ax


def on_screen(sc, path):
    """Where the big fan stands in the picture, frame by frame; the finishing needs it for the light in the air (grade.shafts)."""
    import json
    from bpy_extras.object_utils import world_to_camera_view as wv
    from mathutils import Vector
    g, Q, now = bpy.data.objects['gate_fan'], {}, sc.frame_current
    for f in range(C.HALL_FROM, C.LAST + 1):
        sc.frame_set(f)
        o, cam = g.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world, sc.camera
        c = o @ Vector((0, 0, C.FAN_Z))
        a, b = wv(sc, cam, c), wv(sc, cam, c + Vector((0, C.FAN_R * GATE, 0)))
        if a.z > 0 and abs(a.x - 0.5) < 1.5:
            Q[f] = [round(a.x, 6), round(1 - a.y, 6), round(abs(b.y - a.y) * sc.render.resolution_y / sc.render.resolution_x, 6)]
    sc.frame_set(now)
    json.dump(Q, open(path, 'w', encoding='utf-8'))
    print('hall: the big fan is in the picture from frame', min(f for f, q in Q.items() if q[0] - 1.05 * q[2] < 1.0))


def lamps(coll, X, L, x1):
    """Light of the hall: a line under the roof that draws the edges of the cards, a weak fill from the other wall, the glow of the gate."""
    from stage import area
    f = np.arange(1, C.END + 1)
    t = C.sec(f)
    up = smooth(t, C_T0, C_T0 + 2.0)
    line = 1.7 * smooth(t, C_T0, C_T0 + 1.1) - 0.95 * smooth(t, C_T0 + 1.8, C_T0 + 3.0)
    lit = collection('NAVE_RECEIVERS', coll)                      # not the floor: no mirror image of the lamps on it
    for n in ('cards', 'racks', 'gate_wall', 'gate_fan'):
        lit.objects.link(bpy.data.objects[n])
    for z in (AISLE * 0.36, AISLE * 0.64):
        ob = area(coll, 'nave_line', (X, TOP_Y + 560, z), (X, FLOOR_Y, z), L, 1.0, (0.62, 0.82, 1.0), size_y=90)
        ob.rotation_euler = (-math.pi / 2, 0, 0)                 # shines down the walls
        bake(ob.data, 'energy', f, 1.0e9 * line)
        ob.light_linking.receiver_collection = lit
    for sg in (-1, 1):
        ob = area(coll, 'nave_fill', (X, MID_Y, AISLE / 2), (X, MID_Y, 0), L, 1.0, (0.16, 0.50, 1.0), size_y=4200)
        ob.rotation_euler = (0, 0 if sg > 0 else math.pi, 0)
        ob.visible_glossy = False
        bake(ob.data, 'energy', f, 3.0e8 * up)
    # one softbox from the hall's side gives the blades their shape; it lights nothing else
    only = collection('GATE_RECEIVERS', coll)
    only.objects.link(bpy.data.objects['gate_fan'])
    ob = area(coll, 'gate_shape', (x1 - 2400, MID_Y + 2300, AISLE / 2 - 1500), (x1 + 2400, MID_Y, AISLE / 2), 1500, 1.0, (0.55, 0.78, 1.0))
    ob.light_linking.receiver_collection = only
    ob.visible_glossy = True
    bake(ob.data, 'energy', f, GATE_SHAPE * (0.09 * up + 0.91 * smooth(t, T_GATE, T_GATE + 0.8)))
    ob = area(coll, 'gate_glow', (x1 - 200, MID_Y, AISLE / 2), (0, MID_Y, AISLE / 2), 3600, 1.0, (0.30, 0.68, 1.0), 'DISK')
    ob.visible_glossy = False
    bake(ob.data, 'energy', f, 2.2e9 * smooth(t, T_GATE, T_GATE + 0.8))


def ng_scatter_whole(name, coll, protos, pts, rot):
    """Instance the whole collection on every point."""
    ob = scatter(name, coll, protos, pts, None, rot)
    ng = ob.modifiers[0].node_group
    for nd in ng.nodes:
        if nd.bl_idname == 'GeometryNodeCollectionInfo':
            nd.inputs['Separate Children'].default_value = False
            nd.inputs['Reset Children'].default_value = False
        if nd.bl_idname == 'GeometryNodeInstanceOnPoints':
            nd.inputs['Pick Instance'].default_value = False
    return ob
