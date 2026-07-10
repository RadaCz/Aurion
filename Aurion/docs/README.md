# Aurion documentation map

**New here?** Read [../README.md](../README.md) → run `AURION.cmd play` → then [product/PRODUCT_TRUTH.md](product/PRODUCT_TRUTH.md).

## Current truth (7 docs — read in order)

| # | Doc | Purpose |
|---|-----|---------|
| 1 | [../README.md](../README.md) | First entry, commands |
| 2 | [START_HERE.md](START_HERE.md) | Short Windows start |
| 3 | [STATUS.md](STATUS.md) | Current state today (version per [../VERSION.txt](../VERSION.txt)) |
| 4 | [product/PRODUCT_TRUTH.md](product/PRODUCT_TRUTH.md) | **Highest player-product truth** |
| 5 | [product/CURRENT_SCOPE.md](product/CURRENT_SCOPE.md) | In/out scope |
| 6 | [product/ROADMAP.md](product/ROADMAP.md) | Nearest work |
| 7 | [product/TRAVIAN_CORE_FEEL_GATE.md](product/TRAVIAN_CORE_FEEL_GATE.md) | UX quality bar |

Supporting: [product/GOLDEN_LOOP_CONTRACT.md](product/GOLDEN_LOOP_CONTRACT.md) · [product/PLAYABLE_BETA_GATE.md](product/PLAYABLE_BETA_GATE.md)

## Legacy / archive (not current product truth)

| Doc | Note |
|-----|------|
| [MVP.md](MVP.md) | MVP Core Baseline only — not current scope |
| [GAME_UI_MAP.md](GAME_UI_MAP.md) | Updated for web primary; detailed surface map |
| [game_canon/GAME_CANON.md](game_canon/GAME_CANON.md) | Future GDD reference; DAO/P2E deferred |
| [../AURION_STATUS.md](../AURION_STATUS.md) | Historical log — prefer STATUS.md |

## Reports layout

```
reports/latest/       ← regeneratable gate outputs
reports/releases/     ← frozen release evidence
reports/playtests/    ← human notes & triage
../_aurion_work_root/ ← runtime workdirs (outside repo)
```

**Do not commit** `reports/_gate_tmp*/` or `game_work/` scratch dirs. See [../reports/README.md](../reports/README.md).
