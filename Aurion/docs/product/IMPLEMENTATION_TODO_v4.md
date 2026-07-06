# Implementation TODO v4 — advanced mechanics visibility (2026-06-28)

> **Playtest gap:** loop works; gear roles, research, craft, mafia, hero XP still feel hidden or stubby.  
> **Prior:** [v3](IMPLEMENTATION_TODO_v3.md) ✅ visual + identity strip polish.

## Priority matrix (impact vs cost)

| P | ID | Task | Impact | Cost | Status |
|---|-----|------|--------|------|--------|
| P0 | GEAR1 | Squad panel shows **gear role badges** from status `gear_by_role` (not militia-only) | High | Low | ✅ |
| P0 | RES1 | Research **tree panel** + queue ETA (beyond “coming soon” chip) | High | Med | ✅ |
| P0 | CRAFT1 | **Craft/salvage panel** with shard count + blueprint flow CTAs | High | Low | ✅ |
| P1 | MAF1 | Mafia **branch choice** rail (extort/sabotage/infiltrate) — not only active-op hint | Med | Low | ✅ |
| P1 | HERO1 | Hero **progression strip**: XP bar + awaken → raid → spell path hint | Med | Low | ✅ |
| P1 | I18N1 | Remaining **EN/CS** gaps (DAO modal, attention.js hardcoded CS) | Med | Low | ✅ |
| P2 | PT1 | Human playtest checklist v669 updated for v4 surfaces | Med | Low | ✅ |
| P2 | DOC1 | ROADMAP 3.6/4.x + CURRENT_SCOPE → v4 active queue | Low | Low | ✅ |

## P0 — Gear & research

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 1 | GEAR1 | `gear_role_surface_v1` → `gear_by_role` on status; army squad row `squad-gear-roles` | Dev test + honest counts | ✅ |
| 2 | RES1 | `research_surface_v1` + `village-research-panel` with catalog + queue tick ETA | Panel renders; i18n `research.*` keys | ✅ |

## P1 — Craft, mafia, hero

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 3 | CRAFT1 | `craft-salvage-panel` in Army tab: shards, salvage/craft chips, empty honest state | testid + flow action wired | ✅ |
| 4 | MAF1 | `mafia_surface.branch_choices` + `mafia-branch-section` in attention rail | 3 ops visible; locked without HQ | ✅ |
| 5 | HERO1 | `hero-progress-hint` under hero card (awaken / XP / spells) | testid in army.js | ✅ |

## P2 — i18n, playtest, docs

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 6 | I18N1 | DAO toast/modal uses `t("dao.*")` — no hardcoded Czech in attention.js | v4 static test | ✅ |
| 7 | PT1 | `HUMAN_PLAYTEST_15MIN_V669.md` checklist rows for v4 surfaces | File updated | ✅ |
| 8 | DOC1 | ROADMAP Phase 3.6 done + Phase 4.x progress; CURRENT_SCOPE → v4 | Docs synced | ✅ |

**Rule:** implement → `run_dev_tests_v1` → mark ✅

## Deferred → v5

- Full research tree UI (all tech_v1 nodes, prereq graph viz)
- Mafia op launch commands wired end-to-end from branch buttons
- Map tile variety / biome rotation (visual repetition)
- Real art pass (SVG → illustrated sprites)
