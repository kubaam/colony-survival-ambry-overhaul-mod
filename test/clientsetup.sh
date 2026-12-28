# Tests mod/src/ClientSetup.cs without the game. usage: CS_GAME=<game folder> bash clientsetup.sh   (build the add-on first: mod/client/build.sh)
set -eu; HERE="$(cd "$(dirname "$0")" && pwd)"; M="$CS_GAME/colonyserver_Data/Managed"; W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
cp "$M"/{Newtonsoft.Json,Assembly-CSharp,netstandard,UnityEngine.CoreModule}.dll "$W/"; R=(); for d in Newtonsoft.Json Assembly-CSharp netstandard UnityEngine.CoreModule; do R+=("-r:$(cygpath -w "$W/$d.dll")"); done
/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe -nologo -nowarn:1701 -out:"$(cygpath -w "$W/t.exe")" "${R[@]}" "$(cygpath -w "$HERE/ClientSetupTest.cs")" "$(cygpath -w "$HERE/../mod/src/ClientSetup.cs")"
cd "$W"; ./t.exe "$(cygpath -w "$HERE/../mod/client/AmbryVisuals.dll")" "$(cygpath -w "$HERE/../mod/client/AmbryLook.dll")"
