"""Realistic worker: one seamless MakeHuman body, worn clothes and a skeleton with in-between bones that every existing clip can drive.

  blender -b --python human.py -- model ASSETS OUT.glb ... builds the people of PEOPLE that OUT is named after (hempfarmer_m1, hempfarmer_f1 ...) with their things, their bodies for the ragdoll (OUT_dead.glb) and OUT.json, the girth of the trunk
  blender -b --python human.py -- skeleton ASSETS          measures the body of each sex; every person of that sex gets its joints, so they all share their clips (skeleton.json)
  python human.py clip male|female CLIP.glb NEW.glb        refits an existing clip to that skeleton; crew.py does it for the jobs, with their tools
  python human.py check OUT.glb                            shows that the importer keeps the normals

ASSETS is a copy of MPFB 2.0.18 data, all of it CC0. Stated in the file itself or in its asset pack:
  base.obj                                                 MakeHuman base mesh hm08 with its joint and helper groups, Data Collection AB, J. Palmius, J. Hauquier
  rigs/standard/weights.game_engine.json                   MakeHuman weights
  clothes/male_casualsuit01, skins/middleage_caucasian_male, skins/old_caucasian_male     pack makehuman_system_assets
  skins/young_caucasian_female, skins/young_african_female, skins/young_asian_female     pack makehuman_system_assets, CC0 stated in each .mhmat
  clothes/toigo_ankle_boots_male                           pack shoes01, author Toigo
Without a note in the file, but declared CC0 by MakeHuman (static.makehumancommunity.org, "What changed regarding the license in 2020?"):
  targets/*                                                body and face shapes of the same base mesh
Hat, hair, beard, eyes, glove cuffs, belt, buttons, rolled cuffs, tools and all women's clothes and hair are made here.

The importer moves vertices into the space of their bone and only then computes normals, so a triangle over two bones gets a wrong one.
Here every bone of the mesh file sits at the origin; the clip carries the joint positions instead.
"""
import gzip
import json
import math
import os
import re
import struct
import sys
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb

FPS = 24
SIDE = {'L': -1, 'R': 1}
ITEMS = ['ItemAL', 'ItemAR', 'ItemBL', 'ItemBR']
SPINE = {'Hips': (0, 0, 0), 'Middle': (0, .15, 0), 'Torso': (0, .30, 0), 'Head': (0, .675, 0)}
GRADE = np.array((.66, .80, 1.10))                              # the game's daylight is warm and bright: linear colours are written multiplied by this
SKELETON = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'skeleton.json')


# ---------------------------------------------------------------- skeleton
def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def basis(u, h):
    h = unit(h - u * (u * h).sum(-1, keepdims=True))
    return np.stack([u, h, np.cross(u, h)], -1)


def T(m):
    return np.swapaxes(m, -1, -2)


def to_quat(m):
    """Matrices to continuous (x, y, z, w) quaternions."""
    m = m.reshape(-1, 3, 3); d = np.stack([m[:, 0, 0], m[:, 1, 1], m[:, 2, 2]], 1); s = d.sum(1)
    k = np.argmax(np.c_[d, s], 1); q = np.zeros((len(m), 4)); n = np.arange(len(m))
    for i in range(3):
        a, b, r = i, (i + 1) % 3, n[k == i]; c = 3 - a - b
        q[r, a] = 1 + 2 * d[r, a] - s[r]; q[r, b] = m[r, b, a] + m[r, a, b]; q[r, c] = m[r, c, a] + m[r, a, c]; q[r, 3] = m[r, c, b] - m[r, b, c]
    r = n[k == 3]; q[r] = np.stack([m[r, 2, 1] - m[r, 1, 2], m[r, 0, 2] - m[r, 2, 0], m[r, 1, 0] - m[r, 0, 1], 1 + s[r]], 1)
    q = unit(q); flip = np.r_[1, np.cumprod(np.where((q[1:] * q[:-1]).sum(1) < 0, -1, 1))]
    return q * flip[:, None]


def to_mat(q):
    x, y, z, w = np.moveaxis(unit(np.asarray(q, float)), -1, 0)
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                     2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1).reshape(*x.shape, 3, 3)


def part_turn(m, t, axis=None):
    """The fraction t of a rotation, or of its twist around an axis."""
    q = to_quat(m); q = q * np.where(q[:, 3:] < 0, -1, 1)
    if axis is not None: q = np.c_[(q[:, :3] @ axis)[:, None] * axis, q[:, 3]]
    q = unit(q); a = np.arctan2(np.linalg.norm(q[:, :3], axis=1), q[:, 3]) * t; n = q[:, :3] / np.maximum(np.linalg.norm(q[:, :3], axis=1), 1e-9)[:, None]
    return to_mat(np.c_[n * np.sin(a)[:, None], np.cos(a)])


def from_to(a, b):
    return to_mat(np.c_[np.cross(a, b), 1 + b @ a])


def joints(fit):
    """[(name, parent, pivot, (from, to, share) or None)]; pivots are places on the resting body.

    Exactly 64 bones: the client finds a bone in its picture of the animation by (2 * bone + .5) / (2 * bones) as a 16-bit float. With 70 that was
    a little off, the filter mixed in the next bone, and a hidden thing 5000 m away threw the thing beside it out of the hand."""
    out = [('Hips', None, SPINE['Hips'], None)]

    def chain(a, b, pivot, n):
        out.extend((f'{b}{k}', a, pivot, (a, b, k / (n + 1))) for k in range(1, n + 1)); out.append((b, a, pivot, None))
    chain('Hips', 'Middle', SPINE['Middle'], 1); chain('Middle', 'Torso', SPINE['Torso'], 1); chain('Torso', 'Head', SPINE['Head'], 3)
    for s in SIDE:
        p = fit[s]
        chain('Torso', 'Clavicle' + s, p['clavicle'], 1); chain('Clavicle' + s, 'Shoulder' + s, p['shoulder'], 3); chain('Shoulder' + s, 'UpperArm' + s, p['shoulder'], 1); chain('UpperArm' + s, 'LowerArm' + s, p['elbow'], 3)
        out.extend((f'Twist{k}{s}', 'LowerArm' + s, p['wrist'], None) for k in (1, 2)); chain('Twist2' + s, 'Hand' + s, p['wrist'], 1)
        chain('Hips', 'UpperLeg' + s, p['hip'], 4); chain('UpperLeg' + s, 'LowerLeg' + s, p['knee'], 2); chain('LowerLeg' + s, 'Foot' + s, p['ankle'], 0)
    out += [('Lids', 'Head', (fit['R']['eye'][0], fit['R']['eye'][1], 0), None)] + [(q, 'Hand' + q[-1], (0, 0, 0), None) for q in ITEMS]; assert len(out) == 64, len(out); return out


PALM = (.012, -.010, 0)                                       # where the old clips hold a tool, seen from the wrist


def seat(p, side, angle=0., at=PALM, holds=True):
    """How a real hand sits on the hand of an old clip, so that its closed fingers hold a handle that points `angle` above the front at the place `at`: (turn, wrist)."""
    g = p['hold' if holds else 'loose']; A = basis(np.array((math.cos(angle), math.sin(angle), 0)), np.array((0, 0, -float(SIDE[side])))) @ basis(np.array(g['bar']), np.array(g['palm'])).T
    return A, np.array(at) - A @ (np.array(g['grip']) - p['wrist'])


def two_bones(a, target, l1, l2, hint):
    """Joint positions of a limb that reaches for the target and bends towards the hint, with its hinge axis."""
    d = target - a; n = np.linalg.norm(d, axis=-1, keepdims=True); d = d / n; reach = np.clip(n, abs(l1 - l2) * 1.05, (l1 + l2) * .9985)
    x = (l1 * l1 - l2 * l2 + reach * reach) / (2 * reach); y = np.sqrt(np.maximum(l1 * l1 - x * x, 1e-10))
    out = unit(hint - d * (hint * d).sum(-1, keepdims=True))
    return a + d * x + out * y, a + d * reach, -np.cross(d, out)


def limb(rest, now, hinge0, hinge):
    return [basis(unit(now[i + 1] - now[i]), hinge) @ T(basis(unit(rest[i + 1] - rest[i]), hinge0)) for i in (0, 1)]


def asleep(old, fit):
    """The bed pose of the old clips, tidied: on the back, legs side by side and almost straight between the boards of the bed, arms beside the body."""
    out = {k: (r.copy(), p.copy()) for k, (r, p) in old.items()}; H, hips = out['Hips']; B, chest = out['Torso']
    for s, sg in SIDE.items():
        R, at = out['Foot' + s]; R[:] = np.array(((1., 0, 0), (0, 1, 0), (0, 0, 1))); at[:] = np.array((-.065, hips[0, 1] - .815, .072 * sg)) - R[0] @ np.array(fit[s]['ankle_at'])
        up, low = out['UpperLeg' + s][1], out['LowerLeg' + s][1]; low[:] = (up + at) / 2 + (.10, 0, 0)
        at = out['Hand' + s][1]; at[:] = np.array((.015, hips[0, 1] + .030, .275 * sg)); out['LowerArm' + s][1][:] = np.array((.16, chest[0, 1] - .02, .34 * sg))          # elbows on the blanket, not in it
    return out


def calm(x, n=4):
    """Evens a series out over time without cutting its peaks: the largest neighbour first, then a soft average."""
    k = np.arange(-n, n + 1); i = np.clip(np.arange(len(x))[:, None] + k, 0, len(x) - 1); w = np.exp(-(k / (n / 2)) ** 2); return (x[i].max(1)[i] * w).sum(1) / w.sum()


def clear(a, target, l1, l2, hint, sg, B, O, body, floor):
    """Leads the arm around the dressed trunk: a wrist inside it moves out, then the elbow swings outwards as far as it must. Below floor (per frame) the trunk bends away from this straight model of it."""
    levels, mid, r = (np.array(body[k]) for k in ('levels', 'mid', 'r')); n = r.shape[1]; thick_ = body.get('arm', .036)

    def deep(p, thick):
        """How far points are inside, and the way out, seen from the trunk."""
        q = np.einsum('...j,...jk->...k', p - O, B); y = np.clip((q[..., 1] - levels[0]) / (levels[1] - levels[0]), 0, len(levels) - 1.001); i = y.astype(int); f = y - i; x, z = q[..., 0] - (mid[i] * (1 - f) + mid[i + 1] * f), q[..., 2]; w = np.arctan2(z, x) % (2 * math.pi) * n / (2 * math.pi); k = w.astype(int) % n; g = w - w.astype(int); m = (k + 1) % n
        R = (r[i, k] * (1 - g) + r[i, m] * g) * (1 - f) + (r[i + 1, k] * (1 - g) + r[i + 1, m] * g) * f; d = np.hypot(x, z); inside = np.where((q[..., 1] > floor) & (q[..., 1] < levels[-1]), R + thick - d, -1); return inside, np.einsum('...j,...kj->...k', np.stack([x, 0 * x, z], -1) / np.maximum(d, 1e-6)[..., None], B)
    need, way = deep(target, .028); target = target + way * calm(np.maximum(need, 0))[:, None]; turns = np.radians(np.arange(0, 100, 5)); wish = hint; ks = (.25, .5, .75)
    for _ in range(7):
        d = unit(target - a); side = np.cross(d, wish); side = side * np.sign((side * (B @ np.array((0, 0, float(sg))))).sum(1))[:, None]; hint = wish - d * (wish * d).sum(1)[:, None]; worst = []
        for q in turns:
            e, w, _ = two_bones(a, target, l1, l2, hint * math.cos(q) + side * math.sin(q)); worst.append(np.max([deep(a + (e - a) * k, max(.040, thick_))[0] for k in (.55, .7, .85, 1.)] + [deep(e + (w - e) * k, thick_)[0] for k in ks], 0))
        worst = np.array(worst); good = worst < .002; best = np.where(good.any(0), good.argmax(0), worst.argmin(0)); q = calm(turns[best])[:, None]; hint = hint * np.cos(q) + side * np.sin(q); e, w, _ = two_bones(a, target, l1, l2, hint)
        found = [deep(e + (w - e) * k, thick_) for k in ks]; need = np.array([f[0] for f in found]); i = need.argmax(0); n_ = np.arange(len(a)); need = np.maximum(need[i, n_], 0)
        if need.max() < .004: break                              # a forearm that no elbow can lead around the trunk takes the hand along
        target = target + np.array([f[1] for f in found])[i, n_] * calm(need * 1.4)[:, None]
    return target, hint


def refit(old, fit, seats):
    """Rotations of the new bones: hands and feet stay where the old clip has them, shoulders and hips sit where a real body has them."""
    P = {k: np.array(v, float) for k, v in SPINE.items()}; R = {k: old[k][0] for k in P}
    miss, wrists = {}, {}; bow = np.degrees(np.arccos(np.clip((R['Hips'][:, :, 1] * R['Torso'][:, :, 1]).sum(1), -1, 1))); floor = -.12 + .24 * ramp(bow, 12, 28)
    for s, sg in SIDE.items():
        p = {k: np.array(v) for k, v in fit[s].items() if k not in ('hold', 'loose')}; p['turn'], p['wrist_at'] = seats[s]
        for near, far, end, body, mid, first in (('shoulder', 'wrist', 'Hand', 'Torso', 'elbow', 'Arm'), ('hip', 'ankle', 'Foot', 'Hips', 'knee', 'Leg')):
            G, at = old[end + s]; B, bp = old[body]; up, low = 'Upper' + first + s, 'Lower' + first + s
            a = bp + (p[near] - P[body]) @ T(B); target = at + np.einsum('nij,j->ni', G, p[far + '_at']); rest = [p[near], p[mid], p[far]]
            l1, l2 = np.linalg.norm(rest[1] - rest[0]), np.linalg.norm(rest[2] - rest[1])
            bias = np.array((-.04, 0, .016 * sg) if first == 'Arm' else (.05, 0, 0))
            hint = old[low][1] - (old[up][1] + at) / 2 + bias @ T(B)
            if first == 'Arm' and 'body' in fit: target, hint = clear(a, target, l1, l2, hint, sg, B, bp - P[body] @ T(B), fit['body'], floor)
            if first == 'Arm':                                # a quarter of the arm's swing comes from the shoulder blade
                u0 = unit(rest[1] - rest[0]); swing = lambda: from_to(u0, np.einsum('ni,nij->nj', unit(two_bones(a, target, l1, l2, hint)[0] - a), B))
                C = R['Clavicle' + s] = B @ part_turn(swing(), .25); a = bp + (p['clavicle'] - P[body]) @ T(B) + (p[near] - p['clavicle']) @ T(C); R['Shoulder' + s] = B @ swing()
            e, w, h = two_bones(a, target, l1, l2, hint)
            _, _, h0 = two_bones(rest[0], rest[2], l1, l2, rest[1] - (rest[0] + rest[2]) / 2 if first == 'Arm' else np.array((1., 0, 0)))
            R[up], R[low] = limb(rest, [a, e, w], h0, h); R[end + s] = G @ p['turn'] if first == 'Arm' else G
            miss[end + s] = np.linalg.norm(w - at - np.einsum('nij,j->ni', G, p[far + '_at']), axis=1); wrists[end + s] = w
        d = T(R['LowerArm' + s]) @ R['Hand' + s]; axis = unit(p['wrist'] - p['elbow'])
        for k in (1, 2): R[f'Twist{k}{s}'] = R['LowerArm' + s] @ part_turn(d, k / 2, axis)
    return R, miss, wrists


def read_clip(path):
    raw = open(path, 'rb').read(); n = struct.unpack('<I', raw[12:16])[0]; j = json.loads(raw[20:20 + n]); b = raw[28 + n:]; clips = {}
    for a in j['animations']:
        ch = {(j['nodes'][c['target']['node']]['name'], c['target']['path']): glb._acc(j, b, a['samplers'][c['sampler']]['output']).astype(float) for c in a['channels']}
        n = max(map(len, ch.values())); ch = {k: v if len(v) == n else np.repeat(v[:1], n, 0) for k, v in ch.items()}; pose = {}

        def go(i, R, P):
            q = j['nodes'][i]; k = q['name']; r = to_mat(ch[k, 'rotation']); R, P = R @ r, P + np.einsum('nij,nj->ni', R, ch[k, 'translation']); pose[k] = R, P
            for c in q.get('children', ()): go(c, R, P)
        go(next(i for i, q in enumerate(j['nodes']) if q['name'] == 'Hips'), np.eye(3)[None].repeat(n, 0), np.zeros((n, 3)))
        clips[a['name']] = pose, {q: (to_mat(ch[q, 'rotation']) if (q, 'rotation') in ch else np.eye(3)[None].repeat(n, 0), ch[q, 'translation']) for q in ITEMS if (q, 'translation') in ch}
    return clips


class Writer:
    """Collects the binary part of a GLB."""
    def __init__(s, j): s.j, s.buf, s.have = {**j, 'bufferViews': [], 'accessors': []}, bytearray(), {}

    def add(s, arr, kind, code=5126, limits=False):
        a = np.asarray(arr, {5126: np.float32, 5123: np.uint16, 5121: np.uint8}[code]); same = kind, code, a.tobytes()
        if same in s.have: return s.have[same]                   # still bones have the same keys in many clips
        s.j['bufferViews'].append({'buffer': 0, 'byteOffset': len(s.buf), 'byteLength': a.nbytes})
        q = {'bufferView': len(s.j['bufferViews']) - 1, 'componentType': code, 'count': len(a), 'type': kind}
        if limits: v = a.reshape(len(a), -1); q.update(min=v.min(0).tolist(), max=v.max(0).tolist())
        s.j['accessors'].append(q); s.buf += a.tobytes() + b'\0' * (-a.nbytes % 4)
        s.have[same] = len(s.j['accessors']) - 1; return s.have[same]

    def save(s, path):
        s.j['buffers'] = [{'byteLength': len(s.buf)}]; js = json.dumps(s.j, separators=(',', ':')).encode(); js += b' ' * (-len(js) % 4)
        with open(path, 'wb') as f: f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(s.buf)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(s.buf), 0x004E4942) + s.buf)


def thinned(q, tol):
    """The frames a straight line between keys cannot replace; tol is the largest error allowed in any component."""
    n = len(q); keep = np.zeros(n, bool); keep[[0, -1]] = True; todo = [(0, n - 1)]
    while todo:
        a, c = todo.pop()
        if c - a < 2: continue
        k = np.arange(1, c - a)[:, None] / (c - a); e = np.abs(q[a] * (1 - k) + q[c] * k - q[a + 1:c]).max(1); i = int(e.argmax())
        if e[i] > tol: i += a + 1; keep[i] = True; todo += [(a, i), (i, c)]
    return np.nonzero(keep)[0]


CLOSED = math.radians(112)                                     # the lids rest turned up behind the brows


def lids(clip, n):
    """How far the eyes are closed in each frame, 0..1: shut in bed, else a blink now and then."""
    if clip == 'bed': return np.ones(n)
    t = np.arange(n) / FPS; return np.max([np.clip(1.5 - np.abs(t - k) * FPS / 1.6, 0, 1) for k in np.arange(1.4, max(n / FPS - .5, 1.5), 3.3)], 0) if n > 60 else np.zeros(n)


def extend(fit, src, dst, job=None):
    """Writes an existing clip file again for the new skeleton. A bone is a turning node at the joint with a still child that moves the pivot back.
    job(clip, old, items) may change the pose and the things in the hands before the refit and returns the two seats of the hands."""
    J = joints(fit); at = {}; nodes = [{'name': 'Armature', 'children': [1]}]
    for name, parent, pivot, _ in J:
        at[name] = len(nodes) + (name not in ('Hips', *ITEMS)); q = {'name': name, 'children': []}
        if parent: nodes[at[parent]]['children'].append(len(nodes))
        if at[name] != len(nodes): nodes.append({'name': f'p{len(nodes)}', 'translation': [round(float(x), 5) for x in pivot], 'children': [at[name]]}); q['translation'] = [-round(float(x), 5) for x in pivot]
        nodes.append(q)
    for q in nodes:
        if not q['children']: del q['children']
    out = Writer({'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'name': 'Scene', 'nodes': [0]}], 'nodes': nodes, 'skins': [{'name': 'Armature', 'joints': [at[q[0]] for q in J]}], 'animations': []}); report = {}
    for clip, (old, items) in read_clip(src).items():
        n = len(old['Hips'][0]); gone = np.eye(3)[None].repeat(n, 0), np.tile((0., -5000, 0), (n, 1)); items = {q: items.get(q, gone) for q in ITEMS}
        if clip == 'bed': old, items = asleep(old, fit), {q: gone for q in ITEMS}
        seats = job(clip, old, items) if job else {s: seat(fit[s], s, holds=False) for s in SIDE}
        R, miss, wrists = refit(old, fit, seats); report[clip] = {k: round(float(v.max()), 3) for k, v in miss.items()}; a = {'name': clip, 'channels': [], 'samplers': []}; times = {}
        R['Lids'] = R['Head'] @ np.array([turn(np.array((0, 0, 1.)), -CLOSED * k) for k in lids(clip, n)])

        def key(node, path, v, tol):
            v = v.round(5)
            if np.ptp(v, axis=0).max() < 2e-5: keep = np.array((0, n - 1)); v[-1] = v[0]
            else: keep = thinned(v, tol)
            t = times.get(tuple(keep))
            if t is None: t = times[tuple(keep)] = out.add(keep / FPS, 'SCALAR', limits=True)
            a['samplers'].append({'input': t, 'output': out.add(v[keep], f'VEC{v.shape[1]}'), 'interpolation': 'LINEAR'}); a['channels'].append({'sampler': len(a['samplers']) - 1, 'target': {'node': node, 'path': path}})
        key(at['Hips'], 'rotation', to_quat(R['Hips']), .0004); key(at['Hips'], 'translation', old['Hips'][1], .0004)
        for name, parent, _, mix in J[1:]:
            if name in ITEMS:                                    # a thing lies in the hand, or somewhere in the world, which must not notice that the hand has changed
                s = name[-1]; A, hold = seats[s]; w = np.array(fit[s]['wrist']); OR, OP = items[name]; G, p0 = old['Hand' + s]; away = (np.abs(OP).max(1) > 1e-6) | (np.abs(OR - np.eye(3)).max((1, 2)) > 1e-6)
                off = np.where(away[:, None], np.einsum('nji,nj->ni', G, p0 - wrists['Hand' + s]), -hold); Q = A.T @ OR @ A; t = w + (off + OP + np.einsum('nij,j->ni', OR, hold - A @ w)) @ A
                hidden = OP[:, 1] < -900; t = np.where(hidden[:, None], (0, -5000, 0), np.where(away[:, None], t, 0.)); Q = np.where(hidden[:, None, None], np.eye(3), Q)
                key(at[name], 'translation', t, .0008)
                if away.any() and not hidden.all(): key(at[name], 'rotation', to_quat(Q), .0008)
                continue
            m = part_turn(T(R[mix[0]]) @ R[mix[1]], mix[2]) if mix else T(R[parent]) @ R[name]
            key(at[name] - 1, 'rotation', to_quat(m), (.0008 if mix else .0005) if 'Leg' in name or 'Foot' in name else .0030 if mix or name in ('Head', 'Lids') else .0015)
        out.j['animations'].append(a)
    out.save(dst)
    return report


def skin(path, P, C, joint, tri, names):
    nodes = [{'name': 'Hips', 'children': list(range(1, len(names)))}] + [{'name': n} for n in names[1:]]; n = len(P); assert len(tri) * 3 < 65536 and names[0] == 'Hips'     # the importer gives every triangle its own corners and indexes them with 16 bits
    nodes += [{'name': 'Worker', 'mesh': 0, 'skin': 0}, {'name': 'Armature', 'children': [len(names), 0]}]
    w = Writer({'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'name': 'Scene', 'nodes': [len(names) + 1]}], 'nodes': nodes})
    four = np.zeros((n, 4)); four[:, 0] = joint; one = np.zeros((n, 4)); one[:, 0] = 1
    at = {'POSITION': w.add(P, 'VEC3', limits=True), 'COLOR_0': w.add(np.c_[np.clip(C * GRADE, 0, 1) * 65535, np.full(n, 65535)].round(), 'VEC4', 5123), 'JOINTS_0': w.add(four, 'VEC4', 5121), 'WEIGHTS_0': w.add(one, 'VEC4')}
    w.j['meshes'] = [{'name': 'Worker', 'primitives': [{'attributes': at, 'indices': w.add(np.asarray(tri).ravel(), 'SCALAR', 5123)}]}]
    w.j['skins'] = [{'name': 'Armature', 'joints': list(range(len(names))), 'inverseBindMatrices': w.add(np.tile(np.eye(4).ravel(), (len(names), 1)), 'MAT4')}]
    w.save(path)


def normals(p, tri):
    n = np.zeros_like(p); f = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])
    for i in range(3): np.add.at(n, tri[:, i], f)
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


def check(path):
    """Degrees between the true facing of triangles over two bones and what the importer computes, with the bones at the origin and at the joints."""
    g = glb.read(path); fit = json.load(open(SKELETON))[json.load(open(path[:-3] + 'json'))['sex']]['fit']; node = {q['name']: q for q in g['json']['nodes']}; t = g['idx']; j = g['joint'][:, 0][t]; seam = np.ptp(j, axis=1) > 0; res = {}
    face = lambda c: unit(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]) + 1e-15); good = face(g['pos'][t])
    for name, at in (('origin', [node[b].get('translation', (0, 0, 0)) for b in g['bones']]), ('joints', [q[2] for q in joints(fit)])):
        d = np.degrees(np.arccos(np.clip((face(g['pos'][t] - np.array(at, float)[j]) * good).sum(1), -1, 1)))[seam]; res[name] = d.max(); print(f'bones at {name}: {len(d)} triangles over two bones, {(d > 5).sum()} turned by more than 5 degrees, worst {d.max():.2f}')
    assert g['bones'] == [q[0] for q in joints(fit)] and res['origin'] < .1 < res['joints']


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] in ('clip', 'check'):
    if sys.argv[1] == 'clip': print(extend(json.load(open(SKELETON))[sys.argv[2]]['fit'], *sys.argv[3:5]))
    else: check(sys.argv[2])


# ---------------------------------------------------------------- body
SOLE, BACK = -.928, .133                                     # the boot soles stand on SOLE
MAN_FACE = [('nose/nose-hump-incr', .35), ('nose/nose-scale-horiz-incr', .25), ('nose/nose-point-down', .2), ('head/head-rectangular', .35), ('chin/chin-width-incr', .3), ('chin/chin-prominent-incr', .2),
        ('forehead/forehead-temple-decr', .2), ('mouth/mouth-laugh-lines-in', .5), ('mouth/mouth-upperlip-height-decr', .15), ('neck/neck-scale-horiz-incr', .25), ('torso/torso-scale-horiz-decr', .45), ('torso/torso-muscle-dorsi-decr', .5),
        *((f'{d}-{n}', w) for d, n, w in (('cheek/{}', 'cheek-bones-incr', .5), ('cheek/{}', 'cheek-volume-decr', .35), ('eyes/{}', 'eye-bag-incr', .35), ('eyes/{}', 'eye-eyefold-down', .3), ('ears/{}', 'ear-wing-incr', .3)))]


def game(v, who):
    """MakeHuman decimetres to the game's metres."""
    k = who['scale']; return np.stack([(v[:, 2] - BACK) * k, (v[:, 1] - who['low']) * k + SOLE, -v[:, 0] * k], 1)


def obj(path):
    v, vt, f, ft, group, g = [], [], [], [], [], ''
    for q in map(str.split, open(path, encoding='utf8', errors='replace')):
        if not q: continue
        if q[0] == 'v': v.append([float(x) for x in q[1:4]])
        elif q[0] == 'vt': vt.append([float(x) for x in q[1:3]])
        elif q[0] == 'g': g = q[1]
        elif q[0] == 'f': c = [x.split('/') for x in q[1:]]; f.append([int(x[0]) - 1 for x in c]); ft.append([int(x[1]) - 1 for x in c]); group.append(g)
    return np.array(v), np.array(vt), f, ft, group


def shape(v, path, w):
    d = [[float(x) for x in q.split()] for q in gzip.open(path + '.target.gz', 'rt') if q.strip() and q[0] != '#']
    if d: d = np.array(d); v[d[:, 0].astype(int)] += d[:, 1:] * w


def metric(v, who):
    """The game's metres back to MakeHuman decimetres."""
    k = who['scale']; return np.stack([-v[:, 2] / k, (v[:, 1] - SOLE) / k + who['low'], v[:, 0] / k + BACK], 1)


def marks(ids):
    """Vertices whose middle must sit in the same place on every person of one sex: joints, the root of the middle finger, soles and crown."""
    return [list(ids[f'joint-{q}']) for q in ('head', 'neck', 'pelvis', *(f'{s}-{n}' for s in 'lr' for n in ('clavicle', 'shoulder', 'elbow', 'hand', 'finger-3-1', 'finger-3-4', 'upper-leg', 'knee', 'ankle', 'eye', 'foot-1', 'foot-2')))]


def warp(a, b):
    """A smooth change of space that brings the points a to b."""
    n = len(a); K = np.zeros((n + 4, n + 4)); K[:n, :n] = np.linalg.norm(a[:, None] - a[None], axis=2); K[:n, n] = K[n, :n] = 1; K[:n, n + 1:] = a; K[n + 1:, :n] = a.T
    w = np.linalg.solve(K, np.r_[b - a, np.zeros((4, 3))]); return lambda v: v + np.linalg.norm(v[:, None] - a[None], axis=2) @ w[:n] + w[n] + v @ w[n + 1:]


def worn(body, folder):
    """Clothes vertices from their three reference vertices on the body."""
    path = next(os.path.join(folder, n) for n in os.listdir(folder) if n.endswith('.mhclo')); size = np.ones(3); idx, wt, off = [], [], []; on = False
    for q in map(str.split, open(path, encoding='utf8', errors='replace')):
        if not q or q[0][0] == '#': continue
        if q[0][1:] == '_scale': k = 'xyz'.index(q[0][0]); size[k] = abs(body[int(q[1]), k] - body[int(q[2]), k]) / float(q[3])
        elif q[0] == 'obj_file': mesh = q[1]
        elif q[0] in ('verts', 'delete_verts'): on = q[0] == 'verts'
        elif on: q = q if len(q) > 1 else [q[0]] * 3 + [1, 0, 0, 0, 0, 0]; idx.append([int(x) for x in q[:3]]); wt.append([float(x) for x in q[3:6]]); off.append([float(x) for x in q[6:9]])
    return (body[np.array(idx)] * np.array(wt)[..., None]).sum(1) + np.array(off) * size, obj(os.path.join(folder, mesh))[2]


def turn(axis, a):
    return to_mat(np.r_[unit(axis) * math.sin(a / 2), math.cos(a / 2)])


CURLS = {True: ((1.05, 1.35, .75),), False: ((.42, .55, .30),)}          # how far the fingers bend around a handle and at rest


def curl(v, joint, weights, side, bend, holds):
    """Poses the fingers; returns the hand's measures: wrist, middle of the grip, direction of a held handle, palm normal."""
    s = side.lower(); F = {k: [joint(f'{s}-finger-{k}-{i}') for i in (1, 2, 3, 4)] for k in range(1, 6)}; wrist = joint(s + '-hand')
    palm = unit(np.cross(F[2][0] - wrist, F[5][0] - wrist)); mid = F[3]; palm = palm * np.sign((mid[3] - mid[0]) @ palm - unit(mid[1] - mid[0]) @ palm * np.linalg.norm(mid[3] - mid[0])); out = v.copy(); held = []; fan = .075 * np.sign(np.cross(palm, unit(F[3][1] - F[3][0])) @ (F[5][0] - F[2][0])) * (.45 if holds else 1)          # fingers stand a little apart

    def move(name, turns):
        for i, (M, O) in enumerate(turns, 1):
            for n, w in weights[f'{name}_0{i}_{s}']: out[int(n)] += w * (v[int(n)] @ M.T + O - v[int(n)])
    for k, name in enumerate(('index', 'middle', 'ring', 'pinky'), 2):
        J = F[k]; M, O = np.eye(3), np.zeros(3); turns, pts = [], []
        for i in range(3):
            A = turn(np.cross(unit(J[i + 1] - J[i]), palm), bend[i] * (1 + .05 * (k - 3))); A = A @ turn(palm, fan * (k - 3.5)) if i == 0 else A; pts.append(J[i] @ M.T + O); O = O + (J[i] - J[i] @ A.T) @ M.T; M = M @ A; turns.append((M, O))
        move(name, turns); held.append(np.mean([*pts, J[3] @ M.T + O], 0))
    grip = np.mean(held, 0); bar = unit(held[0] - held[3]); J = np.array(F[1]); goal = grip + bar * .20 + palm * .34 if holds else J[3] + .35 * (grip - J[3]); turns = [(np.eye(3), np.zeros(3))] * 3
    for i in [2, 1, 0] * 8:                                   # the thumb closes over the fingers joint by joint
        A = from_to(unit(J[3] - J[i]), unit(goal - J[i])[None])[0]; A = part_turn(A[None], .35)[0]; o = J[i] - J[i] @ A.T; J[i + 1:] = J[i + 1:] @ A.T + o
        for q in range(i, 3): M, O = turns[q]; turns[q] = A @ M, O @ A.T + o
    move('thumb', turns); return out, wrist, grip, bar, palm


# ---------------------------------------------------------------- mesh tools
def noise(p, size, seed=0):
    """Smooth -1..1 value noise."""
    q = np.atleast_2d(p) / size + seed * 17.3 + 100; i = np.floor(q).astype(np.int64); f = q - i; f = f * f * (3 - 2 * f); out = np.zeros(len(q))
    for c in np.ndindex(2, 2, 2):
        k = i + c; h = (k[:, 0] * 73856093 ^ k[:, 1] * 19349663 ^ k[:, 2] * 83492791 ^ seed * 2654435761) & 0xffffffff; h = (h ^ (h >> 13)) * 1274126177 & 0xffffffff
        out += np.prod(np.where(c, f, 1 - f), 1) * ((h ^ (h >> 16)) & 0xffff) / 32767.5
    return out - 1


def mix(a, b, t):
    return np.asarray(a) + (np.asarray(b) - np.asarray(a)) * np.clip(t, 0, 1)[:, None]


def ramp(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def tris(f):
    return np.array([(q[0], q[i], q[i + 1]) for q in f for i in range(1, len(q) - 1)])


def pick(v, t):
    use = np.unique(t); new = np.full(len(v), -1); new[use] = np.arange(len(use)); return v[use], new[np.asarray(t)], use


def smooth(p, t, n, w=.5):
    e = np.r_[t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]; e = np.unique(np.r_[e, e[:, ::-1]], axis=0); k = np.bincount(e[:, 0], minlength=len(p)).clip(1)
    for _ in range(n):
        s = np.stack([np.bincount(e[:, 0], q, len(p)) for q in p[e[:, 1]].T], 1); p = p + (s / k[:, None] - p) * w
    return p


def bent(v, t, keep=None, count=None, sharp=None):
    """Fewer triangles, or split sharp edges, by Blender; keep is the share (0..1) of detail wanted at each vertex."""
    me = bpy.data.meshes.new('m'); me.from_pydata(v.tolist(), [], t.tolist()); o = bpy.data.objects.new('m', me); bpy.context.scene.collection.objects.link(o)
    if count and count < len(v):
        m = o.modifiers.new('d', 'DECIMATE'); m.ratio = count / len(v)
        if keep is not None:
            g = o.vertex_groups.new(name='k')
            for i, w in enumerate(keep): g.add([i], float(1 - w), 'REPLACE')
            m.vertex_group = 'k'; m.vertex_group_factor = 1
    if sharp: m = o.modifiers.new('s', 'EDGE_SPLIT'); m.split_angle = math.radians(sharp)
    me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); me.calc_loop_triangles()
    v = np.array([q.co for q in me.vertices]); t = np.array([q.vertices for q in me.loop_triangles]); bpy.data.objects.remove(o)
    return pick(v, t)[:2]


def cut(v, t, at, normal):
    """The side of a mesh the normal points away from, with a clean edge."""
    bm = bmesh.new(); vs = [bm.verts.new(q) for q in v]; [bm.faces.new([vs[i] for i in f]) for f in np.unique(t, axis=0) if len(set(f)) == 3 and not bm.faces.get([vs[i] for i in f])]
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=at, plane_no=normal, clear_outer=True); bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.verts.index_update()
    r = np.array([q.co for q in bm.verts]), np.array([[x.index for x in f.verts] for f in bm.faces]); bm.free(); return r


def tree(v, t):
    return BVHTree.FromPolygons(v.tolist(), t.tolist())


def push(v, over, gap, near=.05):
    """Moves cloth out of what it covers."""
    v = v.copy()
    for i, q in enumerate(v):
        at, n, _, d = over.find_nearest(q.tolist())
        if d < near and (Vector(q.tolist()) - at).dot(n) < gap: v[i] = at + n * gap
    return v


def grid(rings, closed=True, cap=(False, False)):
    """Triangles between rings of points; outside on the right of the direction of travel for rings running from +x to +z around +y."""
    rings = np.asarray(rings, float); r, s = rings.shape[:2]; v = rings.reshape(-1, 3); t = []
    for i in range(r - 1):
        for k in range(s if closed else s - 1):
            a, b, c, d = i * s + k, i * s + (k + 1) % s, (i + 1) * s + (k + 1) % s, (i + 1) * s + k; t += [(a, d, c), (a, c, b)]
    for on, i in zip(cap, (0, r - 1)):
        if on: v = np.r_[v, rings[i].mean(0)[None]]; t += [(len(v) - 1, i * s + k, i * s + (k + 1) % s) if i == 0 else (len(v) - 1, i * s + (k + 1) % s, i * s + k) for k in range(s)]
    return v, np.array(t)


def band(edge, axis, profile, wobble=0., seed=0):
    """A cloth or leather band around a limb: edge is a loop of points, profile lists (along the axis, outwards)."""
    c = edge.mean(0); out = unit((edge - c) - ((edge - c) @ axis)[:, None] * axis); return grid([edge + axis * a + out * (r + wobble * noise(edge + axis * a, .02, seed)[:, None]) for a, r in profile])


def loop(v, c, axis, n, ahead):
    """n outline points of a cut through a point cloud around an axis."""
    x = unit(ahead - axis * (ahead @ axis)); y = np.cross(axis, x); d = v - c; a = np.arctan2(d @ y, d @ x); r = np.hypot(d @ x, d @ y); a, r = a[r < 1.8 * np.median(r)], r[r < 1.8 * np.median(r)]; o = np.argsort(a); a, r = a[o], r[o]
    q = np.linspace(-math.pi, math.pi, n, endpoint=False); gap = np.abs((a[None] - q[:, None] + math.pi) % (2 * math.pi) - math.pi) < math.pi / n * 1.5; r = np.where(gap.any(1), np.where(gap, r, 0).max(1), np.interp(q, np.r_[a - 2 * math.pi, a, a + 2 * math.pi], np.r_[r, r, r])); r = (np.roll(r, 1) + 2 * r + np.roll(r, -1)) / 4
    return c + (np.cos(q) * r)[:, None] * x + (np.sin(q) * r)[:, None] * y


def tufts(p, n, along, length, width, seed):
    """Short tapered locks standing in the skin: two bent faces each, the side towards the skin is left out."""
    rnd = np.random.default_rng(seed); k = len(p); L = length * rnd.uniform(.7, 1.3, k)[:, None]; W = width * rnd.uniform(.7, 1.3, k)[:, None]
    d = unit(along + .12 * rnd.normal(size=(k, 3))); side = unit(np.cross(n, d)); root = p - n * .002; v = np.stack([root - side * W, root + side * W, p + n * W * .45 + d * L * .25, p + d * L + n * .0005], 1).reshape(-1, 3)
    b = np.arange(k)[:, None] * 4; t = np.concatenate([b + (0, 3, 2), b + (2, 3, 1)]); return outward(v, t, np.repeat(p - n * .004, 4, 0))


def outward(v, t, inside, whole=False):
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); s = (n * (v[t].mean(1) - np.broadcast_to(inside, v.shape)[t[:, 0]])).sum(1); t = t.copy(); bad = np.full(len(t), s.sum() < 0) if whole else s < 0; t[bad] = t[bad][:, ::-1]
    return v, t


def weld(v, t):
    """Joins the vertices of cut parts that sit in the same place."""
    _, first, new = np.unique((v * 1e5).round(), axis=0, return_index=True, return_inverse=True); t = new.ravel()[t]; return v[first], t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])]


def core(v, ring, axis):
    """The points of a limb's axis next to v."""
    c = ring.mean(0); return c + ((v - c) @ axis)[:, None] * axis


def picture(path):
    """A skin picture as linear colours, averaged over 8 x 8 points."""
    im = bpy.data.images.load(path); w, h = im.size; a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a); a = a.reshape(h // 8, 8, w // 8, 8, 4)[..., :3].mean((1, 3)); return np.where(a < .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)


def sample(im, uv):
    h, w = im.shape[:2]; return im[np.clip((uv[:, 1] * h).astype(int), 0, h - 1), np.clip((uv[:, 0] * w).astype(int), 0, w - 1)]


def visible(v, t, scene, rays=40):
    """Triangles from which at least one direction leads outside."""
    rnd = np.random.default_rng(3); d = unit(rnd.normal(size=(rays, 3))); n = unit(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]) + 1e-12); c = v[t].mean(1) + n * .0008
    return np.array([any(scene.ray_cast(Vector(c[i]), Vector(q), 1.)[0] is None for q in d[d @ n[i] > .1]) for i in range(len(t))])


def grow(t, on, n, times=2):
    for _ in range(times): p = np.zeros(n, bool); p[t[on]] = True; on = p[t].any(1)
    return on


def eyeball(c, helper, iris=(.10, .13, .10), n=14):
    """Front of an eye: cornea, pupil, iris with fibres, veined white; rings close where the colour changes."""
    r = (helper[:, 1].max() - helper[:, 1].min()) / 2; c = helper.mean(0) * (0, 1, 1) + (helper[:, 0].max() - r, 0, 0); rings = []; col = []
    for a, k in ((.10, 'p'), (.19, 'p'), (.22, 'i'), (.33, 'i'), (.45, 'l'), (.50, 'w'), (.85, 'w'), (1.45, 'v')):
        q = np.arange(n) * 2 * math.pi / n; b = r * (1 + .05 * max(0, 1 - (a / .5) ** 2)); rings.append(np.stack([np.full(n, math.cos(a) * b), math.sin(a) * r * np.sin(q), math.sin(a) * r * np.cos(q)], 1) + c)
        col.append(np.array({'p': (.004, .004, .004), 'i': iris, 'l': (.035, .045, .04), 'w': (.62, .57, .52), 'v': (.50, .30, .25)}[k]) * (1 + (.25 if k == 'i' else .03) * np.cos(q * 5 + a * 9))[:, None])
    v, t = grid(rings, cap=(True, False)); return *([v, np.r_[np.concatenate(col), [(.004, .004, .004)]]]), outward(v, t, c)[1]


# ---------------------------------------------------------------- the hemp farmer
HAIR, LINEN, WOOL, LEATHER, GLOVE, STRAW = (.075, .040, .020), (.50, .425, .30), (.105, .078, .050), (.085, .038, .016), (.30, .165, .070), (.56, .41, .20)
STEEL, IRON, WOOD, MUD, HEMP = (.20, .215, .235), (.10, .095, .09), (.26, .135, .055), (.20, .145, .085), (.10, .13, .055)


class Worker:
    """Collects parts; every vertex follows one bone, chosen from the body's smooth weights or given for stiff parts."""
    def __init__(s): s.v, s.t, s.c, s.j, s.names, s.n = [], [], [], [], [], 0; s.count = {}

    def add(s, name, v, t, c, j):
        c = np.broadcast_to(c, (len(v), 3)); j = np.broadcast_to(j, len(v)); s.v.append(v); s.t.append(np.asarray(t) + s.n); s.c.append(c); s.j.append(j); s.names.append(name); s.n += len(v); s.count[name] = s.count.get(name, 0) + len(v)


def speckle(v, seed=0):
    return np.random.default_rng(seed).uniform(-1, 1, len(v))


def cloth(v, col, seed, dirt):
    """Woven colour: uneven yarn, faded and darker patches, mud where dirt is near 1."""
    k = 1 + .10 * noise(v, .05, seed) + .07 * noise(v, .012, seed + 1) + .06 * speckle(v, seed); return mix(np.asarray(col) * k[:, None], np.asarray(MUD) * (1 + .2 * noise(v, .02, seed + 2))[:, None], dirt)


def flat_apex(q, t, mh, tips):
    """Fills the tip of the bust with a smooth cap, so nothing of it shows through cloth."""
    mh = mh.copy()
    for sg in (-1, 1):
        on = tips * (q[:, 2] * sg > 0); tip = (q * on[:, None]).sum(0) / on.sum(); d = np.linalg.norm(q - tip, axis=1); f = t[(d[t] < .085).all(1)]; v, f, i = pick(mh, f); free = (d[i] < .058)[:, None]
        for _ in range(2500): v = np.where(free, smooth(v, f, 1, 1.), v)
        mh[i] = v
    return mh


def body(assets, who):
    """The person without clothes, measured: everything the garments below need to fit themselves."""
    mh, uv, faces, uvs, groups = obj(assets + '/base.obj'); sex = who['sex']
    fl = mh.copy(); flat_ = lambda path, w: shape(fl, path, w) if sex == 'female' and 'bust-circ' not in path else None          # the same body without a bust, to cut cloth from
    for age, a in (who['ages'] if 'ages' in who else ages(who['age'])).items():
        for race, r in who['race'].items(): shape(mh, f'{assets}/targets/macrodetails/{race}-{sex}-{age}', a * r); flat_(f'{assets}/targets/macrodetails/{race}-{sex}-{age}', a * r)
        for muscle, b in who['muscle'].items():
            shape(mh, f'{assets}/targets/macrodetails/universal-{sex}-{age}-{muscle}-averageweight', a * b); flat_(f'{assets}/targets/macrodetails/universal-{sex}-{age}-{muscle}-averageweight', a * b); shape(mh, f'{assets}/targets/macrodetails/proportions/{sex}-{age}-{muscle}-averageweight-idealproportions', a * b * who['ideal']); flat_(f'{assets}/targets/macrodetails/proportions/{sex}-{age}-{muscle}-averageweight-idealproportions', a * b * who['ideal'])
            for cup, c in who.get('cup', {}).items(): shape(mh, f'{assets}/targets/breast/{sex}-{age}-{muscle}-averageweight-{cup}', a * b * c)
    for n, w in who['shapes'] + who['face']:
        for s in ('l', 'r') if '{}' in n else ('',): shape(mh, f'{assets}/targets/{n.format(s)}', w); flat_(f'{assets}/targets/{n.format(s)}', w) if not n.startswith('breast') else None
    mh[:, 1] -= .10 * ramp(np.abs(mh[:, 0]), .6, 2.0) * np.maximum(ramp(mh[:, 1], 3.2, 4.8), np.abs(mh[:, 0]) > 2.9)          # relaxed shoulders: the base mesh holds its arms out
    fl[:, 1] -= .10 * ramp(np.abs(fl[:, 0]), .6, 2.0) * np.maximum(ramp(fl[:, 1], 3.2, 4.8), np.abs(fl[:, 0]) > 2.9)
    ids = {}; [ids.setdefault(g, set()).update(f) for g, f in zip(groups, faces)]; t_ = tris([f for f, g in zip(faces, groups) if g == 'body']); y_ = mh[np.unique(t_), 1]
    if 'scale' not in who: k = who['height'] / np.ptp(y_); who = dict(who, scale=k, low=y_.min() - (.010 if sex == 'female' else .017) / k)
    if not who.get('canon'): canon = json.load(open(SKELETON))[sex]; bent_ = warp(game(np.array([mh[i].mean(0) for i in marks(ids)]), who), np.array(canon['marks'])); mh, fl = (metric(bent_(game(q, who)), who) for q in (mh, fl))
    if sex == 'female':
        q = game(mh, who); tips = np.zeros((len(mh), 3)); shape(tips, f'{assets}/targets/breast/breast-point-incr', 1.); mh = flat_apex(q, t_, mh, np.linalg.norm(tips, axis=1) ** 2); mh = mix(mh, smooth(mh, t_, 45), ramp(q[:, 0], .115, .145) * ramp(q[:, 1], .27, .32) * ramp(q[:, 1], .47, .43) * (np.abs(q[:, 2]) < .20))
    W = json.load(open(assets + '/rigs/standard/weights.game_engine.json'))['weights']
    joint = lambda n: mh[list(ids['joint-' + n])].mean(0)
    J = lambda n: game(joint(n)[None], who)[0]
    fit, posed = {}, mh
    for s, sg in SIDE.items():
        q = s.lower(); held = s in who.get('holds', 'R')
        posed = curl(posed, joint, W, s, *CURLS[held], held)[0]
        fit[s] = {k: J(f'{q}-{n}') for k, n in dict(clavicle='clavicle', shoulder='shoulder', elbow='elbow', wrist='hand', hip='upper-leg', knee='knee', ankle='ankle', eye='eye').items()}; fit[s]['ankle_at'] = np.array((fit[s]['ankle'][0], fit[s]['ankle'][1] + .84, 0)); flip = lambda d: np.array((d[2], d[1], -d[0]))
        for name, on in (('hold', True), ('loose', False)): _, _, g_, b_, p_ = curl(mh, joint, W, s, *CURLS[on], on); fit[s][name] = dict(grip=game(g_[None], who)[0], bar=flip(b_), palm=flip(p_))
    if not who.get('canon'): fit = {s: {k: {n: np.array(x) for n, x in q.items()} if isinstance(q, dict) else np.array(q) for k, q in canon['fit'][s].items()} for s in SIDE}
    for s in SIDE: fit[s]['grip'] = fit[s]['hold' if s in who.get('holds', 'R') else 'loose']['grip']
    order = [q[0] for q in joints(fit)]; at = {n: i for i, n in enumerate(order)}

    # --- which bone a place on the body follows
    P = game(posed, who); rest = game(mh, who); skin_ = [i for i, g in enumerate(groups) if g == 'body']; bt = tris([faces[i] for i in skin_]); used = np.unique(bt)
    G = {k: np.zeros(len(mh)) for k in ('neck', 'head', *(a + s for s in 'LR' for a in ('K', 'U', 'F', 'H', 'T', 'C', 'B')))}
    for n, w in W.items():
        k = n if n in G else {'clavicle': 'K', 'upperarm': 'U', 'lowerarm': 'F', 'thigh': 'T', 'calf': 'C', 'foot': 'B', 'ball': 'B'}.get(n[:-2], 'H' if n[-2:] in ('_l', '_r') else '')
        if n == 'neck_01': k = 'neck'
        if len(k) == 1: k += n[-1].upper()
        if k: w = np.array(w); G[k][w[:, 0].astype(int)] += w[:, 1]
    wide = {k: smooth(q[:, None], bt, 26 if k[0] in 'KU' else 12)[:, 0] for k, q in G.items()}; find = KDTree(len(used)); [find.insert(rest[i], i) for i in used]; find.balance()

    def near(v, k=4):
        r = [find.find_n(q, k) for q in v.tolist()]; w = np.array([[1 / (x[2] + 1e-4) for x in q] for q in r]); return np.array([[x[1] for x in q] for q in r]), w / w.sum(1, keepdims=True)

    def bones(v, t=None):
        """Bone of each vertex; cloth passes its triangles to even out the borders between sleeve and chest or leg and leg."""
        i, w = near(v); g = {k: (q[i] * w).sum(1) for k, q in wide.items()}; g = g if t is None else {k: smooth(q[:, None], t, 6)[:, 0] for k, q in g.items()}; y = v[:, 1]; res = np.zeros(len(v), int)

        def step(where, share, first, last, n):
            k = np.clip(np.rint(share * (n + 1)), 0, n + 1).astype(int); names = [at[first], *(at[f'{last}{x}'] for x in range(1, n + 1)), at[last]]; res[where] = np.array(names)[k[where]]
        every = np.ones(len(v), bool); step(every, (y - .06) / .18, 'Hips', 'Middle', 1); step(y > .23, (y - .23) / .14, 'Middle', 'Torso', 1); step(g['neck'] + g['head'] > .02, .45 * g['neck'] + g['head'], 'Torso', 'Head', 3)
        for s in 'LR':
            p = fit[s]; U, F, H = (g[a + s] for a in 'UFH'); arm = U + F + H; scap = arm + g['K' + s]; step((scap > .1) & (g['neck'] + g['head'] < .3) & (np.abs(v[:, 2]) > (.112 if who['sex'] == 'male' else 0)), scap, 'Torso', 'Clavicle' + s, 1); step(arm > .1, arm, 'Clavicle' + s, 'Shoulder' + s, 3); down = (v - p['shoulder']) @ unit(p['elbow'] - p['shoulder']) / np.linalg.norm(p['elbow'] - p['shoulder']); step(arm > .9, ramp(down, .30, .80), 'Shoulder' + s, 'UpperArm' + s, 1); step((arm > .9) & (F + H > .125 * arm), (F + H) / arm.clip(1e-6), 'UpperArm' + s, 'LowerArm' + s, 3)
            along = (v - p['elbow']) @ unit(p['wrist'] - p['elbow']) / np.linalg.norm(p['wrist'] - p['elbow']); low = (F + H > .9 * arm.clip(1e-6)) & (arm > .9)
            res[low & (along > .40)] = at['Twist1' + s]; res[low & (along > .70)] = at['Twist2' + s]; step(low & (H > .05), H / (F + H).clip(1e-6), 'Twist2' + s, 'Hand' + s, 1)
            Th, C, B = (g[a + s] for a in 'TCB'); leg = Th + C + B; share = leg - g['T' + ('R' if s == 'L' else 'L')]; step(leg > .06, share if who['sex'] == 'male' else np.clip((share - .06) / .66, 0, 1), 'Hips', 'UpperLeg' + s, 4); step((leg > .9) & (C + B > .02), (C + B) / leg.clip(1e-6), 'UpperLeg' + s, 'LowerLeg' + s, 2); step((leg > .9) & (B > .02) & (C + B > .9), B / (C + B).clip(1e-6), 'LowerLeg' + s, 'Foot' + s, 0)
        res[(np.abs(y - who['waist']) < .03) & (np.abs(v[:, 2]) < .27)] = at['Middle1']; return res          # shirt and trousers stay under the belt

    def bones_hand(v, s):
        k = np.clip(np.rint(((v - fit[s]['wrist']) @ unit(fit[s]['wrist'] - fit[s]['elbow']) + .022) / .044 * 2), 0, 2).astype(int); return np.array([at['Twist2' + s], at[f'Hand{s}1'], at['Hand' + s]])[k]
    b = SimpleNamespace(assets=assets, groups=groups, parts=[], worn=[], girth={}, scalped=np.zeros(len(rest), bool), sunk=np.zeros(len(rest), bool), bare=False, who=who, mh=mh, uv=uv, faces=faces, uvs=uvs, ids=ids, body=skin_, bt=bt, used=used, G=G, P=P, rest=rest, solid=tree(rest, bt), fit=fit, order=order, at=at, near=near, bones=bones, bones_hand=bones_hand, out=Worker(), eye={s: J(f'{s.lower()}-eye') for s in 'LR'})
    if True:                                                    # places along the arms and legs, for clothes cut from the body
        arm = np.max([wide['U' + s] + wide['F' + s] + wide['H' + s] for s in 'LR'], 0); along = np.full(len(rest), 0.)
        for s, sg in SIDE.items(): p = fit[s]; k = [np.array(p[n]) for n in ('shoulder', 'elbow', 'wrist')]; up, low = ((rest - q) @ unit(r - q) / np.linalg.norm(r - q) for q, r in zip(k, k[1:])); on = (rest[:, 2] * sg > 0) & (arm > .02); along[on] = np.where(low > 0, 1 + low, np.minimum(up, 1))[on]
        who['raise'] = float(b.eye['R'][1]) - .774; hip, shoulder = (float(fit['L'][k][1]) for k in ('hip', 'shoulder')); real = [SOLE, float(fit['L']['knee'][1]), hip, hip + .416 * (shoulder - hip), hip + .655 * (shoulder - hip), shoulder, float(b.eye['R'][1]) - .057]; b.flat = b.rest
        if sex == 'female': tips = np.zeros((len(mh), 3)); shape(tips, f'{assets}/targets/breast/breast-point-incr', 1.); tips = np.linalg.norm(tips, axis=1) ** 2; b.tips = [(rest * (tips * (rest[:, 2] * sg > 0))[:, None]).sum(0) / (tips * (rest[:, 2] * sg > 0)).sum() for sg in (-1, 1)]; real[4] = float(b.tips[0][1]) + BUST; who['waist'] = real[3]; b.flat = game(fl, who)
        who['heights'] = (DRAWN, real); b.y = lambda y: np.interp(y, *who['heights']); b.drawn = lambda v: np.stack([v[:, 0], np.interp(v[:, 1], *who['heights'][::-1]), v[:, 2]], 1); b.arm, b.along, b.hand = arm, along, G['HL'] + G['HR']; b.lips = {}
    if sex == 'female':
        between = b.used[np.abs(rest[b.used, 2]) < .006]; between = between[(rest[between, 1] < hip) & (rest[between, 1] > hip - .25)]; low_ = rest[between, 1].min(); trunk_ = arm < .1; b.private = np.zeros(len(rest), bool); b.private[b.used] = True
        b.private &= trunk_ & ((np.min([np.linalg.norm(rest - q, axis=1) for q in b.tips], 0) < .050) | (np.abs(rest[:, 2]) < .035) & (rest[:, 1] < hip - .02) & (rest[:, 1] > low_ - .004) | (rest[:, 0] < -.05) & (np.abs(rest[:, 2]) < .15) & (rest[:, 1] < hip + .05) & (rest[:, 1] > hip - .08))
        for n in ('upper', 'lower'): d = np.zeros((len(mh), 3)); shape(d, f'{assets}/targets/mouth/mouth-{n}lip-volume-incr', 1.); d = np.linalg.norm(d, axis=1); b.lips[n] = d / d.max()
        b.mouth = (rest[b.lips['upper'] > .3].min(0) + rest[b.lips['lower'] > .3].max(0)) / 2 * (0, 1, 0) + (.140, 0, 0)
    return b


def off_feet(b, j):
    """Trouser hems hang from the shin, so a stretched foot cannot tear them."""
    for s in SIDE: j[j == b.at['Foot' + s]] = b.at['LowerLeg' + s]
    return j


def shirt_and_trousers(b, shirt_colour=LINEN, trousers_colour=WOOL, mud=1., detail=(1150, 800), cuff=None):
    """Sharper folds, sleeves cut under the elbow, both parted under the belt. Three colours make a plaid shirt."""
    plaid = np.ndim(shirt_colour) == 2; main = np.array(shirt_colour[0] if plaid else shirt_colour)
    WAIST = b.who['waist']
    rest, bt, fit, at, bones, out, solid = b.rest, b.bt, b.fit, b.at, b.bones, b.out, b.solid
    jacket, jf = worn(b.mh, b.assets + '/clothes/male_casualsuit01'); boots, bf = worn(b.mh, b.assets + '/clothes/toigo_ankle_boots_male'); suit = game(jacket, b.who); st = tris(jf); suit = smooth(suit, st, 3); fold = suit - smooth(suit, st, 25); up = normals(suit, st); pleat = np.sin(np.arctan2(suit[:, 2], suit[:, 0]) * 21 + 5 * noise(suit, .10, 60)) * np.exp(-((suit[:, 1] - .19) / .045) ** 2) * (np.abs(suit[:, 2]) < .27); crease = noise(suit @ turn(np.array((1., 0, 0)), .5) * (1, .45, 1), .030, 61); suit = suit + np.clip(fold * 1.0, -.012, .012) + up * (.0035 * pleat + np.where(suit[:, 1] < .12, .0042, .0024) * crease + .0045 * ramp(suit[:, 1], -.66, -.80) * np.sin(suit[:, 1] * 150 + 4 * noise(suit, .05, 62)))[:, None]; suit = push(suit, solid, .006)
    shirt = cut(suit, st, (0, WAIST - .012, 0), (0, -1, 0)); legs = cut(suit, st, (0, WAIST + .012, 0), (0, 1, 0)); cuffs = []
    for s, sg in SIDE.items():
        e, w = fit[s]['elbow'], fit[s]['wrist']; ax = unit(w - e); c = e + ax * .062; v, t = shirt; arm = (v[t].mean(1)[:, 2] * sg > .30); a = cut(v, t[arm], c, ax); r = pick(v, t[~arm])[:2]; shirt = np.r_[r[0], a[0]], np.r_[r[1], a[1] + len(r[0])]
        d = (a[0] - c) @ ax; cuffs.append((s, ax, loop(a[0][d > -.012], c, ax, 16, np.array((1., 0, 0)))))
    shirt = weld(*shirt); boot, bt2 = cut(game(boots, b.who), tris(bf), (0, -.80, 0), (0, 1, 0)); shoe = tree(boot, bt2)
    v, t = shirt; f = t[~((np.hypot(v[t][..., 0] - .015, v[t][..., 2]) < .100) & (v[t][..., 1] > .50)).any(1)]; v, f, _ = pick(v, f); b.layer = smooth(v, f, 10), f          # what goes over the shirt is cut from it, without the collar
    shirt = bent(*shirt, count=360 if plaid else detail[0]); legs = bent(*legs, count=detail[1]); legs = push(smooth(legs[0], legs[1], 1), shoe, .009, .05), legs[1]; legs = cut(*legs, (0, -.856, 0), (0, -1, 0))
    v, t = shirt; j = bones(v, t); hem = ramp(v[:, 1], .20, .13); arm = np.abs(v[:, 2]) > .28; damp = .16 * ramp(noise(v, .09, 5), .1, .8)
    if plaid: q, f, c = woven(b, v, t, shirt_colour, .165); wear(b, 'shirt', q, f, c * (1 + .06 * noise(q, .05, 82))[:, None], bones(q), False)
    else: wear(b, 'shirt', v, t, cloth(v, main, 1, mud * (.35 * hem * ramp(noise(v, .04, 6), -.3, .6) + .25 * arm * ramp(noise(v, .03, 7), 0, .8) + damp)), j)
    c = t[(np.hypot(v[t][..., 0], v[t][..., 2]) < .15).all(1) & (v[t][..., 1] > .48).all(1)][:, ::-1]; q, c, i = pick(v + normals(v, t) * -.0015, c); wear(b, 'shirt', q, c, main * .9, j[i], False)          # inside of the collar
    v, t = legs; knee = np.exp(-((v[:, 1] - fit['L']['knee'][1]) / .06) ** 2) * (v[:, 0] > 0); dirt = ramp(v[:, 1] + .05 * noise(v, .05, 8), -.62, -.86)
    wear(b, 'trousers', v, t, cloth(v, trousers_colour, 9, mud * (.75 * dirt + .45 * knee * ramp(noise(v, .035, 10), -.5, .5))), off_feet(b, bones(v, t)))
    for s, ax, ring in cuffs:
        v, t = band(ring, ax, [(x, y + (.024 if cuff and y > 0 else 0)) for x, y in ((-.002, -.008), (.005, .003), (-.006, .0090), (-.024, .0115), (-.042, .0100), (-.045, -.004))], .003, 11 + SIDE[s]); v, t = outward(v, t, core(v, ring, ax), True); wear(b, 'sleeve cuffs', v, t, cloth(v, np.multiply(cuff or main, 1.05), 12, .2 * mud * ramp(noise(v, .02, 13), 0, .7)), at['LowerArm' + s], False)
    b.shirt, b.legs, b.boot = shirt, legs, (boot, bt2); b.shirt_bones = bones(*shirt)

def belt_and_buttons(b):
    WAIST = b.who['waist']
    at, bones, out, shirt, legs = b.at, b.bones, b.out, b.shirt, b.legs
    c = np.array((.0, WAIST, 0)); wst = np.r_[shirt[0], legs[0]]; wst = wst[np.abs(wst[:, 1] - WAIST) < .022]; wst = wst[np.abs(wst[:, 2]) < .25]; c[0] = (wst[:, 0].min() + wst[:, 0].max()) / 2
    ring = loop(wst, c, np.array((0, 1., 0)), 30, np.array((1., 0, 0))); v, t = band(ring, np.array((0, 1., 0)), ((-.020, -.004), (-.020, .0055), (-.017, .0070), (.017, .0070), (.020, .0055), (.020, -.004))); v, t = outward(v, t, core(v, ring, np.array((0, 1., 0))), True); v, t = bent(v, t, sharp=50)
    out.add('belt', v, t, np.multiply(LEATHER, 1.1) * (1 + .15 * noise(v, .03, 14) + .10 * speckle(v, 15))[:, None], at['Middle1'])
    front = ring[np.argmin(np.abs(ring[:, 2]) - ring[:, 0])]; outer = [(front[0] + .010, WAIST + y * .024, z * .021) for y, z in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
    v, t = grid([[np.multiply(q - np.array((0, WAIST, 0)), (1, k, k)) + (d, WAIST, 0) for q in np.array(outer)] for k, d in ((1, -.004), (1, .001), (.72, .001), (.72, -.004))]); v, t = bent(*outward(v, t, (0, WAIST, 0), True), sharp=30); out.add('belt', v, t, (.30, .19, .06), at['Middle1'])
    cover = tree(*shirt); hit = lambda y, z: cover.ray_cast(Vector((.6, y, z)), Vector((-1, 0, 0)))
    for y in (.20, .27, .34, .41):
        q, n, _, _ = hit(y, .006); q, n = np.array(q), np.array(n); x = unit(np.cross(n, (0, 0, 1.))); z = np.cross(n, x); a = np.arange(8) * math.pi / 4
        v, t = grid([[q + n * h + (x * math.cos(k) + z * math.sin(k)) * r for k in a] for h, r in ((-.001, .0062), (.0022, .0060), (.0026, .0040))], cap=(False, True)); v, t = outward(v, t, q - n * .01); out.add('buttons', v, t, (.17, .10, .05), bones(q[None])[0])

def boots_with_soles(b):
    at, bones, out = b.at, b.bones, b.out
    v, t = bent(*b.boot, count=b.who.get('boot_detail', 520)); v, t = bent(v, t, sharp=55); y = v[:, 1] - SOLE; sole = y < .012; worn_ = ramp(noise(v, .018, 16), .15, .7) * ramp(v[:, 0], .08, .16)
    col = np.multiply(LEATHER, 1.25) * (1 + .18 * noise(v, .04, 17) + .09 * speckle(v, 18))[:, None]; col = mix(col, (.24, .14, .075), .5 * worn_); col[sole] = np.multiply(LEATHER, .5); foot = [(s, v[:, 2] * sg > 0) for s, sg in SIDE.items()]
    col = mix(col, MUD, .75 * ramp(y + .02 * noise(v, .03, 19), .055, .0)); j = bones(v)
    for s, m in foot: j[m & (y < .085)] = at['Foot' + s]
    out.add('boots', v, t, col, j)

def gloves(b):
    """Leather gloves on the posed hands."""
    rest, P, G, bt, used, fit, at, bones_hand, out = b.rest, b.P, b.G, b.bt, b.used, b.fit, b.at, b.bones_hand, b.out
    def patch(where, pts, off=0., n=0):
        t = bt[where[bt].all(1)]; v, t, use = pick(pts, t); v = smooth(v, t, n) if n else v; return v + normals(v, t) * off, t, use
    for s, sg in SIDE.items():
        e, w = fit[s]['elbow'], fit[s]['wrist']; ax = unit(w - e); along = (rest - w) @ ax; mine = G['H' + s] + G['F' + s] > .5; v, t, _ = patch(mine & (along > -.062), P, .0010, 1); v, t = bent(v, t, count=b.who.get('glove_detail', 520))
        k = 1 + .16 * noise(v, .022, 20) + .08 * speckle(v, 21); palm = (fit[s]['grip'] - v) @ fit[s]['hold']['palm']
        out.add('gloves', v, t, mix(np.multiply(GLOVE, k[:, None]), np.multiply(GLOVE, .45), .7 * ramp(noise(v, .02, 22) + ramp(palm, .01, -.02), .4, 1.4)), bones_hand(v, s))
        c = w - ax * .036; a = rest[used][mine[used]]; ring = loop(a[np.abs((a - c) @ ax) < .012], c, ax, 16, np.array((1., 0, 0))); v, t = band(ring, -ax, ((-.012, .000), (-.010, .0035), (-.004, .0045), (.010, .0055), (.030, .0095), (.0325, .0085), (.030, .0065), (.004, .001)), .0015, 23); v, t = outward(v, t, core(v, ring, ax), True)
        out.add('gloves', v, t, np.multiply(GLOVE, .85) * (1 + .14 * noise(v, .02, 24) + .06 * speckle(v, 25))[:, None], at['Twist2' + s])

def straw_hat(b):
    """Coiled braid, wavy brim, frayed edge."""
    at, out = b.at, b.out
    n = 34; a = np.arange(n) * 2 * math.pi / n; rows = [(e, y, 0.) for e, y in ((-.090, .104), (-.055, .101), (-.030, .093), (-.015, .081), (-.008, .066), (-.004, .050), (.000, .035), (.004, .019), (.006, .003))] + [(.013 + .0115 * k, .0025 * (k % 2) - .0008 * k, k / 8) for k in range(9)] + [(.103, -.0125, 1.), (.060, -.008, .55), (.008, -.005, 0.), (.000, .004, 0.), (-.030, .020, 0.)]
    lean = turn(np.array((0, 0, 1.)), math.radians(7)); spot = np.array((.040, .830, 0)); fray = 1 + .035 * noise(np.stack([np.cos(a), np.sin(a), 0 * a], 1), .12, 33); hat = []
    for e, y, k in rows:
        q = np.stack([(.112 + e) * np.cos(a), y + k * (.016 * np.abs(np.sin(a)) ** 2 - .012 * np.cos(a) ** 2 + .006 * np.sin(3 * a + 1)), (.090 + e * (1 if e > 0 else .82)) * np.sin(a)], 1)
        if k == 1: q = q * (fray[:, None] if e > .08 else 1); q[:, 1] += .0022 * (np.arange(n) % 2)
        hat.append(q)
    v, t = grid(hat, cap=(True, False)); top = v @ lean.T + spot; ring = np.r_[np.repeat(np.arange(len(rows)), n), 0];
    v, t = outward(top, t, np.r_[[spot + (0, .03, 0)] * (9 * n), [spot - (0, .3, 0)] * (9 * n), [spot + (0, .3, 0)] * (5 * n), [spot]], True); col = np.multiply(STRAW, (1 + .22 * np.where(ring % 2, 1, -1) * (ring > 0) + .20 * speckle(v, 34) + .14 * noise(v, .05, 35))[:, None]); col = mix(col, (.30, .19, .08), .5 * ramp(noise(v, .045, 36), .25, .9))
    out.add('hat', v, t, col, at['Head']); v, t = grid([np.array(hat[8]) * (1.03, 1, 1.035) + (0, .002, 0), (np.array(hat[8]) * .5 + np.array(hat[7]) * .5) * (1.035, 1, 1.04), (np.array(hat[7]) * .4 + np.array(hat[6]) * .6) * (1.03, 1, 1.035)]); v = v @ lean.T + spot; v, t = outward(v, t, spot, True); out.add('hat', v, t, np.multiply(HEMP, (1 + .14 * noise(v, .02, 37) + .08 * speckle(v, 38))[:, None]), at['Head'])

def hairy(v, k, colour, grey=1.):
    return mix(np.multiply(colour, (1 + .35 * noise(v, .008, k) + .30 * speckle(v, k))[:, None]), (.25, .22, .19), .55 * grey * ramp(noise(v, .006, k + 1), .25, .8))

def brows(b):
    solid, at, out = b.solid, b.at, b.out; own = b.who['hair'], b.who['grey']
    for sg in SIDE.values():
        r_ = np.random.default_rng(43); k = np.linspace(0, 1, 22); z = .012 + .043 * k; y = .7825 + .006 * np.sin(k * 2.4) - .004 * k ** 3 + r_.uniform(-.0024, .0024, 22) * (1.2 - k); q, u = zip(*[(np.array(c_[0]), np.array(c_[1])) for c_ in (solid.ray_cast(Vector((.3, h, x * sg)), Vector((-1, 0, 0))) for h, x in zip(y, z))])
        v, t = tufts(np.array(q), np.array(u), np.stack([-.35 * k, .55 - .9 * k, np.full(22, sg)], 1), .0085, .0015, 44); out.add('brows', v, t, hairy(v, 45, *own) * .9, at['Head'])

def full_beard(b):
    """How far the beard stands out of the skin, 0..1; the head grows and colours it."""
    rest = b.rest
    x, y, z = rest.T; z = np.abs(z); shave = .012 * noise(rest, .015, 46)
    beard = ramp(np.interp(x, (.015, .045, .08, .12, .16), (.80, .752, .722, .704, .700)) - y + shave * .4, -.001, .007) * ramp(y - np.interp(x, (0, .05, .1, .15), (.700, .668, .650, .640)), 0, .008) * ramp(x, .044, .058) * ramp(np.maximum(z / .024, np.abs(y - .7005) / .0085), .95, 1.15)
    beard = np.maximum(beard, ramp(x, .10, .115) * ramp(z, .042, .034) * ramp(y, .7055, .7085) * ramp(y, .7235, .7180)); beard[(y > .82) | (y < .60)] = 0
    return beard

def cheeks(b, high=0., low=0.):
    """Where a full beard grows, without the hair on the lip."""
    x, y, z = b.rest.T; z = np.abs(z); return ramp(np.interp(x, (.015, .045, .08, .12, .16), (.80, .752, .722, .704, .700)) + high - y + .005 * noise(b.rest, .015, 46), -.001, .007) * ramp(y - np.interp(x, (0, .05, .1, .15), (.700, .668, .650, .640)) - low, 0, .008) * ramp(x, .044, .058)


def lip_hair(b, wide=.034, long=.0):
    """Hair between the nose and the lip."""
    x, y, z = b.rest.T; z = np.abs(z); return ramp(x, .10, .115) * ramp(z, wide + .008, wide) * ramp(y + long * ramp(z, .018, .034), .7055, .7085) * ramp(y, .7235, .7180)


def stubble(b):
    """Three days without a razor: colour only, hardly any height."""
    return .34 * np.maximum(cheeks(b, .004) * ramp(np.maximum(np.abs(b.rest[:, 2]) / .024, np.abs(b.rest[:, 1] - .7005) / .0085), .95, 1.15), lip_hair(b, .038))


def moustache(b):
    return np.maximum(lip_hair(b, .036, .010), .26 * cheeks(b) * ramp(np.maximum(np.abs(b.rest[:, 2]) / .024, np.abs(b.rest[:, 1] - .7005) / .0085), .95, 1.15))


def goatee(b):
    x, y, z = b.rest.T; z = np.abs(z); round_ = ramp(z, .036, .028) * ramp(np.maximum(z / .024, np.abs(y - .7005) / .0085), .95, 1.15); return np.maximum.reduce([cheeks(b, .02) * round_ * ramp(x, .085, .10), lip_hair(b, .030), .22 * cheeks(b)])


def shaven(b):
    return .12 * cheeks(b)


def bare(b):
    """Colours of the skin before beard, brows and paint."""
    mh, rest, faces, uv, uvs, who = b.mh, b.rest, b.faces, b.uv, b.uvs, b.who; y = rest[:, 1] - who.get('raise', 0.); tex = [picture(f'{b.assets}/skins/{n}') for n in who['skin']]; uvat = np.zeros((len(mh), 2))
    for i in b.body: uvat[faces[i]] = uv[uvs[i]]
    tone = sum(k * sample(q, uvat) for k, q in zip(who['skin'].values(), tex))
    tone = mix(tone, np.multiply(tone, (1.10, .72, .62)), who.get('ruddy', 1) * .55 * np.exp(-((rest - (.155, .728, 0)) ** 2).sum(1) / .022 ** 2) + who.get('ruddy', 1) * .35 * np.exp(-((np.abs(rest) - (.125, .735, .040)) ** 2).sum(1) / .020 ** 2) + who.get('ruddy', 1) * .4 * (np.abs(rest[:, 2]) > .079) * (y > .7)); tone = tone * who.get('tan', (.88, .76, .67))
    if who['sex'] == 'male': d = np.abs(np.arctan2(rest[:, 2], rest[:, 0] - .030)); on = ramp(d, .8, 1.0) * ramp(y - np.interp(d, *MEN_HAIRLINE), -.050, -.020) * (np.abs(rest[:, 2]) < .087); tone = mix(tone, np.maximum(tone, np.multiply(who['forehead'], who['tan'])), on)          # the pictures have clipped hair painted on the scalp
    return tone


def head(b):
    """Face, neck and forearms: the skin that no garment hides, with its colours."""
    mh, rest, bt, ids, G, near, bones, fit, at, eye, out, who = b.mh, b.rest, b.bt, b.ids, b.G, b.near, b.bones, b.fit, b.at, b.eye, b.out, b.who
    beard = who['beard'](b) if 'beard' in who else np.zeros(len(rest)); up = who.get('raise', 0.); x, y, z = (rest - (0, up, 0)).T; z = np.abs(z)
    grown = rest + normals(rest, bt) * (beard * (.0050 + .0034 * noise(rest * (1, .3, 1), .0055, 47)))[:, None]
    sex = who['sex']
    tone = bare(b); tone = mix(tone, hairy(rest, 48, who['hair'], who.get('grey', 0)), ramp(beard + .25 * noise(rest, .004, 51) * (beard > 0), 0, .6)); tone = mix(tone, np.multiply(who['hair'], 1.4), (.7 if sex == 'male' else 0) * np.exp(-((y - .7835) / .0045) ** 2) * ramp(z, .008, .014) * ramp(z, .060, .050) * (x > .08)); tone = tone * (1 + .05 * noise(rest, .006, 52) + .05 * noise(rest, .03, 53))[:, None]
    if sex == 'female': tone = make_up(b, tone); grown = grown - normals(grown, bt) * np.where(b.sunk, .012, .004 * b.scalped)[:, None]
    if 'tattoo' in who['extras']: import outfits; tone = outfits.tattoo(b, tone)
    v, t, use = pick(grown, bt); everything = tree(np.concatenate([*out.v, v]), np.concatenate([*out.t, t + out.n]))
    seen = visible(v, t, everything); seen = grow(t, seen, len(v)); skip = (G['HL'] + G['HR'] > .5) | (rest[:, 1] < who.get('collar', .40)) & (np.abs(rest[:, 2]) < .30)
    if hasattr(b, 'layer'): skip |= (rest[:, 1] < .585) & (np.abs(rest[:, 2]) > .068) & (b.along < .95)          # nothing of what a shirt covers can show through it
    seen &= ~skip[use][t].any(1) & ~b.scalped[use][t].all(1); v, t, i = pick(v, t[seen]); use = use[i]; head = np.abs(v[:, 2]) < (.28 if sex == 'male' else 9);
    for s, sg in SIDE.items() if not b.bare else (): v = v - normals(v, t) * (.005 * ramp((v - fit[s]['wrist']) @ unit(fit[s]['wrist'] - fit[s]['elbow']), -.085, -.055) * (v[:, 2] * sg > .28))[:, None]          # the wrist stays inside the glove
    if sex == 'female' and b.private[use].any(): raise ValueError(f'{b.private[use].sum()} points of private skin are not covered by the clothes')
    if b.bare:
        for s in SIDE: q, f, i = pick(b.P, bt[(G['H' + s] + G['F' + s] > .5)[bt].all(1) & (((rest - fit[s]['wrist']) @ unit(fit[s]['wrist'] - fit[s]['elbow']))[bt] > -.030).all(1)]); q, f = bent(q, f, count=165); k, w = near(q); out.add('hands', q, f, (tone[k] * w[..., None]).sum(1), b.bones_hand(q, s))
    for name, part, n in (('head', head, who['head_detail']), ('forearms', ~head, 240)):
        if not part.any(): continue
        q, f, i = pick(v, t[part[t].all(1)]); n = n if sex == 'male' else n + int(min(1000, .30 * (q[:, 1] < b.y(.47)).sum())); n = n if sex == 'male' else max(1760, min(n, who['limit'] - out.n - 280)); q, f = bent(q, f, keep=.25 + .55 * ramp(q[:, 0], .03, .07) * ramp(q[:, 1], .67, .70) * ramp(q[:, 1], .865, .845) + .25 * (np.abs(q[:, 2]) > .078) * (q[:, 1] > .7) if sex == 'male' else face_detail(b, q), count=n); i, w = near(q); out.add(name, q, f, (tone[i] * w[..., None]).sum(1), bones(q))
    c = np.linspace(-.024, .024, 7); q, a = grid([np.stack([(.1385 if sex == 'male' else b.solid.ray_cast(Vector((.3, b.mouth[1], 0)), Vector((-1, 0, 0)))[0][0] - .0030) - 27 * c * c, 0 * c + h + up, c], 1) for h in ((.6965, .7045) if sex == 'male' else (b.mouth[1] - up - .003, b.mouth[1] - up + .003))], closed=False); out.add('head', *outward(q, a, (0, .7 + up, 0)), (.05, .012, .010), at['Head'])          # the dark behind parted lips
    for s in SIDE:
        q, c, a = eyeball(eye[s], game(mh[sorted(ids[f'helper-{s.lower()}-eye'])], who), who.get('iris', (.10, .13, .10)), who.get('eye_detail', 14)); out.add('eyes', q, a, c, at['Head'])
        c = game(mh[sorted(ids[f'helper-{s.lower()}-eye'])], who); r_ = np.ptp(c[:, 1]) / 2; o = c.mean(0) * (0, 1, 1) + (c[:, 0].max() - r_, 0, 0); up_, side_ = np.radians(np.linspace(-46, 60, 6)), np.radians(np.linspace(-68, 68, 6))          # lids, shut and then turned up out of sight
        v = np.array([(math.cos(e) * math.cos(a_), math.sin(e), math.cos(e) * math.sin(a_)) for e in up_ for a_ in side_]) * r_ * 1.085; q, f = grid(v.reshape(6, 6, 3), closed=False); q, f = outward(q, f, np.zeros(3)); skin_ = .88 * np.median(tone[(y > .745) & (y < .85) & (rest[:, 0] > .06) & (np.linalg.norm(rest - b.eye[s], axis=1) > .024)], 0); col = np.tile(skin_, (len(q), 1)); col[6:12] = skin_ * (.30 if sex == 'female' else .62); pivot = fit['R']['eye'] * (1, 1, 0); out.add('lids', (q + o - pivot) @ turn(np.array((0, 0, 1.)), CLOSED).T + pivot, f, col, at['Lids'])


# ---------------------------------------------------------------- women's clothes: modular pieces cut from the body itself, each worn over what is already there
MADDER, LODEN, INDIGO, CHARCOAL, CREAM, OCHRE, WINE, TEAL, SAND, WHITE, TAN, BLACK = (.17, .045, .030), (.075, .095, .050), (.045, .070, .130), (.045, .045, .048), (.56, .49, .37), (.36, .20, .055), (.11, .022, .035), (.035, .110, .105), (.34, .26, .16), (.66, .64, .60), (.22, .115, .050), (.022, .021, .022)


def outline(b, levels, n):
    """Middle (x) and n radii, from the front over +z, of a cord pulled tight around trunk and legs at each height."""
    v, t = b.rest, b.bt; e = np.unique(np.sort(np.r_[t[:, :2], t[:, 1:], t[:, [2, 0]]], 1), axis=0); arm = b.arm; e = e[(arm[e] < .5).all(1)]; p, q = v[e[:, 0]], v[e[:, 1]]; a = np.arange(n) * 2 * math.pi / n; d = np.stack([np.cos(a), np.sin(a)], 1); mid, r = [], []
    for y in levels:
        m = (p[:, 1] - y) * (q[:, 1] - y) < 0; f = (y - p[m, 1]) / (q[m, 1] - p[m, 1]); c = (p[m] + (q[m] - p[m]) * f[:, None])[:, [0, 2]]; c = c[convex_hull_2d(c.tolist())]; o = np.array(((c[:, 0].min() + c[:, 0].max()) / 2, 0)); c = c - o
        g = np.roll(c, -1, 0) - c; k = np.stack([g[:, 1], -g[:, 0]], 1); k = k * np.sign((k * c).sum(1))[:, None]; away = d @ k.T; mid.append(o[0]); r.append(np.where(away > 1e-9, (k * c).sum(1) / np.maximum(away, 1e-9), 9).min(1))
    return np.array(mid), np.array(r)


def trim(v, t, f):
    """The part of a mesh where the field f is positive, with the border cut through the triangles."""
    pts, new = [*v], {}; f = np.where(np.abs(f) < 1e-6, 1e-6, f); out = []

    def on(a, c):
        k = (min(a, c), max(a, c))
        if k not in new: s = f[k[0]] / (f[k[0]] - f[k[1]]); new[k] = len(pts); pts.append(v[k[0]] + (v[k[1]] - v[k[0]]) * s)
        return new[k]
    for q in t.tolist():
        inside = [f[i] > 0 for i in q]; n = sum(inside)
        if n == 3: out.append(q)
        elif n:
            i = inside.index(n == 1); a, c, d = q[i], q[(i + 1) % 3], q[(i + 2) % 3]; x, y = on(a, c), on(a, d); out += [(a, x, y)] if n == 1 else [(x, c, d), (x, d, y)]
    return pick(np.array(pts), np.array(out))[:2] if out else (v[:0], np.zeros((0, 3), int))


def borders(t):
    """The open borders of a mesh as closed rings of points."""
    e = np.r_[t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]; have = set(map(tuple, e.tolist())); after = {}
    for a, c in e.tolist():
        if (c, a) not in have: after.setdefault(a, []).append(c)
    rings = []
    while after:
        a = next(iter(after)); ring = []
        while a in after: ring.append(a); c = after[a].pop(); (after.pop(a) if not after[a] else None); a = c
        if len(ring) > 5: rings.append(np.array(ring))
    return rings


def even_border(v, t, wide=.02):
    """Draws the teeth out of the cut edges: every edge becomes an even curve that forgets all that is shorter than `wide`, and the cloth beside it follows."""
    move = np.zeros_like(v); fixed = np.zeros(len(v), bool)
    for ring in borders(t):
        p = v[ring]; step = np.linalg.norm(np.roll(p, -1, 0) - p, axis=1); at = np.r_[0, np.cumsum(step)[:-1]]; around = step.sum(); far = np.abs(at[:, None] - at); far = np.minimum(far, around - far); w = np.exp(-(far / min(wide, around / 14)) ** 2 / 2) * ((step + np.roll(step, 1)) / 2); q = w @ p / w.sum(1, keepdims=True); q += (p - q).mean(0); move[ring] = q - p; fixed[ring] = True
    kept = move.copy()
    for _ in range(4): move = smooth(move, t, 1); move[fixed] = kept[fixed]
    return v + move


def at_border(t, n):
    """Share of detail for bent(): all of it along open borders."""
    e = np.sort(np.r_[t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]], 1); e, times = np.unique(e, axis=0, return_counts=True); keep = np.zeros(n); keep[e[times == 1]] = .5; return keep


def hem(v, t, depth):
    """Turns open borders inwards, so cloth has an edge and nobody looks under it."""
    e = np.r_[t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]; have = set(map(tuple, e.tolist())); free = np.array([q for q in e.tolist() if (q[1], q[0]) not in have])
    if not len(free): return v, t
    use = np.unique(free); at = {k: len(v) + i for i, k in enumerate(use.tolist())}; n = normals(v, t); return np.r_[v, v[use] - n[use] * depth], np.r_[t, [q for a, c in free.tolist() for q in ((c, a, at[a]), (c, at[a], at[c]))]]


OVER_SHIRT = 'vest', 'coat', 'cuirass', 'jacket'


def wear(b, name, v, t, col, j, cloth=True):
    if name in OVER_SHIRT and name != 'vest' and hasattr(b, 'layer') and np.ndim(j): j = b.shirt_bones[near_vertex(b.shirt[0], v)]          # moves exactly like the shirt under it
    b.parts.append((name, v, np.asarray(t), np.broadcast_to(col, (len(v), 3)), np.broadcast_to(j, len(v)), cloth)); b.worn.append((v, np.asarray(t)))


def tucked(v, t, outer, deep, reach=.006, rings=3, loose=.034, rim=0.):
    """Moves what lies closely under outer cloth inwards, so it never shows through, and leaves out what lies well under it; reach is how far it may stick out and still be tucked, rings how much of it stays along the edge, loose how far away the outer cloth may hang, rim how far from the open edge of the outer cloth it stays in any case."""
    vs, ts, n = [], [], 0
    for q, f in outer: vs.append(q); ts.append(f + n); n += len(q)
    if not n: return v, t
    over = tree(np.concatenate(vs), np.concatenate(ts)); n = normals(v, t); far = np.array([(over.ray_cast(Vector(p - d * reach), Vector(d), loose + reach)[3] if d @ d else None) or np.nan for p, d in zip(v, n)]) - reach; hit = ~np.isnan(far); push = np.where(hit, np.maximum(deep, .006 - np.nan_to_num(far)), 0); kept = ~hit
    if rim: p, f = np.concatenate(vs), np.concatenate(ts); p = p[at_border(f, len(p)) > 0]; kept |= np.array([np.linalg.norm(p - q, axis=1).min() < rim for q in v])
    free = grow(t, kept[t].any(1), len(v), rings); return v - n * push[:, None], t[free] if free.any() else t


def covered(b):
    """Skin and everything worn so far."""
    vs, ts = [b.rest], [b.bt]; n = len(b.rest)
    for v, t in b.worn: vs.append(v); ts.append(t + n); n += len(v)
    return tree(np.concatenate(vs), np.concatenate(ts))


def envelope(b, levels, n, hull=.30):
    """Radii of a smooth surface around the outside of the trunk: rays from outside, a little of the tight cord, then evened out."""
    o = .010; a = np.arange(n) * 2 * math.pi / n; u = np.stack([np.cos(a), 0 * a, np.sin(a)], 1); skin_ = (b.rest, b.bt[(b.arm[b.bt] < .30).all(1)]); trunk = tree(*(merged((skin_, (b.layer[0], b.layer[1][((b.arm[b.near(b.layer[0])[0]] * b.near(b.layer[0])[1]).sum(1)[b.layer[1]] < .30).all(1)]))) if hasattr(b, 'layer') else skin_)); R = np.array([[.35 - (trunk.ray_cast(Vector((o, h, 0)) + Vector(q) * .35, Vector(-q), .33)[3] or .33) for q in u] for h in levels]); mid, r = outline(b, levels, n); R = np.maximum(R, (r + (mid - o)[:, None] * np.cos(a)) * hull + R * (1 - hull))
    for _ in range(2): R = (np.roll(R, 1, 1) + 2 * R + np.roll(R, -1, 1)) / 4; e = np.pad(R, ((1, 1), (0, 0)), 'edge'); R = (e[:-2] + 2 * R + e[2:]) / 4
    return o, u, trunk, R


def rounded(b, p, t):
    """Even cloth over the bust: smoothed there and lifted as a whole until nothing under it touches, so no shape shows through."""
    for q in b.tips:
        d = np.linalg.norm(p - q, axis=1); w = np.exp(-(d / .050) ** 2)
        if (d < .06).sum() < 3: continue
        p = mix(p, smooth(p, t, 25), np.clip(w * 1.6, 0, 1)); n = unit(p * (1, 0, 1) - (.010, 0, 0)); on = np.nonzero(d < .075)[0]; under = [b.solid.find_nearest(p[i].tolist()) for i in on]; deep = max(.0045 - (Vector(p[i].tolist()) - u[0]).dot(u[1]) for i, u in zip(on, under)); p = p + n * (max(deep, 0) * np.exp(-(d / .070) ** 2) * 1.15)[:, None]
    return p


def shell(b, field, gap, count, relax=2, drape=0., low=.10, hide=True):
    """Cloth cut from the skin where field(v, arm, along) is positive. Tops are cut from the body without a bust and then laid on the smooth envelope, so they never fold or show what is under them; drape does the same for the seat."""
    if hasattr(b, 'layer') and low > 0:
        found = over_shirt(b, field, gap, count, relax)
        if found: return found                                   # bracers sit below the sleeves
    t = b.bt[(b.hand[b.bt] < .5).all(1)]; top = drape > 0 and low > 0; v, t, use = pick(b.flat if top else b.rest, t); arm, along = b.arm[use], b.along[use]; f = field(b.drawn(v), arm, along); skin_ = use[f > .002]; private = getattr(b, 'private', np.zeros(len(b.rest), bool)); kept = np.zeros(len(b.rest), bool); kept[b.bt[grow(b.bt, private[b.bt].any(1), len(kept))]] = True; b.scalped[use[f > .011]] |= hide & kept[use[f > .011]]; near_ = grow(t, (f[t] > 0).any(1), len(v), 3); v, t, i = pick(v, t[near_]); f, arm = f[i], arm[i]; p = smooth(v + normals(v, t) * gap, t, relax); loose = np.ones(len(p))
    if drape:
        levels = b.y(np.linspace(low, .47, 38)); n = 72; o, _, _, r = envelope(b, levels, n, .45) if top else (None,) * 4
        if top: c = o
        else: mid, r = outline(b, levels, n); c = np.interp(p[:, 1], levels, mid)
        x, z = p[:, 0] - c, p[:, 2]; y = np.interp(p[:, 1], levels, np.arange(38)).clip(0, 36.999); a = np.arctan2(z, x) % (2 * math.pi) * n / (2 * math.pi); j, k = y.astype(int), a.astype(int) % n; h, g = y - j, a - a.astype(int); m = (k + 1) % n; R = (r[j, k] * (1 - g) + r[j, m] * g) * (1 - h) + (r[j + 1, k] * (1 - g) + r[j + 1, m] * g) * h + gap; now = np.hypot(x, z); y = b.drawn(p)[:, 1]
        share = ramp(arm, .34, .06) * ramp(y, .455, .39) if top else drape * ramp(arm, .30, .02) * ramp(y, .47, .37) * ramp(y, low, low + .05); q = now + (R - now) * share; q = (q if top else np.maximum(now, q)) / np.maximum(now, 1e-6); p = np.stack([c + x * q, p[:, 1], z * q], 1); p = mix(p, smooth(p, t, 4 if top else 2), np.ones(len(p))); loose = 1 - share if top else loose
    p = mix(p, push(p, b.solid, gap * .75), loose); f2 = f; p, t = trim(p, t, f2); p = even_border(p, t, .024); p, t = bent(p, t, at_border(t, len(p)), count); p = even_border(p, t, .012); i, w = b.near(p); loose = 1 - ramp((b.arm[i] * w).sum(1), .34, .06) * ramp(b.drawn(p)[:, 1], .455, .39) if top else np.ones(len(p)); p = mix(p, push(p, b.solid, gap * .6), loose)
    if top and hasattr(b, 'tips'): p = rounded(b, p, t)
    if b.worn: p = push(p, covered(b), .0032, .02)
    if top: p = push(p, b.solid, min(gap, .0070), .03)
    if hide: hidden(b, p, t, skin_)
    return p, t


def hidden(b, p, t, skin):
    """Marks the skin that really lies under a piece of cloth: it sinks a little, and what is well away from the edges is left out."""
    over = tree(p, t); n = normals(b.rest, b.bt); hit = np.zeros(len(b.rest), bool)
    for i in skin.tolist(): hit[i] = over.ray_cast(Vector(b.rest[i] - n[i] * .025), Vector(n[i]), .09)[0] is not None
    b.sunk |= hit; edge = np.zeros(len(b.rest), bool); edge[b.bt[grow(b.bt, (~hit[b.bt]).any(1), len(b.rest), 1)]] = True; b.scalped |= hit & ~edge


def over_shirt(b, field, gap, count, relax):
    """A man's outer garment, cut from the shirt it is worn over."""
    v, t = b.layer; under = [(b.rest, b.bt)] + [p[1:3] for p in b.parts if p[0] != 'sleeve cuffs']; over = tree(*merged(under)); i, w = b.near(v); arm, along = ((q[i] * w).sum(1) for q in (b.arm, b.along)); p = smooth(v + normals(v, t) * gap, t, relax); f = np.minimum(field(b.drawn(v), arm, along), np.maximum(np.hypot(v[:, 0] - .015, v[:, 2]) - .118, .500 - v[:, 1])); p, t = trim(p, t, smooth(f[:, None], t, 8)[:, 0])
    if len(t) < 20: return None
    p = even_border(p, t, .026); p, t = bent(p, t, at_border(t, len(p)), count); p = even_border(p, t, .014); return even_border(push(p, over, gap * .72, .05), t, .016), t


def sides(v, limit):
    return limit - np.abs(v[:, 2])


def off_shoulder(v, front):
    """Positive under an edge that runs round the upper arms and leaves the shoulders bare."""
    return front + .030 * ramp(np.abs(v[:, 2]), .02, .13) - v[:, 1]


def neckline(v, front, wide=.085, back=.500):
    """Positive under a round neckline with its lowest place at the height front."""
    k = ramp(v[:, 0], -.02, .06); low = front * k + back * (1 - k); return low + np.abs(v[:, 2] / wide) ** 2.6 * (.530 - low) - v[:, 1]


def rolled(b, limit):
    """Rolled cuffs of sleeves that end at limit (1 elbow, 2 wrist)."""
    v, t = b.worn[-1]
    for s, sg in SIDE.items():
        e, w = b.fit[s]['elbow'], b.fit[s]['wrist']; ax = unit(w - e); c = e + (w - e) * (limit - 1); q = v[(v[:, 2] * sg > .25) & (np.abs((v - c) @ ax) < .022)]; ring = loop(q, c, ax, 14, np.array((1., 0, 0)))
        p, f = band(ring, ax, ((.006, -.006), (.007, .003), (-.006, .0075), (-.024, .0070), (-.032, .0030), (-.030, -.004)), .002, 11 + sg); p, f = outward(p, f, core(p, ring, ax), True); wear(b, 'cuffs', p, f, cloth(p, b.parts[-1][3].mean(0) if b.parts[-1][0] != 'cuffs' else b.sleeve, 12, 0 * p[:, 0]), b.at['LowerArm' + s])
        b.sleeve = b.parts[-1][3].mean(0)


def blouse(b, colour=LINEN, front=.405, sleeve=1.30, gap=.0065, dirt=.12, bare_shoulders=False, low=None):
    low = .188 if low is None else low; field = lambda v, arm, along: np.min([v[:, 1] - low + 9 * (arm > .3), (off_shoulder if bare_shoulders else neckline)(v, front), (sleeve - along) * .2], 0); v, t = edge = shell(b, field, gap, 860, 3, .85); crease = noise(v @ turn(np.array((1., 0, 0)), .5) * (1, .45, 1), .040, 61); v = v + normals(v, t) * (.0016 * crease)[:, None]; v, t = hem(v, t, gap)
    wear(b, 'blouse', v, t, cloth(v, colour, 1, dirt * ramp(noise(v, .09, 5), .1, .8)), b.bones(v))
    if sleeve < 1.6: rolled(b, sleeve - .02)
    if bare_shoulders: edging(b, *edge, np.multiply(colour, .85), .30, .012)


TOP_EDGE = (0, .22, .45, .62, .85, 1.15, 1.5, 1.9, 2.4, math.pi), (.352, .372, .402, .420, .412, .378, .356, .362, .382, .392)


def tube(b, low, gap, edge=TOP_EDGE, n=44, m=11, hull=.30):
    """A top lofted around the outside of the trunk between two heights: it spans what is under it, so it can neither fold nor show it. Returns mesh and row numbers."""
    a = np.arange(n) * 2 * math.pi / n; d = np.abs((a + math.pi) % (2 * math.pi) - math.pi); hi = b.y(np.interp(d, *edge)); lo = np.full(n, b.y(low)); k = np.linspace(0, 1, m)[:, None]; y = lo * (1 - k) + hi * k; levels = np.linspace(y.min() - .012, y.max() + .012, 40); o, u, trunk, R = envelope(b, levels, n, hull)
    f = np.clip((y - levels[0]) / (levels[1] - levels[0]), 0, 38.999); i = f.astype(int); f = f - i; c = np.arange(n); r = R[i, c] * (1 - f) + R[i + 1, c] * f + gap; p = np.stack([o + r * u[:, 0], y, r * u[:, 2]], 2); axis = np.array((o, 0, 0)) + (0, 1, 0) * p; turned = lambda q, h: q + (np.array((o, 0, 0)) + (0, 1, 0) * q - q) * .07 + (0, h, 0)
    v, t = grid([turned(p[0], .003), *p, turned(p[-1], -.003)]); v, t = outward(v, t, np.r_[axis[0] + (0, .02, 0), axis.reshape(-1, 3), axis[-1] - (0, .02, 0)]); row = np.repeat(np.arange(m + 2), n); v = mix(v, push(v, trunk, gap * .7, .04), (row >= m - 3) * (row <= m) * 1.)
    q = b.rest; w = np.abs(np.arctan2(q[:, 2], q[:, 0] - o)); b.scalped |= (q[:, 1] > b.y(low) + .007) & (q[:, 1] < b.y(np.interp(w, *edge)) - .012) & (b.arm < .5); return v, t, row, m


def work_top(b, colour=LINEN, front=.352, crop=False, laced=False):
    """Strappy top without sleeves; the short one ends under the ribs."""
    low = .222 if crop else .188; v, t, row, m = tube(b, low, .0065); col = cloth(v, colour, 2, .12 * ramp(noise(v, .09, 5), .1, .8)); col[(row <= 1) | (row >= m)] *= .80; wear(b, 'top', v, t, col, b.bones(v)); shoulder_straps(b, np.multiply(colour, .85), .010, (.094, .106, .106, .092), .22)
    if laced: laces(b, low + .012, front - .012, 6, .022)


def halter_top(b, colour=LINEN, low=.215):
    """Closed at the front and tied behind the neck; shoulders and the upper back stay bare."""
    v, t, row, m = tube(b, low, .0065, ((0, .25, .55, .9, 1.25, 1.6, 2.2, math.pi), (.424, .426, .418, .390, .345, .318, .300, .296))); col = cloth(v, colour, 2, .12 * ramp(noise(v, .09, 5), .1, .8)); col[(row <= 1) | (row >= m)] *= .78; wear(b, 'top', v, t, col, b.bones(v)); under = covered(b); top_ = b.y(.424)
    for sg in SIDE.values():                                    # two bands around the neck
        ends = np.array([np.array(under.ray_cast(Vector((.5, top_ - .012, .048 * sg)), Vector((-1, 0, 0)))[0]), (.045, b.y(.500), .070 * sg), (-.030, b.y(.545), .062 * sg), (-.075, b.y(.555), -.012 * sg)]); k = np.linspace(0, 1, 14)[:, None]; p = (1 - k) ** 3 * ends[0] + 3 * k * (1 - k) ** 2 * ends[1] * 1. + 3 * k * k * (1 - k) * ends[2] + k ** 3 * ends[3]; rows = []; f = unit(np.gradient(p, axis=0))
        for q, d in zip(p, f): at, n, _, _ = under.find_nearest(q.tolist()); n = np.array(n); x = unit(np.cross(d, n)); rows.append([np.array(under.find_nearest((np.array(at) + x * e).tolist())[0]) + n * .0080 for e in (-.010, 0, .010)])
        v, t = grid(rows, closed=False); v, t = outward(v, t, np.repeat(np.array([np.mean(q, 0) * (.6, 1, .6) for q in rows]), 3, 0)); wear(b, 'straps', v, t, np.multiply(colour, (.85 + .08 * speckle(v, 62))[:, None]), b.bones(v))


def arm_wraps(b, colour=LINEN):
    """Linen bands wound around the forearms."""
    v, t = shell(b, lambda v, arm, along: np.min([(along - 1.30) * .2, (1.93 - along) * .2, (arm - .5)], 0), .0045, 260, 3, hide=False); i, w = b.near(v); at_ = (b.along[i] * w).sum(1); turn_ = np.zeros(len(v))
    for s, sg in SIDE.items(): e, q = b.fit[s]['elbow'], b.fit[s]['wrist']; ax = unit(q - e); x = unit(np.cross(ax, (0, 1., 0))); y = np.cross(ax, x); on = v[:, 2] * sg > 0; turn_[on] = np.arctan2((v[on] - e) @ y, (v[on] - e) @ x) / (2 * math.pi)
    k = at_ / .105 + turn_; edge = np.abs(k - np.rint(k)); m = len(v); v, t = hem(v, t, .004); wear(b, 'arm wraps', v, t, np.multiply(colour, (.62 + .42 * np.r_[ramp(edge, .06, .22), np.full(len(v) - m, .5)] + .05 * speckle(v, 96))[:, None]), b.bones(v))


def quiver(b, colour=LEATHER):
    """Leather quiver with arrows across the back, over the left shoulder, on a strap."""
    back = covered(b); hit = lambda y, z: np.array(back.ray_cast(Vector((-.6, y, z)), Vector((1, 0, 0)))[0]); lo, hi = hit(b.y(.21), .050), hit(b.y(.455), -.050); d = unit(hi - lo); o = unit(np.array((-1., 0, 0)) + d * d[0]); x = np.cross(d, o); c = lo + o * .040; long_ = np.linalg.norm(hi - lo) + .05; a = np.arange(10) * math.pi / 5; ring = lambda h, r: [c + d * h + (x * math.cos(q) + o * .8 * math.sin(q)) * r for q in a]; j = b.at['Torso']
    v, t = grid([ring(h, r) for h, r in ((-.02, .024), (0, .030), (.02, .032), (long_ - .02, .040), (long_, .042), (long_, .034), (long_ - .05, .030))], cap=(True, True)); v, t = outward(v, t, np.r_[np.repeat([c + d * .1], 50, 0), np.repeat([c + d * (long_ + .1)], 20, 0) , [c + d * .1], [c]]); col = np.multiply(colour, (1.25 + .16 * noise(v, .03, 97) + .08 * speckle(v, 98))[:, None]); col[20:50] *= .8; col[50:] *= .3; wear(b, 'quiver', v, t, col, j, False)
    for i, (p, q) in enumerate(((-.014, -.010), (.013, -.012), (.0, .012), (-.018, .010), (.018, .008))):
        s0 = c + x * p + o * q; tip = long_ + .085 + .012 * (i % 3); v, t = grid([[s0 + d * h + (x * math.cos(k) + o * math.sin(k)) * .0028 for k in np.arange(4) * math.pi / 2] for h in (long_ - .04, tip)], cap=(False, True)); wear(b, 'quiver', *outward(v, t, s0 + d * tip, True), np.multiply(WOOD, 1.3), j, False)
        for k in (0, 2.1, 4.2): u = x * math.cos(k + i) + o * math.sin(k + i); v = np.array([s0 + d * (tip - .062), s0 + d * (tip - .050) + u * .012, s0 + d * (tip - .012) + u * .012, s0 + d * (tip - .004)]); f = np.array([(0, 1, 2), (0, 2, 3)]); wear(b, 'quiver', np.r_[v, v], np.r_[f, f[:, ::-1] + 4], (.42, .06, .045) if i % 2 else (.55, .52, .45), j, False)
    front = covered(b); line = []
    for k in np.linspace(0, 1, 15):                              # strap from the left shoulder across the chest to the right hip
        y, z = b.y(.470 - .29 * k), -.070 + .175 * k; q = front.ray_cast(Vector((.6, y, z)), Vector((-1, 0, 0))); line.append((np.array(q[0]) + np.array(q[1]) * .004, unit(np.array((0, -.52, -.85)))))
    v, t = grid([[p - u * .013, p + (.003, 0, 0), p + u * .013] for p, u in line], closed=False); v, t = outward(v, t, v - (.2, 0, 0)); wear(b, 'quiver', v, t, np.multiply(colour, 1.1), b.bones(v), False)


def riding(b, v, j, vest=False):
    """Bones for everything around a vest, from the usual ones. The vest hangs on the trunk and only its shoulders follow the collarbone, by one step: a leap over several bones tears a tooth into the edge, and the head must not lift it. The shirt and the skin under it do the same and join the arm outside the armholes."""
    i, w = b.near(v); free = np.zeros(len(v)) if vest else ramp((b.arm[i] * w).sum(1), .45, .80); share = ramp(np.abs(v[:, 2]), .05, .20) * ramp(v[:, 1], .40, .56); j = j.copy()
    for s, sg in SIDE.items():
        steps = [b.at[n] for n in ('Torso', f'Clavicle{s}1', f'Clavicle{s}', *(f'Shoulder{s}{k}' for k in (1, 2, 3)), f'Shoulder{s}')]; loose = [k for n, k in b.at.items() if n[:4] == 'Head' or n[:8] == 'UpperArm'] if vest else []; old = np.array([steps.index(k) if k in steps else 0 for k in j]); on = (v[:, 2] * sg > 0) & np.isin(j, steps + loose); j[on] = np.array(steps)[np.rint(share * (1 - free) + old * free).astype(int)[on]]
    return j


def eased(v, t, j, least=.017):
    """Joins neighbours on different bones that lie closer than least, so the step between two bones is spread over a longer edge."""
    for _ in range(200):
        e = np.unique(np.sort(np.r_[t[:, :2], t[:, 1:], t[:, [2, 0]]], 1), axis=0); e = e[j[e[:, 0]] != j[e[:, 1]]]; far = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
        if not len(e) or far.min() >= least: break
        a, c = e[far.argmin()]; v = v.copy(); v[a] = (v[a] + v[c]) / 2; t = np.where(t == c, a, t); t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])]
    return pick(v, t)[:2]


def vest(b, colour=TAN, front=.29, closed=False, gap=.010, count=360, low=.170, hole=.34, high=0.):
    usual = b.bones; field = lambda v, arm, along: np.min([v[:, 1] - low, (hole - arm) * .12, neckline(v - (0, high, 0), .385 if closed else .43, .095, .475 if closed else .505), np.where((v[:, 0] > .03) & (not closed), np.abs(v[:, 2]) - .008 - .070 * ramp(v[:, 1], front - .06, .43), 1)], 0); v, t = shell(b, field, gap, count, 6, .9); v, t = eased(v, t, riding(b, v, usual(v), True)); v, t = hem(v, t, .009); rim = np.arange(len(v)) >= len(v) - 0
    wear(b, 'vest', v, t, np.multiply(colour, (1 + .14 * noise(v, .035, 70) + .08 * speckle(v, 71))[:, None]), riding(b, v, usual(v), True))
    for i, p in enumerate(b.parts):
        if p[0] == 'shirt': b.parts[i] = (*p[:4], riding(b, p[1], p[4]), p[5])
    b.shirt_bones = riding(b, b.shirt[0], b.shirt_bones); b.bones = lambda v, t=None: riding(b, v, usual(v, t))


def snug_trousers(b, colour=LODEN, top=None, low=-.50, gap=.0060, count=500, knees=.5, torn=False):
    top = .204 if top is None else top; field = lambda v, arm, along: np.min([top - v[:, 1], v[:, 1] - low, (.3 - arm) * .2, holes(v) if torn else np.ones(len(v))], 0); v, t = shell(b, field, gap, count, 4, .75, -.10); seam = np.exp(-((np.arctan2(np.abs(v[:, 2]) - .11, v[:, 0] + .01) - 1.45) / .10) ** 2) * (v[:, 1] < b.y(.10)); knee = np.exp(-((v[:, 1] - b.fit['L']['knee'][1]) / .06) ** 2) * (v[:, 0] > .03)
    v, t = hem(v, t, .004); knee, seam = (np.r_[q, np.zeros(len(v) - len(q))] for q in (knee, seam)); wear(b, 'trousers', v, t, cloth(v, colour, 9, knees * knee * ramp(noise(v, .035, 10), -.5, .5)) * (1 - .30 * seam)[:, None], b.bones(v))


def shorts_over_leggings(b, colour=INDIGO, leggings=CHARCOAL):
    snug_trousers(b, leggings, top=-.10, gap=.0035, count=460, knees=.15); v, t = shell(b, lambda v, arm, along: np.min([.204 - v[:, 1], v[:, 1] + .185, (.3 - arm) * .2], 0), .0105, 330, 4); v, t = hem(v, t, .008); wear(b, 'shorts', v, t, cloth(v, colour, 72, 0 * v[:, 0]), b.bones(v))


def holes(v):
    """Negative inside worn holes over the knees and on one thigh."""
    return np.min([np.where(v[:, 0] > 0, np.hypot((v[:, 2] - z) / w, (v[:, 1] - y) / h) - 1, 1) * .02 for z, y, w, h in ((.150, -.400, .030, .022), (-.150, -.405, .034, .017), (-.125, -.250, .026, .011), (.128, -.285, .022, .009))], 0)


def laces(b, low, high, n, half):
    """Crossed laces over the front of what is worn, between two heights."""
    face = covered(b); hit = lambda y, z: np.array(face.ray_cast(Vector((.6, y, z)), Vector((-1, 0, 0)))[0])
    for h in np.linspace(b.y(low), b.y(high), n):
        for sg in (-1, 1): q = np.array([hit(h + sg * z * .36, z) for z in np.linspace(-half, half, 5)]) + (.0030 + .0006 * sg, 0, 0); u = np.array((0, .0024, 0)); v, t = grid([q - u, q + u], closed=False); v, t = outward(v, t, v - (.1, 0, 0)); wear(b, 'laces', v, t, (.17, .085, .035), b.bones(v), False)


def tall_boots(b, top=-.478, laced=False):
    """Riding boots: the foot of a CC0 boot and a shaft cut from the calf."""
    foot, bf = worn(b.mh, b.assets + '/clothes/toigo_ankle_boots_male'); b.boot = cut(smooth(game(foot, b.who), tris(bf), 3), tris(bf), (0, -.80, 0), (0, 1, 0)); boots_with_soles(b)
    v, t = shell(b, lambda v, arm, along: np.min([top + .10 * v[:, 0] - v[:, 1], v[:, 1] + .850, (.3 - arm) * .2], 0), .0085, 230, 5); shoe = tree(*b.boot); q = push(v, shoe, .0025, .04); v = mix(v, q, ramp(v[:, 1], -.735, -.785)); v = np.where((v[:, 1] < -.72)[:, None], smooth(v, t, 3), v); b.scalped |= b.rest[:, 1] < b.y(top) - .012; v, t = hem(v, t, .007); y = v[:, 1]; strap_ = np.exp(-((y + .70) / .010) ** 2) + np.exp(-((y - b.y(top) + .03) / .010) ** 2)
    col = np.multiply(LEATHER, 1.25) * (1 + .18 * noise(v, .04, 17) + .09 * speckle(v, 18))[:, None]; col = mix(col, (.24, .14, .075), .35 * ramp(noise(v, .02, 16), .15, .7)); wear(b, 'boots', v, t, mix(col, MUD, .35 * ramp(y + .03 * noise(v, .03, 19), -.70, -.84)) * (1 - .35 * strap_ * (not laced))[:, None], b.bones(v), False)
    if laced: boot_laces(b, top)


def girdle(b, low, high, colour, name, gap=.010, open_=.10, laces=6, n=40, m=8):
    """A stiff laced piece around the trunk between two heights, given for each direction (0 front, pi back)."""
    a = np.arange(n) * 2 * math.pi / n; d = np.abs((a + math.pi) % (2 * math.pi) - math.pi); lo, hi = low(d), high(d); k = np.linspace(0, 1, m)[:, None]; y = lo * (1 - k) + hi * k; levels = np.linspace(y.min() - .01, y.max() + .01, 40); mid, r = outline(b, levels, n); f = np.clip((y - levels[0]) / (levels[1] - levels[0]), 0, 38.999); i = f.astype(int); f = f - i; c = np.arange(n); R = r[i, c] * (1 - f) + r[i + 1, c] * f + gap; M = mid[i] * (1 - f) + mid[i + 1] * f
    rings = np.stack([M + R * np.cos(a), y, R * np.sin(a)], 2); axis = np.stack([M, y, 0 * M], 2); rings = push(rings.reshape(-1, 3), covered(b), .0045, .05).reshape(rings.shape); inner = lambda q, o: q + (o - q) * .09; v, t = grid([inner(rings[0], axis[0]), *rings, inner(rings[-1], axis[-1])]); v, t = outward(v, t, np.r_[axis[0] + (0, .03, 0), axis.reshape(-1, 3), axis[-1] - (0, .03, 0)])
    row = np.repeat(np.arange(m + 2), n); gap_ = np.tile(d, m + 2) < open_; bone_ = np.tile(np.abs(np.sin(a * 5)) < .16, m + 2); col = np.multiply(colour, (1 + .12 * noise(v, .04, 60) + .07 * speckle(v, 61))[:, None]) * (1 - .22 * bone_)[:, None]; col[(row <= 1) | (row >= m)] *= .60
    if laces: col = np.where(gap_[:, None], np.multiply(CREAM, .75), col)
    wear(b, name, v, t, col, b.bones(v)); face = tree(v, t); mid_ = y[:, 0]
    for h in np.linspace(mid_[0] + .016, mid_[-1] - .014, laces):
        for sg in (-1, 1):
            hits = [face.ray_cast(Vector((.6, h + sg * z * .30, z)), Vector((-1, 0, 0)))[0] for z in (-.021, 0, .021)]
            if None in hits: continue
            q = np.array(hits) + (.0024 + .0006 * sg, 0, 0); u = np.array((0, .0020, 0)); f = np.array([(0, 1, 3), (1, 4, 3), (1, 2, 4), (2, 5, 4)]); p, f = outward(np.r_[q - u, q + u], f, (0, h, 0)); wear(b, 'laces', p, f, (.42, .33, .20), b.bones(p), False)


def bodice(b, colour=MADDER, straps=True, low=None):
    """Laced bodice that carries the bust from below."""
    low = b.y(.180 if low is None else low); girdle(b, lambda d: low - .020 * np.exp(-(d / .4) ** 2), lambda d: b.y(np.interp(d, (0, .25, .75, 1.3, 1.8, 2.4, math.pi), (.290, .305, .325, .345, .360, .385, .392))), colour, 'bodice', .0105)
    if straps: shoulder_straps(b, np.multiply(colour, .8))


def corset_belt(b, colour=LEATHER, high=.075):
    W = b.y(.200); girdle(b, lambda d: W - .045 - .020 * np.exp(-(d / .4) ** 2) - .01 * np.cos(d * 2), lambda d: W + high * .8 + .02 * np.exp(-(d / .35) ** 2) - .012 * np.exp(-((d - 1.5) / .5) ** 2), colour, 'corset belt', .0105, laces=4, m=6, n=36)


def shoulder_straps(b, colour, wide=.012, z=(.078, .098, .098, .066), first=-.42, last=math.pi + .10):
    under = covered(b); n = 19 if last < 3.5 else 25; o = np.array((.022, b.y(.36), 0))
    for sg in SIDE.values():
        line = [[np.array(under.ray_cast(Vector(o + np.array((x, h, 0)) * .5 + (0, 0, (c + w) * sg)), Vector((-x, -h, 0)))[0]) + np.array((x, h, 0)) * ((.0095 if hasattr(b, 'layer') else .0075) if 0 < i < n - 1 else -.004) for w in (-wide, 0, wide)] for i, ((x, h), c) in enumerate(zip([(math.cos(q), math.sin(q)) for q in np.linspace(first, last, n)], np.interp(np.arange(n), (0, 6, 12, n - 1), z)))]
        q, f = grid(line, closed=False); q, f = outward(q, f, np.broadcast_to(o + (0, 0, .08 * sg), q.shape)); j = b.bones(q); s_ = 'LR'[sg > 0]; j[np.isin(j, [k for q_, k in b.at.items() if q_[:-1] in ('Clavicle', 'Shoulder') or q_[:-2] == 'Shoulder' or q_[:8] == 'Shoulder'])] = b.at['Clavicle' + s_ + '1']; j[(q[:, 1] > b.y(.27)) & hasattr(b, 'layer')] = b.at['Torso']; wear(b, 'straps', q, f, np.multiply(colour, (1 + .1 * speckle(q, 62))[:, None]), j)          # over a shirt they hang on the trunk, not on the arms


def leg_bones(b, v):
    """Skirts and aprons follow the thighs only: hips at the middle, the leg at its side. They never bend at the knee."""
    s = np.where(v[:, 2] < 0, 'L', 'R'); k = np.rint(5 * np.clip(np.abs(v[:, 2]) / .100, 0, 1) * ramp(v[:, 1], b.y(.05), b.y(-.06))).astype(int); j = np.array([b.at['Hips'] if q == 0 else b.at['UpperLeg' + e + ('' if q == 5 else str(q))] for q, e in zip(k, s)]); up = v[:, 1] > b.y(.06); j[up] = b.bones(v[up]) if up.any() else 0; return j


def fall(b, y, n, gap, flare):
    """Rings of cloth that hangs from the waist: snug over the hips, wider below them."""
    mid, r = outline(b, y, n); r = r + gap; a = np.arange(n) * 2 * math.pi / n
    for i in range(1, len(y)):
        if y[i] < -.04: r[i] = np.maximum(r[i], r[i - 1] + (y[i - 1] - y[i]) * (.02 if y[i] > -.14 else flare)); mid[i] = mid[i] * .3 + mid[i - 1] * .7
    wave = np.sin(a * 9 + 1.1 * np.sin(a * 3)) * .6 + np.sin(a * 5 + 2) * .4; r = r + ramp(y, .0, -.40)[:, None] * flare * .09 * (1 + wave); return np.stack([mid[:, None] + r * np.cos(a), np.repeat(np.reshape(y, (-1, 1)), n, 1), r * np.sin(a)], 2), a, wave


def skirt(b, colour=LODEN, low=-.47, flare=.14, slits=(), high=-.10, top=None):
    """Work skirt, lined, so it is cloth from inside too. Only a coat has slits: the directions where it is open below `high`."""
    n = 42; W = b.y(.194 if top is None else top); low, high = b.y(low), b.y(high); y = np.r_[np.linspace(W, b.y(-.10), 5), np.linspace(b.y(-.10), low, 6)[1:]]; rings, a, wave = fall(b, y, n, .0125, flare); v, t = grid(rings); v = push(v, covered(b), .004, .03); v, t = outward(v, t, v * (0, 1, 0) + (.01, 0, 0)); cell = np.arange(len(t)) // 2; at_ = (a[cell % n] + math.pi / n + math.pi) % (2 * math.pi) - math.pi; gone = np.zeros(len(t), bool)
    for p, q in slits: gone |= (at_ > p) & (at_ < q) & (y[cell // n] < high + .004)
    t = t[~gone]; j = leg_bones(b, v); col = cloth(v, colour, 63, .5 * ramp(v[:, 1] + .04 * noise(v, .05, 8), low + .07, low - .03)) * np.tile(1 + .13 * wave, len(y))[:, None]; wear(b, 'skirt', v, t, col, j)
    deep = t[(v[t][..., 1] < high + .03).all(1)][:, ::-1]; q, f, i = pick(v - unit(v * (1, 0, 1)) * .003, deep); wear(b, 'skirt', q, f, col[i] * .6, j[i], False)


def apron(b, colour=LEATHER, low=-.36, bib=True, wide=(.62, .80), leather=False):
    """Apron: a panel over the front with a neck strap; stiff and dark for a smith, linen for a cook."""
    b.parts = [p for p in b.parts if p[0] != 'buckle']; W = b.y(.150); top_, low = b.y(.372), b.y(low); hi = top_ if bib else W + .012; y = np.r_[np.linspace(hi, W, 5 if bib else 2), np.linspace(W, low, 7)[1:]]; n = 96; rings, a, wave = fall(b, y, n, .0190, .06); c = np.arange(-12, 13, 2); rows = []
    for i, h in enumerate(y): s = np.interp(h, (low, b.y(-.05), W, b.y(.30), top_), (wide[1], wide[1], .95 * wide[1], wide[0], .42)); q = np.linspace(-s, s, 17) * n / (2 * math.pi) % n; k = q.astype(int) % n; f = (q - np.floor(q))[:, None]; rows.append(rings[i][k] * (1 - f) + rings[i][(k + 1) % n] * f)
    v, t = grid(rows, closed=False); v = push(v, covered(b), .006, .05); rows_ = v.reshape(len(y), 17, 3); rows_[0] = rows_[0].mean(0) * (0, 1, 0) + rows_[0] * (1, 0, 1); v = push(smooth(v, t, 1), covered(b), .010, .05); v[:17, 1] = v[:17, 1].mean(); v, t = outward(v, t, v * (0, 1, 0) + (-.02, 0, 0)); m = len(v); j = leg_bones(b, v); c = np.tile(np.arange(17) - 8, len(y)); k = np.rint(np.minimum(np.abs(c), 5) * ramp(v[:, 1], b.y(.05), b.y(-.06))).astype(int); low_ = v[:, 1] <= b.y(.06); j[low_] = [b.at['Hips'] if q == 0 else b.at['UpperLeg' + ('L' if z < 0 else 'R') + ('' if q == 5 else str(q))] for q, z in zip(k[low_], v[low_, 2])];          # one step from bone to bone per column keeps the hem straight
    for i, q in enumerate(b.parts):                              # a belt runs under the apron
        if q[0] == 'belt': c = q[1][q[2]].mean(1); half = np.abs(v[np.abs(v[:, 1] - c[:, 1].mean()) < .05][:, 2]).max(initial=0); b.parts[i] = (*q[:2], q[2][(c[:, 0] < 0) | (np.abs(c[:, 2]) > half - .004)], *q[3:])
    edge = np.zeros((len(y), 17), bool); edge[[0, -1]] = True; edge[:, [0, -1]] = True
    col = np.multiply(colour, (1 + .22 * noise(v, .05, 73) + .08 * speckle(v, 74))[:, None]); col = mix(col, np.multiply(colour, .35), .6 * ramp(noise(v, .06, 75), .2, .9)) if leather else cloth(v, colour, 65, .25 * ramp(noise(v, .07, 64), .2, .9)); col[edge.ravel()] *= .62; w, f = hem(v, t, .005); add = len(w) - m; first = [int(np.argmin(((v - q) ** 2).sum(1))) for q in w[m:]]
    wear(b, 'apron', w, f, np.r_[col, col[first] * .7], np.r_[j, j[first]]); wear(b, 'apron', v - normals(v, t) * .002, t[:, ::-1], col * .6, j, False)
    if bib: shoulder_straps(b, np.multiply(colour, .7), .009, (.070, .112, .112, .040) if hasattr(b, 'layer') else (.070, .098, .100, .040), last=math.pi + 1.02)
    waistband(b, np.multiply(colour, .75), .014, .150)


def waistband(b, colour, half=.017, at=None, buckle=False, gap=.004):
    """A band or belt around the waist, tight over everything worn there."""
    y = b.y(.200 if at is None else at); n = 30; mid, r = outline(b, [y], n); a = np.arange(n) * 2 * math.pi / n; o = np.array((mid[0], y, 0)); out_ = np.stack([np.cos(a), 0 * a, np.sin(a)], 1); face = covered(b); room = .10 if hasattr(b, 'layer') else .045; far = np.array([[(face.ray_cast(Vector(o + d * (q + room) + (0, h, 0)), Vector(-d), room * 2)[3] or room) for d, q in zip(out_, r[0])] for h in (-half, 0, half)]); r = np.maximum(r, (r[0] + room - far.min(0))[None] - .004); r = np.maximum(r, (np.roll(r, 1, 1) + np.roll(r, -1, 1)) / 2); off = .011 if hasattr(b, 'layer') else .006; ring = np.stack([mid[0] + (r[0] + off) * np.cos(a), 0 * a + y, (r[0] + off) * np.sin(a)], 1); up = np.array((0, 1., 0)); v, t = band(ring, up, ((-half, -.004), (-half, .0045), (half, .0045), (half - .001, -.004), (half - .004, -.034))); v, t = outward(v, t, core(v, ring, up), True); v, t = bent(v, t, sharp=50); j = b.bones(np.array([(0, y, .1)]))[0]; wear(b, 'belt', v, t, np.multiply(colour, (1 + .12 * noise(v, .03, 14) + .08 * speckle(v, 15))[:, None]), j, False)
    if buckle and all(p[0] != 'apron' for p in b.parts): front = ring[0] + (.0055, 0, 0); q = np.array([(1, 1), (1, -1), (-1, -1), (-1, 1)]); v, t = grid([[front + (d, p * (half + .004) * k, z * .020 * k) for p, z in q] for k, d in ((1, -.004), (1, .0015), (.68, .0015), (.68, -.003))]); v, t = bent(*outward(v, t, front - (.02, 0, 0), True), sharp=30); wear(b, 'buckle', v, t, (.30, .19, .06), j, False)
    return ring, j


def tool_belt(b, colour=LEATHER, at=.112):
    """Belt on the hips with a buckle and pouches behind the hands' way."""
    ring, j = waistband(b, colour, .017, at, True)
    for i, s in ((10, 1.), (20, 1.), (26, .8)): p = ring[i]; o = unit(p * (1, 0, 1)); pouch(b, p + o * .021 * s + (0, -.022, 0), o, s, colour, j)


def armour(b, colour=TAN, gap=.0125):
    """Short leather cuirass on broad straps, with shoulder caps and bracers."""
    dark = np.multiply(colour, .7); tone_ = lambda v, k: np.multiply(colour, (k + .14 * noise(v, .03, 77) + .07 * speckle(v, 78))[:, None]); v, t, row, m = tube(b, .215, gap, (TOP_EDGE[0], np.add(TOP_EDGE[1], .022)), hull=.45, m=10); a = np.tile(np.arange(44), m + 2); col = tone_(v, 1.); col[(row <= 1) | (row >= m)] *= .60; col[(row == 5) | (a % 11 == 5)] *= .72; wear(b, 'cuirass', v, t, col, b.bones(v)); shoulder_straps(b, dark, .017, (.094, .106, .106, .092), .16)
    for a, z, out_, n, step in ((-9, .50, .0270, 190, '3'),) if hasattr(b, 'layer') else ((.24, .60, .0170, 95, ''), (.08, .42, .0235, 95, ''), (-9, .24, .0300, 110, '')):          # shoulder plates of three overlapping leaves
        v, t = shell(b, lambda v, arm, along: np.min([(arm - .42) * .12, (z - along) * .2, (along - a) * .2], 0), out_, n, 7, hide=False); i, w = b.near(v); at_ = (b.along[i] * w).sum(1); m = len(v); v, t = hem(v, t, .010); c = tone_(v, .72); rim = np.r_[ramp(at_, z - .055, z - .030), np.ones(len(v) - m)]; wear(b, 'shoulder plates', v, t, mix(c, np.multiply(LEATHER, .55), rim), np.where(v[:, 2] < 0, b.at['ShoulderL' + step], b.at['ShoulderR' + step]) if hasattr(b, 'layer') else b.bones(v))
    v, t = shell(b, lambda v, arm, along: np.min([(along - 1.36) * .2, (1.90 - along) * .2, (arm - .5)], 0), .0085, 200, 4, hide=False); i, w = b.near(v); at_ = (b.along[i] * w).sum(1); m = len(v); v, t = hem(v, t, .006); band_ = np.r_[np.max([np.exp(-((at_ - q) / .035) ** 2) for q in (1.46, 1.63, 1.80)], 0), np.ones(len(v) - m)]; wear(b, 'bracers', v, t, mix(tone_(v, .72), np.multiply(LEATHER, .5), band_), b.bones(v))


def coat(b, colour=WHITE, low=-.36, gap=.0125, W=.200, high=0., sleeve=1.76):
    """Long-sleeved work coat, open at the neck, belted, with free tails."""
    field = lambda v, arm, along: np.min([v[:, 1] - W + .012 + 9 * (arm > .3), neckline(v - (0, high, 0), .36, .085, .510), (sleeve - along) * .2], 0); v, t = shell(b, field, gap, 760, 5, .9); v, t = hem(v, t, .009); wear(b, 'coat', v, t, cloth(v, colour, 79, 0 * v[:, 0]), b.bones(v)); skirt(b, colour, low, .10, ((-.10, .10),), W + .004)


def bare_hands(b):
    """Marks the hands as skin; the head's colours paint them."""
    b.bare = True


def clothes_on(b):
    """Leaves out cloth that other pieces hide, hands the rest to the mesh and measures the dressed trunk for the arms."""
    levels = np.linspace(-.12, .46, 20); bare = b.rest, b.bt, b.arm; vs = np.concatenate([q[0] for q in b.worn]); near_ = b.near(vs); b.arm = np.r_[bare[2], (bare[2][near_[0]] * near_[1]).sum(1)]; n = len(bare[0]); ts = [bare[1]]
    for v, t in b.worn: ts.append(t + n); n += len(v)
    for i in range(len(b.parts) - 1, -1, -1):                   # inner layers keep clear of the outer ones
        q = b.parts[i]; outer = [p[1:3] for p in b.parts[i + 1:] if p[5]]
        if q[5] and outer:
            vested = q[0] == 'shirt' and any(p[0] == 'vest' for p in b.parts[i + 1:]); v, t = tucked(q[1], q[2], outer, *((.018, .022, 0, .065, .03) if vested else (.012,)))
            if vested: v = push(v, b.solid, .0025, .03)          # not into the chest
            b.parts[i] = (q[0], v, t if q[0] in ('shirt', 'trousers') else q[2], *q[3:])
    b.rest, b.bt = np.r_[bare[0], vs], np.concatenate(ts); mid, r = outline(b, levels, 36); b.rest, b.bt, b.arm = bare; b.girth['body'] = dict(levels=levels.round(4).tolist(), mid=mid.round(4).tolist(), r=r.round(4).tolist())
    vs, ts, n = [*b.out.v, b.rest], [*b.out.t, b.bt + b.out.n], b.out.n + len(b.rest)
    for _, v, t, *_ in b.parts: vs.append(v); ts.append(t + n); n += len(v)
    scene = tree(np.concatenate(vs), np.concatenate(ts))
    for name, v, t, c, j, cloth_ in b.parts:
        if cloth_ and name not in ('skirt', 'apron'): t = t[grow(t, visible(v, t, scene, 30), len(v), 1)]
        if len(t): v, t, i = pick(v, t); b.out.add(name, v, t, c[i], j[i])


# ---------------------------------------------------------------- workshop and field pieces: denim, plaid, cargo, belts, laced boots
DENIM, DENIM_LIGHT, DENIM_DARK, DENIM_BLACK, KHAKI, BRASS = (.065, .105, .175), (.170, .235, .320), (.030, .048, .090), (.035, .037, .042), (.180, .150, .085), (.360, .230, .070)


def merged(parts):
    vs, ts, n = [], [], 0
    for v, t in parts:
        if len(t): vs.append(v); ts.append(t + n); n += len(v)
    return np.concatenate(vs), np.concatenate(ts)


def woven(b, v, t, colours, period=.095):
    """Plaid: broad bands in both directions, darkest where they cross. The cloth is cut along them and every piece has one colour, so nothing can part from it when it bends."""
    base, light, dark = (np.array(c) for c in colours); i, w = b.near(v); arm = (b.arm[i] * w).sum(1); sleeve = arm[t].mean(1) > .55; o = .02; sets = []
    for sg in (1, -1): p, f = trim(*pick(v, t[~sleeve])[:2], sg * (pick(v, t[~sleeve])[0][:, 0] - o)); sets.append((p, f, lambda q, sg=sg: np.stack([q[:, 1], np.arctan2(sg * q[:, 2], sg * (q[:, 0] - o)) * 14 * .060 / (2 * math.pi)], 1), sg > 0))
    for s, sg in SIDE.items():
        on = sleeve & (v[t][..., 2].mean(1) * sg > 0)
        if not on.any(): continue
        arm_, f, _ = pick(v, t[on]); c = b.fit[s]['shoulder']; ax = unit(b.fit[s]['elbow'] - c); x = unit(np.cross(ax, (0, 1., 0))); y = np.cross(ax, x)
        for e in (1, -1): p, g = trim(arm_, f, e * ((arm_ - c) @ x)); sets.append((p, g, lambda q, e=e, c=c, ax=ax, x=x, y=y: np.stack([(q - c) @ ax, np.arctan2(e * ((q - c) @ y), e * ((q - c) @ x)) * 6 * .060 / (2 * math.pi)], 1), False))
    vs, ts, cs, m = [], [], [], 0
    for p, f, lines, front in sets:
        if not len(f): continue
        parts = [(p, f)]
        for k in (0, 1):
            for lo in (.05, .55):
                c = lines(p)[:, k] / period
                for n in range(math.floor(c.min()), math.ceil(c.max()) + 1):
                    cut_ = []
                    for q, g in parts:
                        d = lines(q)[:, k] / period - n - lo; d = np.where(np.abs(d) < .13, 0, d); cut_ += [(q, g)] if d.min() >= 0 or d.max() <= 0 else [r for r in (trim(q, g, d), trim(q, g, -d)) if len(r[1])]
                    parts = cut_
        for q, g in parts:                                       # what the middle of a piece says holds for all of it
            size = np.linalg.norm(np.cross(q[g[:, 1]] - q[g[:, 0]], q[g[:, 2]] - q[g[:, 0]]), axis=1)
            if size.sum() < 2e-6: continue
            u = ((lines(q[g].reshape(-1, 3)).reshape(-1, 3, 2).mean(1) * size[:, None]).sum(0) / size.sum() / period) % 1; n = sum(.05 < x < .55 for x in u); col = (base * .75 + light * .25, base, dark * .55 + base * .45)[n]; vs.append(q); ts.append(g + m); cs.append(np.tile(col, (len(q), 1))); m += len(q)
    return np.concatenate(vs), np.concatenate(ts), np.concatenate(cs)


def near_vertex(v, p):
    return np.array([np.argmin(((v - q) ** 2).sum(1)) for q in p])


def edging(b, v, t, colour, above=.36, wide=.016):
    """A folded band sewn along the neckline, so the edge is clean from every side."""
    n = normals(v, t); beside = smooth(v, t, 3); sewn = next(p for p in b.parts[::-1] if len(p[1]) >= len(v))
    for ring in borders(t):
        if v[ring][:, 1].mean() < b.y(above): continue
        ring = ring[np.unique(np.linspace(0, len(ring) - 1, min(len(ring), 44)).astype(int))]; p = v[ring]; along = unit(np.roll(p, -1, 0) - np.roll(p, 1, 0)); up = unit(n[ring] - along * (n[ring] * along).sum(1)[:, None]); away = np.cross(along, up); away *= np.sign(((beside[ring] - p) * away).sum()) or 1
        q, f = grid([p - up * .005, p - away * .003 + up * .0025, p + away * wide * .4 + up * .0055, p + away * wide + up * .0030]); q, f = outward(q, f, np.tile(p + away * wide * .5 - up * .004, (4, 1))); wear(b, 'edging', q, f, cloth(q, colour, 80, 0 * q[:, 0]), sewn[4][near_vertex(sewn[1], q)])


def short_shirt(b, name, colours, front, low, sleeve, count, tie_up, wide=.088, gap=.0080):
    """Shirt open at the neck with short rolled sleeves; tie_up knots it under the bust."""
    dip = lambda v: .022 * np.exp(-(v[:, 2] / .05) ** 2) * (v[:, 0] > 0) if tie_up else 0; field = lambda v, arm, along: np.min([v[:, 1] - low + dip(v) + 9 * (arm > .3), neckline(v, front, wide), (sleeve - along) * .2], 0); v, t = shell(b, field, gap, count, 3, .9); edge = v, t
    if np.ndim(colours) == 2: rim, rf = hem(v, t, gap); rf = rf[len(t):]; q, g, _ = pick(rim, rf); wear(b, name, q, g, np.multiply(colours[0], .8), b.bones(q)); v, t, c = woven(b, v, t, colours); main = np.mean(colours[:2], 0)
    else: v, t = hem(v, t, gap); main = colours; c = cloth(v, main, 81, 0 * v[:, 0])
    wear(b, name, v, t, c * (1 + .06 * noise(v, .05, 82))[:, None], b.bones(v), np.ndim(colours) == 1); edging(b, *edge, np.multiply(main, .8) if np.ndim(colours) == 1 else np.multiply(colours[0], .9))
    for s, sg in SIDE.items():
        o, e = b.fit[s]['shoulder'], b.fit[s]['elbow']; ax = unit(e - o); c_ = o + (e - o) * sleeve; q = v[(v[:, 2] * sg > .15) & (np.abs((v - c_) @ ax) < .020)]; ring = loop(q, c_, ax, 14, np.array((1., 0, 0))); p, f = band(ring, ax, ((.006, -.006), (.007, .004), (-.008, .0075), (-.026, .0065), (-.030, -.002)), .001, 83 + sg); p, f = outward(p, f, core(p, ring, ax), True); wear(b, 'cuffs', p, f, cloth(p, np.multiply(main, .9), 12, 0 * p[:, 0]), b.bones(p))
    if not tie_up: return
    under = covered(b); y = b.y(low) - .006; q = np.array(under.ray_cast(Vector((.6, y + .012, 0)), Vector((-1, 0, 0)))[0]) + (.010, 0, 0); a = np.arange(7) * 2 * math.pi / 7; v, t = grid([[q + (x, r * math.sin(k), 1.25 * r * math.cos(k)) for k in a] for x, r in ((-.014, .012), (-.002, .019), (.009, .014))], cap=(False, True)); v, t = outward(v, t, q - (.02, 0, 0)); base = colours[0] if np.ndim(colours) == 2 else main; wear(b, 'knot', v, t, cloth(v, base, 84, 0 * v[:, 0]), b.bones(q[None])[0], False)
    for sg in SIDE.values():
        for d, k in (((.006, -.072, .040 * sg), .9), ((.016, .018, .062 * sg), .7)): m = q + np.multiply(d, .55) + (.010, .004, 0); tip = q + d; e = unit(np.cross(np.array(d), (1., 0, 0))); v = np.array([q - e * .006, q + e * .006, m - e * .017, m + (.006, 0, 0), m + e * .017, tip - e * .010 * k, tip + e * .010 * k]); f = np.array([(0, 1, 3), (0, 3, 2), (1, 4, 3), (2, 3, 5), (3, 6, 5), (3, 4, 6)]); v, f = outward(v, f, q - (.2, 0, 0)); n = len(v); v, f = np.r_[v, v - (.0015, 0, 0)], np.r_[f, f[:, ::-1] + n]; wear(b, 'knot', v, f, np.where((np.arange(len(v)) % 7 > 2)[:, None], np.multiply(base, .85), base), b.bones(q[None])[0], False)


def knotted_shirt(b, colours):
    short_shirt(b, 'plaid shirt', colours, .345, .222, .60, 80, True)


def work_shirt(b, colour=KHAKI, low=None):
    """Zipped short-sleeved shirt with an open collar."""
    W = .200; short_shirt(b, 'work shirt', colour, .335, W - .012 if low is None else low, .62, 700, False); under = covered(b); q = np.array([np.array(under.ray_cast(Vector((.6, y, 0)), Vector((-1, 0, 0)))[0]) + (.0015, 0, 0) for y in b.y(np.linspace((W if low is None else low) + .004, .325, 9))]); v, t = grid([q - (0, 0, .004), q + (0, 0, .004)], closed=False); v, t = outward(v, t, v - (.1, 0, 0)); wear(b, 'zip', v, t, np.multiply(BRASS, .8), b.bones(v), False)


def field_jacket(b, colour=LODEN, gap=.0135, low=.245, high=0.):
    """Cropped jacket with rolled sleeves, open over a top."""
    field = lambda v, arm, along: np.min([v[:, 1] - low + 9 * (arm > .3), neckline(v - (0, high, 0), .43, .092, .508), (1.12 - along) * .2, np.where((v[:, 0] > .03) & (arm < .5), np.abs(v[:, 2]) - .040 - .035 * ramp(v[:, 1], .26, .42), 1)], 0); v, t = shell(b, field, gap, 640, 5, .9); v, t = hem(v, t, .010); wear(b, 'jacket', v, t, cloth(v, colour, 85, 0 * v[:, 0]), b.bones(v)); hasattr(b, 'layer') or rolled(b, 1.10)


def denim_shorts(b, colour=DENIM, top=.128, low=-.135, cargo=False, belt=LEATHER):
    """Buttoned shorts that cover seat and hips, worn pale over the thighs, with a turned hem."""
    field = lambda v, arm, along: np.min([top - v[:, 1], v[:, 1] - low - .012 * np.sign(v[:, 0]) * ramp(np.abs(v[:, 0]), .02, .08), (.3 - arm) * .2], 0); v, t = shell(b, field, .0070, 460, 4, .70, -.10); v, t = hem(v, t, .008); y, z = b.drawn(v)[:, 1], np.abs(v[:, 2]); side_ = np.exp(-((np.arctan2(z - .10, v[:, 0] + .01) - 1.45) / .10) ** 2); fly = np.exp(-((z - .004) / .006) ** 2) * (v[:, 0] > .05) * (y > -.03); cuff = ramp(y, low + .034, low + .024); pale = ramp(noise(v, .06, 86) + ramp(v[:, 0], .02, .11), .2, 1.2) * ramp(y, .05, -.05)
    col = np.multiply(colour, (1 + .10 * noise(v, .012, 87) + .08 * speckle(v, 88))[:, None]); col = mix(col, np.multiply(colour, 1.6) + .03, .45 * pale * (1 - cargo)); col = mix(col, np.multiply(colour, 1.7) + .04, .6 * cuff); wear(b, 'shorts', v, t, col * (1 - .40 * np.maximum(side_ * (y < .08), fly))[:, None], b.bones(v)); waistband(b, belt, .015, top - .010, True) if belt else None; pockets(b, colour) if cargo else None


def pockets(b, colour, y=-.13):
    """Thigh pockets with a flap on the outer sides."""
    under = covered(b); y = b.y(y)
    for s, sg in SIDE.items():
        hip = b.fit[s]['hip']; o = np.array((hip[0], y, hip[2])); rows = []
        for h in (.055, .030, 0, -.045, -.052): rows.append([np.array(under.ray_cast(Vector(o + (.30 * math.sin(k), h, .30 * math.cos(k) * sg)), Vector((-math.sin(k), 0, -math.cos(k) * sg)))[0]) + np.array((math.sin(k), 0, math.cos(k) * sg)) * e for k, e in zip(np.linspace(-.55, .55, 6), (-.002, .011, .013, .013, .011, -.002))])
        rows = np.array(rows); rows[0] -= (rows[0] - o) * (1, 0, 1) * .13; rows[-1] -= (rows[-1] - o) * (1, 0, 1) * .13; v, t = grid(rows, closed=False); v, t = outward(v, t, v * (0, 1, 0) + o * (1, 0, 1)); c = np.multiply(colour, (1 + .1 * speckle(v, 89))[:, None]); c[6:12] *= .6; wear(b, 'pockets', v, t, c, b.bones(o[None] + (0, 0, .05 * sg))[0], False)


def cargo_trousers(b, colour=KHAKI):
    """Trousers with thigh pockets and knee pads, gathered over the boots."""
    top, low = .130, -.72; field = lambda v, arm, along: np.min([top - v[:, 1], v[:, 1] - low, (.3 - arm) * .2], 0); v, t = shell(b, field, .0105, 760, 4, .6, -.10); y = b.drawn(v)[:, 1]; out_ = normals(v, t); v = v + out_ * (.011 * ramp(y, -.20, -.40) * (1 - .8 * ramp(y, -.66, -.72)) + .005 * ramp(y, -.45, -.58) * np.sin(y * 210 + 4 * noise(v, .05, 90)) + .003 * noise(v, .04, 91))[:, None]; v, t = hem(v, t, .012); wear(b, 'trousers', v, t, cloth(v, colour, 92, .35 * ramp(v[:, 1] + .05 * noise(v, .05, 8), -.55, -.75)), off_feet(b, b.bones(v))); waistband(b, np.multiply(colour, .8), .015, top - .010); pockets(b, colour, -.20); under = covered(b)
    for s, sg in SIDE.items():
        k = b.fit[s]['knee']; rows = []
        for h, e in ((.062, -.004), (.052, .012), (.015, .020), (-.030, .018), (-.060, .010), (-.068, -.004)): rows.append([np.array(under.ray_cast(Vector((.4, k[1] + h, k[2] + z)), Vector((-1, 0, 0)))[0] or (k[0] + .05, k[1] + h, k[2] + z)) + (e * (1 if abs(z) < .03 else .35), 0, 0) for z in np.linspace(-.043, .043, 6) * (1 - .2 * (abs(h) > .05))])
        v, t = grid(rows, closed=False); v, t = outward(v, t, v - (.1, 0, 0)); wear(b, 'knee pads', v, t, np.multiply((.045, .042, .038), (1 + .2 * noise(v, .02, 93))[:, None]), b.at[f'LowerLeg{s}2'], False)


def dungarees(b, colour=DENIM, trousers=True):
    """Fitted denim dungarees with brass buckles, worn over a cropped top."""
    if trousers: snug_trousers(b, colour, top=.165, gap=.0080, count=560, knees=0.)
    apron(b, colour, .10, True, (.50, .62)); under = covered(b)
    for sg in SIDE.values():
        q = under.ray_cast(Vector((.6, b.y(.362), .066 * sg)), Vector((-1, 0, 0))); p = np.array(q[0]); u = unit(np.array(q[1]) * (1, 1, .3)); e = unit(np.cross(u, (0, 0, 1.))); z = np.cross(e, u); v, t = grid([[p + u * h + e * a * r + z * c * r for a, c in ((1, .8), (1, -.8), (-1, -.8), (-1, .8))] for h, r in ((-.002, .017), (.006, .017), (.0065, .009), (.002, .009))]); v, t = bent(*outward(v, t, p - u * .02, True), sharp=30); wear(b, 'buckles', v, t, BRASS, b.bones(p[None])[0], False)


def laced_boots(b, top=-.665, socks=(.42, .38, .30)):
    """Ankle-high work boots with laces, flat soles and turned-down socks."""
    tall_boots(b, top, True); shaft = next(p[1] for p in b.parts[::-1] if p[0] == 'boots')
    for s in SIDE:
        x0, z0 = b.fit[s]['ankle'][0], b.fit[s]['ankle'][2]; q = shaft; q = q[(np.abs(q[:, 1] - b.y(top)) < .016) & (q[:, 2] * SIDE[s] > 0)]; up = np.array((0, 1., 0)); ring = loop(q, np.array((q[:, 0].mean(), b.y(top), q[:, 2].mean())), up, 14, np.array((1., 0, 0)))
        if socks is not None: v, t = band(ring, up, ((.034, -.012), (.030, -.001), (.016, .009), (-.002, .010), (-.012, .007), (-.014, -.002)), .004, 94 + SIDE[s]); v, t = outward(v, t, core(v, ring, up), True); wear(b, 'socks', v, t, cloth(v, socks, 95, 0 * v[:, 0]), b.at['LowerLeg' + s], False)


def boot_laces(b, top, lace=(.42, .34, .22)):
    """Crossed laces up the front of a boot."""
    under = covered(b); rows = np.linspace(-.795, b.y(top) - .024, int(round((b.y(top) + .795) / .034)))
    for s, sg in SIDE.items():
        k, a = b.fit[s]['knee'], b.fit[s]['ankle']
        for i, y in enumerate(rows):
            f = (y - a[1]) / (k[1] - a[1]); z0 = a[2] + (k[2] - a[2]) * f; x0 = a[0] + (k[0] - a[0]) * f; d = .018 * (1 if i % 2 else -1); p = np.array([np.array(under.ray_cast(Vector((x0 + .35, y + e * d, z0 + e * .021)), Vector((-1, 0, 0)))[0] or (x0 + .06, y, z0)) for e in (-1, 0, 1)]) + (.0048, 0, 0); u = np.array((.0006, .0028, 0)); v, t = grid([p - u, p + u], closed=False); v, t = outward(v, t, (x0 - .1, y, z0)); wear(b, 'boot laces', v, t, lace, b.bones(np.r_[p, p] - (.012, 0, 0)), False)


def over_knee_boots(b):
    tall_boots(b, -.29, True)


def fingerless_gloves(b, colour=LEATHER):
    """Short leather gloves that end at the knuckles, over bare hands."""
    b.bare = True; r, p = b.rest, b.P
    for s, sg in SIDE.items():
        e, w = b.fit[s]['elbow'], b.fit[s]['wrist']; ax = unit(w - e); along = (r - w) @ ax; mine = b.G['H' + s] + b.G['F' + s] > .5; t = b.bt[mine[b.bt].all(1)]; v, t, use = pick(p, t); v = v + normals(v, t) * .0026; v, t = trim(v, t, np.minimum(along[use] + .035, .088 - along[use])); v, t = bent(v, t, count=170); v, t = hem(v, t, .003); wear(b, 'fingerless gloves', v, t, np.multiply(colour, (1.3 + .16 * noise(v, .022, 20) + .08 * speckle(v, 21))[:, None]), b.bones_hand(v, s), False)


def goggles(b):
    """Safety goggles worn around the neck."""
    n = 16; a = np.arange(n) * 2 * math.pi / n; y0 = b.y(.455) + .024; ring = np.array([(.004 + .088 * math.cos(x), y0 + .012 - .030 * math.cos(x), .086 * math.sin(x)) for x in a]); under = covered(b); ring = push(ring, under, .007, .05); up = unit(np.array((.25, 1., 0))); v, t = band(ring, up, ((-.007, -.002), (-.007, .002), (.007, .002), (.007, -.002))); v, t = outward(v, t, core(v, ring, up), True); wear(b, 'goggles', v, t, (.035, .030, .028), b.bones(v), False)
    for sg in SIDE.values():
        c = np.array(under.ray_cast(Vector((.5, y0 - .045, .030 * sg)), Vector((-1, 0, 0)))[0]) + (.007, 0, 0); f = unit(np.array((.80, .55, .25 * sg))); x = unit(np.cross((0, 1., 0), f)); y = np.cross(f, x); q = np.arange(10) * math.pi / 5; v, t = grid([[c + f * h + (x * math.cos(k) * 1.15 + y * math.sin(k)) * r for k in q] for h, r in ((-.008, .024), (.012, .026), (.014, .021), (.010, .020))], cap=(False, True)); v, t = outward(v, t, c - f * .02); col = np.tile((.10, .055, .025), (len(v), 1)); col[30:] = (.16, .24, .25); wear(b, 'goggles', v, t, col, b.bones(c[None])[0], False)


def thigh_strap(b, colour=LEATHER, side_='R', y=-.235):
    """Strap round one thigh with a pouch on its outer side."""
    sg = SIDE[side_]; y = b.y(y); hip = b.fit[side_]['hip']; under = covered(b); n = 18; a = np.arange(n) * 2 * math.pi / n; o = np.array((hip[0], y, hip[2] * 1.12)); up = np.array((0, 1., 0)); j = b.at['UpperLeg' + side_]
    for h in (.022, -.022): ring = np.array([np.array(under.ray_cast(Vector(o + (0, h, 0)), Vector((math.cos(k), 0, math.sin(k))), .2)[0] or o + np.array((math.cos(k), 0, math.sin(k))) * .07) for k in a]); ring[:, 2] = np.maximum(ring[:, 2] * sg, .010) * sg; v, t = band(ring, up, ((-.008, -.002), (-.008, .0045), (.008, .0045), (.008, -.002))); v, t = outward(v, t, core(v, ring, up), True); wear(b, 'thigh strap', v, t, np.multiply(colour, .8), j, False)
    p = np.array(under.ray_cast(Vector(o + (0, 0, .4 * sg)), Vector((0, 0, -sg)))[0]); pouch(b, p + (0, -.010, .021 * sg), np.array((0, 0, float(sg))), 1.15, colour, j)


def pouch(b, c, o, s, colour, j):
    e = np.cross((0, 1., 0), o); box = lambda x, y, z: c + e * x * .030 * s + np.array((0, y * .036 * s, 0)) + o * z * .016 * s; v = np.array([box(x, y, z * (1 if y < 0 else .75)) for x in (-1, 1) for y in (-1, .25, 1) for z in (-1, 1)]); f = tris([(0, 1, 3, 2), (2, 3, 5, 4), (6, 8, 9, 7), (8, 10, 11, 9), (1, 7, 9, 3), (3, 9, 11, 5), (0, 2, 8, 6), (2, 4, 10, 8), (4, 5, 11, 10), (0, 6, 7, 1)]); v, f = outward(v, f, c); v, f = bent(v, f, sharp=40); col = np.multiply(colour, (1.2 + .1 * speckle(v, 76))[:, None]); col[v[:, 1] > c[1] + .01] *= .7; wear(b, 'pouch', v, f, col, j, False)


# ---------------------------------------------------------------- women's hair: layered solid strands over a close cap
HAIR_COLOURS = dict(farmer=HAIR, black=(.020, .016, .015), dark_brown=(.034, .017, .009), chestnut=(.095, .036, .015), auburn=(.150, .034, .012), copper=(.300, .080, .020), honey_blond=(.360, .195, .070), platinum=(.640, .540, .390))
HAIRLINE = ((0, .10, .5, .8, 1.0, 1.2, 1.35, 1.6, 1.9, 2.4, math.pi), (.838, .837, .829, .812, .795, .768, .752, .752, .735, .708, .700))


MEN_HAIRLINE = ((0, .10, .5, .78, .88, .98, 1.10, 1.17, 1.24, 1.35, 1.6, 1.9, 2.4, math.pi), (.838, .837, .833, .828, .800, .791, .786, .770, .755, .750, .752, .735, .708, .700))          # square temples and sideburns


class Scalp:
    """Places on the head by direction (0 front, + right side) and the bones that carry long hair."""
    edge = HAIRLINE

    def __init__(s, b, seed):
        s.b, s.up, s.o, s.rnd, s.colour = b, b.who['raise'], np.array((.030, .795 + b.who['raise'], 0)), np.random.default_rng(seed), np.array(b.who['hair']); s.under = covered(b); s.free = [[], [], [], []]; s.n = 0; s.skin = np.multiply(b.who.get('forehead', (.50, .27, .17)), b.who['tan'])

    def out(s, u, lift=0.):
        """The point over the skin in the direction u; ears do not count."""
        r = s.b.solid.ray_cast(Vector(s.o), Vector(u), .2)[3] or .12; return s.o + u * (min(r, .0885 / max(abs(u[2]), .5)) + lift)

    def line(s, a, back=0.):
        """Direction of the hairline at the angle a; back 0..1 moves it towards the crown."""
        d = abs((a + math.pi) % (2 * math.pi) - math.pi); h = np.interp(d, *s.edge) + s.up - s.o[1]; e = math.asin(np.clip(h / .110, -1, 1)); e += (math.pi / 2 - e) * back; return np.array((math.cos(e) * math.cos(a), math.sin(e), math.cos(e) * math.sin(a)))

    def bones(s, v):
        """Hair on the head follows the head; lower down the neck takes over, and what rests on shoulders and bust stays there."""
        y = v[:, 1]; j = np.full(len(v), s.b.at['Torso'])
        for low, n in ((.500, 'Head1'), (.535, 'Head2'), (.570, 'Head3'), (.605, 'Head')): j[y > low] = s.b.at[n]
        return j

    def add(s, v, t, c, j=None):
        j = s.bones(v) if j is None else np.broadcast_to(j, len(v))
        for k, q in zip(s.free, (v, t + s.n, c, j)): k.append(q)
        s.n += len(v)

    def cap(s, lift=.0045):
        """Hair coloured skin of the head, so no gap between strands shows the scalp; the real scalp is left out."""
        v = s.b.rest; a = np.arctan2(v[:, 2], v[:, 0] - s.o[0]); s.b.scalped |= (v[:, 1] > np.interp(np.abs(a), *HAIRLINE) + s.up + .016) & (np.abs(v[:, 2]) < .087)
        a = np.arange(32) * 2 * math.pi / 32; edge = s.rnd.uniform(-.030, .035, 32); v, t = grid([[s.out(s.line(x, k + e * (k < .09)), -.0004 if k == 0 else .0012 if k < .09 else lift + h) for x, e in zip(a, edge)] for k, h in ((0, 0), (.055, 0), (.14, .0), (.28, .002), (.5, .0035), (.75, .0035), (.92, .003))], cap=(False, True)); v, t = outward(v, t, s.o); c = s.colour * (.60 + .08 * speckle(v, 1))[:, None]
        for i, k in enumerate((.55, .15, 0)): c[32 * i:32 * i + 32] = mix(c[32 * i:32 * i + 32], s.skin, k * np.ones(32))
        s.add(v, t, c, s.b.at['Head'])

    def strand(s, pts, w, h=.004, m=8, gap=.004, wave=0., closed=False, root=.75, tip=.02, head=False, tone=1., fade=0., depth=1., turns=3):
        """One lock: a ridge with a left and right slope along the points, kept above whatever lies under it."""
        p = np.asarray(pts, float); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; k = np.linspace(0, 1, m); p = np.stack([np.interp(k * d[-1], d, c) for c in p.T], 1); n = np.zeros_like(p)
        for turn_ in range(turns):
            if turn_: p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
            for i, q in enumerate(p):
                at, o, _, r = s.under.find_nearest(q.tolist()); o = np.array(o); at = np.array(at); n[i] = o if (q - at) @ o < gap or r < .02 else unit(q - at)
                g = gap * (.25 + .75 * min(1, k[i] / .22))
                if (q - at) @ o < g and r < .08: p[i] = at + o * g
        for _ in range(2): n[1:-1] = unit(n[:-2] + 2 * n[1:-1] + n[2:])
        f = unit(np.gradient(p, axis=0)); side = unit(np.cross(n, f)); n = np.cross(f, side); phase = s.rnd.uniform(0, 6.3); p = p + (side * (wave * np.sin(k * d[-1] / .105 * 2 * math.pi + phase))[:, None] + n * (wave * .5 * (1 + np.cos(k * d[-1] / .105 * 2 * math.pi + phase)))[:, None]) * ramp(k, .10, .45)[:, None]; size = (np.interp(k, (0, .15, .55, .85, 1), (root, 1, .90, .45, tip)) * w)[:, None]; thick = h * np.interp(k, (0, .2, .8, 1), (.7 if not head or closed else .05, 1, .8, .2))[:, None]
        rings = [p - side * size - n * thick * .3, p - side * size * .25 + n * thick, p + side * size - n * thick * .3]; rings += [p - n * thick * .9] if closed else []; v, t = grid(np.stack(rings, 1), closed=closed); inside = np.repeat(p - n * (0 if closed else .02), len(rings), 0); v, t = outward(v, t, inside)
        shade = tone * s.rnd.uniform(.66, 1.30) * np.repeat(.82 + .36 * k, len(rings)) * np.tile(np.array((.66, 1.22, .84, .60)[:len(rings)]) ** depth, m) * (1 + .10 * s.rnd.uniform(-1, 1, len(v))); c = s.colour * shade[:, None] + (.014 * np.tile((0, 1, .25, 0)[:len(rings)], m) * max(0, 1 - s.colour.max() / .06))[:, None]; c[:len(rings)] = mix(c[:len(rings)], s.skin, np.full(len(rings), fade)); s.add(v, t, c, s.b.at['Head'] if head else None)

    def sweep(s, a, goal, start=0., n=6, lift=0.):
        """Points along the head from the hairline at angle a to the direction goal."""
        u, g = s.line(a, start), unit(np.array(goal, float)); w = math.acos(np.clip(u @ g, -1, 1)); over = unit(u + g + np.array((-.25, 1., 0)) * 1.5 * (w / math.pi) ** 1.3); return [s.out(unit((1 - k) ** 2 * u + 2 * k * (1 - k) * over + k * k * g), -.0005 if k == 0 and start < .14 else .0055 + lift + .0130 * math.sin(math.pi * min(1, k * 1.05)) ** .8) for k in np.linspace(0, 1, n)]

    def swept(s, goal, among=(-math.pi, math.pi), count=28, second=14, lift=0.):
        """All hair between two directions combed to one place, in two layers."""
        wide = (among[1] - among[0]) / count
        for i in range(count): s.strand(s.sweep(among[0] + wide * (i + .5), goal, s.rnd.uniform(.05, .13), lift=lift), .0140, .0048, 8, .0045, root=.45, tip=.5, head=True)
        for i in range(second): s.strand(s.sweep(among[0] + (among[1] - among[0]) * (i + s.rnd.uniform(.3, .7)) / second, goal, .28, lift=lift + .003), .0120, .0055, 7, .0085, root=.12, tip=.5, head=True)

    def over(s, z, stop=-.02, first=2.1, count=9):
        """Points from the back of the neck over the shoulder at z to the front, lying on the clothes; stop is the last angle in the side view."""
        o = np.array((.022, .36, 0)); out = []
        for q in np.linspace(first, stop, count): u = np.array((math.cos(q), math.sin(q), 0)); hit = s.under.ray_cast(Vector(o + u * .45 + (0, 0, z)), Vector(-u))[0]; out.append(np.array(hit) + u * .012)
        return out

    def braid(s, pts, r=.0175, m=34, fish=False, tie=None):
        """A plaited rope of hair: lobes that cross from side to side, with a tie and a brush at the end."""
        p = np.asarray(pts, float); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; k = np.linspace(0, 1, m); p = np.stack([np.interp(k * d[-1], d, c) for c in p.T], 1)
        for turn_ in range(3):
            p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
            for i, q in enumerate(p):
                at, o, _, e = s.under.find_nearest(q.tolist()); o = np.array(o); at = np.array(at)
                if (q - at) @ o < r * .75 and e < .08: p[i] = at + o * r * .75
        n = []
        for q in p: at, o, _, e = s.under.find_nearest(q.tolist()); n.append(unit(q - np.array(at)))
        n = np.array(n)
        for _ in range(6): n[1:-1] = unit(n[:-2] + 2 * n[1:-1] + n[2:])
        f = unit(np.gradient(p, axis=0)); x = unit(np.cross(n, f)); y = np.cross(f, x); size = r * np.interp(k, (0, .06, .80, .93, 1), (.80, 1, .85, .60, .50)); a = np.arange(6) * math.pi / 3; body_ = np.arange(0, m, 3); v, t = grid([p[i] + size[i] * .62 * (np.cos(a)[:, None] * x[i] + .8 * np.sin(a)[:, None] * y[i]) for i in body_], cap=(True, True)); axis = np.r_[np.repeat(p[body_], 6, 0), p[[0]], p[[body_[-1]]]]; v, t = outward(v, t, axis); s.add(v, t, np.tile(s.colour * .40, (len(v), 1)))
        place = lambda d_, u, w: np.array([np.interp(d_, k * d[-1], c) for c in p.T]) + sum(np.array([np.interp(d_, k * d[-1], c) for c in q.T]) * e for q, e in ((x, u), (y, w))); step = r * (.62 if fish else .86); end = d[-1] * .93
        for i in range(int(end / step)):                         # each lobe comes from the outside and dives under the next one in the middle
            o = i * step; g = float(np.interp(o / d[-1], k, size)); sg = 1 if i % 2 else -1; long_ = 2.6 if fish else 2.35; c = np.array([place(max(o + q * step * long_, 0), sg * u * g, w * g) for q, u, w in ((-.45, .80, .10), (-.15, 1.05, .42), (.25, .72, .78), (.62, .10, .66), (.80, -.22, .30))]); s.lobe(c, place(o, 0, 0), step * (.80 if fish else .92), g * .34, s.rnd.uniform(.85, 1.18))
        q = [place(end - .004, 0, w) for w in (0,)][0]; a = np.arange(8) * math.pi / 4; i = int(.93 * (m - 1)); v, t = band(np.array([p[i] + size[i] * .85 * (np.cos(e) * x[i] + np.sin(e) * y[i]) for e in a]), f[i], ((-.006, -.004), (-.006, .002), (.006, .002), (.006, -.004))); s.add(*outward(v, t, p[i], True), np.tile(s.b.who['accent'] if tie is None else tie, (len(v), 1)))
        for i in range(4): e = i * math.pi / 2 + .4; s.strand([p[-3] + (x[-1] * math.cos(e) + y[-1] * math.sin(e)) * r * .25, p[-1] + (x[-1] * math.cos(e) + y[-1] * math.sin(e)) * r * .55 + f[-1] * .01, p[-1] + f[-1] * .045], r * .42, r * .25, 4, .004, closed=True)

    def lobe(s, c, axis, w, h, tone):
        f = unit(np.gradient(c, axis=0)); n = unit(c - axis); side = unit(np.cross(n, f)); n = np.cross(f, side); e = np.array((.45, .95, 1, .8, .25))[:, None]; v, t = grid(np.stack([c - side * w * e - n * h * .5, c + n * h * e, c + side * w * e - n * h * .5], 1), closed=False); v, t = outward(v, t, np.repeat(c - n * .02, 3, 0)); s.add(v, t, s.colour * (tone * np.tile((.66, 1.18, .74), len(c)) * np.repeat((.8, 1, 1.08, .95, .7), 3))[:, None])

    def done(s): s.b.out.add('hair', *(np.concatenate(q) for q in s.free))


def tendrils(s, at, w=.0045):
    """Loose fine strands from the hairline."""
    for a in at: p = s.sweep(a, s.line(a * 1.15, .02), .06, 3); g = p[-1] - s.o; g[1] = 0; g = unit(g); s.strand([*p, p[-1] + g * .007 - (0, .045, 0), p[-1] + g * .002 - (0, .095, 0)], w, .0028, 8, .003, .0040, True, head=True)


def falling(s, a, length, lift, wave, w=.0165, m=9, part=.010):
    """One lock from the parting over the side of the head and down in front of or behind the shoulder."""
    sg = 1 if a > 0 else -1; d = abs(a); u0 = unit(np.array((np.interp(d, (1.0, 1.15, 1.7, 3.1), (.110, .100, .020, -.075)), np.interp(d, (1.0, 1.15, 1.4), (.058, .085, .115)), part * sg + .006 * sg))); h = np.interp(d, *HAIRLINE) + s.up; e = math.asin(np.clip((max(h, .755 + s.up) - s.o[1]) / .110, -1, 1)); g = np.array((math.cos(e) * math.cos(a), math.sin(e), math.cos(e) * math.sin(a))); w_ = math.acos(np.clip(u0 @ g, -1, 1))
    over = unit(unit(u0 + g) + np.array((.05, .22, .10 * sg))); p = [s.out(unit((1 - k) ** 2 * u0 + 2 * k * (1 - k) * over + k * k * g), .004 + lift + .009 * math.sin(math.pi * k)) for k in (0, .25, .5, .75, 1)]; end = d + (-.62 if d < 1.45 else np.interp(d, (1.45, 1.9, 3.1), (1.0, .62, 0))); low = p[-1][1]
    for y in np.arange(low - .045, length, -.045):
        k = ramp(np.array([y]), low - .02, .50)[0]; q = d + (end - d) * k; r = np.array((.112, .086)) * (1 - k) + np.array((.150, .150)) * k; p.append(np.array((.030 - .012 * k + r[0] * math.cos(q), y, r[1] * math.sin(q) * sg)))
    s.strand(p, w, .0045, m, .0110 + lift, wave, True)


def loose_waves(b):
    s = Scalp(b, 101); s.cap()
    for sg in (-1, 1):
        for a in (1.0, 1.05, 1.10, 1.17, *np.linspace(1.27, 3.05, 13)): falling(s, sg * a, .30 + .06 * s.rnd.uniform(-1, 1) - .02 * (a > 1.9), .001, .0095, .0135)
        for a in np.linspace(1.03, 2.95, 9): falling(s, sg * (a + s.rnd.uniform(-.06, .06)), .33 + .06 * s.rnd.uniform(-1, 1), .0070, .0125, .0095)
    s.done()


def high_ponytail(b):
    s = Scalp(b, 102); s.cap(); goal = (-.62, .62, 0); s.swept(goal); fringe(s, -.020); k = s.out(unit(np.array(goal)), .010); v, t = band(np.array([k + (.006 * math.sin(q) * 1.4, .010 * math.sin(q), .017 * math.cos(q)) for q in np.arange(10) * math.pi / 5]), unit(np.array((-.7, .7, 0))), ((-.008, -.004), (-.008, .003), (.008, .003), (.008, -.004))); s.add(*outward(v, t, k, True), np.multiply(s.colour, .4) + .01 * np.ones((len(v), 3)), b.at['Head'])
    for i in range(12):
        z, x = s.rnd.uniform(-1, 1), s.rnd.uniform(-.5, 1); e = s.rnd.uniform(.36, .46); s.strand([k + (.0, .0, .006 * z), k + (-.035, .030 + .010 * x, .012 * z), k + (-.075 - .012 * x, .018 + .010 * x, .022 * z), (-.150 - .016 * x, .74 + s.up, .034 * z), (-.158 - .016 * x, .66 + s.up, .042 * z), (-.150 - .016 * x, .56 + s.up, .044 * z), (-.140 - .014 * x, e, .030 * z)], .0155, .0065, 10, .010, .0070, True)
    s.done()


def fringe(s, z=.022):
    """Loose strands from a side parting past the temples."""
    for sg, ends in ((-1, (.70, .95, 1.15)), (1, (.85, 1.10))):
        for i, e in enumerate(ends):
            u = unit(np.array((.105 - .012 * i, .100, z))); g = s.line(sg * e, -.02 if i else .02); mid = unit(u + g + np.array((.25, .1, .30 * sg))); p = [s.out(unit((1 - k) ** 2 * u + 2 * k * (1 - k) * mid + k * k * g), .006 + .013 * math.sin(k * math.pi)) for k in np.linspace(0, 1, 5)]; d = unit((g * (1, 0, 1))); s.strand([*p, p[-1] + d * .009 - (0, .035, 0), p[-1] + d * .005 - (0, .080 - .012 * i, 0)], .0075, .0040, 10, .0055, .0030, True, root=.5, head=True)


def nape_strands(s, goal_a=2.75, sg=-1):
    """Side parting; everything combed to one side of the nape."""
    g = s.line(sg * goal_a); s.swept(g)
    tendrils(s, (.95, -.95))
    return s.out(g, .006)


def side_braid(b):
    s = Scalp(b, 103); s.cap(); k = nape_strands(s); s.braid([k, k + (.002, -.030, -.010), k + (.012, -.066, -.012), *s.over(-.078, .0, 1.75, 8)], .0200); fringe(s); s.done()


def fishtail_braid(b):
    s = Scalp(b, 104); s.cap(); s.swept((-.95, -.35, 0)); fringe(s); k = s.out(unit(np.array((-.95, -.35, 0))), .010); s.braid([k, (-.115, .655 + s.up, 0), (-.112, .59 + s.up, 0), (-.128, .50 + s.up, 0), (-.132, .42 + s.up, 0), (-.126, .33 + s.up, 0)], .0245, 38, True); s.done()


def side_swept(b):
    """Long waves brought over the left shoulder, with a deep parting on the right."""
    s = Scalp(b, 107); s.cap(); g = s.line(-2.55); s.swept(g, (-.55, math.pi + .4), 22, 10); k = s.out(g, .010); down = [k, k + (.004, -.045, -.018), *s.over(-.088, .05, 2.0, 8)]
    for i in range(14):
        q = [np.array(p) for p in down]; z = s.rnd.uniform(-1, 1); far = s.rnd.uniform(-.03, .035)
        for n in range(1, len(q)): q[n] = q[n] + np.array((0, 0, z * .030 * min(1, n / 5))) + (0, 0, .012 * min(1, n / 5))
        q.append(q[-1] + (.004, -.055 + far, 0)); s.strand(q, .0185, .0070, 10, .005 + .012 * s.rnd.uniform(0, 1), .0090, True)
    for i, a in enumerate(np.linspace(-.35, -1.45, 6)): p = s.sweep(a, s.line(-1.9), .10 if i else .2, 4, .003); s.strand([*p, p[-1] + (.010, -.06, -.012), p[-1] + (.020, -.13, -.006), p[-1] + (.030, -.20 - .02 * i, .006)], .0150, .0060, 9, .006, .0080, True)
    fringe(s, -.030); tendrils(s, (.35, .60, 1.05), .0060); s.done()


def half_up(b):
    s = Scalp(b, 105); s.cap()
    for sg in (-1, 1):
        for a in np.linspace(1.25, 3.05, 13): falling(s, sg * a, .32 + .05 * s.rnd.uniform(-1, 1), .001, .0065, .0145)
        for a in np.linspace(1.6, 2.95, 4): falling(s, sg * a, .36 + .05 * s.rnd.uniform(-1, 1), .0065, .0060, .0145)
    goal = (-.80, .40, 0); s.swept(goal, (-1.45, 1.45), 18, 8, .006); k = s.out(unit(np.array(goal)), .018); a = np.arange(8) * math.pi / 4; v, t = grid([[k + (-x, r * math.cos(q), 1.6 * r * math.sin(q)) for q in a] for x, r in ((-.010, .012), (.002, .015), (.010, .010))], cap=(False, True)); s.add(*outward(v, t, k - (-.02, 0, 0)), np.tile(s.colour * .9, (len(v), 1)) * (1 + .15 * s.rnd.uniform(-1, 1, (len(v), 1))), b.at['Head'])
    for i in range(6): z = (i - 2.5) / 2.5; s.strand([k + (-.008, 0, .008 * z), k + (-.016, -.040, .016 * z), k + (-.012, -.100, .026 * z), k + (-.010, -.170, .030 * z), k + (-.012, -.25, .030 * z)], .0135, .005, 8, .014, .005, True)
    s.done()


def loose_bun(b):
    s = Scalp(b, 106); s.cap(); goal = unit(np.array((-.88, .22, 0))); s.swept(goal, lift=.002); fringe(s, -.018); c = s.out(goal, .020); f = unit(goal); x = np.array((0, 0, 1.)); y = np.cross(f, x)
    for i in range(9):                                          # coils laid around the knot
        a0, tilt = i * 2 * math.pi / 9, .6; p = [c + (x * math.cos(a0 + q) + y * math.sin(a0 + q)) * (.032 - .010 * q / 2.4) + f * (-.006 + .030 * math.sin(q / 2.4 * math.pi / 2)) for q in np.linspace(0, 2.4, 6)]; s.strand_free(p, c, .0140, .0075)
    tendrils(s, (1.35, -1.35, 2.75, -2.6))
    s.done()


def strand_free(s, p, c, w, h):
    """A lock wound around a centre, on nothing."""
    p = np.array(p); n = unit(p - c); f = unit(np.gradient(p, axis=0)); side = unit(np.cross(n, f)); k = np.sin(np.linspace(.25, math.pi - .25, len(p)))[:, None]; v, t = grid(np.stack([p - side * w * k - n * h * .4, p + n * h * k, p + side * w * k - n * h * .4], 1), closed=False); v, t = outward(v, t, c); s.add(v, t, s.colour * (s.rnd.uniform(.8, 1.2) * np.tile((.75, 1.18, .85), len(p)))[:, None], s.b.at['Head'])


Scalp.strand_free = strand_free


def crown_braid(b):
    """One braid laid around the head."""
    s = Scalp(b, 131); s.cap(); s.swept(unit(np.array((-.55, .80, 0))), count=24, second=8); a = np.linspace(-2.75, 2.75, 26); s.braid([s.out(unit(np.array((math.cos(x) * .90, .62 - .10 * math.cos(x), math.sin(x)))), .013) for x in a], .0165, 48); tendrils(s, (1.25, -1.25, 2.8)); s.done()


def low_braids(b):
    """Parted in the middle, a loose braid from the nape over each shoulder."""
    s = Scalp(b, 132); s.cap()
    for sg in (-1, 1):
        g = s.line(sg * 2.45); s.swept(g, (0, math.pi) if sg > 0 else (-math.pi, 0), 13, 5); k = s.out(g, .006); s.braid([k, k + (.002, -.030, .012 * sg), k + (.012, -.066, .014 * sg), *s.over(.082 * sg, .25, 1.75, 7)], .0165, 30)
    fringe(s); s.done()


def short_bob(b):
    """Chin-length hair with a side parting."""
    s = Scalp(b, 133); s.cap()
    for sg in (-1, 1):
        for a in (1.0, 1.08, *np.linspace(1.2, 3.05, 12)): falling(s, sg * a, .598 + .012 * s.rnd.uniform(-1, 1), .002, .002, .0190, 7)
        for a in np.linspace(1.05, 2.95, 7): falling(s, sg * (a + s.rnd.uniform(-.06, .06)), .605 + .012 * s.rnd.uniform(-1, 1), .0080, .003, .0160, 7)
    fringe(s, .030); s.done()


def curls(b):
    """Shoulder-length curls."""
    s = Scalp(b, 134); s.cap()
    for sg in (-1, 1):
        for a in (1.02, *np.linspace(1.25, 3.05, 8)): falling(s, sg * a, .440 + .025 * s.rnd.uniform(-1, 1), .003, .011, .0210, 15)
        for a in np.linspace(1.08, 2.95, 5): falling(s, sg * (a + s.rnd.uniform(-.08, .08)), .455 + .030 * s.rnd.uniform(-1, 1), .0110, .014, .0180, 15)
    s.done()


HAIR_STYLES = dict(loose_waves=loose_waves, high_ponytail=high_ponytail, side_braid=side_braid, fishtail_braid=fishtail_braid, half_up=half_up, loose_bun=loose_bun, side_swept=side_swept, crown_braid=crown_braid, low_braids=low_braids, short_bob=short_bob, curls=curls)


# ---------------------------------------------------------------- women's faces: groomed brows, lashes with a fine liner, even skin with light tints
def lash_line(b, s):
    f = [b.faces[i] for i, g in enumerate(b.groups) if g == f'helper-{s.lower()}-eyelashes-2']; return pick(game(b.mh, b.who), tris(f))[:2]


def make_up(b, tone):
    """Even skin, tinted lips and cheeks, liner along the lashes, optional freckles. Colours only, no painted light."""
    who, v, up = b.who, b.rest, b.who['raise']; side = v * (1, 1, 0) + np.abs(v) * (0, 0, 1); face = v[:, 1] > .60 + up; mean = np.median(tone[face & (v[:, 0] > .05)], 0); eyes = sum(np.exp(-((v - b.eye[s]) ** 2).sum(1) / .022 ** 2) for s in SIDE); tone = mix(tone, mean * (1 + .03 * noise(v, .02, 90))[:, None], .60 * (1 - .5 * eyes.clip(0, 1)))
    mouth = b.mouth; lips = ramp(np.maximum(b.lips['upper'] * ramp(mouth[1] + .0125 - v[:, 1], 0, .003), b.lips['lower']), .10, .34); tone = mix(tone, mean * np.array(who['lip']), .85 * lips)
    cheek = np.exp(-(((side - (.108, .722 + up, .050)) / (.030, .017, .022)) ** 2).sum(1)); tone = mix(tone, tone * (1.08, .74, .72), who['blush'] * 1.6 * cheek)
    if who['freckles']: where = np.exp(-(((side - (.125, .728 + up, .024)) / (.05, .016, .036)) ** 2).sum(1)); tone = mix(tone, tone * (.72, .56, .46), who['freckles'] * where * (speckle(v, 91) > .35))
    a = np.abs(np.arctan2(v[:, 2], v[:, 0] - .030)); line = np.interp(a, *HAIRLINE) + up; soft = ramp(v[:, 1] + .006 * noise(v, .006, 92) + .004 * noise(v, .014, 93), line - .013, line + .004) * (v[:, 0] > -.02); tone = mix(tone, mix(np.tile(np.multiply(who['hair'], .70), (len(v), 1)), tone, np.full(len(v), .25)), .62 * soft)
    for s in SIDE: d = tree(*lash_line(b, s)); near_ = np.array([d.find_nearest(p.tolist())[3] if np.abs(p - b.eye[s]).max() < .04 else 1. for p in v]); tone = mix(tone, (.030, .016, .012), .75 * ramp(near_, .0034, .0010))
    return tone


def face_detail(b, q):
    """Share of detail to keep: all at eyes, lips and nose, little on neck and body."""
    eyes = np.maximum(*(np.exp(-((q - b.eye[s]) ** 2).sum(1) / .024 ** 2) for s in SIDE)); mouth = np.exp(-(((q - b.mouth) / (.03, .017, .030)) ** 2).sum(1)); face = ramp(q[:, 0], .02, .07) * ramp(q[:, 1] - b.who['raise'], .645, .69); brow = np.exp(-((q[:, 1] - b.who['raise'] - .832) / .014) ** 2) * (q[:, 0] > .06); return np.clip(.13 + .36 * face + .25 * brow + .8 * np.maximum(eyes, mouth), 0, 1)


# ---------------------------------------------------------------- men's hair: a clipped coat that fades into the skin at the sides and the nape, and one shaped top for every cut
class Clipped(Scalp):
    """Sides and nape cut with clippers. `top` is how far the hair stands off the head in a direction, `fade` where it turns to skin: two elevations at the sides, two at the nape, and the least share of hair below. `most` is the share at the top of the sides, `high` moves the hairline of the forehead up."""
    edge = MEN_HAIRLINE

    def __init__(s, b, seed, fade, least=0., most=1., high=0.):
        super().__init__(b, seed); s.hat = straw_hat in b.who['wear']; s.fade, s.least = (tuple(max(q - .35, low) for q, low in zip(fade, (-.45, -.30, -.80, -.45))), .05) if s.hat else (fade, least); s.most = most; s.edge = (s.edge[0], tuple(y + high * float(ramp(d, .95, .55)) for d, y in zip(*s.edge)))          # a high fade under a hat looks bald
        a = np.arctan2(b.rest[:, 2], b.rest[:, 0] - s.o[0]); b.scalped |= (b.rest[:, 1] > np.interp(np.abs(a), *s.edge) + s.up + np.interp(np.abs(a), (.95, 1.1), (.009, .016))) & (np.abs(b.rest[:, 2]) < .087); s.laid, s.bare = [], bare(b)

    def top(s, u): return np.zeros(3)

    def share(s, u, soft=0.):
        """0 skin .. 1 full hair in the direction u."""
        e, d = math.asin(np.clip(u[1], -1, 1)), abs(math.atan2(u[2], u[0])); a, b, c, f = s.fade; return float(ramp(e, np.interp(d, (.88, 1.20, 2.0, 3.0), (a, a, a, c)), np.interp(d, (.88, 1.20, 2.0, 3.0), (.30, b, b, f)) + soft))

    def at(s, u, lift=0.):
        """The point on the coat, or lift above it; at the forehead the hair needs a little way to rise."""
        u = unit(np.asarray(u, float)); e, d = math.asin(np.clip(u[1], -1, 1)), abs(math.atan2(u[2], u[0])); low = np.interp(d, (.75, 1.1), (.43, -2)); rise = s.top(u) * ramp(e, low, low + .17); return s.out(u, .0008 + lift + .0016 * s.share(u)) + (np.minimum(rise, .004) if s.hat else rise)

    def over_skin(s, u, colour, q):
        """Hair colour with the skin of the head showing through where the share q is low."""
        i, w = s.b.near(np.array([s.out(x) for x in u])); return mix(np.sqrt((s.bare[i] * w[..., None]).sum(1)), np.sqrt(colour), np.asarray(q)) ** 2          # even steps to the eye, or dark hair would jump to skin

    def coat(s, n=40, rows=(0, .05, .12, .20, .29, .38, .47, .58, .73, .92), tone=.80, grain=.10, front=(.10, .72, 1)):
        """The clipped hair. Where lay() has put a top, the coat dives under it, so nothing can show between them."""
        if s.hat: n, rows = 28, (0, .06, .14, .23, .33, .44, .60)          # the hat hides the rest
        a = np.arange(n) * 2 * math.pi / n; corner = np.array((.78, .88, .98, 1.10, 1.24)); a[[np.abs(a - k).argmin() for k in (*corner, *(2 * math.pi - corner))]] = (*corner, *(2 * math.pi - corner)); u = np.array([[s.line(x, k + (.012 * s.rnd.uniform(-1, 1) if 0 < k < .5 else 0)) for x in a] for k in rows]); v, t = grid([[s.out(q, -.0006) if i == 0 else s.at(q) for q in r] for i, r in enumerate(u)], cap=(False, True)); v, t = outward(v, t, s.o)
        u = np.r_[u.reshape(-1, 3), unit(v[-1] - s.o)[None]]; q = s.least + (s.most - s.least) * np.array([s.share(x) for x in u]); q *= np.r_[np.repeat(np.interp(rows, (0, .05, .12), front), n), 1]; q = q + grain * s.rnd.uniform(-1, 1, len(q)) * 4 * q * (1 - q)
        c = s.over_skin(u, s.colour * (tone * (1 + max(.06, grain) * s.rnd.uniform(-1, 1, len(v))))[:, None], q); under = np.zeros(len(v), bool)
        for top in s.laid:
            for i, x in enumerate(unit(v - s.o)):
                far = top.ray_cast(Vector(s.o), Vector(x), .3)[3]
                r = np.linalg.norm(v[i] - s.o)
                if far and far > r + .0005: v[i] = s.o + x * max(far - .004, min(r, np.linalg.norm(s.out(x, .0015) - s.o))); under[i] = True          # never below the skin
        v, t, use = pick(v, t[~under[t].all(1)]); s.skin_deep = tree(v, t); s.add(v, t, c[use], s.b.at['Head'])

    def lay(s, path, locks=13, m=11, h=.0030, lift=.0030, drift=.10, blunt=False, tone=.92, rim=.22, tip=1., start=.10, dark=.68, solid=False):
        """The long hair on top as one closed surface with grooves between locks of uneven width. path(c, k) is a direction: c -1..1 across, k 0..1 from root to tip; rim is the width of the slope at c = -1, tip the share of hair at the tips. Edges end inside the coat; blunt tips end in a cut edge; solid hair keeps its full colour to every edge."""
        if s.hat: return
        w = s.rnd.uniform(.35, 1.7, locks); e = -1 + 2 * np.r_[0, np.cumsum(w)] / w.sum(); c = np.empty(2 * locks + 1); c[::2] = e; c[1::2] = e[:-1] + np.diff(e) * s.rnd.uniform(.3, .7, locks); ridge = np.arange(len(c)) % 2 == 1
        deep = s.rnd.uniform(.25, 1.3, len(c)); own = np.repeat(s.rnd.uniform(.84, 1.16, locks + 1), 2)[:len(c)]; own[::2] = .95; cut = s.rnd.uniform(-.045, .035, len(c)) if blunt else s.rnd.uniform(-.07, 0, len(c)); rows, tones, us, full = [], [], [], []
        for k in np.r_[0, .025, .08, np.linspace(.17, 1, m - 3)]:
            x = c + drift * noise(np.stack([c * 1.7, np.full(len(c), k * 2.2), 0 * c], 1), 1., 3) * (1 - c * c) * ramp(k, 0, .4); u = np.array([path(a, k * (1 + b)) for a, b in zip(x, cut)]); inside = ramp(1 - c, 0, .22) * ramp(1 + c, 0, rim) * np.interp(k, (0, start / 4, start), (.35, .75, 1)) * (1 if blunt else ramp(1 - k, 0, .17))
            g = noise(np.stack([np.arange(len(c)) * .9, np.full(len(c), k * m / 1.5), 0 * c], 1), 1., 5) if blunt else np.where(ridge, deep, -.8 * deep)          # cropped hair lies in short tufts, long hair in locks
            rows.append([s.out(q, -.0006) if k == 0 or a == -1 and rim < .1 else s.at(q, -.006 + i * (.006 + lift + h * d)) for a, q, i, d in zip(c, u, inside, g)]); tones.append(tone * (1 + inside * (np.interp(g, (-1, 0, 1) if blunt else (-.01, .01), (.54, .92, 1.32) if blunt else (dark + .16 * ramp(k, .4, .1), 1.16)) * own - 1))); us.append(u); full += [1 if solid else i + (1 - i) * (s.least + (s.most - s.least) * s.share(x)) for i, x in zip(inside, u)]
        if blunt: us.append(np.array([path(a, .93) for a in x])); rows.append([s.out(q, -.002) for q in us[-1]]); tones.append(tones[-1] * .55)
        v, t = outward(*grid(rows, closed=False), s.o, True); tones = np.concatenate(tones) * (1 + .07 * s.rnd.uniform(-1, 1, len(v))); q = np.repeat(np.interp(np.linspace(0, 1, len(us)), (.70, 1), (1, tip)), len(c)); q[:len(full)] *= full          # at the edges the colour of the coat
        s.laid.append(tree(v, t)); s.add(v, t, s.over_skin(np.concatenate(us), s.colour * tones[:, None] + .012 * np.tile(ridge, len(us))[:, None] * max(0, 1 - s.colour.max() / .06), q), s.b.at['Head'])

    def curls(s, n, low, h=.0045):
        """Curls packed over the whole top: one closed surface with a knob for every curl and dents where three of them meet. low(d) is the lowest elevation of the curls at the angle d from the front."""
        if s.hat: return
        k = (np.arange(n) + .5) / n; g = np.arange(n) * 2.39996 + s.rnd.uniform(-.22, .22, n); w = np.arccos(1 - .92 * k) * (1 + .03 * s.rnd.uniform(-1, 1, n)); flat = np.stack([w * np.cos(g), w * np.sin(g)], 1); three = np.array(delaunay_2d_cdt([Vector(q) for q in flat], [], [], 0, 1e-6)[2])
        size = s.rnd.uniform(.55, 1.35, n); own = s.rnd.uniform(.84, 1.16, n); lean = s.rnd.uniform(-.055, .055, (n, 2)); pairs = {}; q, high, tones = list(flat + lean), list(h * size), list(1.30 * own)
        for a, b in {tuple(sorted(e)) for f in three for e in zip(f, np.roll(f, 1))}: pairs[a, b] = len(q); q.append((flat[a] + flat[b]) / 2 + s.rnd.uniform(-.022, .022, 2)); high.append(h * s.rnd.uniform(-.45, .35)); tones.append(.80 * (own[a] + own[b]) / 2)
        t = []
        for f in three:
            m = len(q); q.append(flat[f].mean(0)); high.append(-h * s.rnd.uniform(.6, 1.1)); tones.append(.46)
            for a, b in zip(f, np.roll(f, 1)): e = pairs[tuple(sorted((a, b)))]; t += [(a, e, m), (e, b, m)]
        q = np.array(q); w = np.hypot(*q.T); u = np.stack([np.sin(w) * q[:, 0] / w, np.cos(w), np.sin(w) * q[:, 1] / w], 1); d = np.abs(np.arctan2(u[:, 2], u[:, 0])); over = ramp(math.pi / 2 - w - low(d), -.06, .10); v = np.array([s.at(x, -.006 + i * (.0085 + r)) for x, i, r in zip(u, over, high)])
        t = np.array(t); t = t[(over[t] > 0).any(1)]; v, t = outward(v, t, s.o); tones = np.array(tones); share = np.array([i + (1 - i) * s.share(x) for i, x in zip(over, u)]); c = s.over_skin(u, s.colour * tones[:, None] + .012 * (tones > 1)[:, None] * max(0, 1 - s.colour.max() / .06), share); v, t, use = pick(v, t); s.laid.append(tree(v, t)); s.add(v, t, c[use], s.b.at['Head'])

    def parting(s, path, w=.0018, n=14):
        """A narrow line of skin along path, on the coat."""
        if s.hat: return
        u = np.array([path(k) for k in np.linspace(0, 1, n)]); side = unit(np.cross(np.gradient(u, axis=0), u)); u = np.array([[unit(q + e * a * w * k / .1) for e in (-1, 1)] for q, a, k in zip(u, side, np.interp(np.linspace(0, 1, n), (0, .7, 1), (1, .9, .15)))]); v = np.array([[s.o + q * (s.skin_deep.ray_cast(Vector(s.o), Vector(q), .3)[3] + .0016) for q in r] for r in u]); v, t = outward(*grid(v, closed=False), s.o, True); u = u.reshape(-1, 3); s.add(v, t, s.over_skin(u, s.colour, np.full(len(u), .25)), s.b.at['Head'])


def way(*p):
    """Directions k 0..1 along the points p, at an even pace."""
    p = unit(np.array(p, float)); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; return lambda k: unit(np.array([np.interp(k * d[-1], d, q) for q in p.T]))


def buzz_cut(b):
    """One short length; the skin shows through, more towards the ears and the nape."""
    s = Clipped(b, 111, (-.35, .72, -.70, .60), .12); s.coat(44, (0, .04, .09, .14, .20, .27, .34, .41, .48, .56, .65, .76, .88), tone=1.0, grain=.11, front=(.10, .62, .96)); s.done()


def textured_crop(b):
    """High skin fade; short choppy tufts brushed forward into a blunt fringe."""
    s = Clipped(b, 112, (-.02, .52, -.35, .50)); s.top = lambda u: u * (.006 * s.share(u, .12))
    s.lay(lambda c, k: way((-1, .62, .62 * c), (-.75, 1, .72 * c), (-.1, 1, .66 * c), (.5, 1, .62 * c + .06), s.line(.76 * c + .04, .22), s.line(.80 * c, .08), s.line(.78 * c, -.035 + .06 * c * c))(k), 12, 15, .0060, .0036, .20, True, start=.50); s.coat(36, tone=.88, front=(.75, 1, 1)); s.done()


def quiff(b):
    """Faded sides; the front stands up over its whole width and rolls back and to one side."""
    s = Clipped(b, 113, (-.15, .52, -.55, .42)); front_ = lambda u: float(ramp(u[0], -.05, .60)) * float(ramp(abs(u[2]), .86, .52)); s.top = lambda u: s.share(u, .10) * (u * .007 + front_(u) * np.array((.010, .021, .017 * u[2] + .004)))
    s.lay(lambda c, k: way(s.line(.78 * c, 0), s.line(.78 * c + .04, .10), s.line(.78 * c + .12, .24), (.35, 1, .74 * c + .12), (-.30, 1, .78 * c + .08), (-.90, .85, .76 * c), (-1, .40, .60 * c))(k), 10, 13, .0020, .0030, .22); s.coat(front=(.75, 1, 1)); s.done()


def side_part(b):
    """A clean parting on the left, combed over; tapered at the ears and the nape."""
    s = Clipped(b, 114, (-.38, .25, -.75, .15), .04); p = -.42; s.top = lambda u: u * s.share(u, .30) * (.002 + .015 * float(ramp(u[2] - p * u[1], -.02, .34)))
    front, middle, back = way(*[s.line(a, 0) for a in np.linspace(-.44, .78, 7)]), way((.35, 1, p), (.42, 1, .10), (.30, .95, .62), (.05, .55, 1)), way((-.95, 1, p), (-1.05, .95, -.05), (-1, .75, .30), (-.95, .45, .60))
    s.lay(lambda c, k: unit(front(k) * max(0, -c) + middle(k) * (1 - abs(c)) + back(k) * max(0, c)), 11, 12, .0020, .0022, .22, rim=.06, start=.22); s.coat(front=(.75, 1, 1)); s.parting(way(s.line(-.47, .015), (.35, 1, p - .035), (-.60, 1, p - .035))); s.done()


def slick_undercut(b):
    """Everything on top combed straight back from a high forehead, in full colour over the crown; below it, clearly set off, stubble that fades at the nape."""
    s = Clipped(b, 115, (-.45, .15, -.80, .0), 0, .74, .009); s.top = lambda u: u * (.007 * float(ramp(u[1], .42, .66))) + float(ramp(u[0], .15, .55)) * float(ramp(abs(u[2]), .80, .45)) * np.array((-.002, .010, 0))
    s.lay(lambda c, k: way(s.line(.78 * c, 0), s.line(.79 * c, .14), (.55, 1, .84 * c), (-.2, 1, .95 * c), (-.85, .90, .88 * c), (-1, .30 + .25 * c * c, .66 * c))(k), 9, 12, .0016, .0040, .12, start=.05, dark=.80, solid=True); s.coat(front=(.75, 1, 1)); s.done()


def curly_top(b):
    """Short curls packed over the top, faded sides."""
    s = Clipped(b, 116, (-.10, .50, -.45, .40)); s.top = lambda u: u * (.010 * s.share(u, .10) * float(ramp(u[1], .10, .80)))
    s.curls(80, lambda d: np.interp(d, (0, .60, .85, 1.1, 2.0, math.pi), (.38, .36, .28, .42, .46, .34))); s.coat(30, (0, .05, .12, .20, .30, .42, .55, .72, .90), tone=.74, front=(.75, 1, 1)); s.done()


def under_hat(b):
    """Hair that would stand through the straw hat is pressed under it."""
    lean = turn(np.array((0, 0, 1.)), math.radians(7)); spot = np.array((.040, .830, 0)); v = b.out.v[-1]; q = (v - spot) @ lean; lim = np.interp(q[:, 1], (-.004, .003, .050, .081, .093, .104), (0, .003, -.007, -.019, -.034, -.060)); far = np.hypot(q[:, 0] / (.108 + lim), q[:, 2] / (.086 + lim)); on = q[:, 1] > -.004; k = np.where(on, np.minimum(1, 1 / np.maximum(far, 1e-6)), 1); q = q * np.stack([k, 1 + 0 * k, k], 1); q[:, 1] = np.minimum(q[:, 1], .094); b.out.v[-1] = q @ lean.T + spot


MEN_STYLES = dict(textured_crop=textured_crop, quiff=quiff, side_part=side_part, slick_undercut=slick_undercut, curly_top=curly_top, buzz_cut=buzz_cut)


def drawn_brows_and_lashes(b):
    """Straight full brows with a soft end, and lashes on the upper lid."""
    k = np.linspace(0, 1, 13); col = np.array(b.who['hair']) * (.34, .26, .28) + (.018, .010, .006)
    for s, sg in SIDE.items():
        e = b.eye[s]; z = .0125 + .0400 * k; y = e[1] + .0180 + .0032 * ramp(k, 0, .68) - .0065 * ramp(k, .66, 1.1); w = .0036 * np.interp(k, (0, .10, .55, .8, 1), (.55, 1, .85, .55, .10)); rows = []
        for h in (-1, 0, 1): rows.append([np.array(q[0]) + np.array(q[1]) * (.0020 if h == 0 else .0011) for q in (b.solid.ray_cast(Vector((.3, a, c * sg)), Vector((-1, 0, 0))) for a, c in zip(y + h * w, z))])
        v, t = grid(rows, closed=False); v, t = outward(v, t, v - (.05, 0, 0)); b.out.add('brows', v, t, np.minimum(col, .16) * (1 + .15 * speckle(v, 45))[:, None], b.at['Head'])
        v, t = lash_line(b, s); v, t = bent(v, t, count=34) if len(v) > 40 else (v, t); v, t = np.r_[v, v], np.r_[t, t[:, ::-1] + len(v)]; b.out.add('lashes', v, t, (.010, .007, .006), b.at['Head'])


# ---------------------------------------------------------------- people: body, face, skin, hair and the garments in the order they are put on
LIGHT, OLD, MALE_DARK = 'middleage_caucasian_male/middleage_lightskinned_male_diffuse.png', 'old_caucasian_male/old_lightskinned_male_diffuse.png', 'young_african_female/young_darkskinned_female_diffuse.png'
MAN = dict(sex='male', height=1.798, waist=.137, race={'caucasian': 1.}, ages={'young': .72, 'old': .28}, muscle={'averagemuscle': .85, 'maxmuscle': .15}, ideal=.5, shapes=[], beard=full_beard, grey=1., forehead=(.42, .21, .12), tan=(.88, .76, .67), head_detail=1650, glove_detail=180, boot_detail=340, eye_detail=12,
           skin={LIGHT: .6, OLD: .4})
MAN_BODY = [q for q in MAN_FACE if q[0].startswith(('neck', 'torso'))]
# invented faces like those of the women; the first is the approved hemp farmer
MEN = dict(
    man_1=dict(face=MAN_FACE),
    man_2=dict(race={'african': 1.}, ages={'young': .88, 'old': .12}, muscle={'averagemuscle': .6, 'maxmuscle': .4}, face=MAN_BODY + [('head/head-oval', .4), ('chin/chin-width-incr', .35), ('chin/chin-prominent-incr', .3), ('cheek/{}-cheek-bones-incr', .4), ('nose/nose-width3-decr', .15), ('mouth/mouth-upperlip-height-decr', .1)], skin={MALE_DARK: 1.}, tan=(.96, .86, .78), forehead=(.14, .052, .028), iris=(.035, .020, .012), beard=goatee, grey=0., ruddy=.15),
    man_3=dict(race={'asian': .85, 'caucasian': .15}, ages={'young': .92, 'old': .08}, face=MAN_BODY + [('head/head-square', .3), ('chin/chin-width-incr', .25), ('nose/nose-greek-incr', .2), ('cheek/{}-cheek-bones-incr', .45), ('eyes/{}-eye-bag-incr', .15)], skin={LIGHT: .7, 'young_asian_female/young_lightskinned_female_diffuse3.png': .3}, tan=(.92, .80, .66), iris=(.040, .022, .012), beard=stubble, grey=0., ruddy=.4),
    man_4=dict(ages={'young': .97, 'old': .03}, face=MAN_BODY + [('head/head-invertedtriangular', .35), ('head/head-fat-decr', .4), ('nose/nose-greek-incr', .3), ('nose/nose-scale-vert-incr', .3), ('chin/chin-cleft-incr', .5), ('chin/chin-height-incr', .2), ('cheek/{}-cheek-volume-decr', .3), ('eyes/{}-eye-eyefold-down', .15)], skin={LIGHT: 1.}, tan=(.96, .86, .78), iris=(.11, .17, .25), beard=moustache, grey=0., ruddy=.7),
    man_5=dict(race={'caucasian': .6, 'african': .4}, ages={'young': .85, 'old': .15}, muscle={'averagemuscle': .7, 'maxmuscle': .3}, face=MAN_BODY + [('head/head-rectangular', .5), ('chin/chin-width-incr', .5), ('chin/chin-bones-incr', .3), ('nose/nose-hump-incr', .4), ('nose/nose-scale-horiz-incr', .15), ('mouth/mouth-scale-horiz-incr', .3), ('forehead/forehead-temple-decr', .2)], skin={LIGHT: .55, MALE_DARK: .45}, tan=(.96, .84, .72), forehead=(.28, .13, .075), iris=(.075, .040, .018), beard=shaven, grey=.35, ruddy=.3))


# heights the garments were drawn for: sole, knee, hip joint, waist, bust, shoulder, chin; body() measures the same places on each woman
DRAWN, BUST = (-.928, -.417, -.017, .200, .315, .455, .660), .046


def ages(years):
    """Shares of MakeHuman's 25 and 90 year old bodies. Workers are adults: there is no way towards its younger ones."""
    assert years >= 25, 'workers are adults; the youngest body used is 25'
    return {'young': 1 - (years - 25) / 65, 'old': (years - 25) / 65}


# waist: measure-waist-circ and stomach-tone; hips: measure-hips-circ, buttocks-volume, measure-thigh-circ; bust: cup (size and firmness), measure-bust-circ, breast-trans-up, breast-dist
WOMAN_SHAPE = [('torso/measure-waist-circ-decr', .18), ('torso/measure-underbust-circ-decr', .5), ('torso/torso-scale-horiz-decr', .35), ('stomach/stomach-tone-incr', 1.), ('torso/measure-hips-circ-incr', .45), ('buttocks/buttocks-volume-incr', .35), ('legs/measure-thigh-circ-incr', .15),
               ('legs/upperlegs-height-incr', .8), ('legs/lowerlegs-height-incr', .8), ('legs/measure-knee-circ-decr', 1.), ('arms/{}-upperarm-fat-decr', .5), ('arms/{}-upperarm-shoulder-muscle-decr', .4), ('feet/measure-ankle-circ-decr', .4), ('arms/measure-upperarm-circ-decr', .6), ('neck/measure-neck-circ-decr', .5), ('arms/measure-upperarm-length-incr', 1.), ('arms/measure-lowerarm-length-incr', .9), ('torso/measure-shoulder-dist-decr', 1.),
               ('torso/measure-bust-circ-incr', 1.), ('breast/breast-trans-up', 1.), ('breast/breast-dist-decr', .3)]
WOMAN = dict(sex='female', age=26, height=1.77, muscle={'averagemuscle': .8, 'maxmuscle': .2}, ideal=1., cup={'maxcup-averagefirmness': .7, 'maxcup-maxfirmness': .3}, shapes=WOMAN_SHAPE,
             ruddy=.0, glove_detail=180, head_detail=1650, boot_detail=265, eye_detail=10, limit=7450, collar=-9.)
SKIN = 'young_caucasian_female/young_lightskinned_female_diffuse.png', 'young_african_female/young_darkskinned_female_diffuse.png', 'young_asian_female/young_lightskinned_female_diffuse3.png'
BEAUTY = [('cheek/{}-cheek-bones-incr', .7), ('cheek/{}-cheek-volume-decr', .12), ('chin/chin-width-decr', .5), ('head/head-invertedtriangular', .30), ('head/head-fat-decr', .25),
          ('nose/nose-hump-decr', .3), ('nose/nose-scale-horiz-decr', .25), ('eyes/{}-eye-corner2-up', .45), ('eyes/{}-eye-height2-decr', .15), ('eyes/{}-eye-bag-decr', .4), ('neck/neck-scale-horiz-decr', .55), ('neck/neck-scale-depth-decr', .3)]
def mouth(wide, upper, lower, up, flat):
    """A relaxed mouth: width, height of the lips, lift of the corners and how far the lips lie back."""
    return [('mouth/mouth-scale-horiz-incr', wide), ('mouth/mouth-upperlip-height-incr', upper), ('mouth/mouth-lowerlip-height-incr', lower), ('mouth/mouth-angles-up', up), ('mouth/mouth-scale-depth-decr', flat), ('mouth/mouth-trans-backward', flat * .5)]


# invented faces: ancestry shares, own features, skin (picture shares, tint), iris, lip and cheek tint, freckles
FACES = dict(
    vesna=dict(race={'caucasian': 1.}, face=BEAUTY + [('head/head-oval', .45), ('chin/chin-triangle', .25), *mouth(.70, .30, .25, .45, .35)], skin={SKIN[0]: 1.}, tan=(1.00, .90, .82), iris=(.10, .15, .13), lip=(.68, .33, .42), blush=.18, freckles=.45),
    ines=dict(forehead=(.42, .21, .12), race={'caucasian': .75, 'african': .25}, face=BEAUTY + [('head/head-diamond', .35), ('nose/nose-greek-incr', .3), *mouth(1., .35, .35, .35, .45), ('mouth/mouth-cupidsbow-decr', .4)], skin={SKIN[0]: .72, SKIN[1]: .28}, tan=(.93, .82, .70), iris=(.075, .045, .020), lip=(.68, .32, .38), blush=.18, freckles=0.),
    amara=dict(height=1.80, forehead=(.15, .055, .030), race={'african': 1.}, face=BEAUTY + [('head/head-oval', .5), ('nose/nose-nostrils-width-decr', .35), ('nose/nose-width3-decr', .3), *mouth(.55, .10, .15, .40, .40)], skin={SKIN[1]: 1.}, tan=(1.05, .96, .88), iris=(.040, .022, .012), lip=(1.05, .55, .55), blush=.20, freckles=0.),
    lien=dict(height=1.73, race={'asian': 1.}, face=BEAUTY + [('head/head-oval', .3), ('chin/chin-triangle', .35), ('nose/nose-greek-incr', .25), *mouth(1., .20, .10, .60, .60), ('mouth/mouth-cupidsbow-incr', .5)], skin={SKIN[2]: 1.}, tan=(1.00, .92, .82), iris=(.045, .024, .012), lip=(.70, .32, .40), blush=.18, freckles=0.),
    signe=dict(height=1.78, race={'caucasian': .8, 'asian': .2}, face=BEAUTY + [('head/head-rectangular', .25), ('cheek/{}-cheek-bones-incr', .3), ('chin/chin-cleft-incr', .3), ('nose/nose-scale-vert-incr', .3), *mouth(.85, .15, .30, .30, .50), ('mouth/mouth-philtrum-volume-incr', .3), ('forehead/forehead-scale-vert-incr', .2)], skin={SKIN[0]: .8, SKIN[2]: .2}, tan=(1.05, .96, .90), iris=(.12, .19, .27), lip=(.70, .36, .44), blush=.22, freckles=.15))
# ---------------------------------------------------------------- every job, three appearances. Families are what a job needs; the colour set tells its workers apart
def blend(a, b, share):
    return tuple(float(x) for x in np.array(a) * (1 - share) + np.array(b) * share)


def plaid(main):
    """Three yarns of a checked cloth: the colour, a light and a dark one."""
    return main, blend(main, (.60, .56, .46), .72), tuple(np.multiply(main, .22))


def family(kind, main, second, job=''):
    """The pieces of a kind of work in two colours."""
    hide = blend(TAN, second, .40)
    shorts = lambda c, **k: (denim_shorts, dict(colour=c, **k)); under = shorts(tuple(np.multiply(second, .6)), belt=None, top=.104); top = lambda c, **k: (work_top, dict(colour=c, crop=True, **k)); halter = lambda c: (halter_top, dict(colour=c))
    return dict(
        field=(shorts(second), top(main, laced=True), (tall_boots, dict(laced=True)), gloves),
        meadow=(bare_hands, under, (skirt, dict(colour=second, low=-.17, flare=.22, top=.115)), top(main, laced=True), (tall_boots, dict(laced=True))),
        workshop=(bare_hands, shorts(second, belt=None), (knotted_shirt, dict(colours=plaid(main))), tool_belt, laced_boots),
        builder=(bare_hands, top(main), (dungarees, dict(colour=second)), tool_belt, laced_boots),
        mine=(shorts(second, cargo=True, low=-.18, belt=None), halter(main), tool_belt, laced_boots, gloves),
        forge=((snug_trousers, dict(colour=second, top=.128, torn=True)), halter(main), (apron, dict(colour=hide, leather=True, low=-.27)), tall_boots, gloves),
        kitchen=(bare_hands, under, (skirt, dict(colour=second, low=-.20, flare=.20, top=.115)), top(main, laced=True), (apron, dict(colour=WHITE, bib=False, low=-.15)), laced_boots),
        lab=((snug_trousers, dict(colour=second, top=.128)), top(second), (coat, dict(colour=main)), tall_boots, gloves),
        desk=(bare_hands, under, (skirt, dict(colour=second, low=-.24, flare=.10)), (blouse, dict(colour=main, front=.372, bare_shoulders=True)), corset_belt, tall_boots),
        wild=(bare_hands, shorts(second, cargo=True, low=-.18, belt=None), (work_shirt, dict(colour=main, low=.220)), arm_wraps, tool_belt, thigh_strap, laced_boots),
        guard=(bare_hands, shorts(second, cargo=True, low=-.18, belt=None), (armour, dict(colour=main)), *((quiver,) if job == 'bowguard' else ()), tool_belt, thigh_strap, over_knee_boots),
        gunner=(bare_hands, (cargo_trousers, dict(colour=second)), top(tuple(np.multiply(second, .5))), (field_jacket, dict(colour=main)), tool_belt, thigh_strap, (laced_boots, dict(socks=None))))[kind]


def mens_family(kind, main, second, job=''):
    """What men wear for the same work, in the same two colours."""
    hide = blend(np.multiply(LEATHER, 1.6), second, .35); at = .0758; T = lambda a=main, c=second, **k: (shirt_and_trousers, dict(shirt_colour=a, trousers_colour=c, **k)); belt = (waistband, dict(colour=LEATHER, at=at, buckle=True)); pouches = (tool_belt, dict(at=at)); pale = dict(mud=.3, detail=(820, 600))
    return dict(
        field=(T(), belt_and_buttons, boots_with_soles, gloves, straw_hat),
        meadow=(bare_hands, T(), belt_and_buttons, boots_with_soles, straw_hat),
        workshop=(bare_hands, T(plaid(main), mud=.3), pouches, boots_with_soles),
        builder=(bare_hands, T(**pale), (dungarees, dict(colour=second, trousers=False)), pouches, boots_with_soles),
        mine=(T(**pale), (vest, dict(colour=hide, gap=.021, hole=.45, high=.038)), pouches, boots_with_soles, gloves),
        forge=(T(**pale), belt, (apron, dict(colour=hide, leather=True, low=-.30)), boots_with_soles, gloves),
        kitchen=(bare_hands, T(**pale), belt, (apron, dict(colour=WHITE, low=-.26)), boots_with_soles),
        lab=(T(second, CHARCOAL, **pale, cuff=main), (coat, dict(colour=main, gap=.022, W=.088, high=.030, sleeve=1.17)), belt, boots_with_soles, gloves),
        desk=(bare_hands, T(blend(main, (.60, .56, .46), .80), second, **pale), belt, (vest, dict(colour=main, gap=.021, hole=.45, high=.038)), boots_with_soles),
        wild=(bare_hands, T(**pale), (vest, dict(colour=hide, gap=.021, hole=.45, high=.038)), pouches, boots_with_soles),
        guard=(bare_hands, T(blend(main, SAND, .75), second, **pale), (armour, dict(colour=main, gap=.020)), *((quiver,) if job == 'bowguard' else ()), pouches, boots_with_soles),
        gunner=(bare_hands, T(blend(main, SAND, .75), second, **pale, cuff=main), (field_jacket, dict(colour=main, gap=.028, low=.170, high=.030)), (pockets, dict(colour=second)), pouches, boots_with_soles))[kind]
def person(r, job):
    """Everything worker() needs to build a row of the table."""
    import outfits
    import things
    woman = r['sex'] == 'f'; hat = not woman and r['kind'] in ('field', 'meadow'); clothes = (family if woman else mens_family)(r['kind'], r['main'], r['second'], job); hair = ((HAIR_STYLES if woman else MEN_STYLES)[r['style']], *((under_hat,) if hat else ()), drawn_brows_and_lashes if woman else brows)
    return dict(WOMAN if woman else MAN, **{**(FACES if woman else MEN)[r['face']], 'hair': HAIR_COLOURS[r['hair']], 'accent': r['accent'], 'material': r['material'], 'belt': r['belt'], 'extras': r['extras'], 'wear': (*clothes, outfits.finish, clothes_on, outfits.small_things, *hair, outfits.head_things), 'job': job, 'holds': things.holds(job)})


def __getattr__(name):
    if name == 'JOBS': return jobs()                       # read when it is needed: outfits.py needs this file first
    raise AttributeError(name)


def jobs():
    """{job: its three people} as people.tsv has them."""
    import outfits
    return outfits.read()


def people():
    return {r['name']: person(r, job) for job, rows in jobs().items() for r in rows}


# ---------------------------------------------------------------- bodies for the ragdoll: the same person on the game's 16 bones
FALLEN = dict(Hips=(0, 0, 0), Middle=(0, .15, 0), Torso=(0, .30, 0), Head=(0, .675, 0), UpperArm=(0, .575, .26), LowerArm=(0, .186, .26), Hand=(0, -.14, .26), UpperLeg=(0, -.075, .11), LowerLeg=(.06, -.475, .11), Foot=(0, -.84, .11))


def corpse(path, b, own):
    """The dressed body without its things, hanging in the rest pose of the game's skeleton, with a third of the detail. A triangle over two bones is written once for each of them: the importer cannot light it otherwise."""
    import gen, glb, things
    old = {k + s: (np.eye(3)[None], np.array([np.multiply(p, (1, 1, SIDE.get(s, 1)))], float)) for k, p in FALLEN.items() for s in (SIDE if p[2] else ('',))}; hands = {s: seat(b.fit[s], s, 0., PALM, s in b.who['holds']) for s in SIDE}; R, _, _ = refit(old, {**b.fit, **b.girth}, hands); R['Lids'] = R['Head']
    at, plain = {}, {}; names = glb.read(gen.J + 'harry.glb')['bones']
    for name, parent, pivot, mixed in joints(b.fit):
        if name in ITEMS: continue
        M, o = at.get(parent, (np.eye(3), np.zeros(3))); p = M @ np.array(pivot, float) + o; M = M @ (part_turn(T(R[mixed[0]]) @ R[mixed[1]], mixed[2])[0] if mixed else (T(R[parent]) @ R[name])[0] if parent else R[name][0]); at[name] = M, p - M @ np.array(pivot, float)
        k = (mixed[1] if mixed[2] > .4 else mixed[0]) if mixed else name; side = k[-1] if k[-1] in 'LR' and k != 'Lids' else ''; k = k[:-1] if side else k; k = {'Lids': 'Head', 'Clavicle': 'Torso', 'Shoulder': 'UpperArm', 'Twist1': 'LowerArm', 'Twist2': 'LowerArm'}.get(k, k); plain[name] = k if k == 'Torso' else k + side
    turns, moves, to = (np.array([f(n) for n in b.order[:-4]]) for f in (lambda n: at[n][0], lambda n: at[n][1], lambda n: names.index(plain[n]))); m = gen.Mesh(names)
    for name, v, t, c, j in list(zip(b.out.names, b.out.v, b.out.t, b.out.c, b.out.j))[:own]:
        if name in ('lids', 'lashes', 'buttons', 'laces', 'boot laces'): continue
        t = np.asarray(t) - sum(map(len, b.out.v[:next(i for i, q in enumerate(b.out.v) if q is v)])); q, f = bent(v, t, count=max(40, int(len(v) * .33))) if len(v) > 60 else (v, t); i = near_vertex(v, q); J = j[i]; p = np.einsum('nij,nj->ni', turns[J], q) + moves[J]; J = to[J]
        for k in np.unique(J):
            on = (J[f] == k).any(1) | (names[k] == 'Hips') & (name in ('shorts', 'trousers')) & (p[f][:, :, 1] > -.20).all(1)          # the seat stays closed when the legs part
            z, g, w = pick(p, f[on]); m.raw(z, np.clip(c[i][w] * GRADE, 0, 1), np.full(len(z), k), g)
    gen.write(path, m, glb.read(gen.J + 'harry.glb'), False)


def worker(assets, who):
    import things
    b = body(assets, who); out = b.out
    for p in who['wear']: piece, how = p if isinstance(p, tuple) else (p, {}); piece(b, **how)
    head(b); own = len(out.v); things.attach(b, who['job'], who['sex'] == 'female'); wrong = [n for n, v, c in zip(out.names, out.v, out.c) if not (np.isfinite(v).all() and np.isfinite(c).all())]; assert not wrong, wrong; print(out.count, out.n, 'vertices', sum(map(len, out.t)), 'triangles'); assert b.fit and out.n < 65536
    return b, own


if __name__ == '__main__' and 'bpy' in sys.modules:
    sys.modules['human'] = sys.modules['__main__']           # things.py and outfits.py import this very copy
    import bmesh
    import bpy
    from mathutils.geometry import convex_hull_2d, delaunay_2d_cdt
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from mathutils.kdtree import KDTree
    job, assets, *names = sys.argv[sys.argv.index('--') + 1:]
    if job == 'skeleton':
        found = {}
        for sex, who in (('male', dict(MAN, **MEN['man_1'])), ('female', dict(WOMAN, **FACES['vesna']))): b = body(assets, dict(who, canon=True)); ids = {}; [ids.setdefault(g, set()).update(f) for g, f in zip(b.groups, b.faces)]; plain = lambda q: {k: plain(x) for k, x in q.items()} if isinstance(q, dict) else np.asarray(q).round(6).tolist(); found[sex] = dict(marks=plain([game(b.mh[i].mean(0)[None], b.who)[0] for i in marks(ids)]), fit={s: {k: plain(q) for k, q in p.items() if k != 'grip'} for s, p in b.fit.items()})
        with open(SKELETON, 'w') as f: json.dump(found, f)
    elif job == 'model':                                         # OUT.glb ...: all in one start of Blender
        who = people()
        for out in names:
            bpy.ops.wm.read_factory_settings(use_empty=True); b, own = worker(assets, who[os.path.basename(out)[:-4]]); w = b.out; skin(out, *(np.concatenate(q) for q in (w.v, w.c, w.j, w.t)), b.order)
            far = []                                         # how thick the dressed forearms are
            for s in SIDE: e, w_ = (np.array(b.fit[s][k]) for k in ('elbow', 'wrist')); v = np.concatenate(w.v[:own]); on = np.isin(np.concatenate(w.j[:own]), [b.at[k + s] for k in ('LowerArm', 'Twist1', 'Twist2')]); far.append(np.percentile(np.linalg.norm(np.cross(v[on] - e, unit(w_ - e)), axis=1), 90))
            b.girth['body']['arm'] = round(float(np.clip(max(far), .032, .060)), 4)
            with open(out[:-3] + 'json', 'w') as f: json.dump(dict(sex=b.who['sex'], job=b.who['job'], parts=[[n, len(v)] for n, v in zip(w.names, w.v)], **b.girth), f)
            corpse(out[:-4] + '_dead.glb', b, own)
