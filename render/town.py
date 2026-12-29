"""Replacement models of the town, built in Blender from parts in real size.
blender -b -P town.py -- <out folder> [names]     writes <type>.full|low.mesh, the format HempLook.cs reads (gzip of "AMSH"), and crate.ply for the server
One unit is one block (1 m), y up, the block's middle is 0. The frame is that of the game's own mesh file: the game adds meshRotationEuler and the block's turn itself.
The front of a triangle is where cross(b - a, c - a) points."""
import sys, os, math, struct, gzip
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
SHEET = 2048
# the same places as in town_tex.py; Blender's Python has no PIL, so the table is read from the text
exec(next(b for b in open(f'{HERE}/town_tex.py', encoding='utf-8').read().split('\n\n') if 'REGION = ' in b).split('REGION = ')[1].join(('REGION = ', '')))
METRE = {'wood': 900, 'dark': 900, 'bark': 900, 'end': 380, 'brick': 683, 'stone': 640, 'linen': 460, 'clay': 1100, 'wool': 420, 'iron': 700, 'bronze': 512, 'steel': 700, 'leather': 900, 'rope': 1500, 'pitch': 1500, 'red': 700, 'soot': 500, 'coal': 760, 'ember': 760, 'hot': 500, 'flame': 1500, 'feather': 2500}
BACKS = {}
DAYLIGHT = np.array((.80, .88, .96))                       # a weaker form of hempreal.DAYLIGHT: these colours already allow for most of the game's yellow sun


def rot(x=0, y=0, z=0): return np.array(Matrix.Rotation(y, 3, 'Y') @ Matrix.Rotation(x, 3, 'X') @ Matrix.Rotation(z, 3, 'Z'))
def aim(d):
    """Turns +y towards d."""
    return np.array(Vector((0, 1, 0)).rotation_difference(Vector(d)).to_matrix())


class Model:
    def __init__(s, fine, seed=1): s.fine, s.r, s.out, s.R, s.T, s.cut = fine, np.random.RandomState(seed), [], np.eye(3), np.zeros(3), []
    def put(s, q, n, t, c):
        """One triangle, cut off where a half space of `cut` (normal, distance) ends."""
        poly = [np.r_[a, b, d] for a, b, d in zip(q, n, t)]
        for k, d in s.cut:
            h = [v[:3] @ k - d for v in poly]; new = []
            for i in range(len(poly)):
                j = (i + 1) % len(poly)
                if h[i] >= -1e-9: new.append(poly[i])
                if (h[i] > 1e-9 and h[j] < -1e-9) or (h[i] < -1e-9 and h[j] > 1e-9): new.append(poly[i] + (poly[j] - poly[i]) * (h[i] / (h[i] - h[j])))
            poly = new
            if len(poly) < 3: return
        for i in range(1, len(poly) - 1):
            v = np.array([poly[0], poly[i], poly[i + 1]])
            if np.linalg.norm(np.cross(v[1, :3] - v[0, :3], v[2, :3] - v[0, :3])) > 1e-7: s.out.append((v[:, :3], v[:, 3:6] / np.linalg.norm(v[:, 3:6], axis=1)[:, None], v[:, 6:], c))
    def pick(s, low, full): return full if s.fine else low

    def part(s, P, faces, mat, col=1.0, uv=None, crease=40, along=None, wear=None, scale=1.0, both=False, spot=None):
        """Points, polygons, a region of the sheet. Without `uv` each polygon is laid flat along its main axis; `along` is the local axis the grain follows."""
        P = np.asarray(P, float); reg = mat if mat in REGION else mat + str(s.r.randint(sum(k[:-1] == mat for k in REGION))); x0, y0, w, h = REGION[reg]; px = METRE[mat.rstrip('0123456789')] * scale; pad = 5
        N = [];
        for f in faces:
            q = P[f]; n = np.zeros(3)
            for i in range(len(f)): n += np.cross(q[i], q[(i + 1) % len(f)])
            N.append(n / 2)
        N = np.array(N); A = np.linalg.norm(N, axis=1); U = N / (A[:, None] + 1e-15); at = {}
        for k, f in enumerate(faces):
            for v in f: at.setdefault(tuple(P[v].round(5)), []).append(k)
        size = np.ptp(P, 0); along = int(size.argmax()) if along is None else along; lim = math.cos(math.radians(crease)); off = {}
        for k, f in enumerate(faces):
            if A[k] < 1e-10: continue
            if uv is None:
                a = int(np.abs(U[k]).argmax()); o = [i for i in range(3) if i != a]; o = o if o[0] == along else (o[::-1] if o[1] == along else o); key = (a, U[k][a] > 0)
                if mat in ('brick', 'stone', 'end') : o = [2 if a == 0 else 0, 1 if a != 1 else 2]
                ext = size[o] * px; fit = min(1, (w - 2 * pad) / max(ext[0], 1e-6), (h - 2 * pad) / max(ext[1], 1e-6))
                if key not in off: off[key] = (s.r.uniform(0, max(0, w - 2 * pad - ext[0] * fit)), s.r.uniform(0, max(0, h - 2 * pad - ext[1] * fit))) if spot is None else spot
                lo = P.min(0)[o]; q = (P[f][:, o] - lo) * px * fit + off[key]; sg = np.sign(U[k][a]) * (1 if a != 2 else -1); q[:, 0] = q[:, 0] if sg < 0 or mat not in ('brick',) else ext[0] * fit + 2 * off[key][0] - q[:, 0]
                q = np.clip(q, 0, (w - 2 * pad, h - 2 * pad)) + pad; t = np.c_[(x0 + q[:, 0]) / SHEET, 1 - (y0 + h - q[:, 1]) / SHEET]
            else: q = np.asarray(uv, float)[f]; t = np.c_[(x0 + pad + q[:, 0] * (w - 2 * pad)) / SHEET, 1 - (y0 + pad + q[:, 1] * (h - 2 * pad)) / SHEET]
            nn = []
            for v in f:
                m = np.zeros(3)
                for j in at[tuple(P[v].round(5))]:
                    if U[j] @ U[k] > lim: m += N[j]
                nn.append(m / (np.linalg.norm(m) + 1e-15))
            c = np.broadcast_to(np.asarray(col, float), 3) if np.ndim(col) < 2 else np.asarray(col)[k]; c = c * (wear[k] if wear is not None else 1); q = P[f] @ s.R.T + s.T; nn = np.array(nn) @ s.R.T
            for i in range(1, len(f) - 1):
                s.put(q[[0, i, i + 1]], nn[[0, i, i + 1]], t[[0, i, i + 1]], c)
                if both: s.put(q[[0, i + 1, i]], -nn[[0, i + 1, i]], t[[0, i + 1, i]], c)

    def at(s, T=(0, 0, 0), R=None):
        class C:
            def __enter__(c): c.k = s.R, s.T; s.T = s.T + s.R @ np.array(T, float); s.R = s.R @ (np.eye(3) if R is None else R)
            def __exit__(c, *a): s.R, s.T = c.k
        return C()

    def box(s, c, size, mat, col=1.0, b=.006, R=None, skip='', taper=None, along=None, scale=1.0, vary=.14, wear=1.22, spot=None):
        """Board or block with worn, bevelled edges. `skip` leaves out hidden sides: any of +x -x +y -y +z -z. `taper` = (axis, share of x, share of z) at its positive end."""
        h = np.array(size, float) / 2; col = np.asarray(col, float) * (1 + s.r.uniform(-vary, vary)); skips = {(('x', 'y', 'z').index(skip[i + 1]), 1 if skip[i] == '+' else -1) for i in range(0, len(skip), 2)}; bm = bmesh.new()
        if b and s.fine >= 0 and (s.fine or min(size) > .05):
            bmesh.ops.create_cube(bm, size=1); [setattr(v, 'co', Vector(np.array(v.co) * h * 2)) for v in bm.verts]; bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(b, min(h) * .6), segments=1, affect='EDGES', profile=.5, clamp_overlap=True)
        else: bmesh.ops.create_cube(bm, size=1); [setattr(v, 'co', Vector(np.array(v.co) * h * 2)) for v in bm.verts]
        bm.normal_update(); drop = []
        for f in bm.faces:
            n = f.normal
            for a, sg in skips:
                if n[a] * sg > (.999 if s.fine else .9) or (n[a] * sg > .5): drop.append(f); break
        bmesh.ops.delete(bm, geom=drop, context='FACES'); bm.verts.index_update(); bm.verts.ensure_lookup_table(); P = np.array([v.co for v in bm.verts]); F = [[v.index for v in f.verts] for f in bm.faces]; flat = np.array([max(abs(x) for x in f.normal) > .99 for f in bm.faces]); bm.free()
        if taper: a, kx, kz = taper; t = (P[:, a] / h[a] + 1) / 2; o = [i for i in range(3) if i != a]; P[:, o[0]] *= 1 + (kx - 1) * t; P[:, o[1]] *= 1 + (kz - 1) * t
        with s.at(c, R): s.part(P, F, mat, col, along=along, wear=np.where(flat, 1.0, wear), scale=scale, crease=50, spot=spot)

    def beam(s, p, q, w, d, mat, up=(0, 1, 0), **k):
        """Box from p to q, `w` wide across `up`, `d` thick along `up`."""
        a, e = np.array(p, float), np.array(q, float); y = e - a; L = np.linalg.norm(y); y /= L; x = np.cross(y, up); x /= np.linalg.norm(x); z = np.cross(x, y); s.box((a + e) / 2, (w, L, d), mat, R=np.stack([x, y, z], 1), along=1, **k)

    def lathe(s, prof, mat, n=None, col=1.0, base=(0, 0, 0), R=None, crease=40, uv=True, tiles=1.0, wob=0.0, cap=None, fold=0):
        """Turned body; profile = (radius, height) from bottom to top. `cap`: region for the flat ends."""
        n = n or s.pick(8, 14); prof = np.asarray(prof, float); a = np.linspace(0, 2 * math.pi, n + 1); k = 1 + wob * (s.r.rand(n + 1) - .5); k[-1] = k[0]; P = np.array([[(r * m * math.cos(t), y, r * m * math.sin(t)) for t, m in zip(a, k)] for r, y in prof]).reshape(-1, 3); m = n + 1
        L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))]; L /= L[-1]; UV = np.array([[(j / n * tiles if not fold else 1 - abs(j * fold / n % 2 - 1), 1 - l) for j in range(m)] for l in L]).reshape(-1, 2); F = [[i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1] for i in range(len(prof) - 1) for j in range(n)]
        F = [[v for q, v in enumerate(f) if not any(np.allclose(P[v], P[u]) for u in f[:q])] for f in F]
        with s.at(base, R):
            s.part(P, [f for f in F if len(f) > 2], mat, col, uv=UV, crease=crease)
            if cap:
                for i, up in ((0, -1), (len(prof) - 1, 1)):
                    r, y = prof[i]
                    if r < 1e-4: continue
                    ring = np.arange(n); p = P[i * m:i * m + n]; s.part(p, [list(ring[::-1] if up > 0 else ring)], cap, col, uv=np.c_[.5 + p[:, 0] / r * .48 * min(1, r / .3 + .35), .5 + p[:, 2] / r * .48 * min(1, r / .3 + .35)])

    def rod(s, a, b, r0, r1, mat, n=None, cap=None, **k): a, b = np.array(a, float), np.array(b, float); L = np.linalg.norm(b - a); s.lathe([(r0, 0), (r1, L)], mat, n or s.pick(5, 8), base=a, R=aim((b - a) / L), cap=cap, **k)

    def tube(s, path, r, mat, n=None, col=1.0, uvl=None):
        path = np.asarray(path, float); n = n or s.pick(4, 6); d = np.gradient(path, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]; u = np.cross(d, (.31, .17, .93)); u /= np.linalg.norm(u, axis=1)[:, None]; v = np.cross(d, u); a = np.linspace(0, 2 * math.pi, n + 1); r = np.broadcast_to(r, len(path)); m = n + 1
        P = (path[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * u[:, None] + np.sin(a)[None, :, None] * v[:, None])).reshape(-1, 3); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]; L = L / L[-1] * min(1, L[-1] * METRE[mat] / REGION[mat][2]); UV = np.array([[(l, j / n) for j in range(m)] for l in L]).reshape(-1, 2)
        s.part(P, [[i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j] for i in range(len(path) - 1) for j in range(n)], mat, col, uv=UV, crease=80)

    def sheet(s, G, mat, col=1.0, uv=None, both=False, crease=80):
        """Lattice of points rows x cols x 3; the front is where cross(along the rows, along the columns) points."""
        G = np.asarray(G, float); a, b = G.shape[:2]; UV = np.stack(np.meshgrid(np.linspace(0, 1, a), np.linspace(0, 1, b), indexing='ij'), -1) if uv is None else uv; s.part(G.reshape(-1, 3), [[i * b + j, (i + 1) * b + j, (i + 1) * b + j + 1, i * b + j + 1] for i in range(a - 1) for j in range(b - 1)], mat, col, uv=UV.reshape(-1, 2), both=both, crease=crease)

    def rivet(s, p, d, r, mat, col=1.1): s.lathe([(r, 0), (r * .8, r * .5), (0, r * .75)], mat, s.pick(4, 6), col, base=p, R=aim(d), crease=80)

    def finish(s, ground=True, reach=.34, dark=.60, beside=()):
        """Joins equal corners and darkens what lies in corners and under edges. `beside`: where equal blocks usually stand, so that shade runs on across the border."""
        T = np.array([o[0] for o in s.out]); N = np.array([o[1] for o in s.out]); UV = np.array([o[2] for o in s.out]); C = np.repeat(np.array([o[3] for o in s.out])[:, None], 3, 1); f = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); f /= np.linalg.norm(f, axis=1)[:, None] + 1e-15; bad = (N.sum(1) * f).sum(1) <= 0; N[bad] = f[bad][:, None]; assert bad.mean() < .02, bad.sum()      # bent quads: the triangle's own direction
        V = T.reshape(-1, 3); near = np.concatenate([V + np.array(o) for o in ((0, 0, 0), *beside)]); tree = BVHTree.FromPolygons(near.tolist(), np.arange(len(near)).reshape(-1, 3).tolist(), epsilon=0)
        g = np.arange(s.pick(24, 40)); z = 1 - (g + .5) / len(g); ph = g * 2.39996; D = np.stack([np.sqrt(1 - z * z) * np.cos(ph), z, np.sqrt(1 - z * z) * np.sin(ph)], 1); done = {}; mid = np.repeat(T.mean(1), 3, 0); nn = N.reshape(-1, 3); ao = np.ones(len(V))
        for i, (p, n) in enumerate(zip(V, nn)):
            key = (*p.round(4), *n.round(1))
            if key not in done:
                q = p + (mid[i] - p) * .04 + n * .004; R = aim(n) if n[1] > -.999 else np.diag((1., -1., -1.)); hit = 0.0
                for d in D @ R.T:
                    e = tree.ray_cast(Vector(q), Vector(d), reach)[3]; e = reach if e is None else e
                    if ground and d[1] < -.05: e = min(e, max(0, (q[1] + .5) / -d[1]))
                    hit += (1 - e / reach) ** .8
                done[key] = 1 - dark * min(1, hit / len(D) * 1.25)
            ao[i] = done[key]
        size = np.repeat(np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) ** .5, 3); ao = 1 - (1 - ao) * np.minimum(1, .16 / (size + 1e-9))      # a big face has corners only: their shade would cover all of it
        x0, y0, w, h = REGION['flame']; uvs = UV.reshape(-1, 2); ao[(uvs[:, 0] * SHEET > x0) & ((1 - uvs[:, 1]) * SHEET > y0)] = 1      # fire has no shade
        full = np.c_[V.round(5), nn.round(3), UV.reshape(-1, 2).round(5), (C.reshape(-1, 3) * ao[:, None]).round(3)]; u, back = np.unique(full, axis=0, return_inverse=True); return u[:, :3], u[:, 3:6], u[:, 6:8], u[:, 8:], back.reshape(-1, 3)


# ---------------------------------------------------------------- the models
def crate(m):
    """Pine crate: boards behind a frame of battens, forged corners, rope handles. It fills the block: the game leaves out the faces of the ground below it."""
    O, W, D = .5, .150, .030
    for a in range(3):                                           # the six walls of boards
        for sg in (-1, 1):
            n = 4; w = .174; o = [i for i in range(3) if i != a]; run = 1 if a != 1 else 0; other = [i for i in o if i != run][0]
            for k in range(n):
                c = np.zeros(3); c[a] = sg * (O - D - .012); c[other] = (k - 1.5) * w; size = np.zeros(3); size[a] = .024; size[other] = w - .008; size[run] = 2 * O - .06; m.box(c, size, 'wood', b=.005 if m.fine else 0, skip=('-' if sg > 0 else '+') + 'xyz'[a] + ''.join(q + 'xyz'[run] for q in '+-') + ('' if m.fine else '+' + 'xyz'[other] + '-' + 'xyz'[other]), vary=.2)
            if m.fine or a != 1: c = np.zeros(3); c[a] = sg * (O - D - .030); size = np.full(3, 2 * O - .1); size[a] = .002; m.box(c, size, 'soot', b=0, skip=('-' if sg > 0 else '+') + 'xyz'[a] + ''.join(q + 'xyz'[i] for i in o for q in '+-'))
    for sy in (-1, 1):                                           # frame
        for sg in (-1, 1): m.box((0, sy * (O - W / 2), sg * (O - W / 2)), (2 * O - W * 1.98, W, W), 'wood', .86, b=.009); m.box((sg * (O - W / 2), sy * (O - W / 2), 0), (W, W, 2 * O - W * 1.98), 'wood', .86, b=.009)
    for sx in (-1, 1):
        for sz in (-1, 1): m.box((sx * (O - W / 2), 0, sz * (O - W / 2)), (W, 2 * O, W), 'wood', .80, b=.011)
    if m.fine:
        for sx in (-1, 1):                                       # straps and nails
            for sz in (-1, 1):
                for y in (-.405, .405):
                    m.box((sx * (O - .055), y, sz * (O - .0015)), (.105, .035, .005), 'iron', b=0, skip='-z' if sz > 0 else '+z', vary=.05); m.box((sx * (O - .0015), y, sz * (O - .055)), (.005, .035, .105), 'iron', b=0, skip='-x' if sx > 0 else '+x', vary=.05)
        for sg in (-1, 1): t = np.linspace(0, 1, 8); m.tube(np.c_[sg * (O - .036 + .026 * np.sin(math.pi * t) ** .5), .15 - .11 * np.sin(math.pi * t), -.15 + .30 * t], .014, 'rope', 5)


def bed(m):
    """Oak bed for one: turned posts, a boarded head, straw mattress in linen, a woven blanket that sags over the edge."""
    for x, top in ((-.462, .47), (1.462, .10)):
        for z in (-.455, .455):
            r = .036; m.lathe([(r * .8, -.5), (r, -.47), (r, top - .13), (r * .72, top - .11), (r * 1.15, top - .085), (r * .8, top - .06), (r * 1.1, top - .035), (r * .85, top - .008), (0, top)] if m.fine else [(r, -.5), (r, top - .1), (r * 1.1, top - .04), (0, top)], 'dark0', m.pick(6, 8), base=(x, 0, z), cap=None)
    for z in (-.462, .462): m.box((.5, -.27, z), (1.90, .15, .036), 'dark', b=.008)
    n = m.pick(3, 5); h = np.array([.30, .355, .375, .355, .30]) if n == 5 else np.array([.31, .36, .31]); w = .88 / n
    for i in range(n): z = -.44 + (i + .5) * w; m.box((-.462, (h[i] - .33) / 2, z), (.026, h[i] + .33, w - .004), 'dark', b=.005, skip='-y', vary=.18, along=1)
    t = np.linspace(-1, 1, m.pick(5, 9)); arc = lambda y0, lift: np.c_[np.full(len(t), 0), y0 + lift * (1 - t * t), t * .44]
    for y0, lift, x, hgt, dep in ((.285, .085, -.462, .055, .044), (-.075, .035, 1.462, .055, .044)):
        A = arc(y0, lift); G = np.array([[(x + dx, y + dy, z) for dx, dy in ((-dep / 2, 0), (-dep / 2, hgt), (dep / 2, hgt), (dep / 2, 0), (-dep / 2, 0))] for _, y, z in A]); u = np.linspace(.05, .55, len(t)); U = np.stack(np.broadcast_arrays(u[:, None], np.linspace(.1, .9, 5)[None]), -1); m.sheet(G, 'dark1', 1.05, uv=U, crease=30)
    n = m.pick(2, 4); w = .88 / n
    for i in range(n): m.box((1.462, -.215, -.44 + (i + .5) * w), (.024, .30, w - .004), 'dark', b=.005, vary=.18, along=1)
    # mattress: a soft box
    a, b = m.pick(4, 6), m.pick(4, 6); xs, zs = np.linspace(-1, 1, a), np.linspace(-1, 1, b); soft = lambda v, k=6: (1 - np.abs(v) ** k); X, Z = np.meshgrid(xs, zs, indexing='ij'); H = -.155 + .060 * soft(X, 10) * soft(Z, 6) + .004 * np.sin(X * 9) * np.cos(Z * 5); m.sheet(np.stack([.50 + .93 * X, H, .435 * Z], -1)[:, ::-1], 'linen', .95)
    for sg in (-1, 1): m.sheet(np.stack([np.stack([.50 + .93 * xs, np.full(a, y), np.full(a, sg * z)], -1) for y, z in ((-.155, .435), (-.21, .447), (-.27, .44))], 0)[:, ::sg], 'linen', .90)
    # pillow
    a, b = m.pick(5, 7), m.pick(6, 8); u, v = np.meshgrid(np.linspace(-1, 1, a), np.linspace(-1, 1, b), indexing='ij'); puff = (np.clip((1 - u ** 4) * (1 - v ** 4), 0, 1)) ** .5; dent = np.exp(-((u - .1) ** 2 + v ** 2) * 3.2); pin = 1 - .05 * (np.abs(u * v)) ** 2
    m.sheet(np.stack([-.262 + .150 * u * (1 - .05 * v * v), -.095 + .118 * puff - .042 * dent + .004 * np.sin(v * 9 + u * 4) * puff, .330 * v * (1 - .05 * u * u)], -1)[:, ::-1], 'linen', 1.04)
    # blanket: flat on the mattress, falling over both sides, folded back below the pillow
    a, b = m.pick(8, 14), m.pick(10, 15); L = np.linspace(0, 1, a); s_ = np.linspace(-1, 1, b); G = np.zeros((a, b, 3))
    for i, l in enumerate(L):
        for j, q in enumerate(s_):
            d = q * .600; e = max(0, abs(d) - .425); drop = e * 1.0; wave = .012 * math.sin(l * 26 + (3 if q > 0 else 0)) * min(1, e / .10) + .007 * math.sin(l * 57 + 1.3 * np.sign(q)) * min(1, e / .1); z = np.sign(d) * (min(abs(d), .425) + min(e, .03) * .75 + max(0, wave) + .004)
            y = -.082 - max(0, drop - .012) + .016 * (1 - (abs(d) / .425) ** 4 if e == 0 else 0) + .0055 * math.sin(l * 11 + d * 7) + .006 * math.sin(l * 6 - d * 13 + 1) * (e == 0); body = math.exp(-((d - .02) / .19) ** 2) * (e == 0); y += .020 * body * (1 - .5 * l)
            G[i, j] = (-.020 + 1.445 * l + .012 * math.sin(d * 9 + 1) * (1 - l), y + (.016 if l < .10 else 0) * (1 - (l / .10)), z)
    U = np.stack(np.meshgrid(L * .98 + .01, (s_ + 1) / 2, indexing='ij'), -1); m.sheet(G[:, ::-1], 'wool', uv=U[:, ::-1], both=False)
    F = G[:2].copy(); F[1] = G[0] + (.135, 0, 0); F[0] = G[0] + (-.004, .006, 0); k = np.linspace(0, 1, 4)[:, None, None]; F = F[0] * (1 - k) + F[1] * k; F[:, :, 1] += .018 * np.sin(np.pi * np.clip(k[:, :, 0] * .9 + .1, 0, 1)) + .004; F[:, :, 2] *= 1.008; m.sheet(F[:, ::-1], 'linen', 1.0)      # the sheet turned over it
    m.sheet(np.stack([G[0] + (0, -.02, 0), F[0]])[:, ::-1], 'linen', .9)


# The game's roof pieces are planes of 45 degrees through the block's middle. UP: where each plane rises; `ends`: sides without a neighbour, closed by a gable.
UP = {'+x': (1, 0), '-x': (-1, 0), '+z': (0, 1), '-z': (0, -1)}
def _arms(*arms):
    """Ridges from the middle towards `arms`; every other side falls away like a hip."""
    def f(x, z):
        best = max([(-max(abs(p := x * UP[a][1] + z * UP[a][0]), max(0, -(q := x * UP[a][0] + z * UP[a][1]))), abs(p) >= -q, a) for a in arms] or [(0, False, '')])
        if best[1]: return ('-' if (z if best[2][1] == 'x' else x) > 0 else '+') + ('z' if best[2][1] == 'x' else 'x')
        return ('-' if x > 0 else '+') + 'x' if abs(x) > abs(z) else ('-' if z > 0 else '+') + 'z'
    return f
ROOFS = {'rooftileddiagonalmid': (lambda x, z: '+x', ()), 'rooftileddiagonal': (lambda x, z: '-z', ('-x',)), 'rooftileddiagonalflip': (lambda x, z: '-x', ('-z',)), 'rooftileddiagonalboth': (lambda x, z: '-x', ('-z', '+z')),
         'rooftiledinsidecorner': (lambda x, z: '+x' if x > z else '+z', ()), 'rooftiledoutsidecorner': (lambda x, z: '+x' if x < z else '+z', ()),
         'rooftiledv': (lambda x, z: '-z' if z > 0 else '+z', ('+x',)), 'rooftiledvmid': (lambda x, z: '-z' if z > 0 else '+z', ()), 'rooftiledvboth': (lambda x, z: '-x' if x > 0 else '+x', ('-z', '+z')),
         'rooftiledvsolo': (_arms(), ()), 'rooftiledv90': (_arms('-x', '+z'), ()), 'rooftiledv270': (_arms('-x', '+z', '-z'), ()), 'rooftiledv360': (_arms('-x', '+x', '+z', '-z'), ())}


def roof(m, face, ends):
    """Pantiles on battens: four rows of five to a slope, each a little askew. They repeat exactly from block to block, up the slope and along it."""
    s2 = math.sqrt(.5); ray = [np.array((round(math.cos(k * math.pi / 4)), 0, round(math.sin(k * math.pi / 4))), float) for k in range(8)]; side = [face(math.cos((k + .5) * math.pi / 4), math.sin((k + .5) * math.pi / 4)) for k in range(8)]
    slope = lambda d, v: UP[d][0] * v[0] + UP[d][1] * v[2]; crease = {k: ('valley' if slope(side[k - 1], ray[(k + 1) % 8]) < slope(side[k], ray[(k + 1) % 8]) else 'ridge') for k in range(8) if side[k - 1] != side[k]}
    runs = []                                                    # neighbouring eighths of the block with the same slope: (first ray, last ray)
    if not crease: runs = [(0, 8)]
    else:
        ks = sorted(crease)
        for a, b in zip(ks, ks[1:] + [ks[0] + 8]): runs.append((a, b))
    for a, b in runs:
        d = side[a % 8]; wide = b - a == 8; turn = rot(y=math.atan2(-UP[d][1], UP[d][0])); inner = lambda k, sg: sg * np.cross((0, 1, 0), ray[k % 8]) / np.linalg.norm(ray[k % 8])      # points into the run
        walls = lambda gap: [] if wide else [(inner(a, -1), gap if crease[a % 8] == 'valley' else 0), (inner(b, 1), gap if crease[b % 8] == 'valley' else 0)]
        with m.at((0, 0, 0), turn):
            m.cut = walls(.030); _tiles(m); m.cut = walls(0)
            up, out = np.array((s2, s2, 0)), np.array((-s2, s2, 0)); slant = np.stack([up, out, np.cross(up, out)], 1)
            with m.at((0, 0, 0), slant):
                for i in range(m.pick(1, 4)): n = m.pick(1, 4); w = math.sqrt(2) / n; m.box((-.7071 + (i + .5) * w, -.004, 0), (w, .016, 1.0), 'dark', .9, b=0, skip='+x-x+z-z', along=2, vary=.2)      # boarding seen from inside
                for z in (-.25, .25): m.box((0, -.052, z), (math.sqrt(2), .080, .062), 'dark', b=0, skip='+y+x-x')
                for e in ends:                                   # verge board and the tiles bedded on it
                    v = np.linalg.inv(turn) @ np.array((UP[e][0], 0, UP[e][1]))
                    if abs(v[2]) < .5: continue
                    m.box((0, -.032, v[2] * .517), (math.sqrt(2), .150, .034), 'dark', 1.0, b=.006 if m.fine else 0, skip='+x-x', along=0, vary=0)
        m.cut = []
    for e in ends:                                               # gable: upright boards below the slopes
        o = np.array((UP[e][0], 0, UP[e][1]), float); al = np.abs(np.cross(o, (0, 1, 0))); n = m.pick(3, 6); planes = {side[k] for k in range(8) if abs(slope(side[k], o)) < .5}
        m.cut = [(np.array((UP[d][0], -1, UP[d][1])) * s2, .012) for d in planes]
        for i in range(n):
            size = np.abs(o) * .022 + al * (1 / n - .004) + (0, 1.0, 0); q = 'xz'[int(abs(o[2]) > .5)]; m.box(o * .478 + al * (-.5 + (i + .5) / n), size, 'dark', .9, b=.004 if m.fine else 0, skip='-y+y', along=1, vary=.2)
        m.cut = []
    for k, kind in crease.items():
        v = ray[k].copy(); v[1] = slope(side[k], v); L = np.linalg.norm(v) / 2; v /= np.linalg.norm(v); flat = np.cross(v, (0, 1, 0)); flat /= np.linalg.norm(flat); high = np.cross(flat, v)
        if kind == 'ridge':                                      # half-round tiles, a collar over every joint
            n = 2 if k % 2 == 0 else 3; q = L / n; r = .078; t = np.linspace(-.55, math.pi + .55, m.pick(6, 11)); prof = [(0, r), (.5 * q - .026, r), (.5 * q - .022, r + .013), (.5 * q + .022, r + .013), (.5 * q + .026, r), (q, r)] if m.fine else [(0, r), (q, r)]
            for i in range(n): u0 = m.r.uniform(0, .6); G = np.array([[v * (i * q + a) + high * .030 + flat * c * math.cos(b) + high * c * math.sin(b) for b in t] for a, c in prof]); m.sheet(G, 'clay', m.r.uniform(.86, 1.08), uv=np.stack(np.broadcast_arrays(np.array([a for a, _ in prof])[:, None] + u0, np.linspace(.1, .5, len(t))[None]), -1), crease=50)
        else:                                                    # a trough of lead under the cut tiles
            for s in (k - 1, k):
                d = side[s % 8]; nn = np.array((-UP[d][0], 1, -UP[d][1])) * s2; w = np.cross(v, nn); w *= np.sign(w @ np.array((math.cos((s + .5) * math.pi / 4), 0, math.sin((s + .5) * math.pi / 4)))); G = np.array([[v * a + nn * .010 + w * b for b in (0, .085)] for a in (0, 2 * L / 2)])
                m.sheet(G if np.cross(G[1, 0] - G[0, 0], G[0, 1] - G[0, 0])[1] > 0 else G[:, ::-1], 'steel', .45, both=True)
    ridges = [k for k, q in crease.items() if q == 'ridge']
    if ridges and not (len(ridges) == 2 and (ridges[1] - ridges[0]) == 4): m.lathe([(.118, -.055), (.112, .040), (.085, .100), (.040, .128), (0, .134)], 'clay', m.pick(7, 12), .95, uv=True)      # where ridges meet


def _tiles(m):
    """One slope that rises towards +x."""
    s2 = math.sqrt(.5); up, out = np.array((s2, s2, 0)), np.array((-s2, s2, 0)); step = math.sqrt(2) / 4; q = np.linspace(0, 1, m.pick(5, 8)); wave = lambda t: .030 * np.where(t < .62, np.sin(math.pi * t / .62), -.42 * np.sin(math.pi * (t - .62) / .38))
    for row in range(4):
        for k in range(5):
            lift, yaw, tone = m.r.uniform(0, .004), m.r.uniform(-.006, .006), m.r.uniform(.78, 1.14); z0 = -.5 + .2 * k; base = up * ((row - 2) * step); zz = z0 + .212 * q - .006; zz = np.clip(zz, -.5, .5); w = wave(q)
            line = lambda along, high, sh=0: np.stack([base + up * (along + yaw * (t - .5) * 2 * (0 < z0 + .1 * 9)) + out * (high + h + sh) + np.array((0, 0, z)) for t, h, z in zip(q, w, zz)])
            if k in (0, 4) and m.fine:                           # the open edge of a roof
                e = 0 if k == 0 else -1; low = lambda along: base + up * along + np.array((0, 0, zz[e])) + out * .004; top = [line(-.030, .052 + lift)[e], line(step + .004, .030 + lift)[e]]; G = np.array([[top[0], top[1]], [low(-.030), low(step + .004)]]); m.sheet(G if k else G[:, ::-1], 'clay', tone * .8, uv=np.array([[(.1, .1), (.1, .4)], [(.14, .1), (.14, .4)]]))
            g = np.stack([line(-.030, .052 + lift, -.016), line(-.030, .052 + lift), line(-.022, .058 + lift), line(step + .004, .030 + lift)]); g = g[:, ::-1]; m.sheet(g, 'clay', tone * np.array((1, m.r.uniform(.93, 1.05), m.r.uniform(.90, 1.05))), uv=np.stack(np.broadcast_arrays((q[::-1] * .34 + m.r.uniform(0, .6))[None], (np.array((0, .02, .04, .36)) + m.r.uniform(0, .6))[:, None]), -1), crease=50)


def furnace(m, coal='coal', soot='soot'):
    """Shaft furnace: brick on a stone foot, iron bands, an arched mouth with charcoal, a cracked rim blackened by smoke."""
    lev = [(-.36, .455), (-.10, .425), (.18, .390), (.46, .355), (.72, .325), (.93, .300)]; full = m.pick(2, 5); lev = lev if m.fine else [lev[0], lev[2], lev[-1]]
    m.box((0, -.43, 0), (.985, .14, .985), 'stone', b=.016, skip='-y', vary=0, wear=1.08, scale=.62)
    def side(a):                                                 # one wall seen from outside; a = turn
        return rot(y=a)
    mw, my0, my1 = .145, -.36, -.04
    for w in range(4):
        with m.at((0, 0, 0), side(w * math.pi / 2)):
            for (y0, r0), (y1, r1) in zip(lev, lev[1:]):
                n = 7 if m.fine else 3; u = np.linspace(-1, 1, n)
                P = np.array([[(r + (.006 * math.sin(i * 2.1 + y * 9 + w) if 0 < i < n - 1 else 0), y, -r * t) for i, t in enumerate(u)] for y, r in ((y0, r0), (y1, r1))]);
                if w == 0 and y1 <= my1 + .23 and y0 < my1:           # the wall with the mouth: pieces beside it
                    for lo_, hi_ in ((-1, None), (None, 1)):
                        a_ = [-1, -mw / .44] if hi_ is None else [mw / .44, 1]; P2 = np.array([[(r, y, -(r * t if abs(t) == 1 else t * .44)) for t in a_] for y, r in ((y0, r0), (y1, r1))]); P2 = P2[:, ::-1]; m.sheet(P2, 'brick', 1.12, uv=np.stack([.5 - P2[..., 2] / 1.03, 1 - (P2[..., 1] + .5) / 1.5], -1))
                else: P = P[:, ::-1]; m.sheet(P, 'brick', 1.12, uv=np.stack([.5 - P[..., 2] / 1.03, 1 - (P[..., 1] + .5) / 1.5], -1))
    if True:                                                     # arch, reveal, hearth
        r_at = lambda y: np.interp(y, [a for a, _ in lev], [b for _, b in lev]); n = m.pick(5, 9); t = np.linspace(0, math.pi, n); arch = [(my0, -mw)] + [(my1 - mw + mw * math.sin(a), -mw * math.cos(a)) for a in t] + [(my0, mw)]
        top = next(y for y, _ in lev if y > my1 - .02); F = np.array([[(r_at(y) + .001, y, -z), (r_at(top) + .001, top, -z)] for y, z in arch[1:-1]]); F = F.transpose(1, 0, 2)[:, ::-1]; m.sheet(F, 'brick', 1.12, uv=np.stack([.5 - F[..., 2] / 1.03, 1 - (F[..., 1] + .5) / 1.5], -1))
        G = np.array([[(r_at(y) + .012, y, -z) for y, z in arch], [(.16, y, -z * .82) for y, z in arch]]); m.sheet(G, soot, 2.0 if soot == 'soot' else 1, both=False); k = [(.161, y, -z * .82) for y, z in arch]; m.part(k, [list(range(len(k)))], soot)
        for i in range(m.pick(5, 9)):                            # arch stones standing proud
            q = m.pick(5, 9); a = math.pi * (i + .5) / q; y, z = my1 - mw + (mw + .035) * math.sin(a), -(mw + .035) * math.cos(a); m.box((r_at(y) + .012, y, -z), (.040, .070, math.pi * (mw + .035) / q - .008), 'clay', (.80, .66, .62), b=.006, R=rot(x=-(a - math.pi / 2)), skip='-x', vary=.25)
        for i in range(2 if m.fine else 1): X, Z = np.meshgrid(np.linspace(.17, .43, m.pick(3, 6)), np.linspace(-.14, .14, m.pick(3, 7)), indexing='ij'); Y = -.355 + .10 * np.exp(-((X - .24) / .10) ** 2 - (Z / .13) ** 2) + m.r.uniform(0, .018, X.shape); m.sheet(np.stack([X, Y, Z], -1)[:, ::-1], coal, 1.1, crease=20); break
        for i in range(m.pick(0, 9)): c = (m.r.uniform(.30, .43), -.335 + m.r.uniform(0, .03), m.r.uniform(-.11, .11)); m.box(c, m.r.uniform(.03, .06, 3), coal if i % 3 else 'coal', 1.3, b=.008, R=rot(*m.r.uniform(0, 3, 3)))
    for y, h in ((.10, .034), (.60, .030)):                      # iron bands
        r = float(np.interp(y, [a for a, _ in lev], [b for _, b in lev])) + .012
        for w in range(4):
            with m.at((0, 0, 0), side(w * math.pi / 2)): m.box((r, y, 0), (.014, h, 2 * r + .014), 'iron', b=.003 if m.fine else 0, skip='-x', vary=.05); [m.rivet((r + .007, y, z), (1, 0, 0), .010, 'iron', 1.5) for z in ((-r * .55, r * .55) if m.fine else ())]
    ro, ri = .322, .235                                          # rim of loose bricks and the shaft
    for w in range(4):
        with m.at((0, 0, 0), side(w * math.pi / 2)):
            n = m.pick(2, 4)
            for i in range(n): L = (ro + ri) / n; m.box((ro - .045, .953 + m.r.uniform(-.006, .008), -ri + (i + .5) * L), (.095, .056, L - .008), 'clay', (.52, .42, .40), b=.007, skip='-y', vary=.3)
            m.sheet(np.array([[(ri, .97, -ri), (ri, .97, ri)], [(ri * .8, .55, -ri * .8), (ri * .8, .55, ri * .8)]]), 'soot', 1.6)
    m.part([(-.19, .551, -.19), (-.19, .551, .19), (.19, .551, .19), (.19, .551, -.19)], [[0, 1, 2, 3]], soot, .5 if soot == 'soot' else 1)
    with m.at((.475, -.36, .30), rot(z=.13, x=.05)): m.rod((0, 0, 0), (0, .62, 0), .012, .011, 'wood0', 6); m.box((0, .02, 0), (.010, .17, .115), 'iron', b=.003, taper=(1, .9, .8)); m.box((0, .63, 0), (.022, .024, .10), 'wood', b=.006)      # shovel
    with m.at((.47, -.36, -.33), rot(z=.13, x=-.04)): m.rod((0, 0, 0), (0, .66, 0), .008, .008, 'iron', 5); m.rod((0, 0, 0), (.05, -.01, .03), .008, .005, 'iron', 5)       # poker


def anvil(m):
    """Bronze anvil on an oak stump with bark, an iron hoop, a hammer and tongs."""
    n = m.pick(12, 20); m.lathe([(.405, -.5), (.375, -.40), (.352, -.22), (.350, .005), (.338, .020)], 'bark', n, base=(0, 0, 0), wob=.03, cap='end', fold=4, crease=50); m.lathe([(.356, -.135), (.368, -.133), (.368, -.087), (.356, -.085)], 'iron', n, 1.2)
    with m.at((0, 0, 0)):
        prof = [(.0, .150, .215), (.045, .150, .215), (.075, .100, .160), (.150, .066, .115), (.235, .064, .120), (.300, .076, .165), (.330, .082, .205)] if m.fine else [(.0, .150, .215), (.05, .150, .215), (.12, .075, .125), (.24, .064, .120), (.330, .082, .205)]      # height, half width, half length
        k = [(-1, -.86), (-.86, -1), (.86, -1), (1, -.86), (1, .86), (.86, 1), (-.86, 1), (-1, .86), (-1, -.86)]; G = np.array([[(x * a, .02 + y, z * b + (.045 if y > .2 else 0) * (y - .2) / .13) for x, z in k] for y, a, b in prof]); m.sheet(G, 'bronze', uv=np.stack(np.broadcast_arrays(np.linspace(.02, .98, 9)[None], np.linspace(.95, .05, len(prof))[:, None]), -1), crease=38)
        m.box((0, .420, .080), (.172, .140, .455), 'bronze', 1.05, b=.011); m.box((0, .492, .080), (.160, .014, .445), 'steel', 1.0, b=.004, skip='-y')      # body and hard face
        q = m.pick(5, 8); w = m.pick(6, 10); t = np.linspace(0, 1, q); a = np.linspace(0, 2 * math.pi, w + 1); H = np.array([[(.074 * (1 - .93 * u ** 1.5) * math.cos(b), .432 + .028 * u ** 1.4 + .055 * (1 - .92 * u ** 1.3) * math.sin(b), -.147 - .318 * u) for b in a] for u in t]); m.sheet(H, 'bronze', 1.05, crease=80)      # horn
        m.box((0, .497, .275), (.030, .006, .030), 'soot', b=0, skip='-y')
        for x in (-1, 1): m.box((x * .165, .028, 0), (.05, .016, .15), 'iron', b=.004); m.rivet((x * .165, .036, 0), (0, 1, 0), .014, 'iron', 1.4)
    with m.at((.235, .045, .03), rot(y=.5, x=.04)): m.rod((0, 0, -.17), (0, 0, .13), .012, .015, 'wood1', m.pick(5, 8)); m.box((0, .004, -.16), (.115, .050, .050), 'steel', .8, b=.007)
    if m.fine:
        for sg in (-1, 1): m.tube([(-.245 + sg * .014, .030, .20), (-.24 + sg * .012, .032, .05), (-.235 - sg * .003, .034, -.06), (-.235 - sg * .024, .034, -.12), (-.235 - sg * .010, .034, -.18)], .007, 'iron', 5, 1.3)


def lockbox(m):
    """Bronze strongbox: bevelled plates, riveted frame, a door with hinges, a handle and a keyhole."""
    O = .492; W = .085; m.box((0, 0, 0), (2 * O - .036,) * 3, 'bronze', 1.0, b=.010, skip='-y', vary=0)
    for sy in (-1, 1):
        for sg in (-1, 1):
            m.box((0, sy * (O - W / 2), sg * (O - .011)), (2 * O - 2 * W, W, .022), 'bronze', 1.05, b=.005, skip='-z' if sg > 0 else '+z', vary=.06); m.box((sg * (O - .011), sy * (O - W / 2), 0), (.022, W, 2 * O - 2 * W), 'bronze', 1.05, b=.005, skip='-x' if sg > 0 else '+x', vary=.06)
            if sy > 0: m.box((0, O - .011, sg * (O - W / 2)), (2 * O - 2 * W, .022, W), 'bronze', 1.05, b=.005, skip='-y', vary=.06); m.box((sg * (O - W / 2), O - .011, 0), (W, .022, 2 * O - 2 * W), 'bronze', 1.05, b=.005, skip='-y', vary=.06)
    for sx in (-1, 1):
        for sz in (-1, 1): m.box((sx * (O - W / 2 + .003), 0, sz * (O - W / 2 + .003)), (W, 2 * O + .006, W), 'bronze', .98, b=.016, vary=.06)
    if m.fine:
        for a in np.linspace(-.29, .29, 4):
            for sy in (-1, 1):
                y = sy * (O - W / 2); [m.rivet((a, y, -O), (0, 0, -1), .012, 'bronze', 1.25), m.rivet((O, y, a), (1, 0, 0), .012, 'bronze', 1.25), m.rivet((-O, y, a), (-1, 0, 0), .012, 'bronze', 1.25)]
            m.rivet((a, O, O - W / 2), (0, 1, 0), .012, 'bronze', 1.25); m.rivet((a, O, -O + W / 2), (0, 1, 0), .012, 'bronze', 1.25)
    m.box((0, 0, -O + .008), (.70, .70, .030), 'bronze', 1.10, b=.012, skip='+z', vary=0); m.box((0, 0, -O - .006), (.50, .50, .012), 'bronze', .92, b=.010, skip='+z', vary=0)
    for y in (-.21, .21): m.rod((-.365, y - .055, -O - .002), (-.365, y + .055, -O - .002), .019, .019, 'iron', m.pick(6, 10), cap='iron', col=1.2); m.box((-.24, y, -O - .010), (.24, .052, .014), 'iron', 1.1, b=.004, skip='+z'); [m.rivet((x, y, -O - .017), (0, 0, -1), .011, 'iron', 1.7) for x in (m.pick((), (-.31, -.235, -.16)))]
    n = m.pick(8, 14); face = aim((0, 0, -1)); m.lathe([(.060, 0), (.060, .010), (.050, .016), (0, .017)], 'bronze', n, 1.2, base=(.23, .06, -O - .010), R=face, crease=35); m.lathe([(.013, 0), (.013, .030), (0, .032)], 'steel', 6, base=(.23, .06, -O - .012), R=face)
    with m.at((.23, .06, -O - .040)): m.rod((-.0, -.085, 0), (0, .085, 0), .009, .009, 'steel', m.pick(5, 8)); [m.lathe([(0, -.016), (.013, -.009), (.016, 0), (.013, .009), (0, .016)], 'bronze', m.pick(5, 8), 1.25, base=(0, y, 0), crease=80) for y in (-.09, .09)]
    m.box((.23, -.115, -O - .013), (.062, .090, .012), 'iron', 1.2, b=.006, skip='+z'); m.box((.23, -.115, -O - .0195), (.011, .034, .002), 'soot', b=0, skip='+z')


def shelf(m, stage=0):
    """Shelf for scrolls: two sides, back boards and crossed dividers, joined and pegged."""
    z0, z1 = -.095, .492; mid = (z0 + z1) / 2; dep = z1 - z0
    for y, t in ((.474, .040), (-.462, .040)): m.box((0, y, mid - .004), (.998, t, dep + .008), 'dark', 1.05, b=.008)
    m.box((0, .444, z0 + .022), (.90, .030, .026), 'dark', b=.007); m.box((0, -.4895, mid), (.985, .021, dep - .012), 'dark', .8, b=0, skip='+y')      # down to the floor, or a line of it shows below
    for sg in (-1, 1): m.box((sg * .465, .005, mid), (.036, .900, dep), 'dark', b=.007); [m.box((sg * .4835, y, z0 + .10 + .35 * k), (.006, .022, .022), 'wood', b=0, skip='-x' if sg > 0 else '+x') for y in (.40, -.40) for k in m.pick((), (0, 1))]
    n = m.pick(3, 6); w = .894 / n
    for i in range(n): m.box((-.447 + (i + .5) * w, .005, z1 - .020), (w, .912, .018), 'dark', .80, b=.004, skip='+y-y', vary=.2, along=1)
    for sg in (-1, 1): L = 1.264; m.box((0, .005, mid - (.004 if sg > 0 else 0)), (.022, L, dep - .055), 'dark', 1.0, b=.005, R=rot(z=sg * math.pi / 4), skip='+y-y')
    m.box((0, .005, z0 + .026), (.050, .050, .008), 'dark', 1.15, b=.006, R=rot(z=math.pi / 4), skip='+z')
    lies = [(0, .105), (-.27, -.385), (.21, -.385), (.086, .192), (-.15, -.385), (-.385, -.29), (.09, -.385), (-.088, .190), (0, .278), (.385, -.29), (-.09, -.284), (.385, -.175), (-.03, -.385), (-.385, -.175), (.15, -.284), (.172, .278)][:(0, 3, 8, 16)[stage]]
    for i, (x, y) in enumerate(lies):                             # rolled scrolls, tied with a cord
        r = .050 + m.r.uniform(-.006, .003); L = dep - .05 - m.r.uniform(0, .07); tone = m.r.uniform(.72, .98); m.lathe([(r * .45, .012), (r, 0), (r, L)] if m.fine else [(0, 0), (r, 0), (r, L)], 'linen', m.pick(6, 10), (tone, tone * .93, tone * .78), base=(x, y - .05 + r, z0 + .03), R=aim((0, 0, 1)), crease=50); m.lathe([(r + .003, .15), (r + .003, .165)], 'red', m.pick(6, 10), base=(x, y - .05 + r, z0 + .03), R=aim((0, 0, 1)))


def quiver(m):
    """The post of a guard: a stake with a leather quiver, strapped and stitched, and arrows with cut feathers."""
    x = -.385; n = m.pick(7, 12)
    with m.at((x - .058, 0, 0), rot(z=.02)): m.lathe([(.034, -.5), (.030, .13), (.024, .17), (0, .185)], 'bark', m.pick(6, 9), base=(0, 0, 0), wob=.16, tiles=.4)
    with m.at((x + .022, -.42, 0), rot(z=-.05, x=.05)):
        m.lathe([(0, .0), (.046, .004), (.056, .03), (.060, .28), (.070, .50), (.075, .515), (.070, .525), (.060, .520), (.056, .47), (0, .46)] if m.fine else [(0, 0), (.054, .01), (.060, .28), (.072, .515), (.058, .52), (0, .46)], 'leather', n, crease=50)
        for y, r in ((.095, .0615), (.36, .0665)): m.lathe([(r, y - .016), (r + .004, y - .012), (r + .004, y + .012), (r, y + .016)], 'leather', n, .55, crease=30); m.box((r + .004, y, 0), (.008, .034, .028), 'bronze', 1.1, b=.003)
        for i in range(m.pick(3, 6)):
            a = i * 2.4 + .5; r = .034 if i else 0; q = np.array((r * math.cos(a), .20, r * math.sin(a))); d = np.array((.10 * math.cos(a), 1, .10 * math.sin(a))); d /= np.linalg.norm(d); L = .56 + m.r.uniform(-.05, .055); m.rod(q, q + d * L, .0050, .0050, 'wood0', m.pick(3, 5), 1.0 and None, col=1.2)
            for f in range(3):
                t = f * 2.094 + i; e = np.cross(d, (math.cos(t), 0, math.sin(t))); e /= np.linalg.norm(e); e = np.cross(e, d) * (1 if f != 9 else 1); p0 = q + d * (L - .150); p1 = q + d * (L - .018); m.sheet(np.array([[p0, p0 + e * .024 + d * .035], [p1, p1 + e * .030 - d * .006]]), 'feather', uv=np.array([[(.02, .5), (.2, .98)], [(.98, .5), (.98, .98)]]), both=True)
    a = np.linspace(0, 2 * math.pi, m.pick(9, 15))                # two loops round stake and quiver
    for y in (-.02, -.27): m.tube(np.c_[x - .010 + (.093 if y > -.1 else .080) * np.cos(a), y + .012 * np.cos(a), .072 * np.sin(a)], .007, 'rope', 4)


def _torch(m):
    """Along y, the head on top at 0.67 of height."""
    n = m.pick(6, 9); m.lathe([(.019, 0), (.024, .02), (.022, .25), (.027, .47)], 'wood2', n, .85, tiles=.35, wob=.14, crease=60)
    m.lathe([(.029, .44), (.043, .475), (.050, .53), (.047, .60), (.036, .645), (0, .660)] if m.fine else [(.029, .44), (.050, .53), (.040, .64), (0, .66)], 'pitch', n, wob=.12, crease=70)
    for x, z, r, y, L, bend in ((0, 0, .050, .575, .185, .012), (.022, .012, .034, .57, .130, .030), (-.020, .016, .032, .565, .115, -.026), (.002, -.026, .032, .57, .100, .014))[:m.pick(2, 4)]:      # the game draws no fire: the head of its own torch shines
        k = m.pick(5, 8); u = np.linspace(0, 1, m.pick(5, 8)); a = np.linspace(0, 2 * math.pi, k + 1); w = r * np.sin(math.pi * (.30 + .70 * u ** .8)) ** 1.1; G = np.array([[(x + bend * math.sin(3.2 * v) + s * math.cos(b), y + L * v, z + bend * .6 * v * v + s * math.sin(b)) for b in a] for v, s in zip(u, w)]); G = G[::-1] if np.cross(G[1, 0] - G[0, 0], G[0, 1] - G[0, 0])[0] < 0 else G
        V = (G[..., 1] - y) / L; m.sheet(G, 'flame', uv=np.stack([np.broadcast_to(a / 6.3, V.shape), 1 - V * .98], -1), crease=80)
    m.lathe([(.034, .462), (.038, .468), (.038, .482), (.036, .488)], 'iron', n, 1.2, crease=30); [m.rod((.036 * math.cos(a), .47, .036 * math.sin(a)), (.054 * math.cos(a), .60, .054 * math.sin(a)), .0045, .003, 'iron', m.pick(3, 4), col=1.2) for a in (.4, 2.5, 4.6)]
    t = np.linspace(0, 1, m.pick(7, 16)); m.tube(np.c_[.0265 * np.cos(t * 19), .36 + .05 * t, .0265 * np.sin(t * 19)], .005, 'rope', m.pick(3, 4))


def torch_floor(m):
    with m.at((0, -.65, 0)): _torch(m)


def torch_wall(m):
    """Leans out of an iron bracket on a riveted plate."""
    a = math.radians(24); foot = np.array((-.445, -.285, 0)); R = rot(z=-a)
    with m.at(foot, R): _torch(m); [m.lathe([(.027, y - .012), (.031, y - .010), (.031, y + .010), (.027, y + .012)], 'iron', m.pick(6, 9), crease=30) for y in (.10, .27)]
    m.box((-.496, -.065, 0), (.012, .245, .072), 'iron', b=.004, skip='-x'); [m.rivet((-.490, y, 0), (1, 0, 0), .010, 'iron', 1.5) for y in (.030, -.160)]
    for y in (.10, .27): p = foot + R @ np.array((-.029, y, 0)); m.beam((-.492, p[1], 0), p, .022, .010, 'iron', b=.002)
    m.tube([(-.49, -.17, 0), (-.455, -.20, 0), (-.41, -.215, 0), (-.375, -.20, 0), (-.365, -.17, 0)], .007, 'iron', m.pick(3, 5))


def crossbow(m):
    """Self-loading crossbow: three legs with iron shoes, a turning head, a steel bow, a winch and a box of bolts. Shoots along +x."""
    for k in range(3):
        a = k * 2.094 + math.pi; top, foot = np.array((.05 * math.cos(a), -.10, .05 * math.sin(a))), np.array((.33 * math.cos(a), -.5, .33 * math.sin(a))); m.beam(foot, top, .046, .040, 'dark', b=.007, up=(math.cos(a), 0, math.sin(a))); d = (top - foot) / np.linalg.norm(top - foot); m.beam(foot - d * .004, foot + d * .07, .052, .046, 'iron', b=.003, up=(math.cos(a), 0, math.sin(a)));
        if m.fine: b = a + 2.094; f = lambda v: np.array((.20 * math.cos(v), -.315, .20 * math.sin(v))); m.rod(f(a), f(b), .009, .009, 'dark0', 5)
    n = m.pick(8, 14); m.lathe([(.055, -.16), (.085, -.12), (.090, -.075), (.060, -.06), (.040, -.02), (.052, .02)], 'iron', n, 1.15, crease=35, cap='iron')
    for sg in (-1, 1): m.box((-.02, .055, sg * .052), (.090, .110, .012), 'iron', 1.1, b=.003); m.rivet((-.02, .085, sg * .058), (0, 0, sg), .015, 'steel')
    m.box((.045, .085, 0), (.74, .066, .072), 'dark', 1.15, b=.010); m.box((.13, .1185, 0), (.56, .006, .018), 'steel', .8, b=0, skip='-y'); m.beam((-.30, .07, 0), (-.365, -.06, 0), .05, .036, 'dark', up=(1, 0, 0), b=.009)
    t = np.linspace(-1, 1, m.pick(9, 17)); L = .43; bowx = .385 - .165 * np.abs(t) ** 1.9; r = np.array([.030 * (1 - .62 * abs(v)) for v in t]); G = np.array([[(x + dx * .40 * w, .098 + dy * w * .95, v * L) for dx, dy in ((-1, -1), (-1, 1), (1, 1), (1, -1), (-1, -1))] for x, v, w in zip(bowx, t, r)]); m.sheet(G, 'steel', .85, uv=np.stack(np.broadcast_arrays(np.linspace(.02, .98, len(t))[:, None], np.linspace(.1, .9, 5)[None]), -1), crease=30)      # bow
    m.box((.372, .098, 0), (.060, .100, .094), 'iron', 1.05, b=.008); [m.tube([(.340, .098 + s_ * .035, -.05), (.395, .098 + s_ * .045, 0), (.340, .098 + s_ * .035, .05)], .007, 'rope', 4) for s_ in (-1, 1)]
    nut = np.array((-.02, .128, 0)); [m.tube([(bowx[0], .100, sg * L), nut + (0, 0, sg * .012)], .0045, 'rope', m.pick(3, 5), 1.3) for sg in (-1, 1)]; [m.lathe([(.0, -.012), (.014, -.008), (.014, .008), (0, .012)], 'rope', 6, base=(bowx[0], .100, sg * L), crease=80) for sg in (-1, 1)]
    m.box((-.035, .142, 0), (.030, .034, .030), 'steel', b=.006)
    m.rod((0.00, .137, 0), (.43, .137, 0), .0055, .0055, 'wood0', m.pick(4, 6), col=1.25); m.lathe([(.012, 0), (.013, .012), (0, .052)], 'steel', m.pick(4, 6), base=(.43, .137, 0), R=aim((1, 0, 0)))      # the bolt that lies ready
    m.box((.085, .222, 0), (.185, .150, .058), 'dark', 1.0, b=.008); m.box((.085, .306, 0), (.205, .020, .076), 'dark', 1.2, b=.006); [m.box((x, .222, 0), (.018, .156, .064), 'iron', 1.1, b=.002) for x in (.015, .155)]      # magazine
    for sg in (-1, 1): m.box((-.215, .125, sg * .046), (.075, .085, .014), 'iron', 1.1, b=.004)
    face = aim((0, 0, 1)); m.lathe([(.026, -.040), (.026, .040)], 'rope', m.pick(6, 10), base=(-.215, .135, 0), R=face, tiles=.4)      # winch with ratchet and crank
    k = m.pick(8, 16); a = np.repeat(np.linspace(0, 2 * math.pi, k + 1)[:-1], 2); rr = np.tile((.072, .056), k); q = [(-.215 + b * math.cos(v), .135 + b * math.sin(v)) for v, b in zip(a + np.tile((0, 2 * math.pi / k * .85), k), rr)]; P = [(x, y, .056) for x, y in q] + [(x, y, .070) for x, y in q]; z = len(q); m.part(P, [list(range(z))[::-1], [z + i for i in range(z)]] + [[i, (i + 1) % z, z + (i + 1) % z, z + i] for i in range(z)], 'bronze', 1.1, crease=25)
    m.rod((-.215, .135, .070), (-.215, .135, .094), .012, .012, 'iron', 6); m.beam((-.215, .135, .092), (-.300, .060, .092), .020, .010, 'iron', up=(0, 0, 1), b=.002, col=1.2); m.lathe([(.010, 0), (.015, .02), (.014, .055), (0, .064)], 'wood1', m.pick(5, 8), base=(-.300, .060, .094), R=face, crease=60)
    s_ = m.pick(3, 5); [m.tube(np.c_[np.linspace(-.20, -.05, s_), np.full(s_, .148), np.full(s_, z)], .004, 'rope', 4) for z in (-.010, .010)]


def toolcart(m):
    """Two-wheeled cart: spoked wheels with iron tyres, a body of boards, handles along +z and tools in the box."""
    w, n = m.pick(4, 5), 0
    for i in range(w): d = .44 / w; m.box((-.22 + (i + .5) * d, -.115, -.02), (d - .004, .022, .66), 'wood', b=.004, vary=.2, along=2)
    for sg in (-1, 1):
        for k in range(2): m.box((sg * .222, -.052 + .102 * k, -.02), (.022, .098, .68), 'wood', b=.006, vary=.18, along=2); m.box((0, -.052 + .102 * k, -.02 + sg * .335), (.424, .098, .022), 'wood', b=.006, vary=.18, along=0)
        for z in (-.30, .26): m.box((sg * .237, -.005, z), (.012, .225, .040), 'iron', 1.1, b=.003); [m.rivet((sg * .243, y, z), (sg, 0, 0), .009, 'iron', 1.6) for y in m.pick((), (-.06, .06))]
        m.beam((sg * .180, -.145, -.36), (sg * .185, -.125, .36), .036, .042, 'dark', b=.008); m.beam((sg * .185, -.125, .36), (sg * .190, -.085, .495), .030, .034, 'dark', b=.010); m.beam((sg * .19, -.15, .27), (sg * .20, -.5, .29), .034, .034, 'dark', b=.006)
        c = np.array((sg * .275, -.265, -.08)); R = .235; f = m.pick(12, 20); a = np.linspace(0, 2 * math.pi, f + 1)      # wheel
        with m.at(c, aim((sg, 0, 0))):
            ring = lambda pr: np.array([[(r * math.cos(t), y, r * math.sin(t)) for t in a] for r, y in pr]); g = ring([(R - .042, -.018), (R - .008, -.018)]); U = lambda k_: np.stack(np.broadcast_arrays((np.linspace(0, 1, f + 1) * .98)[None], np.linspace(.1, .5, k_)[:, None]), -1)
            m.sheet(ring([(R - .008, .018), (R - .042, .018), (R - .042, -.018), (R - .008, -.018)]), 'dark0', 1.1, uv=U(4), crease=35); m.sheet(ring([(R - .008, -.021), (R, -.021), (R, .021), (R - .008, .021)]), 'iron', 1.15, uv=U(4), crease=35)
            m.lathe([(.040, -.040), (.044, -.02), (.044, .02), (.032, .034)], 'dark1', m.pick(7, 12), 1.1, tiles=.4, crease=35, cap='end'); m.lathe([(.020, .034), (.018, .046), (0, .048)], 'iron', 6, 1.3)
            for k in range(m.pick(6, 8)): v = k * 2 * math.pi / m.pick(6, 8); m.beam((.038 * math.cos(v), 0, .038 * math.sin(v)), ((R - .036) * math.cos(v), 0, (R - .036) * math.sin(v)), .024, .017, 'dark', up=(0, 1, 0), b=.004 if m.fine else 0, col=1.05)
    m.rod((-.27, -.265, -.08), (.27, -.265, -.08), .016, .016, 'iron', 6); [m.beam((sg * .182, -.15, -.08), (sg * .19, -.265, -.08), .06, .03, 'dark', up=(1, 0, 0)) for sg in (-1, 1)]
    m.box((.04, .015, -.20), (.30, .150, .175), 'red', 1, b=.012, vary=0); m.box((.04, .093, -.20), (.31, .012, .185), 'red', 1.25, b=.005, vary=0); t = np.linspace(0, 1, m.pick(4, 7)); m.tube(np.c_[.04 + .07 * np.cos(math.pi * t), .098 + .045 * np.sin(math.pi * t) ** .6, np.full(len(t), -.20)], .007, 'steel', 5); [m.box((x, .070, -.291), (.030, .038, .006), 'steel', b=.002, skip='+z') for x in (-.05, .13)]      # toolbox
    with m.at((-.13, .02, .16), rot(x=-.32, z=.12)): m.rod((0, -.10, 0), (0, .245, 0), .013, .012, 'wood0', m.pick(5, 8)); m.box((0, .258, .0), (.048, .050, .150), 'steel', .75, b=.008)      # sledge
    with m.at((.03, .03, .20), rot(x=-.16, z=-.10)):
        m.box((0, .235, 0), (.014, .075, .10), 'wood', b=.006, vary=.1); q = m.pick(6, 13); y = np.linspace(.21, -.11, q); e = np.array([.045 + (.009 if i % 2 else 0) for i in range(q)]); P = [(sx * .0012, b, -.045) for sx in (1, -1) for b in y] + [(sx * .0012, b, v * (1 - .25 * (.21 - b) / .32)) for sx in (1, -1) for b, v in zip(y, e)]; m.part(P, [[i, 2 * q + i, 2 * q + i + 1, i + 1] for i in range(q - 1)] + [[q + i, 3 * q + i, 3 * q + i + 1, q + i + 1][::-1] for i in range(q - 1)], 'steel', 1.1)      # saw
    with m.at((.12, .02, .11), rot(x=-.24, z=-.24)): m.rod((0, -.10, 0), (0, .20, 0), .011, .010, 'wood1', m.pick(5, 7)); m.box((0, .205, .035), (.022, .062, .095), 'steel', .85, b=.006, taper=(2, .35, 1.35)); m.box((0, .205, -.022), (.030, .045, .03), 'iron', b=.004)      # axe
    if m.fine: m.tube([(.19 * math.cos(a) * .42 - .10, -.075 + .011 * k + .002 * math.sin(a * 3), .24 + .062 * math.sin(a)) for k in range(3) for a in np.linspace(0, 5.7, 10)], .011, 'rope', 5)


MODELS = {'bed': bed, 'crate': crate, 'furnace': furnace, 'furnacelit': lambda m: furnace(m, 'ember', 'hot'), 'copperanvil': anvil, 'bronzelockbox': lockbox, 'scrollshelf': shelf, 'scrollshelf1': lambda m: shelf(m, 1), 'scrollshelf2': lambda m: shelf(m, 2), 'scrollshelffilled': lambda m: shelf(m, 3), 'guardbownightjob': quiver, 'torchy+': torch_floor, 'torchx+': torch_wall, 'ambryautocrossbow': crossbow, 'ambrytoolcart': toolcart}
MODELS.update({k: (lambda m, v=v: roof(m, *v)) for k, v in ROOFS.items()})
HANGS = (*ROOFS, 'torchx+', 'torchy+')           # no floor half a block below that would shade them


def make(name, fine):
    m = Model(fine, 7); MODELS[name](m); return m.finish(name not in HANGS, dark=.42 if name in ROOFS else .60, beside=((1, 1, 0), (-1, -1, 0), (0, 0, 1), (0, 0, -1)) if name == 'rooftileddiagonalmid' else ())


def write(path, p, n, uv, c, t, mirror=True):
    if mirror: p, n, t = p * (-1, 1, 1), n * (-1, 1, 1), t[:, ::-1]      # the game turns x round in every PLY it reads, not in GLB
    c = np.c_[np.clip(c * DAYLIGHT, 0, 1) * 255, np.full(len(p), 255)].round().astype('u1'); raw = b'AMSH' + struct.pack('<II', len(p), len(t)) + p.astype('<f4').tobytes() + n.astype('<f4').tobytes() + uv.astype('<f4').tobytes() + c.tobytes() + t.astype('<i4').tobytes()
    with gzip.GzipFile(path, 'wb', 9, mtime=0) as f: f.write(raw)


def ply(path, p, n, c, t):
    """The crate for the server: players without the add-on see the game's crate picture laid flat on every side, with the light in the corners as vertex colour."""
    axis = np.abs(n).argmax(1); u = np.where(axis == 0, p[:, 2], np.where(axis == 1, p[:, 2], p[:, 0])) + .5; v = np.where(axis == 1, p[:, 0], p[:, 1]) + .5
    g = (np.clip(c.mean(1) * 1.15, .2, 1) ** (1 / 2.2) * 255).round().astype(int)       # the importer turns PLY colours linear
    with open(path, 'w', newline='\n') as f:
        f.write(f'ply\nformat ascii 1.0\nelement vertex {len(p)}\nproperty float x\nproperty float y\nproperty float z\nproperty float s\nproperty float t\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\nelement face {len(t)}\nproperty list uchar uint vertex_indices\nend_header\n'); f.writelines('%.4f %.4f %.4f %.4f %.4f %d %d %d 255\n' % (*a, b, d, k, k, k) for a, b, d, k in zip(p, u, v, g)); f.writelines('3 %d %d %d\n' % tuple(k) for k in t)
def check(name, p, n, uv, c, t):
    # seen from anywhere outside, the first thing hit must be a front: the game does not draw backs, so a turned part would be a hole
    tree = BVHTree.FromPolygons(p.tolist(), t.tolist(), epsilon=0); r = np.random.RandomState(1); o = r.normal(size=(6000, 3)); o = o / np.linalg.norm(o, axis=1)[:, None] * 4; o[:, 1] = np.abs(o[:, 1]) - .3; o[:, 0] = np.abs(o[:, 0]) if name == 'torchx+' else o[:, 0]; twins = {tuple(sorted(map(tuple, p[k].round(4)))): set() for k in t}; [twins[tuple(sorted(map(tuple, p[k].round(4))))].add(tuple(n[k[0]].round(1))) for k in t]; w = np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1); aim_ = (p[t[r.choice(len(t), 6000, p=w / w.sum())]] * r.dirichlet((2, 2, 2), 6000)[:, :, None]).sum(1); hits = back = 0; where = []
    for a, b in zip(o, aim_):
        d = b - a; d /= np.linalg.norm(d); h = tree.ray_cast(Vector(a), Vector(d))
        if h[0] is not None: hits += 1; k = t[h[2]]; q = np.cross(p[k[1]] - p[k[0]], p[k[2]] - p[k[0]]) @ d > 0 and len(twins[tuple(sorted(map(tuple, p[k].round(4))))]) < 2; back += q; where += [np.array(h[0]).round(2)] * int(q)
    print(f'{name}: backs seen {100 * back / hits:.2f} %', *(where[:4] if back > .004 * hits else ())); BACKS[name] = back / hits
    a = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]); f = n[t].sum(1); wrong = ((a * f).sum(1) < 0).sum(); assert wrong == 0, f'{name}: {wrong} faces look inwards'; assert np.isfinite(p).all() and (np.abs(np.linalg.norm(n, axis=1) - 1) < .02).all(), name; assert uv.min() >= 0 and uv.max() <= 1, name


if __name__ == '__main__':
    a = sys.argv[sys.argv.index('--') + 1:]; os.makedirs(a[0], exist_ok=True)
    for name in a[1:] or MODELS:
        for fine, level in ((0, 'low'), (1, 'full')):
            g = make(name, fine); check(name, *g); write(f'{a[0]}/{name}.{level}.mesh', *g, name != 'bed'); print(f'MODEL {name} {level} triangles {len(g[4])} corners {len(g[0])} box {g[0].min(0).round(2)} {g[0].max(0).round(2)}')
        if name == 'crate': g = make(name, 0); ply(f'{a[0]}/crate.ply', g[0], g[1], g[3], g[4])
    bad = {k: v for k, v in BACKS.items() if v > (.07 if k.startswith('roof') else .01)}; assert not bad, bad      # a roof piece is open where the next one joins
