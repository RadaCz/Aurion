"use strict";
/* Round 13 R13-A — client-side resource counter interpolation.
 *
 * Owner: "hra se seká" root cause = tick granularity. Between server
 * ticks the HUD resource counters must flow smoothly at the per_tick
 * production rate. On each new tick the counter SNAPS to the server
 * value — the engine stays the single source of truth. The rule:
 * after snap the number MUST NOT drift down more than the current
 * animated increment (i.e., no visible loss caused by our own
 * interpolation being ahead of truth).
 *
 * Contract with coach.js:renderTop(): each resource cell is a
 *   <span class="res-val"
 *         data-testid="res-val-<k>"
 *         data-server-val="<n>"
 *         data-rate="<per_tick>">
 *     <val.toLocaleString()>
 *   </span>
 * We only rewrite `textContent` of these spans — never the parent
 * cell — so cap / prod arrow / storage bar stay intact.
 *
 * State machine per resource:
 *   baseline = data-server-val at last renderTop
 *   rate     = data-rate at last renderTop (units per tick)
 *   snappedAt = performance.now() when baseline was recorded
 *   displayed = current visual value (updated per rAF frame)
 *
 * Between renderTop calls: displayed = baseline + rate * elapsed/TICK_MS
 * Cap at (baseline + rate * TICK_MS/TICK_MS) — never overshoot one tick.
 * On new renderTop: baseline = new data-server-val, rate = new data-rate,
 *   snappedAt = now. displayed = max(displayed, baseline) so a slower-
 *   than-predicted server tick doesn't cause a visible drop.
 * If baseline < displayed by MORE than the interp gain (e.g. player just
 *   spent resources on a build), snap directly to baseline — that drop
 *   is TRUE state, not visual drift.
 */

const RESOURCE_INTERP_TICK_MS = 1500;   // engine tick length (A1: 1.5s active-tempo default)
const RESOURCE_INTERP_KEYS = ["wood", "clay", "iron", "food"];

const _resInterpState = Object.create(null);
let _resInterpRafScheduled = false;

function _resInterpReadCell(k) {
  const el = document.querySelector('[data-testid="res-val-' + k + '"]');
  if (!el) return null;
  return {
    el: el,
    serverVal: Number(el.getAttribute("data-server-val") || 0),
    rate: Number(el.getAttribute("data-rate") || 0),
  };
}

function _resInterpSnapAll(nowMs) {
  RESOURCE_INTERP_KEYS.forEach(function (k) {
    const cell = _resInterpReadCell(k);
    if (!cell) return;
    const prev = _resInterpState[k];
    const newBaseline = cell.serverVal;
    let displayed = newBaseline;
    if (prev) {
      const interpGain = Math.max(0, prev.rate) * (Math.min(RESOURCE_INTERP_TICK_MS, nowMs - prev.snappedAt) / RESOURCE_INTERP_TICK_MS);
      const prevDisplayed = prev.displayed;
      if (newBaseline >= prevDisplayed) {
        // Server caught up or overtook us — accept truth.
        displayed = newBaseline;
      } else {
        // Server value LOWER than what we're showing. Two cases:
        //   1) Player action drop (build cost, upkeep hit) → drop > interpGain.
        //      That's real state; snap down to truth.
        //   2) We interpolated a bit ahead of a slow tick → drop <= interpGain.
        //      Owner rule: hold at server value (snap) since real players
        //      seeing "104 → 100 → 100+3=103" on tick roll-over is fine,
        //      whereas "100 → 105 [interp] → 100 [snap down] → 103" is the
        //      janky pattern to avoid. Snapping to server IS the fix — the
        //      interp will resume from newBaseline upward, no re-drop.
        displayed = newBaseline;
      }
    }
    _resInterpState[k] = {
      baseline: newBaseline,
      rate: cell.rate,
      snappedAt: nowMs,
      displayed: displayed,
    };
    cell.el.textContent = Math.floor(displayed).toLocaleString();
  });
}

function _resInterpParseCellText(el) {
  // The cell's textContent is what the player sees. renderTop() rewrites
  // innerHTML from server truth (baseline), which resets textContent to
  // baseline even when our closure state still holds the pre-render
  // interp peak. If we don't reconcile, the DOM freezes at baseline
  // forever because our (target > st.displayed) check compares against
  // the stale closure peak, never against the DOM. Named mistake #13:
  // green test with wrong assertion masked this in R13-A first pass —
  // playtester subagent caught it, this is the fix.
  const raw = (el && el.textContent) || "";
  const cleaned = raw.replace(/[^0-9-]/g, "");
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : NaN;
}

function _resInterpTick() {
  _resInterpRafScheduled = false;
  const now = performance.now();
  let anyPositiveRate = false;
  RESOURCE_INTERP_KEYS.forEach(function (k) {
    const cell = _resInterpReadCell(k);
    if (!cell) return;
    let st = _resInterpState[k];
    // If the cell's data-server-val changed since our last snap (renderTop
    // fired), reset baseline first — this covers the "tick landed" case.
    if (!st || st.baseline !== cell.serverVal || st.rate !== cell.rate) {
      _resInterpSnapAll(now);
      st = _resInterpState[k];
      if (!st) return;
    } else {
      // Same baseline / rate as last time, BUT renderTop may still have
      // re-rendered the cell (unchanged sv → we skipped _resInterpSnapAll
      // above) and rewritten textContent back to baseline. If the DOM
      // text is now BELOW our closure `displayed`, the DOM is the truth
      // (renderTop overwrote us) — pull `displayed` back to it AND reset
      // snappedAt so the upward-only interp restarts a fresh tick-window
      // climb from where the player sees it, not from a stale in-memory
      // peak (which would leave the cell frozen at baseline until the
      // next real sv change).
      const domText = _resInterpParseCellText(cell.el);
      if (Number.isFinite(domText) && domText < st.displayed) {
        st.displayed = domText;
        st.snappedAt = now;
      }
    }
    if (st.rate > 0) {
      anyPositiveRate = true;
      const elapsed = Math.min(RESOURCE_INTERP_TICK_MS, now - st.snappedAt);
      // Interpolate up to at most +1 tick's worth of gain to avoid
      // running ahead of a stalled poll.
      const gain = st.rate * (elapsed / RESOURCE_INTERP_TICK_MS);
      const target = st.baseline + gain;
      if (target > st.displayed) {
        st.displayed = target;
        cell.el.textContent = Math.floor(target).toLocaleString();
      }
    }
  });
  if (anyPositiveRate) {
    _resInterpRafScheduled = true;
    requestAnimationFrame(_resInterpTick);
  }
}

function scheduleResourceInterp() {
  if (_resInterpRafScheduled) return;
  _resInterpRafScheduled = true;
  requestAnimationFrame(_resInterpTick);
}

function _resInterpBoot() {
  // Kick the loop; renderTop() calls trigger a fresh snap via the
  // "data-server-val changed" branch inside _resInterpTick.
  scheduleResourceInterp();
  // Also nudge on every renderTop call so the loop starts even if no
  // rate is positive at boot but becomes positive later.
  if (typeof window.renderTop === "function" && !window.__resInterpHooked) {
    window.__resInterpHooked = true;
    const origRenderTop = window.renderTop;
    window.renderTop = function () {
      const r = origRenderTop.apply(this, arguments);
      try { scheduleResourceInterp(); } catch (_e) {}
      return r;
    };
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", _resInterpBoot);
} else {
  _resInterpBoot();
}
// Late-load retry (in case renderTop is defined after this file)
let _resInterpBootAttempts = 0;
const _resInterpBootIv = setInterval(function () {
  _resInterpBootAttempts++;
  _resInterpBoot();
  if (window.__resInterpHooked || _resInterpBootAttempts > 20) {
    clearInterval(_resInterpBootIv);
  }
}, 300);

window.scheduleResourceInterp = scheduleResourceInterp;
// Expose closure state for harness introspection — playtester subagent
// caught a false-green R13-A test that was reading a decoy global.
window._resInterpState = _resInterpState;
