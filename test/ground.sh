# Checks in the TEST COPY ($CS_TEST), never in the live game, that the smooth ground is closed wherever the cubes are, and walks over it.
# usage: CS_GAME=... CS_TEST=... CS_WORLD=... bash ground.sh PLAN [seconds]   (photo.sh must have been run once; the mod must be in the copy)
# lines of PLAN: many FILE (blocks to set) | walk NAME fromX fromY fromZ toX toZ seconds [j: jump when stuck] | dump NAME x y z nx ny nz | audit NAME x0 x1 z0 z1 | eye x y z tx ty tz | shot NAME | frames NAME | bench | fake x0 x1 z count
# results: engine.txt in the copy; walk_NAME.csv has feet, eye offset and drawn height of every frame. A dump and an audit of the same place go through GroundCheck.
set -eu; HERE="$(cd "$(dirname "$0")" && pwd)"; [ "$(realpath "$CS_GAME")" != "$(realpath "$CS_TEST")" ]
CSC="${CSC:-/c/Program Files (x86)/Microsoft Visual Studio/2019/BuildTools/MSBuild/Current/Bin/Roslyn/csc.exe}"; M="$CS_TEST/colonyclient_Data/Managed"; R=()
for d in mscorlib netstandard System System.Core Assembly-CSharp Assembly-CSharp-firstpass TimeOfDay Unity.RenderPipelines.Core.Runtime Unity.RenderPipelines.Universal.Runtime Pipliz Unity.Mathematics Unity.Collections $(cd "$M"; ls UnityEngine*.dll | sed 's/.dll//'); do [ -f "$M/$d.dll" ] && R+=("-r:$(cygpath -w "$M/$d.dll")"); done
rm -f "$M/AmbryPhoto.dll"   # a copy of the game may be hard-linked: never write into the old file
"$CSC" -nologo -noconfig -nostdlib -nowarn:1701,1702,0618,0028,0414,0169,0219 -unsafe -langversion:8.0 -target:library -out:"$(cygpath -w "$M/AmbryPhoto.dll")" "${R[@]}" "$(cygpath -w "$HERE/GroundClient.cs")"
"$CSC" -nologo -optimize+ -out:"$(cygpath -w "$CS_TEST/GroundCheck.exe")" "$(cygpath -w "$HERE/GroundCheck.cs")"
cp "$1" "$CS_TEST/plan.txt"; echo 1 > "$CS_TEST/ground_mode.txt"; rm -f "$CS_TEST"/{engine,free,many}.txt "$CS_TEST"/*.{mesh,lift,csv}
bash "$HERE/run.sh" GroundLive.cs "${2:-600}" || true; cat "$CS_TEST/engine.txt"
cd "$CS_TEST"; for a in *.mesh; do n="${a%.mesh}"; [ -f "$n.bin" ] && ./GroundCheck.exe "$n" "$n" "$n"; done; true
