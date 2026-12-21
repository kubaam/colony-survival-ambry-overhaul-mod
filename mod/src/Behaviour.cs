using System.Collections.Generic;
using Jobs;
using ModLoaderInterfaces;
using Monsters;
using NPC;
using Pipliz;
using Pipliz.Collections;
using UnityEngine;

namespace AmbryColonists
{
    /// <summary>
    /// Livelier behaviour on top of the game's AI: colonists have their own pace and run from monsters, monsters rage when
    /// wounded or when a companion falls beside them, and guards turn to whoever attacks a colonist.
    /// </summary>
    public class Behaviour : IOnUpdate, IOnMonsterDied, IOnNPCHit
    {
        private const long ScanInterval = 500;
        private const float FearDistance = 14f;
        private const float RunMultiplier = 1.35f;
        private const float WoundedShare = .35f;
        private const float RageMultiplier = 1.35f;
        private const float FrenzyMultiplier = 1.25f;
        private const float FrenzyDistance = 6f;
        private const long FrenzyTime = 5000;
        private const float HelpDistance = 30f;

        private readonly Dictionary<NPCID, long> frenzyTill = new Dictionary<NPCID, long>();
        private readonly List<Vector3> threats = new List<Vector3>();
        private long nextScan;
        private readonly List<IMonster> targets = new List<IMonster>();
        private readonly Dictionary<IMonster, float> aimed = new Dictionary<IMonster, float>();

        [ModLoader.ModCallback("ambrycolonists.behaviour")]
        public void OnUpdate()
        {
            long now = ServerTime.MillisecondsSinceStart;
            if (now < nextScan)
            {
                return;
            }
            nextScan = now + ScanInterval;
            threats.Clear();
            targets.Clear();
            aimed.Clear();
            foreach (KeyValuePair<NPCID, IMonster> pair in MonsterTracker.GetAllMonstersByID())
            {
                IMonster monster = pair.Value;
                if (monster == null || !monster.IsValid)
                {
                    continue;
                }
                threats.Add(monster.Position.Vector);
                targets.Add(monster);
                long till;
                bool frenzied = frenzyTill.TryGetValue(pair.Key, out till) && now < till;
                bool wounded = monster.CurrentHealth < monster.TotalHealth * WoundedShare;
                float pace = wounded ? RageMultiplier : frenzied ? FrenzyMultiplier : 1f + .12f * Personal(pair.Key.id);
                // Below 1 the monster is slowed by a trap. That must stay, and traps skip targets that are already slowed.
                if (monster.MovementSpeedMultiplier >= 1f && Mathf.Abs(monster.MovementSpeedMultiplier - pace) > .01f)
                {
                    monster.SetSpeed(pace);
                }
            }
            Hashmap<ColonyID, Colony>.ValueEnumerator colonies = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator();
            while (colonies.MoveNext())
            {
                Colony colony = colonies.Current;
                float bonus = Chronicle.PaceOf(colony);
                for (int i = 0; i < colony.Followers.Count; i++)
                {
                    NPCBase npc = colony.Followers[i];
                    if (npc != null && npc.IsValid)
                    {
                        SetPace(npc, (.96f + .12f * Personal(npc.ID.id)) * (IsThreatened(npc) ? RunMultiplier : 1f) * bonus);
                        ShareTargets(npc.Job as GuardJobInstance);
                    }
                }
            }
        }

        public void OnMonsterDied(IMonster monster)
        {
            frenzyTill.Remove(monster.ID);
            long till = ServerTime.MillisecondsSinceStart + FrenzyTime;
            foreach (KeyValuePair<NPCID, IMonster> pair in MonsterTracker.GetAllMonstersByID())
            {
                if (pair.Value != null && pair.Value != monster && Vector3.Distance(pair.Value.Position.Vector, monster.Position.Vector) < FrenzyDistance)
                {
                    frenzyTill[pair.Key] = till;
                }
            }
        }

        public void OnNPCHit(NPCBase npc, ModLoader.OnHitData hit)
        {
            IMonster attacker = hit.HitSourceObject as IMonster;
            if (attacker == null || !attacker.IsValid || npc.Colony == null)
            {
                return;
            }
            foreach (NPCBase other in npc.Colony.Followers)
            {
                // The guard itself drops the target again when it is out of range or hidden.
                GuardJobInstance guard = other.Job as GuardJobInstance;
                if (guard != null && Vector3.Distance(other.Position.Vector, attacker.Position.Vector) < HelpDistance)
                {
                    guard.Target = attacker;
                }
            }
        }

        /// <summary>
        /// A guard first takes the monster nearest to a banner, because there it kills colonists. A guard whose monster already
        /// dies from the shots of others takes the nearest one nobody has covered.
        /// </summary>
        private void ShareTargets(GuardJobInstance guard)
        {
            GuardJobSettings settings = guard == null ? null : guard.Settings as GuardJobSettings;
            if (settings == null || !guard.HasTarget)
            {
                return;
            }
            if (settings.Filter == MonsterTracker.EMonsterFilter.Any)
            {
                IMonster urgent = Smarts.MostDangerous(guard.Position.Vector + Vector3.up, settings.Range, m => Covered(m) < m.CurrentHealth);
                if (urgent != null && Smarts.ToBanner(urgent) + 4f < Smarts.ToBanner(guard.Target))
                {
                    guard.Target = urgent;
                }
            }
            if (Covered(guard.Target) >= guard.Target.CurrentHealth && settings.Filter == MonsterTracker.EMonsterFilter.Any)
            {
                Vector3 eye = guard.Position.Vector + Vector3.up;
                IMonster best = null;
                float nearest = settings.Range * settings.Range;
                for (int i = 0; i < targets.Count; i++)
                {
                    float distance = (targets[i].PositionToAimFor - eye).sqrMagnitude;
                    if (distance < nearest && Covered(targets[i]) < targets[i].CurrentHealth && VoxelPhysics.CanSee(eye, targets[i].PositionToAimFor))
                    {
                        nearest = distance;
                        best = targets[i];
                    }
                }
                guard.Target = best ?? guard.Target;
            }
            aimed[guard.Target] = Covered(guard.Target) + settings.Damage;
        }

        private float Covered(IMonster monster)
        {
            float damage;
            aimed.TryGetValue(monster, out damage);
            return damage;
        }

        private bool IsThreatened(NPCBase npc)
        {
            if (npc.Job is GuardJobInstance)
            {
                return false;
            }
            Vector3 position = npc.Position.Vector;
            for (int i = 0; i < threats.Count; i++)
            {
                if ((threats[i] - position).sqrMagnitude < FearDistance * FearDistance)
                {
                    return true;
                }
            }
            return false;
        }

        private static void SetPace(NPCBase npc, float pace)
        {
            if (Mathf.Abs(npc.speed.Multiplier - pace) > .01f)
            {
                npc.SetSpeedMultiplier(pace);
                npc.oneOverSpeed = 1f / npc.speed.Speed;       // the game times the steps with this copy
            }
        }

        /// <summary>Fixed 0..1 value of one individual.</summary>
        private static float Personal(int id)
        {
            return (uint)(id * 2654435761L) % 1000 / 999f;
        }
    }
}
