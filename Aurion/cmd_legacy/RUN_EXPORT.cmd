@echo off
setlocal enableextensions

REM RUN_EXPORT.cmd
REM Deterministic export surfaces (game MVP bundle + reports).
REM Outputs under work_root:\exports and work_root:\reports
REM Usage:
REM   RUN_EXPORT.cmd [work_root]

set "ROOT=%~dp0"
cd /d "%ROOT%"

set "WORK=%~1"
if "%WORK%"=="" set "WORK=%ROOT%_work"

echo [RUN_EXPORT] work_root=%WORK%

python tools\game_export_bundle_v1.py --work-root "%WORK%"
if not "%ERRORLEVEL%"=="0" exit /b %ERRORLEVEL%

echo [RUN_EXPORT] wrote:
echo   %WORK%\exports\game_mvp_v1.zip
echo   %WORK%\reports\game_export_bundle.json

exit /b 0
