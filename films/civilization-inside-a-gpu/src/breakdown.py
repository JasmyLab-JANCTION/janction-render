# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Pictures of how the film is made, from the scene files of the film (the files are not changed).

  blender -b ../blend/civ_core.blend -P breakdown.py -- mode [frames=75,165,345] [size=3840x2160] [save=out.blend] [preview=job.json]

  clay       every surface in one grey material, light only from the shape (ambient occlusion that follows the distance to the camera)
  wire       the triangles themselves
  parts      one colour per system of the city
  exploded   the card taken apart along its axis, in its real materials
  lights     one frame three times: the city only / + the light it throws on the fins / + the lamp above the fan (the film adds the air)

frames= puts single moments of the film one after another (1, 2, 3 ..), so that one render job draws them all.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

import kit
from kit import SH

GHOSTS = ('sky_sheet',)                                      # sheets that only exist for the light


def material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    return m, SH(nt)


def finish(s, shader):
    out = s.n('ShaderNodeOutputMaterial')
    s.nt.links.new(shader, out.inputs[0])


def shape(s):
    """0..1: how open a point is, and how it faces the light. The radius of the occlusion follows the distance, so it works from die to card."""
    cam = s.n('ShaderNodeCameraData').outputs['View Distance']
    ao = s.n('ShaderNodeAmbientOcclusion')
    ao.samples = 8
    s.put(ao.inputs['Distance'], s.mul(cam, 0.055))
    g = s.n('ShaderNodeNewGeometry')
    L = np.array([-0.45, -0.55, 0.70])
    d = s.v('DOT_PRODUCT', g.outputs['Normal'], tuple(L / np.linalg.norm(L)))
    return s.mul(s.pow(ao.outputs['AO'], 1.35), s.add(0.52, s.mul(d, 0.48))), cam


def clay():
    m, s = material('CLAY')
    v, _ = shape(s)
    finish(s, s.emission(s.cmix((0.010, 0.012, 0.016), (0.62, 0.60, 0.57), v), 1.0))
    return m


def wire():
    m, s = material('WIRE')
    v, cam = shape(s)
    w = s.n('ShaderNodeWireframe')
    w.use_pixel_size = True
    w.inputs[0].default_value = 0.75
    base = s.cmix((0.0015, 0.0030, 0.0060), (0.012, 0.030, 0.055), v)
    line = s.cscale((0.22, 0.72, 1.0), s.add(0.10, s.mul(v, 0.85)))
    finish(s, s.emission(s.cmix(base, line, w.outputs[0]), 1.0))
    return m


COL = {'buildings': (.10, .42, .80), 'spire': (.85, .92, 1.0), 'mem': (1.0, .42, .08), 'wires': (1.0, .60, .14), 'roads': (.04, .75, .85),
       'power': (.95, .22, .10), 'fins': (.36, .40, .47), 'pipes': (.80, .30, .12), 'fan': (.30, .26, .62), 'card': (.20, .22, .25), 'base': (.10, .11, .13)}


def part_of(n):
    for k, v in (('buildings', 'buildings'), ('spire', 'spire'), ('job', 'spire'), ('mem', 'mem'), ('wires', 'wires'), ('trunk', 'roads'), ('road', 'roads'), ('bus', 'roads'),
                 ('courier', 'roads'), ('clock', 'roads'), ('component', 'power'), ('fins', 'fins'), ('fin_', 'fins'), ('heatpipes', 'pipes'), ('fan', 'fan')):
        if n.startswith(k):
            return v
    return 'base' if n in ('ground', 'package', 'pcb_well', 'die_edge', 'mem_base') else 'card'


def parts():
    m, s = material('PARTS')
    v, _ = shape(s)
    c = s.n('ShaderNodeObjectInfo').outputs['Color']
    finish(s, s.emission(s.cmix((0.004, 0.005, 0.007), c, v), 1.0))
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.color = (*COL[part_of(o.name)], 1)
    return m


def retime(F, h=0.3):
    """Frame k of the scene becomes frame F[k-1] of the film. Two keys around every frame keep its motion blur."""
    D = bpy.data
    trees = [m.node_tree for m in D.materials if m.node_tree] + [w.node_tree for w in D.worlds if w.node_tree]
    for b in [*D.objects, *D.cameras, *D.lights, *D.node_groups, *D.materials, *trees]:
        if not b.animation_data or not b.animation_data.action:
            continue
        for fc in kit.curves(b):
            co = [(k + e, fc.evaluate(f + e)) for k, f in enumerate(F, 1) for e in (-h, h)]
            fc.keyframe_points.clear()
            fc.keyframe_points.add(len(co))
            fc.keyframe_points.foreach_set('co', np.array(co, np.float32).ravel())
            fc.keyframe_points.foreach_set('interpolation', np.full(len(co), 1, np.int32))
            fc.update()
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, len(F)


def gate(idb, path, on):
    """Multiplies an animated value with on[k-1] at frame k."""
    fc = kit.curves(idb).find(path)
    n = len(fc.keyframe_points)
    co = np.empty(2 * n, np.float32)
    fc.keyframe_points.foreach_get('co', co)
    co[1::2] *= np.array(on, np.float32)[np.round(co[0::2]).astype(int) - 1]
    fc.keyframe_points.foreach_set('co', co)
    fc.update()


def lights(f):
    """The light of one frame, one source more in every picture."""
    retime([f, f, f])
    ng = bpy.data.node_groups['CLOCK']
    gate(ng, 'nodes["KEY"].outputs[0].default_value', (0, 0, 1))
    gate(ng, 'nodes["FOG"].outputs[0].default_value', (0, 0, 0))
    gate(bpy.context.scene.world.node_tree, 'nodes["LEVEL"].outputs[0].default_value', (0, 0, 1))
    for o in bpy.data.objects:
        if o.type == 'LIGHT':
            gate(o.data, 'energy', (0, 1, 1) if o.name.startswith('up_') else (0, 0, 1) if o.name.startswith(('key', 'ridge')) else (0, 0, 0))


LIFT = [  # how far each group moves along the axis of the card, in mm
    (168.0, lambda n, c: c == 'CARD' and not n.startswith(('pcb', 'backplate', 'contacts', 'socket', 'bracket', 'heatpipes', 'fins', 'fan_side'))),
    (168.0, lambda n, c: n.startswith('fan_side')),
    (104.0, lambda n, c: n == 'fan_main'),
    (38.0, lambda n, c: n.startswith(('fins', 'fin_', 'heatpipes', 'slit'))),
    (-46.0, lambda n, c: n.startswith(('pcb', 'backplate', 'contacts', 'socket', 'bracket', 'components')) and n != 'backplate'),
    (-84.0, lambda n, c: n == 'backplate'),
]


def lifts():
    """(object, distance) of everything that moves when the card is taken apart; the city itself stays where it is."""
    where = {o.name: c.name for c in bpy.data.collections if c.name in ('CARD', 'WELL', 'CITY') for o in c.objects}
    for o in list(bpy.data.objects):
        for dz, test in LIFT:
            if o.name in where and test(o.name, where[o.name]):
                yield o, dz
                break


def exploded():
    for o, dz in lifts():
        o.location.z += dz


def main():
    a = sys.argv[sys.argv.index('--') + 1:]
    mode, opt = a[0], dict(q.split('=', 1) for q in a[1:])
    sc = bpy.context.scene
    vl = sc.view_layers[0]
    if mode in ('clay', 'wire', 'parts'):
        vl.material_override = globals()[mode]()
        for n in GHOSTS:
            if n in bpy.data.objects:
                bpy.data.objects[n].hide_render = True
        for o in bpy.data.objects:
            if o.type == 'LIGHT':
                o.hide_render = True
        kit.curves(sc.world.node_tree).clear()
        sc.world.node_tree.nodes['LEVEL'].outputs[0].default_value = 0.0
        for c in bpy.data.cameras:
            c.dof.use_dof = False
        sc.cycles.use_denoising = mode != 'wire'
        sc.cycles.samples = 96
        sc.cycles.adaptive_threshold = 0.01
        sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
        sc.cycles.max_bounces = 0
    elif mode == 'exploded':
        exploded()
    F = [int(q) for q in opt['frames'].split(',')] if 'frames' in opt else None
    if mode == 'lights':
        lights(F[0] if F else 345)
    elif F:
        retime(F)
        sc.render.use_motion_blur = False                    # stills
    if 'size' in opt:
        sc.render.resolution_x, sc.render.resolution_y = (int(q) for q in opt['size'].split('x'))
    if 'save' in opt:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(opt['save']), copy=True, compress=True)
        print('SAVED', opt['save'])
    if 'preview' in opt:
        import preview
        import stage
        stage.use_gpu()
        preview.run(sc, json.load(open(opt['preview'])))


if __name__ == '__main__':
    main()
