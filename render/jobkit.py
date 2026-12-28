"""Hats, hand tools and carried goods that make every job readable at a distance."""
import math
import numpy as np

WOOD = (.26, .12, .045); DWOOD = (.13, .055, .02); IRON = (.34, .37, .41); STEEL = (.58, .63, .68); DARK = (.05, .05, .06)
GOLD = (.75, .48, .09); LEATHER = (.22, .095, .04); STRAW = (.72, .46, .13); CLOTH = (.80, .77, .68); RED = (.55, .05, .04)
GLOW = (1.0, .42, .05); PAPER = (.85, .80, .66)

CROPS = dict(alkanetfarmer=(.12, .09, .55), barleyfarmer=(.72, .52, .16), cabbagefarmer=(.20, .48, .10), cottonfarmer=(.90, .90, .88),
             flaxfarmer=(.22, .38, .85), hempfarmer=(.12, .34, .06), hollyhockfarmer=(.82, .12, .38), wheatfarmer=(.88, .58, .12),
             wisteriafarmer=(.50, .27, .80), wolfsbanefarmer=(.22, .07, .50), berryfarmer=(.55, .02, .09))
SICKLE = ('barleyfarmer', 'wheatfarmer', 'flaxfarmer')

# job: (hat, hat colour, right-hand tool, left-hand item, item colour, apron colour)
KIT = {n: ('straw', c, 'sickle' if n in SICKLE else 'knife' if n == 'cabbagefarmer' else None, 'basket', c, None) for n, c in CROPS.items()}
KIT.update(
    chickenfarmer=('straw', RED, None, 'hen', None, CLOTH),
    composter=('straw', (.16, .10, .04), 'fork', None, None, None),
    beekeeper=('keep', None, None, 'jar', (.95, .50, .04), None),
    forester=('feather', (.06, .20, .05), 'axe', None, None, None),
    woodcutter=('beanie', (.50, .06, .04), 'axe', 'logs', None, None),
    fisherman=('bucket', (.42, .38, .20), 'rod', 'fish', None, None),
    cook=('toque', (.90, .90, .90), 'ladle', 'pan', None, (.85, .85, .83)),
    firepit=('scarf', (.60, .14, .03), 'torch', 'pan', None, LEATHER),
    grinder=('scarf', (.82, .80, .72), None, 'sack', CLOTH, CLOTH),
    blastfurnace=('goggles', LEATHER, 'tongs', None, None, LEATHER),
    bloomery=('goggles', DWOOD, 'tongs', None, None, LEATHER),
    smelter=('goggles', (.10, .09, .09), 'tongs', None, None, LEATHER),
    kiln=('goggles', (.33, .13, .06), 'shovel', None, None, LEATHER),
    glassblower=('goggles', (.12, .22, .30), 'blowpipe', None, None, LEATHER),
    coppersmith=('goggles', (.50, .19, .07), 'hammer', 'pot', (.62, .24, .09), LEATHER),
    metallathe=('goggles', (.16, .18, .22), 'wrench', None, None, (.10, .14, .22)),
    tinkerer=('goggles', (.30, .16, .05), 'wrench', 'gear', GOLD, LEATHER),
    engineer=('hardhat', (.85, .52, .04), 'wrench', 'scroll', (.12, .28, .62), None),
    gunsmith=('goggles', (.08, .08, .10), 'pistol', None, None, (.12, .11, .11)),
    trapfixer=('flatcap', (.25, .20, .12), 'hammer', 'gear', IRON, None),
    tabulator=('visor', (.05, .30, .16), None, 'book', (.08, .20, .42), None),
    printingpress=('visor', (.10, .10, .12), None, 'sheets', None, (.12, .12, .14)),
    cottonengine=('scarf', (.78, .78, .80), None, 'spool', (.92, .92, .90), CLOTH),
    waterpump=('flatcap', (.10, .24, .42), 'wrench', 'pail', (.06, .26, .60), None),
    watergatherer=('scarf', (.10, .35, .62), 'pail', 'pail', (.06, .26, .60), None),
    constructor=('hardhat', (.85, .30, .02), 'hammer', 'bricks', None, None),
    jobblockcrafter=('flatcap', (.32, .18, .07), 'saw', None, None, LEATHER),
    jobblockcrafteradvanced=('flatcap', (.10, .17, .30), 'saw', 'gear', IRON, LEATHER),
    chestmaker=('flatcap', (.20, .25, .10), 'saw', 'chest', None, LEATHER),
    stonemason=('flatcap', (.36, .36, .36), 'hammer', 'bricks', (.45, .45, .43), LEATHER),
    fletcher=('feather', (.40, .07, .05), None, 'arrows', None, LEATHER),
    roper=('scarf', (.45, .32, .14), None, 'rope', None, None),
    tailor=('beret', (.40, .08, .28), 'scissors', 'spool', (.62, .06, .10), None),
    dyer=('scarf', (.50, .10, .55), None, 'pail', (.70, .05, .45), (.40, .25, .55)),
    tanner=('flatcap', (.30, .13, .05), 'knife', 'hide', None, LEATHER),
    potter=('scarf', (.50, .22, .10), None, 'pot', (.58, .22, .09), (.45, .33, .22)),
    papermaker=('beret', (.75, .72, .62), None, 'sheets', None, CLOTH),
    artist=('beret', (.08, .10, .40), 'brush', 'palette', None, (.80, .78, .74)),
    jeweller=('visor', (.35, .06, .30), None, 'gem', (.05, .55, .70), (.14, .06, .16)),
    alchemist=('wizard', (.14, .06, .36), None, 'flask', (.10, .80, .22), None),
    researcher=('mortar', (.05, .06, .10), None, 'flask', (.10, .40, .90), None),
    scribe=('mortar', (.25, .04, .05), 'quill', 'book', (.30, .05, .05), None),
    writer=('beret', (.10, .28, .18), 'quill', 'book', (.06, .22, .14), None),
    sanctifier=('mitre', (.86, .82, .72), 'staff', None, None, None),
    trader=('turban', (.60, .10, .06), None, 'purse', GOLD, None),
    miner=('minerhelm', (.62, .42, .05), 'pickaxe', None, None, None),
    bowguard=('kettle', IRON, 'bow', None, None, None),
    crossbowguard=('morion', IRON, 'crossbow', None, None, None),
    musketguard=('plumed', (.07, .10, .32), 'musket', None, None, None),
    handcannonguard=('morion', (.20, .20, .23), 'handcannon', None, None, None),
    slingguard=('kettle', LEATHER, 'sling', None, None, None),
    grenadelauncherguard=('kettle', (.12, .17, .10), None, 'bomb', None, None),
    poisonguard=('cowl', (.08, .20, .07), None, 'flask', (.45, .06, .70), None),
    hempfarmer=('straw', CROPS['hempfarmer'], 'hempsickle', 'hempbundle', None, None),
    hempworker=('scarf', (.16, .24, .10), 'snips', 'hempbud', None, (.25, .18, .095)),
    baker=('toque', (.92, .84, .68), 'pin', 'loaf', None, (.80, .72, .58)),
    brewer=('flatcap', (.48, .30, .07), 'ladle', 'pail', (.82, .50, .08), (.30, .13, .05)),
    herbalist=('cowl', (.20, .36, .16), None, 'flask', (.30, .62, .18), (.62, .56, .40)),
    clockmaker=('goggles', (.46, .32, .09), 'tweezers', 'gear', GOLD, (.16, .10, .20)),
    machinist=('flatcap', (.10, .12, .16), 'wrench', 'gear', STEEL, (.10, .16, .30)),
    concreteworker=('hardhat', (.88, .62, .04), 'shovel', 'sack', (.60, .58, .52), None),
    electrician=('hardhat', (.08, .22, .55), 'wrench', 'spool', (.62, .24, .09), None),
    chemist=('goggles', (.75, .75, .72), None, 'flask', (.12, .70, .30), (.86, .86, .84)),
    armourer=('visor', (.12, .20, .10), 'hammer', 'gear', IRON, (.10, .12, .09)),
    rifleman=('kettle', (.13, .19, .09), 'rifle', None, None, None),
    gunner=('kettle', (.30, .28, .16), 'machinegun', None, None, None))
# Professions of the industrial age and the game's model whose clothes they start from.
NEW = dict(baker='cook', brewer='coppersmith', herbalist='forester', clockmaker='tinkerer', machinist='metallathe', concreteworker='constructor', electrician='engineer', chemist='researcher', armourer='gunsmith', rifleman='musketguard', gunner='handcannonguard', hempworker='researcher')


def A(*c):
    return np.array(c[0] if len(c) == 1 else c, float)


def hat(m, kind, col):
    col = A(col)

    def L(rings, c, n=2.3, seg=16, **k):
        m.loft('Head', [(y, cx, 0, hx, hz) for y, cx, hx, hz in rings], A(c), n=n, seg=seg,
               shade=lambda t, i: .86 + .14 * t + (.03 if i % 2 else -.02), **k)

    def B(c, h, cc, **k):
        m.box('Head', c, h, A(cc), **k)

    if kind == 'straw':
        L([(.866, 0, .238, .232), (.874, 0, .246, .240), (.886, 0, .155, .150)], STRAW)
        L([(.880, 0, .150, .146), (.935, 0, .142, .138), (.972, 0, .112, .108), (.984, 0, .06, .058)], A(STRAW) * 1.08)
        L([(.884, 0, .155, .151), (.910, 0, .152, .148)], col * .8)
        for i in range(3):
            m.blob('Head', (.112 - i * .028, .915 + .016 * (i % 2), .128), (.021, .021, .017), col * (1 + .15 * (i % 2)), seg=6, rows=3)
        B((.05, .905, .140), (.030, .007, .006), (.10, .28, .05), rz=.5)
    elif kind in ('goggles', 'beanie'):
        L([(.848, -.004, .145, .141), (.878, -.004, .148, .144), (.925, -.004, .132, .128), (.958, -.004, .08, .078)], col)
        if kind == 'beanie':
            L([(.846, 0, .151, .147), (.852, 0, .156, .152), (.884, 0, .156, .152), (.890, 0, .150, .146)], col * .65)
            m.blob('Head', (-.004, .978, 0), (.030, .030, .030), A(CLOTH))
        else:
            L([(.866, 0, .151, .147), (.886, 0, .151, .147)], DARK)
            for s in (-1, 1):
                B((.155, .878, s * .045), (.012, .026, .032), A(GOLD) * .7)
                B((.168, .878, s * .045), (.003, .018, .023), (.25, .60, .75))
            B((.155, .878, 0), (.006, .006, .014), A(GOLD) * .6)
    elif kind in ('hardhat', 'minerhelm'):
        L([(.852, .012, .172, .160), (.860, .012, .174, .162), (.868, 0, .150, .146)], col * .85)
        L([(.862, 0, .149, .145), (.905, 0, .146, .142), (.950, 0, .115, .112), (.972, 0, .06, .058)], col)
        B((0, .968, 0), (.105, .010, .014), col * 1.15)
        if kind == 'minerhelm':
            B((.158, .905, 0), (.016, .026, .028), IRON)
            B((.178, .905, 0), (.005, .018, .020), (1.0, .88, .42))
            L([(.866, 0, .153, .149), (.880, 0, .153, .149)], LEATHER)
    elif kind == 'toque':
        L([(.858, 0, .148, .144), (.930, 0, .146, .142)], col * .92)
        L([(.925, 0, .150, .146), (.965, -.004, .188, .182), (1.015, -.010, .196, .190), (1.052, -.014, .150, .146), (1.066, -.014, .07, .07)], col, pleat=.035)
    elif kind == 'feather':
        L([(.852, .030, .190, .146), (.866, .036, .205, .158), (.884, 0, .150, .146)], col * .7)
        L([(.870, 0, .148, .144), (.920, -.006, .135, .126), (.975, -.022, .085, .05), (.990, -.03, .05, .02)], col)
        for i in range(4):
            B((-.015 - i * .034, .925 + i * .034, .132 + i * .004), (.026, .013 - i * .002, .004), (.85, .12, .05) if i % 2 else (.95, .80, .30), rz=2.3)
    elif kind == 'bucket':
        L([(.838, 0, .196, .190), (.846, 0, .198, .192), (.884, 0, .150, .146)], col * .9)
        L([(.880, 0, .149, .145), (.945, 0, .132, .128), (.955, 0, .11, .106)], col)
        L([(.884, 0, .153, .149), (.902, 0, .150, .146)], LEATHER)
        B((.10, .912, .118), (.018, .006, .006), RED, rz=.7)
    elif kind == 'flatcap':
        L([(.856, 0, .147, .143), (.880, 0, .152, .148), (.915, .010, .158, .154), (.938, .004, .12, .118), (.944, 0, .06, .06)], col)
        B((.172, .872, 0), (.044, .006, .092), col * .6, rz=-.18, taper=.8)
        m.blob('Head', (.004, .946, 0), (.014, .009, .014), col * .6, seg=6, rows=3)
    elif kind == 'beret':
        L([(.860, 0, .146, .142), (.878, 0, .148, .144)], col * .55)
        L([(.874, 0, .148, .144), (.902, -.018, .192, .184), (.930, -.026, .170, .164), (.948, -.026, .09, .088)], col)
        B((-.026, .960, 0), (.006, .016, .006), col * .6)
    elif kind == 'scarf':
        L([(.846, -.002, .146, .142), (.885, -.004, .148, .144), (.925, -.010, .128, .124), (.944, -.014, .07, .068)], col)
        L([(.850, 0, .150, .146), (.872, 0, .150, .146)], col * .62)
        m.blob('Head', (-.160, .850, 0), (.026, .024, .030), col * .7, seg=6, rows=3)
        for s in (-1, 1):
            B((-.172, .800, s * .026), (.008, .050, .018), col * .85, rz=-.15)
        for s in (-1, 0, 1):
            B((.130, .900, s * .06), (.004, .007, .007), CLOTH, rz=.5)
    elif kind == 'visor':
        L([(.858, 0, .147, .143), (.890, 0, .147, .143)], LEATHER)
        B((.190, .870, 0), (.052, .004, .105), col, rz=-.22, taper=.75)
        B((.150, .878, 0), (.004, .009, .030), GOLD)
    elif kind == 'mortar':
        L([(.856, 0, .147, .143), (.920, 0, .140, .136)], col * .8)
        B((0, .934, 0), (.185, .009, .185), col, ry=.35)
        B((.10, .946, .04), (.095, .003, .004), GOLD, ry=-.4)
        B((.186, .905, .078), (.006, .042, .006), GOLD)
        B((.186, .855, .078), (.010, .016, .010), A(GOLD) * .8)
    elif kind == 'wizard':
        L([(.860, 0, .240, .232), (.868, 0, .246, .238), (.884, 0, .155, .150)], col * .75)
        L([(.876, 0, .150, .146), (.950, -.012, .112, .108), (1.04, -.040, .070, .066), (1.12, -.085, .036, .034), (1.165, -.130, .012, .012)], col)
        L([(.880, 0, .156, .152), (.906, -.002, .146, .142)], A(GOLD) * .9)
        for y, z, x in ((.945, .04, .098), (.985, -.03, .072), (.935, -.07, .080)):
            B((x, y, z), (.006, .010, .010), GOLD, rz=.4)
    elif kind == 'mitre':
        L([(.856, 0, .147, .143), (.884, 0, .150, .146)], GOLD)
        L([(.880, 0, .146, .142), (.965, 0, .138, .134), (1.05, 0, .085, .070), (1.095, 0, .03, .012)], col)
        B((.140, .965, 0), (.005, .065, .010), GOLD, rz=.12)
        B((.140, .975, 0), (.006, .010, .042), GOLD, rz=.12)
    elif kind == 'turban':
        for i, (y, r) in enumerate(((.868, .168), (.902, .172), (.934, .150))):
            L([(y - .024, -.004, r * .86, r * .84), (y - .008, -.004, r, r * .97), (y + .010, -.004, r, r * .97), (y + .024, -.004, r * .84, r * .82)], col * (1.0 if i % 2 else .78))
        m.blob('Head', (-.004, .962, 0), (.085, .030, .083), col)
        B((.172, .905, 0), (.008, .018, .016), (.05, .55, .35))
        B((.170, .955, 0), (.005, .042, .012), CLOTH, rz=.1)
    elif kind == 'kettle':
        L([(.848, 0, .208, .200), (.856, 0, .212, .204), (.878, 0, .152, .148)], col * .8)
        L([(.872, 0, .150, .146), (.920, 0, .140, .136), (.962, 0, .095, .092), (.978, 0, .04, .04)], col)
        B((0, .972, 0), (.115, .008, .010), col * 1.25)
        for i in range(6):
            a = math.pi * (i + .5) / 3
            B((.152 * math.cos(a), .888, .148 * math.sin(a)), (.007, .007, .007), col * 1.5)
        for s in (-1, 1):
            B((.04, .745, s * .128), (.007, .100, .005), LEATHER, rz=.12)
    elif kind == 'morion':
        L([(.858, 0, .200, .160), (.866, 0, .206, .164), (.884, 0, .150, .146)], col * .8)
        B((.205, .878, 0), (.040, .006, .055), col * .85, rz=.45, taper=.3)
        B((-.205, .878, 0), (.040, .006, .050), col * .85, rz=-.45)
        L([(.876, 0, .149, .145), (.930, 0, .136, .130), (.975, 0, .085, .080), (.988, 0, .04, .04)], col)
        for i in range(7):
            a = math.pi * (i + .5) / 7
            B((.135 * math.cos(a), .895 + .120 * math.sin(a), 0), (.034, .018, .007), RED if i % 2 else A(RED) * .8, rz=a + math.pi / 2)
    elif kind == 'plumed':
        L([(.862, 0, .212, .205), (.870, 0, .218, .210), (.886, 0, .155, .150)], col * .75)
        L([(.880, 0, .149, .145), (.945, 0, .138, .134), (.958, 0, .10, .098)], col)
        L([(.884, 0, .154, .150), (.904, 0, .152, .148)], GOLD)
        B((.0, .900, .195), (.17, .034, .006), col * .85)
        for i in range(5):
            m.blob('Head', (.05 - i * .050, .955 + .030 * math.sin(i * .8), .120), (.036, .024, .020), A(.90, .88, .84) * (1 - .07 * (i % 2)), seg=6, rows=3)
    elif kind == 'cowl':
        seg = 14
        grid = []
        for x, o in ((.142, .012), (.110, .032), (.0, .040), (-.10, .030), (-.165, -.030)):
            grid.append([(x, .775 + (.145 + o) * math.sin(a), (.128 + o) * math.cos(a)) for a in np.linspace(-.95, math.pi + .95, seg + 1)])
        for i in range(4):
            for q in range(seg):
                c = col * ((.72 if i == 0 else 1) * (.94 + .06 * (q % 2)))
                for outer in (False, True):
                    v = [m.v(p, c * (1 if outer else .45), 'Head') for p in (grid[i][q], grid[i][q + 1], grid[i + 1][q + 1], grid[i + 1][q])]
                    m.t += [(v[0], v[1], v[2]), (v[0], v[2], v[3])] if outer else [(v[0], v[2], v[1]), (v[0], v[3], v[2])]
        o = m.v((-.175, .78, 0), col * .8, 'Head')
        for q in range(seg):
            a, b = m.v(grid[4][q], col * .85, 'Head'), m.v(grid[4][q + 1], col * .85, 'Head')
            m.t.append((o, a, b))
    else:
        raise ValueError(f'unknown hat {kind}')


class Tool:
    """Draws planar tools in a frame whose u axis points along the handle, held by one hand."""

    def __init__(s, m, side, z, angle):
        s.m, s.b, s.z, s.a, s.o = m, 'Hand' + side, z, angle, (.012, -.150)

    def at(s, u, v):
        c, n = math.cos(s.a), math.sin(s.a)
        return s.o[0] + u * c - v * n, s.o[1] + u * n + v * c

    def rod(s, u0, v0, u1, v1, w, col, dz=0, t=None, taper=1):
        (x0, y0), (x1, y1) = s.at(u0, v0), s.at(u1, v1)
        s.m.box(s.b, ((x0 + x1) / 2, (y0 + y1) / 2, s.z + dz), (math.hypot(x1 - x0, y1 - y0) / 2, w, w if t is None else t), A(col), rz=math.atan2(y1 - y0, x1 - x0), taper=taper)

    def ball(s, u, v, r, col):
        x, y = s.at(u, v)
        s.m.blob(s.b, (x, y, s.z), (r, r, r), A(col), seg=8, rows=4)


ANGLES = {'rod': 1.0, 'fork': 1.35, 'hoe': 1.35, 'shovel': 1.35, 'staff': 1.45, 'bow': .05, 'musket': -1.2, 'rifle': -1.2, 'machinegun': -1.2, 'crossbow': -1.2, 'handcannon': -1.2, 'pistol': -.9, 'torch': .95, 'sling': -1.2}


# ---------------------------------------------------------------- the hemp people: closed gloved hands and things that fit into them
GLOVES = dict(hempworker=(.050, .075, .060), hempfarmer=(.44, .27, .12))
ROLLED = {'hempworker': .13, 'hempfarmer': .06}                  # height on the forearm where the rolled sleeve ends
WRIST = -.14                                                     # the joint of the hand; grip and pinch are seen from it as (front, up, towards the palm)
GRIP, PINCH = (0, -.060, .025), (.043, -.096, .036)
ARM = dict(hempworker=.291, hempfarmer=.3125)                    # how far out the arms of the source models are (gen.Source.arm); the bones are at .26
SICKLE_EDGE, BLADE, BUD = (.190, -.060, .150), (.128, -.142, .030), (.060, -.144, .036)          # where the sickle cuts, the snips cut and the flower sits


def unit(v):
    v = np.array(v, float); return v / np.linalg.norm(v)


def tube(m, b, pts, radii, col, sides=6):
    """Round rod along a path, closed at both ends."""
    P = np.array(pts, float); radii = np.broadcast_to(radii, len(P)); d = np.gradient(P, axis=0); d /= np.linalg.norm(d, axis=1)[:, None]
    u = unit(np.cross(d[0], (0, 0, 1) if abs(d[0][2]) < .8 else (1, 0, 0))); rows = []
    for q, t, r in zip(P, d, radii):
        u = unit(u - t * (u @ t)); v = np.cross(t, u); rows.append([m.v(q + r * (math.cos(a) * u + math.sin(a) * v), A(col), b) for a in np.arange(sides) * 2 * math.pi / sides])
    for low, high in zip(rows, rows[1:]):
        for k in range(sides):
            n = (k + 1) % sides; m.t += [(low[k], low[n], high[n]), (low[k], high[n], high[k])]
    for row, q, flip in ((rows[0], P[0], True), (rows[-1], P[-1], False)):
        o = m.v(q, A(col), b); m.t += [(o, row[(k + 1) % sides], row[k]) if flip else (o, row[k], row[(k + 1) % sides]) for k in range(sides)]


def leaflet(m, b, at, along, up, size, col, teeth=4):
    """Serrated leaflet, bent down along its length, with a paler underside."""
    along, up = unit(along), A(up); side = unit(np.cross(up, along)); up = np.cross(along, side); at = A(at)
    mid = [at + along * size * t - up * size * .28 * t * t for t in np.linspace(0, 1, teeth + 1)]
    wide = lambda t: size * .088 * math.sin(math.pi * min(1, .04 + .96 * t) ** .85)
    for face, c in ((1, A(col)), (-1, A(col) * (1.25, 1.15, 1.3))):
        spine = [m.v(q, c * 1.12, b) for q in mid]
        for s in (-1, 1):
            low = [m.v(q + side * s * wide(k / teeth) * .85, c, b) for k, q in enumerate(mid)]
            for k in range(teeth):
                tip = m.v(mid[k] + (mid[k + 1] - mid[k]) * .80 + side * s * wide((k + .7) / teeth) * 1.30 + up * size * .02, c * .96, b)
                for f in ((spine[k], low[k], tip), (spine[k], tip, low[k + 1]), (spine[k], low[k + 1], spine[k + 1])): m.t.append(f if s * face < 0 else f[::-1])


def fan(m, b, at, out, size, col, fingers=5, up=(0, 1, 0), stem=.35):
    """Palmate leaf on its stalk; `out` is where it points, `up` its upper side."""
    out, up = unit(out), unit(up); side = np.cross(up, out); at = A(at); hub = at + out * size * stem
    if stem: tube(m, b, (at, hub), (size * .012, size * .009), A(col) * .9, 3)
    for j in range(-(fingers // 2), fingers // 2 + 1):
        a = j * (.50 if fingers > 5 else .62); leaflet(m, b, hub, out * math.cos(a) + side * math.sin(a), up, size * (1 - .19 * abs(j)), A(col) * (1 + .05 * (j % 2)), 4 if size > .16 else 2)


def cola(m, b, low, high, r, count, seed=0, sugar=5, tint=(.25, .40, .10)):
    """Hemp flower: overlapping pointed calyxes around the stem, rust pistils and narrow sugar leaves between them."""
    rnd = np.random.default_rng(seed); low, high = A(low), A(high); d = unit(high - low); size = np.linalg.norm(high - low); u = unit(np.cross(d, (.3, .1, 1))); v = np.cross(d, u)
    tube(m, b, (low, high - d * size * .1), (r * .34, r * .18), A(tint) * .8, 5)
    for i in range(count):
        t = (i + .5) / count; a = i * 2.39996 + rnd.uniform(-.25, .25); o = math.cos(a) * u + math.sin(a) * v; w = r * (math.sin(math.pi * (.24 + .72 * t)) ** .75) * (1 + .22 * math.sin(2 * a + 9 * t + seed)) * rnd.uniform(.80, 1.15)
        q = low + d * size * t * .96 + o * w * .55; axis = unit(o * (1 - .65 * t) + d * .85); k = r * .46 * rnd.uniform(.85, 1.2); c = A(tint) * rnd.uniform(.78, 1.28) * (1, 1, rnd.uniform(.8, 1.3))
        e = unit(np.cross(axis, d + (.01, .02, .03))); f = np.cross(axis, e); foot, tip = m.v(q - axis * k * .3, c, b), m.v(q + axis * k * 2.3, c * 1.12, b); belly = [m.v(q + axis * k * .75 + (e * math.cos(j * 1.5708) + f * math.sin(j * 1.5708)) * k * .85, c, b) for j in range(4)]
        for j in range(4): n = (j + 1) % 4; m.t += [(foot, belly[n], belly[j]), (belly[j], belly[n], tip)]
        if i % 3 == 0:
            hair = [q + axis * k * 1.7, q + axis * k * 1.8 + e * k * .16, q + axis * k * 2.7 + (o + e * rnd.uniform(-1, 1)) * k * .5]
            for tri in (hair, hair[::-1]): m.t.append(tuple(m.v(h, (.66, .27, .06), b) for h in tri))
    for i in range(sugar):
        a = i * 2.2 + 1; o = math.cos(a) * u + math.sin(a) * v; t = .10 + .70 * i / max(1, sugar); leaflet(m, b, low + d * size * t + o * r * .5, o * .8 + d * .8, d - o * .5, r * 2.0, (.10, .24, .04), 3)


def hemp(m, b, low, high, seed, size=.20, side=(0, 0, 1), flowers=26, pairs=6, sugar=(3, 7)):
    """Cut hemp stalk: bare foot, leaves crosswise in pairs, flowers on the side shoots and a long one at the top."""
    rnd = np.random.default_rng(seed); low, high = A(low), A(high); d = unit(high - low); L = np.linalg.norm(high - low); u = unit(np.cross(d, side)); v = np.cross(d, u); green, wood = A(.12, .29, .045), A(.30, .38, .13)
    tube(m, b, [low + (high - low) * t + u * .012 * math.sin(5 * t) for t in np.linspace(0, .86, 6)], np.linspace(.0085, .0035, 6), wood, 6); tube(m, b, (low - d * .001, low), .0075, (.80, .76, .55), 6)
    for k in range(6 - pairs, 6):
        t = .34 + .095 * k; a = k * 1.57 + rnd.uniform(-.3, .3)
        for s in (-1, 1):
            o = s * (math.cos(a) * u + math.sin(a) * v); q = low + (high - low) * t; reach_ = L * (.17 - .018 * k); tip = q + o * reach_ * .55 + d * reach_
            fan(m, b, q, o + d * .15, size * (1.1 - .09 * k) * rnd.uniform(.85, 1.1), green * rnd.uniform(.85, 1.2), 7 if k < 3 else 5, d - o * .2)
            tube(m, b, (q, q + (tip - q) * .5 + o * .01, tip), (.0035, .003, .002), wood, 4); cola(m, b, q + (tip - q) * .55, tip + d * .025, .015, flowers, seed * 31 + k * 2 + s, sugar[0])
    cola(m, b, low + d * L * .84, high, .021, flowers * 2, seed + 7, sugar[1])


def glove(m, name, S, z):
    """Closed hand built around the wrist joint: three fingers round a handle, index finger and thumb in a pinch."""
    sd = 1 if S == 'R' else -1; b, c = 'Hand' + S, A(GLOVES[name]); at = lambda x, y, n: (x, WRIST + y, z - sd * n); work = name == 'hempfarmer'
    cuff = [(-.150, .021, .020), (-.128, .027, .025), (-.100, .029, .027), (-.075, .032, .030)] + ([(-.030, .043, .041), (-.022, .044, .042)] if work else [(-.068, .034, .032), (-.062, .034, .032)])
    m.loft('LowerArm' + S, [(y, 0, z, hx, hz) for y, hx, hz in cuff], c * .92, n=2.2, seg=10)
    m.loft(b, [(WRIST + y, x, z - sd * n, hx, hz) for y, x, n, hx, hz in ((-.074, .001, .006, .036, .011), (-.060, .002, .003, .041, .015), (-.030, .003, .001, .038, .017), (.0, .001, 0, .028, .020), (.016, 0, 0, .018, .015))], c, n=2.6, seg=12)
    for i, r in enumerate((.0098, .0102, .0098, .0086)):
        x = .030 - i * .0198; k = c * (.97 + .04 * (i % 2)); long = (1, 1.04, 1, .88)[i]
        if i == 0: path = ((x, -.066, .001), (x + .002, -.090, .006), (x + .006, -.105, .020), (x + .009, -.105, .033))
        else: path = ((x, -.064, .001), (x, -.064 - .022 * long, .009), (x, -.064 - .024 * long, .031), (x, -.052, .044), (x, -.040, .038))
        tube(m, b, [at(*q) for q in path], [r * 1.06, r * 1.05, r, r * .92, r * .72][:len(path)], k, 7)
        if work: m.blob(b, at(x, -.070, -.004), (.0095, .0085, .0060), c * .62, seg=6, rows=3)                        # worn knuckles
    tube(m, b, [at(*q) for q in ((.026, -.018, .006), (.047, -.045, .017), (.053, -.072, .030), (.050, -.094, .040))], (.0135, .0130, .0110, .0080), c * 1.03, 7)
    if work: m.loft('LowerArm' + S, [(-.056, 0, z, .0385, .0365), (-.054, 0, z, .0415, .0395), (-.047, 0, z, .0425, .0405), (-.045, 0, z, .0400, .0380)], c * .55, n=2.2, seg=10); m.box(b, at(.0, -.030, -.0165), (.026, .003, .001), c * .55)


def outfit(m, name, chest, hip, zs, female):
    """Straps, ties and the split skirt of the crafter's canvas apron; chest and hip give the front of the body at (height, side)."""
    if name != 'hempworker': return
    c = A(KIT[name][5]); seam, brass = c * .50, (.62, .46, .14); w = .072 if female else .084
    for s in (-1, 1):
        over = [(chest(y, s * w) + .014, y, s * w) for y in (.440, .500, .545)] + [(.075, .600, s * w), (0, .622, s * w * .98), (-.080, .592, s * w * .85), *((-chest(y, z) - .006, y, s * z) for y, z in ((.500, .035), (.400, -.030), (.270, -.075), (.150, -.105)))]
        for a, b in zip(over, over[1:]): strap(m, 'Torso', a, b, .012, c * .80)
        x = chest(.440, s * w) + .019; m.box('Torso', (x, .440, s * w), (.003, .011, .014), brass); m.box('Torso', (x + .002, .440, s * w), (.002, .006, .008), c * .5)
    rows, back_ = 14, lambda y: -hip(y) - .008                    # the skirt is split so that each half follows its leg; its top hides under the hem of the shirt
    for s in (-1, 1):
        q = [[((.126 if female else .136) - .034 * (k / 5) ** 2.4 - .032 * min(1, max(0, i - 3) / 4) + .006 * (i / rows) * math.sin(k * 1.9 + s), -.050 - .029 * i, s * (.004 + .0285 * k)) for k in range(6)] for i in range(rows + 1)]
        for back in (False, True):
            v = [[m.v((x - .004 * back, y, z), c * ((.55 if i in (rows, rows - 1) or k in (0, 5) else 1) * (.8 if back else 1)), 'UpperLeg' + ('R' if s > 0 else 'L')) for k, (x, y, z) in enumerate(row)] for i, row in enumerate(q)]
            for i in range(rows):
                for k in range(5): f = [(v[i][k], v[i + 1][k], v[i + 1][k + 1]), (v[i][k], v[i + 1][k + 1], v[i][k + 1])]; m.t += [t[::-1] for t in f] if (s > 0) != back else f
    for s in (-1, 1): strap(m, 'Hips', (hip(.035, .10) + .012, .035, s * .10), (-.02, .035, s * (.155 if female else .178)), .010, c * .8); strap(m, 'Hips', (-.02, .035, s * (.155 if female else .178)), (back_(.035), .035, s * .02), .010, c * .8)
    for s in (-1, 1):                                                                                                          # bow at the back
        tube(m, 'Hips', [(back_(y) - o, y, s * z) for y, z, o in ((.036, .002, .004), (.052, .022, .010), (.050, .044, .010), (.032, .046, .008), (.026, .022, .008), (.034, .002, .004))], (.004, .006, .006, .006, .006, .004), c * .85, 6)
        strap(m, 'Hips', (back_(.034), .034, s * .004), (back_(-.045), -.045, s * .026), .007, c * .85)
    m.box('Hips', (back_(.036) - .005, .036, 0), (.006, .009, .009), c * .75)
    x = chest(.27) + .026; tube(m, 'Torso', ((x, .275, .034), (x + .002, .312, .036)), .0045, (.72, .55, .10), 6); tube(m, 'Torso', ((x, .275, .020), (x + .001, .305, .019)), .0040, STEEL, 6)          # pencil and steel tool in the bib pocket


def strap(m, b, a, c, wide, col):
    """Flat band between two points, facing away from the middle of the body."""
    a, c = A(a), A(c); d = unit(c - a); mid = (a + c) / 2; out = unit(np.array((mid[0], .6 * (mid[1] - .52) if mid[1] > .56 else 0, mid[2] * .2)) + 1e-6); side = unit(np.cross(d, out)) * wide; out = unit(np.cross(side, d)) * .0035; a, c = a - d * .003, c + d * .003
    P = [q + e * side + f * out for q in (a, c) for e, f in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for f in ((0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)): i = [m.v(P[k], col, b) for k in f]; m.t += [(i[0], i[2], i[1]), (i[0], i[3], i[2])]


def held(m, kind, z, side):
    """Tools and goods of the hemp people, drawn where the closed hand holds them. False for any other kind."""
    b = 'Hand' + side; sd = 1 if side == 'R' else -1; at = lambda x, y, n: (x, WRIST + y, z - sd * n); g = lambda x, y, n: at(GRIP[0] + x, GRIP[1] + y, GRIP[2] + n); p = lambda x, y, n: at(PINCH[0] + x, PINCH[1] + y, PINCH[2] + n)
    if kind == 'hempsickle':
        tube(m, b, [g(x, 0, 0) for x in (-.075, -.068, -.045, 0, .040, .062, .070)], (.009, .0135, .0120, .0125, .0115, .0125, .010), A(WOOD) * 1.5, 9); tube(m, b, (g(.066, 0, 0), g(.082, 0, 0)), .0115, IRON, 9)
        a = np.linspace(0, 1, 13); back = [(.080 + .135 * math.sin(2.75 * t) ** .85 * (1 - .10 * t) if 0 < t else .080, .235 * (1 - math.cos(2.35 * t)) / 1.70) for t in a]; wide = .030 * (1 - a) ** .50 + .002
        rows = []
        for i, (x, n) in enumerate(back):
            q = np.array(back[min(i + 1, 12)]) - back[max(i - 1, 0)]; q = q / np.linalg.norm(q); inner = np.array((x, n)) + np.array((-q[1], q[0])) * wide[i]
            rows.append([g(x, .0022, n), g(*(inner[0], 0, inner[1])), g(x, -.0022, n)])
        for (A0, B0, C0), (A1, B1, C1) in zip(rows, rows[1:]):
            for quad, col in (((A0, B0, B1, A1), STEEL), ((B0, C0, C1, B1), A(STEEL) * .9), ((C0, A0, A1, C1), IRON)):
                i = [m.v(q, A(col), b) for q in quad]; m.t += [(i[0], i[1], i[2]), (i[0], i[2], i[3])] if sd < 0 else [(i[0], i[2], i[1]), (i[0], i[3], i[2])]
    elif kind == 'snips':
        pin = (.082, -.110, .030); d = unit(np.array(BLADE) - pin); s_ = np.array((-d[1], d[0], 0)); ring = lambda c, rx, ry: [at(c[0] + rx * math.cos(a), c[1] + ry * math.sin(a), .030) for a in np.linspace(0, 2 * math.pi, 13)]
        tube(m, b, ring((.006, -.074), .031, .017), .0045, (.62, .10, .04), 6); tube(m, b, ring((.060, -.074), .015, .019), .0045, (.62, .10, .04), 6)
        tube(m, b, (at(.034, -.082, .030), at(.060, -.098, .031), at(*pin)), .0042, STEEL, 6); tube(m, b, (at(.066, -.092, .030), at(.076, -.100, .029), at(*pin)), .0042, STEEL, 6); tube(m, b, (at(pin[0], pin[1], .0255), at(pin[0], pin[1], .0345)), .0055, (.62, .46, .14), 8)
        for s in (-1, 1): tube(m, b, [at(*(np.array(pin) + d * t + s_ * s * w)) for t, w in ((-.004, .003), (.030, .0065), (.080, .0100))], (.0050, .0042, .0008), A(STEEL) * (1.1 if s > 0 else .9), 5)
    elif kind == 'hempbud':
        d = unit(np.array(BUD) - PINCH); q = lambda t: at(*(np.array(PINCH) + d * t)); tube(m, b, (q(-.020), q(.022)), (.0026, .0030), (.32, .40, .14), 6); cola(m, b, q(.018), q(.086), .021, 120, 5, 11, (.17, .25, .075))
    elif kind == 'hempjoint':                                    # lies along x with its middle in the pinch; the paper is a little fuller at the lit end
        tube(m, b, [p(x, 0, 0) for x in (-.046, -.044, -.026)], (.0036, .0040, .0041), (.72, .52, .28), 9); tube(m, b, [p(x, 0, 0) for x in (-.0265, 0, .030, .040)], (.0045, .0056, .0066, .0060), (.90, .87, .78), 10)
        tube(m, b, [p(x, 0, 0) for x in (.039, .047, .053)], (.0050, .0022, .0030), (.84, .80, .70), 7)
        for i, x in enumerate((-.018, .002, .021)): tube(m, b, (p(x, .0003, 0), p(x + .0012, .0003, 0)), .0062 + .0005 * i, (.70, .66, .55), 9)
    elif kind == 'presslever':                                   # cross handle along z, the arm runs to the pin of the press
        tube(m, b, [g(0, 0, n) for n in (-.135, -.130, .130, .135)], (.010, .0135, .0135, .010), (.06, .06, .07), 10); tube(m, b, (g(.0, 0, -.018), g(0, 0, .018)), .0185, STEEL, 10)
        tube(m, b, (g(.010, 0, 0), g(LEVER - .02, 0, 0)), (.0100, .0125), STEEL, 9); tube(m, b, (g(LEVER, 0, -.034), g(LEVER, 0, .034)), .026, (.52, .10, .06), 14); tube(m, b, (g(LEVER, 0, -.042), g(LEVER, 0, .042)), .010, STEEL, 9)
    elif kind == 'hempstalk':
        hemp(m, b, g(-HOLD, 0, 0), g(1.42 - HOLD, 0, 0), 3, flowers=16)
    elif kind == 'hempbundle':
        for i in range(3): a = i * 2.094 + .5; o = np.array((0, math.cos(a), math.sin(a))); hemp(m, b, g(*(np.array((-.42 - .02 * i, 0, 0)) - o * .018)), g(*(np.array((.56 + .03 * (i % 3), 0, 0)) + o * .080)), 20 + i, .16, (0, .3, 1), 8, 1)
        for x in (-.150, -.141): tube(m, b, [g(x, .020 * math.cos(a), .020 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 11)], .0045, (.50, .36, .16), 5)
    else:
        return False
    return True


LEVER, HOLD = .30, .52                                           # length of the press lever; how far above the cut a stalk is held


def right(m, kind, z, side='R', col=None):
    if held(m, kind, z, side): return
    if kind == 'pail':
        return left(m, 'pail', z, side, col)
    T = Tool(m, side, z, ANGLES.get(kind, .55))
    r = T.rod
    if kind == 'axe':
        r(-.12, 0, .34, 0, .011, WOOD); r(.27, .0, .27, -.045, .030, IRON, t=.014)
        r(.27, -.045, .27, -.095, .050, STEEL, t=.006); r(.27, 0, .27, .030, .022, IRON, t=.012)
    elif kind == 'pickaxe':
        r(-.12, 0, .36, 0, .012, WOOD); r(.33, -.03, .33, .03, .024, IRON, t=.017)
        for s in (-1, 1):
            r(.335, s * .03, .318, s * .105, .015, IRON, t=.012); r(.318, s * .105, .280, s * .165, .011, STEEL, t=.009, taper=.3)
    elif kind == 'hammer':
        r(-.10, 0, .24, 0, .011, WOOD); r(.23, -.060, .23, .050, .027, IRON, t=.025); r(.23, -.070, .23, -.060, .031, STEEL, t=.029)
    elif kind == 'hoe':
        r(-.68, 0, .34, 0, .010, WOOD); r(-.67, 0, -.66, .085, .010, IRON); r(-.685, .085, -.635, .085, .010, STEEL, t=.048)
    elif kind == 'shovel':
        r(-.58, 0, .34, 0, .010, WOOD); r(.34, 0, .365, 0, .034, DWOOD, t=.011); r(-.56, 0, -.72, 0, .010, STEEL, t=.052, taper=.6)
    elif kind == 'fork':
        r(-.58, 0, .40, 0, .010, WOOD); r(-.59, 0, -.575, 0, .010, IRON, t=.062)
        for s in (-.052, 0, .052):
            r(-.585, 0, -.73, 0, .006, STEEL, dz=s, taper=.4)
    elif kind == 'sickle':
        r(-.07, 0, .07, 0, .012, WOOD)
        pts = [(.07 + .095 * (1 - math.cos(a)) + .03 * math.sin(a), -.125 * math.sin(a)) for a in np.linspace(0, 2.6, 8)]
        for i in range(7):
            r(*pts[i], *pts[i + 1], .013 - i * .0012, STEEL, t=.005)
    elif kind == 'rod':
        r(-.14, 0, .12, 0, .011, DWOOD); r(.12, 0, .60, 0, .007, WOOD); r(.60, 0, .98, -.05, .004, STRAW); r(.06, -.018, .06, -.044, .019, IRON)
        x, y = T.at(.98, -.05)
        m.box(T.b, (x, y - .30, z), (.0016, .30, .0016), A(PAPER)); m.box(T.b, (x, y - .61, z), (.012, .015, .012), A(RED))
    elif kind == 'ladle':
        r(-.10, 0, .24, 0, .007, STEEL); T.ball(.26, -.012, .036, STEEL)
    elif kind == 'torch':
        r(-.14, 0, .20, 0, .012, WOOD); r(.18, 0, .23, 0, .022, DARK); T.ball(.27, 0, .040, GLOW); T.ball(.315, .006, .026, (1, .78, .18))
    elif kind == 'tongs':
        for s in (-1, 1):
            r(-.10, s * .030, .12, 0, .007, IRON); r(.12, 0, .26, s * .022, .007, IRON)
        r(.25, 0, .34, 0, .020, GLOW, t=.020); r(.335, 0, .345, 0, .014, (1, .80, .25), t=.014)
    elif kind == 'blowpipe':
        r(-.20, 0, .42, 0, .007, IRON); T.ball(.46, 0, .058, (1.0, .50, .12)); T.ball(.51, 0, .030, (1, .78, .30))
    elif kind == 'wrench':
        r(-.10, 0, .20, 0, .012, STEEL, t=.008); r(.20, 0, .24, 0, .030, IRON, t=.011)
        for s in (-1, 1):
            r(.23, s * .022, .28, s * .024, .011, STEEL, t=.011)
    elif kind == 'saw':
        r(-.06, 0, .04, 0, .030, WOOD, t=.011); r(.03, 0, .38, -.012, .038, STEEL, t=.0035, taper=.55)
        for i in range(9):
            r(.06 + i * .034, -.036 + i * .0016, .078 + i * .034, -.036 + i * .0016, .006, IRON, t=.004)
    elif kind == 'scissors':
        for s in (-1, 1):
            r(.02, s * .022, .12, 0, .007, IRON, t=.005); r(.12, 0, .26, s * -.020, .009, STEEL, t=.004, taper=.2); r(.0, s * .030, .03, s * .030, .016, RED, t=.006)
    elif kind == 'knife':
        r(-.04, 0, .05, 0, .013, WOOD); r(.05, 0, .20, 0, .019, STEEL, t=.004, taper=.35)
    elif kind == 'brush':
        r(-.08, 0, .20, 0, .006, WOOD); r(.20, 0, .225, 0, .009, STEEL); r(.225, 0, .27, 0, .011, (.85, .12, .10), taper=.4)
    elif kind == 'quill':
        r(-.04, 0, .06, 0, .004, PAPER); r(.05, 0, .25, .02, .020, (.88, .88, .86), t=.003, taper=.3); r(.05, 0, .25, .02, .003, PAPER, t=.005)
    elif kind == 'staff':
        r(-.72, 0, .62, 0, .012, GOLD); r(.58, -.07, .58, .07, .012, GOLD); r(.60, 0, .74, 0, .012, GOLD); T.ball(.58, 0, .030, (.75, .05, .06))
    elif kind == 'pistol':
        r(-.03, -.045, .02, 0, .016, WOOD); r(0, .008, .24, .008, .014, IRON, t=.012); r(.22, .008, .245, .008, .018, GOLD, t=.016); r(.0, .026, .035, .030, .009, GOLD)
    elif kind == 'handcannon':
        r(-.28, 0, .10, 0, .013, WOOD); r(.08, 0, .36, 0, .034, (.20, .20, .22)); r(.34, 0, .38, 0, .043, GOLD); r(.375, 0, .385, 0, .024, (.01, .01, .01))
    elif kind == 'musket':
        r(-.30, -.035, -.06, 0, .030, WOOD, t=.014, taper=.6); r(-.08, 0, .42, 0, .017, WOOD, t=.013); r(-.04, .019, .62, .019, .009, STEEL)
        r(-.06, .034, .0, .034, .010, GOLD); r(.60, .03, .78, .03, .008, STEEL, t=.003, taper=.2)
    elif kind == 'rifle':
        r(-.31, -.050, -.07, -.004, .034, WOOD, t=.016, taper=.55); r(-.315, -.051, -.300, -.048, .036, IRON, t=.018); r(-.08, -.004, .34, .002, .022, WOOD, t=.017)
        r(-.05, .020, .10, .020, .017, IRON, t=.014); r(.08, .020, .58, .020, .0095, (.16, .17, .19)); r(.34, .004, .36, .004, .024, IRON, t=.019)
        r(.00, -.050, .07, -.044, .018, IRON, t=.013); r(-.03, -.034, -.01, -.050, .005, IRON); r(.53, .030, .55, .046, .005, IRON); r(.02, .036, .05, .044, .007, IRON)
        r(.01, .022, .01, .022, .010, STEEL, dz=.030); r(-.005, .014, .02, .022, .006, STEEL, dz=.026)
    elif kind == 'machinegun':
        r(-.30, -.040, -.08, .000, .036, WOOD, t=.018, taper=.6); r(-.09, .006, .16, .006, .036, (.15, .16, .18), t=.026); r(.15, .010, .44, .010, .029, (.22, .24, .26))
        for u in (.20, .25, .30, .35, .40): r(u, .010, u + .012, .010, .033, (.12, .13, .14))
        r(.43, .010, .56, .010, .011, (.14, .15, .17)); r(.55, .010, .59, .010, .017, IRON); r(-.04, -.030, -.06, -.080, .014, WOOD, t=.012)
        r(.02, -.075, .10, -.075, .040, (.16, .24, .13), t=.034); r(.0, .050, .08, .050, .010, IRON); r(.40, -.010, .34, -.120, .006, IRON, dz=.030); r(.40, -.010, .34, -.120, .006, IRON, dz=-.030)
    elif kind == 'crossbow':
        r(-.16, 0, .26, 0, .019, WOOD, t=.014); r(.02, .022, .30, .022, .004, STEEL)
        limb = [(.24, .004), (.22, .10), (.17, .17)]
        for s in (-1, 1):
            for (u0, d0), (u1, d1) in zip(limb, limb[1:]):
                x, y = T.at((u0 + u1) / 2, 0)
                m.box(T.b, (x, y, z + s * (d0 + d1) / 2), (.010, .010, (d1 - d0) / 2 + .012), A(IRON))
            x, y = T.at(.13, .022)
            m.box(T.b, (x, y, z + s * .085), (.0025, .0025, .088), A(PAPER), ry=s * .30)
    elif kind == 'bow':
        pts = [(math.sin(a) * .44, .16 - math.cos(a) * .16) for a in np.linspace(-1.35, 1.35, 11)]
        for i in range(10):
            r(*pts[i], *pts[i + 1], .013 if 3 < i < 6 else .010, LEATHER if 3 < i < 6 else WOOD)
        r(*pts[0], *pts[-1], .0022, PAPER)
    elif kind == 'sling':
        r(0, 0, .26, .02, .004, LEATHER, dz=.012); r(0, 0, .26, -.02, .004, LEATHER, dz=-.012); T.ball(.28, 0, .034, (.36, .36, .35))
    elif kind == 'rag':
        for i in range(4):
            r(-.02 + i * .012, -.050 + i * .012, .085, -.040 + i * .020, .016, A(.82, .76, .62) * (1 - .09 * (i % 2)), t=.050 - i * .006, dz=(i - 1.5) * .014)
    elif kind == 'vial':
        r(-.065, 0, .045, 0, .020, (.95, .55, .10), t=.020); r(.040, 0, .075, 0, .0205, (.70, .84, .88), t=.0205); r(.075, 0, .115, 0, .010, (.70, .84, .88), t=.010); r(.115, 0, .120, 0, .014, (.80, .90, .92), t=.014)
    elif kind == 'pin':                                        # rolling pin, held in the middle
        r(-.105, 0, .105, 0, .027, A(WOOD) * 1.7, t=.027); r(-.165, 0, -.105, 0, .011, DWOOD, t=.011); r(.105, 0, .165, 0, .011, DWOOD, t=.011)
    elif kind == 'mug':
        r(-.055, 0, .060, 0, .040, A(WOOD) * 1.3, t=.040); r(.056, 0, .064, 0, .034, (.72, .46, .14), t=.034)
        for u in (-.035, .040):
            r(u - .006, 0, u + .006, 0, .0425, IRON, t=.0425)
        r(-.03, .060, .035, .060, .007, WOOD); r(-.03, .040, -.03, .062, .006, WOOD); r(.035, .040, .035, .062, .006, WOOD)
    elif kind == 'needle':
        r(-.005, 0, .085, 0, .0030, STEEL); r(-.005, 0, -.10, -.03, .0016, (.75, .10, .14)); r(-.10, -.03, -.17, .0, .0016, (.75, .10, .14))
    elif kind == 'tweezers':
        for s in (-1, 1):
            r(-.05, 0, .10, s * .010, .0035, STEEL, t=.006); r(.10, s * .010, .145, s * .002, .003, STEEL, t=.004)
    elif kind == 'seal':
        r(-.045, 0, .030, 0, .014, WOOD, t=.014); T.ball(-.055, 0, .022, A(WOOD) * 1.3); r(.028, 0, .050, 0, .026, GOLD, t=.026); r(.050, 0, .054, 0, .021, (.70, .05, .04), t=.021)
    elif kind == 'coin':
        for i in range(3):
            r(.020 + i * .010, 0, .026 + i * .010, 0, .024, A(GOLD) * (1 + .12 * i), t=.024)
    else:
        raise ValueError(f'unknown tool {kind}')


def left(m, kind, z, side='L', col=None):
    if held(m, kind, z, side): return
    b = 'Hand' + side
    c = A(col) if col is not None else None
    s = -1 if side == 'L' else 1
    x = .035

    def B(p, h, cc, **k):
        m.box(b, p, h, A(cc), **k)

    def L(rings, cc, seg=10, zz=z, **k):
        m.loft(b, [(y, x, zz, hx, hz) for y, hx, hz in rings], A(cc), n=2, seg=seg, shade=lambda t, i: .80 + .20 * t + (.05 if i % 2 else -.03), **k)

    def handle(y0, y1, w):
        for q in (-1, 1):
            B((x + q * w * .5, (y0 + y1) / 2, z), (.005, math.hypot((y1 - y0) / 2, w / 2), .005), DWOOD, rz=q * math.atan2(w, y1 - y0))

    if kind == 'basket':
        handle(-.285, -.175, .085)
        L([(-.40, .070, .058), (-.345, .092, .076), (-.285, .100, .084), (-.272, .104, .088)], (.46, .25, .08), seg=12)
        for i in range(7):
            a = i * 2.4; q = .060 if i else 0
            m.blob(b, (x + q * math.cos(a), -.258 + .010 * (i % 2), z + q * .85 * math.sin(a)), (.034, .032, .030), c * (.85 + .1 * (i % 4)), seg=6, rows=3)
    elif kind == 'pail':
        handle(-.27, -.17, .075)
        L([(-.41, .060, .060), (-.27, .080, .080)], WOOD); L([(-.385, .066, .066), (-.370, .068, .068)], IRON)
        L([(-.305, .078, .078), (-.290, .080, .080)], IRON); L([(-.272, .072, .072), (-.266, .070, .070)], c)
    elif kind == 'hen':
        z += s * .02
        m.blob(b, (x + .03, -.185, z), (.105, .070, .062), A(.88, .86, .82), seg=10); m.blob(b, (x + .125, -.105, z), (.036, .042, .032), A(.90, .88, .84))
        B((x + .128, -.060, z), (.020, .013, .006), RED); B((x + .168, -.108, z), (.015, .007, .008), (.90, .50, .05), taper=.4)
        B((x + .150, -.130, z), (.006, .012, .006), RED); B((x - .075, -.140, z), (.040, .022, .020), (.70, .66, .60), rz=-.8)
        for q in (-1, 1):
            B((x + .146, -.098, z + q * .027), (.006, .006, .004), DARK)
    elif kind == 'jar':
        L([(-.30, .052, .052), (-.22, .058, .058), (-.195, .042, .042)], c); L([(-.198, .046, .046), (-.176, .046, .046)], CLOTH)
    elif kind == 'sapling':
        L([(-.32, .042, .042), (-.22, .058, .058)], (.46, .17, .07)); B((x, -.14, z), (.007, .10, .007), WOOD)
        for i in range(4):
            m.blob(b, (x + .035 * math.cos(i * 2.1), -.06 + i * .035, z + .030 * math.sin(i * 2.1)), (.050 - i * .006, .034, .046 - i * .006), A(.09, .34, .05) * (1 + .15 * (i % 2)), seg=6, rows=3)
    elif kind == 'logs':
        for dy, dz in ((0, -.034), (0, .034), (.056, 0)):
            B((x + .01, -.215 + dy, z + dz + s * .03), (.150, .030, .030), A(WOOD) * .8)
            for q in (-1, 1):
                B((x + .01 + q * .151, -.215 + dy, z + dz + s * .03), (.002, .024, .024), (.62, .40, .18))
    elif kind == 'fish':
        B((x, -.17, z), (.002, .04, .002), PAPER); m.blob(b, (x, -.285, z), (.036, .090, .020), A(.32, .46, .56), seg=8)
        B((x, -.385, z), (.045, .020, .005), (.22, .34, .44)); B((x + .022, -.225, z + s * .016), (.005, .005, .004), DARK)
    elif kind == 'pan':
        B((x + .04, -.150, z), (.08, .009, .010), DWOOD)
        m.loft(b, [(-.178, x + .19, z, .070, .070), (-.146, x + .19, z, .088, .088)], A(DARK) * 1.4, n=2, seg=12)
        m.loft(b, [(-.146, x + .19, z, .072, .072), (-.142, x + .19, z, .070, .070)], A(.82, .45, .10), n=2, seg=10)
    elif kind == 'sack':
        zz = z + s * .02
        m.blob(b, (x, -.300, zz), (.095, .120, .080), c, seg=10, rows=5); L([(-.205, .022, .022), (-.190, .020, .020), (-.160, .042, .042)], c * .9, zz=zz)
        L([(-.205, .027, .027), (-.192, .027, .027)], LEATHER, zz=zz)
    elif kind == 'pot':
        L([(-.33, .046, .046), (-.275, .084, .084), (-.215, .078, .078), (-.180, .044, .044), (-.162, .056, .056)], c, seg=12)
        L([(-.262, .0865, .0865), (-.248, .0865, .0865)], c * .5, seg=12)
    elif kind == 'gear':
        y = -.215; B((x, y, z), (.052, .052, .011), c); B((x, y, z), (.017, .017, .013), DARK)
        for i in range(8):
            a = math.pi * i / 4; B((x + .066 * math.cos(a), y + .066 * math.sin(a), z), (.017, .015, .011), c, rz=a)
    elif kind == 'scroll':
        B((x + .04, -.150, z), (.160, .024, .024), c)
        for q in (-1, 1):
            B((x + .04 + q * .155, -.150, z), (.010, .027, .027), PAPER)
    elif kind == 'book':
        B((x + .030, -.165, z + s * .022), (.075, .098, .024), c); B((x + .036, -.165, z + s * .022), (.073, .090, .019), PAPER); B((x + .030, -.165, z + s * .047), (.030, .040, .002), GOLD); B((x + .034, -.165, z - s * .0035), (.068, .090, .0025), A(PAPER) * 1.08)
        for i in range(7):
            B((x + .034, -.235 + i * .023, z - s * .0065), (.052, .0022, .0006), DARK)
    elif kind == 'sheets':
        for i in range(4):
            B((x + .045, -.162 + i * .004, z + s * (.012 + i * .007)), (.092, .070, .0025), A(PAPER) * (1 - .10 * (i % 2)), rz=.15)
            B((x + .045, -.125 - i * .020, z + s * .0365), (.060, .003, .001), DARK, rz=.15)
    elif kind == 'spool':
        L([(-.285, .050, .050), (-.270, .050, .050)], WOOD); L([(-.270, .040, .040), (-.185, .040, .040)], c, pleat=.05); L([(-.185, .050, .050), (-.170, .050, .050)], WOOD)
    elif kind == 'bricks':
        cc = c if c is not None else A(.55, .15, .07)
        for q in (-1, 1):
            for k in (0, 1):
                B((x + .02 + q * .045, -.205 + k * .044, z + s * .03), (.042, .019, .040), cc * (.85 + .12 * ((q + k) % 2)))
    elif kind == 'chest':
        zz = z + s * .03
        B((x + .02, -.235, zz), (.085, .048, .055), WOOD); B((x + .02, -.178, zz), (.087, .014, .057), A(WOOD) * 1.25); B((x + .108, -.198, zz), (.005, .016, .014), GOLD)
        for q in (-1, 1):
            B((x + .02 + q * .055, -.222, zz), (.009, .063, .059), IRON)
    elif kind == 'arrows':
        for i, dz in enumerate((-.018, 0, .018, -.009, .009)):
            y = -.15 + (.014 if i > 2 else 0)
            B((x + .04, y, z + dz), (.215, .004, .004), WOOD); B((x + .265, y, z + dz), (.020, .009, .006), STEEL, taper=.2); B((x - .155, y, z + dz), (.032, .014, .002), RED if i % 2 else CLOTH)
        B((x + .06, -.143, z), (.010, .018, .030), LEATHER)
    elif kind == 'rope':
        for k in range(2):
            for i in range(10):
                a = math.pi * i / 5
                B((x + .064 * math.cos(a), -.235 + .080 * math.sin(a), z + (k - .5) * .026), (.015, .027, .013), A(.60, .42, .18) * (1 if i % 2 else .78), rz=a)
    elif kind == 'hide':
        B((x + .02, -.255, z + s * .016), (.080, .105, .006), (.48, .24, .10))
        for q in (-1, 1):
            for k in (-1, 1):
                B((x + .02 + q * .078, -.255 + k * .095, z + s * .016), (.026, .020, .005), (.42, .20, .08), rz=q * k * .7)
    elif kind == 'palette':
        B((x + .05, -.150, z + s * .022), (.100, .070, .005), (.55, .32, .12))
        for i, cc in enumerate(((.8, .05, .04), (.95, .65, .05), (.05, .35, .75), (.08, .5, .12), (.9, .9, .9))):
            B((x - .02 + i * .034, -.118 - .030 * (i % 2), z + s * .029), (.013, .012, .004), cc)
    elif kind == 'gem':
        m.loft(b, [(-.270, x, z, .004, .004), (-.205, x, z, .048, .048), (-.182, x, z, .034, .034)], c, n=2, seg=6, shade=lambda t, i: .75 + .5 * (i % 2))
    elif kind == 'flask':
        L([(-.335, .050, .050), (-.300, .076, .076), (-.262, .070, .070)], c, seg=12)
        L([(-.262, .070, .070), (-.215, .024, .024), (-.160, .022, .022), (-.152, .030, .030)], (.62, .78, .82), seg=12); B((x, -.142, z), (.016, .014, .016), WOOD)
    elif kind == 'purse':
        m.blob(b, (x, -.270, z), (.062, .072, .055), A(LEATHER) * 1.4, seg=8); L([(-.205, .028, .028), (-.190, .026, .026), (-.165, .044, .044)], A(LEATHER) * 1.4)
        for i in range(3):
            B((x + .058, -.262 + i * .022, z + (i - 1) * .016), (.006, .012, .012), c)
    elif kind == 'bomb':
        m.blob(b, (x, -.235, z), (.070, .070, .070), A(.045, .045, .055), seg=12, rows=6); L([(-.172, .024, .024), (-.150, .024, .024)], IRON)
        B((x + .012, -.135, z), (.005, .024, .005), PAPER, rz=-.5); m.blob(b, (x + .026, -.108, z), (.014, .014, .014), A(GLOW), seg=6, rows=3)
    elif kind == 'sheaf':                                      # bound corn, ears up
        for i in range(9):
            q, w = i * 2.4, .018 + .0052 * i
            B((x + w * math.cos(q), -.155, z + w * math.sin(q)), (.0045, .200, .0045), A(STRAW) * (.80 + .05 * (i % 5)), rz=-.28 * math.cos(q)); B((x + w * math.cos(q) * 2.1, .065, z + w * math.sin(q) * 1.4), (.011, .045, .011), c * (.85 + .07 * (i % 4)), rz=-.35 * math.cos(q))
        L([(-.178, .060, .050), (-.150, .060, .050)], (.45, .28, .10))
    elif kind == 'bunch':                                      # picked flowers
        for i in range(8):
            q, w = i * 2.4, .010 + .0065 * i
            B((x + w * .6 * math.cos(q), -.115, z + w * .6 * math.sin(q)), (.003, .110, .003), (.14, .36, .07), rz=-.3 * math.cos(q)); m.blob(b, (x + w * 1.5 * math.cos(q), .005 + .012 * (i % 3), z + w * 1.3 * math.sin(q)), (.022, .020, .022), c * (.85 + .09 * (i % 4)), seg=5, rows=2)
        L([(-.172, .026, .026), (-.150, .026, .026)], CLOTH)
    elif kind == 'cabbage':
        m.blob(b, (x, -.235, z), (.082, .078, .082), A(.40, .66, .24), seg=10, rows=5)
        for i in range(6):
            q = i * 1.05; B((x + .072 * math.cos(q), -.250, z + .072 * math.sin(q)), (.008, .058, .040), A(.16, .42, .13) * (1 + .12 * (i % 2)), ry=-q, rz=.30)
    elif kind == 'ingot':                                      # held with a short pair of pliers
        B((x + .010, -.160, z), (.075, .008, .010), IRON); B((x + .125, -.165, z), (.062, .020, .026), GLOW, taper=.9); B((x + .150, -.146, z), (.030, .002, .018), (1, .82, .30))
        B((x + .185, -.165, z), (.004, .016, .020), (1, .88, .45))
    elif kind == 'board':
        B((x + .06, -.165, z + s * .015), (.190, .013, .058), A(WOOD) * 1.9)
        for i in range(3):
            B((x + .06, -.1515, z + s * .015 + (i - 1) * .034), (.188, .0008, .0035), A(WOOD) * 1.3)
        for q in (-1, 1):
            B((x + .06 + q * .191, -.165, z + s * .015), (.001, .012, .056), A(WOOD) * 2.4)
    elif kind == 'gunpart':
        B((x + .05, -.160, z), (.085, .014, .012), WOOD, rz=.06); B((x + .12, -.148, z), (.130, .009, .009), STEEL); B((x + .015, -.140, z), (.028, .010, .014), GOLD); B((x - .035, -.185, z), (.030, .030, .013), WOOD, rz=-.5)
    elif kind == 'cloth':
        for i in range(5):
            B((x + .05, -.168 + .006 * (i % 2), z + s * .01 + (i - 2) * .032), (.110, .007, .017), c * (1 - .10 * (i % 2)))
        for i in range(4):
            B((x - .045 + i * .05, -.205, z + s * .075), (.024, .042, .005), c * (.82 + .10 * (i % 2)))
    elif kind == 'greens':
        B((x + .07, -.172, z), (.120, .008, .075), A(WOOD) * 2.0)
        for i in range(5):
            m.blob(b, (x - .01 + i * .038, -.148, z + .022 * (-1) ** i), (.024, .018, .024), A((.14, .46, .07) if i % 2 else (.86, .34, .05)) * (1 + .1 * (i % 3)), seg=6, rows=3)
    elif kind == 'loaf':
        m.blob(b, (x + .05, -.195, z), (.105, .048, .060), A(.62, .32, .10), seg=10, rows=5)
        for i in range(3):
            B((x + .005 + i * .045, -.151, z), (.007, .004, .036), (.88, .64, .32), rz=.12 * (1 - i), ry=.5)
    elif kind == 'ring':
        B((x + .05, -.172, z), (.060, .010, .050), (.16, .03, .10))
        for i in range(10):
            a = math.pi * i / 5; B((x + .05 + .026 * math.cos(a), -.154, z + .026 * math.sin(a)), (.0055, .005, .009), GOLD, ry=-a)
        B((x + .078, -.146, z), (.010, .010, .010), (.10, .65, .85), rz=.8)
    elif kind == 'comb':
        B((x + .05, -.190, z + s * .01), (.100, .050, .014), A(.90, .56, .08))
        for i in range(5):
            for k in range(3):
                B((x - .03 + i * .040 + .02 * (k % 2), -.165 - k * .024, z + s * .025), (.012, .009, .001), (.55, .28, .03))
        B((x + .05, -.136, z + s * .01), (.115, .008, .018), WOOD)
    else:
        raise ValueError(f'unknown item {kind}')
