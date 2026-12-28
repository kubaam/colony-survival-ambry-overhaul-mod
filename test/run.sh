# Runs a probe mod in an isolated copy of the game, never in the live one.
# usage: CS_GAME=<game folder> CS_TEST=<copy of the game with the mod in gamedata/mods> CS_WORLD=<world folder to copy> bash run.sh Test.cs|Live.cs|HempTest.cs|HempLive.cs [seconds]
#   Test.cs  server only: data, automatic weapons, smoke, salve, techniques, tavern, saving
#   Live.cs  also starts a client: workshops get staffed and make their first goods
#   HempTest.cs, HempLive.cs  the same split for the hemp strains, grow box and workshop
#   Jobs.cs   photographs people at work, one job per line of scene.txt, with the cameras of cams.txt; needs PhotoClient.cs too
#   Photo.cs  takes pictures of the blocks in scene.txt from the cameras in cams.txt; needs PhotoClient.cs in the client of the copy (photo.sh)
set -u; HERE="$(cd "$(dirname "$0")" && pwd)"; : "${CS_GAME:?}" "${CS_TEST:?}" "${CS_WORLD:?}"
[ "$(realpath "$CS_GAME")" = "$(realpath "$CS_TEST")" ] && { echo "CS_TEST must be a copy, not the live game"; exit 1; }
M="$CS_GAME/colonyserver_Data/Managed"; R=(); T="$CS_TEST/gamedata"; mkdir -p "$T/mods/AmbryProbe" "$T/logs/server" "$T/logs/client"
for d in mscorlib netstandard System System.Core System.Runtime UnityEngine UnityEngine.CoreModule Unity.Mathematics Unity.Collections Newtonsoft.Json Assembly-CSharp; do [ -f "$M/$d.dll" ] && R+=("-r:$(cygpath -w "$M/$d.dll")"); done
/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe -nologo -nowarn:1701 -noconfig -nostdlib -target:library -out:"$(cygpath -w "$T/mods/AmbryProbe/AmbryProbe.dll")" "${R[@]}" "$(cygpath -w "$HERE/$1")" | grep error && exit 1
cp "$HERE/modInfo.json" "$T/mods/AmbryProbe/"; rm -f "$CS_TEST/probe.txt" "$T"/logs/server/*.txt "$T"/logs/client/*.txt; rm -rf "$T/savegames/TestWorld"; cp -r "$CS_WORLD" "$T/savegames/TestWorld"
cd "$CS_TEST"; ./colonyserver.exe -batchmode -nographics +server.world TestWorld +server.name probe +server.networktype SteamNonPublic +server.gameport 27155 +server.listpublicly false +server.listlan false >/dev/null 2>&1 & P=$!; C=
if [[ "$1" == *Live.cs || "$1" == Photo.cs || "$1" == Jobs.cs ]]; then for i in $(seq 60); do sleep 1; grep -qs AfterInitialChunkLoad "$T"/logs/server/*.txt && break; done; sleep 2; ./colonyclient.exe -batchmode +connect 127.0.0.1:27155 >/dev/null 2>&1 & C=$!; fi
for i in $(seq "${2:-230}"); do sleep 1; grep -qsE "DONE|EXCEPTION" probe.txt && break; kill -0 $P 2>/dev/null || break; done
kill $P $C 2>/dev/null; cat probe.txt; echo "== warnings and errors"; cat "$T"/logs/*/*.txt | grep -E "\[(Error|Exception|Warning)\]" | grep -v "Frame took" | cut -c1-240
grep -q DONE probe.txt && ! grep -qE "EXCEPTION|^FAIL" probe.txt
