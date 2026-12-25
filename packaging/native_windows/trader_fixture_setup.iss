; Native per-user Trader viewer installer, unsigned fictional QA only.
; Compile with /DStageDir /DOutputPath /DApprovedHash /DFixtureVersion.
; Never install directly on an owner's machine through CI. No auto-launch.
#ifndef StageDir
  #error StageDir required
#endif
#ifndef OutputPath
  #error OutputPath required
#endif
#ifndef ApprovedHash
  #error ApprovedHash required
#endif
#ifndef FixtureVersion
  #error FixtureVersion required
#endif

[Setup]
AppId={{D0A3A9DB-39F3-4976-850B-E63D36A4D002}
AppName=Monstera Trader Viewer (Fictional QA)
AppVersion={#FixtureVersion}
AppPublisher=Monstera (unsigned fixture)
DefaultDirName={localappdata}\MonsteraTraderNativeFixture
DisableDirPage=yes
DisableProgramGroupPage=yes
DefaultGroupName=Monstera Trader Fixture
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputPath}
OutputBaseFilename=Monstera-Trader-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchiveExtraction=full
CloseApplications=no
RestartApplications=no
UninstallDisplayName=Monstera Trader Viewer (Fictional QA)
SetupLogging=yes

[Files]
Source: "{#StageDir}\runtime.zip"; Flags: dontcopy noencryption
Source: "{#StageDir}\candidate.pyz"; Flags: dontcopy noencryption
Source: "{#StageDir}\runtime\*"; DestDir: "{app}\runtime"; Flags: ignoreversion
Source: "{#StageDir}\viewer_package.py"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "{#StageDir}\trader_package.py"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "{#StageDir}\trader_launch.py"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "{#StageDir}\trader_tool.py"; DestDir: "{app}\tools"; Flags: ignoreversion
Source: "{#StageDir}\native-install.marker"; DestDir: "{app}"; Flags: ignoreversion uninsneveruninstall
Source: "{#StageDir}\native-build-manifest.json"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userdesktop}\Monstera Trader Fixture"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\tools\trader_launch.py"""; WorkingDir: "{app}"
Name: "{group}\Monstera Trader Fixture"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\tools\trader_launch.py"""; WorkingDir: "{app}"
Name: "{group}\Rollback verified fixture"; Filename: "{app}\runtime\python.exe"; Parameters: """{app}\tools\trader_tool.py"" rollback --root ""{app}\program"""; WorkingDir: "{app}"
Name: "{group}\Uninstall Monstera Trader Fixture"; Filename: "{uninstallexe}"

[Code]
const
  ReparseFlag = $400;
  MarkerText = 'MONSTERA_FICTIONAL_NATIVE_TRADER_SETUP_V1';

function GetFileAttributesW(lpFileName: string): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function LinkedPath(const Path: string): Boolean;
var A: LongWord;
begin
  A := GetFileAttributesW(Path);
  Result := (A <> $FFFFFFFF) and ((A and ReparseFlag) <> 0);
end;

function SafeTree(const Path: string; Depth: Integer; var Count: Integer): Boolean;
var
  R: TFindRec;
  Child: string;
begin
  Result := False;
  if LinkedPath(Path) or (Depth > 5) then exit;
  if not DirExists(Path) then begin Result := not FileExists(Path); exit; end;
  if FindFirst(AddBackslash(Path) + '*', R) then begin
    try
      repeat
        if (R.Name <> '.') and (R.Name <> '..') then begin
          Count := Count + 1;
          if Count > 1000 then exit;
          Child := AddBackslash(Path) + R.Name;
          if LinkedPath(Child) then exit;
          if DirExists(Child) then
            if not SafeTree(Child, Depth + 1, Count) then exit;
        end;
      until not FindNext(R);
    finally
      FindClose(R);
    end;
  end;
  Result := True;
end;

function SafeRootPath(const P: string): Boolean;
var
  Parent: string;
  Count: Integer;
  MarkerSize: Integer;
  Text: AnsiString;
begin
  Result := False;
  if CompareText(P, ExpandConstant('{localappdata}\MonsteraTraderNativeFixture')) <> 0 then exit;
  Parent := P;
  while Length(Parent) > 3 do begin
    if LinkedPath(Parent) then exit;
    Parent := ExtractFileDir(Parent);
  end;
  if DirExists(P) then begin
    if LinkedPath(AddBackslash(P) + 'native-install.marker') then exit;
    if not FileExists(AddBackslash(P) + 'native-install.marker') then exit;
    if not FileSize(AddBackslash(P) + 'native-install.marker', MarkerSize) then exit;
    if MarkerSize <> Length(MarkerText) then exit;
    if not LoadStringFromFile(AddBackslash(P) + 'native-install.marker', Text) then exit;
    if Text <> MarkerText then exit;
    Count := 0;
    if not SafeTree(P, 0, Count) then exit;
  end else if FileExists(P) then exit;
  if DirExists(AddBackslash(P) + 'program\trader-activation.lock') then exit;
  Result := True;
end;

function SafeRoot: Boolean;
begin
  Result := SafeRootPath(ExpandConstant('{app}'));
end;

function InitializeSetup: Boolean;
begin
  { Refuse even before wizard initialization can create or clean paths.
    PrepareToInstall checks the actual selected root again. }
  Result := SafeRootPath(ExpandConstant('{localappdata}\MonsteraTraderNativeFixture'));
  if not Result then Log('Foreign, linked or active fixed fixture root refused at initialization.');
end;

function PrepareToInstall(var NeedsRestart: Boolean): string;
var
  ProbeRuntime, ProbeRoot, ProbeArgs: string;
  ReturnCode: Integer;
begin
  Result := 'Refusing a foreign, linked or active fixture installation directory.';
  if not SafeRoot then exit;
  Result := 'Bundled runtime or fictional package preflight failed. Installation not started.';
  try
    ProbeRuntime := ExpandConstant('{tmp}\probe-runtime');
    ProbeRoot := ExpandConstant('{tmp}\preflight-program');
    if not FileExists(ExpandConstant('{tmp}\runtime.zip')) then ExtractTemporaryFile('runtime.zip');
    if not FileExists(ExpandConstant('{tmp}\candidate.pyz')) then ExtractTemporaryFile('candidate.pyz');
    if not FileExists(ExpandConstant('{tmp}\viewer_package.py')) then ExtractTemporaryFile('viewer_package.py');
    if not FileExists(ExpandConstant('{tmp}\trader_package.py')) then ExtractTemporaryFile('trader_package.py');
    if not FileExists(ExpandConstant('{tmp}\trader_tool.py')) then ExtractTemporaryFile('trader_tool.py');
    if not DirExists(ProbeRuntime) then begin
      if not ForceDirectories(ProbeRuntime) then exit;
      ExtractArchive(ExpandConstant('{tmp}\runtime.zip'), ProbeRuntime, '', True, nil);
    end;
    ProbeArgs := '"' + ExpandConstant('{tmp}\trader_tool.py') +
      '" install --root "' + ProbeRoot + '" --package "' + ExpandConstant('{tmp}\candidate.pyz') +
      '" --approved-sha256 "{#ApprovedHash}"';
    if not Exec(AddBackslash(ProbeRuntime) + 'python.exe', ProbeArgs,
      ProbeRuntime, SW_HIDE, ewWaitUntilTerminated, ReturnCode) then exit;
    if ReturnCode <> 0 then exit;
    Result := '';
  except
    Log('Fictional installer preflight failed.');
  end;
end;

procedure RunPackage(const Action, Extra: string);
var
  ReturnCode: Integer;
begin
  if not Exec(ExpandConstant('{app}\runtime\python.exe'),
    '"' + ExpandConstant('{app}\tools\trader_tool.py') + '" ' + Action +
    ' --root "' + ExpandConstant('{app}\program') + '"' + Extra,
    ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ReturnCode) then
      RaiseException('Could not start bundled Python fixture installer.');
  if ReturnCode <> 0 then
      RaiseException('Viewer package verification or activation failed. No new release was accepted.');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then begin
    if not SafeRoot then RaiseException('Unsafe installation directory or active viewer.');
    RunPackage('install',' --package "' + ExpandConstant('{tmp}\candidate.pyz') +
      '" --approved-sha256 "{#ApprovedHash}"');
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then begin
    if not SafeRoot then RaiseException('Close the viewer; refusing foreign or unsafe uninstall root.');
    RunPackage('deactivate','');
  end;
end;
