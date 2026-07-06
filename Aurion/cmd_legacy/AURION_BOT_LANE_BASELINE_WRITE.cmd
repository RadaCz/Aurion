@echo off
setlocal

REM Deterministic BOT_LANE baseline writer.
REM Writes: bot_lane_baseline_v1.json

python -m tools.bot_lane_run --mode baseline

endlocal
