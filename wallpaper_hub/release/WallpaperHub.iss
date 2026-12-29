; Inno Setup 6. Use scripts\release.ps1 to supply the staged EXE and version.
#ifndef AppExe
  #error Run scripts\release.ps1 after scripts\build.bat
#endif
#ifndef AppVersion
  #error Missing AppVersion
#endif

[Setup]
AppId=WallpaperHub.Trial
AppName=Wallpaper Hub Trial
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}.0
VersionInfoTextVersion={#AppVersion}
VersionInfoProductVersion={#AppVersion}.0
VersionInfoProductTextVersion={#AppVersion}
VersionInfoProductName=Wallpaper Hub Trial
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\WallpaperHub
DisableDirPage=yes
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\WallpaperHub.exe
SetupIconFile=..\resources\app.ico
InfoBeforeFile=..\docs\Trial.txt
CloseApplications=yes
RestartApplications=no
Compression=lzma2
SolidCompression=yes
#ifdef SignRelease
SignTool=whtrusted
SignedUninstaller=yes
#endif

[Files]
; Only private program files may be replaced by a manually selected older build.
Source: "{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\Trial.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Wallpaper Hub Trial\Wallpaper Hub"; Filename: "{app}\WallpaperHub.exe"; WorkingDir: "{app}"
Name: "{userprograms}\Wallpaper Hub Trial\About and Privacy"; Filename: "{app}\Trial.txt"; WorkingDir: "{app}"

; No recursive cleanup. User data, including custom downloads, is never an installer payload.
