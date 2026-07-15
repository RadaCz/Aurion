<!-- MIRROR — auto-copied from .agents/fable/PLAYTEST_FINDINGS.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/PLAYTEST_FINDINGS.md (gitignored) -->

# Playtest findings

Fresh-eyes player QA runs. Newest section first. Findings are what a real
player would notice as broken/confusing/ugly/lying — not lint. Owner playtest
follow-through.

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
