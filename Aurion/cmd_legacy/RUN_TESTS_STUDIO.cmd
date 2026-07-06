@echo off
setlocal

REM Studio-only pytest run.
REM Usage:
REM   RUN_TESTS_STUDIO.cmd
REM   RUN_TESTS_STUDIO.cmd -q

python tools\pytest_canonical.py --mode studio -- %*
exit /b %ERRORLEVEL%
