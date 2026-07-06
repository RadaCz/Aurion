@echo off
pushd "%~dp0"
echo [AURION] NOTE: This is a thin wrapper. Canonical entrypoint is RUN.cmd.
call ..\..\RUN.cmd organism %*
set "EC=%errorlevel%"
popd
exit /b %EC%
