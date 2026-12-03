# Install a local, console-free shortcut; no system security policy changes.
param([string]$ShortcutDirectory)
$ErrorActionPreference = 'Stop'
$code = Split-Path -Parent $PSScriptRoot
$python = @('runtime\pythonw.exe', '.venv\Scripts\pythonw.exe', '.horizon\.venv\Scripts\pythonw.exe') | ForEach-Object { Join-Path $code $_ } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $python) { throw 'Horizon pythonw runtime is missing.' }
$archive = Join-Path (Split-Path -Parent $code) 'horizon-archive'
$shell = New-Object -ComObject WScript.Shell
$destinations = @((Join-Path $code 'Horizon.lnk'))
if ($ShortcutDirectory) {
    $destinations += Join-Path (Resolve-Path -LiteralPath $ShortcutDirectory) '启动 Horizon.lnk'
}
foreach ($destination in $destinations) {
    $link = $shell.CreateShortcut($destination)
    $link.TargetPath = $python
    $link.Arguments = '-B -X utf8 -m hostrun.desktop --code "' + $code + '" --archive "' + $archive + '"'
    $link.WorkingDirectory = $code
    $link.Description = 'Horizon Research Agent'
    $link.IconLocation = (Join-Path $code 'src\desktop\assets\horizon.ico') + ',0'
    $link.Save()
    Unblock-File -LiteralPath $destination
    Write-Output $destination
}
Unblock-File -LiteralPath $python
