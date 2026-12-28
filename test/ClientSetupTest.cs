using System; using System.IO; using Newtonsoft.Json.Linq; using AmbryColonists;
/// <summary>Checks the self-installation of the client add-on in an empty folder. usage: ClientSetupTest.exe; run by clientsetup.sh.</summary>
static class ClientSetupTest {
  static int bad; static void Check(string what, bool ok) { if (!ok) bad++; Console.WriteLine((ok ? "ok   " : "FAIL ") + what); }
  static int Ours(string file, string list, string key) { int n = 0; foreach (JToken t in (JArray)JObject.Parse(File.ReadAllText(file))[list]) if ((key == null ? (string)t : (string)t[key]).StartsWith("AmbryVisuals")) n++; return n; }
  static int Main(string[] a) {
    string D = "colonyclient_Data", A = D + "/ScriptingAssemblies.json", B = D + "/RuntimeInitializeOnLoads.json", T = D + "/Managed/AmbryVisuals.dll", S = "mod/client/AmbryVisuals.dll";
    Directory.CreateDirectory(D + "/Managed"); Directory.CreateDirectory("mod/client"); File.WriteAllText(A, "{\"names\":[\"Game.dll\"],\"types\":[2]}"); File.WriteAllText(B, "{\"root\":[{\"assemblyName\":\"Game\"}]}"); File.Copy(a[0], S);
    Check("first start installs", ClientSetup.Install(S) != null && File.Exists(T) && Ours(A, "names", null) == 1 && Ours(B, "root", "assemblyName") == 1);
    JObject l = JObject.Parse(File.ReadAllText(A)); Check("game's entries kept, lists equally long", (string)l["names"][0] == "Game.dll" && ((JArray)l["names"]).Count == ((JArray)l["types"]).Count);
    Check("second start changes nothing", ClientSetup.Install(S) == null && Ours(A, "names", null) == 1);
    File.Copy(a[1], T, true); System.Reflection.Assembly.LoadFrom(Path.GetFullPath(T));
    bool held = false; try { File.WriteAllBytes(T, new byte[1]); } catch (IOException) { held = true; } Check("the older loader is in use", held);
    Check("an older loader in use is replaced", ClientSetup.Install(S) != null && new FileInfo(T).Length == new FileInfo(S).Length);
    File.WriteAllText("mod/client/off.txt", ""); File.Delete(T); Check("switched off by hand stays off", ClientSetup.Install(S) == null && !File.Exists(T));
    File.Delete("mod/client/off.txt"); Check("a replaced mod folder switches it on again", ClientSetup.Install(S) != null && File.Exists(T));
    Check("no temporary files left", Directory.GetFiles(D, "*.ambrytmp").Length == 0); return bad;
  }
}
