; The installer, made by windows/build.ps1 with Inno Setup. It installs for one person and needs no administrator.
[Setup]
AppId={{6E0B6B0C-3E0B-4B59-9C0B-5D1C0B7B2F41}
AppName=Plan2tour
AppVersion={#Version}
AppPublisher=Orca Media Group
AppPublisherURL=https://github.com/orcamedia/plan2tour
DefaultDirName={localappdata}\Programs\Plan2tour
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile={#Source}\program\LICENSE
SetupIconFile={#Work}\Plan2tour.ico
UninstallDisplayIcon={app}\Plan2tour.exe
OutputDir={#Output}
OutputBaseFilename=Plan2tour-{#Version}-windows
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[UninstallDelete]
; What the window's pages kept: their cache. Projects are somewhere else and stay.
Type: filesandordirs; Name: "{localappdata}\Plan2tour\WebView2"

[Tasks]
Name: desktopicon; Description: "Put an icon on the desktop"

[Icons]
Name: "{autoprograms}\Plan2tour"; Filename: "{app}\Plan2tour.exe"
Name: "{autodesktop}\Plan2tour"; Filename: "{app}\Plan2tour.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Plan2tour.exe"; Description: "Open Plan2tour"; Flags: nowait postinstall skipifsilent
