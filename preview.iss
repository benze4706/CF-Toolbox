#define Version "1.2.1"
#ifdef TestBuild
#define Identifier "CF-Toolbox-Test-110"
#else
#define Identifier "CF-Toolbox"
#endif
[Setup]
AppId={#Identifier}
AppName=CF Toolbox
AppVersion={#Version}
VersionInfoVersion=1.2.1.0
AppPublisher=benze4706
AppPublisherURL=https://github.com/benze4706/CF-Toolbox
AppUpdatesURL=https://github.com/benze4706/CF-Toolbox/releases
DefaultDirName={localappdata}\Programs\{#Identifier}
DefaultGroupName=CF Toolbox
PrivilegesRequired=lowest
UsePreviousAppDir=yes
DisableDirPage=no
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
OutputDir=dist
#ifdef TestBuild
OutputBaseFilename=InstallerTest
#else
OutputBaseFilename=CF-Toolbox-v{#Version}-Setup-x64
#endif
SetupIconFile=app.ico
UninstallDisplayIcon={app}\CF-Toolbox.exe
UninstallDisplayName=CF Toolbox {#Version}
UninstallFilesDir={app}\uninstall
#ifdef NoRegistryTest
CreateUninstallRegKey=no
#else
CreateUninstallRegKey=yes
#endif
Uninstallable=yes
AppMutex=CF.Toolbox.Preview.Session
CloseApplications=no
RestartApplications=no
AllowRootDirectory=no
DirExistsWarning=no
DisableWelcomePage=no
[Messages]
SetupAppTitle=安装
SetupWindowTitle=安装 %1
WelcomeLabel1=欢迎安装 [name]
WelcomeLabel2=版本 {#Version}  ·  Windows x64 正式版%n%n支持选择安装路径，保留历史记录，并统一桌面与开始菜单快捷方式。请先关闭正在运行的 CF Toolbox。%n%n仅为当前用户安装，内置 Xray 和 Mihomo 内核。
ClickNext=单击“下一步”继续。
ButtonBack=上一步(&B)
ButtonNext=下一步(&N)
ButtonInstall=安装(&I)
ButtonCancel=取消
ButtonFinish=完成
ButtonOK=确定
ButtonYes=是(&Y)
ButtonNo=否(&N)
ButtonBrowse=浏览…
ButtonWizardBrowse=浏览…
ButtonNewFolder=新建文件夹
WizardSelectDir=选择安装位置
SelectDirDesc=将 [name] 安装到哪个目录？
SelectDirLabel3=安装程序会将文件写入下方目录。升级时请保留检测到的原安装路径。
SelectDirBrowseLabel=可直接修改盘符和文件夹名称，或单击“浏览”选择位置。
DiskSpaceMBLabel=需要至少 [mb] MB 可用磁盘空间。
BrowseDialogTitle=选择文件夹
BrowseDialogLabel=选择安装文件夹，然后单击“确定”。
WizardSelectTasks=快捷方式
SelectTasksDesc=选择需要创建的快捷方式
SelectTasksLabel2=可按需勾选以下选项。
WizardReady=准备安装
ReadyLabel1=请确认安装位置和快捷方式。
ReadyLabel2a=单击“安装”继续，或单击“上一步”修改。
ReadyMemoDir=安装目录
ReadyMemoTasks=快捷方式
WizardInstalling=正在安装
InstallingLabel=正在安装 [name]，请稍候。
StatusExtractFiles=正在解压文件…
FinishedHeadingLabel=安装完成
FinishedLabel=已安装 [name]。可从 Windows 设置的“已安装的应用”中卸载。
FinishedLabelNoIcons=已安装 [name]。可从安装目录打开 CF-Toolbox.exe。
UninstallAppTitle=卸载
UninstallAppFullTitle=卸载 %1
ConfirmUninstall=确认卸载 %1 和相关快捷方式吗？%n%n默认保留设置和历史记录。
UninstallStatusLabel=正在卸载 %1，请稍候。
UninstalledAll=已卸载 %1。
UninstalledMost=已卸载 %1。部分文件仍在使用，请关闭程序后检查安装目录。
[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"
Name: "starticon"; Description: "添加到开始菜单"
[InstallDelete]
Type: files; Name: "{userdesktop}\CF Toolbox 预览版.lnk"
Type: files; Name: "{userdesktop}\CF Toolbox Preview.lnk"
Type: files; Name: "{userdesktop}\CF Toolbox v1.0.lnk"
Type: filesandordirs; Name: "{userprograms}\CF Toolbox Preview"
[Files]
Source: "dist\payload.txt"; Flags: dontcopy
Source: "dist\staging\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "Data\*,portable.flag,package.json,Install-CF.bat,install_preview.py"
#ifdef TestBuild
Source: "{src}\missing-for-test.bin"; DestDir: "{app}"; Flags: external ignoreversion; ExternalSize: 1; Check: TestFailure
#endif
[Icons]
Name: "{userdesktop}\CF Toolbox"; Filename: "{app}\CF-Toolbox.exe"; IconFilename: "{app}\CF-Toolbox.exe"; IconIndex: 0; WorkingDir: "{app}"; Comment: "CF Toolbox"; Tasks: desktopicon
Name: "{group}\CF Toolbox"; Filename: "{app}\CF-Toolbox.exe"; IconFilename: "{app}\CF-Toolbox.exe"; IconIndex: 0; WorkingDir: "{app}"; Comment: "CF Toolbox"; Tasks: starticon
Name: "{group}\卸载 CF Toolbox"; Filename: "{uninstallexe}"; IconFilename: "{app}\CF-Toolbox.exe"; IconIndex: 0; Tasks: starticon
[Run]
Filename: "{app}\CF-Toolbox.exe"; Description: "启动 CF Toolbox"; Flags: nowait postinstall skipifsilent
[UninstallDelete]
Type: files; Name: "{app}\bin\mihomo.previous\mihomo.exe"
Type: files; Name: "{app}\bin\mihomo.previous\version.json"
Type: files; Name: "{app}\bin\mihomo.previous\LICENSE"
Type: dirifempty; Name: "{app}\bin\mihomo.previous"
Type: files; Name: "{app}\bin\xray\xray.previous.exe"
Type: files; Name: "{app}\bin\xray\xray.rollback.tmp"
Type: files; Name: "{app}\bin\xray\version.previous.json"
Type: files; Name: "{app}\bin\xray\version.rollback.tmp"
[Code]
var
  RemoveData: Boolean;
  Saved: TArrayOfString;
  Completed: Boolean;

function BackupPath(I: Integer): String;
begin
  Result := ExpandConstant('{tmp}\previous-') + IntToStr(I);
end;

procedure SavePrevious(Dest: String);
var I: Integer;
begin
  if not FileExists(Dest) then Exit;
  I := GetArrayLength(Saved);
  if not CopyFile(Dest,BackupPath(I),True) then
    RaiseException('无法备份文件，请先关闭程序。' + Dest);
  SetArrayLength(Saved,I+1);
  Saved[I] := Dest;
end;

procedure CurStepChanged(Step: TSetupStep);
var Names: TArrayOfString; I: Integer;
begin
  if (Step = ssInstall) and DirExists(ExpandConstant('{app}')) then begin
    ExtractTemporaryFile('payload.txt');
    if not LoadStringsFromFile(ExpandConstant('{tmp}\payload.txt'), Names) then
      RaiseException('无法读取安装清单。');
    for I := 0 to GetArrayLength(Names)-1 do
      SavePrevious(AddBackslash(ExpandConstant('{app}')) + Names[I]);
  end;
  if Step = ssPostInstall then Completed := True;
end;

procedure DeinitializeSetup;
var I: Integer; Failed: Boolean;
begin
  if Completed then Exit;
  Failed := False;
  for I := GetArrayLength(Saved)-1 downto 0 do
    if not CopyFile(BackupPath(I),Saved[I],False) then begin
      Log('Restore failed ' + Saved[I]);
      Failed := True;
    end;
  Log('Rollback files ' + IntToStr(GetArrayLength(Saved)));
  if Failed then SuppressibleMsgBox('部分文件恢复失败，请重装原版本。',mbError,MB_OK,IDOK);
end;

function NonEmpty(const Dir: String): Boolean;
var Item: TFindRec;
begin
  Result := False;
  if FindFirst(Dir + '\*', Item) then
  try
    repeat
      if (Item.Name <> '.') and (Item.Name <> '..') then begin
        Result := True;
        Break;
      end;
    until not FindNext(Item);
  finally
    FindClose(Item);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var Dir, Prior: String;
begin
  Result := '';
  Dir := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  Prior := '';
  if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#Identifier}_is1', 'InstallLocation', Prior) then
    Prior := RemoveBackslashUnlessRoot(Prior);
  if (Length(Dir) > 175) or (Pos(';', Dir)>0) then begin
    Result := '请使用长度不超过 175 个字符且不含分号的目录。';
    Exit;
  end;
  if (Prior <> '') and (CompareText(Dir,Prior)<>0) then begin
    Result := '已安装到 ' + Prior + '。请使用原位置升级，或卸载后选择新位置。';
    Exit;
  end;
  if NonEmpty(Dir) and (Prior = '') and not
    (FileExists(Dir+'\CF-Toolbox.exe') and FileExists(Dir+'\desktop.py') and
     FileExists(Dir+'\workbench.py') and FileExists(Dir+'\runtime\python.exe') and
     not FileExists(Dir+'\portable.flag')) then
    Result := '该文件夹已有其他内容，请选择空目录或新文件夹。';
end;

#ifdef TestBuild
function TestFailure: Boolean;
begin
  Result := ExpandConstant('{param:INJECT|0}') = '1';
end;
#endif

procedure CurUninstallStepChanged(Step: TUninstallStep);
var Code: Integer;
begin
  if Step = usUninstall then begin
    RemoveData := False;
    if not UninstallSilent then
      RemoveData := MsgBox('是否同时删除本机预览版设置、缓存和测速历史？'+#13#10+
        '选“否”保留数据，便于下次安装后继续使用。选“是”将永久清理这些记录。',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
    if RemoveData then begin
      if not Exec(ExpandConstant('{app}\runtime\python.exe'), '-E -s -B cleanup_data.py --delete-preview-data',
          ExpandConstant('{app}'),SW_HIDE,ewWaitUntilTerminated,Code) or (Code<>0) then
        MsgBox('数据未完全清理，请检查用户数据目录。',mbInformation,MB_OK);
    end;
  end;
end;
