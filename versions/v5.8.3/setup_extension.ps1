# One-command browser capture setup / repair for Kestrel.
# Copies the shared version-independent extension to its fixed identity folder,
# pairs it with the registered native messaging host, and opens the reload page.
$ErrorActionPreference='Stop'
$root=Join-Path $env:LOCALAPPDATA 'Programs\Kestrel'
$target=Join-Path $root 'Browser'
$native=Join-Path $root 'Native\com.kestrel.launcher.json'
$source=Join-Path $PSScriptRoot 'Browser'
if(!(Test-Path "$source\manifest.json")){throw "Missing extension source at $source"}
New-Item -ItemType Directory -Force -Path $target | Out-Null
Copy-Item "$source\*" -Destination $target -Recurse -Force
$manifest=Get-Content $native -Raw | ConvertFrom-Json
$origin=@($manifest.allowed_origins)[0].TrimEnd('/')
if($origin -notmatch '^chrome-extension://[a-p]{32}$'){throw "Invalid native host origin: $origin"}
$profileHome=Join-Path $env:LOCALAPPDATA 'Kestrel\4.0.0'
New-Item -ItemType Directory -Force -Path $profileHome | Out-Null
[IO.File]::WriteAllText((Join-Path $profileHome 'direct-origin.txt'),$origin)
$version=(Get-Content "$target\manifest.json" -Raw | ConvertFrom-Json).version
Write-Host "Shared extension $version installed at $target"
Write-Host "Paired origin: $origin"
Write-Host "Queue preserved at $profileHome"
$id=$origin.Substring('chrome-extension://'.Length)
foreach($exe in @("brave.exe","chrome.exe","msedge.exe")){
  Start-Process $exe "chrome://extensions/?id=$id" -ErrorAction SilentlyContinue
}
Write-Host "In Brave/Chrome/Edge: click Reload on Kestrel once if the extension changed, then open the Kestrel toolbar icon."
