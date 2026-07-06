@echo off
setlocal
cd /d %~dp0

REM Phase 2.1: NPC-only loop + metrics
REM Writes report: <workdir>\reports\phase2_1_npc_only_loop.json

set WORKDIR=game_work_npc_only
if not "%~1"=="" set WORKDIR=%~1

python -m tools.phase2_1_npc_only_loop --workdir "%WORKDIR%" --ticks 120 --seed 1
set RC=%ERRORLEVEL%
exit /b %RC%
