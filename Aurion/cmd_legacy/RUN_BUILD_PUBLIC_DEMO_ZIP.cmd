@echo off
REM Build deterministic public demo ZIP (no tests, no caches, no logs)
python scripts\release\build_public_demo_zip.py --out RELEASE\public_demo_latest.zip
