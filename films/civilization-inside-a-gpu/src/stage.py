# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""World, lamps and render settings."""
import math

import bpy
import numpy as np
from mathutils import Vector

import config as C
import materials as M
from kit import MB, SH, bake, obj, smooth


def frames():
    f = np.arange(1, C.END + 1)
    return f, C.sec(f)


def sky(sc):
    """What the city sees through the eye of the fan: a soft studio sky, bright towards the key light. Below the horizon it is black."""
    w = bpy.data.worlds.new('sky')
    sc.world = w
    w.use_nodes = True
    s = SH(w.node_tree)
    d = s.cscale(s.n('ShaderNodeNewGeometry').outputs['Incoming'], -1.0)
    L = Vector(C.KEY_POS).normalized()
    c = s.v('DOT_PRODUCT', d, tuple(L))
    k = s.step(c, 0.70, 1.0)
    z = s.xyz(d)[2]
    base = s.cmix((0.0010, 0.0016, 0.0028), (0.018, 0.045, 0.095), s.step(z, 0.0, 1.0))
    col = s.v('ADD', base, s.cscale((0.55, 0.78, 1.0), s.mul(s.pow(k, 2.6), 0.85)))
    cam = s.n('ShaderNodeLightPath').outputs['Is Camera Ray']
    bg = s.n('ShaderNodeBackground')
    s.put(bg.inputs[0], s.cmix((0.010, 0.020, 0.040), col, cam))
    lv = s.n('ShaderNodeValue', name='LEVEL')
    f, t = frames()
    inside = smooth(t, 3.0, 3.9) * (1 - smooth(t, 20.4, 21.4))
    bake(w.node_tree, 'nodes["LEVEL"].outputs[0].default_value', f, 0.12 + 0.88 * inside)
    s.put(bg.inputs[1], lv.outputs[0])
    out = s.n('ShaderNodeOutputWorld')
    w.node_tree.links.new(bg.outputs[0], out.inputs[0])
    return w


def sky_sheet(coll):
    """What the city sees through the eye of the fan: a dark studio whose softbox is the sun. Seen from below only, by camera rays only."""
    m, s = M.new('sky_sheet')
    g = s.n('ShaderNodeNewGeometry')
    P = g.outputs['Position']
    d = s.cscale(g.outputs['Incoming'], -1.0)
    dx, dy, dz = s.xyz(d)
    px, py, pz = s.xyz(P)
    k = s.div(s.sub(C.KEY_POS[2], pz), s.m('MAXIMUM', dz, 0.05))
    qx = s.sub(s.add(px, s.mul(dx, k)), C.KEY_POS[0])
    qy = s.sub(s.add(py, s.mul(dy, k)), C.KEY_POS[1])

    def box(cx, cy, hx, hy, rot, rad, soft):
        c, n = math.cos(rot), math.sin(rot)
        u = s.add(s.mul(s.sub(qx, cx), c), s.mul(s.sub(qy, cy), n))
        v = s.sub(s.mul(s.sub(qy, cy), c), s.mul(s.sub(qx, cx), n))
        a = s.m('MAXIMUM', s.sub(s.m('ABSOLUTE', u), hx - rad), 0.0)
        b = s.m('MAXIMUM', s.sub(s.m('ABSOLUTE', v), hy - rad), 0.0)
        return s.inv(s.step(s.m('SQRT', s.add(s.mul(a, a), s.mul(b, b))), rad - soft, rad + soft)), u, v

    sun, u, v = box(0, 0, 29, 15, 0.55, 5.0, 0.8)
    strip, _, _ = box(-190, 75, 215, 11, 0.10, 4.0, 1.0)
    r = s.m('SQRT', s.add(s.mul(qx, qx), s.mul(qy, qy)))
    # a real softbox: the lamp shines through the cloth in the middle, the cloth falls off to its edges, an egg crate in front of it
    lamp = s.exp(s.mul(s.add(s.pow(s.div(s.m('ABSOLUTE', u), 15.0), 2.0), s.pow(s.div(s.m('ABSOLUTE', v), 8.0), 2.0)), -1.0))
    crate = s.mul(s.band(s.fract(s.add(s.div(u, 4.83), 0.5)), 0.06, 0.94, 0.03), s.band(s.fract(s.add(s.div(v, 5.0), 0.5)), 0.06, 0.94, 0.03))
    cloth = s.mul(s.add(0.55, s.mul(lamp, 9.0)), s.lerp(0.45, 1.0, crate))
    col = s.v('ADD', (0.0045, 0.0125, 0.0280), s.cscale(s.cmix((0.52, 0.76, 1.0), (0.90, 0.97, 1.0), lamp), s.mul(sun, cloth)))
    col = s.v('ADD', col, s.cscale((0.62, 0.82, 1.0), s.mul(strip, C.SKY_STRIP)))
    col = s.v('ADD', col, s.cscale((0.22, 0.52, 1.0), s.add(s.mul(s.exp(s.div(r, -34.0)), 0.55), s.mul(s.exp(s.div(r, -150.0)), 0.085))))
    # behind the blades the sky is lighter, so that they stand against it
    col = s.v('ADD', col, s.cscale((0.16, 0.42, 0.85), s.mul(s.inv(s.step(dz, 0.62, 0.93)), 0.20)))
    col = s.cscale(col, s.add(0.25, s.mul(M.clk(s, 'KEY'), 1.2)))
    f = s.group(M.fog_group())
    em = s.addsh(s.mixsh(s.emission(col, 1.0), None, f.outputs['Fac']), s.emission(f.outputs['Color'], 1.0))
    out = s.n('ShaderNodeOutputMaterial')
    clear = s.n('ShaderNodeBsdfTransparent').outputs[0]
    s.nt.links.new(s.mixsh(em, clear, g.outputs['Backfacing']), out.inputs[0])
    mb, q = MB(), 62.0
    mb.push([[-q, -q, 52.0], [-q, q, 52.0], [q, q, 52.0], [q, -q, 52.0]], [[0, 1, 2, 3]], 0)     # faces down
    ob = obj('sky_sheet', mb, [m], coll)
    ob.visible_diffuse = ob.visible_glossy = ob.visible_transmission = ob.visible_volume_scatter = ob.visible_shadow = False
    return ob


def area(coll, name, loc, tgt, size, power, col=(1, 1, 1), shape='RECTANGLE', size_y=None, spread=None):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.shape = shape
    ld.size = size
    if size_y:
        ld.size_y = size_y
    ld.energy = power
    ld.color = col
    if spread:
        ld.spread = math.radians(spread)
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    ob.rotation_euler = (Vector(loc) - Vector(tgt)).to_track_quat('Z', 'Y').to_euler()
    ob.visible_camera = False
    coll.objects.link(ob)
    return ob


def key(coll, receivers=None):
    """The lamp above the card. It only lights what is inside the well; the fan still casts its shadow."""
    f, t = frames()
    # broad and faint: draws the blades' shadows over the whole well
    ob = area(coll, 'key_wide', C.KEY_POS, (0, 0, 0), 34, 1.0, (0.66, 0.83, 1.0), 'DISK')
    bake(ob.data, 'energy', f, 0.55e6 * C.key_level(t))
    # narrow spot on the core; its edge is chopped by the blades
    ld = bpy.data.lights.new('key_spot', 'SPOT')
    d = (Vector(C.KEY_POS) - Vector(C.KEY_AIM)).length
    ld.spot_size = 2 * math.atan(C.BEAM[1] / d)
    ld.spot_blend = 0.75
    ld.shadow_soft_size = 9.0
    ld.color = (0.74, 0.87, 1.0)
    sp = bpy.data.objects.new('key_spot', ld)
    sp.location = C.KEY_POS
    sp.rotation_euler = (Vector(C.KEY_POS) - Vector(C.KEY_AIM)).to_track_quat('Z', 'Y').to_euler()
    sp.visible_camera = False
    coll.objects.link(sp)
    bake(ld, 'energy', f, 2.4e6 * C.key_level(t))
    if receivers is not None:
        ob.light_linking.receiver_collection = receivers
        sp.light_linking.receiver_collection = receivers
    return ob


def valley(coll, receivers):
    """Light of the running city on the fins and on the underside of the fan. It only touches those, so the streets keep their own light."""
    f, t = frames()
    on = smooth(t, C.T_BOOT + 0.3, C.T_BOOT + 3.0)
    for nm, loc, r, col, e, floor in (('up_die', (0, 0, 5.0), 5.0, (0.10, 0.55, 1.0), 15000.0, 0.02),
                                      ('up_mem_n', (0, 15.0, 3.0), 3.0, (1.0, 0.42, 0.11), 3200.0, 0.05),
                                      ('up_mem_s', (0, -15.0, 3.0), 3.0, (1.0, 0.42, 0.11), 3200.0, 0.05)):
        ld = bpy.data.lights.new(nm, 'POINT')
        ld.shadow_soft_size = r
        ld.color = col
        ob = bpy.data.objects.new(nm, ld)
        ob.location = loc
        ob.visible_camera = False
        coll.objects.link(ob)
        bake(ld, 'energy', f, e * (floor + on) * (1 - 0.75 * smooth(t, 17.9, 19.6)))
        ob.light_linking.receiver_collection = receivers
    # moonlight on the ridges: comes down from the rim of the fan
    ob = area(coll, 'ridge', (0, 0, 39.0), (0, 0, 0), 62, 1.0, (0.55, 0.76, 1.0), 'DISK')
    bake(ob.data, 'energy', f, 5200.0 * (1 - 0.55 * smooth(t, 12.5, 15.0)) * (1 - smooth(t, 20.0, 21.0) * 0.6))
    ob.light_linking.receiver_collection = receivers


def studio(coll):
    """Black studio for the outside of the card: long soft strips that draw its edges. Off while we are in the city."""
    f, t = frames()
    first = 1 - smooth(t, 3.2, 4.0)
    last = smooth(t, 20.3, 21.2) * (1 - 0.75 * smooth(t, 23.0, 24.4))
    L = {}

    def put(name, loc, tgt, size, sy, col, a, b, shape=None):
        ob = area(coll, name, loc, tgt, size, 1.0, col, size_y=sy)
        bake(ob.data, 'energy', f, a * first * (shape if shape is not None else 1.0) + b * last)
        L[name] = ob
        return ob

    put('st_back', (60, 360, 150), (0, 20, 30), 560, 36, (0.52, 0.76, 1.0), 3.4e6, 2.2e6, smooth(t, 0.0, 1.1))
    put('st_top', (-80, 170, 360), (0, 0, 40), 460, 60, (0.78, 0.89, 1.0), 0.34e6, 2.3e6, smooth(t, 0.5, 2.4))
    put('st_side', (-380, -80, 120), (-60, 0, 30), 240, 40, (1.0, 0.66, 0.40), 1.1e6, 1.0e6, smooth(t, 0.2, 1.6))
    put('st_front', (120, -330, 170), (0, -20, 25), 360, 40, (0.60, 0.80, 1.0), 0.30e6, 0.8e6)
    # a strip that travels along the card and uncovers it
    ob = put('st_sweep', (0, 40, 230), (0, 0, 40), 34, 300, (0.85, 0.94, 1.0), 0.95e6, 0.0, 1 - smooth(t, 2.0, 2.9))
    x = -330 + 560 * smooth(t, -0.25, 2.5)
    bake(ob, 'location', f, np.column_stack([x, np.full_like(x, 40.0), np.full_like(x, 215.0)]))
    return L


def settings(sc, w=3840, h=2160, spp=128, gpu=True):
    r, c = sc.render, sc.cycles
    r.engine = 'CYCLES'
    c.device = 'GPU'
    c.samples = spp
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.01
    c.adaptive_min_samples = 24
    c.use_denoising = True
    c.denoiser = 'OPENIMAGEDENOISE'
    c.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    c.denoising_prefilter = 'ACCURATE'
    c.denoising_use_gpu = True
    c.sampling_pattern = 'BLUE_NOISE'
    c.seed = C.SEED % 2147483647
    c.use_animated_seed = True
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = 7, 2, 4
    c.transmission_bounces, c.volume_bounces, c.transparent_max_bounces = 2, 0, 4
    c.sample_clamp_direct = 0
    c.sample_clamp_indirect = 5.0
    c.blur_glossy = 0.6
    c.caustics_reflective = c.caustics_refractive = False
    c.use_light_tree = True
    c.pixel_filter_type = 'BLACKMAN_HARRIS'
    c.filter_width = 1.5
    r.use_motion_blur = True
    r.motion_blur_shutter = 0.5
    r.motion_blur_position = 'CENTER'
    r.use_persistent_data = True
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.fps = C.FPS
    r.film_transparent = False
    sc.frame_start, sc.frame_end = 1, C.LAST
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.view_settings.exposure = 0
    sc.unit_settings.scale_length = 1.0
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    if gpu:
        use_gpu()


def use_gpu():
    """The devices belong to the user preferences, not to the .blend: needed for local previews only."""
    pr = bpy.context.preferences.addons['cycles'].preferences
    try:
        pr.compute_device_type = 'OPTIX'
        pr.get_devices()
        for d in pr.devices:
            d.use = d.type == 'OPTIX'
    except Exception as e:
        print('no OptiX here:', e)
