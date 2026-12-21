using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq.Expressions;
using Client.NPCs;
using NPC;
using UnityEngine;

namespace AmbryVisuals
{
    /// <summary>
    /// Plays the sound of a tool in the very frame in which the hand of a working colonist strikes. Only the client knows how far
    /// each animation has got. The times come from hits.txt, which is made together with the animations.
    /// </summary>
    public class Foley
    {
        private const string HitsFile = "gamedata/mods/AmbryColonists/client/hits.txt";
        private const float Reach = 16f;
        private const int ChunkSize = 16;
        private const int MaxPerFrame = 6;

        private struct Hit
        {
            public float Time;
            public string Sound;
        }

        private sealed class Clip
        {
            public float Length;
            public Hit[] Hits;
        }

        private struct Heard
        {
            public ushort Type;
            public float Progress;
            public int Frame;
        }

        private readonly Dictionary<string, Clip> clips = new Dictionary<string, Clip>();
        private readonly Dictionary<ushort, Clip> byType = new Dictionary<ushort, Clip>();
        private readonly Dictionary<NPCID, Heard> heard = new Dictionary<NPCID, Heard>();
        private readonly List<NPCID> gone = new List<NPCID>();
        private Func<NPCBase, AnimationManager.Animator> animatorOf;
        private bool loaded;

        public int Played { get; private set; }

        public void Clear()
        {
            byType.Clear();                                                  // numbers of types change with the server
            heard.Clear();
        }

        private void Load()
        {
            loaded = true;
            ParameterExpression npc = Expression.Parameter(typeof(NPCBase), "npc");
            animatorOf = Expression.Lambda<Func<NPCBase, AnimationManager.Animator>>(Expression.Field(Expression.Field(npc, "data"), "animator"), npc).Compile();
            foreach (string line in File.ReadAllLines(HitsFile))
            {
                string[] parts = line.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                Clip clip = new Clip { Length = float.Parse(parts[1], CultureInfo.InvariantCulture), Hits = new Hit[parts.Length - 2] };
                for (int i = 2; i < parts.Length; i++)
                {
                    string[] hit = parts[i].Split(':');
                    clip.Hits[i - 2] = new Hit { Time = float.Parse(hit[0], CultureInfo.InvariantCulture), Sound = hit[1] };
                }
                clips[parts[0]] = clip;
            }
        }

        private Clip ClipOf(NPCType type)
        {
            Clip clip;
            if (!byType.TryGetValue(type.Type, out clip))
            {
                NPCTypeNormalSettings settings = type.GetRawSettings() as NPCTypeNormalSettings;
                if (settings != null)
                {
                    clips.TryGetValue(settings.key, out clip);
                }
                byType[type.Type] = clip;
            }
            return clip;
        }

        public void Update(Vector3 ear)
        {
            if (!loaded)
            {
                Load();
            }
            int played = 0;
            int frame = Time.frameCount;
            Pipliz.Vector3Int center = new Pipliz.Vector3Int(ear).ToChunk();
            for (int x = -1; x <= 1; x++)
            {
                for (int y = -1; y <= 1; y++)
                {
                    for (int z = -1; z <= 1; z++)
                    {
                        Pipliz.Collections.SortedList<NPCID, NPCBase> npcs;
                        if (!NPCManagerInternal.TryGetByChunk(center.Add(x * ChunkSize, y * ChunkSize, z * ChunkSize), out npcs))
                        {
                            continue;
                        }
                        for (int i = 0; i < npcs.Count; i++)
                        {
                            NPCBase npc = npcs.GetValueAtIndex(i);
                            if ((npc.Position - ear).sqrMagnitude < Reach * Reach)
                            {
                                Listen(npcs.GetKeyAtIndex(i), npc, frame, ref played);
                            }
                        }
                    }
                }
            }
            if (frame % 300 == 0)
            {
                Forget(frame);
            }
        }

        private void Listen(NPCID id, NPCBase npc, int frame, ref int played)
        {
            Clip clip = ClipOf(npc.Type);
            if (clip == null)
            {
                return;
            }
            AnimationManager.Animator animator = animatorOf(npc);
            Heard last;
            bool known = heard.TryGetValue(id, out last) && last.Type == npc.Type.Type && last.Frame >= frame - 2;
            float now = animator.CurrentStateProgress % clip.Length;
            heard[id] = new Heard { Type = npc.Type.Type, Progress = now, Frame = frame };
            if (!known || animator.CurrentState != AnimationManager.Animator.AnimationState.Idle)
            {
                return;
            }
            for (int i = 0; i < clip.Hits.Length && played < MaxPerFrame; i++)
            {
                float time = clip.Hits[i].Time;
                bool passed = now >= last.Progress ? time > last.Progress && time <= now : time > last.Progress || time <= now;
                if (passed)
                {
                    AudioManager.Play(npc.Position, clip.Hits[i].Sound);
                    played++;
                    Played++;
                }
            }
        }

        private void Forget(int frame)
        {
            gone.Clear();
            foreach (KeyValuePair<NPCID, Heard> pair in heard)
            {
                if (pair.Value.Frame < frame - 300)
                {
                    gone.Add(pair.Key);
                }
            }
            for (int i = 0; i < gone.Count; i++)
            {
                heard.Remove(gone[i]);
            }
        }
    }
}
