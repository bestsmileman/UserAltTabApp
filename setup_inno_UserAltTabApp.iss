#define MyAppName "UserAltTabApp"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "AJu & Copilot"
#define MyAppExeName "UserAltTabApp.exe"

[Setup]
AppId={{E1C8D18A-ALT-ABCD-2026-0001}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={pf}\{#MyAppName}
DefaultGroupName={#MyAppName}
OutputDir=.
OutputBaseFilename=UserAltTabApp_Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Files]
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "README_UserAltTabApp_KR.md"; DestDir: "{app}"; Flags: isreadme
Source: "LICENSE_MIT.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\README"; Filename: "{app}\README_UserAltTabApp_KR.md"
Name: "{commondesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "바탕화면 바로가기 생성"; GroupDescription: "추가 작업"; Flags: unchecked

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "앱 실행"; Flags: nowait postinstall skipifsilent
