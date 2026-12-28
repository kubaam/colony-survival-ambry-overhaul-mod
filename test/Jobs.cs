using System; using System.IO; using System.Linq; using System.Collections.Generic; using ModLoaderInterfaces; using Pipliz; using UnityEngine; using Jobs; using NPC; using Monsters; using Science; using Newtonsoft.Json.Linq; using V = Pipliz.Vector3Int;
/// <summary>Photographs people at work, several jobs in one run, with PhotoClient.cs in the client of the test copy (photo.sh). scene.txt, one job per line:
///   block BLOCK NPCTYPE   a work place on the cleared berry fields      guard BLOCK NPCTYPE   the same with monsters that cannot die in front of it
///   desk BLOCK NPCTYPE    a work place with bookcases beside it
///   farm AREA NPCTYPE     a small field there                            build - NPCTYPE       a builder with a hole to dig
///   more BLOCK NPCTYPE    another work place or field of a job, without pictures
///   find - NPCTYPE        somebody who already works in the colony       sleep - NPCTYPE       somebody in bed at night
/// cams.txt holds the cameras of every job in the words of PhotoClient.cs; NAME, WHO, WOMAN and MAN are filled in.</summary>
public class AmbryProbe : IOnUpdate {
  sealed class Task { public string Kind, Block, Npc; public V At; public bool Placed; }
  System.Diagnostics.Stopwatch c = System.Diagnostics.Stopwatch.StartNew(); int step, now; double next, till, aim; int most; StreamWriter w; Players.Player player; Colony colony; List<Task> tasks = new List<Task>(); List<V> cells = new List<V>(); V stood = new V(0, -999, 0); bool night;
  static ItemTypes.ItemType T_(string n) { ItemTypes.ItemType t; return ItemTypes.TryGetType(n, out t) ? t : null; }
  static NPCType N_(string n) { return NPCType.GetByKeyNameOrDefault("pipliz." + n); }
  string Put(V at, string n) { ItemTypes.ItemType t = T_(n); return t == null ? "no type " + n : ServerManager.TryChangeBlock(at, t, new BlockChangeRequestOrigin(colony, null), ESetBlockFlags.Default).ToString(); }
  static bool Free(V at) { bool ok; return AI.PathingManager.TryCanStandAt(at, out ok) && ok; }
  const int R = 17;
  void Say(string s) { w.WriteLine(s); w.Flush(); }
  void Hour(double hour) { TimeCycle.GameTimeSpan t = new TimeCycle.GameTimeSpan(); t.Value = TimeSpan.FromHours((24 + hour - TimeCycle.TimeOfDayHours) % 24); TimeCycle.AddTime(t); }
  /// <summary>Removes the berry fields around their densest place, levels the ground there and lists cells with two free cells on every side, five apart.</summary>
  void Stage() {
    List<IAreaJob> berries = AreaJobTracker.jobsByColony[colony].Where(j => j.Definition.Identifier == "pipliz.berryfarm").ToList(); Func<IAreaJob, V> middle = j => new V((j.Minimum.x + j.Maximum.x) / 2, j.Minimum.y, (j.Minimum.z + j.Maximum.z) / 2);
    V o = middle(berries.OrderByDescending(a => berries.Count(b => (middle(a) - middle(b)).Vector.magnitude < 16)).First()); int gone = 0;
    foreach (IAreaJob j in berries) { if ((middle(j) - o).Vector.magnitude > 26) continue; V lo = j.Minimum, hi = j.Maximum; AreaJobTracker.RemoveJob(j); gone++; for (int x = lo.x; x <= hi.x; x++) for (int y = lo.y; y <= hi.y + 1; y++) for (int z = lo.z; z <= hi.z; z++) { ItemTypes.ItemType t; if (World.TryGetTypeAt(new V(x, y, z), out t) && t.Name.Contains("berrybush")) Put(new V(x, y, z), "air"); } }
    for (int x = -R; x <= R; x++) for (int z = -R; z <= R; z++) { ItemTypes.ItemType t; for (int y = 0; y < 5; y++) if (World.TryGetTypeAt(o.Add(x, y, z), out t) && t.Name != "air") Put(o.Add(x, y, z), "air"); if (World.TryGetTypeAt(o.Add(x, -1, z), out t) && t.Name != "grassmid") Put(o.Add(x, -1, z), "grassmid"); }
    List<V> open = new List<V>(); for (int x = -R; x <= R; x++) for (int z = -R; z <= R; z++) { V at = o.Add(x, 0, z); bool ok = true; for (int i = -2; i <= 2 && ok; i++) for (int k = -2; k <= 2 && ok; k++) ok = Free(at.Add(i, 0, k)); if (ok) open.Add(at); }
    foreach (V at in open.OrderBy(q => (q - o).Vector.magnitude)) if (cells.All(q => System.Math.Max(System.Math.Abs(q.x - at.x), System.Math.Abs(q.z - at.z)) >= 5)) cells.Add(at);
    Say("stage at " + o + ", " + gone + " berry fields removed, " + cells.Count + " places");
  }
  void Prepare(Task t) {
    NPCType kind = N_(t.Npc); if (t.Kind == "find" || t.Kind == "sleep") { t.Placed = true; return; } if (cells.Count == 0) { Say("FAIL " + t.Npc + " no room"); return; }
    V at = cells[0]; cells.RemoveAt(0); t.At = at; string done;
    if (t.Kind == "farm" || t.Kind == "more" && t.Block.Contains(".")) { IAreaJob f = AreaJobTracker.CreateNewAreaJob(t.Block, colony, at.Add(-1, 0, -1), at.Add(1, 0, 1)); done = f == null ? "refused" : "field"; t.Placed = f != null; }
    else if (t.Kind == "build") { done = Put(at.Add(1, 0, 0), "constructionjobx+"); JObject a = new JObject(); a["constructionType"] = "pipliz.digger"; IAreaJob f = AreaJobTracker.CreateNewAreaJob("pipliz.constructionarea", a, colony, at.Add(-2, -9, -2), at.Add(0, -1, 2)); done += f == null ? ", area refused" : ", area"; t.Placed = f != null; }
    else { if (t.Kind == "desk") foreach (int side in new[] { -2, 2 }) Put(at.Add(-2, 0, side), "bookcasefilledx+"); done = Put(at, t.Block); t.Placed = done == "Success"; }
    colony.JobFinder.SetConfig(kind, System.Math.Max(3, colony.Followers.Count(n => n.IsValid && n.NPCType.Equals(kind)) + tasks.Count(q => q.Npc == t.Npc))); Say((t.Placed ? "  " : "FAIL ") + t.Npc + " " + t.Block + " " + at + " " + done);
  }
  NPCBase Worker(Task t, bool anywhere) {
    NPCType kind = N_(t.Npc); IEnumerable<NPCBase> all = colony.Followers.Where(n => n.IsValid && n.NPCType.Equals(kind)); if (t.Kind == "sleep") return all.FirstOrDefault(n => n.ActiveGoal != null && (n.ActiveGoal.GetType().Name.Contains("Sleep") || n.ActiveGoal.GetType().Name.Contains("Bed")));
    all = all.Where(n => n.Job is GuardJobInstance ? n.Position == ((GuardJobInstance)n.Job).Position || (n.Position - ((GuardJobInstance)n.Job).Position).Vector.magnitude < 3f : n.ActiveGoal is GoalJob && n.Position == ((GoalJob)n.ActiveGoal).jobGoalLocationStanding);
    return t.Kind == "find" || anywhere ? all.FirstOrDefault() : all.OrderBy(n => (n.Position - t.At).Vector.magnitude).FirstOrDefault(n => (n.Position - t.At).Vector.magnitude < 6);
  }
  void Targets(V o) { int left = 2; for (int d = 5; d < 10 && left > 0; d++) for (int q = 0; q < 8 && left > 0; q++) { V at = o.Add((int)(d * Mathf.Cos(q * .785f)), 0, (int)(d * Mathf.Sin(q * .785f))); if (!Free(at)) continue; AI.Path path = AI.Path.Get(); V near = at.Add(System.Math.Sign(o.x - at.x), 0, System.Math.Sign(o.z - at.z)); path.Initialize(at, near); path.pathPrecise.Add(at); path.pathPrecise.Add(near); ((MonsterSpawner)MonsterTracker.MonsterSpawner).SpawnZombie(MonsterSpawner.Monster1500, path, colony); left--; } }
  static IEnumerable<IMonster> Beasts() { return MonsterTracker.GetAllMonstersByID().Select(k => k.Value).Where(k => k != null && k.IsValid).ToList(); }
  [ModLoader.ModCallback("ambryprobe.update")]
  public void OnUpdate() {
    if (step < 0) return; double s = c.Elapsed.TotalSeconds; if (w == null) { if (s < 8) return; w = new StreamWriter("probe.txt"); foreach (string f in "shot.txt shots_done in_world".Split(' ')) File.Delete(f); }
    try {
      foreach (IMonster m in Beasts()) { m.CurrentHealth = m.TotalHealth; Zombie z = m as Zombie; if (z != null) z.SetSpeed(.01f); }
      if (colony != null && !night && (TimeCycle.TimeOfDayHours > 14 || TimeCycle.TimeOfDayHours < 9)) Hour(10);
      if (step == 0) { foreach (Players.Player p in Players.ConnectedPlayers) player = p; if (player == null) return; step = 1; next = s + 3; }
      else if (step == 1 && s > next) {
        Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (e.MoveNext()) if (colony == null || e.Current.Followers.Count > colony.Followers.Count) colony = e.Current;
        foreach (string line in File.ReadAllLines("scene.txt")) { string[] q = line.Split(' '); if (q.Length == 3) tasks.Add(new Task { Kind = q[0], Block = q[1], Npc = q[2] }); }
        night = tasks.All(t => t.Kind == "sleep" || t.Npc == "guardpoison"); Hour(night ? 23.5 : 10);
        foreach (ItemTypes.ItemType t in ItemTypes._TypeByUShort.Values.Where(k => k.ItemIndex != 0 && k.MaxStackSize > 0).ToList()) colony.ColonyGroup.Stockpile.Add(t.ItemIndex, 400);
        if (tasks.Any(t => t.Kind != "find" && t.Kind != "sleep")) Stage(); foreach (Task t in tasks) Prepare(t); step = 2; next = s + 30;
      }
      else if (step == 2 && s > next && (File.Exists("in_world") || s > 200)) { while (now < tasks.Count && tasks[now].Kind == "more") now++; if (now >= tasks.Count) { Say("DONE"); step = -1; return; } Task t0 = tasks[now]; step = 3; till = s + (now == 0 ? 150 : t0.Kind == "find" ? 100 : 60); }
      else if (step == 3 && s > next) {
        next = s + .5; Task t = tasks[now]; NPCBase n = t.Placed ? Worker(t, s > till - 15) : null;
        if (n == null) { if (t.Placed && s < till) return; Say("FAIL nobody works as " + t.Npc + ", " + colony.Followers.Count(k => k.IsValid && k.NPCType.Equals(N_(t.Npc))) + " have the job" + string.Concat(colony.Followers.Where(k => k.IsValid && k.NPCType.Equals(N_(t.Npc))).Take(3).Select(k => ", at " + k.Position + " " + (k.ActiveGoal == null ? "no goal" : k.ActiveGoal.GetType().Name + (k.ActiveGoal is GoalJob ? " to " + ((GoalJob)k.ActiveGoal).jobGoalLocationStanding : ""))))); now++; step = 2; return; }
        t.At = n.Position; if (t.Kind == "guard") Targets(t.At); bool far = (stood - t.At).Vector.magnitude > 18;
        if (far) { V spot = t.At; float best = 99; for (int x = -6; x <= 6; x++) for (int z = -6; z <= 6; z++) for (int y = -1; y <= 1; y++) { V at = t.At.Add(x, y, z); float d = new Vector2(x, z).magnitude; if (d > 3.5 && d < best && Free(at)) { best = d; spot = at; } } stood = spot; Chatting.Commands.Teleport.TeleportTo(player, spot.Vector); }
        step = 4; next = s + (now == 0 ? 25 : far ? 14 : t.Kind == "guard" ? 7 : 1);
      }
      else if (step == 4 && s > next) { Task t = tasks[now]; File.WriteAllLines("shot.tmp", new[] { t.At.x + " " + t.At.y + " " + t.At.z }.Concat(File.ReadAllLines("cams.txt").Select(k => k.Replace("NAME", t.Npc).Replace("WOMAN", "f1w_" + t.Npc + "|f2w_" + t.Npc).Replace("MAN", "m1w_" + t.Npc + "|m2w_" + t.Npc).Replace("WHO", (t.Kind == "sleep" ? "" : "w_") + t.Npc))).ToArray()); File.Move("shot.tmp", "shot.txt"); step = 5; next = s + 150; }
      else if (step == 5 && tasks[now].Kind == "guard" && s > aim && !File.Exists("shots_done")) { aim = s + 1; int live = Beasts().Count(); most = System.Math.Max(most, live); if (live < 2) Targets(tasks[now].At); }
      else if (step == 5 && (File.Exists("shots_done") || s > next)) { Say((File.Exists("shots_done") ? "ok   " : "FAIL no pictures of ") + tasks[now].Npc + " at " + tasks[now].At + (tasks[now].Kind == "guard" ? ", " + most + " monsters, aims " + colony.Followers.Any(k => k.Position == tasks[now].At && k.Job is GuardJobInstance && ((GuardJobInstance)k.Job).HasTarget) : "")); File.Delete("shots_done"); File.Delete("shot.txt"); foreach (IMonster m in Beasts()) m.OnRagdoll(); now++; step = 2; next = s + .5; }
    } catch (Exception x) { Say("EXCEPTION " + x); step = -1; }
  }
}
