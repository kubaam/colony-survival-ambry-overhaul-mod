"""What the realistic people hold: the tools and goods of jobkit.py and workclips.py on their item bones, and how real hands take them.

Everything is given in the frame of the old clips: a hand's wrist joint in the origin, x to the front, y up along the forearm, z to the right.
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen
import human
import jobkit
import workclips
from human import FPS, SIDE, from_to, part_turn, ramp, seat, unit

STEEL, IRON, ASH, OAK, LEATHER, HORN = (.23, .245, .265), (.085, .082, .080), (.30, .165, .070), (.17, .080, .032), (.075, .034, .015), (.42, .33, .20)
REST = np.array((0, -.14, .26))                                 # the wrist joint of the old bodies, right side
# tools for two hands: how far from the right hand, towards the head of the tool, the left one takes it
TWO = dict(rod=.17, pickaxe=-.21, axe=-.19, shovel=-.30, fork=-.30, hoe=-.32, musket=.26, rifle=.24, machinegun=.22, crossbow=.20, handcannon=.20)
GROUND_REST = ('pickaxe', 'axe', 'shovel', 'fork', 'hoe')       # stand beside the worker while the hands do something else
GUNS = ('musket', 'rifle', 'machinegun', 'crossbow', 'handcannon', 'pistol')
SOIL = -.925
DRAWN, STRING = .56, .125                                       # how far behind the grip the bow's string is at full draw and at rest


def kit(job):
    """[(set, right tool, left item, colour)] of a job."""
    k = jobkit.KIT.get(job); out = [('A', k[2], k[3], k[4])] if k else []; more = workclips.second(job)
    return out + ([('B', *more[:3])] if more else [])


def angle(tool):
    """Direction of the closed fingers around a tool: along its handle; guns are held by the wrist of the stock, across the barrel."""
    a = jobkit.ANGLES.get(tool, .55); return a + 1.15 if tool in GUNS else min(a, .9)


def gloved(job, side, female):
    """Where the clips of the hemp people hold things; None for every other job."""
    if job not in jobkit.GLOVES: return None
    inset = .26 - jobkit.ARM[job] + (.030 if female else .010); x, y, n = jobkit.GRIP; return np.array((x, y, -SIDE[side] * (inset + n)))


def holds(job):
    """The hands that are closed around something."""
    tool, items = kit(job)[0][1] if kit(job) else None, [q[2] for q in kit(job)]; return 'R' + ('L' if any(items) or tool in TWO or tool == 'bow' else '')


def seats(job, female, fit):
    out = {}
    for s in SIDE:
        spot = gloved(job, s, female); tool = kit(job)[0][1] if kit(job) else None; shut = s in holds(job)
        out[s] = seat(fit[s], s, 0. if spot is not None or s == 'L' or not tool else angle(tool), spot if spot is not None else human.PALM, shut)
    return out


# ---------------------------------------------------------------- shapes that the boxes of jobkit.py are too plain for
def shapes(m, kind, z):
    """Draws a tool like jobkit.right does, but forged and turned. False when jobkit has to do it."""
    a = jobkit.ANGLES.get(kind, .55); c, n = math.cos(a), math.sin(a); at = lambda u, v, w=0.: (.012 + u * c - v * n, -.150 + u * n + v * c, z + w); b = 'HandR'; tube = lambda pts, r, col, k=8: jobkit.tube(m, b, [at(*p) for p in pts], r, col, k)

    def bar(rows, col, k=4, turn_=.785):
        """A forged piece: rows of (centre u, v, half width along the row's normal, half thickness)."""
        P = np.array([q[:2] for q in rows], float); d = unit(np.gradient(P, axis=0)); s = np.stack([-d[:, 1], d[:, 0]], 1); q = np.arange(k) * 2 * math.pi / k + turn_; v, t = human.grid([[(*(p + e * w * math.cos(x) * 1.41), h * math.sin(x) * 1.41) for x in q] for p, e, (_, _, w, h) in zip(P, s, rows)], cap=(True, True)); mid = np.r_[np.repeat(P, k, 0), P[[0, -1]]]; v, t = human.outward(v, t, np.c_[mid, 0 * mid[:, 0]], True); m.raw([at(*p) for p in v], np.clip(np.multiply(col, (1 + .12 * human.speckle(v, 7))[:, None]), 0, 1), np.full(len(v), m.b.index(m.alias.get(b, b))), t)
    if kind == 'hammer':
        tube(((-.115, 0), (-.105, 0), (-.06, 0), (0, 0), (.10, 0), (.235, 0)), (.010, .0145, .0150, .0135, .0110, .0125), ASH); bar(((.215, -.070, .021, .021), (.215, -.062, .024, .024), (.215, -.040, .022, .022), (.215, -.030, .017, .017), (.215, .030, .016, .017), (.215, .062, .010, .020), (.215, .080, .003, .021)), IRON, 8, .39)
        bar(((.215, -.076, .019, .019), (.215, -.070, .021, .021)), STEEL, 8, .39)
    elif kind == 'pickaxe':
        tube(((-.42, 0), (-.41, 0), (-.36, 0), (-.20, 0), (0, 0), (.20, 0), (.355, 0)), (.012, .0185, .0165, .0145, .0145, .0155, .0195), ASH); bar(((.33, -.035, .024, .022), (.33, 0, .029, .026), (.33, .035, .024, .022)), IRON)
        for s in (-1, 1): bar([(.335 - .0125 * k * k * .85, s * (.03 + .058 * k), w, h) for k, w, h in ((0, .020, .018), (1, .017, .015), (2, .014, .012), (2.9, .009, .008), (3.6, .0025, .004 if s < 0 else .017))], STEEL)
    elif kind == 'axe':
        tube(((-.36, .012), (-.34, .008), (-.20, 0), (0, 0), (.15, .003), (.30, 0)), (.016, .0165, .0140, .0140, .0135, .0145), ASH); bar(((.27, .035, .024, .015), (.27, 0, .026, .015), (.27, -.035, .025, .011), (.268, -.075, .040, .006), (.264, -.110, .058, .0022), (.262, -.122, .062, .0005)), IRON)
    elif kind == 'saw':
        tube(((-.035, .030), (.0, .040), (.040, .030), (.045, 0), (.040, -.030), (0, -.040), (-.035, -.030), (-.045, 0), (-.035, .030)), .0105, OAK, 6); tube(((-.045, 0), (.02, 0)), .0115, OAK, 7); bar(((.030, .004, .042, .0016), (.30, .014, .030, .0013), (.44, .020, .017, .0011)), STEEL)
        for i in range(20): u = .055 + i * .019; w = -.036 + .046 * (u - .03) / .41; bar(((u, w + .004, .008, .0014), (u + .004, w - .006, .0006, .0006)), STEEL)
    elif kind == 'bow':
        q = np.linspace(-1.35, 1.35, 15); tube([(math.sin(x) * .47 / math.sin(1.35), STRING - .16 * (math.cos(x) - math.cos(1.35)) + .008 * abs(x) ** 3 * .0) for x in q], [.0045 + .0085 * (1 - (abs(x) / 1.35) ** 1.6) for x in q], OAK, 7); tube(((-.055, -.0003), (0, 0), (.055, -.0003)), (.0150, .0165, .0150), LEATHER, 9)
        for s in (-1, 1): tube(((s * .462, STRING), (s * .485, STRING - .012)), (.0065, .0040), HORN, 6)
    elif kind == 'wrench':
        bar(((-.10, 0, .015, .0055), (-.09, 0, .017, .006), (0, 0, .012, .006), (.17, 0, .013, .006), (.20, 0, .026, .0085), (.225, 0, .030, .0085)), STEEL)
        for s in (-1, 1): bar(((.220, s * .022, .009, .0085), (.250, s * .027, .009, .0080), (.275, s * .022, .006, .0070)), STEEL)
    elif kind == 'rag':
        for i, (u, v, w) in enumerate(((.0, -.052, -.026), (.012, -.060, .008), (.030, -.046, .030), (-.022, -.046, .012))): bar(((-.045 + u, v + .030, .012, .020), (u, v, .020, .030), (.050 + u, v + .006, .014, .024)), np.array((.46, .40, .30)) * (1 - .08 * i), 7)
    else: return False
    return True


def lighter(m, kind, z):
    """The cut hemp of jobkit.held with fewer leaves: a detailed person leaves less room for it."""
    g = lambda x, y, n: (jobkit.GRIP[0] + x, jobkit.WRIST + jobkit.GRIP[1] + y, z + jobkit.GRIP[2] + n)
    if kind == 'hempstalk': jobkit.hemp(m, 'HandL', g(-jobkit.HOLD, 0, 0), g(1.42 - jobkit.HOLD, 0, 0), 3, .158, flowers=8, pairs=4, sugar=(0, 1))
    elif kind == 'hempbundle':
        for i in range(3): a = i * 2.094 + .5; o = np.array((0, math.cos(a), math.sin(a))); jobkit.hemp(m, 'HandL', g(*(np.array((-.42 - .02 * i, 0, 0)) - o * .055)), g(*(np.array((.56 + .03 * i, 0, 0)) + o * .073)), 20 + i, .145, (0, .3, 1), 4, 1, (0, 0))
        for x in (-.150, -.141): jobkit.tube(m, 'HandL', [g(x, .020 * math.cos(a), .020 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 9)], .0045, (.50, .36, .16), 4)
    else: return False
    return True


def bails(m, item, z):
    """Handles that let a closed hand carry what the old bodies only touched."""
    top = dict(chest=(-.166, .060, .055), pot=(-.170, .052, .035), gear=None).get(item)
    if top: y, w, x = top; jobkit.tube(m, 'HandL', [(x - w, y, z), (x - w * .92, -.156, z), (x - w * .6, -.150, z), (x + w * .6, -.150, z), (x + w * .92, -.156, z), (x + w, y, z)], .0055, IRON, 6)


def draw(job, female):
    """[(name, vertices from the wrist, triangles, colours, bone names)] of everything the job uses."""
    out = []
    for side, sd in (('R', 1), ('L', -1)):
        z = sd * (jobkit.ARM[job] - (.030 if female else .010)) if job in jobkit.GLOVES else sd * .26
        for q, tool, item, colour in kit(job):
            kind = tool if side == 'R' else item
            if not kind: continue
            m = gen.Mesh(['HandL', 'HandR']); m.alias = {'Hand' + side: f'Item{q}{side}'}
            if side == 'R': shapes(m, kind, z) or jobkit.right(m, kind, z, 'R', colour)
            else: lighter(m, kind, z) or jobkit.left(m, kind, z, 'L', colour); bails(m, kind, z)
            v = np.array(m.p, float) - REST * (1, 1, sd); key = np.c_[(v * 4096).round(), (np.array(m.c) * 255).round()]; _, first, new = np.unique(key, axis=0, return_index=True, return_inverse=True); t = new.ravel()[np.array(m.t)]; t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])]
            out.append((kind, v[first], t, np.array(m.c, float)[first], [m.b[k] for k in np.array(m.j)[first]]))
    return out


def attach(b, job, female):
    """Puts the job's things on the item bones of a finished person."""
    seat_ = seats(job, female, b.fit)
    place = lambda v, s: np.array(b.fit[s]['wrist']) + (v - seat_[s][1]) @ seat_[s][0]
    for kind, v, t, c, bones in draw(job, female): b.out.add(kind, place(v, bones[0][-1]), t, c, [b.at[q] for q in bones])
    if kit(job) and kit(job)[0][1] == 'bow':                     # the string runs from both tips on the bow's bone to the nock on the left hand's; the arrow has its own bone
        tip = np.array([bow_point(u, STRING) for u in (.474, -.474)]); nock = np.array(human.PALM); u = np.array((0, 0, .0011)); w = np.array((.0011, 0, 0)); R, L = b.at['ItemAR'], b.at['ItemAL']
        v = np.r_[[place(p + d, 'R') for p in tip for d in (u, -u, w)], [place(nock + d, 'L') for d in (u, -u, w)]]; f = [(a + i, a + (i + 1) % 3, 6 + (i + 1) % 3) for a in (0, 3) for i in range(3)] + [(a + i, 6 + (i + 1) % 3, 6 + i) for a in (0, 3) for i in range(3)]; f = np.array(f); b.out.add('string', v, np.r_[f, f[:, ::-1]], (.50, .46, .36), [R] * 6 + [L] * 3)
        for name, v, t, c in arrow(): b.out.add(name, place(v, 'L'), t, c, b.at['ItemBL'])


def arrow():
    """An arrow that points away from the fist along the forearm, just above it."""
    a = np.arange(5) * 2 * math.pi / 5; o = np.array(human.PALM) + (.016, 0, 0); ring = lambda y, r: [o + (r * math.cos(k), -y, r * math.sin(k)) for k in a]
    v, t = human.grid([ring(y, .0032) for y in (0, .70)], cap=(True, True)); yield 'arrow', *human.outward(v, t, v * (0, 1, 0) + o * (1, 0, 1), True), np.multiply(ASH, 1.3)
    v, t = human.grid([ring(y, r) for y, r in ((.695, .005), (.71, .0075), (.75, .0004))], cap=(True, True)); yield 'arrow', *human.outward(v, t, v * (0, 1, 0) + o * (1, 0, 1), True), STEEL
    for k in (.5, 2.6, 4.7): u = np.array((math.cos(k), 0, math.sin(k))); v = np.array([o + (0, -.02, 0), o + u * .014 + (0, -.035, 0), o + u * .013 + (0, -.090, 0), o + (0, -.105, 0)]); f = np.array([(0, 1, 2), (0, 2, 3)]); yield 'arrow', np.r_[v, v], np.r_[f, f[:, ::-1] + 4], (.45, .06, .045)


def bow_point(u, v, a=jobkit.ANGLES['bow']):
    return np.array(human.PALM) + (u * math.cos(a) - v * math.sin(a), u * math.sin(a) + v * math.cos(a), 0)


# ---------------------------------------------------------------- the pose of the old clips, corrected for real hands
def grasp(G_bar, elbow, at, side, spot):
    """Pose of an old hand whose fingers close around the direction G_bar at the place `at`, with the knuckles away from the elbow."""
    x = unit(G_bar); y = unit(elbow - at); y = unit(y - x * (x * y).sum(-1, keepdims=True)); G = np.stack([x, y, np.cross(x, y)], -1); return G, at - G @ np.array(spot)


def blend(a, b, w):
    """Between two poses (rotations, places); w is the share of the second."""
    q = human.to_quat(a[0].transpose(0, 2, 1) @ b[0]); q = q * np.where(q[:, 3:] < 0, -1, 1); q[:, :3] = q[:, :3]; h = np.linalg.norm(q[:, :3], axis=1); g = np.arctan2(h, q[:, 3]) * w; axis = q[:, :3] / np.maximum(h, 1e-9)[:, None]
    return a[0] @ human.to_mat(np.c_[axis * np.sin(g)[:, None], np.cos(g)]), a[1] + (b[1] - a[1]) * w[:, None]


def soft(x, n=5):
    """Evens a series of vectors out over time."""
    k = np.arange(-2 * n, 2 * n + 1); i = np.clip(np.arange(len(x))[:, None] + k, 0, len(x) - 1); w = np.exp(-(k / n) ** 2.); return (x[i] * w[:, None]).sum(1) / w.sum()


def lean_in(old, fit, seats):
    """Real arms are shorter than those of the old bodies: the hips go along, forwards and down, until the working hand gets where it should."""
    for _ in range(3):
        need = np.zeros_like(old['Hips'][1]); B, at = old['Torso']
        for s in SIDE:
            p = fit[s]; G, q = old['Hand' + s]; way = q + G @ seats[s][1] - at - (np.array(p['shoulder']) - human.SPINE['Torso']) @ B.transpose(0, 2, 1); far = np.linalg.norm(way, axis=1); most = sum(np.linalg.norm(np.subtract(p[a], p[b])) for a, b in (('shoulder', 'elbow'), ('elbow', 'wrist'))); need += unit(way) * np.maximum(far - most * .985, 0)[:, None]
        need = soft(np.clip(need, (-.03, -.09, -.05), (.07, .012, .05)))
        for k in human.SPINE: old[k] = old[k][0], old[k][1] + need
    for s in 'RLRL':                                             # but never higher or farther than the legs allow
        p = fit[s]; G, q = old['Foot' + s]; H, at = old['Hips']; way = q + G @ np.array(p['ankle_at']) - at - H @ np.array(p['hip']); far = np.linalg.norm(way, axis=1); most = sum(np.linalg.norm(np.subtract(p[a], p[b])) for a, b in (('hip', 'knee'), ('knee', 'ankle')))
        for k in human.SPINE: old[k] = old[k][0], old[k][1] + unit(way) * np.maximum(far - most * .997, 0)[:, None]


def hook(job, female, fit, work, cooldown=0.):
    """The function human.extend() calls for each clip of a job."""
    seat_ = seats(job, female, fit); sets = kit(job); tool, item = (sets[0][1], sets[0][2]) if sets else (None, None)

    def fix(clip, old, items):
        if clip == 'bed': return seat_
        G, p = old['HandR']; p = p + old['Torso'][0] @ np.array((.045, 0, 0) if not work else (.030, 0, 0) if tool == 'handcannon' else (.02, -.09, 0)) if tool in (GUNS if not work else ('handcannon', 'fork')) else p.copy(); old['HandR'] = G, p; n = len(p); t = np.arange(n) / FPS; chest, cp = old['Torso']; left = cp + chest @ np.array((-.06, .10, -.42)); a = jobkit.ANGLES.get(tool, .55)          # a low elbow at the side
        axis, up = G @ np.array((math.cos(a), math.sin(a), 0)), G @ np.array((-math.sin(a), math.cos(a), 0)); palm = p + G @ np.array(human.PALM); shown = items['ItemAR'][1][:, 1] > -900
        if tool in GROUND_REST and not shown.all():              # the tool stands beside the worker, its head on the ground
            d = unit(np.array((-.16, -1., .10))); x = d; y = unit(np.array((1., 0, 0)) - x * x[0]); S = np.stack([x, y, np.cross(x, y)], 1); B = np.stack([(math.cos(a), math.sin(a), 0), (-math.sin(a), math.cos(a), 0), (0, 0, 1.)], 1); H = S @ B.T; head = .345 if tool == 'pickaxe' else .30; spot = np.array((.16, SOIL, .50)) - x * head
            w = ramp(np.array([np.abs(np.nonzero(shown)[0] - i).min() if shown.any() else 99 for i in range(n)], float), 0, 7); W, wp = blend((G, palm), (H[None].repeat(n, 0), np.tile(spot, (n, 1))), w); OR = G.transpose(0, 2, 1) @ W; OP = np.einsum('nji,nj->ni', G, wp - p) - np.einsum('nij,j->ni', OR, np.array(human.PALM)); OR[shown], OP[shown] = np.eye(3), 0
            items['ItemAR'] = OR, OP
        two = None; load = tool in TWO and item and work and clip == 'idle'
        if load:                                                 # what the left hand carries waits on the ground while both hands work
            have = items['ItemAL'][1][:, 1] > -900; GL, pl = old['HandL']; low = np.tile((.12, SOIL + workclips.depth(item) + .012, -.52), (n, 1)); OR = GL.transpose(0, 2, 1); OP = np.einsum('nji,nj->ni', GL, low - pl); OP[~have] = items['ItemAL'][1][~have]; OR[~have] = np.eye(3); OP[have & (tool == 'rod')] = 0, -5000, 0; items['ItemAL'] = OR, OP          # a fish is caught first
        if tool in TWO and (not item or load) and (tool in GUNS or work and clip == 'idle'):
            free = old['HandL']; two = grasp(axis, left, palm + axis * TWO[tool], 'L', human.PALM); w = shown * ramp(np.array([np.abs(np.nonzero(~shown)[0] - i).min() if (~shown).any() else 99 for i in range(n)], float), 0, 9); old['HandL'] = blend(free, two, w)
        if work and clip == 'idle':
            for s in SIDE: q = old['Foot' + s][1]; old['Foot' + s] = np.eye(3)[None].repeat(n, 0), np.tile((q[0, 0], -.84, q[0, 2]), (n, 1))          # both soles stay flat on their spots
            lean_in(old, fit, seat_)
        if two is not None:                                      # where the body is in the way of one hand, the tool with both of them moves aside
            for _ in range(5):
                _, _, w3 = human.refit(old, fit, seat_); push = {s: w3['Hand' + s] - old['Hand' + s][1] - old['Hand' + s][0] @ seat_[s][1] for s in SIDE}; move = np.where((np.linalg.norm(push['L'], axis=1) > np.linalg.norm(push['R'], axis=1))[:, None], push['L'], push['R']) * w[:, None]
                for s in SIDE: old['Hand' + s] = old['Hand' + s][0], old['Hand' + s][1] + soft(move, 2)
        if tool == 'bow':
            draw_, w, there = np.full(n, STRING), np.zeros(n), np.zeros(n, bool); late = cooldown * .90 - .15
            if clip == 'idle' and work: draw_ = np.interp(t, (0, .07, .16, 2.75, late, 99), (DRAWN, DRAWN, DRAWN + .06, STRING, DRAWN, DRAWN)); w = np.interp(t, (0, .10, .50, 2.15, 2.70, 99), (1, 1, 0, 0, 1, 1)); w = w * w * (3 - 2 * w); there = (t <= .07) | (t >= 1.75)
            string = palm + up * draw_[:, None]; old['HandL'] = blend(old['HandL'], grasp(axis, string + up + (0, -.12, 0) + chest @ np.array((0, 0, -.25)), string, 'L', human.PALM), w); GL, pl = old['HandL']; drawn = (w > .999) & ((t <= .07) | (t >= 2.70))
            nock = np.einsum('nji,nj->ni', GL, palm + up * STRING - pl) - np.array(human.PALM); nock[drawn] = 0; none = np.tile((0., -5000, 0), (n, 1)); items['ItemAL'] = np.eye(3)[None].repeat(n, 0), nock; items['ItemBL'] = np.eye(3)[None].repeat(n, 0), np.where(there[:, None], 0., none)
        return seat_
    return fix
