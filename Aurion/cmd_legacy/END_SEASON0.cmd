@echo off
setlocal enableextensions

set ROOT=%~dp0
cd /d %ROOT%

if "%AURION_WORKDIR%"=="" set AURION_WORKDIR=%ROOT%workdir_season0

echo [Season0] ending + exporting at %AURION_WORKDIR%
python -m tools.season0 --action end --workdir %AURION_WORKDIR%
if errorlevel 1 exit /b %ERRORLEVEL%

echo [Season0] OK
endlocal
