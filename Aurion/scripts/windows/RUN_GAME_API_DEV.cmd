@echo off
setlocal EnableExtensions
pushd "%~dp0"

set "AURION_REQUIRE_TG_INITDATA=0"
set "AURION_DEV_ALLOW_NO_AUTH=1"
set "AURION_DEV_MODE=1"

call RUN_GAME_API.cmd %*
set "EC=%errorlevel%"

popd
endlocal
exit /b %EC%
