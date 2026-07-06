@echo off
setlocal

if "%~1"=="" (
  echo Usage: %~nx0 ^<workdir^>
  exit /b 2
)

set "WD=%~1"

python -m tools.aurion_cli season_reset_v1 --workdir "%WD%" --reason manual
set RC=%ERRORLEVEL%
if not "%RC%"=="0" (
  echo [AURION] season_reset_v1 failed rc=%RC%
)
exit /b %RC%
