"""Machines, furniture and icons of the industrial age, built from chamfered solids. Colours are sRGB 0..1."""
import math
import numpy as np

STEEL, DARK, IRON, BRASS, COPPER = (.60, .63, .66), (.20, .21, .23), (.40, .42, .45), (.78, .60, .26), (.74, .42, .26)
WOOD, DWOOD, WHITE, GREEN, RED = (.52, .36, .22), (.34, .22, .13), (.90, .90, .88), (.22, .36, .27), (.62, .16, .13)
CONC, GLASS, BLACK, CREAM, SAND, GLOW = (.62, .62, .60), (.62, .80, .84), (.09, .09, .10), (.88, .83, .70), (.70, .62, .44), (1.0, .93, .70)
YELLOW = (.82, .56, .12)
TOP = .08                                                      # bench height the work animations are made for


class Model:
    def __init__(s):
        s.p, s.c, s.f = [], [], []

    def face(s, pts, col):
        o = len(s.p)
        s.p += [np.asarray(q, float) for q in pts]
        s.c += [np.clip(np.asarray(col, float), 0, 1)] * len(pts)
        s.f.append(list(range(o, o + len(pts))))

    def out(s, pts, col, inside):
        """Adds a face turned away from the point `inside`."""
        q = [np.asarray(v, float) for v in pts]
        n = np.cross(q[1] - q[0], q[2] - q[0])
        s.face(q if n @ (np.mean(q, 0) - inside) > 0 else q[::-1], col)

    def box(s, lo, hi, col, b=.012):
        """Chamfered box with lighter, worn edges."""
        lo, hi = np.minimum(lo, hi).astype(float), np.maximum(lo, hi).astype(float)
        col = np.asarray(col, float)
        mid, half = (lo + hi) / 2, (hi - lo) / 2
        b = min(b, .45 * 2 * half.min())

        def at(**k):
            return mid + np.array([k['x'], k['y'], k['z']])
        for axis in range(3):
            u, v = (axis + 1) % 3, (axis + 2) % 3

            def point(a, c, d):
                w = np.zeros(3); w[axis], w[u], w[v] = a, c, d
                return mid + w
            for sg in (-1, 1):
                tone = (1.06 if sg > 0 else .78) if axis == 1 else .98 if axis == 0 else .91
                s.out([point(sg * half[axis], a * (half[u] - b), c * (half[v] - b)) for a, c in ((-1, -1), (1, -1), (1, 1), (-1, 1))], col * tone, mid)
                for sh in (-1, 1):
                    s.out([point(sg * half[axis], sh * (half[u] - b), -(half[v] - b)), point(sg * half[axis], sh * (half[u] - b), half[v] - b),
                           point(sg * (half[axis] - b), sh * half[u], half[v] - b), point(sg * (half[axis] - b), sh * half[u], -(half[v] - b))], col * 1.13, mid)
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    g = np.array((sx, sy, sz)); tri = []
                    for k in range(3):
                        w = mid + g * (half - b); w[k] = mid[k] + g[k] * half[k]; tri.append(w)
                    s.out(tri, col * 1.13, mid)

    def tube(s, a, b, r0, r1, col, n=14, bands=()):
        """Cylinder or cone from a to b; bands are (place 0..1, width, extra radius, colour)."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = b - a; L = np.linalg.norm(d); d = d / L; col = np.asarray(col, float); mid = (a + b) / 2
        u = np.cross(d, (0, 0, 1) if abs(d[2]) < .9 else (1, 0, 0)); u /= np.linalg.norm(u); v = np.cross(d, u)
        spoke = [math.cos(2 * math.pi * k / n) * u + math.sin(2 * math.pi * k / n) * v for k in range(n)]
        for k in range(n):
            j = (k + 1) % n
            s.out([a + r0 * spoke[k], a + r0 * spoke[j], b + r1 * spoke[j], b + r1 * spoke[k]], col * (.93 + .08 * (k % 2)), mid)
            s.out([a, a + r0 * spoke[k], a + r0 * spoke[j]], col * 1.03, mid)
            s.out([b, b + r1 * spoke[k], b + r1 * spoke[j]], col * 1.03, mid)
        for t, w, e, c in bands:
            r = r0 + (r1 - r0) * t + e
            s.tube(a + d * (L * t - w / 2), a + d * (L * t + w / 2), r, r, c, n)

    def ball(s, c, r, col, n=10, m=6):
        c, r, col = np.asarray(c, float), np.broadcast_to(np.asarray(r, float), 3), np.asarray(col, float)

        def P(i, k):
            return c + r * np.array((math.sin(math.pi * i / m) * math.cos(2 * math.pi * k / n), math.cos(math.pi * i / m), math.sin(math.pi * i / m) * math.sin(2 * math.pi * k / n)))
        for i in range(m):
            for k in range(n):
                q = [P(i, k), P(i, k + 1), P(i + 1, k + 1), P(i + 1, k)]
                s.out([q[0], q[2], q[3]] if i == 0 else q[:3] if i == m - 1 else q, col * (.92 + .12 * math.cos(math.pi * (i + .5) / m)), c)

    def coil(s, a, b, r, turns, col):
        a, b = np.asarray(a, float), np.asarray(b, float); d = b - a
        for i in range(turns):
            t = (i + .5) / turns
            s.tube(a + d * (t - .42 / turns), a + d * (t + .42 / turns), r, r, np.asarray(col) * (.85 + .3 * (i % 2)), 12)

    def write(s, path):
        p, c = np.array(s.p), (np.array(s.c) * 255).round().astype(int)
        with open(path, 'w') as t:
            t.write(f'ply\nformat ascii 1.0\nelement vertex {len(p)}\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\n'
                    f'property uchar alpha\nelement face {len(s.f)}\nproperty list uchar uint vertex_indices\nend_header\n')
            t.writelines('%.4f %.4f %.4f %d %d %d 255\n' % (*q, *k) for q, k in zip(p, c))
            t.writelines(f"{len(f)} {' '.join(map(str, f))}\n" for f in s.f)
        return len(p)


def bench(m, top, legs, shelf=None):
    """Workbench open on both long sides, so it suits a worker on either."""
    m.box((-.48, TOP - .07, -.49), (.48, TOP, .49), top, .015)
    m.box((-.44, TOP - .13, -.45), (.44, TOP - .07, .45), np.asarray(legs) * .9)
    m.box((-.42, -.36, -.43), (.42, -.33, .43), shelf or legs)
    for x in (-.42, .42):
        for z in (-.43, .43):
            m.box((x - .04, -.5, z - .04), (x + .04, TOP - .07, z + .04), legs)


def machineshop():
    m = Model(); bench(m, IRON, GREEN)
    ring = lambda t: (t, .03, .012, BRASS)
    m.tube((0, TOP, .30), (0, .62, .30), .155, .155, GREEN, 18, [ring(.08), ring(.5), ring(.92)])                    # boiler and chimney
    m.tube((0, .62, .30), (0, .74, .30), .155, .055, GREEN, 18); m.tube((0, .74, .30), (0, 1.08, .30), .05, .05, DARK, 12, [(.94, .05, .014, DARK)])
    m.box((-.06, TOP, -.02), (.06, TOP + .24, .07), GREEN); m.box((-.06, TOP, -.42), (.06, TOP + .22, -.34), GREEN)  # lathe
    m.tube((0, TOP + .16, .02), (0, TOP + .16, -.36), .035, .035, STEEL, 12); m.tube((0, TOP + .16, -.02), (0, TOP + .16, -.07), .085, .085, STEEL, 16)
    m.tube((-.03, TOP + .20, .13), (.03, TOP + .20, .13), .14, .14, RED, 20); m.tube((-.045, TOP + .20, .13), (.045, TOP + .20, .13), .04, .04, BRASS, 12)
    for x in (-.30, .26): m.tube((x, -.30, -.30), (x, -.30, .25), .035, .035, STEEL, 10)
    for sx in (-1, 1): m.tube((sx * .155, .45, .30), (sx * .185, .45, .30), .045, .045, CREAM, 12)
    m.box((-.15, -.33, -.2), (.1, -.16, .2), WOOD)
    return m


def concretemixer():
    m = Model(); bench(m, STEEL, YELLOW, DARK)
    m.tube((0, .34, -.30), (0, .40, -.06), .17, .29, YELLOW, 20); m.tube((0, .40, -.06), (0, .46, .18), .29, .29, YELLOW, 20, [(.5, .05, .014, DARK)])
    m.tube((0, .46, .18), (0, .54, .42), .29, .15, YELLOW, 20); m.tube((0, .54, .42), (0, .545, .435), .12, .12, CONC, 16)
    for x in (-.34, .34): m.box((x - .03, TOP, .02), (x + .03, .46, .10), DARK); m.tube((x - .04, .43, .06), (x + .04, .43, .06), .05, .05, STEEL, 12)
    m.box((-.14, TOP, -.46), (.14, TOP + .18, -.30), GREEN); m.tube((0, TOP + .18, -.38), (0, .62, -.38), .025, .025, DARK, 10)
    for z in (-.22, .06, .30): m.box((-.25, -.33, z - .11), (.12, -.17, z + .11), SAND, .04)
    m.ball((.22, -.27, .1), (.14, .07, .16), CONC)
    return m


def electricshop():
    m = Model(); bench(m, WOOD, DWOOD)
    m.box((-.035, TOP, -.46), (.035, .80, .46), DWOOD); m.box((-.05, .78, -.48), (.05, .83, .48), WOOD)
    for sx in (-1, 1):
        for z in (-.34, -.17, 0): m.tube((sx * .035, .62, z), (sx * .055, .62, z), .062, .062, BRASS, 14); m.tube((sx * .055, .62, z), (sx * .060, .62, z), .05, .05, WHITE, 14); m.box((sx * .058, .60, z - .004), (sx * .066, .655, z + .004), RED, .001)
        for z in (-.36, -.26, -.16, -.06, .04): m.box((sx * .034, .38, z - .02), (sx * .060, .50, z + .02), DARK, .004); m.box((sx * .058, .45, z - .008), (sx * .085, .47, z + .008), RED, .003)
        for k, c in enumerate((RED, COPPER, GREEN)): m.tube((sx * .045, .30 - .03 * k, -.40), (sx * .045, .30 - .03 * k, .20), .008, .008, c, 6)
        for y in (.36, .62): m.ball((sx * .10, y, .30), (.045, .06, .045), GLOW); m.tube((sx * .035, y - .07, .30), (sx * .10, y - .06, .30), .018, .022, BRASS, 8)
        m.coil((sx * .20, TOP + .06, .18), (sx * .20, TOP + .06, .40), .055, 8, COPPER)
    m.box((-.30, -.33, -.35), (.05, -.10, -.02), CREAM); m.coil((.2, -.26, -.1), (.2, -.26, .2), .07, 9, COPPER); m.coil((-.15, -.26, .12), (-.15, -.26, .36), .07, 8, RED)
    return m


def chemlab():
    m = Model(); bench(m, WHITE, STEEL, WHITE)
    liquids = ((.25, .65, .35), (.80, .55, .15), (.25, .45, .80), (.70, .20, .40))
    for z in (-.40, .40): m.tube((0, TOP, z), (0, .84, z), .016, .016, STEEL, 8)
    for y in (.50, .82): m.tube((0, y, -.40), (0, y, .40), .012, .012, STEEL, 8)
    for z, c in zip((-.28, -.10, .10, .28), liquids):
        m.ball((0, .34, z), .075, c, 12, 7); m.tube((0, .39, z), (0, .53, z), .026, .022, GLASS, 10); m.tube((0, .53, z), (0, .56, z), .028, .028, WOOD, 10)
        m.tube((0, TOP, z), (0, .16, z), .035, .025, BRASS, 10); m.tube((0, .16, z), (0, .25, z), .022, .004, (.35, .60, .95), 8)
    for k in range(5): m.tube((0, .60, -.24 + .12 * k), (0, .78, -.24 + .12 * k), .014, .014, liquids[k % 4], 8)
    for x in (-.2, .12): m.box((x - .10, -.33, -.35), (x + .10, -.12, -.10), (.25, .40, .55)); m.tube((x, -.33, .15), (x, -.08, .15), .09, .09, GLASS, 14, [(.9, .03, .006, DARK)])
    return m


def gun(m, at, size=1.0, heavy=False):
    """A long gun lying along z."""
    g = Model()
    g.tube((0, .02, .10), (0, .02, .48), .012, .011, DARK, 8); g.box((-.014, -.015, -.10), (.014, .035, .14), DARK if heavy else IRON, .004); g.box((-.015, -.06, -.42), (.015, .02, -.10), DWOOD, .008)
    g.box((-.014, -.022, .10), (.014, .010, .30), WOOD, .006); g.box((-.010, -.10 if heavy else -.07, -.02), (.010, -.01, .05), DARK, .003); g.tube((0, .035, -.04), (.035, .030, -.04), .006, .006, STEEL, 6)
    if heavy: g.tube((0, .02, .12), (0, .02, .40), .03, .03, GREEN, 12, [(q, .012, .006, DARK) for q in (.2, .4, .6, .8)])
    o = len(m.p); m.p += [np.asarray(at, float) + q * size for q in g.p]; m.c += g.c; m.f += [[i + o for i in f] for f in g.f]


def armoury():
    m = Model(); bench(m, DWOOD, DARK, DWOOD); m.box((-.03, TOP, -.46), (.03, .92, .46), DWOOD)
    for sx in (-1, 1):
        for y, heavy in ((.30, False), (.50, False), (.72, True)):
            gun(m, (sx * .055, y, -.02), .92, heavy)
            for z in (-.28, .24): m.box((sx * .03, y - .05, z - .012), (sx * .075, y - .03, z + .012), BRASS, .003)
    for x, z, c in ((-.2, -.25, GREEN), (.2, -.25, GREEN), (-.2, .12, (.42, .40, .24)), (.2, .12, (.42, .40, .24))):
        m.box((x - .15, -.33, z - .15), (x + .15, -.15, z + .15), c); m.box((x - .06, -.25, z - .155), (x + .06, -.21, z + .155), CREAM, .003)
    return m


def radio():
    m = Model(); m.box((-.14, -.5, -.32), (.14, -.06, .32), WOOD, .03)
    for sx in (-1, 1):
        m.box((sx * .13, -.42, -.27), (sx * .146, -.14, .06), CREAM, .004); m.box((sx * .13, -.24, .10), (sx * .148, -.13, .28), GLOW, .004)
        for k in range(8): m.box((sx * .144, -.41 + .035 * k, -.26), (sx * .150, -.395 + .035 * k, .05), DWOOD, .001)
        for z in (.14, .24): m.tube((sx * .14, -.35, z), (sx * .17, -.35, z), .032, .030, DARK, 12)
    m.tube((0, -.06, .22), (0, .34, .30), .006, .004, STEEL, 6); m.ball((0, .345, .301), .011, STEEL, 8, 5)
    return m


def fridge():
    m = Model(); white = np.array(WHITE); m.box((-.36, -.46, -.38), (.36, .49, .38), white, .05)
    for x in (-.28, .28):
        for z in (-.30, .30): m.tube((x, -.5, z), (x, -.45, z), .03, .03, DARK, 8)
    for sx in (-1, 1):
        m.box((sx * .35, .20, -.35), (sx * .385, .46, .35), white * 1.03); m.box((sx * .35, -.42, -.35), (sx * .385, .18, .35), white * 1.03); m.box((sx * .38, .36, -.28), (sx * .39, .40, -.10), RED, .002)
        m.box((sx * .38, .24, .24), (sx * .415, .40, .28), STEEL, .006); m.box((sx * .38, -.10, .24), (sx * .415, .14, .28), STEEL, .006)
    return m


def television():
    m = Model(); m.box((-.24, -.24, -.42), (.24, .36, .42), WOOD, .03)
    for x in (-.17, .17):
        for z in (-.30, .30): m.tube((x * 1.25, -.5, z * 1.1), (x, -.22, z), .014, .022, DWOOD, 8)
    for sx in (-1, 1):
        m.box((sx * .235, -.17, -.37), (sx * .252, .30, .20), DARK, .01); m.box((sx * .245, -.12, -.32), (sx * .262, .25, .15), (.42, .58, .62), .03); m.box((sx * .235, -.17, .24), (sx * .250, .30, .37), CREAM, .006)
        for y in (.22, .10): m.tube((sx * .24, y, .305), (sx * .275, y, .305), .030, .028, DARK, 12)
        for k in range(5): m.box((sx * .248, -.13 + .03 * k, .255), (sx * .256, -.12 + .03 * k, .355), DWOOD, .001)
        m.tube((0, .36, 0), (0, .49, sx * .20), .006, .004, STEEL, 6)
    return m


def post(heavy):
    """A ring of sandbags with an ammunition box; the guard stands inside."""
    m = Model(); rng = np.random.default_rng(5)
    for row in range(3 if heavy else 2):
        for side in range(4):
            for k in range(3):
                if side == 2 and k == 1: continue              # the way in
                a, t = side * math.pi / 2, -.32 + .32 * k + (.08 if row % 2 else 0)
                c = (.44 * math.cos(a) - t * math.sin(a), -.45 + .095 * row, .44 * math.sin(a) + t * math.cos(a))
                m.ball(c, (.07, .055, .165) if side % 2 == 0 else (.165, .055, .07), np.array(SAND) * rng.uniform(.82, 1.08), 10, 6)
    m.box((.22, -.5, -.36), (.38, -.36, -.12), GREEN); m.box((.27, -.45, -.363), (.33, -.41, -.117), CREAM, .002)
    for k in range(9 if heavy else 0): m.tube((.30, -.345, -.35 + .022 * k), (.34, -.345, -.35 + .022 * k), .008, .006, BRASS, 6)
    return m


def picture(key):
    """Models that only exist as stockpile icons."""
    m = Model()
    if key == 'meatpie':
        crust = (.82, .56, .28)
        m.tube((0, -.24, 0), (0, .02, 0), .30, .40, (.74, .48, .22), 24); m.ball((0, .0, 0), (.40, .16, .40), crust, 24, 10)
        for k in range(20): m.ball((.40 * math.cos(k * .314), .02, .40 * math.sin(k * .314)), .05, (.90, .66, .36), 8, 5)
        for k in range(4): m.box((.10 * math.cos(k * 1.571) - .02, .135, .10 * math.sin(k * 1.571) - .05), (.10 * math.cos(k * 1.571) + .02, .165, .10 * math.sin(k * 1.571) + .05), (.45, .22, .12), .005)
    elif key in ('cabbagesoup', 'fishstew'):
        soup = (.62, .70, .32) if key == 'cabbagesoup' else (.72, .36, .16)
        m.tube((0, -.30, 0), (0, .04, 0), .16, .38, (.56, .40, .28), 24, [(.97, .06, .02, (.64, .47, .33))]); m.tube((0, .03, 0), (0, .075, 0), .35, .35, soup, 24)
        for k in range(9): m.ball((.25 * math.cos(k * 2.4) * (k / 9) ** .5, .08, .25 * math.sin(k * 2.4) * (k / 9) ** .5), (.05, .03, .04), ((.80, .86, .55), (.95, .88, .78), (.88, .50, .20))[k % 3], 8, 5)
        m.tube((.10, .06, .10), (.36, .38, .16), .02, .022, WOOD, 8)
    elif key == 'berrypie':
        m.tube((0, -.22, 0), (0, -.04, 0), .30, .40, (.80, .55, .28), 24, [(.96, .08, .025, (.88, .64, .34))]); m.tube((0, -.04, 0), (0, -.02, 0), .36, .36, (.30, .16, .42), 24)
        for k in range(16): m.ball((.30 * math.cos(k * 2.4) * (k / 16) ** .5, -.005, .30 * math.sin(k * 2.4) * (k / 16) ** .5), .042, (.26, .22, .55), 8, 5)
        for d in (-.2, 0, .2): m.box((d - .025, .015, -.33), (d + .025, .04, .33), (.90, .68, .38), .006); m.box((-.33, .035, d - .025), (.33, .06, d + .025), (.90, .68, .38), .006)
    elif key == 'healingsalve':
        m.tube((0, -.34, 0), (0, .02, 0), .26, .30, (.80, .74, .62), 22, [(.12, .05, .014, (.62, .50, .36)), (.9, .05, .014, (.62, .50, .36))]); m.tube((0, .02, 0), (0, .05, 0), .27, .27, (.46, .70, .34), 22); m.ball((.03, .06, .02), (.17, .07, .15), (.56, .78, .42), 14, 7)
        m.box((-.10, -.21, .275), (.10, -.15, .30), RED, .004); m.box((-.03, -.28, .275), (.03, -.08, .30), RED, .004)
    elif key == 'smokeherbs':
        for k in range(15):
            a = k * 2.4; r = .035 * k ** .5; x, z = r * math.cos(a), r * math.sin(a); m.tube((x * .8, -.40, z * .8), (x * 1.5, .10, z * 1.5), .016, .012, (.34, .44, .18), 6); m.ball((x * 2.1, .20 + .03 * (k % 3), z * 2.1), (.055, .085, .055), ((.38, .28, .52), (.46, .36, .60), (.30, .42, .20))[k % 3], 8, 5)
        m.tube((0, -.17, 0), (0, -.08, 0), .16, .17, CREAM, 14)
    elif key == 'barleybeer':
        m.tube((0, -.36, 0), (0, .18, 0), .25, .23, (.60, .42, .24), 14, [(.14, .06, .012, IRON), (.84, .06, .012, IRON)]); m.ball((0, .22, 0), (.24, .10, .24), (.98, .96, .88), 16, 7)
        for k in range(6): m.ball((.17 * math.cos(k * 1.05), .25, .17 * math.sin(k * 1.05)), .075, (.96, .93, .84), 8, 5)
        for a, b in (((.23, .10, 0), (.40, .04, 0)), ((.40, .04, 0), (.40, -.20, 0)), ((.40, -.20, 0), (.24, -.26, 0))): m.tube(a, b, .035, .035, WOOD, 8)
    elif key == 'berrywine':
        glass = (.30, .10, .26); m.tube((0, -.42, 0), (0, .06, 0), .16, .16, glass, 18); m.tube((0, .06, 0), (0, .18, 0), .16, .06, glass, 18); m.tube((0, .18, 0), (0, .38, 0), .055, .05, glass, 12); m.tube((0, .38, 0), (0, .45, 0), .045, .045, (.70, .52, .34), 10); m.tube((0, -.24, 0), (0, -.04, 0), .165, .165, CREAM, 18)
        for k in range(5): m.ball((.26 + .06 * (k % 2), -.38 + .05 * (k // 2), .04 * k - .08), .055, (.28, .20, .56), 8, 5)
    elif key == 'clockwork':
        m.box((-.30, -.36, -.10), (.30, -.29, .16), BRASS, .01)
        for x, y, z, r, c in ((-.10, -.02, 0, .25, BRASS), (.22, .16, .06, .16, STEEL), (.20, -.16, .04, .11, COPPER)):
            m.tube((x, y, z), (x, y, z + .05), r, r, c, 22); m.tube((x, y, z + .05), (x, y, z + .09), r * .22, r * .22, DARK, 10)
            for k in range(12): a = k * math.pi / 6; m.box((x + r * math.cos(a) - .024, y + r * math.sin(a) - .024, z), (x + r * math.cos(a) + .024, y + r * math.sin(a) + .024, z + .05), c, .004)
    elif key == 'pocketwatch':
        gold = (.90, .70, .22); m.tube((0, -.08, -.05), (0, -.08, .04), .32, .32, gold, 28); m.tube((0, -.08, .04), (0, -.08, .05), .27, .27, (.96, .95, .90), 28); m.tube((0, .24, 0), (0, .33, 0), .05, .05, gold, 10); m.ball((0, .37, 0), .05, gold, 10, 6)
        for k in range(12): a = k * math.pi / 6; m.box((.23 * math.cos(a) - .012, -.08 + .23 * math.sin(a) - .012, .05), (.23 * math.cos(a) + .012, -.08 + .23 * math.sin(a) + .012, .058), BLACK, .001)
        m.tube((0, -.08, .058), (0, .09, .058), .012, .008, BLACK, 6); m.tube((0, -.08, .058), (.12, -.02, .058), .014, .010, BLACK, 6)
    elif key == 'herbaltea':
        m.tube((-.10, -.24, 0), (-.10, .06, 0), .15, .24, (.86, .84, .78), 22, [(.8, .04, .008, (.30, .48, .62))]); m.tube((-.10, .045, 0), (-.10, .065, 0), .22, .22, (.62, .40, .16), 22); m.tube((-.10, -.27, 0), (-.10, -.24, 0), .30, .33, (.86, .84, .78), 24)
        m.tube((.30, -.24, .10), (.30, -.19, .10), .13, .13, (.84, .62, .34), 16); m.tube((.33, -.19, .06), (.33, -.14, .06), .12, .12, (.88, .67, .38), 16); m.ball((-.14, .08, .05), (.05, .015, .04), (.82, .30, .50), 8, 4)
    elif key == 'barleybread':
        m.ball((0, -.08, 0), (.44, .22, .26), (.60, .36, .15), 22, 10)
        for x in (-.22, -.02, .18): m.box((x - .022, .09, -.13), (x + .022, .145, .13), (.90, .72, .44), .01)
        for k in range(14): m.ball((.36 * math.cos(k * 2.4) * (k / 14) ** .5, .13 - .10 * (k / 14), .20 * math.sin(k * 2.4) * (k / 14) ** .5), (.022, .012, .014), (.93, .82, .58), 6, 4)
    elif key == 'sandwich':
        for y, c, h, r in ((-.24, (.80, .58, .32), .08, .36), (-.15, (.42, .62, .24), .04, .39), (-.10, (.62, .28, .20), .06, .35), (-.03, (.95, .80, .36), .025, .37), (.01, (.42, .62, .24), .035, .39), (.05, (.84, .62, .35), .10, .36)): m.box((-r, y, -r * .7), (r, y + h, r * .7), c, min(.03, h * .4))
        m.tube((.08, .12, 0), (.08, .34, 0), .010, .010, WOOD, 6); m.ball((.08, .35, 0), .035, RED, 8, 5)
    elif key == 'fruitcake':
        m.tube((0, -.32, 0), (0, -.29, 0), .44, .44, WHITE, 28); m.tube((0, -.29, 0), (0, -.08, 0), .36, .36, (.74, .48, .26), 26, [(.5, .05, .008, (.97, .92, .84))]); m.tube((0, -.08, 0), (0, -.03, 0), .375, .36, (.98, .94, .88), 26)
        m.tube((0, -.03, 0), (0, .12, 0), .23, .23, (.74, .48, .26), 22); m.tube((0, .12, 0), (0, .16, 0), .245, .23, (.98, .94, .88), 22)
        for k in range(10): a = k * math.pi / 5; m.ball((.30 * math.cos(a), 0, .30 * math.sin(a)), .045, ((.30, .20, .56), (.80, .12, .18))[k % 2], 8, 5)
        for k in range(6): a = k * math.pi / 3; m.ball((.15 * math.cos(a), .19, .15 * math.sin(a)), .042, ((.80, .12, .18), (.30, .20, .56))[k % 2], 8, 5)
    elif key == 'steelpipe':
        for y, z in ((-.18, -.13), (-.18, .13), (.04, 0)): m.tube((-.40, y, z), (.40, y, z), .10, .10, STEEL, 16, [(.04, .06, .018, IRON), (.96, .06, .018, IRON)]); m.tube((.424, y, z), (.427, y, z), .07, .07, BLACK, 16); m.tube((-.427, y, z), (-.424, y, z), .07, .07, BLACK, 16)
    elif key == 'steamengine':
        m.box((-.42, -.40, -.2), (.42, -.28, .2), DARK); m.tube((-.36, -.05, 0), (.10, -.05, 0), .20, .20, GREEN, 20, [(.1, .04, .012, BRASS), (.9, .04, .012, BRASS)]); m.tube((-.24, .12, 0), (-.24, .46, 0), .05, .06, DARK, 12)
        m.tube((.28, 0, .10), (.28, 0, .16), .26, .26, RED, 24); m.tube((.28, 0, .09), (.28, 0, .18), .05, .05, BRASS, 12); m.tube((.10, -.05, .05), (.28, .12, .17), .02, .02, STEEL, 8)
    elif key == 'cement':
        m.ball((0, -.10, 0), (.34, .32, .22), (.74, .70, .60), 14, 8); m.box((-.24, -.22, .16), (.24, .06, .225), CONC, .01); m.tube((0, .18, 0), (0, .34, 0), .12, .17, (.74, .70, .60), 12)
    elif key == 'copperwire':
        for x in (-.26, .20): m.tube((x, 0, 0), (x + .06, 0, 0), .34, .34, WOOD, 22)
        m.coil((-.20, 0, 0), (.20, 0, 0), .26, 11, COPPER)
    elif key == 'lightbulb':
        m.ball((0, .12, 0), (.26, .28, .26), GLOW, 16, 10); m.tube((0, -.20, 0), (0, -.06, 0), .12, .19, GLOW, 16); m.tube((0, -.42, 0), (0, -.20, 0), .115, .12, BRASS, 16, [(q, .03, .012, STEEL) for q in (.25, .5, .75)])
    elif key == 'electricmotor':
        m.box((-.26, -.40, -.2), (.26, -.30, .2), DARK); m.tube((-.28, -.06, 0), (.24, -.06, 0), .25, .25, (.20, .34, .52), 18, [(q, .03, .02, (.16, .27, .42)) for q in (.15, .32, .5, .68, .85)]); m.tube((.24, -.06, 0), (.44, -.06, 0), .05, .05, STEEL, 12); m.box((-.10, .17, -.09), (.10, .28, .09), DARK)
    elif key == 'battery':
        m.box((-.34, -.30, -.2), (.34, .16, .2), (.16, .16, .18), .03); m.box((-.345, -.20, -.205), (.345, .02, .205), RED, .01)
        for x, c in ((-.2, BRASS), (.2, STEEL)): m.tube((x, .16, 0), (x, .28, 0), .05, .045, c, 12)
        m.box((-.06, -.12, .20), (.06, -.07, .212), WHITE, .002); m.box((-.02, -.16, .20), (.02, -.03, .212), WHITE, .002)
    elif key == 'plastic':
        for i, (c, dx) in enumerate((((.85, .25, .20), 0), ((.95, .78, .20), .05), ((.20, .55, .85), -.03), ((.30, .70, .40), .04))): m.box((-.36 + dx, -.36 + .17 * i, -.22), (.30 + dx, -.22 + .17 * i, .22), c, .03)
    elif key == 'rifleammo':
        for x, z in ((-.22, 0), (0, .08), (.22, 0)): m.tube((x, -.34, z), (x, .04, z), .062, .062, BRASS, 14); m.tube((x, .04, z), (x, .12, z), .062, .040, BRASS, 14); m.tube((x, .12, z), (x, .34, z), .040, .004, COPPER, 14)
    elif key in ('rifle', 'machinegun'):
        gun(m, (0, 0, 0), 1.0, key == 'machinegun')
        a, b = math.radians(52), math.radians(32)              # across the picture, muzzle up
        turn = np.array(((math.cos(a), 0, math.sin(a)), (0, 1, 0), (-math.sin(a), 0, math.cos(a)))); lift = np.array(((math.cos(b), -math.sin(b), 0), (math.sin(b), math.cos(b), 0), (0, 0, 1)))
        m.p = [lift @ turn @ q for q in m.p]
    elif key == 'powertools':
        yellow = (.93, .68, .10); m.tube((-.26, .16, 0), (.16, .16, 0), .13, .13, yellow, 18, [(.3, .04, .01, BLACK)]); m.tube((.16, .16, 0), (.28, .16, 0), .11, .05, DARK, 16); m.tube((.28, .16, 0), (.47, .16, 0), .022, .012, STEEL, 8)
        m.box((-.17, -.26, -.06), (-.02, .08, .06), (.18, .18, .20), .02); m.box((-.24, -.40, -.10), (.05, -.25, .10), yellow, .02)
    else:
        raise KeyError(key)
    return m


def gardenbench():
    m = Model()
    for z in (-.38, .38):
        for x in (-.14, .16): m.box((x - .03, -.5, z - .03), (x + .03, -.10, z + .03), DWOOD, .008)
        m.box((.13, -.10, z - .03), (.19, .12, z + .03), DWOOD, .008)
    for x in (-.14, -.03, .08): m.box((x - .048, -.10, -.47), (x + .048, -.065, .47), WOOD, .008)
    for y in (-.02, .075): m.box((.115, y - .035, -.47), (.14, y + .035, .47), WOOD, .008)
    return m


def flowerpot():
    m = Model(); clay = (.66, .34, .22); m.tube((0, -.5, 0), (0, -.22, 0), .13, .20, clay, 18, [(.95, .05, .02, clay)]); m.tube((0, -.222, 0), (0, -.215, 0), .18, .18, (.22, .15, .10), 18)
    for k in range(11):
        a, r = k * 2.4, .03 + .012 * k; x, z, h = r * math.cos(a), r * math.sin(a), .02 + .13 * ((k * 7) % 5) / 5
        m.tube((x * .6, -.22, z * .6), (x, h, z), .008, .006, (.25, .45, .16), 5); m.ball((x * .85, -.13 + .02 * (k % 3), z * .85), (.05, .022, .035), (.24, .42, .15), 6, 4)
        c = ((.86, .25, .28), (.95, .78, .25), (.70, .45, .85), (.95, .93, .90))[k % 4]
        for q in range(5): m.ball((x + .030 * math.cos(1.257 * q), h, z + .030 * math.sin(1.257 * q)), (.021, .010, .021), c, 6, 4)
        m.ball((x, h + .008, z), .014, YELLOW, 6, 4)
    return m


def barrel():
    m = Model(); steps = [(-.5, .23), (-.35, .275), (-.12, .30), (.12, .275), (.26, .23)]
    for (a, r), (b, q) in zip(steps, steps[1:]): m.tube((0, a, 0), (0, b, 0), r, q, WOOD, 20)
    for y, r in ((-.42, .262), (-.24, .296), (.03, .296), (.19, .262)): m.tube((0, y - .018, 0), (0, y + .018, 0), r, r, IRON, 20)
    m.tube((0, .255, 0), (0, .268, 0), .20, .20, DWOOD, 20); m.tube((.10, .268, 0), (.10, .285, 0), .025, .022, DWOOD, 10)
    return m


def streetlamp():
    m = Model(); m.box((-.12, -.5, -.12), (.12, -.43, .12), CONC, .015); m.tube((0, -.43, 0), (0, .62, 0), .045, .032, DARK, 12, [(.06, .06, .02, DARK), (.55, .03, .012, BRASS), (.97, .04, .02, BRASS)])
    m.box((-.095, .64, -.095), (.095, .90, .095), GLOW, .012)
    for x in (-.095, .095):
        for z in (-.095, .095): m.box((x - .014, .62, z - .014), (x + .014, .92, z + .014), DARK, .004)
    m.box((-.12, .61, -.12), (.12, .645, .12), DARK, .008); m.tube((0, .91, 0), (0, 1.02, 0), .17, .03, DARK, 4); m.ball((0, 1.035, 0), .025, BRASS, 8, 5)
    return m


def signpost():
    m = Model(); m.box((-.05, -.5, -.05), (.05, .62, .05), DWOOD, .012); m.tube((0, .62, 0), (0, .70, 0), .07, .01, DWOOD, 4)
    for y, sg, c in ((.44, 1, WOOD), (.26, -1, (.60, .43, .27)), (.08, 1, (.48, .33, .20))):
        m.box((.05, y - .07, -.10 * sg), (.085, y + .07, .34 * sg), c, .008)
        for a, b in ((-.07, 0), (0, .07)): m.out([(.085, y + a, .34 * sg), (.085, y + b, .34 * sg), (.085, y, .44 * sg)], c, (0, y, .3 * sg)); m.out([(.05, y + a, .34 * sg), (.05, y + b, .34 * sg), (.05, y, .44 * sg)], c, (.2, y, .3 * sg))
        for k in range(4): m.box((.086, y - .018, sg * (.0 + .07 * k)), (.089, y + .018, sg * (.04 + .07 * k)), DWOOD, .001)
    return m


def woodpile():
    m = Model()
    for row in range(5):
        for k in range(6 - row % 2):
            z = -.40 + .16 * k + .08 * (row % 2); y = -.42 + .135 * row; c = ((.50, .36, .24), (.44, .30, .19), (.55, .41, .28))[(row * 2 + k) % 3]
            m.tube((-.28, y, z), (.28, y, z), .076, .072, c, 9)
            for x in (-.282, .282): m.tube((x, y, z), (x * 1.005, y, z), .060, .060, (.80, .64, .42), 9)
    for z in (-.47, .47): m.box((-.04, -.5, z - .02), (.04, .22, z + .02), DWOOD, .008)
    return m


def scarecrow():
    m = Model(); straw = (.86, .70, .34); m.box((-.03, -.5, -.03), (.03, .62, .03), DWOOD, .008); m.box((-.025, .26, -.46), (.025, .31, .46), DWOOD, .008)
    m.tube((0, -.14, 0), (0, .32, 0), .19, .14, (.26, .38, .56), 12); m.tube((0, -.24, 0), (0, -.14, 0), .23, .18, straw, 12); m.tube((0, .02, 0), (0, .06, 0), .185, .18, (.45, .28, .14), 12)
    for sg in (-1, 1):
        m.tube((0, .285, sg * .10), (0, .27, sg * .38), .075, .062, (.26, .38, .56), 10)
        for k in range(6): m.tube((0, .27, sg * .38), (.05 * math.cos(k), .27 + .05 * math.sin(k), sg * .47), .012, .004, straw, 4)
    m.ball((0, .47, 0), (.12, .13, .12), (.82, .68, .44), 14, 9); m.tube((0, .33, 0), (0, .37, 0), .11, .10, straw, 12)
    for z in (-.045, .045): m.ball((.108, .50, z), .018, BLACK, 8, 5)
    for k in range(5): m.box((.105, .425 + .008 * abs(k - 2), -.05 + .022 * k), (.118, .435 + .008 * abs(k - 2), -.036 + .022 * k), BLACK, .001)
    m.tube((0, .555, 0), (0, .575, 0), .22, .21, (.48, .34, .18), 18); m.tube((0, .57, 0), (.02, .76, 0), .125, .03, (.48, .34, .18), 14, [(.10, .12, .008, RED)])
    return m


def marketstall():
    m = Model()
    for x in (-.36, .36):
        for z in (-.44, .44): m.box((x - .025, -.5, z - .025), (x + .025, .62 if x < 0 else .46, z + .025), DWOOD, .006)
    m.box((-.34, -.14, -.46), (.40, -.09, .46), WOOD, .008)
    for k in range(7): m.box((.37, -.5, -.455 + .131 * k), (.395, -.14, -.455 + .131 * k + .122), WOOD, .004)
    for k in range(8):
        c = RED if k % 2 else CREAM; a, b = -.50 + .125 * k, -.375 + .125 * k
        m.out([(-.42, .66, a), (-.42, .66, b), (.50, .46, b), (.50, .46, a)], c, (0, 0, 0)); m.out([(-.42, .645, a), (-.42, .645, b), (.50, .445, b), (.50, .445, a)], np.array(c) * .7, (0, 2, 0))
        m.box((.49, .37, a + .004), (.505, .46, b - .004), c, .002)
    for z, c, n in ((-.30, RED, 9), (0, (.40, .60, .22), 9), (.30, (.92, .66, .22), 9)):
        m.box((-.16, -.09, z - .13), (.30, -.02, z + .13), (.62, .46, .28), .008)
        for k in range(n): m.ball((-.08 + .15 * (k % 3), .0, z - .08 + .08 * (k // 3)), .045, c, 8, 5)
    return m


def trophy():
    m = Model(); m.box((-.18, -.5, -.18), (.18, -.40, .18), DWOOD, .015); m.box((-.13, -.40, -.13), (.13, -.31, .13), WOOD, .012); m.box((.131, -.385, -.07), (.138, -.325, .07), BRASS, .002)
    gold = (.90, .70, .22); m.tube((0, -.31, 0), (0, -.27, 0), .09, .05, gold, 18); m.tube((0, -.27, 0), (0, -.12, 0), .028, .028, gold, 12, [(.5, .03, .022, gold)])
    m.tube((0, -.12, 0), (0, .02, 0), .05, .155, gold, 20); m.tube((0, .02, 0), (0, .16, 0), .155, .17, gold, 20, [(.95, .02, .012, gold)]); m.tube((0, .161, 0), (0, .164, 0), .15, .15, (.45, .32, .08), 20)
    for sg in (-1, 1):
        q = [(0, .12, sg * .165), (0, .13, sg * .24), (0, .05, sg * .26), (0, -.04, sg * .20), (0, -.06, sg * .11)]
        for a, b in zip(q, q[1:]): m.tube(a, b, .016, .016, gold, 8)
    m.ball((.165, .08, 0), (.02, .045, .04), (.42, .58, .36), 10, 7)
    for z in (-.016, .016): m.ball((.183, .09, z), .008, RED, 6, 4)
    return m


def wonderwell():
    m = Model(); stone = ((.58, .57, .54), (.50, .50, .48), (.64, .62, .57))
    for row in range(4):
        for k in range(12):
            a = (k + .5 * (row % 2)) * math.pi / 6; x, z = .37 * math.cos(a), .37 * math.sin(a); m.ball((x, -.44 + .115 * row, z), (.10, .062, .10), stone[(row + k) % 3], 8, 5)
    m.tube((0, -.5, 0), (0, -.16, 0), .31, .31, (.14, .26, .36), 20); m.tube((0, -.16, 0), (0, -.15, 0), .30, .30, (.30, .58, .74), 20)
    for z in (-.40, .40): m.box((-.04, -.05, z - .035), (.04, .72, z + .035), DWOOD, .01)
    m.tube((0, .48, -.42), (0, .48, .42), .045, .045, WOOD, 12); m.coil((0, .48, -.16), (0, .48, .16), .052, 8, (.80, .70, .48)); m.tube((0, .48, 0), (0, .16, 0), .010, .010, (.80, .70, .48), 6); m.tube((0, .02, 0), (0, .16, 0), .07, .09, WOOD, 12, [(.2, .02, .006, IRON), (.8, .02, .006, IRON)])
    for sg in (-1, 1):
        for k in range(4):
            a, b = .46 - .115 * k, .46 - .115 * (k + 1); ya, yb = .66 + .095 * k, .66 + .095 * (k + 1); c = np.array((.62, .24, .18)) * (1 + .07 * (k % 2))
            m.out([(sg * a, ya, -.50), (sg * a, ya, .50), (sg * b, yb + .02, .50), (sg * b, yb + .02, -.50)], c, (0, 0, 0)); m.out([(sg * a, ya - .02, -.50), (sg * a, ya - .02, .50), (sg * b, yb, .50), (sg * b, yb, -.50)], c * .6, (0, 3, 0))
    m.tube((0, 1.06, -.50), (0, 1.06, .50), .03, .03, (.48, .18, .14), 8)
    return m


def wonderfountain():
    m = Model(); pale = (.74, .72, .68); water = (.42, .70, .84); m.tube((0, -.5, 0), (0, -.42, 0), .48, .48, pale, 8); m.tube((0, -.42, 0), (0, -.20, 0), .44, .46, pale, 24, [(.95, .05, .02, (.82, .80, .76))]); m.tube((0, -.20, 0), (0, -.185, 0), .41, .41, water, 24)
    m.tube((0, -.20, 0), (0, .16, 0), .075, .055, COPPER, 14, [(.15, .05, .03, COPPER), (.85, .05, .02, COPPER)]); m.tube((0, .16, 0), (0, .25, 0), .07, .27, COPPER, 24); m.tube((0, .25, 0), (0, .262, 0), .25, .25, water, 24)
    m.tube((0, .25, 0), (0, .50, 0), .04, .03, COPPER, 12); m.tube((0, .50, 0), (0, .56, 0), .04, .14, COPPER, 20); m.tube((0, .56, 0), (0, .57, 0), .13, .13, water, 20); m.ball((0, .66, 0), (.055, .09, .055), BRASS, 12, 8)
    for k in range(8):
        a = k * math.pi / 4; c, s = math.cos(a), math.sin(a)
        for r0, y0, r1, y1 in ((.26, .25, .31, .18), (.31, .18, .335, .02), (.335, .02, .34, -.19), (.135, .56, .17, .50), (.17, .50, .185, .26)): m.tube((r0 * c, y0, r0 * s), (r1 * c, y1, r1 * s), .011, .009, (.72, .88, .95), 5)
    return m


def wonderstatue():
    m = Model(); gold, deep = (.93, .72, .22), (.78, .56, .14); m.box((-.32, -.5, -.32), (.32, -.40, .32), (.46, .45, .44), .015); m.box((-.26, -.40, -.26), (.26, -.05, .26), (.60, .59, .56), .02); m.box((-.30, -.05, -.30), (.30, .02, .30), (.68, .66, .62), .015); m.box((.261, -.30, -.15), (.268, -.15, .15), gold, .002)
    for z in (-.07, .07): m.tube((0, .02, z), (0, .34, z * .9), .062, .075, deep, 12); m.box((-.06, .02, z - .05), (.11, .07, z + .05), deep, .015)
    m.tube((0, .32, 0), (0, .44, 0), .15, .125, gold, 16); m.tube((0, .44, 0), (0, .70, 0), .125, .165, gold, 16, [(.04, .05, .012, deep)]); m.ball((0, .70, 0), (.13, .06, .18), gold, 14, 8); m.tube((0, .74, 0), (0, .80, 0), .05, .05, gold, 10)
    m.ball((0, .885, 0), (.095, .11, .09), gold, 14, 9); m.ball((.095, .87, 0), .018, gold, 6, 4); m.tube((0, .95, 0), (0, .965, 0), .17, .16, deep, 18); m.tube((0, .965, 0), (0, 1.05, 0), .10, .085, deep, 16)
    m.tube((0, .70, -.17), (.12, .52, -.22), .05, .042, gold, 10); m.tube((.12, .52, -.22), (.22, .62, -.16), .042, .036, gold, 10); m.tube((.22, .64, -.22), (.22, .64, -.02), .03, .03, CREAM, 10)
    m.tube((0, .70, .17), (.16, .84, .24), .05, .042, gold, 10); m.tube((.16, .84, .24), (.34, .96, .24), .042, .032, gold, 10); m.ball((.37, .98, .24), .035, gold, 8, 6)
    return m


def wonderclock():
    m = Model(); m.box((-.30, -.5, -.30), (.30, -.38, .30), DARK, .015); m.box((-.23, -.38, -.23), (.23, .62, .23), STEEL, .02)
    for x in (-.23, .23):
        for z in (-.23, .23): m.box((x - .035, -.38, z - .035), (x + .035, .66, z + .035), DARK, .008)
    for y in (-.02, .60): m.box((-.265, y, -.265), (.265, y + .05, .265), BRASS, .008)
    for axis in range(2):
        for sg in (-1, 1):
            def at(d, u, v): return (sg * d, v, u) if axis == 0 else (u, v, sg * d)
            m.tube(at(.225, 0, .32), at(.25, 0, .32), .20, .20, BRASS, 28); m.tube(at(.25, 0, .32), at(.256, 0, .32), .175, .175, WHITE, 28)
            for k in range(12): a = k * math.pi / 6; m.ball(at(.258, .15 * math.sin(a), .32 + .15 * math.cos(a)), .011 if k % 3 else .018, BLACK, 6, 4)
            m.tube(at(.262, 0, .32), at(.262, .07, .40), .010, .006, BLACK, 6); m.tube(at(.266, 0, .32), at(.266, -.10, .42), .008, .004, BLACK, 6); m.ball(at(.264, 0, .32), .016, BRASS, 8, 5)
            m.box(at(.228, -.12, -.32), at(.236, .12, -.08), GLOW, .003)
    for x, z, r in ((.245, -.04, .07), (.245, .06, .045)): m.tube((x, -.20, z), (x + .015, -.20, z), r, r, BRASS, 14); m.tube((x + .015, -.20, z), (x + .022, -.20, z), r * .3, r * .3, DARK, 10)
    m.tube((0, .65, 0), (0, 1.05, 0), .36, .03, (.24, .36, .34), 4); m.ball((0, 1.08, 0), .035, BRASS, 10, 6); m.tube((0, 1.08, 0), (0, 1.22, 0), .010, .004, BRASS, 6)
    return m


def autocrossbow():
    m = Model()
    for k in range(3):
        a = k * 2.094 + 1.047; m.tube((.34 * math.cos(a), -.5, .34 * math.sin(a)), (0, .02, 0), .035, .045, DWOOD, 8)
    m.tube((0, -.02, 0), (0, .08, 0), .13, .13, IRON, 16); m.box((-.36, .10, -.055), (.40, .19, .055), WOOD, .012); m.box((-.36, .19, -.018), (.38, .20, .018), STEEL, .002)
    q = [(.30, .15, 0), (.27, .15, .18), (.18, .15, .34), (.04, .15, .45)]
    for sg in (-1, 1):
        p = [(x, y, z * sg) for x, y, z in q]
        for a, b, r in zip(p, p[1:], (.032, .027, .021)): m.tube(a, b, r, r - .005, COPPER, 8)
        m.tube(p[-1], (-.16, .165, 0), .006, .006, CREAM, 5)
    m.tube((-.16, .215, 0), (.42, .215, 0), .010, .010, (.72, .56, .36), 6); m.tube((.42, .215, 0), (.50, .215, 0), .026, .002, COPPER, 6)
    m.box((-.30, .20, -.09), (-.06, .34, .09), DWOOD, .012); m.box((-.31, .33, -.10), (-.05, .355, .10), IRON, .006)
    for sg in (-1, 1): m.tube((-.22, .13, sg * .05), (-.22, .13, sg * .12), .085, .085, BRASS, 14); m.tube((-.22, .13, sg * .12), (-.22, .13, sg * .135), .03, .03, DARK, 8)
    return m


def infirmary():
    m = Model(); cloth, red = (.90, .88, .82), (.74, .12, .12)
    for z in (-.46, .46):
        for x in (-.30, .30): m.box((x - .025, -.5, z - .025), (x + .025, .50 if x < 0 else -.16, z + .025), DWOOD, .006)
    m.box((-.31, -.24, -.47), (.31, -.18, .47), WOOD, .008); m.box((-.28, -.18, -.44), (.28, -.08, .44), cloth, .03); m.box((-.24, -.09, -.43), (.24, -.01, -.22), (.96, .95, .92), .03); m.box((-.285, -.175, -.05), (.285, -.07, .44), (.42, .56, .62), .025)
    m.box((-.315, -.02, -.44), (-.295, .48, .44), cloth, .006); m.box((-.294, .13, -.05), (-.286, .41, .05), red, .002); m.box((-.294, .22, -.14), (-.286, .32, .14), red, .002); m.box((-.33, .48, -.48), (-.28, .53, .48), DWOOD, .008)
    return m


def weaponrack():
    m = Model()
    for z in (-.42, .42): m.box((-.04, -.5, z - .03), (.04, .46, z + .03), DWOOD, .01); m.box((-.17, -.5, z - .035), (.17, -.44, z + .035), DWOOD, .01)
    for y in (-.26, .26): m.box((-.03, y - .03, -.42), (.03, y + .03, .42), WOOD, .008)
    for k, z in enumerate((-.28, -.10)):
        m.box((.035, -.30, z - .022), (.052, .30, z + .022), STEEL, .004); m.out([(.035, .30, z - .022), (.035, .30, z + .022), (.044, .40, z)], STEEL, (0, .2, z)); m.box((.02, -.33, z - .075), (.066, -.29, z + .075), BRASS, .006); m.tube((.043, -.45, z), (.043, -.33, z), .020, .020, (.30, .18, .12), 8); m.ball((.043, -.46, z), .028, BRASS, 8, 5)
    m.tube((.05, -.44, .10), (.05, .40, .10), .016, .016, WOOD, 8); m.tube((.05, .40, .10), (.05, .54, .10), .036, .002, STEEL, 6)
    m.tube((.035, .02, .28), (.07, .02, .28), .155, .145, RED, 20); m.tube((.068, .02, .28), (.095, .02, .28), .05, .035, BRASS, 12); m.tube((.034, .02, .28), (.06, .02, .28), .165, .165, IRON, 20)
    return m


def toolcart():
    m = Model(); m.box((-.24, -.22, -.40), (.24, -.17, .34), WOOD, .008)
    for x in (-.24, .24): m.box((x - .018, -.17, -.40), (x + .018, .04, .34), WOOD, .006)
    for z in (-.40, .34): m.box((-.24, -.17, z - .018), (.24, .04, z + .018), WOOD, .006)
    for x in (-.28, .28):
        m.tube((x - .022, -.30, -.14), (x + .022, -.30, -.14), .20, .20, DWOOD, 18); m.tube((x - .030, -.30, -.14), (x + .030, -.30, -.14), .045, .045, IRON, 10)
        m.box((x * .72 - .02, -.5, .24), (x * .72 + .02, -.20, .28), DWOOD, .006); m.tube((x * .72, -.16, .34), (x * .72, -.04, .49), .020, .018, DWOOD, 8)
    m.tube((-.12, -.12, -.28), (-.14, .28, -.22), .018, .018, WOOD, 8); m.box((-.22, .24, -.26), (-.05, .32, -.17), STEEL, .012)
    m.tube((.10, -.12, -.10), (.13, .30, -.06), .018, .018, WOOD, 8); m.box((.05, .22, -.075), (.24, .34, -.05), STEEL, .006)
    m.box((-.17, -.16, .02), (.16, .02, .26), RED, .015); m.box((-.175, -.05, .015), (.165, -.03, .265), IRON, .003); m.tube((-.07, .06, .14), (.06, .06, .14), .014, .014, IRON, 8)
    for x in (-.07, .06): m.tube((x, .01, .14), (x, .06, .14), .010, .010, IRON, 6)
    m.box((-.02, -.10, -.36), (.20, .10, -.30), (.60, .43, .27), .004)
    for k in range(6): m.box((-.02 + .037 * k, .10, -.345), (.002 + .037 * k, .125, -.315), STEEL, .001)
    return m


def travelstone():
    m = Model(); rock, blue = (.48, .49, .52), (.45, .85, 1.0); m.tube((0, -.5, 0), (0, -.42, 0), .34, .31, (.40, .40, .42), 10); m.tube((0, -.42, 0), (0, .36, 0), .23, .16, rock, 6); m.tube((0, .36, 0), (0, .52, 0), .16, .03, rock, 6)
    for k in range(6):
        a = k * math.pi / 3 + math.pi / 6; c, s = math.cos(a), math.sin(a); t = np.array((-s, 0, c))
        for y, w, h in ((-.24, .045, .012), (-.06, .012, .07), (.08, .035, .012), (.20, .010, .05)):
            r = (.23 - .07 * (y + .42) / .78) * .872; o = np.array((r * c, y, r * s)); n = np.array((c, 0, s)) * .006
            m.out([o + n - t * w - (0, h, 0), o + n + t * w - (0, h, 0), o + n + t * w + (0, h, 0), o + n - t * w + (0, h, 0)], blue, (0, y, 0))
    for k in range(5): a = k * 1.257; m.ball((.30 * math.cos(a), -.40, .30 * math.sin(a)), (.05, .04, .05), blue if k % 2 else rock, 8, 5)
    m.ball((0, .60, 0), (.045, .075, .045), blue, 6, 4)
    return m


def bakehouse():
    m = Model(); bench(m, (.72, .54, .34), DWOOD); brick, dough = (.62, .34, .24), (.93, .85, .68)
    m.box((-.34, TOP, .10), (.34, .16, .48), CONC, .01); m.ball((0, .16, .29), (.33, .30, .19), brick, 18, 10); m.tube((0, .40, .33), (0, .62, .33), .07, .065, brick, 12, [(.92, .05, .014, DARK)])   # domed oven, open to both sides
    for sx in (-1, 1): m.box((sx * .24, .17, .20), (sx * .335, .32, .38), BLACK, .02); m.box((sx * .30, .17, .22), (sx * .34, .20, .36), (1.0, .52, .14), .01); m.box((sx * .325, .31, .18), (sx * .35, .35, .40), CONC, .008)
    m.ball((-.05, .115, -.06), (.13, .05, .11), dough, 14, 7); m.tube((.24, .108, -.20), (.24, .108, .02), .026, .026, WOOD, 10)
    for z in (-.42, -.31): m.ball((-.18, .125, z), (.12, .052, .05), (.66, .40, .18), 12, 6); m.ball((.14, .125, z), (.12, .052, .05), (.72, .46, .22), 12, 6)
    m.ball((.05, -.22, -.18), (.17, .13, .15), CREAM, 12, 7); m.ball((-.12, -.23, .18), (.16, .12, .15), (.84, .78, .62), 12, 7)
    return m


def brewery():
    m = Model(); bench(m, WOOD, DWOOD, IRON); hoop = lambda t: (t, .03, .010, BRASS)
    m.tube((0, TOP, .24), (0, .44, .24), .20, .20, COPPER, 22, [hoop(.08), hoop(.92)]); m.tube((0, .44, .24), (0, .62, .24), .20, .05, COPPER, 22); m.tube((0, .62, .24), (0, .80, .24), .045, .04, COPPER, 12)      # copper kettle
    for a, b in (((0, .76, .24), (0, .76, -.02)), ((0, .76, -.02), (0, .42, -.16))): m.tube(a, b, .026, .026, COPPER, 10)
    m.tube((-.24, .28, -.30), (.24, .28, -.30), .15, .15, WOOD, 16, [(q, .035, .010, IRON) for q in (.12, .88)]); m.box((-.20, TOP, -.42), (-.13, .19, -.18), DWOOD); m.box((.13, TOP, -.42), (.20, .19, -.18), DWOOD)
    for sx in (-1, 1): m.tube((sx * .24, .24, -.30), (sx * .31, .24, -.30), .016, .016, BRASS, 8); m.tube((sx * .20, .24, .24), (sx * .25, .24, .24), .035, .035, BRASS, 10); m.tube((sx * .33, TOP, -.12), (sx * .33, .19, -.12), .045, .04, (.72, .52, .30), 10); m.ball((sx * .33, .195, -.12), (.043, .02, .043), WHITE, 8, 5)
    for z in (-.26, .02, .28): m.ball((0, -.24, z), (.17, .11, .12), (.80, .66, .36), 10, 6)
    return m


def herbalisttable():
    m = Model(); bench(m, (.60, .46, .30), GREEN)
    for z in (-.45, .45): m.box((-.03, TOP, z - .025), (.03, .72, z + .025), DWOOD)
    m.tube((0, .69, -.46), (0, .69, .46), .022, .022, WOOD, 8)
    for k in range(7):                                                                                                                   # herbs hung to dry
        z = -.36 + .12 * k; c = ((.34, .48, .20), (.52, .34, .60), (.78, .30, .46), (.44, .54, .24))[k % 4]; m.tube((0, .67, z), (0, .60, z), .014, .022, CREAM, 6); m.tube((0, .61, z), (0, .44, z), .022, .058, (.32, .42, .18), 8); m.ball((0, .43, z), (.062, .05, .058), c, 9, 6)
    m.tube((-.08, TOP, .02), (-.08, .19, .02), .06, .10, (.70, .68, .64), 16); m.tube((-.08, .16, .02), (.03, .33, -.02), .022, .016, (.82, .80, .76), 8)
    for x, z, c in ((.28, -.36, (.46, .70, .34)), (.28, -.22, (.82, .62, .24)), (-.28, .36, (.36, .52, .70)), (-.28, .22, (.70, .34, .40))): m.tube((x, TOP, z), (x, .22, z), .05, .05, c, 12); m.tube((x, .22, z), (x, .25, z), .04, .04, (.66, .50, .32), 10)
    m.tube((.12, TOP, .30), (.12, .15, .30), .08, .13, (.62, .42, .26), 16); m.ball((.12, .16, .30), (.11, .03, .11), (.36, .54, .22), 12, 5); m.box((-.12, -.33, -.32), (.16, -.14, .02), WOOD); m.tube((0, -.33, .22), (0, -.10, .22), .12, .15, (.64, .44, .28), 14)
    return m


def clockface(m, x, y, z, r, sg):
    m.tube((x, y, z), (x + sg * .012, y, z), r, r, BRASS, 22); m.tube((x + sg * .012, y, z), (x + sg * .018, y, z), r * .86, r * .86, (.96, .94, .87), 22)
    for k in range(12): a = k * math.pi / 6; m.box((x + sg * .018, y + r * .72 * math.sin(a) - r * .04, z + r * .72 * math.cos(a) - r * .04), (x + sg * .023, y + r * .72 * math.sin(a) + r * .04, z + r * .72 * math.cos(a) + r * .04), BLACK, .001)
    m.tube((x + sg * .022, y, z), (x + sg * .022, y + r * .60, z + r * .10), r * .045, r * .03, BLACK, 6); m.tube((x + sg * .022, y, z), (x + sg * .022, y + r * .12, z - r * .42), r * .055, r * .04, BLACK, 6)


def clockbench():
    m = Model(); bench(m, DWOOD, (.40, .27, .16)); m.box((-.07, TOP, .10), (.07, .56, .46), WOOD, .012); m.box((-.09, .55, .08), (.09, .59, .48), DWOOD, .008); m.tube((0, .59, .28), (0, .70, .28), .10, .02, DWOOD, 4)
    for sg in (-1, 1): clockface(m, sg * .07, .41, .28, .115, sg); m.box((sg * .07, .13, .18), (sg * .078, .27, .38), (.30, .20, .12), .003); m.tube((sg * .082, .27, .28), (sg * .082, .19, .28), .006, .006, BRASS, 6); m.tube((sg * .078, .18, .28), (sg * .088, .18, .28), .030, .030, BRASS, 14)
    m.box((-.20, TOP, -.20), (.20, TOP + .012, .06), GREEN, .003)
    for x, z, r, c in ((-.10, -.10, .07, BRASS), (.03, -.02, .05, STEEL), (.12, -.13, .04, COPPER)):
        m.tube((x, TOP + .012, z), (x, TOP + .026, z), r, r, c, 16); m.tube((x, TOP + .026, z), (x, TOP + .04, z), r * .25, r * .25, DARK, 8)
        for k in range(10): a = k * math.pi / 5; m.box((x + r * math.cos(a) - .008, TOP + .012, z + r * math.sin(a) - .008), (x + r * math.cos(a) + .008, TOP + .026, z + r * math.sin(a) + .008), c, .002)
    m.tube((0, TOP, -.38), (0, TOP + .02, -.38), .09, .09, IRON, 14); m.tube((0, TOP + .02, -.38), (0, .36, -.38), .012, .012, BRASS, 8); m.tube((0, .36, -.38), (0, .40, -.24), .012, .012, BRASS, 8); m.tube((0, .40, -.24), (0, .33, -.21), .03, .09, BRASS, 14)
    for z in (-.30, 0, .30): m.box((-.16, -.33, z - .10), (.16, -.20, z + .10), WOOD, .01); m.tube((.16, -.26, z), (.18, -.26, z), .014, .014, BRASS, 8); m.tube((-.18, -.26, z), (-.16, -.26, z), .014, .014, BRASS, 8)
    return m


def ballista():
    m = Model()
    for x in (-.30, .30): m.tube((x, -.5, -.30), (x * .2, -.04, 0), .045, .045, DWOOD, 8); m.tube((x, -.5, .30), (x * .2, -.04, 0), .045, .045, DWOOD, 8)
    m.box((-.32, -.42, -.03), (.32, -.36, .03), WOOD); m.tube((0, -.08, 0), (0, .04, 0), .16, .16, IRON, 18, [(.5, .03, .014, BRASS)]); m.box((-.46, .05, -.07), (.46, .15, .07), WOOD, .014); m.box((-.44, .15, -.022), (.46, .165, .022), STEEL, .003)
    for sg in (-1, 1):
        m.box((.20, -.02, sg * .10), (.32, .32, sg * .20), DWOOD, .012); m.tube((.26, -.04, sg * .15), (.26, .34, sg * .15), .040, .040, (.82, .72, .52), 12, [(.04, .04, .014, IRON), (.96, .04, .014, IRON)])          # twisted rope springs
        m.tube((.26, .16, sg * .15), (.10, .165, sg * .46), .034, .022, WOOD, 8); m.tube((.10, .165, sg * .455), (-.24, .18, 0), .008, .008, CREAM, 5); m.tube((-.32, .10, sg * .07), (-.32, .10, sg * .15), .10, .10, BRASS, 16)
        for k in range(8): a = k * math.pi / 4; m.box((-.32 + .10 * math.cos(a) - .014, .10 + .10 * math.sin(a) - .014, sg * .115), (-.32 + .10 * math.cos(a) + .014, .10 + .10 * math.sin(a) + .014, sg * .15), BRASS, .003)
    m.box((.20, .32, -.21), (.32, .37, .21), IRON, .01); m.tube((-.24, .185, 0), (.46, .185, 0), .016, .016, WOOD, 8); m.tube((.46, .185, 0), (.58, .185, 0), .036, .002, STEEL, 8)
    for a in (0, 2.094, 4.189): m.box((-.24, .185 + .035 * math.cos(a) - .012, .035 * math.sin(a) - .012), (-.12, .185 + .035 * math.cos(a) + .012, .035 * math.sin(a) + .012), RED, .002)
    return m


def teslacoil():
    m = Model(); m.box((-.30, -.5, -.30), (.30, -.38, .30), DARK, .02); m.box((-.24, -.38, -.24), (.24, -.22, .24), STEEL, .015)
    for sg in (-1, 1): m.box((sg * .24, -.34, -.08), (sg * .252, -.26, .08), YELLOW, .002)
    for x in (-.20, .20):
        for z in (-.20, .20): m.tube((x, -.22, z), (x, -.10, z), .035, .025, CREAM, 10, [(.3, .02, .012, CREAM), (.7, .02, .012, CREAM)])
    m.tube((0, -.22, 0), (0, -.14, 0), .19, .19, COPPER, 24, [(q, .012, .012, COPPER) for q in (.15, .5, .85)]); m.coil((0, -.12, 0), (0, .48, 0), .095, 16, COPPER); m.tube((0, .48, 0), (0, .56, 0), .05, .04, CREAM, 12)
    for k in range(16):                                                                                                                  # the ring on top
        a, b = k * math.pi / 8, (k + 1) * math.pi / 8; m.tube((.20 * math.cos(a), .62, .20 * math.sin(a)), (.20 * math.cos(b), .62, .20 * math.sin(b)), .07, .07, STEEL, 10)
    m.tube((0, .57, 0), (0, .66, 0), .16, .16, STEEL, 18); m.ball((0, .74, 0), .065, (.72, .88, 1.0), 12, 8)
    for q in ([(.24, .66, .06), (.32, .74, .10), (.30, .80, .16), (.40, .88, .18)], [(-.22, .66, -.10), (-.30, .76, -.12), (-.27, .82, -.20), (-.36, .92, -.24)]):
        for a, b in zip(q, q[1:]): m.tube(a, b, .010, .006, (.70, .88, 1.0), 5)
    return m


def smokebrazier():
    m = Model()
    for k in range(3): a = k * 2.094; m.tube((.24 * math.cos(a), -.5, .24 * math.sin(a)), (.13 * math.cos(a), -.10, .13 * math.sin(a)), .020, .020, IRON, 8)
    m.tube((0, -.34, 0), (0, -.32, 0), .17, .17, IRON, 16); m.tube((0, -.14, 0), (0, .04, 0), .12, .24, (.30, .30, .32), 18, [(.96, .05, .014, IRON)])
    for k in range(9): a = k * 2.4; r = .062 * k ** .5; m.ball((r * math.cos(a), .05, r * math.sin(a)), .048, ((.95, .42, .10), (.18, .15, .13), (1.0, .66, .20))[k % 3], 7, 5)
    for k in range(5): a = k * 1.26 + .5; m.tube((.12 * math.cos(a), .06, .12 * math.sin(a)), (.05 * math.cos(a + 1), .22, .05 * math.sin(a + 1)), .016, .010, (.36, .46, .22), 6)
    for y, r, c, dx in ((.24, .065, .50, .01), (.35, .085, .58, .05), (.48, .105, .66, .02), (.63, .12, .74, .09)): m.ball((dx, y, dx * .6 - .02), (r, r * .8, r), (c, c, c * 1.03), 10, 7)
    return m


def tavern():
    m = Model(); m.box((-.30, -.5, -.48), (.30, .02, .48), DWOOD, .012); m.box((-.36, .02, -.5), (.36, .08, .5), WOOD, .012)
    for sg in (-1, 1):
        for z in (-.32, 0, .32): m.box((sg * .30, -.40, z - .13), (sg * .312, -.08, z + .13), WOOD, .006)
        m.tube((sg * .27, .08, sg * .44), (sg * .27, .92, sg * .44), .028, .028, DWOOD, 8); m.tube((-sg * .27, .08, sg * .44), (-sg * .27, .92, sg * .44), .028, .028, DWOOD, 8)
    for k in range(5): z = -.4 + .2 * k; c = ((.66, .16, .14), CREAM)[k % 2]; m.box((-.42, .92, z - .1), (0, .97, z + .1), c, .008); m.box((0, .92, z - .1), (.42, .97, z + .1), c, .008); m.box((-.44, .84, z - .09), (-.415, .95, z + .09), c, .006); m.box((.415, .84, z - .09), (.44, .95, z + .09), c, .006)
    for z in (-.26, .26):
        m.tube((-.17, .25, z), (.17, .25, z), .135, .135, WOOD, 16, [(q, .03, .010, IRON) for q in (.12, .88)]); m.box((-.12, .08, z - .12), (.12, .15, z + .12), DWOOD, .01)
        for sg in (-1, 1): m.tube((sg * .17, .20, z), (sg * .23, .20, z), .015, .015, BRASS, 8)
    for x, z in ((.26, .02), (.24, -.09), (-.26, -.02), (-.24, .10)): m.tube((x, .08, z), (x, .18, z), .042, .038, (.72, .52, .30), 10); m.ball((x, .185, z), (.041, .022, .041), WHITE, 8, 5)
    m.tube((0, .92, 0), (0, .80, 0), .008, .008, IRON, 6); m.box((-.05, .66, -.05), (.05, .80, .05), GLOW, .01); m.box((-.06, .79, -.06), (.06, .82, .06), DARK, .006)
    return m


def noticeboard():
    m = Model(); cork = (.70, .52, .32)
    for z in (-.40, .40): m.box((-.035, -.5, z - .035), (.035, .52, z + .035), DWOOD, .008)
    m.box((-.025, -.14, -.40), (.025, .42, .40), cork, .004)
    for y in (-.17, .40): m.box((-.045, y, -.44), (.045, y + .05, .44), WOOD, .008)
    m.box((-.15, .50, -.50), (0, .54, .50), DWOOD, .008); m.box((0, .50, -.50), (.15, .54, .50), DWOOD, .008); m.box((-.05, .54, -.50), (.05, .57, .50), DWOOD, .008)
    for sg in (-1, 1):
        for y, z, h, w, c in ((.12, -.24, .20, .15, CREAM), (.20, .02, .15, .19, (.95, .92, .82)), (.08, .26, .24, .16, CREAM), (-.09, -.08, .13, .22, (.96, .86, .60)), (-.10, -.30, .16, .12, (.90, .88, .80))):
            m.box((sg * .026, y, z - w / 2), (sg * .031, y + h, z + w / 2), c, .001); m.ball((sg * .034, y + h - .02, z), .014, RED, 7, 5)
            for k in range(3): m.box((sg * .031, y + h - .055 - .03 * k, z - w * .36), (sg * .033, y + h - .047 - .03 * k, z + w * (.36 - .12 * (k == 2))), (.30, .26, .22), .0005)
    return m


def grandclock():
    m = Model(); case = (.42, .24, .13); m.box((-.17, -.5, -.23), (.17, -.38, .23), DWOOD, .012); m.box((-.12, -.38, -.17), (.12, .36, .17), case, .012); m.box((-.15, .36, -.21), (.15, .80, .21), case, .014); m.box((-.17, .80, -.24), (.17, .85, .24), DWOOD, .010)
    m.tube((0, .85, -.10), (0, .97, 0), .035, .03, DWOOD, 8); m.tube((0, .85, .10), (0, .97, 0), .035, .03, DWOOD, 8); m.ball((0, .98, 0), .045, BRASS, 10, 7)
    for sg in (-1, 1):
        clockface(m, sg * .15, .58, 0, .165, sg); m.box((sg * .12, -.28, -.11), (sg * .127, .28, .11), (.16, .12, .10), .004); m.tube((sg * .132, .28, 0), (sg * .132, -.08, .03), .007, .007, BRASS, 6); m.tube((sg * .127, -.12, .033), (sg * .142, -.12, .033), .055, .055, BRASS, 18)
        for z in (-.07, .08): m.tube((sg * .134, .28, z), (sg * .134, .06, z), .004, .004, BRASS, 5); m.tube((sg * .134, .06, z), (sg * .134, -.04, z), .018, .018, BRASS, 8)
    return m


STATIONS = {'bakehouse': bakehouse, 'brewery': brewery, 'herbalisttable': herbalisttable, 'clockbench': clockbench, 'ballista': ballista, 'teslacoil': teslacoil, 'smokebrazier': smokebrazier, 'tavern': tavern, 'noticeboard': noticeboard, 'grandclock': grandclock, 'autocrossbow': autocrossbow, 'infirmary': infirmary, 'weaponrack': weaponrack, 'toolcart': toolcart, 'travelstone': travelstone, 'signpost': signpost, 'woodpile': woodpile, 'scarecrow': scarecrow, 'marketstall': marketstall, 'trophy': trophy, 'wonderwell': wonderwell, 'wonderfountain': wonderfountain, 'wonderstatue': wonderstatue, 'wonderclock': wonderclock, 'gardenbench': gardenbench, 'flowerpot': flowerpot, 'barrel': barrel, 'streetlamp': streetlamp, 'machineshop': machineshop, 'concretemixer': concretemixer, 'electricshop': electricshop, 'chemlab': chemlab, 'armoury': armoury, 'radio': radio, 'fridge': fridge, 'television': television,
            'rifleman': lambda: post(False), 'gunner': lambda: post(True)}


def icon(m, path, badge=None, size=64):
    """Small shaded picture on black, like the game's own icons."""
    from PIL import Image, ImageDraw
    n = size * 4; p = np.array(m.p); a, e = math.radians(38), math.radians(24)
    Ry = np.array(((math.cos(a), 0, math.sin(a)), (0, 1, 0), (-math.sin(a), 0, math.cos(a)))); Rx = np.array(((1, 0, 0), (0, math.cos(e), -math.sin(e)), (0, math.sin(e), math.cos(e))))
    q = p @ Ry.T @ Rx.T
    lo, hi = q[:, :2].min(0), q[:, :2].max(0); xy = (q[:, :2] - (lo + hi) / 2) * (n * .92 / (hi - lo).max()); xy[:, 1] *= -1; xy += n / 2
    im, depth = np.zeros((n, n, 3)), np.full((n, n), -1e9)
    light = np.array((-.35, .75, .56)); light /= np.linalg.norm(light)
    for f in m.f:
        for i in range(1, len(f) - 1):
            t = [f[0], f[i], f[i + 1]]; N = np.cross(q[t[1]] - q[t[0]], q[t[2]] - q[t[0]]); L = np.linalg.norm(N)
            if L < 1e-12 or N[2] <= 0: continue
            A, B, C = xy[t]
            x0, y0 = np.floor(np.minimum(np.minimum(A, B), C)).astype(int).clip(0, n - 1); x1, y1 = np.ceil(np.maximum(np.maximum(A, B), C)).astype(int).clip(0, n - 1)
            D = (B[1] - C[1]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[1] - C[1])
            if abs(D) < 1e-9: continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5)
            u = ((B[1] - C[1]) * (X - C[0]) + (C[0] - B[0]) * (Y - C[1])) / D; v = ((C[1] - A[1]) * (X - C[0]) + (A[0] - C[0]) * (Y - C[1])) / D; w = 1 - u - v
            Z = u * q[t[0], 2] + v * q[t[1], 2] + w * q[t[2], 2]; part = depth[y0:y1 + 1, x0:x1 + 1]
            M = (u >= -1e-3) & (v >= -1e-3) & (w >= -1e-3) & (Z > part)
            part[M] = Z[M]; im[y0:y1 + 1, x0:x1 + 1][M] = m.c[f[0]] * (.45 + .70 * max(0.0, float(N @ light / L)))
    out = Image.fromarray((im.clip(0, 1) * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS)
    if badge:
        d = ImageDraw.Draw(out); d.ellipse((46, 3, 60, 17), fill=(250, 205, 70) if badge == 'day' else (170, 195, 245))
        if badge == 'night': d.ellipse((51, 1, 65, 15), fill=(0, 0, 0))
    out.save(path)


def cube_icon(texture, path):
    from PIL import Image
    n = 24; t = np.asarray(Image.open(texture).convert('RGB').resize((n, n), Image.LANCZOS), float) / 255; m = Model()
    for a in range(n):
        for b in range(n):
            x0, x1, y0, y1 = a / n - .5, (a + 1) / n - .5, b / n - .5, (b + 1) / n - .5
            for pts in ([(x0, y0, .5), (x1, y0, .5), (x1, y1, .5), (x0, y1, .5)], [(-.5, y0, x0), (-.5, y0, x1), (-.5, y1, x1), (-.5, y1, x0)], [(x0, .5, y0), (x1, .5, y0), (x1, .5, y1), (x0, .5, y1)]):
                m.out(pts, t[n - 1 - b, a], np.zeros(3))
    icon(m, path)
