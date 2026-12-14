# Build Kestrel 3.0.0 on Windows x64

Start with a clean checkout of the public repository. The original v3.0.0 tag predates publication of the source. Use main or the v3.0.0-source tag.

## Prerequisites

- Python 3.12 x64 with the Windows Python launcher
- Visual Studio with MSVC x64 and the Windows SDK in their default locations
- .NET Framework 4.x with the 64-bit C# compiler and Microsoft Edge WebView2 Runtime
- PowerShell and, for the installer only, Inno Setup 6

## Build and test

Run these commands from the repository root. The native Python packages go into a separate directory because the packager loads DLLs from there.

~~~powershell
py -3.12 -m venv .build-env
.\.build-env\Scripts\python.exe -m pip install -r versions/v3.0.0/requirements-build.txt
.\.build-env\Scripts\python.exe -m pip install --target build/deps240 -r versions/v3.0.0/requirements-native.txt
$env:PYTHONPATH = (Resolve-Path build/deps240).Path
Set-Location versions/v3.0.0
.\Core\compile.ps1
.\Core\make.ps1
..\..\.build-env\Scripts\python.exe -m unittest discover -v
~~~

Check that both compilers finish successfully and the tests end with **OK**. The tests use local HTTP servers and temporary files. Launch the desktop app from the same directory with the following command.

~~~powershell
..\..\.build-env\Scripts\python.exe desktop.py
~~~

The development build uses the same profile as installed Kestrel 3.0.0. Close the installed app before launching the development copy. For isolated testing, use a separate Windows account. Load the Browser directory as an unpacked extension to test the handoff.

## Package

Close the app. From versions/v3.0.0 run the following in an interactive Windows session so the WebView2 startup check can run.

~~~powershell
powershell.exe -NoProfile -File .\build.ps1
~~~

The build compiles the native components, runs PyInstaller, then runs the packaged tests and startup check. It writes the executable and notices to releases/v3.0.0 under the repository root. It refuses to overwrite an existing release. Use a fresh checkout to repeat the build.

Before distributing a build, copy the repository LICENSE and THIRD_PARTY.md into the release directory alongside the supplied dependency notices. Compile versions/v3.0.0/setup.iss in Inno Setup to package that directory and the browser extension. The installer appears under build/installer300. Include the license and notices when sharing the extension separately.

Published checksums cover the original downloads. Locally compiled executables can differ because of tool versions, timestamps and build paths.
