@echo off
setlocal enableextensions

REM Canonical Windows entrypoint (short name).
REM
REM This is the one file humans should double-click.
REM Implementation lives in AURION_START.cmd.

set "ROOT=%~dp0"
call "%ROOT%AURION_START.cmd" %*
exit /b %ERRORLEVEL%
