"use strict";
/* Round 13 R13-B — tick-aligned poll scheduler.
 *
 * Owner: "hra se seká" root cause part 2 = the client polls at a fixed
 * 6000ms interval (shell.js), independent of the 3000ms server tick. In
 * the worst case a player action sits 5.9s before its effect surfaces in
 * the HUD (2 ticks of drift). Fix: schedule the next poll to fire ~200ms
 * AFTER the estimated next server tick, so an action's effect surfaces
 * within a single tick + a small buffer. Also: don't double-poll if the
 * tick didn't advance since our last poll (server hasn't ticked yet),
 * and back off aggressively when the tab is backgrounded.
 *
 * SSE evaluation (per R13 goal): NOT implemented here — SSE would push
 * status frames the moment the tick lands, cutting the poll entirely.
 * Estimate to FINAL_REPORT_13:
 *   - Wire cost: ~2h server-side (new /api/game/stream endpoint emitting
 *     status frames on each tick + per-player filter + heartbeat), ~1h
 *     client (EventSource wrapper that shims into S.status + calls
 *     renderTop). Fallback to poll on disconnect is essential.
 *   - Latency win over R13-B: cuts the remaining ~200ms buffer to
 *     effectively 0. But R13-B already gets us to <1 tick + ~200ms,
 *     well inside the owner's "≤1 tick + ~200ms" target — so SSE is
 *     nice-to-have, not required for the goal.
 *   - Risk: SSE + ephemeral test servers = new failure modes (broken
 *     pipes on shutdown, per-test-server auth). Poll works everywhere.
 *   - Verdict: skip for R13; revisit if R14+ audit shows the ~200ms
 *     buffer is still user-visible after C2 interpolation smooths it.
 *
 * Contract with app.js:refresh(silent):
 *   - After each successful refresh, we record S.status.tick as lastPolledTick
 *     and performance.now() as lastPollAt.
 *   - We estimate the tick interval from the last observed tick delta
 *     (fallback: TICK_MS_FALLBACK = 3000, matches the engine tick length
 *     the resource_interp_v1 loop uses).
 *   - We schedule the next poll at (lastPollAt + tickMs + TICK_ALIGN_BUFFER_MS)
 *     so the poll lands just AFTER the next tick would.
 *   - If the previous poll returned the same tick (server didn't tick),
 *     we defer: next attempt at (lastPollAt + tickMs) — no immediate retry.
 *   - If document.hidden, we schedule at (now + BACKGROUND_POLL_MS).
 */

const POLL_TICK_MS_FALLBACK = 1500;      // engine tick (A1: 1.5s active-tempo default)
const POLL_TICK_ALIGN_BUFFER_MS = 200;   // "just after the tick"
const POLL_BACKGROUND_MS = 10000;        // background tab: 10s (was 6s always)
const POLL_MAX_MS = 10000;               // hard ceiling — no runaway
const POLL_MIN_MS = 200;                 // hard floor — no busy-loop

let _pollScheduled = false;
let _pollTimer = null;
let _pollLastAt = 0;
let _pollLastTick = null;
let _pollBackoff = 0;
let _pollInstalled = false;

function _pollEstimatedTickMs() {
  // Prefer the observed tick period from S._tickTimeline if the app records it;
  // otherwise fall back to the engine constant. This keeps us honest if the
  // server-side tick length ever changes without the client knowing.
  const tl = window.S && window.S._tickTimeline;
  if (Array.isArray(tl) && tl.length >= 2) {
    // A1 FIX: normalize by the TICK DELTA, not per-observation. A poll gap
    // longer than one tick sees the tick advance by N — treating that wall
    // gap as ONE tick period overestimated the cadence, which delayed the
    // next poll, which grew N further: a self-reinforcing lock-in to the
    // 10s ceiling once the server ticked faster than the poll loop.
    const last = tl[tl.length - 1];
    const first = tl[0];
    const dTicks = (last && first) ? Math.max(1, Number(last.tick) - Number(first.tick)) : 1;
    const d = (last && first) ? (last.at - first.at) / dTicks : 0;
    if (d > 300 && d < 10000) return d;
  }
  return POLL_TICK_MS_FALLBACK;
}

function _pollComputeNextDelay(now) {
  // Backgrounded: back off, don't waste requests on a hidden tab.
  if (typeof document !== "undefined" && document.hidden) {
    return POLL_BACKGROUND_MS;
  }
  const tickMs = _pollEstimatedTickMs();
  const status = window.S && window.S.status;
  const curTick = status ? Number(status.tick || 0) : 0;
  // Double-poll prevention: if the last two polls saw the SAME tick, the
  // server hasn't advanced yet. Wait an extra buffer so we don't hammer
  // the endpoint with N calls per tick.
  if (_pollLastTick != null && curTick === _pollLastTick && _pollBackoff > 0) {
    // Progressive: each stalled poll adds another tick's worth of wait.
    const wait = Math.min(POLL_MAX_MS, tickMs * (1 + _pollBackoff));
    return Math.max(POLL_MIN_MS, wait);
  }
  // Fresh tick observed (or first poll): align to next expected tick.
  const elapsed = now - _pollLastAt;
  const untilNext = Math.max(0, tickMs - elapsed) + POLL_TICK_ALIGN_BUFFER_MS;
  return Math.max(POLL_MIN_MS, Math.min(POLL_MAX_MS, untilNext));
}

async function _pollOnce() {
  _pollScheduled = false;
  const now = (typeof performance !== "undefined" && performance.now) ? performance.now() : Date.now();
  const prevTick = _pollLastTick;
  try {
    if (typeof window.refresh === "function") {
      await window.refresh(true);
    }
  } catch (_e) { /* swallow — the refresh itself toasts non-silent errors */ }
  _pollLastAt = (typeof performance !== "undefined" && performance.now) ? performance.now() : Date.now();
  const status = window.S && window.S.status;
  const curTick = status ? Number(status.tick || 0) : 0;
  if (prevTick != null && curTick === prevTick) {
    _pollBackoff = Math.min(4, _pollBackoff + 1);
  } else {
    _pollBackoff = 0;
    _pollLastTick = curTick;
    // Record tick observation for next _pollEstimatedTickMs call.
    if (!window.S) window.S = {};
    if (!Array.isArray(window.S._tickTimeline)) window.S._tickTimeline = [];
    window.S._tickTimeline.push({ tick: curTick, at: _pollLastAt });
    if (window.S._tickTimeline.length > 8) window.S._tickTimeline.shift();
  }
  _pollSchedule();
}

function _pollSchedule() {
  if (_pollScheduled) return;
  const now = (typeof performance !== "undefined" && performance.now) ? performance.now() : Date.now();
  const delay = _pollComputeNextDelay(now);
  _pollScheduled = true;
  _pollTimer = setTimeout(_pollOnce, delay);
}

function installTickAlignedPollScheduler() {
  if (_pollInstalled) return;
  _pollInstalled = true;
  // Adopt whatever refresh has already happened at boot (shell.js calls
  // `await refresh()` once before wiring the interval), so our first
  // scheduled poll aligns to the next tick, not the first tick.
  _pollLastAt = (typeof performance !== "undefined" && performance.now) ? performance.now() : Date.now();
  // Do NOT prime _pollLastTick from install-time S.status.tick — if we
  // did, the very first scheduled poll (which typically sees the same
  // tick the boot refresh just fetched) would trip the "same tick"
  // backoff branch and delay the next real poll by an extra tick.
  // Let the first poll establish the baseline.
  _pollLastTick = null;
  if (typeof document !== "undefined") {
    document.addEventListener("visibilitychange", function () {
      // Coming back from a background tab: poll immediately to catch up,
      // then normal scheduling resumes.
      if (!document.hidden) {
        if (_pollTimer) { clearTimeout(_pollTimer); _pollScheduled = false; }
        _pollSchedule();
      }
    });
  }
  _pollSchedule();
}

// R13-B-FIX (playtester ritual): action-triggered "poll now" without
// backoff penalty. R13-B's steady-state backoff (same-tick -> longer
// delay) was penalising the eager setTimeout(refresh, 1400) calls the
// action handlers make after apiPostConfirm — those polls hit the
// same-tick branch, backoff climbed, and the NEXT scheduled poll was
// delayed. Playtester saw HUD lag up to 5260ms after a real player
// action. This helper is called from doBuild / doTrain / doExpedition*
// / doResearchStart to give a clean "the action just landed, look at
// the state right now" hop that does not trigger backoff on the next
// steady-state poll.
async function pollSchedulerNow() {
  if (_pollTimer) { clearTimeout(_pollTimer); }
  _pollScheduled = false;
  _pollBackoff = 0;                // clear penalty from any prior stall
  _pollLastTick = null;            // don't count this against the next scheduled poll
  await _pollOnce();               // fires + reschedules the next tick-aligned poll
}
window.pollSchedulerNow = pollSchedulerNow;

window.installTickAlignedPollScheduler = installTickAlignedPollScheduler;
window.__pollSchedulerState = function () {
  return {
    installed: _pollInstalled,
    scheduled: _pollScheduled,
    lastAt: _pollLastAt,
    lastTick: _pollLastTick,
    backoff: _pollBackoff,
    tickMsEst: _pollEstimatedTickMs(),
    hidden: typeof document !== "undefined" ? !!document.hidden : false,
  };
};
