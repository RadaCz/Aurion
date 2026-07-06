@echo off
call "%~dp0cmd_legacy\RUN_TELEGRAM_ALPHA_GATE.cmd" %*
exit /b %ERRORLEVEL%
