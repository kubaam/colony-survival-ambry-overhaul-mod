"""surfaces.py SOURCE_FOLDER TODAY_TEXTURES OUT_FILE [size]: turns the photo scans into the one file the client add-on reads.

Per surface: colour and height in BC3 (sRGB), normal in BC5, all mip levels, deflated. No smoothness map: in these scans
roughness follows brightness and height (R2 .6-.99, the rest is under .02), so two factors per surface replace it.
The colour of a block is today's average colour, the scan only brings the pattern around it.
"""
import io
import os
import struct
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

import bcn

SRC, TODAY = sys.argv[1:3] if len(sys.argv) > 2 else ('', '')
Image.MAX_IMAGE_PIXELS = 1 << 26
# surface: tiles on 16 blocks (16 / true size in m), relief in blocks, how much broad light and dark to take out
SURFACES = {
    'leafy_grass': (5, .03, 1), 'withered_grass': (5, .03, 1), 'farm_soil': (8, .06, 1), 'sand_01': (11, .012, .95), 'snow_02': (8, .03, 1),
    'rock_face_03': (6, .09, .6), 'rock_boulder_dry': (6, .05, 1), 'clay_floor_001': (8, .02, .6),
    'red_brick_03': (11, .025, .3), 'medieval_red_brick': (6, .03, .3), 'stone_brick_wall_001': (6, .035, .85), 'weathered_planks': (8, .02, .5),
    'wood_planks': (11, .015, .3), 'wood_floor': (9, .006, .3), 'white_plaster_02': (16, .01, .8),
    'cobblestone_floor_04': (11, .06, .4), 'asphalt_02': (5, .012, 1), 'concrete_wall_003': (5, .008, .95), 'marble_01': (11, .006, .85),
    'bark_brown_02': (12, .05, 1), 'pine_bark': (8, .06, .5),
    'thatch': (8, .02, 1), 'herringbone': (8, .008, 0), 'terracotta': (8, .012, 0)}
MADE = {'thatch': 'reed_roof_04', 'herringbone': 'wood_floor', 'terracotta': 'clay_floor_001'}   # patterns no scan shows, laid from pieces of a scan
# surface: contrast of the colour, strength of the normal; where the scan alone is too flat or too rough for its block
STRENGTH = {'leafy_grass': (1.05, 1), 'withered_grass': (1.2, 1), 'farm_soil': (1.25, 1), 'sand_01': (.75, .35), 'white_plaster_02': (.7, .4), 'rock_face_03': (1.25, 1.1), 'marble_01': (2.3, 2), 'snow_02': (.45, .8), 'rock_boulder_dry': (.9, 1), 'stone_brick_wall_001': (.85, 1), 'thatch': (.65, .7)}
BROAD = {'farm_soil': 14, 'rock_boulder_dry': 22, 'snow_02': 22, 'stone_brick_wall_001': 22, 'bark_brown_02': 22, 'asphalt_02': 22, 'marble_01': 14, 'thatch': 30}   # broad light starts at this part of the tile instead of 1/9
MATT = {'thatch': .1, 'leafy_grass': .2, 'withered_grass': .1, 'snow_02': -.22}                      # off the scanned smoothness: seen flat, grass has no sheen and snow has one
PATCH = {'weathered_planks': (0, 2.2, 110), 'concrete_wall_003': (.86, 9, 600)}
# marks that give the repeat away (knots, cracks, footprints): x, y, radius in parts of the tile, from the top left; covered with the best fitting clean place
def line(r, *points): return [(x0 + (x1 - x0) * i / 6, y0 + (y1 - y0) * i / 6, r) for (x0, y0), (x1, y1) in zip(points, points[1:]) for i in range(7)]
MARKS = {
    'thatch': line(.03, (.38, .2), (.57, .195), (.78, .2)) + [(.08, .45, .04), (.18, .45, .04)],
    'farm_soil': line(.045, (.735, .24), (.735, .55), (.735, .9)),
    'marble_01': [(.925, .34, .045), (.88, .39, .04)],
    'bark_brown_02': [(.5, .25, .07), (.18, .38, .055), (.19, .47, .04), (.64, .56, .1), (.83, .53, .09), (.09, .73, .1), (.46, .72, .07), (.49, .86, .09), (.93, .9, .07)],
    'snow_02': [(.44, .08, .06), (.68, .14, .07), (.95, .36, .06), (.95, .47, .06), (.95, .56, .06), (.71, .35, .05), (.56, .53, .07), (.03, .29, .08), (.12, .67, .08), (.12, .76, .06), (.25, .79, .04), (.26, .86, .04), (.1, .85, .09), (.02, .95, .08),
                (.65, .92, .08), (.75, .86, .05), (.82, .83, .08), (.48, .16, .07), (.92, .93, .1), (.15, .1, .08), (.76, .97, .05), (.01, .47, .03), (.09, .35, .04), (.8, .33, .07), (.2, .02, .07)],
    'asphalt_02': line(.045, (.115, 0), (.13, .08), (.115, .25), (.11, .45), (.12, .62), (.12, .8), (.14, 1)) + line(.03, (.64, .07), (.63, .35), (.61, .66)) + line(.035, (.745, 0), (.76, .08), (.77, .18)) + line(.03, (.73, .26), (.75, .34))
                  + line(.035, (.72, .49), (.75, .57), (.79, .66)) + line(.03, (.69, .64), (.72, .78), (.75, .97)) + line(.03, (.78, .72), (.79, .8), (.79, .86)) + line(.035, (.52, .84), (.54, .92), (.58, 1)) + line(.025, (.49, 0), (.5, .05), (.56, .06))}
STONE = dict(s='rock_face_03', sat=.35, vary=1, like='oreStone', bright=1.2)
PAINT = dict(s='weathered_planks', sat=.25)
# block texture: surface, sat = how much of the scan's own hue stays, vary = 1 breaks up repetition, like = texture whose average colour counts,
# vary below 0 = the same scan from another place, bright = factor on today's colour, low = 1 leaves the joints untinted, dry = surface for yellow and brown tints, ore = (colour, second colour, share, size), share + 2 = metal
BLOCKS = {
    'grassgeneric': dict(s='leafy_grass', dry='withered_grass', sat=.35, vary=1, bright=1.12), 'dirt': dict(s='farm_soil', sat=.7, vary=1), 'sand': dict(s='sand_01', sat=.6, vary=1),
    'snow': dict(s='snow_02', sat=.3, vary=1), 'clay': dict(s='clay_floor_001', sat=.3, vary=1), 'infinitestone': STONE, 'stoneblock': dict(s='rock_boulder_dry', sat=.3, vary=1),
    'infinitecoal': dict(STONE, ore=((30, 30, 35), (56, 57, 65), 2.98, 3.3)), 'infinitegold': dict(STONE, ore=((200, 162, 82), (224, 194, 124), 2.75, 2.8)),
    'infiniteiron': dict(STONE, ore=((150, 82, 60), (112, 62, 50), .98, 2.7)), 'infinitecopper': dict(STONE, ore=((98, 134, 118), (172, 126, 98), .9, 3)),
    'infinitetin': dict(STONE, ore=((222, 220, 214), (184, 184, 186), 2.8, 5)), 'infinitegalena': dict(STONE, ore=((142, 150, 172), (196, 208, 232), 2.9, 2.6)),
    'zinc': dict(STONE, ore=((138, 156, 172), (168, 182, 192), .8, 3.3)), 'infinitesulfur': dict(STONE, ore=((198, 184, 86), (216, 206, 134), .85, 3.3)),
    'infinitesilicasand': dict(STONE, ore=((200, 170, 120), (172, 140, 96), .95, 4.2)), 'infiniteclay': dict(STONE, ore=((134, 149, 184), (112, 127, 164), .85, 2.3)),
    'bricks': dict(s='red_brick_03', sat=.85), 'brickslight': dict(s='medieval_red_brick', sat=.8), 'bricksgeneric': dict(s='red_brick_03', sat=.15, low=1),
    'stonebricks': dict(s='stone_brick_wall_001', sat=.4), 'stonebricksgeneric': dict(s='stone_brick_wall_001', sat=.2, vary=-.37), 'stonebricksnew': dict(s='stone_brick_wall_001', sat=.3, vary=-.71),
    'mudbricks': dict(s='medieval_red_brick', sat=.2), 'plaster': dict(s='white_plaster_02', sat=.4, vary=.9),
    'planks': dict(s='wood_planks', sat=.7), 'plankscoated': PAINT, 'planksred': PAINT, 'planksgreen': PAINT, 'planksblue': PAINT, 'plankswhite': PAINT,
    'woodfloor': dict(s='wood_floor', sat=.7), 'straw': dict(s='thatch', sat=.6, bright=1.1), 'ambryherringbone': dict(s='herringbone', sat=.7), 'ambryterracotta': dict(s='terracotta', sat=1), 'logtemperate': dict(s='bark_brown_02', sat=.25, vary=.9), 'logtaiga': dict(s='pine_bark', sat=.5),
    'ambryasphalt': dict(s='asphalt_02', sat=.3, vary=.9), 'ambrycobbleroad': dict(s='cobblestone_floor_04', sat=.8), 'ambryconcrete': dict(s='concrete_wall_003', sat=.12),
    'ambryconcretedark': dict(s='concrete_wall_003', sat=.12), 'ambrymarble': dict(s='marble_01', sat=.3, bright=.6)}
FILES = {'grassgeneric': 'grassGeneric', 'infinitestone': 'oreStone', 'stonebricks': 'stoneBricks', 'logtemperate': 'logTemperate', 'logtaiga': 'logTaiga', 'zinc': 'zinc', 'infinitesilicasand': 'silicasandore', 'infinitesulfur': 'oreSalpeter',
         **{'infinite' + k: 'ore' + k.title() for k in ('coal', 'gold', 'iron', 'copper', 'tin', 'galena', 'clay')}}


def lin(a): return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
def gam(a): a = np.clip(a, 0, 1); return np.where(a <= .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055)


def blur(a, s):
    """Gaussian blur that wraps around the tile."""
    a = np.asarray(a, np.float32); f = np.exp(-2 * (np.pi * s) ** 2 * (np.fft.fftfreq(a.shape[0])[:, None] ** 2 + np.fft.rfftfreq(a.shape[1])[None] ** 2))
    return np.fft.irfft2(np.fft.rfft2(a, axes=(0, 1)) * (f if a.ndim == 2 else f[..., None]), a.shape[:2], axes=(0, 1))


def read(k, m):
    f = [x for x in os.listdir(SRC) if x.startswith(k + '_') and (x[len(k) + 1:].startswith(m) or (m == 'diff' and '_diff' in x))]; assert len(f) == 1, (k, m, f)
    with Image.open(os.path.join(SRC, f[0])) as im:
        assert im.size == (2048, 2048), f; return np.asarray(im.convert('RGB'), np.float32) / 255


def surface(k):
    """Colour (linear), height 0..1 and normal of one scan, seamless, without broad light."""
    if k in MADE and k != 'thatch': c, h, n, r = surface(MADE[k]); return lay(k, c, h, n, r)
    f = MADE.get(k, k); c, n, h = lin(read(f, 'diff')), read(f, 'nor_gl') * 2 - 1, read(f, 'disp'); r = read(f, 'arm')[..., 1:2]
    if k == 'thatch': c, n, h, r = cut((c, n, h - blur(h, 30), r), 230, 420, 1024, 160)
    if k == 'wood_planks': c, n, h, r = boards(c, n, h, r)
    if k in MARKS:                                                                  # level first, or the rim of every patch shows
        l = c.mean(2); c = c * (l.mean() / np.maximum(blur(l, 90), .02))[..., None]; n = n - blur(n, 90) * (1, 1, 0); h = h - blur(h, 40)
        c, n, h, r = heal((c, n, h, r), MARKS[k])
    if k == 'marble_01': c = c * (c.mean((0, 1)) / blur(c, 12)) ** .7                   # a few pale slabs came back as a pattern of white squares
    if k == 'stone_brick_wall_001':                                                 # black holes that the height does not know: plain stone colour instead
        l = c.mean(2); bad = blur(l < blur(l, 60) * .33, 5) > .06; keep = 1 - np.float32(bad); fill = blur(c * keep[..., None], 14) / np.maximum(blur(keep, 14), .02)[..., None]
        w = np.clip(blur(bad, 3) * 1.6, 0, 1)[..., None]; c = c * (1 - w) + w * fill * np.roll(l / blur(l, 14), (500, 700), (0, 1))[..., None]
        l = c.mean(2); c = c / np.maximum(blur(l, 6) / blur(l, 120) / 1.25, 1)[..., None]   # the few pale stones
        c, n, h, r = dressed(c, n, h, r)
    if k in PATCH:                                                                  # spots that give the repeat away, covered with clean ground from elsewhere in the tile
        l = blur(c.mean(2), 3); ratio = l / blur(l, PATCH[k][2]); bad = blur((ratio < PATCH[k][0]) | (ratio > PATCH[k][1]), 12) > .04
        for dy, dx in ((700, 300), (300, 1100), (1200, 800), (500, 500), (900, 1500), (1500, 200), (250, 1700), (1700, 1300), (100, 600), (600, 100)):
            w = np.clip(blur(bad, 6) * 2.4, 0, 1) * np.clip(1 - blur(np.roll(bad, (dy, dx), (0, 1)), 6) * 2.4, 0, 1)
            c, n, h, r = (a * (1 - w[..., None]) + np.roll(a, (dy, dx), (0, 1)) * w[..., None] for a in (c, n, h, r)); bad = bad & (w < .9)
    l = c.mean(2); low = blur(l, l.shape[0] / BROAD.get(k, 9)); n = n - blur(n, l.shape[0] / BROAD.get(k, 9)) * (SURFACES[k][2], SURFACES[k][2], 0); c = c * ((l.mean() / np.maximum(low, .02)) ** SURFACES[k][2])[..., None]; con, bump = STRENGTH.get(k, (1, 1)); m = c.mean((0, 1)); l = c.mean(2, keepdims=True) / m.mean(); c = np.clip(c * np.maximum(l, .02) ** (con - 1), 0, 1); n = n * (bump, bump, 1)
    h = h[..., 0]
    if k == 'stone_brick_wall_001': return c, h, n, r[..., 0]
    h = h - blur(h, h.shape[0] / BROAD.get(k, 6)) * (.95 if k in BROAD else .8); a, b = np.percentile(h, (.5, 99.5)); h = np.clip((h - a) / (b - a), 0, 1)
    if k == 'red_brick_03': m = joints(c, h); h = m * (.6 + .4 * h) + (1 - m) * .3 * h  # height also tells the shader what is brick (over .6) and what is joint (under .3)
    return c, h, n, r[..., 0]


# joints of the stone wall, traced by hand in 1/800 of the tile: rows (y, x from, x to), columns (x, y from, y to)
ROWS = [(4, 0, 800), (50, 0, 98), (50, 250, 800), (90, 0, 248), (160, 0, 445), (163, 640, 800), (203, 369, 741), (272, 0, 800), (331, 57, 278), (355, 0, 165), (355, 606, 800), (434, 118, 736), (538, 0, 365), (545, 529, 800),
        (590, 313, 660), (635, 0, 210), (636, 597, 800), (692, 210, 597), (726, 0, 210), (728, 768, 800)]
COLUMNS = [(98, 4, 90), (166, 4, 90), (248, 4, 160), (300, 50, 160), (393, 4, 50), (548, 4, 50), (32, 90, 160), (445, 50, 203), (640, 50, 203), (122, 160, 355), (165, 160, 434), (369, 160, 272), (546, 203, 272), (741, 163, 272), (57, 272, 355),
           (278, 272, 434), (606, 272, 434), (724, 272, 355), (736, 355, 545), (119, 355, 538), (365, 434, 590), (529, 434, 590), (38, 538, 635), (210, 538, 804), (313, 538, 692), (660, 545, 636), (597, 590, 804), (443, 692, 804), (768, 636, 804), (133, 726, 804)]


def smooth(a, b, x): x = np.clip((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x)


def dressed(c, n, h, r):
    """Stone wall whose mortar lies back. The scan is rough inside every stone, so its height alone made the mortar look like raised ribs."""
    s = h.shape[0]; low = -np.clip((h[..., 0] - blur(h[..., 0], 60)) / .05, -1, 1); yy, xx = np.mgrid[:s, :s].astype(np.float32) * 800 / s; wall = np.zeros((s, s), np.float32)
    for lines, a, b in ((ROWS, yy, xx), (COLUMNS, xx, yy)):
        ridge = blur(low, 7)
        for at, lo, hi in lines:
            off = np.abs(np.mod(a - at + 400, 800) - 400); wall = np.maximum(wall, ((b >= lo - 4) & (b <= hi + 4)) * np.maximum(1 - smooth(3.5, 6, off), (1 - smooth(7, 12, off)) * smooth(.1, .5, ridge)))
    w = np.clip(blur(wall, 2), 0, 1); gx, gy = np.gradient(blur(w, 5), axis=1), np.gradient(blur(w, 5), axis=0)
    l = c.mean(2); c = c * (np.maximum(blur(l, 40), .01) / np.maximum(l * .45 + blur(l, 6) * .55, .01) * (1 - w) * .3 + 1 - .3 * (1 - w))[..., None]; c = c * (1 - .3 * w)[..., None]
    n = n * (.55 - .3 * w)[..., None]; n[..., 0] += gx * 7; n[..., 1] -= gy * 7; n[..., 2] = 1
    return c, n, (np.clip(.5 + (h - blur(h, 60)[..., None] if h.ndim == 2 else (h[..., 0] - blur(h[..., 0], 60))[..., None]) * 4, 0, 1) * .4 + .6) * (1 - w)[..., None] + .2 * w[..., None], r


def cut(maps, y, x, size, lap):
    """A clean square of a scan, twice as large and seamless again."""
    out, stack = [], np.dstack([a[y:y + size + lap, x:x + size + lap] for a in maps])
    for _ in range(2):                                                                 # the higher stalk wins, a plain mean would leave a soft strip
        up, at = stack[..., 6], np.arange(lap)[:, None] / lap; w = smooth(-.03, .03, (at - .5) * .5 + (up[:lap] - up[size:]) * np.minimum(at, 1 - at) * 4)[..., None]
        stack[:lap] = stack[:lap] * w + stack[size:] * (1 - w); stack = stack[:size].transpose(1, 0, 2)
    for a in np.split(stack, np.cumsum([m.shape[2] for m in maps])[:-1], 2):
        out.append(resize(np.pad(a, ((8, 8), (8, 8), (0, 0)), 'wrap'), 2 * size + 32)[16:-16, 16:-16])
    return out


def lay(k, c, h, n, r):
    """Herringbone of wood or square clay tiles: every piece shows another spot of the scan and has a worn edge."""
    s = 2048; wood = k == 'herringbone'; u = 128 if wood else 256; long = 4 if wood else 1; y, x = np.mgrid[:s, :s]; i, j = x // u, y // u; q = (i - j) % (2 * long); up = q >= long; rnd = np.random.default_rng(7)
    if not wood: up = np.zeros_like(up); q = q * 0
    i0, j0 = np.where(up, i, i - q) % (s // u), np.where(up, j - (2 * long - 1 - q), j) % (s // u); along, across = np.where(up, y - (j - (2 * long - 1 - q)) * u, x - (i - q if wood else i) * u), np.where(up, x - i * u, y - j * u)
    piece = i0 * (s // u) + j0 + (s // u) ** 2 * up; many = 2 * (s // u) ** 2
    if wood:                                                                        # inside one board of the scan, clear of its ends
        ends = np.array([457, 352, 185, 459, 346, 186, 67, 483, 197]) * s // 500; b = rnd.integers(0, 9, many); fy = ends[b] + 30 + (rnd.random(many) * (s - 60 - long * u)).astype(int); fx = (b * s / 9 + 22 + rnd.random(many) * (s / 9 - 44 - u)).astype(int)
        sy, sx = (fy[piece] + along) % s, (fx[piece] + across) % s
    else: sy, sx = (rnd.integers(0, s, many)[piece] + across) % s, (rnd.integers(0, s, many)[piece] + along) % s
    c, h, n, r = c[sy, sx], h[sy, sx], n[sy, sx], r[sy, sx]
    if wood: n = np.where(up[..., None], n, np.dstack([-n[..., 1], n[..., 0], n[..., 2]]))   # lying boards: scan rows run to the right
    length, gap, worn = u * long, 2.5 if wood else 7, 7 if wood else 12; lx, ly = np.where(up, across, along) + .5, np.where(up, along, across) + .5; wx, wy = np.where(up, u, length), np.where(up, length, u)
    dx, dy = np.minimum(lx, wx - lx), np.minimum(ly, wy - ly); d = np.minimum(dx, dy) + (0 if wood else blur(rnd.random((s, s)) - .5, 5) * 22); body = smooth(gap - 1.5, gap + 1.5, d)[..., None]; edge = (1 - smooth(gap, gap + worn, d)) * .45 * body[..., 0]
    n = n * body + (1 - body) * (0, 0, 1); n[..., 0] += np.where(dx < dy, np.where(lx < wx / 2, -edge, edge), 0); n[..., 1] += np.where(dx < dy, 0, np.where(ly < wy / 2, edge, -edge))
    l = c.mean(2, keepdims=True); shade = (.82 + .36 * rnd.random(many))[piece][..., None]; m = l.mean()
    c = c * shade * body + (1 - body) * c * .3 if wood else (l / m) ** 1.05 * .25 * shade * body + (1 - body) * np.array([.42, 1.1, 1.75]) * .2 * (.8 + .4 * l / m)
    return np.clip(c, 0, 1), np.clip(body[..., 0] * (.62 + .38 * h - edge * .3) + (1 - body[..., 0]) * .15, 0, 1), n, r * body[..., 0] + .9 * (1 - body[..., 0])


def joints(c, h):
    """1 on bricks, 0 in the joints: joints are grey, low and narrow, so a wide grey spot is a burnt brick."""
    grey = c[..., 0] / np.maximum(c[..., 2], .01); score = np.clip((grey - 1.15) / .6, 0, 1) + np.clip((h - blur(h, 60)) * 3 + .35, 0, 1); joint = blur(score, 2) < .75
    core = blur(joint, 14) > .95; joint = joint & ~(blur(core, 14) > .05); return np.clip(blur(~joint, 2.5) * 1.6 - .3, 0, 1)


def boards(c, n, h, r):
    """Moves every board by another amount, so that the ends do not meet on one line, and turns them upright like the painted planks."""
    dark = -np.minimum(h, blur(h, 40)).mean((1, 2)) + blur(h, 40).mean((1, 2)); cuts = []
    for y in np.argsort(-dark):
        if dark[y] < dark.max() * .15: break
        if all(min(abs(y - q), 2048 - abs(y - q)) > 120 for q in cuts): cuts.append(int(y))
    cuts.sort(); assert 7 <= len(cuts) <= 10, cuts; out = []
    for a in (c, n, h, r):
        a = np.roll(a, -cuts[0], 0).copy(); e = [y - cuts[0] for y in cuts] + [2048]
        for i in range(len(e) - 1): a[e[i]:e[i + 1]] = np.roll(a[e[i]:e[i + 1]], int(2048 * (i * .382 % 1)), 1)
        out.append(np.rot90(a).copy())
    out[1] = np.dstack([-out[1][..., 1], out[1][..., 0], out[1][..., 2]]); return out


def heal(maps, marks):
    """Covers each mark with a clean piece whose rim fits best."""
    size = maps[0].shape[0]; g = 16; s = size // g; yy, xx = np.mgrid[:size, :size].astype(np.float32) / size; ring = lambda a, b: abs(np.mod(a - b + .5, 1) - .5)
    away = lambda x, y: np.hypot(ring(xx, x), ring(yy, y)); bad = np.zeros((size, size), bool)
    for x, y, q in marks: bad |= away(x, y) < q
    l = maps[0].mean(2); small = lambda a: a.reshape(s, g, s, g).mean((1, 3)); look = small(l / l.mean()); taken = small(np.float32(bad)); clean = [a.copy() for a in maps]
    for x, y, q in marks:
        d = away(x, y); d8 = d[g // 2::g, g // 2::g]; iy, ix = np.nonzero(d8 < q * 1.25); ry, rx = np.nonzero((d8 < q * 1.4) & (d8 > q * .8)); best = None
        for dy in range(0, s, 4):
            for dx in range(0, s, 4):
                if taken[(iy - dy) % s, (ix - dx) % s].max() > 0: continue
                cost = ((look[(ry - dy) % s, (rx - dx) % s] - look[ry, rx]) ** 2).mean() + .002 * np.random.default_rng(dy * s + dx).random()
                if best is None or cost < best[0]: best = cost, dy * g, dx * g
        assert best, ('no clean place for', x, y); py, px = np.nonzero(d < q * 1.25); w = np.clip((q * 1.25 - d[py, px]) / (q * .35), 0, 1); w = (w * w * (3 - 2 * w))[:, None]
        for i, a in enumerate(maps): clean[i][py, px] = clean[i][py, px] * (1 - w) + a[(py - best[1]) % size, (px - best[2]) % size] * w
    return clean


def resize(a, s):
    a = np.atleast_3d(a).astype(np.float32); return np.dstack([np.asarray(Image.fromarray(a[..., i]).resize((s, s), Image.BOX if s < a.shape[0] else Image.BICUBIC)) for i in range(a.shape[2])])


def levels(c, h, n, size):
    """All mip levels, top row first for reading; the game wants the bottom row first, hence the flip."""
    s = size
    while s >= 4:
        q = resize(n, s); q /= np.maximum(np.linalg.norm(q, axis=2, keepdims=True), 1e-6); yield s, gam(resize(c, s))[::-1], resize(h, s)[::-1, :, 0], q[::-1]; s //= 2


def encode(c, h, n, size):
    a, b, view = b'', b'', None
    for s, col, hei, nor in levels(c, h, n, size):
        a4, c1, nx, ny = bcn.bc4(hei), bcn.bc1(col), bcn.bc4(nor[..., 0] * .5 + .5), bcn.bc4(nor[..., 1] * .5 + .5)
        a += np.concatenate([a4, c1], 1).tobytes(); b += np.concatenate([nx, ny], 1).tobytes()
        if s == size: view = (col, hei, nor, bcn.un1(c1, s, s), bcn.un4(a4, s, s), bcn.un4(nx, s, s) * 2 - 1)
    for tiny in (2, 1): a += a[-16:]; b += b[-16:]                                    # 2 x 2 and 1 x 1 still take one block
    return a, b, view


def today(name):
    with Image.open(os.path.join(TODAY, FILES.get(name, name) + '.png')) as im: return lin(np.asarray(im.convert('RGB'), np.float32).reshape(-1, 3) / 255).mean(0)


def text(s): b = s.encode(); return struct.pack('<B', len(b)) + b


def main():
    out, size = sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 1024; names = list(SURFACES); used = {v['s'] for v in BLOCKS.values()} | {v['dry'] for v in BLOCKS.values() if 'dry' in v}; assert used == set(names), used ^ set(names)
    f = io.BytesIO(); f.write(b'AMBS' + struct.pack('<iiii', 1, size, len(names), len(BLOCKS)))

    def one(k):
        c, h, n, r = surface(k); mean = c.reshape(-1, 3).mean(0); l = c @ np.array([.3, .5, .2]) / (mean @ np.array([.3, .5, .2])); x = np.stack([np.ones(l[::4, ::4].size), l[::4, ::4].ravel(), h[::4, ::4].ravel()], 1)
        fit = np.linalg.lstsq(x, 1 - r[::4, ::4].ravel(), rcond=None)[0]; tiles, relief, _ = SURFACES[k]; a, b, v = encode(c, h, n, size)
        z = zlib.compress(a, 9), zlib.compress(b, 9)
        p = lambda u, w: 10 * np.log10(1 / max(((u - w) ** 2).mean(), 1e-9)); np.savez_compressed(os.path.join(os.path.dirname(out), 'view_' + k), c=(v[0][::-1] * 255).astype(np.uint8), h=(v[1][::-1] * 255).astype(np.uint8), n=(v[2][::-1] * 127 + 128).astype(np.uint8)) if '--view' in sys.argv else None
        print('%-22s raw %.2f MB, packed %.2f + %.2f MB, colour %.1f dB, height %.1f dB, normal %.1f dB, smooth %.2f' % (k, (len(a) + len(b)) / 2**20, len(z[0]) / 2**20, len(z[1]) / 2**20, p(v[0], v[3]), p(v[1], v[4]), p(v[2][..., 0], v[5]), 1 - r.mean()), flush=True)
        return struct.pack('<8f', tiles / 16, relief, fit[0] - MATT.get(k, 0), fit[1], *(1 / mean), fit[2]), z
    with ThreadPoolExecutor(4) as pool: done = list(pool.map(one, names))
    for head, _ in done: f.write(head)
    for k, v in BLOCKS.items():
        t = today(v.get('like', k)) * v.get('bright', 1); o = v.get('ore'); one, two = (lin(np.array(q) / 255.) for q in (o[:2] if o else ((0, 0, 0), (0, 0, 0))))
        f.write(text(k) + struct.pack('<16f', names.index(v['s']), names.index(v['dry']) if 'dry' in v else -1, v.get('vary', 0), v['sat'], *t, v.get('low', 0), *one, o[2] if o else 0, *two, o[3] if o else 0))
    for _, (a, b) in done:
        for z in (a, b): f.write(struct.pack('<i', len(z)) + z)
    open(out, 'wb').write(f.getvalue()); print('%.1f MB' % (len(f.getvalue()) / 2**20), out)


if __name__ == '__main__': main()
