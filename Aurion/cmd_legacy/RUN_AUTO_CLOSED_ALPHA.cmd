@echo off
setlocal
cd /d "%~dp0"
python -m tools.auto_closed_alpha_candidate_v1
endlocal
