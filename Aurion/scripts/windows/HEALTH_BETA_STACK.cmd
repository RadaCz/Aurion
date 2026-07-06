@echo off
pushd "%~dp0"
call ..\game\health_beta_stack.cmd %*
set "EC=%errorlevel%"
popd
exit /b %EC%
