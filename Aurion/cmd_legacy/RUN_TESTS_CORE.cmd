@echo off
setlocal

REM Core-only pytest run (axioms, determinism, infra guards).
REM Usage:
REM   RUN_TESTS_CORE.cmd
REM   RUN_TESTS_CORE.cmd -q

python tools\pytest_canonical.py --mode core -- %*
exit /b %ERRORLEVEL%
