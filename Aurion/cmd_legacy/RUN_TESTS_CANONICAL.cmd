@echo off
setlocal

REM Deterministic canonical pytest ordering:
REM   1) core
REM   2) studio
REM   3) shared/infra
REM   4) game
REM
REM Usage:
REM   RUN_TESTS_CANONICAL.cmd
REM   RUN_TESTS_CANONICAL.cmd -q
REM   RUN_TESTS_CANONICAL.cmd -q -m "not longrun"

python tools\pytest_canonical.py -- %*
if errorlevel 1 exit /b 1
exit /b 0
