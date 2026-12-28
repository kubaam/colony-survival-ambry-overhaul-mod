"""Detailed hemp for the client add-on: a smooth mesh far past the game's importer limits and one 2K texture sheet.

usage: python hempreal.py <out folder>     writes <strain>3.mesh, sheet_albedo.png, sheet_normal.png, sheet_hss.png
Players without the add-on keep the plain plants of hempart.py. Textures hold colour only: no painted light or shadow.
"""
import math
import struct
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

GROUND = -.5
UP = np.array((0.0, 1.0, 0.0))
SHEET = 2048
GOLDEN = 2.39996323
# places on the sheet in pixels: x, y, width, height
REGION = {'leaf': (0, 0, 2048, 384), 'small': (0, 384, 1024, 256), 'sugar': (1024, 384, 1024, 256), 'calyx': (0, 640, 1024, 1024), 'stem': (1024, 640, 512, 1024), 'pistil': (1536, 640, 512, 256)}
TEETH = {'leaf': 6, 'small': 4, 'sugar': 3}
DETAIL = 1.0                                                   # scales the number of calyxes and branches
COARSE = False                                                 # the plain plant every player gets from the server: the game's importer stops at 65,000 corners


def unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def place(region, u, v):
    """Sheet coordinates of a point of a region; u and v run 0..1 inside it, a margin keeps neighbours out of the small mip levels."""
    x, y, w, h = REGION[region]
    u, v = .02 + .96 * np.asarray(u, float), .03 + .94 * np.asarray(v, float)
    return np.stack([(x + u * w) / SHEET, 1 - (y + v * h) / SHEET], -1)


class Mesh:
    def __init__(s, seed):
        s.r = np.random.RandomState(seed)
        s.p, s.uv, s.c, s.t, s.n, s.count = [], [], [], [], 0, {}

    def add(s, pts, uvs, col, tris, both=False):
        pts, uvs, tris = np.asarray(pts, float), np.asarray(uvs, float), np.asarray(tris, int); part = sys._getframe(1).f_code.co_name; s.count[part] = s.count.get(part, 0) + len(tris) * (2 if both else 1)
        col = np.broadcast_to(np.asarray(col, float), pts.shape)
        for back in (False, True) if both else (False,):
            s.p.append(pts); s.uv.append(uvs); s.c.append(col); s.t.append((tris[:, ::-1] if back else tris) + s.n); s.n += len(pts)

    def arrays(s):
        p, uv, c, t = np.concatenate(s.p), np.concatenate(s.uv), np.concatenate(s.c), np.concatenate(s.t)
        face = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
        n = np.zeros_like(p)
        for k in range(3):
            np.add.at(n, t[:, k], face)
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        return p, n, uv, c, t

    def write(s, path):
        p, n, uv, c, t = s.arrays()
        with open(path, 'wb') as f:
            f.write(b'AMSH' + struct.pack('<II', len(p), len(t)))
            f.write(p.astype('<f4').tobytes()); f.write(n.astype('<f4').tobytes()); f.write(uv.astype('<f4').tobytes())
            f.write(np.c_[np.clip(c, 0, 1) * 255, np.full(len(p), 255)].round().astype('u1').tobytes()); f.write(t.astype('<i4').tobytes())
        return len(p), len(t)


def plain(look, stage, path, limit=21000):
    """The same plant with far fewer parts, as a PLY the game's importer accepts: it gives every triangle its own three corners."""
    global COARSE, DETAIL
    COARSE, keep = True, DETAIL
    try:
        for DETAIL in (1.0, .8, .62, .48, .36, .26, .18):
            m = plant(look, stage); p, n, uv, c, t = m.arrays()
            if len(t) <= limit: break
        else: raise ValueError(f'{path}: {len(t)} triangles even at the lowest detail')
    finally: COARSE, DETAIL = False, keep
    c = (np.clip(c, 0, 1) ** (1 / 2.2) * 255).round().astype(int)       # the importer turns PLY colours linear
    with open(path, 'w') as f:
        f.write(f'ply\nformat ascii 1.0\nelement vertex {len(p)}\nproperty float x\nproperty float y\nproperty float z\nproperty float s\nproperty float t\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\nelement face {len(t)}\nproperty list uchar uint vertex_indices\nend_header\n')
        f.writelines('%.4f %.4f %.4f %.4f %.4f %d %d %d 255\n' % (*q, *u, *k) for q, u, k in zip(p, uv, c)); f.writelines('3 %d %d %d\n' % tuple(k) for k in t)
    return 3 * len(t)


def grid(rows, cols):
    """Triangles of a rows x cols lattice of points."""
    a = np.arange((rows - 1) * cols).reshape(rows - 1, cols)[:, :-1].ravel()
    return np.concatenate([np.stack([a, a + cols, a + cols + 1], 1), np.stack([a, a + cols + 1, a + 1], 1)])


def tube(m, path, radii, col, sides=6):
    """Stem along a line of points."""
    path = np.asarray(path, float); k = len(path); d = np.gradient(path, axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True)
    side = np.cross(d, (.3, .1, .9)); side /= np.linalg.norm(side, axis=1, keepdims=True); other = np.cross(d, side)
    a = np.linspace(0, 2 * math.pi, sides + 1)
    pts = path[:, None] + np.asarray(radii)[:, None, None] * (np.cos(a)[None, :, None] * side[:, None] + np.sin(a)[None, :, None] * other[:, None])
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    uv = place('stem', np.tile(a / (2 * math.pi), (k, 1)), np.tile((length / max(length[-1], 1e-6))[:, None], (1, sides + 1)))
    m.add(pts.reshape(-1, 3), uv.reshape(-1, 2), col, grid(k, sides + 1)[:, ::-1])


def leaflet(m, at, along, normal, size, wide, col, kind='leaf', lift=.25, droop=.9, fold=.30, twist=0.0, both=True):
    """Serrated lanceolate leaflet: folded along the midrib, rising a little and then bending down. Every tooth ends a vein of the sheet."""
    if COARSE and kind == 'leaf': kind = 'small'
    teeth = TEETH[kind]; rows = 2 * teeth + 1; along, normal = unit(along), unit(normal); side = np.cross(normal, along)
    t = np.arange(rows) / (rows - 1); angle = lift - (lift + droop) * t ** 1.4; step = size / (rows - 1)
    d = along[None] * np.cos(angle)[:, None] + normal[None] * np.sin(angle)[:, None]; nrm = -along[None] * np.sin(angle)[:, None] + normal[None] * np.cos(angle)[:, None]
    mid = np.asarray(at, float) + np.r_[np.zeros((1, 3)), np.cumsum((d[:-1] + d[1:]) / 2 * step, axis=0)]
    width = wide * (t ** .50 * (1 - t) ** 1.05) / (.32 ** .50 * .68 ** 1.05); tip = (np.arange(rows) % 2 == 1)      # widest a third of the way, long drawn-out point
    edge = width * np.where(tip, 1.0, .72); forward = np.where(tip, .60 * step, 0)[:, None] * d            # teeth point to the tip of the leaflet
    roll = twist * t
    pts, uvs = [], []
    for s_, v in ((-1, 0.0), (0, .5), (1, 1.0)):
        sd = side[None] * np.cos(roll)[:, None] + nrm * np.sin(roll)[:, None] * s_
        pts.append(mid + s_ * edge[:, None] * sd + abs(s_) * (edge * fold)[:, None] * nrm + abs(s_) * forward)
        uvs.append(place(kind, t, np.full(rows, v)))
    m.add(np.stack(pts, 1).reshape(-1, 3), np.stack(uvs, 1).reshape(-1, 2), col, grid(rows, 3), both)


def fan(m, at, out, normal, size, col, fingers=7, slim=.065, hang=0.0):
    """Palmate hemp leaf: long narrow fingers spread in a plane, the middle one longest, the outer ones small and swept back."""
    out, normal = unit(out), unit(normal); side = np.cross(normal, out); scale = (1.0, .90, .70, .44, .24); fingers = min(fingers, 5) if COARSE else fingers
    for j in range(-(fingers // 2), fingers // 2 + 1):
        k = abs(j); a = j * .47 * m.r.uniform(.92, 1.08); d = out * math.cos(a) + side * math.sin(a); n = size * scale[k] * m.r.uniform(.94, 1.05)
        leaflet(m, at, d, normal, n, n * slim * (1.15 if k == 0 else 1), col * m.r.uniform(.95, 1.0), 'leaf' if k < 2 and size > .09 else 'small',
                m.r.uniform(.05, .22), hang + m.r.uniform(.35, .85) + .08 * k, m.r.uniform(.20, .34), m.r.uniform(-.45, .45))


def calyx(m, at, axis, r, high, col):
    """Swollen pointed bract: the unit a flower is built from."""
    axis = unit(axis); s1 = unit(np.cross(axis, (.21, .97, .13) if abs(axis[1]) < .9 else (1, 0, 0))); s2 = np.cross(axis, s1); sides = 3 if COARSE else 6
    a = np.linspace(0, 2 * math.pi, sides + 1) + m.r.uniform(0, 6.3); ring = np.cos(a)[:, None] * s1 + np.sin(a)[:, None] * s2
    bend = s1 * high * m.r.uniform(-.2, .2) + s2 * high * m.r.uniform(-.2, .2)
    rows = [(0.0, .6), (.4, 1.0), (1.0, .05)] if COARSE else [(0.0, .62), (.22, 1.0), (.48, .90), (.72, .42), (1.0, .05)]      # a round belly drawn out into a beak
    pts = np.concatenate([np.asarray(at, float) + axis * high * h + bend * h * h + ring * r * w for h, w in rows])
    u0, v0, du = m.r.uniform(0, .70), m.r.uniform(0, .70), .28
    uv = np.concatenate([place('calyx', u0 + du * np.arange(sides + 1) / sides, np.full(sides + 1, v0 + du * (1 - h))) for h, _ in rows])
    m.add(pts, uv, col, grid(len(rows), sides + 1)[:, ::-1])


def pistil(m, at, out, size, col):
    """Curled hair: one twisting ribbon reads as a thread from every side."""
    out = unit(out); w = unit(np.cross(out, UP + m.r.uniform(-.4, .4, 3))); curl = m.r.uniform(-1.6, 1.6); pts, q, d = [], np.asarray(at, float), out
    rows = 2 if COARSE else 3
    for i in range(rows):
        wd = size * (.09 if COARSE else .05) * (1 - .7 * i / (rows - 1)); ws = w * math.cos(i * .9) + np.cross(d, w) * math.sin(i * .9)
        pts += [q - ws * wd, q + ws * wd]; d = unit(d + (UP * .2 + w * curl) * .55); q = q + d * size / (rows - 1)
    t = np.repeat(np.arange(rows) / (rows - 1), 2)
    m.add(pts, place('pistil', t, np.tile((.15, .85), rows)), col, grid(rows, 2), True)


def cola(m, path, radius, leaf, bud, hair, ripe=1.0):
    """Flower along the end of a stem: knobs stacked on one another, each a crowd of calyxes over a core that only closes the gaps;
    sugar leaves stick out between them and pistils curl on top. `ripe` 0..1: a young flower is thin and mostly white hairs."""
    path = np.asarray(path, float); seg = np.linalg.norm(np.diff(path, axis=0), axis=1); length = seg.sum(); cum = np.r_[0, np.cumsum(seg)] / length
    knobs = max(2, int(length / (radius * 1.7))); phase = m.r.uniform(0, 6.3); radius = radius * (.45 + .55 * ripe)
    def at(t): return np.array([np.interp(t, cum, path[:, k]) for k in range(3)])
    def body(t): return radius * (.42 + .58 * math.sin(math.pi * (.06 + .86 * t) ** .7) ** .7) * (1 - .45 * t ** 3) * (1 + .34 * math.sin(t * knobs * 2 * math.pi + phase))
    def frame(t):
        axis = unit(at(min(t + .02, 1)) - at(max(t - .02, 0))); s1 = unit(np.cross(axis, (.9, .1, .3))); return axis, s1, np.cross(axis, s1)
    rows, sides = (max(4, knobs * 2), 5) if COARSE else (max(6, knobs * 3), 8); a = np.linspace(0, 2 * math.pi, sides + 1); pts, uv = [], []
    for i in range(rows + 1):
        t = i / rows; axis, s1, s2 = frame(t); r = body(t) * .66 * (1 if i < rows else .05) * np.r_[m.r.uniform(.85, 1.15, sides), 0]; r[-1] = r[0]
        pts.append(at(t) + axis * (radius * .3 if i == rows else 0) + (np.cos(a)[:, None] * s1 + np.sin(a)[:, None] * s2) * r[:, None]); uv.append(place('calyx', a / (2 * math.pi), np.full(sides + 1, 1 - t)))
    m.add(np.concatenate(pts), np.concatenate(uv), bud * .42, grid(rows + 1, sides + 1)[:, ::-1])
    size = .0088 * (.75 + .25 * ripe) * (1.7 if COARSE else 1); count = int((.9 if COARSE else 1) * 2 * math.pi * radius * .8 * length / (math.pi * size * size) * (.62 if COARSE else 1.25) * (.35 + .65 * ripe) * DETAIL)
    for i in range(count):
        t = (i + m.r.uniform(.1, .9)) / count; b0 = i * GOLDEN + m.r.uniform(-.3, .3); axis, s1, s2 = frame(t); out = s1 * math.cos(b0) + s2 * math.sin(b0); r = body(t)
        d = unit(out + axis * (.35 + .9 * t) + m.r.uniform(-.55, .55, 3)); s_ = size * m.r.uniform(.75, 1.25)
        calyx(m, at(t) + out * (r * .78 - s_ * .15), d, s_, s_ * m.r.uniform(2.3, 3.0), bud * m.r.uniform(.78, 1.0))
        if m.r.rand() < (.55 if ripe > .6 else .9) * (.5 if COARSE else 1):
            for _ in range(2): pistil(m, at(t) + out * r * .78 + d * s_ * 2.3, unit(d + m.r.uniform(-.9, .9, 3)), s_ * m.r.uniform(1.2, 2.2), hair * m.r.uniform(.9, 1.0))
    for i in range(0 if COARSE else max(2, int(length / .09))):               # small fans grow out of the flower itself
        t = m.r.uniform(.0, .55); b0 = i * 2.2 + phase; axis, s1, s2 = frame(t); out = s1 * math.cos(b0) + s2 * math.sin(b0); n = radius * m.r.uniform(2.6, 3.6)
        fan(m, at(t) + out * body(t) * .5, unit(out + axis * .35), unit(axis - out * .3), n, leaf, 5 if n > .06 else 3, .085, .2)
    for i in range(int(length / (.06 if COARSE else .011) * (.6 + .4 * ripe))):   # sugar leaves
        t = m.r.uniform(.02, .9); b0 = m.r.uniform(0, 6.3); axis, s1, s2 = frame(t); out = s1 * math.cos(b0) + s2 * math.sin(b0); d = unit(out + axis * m.r.uniform(.3, .9)); n = radius * m.r.uniform(1.3, 2.4) * (1.1 - .5 * t)
        leaflet(m, at(t) + out * body(t) * .35, d, unit(axis - d * (axis @ d)), n, n * .13, leaf * m.r.uniform(.95, 1.0), 'sugar', .15, m.r.uniform(.3, .9), .30, m.r.uniform(-.4, .4))


def curve(a, b, sag, n=7):
    """Bent line from a to b: sag pulls the middle up or down so branches rise at their ends."""
    a, b = np.asarray(a, float), np.asarray(b, float); t = np.linspace(0, 1, n)[:, None]
    return a + (b - a) * t + UP * sag * np.sin(math.pi * t) * np.linalg.norm(b - a)


def along(path, t):
    path = np.asarray(path, float); cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    return np.array([np.interp(t * cum[-1], cum, path[:, k]) for k in range(3)])


def leafpair(m, q, yaw, size, leaf, slim, fingers, old=0.0, single=False):
    """Hemp leaves stand in opposite pairs; each on a long stalk that leaves the stem upwards and lets the blade hang."""
    for turn in (0,) if single else (0, math.pi):
        a = yaw + turn + m.r.uniform(-.2, .2); out = np.array((math.cos(a), 0, math.sin(a))); n = size * m.r.uniform(.85, 1.1)
        tip = q + (out * .75 + UP * (.55 - .5 * old)) * n * m.r.uniform(.40, .55); tube(m, curve(q, tip, -.06, 4), np.linspace(.0026, .0018, 4) * (1 + 6 * n), leaf * np.array((1.0, .96, .80)), 3 if COARSE else 4)
        fan(m, tip, unit(out + UP * (.05 - .45 * old + m.r.uniform(-.12, .12))), unit(UP + out * (.25 + .5 * old)), n, leaf * (np.array((1.0, .97, .72)) if old > .7 else 1) * m.r.uniform(.94, 1.0), fingers if n > .12 else 5 if n > .06 else 3, slim, .35 * old)


def shoot(m, path, thick, leaf, bud, hair, look, size, flower, spin, stemcol):
    """A stem with its pairs of leaves; its end is a growing tip or, in flower, a cola. `flower` is 0 for none, up to 1 for ripe."""
    path = np.asarray(path, float); length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum(); part = (.20 + .12 * flower) if flower else 0.0
    cut = max(2, int(round(len(path) * (1 - part)))); tube(m, path[:cut + 1], np.linspace(thick, thick * .35, len(path))[:cut + 1], stemcol, 4 if COARSE else 6 if thick > .008 else 5)
    nodes = max(2, int(length * (1 - part) / (.040 + .22 * size) * (.55 if COARSE else 1) * DETAIL ** .5))
    for i in range(nodes):
        t = (i + .6) / nodes * (1 - part) * .97; leafpair(m, along(path, t), spin + i * (math.pi / 2 + .2), size * (1.0 - .45 * t) * (.55 + .45 * min(1, (i + 1) / 2)), leaf, look['slim'], look['fingers'], max(0, .9 - 3 * t) if length > .5 else 0)
    if flower:
        cola(m, path[cut - 1:], look['bud'] * (.55 + .45 * min(1, length / .5)), leaf, bud, hair, flower)
    else:
        for k in range(2 if COARSE else 4): leafpair(m, path[-1], spin + k * 1.571 + .4, size * (.50 - .09 * k), leaf * 1.0, look['slim'], 5, 0, True)   # young leaves crowd the growing tip


def plant(look, stage, seed=7):
    """One hemp plant in real size, the ground at -0.5 and one block a metre.
    Stage 1 seedling, 2 leafy bush with no flowers, 3 early flower (thin colas of white hairs), 4 ripe."""
    m = Mesh(seed + stage); tint = np.asarray(look['tint'], float); leaf, bud, hair = tint, tint, np.asarray(look['hair'], float) if stage == 4 else np.ones(3); stemcol = tint * np.array((1.0, .98, .82))
    tall = min(look['tall'], 1.97) * (.14, .52, .86, 1.0)[stage - 1]; base = np.array((m.r.uniform(-.03, .03), GROUND - .01, m.r.uniform(-.03, .03)))
    top = base + (m.r.uniform(-.04, .04) * tall, tall, m.r.uniform(-.04, .04) * tall); n = 16
    trunk = curve(base, top, 0, n) + np.c_[np.sin(np.linspace(0, 5, n)), np.zeros(n), np.cos(np.linspace(0, 4, n))] * .010 * tall
    spin = m.r.uniform(0, 6.3)
    if stage == 1:                                                 # seed leaves, one pair of single blades, the first small fans
        tube(m, trunk, np.linspace(.0035, .002, n), stemcol, 5)
        for k in range(2): a = spin + k * math.pi; o = np.array((math.cos(a), 0, math.sin(a))); leaflet(m, along(trunk, .45), o, UP, .022, .007, leaf, 'sugar', .1, .2, .1)
        leafpair(m, along(trunk, .72), spin + 1.571, .045, leaf, .12, 1); leafpair(m, top, spin, .060, leaf, look['slim'], 3); leafpair(m, top, spin + 1.571, .035, leaf, look['slim'], 3)
        return m
    flower = (0, 0, .35, 1.0)[stage - 1]; size = look['leaf'] * (.80, .80, 1.0, 1.0)[stage - 1]
    shoot(m, trunk, .005 + .007 * tall, leaf, bud, hair, look, size, flower, spin, stemcol)
    pairs = max(2, int((5, 5, 8, 9)[stage - 1] * DETAIL ** .5 * (.6 if COARSE else 1)))
    for i in range(pairs):                                         # branches leave the stem in opposite pairs, each pair a quarter turn on
        t = .10 + .58 * i / (pairs - 1)
        for turn in (0, math.pi):
            yaw = spin + i * (math.pi / 2 + .2) + turn + m.r.uniform(-.2, .2); reach = look['wide'] * tall * (1 - t) ** .75 * m.r.uniform(.8, 1.1)
            if reach < .06: continue
            a = along(trunk, t); out = np.array((math.cos(yaw), 0, math.sin(yaw))); b = a + out * reach + UP * reach * m.r.uniform(.95, 1.35)
            shoot(m, curve(a, b, -.15, 9), .003 + .008 * reach, leaf, bud * m.r.uniform(.94, 1.0), hair, look, size * .80, flower, yaw + 1.3, stemcol)
    return m


def looks():
    """Shape and tint of every strain from the table in era.py. The sheet is drawn in real hemp colours; corners only shift them."""
    from era import STRAINS
    out = {}
    for key, s in STRAINS.items():
        leaf, _, hair, tall = s[8]; c = np.array([int(leaf[i:i + 2], 16) for i in (0, 2, 4)]) / 255; ref = np.array((.36, .60, .30)); tint = (c / ref) ** .6; tint /= tint.max()
        sativa = min(1, max(0, (tall - 1.4) / .8))                # tall strains are lanky with thin fingers, short ones squat with broad ones
        out[key] = dict(tall=tall, tint=tint, hair=np.array([int(hair[i:i + 2], 16) for i in (0, 2, 4)]) / 255 / np.array((.92, .62, .30)).clip(.3) * .98,
                        slim=.100 - .035 * sativa, leaf=.20 + .04 * sativa, fingers=7 if sativa < .5 else 9, wide=.36 - .10 * sativa, bud=.027 - .005 * sativa)
        out[key]['hair'] = np.clip(out[key]['hair'], 0, 1)
    return out


def noise(r, size, cells):
    """Smooth random field 0..1, wrapping is not needed on a sheet with margins."""
    small = Image.fromarray((r.rand(cells[1], cells[0]) * 255).astype('u1'))
    return np.asarray(small.resize(size, Image.BICUBIC), float) / 255


def fractal(r, size, cells, octaves=4):
    out, amp, total = np.zeros((size[1], size[0])), 1.0, 0.0
    for k in range(octaves):
        out += amp * noise(r, size, (cells[0] * 2 ** k, cells[1] * 2 ** k)); total += amp; amp *= .5
    return out / total


def blade(r, w, h, teeth, frost):
    """Leaflet in its own coordinates: x along the midrib, y across. Returns colour, height and gloss."""
    k = 2; W, H = w * k, h * k; img = Image.new('L', (W, H), 0); d = ImageDraw.Draw(img); fine = Image.new('L', (W, H), 0); f = ImageDraw.Draw(fine)
    d.polygon([(0, H / 2 - H * .030), (W, H / 2 - H * .004), (W, H / 2 + H * .004), (0, H / 2 + H * .030)], fill=255)
    for i in range(teeth):
        x1 = (2 * i + 1.55) / (2 * teeth) * W; x0 = x1 - W / teeth * .95
        for sg in (-1, 1):
            d.line([(x0, H / 2), ((x0 + x1) / 2 + W * .01, H / 2 + sg * H * .27), (x1, H / 2 + sg * H * .49)], fill=255, width=max(2, int(H * .012)))
            for q in range(1, 6):                                 # side veins
                a = q / 6; px, py = x0 + (x1 - x0) * a, H / 2 + sg * H * .49 * a ** .9
                f.line([(px, py), (px + W / teeth * .32, py + sg * H * .05 * (1 - a))], fill=150, width=max(1, int(H * .005)))
                f.line([(px, py), (px - W / teeth * .10, py + sg * H * .09 * (1 - a))], fill=110, width=max(1, int(H * .005)))
    vein = np.asarray(img.filter(ImageFilter.GaussianBlur(k * .8)).resize((w, h), Image.LANCZOS), float) / 255
    net = np.asarray(fine.filter(ImageFilter.GaussianBlur(k * .6)).resize((w, h), Image.LANCZOS), float) / 255
    quilt = np.asarray(img.filter(ImageFilter.GaussianBlur(k * 5)).resize((w, h), Image.LANCZOS), float) / 255
    mottle, grain = fractal(r, (w, h), (6, 3)), fractal(r, (w, h), (60, 24), 3)
    dark, mid, pale = np.array((.085, .250, .060)), np.array((.165, .410, .110)), np.array((.55, .68, .28))
    col = dark + (mid - dark) * (mottle * .75 + grain * .25)[..., None]
    col = col * (1 - .10 * quilt[..., None]) + (pale - col) * np.clip(vein * .85 + net * .28, 0, 1)[..., None]
    high = .55 - .42 * vein - .12 * net + .30 * (1 - quilt) * .5 + .05 * grain
    gloss = .16 + .08 * grain - .06 * vein
    if frost:                                                     # resin heads, thickest near the flower
        x = np.linspace(0, 1, w)[None]; dots = (r.rand(h, w) < .10 * (1.15 - x) * frost).astype(float)
        dots = np.asarray(Image.fromarray((dots * 255).astype('u1')).filter(ImageFilter.GaussianBlur(.7)), float) / 255 * 2.6
        dots = np.clip(dots, 0, 1); col = col * 1.10 + (np.array((.90, .93, .82)) - col * 1.10) * dots[..., None] * .85; high = high + .35 * dots; gloss = gloss + .35 * dots
    return col, high, gloss


def sheet():
    """The whole sheet for one strain: colour, relief and gloss."""
    r = np.random.RandomState(3); bud, hair = np.array((.27, .47, .19)), np.array((.88, .50, .20))
    col = np.zeros((SHEET, SHEET, 3)) + np.array((.15, .32, .08)); high = np.full((SHEET, SHEET), .5); gloss = np.full((SHEET, SHEET), .3)
    def put(region, c, h_, g):
        x, y, w, h = REGION[region]; col[y:y + h, x:x + w], high[y:y + h, x:x + w], gloss[y:y + h, x:x + w] = c, h_, g
    tint = np.ones(3)
    for region, frost in (('leaf', 0), ('small', 0), ('sugar', 1.0)):
        x, y, w, h = REGION[region]; c, h_, g = blade(r, w, h, TEETH[region], frost); put(region, np.clip(c * (tint if not frost else tint * .5 + .5), 0, 1), h_, g)
    x, y, w, h = REGION['calyx']                                # flower skin: ribbed green, crowded with resin heads
    ribs = .5 + .5 * np.sin(np.linspace(0, 150, w)[None] + fractal(r, (w, h), (10, 10)) * 9); mott = fractal(r, (w, h), (14, 14))
    c = bud[None, None] * (.78 + .40 * mott[..., None]) * (1 - .12 * ribs[..., None])
    c = c + (np.array((.42, .30, .52)) - c) * np.clip(fractal(r, (w, h), (5, 5)) - .62, 0, 1)[..., None] * 1.2   # a little purple in places
    dots = np.zeros((h, w)); n = 11000; px, py = r.randint(2, w - 2, n), r.randint(2, h - 2, n); dots[py, px] = 1
    big = np.asarray(Image.fromarray((dots * 255).astype('u1')).filter(ImageFilter.GaussianBlur(1.1)), float) / 255 * 5.5; big = np.clip(big, 0, 1)
    c = c + (np.array((.78, .84, .62)) - c) * big[..., None] * .40
    put('calyx', np.clip(c, 0, 1),   .45 + .05 * ribs + .16 * big, .18 + .30 * big)
    x, y, w, h = REGION['stem']                                 # fibrous stem, ridged along its length
    ridge = .5 + .5 * np.sin(np.linspace(0, 2 * math.pi * 9, w)[None] + fractal(r, (w, h), (2, 20))[..., :] * 2.5); fibre = fractal(r, (w, h), (90, 6), 3)
    c = np.array((.30, .43, .16))[None, None] * (.90 + .08 * ridge[..., None] + .14 * fibre[..., None]); c = c + (np.array((.55, .42, .30)) - c) * np.clip(fractal(r, (w, h), (3, 8)) - .60, 0, 1)[..., None] * 1.4
    put('stem', np.clip(c * (tint * .4 + .6), 0, 1), .40 + .30 * ridge + .15 * fibre, .30 + .1 * fibre)
    x, y, w, h = REGION['pistil']                               # white at the calyx, the strain's colour at the curled end
    t = np.linspace(0, 1, w)[None, :, None]; c = np.array((.96, .93, .80)) * (1 - t ** .7) + hair[None, None] * t ** .7; c = c * (.92 + .16 * fractal(r, (w, h), (40, 4), 2)[..., None])
    put('pistil', np.clip(c, 0, 1), .5, .35)
    gy, gx = np.gradient(high); s_ = 5.0; nrm = np.stack([-gx * s_, gy * s_, np.full_like(gx, 1 / 14.0)], -1); nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    return col, nrm * .5 + .5, np.stack([high, np.clip(gloss, 0, 1), np.full_like(high, .10)], -1)


def write(out, name, size=1024):
    """The sheet as a block material of the mod (albedo, normal, heightSmoothnessSpecularity), for the plain plants."""
    col, nrm, hss = sheet()
    for kind, a in (('albedo', col), ('normal', nrm), ('heightSmoothnessSpecularity', hss)):
        Image.fromarray((np.clip(a, 0, 1) * 255).round().astype('u1')).resize((size, size), Image.LANCZOS).save(f'{out}/{kind}/{name}.png', optimize=True)


def save(folder):
    col, nrm, hss = sheet()
    for name, a in (('albedo', col), ('normal', nrm), ('hss', hss)):
        Image.fromarray((np.clip(a, 0, 1) * 255).round().astype('u1')).save(f'{folder}/sheet_{name}.png')


def pack(job):
    """One plant in three levels of detail; HempLook.cs picks by the number of plants and the game's detail setting."""
    global COARSE, DETAIL
    import gzip
    out, key, look, stage = job; line = f'{key} {stage}:'
    for level, COARSE, DETAIL in (('full', False, 1.0), ('mid', True, 2.6), ('low', True, 1.0)):
        m = plant(look, stage); name = f'{out}/ambry{key}{stage}.{level}.mesh'; size = m.write(name)
        with open(name, 'rb') as f: raw = f.read()
        with gzip.open(name, 'wb', 6) as f: f.write(raw)           # HempLook.cs reads it through GZipStream
        line += f' {level} {size[1]}'
    COARSE, DETAIL = False, 1.0
    return line


if __name__ == '__main__':
    import concurrent.futures as cf
    out = sys.argv[1]; only = sys.argv[2:]; save(out)
    with cf.ProcessPoolExecutor(5) as ex:
        for line in ex.map(pack, [(out, k, v, n) for k, v in looks().items() if not only or k in only for n in (1, 2, 3, 4)]): print(line)
