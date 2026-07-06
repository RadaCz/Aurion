@echo off
setlocal
REM Headless runtime UI flow gate. Boots temporary local single-domain stack,
REM opens /game/ in Chrome/Edge, clicks Village/Map/Quests/Reports/More,
REM and writes JSON/MD/HTML plus scene screenshots into reports\ui_runtime_flow.
python -m tools.ui_runtime_flow_gate_v1 --local-dryrun --report-dir reports\ui_runtime_flow
endlocal
