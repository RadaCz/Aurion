@echo off
setlocal enableextensions

REM Aurion unified entrypoint (Windows).
REM Goal: ONE command for humans.
REM - Keep windows open when started via double-click.
REM - Spawn long-running services in visible windows.

set "SELF=%~f0"
set "ROOT=%~dp0"
cd /d "%ROOT%"
set "ACTION=%~1"

if /I "%ACTION%"=="help" goto :HELP
if /I "%ACTION%"=="play" goto :PLAY
if /I "%ACTION%"=="stop" goto :STOP
if /I "%ACTION%"=="dev" goto :DEV
if /I "%ACTION%"=="verify" goto :VERIFY
if /I "%ACTION%"=="rc" goto :VERIFY_RC
if /I "%ACTION%"=="start" goto :PORTAL
if /I "%ACTION%"=="portal" goto :PORTAL
if /I "%ACTION%"=="organism" goto :ORGANISM
if /I "%ACTION%"=="gate" goto :GATE
if /I "%ACTION%"=="tests" goto :TESTS
if /I "%ACTION%"=="status" goto :STATUS
if /I "%ACTION%"=="logs" goto :LOGS

echo Unknown action: %ACTION%
echo.
goto :HELP

:MENU
cls
echo ========================================
echo         A U R I O N   S T A R T
echo ========================================
echo.
echo Co delat kazdy den / Daily:
echo.
echo   1^) PLAY — spust hru ^(99%% casu^) / start the game
echo   2^) STOP — uvolni porty pri 502 / free stuck ports
echo   3^) VERIFY — rychla kontrola ~4 min / quick dev tests
echo   4^) STATUS — co bezi / what is running
echo   5^) TESTY — pokrocile / advanced test lanes
echo   6^) LOGS — slozka logu / open logs folder
echo   0^) KONEC / exit
echo.
echo Pokrocile / Advanced:
echo   7^) PORTAL ^(WEB + STUDIO + GAME^)
echo   8^) ORGANISMUS / supervisor
echo   9^) PLAY ^(stejne jako 1^) / same as option 1
echo.
set "CHOICE="
set /p CHOICE=Zadej cislo a ENTER: 
if "%CHOICE%"=="1" (
  call "%ROOT%AURION_START.cmd" play
  goto :MENU
)
if "%CHOICE%"=="2" (
  call "%ROOT%AURION_START.cmd" stop
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU
)
if "%CHOICE%"=="3" (
  call "%ROOT%AURION_START.cmd" verify
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU
)
if "%CHOICE%"=="4" (
  call "%ROOT%AURION_START.cmd" status
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU
)
if "%CHOICE%"=="5" goto :MENU_TESTS
if "%CHOICE%"=="6" (
  call "%ROOT%AURION_START.cmd" logs
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU
)
if "%CHOICE%"=="0" exit /b 0
if "%CHOICE%"=="7" (
  echo.
  echo [AAA] Starting portal (Web + Studio + Game) in background...
  call "%ROOT%START_AAA_PORTAL.cmd" --no-pause
  echo.
  echo [AAA] If something is stuck, use option 2 (STOP) and try again.
  echo.
  goto :MENU
)
if "%CHOICE%"=="8" goto :MENU_ORGANISM
if "%CHOICE%"=="9" (
  call "%ROOT%AURION_START.cmd" play
  goto :MENU
)
echo.
echo Neplatna volba: %CHOICE%
call :MAYBE_PAUSE_ALWAYS
goto :MENU

:MENU_ORGANISM
cls
echo ========================================
echo     O R G A N I S M U S  ^(pokrocile^)
echo ========================================
echo.
echo   1^) CLEAN ^(kill ports, fresh start^)
echo   2^) NO CLEAN ^(keep running processes^)
echo   0^) ZPET / back
echo.
set "ORGCHOICE="
set /p ORGCHOICE=Zadej cislo a ENTER: 
if "%ORGCHOICE%"=="1" (
  call "%ROOT%AURION_START.cmd" organism clean
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU_ORGANISM
)
if "%ORGCHOICE%"=="2" (
  call "%ROOT%AURION_START.cmd" organism noclean
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU_ORGANISM
)
if "%ORGCHOICE%"=="0" goto :MENU
echo.
echo Neplatna volba: %ORGCHOICE%
call :MAYBE_PAUSE_ALWAYS
goto :MENU_ORGANISM

:MENU_TESTS
cls
echo ========================================
echo              T E S T Y
echo ========================================
echo.
echo Vyber lane:
echo   1^) DEV ^(~4 min, doporuceno^) / run_dev_tests_v1
echo   2^) RC ^(~5 min pred merge^) / release candidate
echo   3^) T0 ^(legacy^)
echo   4^) T1 ^(legacy^)
echo   5^) FULL ^(bez longrun^)
echo   6^) SOAK ^(longrun^)
echo   7^) ALL  ^(vse^)
echo   0^) ZPET / back
echo.
set "LANECHOICE="
set /p LANECHOICE=Zadej cislo a ENTER: 
if "%LANECHOICE%"=="1" (
  call "%ROOT%AURION_START.cmd" dev
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU_TESTS
)
if "%LANECHOICE%"=="2" (
  call "%ROOT%AURION_START.cmd" rc
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU_TESTS
)
if "%LANECHOICE%"=="3" (
  call "%ROOT%AURION_START.cmd" tests t0
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU_TESTS
)
if "%LANECHOICE%"=="4" (
  call "%ROOT%AURION_START.cmd" tests t1
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU_TESTS
)
if "%LANECHOICE%"=="5" (
  call "%ROOT%AURION_START.cmd" tests full
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU_TESTS
)
if "%LANECHOICE%"=="6" (
  call "%ROOT%AURION_START.cmd" tests soak
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU_TESTS
)
if "%LANECHOICE%"=="7" (
  call "%ROOT%AURION_START.cmd" tests all
  call :MAYBE_PAUSE_ALWAYS
  goto :MENU_TESTS
)
if "%LANECHOICE%"=="0" goto :MENU
echo.
echo Neplatna volba: %LANECHOICE%
call :MAYBE_PAUSE_ALWAYS
goto :MENU_TESTS

:PLAY
call "%ROOT%AURION_PLAY.cmd"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  call :MAYBE_PAUSE
)
exit /b %RC%

:PORTAL
call "%ROOT%START_AAA_PORTAL.cmd"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  call :MAYBE_PAUSE
)
exit /b %RC%

:DEV
if not defined AURION_PYTHON set "AURION_PYTHON=python"
%AURION_PYTHON% -m tools.run_dev_tests_v1 %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" call :MAYBE_PAUSE
exit /b %RC%

:ORGANISM
REM Usage: AURION_START.cmd organism clean|noclean
set "MODE=%~2"
if "%MODE%"=="" set "MODE=clean"
if /I "%MODE%"=="no_clean" set "MODE=noclean"

if /I "%MODE%"=="clean" (
  call :SPAWN_CMD "Aurion Supervisor (clean)" "%ROOT%cmd_legacy\START_AURION_SERVER.cmd"
  exit /b %ERRORLEVEL%
)
if /I "%MODE%"=="noclean" (
  call :SPAWN_CMD "Aurion Supervisor (noclean)" "%ROOT%cmd_legacy\START_AURION_SERVER_NO_CLEAN.cmd"
  exit /b %ERRORLEVEL%
)

echo Unknown organism mode: %MODE%
echo Expected: clean or noclean
call :MAYBE_PAUSE
exit /b 2

:VERIFY
REM Usage: AURION_START.cmd verify [legacy|rc|release|full]
REM   (default) python -m tools.run_dev_tests_v1  (~4 min)
REM   legacy    T0 + T1 fast lane (old default)
REM   rc        local pre-release gate (~5 min, browser optional)
REM   release   strict RC gate (browser required, --base URL required)
REM   full      full pytest via pytest_canonical (batched)
set "VTIER=%~2"
if /I "%VTIER%"=="legacy" goto :VERIFY_LEGACY
if /I "%VTIER%"=="rc" goto :VERIFY_RC
if /I "%VTIER%"=="release" goto :VERIFY_RELEASE
if /I "%VTIER%"=="full" goto :VERIFY_FULL
if not defined AURION_PYTHON set "AURION_PYTHON=python"
%AURION_PYTHON% -m tools.run_dev_tests_v1 %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" call :MAYBE_PAUSE
exit /b %RC%

:VERIFY_LEGACY
call :CALL_LEGACY "RUN_TESTS_T0.cmd"
if not "%ERRORLEVEL%"=="0" exit /b %ERRORLEVEL%

if exist "%ROOT%cmd_legacy\RUN_TESTS_T1_NOIO.cmd" (
  call "%ROOT%cmd_legacy\RUN_TESTS_T1_NOIO.cmd"
  exit /b %ERRORLEVEL%
)
if exist "%ROOT%cmd_legacy\RUN_TESTS_T1.cmd" (
  call "%ROOT%cmd_legacy\RUN_TESTS_T1.cmd"
  exit /b %ERRORLEVEL%
)

echo Missing RUN_TESTS_T1_NOIO.cmd and RUN_TESTS_T1.cmd in cmd_legacy
call :MAYBE_PAUSE
exit /b 5

:VERIFY_RC
if not defined AURION_PYTHON set "AURION_PYTHON=python"
REM Do not pass %%* — "verify rc" would forward stray CLI args to the gate tool.
%AURION_PYTHON% -m tools.release_candidate_gate_v1
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" call :MAYBE_PAUSE
exit /b %RC%

:VERIFY_RELEASE
if not defined AURION_PYTHON set "AURION_PYTHON=python"
if not defined AURION_PUBLIC_BASE (
  echo ERROR: set AURION_PUBLIC_BASE to your public URL before verify release
  call :MAYBE_PAUSE
  exit /b 2
)
%AURION_PYTHON% -m tools.release_candidate_gate_v1 --release-candidate --base %AURION_PUBLIC_BASE%
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" call :MAYBE_PAUSE
exit /b %RC%

:VERIFY_FULL
if not defined AURION_PYTHON set "AURION_PYTHON=python"
%AURION_PYTHON% -m tools.pytest_canonical -- -q
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" call :MAYBE_PAUSE
exit /b %RC%

:GATE
REM Usage: AURION_START.cmd gate <tool_module> [args...]
REM Example: AURION gate play_html_golden_loop_gate_v1
set "GTOOL=%~2"
if "%GTOOL%"=="" (
  echo Usage: AURION_START.cmd gate ^<tools.module_name^> [args...]
  echo Example: AURION_START.cmd gate confused_player_bot_v1
  call :MAYBE_PAUSE
  exit /b 2
)
shift
shift
if not defined AURION_PYTHON set "AURION_PYTHON=python"
%AURION_PYTHON% -m tools.%GTOOL% %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" call :MAYBE_PAUSE
exit /b %RC%

:TESTS
REM Usage: AURION_START.cmd tests dev|t0|t1|full|soak|all
set "LANE=%~2"
if /I "%LANE%"=="dev" goto :DEV
if /I "%LANE%"=="t0" (
  call :CALL_LEGACY "RUN_TESTS_T0.cmd"
  exit /b %ERRORLEVEL%
)
if /I "%LANE%"=="t1" (
  if exist "%ROOT%cmd_legacy\RUN_TESTS_T1_NOIO.cmd" (call "%ROOT%cmd_legacy\RUN_TESTS_T1_NOIO.cmd") else (call "%ROOT%cmd_legacy\RUN_TESTS_T1.cmd")
  exit /b %ERRORLEVEL%
)
if /I "%LANE%"=="full" (
  if exist "%ROOT%cmd_legacy\RUN_TESTS_FULL.cmd" (call "%ROOT%cmd_legacy\RUN_TESTS_FULL.cmd") else (python -m pytest -q)
  exit /b %ERRORLEVEL%
)
if /I "%LANE%"=="soak" (
  if exist "%ROOT%cmd_legacy\RUN_TESTS_SOAK.cmd" (call "%ROOT%cmd_legacy\RUN_TESTS_SOAK.cmd") else (python -m pytest -q --run-longrun -m longrun)
  exit /b %ERRORLEVEL%
)
if /I "%LANE%"=="all" (
  if exist "%ROOT%cmd_legacy\RUN_TESTS_ALL.cmd" (call "%ROOT%cmd_legacy\RUN_TESTS_ALL.cmd") else (python -m pytest -q --run-longrun)
  exit /b %ERRORLEVEL%
)

echo Unknown tests lane: %LANE%
echo Expected: dev, t0, t1, full, soak, all
call :MAYBE_PAUSE
exit /b 6

:STATUS
if exist "%ROOT%cmd_legacy\GET_STATUS.cmd" call "%ROOT%cmd_legacy\GET_STATUS.cmd"
if exist "%ROOT%cmd_legacy\GET_REPORT.cmd" call "%ROOT%cmd_legacy\GET_REPORT.cmd"
call :MAYBE_PAUSE
exit /b 0

:CALL_LEGACY
set "LEG=%~1"
if exist "%ROOT%cmd_legacy\%LEG%" (
  call "%ROOT%cmd_legacy\%LEG%"
  exit /b %ERRORLEVEL%
)
if exist "%ROOT%%LEG%" (
  call "%ROOT%%LEG%"
  exit /b %ERRORLEVEL%
)

echo Missing legacy script: %LEG%
call :MAYBE_PAUSE
exit /b 4

:SPAWN_CMD
REM Spawn a visible cmd window and keep it open.
REM Args: title, cmd_path
set "TITLE=%~1"
set "TARGET=%~2"
if not exist "%TARGET%" (
  echo Missing: %TARGET%
  call :MAYBE_PAUSE
  exit /b 7
)
start "%TITLE%" cmd /k "\"%TARGET%\""
echo [%TITLE%] started.
call :MAYBE_PAUSE
exit /b 0

:MAYBE_PAUSE
REM Pause only when launched via double-click (cmd /c) and AURION_NO_PAUSE is not set.
if defined AURION_NO_PAUSE exit /b 0
echo %CMDCMDLINE% | findstr /I /C:"/c" >nul 2>nul
if "%ERRORLEVEL%"=="0" (
  echo.
  pause
)
exit /b 0

:MAYBE_PAUSE_ALWAYS
REM Always pause (menu UX) unless disabled.
if defined AURION_NO_PAUSE exit /b 0
echo.
pause
exit /b 0

:STOP
if exist "%ROOT%STOP_AAA_PORTAL.cmd" (
  call "%ROOT%STOP_AAA_PORTAL.cmd"
  exit /b %ERRORLEVEL%
)
echo Missing STOP_AAA_PORTAL.cmd
call :MAYBE_PAUSE
exit /b 8

:LOGS
set "LOGS_DIR=%ROOT%_aurion_work_root\.aurion\logs"
if exist "%LOGS_DIR%" (
  start "Aurion Logs" explorer "%LOGS_DIR%"
  exit /b 0
)
echo Logs folder not found: %LOGS_DIR%
call :MAYBE_PAUSE
exit /b 9

:HELP
echo.
echo AURION / AURION_START — jeden vstupni bod / one entrypoint
echo.
echo Kazdy den / Daily:
echo   AURION play              — hra / start game (99%% casu)
echo   AURION stop              — uvolni porty 502 / free stuck ports
echo   AURION verify            — rychla kontrola ~4 min / dev tests
echo   AURION rc                — pred merge ~5 min / release candidate
echo.
echo Pokrocile / Advanced:
echo   AURION dev               — stejne jako verify / same as verify
echo   AURION verify legacy     — stary T0+T1 gate
echo   AURION verify rc       — local pre-release gate (~5 min)
echo   AURION verify release  — strict RC (browser + AURION_PUBLIC_BASE URL)
echo   AURION verify full     — canonical pytest (batched, Windows-safe)
echo   AURION start^|portal      — WEB+STUDIO+GAME stack
echo   AURION organism clean^|noclean
echo   AURION tests dev^|t0^|t1^|full^|soak^|all
echo   AURION gate ^<tool^>      — python -m tools.^<tool^>
echo   AURION status
echo   AURION logs
echo.
echo Tip: set AURION_NO_PAUSE=1 — bez pause po double-clicku / no pause after double-click
call :MAYBE_PAUSE
exit /b 0
