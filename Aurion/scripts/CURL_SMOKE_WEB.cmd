@echo off
setlocal enabledelayedexpansion

REM Aurion - CURL smoke checks (Windows)
REM Goal: verify that public surfaces respond without opening a browser.
REM This script is safe: it only performs a single optional beta-start call.

set HOST=127.0.0.1
set WEB_PORT=7070
set GAME_PORT=8098
set STUDIO_PORT=8080

echo [CURL_SMOKE] Checking Web root (http://%HOST%:%WEB_PORT%/)...
curl -s -o NUL -w "HTTP %{http_code}\n" http://%HOST%:%WEB_PORT%/ | findstr /r "HTTP 2[0-9][0-9]" >NUL
if errorlevel 1 (
  echo [FAIL] Web root not reachable.
  exit /b 1
) else (
  echo [OK] Web root.
)

echo [CURL_SMOKE] Checking Game UI (http://%HOST%:%GAME_PORT%/)...
curl -s -o NUL -w "HTTP %{http_code}\n" http://%HOST%:%GAME_PORT%/ | findstr /r "HTTP 2[0-9][0-9]" >NUL
if errorlevel 1 (
  echo [FAIL] Game UI not reachable.
  exit /b 1
) else (
  echo [OK] Game UI.
)

echo [CURL_SMOKE] Checking Game API health (http://%HOST%:%GAME_PORT%/api/health)...
curl -s -o NUL -w "HTTP %{http_code}\n" http://%HOST%:%GAME_PORT%/api/health | findstr /r "HTTP 2[0-9][0-9]" >NUL
if errorlevel 1 (
  echo [FAIL] Game API health failed.
  exit /b 1
) else (
  echo [OK] Game API health.
)

echo [CURL_SMOKE] Checking Studio UI (http://%HOST%:%STUDIO_PORT%/)...
curl -s -o NUL -w "HTTP %{http_code}\n" http://%HOST%:%STUDIO_PORT%/ | findstr /r "HTTP 2[0-9][0-9]" >NUL
if errorlevel 1 (
  echo [FAIL] Studio UI not reachable.
  exit /b 1
) else (
  echo [OK] Studio UI.
)

echo [CURL_SMOKE] Checking Studio auth status (http://%HOST%:%STUDIO_PORT%/auth/status)...
curl -s -o NUL -w "HTTP %{http_code}\n" http://%HOST%:%STUDIO_PORT%/auth/status | findstr /r "HTTP 2[0-9][0-9]" >NUL
if errorlevel 1 (
  echo [FAIL] Studio auth status failed.
  exit /b 1
) else (
  echo [OK] Studio auth status.
)

echo.
echo [CURL_SMOKE] Optional: start beta session once (prints JSON). If you see 429, wait 2s and retry.
echo   curl -s -X POST http://%HOST%:%GAME_PORT%/api/game/beta/start

echo [CURL_SMOKE] DONE
exit /b 0
