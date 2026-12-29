// Own version of Custom/TerrainShader2 (G-buffer pass) for the height map + normal map variant; registers are the ones of the shipped shader.
cbuffer G:register(b0){float4 g[132];}
#ifdef VS
cbuffer D:register(b1){float4 o2w[4];}
cbuffer L:register(b2){float4 lutTexel;}
Texture2D lut:register(t0);SamplerState slut:register(s0);
#else
cbuffer D:register(b1){float4 d[34];}
cbuffer L:register(b2){float4 L0;}
Texture2DArray tA:register(t0);Texture2DArray tN:register(t1);Texture2DArray tH:register(t2);Texture2DArray tE:register(t3);
SamplerState sA:register(s0);SamplerState sN:register(s1);SamplerState sH:register(s2);SamplerState sE:register(s3);
Texture2DArray sC:register(t4);Texture2DArray sB:register(t5);Texture2D sM:register(t6);SamplerState zC:register(s4);SamplerState zB:register(s5);
#endif
struct V{float4 pos:SV_Position;float4 ia:TEXCOORD0;float3 p:TEXCOORD1;float4 col:TEXCOORD2;float3 u0:TEXCOORD3;float3 u1:TEXCOORD4;float2 l:TEXCOORD5;float3 w:TEXCOORD6;float4 ib:TEXCOORD7;float4 cb:TEXCOORD8;float4 n:TEXCOORD9;float2 c3:TEXCOORD10;};
#ifdef VS
void look(uint i,out float4 idx,out float4 col){
  float3 u=(float(i*3)+float3(.5,1.5,2.5))*lutTexel.x;float4 a=lut.SampleLevel(slut,u.yy,0),b=lut.SampleLevel(slut,u.zz,0);col=lut.SampleLevel(slut,u.xx,0);
  idx=float4(dot(a.xy,float2(32640,255)),dot(a.zw,float2(32640,255)),dot(b.xy,float2(32640,255)),dot(b.zw,float2(32640,255)));}
V main(float3 v:POSITION,uint m:TEXCOORD0){
  V o;int3 q=int3(v*float3(524288,262144,524288));int3 low=q&int3(2047,1023,2047);bool own=(low.y&1)!=0; // corners of the game lie on whole 1/256: low bits are 0
  if(own)v=float3(q-low)/float3(524288,262144,524288);
  float4 w=o2w[0]*v.x+o2w[1]*v.y+o2w[2]*v.z+o2w[3];o.pos=g[79]*w.x+g[80]*w.y+g[81]*w.z+g[82]*w.w;
  look(own?m>>16&2047:m>>16,o.ia,o.col);o.c3=0;o.p=v+.5;o.u0=float3(15.5-v.z,15.5-v.z,.5+v.x);o.u1=float3(.5+v.z,.5+v.z,15.5-v.x);o.l=float2(m>>8&255,m&255)*(1/255.0);o.w=v+o2w[3].xyz;
  o.ib=o.ia;o.cb=0;o.n=0;if(own){o.l=float2(m>>8&254,m&254)*(1/254.0);if(m>>27&15)o.c3=float2(m>>27&15,(m>>31|(m>>7&2)|(m&1)<<2)/7.0);}   // spare bits: third kind of ground and its share
  if(own){look(uint(low.x&1023),o.ib,o.cb);o.cb.w=(low.y>>1&15)/15.0+(low.x>>10)*2; // the top bit marks rock
    
    int2 f=int2(low.z>>3,(low.z&7)<<5|(low.y>>5&31));float2 e=(f>>1)/63.5-1;float3 n=float3(e.x,1-abs(e.x)-abs(e.y),e.y);if(n.y<0)n.xz=(1-abs(n.zx))*float2(n.x<0?-1:1,n.z<0?-1:1);o.n=float4(normalize(n),1+((f.x&1)*2+(f.y&1))/3.0);} // above 1: how lush the meadow is
  return o;}
#else
struct O{float4 a:SV_Target0;float4 s:SV_Target1;float4 n:SV_Target2;float4 e:SV_Target3;float z:SV_Target4;};
float march(float2 uv,float2 vt,float nv,float fade,float2 gx,float2 gy,float layer,bool rim){
  float dt=.08,s=0,k=1;int n=max(1,(int)round((1-saturate(nv))*8+fade*14+10));nv=max(nv,.001);float st=-(.08/(nv*n));float2 f=frac(uv);
  [loop]while(n>0){float nst=st*k,q=s+st*k;float2 a=vt*q+f,b=saturate(min(a,1-a)*50);float e=min(b.x,b.y);e=rim?e*e*(3-2*e):1;
    float h=e*(tH.SampleGrad(sH,float3(a,layer),gx,gy).x-1)+1;int c=n-1;if(h<1+nv*12.5*q){s=q;n=c;}else{n=min(c,8);k=.5;}st=nst;}
  return fade*s;}
float hash(float2 i,float many){i=i-many*floor(i/many);return frac(sin(dot(i,float2(12.9898,78.233)))*43758.5453);}
float noise(float2 x,float many=16){float2 i=floor(x),f=x-i;f=f*f*(3-2*f);return lerp(lerp(hash(i,many),hash(i+float2(1,0),many),f.x),lerp(hash(i+float2(0,1),many),hash(i+1,many),f.x),f.y);}
float rag(float2 p,float kind,float3 c){float k=kind*3.17+dot(c,float3(5,7,11));return noise(p+k)*.6+noise(p*4+k*1.7)*.4-.5;}   // torn edge of one kind of ground
float3 calm(float3 c){if(c.g>c.r&&c.g>c.b)c.r=min(c.r,c.g*.44);return c;} // yellow kinds of grass turn a little greener on the slopes
// ---- photo surfaces. sM holds the numbers: column = colour layer of the block, rows 0-3; column = surface, rows 4-5; column 255 = world origin and on/off.
struct Scan{float3 c;float h;float s;float o;float m;float3 n;};
float near(float px){float s=saturate((px*px-.0025)*26.666668);return 1-s*s*(3-2*s);}
void plane(int a,float3 N,float3 p,out float3 U,out float3 B,out float2 uv){
  float3 g=N<0?-1:1;B=float3(0,1,0);
  if(a==0){U=float3(0,0,g.x);uv=float2(g.x>0?p.z:16-p.z,p.y);}else if(a==1){U=float3(1,0,0);B=float3(0,0,g.y);uv=float2(p.x,g.y>0?p.z:16-p.z);}else{U=float3(-g.z,0,0);uv=float2(g.z>0?16-p.x:p.x,p.y);}}
float solid(float3 x){float a=floor(x.y),f=x.y-a;f=f*f*(3-2*f);return lerp(noise(x.xz+a*float2(5,11)),noise(x.xz+a*float2(5,11)+float2(5,11)),f);}
float4 raw(float2 uv,float sl,float2 gx,float2 gy,out float3 n){
  n.xy=sB.SampleGrad(zB,float3(uv,sl),gx,gy).xy*2-1;n.z=sqrt(saturate(1-dot(n.xy,n.xy)));return sC.SampleGrad(zC,float3(uv,sl),gx,gy);}
Scan scan(float layer,float4 m,float3 tint,float2 uv,float2 rw,float3 P,float2 gx,float2 gy,float2 vt,float nv,float deep,float3 U,float3 B,const bool ores){
  int l=(int)layer;float4 m1=sM.Load(int3(l,1,0)),m2=sM.Load(int3(l,2,0)),m3=sM.Load(int3(l,3,0));
  float sl=m.y>=0&&tint.r>tint.g*.93?m.y:m.x;float4 a=sM.Load(int3(sl,4,0)),b=sM.Load(int3(sl,5,0));
  float2 cell=frac(uv);uv=uv*a.x+min(m.z,0)*float2(1,1.7);gx*=a.x;gy*=a.x;float foot=sqrt(sqrt(max(dot(gx,gx)*dot(gy,gy),1e-20))),far=m.z>0?.92*smoothstep(.008,.035,foot):.8*smoothstep(.12,.6,foot);  // tiles per pixel: where a tile gets small, its pattern gives way to its average
  float2 oa=0,ob=0;float t=0;
  if(m.z>0){float q=noise(rw/5+3.7)*7,i0=floor(q);oa=sin(float2(3,7)*i0);ob=sin(float2(3,7)*(i0+1));t=q-i0;}                    // the same scan from two places, changing with a slow noise
  if(deep>.02){                                                                       // parallax: walk down the ray to the height of the scan
    float2 o=t>.5?ob:oa,stp=-vt*a.x*a.y*deep/max(nv,.2);float n=8+floor(8*(1-nv)),h0=1,d=0,h=1;float2 at=uv+o;
    [loop]for(float j=0;j<n;j++){h=sC.SampleGrad(zC,float3(at+stp*d,sl),gx,gy).a;if(h>=1-d)break;h0=h;d+=1/n;}
    float over=h-(1-d),under=1-(d-1/n)-h0;d=saturate(d-(d>0?over/max(over+under,1e-4)/n:0));uv+=stp*d;}
  float3 n,n2;float4 c=raw(uv+oa,sl,gx,gy,n);
  if(m.z>0){float w=smoothstep(.25,.75,t);if(w>0){float4 c2=raw(uv+ob,sl,gx,gy,n2);w=saturate(smoothstep(.2,.8,t+(c2.a-c.a)*.35*(1-abs(2*t-1))));c=lerp(c,c2,w);n=lerp(n,n2,w);}}
  Scan s;s.m=.04;s.h=c.a;s.n=lerp(n,float3(0,0,1),far);float3 r=lerp(c.rgb*b.rgb,1,far);float lum=dot(r,float3(.3,.5,.2));s.s=saturate(a.z+a.w*lum+b.w*c.a);
  float brick=m1.w>0?smoothstep(.25,.75,c.a):1;r=lerp(lum,r,m.w)*m1.rgb;r*=tint*lerp(lerp(.9,1.6,saturate(lum-.6)),1,brick);
  if(m.z>0){float g=noise(P.xz/9+P.y*.13)*.6+noise(P.xz/31+5.1)*.4-.5+far*(noise(P.xz/2.3+P.yy*.41)-.5)*.35;r*=1+g*float3(.16,.13,.1);}                              // broad patches, so that hills do not look like wallpaper
  if(ores&&m2.w>0){                                                                         // ore: rough lumps set into the rock; each is only as large as its place in the block allows, because the next block may be another ore
    bool metal=m2.w>=2;float big=max(m2.r,max(m2.g,m2.b));float share=metal?m2.w-2:m2.w,grain=solid(P*m3.w*8.3),best=-1;
    float3 q=P*m3.w+(c.a-.5)*.45+(solid(P*m3.w*2.6)-.5)*.5+(grain-.5)*.2+(lum-1)*.12,b0=floor(q-.5),off=0,who=0;
    for(int e=0;e<8;e++){float3 g=b0+float3(e&1,e>>1&1,e>>2),z=g-64*floor(g/64),k=frac(sin(float3(dot(z,float3(12.99,78.23,37.72)),dot(z,float3(39.35,11.14,83.16)),dot(z,float3(73.16,52.24,9.15))))*43758.545);
      float3 d=q-g-.5-(k-.5)*.7;float2 mid=cell-float2(dot(d,U),dot(d,B))/m3.w,room=min(mid,1-mid);d*=.8+.6*k.yzx;
      float in1=(k.x<share?min(.38+.22*k.z,(min(room.x,room.y)-.02)*m3.w):-1)-length(d);if(in1>best){best=in1;off=d;who=k;}}
    float2 rim=min(cell,1-cell);best-=.7*(1-smoothstep(.01,.07,min(rim.x,rim.y)));
    float w=smoothstep(-.015,.05,best),stain=smoothstep(-.16,.03,best)*(1-w);
    float3 col=lerp(m2.rgb,m3.rgb,smoothstep(.35,.65,solid(P*m3.w*3.1+9)*.7+who.y*.3))*clamp(lum,.45,1.45)*(.62+.5*grain+.25*who.z)*lerp(big<.03?4.5:.55,1,smoothstep(0,big<.03?.09:.14,best));
    r=lerp(r*lerp(1,m2.rgb/max(big,.02)*.8,.5*stain),col*(metal?.85:1),w);s.s=lerp(s.s,metal?.62:.42,w);s.m=lerp(.04,metal?.2:.05,w);
    off/=max(length(off),.01);s.n=normalize(float3(s.n.xy*(1+.4*w)+w*.55*float2(dot(off,U),dot(off,B)),s.n.z));}
  s.c=saturate(r);s.o=lerp(1,.62+.38*saturate(c.a*1.6),.8*(1-far)*saturate(a.y*20));s.n=normalize(s.n);return s;}
O main(V i){
  float3 dx=ddx(i.p*2048),dy=ddy(i.p*2048),N=cross(dy,dx);N*=rsqrt(max(dot(N,N),1e-4));float k=max(g[131].x,1),fp;
  float3 eye=g[21].xyz-i.w;float dist=length(eye);float px=2*dist/max(min(g[23].x*abs(g[63].x),g[23].y*abs(g[64].y)),1);
  float4 alb,emi,hgt;float3 W=N,tint=i.col.rgb,real=i.w+sM.Load(int3(255,0,0)).xyz;float cave=1;bool scans=sM.Load(int3(255,0,0)).w>.5;float4 sa=scans?sM.Load(int3(i.ia.x+.5,0,0)):-1,sb=scans?sM.Load(int3(i.ib.x+.5,0,0)):-1;float stony=0;
  if(i.n.w<.5&&sa.x>=0){                                                           // blocks with a photo scan: the pattern runs on over the neighbours
    float3 t=abs(N);int a=t.y>=max(t.x,t.z)?1:t.x>t.z?0:2;float3 U,B;float2 uv;plane(a,N,i.p,U,B,uv);float3 v=eye/max(dist,.001);
    Scan s=scan(i.ia.x+.5,sa,tint,uv,float2(dot(U,real),dot(B,real)),real,float2(dot(U,dx),dot(B,dx))*(k/2048),float2(dot(U,dy),dot(B,dy))*(k/2048),float2(dot(U,v),dot(B,v)),max(dot(N,v),.1),near(px),U,B,true);
    alb=float4(s.c,1);emi=0;hgt=float4(s.h,s.s,s.m,0);cave=s.o;if(sa.z>.95&&N.y>.7)s.n.xy*=lerp(.5,.7,saturate((dist-20)/80));W=normalize(U*s.n.x+B*s.n.y+N*s.n.z);
  }else if(i.n.w<.5){                                                                    // blocks: exactly what the game does
    float3 u=lerp(i.u0,i.u1,saturate(N)),m=LIMIT<abs(N);float2 uv=float2(dot(m.xzy,float3(u.x,u.z,i.p.x)),dot(m,float3(i.p.y,u.y,i.p.y)));
    float2 gx=ddx(uv),gy=ddy(uv);
    if(max(dot(gx,gx),dot(gy,gy))>0){
      float3 c1=cross(dx,N),c2=cross(N,dy),T=c1*gy.x+c2*gx.x,B=c1*gy.y+c2*gx.y;float r=rsqrt(max(max(dot(T,T),dot(B,B)),0));T*=r;B*=r;
      float a=length(cross(ddx(i.w),ddy(i.w))),t=abs(gx.x*gy.y-gx.y*gy.x);t=(t<=0||a<=0)?0:sqrt(t/a);float s=saturate((t*px*t*px-.0025)*26.666668),fade=t>0?1-s*s*(3-2*s):0;
      if(fade>.001){float3 v=eye/max(dist,.001);float2 vt=float2(dot(T,v),dot(B,v));uv+=vt*march(uv,vt,dot(N,v),fade,gx*k,gy*k,i.ia.z,true);}
      float3 tn=tN.SampleGrad(sN,float3(uv,i.ia.y),gx*k,gy*k).xyz*2-1;tn.x=-tn.x;W=float3(dot(T,tn),dot(B,tn),dot(N,tn));}
    emi=tE.SampleGrad(sE,float3(uv,i.ia.w),gx*k,gy*k);alb=tA.SampleGrad(sA,float3(uv,i.ia.x),gx*k,gy*k);hgt=tH.SampleGrad(sH,float3(uv,i.ia.z),gx*k,gy*k);
#ifdef MASK
    float big=max(abs(N.x),max(abs(N.y),abs(N.z)));if(big>.7072&&big<=.9){alb=float4(1,0,1,1);emi=0;}
#endif
    alb.rgb=lerp(alb.rgb,alb.rgb*tint,emi.y);
  }else{                                                                           // moved ground: textures from three sides, two materials, smooth normal
    float3 n=normalize(i.n.xyz);n=normalize(lerp(n,N,smoothstep(.85,.5,dot(n,N)))); // a wall that stayed upright is painted as a wall
    float3 aw=pow(abs(normalize(lerp(n,N,smoothstep(.985,.9,dot(n,N))*saturate(2-dist/15)))),6);aw/=dot(aw,1);aw=saturate(aw-.03);aw/=dot(aw,1);
    float3 v=eye/max(dist,.001);float s=saturate((px*px-.0025)*26.666668),fade=1-s*s*(3-2*s);
    tint=calm(tint);float nv=max(dot(n,v),.1);float3 flat=v-n*dot(n,v),sg=n<0?-1:1,sum=0;alb=emi=hgt=0;float occ=0;
    float rock=step(1.5,i.cb.w),mix=saturate(i.cb.w-2*rock),edge=4*mix*(1-mix),up=saturate(2-5*abs(N.y));float2 torn=abs(N.y)<.4?float2(i.p.x+i.p.z,i.p.y):i.p.xz; // borders on a wall are torn along the wall, seen from above they would hang down like a curtain
    if(rock)mix+=edge*(noise(i.p.xz*.25,8)*.65+noise(i.p.xz)*.35-.5)*1.2;else mix+=edge*(noise(torn)*.6+noise(torn*4+7.3)*.4-.5)*(i.ia.x<i.ib.x?.9:-.9)*lerp(.45,1,saturate(40/dist)); // far away a calm line, not torn flakes
    float soft=rock?.18:lerp(.07,.45,saturate((dist-25)/100));float3 lush=lerp(float3(.80,.86,.74),float3(1.09,1.12,.96),i.n.w-1);
    float4 pc=scans&&i.c3.x>.5?sM.Load(int3(i.c3.x+.5,6,0)):-1,sc=pc.x>=0?sM.Load(int3(pc.x+.5,0,0)):-1;bool three=sa.x>=0&&(sb.x>=0||i.cb.w<=0)&&rock<.5;
    float3 part=float3(0,three?i.cb.w:0,sc.x>=0?i.c3.y:0);part.x=saturate(1-part.y-part.z);float3 give=4*part*(1-part),score=part+give*1.25*lerp(.45,1,saturate(40/dist))*float3(rag(torn,sa.x,i.col.rgb),rag(torn,sb.x,i.cb.rgb),rag(torn,sc.x,pc.yzw));
    float3 can=score+give*.7;bool3 need=part>0&&can>max(score.x,max(score.y,score.z))-2*soft;
    [unroll]for(int a=0;a<3;a++)if(aw[a]>0){
      float3 U,B=float3(0,1,0),A=0;float2 uv;A[a]=sg[a];
      if(a==0){U=float3(0,0,sg.x);uv=float2(sg.x>0?i.p.z:16-i.p.z,i.p.y);}else if(a==1){U=float3(1,0,0);B=float3(0,0,sg.y);uv=float2(i.p.x,sg.y>0?i.p.z:16-i.p.z);}else{U=float3(-sg.z,0,0);uv=float2(sg.z>0?16-i.p.x:i.p.x,i.p.y);}
      float2 gx=float2(dot(U,dx),dot(B,dx))*(k/2048),gy=float2(dot(U,dy),dot(B,dy))*(k/2048),vt=float2(dot(U,flat),dot(B,flat));
      float4 al,em,hg;float3 tn;float cv=1;float2 rw=float2(dot(U,real),dot(B,real));
      if(sa.x>=0){Scan s=scan(i.ia.x+.5,sa,sa.y>=0?tint*lush:tint,uv,rw,real,gx,gy,vt,nv,fade*step(.3,aw[a]),U,B,true);al=float4(s.c,1);em=0;hg=float4(s.h,s.s,s.m,0);tn=float3(s.n.x*TX,s.n.y*TY,s.n.z);cv=s.o;}else{
      if(fade*aw[a]>.05)uv+=vt*march(uv,vt,nv,fade,gx,gy,i.ia.z,false);
      al=tA.SampleGrad(sA,float3(uv,i.ia.x),gx,gy);em=tE.SampleGrad(sE,float3(uv,i.ia.w),gx,gy);hg=tH.SampleGrad(sH,float3(uv,i.ia.z),gx,gy);tn=tN.SampleGrad(sN,float3(uv,i.ia.y),gx,gy).xyz*2-1;
      al.rgb=lerp(al.rgb,al.rgb*tint*lush,em.y);}
      if(three){if(need.y||need.z){float3 z=score-float3(0,need.y?0:9,need.z?0:9);z.x+=give.x*.7*hg.x;float4 ab=0,ac=0,hb=0,hc=0;float3 tb=0,td=0;float2 o2=1;float ds=fade*step(.3,aw[a]);
        if(need.y){Scan s=scan(i.ib.x+.5,sb,sb.y>=0?calm(i.cb.rgb)*lush:calm(i.cb.rgb),uv,rw,real,gx,gy,vt,nv,ds,U,B,false);ab=float4(s.c,1);hb=float4(s.h,s.s,s.m,0);tb=float3(s.n.x*TX,s.n.y*TY,s.n.z);o2.x=s.o;z.y+=give.y*.7*s.h;}
        if(need.z){Scan s=scan(pc.x+.5,sc,sc.y>=0?calm(pc.yzw)*lush:calm(pc.yzw),uv,rw,real,gx,gy,vt,nv,ds,U,B,false);ac=float4(s.c,1);hc=float4(s.h,s.s,s.m,0);td=float3(s.n.x*TX,s.n.y*TY,s.n.z);o2.y=s.o;z.z+=give.z*.7*s.h;}
        z=saturate((z-max(z.x,max(z.y,z.z)))/(2*soft)+1);z*=z*(3-2*z);z/=dot(z,1);al=al*z.x+ab*z.y+ac*z.z;hg=hg*z.x+hb*z.y+hc*z.z;tn=tn*z.x+tb*z.y+td*z.z;cv=cv*z.x+dot(o2,z.yz);}
      }else if(edge>0||mix>.5){
        float4 a2,e2,h2;float3 t2;float c2=1;
        if(sb.x>=0){Scan s=scan(i.ib.x+.5,sb,sb.y>=0?calm(i.cb.rgb)*lush:calm(i.cb.rgb),uv,rw,real,gx,gy,vt,nv,fade*step(.3,aw[a]),U,B,false);a2=float4(s.c,1);e2=0;h2=float4(s.h,s.s,s.m,0);t2=float3(s.n.x*TX,s.n.y*TY,s.n.z);c2=s.o;}else{
        a2=tA.SampleGrad(sA,float3(uv,i.ib.x),gx,gy);e2=tE.SampleGrad(sE,float3(uv,i.ib.w),gx,gy);h2=tH.SampleGrad(sH,float3(uv,i.ib.z),gx,gy);t2=tN.SampleGrad(sN,float3(uv,i.ib.y),gx,gy).xyz*2-1;
        a2.rgb=lerp(a2.rgb,a2.rgb*calm(i.cb.rgb)*lush,e2.y);}float t=smoothstep(.5-soft,.5+soft,mix+(h2.x-hg.x)*.35*edge),band=rock*saturate(4*t*(1-t));
        a2.rgb*=lerp(1,float3(.38,.34,.28)*(scans?1.4:1),rock);al.rgb=lerp(al.rgb,dot(al.rgb,.34)*float3(1.15,.98,.6),band*.8);stony+=rock*t*aw[a]; // warm grey rock behind a rim of dry earth
        al=lerp(al,a2,t);em=lerp(em,e2,t);hg=lerp(hg,h2,t);tn=lerp(tn,t2,t);cv=lerp(cv,c2,t);}
      occ+=cv*aw[a];alb+=al*aw[a];emi+=em*aw[a];hgt+=hg*aw[a];sum+=aw[a]*(U*tn.x*TX+B*tn.y*TY+n*tn.z);}                  // detail added to the smooth normal
    float dim=dot(alb.rgb,float3(.3,.5,.2));alb.rgb=lerp(alb.rgb,lerp(alb.rgb,dim*float3(1.25,1,.66),.75)*2.2,up*smoothstep(.98,1.12,alb.r/max(alb.g,.001))*smoothstep(.2,.08,dim)); // dry earth in a cut: wet soil in the shade looked like a hole
    stony=max(stony,up*.8);sum.xz*=lerp(.5,.7,saturate((dist-20)/80));W=normalize(sum);cave=occ; // softer light, or every bump of a meadow is half yellow and half blue
  }
  float4 q=W.yzzx*W.xyzz;float3 sh=float3(dot(d[30],q),dot(d[31],q),dot(d[32],q))+d[33].xyz*(W.x*W.x-W.y*W.y);float4 w1=float4(W,1);
  sh+=float3(dot(d[27],w1),dot(d[28],w1),dot(d[29],w1));sh*=rsqrt(max(dot(sh,sh),1e-4))*(L0.y*L0.z*(i.l.x*i.l.x)*.5);
  if(i.n.w>.5)sh=lerp(sh,dot(sh,float3(.30,.36,.34)),max(.8*stony,.88*saturate((alb.g-alb.r)/max(alb.g,.001)*4))); // shaded grass, not sand, rock or snow, stays green instead of turning blue
  O o;o.a=float4(alb.rgb,.031373);o.s=float4(hgt.zzz,i.l.y);o.n=float4(W,hgt.y);o.e=float4(alb.rgb*(sh*(L0.x*(i.l.y*i.l.y-1)+1)*cave+emi.x*emi.x*40),1);o.z=i.pos.z;return o;}
#endif
