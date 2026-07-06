@echo off
setlocal
python -m tools.first_day_guide_gate_v1 --report-dir reports\first_day_guide
exit /b %ERRORLEVEL%
