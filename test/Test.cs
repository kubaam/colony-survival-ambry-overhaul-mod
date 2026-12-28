using System; using System.IO; using System.Linq; using System.Reflection; using System.Collections; using System.Collections.Generic; using ModLoaderInterfaces; using Pipliz; using UnityEngine; using Monsters; using NPC; using Jobs; using Recipes; using Science; using Newtonsoft.Json.Linq;
using V = Pipliz.Vector3Int; using Colony_ = Colony;
public class AmbryProbe : IOnUpdate {
  const BindingFlags All = BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static|BindingFlags.Instance;
  System.Diagnostics.Stopwatch c = System.Diagnostics.Stopwatch.StartNew(); int step; StreamWriter w; int bad;
  Type B, Chr, Var; object inst; ColonyGroup group; Colony colony; V banner;
  void Check(string what, bool ok, object detail) { if (!ok) bad++; w.WriteLine((ok ? "ok   " : "FAIL ") + what + "   [" + detail + "]"); w.Flush(); }
  object Call(string name, params object[] a) { MethodInfo m = B.GetMethod(name, All); return m.Invoke(m.IsStatic ? null : inst, a); }
  IList Buildings() { return (IList)B.GetField("buildings", All).GetValue(null); }
  object Last() { return Buildings()[Buildings().Count - 1]; }
  T F<T>(object o, string n) { return (T)o.GetType().GetField(n, All).GetValue(o); }
  ItemTypes.ItemType T_(string n) { ItemTypes.ItemType t; return ItemTypes.TryGetType(n, out t) ? t : null; }
  int Have(string n) { return group.Stockpile.AmountContained(T_(n).ItemIndex); }
  object Weapon(string k) { return Call("WeaponOf", k); }
  bool Place(string n, V at) { int before = Buildings().Count; ServerManager.TryChangeBlock(at, T_(n), default(BlockChangeRequestOrigin), ESetBlockFlags.Default); return Buildings().Count > before; }
  void Learn(string k) { IResearchable r; ServerManager.ScienceManager.TryGetResearch("ambry." + k, out r); group.ScienceData.CompleteReseach(r, default(EResearchCompletionReason), false, null); }
  List<IMonster> Monsters_() { return MonsterTracker.GetAllMonstersByID().Select(p => p.Value).Where(m => m != null && m.IsValid).ToList(); }
  V Air(V p) { for (int y = 0; y < 30; y++) { ItemTypes.ItemType t; if (World.TryGetTypeAt(p.Add(0, y, 0), out t) && t.Name == "air") return p.Add(0, y, 0); } return p; }

  [ModLoader.ModCallback("ambryprobe.update")]
  public void OnUpdate() {
    if (step < 0 || step == 0 && c.ElapsedMilliseconds < 12000) return;
    if (step == 0 && c.ElapsedMilliseconds < 90000 && !ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator().ToListish().Any(x => x.Banners.Length > 0 && x.Followers.Count > 0)) return;   // a busy computer loads the world later
    if (w == null) w = new StreamWriter("probe.txt");
    try { Step(); } catch (Exception e) { w.WriteLine("EXCEPTION " + e); End(); }
  }
  void End() { step = -1; w.WriteLine("failed: " + bad); w.WriteLine("DONE"); w.Flush(); }
  void Step() {
    if (step == 0) {
      Assembly a = AppDomain.CurrentDomain.GetAssemblies().First(x => x.GetType("AmbryColonists.Buildings") != null);
      B = a.GetType("AmbryColonists.Buildings"); Chr = a.GetType("AmbryColonists.Chronicle"); inst = Activator.CreateInstance(B);
      colony = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator().ToListish().OrderByDescending(x => x.Followers.Count).First(); group = colony.ColonyGroup; banner = colony.Banners[0].Position;
      w.WriteLine("colony " + colony.Followers.Count + " people, buildings " + Buildings().Count);
      string[] names = "bakehouse brewery herbalisttable clockbench ballista teslacoil smokebrazier tavern noticeboard grandclock healingsalve smokeherbs barleybeer berrywine clockwork pocketwatch herbaltea barleybread sandwich fruitcake marble mosaicblue herringbone terracotta".Split(' ');
      Check("24 new types", names.All(n => T_("ambry" + n) != null), string.Join(",", names.Where(n => T_("ambry" + n) == null).ToArray()));
      Check("meal points", T_("ambryfruitcake").ColonyPointsMeal == 7, T_("ambryfruitcake").ColonyPointsMeal);
      foreach (string n in new[] { "baker", "brewer", "herbalist", "clockmaker" }) { NPCType t = NPCType.GetByKeyNameOrDefault("pipliz." + n); Check("job " + n, t.IsValid, t); }
      foreach (string k in "baking brewing herbalism clockmaking tesla tech_drill tech_thrift tech_rotation tech_medicine tech_volley tech_guild".Split(' ')) { IResearchable r; Check("research " + k, ServerManager.ScienceManager.TryGetResearch("ambry." + k, out r), ""); }
      V sky = Air(banner.Add(0, 12, 0));
      for (int i = 0; i < 5; i++) { AI.Path path = AI.Path.Get(); V from = sky.Add(0, 0, 2 * i); path.Initialize(from, banner); path.pathPrecise.Add(from); path.pathPrecise.Add(banner); ((MonsterSpawner)MonsterTracker.MonsterSpawner).SpawnZombie(MonsterSpawner.Monster1500, path, colony); }
      step = 1; c.Restart(); return;
    }
    if (step == 1) {
      if (Monsters_().Count < 4 && c.ElapsedMilliseconds < 3000) return;
      List<IMonster> ms = Monsters_(); Check("monsters spawned", ms.Count >= 2, ms.Count); if (ms.Count == 0) { End(); return; }
      foreach (string n in new[] { "ambrybattery", "crossbowbolt", "ambrysmokeherbs", "ambrybarleybeer", "ambryhealingsalve" }) group.Stockpile.Add(T_(n).ItemIndex, 1000);
      IMonster m = ms[0]; foreach (IMonster o in ms.Skip(1)) w.WriteLine("  distance to first " + (o.Position - m.Position).Vector.magnitude);
      V near = Air(m.Position.Add(2, 0, 0));
      Check("coil registers when placed", Place("ambryteslacoilx+", near), near);
      float hp = ms.Sum(x => x.CurrentHealth); int bat = Have("ambrybattery"); object coil = Last();
      Call("Shoot", coil, Weapon("teslacoil"), 1000000L); float hp1 = ms.Sum(x => x.IsValid ? x.CurrentHealth : 0);
      Check("coil hits", hp - hp1 >= 350, hp + " -> " + hp1); Check("coil uses 1 battery", bat - Have("ambrybattery") == 1 && F<int>(coil, "Charge") == 19, F<int>(coil, "Charge"));
      Call("Shoot", coil, Weapon("teslacoil"), 1001000L); Check("coil waits 5 s", F<int>(coil, "Charge") == 19, F<int>(coil, "Charge"));
      for (int i = 0; i < 19; i++) { foreach (IMonster x in Monsters_()) x.CurrentHealth = x.TotalHealth; Call("Shoot", coil, Weapon("teslacoil"), 1010000L + i * 6000); }
      Check("20 discharges per battery", bat - Have("ambrybattery") == 1 && F<int>(coil, "Charge") == 0, bat - Have("ambrybattery"));
      m = Monsters_()[0]; m.CurrentHealth = m.TotalHealth; V b2 = Air(m.Position.Add(-3, 0, 0)); Check("ballista registers", Place("ambryballistax+", b2), b2);
      int bolt = Have("crossbowbolt"); hp = Monsters_().Sum(x => x.CurrentHealth); Call("Shoot", Last(), Weapon("ballista"), 5000000L); hp1 = Monsters_().Sum(x => x.CurrentHealth);
      Check("ballista hits, 1 bolt", hp - hp1 >= 250 && bolt - Have("crossbowbolt") == 1, (hp - hp1) + " dmg");
      float power = (float)B.GetMethod("PowerOf").Invoke(null, new object[] { group }); Check("night forecast counts them", power >= 100, power);
      V b3 = Air(m.Position.Add(0, 0, 3)); Check("brazier registers", Place("ambrysmokebrazierx+", b3), b3);
      foreach (IMonster x in Monsters_()) x.SetSpeed(1f); int herbs = Have("ambrysmokeherbs"); Call("Smoke", 6000000L);
      Check("smoke slows to 60%", Mathf.Abs(m.MovementSpeedMultiplier - .6f) < .01f, m.MovementSpeedMultiplier); Call("Smoke", 6000500L); Check("one herb a minute", herbs - Have("ambrysmokeherbs") == 1, herbs - Have("ambrysmokeherbs"));
      ServerManager.TryChangeBlock(b3, T_("air"), default(BlockChangeRequestOrigin), ESetBlockFlags.Default); Call("Smoke", 6001000L); Check("speed returns after the smoke", m.MovementSpeedMultiplier >= .99f, m.MovementSpeedMultiplier);

      NPCBase p1 = colony.Followers[0], p2 = colony.Followers[1]; float max = group.NPCHealthMax; int sal = Have("ambryhealingsalve"); p1.health = max * .3f; p2.health = max * .8f; Call("Tend");
      Check("salve heals the badly wounded", p1.health == max && sal - Have("ambryhealingsalve") == 1, p1.health + "/" + max); Check("no healing without medicine", Mathf.Abs(p2.health - max * .8f) < .001f, p2.health);
      Learn("tech_medicine"); Call("Tend"); Check("field medicine heals", p2.health > max * .8f, p2.health); p2.health = max;

      NPCBase guard = null; BlockJobInstance shop = null; IJob farm = null; int worker = 0;
      for (int q = 0; q < group.Colonies.Count; q++) foreach (NPCBase n in group.Colonies[q].Followers) { if (n.Job is GuardJobInstance) guard = guard ?? n; else if (n.Job is BlockJobInstance) shop = shop ?? (BlockJobInstance)n.Job; if (n.Job is FarmAreaJob) farm = farm ?? n.Job; }
      w.WriteLine("  guard " + (guard != null) + " shop " + (shop != null) + " farm " + (farm != null));
      if (guard != null) { ModLoader.OnHitData h = new ModLoader.OnHitData(); h.HitSourceObject = guard; h.ResultDamage = 100; Call("OnMonsterHit", m, h); float b = h.ResultDamage; Learn("tech_drill"); h.ResultDamage = 100; Call("OnMonsterHit", m, h); Check("night drill +10%", Mathf.Abs(h.ResultDamage / b - 1.1f) < .001f, b + " -> " + h.ResultDamage); }
      if (shop != null) { Recipe r = (Recipe)System.Runtime.Serialization.FormatterServices.GetUninitializedObject(typeof(Recipe)); Func<int> run = () => { int e = 0; for (int i = 0; i < 20000; i++) { List<RecipeResult> l = new List<RecipeResult> { default(RecipeResult) }; Call("OnNPCCraftedRecipe", shop, r, l); e += l.Count - 1; } return e; }; int e0 = run(); Learn("tech_thrift"); int e1 = run(); Check("thrift +5%", e1 - e0 > 800 && e1 - e0 < 1200, e0 + " -> " + e1 + " of 20000"); }
      if (farm != null) { Func<int> run = () => { int e = 0; for (int i = 0; i < 20000; i++) { List<ItemTypes.ItemTypeDrops> l = new List<ItemTypes.ItemTypeDrops> { default(ItemTypes.ItemTypeDrops) }; Call("OnNPCGathered", farm, new V(0, 500, 0), l); e += l.Count - 1; } return e; }; int e0 = run(); Learn("tech_rotation"); int e1 = run(); Check("rotation +10%", e1 - e0 > 1750 && e1 - e0 < 2250, e0 + " -> " + e1 + " of 20000"); }
      Learn("tech_volley"); object bal = Buildings().Cast<object>().First(x => F<string>(x, "Kind") == "ballista"); bolt = Have("crossbowbolt"); int fired = 0; for (int i = 0; i < 300; i++) { foreach (IMonster x in Monsters_()) x.CurrentHealth = x.TotalHealth; if ((bool)Call("TakeAmmo", bal, Weapon("ballista"), group)) fired++; }
      Check("careful aim saves a third", bolt - Have("crossbowbolt") > 165 && bolt - Have("crossbowbolt") < 235 && fired == 300, (bolt - Have("crossbowbolt")) + " bolts for " + fired);

      w.WriteLine("  completed: " + string.Join(" ", group.ScienceData.CompletedScience.Select(k => k.Researchable == null ? "?" : k.Researchable.GetKey()).ToArray()).Replace("pipliz.", ""));
      V t1 = Air(banner.Add(4, 0, 4)); Check("tavern registers", Place("ambrytavernx+", t1), t1);
      TimeCycle.AddTime(TimeCycle.TimeTillSunSet); w.WriteLine("  time of day " + TimeCycle.TimeOfDayHours);
      int people = 0; for (int q = 0; q < group.Colonies.Count; q++) people += group.Colonies[q].Followers.Count; int beer = Have("ambrybarleybeer"); group.SetColonyPointsBypassCheck(0); long pts = group.ColonyPoints; Call("ServeBeer"); int drunk = beer - Have("ambrybarleybeer");
      Check("tavern pours a beer per ten", drunk == Math_(people), drunk + " for " + people); Check("3 points a beer", group.ColonyPoints - pts == Pipliz.Math.Min(drunk * 3, group.ColonyPointsCap), group.ColonyPoints - pts);
      float cheer = (float)B.GetMethod("CheerOf").Invoke(null, new object[] { group }); Check("cheer +8%", Mathf.Abs(cheer - .08f) < .001f, cheer + ", pace " + Chr.GetMethod("PaceOf").Invoke(null, new object[] { colony }));
      Call("ServeBeer"); Check("once a day", beer - Have("ambrybarleybeer") == drunk, ""); Learn("tech_guild"); B.GetField("lastTavernDay", All).SetValue(inst, -1L); group.SetColonyPointsBypassCheck(0); pts = group.ColonyPoints; Call("ServeBeer"); Check("guild +50%", group.ColonyPoints - pts == Pipliz.Math.Min(drunk * 3 * 3 / 2, group.ColonyPointsCap), group.ColonyPoints - pts);

      JObject save = new JObject(); int count = Buildings().Count; Call("OnSaveWorldMisc", save); JObject again = JObject.Parse(save.ToString()); Call("OnLoadWorldMisc", again); JObject save2 = new JObject(); Call("OnSaveWorldMisc", save2);
      Check("save and load round trip", JToken.DeepEquals(JToken.Parse(save.ToString()), JToken.Parse(save2.ToString())) && Buildings().Count == count, count + " buildings");
      Call("OnLoadWorldMisc", new JObject()); Check("loads a world without data", Buildings().Count == 0, Buildings().Count);
      End();
    }
  }
  static int Math_(int people) { return (people + 9) / 10 > 30 ? 30 : (people + 9) / 10; }
}
static class X { public static List<Colony> ToListish(this Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e) { List<Colony> l = new List<Colony>(); while (e.MoveNext()) l.Add(e.Current); return l; } }
