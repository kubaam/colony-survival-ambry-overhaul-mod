using System; using System.IO; using System.Linq; using System.Reflection; using System.Collections; using System.Collections.Generic; using ModLoaderInterfaces; using Pipliz; using UnityEngine; using NPC; using Jobs; using Science;
using V = Pipliz.Vector3Int;
public class AmbryProbe : IOnUpdate, IOnNPCCraftedRecipe {
  Dictionary<string,string> crafted = new Dictionary<string,string>();
  [ModLoader.ModCallback("ambryprobe.craft")]
  public void OnNPCCraftedRecipe(IJob job, Recipes.Recipe recipe, List<Recipes.RecipeResult> results) { string k = recipe.Name; if (k.StartsWith("ambry.") && !crafted.ContainsKey(k)) crafted[k] = c.Elapsed.TotalSeconds.ToString("0") + " s, " + results.Count + " result(s)"; }
  System.Diagnostics.Stopwatch c = System.Diagnostics.Stopwatch.StartNew(); int step; StreamWriter w; double next; Players.Player player; ColonyGroup group; Colony colony; Dictionary<string,int> start = new Dictionary<string,int>();
  static readonly string[] Shops = { "bakehouse", "brewery", "herbalisttable", "clockbench" }, Jobs_ = { "baker", "brewer", "herbalist", "clockmaker" }, Goods = { "barleybread", "sandwich", "fruitcake", "barleybeer", "berrywine", "healingsalve", "smokeherbs", "herbaltea", "smokebrazier", "clockwork", "pocketwatch", "ballista", "grandclock" };
  ItemTypes.ItemType T_(string n) { ItemTypes.ItemType t; return ItemTypes.TryGetType(n, out t) ? t : null; }
  int Have(string n) { return group.Stockpile.AmountContained(T_("ambry" + n).ItemIndex); }
  [ModLoader.ModCallback("ambryprobe.update")]
  public void OnUpdate() {
    if (step < 0) return; if (w == null) { if (c.ElapsedMilliseconds < 8000) return; w = new StreamWriter("probe.txt"); }
    try { Step(); } catch (Exception e) { w.WriteLine("EXCEPTION " + e); w.Flush(); step = -1; }
  }
  void Report(string when) {
    w.WriteLine("-- " + when);
    foreach (string j in Jobs_) { NPCBase n = colony.Followers.FirstOrDefault(x => x.Job != null && x.Job.NPCType.Equals(NPCType.GetByKeyNameOrDefault("pipliz." + j))); w.WriteLine("job " + j + ": " + (n == null ? "nobody" : "taken, at " + n.Position)); }
  }
  void Step() {
    double s = c.Elapsed.TotalSeconds;
    if (step == 0) {
      foreach (Players.Player p in Players.ConnectedPlayers) player = p; if (player == null) return;
      w.WriteLine("player joined after " + s.ToString("0") + " s"); w.Flush(); step = 1; next = s + 12; return;
    }
    if (step == 1 && s > next) {
      Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (e.MoveNext()) if (colony == null || e.Current.Followers.Count > colony.Followers.Count) colony = e.Current; group = colony.ColonyGroup;
      player.ActiveColony = colony;                                 // the test player owns nothing in a copied world
      foreach (string k in "baking brewing herbalism clockmaking".Split(' ')) { IResearchable r; ServerManager.ScienceManager.TryGetResearch("ambry." + k, out r); group.ScienceData.CompleteReseach(r, default(EResearchCompletionReason), false, null); }
      foreach (string n in "barley potflour firewood berry bread cookedmeat cabbage potwater potempty alkanet hollyhock wolfsbane straw charcoal copperingot stonerubble brassparts glasspiece goldingot planks crossbow ironwrought".Split(' ')) group.Stockpile.Add(T_(n).ItemIndex, 2000);
      foreach (string g in Goods) start[g] = Have(g);
      V b = colony.Banners[0].Position; int placed = 0; string[] all = Shops.Concat(new[] { "ballista", "teslacoil", "smokebrazier", "tavern", "noticeboard", "grandclock" }).ToArray();
      for (int d = 2; d < 40 && placed < all.Length; d += 3) for (int q = 0; q < 8 && placed < all.Length; q++) for (int y = -3; y < 4; y++) {
        V at = b.Add((int)(d * Mathf.Cos(q * .785f)), y, (int)(d * Mathf.Sin(q * .785f))); bool ok, a, bb; ItemTypes.ItemType t;
        if (World.TryGetTypeAt(at, out t) && t.Name == "air" && AI.PathingManager.TryCanStandAt(at, out ok) && ok && AI.PathingManager.TryCanStandAt(at.Add(1, 0, 0), out a) && a && AI.PathingManager.TryCanStandAt(at.Add(-1, 0, 0), out bb) && bb) { w.WriteLine("  " + all[placed] + " " + at + " " + ServerManager.TryChangeBlock(at, T_("ambry" + all[placed] + "x+"), new BlockChangeRequestOrigin(colony, null), ESetBlockFlags.Default)); placed++; break; } }
      w.WriteLine("placed " + placed + ", unemployed " + colony.Followers.Count(n => n.Job == null) + " of " + colony.Followers.Count); Colony ac; w.WriteLine("player resolves to colony: " + (new BlockChangeRequestOrigin(player).TryResolveToColony(out ac) ? ac.Followers.Count + " people" : "none") + ", auto recruit " + colony.JobFinder.AutoRecruit); w.Flush(); step = 2; next = s + 15; return;
    }
    if (step == 2 && s > next) {
      Assembly m = AppDomain.CurrentDomain.GetAssemblies().First(x => x.GetType("AmbryColonists.Chronicle") != null); m.GetType("AmbryColonists.Chronicle").GetMethod("Show").Invoke(null, new object[] { player }); w.WriteLine("notice board popup sent"); w.Flush(); Report("without a headcount"); foreach (string j in Jobs_) colony.JobFinder.SetConfig(NPCType.GetByKeyNameOrDefault("pipliz." + j), 1); w.Flush(); step = 3; next = s + 75; return;
    }
    if (step == 3 && (s > next + 80 || new[] { ".baker.", ".brewer.", ".herbalist.", ".clockmaker." }.All(j => crafted.Keys.Any(k => k.Contains(j))))) {
      foreach (KeyValuePair<string,string> p in crafted) w.WriteLine("crafted " + p.Key + " at " + p.Value);
      Report("75 s after setting headcount 1");
      foreach (string g in Goods) w.WriteLine("  made " + g + ": " + (Have(g) - start[g]));
      w.WriteLine("players online " + Players.ConnectedPlayers.Count()); w.WriteLine("DONE"); w.Flush(); step = -1;
    }
  }
}
