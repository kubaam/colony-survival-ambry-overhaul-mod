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
TEETH = {'leaf': 7, 'small': 5, 'sugar': 4}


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
    teeth = TEETH[kind]; rows = 2 * teeth + 1; along, normal = unit(along), unit(normal); side = np.cross(normal, along)
    t = np.arange(rows) / (rows - 1); angle = lift - (lift + droop) * t ** 1.4; step = size / (rows - 1)
    d = along[None] * np.cos(angle)[:, None] + normal[None] * np.sin(angle)[:, None]; nrm = -along[None] * np.sin(angle)[:, None] + normal[None] * np.cos(angle)[:, None]
    mid = np.asarray(at, float) + np.r_[np.zeros((1, 3)), np.cumsum((d[:-1] + d[1:]) / 2 * step, axis=0)]
    width = wide * (t ** .55 * (1 - t) ** .85) / (.39 ** .55 * .61 ** .85); tip = (np.arange(rows) % 2 == 1)
    edge = width * np.where(tip, 1.0, .70); forward = np.where(tip, .55 * step, 0)[:, None] * d            # teeth point to the tip of the leaflet
    roll = twist * t
    pts, uvs = [], []
    for s_, v in ((-1, 0.0), (0, .5), (1, 1.0)):
        sd = side[None] * np.cos(roll)[:, None] + nrm * np.sin(roll)[:, None] * s_
        pts.append(mid + s_ * edge[:, None] * sd + abs(s_) * (edge * fold)[:, None] * nrm + abs(s_) * forward)
        uvs.append(place(kind, t, np.full(rows, v)))
    m.add(np.stack(pts, 1).reshape(-1, 3), np.stack(uvs, 1).reshape(-1, 2), col, grid(rows, 3), both)


def fan(m, at, out, normal, size, col, fingers=7, kind='leaf'):
    """Palmate hemp leaf: leaflets spread in a plane, the middle one longest."""
    out, normal = unit(out), unit(normal); side = np.cross(normal, out); scale = (1.0, .92, .72, .46)
    for j in range(-(fingers // 2), fingers // 2 + 1):
        k = abs(j); a = j * .50 * m.r.uniform(.9, 1.1); d = out * math.cos(a) + side * math.sin(a)
        leaflet(m, at, d, normal, size * scale[k] * m.r.uniform(.93, 1.05), size * scale[k] * .135, col * m.r.uniform(.94, 1.04), kind if k < 2 else 'small' if kind == 'leaf' else kind,
                m.r.uniform(.10, .30), m.r.uniform(.55, 1.15) + .1 * k, m.r.uniform(.22, .36), m.r.uniform(-.5, .5))


def calyx(m, at, axis, r, high, col):
    """Swollen pointed bract: the unit a flower is built from."""
    axis = unit(axis); s1 = unit(np.cross(axis, (.21, .97, .13) if abs(axis[1]) < .9 else (1, 0, 0))); s2 = np.cross(axis, s1); sides = 5
    a = np.linspace(0, 2 * math.pi, sides + 1) + m.r.uniform(0, 6.3); ring = np.cos(a)[:, None] * s1 + np.sin(a)[:, None] * s2
    bend = s1 * high * m.r.uniform(-.22, .22) + s2 * high * m.r.uniform(-.22, .22)
    rows = [(0.0, .50), (.30, 1.0), (.62, .80), (1.0, .04)]
    pts = np.concatenate([np.asarray(at, float) + axis * high * h + bend * h * h + ring * r * w for h, w in rows])
    u0, v0, du = m.r.uniform(0, .70), m.r.uniform(0, .70), .28
    uv = np.concatenate([place('calyx', u0 + du * np.arange(sides + 1) / sides, np.full(sides + 1, v0 + du * (1 - h))) for h, _ in rows])
    m.add(pts, uv, col, grid(len(rows), sides + 1)[:, ::-1])


def pistil(m, at, out, size, col):
    """Curled hair: one twisting ribbon reads as a thread from every side."""
    out = unit(out); w = unit(np.cross(out, UP + m.r.uniform(-.4, .4, 3))); curl = m.r.uniform(-1.6, 1.6); pts, q, d = [], np.asarray(at, float), out
    rows = 3
    for i in range(rows):
        wd = size * .038 * (1 - .7 * i / (rows - 1)); ws = w * math.cos(i * .9) + np.cross(d, w) * math.sin(i * .9)
        pts += [q - ws * wd, q + ws * wd]; d = unit(d + (UP * .2 + w * curl) * .55); q = q + d * size / (rows - 1)
    t = np.repeat(np.arange(rows) / (rows - 1), 2)
    m.add(pts, place('pistil', t, np.tile((.15, .85), rows)), col, grid(rows, 2), True)


def cola(m, path, radius, leaf, bud, hair, dense=1.0):
    """Flower along the end of a stem: a knobbly core hidden under clusters of calyxes in a spiral, sugar leaves between them, pistils on top."""
    path = np.asarray(path, float); seg = np.linalg.norm(np.diff(path, axis=0), axis=1); length = seg.sum(); cum = np.r_[0, np.cumsum(seg)] / length
    def at(t): return np.array([np.interp(t, cum, path[:, k]) for k in range(3)])
    def body(t): return radius * (.30 + .70 * math.sin(math.pi * (.08 + .84 * t) ** .75) ** .8) * (1 - .50 * t ** 3)
    def frame(t):
        axis = unit(at(min(t + .02, 1)) - at(max(t - .02, 0))); s1 = unit(np.cross(axis, (.9, .1, .3))); return axis, s1, np.cross(axis, s1)
    rows, sides = max(6, int(length / radius * 1.6)), 9; a = np.linspace(0, 2 * math.pi, sides + 1); pts, uv = [], []
    for i in range(rows + 1):                                      # the core: never seen whole, it only closes the gaps
        t = i / rows; axis, s1, s2 = frame(t); r = body(t) * .62 * (1 if i < rows else .05) * np.r_[m.r.uniform(.8, 1.2, sides), 0]; r[-1] = r[0]
        pts.append(at(t) + axis * (radius * .25 if i == rows else 0) + (np.cos(a)[:, None] * s1 + np.sin(a)[:, None] * s2) * r[:, None]); uv.append(place('calyx', a / (2 * math.pi), np.full(sides + 1, 1 - t)))
    m.add(np.concatenate(pts), np.concatenate(uv), bud * .82, grid(rows + 1, sides + 1)[:, ::-1])
    clusters = max(6, int(length / (radius * .20) * dense))
    for i in range(clusters):
        t = (i + m.r.uniform(.1, .9)) / clusters; b0 = i * GOLDEN + m.r.uniform(-.3, .3); axis, s1, s2 = frame(t); out = s1 * math.cos(b0) + s2 * math.sin(b0); r = body(t) * m.r.uniform(.88, 1.12)
        lean = unit(out + axis * (.45 + .8 * t)); c1 = unit(np.cross(lean, axis)); c2 = np.cross(lean, c1); size = max(r, radius * .45) * m.r.uniform(.50, .62); centre = at(t) + out * r * .55
        for k in range(int(m.r.randint(3, 6))):
            b = k * GOLDEN + i; off = (c1 * math.cos(b) + c2 * math.sin(b)) * size * (.75 * (k > 0)) * m.r.uniform(.7, 1.15)
            d = unit(lean + off / size * .8); s_ = size * m.r.uniform(.75, 1.05) * (1.18 if k == 0 else 1)
            calyx(m, centre + off - d * s_ * .45, d, s_ * .50, s_ * 1.3, bud * m.r.uniform(.88, 1.06))
            for _ in range(2 if k == 0 else int(m.r.rand() < .6)):
                pistil(m, centre + off + d * s_ * .80, unit(d + m.r.uniform(-.8, .8, 3)), s_ * m.r.uniform(.9, 1.5), hair * m.r.uniform(.85, 1.08))
        if m.r.rand() < .38 and t < .95:
            sgn = m.r.uniform(-.7, .7); d = unit(out * math.cos(sgn) + np.cross(axis, out) * math.sin(sgn) + axis * m.r.uniform(.35, .8))
            leaflet(m, at(t) + out * r * .35, d, unit(axis - d * (axis @ d)), radius * m.r.uniform(1.5, 2.6) * (1.1 - .5 * t), radius * .30 * (1.1 - .4 * t), leaf * m.r.uniform(.95, 1.08), 'sugar', .15, m.r.uniform(.3, .9), .30, m.r.uniform(-.4, .4))


def curve(a, b, sag, n=7):
    """Bent line from a to b: sag pulls the middle up or down so branches rise at their ends."""
    a, b = np.asarray(a, float), np.asarray(b, float); t = np.linspace(0, 1, n)[:, None]
    return a + (b - a) * t + UP * sag * np.sin(math.pi * t) * np.linalg.norm(b - a)


def leafy(m, path, radii, leaf, t0, t1, every, size, spin):
    """Fan leaves on stalks along a stem, alternating around it."""
    path = np.asarray(path, float); seg = np.linalg.norm(np.diff(path, axis=0), axis=1); cum = np.r_[0, np.cumsum(seg)]; length = cum[-1]
    for i in range(int((t1 - t0) * length / every) + 1):
        t = t0 + (t1 - t0) * (i + m.r.uniform(.2, .8)) / max(1, int((t1 - t0) * length / every) + 1); q = np.array([np.interp(t * length, cum, path[:, k]) for k in range(3)])
        yaw = spin + i * (math.pi * .5 + .35) + m.r.uniform(-.3, .3); out = np.array((math.cos(yaw), 0, math.sin(yaw))); s_ = size * (1.05 - .45 * t) * m.r.uniform(.8, 1.15)
        tip = q + (out * .55 + UP * .40) * s_ * m.r.uniform(.45, .7); tube(m, curve(q, tip, -.08, 4), np.linspace(.0045, .003, 4), leaf * 1.05, 4)
        fan(m, tip, unit(out + UP * m.r.uniform(-.25, .2)), unit(UP + out * m.r.uniform(.1, .45)), s_, leaf * m.r.uniform(.92, 1.06), 7 if s_ > size * .78 else 5)


def plant(look, seed=7, detail=1.0):
    """Ripe plant: a bush of branches that all end in long flowers. `look` holds the tints of leaf, flower and pistils and the height in blocks."""
    m = Mesh(seed); leaf, bud, hair = (np.asarray(c, float) for c in look[:3]); tall = look[3]; stem = np.array((.93, 1.0, .80))
    base = np.array((m.r.uniform(-.03, .03), GROUND - .01, m.r.uniform(-.03, .03))); top = base + (m.r.uniform(-.05, .05), tall * .93, m.r.uniform(-.05, .05))
    trunk = curve(base, top, 0, 14) + np.c_[np.sin(np.linspace(0, 5, 14)) * .012, np.zeros(14), np.cos(np.linspace(0, 4, 14)) * .012]
    def on(t): return np.array([np.interp(t * 13, np.arange(14), trunk[:, k]) for k in range(3)])
    tube(m, trunk[:10], np.linspace(.026, .010, 14)[:10], stem, 7)
    cola(m, trunk[8:], .066, leaf, bud, hair, detail)
    leafy(m, trunk, None, leaf, .08, .66, .065 / detail, .30, m.r.uniform(0, 6.3))
    count = int(16 * detail); spin = m.r.uniform(0, 6.3)
    for i in range(count):
        t = .07 + .60 * i / (count - 1); yaw = spin + (i // 2) * (math.pi / 2 + .3) + (i % 2) * math.pi + m.r.uniform(-.3, .3); reach = (.50 - .30 * t) * m.r.uniform(.85, 1.1) * (tall / 1.4) ** .5
        a = on(t); out = np.array((math.cos(yaw), 0, math.sin(yaw))); b = a + out * reach + UP * reach * m.r.uniform(1.0, 1.4)
        path = curve(a, b, -.16, 9); tube(m, path[:6], np.linspace(.012, .006, 9)[:6], stem, 5)
        cola(m, path[4:], .044 + .012 * (1 - t), leaf, bud * m.r.uniform(.95, 1.04), hair, detail)
        leafy(m, path, None, leaf, .12, .58, .075 / detail, .24, yaw + 1.3)
    return m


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
    dark, mid, pale = np.array((.115, .270, .050)), np.array((.225, .450, .095)), np.array((.55, .68, .28))
    col = dark + (mid - dark) * (mottle * .75 + grain * .25)[..., None]
    col = col * (1 - .10 * quilt[..., None]) + (pale - col) * np.clip(vein * .85 + net * .28, 0, 1)[..., None]
    high = .55 - .42 * vein - .12 * net + .30 * (1 - quilt) * .5 + .05 * grain
    gloss = .34 + .10 * grain - .10 * vein
    if frost:                                                     # resin heads, thickest near the flower
        x = np.linspace(0, 1, w)[None]; dots = (r.rand(h, w) < .10 * (1.15 - x) * frost).astype(float)
        dots = np.asarray(Image.fromarray((dots * 255).astype('u1')).filter(ImageFilter.GaussianBlur(.7)), float) / 255 * 2.6
        dots = np.clip(dots, 0, 1); col = col * 1.10 + (np.array((.90, .93, .82)) - col * 1.10) * dots[..., None] * .85; high = high + .35 * dots; gloss = gloss + .35 * dots
    return col, high, gloss


def sheet(look):
    """The whole sheet for one strain: colour, relief and gloss."""
    r = np.random.RandomState(3); leaf, bud, hair = (np.asarray(c, float) for c in look[:3])
    col = np.zeros((SHEET, SHEET, 3)) + np.array((.15, .32, .08)); high = np.full((SHEET, SHEET), .5); gloss = np.full((SHEET, SHEET), .3)
    def put(region, c, h_, g):
        x, y, w, h = REGION[region]; col[y:y + h, x:x + w], high[y:y + h, x:x + w], gloss[y:y + h, x:x + w] = c, h_, g
    ref = np.array((.15, .32, .08)); tint = ((leaf / leaf.mean()) / (ref / ref.mean())) ** .3      # the drawn green is real hemp; the strain only shifts it
    for region, frost in (('leaf', 0), ('small', 0), ('sugar', 1.0)):
        x, y, w, h = REGION[region]; c, h_, g = blade(r, w, h, TEETH[region], frost); put(region, np.clip(c * (tint if not frost else tint * .5 + .5), 0, 1), h_, g)
    x, y, w, h = REGION['calyx']                                # flower skin: ribbed green, crowded with resin heads
    ribs = .5 + .5 * np.sin(np.linspace(0, 150, w)[None] + fractal(r, (w, h), (10, 10)) * 9); mott = fractal(r, (w, h), (14, 14))
    c = (bud * np.array((.92, .98, .66)))[None, None] * (.74 + .36 * mott[..., None]) * (1 - .12 * ribs[..., None])
    c = c + (np.array((.42, .30, .52)) - c) * np.clip(fractal(r, (w, h), (5, 5)) - .62, 0, 1)[..., None] * 1.2   # a little purple in places
    dots = np.zeros((h, w)); n = 11000; px, py = r.randint(2, w - 2, n), r.randint(2, h - 2, n); dots[py, px] = 1
    big = np.asarray(Image.fromarray((dots * 255).astype('u1')).filter(ImageFilter.GaussianBlur(1.1)), float) / 255 * 5.5; big = np.clip(big, 0, 1)
    c = c + (np.array((.90, .92, .80)) - c) * big[..., None] * .55
    put('calyx', np.clip(c, 0, 1), .45 + .10 * ribs + .45 * big, .40 + .40 * big)
    x, y, w, h = REGION['stem']                                 # fibrous stem, ridged along its length
    ridge = .5 + .5 * np.sin(np.linspace(0, 2 * math.pi * 9, w)[None] + fractal(r, (w, h), (2, 20))[..., :] * 2.5); fibre = fractal(r, (w, h), (90, 6), 3)
    c = np.array((.30, .43, .16))[None, None] * (.90 + .08 * ridge[..., None] + .14 * fibre[..., None]); c = c + (np.array((.55, .42, .30)) - c) * np.clip(fractal(r, (w, h), (3, 8)) - .60, 0, 1)[..., None] * 1.4
    put('stem', np.clip(c * (tint * .4 + .6), 0, 1), .40 + .30 * ridge + .15 * fibre, .30 + .1 * fibre)
    x, y, w, h = REGION['pistil']                               # white at the calyx, the strain's colour at the curled end
    t = np.linspace(0, 1, w)[None, :, None]; c = np.array((.96, .93, .80)) * (1 - t ** .7) + hair[None, None] * t ** .7; c = c * (.92 + .16 * fractal(r, (w, h), (40, 4), 2)[..., None])
    put('pistil', np.clip(c, 0, 1), .5, .35)
    gy, gx = np.gradient(high); s_ = 5.0; nrm = np.stack([-gx * s_, gy * s_, np.full_like(gx, 1 / 14.0)], -1); nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    return col, nrm * .5 + .5, np.stack([high, np.clip(gloss, 0, 1), np.full_like(high, .22)], -1)


def save(folder, look):
    col, nrm, hss = sheet(look)
    for name, a in (('albedo', col), ('normal', nrm), ('hss', hss)):
        Image.fromarray((np.clip(a, 0, 1) * 255).round().astype('u1')).save(f'{folder}/sheet_{name}.png')


GORILLA = ((.247, .478, .251), (.561, .698, .384), (.847, .471, .251), 1.4)

if __name__ == '__main__':
    out = sys.argv[1]; white = (np.ones(3), np.ones(3), np.ones(3), GORILLA[3])   # colour lives in the sheet; corners only vary a little
    m = plant(white); print('gorillaglue3', m.write(out + '/ambrygorillaglue3.mesh'), 'triangles by part:', {k: v for k, v in m.count.items()}); save(out, GORILLA)
