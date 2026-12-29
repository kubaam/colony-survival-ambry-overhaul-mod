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
    /// Detailed hemp and town. The game's importer gives every face its own normal, stops at 65,000 corners and shrinks textures to 256 px,
    /// so the server sends plain models. Here their renderers get a smooth mesh and a material with its own 2K sheet instead.
    /// Files come from render/hempreal.py, render/hempstation.py and render/town.py: one gzipped "type name".level.mesh for each model and level of detail
    /// and the sheets of plants (sheet_*.png), stations (station_*.png) and the town (town_*.png) in the folders below.
    /// </summary>
    public sealed class HempLook
    {
        private const string Folder = "gamedata/mods/AmbryColonists/client/hemp", TownFolder = "gamedata/mods/AmbryColonists/client/town";
        private const BindingFlags Hidden = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

        private static readonly Type Renderer = typeof(WorldRenderer.MeshedBlockListRenderer);
        private static readonly FieldInfo ChunksOf = Renderer.GetField("chunks", Hidden);
        private static readonly string[] Levels = { "low", "mid", "full" };
        private static readonly string[] Stations = { "ambryhempworkshop", "ambrygrowbox" };
        /// <summary>A placed station has the type of its rotation. The game turns every block by a matrix of its own, so all four use one mesh.</summary>
        private static readonly string[] Rotations = { "", "x+", "x-", "z+", "z-" };
        /// <summary>Types of the town that wear the model of another one.</summary>
        private static readonly Dictionary<string, string[]> Alike = new Dictionary<string, string[]>
        {
            { "guardbownightjob", new[] { "guardbownightjob", "guardbowdayjob" } },
            { "rooftiledinsidecorner", new[] { "rooftiledinsidecornera", "rooftiledinsidecornerb" } },
            { "rooftiledoutsidecorner", new[] { "rooftiledoutsidecornera", "rooftiledoutsidecornerb" } },
            { "rooftiledv90", new[] { "rooftiledv90a", "rooftiledv90b" } },
            { "rooftiledv", new[] { "rooftiledvfront", "rooftiledvback" } },
            { "torchx+", new[] { "torchx+", "torchx-", "torchz+", "torchz-" } }
        };
        /// <summary>The town shows a full model only while one of its kind stands this near, in metres; beds are many and mostly behind walls.</summary>
        private const float Near = 12f, NearBed = 3f, NearRoof = 10f, Leave = 2f;
        /// <summary>Corners of hemp triangles in the loaded world: past this many the picture stutters, whatever the game allows.</summary>
        private const long MostIndices = 24000000;

        /// <summary>Sheets of one kind of model and the game's material that shows them.</summary>
        private sealed class Look
        {
            public readonly Texture2DArray[] Sheets = new Texture2DArray[4];
            public Material Material;
        }

        /// <summary>What a renderer of the town showed before, for the way back.</summary>
        private sealed class Before
        {
            public Mesh Mesh;
            public Vector2 Layer;
            public Pipliz.Vector3Int? Below;
        }

        /// <summary>For every plant and station its meshes from the plainest to the finest; missing ones are null.</summary>
        private readonly Dictionary<string, Mesh[]> meshes = new Dictionary<string, Mesh[]>();
        private readonly Dictionary<string, Mesh[]> townMeshes = new Dictionary<string, Mesh[]>();
        private readonly Queue<string> unread = new Queue<string>();
        private readonly Look plants = new Look(), stations = new Look(), town = new Look();
        private readonly Dictionary<WorldRenderer.MeshedBlockListRenderer, Before> before = new Dictionary<WorldRenderer.MeshedBlockListRenderer, Before>();
        private readonly HashSet<string> close = new HashSet<string>();
        private Material basis, townBasis;
        private string townState = "town not loaded", townError;
        private float nextLook;
        private bool loaded;

        private string hempState = "hemp not loaded";

        /// <summary>Why the town went back to its old models, or null.</summary>
        public string TownError { get { return townError; } }

        public string State { get { return hempState + ", " + (townError == null ? townState : "town off: " + townError); } }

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
                if (Path.GetFileName(Path.GetDirectoryName(path)) != Path.GetFileName(TownFolder))
                {
                    Add(meshes, path);
                    return;
                }
                try
                {
                    Add(townMeshes, path);
                }
                catch (Exception exception)                                                  // the town must not take the hemp with it
                {
                    EndTown(exception);
                }
            }
        }

        private static void Add(Dictionary<string, Mesh[]> models, string path)
        {
            string[] parts = Path.GetFileNameWithoutExtension(path).Split('.');
            Mesh[] levels;
            if (!models.TryGetValue(parts[0], out levels))
            {
                models[parts[0]] = levels = new Mesh[Levels.Length];
            }
            levels[Array.IndexOf(Levels, parts[1])] = Read(path);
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
            if (townError == null && townMeshes.Count > 0)
            {
                try
                {
                    ShowTown();
                }
                catch (Exception exception)
                {
                    EndTown(exception);
                }
            }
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
                foreach (WorldRenderer.MeshedBlockListRenderer renderer in RenderersOf(model.Key, RotationsOf(model.Key)))
                {
                    found = true;
                    if (renderer.Mesh == mesh && renderer.Material == material)
                    {
                        continue;
                    }
                    Dress(renderer, mesh, material, Rendering.CompressUV(new int4(0, 0, 0, 0)));  // the only layer of the sheets
                }
                if (found)
                {
                    swapped++;
                }
            }
            hempState = "hemp " + swapped + " of " + meshes.Count + " models detailed, plants " + Levels[level] + ", stations " + Levels[stationLevel] + (unread.Count > 0 ? ", " + unread.Count + " to read" : "");
        }

        private static void Dress(WorldRenderer.MeshedBlockListRenderer renderer, Mesh mesh, Material material, Vector2 layer)
        {
            Renderer.GetProperty("Mesh", Hidden).SetValue(renderer, mesh, null);
            Renderer.GetProperty("Material", Hidden).SetValue(renderer, material, null);
            Renderer.GetProperty("MeshUV2", Hidden).SetValue(renderer, layer, null);
            ((System.Collections.IDictionary)Renderer.GetField("visibilityDataByMatrix", Hidden).GetValue(renderer)).Clear();   // bounds of the old mesh
        }

        /// <summary>Buildings, beds, lights and stations: the plain model everywhere, the full one for the kinds that stand near the player.</summary>
        private void ShowTown()
        {
            Material current = WorldRenderer.GetMeshMaterial(true, false, false);
            if (town.Material == null || townBasis != current)
            {
                townBasis = current;
                Dress(town, current);
            }
            Vector3 eye = FloatingOrigin.FakeToReal(PlayerCamera.GetCamera(SeatIndex.Primary).transform.position);
            bool rich = (SettingsVideo.EDetailCount)SavedVariables.Get.DetailRenderIndex == SettingsVideo.EDetailCount.Maximum;   // with fewer corners allowed the game would hide far chunks instead
            Dictionary<string, HashSet<WorldRenderer.MeshedBlockListRenderer>> shown = new Dictionary<string, HashSet<WorldRenderer.MeshedBlockListRenderer>>();
            foreach (KeyValuePair<string, Mesh[]> model in townMeshes)
            {
                HashSet<WorldRenderer.MeshedBlockListRenderer> found = new HashSet<WorldRenderer.MeshedBlockListRenderer>();
                string[] types;
                foreach (string type in Alike.TryGetValue(model.Key, out types) ? types : new[] { model.Key })
                {
                    found.UnionWith(RenderersOf(type, Rotations.Length));
                }
                if (found.Count == 0)
                {
                    continue;
                }
                shown[model.Key] = found;
                float reach = model.Key == "bed" ? NearBed : model.Key.StartsWith("roof", StringComparison.Ordinal) ? NearRoof : Near;
                if (rich && IsNear(found, eye, close.Contains(model.Key) ? reach + Leave : reach))
                {
                    close.Add(model.Key);
                }
                else
                {
                    close.Remove(model.Key);
                }
            }
            foreach (WorldRenderer.MeshedBlockListRenderer old in new List<WorldRenderer.MeshedBlockListRenderer>(before.Keys))
            {
                bool alive = false;
                foreach (HashSet<WorldRenderer.MeshedBlockListRenderer> found in shown.Values)
                {
                    alive |= found.Contains(old);
                }
                if (!alive)
                {
                    before.Remove(old);                                                      // from a world that was left
                }
            }
            foreach (KeyValuePair<string, HashSet<WorldRenderer.MeshedBlockListRenderer>> model in shown)
            {
                Mesh mesh = Pick(townMeshes[model.Key], close.Contains(model.Key) ? Levels.Length - 1 : 0);
                foreach (WorldRenderer.MeshedBlockListRenderer renderer in model.Value)
                {
                    if (mesh == null || renderer.Mesh == mesh && renderer.Material == town.Material)
                    {
                        continue;
                    }
                    if (!before.ContainsKey(renderer))
                    {
                        before[renderer] = new Before { Mesh = renderer.Mesh, Layer = renderer.MeshUV2, Below = renderer.MeshUV2Offset };
                    }
                    Dress(renderer, mesh, town.Material, Rendering.CompressUV(new int4(0, 0, 0, 0)));
                    Renderer.GetProperty("MeshUV2Offset", Hidden).SetValue(renderer, null, null);   // gables no longer borrow the block below
                }
            }
            townState = "town " + shown.Count + " of " + townMeshes.Count + " models, full: " + string.Join(" ", close);
        }

        private static bool IsNear(HashSet<WorldRenderer.MeshedBlockListRenderer> renderers, Vector3 eye, float reach)
        {
            foreach (WorldRenderer.MeshedBlockListRenderer renderer in renderers)
            {
                var each = renderer.GetChunks().GetEnumerator();
                while (each.MoveNext())
                {
                    Vector3 corner = each.Current.key.Vector;
                    if (new Bounds(corner + Vector3.one * 8f, Vector3.one * 16f).SqrDistance(eye) > reach * reach)
                    {
                        continue;
                    }
                    var data = each.Current.value.Data;
                    for (int i = 0; i < data.Count; i++)
                    {
                        var instances = data[i].Instances;
                        for (int k = 0; k < instances.Count; k++)
                        {
                            var at = instances[k].Position;
                            if ((corner + new Vector3(at.x, at.y, at.z) - eye).sqrMagnitude < reach * reach)
                            {
                                return true;
                            }
                        }
                    }
                }
            }
            return false;
        }

        /// <summary>Gives the town its old models back for the rest of the session.</summary>
        private void EndTown(Exception exception)
        {
            townError = exception.ToString();
            townMeshes.Clear();
            GiveBack();
        }

        private void GiveBack()
        {
            foreach (KeyValuePair<WorldRenderer.MeshedBlockListRenderer, Before> old in before)
            {
                Dress(old.Key, old.Value.Mesh, old.Key.Material, old.Value.Layer);
                Renderer.GetProperty("MeshUV2Offset", Hidden).SetValue(old.Key, old.Value.Below, null);
                old.Key.RefreshTerrainMaterial();
            }
            before.Clear();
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

        private static int RotationsOf(string name)
        {
            return Array.IndexOf(Stations, name) < 0 ? 1 : Rotations.Length;
        }

        /// <summary>The game's renderers of a model, each once: the rotations of a station usually share one.</summary>
        private static HashSet<WorldRenderer.MeshedBlockListRenderer> RenderersOf(string name, int rotations)
        {
            HashSet<WorldRenderer.MeshedBlockListRenderer> found = new HashSet<WorldRenderer.MeshedBlockListRenderer>();
            for (int i = 0; i < rotations; i++)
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
                foreach (WorldRenderer.MeshedBlockListRenderer renderer in RenderersOf(model.Key, RotationsOf(model.Key)))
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
            LoadTown();
            if (!Directory.Exists(Folder))
            {
                hempState = "hemp: no folder " + Folder;
                return;
            }
            string missing = Dye(plants, Folder, "sheet_"), missingStations = Dye(stations, Folder, "station_");
            bool plantsDyed = missing == null, stationsDyed = missingStations == null;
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
            hempState = "hemp: " + missing + missingStations + unread.Count + " meshes found";
        }

        private void LoadTown()
        {
            if (!Directory.Exists(TownFolder))
            {
                townState = "town: no folder " + TownFolder;
                return;
            }
            string missing = Dye(town, TownFolder, "town_");
            if (missing != null)
            {
                townState = "town: " + missing;
                return;
            }
            foreach (string level in Levels)
            {
                foreach (string path in Directory.GetFiles(TownFolder, "*." + level + ".mesh"))
                {
                    unread.Enqueue(path);
                }
            }
        }

        /// <summary>Reads the sheets of one kind; the last one, light in red, is optional. Gives back what is wrong, or null.</summary>
        private static string Dye(Look look, string folder, string prefix)
        {
            string[] names = { "albedo", "normal", "hss", "glow" };
            for (int i = 0; i < names.Length; i++)
            {
                string path = Path.Combine(folder, prefix + names[i] + ".png");
                if (i == 3 && !File.Exists(path))
                {
                    look.Sheets[i] = Layer(1, 1, new[] { new Color32(0, 255, 255, 255) }, true);         // as the game's neutral.png: no light, vertex colours count
                    continue;
                }
                Texture2D picture = new Texture2D(2, 2, TextureFormat.RGBA32, false, i > 0);
                if (!File.Exists(path) || !picture.LoadImage(File.ReadAllBytes(path)))
                {
                    return "cannot read " + path + ", ";
                }
                look.Sheets[i] = Layer(picture.width, picture.height, picture.GetPixels32(), i > 0);
                UnityEngine.Object.Destroy(picture);
            }
            return null;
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
                    throw new InvalidDataException(path + " is not a mesh of this mod");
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
