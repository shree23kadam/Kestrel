param([switch]$BuildOnly)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$version = '5.8.4'
$name = "Kestrel-$version"
$py = (Resolve-Path '../../.build-env/Scripts/python.exe').Path
$root = (Resolve-Path '../..').Path
$release = Join-Path $root "releases/v$version"
if (Test-Path -LiteralPath $release) { throw 'Release exists. Create a new version.' }

# Keep the installer's equal-version shared-extension freshness check in sync
# with the actual Browser\* bytes. Any Browser edit without regenerating
# BrowserHashes.iss fails the build instead of silently leaving a stale install.
$browserDir = (Resolve-Path "$PSScriptRoot/Browser").Path
$files = @(Get-ChildItem -LiteralPath $browserDir -Recurse -File |
    Where-Object { $_.Name -ne 'release.txt' } |
    Sort-Object { $_.FullName.Substring($browserDir.Length + 1) })
$lines = @('// Generated from Browser\* (excluding release.txt) by build.ps1. Do not hand-edit.',
    'function ExpectedBrowserFileCount(): Integer;', 'begin',
    "  Result := $($files.Count);", 'end;',
    'function ExpectedBrowserName(I: Integer): String;', 'begin', '  case I of')
$hashLines = @('function ExpectedBrowserHash(I: Integer): String;', 'begin', '  case I of')
for ($i = 0; $i -lt $files.Count; $i++) {
    $rel = $files[$i].FullName.Substring($browserDir.Length + 1).Replace('\', '/')
    $digest = (Get-FileHash -LiteralPath $files[$i].FullName -Algorithm SHA256).Hash.ToLower()
    $lines += "    ${i}: Result := '$rel';"
    $hashLines += "    ${i}: Result := '$digest';"
}
$lines += @('  end;', '  Result := '''';', 'end;', '')
$hashLines += @('  end;', '  Result := '''';', 'end;')
$hashes = ($lines + $hashLines) -join "`r`n"
$hashFile = Join-Path $PSScriptRoot 'BrowserHashes.iss'
if (-not (Test-Path -LiteralPath $hashFile) -or
    ([IO.File]::ReadAllText($hashFile) -replace "`r`n", "`n") -ne ($hashes -replace "`r`n", "`n")) {
    throw 'BrowserHashes.iss does not match Browser\* contents. Regenerate it before building.'
}

$stage = Join-Path $root ("build/" + $name + "-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
Write-Output $stage
& "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /platform:x64 /optimize+ /r:System.Web.Extensions.dll "/out:$stage\KestrelHost.exe" "$PSScriptRoot\Launcher.cs"
if($LASTEXITCODE){throw "Host compile failed"}
& "$PSScriptRoot/Core/make.ps1"
& "$PSScriptRoot/Core/compile.ps1"
$deps=Join-Path $root "build/deps240"
$env:PYTHONPATH=$deps
& $py -m PyInstaller --paths "$deps" --add-binary "$deps/curl_cffi.libs/*.dll:curl_cffi.libs" --collect-all curl_cffi --collect-all certifi --hidden-import _cffi_backend --hidden-import libtorrent --add-binary "$PSScriptRoot/Core/planner.dll:Core" --add-binary "$PSScriptRoot/Core/Worker.exe:Core" --add-data "$PSScriptRoot/Core/License.txt:Core" --name $name --windowed --onefile --noupx --icon "$PSScriptRoot/mark.ico" --add-data "$PSScriptRoot/popup.html:." --add-data "$PSScriptRoot/update.html:." --add-data "$PSScriptRoot/index.html:." --add-data "$PSScriptRoot/mark.ico:." --add-data "$PSScriptRoot/Browser:Browser" --hidden-import pystray._win32 --hidden-import webview.platforms.edgechromium --hidden-import webview.platforms.winforms --hidden-import clr --collect-all clr_loader --distpath $stage --workpath "$stage/work" --specpath $stage --log-level WARN desktop.py
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
$exe = Join-Path $stage "$name.exe"
if ($BuildOnly) {
    $package=Join-Path $stage 'package'
    New-Item -ItemType Directory -Path $package | Out-Null
    Copy-Item $exe,"$stage/KestrelHost.exe",LICENSE,README.md,libtorrent-LICENSE.txt $package
    Copy-Item Browser/fonts/*-OFL.txt $package
    Copy-Item Core/License.txt "$package/7-Zip-License.txt"
    Copy-Item '../../.build-env/Lib/site-packages/brotli-1.2.1.dist-info/licenses/LICENSE' "$package/Brotli-LICENSE.txt"
    Copy-Item '../../.build-env/Lib/site-packages/backports_zstd-1.9.0.dist-info/licenses/*.txt' $package
    Get-ChildItem $deps -Directory -Filter '*.dist-info' | ForEach-Object {
        if (Test-Path "$($_.FullName)/licenses") {Copy-Item "$($_.FullName)/licenses" "$package/$($_.Name)-licenses" -Recurse}
    }
    & "$root/build/installer300/compiler/ISCC.exe" /Qp "/DStageDir=$package" "/O$stage" "$PSScriptRoot\setup.iss"
    if ($LASTEXITCODE) { throw 'Installer compile failed' }
    Write-Output $exe
    return
}
$env:PATH="$env:SystemRoot\System32;$env:SystemRoot;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
foreach ($test in @('--self-test','--smoke')) {
    $start = Get-Date
    $p = Start-Process -FilePath $exe -ArgumentList $test -WindowStyle Hidden -PassThru -Wait
    if ($p.ExitCode -ne 0) { throw "Failed $test" }
    $log = if ($test -eq '--smoke') {'smoke.txt'} else {'self-test.log'}
    $file = Get-Item "$env:LOCALAPPDATA/Kestrel/$version/$log"
    if ($file.LastWriteTime -lt $start -or $file.Length -eq 0) { throw "Missing $test output" }
    Get-Content $file.FullName -Tail 8
}
New-Item -ItemType Directory -Path $release | Out-Null
[IO.File]::Copy($exe,(Join-Path $release "$name.exe"),$false)
Copy-Item '../../.build-env/Lib/site-packages/brotli-1.2.1.dist-info/licenses/LICENSE' "$release/Brotli-LICENSE.txt"
Copy-Item "$stage/KestrelHost.exe",LICENSE,README.md,libtorrent-LICENSE.txt $release
Copy-Item Browser/fonts/*-OFL.txt $release
Copy-Item Core/License.txt "$release/7-Zip-License.txt"
Copy-Item '../../.build-env/Lib/site-packages/backports_zstd-1.9.0.dist-info/licenses/*.txt' $release
Get-ChildItem $deps -Directory -Filter '*.dist-info' | ForEach-Object {
    if (Test-Path "$($_.FullName)/licenses") {Copy-Item "$($_.FullName)/licenses" "$release/$($_.Name)-licenses" -Recurse}
}
Get-FileHash "$release/$name.exe"





