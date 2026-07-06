# Repo Hygiene — What to Ignore

New developers drown in **runtime traces** mixed with **source**. This list separates them.

## Live source (edit here)

| Path | Purpose |
|------|---------|
| `game/mvp/` | Truth engine + MVP rules |
| `game/alpha/` | Optional alpha modules |
| `clients/game_api/` | HTTP service + route extracts |
| `aurion_web/` | **Primary** player UI (`play.html`) |
| `studio/` | Studio product UI + order flow |
| `tools/` | Gates, manifests, autoplayers |
| `tests/` | Pytest suite |
| `docs/` | Human architecture docs |

## Runtime / local workdirs (generated — not product source)

| Path | Purpose |
|------|---------|
| `game_work_world_v1/` | Default local world state |
| `examples/game_workdir/` | Fixture workdir for tests |
| `reports/` | Gate outputs, audits, proof packets |
| `tmp/`, `_aurion_work_root/`, `_bot_lane_wr/` | Ephemeral runs |
| `**/ops/` inside workdirs | Snapshots (`season_stats.json`, `leaderboard_snapshots.jsonl`) |

Safe to delete workdir contents for a clean rerun; **do not** commit workdir JSON unless updating fixtures intentionally.

## Legacy / noise (low priority for onboarding)

| Path | Notes |
|------|-------|
| Root `*.cmd` (108+) | Historical launchers; use `AURION.cmd` |
| `cmd_legacy/` | Older scripts |
| `clients/game_api/web_ui/` | Legacy/telegram twin UI — not `play.html` |
| Duplicate API routes | Guarded by `test_service_duplicate_paths_v1.py` allowlist — fix, don't add |

## Daily commands

```powershell
cd Aurion
.\AURION.cmd verify          # fast gate (~95 tests)
python tools/tests_manifest.py   # after adding tests
pytest tests/test_command_registry_aligned_v1.py  # registry audit
```

See also [CONCEPT_GLOSSARY.md](CONCEPT_GLOSSARY.md) and [ARCHITECTURE_ONE_PAGER.md](ARCHITECTURE_ONE_PAGER.md).
