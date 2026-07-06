@echo off
pushd "%~dp0"
call ..\game\reset_beta_work.cmd %*
set "EC=%errorlevel%"
popd
exit /b %EC%
