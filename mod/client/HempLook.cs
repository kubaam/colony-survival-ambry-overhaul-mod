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
    /// Files come from render/hempreal.py: one gzipped "type name".level.mesh for each plant, stage and level of detail and three sheets in the folder below.
    /// </summary>
    public sealed class HempLook
    {
        private const string Folder = "gamedata/mods/AmbryColonists/client/hemp";
        private const BindingFlags Hidden = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

        private static readonly Type Renderer = typeof(WorldRenderer.MeshedBlockListRenderer);
        private static readonly FieldInfo ChunksOf = Renderer.GetField("chunks", Hidden);
        private static readonly string[] Levels = { "low", "mid", "full" };
        /// <summary>Corners of hemp triangles in the loaded world: past this many the picture stutters, whatever the game allows.</summary>
        private const long MostIndices = 24000000;

        /// <summary>For every plant its meshes from the plainest to the finest; missing ones are null.</summary>
        private readonly Dictionary<string, Mesh[]> meshes = new Dictionary<string, Mesh[]>();
        private readonly Queue<string> unread = new Queue<string>();
        private readonly Texture2DArray[] sheets = new Texture2DArray[4];
        private Material material;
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
            if (material == null || basis != current)                                        // the game rebuilds its materials when the texture quality changes
            {
                basis = current;
                material = new Material(current);
                material.SetTexture("_MainTex", sheets[0]);
                material.SetTexture("_BumpMap", sheets[1]);
                material.SetTexture("_SpecialMap1", sheets[2]);
                material.SetTexture("_SpecialMap2", sheets[3]);
            }
            int swapped = 0, level = LevelNow();
            foreach (KeyValuePair<string, Mesh[]> plant in meshes)
            {
                ItemTypes.ItemType type;
                WorldRenderer.MeshedBlockListRenderer renderer;
                if (!ItemTypes.TryGetType(plant.Key, out type) || type.Mesh == null || !WorldRenderer.TryGetMesh(type, out renderer) || renderer == null)
                {
                    continue;
                }
                Mesh mesh = Pick(plant.Value, level);
                if (renderer.Mesh != mesh || renderer.Material != material)
                {
                    Renderer.GetProperty("Mesh", Hidden).SetValue(renderer, mesh, null);
                    Renderer.GetProperty("Material", Hidden).SetValue(renderer, material, null);
                    Renderer.GetProperty("MeshUV2", Hidden).SetValue(renderer, Rendering.CompressUV(new int4(0, 0, 0, 0)), null);   // the only layer of the sheets
                    ((System.Collections.IDictionary)Renderer.GetField("visibilityDataByMatrix", Hidden).GetValue(renderer)).Clear();   // bounds of the old mesh
                }
                swapped++;
            }
            State = "hemp " + swapped + " of " + meshes.Count + " plants detailed, level " + Levels[level] + (unread.Count > 0 ? ", " + unread.Count + " to read" : "");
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

        /// <summary>The finest level at which all loaded plants fit into half of the corners the game draws in a frame; it hides whole chunks beyond that.</summary>
        private int LevelNow()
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
            long[] total = new long[Levels.Length];
            foreach (KeyValuePair<string, Mesh[]> plant in meshes)
            {
                ItemTypes.ItemType type;
                WorldRenderer.MeshedBlockListRenderer renderer;
                if (!ItemTypes.TryGetType(plant.Key, out type) || type.Mesh == null || !WorldRenderer.TryGetMesh(type, out renderer) || renderer == null)
                {
                    continue;
                }
                long count = Count(renderer);
                for (int i = 0; i < total.Length; i++)
                {
                    total[i] += count * Pick(plant.Value, i).GetIndexCount(0);
                }
            }
            int level = Levels.Length - 1;
            while (level > 0 && total[level] > allowed)
            {
                level--;
            }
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
            string[] names = { "albedo", "normal", "hss" };
            for (int i = 0; i < names.Length; i++)
            {
                string path = Path.Combine(Folder, "sheet_" + names[i] + ".png");
                Texture2D picture = new Texture2D(2, 2, TextureFormat.RGBA32, false, i > 0);
                if (!File.Exists(path) || !picture.LoadImage(File.ReadAllBytes(path)))
                {
                    State = "hemp: cannot read " + path;
                    return;
                }
                sheets[i] = Layer(picture.width, picture.height, picture.GetPixels32(), i > 0);
                UnityEngine.Object.Destroy(picture);
            }
            sheets[3] = Layer(4, 4, new Color32[16], true);                                  // nothing glows, nothing takes the block tint
            foreach (string level in Levels)
            {
                foreach (string path in Directory.GetFiles(Folder, "*." + level + ".mesh"))
                {
                    unread.Enqueue(path);
                }
            }
            State = "hemp: " + unread.Count + " meshes found";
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
