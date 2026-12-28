"""Detailed hemp for the client add-on: a smooth mesh far past the game's importer limits and one 2K texture sheet.

usage: python hempreal.py <out folder>     writes ambry<strain><stage>.<full|mid|low>.mesh, sheet_albedo.png, sheet_normal.png, sheet_hss.png
Players without the add-on get the plain() version of the same plants. Textures hold colour only: no painted light or shadow.
"""
import math
import os
import struct
import sys
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')              # before numpy: five workers with a buffer for every core run a busy PC out of memory
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

GROUND = -.5
UP = np.array((0.0, 1.0, 0.0))
SHEET = 2048
GOLDEN = 2.39996323
# places on the sheet in pixels: x, y, width, height
REGION = {'leaf': (0, 0, 2048, 384), 'small': (0, 384, 1024, 256), 'sugar': (1024, 384, 1024, 256), 'calyx': (0, 640, 512, 512), 'purple': (512, 640, 512, 512), 'frost': (0, 1152, 512, 512),
          'stem': (1024, 640, 512, 1024), 'hair': (1536, 640, 512, 128), 'old': (0, 1664, 1024, 256), 'sugarpurple': (1024, 1664, 1024, 256), 'sugarfrost': (512, 1152, 512, 256), 'few': (512, 1408, 512, 256)}
TEETH = {'leaf': 9, 'small': 5, 'few': 4, 'old': 6, 'sugar': 4, 'sugarpurple': 4, 'sugarfrost': 4}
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


DAYLIGHT = np.array((.60, .76, .92))                             # the game's sun and picture grading make everything paler and yellower; measured on photos, taken off when a model is written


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
            f.write(np.c_[np.clip(c * DAYLIGHT, 0, 1) * 255, np.full(len(p), 255)].round().astype('u1').tobytes()); f.write(t.astype('<i4').tobytes())
        return len(p), len(t)


def ply(path, p, uv, c, t):
    """Model for the game's importer; returns the corners it makes of it."""
    c = (np.clip(c * DAYLIGHT, 0, 1) ** (1 / 2.2) * 255).round().astype(int)       # the importer turns PLY colours linear
    with open(path, 'w') as f:
        f.write(f'ply\nformat ascii 1.0\nelement vertex {len(p)}\nproperty float x\nproperty float y\nproperty float z\nproperty float s\nproperty float t\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\nelement face {len(t)}\nproperty list uchar uint vertex_indices\nend_header\n')
        f.writelines('%.4f %.4f %.4f %.4f %.4f %d %d %d 255\n' % (*q, *u, *k) for q, u, k in zip(p, uv, c)); f.writelines('3 %d %d %d\n' % tuple(k) for k in t)
    return 3 * len(t)


def plain(look, stage, path, limit=21000):
    """The same plant with far fewer parts, as a PLY the game's importer accepts: it gives every triangle its own three corners."""
    global COARSE, DETAIL
    COARSE, keep = True, DETAIL
    try:
        for DETAIL in (1.0, .92, .84, .76, .68, .6, .5, .4, .3, .2):
            m = plant(look, stage); p, n, uv, c, t = m.arrays()
            if len(t) <= limit: break
        else: raise ValueError(f'{path}: {len(t)} triangles even at the lowest detail')
    finally: COARSE, DETAIL = False, keep
    return ply(path, p, uv, c, t)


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
    if COARSE and kind in ('leaf', 'small'): kind = 'few'
    teeth = TEETH[kind]; rows = 2 * teeth + 1; along, normal = unit(along), unit(normal); side = np.cross(normal, along)
    t = np.arange(rows) / (rows - 1); angle = lift - (lift + droop) * t ** 1.4; step = size / (rows - 1)
    d = along[None] * np.cos(angle)[:, None] + normal[None] * np.sin(angle)[:, None]; nrm = -along[None] * np.sin(angle)[:, None] + normal[None] * np.cos(angle)[:, None]
    mid = np.asarray(at, float) + np.r_[np.zeros((1, 3)), np.cumsum((d[:-1] + d[1:]) / 2 * step, axis=0)]
    width = t ** .95 * (1 - t) ** 1.40; width *= wide / width.max(); tip = (np.arange(rows) % 2 == 1)      # widest before the middle, narrow at the stalk, long drawn-out point
    edge = width * np.where(tip, 1.0, .80); forward = np.where(tip, .60 * step, 0)[:, None] * d            # teeth point to the tip of the leaflet
    roll = twist * t
    pts, uvs = [], []
    strips = ((-1, 0.0), (1, 1.0)) if COARSE and DETAIL <= 1 or size < .03 else ((-1, 0.0), (0, .5), (1, 1.0))      # the plainest and the smallest leaflets are flat
    for s_, v in strips:
        sd = side[None] * np.cos(roll)[:, None] + nrm * np.sin(roll)[:, None] * s_
        pts.append(mid + s_ * edge[:, None] * sd + abs(s_) * (edge * fold)[:, None] * nrm + abs(s_) * forward)
        uvs.append(place(kind, t, np.full(rows, v)))
    m.add(np.stack(pts, 1).reshape(-1, 3), np.stack(uvs, 1).reshape(-1, 2), col, grid(rows, len(strips)), both)


def fan(m, at, out, normal, size, col, fingers=7, slim=.065, hang=0.0, skin=None):
    """Palmate hemp leaf: long narrow fingers spread in a plane, the middle one longest, the outer ones small and swept back."""
    out, normal = unit(out), unit(normal); side = np.cross(normal, out); scale = (1.0, .90, .70, .44, .24); fingers = min(fingers, 5) if COARSE else fingers
    for j in range(-(fingers // 2), fingers // 2 + 1):
        k = abs(j); a = j * .47 * m.r.uniform(.92, 1.08); d = out * math.cos(a) + side * math.sin(a); n = size * scale[k] * m.r.uniform(.94, 1.05)
        leaflet(m, at, d, normal, n, n * slim * (1.15 if k == 0 else 1), col * m.r.uniform(.95, 1.0), skin or ('leaf' if k < 2 and size > .12 else 'small'),
                m.r.uniform(.05, .22), hang + m.r.uniform(.35, .85) + .08 * k, m.r.uniform(.20, .34), m.r.uniform(-.45, .45))


def calyx(m, at, axis, r, high, col, skin='calyx', face=None):
    """Swollen pointed bract: the unit a flower is built from. `skin` is its region of the sheet, the beak at its top. With `face` only the side turned that way is made, the rest lies in the flower."""
    axis = unit(axis); s1 = np.cross(axis, (.21, .97, .13) if abs(axis[1]) < .9 else (1, 0, 0)) if face is None else face - axis * (axis @ face); s1 = unit(s1); s2 = np.cross(axis, s1)
    a = np.linspace(0, 2 * math.pi, 4 if COARSE else 7) + m.r.uniform(0, 6.3) if face is None else np.linspace(-1.95, 1.95, 3 if COARSE or r < .0045 else 4) + m.r.uniform(-.3, .3); cols = len(a); ring = np.cos(a)[:, None] * s1 + np.sin(a)[:, None] * s2
    bend = s1 * high * m.r.uniform(-.30, .15) + s2 * high * m.r.uniform(-.25, .25)
    rows = [(0.0, .5), (.36, 1.0), (1.0, 0.0)] if COARSE or face is not None else [(0.0, .55), (.34, 1.0), (.70, .56), (1.0, .04)]      # a round belly drawn out into a beak
    pts = np.concatenate([np.asarray(at, float) + axis * high * h + bend * h * h + ring * r * w for h, w in rows])
    u0, du = m.r.uniform(0, .55), .45
    uv = np.concatenate([place(skin, u0 + du * np.arange(cols) / (cols - 1), np.full(cols, 1 - h)) for h, _ in rows])
    tris = grid(len(rows), cols)[:, ::-1]
    if rows[-1][1] == 0: tris = np.delete(tris, np.s_[(len(rows) - 2) * (cols - 1):(len(rows) - 1) * (cols - 1)], 0)      # they have no area at the point
    m.add(pts, uv, col, tris)


def pistil(m, at, out, size, col):
    """Curled hair: one twisting ribbon reads as a thread from every side. It is white where it leaves the calyx and takes the strain's colour towards its tip."""
    out = unit(out); w = unit(np.cross(out, m.r.uniform(-1, 1, 3))); curl = m.r.uniform(.5, 1.6); pts, q, d = [], np.asarray(at, float), out
    rows = 2 if COARSE else 4
    for i in range(rows):
        wd = size * (.09 if COARSE else .035) * (1 - .45 * i / (rows - 1)); ws = w * math.cos(i * .9) + np.cross(d, w) * math.sin(i * .9)
        pts += [q - ws * wd, q + ws * wd]; d = unit(d + (w * curl - out * .35 * i) * .55); q = q + d * size / (rows - 1)
    t = np.repeat(np.arange(rows) / (rows - 1), 2)
    m.add(pts, place('hair', t, np.tile((.15, .85), rows)), 1 + (np.asarray(col) - 1) * np.minimum(1, t * 2.2 + (.6 if COARSE else .4))[:, None], grid(rows, 2), True)


def cola(m, path, radius, leaf, bud, hair, look, ripe=1.0):
    """Flower along the end of a stem: a spiral of separate clusters, each with its own size and lean, so gaps, shoulders and foxtails break the outline.
    A cluster is a crowd of calyxes over a dark core, with sugar leaves from below it and hairs on top. `ripe` 0..1: a young flower is small tufts of white hairs."""
    path = np.asarray(path, float); seg = np.linalg.norm(np.diff(path, axis=0), axis=1); length = seg.sum(); cum = np.r_[0, np.cumsum(seg)] / length; phase = m.r.uniform(0, 6.3); young = ripe < .6
    if young: look = dict(look, trim='sugar', skin=(('calyx', 1.0),))      # purple and resin come with ripeness
    def at(t): return np.array([np.interp(t, cum, path[:, k]) for k in range(3)])
    size = look['calyx'] * (.62 if young else 1) * (2.7 if COARSE else 1); names, odds = zip(*look['skin']); wide = look['round']
    count = max(3, int(length / (radius * look['gap']) * (.66 * DETAIL ** .35 if COARSE else 1)))
    clusters = []
    for i in range(count + 1):
        end = i == count; t = 1.0 if end else (i + m.r.uniform(.1, .7)) / count; b0 = i * GOLDEN + phase + m.r.uniform(-.3, .3)
        axis = unit(at(min(t + .02, 1)) - at(max(t - .04, 0))); s1 = unit(np.cross(axis, (.9, .1, .3))); out = s1 * math.cos(b0) + np.cross(axis, s1) * math.sin(b0)
        fox = 1.6 if m.r.rand() < look['fox'] * (.4 + t) and not young else 1.0; long = radius * 1.15 * (.85 + .35 * min(1, t / .15)) * (1 - .55 * t ** 1.4) * m.r.uniform(.62, 1.32) * (.50 if young else 1) * (1.15 if COARSE else 1)
        fat = long * wide; long *= fox; rise = 1.5 if end else (.35 + .55 * t) * (1.35 if fox > 1 else 1) + m.r.uniform(-.15, .15); d = unit(out * math.cos(rise) + axis * math.sin(rise)); clusters.append((t, axis, out, d, at(t) + out * radius * (.12 if young else 0) - d * long * .10, long, fat))
    heart = np.array([c[4] + c[3] * c[5] * .5 for c in clusters]); lines = np.array([c[3] for c in clusters]); half = np.array([(c[5] * .5, c[6] * .8) for c in clusters]) * .84
    for i, (t, axis, out, d, root, long, fat) in enumerate(clusters):
        s1 = unit(np.cross(d, (.3, .2, .9))); s2 = np.cross(d, s1); calyx(m, root, d, fat * (.85 if COARSE else .72), long * .88, leaf * ((.42, .40, .34) if COARSE else (.66, .64, .54)), 'calyx'); main = names[m.r.choice(len(names), p=odds)]      # neighbours colour alike
        crowd = max(3, int(5.2 * fat * long / (math.pi * size * size) * (.58 * DETAIL ** .7 if COARSE else look['dense'])))
        for j in range(crowd):
            h = 1 - (1 - (j + m.r.uniform(.1, .9)) / crowd) ** .9 * .92; b = j * GOLDEN + m.r.uniform(-.3, .3); o = s1 * math.cos(b) + s2 * math.sin(b)
            if i < count and o @ out < -.35 and h < .8: continue        # turned to the stem: nobody sees it
            q = root + d * long * h * .92 + o * fat * .84 * math.sin(math.pi * min(1, .12 + .86 * h) ** 1.15) ** .7
            to = q + o * size * .8 - heart; deep = (to * lines).sum(1); inside = (deep / half[:, 0]) ** 2 + ((to * to).sum(1) - deep ** 2) / half[:, 1] ** 2; inside[i] = 9
            if inside.min() < 1: continue                               # buried in a neighbour
            g = unit(d * (.75 + .9 * h) + o * (1.05 - .65 * h) + m.r.uniform(-.34, .34, 3)); s_ = size * m.r.uniform(.72, 1.22)
            if not COARSE and m.r.rand() < .09 * look['sugar']: leaflet(m, q - g * size, g, o - g * (o @ g), size * m.r.uniform(3.6, 5.8), size * m.r.uniform(.55, .85), leaf * m.r.uniform(.9, 1.0), look['trim'], .1, m.r.uniform(.3, 1.1))      # leaf tips stand between the calyxes
            tall = s_ * m.r.uniform(3.0, 4.3) * (.86 if COARSE else 1); calyx(m, q - g * s_ * (1.3 if COARSE else .9), g, s_, tall, bud * m.r.uniform(.80, 1.0), main if m.r.rand() < .7 else names[m.r.choice(len(names), p=odds)], o if h < .86 else None)
            if m.r.rand() < (.85 if young else look['hairs']) * (.6 if COARSE else 1):
                for _ in range(3 if young and not COARSE else 1): pistil(m, q + g * tall * .5, unit(g * .7 + o * .4 + m.r.uniform(-1.1, 1.1, 3)), m.r.uniform(.010, .021), hair * m.r.uniform(.88, 1.0))
        for _ in range(int((look['sugar'] + 1.3 * young) * (.22 if COARSE else 1) + m.r.rand())):
            b = m.r.uniform(-1.3, 1.3); o = unit(out * math.cos(b) + np.cross(axis, out) * math.sin(b) + axis * (m.r.uniform(.25, 1.0) + t)); n = (radius * (.9 if young else 1.1) + .012) * m.r.uniform(1.1, 2.0) * (1.15 - .45 * t)
            leaflet(m, at(t) + o * fat * .3, o, unit(axis - o * (axis @ o)), n, n * (.06 + .32 * look['slim']), leaf * m.r.uniform(.92, 1.0), look['trim'], .2, m.r.uniform(.3, 1.0), .30, m.r.uniform(-.5, .5))
    for i in range(0 if COARSE else max(2, int(length / .10))):              # small fans grow out of the flower itself
        t = m.r.uniform(.0, .62); b0 = i * 2.2 + phase; axis = unit(at(min(t + .02, 1)) - at(max(t - .02, 0))); s1 = unit(np.cross(axis, (.9, .1, .3))); out = s1 * math.cos(b0) + np.cross(axis, s1) * math.sin(b0); n = (radius * 1.2 + look['leaf'] * .38) * m.r.uniform(.8, 1.2) * (1.15 - .9 * t)
        fan(m, at(t) + out * radius * .4, unit(out + axis * .45), unit(axis - out * .3), n, leaf, 5 if n > .06 else 3, look['slim'] * .85, .2 + look['droop'] * .5, look['trim'])


def curve(a, b, sag, n=7):
    """Bent line from a to b: sag pulls the middle up or down so branches rise at their ends."""
    a, b = np.asarray(a, float), np.asarray(b, float); t = np.linspace(0, 1, n)[:, None]
    return a + (b - a) * t + UP * sag * np.sin(math.pi * t) * np.linalg.norm(b - a)


def along(path, t):
    path = np.asarray(path, float); cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    return np.array([np.interp(t * cum[-1], cum, path[:, k]) for k in range(3)])


def leafpair(m, q, yaw, size, leaf, look, fingers, old=0.0, single=False):
    """Hemp leaves stand in opposite pairs; each on a long stalk that leaves the stem upwards and lets the blade hang. `old` 0..1 wilts them and past a half turns them yellow; below 0 they still stand up."""
    for turn in (0,) if single else (0, math.pi):
        a = yaw + turn + m.r.uniform(-.2, .2); out = np.array((math.cos(a), 0, math.sin(a))); n = size * m.r.uniform(.85, 1.1); fade = old > .5
        tip = q + (out * .75 + UP * (.55 - .5 * old)) * n * m.r.uniform(.40, .55) * (.35 if single else 1); tube(m, curve(q, tip, -.06, 4), np.linspace(1, .7, 4) * (.0009 + .007 * n), leaf * np.array((1.0, .96, .80)), 3 if COARSE else 4)
        fan(m, tip, unit(out + UP * (.05 - .45 * old + m.r.uniform(-.12, .12))), unit(UP + out * (.25 + .5 * old)), n, np.ones(3) * m.r.uniform(.88, 1.0) if fade else leaf * m.r.uniform(.92, 1.0), fingers if n > .12 else 5 if n > .06 else 3, look['slim'], look['droop'] + .3 * old, 'old' if fade else None)


def shoot(m, path, thick, leaf, bud, hair, look, size, flower, spin, stemcol, trunk=False):
    """A stem with its pairs of leaves; its end is a growing tip or, in flower, a cola. `flower` is 0 for none, up to 1 for ripe."""
    path = np.asarray(path, float); length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum(); part = look['cola'] * (.75 + .25 * flower) * m.r.uniform(.85, 1.12) if flower else 0.0
    t = np.linspace(0, 1, len(path)); lean, wave = m.r.uniform(-1, 1, 3) * (1, .2, 1), m.r.uniform(-1, 1, 3) * (1, 0, 1)      # no flower stands like a candle
    path = path + (lean * (np.clip(t - .35, 0, 1) ** 2)[:, None] * 2.2 + wave * (np.sin(t * 7) * t)[:, None] * .35) * length * look['bend'] * (.45 if trunk else 1)
    cut = max(2, int(round(len(path) * (1 - part)))); tube(m, path, np.linspace(thick, thick * .30, len(path)) * np.where(t > 1 - part, .42, 1), stemcol, 4 if COARSE else 6 if thick > .008 else 5)
    nodes = max(2, int(length * (1 - part) / ((.040 + .22 * size) * look['node']) * ((.85 if DETAIL <= 1 else .60) if COARSE else 1) * DETAIL ** .5 * (1 if flower else 1.8)))
    for i in range(nodes):
        t = ((i + (1.2 if trunk else .6)) / (nodes + .6 * trunk)) ** .85 * (1 - part) * .97; leafpair(m, along(path, t), spin + i * (math.pi / 2 + .2), size * (1.0 - .45 * t) * (.55 + .45 * min(1, (i + 1) / 2)), leaf, look, look['fingers'], min(1, max(0, 1 + (look['old'] - t) * 6)) * m.r.uniform(.3, 1.2) if trunk and flower == 1 else 0)
    if flower:
        cola(m, path[cut - 1:], look['bud'] * (.55 + .45 * min(1, length / .6)), leaf, bud, hair, look, flower)
    else:
        for k in range(2 if COARSE else 6): leafpair(m, path[-1], spin + k * GOLDEN, size * (.62 - .09 * k), leaf, look, 5, -.4 - .35 * k, True)   # young leaves crowd the growing tip


def plant(look, stage, seed=7):
    """One hemp plant in real size, the ground at -0.5 and one block a metre.
    Stage 1 seedling, 2 leafy bush with no flowers, 3 early flower (thin colas of white hairs), 4 ripe."""
    m = Mesh(seed + stage + look['seed']); tint = np.asarray(look['tint'], float); leaf, bud, hair = tint, np.asarray(look['flower'], float), np.asarray(look['hair'], float) if stage == 4 else np.ones(3); stemcol = tint * np.array((1.0, .98, .82))
    tall = min(look['tall'], 1.90) * (.09, .52, .86, 1.0)[stage - 1]; base = np.array((m.r.uniform(-.03, .03), GROUND - .01, m.r.uniform(-.03, .03)))
    top = base + (m.r.uniform(-.04, .04) * tall, tall, m.r.uniform(-.04, .04) * tall); n = 16
    trunk = curve(base, top, 0, n) + np.c_[np.sin(np.linspace(0, 5, n)), np.zeros(n), np.cos(np.linspace(0, 4, n))] * .010 * tall
    spin = m.r.uniform(0, 6.3)
    if stage == 1:                                                 # seed leaves, one pair of single blades, the first small fans
        tube(m, trunk, np.linspace(.0035, .002, n), stemcol, 5)
        for k in range(2): a = spin + k * math.pi; o = np.array((math.cos(a), 0, math.sin(a))); leaflet(m, along(trunk, .45), o, UP, .022, .007, leaf, 'sugar', .1, .2, .1)
        leafpair(m, along(trunk, .66), spin + 1.571, .055, leaf, look, 1); leafpair(m, along(trunk, .92), spin, look['leaf'] * .42, leaf, look, 3)
        for k in range(3): leafpair(m, top, spin + 1.571 * (k + 1), look['leaf'] * (.34 - .09 * k), leaf, look, 5 - 2 * (k > 0), 0, k == 2)
        return m
    flower = (0, 0, .35, 1.0)[stage - 1]; size = look['leaf'] * (.80, .95, 1.0, 1.0)[stage - 1] * (1.25 if COARSE and DETAIL <= 1 else 1)      # few leaves have to be bigger ones
    shoot(m, trunk, (.005 + .007 * tall) * look['stout'], leaf, bud, hair, look, size, flower, spin, stemcol, True)
    pairs = max(2, int(look['pairs'] * (.6, .8, .9, 1)[stage - 1] * DETAIL ** .5 * (.8 if COARSE else 1)))
    for i in range(pairs):                                         # branches leave the stem in opposite pairs, each pair a quarter turn on
        t = .10 + (.86 - look['cola']) * i / (pairs - 1)
        for turn in (0, math.pi):
            yaw = spin + i * (math.pi / 2 + .2) + turn + m.r.uniform(-.2, .2); reach = look['wide'] * tall * (1 - t) ** look['taper'] * m.r.uniform(.78, 1.12)
            if reach < .06: continue
            a = along(trunk, t); out = np.array((math.cos(yaw), 0, math.sin(yaw))); b = a + out * reach + UP * reach * look['rise'] * m.r.uniform(.8, 1.2)
            shoot(m, curve(a, b, look['sag'], 12), (.003 + .008 * reach) * look['stout'], leaf, bud * m.r.uniform(.94, 1.0), hair, look, size * .80, flower, yaw + 1.3, stemcol)
    return m


# What tells the strains apart besides height and colour.
# leaf: length of a big fan, slim: width of a finger against its length, droop: hang of the leaves, old: share of the stem whose leaves are yellow when ripe
# pairs, node: branch pairs and distance of the leaves, wide, rise, sag, taper: reach, steepness, bow and shape of the crown, stout: thickness of the wood, bend: how far tips lean
# cola: share of a stem in flower, bud: its radius, gap: distance of the clusters, round: their width against length, fox: chance of a long foxtail, calyx: size of one, dense: how many, hairs, sugar: amount
# skin: regions of the sheet its calyxes wear and how often, trim: that of its sugar leaves
SHAPE = {
    'northernlights': dict(seed=11, leaf=.23, slim=.115, fingers=7, droop=.10, old=.10, pairs=5, node=1.0, wide=.40, rise=1.00, sag=-.16, taper=.80, stout=1.15, bend=.05, cola=.36, bud=.050, gap=.36, round=.52, fox=.08,
                           calyx=.0037, dense=.55, hairs=.38, sugar=.8, skin=(('purple', .45), ('calyx', .55)), trim='sugarpurple'),
    'whitewidow': dict(seed=23, leaf=.22, slim=.100, fingers=7, droop=.12, old=.12, pairs=6, node=1.15, wide=.34, rise=1.25, sag=-.15, taper=.75, stout=1.0, bend=.07, cola=.30, bud=.037, gap=.52, round=.64, fox=.0,
                       calyx=.0034, dense=.55, hairs=.40, sugar=.8, skin=(('frost', .80), ('calyx', .20)), trim='sugarfrost'),
    'charlottesweb': dict(seed=37, leaf=.21, slim=.068, fingers=7, droop=.32, old=.14, pairs=8, node=1.45, wide=.24, rise=1.75, sag=-.10, taper=.60, stout=.85, bend=.10, cola=.36, bud=.026, gap=.78, round=.44, fox=.15,
                          calyx=.0031, dense=.70, hairs=.55, sugar=1.0, skin=(('calyx', 1.0),), trim='sugar'),
    'amnesiahaze': dict(seed=41, leaf=.25, slim=.052, fingers=9, droop=.42, old=.16, pairs=7, node=1.45, wide=.27, rise=1.45, sag=-.06, taper=.65, stout=.85, bend=.11, cola=.33, bud=.029, gap=.44, round=.36, fox=.60,
                        calyx=.0033, dense=.60, hairs=.52, sugar=.7, skin=(('calyx', .85), ('frost', .15)), trim='sugar'),
    'gorillaglue': dict(seed=59, leaf=.21, slim=.110, fingers=7, droop=.18, old=.08, pairs=5, node=.95, wide=.46, rise=.95, sag=-.02, taper=.70, stout=1.45, bend=.08, cola=.38, bud=.048, gap=.48, round=.60, fox=.12,
                        calyx=.0037, dense=.55, hairs=.68, sugar=.8, skin=(('frost', .40), ('calyx', .60)), trim='sugarfrost'),
}


def looks():
    """Shape and colours of every strain: SHAPE and the table in era.py. The sheet is drawn as light as the palest strain; corners only darken it."""
    from era import STRAINS
    out = {}
    for key, s in STRAINS.items():
        leaf, bud, hair = (np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)]) / 255 for c in s[8][:3])
        out[key] = dict(SHAPE[key], tall=s[8][3], tint=np.clip((leaf / (.455, .706, .369)) ** 1.2 * (1.12, 1.0, .82), 0, 1), flower=(bud / bud.max()) ** .5, hair=hair ** 2.2 * .80 + .02)      # corner colours are linear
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


def blade(r, w, h, teeth, frost, turn=None):
    """Leaflet in its own coordinates: x along the midrib, y across. `turn` is the colour it takes from the edges and the tip inwards. Returns colour, height and gloss."""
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
    dark, mid, pale = np.array((.200, .370, .110)), np.array((.360, .535, .165)), np.array((.62, .74, .36))
    col = dark + (mid - dark) * (mottle * .75 + grain * .25)[..., None]
    col = col * (1 - .10 * quilt[..., None]) + (pale - col) * np.clip(vein * .85 + net * .28, 0, 1)[..., None]
    if turn is not None:
        x, y = np.linspace(0, 1, w)[None], np.abs(np.linspace(-1, 1, h))[:, None]; far = np.clip(-.05 + .75 * x * x + .55 * y + 1.1 * (fractal(r, (w, h), (5, 3)) - .5) - .55 * vein, 0, 1)
        col = col + (np.asarray(turn) * (.80 + .35 * mottle + .1 * grain)[..., None] - col) * far[..., None]
    high = .55 - .42 * vein - .12 * net + .30 * (1 - quilt) * .5 + .05 * grain
    gloss = .16 + .08 * grain - .06 * vein
    if frost:                                                     # resin heads, thickest near the flower
        x = np.linspace(0, 1, w)[None]; dots = (r.rand(h, w) < .10 * (1.15 - x) * frost).astype(float)
        dots = np.asarray(Image.fromarray((dots * 255).astype('u1')).filter(ImageFilter.GaussianBlur(.7)), float) / 255 * 2.6
        dots = np.clip(dots, 0, 1); col = col * 1.10 + (np.array((.90, .93, .82)) - col * 1.10) * dots[..., None] * .85; high = high + .35 * dots; gloss = gloss + .35 * dots
    return col, high, gloss


def sheet():
    """The whole sheet, shared by all strains: colour, relief and gloss."""
    r = np.random.RandomState(3)
    col = np.zeros((SHEET, SHEET, 3)) + np.array((.15, .32, .08)); high = np.full((SHEET, SHEET), .5); gloss = np.full((SHEET, SHEET), .3)
    def put(region, c, h_, g):
        x, y, w, h = REGION[region]; col[y:y + h, x:x + w], high[y:y + h, x:x + w], gloss[y:y + h, x:x + w] = c, h_, g
    for region, frost, turn in (('leaf', 0, None), ('small', 0, None), ('few', 0, None), ('sugar', .8, None), ('old', 0, (.70, .62, .24)), ('sugarpurple', .8, (.33, .21, .36)), ('sugarfrost', 1.1, None)):
        x, y, w, h = REGION[region]; c, h_, g = blade(r, w, h, TEETH[region], frost, turn); put(region, np.clip(c, 0, 1), h_, g)
    for region, base, beak, heads in (('calyx', (.58, .68, .38), (.43, .56, .27), 9000), ('purple', (.50, .59, .32), (.41, .25, .42), 9000), ('frost', (.72, .77, .52), (.66, .72, .44), 20000)):
        x, y, w, h = REGION[region]; ribs = .5 + .5 * np.sin(np.linspace(0, 75, w)[None] + fractal(r, (w, h), (5, 5)) * 9); mott = fractal(r, (w, h), (9, 9))      # flower skin: ribbed, crowded with resin heads, its beak at the top
        up = np.clip(np.linspace(1.25, -.25, h)[:, None] + (mott - .5) * 1.2, 0, 1)[..., None]
        c = (np.array(base) * (1 - up) + np.array(beak) * up) * (.84 + .30 * mott[..., None]) * (1 - .08 * ribs[..., None])
        dots = np.zeros((h, w)); px, py = r.randint(2, w - 2, heads), r.randint(2, h - 2, heads); dots[py, px] = 1
        big = np.clip(np.asarray(Image.fromarray((dots * 255).astype('u1')).filter(ImageFilter.GaussianBlur(.9)), float) / 255 * 4.5, 0, 1)
        put(region, np.clip(c + (np.array((.96, .96, .90)) - c) * big[..., None] * .75, 0, 1), .45 + .05 * ribs + .16 * big, .20 + .35 * big)
    x, y, w, h = REGION['stem']                                 # fibrous stem, ridged along its length
    ridge = .5 + .5 * np.sin(np.linspace(0, 2 * math.pi * 9, w)[None] + fractal(r, (w, h), (2, 20))[..., :] * 2.5); fibre = fractal(r, (w, h), (90, 6), 3)
    c = np.array((.44, .56, .24))[None, None] * (.90 + .08 * ridge[..., None] + .14 * fibre[..., None]); c = c + (np.array((.55, .42, .30)) - c) * np.clip(fractal(r, (w, h), (3, 8)) - .60, 0, 1)[..., None] * 1.4
    put('stem', np.clip(c, 0, 1), .40 + .30 * ridge + .15 * fibre, .30 + .1 * fibre)
    x, y, w, h = REGION['hair']
    put('hair', np.array((.97, .95, .87)) * (.93 + .07 * fractal(r, (w, h), (40, 4), 2)[..., None]), .5, .30)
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
    for level, COARSE, DETAIL in (('full', False, 1.0), ('mid', True, 2.0), ('low', True, 1.0)):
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
