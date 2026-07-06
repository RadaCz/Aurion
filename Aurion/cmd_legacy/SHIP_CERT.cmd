@echo off
setlocal

REM Ship certificate: release gate. Exit code 0 only when ship-required
REM objectives are true AND required ship reports are valid.

python -m tools.scoreboard_verify --work-root _aurion_work_root --seed 1 --mode ship
exit /b %errorlevel%
