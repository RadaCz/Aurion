# Implementation TODO v6 — Travian-tier presentation (2026-06-28)

> **Playtest gap:** v1–v5 mechanics exist but village/map/research still read as a flat Travian clone — presentation is the blocker.  
> **Prior:** [v5](IMPLEMENTATION_TODO_v5.md) ✅ depth surfaces (graph, mafia launch, biomes).

## Priority matrix (impact vs cost)

| P | ID | Task | Impact | Cost | Status |
|---|-----|------|--------|------|--------|
| P0 | FIX1 | Quest claim sends `quest_id` in POST body (not `?id=`) | High | Low | ✅ |
| P0 | RES1 | Research panel always visible when lab/tree data exists; tree rows + progress; no misleading „brzy“ | High | Med | ✅ |
| P0 | VIL1 | Village isometric depth — rings, HQ prominence, hover lift, hide labels until hover | High | Med | ✅ |
| P1 | MAP1 | Map readability — tile borders, shield markers, scout/raid affordances, legend | High | Med | ✅ |
| P1 | HUD1 | Top bar Travian-like resource pills — icons, production, storage fill | Med | Low | ✅ |
| P1 | RES2 | Village header research chip → scroll/open panel + queue ETA | Med | Low | ✅ |
| P2 | VIL2 | Building silhouettes — CSS/SVG art for key buildings (not brown diamonds) | Med | Low | ✅ |
| P2 | MAP2 | Biome palette upgrade — distinct grass/forest/mountain/water patterns | Med | Low | ✅ |
| P2 | HUD2 | Side rails slimmer + collapsible at 1280px | Med | Low | ✅ |
| P2 | MECH1 | Surface advanced mechanics — gear role chips, mafia choice cards, hero awaken banner | Med | Low | ✅ |
| P2 | TYPO1 | Font hierarchy, letter-spacing, panel headers — premium dark theme | Med | Low | ✅ |
| P2 | PT1 | Human playtest checklist v6 visual criteria | Low | Low | ✅ |
| P2 | DOC1 | ROADMAP + CURRENT_SCOPE → v6 | Low | Low | ✅ |

## P0 — Fix + research + village

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 1 | FIX1 | `quests.js` `claimQuest` → `{quest_id}` body; test in `test_play_html_command_contracts_v1` | Dev test passes | ✅ |
| 2 | RES1 | `renderResearchPanel` shows tree when `research_surface.tree`; progress bar on active; `research-tree-row` states | testid preserved | ✅ |
| 3 | VIL1 | `isoRing-*` CSS, `isoHq` scale, slot hover lift, label opacity | play.css + village.js | ✅ |

## P1 — Map + HUD + research chip

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 4 | MAP1 | `tile-bordered`, `enemy-shield`, `tile-scout-hint` / `tile-raid-hint`, legend row | world.js + play.css | ✅ |
| 5 | HUD1 | `res-compact` pills with storage bar + prod arrow in `renderTop` | coach.js contracts | ✅ |
| 6 | RES2 | `village-research-chip` clickable → `#village-research-panel`; smart label (no brzy when tree) | i18n keys | ✅ |

## P2 — Polish, mechanics visibility, docs

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 7 | VIL2 | `bld-sil-*` CSS silhouettes on `.isoBld` fallback | play.css | ✅ |
| 8 | MAP2 | Extended `biome-var-*` noise/gradient patterns per terrain | play.css | ✅ |
| 9 | HUD2 | `rail-collapsible` sections + slim rails @1280px | shell_rails.js + play.html | ✅ |
| 10 | MECH1 | `mafia-choice-card`, `gear-role-chip`, `hero-awaken-banner` | army.js + shell_rails.js | ✅ |
| 11 | TYPO1 | `.panelhead-v6`, `.typo-premium` letter-spacing | play.css | ✅ |
| 12 | PT1 | `HUMAN_PLAYTEST_15MIN_V669.md` v6 checklist rows | File updated | ✅ |
| 13 | DOC1 | ROADMAP Phase 3.9/4.12 + CURRENT_SCOPE → v6 | Docs synced | ✅ |

**Rule:** implement → `run_dev_tests_v1` → mark ✅

## Deferred → v7

- Research START command wired from graph node click
- Mafia target picker UI (map side panel select rival)
- Illustrated sprite art beyond CSS/SVG (external assets)
- Full human playtest v669 execution + triage filing
- Alliance season UI beyond compact strip
- Animated building construction sprites
