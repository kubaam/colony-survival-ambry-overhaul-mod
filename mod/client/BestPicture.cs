using System.IO;
using Pipliz.UI.SettingsMenu;
using UnityEngine;

namespace AmbryVisuals
{
    /// <summary>
    /// The first start with the add-on turns every picture setting of the game to its maximum, once. A player who lowers them
    /// afterwards keeps the choice: the marker lies beside the game's own settings, so replacing the mod does not reset it.
    /// </summary>
    public static class BestPicture
    {
        private const string Marker = "gamedata/savegames/ambry_best_picture.txt";
        private static bool settled;

        /// <summary>Returns true when the settings were changed now.</summary>
        public static bool SetOnce()
        {
            if (settled || SettingsVideo.FieldOfView <= 0 || SettingsVideo.ScreenResolution.x <= 0)   // the game has not read its settings yet
            {
                return false;
            }
            settled = true;
            if (File.Exists(Marker))
            {
                return false;
            }
            SettingsVideo.SettingsCombination best = new SettingsVideo.SettingsCombination(SettingsVideo.SettingsCombination.EPreset.Maximum);
            best.ParticleEffectCount = SettingsVideo.EParticleEffects.VeryHigh;             // the game's own preset stops one step short of these two
            best.Ragdoll = SettingsVideo.ERagdoll.VeryHigh;
            SettingsVideo.ActiveSettings = best;
            SettingsVideo.Apply();                                                          // also saves them
            File.WriteAllText(Marker, "Ambry Colonists set all picture settings to maximum once. Delete this file to do it again at the next start.");
            return true;
        }
    }
}
