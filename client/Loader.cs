using System;
using System.IO;
using System.Reflection;
using UnityEngine;

namespace AmbryVisuals
{
    /// <summary>
    /// The only file of the add-on that lives in the game itself (colonyclient_Data/Managed/AmbryVisuals.dll).
    /// The game cannot load client code from mods, so this small loader does it: it reads AmbryLook.dll from the mod folder
    /// and starts it. Replacing the mod folder therefore updates the add-on; nothing has to be registered again.
    /// </summary>
    public static class Visuals
    {
        /// <summary>Full paths: the game corrects its working directory only after this code has run.</summary>
        private static readonly string Game = Path.GetDirectoryName(Application.dataPath);
        private static readonly string LogFile = Path.Combine(Game, "gamedata/logs/ambry_visuals.txt");

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        public static void Boot()
        {
            try
            {
                string mods = Path.Combine(Game, "gamedata/mods");
                string[] found = Directory.Exists(mods) ? Directory.GetFiles(mods, "AmbryLook.dll", SearchOption.AllDirectories) : new string[0];
                if (found.Length == 0)
                {
                    Report("loader: no AmbryLook.dll under gamedata/mods, the add-on stays off");
                    return;
                }
                Assembly look = Assembly.Load(File.ReadAllBytes(found[0]));                  // from memory, so the mod folder can be replaced while the game runs
                look.GetType("AmbryVisuals.Visuals", true).GetMethod("Boot", BindingFlags.Public | BindingFlags.Static).Invoke(null, null);
            }
            catch (Exception exception)                                                      // a broken add-on must never stop the game from starting
            {
                Report("loader disabled: " + exception);
            }
        }

        private static void Report(string text)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(LogFile));
            File.AppendAllText(LogFile, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss ") + text + "\n");
        }
    }
}
