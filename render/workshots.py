"""Side view of work poses next to the real bench: workshots.py out job:phase:look:times ..."""
import os,sys,subprocess; sys.path.insert(0,'render'); import pose,meshio,numpy as np
R=os.path.dirname(os.path.abspath(__file__)); out,*spec=sys.argv[1:]; files=[]
BENCH=dict(wheatfarmer='crop_wheat3.ply',berryfarmer='crop_berrybush.ply',cabbagefarmer='crop_cabbage2.ply',cottonfarmer='crop_cotton2.ply',coppersmith='bronzeanvil.ply',cook='stove.ply',tailor='tailorshop.ply',alchemist='potterystation.ply',scribe='scribedesk.ply',jobblockcrafter='jobblockcrafter.ply',tinkerer='engineerbench.ply',potter='potterystation.ply')
for k,a in enumerate(spec):
    j,ph,look,ts=a.split(':'); ts=ts.split(',')
    for i,t in enumerate(ts):
        m=f'{j}_{look}'; g,p=pose.pose(f'{R}/t/{m}.glb',f'{R}/an/{look[0]}_{j}_{ph}.glb','idle',float(t)); col=g['col']; idx=g['idx']
        if j in BENCH:
            q=meshio.read_ply(f'render/mesh/{BENCH[j]}'); tri=np.array([[f[0],f[n],f[n+1]] for f in q['faces'] for n in range(1,len(f)-1)])
            idx=np.r_[idx,tri+len(p)]; p=np.r_[p,q['pos']+(.75 if 'crop' in BENCH[j] else 1.0,-.424,0)]; col=np.r_[col,q['col']**2.2]
        f=f'{R}/p/w{k}_{i}.npz'; np.savez(f,pos=p,col=col,idx=idx); files.append(f)
c=len(ts)
open(R+'/workview.py','w').write(open(R+'/view.py').read().replace("g=glb.read(n)","g=dict(np.load(n))").replace('*1.1,0,-(i//cols)*2.2','*2.1-.5,0,-(i//cols)*2.1').replace('cols*1.1,rows*2.2','cols*2.1,rows*2.1').replace('(cols-1)*.55','(cols-1)*1.05').replace('(rows-1)*1.1','(rows-1)*1.05'))
r=subprocess.run(['C:/Program Files/Blender Foundation/Blender 5.3/blender.exe','-b','--python',R+'/workview.py','--',out,str(c),'62',*files],capture_output=True,text=True); print([l[-60:] for l in (r.stdout+r.stderr).splitlines() if 'Error' in l or 'Saved' in l])
