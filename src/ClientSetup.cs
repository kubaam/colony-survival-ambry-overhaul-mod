using System;
using System.IO;
using ModLoaderInterfaces;
using Pipliz;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace AmbryColonists
{
    /// <summary>
    /// Switches the client add-on on by itself. The game runs mod code only in the server, so the server, which starts from the
    /// same game folder as the client of whoever hosts, copies the small loader into the client and registers it.
    /// It works from the next start of the game. Someone who only joins runs no code of this mod and keeps the plain look.
    /// client/install.ps1 does the same by hand; its -Remove leaves client/off.txt in the mod folder, which is respected here until the folder is replaced.
    /// </summary>
    public class ClientSetup : IOnAssemblyLoaded
    {
        private const string Data = "colonyclient_Data";
        private const string Loader = "AmbryVisuals";

        public void OnAssemblyLoaded(string path)
        {
            try
            {
                string result = Install(Path.Combine(Path.GetDirectoryName(path), "client/" + Loader + ".dll"));
                if (result != null)
                {
                    Log.Write("Ambry Colonists: client add-on " + result);
                }
            }
            catch (IOException exception)                                                    // the running client holds an older loader: next start
            {
                Log.Write("Ambry Colonists: client add-on not updated now (" + exception.Message + "), it will be at the next start");
            }
            catch (UnauthorizedAccessException exception)
            {
                Log.Write("Ambry Colonists: no right to write the client add-on into " + Data + " (" + exception.Message + ")");
            }
            catch (JsonException exception)
            {
                Log.Write("Ambry Colonists: the client's list of assemblies cannot be read, add-on left alone (" + exception.Message + ")");
            }
        }

        /// <summary>Returns what was done, or null when nothing had to be.</summary>
        public static string Install(string source)
        {
            if (!Directory.Exists(Path.Combine(Data, "Managed")) || !File.Exists(source) || File.Exists(Path.Combine(Path.GetDirectoryName(source), "off.txt")))
            {
                return null;
            }
            string done = null;
            string target = Path.Combine(Data, "Managed/" + Loader + ".dll");
            byte[] wanted = File.ReadAllBytes(source);
            if (!File.Exists(target) || !Same(File.ReadAllBytes(target), wanted))
            {
                if (File.Exists(target))                                                    // a running client holds the old file: it cannot be overwritten, but it can be renamed
                {
                    File.Delete(target + ".ambryold");
                    File.Move(target, target + ".ambryold");
                }
                File.WriteAllBytes(target, wanted);
                done = "loader copied";
            }
            string assemblies = Path.Combine(Data, "ScriptingAssemblies.json"), starts = Path.Combine(Data, "RuntimeInitializeOnLoads.json");
            JObject list = JObject.Parse(File.ReadAllText(assemblies));
            JArray names = (JArray)list["names"], types = (JArray)list["types"];
            bool listed = false;
            foreach (JToken name in names)
            {
                listed |= (string)name == Loader + ".dll";
            }
            if (!listed)
            {
                names.Add(Loader + ".dll");
                types.Add(16);
                Save(assemblies, list.ToString(Formatting.None));
                done = "registered";
            }
            JObject boot = JObject.Parse(File.ReadAllText(starts));
            JArray root = (JArray)boot["root"];
            bool started = false;
            foreach (JToken entry in root)
            {
                started |= (string)entry["assemblyName"] == Loader;
            }
            if (!started)
            {
                root.Add(new JObject { { "assemblyName", Loader }, { "nameSpace", "AmbryVisuals" }, { "className", "Visuals" }, { "methodName", "Boot" }, { "loadTypes", 0 }, { "isUnityClass", false } });
                Save(starts, boot.ToString(Formatting.None));
                done = "registered";
            }
            return done == null ? null : done + ", active from the next start of the game";
        }

        /// <summary>Written beside the file and swapped in, so a crash never leaves the game with half a list.</summary>
        private static void Save(string file, string text)
        {
            File.WriteAllText(file + ".ambrytmp", text);
            File.Replace(file + ".ambrytmp", file, null);
        }

        private static bool Same(byte[] a, byte[] b)
        {
            if (a.Length != b.Length)
            {
                return false;
            }
            for (int i = 0; i < a.Length; i++)
            {
                if (a[i] != b[i])
                {
                    return false;
                }
            }
            return true;
        }
    }
}
