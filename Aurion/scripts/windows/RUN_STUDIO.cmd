@echo off
setlocal EnableExtensions
pushd "%~dp0"

call ..\common\load_env.cmd

REM Canonical Studio runner is PowerShell (stable args + prints URL)
powershell -ExecutionPolicy Bypass -File "%~dp0RUN_STUDIO.ps1" -Workdir ".\studio_work" -Port 8099 -BindHost "127.0.0.1" -Auth off

set "EC=%errorlevel%"
popd
endlocal
exit /b %EC%
