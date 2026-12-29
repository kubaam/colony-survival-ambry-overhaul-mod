"""Builds the realistic people of whole jobs: three appearances, their bodies for the ragdoll and the job's clips refitted to them.

  CS_GAME=... HUMAN_ASSETS=... python crew.py [job ...]     all 76 jobs without names; needs render/an (anim.py). Writes render/people, checks everything and prints sizes.
  python crew.py --clips [job ...]                           only the clips and the checks

mod/build.py uses the new people for every job that has all three of them and all its clips in render/people, the old ones for the rest.
"""
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import glb
import human
from human import FPS, SIDE

OUT, BLENDER = HERE + '/people', os.environ.get('BLENDER', 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe')
WORKERS, LOW = 3, 0x00004000                                   # the owner may be playing: few processes, below normal priority


def chunk(names):
    """One Blender for several people. Returns the last lines when something is missing."""
    paths = [f'{OUT}/{n}.glb' for n in names]
    for p in paths:
        for q in (p, p[:-4] + '_dead.glb', p[:-3] + 'json'): os.path.exists(q) and os.remove(q)
    r = subprocess.run([BLENDER, '-b', '-t', '2', '--python', HERE + '/human.py', '--', 'model', os.environ['HUMAN_ASSETS'], *paths], capture_output=True, text=True, encoding='utf8', errors='replace', timeout=120 + 60 * len(names), creationflags=LOW)
    return '' if all(os.path.exists(p[:-4] + '_dead.glb') for p in paths) else f'{names}: ' + '\n'.join((r.stdout + r.stderr).splitlines()[-14:])


def models(names):
    parts = [names[i:i + 6] for i in range(0, len(names), 6)]
    with cf.ThreadPoolExecutor(WORKERS) as ex: bad = [b for b in ex.map(chunk, parts) if b]
    if bad: sys.exit('\n'.join(bad))


def clip_names(job, female):
    """{old clip: new clip}; idle clips are shared by jobs that hold the same things with the same hands."""
    import anim, things
    idle, busy = anim.names(job, female); return {idle: f'r_{idle}_{things.holds(job).lower()}' if job not in anim.workclips.WHOLE else f'r_{idle}_{job}', **{v: 'r_' + v for v in busy.values()}}


def girth(names):
    """The trunk that holds the clothes of all these people."""
    b = [json.load(open(f'{OUT}/{n}.json'))['body'] for n in names]; mid = np.mean([q['mid'] for q in b], 0); a = np.arange(len(b[0]['r'][0])) * 2 * np.pi / len(b[0]['r'][0])
    return dict(levels=b[0]['levels'], mid=mid.tolist(), r=np.max([np.array(q['r']) + np.abs(np.array(q['mid']) - mid)[:, None] * np.abs(np.cos(a)) for q in b], 0).tolist(), arm=max(q['arm'] for q in b))


def make_clip(a):
    old, new, job, female, wearers = a
    import anim, things
    fit = json.load(open(human.SKELETON))['female' if female else 'male']['fit']; full = {**fit, 'body': girth(wearers)}; work = '_w' in old[-3:] or old.endswith('_q')
    miss = human.extend(full, f'{HERE}/an/{old}.glb', f'{OUT}/an/{new}.glb', things.hook(job, female, full, work, anim.GUARD_COOLDOWN.get(job, 0))); return new, miss


def built():
    return [j for j, rows in human.JOBS.items() if all(os.path.exists(f"{OUT}/{r['name']}_dead.glb") for r in rows)]


def clips(jobs):
    users, first = {}, {}
    for job in built():
        for r in human.JOBS[job]:
            for old, new in clip_names(job, r['sex'] == 'f').items(): users.setdefault(new, []).append(r['name']); first.setdefault(new, (old, new, job, r['sex'] == 'f'))
    todo = {new for job in jobs for r in human.JOBS[job] for new in clip_names(job, r['sex'] == 'f').values()}; os.makedirs(OUT + '/an', exist_ok=True)
    with cf.ProcessPoolExecutor(WORKERS) as ex:
        for new, miss in ex.map(make_clip, [(*first[n], users[n]) for n in sorted(todo)]):
            far = {c: m for c, m in miss.items() if max(m.values()) > .012}
            if far: print('  hands or feet moved', new, far)


def poses(path):
    """{clip: (bone names, rotations, places)} for every frame, as the game sees them."""
    raw = open(path, 'rb').read(); n = int.from_bytes(raw[12:16], 'little'); j = json.loads(raw[20:20 + n]); b = raw[28 + n:]; names = [j['nodes'][i]['name'] for i in j['skins'][0]['joints']]; out = {}
    for a in j['animations']:
        ch = {(c['target']['node'], c['target']['path']): (glb._acc(j, b, a['samplers'][c['sampler']]['input'])[:, 0], glb._acc(j, b, a['samplers'][c['sampler']]['output']).astype(float)) for c in a['channels']}; T = np.arange(0, max(t[-1] for t, _ in ch.values()) + 1e-6, 1 / FPS); X = {}

        def value(i, path_, rest):
            if (i, path_) not in ch: return np.tile(np.array(rest, float), (len(T), 1))
            t, v = ch[i, path_]; return np.stack([np.interp(T, t, c) for c in v.T], 1)

        def go(i, R, P):
            q = j['nodes'][i]; P = P + np.einsum('nij,nj->ni', R, value(i, 'translation', q.get('translation', (0, 0, 0)))); R = R @ human.to_mat(value(i, 'rotation', (0, 0, 0, 1))); X[q['name']] = R, P
            for c in q.get('children', ()): go(c, R, P)
        go(1, np.eye(3)[None].repeat(len(T), 0), np.zeros((len(T), 3))); out[a['name']] = names, np.array([X[k][0] for k in names]), np.array([X[k][1] for k in names])
    return out


def gap(p, t):
    """Smallest distance between points and triangles."""
    a, u, v = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; w = p[:, None] - a; uu, uv, vv = (u * u).sum(1), (u * v).sum(1), (v * v).sum(1); wu, wv = (w * u).sum(-1), (w * v).sum(-1); d = np.maximum(uu * vv - uv * uv, 1e-18); x, y = (vv * wu - uv * wv) / d, (uu * wv - uv * wu) / d; n = np.cross(u, v); flat = np.abs((w * n).sum(-1)) / np.maximum(np.linalg.norm(n, axis=1), 1e-12); best = np.where((x >= 0) & (y >= 0) & (x + y <= 1), flat, 9.).min()
    for q, e in ((a, u), (a, v), (t[:, 1], t[:, 2] - t[:, 1])): f = p[:, None] - q; k = np.clip((f * e).sum(-1) / np.maximum((e * e).sum(1), 1e-12), 0, 1); best = min(best, np.linalg.norm(f - k[..., None] * e, axis=-1).min())
    return float(best)


def blur(g, of):
    """Share of the cloth where a single triangle fades from one yarn or stain into another: a pattern finer than the mesh can carry. Light and shade of one yarn stay below .5."""
    import outfits
    t = g['idx'][np.isin(of, outfits.CLOTH)[g['idx']].all(1)]; p, c = g['pos'][t], g['col'][t] + .03; area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1); return float(area[(c.min(1) / c.max(1)).min(1) < .5].sum() / area.sum())


def check(name, job, female):
    """Bones, size, feet, hands on their things and arms outside the body, measured on the finished files."""
    import things
    g = glb.read(f'{OUT}/{name}.glb'); joint = g['joint'][:, 0]; at = {n: i for i, n in enumerate(g['bones'])}; out = dict(tris=len(g['idx']), verts=len(g['pos']), kb=os.path.getsize(f'{OUT}/{name}.glb') // 1024, feet=0., hold=0., second=0., deep=0., vest=0., blur=0.); assert len(g['idx']) <= 21845, name
    about = json.load(open(f'{OUT}/{name}.json')); of = np.repeat([p[0] for p in about['parts']], [p[1] for p in about['parts']]); out['blur'] = blur(g, of); t = g['idx'][(of[g['idx']] == 'vest').all(1)]; vest = np.unique(np.sort(np.r_[t[:, :2], t[:, 1:], t[:, [2, 0]]], 1), axis=0); long_ = lambda a, c: np.linalg.norm(a - c, axis=1)
    body = about['body']; levels, mid, r = (np.array(body[k]) for k in ('levels', 'mid', 'r')); tool = things.kit(job)[0][1]; item = things.kit(job)[0][2]
    for old, new in clip_names(job, female).items():
        for clip, (names, R, P) in poses(f'{OUT}/an/{new}.glb').items():
            assert names == g['bones'], (name, new, 'bones differ'); n = R.shape[1]; put = lambda on, k: np.einsum('nij,nj->ni', R[joint[on], k], g['pos'][on]) + P[joint[on], k]
            feet = np.nonzero(np.isin(joint, (at['FootL'], at['FootR'])) & (g['pos'][:, 1] < -.90))[0]; hands = {s: np.nonzero(np.isin(joint, (at['Hand' + s], at[f'Hand{s}1'])))[0] for s in SIDE}; things_ = {q: g['idx'][(joint[g['idx']] == at[q]).all(1)] for q in human.ITEMS if (joint[g['idx']] == at[q]).all(1).any()}
            faces = lambda t, k: put(t.ravel(), k).reshape(-1, 3, 3)
            if clip == 'idle': start = put(feet, 0); out['feet'] = max(out['feet'], max(np.linalg.norm(put(feet, k) - start, axis=1).max() for k in range(0, n, 3)))
            if clip == 'bed': continue
            trunk = R[at['Torso']], P[at['Torso']]
            for k in range(0, n, 8 if n > 60 else 4):
                for q, on in things_.items():
                    if q[-1] == 'L' and tool == 'bow': continue
                    if P[at[q], k][1] > -900 and np.linalg.norm(P[at[q], k] - P[at['Hand' + q[-1]], k] ) < 1e-3: out['hold'] = max(out['hold'], gap(put(hands[q[-1]], k), faces(on, k)))
                if tool in things.TWO and (not item or new.endswith('_w') and clip == 'idle') and P[at['ItemAR'], k][1] > -900 and np.linalg.norm(P[at['ItemAR'], k] - P[at['HandR'], k]) < 1e-3 and (tool in things.GUNS or new.endswith('_w') and clip == 'idle') and (P[at['ItemAR'], max(0, k - 11):k + 12, 1] > -900).all() and np.linalg.norm(P[at['ItemAR'], max(0, k - 11):k + 12] - P[at['HandR'], max(0, k - 11):k + 12], axis=1).max() < 1e-3: out['second'] = max(out['second'], gap(put(hands['L'], k), faces(things_['ItemAR'], k)))
                if len(vest): out['vest'] = max(out['vest'], float((long_(put(vest[:, 0], k), put(vest[:, 1], k)) - long_(*g['pos'][vest.T])).max()))          # a tooth: neighbours that part
                arm = np.nonzero(np.isin(joint, [at[b + s] for s in SIDE for b in ('LowerArm', 'Twist1', 'Twist2')]))[0]; p = np.einsum('ji,nj->ni', trunk[0][k], put(arm, k) - trunk[1][k]); y = np.clip((p[:, 1] - levels[0]) / (levels[1] - levels[0]), 0, len(levels) - 1.001); i = y.astype(int); w = (np.arctan2(p[:, 2], p[:, 0] - mid[i]) % (2 * np.pi) * r.shape[1] / (2 * np.pi)).astype(int) % r.shape[1]; inside = (r[i, w] - np.hypot(p[:, 0] - mid[i], p[:, 2]))[(p[:, 1] > levels[0]) & (p[:, 1] < levels[-1])]
                if len(inside): out['deep'] = max(out['deep'], float(inside.max()))
    return out


def report(jobs):
    size = lambda files: sum(os.path.getsize(f) for f in files) / 1e6; people = [r['name'] for j in jobs for r in human.JOBS[j]]; used = {c for j in jobs for r in human.JOBS[j] for c in clip_names(j, r['sex'] == 'f').values()}
    with cf.ProcessPoolExecutor(WORKERS) as ex: found = dict(zip(people, ex.map(check, *zip(*[(r['name'], j, r['sex'] == 'f') for j in jobs for r in human.JOBS[j]]))))
    for n, q in found.items():
        bad = [k for k, most in (('feet', .012), ('hold', .03), ('second', .03), ('deep', .03), ('vest', .12), ('blur', .03)) if q[k] > most]; print(f"{n:28}{q['verts']:6} vertices {q['tris']:6} triangles {q['kb']:5} KB   feet {q['feet'] * 1000:5.1f} mm   hand to thing {q['hold'] * 1000:5.1f} mm   second hand {q['second'] * 1000:5.1f} mm   forearm in trunk {q['deep'] * 1000:5.1f} mm   vest torn {q['vest'] * 1000:5.1f} mm   blurred cloth {q['blur'] * 100:4.1f} % {'  LOOK: ' + ', '.join(bad) if bad else ''}")
    a, d, c = size(f'{OUT}/{n}.glb' for n in people), size(f'{OUT}/{n}_dead.glb' for n in people), size(f'{OUT}/an/{n}.glb' for n in used); busy = [n for n in used if n[-2:] in ('_w', '_q')]; every = {c for j in human.JOBS for r in human.JOBS[j] for c in clip_names(j, r['sex'] == 'f').values()}; many = len([n for n in every if n[-2:] in ('_w', '_q')]); k = len(human.JOBS) / len(jobs)
    clips_ = size(f'{OUT}/an/{n}.glb' for n in busy) / len(busy) * many + size(f'{OUT}/an/{n}.glb' for n in used if n not in busy) / (len(used) - len(busy)) * (len(every) - many)
    print(f'{len(people)} people {a:.1f} MB, ragdolls {d:.1f} MB, {len(used)} clips {c:.1f} MB; at this rate all {len(human.JOBS)} jobs: {a * k:.0f}, {d * k:.0f} and {clips_:.0f} MB in {len(every)} clips')


if __name__ == '__main__':
    began = time.monotonic(); only = [a for a in sys.argv[1:] if a[0] == '-']; jobs = [a for a in sys.argv[1:] if a[0] != '-'] or list(human.JOBS); assert set(jobs) <= set(human.JOBS), set(jobs) - set(human.JOBS); os.makedirs(OUT, exist_ok=True)
    if '--clips' not in only: models([r['name'] for j in jobs for r in human.JOBS[j]]); print(f'models {time.monotonic() - began:.0f} s', flush=True)
    clips(jobs); print(f'clips {time.monotonic() - began:.0f} s', flush=True); report(jobs); print(f'{time.monotonic() - began:.0f} s')
