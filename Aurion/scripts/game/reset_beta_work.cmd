@echo off
setlocal EnableExtensions

set "WORKDIR="
set "KEEP_LOGS=0"
set "SEED_DEMO=0"

:parse
if "%~1"=="" goto done_parse
if /I "%~1"=="--keep-logs" (
  set "KEEP_LOGS=1"
) else if /I "%~1"=="--seed-demo" (
  set "SEED_DEMO=1"
) else (
  if "%WORKDIR%"=="" set "WORKDIR=%~1"
)
shift
goto parse

:done_parse
if "%WORKDIR%"=="" (
  if not "%GAME_WORKDIR%"=="" (
    set "WORKDIR=%GAME_WORKDIR%"
  ) else if not "%AURION_DATA_DIR%"=="" (
    set "WORKDIR=%AURION_DATA_DIR%\game_work"
  ) else if not "%LOCALAPPDATA%"=="" (
    set "WORKDIR=%LOCALAPPDATA%\Aurion\beta_data\game_work"
  ) else (
    set "WORKDIR=%TEMP%\aurion_beta_data\game_work"
  )
)

REM Guardrail: workdir must be outside repo root. If repo-local, relocate to user-local beta_data.
for %%I in ("%~dp0..\..") do set "REPO_ABS=%%~fI"
for %%I in ("%WORKDIR%") do set "WORKDIR_ABS=%%~fI"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$repo=[IO.Path]::GetFullPath('%REPO_ABS%'); $wd=[IO.Path]::GetFullPath('%WORKDIR_ABS%'); if($wd.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase)){exit 10}else{exit 0}" >nul
if "%errorlevel%"=="10" (
  if not "%LOCALAPPDATA%"=="" (
    set "WORKDIR=%LOCALAPPDATA%\Aurion\beta_data\game_work"
  ) else (
    set "WORKDIR=%TEMP%\aurion_beta_data\game_work"
  )
  echo [AURION] WARNING: repo-local WORKDIR detected; relocating to:
  echo [AURION]   %WORKDIR%
)

echo Resetting beta workdir...
echo   Workdir: %WORKDIR%
echo   Keep logs: %KEEP_LOGS%
echo   Seed demo: %SEED_DEMO%

if exist "%WORKDIR%\runs" (
  rd /s /q "%WORKDIR%\runs"
)

if "%KEEP_LOGS%"=="0" (
  if exist "%WORKDIR%\commands.jsonl" del /q "%WORKDIR%\commands.jsonl"
  if exist "%WORKDIR%\events.jsonl" del /q "%WORKDIR%\events.jsonl"
  if exist "%WORKDIR%\dedupe.json" del /q "%WORKDIR%\dedupe.json"
)

REM Always run from repo root for consistent imports.
set "SCRIPT_DIR=%~dp0"
set "REPO=%SCRIPT_DIR%..\.."
for %%I in ("%REPO%") do set "REPO_ABS=%%~fI"
pushd "%REPO_ABS%" >nul

REM Choose python runner.
set "PY_EXE="
set "PY_ARGS="
set "PY_VENV=%REPO_ABS%\.venv\Scripts\python.exe"
if exist "%PY_VENV%" (
  set "PY_EXE=%PY_VENV%"
) else (
  where py >nul 2>nul
  if "%errorlevel%"=="0" (
    set "PY_EXE=py"
    set "PY_ARGS=-3"
  ) else (
    where python >nul 2>nul
    if "%errorlevel%"=="0" (
      set "PY_EXE=python"
    )
  )
)

if "%PY_EXE%"=="" (
  echo [AURION] ERROR: Python not found.
  popd >nul
  exit /b 2
)


rem Preserve previous world_seed if present (predictable wipe).
set "WORLD_SEED=1"
if exist "%WORKDIR%\world_meta.json" (
  for /f "usebackq delims=" %%S in (`"%PY_EXE%" %PY_ARGS% -c "import json; p=r'%WORKDIR%\\world_meta.json';
try:
  d=json.load(open(p,'r',encoding='utf-8'))
  s=int(d.get('world_seed',1) or 1) if isinstance(d,dict) else 1
except Exception:
  s=1
print(s)"`) do (
    set "WORLD_SEED=%%S"
  )
)

rem Re-create minimal fixtures using engine initializer (deterministic)
if "%SEED_DEMO%"=="1" (
  if "%PY_ARGS%"=="" (
    "%PY_EXE%" -c "from game.mvp.tick_runner import init_workdir; init_workdir(r'%WORKDIR%', seed=int(r'%WORLD_SEED%')); from game.mvp.demo_seed import seed_demo; seed_demo(r'%WORKDIR%')"
  ) else (
    "%PY_EXE%" %PY_ARGS% -c "from game.mvp.tick_runner import init_workdir; init_workdir(r'%WORKDIR%', seed=int(r'%WORLD_SEED%')); from game.mvp.demo_seed import seed_demo; seed_demo(r'%WORKDIR%')"
  )
) else (
  if "%PY_ARGS%"=="" (
    "%PY_EXE%" -c "from game.mvp.tick_runner import init_workdir; init_workdir(r'%WORKDIR%', seed=int(r'%WORLD_SEED%'))"
  ) else (
    "%PY_EXE%" %PY_ARGS% -c "from game.mvp.tick_runner import init_workdir; init_workdir(r'%WORKDIR%', seed=int(r'%WORLD_SEED%'))"
  )
)
set "EC=%errorlevel%"
popd >nul
if not "%EC%"=="0" (
  echo FAIL: init_workdir returned %EC%
  exit /b %EC%
)

echo OK
exit /b 0