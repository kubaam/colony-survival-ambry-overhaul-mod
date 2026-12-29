// Leaves and bark of the add-on's trees: G-buffer pass (VS, PS) and shadow pass (VS+SHADOW, PS+SHADOW). Built into ambrytrees.bundle by mktree.py.
cbuffer G:register(b0){float4 sunDir;float4 sunCol;float4 wind;float4 eye;float4 g[128];}   // the first four are set by Trees.cs, g[i] is register i+4 of the game's globals
#ifdef VS
cbuffer D:register(b1){float4 o2w[4];}
#else
cbuffer D:register(b1){float4 d[34];}
cbuffer L:register(b2){float4 L0;}
#ifdef SHADOW
Texture2DArray tA:register(t0);SamplerState sA:register(s0);
#else
Texture2DArray tA:register(t0);Texture2DArray tN:register(t1);SamplerState sA:register(s0);SamplerState sN:register(s1);
#endif
#endif
struct V{float4 pos:SV_Position;float3 uv:TEXCOORD0;float4 tint:TEXCOORD1;float4 n:TEXCOORD2;float4 l:TEXCOORD3;float3 w:TEXCOORD4;};
#ifdef VS
// Vertex: pivot; offset from the pivot 3x10 bits + solid flag; normal, sun, air; u, v, layer, range; colour, sway
V main(float3 p:POSITION,uint4 m:TEXCOORD0){
  V o;float3 off=(float3(m.x&1023,m.x>>10&1023,m.x>>20&1023)-512)/128;bool solid=(m.x>>31)!=0;if(solid)off=0;
  float3 at=o2w[0].xyz*p.x+o2w[1].xyz*p.y+o2w[2].xyz*p.z+o2w[3].xyz;off=o2w[0].xyz*off.x+o2w[1].xyz*off.y+o2w[2].xyz*off.z;float dist=length(eye.xyz-at);float range=(m.z>>24)*.75,sway=(m.w>>24)/255.0;
  float k=1;
  if(!solid){k=range>190?1+(range>191?.45:.30)*smoothstep(14,58,dist)+(range>191?.70:.35)*smoothstep(80,125,dist)+(range>191?.70:.60)*smoothstep(235,290,dist):saturate((range-dist)/max(range*.35,1));} // small clumps shrink away with distance while the large ones grow: nothing pops
  float t=wind.w;float3 ph=float3(at.x*.35+t*1.7,at.z*.35+t*1.3,(at.x+at.z)*.9+t*5.1);
  float gust=.55+.45*sin(t*.37+(at.x+at.z)*.04);
  float3 move=float3(wind.x*(.6+.4*sin(ph.x))+.25*sin(ph.z)*wind.z,.10*sin(ph.z+1.7)*wind.z,wind.y*(.6+.4*sin(ph.y))+.25*cos(ph.z)*wind.z)*gust*sway;
  if(!solid)move+=off.yzx*sin(ph.z*1.7+off.x*3)*.035*wind.z*gust;
  float4 w=float4(at+off*k+move,1);
  o.w=w.xyz;o.pos=g[75]*w.x+g[76]*w.y+g[77]*w.z+g[78]*w.w;
#ifdef FLAT
  o.pos=float4(off.xy*.4,.5,1);
#endif
#ifdef SHADOW
  if(round(g[126].z)==1)o.pos.z=min(o.pos.z,o.pos.w);
#endif
  float2 e=float2(m.y&255,m.y>>8&255)/127.5-1;float3 n=float3(e.x,1-abs(e.x)-abs(e.y),e.y);if(n.y<0)n.xz=(1-abs(n.zx))*float2(n.x<0?-1:1,n.z<0?-1:1);
  n=o2w[0].xyz*n.x+o2w[1].xyz*n.y+o2w[2].xyz*n.z;o.n=float4(normalize(n),solid?1:0);o.l=float4((m.y>>16&255)/255.0,(m.y>>24)/255.0,(m.x>>30&1),dist);
  o.uv=float3(solid?float2((m.x&32767)/1024.0,(m.x>>15&32767)/512.0):float2(m.z&255,m.z>>8&255)/255.0,m.z>>16&255);o.tint=float4(m.w&255,m.w>>8&255,m.w>>16&255,255)/255;o.tint.rgb*=o.tint.rgb;return o;}
#else
#ifdef SHADOW
void main(V i){
#ifndef NOCUT
  clip(eye.w-i.w.y);
#endif
  if(i.n.w<.5)clip(tA.Sample(sA,i.uv).a-.42);}
#else
struct O{float4 a:SV_Target0;float4 s:SV_Target1;float4 n:SV_Target2;float4 e:SV_Target3;float z:SV_Target4;};
O main(V i,bool front:SV_IsFrontFace){
  
#ifndef NOCUT
  clip(eye.w-i.w.y);
#endif
  if(i.l.z>.5)i.uv.xy=(abs(i.n.x)>abs(i.n.z)?i.w.zy:i.w.xy)*.5;           // boughs of giant trees have no bark coordinates of their own
  float k=max(g[127].x,1);float2 gx=ddx(i.uv.xy),gy=ddy(i.uv.xy);float4 c=tA.SampleGrad(sA,i.uv,gx*k,gy*k);
  bool leaf=i.n.w<.5;
  float3 tn=tN.SampleGrad(sN,i.uv,gx*k,gy*k).xyz*2-1;float3 dx=ddx(i.w),dy=ddy(i.w),N=cross(dy,dx);N*=rsqrt(max(dot(N,N),1e-12));
  float3 view=eye.xyz-i.w;view*=rsqrt(max(dot(view,view),1e-6));if(dot(N,view)<0)N=-N;
  float3 c1=cross(dx,N),c2=cross(N,dy),T=c1*gy.x+c2*gx.x,B=c1*gy.y+c2*gx.y;float r=rsqrt(max(max(dot(T,T),dot(B,B)),1e-20));T*=r;B*=r;
  if(leaf){float v=i.uv.y*2-1,s=dot(B,dx)*gx.y+dot(B,dy)*gy.y;N=normalize(N+B*((front?-.45:.45)*sign(v)*sign(s)*(1-abs(v))));}   // a bent card turns evenly over its fold instead of breaking there
  float sg=dot(cross(T,B),N)<0?1:1;float3 fine=T*tn.x*sg+B*tn.y*sg+N*tn.z,S=normalize(i.n.xyz),W=leaf?normalize(S+fine*.5):normalize(S+T*tn.x*.8+B*tn.y*.8);
  if(leaf){float close=saturate((24-i.l.w)/18);clip(c.a*smoothstep(lerp(.16,.26,close),lerp(.48,.58,close),lerp(abs(dot(N,view)),abs(dot(fine,view)),lerp(.45,.06,close)))*saturate((i.l.w-.55)*2.2)-.5);}   // a cluster seen from its edge would be a streak: it goes leaf by leaf, a bent card would else be cut off along its fold
  float3 alb=c.rgb*i.tint.rgb;float sun=i.l.x,air=i.l.y;
  float3 A=leaf?normalize(W+float3(0,1.1,0)):normalize(W+float3(0,.5,0));   // light comes into a crown from above and from all sides: no leaf looks only at the dark ground
  float4 q=A.yzzx*A.xyzz;float3 sh=float3(dot(d[30],q),dot(d[31],q),dot(d[32],q))+d[33].xyz*(A.x*A.x-A.y*A.y);float4 w1=float4(A,1);
  sh+=float3(dot(d[27],w1),dot(d[28],w1),dot(d[29],w1));float3 amb=max(sh,0);sh*=rsqrt(max(dot(sh,sh),1e-4))*(L0.y*L0.z*(sun*sun)*(leaf?1.15:1.45));   // the game's own factor is .5; bark and leaves in the shade of a crown would be black with it
  sh=lerp(sh,dot(sh,float3(.3,.55,.15))*(leaf?float3(.92,1.06,.80):float3(1.06,1,.92)),.7);   // under trees the light is green-white, not the blue of the sky
  // the light passes normalise the normal, the screen-space occlusion does not: a short one all but switches it off, or it paints the gaps between leaves black
  O o;o.a=float4(alb,.031373);o.s=float4(leaf?.045:.03,leaf?.045:.03,leaf?.045:.03,air);o.n=float4(W*.12,leaf?.16:.08);
  float3 e=alb*sh*(L0.x*(air*air-1)+1);
  if(leaf){ // light through the leaves: the side turned away from the sun glows yellow-green where the crown is thin
    float back=saturate(-dot(fine,sunDir.xyz)*.8+.2)*saturate(.35-dot(S,sunDir.xyz)*.65)*saturate(1.2*air-.15),glare=pow(saturate(-dot(view,sunDir.xyz)),6);
    e+=alb*float3(1.15,1.2,.62)*sunCol.rgb*(back*(.55+1.6*glare))*sun*sun;}
  o.e=float4(e,1);o.z=i.pos.z;return o;}
#endif
#endif
