using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using AI;
using BlockEntities.Implementations.Door;
using Jobs;
using Jobs.Implementations;
using ModLoaderInterfaces;
using Monsters;
using NPC;
using Networking;
using Newtonsoft.Json.Linq;
using Pipliz;
using Pipliz.Collections;
using Shared;
using Shared.Networking;
using UnityEngine;
using Path = System.IO.Path;
using Vector3Int = Pipliz.Vector3Int;

namespace AmbryColonists
{
    /// <summary>
    /// Shows every colonist and monster as one of several models and plays job animations. The server keeps the real
    /// type, so job assignment, quests, spawning and saves are untouched; only the type inside outgoing NPC packets is
    /// replaced. The client plays a type's "idle" clip while it stands still, so the working types carry the job motion there.
    /// </summary>
    public class ColonistVariants : IOnAssemblyLoaded, IAfterWorldLoad, IOnUpdateEnd, IOnNPCDied, IOnMonsterDied, IOnMonsterHit, IOnNPCHit, IOnPlayerHit
    {
        private const string VariantPrefix = "ambrycolonists.";
        private static readonly string[] Looks = { "m1", "m2", "f1", "f2" };

        /// <summary>Types of one job, indexed by look. Work and Shot are null when the job has no such animation.</summary>
        private sealed class Job
        {
            public ushort[] Idle;
            public ushort[] Work;
            public ushort[] Shot;

            /// <summary>Foresters plant with other tools than they cut with.</summary>
            public ushort[] Plant;

            /// <summary>Metres the colonist stands closer to the work than the middle of their block; negative for plants, which the game puts under their feet.</summary>
            public float Reach;

            /// <summary>Plain bodies. The client's ragdoll has no bones for held things and would draw nothing for the other models.</summary>
            public ushort[] Corpse;
        }

        private struct ShotState
        {
            public long Till;
            public bool Alternate;
        }

        private struct Arrival
        {
            public Vector3Int Position;
            public long SettledAt;
        }

        /// <summary>Where a colonist stands while working, so that clips never have to slide the body.</summary>
        private struct Stand
        {
            public Vector3Int Cell;
            public Vector3 Position;
            public Quaternion Rotation;
            public bool Planting;
        }

        private static readonly FieldInfo treeField = typeof(ForesterDefinition.ForesterJob).GetField("treeLocation", BindingFlags.Instance | BindingFlags.NonPublic);
        private readonly Dictionary<int, Stand> workStands = new Dictionary<int, Stand>();
        private readonly List<int> shooting = new List<int>();
        private readonly List<NPCBase> fired = new List<NPCBase>();
        private JObject reaches;
        private PacketRewriter.Placer place;
        private readonly Dictionary<int, Arrival> arrivals = new Dictionary<int, Arrival>();
        private readonly List<int> settling = new List<int>();
        private readonly Dictionary<ushort, Job> jobs = new Dictionary<ushort, Job>();
        /// <summary>Types of one monster, indexed by look.</summary>
        private sealed class Beast
        {
            public ushort[] Calm;
            public ushort[] Hitting;
            public ushort[] Dying;
        }

        private const long HitTime = 1500;
        private readonly Dictionary<ushort, Beast> beasts = new Dictionary<ushort, Beast>();
        private readonly Dictionary<int, long> hittingTill = new Dictionary<int, long>();
        private readonly List<int> calmed = new List<int>();
        private Dictionary<int, Vector3Int> stood = new Dictionary<int, Vector3Int>();
        private Dictionary<int, Vector3Int> stands = new Dictionary<int, Vector3Int>();
        private long nextDoorCheck;
        private readonly Dictionary<int, ShotState> shots = new Dictionary<int, ShotState>();
        private readonly byte[] buffer = new byte[131072];
        private Func<ushort, int, ushort> pick;
        private FieldInfo streamsField;
        private int headerSize;
        private readonly HashSet<int> deaths = new HashSet<int>();
        private bool active;

        public void OnAssemblyLoaded(string path)
        {
            reaches = JObject.Parse(File.ReadAllText(Path.Combine(Path.GetDirectoryName(path), "stances.json")));
        }

        [ModLoader.ModCallback("ambrycolonists.buildvariants")]
        public void AfterWorldLoad()
        {
            if (reaches == null)
            {
                return;
            }
            Dictionary<string, ushort> byKey = new Dictionary<string, ushort>();
            foreach (KeyValuePair<NPCType, INPCTypeSettings> pair in NPCType.NPCTypes)
            {
                byKey[pair.Value.KeyName] = pair.Key.Type;
            }
            int animated = 0;
            foreach (KeyValuePair<string, ushort> pair in byKey)
            {
                if (!pair.Key.StartsWith("pipliz.", StringComparison.Ordinal))
                {
                    continue;
                }
                string name = pair.Key.Substring("pipliz.".Length);
                ushort monster;
                if (byKey.TryGetValue(VariantPrefix + "b_" + name, out monster))
                {
                    Beast beast = new Beast { Calm = new[] { pair.Value, monster }, Hitting = new ushort[2], Dying = new ushort[2] };
                    bool complete = true;
                    for (int i = 0; i < 2; i++)
                    {
                        string look = (i == 0 ? "a_" : "b_") + name;
                        complete &= byKey.TryGetValue(VariantPrefix + "h" + look, out beast.Hitting[i]) & byKey.TryGetValue(VariantPrefix + "d" + look, out beast.Dying[i]);
                    }
                    if (!complete)
                    {
                        beast.Hitting = beast.Dying = beast.Calm;
                    }
                    beasts[pair.Value] = beast;
                    continue;
                }
                Job job = new Job { Idle = Find(byKey, "", name, pair.Value), Work = Find(byKey, "w", name, null), Shot = Find(byKey, "x", name, null), Plant = Find(byKey, "q", name, null), Reach = reaches.Value<float?>(name) ?? 0f, Corpse = Find(byKey, "c", name, null) };
                if (job.Idle != null)
                {
                    jobs[pair.Value] = job;
                    animated += job.Work != null ? 1 : 0;
                }
            }
            pick = Pick;
            place = Place;
            streamsField = typeof(NetworkWrapper.NPCUpdateStreamManager).GetField("streams", BindingFlags.Instance | BindingFlags.NonPublic);
            using (ByteBuilder header = ByteBuilder.Get())
            {
                header.Write(ClientMessageType.NPCStream);
                headerSize = header.Length;
            }
            active = streamsField != null && jobs.Count > 0;
            Log.Write(string.Format("Ambry Colonists: {0} jobs with male and female models, {1} with work animations, {2} monsters, active: {3}", jobs.Count, animated, beasts.Count, active));
        }

        // Runs before "networkwrapper.finishframe" (index 500), which sends the queued packets.
        // shortcut: a stream above 32 KB is flushed early by the game and shows base models for that update, revisit past ~2000 NPC updates per frame.
        [ModLoader.ModCallback("ambrycolonists.rewritepackets", 400f)]
        public void OnUpdateEnd()
        {
            if (!active)
            {
                return;
            }
            SendSettled();
            SendLowered();
            UpdateHits();
            StructList<NPCUpdateWriteStream> streams = (StructList<NPCUpdateWriteStream>)streamsField.GetValue(NetworkWrapper.NPCUpdates);
            for (int i = 0; i < streams.Count; i++)
            {
                ByteBuilder packet = streams[i].queuedBytes;
                if (packet.Length <= 1)
                {
                    continue;
                }
                int length = PacketRewriter.Rewrite(packet.Array, packet.Length, headerSize, pick, place, buffer);
                if (length < 0)
                {
                    active = false;
                    Log.WriteWarning("Ambry Colonists: unknown NPC packet layout (game update?); extra models and animations are disabled.");
                    return;
                }
                packet.Reset();
                packet.EnsureCapacity(length);
                Buffer.BlockCopy(buffer, 0, packet.Array, 0, length);
                packet.SetLength(length);
            }
            deaths.Clear();
        }

        /// <summary>All four looks of a job, or null when any is missing. The first look of the plain set is the game's own type.
        /// Realistic people have three looks: where the second one of a sex is missing, the first one takes its place, so names keep matching.</summary>
        private static ushort[] Find(Dictionary<string, ushort> byKey, string suffix, string job, ushort? first)
        {
            ushort[] types = new ushort[Looks.Length];
            for (int i = 0; i < Looks.Length; i++)
            {
                if (i == 0 && first.HasValue)
                {
                    types[i] = first.Value;
                }
                else if (!byKey.TryGetValue(VariantPrefix + Looks[i] + suffix + "_" + job, out types[i]))
                {
                    if ((i & 1) == 0)
                    {
                        return null;
                    }
                    types[i] = types[i - 1];
                }
            }
            return types;
        }

        public void OnMonsterDied(IMonster monster)
        {
            Zombie zombie = monster as Zombie;
            if (active && zombie != null)
            {
                hittingTill.Remove(monster.ID.id);
                deaths.Add(monster.ID.id);
                zombie.SendUpdate();
            }
        }

        public void OnNPCHit(NPCBase npc, ModLoader.OnHitData hit)
        {
            ShowHit(hit.HitSourceObject as Zombie);
        }

        public void OnPlayerHit(Players.Player player, ModLoader.OnHitData hit)
        {
            ShowHit(hit.HitSourceObject as Zombie);
        }

        private void ShowHit(Zombie zombie)
        {
            if (!active || zombie == null || !zombie.IsValid)
            {
                return;
            }
            int id = zombie.ID.id;
            bool already = hittingTill.ContainsKey(id);
            hittingTill[id] = ServerTime.MillisecondsSinceStart + HitTime;
            if (!already)
            {
                zombie.SendUpdate();
            }
        }

        /// <summary>Monsters beside a door are breaking it. Everybody else stops swinging shortly after the last hit.</summary>
        private void UpdateHits()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (now >= nextDoorCheck)
            {
                nextDoorCheck = now + 700;
                stands.Clear();
                foreach (IMonster monster in MonsterTracker.GetAllMonstersByID().Values)
                {
                    if (!monster.IsValid)
                    {
                        continue;
                    }
                    Vector3Int before;
                    stands[monster.ID.id] = monster.Position;
                    if (stood.TryGetValue(monster.ID.id, out before) && before == monster.Position && IsAtDoor(monster.Position))
                    {
                        ShowHit(monster as Zombie);
                    }
                }
                Dictionary<int, Vector3Int> swap = stood;
                stood = stands;
                stands = swap;
            }
            calmed.Clear();
            foreach (KeyValuePair<int, long> pair in hittingTill)
            {
                if (now > pair.Value)
                {
                    calmed.Add(pair.Key);
                }
            }
            for (int i = 0; i < calmed.Count; i++)
            {
                hittingTill.Remove(calmed[i]);
                IMonster monster;
                Zombie zombie = MonsterTracker.TryGetMonsterByID(new NPCID(calmed[i]), out monster) ? monster as Zombie : null;
                if (zombie != null && zombie.IsValid)
                {
                    zombie.SendUpdate();
                }
            }
        }

        private static bool IsAtDoor(Vector3Int position)
        {
            for (int i = 0; i < 4; i++)
            {
                ItemTypes.ItemType type;
                if (World.TryGetTypeAt(position.Add(i == 0 ? 1 : i == 1 ? -1 : 0, 0, i == 2 ? 1 : i == 3 ? -1 : 0), out type) && DoorTracker.Instance.DoorTypes.ContainsKey(type))
                {
                    return true;
                }
            }
            return false;
        }

        /// <summary>The game sends the ragdoll right after this call, so the body must be swapped first.</summary>
        public void OnNPCDied(NPCBase npc)
        {
            if (!active || !npc.IsValid)
            {
                return;
            }
            deaths.Add(npc.ID.id);
            npc.SendPositionUpdate();
        }

        private ushort Pick(ushort type, int id)
        {
            Beast beast;
            if (beasts.TryGetValue(type, out beast))
            {
                return (deaths.Contains(id) ? beast.Dying : hittingTill.ContainsKey(id) ? beast.Hitting : beast.Calm)[PacketRewriter.VariantIndex(id) & 1];
            }
            Job job;
            if (!jobs.TryGetValue(type, out job))
            {
                return type;
            }
            if (deaths.Contains(id) && job.Corpse != null)
            {
                return job.Corpse[PacketRewriter.VariantIndex(id)];
            }
            ushort[] set = job.Work == null ? job.Idle : SetFor(job, id);
            return set[PacketRewriter.VariantIndex(id)];
        }

        /// <summary>
        /// The client plays the idle clip during every short pause, so a job motion may only be sent once the colonist stands at
        /// the workplace and the last step, which the client walks a bit slower than the server, is over.
        /// </summary>
        private bool IsSettledAtJob(NPCBase npc)
        {
            int id = npc.ID.id;
            GoalJob goal = npc.ActiveGoal as GoalJob;
            if (goal == null || npc.Position != goal.jobGoalLocationStanding)
            {
                arrivals.Remove(id);
                return false;
            }
            long now = ServerTime.MillisecondsSinceStart;
            Arrival arrival;
            if (!arrivals.TryGetValue(id, out arrival) || arrival.Position != npc.Position)
            {
                long step = System.Math.Max(0L, System.Math.Min(npc.state.CooldownTill.TimeTillThis, 2000L));
                arrivals[id] = new Arrival { Position = npc.Position, SettledAt = now + step * 16 / 10 + 200 };
                if (!settling.Contains(id))
                {
                    settling.Add(id);
                }
                return false;
            }
            return now >= arrival.SettledAt;
        }

        /// <summary>Not every job sends an update after arriving, so one is sent as soon as the work motion may start.</summary>
        private void SendSettled()
        {
            for (int i = settling.Count - 1; i >= 0; i--)
            {
                Arrival arrival;
                NPCBase npc;
                bool arrived = arrivals.TryGetValue(settling[i], out arrival);
                if (arrived && ServerTime.MillisecondsSinceStart < arrival.SettledAt)
                {
                    continue;
                }
                if (arrived && NPCTracker.TryGetNPC(new NPCID(settling[i]), out npc) && npc.IsValid && npc.Position == arrival.Position)
                {
                    npc.SendPositionUpdate();
                }
                settling.RemoveAt(i);
            }
        }

        /// <summary>Colonists walk straight to the spot they work from. Every later update repeats it until they leave the block.</summary>
        private bool Place(int id, out Vector3 position, out Quaternion rotation)
        {
            position = default(Vector3);
            rotation = default(Quaternion);
            NPCBase npc;
            Job job;
            if (deaths.Contains(id) || !NPCTracker.TryGetNPC(new NPCID(id), out npc) || !npc.IsValid || !jobs.TryGetValue(npc.NPCType.Type, out job) || job.Reach == 0f)
            {
                return false;
            }
            GoalJob goal = npc.ActiveGoal as GoalJob;
            Stand stand;
            bool known = workStands.TryGetValue(id, out stand) && stand.Cell == npc.Position;
            if (goal == null || (!known && npc.Position != goal.jobGoalLocationStanding))
            {
                workStands.Remove(id);
                return false;
            }
            Vector3Int tree = npc.Job is ForesterDefinition.ForesterJob && treeField != null ? (Vector3Int)treeField.GetValue(npc.Job) : Vector3Int.invalidPos;
            if (!known)
            {
                Vector3 cell = npc.Position.Vector;
                Vector3 ahead = job.Plant != null ? (tree.IsValid ? tree.Vector - cell : Vector3.zero) : job.Reach < 0f ? npc.direction : (npc.Job is BlockJobInstance ? ((BlockJobInstance)npc.Job).Position : goal.jobGoalLocation).Vector - cell;
                ahead.y = 0f;
                if (ahead.sqrMagnitude < .01f)
                {
                    return false;
                }
                ahead.Normalize();
                ItemTypes.ItemType there;
                stand = new Stand { Cell = npc.Position, Rotation = Quaternion.LookRotation(ahead, Vector3.up) };
                stand.Planting = job.Plant != null && World.TryGetTypeAt(tree, out there) && !there.HasBehaviour("log");
                float reach = job.Plant != null && !stand.Planting ? 0f : job.Reach;
                if (reach < -.3f && !CanStandBehind(npc.Position, ahead))
                {
                    reach = -.3f;
                }
                stand.Position = cell + ahead * reach;
                workStands[id] = stand;
            }
            position = stand.Position;
            rotation = stand.Rotation;
            return true;
        }

        private static bool CanStandBehind(Vector3Int cell, Vector3 ahead)
        {
            bool free;
            Vector3Int behind = new Vector3Int(Mathf.RoundToInt(cell.x - ahead.x), cell.y, Mathf.RoundToInt(cell.z - ahead.z));
            return PathingManager.TryCanStandAt(behind, out free) && free;
        }

        /// <summary>
        /// The hit is the only certain sign of a shot: the target may be dead and gone in the same tick, and the ammunition icon
        /// stays long after the last one. Alternating between two identical types restarts the client's clip at the recoil.
        /// </summary>
        [ModLoader.ModCallback("ambrycolonists.shot")]
        public void OnMonsterHit(IMonster monster, ModLoader.OnHitData hit)
        {
            NPCBase npc = hit.HitSourceObject as NPCBase;
            GuardJobInstance guard = npc == null ? null : npc.Job as GuardJobInstance;
            GuardJobSettings settings = guard == null ? null : guard.Settings as GuardJobSettings;
            if (settings == null)
            {
                return;
            }
            int id = npc.ID.id;
            long now = ServerTime.MillisecondsSinceStart;
            long cooldown = (long)(settings.CooldownShot * 1000f);
            ShotState shot;
            if (shots.TryGetValue(id, out shot) && shot.Till - now > cooldown)
            {
                return;                                        // one explosion hits several monsters
            }
            shots[id] = new ShotState { Till = now + cooldown * 11 / 10 + 400, Alternate = !shot.Alternate };
            fired.Add(npc);
            if (!shooting.Contains(id))
            {
                shooting.Add(id);
            }
        }

        /// <summary>The client repeats a clip until told otherwise, so a guard who stopped shooting is sent once more.</summary>
        private void SendLowered()
        {
            for (int i = 0; i < fired.Count; i++)
            {
                if (fired[i].IsValid)
                {
                    fired[i].SendPositionUpdate();
                }
            }
            fired.Clear();
            long now = ServerTime.MillisecondsSinceStart;
            for (int i = shooting.Count - 1; i >= 0; i--)
            {
                NPCBase npc;
                if (now < shots[shooting[i]].Till)
                {
                    continue;
                }
                if (NPCTracker.TryGetNPC(new NPCID(shooting[i]), out npc) && npc.IsValid)
                {
                    npc.SendPositionUpdate();
                }
                shooting.RemoveAt(i);
            }
        }

        private ushort[] SetFor(Job job, int id)
        {
            NPCBase npc;
            if (!NPCTracker.TryGetNPC(new NPCID(id), out npc) || !npc.IsValid || !IsSettledAtJob(npc))
            {
                return job.Idle;
            }
            GuardJobInstance guard = npc.Job as GuardJobInstance;
            if (guard == null)
            {
                // A struck-through icon means the colonist waits for missing items.
                bool waiting = (npc.state.IndicatorState.Flags & IndicatorState.EFlags.StrikeThrough) != 0 && npc.state.CooldownTill.TimeTillThis > 0;
                if (waiting)
                {
                    return job.Idle;
                }
                if (job.Plant != null && !FellingTrees.IsFelling(id))
                {
                    Stand stand;
                    return workStands.TryGetValue(id, out stand) && stand.Cell == npc.Position && stand.Planting ? job.Plant : job.Idle;
                }
                return job.Work;
            }
            ShotState shot;
            if (job.Shot == null || !shots.TryGetValue(id, out shot) || ServerTime.MillisecondsSinceStart >= shot.Till)
            {
                return job.Idle;
            }
            return shot.Alternate ? job.Shot : job.Work;
        }
    }
}
