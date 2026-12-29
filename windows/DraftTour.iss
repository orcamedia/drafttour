; The installer, made by windows/build.ps1 with Inno Setup. It installs for one person and needs no administrator.
[Setup]
AppId={{823AF8B6-1385-4328-BF86-7021751DB365}
AppName=DraftTour
AppVersion={#Version}
AppPublisher=Orca Media Group
AppPublisherURL=https://github.com/orcamedia/drafttour
DefaultDirName={localappdata}\Programs\DraftTour
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile={#Source}\program\LICENSE
SetupIconFile={#Work}\DraftTour.ico
UninstallDisplayIcon={app}\DraftTour.exe
OutputDir={#Output}
OutputBaseFilename=DraftTour-{#Version}-windows
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ChangesAssociations=yes

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[UninstallDelete]
; What the window's pages kept: their cache. Projects are somewhere else and stay.
Type: filesandordirs; Name: "{localappdata}\DraftTour\WebView2"

[Tasks]
Name: desktopicon; Description: "Put an icon on the desktop"

[Registry]
; Project files get their own icon and open in the app, for this person only
Root: HKCU; Subkey: "Software\Classes\.drafttour"; ValueType: string; ValueName: ""; ValueData: "DraftTour.Project"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\DraftTour.Project"; ValueType: string; ValueName: ""; ValueData: "DraftTour project"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\DraftTour.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\DraftTourProject.ico"
Root: HKCU; Subkey: "Software\Classes\DraftTour.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DraftTour.exe"" ""%1"""

[Icons]
Name: "{autoprograms}\DraftTour"; Filename: "{app}\DraftTour.exe"
Name: "{autodesktop}\DraftTour"; Filename: "{app}\DraftTour.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DraftTour.exe"; Description: "Open DraftTour"; Flags: nowait postinstall skipifsilent
