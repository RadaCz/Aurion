@echo off
setlocal
python -m tools.ui_scene_polish_gate_v1 --report-dir reports\ui_scene_polish
exit /b %ERRORLEVEL%
