using System; using System.IO; using System.Collections.Generic; using System.Globalization; using UnityEngine; using UnityEngine.LowLevel;
namespace AmbryPhoto {
  /// <summary>Client side of Photo.cs, for the test copy only: moves the camera to the places in shot.txt and saves pictures.
  /// Runs just before Unity finishes the frame: later the queued models are gone, earlier the game has not handed them over, and a client without a window renders nothing by itself.</summary>
  public static class Booth {
    static readonly DateTime started = DateTime.UtcNow; static string[] lines; static Vector3 origin; static int at = 1, frame; static float until; static bool told, warm; static Transform holder; static RenderTexture rt;
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)] public static void Boot() {
      PlayerLoopSystem loop = PlayerLoop.GetCurrentPlayerLoop();
      for (int i = 0; i < loop.subSystemList.Length; i++) if (loop.subSystemList[i].type != null && loop.subSystemList[i].type.Name == "PostLateUpdate") {
        List<PlayerLoopSystem> steps = new List<PlayerLoopSystem>(loop.subSystemList[i].subSystemList); PlayerLoopSystem mine = new PlayerLoopSystem(); mine.type = typeof(Booth); mine.updateDelegate = Shoot;
        steps.Insert(steps.FindIndex(k => k.type != null && k.type.Name == "FinishFrameRendering"), mine); loop.subSystemList[i].subSystemList = steps.ToArray();
      }
      PlayerLoop.SetPlayerLoop(loop);
    }
    // "name x y z lx ly lz fov who": the camera keeps its place beside the nearest colonist whose type contains "who" (x to their right, z ahead); "!who" is anybody else, "who:walk" waits until they walk, otherwise they must stand still; "a|b" is either of two, "who:world" uses the axes of the world
    static NPC.NPCBase npc; static string who; static Vector3 body, before; static Quaternion facing = Quaternion.identity; static float still, late;
    static bool Follow(string wanted) {
      bool walk = wanted.EndsWith(":walk"), world = wanted.EndsWith(":world"), other = wanted[0] == '!'; string key = wanted.Split(':')[0].TrimStart('!'); Func<NPC.NPCBase, bool> fits = n => Array.Exists(key.Split('|'), n.Type.GetRawSettings().Key.Contains) != other;
      if (npc == null || !npc.Identifier.IsValidFull || !fits(npc)) {
        npc = null; float best = 40; still = Time.realtimeSinceStartup;
        foreach (NPC.NPCBase n in ((Dictionary<NPC.NPCID, NPC.NPCBase>)typeof(NPC.NPCManagerInternal).GetField("collection", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static).GetValue(null)).Values) { float d = (n.Position - origin).magnitude; if (d < best && fits(n)) { best = d; npc = n; } }
        if (npc == null) { if (body == Vector3.zero) body = origin; return false; }
      }
      who = npc.Type.GetRawSettings().Key; bool moves = (npc.Position - before).magnitude > .002f; before = body = npc.Position; facing = world ? Quaternion.identity : Quaternion.Euler(0, npc.Rotation.eulerAngles.y, 0);
      if (moves != walk) still = Time.realtimeSinceStartup; return Time.realtimeSinceStartup - still > (walk ? .3f : 1f);
    }
    static float F(string s) { return float.Parse(s, CultureInfo.InvariantCulture); }
    static void Shoot() {
      if (!told && Camera.main != null && Camera.main.name == "PlayerCamera") { told = true; File.WriteAllText("in_world", ""); }   // Photo.cs waits for this: a slow client is still loading when the stage is ready
      if (lines == null) { if (Time.frameCount % 30 != 0 || !File.Exists("shot.txt") || File.GetLastWriteTimeUtc("shot.txt") < started || File.Exists("shots_done")) return; lines = File.ReadAllLines("shot.txt"); string[] q = lines[0].Split(' '); origin = new Vector3(F(q[0]), F(q[1]), F(q[2])); if (rt == null) rt = new RenderTexture(2560, 1440, 24, RenderTextureFormat.ARGB32); }
      Camera cam = Camera.main; if (at >= lines.Length || cam == null || cam.name != "PlayerCamera") return;
      // culling stays on: switched off it hands the model renderer an empty map of visible chunks and every block model disappears. It starts at the player, so Photo.cs keeps the player on the stage.
      if (at == 1 && frame == 0 && holder == null) { foreach (MonoBehaviour b in cam.GetComponents<MonoBehaviour>()) if (b.GetType().Name.StartsWith("Cinemachine") || b.GetType().Name == "SmoothMouseLook") b.enabled = false; holder = new GameObject("AmbryBooth").transform; cam.transform.SetParent(holder, false); }
      string[] p = lines[at].Split(' '); Vector3 eye = new Vector3(F(p[1]), F(p[2]), F(p[3])), look = new Vector3(F(p[4]), F(p[5]), F(p[6])); bool ready = true;
      if (p.Length > 8) { ready = Follow(p[8]); eye = body + facing * eye; look = body + facing * look; } else { eye += origin; look += origin; }
      cam.targetTexture = rt; cam.fieldOfView = p.Length > 7 ? F(p[7]) : 50; cam.nearClipPlane = .03f; holder.position = FloatingOrigin.RealToFake(eye); holder.rotation = Quaternion.LookRotation(look - eye); cam.transform.localPosition = Vector3.zero; cam.transform.localRotation = Quaternion.identity;   // the game puts the camera back to the middle of its parent every frame and picks the models to draw from there, so the parent stands where the picture is taken
      if (frame++ == 0) { until = Time.realtimeSinceStartup + (at == 1 && !warm ? 4 : 1.5f); late = until + (warm ? 25 : 90); warm = true; }
      cam.Render(); if (Time.realtimeSinceStartup < until || frame < 8 || !ready && Time.realtimeSinceStartup < late) return;      // the game hands models over only to a camera that rendered in the frame before, and a first frame can take longer than the wait                              // the game works out visible chunks in the background
      RenderTexture.active = rt; Texture2D t = new Texture2D(rt.width, rt.height, TextureFormat.RGB24, false); t.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0); t.Apply(); RenderTexture.active = null; File.WriteAllBytes(p[0] + ".png", t.EncodeToPNG()); UnityEngine.Object.Destroy(t);
      if (p.Length > 8) File.AppendAllText("booth.txt", p[0] + (ready ? " " : " NOT READY ") + who + " at " + body.ToString("F2") + " turned " + facing.eulerAngles.y.ToString("0") + "\n");
      frame = 0; at++; if (at >= lines.Length || p.Length < 9 || !lines[at].EndsWith(" " + p[8])) npc = null; if (at >= lines.Length) { cam.targetTexture = null; File.WriteAllText("shots_done", ""); lines = null; at = 1; body = Vector3.zero; }
    }
  }
}
