@echo off
setlocal enableextensions

REM RUN_PLAY.cmd
REM One-button local play (game-first). Uses existing AURION_PLAY.cmd.

set "ROOT=%~dp0"
call "%ROOT%AURION_PLAY.cmd"
exit /b %ERRORLEVEL%
