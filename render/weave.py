"""Cloth with a pattern. The game draws people with one colour per corner and no picture, so a pattern is only as sharp as the mesh: here the
finished garments are cut along the lines of their pattern, and every piece between two lines gets one yarn. Used by human.clothes_on and human.corpse."""
import math

import numpy as np

import crew
import human
import outfits
from human import SIDE, bent, normals, smooth, unit

NEAR = .0040                                                   # corners closer than this to a line lie on it: fewer slivers
SPIKE = .007                                                   # a corner further than this from the uncut cloth, in a strong posture, shows
SUNK = .0012                                                   # how far the surface may move where a corner is left out: cloth lies only millimetres over the skin and under other cloth
CHAIN = 'Torso', 'Clavicle{}1', 'Clavicle{}', 'Shoulder{}1', 'Shoulder{}2', 'Shoulder{}3', 'Shoulder{}', 'UpperArm{}1', 'UpperArm{}', 'LowerArm{}1', 'LowerArm{}2', 'LowerArm{}3', 'LowerArm{}', 'Twist1{}', 'Twist2{}', 'Hand{}1', 'Hand{}'
RINGS = [q / 4 for q in range(5, 20, 2)]                         # cuts between two of its bones, a quarter of the way from each
ARMHOLE = 4.75                                                 # where along that chain a sleeve is sewn to the trunk
STRIPED = 'shirt', 'plaid shirt', 'work shirt', 'blouse', 'top', 'jacket', 'coat', 'skirt'


class Pieces:
    """A garment as convex pieces that share their corners. Each corner knows its place on the cloth in metres: around the trunk or sleeve, and down it."""
    def __init__(s, v, t, c, j, r, moved, chain=None):
        s.v, s.c, s.j, s.r, s.moved, s.goal = list(v), list(c), list(j), list(r), moved, list(np.einsum('knij,nj->nki', moved[0][:, j], v) + moved[1][:, j].transpose(1, 0, 2)); s.own = len(s.v); s.chain = chain; s.faces = [[f.tolist(), None, 0] for f in t]

    def between(s, a, b, k, new):
        """The corner at share k of the way from a to b, the same one for both pieces at that edge."""
        if a > b: a, b, k = b, a, 1 - k
        cuts = new.setdefault((a, b), {}); q = round(k * 1e4)
        for near in cuts:
            if abs(near - q) < 3: return
        cuts[q] = len(s.v); s.v.append(s.v[a] * (1 - k) + s.v[b] * k); s.c.append(s.c[a] * (1 - k) + s.c[b] * k); s.r.append(s.r[a] * (1 - k) + s.r[b] * k); s.j.append(-1); s.goal.append(s.goal[a] * (1 - k) + s.goal[b] * k)

    def nearest(s, v, goal):
        """The bone that keeps each place nearest to its goals when the body moves. A corner can have one bone only."""
        have = np.setdiff1d(s.j[:s.own], [*s.chain[True][1:], *s.chain[False][1:]] if s.chain else []).astype(int); R, P = s.moved; far = ((np.einsum('kbij,nj->nbki', R[:, have], v) + P[:, have].transpose(1, 0, 2) - goal[:, None]) ** 2).sum((2, 3)) / len(R); return have[far.argmin(1)]

    def cut(s, line, step=None, only=None):
        """Cuts pieces where line(place) is 0, or any whole number of steps."""
        new, scalar = {}, {}
        for i, (f, at, tag) in enumerate(s.faces):
            if only is not None and tag != only: continue
            d = line(at); levels = [0.] if step is None else [n * step for n in range(math.floor(d.min() / step), math.ceil(d.max() / step) + 1)]
            for h in levels: d = np.where(np.abs(d - h) < NEAR, h, d)
            levels = [h for h in levels if d.min() < h < d.max()]
            if not levels: continue
            scalar[i] = d, levels
            for a in range(len(f)):
                b = (a + 1) % len(f)
                for h in levels:
                    if (d[a] - h) * (d[b] - h) < 0: s.between(f[a], f[b], (h - d[a]) / (d[b] - d[a]), new)
        faces = []
        for i, (f, at, tag) in enumerate(s.faces):
            d, levels = scalar.get(i, (None, ())); F, A, D = [], [], []
            for a in range(len(f)):                              # corners the neighbour has made on a common edge belong to this piece too
                b = (a + 1) % len(f); F.append(f[a]); A.append(at[a]); D.append(0 if d is None else d[a]); cuts = new.get((min(f[a], f[b]), max(f[a], f[b])))
                if not cuts: continue
                for k, n in sorted((q / 1e4 if f[a] < f[b] else 1 - q / 1e4, n) for q, n in cuts.items()):
                    e = 0 if d is None else d[a] + (d[b] - d[a]) * k; e = next((h for h in levels if abs(e - h) < 1e-3 * abs(d[b] - d[a]) + 1e-9), e); F.append(n); A.append(at[a] + (at[b] - at[a]) * k); D.append(e)
            rest = F, np.array(A), np.array(D, float)
            for h in levels:
                lo, hi = rest[2] <= h, rest[2] >= h
                if lo.sum() > 2 and (rest[2] < h).any(): faces.append([[q for q, on in zip(rest[0], lo) if on], rest[1][lo], tag])
                rest = [q for q, on in zip(rest[0], hi) if on], rest[1][hi], rest[2][hi]
            if len(rest[0]) > 2: faces.append([rest[0], rest[1], tag])
        s.faces = faces

    def island(s, middle, corners, tag, only=0, outer=False):
        """Gives the inside of a small outline around a place on the cloth its own tag; outer leaves out the inner side of a leg, which has the same places."""
        far = np.abs(np.array(corners)).max(); on = [q for q in s.faces if q[2] == only and (q[1].min(0) < middle + far).all() and (q[1].max(0) > middle - far).all() and not (outer and facing(s, q) < 0)]
        for q in on: q[2] = -9
        for a, b in zip(corners, corners[1:] + corners[:1]):
            e = np.subtract(b, a); n = np.array((-e[1], e[0])) / np.hypot(*e); line = lambda at, a=a, n=n: (at - middle - a) @ n; s.cut(line, only=-9)
            for q in s.faces:
                if q[2] == -9 and line(q[1].mean(0)) < 0: q[2] = only
        for q in s.faces:
            if q[2] == -9: q[2] = tag

    def spot(s, rnd, on):
        """A place on one of these pieces, the larger ones more often; None without pieces."""
        if not on: return None
        size = np.array([np.linalg.norm(np.cross(*(s.v[k] - s.v[f[0]] for k in f[1:3]))) for f, _, _ in on]); return on[rnd.choice(len(on), p=size / size.sum())][1].mean(0)

    def mesh(s, colour):
        """Triangles; colour(tag, middle of the piece, colours of its corners) paints a piece. Corners are shared inside a colour."""
        if len(s.v) > s.own: s.j[s.own:] = s.nearest(np.array(s.v[s.own:]), np.array(s.goal[s.own:]))
        for i, r in enumerate(s.r):
            if round(abs(r)): s.j[i] = s.chain[r > 0][round(abs(r))]
        paint, kinds, t = {}, [], []
        for f, at, tag in s.faces:
            p = np.array([s.v[q] for q in f]); col, kind = colour(tag, at.mean(0), np.array([s.c[q] for q in f]))
            for q, x in zip(f, col): paint.setdefault((q, kind), x)
            up = np.cross(p - p[0], np.roll(p, -1, 0) - p[0]).sum(0); left = list(range(len(f)))
            while len(left) > 2:                                 # the ear with the best shape first; corners in a row make none
                best = None
                for k in range(len(left)):
                    a, b, d = left[k - 1], left[k], left[(k + 1) % len(left)]; e = p[b] - p[a], p[d] - p[b], p[a] - p[d]; area = np.cross(e[0], e[1]) @ up; shape = area / max(max((q @ q) for q in e), 1e-12)
                    if best is None or shape > best[0]: best = shape, k, (a, b, d)
                t.append([f[q] for q in best[2]]); kinds.append(kind); left.pop(best[1])
        t, kinds = fewer(np.array(s.v), t, kinds, s.j, np.array(s.c) + .03); have = {}
        t = np.array([[have.setdefault((q, kind), len(have)) for q in f] for f, kind in zip(t, kinds)]); return np.array([s.v[q] for q, _ in have]), t, np.array([paint[q] for q in have]), np.array([s.j[q] for q, _ in have])


def fewer(v, t, kinds, j, tint, flat=.0025):
    """Leaves out corners that neither the shape, nor the pattern, nor the borders between two bones need: a line cuts every edge it meets, also where it runs straight."""
    t = dict(enumerate(map(tuple, t))); fans = {}
    for n, f in t.items():
        for q in f: fans.setdefault(q, set()).add(n)
    normal = lambda f: np.cross(v[f[1]] - v[f[0]], v[f[2]] - v[f[0]])
    for _ in range(3):
        for a in sorted(fans):
            fan = fans[a]; sides = {}
            for n in fan:
                for q in t[n]:
                    if q != a: sides.setdefault(q, []).append(n)
            if not fan or any(len(q) != 2 for q in sides.values()): continue          # an open edge
            turn = [q for q, (m, n) in sides.items() if kinds[m] != kinds[n]]; mixed = any(j[q] != j[a] for q in sides)
            if len(turn) not in (0, 2) or mixed and not turn: continue
            if turn:                                             # on a line of the pattern: only along it, and only where it runs straight
                b, c = turn; e = v[c] - v[b]; k = (v[a] - v[b]) @ e / max(e @ e, 1e-12)
                if j[b] != j[a] or j[c] != j[a] or not 0 < k < 1 or np.linalg.norm(v[b] + e * k - v[a]) > flat: continue
            for b in sorted(turn or sides, key=lambda q: ((v[q] - v[a]) ** 2).sum()):
                stay = [n for n in fan if b not in t[n]]; new = [tuple(b if q == a else q for q in t[n]) for n in stay]; near = {q for n in fans[b] for q in t[n]} & set(sides)
                if len(near - {b}) != 2 or not new or (np.minimum(tint[a], tint[b]) / np.maximum(tint[a], tint[b])).min() < .8: continue          # a stain fades over the corners it has
                was, now = (np.array([normal(f) for f in q]) for q in ([t[n] for n in stay], new)); size = np.linalg.norm(now, axis=1); edge = max(((v[p] - v[q]) ** 2).sum() for f in new for p in f for q in f)
                if ((was * now).sum(1) < .92 * np.linalg.norm(was, axis=1) * size).any() or (size < .05 * edge).any() or crew.gap(v[a][None], v[np.array(new)]) > SUNK: continue
                for n in fan - set(stay):
                    for q in t.pop(n): fans[q].discard(n)
                for n, f in zip(stay, new): t[n] = f; fans[b].add(n)
                fans[a] = set(); break
    return list(t.values()), [kinds[n] for n in t]


def postures(b):
    """Turn and shift of every bone in a few strong postures: arms overhead, spread and across, seated and stooping."""
    out = []
    for arm, collar, elbow, leg, knee, back in (((0, 0, 1.9), (.3, 0, .5), .9, 1.5, -1.6, .1), ((-1.4, 0, 0), (-.4, .1, 0), 1.7, .4, -.8, -.4), ((0, .7, 1.2), (0, .4, .2), .3, -.4, -.3, .3)):          # every bone turns its own way, left unlike right, or two would pass for one
        both = dict(Clavicle=np.array(collar), Shoulder=np.array(arm), UpperArm=(0, -.8, .7), LowerArm=(0, 0, elbow), Twist1=(0, .3, 0), Twist2=(0, .6, 0), Hand=(0, .3, .3), UpperLeg=(-.3, 0, leg), LowerLeg=(0, 0, knee), Foot=(0, 0, .4))
        at = {}; bend = {'Middle': (0, .2, back), 'Torso': (.1, back, .2), 'Head': (0, .5, .2), **{n + s: np.multiply(q, (sg, sg, 1 + .2 * sg)) for s, sg in SIDE.items() for n, q in both.items()}}
        for name, parent, pivot, mixed in human.joints(b.fit):
            M, o = at.get(parent, (np.eye(3), np.zeros(3))); p = M @ np.array(pivot, float) + o; q = np.multiply(bend.get(mixed[1] if mixed else name, (0, 0, 0)), mixed[2] if mixed else 1.); a = np.linalg.norm(q)
            if a: M = M @ human.turn(q / a, a)
            at[name] = M, p - M @ np.array(pivot, float)
        out.append([at[n] for n in b.order])
    return np.array([[q[0] for q in p] for p in out]), np.array([[q[1] for q in p] for p in out])


def even(b, v, t, j):
    """Takes single corners of a shirt off a bone that throws them far from their neighbours: they stand out as flaps under a raised arm. Hems and the waist under the belt stay."""
    e = np.unique(np.sort(np.r_[t[:, :2], t[:, 1:], t[:, [2, 0]]], 1), axis=0); have, own = np.unique(j, return_inverse=True); W = np.eye(len(have))[own]; many = np.bincount(e.ravel(), minlength=len(v)).clip(1)[:, None]
    for _ in range(2): W_ = np.zeros_like(W); np.add.at(W_, e[:, 0], W[e[:, 1]]); np.add.at(W_, e[:, 1], W[e[:, 0]]); W = (W + W_ / many) / 2
    R, P = postures(b); at = np.einsum('kbij,nj->nbki', R[:, have], v) + P[:, have].transpose(1, 0, 2); far = np.sqrt(((at - np.einsum('nb,nbki->nki', W, at)[:, None]) ** 2).sum((2, 3)) / len(R)); best = far.argmin(1); on = far[np.arange(len(v)), own] - far.min(1) > SPIKE
    on &= (human.at_border(t, len(v)) == 0) & (j != b.at['Middle1']); return np.where(on, have[best], j)


def around(q, n=48):
    """Length of the way around a cloud of points (x, z) for each direction, from the front, and its whole."""
    a = np.arctan2(q[:, 1], q[:, 0]); r = np.hypot(q[:, 0], q[:, 1]); e = np.linspace(-math.pi, math.pi, n + 1); mid = [np.abs((a - x + math.pi) % (2 * math.pi) - math.pi) < .16 for x in e]
    far = np.array([np.median(r[on]) if on.any() else np.nan for on in mid]); far = np.where(np.isnan(far), np.nanmedian(far), far)
    for _ in range(3): far[:-1] = (np.roll(far[:-1], 1) + 2 * far[:-1] + np.roll(far[:-1], -1)) / 4; far[-1] = far[0]
    p = np.stack([np.cos(e) * far, np.sin(e) * far], 1); go = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; return lambda x: np.interp(x, e, go), go[-1]


def ranks(b, v, t, j):
    """How far out on the chain of bones from the trunk (0) to the hands (16, left below zero) each corner hangs, evened out so that the borders between two bones run as clean rings around the shoulder; edges stay."""
    chain = {sg > 0: np.array([b.at[n.format(s)] for n in CHAIN]) for s, sg in SIDE.items()}; own = np.zeros(len(v))
    for right, bones in chain.items():
        for k, n in enumerate(bones[1:], 1): own[j == n] = k if right else -k
    r = own; edge = human.at_border(t, len(v)) > 0
    for _ in range(2): r = np.where(edge, own, smooth(r[:, None], t, 1)[:, 0])
    return r, chain


def rings(s):
    """Cuts a garment along the borders between the bones of the shoulder. Between two of them the cloth stretches when the arm rises; there every line of the pattern crosses from one clean edge to the other."""
    for q in s.faces: q[1] = np.array([(s.r[k], 0) for k in q[0]])
    for k in RINGS:
        for sg in (-1, 1): s.cut(lambda q: (q[:, 0] * sg - k) * .03)          # some 3 cm of cloth to each bone


def places(b, s, period, sleeves):
    """Where every corner of every piece lies on the cloth; whole periods fit around trunk and sleeves, so nothing shows where they close. Down a sleeve the lines are rings, around the elbow too."""
    v = np.array(s.v); r = np.array(s.r); mid = np.array([r[q[0]].mean() for q in s.faces]) * sleeves; sets = [(np.abs(mid) <= ARMHOLE, v[:, ::2] - (.02, 0), v[:, 1])]
    for n, sg in SIDE.items():                                   # the axis of a sleeve takes the elbow as a curve
        c, e, w = (np.array(b.fit[n][k]) for k in ('shoulder', 'elbow', 'wrist')); a, z = unit(e - c), unit(w - e); f = np.linspace(-.05, .05, 21)[:, None]
        axis = np.r_[[c - a * .3], e - a * (.05 - f) ** 2 / .2 + z * (.05 + f) ** 2 / .2, [w + z * .2]]; ahead = np.r_[[a], unit(a * (.05 - f) + z * (.05 + f)), [z]]; along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(axis, axis=0), axis=1))]
        far = np.einsum('nkj,kj->nk', v[:, None] - axis, ahead); k = np.argmax((far[:, :-1] > 0) & (far[:, 1:] <= 0), 1); h = np.arange(len(v)); x = (far[h, k] / (far[h, k] - far[h, k + 1]).clip(1e-6)).clip(0, 1)[:, None]; T = unit(ahead[k] * (1 - x) + ahead[k + 1] * x)
        q = v - axis[k] * (1 - x) - axis[k + 1] * x; side = unit(np.cross(T, (0, 1., 0))); sets.append((mid * sg > ARMHOLE, np.stack([(q * side).sum(1), (q * np.cross(T, side)).sum(1)], 1), along[k] * (1 - x[:, 0]) + along[k + 1] * x[:, 0]))
    for k, (on, flat, down) in enumerate(sets):            # a sleeve lies k metres and more away from the trunk, so no patch lands on both
        pieces = [f for f, o in zip(s.faces, on) if o]
        if not pieces: continue
        use = np.unique(np.concatenate([f[0] for f in pieces])); far, whole = around(flat[use]); u = far(np.arctan2(flat[:, 1], flat[:, 0])); size = max(1, round(whole / period)) * period / whole
        for f in pieces: x = u[f[0]]; f[1] = np.stack([(x - whole * np.rint((x - x[0]) / whole)) * size, down[f[0]] + 100 * k * period], 1)


def facing(s, face):
    """How squarely a piece looks away from the middle of the body."""
    p = np.array([s.v[q] for q in face[0][:]]); n = unit(np.cross(p - p[0], np.roll(p, -1, 0) - p[0]).sum(0) + 1e-15); return n @ unit(p.mean(0) * (1, 0, 1))


def yarn(c, base, new, share):
    """Another yarn with the light and shade of the cloth around it."""
    return c * (1 - share) + np.array(new) * (c.mean(1) / max(np.mean(base), 1e-4)).clip(.5, 1.6)[:, None] * share


def pattern(b, name, v, t, c, j, small=True):
    """Cuts and paints a finished garment as its materials say; small adds what is sewn or spilt on it."""
    who = b.who; has = set(who['material']) if 'material' in who else set(); names = {p[0] for p in b.parts}; a = np.array(who.get('accent', (.5, .5, .5))); base = c.mean(0); desk = outfits.read()[who['job']][0]['kind'] == 'desk'
    bears = name == 'vest' and desk or name in STRIPED and not (name == 'shirt' and desk)          # the vest of a desk is cloth and carries the pattern, the others are leather over a patterned shirt
    kind = next((k for k in ('stripes', 'bands', 'checks') if k in has), None) if bears else None; plaid = getattr(b, 'plaid', None) if name in ('shirt', 'plaid shirt') else None
    if name == 'skirt' and kind == 'bands': kind = None
    kind = kind or ('plaid' if plaid else None); sewn = 'patches' in has and name in ('shirt', 'plaid shirt', 'work shirt', 'trousers', 'dungarees', 'shorts', 'skirt', 'blouse') and not (name == 'shirt' and 'vest' in names); stitched = 'embroidery' in has and name == next((q for q in ('skirt', 'apron', 'vest', 'top') if q in names), ''); drops = {'paint': 9, 'dye': 7, 'ink': 4, 'juice': 5}; wet = [q for q in drops if q in has and name in ('apron', 'vest', *STRIPED, *(('trousers', 'dungarees', 'shorts') if q in ('paint', 'dye') else ())) and not (name == 'shirt' and 'vest' in names)]
    hem = 'trim' in has and name == 'skirt'; sewn, stitched, wet = (sewn, stitched, wet) if small else (False, False, ())
    if not (kind or sewn or stitched or wet or hem): return v, t, c, j
    if kind and small and name == 'shirt' and not plaid: q, f = bent(v, t, human.at_border(t, len(v)), int(len(v) * .45)); near = human.near_vertex(v, q); v, t, c, j = q, f, c[near], j[near]          # the lines bring corners of their own
    period = dict(stripes=.066, bands=.070, checks=.132, plaid=.125 if name == 'shirt' else .105).get(kind, .076); r, chain = ranks(b, v, t, j) if kind and name not in ('vest', 'skirt') else (np.zeros(len(v)), None)
    if chain:
        near = np.rint(np.abs(r)).astype(int); arms = np.isin(j, [*chain[True][1:], *chain[False][1:]]); j = np.where(near > 0, np.where(r > 0, chain[True][near], chain[False][near]), np.where(arms, b.at['Torso'], j))
    s = Pieces(v, t, c, j, r, postures(b), chain)
    if chain: rings(s)
    places(b, s, period, chain is not None)
    wide = dict(stripes=.34, bands=.42).get(kind, .5) * period; rnd = np.random.default_rng(sum(map(ord, name + who.get('job', '')))); inks = {}
    for on, n in ((('stripes', 'checks', 'plaid'), 0), (('bands', 'checks', 'plaid'), 1)):
        if kind in on:
            for line in (lambda q: q[:, n], lambda q: q[:, n] - wide): s.cut(line, period)
    if hem:
        edge = v[:, 1].min() + .022; s.cut(lambda q: q[:, 1] - edge)
        for q in s.faces: q[2] = 7 * (q[1][:, 1].mean() < edge)
    if stitched:                                                 # a row of diamonds
        y = v[:, 1]; mid = np.percentile(y, 2) + (.040 if name != 'top' else .030); half = .017
        for h in (-half, half): s.cut(lambda q, h=h: q[:, 1] - mid - h, only=0)
        for q in s.faces:
            if q[2] == 0 and abs(q[1][:, 1].mean() - mid) < half: q[2] = 6
        s.cut(lambda q: q[:, 0], period / 2, 6)
        for sg in (1, -1):
            for up in (1, -1): s.cut(lambda q, sg=sg, up=up: (q[:, 1] - mid) * up + sg * q[:, 0] * half / (period / 2), 2 * half, 6)
    if sewn:
        flat = np.concatenate([q[1] for q in s.faces]); lo, hi = np.percentile(flat, 6, 0), np.percentile(flat, 94, 0); on = [q for q in s.faces if facing(s, q) > .8]; busy = np.concatenate([v[human.at_border(t, len(v)) > 0], *(q[1] for q in b.parts if q[0] != name)]); put = []
        for n in range(2 if on else 0):
            for _ in range(40):                                  # a whole patch, clear of the hem, seat and fly and of pockets, belts and boots
                m = np.clip(s.spot(rnd, on), lo, hi); near = min(on, key=lambda q: np.abs(q[1].mean(0) - m).sum()); at = np.mean([s.v[k] for k in near[0]], 0)
                if np.linalg.norm(busy - at, axis=1).min() > .056 and not (name in ('shorts', 'trousers', 'dungarees') and at[1] > -.28 and (at[0] < 0 or abs(at[2]) < .08)) and all(np.linalg.norm(at - q) > .11 for q in put): put.append(at); break
            else: continue
            x, y = rnd.uniform(.026, .036), rnd.uniform(.024, .034); lean = rnd.uniform(-.004, .004); box = lambda k: [(-x - k, -y - k + lean), (x + k, -y - k - lean), (x + k, y + k - lean), (-x - k, y + k + lean)]; s.island(m, box(.004), 8, outer=True); s.island(m, box(0), 9, 8)
    for q in wet:
        on = [f for f in s.faces if f[2] == 0 and (q == 'dye' or np.mean([s.v[k][0] for k in f[0]]) > .02)]
        for n in range(drops[q] if on else 0):
            r = rnd.uniform(.006, .015) * (1.7 if q == 'dye' else 1); turn = rnd.uniform(0, 1); tag = 20 + len(inks); inks[tag] = q, n; s.island(s.spot(rnd, on), [(r * k * math.cos(e) * .9, r * k * math.sin(e)) for e, k in zip(np.arange(7) * 2 * math.pi / 7 + turn, rnd.uniform(.82, 1.1, 7))], tag)
    band = lambda x: x % period < wide

    def colour(tag, m, q):
        if tag in inks: kind_, n = inks[tag]; to = {'ink': (.015, .020, .060), 'juice': (.20, .010, .050)}.get(kind_) or outfits.SPLASHES[n % 6]; return yarn(q, base, to, .92 if kind_ != 'dye' else .75), tag
        if tag == 8: return q * .55, 8
        if tag == 9: return yarn(q * .70, base, a, .45), 9
        if tag == 7: return yarn(q, base, a, .9), 7
        if tag == 6: x = abs((m[0] / period) % 1 - .5) * 2; on = x + abs(m[1] - mid) / half < 1; return (yarn(q, base, a, .9), 7) if on else (q, 0)
        if kind == 'plaid': n = int(band(m[0])) + int(band(m[1])); main, light, dark = (np.array(x) for x in plaid); to = (main * .75 + light * .25, main, dark * .55 + main * .45)[n]; return yarn(q, base, to, 1.), n
        n = 2 * band(m[0]) if kind == 'stripes' else 2 * band(m[1]) if kind == 'bands' else int(band(m[0])) + int(band(m[1])) if kind == 'checks' else 0; return yarn(q, base, a, (0, .42, .84)[n]), n
    v, t, c, j = s.mesh(colour)
    if name == 'plaid shirt': v = human.push(v, b.solid, .004, .03); j = b.bones(v)          # so coarse that the corners on its lines must clear the skin and bend for themselves
    return v, t, c, j


def lining(b, v, t, colour, j):
    """The dark inner side of a vest, coarse, and a dark hollow behind each armhole: a raised arm must not open a way through to the other side."""
    add = lambda q, f, k, dark=.22: b.parts.append(('lining', q, f, np.tile(np.multiply(colour, dark), (len(q), 1)), k, False)); q, f = bent(smooth(v, t, 6) - normals(v, t) * .012, t, count=130); over = human.tree(v, t)

    def inside(q, f):
        """A wide triangle must not cut through the hollow of the vest: it would show or throw a shadow on it."""
        for _ in range(6):
            for a in f:
                for w in ((1 / 3, 1 / 3, 1 / 3), (.5, .5, 0), (0, .5, .5), (.5, 0, .5)):
                    p = w @ q[a]; at, n, _, _ = over.find_nearest(p.tolist()); high = (p - np.array(at)) @ np.array(n) + .004
                    if high > 0: q[a] -= np.array(n) * high
    inside(q, f)
    rings = human.borders(t); holes = [np.abs(v[ring][:, 2]).min() >= .06 for ring in rings]; far = lambda q, f: [np.min([np.linalg.norm(q[f].mean(1)[:, None] - v[ring], axis=2).min(1) for ring, h in zip(rings, holes) if h == hole] or [np.ones(len(f))], 0) for hole in (True, False)]; away = far(q, f)
    add(q, f[(away[1] > .035) | (away[1] > away[0]) & (away[1] > .015)][:, ::-1], j[human.near_vertex(v, q)])                  # not at the open edges: it would look out there
    hole, _ = far(v, t); q, f, i = human.pick(v - normals(v, t) * .003, t[(hole < .06) & (v[t][:, :, 0].min(1) > -.02)][:, ::-1])          # but the edge of the front is seen from behind past a raised arm, and the coarse lining does not reach it
    if len(f): add(q, f, j[i], .6)
    n = normals(v, t); e = np.r_[t[:, :2], t[:, 1:], t[:, [2, 0]]]; e = np.r_[e, e[:, ::-1]]; rim = np.zeros(len(v), bool); rim[np.concatenate(rings)] = True; e = e[~rim[e[:, 1]]]; back = np.zeros_like(v); np.add.at(back, e[:, 0], v[e[:, 1]] - v[e[:, 0]])
    below = human.covered(b)
    for ring, hole in zip(rings, holes):
        p, side = v[ring], np.sign(v[ring][:, 2].mean())
        if not hole:                                             # the straps stand off the shoulders: their neck side is closed down to the shirt
            top = p[:, 1] > p[:, 1].max() - .11; low = []
            for x, d in zip(p, n[ring]): at, _, _, far = below.find_nearest(x.tolist()); low.append(np.array(at) - d * .008 if far < .07 else x - d * .012)
            low = np.array(low); k = np.nonzero(top & np.roll(top, -1))[0]; k = np.stack([k, (k + 1) % len(ring)], 1); m = len(ring); f = np.concatenate([np.stack([k[:, 0], k[:, 1], k[:, 1] + m], 1), np.stack([k[:, 0], k[:, 1] + m, k[:, 0] + m], 1)]); q = np.r_[p - n[ring] * .002, low]
            if len(f): away_ = np.cross(q[f[:, 1]] - q[f[:, 0]], q[f[:, 2]] - q[f[:, 0]]); turn = (away_ * back[ring[f[:, 0]]]).sum(1).sum() > 0; q, f, i = human.pick(q, f[:, ::-1] if turn else f); add(q, f, j[np.r_[ring, ring]][i], .7)
            continue
        k = np.unique(np.linspace(0, len(ring) - 1, min(len(ring), 22)).astype(int)); p, bone = p[k], j[ring][k]; m = p.mean(0); deep = np.array((0, 0, -side)); under = p + unit(back[ring][k] + 1e-9) * .005 - n[ring][k] * .009; q, f = human.grid([p - n[ring][k] * .002, under, p + deep * .006, p + (m - p) * .25 + deep * .035, p + (m - p) * .60 + deep * .055], cap=(False, True)); at = q[:, 2] * side; inside(q, f); q[:, 2] = np.minimum(q[:, 2] * side, at + .010) * side; q[:len(k)] = p - n[ring][k] * .002; q, f = human.outward(q, f, m + deep * .3, True); f = np.r_[f, f[(f < 4 * len(k)).all(1) & (q[f][:, :, 0].min(1) > m[0] - .05)][:, ::-1]]; f = f[q[f][:, :, 1].min(1) < p[:, 1].max() - .070]          # the front wall is seen from behind too, past a raised arm; right under the strap it would cut through it. The push must not turn the hollow inside out: its middle would stick out through the sleeve
        add(q, f, np.r_[bone, bone, bone, bone, np.full(len(k) + 1, b.at['Torso'])])
