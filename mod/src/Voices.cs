using System.Collections.Generic;
using ModLoaderInterfaces;
using Monsters;
using NPC;
using UnityEngine;

namespace AmbryColonists
{
    /// <summary>Monsters growl when they come near a player, tear at their victims and groan when they fall.</summary>
    public class Voices : IOnUpdate, IOnMonsterDied, IOnNPCHit, IOnPlayerHit
    {
        private const float Hearing = 24f;

        private readonly Dictionary<Players.Player, double> nextGrowl = new Dictionary<Players.Player, double>();
        private readonly List<IMonster> near = new List<IMonster>();
        private double nextCheck;

        [ModLoader.ModCallback("ambrycolonists.voices")]
        public void OnUpdate()
        {
            double now = Pipliz.Time.SecondsSinceStartDoubleThisFrame;
            if (now < nextCheck || MonsterTracker.Count == 0)
            {
                return;
            }
            nextCheck = now + .5;
            for (int i = 0; i < Players.ConnectedPlayers.Count; i++)
            {
                Players.Player player = Players.ConnectedPlayers[i];
                double at;
                if (nextGrowl.TryGetValue(player, out at) && now < at)
                {
                    continue;
                }
                near.Clear();
                foreach (IMonster monster in MonsterTracker.GetAllMonstersByID().Values)
                {
                    if (monster.IsValid && (monster.Position.Vector - player.PositionStanding).sqrMagnitude < Hearing * Hearing)
                    {
                        near.Add(monster);
                    }
                }
                if (near.Count > 0)
                {
                    AudioManager.SendAudio(near[Pipliz.Random.Next(near.Count)].Position.Vector, "ambrygrowl");
                    nextGrowl[player] = now + Pipliz.Random.NextFloat(1.5f, 4.5f) + 3f / near.Count;      // a horde is louder than a straggler
                }
            }
        }

        public void OnMonsterDied(IMonster monster)
        {
            AudioManager.SendAudio(monster.Position.Vector, "ambrygroan");
        }

        public void OnNPCHit(NPCBase npc, ModLoader.OnHitData hit)
        {
            if (hit.HitSourceObject is IMonster)
            {
                AudioManager.SendAudio(npc.Position.Vector, "ambryclaw");
            }
        }

        public void OnPlayerHit(Players.Player player, ModLoader.OnHitData hit)
        {
            if (hit.HitSourceObject is IMonster)
            {
                AudioManager.SendAudio(player.PositionStanding, "ambryclaw");
            }
        }
    }
}
