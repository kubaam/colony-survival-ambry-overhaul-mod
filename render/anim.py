"""Generates idle/walk/bed animation GLBs for colonists and zombies.

Angles are degrees (rz, rx, ry) per bone: rz+ swings a hanging limb forward, so knees bend with rz-,
ry+ turns a forward-pointing limb towards the colonist's left, rx tilts sideways.
"""
import json
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jobkit
import workclips

GAME = os.environ['CS_GAME'] + '/gamedata/'
BONES = ['Hips', 'Middle', 'Torso', 'Head', 'UpperArmL', 'LowerArmL', 'HandL', 'UpperArmR', 'LowerArmR', 'HandR',
         'UpperLegR', 'LowerLegR', 'FootR', 'UpperLegL', 'LowerLegL', 'FootL']
SHORT = {'T': 'Torso', 'M': 'Middle', 'HD': 'Head', 'HP': 'Hips', 'LA': 'UpperArmL', 'LE': 'LowerArmL', 'LH': 'HandL', 'RA': 'UpperArmR', 'RE': 'LowerArmR', 'RH': 'HandR',
         'RL': 'UpperLegR', 'RK': 'LowerLegR', 'RF': 'FootR', 'LL': 'UpperLegL', 'LK': 'LowerLegL', 'LF': 'FootL'}
FPS = 24
ITEMS = ['ItemAL', 'ItemAR', 'ItemBL', 'ItemBR']
HIDDEN = (0, -5000, 0)                                         # beyond the client's view distance; bones have no scale
STANCE = {'RL': -9, 'RK': -5, 'RF': 14, 'LL': 13, 'LK': -9, 'LF': -4}


def quat(rz, rx=0.0, ry=0.0):
    """Ry * Rx * Rz as (x, y, z, w)."""
    z, x, y = (math.radians(a) / 2 for a in (rz, rx, ry))
    cz, sz, cx, sx, cy, sy = math.cos(z), math.sin(z), math.cos(x), math.sin(x), math.cos(y), math.sin(y)
    ax, ay, az, aw = cy * sx, sy * cx, -sy * sx, cy * cx
    return np.array([ax * cz + ay * sz, ay * cz - ax * sz, aw * sz + az * cz, aw * cz - az * sz])


def vec(v):
    v = (v,) if np.isscalar(v) else tuple(v)
    return np.array(v + (0,) * (3 - len(v)), float)


def ease(t, hard):
    return t * t if hard else t * t * (3 - 2 * t)


def frames(keys, base=None, hard=()):
    """keys: [(time, {bone: angles})]; missing bones use the base pose. Segments ending at a time in `hard` accelerate (impacts)."""
    base = base or {}
    n = max(2, round(keys[-1][0] * FPS) + 1)
    names = {k for _, p in keys for k in p} | set(base)
    out = []
    for i in range(n):
        t = min(i / FPS, keys[-1][0])
        a = max(k for k in range(len(keys)) if keys[k][0] <= t + 1e-9)
        b = min(a + 1, len(keys) - 1)
        span = keys[b][0] - keys[a][0]
        f = ease((t - keys[a][0]) / span, keys[b][0] in hard) if span else 0
        get = lambda k, name: vec(keys[k][1].get(name, base.get(name, 0)))
        out.append({name: get(a, name) * (1 - f) + get(b, name) * f for name in names})
    for t in hard:                                             # the moments of impact, for the sounds
        out[min(n - 1, round(t * FPS))]['HIT'] = 1
    return out, n


# ---------------------------------------------------------------- rest pose, bed and leg motion come from the game files
def load(path):
    raw = open(path, 'rb').read()
    n = struct.unpack('<I', raw[12:16])[0]
    return json.loads(raw[20:20 + n]), raw[28 + n:]


def clip(j, b, name):
    anim = next(a for a in j['animations'] if a['name'] == name)
    res = {}
    for c in anim['channels']:
        a = j['accessors'][anim['samplers'][c['sampler']]['output']]
        v = j['bufferViews'][a['bufferView']]
        k = {'VEC3': 3, 'VEC4': 4}[a['type']]
        res[j['nodes'][c['target']['node']]['name'], c['target']['path']] = np.frombuffer(b, np.float32, a['count'] * k, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, k)
    return res


COL, COL_BIN = load(GAME + 'animations/colonist.glb')
MON, MON_BIN = load(GAME + 'animations/monster.glb')
BED = clip(COL, COL_BIN, 'bed')


def legs(j, b):
    """Leg angles and hip bounce of the original 25-frame walk cycle."""
    w = clip(j, b, 'walk')
    res = {}
    for s, name in SHORT.items():
        if s in ('RL', 'RK', 'RF', 'LL', 'LK', 'LF'):
            q = w[name, 'rotation']
            res[s] = np.degrees(2 * np.arctan2(q[:, 2], q[:, 3])) if len(q) > 2 else np.full(25, np.degrees(2 * np.arctan2(q[0, 2], q[0, 3])))
    res['Y'] = w['Hips', 'translation'][:, 1]
    return res


CLEGS, MLEGS = legs(COL, COL_BIN), legs(MON, MON_BIN)


# ---------------------------------------------------------------- colonist clips
LONG_GUNS = ('musket', 'rifle', 'machinegun', 'crossbow', 'handcannon')


def tool_angle(tool):
    return math.degrees(jobkit.ANGLES.get(tool, .55))


def carry(tool, item):
    """Relaxed arm pose that keeps carried things at their modelled angle."""
    p = {}
    if tool in LONG_GUNS:                                      # both hands on the gun, muzzle up and across the chest
        return level(tool, 38, RA=(16, 0, 26), RE=78, LA=(44, 0, -38), LE=52)
    if tool:
        p.update(RA=10, RE=24, RH=-34)
    if item:
        p.update(LA=6, LE=22, LH=-28)
    return p


def walk(female, tool, item):
    out = []
    hold = carry(tool, item)
    for i in range(25):
        a = 2 * math.pi * i / 24
        s = math.sin(a)                                   # +1 when the right leg is forward
        p = {k: float(CLEGS[k][i]) for k in ('RL', 'RK', 'RF', 'LL', 'LK', 'LF')}
        for k in ('RL', 'LL'):
            p[k] *= 1.0 if female else 1.12
        sway = 5.0 if female else 2.0
        p['HP'] = (0, sway * .5 * math.sin(a + .5), 5 * s)
        p['M'] = (-1.5, -sway * .4 * math.sin(a + .5), -3 * s)
        p['T'] = (-2.5 + 1.2 * math.cos(2 * a), -sway * .25 * math.sin(a + .5), -8 * s)
        p['HD'] = (2 - 1.0 * math.cos(2 * a), 0, 6 * s)
        amp = 24 if female else 28
        for side, sg, full in (('R', -1, tool), ('L', 1, item or tool in LONG_GUNS)):
            k = 0 if tool in LONG_GUNS else .22 if full else 1.0
            swing = sg * amp * s * k
            h = {n: hold.get(n, 0) for n in (side + 'A', side + 'E', side + 'H')}
            elbow = (14 + 10 * (1 + sg * s)) * (0 if full else 1)
            out_ = (-sg if side == 'L' else sg) * 0
            p[side + 'A'] = (vec(h[side + 'A'])[0] + swing, (4 if side == 'L' else -4) + out_, vec(h[side + 'A'])[2])
            p[side + 'E'] = h[side + 'E'] + elbow
            p[side + 'H'] = h[side + 'H'] - (swing * .8 if full else 0)
        p['Y'] = float(CLEGS['Y'][i]) + .006 * math.cos(2 * a)
        out.append(p)
    return out


def idle(female, tool, item):
    """Four seconds of breathing, weight shifting and looking around."""
    out = []
    hold = carry(tool, item)
    n = 4 * FPS + 1
    for i in range(n):
        a = 2 * math.pi * i / (n - 1)
        br = math.sin(2 * a)
        look = 20 * math.sin(a) * abs(math.sin(a))
        p = dict(hold)
        p.update(T=(-1.2 + 1.4 * br, 0, 2 * math.sin(a)), HD=(1.5 - 1.2 * br + 3 * math.sin(a), 0, look), HP=(0, 1.6 * math.sin(a), 0), M=(0, -1.6 * math.sin(a), 0),
                 RL=(1, -1.6 * math.sin(a), 0), LL=(-1, -1.6 * math.sin(a), 0), RF=-1, LF=1)
        for side, sg in (('R', -1), ('L', 1)):
            p[side + 'A'] = (vec(hold.get(side + 'A', 2))[0] + 1.5 * br, sg * (4 + br), vec(hold.get(side + 'A', 2))[2])
            p[side + 'E'] = hold.get(side + 'E', 10) + 2 * br
        out.append(p)
    return out


def level(tool, want, **pose):
    """Right-hand pose whose tool points at `want` degrees above the horizon (torso lean included)."""
    lean = sum(vec(pose.get(k, 0))[0] for k in ('T', 'M'))
    pose['RH'] = want - tool_angle(tool) - vec(pose.get('RA', 0))[0] - vec(pose.get('RE', 0))[0] - lean
    return pose


def work(motion, tool, item, cooldown=0.0):
    """Looping job motion; for guards frame 0 is the moment of the shot."""
    hold = carry(tool, item)
    b = {**STANCE, **hold}
    L = lambda want, **p: level(tool, want, **p)
    K = frames
    if motion == 'dig':
        up = L(150, RA=(118, 0, 10), RE=38, LA=(108, 0, -32), LE=45, T=9, M=4, HD=-8, Y=0)
        dn = L(-22, RA=(58, 0, 10), RE=10, LA=(52, 0, -34), LE=18, T=-20, M=-10, HD=10, RK=-22, RL=2, LK=-24, LL=22, Y=-.035)
        return K([(0, up), (.22, up), (.42, dn), (.72, dn), (1.4, up)], b, {.42})[0]
    if motion == 'chop':
        up = L(120, RA=(92, 0, -42), RE=52, LA=(82, 0, -62), LE=40, T=(6, 0, -34), HD=(0, 0, 26))
        dn = L(-4, RA=(66, 0, 26), RE=10, LA=(58, 0, -20), LE=20, T=(-14, 0, 24), M=-5, HD=(6, 0, -18), RK=-16, LK=-18, LL=18, Y=-.02)
        if item:
            for p in (up, dn):
                p.update(LA=hold['LA'] + 8, LE=hold['LE'], LH=hold['LH'] - 8 - vec(p['T'])[0])
        return K([(0, up), (.25, up), (.43, dn), (.70, dn), (1.35, up)], b, {.43})[0]
    if motion == 'hammer':
        up = L(125, RA=(62, 0, 16), RE=84, LA=(42, 0, -24), LE=48, T=-6, HD=-10)
        dn = L(-2, RA=(46, 0, 18), RE=22, LA=(42, 0, -24), LE=48, T=-14, HD=-8)
        if item:
            up.update(LH=-90); dn.update(LH=-90)
        return K([(0, up), (.16, dn), (.26, dn), (.62, up), (.78, up)], b, {.16})[0]
    if motion == 'hoe':        # blade sits on the lower end, so raising the arms lifts it forward
        up = dict(RA=(68, 0, 8), RE=26, RH=-12, LA=(70, 0, -38), LE=44, T=4, HD=-12)
        dn = dict(RA=(36, 0, 14), RE=22, RH=-10, LA=(34, 0, -40), LE=48, T=-20, M=-8, HD=-2, RK=-14, LK=-16, LL=18, Y=-.018)
        pull = dict(RA=(16, 0, 14), RE=36, RH=-10, LA=(18, 0, -40), LE=60, T=-15, M=-6, HD=-4, RK=-14, LK=-16, LL=18, Y=-.018)
        if item:
            for p in (up, dn, pull):
                p.update(LA=hold['LA'], LE=hold['LE'], LH=hold['LH'] - vec(p['T'])[0])
        return K([(0, up), (.15, up), (.40, dn), (.85, pull), (1.45, up)], b, {.40})[0]
    if motion == 'shovel':
        dn = dict(RA=(40, 0, 12), RE=18, RH=-4, LA=(46, 0, -36), LE=34, T=-26, M=-12, HD=4, RK=-26, RL=4, LK=-28, LL=26, Y=-.045)
        up = dict(RA=(70, 0, 6), RE=22, RH=-4, LA=(62, 0, -30), LE=40, T=-4, HD=-8)
        toss = dict(RA=(82, 0, -10), RE=14, RH=0, LA=(70, 0, -50), LE=30, T=(2, 0, -42), HD=(-4, 0, 20))
        if item:
            for p in (up, dn, toss):
                p.update(LA=hold['LA'], LE=hold['LE'], LH=hold['LH'] - vec(p['T'])[0])
        return K([(0, dn), (.30, dn), (.85, up), (1.15, toss), (1.35, toss), (2.0, dn)], b, {1.15})[0]
    if motion == 'reap':
        a = L(-10, RA=(62, 0, -38), RE=12, T=(-32, 0, -14), M=-12, HD=16, RK=-30, RL=8, LK=-32, LL=28, Y=-.055)
        c = L(-10, RA=(58, 0, 52), RE=34, T=(-34, 0, 16), M=-12, HD=16, RK=-30, RL=8, LK=-32, LL=28, Y=-.055)
        for p in (a, c):
            p.update(LA=20, LE=20, LH=6)
        return K([(0, a), (.15, a), (.42, c), (.60, c), (1.15, a)], b, {.42})[0]
    if motion == 'stir':
        ks = []
        for i in range(9):
            a = 2 * math.pi * i / 8
            ks.append((i * .16, dict(L(-35, RA=(50 + 9 * math.cos(a), 0, 14 + 13 * math.sin(a)), RE=34 - 9 * math.cos(a), T=-9), LA=(24, 0, -8), LE=58, LH=-73, HD=-16)))
        return K(ks, b)[0]
    if motion == 'tend':       # torch or tongs pushed into the fire and back
        out_ = L(6, RA=(38, 0, 12), RE=52, T=-4, HD=-8, LA=(28, 0, -14), LE=56, LH=-80)
        in_ = L(-8, RA=(68, 0, 12), RE=10, T=-18, M=-6, HD=4, LA=(28, 0, -14), LE=56, LH=-66, RK=-14, LK=-16, LL=18, Y=-.015)
        turn = dict(in_, RE=(10, 35, 0))
        return K([(0, out_), (.55, in_), (.95, turn), (1.30, in_), (1.85, out_), (2.2, out_)], b)[0]
    if motion == 'blow':
        a = L(-14, RA=(62, 0, 20), RE=26, LA=(66, 0, -34), LE=24, T=-4, HD=4)
        c = dict(L(-14, RA=(66, 0, 20), RE=22, LA=(70, 0, -34), LE=20, T=-9, HD=2))
        return K([(0, a), (1.1, c), (1.6, c), (2.4, a)], b)[0]
    if motion == 'wrench':
        a = L(62, RA=(56, 0, 22), RE=34, LA=(50, 0, -26), LE=42, T=-12, HD=-8)
        c = L(-24, RA=(50, 0, 22), RE=30, LA=(50, 0, -26), LE=42, T=-15, HD=-7)
        if item:
            for p in (a, c):
                p.update(LH=-80)
        return K([(0, a), (.45, c), (.60, c), (.95, a)], b)[0]
    if motion == 'saw':
        back = L(-24, RA=(8, 0, 14), RE=78, T=-14, M=-5, HD=0, LA=(44, 0, -18), LE=22)
        fwd = L(-24, RA=(54, 0, 14), RE=20, T=-20, M=-5, HD=4, LA=(44, 0, -18), LE=22)
        if item:
            for p in (back, fwd):
                p.update(LH=-46)
        return K([(0, back), (.40, fwd), (.85, back)], b)[0]
    if motion == 'write':
        ks = []
        for i in range(8):
            x = i % 4
            p = dict(LA=(36, 0, -22), LE=72, LH=(-70, 0, 0), T=-5, HD=(-24, 0, -4), RA=(42 + 2 * (i % 2), 0, 40 - 7 * x), RE=68 - 3 * (i % 2))
            p = L(58, **p) if tool else dict(p, RH=-35)
            ks.append((i * .24, p))
        ks.append((2.0, ks[0][1]))
        return K(ks, b)[0]
    if motion == 'paint':
        mk = lambda ra, ry: dict(L(20, RA=(ra, 0, ry), RE=24, T=-3), LA=(30, 0, -14), LE=62, LH=-70, HD=(-2, 0, ry * .4))
        return K([(0, mk(72, 18)), (.40, mk(58, 14)), (.80, mk(74, -8)), (1.20, mk(60, -12)), (1.65, mk(64, 24)), (2.1, mk(72, 18))], b)[0]
    if motion == 'sew':
        a = L(14, RA=(46, 0, 34), RE=52, LA=(44, 0, -32), LE=54, LH=-70, T=-7, HD=-20)
        c = L(-14, RA=(52, 0, 24), RE=40, LA=(46, 0, -28), LE=50, LH=-70, T=-8, HD=-20)
        return K([(0, a), (.35, c), (.55, c), (.95, a)], b)[0]
    if motion == 'craft':      # both hands kneading, sorting or turning something on the workbench
        lh = -58 if item else 0
        a = dict(RA=(54, 0, 26), RE=26, RH=-20, LA=(38, 0, -26), LE=58, LH=lh - 10, T=(-13, 0, 7), HD=-12)
        c = dict(RA=(38, 0, 26), RE=58, RH=-20, LA=(54, 0, -26), LE=26, LH=lh, T=(-13, 0, -7), HD=-12)
        return K([(0, a), (.50, c), (1.0, a)], b)[0]
    if motion == 'pour':
        a = dict(LA=(52, 0, -18), LE=44, LH=-96, RA=(40, 0, 28), RE=60, RH=-10, T=-4, HD=-12)
        c = dict(a, LE=(44, 0, 0), LH=(-96, -62, 0), HD=-18, T=-8)
        s = dict(a, LA=(62, 0, -18), LH=-106)
        return K([(0, a), (.5, c), (1.2, c), (1.6, a), (1.8, s), (2.0, a), (2.2, s), (2.5, a)], b)[0]
    if motion == 'haul':       # stooping to fill or set down something heavy
        dn = dict(RA=(46, 0, 8), RE=6, LA=(46, 0, -8), LE=6, RH=-6, LH=-6, T=-34, M=-14, HD=18, RK=-38, RL=14, LK=-40, LL=34, Y=-.085)
        up = dict(RA=(18, 0, 4), RE=30, LA=(18, 0, -4), LE=30, RH=-46, LH=-46, T=-2, HD=-6)
        return K([(0, dn), (.35, dn), (1.05, up), (1.45, up), (2.1, dn)], b)[0]
    if motion == 'pump':
        a = L(40, RA=(76, 0, 14), RE=20, LA=(hold.get('LA', 60)), LE=hold.get('LE', 20), T=2, HD=-8)
        c = L(-30, RA=(36, 0, 14), RE=30, LA=(hold.get('LA', 60)), LE=hold.get('LE', 20), T=-18, M=-6, HD=4, RK=-14, LK=-16, LL=18, Y=-.02)
        return K([(0, a), (.50, c), (.60, c), (1.2, a)], b)[0]
    if motion == 'fish':
        a = L(40, RA=(34, 0, 10), RE=44, T=-2, HD=-14)
        t = L(62, RA=(44, 0, 10), RE=52, T=4, HD=-10)
        n_ = L(36, RA=(34, 0, 10), RE=42, T=-3, HD=-15)
        return K([(0, a), (1.2, n_), (2.2, a), (2.4, t), (2.7, a), (2.9, t), (3.4, a), (4.0, a)], b)[0]
    if motion == 'feed':       # scattering grain, showing goods
        a = dict(RA=(36, 0, 30), RE=70, RH=-10, T=-6, HD=-14)
        c = dict(RA=(58, 0, -38), RE=12, RH=-20, T=(-10, 0, -14), HD=(-14, 0, -8))
        return K([(0, a), (.30, a), (.60, c), (.85, c), (1.7, a)], b)[0]
    if motion == 'pray':
        a = dict(RA=20, RE=44, RH=-64, LA=(44, 0, -44), LE=84, LH=-10, T=-8, HD=-22)
        c = dict(RA=48, RE=52, RH=-100, LA=(74, 0, -8), LE=52, LH=10, T=3, HD=14)
        return K([(0, a), (.8, a), (1.5, c), (2.2, c), (3.0, a)], b)[0]
    # ------------------------------------------------------------ guards: aim at both ends, recoil at 0, reload between
    end = cooldown * 1.12
    late = cooldown * .90 - .15                            # aimed again before the earliest possible next shot
    if motion == 'bow':
        aim = L(86, RA=(88, 0, 6), RE=0, LA=(82, 0, -6), LE=112, T=(0, 0, -18), HD=(0, 0, 14))
        rel = L(80, RA=(90, 0, 6), RE=0, LA=(80, 0, 34), LE=70, T=(2, 0, -24), HD=(0, 0, 16))
        low = L(40, RA=(44, 0, 6), RE=14, LA=(40, 0, -10), LE=60, T=-2, HD=-6)
        quiver = L(40, RA=(48, 0, 6), RE=14, LA=(150, 0, 10), LE=100, T=-2, HD=-4)
        nock = L(70, RA=(72, 0, 6), RE=4, LA=(74, 0, -34), LE=24, T=(-2, 0, -8), HD=-4)
        return K([(0, aim), (.07, rel), (.45, rel), (1.0, low), (1.6, quiver), (2.1, quiver), (2.8, nock), (late, aim), (end, aim)], b, {.07})[0]
    if motion == 'repeat':                                     # magazine rifle: shot, bolt, aimed again
        aim = L(1, RA=(36, 0, 18), RE=94, LA=(70, 0, -32), LE=22, T=(-3, 0, -6), HD=(-5, 0, 2), RK=-8, LK=-12, LL=16)
        kick = L(9, RA=(32, 0, 18), RE=106, LA=(72, 0, -32), LE=28, T=(6, 0, -9), HD=(-6, 0, 2), RK=-12, LK=-8, LL=13)
        bolt = L(8, RA=(30, 0, 26), RE=100, LA=(70, 0, -32), LE=24, T=(-2, 0, -2), HD=(-10, 0, 6), RK=-8, LK=-12, LL=16)
        return K([(0, aim), (.05, kick), (.30, aim), (.52, bolt), (.68, dict(bolt, RE=112)), (.84, bolt), (1.10, aim), (end, aim)], b, {.05})[0]
    if motion == 'burst':                                      # machine gun: five rounds shake the shoulder, then aimed again
        aim = L(1, RA=(32, 0, 18), RE=88, LA=(62, 0, -34), LE=26, T=(-6, 0, -6), HD=(-2, 0, 2), RK=-16, LK=-20, LL=22, Y=-.03)
        kick = dict(L(4, RA=(29, 0, 18), RE=96, LA=(62, 0, -34), LE=32, T=(-1, 0, -8), HD=(-5, 0, 2), RK=-18, LK=-18, LL=21, Y=-.03))
        return K([(0, aim)] + [(.04 + .05 * i, kick if i % 2 == 0 else aim) for i in range(10)] + [(.75, aim), (end, aim)], b, {.04})[0]
    if motion in ('musket', 'crossbow', 'handcannon'):
        heavy = motion == 'handcannon'
        aim = L(1, RA=(36, 0, 18), RE=94, LA=(70, 0, -32), LE=22, T=(-3, 0, -6), HD=(-5, 0, 2), RK=-8, LK=-12, LL=16)
        kick = L(24 if heavy else 12, RA=(32, 0, 18), RE=108, LA=(74, 0, -32), LE=30, T=(12 if heavy else 7, 0, -10), HD=(-6, 0, 2), RK=-14, LK=-6, LL=12)
        low = L(-52, RA=(26, 0, 16), RE=26, LA=(56, 0, -40), LE=20, T=-10, HD=-18)
        ram1 = dict(low, LA=(36, 0, -44), LE=30)
        ram2 = dict(low, LA=(70, 0, -44), LE=52)
        keys = [(0, aim), (.06, kick), (.45, aim), (1.1, low)]
        t = 1.6
        while t + 1.1 < late - .9:
            keys += [(t, ram2), (t + .5, ram1)]
            t += 1.0
        return K(keys + [(late - .7, low), (late, aim), (end, aim)], b, {.06})[0]
    if motion == 'sling':
        thr = dict(RA=(62, 0, 18), RE=4, RH=40, T=(-16, 0, 22), HD=(4, 0, -14), LA=(30, 0, -6), LE=20)
        low = dict(RA=(24, 0, 10), RE=30, RH=0, T=-3, LA=(40, 0, -30), LE=40, HD=-8)
        keys = [(0, dict(thr, RA=(120, 0, -6), RH=80)), (.10, thr), (.45, thr), (1.0, low)]
        t = 1.3
        i = 0
        while t < end:
            a = i * math.pi / 2
            keys.append((t, dict(RA=(142 + 10 * math.cos(a), 12 * math.sin(a), 10), RE=26, RH=(60 + 25 * math.cos(a), 45 * math.sin(a), 0), T=(3, 0, -12), HD=(0, 0, 8), LA=(54, 0, -10), LE=10)))
            t += .11
            i += 1
        return K(keys + [(end, keys[0][1])], b, {.10})[0]
    if motion == 'throw':      # bomb or flask in the left hand
        back = dict(LA=(150, 0, -6), LE=64, LH=-30, RA=(60, 0, -6), RE=10, T=(10, 0, 26), HD=(0, 0, -18), RL=-16, LL=20)
        thr = dict(LA=(58, 0, -14), LE=6, LH=-20, RA=(-14, 0, 0), RE=24, T=(-18, 0, -24), HD=(6, 0, 16), RL=-18, LL=24, LK=-22, Y=-.02)
        rest = dict(LA=(30, 0, -10), LE=66, LH=-80, RA=(38, 0, 34), RE=76, T=-4, HD=-16)
        return K([(0, back), (.14, thr), (.55, thr), (1.3, rest), (late - .8, rest), (late, back), (end, back)], b, {.14})[0]
    raise ValueError(f'unknown motion {motion}')


# job: motion
MOTION = {n: 'hoe' for n in jobkit.CROPS}
MOTION.update(chickenfarmer='feed', composter='shovel', beekeeper='craft', forester='chop', woodcutter='chop', fisherman='fish', cook='stir', firepit='tend', grinder='craft', blastfurnace='tend', bloomery='tend',
              smelter='tend', kiln='shovel', glassblower='blow', coppersmith='hammer', metallathe='wrench', tinkerer='wrench', engineer='wrench', gunsmith='craft', trapfixer='hammer', tabulator='write',
              printingpress='write', cottonengine='craft', waterpump='pump', watergatherer='haul', constructor='hammer', jobblockcrafter='saw', jobblockcrafteradvanced='saw', chestmaker='saw', stonemason='hammer',
              fletcher='craft', roper='craft', tailor='sew', dyer='craft', tanner='saw', potter='craft', papermaker='write', artist='paint', jeweller='craft', alchemist='pour', researcher='pour', scribe='write',
              writer='write', sanctifier='pray', trader='feed', miner='dig', bowguard='bow', crossbowguard='crossbow', musketguard='musket', handcannonguard='handcannon', slingguard='sling',
              grenadelauncherguard='throw', poisonguard='throw', baker='craft', brewer='stir', herbalist='pour', clockmaker='sew', machinist='wrench', concreteworker='shovel', electrician='wrench', chemist='pour', armourer='hammer', rifleman='repeat', gunner='burst', hempworker='craft')
COOLDOWN = {}
for _block in (GAME + 'baseconfig/generateblocks_guards.json',):
    def _scan(o):
        if isinstance(o, dict):
            if 'cooldownShot' in o:
                COOLDOWN[o['npcType'].removeprefix('pipliz.')] = float(o['cooldownShot'])
            for v in o.values():
                _scan(v)
        elif isinstance(o, list):
            for v in o:
                _scan(v)
    _scan(json.load(open(_block, encoding='utf-8-sig')))
GUARD_COOLDOWN = dict(bowguard=COOLDOWN['guardbowday'], crossbowguard=COOLDOWN['guardcrossbowday'], musketguard=COOLDOWN['guardmusketday'], handcannonguard=COOLDOWN['guardhandcannonday'],
                      slingguard=COOLDOWN['guardslingerday'], grenadelauncherguard=COOLDOWN['guardgrenadeday'], poisonguard=COOLDOWN['guardpoison'], rifleman=4.0, gunner=2.0)


# ---------------------------------------------------------------- zombie clips
def zombie_walk(style):
    """Two-second shamble: the second step cycle differs from the first so it never looks mechanical."""
    out = []
    for i in range(49):
        a = 2 * math.pi * i / 24
        h = 2 * math.pi * i / 48
        s = math.sin(a)
        f = i % 24
        g = lambda k: float(MLEGS[k][f])
        twitch = max(0.0, math.sin(h * 1 + 1.0)) ** 24
        p = {k: g(k) for k in ('RL', 'RK', 'RF', 'LL', 'LK', 'LF')}
        y = float(MLEGS['Y'][f])
        if style == 'limp':            # drags the right leg, one arm reaching, head lolling
            p.update(RL=-12 + g('RL') * .40, RK=-6 + g('RK') * .25, RF=22)
            p.update(M=(-8, 4 * s, 0), T=(-14 + 3 * math.cos(a), 9 + 7 * s, 10 * s), HD=(6 + 24 * twitch, -26 + 8 * math.sin(h), 14 * math.sin(h) + 40 * twitch))
            p.update(RA=(80 + 9 * math.sin(h), 0, 10), RE=18 + 8 * s, RH=(-34 + 12 * math.sin(h * 2)), LA=(6 - 16 * s, -6, 0), LE=8, LH=14)
            y -= .030 + .022 * max(0, -s)
        elif style == 'reach':         # classic grasping walk
            p.update(M=(-6, 0, 0), T=(-9 + 2 * math.cos(2 * a), 5 * s, 6 * s), HD=(10 - 22 * twitch, 16 * math.sin(h), 10 * math.sin(h * 2)))
            p.update(RA=(86 + 8 * s, 0, 10 + 8 * math.sin(h)), RE=10 + 14 * max(0, s), RH=-28 + 14 * s, LA=(78 - 8 * s, 0, -12 + 8 * math.sin(h)), LE=14 + 14 * max(0, -s), LH=-26 - 14 * s)
            y -= .015
        elif style == 'hunch':         # ghoul: bent double, knuckles low, face up, sharp head jerks
            p.update(RL=g('RL') + 22, LL=g('LL') + 22, RK=g('RK') - 34, LK=g('LK') - 34, RF=g('RF') + 12, LF=g('LF') + 12)
            p.update(M=-20, T=(-30 + 3 * math.cos(2 * a), 0, 8 * s), HD=(44 - 12 * twitch, 26 * twitch + 6 * math.sin(h), 22 * math.sin(h) - 50 * twitch))
            p.update(RA=(52 - 26 * s, -10, 0), RE=26, RH=-20, LA=(52 + 26 * s, 10, 0), LE=26, LH=-20)
            y -= .120
        elif style == 'stomp':         # brute: heavy, arms wide, whole body rolling
            p.update(RL=g('RL') * 1.1, LL=g('LL') * 1.1)
            p.update(HP=(0, 7 * s, 8 * s), M=(-6, -3 * s, 0), T=(-12 + 4 * math.cos(2 * a), -5 * s, -16 * s), HD=(8, 6 * s, 10 * s + 18 * twitch))
            p.update(RA=(14 - 26 * s, -16, 0), RE=34, RH=-6, LA=(14 + 26 * s, 16, 0), LE=34, LH=-6)
            y -= .020
        elif style == 'glide':         # wraith lord: legs trail, the body hangs and sways
            p.update(RL=-14 + 5 * math.sin(h), LL=-20 - 5 * math.sin(h), RK=-26, LK=-18, RF=-38, LF=-42)
            p.update(M=(-6, 3 * math.sin(h), 0), T=(-8 + 3 * math.sin(h * 2), 0, 5 * math.sin(h)), HD=(2, 12 * math.sin(h) + 30 * twitch, 16 * math.sin(h)))
            p.update(RA=(54 + 10 * math.sin(h * 2), -22, 0), RE=38, RH=-44 + 12 * math.sin(h * 3), LA=(46 - 10 * math.sin(h * 2), 24, 0), LE=44, LH=-40 - 12 * math.sin(h * 3))
            y = .055 + .030 * math.sin(h * 2)
        p['Y'] = y
        out.append(p)
    return out


def zombie_stand(style):
    """Swaying on the spot: the upper body of the walk at a third of its speed over planted legs."""
    walk_, out = zombie_walk(style), []
    feet = dict(RL=10, RK=-46, RF=36, LL=34, LK=-50, LF=16) if style == 'hunch' else dict(RL=-14, RK=-26, RF=-38, LL=-20, LK=-18, LF=-42) if style == 'glide' else dict(RL=-9, RK=-10, RF=17, LL=13, LK=-14, LF=1)
    for i in range(145):
        a, b, f = walk_[i // 3], walk_[min(i // 3 + 1, 48)], i % 3 / 3
        p = {k: vec(a[k]) * (1 - f) + vec(b[k]) * f for k in a}
        out.append({**p, **feet, 'HP': (0, 1.5 * math.sin(2 * math.pi * i / 144), 0)})
    return out


def zombie_attack(style):
    """Shown only while a monster really hits a colonist, a player or a door."""
    st = {'RL': -12, 'RK': -14, 'RF': 18, 'LL': 18, 'LK': -18, 'LF': 2}
    if style == 'stomp':
        up = dict(RA=(158, -8, 8), RE=34, LA=(158, 8, -8), LE=34, T=12, HD=(10, 0, 0))
        dn = dict(RA=(46, 0, 14), RE=10, LA=(46, 0, -14), LE=10, T=-30, M=-10, HD=(20, 0, 0), RK=-34, LK=-36, LL=30, Y=-.07)
        return frames([(0, up), (.28, up), (.46, dn), (.80, dn), (1.6, up)], st, {.46})[0]
    if style == 'glide':
        base = dict(RL=-10, RK=-26, RF=-36, LL=-18, LK=-20, LF=-40)
        a = dict(base, RA=(120, -30, 0), RE=40, RH=-50, LA=(120, 30, 0), LE=40, LH=-50, T=8, HD=(16, 12, 0), Y=.08)
        c = dict(base, RA=(84, 0, 12), RE=4, RH=10, LA=(84, 0, -12), LE=4, LH=10, T=-18, HD=(-6, -10, 0), Y=.05)
        return frames([(0, a), (.5, a), (.68, c), (1.0, c), (1.8, a)], st, {.68})[0]
    hunch = style == 'hunch'
    t, hd = (-34, 38) if hunch else (-12, 4)
    k = dict(RL=10, RK=-46, RF=36, LL=34, LK=-50, LF=16, M=-16, Y=-.12) if hunch else dict(M=-5)
    a = dict(k, RA=(140, -8, -8), RE=40, RH=-30, LA=(62, 0, -10), LE=30, LH=-30, T=(t + 4, 0, -26), HD=(hd, 18, 20))
    ra = dict(k, RA=(44, 0, 44), RE=12, RH=-10, LA=(80, 0, 0), LE=44, LH=-30, T=(t - 8, 0, 24), HD=(hd + 6, -14, -18))
    c = dict(k, RA=(62, 0, 10), RE=30, RH=-30, LA=(140, 8, 8), LE=40, LH=-30, T=(t + 4, 0, 26), HD=(hd, -18, -20))
    lb = dict(k, RA=(80, 0, 0), RE=44, RH=-30, LA=(44, 0, -44), LE=12, LH=-10, T=(t - 8, 0, -24), HD=(hd + 6, 14, 18))
    z = .8 if hunch else 1.0
    return frames([(0, a), (.20 * z, a), (.36 * z, ra), (.62 * z, c), (.80 * z, c), (.96 * z, lb), (1.3 * z, a)], st, {.36 * z, .96 * z})[0]


# ---------------------------------------------------------------- output
def bed(tool):
    """The game's sleeping pose with the tool laid along the body."""
    out = {b: BED[b, 'rotation'][0].astype(float) for b in BONES}
    if tool:
        a = tool_angle(tool)
        out['HandR'] = quat((-90 - a) if a < 0 else (90 - a))
    return out


def write(path, idle_, walk_, bed_, src=COL, items=ITEMS):
    nodes = src['nodes']
    index = {n['name']: i for i, n in reversed(list(enumerate(nodes)))}
    rest = {b: np.array(nodes[index[b]].get('translation', (0, 0, 0)), float) for b in BONES}
    j = {'asset': {'version': '2.0', 'generator': 'Ambry Colonists'}, 'scene': src['scene'], 'scenes': src['scenes'], 'nodes': [dict(n) for n in nodes], 'skins': [dict(s) for s in src['skins']],
         'animations': [], 'accessors': [], 'bufferViews': []}
    for n in j['nodes']:
        n.pop('mesh', None); n.pop('skin', None)
    for q in items:
        hand = j['nodes'][index['Hand' + q[-1]]]; hand['children'] = [*hand.get('children', []), len(j['nodes'])]; index[q] = len(j['nodes']); j['nodes'].append({'name': q})
        for s in j['skins']:
            s['joints'] = [*s['joints'], index[q]]
    for s in j['skins']:
        s.pop('inverseBindMatrices', None)
    buf = bytearray()

    def acc(arr, kind):
        arr = np.asarray(arr, np.float32)
        j['bufferViews'].append({'buffer': 0, 'byteOffset': len(buf), 'byteLength': arr.nbytes})
        a = {'bufferView': len(j['bufferViews']) - 1, 'componentType': 5126, 'count': len(arr), 'type': kind}
        if kind == 'SCALAR':
            a.update(min=[float(arr.min())], max=[float(arr.max())])
        j['accessors'].append(a)
        buf.extend(arr.tobytes())
        return len(j['accessors']) - 1

    for name, fr in (('bed', None), ('idle', idle_), ('walk', walk_)):
        n = 2 if fr is None else len(fr)
        times, ends = acc(np.arange(n) / FPS, 'SCALAR'), acc(np.array((0, (n - 1) / FPS)), 'SCALAR')
        anim = {'name': name, 'channels': [], 'samplers': []}
        for b in BONES:
            if fr is None:
                q = np.array([bed_[b]] * 2)
                t = np.array([rest[b]] * 2)
            else:
                key = next(k for k, v in SHORT.items() if v == b)
                q = np.array([quat(*vec(p.get(key, 0))) for p in fr])
                for i in range(1, n):
                    if q[i] @ q[i - 1] < 0:
                        q[i] = -q[i]
                t = np.array([rest[b] + ((p.get('X', 0.0), p.get('Y', 0) if np.isscalar(p.get('Y', 0)) else p['Y'][0], 0) if b == 'Hips' else (0, 0, 0)) for p in fr])
            for path_, arr, kind in (('rotation', q, 'VEC4'), ('translation', t, 'VEC3')):
                still = n > 2 and np.ptp(arr, axis=0).max() < 1e-6
                if still:
                    arr = arr[[0, -1]]
                anim['samplers'].append({'input': ends if still else times, 'output': acc(arr, kind), 'interpolation': 'LINEAR'})
                anim['channels'].append({'sampler': len(anim['samplers']) - 1, 'target': {'node': index[b], 'path': path_}})
        for q in items:
            put = [p['ITEMS'].get(q[4:], (HIDDEN, np.eye(3))) if 'ITEMS' in p else ((0, 0, 0) if 'AB'.index(q[4]) == p.get('SET', 0) else HIDDEN, np.eye(3)) for p in (fr or [{}, {}])]
            spin = np.array([quat(*workclips.angles(r)) for _, r in put])
            for i in range(1, len(spin)):
                if spin[i] @ spin[i - 1] < 0: spin[i] = -spin[i]
            for path_, arr, kind in (('rotation', spin, 'VEC4'), ('translation', np.array([a for a, _ in put], float), 'VEC3')):
                still = len(arr) > 2 and np.ptp(arr, axis=0).max() == 0
                arr = arr[[0, -1]] if still else arr
                anim['samplers'].append({'input': times if len(arr) == n else ends, 'output': acc(arr, kind), 'interpolation': 'LINEAR'})
                anim['channels'].append({'sampler': len(anim['samplers']) - 1, 'target': {'node': index[q], 'path': path_}})
        j['animations'].append(anim)
    j['buffers'] = [{'byteLength': len(buf)}]
    js = json.dumps(j, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'wb').write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(buf)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(buf), 0x004E4942) + bytes(buf))


ZOMBIES = {'monster25': ('reach', 'limp'), 'monster100': ('limp', 'reach'), 'monster250': ('hunch', 'reach'), 'monster1500': ('limp', 'stomp'), 'monster5000': ('stomp', 'stomp'), 'monster25000': ('glide', 'glide')}


def kit(mesh, stage=0):
    """(right tool, left item) of a job in its first or second set."""
    if stage:
        return workclips.second(mesh)[:2]
    return (jobkit.KIT[mesh][2], jobkit.KIT[mesh][3]) if mesh in jobkit.KIT else (None, None)


def phases(mesh):
    """Type suffixes of a job's animated types: w works, x restarts a guard's clip on every shot, q plants (forester)."""
    return [] if not MOTION.get(mesh) else ['w', 'x'] if mesh in GUARD_COOLDOWN else ['w', 'q'] if mesh == 'forester' else ['w']


def part(mesh, stage, motion):
    """Frames of one part of the work, marked with the set of things it needs in the hands."""
    tool, item = kit(mesh, stage)
    field = mesh in workclips.GROUND or mesh in workclips.HARVEST
    if mesh == 'forester':
        keys, hard = workclips.plant() if stage else workclips.fell()
    elif mesh in workclips.HARVEST and not stage:
        keys, hard = workclips.harvest(mesh, tool, item, tool_angle(tool) if tool else 0)
    elif stage and field:
        keys, hard = workclips.ground(motion)
    elif motion in workclips.BENCH or stage:
        keys, hard = workclips.story(motion, tool, item, tool_angle(tool) if tool else 0)
    else:                                                      # other work: several swings in a row
        once = work(motion, tool, item)
        return workclips.alive([dict(p, SET=stage) for p in (once[:-1] * max(2, round(5.5 / (len(once) / FPS))) + once[-1:])])
    return workclips.alive([dict(p, SET=stage) for p in frames(keys, {}, hard)[0]])


def stance(mesh):
    """Metres the server moves a worker towards the work. The game puts them into the middle of the next block: 35 cm short of a
    bench, a full step from a sapling, but right inside the plant they harvest. Clips never move the body: that looks like gliding."""
    if not MOTION.get(mesh) or mesh in GUARD_COOLDOWN:
        return 0.0
    return -.66 if mesh in ('berryfarmer', 'hempfarmer') else -.42 if mesh in workclips.HARVEST else .38 if mesh == 'forester' else .26 if MOTION[mesh] in workclips.BENCH else 0.0


def leg_sizes():
    at = {n['name']: np.array(n.get('translation', (0, 0, 0)), float) for n in COL['nodes']}
    return {s: (at[SHORT[s + 'L']][:2], float(np.linalg.norm(at[SHORT[s + 'K']])), float(np.linalg.norm(at[SHORT[s + 'F']]))) for s in 'RL'}


LEGS = leg_sizes()
THIGH, SHIN = math.atan2(.06, .40), math.atan2(-.06, .365)      # the knee sits in front of the line from hip to ankle


def ankle(p, s):
    """(x, y) of an ankle seen from the side."""
    hip, thigh, shin = LEGS[s]
    h = vec(p.get('HP', 0))[0]; u = h + vec(p.get(s + 'L', 0))[0]; k = u + vec(p.get(s + 'K', 0))[0]
    h, u, k = math.radians(h), math.radians(u) + THIGH, math.radians(k) + SHIN
    y = p.get('Y', 0.0)
    return np.array([p.get('X', 0.0) + hip[0] * math.cos(h) - hip[1] * math.sin(h) + thigh * math.sin(u) + shin * math.sin(k),
                     float(y if np.isscalar(y) else y[0]) + hip[0] * math.sin(h) + hip[1] * math.cos(h) - thigh * math.cos(u) - shin * math.cos(k)])


def planted(clip):
    """Keeps both feet where they stand in the first frame; the hips follow and the knees make up the rest."""
    spot = {s: ankle(clip[0], s) for s in 'RL'}
    out = []
    for p in clip:
        p = dict(p); p['X'] = 0.0
        p['X'] = float(np.mean([spot[s][0] - ankle(p, s)[0] for s in 'RL']))
        high = 0.0                                             # a straight leg may be too short for the height of the hips
        for s in 'RL':
            _, thigh, shin = LEGS[s]
            hip = ankle(dict(p, **{s + 'L': -vec(p.get('HP', 0))[0] - math.degrees(THIGH), s + 'K': math.degrees(THIGH - SHIN)}), s) + (0, thigh + shin)
            high = max(high, hip[1] - spot[s][1] - math.sqrt(max(0.0, ((thigh + shin) * .999) ** 2 - (hip[0] - spot[s][0]) ** 2)))
        y = p.get('Y', 0.0); p['Y'] = float(y if np.isscalar(y) else y[0]) - high
        for s in 'RL':
            _, thigh, shin = LEGS[s]
            old = [vec(p.get(s + n, 0)) for n in 'LKF']
            h = vec(p.get('HP', 0))[0]
            straight = dict(p, **{s + 'L': old[0], s + 'K': old[1]})
            u = math.radians(h + old[0][0]) + THIGH; k = u - THIGH + SHIN + math.radians(old[1][0])
            hip = ankle(straight, s) - np.array([thigh * math.sin(u) + shin * math.sin(k), -thigh * math.cos(u) - shin * math.cos(k)])
            d = spot[s] - hip
            r = min(float(np.hypot(*d)), (thigh + shin) * .9995)
            bend = math.acos(max(-1.0, min(1.0, (r * r - thigh ** 2 - shin ** 2) / (2 * thigh * shin))))
            lead = math.atan2(shin * math.sin(bend), thigh + shin * math.cos(bend))
            new = (math.degrees(math.atan2(d[0], -d[1]) + lead - THIGH) - h, -math.degrees(bend - THIGH + SHIN))
            for n, o, a in zip('LKF', old, (*new, old[0][0] + old[1][0] + old[2][0] - new[0] - new[1])):
                p[s + n] = np.array([a, o[1], o[2]])
        out.append(p)
    return out


def job_clip(mesh, suffix, female=False):
    clip = day(mesh, suffix, female)
    return clip if mesh in GUARD_COOLDOWN or mesh in workclips.WHOLE else planted(clip)


# What a tool sounds like when it strikes or strokes.
TOOL_SOUND = dict(snips='ambrysnip', hempsickle='ambryswish', presslever='ambrymetalsmall', pin='ambryrustle', tweezers='ambryratchet', hammer='ambrywood', axe='woodCut', pickaxe='ambrystone', saw='ambrysaw', knife='ambrysaw', scissors='ambrysnip', sickle='ambryswish', shovel='ambrydig', fork='ambrydig', hoe='ambrydig', wrench='ambryratchet',
                  quill='ambryscratch', brush='ambryscratch', seal='ambrywood', rag='ambryrustle', ladle='ambrypour', vial='ambrypour', pail='ambrypour', tongs='ambrymetalsmall', blowpipe='ambryrustle', pistol='ambrymetalsmall')
ITEM_SOUND = dict(basket='ambryrustle', flask='ambrypour', pail='ambrypour', book='ambryscratch', sheets='ambryscratch', scroll='ambryscratch', spool='ambryrustle', hide='ambrysaw', rope='ambryrustle', pot='ambryrustle', gem='ambrymetalsmall', gear='ambryratchet', sack='ambryrustle')
METAL = ('coppersmith', 'machinist', 'armourer', 'blastfurnace', 'bloomery', 'metallathe', 'tinkerer')


def hits(mesh, suffix):
    """(length, [(seconds, sound)]) of a work clip: marked impacts, or the end of each stroke where nothing strikes."""
    clip = day(mesh, suffix); reach_ = []
    for p in clip:
        a, e, y = vec(p.get('RA', 0)), vec(p.get('RE', 0))[0], math.radians(vec(p.get('RA', 0))[2])
        lean = math.radians(vec(p.get('T', 0))[0] + vec(p.get('M', 0))[0]); u, f = math.radians(a[0]) + lean, math.radians(a[0] + e) + lean
        flat = .28 * math.sin(u) + .30 * math.sin(f); reach_.append((flat * math.cos(y), -.28 * math.cos(u) - .30 * math.cos(f), flat * math.sin(y)))
    v = np.linalg.norm(np.diff(np.array(reach_), axis=0), axis=1) * FPS
    out, last, peak = [], -1.0, 0.0
    for i, p in enumerate(clip):
        tool, item = kit(mesh, int(p.get('SET', 0)))
        sound = 'ambrystone' if mesh == 'stonemason' and tool == 'hammer' else 'ambrymetal' if mesh in METAL and tool == 'hammer' else TOOL_SOUND.get(tool) or ITEM_SOUND.get(item)
        speed = v[min(i, len(v) - 1)]; peak = max(peak, speed)
        if 'HIT' in p or not any('HIT' in q for q in clip[max(0, i - 18):i + 19]) and peak > .30 and speed < .45 * peak:
            if sound and i / FPS - last > (.16 if 'HIT' in p else .42): out.append((i / FPS, sound)); last = i / FPS
            peak = 0.0
    return (len(clip) - 1) / FPS, out


def day(mesh, suffix, female=False):
    """The whole working day of a job in one loop: main tool, second set of things, a closer look or a short rest."""
    motion = MOTION[mesh]
    if mesh in GUARD_COOLDOWN:
        return work(motion, *kit(mesh), GUARD_COOLDOWN[mesh])
    if mesh in workclips.WHOLE:
        return workclips.WHOLE[mesh](female)
    if mesh == 'forester':
        return part(mesh, int(suffix != 'w'), motion)
    more = workclips.second(mesh)
    out = part(mesh, 0, motion) * (2 if mesh in workclips.HARVEST else 1)
    for m in more[3] if more else ():
        out += part(mesh, 1, m)
    return out


def names(mesh, female):
    """(idle clip, {type suffix: clip}) used by one job model."""
    tool, item = kit(mesh)
    g = 'f' if female else 'm'
    return f'{g}_{tool or "none"}_{"item" if item else "free"}', {k: f'{g}_{mesh}_{"w" if k == "x" else k}' for k in phases(mesh)}


def main(out):
    import concurrent.futures as cf
    todo = {}
    for mesh in [*jobkit.KIT, 'harry', 'networkplayer']:
        for female in (False, True):
            base, busy = names(mesh, female)
            todo[base] = (mesh, female, None)
            for k in phases(mesh):
                todo[busy[k]] = (mesh, female, 'w' if k == 'x' else k)
    for old in os.listdir(out) if os.path.isdir(out) else ():
        os.remove(f'{out}/{old}')
    with cf.ProcessPoolExecutor(8) as ex:
        list(ex.map(make, [(out, n, *v) for n, v in todo.items()]))
    # The client draws every player with the animation of whichever body fell first, so players and all bodies share this clip.
    todo['dead'] = None; write(f'{out}/dead.glb', idle(False, None, None), walk(False, None, None), bed(None), COL, ())
    for style in sorted({s for v in ZOMBIES.values() for s in v}):
        todo['z_' + style] = None; write(f'{out}/z_{style}.glb', zombie_stand(style), zombie_walk(style), bed(None), MON, ())
        todo['zh_' + style] = None; write(f'{out}/zh_{style}.glb', zombie_attack(style), zombie_walk(style), bed(None), MON, ())
    print(len(todo), 'animation files', sum(os.path.getsize(f'{out}/{d}.glb') for d in todo) // 1024, 'KB')


def make(a):
    out, name, mesh, female, busy = a
    tool, item = kit(mesh)
    write(f'{out}/{name}.glb', job_clip(mesh, busy, female) if busy else idle(female, tool, item), walk(female, tool, item), bed(tool))


if __name__ == '__main__':
    main(sys.argv[1])
