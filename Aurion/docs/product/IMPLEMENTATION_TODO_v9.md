# Implementation TODO v9 — Backend truth → UI response (2026-06-28)

> **Goal:** Travian-level *mechanical* parity — every meaningful `status` surface visible and actionable in `aurion_web`.  
> **Prior:** [v8](IMPLEMENTATION_TODO_v8.md) ✅ game-feel art · [Gap audit](BACKEND_FRONTEND_GAP.md)

## Priority matrix

| P | ID | Task | Status |
|---|-----|------|--------|
| P0 | WIRE1 | `target_deck` → map/army/rail buttons POST exact `action.api` + `action.payload` | ✅ |
| P0 | WIRE2 | `player_feed` → activity rail with icons + link to Reports | ✅ |
| P0 | WIRE3 | `travels` → map overlays + march banner + activity rail (pre-existing, verified) | ✅ |
| P0 | WIRE4 | `villager_pool` → village header chip + fields worker hint | ✅ |
| P0 | WIRE5 | `economy_pressure` → build banner “recommended next” + inspector row | ✅ |
| P0 | WIRE6 | `world_progress` → HUD frozen/error banner on stall | ✅ |
| P0 | WIRE7 | `last_rejected` → poll toast + reports card (pre-existing, verified) | ✅ |
| P1 | WIRE8 | `retention_surface` / `content_arc` → attention rail hooks | ✅ |
| P1 | WIRE9 | `governance_surface` / `alliance_season_surface` → season + gov rail beyond one line | ✅ |
| P1 | WIRE10 | `midgame_surface` → unlock chips in attention rail (pre-existing, verified) | ✅ |
| P2 | WIRE11 | `social_surface` → mirror in game-shell rails (not legacy-only) | ⬜ |
| P2 | WIRE12 | `claim_suggestion` / `market_suggestion` → dedicated chips | ⬜ |
| P2 | WIRE13 | Per-field worker allocation UI (needs backend `field_workers` map) | ⬜ |
| P2 | TEST1 | `tests/test_backend_frontend_gap_v1.py` static contracts | ✅ |
| P2 | DOC1 | `BACKEND_FRONTEND_GAP.md` + GDD_ALIGNMENT partial→wired | ✅ |

## Done-when (wired tasks)

| ID | Done when |
|----|-----------|
| WIRE1 | `deckFlowAction()`, `deckActionButtonHtml()`, `data-testid="map-deck-action"`, `deck-rail-action`, `army-deck-action` |
| WIRE2 | Activity rail section `feed-rail-item`, `rails.activity` i18n |
| WIRE4 | `villager-pool-chip`, `field-worker-hint`, reads `S.status.villager_pool` |
| WIRE5 | `economy-pressure-banner`, click opens inspector for `recommend` building |
| WIRE6 | `#worldProgressBanner`, `renderWorldProgressBanner()`, stall ≥3 polls |
| WIRE8 | `content-arc-rail`, `retention-daily-rail` in attention rail |
| WIRE9 | `gov-rail-section` + existing `season-compact-strip` |

**Rule:** implement → `python tools/run_dev_tests_v1.py` → mark ✅

---

## Next session (Travian gaps)

1. **WIRE11** — Social leaderboard in attention rail when `social_surface.headline`
2. **WIRE12** — Claim tile chip from `claim_suggestion` on map side panel
3. **WIRE13** — Backend: per-field worker counts; UI: slider on field inspector
4. **Market tab** — render `market_suggestion` + trade commands
5. **Alliance panel** — members, war orders (beyond season strip)
