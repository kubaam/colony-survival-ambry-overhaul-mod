"""What tells the jobs apart: people.tsv read as data, the paint box, the materials, the things on the belt and the small personal things.

people.tsv has one row for every person. Colours are names of PAINT with an optional pale_, dark_ or deep_ in front. `material`, `belt` and `extras` are
comma separated words: the keys of DIRT and WEAVE, one key of BELTS, the keys of WORN and ON_HEAD."""
import math
import os

import numpy as np

try:
    from mathutils import Vector
except ImportError:                                            # crew.py and build.py only read the table
    Vector = None

import human
from human import SIDE, bent, covered, grid, mix, noise, outward, ramp, speckle, tree, unit

PAINT = dict(white=(.66, .64, .58), cream=(.56, .48, .34), linen=(.42, .35, .23), sand=(.36, .27, .15), straw=(.50, .34, .10), honey=(.55, .30, .035), mustard=(.40, .235, .03), ochre=(.36, .17, .03), amber=(.46, .20, .02), pumpkin=(.44, .12, .018), rust=(.27, .065, .018),
             terracotta=(.33, .11, .055), brick=(.24, .045, .025), scarlet=(.40, .022, .018), crimson=(.24, .012, .025), wine=(.115, .014, .028), rose=(.42, .13, .15), blush=(.50, .27, .22), berry=(.22, .018, .085), plum=(.095, .022, .085), violet=(.16, .055, .24), lavender=(.32, .24, .44),
             indigo=(.035, .045, .17), navy=(.016, .026, .070), royal=(.035, .085, .32), sky=(.20, .34, .48), ice=(.42, .52, .56), petrol=(.012, .085, .115), teal=(.018, .16, .15), jade=(.045, .24, .13), bottle=(.012, .060, .035), moss=(.085, .115, .030), olive=(.110, .100, .026), hemp=(.16, .20, .060),
             leaf=(.090, .19, .035), sage=(.21, .26, .15), khaki=(.18, .15, .085), clay=(.26, .15, .085), tan=(.25, .13, .055), leather=(.075, .034, .015), chestnut=(.13, .045, .018), coffee=(.045, .024, .014), coal=(.018, .017, .018), soot=(.030, .028, .027), slate=(.085, .100, .120), steel=(.20, .215, .235),
             ash=(.24, .23, .215), stone=(.30, .28, .24), brass=(.40, .24, .05), copper=(.40, .14, .06), silver=(.48, .50, .52), gold=(.60, .34, .05), denim=(.065, .105, .175), light_denim=(.170, .235, .320), dark_denim=(.030, .048, .090), black_denim=(.035, .037, .042))
TIED = 'tied', 'tail', 'braid', 'plait', 'bun', 'knot'                 # men wear their hair short
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'people.tsv')


def paint(name):
    for start, change in (('pale_', lambda c: .55 * np.array(c) + .45 * np.array((.60, .56, .46))), ('dark_', lambda c: np.multiply(c, .52)), ('deep_', lambda c: np.multiply(c, .74))):
        if name.startswith(start) and name not in PAINT: return tuple(float(x) for x in change(PAINT[name[len(start):]]))
    return PAINT[name]


def read():
    """{job: rows} of people.tsv."""
    lines = [q.rstrip('\n').split('\t') for q in open(FILE, encoding='utf8')]; out = {}
    for q in lines[1:]:
        r = dict(zip(lines[0], q)); words = lambda k: tuple(x.strip() for x in r[k].split(',') if x.strip() not in ('', '-'))
        out.setdefault(r['job'], []).append(dict(name=r['appearance'], sex=r['sex'], kind=r['outfit'], main=paint(r['main colour']), second=paint(r['second colour']), accent=paint(r['accent']), tint=r['main colour'], style=r['hair style'], hair=r['hair colour'], face=r['face'], material=words('material'), belt=r['belt'], extras=words('extras')))
    group = {}
    for job, rows in out.items():
        assert len(rows) == 3 and len({(r['style'], r['hair']) for r in rows}) == 3 and {r['sex'] for r in rows} == {'f', 'm'}, job; assert len({(r['sex'], r['style']) for r in rows}) == 3, f'{job}: two of its men or women with one hair style'
        for r in rows:
            assert group.setdefault((r['kind'], r['tint']), job) == job, f"{job} and {group[r['kind'], r['tint']]} share the colour {r['tint']}"
            assert r['style'] in (human.HAIR_STYLES if r['sex'] == 'f' else human.MEN_STYLES) and not (r['sex'] == 'm' and any(q in r['style'] for q in TIED)), f"{r['name']}: hair style {r['style']}"
            for q in (*r['material'], *r['extras']): assert q in DIRT or q in WEAVE or q in WORN or q in ON_HEAD or q in ('trim', 'tattoo'), q
            assert r['belt'] in BELTS, r['belt']
    return out


# ---------------------------------------------------------------- cloth: every pattern is a colour of the vertices
MAIN = 'shirt', 'plaid shirt', 'work shirt', 'blouse', 'top', 'jacket', 'coat', 'vest', 'cuirass', 'shoulder plates'
CLOTH = (*MAIN, 'shorts', 'skirt', 'trousers', 'dungarees', 'apron', 'sleeve cuffs', 'cuffs', 'pockets')
low = lambda v: ramp(v[:, 1], .10, -.45); front = lambda v: ramp(v[:, 0], -.02, .08); chest = lambda v: front(v) * ramp(v[:, 1], .50, .30) * ramp(v[:, 1], -.35, -.05)
# colours of the stains, share of the cloth from 0 to 1 at the points v
DIRT = dict(
    soot=((.020, .019, .019), lambda v: .85 * ramp(noise(v, .070, 5) + .5 * chest(v), .25, 1.0)),
    scorch=((.060, .022, .008), lambda v: .9 * ramp(noise(v, .045, 9), .45, .95) * ramp(v[:, 1], .45, .1)),
    flour=((.74, .72, .66), lambda v: .72 * ramp(noise(v, .040, 3) + .65 * chest(v), .52, 1.15)),
    clay=((.36, .20, .12), lambda v: .85 * ramp(noise(v, .055, 7) + .45 * chest(v) + .3 * low(v), .40, 1.0)),
    dust=((.44, .40, .33), lambda v: .42 * ramp(noise(v, .080, 4) + .6 * low(v), .15, 1.1)),
    mud=((.12, .080, .045), lambda v: .8 * ramp(noise(v, .060, 6) + 1.1 * low(v), .55, 1.3)),
    grease=((.022, .020, .018), lambda v: .75 * ramp(noise(v, .038, 8) + .25 * chest(v), .55, .95)),
    ink=((.015, .020, .060), lambda v: .85 * ramp(noise(v, .030, 12) + .2 * chest(v), .72, 1.0)),
    chalk=((.70, .68, .62), lambda v: .7 * ramp(noise(v, .028, 13) + .3 * chest(v), .62, 1.05)),
    moss=((.060, .105, .025), lambda v: .6 * ramp(noise(v, .065, 14) + .4 * low(v), .45, 1.1)),
    salt=((.62, .64, .62), lambda v: .55 * ramp(noise(v, .050, 15) + .8 * low(v), .55, 1.3)),
    cement=((.40, .39, .37), lambda v: .85 * ramp(noise(v, .050, 16) + .6 * low(v) + .3 * chest(v), .40, 1.2)),
    juice=((.20, .010, .050), lambda v: .8 * ramp(noise(v, .032, 17) + .3 * chest(v), .66, 1.0)),
    pollen=((.62, .40, .04), lambda v: .6 * ramp(noise(v, .045, 18) + .35 * chest(v), .50, 1.1)))
SPLASHES = (.50, .02, .03), (.03, .12, .46), (.60, .40, .02), (.03, .28, .12), (.32, .05, .36), (.62, .60, .55)


def splashed(v, c, size, amount, seed):
    for i, q in enumerate(SPLASHES): c = mix(c, np.array(q), .92 * ramp(noise(v, size, seed + 3 * i) + .12 * chest(v), amount, amount + .10))
    return c


stripe = lambda x, period: ((x / period) % 1 < .5).astype(float)
# weaves: colour of the cloth from its points, its colour, the accent and the garment
WEAVE = dict(
    linen_weave=lambda v, c, a, name: c * (1 + .16 * speckle(v, 21))[:, None],
    wool=lambda v, c, a, name: c * (.90 + .20 * noise(v, .018, 22) + .10 * speckle(v, 23))[:, None],
    waxed=lambda v, c, a, name: c * (.72 + .42 * ramp(noise(v, .040, 24), -.2, .9))[:, None],
    worn_leather=lambda v, c, a, name: mix(c * (.80 + .25 * noise(v, .05, 25))[:, None], np.array((.36, .20, .10)), .45 * ramp(noise(v, .022, 26), .35, .9)),
    faded=lambda v, c, a, name: mix(c, c * .6 + .22, .55 * ramp(noise(v, .075, 27), .0, .9)),
    patches=lambda v, c, a, name: np.where((((np.floor(v[:, 1] / .085) * 7 + np.floor(v[:, 2] / .085) * 13 + (v[:, 0] > .02) * 5) % 9) == 0)[:, None], c * .45 + np.array(a) * .22 + .02, c),
    stripes=lambda v, c, a, name: mix(c, np.array(a), .85 * (np.rint(np.arctan2(v[:, 2], v[:, 0]) * 21 / math.pi) % 4 < 2)) if name == 'skirt' else mix(c, np.array(a), .80 * stripe(v[:, 2] + .3 * np.abs(v[:, 0]), .070)) if name in MAIN else c,
    bands=lambda v, c, a, name: mix(c, np.array(a), .80 * stripe(v[:, 1], .080)) if name in MAIN else c,
    checks=lambda v, c, a, name: mix(c, np.array(a), .42 * (stripe(v[:, 2] + .5 * v[:, 0], .10) + stripe(v[:, 1], .10))) if name in MAIN or name == 'skirt' else c,
    embroidery=lambda v, c, a, name: mix(c, np.array(a), .9 * (np.abs((v[:, 1] - v[:, 1].min()) - (.145 if np.ptp(v[:, 1]) > .42 else .070)) < .019) * ((np.arctan2(v[:, 2], v[:, 0]) * 9 / math.pi) % 1 < .55)) if name in ('skirt', 'apron', 'top') else c,
    paint=lambda v, c, a, name: splashed(v, c, .034, .74, 31),
    dye=lambda v, c, a, name: splashed(v, c, .070, .52, 41))


def finish(b):
    """Weave, stains and coloured trimmings on everything that is cloth."""
    who = b.who; a = np.array(who['accent'])
    for i, (name, v, t, c, j, cloth_) in enumerate(b.parts):
        c = np.array(c, float)
        if 'trim' in who['material']:
            if name in ('edging', 'sleeve cuffs', 'cuffs', 'knot'): c = a * (c.mean(1) / c.mean())[:, None]
            elif name == 'skirt': c = mix(c, a, (v[:, 1] < v[:, 1].min() + .022).astype(float))
        if name in CLOTH:
            for q in who['material']:
                if q in WEAVE: c = WEAVE[q](v, c, a, name)
            for q in who['material']:
                if q in DIRT: colour, share = DIRT[q]; c = mix(c, np.array(colour) * (1 + .15 * speckle(v, 28))[:, None], share(v))
        b.parts[i] = (name, v, t, c, j, cloth_)


# ---------------------------------------------------------------- things on the belt: (shape, angle from the front in degrees, height, sizes, colour), + is the right side
S, B_, W, G = 'steel', 'brass', 'tan', 'gold'
BELTS = dict(
    none=(),
    rule=(('stick', 62, .012, (.062, .007), S), ('stick', 76, .030, (.050, .008), 'brick'), ('stick', -108, .015, (.058, .009), 'straw')),
    chisels=(('stick', 60, .030, (.048, .009), W), ('stick', 72, .030, (.052, .008), 'chestnut'), ('stick', 84, .026, (.044, .009), W), ('stick', -100, .010, (.070, .010), 'ash')),
    picks=(('stick', 66, -.030, (.060, .010), 'chestnut'), ('bar', 66, .034, (.045, .012), 'soot'), ('ball', -64, -.050, (.026, 1.), 'coal'), ('stick', -80, .012, (.050, .008), 'silver')),
    scissors=(('stick', 58, -.030, (.050, .006), 'silver'), ('stick', 64, -.030, (.050, .006), 'silver'), ('ring', 61, .030, (.017, .005), 'scarlet'), ('spool', -58, -.030, (.018, .020), 'accent'), ('spool', -74, -.030, (.018, .020), 'cream'), ('ball', -90, -.022, (.022, .8), 'scarlet')),
    herbs=(('bunch', 60, -.060, (.030, .060), 'leaf'), ('bunch', 78, -.060, (.028, .055), 'sage'), ('bunch', -66, -.060, (.030, .060), 'lavender'), ('stick', -86, -.020, (.050, .006), 'silver')),
    vials=(('vial', 54, -.022, (.013, .034), 'jade'), ('vial', 66, -.022, (.013, .034), 'amber'), ('vial', 78, -.022, (.013, .034), 'violet'), ('vial', -62, -.022, (.013, .034), 'scarlet'), ('spool', -82, -.028, (.020, .024), B_)),
    cartridges=tuple(('stick', q, .004, (.024, .0065), B_) for q in (44, 52, 60, 68, 76, -44, -52, -60, -68)),
    horn=(('horn', 66, -.040, (.018, .075), 'cream'), ('ball', -66, -.045, (.030, 1.), 'leather'), ('stick', -84, .000, (.060, .005), S)),
    bolts=tuple(('stick', q, .020, (.055, .0048), 'chestnut') for q in (52, 58, 64, 70)) + (('stick', -78, -.020, (.055, .011), 'leather'),),
    stones=(('ball', 60, -.050, (.032, 1.1), 'tan'), ('ball', 82, -.045, (.024, 1.1), 'leather'), ('ring', -66, -.045, (.030, .005), 'leather')),
    keys=(('ring', 58, -.024, (.022, .004), B_), ('stick', 54, -.062, (.024, .005), B_), ('stick', 63, -.060, (.022, .005), 'silver'), ('ball', -66, -.040, (.024, 1.), 'accent')),
    brushes=(('stick', 56, .028, (.056, .006), 'straw'), ('stick', 66, .028, (.060, .006), 'scarlet'), ('stick', 76, .024, (.052, .006), 'royal'), ('cloth', -68, -.055, (.045, .070), 'accent')),
    quills=(('stick', 60, .040, (.060, .0045), 'white'), ('vial', 74, -.018, (.016, .028), 'navy'), ('spool', -70, -.030, (.016, .045), 'cream')),
    coins=(('ball', 62, -.045, (.031, 1.15), 'accent'), ('ball', 82, -.040, (.022, 1.1), 'leather'), ('spool', -70, -.030, (.016, .045), 'cream')),
    loupe=(('ring', 58, -.026, (.018, .005), G), ('stick', 72, .010, (.044, .0045), 'silver'), ('ball', -68, -.038, (.021, 1.), 'accent')),
    spoons=(('stick', 58, .010, (.070, .006), 'tan'), ('ball', 58, -.066, (.019, .7), 'tan'), ('cloth', -66, -.065, (.050, .090), 'white')),
    towel=(('cloth', 66, -.070, (.055, .100), 'white'), ('stick', -66, .000, (.060, .006), 'tan')),
    tongs=(('stick', 58, -.020, (.080, .006), 'soot'), ('stick', 64, -.020, (.080, .006), 'soot'), ('cloth', -68, -.055, (.050, .070), 'rust')),
    knives=(('stick', 62, -.040, (.050, .012), 'leather'), ('stick', 62, .030, (.026, .009), 'chestnut'), ('ring', -68, -.040, (.028, .006), 'straw')),
    rope=(('ring', 66, -.055, (.040, .010), 'straw'), ('ring', 72, -.055, (.036, .010), 'sand'), ('stick', -70, .010, (.050, .009), 'chestnut')),
    seeds=(('ball', 62, -.045, (.032, 1.2), 'sand'), ('ball', -66, -.040, (.026, 1.2), 'accent')),
    hooks=(('ball', 56, -.040, (.014, 1.), 'scarlet'), ('ball', 66, -.052, (.014, 1.), 'white'), ('ball', 76, -.040, (.014, 1.), 'scarlet'), ('stick', -70, -.030, (.050, .011), 'leather'), ('stick', -70, .034, (.024, .008), 'tan')),
    wires=(('ring', 60, -.040, (.030, .007), 'copper'), ('ring', 74, -.040, (.026, .007), 'scarlet'), ('stick', -62, .012, (.055, .007), 'royal'), ('stick', -76, .012, (.050, .007), 'scarlet')),
    gears=(('ring', 62, -.040, (.026, .009), B_), ('ring', 80, -.036, (.018, .007), S), ('stick', -70, .012, (.062, .007), S)),
    trowel=(('cloth', 64, -.045, (.036, .060), 'steel'), ('stick', 64, .030, (.030, .009), 'tan'), ('ring', -70, -.040, (.022, .008), 'cream')),
    hammers=(('stick', 62, -.030, (.065, .009), 'tan'), ('bar', 62, .038, (.030, .016), 'steel'), ('stick', -76, .010, (.050, .008), 'soot')),
    papers=(('spool', 62, -.030, (.018, .060), 'white'), ('spool', 76, -.030, (.016, .055), 'cream'), ('cloth', -68, -.050, (.040, .060), 'ink')))
PAINT['ink'] = (.015, .020, .060)


def shape(kind, c, o, size):
    """Points and triangles of one small thing at c; o points away from the body."""
    up = np.array((0, 1., 0)); e = np.cross(up, o); box = lambda x, y, z, c=c: outward(*grid([[c + up * h + e * p * x + o * q * z for p, q in ((1, 1), (-1, 1), (-1, -1), (1, -1))] for h in (-y, y)], cap=(True, True)), c, True)
    tube_ = lambda rows, n=6: outward(*grid([[c + up * h + (e * math.cos(q) + o * math.sin(q)) * r for q in np.arange(n) * 2 * math.pi / n] for h, r in rows], cap=(True, True)), c, True)
    if kind == 'stick': return box(size[1], size[0], size[1] * .7)
    if kind == 'bar': return box(size[0], size[1], size[1])
    if kind == 'cloth': return box(size[0] / 2, size[1] / 2, .005)
    if kind == 'ball': r, tall = size; return tube_(((-r * tall, r * .35), (-r * tall * .45, r * .92), (r * tall * .25, r * .85), (r * tall * .75, r * .35), (r * tall, r * .45)))
    if kind == 'spool': return tube_(((-size[1], size[0]), (size[1], size[0])))
    if kind == 'vial': r, h = size; return tube_(((-h, r), (h * .3, r), (h * .55, r * .5), (h, r * .5)))
    if kind == 'horn': r, h = size; return tube_(((-h, r * .25), (-h * .2, r * .7), (h * .6, r), (h * .7, r * .9)))
    if kind == 'bunch': r, h = size; return tube_(((-h, r * .9), (-h * .3, r), (h * .35, r * .25), (h * .7, r * .45)), 7)
    if kind == 'ring': r, w = size; return outward(*grid([[c + (e * math.cos(q) + up * math.sin(q)) * (r + x) + o * z for q in np.arange(9) * 2 * math.pi / 9] for x, z in ((w, 0), (0, w), (-w, 0), (0, -w), (w, 0))]), np.repeat(np.array([c + (e * math.cos(q) + up * math.sin(q)) * r for q in np.arange(9) * 2 * math.pi / 9])[None], 5, 0).reshape(-1, 3), True)
    raise ValueError(kind)


def put(b, name, v, t, colour, j):
    """One more hard thing on the finished body, with crisp edges."""
    old = np.asarray(v, float); v, t = bent(old, np.asarray(t), sharp=62 if name in ('earrings', 'necklace', 'neckerchief', 'ribbon', 'bracelet', 'watch') else 45); j = np.asarray(j)[human.near_vertex(old, v)] if np.ndim(j) else j; b.out.add(name, v, t, np.broadcast_to(np.asarray(colour) * (1 + .10 * speckle(v, 33))[:, None], (len(v), 3)), np.broadcast_to(j, len(v)))


def hang(b):
    """The things of the job on whatever sits around the hips."""
    y = b.y(.0758 if hasattr(b, 'layer') else .112); over = covered(b)
    for kind, turn, high, size, colour in BELTS[b.who['belt']]:
        a = math.radians(turn); u = np.array((math.cos(a), 0, math.sin(a))); hit = over.ray_cast(Vector(u * .30 + (0, y, 0)), Vector(-u))[0]
        if hit is None: continue
        deep = size[0] if kind == 'ball' else size[1] if kind == 'ring' else size[0] if kind in ('spool', 'vial', 'horn', 'bunch') else .004 if kind in ('cloth', 'bar') else size[1] * .7; low_ = over.ray_cast(Vector(u * .30 + (0, y + high, 0)), Vector(-u))[0] or hit
        c = np.array((0, y + high, 0)) + u * (max(math.hypot(hit[0], hit[2]), math.hypot(low_[0], low_[2])) + deep + .003); q, f = shape(kind, c, u, size); put(b, 'belt things', q, f, b.who['accent'] if colour == 'accent' else paint(colour), b.at['Hips'])


# ---------------------------------------------------------------- small personal things
def around_neck(b, height, back, n=22, over=None):
    """Points on the body or shirt along a line around the neck: height in front and at the back."""
    over = over or covered(b); o = np.array((.005, 0, 0)); out = []
    for a in np.arange(n) * 2 * math.pi / n:
        u = np.array((math.cos(a), 0, math.sin(a))); y = back + (height - back) * ((1 + math.cos(a)) / 2) ** 1.6; hit = over.ray_cast(Vector(o + u * .30 + (0, y + .10, 0)), Vector(unit(np.array((*(-u * 1.)[:1], -.55, -u[2])))))[0] if a else over.ray_cast(Vector((.4, y, 0)), Vector((-1, 0, 0)))[0]
        k = over.ray_cast(Vector(o + (0, y, 0) + u * .35), Vector(-u))[0]; hit = k if k is not None else hit; out.append(np.array(hit) if hit is not None else o + u * .07 + (0, y, 0))
    p = np.array(out); return (np.roll(p, 1, 0) + 2 * p + np.roll(p, -1, 0)) / 4


def cord(b, p, r, colour, name='necklace', closed=True, gap=.0015):
    c = p.mean(0); n = unit(p - c * (1, 0, 1) - p * (0, 1, 0)); f = unit(np.roll(p, -1, 0) - np.roll(p, 1, 0)); up = np.cross(n, f); q, t = grid([p + n * (r * math.cos(x) + r + gap) + up * r * math.sin(x) for x in (0, 2.1, 4.2, 6.2832)]); q, t = outward(q, t, np.tile(p + n * (r + gap), (4, 1)), True); put(b, name, q, t, colour, b.bones(q)); return p + n * (2 * r + gap)


def necklace(b, colour='gold', pendant=True, r=.0021, front_=.462):
    p = around_neck(b, b.y(front_), b.y(.548))
    if hasattr(b, 'layer'):                                      # men wear it on the skin in the open collar; under the shirt it sinks into the body, or it would show through
        p = around_neck(b, .575, .612, 40, b.solid); over = covered(b); u = unit((p - p.mean(0)) * (1, 0, 1)); p = p - u * np.array([.012 * (over.ray_cast(Vector(q + n * .10), Vector(-n))[3] < .097) for q, n in zip(p, u)])[:, None]
    p = cord(b, p, r, paint(colour))
    if pendant: q, t = shape('ball', p[0] + (.003, -.014, 0), np.array((1., 0, 0)), (.0095, 1.25)); put(b, 'necklace', q, t, b.who['accent'], b.at['Torso'])


def beads(b):
    p = around_neck(b, b.y(.470), b.y(.548), 26)
    for i, q in enumerate(p):
        if q[0] > -.02: u = unit(q * (1, 0, 1)); v, t = shape('ball', q + u * .006, u, (.0068, 1.)); put(b, 'necklace', v, t, b.who['accent'] if i % 2 else paint('cream'), b.bones(q[None])[0])


def neckerchief(b):
    man = hasattr(b, 'layer'); p = around_neck(b, .592, .612, over=b.solid) if man else around_neck(b, b.y(.500), b.y(.560)); c = p.mean(0)          # men tuck it into the collar
    n = unit((p - c) * (1, 0, 1)); up = np.array((0, 1., 0)); col = np.array(b.who['accent']); a = np.arange(len(p)) * 2 * math.pi / len(p); drop = .012 + .034 * np.maximum(np.cos(a), 0)[:, None] ** 3
    v, t = grid([p + n * .003 + up * .010, p + n * (.0085 if man else .0125) + up * .004, p + n * (.0065 if man else .0100) - up * drop, p + n * .0020 - up * (drop - .004)]); v, t = outward(v, t, np.tile(c * (1, 0, 1), (len(v), 1)) + v * (0, 1, 0)); v = human.push(v, b.solid if man else covered(b), .0035, .04); b.out.add('neckerchief', v, t, col * (1 + .15 * noise(v, .02, 35) + .08 * speckle(v, 36))[:, None], b.bones(v))
    q, t = shape('ball', p[0] + n[0] * .016 + (0, -.030, 0), np.array((1., 0, 0)), (.013, .9)); put(b, 'neckerchief', q, t, col * .85, b.at['Torso'])


def round_arm(b, s, share, r, colour, name, width=.004):
    """A ring around the forearm; share 0 is the elbow, 1 the wrist."""
    e, w = (np.array(b.fit[s][k]) for k in ('elbow', 'wrist')); ax = unit(w - e); c = e + (w - e) * share; q = b.rest[(b.rest[:, 2] * SIDE[s] > .15) & (b.arm > .8) & (np.abs((b.rest - c) @ ax) < .018)]; ring = human.loop(q, c, ax, 12, np.array((1., 0, 0))); v, t = human.band(ring, ax, ((-width, .0005), (-width * .6, r), (width * .6, r), (width, .0005))); v, t = outward(v, t, human.core(v, ring, ax), True); put(b, name, v, t, colour, b.at['Twist2' + s])


def bracelets(b):
    if {'gloves', 'bracers', 'arm wraps'} & set(b.out.names) or b.who['sex'] == 'male' and 'gloves' in b.out.names: return
    for q, c in ((.86, b.who['accent']), (.91, paint('gold'))): round_arm(b, 'L', q, .0038, c, 'bracelet')


def bangle(b):
    if not {'gloves', 'bracers', 'arm wraps'} & set(b.out.names): round_arm(b, 'R', .88, .0042, paint('silver'), 'bracelet', .007)


def wristband(b):
    if not {'gloves', 'bracers', 'arm wraps'} & set(b.out.names): round_arm(b, 'L', .87, .0035, np.multiply(paint('leather'), 1.4), 'bracelet', .016)


def watch(b):
    """A pocket watch on a chain across the waistcoat."""
    over = covered(b); at = lambda y, z: np.array(over.ray_cast(Vector((.5, y, z)), Vector((-1, 0, 0)))[0]) + (.004, 0, 0); pts = np.array([at(b.y(.215) - .030 * math.sin(k * math.pi), .012 + .085 * k) for k in np.linspace(0, 1, 9)]); up = np.array((0, 1., 0)); v, t = grid([pts + up * .0028, pts + (.004, 0, 0), pts - up * .0028], closed=False); v, t = outward(v, t, v - (.02, 0, 0)); put(b, 'watch', v, t, paint('gold'), b.bones(v)); c = pts[-1] + (.004, -.014, 0); q, t = shape('ball', c, np.array((1., 0, 0)), (.017, 1.)); q = c + (q - c) * (.30, 1, 1); put(b, 'watch', q, t, paint('gold'), b.bones(pts[-1:])[0])


def tape(b):
    """A tape measure around the neck, both ends down the front."""
    before = len(b.parts); human.shoulder_straps(b, paint('honey'), .0085, (.080, .100, .110, .112), -.30, 1.85); over = b.parts[before:]; del b.parts[before:]
    for name, v, t, c, j, _ in over: b.out.add('tape', v, t, c * np.where((v[:, 1] * 60 % 1 < .3)[:, None], .55, 1), j)


def lobes(b):
    v = b.rest; on = (np.abs(v[:, 2]) > .076) & (v[:, 1] > .690) & (v[:, 1] < .80) & (b.arm < .1)
    for s in SIDE.values(): q = v[on & (v[:, 2] * s > 0)]; q = q[q[:, 1] < q[:, 1].min() + .006]; yield s, q[np.abs(q[:, 2]).argmax()]


def earrings(b, drop=.013, r=.0052, colour=None):
    for s, p in lobes(b): q, t = shape('ball', p + (0, -drop, .002 * s), np.array((0, 0, float(s))), (r, 1.5)); put(b, 'earrings', q, t, b.who['accent'] if colour is None else paint(colour), b.at['Head'])


def hoops(b):
    for s, p in lobes(b): q, t = shape('ring', p + (0, -.011, -.003 * s), np.array((0, 0, float(s))), (.0105, .0018)); put(b, 'earrings', q, t, paint('gold'), b.at['Head'])


def on_hair(b, u, lift=.004):
    """The outermost point of head and hair in a direction, seen from the middle of the head."""
    o = np.array((.030, .795 + b.who['raise'], 0)); own = [(v, t) for n, v, t in zip(b.out.names, b.out.v, b.out.t) if n == 'hair']; far = b.solid.ray_cast(Vector(o), Vector(u), .2)[3] or .11; first = 0
    if own:
        i = next(i for i, n in enumerate(b.out.names) if n == 'hair'); start = sum(len(q) for q in b.out.v[:i]); hair = tree(own[0][0], np.asarray(own[0][1]) - start); hit = hair.ray_cast(Vector(o + u * .3), Vector(-u))[3]; far = max(far, .3 - hit) if hit is not None and .3 - hit < .16 else far
    return o + u * (far + lift)


def ribbon(b):
    """A bow at the back of the head."""
    u = unit(np.array((-.80, .42, 0))); c = on_hair(b, u, .006); up = unit(np.cross((0, 0, 1.), u)) * -1; z = np.array((0, 0, 1.)); col = np.array(b.who['accent'])
    for s in (-1, 1):
        for a, b_ in ((np.array((0, .006)), np.array((.050 * s, .020))), (np.array((0, -.004)), np.array((.026 * s, -.062)))):
            p0, p1 = (c + z * q[0] + up * q[1] for q in (a, b_)); d = unit(p1 - p0); e = np.cross(d, u); v, t = outward(*grid([[p0 + e * .006, p0 - e * .006], [(p0 + p1) / 2 + e * .015 + u * .008, (p0 + p1) / 2 - e * .015 + u * .008], [p1 + e * .012, p1 - e * .012]], closed=False), np.tile(c - u * .05, (6, 1))); b.out.add('ribbon', np.r_[v, v], np.r_[t, t[:, ::-1] + len(v)], np.tile(col, (2 * len(v), 1)) * (1 + .1 * speckle(np.r_[v, v], 37))[:, None], np.full(2 * len(v), b.at['Head']))
    q, t = shape('ball', c + u * .004, u, (.010, .9)); put(b, 'ribbon', q, t, col * .8, b.at['Head'])


def pin(b, flower=False):
    u = unit(np.array((.30, .42, -.86))); c = on_hair(b, u, .002); x = unit(np.cross((0, 1., 0), u)); y = np.cross(u, x); j = b.at['Head']
    if not flower: q, t = outward(*grid([[c + x * h + y * e + u * w for e, w in ((.005, 0), (0, .006), (-.005, 0))] for h in (-.024, 0, .024)]), np.tile(c - u * .01, (9, 1))); put(b, 'hair pin', q, t, b.who['accent'], j); return
    for k in range(6): a = k * math.pi / 3; d = x * math.cos(a) + y * math.sin(a); e = np.cross(u, d); q, t = outward(np.array([c, c + d * .013 + e * .008 + u * .004, c + d * .024 + u * .006, c + d * .013 - e * .008 + u * .004]), np.array([(0, 1, 2), (0, 2, 3)]), np.tile(c - u * .05, (4, 1))); put(b, 'hair pin', q, t, b.who['accent'], j)
    q, t = shape('ball', c + u * .005, u, (.007, .8)); put(b, 'hair pin', q, t, paint('honey'), j)


def strap(b, n=24):
    """Rings of a goggle strap that lies flat on short hair: both edges follow the head."""
    a = np.arange(n) * 2 * math.pi / n; tilt = np.interp(np.abs((a + math.pi) % (2 * math.pi) - math.pi), (0, 1.5, math.pi), (.56, .42, .10)); o = np.array((.030, .795 + b.who['raise'], 0)); u = np.array([[unit(np.array((math.cos(q), h + e, math.sin(q)))) for q, h in zip(a, tilt)] for e in (-.085, 0, .085)]); far = np.array([[np.linalg.norm(on_hair(b, q, 0.) - o) for q in r] for r in u])
    far += np.maximum(far[1] - (far[0] + far[2]) / 2, 0); far = np.maximum(far, (np.roll(far, 1, 1) + np.roll(far, -1, 1)) / 2); return [o + u[i] * (far[i] + h)[:, None] for i, h in ((0, -.001), (0, .0045), (2, .0045), (2, -.001))]


def goggles(b):
    """Goggles pushed up to the hair, on a strap around the head."""
    j = b.at['Head']; a = np.arange(20) * 2 * math.pi / 20; tilt = np.interp(np.abs((a + math.pi) % (2 * math.pi) - math.pi), (0, 1.5, math.pi), (.56, .42, .10)); p = np.array([on_hair(b, unit(np.array((math.cos(q), h, math.sin(q)))), .002) for q, h in zip(a, tilt)]); p = (np.roll(p, 1, 0) + 2 * p + np.roll(p, -1, 0)) / 4; n = unit(p - (.030, .795 + b.who['raise'], 0)); up = np.array((0, 1., 0)); rings = strap(b) if b.who['sex'] == 'male' else [p - up * .009, p - up * .007 + n * .004, p + up * .007 + n * .004, p + up * .009]; v, t = grid(rings); v, t = outward(v, t, v - unit(v - (.030, .795 + b.who['raise'], 0)) * .05, True) if b.who['sex'] == 'male' else outward(v, t, v - np.tile(n, (4, 1)) * .05); put(b, 'goggles', v, t, paint('leather'), j)
    for s in SIDE.values(): u = unit(np.array((1., .56, .40 * s))); c = on_hair(b, u, .004); x = unit(np.cross((0, 1., 0), u)); y = np.cross(u, x); ring = [np.array([c + (x * math.cos(q) * 1.15 + y * math.sin(q)) * r + u * h for q in np.arange(9) * 2 * math.pi / 9]) for r, h in ((.021, -.004), (.021, .014), (.016, .015), (.016, .010))]; v, t = outward(*grid(ring), np.tile(c, (36, 1)), True); put(b, 'goggles', v, t, paint('brass'), j); v, t = outward(*grid([ring[3], [c + u * .010] * 9]), np.tile(c - u * .05, (18, 1))); put(b, 'goggles', v, t, (.05, .10, .11), j)


def pencil(b):
    u = unit(np.array((-.05, .02, 1.))); c = np.array((.030, .790 + b.who['raise'], .093)); d = unit(np.array((.95, .18, -.12))); e = unit(np.cross(d, u)); q, t = outward(*grid([[c + d * h + (e * math.cos(k) + u * math.sin(k)) * r for k in np.arange(5) * 2 * math.pi / 5] for h, r in ((-.040, .0042), (.040, .0042), (.054, .0007))], cap=(True, True)), c, True); put(b, 'pencil', q, t, paint('honey'), b.at['Head'])


def tattoo(b, tone):
    """Dark bands and a zigzag on the left arm; colours of the skin only."""
    v = b.rest; on = v[:, 2] < -.17; e, s = np.array(b.fit['L']['elbow']), np.array(b.fit['L']['shoulder']); ax = unit(e - s); k = (v - s) @ ax / np.linalg.norm(e - s); w, f = np.array(b.fit['L']['wrist']), 0; bx = unit(w - e); m = (v - e) @ bx / np.linalg.norm(w - e); turn = np.arctan2((v - e) @ np.cross(bx, (0, 0, 1.)), (v - e) @ np.array((0, 0, 1.)))
    ink = np.maximum((np.abs(k - .55) < .035) | (np.abs(k - .68) < .020), (np.abs(m - .42 - .06 * np.sign(np.sin(turn * 4))) < .035) | (np.abs(m - .62) < .02)) & on & (b.hand < .2); return mix(tone, np.array((.030, .042, .055)), .80 * ink)


# pieces that go on before the hair, and those that sit on it
WORN = dict(necklace=lambda b: necklace(b), silver_chain=lambda b: necklace(b, 'silver'), cord_pendant=lambda b: necklace(b, 'leather', r=.0026), choker=lambda b: necklace(b, 'coal', True, .0036, .520), beads=beads, neckerchief=neckerchief, bracelets=bracelets, bangle=bangle, wristband=wristband, watch=watch, tape=tape)
ON_HEAD = dict(earrings=earrings, studs=lambda b: earrings(b, .002, .0042, 'gold'), silver_studs=lambda b: earrings(b, .002, .0042, 'silver'), pearls=lambda b: earrings(b, .009, .0060, 'white'), hoops=hoops, ribbon=ribbon, pin=pin, flower=lambda b: pin(b, True), goggles=goggles, pencil=pencil)


def small_things(b):
    hang(b)
    for q in b.who['extras']:
        if q in WORN: WORN[q](b)


def head_things(b):
    for q in b.who['extras']:
        if q in ON_HEAD: ON_HEAD[q](b)
