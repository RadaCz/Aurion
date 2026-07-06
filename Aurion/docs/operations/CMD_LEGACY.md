# Root CMD budget — canonical vs legacy

> **Enforced by:** `tests/test_root_cmd_budget_v1.py` · **Budget:** 108 `.cmd` files at repo root (freeze at v670 migration).

## Canonical entrypoints (use these)

| CMD | Role |
|-----|------|
| `AURION.cmd` | Interactive menu + `play` / `verify` / `portal` |
| `AURION_START.cmd` | Full stack launcher (same family as `AURION.cmd`) |
| `AURION_PLAY.cmd` | Player-only shortcut |
| `VERIFY.cmd` | Fast verify alias |
| `SETUP_FIRST_TIME.cmd` | One-time bootstrap |

Daily work: **`AURION.cmd play`** and **`AURION.cmd verify`**. See [WINDOWS.md](WINDOWS.md).

## Where the other ~100 CMDs live

| Location | Purpose |
|----------|---------|
| Repo root (remaining) | Legacy gate runners, one-off demos, CI wrappers — compat only |
| `scripts/windows/` | Relocated stack/smoke runners (preferred home for new scripts) |
| `cmd_legacy/` | Explicitly deprecated duplicates (`RUN_TESTS_*`, old `VERIFY_*`) |

Do **not** add new root `.cmd` files without bumping `ROOT_CMD_BUDGET` in `tests/test_cmd_root_budget_v1.py` and documenting why here.

After moving launchers to `cmd_legacy/`, regenerate missing root forwarders: `python tools/_sync_root_cmd_forwarders.py` (scans tests for `.cmd` references).

## Python equivalents (any OS)

Prefer modules over new CMD wrappers:

```powershell
python -m tools.play_launcher_v1
python -m tools.release_candidate_gate_v1
python -m pytest -n auto -q
```

## Human-oriented catalog

- Tier overview: `docs/COMMANDS_HUMAN.md`
- Auto-generated full list: `docs/COMMANDS.md`
