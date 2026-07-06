@echo off
REM Aurion — Quick static gate (~35s)
REM
REM Runs only tests that do NOT start an HTTP server:
REM   - ops guards  (json canonical, write guard, path policy, ...)
REM   - core guards (tick invariants, DOM contract, CSP, ...)
REM   - web UI DOM + CSP contract tests
REM   - manifest integrity (TEST_MANIFEST + freeze)
REM
REM Use this during active development for fast feedback.
REM Run FULL_GATE.cmd before release.

setlocal
cd /d "%~dp0"

pytest -q ^
  tests\test_ops_*.py ^
  tests\test_core_*.py ^
  tests\test_web_ui_*.py ^
  tests\test_test_manifest_v1.py ^
  tests\test_freeze_manifest_verify.py

exit /b %ERRORLEVEL%
