@echo off
setlocal
 title Horizon
set "HORIZON_CODE=%~dp0."
set "HORIZON_PYTHON=%HORIZON_CODE%\.venv\Scripts\python.exe"
if exist "%HORIZON_PYTHON%" goto ready
set "HORIZON_PYTHON=%HORIZON_CODE%\.horizon\.venv\Scripts\python.exe"
if exist "%HORIZON_PYTHON%" goto ready
echo Horizon Python runtime is missing.
goto failed
:ready
if defined HORIZON_ARCHIVE for %%A in ("%HORIZON_ARCHIVE%") do set "HORIZON_ARCHIVE=%%~fA"
cd /d "%HORIZON_CODE%"
if /I "%~1"=="--sample" goto sample
if not "%~1"=="" goto command
start "Horizon" "%HORIZON_PYTHON:python.exe=pythonw.exe%" -X utf8 -m hostrun.desktop --code "%HORIZON_CODE%"
exit /b 0
:sample
start "Horizon Sample" "%HORIZON_PYTHON:python.exe=pythonw.exe%" -X utf8 -m hostrun.desktop --code "%HORIZON_CODE%" --sample
exit /b 0
:command
if not defined HORIZON_ARCHIVE (
  "%HORIZON_PYTHON%" -X utf8 -m hostrun.cli --code "%HORIZON_CODE%" %*
  exit /b
)
"%HORIZON_PYTHON%" -X utf8 -m hostrun.cli --code "%HORIZON_CODE%" --archive "%HORIZON_ARCHIVE%" %*
exit /b %errorlevel%
:failed
echo.
echo Horizon could not start. Please review the error above.
pause
exit /b 1
