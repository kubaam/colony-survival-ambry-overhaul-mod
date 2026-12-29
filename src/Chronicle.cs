using System;
using System.Collections.Generic;
using Chatting;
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
using Shared.Notifications;
using UnityEngine;

namespace AmbryColonists
{
    /// <summary>
    /// Keeps something going on in every group of colonies: three orders at a time, events by day, a night challenge that
    /// starts only when a player asks for it, and wonders with a lasting bonus. Everything is paid from or into the stockpile.
    /// </summary>
    public class Chronicle : IOnUpdate, IOnSaveWorldMisc, IOnLoadWorldMisc, IOnConstructInventoryManageColonyUI, IOnPlayerPushedNetworkUIButton, IOnNPCDied2, IOnNPCCraftedRecipe
    {
        private const string SaveKey = "ambrycolonists.chronicle";
        private const string Button = "ambrycolonists.chronicle.";
        private const int Orders = 3;
        private const double OrderHours = 72;
        private const double OrderPause = 4;

        /// <summary>Seconds of work one order asks for, and how long monsters usually stay in front of the guards.</summary>
        private const float OrderWork = 1200f;
        private const float FightSeconds = 40f;
        private const long WonderPoints = 100;
        private const int WonderCount = 4;
        private const float ChallengeShare = .35f;

        /// <summary>Gifts: name, amount, lowest tier. A colony gains one tier for every four orders it delivers.</summary>
        private static readonly string[] Gifts =
        {
            "planks,80,0", "torch,30,0", "ambrycobbleroad,80,0", "ambryflowerpot,4,0", "ambryhedge,30,0", "copperingot,40,1", "bread,40,1", "ambrystreetlamp,4,1", "ambrytimberframe,60,1",
            "bronzeingot,30,2", "ambrysignpost,4,2", "ambryberrypie,40,2", "goldingot,15,3", "ambryscarecrow,4,3", "ambrymarketstall,2,4", "steelingot,20,5"
        };

        private const int OrdersPerTier = 4;
        private const int HighestTier = 9;
        private static readonly string[] Treasures = { "goldingot,12", "copperingot,60", "goldore,40", "bronzeingot,25" };

        private sealed class State
        {
            public int Done;
            public int Level = 1;
            public bool Events = true;
            public double NextEvent;
            public double FeastTill;
            public double ChallengeDay = -1;
            public bool Fighting;
            public int Losses;
            public string GiveType;
            public int GiveAmount;
            public string TakeType;
            public int TakeAmount;
            public double TradeTill;
            public string[] OrderType = new string[Orders];
            public int[] OrderAmount = new int[Orders];
            public int[] OrderPoints = new int[Orders];
            public string[] OrderGift = new string[Orders];
            public double[] OrderTill = new double[Orders];
            public bool[] OrderUrgent = new bool[Orders];
            public HashSet<string> Wonders = new HashSet<string>();
        }

        private static readonly Dictionary<int, State> states = new Dictionary<int, State>();
        private static JObject loaded;
        private long nextRound;

        /// <summary>Walking speed bonus of a colony: two percent per wonder, and more during a feast.</summary>
        public static float PaceOf(Colony colony)
        {
            State state;
            if (colony == null || colony.ColonyGroup == null || !states.TryGetValue(colony.ColonyGroup.ColonyGroupID.Value, out state))
            {
                return 1f + Saga.PaceBonus() + (colony == null ? 0f : Buildings.CheerOf(colony.ColonyGroup));
            }
            return 1f + .02f * state.Wonders.Count + (TimeCycle.TotalHours < state.FeastTill ? .15f : 0f) + Saga.PaceBonus() + Buildings.CheerOf(colony.ColonyGroup);
        }

        public void OnLoadWorldMisc(JObject data)
        {
            states.Clear();
            loaded = data == null ? null : data[SaveKey] as JObject;
        }

        public void OnSaveWorldMisc(JObject data)
        {
            JObject all = loaded == null ? new JObject() : (JObject)loaded.DeepClone();     // groups nobody visited yet keep what they had
            foreach (KeyValuePair<int, State> pair in states)
            {
                all[pair.Key.ToString()] = JObject.FromObject(pair.Value);
            }
            data[SaveKey] = all;
        }

        [ModLoader.ModCallback("ambrycolonists.chronicle")]
        public void OnUpdate()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (now < nextRound)
            {
                return;
            }
            nextRound = now + 2000;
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

        private static State StateOf(ColonyGroup group)
        {
            int id = group.ColonyGroupID.Value;
            State state;
            if (!states.TryGetValue(id, out state))
            {
                JToken saved = loaded == null ? null : loaded[id.ToString()];
                // Arrays made by the constructor must be replaced, not extended.
                state = saved == null ? new State { NextEvent = TimeCycle.TotalHours + 8 }
                    : saved.ToObject<State>(new Newtonsoft.Json.JsonSerializer { ObjectCreationHandling = Newtonsoft.Json.ObjectCreationHandling.Replace });
                states[id] = state;
            }
            return state;
        }

        public static int TierOf(ColonyGroup group)
        {
            return TierOf(StateOf(group));
        }

        public static int OrdersDone(ColonyGroup group)
        {
            return StateOf(group).Done;
        }

        public static int WondersBuilt(ColonyGroup group)
        {
            return StateOf(group).Wonders.Count;
        }

        public static void StartFeast(ColonyGroup group, double hours)
        {
            State state = StateOf(group);
            state.FeastTill = System.Math.Max(state.FeastTill, TimeCycle.TotalHours + hours);
        }

        private static int TierOf(State state)
        {
            return System.Math.Min(state.Done / OrdersPerTier, HighestTier);
        }

        private static void Live(ColonyGroup group, State state)
        {
            double hours = TimeCycle.TotalHours;
            float hour = TimeCycle.TimeOfDayHours;
            for (int i = 0; i < Orders; i++)
            {
                if (state.OrderType[i] != null && hours > state.OrderTill[i])
                {
                    state.OrderType[i] = null;
                    state.OrderTill[i] = hours + OrderPause;
                }
                if (state.OrderType[i] == null && hours > state.OrderTill[i])
                {
                    NewOrder(group, state, i);
                }
            }
            if (state.GiveType != null && hours > state.TradeTill)
            {
                state.GiveType = null;
            }
            if (state.Events && hours > state.NextEvent && hour > 8f && hour < 16f)
            {
                state.NextEvent = hours + Pipliz.Random.NextFloat(20f, 44f);
                Happen(group, state);
            }
            RunChallenge(group, state, hours, hour);
        }

        /// <summary>What the night guards can shoot during one attack.</summary>
        public static int Defence(ColonyGroup group)
        {
            float power = 0f;
            for (int c = 0; c < group.Colonies.Count; c++)
            {
                Colony colony = group.Colonies[c];
                for (int i = 0; i < colony.Followers.Count; i++)
                {
                    GuardJobInstance guard = colony.Followers[i].Job as GuardJobInstance;
                    GuardJobSettings settings = guard == null ? null : guard.Settings as GuardJobSettings;
                    if (settings != null && settings.SleepType == GuardJobSettings.EGuardSleepType.Day && settings.CooldownShot > 0f)
                    {
                        power += settings.GetPreferredDamage() / settings.CooldownShot;
                    }
                }
            }
            return Mathf.RoundToInt((power + Buildings.PowerOf(group)) * FightSeconds);
        }

        /// <summary>What one more night guard of the kind the colony uses most adds to the defence.</summary>
        public static float TypicalGuard(ColonyGroup group)
        {
            Dictionary<GuardJobSettings, int> kinds = new Dictionary<GuardJobSettings, int>();
            GuardJobSettings best = null;
            for (int c = 0; c < group.Colonies.Count; c++)
            {
                List<NPCBase> people = group.Colonies[c].Followers;
                for (int i = 0; i < people.Count; i++)
                {
                    GuardJobInstance guard = people[i].Job as GuardJobInstance;
                    GuardJobSettings settings = guard == null ? null : guard.Settings as GuardJobSettings;
                    if (settings != null && settings.SleepType == GuardJobSettings.EGuardSleepType.Day && settings.CooldownShot > 0f)
                    {
                        int count;
                        kinds.TryGetValue(settings, out count);
                        kinds[settings] = count + 1;
                        if (best == null || kinds[settings] > kinds[best])
                        {
                            best = settings;
                        }
                    }
                }
            }
            return best == null ? 25f / 3f * FightSeconds : best.GetPreferredDamage() / best.CooldownShot * FightSeconds;
        }

        /// <summary>What the open orders of a group ask for.</summary>
        public static List<string> Ordered(ColonyGroup group)
        {
            List<string> wanted = new List<string>();
            State state;
            if (states.TryGetValue(group.ColonyGroupID.Value, out state))
            {
                for (int i = 0; i < Orders; i++)
                {
                    if (state.OrderType[i] != null)
                    {
                        wanted.Add(state.OrderType[i]);
                    }
                }
            }
            return wanted;
        }

        /// <summary>Health of the attack the game plans for a colony of this size.</summary>
        public static int Attack(ColonyGroup group)
        {
            return Mathf.RoundToInt(ColonyMonsterData.CalculateWaveHP(group.GetTotalMonsterThreat()) * group.DifficultySetting.GetSetting().MonsterScaling);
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

        private static void NewOrder(ColonyGroup group, State state, int slot)
        {
            List<Recipe> possible = new List<Recipe>();
            HashSet<NPCType> seen = new HashSet<NPCType>();
            for (int c = 0; c < group.Colonies.Count; c++)
            {
                Colony colony = group.Colonies[c];
                for (int i = 0; i < colony.Followers.Count; i++)
                {
                    CraftingJobInstance crafter = colony.Followers[i].Job as CraftingJobInstance;
                    if (crafter == null || !seen.Add(crafter.NPCType))
                    {
                        continue;
                    }
                    // Only what the colony may make now: a player's limit at zero means "not this".
                    JobConfigManager.GroupEntry limits = ServerManager.JobConfigManager.GetGroup(new JobConfigKey(group.ColonyGroupID, crafter.NPCType, crafter.CraftingConfigIndex));
                    AvailableRecipesEnumerator recipes = group.RecipeData.GetAvailableRecipes(crafter.NPCType);
                    while (recipes.MoveNext())
                    {
                        Recipe recipe = recipes.Current;
                        if (recipe.Results.Count > 0 && recipe.Cooldown > 0f && recipe.ShouldBeMade(group.Stockpile, limits) > 0 && recipe.Cooldown < OrderWork && recipe.Name.IndexOf(".wonder", StringComparison.Ordinal) < 0 && Array.IndexOf(state.OrderType, NameOf(recipe.Results[0].Type)) < 0)
                        {
                            possible.Add(recipe);
                        }
                    }
                }
            }
            if (possible.Count == 0)
            {
                state.OrderTill[slot] = TimeCycle.TotalHours + 1;
                return;
            }
            int tier = TierOf(state);
            Recipe pick = possible[Pipliz.Random.Next(0, possible.Count)];
            int amount = Mathf.Clamp(Mathf.RoundToInt(OrderWork * (1f + .15f * tier) / pick.Cooldown * pick.Results[0].Amount), 2, 400);
            state.OrderType[slot] = NameOf(pick.Results[0].Type);
            // One order in four is urgent: a smaller batch in a day, for double points.
            bool urgent = Pipliz.Random.NextFloat(0f, 1f) < .25f;
            amount = urgent ? Mathf.Max(2, amount * 3 / 5) : amount;
            state.OrderUrgent[slot] = urgent;
            state.OrderAmount[slot] = amount > 20 ? amount / 5 * 5 : amount;
            state.OrderPoints[slot] = (15 + 5 * tier) * (urgent ? 2 : 1);
            state.OrderGift[slot] = PickGift(tier);
            state.OrderTill[slot] = TimeCycle.TotalHours + (urgent ? 24 : OrderHours);
        }

        public static string PickGift(int tier)
        {
            List<string> possible = new List<string>();
            for (int i = 0; i < Gifts.Length; i++)
            {
                string[] parts = Gifts[i].Split(',');
                if (int.Parse(parts[2]) <= tier && TypeOf(parts[0]) != 0)
                {
                    possible.Add(Gifts[i]);
                }
            }
            return possible[Pipliz.Random.Next(0, possible.Count)];
        }

        private static string NameOf(ushort type)
        {
            return ItemTypes.IndexLookup.GetName(type);
        }

        private static ushort TypeOf(string name)
        {
            ItemTypes.ItemType type;
            return name != null && ItemTypes.TryGetType(name, out type) ? type.ItemIndex : (ushort)0;
        }

        /// <summary>Adds "name,amount" to the stockpile; things this game does not know are left out.</summary>
        public static void Give(ColonyGroup group, string gift)
        {
            string[] parts = gift.Split(',');
            ushort type = TypeOf(parts[0]);
            if (type != 0)
            {
                group.Stockpile.Add(type, int.Parse(parts[1]));
            }
        }

        private static void Happen(ColonyGroup group, State state)
        {
            int people = People(group);
            if (people == 0)
            {
                return;
            }
            if (Pipliz.Random.NextFloat(0f, 1f) < .35f)
            {
                Seasonal(group, state, people);
                return;
            }
            switch (Pipliz.Random.Next(0, 14))
            {
                case 0:
                    int berries = Mathf.Clamp(people, 20, 200);
                    Give(group, "berry," + berries);
                    Tell(group, "Dobrá úroda! Sběrači přinesli navíc " + berries + " bobulí.", "Good harvest! Gatherers brought " + berries + " extra berries.");
                    break;
                case 1:
                    string[] found = Treasures[Pipliz.Random.Next(0, Treasures.Length)].Split(',');
                    Give(group, found[0] + "," + found[1]);
                    Tell(group, "Kolonisté vykopali starý poklad: " + found[1] + "× {0}.", "Colonists dug up an old treasure: " + found[1] + "× {0}.", found[0]);
                    break;
                case 2:
                    state.FeastTill = TimeCycle.TotalHours + 8;
                    Tell(group, "V kolonii je slavnost! Příštích 8 hodin chodí všichni o 15 % rychleji.", "The colony holds a feast! Everybody walks 15% faster for the next 8 hours.");
                    break;
                case 3:
                    Give(group, "logtemperate," + Mathf.Clamp(people, 30, 150));
                    Tell(group, "Vítr vyvrátil stromy u cesty. Do skladu přibylo dřevo.", "The wind knocked down trees by the road. Wood was added to the stockpile.");
                    break;
                case 4:
                    group.AddColonyPoints(30);
                    Tell(group, "Přijela návštěva z města a kolonii pochválila: +30 bodů.", "Visitors from the city praised the colony: +30 points.");
                    break;
                case 5:
                    Give(group, "ironore," + Mathf.Clamp(people / 2, 20, 80));
                    Tell(group, "Za kolonií spadl meteorit. Do skladu přibyla železná ruda.", "A meteorite fell behind the colony. Iron ore was added to the stockpile.");
                    break;
                case 6:
                    Rats(group);
                    break;
                case 9:
                    Give(group, "stoneblock," + Mathf.Clamp(people, 40, 200));
                    Give(group, "planks," + Mathf.Clamp(people / 2, 20, 100));
                    Tell(group, "U cesty zůstal opuštěný vůz s kamenem a prkny. Kolonisté ho odvezli do skladu.", "An abandoned wagon with stone and planks stood by the road. Colonists brought it to the stockpile.");
                    break;
                case 10:
                    state.FeastTill = System.Math.Max(state.FeastTill, TimeCycle.TotalHours + 4);
                    group.AddColonyPoints(15);
                    Tell(group, "Do kolonie zavítali kejklíři a muzikanti: +15 bodů a 4 hodiny chodí všichni o 15 % rychleji.", "Jugglers and musicians visited the colony: +15 points, and everybody walks 15% faster for 4 hours.");
                    break;
                case 11:
                    Give(group, "clay," + Mathf.Clamp(people, 30, 150));
                    Tell(group, "Kopáči narazili na ložisko hlíny. Do skladu přibyla hlína.", "Diggers hit a clay pit. Clay was added to the stockpile.");
                    break;
                case 12:
                    Give(group, "leather," + Mathf.Clamp(people / 3, 10, 60));
                    Tell(group, "Lovci se vrátili z výpravy a přinesli kůže.", "Hunters came back from an expedition with leather.");
                    break;
                case 13:
                    Pilgrims(group);
                    break;
                default:
                    OfferTrade(group, state);
                    break;
            }
        }

        private static void Rats(ColonyGroup group)
        {
            Stockpile stock = group.Stockpile;
            int wanted = (int)System.Math.Min(40L, stock.TotalMeals / 10);
            int left = wanted;
            for (int i = stock.ItemCount - 1; i >= 0 && left > 0; i--)
            {
                InventoryItem item = stock.GetByIndex(i);
                if (ItemTypes.GetType(item.Type).ColonyPointsMeal > 0)
                {
                    left -= stock.TakeUpTo(item.Type, left);
                }
            }
            Tell(group, "Do skladu se dostaly krysy a sežraly jídla: " + (wanted - left) + ".", "Rats got into the stockpile. Meals eaten: " + (wanted - left) + ".");
        }

        /// <summary>Two events for each season of the Saga, picked at random.</summary>
        private static void Seasonal(ColonyGroup group, State state, int people)
        {
            bool first = Pipliz.Random.Next(0, 2) == 0;
            switch (Saga.SeasonOf(System.Math.Floor(TimeCycle.TotalHours / 24)))
            {
                case 0:
                    if (first)
                    {
                        Give(group, "wheat," + Mathf.Clamp(people, 30, 200));
                        Tell(group, "Jarní deště prospěly polím. Do skladu přibyla pšenice.", "Spring rain was good for the fields. Wheat was added to the stockpile.");
                    }
                    else
                    {
                        group.AddColonyPoints(15);
                        Tell(group, "Vrátili se čápi a usadili se na komíně. Dobré znamení: +15 bodů.", "The storks are back and nest on a chimney. A good sign: +15 points.");
                    }
                    break;
                case 1:
                    if (first)
                    {
                        state.FeastTill = System.Math.Max(state.FeastTill, TimeCycle.TotalHours + 3);
                        Tell(group, "Horký den: po práci se všichni koupali v řece a mají elán. 3 hodiny chodí o 15 % rychleji.", "A hot day: everybody swam in the river after work. They walk 15% faster for 3 hours.");
                    }
                    else
                    {
                        Give(group, "berry," + Mathf.Clamp(people, 30, 200));
                        Tell(group, "V lese dozrály lesní jahody. Sběrači přinesli plné koše.", "Wild strawberries ripened in the woods. The gatherers brought full baskets.");
                    }
                    break;
                case 2:
                    if (first)
                    {
                        Give(group, "bread," + Mathf.Clamp(people / 3, 10, 60));
                        Tell(group, "Pekaři upekli dožínkové chleby navíc.", "The bakers baked extra harvest bread.");
                    }
                    else
                    {
                        group.AddColonyPoints(15);
                        Tell(group, "Děti pálily hromady listí a celá kolonie se sešla u ohně: +15 bodů.", "Children burned piles of leaves and the whole colony gathered at the fire: +15 points.");
                    }
                    break;
                default:
                    if (first)
                    {
                        state.FeastTill = System.Math.Max(state.FeastTill, TimeCycle.TotalHours + 3);
                        group.AddColonyPoints(10);
                        Tell(group, "Koulovačka na návsi! +10 bodů a 3 hodiny chodí všichni o 15 % rychleji.", "A snowball fight on the green! +10 points, and everybody walks 15% faster for 3 hours.");
                    }
                    else
                    {
                        Give(group, "leather," + Mathf.Clamp(people / 3, 10, 60));
                        Tell(group, "Lovci stopovali zvěř ve sněhu a přinesli kůže.", "Hunters tracked game in the snow and brought back leather.");
                    }
                    break;
            }
        }

        /// <summary>Takes up to the given number of meals from the stockpile and returns how many it took.</summary>
        public static int TakeMeals(ColonyGroup group, int wanted)
        {
            Stockpile stock = group.Stockpile;
            int left = wanted;
            for (int i = stock.ItemCount - 1; i >= 0 && left > 0; i--)
            {
                InventoryItem item = stock.GetByIndex(i);
                if (ItemTypes.GetType(item.Type).ColonyPointsMeal > 0)
                {
                    left -= stock.TakeUpTo(item.Type, left);
                }
            }
            return wanted - left;
        }

        /// <summary>Hungry pilgrims buy up to thirty meals and pay one gold ingot for every three.</summary>
        private static void Pilgrims(ColonyGroup group)
        {
            Stockpile stock = group.Stockpile;
            int wanted = (int)System.Math.Min(30L, stock.TotalMeals / 20);
            int left = wanted;
            for (int i = stock.ItemCount - 1; i >= 0 && left > 0; i--)
            {
                InventoryItem item = stock.GetByIndex(i);
                if (ItemTypes.GetType(item.Type).ColonyPointsMeal > 0)
                {
                    left -= stock.TakeUpTo(item.Type, left);
                }
            }
            int sold = wanted - left;
            if (sold < 3)
            {
                Give(group, "goldingot,3");
                Tell(group, "Poutníci prošli kolonií a nechali 3 zlaté pruty jako díky za nocleh.", "Pilgrims passed through and left 3 gold ingots as thanks for the night's rest.");
                return;
            }
            Give(group, "goldingot," + sold / 3);
            Tell(group, "Hladoví poutníci koupili " + sold + " jídel a zaplatili " + sold / 3 + " zlatými pruty.", "Hungry pilgrims bought " + sold + " meals and paid " + sold / 3 + " gold ingots.");
        }

        private static void OfferTrade(ColonyGroup group, State state)
        {
            List<InventoryItem> plenty = new List<InventoryItem>();
            for (int i = 0; i < group.Stockpile.ItemCount; i++)
            {
                InventoryItem item = group.Stockpile.GetByIndex(i);
                if (item.Amount >= 100 && ItemTypes.GetType(item.Type).ColonyPointsMeal == 0)
                {
                    plenty.Add(item);
                }
            }
            string[] gift = PickGift(TierOf(state) + 2).Split(',');
            if (plenty.Count == 0)
            {
                Give(group, gift[0] + "," + gift[1]);
                Tell(group, "Projížděla karavana a nechala dárek: " + gift[1] + "× {0}.", "A caravan passed by and left a gift: " + gift[1] + "× {0}.", gift[0]);
                return;
            }
            InventoryItem price = plenty[Pipliz.Random.Next(0, plenty.Count)];
            state.TakeType = NameOf(price.Type);
            state.TakeAmount = Mathf.Clamp(price.Amount / 4, 25, 200);
            state.GiveType = gift[0];
            state.GiveAmount = int.Parse(gift[1]) * 3 / 2;
            state.TradeTill = TimeCycle.TotalHours + 10;
            Tell(group, "Přijela karavana s nabídkou. Najdeš ji v inventáři na obrazovce kolonie: Dění v kolonii.", "A caravan arrived with an offer. See the colony screen of the inventory: Colony Life.");
        }

        private static void RunChallenge(ColonyGroup group, State state, double hours, float hour)
        {
            if (state.ChallengeDay < 0)
            {
                return;
            }
            double day = System.Math.Floor(hours / 24);
            if (!state.Fighting && day > state.ChallengeDay)                            // the server was off that night
            {
                state.ChallengeDay = -1;
            }
            else if (!state.Fighting && hour >= 20.5f)                                  // the game plans its own attack at six in the evening
            {
                state.Fighting = true;
                state.Losses = 0;
                float health = Mathf.Max(1500f, Defence(group) * ChallengeShare) * (1f + .1f * (state.Level - 1));
                Colony colony = group.Colonies[0];
                float boss = Send(colony, health * .5f, true);
                Send(colony, health - boss, false);
                Tell(group, "Výzva začíná! Monstra vyrážejí na kolonii.", "The challenge begins! Monsters set out for the colony.");
            }
            else if (state.Fighting && day > state.ChallengeDay && hour >= 6f)
            {
                state.Fighting = false;
                state.ChallengeDay = -1;
                if (state.Losses > 0)
                {
                    Tell(group, "Výzva se nepovedla, padlých: " + state.Losses + ". Příště přidej noční stráže.", "The challenge failed, fallen: " + state.Losses + ". Add night guards next time.");
                    return;
                }
                int points = 30 + 10 * state.Level;
                group.AddColonyPoints(points);
                Saga.Note(group, "Výzva " + state.Level + " splněna beze ztrát", "Challenge " + state.Level + " passed without losses");
                Give(group, PickGift(TierOf(state) + 3));
                Give(group, "ambrytrophy,1");
                Tell(group, "Výzva " + state.Level + " splněna beze ztrát! Odměna: " + points + " bodů, trofej a dárek do skladu.", "Challenge " + state.Level + " passed without losses! Reward: " + points + " points, a trophy and a gift.");
                state.Level++;
            }
        }

        /// <summary>Plans one boss, or a pack of at least a dozen smaller monsters, worth the given health. Returns the health sent.</summary>
        public static float Send(Colony colony, float health, bool boss)
        {
            NPCType[] kinds = { MonsterSpawner.Monster25000, MonsterSpawner.Monster5000, MonsterSpawner.Monster1500, MonsterSpawner.Monster250, MonsterSpawner.Monster100, MonsterSpawner.Monster25 };
            float[] lives = { 25000f, 5000f, 1500f, 250f, 100f, 25f };
            for (int i = 0; i < kinds.Length; i++)
            {
                if (health < lives[i] * (boss ? 1 : 12))
                {
                    continue;
                }
                int count = boss ? 1 : Mathf.Min(60, Mathf.FloorToInt(health / lives[i]));
                colony.MonsterSpawnData.AddWave(kinds[i], TimeCycle.TotalTime, 3600f, count);
                return lives[i] * count;
            }
            return 0f;
        }

        public void OnNPCDied2(NPCBase npc, NPCDeath.EReason reason)
        {
            State state;
            if (npc.Colony != null && npc.Colony.ColonyGroup != null && (reason == NPCDeath.EReason.Monster || reason == NPCDeath.EReason.Banner)
                && states.TryGetValue(npc.Colony.ColonyGroup.ColonyGroupID.Value, out state) && state.Fighting)
            {
                state.Losses++;
            }
        }

        [ModLoader.ModCallback("ambrycolonists.chronicle.wonder")]
        public void OnNPCCraftedRecipe(IJob job, Recipe recipe, List<RecipeResult> results)
        {
            if (recipe.Name.IndexOf(".wonder", StringComparison.Ordinal) < 0 || job.Owner == null || results.Count == 0)
            {
                return;
            }
            State state = StateOf(job.Owner.ColonyGroup);
            string name = NameOf(results[0].Type);
            if (state.Wonders.Add(name))
            {
                Saga.Note(job.Owner.ColonyGroup, "Dokončen div kolonie", "A wonder was finished");
                job.Owner.ColonyGroup.AddColonyPoints(WonderPoints);
                Tell(job.Owner.ColonyGroup, "Div kolonie je hotový: {0}! Všichni teď chodí trvale o 2 % rychleji a kolonie dostala " + WonderPoints + " bodů.",
                    "A wonder of the colony is finished: {0}! Everybody now walks 2% faster for good, and the colony got " + WonderPoints + " points.", name);
            }
        }

        public static bool IsCzech(Players.Player player)
        {
            return player.LastKnownLocale != null && player.LastKnownLocale.StartsWith("cs", StringComparison.OrdinalIgnoreCase);
        }

        public static void Tell(ColonyGroup group, string czech, string english, string type = null)
        {
            Log.Write("Ambry Colonists [" + group.ColonyGroupID.Value + "]: " + english);
            for (int i = 0; i < group.Owners.Count; i++)
            {
                Players.Player player = group.Owners[i];
                if (Players.ConnectedPlayers.Contains(player))
                {
                    string text = IsCzech(player) ? czech : english;
                    Chat.Send(player, type == null ? text : string.Format(text, Localization.GetType(player.LastKnownLocale, ItemTypes.GetType(type))));
                }
            }
        }

        [ModLoader.ModCallback("ambrycolonists.chronicle.screen", 900f)]
        public void OnConstructInventoryManageColonyUI(Players.Player player, NetworkMenu menu, ValueTuple<Table, Table> tables)
        {
            if (player.ActiveColonyGroup == null)
            {
                return;
            }
            bool cz = IsCzech(player);
            int ready = 0;
            State state = StateOf(player.ActiveColonyGroup);
            for (int i = 0; i < Orders; i++)
            {
                ushort type = TypeOf(state.OrderType[i]);
                ready += type != 0 && player.ActiveColonyGroup.Stockpile.Contains(type, state.OrderAmount[i]) ? 1 : 0;
            }
            tables.Item1.Rows.Add(Row(Text((cz ? "Zakázky připravené k dodání: " : "Orders ready to deliver: ") + ready, 300), Press("open", cz ? "Dění v kolonii" : "Colony Life", null, true, 160)));
        }

        public static ValueTuple<IItem, int> Text(string text, int width)
        {
            return new ValueTuple<IItem, int>(new Label(new LabelData(text, ELabelAlignment.Default, 15, LabelData.ELocalizationType.None), 28), width);
        }

        private static ValueTuple<IItem, int> Thing(string type, int width)
        {
            return new ValueTuple<IItem, int>(new Label(new LabelData(type, ELabelAlignment.Default, 15, LabelData.ELocalizationType.Type), 28), width);
        }

        private static ValueTuple<IItem, int> Icon(string type)
        {
            return new ValueTuple<IItem, int>(new ItemIcon(TypeOf(type), 28), 32);
        }

        private static ValueTuple<IItem, int> Press(string action, string text, JToken payload, bool enabled, int width)
        {
            return new ValueTuple<IItem, int>(new ButtonCallback(Button + action, new LabelData(text, ELabelAlignment.MiddleCenter, 15, LabelData.ELocalizationType.None), width - 4, 28, ButtonCallback.EOnClickActions.None, payload, 0f, 0f, enabled), width);
        }

        public static IItem Row(params ValueTuple<IItem, int>[] cells)
        {
            return new HorizontalRow(new List<ValueTuple<IItem, int>>(cells), 30);
        }

        public static IItem Heading(string text)
        {
            return new Label(new LabelData(text, ELabelAlignment.Default, 20, LabelData.ELocalizationType.None), 32);
        }

        public static void Show(Players.Player player)
        {
            ColonyGroup group = player.ActiveColonyGroup;
            State state = StateOf(group);
            bool cz = IsCzech(player);
            double hours = TimeCycle.TotalHours;
            NetworkMenu menu = new NetworkMenu { TextColor = Color.black, Width = 780, Height = 540, ForceClosePopups = true };
            menu.LocalStorage["header"] = cz ? "Dění v kolonii" : "Colony Life";
            List<IItem> rows = menu.Items;
            rows.Add(Heading((cz ? "Zakázky, splněno " : "Orders, done ") + state.Done + (cz ? " (! = spěšná, dvojnásobné body)" : " (! = rush, double points)")));
            for (int i = 0; i < Orders; i++)
            {
                if (TypeOf(state.OrderType[i]) == 0)
                {
                    rows.Add(Row(Text(cz ? "Další zakázka dorazí během dne." : "The next order arrives later today.", 600)));
                    continue;
                }
                int have = group.Stockpile.AmountContained(TypeOf(state.OrderType[i]));
                string[] gift = state.OrderGift[i].Split(',');
                int days = System.Math.Max(1, (int)System.Math.Ceiling((state.OrderTill[i] - hours) / 24));
                rows.Add(Row(Icon(state.OrderType[i]), Thing(state.OrderType[i], 170), Text(System.Math.Min(have, state.OrderAmount[i]) + " / " + state.OrderAmount[i], 80),
                    Text((cz ? "Za: " : "For: ") + state.OrderPoints[i] + (cz ? " b. + " : " pts + ") + gift[1] + "×", 135), Icon(gift[0]), Text(state.OrderUrgent[i] ? "!" + System.Math.Max(1, (int)System.Math.Ceiling(state.OrderTill[i] - hours)) + " h" : days + (cz ? " dny" : " days"), 55),
                    Press("deliver", cz ? "Dodat" : "Deliver", i, have >= state.OrderAmount[i], 95), Press("refuse", cz ? "Odmítnout" : "Refuse", i, true, 95)));
            }
            rows.Add(Heading(cz ? "Karavana" : "Caravan"));
            if (TypeOf(state.GiveType) == 0)
            {
                rows.Add(Row(Text(cz ? "Teď tu žádná není." : "None is here now.", 600)));
            }
            else
            {
                rows.Add(Row(Text((cz ? "Dá " : "Gives ") + state.GiveAmount + "×", 85), Icon(state.GiveType), Thing(state.GiveType, 150), Text((cz ? "za " : "for ") + state.TakeAmount + "×", 75), Icon(state.TakeType), Thing(state.TakeType, 150),
                    Press("trade", cz ? "Vyměnit" : "Trade", null, group.Stockpile.Contains(TypeOf(state.TakeType), state.TakeAmount), 110)));
            }
            int attack = Attack(group);
            int defence = Defence(group);
            rows.Add(Heading((cz ? "Divy " : "Wonders ") + state.Wonders.Count + " / " + WonderCount));
            rows.Add(Row(Text(cz ? "Vyrábí je Stavitel dílen. Každý první kus: 100 bodů a trvale o 2 % rychlejší chůze." : "Made by the job block crafter. The first of each: 100 points and 2% faster walking for good.", 710)));
            rows.Add(Heading(cz ? "Noc" : "Night"));
            rows.Add(Row(Text((cz ? "Odhad: útok " : "Estimate: attack ") + attack + (cz ? ", noční stráže zvládnou " : ", night guards can handle ") + defence + ". "
                + (defence >= attack ? (cz ? "Mělo by to stačit." : "That should do.") : (cz ? "PŘIDEJ NOČNÍ STRÁŽE!" : "ADD NIGHT GUARDS!")), 710)));
            rows.Add(Row(Text((cz ? "Výzva " : "Challenge ") + state.Level + (cz ? ": v noci útok navíc. Beze ztrát: " : ": an extra attack at night. No losses: ") + (30 + 10 * state.Level) + (cz ? " b., trofej a dárek." : " pts, trophy and gift."), 560),
                Press("challenge", state.ChallengeDay >= 0 ? (cz ? "Přijato" : "Accepted") : (cz ? "Přijmout" : "Accept"), null, CanChallenge(state), 130)));
            rows.Add(Row(Text(cz ? "Náhodné události ve dne" : "Random events by day", 560), Press("events", state.Events ? (cz ? "Zapnuto" : "On") : (cz ? "Vypnuto" : "Off"), null, true, 130)));
            NetworkMenuManager.SendServerPopup(player, menu);
        }

        private static bool CanChallenge(State state)
        {
            return state.ChallengeDay < 0 && TimeCycle.TimeOfDayHours > 6f && TimeCycle.TimeOfDayHours < 20f;
        }

        [ModLoader.ModCallback("ambrycolonists.chronicle.button")]
        public void OnPlayerPushedNetworkUIButton(ButtonPressCallbackData data)
        {
            if (data.ButtonIdentifier == null || !data.ButtonIdentifier.StartsWith(Button, StringComparison.Ordinal) || data.Player.ActiveColonyGroup == null)
            {
                return;
            }
            ColonyGroup group = data.Player.ActiveColonyGroup;
            State state = StateOf(group);
            string action = data.ButtonIdentifier.Substring(Button.Length);
            switch (action)
            {
                case "deliver":
                case "refuse":
                    int slot = data.ButtonPayload == null || data.ButtonPayload.Type != JTokenType.Integer ? -1 : data.ButtonPayload.Value<int>();
                    if (slot >= 0 && slot < Orders && TypeOf(state.OrderType[slot]) != 0)
                    {
                        CloseOrder(group, state, slot, action == "deliver");
                    }
                    break;
                case "trade":
                    if (TypeOf(state.GiveType) != 0 && group.Stockpile.TryRemove(TypeOf(state.TakeType), state.TakeAmount))
                    {
                        Give(group, state.GiveType + "," + state.GiveAmount);
                        state.GiveType = null;
                    }
                    break;
                case "challenge":
                    if (CanChallenge(state))
                    {
                        state.ChallengeDay = System.Math.Floor(TimeCycle.TotalHours / 24);
                        Tell(group, "Výzva přijata (" + data.Player.Name + "): dnes ve 20:30 přijde útok navíc.", "Challenge accepted (" + data.Player.Name + "): an extra attack comes today at 20:30.");
                    }
                    break;
                case "events":
                    state.Events = !state.Events;
                    break;
            }
            Show(data.Player);
        }

        private static void CloseOrder(ColonyGroup group, State state, int slot, bool deliver)
        {
            if (deliver && !group.Stockpile.TryRemove(TypeOf(state.OrderType[slot]), state.OrderAmount[slot]))
            {
                return;
            }
            state.OrderType[slot] = null;
            state.OrderTill[slot] = TimeCycle.TotalHours + OrderPause;
            if (deliver)
            {
                group.AddColonyPoints(state.OrderPoints[slot]);
                Give(group, state.OrderGift[slot]);
                state.Done++;
            }
        }
    }
}
