@echo off
setlocal EnableExtensions

if "%GAME_API_PORT%"=="" set "GAME_API_PORT=8098"
if "%MINIAPP_PORT%"=="" set "MINIAPP_PORT=8088"
if "%GAME_WORKDIR%"=="" set "GAME_WORKDIR=beta_work"

echo Beta Stack Health
echo   Workdir: %GAME_WORKDIR%
echo   Game API:  http://127.0.0.1:%GAME_API_PORT%/api/health
echo   Mini App:  http://127.0.0.1:%MINIAPP_PORT%/

if not "%AURION_REQUIRE_TG_INITDATA%"=="1" (
  echo FAIL: AURION_REQUIRE_TG_INITDATA is not 1 (current: "%AURION_REQUIRE_TG_INITDATA%")
  exit /b 1
)

curl -sS http://127.0.0.1:%GAME_API_PORT%/api/health >nul
if not "%ERRORLEVEL%"=="0" (
  echo FAIL: game_api /api/health not reachable.
  exit /b 1
)

echo OK
exit /b 0
