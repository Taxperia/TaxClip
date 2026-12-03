; TaxClip kurulum betiği (Inno Setup 6)
; Derleme:  ISCC.exe /DAppVersion=1.2.5 installer\TaxClip.iss
; Girdi:    dist\TaxClip\  (PyInstaller çıktısı, TaxClip.spec)
; Çıktı:    release\TaxClip-v<sürüm>-setup-x64.exe

#ifndef AppVersion
  #define AppVersion "1.2.5"
#endif
#define AppName "TaxClip"
#define AppExe "TaxClip.exe"
#define AppPublisher "Taxperia"
#define AppURL "https://github.com/Taxperia/TaxClip"

[Setup]
AppId={{7C1E2B54-9A3D-4F6E-8B21-5D0C4A9E3F17}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Yönetici izni gerekmeden kullanıcıya özel kurulum (istenirse tüm kullanıcılar)
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=TaxClip-v{#AppVersion}-setup-x64
SetupIconFile=..\assets\icons\logo.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName={#AppName}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Kurulum
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Çalışan TaxClip'i güncelleme/kaldırma öncesi kapat
CloseApplications=force
RestartApplications=no
LicenseFile=..\LICENSE.md

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\TaxClip\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM {#AppExe} /F"; Flags: runhidden; RunOnceId: "KillTaxClip"

[UninstallDelete]
; "Windows ile başlat" kısayolu (kullanıcı verisi %APPDATA%\TaxClip korunur)
Type: files; Name: "{userstartup}\TaxClip.lnk"

[Registry]
; Sihirbazda seçilen dil: uygulama ilk açılışta arayüzü bu dilde başlatır
; (değerler: turkish / english; daha önce seçilmiş dil ayarını değiştirmez)
Root: HKCU; Subkey: "Software\TaxClip"; ValueType: string; ValueName: "InstallLanguage"; ValueData: "{language}"; Flags: uninsdeletekeyifempty uninsdeletevalue
; Kaldırırken otomatik başlatma kaydını temizle (uygulama bu değeri kendisi oluşturur)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "TaxClip"; Flags: uninsdeletevalue dontcreatekey
