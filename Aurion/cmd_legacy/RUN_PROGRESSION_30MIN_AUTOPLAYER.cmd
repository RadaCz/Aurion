@echo off
setlocal
python -m tools.progression_30min_autoplayer_v1 --report-dir reports\progression_30min_autoplay
exit /b %ERRORLEVEL%
