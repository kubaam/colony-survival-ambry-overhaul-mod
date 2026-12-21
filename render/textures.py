"""Paints a seamless 256 px PBR texture set (albedo, normal, height/smoothness/specular) for the game's blocks.

Everything is generated at twice the size and averaged down. Average colours follow the game's own textures, so
tinted blocks, maps and player builds keep their palette.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

GAME = os.environ['CS_GAME'] + '/gamedata/textures/materials/blocks/'
N = 512
Y, X = np.mgrid[0:N, 0:N] / N


def blur(a, s):
    return gaussian_filter(a, s if np.isscalar(s) else s, mode='wrap')


def norm(a):
    return (a - a.min()) / (a.max() - a.min() + 1e-9)


def noise(seed, beta=2.0, sx=1.0, sy=1.0, low=1, high=400):
    """Tileable fractal noise with mean 0 and deviation 1. sx/sy above 1 stretch features along that axis."""
    rng = np.random.default_rng(seed)
    f = np.fft.fft2(rng.standard_normal((N, N)))
    fy, fx = np.meshgrid(np.fft.fftfreq(N) * N, np.fft.fftfreq(N) * N, indexing='ij')
    r = np.hypot(fx * sx, fy * sy)
    r[0, 0] = 1
    a = np.real(np.fft.ifft2(f * np.where((r >= low) & (r <= high), r ** (-beta / 2), 0)))
    return (a - a.mean()) / a.std()


def voronoi(seed, count, sx=1.0, sy=1.0, warp=0.0):
    """Tileable cells: nearest and second nearest distance plus cell number."""
    rng = np.random.default_rng(seed)
    p = rng.random((count, 2))
    tiles = np.concatenate([p + (i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]) * (sx, sy)
    q = np.stack([X + warp * noise(seed + 1, 2.5), Y + warp * noise(seed + 2, 2.5)], -1).reshape(-1, 2) * (sx, sy)
    d, i = cKDTree(tiles).query(q, 2)
    return d[:, 0].reshape(N, N), d[:, 1].reshape(N, N), (i[:, 0] % count).reshape(N, N)


def rand(ids, seed):
    return np.random.default_rng(seed).random(int(ids.max()) + 1)[ids]


def load(kind, name):
    return np.asarray(Image.open(f'{GAME}{kind}/{name}.png').convert('RGB').resize((N, N), Image.BICUBIC), float) / 255


def tone(shade, color):
    """Grey shading (about 0..1.5) times a colour."""
    return shade[..., None] * np.array(color, float)


def mix(a, b, m):
    return a * (1 - m[..., None]) + b * m[..., None]


def match(rgb, name, strength=1.0):
    """Pull the average colour to the game's original texture."""
    t = load('albedo', name).mean((0, 1))
    return rgb * (1 + strength * (t / np.maximum(rgb.mean((0, 1)), 1e-4) - 1))


def occlusion(h, s=7, k=1.6):
    return np.clip(1 - k * np.clip(blur(h, s) - h, 0, 1), .25, 1.1)


def even(rgb, s=26, k=.85):
    """Removes large light and dark patches, which would show up as a grid when the block repeats."""
    lum = rgb.mean(-1)
    return rgb * ((lum.mean() / np.maximum(blur(lum, s), .02)) ** k)[..., None]


def half(a):
    return a.reshape(N // 2, 2, N // 2, 2, *a.shape[2:]).mean((1, 3))


NORMAL_SIGN = None


def normal_sign():
    """Which way the game's green channel points, measured on its own bricks."""
    global NORMAL_SIGN
    if NORMAL_SIGN is None:
        res = []
        for n in ('stoneBricks', 'bricks', 'logwall'):
            h = blur(load('heightSmoothnessSpecularity', n)[..., 0], 2)[60:-60, 60:-60]
            t = load('normal', n)[60:-60, 60:-60]
            gx, gy = np.gradient(h, axis=1), np.gradient(h, axis=0)
            res.append((np.sign((gx * (t[..., 0] - .5)).sum()), np.sign((gy * (t[..., 1] - .5)).sum())))
        NORMAL_SIGN = tuple(np.sign(np.sum(res, 0)))
    return NORMAL_SIGN


class Writer:
    def __init__(s, out):
        s.out = out
        for k in ('albedo', 'normal', 'heightSmoothnessSpecularity'):
            os.makedirs(f'{out}/{k}', exist_ok=True)
        s.done = {'albedo': [], 'surface': []}

    def save(s, kind, name, a):
        Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(f'{s.out}/{kind}/{name}.png', optimize=True)

    def albedo(s, name, rgb):
        s.save('albedo', name, half(rgb))
        s.done['albedo'].append(name)

    def surface(s, name, h, smooth, spec, bump=6.0, depth=1.0):
        """h: 0..1. Height keeps the game's raised rim so neighbouring blocks meet without gaps."""
        h = half(h)
        bump *= .5                                             # measured: matches the strength of the game's own maps
        gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * bump
        gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * bump
        sx, sy = normal_sign()
        n = np.stack([sx * gx, sy * gy, np.ones_like(h)], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        s.save('normal', name, n * .5 + .5)
        m = N // 2
        e = np.minimum.reduce([X[:m, :m] * 2, Y[:m, :m] * 2, 1 - X[:m, :m] * 2, 1 - Y[:m, :m] * 2])
        rim = np.clip(1 - e / .05, 0, 1) ** 1.5
        height = 1 - (1 - h) * depth
        height = height * (1 - rim) + rim
        full = lambda v: half(v) if isinstance(v, np.ndarray) else np.full_like(h, v)
        s.save('heightSmoothnessSpecularity', name, np.stack([height, full(smooth), full(spec)], -1))
        s.done['surface'].append(name)


# ------------------------------------------------------------------ building blocks
def rock(seed, cracks=26):
    """Weathered rock: big soft shapes, facets and thin cracks."""
    d1, d2, i = voronoi(seed, cracks, 1, 1, .035)
    facet = rand(i, seed + 3)
    crack = np.clip((d2 - d1) / .020, 0, 1)
    slope = norm((X - .5) * 0 + noise(seed + 4, 2.6))
    tilt = ((X * np.cos(facet * 6.3) + Y * np.sin(facet * 6.3)) * 9 % 1)
    h = .34 * norm(noise(seed + 5, 1.9, low=3)) + .12 * facet + .30 * norm(noise(seed + 6, 1.2, low=6)) + .12 * norm(noise(seed + 7, 1.6, 1, 2.2, low=4)) + .08 * blur(tilt, 2)
    h = norm(blur(h, 1)) * (.62 + .38 * blur(crack, 1.2))
    return norm(h), crack


def layout(rows, cols, seed, gap, jitter=0.0, half_shift=True, rough=.0035, radius=.012):
    """Brick courses. Returns brick number, 0..1 inside mask, distance to the brick edge and local coordinates."""
    rng = np.random.default_rng(seed)
    wx, wy = X + rough * noise(seed + 1, 1.8), Y + rough * noise(seed + 2, 1.8)
    r = np.floor((wy % 1) * rows).astype(int) % rows
    v = (wy % 1) * rows - np.floor((wy % 1) * rows)
    u0 = np.zeros((N, N)); u1 = np.zeros((N, N)); ids = np.zeros((N, N), int); c = 0
    for k in range(rows):
        cuts = (np.arange(cols) + (.5 if half_shift and k % 2 else 0)) / cols + rng.uniform(-jitter, jitter, cols) / cols
        cuts = np.sort(cuts % 1)
        x = wx % 1
        j = (np.searchsorted(cuts, x, side='right') - 1) % cols
        a, b = cuts[j], np.roll(cuts, -1)[j]
        w = (b - a) % 1
        m = r == k
        u0[m] = (((x - a) % 1))[m]; u1[m] = (w - (x - a) % 1)[m]; ids[m] = (c + j)[m]
        c += cols
    dx, dy = np.minimum(u0, u1) - gap / 2, np.minimum(v, 1 - v) / rows - gap / 2
    q = np.stack([np.clip(radius - dx, 0, None), np.clip(radius - dy, 0, None)])
    edge = radius - np.hypot(*q) + np.minimum(np.minimum(dx, dy) - radius, 0) * 0
    edge = np.where((dx > radius) & (dy > radius), np.minimum(dx, dy), np.minimum(edge, np.minimum(dx, dy)))
    inside = np.clip(edge / .006, 0, 1)
    return ids, inside, np.clip(edge, 0, None), (u0, v)


def masonry(w, name, rows, cols, seed, gap, base, mortar, vary, jitter=0.0, tonal=.24, surface=True, smooth=.25, spec=.12, rough=.0035, radius=.012, strength=1.0, chips=.5):
    ids, inside, edge, _ = layout(rows, cols, seed, gap, jitter, True, rough, radius)
    a, b, c = rand(ids, seed + 10), rand(ids, seed + 11), rand(ids, seed + 12)
    grain, big = noise(seed + 20, 1.0), noise(seed + 21, 2.4)
    pits = np.clip(noise(seed + 22, 1.4) - 1.25, 0, 1.2) * chips
    dome = np.clip(edge / .030, 0, 1) ** .6
    h = inside * (.58 + .20 * dome + .14 * (a - .5) + .050 * big + .030 * grain - .22 * pits) + (1 - inside) * (.22 + .035 * grain)
    h = np.clip(h, 0, 1)
    sh = (.80 + tonal * (a - .5) + .075 * big + .055 * grain - .25 * pits) * (.86 + .14 * dome)
    col = np.array(base) * (1 + vary * .6 * np.stack([b - .5, (b - .5) * .45 + (c - .5) * .35, (c - .5)], -1))
    stain = np.clip(noise(seed + 23, 2.8, 1, .6) - .4, 0, 2)[..., None]
    rgb = sh[..., None] * col * (1 - .10 * stain)
    mo = tone(.86 + .07 * grain + .05 * big, mortar)
    rgb = mix(mo, rgb, inside) * occlusion(h, 6, 1.9)[..., None]
    w.albedo(name, match(rgb, name, strength))
    if surface:
        w.surface(surface if isinstance(surface, str) else name, h, smooth * inside * (.8 + .4 * a) + .06, spec * inside + .02, 9, .75)
    return h


def wood(seed, ids, u, v, scale=1.0):
    """Board grain running along v: returns shade, height and darker late-wood lines."""
    o1, o2 = rand(ids, seed + 1) * 17, rand(ids, seed + 2)
    warp = .35 * noise(seed + 3, 2.6, 1, 3.2) + .10 * noise(seed + 4, 1.8, 1, 5)
    knot = np.zeros((N, N))
    ring = (u * 46 * scale + warp * 1.6 + o1)
    late = .5 + .5 * np.sin(ring * 2 * np.pi * .55)
    fiber = noise(seed + 5, 1.1, 1, 14)
    pore = np.clip(noise(seed + 6, .9, 1, 18) - 1.1, 0, 2)
    shade = .86 + .13 * late ** 2 + .050 * fiber - .13 * pore + .20 * (o2 - .5) + knot
    return shade, .70 + .08 * late + .035 * fiber - .12 * pore


# ------------------------------------------------------------------ scattered things (grass, leaves, petals, needles)
class Scatter:
    """Painter's algorithm on a wrapping canvas; later items lie on top and shade the ones below."""

    def __init__(s, ground, ground_h=.04):
        s.rgb = Image.fromarray((np.clip(ground, 0, 1) * 255).astype(np.uint8))
        s.h = Image.new('F', (N, N), ground_h)
        s.d, s.dh = ImageDraw.Draw(s.rgb), ImageDraw.Draw(s.h)

    def poly(s, pts, color, height):
        pts = np.asarray(pts, float) * N
        lo, hi = pts.min(0), pts.max(0)
        c = tuple(int(np.clip(v, 0, 1) * 255) for v in color)
        for ox in (-N, 0, N):
            for oy in (-N, 0, N):
                if hi[0] + ox < 0 or lo[0] + ox > N or hi[1] + oy < 0 or lo[1] + oy > N:
                    continue
                p = [(a + ox, b + oy) for a, b in pts]
                s.d.polygon(p, fill=c)
                if height is not None:
                    s.dh.polygon(p, fill=float(height))

    def arrays(s):
        return np.asarray(s.rgb, float) / 255, np.asarray(s.h, float).copy()


def leaf_shape(rng, kind):
    t = np.linspace(0, 1, 9)
    if kind == 'round':
        return t, .34 * np.sin(np.pi * t ** .80) ** .85
    return t, .25 * np.sin(np.pi * t ** .72) ** .9


def foliage(seed, count, size, kind, color, ground, light=1.0, layers=5):
    """color(rng, depth) -> rgb. Leaves get two lit halves, a midrib, side veins and a soft contact shadow."""
    rng = np.random.default_rng(seed)
    sc = Scatter(tone(.5 + .12 * noise(seed + 9, 1.5), ground))
    for layer in range(layers):
        z = (layer + 1) / layers
        for _ in range(count):
            p, a = rng.random(2), rng.random() * 2 * math.pi
            L = size * rng.uniform(.75, 1.2)
            t, w_ = leaf_shape(rng, kind)
            bend = rng.uniform(-.35, .35)
            ang = a + bend * t
            step = L / 8
            c = p + np.concatenate([[(0, 0)], np.cumsum(np.stack([np.cos(ang[:-1]), np.sin(ang[:-1])], -1) * step, 0)])
            nrm = np.stack([-np.sin(ang), np.cos(ang)], -1)
            lf, rt = c + nrm * (w_ * L)[:, None], c - nrm * (w_ * L)[:, None]
            base = np.array(color(rng, z), float) * (.40 + .60 * z) * light
            side = .10 * math.copysign(1, math.cos(a + .8))
            h0 = .12 + .74 * z
            shadow = np.array((.006, .008))
            sc.poly(np.concatenate([lf, rt[::-1]]) + shadow, base * .28, None)
            sc.poly(np.concatenate([lf, c[::-1]]), base * (1 + side), h0 + .05)
            sc.poly(np.concatenate([c, rt[::-1]]), base * (1 - side), h0)
            rib = .0022
            sc.poly(np.concatenate([c + nrm * rib, (c - nrm * rib)[::-1]]), base * 1.35 + .03, h0 + .09)
            if size > .10:
                for i in (2, 3, 4, 5):
                    for sg in (-1, 1):
                        q = c[i] + sg * nrm[i] * w_[i] * L * .78 + (c[i + 1] - c[i]) * .9
                        o = nrm[i] * .0009 + (c[i + 1] - c[i]) * .05
                        sc.poly([c[i] - o, c[i] + o, q + o * .4, q - o * .4], base * 1.18 + .015, None)
    return sc.arrays()


def grass(seed):
    """Dense turf seen from above: thousands of tapering blades in tufts."""
    rng = np.random.default_rng(seed)
    flow = noise(seed + 1, 3.2, high=6) * 1.3
    sc = Scatter(tone(np.clip(.30 + .05 * noise(seed + 2, 1.2), 0, 1), (1, 1, 1)))
    total = 5200
    for i in range(total):
        z = i / total
        p = rng.random(2)
        a = flow[int(p[1] * N) % N, int(p[0] * N) % N] * 1.4 + rng.normal(0, .95)
        L, wd = rng.uniform(.030, .062), rng.uniform(.0022, .0040)
        t = np.linspace(0, 1, 5)
        ang = a + rng.uniform(-.9, .9) * t
        c = p + np.concatenate([[(0, 0)], np.cumsum(np.stack([np.cos(ang[:-1]), np.sin(ang[:-1])], -1) * L / 4, 0)])
        nrm = np.stack([-np.sin(ang), np.cos(ang)], -1)
        wdt = wd * (1 - t ** 2.2)
        g = (.34 + .50 * z) * rng.uniform(.78, 1.22)
        tint = np.array((1.02, 1.0, .96)) if rng.random() > .10 else np.array((1.12, 1.03, .80))       # a few dry blades
        for k in range(4):
            s0 = .72 + .42 * t[k]
            q = np.stack([c[k] + nrm[k] * wdt[k], c[k + 1] + nrm[k + 1] * wdt[k + 1], c[k + 1] - nrm[k + 1] * wdt[k + 1], c[k] - nrm[k] * wdt[k]])
            sc.poly(q, g * s0 * tint, .10 + .72 * z + .12 * t[k])
    return sc.arrays()


# ------------------------------------------------------------------ the set
def main(out):
    w = Writer(out)
    print('normal orientation', normal_sign())

    # ground
    rgb, h = grass(11)
    rgb = rgb * occlusion(blur(h, 1), 6, 1.1)[..., None] * 1.0
    rgb = even(rgb, 14, 1.0)
    w.albedo('grassGeneric', match(rgb, 'grassGeneric'))
    w.surface('grassGeneric', blur(h, 1.2), .16 + .10 * h, .05, 3.2, .75)

    d1, d2, i = voronoi(31, 420, 1, 1, .006)
    size = rand(i, 32)
    peb = np.clip((d2 - d1) / .030, 0, 1) ** .6 * (size > .70)
    soil = .45 * norm(noise(33, 2.2)) + .35 * norm(noise(34, 1.1)) + .10 * norm(noise(35, .4))
    h = np.clip(soil + .42 * peb * (.5 + .5 * size), 0, 1)
    rgb = tone(.62 + .62 * soil + .05 * noise(36, .5), (.36, .235, .155))
    rgb = mix(rgb, tone(.85 + .25 * rand(i, 37) + .06 * noise(38, 1), (.36, .265, .19)), np.clip(peb * 1.6 - .25, 0, 1) * .6)
    straw_ = Scatter(np.zeros((N, N, 3)), 0)
    rng = np.random.default_rng(39)
    for _ in range(70):                                        # roots and dry stalks
        p, a, L = rng.random(2), rng.random() * math.pi, rng.uniform(.03, .10)
        v, n_ = np.array((math.cos(a), math.sin(a))) * L, np.array((-math.sin(a), math.cos(a))) * .0016
        straw_.poly([p - n_, p + n_, p + v + n_ * .3, p + v - n_ * .3], (1, 1, 1), 1)
    m = straw_.arrays()[0][..., 0]
    rgb = mix(rgb, tone(.9 + .1 * noise(40, 1), (.50, .38, .23)), m * .35)
    rgb = even(rgb)
    h = np.clip(h + .08 * m, 0, 1)
    w.albedo('dirt', match(rgb * occlusion(h, 6, 1.3)[..., None], 'dirt', .75))
    w.surface('dirt', h, .10 + .10 * peb, .04, 5, .7)

    warp = .030 * noise(51, 3.0, high=8)
    ripple = .5 + .5 * np.sin(2 * np.pi * (Y * 7 + X * 1 + warp * 7))
    ripple = ripple ** .8
    h = np.clip(.20 + .50 * ripple + .05 * noise(52, 2.2) + .035 * noise(53, .3), 0, 1)
    rgb = tone(.84 + .14 * ripple + .030 * noise(54, .2) + .030 * noise(55, 2.6), (.80, .68, .45))
    rgb += (np.clip(noise(56, .1) - 2.3, 0, 1) * .25)[..., None]
    w.albedo('sand', match(even(rgb, 40), 'sand', .8))
    w.surface('sand', h, .14 + .05 * ripple, .06, 4.5, .6)

    h = norm(noise(61, 3.0, high=40)) * .75 + .12 + .03 * noise(62, .4)
    sp = np.clip(noise(63, .05) - 2.5, 0, 1)
    rgb = tone(.90 + .12 * h + .010 * noise(64, .3), (.90, .93, 1.0)) + sp[..., None] * .4
    w.albedo('snow', match(rgb, 'snow', .7))
    w.surface('snow', np.clip(h, 0, 1), .42 + .5 * sp, .10 + .6 * sp, 4, .6)

    d1, d2, i = voronoi(71, 30, 1, 1, .02)
    crack = np.clip((d2 - d1) / .016, 0, 1)
    h = np.clip((.55 + .16 * norm(noise(72, 2.6)) + .05 * noise(73, 1.2, 4, 1)) * (.55 + .45 * blur(crack, 1.5)), 0, 1)
    rgb = tone(.80 + .16 * (rand(i, 74) - .5) + .05 * noise(75, 2.2) + .03 * noise(76, .8, 4, 1), (.66, .72, .76)) * (.75 + .25 * crack)[..., None]
    w.albedo('clay', match(even(rgb), 'clay'))
    w.surface('clay', h, .34, .10, 6, .6)

    # stone and ores
    h, crack = rock(81, 70)
    lichen = np.clip(noise(86, 2.4) - 1.15, 0, 1) * np.clip(noise(87, .9) * .5 + .6, 0, 1)
    shade = (.66 + .40 * h + .040 * noise(88, .7)) * (.80 + .20 * blur(crack, .8))
    stone = tone(shade, (.97, 1.0, 1.02)) * (1 + .016 * np.stack([noise(89, 2.4), noise(90, 2.4) * .3, -noise(89, 2.4)], -1)) * occlusion(h, 8, 1.2)[..., None]
    mossy = mix(stone, tone(shade, (.95, 1.02, .78)), lichen * .28)
    mossy, stone = even(mossy), even(stone)
    w.albedo('stoneblock', match(mossy, 'stoneblock'))
    w.surface('stoneblock', h, .20 + .18 * h, .12, 8, .85)
    w.albedo('oreStone', match(mossy, 'oreStone'))
    base = match(stone, 'oreStone')
    original = load('albedo', 'oreStone')
    minerals = {  # colour, secondary colour, smoothness, specular, crystal count
        'oreClay': ((.45, .55, .72), (.60, .68, .80), .30, .10, 60), 'oreCoal': ((.045, .047, .055), (.16, .17, .20), .62, .30, 150), 'oreCopper': ((.80, .36, .20), (.12, .52, .42), .55, .75, 120),
        'oreGalena': ((.56, .58, .64), (.88, .90, .95), .78, .85, 200), 'oreGold': ((.95, .66, .12), (1.0, .88, .40), .72, .95, 110), 'oreIron': ((.50, .21, .10), (.74, .40, .20), .35, .35, 110),
        'oreSalpeter': ((.86, .78, .30), (.96, .92, .62), .45, .20, 260), 'oreTin': ((.72, .72, .70), (.95, .94, .90), .70, .75, 160), 'zinc': ((.70, .76, .82), (.92, .95, .98), .62, .65, 160), 'silicasandore': ((.82, .66, .44), (.97, .88, .70), .40, .25, 320)}
    for k, (name, (c1, c2, smooth, spec, n)) in enumerate(minerals.items()):
        src = load('albedo', name)
        ref = original if name != 'silicasandore' else np.broadcast_to(np.median(src, (0, 1)), src.shape)
        diff = blur(np.abs(src - ref).sum(-1), 3)
        soft = name in ('oreSalpeter', 'silicasandore')
        m = np.clip((diff + .03 * noise(300 + k, 1.6) - (.16 if soft else .20)) / (.16 if soft else .07), 0, 1)
        d1, d2, i = voronoi(310 + k, n, 1, 1, .006)
        facet, f2 = rand(i, 320 + k), rand(i, 330 + k)
        cut = np.clip((d2 - d1) / .010, 0, 1)
        dome = np.clip(blur(m, 9) * 1.15, 0, 1)
        hh = h * (1 - m) * .72 + m * (.50 + .28 * dome + .20 * facet * (.5 + .5 * cut))
        body = np.array(c1) * (1 - f2[..., None] ** 2) + np.array(c2) * f2[..., None] ** 2
        body = body * (.62 + .62 * facet)[..., None] * (.72 + .28 * cut)[..., None] * (1 + .05 * noise(340 + k, .8))[..., None]
        spark = np.clip(noise(350 + k, .1) - 2.1, 0, 1) * m * (spec > .5)
        rim = np.clip(blur(m, 3) - m, 0, 1)
        rgb = mix(base * (1 - .75 * rim)[..., None], body, m) + spark[..., None] * .7
        w.albedo(name, np.clip(rgb * occlusion(hh, 6, 1.2)[..., None], 0, 1))
        w.surface(name, np.clip(hh, 0, 1), (.20 + .18 * h) * (1 - m) + m * smooth * (.7 + .5 * facet), .12 * (1 - m) + m * spec, 8, .85)

    # masonry
    masonry(w, 'bricks', 7, 3, 101, .020, (.54, .23, .17), (.62, .58, .53), .38, .10, smooth=.24)
    masonry(w, 'brickslight', 7, 3, 101, .020, (.74, .45, .33), (.66, .63, .58), .34, .10, surface=False)
    masonry(w, 'bricksgeneric', 4, 2, 111, .024, (.70, .70, .70), (.86, .86, .86), .03, .12, tonal=.12, surface=False)
    ids, inside, edge, _ = layout(4, 2, 111, .024, .12)
    h_old = masonry(w, 'bricksgeneric', 4, 2, 111, .024, (.70, .70, .70), (.86, .86, .86), .03, .12, tonal=.12, surface='bricksold', smooth=.22)
    masonry(w, 'mudbricks', 6, 3, 121, .018, (.74, .56, .33), (.60, .45, .27), .16, .16, smooth=.10, spec=.04, rough=.005, radius=.022, chips=.9)
    masonry(w, 'stoneBricks', 4, 2, 131, .022, (.46, .47, .48), (.60, .60, .58), .20, .20, smooth=.30, spec=.16, rough=.0065, radius=.034, chips=.6)
    masonry(w, 'stonebricksgeneric', 4, 2, 131, .022, (.78, .78, .78), (.70, .70, .70), .03, .20, tonal=.10, surface=False, rough=.0065, radius=.034, chips=.6)
    masonry(w, 'stonebricksnew', 6, 3, 141, .016, (.28, .28, .33), (.40, .40, .42), .26, .06, smooth=.42, spec=.22, radius=.008, chips=.25)

    h = np.clip(.52 + .10 * noise(151, 2.4) + .05 * noise(152, 1.0) + .05 * noise(153, 1.4, 3, 1), 0, 1)
    crack = np.clip(np.abs(noise(154, 2.8)) / .035, 0, 1)
    crack = 1 - (1 - crack) * (noise(155, 3) > .7)
    rgb = tone((.86 + .22 * (h - .5) + .025 * noise(156, 3.0)) * (.78 + .22 * crack), (1, .995, .985))
    w.albedo('plaster', match(rgb, 'plaster'))
    w.surface('plaster', h * (.75 + .25 * crack), .16, .06, 5, .5)

    # timber
    rng = np.random.default_rng(160)
    boards = 4
    b = np.floor(X * boards).astype(int)
    u = X * boards - b
    ends = np.array([.18, .72, .40, .93])
    ids = b * 2 + (((Y - ends[b]) % 1) > np.array([.52, .44, .60, .50])[b])
    cut1, cut2 = np.abs((Y - ends[b] + .5) % 1 - .5), np.abs((Y - ends[b] - np.array([.52, .44, .60, .50])[b] + .5) % 1 - .5)
    edge = np.minimum(np.minimum(u, 1 - u) / boards, np.minimum(cut1, cut2)) - .0035
    inside = np.clip(edge / .005, 0, 1)
    shade, hw = wood(161, ids, u / boards, Y)
    end = np.minimum(cut1, cut2)
    nail = np.zeros((N, N))
    for nu in (.22, .78):
        nail = np.maximum(nail, np.clip(1.4 - np.hypot((u - nu) / boards, end - .028) / .0055, 0, 1))
    shade = shade * (.74 + .26 * np.clip(edge / .016, 0, 1))
    h = np.clip(inside * hw * (.86 + .14 * np.clip(edge / .012, 0, 1)) + .05 - .25 * nail * inside, 0, 1)
    worn = np.clip(noise(167, 2.4, 1, 2) - .3, 0, 2)
    for name, c in (('planks', (.66, .46, .25)), ('planksblue', (.17, .25, .34)), ('plankscoated', (.62, .27, .12)), ('planksgreen', (.20, .29, .16)), ('planksred', (.45, .13, .12)), ('plankswhite', (.78, .76, .70))):
        painted = name in ('planksblue', 'planksgreen', 'planksred', 'plankswhite')
        hue = 1 + .10 * np.stack([rand(ids, 162) - .5, np.zeros((N, N)), .5 - rand(ids, 162)], -1)
        rgb = tone(.55 + .45 * shade if painted else shade, c) * hue
        if painted:                                            # paint rubbed thin along the grain
            rgb = mix(rgb, tone(shade, (.52, .38, .24)), np.clip(worn * .9 * (shade < .93), 0, 1) * .45)
        rgb = mix(rgb, tone(np.full((N, N), .9), (.20, .20, .21)), nail * .85)
        rgb = rgb * (.16 + .84 * inside)[..., None] * occlusion(h, 5, 1.0)[..., None]
        w.albedo(name, match(rgb, name))
    w.surface('planks', h, .22 + .12 * shade * inside + .4 * nail, .08 + .5 * nail, 7, .7)
    w.surface('plankscoated', h, .62 * inside + .05, .30 * inside, 5, .6)

    src, hs = load('albedo', 'woodfloor'), load('heightSmoothnessSpecularity', 'woodfloor')    # herringbone: keep the joints, renew the wood
    lum = src.mean(-1)
    flat = src / np.maximum(blur(lum, 10), .05)[..., None] * lum.mean()
    joint = np.clip((blur(lum, 10) - lum) * 5, 0, 1)
    rgb = flat * (1 + .05 * noise(171, 2.2) + .04 * noise(172, .8))[..., None] * (1 - .55 * joint)[..., None]
    w.albedo('woodfloor', match(rgb * np.array((1.02, .99, .95)), 'woodfloor'))
    w.surface('woodfloor', np.clip(.8 - .6 * joint + .02 * noise(173, 1), 0, 1), .50 - .3 * joint, .16, 4, .6)

    src = load('albedo', 'crate')
    frame = (np.minimum.reduce([X, Y, 1 - X, 1 - Y]) < .145)
    fu = np.where(np.minimum(Y, 1 - Y) < .145, Y, X)
    fv = np.where(np.minimum(Y, 1 - Y) < .145, X, Y)
    ids = np.where(frame, 5, np.floor(X * 6).astype(int) % 5)
    shade = .88 + .11 * np.sin(fu * 160 + 2.2 * noise(181, 2.4) + ids * 3) * .6 + .05 * noise(182, 1.0, 1, 10) + .16 * (rand(ids, 183) - .5)
    gapc = np.clip(np.abs((X * 6) % 1 - .5) * 2 - .93, 0, 1) / .07 * (~frame)
    e = np.minimum.reduce([X, Y, 1 - X, 1 - Y])
    lip = np.clip(1 - np.abs(e - .145) / .012, 0, 1)
    bolt = np.zeros((N, N))
    for cx in (.072, .928):
        for cy in (.072, .928):
            bolt = np.maximum(bolt, np.clip(2 - np.hypot(X - cx, Y - cy) / .013, 0, 1))
    inner = (~frame).astype(float)
    shadow = np.clip(1 - (e - .145) / .06, 0, 1) * inner
    rgb = np.where(frame[..., None], tone(shade, (.50, .37, .24)), tone(shade, (.70, .55, .36))) * (1 - .6 * gapc - .45 * lip - .45 * shadow)[..., None]
    rgb = mix(rgb, tone(.8 + .3 * noise(184, 1.5) * .3, (.52, .53, .55)), bolt)
    w.albedo('crate', match(rgb, 'crate'))
    w.surface('crate', np.clip(.86 - .50 * inner - .20 * gapc + .04 * shade + .12 * bolt, 0, 1), .22 + .45 * bolt, .08 + .7 * bolt, 5, .8)

    ridge = np.abs(noise(191, 2.1, 1, 4.2)) + .35 * np.abs(noise(192, 1.6, 1, 3.2))          # furrowed bark
    h = np.clip(norm(np.clip(ridge, 0, 2.0)) * .85 + .04 * noise(193, .9) + .06, 0, 1)
    plate = np.clip(noise(194, 2.6, 1, 2) * .5, -1, 1)
    for name, c, moss in (('logTemperate', (.46, .37, .28), .35), ('logTaiga', (.25, .13, .08), .12)):
        rgb = tone((.36 + .86 * h + .05 * plate + .03 * noise(195, .7)), c)
        g = np.clip(noise(196, 2.6) - .8, 0, 1.2) * np.clip(h * 1.3, 0, 1) * moss
        rgb = mix(rgb, tone(.6 + .6 * h, (.30, .36, .16)), np.clip(g, 0, 1))
        w.albedo(name, match(rgb * occlusion(h, 5, 1.1)[..., None], name))
    w.surface('log', h, .12 + .10 * h, .04, 8, .9)

    rows = 5
    r = np.floor(Y * rows).astype(int)
    v = Y * rows - r
    round_ = np.sqrt(np.clip(1 - ((v - .5) / .5) ** 2, 0, 1))
    bark = np.abs(noise(201, 1.9, 4.0, 1)) * .5
    h = np.clip(round_ * (.72 + .16 * norm(bark)) + .04 * noise(202, 1, 8, 1), 0, 1)
    chink = np.clip(1 - round_ / .30, 0, 1)
    shade = (.46 + .62 * round_ * (1.04 - .28 * v)) * (.80 + .36 * norm(bark)) + .05 * noise(203, 1, 10, 1) + .12 * (rand(r, 204) - .5)
    rgb = mix(tone(shade, (.44, .32, .22)), tone(.82 + .08 * noise(205, 1.4), (.55, .48, .38)), chink * .65)
    w.albedo('logwall', match(rgb, 'logwall'))
    w.surface('logwall', h, .14 + .12 * round_, .05, 6, .95)

    stalk = X * 34 + .55 * noise(211, 2.8, 1, 5)                                              # thatch
    si = np.floor(stalk).astype(int) % 34
    sv = stalk - np.floor(stalk)
    sr = np.sqrt(np.clip(1 - ((sv - .5) / .5) ** 2, 0, 1))
    layer = (Y * 2 + .85 * rand(si, 212)) % 1
    tip = np.clip(layer / .10, 0, 1)
    node = np.clip(1 - np.abs((Y * 2 + rand(si, 213)) % 1 - .5) / .010, 0, 1)
    h = np.clip((.35 + .50 * sr) * (.62 + .38 * (1 - layer)) + .04 * noise(214, 1, 1, 12), 0, 1)
    rgb = tone((.46 + .54 * sr) * (.66 + .44 * rand(si, 215)) * (.58 + .42 * tip) * (1 - .3 * node) + .05 * noise(216, 1, 1, 14), (.84, .65, .28))
    w.albedo('straw', match(rgb, 'straw'))
    w.surface('straw', h, .24 + .12 * sr, .08, 6, .7)

    # foliage
    green = lambda rng, z: np.array((.22, .50, .12)) * rng.uniform(.75, 1.2) + np.array((.10, .05, 0)) * rng.random()
    rgb, h = foliage(221, 60, .155, 'oval', green, (.05, .11, .03))
    ao = occlusion(blur(h, 1.5), 9, .9)[..., None]
    w.albedo('leavesTemperate', match(rgb * ao, 'leavesTemperate'))
    g2, _ = foliage(221, 60, .155, 'oval', lambda rng, z: np.ones(3) * rng.uniform(.75, 1.2) * .62 + 0 * rng.random(), (.16, .16, .16))
    w.albedo('leavesgeneric', match(g2 * ao, 'leavesgeneric'))
    w.surface('leavesTemperate', blur(h, 1), .26 + .22 * h, .10, 3.5, .85)

    petals = ((.98, .72, .84), (.94, .55, .74), (1.0, .88, .93), (.86, .42, .64))
    rgb, h = foliage(231, 190, .062, 'round', lambda rng, z: np.array(petals[rng.integers(4)]) * rng.uniform(.88, 1.05), (.74, .46, .58), layers=6)
    w.albedo('cherryBlossom', match(rgb * occlusion(blur(h, 1.5), 7, .8)[..., None], 'cherryBlossom'))
    w.surface('cherryBlossom', blur(h, 1), .22, .06, 3, .7)

    rgb, h = foliage(241, 62, .145, 'oval', lambda rng, z: np.array((.17, .42, .12)) * rng.uniform(.75, 1.2), (.04, .09, .03), layers=4)
    rng = np.random.default_rng(242)
    gloss = np.zeros((N, N))
    for _ in range(30):
        cx, cy, R = rng.random(), rng.random(), rng.uniform(.018, .026)
        dx, dy = (X - cx + .5) % 1 - .5, (Y - cy + .5) % 1 - .5
        q = np.hypot(dx, dy) / R
        m = np.clip((1 - q) * 12, 0, 1)
        ball = np.sqrt(np.clip(1 - q ** 2, 0, 1))
        rgb = rgb * (1 - .55 * np.clip(1.35 - np.hypot(dx - .005, dy - .008) / R, 0, 1) * (1 - m))[..., None]
        lit = .42 + .62 * np.clip(ball * .72 - (dx + dy) / R * .42, 0, 1.2)
        hl = np.clip(1 - np.hypot(dx + R * .32, dy + R * .34) / (R * .24), 0, 1)
        rgb = mix(rgb, tone(lit, (.88, .07, .08)) + hl[..., None] * .75, m)
        h = np.maximum(h * (1 - m), m * (.70 + .30 * ball)); gloss = np.maximum(gloss, m)
    w.albedo('berrybush', match(rgb * occlusion(blur(h, 1.5), 8, .7)[..., None], 'berrybush', .8))
    w.surface('berrybush', np.clip(blur(h, 1), 0, 1), .28 + .5 * gloss, .10 + .35 * gloss, 3.5, .85)

    rng = np.random.default_rng(251)                                                          # fir twigs with needles
    sc = Scatter(tone(.5 + .1 * noise(252, 1.4), (.03, .10, .06)))
    for j in range(260):
        z = (j + 1) / 260
        p, a, L = rng.random(2), rng.random() * 2 * math.pi, rng.uniform(.20, .30)
        d, n_ = np.array((math.cos(a), math.sin(a))), np.array((-math.sin(a), math.cos(a)))
        g = np.array((.10, .30, .15)) * (.38 + .72 * z) * rng.uniform(.85, 1.15) + np.array((.05, .06, 0)) * rng.random() * z
        sc.poly([p - n_ * .0030, p + n_ * .0030, p + d * L + n_ * .001, p + d * L - n_ * .001], np.array((.20, .13, .08)) * (.5 + .5 * z), .15 + .70 * z)
        for k in range(26):
            t = k / 26
            for sg in (-1, 1):
                q = p + d * L * t
                ln = .040 * (1 - .55 * t) * rng.uniform(.8, 1.15)
                e = (d * .62 + sg * n_ * .80) * ln
                o = np.array((-e[1], e[0])) / ln * .0017
                sc.poly([q - o, q + o, q + e + o * .25, q + e - o * .25], g * rng.uniform(.75, 1.30), .18 + .72 * z)
    rgb, h = sc.arrays()
    w.albedo('leavesTaiga', match(rgb * occlusion(blur(h, 1.5), 8, .8)[..., None], 'leavesTaiga', .85))
    w.surface('leavesTaiga', blur(h, 1), .24, .08, 3.2, .85)
    print(len(w.done['albedo']), 'albedo', len(w.done['surface']), 'surface sets')


if __name__ == '__main__':
    main(sys.argv[1])
