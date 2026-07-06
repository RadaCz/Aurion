@echo off
pushd "%~dp0"
echo [AURION] NOTE: This is a thin wrapper. Canonical entrypoint is RUN.cmd.
call ..\..\RUN.cmd smoke_all %*
set "EC=%errorlevel%"
popd
exit /b %EC%
