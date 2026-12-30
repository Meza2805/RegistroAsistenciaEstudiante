; Instalador de SPAE para Windows. Lo compila empaquetar/construir.py
#ifndef Version
  #define Version "1.5.0"
#endif

[Setup]
AppId={{6E0B7C52-3A0D-4B7E-9C15-5D0A2F9E7A41}
AppName=SPAE
AppVersion={#Version}
AppVerName=SPAE {#Version}
AppPublisher=Rafael Teach
AppPublisherURL=https://rafaelteach.com/spae
VersionInfoVersion={#Version}
VersionInfoDescription=Instalador de SPAE, asistencia estudiantil
; Solo para el usuario: no pide permisos de administrador
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\SPAE
DisableWelcomePage=no
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; Si SPAE está abierto, pide cerrarlo antes de actualizar
AppMutex=SPAE_Asistencia_Abierto
CloseApplications=no
OutputDir=..\dist
OutputBaseFilename=SPAE-Instalador
SetupIconFile=..\assets\asistencia.ico
UninstallDisplayIcon={app}\app\assets\asistencia.ico
UninstallDisplayName=SPAE
WizardStyle=modern
WizardImageFile=lateral.png
WizardSmallImageFile=esquina.png
Compression=lzma2/ultra64
SolidCompression=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
es.WelcomeLabel1=Bienvenido a SPAE
es.WelcomeLabel2=Se instalará SPAE {#Version}, para llevar la asistencia, las notas y el Cuaderno Docente de sus grupos.%n%nSus datos se guardan solo en esta computadora. Si ya usaba SPAE, se conservan.
es.FinishedHeadingLabel=SPAE está listo
es.ConfirmUninstall=¿Quitar SPAE de esta computadora?%n%nSus datos no se borran: quedan guardados por si lo instala de nuevo.

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"

[InstallDelete]
; Al actualizar, quita los archivos del programa anterior (los datos viven aparte, en %APPDATA%\spae)
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\DLLs"

[Files]
Source: "..\dist\SPAE\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\SPAE"; Filename: "{app}\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\asistencia.ico"; AppUserModelID: "RafaelTeach.SPAE"; Comment: "Asistencia, notas y Cuaderno Docente"
Name: "{autodesktop}\SPAE"; Filename: "{app}\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\asistencia.ico"; AppUserModelID: "RafaelTeach.SPAE"; Comment: "Asistencia, notas y Cuaderno Docente"; Tasks: escritorio

[Run]
Filename: "{app}\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}\app"; Description: "Abrir SPAE ahora"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Lo que Python genera al ejecutarse
Type: filesandordirs; Name: "{app}\app"
