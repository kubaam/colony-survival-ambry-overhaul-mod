"""Hand-built crops, bushes and saplings: crops.py <refined mesh folder>. Writes PLY files and crops.json (mesh table entries).

Every plant fills one block (ground at y = -.5). Farms hold thousands of them, so each stays below LIMIT corners.
"""
import os
import json
import math
import random
import sys

import numpy as np

LIMIT = 3300
GROUND = -.5
UP = np.array((0.0, 1.0, 0.0))


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)]) / 255


class Plant:
    def __init__(s, seed):
        s.r, s.p, s.c, s.f = random.Random(seed), [], [], []

    def face(s, pts, cols, both=False):
        if len(pts) > 4:                                       # the game reads triangles and quads only
            for i in range(1, len(pts) - 1):
                s.face([pts[0], pts[i], pts[i + 1]], [cols[0], cols[i], cols[i + 1]], both)
            return
        for ps, cs in ((pts, cols), (pts[::-1], [np.asarray(c) * .86 for c in cols[::-1]])) if both else ((pts, cols),):
            o = len(s.p)
            s.p += [tuple(q) for q in ps]; s.c += [np.clip(c, 0, 1) for c in cs]; s.f.append(list(range(o, o + len(ps))))

    def stem(s, a, b, r0, r1, c0, c1, sides=3):
        a, b = np.array(a, float), np.array(b, float)
        d = (b - a) / np.linalg.norm(b - a)
        u = np.cross(d, (1, 0, 0) if abs(d[0]) < .8 else (0, 0, 1)); u /= np.linalg.norm(u); v = np.cross(d, u)
        ring = lambda q, r: [q + r * (math.cos(2 * math.pi * k / sides) * u + math.sin(2 * math.pi * k / sides) * v) for k in range(sides)]
        A, B = ring(a, r0), ring(b, r1)
        for k in range(sides):
            n, sh = (k + 1) % sides, .85 + .15 * k / sides
            s.face([A[k], A[n], B[n], B[k]], [np.asarray(c0) * sh, np.asarray(c0) * sh, np.asarray(c1) * sh, np.asarray(c1) * sh])

    def curve(s, base, yaw, length, lean, bend, n):
        """Points of a stalk that leans and bends over towards yaw."""
        out, q, a = [np.array(base, float)], np.array(base, float), lean
        side = np.array((math.cos(yaw), 0, math.sin(yaw)))
        for _ in range(n):
            q = q + (side * math.sin(a) + UP * math.cos(a)) * length / n
            a += bend / n
            out.append(q)
        return out

    def blade(s, base, yaw, length, width, lean, bend, c0, c1, n=2, both=True):
        """Grass-like leaf: pointed, bending over, darker at the root."""
        pts = s.curve(base, yaw, length, lean, bend, n)
        w = np.array((-math.sin(yaw), 0, math.cos(yaw))) * width / 2
        for i in range(n):
            a, b = i / n, (i + 1) / n
            ka, kb = 1 - .25 * a, (1 - .25 * b) if i < n - 1 else 0
            ca, cb = np.asarray(c0) * (1 - a) + np.asarray(c1) * a, np.asarray(c0) * (1 - b) + np.asarray(c1) * b
            q = [pts[i] - w * ka, pts[i] + w * ka] + ([pts[i + 1] + w * kb, pts[i + 1] - w * kb] if kb else [pts[i + 1]])
            s.face(q, [ca, ca * .93] + ([cb * .93, cb] if kb else [cb]), both)

    def leaf(s, base, yaw, pitch, length, width, c, fold=.25, both=True):
        """Broad leaf of two halves folded along the midrib."""
        d = np.array((math.cos(yaw) * math.cos(pitch), math.sin(pitch), math.sin(yaw) * math.cos(pitch)))
        w = np.array((-math.sin(yaw), 0, math.cos(yaw)))
        n = np.cross(w, d); n = n if n[1] >= 0 else -n
        b = np.array(base, float); m = b + d * length * .45; t = b + d * length
        for sg, k in ((-1, .88), (1, 1.06)):
            e = m + w * sg * width / 2 + n * width * fold
            q, cs = [b, e, t], [np.asarray(c) * .72 * k, np.asarray(c) * k, np.asarray(c) * 1.12 * k]
            if np.cross(e - b, t - b) @ n < 0:                 # the upper side looks outwards
                q, cs = [b, t, e], [cs[0], cs[2], cs[1]]
            s.face(q, cs, both)

    def blob(s, c, r, col, seg=6, rows=3, top=1.18, low=.72, jitter=0.0):
        c, r = np.array(c, float), np.array(r if hasattr(r, '__len__') else (r, r, r), float)
        col = np.asarray(col)
        g = []
        for i in range(rows + 1):
            a = math.pi * i / rows
            g.append([c + r * (math.sin(a) * math.cos(2 * math.pi * (k + i * .5) / seg), -math.cos(a), math.sin(a) * math.sin(2 * math.pi * (k + i * .5) / seg)) * (1 + jitter * (s.r.random() - .5) if 0 < i < rows else 1) for k in range(seg)])
        sh = lambda i: low + (top - low) * i / rows
        for i in range(rows):
            for k in range(seg):
                n = (k + 1) % seg
                a, b, d, e = g[i][k], g[i][n], g[i + 1][n], g[i + 1][k]
                cs = [col * sh(i), col * sh(i), col * sh(i + 1), col * sh(i + 1)]
                if i == 0:
                    s.face([a, d, e][::-1] if False else [a, e, d], [cs[0], cs[3], cs[2]])
                elif i == rows - 1:
                    s.face([a, d, b], [cs[0], cs[2], cs[1]])
                else:
                    s.face([a, e, d, b], [cs[0], cs[3], cs[2], cs[1]])

    def spots(s, n, rad=.43, gap=.0):
        """Evenly scattered places on the ground."""
        out = []
        while len(out) < n:
            best = max(((s.r.uniform(-rad, rad), s.r.uniform(-rad, rad)) for _ in range(9)), key=lambda q: min([math.hypot(q[0] - o[0], q[1] - o[1]) for o in out] or [9]))
            out.append(best)
        return [(x, GROUND, z) for x, z in out]

    def write(s, path):
        p, c = np.array(s.p), (np.array(s.c) * 255).round().astype(int)
        if len(p) > LIMIT: print('TOO BIG', path, len(p))
        assert p[:, 1].min() > GROUND - .03, (path, p[:, 1].min())
        with open(path, 'w') as t:
            t.write(f'ply\nformat ascii 1.0\nelement vertex {len(p)}\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\n'
                    f'element face {len(s.f)}\nproperty list uchar uint vertex_indices\nend_header\n')
            t.writelines('%.4f %.4f %.4f %d %d %d 255\n' % (*q, *k) for q, k in zip(p, c))
            t.writelines(f"{len(f)} {' '.join(map(str, f))}\n" for f in s.f)
        return len(p)


def seedlings(seed, n, high, c0, c1, width=.022, blades=3):
    m = Plant(seed)
    for b in m.spots(n):
        for k in range(blades):
            m.blade(b, m.r.uniform(0, 6.3), high * m.r.uniform(.7, 1.15), width, m.r.uniform(.1, .45), m.r.uniform(.2, .9), c0, np.asarray(c1) * m.r.uniform(.9, 1.1))
    return m


def grain(seed, n, high, straw, ear, leaf, awn, droop, fat=.020, long=.17):
    """Cereal: stalks with nodes, bending leaves and ears made of rows of grains with awns."""
    m = Plant(seed)
    for b in m.spots(n):
        yaw, h = m.r.uniform(0, 6.3), high * m.r.uniform(.88, 1.10)
        tone = m.r.uniform(.90, 1.10)
        pts = m.curve(b, yaw, h, m.r.uniform(.0, .10), droop * .35, 2)
        for i in range(2):
            m.stem(pts[i], pts[i + 1], .0115 - .003 * i, .0085 - .003 * i, rgb(straw) * (.55 + .30 * i) * tone, rgb(straw) * (.85 + .20 * i) * tone)
        for k in range(2):
            m.blade(pts[0] + (pts[1] - pts[0]) * (.55 + .4 * k), m.r.uniform(0, 6.3), h * m.r.uniform(.30, .42), .036, .5, m.r.uniform(1.0, 2.0), rgb(leaf) * .75 * tone, rgb(leaf) * tone)
        spine = m.curve(pts[2], yaw, long * m.r.uniform(.9, 1.1), droop * .45, droop, 3)
        for i, (r0, r1) in enumerate(((.45, 1.05), (.80, 1.0), (.78, .30))):                  # grains: thick and thin in turns
            m.stem(spine[i], spine[i + 1], fat * r0, fat * r1, rgb(ear) * .74 * tone, rgb(ear) * 1.08 * tone)
        side = np.array((-math.sin(yaw), 0, math.cos(yaw)))
        d = spine[3] - spine[2]; d = d / np.linalg.norm(d)
        for sg in (-1, 0, 1) if awn else ():
            q = spine[1 if sg else 3]
            m.face([q - side * .003, q + side * .003, q + d * awn + side * sg * awn * .38], [rgb(ear) * .9 * tone, rgb(ear) * .9 * tone, rgb(ear) * 1.2 * tone], True)
    return m


def flower(m, c, yaw, r, col, heart, petals=5, tilt=.5):
    for k in range(petals):
        a = yaw + 2 * math.pi * k / petals
        o = np.array((math.cos(a), 0, math.sin(a))); w = np.array((-math.sin(a), 0, math.cos(a)))
        q = np.array(c) + o * r * .62 + UP * r * tilt * .5; t = np.array(c) + o * r + UP * r * tilt
        m.face([np.array(c), q + w * r * .36, t, q - w * r * .36][::-1], [np.asarray(col) * .62, np.asarray(col), np.asarray(col) * 1.18, np.asarray(col) * .94][::-1])
    h = np.array(c) + UP * r * .12
    m.face([h + np.array((math.cos(yaw + j * 1.571), 0, math.sin(yaw + j * 1.571))) * r * .24 for j in range(4)][::-1], [heart] * 4)


def flax(col):
    m = Plant(31)
    for b in m.spots(13):
        yaw, h = m.r.uniform(0, 6.3), m.r.uniform(.46, .62)
        pts = m.curve(b, yaw, h, .06, .25, 2)
        for i in range(2):
            m.stem(pts[i], pts[i + 1], .006, .0045, rgb('4c7a2c') * (.7 + .25 * i), rgb('7fae45') * (.8 + .2 * i))
        for k in range(5):
            q = pts[0] + (pts[2] - pts[0]) * (.2 + .14 * k)
            m.blade(q, yaw + k * 2.4, .085, .011, .5, .4, rgb('5a8c35'), rgb('8fc04f'), 1)
        flower(m, pts[2], yaw, .052, col, rgb('e8dc8a'))
        q = pts[1] + np.array((math.cos(yaw + 2) * .06, .12, math.sin(yaw + 2) * .06)); m.stem(pts[1], q, .004, .003, rgb('6a9a3c'), rgb('7fae45')); m.blob(q, (.011, .015, .011), rgb('86a94a'), 4, 2)
    return m


def spike(col, seed, high, n, hood):
    """Tall flower spikes: hollyhock (open cups) or wolfsbane (hoods)."""
    m = Plant(seed)
    for b in m.spots(n, .34):
        h = high * m.r.uniform(.85, 1.1); top = np.array(b) + (m.r.uniform(-.05, .05), h, m.r.uniform(-.05, .05))
        m.stem(b, top, .013, .006, rgb('3f6a2a') * .8, rgb('7aa848'))
        for k in range(6):
            a = k * 2.4; m.leaf(np.array(b) + (0, .05 + .045 * k, 0), a, .45 - .05 * k, .21 - .018 * k, .15 - .012 * k if not hood else .10, rgb('4d7f30') * m.r.uniform(.9, 1.1))
        for k in range(9 if not hood else 11):
            t = .40 + .56 * k / 10; q = np.array(b) + (top - b) * t; a = k * 2.4 + m.r.random(); r = .062 * (1.25 - t * .75)
            o = q + np.array((math.cos(a), .15, math.sin(a))) * r * .8
            if hood:
                m.blob(o, (r * .55, r * .80, r * .55), np.asarray(col) * m.r.uniform(.88, 1.1), 4, 2)
            else:
                flower(m, o, a, r, np.asarray(col) * m.r.uniform(.88, 1.12), rgb('e9d27a'), 5, .55)
    return m


def alkanet(col):
    m = Plant(41)
    for b in m.spots(6, .34):
        for k in range(5):
            m.leaf(b, k * 1.05 + m.r.random(), m.r.uniform(.25, .8), .20, .055, rgb('5d8a45') * m.r.uniform(.88, 1.1), .25, False)
        for j in range(2):
            yaw = m.r.uniform(0, 6.3); pts = m.curve(b, yaw, m.r.uniform(.36, .50), .15, .55, 2)
            for i in range(2):
                m.stem(pts[i], pts[i + 1], .008, .006, rgb('56793a'), rgb('85a85a'))
            for k in range(3):
                flower(m, pts[2] + np.array((math.cos(k * 2.1), .25 * k - .2, math.sin(k * 2.1))) * .040, k, .036, np.asarray(col) * m.r.uniform(.9, 1.12), rgb('f2f0e6'))
    return m


def hemp(stage):
    m = Plant(51 + stage)
    for b in m.spots(9 if stage == 1 else 5, .36):
        h = m.r.uniform(.24, .34) if stage == 1 else m.r.uniform(1.75, 2.25); top = np.array(b) + (m.r.uniform(-.04, .04), h, m.r.uniform(-.04, .04))
        m.stem(b, top, .006 if stage == 1 else .017, .004, rgb('4f7030'), rgb('8db455'), 4)
        tiers = 2 if stage == 1 else 8
        for k in range(tiers):
            t = (k + 1) / tiers if stage == 1 else .12 + .80 * k / tiers
            q, size = np.array(b) + (top - b) * t, (.13 if stage == 1 else .27 * (1.1 - .6 * t))
            for sg in (0, math.pi) if stage == 2 else (0,):
                yaw = k * 1.35 + sg + m.r.uniform(-.2, .2); o = q + np.array((math.cos(yaw), .25, math.sin(yaw))) * size * .35
                for j, l in ((-2, .55), (-1, .85), (0, 1.0), (1, .85), (2, .55)) if stage == 2 else ((-1, .8), (0, 1), (1, .8)):
                    m.blade(o, yaw + j * .48, size * l, size * .13, 1.15, .55, rgb('3f7327') * m.r.uniform(.9, 1.05), rgb('79ad42'), 1)
        if stage == 2:
            for k in range(3):
                m.blob(top - UP * .055 * k, (.026 + .006 * k, .036, .026 + .006 * k), rgb('9bb45a') * (1.08 - .08 * k), 5, 2)
    return m


def cotton(stage):
    m = Plant(61 + stage)
    for b in m.spots(4, .27):
        h = .48 if stage == 1 else .82; stalk = rgb('5f7a33') if stage == 1 else rgb('6b4a2c')
        top = np.array(b) + (m.r.uniform(-.05, .05), h * m.r.uniform(.9, 1.08), m.r.uniform(-.05, .05)); m.stem(b, top, .013, .006, stalk * .7, stalk, 4)
        for k in range(6):
            a, t = k * 2.4 + m.r.random(), .28 + .70 * k / 5; q = np.array(b) + (top - b) * t; e = q + np.array((math.cos(a), .55, math.sin(a))) * (.155 - .05 * t)
            m.stem(q, e, .006, .004, stalk * .85, stalk)
            m.leaf(q, a + .9, .15, .15, .13, (rgb('5c8f38') if stage == 1 else rgb('8a8a3c')) * m.r.uniform(.88, 1.1))
            if stage == 1:
                m.blob(e, (.028, .036, .028), rgb('86b04c'), 5, 3)
            else:
                for j in range(3):                             # burst boll: dry husk and three tufts
                    u = np.array((math.cos(a + j * 2.1), 0, math.sin(a + j * 2.1)))
                    m.face([e - UP * .016, e + u * .050 + UP * .002 + np.cross(UP, u) * .014, e + u * .062 + UP * .020, e + u * .050 + UP * .002 - np.cross(UP, u) * .014], [rgb('5a3c22')] * 4)
                    m.blob(e + u * .024 + UP * .022, (.029, .031, .029), rgb('f4f1e8') * m.r.uniform(.95, 1.02), 4, 2, 1.04, .82)
    return m


def cabbage(stage):
    m = Plant(71 + stage)
    for b in m.spots(6, .34) if stage == 1 else [(-.24, GROUND, -.24), (.25, GROUND, -.20), (-.21, GROUND, .25), (.24, GROUND, .24)]:
        s_ = .11 if stage == 1 else .235
        for ring, (n, pitch, size) in enumerate(((6, .12, 1.0), (5, .55, .85)) if stage == 1 else ((7, .10, 1.0), (7, .48, .92), (6, .90, .80))):
            for k in range(n):
                a = 2 * math.pi * (k + ring * .5) / n + m.r.uniform(-.1, .1)
                col = (rgb('4e8a4a'), rgb('6ba85a'), rgb('93c874'))[ring + (1 if stage == 1 else 0)] * m.r.uniform(.93, 1.07)
                m.leaf(np.array(b) + (0, .012, 0), a, pitch, s_ * size, s_ * size * .95, col, .22)
        if stage == 2:
            m.blob(np.array(b) + (0, .105, 0), (.108, .098, .108), rgb('a9d685'), 8, 5, 1.12, .66, .05)
            for k in range(3):
                a = k * 2.1; m.leaf(np.array(b) + np.array((math.cos(a) * .085, .10, math.sin(a) * .085)), a + math.pi, 1.0, .16, .13, rgb('bfe39a'), .3)
    return m


def bush():
    """Berry bush: woody stems, dark heart, outward leaves and bunches of berries within a picker's reach."""
    m = Plant(81)
    lobes = [((0, .30, 0), .38), ((-.20, .06, .16), .30), ((.21, .05, .14), .30), ((.02, .02, -.22), .31), ((-.05, .12, .26), .24)]
    for k in range(5):
        a = k * 1.26; m.stem((math.cos(a) * .05, GROUND, math.sin(a) * .05), (math.cos(a) * .22, .0, math.sin(a) * .22), .024, .014, rgb('4a2f1d'), rgb('6b482c'), 4)
    for c, r in lobes:
        m.blob(c, r * .86, rgb('24481c'), 8, 5, 1.15, .6, .12)
    n = 0
    while n < 250:
        c, r = lobes[n % 5] if n % 2 else lobes[0]
        z = m.r.uniform(-.55, 1); a = m.r.uniform(0, 6.3); o = np.array((math.sqrt(1 - z * z) * math.cos(a), z, math.sqrt(1 - z * z) * math.sin(a)))
        q = np.array(c) + o * r * m.r.uniform(.86, 1.0)
        n += 1
        if any(np.linalg.norm(q - np.array(c2)) < r2 * .80 for c2, r2 in lobes) or max(abs(q[0]), abs(q[2])) > .49:
            continue
        m.leaf(q, a + m.r.uniform(-.5, .5), .75 * z + m.r.uniform(-.25, .35), .115, .075, rgb('4f8f2f') * (.78 + .32 * (q[1] + .3)) * m.r.uniform(.88, 1.14), .22, False)
        if n % 6 == 0:
            for j in range(3):
                t = m.r.uniform(0, 6.3); m.blob(q + o * .025 + np.array((math.cos(t) * .018, -.012 * j, math.sin(t) * .022)), .025, rgb('c21f35') * m.r.uniform(.85, 1.2), 4, 2, 1.35, .7)
    return m


def sapling(leaf, conifer):
    m = Plant(91)
    top = np.array((.01, .22, .0)); m.stem((0, GROUND, 0), (.015, -.14, .01), .024, .016, rgb('4d2c14'), rgb('7a4d28'), 5); m.stem((.015, -.14, .01), top, .016, .007, rgb('7a4d28'), rgb('8a6034'), 5)
    for k in range(3):                                         # little mound of earth
        m.leaf((0, GROUND + .004, 0), k * 2.1, .06, .13, .16, rgb('54361f'), .05, False)
    if conifer:
        for t in range(6):
            y, r = -.30 + t * .095, .215 - .030 * t
            for k in range(9):
                m.leaf((0, y + .05, 0), k * .698 + t * .35, -.22, r, .085 - .006 * t, leaf * m.r.uniform(.8, 1.15) * (.8 + .06 * t), .2)
        return m
    tips = []
    for k in range(6):
        a, y = k * 2.4, -.16 + .055 * k; q = np.array((.01, y, .005)); e = q + np.array((math.cos(a), .75, math.sin(a))) * (.17 - .015 * k); m.stem(q, e, .008, .004, rgb('7a4d28'), rgb('8a6034')); tips += [e, (q + e) / 2]
    for e in tips + [top]:
        for k in range(8):
            a = m.r.uniform(0, 6.3); m.leaf(e, a, m.r.uniform(-.3, .9), .105, .060, leaf * m.r.uniform(.78, 1.2), .22)
    return m


def wisteria(bloom):
    m = Plant(101)
    wood = rgb('8a6540')
    for q, w in (((-.38, 0), (.02, .40)), ((.38, 0), (.02, .40)), ((0, -.38), (.40, .02)), ((0, .38), (.40, .02))):
        for i in range(4):                                     # planter of four boards a side
            y0, y1 = GROUND + .01 + i * .155, GROUND + .155 + i * .155; x, z = q; hx, hz = w; c = wood * m.r.uniform(.82, 1.1)
            V = [np.array((x + a * hx, y, z + b * hz)) for y in (y0, y1) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            for f, k in (((0, 3, 2, 1), .5), ((4, 7, 6, 5), 1.1), ((0, 1, 5, 4), .9), ((1, 2, 6, 5), 1), ((2, 3, 7, 6), .95), ((3, 0, 4, 7), .88)):
                m.face([V[j] for j in f][::-1], [c * k * .9, c * k, c * k, c * k * .92])
    m.face([(-.37, .07, -.37), (-.37, .07, .37), (.37, .07, .37), (.37, .07, -.37)], [rgb('3d2817')] * 4)
    for j, (r, ph) in enumerate(((.045, 0), (.032, 2.2))):     # two trunks winding around each other
        prev = None
        for i in range(9):
            a = ph + i * .75; q = np.array((math.cos(a) * .05, .05 + i * .20, math.sin(a) * .05))
            if prev is not None:
                m.stem(prev, q, r * (1 - .05 * i), r * (1 - .05 * (i + 1)), rgb('6e5238'), rgb('82644a'), 5)
            prev = q
    for k in range(9):
        a = k * .698; e = np.array((math.cos(a) * .34, 1.72 + .14 * (k % 2), math.sin(a) * .34)); m.stem((0, 1.55, 0), e, .016, .008, rgb('6e5238'), rgb('82644a'))
    m.blob((0, 1.98, 0), (.36, .30, .36), rgb('3f6e2c'), 8, 5, 1.2, .65, .15)
    for k in range(120):
        z = m.r.uniform(-.5, 1); a = m.r.uniform(0, 6.3); h = math.sqrt(1 - z * z); q = np.array((h * math.cos(a) * .39, 1.98 + z * .34, h * math.sin(a) * .39)); m.leaf(q, a + m.r.uniform(-.4, .4), z * .7 - .25, .15, .062, rgb('6da043') * m.r.uniform(.82, 1.18), .2, False)
    for k in range(13) if bloom else ():
        a, r = k * 2.4, .12 + .25 * ((k * 7) % 13) / 13; x, z = math.cos(a) * r, math.sin(a) * r; y = 1.76 - .05 * (k % 3)
        for i in range(5):                                     # hanging bunches, paler towards the tip
            s_ = .050 * (1 - .15 * i); m.blob((x, y - i * .068, z), (s_, .044, s_), (rgb('8d5fc4') * (1 - i / 5) + rgb('cdb4ee') * i / 5) * m.r.uniform(.92, 1.08), 5, 2)
    return m


def tree(leaves, log, tint):
    """The forester's tree as the same cubes the world shows (four logs, a ring of leaves and a tip), each face coloured from the
    block's own texture, so that nothing changes when the model replaces the blocks. `tint` colours the grey leaf texture."""
    from pathlib import Path
    from PIL import Image
    n, m = 26, Plant(111)
    folder = Path(__file__).resolve().parent.parent / 'mod/AmbryColonists/textures/albedo'
    skin = {}
    for kind, name in (('leaf', leaves), ('log', log)):
        small = np.asarray(Image.open(folder / f'{name}.png').convert('RGB').resize((n + 1, n + 1), Image.LANCZOS), float) / 255
        skin[kind] = small if kind == 'log' or tint is None else (small ** 2.2 * rgb(tint) ** 2.2) ** (1 / 2.2)
    blocks = {(0, y, 0): 'log' for y in range(4)} | {(x, 3, z): 'leaf' for x in (-1, 0, 1) for z in (-1, 0, 1) if x or z} | {(0, 4, 0): 'leaf'}
    for (x, y, z), kind in blocks.items():
        for axis in range(3):
            for sign in (-1, 1):
                step = [0, 0, 0]; step[axis] = sign
                if (x + step[0], y + step[1], z + step[2]) in blocks: continue
                normal = np.array(step, float)
                up = np.array((0, 1, 0), float) if axis != 1 else np.array((1, 0, 0), float)
                right = np.cross(up, normal)
                corner = np.array((x, y + .5, z)) + normal * .5 - right * .5 - up * .5
                o = len(m.p)                                               # shared corners: colours blend, the file stays small
                for b in range(n + 1):
                    for a in range(n + 1):
                        m.p.append(tuple(corner + right * a / n + up * b / n)); m.c.append(skin[kind][n - b, a])
                m.f += [[o + b * (n + 1) + a, o + b * (n + 1) + a + 1, o + (b + 1) * (n + 1) + a + 1, o + (b + 1) * (n + 1) + a] for b in range(n) for a in range(n)]
    return m


def main(out):
    G, table, sizes = 'gamedata/meshes/', {}, {}

    def put(key, name, plant):
        sizes[name] = plant.write(f'{out}/{name}.ply'); table[G + key] = f'{name}.ply'
    put('wheatstage1.glb', 'crop_wheat1', seedlings(1, 18, .19, rgb('4c7a26'), rgb('8cc04a'), .034))
    put('wheatstage2.glb', 'crop_wheat2', grain(2, 12, .74, '7fa83f', '9ab84e', '6f9f3a', .05, .25, .023, .16))
    put('wheatstage3.glb', 'crop_wheat3', grain(3, 12, .92, 'd6ab4a', 'e2b24a', 'c9a24c', .10, .75, .031, .20))
    put('barleystage1.glb', 'crop_barley1', seedlings(4, 18, .17, rgb('57782c'), rgb('a0b84e'), .034))
    put('barleystage2.glb', 'crop_barley2', grain(5, 12, .78, 'c9ad62', 'd9be74', 'b7a058', .21, 1.25, .026, .18))
    put('flaxstage1.ply|#ff0000->#8fc847', 'crop_flower1', seedlings(6, 16, .15, rgb('4e7d30'), rgb('8fc847'), .026))
    for colour, name, plant in (('7e48ed', 'crop_flax', flax), ('446bc8', 'crop_alkanet', alkanet), ('850f18', 'crop_hollyhock', lambda c: spike(c * 1.45, 33, 1.05, 4, False)), ('ecdc02', 'crop_wolfsbane', lambda c: spike(c, 34, .88, 6, True))):
        put(f'flaxstage2.ply|#ff0000->#8fc847,#00ff00->#{colour}', name, plant(rgb(colour)))
    put('hempstage1.ply', 'crop_hemp1', hemp(1)); put('hempstage2.ply', 'crop_hemp2', hemp(2))
    put('cottonstage1.ply', 'crop_cotton1', cotton(1)); put('cottonstage2.ply', 'crop_cotton2', cotton(2))
    put('cabbagestage1.ply', 'crop_cabbage1', cabbage(1)); put('cabbagestage2.ply', 'crop_cabbage2', cabbage(2))
    put('berrybush.glb', 'crop_berrybush', bush())
    put('wisteriaplant.ply', 'crop_wisteria', wisteria(True)); put('wisteriaplantempty.ply', 'crop_wisteria0', wisteria(False))
    for colour in ('0e6306', 'cbd441', 'c974a7', 'ba762c', '9bd34b', '601728', '4b771c', '0a4f04'):
        put(f'sapling.ply|#ff0000->#542909,#00ff00->#{colour}', f'crop_sapling_{colour}', sapling(rgb(colour) * (1.35 if colour in ('0e6306', '0a4f04', '601728') else 1), colour == '0a4f04'))
    import os
    trees = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'trees'); os.makedirs(trees, exist_ok=True)
    global GROUND, LIMIT
    GROUND, LIMIT = 0, 40000
    for name, skin, tint in (('leavestemperate', 'leavesTemperate', None), ('leavestaiga', 'leavesTaiga', None), ('leavesfallorange', 'leavesgeneric', 'ba762c'), ('leavesfallred', 'leavesgeneric', '601728'),
                             ('leavesfallyellow', 'leavesgeneric', 'cbd441'), ('leavesgreendark', 'leavesgeneric', '4b771c'), ('leavesgreenlight', 'leavesgeneric', '9bd34b'), ('cherryblossom', 'cherryblossom', None)):
        sizes[name] = tree(skin, 'logTaiga' if name == 'leavestaiga' else 'logTemperate', tint).write(f'{trees}/{name}.ply')
    json.dump(table, open(f'{out}/table_crops.json', 'w'), indent=1)
    print(len(sizes), 'plants', sizes)


main(sys.argv[1])
