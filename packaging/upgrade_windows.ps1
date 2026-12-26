param([string]$Old, [string]$New)
$ErrorActionPreference = 'Stop'
$programs = "$env:LOCALAPPDATA\Programs"

Start-Process $Old '/S' -Wait
"after the old installer:"; Get-ChildItem $programs -Depth 1 -Filter *.exe | ForEach-Object FullName
$data = "$env:APPDATA\Ritual Overlay"
New-Item -ItemType Directory -Force "$data\overlay" | Out-Null
Set-Content "$data\launcher.json" '{"language":"ru","startOverlay":false}'
Set-Content "$data\overlay\config.yaml" "thresholds:`n  highlight: 3 ex`n  tiers: [1 div]"

Start-Process $New '/S' -Wait
"after the new installer:"; Get-ChildItem $programs -Depth 1 -Filter *.exe | ForEach-Object FullName
$exe = Get-ChildItem $programs -Depth 1 -Filter Lantern.exe | Select-Object -First 1
if (!$exe) { throw 'Lantern.exe was not installed' }
if (Get-ChildItem $programs -Depth 1 -Filter 'Ritual Overlay.exe') { throw 'the old program is still there' }
"shortcuts:"; Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs", "$env:USERPROFILE\Desktop" -Recurse -Include Lantern.lnk, 'Ritual Overlay.lnk' | ForEach-Object FullName

$app = Start-Process $exe.FullName '--hidden' -PassThru
Start-Sleep 10
Stop-Process -Id $app.Id -Force
$config = Get-Content "$env:APPDATA\Lantern\overlay\config.yaml" -Raw
if ($config -notmatch '3 ex') { throw 'the old config.yaml was not taken over' }
if ((Get-Content "$env:APPDATA\Lantern\launcher.json" -Raw) -notmatch '"startOverlay": ?false') { throw 'launcher.json was not taken over' }
'ok   upgrade from Ritual Overlay keeps the settings'
