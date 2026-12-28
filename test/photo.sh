# Adds PhotoClient.cs to the client of the TEST COPY ($CS_TEST), never to the live game. Run once, then: bash run.sh Photo.cs
set -eu; HERE="$(cd "$(dirname "$0")" && pwd)"; [ "$(realpath "$CS_GAME")" != "$(realpath "$CS_TEST")" ]
D="$CS_TEST/colonyclient_Data"; M="$D/Managed"; R=(); for f in "$M"/{mscorlib,netstandard,System,System.Core,Assembly-CSharp,Unity.Mathematics,UnityEngine,UnityEngine.CoreModule,UnityEngine.ImageConversionModule,UnityEngine.PhysicsModule}.dll; do R+=("-r:$(cygpath -w "$f")"); done
/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe -nologo -noconfig -nostdlib -nowarn:1701 -target:library -out:"$(cygpath -w "$M/AmbryPhoto.dll")" "${R[@]}" "$(cygpath -w "$HERE/PhotoClient.cs")"
python - "$(cygpath -m "$D")" <<'P'
import json,sys
d=sys.argv[1]; a=json.load(open(d+'/ScriptingAssemblies.json')); b=json.load(open(d+'/RuntimeInitializeOnLoads.json'))
if 'AmbryPhoto.dll' not in a['names']: a['names'].append('AmbryPhoto.dll'); a['types'].append(16)
if not any(x['assemblyName']=='AmbryPhoto' for x in b['root']): b['root'].append(dict(assemblyName='AmbryPhoto',nameSpace='AmbryPhoto',className='Booth',methodName='Boot',loadTypes=0,isUnityClass=False))
json.dump(a,open(d+'/ScriptingAssemblies.json','w')); json.dump(b,open(d+'/RuntimeInitializeOnLoads.json','w'))
P
