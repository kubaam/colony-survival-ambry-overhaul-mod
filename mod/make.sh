set -e
cd "${AMBRY_WORK:?set AMBRY_WORK to the repository root}"
CSC=/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe
M="${CS_GAME:?set CS_GAME to the Colony Survival folder}/colonyserver_Data/Managed"
python render/anim.py render/an & A=$!
python render/zombies.py render/t & Z=$!
cd mod
"$CSC" -nologo -r:"$M/netstandard.dll" -r:"$M/UnityEngine.CoreModule.dll" -out:t.exe PacketRewriterTest.cs 'src\PacketRewriter.cs'
cp "$M/UnityEngine.CoreModule.dll" "$M/netstandard.dll" . && ./t.exe
R=()
for d in mscorlib netstandard System System.Core System.Runtime UnityEngine UnityEngine.CoreModule UnityEngine.TextRenderingModule Unity.Mathematics Unity.Collections Newtonsoft.Json Assembly-CSharp; do
  [ -f "$M/$d.dll" ] && R+=("-r:$(cygpath -w "$M/$d.dll")")
done
"$CSC" -nologo -noconfig -nostdlib -target:library -optimize+ -warn:4 -out:AmbryColonists.dll "${R[@]}" 'src\PacketRewriter.cs' 'src\ColonistVariants.cs' 'src\BlockModels.cs' 'src\Behaviour.cs' 'src\FellingTrees.cs' 'src\ColonistNames.cs' 'src\PatientServer.cs' 'src\Voices.cs' 'src\Steward.cs' 'src\Story.cs' 'src\Saga.cs' 'src\Chronicle.cs' 'src\Buildings.cs' 'src\Hemp.cs' 'src\ClientSetup.cs' 'src\Smarts.cs'
wait $A; wait $Z
bash client/build.sh
python build.py
