#define Ver "5.0.1"
#define Exe "Kestrel-" + Ver + ".exe"
#define Rel "..\..\releases\v" + Ver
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
OutputDir=..\..\build\installer501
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
[Icons]
Name: "{group}\Kestrel {#Ver}"; Filename: "{app}\{#Exe}"
Name: "{group}\Browser extension folder"; Filename: "{app}\Browser"
Name: "{group}\Uninstall Kestrel"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Kestrel {#Ver}"; Filename: "{app}\{#Exe}"; Tasks: desktop
[Registry]
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.url\shell\Kestrel501"; ValueType: string; ValueData: "Review in Kestrel 5.0.1"; Tasks: shortcut; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.url\shell\Kestrel501\command"; ValueType: string; ValueData: """{app}\{#Exe}"" --shortcut ""%1"""; Tasks: shortcut
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "Kestrel4"; Flags: dontcreatekey uninsdeletevalue
[Run]
Filename: "{app}\{#Exe}"; Description: "Launch Kestrel"; Flags: postinstall nowait skipifsilent
Filename: "{app}\Browser"; Description: "Show extension folder for Brave, Chrome or Edge"; Flags: postinstall shellexec unchecked skipifsilent
[Messages]
WelcomeLabel2=Download over multiple connections and unpack supported archives as they arrive.%n%nThis installs Kestrel for your Windows account. Existing downloads stay with their previous version.%n%nThe desktop interface requires Microsoft Edge WebView2 Runtime. For the browser extension, select Load unpacked in your browser's Extensions page and choose the installed Browser folder.


