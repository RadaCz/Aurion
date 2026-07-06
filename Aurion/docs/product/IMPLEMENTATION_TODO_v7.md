# Implementation TODO v7 — Travian 4-view parity (2026-06-28)

> **Playtest gap:** v6 improved presentation but village still mixed fields+buildings on one diamond; map was emoji grid; army was text-heavy.  
> **Prior:** [v6](IMPLEMENTATION_TODO_v6.md) ✅ Travian-tier presentation polish.

## Priority matrix (impact vs cost)

| P | ID | Task | Impact | Cost | Status |
|---|-----|------|--------|------|--------|
| P0 | VIEW1 | Split Village tab: **Fields** / **Village** sub-views (`Pole`/`Vesnice` i18n) | Critical | Med | ✅ |
| P0 | VIEW2 | Resource fields ring — 18 polar slots, type icon + level badge | Critical | Med | ✅ |
| P0 | VIEW3 | Village interior — circular building slots, SVG paths, walls ring | Critical | Med | ✅ |
| P0 | VIEW4 | Map coordinates `(x\|y)` on tile hover + selected panel | High | Low | ✅ |
| P1 | VIEW5 | Map isometric skew, coordinate rulers, village cluster glyphs | High | Med | ✅ |
| P1 | HUD1 | Hero portrait circle top-left → Army tab | Med | Low | ✅ |
| P1 | HUD2 | Resource bar density (refine v6 `res-compact`) | Med | Low | ✅ |
| P1 | ARM1 | Unit cards with CSS silhouettes + train queue strip | High | Med | ✅ |
| P1 | ARM2 | Expedition panel modal-style with unit icons | Med | Low | ✅ |
| P1 | RES1 | No-lab: Travian-style "build laboratory" CTA in interior slot | Med | Low | ✅ |
| P1 | RES2 | Lab exists: research sub-panel in interior view | Med | Low | ✅ |
| P2 | MAP1 | Fog-of-war gradient on undiscovered tiles | Med | Low | ✅ |
| P2 | MAP2 | Oasis/interest tile distinct styling | Med | Low | ✅ |
| P2 | MAP3 | Minimap corner with player position dot | Med | Low | ✅ |
| P2 | MECH1 | Gear roles visible on unit cards | Med | Low | ✅ |
| P2 | MECH2 | Mafia branch illustrated choice cards in right rail | Med | Low | ✅ |
| P2 | TEST1 | `tests/test_implementation_todo_v7.py` static contracts | Low | Low | ✅ |
| P2 | PT1 | Playtest checklist rows for 4-view parity | Low | Low | ✅ |
| P2 | DOC1 | ROADMAP + CURRENT_SCOPE → v7 | Low | Low | ✅ |

## STRUCT — Travian layout

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 1 | VIEW1 | `S.villageView` toggle; `village-view-toggle` buttons | Fields/Interior switch without tab change | ✅ |
| 2 | VIEW2 | `village-fields-ring` + 18 `field-slot-*` polar layout | Click opens build inspector | ✅ |
| 3 | VIEW3 | `village-interior-ring`, walls, paths SVG, HQ center | Buildings on inner ring | ✅ |
| 4 | VIEW4 | `map.coordsPipe`, `tile-coord`, side panel pipe format | Travian `(x\|y)` | ✅ |
| 5 | VIEW5 | `mapgrid-iso`, `map-coord-ruler`, cluster glyphs | Isometric local map feel | ✅ |

## HUD + Army + Research + Map + Mech

| # | ID | Task | Done when | Status |
|---|-----|------|-----------|--------|
| 6 | HUD1 | `hero-portrait-hud` in top bar, dormant/awake | Click → Army | ✅ |
| 7 | HUD2 | v6 `res-compact` retained + hero spacing | Top bar density | ✅ |
| 8 | ARM1 | `unit-sil-*`, `train-queue-strip` | Illustrated roster | ✅ |
| 9 | ARM2 | `expedition-panel` with silhouettes | Send troops UX | ✅ |
| 10 | RES1 | `village-lab-cta-slot` when !has_lab | Interior workshop slot | ✅ |
| 11 | RES2 | Research panel only in interior + has lab | No orphan chip in fields view | ✅ |
| 12 | MAP1 | `fog-v7` gradient, no emoji peek | Dark undiscovered tiles | ✅ |
| 13 | MAP2 | `tile-oasis`, `oasis-glyph`, legend | Bonus resource tiles | ✅ |
| 14 | MAP3 | `map-minimap` + player dot | Corner position hint | ✅ |
| 15 | MECH1 | `unit-gear-badges` on army cards | Gear roles visible | ✅ |
| 16 | MECH2 | `mafia-choice-art` illustrated cards | Right rail enhancement | ✅ |

**Rule:** implement → `run_dev_tests_v1` → mark ✅

---

## Deferred → v8 (after v7 structural parity shipped)

| ID | Task | Notes |
|----|------|-------|
| V8-W1 | **World map zoom** | Continent/region view (stub OK without backend) |
| V8-W2 | **Animated troop marches** | Map overlay sprites along travel paths |
| V8-W3 | **Illustrated building sprites per level** | Replace CSS silhouettes with level art |
| V8-W4 | **Hero equipment slots UI** | Inventory grid on hero portrait click |
| V8-W5 | **Kingdom/alliance territory borders** | Map polygon overlays from alliance data |
