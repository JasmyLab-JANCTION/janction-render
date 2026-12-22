"""A city whose roofs say what you type. One file, no downloads.

This is the trick of the short film CIVILIZATION INSIDE A GPU on its own: every lamp on a roof is one pixel of a picture.
From the side the different heights of the towers tear the picture apart. From one point above the city it is whole.
Frame 1 is that point. Then the camera dives between the towers and comes back up, and the last frame flows into the first.

Change WORD, render, done.

With an AI agent that has JANCTION Render (no Blender and no GPU of your own):
    "Put MY NAME on the roofs of hello_roofs.py and render a preview."

From a terminal:
    uvx janction-render preview hello_roofs.py                       # the word, in a few seconds
    uvx janction-render preview hello_roofs.py --frames 1,30,44,100  # four moments of the flight
    uvx janction-render render hello_roofs.py --frames 1-120 --size 1280x720 --samples 64 --output mp4 --test --wait

In your own Blender (5.0 or later), from the root of the repository:
    blender -b -P films/civilization-inside-a-gpu/hello_roofs.py -P recipes/render_local.py -- --out hello.png
"""
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

WORD = "HELLO\nWORLD"        # \n starts a new line
COLOR = (1.0, 0.34, 0.05)    # light of the word
CITY = (0.10, 0.34, 1.0)     # light of the rest of the city
AIR = (0.030, 0.026, 0.085)  # haze between the towers
SEED = 7

W, D = 32.0, 18.0            # the city, 16:9
NX, NY = 320, 180            # lamps = pixels of the picture
TOWERS = (96, 54)
EYE = 42.0                   # the one height from which the word is whole
FRAMES = 120
AIR_KEYS = [(1, 0.0), (24, 0.0), (50, 0.055), (72, 0.055), (98, 0.0), (FRAMES, 0.0)]     # clear from above, thick in the streets

rng = np.random.default_rng(SEED)
scene = bpy.context.scene
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.fps = 24


# ---------- the picture ----------
def word_mask(text):
    """The word as NY x NX numbers from 0 to 1: every pixel looks down at the letters four times."""
    cu = bpy.data.curves.new("word", "FONT")
    cu.body, cu.align_x, cu.align_y = text, "CENTER", "CENTER"
    dense = max(map(ord, text)) > 0x2E7F                       # Japanese, Chinese, Korean: more air between the lines, thinner strokes
    cu.space_line = 1.05 if dense else 0.86
    ob = bpy.data.objects.new("word", cu)
    scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    co = np.array([v.co[:2] for v in me.vertices])
    lo, hi = co.min(0), co.max(0)
    size = min(0.86 * W / (hi[0] - lo[0]), 0.74 * D / (hi[1] - lo[1]))
    co = (co - (lo + hi) / 2) * size
    tree = BVHTree.FromPolygons([(x, y, 0.0) for x, y in co], [tuple(p.vertices) for p in me.polygons])
    bpy.data.objects.remove(ob, do_unlink=True)
    out, down = np.zeros((NY, NX)), Vector((0, 0, -1))
    for j in range(NY):
        for i in range(NX):
            for a, b in ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)):
                at = Vector((((i + a) / NX - 0.5) * W, ((j + b) / NY - 0.5) * D, 1.0))
                out[j, i] += 0.25 * (tree.ray_cast(at, down)[0] is not None)
    if not dense:                                              # one lamp bolder on every side
        out = np.max([np.roll(out, step, axis) for axis in (0, 1) for step in (-1, 0, 1)], 0)
    return out


def blur(a, r):
    x = np.arange(-3 * r, 3 * r + 1)
    k = np.exp(-(x / r) ** 2 / 2)
    k /= k.sum()
    pad = len(k) // 2
    a = np.apply_along_axis(lambda v: np.convolve(np.pad(v, pad, mode="edge"), k, "valid"), 1, a)
    return np.apply_along_axis(lambda v: np.convolve(np.pad(v, pad, mode="edge"), k, "valid"), 0, a)


mask = word_mask(WORD)
halo = np.clip(1.6 * blur(mask, 9), 0, 1) * (1 - mask)
warm, cool = np.array(COLOR), np.array(CITY)
rgb = mask[..., None] * warm * 1.0 + halo[..., None] * warm * np.array((0.9, 0.35, 0.5)) * 0.26 \
    + (1 - mask[..., None]) * cool * 0.105 * rng.uniform(0.3, 1.7, (NY, NX, 1))
img = bpy.data.images.new("roofs", NX, NY, alpha=False, float_buffer=True)
img.pixels.foreach_set(np.concatenate([rgb, np.ones((NY, NX, 1))], 2).astype(np.float32).ravel())
img.update()
img.pack()


# ---------- a small kit for shader nodes ----------
class Shader:
    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        if self.mat.node_tree is None:
            self.mat.use_nodes = True
        self.t = self.mat.node_tree
        self.t.nodes.clear()

    def node(self, kind, **props):
        n = self.t.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def put(self, socket, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, socket)
        else:
            socket.default_value = v

    def m(self, op, *args):
        n = self.node("ShaderNodeMath", operation=op)
        for i, a in enumerate(args):
            self.put(n.inputs[i], a)
        return n.outputs[0]

    def mul(self, *a):
        out = a[0]
        for b in a[1:]:
            out = self.m("MULTIPLY", out, b)
        return out

    def vec(self, x, y, z=0.0):
        n = self.node("ShaderNodeCombineXYZ")
        for i, a in enumerate((x, y, z)):
            self.put(n.inputs[i], a)
        return n.outputs[0]

    def rand(self, x, y, z=0.0):
        n = self.node("ShaderNodeTexWhiteNoise", noise_dimensions="3D")
        self.put(n.inputs["Vector"], self.vec(x, y, z))
        return n.outputs["Value"]

    def tint(self, color, k):
        n = self.node("ShaderNodeVectorMath", operation="SCALE")
        self.put(n.inputs[0], color)
        self.put(n.inputs["Scale"], k)
        return n.outputs[0]

    def plus(self, a, b):
        n = self.node("ShaderNodeVectorMath", operation="ADD")
        self.put(n.inputs[0], a)
        self.put(n.inputs[1], b)
        return n.outputs[0]

    def window(self, f, lo, hi, soft=0.06):
        """1 between lo and hi, 0 outside, with a soft edge."""
        up = self.m("MULTIPLY_ADD", self.m("SUBTRACT", f, lo), 1 / soft, 0.5)
        dn = self.m("MULTIPLY_ADD", self.m("SUBTRACT", hi, f), 1 / soft, 0.5)
        return self.m("MINIMUM", self.m("MINIMUM", self.m("MAXIMUM", up, 0.0), self.m("MAXIMUM", dn, 0.0)), 1.0)

    def value(self, keys):
        """A number that changes over time: [(frame, value), ...], eased between the keys."""
        n = self.node("ShaderNodeValue")
        for f, v in keys:
            n.outputs[0].default_value = v
            n.outputs[0].keyframe_insert("default_value", frame=f)
        return n.outputs[0]

    def finish(self, base, metal, rough, light):
        p, out = self.node("ShaderNodeBsdfPrincipled"), self.node("ShaderNodeOutputMaterial")
        self.put(p.inputs["Base Color"], base)
        self.put(p.inputs["Metallic"], metal)
        self.put(p.inputs["Roughness"], rough)
        if light is not None:
            self.put(p.inputs["Emission Color"], light)
            p.inputs["Emission Strength"].default_value = 1.0
        # far things fade into the colour of the air; no volume needed
        mix, haze = self.node("ShaderNodeMixShader"), self.node("ShaderNodeEmission")
        haze.inputs[0].default_value = (*AIR, 1)
        far = self.mul(self.node("ShaderNodeCameraData").outputs["View Distance"], self.value(AIR_KEYS))
        self.put(mix.inputs[0], self.m("SUBTRACT", 1.0, self.m("EXPONENT", self.mul(far, -1.0))))
        self.t.links.new(p.outputs[0], mix.inputs[1])
        self.t.links.new(haze.outputs[0], mix.inputs[2])
        self.t.links.new(mix.outputs[0], out.inputs[0])
        return self.mat


def city_material():
    s = Shader("city")
    geo = s.node("ShaderNodeNewGeometry")
    pos, nor = s.node("ShaderNodeSeparateXYZ"), s.node("ShaderNodeSeparateXYZ")
    s.t.links.new(geo.outputs["Position"], pos.inputs[0])
    s.t.links.new(geo.outputs["True Normal"], nor.inputs[0])
    x, y, z = pos.outputs
    roof = s.m("GREATER_THAN", nor.outputs[2], 0.5)

    # where the line from the eye through this point meets the ground: that is the pixel this lamp has to show
    k = s.m("DIVIDE", EYE, s.m("SUBTRACT", EYE, z))
    pu = s.mul(s.m("MULTIPLY_ADD", s.mul(x, k), 1 / W, 0.5), float(NX))
    pv = s.mul(s.m("MULTIPLY_ADD", s.mul(y, k), 1 / D, 0.5), float(NY))
    iu, iv = s.m("FLOOR", pu), s.m("FLOOR", pv)
    tex = s.node("ShaderNodeTexImage", interpolation="Closest", extension="EXTEND")
    tex.image = img
    s.put(tex.inputs[0], s.vec(s.m("DIVIDE", s.m("ADD", iu, 0.5), float(NX)), s.m("DIVIDE", s.m("ADD", iv, 0.5), float(NY))))
    lamp = s.mul(s.window(s.m("FRACT", pu), 0.12, 0.88), s.window(s.m("FRACT", pv), 0.12, 0.88))
    # down in the streets the picture falls back to noise, and it converges again on the way up, like a path tracer
    done = s.value([(1, 1.0), (40, 1.0), (58, 0.30), (66, 0.12), (112, 1.0), (FRAMES, 1.0)])
    tick = s.value([(1, 0.0), (FRAMES, 30.0)])
    hit = s.m("LESS_THAN", s.rand(iu, iv, s.m("FLOOR", tick)), s.m("MULTIPLY_ADD", done, 1.001, 0.0))
    tower = s.rand(s.m("FLOOR", s.m("DIVIDE", s.m("ADD", x, W / 2), W / TOWERS[0])), s.m("FLOOR", s.m("DIVIDE", s.m("ADD", y, D / 2), D / TOWERS[1])), 9.0)
    gain = s.mul(hit, s.m("MULTIPLY_ADD", tower, 0.75, 0.55), s.m("MINIMUM", s.m("DIVIDE", 1.0, done), 3.0))
    roofs = s.tint(tex.outputs[0], s.mul(gain, lamp, roof, 3.8))

    # windows on the walls
    side = s.m("GREATER_THAN", s.m("ABSOLUTE", nor.outputs[0]), 0.5)
    along = s.m("ADD", s.mul(side, y), s.mul(s.m("SUBTRACT", 1.0, side), x))
    wu, wv = s.m("DIVIDE", along, 0.034), s.m("DIVIDE", z, 0.050)
    cell = (s.m("FLOOR", wu), s.m("FLOOR", wv))
    r = s.rand(cell[0], cell[1], s.m("ADD", s.mul(side, 3.0), s.m("FLOOR", s.m("DIVIDE", s.m("ADD", x, y), 0.333))))
    lit = s.mul(s.m("GREATER_THAN", r, 0.45), s.window(s.m("FRACT", wu), 0.2, 0.8, 0.1), s.window(s.m("FRACT", wv), 0.25, 0.75, 0.1),
                s.m("SUBTRACT", 1.0, roof))
    lit = s.mul(lit, s.m("MULTIPLY_ADD", s.mul(tower, tower), 2.2, 0.15))
    warmer = s.m("GREATER_THAN", r, 0.90)
    walls = s.plus(s.tint(CITY, s.mul(lit, s.m("SUBTRACT", 1.0, warmer), 0.75)), s.tint(COLOR, s.mul(lit, warmer, 1.6)))
    return s.finish((0.022, 0.026, 0.036, 1), 0.35, 0.28, s.plus(roofs, walls))


def plain(name, color, metal, rough, light=None):
    return Shader(name).finish((*color, 1), metal, rough, light)


# ---------- the way of the camera ----------
way = []
for f in range(FRAMES):
    t = 0.5 - 0.5 * math.cos(2 * math.pi * f / FRAMES)                # 0 above, 1 down in the city, and back
    t = t * t * (3 - 2 * t)
    el, az = math.radians(90 - 83 * t), math.radians(-90 - 38 * t)
    away = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    up = Vector((-math.sin(el) * math.cos(az), -math.sin(el) * math.sin(az), math.cos(el)))
    dist = math.exp((1 - t) * math.log(EYE) + t * math.log(9.0))
    lens = (1 - t) * 36 / 2 / (1.07 * W / 2 / EYE) + t * 26
    way.append((Vector((0.6 * t, 0.5 * t, 1.25 * t)) + away * dist, Matrix((up.cross(away), up, away)).transposed().to_quaternion(), lens))


# ---------- the city ----------
def mesh(name, boxes, mat):
    """boxes: rows of x0, x1, y0, y1, z0, z1. No bottoms."""
    b = np.asarray(boxes, float)
    corners = np.stack([b[:, [i, 2 + j, 4 + k]] for k in (0, 1) for j in (0, 1) for i in (0, 1)], 1).reshape(-1, 3)
    faces = np.array([(4, 5, 7, 6), (0, 1, 5, 4), (1, 3, 7, 5), (3, 2, 6, 7), (2, 0, 4, 6)])
    me = bpy.data.meshes.new(name)
    me.from_pydata(corners.tolist(), [], (np.arange(len(b))[:, None, None] * 8 + faces).reshape(-1, 4).tolist())
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def smooth_noise(nx, ny, step):
    grid = rng.random((ny // step + 3, nx // step + 3))
    yi, xi = np.mgrid[0:ny, 0:nx] / step
    y0, x0 = yi.astype(int), xi.astype(int)
    fy, fx = yi - y0, xi - x0
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    return (grid[y0, x0] * (1 - fx) + grid[y0, x0 + 1] * fx) * (1 - fy) + (grid[y0 + 1, x0] * (1 - fx) + grid[y0 + 1, x0 + 1] * fx) * fy


tx, ty = TOWERS
px, py = W / tx, D / ty
height = 0.35 + 2.3 * smooth_noise(tx, ty, 9) ** 2 + 1.2 * smooth_noise(tx, ty, 3) * rng.random((ty, tx)) + 0.8 * rng.random((ty, tx)) ** 3
outskirts, midtown, downtown = [], [], []
for j in range(ty):
    for i in range(tx):
        x0, y0 = i * px - W / 2, j * py - D / 2
        edge = min(i, tx - 1 - i, j, ty - 1 - j)
        h = 0.12 + height[j, i] * min(1.0, 0.10 + edge / 7)
        room = min((p.z - 0.45 for p, _, _ in way if max(abs(p.x - x0 - px / 2), abs(p.y - y0 - py / 2)) < 0.75), default=99)
        h = max(0.05, min(h, room))
        g = 0.030 * px
        boxes = outskirts if edge < 2 else midtown if edge < 5 else downtown
        boxes.append((x0 + g, x0 + px - g, y0 + g, y0 + py - g, 0, h))
        if rng.random() < 0.42 and h < room - 0.6:                                     # a second, narrower storey
            s, t = rng.uniform(0.12, 0.26, 2) * px
            boxes.append((x0 + s, x0 + px - s, y0 + t, y0 + py - t, h, h + rng.uniform(0.15, 0.55)))
city = city_material()
for name, boxes in (("outskirts", outskirts), ("midtown", midtown), ("downtown", downtown)):
    mesh(name, boxes, city)
mesh("streets", [(-W / 2, W / 2, -D / 2, D / 2, -0.2, 0.0)], city)
gold, board = plain("gold", (0.85, 0.52, 0.22), 1.0, 0.28, (1.5, 0.45, 0.05, 1)), plain("board", (0.010, 0.018, 0.020), 0.2, 0.45)
e = 0.11
mesh("seal", [(-W / 2 - e, W / 2 + e, s * (D / 2 + e / 2) - e / 2, s * (D / 2 + e / 2) + e / 2, -0.2, 0.25) for s in (-1, 1)]
     + [(s * (W / 2 + e / 2) - e / 2, s * (W / 2 + e / 2) + e / 2, -D / 2, D / 2, -0.2, 0.25) for s in (-1, 1)], gold)
mesh("board", [(-90, 90, -90, 90, -0.6, -0.2)], board)

# ---------- light ----------
world = scene.world or bpy.data.worlds.new("World")
scene.world = world
if world.node_tree is None:
    world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs[0].default_value, bg.inputs[1].default_value = (*AIR, 1), 1.0
moon = bpy.data.objects.new("moon", bpy.data.lights.new("moon", "SUN"))
moon.data.energy, moon.data.color, moon.data.angle = 0.55, (0.55, 0.70, 1.0), 0.15
moon.rotation_euler = (math.radians(52), 0, math.radians(-38))
scene.collection.objects.link(moon)
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"

# ---------- camera ----------
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.rotation_mode = "QUATERNION"
last = way[0][1]
for f, (loc, q, lens) in enumerate(way, 1):
    if last.dot(q) < 0:
        q.negate()
    last = q
    cam.location, cam.rotation_quaternion, cam.data.lens = loc, q, lens
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_quaternion", frame=f)
    cam.data.keyframe_insert("lens", frame=f)
cam.data.clip_end = 400
