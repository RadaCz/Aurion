# CMD entrypoints (v666)

**Human guide:** [docs/COMMANDS_HUMAN.md](docs/COMMANDS_HUMAN.md) · **Full catalog:** [docs/COMMANDS.md](docs/COMMANDS.md)

## Use these (daily)

| CMD | What |
|-----|------|
| **`AURION.cmd`** | One entrypoint — menu or subcommands |
| **`AURION_PLAY.cmd`** | Play `/play.html` + live ticker |
| **`SETUP_FIRST_TIME.cmd`** | First-time Python/venv/workdir |
| **`START_AAA_PORTAL.cmd`** | Portal stack (called by `AURION.cmd portal`) |
| **`STOP_AAA_PORTAL.cmd`** | Kill portal ports |
| **`FULL_GATE.cmd`** | Full pytest `-n auto` (or `AURION.cmd verify full`) |
| **`QUICK_GATE.cmd`** | ~35s static guards only |

## Verify tiers

```
AURION.cmd verify          # T0 + T1 (~2–5 min)
AURION.cmd verify rc       # release candidate gate
AURION.cmd verify full     # full suite (~12 min)
AURION.cmd rc              # alias for verify rc
```

## Legacy (still present, prefer AURION.cmd)

| CMD | Notes |
|-----|-------|
| `RUN.cmd` | Old dispatcher → `scripts/windows/` |
| `VERIFY.cmd` | Old `verify.py` wrapper |
| `RUN_PUBLIC_BETA.cmd` | LAN bind play stack |
| `RUN_*_GATE.cmd` (~40 files) | CI wrappers → use `python -m tools.*` |
| `cmd_legacy/*` | Historical — do not run directly |

## CI / maintainer

- `AURION_CI_QUICK.cmd` / `AURION_CI_FULL_XDIST_STRICT.cmd`
- `AURION_MANIFESTS_WRITE.cmd`
- `cmd_legacy/RUN_COMMANDS_CATALOG.cmd` → regenerates `docs/COMMANDS.md`

## Dev helpers (optional)

- `DEV_QUICK.cmd` — Game API + Web + browser
- `DEV_STATUS.cmd` — health of services
- `ENV_CHECK.cmd` — Python/env sanity

All other root `*.cmd` files exist for CI contract tests. See [docs/COMMANDS_HUMAN.md](docs/COMMANDS_HUMAN.md).
