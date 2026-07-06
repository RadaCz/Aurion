# Implementation TODO v3 — playtest feedback (2026-06-28)

> **User playtest:** loop funguje, ale UI „bídně“, pokročilé mechaniky málo vidět.  
> **Pytest:** 4 faily = stale TEST_MANIFEST (fix: `python -m tools.tests_manifest`).

## P0 — Tests & hygiene

| # | ID | Task | Status |
|---|-----|------|--------|
| 1 | MAN1 | Regenerate TEST_MANIFEST.json after every new test file | ✅ |
| 2 | SKIP1 | conftest: **deselect** legacy/longrun/ops/ui lanes (not skip spam in summary) | ✅ |
| 3 | MAN2 | Add `tools/run_dev_tests_v1` post-step or doc: regen manifest when adding tests | ✅ |

## P1 — Visual polish (playtest)

| # | ID | Task | Status |
|---|-----|------|--------|
| 4 | VIS1 | Village ghosts: hide name labels until hover; smaller ➕ slots | ✅ |
| 5 | VIS2 | Village built: larger SVG sprites (64px), stronger plinth glow | ✅ |
| 6 | VIS3 | Map tiles: terrain class colors + clearer fog/you/enemy (world.js/css) | ✅ |
| 7 | VIS4 | Side rails: max-width 22% desktop — bigger playfield (play.css) | ✅ |

## P2 — Aurion mechanics visible (GDD)

| # | ID | Task | Status |
|---|-----|------|--------|
| 8 | MECH1 | HUD **identity strip**: loot chain + season tick (always visible) | ✅ |
| 9 | MECH2 | Gear roles: use **actual** unitgear count, not fake ×5 split | ✅ |
| 10 | MECH3 | Hero: gold **Awaken** CTA when dormant + flow action wired | ✅ |
| 11 | MECH4 | Reports: localize ATTACK/Found Village; combat recap styling | ✅ |
| 12 | MECH5 | Social strip: show rank #1 even solo (fallback headline) | ✅ |

## P3 — Playtest closure

| # | ID | Task | Status |
|---|-----|------|--------|
| 13 | PT1 | File `reports/playtests/HUMAN_PLAYTEST_2026-06-28.md` from user session notes | ✅ |
| 14 | DOC3 | ROADMAP 2.6 partial + Phase 3.6 visual pass | ✅ |

**Rule:** implement → `run_dev_tests_v1` → mark ✅
