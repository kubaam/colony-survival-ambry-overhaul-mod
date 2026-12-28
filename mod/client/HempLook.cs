using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;

namespace AmbryVisuals
{
    /// <summary>
    /// Detailed hemp. The game's importer gives every face its own normal, stops at 65,000 corners and shrinks textures to 256 px,
    /// so the server sends plain plants. Here their renderers get a smooth mesh and a material with its own 2K sheet instead.
    /// Files come from render/hempreal.py: one gzipped "type name".mesh per plant and stage and three sheets in the folder below.
    /// </summary>
    public sealed class HempLook
    {
        private const string Folder = "gamedata/mods/AmbryColonists/client/hemp";
        private const BindingFlags Hidden = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

        private static readonly Type Renderer = typeof(WorldRenderer.MeshedBlockListRenderer);
        private readonly Dictionary<string, Mesh> meshes = new Dictionary<string, Mesh>();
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

        /// <summary>Call every frame while the player is in a world; it looks once a second.</summary>
        public void Update()
        {
            if (Time.unscaledTime < nextLook)
            {
                return;
            }
            nextLook = Time.unscaledTime + (unread.Count > 0 ? .1f : 1f);
            if (!loaded)
            {
                loaded = true;
                Load();
            }
            if (unread.Count > 0)                                                            // one plant a turn: twenty at once would freeze the game for seconds
            {
                string path = unread.Dequeue();
                meshes[Path.GetFileNameWithoutExtension(path)] = Read(path);
            }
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
            int swapped = 0;
            foreach (KeyValuePair<string, Mesh> plant in meshes)
            {
                ItemTypes.ItemType type;
                WorldRenderer.MeshedBlockListRenderer renderer;
                if (!ItemTypes.TryGetType(plant.Key, out type) || type.Mesh == null || !WorldRenderer.TryGetMesh(type, out renderer) || renderer == null)
                {
                    continue;
                }
                if (renderer.Mesh != plant.Value || renderer.Material != material)
                {
                    Renderer.GetProperty("Mesh", Hidden).SetValue(renderer, plant.Value, null);
                    Renderer.GetProperty("Material", Hidden).SetValue(renderer, material, null);
                    Renderer.GetProperty("MeshUV2", Hidden).SetValue(renderer, Rendering.CompressUV(new int4(0, 0, 0, 0)), null);   // the only layer of the sheets
                    ((System.Collections.IDictionary)Renderer.GetField("visibilityDataByMatrix", Hidden).GetValue(renderer)).Clear();   // bounds of the old mesh
                }
                swapped++;
            }
            State = "hemp " + swapped + " of " + meshes.Count + " plants detailed" + (unread.Count > 0 ? ", " + unread.Count + " to read" : "");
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
            foreach (string path in Directory.GetFiles(Folder, "*.mesh"))
            {
                unread.Enqueue(path);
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
