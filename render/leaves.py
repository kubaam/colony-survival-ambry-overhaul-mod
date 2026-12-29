"""Leaf clumps and bark for the add-on's real trees.
  blender -b --factory-startup -P leaves.py -- render OUT [set ...]   renders every clump (colour, normal, alpha) into OUT
  python leaves.py pack OUT FILE                                      bark, mip maps that keep the leaf area, DXT5, one gzipped file
Everything is modelled here: outlines, veins, twigs, needles, petals. No picture from outside is used."""
import sys, os, math
import numpy as np

SIZE = 1024
VARIANTS = 2
# order = texture layers / VARIANTS, same order as Trees.Sets in Trees.cs
SETS = ('oak', 'beech', 'birch', 'maple', 'cherry', 'spruce', 'box', 'berry')


# ---------------------------------------------------------------- leaves: grids of points (length x width) in the plane, tip along +y
def blade(profile, n=22, m=9, fold=.25, curl=.3, tooth=0, teeth=0):
    s = np.linspace(0, 1, n); t = np.linspace(-1, 1, m)
    w = profile(s)
    if teeth: w = w * (1 + tooth * (((s * teeth) % 1) - .5) * (s > .06))
    x = w[:, None] * t[None]; y = np.repeat(s[:, None], m, 1)
    y = y + (np.abs(t)[None] * w[:, None]) * .18 * (1 - s[:, None])                     # side veins point forward
    z = fold * np.abs(x) - curl * (s[:, None] - .25) ** 2
    return np.stack([x, y, z], -1), np.stack([np.repeat(t[None], n, 0), np.repeat(s[:, None], m, 1)], -1)


def oval(wide, low=1.0, high=1.0):
    return lambda s: wide * np.sin(np.pi * np.clip(s, 0, 1) ** low) ** high + .004


def oak(s):
    body = .30 * np.sin(np.pi * s ** .8) ** .7 * (.55 + .6 * s)
    return np.maximum(body * (1 + .36 * np.cos(s * 2 * np.pi * 4.2 + .6)), .012)


LEAF = {
    'oak': [blade(oak, 34, 9, .18, .35)],
    'beech': [blade(oval(.31, .82, .85), 26, 9, .22, .3, .10, 12)],
    'birch': [blade(oval(.36, .62, 1.05), 26, 9, .15, .35, .16, 11)],
    'box': [blade(oval(.27, .95, .75), 14, 7, .35, .15)],
    'berry': [blade(oval(.34, .85, .85), 24, 9, .25, .35, .12, 10)],
}
# a maple leaf is five blades that share the stalk
LEAF['maple'] = [(lambda g, a, k: (np.stack([(g[0][..., 0] * math.cos(a) + g[0][..., 1] * math.sin(a)) * k, (g[0][..., 1] * math.cos(a) - g[0][..., 0] * math.sin(a)) * k + .22, g[0][..., 2] * k + .002 * i], -1), g[1]))(
    blade(lambda s: .21 * np.sin(np.pi * s ** .72) ** .8 * (1 + .30 * np.cos(s * 2 * np.pi * 2.6 + 2.6)) + .004, 26, 7, .15, .3), a, k)
    for i, (a, k) in enumerate(((0, .78), (.80, .70), (-.80, .70), (1.62, .44), (-1.62, .44)))]
PETAL = blade(lambda s: .40 * np.sin(np.pi * np.clip(s * .93 + .03, 0, 1) ** .75) ** .7 * (1 - .25 * (s > .93)), 10, 7, -.18, -.35)

# leaves on a card about 1.3 m wide: (number, length as part of the card, spread of tilt)
PLAN = {'oak': (330, .115, .7), 'beech': (430, .098, .65), 'birch': (560, .074, .85), 'maple': (270, .105, .75), 'cherry': (420, .056, .8), 'box': (900, .056, .8), 'berry': (300, .105, .75)}


class Heap:
    def __init__(s): s.v = []; s.f = []; s.c = []; s.n = 0

    def grid(s, p, col):
        n, m = p.shape[:2]; i = np.arange((n - 1) * m).reshape(n - 1, m)[:, :-1].ravel() + s.n
        s.v.append(p.reshape(-1, 3)); s.c.append(np.broadcast_to(col, (n, m, 3)).reshape(-1, 3)); s.f.append(np.stack([i, i + 1, i + m + 1, i + m], 1)); s.n += n * m

    def tube(s, pts, r0, r1, col, sides=7):
        pts = np.asarray(pts, float); n = len(pts); t = np.gradient(pts, axis=0); t /= np.linalg.norm(t, axis=1)[:, None] + 1e-9
        a = np.cross(t, (0, 0, 1.)); a /= np.linalg.norm(a, axis=1)[:, None] + 1e-9; b = np.cross(t, a); g = np.linspace(0, 2 * np.pi, sides + 1)
        r = np.linspace(r0, r1, n)[:, None, None]
        s.grid(pts[:, None] + r * (np.cos(g)[None, :, None] * a[:, None] + np.sin(g)[None, :, None] * b[:, None]), col)


def turn(rng, tilt, yaw):
    """Leaf plane mostly towards the viewer (+z), tip in direction yaw."""
    c, s = math.cos(yaw), math.sin(yaw); r = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])
    a, b = rng.normal(0, tilt, 2); ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    return r @ np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]) @ np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])


def veins(uv, k, tone, tip):
    t, s = np.abs(uv[..., 0]), uv[..., 1]
    mid = np.exp(-(t * 11) ** 2); side = np.clip(np.cos((s - t * .22) * 2 * np.pi * k), 0, 1) ** 8 * (t < .92)
    c = tone[None, None] * (1 + .10 * mid + .08 * side - .10 * t)[..., None]
    return c * (1 + tip * (s ** 2)[..., None] * np.array([.35, .10, -.3]))


def twigs(rng, count, wood, heap, spread=1.0):
    """A small branch with side shoots; returns places for leaves (position, direction)."""
    out = []
    def shoot(p, a, length, r, depth):
        pts = [np.array(p, float)]; n = 9
        for i in range(n):
            a += rng.normal(0, .16); z = pts[-1][2] + rng.normal(0, .02)
            q = pts[-1] + np.array([math.sin(a), math.cos(a), 0]) * length / n; q[2] = z
            if math.hypot(q[0], q[1]) > .36 and len(pts) > 2: break
            pts.append(q)
            if depth < 2 and i > 0 and rng.random() < (.95 if depth == 0 else .55): shoot(q, a + rng.choice((-1, 1)) * rng.uniform(.5, 1.25), length * rng.uniform(.42, .68) * (1.15 - .4 * i / n), r * .55, depth + 1)
            if depth or i > 1: out.append((q, a))
        heap.tube(pts, r, r * .35, wood, 6)
    for a in (-.9 * spread, 0, .9 * spread): shoot((rng.normal(0, .02), -.44 + abs(a) * .14, -.05), a * .75 + rng.normal(0, .12), .70 - .10 * abs(a), .0065, 0)
    for _ in range(5): shoot((rng.normal(0, .13), rng.normal(-.05, .13), -.08), rng.uniform(-1.6, 1.6), .28, .003, 1)
    return out


def clump(kind, seed):
    rng = np.random.default_rng(1000 * (SETS.index(kind) + 1) + seed); h = Heap(); wood = np.array([.20, .145, .10])
    if kind == 'spruce':
        needle(rng, h); return h
    count, size, tilt = PLAN[kind]
    places = twigs(rng, count, wood, h); ends = np.array([q[0][:2] for q in places])
    lumps = rng.uniform(-.40, .40, (16, 2)); lumps = lumps[np.hypot(*lumps.T) < .40]                       # leaves sit in tufts, with holes between them
    while count:
        c = lumps[rng.integers(len(lumps))] + rng.normal(0, .085, 2) if rng.random() < .72 else rng.uniform(-.45, .45, 2)
        ang = math.atan2(c[1], c[0]); keep = .415 * (1 + .10 * math.sin(3 * ang + seed) + .07 * math.sin(7 * ang + 2 * seed))
        if math.hypot(*c) > keep: continue
        count -= 1; d = ((ends - c) ** 2).sum(1); q, a = places[int(d.argmin())]; near = min(1, .06 / (math.sqrt(d.min()) + 1e-6))
        p = np.array([*(c * (1 - .5 * near) + q[:2] * .5 * near), rng.uniform(-.14, .16)]); a = a if d.min() < .01 else ang + math.pi / 2 * 0 + rng.normal(0, .6)
        k = size * rng.uniform(.68, 1.18); deep = np.clip(.80 + p[2] * 1.5, .55, 1.05)            # leaves behind are darker: light is lost inside a clump
        if kind == 'cherry' and rng.random() < .88:
            m = turn(rng, .55, rng.uniform(0, 6.28)); pink = np.array([.93, .70, .78]) * rng.uniform(.88, 1.05) + np.array([.04, .05, .04]) * rng.random()
            for j in range(5):
                g, uv = PETAL; r = turn(rng, .05, j * 1.2566); q = (g + (0, .10, 0)) @ r.T
                c = pink[None, None] * (1 - .30 * np.exp(-uv[..., 1:] * 4) * np.array([.1, .9, .5])) * deep
                h.grid(q @ m.T * k + p, np.clip(c, 0, 1))
            for j in range(6):
                d = rng.normal(0, 1, 3) * (.16, .16, 0) + (0, 0, .28); h.tube(np.array([[0, 0, .02], d * .6, d]) @ m.T * k + p, .0006, .0012, np.array([.85, .62, .25]), 4)
            continue
        young = rng.random() ** 3
        tone = np.array([.62, .62, .62]) * rng.uniform(.80, 1.16) * (1 + young * np.array([.18, .16, -.08])) * (1 + rng.normal(0, .012, 3)) * deep
        if kind == 'cherry': tone = np.array([.26, .38, .14]) * deep; k *= 1.3
        if kind == 'berry': tone = tone * np.array([.30, .56, .20]) / .62
        m = turn(rng, tilt, -a + rng.choice((-1, 1)) * rng.uniform(.3, 1.3)); dry = rng.random() < .06
        for g, uv in LEAF['birch' if kind == 'cherry' else kind]:
            bend = g.copy(); bend[..., 2] += rng.uniform(-.25, .10) * g[..., 1] ** 2
            h.grid(bend @ m.T * k + p, np.clip(veins(uv, 9, tone, .5 if dry else .12), 0, 1))
        stalk = np.array([[0, -.22, 0], [0, -.1, .01], [0, .05, 0]]) @ m.T * k + p; h.tube(stalk, .0016, .0012, np.array([.40, .42, .24]), 4)
    if kind == 'berry':
        for _ in range(26):
            c = np.array([*places[rng.integers(len(places))][0][:2], .16])                              # berries hang on twigs among the leaves
            while math.hypot(*c[:2]) > .27: c[:2] = places[rng.integers(len(places))][0][:2]
            for _ in range(rng.integers(3, 7)):
                q = c + rng.normal(0, 1, 3) * (.020, .020, .006); u, w = np.meshgrid(np.linspace(0, np.pi, 9), np.linspace(0, 2 * np.pi, 13), indexing='ij')
                b = np.stack([np.sin(u) * np.cos(w), np.sin(u) * np.sin(w), np.cos(u)], -1); red = np.array([.62, .055, .07]) * rng.uniform(.7, 1.15)
                h.tube(np.array([c - (0, .012, .05), (c + q) / 2 + (0, .004, 0), q]), .0022, .0016, np.array([.22, .28, .10]), 4)
                h.grid(b * .0145 + q, np.clip(red + np.exp(-((b - (.4, .5, .75)) ** 2).sum(-1) * 14)[..., None] * .5, 0, 1))
    return h


def needle(rng, h):
    """Flat spray of spruce: a middle shoot with side shoots, all covered with needles, hanging a little."""
    shoots = []
    def shoot(p, a, length, r):
        n = 14; pts = [np.array(p, float)]
        for i in range(n):
            a += rng.normal(0, .035); pts.append(pts[-1] + np.array([math.sin(a), math.cos(a), rng.normal(0, .06)]) * length / n)
        h.tube(pts, r, r * .4, np.array([.30, .19, .11]), 5); shoots.append((pts, length)); return pts, a
    base = (0, -.47, 0)
    for lean, reach in ((0, .93), (-.40, .80), (.40, .80), (-.80, .62), (.80, .62), (-1.25, .42), (1.25, .42)):      # narrow fingers with air between them, so that far cards still read as twigs
        pts, a = shoot(base if lean == 0 else (0, -.45 + .09 * abs(lean), -.03), lean, reach, .007)
        for i in range(2, 14):
            for side in (-1, 1): shoot(pts[i], lean + side * rng.uniform(.50, .85), .19 * reach * (1.15 - i / 17) * rng.uniform(.6, 1.2), .0028)
    v = []; c = []
    for pts, length in shoots:
        pts = np.array(pts); m = max(14, int(length * 900)); t = rng.random(m) * (len(pts) - 1); i = np.minimum(t.astype(int), len(pts) - 2); f = (t - i)[:, None]
        p = pts[i] * (1 - f) + pts[i + 1] * f; d = pts[i + 1] - pts[i]; d /= np.linalg.norm(d, axis=1)[:, None]
        side = np.stack([d[:, 1], -d[:, 0], np.zeros(m)], 1); ang = rng.uniform(0, 2 * np.pi, m)[:, None]
        out = side * np.cos(ang) + np.array([0, 0, 1.]) * np.sin(ang) * .8; dirn = d * rng.uniform(.45, .95, (m, 1)) + out * .85; dirn /= np.linalg.norm(dirn, axis=1)[:, None]
        L = rng.uniform(.015, .025, (m, 1)); w = np.cross(dirn, rng.normal(0, 1, (m, 3)) + (0, 0, 2.)); w /= np.linalg.norm(w, axis=1)[:, None]; w *= .0015
        tone = np.array([.60, .62, .60]) * rng.uniform(.62, 1.15, (m, 1)) * (1 + (t[:, None] / len(pts) > .82) * np.array([.22, .20, -.05])) * np.clip(.85 + 2 * out[:, 2:], .55, 1.05)
        v.append(np.stack([p - w, p + w, p + dirn * L + w * .5, p + dirn * L - w * .5], 1)); c.append(np.repeat(tone[:, None], 4, 1))
    v = np.concatenate(v); c = np.concatenate(c); n = len(v)
    h.v.append(v.reshape(-1, 3)); h.c.append(np.clip(c, 0, 1).reshape(-1, 3)); h.f.append(np.arange(n * 4).reshape(n, 4) + h.n); h.n += n * 4


def render(out, only):
    import bpy
    os.makedirs(out, exist_ok=True); sc = bpy.context.scene
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1; cam.location = (0, 0, 5); sc.camera = cam
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 24; sc.cycles.use_denoising = False; sc.cycles.max_bounces = 2; sc.render.film_transparent = True; sc.render.resolution_x = sc.render.resolution_y = SIZE; sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = 'Raw'; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'; sc.render.image_settings.color_depth = '8'; sc.render.dither_intensity = 0
    mats = []
    for name in ('colour', 'normal'):
        m = bpy.data.materials.new(name); m.use_nodes = True; t = m.node_tree; t.nodes.clear(); o = t.nodes.new('ShaderNodeOutputMaterial'); e = t.nodes.new('ShaderNodeEmission'); t.links.new(e.outputs[0], o.inputs[0])
        if name == 'colour':
            a = t.nodes.new('ShaderNodeAttribute'); a.attribute_name = 'col'; ao = t.nodes.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = .07; ao.samples = 8
            r = t.nodes.new('ShaderNodeMapRange'); r.inputs[3].default_value = .42; t.links.new(ao.outputs['AO'], r.inputs[0])
            x = t.nodes.new('ShaderNodeVectorMath'); x.operation = 'SCALE'; t.links.new(a.outputs['Color'], x.inputs[0]); t.links.new(r.outputs[0], x.inputs[3]); t.links.new(x.outputs[0], e.inputs[0])
        else:
            g = t.nodes.new('ShaderNodeNewGeometry'); s = t.nodes.new('ShaderNodeVectorMath'); s.operation = 'MULTIPLY_ADD'; s.inputs[1].default_value = (.5, .5, .5); s.inputs[2].default_value = (.5, .5, .5); t.links.new(g.outputs['Normal'], s.inputs[0]); t.links.new(s.outputs[0], e.inputs[0])
        mats.append(m)
    for kind in SETS:
        if only and kind not in only: continue
        for v in range(VARIANTS):
            h = clump(kind, v); me = bpy.data.meshes.new('clump'); me.from_pydata(np.concatenate(h.v).tolist(), [], np.concatenate(h.f).tolist())
            a = me.attributes.new('col', 'FLOAT_COLOR', 'POINT'); c = np.concatenate(h.c); a.data.foreach_set('color', np.concatenate([c, np.ones((len(c), 1))], 1).astype('f').ravel())
            me.shade_smooth(); ob = bpy.data.objects.new('clump', me); sc.collection.objects.link(ob); me.materials.append(mats[0])
            for i, name in enumerate(('colour', 'normal')):
                me.materials[0] = mats[i]; sc.render.filepath = f'{out}/{kind}{v}_{name}.png'; bpy.ops.render.render(write_still=True)
            print('CLUMP', kind, v, len(c)); bpy.data.objects.remove(ob); bpy.data.meshes.remove(me)


# ---------------------------------------------------------------- packing
def noise(n, cells, rng, power=1.0):
    """Tiling smooth noise with (across, up) waves."""
    f = np.fft.fft2(rng.normal(0, 1, (n, n))); y = np.fft.fftfreq(n) * n; x = np.fft.fftfreq(n) * n
    r = np.sqrt((x[None] / cells[0]) ** 2 + (y[:, None] / cells[1]) ** 2); g = np.fft.ifft2(f * np.exp(-r ** 2) * (r > 0)).real; return g / g.std()


def ridges(n, rng, across, up, warp):
    """Plates of bark: distance to the nearest crack of a stretched, warped cell pattern."""
    pts = np.stack([(np.arange(across * up) % across + rng.random(across * up)) / across, (np.arange(across * up) // across + rng.random(across * up)) / up], 1)
    yy, xx = np.mgrid[0:n, 0:n] / n; xx = xx + warp * noise(n, (4, 6), rng); yy = yy + warp * 2 * noise(n, (3, 4), rng)
    a = np.full((n, n), 9.); b = np.full((n, n), 9.); who = np.zeros((n, n), int)
    for i, (px, py) in enumerate(pts):
        dx = (xx - px + .5) % 1 - .5; dy = (yy - py + .5) % 1 - .5; d = np.sqrt((dx * across) ** 2 + (dy * up) ** 2); near = d < a
        b = np.where(near, a, np.minimum(b, d)); who = np.where(near, i, who); a = np.where(near, d, a)
    return np.clip((b - a) * 1.6, 0, 1), rng.random(len(pts))[who]


def bark(kind, seed):
    """Bark of one kind; the picture covers about 1.1 m each way. Oak: long broken plates; spruce: small scales; beech: smooth and grey; birch: white with dark bands."""
    rng = np.random.default_rng(seed); n = SIZE; grit = noise(n, (220, 160), rng); fibre = noise(n, (150, 12), rng); blot = noise(n, (6, 5), rng)
    if kind == 'oak':
        plate, tone = ridges(n, rng, 25, 6, .010); small, t2 = ridges(n, rng, 36, 24, .006); h = np.clip(.18 + .82 * plate ** .5 * (.62 + .38 * small ** .5) + .10 * fibre + .05 * grit, 0, 1.2); dark, light, moss = (.17, .155, .135), (.47, .44, .385), .35; tone = .6 * tone + .4 * t2
    elif kind == 'spruce':
        plate, tone = ridges(n, rng, 26, 19, .008); h = np.clip(.15 + .80 * plate ** .5 + .05 * fibre + .05 * grit, 0, 1.2); dark, light, moss = (.16, .145, .13), (.41, .37, .335), .15
    elif kind == 'beech':
        ring = noise(n, (9, 60), rng); h = np.clip(.62 + .05 * ring + .05 * fibre + .03 * grit, 0, 1.2); tone = np.clip(.5 + .22 * blot, 0, 1); dark, light, moss = (.27, .265, .25), (.53, .525, .50), .25
    else:
        yy, xx = np.mgrid[0:n, 0:n] / n; h = np.full((n, n), .9) + .03 * grit + .03 * noise(n, (8, 70), rng); tone = np.clip(.6 + .2 * blot, 0, 1); dark, light, moss = (.13, .12, .11), (.74, .72, .67), .05
        for _ in range(90):
            x, y, w, t = rng.random(), rng.random(), rng.uniform(.015, .10), rng.uniform(.002, .006); dx = (xx - x + .5) % 1 - .5; dy = (yy - y + .5) % 1 - .5; h -= .75 * np.clip(1.4 - np.hypot(dx / w, (dy + dx * dx * .8) / t), 0, 1)
        scar, _ = ridges(n, rng, 3, 3, .02); h -= .6 * np.clip(noise(n, (7, 9), rng) - 1.9, 0, 1)
    c = np.array(dark) + (np.array(light) - dark) * np.clip(h * (.74 + .36 * tone), 0, 1)[..., None] * (1 + .05 * grit[..., None])
    m = np.clip(blot * .35 + noise(n, (40, 30), rng) * .25 - .25, 0, 1)[..., None] * moss * np.clip(h, .3, 1)[..., None]; c = c * (1 - m) + np.array([.22, .25, .12]) * m
    k = n * (.0055 if kind in ('oak', 'spruce') else .0025); gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * k; gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k
    nn = np.stack([-gx, gy, np.ones_like(h)], -1); nn /= np.linalg.norm(nn, axis=-1)[..., None]
    return np.concatenate([np.clip(c, 0, 1), np.ones((n, n, 1))], -1), nn


BARKS = (('oak', 5), ('spruce', 8), ('beech', 11), ('birch', 14))                                 # order as in Trees.cs


def bleed(rgb, a):
    """Colours of the leaves run out into the empty part, or far trees get dark rims."""
    out = rgb.copy(); w = (a > .5).astype(float); lay = [(rgb * w[..., None], w)]
    while lay[-1][1].shape[0] > 1:
        c, k = lay[-1]; f = lambda q: q.reshape(q.shape[0] // 2, 2, q.shape[1] // 2, 2, *q.shape[2:]).sum((1, 3)); lay.append((f(c), f(k)))
    col = lay[-1][0] / np.maximum(lay[-1][1], 1e-6)[..., None]
    for c, k in reversed(lay[:-1]):
        up = col.repeat(2, 0).repeat(2, 1); col = np.where(k[..., None] > 0, c / np.maximum(k, 1e-6)[..., None], up)
    out = np.where((a > .5)[..., None], rgb, col); return out


def dxt5(img):
    """float RGBA 0..1 -> DXT5 blocks; end points along the main axis of each block."""
    n = img.shape[0]
    if n < 4: img = np.tile(img, (4 // n, 4 // n, 1)); n = 4
    b = (img * 255).reshape(n // 4, 4, n // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4).astype(np.float32)
    al = b[..., 3]; a0 = np.ceil(al.max(1)).clip(0, 255); a1 = np.floor(al.min(1)); a0 = np.where(a0 == a1, np.minimum(a1 + 1, 255), a0); a1 = np.where(a0 == a1, a0 - 1, a1)
    t = np.round((a0[:, None] - al) / (a0 - a1)[:, None] * 7).clip(0, 7).astype(np.uint64); code = np.where(t == 0, 0, np.where(t == 7, 1, t + 1)).astype(np.uint64)
    bits = (code << (np.arange(16, dtype=np.uint64) * 3)).sum(1, dtype=np.uint64)
    c = b[..., :3]; mean = c.mean(1, keepdims=True); d = c - mean; cov = np.einsum('nij,nik->njk', d, d); v = np.full((len(b), 3), (.3, .6, .2), np.float32)
    for _ in range(6): v = np.einsum('njk,nk->nj', cov, v) + 1e-6; v /= np.linalg.norm(v, axis=1, keepdims=True)
    p = np.einsum('nij,nj->ni', d, v); hi = mean[:, 0] + v * p.max(1, keepdims=True); lo = mean[:, 0] + v * p.min(1, keepdims=True)
    q = lambda e: (np.round(e[:, 0].clip(0, 255) * 31 / 255).astype(np.uint32) << 11) | (np.round(e[:, 1].clip(0, 255) * 63 / 255).astype(np.uint32) << 5) | np.round(e[:, 2].clip(0, 255) * 31 / 255).astype(np.uint32)
    e0, e1 = q(hi), q(lo); swap = e0 < e1; e0, e1 = np.where(swap, e1, e0), np.where(swap, e0, e1)
    un = lambda e: np.stack([(e >> 11) * 255 / 31, (e >> 5 & 63) * 255 / 63, (e & 31) * 255 / 31], 1).astype(np.float32); u0, u1 = un(e0), un(e1)
    pal = np.stack([u0, u1, (2 * u0 + u1) / 3, (u0 + 2 * u1) / 3], 1); k = ((c[:, :, None] - pal[:, None]) ** 2).sum(-1).argmin(2).astype(np.uint32); k[e0 == e1] = 0
    ci = (k << (np.arange(16, dtype=np.uint32) * 2)).sum(1, dtype=np.uint32)
    o = np.zeros(len(b), dtype=[('a', 'u1', 2), ('ab', 'u1', 6), ('c', '<u2', 2), ('ci', '<u4')]); o['a'][:, 0] = a0; o['a'][:, 1] = a1; o['ab'] = bits.astype('<u8').view('u1').reshape(-1, 8)[:, :6]; o['c'][:, 0] = e0; o['c'][:, 1] = e1; o['ci'] = ci
    return o.tobytes()


def half(q): return q.reshape(q.shape[0] // 2, 2, q.shape[1] // 2, 2, -1).mean((1, 3))


def levels(img, leaf, normal):
    """Mip chain. Leaves: the part of the picture above the cut (.5) stays the same on every level, so far crowns do not thin out."""
    lin = img.copy(); want = (img[..., 3] > .5).mean(); out = []
    if not normal: lin[..., :3] = lin[..., :3] ** 2.2
    while True:
        q = lin.copy()
        if leaf:
            lo, hi = .2, 6.
            for _ in range(14):
                k = (lo + hi) / 2
                if (q[..., 3] * k > .5).mean() < want: lo = k
                else: hi = k
            q[..., 3] = np.clip(q[..., 3] * hi, 0, 1)
        if not normal: q[..., :3] = q[..., :3].clip(0, 1) ** (1 / 2.2)
        out.append(dxt5(q))
        if lin.shape[0] == 1: return out
        lin = half(lin)


def pack(src, file):
    """File: 'ATR1', layers, colour size, normal size, then for every layer all colour levels and all normal levels, rows bottom up; gzip."""
    from PIL import Image
    import gzip, struct
    colour = []; normal = []; show = []
    for kind in SETS:
        for v in range(VARIANTS):
            c = np.asarray(Image.open(f'{src}/{kind}{v}_colour.png').convert('RGBA'), float) / 255; n = np.asarray(Image.open(f'{src}/{kind}{v}_normal.png').convert('RGBA'), float) / 255; a = c[..., 3]
            rgb = bleed(c[..., :3], a); nn = bleed(n[..., :3], a); show.append(np.concatenate([rgb * a[..., None] + .5 * (1 - a[..., None]), np.ones_like(a)[..., None]], -1))
            colour.append((np.concatenate([rgb, a[..., None]], -1), True)); normal.append(np.concatenate([nn, np.ones_like(a)[..., None]], -1)); print(kind, v, 'covered %.2f' % (a > .5).mean(), 'mean', (rgb[a > .5]).mean(0).round(2))
    for b in BARKS:
        c, n = bark(*b); colour.append((c, False)); normal.append(np.concatenate([n * .5 + .5, np.ones((SIZE, SIZE, 1))], -1)); show.append(c)
    raw = [struct.pack('<4sIII', b'ATR1', len(colour), SIZE, SIZE // 2)]
    for (c, leaf), n in zip(colour, normal): raw += levels(c[::-1], leaf, False) + levels(half(n[::-1]), False, True)
    raw = b''.join(raw)
    with gzip.GzipFile(file, 'wb', 9, mtime=0) as f: f.write(raw)
    print(file, len(raw), '->', os.path.getsize(file))
    k = 384; rows = [np.concatenate([np.asarray(Image.fromarray((s[..., :3].clip(0, 1) * 255).astype('u1')).resize((k, k))) for s in show[i:i + 5]], 1) for i in range(0, len(show), 5)]
    Image.fromarray(np.concatenate(rows)).save(f'{src}/sheet.jpg', quality=90)


if __name__ == '__main__':
    a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    render(a[1], a[2:]) if a[0] == 'render' else pack(a[1], a[2])
