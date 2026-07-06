@echo off
setlocal enableextensions

REM RUN_FORMAT.cmd
REM Optional local formatting hook. Non-blocking if tool missing.

set "ROOT=%~dp0"
cd /d "%ROOT%"

where ruff >nul 2>&1
if %ERRORLEVEL%==0 (
  echo [RUN_FORMAT] ruff format .
  ruff format .
  if not "%ERRORLEVEL%"=="0" exit /b %ERRORLEVEL%
)

where black >nul 2>&1
if %ERRORLEVEL%==0 (
  echo [RUN_FORMAT] black .
  black .
  if not "%ERRORLEVEL%"=="0" exit /b %ERRORLEVEL%
)

echo [RUN_FORMAT] done
exit /b 0
