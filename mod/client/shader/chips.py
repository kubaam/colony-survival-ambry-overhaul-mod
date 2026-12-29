"""chips.py: writes ambrychips.bundle, the game's shader of the splinters with own code. Runs the first part of ground.py on another shader."""
import os,re
H=os.path.dirname(os.path.abspath(__file__))
t=open(H+'/ground.py',encoding='utf8').read();t=t[:t.index('old,new=')].replace("'Custom/TerrainShader2'","'Custom/CubeBits'").replace("/terrain.hlsl'","/chips.hlsl'")
t=t[:t.index('want=')]+t[t.index('def more('):] if t.index('want=')<t.index('def more(') else t
exec(t)
names=lambda x:{kw[i] for i in x[1]};plain=lambda x:not any('WHITE' in n or 'DEBUG' in n for n in names(x))
V={x[0]:'INSTANCING_ON' in names(x) for x in ps0[0]['sub'][3] if x[3]==15 and plain(x) and x[0]<20};P={x[0] for x in ps0[1]['sub'][3] if plain(x)}
PB={pr for x,pr in zip(ps0[1]['sub'][3],ps0[1]['pbi'][3]) if x[0] in P}
def more(p):
    k=p.index(u(2)+st('UnityPerDraw')+u(1,0,0));return p[:k]+u(5)+b''.join(st(n)+u(0,t,t,d) for n,t,d in(('_AmbryScanColor',0,10),('_AmbryScanNormal',1,10),('_AmbryScanMap',2,4)))+p[k+4:]
assert V=={2:False,3:True,4:False,5:True} and P=={24,25,26,27} and PB=={22},(V,P,PB)
flat,many,ps=fxc('vs','VS'),fxc('vs','VS','INST'),fxc('ps')
build('Ambry/Chips','ambrychips',lambda i,b:(many if V[i] else flat) if i in V else ps if i in P else None)
