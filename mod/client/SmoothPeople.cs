using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using Unity.Collections;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace AmbryVisuals
{
    /// <summary>
    /// The game gives every triangle of a colonist or monster its own flat normals, so faces and clothes look chiselled.
    /// This rounds them in place, off the main thread, and keeps edges sharper than 60 degrees. A failure leaves the rest flat.
    /// </summary>
    public class SmoothPeople
    {
        private const float HardEdge = .5f;                                               // cosine of 60 degrees
        private const double Budget = 3.0;                                                // milliseconds of one call on the main thread

        /// <summary>The game's private vertex of a person: AnimationManager.HarryVertColor. The last colour value names the bone.</summary>
#pragma warning disable 649                                                               // filled by copying the game's buffer
        private struct Vertex
        {
            public float3 Position;
            public half4 Normal;
            public half4 Tangent;
            public half4 Color;
        }
#pragma warning restore 649

        private const int Stride = 36;

        /// <summary>Room in the buffers and the end of 16-bit corners. A larger person is left alone: copying one wrote past the buffers and crashed the client.</summary>
        private const int Most = 65536;

        /// <summary>
        /// One mesh on its way. The buffers are used again: fresh ones for every mesh made the game stop for 50 ms to clean up.
        /// What is exchanged with the game lies in native memory, so nothing has to be pinned.
        /// </summary>
        private sealed class Work
        {
            public Mesh Mesh;
            public Mesh Ragdoll;
            public int VertexCount;
            public int IndexCount;
            public NativeArray<ushort> Triangles = new NativeArray<ushort>(Most, Allocator.Persistent, NativeArrayOptions.UninitializedMemory);
            public NativeArray<Vertex> Vertices = new NativeArray<Vertex>(Most, Allocator.Persistent, NativeArrayOptions.UninitializedMemory);
            public readonly Vector3[] Areas = new Vector3[Most];
            public readonly Vector3[] Facing = new Vector3[Most];
            public readonly int[] Next = new int[Most];
            public readonly int[] Head = new int[Most];
            public readonly Dictionary<(int, int, int, ushort), int> First = new Dictionary<(int, int, int, ushort), int>(Most);
            public Exception Error;
        }

        private readonly ConcurrentQueue<Work> finished = new ConcurrentQueue<Work>();
        private readonly Stack<Work> idle = new Stack<Work>();
        private readonly HashSet<int> seen = new HashSet<int>();
        private readonly Stopwatch clock = new Stopwatch();
        private int cursor, smoothed, foreign;
        private long vertices;
        private double worst;
        private Mesh last;
        private Exception broken;

        public string State => broken != null ? "people disabled: " + broken : smoothed + " of " + seen.Count + " people smoothed, " + vertices + " vertices, " + foreign + " unknown, slowest call " + worst.ToString("0.0") + " ms";

        /// <summary>Call it every frame: it handles at most three people at a time, and without new ones it costs nothing.</summary>
        public void Update()
        {
            if (broken != null || !AnimationManager.Meshes.IsAllocated)
            {
                return;
            }
            try
            {
                clock.Restart();
                if (cursor == 0 && idle.Count == 0 && seen.Count == 0)
                {
                    for (int i = 0; i < 3; i++)
                    {
                        idle.Push(new Work());
                    }
                }
                while (clock.Elapsed.TotalMilliseconds < Budget && finished.TryDequeue(out Work done))
                {
                    Apply(done);
                }
                if (cursor > AnimationManager.Meshes.Count || cursor > 0 && !ReferenceEquals(AnimationManager.Meshes[cursor - 1].StaticMesh, last))
                {
                    cursor = 0;                                                           // the main menu threw the people of the last world away
                }
                while (idle.Count > 0 && clock.Elapsed.TotalMilliseconds < Budget && cursor < AnimationManager.Meshes.Count)
                {
                    AnimationManager.MeshData people = AnimationManager.Meshes[cursor++];
                    last = people.StaticMesh;
                    if (last != null && seen.Add(last.GetInstanceID()))
                    {
                        Read(people);
                    }
                }
                worst = Math.Max(worst, clock.Elapsed.TotalMilliseconds);
            }
            catch (Exception exception)
            {
                broken = exception;
            }
        }

        private void Read(AnimationManager.MeshData people)
        {
            Mesh mesh = people.StaticMesh;
            if (!mesh.isReadable || mesh.subMeshCount != 1 || mesh.GetVertexBufferStride(0) != Stride || mesh.indexFormat != IndexFormat.UInt16 || mesh.GetVertexAttributeFormat(VertexAttribute.Normal) != VertexAttributeFormat.Float16)
            {
                foreign++;
                return;
            }
            Work work;
            using (Mesh.MeshDataArray data = Mesh.AcquireReadOnlyMeshData(mesh))
            {
                NativeArray<Vertex> source = data[0].GetVertexData<Vertex>();
                NativeArray<ushort> corners = data[0].GetIndexData<ushort>();
                if (source.Length > Most || corners.Length > Most || corners.Length % 3 != 0)          // the lengths that are copied, not what the mesh says about itself
                {
                    foreign++;
                    return;
                }
                for (int i = 0; i < corners.Length; i++)
                {
                    if (corners[i] >= source.Length)
                    {
                        foreign++;
                        return;
                    }
                }
                work = idle.Pop();
                work.Mesh = mesh;
                work.Ragdoll = people.Bones != null && people.Bones.Length == 16 ? people.SkinnedMesh : null;                                   // only bodies of 16 bones can fall
                work.VertexCount = source.Length;
                work.IndexCount = corners.Length;
                NativeArray<Vertex>.Copy(source, 0, work.Vertices, 0, source.Length);
                NativeArray<ushort>.Copy(corners, 0, work.Triangles, 0, corners.Length);
            }
            Task.Run(() =>
            {
                try
                {
                    Smooth(work);
                }
                catch (Exception exception)
                {
                    work.Error = exception;
                }
                finished.Enqueue(work);
            });
        }

        private void Apply(Work work)
        {
            if (work.Error != null)
            {
                throw new InvalidOperationException("mesh of " + work.VertexCount + " vertices", work.Error);
            }
            if (work.Mesh != null)
            {
                work.Mesh.SetVertexBufferData(work.Vertices, 0, 0, work.VertexCount, 0, MeshUpdateFlags.DontRecalculateBounds | MeshUpdateFlags.DontValidateIndices);
                if (work.Ragdoll != null && work.Ragdoll.vertexCount == work.VertexCount)
                {
                    Vector3[] normals = new Vector3[work.VertexCount];
                    for (int i = 0; i < normals.Length; i++)
                    {
                        normals[i] = new Vector3(work.Vertices[i].Normal.x, work.Vertices[i].Normal.y, work.Vertices[i].Normal.z);
                    }
                    work.Ragdoll.SetNormals(normals);
                }
                smoothed++;
                vertices += work.VertexCount;
            }
            work.Mesh = work.Ragdoll = null;
            idle.Push(work);
        }

        /// <summary>
        /// Every vertex gets the area-weighted facing of all triangles that meet in its place, except those behind a hard edge.
        /// Vertices are kept in the space of their bone, so places are compared only within one bone.
        /// </summary>
        private static void Smooth(Work work)
        {
            NativeArray<Vertex> vertices = work.Vertices;
            NativeArray<ushort> triangles = work.Triangles;
            Vector3[] areas = work.Areas, facing = work.Facing;
            int[] next = work.Next, head = work.Head;
            Dictionary<(int, int, int, ushort), int> first = work.First;
            int count = work.VertexCount;
            Array.Clear(areas, 0, count);
            first.Clear();
            for (int i = 0; i < work.IndexCount; i += 3)
            {
                Vector3 a = vertices[triangles[i]].Position, b = vertices[triangles[i + 1]].Position, c = vertices[triangles[i + 2]].Position;
                Vector3 area = Vector3.Cross(b - a, c - a);
                areas[triangles[i]] += area;
                areas[triangles[i + 1]] += area;
                areas[triangles[i + 2]] += area;
            }
            for (int i = 0; i < count; i++)
            {
                facing[i] = areas[i] / Mathf.Max(areas[i].magnitude, 1e-20f);
                float3 p = math.round(vertices[i].Position * 1e5f);
                (int, int, int, ushort) place = ((int)p.x, (int)p.y, (int)p.z, vertices[i].Color.w.value);
                next[i] = first.TryGetValue(place, out int other) ? other : -1;
                first[place] = i;
            }
            foreach (int start in first.Values)
            {
                for (int i = start; i >= 0; i = next[i])
                {
                    head[i] = start;
                }
            }
            for (int i = 0; i < count; i++)
            {
                Vector3 sum = Vector3.zero;
                for (int k = head[i]; k >= 0; k = next[k])
                {
                    if (Vector3.Dot(facing[k], facing[i]) > HardEdge)
                    {
                        sum += areas[k];
                    }
                }
                float length = sum.magnitude;
                if (length > 0f)
                {
                    sum /= length;
                    Vertex vertex = vertices[i];
                    vertex.Normal = new half4(new half(sum.x), new half(sum.y), new half(sum.z), vertex.Normal.w);
                    vertices[i] = vertex;
                }
            }
        }
    }
}
