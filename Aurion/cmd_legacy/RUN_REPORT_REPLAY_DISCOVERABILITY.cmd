@echo off
setlocal
cd /d "%~dp0"
python -m tools.report_replay_discoverability_v1 --report-dir reports\report_replay_discoverability
exit /b %ERRORLEVEL%
