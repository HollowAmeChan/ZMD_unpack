@echo off
setlocal
set "ROOT=%~dp0"
set "WORKSPACE=%~1"

if defined WORKSPACE if exist "%WORKSPACE%\workspace.json" set "WORKSPACE=%WORKSPACE%\workspace.json"

if defined WORKSPACE (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%endfield.ps1" ui -Workspace "%WORKSPACE%"
) else (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%endfield.ps1" ui
)

if errorlevel 1 (
    echo.
    echo Endfield workspace UI failed. See the error above.
    pause
)
endlocal
