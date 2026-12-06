; Inno Setup script: wraps the PyInstaller folder into PriceChangeExplainer-Setup-<version>.exe
;   iscc installer\pcx.iss /DMyVersion=1.0.0
#ifndef MyVersion
  #define MyVersion "1.0.0"
#endif
[Setup]
AppName=Price Change Explainer
AppVersion={#MyVersion}
AppPublisher=Haziq Zulkifli
DefaultDirName={autopf}\PriceChangeExplainer
DefaultGroupName=Price Change Explainer
OutputDir=..\dist
OutputBaseFilename=PriceChangeExplainer-Setup-{#MyVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
LicenseFile=..\LICENSE

[Files]
Source: "..\dist\PriceChangeExplainer\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Price Change Explainer"; Filename: "{app}\PriceChangeExplainer.exe"
Name: "{userdesktop}\Price Change Explainer"; Filename: "{app}\PriceChangeExplainer.exe"

[Run]
Filename: "{app}\PriceChangeExplainer.exe"; Description: "Start Price Change Explainer"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    if MsgBox('Also remove my data (settings, AI run log)?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\PriceChangeExplainer'), True, True, True);
end;
