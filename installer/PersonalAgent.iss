#define MyAppName "Personal Agent"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "Personal Agent"

[Setup]
AppId={{A5A9C6CB-0A4E-43E3-9A2C-0F7447EAE7A3}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Personal Agent
DefaultGroupName=Personal Agent
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
OutputDir=..\dist\installer
OutputBaseFilename=PersonalAgent-Setup
UninstallDisplayIcon={app}\PersonalAgent.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\PersonalAgent\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\BaleLogin.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Personal Agent"; Filename: "{app}\PersonalAgent.exe"
Name: "{autodesktop}\Personal Agent"; Filename: "{app}\PersonalAgent.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PersonalAgent.exe"; Description: "Launch Personal Agent"; Flags: nowait postinstall skipifsilent
