"""Builds ambryground.bundle: the installed game's terrain shader with terrain.hlsl in place of its deferred pass. Needs CS_GAME and fxc.exe of the Windows SDK (FXC names another one)."""
import os,struct,subprocess
from gameshader import *
H=os.path.dirname(os.path.abspath(__file__))
FXC=os.environ.get('FXC','C:/Program Files (x86)/Windows Kits/10/bin/10.0.19041.0/x64/fxc.exe')
for f,pid,d,o,n in every():
    r=shader(d,o,n)
    if r['name']=='Custom/TerrainShader2':src=d[o:o+n];break
kw=r['kw'];ps0=r['sub'][0]['pass'][0]['prog']
u=lambda *v:struct.pack('<%dI'%len(v),*v)
def st(s):b=s.encode();return u(len(b))+b+b'\0'*(-len(b)%4)
def lit(b):
    L=len(b);h=bytes([min(L,15)<<4])
    if L>=15:q=L-15;h+=b'\xff'*(q//255)+bytes([q%255])
    return h+b
def fxc(stage,*defs):
    out=H+'/_%s.dxbc'%stage;subprocess.run([FXC,'/nologo','/T',stage+'_4_0','/E','main','/O3','/Qstrip_reflect','/Qstrip_debug','/Fo',out,*sum((['/D',x] for x in defs),[]),H+'/terrain.hlsl'],check=True,timeout=800,stdout=subprocess.DEVNULL);return open(out,'rb').read()
want=lambda t:'PIP_HEIGHTMAP' in t and 'PIP_NORMALMAP' in t and not any('WHITE' in x or 'DEBUG' in x for x in t)
V={x[0] for x in ps0[0]['sub'][3] if x[3]==15 and want([kw[i] for i in x[1]])};P={x[0] for x in ps0[1]['sub'][3] if x[3]==17 and want([kw[i] for i in x[1]])}
PB={pr for x,pr in zip(ps0[1]['sub'][3],ps0[1]['pbi'][3]) if x[0] in P}
def more(p):                                                                      # names the three textures of the photo surfaces for the pixel shader
    k=p.index(u(6)+st('_MainTex'));e=p.index(st('PipPerFrame'),k)
    return p[:k]+u(9)+p[k+4:e]+b''.join(st(n)+u(0,t,t,d) for n,t,d in(('_AmbryScanColor',4,10),('_AmbryScanNormal',5,10),('_AmbryScanMap',6,4)))+p[e:]
def build(name,file,change,mode=''):
    ch=chunks(r,0);es=entries(ch);body=b'';tab=[];base=4+12*len(es)
    for i,(a,l,c) in enumerate(es):
        p=ch[c][a:a+l];x=p.find(b'DXBC')
        if i in PB:assert x<0;p=more(p)
        if x>0:
            L=struct.unpack_from('<I',p,x+24)[0];new=change(i,p[x:x+L])
            if new is not None:
                assert struct.unpack_from('<I',p,x-42)[0]==38+L,(i,L)
                rest=p[x+L+(-(x+L)%4):];p=p[:x-42]+u(38+len(new))+p[x-38:x]+new;p=p[:x-37]+bytes([7,3,7])+p[x-34:] if i in P and p[x-37:x-34]==bytes([4,3,4]) else p
                p+=b'\0'*(-len(p)%4)+rest
        tab.append((base+len(body),len(p),0));body+=p
    raw=u(len(es))+b''.join(u(*t) for t in tab)+body;comp=lit(raw)
    old=st('Custom/TerrainShader2');k=src.rindex(old);e=k+len(old);j=src.index(u(2,4,18),e)

    tail=u(1,4)+u(1,1,0)+u(1,1,len(comp))+u(1,1,len(raw))+u(len(comp))+comp+b'\0'*(-len(comp)%4)+u(1,r['stage'][0])+u(0)+u(0)+u(1)+src[-24:]
    if mode=='all':tail=src[j:]
    if mode=='orig':c0=r['blob'][:r['cl'][0][0]];tail=u(1,4)+u(1,1,0)+u(1,1,len(c0))+u(1,1,r['dl'][0][0])+u(len(c0))+c0+b'\0'*(-len(c0)%4)+u(1,r['stage'][0])+u(0)+u(0)+u(1)+src[-24:]
    obj=src[:k]+st(name)+src[e:j]+tail
    q=shader(obj,0,len(obj));assert q['name']==name and q['left']==24,q['left'];assert len(entries(chunks(q,0)))==len(es)
    ab=st('')+u(1)+struct.pack('<iq',0,2)+u(1)+st(name.lower()+'.shader')+u(0,1)+struct.pack('<iq',0,2)+u(0,0)+struct.pack('<iq',0,0)+u(1)+st(file)+u(0)+u(0)+u(0)+u(7)+u(0)
    m=b'6000.3.17f1\0'+struct.pack('<IB',19,0)+u(2);dat=b'';objs=[(142,'97da5f4688e45a57c8b42d4f42497297',ab),(48,'57f0dd2d4ef24437b4655529a673a936',obj)]
    for cid,h,_ in objs:m+=struct.pack('<iBh',cid,0,-1)+bytes.fromhex(h)
    m+=u(2)
    for k,(cid,h,b) in enumerate(objs):m+=b'\0'*(-(len(m)+48)%4);dat+=b'\0'*(-len(dat)%16);m+=struct.pack('<qQII',k+1,len(dat),len(b),k);dat+=b
    m+=u(0,0,0)+b'\0';off=(48+len(m)+15)&~15;tot=off+len(dat)
    s=struct.pack('>IIII',0,0,22,0)+b'\0'*4+struct.pack('>IQQQ',len(m),tot,off,0)+m+b'\0'*(off-48-len(m))+dat
    info=b'\0'*16+struct.pack('>I',1)+struct.pack('>IIH',len(s),len(s),0)+struct.pack('>I',1)+struct.pack('>QQI',0,len(s),4)+('CAB-'+file.ljust(32,'0')).encode()+b'\0'
    h=b'UnityFS\0'+struct.pack('>I',8)+b'5.x.x\x006000.3.17f1\0';hl=(len(h)+20+15)&~15;ds=(hl+len(info)+15)&~15
    out=(h+struct.pack('>QIII',ds+len(s),len(info),len(info),0x240)).ljust(hl,b'\0')+info;out=out.ljust(ds,b'\0')+s
    open(H+'/%s.bundle'%file,'wb').write(out);print(file,len(out))
old,new=struct.pack('<f',.9)*3,struct.pack('<f',.7072)*3;hits=[]
def const(i,b):
    if old not in b:return None
    assert b.count(old)==1;hits.append(i);return seal(b.replace(old,new))
def own(limit,*more):
    v=fxc('vs','VS');p=fxc('ps','LIMIT='+limit,'TX=-1','TY=1',*more)
    return lambda i,b:v if i in V else p if i in P else const(i,b) if limit!='.9' else None
build('Ambry/TerrainOwn','ambryground',own('.9'))

