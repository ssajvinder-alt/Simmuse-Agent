@echo off
setlocal
REM Simmuse Agent - Windows setup. Double-click this file.
REM It asks for administrator rights, then installs Simmuse from install.ps1 next to it.

net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Requesting administrator permission...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

set "HERMES_REPO_URL=https://github.com/ssajvinder-alt/Simmuse-Agent.git"
echo.
echo  Installing Simmuse Agent. This can take several minutes...
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if %errorlevel% neq 0 (
    echo.
    echo  Installation failed. Copy the error text above and send it for help.
    pause
    exit /b 1
)
echo.
echo  Done. Close this window, open a NEW PowerShell window and type:  hermes
pause
