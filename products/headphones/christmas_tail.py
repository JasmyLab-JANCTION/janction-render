

# ================= Christmas: the same headphones on another set =================
# This runs after scene.py. The model, its parts and its materials stay as they are; the set, the light and the
# cameras are swapped. SHOT (the line above) picks the picture:
#   "turn", "turn_tall"   frames 1-120: the headphones turn once on a stand in the snow
#   "stills"              frames 1-4: three-quarter, front, side and close-up on the same set
#   "open", "open_tall"   frames 201-344: the exploded view on a snowy night
#   "snow"                frame 268: the exploded view, all in snow
from mathutils import noise

TALL = SHOT.endswith("tall")
FLOATS = SHOT in ("open", "open_tall", "snow")
FIRST, LOOP = (FILM[0], FILM[1] - FILM[0] + 1) if FLOATS else (1, 120)
UP = Vector((0, 0, 1))
scene.cycles.transparent_max_bounces = 64


# ---------- materials ----------
def frost(mat, lo=0.80, hi=0.98, patch=2.2, amount=1.0):
    """Fresh snow on whatever points up, in patches."""
    nt = mat.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    under = out.inputs[0].links[0].from_socket
    geo, sep = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeSeparateXYZ")
    top, spots = nt.nodes.new("ShaderNodeMapRange"), nt.nodes.new("ShaderNodeMapRange")
    n, mul = nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeMath")
    snow, mix = nt.nodes.new("ShaderNodeBsdfDiffuse"), nt.nodes.new("ShaderNodeMixShader")
    top.inputs["From Min"].default_value, top.inputs["From Max"].default_value = lo, hi
    spots.inputs["From Min"].default_value, spots.inputs["From Max"].default_value = 0.44, 0.60
    spots.inputs["To Max"].default_value = amount
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = patch, 6.0
    mul.operation = "MULTIPLY"
    snow.inputs["Color"].default_value = (0.86, 0.90, 0.96, 1.0)
    nt.links.new(geo.outputs["Normal"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    nt.links.new(geo.outputs["Position"], n.inputs["Vector"])
    nt.links.new(n.outputs[0], spots.inputs["Value"])
    nt.links.new(top.outputs[0], mul.inputs[0])
    nt.links.new(spots.outputs[0], mul.inputs[1])
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(under, mix.inputs[1])
    nt.links.new(snow.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return mat


SNOW = pbr("Snow", (0.66, 0.70, 0.77), 0.55, Specular_IOR_Level=0.35)
add_bump(SNOW, grain(30.0, 9.0), 0.85, 0.020)
LACQUER = pbr("Red lacquer", (0.36, 0.010, 0.014), 0.20, Coat_Weight=0.6)
RED_PAPER = frost(pbr("Red paper", (0.43, 0.012, 0.018), 0.40), amount=0.85)
CREAM_PAPER = frost(pbr("Cream paper", (0.78, 0.71, 0.58), 0.50), amount=0.85)
GREEN_PAPER = frost(pbr("Green paper", (0.012, 0.090, 0.052), 0.42), amount=0.85)
RED_SATIN = pbr("Red satin", (0.56, 0.010, 0.018), 0.30, Sheen_Weight=0.35)
GOLD_SATIN = pbr("Gold satin", (0.86, 0.62, 0.30), 0.30, 0.80)
RED_BALL = pbr("Red bauble", (0.68, 0.016, 0.026), 0.10, 1.0)
GOLD_BALL = pbr("Gold bauble", (0.92, 0.68, 0.36), 0.14, 1.0)
MATT_BALL = pbr("Matt gold bauble", (0.92, 0.66, 0.34), 0.42, 1.0)
PEARL = pbr("Pearl bauble", (0.84, 0.81, 0.76), 0.16, Coat_Weight=0.8)
FIR = frost(pbr("Fir", (0.016, 0.078, 0.036), 0.45), 0.30, 0.95, 3.4, 0.80)
BARK = pbr("Bark", (0.060, 0.034, 0.018), 0.80)
WIRE = pbr("Wire", (0.030, 0.050, 0.030), 0.50)


def lamp(name, color, strength):
    mat, bsdf = new_material(name)
    bsdf.inputs["Base Color"].default_value = (0, 0, 0, 1)
    bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def dots(name, color, strength, alpha):
    """A flat glow that fades with the point attribute "fade": no noise, and it lights nothing."""
    mat, _ = new_material(name)
    nt = mat.node_tree
    nt.nodes.clear()
    out, at = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "fade"
    mul, em = nt.nodes.new("ShaderNodeMath"), nt.nodes.new("ShaderNodeEmission")
    mul.operation, mul.inputs[1].default_value = "MULTIPLY", alpha
    em.inputs["Color"].default_value, em.inputs["Strength"].default_value = (*color, 1.0), strength
    clear, mix = nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(at.outputs["Fac"], mul.inputs[0])
    nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    mat.cycles.emission_sampling = "NONE"
    return mat, em


BOKEH = ((0.0, 0.62), (0.82, 0.70), (0.93, 1.0), (1.0, 0.0))
SOFT = ((0.0, 1.0), (0.35, 0.82), (0.68, 0.26), (1.0, 0.0))
HALO = ((0.0, 1.0), (0.12, 0.80), (0.25, 0.56), (0.40, 0.33), (0.55, 0.17), (0.72, 0.07), (0.88, 0.015), (1.0, 0.0))


def discs(name, items, mat, parent, rings, seg=30):
    """Round dots (x, y, z, r) in the plane of the camera they hang on."""
    verts, faces, fade = [], [], []
    for x, y, z, r in items:
        q = len(verts)
        verts.append((x, y, z))
        fade.append(rings[0][1])
        for share, a in rings[1:]:
            for j in range(seg):
                verts.append((x + r * share * math.cos(math.tau * j / seg), y + r * share * math.sin(math.tau * j / seg), z))
                fade.append(a)
        for j in range(seg):
            k = (j + 1) % seg
            faces.append((q, q + 1 + j, q + 1 + k))
            for i in range(len(rings) - 2):
                a = q + 1 + i * seg
                faces.append((a + j, a + seg + j, a + seg + k, a + k))
    ob = mesh_object(name, verts, faces, [mat], parent=parent, solid=False)
    ob.data.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)
    for flag in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter", "visible_shadow"):
        setattr(ob, flag, False)
    return ob


# ---------- night, moonlight and a warm key ----------
ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.08, 0.32
lit.inputs["Color"].default_value = (0.86, 0.89, 1.0, 1.0)
nt = world.node_tree
win, off = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeVectorMath")
off.operation, off.inputs[1].default_value = "SUBTRACT", (0.5, 0.46, 0.0)
ln, sky, dusk = nt.nodes.new("ShaderNodeVectorMath"), nt.nodes.new("ShaderNodeMapRange"), nt.nodes.new("ShaderNodeMix")
ln.operation, sky.interpolation_type, dusk.data_type = "LENGTH", "SMOOTHSTEP", "RGBA"
sky.inputs["From Min"].default_value, sky.inputs["From Max"].default_value = 0.05, 0.72
dusk.inputs[6].default_value, dusk.inputs[7].default_value = (0.024, 0.052, 0.100, 1.0), (0.006, 0.014, 0.034, 1.0)
nt.links.new(win.outputs["Window"], off.inputs[0])
nt.links.new(off.outputs[0], ln.inputs[0])
nt.links.new(ln.outputs["Value"], sky.inputs["Value"])
nt.links.new(sky.outputs[0], dusk.inputs[0])
nt.links.new(dusk.outputs[2], seen.inputs["Color"])
for name, power, color in (("Key", 330, (1.0, 0.86, 0.66)), ("Key back", 300, (0.70, 0.82, 1.0)), ("Strip", 105, (1.0, 0.90, 0.76)),
                           ("Strip back", 130, (1.0, 0.81, 0.58)), ("Top", 40, (0.90, 0.93, 1.0))):
    bpy.data.objects[name].data.energy = power
    bpy.data.objects[name].data.color = color
if FLOATS:                                    # the metal faces look at this light, so it has to be warm
    bpy.data.objects["Key back"].data.color = (1.0, 0.88, 0.70)


# ---------- ribbons, bows, boxes, baubles, fir ----------
def ribbon(name, pts, widths, hint, mat, parent=None, folds=None, thick=0.006, curl=0.05, cut=0.0):
    """A flat band along pts. hint: the direction of its width; folds: how much it is gathered at each point;
    cut: the depth of the V at its end."""
    path = []
    for i, p in enumerate(pts):
        tang = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        h = hint(i) if callable(hint) else hint
        u = (h - tang * h.dot(tang)).normalized()
        path.append((p, u, tang.cross(u)))
    M = 16

    def section(i):
        w, g = widths[i], folds[i] if folds else 0.0
        line = [(-0.5 + k / M) for k in range(M + 1)]
        bend = [g * math.cos(3 * math.tau * t) - curl * w * (2 * t) ** 2 for t in line]
        return [(t * w, b + thick / 2) for t, b in zip(line, bend)] + [(t * w, b - thick / 2) for t, b in reversed(list(zip(line, bend)))]
    rings = [[o + u * p + v * q for p, q in section(i)] for i, (o, u, v) in enumerate(path)]
    if cut:
        ahead = (pts[-1] - pts[-2]).normalized()
        rings[-1] = [r + ahead * (cut * abs(2 * p / widths[-1])) for r, (p, q) in zip(rings[-1], section(len(path) - 1))]
    return loft(name, rings, [mat], parent=parent, sharp=60)


def bow(name, origin, x, y, z, size, width, mat, parent=None, tails=True, drop=0.0, lift=24.0):
    """Two loops, a knot and two tails. x = along the loops, y = along the ribbon's width, z = up from the surface."""
    o, x, y, z = Vector(origin), Vector(x).normalized(), Vector(y).normalized(), Vector(z).normalized()
    n = 56
    for side in (-1, 1):
        pts, widths, folds = [], [], []
        phi, yaw = math.radians(lift + 4 * side), math.radians(7.0)
        for i in range(n + 1):
            t = math.tau * i / n
            open_ = abs(math.sin(t / 2))
            a, b = size * (1 - math.cos(t)) / 2, size * 0.46 * math.sin(t) * open_ ** 1.2
            px, pz = a * math.cos(phi) - b * math.sin(phi), a * math.sin(phi) + b * math.cos(phi)
            pts.append(o + x * (side * px * math.cos(yaw)) + y * (px * math.sin(yaw)) + z * (pz + 0.030))
            s = smooth(open_ * 1.25)
            widths.append(width * (0.46 + 0.54 * s))
            folds.append(width * 0.055 * (1 - s))
        ribbon(f"{name} loop {side}", pts, widths, y, mat, parent, folds)
        if tails:
            pts, widths, folds, m = [], [], [], 30
            for i in range(m + 1):
                s = i / m
                pts.append(o + x * (side * size * (0.04 + 0.78 * s)) - y * (size * (0.10 + 0.60 * s ** 0.8 + 0.05 * math.sin(math.tau * s)))
                           + z * (0.028 + size * 0.17 * math.sin(math.pi * s) * (1 - 0.4 * s) - drop * s ** 1.8))
                widths.append(width * (0.50 + 0.42 * smooth(s * 2.2)))
                folds.append(width * 0.05 * (1 - smooth(s * 2.0)))
            ribbon(f"{name} tail {side}", pts, widths, x * 0.80 + y * (0.60 * side), mat, parent, folds, cut=width * 0.42)
    rings = []
    for k in range(9):
        a = -1 + 2 * k / 8
        r = math.sqrt(max(0.02, 1 - abs(a) ** 3))
        rings.append([o + z * 0.036 + y * (a * width * 0.40) + x * p + z * q for p, q in
                      (oval(math.tau * j / 28, size * 0.135 * r, size * 0.115 * r, 2.6) for j in range(28))])
    loft(f"{name} knot", rings, [mat], parent=parent, sharp=70)


def rounded(name, center, size, mat, parent, edge=0.014):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=edge, segments=3, profile=0.5, affect="EDGES")
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(50))
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.parent, ob.location = parent, center
    return ob


def gift(name, x, y, w, d, h, turned, paper, satin, z=None, band=0.13, tied=True):
    root = empty(name)
    root.location = (x, y, (min(ground(x + a * w * 0.4, y + b * d * 0.4) for a in (-1, 1) for b in (-1, 1)) - 0.02) if z is None else z)
    root.rotation_euler = (0, 0, math.radians(turned))
    lid = h * 0.26
    rounded(f"{name} box", (0, 0, (h - lid) / 2), (w, d, h - lid), paper, root)
    rounded(f"{name} lid", (0, 0, h - lid / 2), (w + 0.045, d + 0.045, lid), paper, root)
    for k, (a, b) in enumerate(((1, 0), (0, 1))):
        for low, high, grow in ((0.0, h - lid, 0.010), (h - lid, h + 0.005, 0.055)):
            size = (w + grow if a else band, d + grow if b else band, high - low)
            rounded(f"{name} band {k}{low:.2f}", (0, 0, (low + high) / 2), size, satin, root, 0.004)
    if tied:
        bow(f"{name} bow", (0, 0, h + 0.006), (1, 0.35, 0), (-0.35, 1, 0), UP, min(w, d) * 0.44, band * 1.15, satin, root, drop=0.0)
    return root


def bauble(name, x, y, r, mat, tip, z=None):
    """tip: where its cap points."""
    c = Vector((x, y, (ground(x, y) if z is None else z) + r * 0.86))
    a = Vector(tip).normalized()
    s = a.orthogonal().normalized()
    q = a.cross(s)
    rings = []
    for k in range(41):
        f = -math.pi / 2 + math.pi * (0.004 + 0.992 * k / 40)
        rings.append([c + a * (r * math.sin(f)) + (s * math.cos(math.tau * j / 64) + q * math.sin(math.tau * j / 64)) * (r * math.cos(f)) for j in range(64)])
    loft(name, rings, [mat], sharp=60)
    cylinder(f"{name} cap", c + a * (r * 0.955), c + a * (r * 1.12), r * 0.20, METAL, None, seg=32, bevel=0.18)
    hook = c + a * (r * 1.20)
    ring = [(hook + (a * math.cos(math.tau * i / 28) + s * math.sin(math.tau * i / 28)) * (r * 0.095),
             a * math.cos(math.tau * i / 28) + s * math.sin(math.tau * i / 28), q) for i in range(28)]
    sweep(f"{name} hook", ring, lambda i: [(r * 0.014 * math.cos(math.tau * j / 8), r * 0.014 * math.sin(math.tau * j / 8)) for j in range(8)],
          [METAL], loop=True)


def fir(name, x, y, heading, length, seed, lift=0.20):
    rnd, wood, needles = random.Random(seed), ([], []), ([], [])

    def grow(p, d, ln, r0, dense):
        n = max(6, int(ln / 0.045))
        pts, p, d = [], p.copy(), d.normalized()
        for i in range(n + 1):
            pts.append((p.copy(), d.copy()))
            d = (d + Vector((rnd.uniform(-1, 1) * 0.05, rnd.uniform(-1, 1) * 0.05, -0.42 / n))).normalized()
            p = p + d * (ln / n)
            p.z = max(p.z, ground(p.x, p.y) + 0.035)
        verts, faces = wood
        q = len(verts)
        for i, (c, t) in enumerate(pts):
            s = t.cross(UP).normalized()
            u, r = s.cross(t), r0 * (1 - 0.75 * i / n)
            verts.extend(c + s * (r * math.cos(math.tau * j / 6)) + u * (r * math.sin(math.tau * j / 6)) for j in range(6))
        faces.extend((q + i * 6 + j, q + i * 6 + (j + 1) % 6, q + (i + 1) * 6 + (j + 1) % 6, q + (i + 1) * 6 + j) for i in range(n) for j in range(6))
        verts, faces = needles
        count = int(ln * dense)
        for k in range(count):
            f = (k + rnd.random()) / count * n
            i = min(n - 1, int(f))
            c, t = pts[i][0].lerp(pts[i + 1][0], f - i), pts[i][1]
            s = t.cross(UP).normalized()
            a = math.radians(rnd.uniform(-112, 112))
            out = (t * rnd.uniform(0.45, 0.80) + s.cross(t) * math.cos(a) + s * math.sin(a)).normalized()
            long_ = 0.135 * rnd.uniform(0.75, 1.12) * (1 - 0.5 * max(0.0, (f / n - 0.78) / 0.22))
            b = out.cross(t).normalized() * 0.0062
            e = out.cross(b).normalized() * 0.0030
            q = len(verts)
            verts.extend((c + b, c + e, c - b, c - e, c + out * long_ * 0.72 + b * 0.8, c + out * long_ * 0.72 + e, c + out * long_ * 0.72 - b * 0.8,
                          c + out * long_ * 0.72 - e, c + out * long_))
            faces.extend((q + j, q + (j + 1) % 4, q + 4 + (j + 1) % 4, q + 4 + j) for j in range(4))
            faces.extend((q + 4 + j, q + 4 + (j + 1) % 4, q + 8) for j in range(4))
        return pts

    a = math.radians(heading)
    base = Vector((x, y, ground(x, y) + 0.05))
    main = grow(base, Vector((math.cos(a), math.sin(a), lift)), length, 0.017, 150)
    twigs = max(4, int(length * 7))
    for k in range(twigs):
        s = 0.12 + 0.74 * k / (twigs - 1)
        c, t = main[int(s * (len(main) - 1))]
        side = t.cross(UP).normalized() * (1 if k % 2 else -1)
        grow(c, t * 0.80 + side * rnd.uniform(0.60, 0.80) + UP * rnd.uniform(0.0, 0.16), length * (0.46 - 0.26 * s) * rnd.uniform(0.9, 1.1), 0.010, 150)
    mesh_object(f"{name} wood", *wood, [BARK], solid=False)
    mesh_object(f"{name} needles", *needles, [FIR], solid=False, sharp=80)


# a red bow on the headband: the headphones are the present
LEAN = math.radians(34)                       # towards the front, so the loops show their width from there too
bow("Headband bow", (0, 0, BAND_Z + BAND_B + 0.014), (1, 0, 0), (0, math.cos(LEAN), math.sin(LEAN)), (0, -math.sin(LEAN), math.cos(LEAN)),
    0.30, 0.125, RED_SATIN, turn, drop=0.10, lift=22.0)

# ---------- the ground, the stand and what lies around it ----------
GROUND_Z = FLOOR_Z - 0.17


def ground(x, y):
    r = math.hypot(x, y)
    wave = 0.10 * noise.noise(Vector((x * 0.8, y * 0.8, 3.1))) + 0.036 * noise.noise(Vector((x * 2.6, y * 2.6, 8.4)))
    fine = 0.012 * noise.noise(Vector((x * 8.0, y * 8.0, 1.7))) + 0.005 * noise.noise(Vector((x * 19.0, y * 19.0, 5.2)))
    heap = 0.055 * math.exp(-((r - 1.17) / 0.17) ** 2) * (1 + 0.7 * noise.noise(Vector((x * 2.2, y * 2.2, 6.0))))
    back = (0.20 + 0.16 * noise.noise(Vector((x * 0.45, 0.4, 2.0)))) * smooth((y - 0.8) / 3.0) - 2.2 * smooth((y - 4.0) / 3.2)
    return GROUND_Z + wave * smooth((r - 0.9) / 1.1) + fine + heap + back


floor.hide_render = not FLOATS                # the studio floor: gone, except as a bounce for the exploded view
floor_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.30, 0.37, 0.48, 1.0)

if FLOATS:
    cam = tall if TALL else wide
    lens, dist = 70.0, 9.6
    for f in range(FILM[0], FILM[1] + 1):       # the same moves, a little further back: the bow needs room
        swing, out = math.sin(math.pi * (f - FILM[0]) / LOOP) ** 2, opened("Face", f)
        if TALL:
            aim(cam, 34 + 6 * swing, 9 + 7 * swing, 8.9 + 1.5 * out, (0.20 * out, 0, 0.575 - 0.20 * out), roll=90.0)
        else:
            aim(cam, 34 + 8 * swing, 9 + 7 * swing, 9.3 + 1.0 * out, (0.12 * out, 0, 0.570 - 0.23 * out))
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
    set_linear(cam)
else:
    lens, dist = 90.0, 11.5 if TALL else 12.7
    cam = camera("Stage", lens, dof=(dist - 0.15, 1.9))
    aim(cam, 0, 7.0, dist, (0, 0, 0.66 if TALL else 0.455))
    step, xs, ys = 0.045, 250, 262
    verts = [(-5.6 + i * step, -4.9 + j * step, ground(-5.6 + i * step, -4.9 + j * step)) for j in range(ys) for i in range(xs)]
    faces = [(j * xs + i, j * xs + i + 1, (j + 1) * xs + i + 1, (j + 1) * xs + i) for j in range(ys - 1) for i in range(xs - 1)]
    mesh_object("Snow", verts, faces, [SNOW], solid=False, sharp=180)
    cylinder("Stand", (0, 0, GROUND_Z - 0.10), (0, 0, FLOOR_Z), 1.08, LACQUER, None, seg=200, bevel=0.016)
    for k, (z, r) in enumerate(((FLOOR_Z - 0.030, 0.0085), (FLOOR_Z - 0.052, 0.0045))):
        ring = [(Vector((1.081 * math.cos(math.tau * i / 200), 1.081 * math.sin(math.tau * i / 200), z)),
                 Vector((math.cos(math.tau * i / 200), math.sin(math.tau * i / 200), 0)), UP) for i in range(200)]
        sweep(f"Stand line {k}", ring, lambda i: [(r * math.cos(math.tau * j / 10), r * math.sin(math.tau * j / 10)) for j in range(10)], [METAL], loop=True)

    if TALL:
        gift("Gift A", -1.16, 1.62, 0.92, 0.92, 0.78, 20, RED_PAPER, GOLD_SATIN)
        gift("Gift B", 1.18, 1.72, 0.98, 0.86, 0.60, -16, CREAM_PAPER, RED_SATIN)
        balls = ((-0.86, -1.20, 0.200, RED_BALL, (-0.5, -0.2, 0.9)), (-0.52, -1.62, 0.135, GOLD_BALL, (0.7, -0.3, 0.6)),
                 (-1.12, -1.66, 0.100, PEARL, (-0.3, 0.2, 1.0)), (0.92, -1.12, 0.165, MATT_BALL, (0.6, -0.2, 0.8)),
                 (0.62, -1.56, 0.115, RED_BALL, (-0.6, -0.4, 0.7)), (1.10, -1.58, 0.150, RED_BALL, (0.3, -0.5, 0.9)),
                 (-0.62, -2.56, 0.165, RED_BALL, (0.5, -0.2, 0.8)), (0.80, -2.42, 0.190, GOLD_BALL, (-0.5, -0.3, 0.8)), (0.46, -2.72, 0.095, PEARL, (0.4, -0.2, 0.9)))
        branches = ((-0.98, -0.88, 236, 1.15), (-1.16, -0.52, 205, 0.95), (0.98, -0.88, -56, 1.15), (1.16, -0.52, -25, 0.95), (-1.22, 0.5, 160, 0.9), (1.22, 0.5, 20, 0.9),
                    (-1.42, -2.32, -14, 1.05), (-1.30, -2.74, 12, 0.85), (1.46, -2.20, 190, 1.05), (1.36, -2.70, 170, 0.80))
        string = ((-1.7, -0.7), (-1.22, -1.12), (-0.80, -1.46), (-0.30, -1.36), (0.10, -1.62), (0.42, -1.30), (0.84, -1.42), (1.24, -1.24), (1.75, -0.9))
    else:
        gift("Gift A", -2.02, 1.22, 0.98, 0.94, 0.82, 21, RED_PAPER, GOLD_SATIN)
        gift("Gift B", 2.02, 1.22, 1.10, 0.92, 0.60, -15, CREAM_PAPER, RED_SATIN, tied=False)
        gift("Gift C", 2.06, 1.24, 0.62, 0.56, 0.44, 12, GREEN_PAPER, GOLD_SATIN, z=ground(2.02, 1.22) + 0.555, band=0.085)
        balls = ((-1.46, -0.10, 0.205, RED_BALL, (-0.5, -0.2, 0.9)), (-1.80, -0.44, 0.145, GOLD_BALL, (0.7, -0.4, 0.6)),
                 (-1.33, -0.66, 0.100, PEARL, (-0.4, -0.2, 0.9)), (-2.16, -0.06, 0.120, RED_BALL, (-0.6, 0.1, 0.8)),
                 (1.52, -0.02, 0.180, MATT_BALL, (0.5, -0.2, 0.9)), (1.90, -0.34, 0.165, RED_BALL, (0.6, -0.4, 0.7)),
                 (1.40, -0.64, 0.110, RED_BALL, (-0.6, -0.3, 0.8)), (2.24, -0.02, 0.105, PEARL, (0.3, -0.3, 0.9)))
        branches = ((-1.20, 0.32, 172, 1.50), (-1.22, 0.02, 200, 1.25), (-1.10, -0.40, 222, 0.85), (-1.30, 0.62, 146, 1.10),
                    (1.20, 0.32, 8, 1.50), (1.22, 0.02, -20, 1.25), (1.10, -0.40, -42, 0.85), (1.30, 0.62, 34, 1.10))
        string = ((-3.2, 0.20), (-2.45, -0.18), (-1.98, -0.62), (-1.52, -0.40), (-1.12, -0.86), (-0.60, -1.17), (0.0, -1.27), (0.60, -1.17),
                  (1.12, -0.88), (1.60, -0.44), (2.05, -0.66), (2.50, -0.16), (3.2, 0.16))
    for i, (x, y, r, mat, tip) in enumerate(balls):
        bauble(f"Bauble {i}", x, y, r, mat, tip)
    for i, (x, y, heading, length) in enumerate(branches):
        fir(f"Fir {i}", x, y, heading, length, 40 + i)

    # a string of small warm lights
    line = [Vector((x, y, 0)) for x, y in string]
    line = [line[0] * 2 - line[1]] + line + [line[-1] * 2 - line[-2]]
    pts = []
    for a, b, c, d in zip(line, line[1:], line[2:], line[3:]):
        for k in range(24):
            t = k / 24
            pts.append(((b * 2) + (c - a) * t + (a * 2 - b * 5 + c * 4 - d) * t * t + (b * 3 - a - c * 3 + d) * t ** 3) / 2)
    for p in pts:
        p.z = ground(p.x, p.y) + 0.014
    path = []
    for i, p in enumerate(pts):
        tang = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        s = tang.cross(UP).normalized()
        path.append((p, s, s.cross(tang)))
    sweep("String", path, lambda i: [(0.0045 * math.cos(math.tau * j / 6), 0.0045 * math.sin(math.tau * j / 6)) for j in range(6)], [WIRE], solid=False)
    bulbs, run, k = [], 0.0, 0
    for p, q in zip(pts, pts[1:]):
        run += (q - p).length
        if run > 0.165:
            run, k = 0.0, k + 1
            side = (q - p).cross(UP).normalized() * (0.018 if k % 2 else -0.018)
            bulbs.append(p + side + UP * 0.016)
    verts, faces = [], []
    for c in bulbs:
        q = len(verts)
        for a in range(7):
            f = -math.pi / 2 + math.pi * (0.03 + 0.94 * a / 6)
            verts.extend(c + Vector((0.017 * math.cos(f) * math.cos(math.tau * j / 12), 0.017 * math.cos(f) * math.sin(math.tau * j / 12), 0.023 * math.sin(f)))
                         for j in range(12))
        faces.extend((q + a * 12 + j, q + a * 12 + (j + 1) % 12, q + (a + 1) * 12 + (j + 1) % 12, q + (a + 1) * 12 + j) for a in range(6) for j in range(12))
    mesh_object("Bulbs", verts, faces, [lamp("Bulb", (1.0, 0.60, 0.24), 26.0)], solid=False)
    inside = (Matrix.Translation(cam.location) @ cam.rotation_quaternion.to_matrix().to_4x4()).inverted()
    discs("Bulb glow", [(p.x, p.y, p.z + 0.04, 0.15) for p in (inside @ c for c in bulbs)], dots("Bulb glow", (1.0, 0.56, 0.20), 1.5, 0.50)[0], cam, HALO)


# ---------- far lights and falling snow: they hang on the camera ----------
def frame_at(depth):
    long_ = depth * 18.0 / lens
    return (long_ * 9 / 16, long_) if TALL else (long_, long_ * 9 / 16)


def twinkle(em, base, turns, phase, depth=0.35):
    for i in range(17):
        em.inputs["Strength"].default_value = base * (1 + depth * math.sin(math.tau * (turns * i / 16 + phase)))
        em.inputs["Strength"].keyframe_insert("default_value", frame=FIRST + LOOP * i / 16)


rnd = random.Random(1224)
far = dist + 17.0
hw, hh = frame_at(far)
WARM, AMBER, RED, COOL = (1.0, 0.74, 0.42), (1.0, 0.50, 0.15), (1.0, 0.085, 0.06), (0.52, 0.76, 1.0)
if SHOT == "turn_tall":
    cx, low, high = -0.16 * hw, -0.20 * hh, 0.86 * hh
elif SHOT == "open_tall":
    cx, low, high = 0.44 * hw, -1.02 * hh, -0.30 * hh
else:
    cx, low, high = -0.62 * hw, (-0.92 if FLOATS else -0.30) * hh, 0.88 * hh
half = 0.37 * (high - low)

# the tree itself: a dark green shape, far out of focus
verts, faces, fade = [], [], []
for j in range(25):
    v = j / 24
    for i in range(25):
        u = -1 + i / 12
        verts.append((cx + u * half * (1 - v) * 1.18, low + (high - low) * v, -far - 0.6))
        fade.append(smooth((1 - abs(u)) * 1.25) * smooth(v * 5) * smooth((1 - v) * 7))
faces = [(j * 25 + i, j * 25 + i + 1, (j + 1) * 25 + i + 1, (j + 1) * 25 + i) for j in range(24) for i in range(24)]
tree = mesh_object("Tree", verts, faces, [dots("Tree", (0.014, 0.072, 0.044), 1.0, 0.78)[0]], parent=cam, solid=False)
tree.data.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)

groups = {}
for i in range(104):
    v = 1 - math.sqrt(rnd.random() * 0.97 + 0.01)
    x, y = cx + rnd.uniform(-1, 1) * half * (1 - v), low + (high - low) * (0.04 + 0.92 * v)
    pick = rnd.random()
    key = (WARM if pick < 0.46 else AMBER if pick < 0.80 else RED if pick < 0.95 else COOL, i % 3)
    groups.setdefault(key, []).append((x, y, -far - rnd.uniform(-0.5, 0.5), hh * rnd.uniform(0.024, 0.050) * (1 - 0.25 * v) * (0.52 if SHOT == "open_tall" else 0.72 if TALL else 1.0)))
verts, faces, fade, r = [(cx, high + hh * 0.01, -far)], [], [1.0], hh * (0.050 if SHOT == "open_tall" else 0.065 if TALL else 0.088)         # the star on top
for share, a in ((0.72, 1.0), (1.0, 0.0)):
    for j in range(10):
        q = r * share * (1.0 if j % 2 == 0 else 0.46)
        verts.append((cx + q * math.sin(math.tau * j / 10), high + hh * 0.01 + q * math.cos(math.tau * j / 10), -far))
        fade.append(a)
for j in range(10):
    k = (j + 1) % 10
    faces += [(0, 1 + j, 1 + k), (1 + j, 11 + j, 11 + k, 1 + k)]
star = mesh_object("Star", verts, faces, [dots("Star", (1.0, 0.80, 0.46), 1.7, 1.0)[0]], parent=cam, solid=False)
star.data.attributes.new("fade", "FLOAT", "POINT").data.foreach_set("value", fade)
discs("Star glow", [(cx, high + hh * 0.01, -far + 0.1, r * 3.4)], dots("Star glow", (1.0, 0.66, 0.28), 1.0, 0.42)[0], cam, HALO)
for i in range(0 if FLOATS else 34):                                         # windows and lamps along the horizon
    x, y = rnd.uniform(-1.05, 1.05) * hw, rnd.uniform(-0.26, -0.02) * hh
    groups.setdefault((rnd.choice((WARM, AMBER, AMBER)), 10 + i % 2), []).append((x, y, -far - 1.5, hh * rnd.uniform(0.012, 0.030)))
for n, (key, items) in enumerate(sorted(groups.items(), key=lambda kv: str(kv[0]))):
    color, kind = key
    base, alpha = (1.15, 0.50) if kind < 9 else (0.80, 0.42)
    mat, em = dots(f"Light {n}", color, base, alpha)
    discs(f"Lights {n}", items, mat, cam, BOKEH)
    if kind < 9:
        twinkle(em, base, 1 + n % 2, n * 0.37)

for name, near, deep, count, r0, r1, alpha, part in (("near", dist * 0.45, dist * 0.80, 46, 0.010, 0.024, 0.50, 1), ("mid", dist * 0.82, dist * 1.12, 120, 0.007, 0.0155, 0.90, 1),
                                                     ("deep", dist * 1.15, dist * 1.9, 230, 0.011, 0.024, 0.72, 2)):
    w, h = frame_at(deep)
    P = 2.2 * h / part
    items = []
    for i in range(count):
        z = rnd.uniform(near, deep)
        x, y, r = rnd.uniform(-1.08, 1.08) * w, rnd.random() * P, rnd.uniform(r0, r1)
        items.extend((x, y + P * k - 1.1 * h, -z, r) for k in range(part + 1))
    fall = discs(f"Snowfall {name}", items, dots(f"Flakes {name}", (0.93, 0.96, 1.0), 1.0, alpha)[0], cam, SOFT, 14)
    for i in range(25):
        fall.location = (0.05 * math.sin(math.tau * i / 24), -P * i / 24, 0)
        fall.keyframe_insert("location", frame=FIRST + LOOP * i / 24)
    set_linear(fall)

# ---------- what moves ----------
if SHOT == "snow":
    WHITE = pbr("All snow", (0.46, 0.50, 0.58), 0.60, Specular_IOR_Level=0.30)
    add_bump(WHITE, grain(46.0, 8.0), 0.55, 0.010)
    for ob in turn.children_recursive:
        if ob.type in ("MESH", "FONT"):
            ob.data.materials.clear()
            ob.data.materials.append(WHITE)
elif SHOT == "stills":
    # (turn of the headphones, camera: azimuth, elevation, distance, target, lens, f-stop, focus)
    LOOKS = ((-38, 0, 7.0, 12.7, (0, 0, 0.455), 90, 1.9, 12.55), (0, 0, 5.0, 12.7, (0, 0, 0.455), 90, 1.9, 12.55),
             (-90, 0, 6.0, 12.7, (0, 0, 0.455), 90, 1.9, 12.10), (-50, 0, 9.0, 5.6, (0.10, 0, 0.56), 95, 2.0, 4.90))
    for f, (angle, az, el, d, target, mm, stop, focus) in enumerate(LOOKS, 1):
        turn.rotation_euler = (0, 0, math.radians(angle))
        turn.keyframe_insert("rotation_euler", index=2, frame=f)
        aim(cam, az, el, d, target)
        cam.data.lens, cam.data.dof.aperture_fstop, cam.data.dof.focus_distance = mm, stop, focus
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        cam.data.keyframe_insert("lens", frame=f)
        cam.data.keyframe_insert("dof.aperture_fstop", frame=f)
        cam.data.keyframe_insert("dof.focus_distance", frame=f)
elif not FLOATS:
    for f, angle in ((1, -38), (1 + LOOP, -38 - 360)):
        turn.rotation_euler = (0, 0, math.radians(angle))
        turn.keyframe_insert("rotation_euler", index=2, frame=f)
    set_linear(turn)

scene.camera = cam
scene.frame_start, scene.frame_end = (268, 268) if SHOT == "snow" else (1, 4) if SHOT == "stills" else (FIRST, FIRST + LOOP - 1)
