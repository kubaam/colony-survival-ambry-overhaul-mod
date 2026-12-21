"""Minimal reader/writer for the game's skinned vertex-colour GLB files."""
import json, struct
import numpy as np
CT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}

def _acc(j, b, i):
    a = j['accessors'][i]; bv = j['bufferViews'][a['bufferView']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0); n = NC[a['type']]
    return np.frombuffer(b, CT[a['componentType']], a['count'] * n, off).reshape(a['count'], n).copy()

def read(path):
    raw = open(path, 'rb').read(); n = struct.unpack('<I', raw[12:16])[0]
    j = json.loads(raw[20:20 + n]); b = raw[28 + n:]
    p = j['meshes'][0]['primitives'][0]; at = p['attributes']
    bones = [j['nodes'][i]['name'] for i in j['skins'][0]['joints']]
    col = _acc(j, b, at['COLOR_0']).astype(float)
    if col.max() > 1.01: col /= 65535.0
    return dict(json=j, bin=b, pos=_acc(j, b, at['POSITION']).astype(float), col=col[:, :3],
                joint=_acc(j, b, at['JOINTS_0']), weight=_acc(j, b, at['WEIGHTS_0']),
                idx=_acc(j, b, p['indices']).reshape(-1, 3).astype(int), bones=bones)
