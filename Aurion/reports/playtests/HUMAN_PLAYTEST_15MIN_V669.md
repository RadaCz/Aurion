# Human Playtest — 15 min + day-2 hook (v669)

**Cíl:** ověřit golden loop a GDD P0–P2 UI u 3–5 lidí. **Ne** ladit kód během session.

## Příprava (5 min) ✅

```powershell
cd Aurion
.\AURION.cmd verify
python -m tools.manual_playtest_packet_v1
# otevři reports/manual_playtest_packet/manual_playtest_notes.html
```

Spusť server, otevři `/play.html` v čistém okně (anonymní profil). Volitelně `/` → onboard funnel (`?onboard=1`).

## Golden loop — očekávaný flow (15 min)

| Krok | Kde | Co hráč dělá | Pass kritérium |
|------|-----|--------------|----------------|
| 1 **Onboard** | `/` nebo `?onboard=1` | Vybere Game, projde funnel | Dorazí na `/play.html`, guest session start |
| 2 **Play boot** | play.html | Auto-start guest | HUD tick + resources, bez console error |
| 3 **Build** | Village tab | Postaví barracks (coach/flow CTA) | Build feedback + queue viditelná |
| 4 **Army** | Army tab | Natrénuje squad, vybere squad | Gear chips + hero sekce + spell count |
| 5 **Map** | Map tab | Scout → intel → raid target | Map grid, march chips, faction badge v hlavičce |
| 6 **Raid** | Map / Reports | Útok na NPC / report | Victory overlay nebo report v feedu |

## Checklist — v4 surfaces (2026-06-28)

| # | Surface | Pass kritérium |
|---|---------|----------------|
| G | **Research panel** | Village: tech catalog + active queue tick ETA |
| H | **Blueprint panel** | Army: shard count + salvage/craft chips |
| I | **Mafia branches** | Attention rail `mafia-branch-section` — shadow ops extort/sabotage/infiltrate |
| J | **Squad gear roles** | Expedition panel shows reaver/phalanx badges when gear owned |
| K | **Hero progress** | Dormant shows awaken hint; awakened shows XP/spell path |

## Checklist — v5 surfaces (2026-06-28)

| # | Surface | Pass kritérium |
|---|---------|----------------|
| L | **Research graph** | Village: `research-tree-graph` columns + prereq chips on locked nodes |
| M | **Mafia launch** | Attention rail `mafia-branch-launch` click → shadow op queued (HQ + rival target) |
| N | **Map biomes** | Map tiles show terrain variety (`biome-var-*`, not flat green) |
| O | **Hero spell progress** | Army: `hero-spell-progress` dots + XP bar label post-awaken |

## Checklist — v6 presentation (2026-06-28)

| # | Surface | Pass kritérium |
|---|---------|----------------|
| P | **Village depth** | Isometric rings visible; HQ larger (`isoHq`); labels on hover only |
| Q | **Research UX** | `research-tree-rows` + progress bar; chip opens panel (no „brzy“ when tree exists) |
| R | **Map readability** | `tile-bordered`, `enemy-shield` on rivals, scout/raid hint on recommended tile |
| S | **HUD compact** | Top bar `res-compact` pills with storage fill + production arrow |
| T | **Slim rails** | `rail-slim` side panels; mafia `mafia-choice-card` with icons; hero `hero-awaken-banner` |

## Checklist — v7 Travian 4-view parity (2026-06-28)

| # | Surface | Pass kritérium |
|---|---------|----------------|
| U | **Village split** | `village-view-toggle`: **Pole/Fields** vs **Vesnice/Village** — not one mixed diamond |
| V | **Fields ring** | 18 `field-slot-*` in circle; resource icon + level on each |
| W | **Interior view** | `village-interior-ring`, walls, SVG paths; HQ center; lab CTA slot when no lab |
| X | **Map coords** | Hover tile shows `x\|y`; side panel Travian pipe format |
| Y | **Map iso + minimap** | `mapgrid-iso` skew, coordinate rulers, `map-minimap` player dot |
| Z | **Army visual** | `unit-sil-*` silhouettes, `train-queue-strip`, `expedition-panel` |
| AA | **Hero HUD** | Top bar `hero-portrait-hud` (dormant 💤 / awake); click → Army |

## Checklist — v8 world-class game feel (2026-06-28)

| # | Surface | Pass kritérium |
|---|---------|----------------|
| AB | **Fields art** | **Beats Travian wireframe:** 18 illustrated `field-art` slots (wood/clay/iron/crop SVG), not abstract circles |
| AC | **Landscape** | `landscape-backdrop`: sky band + hill silhouettes + grass gradient — no flat dark void |
| AD | **Field feel** | Hover: scale + glow + `field-tooltip` production rate |
| AE | **Village gate** | Center `village-gate-enter` → switches to interior (Travian enter-village pattern) |
| AF | **Interior art** | `interior-platform` + tower corners; building SVG silhouettes; cobble paths; scaffold on build |
| AG | **Map polish** | Terrain textures + water shimmer; `village-cluster-mini` markers; tile hover elevation |
| AH | **Ornate HUD** | `res-ornate` resource pills; `tabs-stone`; gold hero portrait rings |

## Checklist — v8b layout + onboarding (2026-06-28)

| # | Surface | Pass kritérium |
|---|---------|----------------|
| AI | **Game shell** | `rail-collapse-default`: icon-strip rails; center canvas ~70%+ width at 1280px |
| AJ | **Travian nav** | `game-nav-bar`: tabs under resource HUD; `#view` full-height canvas (not nested card) |
| AK | **Inspector** | Right `inspector-panel`: single context (building / map tile / quest) — not 3 stacked widgets |
| AL | **Floating toggle** | `view-toggle-pill` over village landscape (Fields ↔ Interior) |
| AM | **Onboard overlay** | First visit or `?onboard=1`: `onboard-overlay` steps `onboard-step-1` … `onboard-step-5` |
| AN | **First day HUD** | `first-day-checklist` shows 2/N quests collapsed in nav bar |
| AO | **Empty CTAs** | `build-queue-empty`, `reports-empty`, `army-locked-empty` — illustrated + gold button |

## Checklist — nové UI (GDD P0–P2)

| # | Surface | Pass kritérium |
|---|---------|----------------|
| A | **Faction badge** | HUD pill + village chip + map tab chip (frakce + economy tooltip) |
| B | **Gear chips** | Army tab: role labels (reaver/phalanx) nebo „gear equipped“ |
| C | **Hero spells** | Army tab: spell count chip + read-only spell list |
| D | **Mafia rail** | Attention rail `mafia-rail-section` pokud `mafia_surface.active_ops` |
| E | **Flow rail** | Jedna primární enabled akce (žádné konkurenční yellow CTA) |
| F | **Studio continue** | Po play: `/studio/` ukáže „Continue as guest_XXXXX“ (localStorage nebo cookie) |

## Měření — prvních 15 minut

| # | Otázka | Pass kritérium |
|---|--------|----------------|
| 1 | Vidím rank/rival do 60 s? | social strip nebo headline s pozicí |
| 2 | Vím co kliknout dál bez debug textu? | Situation panel / flow rail má enabled akci |
| 3 | První boj + report? | victory overlay nebo report v feedu |
| 4 | Act badge dává smysl? | Act I → II během session |
| 5 | Frakce je vidět? | badge na HUD / village / map |
| 6 | Chci se vrátit zítra? | daily/retention strip viditelný před logoutem |

## Po session (10 min)

1. Vyplň `manual_playtest_answers_template.json`
2. Triage: `python -m tools.human_playtest_triage_v1 --answers reports/manual_playtest_packet/manual_playtest_answers_template.json`
3. P0 = blokátor startu / neviditelný next step → issue hned

## Automatické důkazy (před human run)

```powershell
python -m tools.dao_season_buff_loop_gate_v1
python -m tools.content_arc_autoplayer_v1 --steps 200
python -m tools.social_surface_gate_v1
python -m tools.run_dev_tests_v1
```

Všechny gate mají `verdict` končící na `_PASS`.

## Co teď neřešit

- P2E / wallet / tokeny (scope freeze)
- Studio SaaS happy path (jen continue chip)
- n8n orchestrace
- Full auth cookie bridge (8.5 stub only)

## Factory soul — druhá vlna (až hra projde human gate)

Jeden order lifecycle: order → backlog → artifact → receipt. Viz `docs/ARCHITECTURE_ONE_PAGER.md`.
