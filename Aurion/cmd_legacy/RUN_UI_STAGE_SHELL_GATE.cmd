@echo off
setlocal
python -m tools.ui_stage_shell_gate_v1 --report-dir reports\ui_stage_shell
exit /b %ERRORLEVEL%
