$ErrorActionPreference='Stop'
$vc = Get-ChildItem 'C:/Program Files/Microsoft Visual Studio/*/*/VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe' | Select-Object -Last 1
if (!$vc){throw 'MSVC x64 compiler required'}
Push-Location $PSScriptRoot
try {
 & $vc.FullName /nologo /O2 /GS- /LD planner.cpp /link /NOENTRY /NODEFAULTLIB /OUT:planner.dll
 if($LASTEXITCODE){throw 'Planner build failed'}
} finally {Pop-Location}
