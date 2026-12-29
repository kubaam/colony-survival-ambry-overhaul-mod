using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using Meshing;
using Pipliz.Collections.Native;
using Unity.Mathematics;
using UnityEngine;
using V = Pipliz.Vector3Int;

namespace AmbryVisuals
{
    /// <summary>
    /// Natural ground without steps: moves the corners of the terrain pieces after the game has built them and before it hands
    /// them to the graphics card. A corner depends only on the blocks of the world around it, so neighbouring pieces always meet.
    /// Collision, digging and paths keep the cubes. Any failure puts every piece back to the game's own shape.
    /// </summary>
    public static unsafe class SmoothGround
    {
        private const BindingFlags Hidden = BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;
        /// <summary>Everything below Natural leaves the surface of the ground open. Plant is any object that stands in a block, Hung one that is fixed to a wall.</summary>
        private const byte Air = 0, Plant = 1, Hung = 2, Tree = 3, Natural = 4, Water = 5, Built = 6, Unknown = 7;

        /// <summary>Blocks a corner looks at to each side and how far up and down a column is followed.</summary>
        private const int Reach = 4, Climb = 5, Near = 2;
        /// <summary>A step this high is a wall: hills climb by one or two blocks, only people cut more. The ground ends there, upright and sharp.</summary>
        private const int Wall = 3;
        private const float Sigma = 1.8f, NormalSigma = 2.6f;                               // light needs a calmer surface than the shape
        private const float MaxSide = .45f, MaxUp = 2f;

        /// <summary>Lifts are kept in one byte.</summary>
        private const float LiftStep = 1 / 32f;

        /// <summary>How far the ground may rise or fall at the feet of an object on a slope.</summary>
        private const float FeetUp = .35f, FeetDown = -.1f;

        /// <summary>Upright part of the normal where rock begins to show through grass, and where it is strongest.</summary>
        private const float RockFrom = .72f, RockFull = .54f, RockMost = .8f;

        /// <summary>How far grass rolls over the edge of a wall, and how thick the turf that hangs over it stays.</summary>
        private const float Roll = .14f, Turf = .4f;

        /// <summary>Added to the number of the second surface: the shader paints it as rock between grass. Numbers of surfaces stay below it.</summary>
        private const int RockMark = 1024;

        /// <summary>Block grid of one worker: the piece of 32 and 8 blocks around it.</summary>
        private const int Pad = 8, S = 48, Edge = Reach + Near, W = 32 + 2 * Edge, Rows = 38;
        private const sbyte NoTop = sbyte.MinValue, Unread = sbyte.MaxValue;

        /// <summary>After a failure the game's own shape, shader and picture stay on.</summary>
        public static bool Broken;
        public static string Error = "";
        private static long Pieces;
        private static double WorkMs, WorstMs;

        public static string State => (Broken ? "smooth ground off, " : "smooth ground: ") + Pieces + " pieces in " + WorkMs.ToString("0") + " ms, longest frame " + WorstMs.ToString("0.0") + " ms";

        /// <summary>Our shader is on the ground, so corners may carry data for it.</summary>
        private static bool packed;
        private const string ShaderFile = "gamedata/mods/AmbryColonists/client/ambryground.bundle";
        private static Shader ownShader, gameShader;
        private static bool shaderRead;

        private static readonly Stopwatch Clock = Stopwatch.StartNew();
        private static readonly FieldInfo Workers = typeof(ChunkMesher).GetField("makeBufferData", Hidden);
        private static readonly FieldInfo Native = typeof(ChunkMesherLightmapJob).GetField("nativeData", Hidden);
        private static readonly float[] Weight = new float[2 * Reach], Wide = new float[2 * Reach];
        private static byte[] kinds;
        private static bool[] ore, grass, dirt, torch;
        private static int stone, snow, sand;
        /// <summary>Side of the block a hung torch is fixed to.</summary>
        private static int2[] wall;
        private static object readHook, blockHook;
        private static int doneFrame = -1;
        private static bool rebuild;
        private static int sandFace = -1;

        /// <summary>Natural ground that can be the third kind in a cell: its number (from 1) by face, and the faces in that order for the table of the shader.</summary>
        private static byte[] third = new byte[0];
        public static int[] ThirdFaces = new int[0];
        private static readonly bool[] lawn = new bool[16];

        private struct Job
        {
            public ChunkMesher.MeshResult* Result;
            public Rendering.UShort6* Faces;
            public int FaceCount;
        }

        private sealed class Scratch
        {
            public readonly ushort[] Type = new ushort[S * S * S];
            public readonly byte[] Kind = new byte[S * S * S];
            public readonly sbyte[] Top = new sbyte[W * W * Rows];
            /// <summary>How far the ground is lowered under every torch, by its cell.</summary>
            public readonly Dictionary<int, float> Sunk = new Dictionary<int, float>();
            public readonly float3[] Moved = new float3[33 * 33 * 33];
            public readonly float3[] Normal = new float3[33 * 33 * 33];
            public readonly bool[] Exact = new bool[33 * 33 * 33];

            /// <summary>Lush and dry spots of the meadows, 0 to 3, so that far hills are not one flat green.</summary>
            public readonly byte[] Spot = new byte[33 * 33 * 33];
            public readonly ushort[] Light = new ushort[33 * 33 * 33];

            /// <summary>Up to four surfaces around every corner and how much of each there is.</summary>
            public readonly int[] Surface = new int[33 * 33 * 33 * 4];
            public readonly float[] Share = new float[33 * 33 * 33 * 4];
            public readonly bool[] Have = new bool[33 * 33 * 33];

            /// <summary>Tops of this piece that moved, and how far each of their corners went up or down in steps of LiftStep.</summary>
            public readonly List<ushort> Cells = new List<ushort>();
            public readonly List<uint> Lifts = new List<uint>();
        }

        private static readonly ConcurrentDictionary<int3, (ushort[] Cells, uint[] Lifts)> Tops = new ConcurrentDictionary<int3, (ushort[], uint[])>();
        private static float nextPrune;
        private static readonly ThreadLocal<Scratch> Own = new ThreadLocal<Scratch>(() => new Scratch());

        /// <summary>Called every frame: the game makes new callback lists when it loads its mods.</summary>
        public static void Update()
        {
            if (!shaderRead)
            {
                shaderRead = true;
                AssetBundle bundle = System.IO.File.Exists(ShaderFile) ? AssetBundle.LoadFromMemory(System.IO.File.ReadAllBytes(ShaderFile)) : null;
                Shader[] found = bundle == null ? new Shader[0] : bundle.LoadAllAssets<Shader>();
                ownShader = found.Length > 0 && found[0].isSupported ? found[0] : null;
                packed = ownShader != null;
            }
            Material ground = ownShader == null ? null : TerrainMaterial.Get();
            if (ground != null)
            {
                if (ground.shader != ownShader) gameShader = ground.shader;                  // the game makes this material anew on every join
                Shader wanted = Broken ? gameShader : ownShader;
                if (ground.shader != wanted) ground.shader = wanted;
            }
            if (!ReferenceEquals(readHook, ThreadPhase.StaticCallbacks.OnEndReadOnly) && ThreadPhase.StaticCallbacks.OnEndReadOnly != null)
            {
                for (int i = 0; i < Weight.Length; i++)
                {
                    float o = i - Reach + .5f;
                    Weight[i] = Mathf.Exp(-o * o / (2 * Sigma * Sigma));
                    Wide[i] = Mathf.Exp(-o * o / (2 * NormalSigma * NormalSigma));
                }
                ThreadPhase.StaticCallbacks.OnEndReadOnly.AddCallback(Shape, Describe("ambry.smoothground"));
                readHook = ThreadPhase.StaticCallbacks.OnEndReadOnly;
            }
            if (!ReferenceEquals(blockHook, World.Callbacks.OnBlockChange) && World.Callbacks.OnBlockChange != null)
            {
                World.Callbacks.OnBlockChange.AddCallback((Action<World.Callbacks.BlockChangeData>)Changed, Describe("ambry.smoothground.blocks"));
                blockHook = World.Callbacks.OnBlockChange;
            }
            if (GameManager.WorldContext.World == null)
            {
                kinds = null;                                                                // the next world may number its blocks differently
                ThirdFaces = Array.Empty<int>();                                             // and its faces: the photo surfaces look them up before the first piece of it is drawn
                Tops.Clear();
            }
            else if (rebuild && GameManager.WorldContext.World.MeshTracker != null)
            {
                rebuild = false;
                GameManager.WorldContext.World.MeshTracker.RemakeAllMeshes();
            }
        }

        /// <summary>Forgets the pieces the player has left behind.</summary>
        public static void Prune(Vector3 eye)
        {
            if (Time.unscaledTime < nextPrune || GameManager.WorldContext.World == null)
            {
                return;
            }
            nextPrune = Time.unscaledTime + 10f;
            int far = GameManager.WorldContext.World.GetNativeReadData().DrawDistance + 96;
            foreach (int3 at in Tops.Keys)
            {
                if (Math.Abs(at.x - eye.x) > far || Math.Abs(at.z - eye.z) > far) Tops.TryRemove(at, out _);
            }
        }

        /// <summary>For people: how far the drawn ground is above or below the block they stand on. Safe on every thread.</summary>
        public static float Lift(float3 feet)
        {
            int3 block = (int3)math.round(feet);
            for (int k = 0; k < 3 && !Broken; k++)                                           // on a step the feet are between two blocks
            {
                int3 b = block + new int3(0, k == 0 ? -1 : k == 1 ? 0 : -2, 0), at = b & -32;
                if (!Tops.TryGetValue(at, out (ushort[] Cells, uint[] Lifts) piece)) continue;
                b -= at;
                int found = Array.BinarySearch(piece.Cells, (ushort)((b.x << 5 | b.y) << 5 | b.z));
                if (found < 0) continue;
                uint l = piece.Lifts[found];
                float fx = math.saturate(feet.x - at.x - b.x + .5f), fz = math.saturate(feet.z - at.z - b.z + .5f);
                float lift = Within(l, fx, fz);
                float ground = at.y + b.y + 1 + lift - feet.y;
                return math.abs(ground) < MaxUp + 1 ? ground : 0;
            }
            return 0;
        }

        public static bool Solid(ushort type)
        {
            byte[] k = kinds;
            return k != null && type < k.Length && k[type] >= Tree && k[type] != Water;
        }

        /// <summary>
        /// The natural ground under a player: the top of the cubes that carry the body and the height that is drawn under its middle.
        /// False on anything built, in water and in the air. Main thread only.
        /// </summary>
        public static bool Under(World world, Vector3 at, float feet, float radius, out float cube, out float drawn)
        {
            cube = drawn = 0;
            if (Broken || kinds == null) return false;
            int x = (int)math.round(at.x), z = (int)math.round(at.z), from = (int)math.floor(feet - .4f), best = int.MinValue;
            if (feet - from > .6f)                                                           // the round foot of the body glides over the edge of the next step
            {
                from++;
                radius += .1f;
            }
            byte kind = Air;
            for (int k = 0; k < 4; k++)
            {
                byte under;
                int y = Floor(world, (int)math.round(at.x + ((k & 1) * 2 - 1) * radius), from, (int)math.round(at.z + ((k >> 1) * 2 - 1) * radius), out under);
                if (y > best) { best = y; kind = under; }
            }
            if (kind != Natural) return false;
            int top = Floor(world, x, best, z, out kind);
            ushort above;
            if (kind != Natural || !world.TryGetTypeAt(new V(x, top + 1, z), out above) || above >= kinds.Length || kinds[above] >= Tree) return false;
            cube = best + .5f;
            drawn = top + .5f;
            int3 block = new int3(x, top, z), piece = block & -32;
            block -= piece;
            if (!Tops.TryGetValue(piece, out (ushort[] Cells, uint[] Lifts) moved)) return false;
            int found = Array.BinarySearch(moved.Cells, (ushort)((block.x << 5 | block.y) << 5 | block.z));
            if (found >= 0) drawn += Within(moved.Lifts[found], at.x - x + .5f, at.z - z + .5f);
            return true;
        }

        /// <summary>The highest block at or up to three below a height, whatever it is.</summary>
        private static int Floor(World world, int x, int from, int z, out byte kind)
        {
            kind = Air;
            for (int y = from; y > from - 4; y--)
            {
                ushort type;
                if (!world.TryGetTypeAt(new V(x, y, z), out type) || type >= kinds.Length) return int.MinValue;
                kind = kinds[type];
                if (kind >= Tree) return y;
            }
            return int.MinValue;
        }

        /// <summary>Whether a step of natural ground, and nothing built of the same height, lies ahead of a player. Main thread only.</summary>
        public static bool Steps(World world, Vector3 at, float feet, float radius, Vector3 ahead)
        {
            bool step = false;
            int y = (int)math.floor(feet + .6f);
            for (int k = 0; k < 6; k++)
            {
                Vector3 p = at + ahead * (radius + (k < 3 ? .05f : .35f)) + new Vector3(ahead.z, 0, -ahead.x) * (radius * .9f * (k % 3 - 1));
                int x = (int)math.round(p.x), z = (int)math.round(p.z);
                ushort type, above;
                if (kinds == null || !world.TryGetTypeAt(new V(x, y, z), out type) || !world.TryGetTypeAt(new V(x, y + 1, z), out above) || type >= kinds.Length || above >= kinds.Length) return false;
                if (type == 0 || Solid(above)) continue;
                if (kinds[type] == Natural) step = true;
                else if (Solid(type) || kinds[type] < Tree && ItemTypes.GetType(type).CollidersAnyPhysics) return false;
            }
            return step;
        }

        private static float Within(uint l, float x, float z)
        {
            return Within((sbyte)l, (sbyte)(l >> 8), (sbyte)(l >> 16), (sbyte)(l >> 24), x, z) * LiftStep;
        }

        /// <summary>Height on the top of a block from its four corners. The square is drawn as two triangles, so it is no smooth blend.</summary>
        public static float Within(float l00, float l10, float l01, float l11, float x, float z)
        {
            if ((l11 - l00) * (l11 - l00) > (l10 - l01) * (l10 - l01) + .001f) return x + z < 1 ? l00 + (l10 - l00) * x + (l01 - l00) * z : l11 + (l01 - l11) * (1 - x) + (l10 - l11) * (1 - z);
            return x > z ? l00 + (l10 - l00) * x + (l11 - l10) * z : l00 + (l11 - l01) * x + (l01 - l00) * z;
        }

        /// <summary>How far the highest corner of the top of a block was raised.</summary>
        public static float Raised(int3 block)
        {
            int3 at = block & -32, b = block - at;
            if (Broken || !Tops.TryGetValue(at, out (ushort[] Cells, uint[] Lifts) piece)) return 0;
            int found = Array.BinarySearch(piece.Cells, (ushort)((b.x << 5 | b.y) << 5 | b.z));
            if (found < 0) return 0;
            uint l = piece.Lifts[found];
            return math.max(0, math.cmax(new int4((sbyte)l, (sbyte)(l >> 8), (sbyte)(l >> 16), (sbyte)(l >> 24)))) * LiftStep;
        }

        public static ModLoader.ModCallbackDescription Describe(string name, float index = 1000000f)
        {
            ModLoader.ModCallbackDescription d = new ModLoader.ModCallbackDescription(name);
            d.Parents = new ModLoader.ModCallbackRelationship[0];
            d.Children = new ModLoader.ModCallbackRelationship[0];
            d.CallbackSortIndex = index;
            return d;
        }

        private static void ReadKinds()
        {
            int count = ItemTypesClient.NativeSolidMeshingMaskByType.Length;
            byte[] k = new byte[count];
            bool[] g = new bool[count], o = new bool[count], d = new bool[count], t = new bool[count];
            int2[] h = new int2[count];
            for (int i = 1; i < count; i++)
            {
                ItemTypes.ItemType type;
                string n = ItemTypes.TryGetType((ushort)i, out type) ? type.Name : "";
                g[i] = n.StartsWith("grass", StringComparison.Ordinal);
                d[i] = n == "dirt" || n == "dirtfen" || n == "dirtheath";
                t[i] = n.StartsWith("torch", StringComparison.Ordinal);
                if (n == "darkstone") stone = i;
                if (n == "snow") snow = i;
                if (n == "sand") sand = i;
                o[i] = n == "darkstone" || n.StartsWith("infinite", StringComparison.Ordinal);
                bool ground = g[i] || d[i] || n == "sand" || n == "silicasand" || n == "snow" || n == "clay" || n == "stoneblock" || n == "darkstone"
                    || n.StartsWith("infinite", StringComparison.Ordinal);
                bool side = n.EndsWith("x+", StringComparison.Ordinal) || n.EndsWith("x-", StringComparison.Ordinal) || n.EndsWith("z+", StringComparison.Ordinal) || n.EndsWith("z-", StringComparison.Ordinal);
                if (side) h[i] = (n[n.Length - 2] == 'x' ? new int2(1, 0) : new int2(0, 1)) * (n[n.Length - 1] == '+' ? 1 : -1);
                k[i] = i == BlockTypes.BuiltinBlocks.Indices.water ? Water
                    : n == "npcblockerair" ? Air
                    : n.StartsWith("log", StringComparison.Ordinal) && n != "logwall" || n.StartsWith("leaves", StringComparison.Ordinal) ? Tree
                    : ItemTypesClient.NativeSolidMeshingMaskByType[i] != 1 ? side && t[i] ? Hung : Plant
                    : ground ? Natural : Built;
            }
            grass = g;
            dirt = d;
            ore = o;
            torch = t;
            wall = h;
            byte[] order = new byte[2048];
            List<int> faces = new List<int>();
            for (int turn = 0; turn < 2 * count && Rendering.TotalLUTIndices <= order.Length; turn++)      // the grasses last: there is room for 15
            {
                int i = turn % count;
                if (g[i] != turn >= count) continue;
                int face = Rendering.GetMaterialIndex((ushort)i, 2);
                if (k[i] != Natural || o[i] && i != stone || order[face] != 0 || faces.Count == 15) continue;
                faces.Add(face);
                order[face] = (byte)faces.Count;
                lawn[faces.Count] = g[i];
            }
            sandFace = sand > 0 ? Rendering.GetMaterialIndex((ushort)sand, 2) : -1;
            third = order;
            ThirdFaces = faces.ToArray();
            kinds = k;
        }

        /// <summary>The game renews only the pieces that touch an edited block; the smoothing looks further.</summary>
        private static void Changed(World.Callbacks.BlockChangeData data)
        {
            byte[] k = kinds;
            if (Broken || k == null || data.TypeOld >= k.Length || data.TypeNew >= k.Length || k[data.TypeOld] == k[data.TypeNew] && dirt[data.TypeOld] == dirt[data.TypeNew])
            {
                return;
            }
            int reach = Reach + 5;                                                           // a slot is known by the two blocks beside it
            for (int x = data.Position.x - reach & -32; x <= data.Position.x + reach; x += 32)
            {
                for (int y = Math.Max(0, data.Position.y - reach) & -32; y <= data.Position.y + reach; y += 32)
                {
                    for (int z = data.Position.z - reach & -32; z <= data.Position.z + reach; z += 32)
                    {
                        ChunkManager.QueueMeshBlockEditFull(new V(x, y, z));
                    }
                }
            }
        }

        private static void Shape()
        {
            if (ChunkManager.Mesher == null || GameManager.WorldContext.World == null || doneFrame == Time.frameCount)
            {
                return;
            }
            doneFrame = Time.frameCount;
            try
            {
                ChunkManager.Mesher.EndJob();                                                // does nothing when the game has already waited for its workers
                List<Job> jobs = new List<Job>();
                foreach (List<ChunkMesherLightmapJob> seat in (List<ChunkMesherLightmapJob>[])Workers.GetValue(ChunkManager.Mesher))
                {
                    foreach (ChunkMesherLightmapJob worker in seat)
                    {
                        ref ChunkMesherLightmapJob.NativeData data = ref ((UnsafeReference<ChunkMesherLightmapJob.NativeData, UnsafePersistentAllocator>)Native.GetValue(worker)).GetRef();
                        for (int i = 0; i < data.MeshResults.Count; i++)
                        {
                            ref ChunkMesher.MeshResult result = ref data.MeshResults.GetRef(i);
                            if (result.MeshTerrain.HasValue)
                            {
                                Job job = new Job();
                                fixed (ChunkMesher.MeshResult* p = &result) job.Result = p;  // native memory, it does not move
                                fixed (Rendering.UShort6* p = &data.BlockMappingLUT.GetRef(0)) job.Faces = p;
                                job.FaceCount = data.BlockMappingLUT.Count;
                                jobs.Add(job);
                            }
                        }
                    }
                }
                if (jobs.Count == 0)
                {
                    return;
                }
                Pieces += jobs.Count;
                if (Broken)
                {
                    return;
                }
                if (kinds == null)
                {
                    ReadKinds();
                }
                double start = Clock.Elapsed.TotalMilliseconds;
                World.WorldNativeReadCopy world = GameManager.WorldContext.World.GetNativeReadData();
                Parallel.For(0, jobs.Count, i => Piece(jobs[i], world, WorldRenderer.GetSliceHeightNextFrame(jobs[i].Result->SeatIndex)));
                double ms = Clock.Elapsed.TotalMilliseconds - start;
                WorkMs += ms;
                WorstMs = Math.Max(WorstMs, ms);
            }
            catch (Exception exception)
            {
                Stop(exception);
            }
        }

        /// <summary>Back to the game's own ground. Pieces of this frame may be half moved, so all are built again as the game made them.</summary>
        public static void Stop(Exception exception)
        {
            Broken = true;
            Error = exception.ToString();
            rebuild = true;
        }

        private static void Piece(Job job, World.WorldNativeReadCopy world, int slice)
        {
            Scratch s = Own.Value;
            int3 at = job.Result->Position;
            Read(s, world, at, slice);
            Array.Clear(s.Have, 0, s.Have.Length);
            Array.Clear(s.Light, 0, s.Light.Length);
            s.Cells.Clear();
            s.Lifts.Clear();
            if (job.Result->MeshWater.HasValue)
            {
                MeshBuffersNativeStruct<UnsafeTempJobAllocator> water = job.Result->MeshWater.Value;
                for (int i = 0; i < water.Vertices.Count; i++)
                {
                    ref MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex w = ref water.Vertices.GetRef(i);
                    int c = Prepare(s, job, w.Position);
                    if (c >= 0) w.Position.xz += s.Moved[c].xz;                              // the shore moves with the land beside it
                }
            }
            MeshBuffersNativeStruct<UnsafeTempJobAllocator> mesh = job.Result->MeshTerrain.Value;
            int count = mesh.Vertices.Count;
            if (count == 0)
            {
                return;
            }
            fixed (MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex* v = &mesh.Vertices.GetRef(0))
            fixed (uint* index = &mesh.Indices.GetRef(0))
            {
                Pipliz.BoundsPipBurst bounds = mesh.VertexLocalBounds;
                for (int q = 0; q < count; q += 4)                              // the light of the tops is used for the sides too: they are one slope now
                {
                    MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex* a = v + q;
                    int side = Side(a);
                    if (side != 2 || s.Kind[Under(a, side)] != Natural)
                    {
                        continue;
                    }
                    for (int i = 0; i < 4; i++)
                    {
                        int c = Slot(a[i].Position);
                        s.Light[c] = (ushort)(Math.Max(s.Light[c] >> 8, a[i].Misc >> 8 & 255) << 8 | Math.Max(s.Light[c] & 255, a[i].Misc & 255));
                    }
                }
                int* kind = stackalloc int[16];                                              // surfaces at the four corners of a face and how much of each
                float* part = stackalloc float[16];
                for (int q = 0; q < count; q += 4)
                {
                    MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex* a = v + q;
                    int side = Side(a), cell = Under(a, side);
                    if (s.Kind[cell] == Tree)
                    {
                        bool bent = false;                                                   // trunks and bushes reach down or up to the slope they stand on
                        for (int i = 0; i < 4; i++)
                        {
                            int c = Prepare(s, job, a[i].Position);
                            bent |= s.Moved[c].y != 0;
                            a[i].Position.y += s.Moved[c].y;
                            bounds.Encapsulate(a[i].Position);
                        }
                        if (bent && packed && side == 2)
                        {
                            float3 up = math.normalizesafe(math.cross(a[2].Position - a[0].Position, a[3].Position - a[1].Position), new float3(0, 1, 0));
                            for (int i = 0; i < 4; i++) a[i].Position = Pack(a[i].Position, (int)(a[i].Misc >> 16), 0, up.y < 0 ? -up : up, 2);
                        }
                        continue;
                    }
                    if (s.Kind[cell] != Natural)
                    {
                        continue;                                                            // its corners touch a built block and stay where they are
                    }
                    int exact = 0;
                    int* slots = stackalloc int[4];
                    for (int i = 0; i < 4; i++)
                    {
                        int c = slots[i] = Prepare(s, job, a[i].Position);
                        exact += s.Exact[c] ? 1 : 0;
                        a[i].Position += s.Moved[c];
                        bounds.Encapsulate(a[i].Position);
                    }
                    if (side == 2) Remember(s, cell);
                    float3 n = math.cross(a[2].Position - a[0].Position, a[3].Position - a[1].Position);
                    if (math.lengthsq(n) < 1e-6f) continue;                                  // a step that has become part of the slope
                    n = math.normalize(n);
                    if (math.dot(n, side == 2 ? new float3(0, 1, 0) : side == 3 ? new float3(0, -1, 0) : side == 0 ? new float3(1, 0, 0) : side == 1 ? new float3(-1, 0, 0) : side == 4 ? new float3(0, 0, 1) : new float3(0, 0, -1)) < 0) n = -n;
                    bool upright = side != 2 && side != 3 && math.abs(n.y) < .25f, sharp = exact > 2 || upright;
                    int light = Math.Max(Math.Max((int)(a[0].Misc >> 8 & 255), (int)(a[1].Misc >> 8 & 255)), Math.Max((int)(a[2].Misc >> 8 & 255), (int)(a[3].Misc >> 8 & 255)));
                    bool wall = upright && packed && PhotoSurfaces.Works && Outdoors(light) > 0;
                    if (sharp && !wall && !(PhotoSurfaces.Works && packed && side == 2 && Open(s, cell)))
                    {
                        continue;                                                            // a tunnel or a cellar: as the game draws it
                    }
                    int cover = side == 2 || side == 3 || upright ? -1 : Cover(s, cell);     // a side is now part of the slope and looks like its surface
                    if (cover >= 0 && cover < job.FaceCount)
                    {
                        uint top = job.Faces[cover].Data[2];
                        for (int i = 0; i < 4; i++) a[i].Misc = top << 16 | a[i].Misc & 0xffff;
                    }
                    for (int i = 0; i < 4; i++)
                    {
                        if (wall) Layers(s, job, cell, side, slots[i], kind + i * 4, part + i * 4);
                        else for (int k = 0; k < 4; k++) { kind[i * 4 + k] = s.Surface[slots[i] * 4 + k]; part[i * 4 + k] = Weighed(s, slots[i], k); }
                    }
                    int own = (int)(a[0].Misc >> 16), other = own, group = Rock(cover >= 0 ? cover : s.Type[cell], job) ? (int)job.Faces[stone].Data[2] : own;
                    float* rock = stackalloc float[4];
                    float rocky = 0;
                    for (int i = 0; i < 4 && !wall && cover >= 0 | side == 2 && grass[cover >= 0 ? cover : s.Type[cell]]; i++)
                    {
                        rock[i] = s.Exact[slots[i]] ? 0 : math.lerp(0, RockMost, Rocky(s.Normal[slots[i]].y)) * math.smoothstep(.98f, 1, Pure(part + i * 4));
                        rocky = math.max(rocky, rock[i]);
                    }
                    float most = 0, seen = 0;
                    for (int i = 0; i < 4; i++)
                    {
                        seen += Share(kind + i * 4, part + i * 4, group);
                        for (int k = 0; k < 4 && Pure(part + i * 4) < .93f; k++)
                        {
                            int m = kind[i * 4 + k];
                            float all = 0;
                            for (int j = 0; j < 4 && m >= 0 && m != group; j++) all += Share(kind + j * 4, part + j * 4, m);
                            if (all > most || all == most && all > 0 && m < other) { most = all; other = m; }
                        }
                    }
                    int last = own;                                                          // three kinds meet here: the second and the third go to the shader, or their border would be cut straight along the cells
                    float more = 0;
                    for (int i = 0; i < 16 && other != own && PhotoSurfaces.Works; i++)
                    {
                        int m = kind[i];
                        if (m < 0 || m >= third.Length || third[m] == 0 || m == group || m == other) continue;
                        float all = 0;
                        for (int j = 0; j < 4; j++) all += Share(kind + j * 4, part + j * 4, m);
                        if (lawn[third[m]] && (lawn[third[own]] || lawn[third[other]])) all *= .2f;      // a fourth kind: another green is missed least
                        if (all > more || all == more && all > 0 && m < last) { more = all; last = m; }
                    }
                    bool bare = rocky > 0 && stone < job.FaceCount && job.Faces[stone].Data[2] < RockMark && other == own;                  // only three surfaces would hold rock, grass and snow
                    if (bare) other = job.Faces[stone].Data[2] | RockMark;
                    else if (other >= RockMark) other = own;
                    for (int i = 0; i < 4; i++)
                    {
                        int c = slots[i], sun = (int)(a[i].Misc >> 8 & 255), room = (int)(a[i].Misc & 255);
                        if (wall) room = (int)math.lerp(room, 255, Outdoors(light) * .8f);   // an open wall, not the inside of a block
                        else if (sharp) { }                                                  // keeps the light of the game, only its border is blended
                        else if (s.Light[c] != 0) { sun = s.Light[c] >> 8; room = s.Light[c] & 255; }
                        else if (!s.Exact[c]) room = (int)math.lerp(room, 255, Outdoors(sun));    // no top of this piece meets here: a cliff, or the seam to the next piece
                        a[i].Misc = a[i].Misc & 0xffff0000 | (sharp && !wall ? (uint)(sun << 8 | room) : (uint)Open(sun, sun) << 8 | Open(room, sun));
                        if (packed)
                        {
                            float mine = Share(kind + i * 4, part + i * 4, group), theirs = Share(kind + i * 4, part + i * 4, other), extra = last == own ? 0 : Share(kind + i * 4, part + i * 4, last), sum = mine + theirs + extra;
                            int thirds = sum > 0 ? (int)math.round(extra / sum * 7) : 0, bits = thirds == 0 && last == own ? 0 : third[last] | thirds << 4;
                            a[i].Misc = a[i].Misc & 0x07fffefe | (uint)(bits & 31) << 27 | (uint)(bits >> 5 & 1) << 8 | (uint)(bits >> 6);
                            a[i].Position = Pack(a[i].Position, other, bare ? rock[i] : other == own || seen == 0 || theirs == 0 ? 0 : theirs / sum, s.Exact[c] || upright ? n : s.Normal[c], s.Spot[c]);
                        }
                    }
                    if (math.lengthsq(a[0].Position - a[2].Position) > math.lengthsq(a[1].Position - a[3].Position) + .001f)
                    {
                        uint o = (uint)q;                                                    // fold the square along its shorter diagonal
                        uint* t = index + q / 4 * 6;
                        t[0] = o + 1; t[1] = o + 2; t[2] = o + 3; t[3] = o + 3; t[4] = o; t[5] = o + 1;
                    }
                }
                mesh.VertexLocalBounds = bounds;
            }
            job.Result->MeshTerrain = mesh;
            ushort[] cells = s.Cells.ToArray();
            uint[] lifts = s.Lifts.ToArray();
            Array.Sort(cells, lifts);
            Tops[at] = (cells, lifts);
        }

        private static void Remember(Scratch s, int cell)
        {
            int x = cell / (S * S) - Pad, y = cell / S % S - Pad, z = cell % S - Pad;
            uint lifts = 0;
            for (int i = 0; i < 4; i++)
            {
                lifts |= (uint)(byte)(sbyte)math.round(s.Moved[((x + (i & 1)) * 33 + y + 1) * 33 + z + (i >> 1)].y / LiftStep) << 8 * i;
            }
            if (lifts != 0)
            {
                s.Cells.Add((ushort)((x << 5 | y) << 5 | z));
                s.Lifts.Add(lifts);
            }
        }

        private static int Side(MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex* a)
        {
            float3 p0 = a[0].Position, p1 = a[1].Position, p2 = a[2].Position;
            return p0.y == p1.y && p0.y == p2.y ? p0.z > p1.z ? 2 : 3 : p0.x == p2.x ? p0.z > p2.z ? 0 : 1 : p0.x < p2.x ? 4 : 5;
        }

        /// <summary>The block a face belongs to.</summary>
        private static int Under(MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex* a, int side)
        {
            float3 middle = (a[0].Position + a[2].Position) * .5f;
            int bx = Mathf.RoundToInt(middle.x - (side == 0 ? .5f : side == 1 ? -.5f : 0)), by = Mathf.RoundToInt(middle.y - (side == 2 ? .5f : side == 3 ? -.5f : 0)), bz = Mathf.RoundToInt(middle.z - (side == 4 ? .5f : side == 5 ? -.5f : 0));
            return Cell(bx, by, bz);
        }

        /// <summary>0 in caves, tunnels and under roofs, 1 under open sky: sunlight loses 17 of 255 with every block it goes sideways.</summary>
        public static float Outdoors(int sun)
        {
            return math.saturate((sun - 110) / 110f);
        }

        /// <summary>The game darkens every step of a slope; under open sky the steps are gone, so half light counts as full light.</summary>
        public static byte Open(int light, int sun)
        {
            return Broken ? (byte)light : (byte)Math.Min(255, light * (1 + Outdoors(sun)));
        }

        private static int Slot(float3 p)
        {
            return ((int)math.round(p.x + .5f) * 33 + (int)math.round(p.y + .5f)) * 33 + (int)math.round(p.z + .5f);
        }

        /// <summary>Works out one corner of the piece, once.</summary>
        private static int Prepare(Scratch s, Job job, float3 p)
        {
            int x = (int)math.round(p.x + .5f), y = (int)math.round(p.y + .5f), z = (int)math.round(p.z + .5f), c = (x * 33 + y) * 33 + z;
            if (x < 0 || x > 32 || y < 0 || y > 32 || z < 0 || z > 32)
            {
                return -1;
            }
            if (!s.Have[c])
            {
                s.Have[c] = true;
                s.Moved[c] = math.round(Corner(s, x, y, z, out s.Normal[c], out s.Exact[c]) * 256) / 256;
                for (int k = 0; k < 4; k++) { s.Surface[c * 4 + k] = -1; s.Share[c * 4 + k] = 0; }
                float2 world = (job.Result->Position + new int3(x, y, z)).xz;
                float lush = Mathf.PerlinNoise(world.x * .021f + 300, world.y * .021f + 300) * .65f + Mathf.PerlinNoise(world.x * .09f + 500, world.y * .09f + 500) * .35f;
                s.Spot[c] = (byte)math.clamp((lush - .25f) * 6 - .5f + math.frac(math.sin(math.dot(world, new float2(12.9898f, 78.233f))) * 43758.547f), 0, 3);   // dithered, or the four steps would show
                bool snowy = false;
                for (int k = 0; k < 16 && !snowy; k++)
                {
                    int cell = Lies(s, x, y, z, Far(k & 3), Far(k >> 2));
                    snowy = cell >= 0 && s.Type[cell] == snow;
                }
                int from = snowy ? 0 : 2;                                                    // the snow line of a mountain is a wide one
                for (int i = from; i < 2 * Reach - from; i++)
                {
                    for (int j = from; j < 2 * Reach - from; j++)
                    {
                        int cell = Lies(s, x, y, z, i, j);
                        if (cell < 0 || s.Type[cell] >= job.FaceCount) continue;
                        int material = (int)job.Faces[Rock(s.Type[cell], job) ? stone : s.Type[cell]].Data[2];
                        for (int k = 0; k < 4; k++)
                        {
                            if (s.Surface[c * 4 + k] < 0) s.Surface[c * 4 + k] = material;
                            if (s.Surface[c * 4 + k] == material) { s.Share[c * 4 + k] += snowy ? Wide[i] * Wide[j] : Weight[i] * Weight[j]; break; }
                        }
                    }
                }
            }
            return c;
        }

        private static int Far(int k)
        {
            return k == 0 ? 0 : k == 1 ? 2 : k == 2 ? 5 : 7;
        }

        /// <summary>The bare block on top of one column around a corner, or -1. Bare dirt counts only where it lies level with the corner.</summary>
        private static int Lies(Scratch s, int x, int y, int z, int i, int j)
        {
            int top = Top(s, x - Reach + i, y, z - Reach + j), cell = Cell(x - Reach + i, y - 1 + (top == NoTop ? 0 : top), z - Reach + j);
            return s.Kind[cell] == Natural && s.Kind[cell + S] < Natural ? cell : -1;
        }

        /// <summary>Part of the strongest of four surfaces.</summary>
        private static float Pure(float* part)
        {
            float all = part[0] + part[1] + part[2] + part[3];
            return all > 0 ? math.max(math.max(part[0], part[1]), math.max(part[2], part[3])) / all : 1;
        }

        /// <summary>
        /// The kinds of ground that show in an upright wall around one of its corners, so that layers of earth and rock run
        /// into each other instead of ending in stairs. The air above the edge counts as the block below: grass covers the edge.
        /// </summary>
        private static void Layers(Scratch s, Job job, int cell, int side, int slot, int* kind, float* part)
        {
            for (int k = 0; k < 4; k++) { kind[k] = -1; part[k] = 0; }
            int x = cell / (S * S) - Pad, y = slot / 33 % 33, z = cell % S - Pad, along = side < 2 ? 1 : S * S, front = side == 0 ? S * S : side == 1 ? -S * S : side == 4 ? 1 : -1;
            int from = side < 2 ? Cell(x, 0, slot % 33) : Cell(slot / (33 * 33), 0, z);
            for (int up = -2; up < 2; up++)
            {
                for (int k = -2; k < 2; k++)
                {
                    int c = from + (y + up) * S + k * along;
                    for (int down = 0; down < 2 && s.Kind[c] < Natural; down++) c -= S;
                    if (s.Kind[c] != Natural || s.Kind[c + front] >= Natural || s.Type[c] >= job.FaceCount) continue;
                    int material = (int)job.Faces[Rock(s.Type[c], job) ? stone : s.Type[c]].Data[2];
                    for (int i = 0; i < 4; i++)
                    {
                        if (kind[i] < 0) kind[i] = material;
                        if (kind[i] == material) { part[i] += Weight[up + Reach] * Weight[k + Reach]; break; }
                    }
                }
            }
        }

        /// <summary>No wall within two blocks: bare flat ground, not the floor of a small hole.</summary>
        private static bool Open(Scratch s, int cell)
        {
            for (int i = -2; i <= 2; i++)
            {
                for (int j = -2; j <= 2; j++)
                {
                    if (s.Kind[cell + i * S * S + S + j] >= Natural) return false;
                }
            }
            return true;
        }

        private static bool Rock(int type, Job job)
        {
            return PhotoSurfaces.Works && ore[type] && stone < job.FaceCount;
        }

        private static float Share(int* kind, float* part, int material)
        {
            for (int k = 0; k < 4; k++) if (kind[k] == material) return part[k];
            return 0;
        }

        /// <summary>Loose sand covers a steep face; shaded earth in it looked like soot.</summary>
        private static float Weighed(Scratch s, int c, int k)
        {
            return s.Share[c * 4 + k] * (PhotoSurfaces.Works && s.Surface[c * 4 + k] == sandFace ? math.lerp(2, 1, math.smoothstep(.75f, .95f, math.abs(s.Normal[c].y))) : 1);
        }

        /// <summary>Position on whole 1/256 of a block; the bits below carry the second surface, its share, the normal and the spot of the meadow for our shader.</summary>
        private static float3 Pack(float3 p, int other, float share, float3 n, int spot)
        {
            n /= math.csum(math.abs(n));
            if (n.y < 0) n.xz = (1 - math.abs(n.zx)) * math.select(1f, -1f, n.xz < 0);
            int a = (int)math.round((n.x + 1) * 63.5f) << 1 | spot >> 1, b = (int)math.round((n.z + 1) * 63.5f) << 1 | spot & 1, w = (int)math.round(share * 15);
            double3 q = math.round((double3)p * 256);
            return new float3((float)((q.x * 2048 + other) / 524288.0), (float)((q.y * 1024 + (1 | w << 1 | (b & 31) << 5)) / 262144.0), (float)((q.z * 2048 + (a << 3 | b >> 5)) / 524288.0));
        }

        /// <summary>Block type that covers the column of a side face: the block itself when it is the top one, the grass or snow above it when it is dirt; -1 keeps the face.</summary>
        private static int Cover(Scratch s, int cell)
        {
            int c = cell;
            for (int up = 0; up < 4 && dirt[s.Type[c]] && s.Kind[c + S] == Natural; up++)
            {
                c += S;
            }
            return s.Kind[c + S] < Natural ? s.Type[c] : -1;
        }

        private static readonly Scratch Around = new Scratch();
        private static int3 aroundAt;
        private static int aroundFrame = -1;

        /// <summary>How much of a slope is rock, by the upright part of its normal.</summary>
        public static float Rocky(float upright)
        {
            return math.smoothstep(RockFrom, RockFull, upright);
        }

        /// <summary>For things that stand on the ground: how far one corner of a block has moved, up 1 for its top and 0 for its bottom. Main thread only.</summary>
        public static Vector3 Corner(World world, int x, int y, int z, int right, int up, int ahead, out Vector3 light)
        {
            light = Vector3.up;
            if (Broken || kinds == null)
            {
                return Vector3.zero;
            }
            int3 at;
            try
            {
                at = Look(world, x, y, z);
            }
            catch (Exception exception)
            {
                Stop(exception);                                                             // the grass goes on without the slopes
                return Vector3.zero;
            }
            float3 normal;
            bool exact;
            Vector3 moved = Corner(Around, x - at.x + right, y - at.y + up, z - at.z + ahead, out normal, out exact);
            light = normal;
            return moved;
        }

        /// <summary>How much of the ground around one corner of the top of a block is grass. Main thread only.</summary>
        public static float Grassy(World world, int x, int y, int z, int right, int ahead)
        {
            if (Broken || kinds == null)
            {
                return 1;
            }
            int3 at = Look(world, x, y, z);
            float all = 0, green = 0;
            for (int i = 2; i < 6; i++)
            {
                for (int j = 2; j < 6; j++)
                {
                    int cx = x - at.x + right - Reach + i, cz = z - at.z + ahead - Reach + j, top = Top(Around, cx, y - at.y + 1, cz);
                    if (top == NoTop) continue;
                    int cell = Cell(cx, y - at.y + top, cz);
                    if (Around.Kind[cell] != Natural && Around.Kind[cell] != Water) continue;
                    all += Weight[i] * Weight[j];
                    if (grass[Around.Type[cell]]) green += Weight[i] * Weight[j];
                }
            }
            return all > 0 ? green / all : 1;
        }

        private static int3 Look(World world, int x, int y, int z)
        {
            int3 at = new int3(x, y, z) & -32;
            if (aroundFrame != Time.frameCount || math.any(aroundAt != at))
            {
                Read(Around, world.GetNativeReadData(), at, WorldRenderer.GetSliceHeight(SeatIndex.Primary));
                aroundAt = at;
                aroundFrame = Time.frameCount;
            }
            return at;
        }

        private static int Cell(int x, int y, int z)
        {
            return ((x + Pad) * S + y + Pad) * S + z + Pad;
        }

        private static void Read(Scratch s, World.WorldNativeReadCopy world, int3 at, int slice)
        {
            ushort[] types = s.Type;
            byte[] kind = s.Kind, k = kinds;
            s.Sunk.Clear();
            for (int i = 0; i < kind.Length; i++) kind[i] = Unknown;
            for (int i = 0; i < s.Top.Length; i++) s.Top[i] = Unread;
            for (int x = -16; x < 48; x += 16)
            {
                for (int y = -16; y < 48; y += 16)
                {
                    for (int z = -16; z < 48; z += 16)
                    {
                        if (at.y + y < 0)
                        {
                            Fill(types, kind, x, y, z, 0, 4096, 0, Natural);                 // the game closes the world with stone
                            continue;
                        }
                        bool ok;
                        ref Chunk chunk = ref world.GetChunkBypassThreadPhase(at + new int3(x, y, z), out ok);
                        if (!ok || (int)chunk.ChunkType < 2)
                        {
                            continue;
                        }
                        if (chunk.IsUniformData)
                        {
                            ushort t = chunk.GetUniformDataType();
                            Fill(types, kind, x, y, z, 0, 4096, t, k[t]);
                            continue;
                        }
                        int from = 0;
                        for (int i = 0; i < chunk._rleChunk.Count; i++)
                        {
                            ref Chunk.RLEEntry run = ref chunk._rleChunk.GetRef(i);
                            Fill(types, kind, x, y, z, from, from + run.Amount, run.Type, k[run.Type]);
                            from += run.Amount;
                        }
                    }
                }
            }
            if (slice < at.y + S - Pad)                                                      // the player looks at a cut through the world
            {
                for (int x = 0; x < S; x++) for (int y = Math.Max(0, slice - at.y + Pad); y < S; y++) for (int z = 0; z < S; z++) kind[(x * S + y) * S + z] = Air;
            }
            Trees.Soften(types, kind, Air, Built, Unknown, at);
        }

        private static void Fill(ushort[] types, byte[] kind, int cx, int cy, int cz, int from, int to, ushort type, byte value)
        {
            while (from < to)
            {
                int x = cx + (from >> 8) + Pad, y = cy + (from >> 4 & 15) + Pad, z0 = from & 15, z1 = Math.Min(16, z0 + to - from);
                from += z1 - z0;
                if (x < 0 || x >= S || y < 0 || y >= S)
                {
                    continue;
                }
                int row = (x * S + y) * S + Pad + cz, end = Math.Min(z1, S - Pad - cz);
                for (int z = Math.Max(z0, -Pad - cz); z < end; z++)
                {
                    types[row + z] = type;
                    kind[row + z] = value;
                }
            }
        }

        /// <summary>Height of the surface of a column next to the corner height, relative to it, or NoTop inside a wall and where somebody has dug.</summary>
        private static int Top(Scratch s, int x, int y, int z)
        {
            int slot = ((x + Edge) * W + z + Edge) * Rows + y + 2;
            int found = s.Top[slot];
            if (found != Unread)
            {
                return found;
            }
            byte[] kind = s.Kind;
            int c = Cell(x, y - 1, z);
            byte k = kind[c];
            if (k == Unknown || k == Built && kind[c + S] == Built)
            {
                found = NoTop;
            }
            else if (k >= Natural)
            {
                for (found = 0; found < Climb && (kind[c + S * (found + 1)] == Natural || kind[c + S * (found + 1)] == Water); found++) { }
            }
            else
            {
                for (found = -1; found > -Climb && kind[c + S * found] < Natural; found--) { }
                if (kind[c + S * found] < Natural) found = NoTop;                            // deeper than any slope
            }
            int above = c + S * ((found == NoTop ? 0 : found) + 1);
            while (kind[above - S] < Natural && above / S % S > 1) above -= S;               // a deep shaft may be a dug one too
            if (found != NoTop && kind[above - S] == Natural && kind[above] < Natural && (kind[above] == Air && (dirt[s.Type[above - S]] || Dug(s, above) || kind[above + S] == Air && Dug(s, above + S)) || Roofed(kind, above)))
            {
                found = NoTop;                                                               // the ground around a cut goes on as if nobody had dug
            }
            s.Top[slot] = (sbyte)found;
            return found;
        }

        /// <summary>
        /// Where the corner between eight blocks goes: up or down onto the blurred surface, never to the side. So all corners of a
        /// step end in one point, the step disappears, and the height drawn over any spot follows from the top of its column alone.
        /// </summary>
        private static float3 Corner(Scratch s, int x, int y, int z, out float3 normal, out bool exact)
        {
            normal = new float3(0, 1, 0);
            exact = true;
            bool hangs = false, sky = false, shore = false, stands = false, upright = false, below = false, above = false;
            byte[] kind = s.Kind;
            int solid = 0, thick = Climb;
            float2 uphill = 0;
            for (int i = -1; i <= 0; i++)
            {
                for (int j = -1; j <= 0; j++)
                {
                    int c = Cell(x + i, y - 1, z + j);
                    byte low = kind[c], high = kind[c + S];
                    if (low >= Built || high >= Water || high == Natural && low < Natural && low != Air)
                    {
                        return 0;                                                            // built block touches it, it is under water or hangs from a ceiling
                    }
                    if (high == Natural && low == Air)
                    {
                        hangs = true;                                                        // over the mouth of a tunnel
                        continue;
                    }
                    if (low < Natural && Roofed(kind, c) || low == Natural && high < Natural && Roofed(kind, c + S))
                    {
                        return 0;                                                            // tunnels and mines stay as they were dug
                    }
                    sky |= low == Air && high == Air;
                    shore |= low == Water;
                    bool lowPlant = low == Plant && !torch[s.Type[c]], highPlant = high == Plant && !torch[s.Type[c + S]];
                    stands |= highPlant && low == Natural;
                    upright |= high == Tree || low == Tree || highPlant || lowPlant;
                    below |= lowPlant && kind[c - S] == Natural;
                    above |= high == Natural && kind[c + 2 * S] == Plant && !torch[s.Type[c + 2 * S]];
                    solid += (low == Natural ? 1 : 0) + (high == Natural ? 1 : 0);
                    for (int down = 1; down < thick && low == Natural && high < Natural; down++) if (kind[c - S * down] < Natural) thick = down;
                    uphill += new float2(i + .5f, j + .5f) * (high == Natural ? 1 : -1);
                }
            }
            if (solid == 8 || solid == 0 && !hangs || hangs && !sky)
            {
                return 0;
            }
            float height, fx, fz;
            float2 drop;
            bool edge;
            if (!Blur(s, x, hangs ? y + 1 : y, z, out height, out fx, out fz, out normal, out drop, out edge) || edge && shore || hangs && !edge)
            {
                return 0;                                                                    // the floor and the walls of a cut are exact, so everybody sees what is dug
            }
            if (hangs)
            {
                return new float3(0, math.clamp(height + 1 - Turf, 0, .95f) * math.smoothstep(.05f, .2f, math.length(new float2(fx, fz))), 0); // the slope above the mouth begins near its edge; a level bridge keeps its thickness
            }
            exact = false;
            float least = Turf - thick;                                                      // the ceiling of a cellar stays closed and as good as level
            if (edge)
            {
                bool rolls = math.any(drop != 0) && !stands;
                if (rolls) normal = math.normalize(normal + new float3(drop.x, 0, drop.y) * .35f);
                return new float3(0, stands ? 0 : math.clamp(height - (rolls ? Roll : 0), math.max(least, -MaxUp), MaxUp), 0);     // the ground meets the wall in one line and the wall stays upright
            }
            if (stands && above && math.lengthsq(uphill) > .01f)
            {
                uphill = -math.normalize(uphill) * .35f;
                return new float3(uphill.x, .45f, uphill.y);                                 // two rows of crops, one higher: a bank instead of a wall
            }
            if (stands)
            {
                return shore ? 0 : new float3(0, math.clamp(height * .5f, FeetDown, FeetUp), 0);
            }
            if (shore && upright)
            {
                return 0;
            }
            if (below || above)
            {
                int feet = below ? -1 : 1;                                                   // the slope begins at the feet of the object, without a wall beside it
                float3 ignored;
                return new float3(0, feet + (Blur(s, x, y + feet, z, out height, out fx, out fz, out ignored, out drop, out edge) ? math.clamp(height * .5f, FeetDown, FeetUp) : 0), 0);
            }
            if (shore)
            {
                return Shore(s, x, y, z);
            }
            return new float3(0, math.clamp(height - Sunken(s, x, y, z), math.max(least, -MaxUp), MaxUp), 0);
        }

        /// <summary>How far the slope around a corner is lowered or raised so that it runs through the feet of the torches near it. It fades out over two blocks: no mound, no niche.</summary>
        private static float Sunken(Scratch s, int x, int y, int z)
        {
            float all = 0, sum = 0;
            for (int cx = x - Near; cx < x + Near; cx++)
            {
                for (int cy = Math.Max(-1, y - 1); cy <= Math.Min(33, y + 1); cy++)
                {
                    for (int cz = z - Near; cz < z + Near; cz++)
                    {
                        int c = Cell(cx, cy, cz);
                        if (s.Kind[c] != Plant && s.Kind[c] != Hung || !torch[s.Type[c]]) continue;
                        float w = 1 - math.smoothstep(.75f, 2.4f, math.length(new float2(cx + .5f - x, cz + .5f - z)));
                        all += w;
                        sum += w * Sunk(s, c, cx, cy, cz);
                    }
                }
            }
            return sum / math.max(all, 1);
        }

        private static float Sunk(Scratch s, int c, int x, int y, int z)
        {
            float sunk;
            if (s.Sunk.TryGetValue(c, out sunk)) return sunk;
            int2 side = s.Kind[c] == Hung ? wall[s.Type[c]] : 0;
            int holder = s.Kind[c] == Hung ? c + side.x * S * S + side.y : c - S;
            bool ground = s.Kind[holder] == Natural && !Roofed(s.Kind, c) && Top(s, x, y, z) != NoTop;
            for (int k = 0; k < 4 && ground; k++)
            {
                float height, fx, fz;
                float2 drop;
                float3 ignored;
                bool edge;
                ground = Blur(s, x + (k & 1), y, z + (k >> 1), out height, out fx, out fz, out ignored, out drop, out edge);
                sunk += (height + (fx * side.x + fz * side.y) * .25f) * .25f;                // a hung torch is close to its wall
            }
            return s.Sunk[c] = ground ? math.clamp(sunk - (s.Kind[c] == Hung ? .3f : 0), -1, 1) : 0;
        }

        /// <summary>
        /// Height and slope of the ground around a corner, and the wider slope the light uses. Only ground counts that is connected
        /// with the corner without a wall. It is an edge where a wall passes through the corner; drop then points to the lower side.
        /// False where there is no such ground, as halfway up a wall.
        /// </summary>
        private static bool Blur(Scratch s, int x, int y, int z, out float height, out float fx, out float fz, out float3 normal, out float2 drop, out bool edge)
        {
            height = fx = fz = 0;
            normal = new float3(0, 1, 0);
            drop = 0;
            edge = false;
            int* ring = stackalloc int[4];                                                   // the four columns in a circle
            int start = -1, mine = 0, low = 0, high = 0;
            for (int k = 0; k < 4; k++)
            {
                ring[k] = Top(s, x - 1 + (k >> 1), y, z - 1 + Beside(k));
                if (ring[k] != NoTop && (start < 0 || Math.Abs(ring[k]) < Math.Abs(ring[start]))) start = k;
            }
            if (start < 0) return false;
            mine = 1 << start;
            low = high = ring[start];
            for (int k = 0; k < 8; k++)
            {
                int a = k & 3, b = a + 1 & 3;
                if ((mine >> a & 1) == (mine >> b & 1) || ring[a] == NoTop || ring[b] == NoTop || Math.Abs(ring[a] - ring[b]) >= Wall) continue;
                mine |= 1 << a | 1 << b;
                low = math.min(low, math.min(ring[a], ring[b]));
                high = math.max(high, math.max(ring[a], ring[b]));
            }
            edge = mine != 15;
            if (edge)
            {
                if (low > 0 || high < 0) return false;
                for (int k = 0; k < 4; k++)
                {
                    int i = k >> 1, j = Beside(k);
                    if ((mine >> k & 1) == 0 && s.Kind[Cell(x - 1 + i, y - 1, z - 1 + j)] < Natural) drop += new float2(i - .5f, j - .5f);
                }
            }
            int level = math.max(y + math.min(low, 0), -2);                                  // every corner of a step looks from the same block, or it would not end in one point
            int* tops = stackalloc int[4 * Reach * Reach];
            bool cut = edge;
            for (int k = 0; k < 4 * Reach * Reach; k++)
            {
                tops[k] = Top(s, x - Reach + k / (2 * Reach), level, z - Reach + k % (2 * Reach));
                cut |= tops[k] == NoTop || k % (2 * Reach) > 0 && Math.Abs(tops[k] - tops[k - 1]) >= Wall || k >= 2 * Reach && Math.Abs(tops[k] - tops[k - 2 * Reach]) >= Wall;
            }
            if (cut) Reached(tops, mine);
            float sum = 0, sx = 0, sz = 0, sh = 0, sxx = 0, szz = 0, sxh = 0, szh = 0, all = 0, wx = 0, wz = 0, wh = 0, wxx = 0, wzz = 0, wxh = 0, wzh = 0;
            for (int i = 0; i < 2 * Reach; i++)
            {
                for (int j = 0; j < 2 * Reach; j++)
                {
                    int top = tops[i * 2 * Reach + j];
                    if (top == NoTop)
                    {
                        continue;
                    }
                    float ox = i - Reach + .5f, oz = j - Reach + .5f, w = Weight[i] * Weight[j];
                    sum += w; sx += w * ox; sz += w * oz; sh += w * top; sxx += w * ox * ox; szz += w * oz * oz; sxh += w * ox * top; szh += w * oz * top;
                    w = Wide[i] * Wide[j];
                    all += w; wx += w * ox; wz += w * oz; wh += w * top; wxx += w * ox * ox; wzz += w * oz * oz; wxh += w * ox * top; wzh += w * oz * top;
                }
            }
            if (sum < .3f)
            {
                return false;
            }
            height = sh / sum;
            fx = (sxh - height * sx) / math.max(sxx - sx * sx / sum, .1f * sum);
            fz = (szh - height * sz) / math.max(szz - sz * sz / sum, .1f * sum);
            height += level - y - fx * sx / sum - fz * sz / sum;                             // beside a wall the ground is seen from one side only
            normal = math.normalize(new float3((wh * wx / all - wxh) / math.max(wxx - wx * wx / all, .1f * all), 1, (wh * wz / all - wzh) / math.max(wzz - wz * wz / all, .1f * all)));
            return true;
        }

        /// <summary>Second half of the place of a column in the circle around a corner: 0, 1, 1, 0.</summary>
        private static int Beside(int k)
        {
            return k == 1 || k == 2 ? 1 : 0;
        }

        /// <summary>Beside a wall only the ground counts that can be reached from the corner over the steps of a hill: neither the foot of the wall nor the floor of another trench is part of the slope.</summary>
        private static void Reached(int* tops, int mine)
        {
            const int N = 2 * Reach, First = (Reach - 1) * (N + 1);
            bool* seen = stackalloc bool[N * N];
            for (int k = 0; k < N * N; k++) seen[k] = false;
            for (int k = 0; k < 4; k++) seen[First + (k >> 1) * N + Beside(k)] = (mine >> k & 1) != 0;
            for (bool more = true; more;)
            {
                more = false;
                for (int k = 0; k < N * N; k++)
                {
                    if (seen[k] || tops[k] == NoTop) continue;
                    if (k >= N && seen[k - N] && Math.Abs(tops[k] - tops[k - N]) < Wall || k < N * N - N && seen[k + N] && Math.Abs(tops[k] - tops[k + N]) < Wall
                        || k % N > 0 && seen[k - 1] && Math.Abs(tops[k] - tops[k - 1]) < Wall || k % N < N - 1 && seen[k + 1] && Math.Abs(tops[k] - tops[k + 1]) < Wall) seen[k] = more = true;
                }
            }
            for (int k = 0; k < N * N; k++) if (!seen[k]) tops[k] = NoTop;
        }

        /// <summary>
        /// A hole or trench one block wide that somebody dug: rounded off it could hardly be seen. The few slots of the hills are
        /// overgrown and one or two blocks long, so a dug one has a bare floor or is longer.
        /// </summary>
        private static bool Dug(Scratch s, int c)
        {
            return Slot(s, c, 1, S * S) || Slot(s, c, S * S, 1);
        }

        private static bool Slot(Scratch s, int c, int side, int along)
        {
            byte[] kind = s.Kind;
            if (kind[c - side] != Natural || kind[c + side] != Natural)
            {
                return false;
            }
            for (int down = 1; down < 4 && c / S % S >= down; down++)
            {
                int floor = c - S * down;
                if (kind[floor] < Natural) continue;
                if (!grass[s.Type[floor]] && s.Type[floor] != snow) return true;
                break;
            }
            int run = 1;
            for (int way = -along; way <= along; way += 2 * along)
            {
                for (int k = 1; k < 3 && kind[c + way * k] < Natural && kind[c + way * k - side] == Natural && kind[c + way * k + side] == Natural; k++) run++;
            }
            return run > 2;
        }

        private static bool Roofed(byte[] kind, int c)
        {
            for (int up = 1; up < Pad && c / S % S + up < S; up++)
            {
                if (kind[c + S * up] == Natural) return true;
            }
            return false;
        }

        /// <summary>A corner at the edge of the water goes sideways onto a rounded shore line; water and land use the same rule and stay together.</summary>
        private static float3 Shore(Scratch s, int x, int y, int z)
        {
            float sum = 0, wet = 0, gx = 0, gz = 0, sx = 0, sz = 0;
            for (int i = 0; i < 2 * Reach; i++)
            {
                for (int j = 0; j < 2 * Reach; j++)
                {
                    byte k = s.Kind[Cell(x - Reach + i, y - 1, z - Reach + j)];
                    if (k == Unknown) continue;
                    float w = Weight[i] * Weight[j], ox = i - Reach + .5f, oz = j - Reach + .5f, f = k == Water ? 1 : 0;
                    sum += w; wet += w * f; gx += w * f * ox; gz += w * f * oz; sx += w * ox; sz += w * oz;
                }
            }
            if (sum <= 0) return 0;
            wet /= sum;
            float2 slope = new float2(gx - wet * sx, gz - wet * sz) / (sum * Sigma * Sigma);
            float2 move = (.5f - wet) * slope / math.max(math.lengthsq(slope), .01f);
            float far = math.length(move);
            if (far > MaxSide) move *= MaxSide / far;
            return new float3(move.x, 0, move.y);
        }
    }
}
