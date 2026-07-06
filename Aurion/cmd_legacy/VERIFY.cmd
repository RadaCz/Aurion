@echo off
setlocal EnableExtensions
set "PYTHONHASHSEED=0"

if "%~1"=="" (
  python verify.py pr
  if errorlevel 1 exit /b %ERRORLEVEL%
  python -m tools.api_smoke_test --workdir "%TEMP%\aurion_api_smoke_work" --reset
  exit /b %ERRORLEVEL%
)

if /I "%~1"=="pr" (
  python verify.py pr
  if errorlevel 1 exit /b %ERRORLEVEL%
  python -m tools.api_smoke_test --workdir "%TEMP%\aurion_api_smoke_work" --reset
  exit /b %ERRORLEVEL%
)

python verify.py %*
exit /b %ERRORLEVEL%
