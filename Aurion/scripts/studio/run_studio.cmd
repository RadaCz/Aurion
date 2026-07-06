@echo off
pushd "%~dp0\..\.."
setlocal
set WORKDIR=%~1
set PORT=%~2
set AUTH=%~3
if "%WORKDIR%"=="" set WORKDIR=studio_work
if "%PORT%"=="" set PORT=8099
if "%AUTH%"=="" set AUTH=off
if not exist "%WORKDIR%" mkdir "%WORKDIR%"

rem Auth switch (one knob):
rem   RUN_STUDIO.cmd <workdir> <port> on|off
if /I "%AUTH%"=="on" (
  set AURION_AUTH=1
  if not exist "%WORKDIR%\_auth" mkdir "%WORKDIR%\_auth"
  if not exist "%WORKDIR%\_auth\users.json" (
    > "%WORKDIR%\_auth\users.json" echo {"users":{}}
  )
) else (
  set AURION_AUTH=0
)
echo Aurion Studio: starting HTTP API
echo   Workdir: %WORKDIR%
rem IMPORTANT: avoid parentheses in echoed text inside batch IF blocks (causes ') was unexpected at this time.')
if /I "%AUTH%"=="on" (echo   Auth:   ENABLED) else (echo   Auth:   OFF [anonymous mode])
echo   URL:     http://127.0.0.1:%PORT%/ui/index.html
python -m studio.http_api_cli "%WORKDIR%" --host 127.0.0.1 --port %PORT%
set "EC=%errorlevel%"
endlocal & set "EC=%EC%"
popd
exit /b %EC%
