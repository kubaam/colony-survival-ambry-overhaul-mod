// Splinters of broken stone with the scan of the rock on them; everything else is the game's Custom/CubeBits.
#ifdef VS
cbuffer G:register(b0){float4 g[83];}
#ifdef INST
cbuffer C:register(b1){uint base;}
cbuffer D:register(b2){float4 o2w[8];}
cbuffer P:register(b3){float4 prop[4];}
#else
cbuffer D:register(b1){float4 o2w[4];}
cbuffer P:register(b2){float4 prop[2];}
#endif
#else
cbuffer D:register(b0){float4 d[34];}
cbuffer L:register(b1){float4 L0;}
Texture2DArray sC:register(t0);Texture2DArray sB:register(t1);Texture2D sM:register(t2);SamplerState zC:register(s0);SamplerState zB:register(s1);
#endif
struct V{float4 pos:SV_Position;float4 col:COLOR;float3 n:TEXCOORD0;float2 l:TEXCOORD1;float3 p:TEXCOORD2;float3 w:TEXCOORD3;float3 m:TEXCOORD4;};
#ifdef VS
V main(float3 v:POSITION,float3 n:NORMAL
#ifdef INST
  ,uint id:SV_InstanceID){uint k=id+base;
#define M(i) o2w[k*4+i]
#define A(i) prop[k*2+i]
#else
  ){
#define M(i) o2w[i]
#define A(i) prop[i]
#endif
  V o;float4 w=M(0)*v.x+M(1)*v.y+M(2)*v.z+M(3);o.pos=g[79]*w.x+g[80]*w.y+g[81]*w.z+g[82]*w.w;o.col=A(1);
  o.n=normalize(M(0).xyz*n.x+M(1).xyz*n.y+M(2).xyz*n.z);float s=A(0).x,low=fmod(s,256);o.l=float2((s-low)/65280,low/255);
  o.p=v*float3(length(M(0).xyz),length(M(1).xyz),length(M(2).xyz));o.w=w.xyz;o.m=n;return o;}
#else
struct O{float4 a:SV_Target0;float4 s:SV_Target1;float4 n:SV_Target2;float4 e:SV_Target3;float z:SV_Target4;};
O main(V i){
  float3 W=normalize(i.n),c=i.col.rgb;float ao=i.l.y,sm=.2;
  if(sM.Load(int3(255,0,0)).w>.5){
    int k=(int)sM.Load(int3(255,1,0)).x;float4 b=sM.Load(int3(k,5,0));float3 f=cross(ddy(i.p),ddx(i.p)),t=abs(f);
    float2 uv=(t.y>max(t.x,t.z)?i.p.xz:t.x>t.z?i.p.zy:i.p.xy)*1.1+sign(f.xy+f.z)*.37;
    float4 r=sC.Sample(zC,float3(uv,k));float2 q=(sB.Sample(zB,float3(uv,k)).xy*2-1)*1.2;
    float3 dx=ddx(i.w),dy=ddy(i.w),x=cross(dy,W),y=cross(W,dx);float2 ux=ddx(uv),uy=ddy(uv);
    float3 T=x*ux.x+y*uy.x,B=x*ux.y+y*uy.y;float s=rsqrt(max(max(dot(T,T),dot(B,B)),1e-20));W=normalize(W+(T*q.x+B*q.y)*s);
    float3 h=r.rgb*b.rgb;float lum=dot(h,float3(.3,.5,.2));c*=min(lerp(lum,h,.35),2.5);sm=.12;}
  float4 q=W.yzzx*W.xyzz,w1=float4(W,1);float3 sh=float3(dot(d[30],q),dot(d[31],q),dot(d[32],q))+d[33].xyz*(W.x*W.x-W.y*W.y)+float3(dot(d[27],w1),dot(d[28],w1),dot(d[29],w1));
  sh*=rsqrt(max(dot(sh,sh),1e-4))*(L0.y*L0.z*(i.l.x*i.l.x)*.5);
  O o;o.a=float4(c,.031373);o.s=float4(.03,.03,.03,ao);o.n=float4(W,sm);o.e=float4(c*(sh*(L0.x*(ao*ao-1)+1)+i.col.w*10),1);o.z=i.pos.z;return o;}
#endif
