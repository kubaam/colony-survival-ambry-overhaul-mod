"""Builds detailed male/female colonist GLBs from the game's own job models (outfit colours + accessories)."""
import sys, os, json, struct, math, zlib, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, glb
from comp import comps, J, G
import jobkit, workclips

SKIN0 = np.array([1.0, .73, .57])
SKINS = [(.90, .58, .43), (.78, .46, .31), (.60, .33, .20), (.28, .135, .075)]
HAIRS = [(.035, .018, .010), (.12, .05, .02), (.30, .14, .045), (.55, .34, .12), (.33, .07, .02), (.30, .29, .28)]
SEG = 18

def speck(*k):
    """Deterministic -1..1 noise; gives cloth and skin a woven, uneven look."""
    v = math.sin(sum(round(x * 997) * m for x, m in zip(k, (12.9898, 78.233, 37.719)))) * 43758.5453
    return 2 * (v - math.floor(v)) - 1

GUARDISH = ('guard', 'miner', 'constructor', 'networkplayer', 'blastfurnace', 'bloomery', 'smelter', 'trapfixer')

ITEMS = ['ItemAL', 'ItemAR', 'ItemBL', 'ItemBR']                  # children of the hands; clips move the unused set out of sight

class Mesh:
    def __init__(s, bones): s.b = [*bones, *ITEMS]; s.alias = {}; s.low = False; s.bust = 0.0; s.p = []; s.c = []; s.j = []; s.t = []
    def v(s, p, c, bone):
        s.p.append(p); s.c.append(np.clip(c, 0, 1)); s.j.append(s.b.index(s.alias.get(bone, bone))); return len(s.p) - 1
    def shape(s, bone, p, ca):
        if bone != 'Torso' or not s.bust or ca <= 0 or not .25 < p[1] < .56: return p
        lobe = math.exp(-((p[1] - .398) / (.048 if p[1] < .398 else .070)) ** 2) * math.exp(-((abs(p[2]) - .076) / .056) ** 2)
        return (p[0] + s.bust * lobe * min(1, ca * 2), p[1], p[2])
    def patch(s, bone, prof, y0, y1, off, half, color, rows=14, cols=9):
        """Cloth panel lying on the front of a body profile (aprons)."""
        G_ = []
        for i in range(rows + 1):
            y = y0 + (y1 - y0) * i / rows; cx, cz, hx, hz = interp(prof, y); row = []
            for q in range(cols + 1):
                a = half * (2 * q / cols - 1); ca, sa = math.cos(a), math.sin(a); k = (abs(ca) ** 3.2 + abs(sa) ** 3.2) ** (-1 / 3.2)
                row.append(s.shape(bone, (cx + (hx + off) * k * ca, y, cz + (hz + off) * k * sa), ca))
            G_.append(row)
        for i in range(rows):
            for q in range(cols):
                c = np.array(color) * (.62 if q in (0, cols - 1) or i in (0, rows - 1) else 1.0)
                v = [s.v(p, c, bone) for p in (G_[i][q], G_[i][q + 1], G_[i + 1][q + 1], G_[i + 1][q])]
                s.t += [(v[0], v[2], v[1]), (v[0], v[3], v[2])]
    def loft(s, bone, rings, color, n=3.2, seg=SEG, cap=(True, True), shade=None, pleat=0.0, rot=0.0):
        if s.low: seg = max(6, round(seg * .6))
        """rings: (y, cx, cz, hx, hz) ordered bottom to top. color: fn(y,z)->rgb or rgb."""
        fn = color if callable(color) else (lambda y, z: np.array(color, float))
        pts = []
        for y, cx, cz, hx, hz in rings:
            row = []
            for k in range(seg):
                a = 2 * math.pi * (k + .5) / seg + rot; ca, sa = math.cos(a), math.sin(a)
                r = (abs(ca) ** n + abs(sa) ** n) ** (-1 / n)
                f = 1 + (pleat * (1 if k % 2 else -1) if pleat else 0)
                row.append(s.shape(bone, (cx + hx * r * ca * f, y, cz + hz * r * sa * f), ca))
            pts.append(row)
        cache = {}
        def vert(i, k, col):
            key = (i, k, tuple(np.round(col, 3)))
            if key not in cache:
                sh = shade(i / (len(rings) - 1), k) if shade else 1.0
                cache[key] = s.v(pts[i][k], col * sh * (1 + .035 * speck(*pts[i][k])), bone)
            return cache[key]
        for i in range(len(rings) - 1):
            for k in range(seg):
                k2 = (k + 1) % seg
                z = (pts[i][k][2] + pts[i][k2][2]) / 2
                c = fn((rings[i][0] + rings[i + 1][0]) / 2, z)
                a, b, d, e = vert(i, k, c), vert(i, k2, c), vert(i + 1, k2, c), vert(i + 1, k, c)
                s.t += [(a, d, b), (a, e, d)]
        for on, i, flip in ((cap[0], 0, False), (cap[1], len(rings) - 1, True)):
            if not on: continue
            y, cx, cz = rings[i][:3]; c = fn((rings[i][0] + rings[i - 1 if flip else i + 1][0]) / 2, cz + 1e-3)
            o = s.v((cx, y, cz), c * .9, bone); ring = [s.v(p, c * .9, bone) for p in pts[i]]
            for k in range(seg):
                k2 = (k + 1) % seg
                s.t.append((o, ring[k2], ring[k]) if flip else (o, ring[k], ring[k2]))
    def box(s, bone, c, h, col, taper=1.0, rz=0.0, ry=0.0):
        if s.low and sorted(h)[1] < .0065: return               # stitches and other trifles
        """Flat-shaded box; taper scales the +x face, rz tilts in the x-y plane, ry turns around y."""
        c = np.array(c, float); P = []
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    f = taper if sx > 0 else 1
                    x, y, z = sx * h[0], sy * h[1] * f, sz * h[2] * f
                    x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
                    x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
                    P.append(c + (x, y, z))
        for f, sh in (((4, 6, 7, 5), 1), ((0, 1, 3, 2), .85), ((2, 3, 7, 6), 1.05), ((0, 4, 5, 1), .8), ((1, 5, 7, 3), .93), ((0, 2, 6, 4), .93)):
            i = [s.v(P[k], np.array(col) * sh, bone) for k in f]; s.t += [(i[0], i[1], i[2]), (i[0], i[2], i[3])]
    def blob(s, bone, c, r, col, seg=8, rows=4):
        rg = []
        for i in range(rows + 1):
            a = math.pi * (i + .25) / (rows + .5) if 0 < i < rows else (.12 if i == 0 else math.pi - .12)
            rg.append((c[1] - r[1] * math.cos(a), c[0], c[2], r[0] * math.sin(a), r[2] * math.sin(a)))
        s.loft(bone, rg, col, n=2, seg=seg, shade=lambda t, k: .82 + .22 * t)
    def raw(s, pos, col, joint, tri):
        o = len(s.p)
        for p, c, j in zip(pos, col, joint): s.p.append(tuple(p)); s.c.append(c); s.j.append(int(j))
        s.t += [tuple(o + x for x in t) for t in tri]

def interp(prof, y):
    ys = [r[0] for r in prof]
    return [float(np.interp(y, ys, [r[k] for r in prof])) for k in range(1, len(prof[0]))]

class Source:
    """Original job model split into base body (colour source) and job accessories."""
    def __init__(s, path):
        g = s.g = glb.read(path); s.bones = g['bones']; base = []; s.acc = []; s.belt = None; s.hat = []
        for c in comps(g):
            q = g['pos'][c]; lo, hi = q.min(0), q.max(0); sp = hi - lo; b = s.bones[g['joint'][c[0], 0]]
            lum = g['col'][c].mean()
            if b in ('Hips',): is_base = lo[0] < 0
            elif b == 'Middle':
                is_base = sp[2] > .33 and sp[1] > .12
                if not is_base and sp[2] > .33 and sp[1] < .1 and sp[0] > .2: s.belt = (g['col'][c].max(0), lo[1], hi[1]); continue
            elif b == 'Torso': is_base = sp[2] > .35 or (len(c) == 24 and hi[0] < -.12 and abs(sp[2] - .26) < .03 and sp[1] > .2)
            elif b == 'Head': is_base = (len(c) == 24 and hi[1] < .92 and lo[1] < .66 and sp[1] > .22) or (len(c) == 20 and sp[2] < .07)
            elif b.startswith('LowerArm'): is_base = not (len(c) == 24 and sp[1] < .1)
            else: is_base = True
            if is_base: base.append(c)
            else:
                s.acc.append((b, c))
                if b == 'Head': s.hat.append((lo, hi))
        keep = set(np.concatenate(base).tolist()); s.tri = np.array([t for t in g['idx'] if t[0] in keep])
        j = g['joint'][s.tri[:, 0], 0]; s.by = {b: s.tri[j == i] for i, b in enumerate(s.bones)}
        tz = g['pos'][s.by['Torso'].ravel()]; s.H = tz[:, 2].max()
        az = g['pos'][s.by['UpperArmR'].ravel()][:, 2]; s.arm = (az.min() + az.max()) / 2
        s.memo = {}
    def color(s, bone, y, z):
        """Colour of the outermost base surface hit by a ray travelling along -x."""
        key = (bone, round(y, 3), round(z, 2))
        if key in s.memo: return s.memo[key]
        T = s.by[bone]; P = s.g['pos'][T][:, :, [2, 1]]; a = P[:, 0]; u = P[:, 1] - a; v = P[:, 2] - a
        ys = P[:, :, 1]; y = float(np.clip(y, ys.min() + .004, ys.max() - .004))
        zs = P[:, :, 0]; m = (zs.min() + zs.max()) / 2; z = float(np.clip(z, zs.min() + .02, zs.max() - .02))
        w = np.array([z, y]) - a; D = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]; ok = abs(D) > 1e-9; D = np.where(ok, D, 1)
        p = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / D; q = (u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]) / D
        hit = np.where(ok & (p >= -.001) & (q >= -.001) & (p + q <= 1.001))[0]
        if not len(hit): hit = np.array([np.argmin(((P.mean(1) - (z, y)) ** 2).sum(1))])
        X = s.g['pos'][T][:, :, 0]; best = max(hit, key=lambda i: X[i].mean())
        c = s.g['col'][T[best]]; r = c[c.sum(1).argmax()].copy(); s.memo[key] = r; return r

def cloth_loft(m, bone, prof, fn, z, spots, fold, n=3.2, seg=SEG):
    """Loft with creases: spots are (height, width, depth) of places where cloth bunches up."""
    ys = {round(q[0], 4) for q in prof}
    if m.low: spots = []
    for c, w, _ in spots:
        ys |= {round(float(y), 4) for y in np.arange(c - w * 1.3, c + w * 1.3, .0140) if prof[0][0] < y < prof[-1][0]}
    dense = [(y, *interp(prof, y)) for y in sorted(ys)]
    out, sh = [], []
    for y, cx, cz, hx, hz in rings_with_bands(dense, fn, z):
        d = sum(a * math.exp(-((y - c) / w) ** 2) * math.sin((y - c) * 150) for c, w, a in spots)
        out.append((y, cx, cz, hx + d, hz + d)); sh.append(1 + d * 26)
    m.loft(bone, out, fn, n=n, seg=seg, shade=lambda t, i: sh[round(t * (len(out) - 1))] * fold(t, i))

def rings_with_bands(prof, fn, z):
    """Insert a ring wherever the outfit colour changes so seams stay crisp."""
    ys = list(np.arange(prof[0][0], prof[-1][0], .006)); cuts = []; last = None
    for y in ys:
        c = fn(y, z)
        if last is not None and abs(c - last).sum() > .06: cuts.append(y - .003)
        last = c
    allv = sorted([(r[0], 0) for r in prof] + [(c, 1) for c in cuts]); out = []
    for y, k in allv:
        if out and y - out[-1] < .009:
            if k: out[-1] = y
            continue
        out.append(y)
    return [(y, *interp(prof, y)) for y in out]

def build(src, name, female, var, corpse=False):
    rnd = random.Random(zlib.crc32(f'{name}{female}{var}'.encode())); m = Mesh(src.bones); m.low = corpse
    skin = np.array(SKINS[(zlib.crc32(name.encode()) + var * 2 + female) % 4]); hair = np.array(rnd.choice(HAIRS[:5] if female else HAIRS))
    H = src.H; k = .80 if female else 1.0; m.bust = .085 if female else 0.0
    hat_kind, hat_col, tool, item, item_col, apron = jobkit.KIT.get(name, (None,) * 6)
    sets = [('A', tool, item, item_col)] + ([('B', *workclips.second(name)[:3])] if workclips.second(name) else [])
    def cloth(bone):
        def f(y, z):
            c = src.color(bone, y, z)
            return skin if abs(c - SKIN0).sum() < .12 or (c[0] > .8 and .6 < c[1] / c[0] < .8 and c[2] < c[1]) else c
        return f
    fold = lambda t, i: .88 + .12 * t + (.035 if i % 3 == 0 else -.02)
    # --- silhouettes: y -> cx, cz, hx, hz
    if female:
        tor = [(.150, 0, 0, .104, .76 * H), (.26, 0, 0, .106, .77 * H), (.33, .006, 0, .114, .82 * H), (.36, .006, 0, .117, .84 * H), (.385, .007, 0, .119, .87 * H), (.41, .007, 0, .120, .90 * H), (.44, .006, 0, .120, .93 * H), (.48, .006, 0, .118, .97 * H), (.55, 0, 0, .106, 1.0 * H), (.583, 0, 0, .088, .86 * H), (.605, 0, 0, .070, .50 * H), (.620, 0, 0, .058, .30 * H)]
        mid = [(.066, 0, 0, .104, .76 * H), (.11, 0, 0, .104, .76 * H), (.185, 0, 0, .104, .76 * H)]
        skirt = var == 0 and name not in jobkit.GLOVES and not any(x in name for x in GUARDISH)
        hip = [(-.335, 0, 0, .205, 1.12 * H), (-.315, 0, 0, .202, 1.11 * H), (-.19, 0, 0, .168, 1.03 * H), (-.06, 0, 0, .138, .97 * H), (.02, 0, 0, .118, .85 * H), (.07, 0, 0, .108, .78 * H)] if skirt else \
              [(-.165, 0, 0, .152, 1.03 * H), (-.145, 0, 0, .150, 1.02 * H), (-.05, 0, 0, .136, .96 * H), (.02, 0, 0, .116, .85 * H), (.07, 0, 0, .108, .78 * H)]
    else:
        skirt = False
        tor = [(.150, 0, 0, .122, .91 * H), (.28, 0, 0, .126, .94 * H), (.42, 0, 0, .134, H), (.52, 0, 0, .131, 1.01 * H), (.56, 0, 0, .120, 1.03 * H), (.588, 0, 0, .100, .86 * H), (.606, 0, 0, .080, .55 * H), (.620, 0, 0, .066, .34 * H)]
        mid = [(.030, 0, 0, .124, .91 * H), (.11, 0, 0, .121, .89 * H), (.185, 0, 0, .122, .90 * H)]
        hip = [(-.085, 0, 0, .137, .985 * H), (-.07, 0, 0, .136, .98 * H), (.0, 0, 0, .128, .94 * H), (.07, 0, 0, .123, .91 * H)]
    front = lambda prof, y, z=0: interp(prof, y)[0] + interp(prof, y)[2] * (1 - min(1, abs(z) / interp(prof, y)[3]) ** 3.2) ** (1 / 3.2)
    for bone, prof in (('Torso', tor), ('Middle', mid)):
        fn = cloth(bone); cloth_loft(m, bone, prof, fn, .1, [(.205, .035, .0035), (.545, .02, .002)] if bone == 'Torso' else [(.15, .03, .003)], fold, seg=22 if female and bone == 'Torso' else 16)
    tunic = cloth('Hips'); top = lambda y, z: tunic(.04, z); trim = lambda y, z: tunic(.04, z) * (.55 if y < hip[1][0] else 1)
    m.loft('Hips', hip, trim, seg=16 if female else SEG, shade=(lambda t, i: .78 + .22 * t + (.05 if i % 2 else -.04)) if female else fold, pleat=.018 if female else 0)
    m.loft('Hips', [(-.155, 0, 0, .112, .86 * H), (-.06, 0, 0, .12, .90 * H)], lambda y, z: tunic(-.12, z), cap=(True, False))
    # --- neck, collar, shirt front
    m.loft('Torso', [(.595, -.004, 0, .056 * (k + .08), .056 * (k + .08)), (.69, 0, 0, .052 * (k + .08), .052 * (k + .08))], skin * .9, n=2, seg=10, cap=(False, False))
    col = cloth('Torso')(.54, .1); main = cloth('Torso')(.34, .1)
    m.loft('Torso', [(.600, -.004, 0, .082 * k, .088 * k), (.640, -.008, 0, .078 * k, .080 * k), (.634, -.006, 0, .062 * k, .064 * k)], col * .72, n=2.2, cap=(False, False))
    if not female and not apron: m.box('Torso', (front(tor, .36) + .001, .35, 0), (.004, .19, .014), main * .78)
    for y in () if apron else (.50, .42, .34, .26) if not female else (.30, .24, .18):
        m.box('Torso', (front(tor, y) + .006, y, 0), (.004, .0085, .0085), np.array((.50, .42, .28)), taper=.7)
    if not female and not apron:
        x = front(tor, .40, .1); m.box('Torso', (x + .002, .395, -.105), (.004, .038, .036), main * .80); m.box('Torso', (x + .006, .428, -.105), (.004, .009, .039), main * .62)
    for sd in (-1, 1):  # suspender-like shoulder seams follow the yoke
        m.box('Torso', (0, interp(tor, .585)[0] + .585, sd * .70 * interp(tor, .585)[3]), (.075 * k, .006, .006), col * .6)
    if apron:
        m.patch('Torso', tor, .165, .455, .012, .62, apron); m.patch('Hips', hip, max(hip[0][0] + .02, -.30), .065, .014, .80, apron, rows=6)
    # --- belt with stitching
    if src.belt:
        bc, y0, y1 = src.belt; a, b = interp(mid, y0 + .01), interp(mid, y1 - .01)
        g = lambda r, o: (r[0], r[1], r[2] + o, r[3] + o)
        m.loft('Middle', [(y0, *g(a, .004)), (y0 + .008, *g(a, .011)), (y1 - .008, *g(b, .011)), (y1, *g(b, .004))], lambda y, z: bc * (.7 if y < y0 + .008 or y > y1 - .008 else 1), shade=lambda t, i: .95 + .06 * (i % 2))
        yb = (y0 + y1) / 2; bx = front(mid, yb) + .012; hy = (y1 - y0) / 2 + .004
        for q in (-1, 1): m.box('Middle', (bx, yb, q * .021), (.004, hy, .0035), (.62, .46, .14)); m.box('Middle', (bx, yb + q * hy, 0), (.004, .0035, .024), (.62, .46, .14))
        m.box('Middle', (bx + .002, yb, .006), (.003, .0025, .016), (.75, .60, .24))
        for q in (-.075, .075) if not apron else (): m.box('Middle', (front(mid, yb, q) + .010, yb, q), (.004, hy + .003, .008), bc * .55)
        if not apron:
            pz = -interp(hip, .02)[3] * .72; px = front(hip, .02, pz)
            m.box('Hips', (px + .016, -.005, pz), (.020, .034, .034), bc * .85); m.box('Hips', (px + .020, .018, pz), (.021, .014, .036), bc * .62); m.box('Hips', (px + .042, .010, pz), (.003, .006, .006), (.62, .46, .14))
    if apron:
        ax = front(tor, .27) + .016; ac = np.array(apron)
        m.box('Torso', (ax, .245, 0), (.004, .040, .062), ac * .88); m.box('Torso', (ax + .003, .284, 0), (.003, .004, .064), ac * .58)
        for q in (-1, 1): m.box('Torso', (ax + .003, .245, q * .060), (.003, .040, .0025), ac * .58)
    for i in range(7):                                         # hem stitching on the shoulders and chest seam
        zq = (i - 3) * .026; m.box('Torso', (front(tor, .525, zq) + .0012, .525, zq), (.0012, .0016, .0075), main * .55)
    # --- arms and hands
    for sd, S in ((-1, 'L'), (1, 'R')):
        z = sd * (src.arm - (.030 if female else .010)); r = .046 if female else .060
        fn = cloth('UpperArm' + S); zz = sd * src.arm
        up = [(.165, 0, z, r * .70, r * .70), (.20, 0, z, r * .90, r * .90), (.33, 0, z, r * .96, r * .96), (.46, 0, z, r * 1.08, r * 1.05), (.54, 0, z, r * 1.06, r * 1.02), (.580, 0, z - sd * .004, r * .78, r * .80), (.596, 0, z - sd * .01, r * .40, r * .45)]
        f1 = lambda y, _z, fn=fn: fn(y, zz); cloth_loft(m, 'UpperArm' + S, up, f1, zz, [(.215, .030, .0032)], fold, n=2.5, seg=10)
        fl = cloth('LowerArm' + S); up_to = jobkit.ROLLED.get(name, -1); f2 = lambda y, _z, fl=fl: skin if y < up_to else fl(max(y, .19) if up_to > 0 else y, zz)
        lo = [(-.095, 0, z, r * .60, r * .56), (-.02, 0, z, r * .66, r * .62), (.07, 0, z, r * .80, r * .76), (.16, 0, z, r * .92, r * .90), (.215, 0, z, r * .86, r * .86), (.235, 0, z, r * .55, r * .55)]
        cloth_loft(m, 'LowerArm' + S, lo, f2, zz, [(.165, .035, .0030)] if abs(f2(.165, 0) - skin).sum() > .02 else [], fold, n=2.5, seg=10)
        prev = None
        for y in np.arange(-.08, .20, .006):  # rolled cuff where cloth meets skin
            c = f2(y, 0); sk = c is skin or abs(c - skin).sum() < .02
            if prev is True and not sk:
                q = interp(lo, y); m.loft('LowerArm' + S, [(y - .008, q[0], q[1], q[2] + .003, q[3] + .003), (y, q[0], q[1], q[2] + .010, q[3] + .010), (y + .022, q[0], q[1], q[2] + .009, q[3] + .009), (y + .030, q[0], q[1], q[2], q[3])], c * .72, n=2.5, seg=10, cap=(True, False)); break
            prev = sk
        if name in jobkit.GLOVES: jobkit.glove(m, name, S, z); continue
        hc = cloth('Hand' + S)(-.13, zz); h = .82 if female else 1.0
        m.loft('Hand' + S, [(-.142, .004, z, .038 * h, .020 * h), (-.125, .003, z, .040 * h, .023 * h), (-.098, 0, z, .034 * h, .024 * h), (-.080, 0, z, .027 * h, .025 * h)], hc, n=3, seg=8)
        for i, L in enumerate((.040, .048, .045, .034)):
            fx = .004 + (1.5 - i) * .0195 * h; q = L * h * .52
            m.box('Hand' + S, (fx, -.138 - q / 2, z - sd * .003), (.0088 * h, q / 2 + .004, .0118 * h), hc * (.97 + .03 * (i % 2)))
            m.box('Hand' + S, (fx, -.138 - q - (L * h - q) / 2, z - sd * .0065), (.0078 * h, (L * h - q) / 2 + .002, .0102 * h), hc * (.92 + .03 * (i % 2)))
            m.box('Hand' + S, (fx, -.136, z + sd * .0115 * h), (.0062 * h, .0052, .0030), hc * 1.07)
            if abs(hc - skin).sum() < .05: m.box('Hand' + S, (fx, -.136 - L * h, z + sd * .0030), (.0050 * h, .0055, .0016), hc * np.array((1.12, 1.10, 1.12)))
        m.box('Hand' + S, (.046 * h, -.128, z - sd * .012), (.010 * h, .026 * h, .011 * h), hc, rz=.35)
    jobkit.outfit(m, name, lambda y, z=0: front(tor, y, z), lambda y, z=0: front(hip, y, z), src.arm, female)
    # --- legs and boots
    for sd, S in ((-1, 'L'), (1, 'R')):
        P = src.g['pos'][src.by['UpperLeg' + S].ravel()][:, 2]; zo = (P.min() + P.max()) / 2; z = zo * (.94 if female else 1); r = .070 if female else .077
        fu = cloth('UpperLeg' + S); f1 = lambda y, _z, fu=fu: fu(y, zo)
        ul = [(-.565, 0, z, r * .78, r * .72), (-.54, 0, z, r * .98, r * .88), (-.44, 0, z, r * 1.04, r * .92), (-.40, 0, z, r * .98, r * .88), (-.25, 0, z, r * 1.16, r * .98), (-.12, 0, z, r * 1.28, r * 1.02), (-.07, 0, z, r * 1.1, r * .9)]
        cloth_loft(m, 'UpperLeg' + S, ul, f1, zo, [(-.50, .036, .0038)], fold, n=2.6, seg=12)
        fl = cloth('LowerLeg' + S); f2 = lambda y, _z, fl=fl: fl(y, zo)
        ll = [(-.86, 0, z, r * .74, r * .66), (-.80, 0, z, r * .74, r * .66), (-.68, -.006, z, r * .94, r * .80), (-.58, 0, z, r * .86, r * .78), (-.53, 0, z, r * .7, r * .66)]
        cloth_loft(m, 'LowerLeg' + S, ll, f2, zo, [(-.700, .034, .0042)], fold, n=2.6, seg=12)
        if not skirt: m.box('UpperLeg' + S, (0, -.33, z + sd * r * .985), (.004, .20, .0025), fu(-.33, zo) * .66); m.box('LowerLeg' + S, (0, -.64, z + sd * r * .80), (.0035, .075, .0025), fl(-.64, zo) * .66)
        bc = src.color('Foot' + S, -.87, zo); w = .060 if female else .070
        m.loft('LowerLeg' + S, [(-.865, 0, z, r * .86, r * .78), (-.775, 0, z, r * .90, r * .82), (-.750, 0, z, r * 1.04, r * .95), (-.728, 0, z, r * .98, r * .9)], lambda y, _z: bc * (.7 if y > -.77 else .92), n=2.6, seg=10, cap=(False, True))
        # foot loft is built lying on its side: rings run heel to toe via explicit boxes + rounded toe
        m.loft('Foot' + S, [(-.924, .075, z, .172, w), (-.902, .075, z, .172, w)], bc * .38, n=3, seg=14)
        m.loft('Foot' + S, [(-.902, .070, z, .162, w * .94), (-.872, .062, z, .152, w * .92), (-.845, .030, z, .112, w * .84), (-.815, .0, z, .074, w * .78)], bc, n=2.8, seg=14, shade=lambda t, i: .85 + .18 * t)
        for i in range(4):
            for q in (-1, 1): m.box('Foot' + S, (.108 - i * .024, -.853 + i * .0125, z), (.0035, .0035, w * .46), (.62, .56, .44), rz=-.5, ry=q * .55)
            for q in (-1, 1): m.box('Foot' + S, (.108 - i * .024, -.852 + i * .0125, z + q * w * .40), (.0045, .0045, .0045), (.55, .42, .16))
        m.loft('Foot' + S, [(-.906, .073, z, .170, w * .985), (-.899, .073, z, .170, w * .985)], bc * .62 + .03, n=3, seg=20); m.box('Foot' + S, (-.062, -.917, z), (.040, .011, w * .78), bc * .25)
        m.box('LowerLeg' + S, (r * .10, -.738, z + sd * r * .94), (.014, .012, .004), (.55, .42, .16)); m.box('LowerLeg' + S, (r * .10, -.738, z + sd * r * .96), (.008, .006, .004), bc * .4)
        zt = sd * (src.arm - (.030 if female else .010))
        for q, t_, i_, c_ in sets if not corpse else ():
            m.alias = {'Hand' + S: f'Item{q}{S}'}
            if S == 'R' and t_: jobkit.right(m, t_, zt, 'R', c_)
            if S == 'L' and i_: jobkit.left(m, i_, zt, 'L', c_)
            m.alias = {}
    # --- head
    newhat = bool(hat_kind) and hat_kind != 'keep'
    src_hat = [(lo, hi) for lo, hi in src.hat if hi[1] < .80] if newhat else src.hat
    hoods = hat_kind == 'cowl' or any(lo[1] < .66 and hi[1] > .95 for lo, hi in src_hat); mask = any(hi[1] < .80 for lo, hi in src_hat)
    band = (bool(src_hat) or newhat) and not hoods
    w = .95 if female else 1.0
    hd = [(.648, .014, 0, .058 * w, .046 * w), (.664, .010, 0, .096 * w, .078 * w), (.700, .006, 0, .116, .102 * w), (.755, .002, 0, .123, .116 * w), (.820, 0, 0, .124, .121 * w), (.868, 0, 0, .117, .115 * w), (.893, 0, 0, .092, .092 * w), (.905, 0, 0, .05, .05)]
    blush = skin * np.array((1.0, .86, .84)); m.loft('Head', hd, skin, n=2.7, seg=16, shade=lambda t, i: .86 + .15 * min(1, t * 2.2))
    def face(y, z): q = interp(hd, y); return q[0] + q[2] * (1 - min(1, abs(z) / q[3]) ** 2.7) ** (1 / 2.7)
    if not (hoods and name == 'beekeeper'):
        iris = np.array(rnd.choice([(.10, .22, .42), (.10, .26, .10), (.16, .07, .025), (.07, .035, .015)])); ew, eh = (.0215, .0165) if female else (.020, .0135)
        for sd in (-1, 1):
            z = sd * .049; y = .800; x = face(y, z); t = -sd * .20
            m.box('Head', (x - .001, y, z), (.004, eh, ew), (.86, .86, .83), ry=t)
            m.box('Head', (x + .0025, y - .001, z - sd * .002), (.003, eh * .88, ew * .50), iris, ry=t)
            m.box('Head', (x + .0045, y - .001, z - sd * .002), (.002, eh * .5, ew * .25), (.01, .01, .01), ry=t)
            m.box('Head', (x + .0062, y + eh * .42, z + .004), (.001, .0028, .0028), (1, 1, 1), ry=t)
            m.box('Head', (x + .001, y + eh + .002, z + sd * (.002 if female else 0)), (.0065, .0042 if female else .0028, ew * (1.18 if female else 1.06)), hair * .35 if female else skin * .55, ry=t)
            m.box('Head', (face(.838, z) + .001, .838 if female else .834, z + sd * .002), (.004, .0038 if female else .0062, ew * 1.2), hair * .8, ry=t)
            if not mask: m.box('Head', (face(.752, sd * .066) - .002, .752, sd * .066), (.0025, .009, .015), blush, ry=-sd * .42)
            if not hoods:
                m.box('Head', (-.006, .785, sd * .121 * w), (.017, .026, .010), skin * .94); m.box('Head', (-.002, .785, sd * (.121 * w + .0095)), (.008, .015, .0015), skin * .68)
                if female and not band: m.box('Head', (-.004, .752, sd * (.121 * w + .004)), (.005, .007, .004), (.75, .52, .14))
            m.box('Head', (x + .0015, y - eh - .0015, z), (.0045, .0026, ew * .98), skin * .84, ry=t)
            m.box('Head', (x + .0005, y + eh + .0065, z), (.0055, .0035, ew * 1.04), skin * .90, ry=t)
            if not female and var == 1: m.box('Head', (face(.805, sd * .083) - .001, .803, sd * .083), (.002, .0012, .008), skin * .70, ry=-sd * .55)
        if not female and var == 1:
            for q in (.848, .858): m.box('Head', (face(q, 0) + .0005, q, 0), (.0012, .0013, .040), skin * .80)
        nx = face(.765, 0)
        for sd in (-1, 1): m.box('Head', (nx + .010, .7475, sd * .0062), (.0045, .0018, .0034), skin * .30); m.box('Head', (nx + .004, .752, sd * .0125), (.008, .0075, .0045), skin * .93)
        m.box('Head', (nx + .006, .768, 0), (.013, .020 if female else .025, .010 if female else .0135), skin * .97, taper=.62, rz=-.18)
        if not mask:
            x = face(.712, 0); lip = skin * np.array((.82, .42, .42)) if female else skin * np.array((.72, .50, .48))
            m.box('Head', (x + .001, .7150, 0), (.004, .0042, .021 if female else .023), lip); m.box('Head', (x + .001, .7065, 0), (.0045, .0042, .017 if female else .019), lip * 1.18)
            m.box('Head', (x + .0015, .7108, 0), (.004, .0011, .022), skin * .25)
    beard = not female and not mask and not hoods and (var == 1 or rnd.random() < .35)
    def shell(yb, off, ytop, arc=None):
        """Hair hugging the skull; yb(angle) is the lower hairline, 0 rad = face."""
        seg = 12 if corpse else 24; rows = 4 if corpse else 6; grid = []
        for i in range(rows + 1):
            row = []
            for q in range(seg):
                a = 2 * math.pi * (q + .5) / seg; d = abs((a + math.pi) % (2 * math.pi) - math.pi); y = yb(d) + (ytop - yb(d)) * (i / rows) ** .8
                h_ = interp(hd, min(y, .868)); o = off; top = max(0, (y - .868) / (ytop - .868)); f = math.sqrt(max(0, 1 - top ** 2 * .93))
                ca, sa = math.cos(a), math.sin(a); r = (abs(ca) ** 2.7 + abs(sa) ** 2.7) ** (-1 / 2.7)
                taper = 1 if y > .70 else max(.75, 1 - (.70 - y) * .6); hx, hz = (h_[2], h_[3]) if y > .70 else (.116 * taper, .108 * taper)
                o += .0042 * ((q % 3) - 1) * (1 - top)
                row.append(((h_[0] if y > .7 else 0) + (hx + o) * r * ca * f, y, (hz + o) * r * sa * f))
            grid.append(row)
        use = [q for q in range(seg) if arc is None or abs((2 * math.pi * (q + 1) / seg + math.pi) % (2 * math.pi) - math.pi) < arc]
        ids = {}
        def gv(i, q, st):
            if (i, q, st) not in ids: ids[i, q, st] = m.v(grid[i][q], hair * (.80 + .30 * i / rows) * (.84, 1.0, 1.18)[st] * (1 + .08 * speck(q * .13, i * .31, 0)), 'Head')
            return ids[i, q, st]
        for i in range(rows):
            for q in use:
                q2 = (q + 1) % seg; st = q % 3; a, b, d, e = gv(i, q, st), gv(i, q2, st), gv(i + 1, q2, st), gv(i + 1, q, st); m.t += [(a, d, b), (a, e, d)]
        if arc is None:
            o = m.v((0, ytop + .001, 0), hair * 1.1, 'Head')
            for q in range(seg): m.t.append((o, gv(rows, (q + 1) % seg, 0), gv(rows, q, 0)))
        return grid
    if newhat: jobkit.hat(m, hat_kind, hat_col)
    off = .008 if band else .016; ytop = .915 if band else .930
    if not hoods:
        if female:
            style = ('long', 'bun', 'braids', 'ponytail')[(zlib.crc32(name.encode()) // 7 + var * 2) % 4]
            back = {'long': .520, 'bun': .70, 'braids': .70, 'ponytail': .69}[style]
            shell(lambda d: .862 if d < .75 else (.862 + (.765 - .862) * (d - .75) / .6 if d < 1.35 else max(back, .765 - (d - 1.35) * (.765 - back) / .5)), off, ytop)
            if not band: [m.box('Head', (face(.855, z) + .010, .858, z), (.009, .016, .019), hair * (1.0 + .1 * (i % 2)), rz=-.25, ry=-z * 3) for i, z in enumerate((-.070, -.036, .0, .034, .068))]
            if style == 'bun': m.blob('Head', (-.150, .80 if band else .875, 0), (.048, .046, .052), hair * 1.1, seg=10); m.loft('Head', [(.785 if band else .86, -.128, 0, .030, .034), (.80 if band else .875, -.128, 0, .032, .036)], (.45, .06, .06), n=2, seg=8)
            if style == 'braids':
                for sd in (-1, 1):
                    for i in range(5): m.blob('Head', (-.020 + i * .004, .715 - i * .040, sd * (.118 + (.004 if i % 2 else -.002))), (.023 - i * .002, .026, .021 - i * .002), hair * (1.12 if i % 2 else .92), seg=6, rows=3)
                    m.box('Head', (-.003, .528, sd * .118), (.014, .008, .014), (.45, .06, .06))
            if style == 'ponytail':
                yy = .80; m.box('Head', (-.140, yy, 0), (.014, .020, .022), (.10, .16, .40))
                for i in range(5): m.blob('Head', (-.160 - .012 * math.sin(i * .9), yy - .012 - i * .046, 0), (.032 - i * .003, .036, .036 - i * .004), hair * (1.08 if i % 2 else .94), seg=7, rows=3)
        else:
            bald = var == 1 and rnd.random() < .18 and not band
            if not bald:
                shell(lambda d: .870 if d < .8 else (.870 - (d - .8) * .18 if d < 1.3 else max(.715, .78 - (d - 1.3) * .13)), off, ytop)
                if not band: [m.box('Head', (face(.868, z) + .008, .876 + .004 * (i % 2), z), (.012, .015, .020), hair * (.95 + .12 * (i % 2)), rz=.25, ry=-z * 3) for i, z in enumerate((-.072, -.036, .0, .036, .072))]
    if beard:
        for a0 in (0,):
            seg = 14; R = []
            for y, o in ((.632, -.012), (.650, .010), (.680, .013), (.703, .010), (.735, .004), (.775, .002)):
                q = interp(hd, max(y, .660)); R.append([(q[0] + (q[2] + o) * (abs(math.cos(a)) ** 2.7 + abs(math.sin(a)) ** 2.7) ** (-1 / 2.7) * math.cos(a), y, (q[3] + o) * (abs(math.cos(a)) ** 2.7 + abs(math.sin(a)) ** 2.7) ** (-1 / 2.7) * math.sin(a)) for a in np.linspace(-1.75, 1.75, seg + 1)])
            for i in range(5):
                for q in range(seg):
                    a = abs(-1.75 + 3.5 * (q + .5) / seg)
                    if i >= 3 and a < 1.05 or i == 2 and a < .22: continue
                    c = hair * (1.05 if q % 2 else .85); v = [m.v(p, c, 'Head') for p in (R[i][q], R[i][q + 1], R[i + 1][q + 1], R[i + 1][q])]; m.t += [(v[0], v[2], v[1]), (v[0], v[3], v[2])]
        for sd in (-1, 1): m.box('Head', (face(.725, .02) + .005, .7265, sd * .020), (.007, .0065, .020), hair * .95, ry=-sd * .25)
    if mask:
        mc = max((src.g['col'][c].max(0) for b, c in src.acc if b == 'Head' and src.g['pos'][c][:, 1].max() < .80), key=lambda c: c.sum())
        m.loft('Head', [(.640, .012, 0, .085 * w, .075 * w), (.665, .010, 0, .108, .092 * w), (.700, .010, 0, .126, .112 * w), (.745, .008, 0, .134, .126 * w), (.762, .006, 0, .130, .123 * w)], mc, n=2.7, seg=16, cap=(True, False), shade=lambda t, i: .84 + .16 * t + (.04 if i % 2 else -.03))
        m.blob('Head', (-.138, .735, 0), (.020, .020, .026), mc * .8, seg=6, rows=3)
    # --- original job accessories, fitted to the new silhouette
    g = src.g
    for b, c in src.acc:
        if b == 'Head' and newhat or b.startswith('LowerArm') and name in jobkit.GLOVES: continue
        p = g['pos'][c].copy()
        if female and b in ('Middle', 'Hips', 'Torso'):
            prof = sorted({r[0]: r for r in hip + [q for q in mid + tor if q[0] > .07]}.values())
            for q in p:
                _, _, hx, hz = interp(prof, q[1]); q[2] *= hz / H
                q[0] += (hx - .130) * (1 if q[0] > 0 else -1)
        if b.startswith('LowerArm'):
            cz = (1 if b[-1] == 'R' else -1) * src.arm; f = .80 if female else 1.0; p[:, 2] = (p[:, 2] - cz) * f + cz - np.sign(cz) * (.030 if female else .010); p[:, 0] *= f
        mp = {v: i for i, v in enumerate(c)}; s_ = set(c.tolist())
        m.raw(p, g['col'][c], g['joint'][c, 0], [[mp[v] for v in t] for t in g['idx'] if t[0] in s_])
    for i, (p, j) in enumerate(zip(m.p, m.j)):
        b = m.b[j]; k = 1.0
        if b == 'Torso': k -= .30 * max(0, min(1, (abs(p[2]) / H - .82) / .18)) * (1 if p[1] < .52 else 0) + .25 * max(0, min(1, (p[1] - .60) / .06))
        elif b.startswith('UpperArm'): k -= .24 * max(0, min(1, (src.arm - abs(p[2])) / .05)) * (1 if p[1] < .53 else 0)
        elif b.startswith('UpperLeg'): k -= .28 * max(0, min(1, (.10 - abs(p[2])) / .06)) + .18 * max(0, min(1, (p[1] + .16) / .09))
        elif b == 'Head' and p[1] < .69: k -= .30 * min(1, (.69 - p[1]) / .05)
        m.c[i] = np.clip(np.asarray(m.c[i]) * k, 0, 1)
    return m

def write(path, m, tmpl, items=True):
    seen, new, P, C, J_ = {}, [], [], [], []                     # equal corners are shared; half-millimetre and 8-bit steps pack well
    for q, c, b in zip(m.p, m.c, m.j):
        k = (*(round(float(x) * 2048) for x in q), *(round(float(x) * 255) for x in c), b)
        if k not in seen: seen[k] = len(P); P.append([x / 2048 for x in k[:3]]); C.append([x / 255 for x in k[3:6]]); J_.append(b)
        new.append(seen[k])
    t = [tuple(new[i] for i in f) for f in m.t]; m.p, m.c, m.j, m.t = P, C, J_, [f for f in t if len(set(f)) == 3]
    j = json.loads(json.dumps(tmpl['json'])); p = j['meshes'][0]['primitives'][0]; n = len(m.p)
    assert n < 65535
    ids = {q['name']: i for i, q in enumerate(j['nodes'])}; joints = j['skins'][0]['joints']
    extra = [joints.index(ids['Hand' + q[-1]]) for q in ITEMS]
    for q in ITEMS if items else ():
        j['nodes'][ids['Hand' + q[-1]]].setdefault('children', []).append(len(j['nodes'])); joints.append(len(j['nodes'])); j['nodes'].append({'name': q})
    ibm = j['accessors'][j['skins'][0]['inverseBindMatrices']]; bv = j['bufferViews'][ibm['bufferView']]
    ibmb = tmpl['bin'][bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']]
    pos = np.array(m.p, np.float32); joint = np.zeros((n, 4), np.uint8); joint[:, 0] = m.j; wt = np.zeros((n, 4), np.float32); wt[:, 0] = 1
    parts = [(pos.tobytes(), 5126, 'VEC3', n), (np.c_[np.array(m.c) * 65535, np.full(n, 65535)].astype(np.uint16).tobytes(), 5123, 'VEC4', n), (joint.tobytes(), 5121, 'VEC4', n), (wt.tobytes(), 5126, 'VEC4', n),
             (np.array(m.t, np.uint16).tobytes(), 5123, 'SCALAR', len(m.t) * 3), (ibmb + b''.join(ibmb[64 * e:64 * e + 64] for e in (extra if items else ())), 5126, 'MAT4', ibm['count'] + (len(ITEMS) if items else 0))]
    buf = b''; j['bufferViews'] = []; j['accessors'] = []
    for i, (b, ct, ty, cnt) in enumerate(parts):
        j['bufferViews'].append({'buffer': 0, 'byteLength': len(b), 'byteOffset': len(buf)}); a = {'bufferView': i, 'componentType': ct, 'count': cnt, 'type': ty}
        if i == 0: a['min'] = pos.min(0).tolist(); a['max'] = pos.max(0).tolist()
        j['accessors'].append(a); buf += b + b'\0' * (-len(b) % 4)
    p['attributes'] = {'POSITION': 0, 'COLOR_0': 1, 'JOINTS_0': 2, 'WEIGHTS_0': 3}; p['indices'] = 4; j['skins'][0]['inverseBindMatrices'] = 5; j['buffers'] = [{'byteLength': len(buf)}]
    js = json.dumps(j, separators=(',', ':')).encode(); js += b' ' * (-len(js) % 4)
    open(path, 'wb').write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(buf)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(buf), 0x004E4942) + buf)

def make(a):
    out, n = a
    src = Source(J + jobkit.NEW.get(n, n) + '.glb'); tmpl = glb.read(J + 'harry.glb'); tot = []
    for f, v, tag in ((0, 0, 'm1'), (0, 1, 'm2'), (1, 0, 'f1'), (1, 1, 'f2')):
        m = build(src, n, bool(f), v); write(f'{out}/{n}_{tag}.glb', m, tmpl, n != 'networkplayer'); tot.append(len(m.p))
        d = build(src, n, bool(f), v, True); write(f'{out}/{n}_{tag}_dead.glb', d, tmpl, False); tot.append(len(d.p))          # the game's ragdoll has exactly the 16 bones of the body
    return tot

if __name__ == '__main__':
    import concurrent.futures as cf
    out = sys.argv[1]; names = sys.argv[2:] or sorted(os.path.basename(p)[:-4] for p in G.glob(J + '*.glb')) + [*jobkit.NEW]; os.makedirs(out, exist_ok=True)
    for n in names: assert n in jobkit.KIT or n in ('harry', 'networkplayer'), n
    with cf.ProcessPoolExecutor(8) as ex: tot = [x for t in ex.map(make, [(out, n) for n in names]) for x in t]
    print(len(tot), 'models, verts', min(tot), max(tot), 'bytes', sum(os.path.getsize(p) for p in G.glob(out + '/*.glb')))
