[Setup]
AppName=Horizon
AppVersion=0.1.0
DefaultDirName={localappdata}\Programs\Horizon
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\tmp\package
OutputBaseFilename=Horizon-windows-x64
Compression=lzma2/fast

[Files]
Source: "..\src\*"; DestDir: "{app}\src"; Flags: recursesubdirs createallsubdirs
Source: "..\contracts\*"; DestDir: "{app}\contracts"; Flags: recursesubdirs createallsubdirs
Source: "..\tmp\package\runtime\*"; DestDir: "{app}\runtime"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Horizon"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 -m hostrun.desktop --code ""{app}"""; WorkingDir: "{app}"; IconFilename: "{app}\src\desktop\assets\horizon.ico"
