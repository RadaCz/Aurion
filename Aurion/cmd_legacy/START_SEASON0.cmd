@echo off
setlocal enableextensions

set ROOT=%~dp0
cd /d %ROOT%

if "%AURION_WORKDIR%"=="" set AURION_WORKDIR=%ROOT%workdir_season0

echo [Season0] starting world at %AURION_WORKDIR%
python -m tools.season0 --action start --workdir %AURION_WORKDIR% --seed 1 --season-length-ticks 3000
if errorlevel 1 exit /b %ERRORLEVEL%

echo [Season0] OK
endlocal
