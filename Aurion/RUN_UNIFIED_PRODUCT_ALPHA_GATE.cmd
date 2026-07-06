@echo off
call "%~dp0cmd_legacy\RUN_UNIFIED_PRODUCT_ALPHA_GATE.cmd" %*
exit /b %ERRORLEVEL%
