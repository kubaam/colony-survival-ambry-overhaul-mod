// Own pixel shader for Custom/Water3, the full-screen pass that lays the water over the finished picture. The names behind the registers are listed in mk.py.
// UNDER: the camera may touch water (the game then draws after the haze). SHADOW: 0 none, 1 one map, 2 cascades.
cbuffer G:register(b0){float4 g[186];}
cbuffer D:register(b1){float4 d[34];}
cbuffer P:register(b2){float4 pip;}
#if SHADOW
cbuffer L:register(b3){float4 ls[33];}
Texture2D tShadow:register(t4);SamplerComparisonState sShadow:register(s1);
#endif
Texture2D tDepth:register(t0);Texture2D tNormal:register(t1);Texture2D tLight:register(t2);Texture2D tTorch:register(t3);
Texture2D tFar:register(t5);Texture2D tBed:register(t6);Texture2D tWave:register(t7);Texture2D tCloud:register(t8);Texture2D tShore:register(t9);Texture2D tSkin:register(t10);
SamplerState sPoint:register(s0);SamplerState sLinear:register(s2);SamplerState sWave:register(s3);SamplerState sCloud:register(s4);
#define EYE g[21].xyz
#define SUN g[6].rgb
#define ORIGIN g[100].xy
#define TIME g[100].z
#define LEVEL g[102].x
static const float3 Murk=float3(.36,.17,.20),Body=float3(.010,.028,.027);         // light lost per metre; colour of deep water

// ---- camera: V is the picture position with the game's own up direction, texture pictures use sc(V)
float3 ray(float2 v){v=v*2-1;float3 c=g[39].xyz*v.x+g[40].xyz*v.y+g[41].xyz+g[42].xyz;return g[71].xyz*c.x+g[72].xyz*c.y+g[73].xyz*c.z;}   // one metre deep
float3 project(float3 q){float z=-dot(q,g[73].xyz);float2 c=float2(dot(q,g[71].xyz),dot(q,g[72].xyz))/max(z,1e-4)-(g[41].xy+g[42].xy);return float3(c/float2(g[39].x,g[40].y)*.5+.5,z);}
float2 sc(float2 v){return g[22].x<0?v:float2(v.x,1-v.y);}
float raw(float2 v){return tFar.SampleLevel(sPoint,min(sc(v),1-g[131].xy*.5)*g[28].xy,0).x;}
float eye(float r){return 1/(g[24].z*r+g[24].w);}
float water(float2 v){return tDepth.SampleLevel(sPoint,v,0).x;}
bool sky(float r){return 1/(g[24].x*r+g[24].y)>.9999;}

// ---- the game's sky and cloud layer (Time of Day), worked out for any direction
float chapman(float c){float x=1-c;return exp(-.00287+x*(.459+x*(3.83+x*(-6.8+x*5.25))));}
float3 finish(float3 c,float3 s){c=lerp(c,g[149].xyz,saturate(-s.y));c=lerp(c,g[148].xyz,g[157].y);return pow(max(c*g[157].x,0),g[156].w);}
float3 heaven(float3 w,float blur,bool clouds=true){
  float3 s=normalize(g[132].xyz*w.x+g[133].xyz*w.y+g[134].xyz*w.z);float y=max(s.y,0);float3 a=normalize(float3(s.x,y,s.z));
  float h=g[170].x+g[171].w,far=sqrt(a.y*a.y*g[170].y+g[170].w-g[170].y)-g[170].x*a.y,start=exp(-g[171].w*g[171].z)*chapman(a.y),len=far*.5;
  float3 p=float3(0,h,0)+a*len*.5,sum=0,k=g[169].xyz+g[169].w;
  [loop]for(int i=0;i<2;i++){float r=max(length(p),1),e=exp((g[170].x-r)*g[171].z);
    sum+=exp(-k*(start*.25+e*.25*(chapman(dot(g[154].xyz,p)/r)-chapman(dot(a,p)/r))))*(e*len*g[171].x);p+=a*len;}
  sum*=g[142].xyz;float c=dot(s,g[154].xyz),mie=g[167].x*(1+c*c)/pow(max(g[167].y+g[167].z*c,1e-4),1.5);
  float3 night=g[143].xyz*(1-.75*y),halo=g[158].xyz*pow(max(dot(s,g[155].xyz),0),max(g[157].z,1e-3)),ray0=sum*g[168].xyz*(.75+.75*c*c),mie0=sum*g[168].w*mie;
  float3 air=finish(night+halo+ray0+mie0,s);
  float2 size;tCloud.GetDimensions(size.x,size.y);
  if(clouds&&size.x>16&&s.y>.02){
    float n=1/(s.y*.9+.1);float2 u=s.xz*n/g[109].xz,A=u+g[107].xz+g[108].xz,B=float2(.984808*u.x-.173648*u.y,.173648*u.x+.984808*u.y)+g[107].xz+g[108].xz;
    float lod=log2(max(size.x*blur*n*n/max(g[109].x,1e-3),1));
    float4 t0=tCloud.SampleLevel(sCloud,A,lod),t1=tCloud.SampleLevel(sCloud,B+s.xz*.1,lod),t2=tCloud.SampleLevel(sCloud,A+s.xz*.2,lod),t3=tCloud.SampleLevel(sCloud,B+s.xz*.3,lod);
    float2 m=float2(dot(float4(t0.x,t0.y+t1.y,t0.z+t1.z+t2.z,t0.w+t1.w+t2.w+t3.w),float4(.5,.125,.041667,.015625)),dot(float4(t0.x,t1.y,t2.z,t3.w),float4(.5,.25,.125,.0625)));
    float2 q=saturate((m-g[110].x)/max(g[110].y,1e-4));q=q*q*(3-2*q)+saturate(m-g[110].x-g[110].y)*g[110].z;
    float2 thick=1-exp2(-q*float2(g[110].w,g[111].x));
    float lit=saturate(g[154].y*4+1)*saturate(c+1.25);float3 cloud=lerp(lerp(g[105].xyz,g[104].xyz,lit),g[148].xyz,g[157].y)*g[157].x;
    float glow=(c*.3+(1+c*c)*.65311/(1.09-.6*c))*g[106].z*mie;
    cloud=lerp(finish(night+ray0,s),cloud,g[106].y)*g[106].w*(1-thick.x)+finish(sum*g[168].w*glow+halo,s)*saturate((1-g[157].y)*(1-thick.y));
    air=lerp(air,cloud,saturate(q.y)*min(s.y*s.y*500,1)*g[106].x);
  }
  return min(air,20);}
float thick(float3 q){                                                              // air between the eye and a point: the formula of the game's old water, thinned to the haze seen on land
  float dist=length(q),h=max(EYE.y+q.y-g[166].z,-35)*g[166].y,e=exp(-h),t=dist*e;if(abs(h)>.01)t*=(1-e)/h;
  return min((max(dist-min(g[22].z*.15,200),0)*.5+t*.25)*g[166].w*.18,10);}

// ---- light
float3 probe(float3 n){float4 q=n.yzzx*n.xyzz,w=float4(n,1);
  return max(float3(dot(d[27],w),dot(d[28],w),dot(d[29],w))+float3(dot(d[30],q),dot(d[31],q),dot(d[32],q))+d[33].xyz*(n.x*n.x-n.y*n.y),0);}
float shadow(float3 p){
#if SHADOW
  int c=0;
#if SHADOW==2
  float3 a=p-ls[20].xyz,b=p-ls[21].xyz,e=p-ls[22].xyz,f=p-ls[23].xyz;float4 in4=float4(dot(a,a),dot(b,b),dot(e,e),dot(f,f))<ls[24]?1:0;
  in4.yzw=saturate(in4.yzw-in4.xyz);c=4-(int)dot(in4,float4(4,3,2,1));
#endif
  float3 s=ls[c*4].xyz*p.x+ls[c*4+1].xyz*p.y+ls[c*4+2].xyz*p.z+ls[c*4+3].xyz;if(s.z<=0||s.z>=1)return 1;
  float4 t=float4(tShadow.SampleCmpLevelZero(sShadow,s.xy+ls[25].xy,s.z),tShadow.SampleCmpLevelZero(sShadow,s.xy+ls[25].zw,s.z),tShadow.SampleCmpLevelZero(sShadow,s.xy+ls[26].xy,s.z),tShadow.SampleCmpLevelZero(sShadow,s.xy+ls[26].zw,s.z));
  return lerp(1,dot(t,.25),ls[27].x);
#else
  return 1;
#endif
}

// ---- what stands around the water, taken from the picture itself
float2 inside(float2 v){return float2(clamp(v.x,.001,.999),v.y);}                    // the hills go on past the rim of the picture
float3 lamplit(float2 v,float3 torch){return tBed.SampleLevel(sLinear,sc(v),0).rgb+tSkin.SampleLevel(sLinear,sc(v),0).rgb*torch;}   // the copy of the scene is older than the light of the torches
float4 mirror(float3 at,float3 r,float blur,float3 air){  // at: from the eye; rgb = colour met by the mirrored ray, a = how sure
  float3 a=project(at),b;float len=700,rz=-dot(r,g[73].xyz);if(rz<0)len=min(len,(a.z-.3)/-rz);if(len<=0)return 0;
  b=project(at+r*len);float2 dir=b.xy-a.xy;float end=saturate((dir.y>0?1-a.y:-a.y)/(dir.y>0?max(dir.y,1e-5):min(dir.y,-1e-5)));
  float ia=1/a.z,ib=1/b.z,was=0,zw=a.z,s=0;bool hit=false;
  [loop]for(int i=1;i<=32;i++){s=end*pow(abs(i/32.0),1.6);float z=1/lerp(ia,ib,s),o=raw(inside(a.xy+dir*s)),q=eye(o);
    if(z>q){if(q>zw-.25-.02*zw||q>a.z){hit=true;break;}}                             // behind a far tree or hill there is more of the same
    was=s;zw=z;}
  float2 v;float sure;
  if(hit){
    [loop]for(int j=0;j<6;j++){float m=(was+s)*.5;if(1/lerp(ia,ib,m)>eye(raw(inside(a.xy+dir*m))))s=m;else was=m;}
    float2 u=a.xy+dir*s;v=inside(u);sure=smoothstep(.5,.1,abs(u.x-v.x))*smoothstep(0,.05,v.y);}
  else{                                                                             // over the top of the picture a hill goes on for a while
    v=inside(float2(a.x+dir.x*end,.998));sure=dir.y<=0||project(at+r*len).y<=1||eye(raw(v))<a.z?0:smoothstep(.22,.0,project(r*1e4).y-1);}
  float o=raw(v);if(sure<=0||sky(o))return 0;
  return float4(lerp(air,tBed.SampleLevel(sLinear,sc(v),blur).rgb,exp(-max(thick(ray(v)*eye(o))-thick(at),0))),sure);}   // the copy has no haze yet, and the game adds it only as far as the water
float4 shore(float3 at){                                                            // x: metres to the shore line, water positive; y: depth of the smoothed bed; z: height over the middle of the top water block; w: 0 where the map does not hold
  float4 m=tShore.SampleLevel(sWave,(EYE.xz+at.xz+ORIGIN+.5)/256,0);float h=EYE.y+at.y+LEVEL-m.z;
  return float4(m.xy,h,m.z<1?0:smoothstep(110,90,max(abs(at.x),abs(at.z))));}

float swash(float2 c){return .5+.5*sin(6.28319*(TIME*.11+tWave.SampleLevel(sWave,c*8/256,2).z*1.5));}   // 0..1: how far the last wave ran up

float froth(float2 c,float d,float dist){float l=log2(max(dist*.25,1));             // a broken line of foam where the wave turned
  float lace=tWave.SampleLevel(sWave,c.yx*36/256+TIME*float2(-.050,.098),l).z*.65+tWave.SampleLevel(sWave,c*116/256+TIME*float2(-.160,.110),l+1.7).z*.35;
  return .6*smoothstep(.26,.03,abs(d-.12-.55*(1-swash(c))))*smoothstep(.56,.86,lace+.10)*smoothstep(60,40,dist)*g[101].z;}

float4 blend(float3 add,float keep){float a=max(1-keep,.02);return float4(add/a,a);}   // the pass mixes by alpha: picture*(1-a)+colour*a
float4 main(float4 pos:SV_Position,float4 uv0:TEXCOORD0):SV_Target{
  float2 uv=uv0.xy;float3 D=ray(uv),dir=normalize(D);float w=water(uv),r0=raw(uv),z=eye(r0),slant=length(D);float3 Dx=ddx(D),Dy=ddy(D),floorUp=cross(ddx(D*z),ddy(D*z));bool wet=w>.001&&w<z;
  float2 seen;tBed.GetDimensions(seen.x,seen.y);bool scene=seen.x>16;float3 L=normalize(g[5].xyz);float2 up2=ORIGIN;
#if UNDER
  float3 cell=floor(EYE+D*g[22].y-g[183].xyz+.5);bool lens=false,below=g[182].y>.5;
  if(all(cell>=0)&&all(cell<4)){uint4 mask=(uint4)(g[184]+.5);int k=(int)(cell.x+cell.y*4+cell.z*16);lens=(mask[k>>4]>>(uint)(k&15)&1u)!=0;}
  if(below&&!lens)discard;
  if(lens){                                                                         // the eye is under water
    float len=slant*(wet&&below?w:z);float3 T=exp(-Murk*len),fog=(probe(float3(0,1,0))+SUN*(max(L.y,0)*.35))*float3(.050,.125,.115);float low=min(T.r,min(T.g,T.b));
    float3 bed=scene?tBed.SampleLevel(sLinear,sc(uv),0).rgb:0;float window=1,glint=1;
    if(wet&&below){float3 p=EYE+D*w;float2 q=p.xz+up2;float2 s=(tWave.SampleLevel(sWave,q*12/256+TIME*float2(.042,.020),1).xy*2-1)*.35+(tWave.SampleLevel(sWave,q.yx*36/256+TIME*float2(-.050,.098),1).yx*2-1)*.35;
      window=smoothstep(.60,.74,dot(dir,normalize(float3(-s.x,1,-s.y))));glint=max(1.3+dot(s,float2(2.2,1.4)),.3);}
    return blend(fog*(1-T)+(1-window)*T*fog*1.6*glint+window*(T-low)*bed,window*low);}
#endif
  if(!wet){                                                                         // land: a wet band beside the water, dark and with a thin film that mirrors
    float far=z*slant;if(w>.001||far>60||g[101].w<=0)discard;
    float3 p=D*z;float4 b=shore(p);if(b.w<=0||b.x>.6||b.x<-1.4||b.z<-.6||b.z>1)discard;
    float2 c=(p.xz+ORIGIN+EYE.xz);float n=tWave.SampleLevel(sWave,c*20/256,1).z,run=swash(c);
    float damp=smoothstep(-.95-.35*n,-.35,b.x)*b.w*g[101].w*smoothstep(60,40,far)*smoothstep(1,.7,b.z),film=smoothstep(-.30-.4*run-.25*n,-.05,b.x)*damp;
    float3 V=-dir,R=reflect(dir,normalize(float3((n-.5)*.10,1,(n-.5)*.10)));R.y=max(R.y,.02);float F=(.02+.98*pow(1-saturate(V.y),5))*film*g[101].y,open=1;
    float3 image=heaven(R,.05);if(F>.02&&scene){float4 met=mirror(p,R,1.5,image);image=lerp(image,met.rgb,met.a);}
    float f=froth(c,b.x,far)*b.w*step(abs(b.z-.5),.12)*smoothstep(.6,.85,abs(normalize(floorUp).y));float3 sun=probe(float3(0,1,0))+SUN*(max(L.y,0)*.8);
    return blend(lerp(F*image,float3(.75,.80,.82)*sun,f),(1-F)*(1-.45*damp)*(1-f));}
  float dist=slant*w;float3 P=EYE+D*w,V=-dir;float4 nt=tNormal.SampleLevel(sPoint,uv,0);float3 N0=normalize(nt.xyz*2-1);bool top=N0.y>.6;if(top)N0=float3(0,1,0);
  // waves: three layers of one picture; the size of a pixel on the water comes from the flat surface, so edges never sparkle
  float q0=dot(N0,D);q0=abs(q0)<1e-4?-1e-4:q0;float3 px=(D+Dx)*w/max(dot(N0,D+Dx)/q0,.25)-D*w,py=(D+Dy)*w/max(dot(N0,D+Dy)/q0,.25)-D*w;
  float2 c=P.xz+up2,cx=px.xz,cy=py.xz;if(!top){bool x=abs(N0.x)>.5;c=float2(x?c.y:c.x,P.y+TIME*1.536);cx=float2(x?px.z:px.x,px.y);cy=float2(x?py.z:py.x,py.y);}
  float deep=min(top?max(P.y-(EYE.y+D.y*z),0):(z-w)*slant,60);
  float4 b=shore(D*w);bool known=top&&b.w>0&&b.z>0&&b.z<1.2;float d=known?max(b.x,0):99,bank=known?b.w:0;
  float flatbed=lerp(60,b.y*saturate(d*.45+.02),bank);                              // the map knows a smooth bed; the real one goes down in steps
  float calm=known?lerp(1,.25+.75*smoothstep(0,1.6,b.x),bank):1;
  float4 A=tWave.SampleGrad(sWave,c*12/256+TIME*float2(.042,.020),cx*12/256,cy*12/256),B=tWave.SampleGrad(sWave,c.yx*36/256+TIME*float2(-.050,.098),cx.yx*36/256,cy.yx*36/256),C=tWave.SampleGrad(sWave,c*116/256+TIME*float2(-.160,.110),cx*116/256,cy*116/256);
  float3 amp=float3(.050,.055,.050)*g[101].x*lerp(.55,1,saturate(deep/3))*calm;float2 sa=(A.xy*2-1)*3,sb=(B.yx*2-1)*3,sd=(C.xy*2-1)*3,sl=sa*amp.x+sb*amp.y+sd*amp.z;
  float rough=dot(amp*amp,max(float3(A.w*9-dot(sa,sa),B.w*9-dot(sb,sb),C.w*9-dot(sd,sd)),0))+.0012,sig=sqrt(rough);
  float3 N=top?normalize(float3(-sl.x,1,-sl.y)):normalize(N0-cross(N0,float3(0,1,0))*sl.x-float3(0,1,0)*sl.y);
  // light on the surface
  float4 lt=tLight.SampleLevel(sPoint,uv,0);float3 torch=tTorch.SampleLevel(sLinear,uv,0).rgb;float open=lt.y*lt.y;float3 sun=SUN*(lt.y*shadow(P)),amb=probe(float3(0,1,0));
  amb=amb*rsqrt(max(dot(amb,amb),1e-4))*(pip.y*pip.z*open*.5)*(1+pip.x*(lt.x*lt.x-1))+torch;float3 lit=sun*saturate(L.y+.05)+amb;
  // mirror
  float NV=max(dot(N,V),.02),F=.02+.98*pow(saturate(1-NV),5*exp(-2.69*sig))/(1+22.7*pow(sig,1.5));F=min(F*g[101].y,1);if(known)F*=lerp(1,smoothstep(-.6,-.05,b.x),bank);          // where the land is not rounded, water lies beyond the shore line of the map
  float3 Nm=normalize(lerp(N0,N,.65-.4*smoothstep(15,90,dist))),R=reflect(dir,Nm);if(top){R.y=max(R.y,.02);R=normalize(R);}
  float3 image=heaven(R,.004+sig)*smoothstep(.05,.6,lt.y);float3 air=heaven(normalize(float3(dir.x,max(dir.y,.02),dir.z)),.2,false);float4 met=scene?mirror(D*w,R,.6+1.6*smoothstep(8,60,dist),air):0;image=lerp(image,met.rgb,met.a);
  float3 H=normalize(L+V);float hn=max(dot(H,N),1e-3),h2=hn*hn,hv=saturate(dot(H,V)),m2=rough*2;
  float spark=min(exp((h2-1)/(h2*m2))/(m2*h2*h2)*(.02+.98*pow(saturate(1-hv),5))/(4*max(NV,.15)),12)*step(0,L.y);
  // what lies under the surface
  float cosT=sqrt(.435+.565*dot(N0,V)*dot(N0,V)),path=min(min(deep,flatbed)/(top?cosT:1),(z-w)*slant);float3 bed=0,floorAt=D*z;
  if(scene){float3 bend=N-N0;float2 v=uv+float2(dot(bend,g[71].xyz)/g[39].x,dot(bend,g[72].xyz)/g[40].y)*(min(path,2)*.35/w);float o=eye(raw(v));
    if(any(v<0)||any(v>1)||o<=w)v=uv;else if(top){float dv=min(max(P.y-(EYE.y+ray(v).y*o),0),60);path=min(min(dv,flatbed)/cosT,(o-w)*slant);floorAt=ray(v)*o;}
    bed=tBed.SampleLevel(sLinear,sc(v),0).rgb;}
  if(top)path=max(path,6*smoothstep(60,110,dist));                                  // far away the steps of the blocky bed fade into one colour
  float3 T=exp(-Murk*(path*1.9));float beach=known&&scene&&dist<110?max(1-smoothstep(.5,1.7,b.x),max(1-smoothstep(.7,1.5,shore(floorAt).x),smoothstep(12,30,dist)*step(abs(floorUp.y),.5*length(floorUp)))):0;   // near the shore the sand of the beach goes on under the water instead of the wall of the last block
  if(beach>0){float e=.6;float2 up=float2(shore(D*w+float3(e,0,0)).x-shore(D*w-float3(e,0,0)).x,shore(D*w+float3(0,0,e)).x-shore(D*w-float3(0,0,e)).x);up=-up/max(length(up),1e-3);float got=0;float3 sand=0;
    [loop]for(int i=0;i<9&&(got<=0||i<5);i++){float3 q=D*w+float3(up.x,0,up.y)*(d+min(d,1)+.08+i*.45),v=project(q);if(v.z<.1||any(v.xy<0)||any(v.xy>1))continue;
      float o=raw(v.xy),wz=water(v.xy);if(abs(eye(o)-v.z)>.10+.015*v.z||wz>.001&&wz<eye(o))continue;
      float3 s=lamplit(v.xy,torch);if(got<=0||s.g*.8>sand.g)sand=s;got=1;}   // the shadow of a bucket stays on the beach
    [loop]for(int k=1;k<5&&got<=0;k++){float3 v=project(D*w-float3(up.x*k*3,min(b.y+.5,3),up.y*k*3));if(v.z<.1||any(v.xy<0)||any(v.xy>1)||abs(eye(raw(v.xy))-v.z)>.8+.06*v.z)continue;
      sand=lamplit(v.xy,torch);got=1;}                          // the beach is outside the picture: the floor before the wall
    if(sand.g<bed.g*.8)sand=bed;                                                    // a crate stands where the beach should be
    beach*=got;bed=lerp(bed,sand*(1-.45*smoothstep(-1.1,-.35,b.x)*(1-smoothstep(0,1.5,d))*g[101].w),beach);path=lerp(path,flatbed/cosT,beach);T=exp(-Murk*(path*1.9));}
  float torchy=scene?saturate(dot(torch,1)*3):1,low=scene?min(T.r,min(T.g,T.b))*(1-beach):dot(T,1/3.0);
  float3 add=F*image+spark*sun+(1-F)*(bed*(T-low*torchy)+Body*lit*(1-exp(-path*.45)));float keep=(1-F)*low*torchy;
  // foam
  float lace=B.z*.65+C.z*.35,foam=known?froth(c,b.x,dist)*b.w:0;
  if(!top)foam=smoothstep(.55,.95,lace)*.5*g[101].z;foam*=nt.w;
  add=lerp(add,float3(.75,.80,.82)*lit,foam*.8);keep*=1-foam*.8;
#if UNDER
  add=lerp(add,air*(1-keep),1-exp(-thick(D*w)));
#endif
  return blend(add,keep);}
