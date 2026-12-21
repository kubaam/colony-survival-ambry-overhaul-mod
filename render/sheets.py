"""Labelled sheets of meshes with numbered colour groups: sheets.py <mesh folder> <out prefix>; groups -> groups.json"""
import json, math, re, subprocess, sys
from PIL import Image, ImageDraw
src, out = sys.argv[1], sys.argv[2]
pal = json.load(open('palette.json'))
names = [n for n in pal if not re.match(r'(meshes_(roof|window|doordouble|fence)(blue|green|red|white)|(pillar|architrave)(blue|green|red|white))/', n)]
def groups(p, tol=26):
    g = []
    for c, a in p:
        v = [int(c[i:i + 2], 16) for i in (0, 2, 4)]
        for q in g:
            if max(abs(x - y) for x, y in zip(v, q[0])) <= tol: q[1] += a; q[2].append(c); break
        else: g.append([v, a, [c]])
    return g
S = {}                                                     # GLB colours are linear: compare and show them in sRGB
for n, p in pal.items():
    q = p if n.endswith('ply') else [(''.join('%02x' % round(255 * (int(c[i:i + 2], 16) / 255) ** (1 / 2.2)) for i in (0, 2, 4)), a) for c, a in p]
    S[n] = (dict(zip([c for c, _ in q], [c for c, _ in p])), q)
G = {n: groups(q) for n, (_, q) in S.items()}
if len(sys.argv) > 3: names = [n for n in names if re.search(sys.argv[3], n)]
json.dump({n: [q[2] for q in g] for n, g in G.items()}, open('groups.json', 'w'))
import os
file = lambda n: next((q for q in (f'{src}/{n}', f'{src}/{n[:-4]}__0{n[-4:]}') if os.path.exists(q)), None)
names = [n for n in names if file(n)]
C, R = (4, 4) if len(sys.argv) > 3 and sys.argv[3] else (6, 5); B = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
import concurrent.futures as cf
def sheet(k):
    ns = names[k * C * R:(k + 1) * C * R]; f = f'{out}{k}.png'
    r = subprocess.run([B, '-b', '--python', 'render/meshview.py', '--', os.path.join(os.environ.get('AMBRY_WORK', '.'), f), str(C), *[file(n) for n in ns]], capture_output=True, text=True, timeout=300)
    im = Image.open(f).convert('RGB'); d = ImageDraw.Draw(im); s = 1600 / C; rows = (len(ns) + C - 1) // C; y0 = im.height / 2
    for i, n in enumerate(ns):
        x = i % C * s; y = y0 + (i // C - (rows - 1) / 2) * s * math.cos(math.radians(22)) + s * .36
        d.text((x + 4, y), n, fill=(0, 0, 0))
        for j, q in enumerate(G[n][:13]):
            d.rectangle((x + 4 + j * 27, y + 11, x + 29 + j * 27, y + 23), fill=tuple(q[0])); d.text((x + 6 + j * 27, y + 11), str(j), fill=(255, 255, 255) if sum(q[0]) < 380 else (0, 0, 0))
    im.save(f); return len(ns)
with cf.ThreadPoolExecutor(3) as ex: print(len(names), list(ex.map(sheet, range((len(names) + C * R - 1) // (C * R)))))
