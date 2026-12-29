"""Builds ambrywater.bundle: the installed game's Custom/Water3 with water.hlsl as its pixel code and a binding table that also names our own inputs.
Needs CS_GAME and fxc.exe of the Windows SDK (FXC names another one). The wave picture comes from waves.py."""
import os,struct,subprocess,sys
from gameshader import *
H=os.path.dirname(os.path.abspath(__file__))
FXC=os.environ.get('FXC','C:/Program Files (x86)/Windows Kits/10/bin/10.0.19041.0/x64/fxc.exe')
NAME,FILE='Ambry/Water','ambrywater'
u=lambda *v:struct.pack('<%dI'%len(v),*v)
def st(s):b=s.encode();return u(len(b))+b+b'\0'*(-len(b)%4)
def lz4pack(b):
    """Plain LZ4 block: the programs repeat for every setting of the game, so 7 MB become about 0.2 MB."""
    o=bytearray();seen={};i=a=0;n=len(b)
    def put(lits,m,far):
        l=len(lits);o.append(min(l,15)<<4|(min(m-4,15) if m else 0))
        if l>=15:o.extend(b'\xff'*((l-15)//255)+bytes([(l-15)%255]))
        o.extend(lits)
        if m:
            o.extend(struct.pack('<H',far))
            if m-4>=15:o.extend(b'\xff'*((m-19)//255)+bytes([(m-19)%255]))
    while i<n-12:                                                                    # the format wants the last 12 bytes free of matches
        k=b[i:i+4];p=seen.get(k,-1);seen[k]=i
        if p<0 or i-p>65535:i+=1;continue
        m=4
        while i+m+4096<n-5 and b[p+m:p+m+4096]==b[i+m:i+m+4096]:m+=4096
        while i+m<n-5 and b[p+m]==b[i+m]:m+=1
        put(b[a:i],m,i-p)
        for q in range(max(i+1,i+m-60000),min(i+m,n-12),1 if m<64 else 4):seen[b[q:q+4]]=q
        i+=m;a=i
    put(b[a:],0,0);return bytes(o)
def readpar(b):
    p=[8]
    def n():v=struct.unpack_from('<I',b,p[0])[0];p[0]+=4;return v
    def s():k=n();v=b[p[0]:p[0]+k].decode();p[0]+=(k+3)&~3;return v
    G=[]
    for _ in range(struct.unpack_from('<I',b,4)[0]):
        nm=s();size=n();v=[(s(),)+tuple(n() for _ in range(6)) for _ in range(n())];assert n()==0;G.append((nm,size,v))
    B=[]
    for _ in range(n()):nm=s();t=n();B.append((nm,t)+tuple(n() for _ in range(3 if t==0 else 2)))
    assert p[0]==len(b);return G,B
def writepar(magic,G,B):
    o=magic+u(len(G))
    for nm,size,v in G:o+=st(nm)+u(size,len(v))+b''.join(st(x[0])+u(*x[1:]) for x in v)+u(0)
    return o+u(len(B))+b''.join(st(x[0])+u(*x[1:]) for x in B)
V=lambda name,cols,reg,comp=0:(name,0,1,cols,0,0,reg*16+comp*4)
OWN=[V('_AmbryWater',4,100),V('_AmbryLook',4,101),V('_AmbryLevel',4,102),V('TOD_SunCloudColor',3,104),V('TOD_MoonCloudColor',3,105),V('TOD_CloudOpacity',1,106),V('TOD_CloudColoring',1,106,1),V('TOD_CloudScattering',1,106,2),V('TOD_CloudBrightness',1,106,3),
 V('TOD_CloudOffset',3,107),V('TOD_CloudWind',3,108),V('TOD_CloudSize',3,109),V('TOD_CloudCoverage',1,110),V('TOD_CloudSharpness',1,110,1),V('TOD_CloudDensity',1,110,2),V('TOD_CloudAttenuation',1,110,3),V('TOD_CloudSaturation',1,111)]
NONE=0xffffffff
def table(ref,under,shadow):
    """ref: the richest table of the game's own shader (haze, cascades, soft shadows, under water)."""
    G,B=ref;b=dict((x[0],x[1:]) for x in B);g=dict((x[0],x) for x in G)
    par=[x for x in g['$Globals'][2] if x[0].startswith('TOD_') or under and x[0] in('_NearWaterVoxelMask','_NearWaterVoxelBase','_CameraOriginUnderwater')]
    keep=[g[''],('$Globals',g['$Globals'][1],par+OWN),g['UnityPerDraw'],g['PipPerFrame']]
    tex=lambda n,t,s=NONE:(n,0,t,s,4)
    out=[tex('_WaterCamDepth',0),tex('_WaterCamNormals',1),tex('_WaterCamLighting',2),tex('_WaterCamEmissive',3),tex('_CameraDepthTexture',5),tex('_AmbryScene',6),tex('_AmbryWaves',7,3),tex('_AmbryClouds',8,4),tex('_AmbryShore',9),tex('_GBuffer0',10),('PipPerFrame',1,2,0),('UnityPerDraw',1,1,0),('',4,2,86)]   # 86: trilinear, clamp
    if shadow:keep.append(g['LightShadows']);out+=[tex('_MainLightShadowmapTexture',4),('LightShadows',1,3,0),('',4,1,341)]                         # 341: the same with depth compare
    return keep,out
def fxc(under,shadow):
    out=H+'/_water%d%d.dxbc'%(under,shadow);r=subprocess.run([FXC,'/nologo','/T','ps_4_0','/E','main','/O3','/WX','/Qstrip_reflect','/Qstrip_debug','/Fo',out]+(['/D','UNDER=1'] if under else [])+['/D','SHADOW=%d'%shadow,H+'/water.hlsl'],timeout=300,capture_output=True,text=True)
    if r.returncode:sys.exit(r.stdout+r.stderr)
    return open(out,'rb').read()
def source():
    for f,pid,d,o,n in every():
        r=shader(d,o,n)
        if r['name']=='Custom/Water3':return r,d[o:o+n]
def kind(names):
    names=set(names);return int('_PIP_UNDERWATER' in names),0 if 'PIP_NO_SUN_SHADOW' in names else 2 if '_MAIN_LIGHT_SHADOWS_CASCADE' in names else 1
def build():
    r,src=source();kw=r['kw'];ps=r['sub'][0]['pass'][0]['prog'][1];ch=chunks(r,0);es=entries(ch);get=lambda i:ch[es[i][2]][es[i][0]:es[i][0]+es[i][1]]
    prog={};pars={}
    for row,pb in zip(ps['sub'],ps['pbi']):
        for e,q in zip(row,pb):
            if e[3]!=17:continue
            k=kind(kw[x] for x in e[1]);assert prog.setdefault(e[0],k)==k and pars.setdefault(q,k)==k,'one table serves two kinds'
    full=max((q for q in pars if pars[q]==(1,2)),key=lambda q:es[q][1]);ref=readpar(get(full));magic=get(full)[:4]
    assert writepar(magic,*ref)==get(full)                                           # our writer gives back the game's own bytes
    code={k:fxc(*k) for k in sorted(set(prog.values()))};tabs={k:writepar(magic,*table(ref,*k)) for k in code}
    body=b'';tab=[None]*len(es);base=4+12*len(es)
    for i in sorted(range(len(es)),key=lambda i:(prog.get(i,(-1,-1)),i)):               # equal programs side by side, within reach of the packer
        p=get(i)
        if i in pars:p=tabs[pars[i]]
        elif i in prog:
            x=p.find(b'DXBC');L=struct.unpack_from('<I',p,x+24)[0];new=code[prog[i]];assert struct.unpack_from('<I',p,x-42)[0]==38+L
            rest=p[x+L+(-(x+L)%4):];p=p[:x-42]+u(38+len(new))+p[x-38:x]+new;p+=b'\0'*(-len(p)%4)+rest
        tab[i]=(base+len(body),len(p),0);body+=p
    raw=u(len(es))+b''.join(u(*t) for t in tab)+body;comp=lz4pack(raw)
    old=st('Custom/Water3');k=src.rindex(old);e=k+len(old);j=src.index(u(2,4,18),e)
    obj=src[:k]+st(NAME)+src[e:j]+u(1,4)+u(1,1,0)+u(1,1,len(comp))+u(1,1,len(raw))+u(len(comp))+comp+b'\0'*(-len(comp)%4)+u(1,r['stage'][0])+u(0)+u(0)+u(1)+src[-24:]
    ab=st('')+u(1)+struct.pack('<iq',0,2)+u(1)+st(NAME.lower()+'.shader')+u(0,1)+struct.pack('<iq',0,2)+u(0,0)+struct.pack('<iq',0,0)+u(1)+st(FILE)+u(0)+u(0)+u(0)+u(7)+u(0)
    m=b'6000.3.17f1\0'+struct.pack('<IB',19,0)+u(2);dat=b'';objs=[(142,'97da5f4688e45a57c8b42d4f42497297',ab),(48,'57f0dd2d4ef24437b4655529a673a936',obj)]
    for cid,h,_ in objs:m+=struct.pack('<iBh',cid,0,-1)+bytes.fromhex(h)
    m+=u(2)
    for k,(cid,h,b) in enumerate(objs):m+=b'\0'*(-(len(m)+48)%4);dat+=b'\0'*(-len(dat)%16);m+=struct.pack('<qQII',k+1,len(dat),len(b),k);dat+=b
    m+=u(0,0,0)+b'\0';off=(48+len(m)+15)&~15;tot=off+len(dat)
    s=struct.pack('>IIII',0,0,22,0)+b'\0'*4+struct.pack('>IQQQ',len(m),tot,off,0)+m+b'\0'*(off-48-len(m))+dat
    info=b'\0'*16+struct.pack('>I',1)+struct.pack('>IIH',len(s),len(s),0)+struct.pack('>I',1)+struct.pack('>QQI',0,len(s),4)+('CAB-'+FILE.ljust(32,'0')).encode()+b'\0'
    h=b'UnityFS\0'+struct.pack('>I',8)+b'5.x.x\x006000.3.17f1\0';hl=(len(h)+20+15)&~15;ds=(hl+len(info)+15)&~15
    out=(h+struct.pack('>QIII',ds+len(s),len(info),len(info),0x240)).ljust(hl,b'\0')+info;out=out.ljust(ds,b'\0')+s
    open(H+'/%s.bundle'%FILE,'wb').write(out);print(FILE,len(out),'programs',len(prog),'tables',len(pars),{k:len(v) for k,v in code.items()})
if __name__=='__main__':build()
