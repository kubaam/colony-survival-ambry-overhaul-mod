"""Reads the shaders of the installed game (Unity 6000.3, Direct3D 11) and seals changed ones. Nothing of the game is stored in this repository."""
import functools,math,os,struct
def lz4(s,n):
    o=bytearray();i=0;L=len(s)
    while i<L:
        t=s[i];i+=1
        l=t>>4
        if l==15:
            while True:
                b=s[i];i+=1;l+=b
                if b!=255:break
        o+=s[i:i+l];i+=l
        if i>=L:break
        off=s[i]|s[i+1]<<8;i+=2
        m=t&15
        if m==15:
            while True:
                b=s[i];i+=1;m+=b
                if b!=255:break
        m+=4;p=len(o)-off
        if off>=m:o+=o[p:p+m]
        else:
            c=bytes(o[p:]);o+=(c*(m//off+1))[:m]
    assert len(o)==n,(len(o),n)
    return bytes(o)
@functools.lru_cache(None)
def gamefiles():
    """The files inside the client's data.unity3d, by name."""
    d=open(os.path.join(os.environ['CS_GAME'],'colonyclient_Data/data.unity3d'),'rb').read()
    size,cb,ub,fl=struct.unpack('>QIII',d[30:50])
    p=(50+15)&~15
    info=lz4(d[p:p+cb],ub) if fl&0x3f in(2,3) else d[p:p+cb]
    p+=cb
    if fl&0x200:p=(p+15)&~15
    q=16;n=struct.unpack('>I',info[q:q+4])[0];q+=4
    out=bytearray();kinds={}
    for _ in range(n):
        u,c,f=struct.unpack('>IIH',info[q:q+10]);q+=10
        b=d[p:p+c];p+=c;kinds[f&63]=kinds.get(f&63,0)+1
        if f&63 in(2,3):b=lz4(b,u)
        elif f&63==1:
            import lzma;props=b[:5];dec=lzma.LZMADecompressor(lzma.FORMAT_RAW,filters=[{'id':lzma.FILTER_LZMA1,'dict_size':struct.unpack('<I',props[1:5])[0],'lc':props[0]%9,'lp':props[0]//9%5,'pb':props[0]//45}]);b=dec.decompress(b[5:],u)
        out+=b
    m=struct.unpack('>I',info[q:q+4])[0];q+=4
    files={}
    for _ in range(m):
        off,sz,f=struct.unpack('>QQI',info[q:q+20]);q+=20
        e=info.index(b'\0',q);nm=info[q:e].decode();q=e+1
        files[nm.replace('/','_')]=bytes(out[off:off+sz])
    return files
def load(name):
    d=gamefiles()[name]
    ver=struct.unpack('>I',d[8:12])[0]
    end=d[16]
    msz,fsz,doff=struct.unpack('>IQQ',d[20:40]);p=48
    e=d.index(b'\0',p);uv=d[p:e].decode();p=e+1
    plat,tt=struct.unpack('<IB',d[p:p+5]);p+=5
    n=struct.unpack('<I',d[p:p+4])[0];p+=4;types=[]
    for _ in range(n):
        cid,strip,si=struct.unpack('<iBh',d[p:p+7]);p+=7
        if cid==114:p+=16
        h=d[p:p+16].hex();p+=16
        if tt:
            nn,ss=struct.unpack('<II',d[p:p+8]);p+=8+nn*32+ss
            dn=struct.unpack('<I',d[p:p+4])[0];p+=4+4*dn
        types.append((cid,h))
    n=struct.unpack('<I',d[p:p+4])[0];p+=4;objs=[]
    for _ in range(n):
        p=(p+3)&~3
        pid,off,sz,ti=struct.unpack('<qQII',d[p:p+24]);p+=24
        objs.append((pid,types[ti][0],doff+off,sz,types[ti][1]))
    return d,ver,uv,plat,tt,objs
class C:
    def __init__(s,d,o,n):s.d=d;s.o=o;s.p=o;s.e=o+n
    def al(s):s.p=s.o+((s.p-s.o+3)&~3)
    def f(s,c,n):
        v=struct.unpack_from('<'+c,s.d,s.p)[0];s.p+=n;return v
    def i(s):return s.f('i',4)
    def u(s):return s.f('I',4)
    def b(s):return s.f('B',1)
    def n(s,mx=5000000):
        v=s.u()
        if v>mx or s.p+v>s.e:raise ValueError('count %x at %x'%(v,s.p-s.o-4))
        return v
    def s(s):
        n=s.n();v=s.d[s.p:s.p+n].decode('utf8');s.p+=n;s.al();return v
    def v(s,f):return [f() for _ in range(s.n())]
    def raw(s,k):
        n=s.n();v=s.d[s.p:s.p+n*k];s.p+=n*k;s.al();return v
    def u16s(s):
        r=s.raw(2);return struct.unpack('<%dH'%(len(r)//2),r)
def fv(c):
    a=c.f('f',4);n=c.s();return n or a
def tags(c):return dict((c.s(),c.s()) for _ in range(c.n()))
def state(c):
    r={'name':c.s()};bl=[[fv(c) for _ in range(7)] for _ in range(8)];r['blend']=bl[0]
    r['sep']=c.b();c.al()
    for k in 'zClip zTest zWrite cull conservative offF offU a2m'.split():r[k]=fv(c)
    r['stencil']=[[fv(c) for _ in range(4)] for _ in range(3)]
    r['sm']=[fv(c) for _ in range(3)]
    for _ in range(3):fv(c)
    for _ in range(4):fv(c)
    c.s();r['fogMode']=c.i();c.i();r['tags']=tags(c);r['lod']=c.i();r['light']=c.b();c.al();return r
def vecp(c):
    r=(c.i(),c.i(),c.i(),c.b(),c.b());c.al();return r
def texp(c):
    r=(c.i(),c.i(),c.i(),c.b(),c.b());c.al();return r
def cb(c):
    n=c.i();m=c.v(lambda:vecp(c));v=c.v(lambda:vecp(c))
    st=c.v(lambda:(c.i(),c.v(lambda:vecp(c)),c.v(lambda:vecp(c)),c.i(),c.i(),c.i()))
    sz=c.i();part=c.b();c.al();return (n,m,v,st,sz,part)
def params(c):
    r={'vec':c.v(lambda:vecp(c)),'mat':c.v(lambda:vecp(c)),'tex':c.v(lambda:texp(c)),'buf':c.v(lambda:(c.i(),c.i(),c.i()))}
    r['cb']=c.v(lambda:cb(c));r['cbb']=c.v(lambda:(c.i(),c.i(),c.i()));r['uav']=c.v(lambda:(c.i(),c.i(),c.i()));r['smp']=c.v(lambda:(c.u(),c.i()));return r
def psub(c):
    r=[c.u(),c.u16s(),c.f('q',8),c.b()];c.al();return r
def prog(c):
    assert c.n()==0,'subprograms %x'%(c.p-c.o)
    return {'sub':c.v(lambda:c.v(lambda:psub(c))),'pbi':c.v(lambda:c.v(c.u)),'common':params(c),'mask':c.u16s()}
def pas(c):
    r={}
    r['names']=dict((c.s(),c.i()) for _ in range(c.n()));r['type']=c.i();r['state']=state(c);r['pmask']=c.u()
    r['prog']=[prog(c) for _ in range(6)]
    r['inst']=c.b();r['proc']=c.b();c.al()
    r['use']=c.s();r['name']=c.s();r['texname']=c.s();r['tags']=tags(c);return r
def prop(c):
    r=[c.s(),c.s(),c.v(c.s),c.i(),c.u(),[c.f('f',4) for _ in range(4)],c.s(),c.i()];return r
def sub(c):return {'pass':c.v(lambda:pas(c)),'tags':tags(c),'lod':c.i()}
def shader(d,o,n):
    c=C(d,o,n);r={'mname':c.s()};r['c']=c
    r['props']=c.v(lambda:prop(c));r['sub']=c.v(lambda:sub(c))
    r['kw']=c.v(c.s);r['kwf']=c.raw(1)
    r['name']=c.s();r['ed']=c.s();r['fb']=c.s();r['deps']=c.v(lambda:(c.s(),c.s()));r['edrp']=c.v(lambda:(c.s(),c.s()));r['nomsg']=c.b();c.al()
    r['plats']=c.v(c.u);r['off']=c.v(lambda:c.v(c.u));r['cl']=c.v(lambda:c.v(c.u));r['dl']=c.v(lambda:c.v(c.u))
    r['blob']=c.raw(1);r['stage']=c.v(c.u);r['pdep']=c.v(lambda:(c.i(),c.f('q',8)));r['nmt']=c.v(lambda:(c.s(),c.i(),c.f('q',8)));r['baked']=c.b();c.al()
    r['left']=c.e-c.p;return r
FILES=['globalgamemanagers.assets','Resources_unity_builtin_extra','sharedassets0.assets','resources.assets','sharedassets5.assets','sharedassets9.assets']
def every():
    for f in FILES:
        d,_,_,_,_,o=load(f)
        for pid,cid,off,sz,_ in o:
            if cid==48:yield f,pid,d,off,sz
def chunks(r,k):
    out=[]
    for o,c,u in zip(r['off'][k],r['cl'][k],r['dl'][k]):
        b=r['blob'][o:o+c];out.append(b if c==u and False else lz4(b,u))
    return out
def entries(ch):
    n=struct.unpack_from('<I',ch[0])[0]
    return [struct.unpack_from('<3I',ch[0],4+12*i) for i in range(n)]
# DXBC checksum: MD5 rounds with Microsoft's own padding
K=[int(abs(math.sin(i+1))*2**32)&0xffffffff for i in range(64)];R=[7,12,17,22]*4+[5,9,14,20]*4+[4,11,16,23]*4+[6,10,15,21]*4
def rnd(s,blk):
    X=struct.unpack('<16I',blk);a,b,c,d=s
    for i in range(64):
        if i<16:f=b&c|~b&d;g=i
        elif i<32:f=d&b|~d&c;g=(5*i+1)%16
        elif i<48:f=b^c^d;g=(3*i+5)%16
        else:f=c^(b|~d&0xffffffff);g=7*i%16
        t=(a+(f&0xffffffff)+K[i]+X[g])&0xffffffff;a,d,c=d,c,b;b=(b+(t<<R[i]|t>>(32-R[i])))&0xffffffff
    return [(x+y)&0xffffffff for x,y in zip(s,(a,b,c,d))]
def dxsum(b):
    m=b[20:];n=len(m);s=[0x67452301,0xefcdab89,0x98badcfe,0x10325476];k=n//64*64
    for o in range(0,k,64):s=rnd(s,m[o:o+64])
    r=m[k:];A=struct.pack('<I',n*8&0xffffffff);Z=struct.pack('<I',(n*2|1)&0xffffffff)
    if len(r)>=56:s=rnd(s,(r+b'\x80').ljust(64,b'\0'));s=rnd(s,A+b'\0'*56+Z)
    else:s=rnd(s,A+(r+b'\x80').ljust(56,b'\0')+Z)
    return struct.pack('<4I',*s)
def seal(b):return b[:4]+dxsum(b)+b[20:]
