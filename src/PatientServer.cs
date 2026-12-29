using System.Collections.Generic;
using ModLoaderInterfaces;
using MeshedObjects;
using NPC;
using Pipliz;
using Shared.Networking;
using UnityEngine;

namespace AmbryColonists
{
    /// <summary>
    /// A joining client is silent while it downloads and unpacks the models, and the server drops silent players after 30 seconds.
    /// New players therefore count as active until their first own movement message. A player whose game hangs later on would go
    /// on walking on the spot for everybody else, so they are shown standing as soon as the messages stop.
    /// </summary>
    public class PatientServer : IOnPlayerConnectedEarly, IOnPlayerDisconnected, IOnPlayerMoved2, IOnUpdate
    {
        private const double Patience = 1800;                    // 288 MB of models take 6.5 minutes at 6 Mbit/s and 26 at 1.5; a closed connection still ends at once
        private const double Silence = 1;                      // clients send their position every 0.16 s, even when standing
        private const int Radius = 150;

        private struct Presence
        {
            public double LastMessage;
            public int StopsSent;
        }

        private readonly Dictionary<Players.Player, double> joining = new Dictionary<Players.Player, double>();
        private readonly Dictionary<Players.Player, Presence> present = new Dictionary<Players.Player, Presence>();
        private readonly List<Players.Player> changed = new List<Players.Player>();

        private static double Now
        {
            get { return Pipliz.Time.SecondsSinceStartDoubleThisFrame; }
        }

        public void OnPlayerConnectedEarly(Players.Player player)
        {
            joining[player] = Now;
        }

        public void OnPlayerDisconnected(Players.Player player)
        {
            joining.Remove(player);
            present.Remove(player);
        }

        public void OnPlayerMoved2(Players.Player player, Vector3 oldStandingLocation, Vector3 oldCameraLocation)
        {
            joining.Remove(player);
            present[player] = new Presence { LastMessage = Now };
        }

        [ModLoader.ModCallback("ambrycolonists.patience")]
        public void OnUpdate()
        {
            changed.Clear();
            foreach (KeyValuePair<Players.Player, double> pair in joining)
            {
                pair.Key.LastNetworkActivity = Now;
                if (Now - pair.Value > Patience)
                {
                    changed.Add(pair.Key);
                }
            }
            for (int i = 0; i < changed.Count; i++)
            {
                joining.Remove(changed[i]);
            }
            changed.Clear();
            foreach (KeyValuePair<Players.Player, Presence> pair in present)
            {
                if (pair.Value.StopsSent < 2 && Now - pair.Value.LastMessage > Silence * (1 + pair.Value.StopsSent))
                {
                    changed.Add(pair.Key);
                }
            }
            for (int i = 0; i < changed.Count; i++)
            {
                Presence presence = present[changed[i]];
                presence.StopsSent++;
                present[changed[i]] = presence;
                SendStanding(changed[i]);
            }
        }

        /// <summary>Same message as Players.Player.UpdatePosition. Two equal positions in a row make the other clients show the player standing.</summary>
        private static void SendStanding(Players.Player player)
        {
            MeshedVehicleDescription vehicle;
            if (MeshedObjectManager.TryGetVehicle(player, out vehicle))
            {
                return;                                        // riders never walk
            }
            Vector3 angles = player.Rotation.eulerAngles;
            using (ByteBuilder message = ByteBuilder.Get())
            {
                message.Write(ClientMessageType.PlayerUpdate);
                message.WriteVariable(player.ID.ID.ID);
                message.Write(NPCType.GetByKeyNameOrDefault("pipliz.networkplayer").Type);
                message.Write(player.PositionStanding);
                message.WriteVariable((uint)angles.x);
                message.WriteVariable((uint)angles.y);
                message.WriteVariable((uint)angles.z);
                message.Write(false);
                message.Write(false);
                message.Write(player.IsCrouched);
                Players.SendToNearbyBut(player.PositionVoxelStanding, message, player, Radius);
            }
        }
    }
}
