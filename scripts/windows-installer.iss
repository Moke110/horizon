[Setup]
AppName=Horizon
AppVersion=0.1.0
DefaultDirName={localappdata}\Programs\Horizon
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\tmp\package
OutputBaseFilename=Horizon-windows-x64
SetupIconFile=..\src\desktop\assets\horizon.ico
Compression=lzma2/fast

[Files]
Source: "..\tmp\package\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Horizon"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 -m hostrun.desktop --code ""{app}"""; WorkingDir: "{app}"; IconFilename: "{app}\src\desktop\dist\assets\horizon.ico"
