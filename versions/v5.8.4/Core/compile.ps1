$ErrorActionPreference='Stop'
$vc = Get-ChildItem 'C:/Program Files/Microsoft Visual Studio/*/*/VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe' | Select-Object -Last 1
if (!$vc){throw 'MSVC x64 compiler required'}
$lib=(Get-ChildItem "C:/Program Files (x86)/Windows Kits/10/Lib/*/um/x64/kernel32.lib" |Sort-Object FullName |Select-Object -Last 1).DirectoryName
Push-Location $PSScriptRoot
try {
 & $vc.FullName /nologo /O2 /GS- /LD planner.cpp /link /NOENTRY /NODEFAULTLIB /OUT:planner.dll "/LIBPATH:$lib" kernel32.lib ws2_32.lib
 if($LASTEXITCODE){throw 'Planner build failed'}
} finally {Pop-Location}

