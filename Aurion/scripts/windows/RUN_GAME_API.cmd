@echo off
pushd "%~dp0"
echo [AURION] NOTE: This is a thin wrapper. Canonical entrypoint is RUN.cmd.
call ..\..\RUN.cmd game_api %*
set "EC=%errorlevel%"
popd
exit /b %EC%
