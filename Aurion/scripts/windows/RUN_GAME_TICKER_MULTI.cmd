@echo off
pushd "%~dp0"
echo [AURION] NOTE: This is a thin wrapper. Canonical entrypoint is RUN.cmd.
call ..\..\RUN.cmd game_ticker_multi %*
set "EC=%errorlevel%"
popd
exit /b %EC%
