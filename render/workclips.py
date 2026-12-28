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
    beekeeper=('rag', 'comb', None, 'polish', 'inspect'), fisherman=('knife', 'fish', None, 'slice', 'brow'), hempworker=('presslever', 'hempjoint', None))
GROUND = {n: 'pick' for n in ('chickenfarmer', 'composter', 'woodcutter', 'miner', 'waterpump', 'watergatherer')}
# crop -> (height of the hand above the ground, how deep the farmer bends, what is bound or carried afterwards)
HARVEST = dict(wheatfarmer=(.34, .55, 'sheaf'), barleyfarmer=(.30, .60, 'sheaf'), flaxfarmer=(.36, .55, 'bunch'), hempfarmer=(.12, .95, 'hempstalk'), cottonfarmer=(.72, .25, None), cabbagefarmer=(.20, .95, 'cabbage'),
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
    R, p = np.eye(3), np.array((pose.get('X', 0), pose.get('Y', 0), 0), float)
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


# ---------------------------------------------------------------- the hemp people: every hand is solved in every frame
SHOULDER, ELBOW = .3894, .3256
INSET = 0.0                                                    # how far the hands of the model being solved sit inside their joint; each Take sets it
CONTACT = dict(grip=jobkit.GRIP, pinch=jobkit.PINCH, edge=jobkit.SICKLE_EDGE, blade=jobkit.BLADE, bud=jobkit.BUD)


def contact(side, name):
    """A point of the closed hand, seen from the wrist."""
    x, y, n = CONTACT[name]
    return np.array((x, y, (-1 if side == 'R' else 1) * (INSET + n)))


def facing(side, d, palm):
    """Rotation of a hand whose knuckles point along d and whose palm looks towards `palm`."""
    d = np.array(d, float) / np.linalg.norm(d); palm = np.array(palm, float); palm -= d * (palm @ d); palm /= np.linalg.norm(palm)
    z = -palm if side == 'R' else palm
    return np.stack((np.cross(-d, z), -d, z), 1)


def angles(R):
    """The three bone angles (rz, rx, ry) of a rotation, the reverse of `turn`."""
    return tuple(math.degrees(a) for a in (math.atan2(R[1, 0], R[1, 1]), math.asin(max(-1.0, min(1.0, -R[1, 2]))), math.atan2(R[0, 2], R[2, 2])))


def smooth(keys, t):
    """Shape-preserving cubic through (time, vector) keys: flows through the keys, rests where two are equal and never overshoots."""
    T = np.array([k[0] for k in keys]); V = np.array([k[1] for k in keys], float); h = np.diff(T)[:, None]; s = np.diff(V, axis=0) / h
    i = int(np.clip(np.searchsorted(T, t, 'right') - 1, 0, len(T) - 2)); m = np.zeros_like(V)
    a, b = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    with np.errstate(divide='ignore', invalid='ignore'):
        m[1:-1] = np.where(s[:-1] * s[1:] > 0, (a + b) / (a / s[:-1] + b / s[1:]), 0)
    w = h[i, 0]; f = min(1.0, max(0.0, (t - T[i]) / w))
    return V[i] * (1 + 2 * f) * (1 - f) ** 2 + m[i] * w * f * (1 - f) ** 2 + V[i + 1] * f * f * (3 - 2 * f) + m[i + 1] * w * f * f * (f - 1)


class Take:
    """One loop told on separate tracks (body, each hand, eyes, things), so nothing starts or stops together."""

    def __init__(s, length, job, female):
        global INSET
        INSET = .26 - jobkit.ARM[job] + (.030 if female else .010)            # the same steps as in gen.py
        s.n, s.length = round(length * FPS), length
        s.hands, s.follow, s.pose, s.eyes, s.things, s.sets, s.beats, s.push = {'R': [], 'L': []}, [], [], [], {}, [(0, 0)], [], [(0, (0,)), (length, (0,))]

    def hand(s, side, t, name, at, d, palm):
        d, palm = (np.array(v, float) / np.linalg.norm(v) for v in (d, palm)); R = facing(side, d, palm); s.hands[side].append((t, np.r_[np.array(at, float) - R @ contact(side, name), d, palm]))

    def body(s, t, X=0.0, Y=-.012, twist=0.0, tip=0.0, side=0.0, hinge=-2.0, waist=-4.0, chest=-8.0):
        """Hips forward and down, turn to the left, tilt of the hips and of the chest to the right, and how far each part of the back bends."""
        s.pose.append((t, (X, Y, twist, tip, side, hinge, waist, chest)))

    def look(s, t, at): s.eyes.append((t, at))

    def stick(s, side, t0, t1, fn):
        """Between t0 and t1 the hand follows fn(t) -> (contact, place, direction, palm) exactly."""
        for t in (t0, t1): s.hand(side, t, *fn(t))
        s.follow.append((side, t0, t1, fn))

    def put(s, item, t, holder, at=None):
        """From t on the thing hangs on a holder (R, L, or W for the world), in the pose it has at that moment or at the given (place, rotation) or function of the time and both hands; holder None hides it."""
        s.things.setdefault(item, []).append((t, holder, at))

    def frames(s):
        out, spots = [], {q: (*anim_ankle(q), .11 * (1 if q == 'R' else -1)) for q in 'RL'}; bound, seen = {}, {}
        for i in range(s.n + 1):
            t = i / FPS; X, Y, twist, tip, side, hinge, waist, chest = smooth(s.pose, t); w = 2 * math.pi * i / s.n
            breath, sway = math.sin(w * round(s.length / 3.3)), math.sin(w * round(s.length / 5.2) + .7)
            p = dict(HP=(hinge, tip + .5 * sway, twist * .25), M=(waist, -tip - .3 * sway, twist * .30), T=(chest + .8 * breath, side + .4 * sway, twist * .45 + .6 * sway), X=X + .003 * sway, Y=Y + .001 * breath, SET=[v for q, v in s.sets if q <= t][-1], ITEMS={})
            for q in 'RL': leg(p, q, np.array(spots[q]))
            R, chest_ = torso(p); hold = {'W': (np.eye(3), np.zeros(3))}
            for q in 'RL':
                v = smooth(s.hands[q], t); fn = next((f for g, a, b, f in s.follow if g == q and a <= t <= b), None)
                if fn: name, at, d, palm = fn(t); H = facing(q, d, palm); wrist = np.array(at) - H @ contact(q, name)
                else: H, wrist = facing(q, v[3:6], v[6:]), v[:3]
                hold[q] = arm(p, q, R, chest_, wrist, H, smooth(s.push, t)[0])
            d = R.T @ (smooth(s.eyes, t) - chest_ - R @ (0, .52, 0))
            p['HD'] = (max(-48, min(30, math.degrees(math.atan2(d[1], math.hypot(d[0], d[2]))) * .74)), 1.2 * sway - side * .5, max(-62, min(62, math.degrees(math.atan2(-d[2], d[0])) * .88)))
            for item, track in s.things.items():
                now = [e for e in track if e[0] <= t + 1e-6]
                if not now or now[-1][1] is None: continue
                when, holder, at = now[-1]; HR, HP = hold[holder]; OR, OP = hold[item[1]]
                if at is not None: place, turned = at(t, hold) if callable(at) else at
                else:
                    if (item, when) not in bound: G, P = seen.get(item, hold[item[1]]); bound[item, when] = HR.T @ (P - HP), HR.T @ G        # taken as it lies
                    place, turned = bound[item, when]
                seen[item] = G, P = HR @ turned, HP + HR @ place; p['ITEMS'][item] = OR.T @ (P - OP), OR.T @ G
            if any(abs(t - q) < .5 / FPS for q in s.beats): p['HIT'] = 1
            out.append(p)
        return out


def anim_ankle(side):
    """Where the ankle stands in the relaxed stance of the other work clips, so that work and walk join."""
    import anim
    return anim.ankle(anim.STANCE, side)


def lying(side, name, at, along=(1, 0, 0), up=(0, 1, 0)):
    """Pose of a thing that is not in a hand: its contact point at `at`, its x axis along `along`, its y axis near `up`."""
    x = np.array(along, float) / np.linalg.norm(along); y = np.array(up, float); y -= x * (x @ y); y /= np.linalg.norm(y); R = np.stack((x, y, np.cross(x, y)), 1)
    return np.array(at, float) - R @ contact(side, name), R


def leg(p, side, ankle):
    """Hip, knee and ankle angles that keep the foot flat on its spot under any hips."""
    H = turn(*trio(p['HP'])); socket = np.array((p['X'], p['Y'], 0)) + H @ (0, -.075, .11 if side == 'R' else -.11); thigh, shin = np.array((.06, -.40)), np.array((-.06, -.365)); a, b = np.linalg.norm(thigh), np.linalg.norm(shin)
    d = ankle - socket; r = min(np.linalg.norm(d), (a + b) * .9995); y = -d / np.linalg.norm(d); x = np.array((1, 0, 0)) - y * y[0]; x /= np.linalg.norm(x); F = np.stack((x, y, np.cross(x, y)), 1)
    bend = -math.acos(max(-1.0, min(1.0, (r * r - a * a - b * b) / (2 * a * b)))) - math.atan2(shin[1], shin[0]) + math.atan2(thigh[1], thigh[0]); K = turn(math.degrees(bend)); v = thigh + (K @ (*shin, 0))[:2]
    W = F @ turn(-90 - math.degrees(math.atan2(v[1], v[0]))); p[side + 'L'], p[side + 'K'], p[side + 'F'] = angles(H.T @ W), (math.degrees(bend), 0, 0), angles((W @ K).T)


def arm(p, side, R, chest, wrist, hand, flare=0.0):
    """Solves shoulder, elbow and wrist for a hand at `wrist` turned as `hand`; the elbow hangs down and a little outwards, or sticks out to push (flare 1). Returns the pose the hand really gets."""
    sd = 1 if side == 'R' else -1; s = chest + R @ (0, .275, .26 * sd); d = wrist - s; r = min(np.linalg.norm(d), SHOULDER + ELBOW - .002); d = d / np.linalg.norm(d)
    pole = np.array((-.45, 1.7 * flare - 1, 0)) + R @ (0, 0, (.50 + .75 * flare) * sd); pole -= d * (pole @ d); pole /= np.linalg.norm(pole); c = (SHOULDER ** 2 + r * r - ELBOW ** 2) / (2 * SHOULDER * r); elbow = s + SHOULDER * (d * c + pole * math.sqrt(max(0, 1 - c * c)))
    u, f = (elbow - s) / SHOULDER, (s + d * r - elbow) / ELBOW; x = f - u * (f @ u); x /= np.linalg.norm(x); U = np.stack((x, -u, np.cross(x, -u)), 1); bend = turn(math.degrees(math.acos(max(-1.0, min(1.0, u @ f)))))
    p[side + 'A'], p[side + 'E'], p[side + 'H'] = angles(R.T @ U), (math.degrees(math.acos(max(-1.0, min(1.0, u @ f)))), 0, 0), angles((U @ bend).T @ hand)
    return hand, s + d * r


# Places on the hemp workshop, seen from the crafter: the press stands in the middle, so the bench looks the same from both sides.
TRAY, SNIPS, PLATE, MAT, DISH = (.46, .112, -.30), (.43, .100, .20), (.66, .164, 0), (.36, .112, 0), (.47, .094, .31)
PIN = np.array((.74, .266, 0))                                 # axle of the press lever


def crafter(female):
    """Picks a flower, trims it, presses it with the weight of the body, checks the rosin, rolls a joint and puts it away."""
    s = Take(25.0, 'hempworker', female); lever = [(0, (100,)), (8.75, (100,)), (9.5, (140,)), (10.1, (166,)), (10.5, (171,)), (10.75, (168,)), (11.15, (178,)), (11.8, (178,)), (12.7, (100,)), (25, (100,))]
    tilt = lambda t: math.radians(smooth(lever, t)[0]); bar = lambda t: PIN + jobkit.LEVER * np.array((math.cos(tilt(t)), math.sin(tilt(t)), 0)); down = lambda t: min(1.0, (math.degrees(tilt(t)) - 100) / 78)
    rest = lambda sd: ('grip', (.35, .125, .15 * sd), (.92, -.25, -.30 * sd), (0, -1, -.25 * sd))

    # --- trimming: the flower is turned between the fingers while the snips bite along it
    def flower(t):
        a = math.radians(-30 + 34 * (t - 2.6) / 1.0 - 9 * math.sin((t - 2.6) * 2.9)); d = np.array((.93, .20, .30)); d /= np.linalg.norm(d); p = np.array((-.15, .75, .60)); p -= d * (p @ d); p /= np.linalg.norm(p)
        return 'bud', (.400 + .006 * math.sin(t * 1.9), .285 + .008 * math.sin(t * 1.3 + 1), -.015 + .006 * math.sin(t * 1.6)), d, p * math.cos(a) + np.cross(d, p) * math.sin(a)

    def snip(t):
        _, at, d, _ = flower(t); k = (t - 2.6) * 2.45; bite = max(0.0, math.sin(2 * math.pi * k)) ** 1.3; row = math.floor(k); f = lambda n: .024 * math.sin(n * 2.1 + .4); e = min(1, (k - row) / .50); along = f(row - 1) + (f(row) - f(row - 1)) * e * e * (3 - 2 * e)
        return 'blade', np.array(at) + d * along + np.array((-.002, .014, .018)) * (.10 + 1.0 * bite), (.70, .02 - .12 * bite, -.70), (.05 - .12 * bite, -1, -.10)

    # --- rolling: thumbs and index fingers move against each other, never quite together
    def paper(t):
        k = (t - 15.1) * 2 * math.pi * 1.05; g = min(1, max(0, t - 15.1) / .4, max(0, 18.6 - t) / .4); return np.array((.330 + .006 * g * math.sin(k), .225 + .005 * g * math.cos(k) + .010 * math.sin((t - 15.1) * .9), 0)), 200 * g * math.sin(k)

    def fingers(sd):
        def fn(t):
            at, _ = paper(t); k = (t - 15.1) * 2 * math.pi * 1.05 + .55 * sd; g = min(1, max(0, t - 15.1) / .4, max(0, 18.6 - t) / .4)
            return 'pinch', at + (0, 0, sd * .027), (.62 + .10 * g * math.sin(k), -.38 + .16 * g * math.cos(k), -.68 * sd), (-.45, -.70 - .10 * g * math.sin(k), -.25 * sd)
        return fn

    def stick(t, hold):
        a, b = (hold[q][1] + hold[q][0] @ contact(q, 'pinch') for q in 'LR'); spin = math.radians(paper(t)[1]); return lying('L', 'pinch', (a + b) / 2, b - a, (math.cos(spin), math.sin(spin), 0))

    def grab(sd):
        return lambda t: ('grip', bar(t) + (0, 0, sd * .078), (.93, .42 - 1.05 * down(t), -(.10 + .28 * down(t)) * sd), (.35 - .60 * down(t), -1, 0))
    kept = lying('L', 'pinch', DISH, (-.45, 0, 1))

    rolled = facing('R', (.62, .05, -.76), (-.50, -.75, -.15))[2]    # the joint lies along z between both hands; this is how the right one keeps it

    def lower(t, hold):
        """The joint levels out between the fingers on its way down to the dish."""
        H, at = hold['R']; k = min(1, max(0, (t - 22.3) / 1.0)); k *= k * (3 - 2 * k); x = (1 - k) * (H @ rolled) + k * kept[1][:, 0]; x /= np.linalg.norm(x); return lying('L', 'pinch', at + H @ contact('R', 'pinch') - x * .029, x)

    # right hand
    s.hand('R', 0, *rest(1)); s.hand('R', .55, 'grip', (.41, .165, .20), (.80, -.35, .42), (0, -1, 0)); s.hand('R', .95, 'grip', SNIPS, (.82, -.10, .50), (0, -1, 0)); s.hand('R', 1.10, 'grip', SNIPS, (.82, -.10, .50), (0, -1, 0))
    s.hand('R', 1.75, 'grip', (.34, .27, .20), (.80, -.05, -.45), (0, -1, -.1)); s.stick('R', 2.6, 6.5, snip); s.hand('R', 6.95, 'grip', (.38, .22, .20), (.86, -.12, .10), (0, -1, 0)); s.hand('R', 7.45, 'grip', SNIPS, (.82, -.10, .50), (0, -1, 0)); s.hand('R', 7.60, 'grip', SNIPS, (.82, -.10, .50), (0, -1, 0))
    s.hand('R', 8.05, 'grip', (.45, .42, .19), (.92, .15, .05), (.1, -1, 0)); s.stick('R', 8.55, 12.85, grab(1)); s.hand('R', 13.3, 'grip', (.42, .36, .20), (.95, -.15, -.10), (0, -1, -.15)); s.hand('R', 13.9, 'grip', (.40, .125, .22), (.92, -.28, -.25), (0, -1, -.2))
    s.hand('R', 14.45, 'pinch', (.36, .118, .045), (.62, -.60, -.50), (-.45, -.70, -.25)); s.hand('R', 14.70, 'pinch', (.36, .114, .030), (.62, -.55, -.60), (-.45, -.70, -.25)); s.stick('R', 15.1, 18.6, fingers(1))
    # left hand
    s.hand('L', 0, *rest(-1)); s.hand('L', .50, 'pinch', (.40, .20, -.26), (.88, -.30, -.25), (0, -.9, .4)); s.hand('L', 1.05, 'pinch', TRAY, (.92, -.24, -.22), (-.1, -.80, .55)); s.hand('L', 1.25, 'pinch', TRAY, (.92, -.24, -.22), (-.1, -.80, .55))
    s.hand('L', 1.80, 'pinch', (.36, .27, -.17), (.72, -.10, .40), (-.4, .1, .8)); s.stick('L', 2.6, 6.5, flower); s.hand('L', 7.05, 'bud', (.50, .30, -.05), (.95, -.05, .28), (-.1, -.55, .8)); s.hand('L', 7.65, 'bud', PLATE, (.97, -.12, .16), (0, -.75, .6)); s.hand('L', 7.90, 'bud', PLATE, (.97, -.12, .16), (0, -.75, .6))
    s.hand('L', 8.30, 'grip', (.46, .40, -.20), (.95, .15, .08), (.1, -1, .1)); s.stick('L', 8.72, 12.55, grab(-1)); s.hand('L', 12.95, 'grip', (.44, .30, -.17), (.97, -.10, .10), (0, -1, .2))
    s.hand('L', 13.45, 'pinch', (.615, .200, -.05), (.92, -.32, .25), (0, -.8, .55)); s.hand('L', 13.75, 'pinch', (.610, .204, -.03), (.92, -.32, .25), (0, -.8, .55)); s.hand('L', 14.45, 'pinch', (.36, .118, -.045), (.62, -.60, .50), (-.45, -.70, .25)); s.hand('L', 14.70, 'pinch', (.36, .114, -.030), (.62, -.55, .60), (-.45, -.70, .25)); s.stick('L', 15.1, 18.6, fingers(-1))
    # sealed at the lips, the tip twisted, a look, then away
    lips = np.array((.262, .575, 0))
    for sd, q in ((1, 'R'), (-1, 'L')):
        for t, z in ((19.2, -.030), (19.75, .030)): s.hand(q, t, 'pinch', lips + (0, 0, z + sd * .029), (.05, .72, -.68 * sd), (-.85, -.20, -.25 * sd))
        s.hand(q, 20.35, 'pinch', (.335, .36, sd * .030), (.62, .05, -.76 * sd), (-.50, -.75, -.15 * sd))
    for t, a in ((20.55, 38), (20.75, -22), (20.95, 40), (21.15, 0)): s.hand('R', t, 'pinch', (.335, .362, .031), (.62, .05, -.76), (-.50 + a * .010, -.75 + a * .003, -.15 - a * .008))
    s.hand('R', 21.6, 'pinch', (.32, .42, .06), (.70, .25, -.66), (-.50, -.70, -.15)); s.hand('R', 22.1, 'pinch', (.32, .425, .07), (.72, .28, -.60), (-.50, -.70, -.20)); s.hand('R', 23.0, 'pinch', (.45, .20, .29), (.85, -.25, .10), (-.15, -.95, -.40)); end = np.array(DISH) + kept[1][:, 0] * .029; s.hand('R', 23.4, 'pinch', end, (.90, -.26, .15), (-.1, -1, -.35)); s.hand('R', 23.65, 'pinch', end, (.90, -.26, .15), (-.1, -1, -.35)); s.hand('R', 24.15, 'grip', (.40, .19, .24), (.90, -.30, 0), (0, -1, -.3)); s.hand('R', 25, *rest(1))
    s.hand('L', 21.25, 'pinch', (.335, .36, -.030), (.62, .05, .76), (-.50, -.75, .15)); s.hand('L', 21.9, 'grip', (.33, .20, -.14), (.90, -.20, .30), (-.1, -1, .2)); s.hand('L', 22.6, *rest(-1)); s.hand('L', 25, *rest(-1))
    # things
    own = (np.zeros(3), np.eye(3)); laid = lying('R', 'grip', (SNIPS[0], SNIPS[1] - .008, SNIPS[2]), np.cross((.82, -.10, .50), (0, -1, 0)), (-.82, .10, -.50))
    s.put('AR', 0, 'W', laid); s.put('AR', 1.0, 'R'); s.put('AR', 7.5, 'W', laid); s.put('AL', 1.15, 'L', own); s.put('AL', 7.80, 'W'); s.put('AL', 10.3, None)
    s.put('BR', 0, 'W', lambda t, _: lying('R', 'grip', bar(t), PIN - bar(t), np.cross((0, 0, 1), PIN - bar(t)))); s.put('BL', 0, 'W', kept); s.put('BL', 14.5, None); s.put('BL', 14.70, 'W', stick); s.put('BL', 21.20, 'R'); s.put('BL', 22.3, 'W', lower); s.put('BL', 23.55, 'W', kept)
    # body: weight on the right leg while trimming, over the lever while pressing, back on the left while rolling
    s.body(0); s.body(1.05, side=-3, twist=3, hinge=-4, chest=-14); s.body(1.9, tip=.8, chest=-9); s.body(2.7, tip=1.8, side=1.5, waist=-6, chest=-13, X=.01); s.body(4.6, tip=1.2, side=-1.5, twist=2, waist=-7, chest=-15, X=.01); s.body(6.4, tip=1.6, side=1, waist=-6, chest=-13); s.body(7.75, twist=-9, hinge=-5, waist=-7, chest=-15, X=.02)
    s.body(8.75, X=.0, Y=-.008, hinge=-2, waist=-2, chest=-4); s.body(9.5, X=-.005, Y=-.022, hinge=-5, waist=-6, chest=-9); s.body(10.45, X=-.075, Y=-.050, hinge=-9, waist=-6, chest=-8, tip=.6); s.body(10.75, X=-.065, Y=-.036, hinge=-7, waist=-5, chest=-7); s.body(11.15, X=-.095, Y=-.078, hinge=-13, waist=-7, chest=-8, tip=-.6); s.body(11.8, X=-.090, Y=-.074, hinge=-12, waist=-7, chest=-8); s.body(12.65, X=0, Y=-.010, hinge=-3, waist=-3, chest=-7)
    s.body(13.55, X=-.04, Y=-.016, hinge=-10, waist=-9, chest=-16, side=4, tip=-.8, twist=-8); s.body(14.6, tip=-1, waist=-5, chest=-15, hinge=-4); s.body(15.4, tip=-1.6, side=-1, waist=-5, chest=-10); s.body(17.2, tip=-1.0, side=1.5, waist=-6, chest=-12, twist=-2); s.body(18.6, tip=-1.4, waist=-4, chest=-9); s.body(19.4, waist=-3, chest=-6, hinge=-1); s.body(20.4, chest=-7, side=1); s.body(22.0, X=-.01, tip=1, hinge=0, waist=-1, chest=-3, side=-2); s.body(23.5, hinge=-4, waist=-6, chest=-14, side=3, twist=-4); s.body(25)
    # eyes lead the hands
    for t, at in ((0, (.45, .10, -.10)), (.35, SNIPS), (.80, TRAY), (1.3, TRAY), (1.9, (.38, .28, -.02)), (6.0, (.37, .30, -.01)), (6.6, PLATE), (7.2, SNIPS), (7.5, PLATE), (7.9, PLATE), (8.3, (.60, .62, 0)), (9.0, (.62, .55, 0)), (9.9, PLATE), (11.8, PLATE), (12.4, (.60, .45, 0)), (13.1, PLATE), (14.0, PLATE), (14.4, MAT), (15.2, (.33, .22, 0)), (18.5, (.33, .22, 0)), (19.1, (.32, .50, 0)), (19.8, (.32, .50, 0)), (20.4, (.34, .36, .02)), (21.3, (.33, .40, .05)), (22.2, (.33, .42, .07)), (22.7, DISH), (23.7, DISH), (24.4, (.5, .15, 0)), (25, (.45, .10, -.10))): s.look(t, at)
    s.push = [(0, (0,)), (8.9, (0,)), (9.9, (.45,)), (11.8, (.45,)), (12.9, (.55,)), (13.9, (.55,)), (14.5, (0,)), (25, (0,))]; s.beats = [2.6 + (k + .55) / 2.45 for k in range(9)] + [10.3, 11.1]; s.sets = [(0, 0), (8.0, 1)]
    return s.frames()


def reaper(female):
    """Squats at the plant, holds the stem, cuts it just above the ground, stands up with it over the arm, lays it on the pile and looks after the next one."""
    s = Take(16.0, 'hempfarmer', female); foot = np.array((.66, SOIL + .16, 0)); stem = foot + (0, jobkit.HOLD, 0); pile = np.array((.06, SOIL + .13, -.50)); hang = ('grip', (.13, -.165, .31), (.30, -.95, .02), (0, .05, -1))
    # left hand: stem, over the arm, pile, then the flowers of the next plant
    hold = ((.95, -.12, .12), (-.12, 0, 1))

    def stalk(u, d):
        """Direction and palm of a left hand reaching along d whose stalk points up along u, past the head and the shoulder."""
        u = np.array(u) / np.linalg.norm(u); d = np.array(d) - u * (u @ d); return d, np.cross(d, u)
    s.hand('L', 0, 'grip', (.24, -.12, -.24), (.70, -.70, .10), (0, 0, 1)); s.hand('L', .70, 'grip', stem + (-.03, 0, -.02), *hold); s.hand('L', .85, 'grip', stem, *hold); s.hand('L', 1.60, 'grip', stem, *hold); s.hand('L', 2.1, 'grip', (.60, -.08, -.20), *stalk((.12, .95, -.28), (.90, 0, .20))); s.hand('L', 3.0, 'grip', (.28, .20, -.23), *stalk((-.20, .93, -.30), (.80, .05, .50))); s.hand('L', 4.1, 'grip', (.27, .21, -.24), *stalk((-.22, .92, -.31), (.78, .05, .52)))
    s.hand('L', 4.9, 'grip', (.26, -.12, -.44), (.55, -.70, -.20), (0, .1, 1)); s.hand('L', 5.75, 'grip', pile + (0, .03, 0), (-.10, -.99, -.03), (0, 0, 1)); s.hand('L', 6.0, 'grip', pile + (0, .02, 0), (-.10, -.99, -.03), (0, 0, 1)); s.hand('L', 6.6, 'grip', (.16, -.42, -.42), (.45, -.88, 0), (0, 0, 1)); s.hand('L', 7.6, 'pinch', (.42, .26, -.13), (.85, .15, .35), (0, -.35, .95))
    top, low = np.array((.56, .38, -.04)), np.array((.54, .10, .02)); touch = ((.86, .30, .38), (-.10, .75, .65)); pluck = ((.88, -.32, .30), (0, -.55, .83))
    s.hand('L', 8.2, 'pinch', top, *touch); s.hand('L', 8.5, 'pinch', top, *touch); s.hand('L', 9.4, 'pinch', top + (-.05, .03, -.02), (.86, .36, .30), (-.45, .80, .40)); s.hand('L', 10.3, 'pinch', top + (-.05, .025, .02), (.84, .30, .45), (.15, .70, .70)); s.hand('L', 11.0, 'pinch', top, *touch); s.hand('L', 11.7, 'pinch', (.46, .24, -.03), (.88, 0, .34), (0, -.1, 1))
    s.hand('L', 12.3, 'pinch', low, *pluck); s.hand('L', 12.7, 'pinch', low + (.0, -.004, 0), *pluck); s.hand('L', 12.95, 'pinch', low + (-.07, -.05, -.02), (.80, -.52, .28), (0, -.45, .88)); s.hand('L', 13.7, 'pinch', (.24, .02, -.30), (.65, -.65, -.10), (0, -.2, 1)); s.hand('L', 14.8, 'grip', (.20, -.16, -.28), (.55, -.82, 0), (0, 0, 1)); s.hand('L', 16, 'grip', (.24, -.12, -.24), (.70, -.70, .10), (0, 0, 1))
    # right hand with the sickle: the blade goes round the stem and is drawn towards the body
    reap = ((.34, -.93, .06), (.10, 0, -1)); s.hand('R', 0, 'grip', (.22, -.12, .31), (.45, -.88, .05), (0, 0, -1)); s.hand('R', .55, 'edge', foot + (-.03, .27, .20), *reap); s.hand('R', .95, 'edge', foot + (.055, .005, .06), *reap); s.hand('R', 1.12, 'edge', foot + (.030, 0, .015), *reap); s.hand('R', 1.42, 'edge', foot + (-.010, 0, .0), (.30, -.95, .02), (.22, 0, -1)); s.hand('R', 1.56, 'edge', foot + (-.075, .01, .01), (.26, -.96, .0), (.30, 0, -1)); s.hand('R', 2.3, 'grip', (.16, -.42, .32), (.35, -.93, 0), (0, 0, -1)); s.hand('R', 3.1, *hang); s.hand('R', 4.2, *hang)
    s.hand('R', 5.6, 'grip', (.46, -.70, .16), (.10, -1, 0), (0, 0, -1)); s.hand('R', 6.1, 'grip', (.46, -.70, .16), (.10, -1, 0), (0, 0, -1)); s.hand('R', 7.4, *hang); s.hand('R', 9.8, 'grip', (.15, -.155, .32), (.34, -.93, .02), (0, .05, -1)); s.hand('R', 13.0, *hang); s.hand('R', 16, 'grip', (.22, -.12, .31), (.45, -.88, .05), (0, 0, -1))
    # things: the stalk is taken over from the plant at the moment of the cut and joins the pile
    s.put('AR', 0, 'R', (np.zeros(3), np.eye(3))); s.put('AL', 0, 'W', lying('L', 'grip', pile + (.10, -.03, -.05), (1, .03, .10))); s.put('BL', 1.40, 'W', lying('L', 'grip', stem, (0, 1, 0), (-1, 0, 0))); s.put('BL', 1.50, 'L'); s.put('BL', 5.9, 'W')
    # body: hips back and down, knees over the feet, up again out of the legs
    s.body(0, X=-.02, Y=-.05, hinge=-9, waist=-8, chest=-13); s.body(.85, X=-.10, Y=-.41, hinge=-26, waist=-18, chest=-18, side=-9, twist=26); s.body(1.15, X=-.10, Y=-.44, hinge=-27, waist=-19, chest=-19, side=-10, twist=28); s.body(1.56, X=-.12, Y=-.43, hinge=-26, waist=-18, chest=-17, side=-10, twist=24); s.body(2.3, X=-.10, Y=-.20, hinge=-19, waist=-11, chest=-13); s.body(3.1, X=.0, Y=-.010, hinge=1, waist=0, chest=1, side=2, tip=1); s.body(4.1, hinge=1, waist=1, chest=2, side=3, twist=6, tip=1.5)
    s.body(5.0, X=-.10, Y=-.20, hinge=-17, waist=-13, chest=-13, twist=34, side=-5); s.body(5.8, X=-.16, Y=-.48, hinge=-25, waist=-18, chest=-18, twist=38, side=-10); s.body(6.05, X=-.16, Y=-.48, hinge=-25, waist=-18, chest=-18, twist=38, side=-10); s.body(7.3, X=-.01, Y=-.014, hinge=-3, waist=-3, chest=-5, twist=4)
    s.body(8.4, tip=-1.2, hinge=-4, waist=-5, chest=-10, twist=-4); s.body(9.9, tip=-1.5, hinge=-5, waist=-6, chest=-12, twist=-3, side=2, X=.01); s.body(11.2, tip=-.5, hinge=-3, waist=-4, chest=-9, side=-2); s.body(12.5, tip=1.2, hinge=-7, waist=-7, chest=-13, twist=-6, X=.01); s.body(13.6, tip=1, hinge=-2, waist=-2, chest=-3, twist=3); s.body(14.6, hinge=0, waist=0, chest=0, twist=-3); s.body(16, X=-.02, Y=-.05, hinge=-9, waist=-8, chest=-13)
    for t, at in ((0, (.65, -.30, 0)), (.5, (.66, -.70, 0)), (1.6, (.64, -.76, 0)), (2.1, (.66, -.10, -.05)), (2.9, (.60, .40, -.15)), (4.0, (.55, .55, -.45)), (4.5, (.25, -.40, -.55)), (5.9, (.25, -.80, -.54)), (6.6, (.70, -.20, -.10)), (7.6, (.60, .36, -.04)), (9.0, (.60, .42, -.05)), (10.4, (.60, .36, .0)), (11.4, (.58, .15, .02)), (12.8, (.55, .10, .03)), (13.6, (.45, -.10, -.25)), (14.6, (1.6, .30, .50)), (16, (.65, -.30, 0))): s.look(t, at)
    s.beats = [1.42]
    return s.frames()


WHOLE = dict(hempworker=crafter, hempfarmer=reaper)            # jobs whose whole loop is one story, solved for men and women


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


if __name__ == '__main__':                                     # self-check: feet stay on their spots, no arm is overstretched, loops close
    solve, short = arm, []

    def arm(p, side, R, chest, wrist, *more):
        got = solve(p, side, R, chest, wrist, *more); short.append(float(np.linalg.norm(got[1] - wrist))); return got

    def ankle(p, side):
        H, sd = turn(*trio(p['HP'])), 1 if side == 'R' else -1; L = H @ turn(*p[side + 'L'])
        return np.array((p['X'], p['Y'], 0)) + H @ (0, -.075, .11 * sd) + L @ (.06, -.40, 0) + L @ turn(*p[side + 'K']) @ (-.06, -.365, 0)
    for job, story_ in WHOLE.items():
        for female in (False, True):
            short.clear(); clip = story_(female); slide = max(np.linalg.norm(ankle(p, q) - ankle(clip[0], q)) for p in clip for q in 'RL'); seam = max(np.abs(np.subtract(trio(clip[0][k]), trio(clip[-1][k]))).max() for k in clip[0] if k not in ('ITEMS', 'SET', 'HIT'))
            print(job, 'female' if female else 'male', len(clip), f'frames, feet {slide * 1000:.2f} mm, reach {max(short) * 1000:.2f} mm, seam {seam:.3f} deg'); assert slide < .001 and max(short) < .02 and seam < .01
