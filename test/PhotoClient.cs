using System; using System.IO; using System.Collections.Generic; using System.Globalization; using UnityEngine; using UnityEngine.LowLevel;
namespace AmbryPhoto {
  /// <summary>Client side of Photo.cs, for the test copy only: moves the camera to the places in shot.txt and saves pictures.
  /// Runs just before Unity finishes the frame: later the queued models are gone, earlier the game has not handed them over, and a client without a window renders nothing by itself.</summary>
  public static class Booth {
    static readonly DateTime started = DateTime.UtcNow; static string[] lines; static Vector3 origin; static int at = 1, frame; static float until; static bool told; static RenderTexture rt;
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)] public static void Boot() {
      PlayerLoopSystem loop = PlayerLoop.GetCurrentPlayerLoop();
      for (int i = 0; i < loop.subSystemList.Length; i++) if (loop.subSystemList[i].type != null && loop.subSystemList[i].type.Name == "PostLateUpdate") {
        List<PlayerLoopSystem> steps = new List<PlayerLoopSystem>(loop.subSystemList[i].subSystemList); PlayerLoopSystem mine = new PlayerLoopSystem(); mine.type = typeof(Booth); mine.updateDelegate = Shoot;
        steps.Insert(steps.FindIndex(k => k.type != null && k.type.Name == "FinishFrameRendering"), mine); loop.subSystemList[i].subSystemList = steps.ToArray();
      }
      PlayerLoop.SetPlayerLoop(loop);
    }
    static float F(string s) { return float.Parse(s, CultureInfo.InvariantCulture); }
    static void Shoot() {
      if (!told && Camera.main != null && Camera.main.name == "PlayerCamera") { told = true; File.WriteAllText("in_world", ""); }   // Photo.cs waits for this: a slow client is still loading when the stage is ready
      if (lines == null) { if (Time.frameCount % 30 != 0 || !File.Exists("shot.txt") || File.GetLastWriteTimeUtc("shot.txt") < started) return; lines = File.ReadAllLines("shot.txt"); string[] q = lines[0].Split(' '); origin = new Vector3(F(q[0]), F(q[1]), F(q[2])); rt = new RenderTexture(2560, 1440, 24, RenderTextureFormat.ARGB32); }
      Camera cam = Camera.main; if (at >= lines.Length || cam == null || cam.name != "PlayerCamera") return;
      global::Culling.CullingManager.IsEnabled = false;                          // it counts visible chunks from the player, not from this camera
      if (at == 1 && frame == 0) { foreach (MonoBehaviour b in cam.GetComponents<MonoBehaviour>()) if (b.GetType().Name.StartsWith("Cinemachine")) b.enabled = false; cam.transform.SetParent(null, true); }
      string[] p = lines[at].Split(' '); Vector3 eye = origin + new Vector3(F(p[1]), F(p[2]), F(p[3])), look = origin + new Vector3(F(p[4]), F(p[5]), F(p[6]));
      cam.targetTexture = rt; cam.fieldOfView = p.Length > 7 ? F(p[7]) : 50; cam.nearClipPlane = .03f; cam.transform.position = FloatingOrigin.RealToFake(eye); cam.transform.rotation = Quaternion.LookRotation(look - eye);
      if (frame++ == 0) until = Time.realtimeSinceStartup + 4;
      cam.Render(); if (Time.realtimeSinceStartup < until || frame < 8) return;      // the game hands models over only to a camera that rendered in the frame before, and a first frame can take longer than the wait                              // the game works out visible chunks in the background
      RenderTexture.active = rt; Texture2D t = new Texture2D(rt.width, rt.height, TextureFormat.RGB24, false); t.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0); t.Apply(); RenderTexture.active = null; File.WriteAllBytes(p[0] + ".png", t.EncodeToPNG()); UnityEngine.Object.Destroy(t);
      frame = 0; at++; if (at >= lines.Length) { cam.targetTexture = null; File.WriteAllText("shots_done", ""); }
    }
  }
}
