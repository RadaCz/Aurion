@echo off
call "%~dp0cmd_legacy\RUN_OPEN_BETA_CANDIDATE_GATE.cmd" %*
exit /b %ERRORLEVEL%
