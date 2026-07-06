@echo off
setlocal enableextensions

REM Aurion Demo State Reset (Windows)
REM Deletes tmp/demo*, reports/demo*, _aurion_work_root/demo* paths.
REM NEVER deletes source files, tests, docs, manifests, or gold files.
REM
REM Usage:
REM   RUN_RESET_DEMO_STATE.cmd
REM   RUN_RESET_DEMO_STATE.cmd --dry-run

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

echo.
echo [AURION] Resetting demo state...
echo.

python "%ROOT%\tools\reset_demo_state_v1.py" %*
set "EXIT=%ERRORLEVEL%"

echo.
if "%EXIT%"=="0" (
    echo [AURION] Demo state reset complete.
) else (
    echo [AURION] Reset finished with errors (exit %EXIT%).
)
echo.

if /I "%~1"=="--no-pause" (
    endlocal
    exit /b %EXIT%
)
if /I "%~1"=="--dry-run" (
    endlocal
    exit /b %EXIT%
)

pause
endlocal
exit /b %EXIT%
