using System; using System.IO; using System.Linq; using System.Collections.Generic; using ModLoaderInterfaces; using Pipliz; using UnityEngine; using Jobs; using NPC; using Monsters; using Science; using V = Pipliz.Vector3Int;
/// <summary>Builds a stage of grass in the air from scene.txt ("type x z" per line) and tells PhotoClient.cs where to stand (shot.txt).
/// Lines "visit NPCTYPE cams.txt [kill|shoot]" go to a colonist at that work in the colony, one after the other, and take the pictures of that file there; with "kill" everybody of that job around falls while the first picture is taken, with "shoot" monsters that cannot die stand in front of a guard.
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
  string[] visits = new string[0]; int visit = -1; double visitTill, killAt = -1;
  /// <summary>Puts the player beside a colonist who works in this job; false when nobody does.</summary>
  bool Visit(Colony colony, string type) {
    NPCBase found = null; foreach (NPCBase n in colony.Followers) if (n.IsValid && n.NPCType.Equals(NPCType.GetByKeyNameOrDefault(type)) && (n.Job is GuardJobInstance || n.ActiveGoal is GoalJob && n.Position == ((GoalJob)n.ActiveGoal).jobGoalLocationStanding)) { found = n; break; }
    if (found == null) return false; o = found.Position; spot = o; bool ok; float best = 99;
    for (int x = -5; x <= 5; x++) for (int z = -5; z <= 5; z++) for (int y = -1; y <= 1; y++) { V at = o.Add(x, y, z); float d = new Vector2(x, z).magnitude; if (d > 2.5 && d < best && AI.PathingManager.TryCanStandAt(at, out ok) && ok) { best = d; spot = at; } }
    w.WriteLine("ok   " + type + " at " + o + ", player at " + spot); w.Flush(); return true;
  }
  /// <summary>"place BLOCK NPCTYPE N": work places in the open near the banner for jobs the colony does not have.</summary>
  void Place(Colony colony, string[] q) {
    int left = int.Parse(q[3]); V b = colony.Banners[0].Position; ItemTypes.ItemType t, above; ItemTypes.TryGetType(q[1], out t); if (t == null) { w.WriteLine("FAIL no block " + q[1]); return; } bool ok;
    for (int r = 4; r < 40 && left > 0; r++) for (int x = -r; x <= r && left > 0; x++) for (int z = -r; z <= r && left > 0; z++) { if (System.Math.Max(System.Math.Abs(x), System.Math.Abs(z)) != r) continue; for (int y = 4; y >= -4; y--) {
      V at = b.Add(x, y, z); bool free = true; for (int i = -2; i <= 2 && free; i++) for (int k = -2; k <= 2 && free; k++) free = AI.PathingManager.TryCanStandAt(at.Add(i, 0, k), out ok) && ok; for (int h = 0; h < 12 && free; h++) free = World.TryGetTypeAt(at.Add(0, h, 0), out above) && above.Name == "air";
      if (!free) continue; w.WriteLine("  " + q[1] + " " + at + " " + ServerManager.TryChangeBlock(at, t, new BlockChangeRequestOrigin(colony, null), ESetBlockFlags.Default)); left--; break; } }
    colony.JobFinder.SetConfig(NPCType.GetByKeyNameOrDefault(q[2]), int.Parse(q[3])); w.Flush();
  }
  void Targets(Colony colony) {
    bool ok; int left = 2; for (int d = 6; d < 11 && left > 0; d++) for (int q = 0; q < 8 && left > 0; q++) { V at = o.Add((int)(d * Mathf.Cos(q * .785f)), 0, (int)(d * Mathf.Sin(q * .785f))); if (!AI.PathingManager.TryCanStandAt(at, out ok) || !ok) continue; AI.Path path = AI.Path.Get(); path.Initialize(at, colony.Banners[0].Position); path.pathPrecise.Add(at); path.pathPrecise.Add(colony.Banners[0].Position); ((MonsterSpawner)MonsterTracker.MonsterSpawner).SpawnZombie(MonsterSpawner.Monster1500, path, colony); left--; }
    shooting = true; w.WriteLine("targets " + (2 - left)); w.Flush();
  }
  bool shooting;
  Colony Biggest() { Colony colony = null; Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (e.MoveNext()) if (colony == null || e.Current.Followers.Count > colony.Followers.Count) colony = e.Current; return colony; }
  [ModLoader.ModCallback("ambryprobe.update")]
  public void OnUpdate() {
    if (step < 0) return; double s = c.Elapsed.TotalSeconds; if (w == null) { if (s < 8) return; w = new StreamWriter("probe.txt"); File.Delete("shot.txt"); File.Delete("shots_done"); File.Delete("in_world"); }
    try {
      if (shooting) foreach (IMonster m in MonsterTracker.GetAllMonstersByID().Select(k => k.Value).Where(k => k != null && k.IsValid).ToList()) { m.CurrentHealth = m.TotalHealth; Zombie z = m as Zombie; if (z != null) z.SetSpeed(.01f); }
      if (step == 25 && s > again && s < next - 8) { again = s + 4; Chatting.Commands.Teleport.TeleportTo(player, spot.Vector); }   // the first one may still come too early
      if (step == 0) { foreach (Players.Player p in Players.ConnectedPlayers) player = p; if (player == null) return; step = 1; next = s + 10; }
      else if (step == 1 && s > next) {
        Colony colony = null; Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (e.MoveNext()) if (colony == null || e.Current.Followers.Count > colony.Followers.Count) colony = e.Current; o = colony.Banners[0].Position.Add(0, 12, 0);
        string crew = File.ReadAllLines("scene.txt").FirstOrDefault(k => k.StartsWith("crew ")); double hour = crew != null && crew.Split(' ').Length > 3 ? double.Parse(crew.Split(' ')[3], System.Globalization.CultureInfo.InvariantCulture) : 10.5; TimeCycle.GameTimeSpan t = new TimeCycle.GameTimeSpan(); t.Value = TimeSpan.FromHours((24 + hour - TimeCycle.TimeOfDayHours) % 24); TimeCycle.AddTime(t);
        visits = File.ReadAllLines("scene.txt").Where(k => k.StartsWith("visit ")).ToArray();
        if (visits.Length > 0) { w.WriteLine("workers: " + string.Join(", ", colony.Followers.Where(n => n.IsValid).GroupBy(n => NPCType.NPCTypes[n.NPCType].KeyName).Select(g => g.Key + " " + g.Count()).ToArray())); foreach (string k in File.ReadAllLines("scene.txt").Where(k => k.StartsWith("place "))) Place(colony, k.Split(' ')); w.Flush(); visit = 0; visitTill = s + 240; step = 5; next = s + 5; return; }
        spot = o.Add(0, 0, -6); if (crew != null) { Field(colony, crew.Split(' ')); step = 2; next = s + 300; return; }
        for (int x = -7; x <= 7; x++) for (int z = -7; z <= 7; z++) Put(o.Add(x, -1, z), "grassmid");
        foreach (string line in File.ReadAllLines("scene.txt")) { string[] q = line.Split(' '); if (q.Length >= 3) Put(o.Add(int.Parse(q[1]), q.Length > 3 ? int.Parse(q[3]) : 0, int.Parse(q[2])), q[0]); }
        step = 2; next = s + 300;
      }
      else if (step == 2 && (File.Exists("in_world") || s > next)) { Chatting.Commands.Teleport.TeleportTo(player, spot.Vector); step = 25; next = s + 25; }   // a client still loading drops the teleport, and models are drawn only around the player
      else if (step == 5 && s > next && (File.Exists("in_world") || s > 300)) {
        next = s + 1; string[] q = visits[visit].Split(' '); if (Visit(Biggest(), q[1])) { File.Copy(q[2], "cams.txt", true); Chatting.Commands.Teleport.TeleportTo(player, spot.Vector); step = 25; next = s + 14; again = s; if (q.Length > 3 && q[3] == "shoot") Targets(Biggest()); return; }
        if (s > visitTill) { w.WriteLine("FAIL nobody works as " + q[1]); visit++; visitTill = s + 60; if (visit >= visits.Length) { w.WriteLine("DONE"); w.Flush(); step = -1; } }
      }
      else if (step == 25 && s > next) { File.WriteAllLines("shot.tmp", new[] { o.x + " " + o.y + " " + o.z }.Concat(File.ReadAllLines("cams.txt")).ToArray()); File.Move("shot.tmp", "shot.txt"); step = 3; next = s + 420; if (visits.Length > 0 && visits[visit].EndsWith(" kill")) killAt = s + 2.5; }
      else if (step == 3 && killAt > 0 && s > killAt) { killAt = -1; NPCType kind = NPCType.GetByKeyNameOrDefault(visits[visit].Split(' ')[1]); List<NPCBase> doomed = Biggest().Followers.Where(n => n.IsValid && n.NPCType.Equals(kind) && (n.Position - o).Vector.magnitude < 12).ToList(); foreach (NPCBase n in doomed) n.OnDeath(null); w.WriteLine("killed " + doomed.Count); w.Flush(); }
      else if (step == 3 && (File.Exists("shots_done") || s > next)) { w.WriteLine(File.Exists("shots_done") ? "ok   photos" : "FAIL no photos"); File.Delete("shots_done"); File.Delete("shot.txt"); if (visits.Length > 0 && ++visit < visits.Length) { visitTill = s + 60; step = 5; next = s + 1; return; } w.WriteLine("DONE"); w.Flush(); step = -1; }
    } catch (Exception x) { w.WriteLine("EXCEPTION " + x); w.Flush(); step = -1; }
  }
}
