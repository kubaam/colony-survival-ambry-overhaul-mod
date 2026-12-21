"""Bakes one animation frame into a static GLB exactly like the game does: pose.py mesh anim clip seconds out"""
import os
import json
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import anim
import glb


def rot(q):
    x, y, z, w = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def globals_(nodes, local):
    res = {}

    def go(i, R, T):
        n = nodes[i]
        r, t = local(n)
        G, P = R @ r, R @ t + T
        res[n['name']] = (G, P)
        for c in n.get('children', []):
            go(c, G, P)
    go(next(i for i, n in enumerate(nodes) if n['name'] == 'Hips'), np.eye(3), np.zeros(3))
    return res


def pose(mesh, animation, clip, seconds):
    g = glb.read(mesh)
    bind = globals_(g['json']['nodes'], lambda n: (rot(np.array(n.get('rotation', (0, 0, 0, 1)), float)), np.array(n.get('translation', (0, 0, 0)), float)))
    j, b = anim.load(animation)
    c = anim.clip(j, b, clip)
    n = max(len(v) for v in c.values())
    f = int(round(seconds * anim.FPS)) % max(1, n - 1)
    at = lambda a: a[f if len(a) == n else 0].astype(float)                  # still bones store only their two ends
    cur = globals_(j['nodes'], lambda k: (rot(at(c[k['name'], 'rotation'])), at(c[k['name'], 'translation'])))
    p = g['pos'].copy()
    for i, name in enumerate(g['bones']):
        m = g['joint'][:, 0] == i
        p[m] = (p[m] - bind[name][1]) @ cur[name][0].T + cur[name][1]
    return g, p


def bake(mesh, animation, clip, seconds, out):
    g, p = pose(mesh, animation, clip, seconds)
    raw = bytearray(open(mesh, 'rb').read())
    n = struct.unpack('<I', raw[12:16])[0]
    j = json.loads(raw[20:20 + n])
    a = j['accessors'][j['meshes'][0]['primitives'][0]['attributes']['POSITION']]
    v = j['bufferViews'][a['bufferView']]
    o = 28 + n + v.get('byteOffset', 0) + a.get('byteOffset', 0)
    d = p.astype(np.float32).tobytes()
    raw[o:o + len(d)] = d
    open(out, 'wb').write(raw)


if __name__ == '__main__':
    bake(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5])
