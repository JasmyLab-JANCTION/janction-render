# SPDX-License-Identifier: MIT
# Copyright (c) 2026 JasmyLab Inc. - CIVILIZATION INSIDE A GPU
"""Mesh, shader-node and animation helpers. Everything is generated from numpy arrays; no external assets.

World scale: 1 Blender unit = 1 mm of the GPU (and about 1 km as seen by the city on the die).
"""
import math

import bpy
import numpy as np

# --------------------------------------------------------------------------- mesh builder

_BOX_Q = np.array([[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]])
_BOX_S = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], float)


def _chamfer_template():
    """24 vertices (3 per corner), 6 + 12 quads and 8 triangles, wound outwards."""
    vid = {}
    sign, inset = [], []
    for ci, s in enumerate(_BOX_S):
        for ax in range(3):
            vid[(ci, ax)] = len(sign)
            sign.append(s)
            i = np.ones(3)
            i[ax] = 0
            inset.append(-s * i)
    sign, inset = np.array(sign), np.array(inset)
    pos = sign + inset * 0.2

    def orient(f):
        p = pos[f]
        n = np.cross(p[1] - p[0], p[2] - p[0])
        return f if np.dot(n, p.mean(0)) > 0 else f[::-1]

    quads, tris = [], []
    for ax in range(3):
        for sg in (-1, 1):
            cs = [c for c in range(8) if _BOX_S[c][ax] == sg]
            o = [a for a in range(3) if a != ax]
            cs.sort(key=lambda c: math.atan2(_BOX_S[c][o[1]], _BOX_S[c][o[0]]))
            quads.append(orient([vid[(c, ax)] for c in cs]))
    for ax in range(3):
        o = [a for a in range(3) if a != ax]
        for s0 in (-1, 1):
            for s1 in (-1, 1):
                lo = [c for c in range(8) if _BOX_S[c][o[0]] == s0 and _BOX_S[c][o[1]] == s1 and _BOX_S[c][ax] == -1][0]
                hi = [c for c in range(8) if _BOX_S[c][o[0]] == s0 and _BOX_S[c][o[1]] == s1 and _BOX_S[c][ax] == 1][0]
                quads.append(orient([vid[(lo, o[0])], vid[(hi, o[0])], vid[(hi, o[1])], vid[(lo, o[1])]]))
    for c in range(8):
        tris.append(orient([vid[(c, 0)], vid[(c, 1)], vid[(c, 2)]]))
    return sign, inset, np.array(quads), np.array(tris)


_CH_S, _CH_I, _CH_Q, _CH_T = _chamfer_template()


class MB:
    """Accumulates vertices and faces, then writes one mesh with material indices and world-scale UVs."""

    def __init__(self):
        self.V, self.F, self.nv = [], [], 0

    def push(self, V, F, m=0, smooth=False, uv=None):
        V = np.asarray(V, float).reshape(-1, 3)
        F = np.asarray(F, np.int64)
        if len(F) == 0:
            return
        m = np.broadcast_to(np.asarray(m, np.int32), (len(F),)).copy()
        self.V.append(V)
        self.F.append((F + self.nv, m, smooth, uv))
        self.nv += len(V)

    # boxes: c = centres (N,3), s = full sizes (N,3), rz = rotation about z, ch = chamfer
    def boxes(self, c, s, m=0, rz=None, ch=0.0, bottom=False):
        c = np.atleast_2d(np.asarray(c, float))
        s = np.atleast_2d(np.asarray(s, float))
        n = max(len(c), len(s))
        c = np.broadcast_to(c, (n, 3))
        h = np.broadcast_to(s, (n, 3)) / 2
        m = np.broadcast_to(np.asarray(m, np.int32), (n,))
        if np.max(ch) > 0:
            k = np.minimum(np.broadcast_to(np.asarray(ch, float), (n,)), h.min(1) * 0.45)
            P = _CH_S[None] * h[:, None] + _CH_I[None] * k[:, None, None]
            Q, T, nvb = _CH_Q, _CH_T, 24
        else:
            P = _BOX_S[None] * h[:, None]
            Q, T, nvb = (_BOX_Q if bottom else _BOX_Q[1:]), None, 8
        if rz is not None:
            a = np.broadcast_to(np.asarray(rz, float), (n,))[:, None]
            x, y = P[..., 0].copy(), P[..., 1].copy()
            P[..., 0] = x * np.cos(a) - y * np.sin(a)
            P[..., 1] = x * np.sin(a) + y * np.cos(a)
        P = P + c[:, None]
        off = (np.arange(n) * nvb)[:, None, None]
        base = self.nv
        self.V.append(P.reshape(-1, 3))
        self.nv += n * nvb
        self.F.append(((Q[None] + off).reshape(-1, 4) + base, np.repeat(m, len(Q)), False, None))
        if T is not None:
            self.F.append(((T[None] + off).reshape(-1, 3) + base, np.repeat(m, len(T)), False, None))

    def box(self, x, y, z0, sx, sy, sz, m=0, ch=0.0, rz=None):
        """One box standing on z0."""
        self.boxes([[x, y, z0 + sz / 2]], [[sx, sy, sz]], m, rz, ch)

    def grid(self, P, m=0, cu=False, cv=False, smooth=True, uv=None, flip=False):
        """Surface through a (M,N,3) grid of points; cu/cv close the directions."""
        P = np.asarray(P, float)
        M, N = P.shape[:2]
        i = np.arange(M if cu else M - 1)
        j = np.arange(N if cv else N - 1)
        I, J = np.meshgrid(i, j, indexing='ij')
        I2, J2 = (I + 1) % M, (J + 1) % N
        F = np.stack([I * N + J, I2 * N + J, I2 * N + J2, I * N + J2], -1).reshape(-1, 4)
        if flip:
            F = F[:, ::-1]
        U = None
        if uv is not None:
            uv = np.asarray(uv, float)          # (M or M+1, N or N+1, 2)
            U = np.stack([uv[I, J], uv[I + 1, J], uv[I + 1, J + 1], uv[I, J + 1]], 2).reshape(-1, 4, 2)
            if flip:
                U = U[:, ::-1]
        self.push(P.reshape(-1, 3), F, m, smooth, U)

    def cyl(self, x, y, z0, z1, r0, r1=None, seg=24, m=0, cap=True, mcap=None, a0=0.0, smooth=True):
        r1 = r0 if r1 is None else r1
        a = a0 + np.arange(seg) / seg * 2 * math.pi
        ring = np.stack([np.cos(a), np.sin(a)], 1)
        lo = np.column_stack([x + r0 * ring[:, 0], y + r0 * ring[:, 1], np.full(seg, z0)])
        hi = np.column_stack([x + r1 * ring[:, 0], y + r1 * ring[:, 1], np.full(seg, z1)])
        u = np.arange(seg + 1) / seg * 2 * math.pi * max(r0, r1)
        uv = np.stack([np.column_stack([u, np.full(seg + 1, z0)]), np.column_stack([u, np.full(seg + 1, z1)])], 1)
        self.grid(np.stack([lo, hi], 1), m, cu=True, smooth=smooth, uv=uv)
        if cap:
            self.push(np.vstack([hi, [[x, y, z1]]]),
                      np.column_stack([np.arange(seg), (np.arange(seg) + 1) % seg, np.full(seg, seg)]),
                      m if mcap is None else mcap)

    def lathe(self, x, y, prof, seg=48, m=0, smooth=True, closed=False, ms=None):
        """Profile [(r,z),...] turned about z. ms: one material per profile segment."""
        prof = np.asarray(prof, float)
        a = np.arange(seg) / seg * 2 * math.pi
        P = np.stack([x + np.cos(a)[:, None] * prof[None, :, 0], y + np.sin(a)[:, None] * prof[None, :, 0],
                      np.broadcast_to(prof[None, :, 1], (seg, len(prof)))], -1)
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))])
        if closed:
            L = np.append(L, L[-1] + np.linalg.norm(prof[-1] - prof[0]))
        u = np.arange(seg + 1) / seg * 2 * math.pi * prof[:, 0].max()
        uv = np.stack(np.meshgrid(u, L, indexing='ij'), -1)
        n0 = len(self.F)
        self.grid(P, m, cu=True, cv=closed, smooth=smooth, uv=uv)
        if ms is not None:
            F, mm, sm, U = self.F[n0]
            k = len(prof) if closed else len(prof) - 1
            self.F[n0] = (F, np.tile(np.asarray(ms, np.int32), seg)[:seg * k], sm, U)

    def tube(self, path, r, seg=10, m=0, cap=False):
        """Round pipe along a polyline (N,3); UV u runs along the length."""
        P = np.asarray(path, float)
        T = np.gradient(P, axis=0)
        T /= np.linalg.norm(T, axis=1)[:, None] + 1e-12
        up = np.array([0, 0, 1.0]) if abs(T[0][2]) < 0.9 else np.array([1.0, 0, 0])
        N = np.zeros_like(P)
        n = up - T[0] * np.dot(up, T[0])
        N[0] = n / np.linalg.norm(n)
        for i in range(1, len(P)):
            n = N[i - 1] - T[i] * np.dot(N[i - 1], T[i])
            N[i] = n / (np.linalg.norm(n) + 1e-12)
        B = np.cross(T, N)
        a = np.arange(seg) / seg * 2 * math.pi
        r = np.broadcast_to(np.asarray(r, float), (len(P),))[:, None, None]
        S = P[:, None] + r * (np.cos(a)[None, :, None] * N[:, None] + np.sin(a)[None, :, None] * B[:, None])
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        uv = np.stack(np.meshgrid(L, np.arange(seg + 1) / seg, indexing='ij'), -1)
        self.grid(S, m, cv=True, smooth=True, uv=uv, flip=True)
        if cap:
            for S1, fl in ((S[0], False), (S[-1], True)):
                f = np.arange(seg)
                self.push(np.vstack([S1, [S1.mean(0)]]),
                          np.column_stack([f, (f + 1) % seg, np.full(seg, seg)])[:, ::(1 if fl else -1)], m)

    def beams(self, A, B, w, m=0):
        """Square bars from A[i] to B[i], width w."""
        A, B = np.atleast_2d(np.asarray(A, float)), np.atleast_2d(np.asarray(B, float))
        D = B - A
        L = np.linalg.norm(D, axis=1, keepdims=True) + 1e-12
        T = D / L
        up = np.where(np.abs(T[:, 2:3]) < 0.95, np.array([[0, 0, 1.0]]), np.array([[1.0, 0, 0]]))
        X = np.cross(T, up)
        X /= np.linalg.norm(X, axis=1, keepdims=True)
        Y = np.cross(X, T)
        w = np.broadcast_to(np.asarray(w, float), (len(A),))[:, None] / 2
        c = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        P = np.stack([A + X * w * a + Y * w * b for a, b in c] + [B + X * w * a + Y * w * b for a, b in c], 1)
        q = np.array([[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]])[:, ::-1]
        F = (q[None] + (np.arange(len(A)) * 8)[:, None, None]).reshape(-1, 4)
        self.push(P.reshape(-1, 3), F, m)

    def ribbon(self, path, w, t, m=0, mtop=None, lane=0.0):
        """Flat strip (road, trace) along an (N,3) polyline: width w, thickness t. Top UV = (length, across -1..1 + lane)."""
        P = np.asarray(path, float)
        T = np.gradient(P, axis=0)
        T[:, 2] = 0
        T /= np.linalg.norm(T, axis=1)[:, None] + 1e-12
        S = np.column_stack([-T[:, 1], T[:, 0], np.zeros(len(P))]) * (w / 2)
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        a, b = P - S, P + S
        dn = np.array([0, 0, t])
        uv = np.stack([np.column_stack([L, np.full(len(P), -1 + lane)]), np.column_stack([L, np.full(len(P), 1 + lane)])], 1)
        self.grid(np.stack([a, b], 1), m if mtop is None else mtop, smooth=False, uv=uv, flip=False)
        self.grid(np.stack([b, b - dn], 1), m, smooth=False)
        self.grid(np.stack([a - dn, a], 1), m, smooth=False)
        self.grid(np.stack([b - dn, a - dn], 1), m, smooth=False)

    def merge(self, other, loc=(0, 0, 0), rz=0.0, s=1.0):
        c, q = math.cos(rz), math.sin(rz)
        base = self.nv
        for V in other.V:
            W = V * s
            self.V.append(np.column_stack([W[:, 0] * c - W[:, 1] * q + loc[0], W[:, 0] * q + W[:, 1] * c + loc[1], W[:, 2] + loc[2]]))
        for F, m, sm, uv in other.F:
            self.F.append((F + base, m, sm, uv))
        self.nv += other.nv

    def faces(self):
        return sum(len(f[0]) for f in self.F)

    def mesh(self, name, mats=()):
        V = np.concatenate(self.V)
        loops, starts, mi, sm, uvs, at = [], [], [], [], [], 0
        for F, m, s, uv in self.F:
            k = F.shape[1]
            loops.append(F.ravel())
            starts.append(at + np.arange(len(F)) * k)
            at += len(F) * k
            mi.append(m)
            sm.append(np.full(len(F), bool(s)))
            if uv is None:                       # box projection in world units, so window sizes are the same everywhere
                P = V[F]
                n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
                n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-15
                flat = np.abs(n[:, 2]) > 0.7
                t = np.column_stack([-n[:, 1], n[:, 0]])
                t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-15
                u = np.where(flat[:, None], P[..., 0], P[..., 0] * t[:, None, 0] + P[..., 1] * t[:, None, 1])
                v = np.where(flat[:, None], P[..., 1], P[..., 2])
                uv = np.stack([u, v], -1)
            uvs.append(np.asarray(uv, np.float32).reshape(-1, 2))
        loops = np.concatenate(loops).astype(np.int32)
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(V))
        me.vertices.foreach_set('co', V.astype(np.float32).ravel())
        me.loops.add(len(loops))
        me.loops.foreach_set('vertex_index', loops)
        st = np.concatenate(starts).astype(np.int32)
        me.polygons.add(len(st))
        me.polygons.foreach_set('loop_start', st)
        for mt in mats:
            me.materials.append(mt)
        me.polygons.foreach_set('material_index', np.concatenate(mi).astype(np.int32))
        me.polygons.foreach_set('use_smooth', np.concatenate(sm))
        ua = me.attributes.new('UVMap', 'FLOAT2', 'CORNER')
        ua.data.foreach_set('vector', np.concatenate(uvs).ravel())
        me.update(calc_edges=True)
        return me


def add(ob, coll):
    coll.objects.link(ob)
    return ob


def obj(name, mb, mats, coll, loc=(0, 0, 0)):
    ob = bpy.data.objects.new(name, mb.mesh(name, mats) if isinstance(mb, MB) else mb)
    ob.location = loc
    return add(ob, coll)


def collection(name, parent=None, render=True):
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    if not render:
        c.hide_render = True
    return c


# --------------------------------------------------------------------------- instancing (geometry nodes)

def scatter(name, coll, protos, pts, pid=None, rot=None, scl=None, spin=None):
    """Instance the objects of the collection `protos` (sorted by name) on points.

    pts (N,3); pid (N,) index of the prototype; rot (N,3) euler; scl (N,3) or (N,);
    spin (N,) turns per second about local z (used for the fans of the data hall).
    """
    pts = np.asarray(pts, np.float32)
    n = len(pts)
    me = bpy.data.meshes.new(name)
    me.vertices.add(n)
    me.vertices.foreach_set('co', pts.ravel())

    def attr(nm, ty, key, data):
        a = me.attributes.new(nm, ty, 'POINT')
        a.data.foreach_set(key, data.ravel())

    attr('pid', 'INT', 'value', np.zeros(n, np.int32) if pid is None else np.asarray(pid, np.int32))
    attr('rot', 'FLOAT_VECTOR', 'vector', np.zeros((n, 3), np.float32) if rot is None else np.asarray(rot, np.float32))
    s = np.ones((n, 3), np.float32) if scl is None else np.asarray(scl, np.float32)
    if s.ndim == 1:
        s = np.repeat(s[:, None], 3, 1)
    attr('scl', 'FLOAT_VECTOR', 'vector', s)
    if spin is not None:
        attr('spin', 'FLOAT', 'value', np.asarray(spin, np.float32))
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)

    ng = bpy.data.node_groups.new(name + '_gn', 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nd, lk = ng.nodes, ng.links
    gi, go = nd.new('NodeGroupInput'), nd.new('NodeGroupOutput')
    ci = nd.new('GeometryNodeCollectionInfo')
    ci.inputs['Collection'].default_value = protos
    ci.inputs['Separate Children'].default_value = True
    ci.inputs['Reset Children'].default_value = True
    ip = nd.new('GeometryNodeInstanceOnPoints')
    ip.inputs['Pick Instance'].default_value = True

    def named(nm, dt):
        a = nd.new('GeometryNodeInputNamedAttribute')
        a.data_type = dt
        a.inputs['Name'].default_value = nm
        return a.outputs['Attribute']

    lk.new(gi.outputs[0], ip.inputs['Points'])
    lk.new(ci.outputs[0], ip.inputs['Instance'])
    lk.new(named('pid', 'INT'), ip.inputs['Instance Index'])
    lk.new(named('rot', 'FLOAT_VECTOR'), ip.inputs['Rotation'])
    lk.new(named('scl', 'FLOAT_VECTOR'), ip.inputs['Scale'])
    out = ip.outputs[0]
    if spin is not None:
        tm = nd.new('GeometryNodeInputSceneTime')
        mu = nd.new('ShaderNodeMath')
        mu.operation = 'MULTIPLY'
        mu2 = nd.new('ShaderNodeMath')
        mu2.operation = 'MULTIPLY'
        mu2.inputs[1].default_value = 2 * math.pi
        lk.new(tm.outputs['Seconds'], mu.inputs[0])
        lk.new(named('spin', 'FLOAT'), mu.inputs[1])
        lk.new(mu.outputs[0], mu2.inputs[0])
        cx = nd.new('ShaderNodeCombineXYZ')
        lk.new(mu2.outputs[0], cx.inputs[2])
        ri = nd.new('GeometryNodeRotateInstances')
        lk.new(out, ri.inputs['Instances'])
        lk.new(cx.outputs[0], ri.inputs['Rotation'])
        out = ri.outputs[0]
    lk.new(out, go.inputs[0])
    md = ob.modifiers.new('scatter', 'NODES')
    md.node_group = ng
    return ob


# --------------------------------------------------------------------------- shader node shorthand

class SH:
    """Small expression layer over a shader node tree: every call returns an output socket."""

    def __init__(self, nt, clear=True):
        self.nt = nt
        if clear:
            nt.nodes.clear()

    def n(self, ty, **kw):
        nd = self.nt.nodes.new(ty)
        for k, v in kw.items():
            setattr(nd, k, v)
        return nd

    def put(self, sock, v):
        if v is None:
            return
        if hasattr(v, 'is_output'):
            self.nt.links.new(v, sock)
        elif sock.type in ('RGBA',) and not hasattr(v, '__len__'):
            sock.default_value = (v, v, v, 1)
        elif sock.type == 'RGBA' and len(v) == 3:
            sock.default_value = (*v, 1)
        elif sock.type == 'VECTOR' and not hasattr(v, '__len__'):
            sock.default_value = (v, v, v)
        else:
            sock.default_value = v

    def m(self, op, a, b=None, c=None, clamp=False):
        nd = self.n('ShaderNodeMath', operation=op, use_clamp=clamp)
        self.put(nd.inputs[0], a)
        self.put(nd.inputs[1], b)
        self.put(nd.inputs[2], c)
        return nd.outputs[0]

    def add(self, a, b): return self.m('ADD', a, b)
    def sub(self, a, b): return self.m('SUBTRACT', a, b)
    def mul(self, a, b, *more):
        r = self.m('MULTIPLY', a, b)
        for x in more:
            r = self.m('MULTIPLY', r, x)
        return r
    def div(self, a, b): return self.m('DIVIDE', a, b)
    def floor(self, a): return self.m('FLOOR', a)
    def fract(self, a): return self.m('FRACT', a)
    def pow(self, a, b): return self.m('POWER', a, b)
    def lt(self, a, b): return self.m('LESS_THAN', a, b)
    def gt(self, a, b): return self.m('GREATER_THAN', a, b)
    def sat(self, a): return self.m('ADD', a, 0.0, clamp=True)
    def inv(self, a): return self.m('SUBTRACT', 1.0, a)
    def exp(self, a): return self.m('EXPONENT', a)

    def step(self, a, lo, hi, smooth=True):
        nd = self.n('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP' if smooth else 'LINEAR')
        self.put(nd.inputs['Value'], a)
        self.put(nd.inputs['From Min'], lo)
        self.put(nd.inputs['From Max'], hi)
        return nd.outputs['Result']

    def band(self, x, lo, hi, e):
        """1 inside lo..hi with soft edges e."""
        return self.m('MULTIPLY', self.step(x, lo - e, lo + e), self.inv(self.step(x, hi - e, hi + e)))

    def lerp(self, a, b, f):
        nd = self.n('ShaderNodeMix', data_type='FLOAT')
        self.put(nd.inputs[0], f)
        self.put(nd.inputs[2], a)
        self.put(nd.inputs[3], b)
        return nd.outputs[0]

    def cmix(self, a, b, f, blend='MIX'):
        nd = self.n('ShaderNodeMix', data_type='RGBA', blend_type=blend)
        self.put(nd.inputs[0], f)
        self.put(nd.inputs[6], a)
        self.put(nd.inputs[7], b)
        return nd.outputs[2]

    def cscale(self, c, f):
        nd = self.n('ShaderNodeVectorMath', operation='SCALE')
        self.put(nd.inputs[0], c)
        self.put(nd.inputs[3], f)
        return nd.outputs[0]

    def v(self, op, a, b=None, c=None):
        nd = self.n('ShaderNodeVectorMath', operation=op)
        self.put(nd.inputs[0], a)
        self.put(nd.inputs[1], b)
        self.put(nd.inputs[2], c)
        return nd.outputs[1] if op in ('LENGTH', 'DOT_PRODUCT', 'DISTANCE') else nd.outputs[0]

    def xyz(self, v):
        nd = self.n('ShaderNodeSeparateXYZ')
        self.put(nd.inputs[0], v)
        return nd.outputs[0], nd.outputs[1], nd.outputs[2]

    def vec(self, x=0.0, y=0.0, z=0.0):
        nd = self.n('ShaderNodeCombineXYZ')
        self.put(nd.inputs[0], x)
        self.put(nd.inputs[1], y)
        self.put(nd.inputs[2], z)
        return nd.outputs[0]

    def white(self, v):
        nd = self.n('ShaderNodeTexWhiteNoise', noise_dimensions='3D')
        self.put(nd.inputs['Vector'], v)
        return nd.outputs['Value'], nd.outputs['Color']

    def noise(self, v, scale=1.0, detail=2.0, rough=0.5, dist=0.0):
        nd = self.n('ShaderNodeTexNoise', noise_dimensions='3D')
        self.put(nd.inputs['Vector'], v)
        self.put(nd.inputs['Scale'], scale)
        self.put(nd.inputs['Detail'], detail)
        self.put(nd.inputs['Roughness'], rough)
        self.put(nd.inputs['Distortion'], dist)
        return nd.outputs[0]

    def ramp(self, f, stops):
        nd = self.n('ShaderNodeValToRGB')
        cr = nd.color_ramp
        while len(cr.elements) < len(stops):
            cr.elements.new(0.5)
        for el, (p, c) in zip(cr.elements, stops):
            el.position = p
            el.color = (*c, 1) if len(c) == 3 else c
        self.put(nd.inputs[0], f)
        return nd.outputs[0]

    def uv(self):
        return self.n('ShaderNodeUVMap', uv_map='UVMap').outputs[0]

    def pos(self):
        return self.n('ShaderNodeNewGeometry').outputs['Position']

    def bump(self, h, dist=0.001, strength=1.0, normal=None):
        nd = self.n('ShaderNodeBump')
        self.put(nd.inputs['Strength'], strength)
        self.put(nd.inputs['Distance'], dist)
        self.put(nd.inputs['Height'], h)
        self.put(nd.inputs['Normal'], normal)
        return nd.outputs[0]

    def group(self, ng, **inp):
        nd = self.n('ShaderNodeGroup')
        nd.node_tree = ng
        for k, v in inp.items():
            self.put(nd.inputs[k], v)
        return nd

    def principled(self, **kw):
        nd = self.n('ShaderNodeBsdfPrincipled')
        names = {'base': 'Base Color', 'rough': 'Roughness', 'metal': 'Metallic', 'normal': 'Normal', 'emit': 'Emission Color',
                 'emit_s': 'Emission Strength', 'spec': 'Specular IOR Level', 'ior': 'IOR', 'coat': 'Coat Weight',
                 'coat_r': 'Coat Roughness', 'aniso': 'Anisotropic', 'aniso_r': 'Anisotropic Rotation', 'trans': 'Transmission Weight',
                 'alpha': 'Alpha', 'tangent': 'Tangent', 'sheen': 'Sheen Weight', 'tint': 'Specular Tint'}
        for k, v in kw.items():
            self.put(nd.inputs[names[k]], v)
        return nd.outputs[0]

    def emission(self, c, s=1.0):
        nd = self.n('ShaderNodeEmission')
        self.put(nd.inputs[0], c)
        self.put(nd.inputs[1], s)
        return nd.outputs[0]

    def addsh(self, a, b):
        nd = self.n('ShaderNodeAddShader')
        self.put(nd.inputs[0], a)
        self.put(nd.inputs[1], b)
        return nd.outputs[0]

    def mixsh(self, a, b, f):
        nd = self.n('ShaderNodeMixShader')
        self.put(nd.inputs[0], f)
        self.put(nd.inputs[1], a)
        self.put(nd.inputs[2], b)
        return nd.outputs[0]


# --------------------------------------------------------------------------- animation

def curves(idb):
    """F-curves of a data-block's action (layered actions of Blender 4.4+)."""
    from bpy_extras.anim_utils import action_get_channelbag_for_slot
    ad = idb.animation_data
    bag = action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return bag.fcurves


def bake(idb, path, frames, values, index=-1):
    """Write one f-curve per component from arrays, linear between frames."""
    values = np.asarray(values, float)
    if values.ndim == 1:
        values = values[:, None]
    if idb.animation_data is None or idb.animation_data.action is None:
        # a first key makes the action, its slot and the channel bag
        idb.keyframe_insert(path, frame=int(frames[0])) if index < 0 else idb.keyframe_insert(path, index=index, frame=int(frames[0]))
    fcs = curves(idb)
    for c in range(values.shape[1]):
        ai = c if index < 0 else index
        fc = fcs.find(path, index=ai)
        if fc is None:
            fc = fcs.new(path, index=ai)
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(frames))
        co = np.empty(len(frames) * 2, np.float32)
        co[0::2] = frames
        co[1::2] = values[:, c]
        fc.keyframe_points.foreach_set('co', co)
        fc.keyframe_points.foreach_set('interpolation', np.full(len(frames), 1, np.int32))   # LINEAR
        fc.update()


def smooth(x, a=0.0, b=1.0):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def smoother(x, a=0.0, b=1.0):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


def hermite(xs, ys, x):
    """Smooth curve through (xs, ys) without overshoot (monotone cubic); ys may have several columns."""
    xs, ys, x = np.asarray(xs, float), np.asarray(ys, float), np.asarray(x, float)
    if ys.ndim == 1:
        return hermite(xs, ys[:, None], x)[..., 0]
    h = np.diff(xs)[:, None]
    d = np.diff(ys, axis=0) / h
    m = np.zeros_like(ys)
    if len(xs) > 2:
        w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
        same = d[:-1] * d[1:] > 0
        with np.errstate(divide='ignore', invalid='ignore'):
            hm = (w1 + w2) / (w1 / d[:-1] + w2 / d[1:])
        m[1:-1] = np.where(same, np.nan_to_num(hm), 0.0)
    m[0], m[-1] = d[0], d[-1]
    i = np.clip(np.searchsorted(xs, x, side='right') - 1, 0, len(xs) - 2)
    t = ((x - xs[i]) / (xs[i + 1] - xs[i]))[..., None]
    hh = h[i]
    return ((2 * t ** 3 - 3 * t ** 2 + 1) * ys[i] + (t ** 3 - 2 * t ** 2 + t) * hh * m[i]
            + (-2 * t ** 3 + 3 * t ** 2) * ys[i + 1] + (t ** 3 - t ** 2) * hh * m[i + 1])
