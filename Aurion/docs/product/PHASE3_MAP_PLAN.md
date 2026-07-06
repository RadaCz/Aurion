# Phase 3 — Map as a strategic tool (IMPLEMENTED)

_Follows the P0 player-UI closure (commit 2cd817f). Goal: the map must read as a strategic
surface — distinct targets, one obvious recommended move, clean tile detail — not a flat grid
of coloured squares. No new game system; presentation + resilience only._

Work area (when implementation starts): `aurion_web/js/world.js`, `aurion_web/js/game_modal.js`,
`aurion_web/js/travel.js`, `aurion_web/play-scene.css`, `aurion_web/play-travian-ui.css`.
Do NOT touch `tick_runner.py` / `service.py` / backend.

## Problems to fix (from PLAYER_UI_AUDIT_V1 #5 + brief)
1. Flat grid — home / enemy / NPC camp / dungeon / oasis / fog have no distinct silhouette.
2. Recommended target not recognizable without reading text.
3. Tile detail can cover the bottom navigation.
4. Detail exposes internal codes (`npc_camp`, `SCOUT_SEND`, `unknown_risk`).
5. Resilience: refresh can blank the scene; no timeout/retry state.

## Plan (ordered, each verifiable via extended mobile-audit + screenshots)

### M1 — Resilience (do first; pure logic, low risk)
- Render the map from the last cached scan **immediately**; a refresh must never clear tiles
  to empty (draw cache, then reconcile).
- After ~8s with no data → explicit **retry / error** state (button), not an endless spinner.
- Audit: no infinite spinner; scene tile count > 0 within 8s or a visible retry control.

### M2 — Legible target silhouettes
- One clear icon/silhouette per type: **home**, **enemy village**, **NPC camp**, **dungeon**,
  **oasis/resource**, **fog/unknown**. Distinct shape + colour, readable at tile size on 360px.
- Calm ordinary terrain (low-contrast); significant targets pop (contrast/glow).
- Audit: each type has a distinct marker class; contrast check ordinary vs target.

### M3 — One recommended target
- Exactly one map tile carries a `map-recommended` marker (gold ring/pulse), recognizable
  without reading — mirrors the fields `slot-quest-target` pattern (one, deterministic).
- Audit: exactly one recommended map marker.

### M4 — Tile detail sheet (human, not covering nav)
- Detail is a bottom sheet that sits **above** `#aurionDock` (never overlaps nav; reuse the
  P0 measurement pattern: detail↔nav overlap = 0).
- Content: **distance, travel time, risk, expected loot, one primary action** — plain words.
- Strip internal codes: `npc_camp`→"Raider camp", `SCOUT_SEND`→"Scout", `unknown_risk`→
  "Unknown — scout first". No raw ids/enums in the UI.
- Audit: detail sheet ↔ nav overlap = 0; no internal-code strings present in the detail DOM.

### M5 — Extend the browser audit for the map
Add a `--map-audit` (same file, opt-in) capturing Map at 1280×900 / 390×844 / 360×800 and
asserting: overflowX=0, no infinite spinner, ≥1 rendered target marker, exactly 1 recommended,
tile-detail↔nav overlap=0, no internal-code text in detail, no console/page errors →
`MAP_UI_AUDIT_PASS/FAIL` with nonzero exit on FAIL.

## Definition of done (Phase 3)
- Map draws instantly from cache; refresh never blanks it; 8s → retry/error.
- Target types are visually distinguishable without reading.
- Exactly one obvious recommended move.
- Tile detail is human (distance/time/risk/loot/one action), never covers nav, no codes.
- `MAP_UI_AUDIT_PASS` + `OPEN_BETA_BROWSER_PASS` + 6 clean map screenshots on manual review.

## Implemented — results (M1–M16)

Shipped in `aurion_web/js/world.js`, `aurion_web/js/app.js`, `aurion_web/play-travian-ui.css`,
`tools/open_beta_browser_gate_v1.py`. Backend / version / economy / assets untouched.

- **M1–M6** — resilience (cache-first paint, 8s retry state), per-type markers, one recommended
  target (gold), human tile-detail bottom sheet (no internal codes, never covers nav), and the
  opt-in `--map-audit` gate (`MAP_UI_AUDIT_PASS/FAIL`, nonzero exit on FAIL).
- **M7** — village taskmaster / idle queue / marches edge panel hidden on Map/Army/Reports
  (`body.game-scene-*` hook); restored on return to Village. Audit: `taskCardVisible=false`.
- **M8** — full grid visible: mobile ≤720 → **radius 3 (7×7)**, ≤900→4, ≤1024→5, desktop 6;
  columns `repeat(n,minmax(0,1fr))`; square grid sized to the shorter available dimension.
  Audit: `tilesOutsideMapViewport=0`, `tilesClippedByViewport=0` on all viewports.
- **M9** — mobile filter chips = full-width horizontally-scrollable strip (edge fade, stable
  height); the strip scrolls, the page does not. Audit: `filterStripInView`, `chipClip=0`.
- **M10** — exactly one gold tile (the recommended). Home = cool teal "you are here" ring;
  deck candidates de-golded; hover no longer mimics gold. Audit: `goldTileCount=1`.
- **M11** — HTML/SVG marker silhouettes (home+flag, enemy+shield, tent camp, stone-arch
  dungeon, tree/spring oasis) ≥30px. Audit: `minSignificantMarkerPx≥28`.
- **M12** — removed the dead band above the grid (grid starts under the bars).
- **M13** — tile-detail sheet `position:fixed`, anchored on nav (gap ≤4px), max 45vh, internal
  scroll only, "More actions" reachable. Audit: `sheetNavGap≈0`, `lastSheetActionVisible`.
- **M14** — `--map-audit` extended with FAIL conditions for all of the above.
- **M15** — desktop map centered across the full scene width (the WRAP is the square and is
  centered so the grid + march-lines overlay stay aligned; no dead right half, no fixed margin).
  Audit: `gridCenterOffsetPx` (desktop ≤1px, mobile 0; FAIL if >12).
- **M16** — newly added CSS lines normalised to LF so `git diff --check` is clean.

Verification: `MAP_UI_AUDIT_PASS` (9 views) + `MOBILE_UI_AUDIT_PASS` (10) + `OPEN_BETA_BROWSER_PASS`;
57 targeted map/UI tests green; manual review of the 3 desktop + 6 mobile screenshots.
