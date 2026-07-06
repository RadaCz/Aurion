@echo off
setlocal
REM E2E smoke lane: HTTP/API/UI surface sanity.
python -m pytest -m "smoke and t1" -q
exit /b %ERRORLEVEL%
