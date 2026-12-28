using System; using System.IO; using System.Linq; using System.Collections.Generic; using ModLoaderInterfaces; using Pipliz; using UnityEngine; using V = Pipliz.Vector3Int;
/// <summary>Builds a stage of grass in the air from scene.txt ("type x z" per line) and tells PhotoClient.cs where to stand (shot.txt).</summary>
public class AmbryProbe : IOnUpdate {
  System.Diagnostics.Stopwatch c = System.Diagnostics.Stopwatch.StartNew(); int step; double next, again; StreamWriter w; Players.Player player; V o;
  bool Put(V at, string n) { ItemTypes.ItemType t; if (!ItemTypes.TryGetType(n, out t)) { w.WriteLine("FAIL no type " + n); return false; } string r = ServerManager.TryChangeBlock(at, t, default(BlockChangeRequestOrigin), ESetBlockFlags.Default).ToString(); if (r != "Success") w.WriteLine("  " + n + " " + at + " " + r); return true; }
  [ModLoader.ModCallback("ambryprobe.update")]
  public void OnUpdate() {
    if (step < 0) return; double s = c.Elapsed.TotalSeconds; if (w == null) { if (s < 8) return; w = new StreamWriter("probe.txt"); File.Delete("shot.txt"); File.Delete("shots_done"); File.Delete("in_world"); }
    try {
      if (step == 25 && s > again && s < next - 8) { again = s + 4; Chatting.Commands.Teleport.TeleportTo(player, o.Add(0, 0, -6).Vector); }   // the first one may still come too early
      if (step == 0) { foreach (Players.Player p in Players.ConnectedPlayers) player = p; if (player == null) return; step = 1; next = s + 10; }
      else if (step == 1 && s > next) {
        Colony colony = null; Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (e.MoveNext()) if (colony == null || e.Current.Followers.Count > colony.Followers.Count) colony = e.Current; o = colony.Banners[0].Position.Add(0, 12, 0);
        TimeCycle.GameTimeSpan t = new TimeCycle.GameTimeSpan(); t.Value = TimeSpan.FromHours((34.5 - TimeCycle.TimeOfDayHours) % 24); TimeCycle.AddTime(t);
        for (int x = -7; x <= 7; x++) for (int z = -7; z <= 7; z++) Put(o.Add(x, -1, z), "grassmid");
        foreach (string line in File.ReadAllLines("scene.txt")) { string[] q = line.Split(' '); if (q.Length >= 3) Put(o.Add(int.Parse(q[1]), q.Length > 3 ? int.Parse(q[3]) : 0, int.Parse(q[2])), q[0]); }
        step = 2; next = s + 300;
      }
      else if (step == 2 && (File.Exists("in_world") || s > next)) { Chatting.Commands.Teleport.TeleportTo(player, o.Add(0, 0, -6).Vector); step = 25; next = s + 25; }   // a client still loading drops the teleport, and models are drawn only around the player
      else if (step == 25 && s > next) { File.WriteAllLines("shot.tmp", new[] { o.x + " " + o.y + " " + o.z }.Concat(File.ReadAllLines("cams.txt")).ToArray()); File.Move("shot.tmp", "shot.txt"); step = 3; next = s + 60; }
      else if (step == 3 && (File.Exists("shots_done") || s > next)) { w.WriteLine(File.Exists("shots_done") ? "ok   photos" : "FAIL no photos"); File.Delete("shots_done"); w.WriteLine("DONE"); w.Flush(); step = -1; }
    } catch (Exception x) { w.WriteLine("EXCEPTION " + x); w.Flush(); step = -1; }
  }
}
