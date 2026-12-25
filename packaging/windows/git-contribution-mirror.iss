; Windows installer (Inno Setup 6). Made by packaging/build.py, which passes AppVersion, SourceDir (the PyInstaller
; folder), OutputDir and OutputName with /D. Installs for the current user only: no administrator rights, and the
; program's path stays the same across updates, so automatic runs set up from the page keep working.

#ifndef AppVersion
  #error Run packaging/build.py, which passes AppVersion
#endif

[Setup]
AppId={{2DF256B7-F745-4BF8-8F52-94D1319F7EC6}
AppName=Git Contribution Mirror
AppVersion={#AppVersion}
AppVerName=Git Contribution Mirror {#AppVersion}
DefaultDirName={autopf}\Git Contribution Mirror
DefaultGroupName=Git Contribution Mirror
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename={#OutputName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\git-contribution-mirror.exe
UninstallDisplayName=Git Contribution Mirror
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; An update replaces the whole program: no file of an older version is left behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; The windowless program: the page opens in the browser and is stopped with Quit on the page.
Name: "{autoprograms}\Git Contribution Mirror"; Filename: "{app}\git-contribution-mirror-w.exe"; Parameters: "ui"; Comment: "Open the setup and sync page"
Name: "{autodesktop}\Git Contribution Mirror"; Filename: "{app}\git-contribution-mirror-w.exe"; Parameters: "ui"; Tasks: desktopicon

[Run]
Filename: "{app}\git-contribution-mirror-w.exe"; Parameters: "ui"; Description: "Open Git Contribution Mirror"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Automatic runs would start a program that is no longer there: remove them first. Settings and logs are kept.
Filename: "{app}\git-contribution-mirror-w.exe"; Parameters: "schedule uninstall"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveSchedule"
