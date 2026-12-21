using System;
using System.Collections.Generic;
using System.IO;
using ModLoaderInterfaces;
using Newtonsoft.Json.Linq;
using Pipliz;

namespace AmbryColonists
{
    /// <summary>
    /// Points every block type at the mod's refined model of the same game mesh, including types made by the game's scripts.
    /// blockmodels.json maps "gamedata/meshes/x.ply" (plus "|colour rules" for recoloured meshes) to a file in meshes/blocks.
    /// </summary>
    public class BlockModels : IOnAssemblyLoaded, IAfterAddingBaseTypes
    {
        private const int MaxParents = 32;
        private string folder;

        public void OnAssemblyLoaded(string path)
        {
            folder = Path.GetDirectoryName(path);
        }

        [ModLoader.ModCallback("ambrycolonists.blockmodels", 10000f)]
        public void AfterAddingBaseTypes(Dictionary<string, ItemTypesServer.ItemTypeRaw> types)
        {
            JObject models = JObject.Parse(File.ReadAllText(Path.Combine(folder, "blockmodels.json")));
            string root = "./" + folder.Substring(Environment.CurrentDirectory.Length).Replace('\\', '/').Trim('/') + "/meshes/blocks/";
            List<KeyValuePair<JObject, string>> changes = new List<KeyValuePair<JObject, string>>();
            foreach (KeyValuePair<string, ItemTypesServer.ItemTypeRaw> type in types)
            {
                JToken mesh = Find(types, type.Key, "mesh");
                string path = mesh is JObject ? (string)mesh["path"] : (string)mesh;
                if (path == null)
                {
                    continue;
                }
                string key = path.Replace('\\', '/');
                key = key.StartsWith("./", StringComparison.Ordinal) ? key.Substring(2) : key;
                JObject custom = Find(types, type.Key, "customData") as JObject;
                JArray colors = custom == null ? null : custom["colors"] as JArray;
                JToken model = models[key] ?? (colors == null ? null : models[key + "|" + string.Join(",", colors.ToObject<string[]>())]);
                if (model != null)
                {
                    changes.Add(new KeyValuePair<JObject, string>(type.Value.description, root + (string)model));
                }
            }
            foreach (KeyValuePair<JObject, string> change in changes)
            {
                JObject own = change.Key["mesh"] as JObject;
                if (own != null)
                {
                    own["path"] = change.Value;
                }
                else if (change.Key["mesh"] != null)
                {
                    change.Key["mesh"] = change.Value;
                }
            }
            // Types that inherit a recoloured mesh have no own entry; their parent carries the same colours and was changed above.
            Log.Write(string.Format("Ambry Colonists: {0} block types use refined models", changes.Count));
        }

        private static JToken Find(Dictionary<string, ItemTypesServer.ItemTypeRaw> types, string name, string property)
        {
            for (int i = 0; i < MaxParents && name != null; i++)
            {
                ItemTypesServer.ItemTypeRaw type;
                if (!types.TryGetValue(name, out type) || type.description == null)
                {
                    return null;
                }
                JToken value = type.description[property];
                if (value != null)
                {
                    return value.Type == JTokenType.Null ? null : value;
                }
                name = (string)type.description["parentType"];
            }
            return null;
        }
    }
}
