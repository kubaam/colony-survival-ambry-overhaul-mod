"""Paints the hemp material: one 256 px sheet with a leaflet, flower surface, stalk, pistils and a plain patch. Drawn at four times the size.

The game multiplies it by the colours of the model, so the sheet is pale and every strain brings its own green and flower colour."""
import numpy as np
import textures as T

K, S = 4, 256
ROWS = {'leaf': (0, 48), 'bud': (52, 216), 'stem': (220, 235), 'hair': (238, 246), 'plain': (249, 256)}     # pixel rows of the sheet


def uv(part, u, v):
    """Place on the sheet: u along the part 0..1 (flower and stalk repeat), v across it 0..1. The texture's first row is at the top."""
    a, b = ROWS[part]; return float(u), 1 - (a + 1 + (b - a - 2) * float(v)) / S


def grid(part):
    a, b = ROWS[part]; h = (b - a) * K; y, x = np.mgrid[0:h, 0:S * K]; return (x + .5) / (S * K), (y + .5) / h


def grain(seed, shape, sx=1.0, sy=1.0, beta=1.2, low=2, high=400):
    """Fractal noise of any shape, mean 0 and deviation 1, repeating at the edges."""
    f = np.fft.fft2(np.random.default_rng(seed).standard_normal(shape)); fy, fx = np.meshgrid(np.fft.fftfreq(shape[0]) * shape[0], np.fft.fftfreq(shape[1]) * shape[1], indexing='ij')
    r = np.hypot(fx * sx, fy * sy * shape[1] / shape[0]); r[0, 0] = 1; a = np.real(np.fft.ifft2(f * np.where((r >= low) & (r <= high), r ** (-beta / 2), 0))); return (a - a.mean()) / a.std()


def leaf():
    """One leaflet from its stalk (left) to its tip: midrib, ten pairs of side veins that run into the teeth, a net of fine veins, puffed tissue."""
    x, y = grid('leaf'); s = 2 * y - 1; a = np.abs(s); wob = .004 * grain(1, x.shape, 1, 1, 2.2, 1, 12)
    phase = ((x - .115 * a ** 1.15 + wob) * 10) % 1; side = np.minimum(phase, 1 - phase) / 10; mid = np.clip(1 - a / (.055 * (1.25 - x)), 0, 1) ** .7
    vein = np.exp(-(side / (.0042 * (1.15 - .55 * a))) ** 2) * np.clip(1.15 - .55 * a, 0, 1); groove = np.exp(-(side / .013) ** 2)
    fine = ((x * 1.0 + .35 * a) * 90 + .8 * grain(2, x.shape, 1, 1, 1.8, 3, 60)) % 1; net = np.maximum(np.clip(1 - np.abs(fine - .5) / .10, 0, 1), np.clip(1 - np.abs(((a * 15 + .7 * grain(3, x.shape, 1, 1, 1.8, 3, 60)) % 1) - .5) / .11, 0, 1)) * (1 - vein) * (1 - mid)
    puff = np.sin(np.pi * phase) ** .6; big, small = grain(4, x.shape, 1, 1, 2.0, 1, 24), grain(5, x.shape, 1, 1, .6, 60, 500)
    lum = .66 + .16 * puff + .045 * big + .030 * small - .13 * groove * (1 - vein) - .055 * net + .09 * a ** 3
    rgb = T.mix(T.mix(T.tone(lum, (.86, 1.0, .72)), T.tone(np.full_like(x, .98), (.93, 1.0, .70)), .80 * vein), T.tone(.95 + .05 * small, (.96, 1.0, .74)), mid)
    spots = grain(6, x.shape, 1, 1, .2, 120, 500) > 3.0; rgb = np.where(spots[..., None], .97, rgb)                     # single resin glands
    h = .35 + .32 * puff - .24 * groove + .16 * vein + .42 * mid - .05 * net + .02 * small
    return rgb, h, .34 + .10 * puff - .14 * net + .35 * spots, np.full_like(x, .16) + .3 * spots


class Easel:
    """Canvas with a height for every pixel: whatever is put down shows only where it is the highest."""
    def __init__(s, H, W, ground, seed): s.H, s.W, s.rng = H, W, np.random.default_rng(seed); s.z = np.full((H, W), -1.0); s.rgb = np.zeros((H, W, 3)); s.rgb[:] = ground; s.gloss = np.full((H, W), .30); s.spec = np.full((H, W), .15)

    def patch(s, cx, cy, r):
        ys = np.arange(int(cy - r), int(cy + r) + 1); xs = np.arange(int(cx - r), int(cx + r) + 1); return np.ix_(ys % s.H, xs % s.W), xs[None] - cx, ys[:, None] - cy

    def put(s, where, mask, height, colour, g, k):
        hit = mask & (height > s.z[where]); s.z[where] = np.where(hit, height, s.z[where]); s.rgb[where] = np.where(hit[..., None], colour, s.rgb[where]); s.gloss[where] = np.where(hit, g, s.gloss[where]); s.spec[where] = np.where(hit, k, s.spec[where])

    def scale(s, cx, cy, length, wide, turn, base, one, two, tone=1.0):
        """A swollen calyx pointing up, turned by `turn`; its foot lies lower than its tip."""
        w, dx, dy = s.patch(cx, cy, length * 1.1); b = (-dy * np.cos(turn) + dx * np.sin(turn)) / length; a = (dx * np.cos(turn) + dy * np.sin(turn)) / wide; shape = np.where(b < 0, np.sqrt(np.clip(1 - (b / .62) ** 2, 0, 1)), np.clip(1 - np.abs(b) ** 1.35, 0, 1))
        q = a / np.maximum(shape, 1e-3); dome = np.sqrt(np.clip(1 - q * q, 0, 1)) * np.clip(shape, 0, 1) ** .55; ribs = .5 + .5 * np.cos(q * 15 + 1.5 * b); lum = tone * s.rng.uniform(.84, 1.06) * (.50 + .42 * dome + .06 * ribs + .10 * np.clip(b, 0, 1)); warm = .5 * s.rng.uniform(0, 1)
        s.put(w, (np.abs(q) < 1) & (shape > .02), base + dome * .62 + .22 * b + .04 * ribs, lum[..., None] * (np.asarray(one) * (1 - warm) + np.asarray(two) * warm), .32 + .1 * dome, .16)

    def pistil(s, x, y, a, bend, long, thick, base, one, two):
        for i in range(long):
            w, dx, dy = s.patch(x, y, thick * 1.6); tip = i / long; d = np.hypot(dx, dy) / (thick * (1 - .55 * tip)); round_ = np.sqrt(np.clip(1 - d * d, 0, 1))
            s.put(w, d < 1, base + .25 * round_, ((.70 + .30 * round_) * (.92 + .08 * np.sin(i * .9)))[..., None] * (np.asarray(one) * (1 - tip) + np.asarray(two) * tip), .3, .12); x, y, a = x + 1.7 * np.cos(a), y + 1.7 * np.sin(a), a + bend

    def gland(s, x, y, r, lean, base):
        """Resin gland: a clear head on a thin stalk."""
        for t in (.0, .35, .7): w, dx, dy = s.patch(x + lean * t, y - 7 * t, 3); d = np.hypot(dx, dy); s.put(w, d < 1.5, np.full(d.shape, base + .10 + .1 * t), np.array((.90, .92, .84)), .6, .4)
        w, dx, dy = s.patch(x + lean, y - 8, r + 1); d = np.hypot(dx, dy) / r; dome = np.sqrt(np.clip(1 - d * d, 0, 1)); shine = np.exp(-((dx + .35 * r) ** 2 + (dy + .4 * r) ** 2) / (.30 * r) ** 2); s.put(w, d < 1, base + .30 + .25 * dome, np.clip(.80 + .16 * dome + .25 * shine, 0, 1)[..., None] * np.array((1.0, .99, .93)), .85, .6)


def bud():
    """Skin of a flower, repeating sideways: overlapping swollen calyxes, curled pistils and a frost of stalked resin glands."""
    x, _ = grid('bud'); H, W = x.shape; e = Easel(H, W, (.34, .42, .26), 11); rng = e.rng
    for row in range(11):                                          # shingles: the lower rows lie over the upper ones
        for col in range(13): e.scale((col + .5 * (row % 2) + rng.uniform(-.28, .28)) * W / 13, (row + rng.uniform(-.3, .3)) * H / 11, rng.uniform(80, 108), rng.uniform(37, 50), rng.uniform(-.45, .45), rng.uniform(0, .14), (.90, 1.0, .80), (1.0, .97, .90))
    for _ in range(26): e.pistil(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(-2.6, -.5), rng.uniform(-.055, .055), int(rng.uniform(46, 90)), 7.5, rng.uniform(1.0, 1.25), (1.0, .80, .50), (1.0, .58, .26))
    for _ in range(900): px, py = rng.uniform(0, W), rng.uniform(0, H); e.gland(px, py, rng.uniform(3.6, 6.0), rng.uniform(-3, 3), e.z[int(py) % H, int(px) % W])
    z = e.z; h = z - z.min(); h = h / h.max(); shade = np.clip(1 - 3.0 * np.clip(T.gaussian_filter(h, 14, mode='wrap') - h, 0, 1) - 1.1 * np.clip(T.gaussian_filter(h, 30, mode='wrap') - h, 0, 1), .34, 1.10)
    return e.rgb * shade[..., None] * 1.16, h, e.gloss, e.spec


def nugget(leaf_, bud_, hair_, path, size=128, seed=5):
    """Portrait of a trimmed flower for the stockpile, on black like the game's own icons. Colours are 0..1."""
    from PIL import Image
    n = 1024; e = Easel(n, n, (0, 0, 0), seed); rng = e.rng; leaf_, bud_, hair_ = (np.asarray(c, float) for c in (leaf_, bud_, hair_)); wide = lambda t: 330 * np.sin(np.pi * (.13 + .84 * t) ** .80) ** .62 * (1 + .07 * np.sin(t * 17 + seed))      # t: 0 foot .. 1 tip
    place = lambda t, s_: (512 + wide(t) * s_ + 26 * np.sin(t * 5), 905 - 790 * t); bulge = lambda s_: 2.6 * np.sqrt(max(0, 1 - s_ * s_))
    for i in range(60): w, dx, dy = e.patch(512 + 3 * np.sin(i * .2), 985 - 2.4 * i, 34); e.put(w, np.abs(dx + 0 * dy) < 30, np.sqrt(np.clip(1 - (dx / 30) ** 2, 0, 1)) + 0 * dy - .6, ((.45 + .5 * np.sqrt(np.clip(1 - (dx / 30) ** 2, 0, 1))) * (.93 + .07 * np.cos(dx * .7)) + 0 * dy)[..., None] * np.array((.62, .72, .38)), .3, .1)
    for k in range(15):                                            # sugar leaves
        t, sg = .05 + .78 * k / 14, 1 if k % 2 else -1; x, y = place(t, sg * rng.uniform(.62, .92)); e.scale(x + sg * 40, y - 18, rng.uniform(105, 150), rng.uniform(17, 25), sg * rng.uniform(.55, 1.05), rng.uniform(.3, 1.0), leaf_ * 1.15, leaf_ * 1.35)
    for k in range(420):                                           # from the edges to the front, from the tip to the foot
        t = 1 - ((k * .618) % 1) ** .92; s_ = np.sin(rng.uniform(-1.4, 1.4)) * .95; x, y = place(t, s_); big = (1.15 - .45 * t) * rng.uniform(.85, 1.15); green = rng.random() < .13
        e.scale(x, y, 88 * big, 41 * big * (1 - .35 * abs(s_)), s_ * .75 + rng.uniform(-.25, .25), bulge(s_) + .5 * (1 - t) + rng.uniform(0, .35), leaf_ * 1.25 if green else bud_, (leaf_ * 1.4 if green else bud_ * .8 + .2), 1.0)
    inside = lambda: (lambda t, s_: (*place(t, s_), s_))(rng.uniform(.04, .97), rng.uniform(-.92, .92))
    for _ in range(62): x, y, s_ = inside(); e.pistil(x, y, -1.57 + s_ * 1.1 + rng.uniform(-.8, .8), rng.uniform(-.05, .05), int(rng.uniform(34, 74)), 6.5, e.z[int(y), int(x)] + .35, hair_ * .6 + .4, hair_)
    for _ in range(1200): x, y, s_ = inside(); e.gland(x, y, rng.uniform(2.6, 4.6), rng.uniform(-3, 3), e.z[int(y), int(x)])
    solid = e.z > -.9; z = np.where(solid, e.z, 0); soft, wider = T.gaussian_filter(z, 2.2), T.gaussian_filter(z, 26); shade = np.clip(1 - .85 * np.clip(T.gaussian_filter(z, 13) - z, 0, 1) - .30 * np.clip(wider - z, 0, 2), .22, 1.1)
    gx, gy = np.gradient(soft, axis=1) * 9 + np.gradient(wider, axis=1) * 34, np.gradient(soft, axis=0) * 9 + np.gradient(wider, axis=0) * 34; normal = np.stack([-gx, gy, np.ones_like(z)], -1); normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    key = np.array((-.48, .62, .62)); lum = .26 + 1.05 * np.clip(normal @ key, 0, 1) + .22 * np.clip(1 - normal[..., 2], 0, 1) ** 2; shine = np.clip(normal @ np.array((-.27, .345, .90)), 0, 1) ** 40 * (.10 + .5 * (e.gloss > .8))
    out = np.where(solid[..., None], e.rgb * (lum * shade)[..., None] + shine[..., None], 0)
    Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS).save(path)


def stem():
    x, y = grid('stem'); a, b = grain(21, x.shape, 1, 1, 1.4, 2, 40), grain(22, x.shape, 9, 1, .8, 2, 300); rib = .5 + .5 * np.cos(y * np.pi * 2 * 7 + .8 * a); node = np.exp(-(((x * 3) % 1 - .5) / .025) ** 2)
    lum = .62 + .20 * rib + .05 * b + .04 * a + .14 * node; rgb = T.mix(T.tone(lum, (.93, 1.0, .74)), T.tone(lum, (.92, .72, .70)), np.clip(.35 * b - .25, 0, .5)); fleck = grain(23, x.shape, .5, 1.5, .4, 60, 300) > 2.6
    return np.where(fleck[..., None], .93, rgb), .35 + .4 * rib + .06 * b + .2 * node, .24 + .08 * rib, np.full_like(x, .10)


def hair():
    x, y = grid('hair'); twist = .5 + .5 * np.sin((x * 16 + y * 1.5) * 2 * np.pi); body = np.sqrt(np.clip(1 - (2 * y - 1) ** 2, 0, 1)); lum = .66 + .22 * body + .12 * twist
    return T.mix(T.tone(lum, (1.0, .97, .86)), T.tone(lum, (1.0, .82, .62)), np.clip(x * 1.3 - .15, 0, 1)), .3 + .5 * body + .12 * twist, np.full_like(x, .35), np.full_like(x, .12)


def sheet():
    size = S * K; rgb, h, gloss, spec = np.ones((size, size, 3)) * .97, np.full((size, size), .5), np.full((size, size), .30), np.full((size, size), .15)
    for part, paint in (('leaf', leaf), ('bud', bud), ('stem', stem), ('hair', hair)):
        a, b = (k * K for k in ROWS[part]); rgb[a:b], h[a:b], gloss[a:b], spec[a:b] = paint()
        for k in range(1, 2 * K + 1):                              # bleed over the gaps, or smaller mip maps would mix the parts
            for m in (rgb, h, gloss, spec):
                if a - k >= 0: m[a - k] = m[a]
                if b + k - 1 < size: m[b + k - 1] = m[b - 1]
    return rgb, h, gloss, spec


def write(out, name):
    from PIL import Image
    rgb, h, gloss, spec = sheet(); half = lambda a: a.reshape(S, K, S, K, *a.shape[2:]).mean((1, 3)); low = half(h); gx, gy = (np.roll(low, -1, 1) - np.roll(low, 1, 1)) * 2.4, (np.roll(low, -1, 0) - np.roll(low, 1, 0)) * 2.4
    sx, sy = T.normal_sign(); n = np.stack([sx * gx, sy * gy, np.ones_like(low)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    linear = half(np.clip(rgb, 0, 1) ** 2.2) ** (1 / 2.2)
    for kind, a in (('albedo', linear), ('normal', n * .5 + .5), ('heightSmoothnessSpecularity', np.stack([low, half(gloss), half(spec)], -1))): Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(f'{out}/{kind}/{name}.png', optimize=True)
    return rgb


if __name__ == '__main__':
    import os, sys
    from PIL import Image
    for k in ('albedo', 'normal', 'heightSmoothnessSpecularity'): os.makedirs(f'{sys.argv[1]}/{k}', exist_ok=True)
    Image.fromarray((np.clip(write(sys.argv[1], 'ambryhempplant'), 0, 1) * 255).astype(np.uint8)).save(sys.argv[1] + '/full.png')
