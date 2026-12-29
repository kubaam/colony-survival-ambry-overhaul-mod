// GroundCheck.exe WORLD(.bin/.txt) MESH [LIFT] : is the drawn ground closed wherever the cubes are?
using System; using System.IO; using System.Linq; using System.Collections.Generic; using System.Threading.Tasks;
class P {
  static int x0, y0, z0, nx, ny, nz; static ushort[] T; static bool[] solid; static string[] name;
  static int I(int x, int y, int z) { x -= x0; y -= y0; z -= z0; return x < 0 || y < 0 || z < 0 || x >= nx || y >= ny || z >= nz ? -1 : (x * ny + y) * nz + z; }
  static bool Solid(int x, int y, int z) { int i = I(x, y, z); return i < 0 || solid[T[i]]; }
  struct Quad { public double[] a, b; public bool flip; public int side, bx, by, bz; }
  static double Un(float v, int k, bool own) { if (!own) return v; int q = (int)(v * k); return (q & ~(k == 262144 ? 1023 : 2047)) / (double)k; }
  static void Main(string[] A) {
    var r = new BinaryReader(new BufferedStream(File.OpenRead(A[0] + ".bin"), 1 << 20)); x0 = r.ReadInt32(); y0 = r.ReadInt32(); z0 = r.ReadInt32(); nx = r.ReadInt32(); ny = r.ReadInt32(); nz = r.ReadInt32(); byte[] raw = r.ReadBytes(nx * ny * nz * 2); T = new ushort[nx * ny * nz]; Buffer.BlockCopy(raw, 0, T, 0, raw.Length);
    solid = new bool[65536]; name = new string[65536]; solid[65535] = true; foreach (string l in File.ReadAllLines(A[0] + ".txt")) { string[] q = l.Split(' '); int id; if (q.Length < 3 || !int.TryParse(q[0], out id)) continue; name[id] = q[1]; solid[id] = q[q.Length - 1] == "1"; }
    bool[] shut = new bool[65536]; for (int i = 0; i < 65536; i++) shut[i] = solid[i] && !(name[i] ?? "").StartsWith("leaves") && !(name[i] ?? "").StartsWith("log");   // plants do not close anything
    var Q = new List<Quad>(); r = new BinaryReader(new BufferedStream(File.OpenRead(A[1] + ".mesh"), 1 << 20)); long len = r.BaseStream.Length;
    var pieces = new Dictionary<string, List<Quad>>(); int bx0 = int.MaxValue, bx1 = int.MinValue, bz0 = int.MaxValue, bz1 = int.MinValue;
    while (r.BaseStream.Position < len) { int X = r.ReadInt32(), Y = r.ReadInt32(), Z = r.ReadInt32(), n = r.ReadInt32(); var L = new List<Quad>(); bx0 = Math.Min(bx0, X); bx1 = Math.Max(bx1, X + 32); bz0 = Math.Min(bz0, Z); bz1 = Math.Max(bz1, Z + 32);
      for (int i = 0; i < n; i += 4) { Quad q = new Quad { a = new double[12], b = new double[12] };
        for (int k = 0; k < 4; k++) { for (int j = 0; j < 3; j++) q.a[k * 3 + j] = r.ReadSingle() + (j == 0 ? X : j == 1 ? Y : Z); float vx = r.ReadSingle(), vy = r.ReadSingle(), vz = r.ReadSingle(); bool own = ((int)(vy * 262144) & 1) != 0; q.b[k * 3] = Un(vx, 524288, own) + X; q.b[k * 3 + 1] = Un(vy, 262144, own) + Y; q.b[k * 3 + 2] = Un(vz, 524288, own) + Z; r.ReadUInt32(); int f = r.ReadInt32(); if (k == 0) q.flip = f == 1; }
        double[] p = q.a; bool ex = p[0] == p[3] && p[0] == p[6], ey = p[1] == p[4] && p[1] == p[7]; double mx = (p[0] + p[6]) / 2, my = (p[1] + p[7]) / 2, mz = (p[2] + p[8]) / 2; q.side = ey ? p[2] > p[5] ? 2 : 3 : ex ? p[2] > p[8] ? 0 : 1 : p[0] < p[6] ? 4 : 5;
        q.bx = (int)Math.Round(mx - (q.side == 0 ? .5 : q.side == 1 ? -.5 : 0)); q.by = (int)Math.Round(my - (q.side == 2 ? .5 : q.side == 3 ? -.5 : 0)); q.bz = (int)Math.Round(mz - (q.side == 4 ? .5 : q.side == 5 ? -.5 : 0)); L.Add(q); }
      pieces[X + " " + Y + " " + Z] = L; }
    foreach (var L in pieces.Values) Q.AddRange(L); Console.WriteLine("pieces " + pieces.Count + " faces " + Q.Count);
    // 1. every face at one corner must end at the same place
    var at = new Dictionary<long, double[]>(); int corners = 0, open = 0; var where = new List<string>(); var seen = new HashSet<long>();
    foreach (Quad q in Q) for (int k = 0; k < 4; k++) { long key = ((long)Math.Round(q.a[k * 3] + .5) * 4096 + (long)Math.Round(q.a[k * 3 + 1] + .5)) * 65536 + (long)Math.Round(q.a[k * 3 + 2] + .5); double[] w; if (!at.TryGetValue(key, out w)) { at[key] = new[] { q.b[k * 3], q.b[k * 3 + 1], q.b[k * 3 + 2] }; corners++; continue; }
      double e = Math.Max(Math.Abs(w[0] - q.b[k * 3]), Math.Max(Math.Abs(w[1] - q.b[k * 3 + 1]), Math.Abs(w[2] - q.b[k * 3 + 2]))); if (e > .006 && seen.Add(key)) { open++; if (where.Count < 8) where.Add(string.Join(",", q.a.Skip(k * 3).Take(3)) + " by " + e.ToString("0.00") + " " + name[T[Math.Max(0, I(q.bx, q.by, q.bz))]]); } }
    Console.WriteLine("corners " + corners + ", torn " + open + "  " + string.Join(" | ", where));
    // 2. air the sky can reach
    var sky = new bool[T.Length]; var stack = new Stack<int>(); for (int x = 0; x < nx; x++) for (int z = 0; z < nz; z++) { int i = (x * ny + ny - 1) * nz + z; if (!shut[T[i]]) { sky[i] = true; stack.Push(i); } }
    while (stack.Count > 0) { int i = stack.Pop(), z = i % nz, y = i / nz % ny, x = i / nz / ny; for (int d = 0; d < 6; d++) { int X = x + (d == 0 ? 1 : d == 1 ? -1 : 0), Y = y + (d == 2 ? 1 : d == 3 ? -1 : 0), Z = z + (d == 4 ? 1 : d == 5 ? -1 : 0); if (X < 0 || Y < 0 || Z < 0 || X >= nx || Y >= ny || Z >= nz) continue; int j = (X * ny + Y) * nz + Z; if (!sky[j] && !shut[T[j]]) { sky[j] = true; stack.Push(j); } } }
    // 3. rays from above and from the side: what is hit first
    double[][] D = { new[] { 0.0, 0 }, new[] { .7, 0 }, new[] { -.7, 0 }, new[] { 0, .7 }, new[] { 0, -.7 }, new[] { 1.5, .4 }, new[] { -1.5, .4 }, new[] { .4, -1.5 }, new[] { -.4, 1.5 } }; const int R = 8; Quad[] all = Q.ToArray(); long rays = 0, sealedHits = 0, deep = 0; var spots = new Dictionary<string, int>(); double[] topY = null; int W = 0, H = 0, u0 = 0, v0 = 0;
    for (int d = 0; d < D.Length; d++) { double da = D[d][0], db = D[d][1]; int ex = (int)(Math.Abs(da) * 0) ; u0 = bx0 - 20; v0 = bz0 - 20; double low = y0; 
      W = (bx1 - bx0 + 40) * R; H = (bz1 - bz0 + 40) * R; double yb = 170; var ia = new int[W * H]; var ib = new int[W * H]; var ya = new double[W * H]; var yb2 = new double[W * H];
      for (int pass = 0; pass < 2; pass++) { int[] id = pass == 0 ? ia : ib; double[] yy = pass == 0 ? ya : yb2; for (int i = 0; i < id.Length; i++) { id[i] = -1; yy[i] = -1e9; }
        for (int f = 0; f < all.Length; f++) { double[] p = pass == 0 ? all[f].a : all[f].b; for (int t = 0; t < 2; t++) { int o = pass == 1 && all[f].flip ? 1 : 0; int i0 = o, i1 = o + 1 + t, i2 = (o + 2 + t) % 4;
            double ax = p[i0 * 3] + da * (p[i0 * 3 + 1] - yb), ay = p[i0 * 3 + 2] + db * (p[i0 * 3 + 1] - yb), bx = p[i1 * 3] + da * (p[i1 * 3 + 1] - yb), by = p[i1 * 3 + 2] + db * (p[i1 * 3 + 1] - yb), cx = p[i2 * 3] + da * (p[i2 * 3 + 1] - yb), cy = p[i2 * 3 + 2] + db * (p[i2 * 3 + 1] - yb);
            double area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax); if (area >= -1e-9) continue;                       // seen from behind or edge on
            int iu0 = Math.Max(0, (int)Math.Ceiling((Math.Min(ax, Math.Min(bx, cx)) - u0) * R - .5)), iu1 = Math.Min(W - 1, (int)Math.Floor((Math.Max(ax, Math.Max(bx, cx)) - u0) * R - .5)), iv0 = Math.Max(0, (int)Math.Ceiling((Math.Min(ay, Math.Min(by, cy)) - v0) * R - .5)), iv1 = Math.Min(H - 1, (int)Math.Floor((Math.Max(ay, Math.Max(by, cy)) - v0) * R - .5));
            for (int iu = iu0; iu <= iu1; iu++) for (int iv = iv0; iv <= iv1; iv++) { double u = u0 + (iu + .5) / R, v = v0 + (iv + .5) / R, w1 = ((u - ax) * (cy - ay) - (v - ay) * (cx - ax)) / area, w2 = ((bx - ax) * (v - ay) - (by - ay) * (u - ax)) / area; if (w1 < -1e-9 || w2 < -1e-9 || w1 + w2 > 1 + 1e-9) continue; double y = p[i0 * 3 + 1] + w1 * (p[i1 * 3 + 1] - p[i0 * 3 + 1]) + w2 * (p[i2 * 3 + 1] - p[i0 * 3 + 1]); if (y > yy[iu * H + iv]) { yy[iu * H + iv] = y; id[iu * H + iv] = f; } } } } }
      if (d == 0) topY = yb2; var vis = new HashSet<int>(); foreach (int f in ia) if (f >= 0) { int i = I(all[f].bx, all[f].by, all[f].bz); if (i >= 0) vis.Add(i); }
      long s1 = 0, s2 = 0; for (int i = 0; i < ib.Length; i++) { int mu = i / H / R, mv = i % H / R; if (ia[i] < 0 || mu < 32 || mv < 32 || mu > W / R - 32 || mv > H / R - 32) continue; rays++; if (ib[i] == ia[i]) continue; if (ib[i] < 0) { if (d == 0) s2++; continue; } Quad q = all[ib[i]]; int X = q.bx + (q.side == 0 ? 1 : q.side == 1 ? -1 : 0), Y = q.by + (q.side == 2 ? 1 : q.side == 3 ? -1 : 0), Z = q.bz + (q.side == 4 ? 1 : q.side == 5 ? -1 : 0); int c = I(X, Y, Z); bool bad = false; if (c >= 0 && !sky[c]) { s1++; bad = true; }
        else { bool nearby = false; for (int a = -2; a <= 2 && !nearby; a++) for (int b = -2; b <= 2 && !nearby; b++) for (int g = -2; g <= 2 && !nearby; g++) nearby = vis.Contains(I(q.bx + a, q.by + b, q.bz + g)); if (!nearby) { s2++; bad = true; } }
        if (bad) { string k = (q.bx / 8 * 8) + "," + q.by + "," + (q.bz / 8 * 8); int m; spots.TryGetValue(k, out m); spots[k] = m + 1; } }
      sealedHits += s1; deep += s2; Console.WriteLine("  rays (" + da + ",-1," + db + "): into sealed hollows " + s1 + ", into places the cubes hide " + s2); }
    Console.WriteLine("rays " + rays + ", through closed ground " + (sealedHits + deep) + "  " + string.Join(" | ", spots.OrderByDescending(k => k.Value).Take(8).Select(k => k.Key + " x" + k.Value)));
    // 4. feet
    if (A.Length > 2) { r = new BinaryReader(File.OpenRead(A[2] + ".lift")); var e = new List<double>(); while (r.BaseStream.Position < r.BaseStream.Length) { double x = r.ReadSingle(), y = r.ReadSingle(), z = r.ReadSingle(), l = r.ReadSingle(); int iu = (int)Math.Floor((x - u0) * R), iv = (int)Math.Floor((z - v0) * R); if (iu < 0 || iv < 0 || iu >= W || iv >= H) continue; double t = topY[iu * H + iv]; if (t < -1e8 || Math.Abs(t - y) > 3) continue; e.Add(y + l - .5 - t); }
      e.Sort(); Console.WriteLine("feet " + e.Count + ": 1% " + e[e.Count / 100].ToString("0.000") + " median " + e[e.Count / 2].ToString("0.000") + " 99% " + e[e.Count * 99 / 100].ToString("0.000") + " worst " + e[0].ToString("0.00") + " " + e[e.Count - 1].ToString("0.00") + ", within 5 cm " + (100.0 * e.Count(k => Math.Abs(k) <= .05) / e.Count).ToString("0.0") + "%"); }
  }
}
