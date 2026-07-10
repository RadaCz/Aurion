# Aurion — commands for humans

_Last reviewed: 2026-07-10 — current version in [../VERSION.txt](../VERSION.txt). (Note: parts of this file have UTF-8 mojibake from an older encoding pass; content is otherwise valid.)_

**108 `.cmd` files exist (root budget).** You only need **one entrypoint** and a few optional tiers.

## The one button

```
AURION.cmd          â† double-click (interactive menu)
AURION.cmd play     â† canonical player (play.html + live ticker)
AURION.cmd verify   â† fast gate (T0 + T1, ~2â€“5 min)
AURION.cmd portal   â† Web + Studio + Game stack
AURION.cmd stop     â† kill portal ports
```

Same as `AURION_START.cmd` â€” `AURION.cmd` is the short alias.

## Verify tiers (pick one)

| When | Command | ~Time | What |
|------|---------|-------|------|
| **Daily dev** | `AURION.cmd verify` | 2â€“5 min | T0 + T1 pytest lanes |
| **Before PR** | `AURION.cmd verify rc` | 4â€“8 min | Release candidate gate (69 critical tests + browser) |
| **Before release** | `AURION.cmd verify full` | ~12 min | Full suite `pytest -n auto` (2314 tests) |
| **Active coding** | `QUICK_GATE.cmd` | ~35 s | Static guards only (no HTTP servers) |

Python equivalents (any OS):

```powershell
python -m tools.release_candidate_gate_v1
python -m pytest -n auto -q
python -m tools.phase_b_readiness_gate_v1
python -m tools.game_api_curl_smoke_contract_v1
python -m tools.play_html_golden_loop_gate_v1
python -m tools.deep_progression_autoplayer_v1 --steps 120
```

## Play paths

| Goal | Command |
|------|---------|
| **Normal local play** | `AURION.cmd play` or `AURION_PLAY.cmd` |
| **LAN / public beta bind** | `RUN_PUBLIC_BETA.cmd` |
| **First-time setup** | `SETUP_FIRST_TIME.cmd` |

Canonical URL: **http://127.0.0.1:8080/play.html** (not legacy `/game/`).

## Test lanes (menu option 5, or CLI)

```
AURION.cmd tests t0      â† smoke/t0 markers
AURION.cmd tests t1      â† integration, no long IO
AURION.cmd tests full    â† all except longrun
AURION.cmd tests soak    â† longrun only
AURION.cmd tests all     â† everything
```

Legacy scripts live in `cmd_legacy/` â€” invoked only via `AURION_START.cmd`.

## Root CMD clutter â€” why so many files?

~100 `.cmd` files sit at repo root for **CI contract tests** and historical gates (`RUN_*_GATE.cmd`). They are thin wrappers around `python -m tools.*`.

**Ignore them** unless a specific gate doc names one. Use Python module form instead:

| Old root CMD | Prefer |
|--------------|--------|
| `RUN_CONFUSED_PLAYER_BOT.cmd` | `python -m tools.confused_player_bot_v1` |
| `RUN_CLOSED_ALPHA_GATE.cmd` | `python -m tools.closed_alpha_gate_v1` |
| `FULL_GATE.cmd` | `AURION.cmd verify full` |
| `VERIFY.cmd` | `AURION.cmd verify` (legacy; still runs `verify.py`) |

Full machine catalog: [COMMANDS.md](COMMANDS.md) (auto-generated).

## CI / maintainer

| Script | Purpose |
|--------|---------|
| `AURION_CI_QUICK.cmd` | CI quick lane |
| `AURION_CI_FULL_XDIST_STRICT.cmd` | Strict parallel CI |
| `AURION_MANIFESTS_WRITE.cmd` | Regenerate TEST_MANIFEST + GOLD_0 |
| `cmd_legacy/RUN_COMMANDS_CATALOG.cmd` | Regenerate COMMANDS.md |

## Organism / supervisor

```
AURION.cmd organism clean     â† archive workroot, start supervisor
AURION.cmd organism noclean   â† keep workroot
AURION.cmd status             â† ports + last report
AURION.cmd logs               â† open log folder
```
