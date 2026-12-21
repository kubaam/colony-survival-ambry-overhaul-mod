"""strip.py out.png cols angle spec... where spec is mesh:anim:clip:t1,t2,..."""
import os
import subprocess
import sys

R = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, R)
import pose

out, cols, ang = sys.argv[1:4]
files = []
tag = os.path.basename(out)[:-4]
os.makedirs(f'{R}/p', exist_ok=True)
for k, spec in enumerate(sys.argv[4:]):
    mesh, an, clip, ts = spec.split(':')
    for i, t in enumerate(ts.split(',')):
        f = f'{R}/p/{tag}_{k}_{i}.glb'
        pose.bake(f'{R}/t/{mesh}.glb', f'{R}/an/{an}.glb', clip, float(t), f)
        files.append(f)
r = subprocess.run(['C:/Program Files/Blender Foundation/Blender 5.3/blender.exe', '-b', '--python', R + '/view.py', '--', out, cols, ang, *files], capture_output=True, text=True, timeout=200)
print(out if os.path.exists(out) and r.returncode == 0 else r.stdout[-800:] + r.stderr[-800:])
