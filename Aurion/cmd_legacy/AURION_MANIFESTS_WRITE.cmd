@echo off
setlocal
REM Regenerate deterministic manifests used by hard-gates:
REM  - docs/GOLD_0.md (freeze manifest checkpoint)
REM  - tests/TEST_MANIFEST.json (tests manifest)

python scripts/freeze_manifest.py --write
if errorlevel 1 exit /b %errorlevel%

python -c "from pathlib import Path; from tools.tests_manifest import write_manifest; repo=Path('.').resolve(); write_manifest(repo, repo/'tests'/'TEST_MANIFEST.json'); print('OK: wrote tests/TEST_MANIFEST.json')"
if errorlevel 1 exit /b %errorlevel%

echo.
echo OK: manifests updated
endlocal
