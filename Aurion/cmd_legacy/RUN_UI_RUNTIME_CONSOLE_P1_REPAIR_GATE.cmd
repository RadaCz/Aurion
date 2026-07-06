@echo off
setlocal
python -m tools.ui_runtime_console_p1_repair_gate_v1 --report-dir reports\ui_runtime_console_p1_repair
exit /b %ERRORLEVEL%
