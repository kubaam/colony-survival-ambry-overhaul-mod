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
using Science;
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
        private const string Ballista = "ballista";
        private const string Coil = "teslacoil";
        private const string Brazier = "smokebrazier";
        private const string Tavern = "tavern";
        private const string Board = "noticeboard";

        /// <summary>Kind, what it does in Czech and in English.</summary>
        private static readonly string[][] Kinds =
        {
            new[] { Turret, "střílí sama na 18 bloků, bere měděné šípy ze skladu", "shoots by itself up to 18 blocks, takes copper arrows from the stockpile" },
            new[] { Ballista, "26 bloků, zasáhne i zombie vedle cíle, bere šipky do kuše", "26 blocks, also hits zombies next to the target, takes crossbow bolts" },
            new[] { Coil, "blesk do 4 zombie na 14 bloků, baterie na 20 výbojů", "lightning at 4 zombies within 14 blocks, a battery per 20 discharges" },
            new[] { Brazier, "zombie do 9 bloků jdou o 40 % pomaleji, pálí kouřové byliny", "zombies within 9 blocks walk 40% slower, burns smoke herbs" },
            new[] { Infirmary, "léčí kolonisty i hráče do 12 bloků", "heals colonists and players within 12 blocks" },
            new[] { Rack, "stráže do 6 bloků dávají o 25 % větší zranění", "guards within 6 blocks deal 25% more damage" },
            new[] { Cart, "dílny do 6 bloků mají 15% šanci na kus navíc", "workshops within 6 blocks have a 15% chance of an extra product" },
            new[] { Scarecrow, "pole do 10 bloků dají při sklizni o 20 % víc", "fields within 10 blocks yield 20% more" },
            new[] { Stall, "každé ráno 3 body, nejvýš z 5 stánků", "3 points every morning, from 5 stalls at most" },
            new[] { Tavern, "v 18 h pivo pro každého desátého: 3 body za kus a rychlejší krok", "at 18:00 beer for every tenth: 3 points each and a quicker step" },
            new[] { Board, "pravým klikem otevře dění v kolonii", "right-click opens Colony Life" },
            new[] { Stone, "klikni na něj a přesuň se k jinému", "click it and travel to another one" }
        };

        /// <summary>A block that shoots by itself. Reach is how far around the target (or the block itself) the other victims may stand.</summary>
        private sealed class Weapon
        {
            public string Kind;
            public float Range;
            public float Damage;
            public long Pause;
            public string Ammo;
            public int ShotsPerAmmo;
            public string Sound;
            public int Others;
            public float OthersDamage;
            public float Reach;
            public bool Chain;
        }

        private static readonly Weapon[] Weapons =
        {
            new Weapon { Kind = Turret, Range = 18f, Damage = 60f, Pause = 4000, Ammo = "copperarrow", ShotsPerAmmo = 1, Sound = "bowShoot" },
            new Weapon { Kind = Ballista, Range = 26f, Damage = 250f, Pause = 8000, Ammo = "crossbowbolt", ShotsPerAmmo = 1, Sound = "bowShoot", Others = 3, OthersDamage = 125f, Reach = 2.5f },
            new Weapon { Kind = Coil, Range = 14f, Damage = 350f, Pause = 5000, Ammo = "ambrybattery", ShotsPerAmmo = 20, Sound = "ambryelectric", Others = 3, OthersDamage = 350f, Reach = 14f, Chain = true }
        };

        private const float SmokeRange = 9f;
        private const float SmokePace = .6f;
        private const long SmokeTime = 60000;
        private const string SmokeFuel = "ambrysmokeherbs";
        private const string Salve = "ambryhealingsalve";
        private const float SalveBelow = .4f;
        private const string Oil = "ambrycbdoil";
        private const float OilBelow = .7f;
        private const float OilHeals = .4f;
        private const float MedicinePerSecond = .5f;
        private const long TendInterval = 1000;
        private const string Beer = "ambrybarleybeer";
        private const int BeerPoints = 3;
        private const int PeoplePerBeer = 10;
        private const int BeersPerTavern = 30;
        private const float CheerPace = .08f;
        private const float DrillBonus = 1.10f;
        private const double ThriftChance = .05;
        private const double RotationChance = .10;
        private const double AimSaving = 1.0 / 3.0;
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
            // shortcut: not saved, so loading a world costs the rest of one battery per coil; save it if batteries ever get expensive
            public int Charge;
        }

        private static readonly Dictionary<NPCID, IMonster> smoked = new Dictionary<NPCID, IMonster>();
        private static readonly Dictionary<int, double> cheerTill = new Dictionary<int, double>();
        private static long salves;
        private static long beers;
        private long nextTending;
        private long lastTavernDay = -1;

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
            lastMarketDay = lastTavernDay = -1;
            salves = beers = 0;
            smoked.Clear();
            cheerTill.Clear();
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
            lastTavernDay = saved.Value<long?>("tavernDay") ?? -1;
            salves = saved.Value<long?>("salves") ?? 0;
            beers = saved.Value<long?>("beers") ?? 0;
            JObject cheer = saved["cheer"] as JObject;
            if (cheer != null)
            {
                foreach (KeyValuePair<string, JToken> pair in cheer)
                {
                    cheerTill[int.Parse(pair.Key)] = pair.Value.Value<double>();
                }
            }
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
            JObject cheer = new JObject();
            foreach (KeyValuePair<int, double> pair in cheerTill)
            {
                cheer[pair.Key.ToString()] = pair.Value;
            }
            data[SaveKey] = new JObject { { "tavernDay", lastTavernDay }, { "salves", salves }, { "beers", beers }, { "cheer", cheer }, { "shots", shots }, { "healed", healed }, { "extra", extra }, { "earned", earned }, { "marketDay", lastMarketDay }, { "list", list } };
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

        public static ColonyGroup GroupAt(Vector3Int position)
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

        private static Weapon WeaponOf(string kind)
        {
            for (int i = 0; i < Weapons.Length; i++)
            {
                if (Weapons[i].Kind == kind)
                {
                    return Weapons[i];
                }
            }
            return null;
        }

        /// <summary>Whether a colony has researched one of the permanent techniques.</summary>
        private static bool Knows(ColonyGroup group, string technique)
        {
            return group != null && group.ScienceData != null && new ScienceKey("ambry.tech_" + technique).IsCompleted(group.ScienceData);
        }

        /// <summary>Walking speed bonus after an evening in the tavern.</summary>
        public static float CheerOf(ColonyGroup group)
        {
            double till;
            return group != null && cheerTill.TryGetValue(group.ColonyGroupID.Value, out till) && TimeCycle.TotalHours < till ? CheerPace : 0f;
        }

        /// <summary>How far the nearest automatic weapon falls short of a place; infinity without them.</summary>
        public static float TurretGap(Vector3 place)
        {
            float best = float.PositiveInfinity;
            for (int i = 0; i < buildings.Count; i++)
            {
                Weapon weapon = WeaponOf(buildings[i].Kind);
                if (weapon != null)
                {
                    best = Mathf.Min(best, Vector3.Distance(buildings[i].Position.Vector, place) - weapon.Range);
                }
            }
            return best;
        }

        /// <summary>Damage per second against single targets of all automatic weapons of a group that have something to shoot.</summary>
        public static float PowerOf(ColonyGroup group)
        {
            float power = 0f;
            for (int i = 0; i < buildings.Count; i++)
            {
                Weapon weapon = WeaponOf(buildings[i].Kind);
                ItemTypes.ItemType ammo;
                if (weapon != null && ItemTypes.TryGetType(weapon.Ammo, out ammo) && (buildings[i].Charge > 0 || group.Stockpile.Contains(ammo.ItemIndex)) && GroupAt(buildings[i].Position) == group)
                {
                    power += weapon.Damage * 1000f / weapon.Pause;
                }
            }
            return power;
        }

        [ModLoader.ModCallback("ambrycolonists.buildings")]
        public void OnUpdate()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (now >= nextTending)
            {
                nextTending = now + TendInterval;
                Tend();
            }
            if (now < nextRound || buildings.Count == 0 && smoked.Count == 0)
            {
                return;
            }
            nextRound = now + Interval;
            for (int i = buildings.Count - 1; i >= 0; i--)
            {
                Building building = buildings[i];
                Weapon weapon = WeaponOf(building.Kind);
                if (weapon == null && building.Kind != Infirmary && building.Kind != Brazier)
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
                else if (weapon != null)
                {
                    Shoot(building, weapon, now);
                }
                else if (building.Kind == Infirmary)
                {
                    Heal(building);
                }
            }
            Smoke(now);
            SellAtMarket();
            ServeBeer();
        }

        /// <summary>Badly wounded colonists use a salve from the stockpile, less badly wounded ones CBD oil; field medicine heals the others slowly.</summary>
        private static void Tend()
        {
            ItemTypes.ItemType salve;
            bool known = ItemTypes.TryGetType(Salve, out salve);
            ItemTypes.ItemType oil;
            bool oilKnown = ItemTypes.TryGetType(Oil, out oil);
            Hashmap<ColonyID, Colony>.ValueEnumerator colonies = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator();
            while (colonies.MoveNext())
            {
                Colony colony = colonies.Current;
                ColonyGroup group = colony.ColonyGroup;
                if (group == null)
                {
                    continue;
                }
                bool medicine = Knows(group, "medicine");
                for (int i = 0; i < colony.Followers.Count; i++)
                {
                    NPCBase npc = colony.Followers[i];
                    if (!npc.IsValid || npc.health <= 0f || npc.health >= group.NPCHealthMax)
                    {
                        continue;
                    }
                    if (known && npc.health < group.NPCHealthMax * SalveBelow && group.Stockpile.TryRemove(salve.ItemIndex))
                    {
                        npc.health = group.NPCHealthMax;
                        salves++;
                    }
                    else if (oilKnown && npc.health < group.NPCHealthMax * OilBelow && group.Stockpile.TryRemove(oil.ItemIndex))
                    {
                        npc.health = Mathf.Min(group.NPCHealthMax, npc.health + group.NPCHealthMax * OilHeals);
                    }
                    else if (medicine)
                    {
                        npc.health = Mathf.Min(group.NPCHealthMax, npc.health + MedicinePerSecond * TendInterval / 1000f);
                    }
                }
            }
        }

        /// <summary>Slows zombies near burning braziers and lets them go again. A pace below 1 is left alone by Behaviour and by traps.</summary>
        private static void Smoke(long now)
        {
            List<IMonster> inside = new List<IMonster>();
            for (int i = 0; i < buildings.Count && MonsterTracker.Count > 0; i++)
            {
                Building brazier = buildings[i];
                if (brazier.Kind != Brazier)
                {
                    continue;
                }
                List<IMonster> near = MonstersNear(brazier.Position.Vector, SmokeRange, null, int.MaxValue, false);
                if (near.Count > 0 && now >= brazier.ReadyAt)
                {
                    ColonyGroup group = GroupAt(brazier.Position);
                    ItemTypes.ItemType fuel;
                    if (group == null || !ItemTypes.TryGetType(SmokeFuel, out fuel) || !group.Stockpile.TryRemove(fuel.ItemIndex))
                    {
                        continue;
                    }
                    brazier.ReadyAt = now + SmokeTime;         // it burns until then
                }
                inside.AddRange(near);
            }
            List<NPCID> left = new List<NPCID>();
            foreach (KeyValuePair<NPCID, IMonster> pair in smoked)
            {
                if (!pair.Value.IsValid || !inside.Contains(pair.Value))
                {
                    left.Add(pair.Key);
                }
            }
            for (int i = 0; i < left.Count; i++)
            {
                if (smoked[left[i]].IsValid)
                {
                    smoked[left[i]].SetSpeed(1f);
                }
                smoked.Remove(left[i]);
            }
            for (int i = 0; i < inside.Count; i++)
            {
                if (inside[i].MovementSpeedMultiplier >= 1f)
                {
                    inside[i].SetSpeed(SmokePace);
                    smoked[inside[i].ID] = inside[i];
                }
            }
        }

        /// <summary>Living monsters around a place, without the given one.</summary>
        private static List<IMonster> MonstersNear(Vector3 place, float range, IMonster except, int limit, bool visible)
        {
            List<IMonster> found = new List<IMonster>();
            foreach (KeyValuePair<NPCID, IMonster> pair in MonsterTracker.GetAllMonstersByID())
            {
                IMonster monster = pair.Value;
                if (found.Count < limit && monster != null && monster != except && monster.IsValid && monster.CurrentHealth > 0f && (monster.Position.Vector - place).sqrMagnitude <= range * range
                    && (!visible || VoxelPhysics.CanSee(place, monster.PositionToAimFor)))
                {
                    found.Add(monster);
                }
            }
            return found;
        }

        private static void Shoot(Building turret, Weapon weapon, long now)
        {
            if (now < turret.ReadyAt || MonsterTracker.Count == 0)
            {
                return;
            }
            Vector3Int eye = turret.Position.Add(0, 1, 0);
            IMonster target = Smarts.MostDangerous(eye.Vector, weapon.Range, null) ?? MonsterTracker.FindGuardTarget(eye, (int)weapon.Range, weapon.Damage, MonsterTracker.EMonsterFilter.Any);
            ColonyGroup group = target == null ? null : GroupAt(turret.Position);
            if (group == null || !TakeAmmo(turret, weapon, group))
            {
                turret.ReadyAt = now + Interval;
                return;
            }
            turret.ReadyAt = now + weapon.Pause;
            Vector3 start = turret.Position.Vector + Vector3.up * .45f;
            // Found before anybody is hit: a death changes the list of monsters.
            List<IMonster> others = weapon.Others == 0 ? new List<IMonster>() : MonstersNear(weapon.Chain ? eye.Vector : target.Position.Vector, weapon.Reach, target, weapon.Others, weapon.Chain);
            AudioManager.SendAudio(start, weapon.Sound);
            shots++;
            Vector3 from = Strike(start, target, weapon.Damage);
            for (int i = 0; i < others.Count; i++)
            {
                if (others[i].IsValid)
                {
                    from = Strike(weapon.Chain ? from : start, others[i], weapon.OthersDamage);
                }
            }
        }

        private static bool TakeAmmo(Building turret, Weapon weapon, ColonyGroup group)
        {
            if (turret.Charge > 0)
            {
                turret.Charge--;
                return true;
            }
            ItemTypes.ItemType ammo;
            if (!ItemTypes.TryGetType(weapon.Ammo, out ammo) || !group.Stockpile.Contains(ammo.ItemIndex))
            {
                return false;
            }
            if (!Knows(group, "volley") || Pipliz.Random.NextDouble(0.0, 1.0) >= AimSaving)
            {
                group.Stockpile.TryRemove(ammo.ItemIndex);
            }
            turret.Charge = weapon.ShotsPerAmmo - 1;
            return true;
        }

        /// <summary>Hits one monster and returns the place that was hit.</summary>
        private static Vector3 Strike(Vector3 start, IMonster target, float damage)
        {
            Vector3 aim = target.PositionToAimFor;
            Vector3 direction = (aim - start).normalized;
            ServerManager.SendParticleTrail(start + direction * .4f, target.ID, 1.5f);
            target.OnHit(damage, direction * 10f, null, ModLoader.OnHitData.EHitSourceType.Trap);
            return aim;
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
                int points = Trade(pair.Key, pair.Value * StallPoints);
                pair.Key.AddColonyPoints(points);
                earned += points;
            }
        }

        /// <summary>Points of a sale, half as many again with the merchants' guild.</summary>
        private static int Trade(ColonyGroup group, int points)
        {
            return Knows(group, "guild") ? points * 3 / 2 : points;
        }

        /// <summary>Every evening each tavern pours one beer for ten colonists, as long as there is beer.</summary>
        private void ServeBeer()
        {
            long day = (long)(TimeCycle.TotalHours / 24);
            ItemTypes.ItemType beer;
            if (day == lastTavernDay || TimeCycle.TimeOfDayHours < 18f || !ItemTypes.TryGetType(Beer, out beer))
            {
                return;
            }
            lastTavernDay = day;
            Dictionary<ColonyGroup, int> taverns = new Dictionary<ColonyGroup, int>();
            for (int i = 0; i < buildings.Count; i++)
            {
                ColonyGroup group = buildings[i].Kind == Tavern ? GroupAt(buildings[i].Position) : null;
                if (group != null)
                {
                    int count;
                    taverns.TryGetValue(group, out count);
                    taverns[group] = count + 1;
                }
            }
            foreach (KeyValuePair<ColonyGroup, int> pair in taverns)
            {
                ColonyGroup group = pair.Key;
                int people = 0;
                for (int c = 0; c < group.Colonies.Count; c++)
                {
                    people += group.Colonies[c].Followers.Count;
                }
                int wanted = Math.Min((people + PeoplePerBeer - 1) / PeoplePerBeer, pair.Value * BeersPerTavern);
                int poured = wanted > 0 ? group.Stockpile.TakeUpTo(beer.ItemIndex, wanted) : 0;
                if (poured == 0)
                {
                    continue;
                }
                int points = Trade(group, poured * BeerPoints);
                group.AddColonyPoints(points);
                beers += poured;
                cheerTill[group.ColonyGroupID.Value] = (day + 1) * 24 + 8;
                Chronicle.Tell(group, "Večer v hospodě: vypito " + poured + " piv, " + points + " bodů. Do rána všichni chodí svižněji.", "An evening in the tavern: " + poured + " beers, " + points + " points. Everybody walks quicker until morning.");
            }
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.rack")]
        public void OnMonsterHit(IMonster monster, ModLoader.OnHitData hit)
        {
            NPCBase npc = hit.HitSourceObject as NPCBase;
            if (npc == null || !(npc.Job is GuardJobInstance))
            {
                return;
            }
            if (HasNear(Rack, npc.Position, RackRange))
            {
                hit.ResultDamage *= RackBonus;
            }
            if (npc.Colony != null && Knows(npc.Colony.ColonyGroup, "drill"))
            {
                hit.ResultDamage *= DrillBonus;
            }
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.cart")]
        public void OnNPCCraftedRecipe(IJob job, Recipe recipe, List<RecipeResult> results)
        {
            BlockJobInstance shop = job as BlockJobInstance;
            // Wonders and workplaces are never doubled, only goods that are made quickly.
            if (shop == null || results.Count == 0 || recipe.Cooldown >= 300f)
            {
                return;
            }
            double chance = (HasNear(Cart, shop.Position, CartRange) ? CartChance : 0) + (job.Owner != null && Knows(job.Owner.ColonyGroup, "thrift") ? ThriftChance : 0);
            if (chance > 0 && Pipliz.Random.NextDouble(0.0, 1.0) < chance)
            {
                results.Add(results[0]);
                extra++;
            }
        }

        [ModLoader.ModCallback("ambrycolonists.buildings.field")]
        public void OnNPCGathered(IJob job, Vector3Int position, List<ItemTypes.ItemTypeDrops> results)
        {
            if (!(job is FarmAreaJob) || results.Count == 0)
            {
                return;
            }
            double chance = (HasNear(Scarecrow, position, FieldRange) ? FieldChance : 0) + (job.Owner != null && Knows(job.Owner.ColonyGroup, "rotation") ? RotationChance : 0);
            if (chance > 0 && Pipliz.Random.NextDouble(0.0, 1.0) < chance)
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
            string kind = World.TryGetTypeAt(position, out type) ? KindOf(type) : null;
            if (kind == Stone)
            {
                click.ConsumedType = PlayerClickedData.EConsumedType.TriggeredUI;
                Show(player);
            }
            else if (kind == Board && player.ActiveColonyGroup != null)
            {
                click.ConsumedType = PlayerClickedData.EConsumedType.TriggeredUI;
                Chronicle.Show(player);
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

        public static bool IsCzech(Players.Player player)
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
            rows.Add(Row(Text((cz ? "Zatím: výstřelů " : "So far: shots ") + shots + (cz ? ", ošetření " : ", treatments ") + healed + (cz ? ", kusů navíc " : ", extra goods ") + extra + (cz ? ", bodů z trhu " : ", market points ") + earned
                + (cz ? ", mastí " : ", salves ") + salves + (cz ? ", piv " : ", beers ") + beers, 760)));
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
