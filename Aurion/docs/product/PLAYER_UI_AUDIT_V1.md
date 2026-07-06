# Player UI Audit v1

_Method: real Playwright screenshots (1280×900 + 390×844) of a fresh game on :8099 + owner's screenshots + DOM/a11y inspection. (The Preview MCP screenshot tool times out on this heavy page; Playwright works, so audit uses Playwright.) Judged by the player's eye, not test count._

## Per-view findings

### First run / Village — Fields (the default landing)
Primary action: build the recommended field / farm.
- **Reads as a technical node-graph, not a village.** ~18 near-identical dark rounded "build" cards arranged in a lopsided ring — literally "18 form buttons".
- **Off-center + wasted space:** cards cluster to the upper-left; the whole bottom-right is empty green. Unbalanced, feels broken at both sizes.
- **No visual difference between field types** (wood/clay/iron/food look the same) — you can't read the village at a glance.
- **Built fields don't visually grow** by level (a Lv1 field looks like an empty plot).
- **Two competing CTAs:** the right "CURRENT TASK" panel + a gold "Build Farm" button + the tile cards all shout at once.
- Backdrop is a flat green gradient — bland, no sense of place.

### Village — Center (interior)
- Sparse: a few buildings on a large empty platform; doesn't feel like a growing settlement.
- (Forcing the interior view on a village-less/first-run state throws `t is not a function` in `renderVillageGateButton` — a real render bug in that edge state.)

### Navigation locked during onboarding
- During the first task the bottom nav (Map/Army/Reports) does not switch views — every tab stayed on the village. A new player who taps "Map" sees nothing happen = feels broken.

### Map
- Now populated with camps/dungeons (good, recent fix) but it's a flat grid of colored squares; home/enemy/NPC/dungeon/oasis/fog do not have distinct silhouettes; the recommended target isn't readable without clicking.

### Army (locked & unlocked)
- Functional but form-like: "Train +1 / +5" buttons, a numeric stepper. Locked state doesn't sell the single next step; unit selection is a form, not a comfortable picker.

### Reports
- Raid results show but mix the human outcome with technical proof; no clear "result first, proof collapsible".

### Quest modal ("First day")
- Decent (titles + reward chips + progress) but it's another surface competing with the on-screen CURRENT TASK panel — duplicate guidance.

### Market / Alliance / Season
- Meta systems reachable from turn 1 though they're not needed yet — noise for a new player; several are thin/half-finished (should be context-unlocked, not shown up front).

## Screenshot-verified views
Verified via `tools/open_beta_browser_gate_v1 --mobile-audit` (real Playwright, measured +
visually read): Village **Fields** and **Interior** at **1280×900**, **390×844**, **360×800** —
`reports/open_beta/{desk,mob,mob360}_village_{fields,interior}.png` (6 shots). The audit now
has real FAIL conditions and returns **MOBILE_UI_AUDIT_PASS/FAIL** (nonzero exit on FAIL) —
current run: **PASS** on all 6. Map/Army/Reports/Quests: not re-screenshotted this pass
(described from prior shots/DOM — treat as unverified here).

## P0 sub-status (mobile village)
| Item | Status | Evidence |
|---|---|---|
| P0.1 resource HUD (390 + 360) | **DONE** | 4 pills share the row (flex), all fit; pillsOutside=0, pillOverlaps=0, hud↔scene=0 |
| P0.2 compact taskmaster | **DONE** | collapsed = kicker+title+one CTA+expand toggle; task-card↔nav=0, ↔toggle=0, ↔slots=0 |
| P0.3 one recommended field | **DONE** | exactly 1 `.slot-quest-target`; unbuilt non-recommended plots hide their card until tap/select |
| P0.4 interior centred | **DONE** | HQ + ring on `calc(50%+offset)`; decorative ring/paths faint; no giant circle, no black area |
| P0.5 level growth single-layer | **DONE (code)** | scales only `.field-art-asset`, max 1.2; visual growth needs a multi-level state to eyeball |
| P0.6 audit can fail | **DONE** | verified: forced state → MOBILE_UI_AUDIT_FAIL + exit 1; clean state → PASS + exit 0 |
| P0.7.1 resource values readable | **DONE** | icon + number for all 4; resValues width≥20, inView, non-empty on 390 + 360 |
| P0.7.2 no idle queue / marches on mobile | **DONE** | `.build-queue-idle` + `#activityRail` hidden on mobile; idleBuildQueueVisible=0 |
| P0.7.3 nav one row (360) | **DONE** | navRowSpread≤4, nav inside viewport; tabs flex:1 share, icon+short label |
| P0.7.4 interior taskmaster not empty | **DONE** | edge panel not a scroll container on mobile (scrollTop=0); title+CTA visible, inside .task-card |
| P0.7.5 desktop interior contrast | **DONE** | HQ dominant, build slots outlined + labelled; decoration stays faint |
| P0.7.6 audit stricter fails | **DONE** | fails on invisible value / multi-row nav / mobile idle queue / empty taskmaster / edgePanel scroll / content outside card |

## Top 10 problems — status

| # | Problem | Status | Note |
|---|---|---|---|
| 1 | Fields view = 18 identical buttons, off-center, half screen empty | **DONE** | centered ring; desk+mobile verified: overflowX=0, 0 slots outside viewport, panel↔ring overlap=0 |
| 2 | No visual hierarchy in fields (type/recommended/level) | **PARTIAL** | calm empty plots, spotlight recommended, colour by resource, size-grows-by-level scaffold done; full per-level asset families are the owner's in-progress art (not overwritten) |
| 3 | Nav locked during onboarding | **NOT REPRODUCED** | the existing browser gate clicks the village tab and waits for `S.tab==='village'` and PASSES; my earlier claim came from a forced state, not the real flow |
| 4 | No single dominant CTA | **DONE** | measured exactly 1 dominant gold CTA (`taskmaster-cta`) on all four views |
| 5 | Map is a flat grid, targets lack silhouettes | **OPEN** | Phase 3 |
| 6 | Village center feels empty | **OPEN** | |
| 7 | Cost/tech noise on tiles | **DONE** | cost now hover/select only + in inspector |
| 8 | Reports mix outcome with technical proof | **OPEN** | Phase 4 |
| 9 | Meta systems shown from turn 1 | **OPEN** | Phase 5 |
| 10 | `renderVillageGateButton` render error | **NOT REPRODUCED** | only occurs when a screenshot script force-calls the interior view on a village-less state; not seen in the real player flow / gate |

#1 is DONE (desktop AND mobile verified). #2 is PARTIAL (hierarchy in, full asset growth pending owner assets). #4 is DONE (one dominant CTA).

**P0 overall: DONE (owner-approved).** The geometric audit passed on bounding rects, but a manual
review of the real screenshots found 3 regressions it could not catch (bounding-rect ≠ true
visibility): (1) mobile Interior taskmaster title/CTA not actually visible after a Fields→Interior
switch (occluded/black area); (2) empty Marches panel still visible on mobile; (3) at 360×800 the
4th resource value collides with the bell/profile controls. All three fixed under P0.8 — audit now
uses `elementFromPoint()` for real visibility + real toggle clicks + a state-switch screenshot
sequence; all 10 views PASS and the owner visually approved.

**P0.8 follow-up (regressions the geometric audit missed) — fixed + owner-approved:**
- P0.8.1 mobile layout is now a **flex column** (scene fills; taskmaster in normal flow below) —
  removes the fixed-vh black gap and the stale-scroll blanking; title/CTA truly visible (elementFromPoint)
  through the full Fields→Interior→Fields→Interior sequence.
- P0.8.2 whole `#marchesDock`/idle build queue hidden on mobile (0 visible height); active list still shows.
- P0.8.3 HUD is a `grid (minmax(0,1fr) auto)`: resources own the left column, bell/profile the right —
  no resource↔bell/profile collision; 4 values truly visible at 390 + 360.
- P0.8.5 `idle_marches_visible` fails on mobile only (desktop keeps idle marches).
- P0.8.6 Fields/Village toggle relocated into flow between scene and taskmaster; truly visible, not
  overlapped, and **clicked for real** in the audit (S.villageView flips) both directions, repeatedly.
- Audit upgraded: elementFromPoint true-visibility, real toggle clicks, and a state-switch screenshot
  sequence (`*_return`). `MOBILE_UI_AUDIT_PASS` on all 10 views (desk + 390 + 360, incl. returns),
  and it still fails hard (exit 1) on any regression. `OPEN_BETA_BROWSER_PASS`; targeted UI tests green.
- **P0 = DONE** (owner visually approved 2026-07; `git diff --check` clean; follow-up commit made).

Not part of P0 (tracked separately): #2 full per-level asset **silhouettes** stays PARTIAL —
Phase 2 art (owner's in-progress SVGs, not overwritten); #5/#6/#8/#9 remain OPEN for later phases.
