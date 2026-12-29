// Server side of ground.sh: moves the player and changes blocks as the client asks through files.
using System; using System.Linq; using System.IO; using System.Collections.Generic; using UnityEngine; using V = Pipliz.Vector3Int; using ModLoaderInterfaces;
public class AmbryProbe : IOnUpdate {
  System.Diagnostics.Stopwatch c = System.Diagnostics.Stopwatch.StartNew(); int step; double next, hold, again, many; int tries; StreamWriter w; Players.Player player; Vector3 to; string last = "", fresh = "-", lastEdit = ""; bool dayDone;
  [ModLoader.ModCallback("ambryprobe.update")]
  public void OnUpdate() {
    if (step < 0) return; double s = c.Elapsed.TotalSeconds; if (w == null) { if (s < 8) return; w = new StreamWriter("probe.txt"); w.AutoFlush = true; foreach (string f in new[] { "in_world", "tp.txt", "client_done", "banner.txt", "edit.txt" }) File.Delete(f); }
    try {
      if (step == 0) { foreach (Players.Player p in Players.ConnectedPlayers) player = p; if (player == null) return; step = 1; next = s + 10; }
      else if (step == 1 && s > next && File.Exists("in_world")) {
        Colony colony = null; Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (e.MoveNext()) if (colony == null || e.Current.Followers.Count > colony.Followers.Count) colony = e.Current;
        V b = colony.Banners[0].Position; to = b.Vector; File.WriteAllText("banner.txt", b.x + " " + b.y + " " + b.z); w.WriteLine("banner " + b + " hour " + TimeCycle.TimeOfDayHours); step = 2; }
      else if (step == 2) {
        if (File.Exists("tp.txt")) { string t = ""; try { t = File.ReadAllText("tp.txt"); } catch (IOException) { } string[] q = t.Split(' '); if (t != last && q.Length == 4) { last = t; to = new Vector3(float.Parse(q[0]), float.Parse(q[1]), float.Parse(q[2])); again = s; w.WriteLine("teleport " + to); } }
        if (s >= again && (!File.Exists("free.txt") || again == 0 || fresh != last)) { fresh = last;  again = s + 5; Chatting.Commands.Teleport.TeleportTo(player, to); }
        if (s > hold) { hold = s + 4; double h = 10.5 - TimeCycle.TimeOfDayHours; if (!dayDone) { h += 48; dayDone = true; } if (Math.Abs(h) > .01) { TimeCycle.GameTimeSpan t = new TimeCycle.GameTimeSpan(); t.Value = TimeSpan.FromHours(h); TimeCycle.AddTime(t); } }
        if (File.Exists("edit.txt")) { string e = ""; try { e = File.ReadAllText("edit.txt"); } catch (IOException) { } string[] q = e.Split(' '); if (e != lastEdit && q.Length == 5) { lastEdit = e; ItemTypes.ItemType k; ItemTypes.TryGetType(q[3], out k); w.WriteLine("edit " + e + " " + ServerManager.TryChangeBlock(new V(int.Parse(q[0]), int.Parse(q[1]), int.Parse(q[2])), k, default(BlockChangeRequestOrigin), ESetBlockFlags.Default)); } }
        if (File.Exists("many.txt") && s > many) { string[] ls = File.ReadAllLines("many.txt"); int ok = 0; string bad = ""; foreach (string l in ls) { string[] q = l.Split(' '); ItemTypes.ItemType k; if (!ItemTypes.TryGetType(q[3], out k)) { if (!bad.Contains(q[3])) bad += q[3] + " "; continue; } EServerChangeBlockResult r = ServerManager.TryChangeBlock(new V(int.Parse(q[0]), int.Parse(q[1]), int.Parse(q[2])), k, default(BlockChangeRequestOrigin), ESetBlockFlags.Default); if (r == EServerChangeBlockResult.Success) ok++; else if (!bad.Contains(r.ToString())) bad += r + " "; } w.WriteLine("many " + ok + " of " + ls.Length + " bad " + bad); tries++; if (ok * 2 > ls.Length || tries > 8) { File.Delete("many.txt"); tries = 0; } many = s + 5; }
        if (File.Exists("client_done")) { w.WriteLine("hour " + TimeCycle.TimeOfDayHours); w.WriteLine("DONE"); step = -1; }
      }
    } catch (Exception x) { w.WriteLine("EXCEPTION " + x); step = -1; }
  }
}
