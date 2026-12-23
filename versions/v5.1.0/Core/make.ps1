$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try{
& "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /platform:x64 /codepage:65001 /optimize+ /r:System.IO.Compression.dll /resource:7z.exe,7z.exe /resource:7z.dll,7z.dll /resource:License.txt,License.txt /out:Worker.exe Engine.cs Adaptive.cs Volumes.cs Worker.cs
if($LASTEXITCODE){throw "Worker compile failed"}
}finally{Pop-Location}
