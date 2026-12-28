"""Realistic worker: one seamless MakeHuman body, worn clothes and a skeleton with in-between bones that every existing clip can drive.

  blender -b --python human.py -- model ASSETS OUT.glb     builds the hemp farmer and OUT.json, the measures of his skeleton
  python human.py clip OUT.json CLIP.glb NEW.glb           refits an existing clip to that skeleton
  python human.py check OUT.glb                            shows that the importer keeps the normals

ASSETS is a copy of MPFB 2.0.18 data, all of it CC0. Stated in the file itself or in its asset pack:
  base.obj                                                 MakeHuman base mesh hm08 with its joint and helper groups, Data Collection AB, J. Palmius, J. Hauquier
  rigs/standard/weights.game_engine.json                   MakeHuman weights
  clothes/male_casualsuit01, skins/middleage_caucasian_male, skins/old_caucasian_male     pack makehuman_system_assets
  clothes/toigo_ankle_boots_male                           pack shoes01, author Toigo
Without a note in the file, but declared CC0 by MakeHuman (static.makehumancommunity.org, "What changed regarding the license in 2020?"):
  targets/*                                                body and face shapes of the same base mesh
Hat, hair, beard, eyes, glove cuffs, belt, buttons, rolled cuffs and sickle are made here.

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

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb

FPS = 24
SIDE = {'L': -1, 'R': 1}
ITEMS = ['ItemAL', 'ItemAR', 'ItemBL', 'ItemBR']
SPINE = {'Hips': (0, 0, 0), 'Middle': (0, .15, 0), 'Torso': (0, .30, 0), 'Head': (0, .675, 0)}
TOOL_ANGLE = .55                                              # jobkit.ANGLES default: a held tool points this far above the horizon


# ---------------------------------------------------------------- skeleton
def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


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
    """[(name, parent, pivot, (from, to, share) or None)]; pivots are places on the resting body."""
    out = [('Hips', None, SPINE['Hips'], None)]

    def chain(a, b, pivot, n):
        out.extend((f'{b}{k}', a, pivot, (a, b, k / (n + 1))) for k in range(1, n + 1)); out.append((b, a, pivot, None))
    chain('Hips', 'Middle', SPINE['Middle'], 1); chain('Middle', 'Torso', SPINE['Torso'], 1); chain('Torso', 'Head', SPINE['Head'], 3)
    for s in SIDE:
        p = fit[s]
        chain('Torso', 'Clavicle' + s, p['clavicle'], 1); chain('Clavicle' + s, 'Shoulder' + s, p['shoulder'], 4); chain('Shoulder' + s, 'UpperArm' + s, p['shoulder'], 1); chain('UpperArm' + s, 'LowerArm' + s, p['elbow'], 3)
        out.extend((f'Twist{k}{s}', 'LowerArm' + s, p['wrist'], None) for k in (1, 2)); chain('Twist2' + s, 'Hand' + s, p['wrist'], 1)
        chain('Hips', 'UpperLeg' + s, p['hip'], 4); chain('UpperLeg' + s, 'LowerLeg' + s, p['knee'], 3); chain('LowerLeg' + s, 'Foot' + s, p['ankle'], 1)
    return out + [(q, 'Hand' + q[-1], (0, 0, 0), None) for q in ITEMS]


def two_bones(a, target, l1, l2, hint):
    """Joint positions of a limb that reaches for the target and bends towards the hint, with its hinge axis."""
    d = target - a; n = np.linalg.norm(d, axis=-1, keepdims=True); d = d / n; reach = np.clip(n, abs(l1 - l2) * 1.05, (l1 + l2) * .9985)
    x = (l1 * l1 - l2 * l2 + reach * reach) / (2 * reach); y = np.sqrt(np.maximum(l1 * l1 - x * x, 1e-10))
    out = unit(hint - d * (hint * d).sum(-1, keepdims=True))
    return a + d * x + out * y, a + d * reach, -np.cross(d, out)


def limb(rest, now, hinge0, hinge):
    return [basis(unit(now[i + 1] - now[i]), hinge) @ T(basis(unit(rest[i + 1] - rest[i]), hinge0)) for i in (0, 1)]


def refit(old, fit):
    """Rotations of the new bones: hands and feet stay where the old clip has them, shoulders and hips sit where a real body has them."""
    P = {k: np.array(v, float) for k, v in SPINE.items()}; R = {k: old[k][0] for k in P}
    miss = {}
    for s, sg in SIDE.items():
        p = {k: np.array(v) for k, v in fit[s].items()}
        for near, far, end, body, mid, first in (('shoulder', 'wrist', 'Hand', 'Torso', 'elbow', 'Arm'), ('hip', 'ankle', 'Foot', 'Hips', 'knee', 'Leg')):
            G, at = old[end + s]; B, bp = old[body]; up, low = 'Upper' + first + s, 'Lower' + first + s
            a = bp + (p[near] - P[body]) @ T(B); target = at + np.einsum('nij,j->ni', G, p[far + '_at']); rest = [p[near], p[mid], p[far]]
            l1, l2 = np.linalg.norm(rest[1] - rest[0]), np.linalg.norm(rest[2] - rest[1])
            bias = np.array((-.04, 0, .016 * sg) if first == 'Arm' else (.05, 0, 0))
            hint = old[low][1] - (old[up][1] + at) / 2 + bias @ T(B)
            if first == 'Arm':                                # a quarter of the arm's swing comes from the shoulder blade
                u0 = unit(rest[1] - rest[0]); swing = lambda: from_to(u0, np.einsum('ni,nij->nj', unit(two_bones(a, target, l1, l2, hint)[0] - a), B))
                C = R['Clavicle' + s] = B @ part_turn(swing(), .25); a = bp + (p['clavicle'] - P[body]) @ T(B) + (p[near] - p['clavicle']) @ T(C); R['Shoulder' + s] = B @ swing()
            e, w, h = two_bones(a, target, l1, l2, hint)
            _, _, h0 = two_bones(rest[0], rest[2], l1, l2, rest[1] - (rest[0] + rest[2]) / 2 if first == 'Arm' else np.array((1., 0, 0)))
            R[up], R[low] = limb(rest, [a, e, w], h0, h); R[end + s] = G @ p['turn'] if first == 'Arm' else G
            miss[end + s] = np.linalg.norm(w - target, axis=1).max()
        d = T(R['LowerArm' + s]) @ R['Hand' + s]; axis = unit(p['wrist'] - p['elbow'])
        for k in (1, 2): R[f'Twist{k}{s}'] = R['LowerArm' + s] @ part_turn(d, k / 2, axis)
    return R, miss


def read_clip(path):
    raw = open(path, 'rb').read(); n = struct.unpack('<I', raw[12:16])[0]; j = json.loads(raw[20:20 + n]); b = raw[28 + n:]; clips = {}
    for a in j['animations']:
        ch = {(j['nodes'][c['target']['node']]['name'], c['target']['path']): glb._acc(j, b, a['samplers'][c['sampler']]['output']).astype(float) for c in a['channels']}
        n = max(map(len, ch.values())); ch = {k: v if len(v) == n else np.repeat(v[:1], n, 0) for k, v in ch.items()}; pose = {}

        def go(i, R, P):
            q = j['nodes'][i]; k = q['name']; r = to_mat(ch[k, 'rotation']); R, P = R @ r, P + np.einsum('nij,nj->ni', R, ch[k, 'translation']); pose[k] = R, P
            for c in q.get('children', ()): go(c, R, P)
        go(next(i for i, q in enumerate(j['nodes']) if q['name'] == 'Hips'), np.eye(3)[None].repeat(n, 0), np.zeros((n, 3)))
        clips[a['name']] = pose, {q: ch[q, 'translation'] for q in ITEMS if (q, 'translation') in ch}
    return clips


class Writer:
    """Collects the binary part of a GLB."""
    def __init__(s, j): s.j, s.buf = {**j, 'bufferViews': [], 'accessors': []}, bytearray()

    def add(s, arr, kind, code=5126, limits=False):
        a = np.asarray(arr, {5126: np.float32, 5123: np.uint16, 5121: np.uint8}[code]); s.j['bufferViews'].append({'buffer': 0, 'byteOffset': len(s.buf), 'byteLength': a.nbytes})
        q = {'bufferView': len(s.j['bufferViews']) - 1, 'componentType': code, 'count': len(a), 'type': kind}
        if limits: v = a.reshape(len(a), -1); q.update(min=v.min(0).tolist(), max=v.max(0).tolist())
        s.j['accessors'].append(q); s.buf += a.tobytes() + b'\0' * (-a.nbytes % 4)
        return len(s.j['accessors']) - 1

    def save(s, path):
        s.j['buffers'] = [{'byteLength': len(s.buf)}]; js = json.dumps(s.j, separators=(',', ':')).encode(); js += b' ' * (-len(js) % 4)
        with open(path, 'wb') as f: f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(s.buf)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(s.buf), 0x004E4942) + s.buf)


def extend(fit, src, dst):
    """Writes an existing clip file again for the new skeleton. A bone is a turning node at the joint with a still child that moves the pivot back."""
    J = joints(fit); at = {}; nodes = [{'name': 'Armature', 'children': [1]}]
    for name, parent, pivot, _ in J:
        at[name] = len(nodes) + (name not in ('Hips', *ITEMS)); q = {'name': name, 'children': []}
        if parent: nodes[at[parent]]['children'].append(len(nodes))
        if at[name] != len(nodes): nodes.append({'name': name + 'Pivot', 'translation': list(pivot), 'children': [at[name]]}); q['translation'] = [-x for x in pivot]
        nodes.append(q)
    for q in nodes:
        if not q['children']: del q['children']
    out = Writer({'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'name': 'Scene', 'nodes': [0]}], 'nodes': nodes, 'skins': [{'name': 'Armature', 'joints': [at[q[0]] for q in J]}], 'animations': []}); report = {}
    for clip, (old, items) in read_clip(src).items():
        R, miss = refit(old, fit); report[clip] = {k: round(float(v), 3) for k, v in miss.items()}; n = len(R['Hips']); a = {'name': clip, 'channels': [], 'samplers': []}; times = {}

        def key(node, path, v, keep):
            if np.ptp(v, axis=0).max() < 1e-5: keep = np.array((0, n - 1)); v = v[[0, 0]]
            else: v = v[keep]
            t = times.setdefault(tuple(keep), None) or out.add(keep / FPS, 'SCALAR', limits=True); times[tuple(keep)] = t
            a['samplers'].append({'input': t, 'output': out.add(v, f'VEC{v.shape[1]}'), 'interpolation': 'LINEAR'}); a['channels'].append({'sampler': len(a['samplers']) - 1, 'target': {'node': node, 'path': path}})
        every = np.arange(n); half = np.unique(np.r_[every[::2], n - 1])          # in-between bones touch nothing, every other frame is enough
        key(at['Hips'], 'rotation', to_quat(R['Hips']), every); key(at['Hips'], 'translation', old['Hips'][1], every)
        for name, parent, _, mix in J[1:]:
            if name in ITEMS:
                key(at[name], 'translation', items.get(name, np.zeros((n, 3))) @ np.array(fit[name[-1]]['turn']), every); continue
            m = part_turn(T(R[mix[0]]) @ R[mix[1]], mix[2]) if mix else T(R[parent]) @ R[name]
            key(at[name] - 1, 'rotation', to_quat(m), half if mix else every)
        out.j['animations'].append(a)
    out.save(dst)
    return report


def skin(path, P, C, joint, tri, names):
    nodes = [{'name': 'Hips', 'children': list(range(1, len(names)))}] + [{'name': n} for n in names[1:]]; n = len(P); assert len(tri) * 3 < 65536 and names[0] == 'Hips'     # the importer gives every triangle its own corners and indexes them with 16 bits
    nodes += [{'name': 'Worker', 'mesh': 0, 'skin': 0}, {'name': 'Armature', 'children': [len(names), 0]}]
    w = Writer({'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'name': 'Scene', 'nodes': [len(names) + 1]}], 'nodes': nodes})
    four = np.zeros((n, 4)); four[:, 0] = joint; one = np.zeros((n, 4)); one[:, 0] = 1
    at = {'POSITION': w.add(P, 'VEC3', limits=True), 'COLOR_0': w.add(np.c_[np.clip(C, 0, 1) * 65535, np.full(n, 65535)].round(), 'VEC4', 5123), 'JOINTS_0': w.add(four, 'VEC4', 5121), 'WEIGHTS_0': w.add(one, 'VEC4')}
    w.j['meshes'] = [{'name': 'Worker', 'primitives': [{'attributes': at, 'indices': w.add(np.asarray(tri).ravel(), 'SCALAR', 5123)}]}]
    w.j['skins'] = [{'name': 'Armature', 'joints': list(range(len(names))), 'inverseBindMatrices': w.add(np.tile(np.eye(4).ravel(), (len(names), 1)), 'MAT4')}]
    w.save(path)


def normals(p, tri):
    n = np.zeros_like(p); f = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])
    for i in range(3): np.add.at(n, tri[:, i], f)
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


def check(path):
    """Degrees between the true facing of triangles over two bones and what the importer computes, with the bones at the origin and at the joints."""
    g = glb.read(path); fit = json.load(open(path[:-3] + 'json')); node = {q['name']: q for q in g['json']['nodes']}; t = g['idx']; j = g['joint'][:, 0][t]; seam = np.ptp(j, axis=1) > 0; res = {}
    face = lambda c: unit(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]) + 1e-15); good = face(g['pos'][t])
    for name, at in (('origin', [node[b].get('translation', (0, 0, 0)) for b in g['bones']]), ('joints', [q[2] for q in joints(fit)])):
        d = np.degrees(np.arccos(np.clip((face(g['pos'][t] - np.array(at, float)[j]) * good).sum(1), -1, 1)))[seam]; res[name] = d.max(); print(f'bones at {name}: {len(d)} triangles over two bones, {(d > 5).sum()} turned by more than 5 degrees, worst {d.max():.2f}')
    assert g['bones'] == [q[0] for q in joints(fit)] and res['origin'] < .1 < res['joints']


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] in ('clip', 'check'):
    if sys.argv[1] == 'clip': print(extend(json.load(open(sys.argv[2])), *sys.argv[3:5]))
    else: check(sys.argv[2])


# ---------------------------------------------------------------- body
SCALE, SOLE, LOW, BACK = .1034, -.928, -8.35, .133           # MakeHuman decimetres to the game's metres; the boot soles stand on SOLE
LOOK = [('nose/nose-hump-incr', .35), ('nose/nose-scale-horiz-incr', .25), ('nose/nose-point-down', .2), ('head/head-rectangular', .35), ('chin/chin-width-incr', .3), ('chin/chin-prominent-incr', .2),
        ('forehead/forehead-temple-decr', .2), ('mouth/mouth-laugh-lines-in', .5), ('mouth/mouth-upperlip-height-decr', .15), ('neck/neck-scale-horiz-incr', .25), ('torso/torso-scale-horiz-decr', .45), ('torso/torso-muscle-dorsi-decr', .5),
        *((f'{d}-{n}', w) for d, n, w in (('cheek/{}', 'cheek-bones-incr', .5), ('cheek/{}', 'cheek-volume-decr', .35), ('eyes/{}', 'eye-bag-incr', .35), ('eyes/{}', 'eye-eyefold-down', .3), ('ears/{}', 'ear-wing-incr', .3)))]


def game(v):
    return np.stack([(v[:, 2] - BACK) * SCALE, (v[:, 1] - LOW) * SCALE + SOLE, -v[:, 0] * SCALE], 1)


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


def curl(v, joint, weights, side, bend, holds):
    """Poses the fingers; returns the hand's measures: wrist, middle of the grip, direction of a held handle, palm normal."""
    s = side.lower(); F = {k: [joint(f'{s}-finger-{k}-{i}') for i in (1, 2, 3, 4)] for k in range(1, 6)}; wrist = joint(s + '-hand')
    palm = unit(np.cross(F[2][0] - wrist, F[5][0] - wrist)); mid = F[3]; palm = palm * np.sign((mid[3] - mid[0]) @ palm - unit(mid[1] - mid[0]) @ palm * np.linalg.norm(mid[3] - mid[0])); out = v.copy(); held = []

    def move(name, turns):
        for i, (M, O) in enumerate(turns, 1):
            for n, w in weights[f'{name}_0{i}_{s}']: out[int(n)] += w * (v[int(n)] @ M.T + O - v[int(n)])
    for k, name in enumerate(('index', 'middle', 'ring', 'pinky'), 2):
        J = F[k]; M, O = np.eye(3), np.zeros(3); turns, pts = [], []
        for i in range(3):
            A = turn(np.cross(unit(J[i + 1] - J[i]), palm), bend[i] * (1 + .05 * (k - 3))); pts.append(J[i] @ M.T + O); O = O + (J[i] - J[i] @ A.T) @ M.T; M = M @ A; turns.append((M, O))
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


def eyeball(c, helper):
    """Front of an eye: cornea, pupil, iris with fibres, veined white; rings close where the colour changes."""
    r = (helper[:, 1].max() - helper[:, 1].min()) / 2; c = helper.mean(0) * (0, 1, 1) + (helper[:, 0].max() - r, 0, 0); n = 14; rings = []; col = []
    for a, k in ((.10, 'p'), (.19, 'p'), (.22, 'i'), (.33, 'i'), (.45, 'l'), (.50, 'w'), (.85, 'w'), (1.45, 'v')):
        q = np.arange(n) * 2 * math.pi / n; b = r * (1 + .05 * max(0, 1 - (a / .5) ** 2)); rings.append(np.stack([np.full(n, math.cos(a) * b), math.sin(a) * r * np.sin(q), math.sin(a) * r * np.cos(q)], 1) + c)
        col.append(np.array({'p': (.004, .004, .004), 'i': (.10, .13, .10), 'l': (.035, .045, .04), 'w': (.62, .57, .52), 'v': (.50, .30, .25)}[k]) * (1 + (.25 if k == 'i' else .03) * np.cos(q * 5 + a * 9))[:, None])
    v, t = grid(rings, cap=(True, False)); return *([v, np.r_[np.concatenate(col), [(.004, .004, .004)]]]), outward(v, t, c)[1]


# ---------------------------------------------------------------- the hemp farmer
HAIR, LINEN, WOOL, LEATHER, GLOVE, STRAW = (.075, .040, .020), (.50, .425, .30), (.105, .078, .050), (.085, .038, .016), (.30, .165, .070), (.56, .41, .20)
STEEL, IRON, WOOD, MUD, HEMP = (.42, .43, .43), (.10, .095, .09), (.26, .135, .055), (.20, .145, .085), (.10, .13, .055)


class Worker:
    """Collects parts; every vertex follows one bone, chosen from the body's smooth weights or given for stiff parts."""
    def __init__(s): s.v, s.t, s.c, s.j, s.n = [], [], [], [], 0; s.count = {}

    def add(s, name, v, t, c, j):
        c = np.broadcast_to(c, (len(v), 3)); j = np.broadcast_to(j, len(v)); s.v.append(v); s.t.append(np.asarray(t) + s.n); s.c.append(c); s.j.append(j); s.n += len(v); s.count[name] = s.count.get(name, 0) + len(v)


def speckle(v, seed=0):
    return np.random.default_rng(seed).uniform(-1, 1, len(v))


def cloth(v, col, seed, dirt):
    """Woven colour: uneven yarn, faded and darker patches, mud where dirt is near 1."""
    k = 1 + .10 * noise(v, .05, seed) + .07 * noise(v, .012, seed + 1) + .06 * speckle(v, seed); return mix(np.asarray(col) * k[:, None], np.asarray(MUD) * (1 + .2 * noise(v, .02, seed + 2))[:, None], dirt)


def worker(assets):
    mh, uv, faces, uvs, groups = obj(assets + '/base.obj'); m = assets + '/targets/macrodetails/'
    for age, a in (('young', .72), ('old', .28)):
        shape(mh, f'{m}caucasian-male-{age}', a)
        for muscle, b in (('averagemuscle', .85), ('maxmuscle', .15)):
            shape(mh, f'{m}universal-male-{age}-{muscle}-averageweight', a * b); shape(mh, f'{m}proportions/male-{age}-{muscle}-averageweight-idealproportions', a * b * .5)
    for n, w in LOOK:
        for s in ('l', 'r') if '{}' in n else ('',): shape(mh, f'{assets}/targets/{n.format(s)}', w)
    mh[:, 1] -= .10 * ramp(np.abs(mh[:, 0]), .6, 2.0) * np.maximum(ramp(mh[:, 1], 3.2, 4.8), np.abs(mh[:, 0]) > 2.9)          # relaxed shoulders: the base mesh holds its arms out
    ids = {}; [ids.setdefault(g, set()).update(f) for g, f in zip(groups, faces)]; W = json.load(open(assets + '/rigs/standard/weights.game_engine.json'))['weights']
    joint = lambda n: mh[list(ids['joint-' + n])].mean(0)
    J = lambda n: game(joint(n)[None])[0]
    jacket, jf = worn(mh, assets + '/clothes/male_casualsuit01'); boots, bf = worn(mh, assets + '/clothes/toigo_ankle_boots_male')
    fit, posed = {}, mh
    for s, sg in SIDE.items():
        q = s.lower(); held = s == 'R'
        posed, wrist, grip, bar, palm = curl(posed, joint, W, s, (1.05, 1.35, .75) if held else (.42, .55, .30), held)
        flip = lambda d: np.array((d[2], d[1], -d[0])); wrist, grip = J(q + '-hand'), game(grip[None])[0]
        A = basis(np.array((math.cos(TOOL_ANGLE), math.sin(TOOL_ANGLE), 0)), np.array((0, 0, -float(sg)))) @ basis(flip(bar), flip(palm)).T
        ankle = J(q + '-ankle'); fit[s] = dict(clavicle=J(q + '-clavicle'), shoulder=J(q + '-shoulder'), elbow=J(q + '-elbow'), wrist=wrist, hip=J(q + '-upper-leg'), knee=J(q + '-knee'), ankle=ankle, turn=A, wrist_at=np.array((.012, -.010, 0)) - A @ (grip - wrist), ankle_at=np.array((ankle[0], ankle[1] + .84, 0)), grip=grip)
    order = [q[0] for q in joints(fit)]; at = {n: i for i, n in enumerate(order)}

    # --- which bone a place on the body follows
    WAIST = .137
    P = game(posed); rest = game(mh); body = [i for i, g in enumerate(groups) if g == 'body']; bt = tris([faces[i] for i in body]); used = np.unique(bt)
    G = {k: np.zeros(len(mh)) for k in ('neck', 'head', *(a + s for s in 'LR' for a in ('K', 'U', 'F', 'H', 'T', 'C', 'B')))}
    for n, w in W.items():
        k = n if n in G else {'clavicle': 'K', 'upperarm': 'U', 'lowerarm': 'F', 'thigh': 'T', 'calf': 'C', 'foot': 'B', 'ball': 'B'}.get(n[:-2], 'H' if n[-2:] in ('_l', '_r') else '')
        if n == 'neck_01': k = 'neck'
        if len(k) == 1: k += n[-1].upper()
        if k: w = np.array(w); G[k][w[:, 0].astype(int)] += w[:, 1]
    wide = {k: smooth(q[:, None], bt, 12)[:, 0] for k, q in G.items()}; find = KDTree(len(used)); [find.insert(rest[i], i) for i in used]; find.balance()

    def near(v, k=4):
        r = [find.find_n(q, k) for q in v.tolist()]; w = np.array([[1 / (x[2] + 1e-4) for x in q] for q in r]); return np.array([[x[1] for x in q] for q in r]), w / w.sum(1, keepdims=True)

    def bones(v, t=None):
        """Bone of each vertex; cloth passes its triangles to even out the borders between sleeve and chest or leg and leg."""
        i, w = near(v); g = {k: (q[i] * w).sum(1) for k, q in wide.items()}; g = g if t is None else {k: smooth(q[:, None], t, 6)[:, 0] for k, q in g.items()}; y = v[:, 1]; res = np.zeros(len(v), int)

        def step(where, share, first, last, n):
            k = np.clip(np.rint(share * (n + 1)), 0, n + 1).astype(int); names = [at[first], *(at[f'{last}{x}'] for x in range(1, n + 1)), at[last]]; res[where] = np.array(names)[k[where]]
        every = np.ones(len(v), bool); step(every, (y - .06) / .18, 'Hips', 'Middle', 1); step(y > .23, (y - .23) / .14, 'Middle', 'Torso', 1); step(g['neck'] + g['head'] > .02, .45 * g['neck'] + g['head'], 'Torso', 'Head', 3)
        for s in 'LR':
            p = fit[s]; U, F, H = (g[a + s] for a in 'UFH'); arm = U + F + H; scap = arm + g['K' + s]; step((scap > .2) & (g['neck'] + g['head'] < .3), scap, 'Torso', 'Clavicle' + s, 1); res[(arm > .012) & np.isin(res, (at['Torso'], at['Torso1']))] = at[f'Clavicle{s}1']; step(arm > .1, arm, 'Clavicle' + s, 'Shoulder' + s, 4); down = (v - p['shoulder']) @ unit(p['elbow'] - p['shoulder']) / np.linalg.norm(p['elbow'] - p['shoulder']); step(arm > .9, ramp(down, .30, .80), 'Shoulder' + s, 'UpperArm' + s, 1); step((arm > .9) & (F + H > .125 * arm), (F + H) / arm.clip(1e-6), 'UpperArm' + s, 'LowerArm' + s, 3)
            along = (v - p['elbow']) @ unit(p['wrist'] - p['elbow']) / np.linalg.norm(p['wrist'] - p['elbow']); low = (F + H > .9 * arm.clip(1e-6)) & (arm > .9)
            res[low & (along > .40)] = at['Twist1' + s]; res[low & (along > .70)] = at['Twist2' + s]; step(low & (H > .05), H / (F + H).clip(1e-6), 'Twist2' + s, 'Hand' + s, 1)
            Th, C, B = (g[a + s] for a in 'TCB'); leg = Th + C + B; step(leg > .06, leg - g['T' + ('R' if s == 'L' else 'L')], 'Hips', 'UpperLeg' + s, 4); step((leg > .9) & (C + B > .02), (C + B) / leg.clip(1e-6), 'UpperLeg' + s, 'LowerLeg' + s, 3); step((leg > .9) & (B > .02) & (C + B > .9), B / (C + B).clip(1e-6), 'LowerLeg' + s, 'Foot' + s, 1)
        res[(np.abs(y - WAIST) < .03) & (np.abs(v[:, 2]) < .27)] = at['Middle1']; return res          # shirt and trousers stay under the belt

    def bones_hand(v, s):
        k = np.clip(np.rint(((v - fit[s]['wrist']) @ unit(fit[s]['wrist'] - fit[s]['elbow']) + .022) / .044 * 2), 0, 2).astype(int); return np.array([at['Twist2' + s], at[f'Hand{s}1'], at['Hand' + s]])[k]
    out = Worker(); eye = {s: J(f'{s.lower()}-eye') for s in 'LR'}

    # --- shirt and trousers: sharper folds, sleeves cut under the elbow, both parted under the belt
    suit = game(jacket); st = tris(jf); suit = smooth(suit, st, 3); fold = suit - smooth(suit, st, 25); up = normals(suit, st); pleat = np.sin(np.arctan2(suit[:, 2], suit[:, 0]) * 21 + 5 * noise(suit, .10, 60)) * np.exp(-((suit[:, 1] - .19) / .045) ** 2) * (np.abs(suit[:, 2]) < .27); crease = noise(suit @ turn(np.array((1., 0, 0)), .5) * (1, .45, 1), .030, 61); suit = suit + np.clip(fold * 1.0, -.012, .012) + up * (.0035 * pleat + np.where(suit[:, 1] < .12, .0042, .0024) * crease + .0045 * ramp(suit[:, 1], -.66, -.80) * np.sin(suit[:, 1] * 150 + 4 * noise(suit, .05, 62)))[:, None]; solid = tree(rest, bt); suit = push(suit, solid, .006)
    shirt = cut(suit, st, (0, WAIST - .012, 0), (0, -1, 0)); legs = cut(suit, st, (0, WAIST + .012, 0), (0, 1, 0)); cuffs = []
    for s, sg in SIDE.items():
        e, w = fit[s]['elbow'], fit[s]['wrist']; ax = unit(w - e); c = e + ax * .062; v, t = shirt; arm = (v[t].mean(1)[:, 2] * sg > .30); a = cut(v, t[arm], c, ax); b = pick(v, t[~arm])[:2]; shirt = np.r_[b[0], a[0]], np.r_[b[1], a[1] + len(b[0])]
        d = (a[0] - c) @ ax; cuffs.append((s, ax, loop(a[0][d > -.012], c, ax, 16, np.array((1., 0, 0)))))
    shirt = weld(*shirt); boot, bt2 = cut(game(boots), tris(bf), (0, -.80, 0), (0, 1, 0)); shoe = tree(boot, bt2)
    shirt = bent(*shirt, count=1500); legs = bent(*legs, count=950); legs = push(smooth(legs[0], legs[1], 1), shoe, .009, .05), legs[1]; legs = cut(*legs, (0, -.856, 0), (0, -1, 0))
    v, t = shirt; j = bones(v, t); hem = ramp(v[:, 1], .20, .13); arm = np.abs(v[:, 2]) > .28; damp = .16 * ramp(noise(v, .09, 5), .1, .8)
    out.add('shirt', v, t, cloth(v, LINEN, 1, .35 * hem * ramp(noise(v, .04, 6), -.3, .6) + .25 * arm * ramp(noise(v, .03, 7), 0, .8) + damp), j)
    c = t[(np.hypot(v[t][..., 0], v[t][..., 2]) < .15).all(1) & (v[t][..., 1] > .48).all(1)][:, ::-1]; q, c, i = pick(v + normals(v, t) * -.0015, c); out.add('shirt', q, c, np.multiply(LINEN, .9), j[i])          # inside of the collar
    v, t = legs; knee = np.exp(-((v[:, 1] - fit['L']['knee'][1]) / .06) ** 2) * (v[:, 0] > 0); mud = ramp(v[:, 1] + .05 * noise(v, .05, 8), -.62, -.86)
    out.add('trousers', v, t, cloth(v, WOOL, 9, .75 * mud + .45 * knee * ramp(noise(v, .035, 10), -.5, .5)), bones(v, t))
    for s, ax, ring in cuffs:
        v, t = band(ring, ax, ((-.004, -.010), (.004, -.004), (.005, .004), (-.004, .0085), (-.022, .0095), (-.024, .0125), (-.040, .0115), (-.046, .006), (-.044, -.004)), .003, 11 + SIDE[s]); v, t = outward(v, t, core(v, ring, ax), True); out.add('sleeve cuffs', v, t, cloth(v, np.multiply(LINEN, 1.05), 12, .2 * ramp(noise(v, .02, 13), 0, .7)), at['LowerArm' + s])

    # --- belt, buckle, buttons
    c = np.array((.0, WAIST, 0)); wst = np.r_[shirt[0], legs[0]]; wst = wst[np.abs(wst[:, 1] - WAIST) < .022]; wst = wst[np.abs(wst[:, 2]) < .25]; c[0] = (wst[:, 0].min() + wst[:, 0].max()) / 2
    ring = loop(wst, c, np.array((0, 1., 0)), 30, np.array((1., 0, 0))); v, t = band(ring, np.array((0, 1., 0)), ((-.020, -.004), (-.020, .0055), (-.017, .0070), (.017, .0070), (.020, .0055), (.020, -.004))); v, t = outward(v, t, core(v, ring, np.array((0, 1., 0))), True); v, t = bent(v, t, sharp=50)
    out.add('belt', v, t, np.multiply(LEATHER, 1.1) * (1 + .15 * noise(v, .03, 14) + .10 * speckle(v, 15))[:, None], at['Middle1'])
    front = ring[np.argmin(np.abs(ring[:, 2]) - ring[:, 0])]; outer = [(front[0] + .010, WAIST + y * .024, z * .021) for y, z in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
    v, t = grid([[np.multiply(q - np.array((0, WAIST, 0)), (1, k, k)) + (d, WAIST, 0) for q in np.array(outer)] for k, d in ((1, -.004), (1, .001), (.72, .001), (.72, -.004))]); v, t = bent(*outward(v, t, (0, WAIST, 0), True), sharp=30); out.add('belt', v, t, (.30, .19, .06), at['Middle1'])
    cover = tree(*shirt); hit = lambda y, z: cover.ray_cast(Vector((.6, y, z)), Vector((-1, 0, 0)))
    for y in (.20, .27, .34, .41):
        q, n, _, _ = hit(y, .006); q, n = np.array(q), np.array(n); x = unit(np.cross(n, (0, 0, 1.))); z = np.cross(n, x); a = np.arange(8) * math.pi / 4
        v, t = grid([[q + n * h + (x * math.cos(k) + z * math.sin(k)) * r for k in a] for h, r in ((-.001, .0062), (.0022, .0060), (.0026, .0040))], cap=(False, True)); v, t = outward(v, t, q - n * .01); out.add('buttons', v, t, (.17, .10, .05), bones(q[None])[0])

    # --- boots with soles
    v, t = bent(boot, bt2, count=520); v, t = bent(v, t, sharp=55); y = v[:, 1] - SOLE; sole = y < .012; worn_ = ramp(noise(v, .018, 16), .15, .7) * ramp(v[:, 0], .08, .16)
    col = np.multiply(LEATHER, 1.25) * (1 + .18 * noise(v, .04, 17) + .09 * speckle(v, 18))[:, None]; col = mix(col, (.24, .14, .075), .5 * worn_); col[sole] = np.multiply(LEATHER, .5); foot = [(s, v[:, 2] * sg > 0) for s, sg in SIDE.items()]
    col = mix(col, MUD, .75 * ramp(y + .02 * noise(v, .03, 19), .055, .0)); j = bones(v)
    for s, m in foot: j[m & (y < .085)] = at['Foot' + s]
    out.add('boots', v, t, col, j)

    # --- gloves on posed hands
    def patch(where, pts, off=0., n=0):
        t = bt[where[bt].all(1)]; v, t, use = pick(pts, t); v = smooth(v, t, n) if n else v; return v + normals(v, t) * off, t, use
    for s, sg in SIDE.items():
        e, w = fit[s]['elbow'], fit[s]['wrist']; ax = unit(w - e); along = (rest - w) @ ax; mine = G['H' + s] + G['F' + s] > .5; v, t, _ = patch(mine & (along > -.062), P, .0017, 2); v, t = bent(v, t, count=420)
        k = 1 + .16 * noise(v, .022, 20) + .08 * speckle(v, 21); palm = (v - fit[s]['grip']) @ (fit[s]['turn'].T @ np.array((0, 0, sg)))
        out.add('gloves', v, t, mix(np.multiply(GLOVE, k[:, None]), np.multiply(GLOVE, .45), .7 * ramp(noise(v, .02, 22) + ramp(palm, .01, -.02), .4, 1.4)), bones_hand(v, s))
        c = w - ax * .036; a = rest[used][mine[used]]; ring = loop(a[np.abs((a - c) @ ax) < .012], c, ax, 16, np.array((1., 0, 0))); v, t = band(ring, -ax, ((-.012, .000), (-.010, .0035), (-.004, .0045), (.010, .0055), (.030, .0095), (.0325, .0085), (.030, .0065), (.004, .001)), .0015, 23); v, t = outward(v, t, core(v, ring, ax), True)
        out.add('gloves', v, t, np.multiply(GLOVE, .85) * (1 + .14 * noise(v, .02, 24) + .06 * speckle(v, 25))[:, None], at['Twist2' + s])

    # --- sickle: turned handle with ferrule, forged blade with a ground inner edge
    p = fit['R']; aim = np.array((math.cos(TOOL_ANGLE), math.sin(TOOL_ANGLE), 0)); up = np.array((-aim[1], aim[0], 0)); side = np.array((0, 0, 1.)); hold = lambda q: p['wrist'] + (np.array((.012, -.010, 0)) + q[:, :1] * aim + q[:, 1:2] * up + q[:, 2:] * side - p['wrist_at']) @ p['turn']
    a = np.arange(10) * math.pi / 5; round_ = lambda rows: grid([[(u, r * math.cos(k), r * math.sin(k)) for k in a] for u, r in rows], cap=(True, True)); line = lambda v: v * (1, 0, 0)
    v, t = round_([(-.078, .009), (-.074, .0145), (-.062, .0155), (-.045, .0125), (-.015, .0135), (.025, .0130), (.050, .0115), (.058, .0120)]); v, t = outward(v, t, line(v), True); out.add('sickle', hold(v), t, np.multiply(WOOD, .45 + .12 * noise(v * (.25, 1, 1), .006, 30)[:, None]), at['ItemAR'])
    v, t = round_([(.054, .0128), (.074, .0118), (.076, .007)]); v, t = outward(v, t, line(v), True); v, t = bent(v, t, sharp=40); out.add('sickle', hold(v), t, IRON, at['ItemAR'])
    b = np.linspace(-.25, 2.75, 24); mid = np.stack([.112 + .034 * np.sin(b) + .105 * (1 - np.cos(b)), -.142 * np.sin(b) - .010, 0 * b], 1); mid[0] = (.066, .0, 0); mid[1] = (.092, .004, 0); along = unit(np.gradient(mid, axis=0)); out_ = np.stack([along[:, 1], -along[:, 0], 0 * b], 1); out_ *= np.where((out_ * (mid - mid.mean(0))).sum(1) < 0, -1, 1)[:, None]
    wide_ = np.interp(np.arange(24), (0, 2, 6, 14, 20, 23), (.004, .007, .0135, .0135, .008, .0008))[:, None]; thick = np.interp(np.arange(24), (0, 3, 23), (.004, .0016, .0008))[:, None] * side
    v, t = grid(np.stack([mid + out_ * wide_ + thick, mid - out_ * wide_ * .45 + thick, mid - out_ * wide_, mid - out_ * wide_ * .45 - thick, mid + out_ * wide_ - thick], 1), cap=(True, True)); edge = (np.arange(len(v)) % 5 == 2) & (np.arange(len(v)) < 120); col = np.multiply(STEEL, 1 + .18 * noise(v, .012, 31)[:, None]); col = mix(col, (.17, .085, .04), .55 * ramp(noise(v, .02, 32), .1, .7)); col[edge] = (.68, .69, .70)
    v, t = outward(v, t, np.r_[np.repeat(mid, 5, 0), mid[[0]], mid[[-1]]], True); out.add('sickle', hold(v), t, col, at['ItemAR'])

    # --- straw hat: coiled braid, wavy brim, frayed edge
    n = 34; a = np.arange(n) * 2 * math.pi / n; rows = [(e, y, 0.) for e, y in ((-.090, .104), (-.055, .101), (-.030, .093), (-.015, .081), (-.008, .066), (-.004, .050), (.000, .035), (.004, .019), (.006, .003))] + [(.013 + .0115 * k, .0025 * (k % 2) - .0008 * k, k / 8) for k in range(9)] + [(.103, -.0125, 1.), (.060, -.008, .55), (.008, -.005, 0.), (.000, .004, 0.), (-.030, .020, 0.)]
    lean = turn(np.array((0, 0, 1.)), math.radians(7)); spot = np.array((.040, .830, 0)); fray = 1 + .035 * noise(np.stack([np.cos(a), np.sin(a), 0 * a], 1), .12, 33); hat = []
    for e, y, k in rows:
        q = np.stack([(.112 + e) * np.cos(a), y + k * (.016 * np.abs(np.sin(a)) ** 2 - .012 * np.cos(a) ** 2 + .006 * np.sin(3 * a + 1)), (.090 + e * (1 if e > 0 else .82)) * np.sin(a)], 1)
        if k == 1: q = q * (fray[:, None] if e > .08 else 1); q[:, 1] += .0022 * (np.arange(n) % 2)
        hat.append(q)
    v, t = grid(hat, cap=(True, False)); top = v @ lean.T + spot; ring = np.r_[np.repeat(np.arange(len(rows)), n), 0];
    v, t = outward(top, t, np.r_[[spot + (0, .03, 0)] * (9 * n), [spot - (0, .3, 0)] * (9 * n), [spot + (0, .3, 0)] * (5 * n), [spot]], True); col = np.multiply(STRAW, (1 + .22 * np.where(ring % 2, 1, -1) * (ring > 0) + .20 * speckle(v, 34) + .14 * noise(v, .05, 35))[:, None]); col = mix(col, (.30, .19, .08), .5 * ramp(noise(v, .045, 36), .25, .9))
    out.add('hat', v, t, col, at['Head']); v, t = grid([np.array(hat[8]) * (1.03, 1, 1.035) + (0, .002, 0), (np.array(hat[8]) * .5 + np.array(hat[7]) * .5) * (1.035, 1, 1.04), (np.array(hat[7]) * .4 + np.array(hat[6]) * .6) * (1.03, 1, 1.035)]); v = v @ lean.T + spot; v, t = outward(v, t, spot, True); out.add('hat', v, t, np.multiply(HEMP, (1 + .14 * noise(v, .02, 37) + .08 * speckle(v, 38))[:, None]), at['Head'])

    # --- hair, brows and beard
    hairy = lambda v, k: mix(np.multiply(HAIR, (1 + .35 * noise(v, .008, k) + .30 * speckle(v, k))[:, None]), (.25, .22, .19), .55 * ramp(noise(v, .006, k + 1), .25, .8)); n = 40; a = (np.arange(n) + .5) * 2 * math.pi / n; d = np.abs((a + math.pi) % (2 * math.pi) - math.pi)
    low = np.interp(d, (0, .85, 1.0, 1.15, 1.25, 1.42, 1.5, 1.9, 2.05, 2.4, 3.2), (.865, .862, .835, .81, .765, .762, .797, .795, .745, .712, .700)) + .003 * np.random.default_rng(5).uniform(-1, 1, n); shell = []
    for k, lift in enumerate((-.002, .0045, .0065, .0075, .0075, .006)):
        y = low + (.866 - low) * (k / 5) + .0; q = []
        for x, h, w_ in zip(a, y, d):
            o = np.array((.038 if h > .74 else .030, h, 0)); u = np.array((math.cos(x), 0, math.sin(x))); hit_ = solid.ray_cast(Vector(o), Vector(u), .13)[3] or .1; q.append(o + u * (min(hit_, .1085 * .0775 / math.hypot(.0775 * u[0], .1085 * u[2]) + .002) + lift + (.0032 * math.sin(x * 23 + 2.5 * math.sin(h * 90)) if k else 0)))
        shell.append(q)
    v, t = grid(shell); v, t = outward(v, t, v * (0, 1, 0) + (.035, 0, 0), True); out.add('hair', v, t, hairy(v, 40), at['Head']); q = np.concatenate([shell[1], shell[1], shell[2]]); q = q[np.r_[d, d, d] > 1.05]; q[:, 1] += np.random.default_rng(41).uniform(-.004, .004, len(q)); u = unit((q - (.035, 0, 0)) * (1, 0, 1)); v, t = tufts(q, u, np.array((-.25, -1, 0)) + .02 * u, .015, .0030, 41); out.add('hair', v, t, hairy(v, 42), at['Head'])
    for sg in SIDE.values():
        r_ = np.random.default_rng(43); k = np.linspace(0, 1, 32); z = .012 + .043 * k; y = .7825 + .006 * np.sin(k * 2.4) - .004 * k ** 3 + r_.uniform(-.0024, .0024, 32) * (1.2 - k); q, u = zip(*[(np.array(c_[0]), np.array(c_[1])) for c_ in (solid.ray_cast(Vector((.3, h, x * sg)), Vector((-1, 0, 0))) for h, x in zip(y, z))])
        v, t = tufts(np.array(q), np.array(u), np.stack([-.35 * k, .55 - .9 * k, np.full(32, sg)], 1), .0085, .0011, 44); out.add('brows', v, t, hairy(v, 45) * .9, at['Head'])
    x, y, z = rest.T; z = np.abs(z); shave = .012 * noise(rest, .015, 46)
    beard = ramp(np.interp(x, (.015, .045, .08, .12, .16), (.80, .752, .722, .704, .700)) - y + shave * .4, -.001, .007) * ramp(y - np.interp(x, (0, .05, .1, .15), (.700, .668, .650, .640)), 0, .008) * ramp(x, .044, .058) * ramp(np.maximum(z / .024, np.abs(y - .7005) / .0085), .95, 1.15)
    beard = np.maximum(beard, ramp(x, .10, .115) * ramp(z, .042, .034) * ramp(y, .7055, .7085) * ramp(y, .7235, .7180)); beard[(y > .82) | (y < .60)] = 0
    grown = rest + normals(rest, bt) * (beard * (.0050 + .0034 * noise(rest * (1, .3, 1), .0055, 47)))[:, None]
    # --- face and forearms
    tex = [picture(f'{assets}/skins/{n}') for n in ('middleage_caucasian_male/middleage_lightskinned_male_diffuse.png', 'old_caucasian_male/old_lightskinned_male_diffuse.png')]; uvat = np.zeros((len(mh), 2))
    for i in body: uvat[faces[i]] = uv[uvs[i]]
    tone = sum(k * sample(q, uvat) for k, q in zip((.6, .4), tex))
    tone = mix(tone, np.multiply(tone, (1.10, .72, .62)), .55 * np.exp(-((rest - (.155, .728, 0)) ** 2).sum(1) / .022 ** 2) + .35 * np.exp(-((np.abs(rest) - (.125, .735, .040)) ** 2).sum(1) / .020 ** 2) + .4 * (np.abs(rest[:, 2]) > .079) * (y > .7)); tone = tone * (.88, .76, .67); tone = mix(tone, hairy(rest, 48), ramp(beard + .25 * noise(rest, .004, 51) * (beard > 0), 0, .6)); tone = mix(tone, np.multiply(HAIR, 1.4), .7 * np.exp(-((y - .7835) / .0045) ** 2) * ramp(z, .008, .014) * ramp(z, .060, .050) * (x > .08)); tone = tone * (1 + .05 * noise(rest, .006, 52) + .05 * noise(rest, .03, 53))[:, None]
    v, t, use = pick(grown, bt); everything = tree(np.concatenate([*out.v, v]), np.concatenate([*out.t, t + out.n]))
    seen = visible(v, t, everything); seen = grow(t, seen, len(v)); skip = (G['HL'] + G['HR'] > .5) | (rest[:, 1] < .40) & (np.abs(rest[:, 2]) < .30); seen &= ~skip[use][t].any(1); v, t, i = pick(v, t[seen]); use = use[i]; head = np.abs(v[:, 2]) < .28;
    for s, sg in SIDE.items(): v = v - normals(v, t) * (.005 * ramp((v - fit[s]['wrist']) @ unit(fit[s]['wrist'] - fit[s]['elbow']), -.085, -.055) * (v[:, 2] * sg > .28))[:, None]          # the wrist stays inside the glove
    for name, part, n in (('head', head, 2900), ('forearms', ~head, 240)):
        q, f, i = pick(v, t[part[t].all(1)]); q, f = bent(q, f, keep=.25 + .55 * ramp(q[:, 0], .03, .07) * ramp(q[:, 1], .67, .70) * ramp(q[:, 1], .865, .845) + .25 * (np.abs(q[:, 2]) > .078) * (q[:, 1] > .7), count=n); i, w = near(q); out.add(name, q, f, (tone[i] * w[..., None]).sum(1), bones(q))
    c = np.linspace(-.024, .024, 7); q, a = grid([np.stack([.1385 - 27 * c * c, 0 * c + h, c], 1) for h in (.6965, .7045)], closed=False); out.add('head', *outward(q, a, (0, .7, 0)), (.05, .012, .010), at['Head'])          # the dark behind parted lips
    for s in SIDE:
        q, c, a = eyeball(eye[s], game(mh[sorted(ids[f'helper-{s.lower()}-eye'])])); out.add('eyes', q, a, c, at['Head'])
    print(out.count, out.n, 'vertices', sum(map(len, out.t)), 'triangles')
    fit = {s: {k: np.asarray(q).round(6).tolist() for k, q in p.items()} for s, p in fit.items()}; return np.concatenate(out.v), np.concatenate(out.c), np.concatenate(out.j), np.concatenate(out.t), order, fit


if __name__ == '__main__' and 'bpy' in sys.modules:
    import bmesh
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from mathutils.kdtree import KDTree
    assets, out = sys.argv[sys.argv.index('model') + 1:][:2]; bpy.ops.wm.read_factory_settings(use_empty=True); P, C, joint, tri, names, fit = worker(assets)
    skin(out, P, C, joint, tri, names)
    with open(out[:-3] + 'json', 'w') as f: json.dump(fit, f)
