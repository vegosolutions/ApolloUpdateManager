; Instalador Windows v1.0.0. Compilar SOMENTE no Windows com Inno Setup 6.
; Nao instala agendamento automaticamente nem altera a pasta do Apollo.
#define AppName "Apollo Update Manager"
#ifndef AppVersion
#define AppVersion "1.1.3"
#endif
#ifndef ReleaseDir
#define ReleaseDir "..\dist\ApolloUpdateManager"
#endif
#define AppExeName "ApolloUpdateManager.exe"

[Setup]
AppId={{76C51C40-6C48-45EB-810A-3A7C3E1F9D30}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Equipe de TI
DefaultDirName={localappdata}\Programs\ApolloUpdateManager
DefaultGroupName={#AppName}
OutputDir=..\dist\instalador
OutputBaseFilename=ApolloUpdateManager_Setup_v{#AppVersion}
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no
SetupIconFile=..\assets\icons\apollo_update_manager_icon.ico
UninstallDisplayIcon={app}\{#AppExeName}

[Files]
Source: "{#ReleaseDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; Novas instalacoes guardam config e cache no LocalAppData da conta do usuario.
; Pilotos antigos permanecem em ProgramData para nao perder historico/cache.
; O instalador NAO concede permissao de escrita global em ProgramData.

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos:"; Flags: unchecked

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Abrir Apollo Update Manager"; Flags: nowait postinstall skipifsilent runasoriginaluser

; Dados existentes em ProgramData ou LocalAppData nao fazem parte de [Files] e sao preservados.
; Migracao voluntaria na GUI: Automacao > Ativar / Atualizar.
; A primeira abertura configura os dois caminhos; nao baixa pacotes automaticamente.
; O desinstalador nao remove tarefas existentes: desativar antes de desinstalar.
