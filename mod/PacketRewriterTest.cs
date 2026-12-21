using System; using System.Collections.Generic; using AmbryColonists;
static class T {
  static void V(List<byte> o,int x){ bool f=true; while(f){ byte b=(byte)(x&0x7F); x>>=7; if((x==0&&(b&0x40)==0)||(x==-1&&(b&0x40)==64)) f=false; else b|=0x80; o.Add(b);} }
  static void U(List<byte> o,int x){ while(x>127){o.Add((byte)(x|0x80)); x>>=7;} o.Add((byte)x); }
  static int RV(byte[] d,ref int r){ int s=0,v=0; byte b; do{b=d[r++]; v|=(b&0x7F)<<s; s+=7;}while((b&0x80)!=0); if(s<32&&(b&0x40)!=0) v|=-1<<s; return v; }
  static int RU(byte[] d,ref int r){ int s=0,v=0; byte b; do{b=d[r++]; v|=(b&0x7F)<<s; s+=7;}while((b&0x80)!=0); return v; }
  // decodes like the client: kind,type,id,payload
  static List<string> Dec(byte[] d,int n,out List<int[]> ty){ ty=new List<int[]>(); var o=new List<string>(); int r=2; o.Add(RV(d,ref r)+","+RV(d,ref r)+","+RV(d,ref r)); int last=0,id=0,rot=0,speed=0;
    while(r<n){ int h=d[r++],k=h&248,t=-1; if(k==0){ if((h&2)!=0) last=RU(d,ref r); t=last; } else if(k==8) t=RU(d,ref r); id+=RV(d,ref r); string p=k+"|"+id; int c=0;
      if(k==0){ p+="|"+RV(d,ref r)+"|"+RV(d,ref r)+"|"+RV(d,ref r); if((h&1)!=0) rot=d[r++]; if((h&4)!=0) speed=d[r++]; p+="|"+rot+"|"+speed+"|"+d[r++]; }
      else if(k==8){ p+="|"+BitConverter.ToSingle(d,r)+"|"+d[r+12]+"|"+d[r+16]+"|"+d[r+17]; r+=18; } else if(k==32) p+="|"+RV(d,ref r)+"|"+RV(d,ref r)+"|"+RV(d,ref r);
      o.Add(p); ty.Add(new[]{t,id}); } if(r!=n) throw new Exception("overrun"); return o; }
  // every seventh colonist stands elsewhere
  static bool Put(int id,out UnityEngine.Vector3 p,out UnityEngine.Quaternion q){ p=new UnityEngine.Vector3(id%1000+.5f,2,3); q=new UnityEngine.Quaternion(1,0,0,0); return id%7==0; }
  static int Main(){ var R=new Random(7); var map=new Dictionary<ushort,ushort[]>(); for(ushort i=1;i<80;i++) map[i]=new ushort[]{i,(ushort)(100+i),(ushort)(200+i),(ushort)(20000+i)};
    Func<ushort,int,ushort> pick=(t,i)=>{ ushort[] m; return map.TryGetValue(t,out m)?m[PacketRewriter.VariantIndex(i)]:t; }; var dst=new byte[1<<20]; int rec=0; var hist=new int[4]; int moved=0; PacketRewriter.Placer place=Put;
    for(int it=0;it<5000;it++){ var o=new List<byte>{9,1}; for(int i=0;i<3;i++) V(o,R.Next(-100000,100000)); int last=0,id=0,n=R.Next(0,60);
      for(int q=0;q<n;q++){ rec++; int k=new[]{0,0,0,0,8,16,24,32}[R.Next(8)]; int nid=R.Next(3)==0?R.Next(-5,int.MaxValue/2):R.Next(1,5000); int t=R.Next(1,160);
        if(k==0){ int h=R.Next(2)+4*R.Next(2); if(R.Next(2)==0) t=last; if(t!=last) h|=2; o.Add((byte)h); if(t!=last){ last=t; U(o,t);} V(o,nid-id); for(int i=0;i<3;i++) V(o,R.Next(-300,300)); int c=(h&1)+((h>>2)&1)+1; while(c-->0) o.Add((byte)R.Next(256)); }
        else if(k==8){ o.Add(8); U(o,t); V(o,nid-id); for(int i=0;i<18;i++) o.Add((byte)R.Next(256)); } else { o.Add((byte)k); V(o,nid-id); if(k==32) for(int i=0;i<3;i++) V(o,R.Next(-900,900)); } id=nid; }
      var a=o.ToArray(); int len=PacketRewriter.Rewrite(a,a.Length,2,pick,place,dst); if(len<0) throw new Exception("rejected"); List<int[]> t1,t2; var x=Dec(a,a.Length,out t1); var y=Dec(dst,len,out t2); if(x.Count!=y.Count) throw new Exception("count");
      for(int i=0;i<x.Count;i++){ var f=x[i].Split('|'); int who; if(f[0]=="0"&&int.TryParse(f[1],out who)&&who%7==0){ x[i]="8|"+who+"|"+(who%1000+.5f)+"|254|"+f[6]+"|"+f[7]; moved++; } } for(int i=0;i<x.Count;i++) if(x[i]!=y[i]) throw new Exception(x[i]+" != "+y[i]);
      for(int i=0;i<t1.Count;i++){ if(t1[i][0]<0) continue; ushort b=(ushort)t1[i][0]; ushort[] m; int want=map.TryGetValue(b,out m)?m[PacketRewriter.VariantIndex(t1[i][1])]:b; if(want!=t2[i][0]) throw new Exception("type"); } }
    for(int i=1;i<=94;i++) hist[PacketRewriter.VariantIndex(i)]++; if(PacketRewriter.Rewrite(new byte[]{9,1,0,0,0,72,1},7,2,pick,place,dst)!=-1) throw new Exception("bad kind accepted");
    if(moved==0) throw new Exception("nobody moved"); Console.WriteLine("OK "+rec+" records, "+moved+" moved; 94 colonists split m1/m2/f1/f2 = "+string.Join("/",hist)); return 0; } }
