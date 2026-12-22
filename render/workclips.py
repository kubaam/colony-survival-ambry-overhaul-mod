"""Bench work told as short stories: hands are aimed at points on the workplace and the arm angles are solved from them.

World frame: x forward, y up from the resting hips, z to the colonist's right, metres. The workplace is the next block:
its near edge is at x = .5 and its top at y = TOP. Every clip starts and ends with both hands on the bench (HOME), so the
server can swap what the colonist holds exactly while the hands are down there.
"""
import math

import numpy as np

import jobkit

TOP = .08
UPPER, FORE, GRIP = .389, .326, np.array((.012, -.010))           # palm, seen from the wrist
PALM = -.150                                                   # height of the palm in the models
FPS = 24

# second set of things in the hands: job -> (right tool, left item, colour, motion with them, closing motion)
SECOND = dict(
    baker=('knife', 'loaf', None, 'slice', 'taste'), brewer=('mug', 'jar', (.85, .52, .08), 'drink', 'inspect'), herbalist=('knife', 'greens', None, 'slice', 'inspect'), clockmaker=('wrench', 'gear', jobkit.GOLD, 'wrench', 'inspect'),
    machinist=('hammer', 'gear', jobkit.STEEL, 'hammer', 'inspect'), electrician=('wrench', 'gear', jobkit.GOLD, 'craft', 'inspect'), chemist=(None, 'flask', (.70, .12, .40), 'pour', 'inspect'), armourer=('wrench', 'gear', jobkit.STEEL, 'wrench', 'inspect'),
    coppersmith=('rag', 'pot', (.62, .24, .09), 'polish', 'inspect'), stonemason=('rag', 'bricks', (.45, .45, .43), 'polish', 'inspect'),
    cook=('knife', 'greens', None, 'slice', 'taste'), firepit=('knife', 'fish', None, 'slice', 'brow'),
    grinder=('rag', 'sack', jobkit.CLOTH, 'stack', 'brow'), blastfurnace=('hammer', 'ingot', None, 'hammer', 'brow'), bloomery=('hammer', 'ingot', None, 'hammer', 'brow'),
    smelter=('hammer', 'ingot', None, 'hammer', 'brow'), kiln=('rag', 'pot', (.58, .22, .09), 'polish', 'inspect'), glassblower=('rag', 'flask', (.45, .70, .80), 'polish', 'inspect'),
    metallathe=('rag', 'gear', jobkit.STEEL, 'polish', 'inspect'), tinkerer=('hammer', 'gear', jobkit.GOLD, 'hammer', 'inspect'), engineer=('quill', 'scroll', (.12, .28, .62), 'write', 'inspect'),
    gunsmith=('rag', 'gunpart', None, 'polish', 'inspect'), trapfixer=('wrench', 'gear', jobkit.IRON, 'wrench', 'inspect'), tabulator=('quill', 'book', (.08, .20, .42), 'write', 'read'),
    printingpress=('rag', 'sheets', None, 'polish', 'read'), cottonengine=('scissors', 'spool', (.92, .92, .90), 'sew', 'inspect'), jobblockcrafter=('hammer', 'board', None, 'hammer', 'measure'),
    jobblockcrafteradvanced=('wrench', 'gear', jobkit.IRON, 'wrench', 'inspect'), chestmaker=('hammer', 'chest', None, 'hammer', 'inspect'), constructor=('rag', 'board', None, 'measure', 'brow'),
    fletcher=('knife', 'arrows', None, 'carve', 'measure'), roper=('knife', 'rope', None, 'carve', 'inspect'), tailor=('needle', 'cloth', (.62, .06, .10), 'sew', 'inspect'),
    dyer=('rag', 'cloth', (.70, .05, .45), 'polish', 'inspect'), tanner=('rag', 'hide', None, 'polish', 'inspect'), potter=('brush', 'pot', (.58, .22, .09), 'paintpot', 'inspect'),
    papermaker=('rag', 'sheets', None, 'polish', 'read'), artist=('rag', 'palette', None, 'mix', 'lean'), jeweller=('tweezers', 'ring', None, 'sew', 'inspect'),
    alchemist=('vial', 'flask', (.45, .06, .70), 'vial', 'inspect'), researcher=('vial', 'flask', (.85, .55, .05), 'vial', 'inspect'), scribe=('seal', 'scroll', (.85, .80, .66), 'stamp', 'read'),
    writer=('mug', 'book', (.06, .22, .14), 'drink', 'read'), trader=('coin', 'purse', jobkit.GOLD, 'count', 'inspect'), sanctifier=(None, 'book', (.45, .05, .06), 'read', 'read'),
    beekeeper=('rag', 'comb', None, 'polish', 'inspect'), fisherman=('knife', 'fish', None, 'slice', 'brow'))
GROUND = {n: 'pick' for n in ('chickenfarmer', 'composter', 'woodcutter', 'miner', 'waterpump', 'watergatherer')}
# crop -> (height of the hand above the ground, how deep the farmer bends, what is bound or carried afterwards)
HARVEST = dict(wheatfarmer=(.34, .55, 'sheaf'), barleyfarmer=(.30, .60, 'sheaf'), flaxfarmer=(.36, .55, 'bunch'), hempfarmer=(.80, .15, 'sheaf'), cottonfarmer=(.72, .25, None), cabbagefarmer=(.20, .95, 'cabbage'),
               alkanetfarmer=(.34, .70, 'bunch'), hollyhockfarmer=(.70, .20, 'bunch'), wolfsbanefarmer=(.62, .30, 'bunch'), wisteriafarmer=(1.45, 0, 'bunch'), berryfarmer=(.80, .10, None))
BENCH = ('hammer', 'saw', 'stir', 'write', 'paint', 'sew', 'craft', 'pour', 'tend', 'wrench')


def second(job):
    """(tool, item, colour, [motions]) of the later phases, or None."""
    if job in SECOND:
        t, i, c, *m = SECOND[job]
        return t, i, c, m
    if job in HARVEST:
        return (None, HARVEST[job][2], jobkit.KIT[job][4], ['bind', 'brow']) if HARVEST[job][2] else None
    if job == 'forester':
        return 'shovel', 'sapling', None, []
    if job in GROUND:
        k = jobkit.KIT[job]
        return None, {'pail': 'pail', 'basket': 'basket'}.get(k[3], k[3]), k[4], ['pick', 'brow']
    return None


def turn(rz, rx=0.0, ry=0.0):
    z, x, y = (math.radians(a) for a in (rz, rx, ry))
    Z = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    X = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    Y = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    return Y @ X @ Z


def trio(v):
    v = (v,) if np.isscalar(v) else tuple(v)
    return v + (0,) * (3 - len(v))


def torso(pose):
    """Rotation and shoulder height point of the torso for a pose."""
    R, p = np.eye(3), np.array((0, pose.get('Y', 0), 0), float)
    for bone, up in (('HP', .15), ('M', .15), ('T', 0)):
        R = R @ turn(*trio(pose.get(bone, 0)))
        p = p + R @ (0, up, 0)
    return R, p


FLAT = ('book', 'sheets', 'hide', 'palette', 'gear', 'comb')              # modelled upright, laid flat on the bench


def depth(item):
    """How far an item reaches below the palm, measured on its model."""
    class Probe:
        low = 0.0

        def box(s, b, c, h, col, rz=0.0, **k):
            s.low = min(s.low, c[1] - abs(h[1] * math.cos(rz)) - abs(h[0] * math.sin(rz)))

        def blob(s, b, c, r, col, **k):
            s.low = min(s.low, c[1] - r[1])

        def loft(s, b, rings, col, **k):
            s.low = min(s.low, *(q[0] for q in rings))
    m = Probe()
    jobkit.left(m, item, 0.0, 'L', (1, 1, 1))
    return max(0.0, PALM - m.low)


def reach(pose, side, target, pitch, angle, roll=0.0, twist=0.0):
    """Adds arm angles so the palm is at `target` and the held thing points `pitch` degrees above the horizon (None: the hand follows the forearm)."""
    R, p = torso(pose)
    s = p + R @ (0, .275, .26 if side == 'R' else -.26)
    lean = sum(trio(pose.get(k, 0))[0] for k in ('HP', 'M', 'T'))
    straight, fore = pitch is None, FORE - GRIP[1] if pitch is None else FORE
    hand = 0.0 if straight else math.radians(pitch - angle - lean)
    d = R.T @ (np.array(target, float) - s)
    yaw = math.atan2(-d[2], max(d[0], .05))
    flat, down = math.hypot(d[0], d[2]), -d[1]
    gx = math.cos(hand) * GRIP[0] - math.sin(hand) * GRIP[1]
    gy = math.sin(hand) * GRIP[0] + math.cos(hand) * GRIP[1]
    if not straight:
        flat, down = flat - gx, down + gy
    D = min(max(math.hypot(flat, down), .16), UPPER + fore - .004)
    elbow = math.pi - math.acos((UPPER ** 2 + fore ** 2 - D ** 2) / (2 * UPPER * fore))
    lift = math.atan2(flat, down) - math.acos((UPPER ** 2 + D ** 2 - fore ** 2) / (2 * UPPER * D))
    a, e = math.degrees(lift), math.degrees(elbow)
    pose[side + 'A'], pose[side + 'E'], pose[side + 'H'] = (a, 0, math.degrees(yaw)), e, (0 if straight else math.degrees(hand) - a - e, roll, twist)
    return pose


class Bench:
    """Builds one clip; `do` appends a key pose `dt` seconds after the previous one."""

    def __init__(s, tool, item, angle, upright=False):
        s.tool, s.item, s.angle, s.t, s.keys, s.hard = tool, item, angle, 0.0, [], set()
        s.rest_pitch = 30 if tool else -60
        s.flat = item in FLAT and not upright
        s.low = .03 if s.flat or not item else depth(item) + .004
        s.L, s.R = (.50, TOP + s.low, -.13, 0 if item else -60), (.50, TOP + .07, .17, s.rest_pitch)
        s.do(0)

    def do(s, dt, R=None, L=None, T=(-9, 0, 0), M=-4, look=None, HD=None, hard=False, roll=0.0, Lroll=0.0, **more):
        """R and L are (x, y above the bench top, z, pitch); left out, the hand rests at home."""
        s.t += dt
        p = dict(RL=-7, RK=-8, RF=15, LL=11, LK=-12, LF=1, Y=-.012, T=T, M=M)
        p.update(more)
        r = (R[0], TOP + R[1], R[2], R[3]) if R else s.R
        l = (L[0], TOP + s.low + L[1], L[2], L[3] + (0 if s.item else -60)) if L else s.L
        reach(p, 'R', r[:3], r[3], s.angle if s.tool else 0, roll)
        reach(p, 'L', l[:3], None if s.flat else l[3], 0, Lroll, 90 if s.flat else 0)
        if HD is None:
            at = look or tuple((np.array(r[:3]) * .6 + np.array(l[:3]) * .4))
            at = (at[0], TOP + at[1], at[2]) if look else at
            lean = trio(T)[0] + trio(M)[0]
            HD = (max(-34, min(22, math.degrees(math.atan2(at[1] - .80, max(at[0] - .05, .1))) * .62 - lean)), 0, max(-45, min(45, math.degrees(math.atan2(-at[2], at[0])) * .8 - trio(T)[2])))
        p['HD'] = HD
        s.keys.append((round(s.t, 4), p))
        if hard:
            s.hard.add(round(s.t, 4))

    def home(s, dt=.35):
        s.do(dt)


def story(motion, tool, item, angle):
    """Key poses of one bench motion."""
    b = Bench(tool, item, angle, motion in ('inspect', 'pour', 'taste', 'drink', 'lean', 'measure'))
    do, top = b.do, .0 if not item else b.low * (1.7 if b.flat else .85)        # top: upper side of the piece in the left hand
    if motion == 'hammer':
        for turn_, hits in ((0, (.30, .36, .26)), (18, (.34, .40)), (-14, (.22, .20, .38))):
            hold = (.53, .0, -.06, turn_)
            do(.28, (.28, .34, .08, 110), hold)
            for i, h in enumerate(hits):
                do(.26, (.27, .20 + h, .10, 128), hold, T=(-5, 0, -5))
                do(.13, (.31, top + .075, .0, 4), hold, T=(-13, 0, 5), M=-6, hard=True)
                do(.07, (.31, top + .105, .01, 16), hold, T=(-12, 0, 4), M=-6)
            do(.30, (.38, .12, .22, 30), (.50, .05, -.05, turn_ + 30), T=(-11, 0, 8))       # turns the piece
        do(.45, (.36, .12, .24, 30), (.44, .22, -.02, 35), T=-8)                             # looks at the result
        do(.55, (.36, .12, .24, 30), (.44, .24, -.02, -20), T=-8)
    elif motion == 'saw':
        hold = (.56, .0, -.14, 20)
        for i in range(3):                                                                   # careful first cuts, then long strokes
            do(.22, (.40, .17, .10, -22), hold, T=-12); do(.20, (.47, .12, .10, -22), hold, T=-13)
        for i in range(6):
            do(.30, (.24, .24, .13, -24), hold, T=(-10, 0, -8), M=-5); do(.30, (.54, .09, .09, -24), hold, T=(-18, 0, 8), M=-6)
        do(.40, (.30, .20, .26, 10), hold, T=-24, M=-9, look=(.55, 0, 0))                     # blows the dust away
        do(.35, (.30, .20, .26, 10), hold, T=-27, M=-9, look=(.55, 0, 0))
        do(.45, (.34, .14, .24, 20), (.50, .14, -.06, 40), T=-10)
    elif motion == 'stir':
        def circle(n, r):
            for i in range(n):
                a = 2 * math.pi * i / 8
                do(.15, (.53 + r * math.cos(a), .24, -.11 + r * math.sin(a), -42), None, T=(-10, 0, 3 * math.sin(a)))
        circle(16, .075)
        do(.45, (.34, .44, .05, -8), None, T=-4); do(.40, (.25, .60, .03, 12), None, T=2, look=(.5, .6, 0))     # tastes
        do(.50, (.25, .60, .03, 16), None, T=4, look=(.6, .75, -.1)); do(.45, (.40, .40, .10, -20), None, T=-6)
        circle(10, .06)
        for i in range(2):
            do(.14, (.50, .32, -.08, -20), None); do(.10, (.50, .27, -.10, -30), None, hard=True)
    elif motion == 'write':
        for line in range(3):
            do(.35, (.58, .14, .30, 40), None, T=(-9, 0, -6)); do(.15, (.58, .08, .30, 58), None, T=(-9, 0, -6)); do(.30, (.54, .16, .20, 55), None)    # dips the pen
            for i in range(9):
                do(.12, (.53 - line * .03 + .012 * (i % 2), .060 + .014 * (i % 3 == 2), .17 - .030 * i, 56), None, T=(-13, 0, 2), M=-6)
        do(.45, (.30, .56, .07, 80), None, T=-3, look=(1, .9, -.3)); do(.90, (.30, .57, .07, 84), None, T=-2, look=(1, .95, .2))                           # thinks
        do(.45, (.52, .062, .10, 56), None, T=-13, M=-6); do(.30, (.53, .060, .02, 56), None, T=-13, M=-6)
    elif motion == 'paint':
        pal = (.36, .30, -.16, 14)
        for strokes in (((.62, .18), (.46, -.02), (.66, -.08)), ((.40, .10), (.52, .16), (.36, -.06), (.50, -.10))):
            do(.40, (.40, .36, -.04, -30), pal, T=(-7, 0, 8)); do(.15, (.42, .33, -.06, -38), pal, T=(-7, 0, 8)); do(.15, (.40, .35, -.03, -30), pal, T=(-7, 0, 8))
            for y, z in strokes:
                do(.34, (.60, y, z, 18), pal, T=(-6, 0, -z * 30), look=(.9, y, z))
                do(.26, (.60, y - .07, z - .05, 8), pal, T=(-6, 0, -z * 30), look=(.9, y, z))
        do(.60, (.32, .30, .24, 40), pal, T=(6, 0, -6), M=2, HD=(-6, 8, 4)); do(.90, (.32, .30, .24, 44), pal, T=(7, 0, 4), M=2, HD=(-6, -8, -4))      # steps back to look
    elif motion == 'sew':
        cloth = (.48, .05, -.07, 10)
        for i in range(5):
            z = .02 + .014 * i
            do(.28, (.45, top + .07, z, 8), cloth, T=-13, M=-5); do(.16, (.49, top + .05, z - .03, -18), cloth, T=-14, M=-5)
            do(.42, (.33, .34, .26, 45), cloth, T=(-11, 0, -8), M=-5, look=(.48, .05, 0)); do(.16, (.34, .31, .25, 40), cloth, T=(-11, 0, -8), M=-5, look=(.48, .05, 0))
        do(.40, (.38, .12, .20, 20), (.42, .24, -.04, 30), T=-7)
    elif motion in ('craft', 'stack'):
        for i, z in enumerate((.34, .30, .36)):
            do(.36, (.55, .05, z, -55), None, T=(-13, 0, -14), look=(.55, 0, z))                # takes a part from the side
            do(.40, (.46, .16, .08, -40), (.49, .04, -.05, 10), T=(-11, 0, 3))
            do(.16, (.50, .09, .03, -50), (.50, .02, -.04, 4), T=(-15, 0, 2), M=-6, hard=True)    # presses it in
            do(.24, (.50, .10, .05, -20), (.50, .02, -.06, 24), T=(-14, 0, 5), M=-6); do(.22, (.50, .09, .02, -60), (.50, .02, -.04, -12), T=(-14, 0, -3), M=-6)
        do(.40, (.40, .10, .20, -40), (.43, .20, -.04, 30), T=-7); do(.55, (.40, .10, .20, -40), (.43, .21, -.04, -15), T=-7)
    elif motion == 'pour':
        do(.40, (.50, .10, .16, -60), (.44, .16, -.06, 0)); do(.40, (.47, .10, .10, -60), (.46, .30, -.02, 0))
        do(.45, (.46, .10, .12, -60), (.46, .32, .02, 0), Lroll=-50, T=-11); do(1.1, (.46, .10, .12, -60), (.46, .33, .02, 0), Lroll=-64, T=-12); do(.35, (.46, .10, .12, -60), (.46, .30, -.02, 0))
        for i in range(10):                                                                     # swirls the flask
            a = i * math.pi / 2
            do(.13, (.46, .12, .16, -60), (.43 + .03 * math.cos(a), .28, -.06 + .03 * math.sin(a), 8 * math.cos(a)), Lroll=8 * math.sin(a), T=-7)
        do(.45, (.42, .12, .18, -60), (.34, .44, -.06, 0), T=1, look=(.6, .62, -.1)); do(.80, (.42, .12, .18, -60), (.34, .45, -.06, 6), T=2, look=(.6, .64, -.1))
    elif motion == 'vial':
        fl = (.46, .0, -.06, 0)
        do(.40, (.46, .30, .10, 88), fl); do(.40, (.45, .38, .03, 60), fl, T=-11)
        for i in range(4):                                                                      # drop by drop
            do(.24, (.45, .38, .01, 4), fl, T=-12); do(.22, (.45, .39, .01, 24), fl, T=-12)
        do(.40, (.40, .34, .20, 88), fl, T=-6)
        for i in range(8):
            a = i * math.pi / 2
            do(.13, (.40, .30, .22, 88), (.44 + .03 * math.cos(a), .09, -.06 + .03 * math.sin(a), 8 * math.cos(a)), Lroll=8 * math.sin(a), T=-7)
        do(.40, (.30, .52, .10, 88), fl, T=-2, look=(.5, .6, .1)); do(.60, (.30, .53, .10, 80), fl, T=-2, look=(.5, .6, .1))
    elif motion == 'tend':
        grab = (.38, .10, -.16, 0)
        do(.45, (.42, .20, .10, 2), grab); do(.45, (.66, .14, .05, -6), grab, T=(-19, 0, 6), M=-8, look=(.9, .1, 0))
        for k in (30, -26, 22):
            do(.32, (.66, .14, .05, -6), grab, T=(-20, 0, 6), M=-8, roll=k, look=(.9, .1, 0))
        do(.50, (.38, .26, .10, 10), grab, T=-8); do(.45, (.34, .42, .06, 22), grab, T=-2, look=(.7, .5, 0)); do(.70, (.34, .43, .06, 24), grab, T=-1, roll=40, look=(.7, .5, 0))
        do(.45, (.46, .20, .08, -4), grab, T=-10); do(.40, (.67, .14, .03, -8), grab, T=(-20, 0, 6), M=-8, look=(.9, .1, 0)); do(.50, (.66, .13, .06, -10), grab, T=(-21, 0, 6), M=-8, roll=-30, look=(.9, .1, 0))
    elif motion == 'wrench':
        hold = (.52, .0, -.08, 0)
        for k in range(4):
            do(.30, (.44, .16, .05, 66), hold, T=-11); do(.42, (.48, .08, .04, -22), hold, T=(-16, 0, 6), M=-6); do(.14, (.47, .09, .05, -24), hold, T=(-16, 0, 6), M=-6)
            do(.22, (.38, .18, .14, 10), hold, T=-10)                                            # new grip
        do(.40, (.36, .10, .22, 20), (.47, .12, -.05, 40), T=-9); do(.50, (.36, .10, .22, 20), (.47, .13, -.05, -30), T=-9)
    elif motion == 'polish':
        hold = (.50, .0, -.05, 8)
        for i in range(18):
            a = i * math.pi / 2
            do(.13, (.49 + .05 * math.cos(a), top + .075, -.05 + .055 * math.sin(a), -42), hold if i < 9 else (.50, .03, -.05, 26), T=(-12, 0, 3 * math.sin(a)), M=-5)
        do(.35, (.42, .16, .14, -30), (.45, .16, -.04, 20), T=-9, look=(.46, .16, 0))
        for i in range(6):
            do(.14, (.44, .22 + .04 * (i % 2), .02, -30), (.45, .16, -.04, 20), T=-9)
    elif motion in ('slice', 'carve'):
        hold = (.52, .0, -.08, 4)
        for i in range(8 if motion == 'slice' else 5):
            z = .06 - i * .012
            if motion == 'slice':
                do(.15, (.46, .16, z, 8), hold, T=-12, M=-5); do(.12, (.49, .085, z, -14), hold, T=-14, M=-5, hard=True)
            else:
                do(.28, (.38, .15, .06, 0), hold, T=(-11, 0, 4), M=-5); do(.36, (.58, .13, .03, -8), hold, T=(-15, 0, -4), M=-5)
        do(.35, (.45, .08, .02, 0), hold, T=-12, M=-5); do(.35, (.47, .08, .26, 0), hold, T=(-12, 0, -8), M=-5)          # sweeps the pieces aside
    elif motion == 'mix':
        pal = (.40, .18, -.10, 10)
        for i in range(12):
            a = i * math.pi / 2
            do(.14, (.43 + .03 * math.cos(a), .31, -.02 + .035 * math.sin(a), -40), pal, T=(-9, 0, 4), M=-4)
    elif motion == 'paintpot':
        for i in range(7):
            do(.30, (.46, .17 + .012 * (i % 3), .10, -12), (.49, .0, -.05, 0), T=-13, M=-5, Lroll=0); do(.30, (.50, .17 + .012 * (i % 3), .02, -18), (.49, .0, -.05, 0), T=-13, M=-5)
        do(.35, (.56, .16, .28, -30), None, T=(-11, 0, -10)); do(.18, (.56, .10, .28, -45), None, T=(-11, 0, -10)); do(.30, (.48, .18, .14, -14), None)
    elif motion == 'stamp':
        for z in (.0, .08):
            do(.40, (.57, .12, .30, -70), None, T=(-11, 0, -12), look=(.57, 0, .3)); do(.18, (.57, .07, .30, -80), None, T=(-11, 0, -12), look=(.57, 0, .3))
            do(.42, (.48, .28, z, -70), None, T=-9); do(.14, (.50, .075, z, -84), None, T=-17, M=-7, hard=True); do(.40, (.50, .075, z, -84), None, T=-18, M=-7); do(.30, (.46, .20, z + .05, -70), None)
    elif motion == 'count':
        for i in range(6):
            do(.28, (.46, .14, -.02, -40), (.44, .02, -.12, 10), T=(-10, 0, 5)); do(.26, (.52, .07 + .012 * i, .20, -70), (.44, .02, -.12, 10), T=(-12, 0, -6), M=-5, look=(.52, 0, .18))
        do(.40, (.30, .46, .08, -10), None, T=-2, look=(.5, .5, .08)); do(.70, (.30, .47, .08, 20), None, T=-1, look=(.5, .5, .08))
    elif motion == 'drink':
        do(.50, (.36, .34, .14, 88), None, T=-3, look=(.6, .4, .1)); do(.45, (.215, .60, .03, 92), None, T=2, HD=4); do(.45, (.205, .64, .02, 128), None, T=5, HD=16); do(.90, (.205, .65, .02, 138), None, T=6, HD=20)
        do(.45, (.25, .52, .08, 90), None, T=-1, HD=0); do(.60, (.36, .30, .18, 88), None, T=-3, look=(1, .7, -.4)); do(.60, (.36, .29, .18, 88), None, T=-3, look=(1, .7, .4))
    elif motion == 'read':
        bk = (.40, .20, -.06, 48)
        for page in range(2):
            do(.40, (.42, .26, .10, -20), bk, T=-5, look=(.45, .25, 0))
            for i in range(5):
                do(.30, (.44, .30 - i * .022, .09 - .04 * (i % 2), -20), bk, T=-5, look=(.45, .25, .03 - .06 * (i % 2)))
            do(.22, (.42, .24, .14, -20), bk, T=-5); do(.35, (.40, .34, -.06, 10), bk, T=-5)        # turns the page
    elif motion == 'inspect':
        up = lambda p, r=0: dict(L=(.35, .36, -.03, p), Lroll=r)
        do(.45, (.42, .16, .12, 0), (.42, .18, -.04, 10), T=-6)
        for p, r, t in ((10, 0, .45), (30, 18, .55), (-18, -16, .65), (14, 26, .55)):
            do(t, (.34, .34, .12, 10), **up(p, r), T=-1, look=(.5, .50, -.04), HD=(-8, 8 if p > 0 else -8, 4))
        do(.22, (.36, .30, .14, 0), **up(6), T=-2, HD=-17); do(.22, (.36, .30, .14, 0), **up(6), T=-2, HD=-4)     # nods
        do(.45, (.44, .12, .14, 10), (.50, .04, -.10, 0), T=-10)
    elif motion == 'measure':
        do(.45, (.40, .30, .16, 20), (.40, .32, -.10, 4), T=-5, look=(.8, .4, 0)); do(.50, (.30, .50, .10, 10), (.32, .46, -.02, 4), T=-1, HD=(-4, 12, 4)); do(.80, (.30, .51, .10, 10), (.32, .47, -.02, 8), T=-1, HD=(-4, 14, 4))
        do(.50, (.44, .12, .10, -20), (.50, .02, -.10, 0)); do(.45, (.50, .08, .24, -30), (.50, .02, -.10, 0), T=(-13, 0, -8), look=(.5, 0, .2)); do(.45, (.50, .08, .02, -30), (.50, .02, -.10, 0), T=-13)
    elif motion == 'taste':
        do(.45, (.42, .10, .06, -20), None); do(.50, (.22, .59, .04, 30), None, T=1, HD=2); do(.35, (.23, .58, .05, 24), None, T=2, HD=6)
        for k in (-8, 4, -8, 0):
            do(.22, (.34, .30, .18, 10), None, T=-2, HD=k)
    elif motion == 'lean':
        for k in (-1, 1, -1):
            do(.70, (.36, .14, .24, 30), (.40, .12, -.20, 10), T=(5, k * 3, k * 5), M=(2, 0, 0), HD=(-5, k * 11, k * 6))
    elif motion == 'brow':
        do(.40, (.40, .14, .20, 10), None, T=-3); do(.45, (.16, .74, .13, 150), None, T=4, M=2, HD=(8, 0, -4)); do(.45, (.18, .76, -.05, 160), None, T=4, M=2, HD=(8, 0, 10)); do(.35, (.22, .66, .10, 130), None, T=3, HD=0)
        do(.50, (.34, .12, .26, 10), None, T=(5, 0, -8), M=2, HD=(8, 0, 20)); do(.60, (.34, .12, .26, 10), None, T=(6, 0, 8), M=2, HD=(8, 0, -20))
    else:
        raise ValueError(f'unknown bench motion {motion}')
    b.home()
    return b.keys, b.hard


def ground(motion):
    """Work away from a bench: picking things up, catching breath. Starts and ends upright."""
    up = dict(RA=(22, 0, 10), RE=34, RH=-30, LA=(14, 0, -8), LE=30, LH=-38, T=-5, M=-2, HD=-10, RL=-9, RK=-5, RF=14, LL=13, LK=-9, LF=-4)
    keys, t = [(0, up)], 0.0

    def do(dt, **p):
        nonlocal t
        t += dt
        keys.append((round(t, 4), {**up, **p}))
    if motion == 'pick':
        low = dict(T=-40, M=-16, HD=22, RL=44, RK=-92, RF=48, LL=10, LK=-74, LF=52, Y=-.24)
        for i, z in enumerate((20, -6, 34)):
            do(.65 if i == 0 else .35, **{**low, 'T': (-44, 0, -8 * i + 8), 'RA': (84, 0, -z), 'RE': 10, 'RH': -20, 'LA': (46, 0, -18), 'LE': 30, 'LH': 4})
            do(.16, **{**low, 'T': (-46, 0, -8 * i + 8), 'RA': (82, 0, -z), 'RE': 4, 'RH': -34, 'LA': (46, 0, -18), 'LE': 30, 'LH': 4})
            do(.40, **{**low, 'T': (-34, 0, 8), 'RA': (62, 0, 42), 'RE': 46, 'RH': -30, 'LA': (46, 0, -18), 'LE': 34, 'LH': 0, 'HD': (14, 0, 14)})      # into the basket
        do(.75, T=2, HD=0); do(.30)
    elif motion == 'bind':                                     # ties the bundle in the left hand and shakes it out
        for i in range(8):
            a = i * math.pi / 2; q = dict(T=-9, M=-3); reach(q, 'L', (.36, .06, -.07), 6 * math.sin(a), 0); reach(q, 'R', (.37 + .06 * math.cos(a), .03, -.04 + .07 * math.sin(a)), -50, 0); do(.35 if i == 0 else .15, **q, HD=-12)
        for k in (.10, -.02, .10, .04):
            q = dict(T=-5, M=-2); reach(q, 'L', (.38, .06 + k, -.10), 0, 0); reach(q, 'R', (.30, .0, .12), -50, 0); do(.16, **q, HD=-8)
        do(.45)
    elif motion == 'brow':
        do(.45, RA=(118, 0, 36), RE=104, RH=10, T=5, HD=6); do(.50, RA=(122, 0, 58), RE=108, RH=10, T=6, HD=(6, 0, 12)); do(.35, RA=(100, 0, 30), RE=96, RH=0, T=3)
        do(.55, T=(8, 0, -14), M=4, RA=(-10, 0, 0), RE=40, RH=-10, HD=(10, 0, -18)); do(.75, T=(8, 0, 14), M=4, RA=(-10, 0, 0), RE=40, RH=-10, HD=(10, 0, 26)); do(.50, T=-2, HD=(-4, 0, -14)); do(.40)
    else:
        raise ValueError(f'unknown ground motion {motion}')
    return keys, set()


SOIL = -.92


def bent(depth):
    """Legs and back of somebody stooping by depth 0..1."""
    k = lambda a, b: a + (b - a) * depth
    return dict(RL=k(-7, 46), RK=k(-8, -94), RF=k(15, 48), LL=k(11, 12), LK=k(-12, -76), LF=k(1, 52), Y=k(-.012, -.245), T=k(-8, -40), M=k(-3, -16))


def harvest(job, tool, item, angle):
    """Short strokes that begin at once, as farmers stay a second or two at each plant: take, pull or cut, drop into the basket."""
    high, depth, _ = HARVEST[job]
    y, keys, t = SOIL + high, [], 0.0
    berry = job == 'berryfarmer'
    strokes = ((.10, .0), (-.10, .05), (.18, -.05)) if not berry else ((.16, .0), (-.06, .16), (.05, -.14), (.22, .10), (-.14, .02), (.10, .20))
    lower = lambda d: dict(bent(d))

    def add(dt, d, R, HD=None, hard=False, **more):
        nonlocal t
        t += dt
        p = lower(d); p.update(more)
        reach(p, 'L', (.20 + .10 * d, -.10 - .42 * d, -.36, 0)[:3], 0, 0)                     # the basket hangs at the side
        reach(p, 'R', R[:3], R[3], angle if tool else 0)
        lean = trio(p['T'])[0] + trio(p['M'])[0]
        p['HD'] = HD if HD is not None else (max(-30, min(28, math.degrees(math.atan2(R[1] - .8 + .3 * d, max(R[0], .15))) * .6 - lean)), 0, max(-35, min(35, -R[2] * 70)))
        keys.append((round(t, 4), p))
    x = .46 if not berry else .34
    flat = -12 if tool == 'sickle' else -60
    for i, (z, dy) in enumerate(strokes):
        if tool == 'sickle':
            add(0 if i == 0 else .34, depth, (x - .04, y + dy, z + .30, flat), T=(bent(depth)['T'], 0, -14))
            add(.26, depth, (x, y + dy - .02, z - .16, flat), T=(bent(depth)['T'], 0, 12))
        else:
            add(0 if i == 0 else .34, depth, (x, y + dy + .04, z, flat)); add(.18, depth, (x + .05, y + dy, z - .02, flat - 12)); add(.12, depth * .9, (x - .03, y + dy + .05, z, flat + 14))      # grips and breaks it off
        add(.30, depth * .75, (.30, -.02 - .34 * depth, -.20, -50), T=(bent(depth * .75)['T'], 0, 16))
        if i == 3 and berry:                                                                 # one for the picker
            add(.40, .0, (.20, .56, .03, 30), HD=4); add(.45, .0, (.21, .55, .03, 24), HD=8)
    add(.34, depth, (x - .04 if tool == 'sickle' else x, y + strokes[0][1] + (0 if tool == 'sickle' else .04), strokes[0][0] + (.30 if tool == 'sickle' else 0), flat), T=(bent(depth)['T'], 0, -14 if tool == 'sickle' else 0))
    return keys, set()


def fell():
    """Three axe blows at the trunk, then the forester steps back and watches the tree go down."""
    import anim
    b, t, keys, hard = anim.STANCE, 0.0, [], set()
    up = anim.level('axe', 120, RA=(92, 0, -42), RE=52, LA=(82, 0, -62), LE=40, T=(6, 0, -34), HD=(0, 0, 26))
    hit = anim.level('axe', -4, RA=(66, 0, 26), RE=10, LA=(58, 0, -20), LE=20, T=(-14, 0, 24), M=-5, HD=(6, 0, -18), RK=-16, LK=-18, LL=18, Y=-.02)
    for i in range(3):
        for dt, p, h in ((.0 if i == 0 else .55, up, 0), (.25, up, 0), (.18, hit, 1), (.30, hit, 0)):
            t += dt; keys.append((round(t, 4), {**b, **p}))
            if h: hard.add(round(t, 4))
    calm = dict(RA=(26, 0, 8), RE=44, RH=-60, LA=(8, 0, 0), LE=20, LH=-10)
    for dt, p in ((.50, dict(calm, T=6, M=3, HD=14)), (1.3, dict(calm, T=8, M=3, HD=(18, 0, -6))), (.9, dict(calm, T=2, HD=(-12, 0, 4))), (.8, dict(calm, T=(0, 0, -10), HD=(-14, 0, -14)))):
        t += dt; keys.append((round(t, 4), {**b, **p}))
    more, _ = ground('brow')
    keys += [(round(t + .3 + q, 4), p) for q, p in more]
    return keys, hard


def plant():
    """Digs a hole, sets the sapling and treads the earth down."""
    low, keys, t = bent(.9), [], 0.0

    def add(dt, d, R, L, **more):
        nonlocal t
        t += dt
        p = dict(bent(d)); p.update(more)
        reach(p, 'R', R[:3], R[3], math.degrees(jobkit.ANGLES['shovel'])); reach(p, 'L', L[:3], L[3], 0)
        p['HD'] = (-trio(p['T'])[0] * .35 - 14, 0, 0)
        keys.append((round(t, 4), p))
    side = (.20, -.10, -.36, 0)
    add(0, .45, (.40, -.22, .12, 74), side); add(.22, .5, (.46, -.34, .10, 70), side); add(.30, .35, (.38, -.12, .20, 50), side, T=(-14, 0, -14))
    add(.45, .95, (.34, -.30, .26, 80), (.50, -.50, -.04, 0)); add(.35, 1.0, (.34, -.32, .26, 80), (.50, -.58, -.02, 0)); add(.35, 1.0, (.34, -.32, .26, 80), (.50, -.55, -.02, 0)); add(.5, .2, (.36, -.10, .20, 78), side); add(.3, .45, (.40, -.22, .12, 74), side)
    return keys, set()


def alive(frames):
    """Breathing and small shifts of weight on top of every clip; zero at both ends so phases join."""
    n = len(frames) - 1
    for i, p in enumerate(frames):
        t = i / FPS
        w = min(1, i / 8, (n - i) / 8)
        add = lambda k, v: p.__setitem__(k, np.array(trio(p.get(k, 0)), float) + np.array(v) * w)
        sway = math.sin(2 * math.pi * i / max(n, 1) * max(1, round(n / FPS / 3)))
        add('T', (.9 * math.sin(t * 2.4), .5 * sway, .8 * math.sin(t * 1.3)))
        add('HP', (0, 1.4 * sway, 0)); add('M', (0, -1.0 * sway, 0)); add('RL', (0, -1.4 * sway, 0)); add('LL', (0, -1.4 * sway, 0))
        add('HD', (.8 * math.sin(t * 3.1 + 1), .9 * math.sin(t * 1.7), 1.5 * math.sin(t * 1.1 + .6)))
    return frames
