@echo off
setlocal
cd /d "%~dp0"
python -m tools.synthetic_player_lab_v1 --report-dir reports/synthetic_player_lab %*
endlocal
