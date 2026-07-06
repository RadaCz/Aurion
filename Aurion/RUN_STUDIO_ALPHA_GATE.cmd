@echo off
call "%~dp0cmd_legacy\RUN_STUDIO_ALPHA_GATE.cmd" %*
exit /b %ERRORLEVEL%
