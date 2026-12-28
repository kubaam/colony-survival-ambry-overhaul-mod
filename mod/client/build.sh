# Builds the client add-on: AmbryVisuals.dll is the small loader that install.ps1 or the server mod copies into the game,
# AmbryLook.dll is the add-on itself, read by the loader from the mod folder. build.py puts both into the mod.
set -e; cd "$(dirname "$0")"; CSC=/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe
M="$CS_GAME"/colonyclient_Data/Managed; R=(); for d in mscorlib netstandard System System.Core Assembly-CSharp TimeOfDay Unity.RenderPipelines.Core.Runtime Unity.RenderPipelines.Universal.Runtime Pipliz Unity.Mathematics Unity.InputSystem $(cd "$M"; ls UnityEngine*.dll | sed 's/.dll//'); do [ -f "$M/$d.dll" ] && R+=("-r:$(cygpath -w "$M/$d.dll")"); done
"$CSC" -nologo -noconfig -nostdlib -nowarn:1701 -target:library -optimize+ -out:AmbryLook.dll "${R[@]}" AmbryVisuals.cs Meadow.cs Foley.cs Counter.cs HempLook.cs
"$CSC" -nologo -noconfig -nostdlib -nowarn:1701 -target:library -optimize+ -out:AmbryVisuals.dll "${R[@]}" Loader.cs
