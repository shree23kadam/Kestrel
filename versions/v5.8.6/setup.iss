#define Ver "5.8.6"
#define BrowserVer "5.2.5.0"
#define Exe "Kestrel-" + Ver + ".exe"
#ifdef StageDir
#define Rel StageDir
#else
#define Rel "..\..\releases\v" + Ver
#endif
#define AppDigest GetSHA256OfFile(Rel + "\" + Exe)
[Setup]
AppId=Kestrel.DownloadManager.{#Ver}
AppName=Kestrel
AppVersion={#Ver}
AppVerName=Kestrel {#Ver}
AppPublisher=Kestrel
VersionInfoVersion={#Ver}.0
VersionInfoDescription=Kestrel download manager setup
DefaultDirName={localappdata}\Programs\Kestrel\{#Ver}
DefaultGroupName=Kestrel {#Ver}
DisableProgramGroupPage=yes
DisableDirPage=no
DisableWelcomePage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
SetupIconFile=mark.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName=Kestrel {#Ver}
OutputDir=..\..\build\installer560
OutputBaseFilename=Kestrel-Setup-{#Ver}
Compression=lzma2
SolidCompression=yes
CloseApplications=no
RestartApplications=no
AppMutex=Local\Kestrel_4_0_0
[Tasks]
Name: "desktop"; Description: "Create a desktop shortcut"
Name: "shortcut"; Description: "Show Review in Kestrel for Internet shortcuts (.url)"; Flags: unchecked
[Files]
Source: "{#Rel}\*"; Excludes: "Kestrel-Setup-*.exe,*.sha256"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "Browser\*"; DestDir: "{app}\Browser"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "Browser\*"; Excludes: "release.txt"; DestDir: "{localappdata}\Programs\Kestrel\Browser"; Flags: recursesubdirs createallsubdirs ignoreversion uninsneveruninstall; Check: InstallSharedBrowser
Source: "Browser\release.txt"; DestDir: "{localappdata}\Programs\Kestrel\Browser"; Flags: ignoreversion uninsneveruninstall; Check: InstallSharedBrowser
Source: "{#Rel}\KestrelHost.exe"; DestDir: "{localappdata}\Programs\Kestrel\Native"; Flags: ignoreversion uninsneveruninstall
[Icons]
Name: "{group}\Kestrel {#Ver}"; Filename: "{app}\{#Exe}"
Name: "{group}\Browser extension folder"; Filename: "{localappdata}\Programs\Kestrel\Browser"
Name: "{group}\Uninstall Kestrel"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Kestrel {#Ver}"; Filename: "{app}\{#Exe}"; Tasks: desktop
[Registry]
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.url\shell\Kestrel585"; ValueType: string; ValueData: "Review in Kestrel 5.8.6"; Tasks: shortcut; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.url\shell\Kestrel562\command"; ValueType: string; ValueData: """{app}\{#Exe}"" --shortcut ""%1"""; Tasks: shortcut
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "Kestrel4"; Flags: dontcreatekey uninsdeletevalue
[Run]
Filename: "{app}\{#Exe}"; Description: "Launch Kestrel"; Flags: postinstall nowait skipifsilent
Filename: "{localappdata}\Programs\Kestrel\Browser"; Description: "Show extension folder for Brave, Chrome or Edge"; Flags: postinstall shellexec unchecked skipifsilent
[Messages]
WelcomeLabel2=Download over multiple connections and unpack supported archives as they arrive.%n%nThis installs Kestrel for your Windows account and preserves the shared download profile.%n%nThe desktop interface requires Microsoft Edge WebView2 Runtime. Load the shared Browser folder once when setting up the extension in your browser.

[Code]
#include "BrowserHashes.iss"
var
  UpdateSharedBrowser: Boolean;

function BrowserFilesMatch(BrowserDir: String): Boolean;
var
  I: Integer;
  FileName, Expected: String;
begin
  Result := False;
  for I := 0 to ExpectedBrowserFileCount() - 1 do
  begin
    FileName := ExpectedBrowserName(I);
    if not FileExists(BrowserDir + '\' + FileName) then Exit;
    Expected := ExpectedBrowserHash(I);
    if Lowercase(GetSHA256OfFile(BrowserDir + '\' + FileName)) <> Expected then Exit;
  end;
  Result := True;
end;

function InitializeSetup(): Boolean;
var
  Installed: AnsiString;
  InstalledVersion, BundledVersion: Int64;
  BrowserDir: String;
begin
  BrowserDir := ExpandConstant('{localappdata}\Programs\Kestrel\Browser');
  UpdateSharedBrowser := True;
  if LoadStringFromFile(BrowserDir + '\release.txt', Installed) and
     StrToVersion(Trim(String(Installed)), InstalledVersion) and
     StrToVersion('{#BrowserVer}', BundledVersion) then
  begin
    if ComparePackedVersion(InstalledVersion, BundledVersion) > 0 then
      UpdateSharedBrowser := False
    else if ComparePackedVersion(InstalledVersion, BundledVersion) = 0 then
      UpdateSharedBrowser := not BrowserFilesMatch(BrowserDir);
  end;
  Result := True;
end;

function InstallSharedBrowser(): Boolean;
begin
  Result := UpdateSharedBrowser;
end;



procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if CurStep = ssPostInstall then
    if not Exec(ExpandConstant('{localappdata}\Programs\Kestrel\Native\KestrelHost.exe'),
      ExpandConstant('--register "{app}\{#Exe}" "{#AppDigest}"'), '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
      Log('Kestrel browser launcher registration failed. Re-run setup to repair.');
end;
