[Setup]
AppId=DarkIntel.Desktop
AppName=DarkIntel
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}.0
AppPublisher=DarkIntel
AppPublisherURL=https://github.com/NotanExpert2/DarkIntel
AppSupportURL=https://github.com/NotanExpert2/DarkIntel/issues
DefaultDirName={localappdata}\Programs\DarkIntel
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
OutputDir={#OutputRoot}
OutputBaseFilename=DarkIntel-{#AppVersion}-windows-x64-setup
SetupIconFile={#AppIcon}
UninstallDisplayIcon={app}\DarkIntel.exe
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#AppSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\DarkIntel"; Filename: "{app}\DarkIntel.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\DarkIntel"; Filename: "{app}\DarkIntel.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\DarkIntel.exe"; Description: "Open DarkIntel"; Flags: nowait postinstall skipifsilent
