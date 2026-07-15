"use strict";
/* Round 12 R12-D1 — Chapter 1 end overlay + feedback.
 *
 * Owner: "20min vedený oblouk s KONCEM: questline dovede hráče k
 * „vyčisti první kobku" a tam řekne „Kapitola 1 hotová — díky za
 * hraní" + 3 otázky (co bavilo, co štvalo, kde ses ztratil) s odkazem/mailto".
 *
 * Trigger: first-ever `DUNGEON_RESULT` in `S.status.player_feed` whose
 * `combat_outcome.verdict === "Victory"` (see player_feed_v1.py:400,
 * 464). Guarded by localStorage flag `aurion.chapter_1_shown` so the
 * overlay never fires twice for the same guest — even if the flag key
 * gets cleared (e.g. by ?fresh=1), the overlay honestly re-fires for
 * the new guest's first dungeon win.
 *
 * Nothing auto-sends: `Odeslat` opens the player's mail composer via
 * mailto: with the 3 answers pre-filled; the player decides whether to
 * hit send. `Napsat později` just closes.
 */

const CHAPTER1_FLAG_KEY = "aurion.chapter_1_shown";
const CHAPTER1_MAILTO = "radek.bandas@gmail.com";

function chapter1DungeonVictoryPresent() {
  const feed = (S.status && S.status.player_feed) || [];
  if (!Array.isArray(feed)) return false;
  for (const it of feed) {
    if (!it || typeof it !== "object") continue;
    if (String(it.kind || "") !== "DUNGEON_RESULT") continue;
    const co = it.combat_outcome || {};
    if (String(co.verdict || "") === "Victory") return true;
  }
  return false;
}

function chapter1AlreadyShown() {
  try { return localStorage.getItem(CHAPTER1_FLAG_KEY) === "1"; }
  catch (_e) { return false; }
}

function chapter1MarkShown() {
  try { localStorage.setItem(CHAPTER1_FLAG_KEY, "1"); }
  catch (_e) {}
}

function chapter1BuildMailto(q1, q2, q3) {
  // R13-D-FIX (playtester finding F4): mailto subject + body labels
  // must respect the active locale, not be hardcoded Czech. Player copy
  // is EN-SSOT per repo rule; CS mirror lives in cs.js.
  const subject = (typeof t === "function") ? t("chapter1.mailSubject") : "Aurion tester feedback";
  const unfilled = (typeof t === "function") ? t("chapter1.mailUnfilled") : "(not filled)";
  const footer = (typeof t === "function") ? t("chapter1.mailFooter") : "Sent from Aurion.";
  const q1Label = (typeof t === "function") ? t("chapter1.q1") : "What did you enjoy?";
  const q2Label = (typeof t === "function") ? t("chapter1.q2") : "What annoyed you?";
  const q3Label = (typeof t === "function") ? t("chapter1.q3") : "Where did you get lost?";
  const body = [
    q1Label, q1 || unfilled, "",
    q2Label, q2 || unfilled, "",
    q3Label, q3 || unfilled, "",
    "—",
    footer,
  ].join("\n");
  return "mailto:" + CHAPTER1_MAILTO
    + "?subject=" + encodeURIComponent(subject)
    + "&body=" + encodeURIComponent(body);
}

function chapter1OpenOverlay() {
  if (document.getElementById("chapter1DoneOverlay")) return;
  const ov = document.createElement("div");
  ov.id = "chapter1DoneOverlay";
  ov.className = "chapter1-overlay";
  ov.dataset.testid = "chapter1-done-overlay";
  ov.innerHTML = `
    <div class="chapter1-card" role="dialog" aria-labelledby="chapter1Title">
      <h2 id="chapter1Title" class="chapter1-title" data-testid="chapter1-title">🏰 ${escHtml(t("chapter1.title"))}</h2>
      <p class="chapter1-thanks" data-testid="chapter1-thanks">${escHtml(t("chapter1.thanks"))}</p>
      <label class="chapter1-q">
        <span>${escHtml(t("chapter1.q1"))}</span>
        <textarea data-testid="chapter1-q1" rows="3" class="chapter1-textarea"></textarea>
      </label>
      <label class="chapter1-q">
        <span>${escHtml(t("chapter1.q2"))}</span>
        <textarea data-testid="chapter1-q2" rows="3" class="chapter1-textarea"></textarea>
      </label>
      <label class="chapter1-q">
        <span>${escHtml(t("chapter1.q3"))}</span>
        <textarea data-testid="chapter1-q3" rows="3" class="chapter1-textarea"></textarea>
      </label>
      <div class="chapter1-actions">
        <button type="button" class="btn sm" data-testid="chapter1-later">${escHtml(t("chapter1.later"))}</button>
        <a class="btn gold" data-testid="chapter1-send" href="#" role="button">${escHtml(t("chapter1.send"))}</a>
      </div>
    </div>
  `;
  document.body.appendChild(ov);

  const laterBtn = ov.querySelector('[data-testid="chapter1-later"]');
  const sendBtn = ov.querySelector('[data-testid="chapter1-send"]');
  const closeOv = () => {
    chapter1MarkShown();
    if (ov.parentNode) ov.parentNode.removeChild(ov);
  };
  if (laterBtn) laterBtn.onclick = closeOv;
  if (sendBtn) {
    // Refresh the mailto href on every click so the latest textarea
    // values land in the composer body (no re-render mid-typing).
    sendBtn.addEventListener("click", (e) => {
      const q1 = (ov.querySelector('[data-testid="chapter1-q1"]') || {}).value || "";
      const q2 = (ov.querySelector('[data-testid="chapter1-q2"]') || {}).value || "";
      const q3 = (ov.querySelector('[data-testid="chapter1-q3"]') || {}).value || "";
      sendBtn.href = chapter1BuildMailto(q1, q2, q3);
      // Close after the browser gets a beat to open the mailto handler.
      setTimeout(closeOv, 200);
    });
    // Prime the href once with empty values so a keyboard-navigated
    // Enter still lands somewhere useful.
    sendBtn.href = chapter1BuildMailto("", "", "");
  }
}

function chapter1MaybeShow() {
  if (chapter1AlreadyShown()) return;
  if (!chapter1DungeonVictoryPresent()) return;
  chapter1OpenOverlay();
  // Mark shown at OPEN time so a stray second render can't stack the
  // overlay — the actual close/send re-writes it too.
  chapter1MarkShown();
}

window.chapter1MaybeShow = chapter1MaybeShow;
window.chapter1OpenOverlay = chapter1OpenOverlay;

// Fire on every DOMContentLoaded + every status refresh completion. We
// hook into refresh() by monkey-patching once the shell is ready.
(function () {
  function wireRefreshHook() {
    if (typeof window.refresh !== "function" || window.__chapter1RefreshHooked) return;
    window.__chapter1RefreshHooked = true;
    const origRefresh = window.refresh;
    window.refresh = async function () {
      const r = await origRefresh.apply(this, arguments);
      try { chapter1MaybeShow(); } catch (_e) {}
      return r;
    };
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireRefreshHook);
  } else {
    wireRefreshHook();
  }
  // Also try periodically for the first few seconds in case shell loads late.
  let attempts = 0;
  const iv = setInterval(() => {
    attempts++;
    wireRefreshHook();
    if (window.__chapter1RefreshHooked || attempts > 20) clearInterval(iv);
  }, 300);
})();
