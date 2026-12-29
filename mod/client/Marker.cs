using System;
using System.Reflection;
using ColonySurvival.Client.Scenes.Ingame.FirstPerson;
using Unity.Mathematics;
using UnityEngine;

namespace AmbryVisuals
{
    /// <summary>
    /// The frame around the block that will be hit is part of the cubes, so a raised slope would hide it.
    /// This makes the frame as high as the drawn ground over that block. Which block is hit does not change.
    /// </summary>
    public class Marker
    {
        private static readonly Array Seats = (Array)typeof(ManagementObject).GetField("RuntimeReferencesBySeat", BindingFlags.NonPublic | BindingFlags.Static).GetValue(null);
        private static readonly FieldInfo Frame = Seats.GetType().GetElementType().GetField("VoxelSelectionTransform");
        private readonly Transform[] frames = new Transform[Seats.Length];

        /// <summary>Call it after the game has placed the frame.</summary>
        public void Update()
        {
            for (int i = 0; i < frames.Length; i++)
            {
                if (frames[i] == null)
                {
                    frames[i] = (Transform)Frame.GetValue(Seats.GetValue(i));
                    if (frames[i] == null) continue;
                }
                Vector3 size = frames[i].localScale;
                if (Mathf.Abs(size.x - 1f) > .1f || Mathf.Abs(size.y - 1f) > .1f || Mathf.Abs(size.z - 1f) > .1f)
                {
                    continue;                                                                // an object, not a block of ground
                }
                float up = SmoothGround.Raised((int3)math.round((float3)FloatingOrigin.FakeToReal(frames[i].localPosition)));
                if (up > .02f)
                {
                    frames[i].localScale = size + new Vector3(0f, up, 0f);
                    frames[i].localPosition += new Vector3(0f, up * .5f, 0f);
                }
            }
        }
    }
}
