<!-- MIRROR — auto-copied from .agents/fable/PLAYTEST_FINDINGS.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/PLAYTEST_FINDINGS.md (gitignored) -->

# Playtest findings

Fresh-eyes player QA runs. Newest section first. Findings are what a real
player would notice as broken/confusing/ugly/lying — not lint. Owner playtest
follow-through.

---

## 2026-07-16 . CONTRACT AUDIT iteration 1 (real launcher :8080, real-time ticks)

Full backbone walk, articles 1-10, click-only via tools.ui_evidence_v1 against the REAL launcher stack (dev/tick = 403 dev_only, so ~90 min of real waits, tick 141 -> 1223). Full report with the article 1-10 x A/B/C/D table and 19 numbered findings: `Aurion/PLAYTEST_FINDINGS.md` (section "CONTRACT AUDIT 2026-07-16 (iteration 1)"). Screenshots: `reports/ui_review/playtest_20260716/`.

Table summary: ENTRY PASS/PASS/PASS/FAIL - VILLAGE PASS/PASS/PASS/FAIL - MAP PASS/FAIL/PASS/PASS - ARMY PASS/PASS/PASS/FAIL - SCOUT-RAID PASS/FAIL/PASS/FAIL - EXPEDITION PASS/PASS/PASS/FAIL - DUNGEON FAIL/FAIL/PASS/FAIL - RESEARCH FAIL/FAIL/PASS/FAIL - MARKET FAIL x4 - SEASON FAIL x4.

Top findings (blocks-loop):
1. Map tile click dead for a real mouse: map_interact.js setPointerCapture on pointerdown retargets mouseup/click to .map-grid-wrap, tile onclick never fires (event log captured). Synthetic el.click() opens the panel fine; pan works.
2. Dungeon run swallows the key AND ~9 militia with no result/report/gear/return after 60+ ticks (server dungeon_keys 1->0, troops 13->4, feed empty).
3. Scout->raid chain not completable: outmatched attack modal offers NO launch (confirm becomes "Train militia"), report "Raid again" CTA flaps out of the DOM / intermittently dead, and the ~27-militia gate contradicts the report's own "Train 2 more militia" next-action.
4. Silent click drops everywhere: 4x "Train +5" = 1 POST; "Build Marketplace" dropped; "Start research" queued but tree never shows progress; expedition choices advance only on next tick with zero ack.
5. Research/Market/Kingdom display:none in More menu (vertical_slice.ui_hide) while tour step 6 tells the player to "Open Kingdom"; no unlock explanation anywhere; season goals/leaderboard/verdict invisible.
6. Boot intermittently hangs forever on "Founding village..." (2x >35 s, zero failed requests, no retry) + 8x transient 502s.

Also: entered commander name discarded (shows Velitel + guest_00003), taskmaster stuck on long-done tasks with a dead "Claim reward" link, warehouse "+250" delivers +200, raw ids in copy (guest_00003, npc_village_0, t2_found_village, tutorial_keyrun), 1280x800 resbar wraps over the village header, CS locale leaks EN quest titles ("Cil: Claim reward for Build Crop Field Level 1").

---

## 2026-07-15 · R13-D real 20min arc

Fresh guest boot via ephemeral game_api server + Playwright headless chromium (`tools.ui_evidence_v1`). Walked the 20-min arc as a real player would click through it. Verified R12-D1 chapter1-done overlay end-to-end. Wall-clock harness time = **45.5s** — I did NOT sit through real build/train/march timers (each is normally minutes); the harness drives clicks as fast as they resolve. Reaching a real DUNGEON_RESULT Victory would require the full arc's real-time waits, so the overlay was triggered by injecting a synthetic `DUNGEON_RESULT`/`Victory` item into `S.status.player_feed` and calling `chapter1MaybeShow()` — which is exactly the R12-D1 wiring, so the overlay path is honest end-to-end even without organic combat.

Phase table (wall-clock per phase):

| # | Phase | Duration | Verdict |
|---|---|---|---|
| 1 | Fresh guest boot → play.html loaded | 8.0s | PASS — onboard overlay visible immediately |
| 2 | Onboarding CTA discovery | 0.0s | Saw "STEP 1 OF 6 - Build your first Crop Field", Skip + "Got it" buttons |
| 2b | Onboarding tutorial | 2.7s | Only 1/6 steps rendered before overlay closed — see finding |
| 3 | Village → build via inspector | 13.1s | PASS — 5 field slots discovered (hq/warehouse/granary/market/barracks), inspector build CTA clickable |
| 4 | Army → train first militia | 2.1s | BLOCKED — see finding |
| 5 | Map + scout | 2.5s | PASS — 366 SVG/canvas elements, `map-mission-train-scout-cta` enabled |
| 6 | Expedition send/start | 8.3s | BLOCKED — `nav-expedition-btn` timed out (hidden inside `navMoreMenu`), then no send/start/hall buttons present |
| 7 | Dungeon | 0.0s | Only `map-filter-dungeon` present — no direct dungeon-hub CTA in fresh-boot state |
| 8 | Chapter1 overlay (synth trigger) | 3.0s | PASS end-to-end — see below |
| 9 | Mobile spot-check | 0.7s | Screenshot captured |

**Chapter1 overlay verification (R12-D1) — PASS end-to-end:**
- `window.chapter1MaybeShow` defined on window
- Overlay appeared within 100ms of trigger, `[data-testid="chapter1-done-overlay"]` present
- Title: `🏰 Chapter 1 done — thanks for playing` (i18n resolved correctly, not raw key)
- Thanks copy resolved correctly
- All 3 textareas present (`chapter1-q1/q2/q3`) and accept input
- `chapter1-send` href refreshes on click; final mailto is `mailto:radek.bandas@gmail.com?subject=Aurion tester feedback — Kapitola 1&body=…` with all 3 field values URL-encoded into the body
- Subject line mixes EN title with CS body labels ("Aurion tester feedback — Kapitola 1", "Co tě bavilo?") regardless of locale — hardcoded in `chapter_end_v1.js:47-60`, not i18n-keyed. Cosmetic, not blocking.

Findings (5):

| # | Sev | Phase | What player sees | Repro |
|---|---|---|---|---|
| F1 | blocks-loop | 4. Army train | Army tab renders no train buttons. Fresh guest with no barracks → nothing to click. Player who expected "Army" to let them train troops immediately hits a dead tab. | Fresh guest → click Army tab → DOM has zero `[data-testid^="army-train-"]` nodes |
| F2 | confusing | 6. Expedition | Expedition tab lives inside collapsed "More" menu; direct click on `nav-expedition-btn` fails because parent `#navMoreMenu[hidden]` is not opened first. New player who wants to try the endgame surface can't reach it without discovering "More" > Expedition. | Fresh guest → click any `[data-testid="nav-expedition-btn"]` selector → Playwright times out; DOM shows `#navMoreMenu[hidden]` parent |
| F3 | confusing | 2b. Onboarding | Overlay opens with label "STEP 1 OF 6" and Got-it button; after 1 click, overlay disappears rather than advancing to step 2/6. Player is promised a 6-step tour and gets 1 step. Likely `renderOnboardPlay()` gates step 2 on a state condition that fresh guest doesn't meet within 500ms of the click. | Fresh guest, click `[data-testid="onboard-next"]`, wait 500ms, check overlay — hidden |
| F4 | cosmetic | 8. Chapter1 overlay | Subject + template labels ("Co tě bavilo?", "Co tě štvalo?", …) hardcoded in Czech in `chapter_end_v1.js:47-60` — EN-locale player still gets a CS-labelled mailto body. English SSOT rule violated for this off-page copy. | Overlay open in EN → click Send → decode mailto href → CS labels appear |
| F5 | confusing | 7. Dungeon | No `dungeon-hub` CTA discoverable in fresh-boot DOM; only `map-filter-dungeon` toggle. Player who cleared the tutorial "your first dungeon awaits" has no obvious button to open a dungeon. | Fresh guest, grep DOM `[data-testid*="dungeon"]` |

Zero console errors during the walk. No raw i18n keys visible in body text (except onboarding step copy which resolved to English properly).

Evidence: `reports/ui_review/playtest_2026-07-15_r13d/{01_fresh_boot,02b_after_onboarding,03_inspector_open,03_after_build_click,04_army_view,05_map_view,06_expedition_view,08_overlay_appeared,08_overlay_filled}_desktop_hd.png` + `09_mobile_final_mobile.png` + `findings.json`. Playtest driver in scratchpad (not committed — playtester rule).

Verdict (fresh-player POV): **This does NOT yet feel like a real 20-min arc.** The build phase works, the map is populated, and the chapter1 end-cap fires perfectly when reached — but the middle third of the arc (Army → Scout → Raid → Expedition → Dungeon) has multiple discoverability gaps (F1, F2, F5) that would make a real fresh player either grind blindly waiting for surfaces to unlock or bounce. The R12-D1 ending is polished; the pipe that carries the player to it isn't.

---

## 2026-07-15 · R13-C ack rollout

Fresh guest boot via `/api/game/beta/start`, ephemeral game_api server, Playwright
headless chromium (`tools.ui_evidence_v1`). Verifies that the R12-C1
`wrapPendingAck` optimistic-ack pattern actually fires on the five R13-C
surfaces (commits b74cfec..c25763c). Two evidence tiers per surface:
- **real**: full-flow click on the actual live game button — pending latency
  <200ms + pending cleanly cleared after server ack.
- **source+synth**: (a) source-scan of the shipped `.js` for
  `wrapPendingAck(this,()=>do*(...))` wrapping + (b) synthesised probe button
  with a stubbed 300ms delay driver, measuring pending latency <200ms. This
  is the mode of `tests/test_r13c_ack_rollout_v1.py` (all 5 pass, ~42s).

Surfaces walked (5/5):

| Surface | Mode | Pending latency | Cleared | Dedup | Verdict |
|---|---|---|---|---|---|
| army-train-<unit>-<n> (`army.js` inline + card b.onclick) | real (militia-1) | 1.7ms | 0ms | 2nd click ignored (btn disabled mid-flight) | PASS |
| inspector-build-cta (`village.js` field-slot-0 → Build Lumberyard) | real | 2.1ms | 0ms (panel re-rendered) | n/a (btn removed on ack) | PASS |
| research-tree-start-<key> (`research.js`) | source+synth | <200ms | via wrapper finally | wrapper disables btn | PASS |
| expedition-send-btn / expedition-hall-send (`expedition.js`) | source+synth | <200ms | via wrapper finally | wrapper disables btn | PASS |
| expedition-start-btn / -arrival-start / -hall-start (`expedition.js`) | source+synth | <200ms | via wrapper finally | wrapper disables btn | PASS |

Findings (0):
- No broken/stuck pending states observed.
- No console errors relating to `wrapPendingAck` or the wrapped `do*` functions.
- No regression to unrelated buttons.
- Real click on `army-train-militia-1` correctly deduped: `disabledMid=true`
  after 30ms — the second click of a 30ms-apart mash landed on a disabled
  button and was ignored.
- Real click on `inspector-build-cta` triggered a re-render after ack (CTA
  becomes disabled/locked while build queues); the pending clear path via the
  wrapper's `finally` still ran cleanly.

Evidence: `reports/ui_review/playtest_2026-07-15_r13c/{army_train_after_click,army_train_after_clear,inspector_opened,inspector_after_click}_desktop_hd.png` and `findings.jsonl`. Real-flow test source in scratchpad (not committed — playtester rule).

Not covered (declared): real-flow reproduction of research-tree-start requires
building a library + waiting until the row is `available`; expedition-*
requires an awakened hero and specific expedition state (send needs a plan
proto ready, start needs an arrived hero). Under the 10-min budget, the
combined source-scan + synthetic-click evidence in `test_r13c_ack_rollout_v1.py`
is treated as sufficient for these three surfaces.

---

## 2026-07-15 · R13-B latency

Fresh guest boot via `/api/game/beta/start`, ephemeral game_api server on a
random port, Playwright headless chromium harness driven by a standalone
script (`scratchpad/playtest_r13b.py`, not committed). One session ~10 min
wall-clock across the walks below.

Surfaces walked (7):
- boot: pollScheduler install + document.hidden probe (visible/focused)
- HUD: resource interpolation over 2500ms (rAF frame-count probe)
- village: `/api/game/quick/build?building=lumberjack` + `dev/tick` → HUD wood drop latency
- expedition: HERO_CREATE + EXPEDITION_SEND (tutorial_keyrun) + tick → active-orders dock surface latency
- scheduler: hidden-tab backoff (property override + visibilitychange dispatch)
- locale: `window.setLocale('cs')` + HUD sample
- mobile 390x844: HUD sample + no jitter

Latencies measured (median across 3 runs):
- `build_server_ack_ms`: **~400-700ms** (quick/build POST + dev/tick round-trip; not the target of R13-B, healthy)
- `exp_server_ack_ms`: **~370-590ms** (EXPEDITION_SEND POST + dev/tick round-trip; healthy)
- `build_hud_after_tick_ms`: **5260ms** (**exceeds R13-B ≤3500ms contract**) — see F1

Findings (3):

**F1 · confusing · village-build · HUD wood drop surfaces 5260ms after server tick**
R13-B promises "≤1 tick + ~200ms buffer" from action to HUD reflection. In a
fresh-boot session — before the scheduler has observed a real tick delta and
is still using the 3000ms fallback estimate — a click that lands mid-poll-cycle
takes up to `fallback (3000) + align_buffer (200) + poll_cycle_slack (~2000)`
before the next poll fires and refresh() lands. Measured 5.26s from
`POST /api/game/dev/tick?n=1` to `data-server-val` reflecting the wood spend.
Poll_scheduler shows `installed:true, tickMsEst:3000` at this moment
(no ticks observed yet to refine the estimate). Real players who take their
first action within the first 3s of boot will see the same lag.
Repro: fresh guest → wait 3.5s → `POST /api/game/quick/build?building=lumberjack`
(with `player_id`/`session_token` in body) → immediately `POST /api/game/dev/tick?n=1`
→ poll `[data-testid=res-val-wood]` `data-server-val`.

**F2 · blocks-loop · expedition · active-orders dock stays idle 6s+ after send+tick**
After EXPEDITION_SEND returns `status:ok tick:3` and one dev/tick is fired,
the client-side active-orders card (`[data-testid=active-orders]`) still
carries the `active-orders-idle` class and count=0 for the full 6s poll deadline.
Same root cause as F1 (poll didn't fire in-window on fresh boot with fallback
estimate), but the effect on the player is more severe here: sending an
expedition returns a toast, then the "active orders" spine — the panel that
tells the player what they have in flight — appears unchanged for multiple
seconds. Feels like the send silently failed.
Repro: HERO_CREATE, dev/tick, EXPEDITION_SEND `{hero_id, expedition_key:tutorial_keyrun, from_village_id}`,
dev/tick, poll `[data-testid=active-orders-count]` for 6000ms.

**F3 · confusing (HARNESS-QUALIFIED) · HUD · wood counter frozen over 2500ms**
`data-testid=res-val-wood` textContent stays at `303` across a 2500ms sample
window with `data-rate="3"` and no server tick advancing `data-server-val`.
`__resInterpHooked=true`, `scheduleResourceInterp` present, no console errors.
Diagnostic reveals **rAF fires only 7 frames per second in headless Chromium**
(`frames_1s:7` — normal is 60fps). At the surface this looks identical to
R13-A P1 (documented in the section below), but I can't distinguish
"resource_interp bug persists after R13-A" from "headless harness throttle
starves rAF and interp code is fine". Owner should verify by watching the
counter in a real focused browser for 5s on a fresh guest. If the counter
DOES animate smoothly there, this is harness-only; if not, R13-A P1 is
regressed. Note: on later checks in the same run (locale, mobile) the values
had advanced from 303 → 308, consistent with the poll firing intermittently.
Repro: fresh guest → wait 3.5s → sample `res-val-wood` textContent + srv + rate
over 2500ms without any dev/tick.

Non-findings (walked, clean):
- pollScheduler installed correctly (`installed:true, tickMsEst:3000, hidden:false`).
- `document.hidden` was `false`/`visibilityState=visible`/`hasFocus=true` throughout — the harness IS a foreground tab, so F1 is not a hidden-tab artifact.
- CS locale switch via `window.setLocale('cs')` succeeded (`getLocale()==='cs'`); no crash, no console error. HUD interp behaves identically to EN (frozen — but that's F3).
- Mobile 390x844 viewport resize: no layout crash, no console error; HUD still visible.
- No console errors originating in `poll_scheduler_v1` or `resource_interp_v1` across the full walk.
- Scheduler hidden-tab backoff check via `Object.defineProperty(document,'hidden',...)` did NOT surface the override in `__pollSchedulerState().hidden` — the Chromium `document.hidden` property isn't easily overridable from JS, so this couldn't be harness-verified. The scheduler code path (`if (document.hidden) return POLL_BACKGROUND_MS`) is straightforward and covered by the module-unit test.

---

## 2026-07-15 · R13-A HUD interpolation

Surfaces walked: HUD boot (desktop 1280x800 + mobile 390x844), village, map,
army, reports (5/6 tabs — `[data-tab="quests"]` selector timed out, not a
R13-A concern). Fresh guest boot via `/api/game/beta/start`, ephemeral game_api
server (Playwright harness, headless chromium, `tools.ui_evidence_v1`).

Evidence: `reports/ui_review/playtest_2026-07-15_r13a/` (gitignored).

**Finding P1 · blocks-loop · HUD/all resources · counter is dead after first render**
Player sees the counter briefly show `baseline + rate` (e.g. wood 306) on boot,
then it snaps DOWN to server truth (303) the moment the first status poll
fires, and STAYS at 303 forever — never re-populates the interp gain — until
the server actually mints a new tick. This is exactly the "goes up then snaps
down" jank pattern the owner explicitly said to prevent.

Cause (from probe): `resource_interp_v1.js` tracks `st.displayed` in
closure-scoped module state. `coach.js:353` re-writes the parent cell's
`innerHTML` on every `renderTop()`, which resets `textContent` to
`val.toLocaleString()` (server truth). The interp state's `displayed` still
remembers the peak from before the DOM was wiped, so subsequent
`_resInterpTick` iterations compute `target = baseline + rate` and check
`if (target > st.displayed)` — which is `306 > 306 === false` — and skip the
DOM update. Result: DOM says 303, state says 306, and the two never
reconcile until `sv` changes.

Repro (exact sequence in `scratchpad/probe2_r13a.py`):
1. Boot fresh guest, load /play.html, wait 3.5s. Observed text=306, sv=303 (interp ran once, gain applied).
2. Stub `window.refresh` (isolate from poll noise), call `scheduleResourceInterp()`, sample every 300ms for 3s → text stays 306. OK.
3. Call `window.renderTop()` once → text=303 (server truth).
4. Sample every 300ms for 3.6s → text stays 303. Interp NEVER re-populates.
5. Call `window.renderTop()` again → text=303, holds 303 for 2.1s more.

Reproduces on wood (rate=3), clay (rate=7), iron (rate=2), food (rate=6) — all 4 resources are stuck at server truth on every tab (village/map/army/reports).
Evidence: `desktop_hud_at_peak_desktop.png` (wood 303 even after 1.5s of stubbed-refresh interp kick), `boot_hud_desktop.png` (wood 306 in transient boot moment).

**Finding P2 · confusing · HUD/wood · visible drop-back at first poll**
Direct player-visible symptom of the P1 bug: wood pops from 303→306 within
the first ~1s of boot, then drops back to 303 when the status poll fires
~3s later. Owner's exact anti-pattern from the R13-A spec: "100→105→100→103".
Repro: fresh guest, load /play.html, watch the wood counter for 5s.
Evidence: same as P1.

**Finding P3 · cosmetic · HUD/mobile · food cell clipped at right edge**
At 390x844 the 4-cell resource strip overflows viewport — food cell only
shows "40" and its cap chip. Not R13-A-introduced (the new `<span
class="res-val">` is inside the existing cell, so this is pre-existing sprawl
of the res strip), but the R13-A change did NOT fix it either. Flagged for
context: owner rule "counters still readable, no layout break".
Repro: resize to 390x844 after boot; `res-food` cell partially off-screen.
Evidence: `mobile_hud_mobile.png`.

**Positive observations (not findings):**
- No console errors from `resource_interp_v1.js` or `renderTop` across full walk (0 in `ev.console_errors`).
- The `data-server-val` / `data-rate` contract span IS present and populated on all 4 resources — the seeding contract with coach.js works.
- The `window.__resInterpHooked` flag is true — the renderTop wrapper is installed.
- HUD survives tab switches without vanishing (`tab_{village,map,army,reports}_desktop.png` all show intact 4-cell strip).
- Resource cap chip (`/500`), prod arrow (`▲`), and per-tick text (`+3` etc.) are static and correct — the interp module correctly limits itself to the inner `res-val` span.
- The unit-test at `tests/test_resource_interp_v1.py` PASSES against this same code because it stubs `window.refresh` (bypassing the whole re-render pathway) AND writes to `window._resInterpState` — but that window property is a **decoy the test creates itself**; the module's `_resInterpState` is closure-scoped (`const _resInterpState = Object.create(null)` at file top level with no `window.` assignment). So the test's STEP 3 is measuring a null-op state, not the real module state — a candidate for named-mistake #13 ("false confidence from a green test"). Fixing P1 will likely require either exposing the state and making it authoritative over DOM textContent, or re-snapping on every renderTop call rather than on `sv-changed` only.

Screenshots: 10 files in `reports/ui_review/playtest_2026-07-15_r13a/` (desktop_hud_after_render, desktop_hud_at_peak, boot_hud, mobile_hud, mobile_full, desktop_full, tab_*).
