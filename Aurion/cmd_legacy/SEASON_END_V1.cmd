@echo off
setlocal
set "WD=%~1"
if "%WD%"=="" set "WD=%TEMP%\aurion_season_end_work"
python -m tools.aurion_cli season_end_v1 --workdir "%WD%" --reason manual
if errorlevel 1 (
  echo [AURION] SEASON_END_V1 FAILED (rc=%errorlevel%)
  pause
  exit /b %errorlevel%
)
echo [AURION] SEASON_END_V1 OK workdir=%WD%
pause
