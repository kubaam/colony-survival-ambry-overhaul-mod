using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using Meshing;
using Pipliz.Collections.Native;
using Client.ControlledMeshes;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;
using V = Pipliz.Vector3Int;

namespace AmbryVisuals
{
    /// <summary>
    /// Real trees, bushes and hedges in place of the cubes of leaves and logs. The faces of those cubes are taken out of the terrain
    /// pieces before the game uploads them, the ground faces they covered are put in, and one or two static meshes per piece show
    /// bark and clumps of leaves in the same blocks. Collision, felling and clicking keep the cubes. Any failure brings the cubes back.
    /// Pictures and bark: trees.gz from treesreal.py; shader: ambrytrees.bundle from shader/mktree.py.
    /// </summary>
    public static unsafe partial class Trees
    {
        private const BindingFlags Hidden = BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;
        private const string Folder = "gamedata/mods/AmbryColonists/client/";
        private const byte Open = 0, Solid = 1, Leaf = 2, Hedge = 3, Log = 4, Giant = 5;

        /// <summary>Block grid of one worker: the piece of 32 and 8 blocks around it, laid out like the one of SmoothGround.</summary>
        private const int Pad = 8, S = 48;

        /// <summary>Pieces nearer than Near get branches and small clumps, which fade out before Far.</summary>
        private const float Near = 60f, Far = 78f;

        /// <summary>Steps of the far trees: 0 all large clusters, 1 half of them beyond 125 m, 2 a quarter beyond 290 m. The shader has grown the others by then.</summary>
        private static int Grade(float distance)
        {
            return distance < 125 ? 0 : distance < 290 ? 1 : 2;
        }

        private const int Variants = 2, BarkLayer = 16;                                        // barks: oak, spruce, beech, birch

        public static bool On = true;
        public static bool Broken;
        public static string Error = "";
        public static long Built;
        public static double StripMs, GatherMs, UploadMs, WorkMs;

        private static readonly System.Diagnostics.Stopwatch Clock = System.Diagnostics.Stopwatch.StartNew();
        private static readonly FieldInfo Workers = typeof(ChunkMesher).GetField("makeBufferData", Hidden);
        private static readonly FieldInfo Native = typeof(ChunkMesherLightmapJob).GetField("nativeData", Hidden);

        private struct Look
        {
            public int Set;
            public float3 Tint;
        }

        /// <summary>Picture set (order of SETS in treesreal.py) and linear colour of every kind of leaves.</summary>
        private static readonly Dictionary<string, Look> Looks = new Dictionary<string, Look>
        {
            { "leaves", new Look { Set = 1, Tint = new float3(.22f, .50f, .12f) } },
            { "leavestemperate", new Look { Set = 0, Tint = new float3(.20f, .47f, .10f) } },
            { "leavesgreendark", new Look { Set = 1, Tint = new float3(.115f, .35f, .085f) } },
            { "leavesgreenlight", new Look { Set = 2, Tint = new float3(.33f, .68f, .15f) } },
            { "leavesfallorange", new Look { Set = 3, Tint = new float3(.92f, .36f, .055f) } },
            { "leavesfallred", new Look { Set = 3, Tint = new float3(.62f, .075f, .05f) } },
            { "leavesfallyellow", new Look { Set = 2, Tint = new float3(.95f, .68f, .09f) } },
            { "cherryblossom", new Look { Set = 4, Tint = new float3(.92f, .92f, .92f) } },
            { "leavestaiga", new Look { Set = 5, Tint = new float3(.42f, .82f, .40f) } },
            { "berrybush", new Look { Set = 7, Tint = new float3(.95f, .95f, .95f) } },
            { "berrybushnpc", new Look { Set = 7, Tint = new float3(.95f, .95f, .95f) } },
            { "ambryhedge", new Look { Set = 6, Tint = new float3(.24f, .47f, .10f) } },
        };

        private struct Vertex
        {
            public float3 Place;
            public uint Offset, Light, Picture, Colour;
        }

        private sealed class Shape
        {
            public readonly List<Vertex> Points = new List<Vertex>(4096);
            public readonly List<int> Faces = new List<int>(8192);
            public Bounds Bounds;

            /// <summary>Places where somebody took leaves out: clusters there are left out too.</summary>
            public HashSet<int3> Cut;
        }

        private struct Clump
        {
            public int3 Cell;
            public ushort Type;
            public byte Sun, Air;
        }

        /// <summary>One column of logs near a piece. Thick trunks (two by two) share the corner in Root.</summary>
        private struct Column_
        {
            public int3 At, Root;
            public int High;
            public bool Thick, Bush;
        }

        /// <summary>One tree or bush: where it stands and how much room its blocks give it. Heights and Reach are metres from Foot.</summary>
        private sealed class Crown
        {
            public float3 Foot;
            public float Low, High, Logs, Radius, Sun, Air;
            public readonly float[] Reach = new float[8];
            public ushort Type;
            public uint Seed;
            public bool Bush, Bare;
            public float Tip = .06f;
            public float2 Lean;
        }

        /// <summary>One giant tree: its foot, the size of its trunk and the places of its leaf blocks (metres from the foot).</summary>
        private sealed class Huge
        {
            public int3 Foot;
            public float2 Off;
            public float Radius, Tall;
            public ushort Leaf;
            public readonly List<float3> Tips = new List<float3>();
            public readonly HashSet<int3> Leaves = new HashSet<int3>();
        }

        private struct Stem
        {
            public float3 Foot;
            public float Tall, Sun, Air;
            public uint Seed;
        }

        /// <summary>One piece on its way through reading (game phase), shaping (worker thread) and upload (main thread).</summary>
        private sealed class Work
        {
            public int3 At;
            public int Version;
            public bool Fine, Any, Partial;
            public int Coarse;
            public readonly ushort[] Type = new ushort[S * S * S];
            public readonly byte[] Role = new byte[S * S * S];
            public readonly short[] Owner = new short[S * S * S];                                // column + 2 of a block of leaves, 0 = not looked up yet
            public readonly List<Clump> Clumps = new List<Clump>();
            public readonly List<Clump> Berries = new List<Clump>();
            public readonly List<Column_> Columns = new List<Column_>();
            public readonly List<Crown> Crowns = new List<Crown>();
            public HashSet<int3> Cut;
            public readonly List<Huge> Giants = new List<Huge>();                              // every giant tree that has a log in the window
            public Shape Base, Detail;
            public Exception Fault;
            public double Ms;
        }

        private sealed class Piece
        {
            public int Version, Shown = -1;
            public bool Busy, Fine, Partial;
            public int Tries, Coarse;
            public float Again;
            public GameObject Body;
            public Mesh Base, Detail;
        }

        private static readonly Dictionary<int3, Piece> pieces = new Dictionary<int3, Piece>();
        private static readonly HashSet<int3> dirty = new HashSet<int3>();

        /// <summary>Leaf blocks removed since the world was entered. The crowns are free shapes, so without this a cut would not show.</summary>
        private static readonly HashSet<int3> cut = new HashSet<int3>();
        private static readonly Stack<Work> spare = new Stack<Work>();
        private static readonly Queue<Work> ready = new Queue<Work>();
        private static int running;
        private static byte[] roles;
        private static bool[] treeFace, berry;
        private static Look[] looks;
        private static object readHook, blockHook;
        private static GameObject root;
        private static Material material;
        private static Texture2DArray colours, normals;
        private static Shader shader;
        private static byte[] raw;
        private static Task unpacking;
        private static bool started, wasShown, rebuild;
        private static float nextScan;
        private static int doneFrame = -1;
        private static World known;
        private static readonly Dictionary<int3, Huge> giants = new Dictionary<int3, Huge>();            // log to its tree, null for a log that is part of no giant
        private static readonly List<Huge> huge = new List<Huge>();                              // the giants among them, changed under the same lock
        private static readonly ThreadLocal<Work> Strips = new ThreadLocal<Work>(() => new Work());

        public static bool Active
        {
            get { return On && !Broken && material != null; }
        }

        public static string State
        {
            get
            {
                int fine = 0; long points = 0, corners = 0;
                foreach (Piece p in pieces.Values)
                {
                    if (p.Detail != null) { fine++; points += p.Detail.vertexCount; corners += p.Detail.GetIndexCount(0); }
                    if (p.Base != null) { points += p.Base.vertexCount; corners += p.Base.GetIndexCount(0); }
                }
                return "trees " + (Broken ? "off " + Error.Split('\n')[0] : Active ? "on" : "waiting") + ": " + pieces.Count + " pieces, " + fine + " fine, " + points + " points, " + corners / 3 + " triangles, " + dirty.Count + " waiting, built " + Built
                    + ", strip " + StripMs.ToString("0") + " read " + GatherMs.ToString("0") + " upload " + UploadMs.ToString("0") + " main ms, shape " + WorkMs.ToString("0") + " worker ms";
            }
        }

        // ------------------------------------------------------------------------------------------------------------ every frame

        /// <summary>Call every frame, before SmoothGround.Update.</summary>
        public static void Update()
        {
            if (Broken)
            {
                Finish();
                return;
            }
            try
            {
                Load();
                Hook();
                World world = GameManager.WorldContext.World;
                if (!ReferenceEquals(world, known))
                {
                    known = world;
                    cut.Clear();
                    Forget();
                    roles = null;
                }
                bool shown = Active;
                if (shown != wasShown)
                {
                    wasShown = shown;
                    Forget();
                    rebuild = world != null;
                }
                if (rebuild && world != null && world.MeshTracker != null)
                {
                    rebuild = false;
                    world.MeshTracker.RemakeAllMeshes();
                }
                if (!shown || world == null)
                {
                    return;
                }
                root.transform.position = FloatingOrigin.RealToFake(Vector3.zero);
                Feed();
                Upload();
                Scan();
                Fall();
            }
            catch (Exception exception)
            {
                Fail(exception);
            }
        }

        private static void Fail(Exception exception)
        {
            Broken = true;
            Error = exception.ToString();
            rebuild = true;
        }

        /// <summary>After a failure: our meshes go, the game builds its cubes again.</summary>
        private static void Finish()
        {
            if (!rebuild)
            {
                return;
            }
            rebuild = false;
            Forget();
            World world = GameManager.WorldContext.World;
            if (world != null && world.MeshTracker != null)
            {
                world.MeshTracker.RemakeAllMeshes();
            }
        }

        private static void Forget()
        {
            foreach (Piece p in pieces.Values)
            {
                Free(p);
            }
            pieces.Clear();
            dirty.Clear();
            lock (giants) { giants.Clear(); huge.Clear(); }
            Stock();
        }

        private static void Free(Piece p)
        {
            if (p.Body != null) UnityEngine.Object.Destroy(p.Body);
            if (p.Base != null) UnityEngine.Object.Destroy(p.Base);
            if (p.Detail != null) UnityEngine.Object.Destroy(p.Detail);
            p.Body = null;
            p.Base = p.Detail = null;
        }

        private static void Load()
        {
            if (!started)
            {
                started = true;
                AssetBundle bundle = AssetBundle.LoadFromMemory(File.ReadAllBytes(Folder + "ambrytrees.bundle"));
                shader = bundle.LoadAllAssets<Shader>()[0];
                bundle.Unload(false);
                if (!shader.isSupported) throw new InvalidOperationException("this graphics card cannot use the tree shader");
                unpacking = Task.Run(() =>
                {
                    using (GZipStream zip = new GZipStream(File.OpenRead(Folder + "trees.gz"), CompressionMode.Decompress))
                    using (MemoryStream all = new MemoryStream(40000000))
                    {
                        zip.CopyTo(all);
                        raw = all.ToArray();
                    }
                });
            }
            if (material != null || !unpacking.IsCompleted)
            {
                return;
            }
            if (unpacking.IsFaulted) throw unpacking.Exception;
            if (raw.Length < 16 || BitConverter.ToUInt32(raw, 0) != 0x31525441) throw new InvalidDataException("trees.gz is not a tree file");
            int layers = BitConverter.ToInt32(raw, 4), wide = BitConverter.ToInt32(raw, 8), small = BitConverter.ToInt32(raw, 12), at = 16;
            colours = new Texture2DArray(wide, wide, layers, TextureFormat.DXT5, true, false);
            normals = new Texture2DArray(small, small, layers, TextureFormat.DXT5, true, true);
            for (int layer = 0; layer < layers; layer++)
            {
                at = Fill(colours, layer, wide, at);
                at = Fill(normals, layer, small, at);
            }
            foreach (Texture2DArray t in new[] { colours, normals })
            {
                t.filterMode = FilterMode.Trilinear;
                t.anisoLevel = 4;
                t.wrapMode = TextureWrapMode.Repeat;
                t.Apply(false, true);
            }
            raw = null;
            root = new GameObject("AmbryTrees");
            UnityEngine.Object.DontDestroyOnLoad(root);
            material = new Material(shader);
            material.SetTexture("_MainTex", colours);
            material.SetTexture("_BumpMap", normals);
        }

        private static int Fill(Texture2DArray into, int layer, int size, int at)
        {
            for (int level = 0; size > 0; level++, size /= 2)
            {
                int bytes = Math.Max(1, (size + 3) / 4) * Math.Max(1, (size + 3) / 4) * 16;
                Unity.Collections.NativeArray<byte> part = new Unity.Collections.NativeArray<byte>(bytes, Unity.Collections.Allocator.Temp);
                Unity.Collections.NativeArray<byte>.Copy(raw, at, part, 0, bytes);
                into.SetPixelData(part, level, layer, 0);
                part.Dispose();
                at += bytes;
            }
            return at;
        }

        private static void Hook()
        {
            if (!ReferenceEquals(readHook, ThreadPhase.StaticCallbacks.OnEndReadOnly) && ThreadPhase.StaticCallbacks.OnEndReadOnly != null)
            {
                ThreadPhase.StaticCallbacks.OnEndReadOnly.AddCallback(Phase, Describe("ambry.a.trees" + Environment.TickCount, 999999f));
                ThreadPhase.StaticCallbacks.OnEndReadOnly.Sort();                            // the faces of trees go before the ground is smoothed
                readHook = ThreadPhase.StaticCallbacks.OnEndReadOnly;
            }
            if (!ReferenceEquals(blockHook, World.Callbacks.OnBlockChange) && World.Callbacks.OnBlockChange != null)
            {
                World.Callbacks.OnBlockChange.AddCallback((Action<World.Callbacks.BlockChangeData>)Changed, Describe("ambry.trees.blocks", 1000000f));
                blockHook = World.Callbacks.OnBlockChange;
            }
        }

        private static ModLoader.ModCallbackDescription Describe(string name, float index)
        {
            ModLoader.ModCallbackDescription d = new ModLoader.ModCallbackDescription(name);
            d.Parents = new ModLoader.ModCallbackRelationship[0];
            d.Children = new ModLoader.ModCallbackRelationship[0];
            d.CallbackSortIndex = index;
            return d;
        }

        /// <summary>Sun, wind and eye for the shader.</summary>
        private static void Feed()
        {
            TOD_Sky sky = TOD_Sky.Instance;
            Camera eye = PlayerCamera.GetCamera(SeatIndex.Primary);
            if (sky == null || eye == null || sky.Components == null || sky.Components.LightTransform == null)
            {
                return;
            }
            Color sun = sky.LightColor.linear * sky.LightIntensity;
            Shader.SetGlobalVector("_AmbrySunDir", -sky.Components.LightTransform.forward);
            Shader.SetGlobalVector("_AmbrySunCol", sun);
            float t = Time.time, gust = .5f + .5f * Mathf.PerlinNoise(t * .11f, 3f);
            Shader.SetGlobalVector("_AmbryWind", new Vector4(.055f * gust, .035f * gust, .06f + .10f * gust, t));
            Vector3 at = eye.transform.position;
            int slice = WorldRenderer.GetSliceHeight(SeatIndex.Primary);
            Shader.SetGlobalVector("_AmbryEye", new Vector4(at.x, at.y, at.z, slice > 100000 ? 1e6f : slice - .5f - FloatingOrigin.OriginFloats.y));
        }

        // ------------------------------------------------------------------------------------------------------------ blocks

        private static void ReadRoles()
        {
            int count = ItemTypesClient.NativeSolidMeshingMaskByType.Length;
            byte[] r = new byte[count];
            Look[] l = new Look[count];
            bool[] faces = new bool[65536], bushes = new bool[count];
            for (int i = 1; i < count; i++)
            {
                ItemTypes.ItemType type;
                string n = ItemTypes.TryGetType((ushort)i, out type) ? type.Name : "";
                bushes[i] = n.StartsWith("berrybush", StringComparison.Ordinal);
                if (bushes[i]) l[i] = Looks["berrybush"];
                if (i == BlockTypes.BuiltinBlocks.Indices.water || ItemTypesClient.NativeSolidMeshingMaskByType[i] != 1) continue;
                Look look;
                r[i] = Looks.TryGetValue(n, out look) ? n == "ambryhedge" ? Hedge : Leaf : n == "logtemperate" || n == "logtaiga" ? Log : Solid;
                l[i] = look;
                if (r[i] > Solid && type != null && !bits.ContainsKey(type))
                {
                    bits[type] = type.OnHitParticleEffectCount;
                    type.OnHitParticleEffectCount = 0;
                }
                if (r[i] > Solid && i < Rendering.BlockTypeLUTMapping.Count)
                {
                    for (int k = 0; k < 6; k++) faces[Rendering.BlockTypeLUTMapping.GetRef(i).Data[k]] = true;
                }
            }
            treeFace = faces;
            berry = bushes;
            looks = l;
            taiga = (ushort)(ItemTypes.IndexLookup.TryGetIndex("logtaiga", out ushort found) ? found : 0);
            roles = r;
        }

        private static ushort taiga;

        /// <summary>The game throws flat bits as big as a plate when a block of leaves or logs goes; none of ours. Their number is given back by Stock.</summary>
        private static readonly Dictionary<ItemTypes.ItemType, byte> bits = new Dictionary<ItemTypes.ItemType, byte>();

        private static void Changed(World.Callbacks.BlockChangeData data)
        {
            byte[] r = roles;
            if (!Active || r == null || r[data.TypeOld] <= Solid && r[data.TypeNew] <= Solid && !berry[data.TypeOld] && !berry[data.TypeNew])
            {
                return;
            }
            if (berry[data.TypeNew])
            {
                int3 own = new int3(data.Position.x, data.Position.y, data.Position.z) & -32;
                if (!pieces.ContainsKey(own)) pieces[own] = new Piece();
            }
            int3 place = new int3(data.Position.x, data.Position.y, data.Position.z);
            if (r[data.TypeNew] == Leaf) cut.Remove(place);
            else if (r[data.TypeOld] == Leaf && cut.Count < 50000) cut.Add(place);
            lock (giants)
            {
                bool stale = r[data.TypeOld] == Log || r[data.TypeNew] == Log;
                foreach (Huge g in huge)
                {
                    if (math.distance(((float3)place).xz, ((float3)g.Foot).xz) > 40) continue;
                    stale = true;
                    Piece own;
                    if (!pieces.TryGetValue(g.Foot & -32, out own)) continue;
                    own.Version++;
                    dirty.Add(g.Foot & -32);
                }
                if (stale) { giants.Clear(); huge.Clear(); }
            }
            for (int x = data.Position.x - 11 & -32; x <= data.Position.x + 11; x += 32)          // a tree is one shape: its foot may lie in the piece below
            {
                for (int y = Math.Max(0, data.Position.y - 30) & -32; y <= data.Position.y + 24; y += 32)
                {
                    for (int z = data.Position.z - 11 & -32; z <= data.Position.z + 11; z += 32)
                    {
                        Piece p;
                        if (pieces.TryGetValue(new int3(x, y, z), out p)) { p.Version++; dirty.Add(new int3(x, y, z)); }
                    }
                }
            }
        }

        private static ushort TypeAt(ref World.WorldNativeReadCopy world, int3 at)
        {
            if (at.y < 0) return 0;
            bool ok;
            ref Chunk chunk = ref world.GetChunkBypassThreadPhase(at & -16, out ok);
            if (!ok || (int)chunk.ChunkType < 2) return 0;
            if (chunk.IsUniformData) return chunk.GetUniformDataType();
            int3 l = at & 15;
            int k = l.x << 8 | l.y << 4 | l.z;
            for (int i = 0; i < chunk._rleChunk.Count; i++)
            {
                ref Chunk.RLEEntry run = ref chunk._rleChunk.GetRef(i);
                k -= run.Amount;
                if (k < 0) return run.Type;
            }
            return 0;
        }

        /// <summary>The blocks a worker has copied already, and the world behind them.</summary>
        private struct Window
        {
            public ushort[] Types;
            public int3 At;
            public World.WorldNativeReadCopy World;
        }

        private static byte RoleAt(ref Window world, int3 at)
        {
            int x = at.x - world.At.x + Pad, y = at.y - world.At.y + Pad, z = at.z - world.At.z + Pad;
            ushort t = (uint)x < S && (uint)y < S && (uint)z < S ? world.Types[(x * S + y) * S + z] : TypeAt(ref world.World, at);
            return t < roles.Length ? roles[t] : Open;
        }

        private static int Cell(int x, int y, int z)
        {
            return ((x + Pad) * S + y + Pad) * S + z + Pad;
        }

        /// <summary>Copies the blocks around a piece; true when the piece itself holds leaves or logs.</summary>
        private static bool Read(Work w, ref World.WorldNativeReadCopy world, int3 at)
        {
            Array.Clear(w.Type, 0, w.Type.Length);
            for (int x = -16; x < 48; x += 16)
            {
                for (int y = -16; y < 48; y += 16)
                {
                    for (int z = -16; z < 48; z += 16)
                    {
                        if (at.y + y < 0) continue;
                        bool ok;
                        ref Chunk chunk = ref world.GetChunkBypassThreadPhase(at + new int3(x, y, z), out ok);
                        if (!ok || (int)chunk.ChunkType < 2) continue;
                        if (chunk.IsUniformData)
                        {
                            ushort t = chunk.GetUniformDataType();
                            if (t != 0) Fill(w.Type, x, y, z, 0, 4096, t);
                            continue;
                        }
                        int from = 0;
                        for (int i = 0; i < chunk._rleChunk.Count; i++)
                        {
                            ref Chunk.RLEEntry run = ref chunk._rleChunk.GetRef(i);
                            if (run.Type != 0) Fill(w.Type, x, y, z, from, from + run.Amount, run.Type);
                            from += run.Amount;
                        }
                    }
                }
            }
            byte[] r = roles;
            bool any = false;
            for (int i = 0; i < w.Type.Length; i++)
            {
                byte role = w.Type[i] < r.Length ? r[w.Type[i]] : Open;
                w.Role[i] = role;
                any |= role > Solid;
            }
            if (!any) return HasBerry(ref world, at);
            any = HasBerry(ref world, at);
            Window window = new Window { Types = w.Type, At = at, World = world };
            for (int x = -Pad; x < S - Pad; x++)
            {
                for (int y = -Pad; y < S - Pad; y++)
                {
                    int c = Cell(x, y, -Pad);
                    for (int z = -Pad; z < S - Pad; z++, c++)
                    {
                        if (w.Role[c] == Log) w.Role[c] = Kind(ref window, at + new int3(x, y, z));
                        any |= w.Role[c] > Solid && (x & ~31) == 0 && (y & ~31) == 0 && (z & ~31) == 0;
                    }
                }
            }
            return any;
        }

        private static bool HasBerry(ref World.WorldNativeReadCopy world, int3 at)
        {
            for (int k = 0; k < 8; k++)
            {
                bool ok;
                ref Chunk chunk = ref world.GetChunkBypassThreadPhase(at + new int3(k & 1, k >> 1 & 1, k >> 2) * 16, out ok);
                if (!ok || (int)chunk.ChunkType < 2 || chunk.IsUniformData) continue;
                for (int i = 0; i < chunk._rleChunk.Count; i++)
                {
                    ushort t = chunk._rleChunk.GetRef(i).Type;
                    if (t < berry.Length && berry[t]) return true;
                }
            }
            return false;
        }

        private static void Fill(ushort[] types, int cx, int cy, int cz, int from, int to, ushort type)
        {
            while (from < to)
            {
                int x = cx + (from >> 8) + Pad, y = cy + (from >> 4 & 15) + Pad, z0 = from & 15, z1 = Math.Min(16, z0 + to - from);
                from += z1 - z0;
                if (x < 0 || x >= S || y < 0 || y >= S) continue;
                int row = (x * S + y) * S + Pad + cz, end = Math.Min(z1, S - Pad - cz);
                for (int z = Math.Max(z0, -Pad - cz); z < end; z++) types[row + z] = type;
            }
        }

        private static readonly int3[] Sides = { new int3(1, 0, 0), new int3(-1, 0, 0), new int3(0, 1, 0), new int3(0, -1, 0), new int3(0, 0, 1), new int3(0, 0, -1) };

        /// <summary>
        /// Trunk of a tree, bough of a giant tree or part of a building. A trunk is a column with leaves at its upper end; it may touch
        /// other trunks, but a log between two others in a row is a wall. Decided from the blocks alone, so all pieces agree.
        /// </summary>
        private static byte Kind(ref Window world, int3 at)
        {
            int low, high;
            if (Column(ref world, at, out low, out high) && (RoleAt(ref world, new int3(at.x, low - 1, at.z)) == Solid || !IsGiant(ref world, at))) return Log;
            return IsGiant(ref world, at) ? Giant : Solid;
        }

        private static bool Column(ref Window world, int3 at, out int low, out int high)
        {
            low = high = at.y;
            while (at.y - low < 24 && RoleAt(ref world, new int3(at.x, low - 1, at.z)) == Log) low--;
            while (high - at.y < 24 && RoleAt(ref world, new int3(at.x, high + 1, at.z)) == Log) high++;
            if (high - low > 22) return false;
            for (int y = low; y <= high; y++)
            {
                int3 c = new int3(at.x, y, at.z);
                bool r = RoleAt(ref world, c + Sides[0]) == Log, l = RoleAt(ref world, c + Sides[1]) == Log, f = RoleAt(ref world, c + Sides[4]) == Log, b = RoleAt(ref world, c + Sides[5]) == Log;
                int n = (r ? 1 : 0) + (l ? 1 : 0) + (f ? 1 : 0) + (b ? 1 : 0);
                if (n > 2 || r && l || f && b) return false;
            }
            int leaves = 0;
            for (int y = high - 1; y <= high + 1; y++)
            {
                for (int x = -1; x <= 1; x++)
                {
                    for (int z = -1; z <= 1; z++)
                    {
                        if (RoleAt(ref world, new int3(at.x + x, y, at.z + z)) == Leaf) leaves++;
                    }
                }
            }
            return leaves > 2;
        }

        private static bool IsGiant(ref Window world, int3 at)
        {
            return GiantOf(ref world, at) != null;
        }

        private static Huge GiantOf(ref Window world, int3 at)
        {
            Huge answer;
            lock (giants)
            {
                if (giants.TryGetValue(at, out answer)) return answer;
            }
            const int Most = 6000;
            HashSet<int3> seen = new HashSet<int3> { at };
            List<int3> list = new List<int3> { at };
            int low = at.y, high = at.y;
            for (int i = 0; i < list.Count && list.Count < Most; i++)
            {
                low = Math.Min(low, list[i].y);
                high = Math.Max(high, list[i].y);
                for (int x = -1; x <= 1; x++)
                {
                    for (int y = -1; y <= 1; y++)
                    {
                        for (int z = -1; z <= 1; z++)
                        {
                            int3 n = list[i] + new int3(x, y, z);
                            if (!seen.Contains(n) && RoleAt(ref world, n) == Log) { seen.Add(n); list.Add(n); }
                        }
                    }
                }
            }
            answer = high - low > 24 && list.Count > 200 ? Survey(ref world, list, low) : null;
            lock (giants)
            {
                foreach (int3 c in list) giants[c] = answer;
                if (answer != null) huge.Add(answer);
            }
            return answer;
        }

        /// <summary>Measures a giant tree. The result depends on its blocks alone, whichever piece asks first.</summary>
        private static Huge Survey(ref Window world, List<int3> logs, int low)
        {
            float2 middle = 0;
            int count = 0;
            foreach (int3 c in logs) if (c.y < low + 4) { middle += c.xz; count++; }
            middle /= count;
            Huge g = new Huge { Foot = new int3((int)math.round(middle.x), low, (int)math.round(middle.y)), Radius = math.sqrt(count / 4f / 3.1416f) };
            g.Off = middle - g.Foot.xz;
            foreach (int3 c in logs) if (math.distance(c.xz, middle) < g.Radius + 1) g.Tall = Math.Max(g.Tall, c.y - low + 1);
            List<int3> ring = new List<int3>(logs), next = new List<int3>();
            for (int step = 0; step < 6 && g.Leaves.Count < 20000; step++, ring = next, next = new List<int3>())
            {
                foreach (int3 c in ring) foreach (int3 s in Sides) if (!g.Leaves.Contains(c + s) && RoleAt(ref world, c + s) == Leaf) { g.Leaves.Add(c + s); next.Add(c + s); }
            }
            Dictionary<int3, float4> masses = new Dictionary<int3, float4>();
            foreach (int3 c in g.Leaves)
            {
                float4 sum;
                int3 cell = (int3)math.floor((c - (float3)g.Foot) / 4f);
                masses.TryGetValue(cell, out sum);
                masses[cell] = sum + new float4(c - (float3)g.Foot, 1);
            }
            foreach (float4 m in masses.Values) if (m.w > 9) g.Tips.Add(m.xyz / m.w - new float3(g.Off.x, 0, g.Off.y));
            g.Tips.Sort((a, b) => a.y != b.y ? a.y.CompareTo(b.y) : a.x != b.x ? a.x.CompareTo(b.x) : a.z.CompareTo(b.z));
            foreach (int3 c in g.Leaves) { g.Leaf = TypeOf(ref world, c); break; }
            if (g.Leaf == 0) g.Leaf = (ushort)(ItemTypes.IndexLookup.TryGetIndex("leavestemperate", out ushort found) ? found : 0);
            return g;
        }

        /// <summary>For the smooth ground: the soil runs on under trees and bushes, and wears the grass beside them.</summary>
        public static void Soften(ushort[] types, byte[] kinds, byte air, byte built, byte unknown, int3 at)
        {
            byte[] r = roles;
            if (!Active || r == null) return;
            Window world = new Window { Types = types, At = at, World = GameManager.WorldContext.World.GetNativeReadData() };
            for (int i = 0; i < types.Length; i++)
            {
                byte role = types[i] < r.Length ? r[types[i]] : Open;
                if (role <= Solid || kinds[i] == air || kinds[i] == unknown) continue;
                int x = i / (S * S), y = i / S % S, z = i % S;
                if (role == Log && Kind(ref world, at + new int3(x, y, z) - Pad) == Solid)
                {
                    kinds[i] = built;                                                        // a log wall is a building
                    continue;
                }
                kinds[i] = air;
                if (y > 0) types[i - S] = Cover(types, r, x, y - 1, z, types[i - S]);
            }
        }

        private static ushort dirtType;

        /// <summary>The dirt under a trunk takes the surface of the ground beside it.</summary>
        private static ushort Cover(ushort[] types, byte[] r, int x, int y, int z, ushort own)
        {
            if (own != dirtType || dirtType == 0) return own;
            for (int d = 1; d < 4; d++)
            {
                for (int i = -d; i <= d; i++)
                {
                    for (int j = -d; j <= d; j++)
                    {
                        if (x + i < 0 || x + i >= S || z + j < 0 || z + j >= S) continue;
                        for (int k = 1; k >= -1; k--)
                        {
                            if (y + k < 0 || y + k + 1 >= S) continue;
                            int c = ((x + i) * S + y + k) * S + z + j;
                            ushort t = types[c], up = types[c + S];
                            if (t != own && t < r.Length && r[t] == Solid && (up >= r.Length || r[up] == Open)) return t;
                        }
                    }
                }
            }
            return own;
        }

        // ------------------------------------------------------------------------------------------------------------ the game's phase in which blocks can be read

        private struct Job
        {
            public ChunkMesher.MeshResult* Result;
            public Rendering.UShort6* Faces;
            public int FaceCount;
        }

        private static void Phase()
        {
            if (!Active || ChunkManager.Mesher == null || GameManager.WorldContext.World == null || doneFrame == Time.frameCount)
            {
                return;
            }
            doneFrame = Time.frameCount;
            try
            {
                if (roles == null)
                {
                    ReadRoles();
                    dirtType = (ushort)(ItemTypes.IndexLookup.TryGetIndex("dirt", out ushort found) ? found : 0);
                }
                ChunkManager.Mesher.EndJob();
                double start = Clock.Elapsed.TotalMilliseconds;
                List<Job> jobs = new List<Job>();
                foreach (List<ChunkMesherLightmapJob> seat in (List<ChunkMesherLightmapJob>[])Workers.GetValue(ChunkManager.Mesher))
                {
                    foreach (ChunkMesherLightmapJob worker in seat)
                    {
                        ref ChunkMesherLightmapJob.NativeData data = ref ((UnsafeReference<ChunkMesherLightmapJob.NativeData, UnsafePersistentAllocator>)Native.GetValue(worker)).GetRef();
                        for (int i = 0; i < data.MeshResults.Count; i++)
                        {
                            Job job = new Job();
                            fixed (ChunkMesher.MeshResult* p = &data.MeshResults.GetRef(i)) job.Result = p;                     // native memory, it does not move
                            fixed (Rendering.UShort6* p = &data.BlockMappingLUT.GetRef(0)) job.Faces = p;
                            job.FaceCount = data.BlockMappingLUT.Count;
                            jobs.Add(job);
                        }
                    }
                }
                World.WorldNativeReadCopy world = GameManager.WorldContext.World.GetNativeReadData();
                if (jobs.Count > 0)
                {
                    bool[] trees = new bool[jobs.Count];
                    List<KeyValuePair<int, MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex>> late = new List<KeyValuePair<int, MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex>>();
                    Parallel.For(0, jobs.Count, i => trees[i] = Strip(jobs[i], world, i, late));
                    Append(jobs, late);
                    for (int i = 0; i < jobs.Count; i++)
                    {
                        int3 at = jobs[i].Result->Position;
                        Piece p;
                        if (!pieces.TryGetValue(at, out p))
                        {
                            if (!trees[i]) continue;
                            pieces[at] = p = new Piece();
                        }
                        p.Version++;
                        dirty.Add(at);
                    }
                    StripMs += Clock.Elapsed.TotalMilliseconds - start;
                }
                Gather(world);
            }
            catch (Exception exception)
            {
                Fail(exception);
            }
        }

        private static int Side(MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex* a)
        {
            float3 p0 = a[0].Position, p1 = a[1].Position, p2 = a[2].Position;
            return p0.y == p1.y && p0.y == p2.y ? p0.z > p1.z ? 2 : 3 : p0.x == p2.x ? p0.z > p2.z ? 0 : 1 : p0.x < p2.x ? 4 : 5;
        }

        /// <summary>Corners of a face in the order of the game's mesher.</summary>
        private static readonly int3[][] Quad =
        {
            new[] { new int3(1, 1, 1), new int3(1, -1, 1), new int3(1, -1, -1), new int3(1, 1, -1) },
            new[] { new int3(-1, 1, -1), new int3(-1, -1, -1), new int3(-1, -1, 1), new int3(-1, 1, 1) },
            new[] { new int3(1, 1, 1), new int3(1, 1, -1), new int3(-1, 1, -1), new int3(-1, 1, 1) },
            new[] { new int3(1, -1, -1), new int3(1, -1, 1), new int3(-1, -1, 1), new int3(-1, -1, -1) },
            new[] { new int3(-1, 1, 1), new int3(-1, -1, 1), new int3(1, -1, 1), new int3(1, 1, 1) },
            new[] { new int3(1, 1, -1), new int3(1, -1, -1), new int3(-1, -1, -1), new int3(-1, 1, -1) },
        };

        /// <summary>Takes the faces of trees out of a terrain piece and adds the faces of ground and walls that they hid.</summary>
        private static bool Strip(Job job, World.WorldNativeReadCopy world, int number, List<KeyValuePair<int, MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex>> late)
        {
            if (!job.Result->MeshTerrain.HasValue) return HasBerry(ref world, job.Result->Position);
            MeshBuffersNativeStruct<UnsafeTempJobAllocator> mesh = job.Result->MeshTerrain.Value;
            int count = mesh.Vertices.Count, kept = 0;
            bool seen = false;
            for (int q = 0; q < count && !seen; q += 4) seen = treeFace[mesh.Vertices.GetRef(q).Misc >> 16];
            if (!seen) return HasBerry(ref world, job.Result->Position);
            Work w = Strips.Value;
            int3 at = job.Result->Position;
            if (!Read(w, ref world, at)) return false;
            fixed (MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex* v = &mesh.Vertices.GetRef(0))
            {
                for (int q = 0; q < count; q += 4)
                {
                    MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex* a = v + q;
                    if (treeFace[a->Misc >> 16])
                    {
                        int3 c = (int3)math.round((a[0].Position + a[2].Position) * .5f - (float3)Sides[Side(a)] * .5f);
                        if (w.Role[Cell(c.x, c.y, c.z)] > Solid) continue;
                    }
                    if (kept != q) for (int i = 0; i < 4; i++) v[kept + i] = a[i];
                    kept += 4;
                }
                Pipliz.BoundsPipBurst bounds = mesh.VertexLocalBounds;
                byte[] r = roles;
                for (int x = 0; x < 32; x++)
                {
                    for (int y = 0; y < 32; y++)
                    {
                        int c = Cell(x, y, 0);
                        for (int z = 0; z < 32; z++, c++)
                        {
                            if (w.Role[c] <= Solid) continue;
                            for (int side = 0; side < 6; side++)
                            {
                                int3 d = -Sides[side], n = new int3(x, y, z) + d;                   // the neighbour whose face towards us was hidden
                                int k = Cell(n.x, n.y, n.z);
                                if (w.Role[k] != Solid) continue;
                                ushort type = side == 2 ? Cover(w.Type, r, n.x + Pad, n.y + Pad, n.z + Pad, w.Type[k]) : w.Type[k];
                                if (type >= job.FaceCount) continue;
                                byte sun = 0, air = 0;
                                if (job.Result->Surfaces.IsAllocated)
                                {
                                    if (!job.Result->Surfaces.TryGetBakedLighting(new int3(x, y, z), out sun, out air)) job.Result->Surfaces.TryGetBakedLightingClosest(new int3(x, y, z), out sun, out air);
                                    foreach (int3 s in Sides)                                    // inside the log it was dark: the light beside it counts
                                    {
                                        byte a, b;
                                        if (!job.Result->Surfaces.TryGetBakedLighting(new int3(x, y, z) + s, out a, out b)) continue;
                                        sun = Math.Max(sun, a);
                                        air = Math.Max(air, b);
                                    }
                                }
                                uint misc = (uint)job.Faces[type].Data[side] << 16 | (uint)Math.Max(sun, (byte)70) << 8 | Math.Max(air, (byte)90);
                                for (int i = 0; i < 4; i++)
                                {
                                    MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex p = new MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex { Position = n + (float3)Quad[side][i] * .5f, Misc = misc };
                                    if (kept < count) { v[kept++] = p; bounds.Encapsulate(p.Position); }
                                    else lock (late) late.Add(new KeyValuePair<int, MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex>(number, p));
                                }
                            }
                        }
                    }
                }
                mesh.VertexLocalBounds = bounds;
            }
            mesh.Vertices.SetCount(kept);
            mesh.Indices.SetCount(kept / 4 * 6);
            job.Result->MeshTerrain = mesh;
            return true;
        }

        /// <summary>Faces for which a piece had no room: rare, and only the main thread may ask for memory.</summary>
        private static void Append(List<Job> jobs, List<KeyValuePair<int, MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex>> late)
        {
            for (int n = 0; n < jobs.Count && late.Count > 0; n++)
            {
                int number = n;
                List<KeyValuePair<int, MeshBuffersNativeStruct<UnsafeTempJobAllocator>.Vertex>> mine = late.FindAll(k => k.Key == number);
                if (mine.Count == 0) continue;
                MeshBuffersNativeStruct<UnsafeTempJobAllocator> mesh = jobs[n].Result->MeshTerrain.Value;
                Pipliz.BoundsPipBurst bounds = mesh.VertexLocalBounds;
                for (int i = 0; i < mine.Count; i++)
                {
                    if (i % 4 == 0)
                    {
                        uint o = (uint)mesh.Vertices.Count;
                        foreach (uint k in new[] { o, o + 1, o + 2, o + 2, o + 3, o }) mesh.Indices.Add(k);
                    }
                    mesh.Vertices.Add(mine[i].Value);
                    bounds.Encapsulate(mine[i].Value.Position);
                }
                mesh.VertexLocalBounds = bounds;
                jobs[n].Result->MeshTerrain = mesh;
            }
        }

        /// <summary>Reads the most urgent waiting pieces and hands them to the workers.</summary>
        private static void Gather(World.WorldNativeReadCopy world)
        {
            if (dirty.Count == 0) return;
            double start = Clock.Elapsed.TotalMilliseconds;
            Camera eye = PlayerCamera.GetCamera(SeatIndex.Primary);
            float3 at = eye == null ? 0 : (float3)FloatingOrigin.FakeToReal(eye.transform.position);
            int seats = Math.Max(2, Math.Min(8, Environment.ProcessorCount - 2));
            while (dirty.Count > 0 && Volatile.Read(ref running) < seats && Clock.Elapsed.TotalMilliseconds - start < 4)            // while a world loads, reading must not stop the game
            {
                int3 best = 0;
                float least = float.MaxValue;
                foreach (int3 key in dirty)
                {
                    float d = Distance(key, at);
                    if (d < least && !pieces[key].Busy) { least = d; best = key; }
                }
                if (least == float.MaxValue) break;
                dirty.Remove(best);
                Piece piece = pieces[best];
                Work w = spare.Count > 0 ? spare.Pop() : new Work();
                w.At = best;
                w.Version = piece.Version;
                w.Fine = least < Near;
                w.Coarse = Grade(least - 15);
                w.Fault = null;
                w.Clumps.Clear(); w.Berries.Clear(); w.Columns.Clear(); w.Crowns.Clear();
                w.Giants.Clear();
                w.Partial = false;
                piece.Busy = true;
                w.Any = Read(w, ref world, w.At);
                Window window = new Window { Types = w.Type, At = w.At, World = world };
                if (w.Any) Look_(w, ref window);
                w.Cut = null;
                foreach (int3 c in cut)
                {
                    if (math.all(c >= w.At - 24 & c < w.At + 80)) (w.Cut ?? (w.Cut = new HashSet<int3>())).Add(c - w.At);
                }
                Interlocked.Increment(ref running);
                Task.Run(() =>
                {
                    double t = Clock.Elapsed.TotalMilliseconds;
                    try
                    {
                        w.Base = new Shape { Cut = w.Cut };
                        w.Detail = w.Fine ? new Shape { Cut = w.Cut } : null;
                        if (w.Any) Grow(w);
                        Measure(w.Base);
                        if (w.Detail != null) Measure(w.Detail);
                    }
                    catch (Exception exception)
                    {
                        w.Fault = exception;
                    }
                    w.Ms = Clock.Elapsed.TotalMilliseconds - t;
                    Interlocked.Decrement(ref running);
                    lock (ready) ready.Enqueue(w);
                });
            }
            GatherMs += Clock.Elapsed.TotalMilliseconds - start;
        }

        private static float Distance(int3 piece, float3 at)
        {
            float3 p = piece;
            return math.distance(at, math.clamp(at, p, p + 32));
        }

        /// <summary>What the workers cannot look up themselves: light, and which blocks belong to which tree or bush.</summary>
        private static void Look_(Work w, ref Window world)
        {
            MeshTrackerSimple light = GameManager.WorldContext.World.MeshTracker;
            byte[] role = w.Role;
            Array.Clear(w.Owner, 0, w.Owner.Length);
            Collect(w, ref world);
            for (int i = 0; i < role.Length; i++)
            {
                if (role[i] != Giant) continue;
                Huge g = GiantOf(ref world, w.At + new int3(i / (S * S), i / S % S, i % S) - Pad);
                if (g == null || w.Giants.Contains(g)) continue;
                w.Giants.Add(g);
                for (int k = 0; k < 4 && math.all(g.Foot >= w.At & g.Foot < w.At + 32); k++)          // its crown may not be there yet: measured again later
                {
                    bool there;
                    ref Chunk chunk = ref world.World.GetChunkBypassThreadPhase(g.Foot + new int3((k & 1) * 24 - 12, (int)g.Tall, (k >> 1) * 24 - 12) & -16, out there);
                    if (there && chunk.ChunkType == ChunkType.Data) continue;
                    w.Partial = true;
                    lock (giants) { giants.Clear(); huge.Clear(); }
                    break;
                }
            }
            foreach (Column_ k in w.Columns)
            {
                int3 l = k.At - w.At;
                if (k.At.x == k.Root.x && k.At.z == k.Root.z && math.all(l >= 0 & l < 32)) w.Crowns.Add(Tree(w, ref world, light, k));
            }
            for (int x = 0; x < 32; x++)
            {
                for (int y = 0; y < 32; y++)
                {
                    int c = Cell(x, y, 0);
                    for (int z = 0; z < 32; z++, c++)
                    {
                        byte r = role[c];
                        int3 here = new int3(x, y, z);
                        if (r <= Solid)
                        {
                            if (r == Open && w.Type[c] < berry.Length && berry[w.Type[c]]) w.Berries.Add(Lit(w, light, here, w.Type[c]));
                            continue;
                        }
                        if (r == Giant) continue;
                        if (r == Log) continue;
                        if (r == Leaf)
                        {
                            if (Owner(w, ref world, w.At + here) >= 0) continue;
                            bool taken = false;
                            foreach (Huge g in w.Giants) taken |= g.Leaves.Contains(w.At + here);
                            if (taken) continue;
                            int down = 0;
                            while (down < 7 && role[c - S * (down + 1)] == Leaf) down++;
                            if (down < 4 && role[c - S * (down + 1)] == Solid)                      // stands on the ground: one bush for the lowest four blocks
                            {
                                if (down == 0) Bush(w, light, here);
                                continue;
                            }
                        }
                        int sun = 0, air = 0, open = 0;
                        for (int i = 0; i < 6; i++)
                        {
                            int3 n = here + Sides[i];
                            if (role[Cell(n.x, n.y, n.z)] != Open) continue;
                            open++;
                            byte a, b;
                            if (light != null && light.TryGetBakedLighting(w.At + n, out a, out b)) { sun = Math.Max(sun, a); air = Math.Max(air, b); }
                            else { sun = Math.Max(sun, 235); air = Math.Max(air, 200); }
                        }
                        if (open == 0)
                        {
                            bool rim = false;                                                    // one layer under the surface closes the crown, the rest stays hollow
                            for (int i = 0; i < 6 && !rim; i++)
                            {
                                int3 n = here + Sides[i] * 2;
                                rim = role[Cell(n.x, n.y, n.z)] == Open;
                            }
                            if (!rim) continue;
                            sun = 120; air = 90;
                        }
                        w.Clumps.Add(new Clump { Cell = here, Type = w.Type[c], Sun = (byte)sun, Air = (byte)Math.Min(255, open == 0 ? air : 70 + air) });
                    }
                }
            }
        }

        /// <summary>All trunks whose crowns can reach the piece.</summary>
        private static void Collect(Work w, ref Window world)
        {
            byte[] role = w.Role;
            for (int x = 0; x < S; x++)
            {
                for (int y = 0; y < S; y++)
                {
                    for (int z = 0; z < S; z++)
                    {
                        int c = (x * S + y) * S + z;
                        if (role[c] != Log || y > 0 && role[c - S] == Log) continue;
                        int3 at = w.At + new int3(x, y, z) - Pad, root = at;
                        int low, high;
                        Column(ref world, at, out low, out high);
                        at.y = low;
                        bool thick = false;
                        for (int k = 0; k < 4 && !thick; k++)                                      // two by two: the corner with the smallest place owns the tree
                        {
                            int3 o = at - new int3(k & 1, 0, k >> 1);
                            thick = RoleAt(ref world, new int3(o.x, high, o.z)) == Log && RoleAt(ref world, new int3(o.x + 1, high, o.z)) == Log && RoleAt(ref world, new int3(o.x, high, o.z + 1)) == Log && RoleAt(ref world, new int3(o.x + 1, high, o.z + 1)) == Log;
                            if (thick) root = o;
                        }
                        w.Columns.Add(new Column_ { At = at, Root = root, High = high, Thick = thick, Bush = high - low < 2 && Leafy(ref world, at, low) });
                    }
                }
            }
        }

        /// <summary>The trunk whose crown a block of leaves belongs to; -1 for bushes and loose leaves. Every piece comes to the same answer.</summary>
        private static int Owner(Work w, ref Window world, int3 at)
        {
            int x = at.x - w.At.x + Pad, y = at.y - w.At.y + Pad, z = at.z - w.At.z + Pad;
            if ((uint)x >= S || (uint)y >= S || (uint)z >= S) return Seek(w, ref world, at);
            int c = (x * S + y) * S + z;
            if (w.Owner[c] == 0) w.Owner[c] = (short)(Seek(w, ref world, at) + 2);
            return w.Owner[c] - 2;
        }

        private static int Seek(Work w, ref Window world, int3 at)
        {
            int best = -1;
            float least = float.MaxValue;
            for (int i = 0; i < w.Columns.Count; i++)
            {
                Column_ k = w.Columns[i];
                if (at.y < k.At.y - 1 || at.y > k.High + 6) continue;
                int dx = at.x - k.At.x, dz = at.z - k.At.z, d = dx * dx + dz * dz;
                if (d > (k.Bush ? 8 : 32) || d > least || d == least && math.csum(math.sign(k.At.xz - w.Columns[best].At.xz) * new int2(2, 1)) > 0) continue;
                least = d;
                best = i;
            }
            if (best < 0 || least < 2.5f || w.Columns[best].Bush) return best;
            int down = 0, up = 0;
            while (down < 3 && RoleAt(ref world, at - new int3(0, down + 1, 0)) == Leaf) down++;
            if (at.y - down > w.Columns[best].At.y + 1 || RoleAt(ref world, at - new int3(0, down + 1, 0)) != Solid) return best;
            while (down + up < 3 && RoleAt(ref world, at + new int3(0, up + 1, 0)) == Leaf) up++;
            return down + up < 3 ? -1 : best;                                                     // a bush in the shade of the tree
        }

        private static Crown Tree(Work w, ref Window world, MeshTrackerSimple light, Column_ k)
        {
            float half = k.Thick ? .5f : 0;
            float3 foot = k.At + new float3(half, -.5f, half);
            uint seed = Hash(k.At, 1);
            Crown t = new Crown { Foot = foot - w.At, Logs = k.High - k.At.y + 1, Seed = seed, Bush = k.Bush, Low = 99 };
            int votes = 0;
            for (int x = -5; x <= 6; x++)
            {
                for (int z = -5; z <= 6; z++)
                {
                    int row = (k.At.x + x - w.At.x + Pad) * S * S + k.At.z + z - w.At.z + Pad, sky = w.At.y + S - Pad;                    // the piece owns the foot, so x and z lie in the window
                    for (int y = k.At.y - 1; y <= k.High + 6; y++)
                    {
                        if (y < sky && w.Role[row + (y - w.At.y + Pad) * S] != Leaf) continue;
                        int3 at = new int3(k.At.x + x, y, k.At.z + z);
                        if (RoleAt(ref world, at) != Leaf) continue;
                        int o = Owner(w, ref world, at);
                        if (o < 0 || w.Columns[o].Root.x != k.Root.x || w.Columns[o].Root.z != k.Root.z) continue;
                        float3 way = at - foot;
                        t.Low = Math.Min(t.Low, way.y - .5f);
                        t.High = Math.Max(t.High, way.y + .5f);
                        int s = (int)math.round(math.atan2(way.z, way.x) * 1.27324f + 8) & 7;
                        t.Reach[s] = Math.Max(t.Reach[s], math.length(way.xz) + .5f);
                        ushort type = TypeOf(ref world, at);
                        if (votes == 0) t.Type = type;
                        votes += type == t.Type ? 1 : -1;
                    }
                }
            }
            for (int i = 0; i < 4 && !w.Partial; i++)
            {
                bool there;
                ref Chunk chunk = ref world.World.GetChunkBypassThreadPhase(new int3(k.At.x + (i & 1) * 12 - 6, k.High + 6, k.At.z + (i >> 1) * 12 - 6) & -16, out there);
                w.Partial = !there || chunk.ChunkType != ChunkType.Data;
            }
            if (t.High == 0)                                                                     // its leaves all belong to neighbours
            {
                t.Bare = true;
                t.Low = Math.Max(t.Logs - 1.8f, .8f);
                t.High = t.Logs + 1;
                for (int y = k.High + 1; y >= k.High - 1 && t.Type == 0; y--) for (int i = 0; i < 9 && t.Type == 0; i++)
                {
                    int3 at = new int3(k.At.x + i / 3 - 1, y, k.At.z + i % 3 - 1);
                    if (RoleAt(ref world, at) == Leaf) t.Type = TypeOf(ref world, at);
                }
            }
            Round(t.Reach, t.Bare ? 1.4f : k.Bush ? .9f : 1.25f);
            t.Radius = (k.Thick ? .40f : .10f) + t.Logs * .013f + .035f * Unit(seed, 2);
            float sun = 0, air = 0;
            for (int i = 0; i < 5; i++)
            {
                byte a = 235, b = 200;
                int3 at = (int3)math.round(foot + (i == 4 ? new float3(0, t.High + 1, 0) : new float3(math.cos(i * 1.571f) * (t.Reach[i * 2] + .8f), (t.Low + t.High) * .5f, math.sin(i * 1.571f) * (t.Reach[i * 2] + .8f))));
                if (light != null && !light.TryGetBakedLighting(at, out a, out b)) { a = 235; b = 200; }
                sun = Math.Max(sun, a / 255f);
                air += b / 1275f;
            }
            t.Sun = Math.Max(sun, .5f);
            t.Air = math.clamp(air + .2f, .7f, 1);
            return t;
        }

        /// <summary>Evens out the eight reaches so that no corner of a block shows in the outline.</summary>
        private static void Round(float[] reach, float least)
        {
            float mean = 0;
            foreach (float r in reach) mean += Math.Max(r, least * .8f) / 8;
            float[] old = (float[])reach.Clone();
            for (int i = 0; i < 8; i++) reach[i] = Math.Max(least, .3f * mean + .4f * old[i] + .15f * (old[i + 1 & 7] + old[i + 7 & 7]));
        }

        private static ushort TypeOf(ref Window world, int3 at)
        {
            int3 l = at - world.At + Pad;
            return math.any(l < 0 | l >= S) ? TypeAt(ref world.World, at) : world.Types[(l.x * S + l.y) * S + l.z];
        }

        private static void Bush(Work w, MeshTrackerSimple light, int3 here)
        {
            int c = Cell(here.x, here.y, here.z), tall = 1, free = 0;
            while (tall < 4 && w.Role[c + S * tall] == Leaf) tall++;
            Clump lit = Lit(w, light, here + new int3(0, tall - 1, 0), w.Type[c]);
            Crown b = new Crown { Foot = here - new float3(0, .5f, 0), Low = 0, High = tall, Bush = true, Type = w.Type[c], Seed = Hash(w.At + here, 7), Sun = lit.Sun / 255f, Air = lit.Air / 255f };
            for (int i = 0; i < 8; i++)
            {
                int3 n = new int3((int)math.round(math.cos(i * .785398f)), 0, (int)math.round(math.sin(i * .785398f)));
                byte beside = w.Role[c + n.x * S * S + n.z];
                if (beside != Leaf) free++;
                b.Reach[i] = beside == Leaf ? 1.05f : beside == Solid ? .7f : .72f + .17f * tall;
            }
            if (free > 0 || w.Role[c + S * tall] == Open) w.Crowns.Add(b);
        }

        private static Clump Lit(Work w, MeshTrackerSimple light, int3 here, ushort type)
        {
            byte sun = 0, air = 0, a, b;
            if (light == null || !light.TryGetBakedLighting(w.At + here, out sun, out air)) { sun = 235; air = 200; }
            if (light != null && light.TryGetBakedLighting(w.At + here + Sides[2], out a, out b)) { sun = Math.Max(sun, a); air = Math.Max(air, b); }
            return new Clump { Cell = here, Type = type, Sun = sun, Air = (byte)Math.Min(255, 50 + air) };
        }

        private static bool Leafy(ref Window world, int3 at, int y)
        {
            foreach (int k in new[] { 0, 1, 4, 5 }) if (RoleAt(ref world, new int3(at.x, y, at.z) + Sides[k]) == Leaf) return true;
            return false;
        }

        // ------------------------------------------------------------------------------------------------------------ shaping, on worker threads

        private static uint Hash(int3 p, int more)
        {
            uint h = unchecked((uint)p.x * 0x9E3779B1u ^ (uint)p.y * 0x85EBCA77u ^ (uint)p.z * 0xC2B2AE3Du ^ (uint)more * 0x27D4EB2Fu);
            h ^= h >> 15; h = unchecked(h * 0x2C1B3C6Du); h ^= h >> 12; h = unchecked(h * 0x297A2D39u); h ^= h >> 15;
            return h;
        }

        private static float Unit(uint seed, int more)
        {
            return (Hash(new int3((int)seed, more, 0), 5) & 0xffffff) / 16777216f;
        }

        private struct Dice
        {
            public uint State;

            public float Next()
            {
                State ^= State << 13; State ^= State >> 17; State ^= State << 5;
                return (State & 0xffffff) / 16777216f;
            }

            public float Swing()
            {
                return Next() * 2 - 1;
            }

            public float3 Ball()
            {
                return new float3(Swing(), Swing(), Swing());
            }
        }

        private static uint Pack(float3 n, float sun, float air)
        {
            n /= math.csum(math.abs(n)) + 1e-6f;
            if (n.y < 0) n.xz = (1 - math.abs(n.zx)) * math.select(1f, -1f, n.xz < 0);
            return (uint)math.round((n.x + 1) * 127.5f) | (uint)math.round((n.z + 1) * 127.5f) << 8 | (uint)math.round(math.saturate(sun) * 255) << 16 | (uint)math.round(math.saturate(air) * 255) << 24;
        }

        private static uint Colour(float3 linear, float sway)
        {
            uint3 c = (uint3)math.round(math.sqrt(math.saturate(linear)) * 255);
            return c.x | c.y << 8 | c.z << 16 | (uint)math.round(math.saturate(sway) * 255) << 24;
        }

        /// <summary>Slow change from place to place, 0 to 1: trees that stand together still differ a little.</summary>
        private static float Drift(float3 p, float size, int more)
        {
            p /= size;
            int3 i = (int3)math.floor(p);
            float3 f = p - i;
            f = f * f * (3 - 2 * f);
            float sum = 0;
            for (int k = 0; k < 8; k++)
            {
                int3 o = new int3(k & 1, k >> 1 & 1, k >> 2);
                float3 g = math.select(1 - f, f, o == 1);
                sum += g.x * g.y * g.z * (Hash(i + o, more) & 0xffff) / 65536f;
            }
            return sum;
        }

        private static void Grow(Work w)
        {
            foreach (Clump c in w.Clumps) Leaves(w, c);
            foreach (Clump c in w.Berries) Berry(w, c);
            foreach (Crown c in w.Crowns)
            {
                if (looks[c.Type].Set == 5 && !c.Bush && !c.Bare) Spruce(w, c);
                else Broad(w, c);
            }
            foreach (Huge g in w.Giants) if (math.all(g.Foot >= w.At & g.Foot < w.At + 32)) Whole(w, g);
        }

        /// <summary>Growth of the broad-leaved kinds, by picture set: width, height of the widest place, flatness of the leaf masses, bark.</summary>
        private static readonly float4[] Habits = { new float4(1.08f, .40f, .74f, 0), new float4(1f, .34f, .84f, 2), new float4(.88f, .38f, .95f, 3), new float4(1f, .36f, .82f, 0), new float4(1.1f, .52f, .70f, 2), new float4(1f, .30f, .85f, 1), new float4(1f, .35f, .85f, 0), new float4(1f, .35f, .85f, 0) };

        private static float Reach(Crown c, float angle)
        {
            float s = angle * 1.27324f + 16;
            int i = (int)s;
            return math.lerp(c.Reach[i & 7], c.Reach[i + 1 & 7], s - i);
        }

        /// <summary>
        /// A broad-leaved tree grown from its skeleton: trunk (sometimes forked or leaning), limbs of uneven length, twigs along the limbs,
        /// and every cluster of leaves sits with its stalk on a twig. The blocks only say where the tree stands and how much room it has.
        /// </summary>
        private static void Broad(Work w, Crown c)
        {
            if (c.Bush) { Shrub(w, c); return; }
            Dice d = new Dice { State = c.Seed | 1 };
            for (int i = 0; i < 4; i++) d.Next();
            Look look = looks[c.Type];
            float4 habit = Habits[look.Set];
            float mean = 0;
            foreach (float r in c.Reach) mean += r / 8;
            int form = c.Bare ? 2 : (int)(Unit(c.Seed, 31) * 5);                              // round, spreading, tall, one-sided, forked
            float wide = habit.x * (form == 1 ? 1.30f : form == 2 ? .86f : 1.10f) * (.92f + .18f * d.Next());
            float mid = math.clamp(habit.y + (form == 1 ? .14f : form == 2 ? -.08f : form == 4 ? .16f : 0) + .07f * d.Swing(), .22f, .62f);
            float low = c.Low, high = Math.Max(c.High + .2f, c.Logs + .5f), room = Math.Max(high - low, 1.25f * mean);
            high += room * (form == 1 ? .02f : form == 2 ? .26f : .06f + .16f * d.Next());
            low = Math.Max(Math.Min(low + room * .16f * d.Swing(), high - Math.Max(1.5f, 1.15f * mean)), Math.Min(1.1f, low));
            float tall = high - low, turn = Unit(c.Seed, 9) * 6.283f, bend = .13f * (.4f + Unit(c.Seed, 8)) * (c.Radius > .4f ? 1.6f : 1);
            bool fork = form == 4 && c.Logs >= 3;
            float split = Math.Max(low + .10f * tall, 1.3f), end = fork ? split + .1f : low + .84f * tall;
            c.High = high;
            c.Tip = fork ? .74f : .06f;
            c.Lean = new float2(math.cos(turn * 3), math.sin(turn * 3)) * (.06f + .55f * Unit(c.Seed, 32) * Unit(c.Seed, 33)) * math.clamp(high / 8, .5f, 1.4f);
            float3 real = c.Foot + w.At, up = new float3(0, 1, 0);
            float3 tint = look.Tint * (.94f + .30f * Drift(real, 9, 22)) * (.92f + .16f * Unit(c.Seed, 12)) * (1 + (Drift(real, 6, 23) - .5f) * new float3(.18f, .04f, -.16f));
            float3 wood = new float3(.92f, 1f, .90f) * (.84f + .20f * Unit(c.Seed, 10));
            int bark = BarkLayer + (int)habit.w, many = c.Bare ? 6 : math.clamp((int)math.round(4.5f + .95f * mean * mean + .75f * tall), 8, 20), number = 0;
            Trunk(w, c, end, bend, turn, bark, wood);
            float card = .98f, spread = d.Next() * 6.283f, lop = form == 3 ? .42f : .12f, side = Unit(c.Seed, 34) * 6.283f;
            float3[] a = new float3[2], b = new float3[2], m = new float3[2];
            for (int i = 0; fork && i < 2; i++)
            {
                float angle = turn + i * (2.7f + .8f * Unit(c.Seed, 35));
                float3 out_ = new float3(math.cos(angle), 0, math.sin(angle));
                a[i] = On_(c, split - .35f, bend, turn);
                b[i] = On_(c, low + (i == 0 ? .90f : .74f) * tall, bend, turn) + out_ * mean * .46f;
                m[i] = math.lerp(a[i], b[i], .45f) + out_ * .12f * tall;
                if (w.Coarse == 0) Bough(w.Base, a[i], m[i], b[i], c.Radius * (i == 0 ? .78f : .68f), 0, c, bark, wood, w.Detail == null ? 4 : 9);
            }
            for (int i = 0; i < many; i++)
            {
                bool tip = i >= many - (fork ? 2 : 1);
                int lead = tip ? i - many + 2 : i % 2;
                float angle = spread + i * 2.39996f + .6f * d.Swing(), f = tip ? .97f : .03f + .88f * math.pow((i + .5f) / many, .92f) + .05f * d.Swing();
                float shape = f < mid ? math.lerp(.66f, 1, math.smoothstep(0, mid, f)) : math.sqrt(math.max(0, 1 - math.lengthsq((f - mid) / (1.06f - mid))));
                float3 out_ = new float3(math.cos(angle), 0, math.sin(angle));
                float reach = tip ? .22f * mean * d.Next() : Math.Max(.45f, Reach(c, angle) * wide * shape * (.70f + .42f * d.Next()) * (1 + lop * math.cos(angle - side)) - card * .30f);
                float y = low + f * tall - (tip ? card * .55f : .10f * reach), h = y - reach * math.lerp(.32f, .85f, f) * (.8f + .4f * d.Next()) - (tip ? .8f : .12f);
                h = math.clamp(h, Math.Min(low * .85f, end * .8f), fork ? low + .8f * tall : end * .96f);
                float3 at = On_(c, Math.Min(y, high), bend, turn), from = On_(c, h, bend, turn);
                float inside = Thick(c, h, end);
                if (fork && h > split)
                {
                    float k = math.saturate((c.Foot.y + h - a[lead].y) / (b[lead].y - a[lead].y));
                    from = Curve(a[lead], m[lead], b[lead], k);
                    at = Curve(a[lead], m[lead], b[lead], math.saturate((c.Foot.y + y - a[lead].y) / (b[lead].y - a[lead].y)));
                    inside = c.Radius * .72f * (1 - .85f * k);
                }
                float3 to = new float3(at.x, c.Foot.y + y, at.z) + out_ * reach, way = to - from;
                float far = math.length(way);
                float3 middle = math.lerp(from, to, .5f) + (out_ * .16f * (1 - f) - up * .08f + d.Ball() * .09f) * far;
                float r = Math.Min(inside * .66f, .018f + far * .021f);
                if (w.Coarse == 0) Bough(w.Base, from, middle, to, r, inside, c, bark, wood, w.Detail == null ? 3 : 7);
                int parts = math.clamp((int)math.round(1.8f + far * 1.7f), 3, 8);
                for (int j = 0; j < parts; j++)
                {
                    float k = .38f + .62f * j / (parts - 1);
                    float3 p = Curve(from, middle, to, k), along = math.normalize(Curve(from, middle, to, Math.Min(k + .05f, 1.05f)) - Curve(from, middle, to, k - .05f));
                    bool last = j == parts - 1;
                    float3 across = math.normalizesafe(math.cross(along, up), new float3(1, 0, 0)) * (j % 2 == 0 ? 1 : -1);
                    float3 go = math.normalize(last ? along + up * .25f + d.Ball() * .25f : along * .55f + across * .85f + up * (.12f + .45f * f) + d.Ball() * .32f);
                    float length = last ? .22f : (.42f + .62f * d.Next()) * (1.45f - .85f * k) * math.clamp(mean * .6f, .75f, 1.5f);
                    float rim = math.saturate(math.distance(p.xz + go.xz * length, at.xz) / Math.Max(mean * wide * .9f, .1f));
                    Twig(w, c, ref d, look, tint * (.66f + .22f * Math.Max(rim, f) + .16f * f), p, go, length, r * (1 - .8f * k) * .8f, card * (last ? .82f : 1), f, Stays(w, number), 4, bark, wood);
                    number++;
                }
                if (w.Coarse < 2)                                                                 // a darker cluster further in, else the crown is a shell
                {
                    float3 p = Curve(from, middle, to, .45f);
                    Card(w.Base, ref d, p + d.Ball() * .2f, math.normalize(out_ + up * .4f), card, look, tint * .56f, c.Sun, c.Air * .9f, .35f, 255, i, .7f, .3f, false);
                }
            }
        }

        /// <summary>Far trees keep a half, then a quarter of their large clusters, spread over both sides of a limb.</summary>
        private static bool Stays(Work w, int number)
        {
            return w.Coarse == 0 || (w.Coarse == 1 ? (number + number / 2) % 2 == 0 : (number + number / 4) % 4 == 0);
        }

        private static float3 Curve(float3 a, float3 middle, float3 b, float k)
        {
            return math.lerp(math.lerp(a, middle, k), math.lerp(middle, b, k), k);
        }

        /// <summary>A twig with its leaves. The stalk of every cluster (lower edge of the picture) lies on the twig.</summary>
        private static void Twig(Work w, Crown c, ref Dice d, Look look, float3 tint, float3 from, float3 way, float length, float r, float card, float height, bool keep, int near, int bark, float3 wood)
        {
            float3 up = new float3(0, 1, 0), n = math.normalize(way * .7f + up * .45f), across = math.normalizesafe(math.cross(way, up), new float3(1, 0, 0));
            if (w.Detail != null && r > .001f) Branch(w, from, from + way * (length + card * .25f), d.Ball() * .07f * length, Math.Max(r, .006f), c, bark, wood, r > .012f ? 4 : 3);
            float sway = .35f + .5f * height, air = c.Air * (.86f + .14f * height);
            if (keep)
            {
                float size = card * (.78f + .36f * d.Next());
                Spray(w.Base, ref d, from + way * (length * .55f + size * .40f), way, math.normalize(n + d.Ball() * .8f), n, size, look, tint * (.90f + .22f * d.Next()), c.Sun, air, sway, 255, false);
            }
            for (int i = 0; w.Detail != null && i < near; i++)
            {
                float k = (i + .6f) / near, size = card * (.74f + .20f * d.Next());
                float3 go = math.normalize(way + across * (i % 2 == 0 ? .95f : -.95f) * (1.1f - .6f * k) + d.Ball() * .45f + up * .10f);
                Spray(w.Detail, ref d, from + way * length * k + go * size * .42f, go, math.normalize(n + d.Ball() * .85f), math.normalize(n + go * .4f), size, look, tint * (.88f + .26f * d.Next()), c.Sun, air, sway, i % 3 == 0 ? 58 : i % 3 == 1 ? 50 : 42, true);
            }
        }

        /// <summary>A limb: starts inside the wood it grows from, widens to a collar at its bark and runs out thin.</summary>
        private static void Bough(Shape into, float3 a, float3 middle, float3 b, float r, float inside, Crown c, int bark, float3 tint, int sides)
        {
            float far = Math.Max(math.distance(a, b), .05f), skin = math.min(inside * .5f / Math.Max(math.length((middle - a).xz), .05f), .4f);           // where the curve leaves the trunk, also for steep limbs
            float[] at = { 0, skin * .55f + .001f, skin + .002f, skin + Math.Min(.12f / far, .08f), skin + Math.Min(.34f / far, .18f), .70f, 1 }, big = { .25f, .85f, 1.42f, 1.26f, 1.02f, .52f, .10f };
            if (sides < 5)                                                                       // seen from afar
            {
                at = new[] { skin * .55f, .5f, 1 };
                big = new[] { 1.05f, .85f, .12f };
            }
            float3[] line = new float3[at.Length];
            float[] thick = new float[at.Length];
            for (int i = 0; i < at.Length; i++)
            {
                line[i] = Curve(a, middle, b, at[i]);
                thick[i] = inside > 0 && i < 3 ? Math.Min(r * big[i], inside * .92f) : r * (inside > 0 ? big[i] : Math.Min(big[i], 1));
            }
            Tube(into, line, thick, sides, bark, tint, c.Sun * .92f, c.Air * .95f, c.Seed, 0, .4f);
        }

        /// <summary>A shrub: many stems from one foot, wide at the grass, each as long as it likes, so the outline is open and uneven.</summary>
        private static void Shrub(Work w, Crown c)
        {
            Dice d = new Dice { State = c.Seed | 1 };
            for (int i = 0; i < 4; i++) d.Next();
            Look look = looks[c.Type];
            float mean = 0;
            foreach (float r in c.Reach) mean += r / 8;
            float high = Math.Max((c.High + .1f) * (.62f + .58f * d.Next()), .75f), wide = Math.Max(mean * (.92f + .78f * d.Next() * d.Next() + .15f * d.Next()), .50f * high);
            float3 real = c.Foot + w.At, up = new float3(0, 1, 0), wood = new float3(.80f, .78f, .72f);
            float3 tint = look.Tint * (.92f + .30f * Drift(real, 9, 22)) * (.90f + .20f * Unit(c.Seed, 12)) * (1 + (Drift(real, 6, 23) - .5f) * new float3(.18f, .04f, -.16f));
            float2 lean = new float2(d.Swing(), d.Swing()) * .22f * wide;
            int many = 10 + (int)(5f * wide + 1.6f * high), number = 0;
            float spread = d.Next() * 6.283f, card = .70f;
            for (int i = 0; i < many; i++)
            {
                float t = (i + .5f) / many, rise = math.lerp(.06f, 1.45f, t * (.45f + .55f * t)), angle = spread + i * 2.39996f + .5f * d.Swing();
                float3 out_ = new float3(math.cos(angle), 0, math.sin(angle)), way = out_ * math.cos(rise) + up * math.sin(rise);
                float length = Math.Max(.35f, (.66f + .52f * d.Next()) / math.sqrt(math.lengthsq(math.cos(rise) / wide) + math.lengthsq(math.sin(rise) / high)) * math.clamp(Reach(c, angle) / mean, .7f, 1.2f) - card * .22f);
                float3 from = c.Foot + out_ * (.05f + .20f * d.Next()) * wide, to = from + way * length + new float3(lean.x, 0, lean.y) * t, middle = math.lerp(from, to, .5f) + up * (.05f + .16f * (1 - t)) * length + d.Ball() * .06f * length;
                if (w.Detail != null) Branch(w, from - up * .25f, to, middle - math.lerp(from, to, .5f), .010f + .007f * length, c, BarkLayer, wood, 4);
                int parts = 2 + (int)(length / .34f);
                for (int j = 0; j < parts; j++, number++)
                {
                    float k = .18f + .82f * (j + .3f) / (parts - .7f);
                    float3 p = Curve(from, middle, to, k), along = math.normalize(Curve(from, middle, to, k + .05f) - Curve(from, middle, to, k - .05f)), n = math.normalize(out_ * (1.1f - .6f * t) + up * (.25f + .8f * t));
                    float3 shade = tint * (.60f + .34f * k + .12f * t);
                    if (Stays(w, number)) Leafy_(w.Base, w, c, ref d, look, shade, p, along, n, card * (1.12f - .34f * k + .16f * d.Next()), 255, false);
                    for (int q = 0; w.Detail != null && q < 3; q++) Leafy_(w.Detail, w, c, ref d, look, shade * (.92f + .20f * d.Next()), p + along * .10f * d.Swing(), along, n, card * (.72f + .20f * d.Next()), q == 0 ? 58 : q == 1 ? 50 : 42, true);
                }
            }
        }

        private static void Leafy_(Shape into, Work w, Crown c, ref Dice d, Look look, float3 tint, float3 p, float3 along, float3 n, float size, float range, bool bent)
        {
            float3 go = math.normalize(along + d.Ball() * .75f + n * .25f), at = p + go * size * .36f;
            at.y = Math.Max(at.y, c.Foot.y + size * .20f);
            Spray(into, ref d, at, go, math.normalize(n + d.Ball() * .8f), n, size, look, tint, c.Sun, c.Air * .95f, .4f, range, bent);
        }

        /// <summary>Spruce: a cone of whorls. Every bough bends down, carries a flat frond at its end and a curtain of hanging twigs below it.</summary>
        private static void Spruce(Work w, Crown c)
        {
            Dice d = new Dice { State = c.Seed | 1 };
            for (int i = 0; i < 4; i++) d.Next();
            Look look = looks[c.Type];
            float mean = 0;
            foreach (float r in c.Reach) mean += r / 8;
            float end = Math.Max(c.High, c.Logs + 1) + 1.3f, low = math.clamp(.09f * end, .40f, 1.0f), foot = math.clamp(mean * 1.30f, .205f * end, .285f * end) * (.92f + .16f * d.Next()), bend = .05f, turn = Unit(c.Seed, 9) * 6.283f;
            float3 real = c.Foot + w.At, up = new float3(0, 1, 0), tint = look.Tint * (.90f + .28f * Drift(real, 9, 22)) * (.92f + .16f * Unit(c.Seed, 12));
            float3 wood = new float3(.50f, .62f, .52f) * (.84f + .2f * Unit(c.Seed, 10));
            c.Radius = c.Radius > .4f ? .34f : .075f + .013f * end;
            Trunk(w, c, end - .25f, bend, turn, BarkLayer + 1, wood);
            int number = 0;
            for (float h = low + .25f; h < end - .30f; )
            {
                float k = (h - low) / (end - low), length = foot * (1 - k) * (.86f + .24f * d.Next()) + .14f, first = d.Next() * 6.283f;
                int arms = k < .55f ? 8 : k < .85f ? 7 : 5;
                for (int i = 0; i < arms; i++, number++)
                {
                    float angle = first + (i + .40f * d.Swing()) * 6.283f / arms, reach = length * (.84f + .30f * d.Next()), drop = math.lerp(-.38f, .75f, k * k) + .10f * d.Swing();
                    float3 out_ = new float3(math.cos(angle), 0, math.sin(angle)), side = new float3(-out_.z, 0, out_.x), from = On_(c, h + .12f * d.Swing(), bend, turn), to = from + out_ * reach + up * drop * reach, middle = math.lerp(from, to, .55f) - up * .10f * reach * (1 - k);
                    float size = math.clamp(reach * .80f, .52f, 1.05f);
                    if (w.Detail != null && reach > .7f) Branch(w, from, math.lerp(from, to, .8f), middle - math.lerp(from, to, .5f), .009f + .008f * reach, c, BarkLayer + 1, wood * .8f, 3);
                    int parts = Math.Max(1, (int)math.ceil((reach - .25f) / .40f));
                    for (int j = 0; j < parts; j++)
                    {
                        float s = Math.Max(1 - (size * .42f + j * .40f) / reach, .12f);
                        float3 p = Curve(from, middle, to, s), along = math.normalize(Curve(from, middle, to, s + .06f) - Curve(from, middle, to, s - .06f));
                        float deep = .52f + .50f * s + .06f * k;
                        bool stay = j == 0 || j == 2, thin = w.Coarse > 0 && number % (w.Coarse + 1) > 0;
                        float3 light = math.normalize(out_ * .8f + up * .55f);
                        if ((stay || w.Detail != null) && !(stay && thin))
                            Spray(stay ? w.Base : w.Detail, ref d, p, along, math.normalize(up + side * d.Swing() * .7f + out_ * .45f), light, size * (.94f + .16f * d.Next()), look, tint * deep * (.90f + .22f * d.Next()), c.Sun, c.Air * (.88f + .12f * k), .25f + .4f * k, stay ? 254 : 56, !stay);
                        for (int q = 0; q < (w.Detail == null ? 1 : 3); q++)                            // the curtain: twigs that hang from the bough, seen from outside like shingles
                        {
                            bool keep = q == 0 && j < 2;
                            if (!keep && w.Detail == null || keep && thin) continue;
                            float long_ = size * (.74f + .20f * d.Next());
                            float3 hang = math.normalize(along * .50f - up * math.lerp(.85f, .25f, k) + side * (q == 0 ? .35f * d.Swing() : q == 1 ? .65f : -.65f));
                            Spray(keep ? w.Base : w.Detail, ref d, p + hang * long_ * .36f, hang, math.normalize(out_ + up * .35f + side * d.Swing() * .6f), light, long_, look, tint * (deep - .10f) * (.88f + .24f * d.Next()), c.Sun, c.Air * .92f, .25f + .3f * k, keep ? 254 : q == 1 ? 56 : 44, !keep);
                        }
                    }
                }
                if (w.Coarse < 2) for (int i = 0; i < 4 && length > .4f; i++)                              // dark boughs close to the trunk hide it
                {
                    float angle = first + .4f + i * 1.571f;
                    float3 out_ = new float3(math.cos(angle), 0, math.sin(angle));
                    Spray(w.Base, ref d, On_(c, h, bend, turn) + out_ * Math.Min(.30f, length * .4f), math.normalize(out_ * .45f - up), out_, math.normalize(out_ + up * .4f), .85f, look, tint * .50f, c.Sun, c.Air * .85f, .1f, 254, false);
                }
                h += math.lerp(.46f, .24f, k);
            }
            float3 top = On_(c, end - .30f, bend, turn);
            for (int i = 0; i < 3; i++) Spray(w.Base, ref d, top, new float3(.06f * d.Swing(), 1, .06f * d.Swing()), new float3(math.cos(i * 1.05f), 0, math.sin(i * 1.05f)), up, .70f, look, tint, c.Sun, c.Air, .5f, 254, false);
        }

        /// <summary>A giant tree as one shape, built by the piece in which it stands: root flare, one tapering trunk, thick limbs to the leaf blocks and further ones that join them into one crown.</summary>
        private static void Whole(Work w, Huge g)
        {
            Dice d = new Dice { State = Hash(g.Foot, 41) | 1 };
            for (int i = 0; i < 4; i++) d.Next();
            float3 foot = g.Foot - w.At - new float3(0, .5f, 0) + new float3(g.Off.x, 0, g.Off.y), up = new float3(0, 1, 0);
            Look look = looks[g.Leaf];
            int bark = BarkLayer + (int)Habits[look.Set].w;
            float wide = 0, bottom = float.MaxValue, top = g.Tall;
            foreach (float3 t in g.Tips) { wide += math.length(t.xz) / g.Tips.Count; bottom = Math.Min(bottom, t.y); top = Math.Max(top, t.y + 1.5f); }
            wide = Math.Max(wide, 5);
            Crown c = new Crown { Foot = foot, High = top + 2.5f, Logs = g.Tall, Radius = g.Radius, Seed = Hash(g.Foot, 42), Type = g.Leaf, Sun = .92f, Air = .95f, Tip = .05f, Lean = new float2(d.Swing(), d.Swing()) * .8f };
            float bend = .5f, turn = d.Next() * 6.283f, end = top + 1;
            float3 wood = new float3(1.18f, 1.18f, 1.10f), tint = look.Tint * (.95f + .15f * d.Next());
            Trunk(w, c, end, bend, turn, bark, wood);
            List<float3> tips = new List<float3>(g.Tips);
            int more = math.clamp((int)(wide * wide * .40f), 14, 40);
            float tall = c.High - bottom - 1;
            for (int i = 0; i < more; i++)                                                         // a dome over and between the leaf blocks
            {
                float f = (i + .5f) / more, angle = i * 2.39996f + turn, r = wide * 1.36f * math.sqrt(Math.Max(0, 1 - math.lengthsq((f - .32f) / .78f))) * (.72f + .40f * d.Next()) * (i % 3 == 2 ? .55f : 1);
                float3 p = new float3(math.cos(angle) * r, bottom + f * tall, math.sin(angle) * r);
                float near = 99;
                foreach (float3 t in g.Tips) near = Math.Min(near, math.distance(t, p));
                if (near > 1.9f) tips.Add(p);
            }
            List<float3x3> limbs = new List<float3x3>();
            for (int n = 0; n < tips.Count; n++)
            {
                float3 t = tips[n], to = foot + t, out_ = math.normalizesafe(new float3(t.x, 0, t.z), new float3(1, 0, 0)), from;
                float away = math.length(t.xz), inside, height = math.saturate((t.y - bottom) / tall);
                int parent = -1;
                float least = away * .9f;
                for (int i = 0; i < limbs.Count && n >= g.Tips.Count; i++)                            // the further ones fork off a limb that is nearer than the trunk
                {
                    float s = math.distance(Curve(limbs[i].c0, limbs[i].c1, limbs[i].c2, .5f), to);
                    if (s < least) { least = s; parent = i; }
                }
                if (parent >= 0)
                {
                    from = Curve(limbs[parent].c0, limbs[parent].c1, limbs[parent].c2, .42f + .16f * d.Next());
                    inside = .13f;
                }
                else
                {
                    float h = math.clamp(t.y - away * (.25f + .30f * d.Next()) - .6f, bottom * .62f, end * .93f);
                    from = On_(c, h, bend, turn);
                    inside = Thick(c, h, end);
                }
                float far = math.distance(from, to), r = Math.Min(inside * .62f, .07f + .030f * far);
                float3 middle = math.lerp(from, to, .5f) + (out_ * .14f * (1 - height) - up * .13f + d.Ball() * .10f) * far;
                Bough(w.Base, from, middle, to, r, inside, c, bark, wood, 9);
                limbs.Add(new float3x3(from, middle, to));
                for (int j = 0; j < 13; j++)
                {
                    float k = .48f + .043f * j;
                    float3 a = Curve(from, middle, to, k - .06f), way = math.normalize(math.normalizesafe(d.Ball(), up) + out_ * .35f + up * .30f), b = Curve(from, middle, to, k) + way * new float3(1, .70f, 1) * (1.5f + 1.7f * d.Next());
                    if (w.Coarse == 0) Bough(w.Base, a, math.lerp(a, b, .5f) + d.Ball() * .25f, b, Math.Max(r * .28f, .022f), 0, c, bark, wood, 5);
                    for (int i = 0; i < 5; i++)
                    {
                        float3 p = math.lerp(a, b, .32f + .17f * i), go = math.normalize(way * .7f + math.normalizesafe(d.Ball(), up) + up * .15f);
                        Twig(w, c, ref d, look, tint * (.78f + .16f * height + .05f * i), p, go, .55f + .6f * d.Next(), .014f, 1.30f, height, w.Coarse == 0 || (i + j) % (w.Coarse + 1) == 0, 3, bark, wood);
                    }
                }
            }
        }

        /// <summary>Leaves of a single block that belongs to no tree of its own: giant trees, remains, hedges.</summary>
        private static void Leaves(Work w, Clump c)
        {
            byte[] role = w.Role;
            float3 slope = 0;
            float full = 0, all = 0;
            for (int i = -2; i <= 2; i++)
            {
                for (int j = -2; j <= 2; j++)
                {
                    for (int k = -2; k <= 2; k++)
                    {
                        byte r = role[Cell(c.Cell.x + i, c.Cell.y + j, c.Cell.z + k)];
                        float weight = 1f / (1 + i * i + j * j + k * k);
                        all += weight;
                        if (r == Open) continue;
                        weight *= r == Solid ? .55f : 1;
                        full += weight;
                        slope -= weight * new float3(i, j, k);
                    }
                }
            }
            full /= all;
            float steep = math.saturate(math.length(slope) / 3.2f);
            float3 n = math.normalizesafe(slope + new float3(0, .35f, 0), new float3(0, 1, 0));
            int3 real = w.At + c.Cell;
            Dice d = new Dice { State = Hash(real, 11) | 1 };
            Look look = looks[c.Type];
            float sun = c.Sun / 255f, air = c.Air / 255f;
            if (role[Cell(c.Cell.x, c.Cell.y, c.Cell.z)] == Hedge)
            {
                foreach (int3 s in Sides)                                                        // trimmed: flat sides, with clusters across the joints of the blocks
                {
                    if (role[Cell(c.Cell.x + s.x, c.Cell.y + s.y, c.Cell.z + s.z)] != Open) continue;
                    float3 u = ((float3)s).yzx, v = ((float3)s).zxy;
                    int3 iu = (int3)math.round(u), iv = (int3)math.round(v);
                    for (int i = 0; i < (w.Detail == null ? 4 : 13); i++)
                    {
                        float a = i < 4 ? (i % 2) - .5f : d.Swing() * .5f, b = i < 4 ? (i / 2) - .5f : d.Swing() * .5f;
                        int3 ia = c.Cell + iu * (a < 0 ? -1 : 1), ib = c.Cell + iv * (b < 0 ? -1 : 1);
                        if (role[Cell(ia.x, ia.y, ia.z)] != Hedge) a *= .56f;                      // a joint is covered, an edge is not crossed
                        if (role[Cell(ib.x, ib.y, ib.z)] != Hedge) b *= .56f;
                        bool ru = role[Cell(ia.x, ia.y, ia.z)] != Hedge && (u.y == 0 || a > 0), rv = role[Cell(ib.x, ib.y, ib.z)] != Hedge && (v.y == 0 || b > 0);
                        float fall = (ru ? a * a : 0) + (rv ? b * b : 0);                          // edges are rounded off, and the face is a little uneven as if cut by hand
                        float3 p = c.Cell + (float3)s * ((i < 4 ? .27f : .36f + .05f * d.Next()) - 1.9f * fall) + u * a + v * b;
                        float3 out_ = math.normalize((float3)s + (ru ? u * a * 3.2f : 0) + (rv ? v * b * 3.2f : 0));
                        p += out_ * .34f * (Drift(p + w.At, .75f, 51) - .5f);
                        Card(i < 4 ? w.Base : w.Detail, ref d, p, math.normalize(out_ + d.Ball() * .22f), i < 4 ? .82f : .60f + .08f * d.Next(), look, look.Tint * (i < 4 ? .80f : 1f) * (.95f + .10f * d.Next()), Math.Max(sun, .8f), Math.Max(air, .85f), .03f, i < 4 ? 254 : i % 2 == 0 ? 58 : 44, i * 2, .22f, 0, false);
                    }
                }
                return;
            }
            bool inner = c.Air <= 90 && c.Sun == 120;
            if (inner && w.Coarse > 0) return;
            float3 tint = look.Tint * (.92f + .30f * Drift(real, 7, 22)) * (1 + (Drift(real, 6, 23) - .5f) * new float3(.18f, .04f, -.16f)) * (inner ? .62f : 1);
            float3 middle = c.Cell - n * steep * math.clamp((.52f - full) * 1.3f, -.10f, .42f);
            int stay = inner || w.Coarse > 0 ? 1 : 3;
            for (int i = 0; i < stay + (w.Detail == null || inner ? 0 : 7); i++)
            {
                Card(i < stay ? w.Base : w.Detail, ref d, middle + d.Ball() * (i < stay ? .28f : .48f) + n * .12f, n, .98f * (.90f + .20f * d.Next()), look, tint * (.88f + .24f * d.Next()), sun, air, .5f, i < stay ? 255 : 60 - 3 * i, i, .6f, .4f, i >= stay);
            }
        }

        private static void Berry(Work w, Clump c)
        {
            int3 real = w.At + c.Cell;
            Dice d = new Dice { State = Hash(real, 13) | 1 };
            Look look = looks[c.Type];
            float3 tint = look.Tint * (.80f + .30f * d.Next()) * (1 + d.Swing() * new float3(.08f, 0, -.10f)), middle = c.Cell + new float3(.08f * d.Swing(), -.09f + .06f * d.Next(), .08f * d.Swing());
            float sun = c.Sun / 255f, air = c.Air / 255f, big = .92f + .22f * d.Next();
            for (int i = 0; i < 6; i++)
            {
                float a = i * 1.05f + d.Next();
                float3 n = math.normalize(new float3(math.cos(a), i % 2 == 0 ? .9f : -.5f, math.sin(a)));
                Card(w.Base, ref d, middle + n * new float3(.20f, .26f, .20f), n, .74f * big, look, tint * (.8f + .2f * d.Next()), sun, air, .25f, 255, i, .35f, .8f, false);
            }
            if (w.Detail == null) return;
            for (int i = 0; i < 12; i++)
            {
                float3 n = math.normalize(d.Ball() * new float3(1, .8f, 1) + new float3(0, .15f, 0));
                Card(w.Detail, ref d, middle + n * new float3(.30f, .36f, .30f) * big, n, (.60f + .10f * d.Next()) * big, look, tint * (.9f + .3f * d.Next()), sun, air, .4f, i < 6 ? 56 : 40, i, .6f, .6f, true);
            }
            Stems(w, new Stem { Foot = c.Cell - new float3(0, .5f, 0), Tall = 1, Sun = sun, Air = air, Seed = Hash(real, 14) });
        }

        /// <summary>A cluster of leaves whose place on the crown decides how it is turned.</summary>
        private static void Card(Shape into, ref Dice d, float3 at, float3 n, float size, Look look, float3 tint, float sun, float air, float sway, float range, int number, float wild, float habit, bool bent)
        {
            float3 up, face;
            if (number % 2 == 0)                                                                 // turned to the outside: closes the crown
            {
                face = math.normalize(n + d.Ball() * wild);
                up = math.normalize(new float3(0, .5f + habit * .6f, 0) + d.Ball());
            }
            else                                                                                 // seen from the side: twigs that stick out
            {
                up = math.normalize(n + new float3(0, habit * .5f - .1f, 0) + d.Ball() * wild);
                face = math.normalize(math.cross(up, d.Ball() + new float3(.01f, .02f, .03f)));
            }
            Spray(into, ref d, at, up, face, n, size, look, tint, sun, air, sway, range, bent);
        }

        /// <summary>One leaf picture. Near ones are bent, so they never turn into a flat sheet or a line. Range 254 and 255 stay at any distance; 255 grows more.</summary>
        private static void Spray(Shape into, ref Dice d, float3 at, float3 up, float3 face, float3 n, float size, Look look, float3 tint, float sun, float air, float sway, float range, bool bent)
        {
            float3 right = math.normalizesafe(math.cross(up, face), new float3(1, 0, 0));
            face = math.normalizesafe(math.cross(right, up), face);
            up = math.cross(face, right);
            float half = size * .5f, arch = bent ? size * (.09f + .06f * d.Next()) : 0, roll = bent ? size * .10f * d.Swing() : 0;
            bool flip = d.Next() < .5f;
            uint layer = (uint)(look.Set * Variants + (d.Next() < .5f ? 0 : 1)) << 16 | (uint)(range >= 254 ? range : math.round(range / .75f)) << 24, colour = Colour(tint, sway);
            if (into.Cut != null && into.Cut.Contains((int3)math.round(at))) return;
            int o = into.Points.Count, rows = bent ? 3 : 2;
            float under = 1 - .16f * math.saturate(-n.y + .1f);
            for (int i = 0; i < rows * 2; i++)
            {
                float a = i % 2 == 0 ? -half : half, k = (float)(i / 2) / (rows - 1), b = (k * 2 - 1) * half;
                float3 off = right * a + up * b + face * (arch * (1 - math.abs(k * 2 - 1) * 2) + roll * math.sign(a) * (k * 2 - 1));
                uint3 q = (uint3)math.clamp(math.round(off * 128) + 512, 0, 1023);
                into.Points.Add(new Vertex
                {
                    Place = at, Offset = q.x | q.y << 10 | q.z << 20, Light = Pack(math.normalize(n + off / size * .8f), sun * under, air * under),
                    Picture = (a < 0 != flip ? 0u : 255u) | (uint)math.round(k * 255) << 8 | layer, Colour = colour,
                });
            }
            for (int i = 0; i < rows - 1; i++, o += 2)
            {
                into.Faces.Add(o); into.Faces.Add(o + 1); into.Faces.Add(o + 3); into.Faces.Add(o + 3); into.Faces.Add(o + 2); into.Faces.Add(o);
            }
        }

        /// <summary>Round wood along a line. u runs round, v along, both in metres of bark.</summary>
        private static void Tube(Shape into, IList<float3> line, IList<float> thick, int sides, int layer, float3 tint, float sun, float air, uint seed, float roots, float swayTop)
        {
            float scale = layer == BarkLayer + 1 ? 2 : math.max(thick[0], thick[1]) > 1 ? .25f : sides == 9 && math.max(thick[1], thick[2]) > .2f ? .5f : 1;                                             // the scales of a spruce are small
            int rounds = Math.Max(1, (int)math.round(thick[0] * 6.283f / 1.1f * scale)), first = into.Points.Count;
            float along = 0;
            float3 across = math.normalizesafe(math.cross(math.normalize(line[1] - line[0]), new float3(.31f, .12f, .94f)), new float3(1, 0, 0));
            for (int i = 0; i < line.Count; i++)
            {
                if (i > 0) along += math.distance(line[i], line[i - 1]);
                float3 way = math.normalizesafe(line[Math.Min(i + 1, line.Count - 1)] - line[Math.Max(i - 1, 0)], new float3(0, 1, 0));
                across = math.normalizesafe(across - way * math.dot(across, way), across);
                float3 side = math.cross(way, across);
                float sway = swayTop * math.saturate(along / 6f);
                for (int k = 0; k <= sides; k++)
                {
                    float a = k * 6.28318f / sides, r = thick[i];
                    float3 n = across * math.cos(a) + side * math.sin(a);
                    float h = line[i].y - line[0].y - 1.1f;                                      // height over the soil
                    if (roots > 0)
                    {
                        float lobe = .5f + .5f * math.cos(a * (3 + seed % 3) + seed % 7);
                        r *= 1 + roots * (.45f + 1.5f * lobe * lobe) * math.exp(-math.max(h, 0) * 3.6f);
                        r *= 1 + .05f * math.sin(a * 2 + h * (thick[0] > 1 ? .25f : 1.3f) + seed % 5) + .03f * math.sin(a * 5 + h * 2.1f);
                        n = math.normalize(n + way * roots * 1.1f * lobe * math.exp(-math.max(h, 0) * 3.6f));
                    }
                    uint u = (uint)math.round((float)k / sides * rounds * 1024), v = (uint)math.round((along + (seed & 7)) * .9f * scale * 512) & 0x7fff;
                    into.Points.Add(new Vertex
                    {
                        Place = line[i] + (across * math.cos(a) + side * math.sin(a)) * r, Offset = u | v << 15 | 1u << 31, Light = Pack(n, sun, air * (roots > 0 ? math.lerp(.62f, 1, math.saturate(h + .3f)) : 1)),
                        Picture = (uint)layer << 16 | 255u << 24, Colour = Colour(tint, sway),
                    });
                }
            }
            int w = sides + 1;
            for (int i = 0; i < line.Count - 1; i++)
            {
                for (int k = 0; k < sides; k++)
                {
                    int o = first + i * w + k;
                    into.Faces.Add(o); into.Faces.Add(o + w); into.Faces.Add(o + 1); into.Faces.Add(o + 1); into.Faces.Add(o + w); into.Faces.Add(o + w + 1);
                }
            }
        }

        /// <summary>The trunk up to a thin end, which lies inside the leaves.</summary>
        private static void Trunk(Work w, Crown t, float end, float bend, float turn, int layer, float3 tint)
        {
            List<float3> line = new List<float3>();
            List<float> thick = new List<float>();
            float[] low = w.Coarse == 0 && w.Detail != null ? new[] { -1.1f, -.15f, .08f, .30f, .62f, 1.1f } : new[] { -1.1f, .08f, .62f };
            for (int i = 0; ; i++)
            {
                float h = i < low.Length ? low[i] : low[low.Length - 1] + (i - low.Length + 1) * (w.Coarse == 0 && w.Detail != null ? .95f : 2.2f);
                bool last = h >= end - .3f;
                if (last) h = Math.Max(end, .7f);
                line.Add(On_(t, h, bend, turn));
                thick.Add(Thick(t, h, end));
                if (last && i > 2) break;
            }
            line.Add(line[line.Count - 1] + new float3(0, thick[thick.Count - 1] * .5f, 0));
            thick.Add(.002f);
            Tube(w.Base, line, thick, w.Coarse == 0 ? t.Radius > 1 ? 28 : t.Radius > .4f ? 16 : w.Detail == null ? 7 : 11 : t.Radius > 1 ? 14 : 8 - 3 * w.Coarse + 1, layer, tint, t.Sun, t.Air, t.Seed, layer == BarkLayer + 1 ? .22f : .40f, .35f);
        }

        private static float Thick(Crown t, float h, float end)
        {
            return t.Radius * math.lerp(1, t.Tip, math.pow(math.saturate(h / Math.Max(end, 1)), 1.2f));
        }

        private static float3 On_(Crown t, float h, float bend, float turn)
        {
            float k = math.saturate(h / Math.Max(t.High, 2));
            return t.Foot + new float3(math.cos(turn) * bend * math.sin(k * 3.1f) + .05f * math.sin(h * 1.7f + turn) * k + t.Lean.x * k * k, h, math.sin(turn) * bend * math.sin(k * 3.1f) + .05f * math.cos(h * 1.4f + turn) * k + t.Lean.y * k * k);
        }

        private static void Branch(Work w, float3 a, float3 b, float3 bow, float r, Crown c, int bark, float3 tint, int sides)
        {
            int n = sides > 4 ? 5 : 4;
            float3[] line = new float3[n];
            float[] thick = new float[n];
            for (int i = 0; i < n; i++)
            {
                float k = i == 0 ? 0 : n == 5 ? .1f + .3f * (i - 1) : i == 1 ? .08f : i == 2 ? .5f : 1;
                line[i] = math.lerp(a, b, k) + bow * 4 * k * (1 - k);
                thick[i] = r * (1 - .93f * k) * (i == 0 ? .3f : 1);                // a limb starts thin inside the trunk, else the corners of its end stick out
            }
            Tube(w.Detail, line, thick, sides, bark, tint * .85f, c.Sun * .8f, c.Air * .8f, c.Seed, 0, .5f);
        }

        private static void Stems(Work w, Stem s)
        {
            Dice d = new Dice { State = s.Seed | 1 };
            Crown t = new Crown { Seed = s.Seed, Sun = s.Sun, Air = s.Air };
            for (int i = 0; i < 6; i++)
            {
                float a = i * 1.047f + d.Next(), lean = .12f + .22f * d.Next();
                float3 way = new float3(math.cos(a) * lean, 1, math.sin(a) * lean), foot = s.Foot + new float3(math.cos(a), 0, math.sin(a)) * .06f;
                Branch(w, foot - way * .3f, foot + way * s.Tall * (.50f + .2f * d.Next()), new float3(math.cos(a), 0, math.sin(a)) * .07f + d.Ball() * .04f, .013f + .008f * d.Next(), t, BarkLayer, new float3(.8f, .78f, .74f), 4);
            }
        }

        // ------------------------------------------------------------------------------------------------------------ meshes, on the main thread

        private static readonly VertexAttributeDescriptor[] Format =
        {
            new VertexAttributeDescriptor(VertexAttribute.Position, VertexAttributeFormat.Float32, 3),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord0, VertexAttributeFormat.UInt32, 4),
        };

        private static Mesh Make(Shape shape)
        {
            if (shape == null || shape.Faces.Count == 0) return null;
            Mesh mesh = new Mesh();
            MeshUpdateFlags quiet = MeshUpdateFlags.DontRecalculateBounds | MeshUpdateFlags.DontValidateIndices | MeshUpdateFlags.DontNotifyMeshUsers;
            mesh.SetVertexBufferParams(shape.Points.Count, Format);
            mesh.SetVertexBufferData(shape.Points, 0, 0, shape.Points.Count, 0, quiet);
            mesh.SetIndexBufferParams(shape.Faces.Count, IndexFormat.UInt32);
            mesh.SetIndexBufferData(shape.Faces, 0, 0, shape.Faces.Count, quiet);
            mesh.subMeshCount = 1;
            mesh.SetSubMesh(0, new SubMeshDescriptor(0, shape.Faces.Count) { bounds = shape.Bounds, vertexCount = shape.Points.Count }, quiet);
            mesh.bounds = shape.Bounds;
            mesh.UploadMeshData(true);
            return mesh;
        }

        private static void Measure(Shape shape)
        {
            float3 low = float.MaxValue, high = float.MinValue;
            foreach (Vertex v in shape.Points) { low = math.min(low, v.Place); high = math.max(high, v.Place); }
            shape.Bounds.SetMinMax(low - 1.6f, high + 1.6f);
        }

        private static void Upload()
        {
            double start = Clock.Elapsed.TotalMilliseconds;
            while (Clock.Elapsed.TotalMilliseconds - start < 2.0)
            {
                Work w;
                lock (ready)
                {
                    if (ready.Count == 0) break;
                    w = ready.Dequeue();
                }
                if (w.Fault != null) throw new InvalidOperationException("piece " + w.At, w.Fault);
                WorkMs += w.Ms;
                Piece p;
                if (pieces.TryGetValue(w.At, out p))
                {
                    p.Busy = false;
                    Free(p);
                    p.Base = Make(w.Base);
                    p.Detail = Make(w.Detail);
                    p.Fine = w.Fine;
                    p.Coarse = w.Coarse;
                    p.Partial = w.Partial && p.Tries < 6;
                    p.Again = Time.unscaledTime + (1 << p.Tries);
                    Built++;
                    if (p.Base == null && p.Detail == null && w.Version == p.Version)
                    {
                        pieces.Remove(w.At);
                        dirty.Remove(w.At);
                    }
                    else
                    {
                        p.Body = new GameObject("tree piece") { layer = 8 };
                        p.Body.transform.SetParent(root.transform, false);
                        p.Body.transform.localPosition = new Vector3(w.At.x, w.At.y, w.At.z);
                        Show(p.Body, p.Base);
                        if (p.Detail != null)
                        {
                            GameObject more = new GameObject("near") { layer = 8 };
                            more.transform.SetParent(p.Body.transform, false);
                            Show(more, p.Detail);
                        }
                    }
                }
                w.Base = w.Detail = null;
                spare.Push(w);
            }
            UploadMs += Clock.Elapsed.TotalMilliseconds - start;
        }

        private static void Show(GameObject body, Mesh mesh)
        {
            if (mesh == null) return;
            body.AddComponent<MeshFilter>().sharedMesh = mesh;
            MeshRenderer r = body.AddComponent<MeshRenderer>();
            r.sharedMaterial = material;
            r.shadowCastingMode = ShadowCastingMode.On;
            r.motionVectorGenerationMode = MotionVectorGenerationMode.Camera;
        }

        private static readonly List<int3> gone = new List<int3>();

        /// <summary>A few times a second: pieces the game no longer shows go, near ones get their detail, far ones lose it.</summary>
        private static void Scan()
        {
            if (Time.unscaledTime < nextScan) return;
            nextScan = Time.unscaledTime + .2f;
            HideBerries();
            Camera eye = PlayerCamera.GetCamera(SeatIndex.Primary);
            if (eye == null) return;
            float3 at = FloatingOrigin.FakeToReal(eye.transform.position);
            World.WorldNativeReadCopy world = GameManager.WorldContext.World.GetNativeReadData();
            gone.Clear();
            foreach (KeyValuePair<int3, Piece> pair in pieces)
            {
                float d = Distance(pair.Key, at);
                Piece p = pair.Value;
                if (!p.Busy && !world.IsMeshAreaResident(pair.Key)) gone.Add(pair.Key);
                else if (p.Partial && !p.Busy && Time.unscaledTime > p.Again)                    // a crown reached into blocks that were not there yet
                {
                    p.Partial = false;
                    p.Tries++;
                    dirty.Add(pair.Key);
                }
                else if (!p.Busy && (d < Near && !p.Fine || Grade(d) < p.Coarse || Grade(d - 30) > p.Coarse)) dirty.Add(pair.Key);
                else if (d > Far && p.Detail != null)
                {
                    Transform more = p.Body.transform.childCount > 0 ? p.Body.transform.GetChild(0) : null;
                    if (more != null) UnityEngine.Object.Destroy(more.gameObject);
                    UnityEngine.Object.Destroy(p.Detail);
                    p.Detail = null;
                    p.Fine = false;
                }
            }
            foreach (int3 key in gone)
            {
                Free(pieces[key]);
                pieces.Remove(key);
                dirty.Remove(key);
            }
        }

        // ------------------------------------------------------------------------------------------------------------ models the game itself draws: berry bushes and falling trees

        private static readonly Type BlockRenderer = typeof(WorldRenderer.MeshedBlockListRenderer);
        private static readonly Dictionary<WorldRenderer.MeshedBlockListRenderer, Mesh> hidden = new Dictionary<WorldRenderer.MeshedBlockListRenderer, Mesh>();
        private static Mesh nothing;

        private static Mesh Nothing()
        {
            if (nothing == null)
            {
                nothing = new Mesh { vertices = new Vector3[3], normals = new Vector3[3], tangents = new Vector4[3], uv = new Vector2[3], colors32 = new Color32[3], triangles = new[] { 0, 1, 2 } };
            }
            return nothing;
        }

        private static void SetMesh(WorldRenderer.MeshedBlockListRenderer renderer, Mesh mesh)
        {
            const BindingFlags any = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
            BlockRenderer.GetProperty("Mesh", any).SetValue(renderer, mesh, null);
            ((System.Collections.IDictionary)BlockRenderer.GetField("visibilityDataByMatrix", any).GetValue(renderer)).Clear();     // bounds of the old mesh
        }

        private static void HideBerries()
        {
            foreach (string name in new[] { "berrybush", "berrybushnpc" })
            {
                ItemTypes.ItemType type;
                WorldRenderer.MeshedBlockListRenderer renderer;
                if (roles == null || !ItemTypes.TryGetType(name, out type) || type.Mesh == null || !WorldRenderer.TryGetMesh(type, out renderer) || renderer == null || renderer.Mesh == Nothing()) continue;
                hidden[renderer] = renderer.Mesh;
                SetMesh(renderer, Nothing());
            }
        }

        /// <summary>Gives the game back the models of berry bushes and falling trees.</summary>
        private static void Stock()
        {
            foreach (KeyValuePair<WorldRenderer.MeshedBlockListRenderer, Mesh> pair in hidden) if (pair.Value != null) SetMesh(pair.Key, pair.Value);
            hidden.Clear();
            foreach (KeyValuePair<object, MeshTypeSettings> pair in fallers) ListSettings.SetValue(pair.Key, pair.Value);
            fallers.Clear();
            fallKinds.Clear();
            foreach (KeyValuePair<ItemTypes.ItemType, byte> pair in bits) pair.Key.OnHitParticleEffectCount = pair.Value;
            bits.Clear();
        }

        private static readonly FieldInfo Lists = typeof(ControlledMeshes).GetField("meshInstances", Hidden);
        private static readonly Type ListType = typeof(ControlledMeshes).GetNestedType("MeshTypeInstancesList", BindingFlags.NonPublic);
        private static readonly FieldInfo ListSettings = ListType.GetField("usedMeshSettings", Hidden), ListItems = ListType.GetField("instancesByID", Hidden);
        private static readonly Dictionary<object, MeshTypeSettings> fallers = new Dictionary<object, MeshTypeSettings>();
        private static readonly Dictionary<ushort, string> fallKinds = new Dictionary<ushort, string>();
        private static readonly Dictionary<string, Mesh> fallMeshes = new Dictionary<string, Mesh>();

        /// <summary>The server lets a model made of cubes fall where a forester cut a tree; ours falls in its place.</summary>
        private static void Fall()
        {
            foreach (object list in (System.Collections.IEnumerable)Lists.GetValue(null))
            {
                if (list == null) continue;
                Pipliz.Collections.SortedList<int, MeshInstance> items = (Pipliz.Collections.SortedList<int, MeshInstance>)ListItems.GetValue(list);
                if (items.Count == 0) continue;
                MeshTypeSettings settings = (MeshTypeSettings)ListSettings.GetValue(list);
                string kind;
                if (!fallKinds.TryGetValue(settings.type.index, out kind)) fallKinds[settings.type.index] = kind = KindOf(settings);
                if (kind == null) continue;
                Mesh mesh;
                if (!fallMeshes.TryGetValue(kind, out mesh)) fallMeshes[kind] = mesh = Lone(kind);
                if (settings.mesh != Nothing())
                {
                    fallers[list] = settings;
                    settings.mesh = Nothing();
                    ListSettings.SetValue(list, settings);
                }
                for (int i = 0; i < items.Count; i++)
                {
                    MeshInstance one = items.GetValueAtIndex(i);
                    Graphics.DrawMesh(mesh, Matrix4x4.TRS(FloatingOrigin.RealToFake(one.position), one.rotation, Vector3.one), material, 8, null, 0, null, ShadowCastingMode.On, true);
                }
            }
        }

        /// <summary>Kind of leaves of a server model, known by its file; null for everything that is no tree.</summary>
        private static string KindOf(MeshTypeSettings settings)
        {
            byte[] sent;
            string folder = "gamedata/mods/AmbryColonists/meshes/trees";
            if (!Directory.Exists(folder) || !GameManager.WorldContext.Files.TryGetData<byte[]>(settings.meshFileID, out sent)) return null;
            foreach (string file in Directory.GetFiles(folder, "*.ply"))
            {
                if (new FileInfo(file).Length != sent.Length) continue;
                byte[] own = File.ReadAllBytes(file);
                int i = 0;
                while (i < own.Length && own[i] == sent[i]) i++;
                if (i == own.Length) return Path.GetFileNameWithoutExtension(file);
            }
            return null;
        }

        /// <summary>The tree a forester plants (four logs, a ring of leaves and a tip), its foot at zero.</summary>
        private static Mesh Lone(string kind)
        {
            ItemTypes.ItemType leaf;
            if (!ItemTypes.TryGetType(kind, out leaf)) return Nothing();
            Work w = new Work { Base = new Shape() };
            w.Detail = w.Base;                                                                   // one mesh is enough here
            Crown t = new Crown { Foot = 0, Low = 2.5f, High = 5, Logs = 4, Radius = .22f, Seed = 77, Type = leaf.ItemIndex, Sun = .9f, Air = .9f };
            for (int i = 0; i < 8; i++) t.Reach[i] = 1.7f;
            w.Crowns.Add(t);
            Grow(w);
            Measure(w.Base);
            return Make(w.Base);
        }
    }
}
