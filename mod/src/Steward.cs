using System;
using System.Collections.Generic;
using System.Reflection;
using Jobs;
using ModLoaderInterfaces;
using NetworkUI;
using NetworkUI.Items;
using Newtonsoft.Json.Linq;
using NPC;
using Pipliz;
using Pipliz.Collections;
using Recipes;
using Shared;
using Shared.Stats;
using Statistics;
using UnityEngine;

namespace AmbryColonists
{
    /// <summary>
    /// Runs the workshops: what the colony lacks gets a higher default priority, and waiting workers start as soon as their
    /// materials arrive. Only the defaults change and they are never saved, so every priority and limit set by a player wins.
    /// Shows its findings on the colony screen and in two counters of the HUD.
    /// </summary>
    public class Steward : IAfterWorldLoad, IOnUpdate, IOnSaveWorldMisc, IOnLoadWorldMisc, IOnConstructInventoryManageColonyUI, IOnPlayerPushedNetworkUIButton
    {
        private const string SaveKey = "ambrycolonists.adaptive";
        private const string ButtonKey = "ambrycolonists.adaptive.switch";
        private const long Interval = 3000;

        /// <summary>Players set priorities in steps of 100; the steward stays below the first step.</summary>
        private const float Strongest = 89f;
        private const int Rounds = 4;
        private const int ShownShortages = 6;

        private static readonly FieldInfo defaultPriority = typeof(Recipe).GetField("defaultPriority", BindingFlags.Instance | BindingFlags.NonPublic);

        /// <summary>What is wrong in one group of colonies.</summary>
        private sealed class Report
        {
            public readonly Dictionary<ushort, int> Missing = new Dictionary<ushort, int>();
            /// <summary>Things that run out within the target, with the days they still last.</summary>
            public readonly List<KeyValuePair<ushort, float>> Short = new List<KeyValuePair<ushort, float>>();
            public float FoodDays = float.PositiveInfinity;
            public int Waiting;
            public int Resting;
            public int Beds;
            public int People;
            public int Guards;
            public int Unarmed;
        }

        private readonly Dictionary<Recipe, int> original = new Dictionary<Recipe, int>();
        private readonly Dictionary<Recipe, float> wanted = new Dictionary<Recipe, float>();
        private readonly Dictionary<int, Report> reports = new Dictionary<int, Report>();
        private readonly Dictionary<ushort, float> need = new Dictionary<ushort, float>();
        /// <summary>Days of stock of things nobody is short of and the colony has far too much of.</summary>
        private readonly Dictionary<ushort, float> surplus = new Dictionary<ushort, float>();

        /// <summary>Stock should last this many game days; food a little longer, as hunger stops all work.</summary>
        private const float TargetDays = 3f;
        private const float FoodTargetDays = 4f;
        private const float SurplusDays = 15f;
        private const int ShownShort = 5;
        private readonly Dictionary<NPCType, JobConfigManager.GroupEntry> workshops = new Dictionary<NPCType, JobConfigManager.GroupEntry>();
        private OverlayCounterManager.CounterID waitingCounter;
        private OverlayCounterManager.CounterID monsterCounter;
        private bool adaptive = true;
        private bool ready;
        private long nextRound;

        public void OnLoadWorldMisc(JObject data)
        {
            JToken saved = data == null ? null : data[SaveKey];
            adaptive = saved == null || saved.Value<bool>();
        }

        public void OnSaveWorldMisc(JObject data)
        {
            data[SaveKey] = adaptive;
        }

        [ModLoader.ModCallback("ambrycolonists.steward")]
        public void AfterWorldLoad()
        {
            waitingCounter = OverlayCounterManager.RegisterCounter(new LabelData("ambryscreen.counter_waiting"), 9000);
            monsterCounter = OverlayCounterManager.RegisterCounter(new LabelData("ambryscreen.counter_monsters"), 9001);
            ready = defaultPriority != null;
        }

        public void OnUpdate()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (!ready || now < nextRound)
            {
                return;
            }
            nextRound = now + Interval;
            wanted.Clear();
            reports.Clear();
            Hashmap<ColonyID, Colony>.ValueEnumerator colonies = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator();
            while (colonies.MoveNext())
            {
                ColonyGroup group = colonies.Current.ColonyGroup;
                if (group != null && !reports.ContainsKey(group.ColonyGroupID.Value))
                {
                    reports[group.ColonyGroupID.Value] = Inspect(group);
                }
            }
            SetPriorities();
            foreach (Players.Player player in Players.ConnectedPlayers)
            {
                Report report;
                if (player.ActiveColonyGroup != null && reports.TryGetValue(player.ActiveColonyGroup.ColonyGroupID.Value, out report))
                {
                    OverlayCounterManager.SetCounterValue(waitingCounter, player, report.Waiting);
                    OverlayCounterManager.SetCounterValue(monsterCounter, player, Smarts.NearBanner(player.ActiveColonyGroup));
                }
            }
        }

        private Report Inspect(ColonyGroup group)
        {
            Report report = new Report();
            Stockpile stock = group.Stockpile;
            need.Clear();
            workshops.Clear();
            for (int c = 0; c < group.Colonies.Count; c++)
            {
                Colony colony = group.Colonies[c];
                report.Beds += colony.GetBedCount();
                report.People += colony.FollowerCount;
                for (int i = 0; i < colony.Followers.Count; i++)
                {
                    NPCBase npc = colony.Followers[i];
                    if (npc == null || !npc.IsValid)
                    {
                        continue;
                    }
                    GuardJobInstance guard = npc.Job as GuardJobInstance;
                    if (guard != null)
                    {
                        InspectGuard(guard, stock, report);
                        continue;
                    }
                    CraftingJobInstance crafter = npc.Job as CraftingJobInstance;
                    if (crafter != null)
                    {
                        InspectCrafter(npc, crafter, group, report);
                    }
                }
            }
            foreach (string order in Chronicle.Ordered(group))
            {
                ItemTypes.ItemType ordered;
                if (ItemTypes.TryGetType(order, out ordered))
                {
                    Ask(ordered.ItemIndex, .6f);
                }
            }
            float hunger = Plan(group, stock, report);
            if (adaptive)
            {
                Spread(group, stock, hunger);
            }
            return report;
        }

        private void InspectGuard(GuardJobInstance guard, Stockpile stock, Report report)
        {
            report.Guards++;
            GuardJobSettings settings = guard.Settings as GuardJobSettings;
            if (settings == null)
            {
                return;
            }
            for (int i = 0; i < settings.ShootItem.Length; i++)
            {
                InventoryItem round = settings.ShootItem[i];
                int left = stock.AmountContained(round.Type);
                if (left < round.Amount)
                {
                    report.Unarmed++;
                    Count(report.Missing, round.Type);
                }
                float shots = left / (float)Mathf.Max(1, round.Amount);
                if (shots < 300f)
                {
                    Ask(round.Type, 1f - shots / 600f);
                }
            }
        }

        private void InspectCrafter(NPCBase npc, CraftingJobInstance crafter, ColonyGroup group, Report report)
        {
            CraftingJobSettings settings = crafter.Settings as CraftingJobSettings;
            if (settings == null)
            {
                return;
            }
            JobConfigManager.GroupEntry entry = ServerManager.JobConfigManager.GetGroup(new JobConfigKey(group.ColonyGroupID, settings.NPCType, crafter.CraftingConfigIndex));
            workshops[settings.NPCType] = entry;
            if (crafter.SelectedRecipe != null || !(npc.ActiveGoal is GoalJob) || npc.Position != ((GoalJob)npc.ActiveGoal).jobGoalLocationStanding)
            {
                return;
            }
            Recipe.RecipeMatch match = Recipe.MatchRecipe(settings.GetPossibleRecipes(crafter), group, entry);
            if (match.MatchType == Recipe.RecipeMatchType.AllDone)
            {
                report.Resting++;
            }
            else if (match.MatchType == Recipe.RecipeMatchType.FoundMissingRequirements)
            {
                report.Waiting++;
                Count(report.Missing, match.FoundRecipe.FindMissingType(group.Stockpile));
            }
            else if (adaptive && npc.state.CooldownTill.TimeTillThis > 1000)
            {
                npc.state.CooldownTill.EnsureAtMost(300);      // the same steps the game takes when a colonist changes jobs
                npc.queuedNextUpdateSimTIme = npc.state.CooldownTill.Milliseconds;
                NPCTracker.updateQueueSim.Add(npc.queuedNextUpdateSimTIme, npc);
            }
        }

        /// <summary>
        /// Real use per game day of everything the colony consumed lately: eaten meals, ammunition, materials of every recipe.
        /// The game keeps it in its statistics: up to 72 samples of 40 seconds, but it starts them anew with every server start
        /// and fills the rest with zeros, so only the samples taken since then count. Fewer than three tell nothing yet.
        /// </summary>
        private static Dictionary<ushort, float> Usage(ColonyGroup group)
        {
            Dictionary<ushort, float> use = new Dictionary<ushort, float>();
            const int period = 1;
            float day = 24f * 3600f / TimeCycle.GameTimeScale;
            float seconds = ColonyStatsTracker.MaxTimeResolutionMS / 1000f * ColonyStatsTracker.PeriodsFrameIntervals[period];
            for (int c = 0; c < group.Colonies.Count; c++)
            {
                ColonyStatsTracker stats = group.Colonies[c].Statistics;
                if (!stats.TimePeriods.IsAllocated || stats.TimePeriods.Count <= period || stats.TimePeriods[period].Consumed == null)
                {
                    continue;
                }
                Pipliz.Collections.SortedList<ushort, GraphItem> consumed = stats.TimePeriods[period].Consumed;
                for (int i = 0; i < consumed.Count; i++)
                {
                    GraphItem graph = consumed.GetValueAtIndex(i);
                    int valid = Mathf.Min(graph.SampleCount, (int)(ServerTime.MillisecondsSinceStart / 1000 / seconds));
                    int total = 0;
                    for (int s = graph.SampleCount - valid; s < graph.SampleCount; s++)
                    {
                        total += graph.Samples[s];
                    }
                    if (total > 0 && valid >= 3)
                    {
                        float before;
                        use.TryGetValue(consumed.GetKeyAtIndex(i), out before);
                        use[consumed.GetKeyAtIndex(i)] = before + total / (valid * seconds) * day;
                    }
                }
            }
            return use;
        }

        /// <summary>Asks for everything that runs out soon, the sooner the stronger, and notes what there is far too much of. Returns the need of food.</summary>
        private float Plan(ColonyGroup group, Stockpile stock, Report report)
        {
            surplus.Clear();
            Dictionary<ushort, float> use = Usage(group);
            float food = 0f, eaten = 0f;
            foreach (KeyValuePair<ushort, float> pair in use)
            {
                if (ItemTypes.GetType(pair.Key).ColonyPointsMeal > 0)
                {
                    eaten += pair.Value;
                }
            }
            for (int i = 0; i < stock.ItemCount; i++)
            {
                InventoryItem item = stock.GetByIndex(i);
                food += ItemTypes.GetType(item.Type).ColonyPointsMeal > 0 ? item.Amount : 0;
            }
            eaten = Mathf.Max(eaten, report.People);                 // every colonist eats one meal a day, at a visit to the stockpile
            report.FoodDays = eaten > 0f ? food / eaten : float.PositiveInfinity;
            float hunger = Mathf.Clamp01((FoodTargetDays - report.FoodDays) / FoodTargetDays);
            foreach (KeyValuePair<ushort, float> pair in use)
            {
                float days = stock.AmountContained(pair.Key) / pair.Value;
                bool meal = ItemTypes.GetType(pair.Key).ColonyPointsMeal > 0;
                float urgency = Mathf.Clamp01((TargetDays - days) / TargetDays);
                Ask(pair.Key, meal ? Mathf.Max(urgency, hunger) : urgency);
                if (days < TargetDays)
                {
                    report.Short.Add(new KeyValuePair<ushort, float>(pair.Key, days));
                }
                else if (days > SurplusDays && (!meal || report.FoodDays > SurplusDays))
                {
                    surplus[pair.Key] = days;
                }
            }
            report.Short.Sort((a, b) => a.Value.CompareTo(b.Value));
            return hunger;
        }

        /// <summary>Hands the need for a product on to its ingredients, then to the recipes that make them.</summary>
        private void Spread(ColonyGroup group, Stockpile stock, float hunger)
        {
            for (int round = 0; round < Rounds; round++)
            {
                foreach (KeyValuePair<NPCType, JobConfigManager.GroupEntry> shop in workshops)
                {
                    AvailableRecipesEnumerator recipes = group.RecipeData.GetAvailableRecipes(shop.Key);
                    while (recipes.MoveNext())
                    {
                        Recipe recipe = recipes.Current;
                        if (recipe.ShouldBeMade(stock, shop.Value) <= 0)
                        {
                            continue;
                        }
                        float value = 0f;
                        for (int i = 0; i < recipe.Results.Count; i++)
                        {
                            ushort made = recipe.Results[i].Type;
                            float asked;
                            need.TryGetValue(made, out asked);
                            ItemTypes.ItemType type = ItemTypes.GetType(made);
                            if (type != null && type.ColonyPointsMeal > 0)
                            {
                                // Colonists eat the best meal there is, and a better meal earns more colony points.
                                asked = Mathf.Max(asked, hunger * (.7f + .05f * Mathf.Min(6, type.ColonyPointsMeal)));
                            }
                            if (i == 0)
                            {
                                int limit = shop.Value.GetResultLimit(recipe.Key, recipe.DefaultResultLimit);
                                if (limit > 0 && limit < 1000000)
                                {
                                    asked = Mathf.Max(asked, .4f * (1f - Mathf.Clamp01(stock.AmountContained(made) / (float)limit)));
                                }
                            }
                            value = Mathf.Max(value, asked);
                        }
                        float plenty;
                        if (value <= .05f && surplus.TryGetValue(recipe.Results[0].Type, out plenty))
                        {
                            value = plenty > SurplusDays * 3f ? -.5f : -.25f;              // made last, but still made when nothing else is needed
                        }
                        for (int i = 0; value > .05f && i < recipe.Requirements.Count; i++)
                        {
                            InventoryItem part = recipe.Requirements[i];
                            float batches = stock.AmountContained(part.Type) / (float)Mathf.Max(1, part.Amount);
                            if (batches < 5f)
                            {
                                Ask(part.Type, value * (1f - batches * .08f));
                            }
                        }
                        float before;
                        wanted[recipe] = wanted.TryGetValue(recipe, out before) ? Mathf.Max(before, value) : value;       // the most needy group of colonies decides
                    }
                }
            }
        }

        private void SetPriorities()
        {
            foreach (KeyValuePair<Recipe, int> pair in original)
            {
                if (!wanted.ContainsKey(pair.Key))
                {
                    defaultPriority.SetValue(pair.Key, pair.Value);
                }
            }
            foreach (KeyValuePair<Recipe, float> pair in wanted)
            {
                if (!original.ContainsKey(pair.Key))
                {
                    original[pair.Key] = pair.Key.DefaultPriority;
                }
                // Coarse steps let equally needed products take turns.
                defaultPriority.SetValue(pair.Key, original[pair.Key] + Mathf.RoundToInt(Mathf.Clamp(pair.Value, -1f, 1f) * 8f) * Mathf.FloorToInt(Strongest / 8f));
            }
        }

        private void Ask(ushort type, float value)
        {
            float before;
            if (!need.TryGetValue(type, out before) || before < value)
            {
                need[type] = value;
            }
        }

        private static void Count(Dictionary<ushort, int> counts, ushort type)
        {
            int before;
            counts.TryGetValue(type, out before);
            counts[type] = before + 1;
        }

        [ModLoader.ModCallback("ambrycolonists.steward.screen", 1000f)]
        public void OnConstructInventoryManageColonyUI(Players.Player player, NetworkMenu menu, ValueTuple<Table, Table> tables)
        {
            Report report;
            if (player.ActiveColonyGroup == null || !reports.TryGetValue(player.ActiveColonyGroup.ColonyGroupID.Value, out report))
            {
                return;
            }
            List<IItem> rows = tables.Item1.Rows;
            rows.Add(new EmptySpace(8));
            rows.Add(new Label(new LabelData("ambryscreen.overview", ELabelAlignment.Default, 26)));
            rows.Add(new Line(Color.white, 2, -1, 0f, -2f, 3f));
            rows.Add(new HorizontalRow(new List<ValueTuple<IItem, int>>
            {
                new ValueTuple<IItem, int>(new Label(new LabelData("ambryscreen.adaptive"), 30), 300),
                new ValueTuple<IItem, int>(new ButtonCallback(ButtonKey, new LabelData(adaptive ? "ambryscreen.adaptive_on" : "ambryscreen.adaptive_off"), 130, 30), 135)
            }, 32));
            rows.Add(new Label(new LabelData("ambryscreen.adaptive_help", ELabelAlignment.Default, 13), 48));
            long meals = player.ActiveColonyGroup.Stockpile.TotalMeals;
            rows.Add(Fact("ambryscreen.overview_beds", report.Beds + " / " + report.People, report.Beds >= report.People));
            rows.Add(Fact("ambryscreen.overview_meals", float.IsInfinity(report.FoodDays) ? meals.ToString() : report.FoodDays.ToString("0.0"), report.FoodDays >= FoodTargetDays));
            rows.Add(Fact("ambryscreen.overview_guards", report.Guards - report.Unarmed + " / " + report.Guards, report.Unarmed == 0));
            rows.Add(Fact("ambryscreen.overview_waiting", report.Waiting.ToString(), report.Waiting == 0));
            rows.Add(Fact("ambryscreen.overview_resting", report.Resting.ToString(), true));
            if (report.Short.Count > 0)
            {
                rows.Add(new Label(new LabelData("ambryscreen.overview_short", ELabelAlignment.Default, 18), 26));
                for (int i = 0; i < report.Short.Count && i < ShownShort; i++)
                {
                    rows.Add(new HorizontalRow(new List<ValueTuple<IItem, int>>
                    {
                        new ValueTuple<IItem, int>(new ItemIcon(report.Short[i].Key, 28), 34),
                        new ValueTuple<IItem, int>(new Label(new LabelData(ItemTypes.IndexLookup.GetName(report.Short[i].Key), ELabelAlignment.Default, 16, LabelData.ELocalizationType.Type), 28), 280),
                        new ValueTuple<IItem, int>(new Label(new LabelData(report.Short[i].Value.ToString("0.0"), report.Short[i].Value < 1f ? new Color(1f, .6f, .35f) : new Color(.95f, .85f, .45f), ELabelAlignment.Default, 16, LabelData.ELocalizationType.None), 28), 90)
                    }, 30));
                }
            }
            if (report.Missing.Count > 0)
            {
                List<KeyValuePair<ushort, int>> missing = new List<KeyValuePair<ushort, int>>(report.Missing);
                missing.Sort((a, b) => b.Value.CompareTo(a.Value));
                rows.Add(new Label(new LabelData("ambryscreen.overview_missing", ELabelAlignment.Default, 18), 26));
                for (int i = 0; i < missing.Count && i < ShownShortages; i++)
                {
                    rows.Add(new HorizontalRow(new List<ValueTuple<IItem, int>>
                    {
                        new ValueTuple<IItem, int>(new ItemIcon(missing[i].Key, 28), 34),
                        new ValueTuple<IItem, int>(new Label(new LabelData(ItemTypes.IndexLookup.GetName(missing[i].Key), ELabelAlignment.Default, 16, LabelData.ELocalizationType.Type), 28), 280),
                        new ValueTuple<IItem, int>(new Label(new LabelData(missing[i].Value + "×", ELabelAlignment.Default, 16, LabelData.ELocalizationType.None), 28), 90)
                    }, 30));
                }
            }
        }

        private static IItem Fact(string label, string value, bool fine)
        {
            return new HorizontalRow(new List<ValueTuple<IItem, int>>
            {
                new ValueTuple<IItem, int>(new Label(new LabelData(label), 22), 300),
                new ValueTuple<IItem, int>(new Label(new LabelData(value, fine ? new Color(.55f, .9f, .55f) : new Color(1f, .6f, .35f), ELabelAlignment.Default, 16, LabelData.ELocalizationType.None), 22), 130)
            }, 23);
        }

        [ModLoader.ModCallback("ambrycolonists.steward.switch")]
        public void OnPlayerPushedNetworkUIButton(ButtonPressCallbackData data)
        {
            if (data.ButtonIdentifier != ButtonKey || data.Player.ActiveColonyGroup == null)
            {
                return;
            }
            adaptive = !adaptive;
            if (!adaptive)
            {
                wanted.Clear();
                SetPriorities();
            }
            nextRound = 0;
            NetworkMenuManager.SendInventoryManageColonyUI(data.Player);
        }
    }
}
