@echo off
setlocal
python -m tools.ui_runtime_flow_v34_repair_gate_v1 --report-dir reports\ui_runtime_flow_v34_repair
exit /b %ERRORLEVEL%
