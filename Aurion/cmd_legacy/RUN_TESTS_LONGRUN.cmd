@echo off
setlocal

REM Longrun / soak lane. Not part of the default suite.

set PY=%~dp0\.venv\Scripts\python.exe
if not exist "%PY%" set PY=python

cd /d "%~dp0"

%PY% scripts\run_tests_with_verdict.py -q tests_longrun --run-longrun
exit /b %ERRORLEVEL%
