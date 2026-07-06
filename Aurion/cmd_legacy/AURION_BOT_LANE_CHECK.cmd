@echo off
setlocal

REM Deterministic BOT_LANE drift check.
REM Reads: bot_lane_baseline_v1.json

python -m tools.bot_lane_run --mode check

endlocal
