"""The Hemp Workshop and the Grow Box: real tools in real size, with flowers and a plant from hempreal.py.

usage: python hempstation.py <out folder>     writes <type>.full|mid|low.mesh and station_albedo|normal|hss|glow.png for HempLook.cs
hempworkshop() and growbox() return the plain models every player gets from the server; write() draws their block material.
Textures hold colour only. The front of a triangle is where cross(b - a, c - a) points; seen from +x the picture's right is +z.
"""
import contextlib
import functools
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import hempreal
from hempreal import GOLDEN, UP, fractal, grid, unit

SHEET, LIMIT, TOP = 2048, 21000, .50                            # triangles the game's importer takes; bench height the work animations are made for
# places on the sheet in pixels: x, y, width, height
REGION = {**{f'wood{i}': (1024, 160 * i, 1024, 160) for i in range(4)}, 'steel': (1024, 640, 512, 256), 'black': (1536, 640, 512, 256), 'mylar': (1024, 896, 512, 384), 'soil': (1536, 896, 512, 384),
          'jar': (0, 1024, 1024, 224), **{f'label{i}': (204 * i, 1248, 204, 144) for i in range(5)}, 'fabric': (0, 1392, 512, 256), 'foil': (512, 1392, 512, 256), 'paper': (0, 1648, 512, 200), 'trim': (0, 1848, 1024, 200),
          'led': (1024, 1280, 1024, 128), 'glass': (1024, 1408, 256, 256), 'climate': (1536, 1536, 256, 128), 'gauge': (1792, 1536, 128, 128), **{k: (1024 + 128 * i, 1664, 128, 128) for i, k in enumerate(('rubber', 'red', 'brass', 'clay', 'white', 'green', 'dark'))},
          'plate': (1280, 1792, 256, 128), 'panel': (1536, 1792, 512, 128), 'twine': (1280, 1920, 256, 128), 'burlap': (1536, 1920, 512, 128)}
METRE = {'wood': 1000, 'steel': 1400, 'black': 1100, 'mylar': 900, 'soil': 1300, 'fabric': 1100, 'foil': 1200, 'paper': 2000, 'trim': 2200, 'twine': 9000, 'burlap': 1000}      # pixels to a metre
STRAINS = ('northernlights', 'whitewidow', 'charlottesweb', 'amnesiahaze', 'gorillaglue')


def turn(yaw=0.0, pitch=0.0, roll=0.0):
    """Rotation about x (pitch), then z (roll), then y (yaw)."""
    a, b, c = (np.array((math.cos(v), math.sin(v))) for v in (yaw, pitch, roll))
    return np.array(((a[0], 0, a[1]), (0, 1, 0), (-a[1], 0, a[0]))) @ np.array(((c[0], -c[1], 0), (c[1], c[0], 0), (0, 0, 1))) @ np.array(((1, 0, 0), (0, b[0], -b[1]), (0, b[1], b[0])))


class Station(hempreal.Mesh):
    """Solids lie on the station sheet, hemp on the copy of its own sheet in the first quarter. `fine`: 0 plain, 1 middle, 2 full."""
    def __init__(s, fine, seed):
        super().__init__(seed); s.fine, s.R, s.T, s.welds, s.weld = fine, np.eye(3), np.zeros(3), [], 0; s.boxes = []

    def pick(s, *choices): return choices[s.fine]

    @contextlib.contextmanager
    def at(s, x, y, z, **angles):
        keep = s.R, s.T; s.T = s.T + s.R @ np.array((x, y, z), float); s.R = s.R @ turn(**angles)
        try: yield
        finally: s.R, s.T = keep

    def add(s, pts, uvs, col, tris, both=False):
        super().add(np.asarray(pts, float) @ s.R.T + s.T, np.asarray(uvs, float) * .5 + (0, .5), col, tris, both); s.welds += [np.full(len(pts), -1)] * (2 if both else 1)

    def solid(s, pts, uvs, tris, col=1.0, both=False, weld=True):
        """Corners at one place share a normal, weighted by area, so narrow bevels shade as round edges."""
        col = np.broadcast_to(col, 3) if np.ndim(col) < 2 else col; super().add(np.asarray(pts, float) @ s.R.T + s.T, uvs, col, tris, both)
        for _ in range(2 if both else 1): s.weld += 1; s.welds.append(np.full(len(pts), s.weld if weld else -1))

    def arrays(s):
        p, _, uv, c, t = super().arrays(); face = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]); weld = np.concatenate(s.welds)
        x, y, z = (np.round(p * 2e4).astype(np.int64) + 65536).T; key = (((weld.astype(np.int64) << 17 | x) << 17 | y) << 17) | z; key[weld < 0] = -1 - np.arange((weld < 0).sum()); _, same = np.unique(key, return_inverse=True)
        n = np.zeros((same.max() + 1, 3))
        for k in range(3): np.add.at(n, same[t[:, k]], face)
        n = n[same]; return p, n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-15), uv, c, t


def spot(region, u, v):
    """Sheet coordinates inside a region, u to the right and v down, 0..1."""
    x, y, w, h = REGION[region]; return np.stack([(x + 4 + np.asarray(u) * (w - 8)) / SHEET, 1 - (y + 4 + np.asarray(v) * (h - 8)) / SHEET], -1)


def skin(m, mat, u, v):
    """Places a flat piece measured in metres somewhere on its material, shrunk only when it is larger than the material."""
    if mat == 'wood': mat = f'wood{m.r.randint(4)}'
    _, _, w, h = REGION[mat]; per = METRE.get(mat.rstrip('0123456789'), 0); out = []
    if not mat.startswith('wood'): per = min(per, (w - 8) / max(np.ptp(u), 1e-9), (h - 8) / max(np.ptp(v), 1e-9))      # only grain may be stretched
    for a, size in ((np.asarray(u, float), w - 8), (np.asarray(v, float), h - 8)):
        a = a - a.min(); wide = a.max() * per / size if per else 0; out.append((a / max(a.max(), 1e-9)) if not per or wide > 1 else a * per / size + m.r.uniform(0, 1 - wide))
    return spot(mat, *out)


def box(m, lo, hi, mat, col=1.0, b=.004, along=None):
    """Box with rounded edges; the grain runs along its longest side."""
    lo, hi = np.minimum(lo, hi).astype(float), np.maximum(lo, hi).astype(float); mid, half = (lo + hi) / 2, (hi - lo) / 2; b = min(b, .8 * half.min()); along = int(np.argmax(half)) if along is None else along
    for axis in range(3):
        i, j = [k for k in range(3) if k != axis]
        if j == along: i, j = j, i
        for sg in (-1, 1):
            a = np.array((-1, 1)) if not m.fine else np.array((-2, -1, 1, 2)); A, B = (g.ravel() for g in np.meshgrid(a, a, indexing='ij')); q = np.zeros((len(A), 3)); edge = (np.abs(A) > 1).astype(int) + (np.abs(B) > 1)
            if m.fine:
                drop = b * np.array((0, .293, .423))[edge]
                for k, g in ((i, A), (j, B)): q[:, k] = np.sign(g) * (half[k] - np.where(np.abs(g) > 1, drop, b))
                q[:, axis] = sg * (half[axis] - drop)
            else: q[:, i], q[:, j], q[:, axis] = A * half[i], B * half[j], sg * half[axis]
            t = grid(len(a), len(a)); p = q + mid; n = np.cross(p[t[0, 1]] - p[t[0, 0]], p[t[0, 2]] - p[t[0, 0]])
            m.solid(p, skin(m, mat, q[:, i], q[:, j]), t if n[axis] * sg > 0 else t[:, ::-1], col, weld=False) if not m.fine else m.boxes.append((p, skin(m, mat, q[:, i], q[:, j]), t if n[axis] * sg > 0 else t[:, ::-1]))
    if m.fine:
        off = np.cumsum([0] + [len(x[0]) for x in m.boxes[:-1]]); m.solid(np.concatenate([x[0] for x in m.boxes]), np.concatenate([x[1] for x in m.boxes]), np.concatenate([x[2] + o for x, o in zip(m.boxes, off)]), col); m.boxes.clear()


def patch(m, pts, mat, col=1.0, both=False, uv=None):
    """Lattice of points (rows x columns x 3); without uv it fills its region: columns run to the right, rows down."""
    pts = np.asarray(pts, float); r, c = pts.shape[:2]
    if uv is None: v, u = np.meshgrid(np.linspace(0, 1, r), np.linspace(0, 1, c), indexing='ij'); uv = spot(mat, u, v)
    m.solid(pts.reshape(-1, 3), uv.reshape(-1, 2), grid(r, c), col, both)


def cloth(m, pts, mat, col=1.0, both=False):
    """Like patch, but in the true scale of the material."""
    pts = np.asarray(pts, float); u, v = np.linalg.norm(np.diff(pts, axis=1), axis=2).mean(0), np.linalg.norm(np.diff(pts, axis=0), axis=2).mean(1); V, U = np.meshgrid(np.r_[0, np.cumsum(v)], np.r_[0, np.cumsum(u)], indexing='ij')
    patch(m, pts, mat, col, both, skin(m, mat, U, V))


def lathe(m, profile, mat, sides=None, col=1.0, fold=0, wobble=0.0):
    """Turned body about y: (radius, height) from the bottom up, listed along its outer side. `fold`: the material runs to and fro that many times."""
    sides = sides or m.pick(10, 16, 32); q = np.asarray(profile, float); a = np.linspace(0, 2 * math.pi, sides + 1); w = 1 + wobble * np.sin(a * 5 + 1) * np.sin(a * 2)
    pts = np.stack([np.outer(q[:, 0], np.cos(a) * w), np.repeat(q[:, 1:2], sides + 1, 1), np.outer(q[:, 0], np.sin(a) * w)], -1); down = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    U, V = np.meshgrid(a, down); r = float(q[:, 0].max()); U = np.abs((U * fold / (2 * math.pi) + 1) % 2 - 1) * 2 * math.pi / fold if fold else U
    m.solid(pts.reshape(-1, 3), (skin(m, mat, V, U * r) if fold else skin(m, mat, U * r, V)).reshape(-1, 2), grid(len(q), sides + 1), col)



def pipe(m, path, radius, mat, sides=None, col=1.0, ends=False):
    """Round bar, wire, hose or duct along a line of points."""
    path = np.asarray(path, float); k = len(path); sides = sides or m.pick(4, 6, 10); d = np.gradient(path, axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-12
    side = np.cross(d, (.31, .17, .93)); side /= np.linalg.norm(side, axis=1, keepdims=True); other = np.cross(d, side); a = np.linspace(0, 2 * math.pi, sides + 1); r = np.broadcast_to(radius, k).astype(float)
    if ends: path, d, side, other, r, k = path[[0, *range(k), -1]], d[[0, *range(k), -1]], side[[0, *range(k), -1]], other[[0, *range(k), -1]], np.r_[1e-5, r, 1e-5], k + 2
    pts = path[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * side[:, None] + np.sin(a)[None, :, None] * other[:, None]); run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    U, V = np.meshgrid(run, a * r.max(), indexing='ij'); m.solid(pts.reshape(-1, 3), skin(m, mat, U, V).reshape(-1, 2), grid(k, sides + 1)[:, ::-1], col)


def screw(m, x, y, z, r=.005, mat='steel', **angles):
    if m.fine:
        with m.at(x, y, z, **angles): lathe(m, [(r, 0), (r, r * .5), (r * .8, r * .75), (r * .45, r * .75), (r * .4, r * .45), (1e-5, r * .45)], mat, m.pick(4, 6, 8))


def arc(a, b, lift, n=9):
    """Line from a to b that hangs (lift < 0) or bows upwards."""
    a, b = np.asarray(a, float), np.asarray(b, float); t = np.linspace(0, 1, n)[:, None]; return a + (b - a) * t + UP * lift * np.sin(math.pi * t)


def smooth(path):
    """Rounds the corners of a hose."""
    path = np.asarray(path, float)
    for _ in range(3): path = np.concatenate([path[:1], np.stack([path[:-1] * .75 + path[1:] * .25, path[:-1] * .25 + path[1:] * .75], 1).reshape(-1, 3), path[-1:]])
    return path


def bract(m, at, axis, r, high, col, skin_, out, fine):
    """Outer half of a swollen calyx, rounder than the one hempreal.py makes for flowers seen from afar."""
    side = unit(np.cross(axis, out)); front = np.cross(side, axis); a = np.linspace(-1.9, 1.9, 4) + m.r.uniform(-.2, .2); rows = np.array(((0, .60), (.32, 1.0), (.68, .68), (1, 0)) if fine else ((0, .62), (.40, 1.0), (1, 0))); k = len(rows)
    pts = at + axis * (rows[:, :1] * high)[:, None] + (np.cos(a)[:, None] * front + np.sin(a)[:, None] * side) * (rows[:, 1:] * r)[:, None] + front * (rows[:, :1] ** 2 * high * m.r.uniform(-.30, .10))[:, None]
    m.add(pts.reshape(-1, 3), hempreal.place(skin_, np.tile(m.r.uniform(0, .55) + .15 * np.arange(4), k), np.repeat(1 - rows[:, 0], 4)), col, np.delete(grid(k, 4)[:, ::-1], np.s_[(k - 2) * 3:(k - 1) * 3], 0))


def nug(m, x, y, z, size, strain, yaw=0.0, pitch=1.4, slim=1.0, hairs=1.0):
    """Trimmed dry flower: tight swollen calyxes and curled hairs without leaves; `slim` stretches it to the cola of a branch."""
    look = hempreal.looks()[strain]; bud, hair = look['flower'] * (.80, .78, .62), look['hair']; skins, odds = zip(*look['skin']); long, wide = size * m.r.uniform(.95, 1.25), size * m.r.uniform(.36, .44) / slim
    part = .0030 * m.pick(1.7, 1.35, 1.0) * (size / slim / .045) ** .5 * (1 if m.fine else hempreal.DETAIL ** -.25) * (1.25 if slim > 1 else .95); count = int(m.pick(.8, 1.0, 1.15) * (.55 if slim > 1 else .8) * 4.0 * wide * long / part ** 2 * (1 if m.fine else hempreal.DETAIL))
    with m.at(x, y, z, yaw=yaw, pitch=pitch):
        knobs = m.r.uniform(2.2, 3.2) * slim ** .5; p1, p2 = m.r.uniform(0, 6.3, 2); n = m.pick(6, 7, 9)
        body = lambda t, b: wide * math.sin(math.pi * (.07 + .87 * t) ** .85) ** .6 * (1 + .16 * np.sin(t * knobs * 6.28 + b) + .17 * np.sin(2 * b + p1 + 3 * t) + .10 * np.sin(3 * b + p2 - 5 * t))      # lumps of single flowers
        a = np.linspace(0, 2 * math.pi, n + 1); rows = np.linspace(0, 1, n); pts = np.stack([np.stack([body(t, a) * .74 * (0 < t < 1) * np.cos(a), np.full(n + 1, (t - .5) * long), body(t, a) * .74 * (0 < t < 1) * np.sin(a)], -1) for t in rows])
        m.add(pts.reshape(-1, 3), hempreal.place(skins[0], np.tile(a / 6.29, n), np.repeat(rows, n + 1)), bud * m.pick(.60, .46, .40), grid(n, n + 1))
        for i in range(count):
            t = (i + m.r.uniform(.1, .9)) / count; b = i * GOLDEN + m.r.uniform(-.5, .5); out = np.array((math.cos(b), 0, math.sin(b))); q = out * body(t, b) * m.r.uniform(.66, .92) + UP * (t - .5) * long; d = unit(out * .8 + UP * min(.55 + .9 * t, 12 * t - .8) + m.r.uniform(-.65, .65, 3)); s_ = part * m.r.uniform(.6, 1.3)
            col = bud * m.r.uniform(.68, 1.0) * (1, m.r.uniform(.93, 1), m.r.uniform(.85, 1)); kind = skins[m.r.choice(len(skins), p=odds)]; high = s_ * m.r.uniform(1.9, 2.7)
            if m.fine < 2: hempreal.calyx(m, q - out * s_ * .3, d, s_, high, col, kind, out)
            else: bract(m, q - out * s_ * .1, d, s_, high, col, kind, out, slim == 1)
            if m.r.rand() < m.pick(.12, .4, 1.0) * hairs: hempreal.pistil(m, q + d * s_ * 1.6, unit(d + m.r.uniform(-.9, .9, 3)), s_ * m.r.uniform(2.0, 3.5), hair * m.r.uniform(.8, 1.0))


def branch(m, x, y, z, long, strain, yaw):
    """Cut branch hung upside down to dry: leaves stripped, dense flowers down the stem and on every side shoot, a few sugar leaves curled between them."""
    look = hempreal.looks()[strain]; leaf = look['tint'] * (.95, .85, .62); wood_ = leaf * (1.0, .86, .7); r = .0165 * look['bud'] ** .3 / .036 ** .3
    top = np.array((x, y, z)); tip = top + (m.r.uniform(-.02, .02), -long, m.r.uniform(-.02, .02)); stem = arc(top, tip, 0, 10); stem[1:-1, ::2] += m.r.uniform(-.0035, .0035, (8, 2)); hempreal.tube(m, stem, np.linspace(.0045, .0014, 10), wood_, m.pick(3, 5, 8))

    def cola(a, b, wide):
        """Flower from a to b."""
        d = b - a; size = np.linalg.norm(d) * .98; mid = (a + b) / 2; d = d / (size / .98); nug(m, *mid, size, strain, math.atan2(d[0], d[2]), math.acos(np.clip(d[1], -1, 1)), max(1.01, .40 * size / wide), .3)
        for _ in range(m.pick(0, 3, 6)):
            g = m.r.uniform(0, 6.3); out = np.array((math.cos(g), 0, math.sin(g))); hempreal.fan(m, a + (b - a) * m.r.uniform(.1, .75) + out * wide * .7, unit(out * .8 + d), out, m.r.uniform(.018, .030), leaf * m.r.uniform(.75, 1), 3, .13, .5)
    cola(hempreal.along(stem, .50), tip - UP * .008, r * 1.12)
    for i in range(6):
        t = .15 + .062 * i; a = yaw + i * 2.4; out = np.array((math.cos(a), 0, math.sin(a))); q = hempreal.along(stem, t); n = long * (.40 - .16 * t) * m.r.uniform(.9, 1.1); start = q + out * (r * 1.3 + .004) - UP * n * .24
        hempreal.tube(m, arc(q, start, -.003, 5), np.linspace(.0026, .0018, 5), wood_, m.pick(3, 4, 6)); cola(start + UP * n * .10, start + out * n * .20 - UP * n * .72, r * m.r.uniform(.78, .98))


def leaf_of(strain): return hempreal.looks()[strain]['tint']


def jar(m, x, y, z, size, label, lid='steel'):
    """Screw jar full of flowers. The game draws no glass, so the wall shows what stands behind it and shines like glass."""
    r, h = .043 * size, .118 * size
    with m.at(x, y, z, yaw=m.r.uniform(-.12, .12)):
        lathe(m, [(1e-5, .003), (r * .80, .003), (r * .92, 0), (r * .985, .004), (r, .010)], 'glass')
        a = np.linspace(0, 2 * math.pi, m.pick(12, 20, 40) + 1); rows = np.array([(r, .010), (r, h * .5), (r, h * .78), (r * .97, h * .84), (r * .87, h * .90), (r * .80, h * .93)]); off = m.r.uniform(0, .45)
        pts = np.stack([np.outer(rows[:, 0], np.cos(a)), np.repeat(rows[:, 1:], len(a), 1), np.outer(rows[:, 0], np.sin(a))], -1); U, V = np.meshgrid(off + .55 * a / (2 * math.pi), 1 - (rows[:, 1] - .010) / (rows[-1, 1] - .010)); patch(m, pts, 'jar', uv=spot('jar', U, V))
        k = r * .86; ribs = [(k, h * .935), (k * 1.03, h * .94), (k * 1.03, h * 1.03), (k * .99, h * 1.055), (k * .90, h * 1.06), (k * .87, h * 1.05), (1e-5, h * 1.05)]; lathe(m, [(k * .8, h * .92), *ribs], lid)
        if m.fine: lathe(m, [(k * 1.03, h * .955), (k * 1.055, h * .962), (k * 1.03, h * .970)], lid); lathe(m, [(k * 1.03, h * 1.0), (k * 1.055, h * 1.007), (k * 1.03, h * 1.015)], lid)
        out = r * m.pick(1.045, 1.02, 1.012)                     # clear of the corners of the wall
        for side in (0, math.pi):
            b = np.linspace(-.72, .72, m.pick(4, 7, 13)) + side; patch(m, [[(out * math.cos(t), v, out * math.sin(t)) for t in b] for v in (h * .68, h * .17)], f'label{label}')


def lever_press(m):
    """Hand press: heated plates between a base and a yoke on two columns; the lever turns on the axle, 19 cm above the bench."""
    with m.at(0, TOP, 0):
        box(m, (-.095, .004, -.135), (.095, .024, .135), 'black', b=.004); box(m, (-.040, .024, -.034), (.040, .032, .034), 'white', b=.001)
        for sz in (-.108, .108):
            pipe(m, [(0, .024, sz), (0, .15, sz), (0, .216, sz)], .012, 'steel', m.pick(8, 14, 24), ends=True)
            for y in (.024, .200):
                with m.at(0, y, sz): lathe(m, [(.012, 0), (.020, .0), (.021, .002), (.021, .011), (.020, .013), (.012, .013)], 'steel', 6)
        box(m, (-.075, .032, -.062), (.075, .060, .062), 'steel', 1.12, b=.003); box(m, (-.075, .115, -.062), (.075, .143, .062), 'steel', 1.12, b=.003); box(m, (-.040, .143, -.034), (.040, .149, .034), 'white', b=.001)
        for sz in (-1, 1): box(m, (-.030, .150, sz * .120), (.030, .200, sz * .044), 'black', b=.004); pipe(m, [(0, .190, sz * .040), (0, .190, sz * .058)], .017, 'steel', m.pick(8, 14, 24), ends=True)
        pipe(m, [(0, .149, 0), (0, .164, 0)], .016, 'steel', m.pick(8, 12, 20), ends=True)
        n = m.pick(5, 9, 17); X, Z = np.meshgrid(np.linspace(.115, -.115, n), np.linspace(-.052, .052, 5), indexing='ij'); cloth(m, np.stack([X, .0615 + .5 * np.clip(np.abs(X) - .078, 0, 1), Z], -1), 'paper', both=True)
        for sg in (-1, 1):
            for y in (.046, .129):
                for z in (-.045, .045): screw(m, sg * .075, y, z, .0045, roll=-sg * math.pi / 2)
            with m.at(sg * .031, .172, .082, roll=-sg * math.pi / 2): lathe(m, [(.004, -.004), (.004, .001), (.019, .001), (.021, .003), (.021, .010), (.018, .0115)], 'brass'); disc(m, .0175, .0105, 'gauge', sg)
            plate(m, sg * .0306, .175, -.082, .050, .025, 'plate', sg)


def plate(m, x, y, z, wide, high, mat, sg):
    """Upright picture facing +x (sg 1) or -x, readable from there."""
    a, b = z - sg * wide / 2, z + sg * wide / 2; patch(m, [[(x, y + high / 2, a), (x, y + high / 2, b)], [(x, y - high / 2, a), (x, y - high / 2, b)]], mat)


def disc(m, r, y, mat, sg=1):
    """Round picture on top of a turned body lying on its side; `sg` is the side it faces."""
    a = np.linspace(0, 2 * math.pi, m.pick(10, 18, 32) + 1)[:-1]; n = len(a); p = np.r_[[(0, y, 0)], np.c_[r * np.cos(a), np.full(n, y), r * np.sin(a)]]
    uv = spot(mat, np.r_[.5, .5 + .5 * sg * np.sin(a)], np.r_[.5, .5 + .5 * sg * np.cos(a)]); m.solid(p, uv, [(0, 1 + (i + 1) % n, 1 + i) for i in range(n)])


def blob(m, lx, high, lz, mat, col=1.0, wobble=.16):
    """Flat drop."""
    a, rows = np.linspace(0, 2 * math.pi, m.pick(7, 12, 20) + 1), ((1.0, 0), (.93, .55), (.70, .88), (.35, 1.0), (.001, 1.0)); w = 1 + wobble * np.sin(a * 3 + m.r.uniform(0, 6)) * np.sin(a)
    pts = np.array([[(lx * r * k * math.cos(t), high * h, lz * r * k * math.sin(t)) for t, k in zip(a, w)] for r, h in rows]); U, V = np.meshgrid(a, (1, .93, .70, .35, 0)); patch(m, pts, mat, col, uv=skin(m, mat, pts[..., 0], pts[..., 2]) if mat in METRE else spot(mat, .5 + .45 * np.cos(U) * V, .5 + .45 * np.sin(U) * V))


def heap(m, x0, x1, z0, z1, y, high, mat, n):
    """Loose stuff filling a container, higher in the middle."""
    X, Z = np.meshgrid(np.linspace(x0, x1, n), np.linspace(z0, z1, n), indexing='ij'); u, v = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, n), indexing='ij')
    cloth(m, np.stack([X, y + high * (1 - u ** 2) * (1 - v ** 2) + m.r.uniform(-.12, .12, X.shape) * high * (np.maximum(np.abs(u), np.abs(v)) < 1), Z], -1)[:, ::-1], mat)


def bench(m):
    """Worn oak bench: six top boards, aprons, square legs, a slatted shelf."""
    w = .96 / 6
    for i in range(6):
        e = m.r.uniform(-.002, .002); box(m, (-.48 + w * i + .0018, TOP - .042, -.49 + abs(e)), (-.48 + w * (i + 1) - .0018, TOP + min(e, 0), .49 - abs(e)), 'wood', m.r.uniform(.80, 1.08), b=.005)
        for z in (-.415, .415): screw(m, -.48 + w * (i + .5), TOP - .0035, z, .006, 'dark')
    for sg in (-1, 1):
        box(m, (sg * .425, TOP - .135, -.40), (sg * .450, TOP - .043, .40), 'wood', .80); box(m, (-.40, TOP - .135, sg * .435), (.40, TOP - .043, sg * .460), 'wood', .80); box(m, (-.41, -.375, sg * .405), (.41, -.330, sg * .445), 'wood', .76)
        for z in (-.425, .425):
            box(m, (sg * .400 - .036, -.5, z - .036), (sg * .400 + .036, TOP - .043, z + .036), 'wood', .84, b=.007)
            for y in (TOP - .110, TOP - .072): screw(m, sg * .450, y, z * .92, .008, 'dark', roll=-sg * math.pi / 2)
    for i in range(5): box(m, (-.44 + .178 * i, -.329, -.47), (-.44 + .178 * i + .168, -.311, .47), 'wood', m.r.uniform(.74, .90))


def crate(m, x, z, lx, lz, high, y):
    """Slatted box."""
    n = 3; s_ = high / n
    for i in range(n):
        for sg in (-1, 1): box(m, (x + sg * lx, y + s_ * i + .004, z - lz), (x + sg * (lx - .010), y + s_ * (i + 1) - .004, z + lz), 'wood', m.r.uniform(1.0, 1.12), b=.002); box(m, (x - lx + .010, y + s_ * i + .004, z + sg * lz), (x + lx - .010, y + s_ * (i + 1) - .004, z + sg * (lz - .010)), 'wood', m.r.uniform(1.0, 1.12), b=.002)
    for sx in (-1, 1):
        for sz in (-1, 1): box(m, (x + sx * (lx - .010), y, z + sz * (lz - .010)), (x + sx * (lx - .030), y + high, z + sz * (lz - .030)), 'wood', .95, b=.002)


def workshop(fine):
    m = Station(fine, 31); bench(m); lever_press(m); low, y = -.311, TOP; bar = y + .92
    for z in (-.462, .462): box(m, (-.016, y, z - .016), (.016, bar + .022, z + .016), 'wood', .92); box(m, (-.075, y, z - .012), (.075, y + .018, z + .012), 'wood', .92)
    pipe(m, [(0, bar, -.482), (0, bar, 0), (0, bar, .482)], .0095, 'wood2', m.pick(7, 12, 18), ends=True)
    for k, (z, strain) in enumerate(((-.375, 'whitewidow'), (-.255, 'amnesiahaze'), (.255, 'northernlights'), (.375, 'gorillaglue'))):
        pipe(m, [(.002, bar - .062, z), (.011, bar - .030, z + .003), (.0105, bar + .005, z), (0, bar + .0125, z), (-.0105, bar + .005, z), (-.010, bar - .030, z - .003), (0, bar - .062, z)], .0016, 'twine', m.pick(3, 4, 6)); branch(m, 0, bar - .037, z, (.275, .295, .27, .285)[k], strain, k * 1.7)
    for i, z in enumerate((-.375, -.255, .255, .375)): jar(m, 0, y, z, 1.0, i)
    for half in (0, math.pi):
        with m.at(0, y, 0, yaw=half):
            box(m, (-.465, .0005, -.115), (-.300, .003, .115), 'rubber', (.45, .85, .55), b=.001)                                                          # rolling mat
            with m.at(-.295, 0, .300):                          # flowers to trim, on his left
                lx, lz, h_ = .125, .125, .020; box(m, (-lx, .001, -lz), (lx, .004, lz), 'steel', b=.001); rim = [(-lx, -lz), (lx, -lz), (lx, lz), (-lx, lz), (-lx, -lz)]; pipe(m, [(a, .010, b) for a, b in rim], .0045, 'steel', m.pick(4, 6, 8)); blob(m, .085, .008, .085, 'trim')
                for i in range(m.pick(5, 8, 11)): a = i * 2.4 + .3; r = .030 * (i + .4) ** .5; nug(m, .012 + r * math.cos(a), .020, r * math.sin(a), m.r.uniform(.036, .048), STRAINS[(1, 4, 3)[i % 3]], m.r.uniform(0, 6.3), m.r.uniform(1.25, 1.75))
            with m.at(-.280, 0, -.320): lathe(m, [(1e-5, .012), (.066, .012), (.072, .018), (.075, .018), (.068, .0), (1e-5, .0)][::-1], 'steel', m.pick(12, 24, 40))            # dish for finished joints, its floor 12 mm up so that the fingers clear the bench
    crate(m, .20, -.215, .185, .195, .150, low); heap(m, .030, .370, -.395, -.035, low + .118, .035, 'trim', m.pick(5, 9, 17)); leaf = leaf_of('gorillaglue')
    for i in range(m.pick(5, 18, 44)): n = m.r.uniform(.04, .08); hempreal.fan(m, (.20 + m.r.uniform(n - .165, .165 - n), low + .148 + .012 * m.r.rand(), -.215 + m.r.uniform(n - .175, .175 - n)), (math.cos(i * 2.1), .25, math.sin(i * 2.1)), UP, n, leaf * m.r.uniform(.75, 1), 5, .08, .2)
    for i, (x, z) in enumerate(((-.28, .10), (-.14, .13), (-.29, .26), (-.28, -.20), (-.14, -.24))): jar(m, x, low, z, 1.45, (3, 0, 2, 4, 1)[i], 'brass' if i % 2 else 'steel')
    with m.at(.12, low, .26): sack(m, .15, .185)
    return m


def sack(m, r, h):
    """Open burlap sack with a rolled rim, full of trim."""
    lathe(m, [(1e-5, .002), (r * .80, .0), (r * .98, .020), (r * 1.04, h * .35), (r * .99, h * .75), (r * .96, h * .92), (r * 1.03, h * .96), (r * 1.04, h * 1.02), (r * .98, h * 1.05), (r * .90, h * 1.02), (r * .88, h * .85)], 'burlap', m.pick(16, 24, 40), fold=8, wobble=.05)
    with m.at(0, h * .84, 0): blob(m, r * .90, .045, r * .90, 'trim', wobble=0)


def cabinet(fine):
    m = Station(fine, 57)
    for x in (-.38, .38):
        for z in (-.44, .44):
            box(m, (x - .020, -.475, z - .020), (x + .020, .985, z + .020), 'black', b=.005)
            with m.at(x, -.5, z): lathe(m, [(1e-5, 0), (.018, 0), (.020, .003), (.017, .018), (.009, .020), (.009, .028)], 'rubber', m.pick(6, 12, 20))
    for sg in (-1, 1):                                          # ends: sheet steel outside, hammered foil inside
        box(m, (-.36, -.470, sg * .447), (.36, .980, sg * .455), 'black', b=.002); box(m, (-.36, -.455, sg * .437), (.36, .868, sg * .446), 'mylar', b=.001)
        for k in range(6): box(m, (-.17, -.38 + .030 * k, sg * .455), (.17, -.362 + .030 * k, sg * .4635), 'black', .8, b=.003)
        for y in (-.42, .20, .90):
            for x in (-.33, .33): screw(m, x, y, sg * .455, .006, pitch=sg * math.pi / 2)
        box(m, (sg * .365, -.475, -.42), (sg * .395, -.425, .42), 'black', b=.004); box(m, (sg * .365, .868, -.42), (sg * .395, .985, .42), 'black', b=.004)          # sill and header
        for z in (-.419, .419): box(m, (sg * .372, -.425, z), (sg * .388, .868, z - math.copysign(.006, z)), 'rubber', b=.002)                                   # door seal
        for y in (-.30, .22, .74):
            with m.at(sg * .400, y, .432): lathe(m, [(1e-5, -.030), (.0075, -.030), (.0075, .030), (1e-5, .030)], 'steel', m.pick(6, 10, 16))
        plate(m, sg * .3956, .928, 0, .34, .085, 'panel', sg); box(m, (sg * .395, .900, -sg * .25 - .055), (sg * .4005, .956, -sg * .25 + .055), 'dark', b=.002); plate(m, sg * .4009, .928, -sg * .25, .096, .046, 'climate', sg)
        for k, mat in enumerate(('green', 'red', 'rubber')):
            with m.at(sg * .395, .928, sg * (.215 + .045 * k), roll=-sg * math.pi / 2): lathe(m, [(.013, 0), (.013, .004), (.010, .005), (.009, .014), (.007, .016), (1e-5, .016)], mat, m.pick(7, 12, 20))
    box(m, (-.365, -.475, -.44), (.365, -.455, .44), 'black', b=.002); box(m, (-.365, .860, -.437), (.365, .868, .437), 'mylar', b=.001); box(m, (-.385, .978, -.445), (.385, .990, .445), 'black', b=.004)
    box(m, (-.33, -.4545, -.38), (.33, -.449, .38), 'rubber', b=.001)                                                                                        # drip tray
    for sg in (-1, 1): box(m, (sg * .33, -.4545, -.38), (sg * .322, -.425, .38), 'rubber', b=.002); box(m, (-.33, -.4545, sg * .38), (.33, -.425, sg * .372), 'rubber', b=.002)
    lamp(m); duct(m); clipfan(m, -.215, .30, .345, 2.70)
    with m.at(0, -.449, 0): pot(m, .175, .250)
    start = len(m.p); look = dict(hempreal.looks()['gorillaglue'], tall=.84, leaf=.17, bud=.036, pairs=m.pick(9, 7, 7))
    with m.at(0, .5 - .449 + .222, 0): q, _, uv, c, t = hempreal.plant(look, 4).arrays(); m.add(q, uv, c, t)
    side = np.array((.355, 9, .405))
    for i in range(start, len(m.p)): q = m.p[i]; far = np.abs(q) > side * .75; m.p[i] = np.where(far, np.sign(q) * side * (.75 + .25 * np.tanh((np.abs(q) / side - .75) / .25)), q)      # leaves bend along the walls
    if fine:                                                     # lamp cable and a power strip on one end
        box(m, (.10, .52, -.436), (.30, .555, -.405), 'white', b=.004); pipe(m, np.concatenate([arc((.12, .800, -.20), (.20, .74, -.415), -.05, 9), [(.20, .66, -.428), (.20, .556, -.420)]]), .0035, 'rubber', ends=True)
        for k in range(3): box(m, (.12 + .06 * k, .526, -.405), (.15 + .06 * k, .549, -.399 + .012 * (k == 1)), 'dark', b=.002)
    return m


def lamp(m):
    """Four LED bars with cooling fins under a reflecting hood, hung on steel ropes."""
    for sg in (-1, 1):
        hood = [[(sg * .315, .742, -.350), (sg * .315, .742, .350)], [(sg * .200, .800, -.330), (sg * .200, .800, .330)]]; inner = np.array(hood) - (0, .003, 0)
        cloth(m, np.array(hood) if sg < 0 else np.array(hood)[:, ::-1], 'black'); cloth(m, inner[::-1] if sg < 0 else inner[::-1, ::-1], 'mylar'); pipe(m, hood[0], .004, 'steel', ends=True)
        end = np.array([[(-.315, .742, sg * .350), (.315, .742, sg * .350)], [(-.200, .800, sg * .330), (.200, .800, sg * .330)]]); cloth(m, end if sg > 0 else end[:, ::-1], 'black'); cloth(m, (end[::-1] if sg > 0 else end[::-1, ::-1]) - (0, .003, 0), 'mylar')
        for z in (-.26, .26): pipe(m, [(sg * .17, .800, z), (sg * .15, .862, z)], .0018, 'steel', ends=True)
        box(m, (-.26, .752, sg * .24 - .012), (.26, .762, sg * .24 + .012), 'steel', b=.002)
    box(m, (-.200, .796, -.330), (.200, .803, .330), 'black', b=.002); box(m, (-.07, .803, -.14), (.07, .838, .14), 'steel', b=.004)
    for x in (-.225, -.075, .075, .225):
        box(m, (x - .024, .728, -.325), (x + .024, .752, .325), 'steel', 1.1, b=.002)
        if m.fine == 2:
            for sg in (-1, 1):
                for y in (.733, .740, .747): box(m, (x + sg * .024, y - .001, -.323), (x + sg * .030, y + .001, .323), 'steel', 1.1, b=.0006)
        a = np.linspace(0, math.pi, m.pick(4, 7, 11)); n = 3; Z = np.linspace(-.318, .318, n); pts = np.array([[(x - .021 * math.cos(t), .728 - .021 * math.sin(t), z) for z in Z] for t in a]); patch(m, pts[::-1], 'led')
        for sg in (-1, 1): box(m, (x - .024, .705, sg * .318), (x + .024, .752, sg * .327), 'dark', b=.002)


def duct(m):
    """Extraction on the roof: inline fan and a ribbed foil elbow that goes back into the cabinet."""
    n = m.pick(14, 60, 120); t = np.linspace(0, 1, n); a = np.clip(t * 1.5, 0, 1) * math.pi / 2; path = np.stack([np.zeros(n), .990 + .095 * np.sin(a), .245 - .095 * (1 - np.cos(a)) - np.clip(t - .667, 0, 1) * .24], -1)
    pipe(m, path, .056 + (.0035 * np.sin(t * (24 if m.fine else 6) * 2 * math.pi)), 'foil', m.pick(10, 18, 30))
    with m.at(0, .988, .245): lathe(m, [(.080, 0), (.080, .004), (.0625, .006), (.0610, .016), (.057, .017)], 'steel')
    with m.at(0, 1.085, .080, pitch=-math.pi / 2):
        lathe(m, [(.054, -.012), (.060, -.010), (.061, .010), (.079, .034), (.081, .040), (.081, .118), (.079, .124), (.061, .148), (.060, .172), (.055, .172), (.055, .125), (1e-5, .125)], 'black')
        for y in (-.004, .160): lathe(m, [(.0625, y - .005), (.0645, y - .004), (.0645, y + .004), (.0625, y + .005)], 'steel')
        for k in range(m.pick(4, 7, 7)): a = k * 2 * math.pi / m.pick(4, 7, 7); c, s_ = math.cos(a), math.sin(a); c2, s2 = math.cos(a + .55), math.sin(a + .55); patch(m, [[(.012 * c, .150, .012 * s_), (.052 * c, .152, .052 * s_)], [(.012 * c2, .138, .012 * s2), (.052 * c2, .134, .052 * s2)]], 'dark', both=True)
        lathe(m, [(.014, .130), (.014, .156), (.010, .160), (1e-5, .160)], 'dark', m.pick(6, 12, 20))
    for z in (.030, -.055): box(m, (-.052, .989, z - .012), (.052, .996, z + .012), 'steel', b=.002); [box(m, (sg * .040 - .003, .990, z - .010), (sg * .040 + .003, 1.034, z + .010), 'steel', b=.001) for sg in (-1, 1)]
    pipe(m, arc((.070, 1.10, -.02), (.20, .992, .10), -.02, 9), .0035, 'rubber', ends=True)


def clipfan(m, x, y, z, yaw):
    """Small fan clamped to the wall, blowing over the plant."""
    r = .082
    pipe(m, [(x, y - .005, z), (x - .02, y - .02, z + .055), (x - .02, y - .02, z + .092)], .008, 'dark', ends=True)
    with m.at(x, y, z, yaw=yaw, pitch=math.pi / 2):              # y runs along the air stream
        lathe(m, [(1e-5, -.060), (.020, -.058), (.026, -.050), (.027, -.012), (.022, -.006), (1e-5, -.006)], 'dark', m.pick(8, 14, 24)); lathe(m, [(1e-5, -.004), (.016, -.004), (.017, .012), (.012, .018), (1e-5, .019)], 'white', m.pick(8, 14, 24))
        for k in range(5):
            a = k * 2 * math.pi / 5; f = np.linspace(0, 1, m.pick(2, 5, 9)); rows = []
            for e in np.linspace(0, 1, m.pick(2, 4, 7)): rad = .014 + (r - .022) * f; b = a + (e - .5) * (.55 + .55 * np.sin(f * 2.6)) + .35 * f; rows.append(np.stack([rad * np.cos(b), .012 - .020 * e + 0 * f, rad * np.sin(b)], -1))
            patch(m, rows, 'white', .9, True, np.broadcast_to(spot('white', .5, .5), (len(rows), len(f), 2)))
        c = np.linspace(0, 2 * math.pi, m.pick(9, 20, 36)); dome = lambda q, sg: sg * .034 * math.sqrt(max(0, 1 - q * q * .82))
        for q, w in ((1.0, .0028), (.72, .0011), (.44, .0011)) if m.fine else ((1.0, .004),):
            for sg in (-1, 1): pipe(m, np.stack([r * q * np.cos(c), np.full(len(c), dome(q, sg) - .006), r * q * np.sin(c)], -1), w, 'dark', m.pick(3, 4, 6))
        for k in range(m.pick(0, 14, 28)):
            b = k * 2 * math.pi / m.pick(1, 14, 28)
            for sg in (-1, 1): pipe(m, [(r * q * math.cos(b), dome(q, sg) - .006, r * q * math.sin(b)) for q in (.22, .5, .8, 1.0)], .0010, 'dark', 4)
        with m.at(0, .026, 0): lathe(m, [(.019, -.002), (.019, .002), (1e-5, .003)], 'dark', m.pick(6, 12, 20))


def pot(m, r, h):
    """Fabric pot with a sewn rim, two strap handles, soil and a drip ring."""
    lathe(m, [(1e-5, .002), (r * .90, .0), (r * .97, .010), (r * 1.01, h * .30), (r * 1.02, h * .65), (r * .99, h * .90), (r * 1.015, h * .915), (r * 1.02, h * .985), (r * .995, h), (r * .965, h * .99), (r * .955, h * .86)], 'fabric', m.pick(16, 32, 64), wobble=.018)
    for a in (.4, .4 + math.pi):                                 # handles
        b = np.linspace(-.30, .30, m.pick(5, 9, 17)); up = np.sqrt(np.clip(1 - (b / .30) ** 2, 0, 1)); out = r * 1.03
        patch(m, [[((out + .012 * u) * math.cos(a + t), h * .80 + .062 * u + d, (out + .012 * u) * math.sin(a + t)) for t, u in zip(b, up)] for d in (.022, 0)], 'fabric', .85, True)
        if m.fine: [box(m, (out * math.cos(a + t) - .012, h * .62, out * math.sin(a + t) - .012), (out * math.cos(a + t) + .012, h * .86, out * math.sin(a + t) + .012), 'fabric', .8, b=.006) for t in (-.29, .29)]
    n = m.pick(12, 28, 56); rings = m.pick(3, 7, 14); a = np.linspace(0, 2 * math.pi, n + 1); q = np.linspace(r * .965, .0005, rings); bump = m.r.uniform(-1, 1, (rings, n + 1)) * .004; bump[:, -1] = bump[:, 0]; bump[-1] = 0; X, Z = np.outer(q, np.cos(a)), np.outer(q, np.sin(a))
    patch(m, np.stack([X, h * .885 + .012 * (1 - (q / r) ** 2)[:, None] + bump, Z], -1), 'soil', uv=skin(m, 'soil', X, Z))
    for _ in range(m.pick(0, 45, 130)):                          # perlite and clay
        b, d, s_ = m.r.uniform(0, 6.3), r * .93 * m.r.rand() ** .5, m.r.uniform(.0025, .0065); white = m.r.rand() < .55
        with m.at(d * math.cos(b), h * .885 + .012 * (1 - (d / r) ** 2), d * math.sin(b), yaw=b): blob(m, s_, s_ * .9, s_ * m.r.uniform(.7, 1), 'white' if white else 'clay', 1.0 if white else (.85, .80, .75))
    c = np.linspace(0, 2 * math.pi, m.pick(11, 24, 48)); pipe(m, np.stack([r * .58 * np.cos(c), h * .885 + .015 + 0 * c, r * .58 * np.sin(c)], -1), .0045, 'rubber', m.pick(4, 6, 10))
    hose = [(r * .58, h * .885 + .015, 0), (r * .85, h * 1.04, -.02), (r * 1.10, h * 1.0, -.05), (r * 1.12, h * .4, -.09), (r * 1.10, .012, -.14), (r * .9, .030, -.34), (r * .8, .052, -.445)]
    pipe(m, smooth(hose) if m.fine else hose, .0045, 'rubber', m.pick(4, 6, 10), ends=True)


# ---------------------------------------------------------------- the sheet
def font(name, size): return ImageFont.truetype(f'C:/Windows/Fonts/{name}.ttf', size)


def blur(a, r): return np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype('u1')).filter(ImageFilter.GaussianBlur(r)), float) / 255


def scratches(r, w, h, n, long, flat=None):
    k = 2; im = Image.new('L', (w * k, h * k), 0); d = ImageDraw.Draw(im)
    for _ in range(n): x, y, a, s_ = r.uniform(0, w * k), r.uniform(0, h * k), r.uniform(0, 6.3) if flat is None else r.normal(0, flat), r.exponential(long) * k; d.line([(x, y), (x + math.cos(a) * s_, y + math.sin(a) * s_)], fill=int(r.uniform(60, 255)), width=1)
    return np.asarray(im.resize((w, h), Image.LANCZOS), float) / 255


def lerp(a, b, t): t = np.clip(t, 0, 1); t = t[..., None] if np.ndim(t) == 2 else t; return np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * t


def wood(r, w, h):
    """Oak board: cathedral grain bent around knots, open pores, scratches, dirt and a pale worn middle."""
    y, x = np.mgrid[0:h, 0:w].astype(float); y, x = y / h, x / h; f = (y - r.uniform(.3, .7) + .34 * (fractal(r, (w, h), (3, 1), 3) - .5)) * 1.0; f = np.sqrt(f * f + (.05 + .10 * noise1(r, w, 3)) ** 2) * r.uniform(9, 13); knot = np.zeros((h, w))
    for _ in range(r.randint(1, 3)):
        kx, ky, s_ = r.uniform(.3, w / h - .3), r.uniform(.2, .8), r.uniform(.035, .06); d = np.hypot((x - kx) / 1.9, y - ky) / s_; f = f + 3.2 * np.exp(-(d / 2.6) ** 2); knot = np.maximum(knot, np.exp(-(d / .95) ** 4))
    f = f + .7 * fractal(r, (w, h), (10, 4), 3); saw = f % 1; ring = saw ** 2.2 * np.clip((1 - saw) / .10, 0, 1); fibre = fractal(r, (w, h), (14, h // 3), 2); fine = fractal(r, (w, h), (90, h // 2), 2)
    pore = blur((fractal(r, (w, h), (110, h), 1) > .78) * (.25 + ring), .45); tone = np.array((1, r.uniform(.96, 1.03), r.uniform(.92, 1.08))) * r.uniform(.90, 1.10); age = fractal(r, (w, h), (5, 2)); c = lerp((.56, .40, .245), (.40, .260, .145), ring * .55 + .55 * (fibre - .35)) * tone; c = c * (.74 + .30 * fine + .24 * age)[..., None]
    c = lerp(c, (.17, .095, .05), np.clip(knot * .80 + .42 * pore, 0, .9)); dirt = np.clip(fractal(r, (w, h), (7, 3)) - .56, 0, 1) * 2.0; c = lerp(c, (.20, .145, .095), dirt * .60); c = lerp(c, (.60, .50, .38), np.clip(fractal(r, (w, h), (4, 3)) - .55, 0, 1) * 1.6); cut = scratches(r, w, h, 60, 26, .5); c = lerp(c, (.62, .47, .31), cut * .45); edge = np.clip(1 - np.minimum(y, 1 - y) / .05, 0, 1); c = lerp(c, (.60, .44, .28), edge * .30 * age)
    return c, .60 - .20 * ring - .26 * pore - .22 * cut - .15 * knot + .10 * fibre, .24 + .10 * (1 - ring) - .10 * dirt - .10 * pore, .05, 1.3


def noise1(r, w, cells): return np.interp(np.linspace(0, cells, w), np.arange(cells + 1), r.rand(cells + 1))[None]


def metal(r, w, h):
    streak = fractal(r, (w, h), (9, h), 1); big = fractal(r, (w, h), (5, 3)); cut = scratches(r, w, h, 40, 26); smear = np.clip(big - .55, 0, 1) * 2; c = np.array((.56, .57, .58)) * (.90 + .11 * streak + .07 * big)[..., None]; c = lerp(c, (.74, .75, .76), cut * .30); c = lerp(c, (.36, .33, .29), smear * .22)
    return c, .5 + .10 * streak - .16 * cut, .72 - .18 * smear - .08 * streak, .62, .6


def coat(r, w, h):
    """Dark powder coat: fine orange peel, dust, bright scratches."""
    peel = fractal(r, (w, h), (w // 7, h // 7), 2); big = fractal(r, (w, h), (6, 4)); cut = scratches(r, w, h, 34, 22); c = np.array((.060, .064, .070)) * (.80 + .35 * big + .12 * peel)[..., None]; c = lerp(c, (.30, .29, .27), np.clip(big - .60, 0, 1) * .55); c = lerp(c, (.36, .37, .38), cut * .55)
    return c, .5 + .28 * peel - .3 * cut, .46 - .14 * np.clip(big - .5, 0, 1) * 2 + .05 * peel, .16, .3


def foil(r, w, h):
    """Duct foil: flat facets that meet in sharp creases."""
    y, x = np.mgrid[0:h, 0:w]; q = r.rand(700, 2) * (w, h); tilt = r.uniform(-1, 1, (700, 2)); best, second, high = np.full((h, w), 1e9), np.full((h, w), 1e9), np.zeros((h, w))
    for (a, b), (s_, t) in zip(q, tilt): d = np.hypot(x - a, y - b); closer = d < best; second = np.where(closer, best, np.minimum(second, d)); high = np.where(closer, (x - a) * s_ + (y - b) * t, high); best = np.where(closer, d, best)
    crease = np.clip(1 - (second - best) / 3, 0, 1); c = np.array((.58, .60, .62)) * (.86 + .20 * fractal(r, (w, h), (9, 7)) - .10 * crease)[..., None]; return c, blur(.5 + high / (w * .16), 1.1), .80 - .12 * crease, .62, 3.4


def embossed(r, w, h):
    """Reflecting film pressed into small diamonds, a little buckled."""
    y, x = np.mgrid[0:h, 0:w] / 7.0; d = np.abs(np.sin((x + y) * math.pi / 2)) * np.abs(np.sin((x - y) * math.pi / 2)); buckle = fractal(r, (w, h), (6, 5), 2); cut = scratches(r, w, h, 26, 30); c = np.array((.64, .66, .68)) * (.84 + .12 * d + .10 * buckle)[..., None]
    return lerp(c, (.80, .81, .82), cut * .4), .25 + .22 * d + .95 * buckle - .1 * cut, .78 - .10 * cut, .62, 2.6


def felt(r, w, h):
    fuzz, big, hair = fractal(r, (w, h), (w // 3, h // 3), 2), fractal(r, (w, h), (7, 4)), scratches(r, w, h, 2600, 9); c = np.array((.075, .078, .085)) * (.55 + .75 * fuzz + .35 * big)[..., None]; c = lerp(c, (.27, .27, .28), hair * .42); c = lerp(c, (.20, .15, .10), np.clip(big - .58, 0, 1) * 1.1); return c, .3 + .4 * fuzz + .35 * hair, .08 + .04 * fuzz, .03, .9


def woven(r, w, h, cell, base, dark):
    y, x = np.mgrid[0:h, 0:w].astype(float); y += 3 * fractal(r, (w, h), (6, 3)); x += 3 * fractal(r, (w, h), (6, 3)); u, v = x / cell, y / cell; over = (np.floor(u) + np.floor(v)) % 2; a, b = np.abs(np.sin(math.pi * u)), np.abs(np.sin(math.pi * v)); high = np.where(over > 0, b ** .5 * (.55 + .45 * a), a ** .5 * (.55 + .45 * b)); var = fractal(r, (w, h), (40, 30), 2)
    return lerp(dark, np.asarray(base), high * .85 + .3 * (var - .4)), high * .9, .10 + .05 * high, .03, 2.6


def earth(r, w, h):
    """Potting soil: crumbs of many sizes, bark, white perlite."""
    c = np.array((.085, .055, .035)) * (.6 + .9 * fractal(r, (w, h), (40, 30)))[..., None]; high = .25 + .25 * fractal(r, (w, h), (60, 45), 3); im = Image.fromarray((np.clip(c, 0, 1) * 255).astype('u1')); hi = Image.fromarray((high * 255).astype('u1')); d, e = ImageDraw.Draw(im), ImageDraw.Draw(hi)
    for k in range(2600):
        x, y, s_ = r.uniform(0, w), r.uniform(0, h), 1.2 + r.exponential(1.9); kind = r.rand(); n = r.randint(5, 8); a = np.sort(r.uniform(0, 6.28, n)); q = [(x + s_ * r.uniform(.7, 1.2) * math.cos(t) * (2.0 if kind < .12 else 1), y + s_ * r.uniform(.7, 1.2) * math.sin(t)) for t in a]
        col = (.80, .79, .74) if kind > .955 else (.24, .145, .08) if kind < .12 else np.array((.115, .075, .048)) * r.uniform(.5, 1.6); d.polygon(q, fill=tuple(int(255 * min(1, v)) for v in col)); e.polygon(q, fill=int(110 + r.uniform(0, 120)))
    return np.asarray(im, float) / 255, blur(np.asarray(hi, float) / 255, .7), .10, .03, 3.2


def paper(r, w, h, base, fleck):
    f = fractal(r, (w, h), (w // 5, h // 5), 3); hair = scratches(r, w, h, 420, 7); c = np.asarray(base) * (.93 + .10 * f + .06 * fractal(r, (w, h), (5, 3)))[..., None]; return lerp(c, fleck, hair * .35), .5 + .25 * f, .22, .04, .7


def swatch(r, w, h, base, gloss, spec):
    big = fractal(r, (w, h), (5, 5)); cut = scratches(r, w, h, 14, 16); return lerp(np.asarray(base) * (.86 + .25 * big)[..., None], np.clip(np.asarray(base) * 1.7 + .06, 0, 1), cut * .4), .5 + .06 * big - .2 * cut, gloss - .12 * big, spec, .8


def litter(r, w, h, kind):
    """Flowers against glass or loose trim, seen straight on: real parts of hempreal.py laid on the sheet with their own colours."""
    per = METRE['trim'] if kind == 'trim' else 1900.0; lx, ly = w / per, h / per

    def lay(fine):
        m = Station(fine, 5 + (kind == 'jar')); r = m.r
        if kind == 'jar':
            for i in range(130): nug(m, lx * (i + r.rand()) / 130, ly * (.05 + .22 * (i * 7 % 5) + r.uniform(-.09, .09)), r.uniform(-.02, 0), r.uniform(.034, .050), STRAINS[r.randint(5)], r.uniform(0, 6.3), r.uniform(0, 3.1), hairs=.22)
        else:
            for i in range(1500): a = r.uniform(0, 6.3); hempreal.fan(m, (r.uniform(-.02, lx + .02), r.uniform(-.02, ly + .02), r.uniform(-.006, 0)), (math.cos(a), math.sin(a), .1), (.1, .1, 1), r.uniform(.009, .026), np.array((1.0, r.uniform(.80, 1), .75)) * r.uniform(.65, 1), 5 if i % 3 else 3, .12, 0)
        return m
    m = build(lay, 2, 1.0)
    p, n, uv, c, t = m.arrays(); base = hempsheet()[0]; area = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])[:, 2] * per ** 2 / 2; area = area if kind == 'jar' else np.abs(area)      # in pixels, from the front
    t = np.repeat(t, np.where(area > 0, np.ceil(area * 2.5) + 2, 0).astype(int), 0); a, b = r.rand(2, len(t), 1); flip = a + b > 1; a, b = np.where(flip, 1 - a, a)[..., None], np.where(flip, 1 - b, b)[..., None]
    mix = lambda v: (v[t[:, 0], None] * (1 - a - b) + v[t[:, 1], None] * a + v[t[:, 2], None] * b).reshape(-1, v.shape[1]); q, u, tone = mix(p), (mix(uv) - (0, .5)) * 2, mix(c); X, Y = (q[:, 0] * per).astype(int), ((ly - q[:, 1]) * per).astype(int); ok = (X >= 0) & (X < w) & (Y >= 0) & (Y < h); q, u, tone, X, Y = q[ok], u[ok], tone[ok], X[ok], Y[ok]
    order = np.argsort(q[:, 2]); X, Y = X[order], Y[order]; S = base.shape[0]; col = base[np.clip(((1 - u[order, 1]) * S).astype(int), 0, S - 1), np.clip((u[order, 0] * S).astype(int), 0, S - 1)] * tone[order]
    out, deep = np.zeros((h, w, 3)) + (.075, .090, .035), np.full((h, w), -.03); out[Y, X] = col; deep[Y, X] = q[order, 2]; low, high = np.percentile(deep, (4, 99)); deep = np.clip((deep - low) / (high - low), 0, 1); return out, deep


def jarwall(r, w, h):
    """The dark gaps between the flowers are depth, not shadow: no light reaches the middle of a full jar."""
    c, deep = litter(r, w, h, 'jar'); c = c * (.45 + .90 * deep ** .8)[..., None]; y = np.linspace(0, 1, h)[:, None]; head = np.clip((.17 + .05 * noise1(r, w, 40) - y) / .03, 0, 1); c = lerp(c, (.35, .39, .365), head * .85); c = lerp(c, (.44, .49, .46), .07 + .25 * np.clip((y - .975) / .02, 0, 1) * np.ones((1, w))); return c, np.full((h, w), .5), .95, .12, .2


def trimmings(r, w, h): c, deep = litter(r, w, h, 'trim'); return c * (.75 + .25 * deep)[..., None], deep, .14, .04, 2.6


def picture(w, h, base):
    im = Image.new('RGB', (w * 4, h * 4), base); return im, ImageDraw.Draw(im), lambda x, y, s_, f, size, col, anchor='mm': ImageDraw.Draw(im).text((x * 4, y * 4), s_, font=font(f, size * 4), fill=col, anchor=anchor)


def printed(r, im, w, h, gloss=.25, spec=.04):
    c = np.asarray(im.resize((w, h), Image.LANCZOS), float) / 255; c = c * (.92 + .12 * fractal(r, (w, h), (9, 7)))[..., None]; return c, np.full((h, w), .5) + .05 * fractal(r, (w, h), (w // 4, h // 4), 2), gloss, spec, .5


def label(r, w, h, i):
    """Jar label: strain, strength, harvest date by hand."""
    from era import STRAINS as TABLE
    s = TABLE[STRAINS[i]]; band = ((92, 66, 128), (72, 116, 132), (188, 132, 40), (196, 92, 28), (52, 98, 50))[i]; im, d, text = picture(w, h, (226, 217, 196)); d.rectangle((0, 0, w * 4, 40 * 4), fill=band); d.rectangle((5 * 4, 5 * 4, (w - 5) * 4, (h - 5) * 4), outline=(60, 52, 44), width=4)
    size = 27
    while font('georgiab', size).getlength(s[0]) > w - 24: size -= 1
    text(w / 2, 22, s[0], 'georgiab', size, (246, 240, 226)); text(w / 2, 62, f'THC {s[1]} %   CBD {s[2]} %', 'arialbd', 17, (44, 38, 34)); d.line((18 * 4, 80 * 4, (w - 18) * 4, 80 * 4), fill=(120, 108, 92), width=3)
    text(w / 2, 99, ('dried 12/9', 'cured 3 weeks', 'dried 2/10', 'cured 5 weeks', 'dried 21/9')[i], 'segoepr', 19, (34, 48, 110)); text(w / 2, 126, 'HEMP WORKSHOP  No. %d' % (i + 1), 'arial', 11, (90, 80, 70)); return printed(r, im, w, h)


def screen(r, w, h, lines, col, back=(9, 11, 12)):
    """Lit figures on a display; its glow comes from the sheet of light."""
    im, d, text = picture(w, h, back); [text(x * w, y * h, s_, f, size, col, a) for x, y, s_, f, size, a in lines]; c, hi, _, _, k = printed(r, im, w, h); lit = np.clip((c.max(-1) - .16) * 1.4, 0, 1) if max(back) < 60 else np.zeros((h, w)); return c, hi, .86, .06, 0, lit


def gauge(r, w, h):
    im, d, text = picture(w, h, (232, 230, 222)); o = w * 2; [d.line([(o + math.cos(a) * o * k, o + math.sin(a) * o * k), (o + math.cos(a) * o * .93, o + math.sin(a) * o * .93)], fill=(24, 24, 24), width=10 if big else 4) for a, big, k in ((math.radians(135 + 6.75 * j), j % 5 == 0, .74 if j % 5 == 0 else .83) for j in range(41))]
    d.arc((o * .10, o * .10, o * 1.90, o * 1.90), 345, 405, fill=(190, 30, 24), width=14); [text(w / 2 + math.cos(math.radians(135 + 67.5 * j)) * w * .29, h / 2 + math.sin(math.radians(135 + 67.5 * j)) * w * .29, str(j * 5), 'arialbd', 14, (24, 24, 24)) for j in range(5)]; text(w / 2, h * .72, 'tonnes', 'arial', 11, (40, 40, 40)); a = math.radians(135 + 178)
    d.line([(o - math.cos(a) * o * .18, o - math.sin(a) * o * .18), (o + math.cos(a) * o * .76, o + math.sin(a) * o * .76)], fill=(176, 26, 20), width=14); d.ellipse((o - 26, o - 26, o + 26, o + 26), fill=(30, 30, 30)); return printed(r, im, w, h, .85, .08)


def led(r, w, h):
    """Warm light bar: rows of diodes behind a clear cover. Returns its light too."""
    y, x = np.mgrid[0:h, 0:w].astype(float); cell = 16.0; u, v = (x % cell) / cell - .5, (y % cell) / cell - .5; dot = np.clip(1.25 - np.hypot(u, v) / .24, 0, 1); kind = (np.floor(x / cell) + 3 * np.floor(y / cell)) % 7 == 0
    c = lerp((.93, .80, .56), (1.0, .93, .74), dot); c = lerp(c, (1.0, .50, .34), dot * kind * .75); return c, .5 + .2 * dot, .80, .06, .5, .55 + .45 * dot


def glass(r, w, h): return np.array((.31, .355, .335)) * (.9 + .2 * fractal(r, (w, h), (4, 4)))[..., None], np.full((h, w), .5), .95, .12, 0


def paint():
    """Every region as colour, height, gloss, metal, relief and, for lit ones, light."""
    white = (226, 230, 224); dim = (120, 128, 124)
    out = {**{f'wood{i}': wood for i in range(4)}, 'steel': metal, 'black': coat, 'mylar': embossed, 'foil': foil, 'fabric': felt, 'soil': earth, 'jar': jarwall, 'trim': trimmings,
           **{f'label{i}': functools.partial(label, i=i) for i in range(5)}, 'paper': lambda r, w, h: paper(r, w, h, (.80, .75, .64), (.55, .45, .32)), 'led': led, 'glass': glass, 'gauge': gauge, 'climate': lambda r, w, h: screen(r, w, h, [(.06, .30, '24.5°C', 'consolab', 48, 'lm'), (.06, .74, '55 %', 'consolab', 44, 'lm'), (.95, .74, '18 / 6 h', 'consolab', 20, 'rm')], (120, 226, 255)),
           'plate': lambda r, w, h: screen(r, w, h, [(.5, .34, 'AMBRY', 'georgiab', 46, 'mm'), (.5, .66, 'ROSIN  ·  HEMP  ·  OIL', 'arialbd', 16, 'mm'), (.5, .85, 'Nr. 0117', 'arial', 12, 'mm')], (34, 34, 30), (168, 170, 166)),
           'panel': lambda r, w, h: screen(r, w, h, [(.51, .44, 'GROW BOX', 'arialbd', 40, 'mm'), (.51, .78, 'light   air   water', 'arial', 19, 'mm')], (176, 180, 176), (17, 18, 20))[:5] + (np.zeros((h, w)),),
           'twine': lambda r, w, h: woven(r, w, h, 20, (.58, .46, .28), (.24, .17, .09)), 'burlap': lambda r, w, h: woven(r, w, h, 4, (.50, .385, .235), (.27, .19, .11))}
    for k, a in dict(rubber=((.032, .033, .035), .30, .05), red=((.50, .040, .030), .62, .08), brass=((.62, .44, .17), .70, .60), clay=((.42, .22, .13), .18, .04), white=((.74, .74, .71), .50, .05), green=((.05, .30, .11), .62, .08), dark=((.055, .058, .062), .42, .06)).items(): out[k] = functools.partial(lambda r, w, h, a: swatch(r, w, h, *a), a=a)
    return out


@functools.lru_cache(1)
def hempsheet():
    """The sheet of hempreal.py at half size: colour, normal, (height, gloss, metal)."""
    return [np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).round().astype('u1')).resize((SHEET // 2, SHEET // 2), Image.LANCZOS), float) / 255 for a in hempreal.sheet()]


@functools.lru_cache(1)
def sheet():
    col, nrm, hss, glow = np.zeros((SHEET, SHEET, 3)), np.zeros((SHEET, SHEET, 3)) + (.5, .5, 1), np.zeros((SHEET, SHEET, 3)) + (.5, .3, .05), np.zeros((SHEET, SHEET)); half = SHEET // 2
    for whole, part in zip((col, nrm, hss), hempsheet()): whole[:half, :half] = part
    for i, (k, f) in enumerate(paint().items()):
        x, y, w, h = REGION[k]; c, high, gloss, metal_, relief, *light = f(np.random.RandomState(100 + i), w, h); s_ = np.s_[y:y + h, x:x + w]; high = np.broadcast_to(high, (h, w)); gy, gx = np.gradient(high); n = np.stack([-gx * relief, gy * relief, np.full((h, w), .5)], -1)
        col[s_], nrm[s_], hss[s_] = np.clip(c, 0, 1), n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5, np.stack([np.clip(high, 0, 1), np.clip(np.broadcast_to(gloss, (h, w)), 0, 1), np.full((h, w), metal_)], -1)
        if light: glow[s_] = light[0]
    return col, nrm, hss, np.stack([glow, np.ones_like(glow), np.ones_like(glow)], -1)      # red: light, green: the vertex colour counts, blue: unused, as in the game's own files


def pictures(): return [Image.fromarray((np.clip(a, 0, 1) * 255).round().astype('u1')) for a in sheet()]


def write(out, name, size=1024):
    """The sheet as a block material of the mod, for the plain models."""
    import os
    for kind, im in zip(('albedo', 'normal', 'heightSmoothnessSpecularity'), pictures()): os.makedirs(f'{out}/{kind}', exist_ok=True); im.resize((size, size), Image.LANCZOS).save(f'{out}/{kind}/{name}.png', optimize=True)


# ---------------------------------------------------------------- what comes out
def build(make, fine, detail):
    keep = hempreal.COARSE, hempreal.DETAIL; hempreal.COARSE, hempreal.DETAIL = fine < 2, detail
    try: return make(fine)
    finally: hempreal.COARSE, hempreal.DETAIL = keep


def coarse(make):
    """The finest plain model the game's importer still takes."""
    for detail in (3.2, 2.6, 2.1, 1.7, 1.35, 1.0, .8, .62, .48, .36):
        m = build(make, 0, detail)
        if sum(map(len, m.t)) <= LIMIT: return m
    raise ValueError(f'{make.__name__}: {sum(map(len, m.t))} triangles even at the lowest detail')


class Plain:
    """Model for the importer, with the interface of eramodels.Model that erabuild.py needs."""
    def __init__(s, make): s.p, _, s.u, s.c, s.t = coarse(make).arrays()

    def write(s, path): return hempreal.ply(path, s.p, s.u, s.c, s.t)


def hempworkshop(): return Plain(workshop)
def growbox(): return Plain(cabinet)


def icon(m, path, size=128):
    """Stockpile picture on black, turned so that the open side shows: soft normals, a key light, a rim light and a shine."""
    n = size * 4; paint_ = sheet()[0]; e = math.radians(20)
    q = m.p @ turn(.55 + math.radians(38)).T @ np.array(((1, 0, 0), (0, math.cos(e), -math.sin(e)), (0, math.sin(e), math.cos(e)))).T; c, u, tris = np.clip(m.c, 0, 1) ** (1 / 2.2), m.u, m.t
    N = np.cross(q[tris[:, 1]] - q[tris[:, 0]], q[tris[:, 2]] - q[tris[:, 0]]); size_ = np.linalg.norm(N, axis=1); ok = size_ > 1e-12; tris, N = tris[ok], N[ok] / size_[ok, None]
    where = {}; soft = np.zeros((len(tris), 3, 3)); keys = [[tuple(np.round(q[i], 4)) for i in t] for t in tris]
    for k, t in enumerate(keys):
        for v in t: where.setdefault(v, []).append(k)
    for k, t in enumerate(keys):
        for j, v in enumerate(t): near = N[where[v]]; soft[k, j] = near[near @ N[k] > .35].sum(0)
    lo, hi = q[:, :2].min(0), q[:, :2].max(0); xy = (q[:, :2] - (lo + hi) / 2) * (n * .94 / (hi - lo).max()); xy[:, 1] *= -1; xy += n / 2
    im, depth = np.zeros((n, n, 3)), np.full((n, n), -1e9); key = np.array((-.45, .70, .56)); key /= np.linalg.norm(key); half = key + (0, 0, 1); half = half / np.linalg.norm(half)
    for k, t in enumerate(tris):
        if N[k, 2] <= 0: continue
        A, B, C = xy[t]; x0, y0 = np.floor(np.min((A, B, C), 0)).astype(int).clip(0, n - 1); x1, y1 = np.ceil(np.max((A, B, C), 0)).astype(int).clip(0, n - 1); D = (B[1] - C[1]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[1] - C[1])
        if abs(D) < 1e-9: continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5); w0 = ((B[1] - C[1]) * (X - C[0]) + (C[0] - B[0]) * (Y - C[1])) / D; w1 = ((C[1] - A[1]) * (X - C[0]) + (A[0] - C[0]) * (Y - C[1])) / D; w = np.stack([w0, w1, 1 - w0 - w1], -1)
        Z = w @ q[t, 2]; part = depth[y0:y1 + 1, x0:x1 + 1]; hit = (w >= -1e-3).all(-1) & (Z > part)
        if not hit.any(): continue
        w = w[hit]; part[hit] = Z[hit]; normal = w @ soft[k]; normal /= np.linalg.norm(normal, axis=1, keepdims=True) + 1e-9; at = w @ u[t]; h, wide = paint_.shape[:2]
        paint = paint_[np.clip(((1 - at[:, 1]) * h).astype(int), 0, h - 1), (at[:, 0] % 1 * wide).astype(int) % wide]; lum = .30 + .86 * np.clip(normal @ key, 0, 1) + .30 * np.clip(1 - normal[:, 2], 0, 1) ** 2; shine = .30 * np.clip(normal @ half, 0, 1) ** 28
        im[y0:y1 + 1, x0:x1 + 1][hit] = (w @ c[t]) * paint * lum[:, None] + shine[:, None] * paint
    Image.fromarray(((im.clip(0, 1) ** (1 / 1.08)) * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS).save(path)


def save(out):
    """Everything the client add-on needs for both stations."""
    import gzip
    for name, im in zip(('albedo', 'normal', 'hss', 'glow'), pictures()): im.save(f'{out}/station_{name}.png')
    for key, make in (('hempworkshop', workshop), ('growbox', cabinet)):
        line = f'{key}:'
        for level, m in (('full', build(make, 2, 1.0)), ('mid', build(make, 1, 1.6)), ('low', coarse(make))):
            path = f'{out}/ambry{key}.{level}.mesh'; size = m.write(path)
            with open(path, 'rb') as f: raw = f.read()
            with gzip.open(path, 'wb', 6) as f: f.write(raw)
            line += f' {level} {size[1]}'
        print(line, 'triangles')


if __name__ == '__main__': save(sys.argv[1])
