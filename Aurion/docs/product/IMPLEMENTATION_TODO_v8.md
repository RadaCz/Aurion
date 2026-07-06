# Implementation TODO v8 — World-class game feel (2026-06-28)

> **Playtest gap:** v7 structural Travian parity shipped but UI still looked like abstract circles on dark void — not competitive with Travian Kingdoms.  
> **Prior:** [v7](IMPLEMENTATION_TODO_v7.md) ✅ Travian 4-view parity.

## Priority matrix (impact vs cost)

| P | ID | Task | Impact | Cost | Status |
|---|-----|------|--------|------|--------|
| P0 | GF1 | Illustrated field slots — inline SVG per type + level badge | Critical | Med | ✅ |
| P0 | GF2 | Landscape backdrop — sky, hills, grass, vignette | Critical | Med | ✅ |
| P0 | GF3 | Field hover: scale + glow + production tooltip | Critical | Low | ✅ |
| P0 | GF4 | Center village gate → switches to interior view | Critical | Low | ✅ |
| P0 | GI1 | Stone/parchment platform + wall ring + tower corners | Critical | Med | ✅ |
| P0 | GI2 | Building slots as illustrated SVG silhouettes | Critical | Med | ✅ |
| P0 | GI3 | Construction scaffold overlay on building-in-progress | High | Low | ✅ |
| P0 | GI4 | Cobblestone path texture between interior slots | High | Low | ✅ |
| P1 | GM1 | Tile art — grass texture, forest canopy, mountain rock, water shimmer | High | Med | ✅ |
| P1 | GM2 | Village markers as mini illustrated clusters | High | Low | ✅ |
| P1 | GM3 | Smooth pan feel + tile hover elevation shadow | Med | Low | ✅ |
| P1 | GH1 | Premium resource bar — ornate pill + SVG resource icons | High | Med | ✅ |
| P1 | GH2 | Tab bar as stone/carved buttons with active glow | Med | Low | ✅ |
| P1 | GH3 | Hero portrait ornate frame (gold ring, level ring) | Med | Low | ✅ |
| P2 | GA1 | Unit cards parchment style with unit illustration | Med | Low | ✅ |
| P2 | GA2 | Side rails scroll/parchment panels | Med | Low | ✅ |
| P2 | GP1 | CSS transitions on fields↔interior view switch | Med | Low | ✅ |
| P2 | GP2 | Ambient particle motes + subtle grass sway (CSS only) | Low | Low | ✅ |
| P2 | GP3 | Typography — system serif headers for titles | Low | Low | ✅ |
| P2 | TEST1 | `tests/test_implementation_todo_v8.py` static contracts | Low | Low | ✅ |
| P2 | DOC1 | ROADMAP + CURRENT_SCOPE → v8 | Low | Low | ✅ |
| P2 | PT1 | Playtest visual criteria "beats Travian fields screenshot" | Low | Low | ✅ |

## VILLAGE FIELDS (P0)

| # | ID | Done when | Status |
|---|-----|-----------|--------|
| 1 | GF1 | `.field-art`, `.field-art-lumberyard` … crop_field SVG + `.field-lv-badge` | ✅ |
| 2 | GF2 | `.landscape-backdrop`, `.landscape-sky`, `.landscape-hills`, `.landscape-grass`, `.landscape-vignette` | ✅ |
| 3 | GF3 | `.field-ring-slot:hover`, `.field-tooltip`, `data-prod-rate` | ✅ |
| 4 | GF4 | `[data-testid="village-gate-enter"]` → `setVillageView("interior")` | ✅ |

## VILLAGE INTERIOR (P0)

| # | ID | Done when | Status |
|---|-----|-----------|--------|
| 5 | GI1 | `.interior-platform`, `.interior-tower-*`, enhanced `.interior-walls` | ✅ |
| 6 | GI2 | `.interior-building-art`, per-building SVG silhouettes | ✅ |
| 7 | GI3 | `.scaffold-overlay` on `.under-construction` | ✅ |
| 8 | GI4 | `#cobble-pattern` in interior paths SVG | ✅ |

## MAP + HUD (P1)

| # | ID | Done when | Status |
|---|-----|-----------|--------|
| 9 | GM1 | `.terrain-texture-*`, `.water-shimmer` animation | ✅ |
| 10 | GM2 | `.village-cluster-mini` illustrated home/enemy glyphs | ✅ |
| 11 | GM3 | `.mapgrid-pan`, `.tile-elevate:hover` | ✅ |
| 12 | GH1 | `.res-ornate`, `.res-ic-wood` … food SVG frames | ✅ |
| 13 | GH2 | `.tabs-stone .tab` carved stone styling | ✅ |
| 14 | GH3 | `.hero-portrait-hud` gold ornate ring enhanced | ✅ |

## POLISH + TESTS (P2)

| # | ID | Done when | Status |
|---|-----|-----------|--------|
| 15 | GA1 | `.army-card-parchment` on unit cards | ✅ |
| 16 | GA2 | `.parchment-rail` on activity/attention rails | ✅ |
| 17 | GP1 | `@keyframes viewFadeIn`, `.travian-stage` transition | ✅ |
| 18 | GP2 | `.ambient-motes`, `.landscape-grass` sway | ✅ |
| 19 | GP3 | `.typo-premium` serif panel titles | ✅ |
| 20 | TEST1 | pytest v8 contracts green | ✅ |
| 21 | DOC1 | ROADMAP 3.11 + CURRENT_SCOPE v8 pointer | ✅ |
| 22 | PT1 | Playtest row: fields view beats Travian wireframe | ✅ |

**Rule:** implement → `run_dev_tests_v1` → mark ✅

---

## Playable beta gate (friend handoff)

| ID | Task | Status |
|----|------|--------|
| PB1 | `docs/product/PLAYABLE_BETA_GATE.md` P1–P7 criteria | ✅ |
| PB2 | 5-step spotlight tour (`onboard_play.js`) first visit + `?onboard=1` | ✅ |
| PB3 | `play_launcher_v1` → `play.html?onboard=1` | ✅ |
| PB4 | `reports/playtests/GIVE_TO_FRIENDS.md` one-page tester brief | ✅ |
| PB5 | Collapsible side rails + game shell focus | ✅ |
| PB6 | `tests/test_playable_beta_gate_v1.py` in dev lane | ✅ |

Source of truth: [PLAYABLE_BETA_GATE.md](PLAYABLE_BETA_GATE.md)

---

## v8b — Layout + onboarding (2026-06-28)

> **Playtest gap:** v8 game-feel shipped but shell still felt like a web dashboard — side rails ate canvas, onboarding scattered.  
> **Goal:** Travian Kingdoms parity on **structure** + **first 5 minutes**.

| P | ID | Task | Status |
|---|-----|------|--------|
| P0 | LAY1 | Game shell — 70–75% center canvas, icon-strip rails default collapsed | ✅ |
| P0 | LAY2 | Travian nav — tabs under resource HUD, full-width canvas | ✅ |
| P0 | LAY3 | 1280px — rails max 18%, center min 64% | ✅ |
| P0 | LAY4 | Unified Inspector panel (building / tile / quest context) | ✅ |
| P0 | LAY5 | Dedupe season/loot — single season HUD pill | ✅ |
| P0 | LAY6 | Fields/Village floating pill over landscape | ✅ |
| P0 | ONB1 | First-run overlay `aurion_onboard_step` + `onboard-step-N` testids | ✅ |
| P0 | ONB2 | onboard.html → play.html?onboard=1 funnel sync | ✅ |
| P0 | ONB3 | Collapsible First day checklist in HUD (2/N visible) | ✅ |
| P0 | ONB4 | Illustrated empty states + big CTA (queue, reports, army locked) | ✅ |
| P0 | ONB5 | i18n EN/CS for all onboard + empty strings | ✅ |
| P1 | TEST2 | `tests/test_implementation_todo_v8b_layout_onboard.py` | ✅ |
| P1 | DOC2 | CURRENT_SCOPE + playtest onboarding rows | ✅ |

**Rule:** implement → `run_dev_tests_v1` → mark ✅

---

## Deferred → v9 (after v8b layout + onboard ships)

| ID | Task | Notes |
|----|------|-------|
| V9-W1 | **World map zoom** | Continent/region view (stub OK without backend) |
| V9-W2 | **Animated troop marches** | Map overlay sprites along travel paths |
| V9-W3 | **Level-up building sprite swaps** | Per-level art beyond L1/L3/L5 buckets |
| V9-W4 | **Hero equipment drag-drop** | Inventory grid on hero portrait click |
| V9-W5 | **Sound hooks** | Ambient loop + build/train SFX stubs (no CDN assets) |
