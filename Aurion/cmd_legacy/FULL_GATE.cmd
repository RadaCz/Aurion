@echo off
REM Aurion — Full gate (all tests, parallel, ~12 min)
REM Prefer: AURION.cmd verify full
REM See: docs/COMMANDS_HUMAN.md

setlocal
cd /d "%~dp0"

pytest -n auto --dist loadgroup -q %*

exit /b %ERRORLEVEL%
