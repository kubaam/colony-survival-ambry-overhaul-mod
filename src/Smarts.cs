using System;
using System.Collections.Generic;
using ModLoaderInterfaces;
using Monsters;
using Jobs;
using NPC;
using Pipliz;
using Pipliz.Collections;
using Shared.Notifications;
using UnityEngine;
using Math = System.Math;

namespace AmbryColonists
{
    /// <summary>
    /// What the colony knows about the danger around it: which monsters walk towards a banner (where they kill colonists),
    /// an alarm when they come close, and a short report with advice every morning.
    /// </summary>
    public class Smarts : IOnUpdate, IOnMonsterDied, IOnNPCDied2
    {
        /// <summary>Monsters this close to a banner are shot first: the game lets them kill a colonist when they reach it.</summary>
        public const float DangerRadius = 22f;
        private const float AlarmRadius = 28f;
        private const long Interval = 500;
        private const long AlarmPause = 90000;
        private const float MorningHour = 7f;

        private struct Threat
        {
            public IMonster Monster;
            public float ToBanner;
            public ColonyGroup Group;
        }

        private sealed class Night
        {
            public int Killed;
            public int Lost;
            public int Alarmed;
            public long AlarmAt = -AlarmPause;            // the first alarm may come at once
            public double ReportedDay = -1;
        }

        private static readonly List<Threat> threats = new List<Threat>();
        private static readonly Dictionary<ColonyGroup, int> near = new Dictionary<ColonyGroup, int>();
        private static readonly Dictionary<ColonyGroup, Night> nights = new Dictionary<ColonyGroup, Night>();
        private long nextRound;

        /// <summary>Monsters close to a banner of this group.</summary>
        public static int NearBanner(ColonyGroup group)
        {
            int count;
            return group != null && near.TryGetValue(group, out count) ? count : 0;
        }

        /// <summary>The visible monster in range that is nearest to a banner, or null when none is in danger distance.</summary>
        public static IMonster MostDangerous(Vector3 eye, float range, Func<IMonster, bool> allowed)
        {
            IMonster best = null;
            float closest = DangerRadius;
            for (int i = 0; i < threats.Count; i++)
            {
                Threat threat = threats[i];
                if (threat.ToBanner < closest && threat.Monster.IsValid && (threat.Monster.PositionToAimFor - eye).sqrMagnitude < range * range
                    && (allowed == null || allowed(threat.Monster)) && VoxelPhysics.CanSee(eye, threat.Monster.PositionToAimFor))
                {
                    closest = threat.ToBanner;
                    best = threat.Monster;
                }
            }
            return best;
        }

        /// <summary>The group whose banner a monster was nearest to at the last check, or null.</summary>
        public static ColonyGroup GroupOf(IMonster monster)
        {
            for (int i = 0; i < threats.Count; i++)
            {
                if (threats[i].Monster == monster)
                {
                    return threats[i].Group;
                }
            }
            return null;
        }

        /// <summary>Distance of a monster to the nearest banner, or infinity when it is not in the list.</summary>
        public static float ToBanner(IMonster monster)
        {
            for (int i = 0; i < threats.Count; i++)
            {
                if (threats[i].Monster == monster)
                {
                    return threats[i].ToBanner;
                }
            }
            return float.PositiveInfinity;
        }

        [ModLoader.ModCallback("ambrycolonists.smarts")]
        public void OnUpdate()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (now < nextRound)
            {
                return;
            }
            nextRound = now + Interval;
            threats.Clear();
            near.Clear();
            foreach (KeyValuePair<NPCID, IMonster> pair in MonsterTracker.GetAllMonstersByID())
            {
                IMonster monster = pair.Value;
                if (monster == null || !monster.IsValid)
                {
                    continue;
                }
                ColonyGroup group;
                float distance = NearestBanner(monster.Position.Vector, out group);
                threats.Add(new Threat { Monster = monster, ToBanner = distance, Group = group });
                if (group != null && distance < AlarmRadius)
                {
                    int count;
                    near.TryGetValue(group, out count);
                    near[group] = count + 1;
                }
            }
            Hashmap<ColonyID, Colony>.ValueEnumerator colonies = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator();
            HashSet<ColonyGroup> seen = new HashSet<ColonyGroup>();
            while (colonies.MoveNext())
            {
                ColonyGroup group = colonies.Current.ColonyGroup;
                if (group != null && seen.Add(group))
                {
                    Watch(group, NightOf(group), now);
                }
            }
        }

        private static float NearestBanner(Vector3 position, out ColonyGroup group)
        {
            group = null;
            float best = float.PositiveInfinity;
            Hashmap<ColonyID, Colony>.ValueEnumerator colonies = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator();
            while (colonies.MoveNext())
            {
                Colony colony = colonies.Current;
                for (int i = 0; i < colony.Banners.Count; i++)
                {
                    float distance = Vector3.Distance(colony.Banners[i].Position.Vector, position);
                    if (distance < best)
                    {
                        best = distance;
                        group = colony.ColonyGroup;
                    }
                }
            }
            return best;
        }

        private static Night NightOf(ColonyGroup group)
        {
            Night night;
            if (!nights.TryGetValue(group, out night))
            {
                night = new Night { ReportedDay = Math.Floor(TimeCycle.TotalHours / 24) };
                nights[group] = night;
            }
            return night;
        }

        private static void Watch(ColonyGroup group, Night night, long now)
        {
            int count = NearBanner(group);
            if (count > 0 && now - night.AlarmAt > AlarmPause)
            {
                night.AlarmAt = now;
                night.Alarmed++;
                float closest = float.PositiveInfinity;
                for (int i = 0; i < threats.Count; i++)
                {
                    closest = threats[i].Group == group ? Mathf.Min(closest, threats[i].ToBanner) : closest;
                }
                Chronicle.Tell(group, "POPLACH: " + count + " zombie u praporu, nejbližší " + Mathf.RoundToInt(closest) + " bloků. Stráže je berou přednostně.",
                    "ALARM: " + count + " zombies near the banner, the closest " + Mathf.RoundToInt(closest) + " blocks away. Guards shoot them first.");
            }
            double day = Math.Floor(TimeCycle.TotalHours / 24);
            if (day > night.ReportedDay && TimeCycle.TimeOfDayHours >= MorningHour && TimeCycle.TimeOfDayHours < 12f)
            {
                night.ReportedDay = day;
                if (group.HasOnlineOwners())
                {
                    Report(group, night);
                }
                night.Killed = night.Lost = night.Alarmed = 0;
            }
        }

        /// <summary>What happened at night and the one or two things that matter most now.</summary>
        private static void Report(ColonyGroup group, Night night)
        {
            int attack = Chronicle.Attack(group);
            int defence = Chronicle.Defence(group);
            int people = 0;
            int beds = 0;
            for (int c = 0; c < group.Colonies.Count; c++)
            {
                people += group.Colonies[c].FollowerCount;
                beds += group.Colonies[c].GetBedCount();
            }
            string cz = "Ráno: v noci padlo zombie " + night.Killed + ", kolonistů " + night.Lost + ".";
            string en = "Morning: last night " + night.Killed + " zombies fell, and " + night.Lost + " colonists.";
            if (defence < attack)
            {
                int guards = Mathf.CeilToInt((attack - defence) / Mathf.Max(1f, Chronicle.TypicalGuard(group)));
                cz += " Noční obrana nestačí: přidej asi " + guards + " nočních stráží nebo automatických kuší.";
                en += " The night defence is too weak: add about " + guards + " night guards or automatic crossbows.";
            }
            int gap = Uncovered(group);
            if (gap > 0)
            {
                cz += " Žádná noční stráž ani kuše nedostřelí k praporu, chybí " + gap + " bloků. Zombie u praporu zabíjejí lidi: postav obranu blíž.";
                en += " No night guard or crossbow reaches the banner, " + gap + " blocks are missing. Zombies at the banner kill people: build defence closer.";
            }
            long meals = group.Stockpile.TotalMeals;
            if (meals < people * 2L)
            {
                cz += " Jídla je na méně než 2 dny (" + meals + " porcí pro " + people + " lidí).";
                en += " Food lasts less than 2 days (" + meals + " meals for " + people + " people).";
            }
            if (beds < people)
            {
                cz += " Chybí " + (people - beds) + " postelí.";
                en += " " + (people - beds) + " beds are missing.";
            }
            if (defence >= attack && gap <= 0 && meals >= people * 2L && beds >= people)
            {
                cz += " Obrana, jídlo i postele jsou v pořádku.";
                en += " Defence, food and beds are all fine.";
            }
            Chronicle.Tell(group, cz, en);
        }

        /// <summary>Blocks by which the nearest night defence falls short of a banner, 0 when one covers every banner.</summary>
        private static int Uncovered(ColonyGroup group)
        {
            int worst = 0;
            for (int c = 0; c < group.Colonies.Count; c++)
            {
                Colony colony = group.Colonies[c];
                for (int b = 0; b < colony.Banners.Count; b++)
                {
                    Vector3 banner = colony.Banners[b].Position.Vector;
                    float best = Buildings.TurretGap(banner);
                    for (int i = 0; i < colony.Followers.Count; i++)
                    {
                        GuardJobInstance guard = colony.Followers[i].Job as GuardJobInstance;
                        GuardJobSettings settings = guard == null ? null : guard.Settings as GuardJobSettings;
                        if (settings != null && settings.SleepType == GuardJobSettings.EGuardSleepType.Day)
                        {
                            best = Mathf.Min(best, Vector3.Distance(guard.Position.Vector, banner) - settings.Range);
                        }
                    }
                    worst = Mathf.Max(worst, float.IsInfinity(best) ? 0 : Mathf.CeilToInt(best));
                }
            }
            return worst;
        }

        public void OnMonsterDied(IMonster monster)
        {
            for (int i = 0; i < threats.Count; i++)
            {
                if (threats[i].Monster == monster && threats[i].Group != null)
                {
                    NightOf(threats[i].Group).Killed++;
                    return;
                }
            }
        }

        public void OnNPCDied2(NPCBase npc, NPCDeath.EReason reason)
        {
            if (npc.Colony != null && npc.Colony.ColonyGroup != null && (reason == NPCDeath.EReason.Monster || reason == NPCDeath.EReason.Banner))
            {
                NightOf(npc.Colony.ColonyGroup).Lost++;
            }
        }
    }
}
