@echo off
setlocal enableextensions

REM Aurion: verify PLAY mode single-origin (Game UI root + /api/health).
REM Uses fixed ports (fail-closed if occupied).

python -m tools.verify.play_single_origin_gate %*
if not "%ERRORLEVEL%"=="0" (
  echo.
  echo [VERIFY_PLAY_SINGLE_ORIGIN] FAIL (exit=%ERRORLEVEL%).
  echo.
  exit /b %ERRORLEVEL%
)

echo.
echo [VERIFY_PLAY_SINGLE_ORIGIN] OK.
echo.
endlocal
