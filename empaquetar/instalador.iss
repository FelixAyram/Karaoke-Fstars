#ifndef Version
  #define Version "0.0.0"
#endif
[Setup]
AppId={{6B0D0E0C-7C63-4E0B-9B7B-0F57A2B5C1F5}
AppName=Karaoke Fstars
AppVersion={#Version}
AppPublisher=FelixAyram
AppPublisherURL=https://github.com/FelixAyram/Karaoke-Fstars
DefaultDirName={localappdata}\Programs\Karaoke Fstars
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=Karaoke-Fstars-Instalador
SetupIconFile=..\web\icono.ico
UninstallDisplayIcon={app}\Karaoke Fstars.exe
UninstallDisplayName=Karaoke Fstars
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
SetupMutex=KaraokeFstarsInstala
Uninstallable=not Portatil

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"

[InstallDelete]
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "..\dist\Karaoke Fstars\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Karaoke Fstars"; Filename: "{app}\Karaoke Fstars.exe"; AppUserModelID: "fstars.karaoke"; Check: not Portatil
Name: "{autodesktop}\Karaoke Fstars"; Filename: "{app}\Karaoke Fstars.exe"; AppUserModelID: "fstars.karaoke"; Tasks: escritorio; Check: not Portatil

[Run]
Filename: "{app}\Karaoke Fstars.exe"; Description: "Abrir Karaoke Fstars"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Karaoke Fstars.exe"; Parameters: "--actualizado"; Flags: nowait skipifnotsilent; Check: Abrir

[UninstallDelete]
; datos y grabaciones quedan: son del usuario
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\__pycache__"

[Code]
{ Lo usa la app para actualizarse sola: /PORTABLE=1 no registra nada en Windows, /ABRIR=1 la vuelve a abrir }
function Portatil: Boolean;
begin
  Result := ExpandConstant('{param:PORTABLE|0}') = '1';
end;

function Abrir: Boolean;
begin
  Result := ExpandConstant('{param:ABRIR|0}') = '1';
end;

function InitializeSetup: Boolean;
var
  i: Integer;
begin
  Result := True;
  if WizardSilent then
  begin
    { "Karaoke Fstars.exe" mantiene este candado hasta que la app termina de cerrarse }
    for i := 1 to 150 do
      if CheckForMutexes('Local\KaraokeFstars') then Sleep(200) else break;
    Result := not CheckForMutexes('Local\KaraokeFstars');
    Sleep(1500);
  end;
end;
