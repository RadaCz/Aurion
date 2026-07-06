@echo off
setlocal

REM CI Quick Gate (local) — deterministic default lane.
REM
REM Runs:
REM - freeze manifest verify
REM - python compileall
REM - service guard
REM - focused pytest lane (incl. UI JS node/syntax check)
REM - BOT_LANE drift check
REM
REM Exit code 0 = PASS, non-zero = FAIL.

python scripts\ci_quick.py
exit /b %ERRORLEVEL%
