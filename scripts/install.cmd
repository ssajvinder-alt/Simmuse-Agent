@echo off
REM ============================================================================
REM Saju Rai Installer for Windows (CMD wrapper)
REM ============================================================================
REM This batch file launches the PowerShell installer for users running CMD.
REM
REM Usage:
REM   curl -fsSL https://raw.githubusercontent.com/ssajvinder-alt/Simmuse-Agent/main/scripts/install.cmd -o install.cmd && install.cmd && del install.cmd
REM
REM Or if you're already in PowerShell, use the direct command instead:
REM   $env:HERMES_REPO_URL='https://github.com/ssajvinder-alt/Simmuse-Agent.git'; iex (irm https://raw.githubusercontent.com/ssajvinder-alt/Simmuse-Agent/main/scripts/install.ps1)
REM ============================================================================

echo.
echo  Saju Rai Installer
echo  Launching PowerShell installer...
echo.

powershell -ExecutionPolicy ByPass -NoProfile -Command "$env:HERMES_REPO_URL='https://github.com/ssajvinder-alt/Simmuse-Agent.git'; iex (irm https://raw.githubusercontent.com/ssajvinder-alt/Simmuse-Agent/main/scripts/install.ps1)"

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo  Installation failed. Please try running PowerShell directly:
    echo    powershell -ExecutionPolicy ByPass -c "$env:HERMES_REPO_URL='https://github.com/ssajvinder-alt/Simmuse-Agent.git'; iex (irm https://raw.githubusercontent.com/ssajvinder-alt/Simmuse-Agent/main/scripts/install.ps1)"
    echo.
    pause
    exit /b 1
)
