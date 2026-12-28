using System; using System.IO; using System.Linq; using System.Reflection; using System.Collections.Generic; using ModLoaderInterfaces; using Pipliz; using UnityEngine; using NPC; using Jobs; using Science; using NetworkUI; using Newtonsoft.Json.Linq;
using V = Pipliz.Vector3Int;
public class AmbryProbe : IOnUpdate, IOnNPCCraftedRecipe, IOnNPCGathered, IOnConstructCommandTool {
  System.Diagnostics.Stopwatch c = System.Diagnostics.Stopwatch.StartNew(); int step, bad; StreamWriter w; double next; Players.Player player; ColonyGroup group; Colony colony; V lo, hi, box; int buttons; bool jumped; IAreaJob fld; double hour0;
  Dictionary<string,string> crafted = new Dictionary<string,string>(); Dictionary<string,int> gathered = new Dictionary<string,int>();
  void Check(string what, bool ok, object detail) { if (!ok) bad++; w.WriteLine((ok ? "ok   " : "FAIL ") + what + "   [" + detail + "]"); w.Flush(); }
  ItemTypes.ItemType T_(string n) { ItemTypes.ItemType t; return ItemTypes.TryGetType(n, out t) ? t : null; }
  [ModLoader.ModCallback("ambryprobe.craft")] public void OnNPCCraftedRecipe(IJob job, Recipes.Recipe recipe, List<Recipes.RecipeResult> results) { if (recipe.Name.StartsWith("ambry.hempworker") && !crafted.ContainsKey(recipe.Name)) crafted[recipe.Name] = c.Elapsed.TotalSeconds.ToString("0") + " s"; }
  [ModLoader.ModCallback("ambryprobe.gather")] public void OnNPCGathered(IJob job, V at, List<ItemTypes.ItemTypeDrops> results) { IAreaJob f = job as IAreaJob; if (f != null && f.Definition.Identifier == "ambry.northernlights") foreach (ItemTypes.ItemTypeDrops d in results) { string n = ItemTypes.GetType(d.item.Type).Name; int k; gathered.TryGetValue(n, out k); gathered[n] = k + d.Amount; } }
  [ModLoader.ModCallback("ambryprobe.tool", 1000f)] public void OnConstructCommandTool(Players.Player p, NetworkMenu menu, string name) { buttons = menu.Items.Count; }
  bool Growing(IAreaJob j) { ItemTypes.ItemType t; for (int x = j.Minimum.x; x <= j.Maximum.x; x++) for (int y = j.Minimum.y; y <= j.Maximum.y; y++) for (int z = j.Minimum.z; z <= j.Maximum.z; z++) if (World.TryGetTypeAt(new V(x, y, z), out t) && t.Name.Contains("stage")) return true; return false; }
  int Count(string type) { int n = 0; ItemTypes.ItemType t; for (int x = lo.x; x <= hi.x; x++) for (int y = lo.y; y <= hi.y; y++) for (int z = lo.z; z <= hi.z; z++) if (World.TryGetTypeAt(new V(x, y, z), out t) && t.Name == type) n++; return n; }
  [ModLoader.ModCallback("ambryprobe.update")]
  public void OnUpdate() {
    if (step < 0) return; if (w == null) { if (c.ElapsedMilliseconds < 8000) return; w = new StreamWriter("probe.txt"); }
    try { Step(); } catch (Exception e) { w.WriteLine("EXCEPTION " + e); w.Flush(); step = -1; }
  }
  void Diag() {
    Dictionary<string,int> seen = new Dictionary<string,int>(); ItemTypes.ItemType t; for (int x = lo.x; x <= hi.x; x++) for (int z = lo.z; z <= hi.z; z++) for (int y = lo.y - 1; y <= hi.y + 1; y++) if (World.TryGetTypeAt(new V(x, y, z), out t)) { string k = (y - lo.y) + ":" + t.Name; int q; seen.TryGetValue(k, out q); seen[k] = q + 1; }
    NPCBase n = fld.NPC; w.WriteLine("  " + c.Elapsed.TotalSeconds.ToString("0") + " s hour " + TimeCycle.TimeOfDayHours.ToString("0.0") + ": farmer " + (n == null ? "none" : n.Position + " job is field " + (n.Job == fld)) + ", valid " + fld.IsValid + ", shortage " + colony.JobFinder.LaborerShortageCount + ", box " + string.Join(" ", seen.Select(p => p.Value + "x" + p.Key).ToArray())); w.Flush();
  }
  void Step() {
    double s = c.Elapsed.TotalSeconds;
    if (step == 0) { foreach (Players.Player p in Players.ConnectedPlayers) player = p; if (player == null) return; w.WriteLine("player joined after " + s.ToString("0") + " s"); w.Flush(); step = 1; next = s + 12; hour0 = TimeCycle.TotalHours; return; }
    if (step == 1 && TimeCycle.TotalHours < hour0 + .02 && s < 200) { next = s + 3; return; }   // the clock stands still until the client is in the world
    if (step == 1 && s > next) {
      Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (e.MoveNext()) if (colony == null || e.Current.Followers.Count > colony.Followers.Count) colony = e.Current; group = colony.ColonyGroup;
      foreach (string k in "hempstrains hempgrow hemprosin hempbreeding".Split(' ')) { IResearchable r; ServerManager.ScienceManager.TryGetResearch("ambry." + k, out r); group.ScienceData.CompleteReseach(r, default(EResearchCompletionReason), false, null); }
      foreach (string n in "hemp potwater firewood potflour potempty clay stonerubble planks copperingot glasspiece linen coalore ambrynorthernlights ambrywhitewidow ambrycharlottesweb ambryamnesiahaze ambrygorillaglue".Split(' ')) group.Stockpile.Add(T_(n).ItemIndex, 1000);
      double hour = TimeCycle.TimeOfDayHours; TimeCycle.GameTimeSpan t = new TimeCycle.GameTimeSpan(); t.Value = TimeSpan.FromHours((33 - hour) % 24); TimeCycle.AddTime(t);
      // a field whose box holds no crop is dead (the nearest one in the owner's world lies one block underground), so its farmer never comes
      List<IAreaJob> fields = AreaJobTracker.jobsByColony[colony].Where(j => j is FarmAreaJob && j.NPC != null && Growing(j)).ToList(); IAreaJob old = fields.OrderBy(j => (j.Minimum - colony.Banners[0].Position).Vector.magnitude).First(); lo = old.Minimum; hi = old.Maximum; w.WriteLine("  replaces " + old.Definition.Identifier + " " + lo + " " + hi + ", hour " + TimeCycle.TimeOfDayHours);
      AreaJobTracker.RemoveJob(old); for (int x = lo.x; x <= hi.x; x++) for (int y = lo.y; y <= hi.y; y++) for (int z = lo.z; z <= hi.z; z++) { ItemTypes.ItemType there; V at = new V(x, y, z); if (World.TryGetTypeAt(at, out there) && there.Name.Contains("stage")) ServerManager.TryChangeBlock(at, T_("air"), default(BlockChangeRequestOrigin), ESetBlockFlags.Default); }
      IAreaJob field = AreaJobTracker.CreateNewAreaJob("ambry.northernlights", colony, lo, hi); int dry = 0; for (int x = lo.x; x <= hi.x; x++) for (int z = lo.z; z <= hi.z; z++) if (ServerManager.TryChangeBlock(new V(x, lo.y - 1, z), T_((x + z) % 2 == 0 ? "sand" : "snow"), default(BlockChangeRequestOrigin), ESetBlockFlags.Default).ToString() == "Success") dry++; Check("the field lies on sand and snow", dry > 0, dry + " blocks");
      Check("field of a strain can be laid out", field != null, field); fld = field;
      NPCType farmer = NPCType.GetByKeyNameOrDefault("pipliz.hempfarmer"), crafter = NPCType.GetByKeyNameOrDefault("pipliz.hempworker"); colony.JobFinder.SetConfig(farmer, 20); colony.JobFinder.SetConfig(crafter, 1);
      V b = colony.Banners[0].Position; int placed = 0; string[] all = { "hempworkshop", "growbox" };
      for (int d = 2; d < 40 && placed < all.Length; d += 3) for (int q = 0; q < 8 && placed < all.Length; q++) for (int y = -3; y < 4; y++) {
        V at = b.Add((int)(d * Mathf.Cos(q * .785f)), y, (int)(d * Mathf.Sin(q * .785f))); bool ok, a, bb; ItemTypes.ItemType u;
        if (World.TryGetTypeAt(at, out u) && u.Name == "air" && AI.PathingManager.TryCanStandAt(at, out ok) && ok && AI.PathingManager.TryCanStandAt(at.Add(1, 0, 0), out a) && a && AI.PathingManager.TryCanStandAt(at.Add(-1, 0, 0), out bb) && bb) { if (all[placed] == "growbox") box = at; ServerManager.TryChangeBlock(at, T_("ambry" + all[placed] + "x+"), new BlockChangeRequestOrigin(colony, null), ESetBlockFlags.Default); placed++; break; } }
      Check("workshop and grow box placed", placed == 2, placed);
      CommandToolManager.SendMainMenu(player); Check("command tool has the strain row", buttons >= 11, buttons + " items");
      Type H = AppDomain.CurrentDomain.GetAssemblies().Select(x => x.GetType("AmbryColonists.Hemp")).First(x => x != null); object hemp = Activator.CreateInstance(H); ButtonPressCallbackData press = new ButtonPressCallbackData(); press.Player = player; press.ButtonIdentifier = "ambrystrain.menu"; H.GetMethod("OnPlayerPushedNetworkUIButton").Invoke(hemp, new object[] { press });
      Check("choosing a strain starts the area tool", CommandToolManager.TryStartCommandToolSelection(player, "ambry.whitewidow"), ""); BindingFlags All = BindingFlags.NonPublic | BindingFlags.Static; H.GetMethod("Show", All).Invoke(null, new object[] { player, H.GetMethod("BoxAt", All).Invoke(null, new object[] { box }) }); w.WriteLine("  three windows sent to the client"); w.Flush(); step = 2; next = s + 70; return;
    }
    if (step == 2 && !jumped && (Count("ambrynorthernlights1") >= 10 || s > next)) {
      if (Count("ambrynorthernlights1") == 0) Diag(); Check("the farmer plants the strain", Count("ambrynorthernlights1") > 0, Count("ambrynorthernlights1") + " plants"); jumped = true; TimeCycle.GameTimeSpan t = new TimeCycle.GameTimeSpan(); t.Value = TimeSpan.FromHours(11); TimeCycle.AddTime(t); next = s + 45; step = 3; return; }
    if (step == 3 && s > next) { Check("half the time: plants are in leaf", Count("ambrynorthernlights2") > 0, Count("ambrynorthernlights2") + " at hour " + TimeCycle.TimeOfDayHours); TimeCycle.GameTimeSpan t = new TimeCycle.GameTimeSpan(); t.Value = TimeSpan.FromHours(7); TimeCycle.AddTime(t); next = s + 45; step = 5; return; }
    if (step == 5 && s > next) { Check("then the first thin flowers", Count("ambrynorthernlights3") > 0, Count("ambrynorthernlights3") + " at hour " + TimeCycle.TimeOfDayHours); TimeCycle.GameTimeSpan t = new TimeCycle.GameTimeSpan(); t.Value = TimeSpan.FromHours(7); TimeCycle.AddTime(t); next = s + 110; step = 4; return; }   // a plant moves on by one stage at most every 20 to 40 seconds
    if (step == 4 && (s > System.Math.Max(next, 290) || gathered.Count > 0 && s > next - 40 && crafted.Count > 0)) {   // the crafter needs about 230 s from the start to reach the new workshop; run with 400
      w.WriteLine("  still ripe " + Count("ambrynorthernlights4") + " at hour " + TimeCycle.TimeOfDayHours); Check("the farmer harvests flowers", gathered.ContainsKey("ambrynorthernlights"), string.Join(", ", gathered.Select(p => p.Value + "x " + p.Key).ToArray()));
      Check("the hemp crafter works", crafted.Count > 0, string.Join(", ", crafted.Select(p => p.Key + " " + p.Value).ToArray())); Check("player still online", Players.ConnectedPlayers.Any(), ""); w.WriteLine("DONE"); w.Flush(); step = -1;
    }
  }
}
