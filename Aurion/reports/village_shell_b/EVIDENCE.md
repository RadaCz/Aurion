# VILLAGE VISUAL SHELL (GPR Commit B) — live evidence (2026-07-07)

Preview `aurion` (:8099, real stack), fresh guest, CS + EN. Verified via DOM/
inspect (the reliable path for play.html — the heavy-SVG village scene times out
the screenshot rasterizer, a documented project constraint: CLAUDE.md rule #8,
"verify with DOM snapshots/eval, not screenshots"). Every acceptance point below
is proven by a DOM assertion; scene PNGs could not be captured by the tool.

## P1/P2 — Individual field parcels (state grammar, no debug labels)
- 18 field parcels, **zero permanent text labels** (`field-slot-label` absent);
  each has a `.parcel-ground` earth plate and a hover/selected `.parcel-tip`.
- `data-state` per parcel: fresh guest = all `buildable`. After building
  crop_field slot 14:
  - slot 14 → `data-state="built"`, `data-lvl-band="1"`, badge **"L1"**
  - slot 13 (crop) → `data-state="buildable"`, band "0", badge **"+"**
  - `differ: true` — one upgraded crop field visibly differs from an unbuilt one.
- Building in progress → `data-state="building"` (gold pulsing ring) + on-parcel
  ETA (`parcel-eta`).
- Quest target: exactly **1** `.slot-quest-target` (first unbuilt slot of the type).
- Parcel tip (CS): "Dřevorubec č. 1 · +30/tick Dřevo · 25% na Dřevo" on hover only.

## P3 — Village center as a settlement
- Interior shows 5 named places with distinct states:
  HQ "Velitelství Lv1" (built), Sklad (buildable), Kasárna (**locked**),
  Hradba (buildable), Výzkumná laboratoř (lab preview).
- Locked barracks is honest: inspector "Vyžaduje: málo food (0/2)", CTA disabled.

## P4 — One clean inspector
- Field inspector (CS): title "Pole č. 1" · Lv 0 → 1 · desc "Každý tick produkuje
  jídlo." · impact "Dopad: Výsledek: +20 Jídlo/tick" · **one gold CTA** "Postavit
  Pole č. 1" · why-now demoted to `<details>`.
- No gear-link noise (`village-gear-flow-link` absent); no raw resources dump.
- Fixed a pre-existing raw leak: impact showed "+{n} food/tick" (duplicate
  `village.effectProd` key; `inspectorEffectHint` passed `{val}`+raw key) → now
  "+20 Jídlo/tick"; dead duplicate key removed from both locales.
- Locked building: CTA disabled with the requirement reason.

## P5 — Build queue felt in place
- Construction ETA renders on the building parcel (`parcel-eta`), not only the
  side dock; build queue dock stays compact.
- Field-label pseudo-CTA "POSTAVIT" removed → build CTAs now live in 2 places
  (taskmaster objective guide + parcel inspector), not three.

## P6 — Mobile
- 390×844: no horizontal overflow, all 18 slots fit, inspector = full-width
  bottom sheet (left 8 → right 382), parcels tappable.
- 360×800: no overflow, all 18 slots fit.

## Hygiene
- CS raw-key/placeholder sweep across fields + interior + inspector = **0 hits**.
- Console 0 errors; network 0 failed.
- 48 targeted tests pass; golden loop gate PASS.

## Screenshot note (honest)
`preview_screenshot` timed out on the village scene at desktop, 390 and 360
(heavy SVG; page stays fully responsive to `preview_eval`, so it is a rasterizer
timeout, not a hang). Per CLAUDE.md the canonical verification for play.html is
DOM/eval/inspect, used throughout above. The requested reports/village_shell_b/
PNGs could not be produced by the tool.
