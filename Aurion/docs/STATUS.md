# Aurion status (current)

> **Current version:** v708 ([../VERSION.txt](../VERSION.txt))  
> **Product truth:** [product/PRODUCT_TRUTH.md](product/PRODUCT_TRUTH.md)  
> **Scope:** [product/CURRENT_SCOPE.md](product/CURRENT_SCOPE.md)  
> **Travian feel gate:** [product/TRAVIAN_CORE_FEEL_GATE.md](product/TRAVIAN_CORE_FEEL_GATE.md)

## Current phase

```text
VS1_TRAVIAN_CORE_FEEL
```

## Current verdict

| Area | Verdict |
|------|---------|
| MVP Core Baseline | GREEN |
| Golden Loop contract | MOSTLY GREEN |
| Travian Core Feel | PASS (v708 — solo + autoplayer gates) |
| Human playtest | Solo self-play audit v708 (no external testers) |
| Public release | DEFERRED |
| Studio production | DEFERRED |

## Current P0 focus (player-visible)

- Phase 1–2 Travian parity surfaces shipped in v708 (marches, market, filters, replay scene)
- Public release still deferred until owner opts into LAN/VPS beta (`docs/ops/LIVE_BETA_OPS.md`)

## Works now

- **Play:** `AURION.cmd play` → `play.html` (`play_launcher_v1`)
- **Scene:** Travian shell — field ring, edge panel, map bottom sheet, reports scene
- **Copy:** EN SSOT for player-facing strings (v706)
- **Verify:** `python -m tools.run_dev_tests_v1` (~651 tests)

## Commands

```powershell
AURION.cmd play
AURION.cmd verify rc
python -m tools.run_dev_tests_v1
python -m tools.tests_manifest
```

---

## Historical estimate (v704 era — not current verdict)

Engine ~85 · wiring ~82 · game-feel ~70 · VS1 ~75 · commercial ~35

Chronology log: [../AURION_STATUS.md](../AURION_STATUS.md)
