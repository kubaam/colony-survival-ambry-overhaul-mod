"""Six tiers of undead, two looks each, on the game's monster skeleton."""
import math
import os
import random
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen
import glb

GAME = os.environ['CS_GAME'] + '/gamedata/'
BONE = np.array((.62, .56, .42)); BLOOD = np.array((.16, .008, .006)); BLACK = np.array((.012, .010, .012)); RUST = np.array((.22, .085, .035)); IRON = np.array((.13, .14, .16)); GOLD = np.array((.45, .27, .05))


def rgb(*c):
    return np.array(c, float)


def build(tier, var, tmpl):
    rnd = random.Random(tier * 10 + var)
    m = gen.Mesh(tmpl['bones'])
    female = var == 1 and tier in (25, 100, 250)
    big = tier >= 5000
    lich = tier == 25000
    skin = {25: rgb(.20, .30, .17), 100: rgb(.27, .30, .20), 250: rgb(.36, .37, .36), 1500: rgb(.16, .20, .19), 5000: rgb(.25, .29, .14), 25000: rgb(.10, .10, .13)}[tier] * (1 if var == 0 else .86)
    cloth = {25: (rgb(.20, .17, .12), rgb(.30, .27, .24)), 100: (rgb(.08, .14, .11), rgb(.24, .07, .06)), 250: (rgb(.055, .05, .06), rgb(.10, .06, .05)), 1500: (IRON, RUST), 5000: (rgb(.11, .06, .035), rgb(.09, .08, .075)),
             25000: (rgb(.045, .015, .06), rgb(.10, .012, .015))}[tier][var]
    pants = cloth * .55 + rgb(.03, .025, .02)
    eye = {25: rgb(.95, .85, .25), 100: rgb(.95, .55, .08), 250: rgb(.95, .95, .85), 1500: rgb(.30, .85, 1.0), 5000: rgb(1.0, .30, .05), 25000: (rgb(.55, .15, 1.0), rgb(1.0, .08, .03))[var]}[tier]

    def noise(y, z, k=0):
        return math.sin(y * 91.7 + z * 57.3 + k * 13.1 + tier) * .5 + math.sin(y * 37.1 - z * 141.9 + k * 7.7) * .5

    def flesh(y, z):
        n = noise(y, z)
        return skin * (.62 if n < -.55 else 1.16 if n > .6 else 1.0) + (BLOOD if n < -.78 else 0)

    def rags(y, z):
        n = noise(y, z, 3)
        return BLOOD + cloth * .25 if n < -.72 else cloth * (.75 if n < -.2 else 1.12 if n > .5 else 1.0)

    shade = lambda t, i: .78 + .20 * t + (.05 if i % 3 == 0 else -.04)
    L = lambda bone, rings, c, **k: m.loft(bone, rings, c, shade=k.pop('shade', shade), **k)
    B = lambda bone, p, h, c, **k: m.box(bone, p, h, np.array(c, float), **k)

    def spike(bone, a, b, w, c, n=3):
        """Tapered horn, claw or bone shard from a to b."""
        a, b = np.array(a, float), np.array(b, float)
        for i in range(n):
            p, q = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
            d = q - p
            w0 = w * (1 - i / n) + .002
            m.box(bone, (p + q) / 2, (np.linalg.norm(d) / 2 + .002, w0, w0), np.array(c, float) * (1 - .12 * i), rz=math.atan2(d[1], math.hypot(d[0], d[2])), ry=-math.atan2(d[2], d[0]), taper=(1 - (i + 1) / n + .05) / (1 - i / n + .05))

    W = 1.32 if big and not lich else (.86 if tier == 250 or female else .95)
    D = 1.45 if big and not lich else .86
    arm_z = .345 if tier == 5000 else .285 if tier == 1500 else .262
    ribs = tier in (25, 250) or lich

    # ---------------------------------------------------------- torso
    H = .205 * W
    chest = [(.150, -.004, 0, .078 * D, .62 * H), (.24, 0, 0, .088 * D, .72 * H), (.36, .004, 0, .112 * D, .92 * H), (.47, .002, 0, .118 * D, 1.0 * H), (.555, -.006, 0, .108 * D, 1.0 * H), (.590, -.010, 0, .085 * D, .80 * H), (.612, -.010, 0, .060 * D, .45 * H)]
    belly = [(.030, -.002, 0, .086 * D, .70 * H), (.10, 0, 0, (.076 if not big or lich else .120) * D, .62 * H), (.185, -.002, 0, .076 * D, .62 * H)]
    if tier == 5000:
        belly = [(.00, .02, 0, .165, .86 * H), (.08, .035, 0, .195, .92 * H), (.185, .02, 0, .165, .84 * H)]
    top = flesh if tier == 25 or tier == 5000 else rags
    L('Torso', gen.rings_with_bands(chest, top, .05), top, seg=16)
    L('Middle', belly, flesh if tier in (25, 5000) else rags, seg=14)
    front = lambda y: gen.interp(chest, y)[0] + gen.interp(chest, y)[2]
    if ribs:
        for i, y in enumerate((.22, .275, .33, .385, .44)):
            hz = gen.interp(chest, y)[3]
            for s in (-1, 1):
                B('Torso', (front(y) - .004, y, s * hz * .42), (.007, .011, hz * .34), BONE * (.9 if tier != 250 else .75), rz=.1, ry=s * .42)
                B('Torso', (front(y) - .034, y - .012, s * hz * .80), (.030, .009, .007), BONE * .75, ry=s * 1.0)
        B('Torso', (front(.33) + .004, .34, 0), (.006, .135, .012), BONE * .85)
        B('Torso', (front(.30) - .010, .30, 0), (.006, .10, .060 * W), BLOOD * 1.2)
    if tier in (25, 100, 250):            # torn shirt hanging in strips
        for i in range(9):
            a = -math.pi * .95 + i * math.pi * 1.9 / 8
            ln = .045 + .055 * rnd.random()
            r = (abs(math.cos(a)) ** 3.2 + abs(math.sin(a)) ** 3.2) ** (-1 / 3.2)
            B('Middle', ((.088 * D) * r * math.cos(a), .03 - ln, .72 * H * r * math.sin(a)), (.005, ln, .020), cloth * rnd.uniform(.6, 1.1), ry=-a, rz=rnd.uniform(-.12, .12))
        if tier == 25:
            L('Torso', [(.40, .004, 0, .120 * D, .98 * H), (.50, .002, 0, .124 * D, 1.03 * H), (.575, -.008, 0, .104 * D, .95 * H), (.600, -.010, 0, .080 * D, .70 * H)], lambda y, z: rags(y, z) if z > -.05 or y > .53 else flesh(y, z), seg=16, cap=(False, False))
    if female and tier != 250:            # collapsed dress over the hips
        L('Hips', [(-.40, 0, 0, .150, .165), (-.22, 0, 0, .138, .158), (-.05, 0, 0, .112, .145), (.06, 0, 0, .086, .72 * H)], rags, seg=16, pleat=.07)
    for s in (-1, 1):                            # shoulder joints close the gap to the arms
        m.blob('Torso', (-.004, .548, s * (arm_z + H) / 2), (.050 * D, .046 * W, (arm_z - H) / 2 + .052), top(.55, .1), seg=8)
    # spine ridge
    for i in range(6):
        y = .17 + i * .075
        spike('Torso', (gen.interp(chest, y)[0] - gen.interp(chest, y)[2] + .012, y, 0), (gen.interp(chest, y)[0] - gen.interp(chest, y)[2] - (.055 if tier in (250, 5000, 25000) else .016), y + .016, 0), .013, BONE * .7 if tier != 25000 else eye * .6, 2)
    L('Torso', [(.585, -.006, 0, .046 * D, .050 * W), (.64, .004, 0, .040 * D, .042 * W), (.70, .006, 0, .046 * D, .048 * W)], flesh, n=2, seg=9, cap=(False, False))
    for s in (-1, 1):
        B('Torso', (.034 * D, .635, s * .020), (.006, .045, .006), skin * .6, rz=.15)

    # ---------------------------------------------------------- hips and legs
    L('Hips', [(-.155, 0, 0, .098 * D, .80 * H), (-.05, 0, 0, .104 * D, .86 * H), (.07, 0, 0, .090 * D, .74 * H)], lambda y, z: pants * (1 + .15 * noise(y, z)))
    L('Hips', [(.030, 0, 0, .100 * D, .80 * H), (.036, 0, 0, .106 * D, .85 * H), (.056, 0, 0, .104 * D, .83 * H), (.062, 0, 0, .096 * D, .78 * H)], BLACK * 4 + RUST * .3, seg=14)
    for s, S in () if lich else ((-1, 'L'), (1, 'R')):
        z = s * .105
        r = .058 * (1.45 if tier == 5000 else 1.12 if tier == 1500 else 1.0)
        torn = -.40 if tier in (25, 100, 250) else -.62
        leg = lambda y, _z, t=torn: pants * (1 + .16 * noise(y, z * 3)) if y > t else flesh(y, z)
        L('UpperLeg' + S, gen.rings_with_bands([(-.55, 0, z, r * .74, r * .72), (-.48, .006, z, r * .98, r * .94), (-.38, 0, z, r * .88, r * .86), (-.22, 0, z, r * 1.14, r * 1.06), (-.08, 0, z, r * 1.2, r * 1.1)], leg, z), leg, n=2.4, seg=9)
        L('LowerLeg' + S, [(-.875, 0, z, r * .52, r * .50), (-.74, -.004, z, r * .62, r * .58), (-.62, -.010, z, r * .86, r * .78), (-.53, 0, z, r * .70, r * .68)], flesh, n=2.4, seg=9)
        if tier in (25, 100) and s == 1:      # shin worn to the bone
            B('LowerLeg' + S, (r * .60, -.70, z), (.010, .085, .012), BONE); B('LowerLeg' + S, (r * .50, -.70, z), (.010, .10, .026), BLOOD * 1.4)
        for i in range(4 if torn > -.5 else 0):
            a = i * math.pi / 2 + .4
            B('UpperLeg' + S, (r * math.cos(a), torn - .03, z + r * math.sin(a)), (.004, .035 + .012 * (i % 2), .018), pants * .8, ry=-a)
        foot = BLACK * 5 if tier in (1500, 5000) or var == 0 and tier == 100 else skin * .75
        L('Foot' + S, [(-.924, .062, z, .130 * D ** .5, .048 * W), (-.895, .050, z, .120 * D ** .5, .046 * W), (-.855, .010, z, .070 * D ** .5, .040 * W)], foot, n=2.6, seg=10)
        if foot is not None and tier in (25, 250, 25000):
            for i in range(4):
                spike('Foot' + S, (.17, -.905, z - .030 + i * .020), (.215, -.922, z - .032 + i * .021), .009, BLACK * 6 if tier == 25 else BONE * .6, 2)

    # ---------------------------------------------------------- arms and clawed hands
    for s, S in ((-1, 'L'), (1, 'R')):
        z = s * arm_z
        r = .043 * (1.85 if tier == 5000 else 1.2 if tier == 1500 else 1.0)
        bare = tier in (25, 5000)
        sleeve = flesh if bare else (lambda y, _z: rags(y, z) if y > .27 else flesh(y, z))
        L('UpperArm' + S, gen.rings_with_bands([(.16, 0, z, r * .74, r * .74), (.20, 0, z, r * .92, r * .92), (.36, 0, z, r * 1.06, r * 1.02), (.52, 0, z, r * 1.22, r * 1.14), (.585, 0, z - s * .012, r * .86, r * .84), (.600, 0, z - s * .020, r * .4, r * .4)], sleeve, z), sleeve, n=2.3, seg=9)
        bony = tier in (25, 100) and s == (1 if var == 0 else -1) or lich
        if bony:                               # flesh gone, two bare forearm bones
            L('LowerArm' + S, [(.14, 0, z, r * .70, r * .70), (.19, 0, z, r * .90, r * .90), (.225, 0, z, r * .7, r * .7)], flesh, n=2.2, seg=8)
            for q in (-1, 1):
                B('LowerArm' + S, (q * .014, .03, z + q * .006), (.0085, .135, .0085), BONE * (1 if not lich else .55), rz=q * .05)
            B('LowerArm' + S, (0, .145, z), (.026, .020, .026), BLOOD * 1.5)
        else:
            L('LowerArm' + S, [(-.095, 0, z, r * .62, r * .58), (-.02, 0, z, r * .74, r * .70), (.10, 0, z, r * 1.0, r * .94), (.19, 0, z, r * .92, r * .92), (.228, 0, z, r * .6, r * .6)], flesh, n=2.3, seg=9)
        if tier == 250:
            for i in range(4):
                B('LowerArm' + S, (0, -.04 + i * .045, z), (r * .86, .016, r * .84), rgb(.42, .37, .27) * (.75 + .12 * (i % 2)), rz=.12 * (-1) ** i)
        hc = BONE * .85 if bony and not lich else skin * .85
        h = 1.75 if tier == 5000 else 1.15
        L('Hand' + S, [(-.150, .002, z, .032 * h, .018 * h), (-.115, 0, z, .034 * h, .021 * h), (-.080, 0, z, .022 * h, .020 * h)], hc, n=2.6, seg=8)
        claw = .115 if tier == 250 else .085 if lich else .050
        cc = eye * .55 if lich else BLACK * 8 if tier != 250 else BONE * .5
        for i in range(4):
            x = (1.5 - i) * .018 * h
            B('Hand' + S, (x, -.170, z), (.0065 * h, .026, .008 * h), hc * .9, rz=(1.5 - i) * .10)
            spike('Hand' + S, (x * 1.1, -.190, z), (x * 1.5 + .020, -.190 - claw, z - s * .016), .0075 * h, cc, 3)
        spike('Hand' + S, (.034 * h, -.120, z - s * .010), (.070 * h, -.120 - claw * .7, z - s * .026), .009 * h, hc * .8, 3)

    # ---------------------------------------------------------- head
    w = 1.12 if tier == 5000 else .96
    hd = [(.652, .020, 0, .050 * w, .040 * w), (.675, .024, 0, .078 * w, .060 * w), (.705, .012, 0, .092 * w, .076 * w), (.745, .000, 0, .098 * w, .088 * w), (.790, -.006, 0, .108 * w, .104 * w), (.840, -.010, 0, .118 * w, .114 * w), (.880, -.012, 0, .106 * w, .104 * w), (.905, -.014, 0, .064 * w, .064 * w)]
    skull = (lambda y, z: BONE * (.55 + .08 * noise(y, z))) if lich else flesh
    L('Head', hd, skull, n=2.4, seg=16)

    def face(y, z):
        q = gen.interp(hd, y)
        return q[0] + q[2] * (1 - min(1, abs(z) / q[3]) ** 2.4) ** (1 / 2.4)

    for s in (-1, 1):
        z = s * .043 * w
        x = face(.795, z)
        uneven = .006 if s == (1 if var else -1) and not lich else 0
        B('Head', (x - .002, .795, z), (.006, .024 + uneven, .027), BLACK, ry=-s * .22)                     # sunken socket
        B('Head', (x + .004, .794, z - s * .002), (.004, .0095 + uneven, .0115 + uneven), eye, ry=-s * .22)
        B('Head', (x + .0075, .794, z - s * .002), (.002, .004, .0042), BLACK if tier not in (250,) else eye, ry=-s * .22)
        B('Head', (x + .004, .826, z), (.014, .009, .030), skin * .55 if not lich else BONE * .4, rz=-.25, ry=-s * .22)      # heavy brow
        B('Head', (face(.750, s * .058) + .001, .752, s * .058), (.006, .010, .020), skin * .60 if not lich else BLACK, ry=-s * .5)
        if not lich and tier != 1500:
            B('Head', (-.012, .790, s * .108 * w), (.014, .024, .006), skin * .7, rz=.2)
    B('Head', (face(.757, 0) + .000, .757, 0), (.005, .017, .012), BLACK)                                     # missing nose
    B('Head', (face(.772, 0) + .004, .776, 0), (.007, .012, .007), (skin if not lich else BONE) * .7)
    # gaping mouth with a dropped, crooked jaw
    xm = face(.705, 0)
    B('Head', (xm + .001, .706, 0), (.007, .024, .042 * w), BLACK)
    B('Head', (xm + .003, .694, 0), (.005, .008, .024), BLOOD * 2.2)
    for i in range(6):
        zt = (i - 2.5) * .0135
        if rnd.random() < .85:
            spike('Head', (xm + .007, .731, zt), (xm + .008, .731 - rnd.uniform(.012, .024), zt), .0056, BONE, 2)
        if rnd.random() < .85:
            spike('Head', (xm + .009, .680, zt), (xm + .010, .680 + rnd.uniform(.010, .022), zt), .0056, BONE * .85, 2)
    B('Head', (xm - .018, .668, .006), (.034, .012, .046 * w), (skin if not lich else BONE) * .72, rz=-.15, ry=.12)
    B('Head', (xm + .011, .655, .012), (.004, .030, .010), BLOOD * 1.6)
    # stitches and gashes
    if tier in (100, 5000):
        for i in range(5):
            B('Head', (face(.855 - i * .004, -.06 + i * .026) + .002, .858 - i * .004, -.06 + i * .026), (.003, .011, .003), BLACK * 2)
        B('Head', (face(.85, -.01) + .0005, .850, -.008), (.003, .003, .060), BLOOD * 1.5)

    hair = {25: rgb(.05, .04, .03), 100: rgb(.16, .15, .13), 250: rgb(.03, .03, .035)}.get(tier)
    if hair is not None and (female or tier != 250):
        n = 22 if female else 9
        for i in range(n):                     # thin wet strands, mostly at the back
            a = (.55 if female else 1.2) + (2 * math.pi - (1.1 if female else 2.4)) * i / (n - 1)
            ln = rnd.uniform(.10, .19) if female else rnd.uniform(.03, .07)
            q = gen.interp(hd, .865)
            x, z = q[0] + (q[2] + .010) * math.cos(a), (q[3] + .010) * math.sin(a)
            B('Head', (x, .880 - ln, z), (.004, ln, .013), hair * rnd.uniform(.7, 1.4), ry=-a, rz=rnd.uniform(-.10, .10))
        L('Head', [(.862, -.012, 0, .116 * w, .114 * w), (.892, -.014, 0, .098 * w, .096 * w), (.912, -.014, 0, .05, .05)], hair, n=2.4, seg=12)

    # ---------------------------------------------------------- tier signatures
    if tier == 250 and not female:              # hooded ghoul
        for rr, y0, y1, c in ((.142, .70, .90, 1.0),):
            L('Head', [(.690, -.052, 0, .085, .112), (.78, -.050, 0, .098, .130), (.87, -.030, 0, .112, .134), (.918, -.028, 0, .088, .098), (.945, -.050, 0, .030, .034)], cloth * c, n=2.5, seg=14)
        B('Head', (.082, .905, 0), (.052, .010, .108), cloth * .7, rz=-.20)
        for s in (-1, 1):
            B('Head', (.062, .790, s * .128), (.046, .110, .009), cloth * .8, ry=s * .18)
        L('Torso', [(.52, -.02, 0, .135, .225), (.60, -.02, 0, .098, .150), (.640, -.022, 0, .072, .080)], cloth * .8, seg=14, pleat=.04)
    if tier == 1500:                             # drowned knight
        metal = IRON * 1.5 if var == 0 else RUST * 1.25
        plate = lambda y, z: metal * (1 + .18 * noise(y, z)) if noise(y, z, 5) > -.6 else RUST
        L('Head', [(.800, -.012, 0, .124, .121), (.850, -.012, 0, .132, .128), (.905, -.014, 0, .116, .112), (.945, -.016, 0, .070, .068), (.960, -.016, 0, .02, .02)], plate, n=2.3, seg=14)
        B('Head', (.126, .800, 0), (.008, .055, .011), metal * .8); L('Head', [(.838, -.012, 0, .134, .131), (.846, -.012, 0, .158, .154), (.856, -.012, 0, .132, .128)], metal * .6, n=2.2, seg=14)
        for s in (-1, 1):
            spike('Head', (-.01, .885, s * .115), (.02, 1.02 if var == 0 else .95, s * (.215 if var == 0 else .16)), .026, BONE * .6, 4)
            L('UpperArm' + S_(s), [(.470, 0, s * arm_z, .078, .070), (.545, 0, s * arm_z, .084, .076), (.610, 0, s * (arm_z - .01), .058, .054), (.628, 0, s * (arm_z - .02), .02, .02)], plate, n=2.3, seg=10)
            spike('UpperArm' + S_(s), (0, .600, s * (arm_z + .01)), (-.01, .715, s * (arm_z + .055)), .020, metal, 3)
            L('LowerArm' + S_(s), [(-.04, 0, s * arm_z, .046, .044), (.10, 0, s * arm_z, .058, .055)], plate, n=2.4, seg=9)
        m.patch('Torso', chest, .17, .575, .014, 1.05, metal * .85, rows=9, cols=10)
        B('Torso', (front(.40) + .018, .40, 0), (.006, .19, .012), metal * 1.3)
        for x, y, z, dx, dy, dz in ((.09, .44, -.09, .24, .10, -.06), (-.09, .36, .10, -.25, .12, .05), (.08, .27, .07, .22, -.02, .08)):   # arrows that did not stop it
            spike('Torso', (x, y, z), (x + dx, y + dy, z + dz), .0055, (.26, .14, .06), 2); B('Torso', (x + dx, y + dy, z + dz), (.028, .015, .004), BLOOD * 2.5, rz=.4)
    if tier == 5000:                             # stitched brute
        for i in range(7):
            y = .20 + i * .055
            B('Torso', (front(y) + .003, y, .035 * math.sin(i * 1.3)), (.004, .0045, .032), BLACK * 2, rz=.1)
        B('Torso', (front(.36) + .001, .36, .01), (.004, .19, .005), BLOOD * 1.8)
        B('Middle', (.200, .09, 0), (.012, .080, .010), BLOOD * 1.8); [B('Middle', (.213, .03 + i * .035, 0), (.004, .004, .030), BLACK * 2) for i in range(4)]
        for s in (-1, 1):
            S = S_(s)
            for i in range(3 if var == 0 else 2):
                spike('UpperArm' + S, (-.02 + i * .03, .575, s * (arm_z + .02)), (-.05 + i * .035, .70 + .03 * (i % 2), s * (arm_z + .085)), .020, BONE * .8, 3)
            L('LowerArm' + S, [(-.075, 0, s * arm_z, .062, .058), (-.030, 0, s * arm_z, .064, .060)], IRON, n=2.4, seg=9)                  # broken shackles
            for i in range(3):
                B('LowerArm' + S, (.062 + .010 * i, -.085 - i * .035, s * arm_z), (.007, .019, .012 if i % 2 else .006), IRON * 1.5)
        if var == 0:
            spike('Head', (.03, .885, -.065), (.10, 1.00, -.115), .026, BONE * .65, 4); spike('Head', (.03, .885, .065), (.06, .945, .085), .026, BONE * .65, 2)
        else:
            L('Head', [(.795, -.012, 0, .146, .142), (.90, -.012, 0, .140, .136), (.940, -.012, 0, .09, .088)], IRON * .9, n=3, seg=10)
            B('Head', (.134, .795, 0), (.006, .015, .085), BLACK); [B('Head', (.139, .794, s * .046), (.003, .009, .012), eye) for s in (-1, 1)]
    if lich:                                     # wraith lord / burning demon
        glow = lambda y, z: cloth * (1 + .25 * noise(y, z))
        L('Hips', [(-.86, -.07, 0, .150, .185), (-.70, -.035, 0, .165, .205), (-.40, 0, 0, .140, .180), (-.08, 0, 0, .112, .165), (.06, 0, 0, .092, .150)], glow, seg=16, pleat=.10)
        for i in range(7):                       # burning runes down the robe
            B('Hips', (.150 + (.010 if i > 4 else 0), -.14 - i * .085, .045 * math.sin(i * 2.1)), (.012, .020, .005 + .006 * (i % 2)), eye, rz=-.05 - .02 * i)
        for i in range(12):
            a = i * math.pi / 6; ln = rnd.uniform(.03, .075)
            B('Hips', (-.07 + .155 * math.cos(a), -.86 - ln * .6, .19 * math.sin(a)), (.004, ln, .024), cloth * rnd.uniform(.6, 1.3), ry=-a)
        L('Torso', [(.50, -.025, 0, .145, .270), (.585, -.030, 0, .125, .235), (.625, -.035, 0, .085, .110), (.665, -.050, 0, .078, .100)], cloth * 1.2, seg=14, pleat=.05, cap=(False, False))
        B('Torso', (front(.37) + .004, .37, 0), (.008, .035, .022), eye); B('Torso', (front(.37) + .001, .37, 0), (.006, .055, .038), BLACK)
        for s in (-1, 1):
            S = S_(s)
            for i in range(3):
                spike('UpperArm' + S, (-.03 + i * .03, .570, s * (arm_z - .01)), (-.07 + i * .045, .72 - i * .02, s * (arm_z + .075)), .018, GOLD if var == 0 else BLACK * 6, 3)
            for y in (.30, .42):
                B('UpperArm' + S, (.046, y, s * arm_z), (.004, .030, .006), eye, rz=.3)
            if var == 1:
                spike('Head', (.02, .885, s * .075), (-.03, 1.00, s * .165), .030, BLACK * 7, 3); spike('Head', (-.03, .995, s * .163), (.06, 1.10, s * .150), .019, BLACK * 5, 3)
        if var == 0:
            L('Head', [(.872, -.012, 0, .124, .121), (.905, -.012, 0, .128, .125)], GOLD, n=2.2, seg=14)
            for i in range(9):
                a = 2 * math.pi * i / 9; x, z = -.012 + .124 * math.cos(a), .121 * math.sin(a)
                spike('Head', (x, .895, z), (x * 1.18, .985 + .04 * (i % 3 == 0), z * 1.18), .014, GOLD * 1.15, 2)
            B('Head', (.118, .888, 0), (.006, .012, .010), eye)
    return m


def S_(s):
    return 'L' if s < 0 else 'R'


def main(out):
    tmpl = glb.read(GAME + 'meshes/skeleton.glb')
    sizes = []
    for tier in (25, 100, 250, 1500, 5000, 25000):
        for var, tag in ((0, 'a'), (1, 'b')):
            m = build(tier, var, tmpl)
            gen.write(f'{out}/monster{tier}_{tag}.glb', m, tmpl, False)
            sizes.append(len(m.p))
    print('zombies', len(sizes), 'verts', min(sizes), max(sizes))


if __name__ == '__main__':
    main(sys.argv[1])
