"""Reads the game's block meshes (ascii PLY and GLB) and writes them back in the same format."""
import json, struct
import numpy as np
CT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}; NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}

def read_ply(path):
    L = open(path, encoding='latin1').read().split('\n'); e = L.index('end_header') if 'end_header' in L else [l.strip() for l in L].index('end_header')
    H = [l.strip() for l in L[:e]]; props = [l.split()[-1] for l in H if l.startswith('property') and 'list' not in l]
    nv = int(next(l for l in H if l.startswith('element vertex')).split()[-1]); nf = int(next(l for l in H if l.startswith('element face')).split()[-1])
    V = np.array([l.split()[:len(props)] for l in L[e + 1:e + 1 + nv]], float); F = [list(map(int, l.split()[1:])) for l in L[e + 1 + nv:e + 1 + nv + nf]]
    ix = {p: i for i, p in enumerate(props)}
    return dict(pos=V[:, [ix['x'], ix['y'], ix['z']]], col=V[:, [ix['red'], ix['green'], ix['blue']]] / 255 if 'red' in ix else None, uv='s' in ix, faces=F, alpha=V[:, ix['alpha']] if 'alpha' in ix else None)

def read_glb(path):
    raw = open(path, 'rb').read(); n = struct.unpack('<I', raw[12:16])[0]; j = json.loads(raw[20:20 + n]); b = raw[28 + n:]
    def acc(i):
        a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]; k = NC[a['type']]
        return np.frombuffer(b, CT[a['componentType']], a['count'] * k, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, k).copy()
    prims = j['meshes'][0]['primitives']
    if len(j['meshes']) == 1 and len(prims) > 1 and all(set(q['attributes']) == {'POSITION', 'COLOR_0'} for q in prims):   # plain parts: join them
        one = []
        for q in prims:
            j['meshes'][0]['primitives'] = [q]; one.append(_single(j, acc))
        j['meshes'][0]['primitives'] = prims[:1]; off = np.cumsum([0] + [len(o['pos']) for o in one])
        return dict(pos=np.concatenate([o['pos'] for o in one]), col=np.concatenate([o['col'] for o in one]), faces=[[i + int(k) for i in f] for o, k in zip(one, off) for f in o['faces']], json=j, simple=True)
    return _single(j, acc)

def _single(j, acc):
    p = j['meshes'][0]['primitives'][0]; at = p['attributes']; c = acc(at['COLOR_0']).astype(float); c = c / 65535 if j['accessors'][at['COLOR_0']]['componentType'] == 5123 else c
    simple = len(j['meshes']) == 1 and len(j['meshes'][0]['primitives']) == 1 and 'JOINTS_0' not in at and 'TEXCOORD_0' not in at
    return dict(pos=acc(at['POSITION']).astype(float), col=c[:, :3], faces=acc(p['indices']).reshape(-1, 3).astype(int).tolist(), json=j, simple=simple)
