using System;
using System.Reflection;
using System.Runtime.InteropServices;
using NPC;
using Unity.Burst;
using Unity.Mathematics;
using UnityEngine;
using Job = NPC.NPCManagerInternal.NPCUpdating.NPCVisualChunkJob;
using Work = NPC.NPCManagerInternal.NPCUpdating.NPCVisualJobWrapper;

namespace AmbryVisuals
{
    /// <summary>
    /// People and monsters walk on the cubes; this draws them on the smooth ground. The game collects everybody it is about to draw
    /// in worker jobs, and each job is followed by one that moves its people up or down. Where they really are does not change.
    /// </summary>
    public class Footing
    {
        /// <summary>The game keeps the middle of a body: this far above the middle of the block it stands in.</summary>
        private const float Sole = .4f;

        private sealed class Seat
        {
            public readonly FieldInfo Field;
            public readonly Job Mine;
            public readonly FunctionPointer<Job> Pointer;
            public Work[] Jobs;
            public Job Game;

            public Seat(string field)
            {
                Field = typeof(NPCManagerInternal.NPCUpdating).GetField(field, BindingFlags.NonPublic | BindingFlags.Static);
                Mine = Run;                                                                  // kept, or the collector would free the code behind the pointer
                Pointer = new FunctionPointer<Job>(Marshal.GetFunctionPointerForDelegate(Mine));
            }

            private void Run(int index, float shadows)
            {
                Game(index, shadows);
                try
                {
                    Raise(ref Jobs[index]);
                }
                catch (Exception exception)
                {
                    broken = exception;                                                      // an exception must not leave a job of the engine
                }
            }
        }

        private static volatile Exception broken;
        private Seat[] seats;

        public string State => broken == null ? "people on the ground" : "people on cubes: " + broken;

        /// <summary>Call it every frame: the game makes its jobs when the first person appears.</summary>
        public void Update()
        {
            if (seats == null)
            {
                seats = new[] { new Seat("VisualJobsSeat0"), new Seat("VisualJobsSeat1") };
            }
            foreach (Seat seat in seats)
            {
                Work[] jobs = (Work[])seat.Field.GetValue(null);
                for (int i = 0; jobs != null && i < jobs.Length; i++)
                {
                    if (jobs[i].Job.JobPointer.Value != seat.Pointer.Value)
                    {
                        seat.Game = jobs[i].Job.JobPointer.Invoke;
                        seat.Jobs = jobs;
                        jobs[i].Job.JobPointer = seat.Pointer;
                    }
                }
            }
        }

        private static void Raise(ref Work work)
        {
            if (broken != null || SmoothGround.Broken)
            {
                return;
            }
            float3 origin = FloatingOrigin.OriginFloats;
            for (int i = 0; i < work.NPCDrawsVertex.Count; i++)
            {
                ref Work.DrawcallVertex person = ref work.NPCDrawsVertex.GetAt(i);
                person.Matrix.m13 += SmoothGround.Lift(new float3(person.Matrix.m03, person.Matrix.m13 - Sole, person.Matrix.m23) + origin);
            }
            for (int i = 0; i < work.Repositions.Count; i++)
            {
                ref Work.Reposition body = ref work.Repositions.GetAt(i);
                if (body.Position.HasValue)
                {
                    Vector3 p = body.Position.Value;
                    p.y += SmoothGround.Lift(new float3(p.x, p.y - Sole, p.z) + origin);
                    body.Position = p;
                }
            }
        }
    }
}
