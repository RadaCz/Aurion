@echo off
setlocal

echo [AURION] Public release one-button pipeline
call ENV_CHECK.cmd
if errorlevel 1 goto :err

echo [AURION] Running gate tests (t0 + t1-noio)...
python scripts\run_tests_with_verdict.py -q -m "t0 or (t1 and not slow_io and not longrun)"
if errorlevel 1 goto :err

echo [AURION] Building deterministic public demo zip...
call RUN_BUILD_PUBLIC_DEMO_ZIP.cmd
if errorlevel 1 goto :err

echo [AURION] DONE. Artifact: RELEASE\public_demo_latest.zip
exit /b 0

:err
echo [AURION] FAILED.
exit /b 1
