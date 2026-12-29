using System.Collections.Generic;
using System.IO;
using ModLoaderInterfaces;
using Newtonsoft.Json.Linq;
using NPC;
using Pipliz;
using Pipliz.Collections;

namespace AmbryColonists
{
    /// <summary>Gives colonists names that match the model they are shown with, in the language set in names.json (English by default, or Czech).
    /// Names made by the game, or by this mod in the other language, are replaced; names typed by players stay.</summary>
    public class ColonistNames : IOnAssemblyLoaded, IOnGenerateNPCName, IAfterWorldLoad
    {
        private NameSet chosen, other;
        private string language;

        private class NameSet
        {
            public string[][] First;
            public JArray Surnames;

            public NameSet(JToken set)
            {
                First = new[] { set["male"].ToObject<string[]>(), set["female"].ToObject<string[]>() };
                Surnames = (JArray)set["surnames"];
            }
        }

        public void OnAssemblyLoaded(string path)
        {
            JObject names = JObject.Parse(File.ReadAllText(Path.Combine(Path.GetDirectoryName(path), "names.json")));
            language = (string)names["language"] == "cs" ? "cs" : "en";
            chosen = new NameSet(names[language]);
            other = new NameSet(names[language == "cs" ? "en" : "cs"]);
        }

        [ModLoader.ModCallback("ambrycolonists.names", 10000f)]
        public void OnGenerateNPCName(NPCNames.NamingContext context)
        {
            context.Result = NameOf(chosen, context.NPCID.id);
        }

        [ModLoader.ModCallback("ambrycolonists.rename")]
        public void AfterWorldLoad()
        {
            HashSet<string> first = new HashSet<string>(NPCNames.FirstNames);
            int renamed = 0;
            Hashmap<ColonyID, Colony>.ValueEnumerator colonies = ServerManager.ColonyTracker.ColoniesByID.GetValueEnumerator();
            while (colonies.MoveNext())
            {
                foreach (NPCBase npc in colonies.Current.Followers)
                {
                    string name = npc.Name ?? "";
                    string[] parts = name.Split(new[] { ' ' }, 2);
                    bool byGame = parts.Length < 2 || first.Contains(parts[0]) && NPCNames.Surnames.Contains(parts[1]);
                    if (byGame || name == NameOf(other, npc.ID.id))
                    {
                        npc.SetName(NameOf(chosen, npc.ID.id));
                        renamed++;
                    }
                }
            }
            Log.Write("Ambry Colonists: " + renamed + " colonists got " + (language == "cs" ? "Czech" : "English") + " names");
        }

        private static string NameOf(NameSet set, int id)
        {
            int female = PacketRewriter.VariantIndex(id) >> 1;             // looks are m1, m2, f1, f2
            uint mixed = unchecked((uint)id * 2246822519u);
            mixed ^= mixed >> 13;
            mixed = unchecked(mixed * 3266489917u);
            mixed ^= mixed >> 16;
            string[] first = set.First[female];
            return first[mixed % (uint)first.Length] + " " + (string)set.Surnames[(int)((mixed >> 8) % (uint)set.Surnames.Count)][female];
        }
    }
}
