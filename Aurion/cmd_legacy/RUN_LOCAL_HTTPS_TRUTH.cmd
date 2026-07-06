@echo off
setlocal
REM One-button local single-domain truth over REAL TLS (Online Baseline).
REM Boots Game + Studio + reverse proxy wrapped in a self-signed cert, runs
REM smoke_v2 over https:// — the exact HTTPS code path the public run uses.
REM Requires openssl on PATH (Git ships one). Writes:
REM   reports/aurion_online_smoke_v2.json  -> base https://127.0.0.1:..  TRUTH_PASS
python -m tools.aurion_online_ready_gate_v2 --local-dryrun --https
endlocal
