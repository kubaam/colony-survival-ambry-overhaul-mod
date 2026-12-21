"""Blender batch: refines every block mesh of the game (furniture, beds, fences, roofs, doors, ...).

blender -b --python furniture.py -- <out folder> [name filter]
Faces and edges lying on a block boundary keep their exact outline, and all colour noise repeats per block, so neighbours join.
"""
import glob
import json
import math
import os
import re
import struct
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import meshio
from materials import MATS, material

GAME = os.environ['CS_GAME'] + '/gamedata/meshes/'
SKIP = re.compile(r'(^|/)(outlinedblock|quarterblock|topdowntrigger|fuse|monster\d|skeleton|painting|mill\.|odditypress|arrow|crossbowbolt|slingbullet|glider|jobs/)')
CHEAP = re.compile(r'(meshes_|pillar|architrave|stair|crownmoulding|corbel|torch|lantern)')          # placed by the hundreds
FIRE = re.compile(r'^(furnace|blastfurnace|bloomery|kiln|glassblower)')
LAYER = 'c'


def rnd(*k):
    """Deterministic 0..1 value from numbers, repeating every block."""
    v = math.sin(sum(round((x % 1.0) * 997) * m for x, m in zip(k, (12.9898, 78.233, 37.719, 9.151)))) * 43758.5453
    return v - math.floor(v)


def on_border(values):
    """True when all values lie on one block boundary plane (…, -0.5, 0.5, 1.5, …)."""
    r = [abs((v - .5) - round(v - .5)) < .0015 for v in values]
    return all(r) and max(values) - min(values) < .003


def border_face(f):
    return any(on_border([v.co[a] for v in f.verts]) for a in range(3))


def to_bmesh(g, name):
    bm = bmesh.new()
    lay = bm.loops.layers.float_color.new(LAYER)
    L = {k: bm.faces.layers.int.new(k) for k in ('mat', 'joint', 'narrow')}
    L['tint'] = bm.faces.layers.float.new('tint')
    look, col = {}, []
    for c in g['col']:
        k = tuple(np.round(c, 4))
        if k not in look:
            look[k] = material(name, g['raw'][len(col)])
        m, new, main = look[k]
        col.append(c if new is None else np.clip(np.array(new) * np.clip(np.mean(c) / max(np.mean(main), .02), .85, 1.12), 0, 1))
    mats = [MATS.index(look[tuple(np.round(c, 4))][0]) for c in g['col']]
    keys, verts = {}, []
    for p in g['pos']:
        k = tuple(np.round(p, 4))
        if k not in keys:
            keys[k] = bm.verts.new(p)
        verts.append(keys[k])
    for f in g['faces']:
        vs = [verts[i] for i in f]
        if len(set(vs)) < 3:
            continue
        try:
            face = bm.faces.new(vs)
        except ValueError:                                     # second side of a double-sided sheet
            vs = [bm.verts.new(v.co) for v in vs]
            face = bm.faces.new(vs)
        for lp, i in zip(face.loops, f):
            lp[lay] = (*col[i], 1)
        face[L['mat']], face[L['tint']] = mats[f[0]], 1.0
    bm.normal_update()
    return bm, lay, L


def color(f, lay):
    return np.mean([tuple(lp[lay])[:3] for lp in f.loops], 0)


def bevel(bm, lay, width):
    """Chamfers hard edges; returns the ids of the new narrow faces."""
    edges = []
    for e in bm.edges:
        if len(e.link_faces) != 2 or e.calc_length() < .030:
            continue
        a, b = e.link_faces
        if a.normal.length < .5 or b.normal.length < .5 or a.normal.angle(b.normal) < math.radians(35) or border_face(a) or border_face(b):
            continue
        if any(on_border([v.co[k] for v in e.verts]) for k in range(3)):
            continue
        if min(min(x.calc_length() for x in f.edges) for f in (a, b)) < width * 2.6:
            continue
        edges.append(e)
    if not edges:
        return
    geom = edges + list({v for e in edges for v in e.verts})
    bmesh.ops.bevel(bm, geom=geom, offset=width, offset_type='OFFSET', segments=1, profile=.5, affect='EDGES', clamp_overlap=True, material=-1, loop_slide=True)
    bm.normal_update()


def dissolve_flat(bm, lay):
    """Joins triangle pairs of one colour into quads so boards can run over whole surfaces."""
    bmesh.ops.join_triangles(bm, faces=[f for f in bm.faces if len(f.verts) == 3], cmp_vcols=True, angle_face_threshold=.02, angle_shape_threshold=math.pi)


def cut(bm, faces, co, no):
    geom = list(faces) + list({e for f in faces for e in f.edges}) + list({v for f in faces for v in f.verts})
    r = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=co, plane_no=no)
    return [g for g in r['geom'] if isinstance(g, bmesh.types.BMFace) and g.is_valid]


def frame(f):
    """Two directions on a face: horizontal, and up (or north on floors)."""
    n = f.normal
    if abs(n.y) > .8:
        return Vector((1, 0, 0)), Vector((0, 0, 1))
    across = Vector((0, 1, 0)).cross(n).normalized()
    if across.x < -.01 or abs(across.x) <= .01 and across.z < 0:
        across = -across                                       # same numbering on both sides of a wall
    return across, Vector((0, 1, 0))


def reach(vs, d):
    q = [c.dot(d) for c in vs]
    return min(q), max(q)


def slices(bm, parts, d, step, gap=0.0, phase=0.0):
    """Cuts parts on a fixed grid (neighbouring blocks line up); gap > 0 leaves narrow joint strips."""
    lo, hi = reach([v.co for p in parts for v in p.verts], d)
    k = math.ceil((lo - phase) / step)
    while k * step + phase < hi:
        for c in ((k * step + phase - gap / 2, k * step + phase + gap / 2) if gap else (k * step + phase,)):
            if lo + .004 < c < hi - .004:
                parts = [p for p in cut(bm, parts, d * c, d) if p.is_valid]
        k += 1
    return parts


def cell(p, d, step, phase=0.0):
    """(number of the grid cell, distance of the part's middle from the nearest grid line)"""
    c = (p.calc_center_median().dot(d) - phase) / step
    return math.floor(c), abs(c - round(c)) * step


def planks(bm, f, L, sheets, fine):
    u, v = frame(f)
    whole = sheets.get(sheet_of(f)) or [x.co for x in f.verts]
    own = [b - a for a, b in (reach([x.co for x in f.verts], d) for d in (u, v))]
    post = max(own) > 2.2 * min(own) and min(own) < .24       # a leg or beam is one piece, not a wall of planks
    ext = own if post else [b - a for a, b in (reach(whole, u), reach(whole, v))]
    along, across = (u, v) if ext[0] >= ext[1] * .98 else (v, u)
    lo, hi = reach([x.co for x in f.verts], across)
    if max(ext) < .16 or min(ext) < .06 or hi - lo < .045 or post and not fine:
        return
    step = 8 if post else 1 / 8 if hi - lo > .30 else 1 / 12
    for p in slices(bm, [f], across, step, .007, .5):
        k, off = cell(p, across, step, .5)
        if off < .0045:
            p[L['joint']] = 1
            continue
        tint = .86 + .26 * rnd(k * .137, abs(along.y) * .31, round(f.normal.y) * .17 + .3)
        p[L['tint']] = tint
        if not fine:
            continue
        a, b = reach([x.co for x in p.verts], across)
        streaks = [p]
        for i in (1, 2, 3):                                    # grain: uneven streaks along the plank
            c = a + (b - a) * (i / 4 + .09 * (rnd(k * .31, i * .27) - .5))
            streaks = [q for q in cut(bm, streaks, across * c, across) if q.is_valid]
        for q in streaks:
            m = q.calc_center_median().dot(across)
            q[L['tint']] = tint * (.90 + .20 * rnd(round((m - a) / (b - a) * 4) * .23, k * .41))


def bricks(bm, f, L, sheets, fine, high=1 / 10, long=1 / 5, gap=.012, spread=.36):
    u, v = frame(f)
    rows = {}
    for p in slices(bm, [f], v, high, gap, .5):
        k, off = cell(p, v, high, .5)
        if off < gap * .6:
            p[L['joint']] = 1
        else:
            rows.setdefault(k, []).append(p)
    for k, parts in rows.items():
        shift = .5 + (k % 2) * long / 2
        for p in slices(bm, parts, u, long, gap, shift):
            j, off = cell(p, u, long, shift)
            if off < gap * .6:
                p[L['joint']] = 1
            else:
                p[L['tint']] = 1 - spread / 2 + spread * rnd(j * .217, k * .131, round(f.normal.x) * .3 + .1)


def blocks(bm, f, L, sheets, fine):
    bricks(bm, f, L, sheets, fine, 1 / 4, 1 / 2, .016, .22)


def strips(step, spread, upright=True):
    def run(bm, f, L, sheets, fine):
        u, v = frame(f)
        if .8 < abs(f.normal.y) < .985:                        # straw lies down the slope
            u = Vector((0, 1, 0)).cross(f.normal).normalized()
        d = u if upright else v
        if reach([x.co for x in f.verts], d)[1] - reach([x.co for x in f.verts], d)[0] < step * 1.5:
            return
        for p in slices(bm, [f], d, step):
            p[L['tint']] = 1 - spread / 2 + spread * rnd(cell(p, d, step)[0] * .173, .4)
    return run


def grid(step):
    """Plain subdivision: gives smooth shading enough points."""
    def run(bm, f, L, sheets, fine):
        if f.calc_area() > .02:
            u, v = frame(f)
            parts = slices(bm, [f], u, step if fine else step * 2)
            slices(bm, parts, v, step if fine else step * 2)
    return run


def weave(bm, f, L, sheets, fine):
    """Bedding and flags: soft checks, gently uneven when lying flat."""
    if f.calc_area() < .02:
        return
    u, v = frame(f)
    parts = slices(bm, slices(bm, [f], u, 1 / 8), v, 1 / 8)
    for p in parts:
        p[L['tint']] = 1.02 if (cell(p, u, 1 / 8)[0] + cell(p, v, 1 / 8)[0]) % 2 else .98
    if f.is_valid and f.normal.y > .8 or parts[0].normal.y > .8:
        merged = bmesh.ops.remove_doubles(bm, verts=list({x for p in parts for x in p.verts}), dist=1e-5) and None
        own = {p for p in parts if p.is_valid}
        for x in {x for p in own for x in p.verts}:
            if not x.is_boundary:
                x.co.y += .016 * rnd(x.co.x * .9, x.co.z * .7) - .006


SURFACE = {'wood': planks, 'bark': strips(1 / 20, .5), 'endgrain': grid(1 / 22), 'brick': bricks, 'masonry': blocks, 'stone': grid(1 / 8), 'plaster': grid(1 / 4),
           'clay': grid(1 / 8), 'metal': grid(1 / 8), 'plate': grid(1 / 8), 'cloth': weave, 'thatch': strips(1 / 40, .30), 'soil': grid(1 / 12), 'leather': grid(1 / 8)}


def sheet_of(f):
    return tuple(round(x, 1) for x in f.normal), round(f.normal.dot(f.verts[0].co), 2), f.material_index


def nails(f, c):
    """Iron nails at both ends of every second plank of a wooden panel."""
    if len(f.verts) != 4 or f.calc_area() < .12 or min(e.calc_length() for e in f.edges) < .22:
        return []
    u, v = frame(f)
    ext = [b - a for a, b in (reach([x.co for x in f.verts], d) for d in (u, v))]
    along, across = (u, v) if ext[0] >= ext[1] * .98 else (v, u)
    if abs(f.normal.dot(along)) > .01 or abs(f.normal.dot(across)) > .01 or min(ext) < .24:
        return []
    (a0, a1), (b0, b1), n, out = reach([x.co for x in f.verts], along), reach([x.co for x in f.verts], across), f.normal, []
    if ext[0] * ext[1] > f.calc_area() * 1.04:                 # only true rectangles: ends of the planks are where they seem
        return []
    base = f.verts[0].co
    for k in range(math.ceil((b0 - .5) * 8 - .5), math.floor((b1 - .5) * 8 - .5) + 1):
        for a in (a0 + .035, a1 - .035):
            q = base + along * (a - base.dot(along)) + across * ((k + .5) / 8 + .5 - base.dot(across)) + n * .002
            r = .0075
            pts = [q + along * r, q + across * r, q - along * r, q - across * r]
            if (pts[1] - pts[0]).cross(pts[2] - pts[0]).dot(n) < 0:
                pts.reverse()
            out.append((pts, np.array((.20, .19, .19))))
    return out


def rivets(f, c):
    """Bright heads along the rim of a metal plate, as (points, colour)."""
    if len(f.verts) != 4 or f.calc_area() < .10 or min(e.calc_length() for e in f.edges) < .22:
        return []
    out, mid, n = [], f.calc_center_median(), f.normal
    u, v = frame(f)
    u = (u - n * u.dot(n)).normalized()
    v = (v - n * v.dot(n)).normalized()
    corners = [x.co + (mid - x.co).normalized() * .075 for x in f.verts]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        count = max(1, round((b - a).length / .17))
        for i in range(count):
            q = a.lerp(b, i / count)
            for r, off, drop, k in ((.0145, .002, -.005, .45), (.0115, .004, 0, 1.45)):
                o = q + n * off + v * drop
                pts = [o + u * r + v * r * .4, o + u * r * .4 + v * r, o - u * r * .4 + v * r, o - u * r + v * r * .4,
                       o - u * r - v * r * .4, o - u * r * .4 - v * r, o + u * r * .4 - v * r, o + u * r - v * r * .4]
                if (pts[1] - pts[0]).cross(pts[2] - pts[0]).dot(n) < 0:
                    pts.reverse()
                out += [([pts[0], pts[1], pts[2], pts[3]], np.clip(c * k, 0, 1)), ([pts[0], pts[3], pts[4], pts[7]], np.clip(c * k, 0, 1)), ([pts[4], pts[5], pts[6], pts[7]], np.clip(c * k, 0, 1))]
    return out


DIRS = []
for _i in range(22):
    _z = 1 - (_i + .5) / 22
    _a = _i * 2.399963
    DIRS.append(Vector((math.sqrt(1 - _z * _z) * math.cos(_a), math.sqrt(1 - _z * _z) * math.sin(_a), _z)))


def occlusion(tree, p, n, reach=.38):
    q = Vector((0, 0, 1)).rotation_difference(n)
    o = p + n * .004
    hit = 0.0
    for d in DIRS:
        r = tree.ray_cast(o, q @ d, reach)
        if r[0] is not None and r[1].dot(q @ d) < 0:          # a back face means the corner is buried in another part
            hit += (1 - r[3] / reach) ** .5 * (.4 + .6 * d.z)
    return 1 - .62 * hit / sum(.4 + .6 * d.z for d in DIRS)


def periodic(p):
    """Soft cloud noise that repeats every block."""
    t = 2 * math.pi
    return (math.sin(t * (p.x + 2 * p.y) + 1.3) * math.cos(t * (2 * p.z - p.x)) + math.sin(t * (3 * p.y + p.z) + .4) * math.cos(t * (2 * p.x + 3 * p.z)) * .7 + math.sin(t * (5 * p.x - 4 * p.z + 3 * p.y)) * .35) / 2


def shade(m, c, p, f, L, ao, height, fire):
    """Colour of one corner: the material decides how light, wear and dirt look on it."""
    joint, narrow, tint = f[L['joint']], f[L['narrow']], f[L['tint']]
    h = rnd(p.x, p.y, p.z) - .5                                # same at shared points, so blotches stay soft
    if m == 'glow':
        return c
    rise = np.sign(round((p - f.calc_center_median()).dot(frame(f)[1]), 4)) if m in ('brick', 'masonry') and not joint else 0
    if m == 'plant':
        mid = f.calc_center_median()
        k = (.62 + .52 * height) * (.90 + .20 * rnd(round(mid.x, 2), round(mid.z, 2)))
        return c * k * np.array((1 + .05 * k, 1.0, 1 - .04 * k))
    if m in ('wood', 'timber', 'bark', 'endgrain'):
        c = c * (.42 if joint else tint * (1 + .05 * h + .045 * periodic(p)))
        if m == 'endgrain':                                    # year rings around the middle of the block
            c = c * (.97 + .13 * math.sin(math.hypot(p.x, p.z) * 46 + 1.2 * h))
    elif m == 'brick':
        c = np.array((.60, .55, .49)) * (1 + .10 * h) if joint else c * tint * (1 + .10 * rise + .10 * h) * np.array((1, 1 + .16 * (1 - tint), 1 + .10 * (1 - tint)))
    elif m == 'masonry':
        c = c * (.55 if joint else tint * (1 + .16 * h + .09 * rise))
    elif m in ('stone', 'soil'):
        c = c * (1 + (.24 if m == 'stone' else .5) * h + .05 * periodic(p))
    elif m == 'clay':
        c = c * (1 + .10 * h + .05 * math.sin(p.y * 50))
    elif m in ('metal', 'plate'):
        u, v = frame(f)
        sheen = max(0.0, math.sin(math.pi * (p.dot(u) * 1.3 + p.dot(v) * 1.1 + .35))) ** 5
        c = c * (.84 + .34 * sheen + .07 * h) + .05 * sheen
    elif m in ('cloth', 'thatch', 'tile'):
        c = c * tint * (1 + .05 * h)
    elif m == 'leather':
        c = c * (1 + .12 * h)
    if fire and m in ('brick', 'clay', 'masonry', 'plate'):    # soot rises to the chimney
        c = c * (1 - .50 * max(0.0, height - .62) / .38)
    if narrow:
        c = c * (1.45 if m in ('metal', 'plate') else 1.06 if m in ('cloth', 'brick') else 1.18) + (.05 if m in ('metal', 'plate') else .015)
    warm = np.array((1.0, .5 + .5 * ao ** .08, .25 + .75 * ao ** .12)) if m not in ('metal', 'plate', 'stone', 'masonry', 'plaster') else 1.0
    return c * ao * warm


def refine(g, name, chamfer=True, light=False):
    cheap = light or bool(CHEAP.search(name))
    bm, lay, L = to_bmesh(g, name)
    plants = [f for f in bm.faces if MATS[f[L['mat']]] == 'plant']
    if len(plants) < len(bm.faces):
        bmesh.ops.join_triangles(bm, faces=[f for f in bm.faces if len(f.verts) == 3 and MATS[f[L['mat']]] != 'plant'], cmp_vcols=True, angle_face_threshold=.02, angle_shape_threshold=math.pi)
        bm.normal_update()
        if chamfer and not plants:
            bevel(bm, lay, .008 if cheap else .011)
    for f in bm.faces:
        f[L['narrow']] = int(MATS[f[L['mat']]] != 'plant' and f.calc_area() < .016 * max(e.calc_length() for e in f.edges) and max(abs(x) for x in f.normal) < .93)
        f.material_index = f[L['mat']]
    heads = []
    if not cheap:
        for f in bm.faces:
            if MATS[f[L['mat']]] == 'plate':
                heads += rivets(f, color(f, lay))
            elif MATS[f[L['mat']]] == 'wood':
                heads += nails(f, None)
    sheets = {}
    for f in bm.faces:
        sheets.setdefault(sheet_of(f), []).extend(v.co.copy() for v in f.verts)
    bmesh.ops.split_edges(bm, edges=bm.edges[:])               # every surface is cut on its own, its neighbours stay simple
    bm.normal_update()
    for f in sorted(bm.faces, key=lambda f: -f.calc_area()):
        m = MATS[f[L['mat']]]
        if f.is_valid and not f[L['narrow']] and m in SURFACE and f.calc_area() > (.10 if light else .006) and not (cheap and m in ('stone', 'plaster', 'metal')):
            SURFACE[m](bm, f, L, sheets, not cheap)
        elif m in ('timber', 'tile'):
            mid = f.calc_center_median()
            f[L['tint']] = .94 + .12 * rnd(mid.x * .83, mid.y * .71, mid.z * .57)
    big = [f for f in bm.faces if len(f.verts) > 4]
    if big:
        bmesh.ops.triangulate(bm, faces=big)
    bm.normal_update()
    tree = BVHTree.FromBMesh(bm)
    y0, y1 = reach([v.co for v in bm.verts], Vector((0, 1, 0)))
    fire = bool(FIRE.search(name))
    pos, col, faces = [], [], []
    for f in bm.faces:
        if f.calc_area() < 1e-9:
            continue
        m, mid, ids = MATS[f[L['mat']]], f.calc_center_median(), []
        for lp in f.loops:
            p = lp.vert.co
            # roof pieces tile edge to edge: one light level per face, as a gradient would draw a seam at every block
            ao = 1.0 if m in ('glow', 'plant') else .7 + .3 * occlusion(tree, mid, f.normal) if 'meshes_roof' in name else occlusion(tree, p.lerp(mid, .06), f.normal)
            c = shade(m, np.array(tuple(lp[lay])[:3]), p, f, L, ao, (p.y - y0) / max(y1 - y0, .05), fire)
            ids.append(len(pos)); pos.append(tuple(p)); col.append(np.clip(c, 0, 1))
        faces.append(ids)
    bm.free()
    return np.array(pos), np.array(col), faces, heads


def write_ply(path, pos, col, faces):
    c = (np.clip(col, 0, 1) * 255 + .5).astype(int)
    with open(path, 'w', newline='\n') as o:
        o.write('ply\nformat ascii 1.0\nelement vertex %d\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nproperty uchar alpha\nelement face %d\nproperty list uchar uint vertex_indices\nend_header\n' % (len(pos), len(faces)))
        o.writelines('%.5f %.5f %.5f %d %d %d 255\n' % (*p, *k) for p, k in zip(pos, c))
        o.writelines('%d %s\n' % (len(f), ' '.join(map(str, f))) for f in faces)


def write_glb(path, g, pos, col, faces):
    j = json.loads(json.dumps(g['json']))
    tri = [t for f in faces for t in ((f[0], f[k], f[k + 1]) for k in range(1, len(f) - 1))]
    n = len(pos)
    assert n < 65535
    parts = [(np.asarray(pos, np.float32), 5126, 'VEC3', n), (np.c_[np.clip(col, 0, 1) * 65535, np.full(n, 65535)].astype(np.uint16), 5123, 'VEC4', n), (np.asarray(tri, np.uint16), 5123, 'SCALAR', len(tri) * 3)]
    buf = b''
    j['bufferViews'], j['accessors'] = [], []
    for i, (a, ct, ty, cnt) in enumerate(parts):
        b = a.tobytes()
        j['bufferViews'].append({'buffer': 0, 'byteLength': len(b), 'byteOffset': len(buf)})
        acc = {'bufferView': i, 'componentType': ct, 'count': cnt, 'type': ty}
        if i == 0:
            acc.update(min=parts[0][0].min(0).tolist(), max=parts[0][0].max(0).tolist())
        j['accessors'].append(acc)
        buf += b + b'\0' * (-len(b) % 4)
    j['meshes'][0]['primitives'] = [{'attributes': {'POSITION': 0, 'COLOR_0': 1}, 'indices': 2}]
    j['buffers'] = [{'byteLength': len(buf)}]
    for k in ('materials', 'textures', 'images', 'samplers'):
        j.pop(k, None)
    js = json.dumps(j, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    open(path, 'wb').write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(buf)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(buf), 0x004E4942) + buf)


def fits(g, pos):
    """Same silhouette, and whatever touched a block boundary still does."""
    lo0, hi0, lo1, hi1 = g['pos'].min(0), g['pos'].max(0), pos.min(0), pos.max(0)
    for v0, v1 in (*zip(lo0, lo1), *zip(hi0, hi1)):
        if abs(v0 - v1) > (.0015 if abs(abs(v0) % 1 - .5) < .0015 else .06):
            return False
    return True


def shaped(g, name):
    linear = name.endswith('glb')                              # GLB colours are linear; all looks are tuned in sRGB
    g = dict(g, col=g['col'] ** (1 / 2.2), raw=g['raw'] ** (1 / 2.2)) if linear else g
    for chamfer in (True, False):
        pos, col, faces, heads = refine(g, name, chamfer)
        if len(pos) > (9000 if 'bed' in name else 14000):                                   # beds and shops stand in crowds; keep them affordable
            pos, col, faces, heads = refine(g, name, chamfer and len(g['pos']) < 1500, True)
        pos = np.clip(pos, g['pos'].min(0), g['pos'].max(0))        # chamfers of concave corners may poke out a little
        if fits(g, pos):
            for pts, c in heads:
                faces.append(list(range(len(pos), len(pos) + len(pts))))
                pos, col = np.r_[pos, [tuple(q) for q in pts]], np.r_[col, [c] * len(pts)]
            return pos, col ** 2.2 if linear else col, faces
    raise ValueError(f'{name}: outline changed')


def main():
    args = sys.argv[sys.argv.index('--') + 1:]
    used = {}
    for line in open(os.environ.get('AMBRY_TYPES', 'types_dump.txt'), encoding='utf-8'):
        path, colors = line.split('|')[:2]
        used.setdefault(path.replace('\\', '/').removeprefix('./gamedata/meshes/'), set()).add(colors)
    out, shard, shards = args[0], int(args[1]), int(args[2])
    only = re.compile(args[3]) if len(args) > 3 else None
    table = {}
    done, skipped, before, after, worst = 0, [], 0, 0, []
    for path in sorted(glob.glob(GAME + '**/*.*', recursive=True))[shard::shards]:
        name = os.path.relpath(path, GAME).replace('\\', '/')
        if not name.endswith(('.ply', '.glb')) or SKIP.search(name) or name not in used or only and not only.search(name):
            continue
        g = meshio.read_ply(path) if name.endswith('ply') else meshio.read_glb(path)
        if g['col'] is None or not g.get('simple', True):          # texture coordinates of PLY files only steer normals, so they may go
            skipped.append(name)
            continue
        g['raw'] = g['col']
        keyed = any(sorted(c) in ([0, 0, 1], [0, 1, 1]) for c in np.unique(g['col'], axis=0).tolist())
        for k, colors in enumerate(sorted(used[name])):
            if k and not keyed:
                break
            v, target = g, name
            if keyed:                                         # the game recolours these by exact match, so each recolouring is baked
                v = dict(g, col=g['col'].copy())
                for rule in filter(None, colors.split(',')):
                    a, b = (np.array([int(x[q:q + 2], 16) for q in (1, 3, 5)]) / 255 for x in rule.split('->'))
                    v['col'][np.abs(g['col'] - a).max(1) < .002] = b
                target = f'{name[:-4]}__{k}{name[-4:]}'
            pos, col, faces = shaped(v, name)
            os.makedirs(os.path.dirname(f'{out}/{target}'), exist_ok=True)
            (write_ply(f'{out}/{target}', pos, col, faces) if name.endswith('ply') else write_glb(f'{out}/{target}', g, pos, col, faces))
            table[f'gamedata/meshes/{name}' + (f'|{colors}' if keyed else '')] = target
            done += 1
            before += len(g['pos'])
            after += len(pos)
            worst.append((len(pos), name))
    json.dump(table, open(f'{out}/table{shard}.json', 'w'), indent=1)
    print('MESHES', done, 'verts', before, '->', after, 'largest', sorted(worst)[-5:], 'skipped', skipped)


main()
