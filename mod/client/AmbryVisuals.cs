using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace AmbryVisuals
{
    /// <summary>
    /// Client-side look: a turning Milky Way on the game's own space dome and a filmic picture on the player cameras.
    /// Registered by client/install.ps1; every failure switches the add-on off and leaves the game as it was.
    /// </summary>
    [DefaultExecutionOrder(32000)]
    public class Visuals : MonoBehaviour
    {
        private const string SkyFile = "gamedata/mods/AmbryColonists/client/milkyway.jpg";
        private const string LogFile = "gamedata/logs/ambry_visuals.txt";

        /// <summary>The game turns its stars 3.5 degrees per hour; a real sky turns 15.</summary>
        private const float ExtraDegreesPerHour = 11.5f;

        /// <summary>Glow of the galaxy, and how dark the night air is compared to the game (no light pollution).</summary>
        private const float SkyBrightness = 1.35f;
        private const float NightAir = .30f;

        /// <summary>The game's shadows are nearly black, its torches glaring and its air perfectly clear.</summary>
        private const float ShadowLight = 1.18f;
        private const float TorchStrength = .42f;                                            // the game uses .5
        private const float Haze = 1.2f;

        private readonly HashSet<int> gradedProfiles = new HashSet<int>();
        private readonly List<VolumeProfile> profiles = new List<VolumeProfile>();
        private readonly List<ColorAdjustments> colors = new List<ColorAdjustments>();
        private readonly List<WhiteBalance> balances = new List<WhiteBalance>();
        private Cubemap milkyWay;
        private readonly Meadow meadow = new Meadow();
        private readonly Foley foley = new Foley();
        private readonly HempLook hemp = new HempLook();
        private bool hempBroken;
        private bool townReported;
        private bool treesReported;
        private bool groundReported, standingBroken;
        private string waterReported, surfacesReported, strideReported;
        private readonly SmoothPeople people = new SmoothPeople();
        private readonly Footing footing = new Footing();
        private readonly Stride stride = new Stride();
        private readonly Marker marker = new Marker();
        private PlayerBody body;
        private static readonly FieldInfo OwnLight = typeof(PlayerBody).GetField("lightInstance", BindingFlags.NonPublic | BindingFlags.Instance), OwnColour = typeof(PlayerBody).GetField("lastLightColor", BindingFlags.NonPublic | BindingFlags.Instance);
        private int grassReports;
        private float nextGrassReport;
        private TOD_Scattering[] hazes = new TOD_Scattering[0];
        private TOD_Sky litSky;
        private TOD_Sky preparedSky;
        private Color[] darkAir;
        private Quaternion lastSpace;
        private float nextScan;
        private int reports;
        private int reportedHour = -1;
        private Color[] plainMoon, redMoon, plainMoonLight, redMoonLight;
        private float plainMoonSize;
        private bool bloodShown;
        private float plainCoverage = -1f, plainFog = -1f;
        private int shownSeason = -1, shownWeather = -1;

        /// <summary>Colour temperature and saturation of spring, summer, autumn and winter.</summary>
        private static readonly float[] SeasonWarmth = { 0f, 3f, 9f, -8f };
        private static readonly float[] SeasonColour = { 6f, 2f, 4f, -14f };

        /// <summary>The server's blood moon rises on the last day of every seven, from evening to the next dawn.</summary>
        private const int MoonEvery = 7;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        public static void Boot()
        {
            GameObject host = new GameObject("AmbryVisuals");
            DontDestroyOnLoad(host);
            host.AddComponent<Visuals>();
            host.AddComponent<Counter>();
        }

        private static void Report(string text)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(LogFile));
            File.AppendAllText(LogFile, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss ") + text + "\n");
        }

        private void Start()
        {
            Application.onBeforeRender += TurnSky;                                           // after the game has placed its stars for this frame
            File.Delete(LogFile);
            Report("started");
        }

        private void LateUpdate()
        {
            try
            {
                if (Time.unscaledTime >= nextScan)
                {
                    nextScan = Time.unscaledTime + 1f;
                    if (BestPicture.SetOnce())
                    {
                        Report("all picture settings set to maximum");
                    }
                    PrepareSky();
                    PrepareCameras();
                    PrepareLight();
                    PrepareMoon();
                    PrepareWeather();
                    NaturalLook.Apply(hazes, colors, profiles);
                }
                people.Update();
                ShowGround();
                Shader.SetGlobalFloat("_PipTorchStrength", TorchStrength * (1f - .7f * daylight));
                Camera eye = PlayerCamera.GetCamera(SeatIndex.Primary);
                if (eye != null && ClientWrapper.IsAlive)
                {
                    PrepareTorches(FloatingOrigin.FakeToReal(eye.transform.position), eye.transform.forward);
                    SmoothGround.Prune(FloatingOrigin.FakeToReal(eye.transform.position));
                    meadow.Draw(FloatingOrigin.FakeToReal(eye.transform.position));
                    foley.Update(FloatingOrigin.FakeToReal(eye.transform.position));
                    ShowHemp(true);
                    if (grassReports < 3 && Time.time > nextGrassReport)
                    {
                        grassReports++;
                        nextGrassReport = Time.time + 20f;
                        Report(PhotoSurfaces.State + ", " + foley.Played + " tool sounds, " + meadow.State + ", " + hemp.State + ", " + people.State + ", " + Trees.State + ", " + SmoothGround.State + ", " + footing.State + ", eye " + FloatingOrigin.FakeToReal(eye.transform.position));
                    }
                }
                else
                {
                    meadow.Clear();
                    foley.Clear();
                    ShowHemp(false);
                }
            }
            catch (Exception exception)
            {
                Report("disabled: " + exception);
                enabled = false;
                SmoothGround.Stop(exception);                                                // nobody would look after the ground any more
                SmoothGround.Update();
            }
        }

        /// <summary>The ground repairs itself after a failure; here it is only written down.</summary>
        private void ShowGround()
        {
            PhotoSurfaces.Update();                                                         // before the ground: its table must be in place when the ground gets our shader
            Trees.Update();                                                                  // first: the ground is smoothed after the faces of trees are out
            if (Trees.Broken && !treesReported)
            {
                treesReported = true;
                Report("trees off: " + Trees.Error);
            }
            if (PhotoSurfaces.State != surfacesReported)
            {
                surfacesReported = PhotoSurfaces.State;
                Report("surfaces: " + surfacesReported);
            }
            RealWater.Update();
            if (RealWater.State != waterReported)
            {
                waterReported = RealWater.State;
                Report("water: " + waterReported);
            }
            SmoothGround.Update();
            if (SmoothGround.Broken && !groundReported)
            {
                groundReported = true;
                Report("smooth ground off: " + SmoothGround.Error);
                meadow.Clear();                                                              // its blades stand on the slopes that are gone
            }
            stride.Attach();
            if (stride.State != strideReported)
            {
                strideReported = stride.State;
                Report(strideReported);
            }
            if (standingBroken || SmoothGround.Broken)
            {
                return;
            }
            try
            {
                footing.Update();
                marker.Update();
            }
            catch (Exception exception)
            {
                standingBroken = true;
                Report("people and block frame stay on the cubes: " + exception);
            }
        }

        /// <summary>A bad plant must not take the sky and the grass with it.</summary>
        private void ShowHemp(bool inWorld)
        {
            if (hempBroken)
            {
                return;
            }
            try
            {
                if (inWorld)
                {
                    hemp.Update();
                }
                else
                {
                    hemp.Preload();
                }
                if (hemp.TownError != null && !townReported)
                {
                    townReported = true;
                    Report("town off: " + hemp.TownError);
                }
            }
            catch (Exception exception)
            {
                hempBroken = true;
                Report("hemp disabled: " + exception);
            }
        }

        private void OnDisable()
        {
            Application.onBeforeRender -= TurnSky;
            meadow.Clear();
        }

        private void PrepareSky()
        {
            TOD_Sky sky = TOD_Sky.Instance;
            if (sky != null && sky.Night != null && sky.Night.SkyColor.Colors != null && sky.Night.SkyColor.Colors != darkAir)
            {
                darkAir = Dimmed(sky.Night.SkyColor.Colors, NightAir);                              // the game sets its own colours again on every join
                sky.Night.SkyColor.Colors = darkAir;
            }
            if (sky == null || sky == preparedSky || sky.Components == null || sky.Components.SpaceRenderer == null)
            {
                return;
            }
            if (milkyWay == null)
            {
                milkyWay = LoadCube(SkyFile);
            }
            Material space = sky.Components.SpaceRenderer.material;
            List<string> assigned = new List<string>();
            foreach (string property in space.GetTexturePropertyNames())
            {
                if (space.shader.GetPropertyTextureDimension(space.shader.FindPropertyIndex(property)) == TextureDimension.Cube)
                {
                    space.SetTexture(property, milkyWay);
                    assigned.Add(property);
                }
            }
            space.SetFloat("_Brightness", SkyBrightness);
            sky.Components.Space.SetActive(true);                                            // the game ships this dome switched off
            preparedSky = sky;
            Report("sky shader " + space.shader.name + ", textures " + string.Join(",", space.GetTexturePropertyNames()) + ", Milky Way on " + string.Join(",", assigned.ToArray())
                + ", star size " + sky.Stars.Size + " brightness " + sky.Stars.Brightness + " position " + sky.Stars.Position);
        }

        public static long Day(TOD_Sky sky)
        {
            return sky.Cycle.Ticks / TimeSpan.TicksPerDay;
        }

        /// <summary>Same as the server's Saga: seven days a season.</summary>
        public static int Season(long day)
        {
            return (int)(day / MoonEvery % 4);
        }

        /// <summary>0 clear, 1 cloudy, 2 overcast, 3 morning fog. Must match Saga.WeatherOf on the server.</summary>
        public static int Weather(long day)
        {
            uint hash = unchecked((uint)(long)day * 0x9E3779B1u);                  // murmur3 finalizer: neighbouring days must differ
            hash ^= hash >> 16;
            hash = unchecked(hash * 0x85EBCA6Bu);
            hash ^= hash >> 13;
            hash = unchecked(hash * 0xC2B2AE35u);
            hash ^= hash >> 16;
            int roll = (int)(hash % 100u);
            int[] limits = Season(day) == 3 ? new[] { 35, 55, 75 } : Season(day) == 1 ? new[] { 8, 15, 45 } : new[] { 15, 30, 55 };
            return roll < limits[0] ? 2 : roll < limits[1] ? 3 : roll < limits[2] ? 1 : 0;
        }

        /// <summary>Clouds and haze follow the day's weather, smoothly; morning fog lifts by ten.</summary>
        private void PrepareWeather()
        {
            TOD_Sky sky = TOD_Sky.Instance;
            if (sky == null || sky.Clouds == null || sky.Atmosphere == null)
            {
                return;
            }
            if (plainCoverage < 0f)
            {
                plainCoverage = sky.Clouds.Coverage;
                plainFog = sky.Atmosphere.Fogginess;
                Report("weather base: clouds " + plainCoverage + ", fog " + plainFog);
            }
            long day = Day(sky);
            int weather = Weather(day);
            float hour = sky.Cycle.Hour;
            float coverage = weather == 2 ? Mathf.Max(plainCoverage, .85f) : weather == 1 ? Mathf.Min(1f, plainCoverage + .25f) : weather == 0 ? plainCoverage * .7f : plainCoverage;
            float fog = plainFog + (weather == 2 ? .25f : 0f) + (weather == 3 ? .6f * Mathf.Clamp01((10f - hour) / 4f) * (hour > 4f ? 1f : 0f) : 0f);
            sky.Clouds.Coverage = Mathf.MoveTowards(sky.Clouds.Coverage, coverage, .01f);
            sky.Atmosphere.Fogginess = Mathf.MoveTowards(sky.Atmosphere.Fogginess, Mathf.Clamp01(fog), .01f);
            int season = Season(day);
            if (season != shownSeason)
            {
                shownSeason = season;
                meadow.Season = season;
                meadow.Clear();                                                              // regrow the grass in the new season's colours
            }
            if (weather != shownWeather || season != shownSeason)
            {
                shownWeather = weather;
                Report("day " + day + ", season " + season + ", weather " + weather);
            }
        }

        private static bool IsBloodNight(TOD_Sky sky)
        {
            long day = sky.Cycle.Ticks / TimeSpan.TicksPerDay;
            float hour = sky.Cycle.Hour;
            return hour >= 19f ? day % MoonEvery == MoonEvery - 1 : hour < 6f && (day - 1) % MoonEvery == MoonEvery - 1;
        }

        /// <summary>Tints the moon and its light red on blood moon nights and puts the game's colours back afterwards.</summary>
        private void PrepareMoon()
        {
            TOD_Sky sky = TOD_Sky.Instance;
            if (sky == null || sky.Night == null || sky.Night.MoonColor.Colors == null || sky.Night.LightColor.Colors == null || sky.Moon == null)
            {
                return;
            }
            if (sky.Night.MoonColor.Colors != redMoon && sky.Night.MoonColor.Colors != plainMoon)
            {
                plainMoon = sky.Night.MoonColor.Colors;                                     // the game sets its own colours again on every join
                plainMoonLight = sky.Night.LightColor.Colors;
                plainMoonSize = sky.Moon.MeshSize;
                redMoon = Tinted(plainMoon, 1.5f, .32f, .26f);
                redMoonLight = Tinted(plainMoonLight, 1.2f, .5f, .45f);
                bloodShown = false;
            }
            bool blood = IsBloodNight(sky);
            if (blood == bloodShown && sky.Night.MoonColor.Colors == (blood ? redMoon : plainMoon))
            {
                return;
            }
            bloodShown = blood;
            sky.Night.MoonColor.Colors = blood ? redMoon : plainMoon;
            sky.Night.LightColor.Colors = blood ? redMoonLight : plainMoonLight;
            sky.Moon.MeshSize = blood ? plainMoonSize * 1.35f : plainMoonSize;
            Report(blood ? "blood moon shown" : "moon back to normal");
        }

        private static Color[] Tinted(Color[] source, float red, float green, float blue)
        {
            Color[] result = new Color[source.Length];
            for (int i = 0; i < source.Length; i++)
            {
                result[i] = new Color(Mathf.Min(1f, source[i].r * red), source[i].g * green, source[i].b * blue, source[i].a);
            }
            return result;
        }

        private static Color[] Dimmed(Color[] source, float factor)
        {
            Color[] result = new Color[source.Length];
            for (int i = 0; i < source.Length; i++)
            {
                result[i] = new Color(source[i].r * factor, source[i].g * factor, source[i].b * factor, source[i].a);
            }
            return result;
        }

        private static Cubemap LoadCube(string path)
        {
            Texture2D strip = new Texture2D(2, 2, TextureFormat.RGB24, false);
            if (!strip.LoadImage(File.ReadAllBytes(path)))
            {
                throw new InvalidDataException("cannot read " + path);
            }
            int size = strip.height;
            Cubemap cube = new Cubemap(size, TextureFormat.RGBAHalf, true);
            for (int face = 0; face < 6; face++)
            {
                Color[] source = strip.GetPixels(face * size, 0, size, size);
                Color[] flipped = new Color[source.Length];
                for (int i = 0; i < source.Length; i++)
                {
                    source[i] = source[i].linear;                                            // the dome's shader reads raw linear light
                }
                for (int y = 0; y < size; y++)
                {
                    Array.Copy(source, y * size, flipped, (size - 1 - y) * size, size);      // images start at the bottom row, cube faces at the top
                }
                cube.SetPixels(flipped, (CubemapFace)face);
            }
            cube.filterMode = FilterMode.Trilinear;
            cube.anisoLevel = 4;
            cube.Apply(true, true);
            Destroy(strip);
            return cube;
        }

        /// <summary>The game rewrites both rotations whenever its clock moves, so the extra turn is applied once per rewrite.</summary>
        private void TurnSky()
        {
            TOD_Sky sky = TOD_Sky.Instance;
            if (sky == null || sky != preparedSky || sky.Stars.Position != TOD_StarsPositionType.Rotating)
            {
                return;
            }
            Transform space = sky.Components.SpaceTransform;
            if (space.localRotation == lastSpace)
            {
                return;
            }
            float hour = sky.Cycle.Hour < 12f ? sky.Cycle.Hour + 24f : sky.Cycle.Hour;
            lastSpace = space.localRotation * Quaternion.Euler(0f, hour * ExtraDegreesPerHour, 0f);
            space.localRotation = lastSpace;
            sky.Components.StarTransform.localRotation = lastSpace;
            if ((int)hour != reportedHour && reports < 4)
            {
                reports++;
                reportedHour = (int)hour;
                Report("sky turned at hour " + hour.ToString("0.00") + " by " + (hour * ExtraDegreesPerHour).ToString("0") + " extra degrees");
            }
        }

        private void PrepareLight()
        {
            TOD_Sky sky = TOD_Sky.Instance;
            if (sky != null && sky != litSky)
            {
                litSky = sky;
                sky.Day.AmbientMultiplier *= ShadowLight;
                                Report("shadow light " + sky.Day.AmbientMultiplier);
            }
            foreach (TOD_Scattering haze in FindObjectsByType<TOD_Scattering>(FindObjectsSortMode.None))
            {
                if (Array.IndexOf(hazes, haze) < 0)
                {
                    Report("haze " + haze.GlobalDensity + " falloff " + haze.HeightFalloff);
                    haze.GlobalDensity *= Haze;
                    Array.Resize(ref hazes, hazes.Length + 1);
                    hazes[hazes.Length - 1] = haze;
                }
            }
        }

        /// <summary>1 where the player looks at ground under open daylight, 0 at night and when he stands in a cave or looks into one.</summary>
        private float daylight;

        /// <summary>Torches painted the meadow around them yellow at noon. Under open daylight they are weak, in caves, before the mouth of one and at night as strong as before.</summary>
        private void PrepareTorches(Vector3 eye, Vector3 look)
        {
            TOD_Sky sky = TOD_Sky.Instance;
            byte sun, shade;
            if (body == null) body = FindAnyObjectByType<PlayerBody>();
            if (body == null || sky == null || SmoothGround.Broken || GameManager.WorldContext.World == null || !GameManager.WorldContext.World.MeshTracker.TryGetBakedLighting(new Pipliz.Vector3Int(eye), out sun, out shade))
            {
                daylight = 0f;
                return;
            }
            byte ahead = sun;
            for (int step = 1; step <= 8; step++)
            {
                Pipliz.Vector3Int at = new Pipliz.Vector3Int(eye + look * step);
                ushort type;
                byte next;
                if (!GameManager.WorldContext.World.TryGetTypeAt(at, out type) || type != 0 || !GameManager.WorldContext.World.MeshTracker.TryGetBakedLighting(at, out next, out shade)) break;
                ahead = next;
            }
            daylight = Mathf.MoveTowards(daylight, sky.LerpValue * Mathf.Min(Mathf.InverseLerp(200f, 250f, sun), Mathf.InverseLerp(100f, 230f, ahead)), Time.unscaledDeltaTime * 2f);
            Lighting.LightInstance torch = (Lighting.LightInstance)OwnLight.GetValue(body);
            Color full = (Color)OwnColour.GetValue(body) * 10f;                              // the game sets this every frame
            if (torch != null) torch.prop_LightColor = full * (1f - .75f * daylight);
        }

        private void PrepareCameras()
        {
            foreach (PlayerCamera player in FindObjectsByType<PlayerCamera>(FindObjectsSortMode.None))
            {
                VolumeProfile profile = player.GetRuntimeVolumeProfile();
                if (profile == null || !gradedProfiles.Add(profile.GetInstanceID()))
                {
                    continue;
                }
                List<string> existing = new List<string>();
                foreach (VolumeComponent component in profile.components)
                {
                    existing.Add(component.GetType().Name + (component.active ? "" : "(off)"));
                }
                Grade(profile);
                profiles.Add(profile);
                Report("camera " + player.name + " effects before: " + string.Join(",", existing.ToArray()));
            }
            foreach (PlayerCamera player in FindObjectsByType<PlayerCamera>(FindObjectsSortMode.None))
            {
                UniversalAdditionalCameraData data = player.GetComponent<UniversalAdditionalCameraData>();
                if (data != null && !data.renderPostProcessing)
                {
                    data.renderPostProcessing = true;                                        // the game's video menu switches it off with bloom and blur
                }
            }
            TOD_Sky sky = TOD_Sky.Instance;
            float night = sky == null ? 0f : 1f - sky.LerpValue;
            int season = sky == null ? 1 : Season(Day(sky));
            float grey = sky != null && Weather(Day(sky)) == 2 ? -10f : 0f;                   // overcast days look flatter
            foreach (WhiteBalance balance in balances)
            {
                balance.temperature.Override(Mathf.Lerp(4f + SeasonWarmth[season], -6f, night));    // warm days, cool moonlight
            }
            foreach (ColorAdjustments color in colors)
            {
                color.saturation.Override(Mathf.Lerp(1f + SeasonColour[season] + grey + (NaturalLook.On ? NaturalLook.Colour : 0f), -2f, night));
            }
        }

        private static T Get<T>(VolumeProfile profile) where T : VolumeComponent
        {
            T component;
            if (!profile.TryGet<T>(out component))
            {
                component = profile.Add<T>(false);
            }
            component.active = true;
            return component;
        }

        private void Grade(VolumeProfile profile)
        {
            ColorAdjustments color = Get<ColorAdjustments>(profile);
            color.contrast.Override(color.contrast.value + 14f);
            color.postExposure.Override(.08f);
            Tonemapping film = Get<Tonemapping>(profile);
            film.mode.Override(TonemappingMode.Neutral);
            // Neon greens and glaring oranges give the game its toy look: calm exactly those hues.
            Vector2 hues = new Vector2(0f, 1f);
            ColorCurves curves = Get<ColorCurves>(profile);
            curves.hueVsSat.Override(new TextureCurve(new Keyframe[] { new Keyframe(.02f, .46f), new Keyframe(.08f, .43f), new Keyframe(.16f, .45f), new Keyframe(.30f, .42f), new Keyframe(.42f, .43f), new Keyframe(.58f, .50f), new Keyframe(.80f, .48f) }, .5f, true, in hues));
            curves.hueVsHue.Override(new TextureCurve(new Keyframe[] { new Keyframe(.08f, .5f), new Keyframe(.30f, .482f), new Keyframe(.50f, .5f) }, .5f, true, in hues));
            LiftGammaGain levels = Get<LiftGammaGain>(profile);
            levels.lift.Override(new Vector4(1f, 1f, 1.02f, -.004f));
            levels.gamma.Override(new Vector4(1.01f, 1f, .99f, .02f));
            FilmGrain grain = Get<FilmGrain>(profile);
            grain.type.Override(FilmGrainLookup.Thin1);
            grain.intensity.Override(.10f);
            colors.Add(color);
            balances.Add(Get<WhiteBalance>(profile));
            Vignette vignette = Get<Vignette>(profile);
            vignette.intensity.Override(.20f);
            vignette.smoothness.Override(.55f);
            SplitToning toning = Get<SplitToning>(profile);
            toning.shadows.Override(new Color(.46f, .50f, .56f));
            toning.highlights.Override(new Color(.54f, .51f, .46f));
        }
    }
}
