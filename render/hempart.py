"""Everything drawn for hemp: plants of every strain, the workshop, the grow box and the stockpile icons."""
import functools
import math
import numpy as np
from crops import GROUND, UP, Plant, rgb
from hemptex import uv
from eramodels import BLACK, BRASS, COPPER, CREAM, DARK, DWOOD, GLASS, IRON, Model, STEEL, TOP, WHITE, WOOD, bench

WILD = ('5d9a3c', 'b9c874', 'e8a04a', 2.05)                    # tints of leaf, flower and pistils, height of the game's own field hemp
SPREAD = (1.0, .90, .68, .40)                                  # lengths of the leaflets from the middle one outwards
PLAIN = uv('plain', .5, .5)


def store(path, p, c, f, u):
    """PLY with a place on the hemp sheet (hemptex.py) for every corner; corners without one use its plain patch."""
    p, c = np.array(p), (np.clip(np.array(c), 0, 1) * 255).round().astype(int)
    with open(path, 'w') as t:
        t.write(f'ply\nformat ascii 1.0\nelement vertex {len(p)}\nproperty float x\nproperty float y\nproperty float z\nproperty float s\nproperty float t\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\nelement face {len(f)}\nproperty list uchar uint vertex_indices\nend_header\n')
        t.writelines('%.4f %.4f %.4f %.4f %.4f %d %d %d 255\n' % (*q, *u.get(i, PLAIN), *k) for i, (q, k) in enumerate(zip(p, c))); t.writelines(f"{len(k)} {' '.join(map(str, k))}\n" for k in f)
    return sum(3 * (len(k) - 2) for k in f)


class Flora(Plant):
    """A plant whose corners lie on the hemp sheet."""
    def __init__(s, seed): super().__init__(seed); s.u = {}

    def skin(s, pts, cols, uvs, both=False):
        for ps, cs, us in ((pts, cols, uvs), (pts[::-1], [np.asarray(c) * .90 for c in cols[::-1]], uvs[::-1])) if both else ((pts, cols, uvs),):
            o = len(s.p); s.p += [np.asarray(q, float) for q in ps]; s.c += [np.clip(c, 0, 1) for c in cs]; s.f.append(list(range(o, o + len(ps)))); s.u.update({o + i: v for i, v in enumerate(us)})

    def write(s, path): return store(path, s.p, s.c, s.f, s.u)


class Solid(Model):
    """Machines that may contain plants."""
    def __init__(s): super().__init__(); s.u = {}

    def write(s, path): return store(path, s.p, s.c, s.f, s.u)


def leaflet(m, at, yaw, pitch, size, wide, col, teeth, curl=.35, both=True):
    """Serrated leaflet folded along the midrib and bending down; every tooth holds the end of a painted vein."""
    along, side = np.array((math.cos(yaw), 0, math.sin(yaw))), np.array((-math.sin(yaw), 0, math.cos(yaw))); at = np.asarray(at, float); col = np.asarray(col)
    mid = [at]
    for i in range(teeth): a = pitch - curl * (i + .5) / teeth * 1.6; mid.append(mid[-1] + (along * math.cos(a) + UP * math.sin(a)) * size / teeth)
    spine = lambda t: mid[min(int(t * teeth), teeth - 1)] + (mid[min(int(t * teeth), teeth - 1) + 1] - mid[min(int(t * teeth), teeth - 1)]) * (t * teeth - min(int(t * teeth), teeth - 1))
    width = lambda t: wide * (math.sin(math.pi * min(1, t * .93 + .05) ** .80) ** .85)
    for sg in (-1, 1):
        def edge(t, out): return spine(min(t, 1)) + side * sg * width(min(t, 1)) * out + UP * width(min(t, 1)) * .34 * out
        for i in range(teeth):
            a, b = i / teeth, (i + 1) / teeth; tip = a + 1.02 / teeth; low, high = edge(a, .74 if i else .3), edge(b, .74) if i < teeth - 1 else mid[-1]; point = edge(min(a + .78 / teeth, .97), 1.12)
            place = lambda t, s_: uv('leaf', .01 + .98 * min(t, 1), .5 + .47 * sg * s_); shade = lambda t, k: col * (.80 + .26 * t) * k
            pts = [mid[i], low, point, high, mid[i + 1]] if i < teeth - 1 else [mid[i], low, point, high]
            us = [place(a, 0), place(a, .74), place(a + .78 / teeth, 1), place(b, .74 if i < teeth - 1 else 0)] + ([place(b, 0)] if i < teeth - 1 else []); cs = [shade(a, .90), shade(a, 1), shade(b, 1.12), shade(b, 1)] + ([shade(b, .90)] if i < teeth - 1 else [])
            for tri in ((0, 2, 3, 4), (0, 1, 2)) if i < teeth - 1 else ((0, 1, 2, 3),):
                q, k, v = ([w[j] for j in tri] for w in (pts, cs, us))
                if (np.cross(q[1] - q[0], q[2] - q[0])[1] < 0): q, k, v = q[::-1], k[::-1], v[::-1]
                m.skin(q, k, v, both)


def fan(m, at, yaw, pitch, size, col, fingers=7, teeth=4, both=True):
    """Palmate hemp leaf."""
    for j in range(-(fingers // 2), fingers // 2 + 1):
        k = abs(j); leaflet(m, at, yaw + j * .46, pitch - .06 * k, size * SPREAD[k], size * SPREAD[k] * .115, np.asarray(col) * (1.03 - .05 * k) * m.r.uniform(.96, 1.04), max(2, teeth - (k + 1) // 2), m.r.uniform(.25, .55), both)


def stalk(m, a, b, r0, r1, col, sides=5, length=1.0):
    a, b = np.array(a, float), np.array(b, float); d = (b - a) / np.linalg.norm(b - a); u = np.cross(d, (1, 0, 0) if abs(d[0]) < .8 else (0, 0, 1)); u /= np.linalg.norm(u); v = np.cross(d, u); col = np.asarray(col)
    ring = lambda q, r: [q + r * (math.cos(2 * math.pi * k / sides) * u + math.sin(2 * math.pi * k / sides) * v) for k in range(sides)]; A, B = ring(a, r0), ring(b, r1)
    for k in range(sides): n = (k + 1) % sides; m.skin([A[k], A[n], B[n], B[k]], [col * .86, col * .86, col, col], [uv('stem', 0, .04 + .92 * k / sides), uv('stem', 0, .04 + .92 * (k + 1) / sides), uv('stem', length, .04 + .92 * (k + 1) / sides), uv('stem', length, .04 + .92 * k / sides)])


def lump(m, at, axis, r, high, col, seg, rows, u0, v0, sharp=.8, rough=0.0):
    """Closed drop along `axis`, widest below the middle, wrapped in flower skin of the same grain at any size; `rough` makes it knobbly."""
    du, dv = 2 * math.pi * r * 1.8, high * 2.5; bump = {(i, k): 1 + rough * m.r.uniform(-1, 1) for i in range(rows + 1) for k in range(seg)}
    axis = np.asarray(axis, float) / np.linalg.norm(axis); s1 = np.cross(axis, (1, 0, 0) if abs(axis[0]) < .8 else (0, 0, 1)); s1 /= np.linalg.norm(s1); s2 = np.cross(axis, s1); at = np.asarray(at, float); col = np.asarray(col)
    P = lambda i, k: at + axis * high * (i / rows - .28) + (math.cos(2 * math.pi * k / seg + .5 * i) * s1 + math.sin(2 * math.pi * k / seg + .5 * i) * s2) * r * bump[i, k % seg] * math.sin(math.pi * min(1, i / rows) ** sharp) ** .8
    U = lambda i, k: uv('bud', u0 + du * (k / seg + .5 * i / (2 * math.pi)), v0 + dv * (1 - i / rows)); C = lambda i: col * (.70 + .36 * (i / rows) ** .7)
    for i in range(rows):
        for k in range(seg):
            q, c, v = [P(i, k), P(i + 1, k), P(i + 1, k + 1), P(i, k + 1)], [C(i), C(i + 1), C(i + 1), C(i)], [U(i, k), U(i + 1, k), U(i + 1, k + 1), U(i, k + 1)]
            drop = 3 if i == 0 else 2 if i == rows - 1 else None
            if drop is not None: q, c, v = ([w[j] for j in range(4) if j != drop] for w in (q, c, v))
            if np.cross(q[1] - q[0], q[2] - q[0]) @ (np.mean(q, 0) - at - axis * high * (i / rows - .28)) < 0: q, c, v = q[::-1], c[::-1], v[::-1]
            m.skin(q, c, v)


def pistil(m, at, out, size, col, bend):
    """Thin curled ribbon."""
    out = np.asarray(out, float) / np.linalg.norm(out); w = np.cross(out, UP); w = w / (np.linalg.norm(w) + 1e-9); q, d = np.asarray(at, float), out; pts = [q]
    for _ in range(2): d = d + (UP * .4 + w * bend) * .8; d = d / np.linalg.norm(d); q = q + d * size / 2; pts.append(q)
    for i in range(2):
        a, b = size * .085 * (1 - i / 2.4), size * .085 * (1 - (i + 1) / 2.4); m.skin([pts[i] - w * a, pts[i] + w * a, pts[i + 1] + w * b, pts[i + 1] - w * b], [col] * 4, [uv('hair', i / 2, .1), uv('hair', i / 2, .9), uv('hair', (i + 1) / 2, .9), uv('hair', (i + 1) / 2, .1)], True)


def cola(m, low, high, r, bud, hair, leaf, knobs, hairs, sugar, seg=5):
    """Flower: a core, swollen clusters around it that break the outline, sugar leaves between them and pistils."""
    low, high = np.array(low, float), np.array(high, float); axis = high - low; body = lambda t: r * math.sin(math.pi * (.16 + .84 * t) ** .72) ** .65 + r * .05
    size = np.linalg.norm(axis); lump(m, low + axis * .28, axis, r * 1.12, size * 1.08, bud * .95, 2 * seg, 8 if size > .25 else 6, m.r.random(), 0, .78, .17)
    for k in range(knobs):                                         # pointed calyxes that break the outline
        t, a = (k + .5) / knobs * .92, k * 2.4 + m.r.uniform(-.3, .3); o = np.array((math.cos(a), 0, math.sin(a))); s_ = r * m.r.uniform(.26, .36) * (1.10 - .35 * t)
        lump(m, low + axis * t + o * body(t) * .92, o * .40 + UP, s_, s_ * 3.1, bud * m.r.uniform(.95, 1.14), 4, 3, m.r.random(), m.r.uniform(0, .7), .72)
    for k in range(sugar): t, a = .04 + .72 * k / max(1, sugar), 1.1 + k * 2.4; leaflet(m, low + axis * t + np.array((math.cos(a), 0, math.sin(a))) * body(t) * .6, a, .75, r * m.r.uniform(1.5, 2.1), r * .23, leaf * m.r.uniform(1.0, 1.25), 2, .5)
    for k in range(hairs):
        t, a = .05 + .92 * (k + .5) / hairs, k * 2.4 + .7; o = np.array((math.cos(a), .45, math.sin(a))); pistil(m, low + axis * t + np.array((math.cos(a), 0, math.sin(a))) * body(t) * 1.02, o, r * m.r.uniform(.40, .60), hair * m.r.uniform(.85, 1.1), m.r.uniform(-1, 1))


def plant(stage, look=WILD, seed=51):
    """Stage 1 seedlings, 2 leafy plants, 3 in full flower. Low strains are bushy, tall ones slender."""
    m = Flora(seed + stage); leaf, bud, hair = (rgb(c) for c in look[:3]); tall = look[3]; green = rgb('a9c06e')
    if stage == 1:
        for b in m.spots(6, .36):
            h = m.r.uniform(.17, .27); top = np.array(b) + (m.r.uniform(-.02, .02), h, m.r.uniform(-.02, .02)); stalk(m, b, top, .008, .005, green, 4); yaw = m.r.uniform(0, 6.3)
            for k in range(2): leaflet(m, np.array(b) + UP * h * .45, yaw + math.pi * k, .25, .06, .016, leaf * 1.5, 2)
            for k in range(4): fan(m, top, yaw + 1.571 * k, .55, m.r.uniform(.12, .16), leaf * m.r.uniform(1.15, 1.4), 3, 4)
        return m
    high, wide = (tall if stage == 3 else tall * .62), .42 - .05 * (tall - 1.3)
    for b in ((-.15, GROUND, -.10), (.16, GROUND, .12)) if stage == 3 else m.spots(2, .22):
        h = high * m.r.uniform(.88, 1.06); base = np.array(b); top = base + (m.r.uniform(-.04, .04), h, m.r.uniform(-.04, .04)); at = lambda t: base + (top - base) * t; spin = m.r.uniform(0, 6.3)
        for a, c in ((0, .5), (.5, 1.0)): stalk(m, at(a), at(c), .021 - .013 * a, .021 - .013 * c, green * (.85 + .2 * a), 5, 1)
        for k in range(6 if stage == 3 else 9):
            t = .15 + (.52 if stage == 3 else .80) * k / (5 if stage == 3 else 8); yaw = spin + k * 2.4; size = wide * (1.14 - .62 * t); o = np.array((math.cos(yaw), .45, math.sin(yaw))); e = at(t) + o * size * .28
            stalk(m, at(t), e, .005, .0035, green, 3, .3); fan(m, e, yaw, -.12 + .60 * t, size, leaf * (.82 + .40 * t) * m.r.uniform(.93, 1.07), 7 if k % 2 == 0 and t < .7 else 5, 3)
        if stage == 2:
            for k in range(3): fan(m, top, spin + 2.1 * k, .85, wide * .42, leaf * 1.45, 3, 3)
            continue
        cola(m, at(1) - UP * .30, at(1) + UP * .05, .080, bud, hair, leaf, 14, 11, 6)
        for k in range(4):                                         # side branches with their own flowers
            t, yaw = .36 + .115 * k, spin + 1.2 + k * 2.4; e = at(t) + np.array((math.cos(yaw), 1.15, math.sin(yaw))) * wide * (.50 - .06 * k); stalk(m, at(t), e, .008, .005, green, 3, .5); cola(m, e - UP * .02, e + UP * .15, .054, bud * m.r.uniform(.92, 1.06), hair, leaf, 5, 4, 2, 4)
    return m


def bundle():
    """The game's raw hemp: cut stalks with leaves, tied with twine."""
    m = Flora(23)
    for k in range(9):
        a, r = k * 2.4, .030 * k ** .5; x, z = r * math.cos(a), r * math.sin(a); top = np.array((x * 3.2, .24 + .05 * (k % 3), z * 3.2)); stalk(m, (x * 2.2, -.46, z * 2.2), top, .022, .012, rgb('b9c878'), 7, 2)
        for j in range(3): fan(m, top - UP * .11 * j, a + 2.1 * j, .35, .30, rgb('5d9a3c') * m.r.uniform(.85, 1.2), 7, 6)
    stalk(m, (0, -.24, 0), (0, -.15, 0), .125, .125, rgb('e0c090'), 14, .4)
    return m


def fibre():
    """Combed hemp fibre: a twisted hank."""
    m = Model()
    for s_ in range(2):
        for k in range(26):
            a, b = k * .30 + s_ * math.pi, (k + 1) * .30 + s_ * math.pi; y0, y1 = -.40 + .031 * k, -.40 + .031 * (k + 1); m.tube((.10 * math.cos(a), y0, .10 * math.sin(a)), (.10 * math.cos(b), y1, .10 * math.sin(b)), .085, .085, np.array((.80, .72, .50)) * (.86 + .14 * (k % 2)), 9)
    for k in range(14): a = k * 2.4; m.tube((.10 * math.cos(a), -.38, .10 * math.sin(a)), (.20 * math.cos(a), -.50, .20 * math.sin(a)), .016, .004, (.86, .78, .56), 5)
    m.tube((0, .24, 0), (0, .32, 0), .20, .20, (.52, .38, .20), 14)
    return m


def rosin(look):
    """Jar of live rosin with a gold tool; the paste takes a hint of the strain's colour."""
    m = Model(); gold = np.array((.96, .74, .26)) * .80 + rgb(look[1]) * .20
    m.tube((0, -.34, 0), (0, -.08, 0), .34, .34, GLASS, 26, [(.06, .05, .010, WHITE)]); m.tube((0, -.08, 0), (0, -.02, 0), .345, .345, gold, 26); m.ball((0, -.01, 0), (.30, .10, .30), gold * 1.06, 20, 8)
    for k in range(9): a, r = k * 2.4, .085 * k ** .5; m.ball((r * math.cos(a), .055 - .008 * k, r * math.sin(a)), (.075, .035, .06), gold * (.92 + .05 * (k % 4)), 9, 5)
    m.tube((.04, .04, .06), (.30, .44, .22), .022, .016, STEEL, 9); m.ball((.03, .06, .06), (.07, .045, .05), gold * 1.15, 10, 6)
    return m


def picture(key, looks):
    """Models that only exist as stockpile icons; None when the key is not about hemp."""
    if key.startswith('rosin') and key[5:] in looks: return rosin(looks[key[5:]])
    m = Solid()
    if key == 'joint':
        for dz, turn in ((-.10, .16), (.12, -.10)):
            a, b = np.array((-.42, -.20 + turn, dz)), np.array((.36, .16 - turn * .3, dz)); m.tube(a, a + (b - a) * .22, .045, .052, (.80, .62, .38), 14); m.tube(a + (b - a) * .22, b, .052, .088, (.96, .94, .87), 16)
            for t in (.42, .60, .78): m.tube(a + (b - a) * t, a + (b - a) * (t + .008), .066 + .040 * (t - .42), .066 + .040 * (t - .42), (.86, .83, .74), 16)
            m.ball(b, (.05, .085, .085), (.42, .56, .24), 12, 7)
    elif key == 'spacecake':
        for x, y, z in ((-.17, -.26, .06), (.19, -.26, -.05), (.02, -.02, 0)):
            m.box((x - .19, y - .10, z - .17), (x + .19, y + .10, z + .17), (.34, .19, .10), .03); m.box((x - .185, y + .09, z - .165), (x + .185, y + .125, z + .165), (.24, .12, .06), .015)
        for k in range(12): a, r = k * 2.4, .042 * k ** .5; m.ball((.02 + r * math.cos(a), .115, r * math.sin(a)), (.022, .014, .018), ((.45, .66, .26), (.86, .72, .46))[k % 2], 6, 4)
    elif key == 'hemptea':
        cup = (.36, .52, .36); m.tube((0, -.32, 0), (0, .08, 0), .20, .32, cup, 24, [(.92, .05, .010, CREAM)]); m.tube((0, .06, 0), (0, .085, 0), .295, .295, (.66, .68, .26), 24); m.tube((0, -.36, 0), (0, -.32, 0), .36, .40, cup, 24)
        for a, b in (((.28, .02, 0), (.43, -.03, 0)), ((.43, -.03, 0), (.40, -.18, 0)), ((.40, -.18, 0), (.23, -.21, 0))): m.tube(a, b, .032, .032, cup, 9)
        p = Flora(3); fan(p, (0, .12, .12), -1.571, .12, .30, rgb('6fb044'), 7, 6); leafy(m, p)
    elif key == 'cbdoil':
        amber = (.58, .30, .10); m.tube((0, -.44, 0), (0, .02, 0), .19, .19, amber, 22); m.tube((0, .02, 0), (0, .10, 0), .19, .09, amber, 22); m.tube((0, .10, 0), (0, .23, 0), .105, .105, BLACK, 18); m.tube((0, .23, 0), (0, .44, 0), .062, .050, (.20, .20, .22), 14)
        m.tube((0, -.34, 0), (0, -.07, 0), .195, .195, (.93, .95, .88), 22); m.box((-.09, -.225, .185), (.09, -.185, .205), (.24, .52, .26), .003); m.box((-.02, -.295, .185), (.02, -.115, .205), (.24, .52, .26), .003)
    else:
        return None
    return m


def leafy(m, p):
    """Adds a plant to a solid model."""
    o = len(m.p); m.u.update({o + i: v for i, v in p.u.items()}); m.p += [np.asarray(q, float) for q in p.p]; m.c += [np.asarray(c, float) for c in p.c]; m.f += [[i + o for i in f] for f in p.f]


def hempworkshop():
    """Workbench with a rosin press, drying flowers, jars and a tray of leaves."""
    m = Solid(); bench(m, (.60, .44, .28), (.30, .36, .26))
    for x in (-.07, .07): m.tube((x, TOP, .30), (x, .66, .30), .020, .020, STEEL, 10)                                     # press
    m.box((-.13, TOP, .18), (.13, TOP + .05, .42), DARK); m.box((-.13, .62, .20), (.13, .70, .40), (.70, .20, .15), .015); m.tube((0, .48, .30), (0, .64, .30), .045, .045, STEEL, 14)
    m.box((-.10, .30, .21), (.10, .35, .39), BRASS, .006); m.box((-.10, .40, .21), (.10, .48, .39), BRASS, .006); m.box((-.09, .35, .22), (.09, .362, .38), CREAM, .002); m.box((-.10, TOP + .05, .22), (.10, .30, .38), IRON, .01)
    for sg in (-1, 1):
        m.ball((sg * .11, .355, .30), (.028, .012, .05), (.96, .74, .26), 9, 5); m.tube((sg * .13, .66, .30), (sg * .20, .66, .30), .055, .055, WHITE, 16); m.tube((sg * .20, .66, .30), (sg * .205, .66, .30), .045, .045, BLACK, 14)
        for z, c in ((-.10, (.50, .62, .30)), (.04, (.54, .43, .64))):
            m.tube((sg * .13, TOP, z), (sg * .13, TOP + .13, z), .052, .052, c, 14); m.tube((sg * .13, TOP + .13, z), (sg * .13, TOP + .155, z), .056, .056, DWOOD, 14)
        m.tube((sg * .05, TOP, -.45), (sg * .05, .80, -.45), .016, .016, DWOOD, 8)
    m.tube((0, .78, -.47), (0, .78, .06), .014, .014, DWOOD, 8); m.tube((0, TOP, .06), (0, .80, .06), .016, .016, DWOOD, 8)
    m.box((-.22, TOP, -.42), (.22, TOP + .02, -.18), STEEL, .004)
    p = Flora(9)
    for k, z in enumerate((-.38, -.27, -.16, -.05)): stalk(p, (0, .78, z), (0, .72, z), .005, .005, rgb('b9a86a'), 3); cola(p, (0, .72, z), (0, .50, z), .056, rgb(('c9d88a', 'b09ac8')[k % 2]), rgb('f0a050'), rgb('5d9a3c'), 9, 4, 2)
    for k in range(5): fan(p, (-.12 + .06 * k, TOP + .025, -.30 + .03 * (k % 3)), k * 1.3, .10, .10, rgb('5d9a3c'), 5, 3)
    leafy(m, p)
    for z in (-.25, .20): m.box((-.20, -.33, z - .14), (.20, -.15, z + .14), WOOD, .012)
    return m


def growbox():
    """Metal cabinet with a purple lamp and flowering plants behind open frames on both long sides."""
    m = Solid(); case = (.16, .17, .20); m.box((-.40, -.5, -.46), (.40, -.40, .46), case, .012); m.box((-.40, .86, -.46), (.40, .97, .46), case, .012)
    for x in (-.37, .37):
        for z in (-.43, .43): m.box((x - .03, -.40, z - .03), (x + .03, .86, z + .03), case, .006)
    for z in (-.445, .445): m.box((-.34, -.40, z - .008), (.34, .86, z + .008), (.80, .82, .86), .002)                       # reflecting ends
    m.box((-.30, .78, -.36), (.30, .83, .36), STEEL, .008)
    for x in (-.18, 0, .18): m.box((x - .035, .755, -.33), (x + .035, .782, .33), (.93, .52, 1.0), .004)
    m.box((-.32, -.40, -.40), (.32, -.27, .40), (.24, .30, .36), .010); m.box((-.29, -.275, -.37), (.29, -.262, .37), (.25, .17, .11), .003)
    m.tube((0, .97, .25), (0, 1.02, .25), .10, .10, IRON, 16); m.tube((0, 1.02, .25), (0, 1.025, .25), .075, .075, BLACK, 14)
    for sg in (-1, 1): m.box((sg * .40, .885, -.36), (sg * .412, .945, -.14), (.10, .12, .10), .002); m.box((sg * .411, .90, -.34), (sg * .415, .93, -.22), (.45, .95, .50), .001); m.tube((sg * .40, .915, .10), (sg * .42, .915, .10), .018, .018, COPPER, 9)
    p = Flora(77); leaf, bud, hair = rgb('5d9a3c'), rgb('cfe08c'), rgb('f0a050')
    for x, z in ((-.15, -.22), (.15, -.20), (-.15, .20), (.15, .22)):
        b = np.array((x, -.262, z)); top = b + UP * p.r.uniform(.62, .78); stalk(p, b, top, .013, .006, rgb('a9c06e'), 4, 2); s_ = p.r.uniform(0, 6)
        for k in range(5): fan(p, b + (top - b) * (.15 + .12 * k), s_ + 2.4 * k, .05 + .07 * k, .21 - .016 * k, leaf * p.r.uniform(.85, 1.12), 5, 3)
        cola(p, b + (top - b) * .62, top + UP * .04, .060, bud, hair, leaf, 12, 6, 3)
    p.p = [np.clip(q, (-.40, GROUND, -.43), (.40, .74, .43)) for q in p.p]
    leafy(m, p)
    return m


def icon(m, path, size=128):
    """Stockpile picture on black: the sheet of the plants, soft normals, a key light, a rim light and a shine on the resin."""
    from PIL import Image
    n = size * 4; sheet = np.repeat(np.ones((1, 1, 3)), 1, 0) if not getattr(m, 'u', None) else SHEET(); a, e = math.radians(38), math.radians(20)
    turn = np.array(((1, 0, 0), (0, math.cos(e), -math.sin(e)), (0, math.sin(e), math.cos(e)))) @ np.array(((math.cos(a), 0, math.sin(a)), (0, 1, 0), (-math.sin(a), 0, math.cos(a))))
    q = np.array(m.p) @ turn.T; c = np.array(m.c); u = np.array([getattr(m, 'u', {}).get(i, PLAIN) for i in range(len(q))]); tris = np.array([(f[0], f[i], f[i + 1]) for f in m.f for i in range(1, len(f) - 1)])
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
        w = w[hit]; part[hit] = Z[hit]; normal = w @ soft[k]; normal /= np.linalg.norm(normal, axis=1, keepdims=True) + 1e-9; at = w @ u[t]; h, wide = sheet.shape[:2]
        paint = sheet[np.clip(((1 - at[:, 1]) * h).astype(int), 0, h - 1), (at[:, 0] % 1 * wide).astype(int) % wide]; lum = .30 + .86 * np.clip(normal @ key, 0, 1) + .30 * np.clip(1 - normal[:, 2], 0, 1) ** 2; shine = .30 * np.clip(normal @ half, 0, 1) ** 28
        im[y0:y1 + 1, x0:x1 + 1][hit] = (w @ c[t]) * paint * lum[:, None] + shine[:, None] * paint
    Image.fromarray(((im.clip(0, 1) ** (1 / 1.08)) * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS).save(path)


@functools.lru_cache(1)
def SHEET():
    from hemptex import sheet
    return np.clip(sheet()[0], 0, 1)
