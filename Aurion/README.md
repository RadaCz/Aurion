
# Aurion (see VERSION.txt)

Deterministic game + Studio stack. **One Windows entrypoint:** `AURION.cmd`.

**Windows guide:** [docs/operations/WINDOWS.md](docs/operations/WINDOWS.md) · **Current scope:** [docs/product/CURRENT_SCOPE.md](docs/product/CURRENT_SCOPE.md) · **Status:** [docs/STATUS.md](docs/STATUS.md)

## Quickstart (Windows)

```powershell
SETUP_FIRST_TIME.cmd          # once
AURION play                   # game (99% of the time) → http://127.0.0.1:8080/play.html
AURION stop                   # free ports when 502
AURION verify                 # quick dev check (~4 min)
AURION rc                     # before merge (~5 min)
```

See **[docs/operations/WINDOWS.md](docs/operations/WINDOWS.md)** for troubleshooting (502, stuck ports).

**Build:** `VERSION.txt` · Legacy chronology: [AURION_STATUS.md](AURION_STATUS.md)

## Python (any OS)

```powershell
python -m pytest -n auto -q
python -m tools.release_candidate_gate_v1
python -m tools.game_selfcheck
python -m tools.play_html_golden_loop_gate_v1
```

## Architecture

| Layer | Path |
|-------|------|
| Locked core | `aurion_core/` ([CORE_LOCKED.md](aurion_core/CORE_LOCKED.md)) |
| Game truth | `game/` |
| Studio SaaS | `studio/` |
| Player UI | `aurion_web/play.html` ([PLAYER_CANONICAL_ENTRYPOINT.md](PLAYER_CANONICAL_ENTRYPOINT.md)) |
| HTTP API | `clients/game_api/` |

## Legacy entrypoints (compatibility)

These remain for CI/packaging tests; prefer `AURION.cmd`:

- `VERIFY.cmd` — `verify.py` wrapper
- `RUN.cmd` — dispatches to `scripts/windows/`
- `FULL_GATE.cmd` — full pytest (alias: `AURION.cmd verify full`)

Full CMD map: [docs/COMMANDS_HUMAN.md](docs/COMMANDS_HUMAN.md)

---

<details>
<summary>Older developer reference (core/studio CLI)</summary>

### Core CLI

```powershell
python -m aurion_core examples/contract.json .
python -m aurion examples/contract.json . --load-defaults
```

### Studio pipeline

```powershell
python -m studio <workdir>
python -m studio.flow_cli <workdir> <order_id> --auto-payment
python -m studio.http_api_cli <workdir> --port 8080
```

### Game tick

```powershell
python -m game <state.json> --init
python -m game <state.json> --ticks 10
```

### Game smoke (no pytest)

```powershell
python -m tools.game_selfcheck
```

</details>
