using System; using System.IO; using System.Linq; using System.Collections.Generic; using ModLoaderInterfaces; using Pipliz; using UnityEngine; using Jobs; using NPC; using Science; using V = Pipliz.Vector3Int;
/// <summary>Builds a stage of grass in the air from scene.txt ("type x z" per line) and tells PhotoClient.cs where to stand (shot.txt).
/// A line "crew AREA NPCTYPE [HOUR]" instead lays a field of that kind where the colony's nearest living field is and takes the pictures around it, for cameras that follow a colonist.</summary>
public class AmbryProbe : IOnUpdate {
  System.Diagnostics.Stopwatch c = System.Diagnostics.Stopwatch.StartNew(); int step; double next, again; StreamWriter w; Players.Player player; V o, spot;
  bool Put(V at, string n) { ItemTypes.ItemType t; if (!ItemTypes.TryGetType(n, out t)) { w.WriteLine("FAIL no type " + n); return false; } string r = ServerManager.TryChangeBlock(at, t, default(BlockChangeRequestOrigin), ESetBlockFlags.Default).ToString(); if (r != "Success") w.WriteLine("  " + n + " " + at + " " + r); return true; }
  bool Crop(IAreaJob j) { ItemTypes.ItemType t; for (int x = j.Minimum.x; x <= j.Maximum.x; x++) for (int y = j.Minimum.y; y <= j.Maximum.y; y++) for (int z = j.Minimum.z; z <= j.Maximum.z; z++) if (World.TryGetTypeAt(new V(x, y, z), out t) && t.Name.Contains("stage")) return true; return false; }
  void Field(Colony colony, string[] q) {
    foreach (string k in "hempstrains hempgrow hemprosin hempbreeding".Split(' ')) { IResearchable r; if (ServerManager.ScienceManager.TryGetResearch("ambry." + k, out r)) colony.ColonyGroup.ScienceData.CompleteReseach(r, default(EResearchCompletionReason), false, null); }
    IAreaJob old = AreaJobTracker.jobsByColony[colony].Where(j => j is FarmAreaJob && j.NPC != null && Crop(j)).OrderBy(j => (j.Minimum - colony.Banners[0].Position).Vector.magnitude).First(); V lo = old.Minimum, hi = old.Maximum; ItemTypes.ItemType t;
    AreaJobTracker.RemoveJob(old); for (int x = lo.x; x <= hi.x; x++) for (int y = lo.y; y <= hi.y; y++) for (int z = lo.z; z <= hi.z; z++) if (World.TryGetTypeAt(new V(x, y, z), out t) && t.Name.Contains("stage")) Put(new V(x, y, z), "air");
    IAreaJob field = AreaJobTracker.CreateNewAreaJob(q[1], colony, lo, hi); colony.JobFinder.SetConfig(NPCType.GetByKeyNameOrDefault(q[2]), 20); o = new V((lo.x + hi.x) / 2, lo.y, (lo.z + hi.z) / 2); spot = o; bool ok; float best = 99;
    for (int x = -9; x <= 9; x++) for (int z = -9; z <= 9; z++) for (int y = -2; y <= 3; y++) { V at = o.Add(x, y, z); float d = new Vector2(x, z).magnitude; if (d > 6 && d < best && AI.PathingManager.TryCanStandAt(at, out ok) && ok) { best = d; spot = at; } }
    w.WriteLine((field != null ? "ok   " : "FAIL ") + q[1] + " " + lo + " " + hi + ", player at " + spot + ", hour " + TimeCycle.TimeOfDayHours.ToString("0.0")); w.Flush();
  }
  [ModLoader.ModCallback("ambryprobe.update")]
  public void OnUpdate() {
    if (step < 0) return; double s = c.Elapsed.TotalSeconds; if (w == null) { if (s < 8) return; w = new StreamWriter("probe.txt"); File.Delete("shot.txt"); File.Delete("shots_done"); File.Delete("in_world"); }
    try {
      if (step == 25 && s > again && s < next - 8) { again = s + 4; Chatting.Commands.Teleport.TeleportTo(player, spot.Vector); }   // the first one may still come too early
      if (step == 0) { foreach (Players.Player p in Players.ConnectedPlayers) player = p; if (player == null) return; step = 1; next = s + 10; }
      else if (step == 1 && s > next) {
        Colony colony = null; Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (e.MoveNext()) if (colony == null || e.Current.Followers.Count > colony.Followers.Count) colony = e.Current; o = colony.Banners[0].Position.Add(0, 12, 0);
        string crew = File.ReadAllLines("scene.txt").FirstOrDefault(k => k.StartsWith("crew ")); double hour = crew != null && crew.Split(' ').Length > 3 ? double.Parse(crew.Split(' ')[3], System.Globalization.CultureInfo.InvariantCulture) : 10.5; TimeCycle.GameTimeSpan t = new TimeCycle.GameTimeSpan(); t.Value = TimeSpan.FromHours((24 + hour - TimeCycle.TimeOfDayHours) % 24); TimeCycle.AddTime(t);
        spot = o.Add(0, 0, -6); if (crew != null) { Field(colony, crew.Split(' ')); step = 2; next = s + 300; return; }
        for (int x = -7; x <= 7; x++) for (int z = -7; z <= 7; z++) Put(o.Add(x, -1, z), "grassmid");
        foreach (string line in File.ReadAllLines("scene.txt")) { string[] q = line.Split(' '); if (q.Length >= 3) Put(o.Add(int.Parse(q[1]), q.Length > 3 ? int.Parse(q[3]) : 0, int.Parse(q[2])), q[0]); }
        step = 2; next = s + 300;
      }
      else if (step == 2 && (File.Exists("in_world") || s > next)) { Chatting.Commands.Teleport.TeleportTo(player, spot.Vector); step = 25; next = s + 25; }   // a client still loading drops the teleport, and models are drawn only around the player
      else if (step == 25 && s > next) { File.WriteAllLines("shot.tmp", new[] { o.x + " " + o.y + " " + o.z }.Concat(File.ReadAllLines("cams.txt")).ToArray()); File.Move("shot.tmp", "shot.txt"); step = 3; next = s + 420; }
      else if (step == 3 && (File.Exists("shots_done") || s > next)) { w.WriteLine(File.Exists("shots_done") ? "ok   photos" : "FAIL no photos"); File.Delete("shots_done"); w.WriteLine("DONE"); w.Flush(); step = -1; }
    } catch (Exception x) { w.WriteLine("EXCEPTION " + x); w.Flush(); step = -1; }
  }
}
