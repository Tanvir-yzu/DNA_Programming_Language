#ifndef DnaVersion
  #error Specify /DDnaVersion=x.y.z
#endif
[Setup]
AppId=TanvirYzu.DNA
AppName=DNA Programming Language
AppVersion={#DnaVersion}
VersionInfoVersion={#DnaVersion}
AppPublisher=Tanvir-yzu
AppPublisherURL=https://tanvir-yzu.github.io/DNA_Programming_Language/
DefaultDirName={localappdata}\Programs\DNA
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
DisableDirPage=auto
WizardStyle=modern
ChangesEnvironment=yes
ChangesAssociations=yes
InfoBeforeFile=prerequisites.txt
OutputDir=..\dist
OutputBaseFilename=DNA-Setup-{#DnaVersion}-windows-x64
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\bin\dna.exe

[Tasks]
Name: dependencies; Description: "Automatically install missing development tools via WinGet (requires internet and agreement to vendor terms)"
Name: path; Description: "Add DNA to my PATH"
Name: associate; Description: "Register .dna files for editing in Notepad (keep existing defaults)"; Flags: unchecked
Name: vscode; Description: "Install DNA syntax highlighting in VS Code"; Flags: unchecked

[Files]
Source: "dependencies.ps1"; Flags: dontcopy
Source: "{tmp}\toolchain.ini"; DestDir: "{app}\bin"; Flags: external ignoreversion
Source: "..\bin\dna.exe"; DestDir: "{app}\bin"; Flags: ignoreversion
Source: "dna.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dna\*.py"; DestDir: "{app}\dna"; Flags: ignoreversion
Source: "..\native\frontend.py"; DestDir: "{app}\native"; Flags: ignoreversion
Source: "..\examples\*.dna"; DestDir: "{app}\examples"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "..\main.dna"; DestDir: "{app}\examples"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "..\server.dna"; DestDir: "{app}\examples"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "..\bin\dna-language.vsix"; DestDir: "{app}"; Flags: ignoreversion; Tasks: vscode

[UninstallDelete]
Type: files; Name: "{app}\bin\updates\active"

[Icons]
Name: "{userprograms}\DNA\DNA examples"; Filename: "{app}\examples"
Name: "{userprograms}\DNA\Getting started"; Filename: "https://tanvir-yzu.github.io/DNA_Programming_Language/getting-started/"

[Registry]
Root: HKCU; Subkey: "Software\Classes\TanvirYzu.DNA.Source"; ValueType: string; ValueData: "DNA source file"; Flags: uninsdeletekey; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\TanvirYzu.DNA.Source\shell\open\command"; ValueType: string; ValueData: """{win}\notepad.exe"" ""%1"""; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\.dna\OpenWithProgids"; ValueType: none; ValueName: "TanvirYzu.DNA.Source"; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: associate

[Code]
const
  StateKey = 'Software\Tanvir-yzu\DNA';

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Params, ErrorFile: String;
  Code: Integer;
  Reason: TArrayOfString;
begin
  Result := '';
  ExtractTemporaryFile('dependencies.ps1');
  Params := '-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "' +
    ExpandConstant('{tmp}\dependencies.ps1') + '" -OutputDir "' + ExpandConstant('{tmp}') + '"';
  if WizardIsTaskSelected('dependencies') and
     (not WizardSilent or (ExpandConstant('{param:AUTODEPS|0}') = '1')) then
    Params := Params + ' -InstallMissing';
  ErrorFile := ExpandConstant('{tmp}\failure.txt');
  DeleteFile(ErrorFile);
  WizardForm.PreparingLabel.Caption := 'Checking Python, LLVM, MSVC and Windows SDK. Downloads may take several minutes.';
  if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Params,
              ExpandConstant('{tmp}'), SW_SHOW, ewWaitUntilTerminated, Code) or (Code <> 0) then begin
    Result := 'Dependency check failed. Check PowerShell permissions and see SETUP.md.';
    if LoadStringsFromFile(ErrorFile, Reason) then
      if GetArrayLength(Reason) > 0 then Result := Reason[0];
    Log(Result);
  end;
end;

function SameDir(A, B: String): Boolean;
begin
  Result := CompareText(RemoveBackslashUnlessRoot(RemoveQuotes(Trim(A))), B) = 0;
end;

procedure UpdatePath(Add: Boolean);
var
  Entry, Original, Updated, Part, Owner: String;
  I, Start: Integer;
  Removed, HavePart: Boolean;
begin
  Entry := ExpandConstant('{app}');
  if not Add then begin
    if not RegQueryStringValue(HKCU, StateKey, 'AddedPath', Owner) then exit;
    if not SameDir(Owner, Entry) then exit;
  end;
  Original := '';
  RegQueryStringValue(HKCU, 'Environment', 'Path', Original);
  Updated := '';
  Start := 1;
  Removed := False;
  HavePart := False;
  for I := 1 to Length(Original) + 1 do begin
    if (I > Length(Original)) or (Original[I] = ';') then begin
      Part := Copy(Original, Start, I - Start);
      if (not Removed) and SameDir(Part, Entry) then begin
        if Add then exit;
        Removed := True;
      end else begin
        if HavePart then Updated := Updated + ';';
        Updated := Updated + Part;
        HavePart := True;
      end;
      Start := I + 1;
    end;
  end;
  if Add then begin
    Updated := Original;
    if Updated <> '' then Updated := Updated + ';';
    Updated := Updated + Entry;
  end;
  if Updated <> Original then begin
    if not RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Updated) then begin
      Log('Could not update the user PATH');
      exit;
    end;
  end;
  if Add then RegWriteStringValue(HKCU, StateKey, 'AddedPath', Entry)
  else RegDeleteValue(HKCU, StateKey, 'AddedPath');
end;

procedure InstallVSCode;
var
  Path: String;
  Code: Integer;
begin
  Path := ExpandConstant('{localappdata}\Programs\Microsoft VS Code\bin\code.cmd');
  if not FileExists(Path) then Path := ExpandConstant('{pf64}\Microsoft VS Code\bin\code.cmd');
  if FileExists(Path) then
    if Exec(Path, '--install-extension "' + ExpandConstant('{app}\dna-language.vsix') + '"',
            ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Code) then
      if Code = 0 then exit;
  SuppressibleMsgBox('Install VS Code and choose Extensions > Install from VSIX. Select ' +
    ExpandConstant('{app}\dna-language.vsix'), mbInformation, MB_OK, IDOK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Current: String;
begin
  if CurStep <> ssPostInstall then exit;
  DeleteFile(ExpandConstant('{app}\bin\updates\active'));
  UpdatePath(WizardIsTaskSelected('path'));
  if WizardIsTaskSelected('associate') then begin
    Current := '';
    RegQueryStringValue(HKCR, '.dna', '', Current);
    if Current = '' then
      RegWriteStringValue(HKCU, 'Software\Classes\.dna', '', 'TanvirYzu.DNA.Source');
  end;
  if WizardIsTaskSelected('vscode') then InstallVSCode;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Current: String;
begin
  if CurUninstallStep <> usUninstall then exit;
  UpdatePath(False);
  RegDeleteKeyIfEmpty(HKCU, StateKey);
  if RegQueryStringValue(HKCU, 'Software\Classes\.dna', '', Current) then
    if Current = 'TanvirYzu.DNA.Source' then RegDeleteValue(HKCU, 'Software\Classes\.dna', '');
end;
