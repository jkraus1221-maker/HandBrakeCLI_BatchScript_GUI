#define MyAppName "GPU Video Converter"
#define MyAppVersion "10.0"
#define MyAppPublisher "James Kraus Workspace"
#define MyAppExeName "Start_VideoConverter.bat"

[Setup]
AppId={{5E4AF858-279E-46AC-AB86-18C9B1A2D1F0}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\GPU Video Converter
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename=GPU_Video_Converter_Setup_v10
SetupIconFile=app_icon.ico
UninstallDisplayIcon={app}\installer\app_icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
ChangesEnvironment=no
VersionInfoVersion=10.0.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=GPU Video Converter installer
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked
Name: "runsetup"; Description: "Install required video tools and Python components after setup"; GroupDescription: "First-run setup:"; Flags: checkedonce

[Files]
Source: "..\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "installer\Output\*"

[Icons]
Name: "{group}\GPU Video Converter"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\installer\app_icon.ico"
Name: "{group}\User Guide"; Filename: "{app}\GPU_Video_Converter_User_Guide.docx"
Name: "{group}\Repair Required Components"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\setup.ps1"" -Repair"; WorkingDir: "{app}"
Name: "{group}\Uninstall GPU Video Converter"; Filename: "{uninstallexe}"
Name: "{autodesktop}\GPU Video Converter"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\installer\app_icon.ico"; Tasks: desktopicon

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\setup.ps1"""; WorkingDir: "{app}"; Description: "Install or verify required components"; Flags: postinstall waituntilterminated skipifsilent; Tasks: runsetup
Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Description: "Launch GPU Video Converter"; Flags: postinstall nowait skipifsilent unchecked

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: files; Name: "{app}\setup.log"

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    { User-created history, presets, queues, and backups remain in the app folder
      during upgrades because Inno Setup replaces files in place. }
  end;
end;
