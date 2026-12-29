using System;
using System.Collections.Generic;
using System.IO;
using Jobs;
using ModLoaderInterfaces;
using NetworkUI;
using NetworkUI.AreaJobs;
using NetworkUI.Items;
using Newtonsoft.Json.Linq;
using Pipliz;
using Science;
using Shared;
using UnityEngine;
using Vector3Int = Pipliz.Vector3Int;

namespace AmbryColonists
{
    /// <summary>
    /// Hemp strains: a menu of the command tool with one kind of field for each strain, and grow boxes that need no farmer.
    /// The strains themselves are described in era/strains.json, written by render/erabuild.py.
    /// </summary>
    public class Hemp : IOnAssemblyLoaded, IAfterItemTypesDefined, IOnConstructCommandTool, IOnPlayerPushedNetworkUIButton, IOnPlayerClicked, IOnChangedBlock, IOnUpdate, IOnSaveWorldMisc, IOnLoadWorldMisc
    {
        private const string SaveKey = "ambrycolonists.hemp";
        private const string BoxType = "ambrygrowbox";
        private const string MenuKey = "ambrystrain.menu";
        private const string ChooseButton = "ambrycolonists.hemp.choose";
        private const string MainMenu = "popup.toolconstruction.header";
        private const string Farmer = "pipliz.hempfarmer";
        private const string Water = "potwater";
        private const string Coal = "coalore";
        /// <summary>HEMPSOIL of render/erabuild.py: the mark on the ground of every biome, sand and snow included.</summary>
        private const ItemTypes.EFertileState Soil = (ItemTypes.EFertileState)8;
        private const string WildArea = "pipliz.hempfarmer";
        private const string AnyGround = "ambrystrain.anyground";
        private const int WaterPerHarvest = 2;
        private const int CoalPerHarvest = 1;
        private const float Reach = 12f;
        private const long Interval = 2000;

        public sealed class Strain
        {
            public string Key;
            public string Name;
            public double Thc;
            public double Cbd;
            public double Hours;
            public int Box;
            public string Science;

            public string Item { get { return "ambry" + Key; } }
            public string Area { get { return "ambry." + Key; } }
        }

        private sealed class GrowBox
        {
            public Vector3Int Position;
            /// <summary>What to plant next.</summary>
            public string Chosen;
            /// <summary>What is growing now, or null while the box is empty.</summary>
            public string Growing;
            public double RipeAt;
        }

        private static readonly List<Strain> strains = new List<Strain>();
        private static readonly List<GrowBox> boxes = new List<GrowBox>();
        private static long harvested;
        private long nextRound;

        public void OnAssemblyLoaded(string path)
        {
            strains.Clear();
            foreach (JToken s in JArray.Parse(File.ReadAllText(Path.Combine(Path.GetDirectoryName(path), "era/strains.json"))))
            {
                strains.Add(new Strain { Key = s.Value<string>("key"), Name = s.Value<string>("name"), Thc = s.Value<double>("thc"), Cbd = s.Value<double>("cbd"), Hours = s.Value<double>("hours"), Box = s.Value<int>("box"), Science = s.Value<string>("science") });
            }
        }

        [ModLoader.ModCallback("ambrycolonists.hemp.fields")]
        public void AfterItemTypesDefined()
        {
            for (int i = 0; i < strains.Count; i++)
            {
                Strain s = strains[i];
                string[] allowed = { "air", s.Item + "1", s.Item + "2", s.Item + "3", s.Item + "4" };
                CommandToolManager.AreaDescriptions[s.Area] = AreaToolDescriptionSettings.NewStandard("ambrystrain." + s.Key, s.Area, Farmer, allowed, Soil);
                CommandToolManager.MenuTooltips[s.Area] = new ValueTuple<string, string>("ambrystrain." + s.Key + "help", AnyGround);
            }
            CommandToolManager.AreaDescriptions[WildArea] = AreaToolDescriptionSettings.NewStandard("popup.tooljob.hempfarmer", WildArea, Farmer, new[] { "air", "hempstage1", "hempstage2" }, Soil);
            CommandToolManager.MenuTooltips[WildArea] = new ValueTuple<string, string>("popup.tooljob.hempfarmer", AnyGround);
            CommandToolManager.MenuTooltips[MenuKey] = new ValueTuple<string, string>("ambrystrain.menuhelp", null);
        }

        public static Strain Find(string key)
        {
            for (int i = 0; i < strains.Count; i++)
            {
                if (strains[i].Key == key)
                {
                    return strains[i];
                }
            }
            return null;
        }

        private static bool Knows(ColonyGroup group, Strain strain)
        {
            return group != null && strain != null && group.ScienceData != null && new ScienceKey(strain.Science).IsCompleted(group.ScienceData);
        }

        [ModLoader.ModCallback("ambrycolonists.hemp.tool")]
        public void OnConstructCommandTool(Players.Player player, NetworkMenu menu, string name)
        {
            if (name == MainMenu)
            {
                menu.Height += 55;
                menu.Items.Add(new EmptySpace(10));
                bool any = strains.Count > 0 && Knows(player.ActiveColonyGroup, strains[0]);
                CommandToolManager.GenerateThreeColumnCenteredRow(menu, new Label(new LabelData("")) { Width = 125 }, CommandToolManager.GetButtonMenu(player, MenuKey, MenuKey, any));
            }
        }

        private static void ShowFields(Players.Player player)
        {
            NetworkMenu menu = CommandToolManager.GenerateMenuBase(player, true);
            for (int i = 0; i < strains.Count; i += 3)
            {
                IItem[] row = new IItem[System.Math.Min(3, strains.Count - i)];
                for (int k = 0; k < row.Length; k++)
                {
                    Strain s = strains[i + k];
                    row[k] = new ButtonCallback(s.Area, new LabelData("ambrystrain." + s.Key, ELabelAlignment.MiddleCenter, 14), 120, 45, ButtonCallback.EOnClickActions.ClosePopup) { TriggerHoverCallback = true, Enabled = Knows(player.ActiveColonyGroup, s) };
                }
                CommandToolManager.GenerateThreeColumnCenteredRow(menu, row);
                menu.Items.Add(new EmptySpace(10));
            }
            NetworkMenuManager.SendServerPopup(player, menu);
        }

        private static bool IsBox(ItemTypes.ItemType type)
        {
            return type != null && type.Name != null && type.Name.StartsWith(BoxType, StringComparison.Ordinal);
        }

        private static GrowBox BoxAt(Vector3Int position)
        {
            for (int i = 0; i < boxes.Count; i++)
            {
                if (boxes[i].Position == position)
                {
                    return boxes[i];
                }
            }
            return null;
        }

        [ModLoader.ModCallback("ambrycolonists.hemp.changed")]
        public void OnChangedBlock(ModLoader.OnTryChangeBlockData data)
        {
            bool after = IsBox(data.TypeNew);
            if (!after && !IsBox(data.TypeOld))
            {
                return;
            }
            GrowBox box = BoxAt(data.Position);
            if (!after)
            {
                boxes.Remove(box);
            }
            else if (box == null)                                  // turning a box keeps what grows in it
            {
                boxes.Add(new GrowBox { Position = data.Position, Chosen = strains[0].Key });
            }
        }

        [ModLoader.ModCallback("ambrycolonists.hemp")]
        public void OnUpdate()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (now < nextRound || boxes.Count == 0)
            {
                return;
            }
            nextRound = now + Interval;
            for (int i = boxes.Count - 1; i >= 0; i--)
            {
                ItemTypes.ItemType there;
                if (!World.TryGetTypeAt(boxes[i].Position, out there))
                {
                    continue;                                      // not loaded
                }
                if (IsBox(there))
                {
                    Tend(boxes[i], Buildings.GroupAt(boxes[i].Position), TimeCycle.TotalHours);
                }
                else
                {
                    boxes.RemoveAt(i);                             // removed by something that tells nobody
                }
            }
        }

        /// <summary>Harvests a ripe box into the stockpile and plants it again as soon as there is water and coal.</summary>
        private static void Tend(GrowBox box, ColonyGroup group, double hour)
        {
            if (group == null)
            {
                return;
            }
            if (box.Growing != null)
            {
                Strain ripe = Find(box.Growing);
                if (ripe != null && hour < box.RipeAt)
                {
                    return;
                }
                ItemTypes.ItemType flowers;
                if (ripe != null && ItemTypes.TryGetType(ripe.Item, out flowers))
                {
                    group.Stockpile.Add(flowers.ItemIndex, ripe.Box);
                    harvested += ripe.Box;
                }
                box.Growing = null;
            }
            Strain next = Find(box.Chosen);
            ItemTypes.ItemType water, coal;
            if (!Knows(group, next) || !ItemTypes.TryGetType(Water, out water) || !ItemTypes.TryGetType(Coal, out coal)
                || group.Stockpile.AmountContained(water.ItemIndex) < WaterPerHarvest || group.Stockpile.AmountContained(coal.ItemIndex) < CoalPerHarvest)
            {
                return;
            }
            group.Stockpile.TryRemove(water.ItemIndex, WaterPerHarvest);
            group.Stockpile.TryRemove(coal.ItemIndex, CoalPerHarvest);
            box.Growing = next.Key;
            box.RipeAt = hour + next.Hours;
        }

        [ModLoader.ModCallback("ambrycolonists.hemp.click", -50f)]
        public void OnPlayerClicked(Players.Player player, PlayerClickedData click)
        {
            if (click.ConsumedType != PlayerClickedData.EConsumedType.Not || click.ClickType != PlayerClickedData.EClickType.Right || click.HitType != PlayerClickedData.EHitType.Block)
            {
                return;
            }
            GrowBox box = BoxAt(click.GetVoxelHit().BlockHit);
            if (box != null)
            {
                click.ConsumedType = PlayerClickedData.EConsumedType.TriggeredUI;
                Show(player, box);
            }
        }

        private static ValueTuple<IItem, int> Text(string text, int width)
        {
            return new ValueTuple<IItem, int>(new Label(new LabelData(text, ELabelAlignment.Default, 15, LabelData.ELocalizationType.None), 30), width);
        }

        private static string State(GrowBox box, bool cz)
        {
            Strain growing = Find(box.Growing);
            if (growing == null)
            {
                return cz ? "Prázdný: čeká na 2 vody a 1 uhlí ve skladu." : "Empty: waits for 2 water and 1 coal in the stockpile.";
            }
            int left = Mathf.CeilToInt((float)System.Math.Max(0, box.RipeAt - TimeCycle.TotalHours));
            string state = cz ? "Roste " + growing.Name + ", sklizeň za " + left + " h." : growing.Name + " is growing, harvest in " + left + " h.";
            return box.Chosen == box.Growing ? state : state + (cz ? " Potom " : " Next ") + Find(box.Chosen).Name + ".";
        }

        private static void Show(Players.Player player, GrowBox box)
        {
            bool cz = Buildings.IsCzech(player);
            NetworkMenu menu = new NetworkMenu { TextColor = Color.black, Width = 760, Height = 330, ForceClosePopups = true };
            menu.LocalStorage["header"] = "Growbox";
            menu.Items.Add(new HorizontalRow(new List<ValueTuple<IItem, int>> { Text(State(box, cz), 730) }, 32));
            ColonyGroup group = Buildings.GroupAt(box.Position);
            for (int i = 0; i < strains.Count; i++)
            {
                Strain s = strains[i];
                ItemTypes.ItemType item;
                if (!ItemTypes.TryGetType(s.Item, out item))
                {
                    continue;
                }
                bool chosen = box.Chosen == s.Key, known = Knows(group, s);
                JObject payload = new JObject { { "x", box.Position.x }, { "y", box.Position.y }, { "z", box.Position.z }, { "strain", s.Key } };
                string label = !known ? (cz ? "Nevyzkoumáno" : "Not researched") : chosen ? (cz ? "Vybráno" : "Chosen") : (cz ? "Pěstovat" : "Grow");
                menu.Items.Add(new HorizontalRow(new List<ValueTuple<IItem, int>>
                {
                    new ValueTuple<IItem, int>(new ItemIcon(item.ItemIndex, 32), 40),
                    Text(s.Name, 160),
                    Text("THC " + s.Thc + " %, CBD " + s.Cbd + " %", 190),
                    Text(s.Box + (cz ? " květů za " : " flowers in ") + s.Hours + " h", 170),
                    new ValueTuple<IItem, int>(new ButtonCallback(ChooseButton, new LabelData(label, ELabelAlignment.MiddleCenter, 15, LabelData.ELocalizationType.None), 146, 30, ButtonCallback.EOnClickActions.None, payload, 0f, 0f, known && !chosen), 150)
                }, 36));
            }
            NetworkMenuManager.SendServerPopup(player, menu);
        }

        [ModLoader.ModCallback("ambrycolonists.hemp.button")]
        public void OnPlayerPushedNetworkUIButton(ButtonPressCallbackData data)
        {
            if (data.ButtonIdentifier == MenuKey)
            {
                ShowFields(data.Player);
                return;
            }
            JObject wish = data.ButtonIdentifier == ChooseButton ? data.ButtonPayload as JObject : null;
            if (wish == null)
            {
                return;
            }
            // The client may ask for anything: only a box within reach and a researched strain count.
            GrowBox box = BoxAt(new Vector3Int(wish.Value<int?>("x") ?? 0, wish.Value<int?>("y") ?? 0, wish.Value<int?>("z") ?? 0));
            Strain strain = Find(wish.Value<string>("strain"));
            if (box != null && (box.Position - data.Player.PositionVoxelCamera).Vector.sqrMagnitude <= Reach * Reach && Knows(Buildings.GroupAt(box.Position), strain))
            {
                box.Chosen = strain.Key;
                Show(data.Player, box);
            }
        }

        public void OnSaveWorldMisc(JObject data)
        {
            JArray list = new JArray();
            for (int i = 0; i < boxes.Count; i++)
            {
                GrowBox box = boxes[i];
                list.Add(new JObject { { "x", box.Position.x }, { "y", box.Position.y }, { "z", box.Position.z }, { "chosen", box.Chosen }, { "growing", box.Growing }, { "ripeAt", box.RipeAt } });
            }
            data[SaveKey] = new JObject { { "harvested", harvested }, { "boxes", list } };
        }

        public void OnLoadWorldMisc(JObject data)
        {
            boxes.Clear();
            harvested = 0;
            JObject saved = data == null ? null : data[SaveKey] as JObject;
            if (saved == null)
            {
                return;
            }
            harvested = saved.Value<long?>("harvested") ?? 0;
            JArray list = saved["boxes"] as JArray;
            for (int i = 0; list != null && i < list.Count; i++)
            {
                string chosen = list[i].Value<string>("chosen"), growing = list[i].Value<string>("growing");
                boxes.Add(new GrowBox { Position = new Vector3Int(list[i].Value<int>("x"), list[i].Value<int>("y"), list[i].Value<int>("z")), Chosen = Find(chosen) != null ? chosen : strains[0].Key, Growing = Find(growing) != null ? growing : null, RipeAt = list[i].Value<double>("ripeAt") });
            }
        }
    }
}
