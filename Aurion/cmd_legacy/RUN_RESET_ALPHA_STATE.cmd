@echo off
echo ============================================================
echo  Aurion Alpha State Reset v2 -- Patch 703
echo  Deletes only tmp/alpha*, reports/demo*, exports/demo*,
echo  workdir/alpha* . Never touches source/tests/docs/manifests.
echo ============================================================
python tools\reset_alpha_state_v2.py %*
if not "%1"=="--no-pause" pause
