using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace AmbryVisuals
{
    /// <summary>Deeper contact shadows, air that thickens in the valleys and a film curve. Off gives back the picture the add-on had before.</summary>
    public static class NaturalLook
    {
        private const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;

        /// <summary>The smooth ground and this picture belong together: without the one the other goes too.</summary>
        public static bool On => !SmoothGround.Broken;
        public const float Shade = 1.2f, ShadeRadius = .8f, Air = 2f, AirFalloff = .02f, Exposure = .15f, Contrast = 32f, Colour = 12f, Curve = 1f, Film = 0f;

        private static readonly Dictionary<TOD_Scattering, Vector2> airs = new Dictionary<TOD_Scattering, Vector2>();
        private static readonly Dictionary<ColorAdjustments, float> contrasts = new Dictionary<ColorAdjustments, float>();
        private static object shadows;
        private static float gameShade, gameRadius;

        public static void Apply(TOD_Scattering[] hazes, List<ColorAdjustments> colors, IEnumerable<VolumeProfile> profiles)
        {
            foreach (TOD_Scattering haze in hazes)
            {
                if (haze == null) continue;
                if (!airs.ContainsKey(haze)) airs[haze] = new Vector2(haze.GlobalDensity, haze.HeightFalloff);
                haze.GlobalDensity = airs[haze].x * (On ? Air : 1f);
                haze.HeightFalloff = On ? AirFalloff : airs[haze].y;
            }
            foreach (ColorAdjustments color in colors)
            {
                if (!contrasts.ContainsKey(color)) contrasts[color] = color.contrast.value;
                color.contrast.Override(contrasts[color] + (On ? Contrast - 14f : 0f));
                color.postExposure.Override(On ? Exposure : .08f);
            }
            foreach (VolumeProfile profile in profiles)
            {
                Tonemapping film;
                if (profile != null && profile.TryGet(out film)) film.mode.Override(On && Film > 0 ? TonemappingMode.ACES : TonemappingMode.Neutral);
                ColorCurves curves;
                if (profile != null && profile.TryGet(out curves)) curves.hueVsSat.overrideState = !On || Curve > 0;
            }
            if (shadows == null) shadows = FindShadows();
            if (shadows != null)
            {
                Write("Intensity", On ? Shade : gameShade);
                Write("Radius", On ? ShadeRadius : gameRadius);
            }
        }

        private static void Write(string field, float value)
        {
            shadows.GetType().GetField(field, Any).SetValue(shadows, value);
        }

        private static object FindShadows()
        {
            FieldInfo list = typeof(UniversalRenderPipelineAsset).GetField("m_RendererDataList", Any);
            foreach (ScriptableRendererData data in (ScriptableRendererData[])list.GetValue(UniversalRenderPipeline.asset))
            {
                foreach (ScriptableRendererFeature feature in data.rendererFeatures)
                {
                    if (feature is ScreenSpaceAmbientOcclusion)
                    {
                        object found = typeof(ScreenSpaceAmbientOcclusion).GetField("m_Settings", Any).GetValue(feature);
                        gameShade = (float)found.GetType().GetField("Intensity", Any).GetValue(found);
                        gameRadius = (float)found.GetType().GetField("Radius", Any).GetValue(found);
                        return found;
                    }
                }
            }
            return null;
        }
    }
}
