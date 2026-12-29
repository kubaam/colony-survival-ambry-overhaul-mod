using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using Pipliz.Collections.Native;
using Pipliz.UI.SettingsMenu;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace AmbryVisuals
{
    /// <summary>
    /// Detailed hemp. The game's importer gives every face its own normal, stops at 65,000 corners and shrinks textures to 256 px,
    /// so the server sends plain plants. Here their renderers get a smooth mesh and a material with its own 2K sheet instead.
    /// Files come from render/hempreal.py and render/hempstation.py: one gzipped "type name".level.mesh for each plant, station and level of detail
    /// and the sheets of plants (sheet_*.png) and stations (station_*.png) in the folder below.
    /// </summary>
    public sealed class HempLook
    {
        private const string Folder = "gamedata/mods/AmbryColonists/client/hemp";
        private const BindingFlags Hidden = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

        private static readonly Type Renderer = typeof(WorldRenderer.MeshedBlockListRenderer);
        private static readonly FieldInfo ChunksOf = Renderer.GetField("chunks", Hidden);
        private static readonly string[] Levels = { "low", "mid", "full" };
        private static readonly string[] Stations = { "ambryhempworkshop", "ambrygrowbox" };
        /// <summary>A placed station has the type of its rotation. The game turns every block by a matrix of its own, so all four use one mesh.</summary>
        private static readonly string[] Rotations = { "", "x+", "x-", "z+", "z-" };
        /// <summary>Corners of hemp triangles in the loaded world: past this many the picture stutters, whatever the game allows.</summary>
        private const long MostIndices = 24000000;

        /// <summary>Sheets of one kind of model and the game's material that shows them.</summary>
        private sealed class Look
        {
            public readonly Texture2DArray[] Sheets = new Texture2DArray[4];
            public Material Material;
        }

        /// <summary>For every plant and station its meshes from the plainest to the finest; missing ones are null.</summary>
        private readonly Dictionary<string, Mesh[]> meshes = new Dictionary<string, Mesh[]>();
        private readonly Queue<string> unread = new Queue<string>();
        private readonly Look plants = new Look(), stations = new Look();
        private Material basis;
        private float nextLook;
        private bool loaded;

        public string State { get; private set; }

        public HempLook()
        {
            State = "hemp not loaded";
        }

        /// <summary>Call every frame outside a world: reads one file a turn, so the first world already shows the detailed models.</summary>
        public void Preload()
        {
            if (!loaded)
            {
                loaded = true;
                Load();
            }
            else if (unread.Count > 0)                                                       // all at once would freeze the game for seconds
            {
                string path = unread.Dequeue();
                string[] parts = Path.GetFileNameWithoutExtension(path).Split('.');
                Mesh[] levels;
                if (!meshes.TryGetValue(parts[0], out levels))
                {
                    meshes[parts[0]] = levels = new Mesh[Levels.Length];
                }
                levels[Array.IndexOf(Levels, parts[1])] = Read(path);
            }
        }

        /// <summary>Call every frame while the player is in a world; it looks once a second.</summary>
        public void Update()
        {
            Preload();                                                                       // whatever the menu left over
            if (Time.unscaledTime < nextLook)
            {
                return;
            }
            nextLook = Time.unscaledTime + (unread.Count > 0 ? .1f : 1f);
            if (meshes.Count == 0)
            {
                return;
            }
            Material current = WorldRenderer.GetMeshMaterial(true, false, false);
            if (plants.Material == null || basis != current)                                 // the game rebuilds its materials when the texture quality changes
            {
                basis = current;
                Dress(plants, current);
                Dress(stations, current);
            }
            int swapped = 0, level, stationLevel;
            LevelsNow(out level, out stationLevel);
            foreach (KeyValuePair<string, Mesh[]> model in meshes)
            {
                Look look = LookOf(model.Key);
                Mesh mesh = Pick(model.Value, look == plants ? level : stationLevel);
                Material material = look.Material;
                bool found = false;
                foreach (WorldRenderer.MeshedBlockListRenderer renderer in RenderersOf(model.Key))
                {
                    found = true;
                    if (renderer.Mesh == mesh && renderer.Material == material)
                    {
                        continue;
                    }
                    Renderer.GetProperty("Mesh", Hidden).SetValue(renderer, mesh, null);
                    Renderer.GetProperty("Material", Hidden).SetValue(renderer, material, null);
                    Renderer.GetProperty("MeshUV2", Hidden).SetValue(renderer, Rendering.CompressUV(new int4(0, 0, 0, 0)), null);   // the only layer of the sheets
                    ((System.Collections.IDictionary)Renderer.GetField("visibilityDataByMatrix", Hidden).GetValue(renderer)).Clear();   // bounds of the old mesh
                }
                if (found)
                {
                    swapped++;
                }
            }
            State = "hemp " + swapped + " of " + meshes.Count + " models detailed, plants " + Levels[level] + ", stations " + Levels[stationLevel] + (unread.Count > 0 ? ", " + unread.Count + " to read" : "");
        }

        private static void Dress(Look look, Material basis)
        {
            look.Material = new Material(basis);
            look.Material.SetTexture("_MainTex", look.Sheets[0]);
            look.Material.SetTexture("_BumpMap", look.Sheets[1]);
            look.Material.SetTexture("_SpecialMap1", look.Sheets[2]);
            look.Material.SetTexture("_SpecialMap2", look.Sheets[3]);
        }

        private Look LookOf(string name)
        {
            return Array.IndexOf(Stations, name) < 0 ? plants : stations;
        }

        /// <summary>The game's renderers of a model, each once: the rotations of a station usually share one.</summary>
        private static HashSet<WorldRenderer.MeshedBlockListRenderer> RenderersOf(string name)
        {
            HashSet<WorldRenderer.MeshedBlockListRenderer> found = new HashSet<WorldRenderer.MeshedBlockListRenderer>();
            for (int i = 0; i < (Array.IndexOf(Stations, name) < 0 ? 1 : Rotations.Length); i++)
            {
                ItemTypes.ItemType type;
                WorldRenderer.MeshedBlockListRenderer renderer;
                if (ItemTypes.TryGetType(name + Rotations[i], out type) && type.Mesh != null && WorldRenderer.TryGetMesh(type, out renderer) && renderer != null)
                {
                    found.Add(renderer);
                }
            }
            return found;
        }

        /// <summary>The finest mesh not above `level` that has been read.</summary>
        private static Mesh Pick(Mesh[] levels, int level)
        {
            while (level > 0 && levels[level] == null)
            {
                level--;
            }
            return levels[level];
        }

        /// <summary>
        /// The finest levels at which all loaded models fit into half of the corners the game draws in a frame; it hides whole chunks beyond that.
        /// Plants choose first. Stations get what the plants leave, at least a quarter, so that a row of workshops never makes the fields plain.
        /// </summary>
        private void LevelsNow(out int plantLevel, out int stationLevel)
        {
            long allowed = 10000000;
            switch ((SettingsVideo.EDetailCount)SavedVariables.Get.DetailRenderIndex)
            {
                case SettingsVideo.EDetailCount.Maximum: allowed = 100000000; break;
                case SettingsVideo.EDetailCount.High: allowed = 5000000; break;
                case SettingsVideo.EDetailCount.Medium: allowed = 2500000; break;
                case SettingsVideo.EDetailCount.Low: allowed = 1250000; break;
            }
            allowed = System.Math.Min(allowed / 2, MostIndices);
            long used;
            plantLevel = Finest(plants, allowed, out used);
            stationLevel = Finest(stations, System.Math.Max(allowed - used, allowed / 4), out used);
        }

        /// <summary>The finest level of one kind of model within `allowed` corners, and the corners it takes.</summary>
        private int Finest(Look look, long allowed, out long used)
        {
            long[] total = new long[Levels.Length];
            foreach (KeyValuePair<string, Mesh[]> model in meshes)
            {
                if (LookOf(model.Key) != look)
                {
                    continue;
                }
                foreach (WorldRenderer.MeshedBlockListRenderer renderer in RenderersOf(model.Key))
                {
                    long count = Count(renderer);
                    for (int i = 0; i < total.Length; i++)
                    {
                        total[i] += count * Pick(model.Value, i).GetIndexCount(0);
                    }
                }
            }
            int level = Levels.Length - 1;
            while (level > 0 && total[level] > allowed)
            {
                level--;
            }
            used = total[level];
            return level;
        }

        private static long Count(WorldRenderer.MeshedBlockListRenderer renderer)
        {
            var chunks = (UnsafeNativeDictionary<Pipliz.Vector3Int, WorldRenderer.MeshedBlockListRenderer.ChunkData, Pipliz.Vector3Int, UnsafePersistentAllocator>)ChunksOf.GetValue(renderer);
            long count = 0;
            var each = chunks.GetEnumerator();
            while (each.MoveNext())
            {
                var data = each.Current.value.Data;
                for (int i = 0; i < data.Count; i++)
                {
                    count += data[i].Instances.Count;
                }
            }
            return count;
        }

        private void Load()
        {
            if (!Directory.Exists(Folder))
            {
                State = "hemp: no folder " + Folder;
                return;
            }
            bool plantsDyed = Dye(plants, "sheet_"), stationsDyed = Dye(stations, "station_");
            foreach (string level in Levels)
            {
                foreach (string path in Directory.GetFiles(Folder, "*." + level + ".mesh"))
                {
                    if (LookOf(Path.GetFileName(path).Split('.')[0]) == plants ? plantsDyed : stationsDyed)
                    {
                        unread.Enqueue(path);
                    }
                }
            }
            State = (plantsDyed && stationsDyed ? "hemp: " : State + ", ") + unread.Count + " meshes found";
        }

        /// <summary>Reads the sheets of one kind; the last one, light in red, is optional.</summary>
        private bool Dye(Look look, string prefix)
        {
            string[] names = { "albedo", "normal", "hss", "glow" };
            for (int i = 0; i < names.Length; i++)
            {
                string path = Path.Combine(Folder, prefix + names[i] + ".png");
                if (i == 3 && !File.Exists(path))
                {
                    look.Sheets[i] = Layer(1, 1, new[] { new Color32(0, 255, 255, 255) }, true);         // as the game's neutral.png: no light, vertex colours count
                    continue;
                }
                Texture2D picture = new Texture2D(2, 2, TextureFormat.RGBA32, false, i > 0);
                if (!File.Exists(path) || !picture.LoadImage(File.ReadAllBytes(path)))
                {
                    State = "hemp: cannot read " + path;
                    return false;
                }
                look.Sheets[i] = Layer(picture.width, picture.height, picture.GetPixels32(), i > 0);
                UnityEngine.Object.Destroy(picture);
            }
            return true;
        }

        private static Texture2DArray Layer(int width, int height, Color32[] pixels, bool linear)
        {
            Texture2DArray array = new Texture2DArray(width, height, 1, TextureFormat.RGBA32, true, linear);
            array.anisoLevel = 16;
            array.filterMode = FilterMode.Trilinear;
            array.SetPixels32(pixels, 0, 0);
            array.Apply(true, true);
            return array;
        }

        /// <summary>Gzip of: "AMSH", corner count, triangle count, then positions, normals, texture coordinates, colours and triangles.</summary>
        private static Mesh Read(string path)
        {
            using (FileStream file = File.OpenRead(path))
            using (GZipStream packed = new GZipStream(file, CompressionMode.Decompress))
            using (BinaryReader reader = new BinaryReader(packed))
            {
                if (new string(reader.ReadChars(4)) != "AMSH")
                {
                    throw new InvalidDataException(path + " is not a hemp mesh");
                }
                int corners = reader.ReadInt32(), triangles = reader.ReadInt32();
                if (corners < 3 || corners > 2000000 || triangles < 1 || triangles > 4000000)
                {
                    throw new InvalidDataException(path + " has " + corners + " corners and " + triangles + " triangles");
                }
                Vector3[] positions = new Vector3[corners], normals = new Vector3[corners];
                Vector2[] coordinates = new Vector2[corners];
                Color32[] colours = new Color32[corners];
                int[] indices = new int[triangles * 3];
                for (int i = 0; i < corners; i++) positions[i] = new Vector3(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle());
                for (int i = 0; i < corners; i++) normals[i] = new Vector3(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle());
                for (int i = 0; i < corners; i++) coordinates[i] = new Vector2(reader.ReadSingle(), reader.ReadSingle());
                for (int i = 0; i < corners; i++) colours[i] = new Color32(reader.ReadByte(), reader.ReadByte(), reader.ReadByte(), reader.ReadByte());
                for (int i = 0; i < indices.Length; i++)
                {
                    indices[i] = reader.ReadInt32();
                    if (indices[i] < 0 || indices[i] >= corners)
                    {
                        throw new InvalidDataException(path + " points at corner " + indices[i]);
                    }
                }
                Mesh mesh = new Mesh();
                mesh.name = Path.GetFileNameWithoutExtension(path);
                mesh.indexFormat = IndexFormat.UInt32;
                mesh.SetVertices(positions);
                mesh.SetNormals(normals);
                mesh.SetUVs(0, coordinates);
                mesh.SetColors(colours);
                mesh.SetTriangles(indices, 0, true);
                mesh.RecalculateTangents();
                mesh.UploadMeshData(true);
                return mesh;
            }
        }
    }
}
