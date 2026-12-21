"""Palette of every block mesh in use: colour and share of area, largest first -> palette.json, palette.txt"""
import os
import collections, json, re, sys

import numpy as np

sys.path.insert(0, 'render')
import meshio

G = os.environ['CS_GAME'] + '/gamedata/meshes/'
SKIP = re.compile(r'(^|/)(outlinedblock|quarterblock|topdowntrigger|fuse|monster\d|skeleton|painting|mill\.|odditypress|arrow|crossbowbolt|slingbullet|glider|jobs/)')
used = {l.split('|')[0].replace('\\', '/').removeprefix('./gamedata/meshes/') for l in open(os.environ.get('AMBRY_TYPES', 'types_dump.txt'), encoding='utf-8')}
out = {}
for n in sorted(used):
    if SKIP.search(n) or not n.endswith(('ply', 'glb')):
        continue
    g = meshio.read_ply(G + n) if n.endswith('ply') else meshio.read_glb(G + n)
    if g['col'] is None:
        print('no colours', n)
        continue
    area = collections.Counter()
    for f in g['faces']:
        p = g['pos'][f]
        area['%02x%02x%02x' % tuple((g['col'][f[0]] * 255).round().astype(int))] += sum(np.linalg.norm(np.cross(p[i] - p[0], p[i + 1] - p[0])) / 2 for i in range(1, len(f) - 1))
    total = sum(area.values()) or 1
    out[n] = [(c, round(100 * a / total)) for c, a in area.most_common()]
json.dump(out, open('palette.json', 'w'))
with open('palette.txt', 'w') as t:
    for n, p in out.items():
        t.write(n + ' ' + ' '.join(f'{c}:{a}' for c, a in p) + '\n')
print(len(out), 'meshes', len({c for p in out.values() for c, _ in p}), 'colours')
print(collections.Counter(n.split('/')[0] if '/' in n else '.' for n in out))
