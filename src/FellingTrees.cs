using System;
using System.Collections.Generic;
using System.IO;
using Jobs;
using Jobs.Implementations;
using MeshedObjects;
using ModLoaderInterfaces;
using NPC;
using Pipliz;
using Shared;
using UnityEngine;
using Vector3Int = Pipliz.Vector3Int;

namespace AmbryColonists
{
    /// <summary>
    /// The game removes a tree the moment the forester arrives. A model of it takes its place for a few seconds, so that the
    /// forester can be seen cutting it and it falls away from them, bounces and sinks into the ground.
    /// </summary>
    public class FellingTrees : IOnAssemblyLoaded, IAfterItemTypesDefined, IOnNPCGathered, IOnUpdate
    {
        private const string Prefix = "ambrycolonists.tree.";
        private const string Fallback = "leavestemperate";
        private const long SendInterval = 80;
        private const float CutTime = 4.9f;                    // arrival plus three axe blows, see fell() in workclips.py
        private const float FallTime = 1.7f;
        private const float RestTime = 2.6f;
        private const float SinkTime = 1.4f;
        private const int SendRadius = 150;

        private sealed class Falling
        {
            public ClientMeshedObject Model;
            public Vector3 Base;
            public Vector3 Axis;
            public long Start;
            public int Forester;
            public bool Crashed;
            public bool Creaked;
        }

        private static readonly Dictionary<int, long> BusyTill = new Dictionary<int, long>();
        private readonly Dictionary<string, MeshedObjectType> models = new Dictionary<string, MeshedObjectType>();
        private readonly List<Falling> trees = new List<Falling>();
        private string folder;
        private long nextSend;

        /// <summary>True while this forester cuts a tree or watches it fall.</summary>
        public static bool IsFelling(int npc)
        {
            long till;
            return BusyTill.TryGetValue(npc, out till) && ServerTime.MillisecondsSinceStart < till;
        }

        public void OnAssemblyLoaded(string path)
        {
            folder = Path.GetDirectoryName(path);
        }

        [ModLoader.ModCallback("ambrycolonists.trees")]
        public void AfterItemTypesDefined()
        {
            foreach (string file in Directory.GetFiles(Path.Combine(folder, "meshes", "trees"), "*.ply"))
            {
                string name = Path.GetFileNameWithoutExtension(file);
                string mesh = "./meshes/trees/" + name + ".ply";
                FileTable.FileID id = ServerManager.FileTable.StartLoadingFromConfig(Path.Combine(folder, "modInfo.json"), mesh, ItemTypesServer.MeshFileTypeFromPath(mesh));
                models[name] = MeshedObjectType.Register(new MeshedObjectTypeSettings(Prefix + name, id, "neutral") { colliders = new List<ObjectCollider>(), sendUpdateRadius = SendRadius, TimeoutSeconds = 5f });
            }
        }

        public void OnNPCGathered(IJob job, Vector3Int position, List<ItemTypes.ItemTypeDrops> results)
        {
            if (!(job is ForesterDefinition.ForesterJob) || job.NPC == null)
            {
                return;
            }
            MeshedObjectType model;
            if (!models.TryGetValue(LeavesOf(results), out model))
            {
                return;
            }
            Vector3 away = position.Vector - job.NPC.Position.Vector;
            away.y = 0f;
            away = away.sqrMagnitude < .01f ? Vector3.forward : away.normalized;
            long now = ServerTime.MillisecondsSinceStart;
            trees.Add(new Falling { Model = new ClientMeshedObject(model), Base = position.Vector - new Vector3(0f, .5f, 0f), Axis = Vector3.Cross(Vector3.up, away), Start = now, Forester = job.NPC.ID.id });
            BusyTill[job.NPC.ID.id] = now + (long)((CutTime + FallTime + RestTime) * 1000f);
            nextSend = 0;
        }

        private static string LeavesOf(List<ItemTypes.ItemTypeDrops> results)
        {
            for (int i = 0; i < results.Count; i++)
            {
                ItemTypes.ItemType type = ItemTypes.GetType(results[i].Type);
                if (type != null && type.HasBehaviour("leaves"))
                {
                    return type.Name;
                }
            }
            return Fallback;
        }

        public void OnUpdate()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (trees.Count == 0 || now < nextSend)
            {
                return;
            }
            nextSend = now + SendInterval;
            for (int i = trees.Count - 1; i >= 0; i--)
            {
                Falling tree = trees[i];
                float time = (now - tree.Start) / 1000f;
                if (time > CutTime + FallTime + RestTime + SinkTime)
                {
                    tree.Model.SendRemoval(tree.Base);
                    BusyTill.Remove(tree.Forester);
                    trees.RemoveAt(i);
                    continue;
                }
                if (!tree.Creaked && time > CutTime - .4f)
                {
                    tree.Creaked = true;
                    AudioManager.SendAudio(tree.Base, "ambrycreak");
                }
                if (!tree.Crashed && time > CutTime + FallTime)
                {
                    tree.Crashed = true;
                    AudioManager.SendAudio(tree.Base, "ambrycrash");
                }
                float sink = Mathf.Max(0f, time - CutTime - FallTime - RestTime) / SinkTime;
                // The trunk tips over the far edge of its foot.
                Quaternion turn = Quaternion.AngleAxis(AngleAt(time), tree.Axis);
                Vector3 edge = Vector3.Cross(tree.Axis, Vector3.up) * .5f;
                Vector3 position = tree.Base + edge - turn * edge - new Vector3(0f, 1.4f * sink * sink, 0f);
                tree.Model.SendMoveToInterpolatedRenderDistance(position, turn, null, (int)SendInterval);
            }
        }

        /// <summary>Shivers under the blows, then falls faster and faster and bounces twice.</summary>
        private static float AngleAt(float time)
        {
            if (time < CutTime)
            {
                return .7f * Mathf.Max(0f, Mathf.Sin(time * 21f)) * Mathf.Clamp01(time - 1.4f) + 3f * Mathf.Clamp01((time - CutTime + .8f) / .8f);
            }
            float fall = (time - CutTime) / FallTime;
            if (fall < 1f)
            {
                return 3f + 85f * fall * fall * fall;
            }
            float after = time - CutTime - FallTime;
            return 88f - 7f * Mathf.Abs(Mathf.Sin(after * 7f)) * Mathf.Exp(-after * 4f);
        }
    }
}
