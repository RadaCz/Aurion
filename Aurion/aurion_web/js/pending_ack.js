"use strict";
/* Round 12 R12-C1 — optimistic ack pattern.
 *
 * Owner: "hra se seká" (perception) — root cause per goal is tick
 * granularity, not perf. Every click that fires a server command must
 * IMMEDIATELY visually confirm (button → pending state with spinner),
 * not wait for the next poll (~6s) to show any effect. This helper
 * is the standard wrapper any action handler wraps its async work in.
 *
 * Usage:
 *   const btn = document.querySelector('[data-testid="…"]');
 *   btn.onclick = () => wrapPendingAck(btn, async () => {
 *     await apiPostConfirm("/api/game/command", {…});
 *   });
 *
 * The wrapper:
 *   1. Immediately sets data-pending="true" (CSS shows spinner + dim state)
 *   2. Disables the button so double-clicks can't fire
 *   3. Runs the async fn
 *   4. Clears data-pending + re-enables the button on completion
 *   5. On error, still clears state (toast still fires from the action)
 *
 * Fallback: if btn is null/undefined (no visible trigger), just runs
 * the fn — safe to wrap even when called from a keyboard shortcut.
 */

async function wrapPendingAck(btn, fn) {
  if (!btn || typeof btn.setAttribute !== "function") {
    return await fn();
  }
  try {
    btn.setAttribute("data-pending", "true");
    btn.disabled = true;
  } catch (_e) {}
  try {
    return await fn();
  } finally {
    try {
      btn.removeAttribute("data-pending");
      btn.disabled = false;
    } catch (_e) {}
  }
}

window.wrapPendingAck = wrapPendingAck;
