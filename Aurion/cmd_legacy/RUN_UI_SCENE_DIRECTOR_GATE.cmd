@echo off
setlocal
python -m tools.ui_scene_director_gate_v1 --report-dir reports\ui_scene_director
exit /b %ERRORLEVEL%
