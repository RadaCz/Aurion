@echo off
REM Open Beta reset (wipe workdir). Keeps repo version files; preserves world_seed when possible.
pushd "%~dp0"
call ..\game\reset_beta_work.cmd %*
set "EC=%errorlevel%"
popd
exit /b %EC%
