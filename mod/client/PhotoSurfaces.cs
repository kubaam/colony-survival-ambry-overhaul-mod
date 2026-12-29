using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Threading.Tasks;
using UnityEngine;

namespace AmbryVisuals
{
    /// <summary>
    /// Photo-scanned surfaces for the ground shader. They lie beside the game's own textures, never in place of them:
    /// a small table tells the shader which blocks have one. Without the file, before it is read, or after an error the
    /// table says "none" and every block shows the texture it has today.
    /// </summary>
    public static class PhotoSurfaces
    {
        private const string Data = "gamedata/mods/AmbryColonists/client/surfaces.bin", ChipsFile = "gamedata/mods/AmbryColonists/client/ambrychips.bundle";
        private const int Columns = 256, Rows = 7, Layout = 1;

        public static bool On = true;
        /// <summary>The scans are in memory, so all ores share the rock of the dark stone.</summary>
        public static volatile bool Works;
        public static string State = "photo surfaces not read";

        private sealed class Pack
        {
            public int Size, Mips;
            public readonly List<float[]> Surfaces = new List<float[]>();
            public readonly List<KeyValuePair<string, float[]>> Blocks = new List<KeyValuePair<string, float[]>>();
            public readonly List<byte[]> Pixels = new List<byte[]>();                        // colour and normal in turns, each with all its mip levels
        }

        private static Task<Pack> reading;
        private static Pack pack;
        private static Texture2DArray colors, normals;
        private static Texture2D table;
        private static readonly Color[] cells = new Color[Columns * Rows];
        private static int uploaded;
        private static bool failed, shown;
        private static Material ground;
        private static Texture source;
        private static Vector3 origin;
        private static int[] thirds;
        private static Shader chips;

        public static void Update()
        {
            if (table == null)
            {
                table = new Texture2D(Columns, Rows, TextureFormat.RGBAFloat, false, true) { filterMode = FilterMode.Point, wrapMode = TextureWrapMode.Clamp, name = "AmbryScanMap" };
                Write(false);
                reading = Task.Run((Func<Pack>)Read);
            }
            if (failed) return;
            try
            {
                Step();
            }
            catch (Exception exception)                                                      // any fault here means today's textures, never a broken picture
            {
                failed = true;
                Works = false;
                State = "photo surfaces off: " + exception.GetBaseException();
                Write(false);
                pack = null;
                if (colors != null) UnityEngine.Object.Destroy(colors);
                if (normals != null) UnityEngine.Object.Destroy(normals);
            }
        }

        private static void Step()
        {
            if (pack == null)
            {
                if (!reading.IsCompleted) return;
                pack = reading.Result;
                Works = true;
                reading = null;
                colors = Make(TextureFormat.DXT5, false, "_AmbryScanColor");
                normals = Make(TextureFormat.BC5, true, "_AmbryScanNormal");
            }
            if (uploaded < pack.Pixels.Count)                                                // one picture per frame
            {
                bool color = uploaded % 2 == 0;
                Texture2D page = new Texture2D(pack.Size, pack.Size, color ? TextureFormat.DXT5 : TextureFormat.BC5, pack.Mips, !color);
                page.LoadRawTextureData(pack.Pixels[uploaded]);
                page.Apply(false, true);
                Graphics.CopyTexture(page, 0, color ? colors : normals, uploaded / 2);
                UnityEngine.Object.Destroy(page);
                pack.Pixels[uploaded++] = null;
                if (uploaded == pack.Pixels.Count) State = pack.Surfaces.Count + " photo surfaces for " + pack.Blocks.Count + " blocks ready " + Time.realtimeSinceStartup.ToString("0.0") + " s after start";
                return;
            }
            Material now = TerrainMaterial.Get();
            Texture layers = now == null ? null : now.GetTexture("_MainTex");
            if (layers == null)
            {
                if (shown) Write(false);
                source = null;
                return;
            }
            if (now == ground && layers == source && origin == FloatingOrigin.OriginFloats && shown == On && thirds == SmoothGround.ThirdFaces) return;
            ground = now;                                                                    // a join, another texture quality or a moved origin: the layers may be numbered anew
            source = layers;
            Write(On);
            Chips();
        }

        /// <summary>Column = colour layer of a block (rows 0-3), number of a surface (rows 4-5) or number of a third ground (row 6: layer and tint); the last column holds the world origin and the switch.</summary>
        private static void Write(bool on)
        {
            for (int i = 0; i < cells.Length; i++) cells[i] = new Color(-1, -1, 0, 0);
            if (on)
            {
                Dictionary<string, Unity.Mathematics.int4> layers = (Dictionary<string, Unity.Mathematics.int4>)typeof(TerrainMaterial)
                    .GetField("LookupIndices", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static).GetValue(null);
                foreach (KeyValuePair<string, float[]> block in pack.Blocks)
                {
                    if (layers.TryGetValue(block.Key, out Unity.Mathematics.int4 layer) && layer.x < Columns - 1) Put(layer.x, 0, block.Value);
                }
                for (int i = 0; i < pack.Surfaces.Count; i++) Put(i, 4, pack.Surfaces[i]);
                List<(Color32, Unity.Mathematics.int4)> faces = (List<(Color32, Unity.Mathematics.int4)>)typeof(Rendering)
                    .GetField("BlockLUT", System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static).GetValue(null);
                thirds = SmoothGround.ThirdFaces;
                for (int i = 0; i < thirds.Length; i++)
                {
                    (Color32 tint, Unity.Mathematics.int4 layer) = faces[thirds[i]];
                    cells[6 * Columns + i + 1] = new Color(layer.x, tint.r / 255f, tint.g / 255f, tint.b / 255f);
                }
                float[] rock = pack.Blocks.Find(b => b.Key == "infinitestone").Value;
                if (rock != null) cells[2 * Columns - 1] = new Color(rock[0], 0, 0, 0);
            }
            origin = FloatingOrigin.OriginFloats;
            cells[Columns - 1] = new Color(origin.x, origin.y, origin.z, on ? 1 : 0);
            table.SetPixels(cells);
            table.Apply(false);
            Shader.SetGlobalTexture("_AmbryScanMap", table);
            shown = on;
        }

        /// <summary>Splinters of broken stone show the scan of the rock. Our shader reads the switch of the table, so it stays on them; without its file they look as before.</summary>
        private static void Chips()
        {
            if (chips != null || GameManager.Instance == null || !File.Exists(ChipsFile)) return;
            AssetBundle bundle = AssetBundle.LoadFromMemory(File.ReadAllBytes(ChipsFile));
            Shader[] found = bundle == null ? new Shader[0] : bundle.LoadAllAssets<Shader>();
            if (bundle != null) bundle.Unload(false);
            chips = found.Length > 0 && found[0].isSupported ? found[0] : Shader.Find("Custom/CubeBits");
            State += ", splinters " + (found.Length == 0 ? "without file" : found[0].isSupported ? "with rock" : "not supported");
            if (found.Length == 0 || chips != found[0]) return;
            foreach (GameObject prefab in new[] { GameManager.Instance.CubeBitsStone, GameManager.Instance.CubeBitsBrick })
            {
                foreach (MeshRenderer renderer in prefab == null ? new MeshRenderer[0] : prefab.GetComponentsInChildren<MeshRenderer>(true))
                {
                    if (renderer.sharedMaterial != null) renderer.sharedMaterial = new Material(renderer.sharedMaterial) { shader = chips, name = "AmbryChips" };
                }
            }
        }

        private static void Put(int column, int row, float[] values)
        {
            for (int i = 0; i < values.Length; i += 4) cells[(row + i / 4) * Columns + column] = new Color(values[i], values[i + 1], values[i + 2], values[i + 3]);
        }

        private static Texture2DArray Make(TextureFormat format, bool linear, string name)
        {
            Texture2DArray made = new Texture2DArray(pack.Size, pack.Size, pack.Surfaces.Count, format, pack.Mips, linear) { name = name, wrapMode = TextureWrapMode.Repeat, filterMode = FilterMode.Trilinear, anisoLevel = 8 };
            made.Apply(false, true);
            Shader.SetGlobalTexture(name, made);
            return made;
        }

        private static Pack Read()
        {
            Pack read = new Pack();
            using (BinaryReader file = new BinaryReader(File.OpenRead(Data)))
            {
                if (Encoding.ASCII.GetString(file.ReadBytes(4)) != "AMBS" || file.ReadInt32() != Layout) throw new InvalidDataException(Data + " is not a surface file of layout " + Layout);
                read.Size = file.ReadInt32();
                int surfaces = file.ReadInt32(), blocks = file.ReadInt32();
                if (read.Size < 64 || read.Size > 4096 || !Mathf.IsPowerOfTwo(read.Size) || surfaces < 1 || surfaces > 200 || blocks < 1 || blocks > 1000) throw new InvalidDataException("sizes in " + Data + ": " + read.Size + ", " + surfaces + ", " + blocks);
                for (int size = read.Size; size > 0; size /= 2) read.Mips++;
                for (int i = 0; i < surfaces; i++) read.Surfaces.Add(Numbers(file, 8));
                for (int i = 0; i < blocks; i++) read.Blocks.Add(new KeyValuePair<string, float[]>(Encoding.ASCII.GetString(file.ReadBytes(file.ReadByte())), Numbers(file, 16)));
                int bytes = 0;
                for (int size = read.Size; size > 0; size /= 2) bytes += Math.Max(size / 4, 1) * Math.Max(size / 4, 1) * 16;
                for (int i = 0; i < surfaces * 2; i++)
                {
                    byte[] packed = file.ReadBytes(file.ReadInt32()), plain = new byte[bytes];
                    using (DeflateStream unpack = new DeflateStream(new MemoryStream(packed, 2, packed.Length - 2), CompressionMode.Decompress))   // two bytes of zlib header first
                    {
                        int done = 0, got;
                        while (done < bytes && (got = unpack.Read(plain, done, bytes - done)) > 0) done += got;
                        if (done != bytes) throw new InvalidDataException("picture " + i + " in " + Data + " is cut short");
                    }
                    read.Pixels.Add(plain);
                }
            }
            return read;
        }

        private static float[] Numbers(BinaryReader file, int count)
        {
            float[] read = new float[count];
            for (int i = 0; i < count; i++) read[i] = file.ReadSingle();
            return read;
        }
    }
}
