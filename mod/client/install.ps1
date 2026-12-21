# Switches the client add-on (Milky Way, filmic picture) on or off. Run from anywhere; -Remove restores the original files.
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$game = (Resolve-Path (Join-Path $here '..\..\..\..')).Path
$data = Join-Path $game 'colonyclient_Data'
$dll = Join-Path $data 'Managed\AmbryVisuals.dll'
$files = 'ScriptingAssemblies.json', 'RuntimeInitializeOnLoads.json' | ForEach-Object { Join-Path $data $_ }
if (-not (Test-Path (Join-Path $game 'colonyclient.exe'))) { throw "colonyclient.exe nenalezen v $game. Slozka AmbryColonists musi byt v gamedata\mods." }
if (Get-Process colonyclient -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$game\*" }) { throw 'Nejdriv zavri hru (colonyclient).' }
$utf8 = New-Object Text.UTF8Encoding($false)
if ($Remove) {
    foreach ($f in $files) { if (Test-Path "$f.ambrybak") { Move-Item "$f.ambrybak" $f -Force } }
    if (Test-Path $dll) { Remove-Item $dll }
    'Hezci obraz a Mlecna draha jsou vypnute, puvodni soubory obnoveny.'
    return
}
foreach ($f in $files) { if (-not (Test-Path "$f.ambrybak")) { Copy-Item $f "$f.ambrybak" } }
$a = [IO.File]::ReadAllText($files[0]) | ConvertFrom-Json
if ($a.names -notcontains 'AmbryVisuals.dll') {
    $a.names = @($a.names) + 'AmbryVisuals.dll'; $a.types = @($a.types) + 16
    [IO.File]::WriteAllText($files[0], ($a | ConvertTo-Json -Depth 8 -Compress), $utf8)
}
$b = [IO.File]::ReadAllText($files[1]) | ConvertFrom-Json
if (-not ($b.root | Where-Object { $_.assemblyName -eq 'AmbryVisuals' })) {
    $b.root = @($b.root) + [pscustomobject]@{ assemblyName = 'AmbryVisuals'; nameSpace = 'AmbryVisuals'; className = 'Visuals'; methodName = 'Boot'; loadTypes = 0; isUnityClass = $false }
    [IO.File]::WriteAllText($files[1], ($b | ConvertTo-Json -Depth 8 -Compress), $utf8)
}
Copy-Item (Join-Path $here 'AmbryVisuals.dll') $dll -Force
'Hotovo: hezci obraz a Mlecna draha jsou zapnute. Spust hru.'
