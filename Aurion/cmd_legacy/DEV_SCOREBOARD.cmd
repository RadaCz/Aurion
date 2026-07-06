@echo off
setlocal

REM Dev control: full evidence surface (informative). Exit code may be 1 if some
REM dev-required reports are intentionally ok:false (e.g. paid Studio order proof).

python -m tools.scoreboard_verify --work-root _aurion_work_root --seed 1
exit /b %errorlevel%
