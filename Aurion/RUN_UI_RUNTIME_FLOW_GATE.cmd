@echo off
call "%~dp0cmd_legacy\RUN_UI_RUNTIME_FLOW_GATE.cmd" %*
exit /b %ERRORLEVEL%
