using System;
using System.Collections.Generic;
using System.Reflection;
using Client.ControlledMeshes;
using Shared;
using StandardAssets.Characters.Physics;
using Unity.Mathematics;
using UnityEngine;

namespace AmbryVisuals
{
    /// <summary>
    /// Players walk on the drawn slopes. The body keeps the cubes and the collisions of the game, so walls, floors and the server
    /// see nothing new; it only climbs one-block steps of natural ground by itself, and the eye glides along the drawn surface
    /// instead of jumping with the body. Other players are drawn on the same surface. Main thread only.
    /// </summary>
    public class Stride
    {
        private const BindingFlags Hidden = BindingFlags.NonPublic | BindingFlags.Instance;
        private static readonly FieldInfo StepOffset = typeof(OpenCharacterController).GetField("m_StepOffset", Hidden);
        private static readonly FieldInfo Inputs = typeof(PlayerBody).GetField("inputs", Hidden), Velocity = typeof(PlayerBody).GetField("velocity", Hidden), Crouch = typeof(PlayerBody).GetField("crouchCurrent", Hidden);
        private static readonly FieldInfo Interpolator = typeof(NetworkBody).GetField("interpolator", Hidden), Goal = typeof(BodyInterpolator).GetField("positionGoal", Hidden);

        /// <summary>One block and a little.</summary>
        private const float Step = 1.05f;

        /// <summary>The game draws the middle of another player this far above the soles.</summary>
        private const float Middle = .9f;

        private sealed class Seat
        {
            public PlayerBody Body;
            public float GameStep, Wanted, Gap, Carried;
            public bool Walks, Jumped, OnGround;
            public Vector3 At;
        }

        private readonly Seat[] seats = { new Seat(), new Seat() };
        private readonly Dictionary<NetworkBody, Vector3> others = new Dictionary<NetworkBody, Vector3>();

        private object hook;
        private Exception broken;

        public string State => broken == null ? "players on the ground" : "players on cubes: " + broken;

        /// <summary>Call it every frame: the game makes new callback lists when it loads its mods. Ours come between the keys and the movement of the players, and right after it, before anything aims through their eyes.</summary>
        public void Attach()
        {
            if (ReferenceEquals(hook, ModLoader.Callbacks.OnUpdate) || ModLoader.Callbacks.OnUpdate == null) return;
            ModLoader.Callbacks.OnUpdate.AddCallback((Action)(() => Tick(Climb)), SmoothGround.Describe("ambry.stride.step", -301f));
            ModLoader.Callbacks.OnUpdate.AddCallback((Action)(() => Tick(Update)), SmoothGround.Describe("ambry.stride.eye", -299f));
            ModLoader.Callbacks.OnUpdate.Sort();                                             // or both would run last
            hook = ModLoader.Callbacks.OnUpdate;
        }

        private void Tick(Action work)
        {
            if (broken != null) return;
            try
            {
                if (SmoothGround.Broken) Stop();
                else work();
            }
            catch (Exception exception)
            {
                broken = exception;
                Stop();
            }
        }

        /// <summary>Lets a player who walks towards a step of a slope go up without a jump.</summary>
        private void Climb()
        {
            foreach (Seat seat in seats)
            {
                if (seat.Body == null || !seat.Walks) continue;
                OpenCharacterController legs = seat.Body.CharController;
                Vector2 keys = ((PlayerBody.BodyInputs)Inputs.GetValue(seat.Body)).MoveDirection;
                Vector3 ahead = Quaternion.Euler(0, seat.Body.Camera.transform.eulerAngles.y, 0) * new Vector3(keys.x, 0, keys.y);
                bool step = legs.isGrounded && ahead.sqrMagnitude > .01f && SmoothGround.Steps(GameManager.WorldContext.World, seat.Body.PositionReal, FloatingOrigin.FakeToReal(legs.GetFootWorldPosition()).y, legs.GetRadius(), ahead.normalized);
                StepOffset.SetValue(legs, step ? Step : seat.GameStep);
            }
        }

        private void Update()
        {
            World world = GameManager.WorldContext.World;
            for (int i = 0; i < LocalSeatManager.RuntimeCount && i < seats.Length; i++)
            {
                PlayerBody body = LocalSeatManager.GetRuntimeAt(i)?.PlayerBody;
                Seat seat = seats[i];
                if (body != seat.Body)
                {
                    seat.Body = body;
                    seat.Walks = false;
                    if (body != null) seat.GameStep = (float)StepOffset.GetValue(body.CharController);
                }
                if (body != null && world != null) Walk(world, seat);
            }
            if (world == null || NetworkBody.ActiveBodies.Count == 0)
            {
                others.Clear();
                return;
            }
            foreach (NetworkBody body in NetworkBody.ActiveBodies) Raise(world, body);
        }

        /// <summary>Gives the step of the game back; the eye follows by itself.</summary>
        private void Stop()
        {
            foreach (Seat seat in seats)
            {
                if (seat.Body != null && seat.Walks) StepOffset.SetValue(seat.Body.CharController, seat.GameStep);
                seat.Walks = false;
            }
        }

        private static void Walk(World world, Seat seat)
        {
            PlayerBody body = seat.Body;
            OpenCharacterController legs = body.CharController;
            Vector3 at = body.PositionReal, last = seat.At;
            seat.At = at;
            if (!body.enabled || !body.IsLoaded || body.CurrentControl != PlayerBody.EControlType.FirstPerson || ((PlayerBody.BodyInputs)Inputs.GetValue(body)).IsFlying || ControlledMeshes.IsPlayerAttachedToMesh(body.AssignedProfileIndex))
            {
                if (seat.Walks) StepOffset.SetValue(legs, seat.GameStep);
                seat.Walks = false;
                return;
            }
            float feet = FloatingOrigin.FakeToReal(legs.GetFootWorldPosition()).y, radius = legs.GetRadius(), dt = Mathf.Min(Time.unscaledDeltaTime, .2f), cube, drawn;
            bool grounded = legs.isGrounded, natural = SmoothGround.Under(world, at, feet, radius, out cube, out drawn), before = seat.OnGround;
            if (grounded) seat.Jumped = false;
            else if (Mathf.Abs(((Vector3)Velocity.GetValue(body)).y + 3) > 5) seat.Jumped = true;    // up, or down faster than from a step
            seat.OnGround = grounded || natural && !seat.Jumped && feet - cube < Step + .1f;      // down a slope the body falls from step to step
            float want = feet;
            if (natural && seat.OnGround && (!grounded || feet - cube < .2f))
            {
                want = drawn;
            }
            else if (!seat.OnGround)
            {
                seat.Carried = Mathf.Lerp(seat.Carried, natural ? drawn - cube : 0, 1 - Mathf.Exp(-8 * dt));    // a jump starts and ends on the slope
                want = natural ? Mathf.Max(feet + seat.Carried, drawn) : feet + seat.Carried;
            }
            float moved = new Vector2(at.x - last.x, at.z - last.z).magnitude, leap = want - seat.Wanted;
            if (!seat.Walks || (at - last).sqrMagnitude > 9)
            {
                seat.Gap = 0;                                                                // entered, landed from flying or was sent elsewhere
            }
            else if ((seat.OnGround || before) && Mathf.Abs(leap) > .04f + 1.7f * moved)
            {
                seat.Gap = Mathf.Clamp(seat.Gap - leap, -Step, Step);                        // a stair or the edge of something built: the eye follows softly, as the game does it
            }
            seat.Walks = true;
            seat.Wanted = want;
            seat.Gap = Mathf.MoveTowards(seat.Gap, 0, dt * Mathf.Max(10 * Mathf.Abs(seat.Gap), 1));
            float shown = want + seat.Gap;
            ushort head;
            if (shown > feet && world.TryGetTypeAt(new Pipliz.Vector3Int(at + new Vector3(0, shown - feet + .2f, 0)), out head) && SmoothGround.Solid(head)) shown = feet;
            if (seat.OnGround) seat.Carried = shown - feet;
            body.Camera.SetCameraOffset(new Vector3(0, shown - feet + (float)Crouch.GetValue(body), 0));
        }

        /// <summary>Lifts every position that arrives once; the game glides from one to the next.</summary>
        private void Raise(World world, NetworkBody body)
        {
            object glide = Interpolator.GetValue(body);
            Vector3 goal = ((BodyInterpolator)glide).GoalPosition, done;
            if (others.TryGetValue(body, out done) && done == goal) return;
            float cube, drawn;
            if (SmoothGround.Under(world, goal, goal.y - Middle, .25f, out cube, out drawn))
            {
                goal.y += drawn - cube;
                Goal.SetValue(glide, goal);
                Interpolator.SetValue(body, glide);
            }
            others[body] = goal;
        }
    }
}
