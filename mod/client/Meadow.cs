using System.Collections.Generic;
using Shared;
using UnityEngine;
using UnityEngine.Rendering;

namespace AmbryVisuals
{
    /// <summary>
    /// Real blades of grass and a few flowers on the grass blocks around the player. Cells of 8 by 8 columns are built one per
    /// frame and refreshed in turns; each height level is its own mesh, so that the wind can shear it without moving the roots.
    /// </summary>
    public class Meadow
    {
        private const int CellSize = 8;
        private const int Radius = 4;
        private const int ScanUp = 10;
        private const int ScanDown = 22;
        /// <summary>Blades per block and their height, by the distance of a cell in cells: the meadow runs out slowly.</summary>
        private static readonly int[] BladesAt = { 34, 34, 24, 15, 8 };
        private static readonly float[] TallAt = { 1f, 1f, .92f, .75f, .5f };
        private const float RefreshSeconds = 12f;
        private const int TerrainLayer = 8;

        /// <summary>Layers per block of height: on a slope every blade must stay close to the root height of its layer, or the wind moves it off the ground.</summary>
        private const float Steps = 4f;

        /// <summary>Part of the slope that the light of a blade follows.</summary>
        private const float SlopeLight = .45f;

        /// <summary>Colours of the game's grass blocks (types.json), darkened by the average of their grey texture.</summary>
        private static readonly string[] GrassTypes = { "grass", "grassdry", "grassfen", "grassheath", "grassheathpurple", "grassmax", "grassmid", "grasswet" };
        private static readonly uint[] GrassColors = { 0x77a959, 0x749b5c, 0x7ec681, 0xb3d75b, 0xb0808e, 0x549030, 0x77a959, 0x63a53c };
        private const float TextureLight = .66f;
        private static readonly Color[] Petals = { new Color(.90f, .88f, .80f), new Color(.90f, .72f, .20f), new Color(.56f, .40f, .78f), new Color(.78f, .26f, .24f) };

        private sealed class Layer
        {
            public Mesh Mesh;
            public int Ground;
            public MaterialPropertyBlock Light;
        }

        private sealed class Cell
        {
            public readonly List<Layer> Layers = new List<Layer>();
            public float BuiltAt;
            public int Ring;
        }

        private readonly Dictionary<Vector2Int, Cell> cells = new Dictionary<Vector2Int, Cell>();
        private readonly Dictionary<ushort, Color> tints = new Dictionary<ushort, Color>();
        private readonly List<Vector2Int> gone = new List<Vector2Int>();
        private readonly Dictionary<int, Builder> builders = new Dictionary<int, Builder>();

        private sealed class Builder
        {
            public readonly List<Vector3> Points = new List<Vector3>();
            public readonly List<Vector3> Normals = new List<Vector3>();
            public readonly List<Color32> Colors = new List<Color32>();
            public readonly List<int> Triangles = new List<int>();
            public Vector3 Slope = Vector3.up;
            public int Sun;
            public int Shade;
            public int Samples;

            public void Triangle(Vector3 a, Vector3 b, Vector3 c, Color from, Color to)
            {
                Color32 low = from.linear, high = to.linear;               // the shader takes vertex colours as linear light
                for (int side = 0; side < 2; side++)                      // the game's shader hides back faces
                {
                    int o = Points.Count;
                    Points.Add(a); Points.Add(side == 0 ? b : c); Points.Add(side == 0 ? c : b);
                    low.a = high.a = 255;
                    Colors.Add(low); Colors.Add(side == 0 ? low : high); Colors.Add(side == 0 ? high : low);
                    for (int i = 0; i < 3; i++)
                    {
                        Normals.Add(Slope);                         // lit like the ground below, so no blade flickers
                        Triangles.Add(o + i);
                    }
                }
            }
        }

        public int Blades { get; private set; }

        /// <summary>0 spring: lush with many flowers, 1 summer, 2 autumn: golden, 3 winter: pale and frosted.</summary>
        public int Season = 1;
        private static readonly float[] SeasonDry = { .10f, .22f, .70f, .45f };
        private static readonly float[] SeasonFlowers = { 2.2f, 1f, .35f, 0f };
        private static readonly Color Frost = new Color(.70f, .74f, .78f);

        public string State
        {
            get
            {
                string where = "";
                foreach (KeyValuePair<Vector2Int, Cell> pair in cells)
                {
                    foreach (Layer layer in pair.Value.Layers)
                    {
                        where = pair.Key + " ground " + layer.Ground + " vertices " + layer.Mesh.vertexCount + " bounds " + layer.Mesh.bounds;
                    }
                }
                return "grass: " + tints.Count + " block kinds, " + cells.Count + " cells, " + Blades + " blades, last " + where;
            }
        }

        public void Clear()
        {
            foreach (Cell cell in cells.Values)
            {
                Free(cell);
            }
            cells.Clear();
            tints.Clear();
        }

        private static void Free(Cell cell)
        {
            foreach (Layer layer in cell.Layers)
            {
                Object.Destroy(layer.Mesh);
            }
            cell.Layers.Clear();
        }

        public void Draw(Vector3 eye)
        {
            World world = GameManager.WorldContext.World;
            Material material = TerrainMaterial.GetMeshesMaterial();
            if (world == null || material == null)
            {
                return;
            }
            if (tints.Count == 0)
            {
                for (int i = 0; i < GrassTypes.Length; i++)
                {
                    ItemTypes.ItemType type;
                    if (ItemTypes.TryGetType(GrassTypes[i], out type))
                    {
                        uint rgb = GrassColors[i];
                        tints[type.ItemIndex] = new Color((rgb >> 16 & 255) / 255f, (rgb >> 8 & 255) / 255f, (rgb & 255) / 255f) * TextureLight;
                    }
                }
            }
            Vector2Int center = new Vector2Int(Mathf.FloorToInt(eye.x / CellSize), Mathf.FloorToInt(eye.z / CellSize));
            BuildMostUrgent(world, center, Mathf.RoundToInt(eye.y));
            float time = Time.time;
            foreach (KeyValuePair<Vector2Int, Cell> pair in cells)
            {
                foreach (Layer layer in pair.Value.Layers)
                {
                    Vector3 origin = FloatingOrigin.RealToFake(new Vector3(pair.Key.x * CellSize, layer.Ground / Steps + .5f, pair.Key.y * CellSize));
                    Matrix4x4 place = Matrix4x4.identity;
                    float gust = .55f + .45f * Mathf.Sin(time * .37f + pair.Key.x * .5f);
                    place.m01 = gust * .30f * Mathf.Sin(time * 1.9f + pair.Key.x * .9f + pair.Key.y * .6f);
                    place.m21 = gust * .18f * Mathf.Sin(time * 1.4f + pair.Key.x * .4f - pair.Key.y * .8f);
                    place.m03 = origin.x;
                    place.m13 = origin.y;
                    place.m23 = origin.z;
                    Graphics.DrawMesh(layer.Mesh, place, material, TerrainLayer, null, 0, layer.Light, ShadowCastingMode.Off, true);
                }
            }
        }

        private void BuildMostUrgent(World world, Vector2Int center, int height)
        {
            gone.Clear();
            foreach (Vector2Int key in cells.Keys)
            {
                if (Mathf.Abs(key.x - center.x) > Radius + 1 || Mathf.Abs(key.y - center.y) > Radius + 1)
                {
                    gone.Add(key);
                }
            }
            foreach (Vector2Int key in gone)
            {
                Free(cells[key]);
                cells.Remove(key);
            }
            Vector2Int best = center;
            float urgency = 0f;
            for (int x = -Radius; x <= Radius; x++)
            {
                for (int z = -Radius; z <= Radius; z++)
                {
                    Vector2Int key = new Vector2Int(center.x + x, center.y + z);
                    float distance = Mathf.Sqrt(x * x + z * z);
                    if (distance > Radius + .3f)
                    {
                        continue;
                    }
                    Cell cell;
                    float need = !cells.TryGetValue(key, out cell) ? 1000f - distance : cell.Ring != Ring(distance) ? 500f - distance : Time.time - cell.BuiltAt - RefreshSeconds;
                    if (need > urgency)
                    {
                        urgency = need;
                        best = key;
                    }
                }
            }
            if (urgency > 0f)
            {
                Build(world, best, height, Ring((best - center).magnitude));
            }
        }

        private static int Ring(float distance)
        {
            return Mathf.Min(Radius, Mathf.RoundToInt(distance));
        }

        private void Build(World world, Vector2Int key, int height, int ring)
        {
            builders.Clear();
            for (int x = 0; x < CellSize; x++)
            {
                for (int z = 0; z < CellSize; z++)
                {
                    int wx = key.x * CellSize + x, wz = key.y * CellSize + z;
                    ushort above = 1;
                    for (int y = height + ScanUp; y > height - ScanDown; y--)
                    {
                        ushort type;
                        if (!world.TryGetTypeAt(new Pipliz.Vector3Int(wx, y, wz), out type))
                        {
                            break;
                        }
                        Color tint;
                        if (above == 0 && tints.TryGetValue(type, out tint))
                        {
                            Grow(world, wx, y, wz, x, z, tint, ring);
                            break;
                        }
                        above = type;
                    }
                }
            }
            Cell cell;
            if (cells.TryGetValue(key, out cell))
            {
                Free(cell);
            }
            else
            {
                cells[key] = cell = new Cell();
            }
            cell.BuiltAt = Time.time + Random.value * 3f;
            cell.Ring = ring;
            foreach (KeyValuePair<int, Builder> pair in builders)
            {
                Builder builder = pair.Value;
                Mesh mesh = new Mesh();
                mesh.SetVertices(builder.Points);
                mesh.SetNormals(builder.Normals);
                mesh.SetColors(builder.Colors);
                mesh.SetTriangles(builder.Triangles, 0);
                mesh.RecalculateTangents();
                mesh.UploadMeshData(true);
                MaterialPropertyBlock light = new MaterialPropertyBlock();
                int samples = Mathf.Max(1, builder.Samples);
                light.SetFloat("_Pip_SunAOArray", ((builder.Sun / samples) << 8) | (builder.Shade / samples));
                cell.Layers.Add(new Layer { Mesh = mesh, Ground = pair.Key, Light = light });
            }
        }

        private Builder Layered(int y, ref Vector3 moved, bool lit, byte sun, byte shade)
        {
            int key = Mathf.RoundToInt((y + moved.y) * Steps);
            moved.y += y - key / Steps;
            Builder builder;
            if (!builders.TryGetValue(key, out builder))
            {
                builders[key] = builder = new Builder();
            }
            if (lit)
            {
                builder.Sun += sun;
                builder.Shade += shade;
                builder.Samples++;
            }
            return builder;
        }

        /// <summary>One corner of the column of a block, down blocks below its top, seen from the middle of the cell's first top.</summary>
        private static Vector3 Corner(World world, int wx, int y, int wz, int x, int z, int right, int ahead, int down, out Vector3 light)
        {
            int block = down == 0 ? y : y - down + 1;                                        // the block whose side ends here is surely loaded
            return new Vector3(x - .5f + right, -down, z - .5f + ahead) + SmoothGround.Corner(world, wx, block, wz, right, down == 0 ? 1 : 0, ahead, out light);
        }

        /// <summary>Blades on one square of the drawn ground, as many as its size asks for.</summary>
        private void Spread(System.Random random, int y, Vector3 a0, Vector3 a1, Vector3 a2, Vector3 a3, float g0, float g1, float g2, float g3, Vector3 light, int blades, float lush, Color tint, int ring, bool lit, byte sun, byte shade)
        {
            Vector3 across = Vector3.Cross(a3 - a0, a2 - a1) * .5f;
            float size = across.magnitude, bare = SmoothGround.Broken ? 0f : SmoothGround.Rocky(light.normalized.y) * .95f;
            if (Mathf.Abs(across.y) < .35f * size)
            {
                return;                                                                      // an upright wall
            }
            Vector3 slope = light.normalized;
            slope = new Vector3(slope.x * SlopeLight, slope.y, slope.z * SlopeLight).normalized; // the bumps of the ground catch sun that a blade would not
            int count = Mathf.FloorToInt(blades * Mathf.Min(size, 3f) + (float)random.NextDouble());
            for (int i = 0; i < count; i++)
            {
                float u = (float)random.NextDouble(), v = (float)random.NextDouble();
                float yaw = (float)random.NextDouble() * 6.283f, tall = (.12f + .20f * (float)random.NextDouble()) * (.6f + .7f * lush) * TallAt[ring], wide = .011f + .011f * (float)random.NextDouble();
                if (Mathf.Lerp(Mathf.Lerp(g0, g1, u), Mathf.Lerp(g2, g3, u), v) < .8f + .15f * (float)random.NextDouble() || random.NextDouble() < bare)
                {
                    continue;                                                                // sand, snow or rock shows here, although the block is grass
                }
                Vector3 moved = Vector3.Lerp(Vector3.Lerp(a0, a1, u), Vector3.Lerp(a2, a3, u), v);
                Builder builder = Layered(y, ref moved, lit, sun, shade);
                builder.Slope = slope;
                Vector3 root = moved + new Vector3(0f, -.01f, 0f), side = new Vector3(Mathf.Cos(yaw), 0f, Mathf.Sin(yaw)) * wide;
                Vector3 tip = root + new Vector3(-Mathf.Sin(yaw) * tall * .45f, tall, Mathf.Cos(yaw) * tall * .45f);
                float tone = .88f + .28f * (float)random.NextDouble(), dry = (float)random.NextDouble() * SeasonDry[Season];
                Color high = Color.Lerp(tint * tone * 1.10f, new Color(.62f, .52f, .26f), dry);
                Color low = tint * tone * .90f;                                              // the root has the colour of the ground
                if (Season == 3)
                {
                    high = Color.Lerp(high, Frost * TextureLight, .35f);
                    low = Color.Lerp(low, Frost * TextureLight * .8f, .15f);
                }
                builder.Triangle(root - side, root + side, tip, low, high);
                Blades++;
            }
        }

        private void Grow(World world, int wx, int y, int wz, int x, int z, Color tint, int ring)
        {
            byte sun, shade;
            bool lit = world.MeshTracker.TryGetBakedLighting(new Pipliz.Vector3Int(wx, y + 1, wz), out sun, out shade);
            byte sunAbove, shadeAbove;
            if (!SmoothGround.Broken && world.MeshTracker.TryGetBakedLighting(new Pipliz.Vector3Int(wx, y + 2, wz), out sunAbove, out shadeAbove))
            {
                lit = true;                                                                  // the step beside the block is a slope now
                int open = Mathf.Max(sun, sunAbove);
                sun = SmoothGround.Open(open, open);
                shade = (byte)Mathf.Lerp(SmoothGround.Open(Mathf.Max(shade, shadeAbove), open), 255f, SmoothGround.Outdoors(sun));   // as bright as the ground they stand on
            }
            Vector3 n0, n1, n2, n3;
            Vector3 a0 = Corner(world, wx, y, wz, x, z, 0, 0, 0, out n0), a1 = Corner(world, wx, y, wz, x, z, 1, 0, 0, out n1), a2 = Corner(world, wx, y, wz, x, z, 0, 1, 0, out n2), a3 = Corner(world, wx, y, wz, x, z, 1, 1, 0, out n3);
            float g0 = SmoothGround.Grassy(world, wx, y, wz, 0, 0), g1 = SmoothGround.Grassy(world, wx, y, wz, 1, 0), g2 = SmoothGround.Grassy(world, wx, y, wz, 0, 1), g3 = SmoothGround.Grassy(world, wx, y, wz, 1, 1);
            System.Random random = new System.Random(unchecked(wx * 73856093 ^ wz * 19349663));
            float lush = .5f + .5f * Mathf.PerlinNoise(wx * .13f + 40f, wz * .13f + 40f);          // meadows have thick and thin spots
            int blades = Mathf.RoundToInt(BladesAt[ring] * (.45f + .75f * lush));
            Vector3 middle = (a0 + a1 + a2 + a3) * .25f;
            Spread(random, y, a0, a1, a2, a3, g0, g1, g2, g3, n0 + n1 + n2 + n3, blades, lush, tint, ring, lit, sun, shade);
            for (int side = 0; side < 4; side++)                                             // the sides of the steps are grass slopes too
            {
                int right = side == 0 ? 1 : side == 1 ? -1 : 0, ahead = side == 2 ? 1 : side == 3 ? -1 : 0;
                int r0 = right > 0 ? 1 : 0, r1 = right < 0 ? 0 : 1, z0 = ahead > 0 ? 1 : 0, z1 = ahead < 0 ? 0 : 1;
                for (int down = 0; down < 4 && SmoothGround.GrassSide(world, wx, y - down, wz, right, ahead); down++)
                {
                    a0 = Corner(world, wx, y, wz, x, z, r0, z0, down, out n0);
                    a1 = Corner(world, wx, y, wz, x, z, r1, z1, down, out n1);
                    a2 = Corner(world, wx, y, wz, x, z, r0, z0, down + 1, out n2);
                    a3 = Corner(world, wx, y, wz, x, z, r1, z1, down + 1, out n3);
                    float s0 = r0 == 0 ? z0 == 0 ? g0 : g2 : z0 == 0 ? g1 : g3, s1 = r1 == 0 ? z1 == 0 ? g0 : g2 : z1 == 0 ? g1 : g3;
                    Spread(random, y, a0, a1, a2, a3, s0, s1, s0, s1, n0 + n1 + n2 + n3, blades, lush, tint, ring, lit, sun, shade);
                }
            }
            if (random.NextDouble() < .06 * lush * SeasonFlowers[Season])
            {
                Vector3 foot = middle + new Vector3(.6f * (float)random.NextDouble() - .3f, 0f, .6f * (float)random.NextDouble() - .3f);
                Builder builder = Layered(y, ref foot, lit, sun, shade);
                Color petal = Petals[(int)(Mathf.PerlinNoise(wx * .05f, wz * .05f + 9f) * 3.99f)];
                for (int k = 0; k < 2 + random.Next(3); k++)
                {
                    Vector3 root = foot + new Vector3((float)random.NextDouble() - .5f, 0f, (float)random.NextDouble() - .5f) * .35f;
                    Vector3 head = root + new Vector3(.02f, .20f + .12f * (float)random.NextDouble(), .01f);
                    builder.Triangle(root - new Vector3(.006f, 0f, 0f), root + new Vector3(.006f, 0f, 0f), head, tint * .7f, tint);
                    for (int p = 0; p < 5; p++)
                    {
                        float a = p * 1.2566f, b = a + .95f;
                        builder.Triangle(head, head + new Vector3(Mathf.Cos(a) * .034f, .010f, Mathf.Sin(a) * .034f), head + new Vector3(Mathf.Cos(b) * .034f, .010f, Mathf.Sin(b) * .034f), petal * .8f, petal);
                    }
                }
            }
        }
    }
}
