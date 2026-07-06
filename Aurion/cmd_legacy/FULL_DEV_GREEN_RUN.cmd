@echo off
setlocal

REM Local convenience:
REM   1) run pytest (writes JUnit XML)
REM   2) import JUnit into status pytest evidence
REM   3) run dev scoreboard_verify

python -m tools.full_dev_green_run --work-root _aurion_work_root --seed 1 --run-pytest
exit /b %errorlevel%
