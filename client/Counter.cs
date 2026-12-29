using System.Globalization;
using UnityEngine;
using UnityEngine.InputSystem;

namespace AmbryVisuals
{
    /// <summary>Small frame counter in the bottom right corner, the only one the game leaves empty: average frames per second and the longest frame. F3 hides it, for good.</summary>
    public class Counter : MonoBehaviour
    {
        private const string Setting = "AmbryVisuals.Fps";
        private const float Period = .5f;

        private GUIStyle style;
        private string text = "";
        private Color color;
        private bool shown;
        private int frames;
        private float elapsed;
        private float longest;

        private void Awake()
        {
            useGUILayout = false;
            shown = PlayerPrefs.GetInt(Setting, 1) != 0;
        }

        private void Update()
        {
            Keyboard keyboard = Keyboard.current;
            if (keyboard != null && keyboard.f3Key.wasPressedThisFrame)
            {
                shown = !shown;
                PlayerPrefs.SetInt(Setting, shown ? 1 : 0);
            }
            float frame = Time.unscaledDeltaTime;
            frames++;
            elapsed += frame;
            longest = Mathf.Max(longest, frame);
            if (elapsed < Period)
            {
                return;
            }
            float rate = frames / elapsed;
            text = rate.ToString("0", CultureInfo.InvariantCulture) + " FPS   " + (longest * 1000f).ToString("0", CultureInfo.InvariantCulture) + " ms";
            color = rate >= 50f ? new Color(.75f, .95f, .75f, .75f) : rate >= 30f ? new Color(1f, .85f, .45f, .85f) : new Color(1f, .5f, .4f, .95f);
            frames = 0;
            elapsed = longest = 0f;
        }

        private void OnGUI()
        {
            if (!shown || Event.current.type != EventType.Repaint)
            {
                return;
            }
            if (style == null)
            {
                style = new GUIStyle(GUI.skin.label) { alignment = TextAnchor.LowerRight };
            }
            style.fontSize = Mathf.Max(11, Screen.height / 90);
            Rect place = new Rect(Screen.width - 206f, Screen.height - style.fontSize * 2f - 2f, 200f, style.fontSize * 2f);
            style.normal.textColor = new Color(0f, 0f, 0f, color.a);
            GUI.Label(new Rect(place.x + 1f, place.y + 1f, place.width, place.height), text, style);
            style.normal.textColor = color;
            GUI.Label(place, text, style);
        }
    }
}
