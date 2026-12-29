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
