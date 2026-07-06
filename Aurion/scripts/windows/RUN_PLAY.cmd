@echo off
setlocal EnableExtensions
pushd "%~dp0"

call ..\common\load_env.cmd

REM ============================================================
REM Aurion PLAY (single command)
REM ============================================================
REM Runs a single-process local stack:
REM   - Game API + Mini App UI on http://127.0.0.1:8098/
REM   - Auto ticker (default 2s)
REM
REM Optional env:
REM   AURION_DATA_DIR=<outside repo>

python play.py %*
set "EC=%errorlevel%"

popd
endlocal
exit /b %EC%
