using System;
using System.Collections.Generic;
using ModLoaderInterfaces;
using Monsters;
using NetworkUI;
using NetworkUI.Items;
using Newtonsoft.Json.Linq;
using NPC;
using Pipliz;
using Pipliz.Collections;
using Shared.Notifications;
using UnityEngine;

namespace AmbryColonists
{
    /// <summary>
    /// The long story of a colony: a title that grows with it, milestones that pay out once, four seasons of seven days
    /// with their own bonus, and a blood moon on the last day of every week. Kills and losses are counted for good.
    /// </summary>
    public class Saga : IOnUpdate, IOnSaveWorldMisc, IOnLoadWorldMisc, IOnConstructInventoryManageColonyUI, IOnPlayerPushedNetworkUIButton, IOnMonsterDied, IOnNPCDied2
    {
        private const string SaveKey = "ambrycolonists.saga";
        private const string Button = "ambrycolonists.saga.";
        private const int SeasonDays = 7;
        private const int MoonPeople = 20;
        private const float MoonHour = 21f;
        private const float MoonShare = .5f;

        private sealed class State
        {
            public double FirstDay = -1;
            public double GreetedDay = -1;
            public int Season = -1;
            public long Kills;
            public int Lost;
            public int BestNight;
            public int NightKills;
            public HashSet<string> Milestones = new HashSet<string>();
            public bool Moons = true;
            public double MoonDay = -1;
            public bool MoonFighting;
            public int MoonKills;
            public int MoonLosses;
            public int MoonsSurvived;
            public int Trip = -1;
            public double TripBack;
            public int Trips;
            public int Hunt;
            public int Hunts;
            public double FeastReady;
            public int Feasts;
            public List<string> History = new List<string>();
            public int Chapter;
            public bool ChapterShown;
        }

        private const int HistoryLength = 6;

        /// <summary>Lines of one morning, sent as a single chat message instead of a burst.</summary>
        private sealed class News
        {
            public readonly List<string> Czech = new List<string>();
            public readonly List<string> English = new List<string>();

            public void Add(string czech, string english)
            {
                Czech.Add(czech);
                English.Add(english);
            }
        }

        /// <summary>Writes a line into the colony's chronicle on the Saga screen: "day|czech|english", newest first.</summary>
        public static void Note(ColonyGroup group, string czech, string english)
        {
            State state = StateOf(group);
            long day = (long)(System.Math.Floor(TimeCycle.TotalHours / 24) - System.Math.Max(0, state.FirstDay) + 1);
            state.History.Insert(0, day + "|" + czech.Replace("|", "/") + "|" + english.Replace("|", "/"));
            if (state.History.Count > HistoryLength)
            {
                state.History.RemoveRange(HistoryLength, state.History.Count - HistoryLength);
            }
        }

        private const double FeastPause = 48;
        private const double FeastHours = 8;

        private static readonly string[] TripCz = { "Les", "Hory", "Ruiny" };
        private static readonly string[] TripEn = { "Forest", "Mountains", "Ruins" };
        private static readonly int[] TripHours = { 8, 12, 16 };

        /// <summary>A milestone: what is counted, the amount that reaches it, points and a gift "name,amount".</summary>
        private struct Milestone
        {
            public string Key;
            public string Measure;
            public long Goal;
            public int Points;
            public string Gift;
            public string Czech;
            public string English;

            public Milestone(string measure, long goal, int points, string gift, string czech, string english)
            {
                Key = measure + goal;
                Measure = measure;
                Goal = goal;
                Points = points;
                Gift = gift;
                Czech = czech;
                English = english;
            }
        }

        private static readonly Milestone[] Milestones =
        {
            new Milestone("people", 20, 20, "bread,30", "Osada: 20 kolonistů", "Hamlet: 20 colonists"),
            new Milestone("people", 50, 40, "ambrystreetlamp,6", "Vesnice: 50 kolonistů", "Village: 50 colonists"),
            new Milestone("people", 100, 60, "ambrymarketstall,2", "Městečko: 100 kolonistů", "Town: 100 colonists"),
            new Milestone("people", 200, 100, "goldingot,30", "Město: 200 kolonistů", "City: 200 colonists"),
            new Milestone("people", 400, 150, "steelingot,60", "Velkoměsto: 400 kolonistů", "Metropolis: 400 colonists"),
            new Milestone("days", 7, 15, "planks,100", "První týden", "The first week"),
            new Milestone("days", 30, 40, "copperingot,60", "Měsíc kolonie", "A month of the colony"),
            new Milestone("days", 100, 120, "goldingot,40", "Sto dní", "A hundred days"),
            new Milestone("kills", 500, 25, "torch,40", "500 padlých monster", "500 monsters fallen"),
            new Milestone("kills", 2500, 60, "bronzeingot,40", "2 500 padlých monster", "2,500 monsters fallen"),
            new Milestone("kills", 10000, 150, "steelingot,40", "10 000 padlých monster", "10,000 monsters fallen"),
            new Milestone("science", 25, 30, "ambrysignpost,4", "25 objevů", "25 discoveries"),
            new Milestone("science", 60, 80, "goldingot,25", "60 objevů", "60 discoveries"),
            new Milestone("orders", 10, 40, "ambryberrypie,40", "10 zakázek", "10 orders"),
            new Milestone("orders", 40, 100, "ambrytrophy,1", "40 zakázek", "40 orders"),
            new Milestone("wonders", 4, 200, "ambrytrophy,2", "Všechny čtyři divy", "All four wonders"),
            new Milestone("moons", 1, 30, "ambrytrophy,1", "První krvavý měsíc", "The first blood moon"),
            new Milestone("moons", 5, 100, "goldingot,40", "Pět krvavých měsíců", "Five blood moons"),
            new Milestone("feasts", 5, 40, "ambryflowerpot,8", "Pět slavností", "Five feasts"),
            new Milestone("hunts", 7, 60, "ambrystreetlamp,6", "Sedm splněných lovů", "Seven hunts done"),
            new Milestone("trips", 5, 40, "ambryhedge,40", "Pět výprav", "Five expeditions"),
            new Milestone("night", 150, 50, "ambryscarecrow,4", "150 monster za jednu noc", "150 monsters in one night")
        };

        private static readonly string[] SeasonCz = { "Jaro", "Léto", "Podzim", "Zima" };
        private static readonly string[] SeasonEn = { "Spring", "Summer", "Autumn", "Winter" };
        private static readonly string[] TitleCz = { "Tábor", "Osada", "Vesnice", "Městečko", "Město", "Velkoměsto" };
        private static readonly string[] TitleEn = { "Camp", "Hamlet", "Village", "Town", "City", "Metropolis" };
        private static readonly int[] TitlePeople = { 0, 20, 50, 100, 200, 400 };

        private static readonly Dictionary<int, State> states = new Dictionary<int, State>();
        private static JObject loaded;
        private long nextRound;
        private static bool logged;

        public static int SeasonOf(double day)
        {
            return (int)(day / SeasonDays) % 4;
        }

        /// <summary>0 clear, 1 cloudy, 2 overcast, 3 morning fog. Must match Visuals.Weather in the client add-on.</summary>
        public static int WeatherOf(double day)
        {
            uint hash = unchecked((uint)(long)day * 0x9E3779B1u);                  // murmur3 finalizer: neighbouring days must differ
            hash ^= hash >> 16;
            hash = unchecked(hash * 0x85EBCA6Bu);
            hash ^= hash >> 13;
            hash = unchecked(hash * 0xC2B2AE35u);
            hash ^= hash >> 16;
            int roll = (int)(hash % 100u);
            int season = SeasonOf(day);
            int[] limits = season == 3 ? new[] { 35, 55, 75 } : season == 1 ? new[] { 8, 15, 45 } : new[] { 15, 30, 55 };
            return roll < limits[0] ? 2 : roll < limits[1] ? 3 : roll < limits[2] ? 1 : 0;
        }

        private static int FeastMeals(int people)
        {
            return Mathf.Clamp(people / 2, 20, 150);
        }

        private static bool IsMoonDay(double day)
        {
            return day % SeasonDays == SeasonDays - 1;
        }

        /// <summary>Spring makes everybody walk five percent faster.</summary>
        public static float PaceBonus()
        {
            return SeasonOf(System.Math.Floor(TimeCycle.TotalHours / 24)) == 0 ? .05f : 0f;
        }

        public void OnLoadWorldMisc(JObject data)
        {
            states.Clear();
            loaded = data == null ? null : data[SaveKey] as JObject;
        }

        public void OnSaveWorldMisc(JObject data)
        {
            JObject all = loaded == null ? new JObject() : (JObject)loaded.DeepClone();
            foreach (KeyValuePair<int, State> pair in states)
            {
                all[pair.Key.ToString()] = JObject.FromObject(pair.Value);
            }
            data[SaveKey] = all;
        }

        private static State StateOf(ColonyGroup group)
        {
            int id = group.ColonyGroupID.Value;
            State state;
            if (!states.TryGetValue(id, out state))
            {
                JToken saved = loaded == null ? null : loaded[id.ToString()];
                state = saved == null ? new State() : saved.ToObject<State>();
                states[id] = state;
            }
            return state;
        }

        [ModLoader.ModCallback("ambrycolonists.saga")]
        public void OnUpdate()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (now < nextRound)
            {
                return;
            }
            nextRound = now + 3000;
            HashSet<int> visited = new HashSet<int>();
            Hashmap<ColonyID, Colony>.ValueEnumerator colonies = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator();
            while (colonies.MoveNext())
            {
                ColonyGroup group = colonies.Current.ColonyGroup;
                if (group != null && group.Colonies.Count > 0 && group.HasOnlineOwners() && visited.Add(group.ColonyGroupID.Value))
                {
                    Live(group, StateOf(group));
                }
            }
        }

        private static void Live(ColonyGroup group, State state)
        {
            double day = System.Math.Floor(TimeCycle.TotalHours / 24);
            float hour = TimeCycle.TimeOfDayHours;
            if (state.FirstDay < 0)
            {
                state.FirstDay = day;
            }
            if (!logged)
            {
                logged = true;
                Log.Write("Ambry Colonists: saga day " + day + ", hour " + hour.ToString("0.00") + ", season " + SeasonEn[SeasonOf(day)] + ", blood moon in " + (SeasonDays - 1 - day % SeasonDays) + " days");
            }
            if (state.GreetedDay < day && hour >= 7.2f && hour < 20f)
            {
                state.GreetedDay = day;
                Morning(group, state, day);
            }
            RunMoon(group, state, day, hour);
            RunStory(group, state, day);
            if (state.Trip >= 0 && TimeCycle.TotalHours >= state.TripBack)
            {
                ComeBack(group, state);
            }
            CheckMilestones(group, state, day);
        }

        private static int People(ColonyGroup group)
        {
            int people = 0;
            for (int c = 0; c < group.Colonies.Count; c++)
            {
                people += group.Colonies[c].FollowerCount;
            }
            return people;
        }

        private static int TitleIndex(int people)
        {
            int title = 0;
            while (title + 1 < TitlePeople.Length && people >= TitlePeople[title + 1])
            {
                title++;
            }
            return title;
        }

        /// <summary>A new season with its gift, the best fight of last night, and a warning before a blood moon.</summary>
        private static void Morning(ColonyGroup group, State state, double day)
        {
            News news = new News();
            if (state.NightKills > state.BestNight)
            {
                state.BestNight = state.NightKills;
            }
            if (state.Hunt > 0 && state.NightKills >= state.Hunt)
            {
                int bounty = 10 + state.Hunt / 5;
                group.AddColonyPoints(bounty);
                Chronicle.Give(group, Chronicle.PickGift(Chronicle.TierOf(group)));
                state.Hunts++;
                news.Add("Noční lov splněn: " + state.NightKills + " z " + state.Hunt + " monster. Odměna: " + bounty + " bodů a dárek.",
                    "Night hunt done: " + state.NightKills + " of " + state.Hunt + " monsters. Reward: " + bounty + " points and a gift.");
            }
            int lastNight = state.NightKills;
            state.NightKills = 0;
            state.Hunt = lastNight < 10 ? 0 : Mathf.CeilToInt(lastNight * 1.15f / 5f) * 5;
            if (state.Hunt > 0)
            {
                news.Add("Dnešní noční lov: skolit " + state.Hunt + " monster. Odměna: " + (10 + state.Hunt / 5) + " bodů a dárek.",
                    "Tonight's hunt: bring down " + state.Hunt + " monsters. Reward: " + (10 + state.Hunt / 5) + " points and a gift.");
            }
            int season = SeasonOf(day);
            int people = People(group);
            if (season != state.Season)
            {
                state.Season = season;
                Note(group, "Začalo období: " + SeasonCz[season], "Season began: " + SeasonEn[season]);
                int share = Mathf.Clamp(people, 20, 250);
                switch (season)
                {
                    case 0:
                        Chronicle.Give(group, "sapling," + share / 5);
                        news.Add("Přišlo jaro! Týden chodí všichni o 5 % rychleji a sázeči dostali sazenice.", "Spring has come! For a week everybody walks 5% faster, and the planters got saplings.");
                        break;
                    case 1:
                        Chronicle.StartFeast(group, 12);
                        news.Add("Léto! Kolonie slaví slunovrat: 12 hodin chodí všichni o 15 % rychleji.", "Summer! The colony celebrates midsummer: everybody walks 15% faster for 12 hours.");
                        break;
                    case 2:
                        Chronicle.Give(group, "wheat," + share);
                        Chronicle.Give(group, "berry," + share);
                        Chronicle.Give(group, "flax," + share / 2);
                        news.Add("Podzim! Sklizeň dožínek přinesla do skladu pšenici, bobule a len.", "Autumn! The harvest festival filled the stockpile with wheat, berries and flax.");
                        break;
                    default:
                        Chronicle.Give(group, "firewood," + share / 2);
                        Chronicle.Give(group, "coalore," + share / 3);
                        news.Add("Zima! Kolonisté nanosili dříví a uhlí. Krvavé měsíce teď dávají dvojnásobnou odměnu.", "Winter! Colonists stocked firewood and coal. Blood moons now pay double.");
                        break;
                }
            }
            switch (WeatherOf(day))
            {
                case 2:
                    news.Add(season == 3 ? "Dnes je zataženo a sněží." : "Dnes je zataženo, přijde déšť.", season == 3 ? "Overcast today, with snow." : "Overcast today, rain is coming.");
                    break;
                case 3:
                    news.Add("Ráno leží nad krajem hustá mlha. Do desáté se zvedne.", "A thick fog lies over the land this morning. It lifts by ten.");
                    break;
            }
            if (IsMoonDay(day) && state.Moons && people >= MoonPeople)
            {
                news.Add("Dnes v noci vyjde krvavý měsíc! Ve 21:00 přijde velká vlna navíc. Za každé monstrum je odměna, beze ztrát i trofej.",
                    "A blood moon rises tonight! A big extra wave comes at 21:00. Every monster pays a bounty, and no losses earn a trophy.");
            }
            if (news.Czech.Count > 0)
            {
                Chronicle.Tell(group, "Ráno v kolonii: " + string.Join(" ", news.Czech.ToArray()), "Colony morning: " + string.Join(" ", news.English.ToArray()));
            }
        }

        private static void RunMoon(ColonyGroup group, State state, double day, float hour)
        {
            if (!state.MoonFighting && state.Moons && IsMoonDay(day) && state.MoonDay < day && hour >= MoonHour && People(group) >= MoonPeople)
            {
                state.MoonDay = day;
                state.MoonFighting = true;
                state.MoonKills = 0;
                state.MoonLosses = 0;
                float health = Mathf.Max(2000f, Chronicle.Defence(group) * MoonShare) * (1f + .1f * Mathf.Min(state.MoonsSurvived, 10));
                Colony colony = group.Colonies[0];
                float boss = Chronicle.Send(colony, health * .4f, true);
                Chronicle.Send(colony, health - boss, false);
                Chronicle.Tell(group, "Krvavý měsíc vychází. Monstra se valí ke kolonii!", "The blood moon is up. Monsters pour towards the colony!");
            }
            else if (state.MoonFighting && day > state.MoonDay && hour >= 6f && hour < 20f)
            {
                state.MoonFighting = false;
                bool winter = SeasonOf(state.MoonDay) == 3;
                int points = Mathf.Min(200, 20 + state.MoonKills / 4) * (winter ? 2 : 1);
                group.AddColonyPoints(points);
                Chronicle.Give(group, Chronicle.PickGift(Chronicle.TierOf(group) + 3));
                Note(group, "Krvavý měsíc: " + state.MoonKills + " monster, ztrát " + state.MoonLosses, "Blood moon: " + state.MoonKills + " monsters, " + state.MoonLosses + " lost");
                if (state.MoonLosses == 0)
                {
                    state.MoonsSurvived++;
                    Chronicle.Give(group, "ambrytrophy,1");
                    Chronicle.Tell(group, "Krvavý měsíc přečkán beze ztrát! Padlo " + state.MoonKills + " monster. Odměna: " + points + " bodů, trofej a dárek.",
                        "The blood moon passed without losses! " + state.MoonKills + " monsters fell. Reward: " + points + " points, a trophy and a gift.");
                }
                else
                {
                    Chronicle.Tell(group, "Krvavý měsíc zapadl. Padlo " + state.MoonKills + " monster a " + state.MoonLosses + " kolonistů. Odměna: " + points + " bodů a dárek.",
                        "The blood moon has set. " + state.MoonKills + " monsters and " + state.MoonLosses + " colonists fell. Reward: " + points + " points and a gift.");
                }
            }
        }

        private static int TripMeals(int people)
        {
            return Mathf.Clamp(people / 4, 15, 80);
        }

        private static void ComeBack(ColonyGroup group, State state)
        {
            int trip = state.Trip;
            state.Trip = -1;
            Note(group, "Výprava se vrátila: " + TripCz[trip], "Expedition returned: " + TripEn[trip]);
            state.Trips++;
            int share = Mathf.Clamp(People(group), 20, 250);
            switch (trip)
            {
                case 0:
                    Chronicle.Give(group, "logtemperate," + share);
                    Chronicle.Give(group, "leather," + share / 4);
                    Chronicle.Give(group, "berry," + share);
                    Chronicle.Tell(group, "Výprava se vrátila z lesa: dřevo, kůže a bobule jsou ve skladu.", "The expedition came back from the forest: wood, leather and berries are in the stockpile.");
                    break;
                case 1:
                    Chronicle.Give(group, "ironore," + share / 2);
                    Chronicle.Give(group, "coalore," + share / 2);
                    Chronicle.Give(group, "goldore," + share / 6);
                    Chronicle.Tell(group, "Výprava se vrátila z hor: železná ruda, uhlí a zlatá ruda jsou ve skladu.", "The expedition came back from the mountains: iron ore, coal and gold ore are in the stockpile.");
                    break;
                default:
                    if (Pipliz.Random.NextFloat(0f, 1f) < .3f)
                    {
                        Chronicle.Tell(group, "Výprava se vrátila z ruin s prázdnou. Příště možná víc štěstí.", "The expedition came back from the ruins empty-handed. Better luck next time.");
                        break;
                    }
                    string[] first = Chronicle.PickGift(Chronicle.TierOf(group) + 4).Split(',');
                    Chronicle.Give(group, first[0] + "," + first[1]);
                    Chronicle.Give(group, Chronicle.PickGift(Chronicle.TierOf(group) + 4));
                    group.AddColonyPoints(40);
                    Chronicle.Tell(group, "Výprava našla v ruinách poklad! +40 bodů, " + first[1] + "× {0} a další dárek.", "The expedition found a treasure in the ruins! +40 points, " + first[1] + "× {0} and another gift.", first[0]);
                    break;
            }
        }

        private static long Measure(ColonyGroup group, State state, string measure, double day)
        {
            switch (measure)
            {
                case "people": return People(group);
                case "days": return (long)(day - state.FirstDay);
                case "kills": return state.Kills;
                case "science": return group.ScienceData == null ? 0 : group.ScienceData.CompletedScience.Count;
                case "orders": return Chronicle.OrdersDone(group);
                case "wonders": return Chronicle.WondersBuilt(group);
                case "moons": return state.MoonsSurvived;
                case "trips": return state.Trips;
                case "hunts": return state.Hunts;
                case "feasts": return state.Feasts;
                case "night": return System.Math.Max(state.BestNight, state.NightKills);
                default: return 0;
            }
        }

        private static bool ChapterDone(ColonyGroup group, State state, Story.Chapter chapter, double day)
        {
            for (int i = 0; i < chapter.Goals.Length; i++)
            {
                long have, need;
                Story.Progress(group, chapter.Goals[i], measure => Measure(group, state, measure, day), out have, out need);
                if (have < need)
                {
                    return false;
                }
            }
            return true;
        }

        /// <summary>Opens the current chapter with its text, and closes it with a reward once all three goals are met: one step per round.</summary>
        private static void RunStory(ColonyGroup group, State state, double day)
        {
            if (state.Chapter >= Story.Chapters.Length)
            {
                if (!state.ChapterShown)
                {
                    state.ChapterShown = true;
                    Note(group, "Příběh dopsán", "The story is complete");
                    Chronicle.Tell(group, Story.EpilogueCz, Story.EpilogueEn);
                }
                return;
            }
            if (!state.ChapterShown && ChapterDone(group, state, Story.Chapters[state.Chapter], day))
            {
                // A colony that already lived through chapters gets them in one message instead of a burst.
                int first = state.Chapter;
                long caught = 0;
                while (state.Chapter < Story.Chapters.Length && ChapterDone(group, state, Story.Chapters[state.Chapter], day))
                {
                    caught += 25 * (state.Chapter + 1);
                    Chronicle.Give(group, Story.Chapters[state.Chapter].Gift);
                    state.Chapter++;
                }
                group.AddColonyPoints(caught);
                Note(group, "Kapitoly " + (first + 1) + " až " + state.Chapter + " už za sebou", "Chapters " + (first + 1) + " to " + state.Chapter + " already lived");
                Chronicle.Tell(group, "PŘÍBĚH: kolonie už prožila kapitoly " + (first + 1) + " až " + state.Chapter + ". Odměny: " + caught + " bodů a jejich dárky ve skladu.",
                    "STORY: the colony has already lived through chapters " + (first + 1) + " to " + state.Chapter + ". Rewards: " + caught + " points, and their gifts are in the stockpile.");
                return;
            }
            Story.Chapter chapter = Story.Chapters[state.Chapter];
            if (!state.ChapterShown)
            {
                state.ChapterShown = true;
                Note(group, "Kapitola " + chapter.TitleCz, "Chapter " + chapter.TitleEn);
                Chronicle.Tell(group, "PŘÍBĚH, kapitola " + chapter.TitleCz + ": " + chapter.TextCz + " Úkoly: " + string.Join(", ", chapter.GoalsCz) + ".",
                    "STORY, chapter " + chapter.TitleEn + ": " + chapter.TextEn + " Goals: " + string.Join(", ", chapter.GoalsEn) + ".");
                return;
            }
            if (!ChapterDone(group, state, chapter, day))
            {
                return;
            }
            int points = 25 * (state.Chapter + 1);
            group.AddColonyPoints(points);
            Chronicle.Give(group, chapter.Gift);
            string[] gift = chapter.Gift.Split(',');
            Chronicle.Tell(group, "Kapitola " + chapter.TitleCz + " je u konce! Odměna: " + points + " bodů a " + gift[1] + "× {0}.",
                "Chapter " + chapter.TitleEn + " is complete! Reward: " + points + " points and " + gift[1] + "× {0}.", gift[0]);
            state.Chapter++;
            state.ChapterShown = false;
        }

        private static void CheckMilestones(ColonyGroup group, State state, double day)
        {
            for (int i = 0; i < Milestones.Length; i++)
            {
                Milestone milestone = Milestones[i];
                if (state.Milestones.Contains(milestone.Key) || Measure(group, state, milestone.Measure, day) < milestone.Goal)
                {
                    continue;
                }
                state.Milestones.Add(milestone.Key);
                Note(group, "Milník: " + milestone.Czech, "Milestone: " + milestone.English);
                group.AddColonyPoints(milestone.Points);
                Chronicle.Give(group, milestone.Gift);
                string[] gift = milestone.Gift.Split(',');
                Chronicle.Tell(group, "MILNÍK: " + milestone.Czech + "! Odměna: " + milestone.Points + " bodů a " + gift[1] + "× {0}.",
                    "MILESTONE: " + milestone.English + "! Reward: " + milestone.Points + " points and " + gift[1] + "× {0}.", gift[0]);
            }
        }

        public void OnMonsterDied(IMonster monster)
        {
            ColonyGroup group = Smarts.GroupOf(monster);
            if (group == null)
            {
                return;
            }
            State state = StateOf(group);
            state.Kills++;
            state.NightKills++;
            if (state.MoonFighting)
            {
                state.MoonKills++;
            }
        }

        public void OnNPCDied2(NPCBase npc, NPCDeath.EReason reason)
        {
            if (npc.Colony == null || npc.Colony.ColonyGroup == null || (reason != NPCDeath.EReason.Monster && reason != NPCDeath.EReason.Banner))
            {
                return;
            }
            State state = StateOf(npc.Colony.ColonyGroup);
            state.Lost++;
            if (state.MoonFighting)
            {
                state.MoonLosses++;
            }
        }

        [ModLoader.ModCallback("ambrycolonists.saga.screen", 899f)]
        public void OnConstructInventoryManageColonyUI(Players.Player player, NetworkMenu menu, ValueTuple<Table, Table> tables)
        {
            if (player.ActiveColonyGroup == null)
            {
                return;
            }
            bool cz = Chronicle.IsCzech(player);
            State state = StateOf(player.ActiveColonyGroup);
            int title = TitleIndex(People(player.ActiveColonyGroup));
            int season = SeasonOf(System.Math.Floor(TimeCycle.TotalHours / 24));
            tables.Item1.Rows.Add(Chronicle.Row(Chronicle.Text((cz ? TitleCz[title] : TitleEn[title]) + ", " + (cz ? SeasonCz[season] : SeasonEn[season]) + (cz ? ", milníky " : ", milestones ") + state.Milestones.Count + "/" + Milestones.Length, 300),
                Press("open", cz ? "Sága kolonie" : "Colony Saga", true, 160)));
        }

        private static ValueTuple<IItem, int> Press(string action, string text, bool enabled, int width)
        {
            return new ValueTuple<IItem, int>(new ButtonCallback(Button + action, new LabelData(text, ELabelAlignment.MiddleCenter, 15, LabelData.ELocalizationType.None), width - 4, 28, ButtonCallback.EOnClickActions.None, null, 0f, 0f, enabled), width);
        }

        private static void Show(Players.Player player)
        {
            ColonyGroup group = player.ActiveColonyGroup;
            State state = StateOf(group);
            bool cz = Chronicle.IsCzech(player);
            double day = System.Math.Floor(TimeCycle.TotalHours / 24);
            int people = People(group);
            int title = TitleIndex(people);
            int season = SeasonOf(day);
            int toMoon = (int)(SeasonDays - 1 - day % SeasonDays);
            NetworkMenu menu = new NetworkMenu { TextColor = Color.black, Width = 780, Height = 820, ForceClosePopups = true };
            menu.LocalStorage["header"] = cz ? "Sága kolonie" : "Colony Saga";
            List<IItem> rows = menu.Items;
            string next = title + 1 < TitlePeople.Length ? (cz ? " (další titul od " : " (next title at ") + TitlePeople[title + 1] + ")" : "";
            if (state.Chapter < Story.Chapters.Length)
            {
                Story.Chapter chapter = Story.Chapters[state.Chapter];
                rows.Add(Chronicle.Heading((cz ? "Příběh, kapitola " : "Story, chapter ") + (cz ? chapter.TitleCz : chapter.TitleEn) + " (" + (state.Chapter + 1) + "/" + Story.Chapters.Length + ")"));
                foreach (string line in Wrap(cz ? chapter.TextCz : chapter.TextEn, 100))
                {
                    rows.Add(Chronicle.Row(Chronicle.Text(line, 740)));
                }
                List<ValueTuple<IItem, int>> goals = new List<ValueTuple<IItem, int>>();
                for (int i = 0; i < chapter.Goals.Length; i++)
                {
                    long have, need;
                    Story.Progress(group, chapter.Goals[i], measure => Measure(group, state, measure, day), out have, out need);
                    string text = (cz ? chapter.GoalsCz[i] : chapter.GoalsEn[i]);
                    goals.Add(Chronicle.Text((have >= need ? "[x] " : "[ ] ") + text + (have >= need || need == 1 ? "" : " (" + have + ")"), 246));
                }
                rows.Add(Chronicle.Row(goals.ToArray()));
            }
            else
            {
                rows.Add(Chronicle.Heading(cz ? "Příběh je dopsán" : "The story is complete"));
                rows.Add(Chronicle.Row(Chronicle.Text(cz ? Story.EpilogueCz : Story.EpilogueEn, 740)));
            }
            rows.Add(Chronicle.Heading((cz ? TitleCz[title] : TitleEn[title]) + ", " + people + (cz ? " kolonistů" : " colonists") + next));
            rows.Add(Chronicle.Row(Chronicle.Text((cz ? "Den kolonie: " : "Colony day: ") + (long)(day - state.FirstDay + 1) + ", " + (cz ? SeasonCz[season] : SeasonEn[season])
                + (cz ? ", den " : ", day ") + (int)(day % SeasonDays + 1) + "/" + SeasonDays + ". " + SeasonHint(season, cz), 740)));
            rows.Add(Chronicle.Row(Chronicle.Text((cz ? "Padlých monster: " : "Monsters fallen: ") + state.Kills + (cz ? ", nejlepší noc: " : ", best night: ") + System.Math.Max(state.BestNight, state.NightKills)
                + (cz ? ", ztracených kolonistů: " : ", colonists lost: ") + state.Lost + (cz ? ", objevů: " : ", discoveries: ") + (group.ScienceData == null ? 0 : group.ScienceData.CompletedScience.Count), 740)));
            rows.Add(Chronicle.Row(Chronicle.Text(state.Hunt > 0
                ? (cz ? "Noční lov: " + state.NightKills + " / " + state.Hunt + " monster, splněno lovů: " + state.Hunts : "Night hunt: " + state.NightKills + " / " + state.Hunt + " monsters, hunts done: " + state.Hunts)
                : (cz ? "Noční lov začne ráno po noci s aspoň 10 padlými monstry." : "A night hunt starts the morning after a night with at least 10 monsters fallen."), 740)));
            int feastMeals = FeastMeals(people);
            double hours = TimeCycle.TotalHours;
            bool canFeast = hours >= state.FeastReady && group.Stockpile.TotalMeals >= feastMeals;
            string feastWait = hours >= state.FeastReady ? "" : (cz ? " Další za " : " Next in ") + (int)System.Math.Ceiling(state.FeastReady - hours) + " h.";
            rows.Add(Chronicle.Row(Chronicle.Text((cz ? "Slavnost: " + feastMeals + " jídel, 8 h o 15 % rychlejší chůze a 10 bodů." : "Feast: " + feastMeals + " meals, 8 h of 15% faster walking and 10 points.") + feastWait, 560),
                Press("feast", cz ? "Uspořádat" : "Hold", canFeast, 130)));
            rows.Add(Chronicle.Heading(cz ? "Krvavý měsíc" : "Blood moon"));
            string moon = state.MoonFighting ? (cz ? "Právě probíhá!" : "Happening now!")
                : toMoon == 0 ? (cz ? "Dnes ve 21:00." : "Tonight at 21:00.") : (cz ? "Za " + toMoon + " dní." : "In " + toMoon + " days.");
            rows.Add(Chronicle.Row(Chronicle.Text(moon + (cz ? " Přečkáno beze ztrát: " : " Survived without losses: ") + state.MoonsSurvived + (people < MoonPeople ? (cz ? " (od 20 kolonistů)" : " (from 20 colonists)") : ""), 560),
                Press("moons", state.Moons ? (cz ? "Zapnuto" : "On") : (cz ? "Vypnuto" : "Off"), !state.MoonFighting, 130)));
            rows.Add(Chronicle.Heading(cz ? "Výpravy" : "Expeditions"));
            int meals = TripMeals(people);
            if (state.Trip >= 0)
            {
                int hoursLeft = System.Math.Max(1, (int)System.Math.Ceiling(state.TripBack - TimeCycle.TotalHours));
                rows.Add(Chronicle.Row(Chronicle.Text((cz ? "Výprava (" + TripCz[state.Trip] + ") se vrátí asi za " + hoursLeft + " h." : "The expedition (" + TripEn[state.Trip] + ") returns in about " + hoursLeft + " h."), 740)));
            }
            else
            {
                bool food = group.Stockpile.TotalMeals >= meals;
                rows.Add(Chronicle.Row(Chronicle.Text((cz ? "Cena: " + meals + " jídel. Les: dřevo a kůže. Hory: rudy a uhlí. Ruiny: poklad, ale riziko." : "Cost: " + meals + " meals. Forest: wood and leather. Mountains: ores and coal. Ruins: treasure, but risky."), 740)));
                rows.Add(Chronicle.Row(Press("trip0", (cz ? TripCz[0] : TripEn[0]) + " " + TripHours[0] + " h", food, 180), Press("trip1", (cz ? TripCz[1] : TripEn[1]) + " " + TripHours[1] + " h", food, 180),
                    Press("trip2", (cz ? TripCz[2] : TripEn[2]) + " " + TripHours[2] + " h", food, 180)));
            }
            rows.Add(Chronicle.Heading(cz ? "Kronika" : "Chronicle"));
            if (state.History.Count == 0)
            {
                rows.Add(Chronicle.Row(Chronicle.Text(cz ? "Zatím se nic nezapsalo." : "Nothing written yet.", 740)));
            }
            for (int i = 0; i < state.History.Count; i++)
            {
                string[] parts = state.History[i].Split('|');
                if (parts.Length == 3)
                {
                    rows.Add(Chronicle.Row(Chronicle.Text((cz ? "Den " : "Day ") + parts[0], 90), Chronicle.Text(cz ? parts[1] : parts[2], 650)));
                }
            }
            int closest = -1;
            float best = -1f;
            for (int i = 0; i < Milestones.Length; i++)
            {
                if (state.Milestones.Contains(Milestones[i].Key))
                {
                    continue;
                }
                float share = Measure(group, state, Milestones[i].Measure, day) / (float)Milestones[i].Goal;
                if (share > best)
                {
                    best = share;
                    closest = i;
                }
            }
            rows.Add(Chronicle.Heading((cz ? "Milníky " : "Milestones ") + state.Milestones.Count + " / " + Milestones.Length));
            if (closest >= 0)
            {
                Milestone near = Milestones[closest];
                rows.Add(Chronicle.Row(Chronicle.Text((cz ? "Nejblíž: " + near.Czech : "Closest: " + near.English) + " (" + System.Math.Min(Measure(group, state, near.Measure, day), near.Goal) + "/" + near.Goal
                    + (cz ? "), odměna " + near.Points + " bodů" : "), reward " + near.Points + " points"), 740)));
            }
            for (int i = 0; i < Milestones.Length; i += 2)
            {
                rows.Add(Chronicle.Row(Cell(group, state, i, day, cz), Cell(group, state, i + 1, day, cz)));
            }
            NetworkMenuManager.SendServerPopup(player, menu);
        }

        /// <summary>Splits text into lines of at most the given length, at spaces.</summary>
        private static List<string> Wrap(string text, int width)
        {
            List<string> lines = new List<string>();
            string line = "";
            foreach (string word in text.Split(' '))
            {
                if (line.Length > 0 && line.Length + 1 + word.Length > width)
                {
                    lines.Add(line);
                    line = "";
                }
                line = line.Length == 0 ? word : line + " " + word;
            }
            if (line.Length > 0)
            {
                lines.Add(line);
            }
            return lines;
        }

        private static ValueTuple<IItem, int> Cell(ColonyGroup group, State state, int index, double day, bool cz)
        {
            if (index >= Milestones.Length)
            {
                return Chronicle.Text("", 370);
            }
            Milestone milestone = Milestones[index];
            bool done = state.Milestones.Contains(milestone.Key);
            long have = System.Math.Min(Measure(group, state, milestone.Measure, day), milestone.Goal);
            return Chronicle.Text((done ? "[x] " : "[ ] ") + (cz ? milestone.Czech : milestone.English) + (done ? "" : " (" + have + "/" + milestone.Goal + ")"), 370);
        }

        private static string SeasonHint(int season, bool cz)
        {
            switch (season)
            {
                case 0: return cz ? "Chůze +5 %." : "Walking +5%.";
                case 1: return cz ? "Začalo slavností." : "Started with a feast.";
                case 2: return cz ? "Začal sklizní." : "Started with a harvest.";
                default: return cz ? "Krvavé měsíce platí dvakrát." : "Blood moons pay double.";
            }
        }

        [ModLoader.ModCallback("ambrycolonists.saga.button")]
        public void OnPlayerPushedNetworkUIButton(ButtonPressCallbackData data)
        {
            if (data.ButtonIdentifier == null || !data.ButtonIdentifier.StartsWith(Button, StringComparison.Ordinal) || data.Player.ActiveColonyGroup == null)
            {
                return;
            }
            State state = StateOf(data.Player.ActiveColonyGroup);
            ColonyGroup group = data.Player.ActiveColonyGroup;
            string action = data.ButtonIdentifier.Substring(Button.Length);
            if (action == "moons" && !state.MoonFighting)
            {
                state.Moons = !state.Moons;
            }
            else if (action == "feast" && TimeCycle.TotalHours >= state.FeastReady && group.Stockpile.TotalMeals >= FeastMeals(People(group)))
            {
                Chronicle.TakeMeals(group, FeastMeals(People(group)));
                Chronicle.StartFeast(group, FeastHours);
                group.AddColonyPoints(10);
                state.FeastReady = TimeCycle.TotalHours + FeastPause;
                state.Feasts++;
                Note(group, "Slavnost, kterou uspořádal " + data.Player.Name, "Feast held by " + data.Player.Name);
                Chronicle.Tell(group, data.Player.Name + " pořádá slavnost! 8 hodin chodí všichni o 15 % rychleji.", data.Player.Name + " holds a feast! Everybody walks 15% faster for 8 hours.");
            }
            else if (action.StartsWith("trip", StringComparison.Ordinal) && action.Length == 5 && state.Trip < 0)
            {
                int trip = action[4] - '0';
                int meals = TripMeals(People(group));
                if (trip >= 0 && trip < TripHours.Length && group.Stockpile.TotalMeals >= meals)
                {
                    Chronicle.TakeMeals(group, meals);
                    state.Trip = trip;
                    state.TripBack = TimeCycle.TotalHours + TripHours[trip];
                    Chronicle.Tell(group, "Výprava vyrazila (" + TripCz[trip] + ", " + data.Player.Name + "). Vrátí se asi za " + TripHours[trip] + " hodin.",
                        "An expedition set out (" + TripEn[trip] + ", " + data.Player.Name + "). It returns in about " + TripHours[trip] + " hours.");
                }
            }
            Show(data.Player);
        }
    }
}
