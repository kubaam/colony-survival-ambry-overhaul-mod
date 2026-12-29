# Builds the client add-on: AmbryVisuals.dll is the small loader that install.ps1 or the server mod copies into the game,
# AmbryLook.dll is the add-on itself, read by the loader from the mod folder. build.py puts both into the mod.
set -e; cd "$(dirname "$0")"; CSC="${CSC:-/c/Program Files (x86)/Microsoft Visual Studio/2019/BuildTools/MSBuild/Current/Bin/Roslyn/csc.exe}"   # the old compiler of Windows cannot read the game's native lists
M="$CS_GAME"/colonyclient_Data/Managed; R=(); for d in mscorlib netstandard System System.Core Assembly-CSharp Assembly-CSharp-firstpass TimeOfDay Unity.RenderPipelines.Core.Runtime Unity.RenderPipelines.Universal.Runtime Pipliz Unity.Mathematics Unity.Collections Unity.Burst Unity.InputSystem $(cd "$M"; ls UnityEngine*.dll | sed 's/.dll//'); do [ -f "$M/$d.dll" ] && R+=("-r:$(cygpath -w "$M/$d.dll")"); done
"$CSC" -nologo -noconfig -nostdlib -nowarn:1701 -target:library -optimize+ -pathmap:"$(cygpath -w "$PWD")=client" -unsafe -out:AmbryLook.dll -langversion:8.0 "${R[@]}" AmbryVisuals.cs Meadow.cs Foley.cs Counter.cs BestPicture.cs HempLook.cs SmoothPeople.cs SmoothGround.cs Footing.cs Stride.cs Marker.cs NaturalLook.cs Trees.cs PhotoSurfaces.cs RealWater.cs
"$CSC" -nologo -noconfig -nostdlib -nowarn:1701 -target:library -optimize+ -pathmap:"$(cygpath -w "$PWD")=client" -out:AmbryVisuals.dll "${R[@]}" Loader.cs
(python shader/ground.py && python shader/chips.py) & A=$!; python shader/trees.py & B=$!; python shader/water.py & C=$!   # chips.py runs part of ground.py and shares its work files
wait $A; wait $B; wait $C
