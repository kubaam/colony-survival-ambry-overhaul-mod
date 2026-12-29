"""Textures of the town, all drawn here.
python town_tex.py <out folder>     writes town_albedo|normal|hss|glow.png, the sheet of the models of town.py; hss = height, smoothness, specularity"""
import os, math, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
GAMMA = 1 / 1.5                                                  # deeper than true sRGB: the game's sun and grading make every colour paler
SHEET = 2048
REGION = {**{f'wood{i}': (0, 160 * i, 1024, 160) for i in range(4)}, 'dark0': (1024, 0, 1024, 160), 'dark1': (1024, 160, 1024, 160), 'bark': (1024, 320, 640, 320), 'end': (1664, 320, 384, 320),
          'brick': (0, 640, 704, 1024), 'stone': (704, 640, 320, 512), 'linen': (704, 1152, 320, 512), 'clay': (1024, 640, 512, 512), 'wool': (1536, 640, 512, 512), 'iron': (1024, 1152, 512, 256), 'bronze': (1536, 1152, 512, 256),
          'steel': (1024, 1408, 512, 256), 'leather': (1536, 1408, 512, 256), 'rope': (0, 1664, 512, 128), 'pitch': (0, 1792, 256, 256), 'feather': (256, 1792, 256, 256), 'red': (512, 1664, 256, 384), 'soot': (768, 1664, 256, 384),
          'coal': (1024, 1664, 512, 384), 'ember': (1536, 1664, 256, 384), 'hot': (1792, 1664, 256, 192), 'flame': (1792, 1856, 256, 192)}


def noise(r, w, h, cx, cy, octaves=4):
    """Smooth noise 0..1 that repeats at the borders."""
    out, amp, total = np.zeros((h, w)), 1.0, 0.0
    for k in range(octaves):
        nx, ny = max(1, min(cx << k, w)), max(1, min(cy << k, h)); g = r.rand(ny, nx); x = np.arange(w) * nx / w; y = np.arange(h) * ny / h; i, j = x.astype(int), y.astype(int); u, v = x - i, y - j; u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
        a = g[j][:, i] * (1 - u) + g[j][:, (i + 1) % nx] * u; b = g[(j + 1) % ny][:, i] * (1 - u) + g[(j + 1) % ny][:, (i + 1) % nx] * u; out += amp * (a * (1 - v[:, None]) + b * v[:, None]); total += amp; amp *= .55
    return out / total


def mix(a, b, t):
    t = np.clip(t, 0, 1); t = t[..., None] if np.ndim(t) == 2 else t
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def blur(a, s):
    """Gaussian blur that repeats at the borders."""
    f = np.fft.rfft2(a); y, x = np.fft.fftfreq(a.shape[0])[:, None], np.fft.rfftfreq(a.shape[1]); return np.fft.irfft2(f * np.exp(-2 * (math.pi * s) ** 2 * (x * x + y * y)), a.shape)


def grain(r, w, h, knots=2, pale=(.52, .385, .245), deep=(.30, .195, .115), across=1.0, grey=1.0):
    """A board: rings run along x and bend around knots, pores, weathering. Repeats along x."""
    y, x = np.mgrid[0:h, 0:w].astype(float); y /= h; x /= w; asp = w / h; f = (y - r.uniform(.25, .75)) * across + .30 * (noise(r, w, h, 2, 1, 2) - .5); f = np.sqrt(f * f + .012) * r.uniform(8, 11); knot = np.zeros((h, w))
    for _ in range(knots):
        kx, ky, s = r.rand(), r.uniform(.2, .8), r.uniform(.035, .065); dx = np.abs(x - kx); dx = np.minimum(dx, 1 - dx) * asp; d = np.hypot(dx / 1.8, y - ky) / s; f = f + 2.6 * np.exp(-(d / 2.4) ** 2); knot = np.maximum(knot, np.exp(-(d / .9) ** 4))
    f = f + .5 * noise(r, w, h, 8, 3, 3); saw = f % 1; ring = saw ** 2 * np.clip((1 - saw) / .12, 0, 1); fibre = noise(r, w, h, 12, max(4, h // 5), 2); fine = noise(r, w, h, 60, max(4, h // 2), 1); age = noise(r, w, h, 4, 2)
    pore = np.clip(noise(r, w, h, 70, h, 1) - .70, 0, 1) * 3 * (.3 + ring); c = mix(pale, deep, ring * .60 + .7 * (fibre - .35)) * (.78 + .26 * fine + .26 * age)[..., None]; crack = np.clip(noise(r, w, h, 3, h // 4, 1) - .86, 0, 1) * 7 * np.clip(age * 2 - .7, 0, 1)
    c = mix(c, (.12, .07, .04), np.clip(knot * .8 + .4 * pore + .8 * crack, 0, .92)); c = mix(c, (.46, .42, .37), np.clip(noise(r, w, h, 5, 3) - .52, 0, 1) * 1.5 * grey)
    return c, .62 - .20 * ring - .22 * pore - .12 * knot - .5 * crack + .10 * fibre, .20 + .10 * (1 - ring) - .08 * pore, .04, 1.4


def ids_masonry(w, h, rows, cols, r, gap, wob=.0, jitter=.0):
    """Distance to the joint in pixels and the number of each stone; repeats at the borders. Joints meander by `wob` pixels."""
    y, x = np.mgrid[0:h, 0:w].astype(float); y = y + (noise(r, w, h, 14, 14, 3) - .5) * wob; x = x + (noise(r, w, h, 14, 14, 3) - .5) * wob; H = h / rows; row = np.floor(y / H).astype(int); fy = y - row * H; row %= rows
    cut = np.array([np.sort((np.arange(cols) + (.5 if k % 2 else 0) + r.uniform(-jitter, jitter, cols)) % cols) for k in range(rows)]) * w / cols; xx = x % w; d = np.full((h, w), 1e9); num = np.zeros((h, w), int)
    for k in range(cols):
        a = cut[row, k]; q = xx - a; q = np.where(q > w / 2, q - w, np.where(q < -w / 2, q + w, q)); d = np.minimum(d, np.abs(q)); num += (xx >= a)
    d = np.minimum(d, np.minimum(fy, H - fy)); return d - gap / 2, row * cols + num % cols


def brick(r, w, h, rows, cols, depth=.15, size=1.0):
    """Hand-made bricks with sand-lime joints. `depth`: how far the joint lies back, in height units."""
    px = h / rows; d, n = ids_masonry(w, h, rows, cols, r, px * .15, px * .10); q = r.rand(rows * cols, 5)[n]; body = np.clip(d / (px * .085), 0, 1); body = body * body * (3 - 2 * body)
    fine = noise(r, w, h, w // 6, h // 6, 2); mid = noise(r, w, h, w // 40, h // 40, 3); big = noise(r, w, h, 3, 3); pit = blur(r.rand(h, w), w / 420); pit = np.clip((pit - pit.mean()) / pit.std() - 2.2, 0, 1)      # scattered round pores
    c = mix((.47, .185, .115), (.56, .265, .155), q[..., 0]); c = mix(c, (.33, .125, .095), (q[..., 1] > .72) * .75 * (.5 + mid)); c = mix(c, (.60, .36, .22), (q[..., 2] > .86) * .6); c = c * (.66 + .40 * mid + .28 * fine)[..., None]
    c = mix(c, (.17, .10, .08), pit * .6 + np.clip(mid - .62, 0, 1) * 1.1); c = mix(c, (.60, .52, .44), np.clip(big + .5 * mid - .92, 0, 1) * 1.5 + .22 * np.clip(1 - d / (px * .16), 0, 1))   # lime bloom, lime smeared over the edge
    joint = mix((.50, .455, .385), (.36, .325, .275), noise(r, w, h, w // 5, h // 5, 2) * .9 + .35 * (big - .5)); joint = joint * (.75 + .25 * np.clip(-d / (px * .05) + .4, 0, 1))[..., None]; c = mix(joint, c, body)
    high = (1 - depth) + depth * body * (.80 + .20 * q[..., 3]) - .018 * (1 - fine) * body - .045 * pit * body + .020 * mid - .02 * (1 - body) * noise(r, w, h, w // 8, h // 8, 1)
    return c, high, .16 + .12 * body * (1 - pit) - .05 * mid, .04, 0


def boards(r, w, h, count, deep=.12, pale=(.52, .385, .245), dark=(.30, .195, .115), nails=True):
    """Upright boards with butt joints at different heights."""
    c, hi, gl = np.zeros((h, w, 3)), np.zeros((h, w)), np.zeros((h, w)); W = w // count; y = np.arange(h)
    for i in range(count):
        a, b = i * w // count, (i + 1) * w // count; k = b - a; cut = r.randint(0, h); g = grain(r, h, k, r.randint(1, 4), pale, dark, .9); C, H, G = (np.swapaxes(v, 0, 1) for v in g[:3]); half = (y - cut) % h; low = half < h // 2; C = C * (r.uniform(.80, 1.12) * np.where(low, 1, r.uniform(.80, 1.15)))[:, None, None]; lift = np.where(low, r.uniform(-.018, 0), r.uniform(-.018, 0))[:, None]
        ex = np.minimum(np.arange(k), k - 1 - np.arange(k))[None] - w * .0035 - w * .0015 * noise(r, k, h, 1, 12, 3); ey = np.minimum(np.minimum(half, h - half), np.abs(half - h // 2))[:, None] - h * .0022; e = np.minimum(ex, ey); m = np.clip(e / (w * .007), 0, 1); m = m * m * (3 - 2 * m); cup = .012 * np.linspace(-1, 1, k)[None] ** 2
        C = mix((.045, .03, .02), C * (.72 + .28 * np.clip(e / (w * .016), 0, 1))[..., None], np.clip(e / (w * .003), 0, 1)); Hh = 1 - deep + m * (deep + lift - .022 * (1 - H) + cup - .012)
        if nails:
            for off in (.026, .5 - .026, .5 + .026, 1 - .026):
                for px in (.2, .8):
                    dy = (y - cut - off * h + h / 2) % h - h / 2; q = np.hypot(dy[:, None], np.arange(k)[None] - px * k) / (w * .0055); s = np.clip(1.4 - q, 0, 1); C = mix(C, (.13, .115, .105), s); rust = np.exp(-np.clip(q - 1, 0, 9) * .9) * (dy[:, None] > -2) * .45; C = mix(C, (.16, .09, .05), rust * (1 - s)); Hh = Hh - .02 * s
        c[:, a:b], hi[:, a:b], gl[:, a:b] = C, Hh, G * m
    return c, hi, gl, .04, 0


# ---------------------------------------------------------------- materials of the model sheet
def bark(r, w, h):
    y, x = np.mgrid[0:h, 0:w].astype(float); f = x / w * 26 + 1.7 * (noise(r, w, h, 8, 4, 3) - .5); ridge = np.abs((f % 1) * 2 - 1); ridge = np.clip(1 - ridge * 1.25, 0, 1) ** .6; cross = np.clip(noise(r, w, h, 26, 14, 2) - .42, 0, 1) * 1.8; k = np.clip(ridge * (.55 + cross), 0, 1); fine = noise(r, w, h, 60, 40, 2)
    c = mix((.085, .058, .040), (.30, .225, .165), k) * (.65 + .6 * fine)[..., None]; c = mix(c, (.27, .30, .19), np.clip(noise(r, w, h, 6, 5) - .60, 0, 1) * 1.6 * k); return c, k * .8 + .2 * fine, .10 + .04 * k, .03, 3.2


def endgrain(r, w, h):
    y, x = np.mgrid[0:h, 0:w].astype(float); X, Y = (x / w - .5) * 2, (y / h - .5) * 2; d = np.hypot(X, Y) + .10 * (noise(r, w, h, 3, 3) - .5); a = np.arctan2(Y, X); saw = (d * 17) % 1; ring = saw ** 2 * np.clip((1 - saw) / .15, 0, 1); crack = np.zeros((h, w))
    for _ in range(9): t = r.uniform(-3.1, 3.1); da = np.abs((a - t + .15 * (noise(r, w, h, 6, 6) - .5) + math.pi) % (2 * math.pi) - math.pi); crack = np.maximum(crack, np.clip(1 - da * d / .012, 0, 1) * (d > r.uniform(.1, .5)))
    c = mix((.52, .39, .25), (.31, .205, .12), ring * .6 + .5 * noise(r, w, h, 70, 70, 1) * .6) * (.72 + .45 * noise(r, w, h, 5, 5))[..., None]; c = mix(c, (.07, .045, .03), crack * .9); c = mix(c, (.13, .10, .075), np.clip(noise(r, w, h, 4, 4) - .5, 0, 1) * 1.6); return c, .6 - .2 * ring - .5 * crack, .14 + 0 * d, .03, 1.6


def stone(r, w, h):
    d, n = ids_masonry(w, h, 6, 2, r, 9, 16, .18); q = r.rand(12, 3)[n]; b = np.clip(d / 14, 0, 1) ** .6; m = noise(r, w, h, 10, 16, 4); c = mix((.40, .385, .36), (.52, .48, .42), q[..., 0]) * (.55 + .8 * m)[..., None]; c = mix((.33, .30, .255), c, np.clip(d / 5, 0, 1)); return c, b * .75 + .25 * m, .14 + 0 * d, .03, 3


def linen(r, w, h):
    y, x = np.mgrid[0:h, 0:w]; t = .5 + .25 * np.sin(x * 2 * math.pi / 4) * np.sign(np.sin(y * math.pi / 2 + .1)) + .15 * (noise(r, w, h, w // 2, h // 3, 1) - .5); f = noise(r, w, h, 3, 4, 3); c = np.array((.74, .70, .615)) * (.80 + .12 * t + .22 * f)[..., None]; c = mix(c, (.55, .47, .36), np.clip(noise(r, w, h, 3, 3) - .62, 0, 1) * 1.4); return c, .4 * t + .5 * f, .10 + 0 * f, .03, .9


def wool(r, w, h):
    """Blanket, stripes across u, u from the pillow to the feet."""
    y, x = np.mgrid[0:h, 0:w]; u = x / w; c = np.zeros((h, w, 3)) + (.36, .115, .085); cream, blue = (.62, .53, .39), (.105, .145, .20); e = (noise(r, w, h, 2, 64, 1) - .5) * .006
    for a, b, k in ((.10, .125, cream), (.14, .20, blue), (.215, .24, cream), (.70, .715, cream), (.73, .77, blue), (.785, .80, cream), (.93, 1.0, blue)): c = mix(c, k, ((u + e > a) & (u + e < b)) * 1.0)
    twill = .5 + .5 * np.sin((x + y) * 2 * math.pi / 5); f = noise(r, w, h, 128, 128, 2); big = noise(r, w, h, 4, 4); c = c * (.62 + .26 * twill + .36 * f)[..., None] * (.80 + .4 * big)[..., None]; c = mix(c, (.45, .36, .28), np.clip(f * big - .33, 0, 1) * .8); return c, .55 * twill + .45 * f, .07 + 0 * f, .02, 1.0


def metal(col, rust, spec, gloss, hammer=1.0):
    def f(r, w, h):
        big, mid, fine = noise(r, w, h, 4, 2), noise(r, w, h, 24, 12, 2), noise(r, w, h, w // 3, h // 3, 1); cut = np.zeros((h, w)); im = Image.new('L', (w, h), 0); d = ImageDraw.Draw(im)
        for _ in range(70): x, y, a, s = r.uniform(0, w), r.uniform(0, h), r.uniform(0, 6.3), r.exponential(22); d.line([(x, y), (x + math.cos(a) * s, y + math.sin(a) * s)], fill=int(r.uniform(40, 200)), width=1)
        cut = np.asarray(im, float) / 255; k = np.clip((big + .5 * mid - .72) * 2.4, 0, 1); c = np.array(col) * (.72 + .45 * mid + .14 * fine)[..., None]; c = mix(c, rust, k * (.35 + .6 * fine)); c = mix(c, np.array(col) * 1.6 + .06, cut * .35); return c, .5 + .35 * mid * hammer - .15 * cut + .06 * fine, gloss * (1 - .65 * k) - .10 * fine, spec * (1 - .5 * k.mean()), .9
    return f


def leather(r, w, h):
    v = noise(r, w, h, 60, 30, 2); v = np.abs(v - .5) * 2; big = noise(r, w, h, 5, 3); c = np.array((.27, .145, .075)) * (.62 + .4 * v + .5 * big)[..., None]; c = mix(c, (.10, .06, .04), np.clip(big - .6, 0, 1) * 1.6); return c, .4 + .5 * np.clip(v * 2, 0, 1), .30 - .1 * v, .04, .9


def rope(r, w, h):
    y, x = np.mgrid[0:h, 0:w]; s = ((x + y * .8) / (h / 2.0)) % 1; b = np.sin(s * math.pi) ** .6; f = noise(r, w, h, w // 6, h // 2, 1); c = np.array((.50, .40, .255)) * (.35 + .60 * b + .25 * f)[..., None]; return c, b * .85 + .15 * f, .10 + 0 * f, .03, 2.4


def pitch(r, w, h):
    y, x = np.mgrid[0:h, 0:w]; s = ((y + x * .22) / (h / 5)) % 1; b = np.clip(np.minimum(s, 1 - s) * 7, 0, 1); f = noise(r, w, h, 80, 80, 2); burnt = np.clip(1.15 - y / h * 1.5 + .5 * (noise(r, w, h, 5, 5) - .5), 0, 1); c = mix((.40, .31, .195), (.035, .028, .024), burnt) * (.45 + .45 * b + .35 * f)[..., None]; return c, b * .7 + .3 * f, .14 + .3 * burnt, .04, 2.2


def feather(r, w, h):
    y, x = np.mgrid[0:h, 0:w].astype(float); v = np.abs(y / h - .5) * 2; barb = .5 + .5 * np.sin((x - v * h * .5) * 2 * math.pi / 7); c = mix((.70, .665, .60), (.50, .465, .41), barb * .7); c = mix(c, (.42, .10, .075), (x / w > .62) * 1.0); c = mix(c, (.80, .74, .60), (v < .07) * 1.0); return c, .4 + .4 * barb + (v < .07) * .2, .15 + 0 * v, .03, .8


def flat(col, vary=.4, gloss=.12):
    def f(r, w, h): n = noise(r, w, h, 12, 12, 4); return np.array(col) * (1 - vary / 2 + vary * n)[..., None], n, gloss + 0 * n, .04, 1.0
    return f


def clay(r, w, h):
    big, mid, fine = noise(r, w, h, 3, 3, 3), noise(r, w, h, 18, 18, 3), noise(r, w, h, 150, 150, 1); c = mix((.66, .235, .115), (.76, .36, .19), big) * (.74 + .38 * mid + .16 * fine)[..., None]; moss = np.clip(noise(r, w, h, 7, 7, 4) - .60, 0, 1) * 4; c = mix(c, (.36, .36, .25), moss * (.35 + .5 * fine) * .6); c = mix(c, (.60, .56, .47), np.clip(noise(r, w, h, 12, 12, 3) - .70, 0, 1) * 4 * .7); c = mix(c, (.20, .11, .08), np.clip(mid - .62, 0, 1) * 1.4); return c, .5 + .3 * mid + .15 * fine + .15 * moss, .20 - .1 * moss.clip(0, 1), .04, 1.2


def coal(r, w, h):
    y, x = np.mgrid[0:h, 0:w]; p = np.c_[r.uniform(0, w, 190), r.uniform(0, h, 190)]; d = np.stack([np.hypot((x - a + w / 2) % w - w / 2, (y - b + h / 2) % h - h / 2) for a, b in p]); o = np.argsort(d, 0)[:2]; D = np.take_along_axis(d, o, 0); e = np.clip((D[1] - D[0]) / 14, 0, 1); q = r.rand(190)[o[0]]; c = mix((.012, .011, .011), (.085, .080, .078), e * (.3 + .7 * q)); c = mix(c, (.33, .31, .29), np.clip(noise(r, w, h, 20, 20, 3) - .6, 0, 1) * 1.8); return c, e * (.5 + .5 * q), .18 + .35 * q * e, .05, 4


def ember(r, w, h):
    """Coal that burns: bright in the cracks between the lumps, ash on top. Gives its light too."""
    y, x = np.mgrid[0:h, 0:w]; p = np.c_[r.uniform(0, w, 95), r.uniform(0, h, 95)]; d = np.sort(np.stack([np.hypot((x - a + w / 2) % w - w / 2, (y - b + h / 2) % h - h / 2) for a, b in p]), 0)[:2]; e = np.clip((d[1] - d[0]) / 14, 0, 1); q = noise(r, w, h, 6, 9, 3); heat = np.clip(1.25 - e * (1.1 - .7 * q), 0, 1); c = mix((.16, .035, .015), (1.0, .42, .08), heat); return c, e, .1 + 0 * e, .03, 3, .25 + .75 * heat


def hot(r, w, h):
    """Brick inside a burning furnace."""
    q = noise(r, w, h, 8, 12, 4); return mix((.20, .06, .025), (.62, .22, .06), q), q, .06 + 0 * q, .03, 1, .30 + .40 * q


def flame(r, w, h):
    """Fire, white at the foot (bottom of the picture) and orange at the tips."""
    y = np.mgrid[0:h, 0:w][0] / h; q = noise(r, w, h, 9, 2, 3); k = np.clip(y + .5 * (q - .5), 0, 1); return mix((.80, .16, .012), (1.0, .48, .09), k), q, .05 + 0 * q, .0, .3, .20 + .10 * k


SHEETS = {**{f'wood{i}': lambda r, w, h: grain(r, w, h, 3) for i in range(4)}, **{f'dark{i}': lambda r, w, h: grain(r, w, h, 2, (.34, .200, .112), (.165, .088, .046), 1.0, .4) for i in range(2)}, 'bark': bark, 'end': endgrain, 'brick': lambda r, w, h: (*brick(r, w, h, 19, 4, .5)[:4], 14), 'stone': stone, 'linen': linen, 'wool': wool,
          'clay': clay, 'iron': metal((.115, .112, .110), (.21, .115, .065), .35, .50), 'bronze': metal((.82, .47, .16), (.50, .34, .16), .62, .68), 'steel': metal((.46, .46, .455), (.24, .20, .165), .60, .66, .5), 'leather': leather, 'rope': rope, 'pitch': pitch, 'feather': feather, 'red': flat((.42, .075, .05)), 'soot': flat((.022, .019, .017), .8, .06), 'coal': coal, 'ember': ember, 'hot': hot, 'flame': flame}


def slopes(high, relief):
    gx = (np.roll(high, -1, 1) - np.roll(high, 1, 1)) / 2; gy = (np.roll(high, -1, 0) - np.roll(high, 1, 0)) / 2; n = np.stack([-gx * relief, gy * relief, np.full(high.shape, .5)], -1); return n / np.linalg.norm(n, axis=-1, keepdims=True)


def save(a, path): os.makedirs(os.path.dirname(path), exist_ok=True); Image.fromarray((np.clip(a, 0, 1) * 255).round().astype('u1')).save(path, optimize=True)


def main():
    S = SHEET; col, nrm, hss = np.zeros((S, S, 3)) + .3, np.zeros((S, S, 3)) + (.5, .5, 1), np.zeros((S, S, 3)) + (.5, .2, .04); glow = np.zeros((S, S, 3)) + (0, 1, 1)      # red: light, green: the vertex colour counts, as in the game's own files
    for i, (k, (x, y, w, h)) in enumerate(REGION.items()):
        c, high, gloss, spec, relief, *light = SHEETS[k](np.random.RandomState(300 + i), w, h); s = np.s_[y:y + h, x:x + w]; full = lambda v: np.broadcast_to(v, (h, w)); col[s], nrm[s] = c, slopes(full(high), relief) * .5 + .5; hss[s] = np.stack([full(high), full(gloss), full(spec)], -1); glow[(*s, 0)] = light[0] if light else 0
    # colours above are linear light: the files are sRGB like every albedo of the game
    save(np.clip(col, 0, 1) ** GAMMA, f'{sys.argv[1]}/town_albedo.png'); save(nrm, f'{sys.argv[1]}/town_normal.png'); save(hss, f'{sys.argv[1]}/town_hss.png'); save(glow, f'{sys.argv[1]}/town_glow.png')


if __name__ == '__main__': main()
