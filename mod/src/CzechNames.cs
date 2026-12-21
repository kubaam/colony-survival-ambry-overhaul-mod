using System.Collections.Generic;
using System.IO;
using ModLoaderInterfaces;
using Newtonsoft.Json.Linq;
using NPC;
using Pipliz;
using Pipliz.Collections;

namespace AmbryColonists
{
    /// <summary>Gives colonists Czech names that match the model they are shown with. Saved names made by the game are replaced, names typed by players stay.</summary>
    public class CzechNames : IOnAssemblyLoaded, IOnGenerateNPCName, IAfterWorldLoad
    {
        private string[][] firstNames;
        private JArray surnames;

        public void OnAssemblyLoaded(string path)
        {
            JObject names = JObject.Parse(File.ReadAllText(Path.Combine(Path.GetDirectoryName(path), "names.json")));
            firstNames = new[] { names["male"].ToObject<string[]>(), names["female"].ToObject<string[]>() };
            surnames = (JArray)names["surnames"];
        }

        [ModLoader.ModCallback("ambrycolonists.names", 10000f)]
        public void OnGenerateNPCName(NPCNames.NamingContext context)
        {
            context.Result = NameOf(context.NPCID.id);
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
                    string[] parts = (npc.Name ?? "").Split(new[] { ' ' }, 2);
                    if (parts.Length < 2 || first.Contains(parts[0]) && NPCNames.Surnames.Contains(parts[1]))
                    {
                        npc.SetName(NameOf(npc.ID.id));
                        renamed++;
                    }
                }
            }
            Log.Write("Ambry Colonists: " + renamed + " colonists got Czech names");
        }

        private string NameOf(int id)
        {
            int female = PacketRewriter.VariantIndex(id) >> 1;             // looks are m1, m2, f1, f2
            uint mixed = unchecked((uint)id * 2246822519u);
            mixed ^= mixed >> 13;
            mixed = unchecked(mixed * 3266489917u);
            mixed ^= mixed >> 16;
            string[] first = firstNames[female];
            return first[mixed % (uint)first.Length] + " " + (string)surnames[(int)((mixed >> 8) % (uint)surnames.Count)][female];
        }
    }
}
