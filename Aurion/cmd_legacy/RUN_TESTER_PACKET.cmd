@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
  set TESTER_ID=friend_001
) else (
  set TESTER_ID=%~1
)
if "%~2"=="" (
  set TICK=0
) else (
  set TICK=%~2
)
python -m tools.tester_packet_export_v1 --tester-id "%TESTER_ID%" --tick "%TICK%" --out-dir out
endlocal
