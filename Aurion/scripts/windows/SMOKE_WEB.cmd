@echo off
setlocal

REM Smoke test for Web stack (release).
REM Starts API + ticker, calls endpoints, then stops them.

set "BASE_URL=http://127.0.0.1:8098"

if not exist ".venv\Scripts\python.exe" (
  echo [SMOKE] ERROR: .venv missing. Run SETUP_AND_RUN_WEB.cmd once, then re-run SMOKE_WEB.cmd
  exit /b 2
)

REM Ensure AURION_DATA_DIR default
if "%AURION_DATA_DIR%"=="" (
  set "AURION_DATA_DIR=%USERPROFILE%\.aurion\aurion_data_dev"
)

REM Start API + ticker in background (no extra windows)
start "" /b cmd /c ..\game\run_game_api.cmd > "%TEMP%\aurion_api_smoke.log" 2>&1
start "" /b cmd /c ..\game\run_game_ticker.cmd > "%TEMP%\aurion_ticker_smoke.log" 2>&1

REM Wait for stack
timeout /t 3 /nobreak >nul

set "FAIL=0"

echo [SMOKE] Calling endpoints...

powershell -NoProfile -Command "try { iwr -UseBasicParsing '%BASE_URL%/api/status' | Out-Null } catch { exit 1 }" || set "FAIL=1"
powershell -NoProfile -Command "try { iwr -UseBasicParsing '%BASE_URL%/api/game/health' | Out-Null } catch { exit 1 }" || set "FAIL=1"
powershell -NoProfile -Command "try { iwr -UseBasicParsing '%BASE_URL%/api/game/me?player_id=tg_123' | Out-Null } catch { exit 1 }" || set "FAIL=1"
powershell -NoProfile -Command "try { iwr -UseBasicParsing '%BASE_URL%/api/game/catalog' | Out-Null } catch { exit 1 }" || set "FAIL=1"
powershell -NoProfile -Command "try { iwr -UseBasicParsing '%BASE_URL%/api/game/world_map?player_id=tg_123&radius=5' | Out-Null } catch { exit 1 }" || set "FAIL=1"

REM Stop processes listening on 8098
for /f "tokens=5" %%P in ('netstat -aon ^| findstr ":8098" ^| findstr LISTENING') do (
  taskkill /F /PID %%P >nul 2>nul
)

if "%FAIL%"=="0" (
  echo [SMOKE] OK
  exit /b 0
) else (
  echo [SMOKE] FAIL
  exit /b 1
)
