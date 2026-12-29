"""Writes ambrytrees.bundle, the shader Ambry/Tree in the shell of the game's own terrain shader (two passes: G-buffer and shadow, both sides drawn)."""
import os,struct,subprocess
from gameshader import *
H=os.path.dirname(os.path.abspath(__file__))
FXC=os.environ.get('FXC','C:/Program Files (x86)/Windows Kits/10/bin/10.0.19041.0/x64/fxc.exe')
for f,pid,d,o,n in every():
    r=shader(d,o,n)
    if r['name']=='Custom/TerrainShader2':src=bytearray(d[o:o+n]);break
u=lambda *v:struct.pack('<%dI'%len(v),*v)
def st(s):b=s.encode();return u(len(b))+b+b'\0'*(-len(b)%4)
def lit(b):
    L=len(b);h=bytes([min(L,15)<<4])
    if L>=15:q=L-15;h+=b'\xff'*(q//255)+bytes([q%255])
    return h+b
def fxc(stage,*defs):
    out=H+'/_t%s%s.dxbc'%(stage,len(defs));subprocess.run([FXC,'/nologo','/T',stage+'_4_0','/E','main','/O3','/Qstrip_reflect','/Qstrip_debug','/Fo',out,*sum((['/D',x] for x in defs),[]),H+'/tree.hlsl'],check=True,timeout=800,stdout=subprocess.DEVNULL);return open(out,'rb').read()
# names the engine fills in: (name, rows, columns, matrix, offset)
MINE=[('_AmbrySunDir',1,4,0,0),('_AmbrySunCol',1,4,0,16),('_AmbryWind',1,4,0,32),('_AmbryEye',1,4,0,48)]
def params(size,own,draw,frame,tex,block=0):                                      # block: the pass declares UnityPerMaterial for its vertex program, without it the engine drops the pass
    var=lambda q:b''.join(st(a)+u(0,b,c,m,0,o) for a,b,c,m,o in q)
    p=u(202012090,3+bool(frame)+block,0,0,0,0)+st('$Globals')+u(size,len(own))+var(own)+u(0)+st('UnityPerDraw')+u(752,len(draw))+var(draw)+u(0)
    if frame:p+=st('PipPerFrame')+u(16,3)+var([('PIP_AMBIENT_OCCLUSION_STRENGTH',1,1,0,0),('PIP_BAKED_SUN_STRENGTH',1,1,0,4),('PIP_SUN_LEVEL',1,1,0,8)])+u(0)
    if block:p+=st('UnityPerMaterial')+u(16,0,0)
    p+=u(len(tex)+2+block)                                                                    # the pass itself binds the globals of its pixel program
    for i,t in enumerate(tex):p+=st(t)+u(0,i,i,10)
    p+=(st('PipPerFrame')+u(1,2,0) if frame else st('$Globals')+u(1,0,0))+st('UnityPerDraw')+u(1,1,0)+(st('UnityPerMaterial')+u(1,2,0) if block else b'')
    return p
VP=('unity_MatrixVP',4,4,1,1264);SH=[('unity_SH'+a,1,4,0,432+16*i) for i,a in enumerate(('Ar','Ag','Ab','Br','Bg','Bb','C'))]
def program(kind,code,tex,cbs):
    head=u(202012090,kind,40,0,0,3,0,38+len(code))+bytes([2,tex,cbs,tex])+b'\0'*34
    p=head+code;p+=b'\0'*(-len(p)%4)
    return p+(u(0x11,2,0,0,4,5) if kind==15 else b'\0'*8)
ch=chunks(r,0);es=entries(ch)
def original(i):a,l,c=es[i];return ch[c][a:a+l]
x=original(1);y=x.find(b'DXBC');assert y==70 and x[28:32]==u(y*0+38+len(x[y:y+struct.unpack_from('<I',x,y+24)[0]])),x[:70].hex()
tail=x[y+struct.unpack_from('<I',x,y+24)[0]:];print('tail of a vertex program',tail.hex(),len(x))
def prog(kind,code,tex,cbs):
    q=program(kind,code,tex,cbs);base=u(202012090,kind,40,0,0,3,0,38+len(code))+bytes([2,tex,cbs,tex])+b'\0'*34;assert len(base)==70
    p=base+code;p+=b'\0'*(-len(p)%4)
    return p+(u(0x11,2,0,0,4,5) if kind==15 else u(0,0))
vs=prog(15,fxc('vs','VS'),0,3);ps=prog(17,fxc('ps'),2,3);sv=prog(15,fxc('vs','VS','SHADOW'),0,2);sp=prog(17,fxc('ps','SHADOW'),1,2)
pv=params(2112,MINE+[VP],[],0,[],1);pp=params(2112,MINE+[('_PipRenderScaleMipCompensation',1,1,0,2096)][:0],SH,1,['_MainTex','_BumpMap'])
psv=params(2096,MINE+[('_ShadowBias',1,4,0,2080),VP],[],0,[]);psp=params(2096,MINE,[],0,['_MainTex'])
part=r['sub'][0]['pass'];new={0:pv,93:psv,95:psp,94:sv,96:sp}
for q in part[0]['prog'][0]['sub'][3]:
    if q[3]==15:new[q[0]]=vs
for q in part[0]['prog'][1]['sub'][3]:
    if q[3]==17:new[q[0]]=ps
for i in part[0]['prog'][1]['pbi'][3]:new[i]=pp
assert sorted(new)==list(range(len(es))),(len(new),len(es))
where={};body=b'';tab=[];base=4+12*len(es)
for i in range(len(es)):
    p=new[i]
    if p not in where:where[p]=base+len(body);body+=p
    tab.append((where[p],len(p),0))
raw=u(len(es))+b''.join(u(*t) for t in tab)+body;comp=lit(raw)
for off in (1780,7840):assert struct.unpack_from('<f',src,off)[0]==2;struct.pack_into('<f',src,off,0)     # culling off
src=bytes(src);name='Ambry/Tree';file='ambrytrees';old=st('Custom/TerrainShader2');k=src.rindex(old);e=k+len(old);j=src.index(u(2,4,18),e)
end=u(1,4)+u(1,1,0)+u(1,1,len(comp))+u(1,1,len(raw))+u(len(comp))+comp+b'\0'*(-len(comp)%4)+u(1,r['stage'][0])+u(0)+u(0)+u(1)+src[-24:]
obj=src[:k]+st(name)+src[e:j]+end;q=shader(obj,0,len(obj));assert q['name']==name and q['left']==24
ab=st('')+u(1)+struct.pack('<iq',0,2)+u(1)+st(name.lower()+'.shader')+u(0,1)+struct.pack('<iq',0,2)+u(0,0)+struct.pack('<iq',0,0)+u(1)+st(file)+u(0)+u(0)+u(0)+u(7)+u(0)
m=b'6000.3.17f1\0'+struct.pack('<IB',19,0)+u(2);dat=b'';objs=[(142,'97da5f4688e45a57c8b42d4f42497297',ab),(48,'57f0dd2d4ef24437b4655529a673a936',obj)]
for cid,h,_ in objs:m+=struct.pack('<iBh',cid,0,-1)+bytes.fromhex(h)
m+=u(2)
for i,(cid,h,b) in enumerate(objs):m+=b'\0'*(-(len(m)+48)%4);dat+=b'\0'*(-len(dat)%16);m+=struct.pack('<qQII',i+1,len(dat),len(b),i);dat+=b
m+=u(0,0,0)+b'\0';off=(48+len(m)+15)&~15;tot=off+len(dat)
s=struct.pack('>IIII',0,0,22,0)+b'\0'*4+struct.pack('>IQQQ',len(m),tot,off,0)+m+b'\0'*(off-48-len(m))+dat
info=b'\0'*16+struct.pack('>I',1)+struct.pack('>IIH',len(s),len(s),0)+struct.pack('>I',1)+struct.pack('>QQI',0,len(s),4)+('CAB-'+file.ljust(32,'0')).encode()+b'\0'
h=b'UnityFS\0'+struct.pack('>I',8)+b'5.x.x\x006000.3.17f1\0';hl=(len(h)+20+15)&~15;ds=(hl+len(info)+15)&~15
out=(h+struct.pack('>QIII',ds+len(s),len(info),len(info),0x240)).ljust(hl,b'\0')+info;out=out.ljust(ds,b'\0')+s
open(H+'/ambrytrees.bundle','wb').write(out);print('ambrytrees.bundle',len(out))
