# Aurion Runbook (One Page)

_Last updated: 2026-07-10 (v708). Operational, not design._

## 1) Game (single origin, canonical)

```powershell
AURION.cmd play          # boots game + web on one origin → http://127.0.0.1:8080/play.html
AURION.cmd stop          # free stuck ports (502 / zombie servers)
```

The launcher runs the in-process ticker; `play.html` shows an explicit frozen-world warning if the ticker stalls.

## 2) Studio (same origin)

Studio UI is served under `/studio/` on the same stack. Order flow: catalog → intake (demo free) → payment marker (dev) → full delivery bundle with SHA-256 manifest. Payments default to the local marker adapter — no real money path is live.

## 3) Verify

```powershell
AURION.cmd verify        # dev lane (~4 min) = python -m tools.run_dev_tests_v1
AURION.cmd rc            # pre-merge gate (~5 min) = tools.release_candidate_gate_v1
AURION.cmd verify full   # full suite (batched, Windows-safe)
```

Loop-level proof (real stack, build→train→scout→raid→report):

```powershell
python -m tools.play_html_golden_loop_gate_v1
```

## 4) Engine sanity without pytest

```powershell
python -m tools.game_selfcheck
```

Uses a workdir outside the repo (`..\_aurion_work_root\`). "Refusing to write inside repo root" = wrong workdir path.

## 5) Troubleshooting

- Port in use / `WinError 5`: `AURION.cmd stop`, kill stray `serve_and_smoke` processes, rerun.
- Stale UI after changes: hard refresh (`Ctrl+F5`) with cache-busted URL `play.html?v=<anything>`.
- Logs: `AURION.cmd logs` (opens `..\_aurion_work_root\.aurion\logs`).
