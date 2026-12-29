using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Threading.Tasks;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.Universal;

namespace AmbryVisuals
{
    /// <summary>
    /// Puts our own shader on the pass that lays the water over the finished picture. The game keeps drawing the water meshes itself.
    /// Without the bundle, or after any failure, the game's own water stays.
    /// </summary>
    public static class RealWater
    {
        private const string Folder = "gamedata/mods/AmbryColonists/client/";
        private const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;

        public static bool On = true;
        /// <summary>Height of the waves, strength of the mirror, foam, wet edge: 1 is the drawn-up look.</summary>
        public static Vector4 Look = Vector4.one;
        public static string State = "waiting";

        private static readonly int WaterId = Shader.PropertyToID("_AmbryWater"), LookId = Shader.PropertyToID("_AmbryLook"), WavesId = Shader.PropertyToID("_AmbryWaves"), CloudsId = Shader.PropertyToID("_AmbryClouds"), LevelId = Shader.PropertyToID("_AmbryLevel");

        private static bool read, failed;
        private static Shader own, game;
        private static Texture2D waves;
        private static SceneCopy copy;

        /// <summary>Called every frame: the game makes new water materials for every camera on every join.</summary>
        public static void Update()
        {
            if (failed) return;
            try
            {
                if (!read)
                {
                    read = true;
                    Read();
                }
                if (own == null) return;
                Pipliz.Vector3Int origin = FloatingOrigin.Origin;
                Shader.SetGlobalVector(WaterId, new Vector4(origin.x & 255, origin.z & 255, Time.time % 1000f, 0f));     // the waves repeat after 256 blocks and after 1000 seconds
                Shader.SetGlobalVector(LookId, Look);
                Shader.SetGlobalVector(LevelId, new Vector4(origin.y, 0f, 0f, 0f));
                Camera eye = PlayerCamera.GetCamera(SeatIndex.Primary);
                if (eye != null) ShoreMap.Update(FloatingOrigin.FakeToReal(eye.transform.position));
                TOD_Sky sky = TOD_Sky.Instance;
                Material clouds = sky == null || sky.Components == null || sky.Components.CloudRenderer == null ? null : sky.Components.CloudRenderer.sharedMaterial;
                Shader.SetGlobalTexture(CloudsId, clouds != null && clouds.mainTexture != null ? clouds.mainTexture : Texture2D.blackTexture);
                Dress(On);
            }
            catch (Exception exception)
            {
                failed = true;
                State = "off: " + exception;
                Dress(false);
            }
        }

        private static void Read()
        {
            if (!File.Exists(Folder + "ambrywater.bundle") || !File.Exists(Folder + "ambrywaves.png"))
            {
                State = "off: files missing";
                return;
            }
            AssetBundle bundle = AssetBundle.LoadFromMemory(File.ReadAllBytes(Folder + "ambrywater.bundle"));
            Shader[] found = bundle == null ? new Shader[0] : bundle.LoadAllAssets<Shader>();
            if (bundle != null) bundle.Unload(false);
            if (found.Length == 0 || !found[0].isSupported)
            {
                State = "off: shader " + (found.Length == 0 ? "not loaded" : "not supported");
                return;
            }
            waves = new Texture2D(2, 2, TextureFormat.RGBA32, true, true) { name = "AmbryWaves", wrapMode = TextureWrapMode.Repeat, filterMode = FilterMode.Trilinear, anisoLevel = 8 };
            if (!waves.LoadImage(File.ReadAllBytes(Folder + "ambrywaves.png"), true))
            {
                State = "off: wave picture not readable";
                return;
            }
            Shader.SetGlobalTexture(WavesId, waves);
            own = found[0];
            State = "shader ready";
        }

        private static void Dress(bool ours)
        {
            if (own == null) return;
            int dressed = 0;
            foreach (Camera camera in Camera.allCameras)
            {
                WaterCamera water = camera.GetComponent<WaterCamera>();
                if (water == null) continue;
                Change(water.UsedMaterialAboveWater, ours, false);
                Change(water.UsedMaterialUnderWater, ours, true);
                dressed++;
            }
            Copy(ours && dressed > 0);
            if (!failed) State = (ours ? "own water on " : "game water on ") + dressed + " cameras, scene copy " + (SceneCopy.Copies > 0 ? "running" : "not seen yet");
        }

        private static void Change(Material material, bool ours, bool underwater)
        {
            if (material == null) return;                                                        // made in the camera's Start, a frame later
            if (material.shader != own) game = material.shader;
            Shader wanted = ours ? own : game;
            if (wanted == null || material.shader == wanted) return;
            material.shader = wanted;
            if (underwater) material.EnableKeyword("_PIP_UNDERWATER"); else material.DisableKeyword("_PIP_UNDERWATER");
        }

        /// <summary>Hangs the scene copy into every renderer the game uses, or takes it out again.</summary>
        private static void Copy(bool wanted)
        {
            if (UniversalRenderPipeline.asset == null) return;
            if (copy == null)
            {
                copy = ScriptableObject.CreateInstance<SceneCopy>();
                copy.name = "Ambry scene copy";
                copy.hideFlags = HideFlags.HideAndDontSave;
                copy.Create();
            }
            foreach (ScriptableRendererData data in (ScriptableRendererData[])typeof(UniversalRenderPipelineAsset).GetField("m_RendererDataList", Any).GetValue(UniversalRenderPipeline.asset))
            {
                if (data == null || data.rendererFeatures.Contains(copy) == wanted) continue;
                if (wanted) data.rendererFeatures.Add(copy); else data.rendererFeatures.Remove(copy);
                data.SetDirty();
            }
        }
    }

    /// <summary>
    /// A picture of the shores around the camera, one point per block, for the water to read: how far the shore line is (water is positive),
    /// how deep the smoothed bed lies, and the height of the water. It follows the same rounded line as SmoothGround.
    /// </summary>
    internal static class ShoreMap
    {
        private const int N = 256, Mask = N - 1, Reach = 5, Layers = 32, PerFrame = 16;     // the map repeats after 256 blocks like the waves, so moving never shifts it
        private const float Sigma = 1.8f, Far = 60f;                                        // Sigma as in SmoothGround
        private static readonly int ShoreId = Shader.PropertyToID("_AmbryShore");

        private static readonly short[] top = new short[N * N], bottom = new short[N * N];
        private static readonly ushort[] picture = new ushort[N * N * 4];
        private static Texture2D texture;
        private static Task work;
        private static int column = -1, wait;
        private static uint sum, shown;
        private static int2 from;

        /// <summary>Reads a few columns of chunks per frame and works the picture out beside the game when the water has changed.</summary>
        public static void Update(Vector3 eye)
        {
            if (texture == null)
            {
                texture = new Texture2D(N, N, TextureFormat.RGBAHalf, false, true) { name = "AmbryShore", wrapMode = TextureWrapMode.Repeat, filterMode = FilterMode.Bilinear };
                texture.SetPixelData(picture, 0);
                texture.Apply(false);
            }
            Shader.SetGlobalTexture(ShoreId, texture);
            if (work != null)
            {
                if (!work.IsCompleted) return;
                work.GetAwaiter().GetResult();                                               // hands a failure on
                work = null;
                texture.SetPixelData(picture, 0);
                texture.Apply(false);
            }
            if (column < 0)
            {
                if (--wait > 0 || GameManager.WorldContext.World == null) return;
                from = new int2((int)eye.x - N / 2 & -16, (int)eye.z - N / 2 & -16);
                Array.Clear(top, 0, top.Length);
                sum = 2166136261;
                column = 0;
            }
            if (GameManager.WorldContext.World == null)
            {
                column = -1;
                return;
            }
            World.WorldNativeReadCopy world = GameManager.WorldContext.World.GetNativeReadData();
            for (int i = 0; i < PerFrame && column < N; i++, column++) Read(world, from.x + (column >> 4) * 16, from.y + (column & 15) * 16);
            if (column < N) return;
            column = -1;
            wait = 60;
            if (sum == shown) return;
            shown = sum;
            work = Task.Run((Action)Draw);
        }

        private static void Read(World.WorldNativeReadCopy world, int x, int z)
        {
            ushort water = BlockTypes.BuiltinBlocks.Indices.water;
            for (int y = 0; y < Layers * 16; y += 16)
            {
                bool ok;
                ref Chunk chunk = ref world.GetChunkBypassThreadPhase(new int3(x, y, z), out ok);
                if (!ok || (int)chunk.ChunkType < 2) continue;
                if (chunk.IsUniformData)
                {
                    if (chunk.GetUniformDataType() == water) Fill(x, y, z, 0, 4096);
                    continue;
                }
                int at = 0;
                for (int i = 0; i < chunk._rleChunk.Count; i++)
                {
                    ref Chunk.RLEEntry run = ref chunk._rleChunk.GetRef(i);
                    if (run.Type == water) Fill(x, y, z, at, run.Amount);
                    at += run.Amount;
                }
            }
            for (int i = 0; i < 256; i++)                                                    // water that goes on under the beach is no lake
            {
                int px = x + (i & 15), pz = z + (i >> 4), cell = (pz & Mask) * N + (px & Mask);
                ushort above;
                if (top[cell] == 0 || !GameManager.WorldContext.World.TryGetTypeAt(new Pipliz.Vector3Int(px, top[cell] + 1, pz), out above) || ItemTypesClient.NativeSolidMeshingMaskByType[above] != 1) continue;
                top[cell] = 0;
                sum = unchecked((sum ^ (uint)cell) * 16777619);
            }
        }

        /// <summary>Of several waters in one column the highest counts, unless something solid lies on it.</summary>
        private static void Fill(int x, int y, int z, int start, int count)
        {
            sum = unchecked((((sum ^ (uint)(x + y * 4096)) * 16777619 ^ (uint)z) * 16777619 ^ (uint)(start << 13 | count)) * 16777619);
            for (int i = start; i < start + count; i++)
            {
                int cell = (z + (i & 15) & Mask) * N + (x + (i >> 8) & Mask), height = y + (i >> 4 & 15);
                if (height != top[cell] + 1) bottom[cell] = (short)height;
                top[cell] = (short)height;
            }
        }

        private static void Draw()
        {
            float[] wet = new float[N * N], deep = new float[N * N], away = new float[N * N], reach = new float[N * N], level = new float[N * N];
            for (int i = 0; i < N * N; i++)
            {
                bool water = top[i] > 0;
                wet[i] = water ? 1 : 0;
                deep[i] = water ? top[i] - bottom[i] + 1 : 0;
                level[i] = top[i];
                reach[i] = water ? 0 : Far;
            }
            Spread(reach, level);
            wet = Blurred(wet);
            deep = Blurred(deep);
            for (int i = 0; i < N * N; i++) away[i] = wet[i] > .2f && wet[i] < .8f ? Math.Abs(wet[i] - .5f) * 2.5066f * Sigma : Far;
            Spread(away, null);
            for (int i = 0; i < N * N; i++)
            {
                picture[i * 4] = Mathf.FloatToHalf(wet[i] > .5f ? away[i] : -away[i]);
                picture[i * 4 + 1] = Mathf.FloatToHalf(deep[i]);
                picture[i * 4 + 2] = Mathf.FloatToHalf(level[i]);
            }
        }

        private static float[] Blurred(float[] source)
        {
            float[] weight = new float[2 * Reach + 1];
            float all = 0;
            for (int i = 0; i < weight.Length; i++) all += weight[i] = Mathf.Exp(-(i - Reach) * (i - Reach) / (2 * Sigma * Sigma));
            for (int step = 1; step <= N; step *= N)
            {
                float[] result = new float[N * N];
                for (int i = 0; i < N * N; i++)
                {
                    int line = step == 1 ? i & ~Mask : i & Mask, place = step == 1 ? i & Mask : i >> 8;
                    float value = 0;
                    for (int k = 0; k < weight.Length; k++) value += weight[k] * source[line + (place + k - Reach & Mask) * step];
                    result[i] = value / all;
                }
                source = result;
            }
            return source;
        }

        /// <summary>Grows distances over the map from the points that have one, and takes a value along from the nearest.</summary>
        private static void Spread(float[] distance, float[] carried)
        {
            for (int pass = 0; pass < 4; pass++)
            {
                int way = (pass & 1) == 0 ? 1 : -1;
                for (int k = 0; k < N * N; k++)
                {
                    int i = way > 0 ? k : N * N - 1 - k, x = i & Mask, z = i >> 8;
                    for (int n = 0; n < 4; n++)
                    {
                        int near = (z + (n < 3 ? -way : 0) & Mask) * N + (x + (n < 3 ? n - 1 : -way) & Mask);
                        float far = distance[near] + (n == 0 || n == 2 ? 1.4142f : 1f);
                        if (far >= distance[i]) continue;
                        distance[i] = far;
                        if (carried != null) carried[i] = carried[near];
                    }
                }
            }
        }
    }

    /// <summary>A copy of the picture without water, taken just before the game's own light and water pass: the water needs it for mirror images and the bent view of the bed.</summary>
    public sealed class SceneCopy : ScriptableRendererFeature
    {
        public static int Copies;
        private Pass take, drop;

        public override void Create()
        {
            take = new Pass(true) { renderPassEvent = RenderPassEvent.BeforeRenderingTransparents - 1 };
            drop = new Pass(false) { renderPassEvent = RenderPassEvent.AfterRenderingTransparents + 1 };   // the game lays the water on after the transparents while the eye touches it
        }

        public override void AddRenderPasses(ScriptableRenderer renderer, ref RenderingData data)
        {
            if (data.cameraData.renderType != CameraRenderType.Base || data.cameraData.camera.GetComponent<WaterCamera>() == null) return;
            renderer.EnqueuePass(take);
            renderer.EnqueuePass(drop);
        }

        private sealed class Data
        {
            public TextureHandle Color, Depth;
            public RenderTextureDescriptor Size;
        }

        private sealed class Pass : ScriptableRenderPass
        {
            private static readonly int Scene = Shader.PropertyToID("_AmbryScene");
            private readonly bool take;

            public Pass(bool take)
            {
                this.take = take;
            }

            public override void RecordRenderGraph(RenderGraph graph, ContextContainer frame)
            {
                UniversalResourceData resources = frame.Get<UniversalResourceData>();
                Data data;
                using (IUnsafeRenderGraphBuilder builder = graph.AddUnsafePass<Data>(take ? "Ambry scene copy" : "Ambry scene copy end", out data))
                {
                    data.Color = resources.activeColorTexture;
                    data.Depth = resources.activeDepthTexture;
                    data.Size = frame.Get<UniversalCameraData>().cameraTargetDescriptor;
                    data.Size.depthBufferBits = 0;
                    data.Size.msaaSamples = 1;
                    data.Size.useMipMap = true;                                             // smaller pictures of the scene: far reflections would sparkle otherwise
                    data.Size.autoGenerateMips = false;
                    builder.UseTexture(data.Color, take ? AccessFlags.Read : AccessFlags.ReadWrite);
                    builder.UseTexture(data.Depth, AccessFlags.ReadWrite);
                    builder.AllowPassCulling(false);
                    builder.AllowGlobalStateModification(true);
                    if (take) builder.SetRenderFunc<Data>(Take); else builder.SetRenderFunc<Data>(Drop);
                }
            }

            private static void Take(Data data, UnsafeGraphContext context)
            {
                CommandBuffer commands = CommandBufferHelpers.GetNativeCommandBuffer(context.cmd);
                commands.GetTemporaryRT(Scene, data.Size, FilterMode.Trilinear);
                commands.Blit(data.Color, Scene);
                commands.GenerateMips(Scene);
                commands.SetGlobalTexture(Scene, Scene);
                commands.SetRenderTarget(data.Color, data.Depth);
                Copies++;
            }

            private static void Drop(Data data, UnsafeGraphContext context)
            {
                CommandBufferHelpers.GetNativeCommandBuffer(context.cmd).ReleaseTemporaryRT(Scene);
            }
        }
    }
}
