@echo off
setlocal
REM Fast smoke lane: pure, no HTTP server boots.
python -m pytest -m "smoke and t0" -q
exit /b %ERRORLEVEL%
