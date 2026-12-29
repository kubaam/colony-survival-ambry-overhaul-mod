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
#endif
struct V{float4 pos:SV_Position;float4 ia:TEXCOORD0;float3 p:TEXCOORD1;float4 col:TEXCOORD2;float3 u0:TEXCOORD3;float3 u1:TEXCOORD4;float2 l:TEXCOORD5;float3 w:TEXCOORD6;float4 ib:TEXCOORD7;float4 cb:TEXCOORD8;float4 n:TEXCOORD9;};
#ifdef VS
void look(uint i,out float4 idx,out float4 col){
  float3 u=(float(i*3)+float3(.5,1.5,2.5))*lutTexel.x;float4 a=lut.SampleLevel(slut,u.yy,0),b=lut.SampleLevel(slut,u.zz,0);col=lut.SampleLevel(slut,u.xx,0);
  idx=float4(dot(a.xy,float2(32640,255)),dot(a.zw,float2(32640,255)),dot(b.xy,float2(32640,255)),dot(b.zw,float2(32640,255)));}
V main(float3 v:POSITION,uint m:TEXCOORD0){
  V o;int3 q=int3(v*float3(524288,262144,524288));int3 low=q&int3(2047,1023,2047);bool own=(low.y&1)!=0; // corners of the game lie on whole 1/256: low bits are 0
  if(own)v=float3(q-low)/float3(524288,262144,524288);
  float4 w=o2w[0]*v.x+o2w[1]*v.y+o2w[2]*v.z+o2w[3];o.pos=g[79]*w.x+g[80]*w.y+g[81]*w.z+g[82]*w.w;
  look(m>>16,o.ia,o.col);o.p=v+.5;o.u0=float3(15.5-v.z,15.5-v.z,.5+v.x);o.u1=float3(.5+v.z,.5+v.z,15.5-v.x);o.l=float2(m>>8&255,m&255)*(1/255.0);o.w=v+o2w[3].xyz;
  o.ib=o.ia;o.cb=0;o.n=0;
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
float3 calm(float3 c){if(c.g>c.r&&c.g>c.b)c.r=min(c.r,c.g*.44);return c;} // yellow kinds of grass turn a little greener on the slopes
O main(V i){
  float3 dx=ddx(i.p*2048),dy=ddy(i.p*2048),N=cross(dy,dx);N*=rsqrt(max(dot(N,N),1e-4));float k=max(g[131].x,1),fp;
  float3 eye=g[21].xyz-i.w;float dist=length(eye);float px=2*dist/max(min(g[23].x*abs(g[63].x),g[23].y*abs(g[64].y)),1);
  float4 alb,emi,hgt;float3 W=N,tint=i.col.rgb;float stony=0;
  if(i.n.w<.5){                                                                    // blocks: exactly what the game does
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
    tint=calm(tint);float nv=max(dot(n,v),.1);float3 flat=v-n*dot(n,v),sg=n<0?-1:1,sum=0;alb=emi=hgt=0;
    float rock=step(1.5,i.cb.w),mix=saturate(i.cb.w-2*rock),edge=4*mix*(1-mix);
    if(rock)mix+=edge*(noise(i.p.xz*.25,8)*.65+noise(i.p.xz)*.35-.5)*1.2;else mix+=edge*(noise(i.p.xz*1.0)*.6+noise(i.p.xz*4+7.3)*.4-.5)*(i.ia.x<i.ib.x?.9:-.9)*lerp(.45,1,saturate(40/dist)); // far away a calm line, not torn flakes
    float soft=rock?.18:lerp(.07,.45,saturate((dist-25)/100));float3 lush=lerp(float3(.80,.86,.74),float3(1.09,1.12,.96),i.n.w-1);
    [unroll]for(int a=0;a<3;a++)if(aw[a]>0){
      float3 U,B=float3(0,1,0),A=0;float2 uv;A[a]=sg[a];
      if(a==0){U=float3(0,0,sg.x);uv=float2(sg.x>0?i.p.z:16-i.p.z,i.p.y);}else if(a==1){U=float3(1,0,0);B=float3(0,0,sg.y);uv=float2(i.p.x,sg.y>0?i.p.z:16-i.p.z);}else{U=float3(-sg.z,0,0);uv=float2(sg.z>0?16-i.p.x:i.p.x,i.p.y);}
      float2 gx=float2(dot(U,dx),dot(B,dx))*(k/2048),gy=float2(dot(U,dy),dot(B,dy))*(k/2048),vt=float2(dot(U,flat),dot(B,flat));
      if(fade*aw[a]>.05)uv+=vt*march(uv,vt,nv,fade,gx,gy,i.ia.z,false);
      float4 al=tA.SampleGrad(sA,float3(uv,i.ia.x),gx,gy),em=tE.SampleGrad(sE,float3(uv,i.ia.w),gx,gy),hg=tH.SampleGrad(sH,float3(uv,i.ia.z),gx,gy);float3 tn=tN.SampleGrad(sN,float3(uv,i.ia.y),gx,gy).xyz*2-1;
      al.rgb=lerp(al.rgb,al.rgb*tint*lush,em.y);
      if(edge>0||mix>.5){
        float4 a2=tA.SampleGrad(sA,float3(uv,i.ib.x),gx,gy),e2=tE.SampleGrad(sE,float3(uv,i.ib.w),gx,gy),h2=tH.SampleGrad(sH,float3(uv,i.ib.z),gx,gy);float3 t2=tN.SampleGrad(sN,float3(uv,i.ib.y),gx,gy).xyz*2-1;
        a2.rgb=lerp(a2.rgb,a2.rgb*calm(i.cb.rgb)*lush,e2.y);float t=smoothstep(.5-soft,.5+soft,mix+(h2.x-hg.x)*.35*edge),band=rock*saturate(4*t*(1-t));
        a2.rgb*=lerp(1,float3(.38,.34,.28),rock);al.rgb=lerp(al.rgb,dot(al.rgb,.34)*float3(1.15,.98,.6),band*.8);stony+=rock*t*aw[a]; // warm grey rock behind a rim of dry earth
        al=lerp(al,a2,t);em=lerp(em,e2,t);hg=lerp(hg,h2,t);tn=lerp(tn,t2,t);}
      alb+=al*aw[a];emi+=em*aw[a];hgt+=hg*aw[a];sum+=aw[a]*(U*tn.x*TX+B*tn.y*TY+n*tn.z);}                  // detail added to the smooth normal
    sum.xz*=lerp(.5,.7,saturate((dist-20)/80));W=normalize(sum); // softer light, or every bump of a meadow is half yellow and half blue
  }
  float4 q=W.yzzx*W.xyzz;float3 sh=float3(dot(d[30],q),dot(d[31],q),dot(d[32],q))+d[33].xyz*(W.x*W.x-W.y*W.y);float4 w1=float4(W,1);
  sh+=float3(dot(d[27],w1),dot(d[28],w1),dot(d[29],w1));sh*=rsqrt(max(dot(sh,sh),1e-4))*(L0.y*L0.z*(i.l.x*i.l.x)*.5);
  if(i.n.w>.5)sh=lerp(sh,dot(sh,float3(.30,.36,.34)),max(.8*stony,.88*saturate((alb.g-alb.r)/max(alb.g,.001)*4))); // shaded grass, not sand, rock or snow, stays green instead of turning blue
  O o;o.a=float4(alb.rgb,.031373);o.s=float4(hgt.zzz,i.l.y);o.n=float4(W,hgt.y);o.e=float4(alb.rgb*(sh*(L0.x*(i.l.y*i.l.y-1)+1)+emi.x*emi.x*40),1);o.z=i.pos.z;return o;}
#endif
