using System;
using System.Collections.Generic;
using Chatting.Commands;
using Jobs;
using ModLoaderInterfaces;
using Monsters;
using NetworkUI;
using NetworkUI.Items;
using Newtonsoft.Json.Linq;
using NPC;
using Pipliz;
using Pipliz.Collections;
using Recipes;
using Shared;
using UnityEngine;
using Math = System.Math;
using Vector3Int = Pipliz.Vector3Int;

namespace AmbryColonists
{
    /// <summary>
    /// Placed blocks that do something: shoot, heal, strengthen guards, help workshops and farms, earn points and carry travellers.
    /// Every block serves the colony whose banner is nearest. Positions are remembered when a block is placed and saved with the world.
    /// </summary>
    public class Buildings : IOnUpdate, IOnChangedBlock, IOnMonsterHit, IOnNPCCraftedRecipe, IOnNPCGathered, IOnPlayerClicked, IOnPlayerPushedNetworkUIButton, IOnConstructInventoryManageColonyUI, IOnSaveWorldMisc, IOnLoadWorldMisc
    {
        private const string SaveKey = "ambrycolonists.buildings";
        private const string Button = "ambrycolonists.buildings.";
        private const string Prefix = "ambry";

        public const string Turret = "autocrossbow";
        private const string Infirmary = "infirmary";
        private const string Rack = "weaponrack";
        private const string Cart = "toolcart";
        private const string Stone = "travelstone";
        private const string Scarecrow = "scarecrow";
        private const string Stall = "marketstall";

        /// <summary>Kind, what it does in Czech and in English.</summary>
        private static readonly string[][] Kinds =
        {
            new[] { Turret, "střílí sama na 18 bloků, bere měděné šípy ze skladu", "shoots by itself up to 18 blocks, takes copper arrows from the stockpile" },
            new[] { Infirmary, "léčí kolonisty i hráče do 12 bloků", "heals colonists and players within 12 blocks" },
            new[] { Rack, "stráže do 6 bloků dávají o 25 % větší zranění", "guards within 6 blocks deal 25% more damage" },
            new[] { Cart, "dílny do 6 bloků mají 15% šanci na kus navíc", "workshops within 6 blocks have a 15% chance of an extra product" },
            new[] { Scarecrow, "pole do 10 bloků dají při sklizni o 20 % víc", "fields within 10 blocks yield 20% more" },
            new[] { Stall, "každé ráno 3 body, nejvýš z 5 stánků", "3 points every morning, from 5 stalls at most" },
            new[] { Stone, "klikni na něj a přesuň se k jinému", "click it and travel to another one" }
        };

        private const float TurretRange = 18f;
        private const float TurretDamage = 60f;
        private const long TurretPause = 4000;
        private const string TurretAmmo = "copperarrow";
        private const float HealRange = 12f;
        private const float HealPerSecond = 3f;
        private const float RackRange = 6f;
        private const float RackBonus = 1.25f;
        private const float CartRange = 6f;
        private const double CartChance = .15;
        private const float FieldRange = 10f;
        private const double FieldChance = .20;
        private const int StallPoints = 3;
        private const int StallLimit = 5;
        private const float StoneReach = 5f;
        private const long Interval = 500;

        private sealed class Building
        {
            public Vector3Int Position;
            public string Kind;
            public long ReadyAt;
        }

        private static readonly List<Building> buildings = new List<Building>();
        private static long shots;
        private static long healed;
        private static long extra;
        private static long earned;
        private long nextRound;
        private long lastMarketDay = -1;

        public void OnLoadWorldMisc(JObject data)
        {
            buildings.Clear();
            shots = healed = extra = earned = 0;
            lastMarketDay = -1;
            JObject saved = data == null ? null : data[SaveKey] as JObject;
            if (saved == null)
            {
                return;
            }
            shots = saved.Value<long?>("shots") ?? 0;
            healed = saved.Value<long?>("healed") ?? 0;
            extra = saved.Value<long?>("extra") ?? 0;
            earned = saved.Value<long?>("earned") ?? 0;
            lastMarketDay = saved.Value<long?>("marketDay") ?? -1;
            JArray list = saved["list"] as JArray;
            for (int i = 0; list != null && i < list.Count; i++)
            {
                buildings.Add(new Building { Kind = list[i].Value<string>("kind"), Position = new Vector3Int(list[i].Value<int>("x"), list[i].Value<int>("y"), list[i].Value<int>("z")) });
            }
        }

        public void OnSaveWorldMisc(JObject data)
        {
            JArray list = new JArray();
            for (int i = 0; i < buildings.Count; i++)
            {
                Vector3Int at = buildings[i].Position;
                list.Add(new JObject { { "kind", buildings[i].Kind }, { "x", at.x }, { "y", at.y }, { "z", at.z } });
            }
            data[SaveKey] = new JObject { { "shots", shots }, { "healed", healed }, { "extra", extra }, { "earned", earned }, { "marketDay", lastMarketDay }, { "list", list } };
        }

        /// <summary>The kind of a block without its rotation, or null for everything that is not a working building.</summary>
        private static string KindOf(ItemTypes.ItemType type)
        {
            if (type == null || type.Name == null || !type.Name.StartsWith(Prefix, StringComparison.Ordinal))
            {
                return null;
            }
            ItemTypes.ItemType root = type.GetRootParentType();
            string name = (root ?? type).Name.Substring(Prefix.Length);
            for (int i = 0; i < Kinds.Length; i++)
            {
                if (Kinds[i][0] == name)
                {
                    return name;
                }
            }
            return null;
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.changed")]
        public void OnChangedBlock(ModLoader.OnTryChangeBlockData data)
        {
            string before = KindOf(data.TypeOld);
            string after = KindOf(data.TypeNew);
            if (before == null && after == null)
            {
                return;
            }
            for (int i = buildings.Count - 1; i >= 0; i--)
            {
                if (buildings[i].Position == data.Position)
                {
                    buildings.RemoveAt(i);
                }
            }
            if (after != null)
            {
                buildings.Add(new Building { Position = data.Position, Kind = after });
            }
        }

        private static ColonyGroup GroupAt(Vector3Int position)
        {
            ColonyGroup nearest = null;
            float best = float.MaxValue;
            Hashmap<ColonyID, Colony>.ValueEnumerator colonies = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator();
            while (colonies.MoveNext())
            {
                Colony colony = colonies.Current;
                for (int i = 0; i < colony.Banners.Count; i++)
                {
                    float distance = (colony.Banners[i].Position - position).Vector.sqrMagnitude;
                    if (distance < best)
                    {
                        best = distance;
                        nearest = colony.ColonyGroup;
                    }
                }
            }
            return nearest;
        }

        private static bool HasNear(string kind, Vector3Int position, float range)
        {
            for (int i = 0; i < buildings.Count; i++)
            {
                if (buildings[i].Kind == kind && (buildings[i].Position - position).Vector.sqrMagnitude <= range * range)
                {
                    return true;
                }
            }
            return false;
        }

        /// <summary>How far the nearest crossbow falls short of a place; infinity without crossbows.</summary>
        public static float TurretGap(Vector3 place)
        {
            float best = float.PositiveInfinity;
            for (int i = 0; i < buildings.Count; i++)
            {
                if (buildings[i].Kind == Turret)
                {
                    best = Mathf.Min(best, Vector3.Distance(buildings[i].Position.Vector, place) - TurretRange);
                }
            }
            return best;
        }

        /// <summary>Damage per second of all turrets of a group that have something to shoot.</summary>
        public static float PowerOf(ColonyGroup group)
        {
            ItemTypes.ItemType ammo;
            int turrets = 0;
            for (int i = 0; i < buildings.Count; i++)
            {
                turrets += buildings[i].Kind == Turret && GroupAt(buildings[i].Position) == group ? 1 : 0;
            }
            return turrets > 0 && ItemTypes.TryGetType(TurretAmmo, out ammo) && group.Stockpile.Contains(ammo.ItemIndex) ? turrets * TurretDamage * 1000f / TurretPause : 0f;
        }

        [ModLoader.ModCallback("ambrycolonists.buildings")]
        public void OnUpdate()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (now < nextRound || buildings.Count == 0)
            {
                return;
            }
            nextRound = now + Interval;
            for (int i = buildings.Count - 1; i >= 0; i--)
            {
                Building building = buildings[i];
                if (building.Kind != Turret && building.Kind != Infirmary)
                {
                    continue;
                }
                ItemTypes.ItemType there;
                if (!World.TryGetTypeAt(building.Position, out there))
                {
                    continue;                                  // not loaded
                }
                if (KindOf(there) != building.Kind)
                {
                    buildings.RemoveAt(i);                     // removed by something that tells nobody
                }
                else if (building.Kind == Turret)
                {
                    Shoot(building, now);
                }
                else
                {
                    Heal(building);
                }
            }
            SellAtMarket();
        }

        private static void Shoot(Building turret, long now)
        {
            if (now < turret.ReadyAt || MonsterTracker.Count == 0)
            {
                return;
            }
            Vector3Int eye = turret.Position.Add(0, 1, 0);
            IMonster target = Smarts.MostDangerous(eye.Vector, TurretRange, null) ?? MonsterTracker.FindGuardTarget(eye, (int)TurretRange, TurretDamage, MonsterTracker.EMonsterFilter.Any);
            ColonyGroup group = target == null ? null : GroupAt(turret.Position);
            ItemTypes.ItemType ammo;
            if (group == null || !ItemTypes.TryGetType(TurretAmmo, out ammo) || !group.Stockpile.TryRemove(ammo.ItemIndex))
            {
                turret.ReadyAt = now + Interval;
                return;
            }
            turret.ReadyAt = now + TurretPause;
            Vector3 start = turret.Position.Vector + Vector3.up * .45f;
            Vector3 direction = (target.PositionToAimFor - start).normalized;
            ServerManager.SendParticleTrail(start + direction * .4f, target.ID, 1.5f);
            AudioManager.SendAudio(start, "bowShoot");
            shots++;
            target.OnHit(TurretDamage, direction * 10f, null, ModLoader.OnHitData.EHitSourceType.Trap);
        }

        private static void Heal(Building infirmary)
        {
            float amount = HealPerSecond * Interval / 1000f;
            ColonyGroup group = GroupAt(infirmary.Position);
            for (int c = 0; group != null && c < group.Colonies.Count; c++)
            {
                List<NPCBase> people = group.Colonies[c].Followers;
                for (int i = 0; i < people.Count; i++)
                {
                    NPCBase npc = people[i];
                    if (npc.IsValid && npc.health > 0f && npc.health < group.NPCHealthMax && (npc.Position - infirmary.Position).Vector.sqrMagnitude <= HealRange * HealRange)
                    {
                        npc.health = Mathf.Min(group.NPCHealthMax, npc.health + amount);
                        healed++;
                    }
                }
            }
            foreach (Players.Player player in Players.ConnectedPlayers)
            {
                if (player.Health > 0f && player.Health < player.HealthMax && (player.PositionVoxelCamera - infirmary.Position).Vector.sqrMagnitude <= HealRange * HealRange)
                {
                    Players.SetHealth(player, Mathf.Min(player.HealthMax, player.Health + amount), true);
                    healed++;
                }
            }
        }

        private void SellAtMarket()
        {
            long day = (long)(TimeCycle.TotalHours / 24);
            if (day == lastMarketDay || TimeCycle.TimeOfDayHours < 8f)
            {
                return;
            }
            lastMarketDay = day;
            Dictionary<ColonyGroup, int> stalls = new Dictionary<ColonyGroup, int>();
            for (int i = 0; i < buildings.Count; i++)
            {
                ColonyGroup group = buildings[i].Kind == Stall ? GroupAt(buildings[i].Position) : null;
                if (group != null)
                {
                    int count;
                    stalls.TryGetValue(group, out count);
                    stalls[group] = Math.Min(StallLimit, count + 1);
                }
            }
            foreach (KeyValuePair<ColonyGroup, int> pair in stalls)
            {
                pair.Key.AddColonyPoints(pair.Value * StallPoints);
                earned += pair.Value * StallPoints;
            }
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.rack")]
        public void OnMonsterHit(IMonster monster, ModLoader.OnHitData hit)
        {
            NPCBase npc = hit.HitSourceObject as NPCBase;
            if (npc != null && npc.Job is GuardJobInstance && HasNear(Rack, npc.Position, RackRange))
            {
                hit.ResultDamage *= RackBonus;
            }
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.cart")]
        public void OnNPCCraftedRecipe(IJob job, Recipe recipe, List<RecipeResult> results)
        {
            BlockJobInstance shop = job as BlockJobInstance;
            // Wonders and workplaces are never doubled, only goods that are made quickly.
            if (shop != null && results.Count > 0 && recipe.Cooldown < 300f && HasNear(Cart, shop.Position, CartRange) && Pipliz.Random.NextDouble(0.0, 1.0) < CartChance)
            {
                results.Add(results[0]);
                extra++;
            }
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.field")]
        public void OnNPCGathered(IJob job, Vector3Int position, List<ItemTypes.ItemTypeDrops> results)
        {
            if (job is FarmAreaJob && results.Count > 0 && HasNear(Scarecrow, position, FieldRange) && Pipliz.Random.NextDouble(0.0, 1.0) < FieldChance)
            {
                results.Add(results[0]);
                extra++;
            }
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.click", -50f)]
        public void OnPlayerClicked(Players.Player player, PlayerClickedData click)
        {
            if (click.ConsumedType != PlayerClickedData.EConsumedType.Not || click.ClickType != PlayerClickedData.EClickType.Right || click.HitType != PlayerClickedData.EHitType.Block)
            {
                return;
            }
            Vector3Int position = click.GetVoxelHit().BlockHit;
            ItemTypes.ItemType type;
            if (World.TryGetTypeAt(position, out type) && KindOf(type) == Stone)
            {
                click.ConsumedType = PlayerClickedData.EConsumedType.TriggeredUI;
                Show(player);
            }
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.screen", 901f)]
        public void OnConstructInventoryManageColonyUI(Players.Player player, NetworkMenu menu, ValueTuple<Table, Table> tables)
        {
            if (player.ActiveColonyGroup != null)
            {
                bool cz = IsCzech(player);
                tables.Item1.Rows.Add(Row(Text(cz ? "Stavby s účinkem a cestování" : "Working buildings and travel", 300), Press("open", cz ? "Stavby" : "Buildings", null, true, 160)));
            }
        }

        private static bool IsCzech(Players.Player player)
        {
            return player.LastKnownLocale != null && player.LastKnownLocale.StartsWith("cs", StringComparison.OrdinalIgnoreCase);
        }

        private static ValueTuple<IItem, int> Text(string text, int width)
        {
            return new ValueTuple<IItem, int>(new Label(new LabelData(text, ELabelAlignment.Default, 15, LabelData.ELocalizationType.None), 28), width);
        }

        private static ValueTuple<IItem, int> Press(string action, string text, JToken payload, bool enabled, int width)
        {
            return new ValueTuple<IItem, int>(new ButtonCallback(Button + action, new LabelData(text, ELabelAlignment.MiddleCenter, 15, LabelData.ELocalizationType.None), width - 4, 28, ButtonCallback.EOnClickActions.None, payload, 0f, 0f, enabled), width);
        }

        private static IItem Row(params ValueTuple<IItem, int>[] cells)
        {
            return new HorizontalRow(new List<ValueTuple<IItem, int>>(cells), 30);
        }

        private static IItem Heading(string text)
        {
            return new Label(new LabelData(text, ELabelAlignment.Default, 20, LabelData.ELocalizationType.None), 32);
        }

        private static bool StandsAtStone(Players.Player player)
        {
            return HasNear(Stone, player.PositionVoxelCamera, StoneReach);
        }

        private static void Show(Players.Player player)
        {
            bool cz = IsCzech(player);
            NetworkMenu menu = new NetworkMenu { TextColor = Color.black, Width = 800, Height = 560, ForceClosePopups = true };
            menu.LocalStorage["header"] = cz ? "Stavby" : "Buildings";
            List<IItem> rows = menu.Items;
            rows.Add(Heading(cz ? "Cestovní kameny" : "Travel Stones"));
            bool near = StandsAtStone(player);
            int number = 0;
            for (int i = 0; i < buildings.Count; i++)
            {
                if (buildings[i].Kind != Stone)
                {
                    continue;
                }
                number++;
                Vector3Int at = buildings[i].Position;
                int distance = Mathf.RoundToInt((at - player.PositionVoxelCamera).Vector.magnitude);
                ColonyGroup group = GroupAt(at);
                rows.Add(Row(Text((cz ? "Kámen " : "Stone ") + number + (group == null ? "" : ", " + group.Name), 430), Text(distance + (cz ? " bloků" : " blocks"), 120),
                    Press("travel", cz ? "Přesunout" : "Travel", new JObject { { "x", at.x }, { "y", at.y }, { "z", at.z } }, near && distance > StoneReach, 130)));
            }
            if (number < 2 || !near)
            {
                rows.Add(Row(Text(number < 2 ? (cz ? "Postav aspoň dva kameny." : "Place at least two stones.") : (cz ? "Cestovat jde jen od kamene, dojdi k některému." : "You can only travel from a stone, walk up to one."), 700)));
            }
            rows.Add(Heading(cz ? "Co stavby dělají" : "What the buildings do"));
            for (int k = 0; k < Kinds.Length; k++)
            {
                int count = 0;
                for (int i = 0; i < buildings.Count; i++)
                {
                    count += buildings[i].Kind == Kinds[k][0] ? 1 : 0;
                }
                ItemTypes.ItemType type;
                if (ItemTypes.TryGetType(Prefix + Kinds[k][0], out type))
                {
                    rows.Add(Row(new ValueTuple<IItem, int>(new ItemIcon(type.ItemIndex, 28), 34), new ValueTuple<IItem, int>(new Label(new LabelData(type.Name, ELabelAlignment.Default, 15, LabelData.ELocalizationType.Type), 28), 150),
                        Text(count + "×", 40), Text(Kinds[k][cz ? 1 : 2], 520)));
                }
            }
            rows.Add(Row(Text((cz ? "Zatím: výstřelů " : "So far: shots ") + shots + (cz ? ", ošetření " : ", treatments ") + healed + (cz ? ", kusů navíc " : ", extra goods ") + extra + (cz ? ", bodů z trhu " : ", market points ") + earned, 720)));
            NetworkMenuManager.SendServerPopup(player, menu);
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.button")]
        public void OnPlayerPushedNetworkUIButton(ButtonPressCallbackData data)
        {
            if (data.ButtonIdentifier == Button + "open")
            {
                Show(data.Player);
            }
            JObject place = data.ButtonIdentifier == Button + "travel" ? data.ButtonPayload as JObject : null;
            if (place == null || !StandsAtStone(data.Player))
            {
                return;
            }
            Vector3Int goal = new Vector3Int(place.Value<int?>("x") ?? 0, place.Value<int?>("y") ?? 0, place.Value<int?>("z") ?? 0);
            for (int i = 0; i < buildings.Count; i++)                  // the client may ask for anything, only real stones count
            {
                if (buildings[i].Kind == Stone && buildings[i].Position == goal)
                {
                    Teleport.TeleportTo(data.Player, FreeSpotAt(goal));
                    return;
                }
            }
        }

        /// <summary>A place to stand beside the stone, or on top of it.</summary>
        private static Vector3 FreeSpotAt(Vector3Int stone)
        {
            Vector3Int[] around = { stone.Add(1, 0, 0), stone.Add(-1, 0, 0), stone.Add(0, 0, 1), stone.Add(0, 0, -1) };
            for (int i = 0; i < around.Length; i++)
            {
                bool free;
                if (AI.PathingManager.TryCanStandAt(around[i], out free) && free)
                {
                    return around[i].Vector;
                }
            }
            return stone.Add(0, 1, 0).Vector;
        }
    }
}
