using System; using System.IO; using System.Linq; using System.Reflection; using System.Collections; using System.Collections.Generic; using ModLoaderInterfaces; using Pipliz; using UnityEngine; using NPC; using Jobs; using Science; using Newtonsoft.Json.Linq;
using V = Pipliz.Vector3Int;
public class AmbryProbe : IOnUpdate {
  const BindingFlags All = BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static|BindingFlags.Instance;
  static readonly string[] Strains = { "northernlights", "whitewidow", "charlottesweb", "amnesiahaze", "gorillaglue" };
  System.Diagnostics.Stopwatch c = System.Diagnostics.Stopwatch.StartNew(); int step, bad; StreamWriter w; Type H, B; object hemp, buildings; ColonyGroup group; Colony colony;
  void Check(string what, bool ok, object detail) { if (!ok) bad++; w.WriteLine((ok ? "ok   " : "FAIL ") + what + "   [" + detail + "]"); w.Flush(); }
  object Call(Type t, object o, string name, params object[] a) { MethodInfo m = t.GetMethod(name, All); return m.Invoke(m.IsStatic ? null : o, a); }
  T F<T>(object o, string n) { return (T)o.GetType().GetField(n, All).GetValue(o); }
  ItemTypes.ItemType T_(string n) { ItemTypes.ItemType t; return ItemTypes.TryGetType(n, out t) ? t : null; }
  int Have(string n) { return group.Stockpile.AmountContained(T_(n).ItemIndex); }
  IList Boxes() { return (IList)H.GetField("boxes", All).GetValue(null); }
  void Learn(string k) { IResearchable r; ServerManager.ScienceManager.TryGetResearch("ambry." + k, out r); group.ScienceData.CompleteReseach(r, default(EResearchCompletionReason), false, null); }
  V Air(V p) { for (int y = -10; y < 30; y++) { ItemTypes.ItemType t, u; if (World.TryGetTypeAt(p.Add(0, y, 0), out t) && t.Name == "air" && World.TryGetTypeAt(p.Add(0, y - 1, 0), out u) && u.Name != "air") return p.Add(0, y, 0); } return p; }
  void Put(V at, string n) { ServerManager.TryChangeBlock(at, T_(n), default(BlockChangeRequestOrigin), ESetBlockFlags.Default); }
  string At(V p) { ItemTypes.ItemType t; return World.TryGetTypeAt(p, out t) ? t.Name : "?"; }

  [ModLoader.ModCallback("ambryprobe.update")]
  public void OnUpdate() {
    if (step < 0 || step == 0 && c.ElapsedMilliseconds < 12000) return;
    if (step == 0 && c.ElapsedMilliseconds < 90000) { bool loaded = false; Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator all = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (all.MoveNext()) loaded |= all.Current.Banners.Count > 0 && all.Current.Followers.Count > 0; if (!loaded) return; }   // a busy computer loads the world later
    if (w == null) w = new StreamWriter("probe.txt");
    try { Step(); } catch (Exception e) { w.WriteLine("EXCEPTION " + e); End(); }
  }
  void End() { step = -1; w.WriteLine("failed: " + bad); w.WriteLine("DONE"); w.Flush(); }
  void Step() {
    if (step == 0) {
      Assembly a = AppDomain.CurrentDomain.GetAssemblies().First(x => x.GetType("AmbryColonists.Hemp") != null); H = a.GetType("AmbryColonists.Hemp"); B = a.GetType("AmbryColonists.Buildings"); hemp = Activator.CreateInstance(H); buildings = Activator.CreateInstance(B);
      Pipliz.Collections.Hashmap<ColonyID, Colony>.ValueEnumerator e = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator(); while (e.MoveNext()) if (colony == null || e.Current.Followers.Count > colony.Followers.Count) colony = e.Current; group = colony.ColonyGroup; V banner = colony.Banners[0].Position;
      string[] names = Strains.SelectMany(s => new[] { s, s + "1", s + "2", s + "3", s + "4", "rosin" + s }).Concat("joint cbdoil hemptea spacecake hempcrete growbox hempworkshop".Split(' ')).ToArray();
      ItemTypes.EFertileState soil = (ItemTypes.EFertileState)8; string[] grounds = "dirt dirtfen dirtheath grassdry grassfen grassheath grassheathpurple grassmax grassmid grasswet sand snow".Split(' ');
      Check("hemp may stand on the ground of every biome", grounds.All(g => (T_(g).BlockFertility & soil) == soil) && Strains.All(s => T_("ambry" + s + "1").RequiredFertilityBelow == soil) && T_("hempstage1").RequiredFertilityBelow == soil, "");
      Check("other crops keep their ground", (T_("sand").BlockFertility & ItemTypes.EFertileState.Normal) == 0 && (T_("snow").BlockFertility & ItemTypes.EFertileState.Normal) == 0 && T_("dirtfen").BlockFertility == (ItemTypes.EFertileState)11 && T_("wheatstage1").RequiredFertilityBelow == ItemTypes.EFertileState.Normal, T_("dirtfen").BlockFertility);
      Check(names.Length + " new types", names.All(n => T_("ambry" + n) != null), string.Join(",", names.Where(n => T_("ambry" + n) == null).ToArray()));
      foreach (string s in Strains) {
        IAreaJobDefinition d; Check("field " + s, AreaJobTracker.jobDefinitionsByIdentifier.TryGetValue("ambry." + s, out d) && d.UsedNPCType.IsValid && CommandToolManager.AreaDescriptions.ContainsKey("ambry." + s), d);
        List<ItemTypes.ItemTypeDrops> drops = T_("ambry" + s + "4").OnRemoveItems; Check("ripe " + s + " drops its flowers", drops.Any(x => x.item.Type == T_("ambry" + s).ItemIndex && x.chance >= 1f), string.Join(", ", drops.Select(x => x.Amount + "x " + ItemTypes.GetType(x.item.Type).Name + " " + x.chance).ToArray()));
        Check("young " + s + " drops nothing", T_("ambry" + s + "1").OnRemoveItems.Count == 0 && T_("ambry" + s + "2").OnRemoveItems.Count == 0 && T_("ambry" + s + "3").OnRemoveItems.Count == 0, "");
      }
      Check("job hempworker", NPCType.GetByKeyNameOrDefault("pipliz.hempworker").IsValid, ""); Check("meal points", T_("ambryspacecake").ColonyPointsMeal == 7 && T_("ambryhemptea").ColonyPointsMeal == 3, "");
      foreach (string k in "hempstrains hempgrow hemprosin hempbreeding".Split(' ')) { IResearchable r; Check("research " + k, ServerManager.ScienceManager.TryGetResearch("ambry." + k, out r), ""); }

      V box = Air(banner.Add(3, 0, 3)); Put(box, "ambrygrowboxx+"); Check("grow box registers", Boxes().Count == 1, At(box)); object b = Boxes()[0];
      foreach (string n in new[] { "potwater", "coalore" }) group.Stockpile.Add(T_(n).ItemIndex, 100);
      int water = Have("potwater"), coal = Have("coalore"), nl = Have("ambrynorthernlights");
      Call(H, hemp, "Tend", b, group, 100.0); Check("nothing grows before research", F<string>(b, "Growing") == null && Have("potwater") == water, "");
      Learn("hempstrains"); Call(H, hemp, "Tend", b, group, 100.0); Check("plants itself for 2 water and 1 coal", F<string>(b, "Growing") == "northernlights" && water - Have("potwater") == 2 && coal - Have("coalore") == 1, F<double>(b, "RipeAt"));
      b.GetType().GetField("Chosen").SetValue(b, "whitewidow"); Call(H, hemp, "Tend", b, group, 119.9); Check("not ripe after 19.9 h", Have("ambrynorthernlights") == nl, "");
      JObject save = new JObject(); Call(H, hemp, "OnSaveWorldMisc", save); Call(H, hemp, "OnLoadWorldMisc", JObject.Parse(save.ToString())); JObject again = new JObject(); Call(H, hemp, "OnSaveWorldMisc", again); Check("save and load round trip", JToken.DeepEquals(JToken.Parse(save.ToString()), JToken.Parse(again.ToString())), save.ToString(Newtonsoft.Json.Formatting.None)); b = Boxes()[0];
      Call(H, hemp, "Tend", b, group, 120.0); Check("6 flowers after 20 h, next strain planted", Have("ambrynorthernlights") - nl == 6 && F<string>(b, "Growing") == "whitewidow" && F<double>(b, "RipeAt") == 150.0, Have("ambrynorthernlights") - nl);
      b.GetType().GetField("Chosen").SetValue(b, "gorillaglue"); Call(H, hemp, "Tend", b, group, 150.0); Check("harvests, but a locked strain stays out", F<string>(b, "Growing") == null, "");
      group.Stockpile.TryRemove(T_("potwater").ItemIndex, Have("potwater") - 1); Learn("hempbreeding"); Call(H, hemp, "Tend", b, group, 151.0); Check("waits for water and keeps the coal", F<string>(b, "Growing") == null && coal - Have("coalore") == 2, coal - Have("coalore"));
      Put(box, "air"); Check("removed box is forgotten", Boxes().Count == 0, Boxes().Count); Call(H, hemp, "OnLoadWorldMisc", new JObject()); Check("loads a world without data", Boxes().Count == 0, "");

      group.Stockpile.TryRemove(T_("ambryhealingsalve").ItemIndex, Have("ambryhealingsalve")); group.Stockpile.Add(T_("ambrycbdoil").ItemIndex, 5); float max = group.NPCHealthMax; NPCBase p1 = colony.Followers[0], p2 = colony.Followers[1]; foreach (NPCBase n in colony.Followers) n.health = max; int oil = Have("ambrycbdoil"); p1.health = max * .5f; p2.health = max * .8f; Call(B, buildings, "Tend");
      Check("CBD oil heals 40% of the wounded only", Mathf.Abs(p1.health - max * .9f) < .01f && p2.health < max * .9f && oil - Have("ambrycbdoil") == 1, p1.health + " and " + p2.health + " of " + max); p1.health = p2.health = max;

      End();
    }
  }
}
