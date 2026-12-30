; Inno Setup script. build.ps1 collects the files in installer\payload and compiles this.
; Installs for the current user only, so Windows asks for no administrator rights.
#define Exe "payload\SampleKompass.exe"
#define Version GetVersionNumbersString(Exe)
#define Version Copy(Version, 1, RPos(".", Version) - 1)

[Setup]
AppId={{6E0D7B52-6C0B-4B7C-9B1B-5C1F7C0E7A11}
AppName=SampleKompass
AppVersion={#Version}
AppPublisher=SampleKompass
AppPublisherURL=https://github.com/dragankoz/SampleKompass
VersionInfoVersion={#Version}
DefaultDirName={autopf}\SampleKompass
DisableProgramGroupPage=yes
DisableDirPage=no
UsePreviousAppDir=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.17763
LicenseFile=payload\LICENSE.txt
OutputDir=output
OutputBaseFilename=SampleKompass-Setup-{#Version}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\SampleKompass.exe
SetupIconFile=..\app\icon.ico

; Up to version 0.1.6 the program was called SampleCompass. AppId is unchanged, so this version updates that one in its folder.
[InstallDelete]
Type: files; Name: "{app}\SampleCompass.dll"
Type: files; Name: "{app}\SampleCompass.deps.json"
Type: files; Name: "{app}\SampleCompass.runtimeconfig.json"
Type: files; Name: "{autoprograms}\SampleCompass.lnk"

[Files]
Source: "payload\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
; Claude's settings may still start SampleCompass.exe. A copy of the new exe under that name starts the new program.
Source: "{#Exe}"; DestDir: "{app}"; DestName: "SampleCompass.exe"; Flags: ignoreversion; Check: FileExists(ExpandConstant('{app}\SampleCompass.exe'))

[Icons]
Name: "{autoprograms}\SampleKompass"; Filename: "{app}\SampleKompass.exe"; WorkingDir: "{app}"

; No [Run] entry that starts the program: it would inherit Setup's RedirectionGuard, a protection of Windows that blocks folder
; links made without administrator rights. uv makes one for Python, so the setup would stop with error 448.

[UninstallRun]
Filename: "{app}\SampleKompass.exe"; Parameters: "disconnect --force"; Flags: runhidden; RunOnceId: "disconnect"

; What 'setup' downloaded. Only folders of this program, in case it was installed into a folder with other things in it.
[UninstallDelete]
Type: filesandordirs; Name: "{app}\analyzer"
Type: filesandordirs; Name: "{app}\downloads"
Type: filesandordirs; Name: "{app}\models\clap-text"
Type: dirifempty; Name: "{app}\models"
Type: filesandordirs; Name: "{app}\native\fpcalc"
Type: dirifempty; Name: "{app}\native"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\scripts"
Type: files; Name: "{app}\setup.json"
Type: dirifempty; Name: "{app}"
Type: filesandordirs; Name: "{localappdata}\SampleKompass"
Type: filesandordirs; Name: "{localappdata}\SampleCompass"

[Messages]
FinishedLabel=One step is left: open SampleKompass from the Start menu. It then downloads what it needs (several GB) and asks for your sample folder.
FinishedLabelNoIcons=One step is left: open SampleKompass from the Start menu. It then downloads what it needs (several GB) and asks for your sample folder.
SelectDirLabel3=Setup will install [name] into the following folder. The parts it downloads on the first start (4 to 10 GB) go there too.

[Code]
// The packages have paths of up to {#MaxTail} characters, and not every program can go past Windows' limit of 260.
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpSelectDir) and (Length(WizardDirValue) + {#MaxTail} > 258) then
  begin
    MsgBox('This folder''s path is too long. Please choose one with at most ' + IntToStr(258 - {#MaxTail}) + ' characters.', mbError, MB_OK);
    Result := False;
  end;
end;
