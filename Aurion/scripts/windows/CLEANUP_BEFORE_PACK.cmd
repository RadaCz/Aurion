@echo off
REM Cleanup __pycache__ and .pytest_cache before packaging (deterministic, clean release)
REM This script should be run before creating release ZIPs

echo [CLEANUP] Removing __pycache__ and .pytest_cache directories...

REM Remove root-level cache directories
if exist "__pycache__" (
    echo   Removing __pycache__...
    rmdir /s /q "__pycache__" 2>nul
)

if exist ".pytest_cache" (
    echo   Removing .pytest_cache...
    rmdir /s /q ".pytest_cache" 2>nul
)

REM Remove all __pycache__ directories recursively
for /d /r %%d in (__pycache__) do (
    if exist "%%d" (
        echo   Removing %%d...
        rmdir /s /q "%%d" 2>nul
    )
)

REM Remove all .pytest_cache directories recursively
for /d /r %%d in (.pytest_cache) do (
    if exist "%%d" (
        echo   Removing %%d...
        rmdir /s /q "%%d" 2>nul
    )
)

echo [CLEANUP] Done.
