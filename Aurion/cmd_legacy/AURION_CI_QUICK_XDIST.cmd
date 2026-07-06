@echo off
setlocal

REM CI Quick Gate (local) — pytest lane via xdist when available.
REM Uses 2 workers by default; adjust if needed.

python scripts\ci_quick.py --xdist --xdist-workers 2
exit /b %ERRORLEVEL%
