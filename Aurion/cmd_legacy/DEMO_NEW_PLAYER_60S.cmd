@echo off
setlocal

REM Demo: New Player in 60 seconds
REM Creates/uses .\workdir_demo and runs a deterministic onboarding script.

set WD=%CD%\workdir_demo
if not exist "%WD%" mkdir "%WD%"

python tools\demo_new_player_60s.py --workdir "%WD%" --seed 1 --player_id demo --nickname Demo --village_name DemoVillage --x 0 --y 0
if errorlevel 1 exit /b %errorlevel%

echo.
echo DONE: %WD%
endlocal
