# Implementation TODO v5 — depth surfaces + map variety (2026-06-28)

> **Playtest gap:** v4 panels exist but research is a flat list, mafia branches are read-only, map tiles feel repetitive, hero XP/spells need stronger post-awaken signal.  
> **Prior:** [v4](IMPLEMENTATION_TODO_v4.md) ✅ mechanics visibility panels.

## Priority matrix (impact vs cost)

| P | ID | Task | Impact | Cost | Status |
|---|-----|------|--------|------|--------|
| P0 | RES2 | Research **tree graph** UI with prereqs from `tech_v1` data | High | Med | ✅ |
| P0 | MAF2 | Mafia branch CTAs **launch commands** via `/api/game/command` | High | Low | ✅ |
| P1 | MAP1 | Map tile **biome variety** — visual differentiation per terrain | Med | Low | ✅ |
| P1 | HERO2 | Hero **spell/XP progression** strip post-awaken (bar + next step) | Med | Low | ✅ |
| P2 | VIS5 | Art polish pass (panels, map textures, typography — CSS/SVG only) | Med | Low | ✅ |
| P2 | PT2 | Human playtest checklist v669 updated for v5 surfaces | Med | Low | ✅ |
| P2 | DOC2 | ROADMAP + CURRENT_SCOPE → v5 active queue | Low | Low | ✅ |

## P0 — Research graph + mafia launch

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 1 | RES2 | `research_surface.tree` all `tech_v1` nodes + `research-tree-graph` with prereq chips | Dev test + i18n `research.tree*` keys | ✅ |
| 2 | MAF2 | `launchMafiaOp` + branch onclick → `MAFIA_*` command with suggested target | testid `mafia-branch-launch` + honest no-target toast | ✅ |

## P1 — Map variety + hero progression

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 3 | MAP1 | Map tiles: `biome-var-*` classes + terrain texture CSS | testid preserved; legend unchanged | ✅ |
| 4 | HERO2 | `hero-spell-progress` strip + enhanced XP bar labels post-awaken | testid in army.js | ✅ |

## P2 — Polish, playtest, docs

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 5 | VIS5 | Panel typography + research graph + map biome CSS polish | play.css contracts | ✅ |
| 6 | PT2 | `HUMAN_PLAYTEST_15MIN_V669.md` checklist rows for v5 surfaces | File updated | ✅ |
| 7 | DOC2 | ROADMAP Phase 3.7/4.11 + CURRENT_SCOPE → v5 | Docs synced | ✅ |

**Rule:** implement → `run_dev_tests_v1` → mark ✅

## Deferred → v6

- Research START command wired from graph node click (read-only graph today)
- Mafia target picker UI (map side panel select rival)
- Illustrated sprite art beyond CSS/SVG
- Full human playtest v669 execution + triage filing
- Alliance season UI beyond compact strip
