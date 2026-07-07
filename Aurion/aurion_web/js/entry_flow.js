"use strict";
/* F20 — first-run entry flow: commander → faction → doctrine → founding.
   Shown once, before the first session is founded. Skip always allowed.
   Completion is remembered (localStorage) and a stored session also skips it. */

const ENTRY_DONE_KEY = "aurion.entry_done";
const ENTRY_FACTIONS = ["humans", "ferrogoth", "sylvan", "astra", "nocturna"];
const ENTRY_FACTION_ICON = { humans: "🏰", ferrogoth: "⚒️", sylvan: "🌲", astra: "☀️", nocturna: "🌙" };
/* Doctrine = the thinnest real choice: it sets your default DEFENSE tactic
   (existing battle system) and flavors the founding copy. No new balance system. */
const ENTRY_DOCTRINES = [
  { id: "shield", tactic: "FORTIFY_DELAY", icon: "🛡️" },
  { id: "spear", tactic: "PIKE_WALL", icon: "🗡️" },
  { id: "wind", tactic: "SKIRMISH_KITE", icon: "🌪️" }
];

function entryFlowDone() {
  try { return localStorage.getItem(ENTRY_DONE_KEY) === "1"; } catch (_e) { return true; }
}
function entryFlowMarkDone() {
  try { localStorage.setItem(ENTRY_DONE_KEY, "1"); } catch (_e) {}
}
function entryFlowShouldRun() {
  if (S.sess) return false;            // returning player: never repeat
  if (entryFlowDone()) return false;   // completed or skipped before
  return true;
}

function entryFactionCardHtml(fid, selected) {
  const on = fid === selected;
  return `<button type="button" class="entry-card entry-faction-card${on ? " on" : ""}" data-faction="${escHtml(fid)}" data-testid="entry-faction-${escHtml(fid)}">
    <span class="entry-card-icon" aria-hidden="true">${ENTRY_FACTION_ICON[fid] || "🏰"}</span>
    <span class="entry-card-name">${escHtml(t("entry.faction." + fid + ".name"))}</span>
    <span class="entry-card-fantasy">${escHtml(t("entry.faction." + fid + ".fantasy"))}</span>
    <span class="entry-card-bonus">${escHtml(t("entry.faction." + fid + ".bonus"))}</span>
  </button>`;
}
function entryDoctrineCardHtml(d, selected) {
  const on = d.id === selected;
  return `<button type="button" class="entry-card entry-doctrine-card${on ? " on" : ""}" data-doctrine="${escHtml(d.id)}" data-testid="entry-doctrine-${escHtml(d.id)}">
    <span class="entry-card-icon" aria-hidden="true">${d.icon}</span>
    <span class="entry-card-name">${escHtml(t("entry.doctrine." + d.id + ".name"))}</span>
    <span class="entry-card-fantasy">${escHtml(t("entry.doctrine." + d.id + ".fantasy"))}</span>
    <span class="entry-card-bonus">${escHtml(t("entry.doctrine." + d.id + ".bonus"))}</span>
  </button>`;
}

function entryOverlayEl() {
  let ov = $("#entryOverlay");
  if (!ov) {
    ov = el("div", "entry-overlay");
    ov.id = "entryOverlay";
    ov.dataset.testid = "entry-overlay";
    document.body.appendChild(ov);
  }
  return ov;
}

/* Runs the whole sequence; resolves with {desired_name, faction_id, doctrine_tactic}
   or null when the player skips (guest fallback = today's behavior). */
function runEntryFlow() {
  return new Promise((resolve) => {
    const state = { name: "", faction: "ferrogoth", doctrine: "shield", step: 1 };
    const ov = entryOverlayEl();
    ov.style.display = "flex";

    function finish(result) {
      entryFlowMarkDone();
      ov.style.display = "none";
      ov.innerHTML = "";
      resolve(result);
    }

    function skipBtnHtml() {
      return `<button type="button" class="btn ghost sm entry-skip" data-testid="entry-skip">${escHtml(t("entry.skip"))}</button>`;
    }
    function wireSkip() {
      const b = ov.querySelector(".entry-skip");
      if (b) b.onclick = () => finish(null);
    }
    function stepKicker(n) {
      return `<div class="entry-kicker">${escHtml(t("entry.step", { n: n, total: 4 }))}</div>`;
    }

    function renderStep1() {
      state.step = 1;
      ov.innerHTML = `<div class="entry-panel panel" data-testid="entry-step-identity" role="dialog">
        ${stepKicker(1)}
        <h2 class="entry-title">${escHtml(t("entry.identityTitle"))}</h2>
        <div class="entry-lead">${escHtml(t("entry.identityLead"))}</div>
        <label class="spawn-field"><span>${escHtml(t("spawn.playerName"))}</span>
          <input type="text" id="entryName" data-testid="entry-name" maxlength="24" value="${escHtml(state.name)}" placeholder="${escHtml(t("entry.namePlaceholder"))}"/></label>
        <div class="entry-actions">
          ${skipBtnHtml()}
          <button type="button" class="btn gold" data-testid="entry-next-1">${escHtml(t("entry.next"))}</button>
        </div>
      </div>`;
      wireSkip();
      const input = ov.querySelector("#entryName");
      if (input) { input.focus(); }
      ov.querySelector('[data-testid="entry-next-1"]').onclick = () => {
        state.name = String((input && input.value) || "").trim();
        renderStep2();
      };
    }

    function renderStep2() {
      state.step = 2;
      ov.innerHTML = `<div class="entry-panel panel entry-panel-wide" data-testid="entry-step-faction" role="dialog">
        ${stepKicker(2)}
        <h2 class="entry-title">${escHtml(t("entry.factionTitle"))}</h2>
        <div class="entry-lead">${escHtml(t("entry.factionLead"))}</div>
        <div class="entry-card-grid" data-testid="entry-faction-grid">
          ${ENTRY_FACTIONS.map(fid => entryFactionCardHtml(fid, state.faction)).join("")}
        </div>
        <div class="entry-actions">
          ${skipBtnHtml()}
          <button type="button" class="btn gold" data-testid="entry-next-2">${escHtml(t("entry.next"))}</button>
        </div>
      </div>`;
      wireSkip();
      ov.querySelectorAll(".entry-faction-card").forEach(btn => {
        btn.onclick = () => {
          state.faction = btn.getAttribute("data-faction") || "ferrogoth";
          ov.querySelectorAll(".entry-faction-card").forEach(b => b.classList.toggle("on", b === btn));
        };
      });
      ov.querySelector('[data-testid="entry-next-2"]').onclick = () => renderStep3();
    }

    function renderStep3() {
      state.step = 3;
      ov.innerHTML = `<div class="entry-panel panel entry-panel-wide" data-testid="entry-step-doctrine" role="dialog">
        ${stepKicker(3)}
        <h2 class="entry-title">${escHtml(t("entry.doctrineTitle"))}</h2>
        <div class="entry-lead">${escHtml(t("entry.doctrineLead"))}</div>
        <div class="entry-card-grid entry-card-grid-3" data-testid="entry-doctrine-grid">
          ${ENTRY_DOCTRINES.map(d => entryDoctrineCardHtml(d, state.doctrine)).join("")}
        </div>
        <div class="entry-actions">
          ${skipBtnHtml()}
          <button type="button" class="btn gold" data-testid="entry-next-3">${escHtml(t("entry.next"))}</button>
        </div>
      </div>`;
      wireSkip();
      ov.querySelectorAll(".entry-doctrine-card").forEach(btn => {
        btn.onclick = () => {
          state.doctrine = btn.getAttribute("data-doctrine") || "shield";
          ov.querySelectorAll(".entry-doctrine-card").forEach(b => b.classList.toggle("on", b === btn));
        };
      });
      ov.querySelector('[data-testid="entry-next-3"]').onclick = () => renderStep4();
    }

    function renderStep4() {
      state.step = 4;
      const fName = t("entry.faction." + state.faction + ".name");
      ov.innerHTML = `<div class="entry-panel panel entry-founding" data-testid="entry-step-founding" role="dialog">
        ${stepKicker(4)}
        <div class="entry-founding-art" aria-hidden="true">
          <span class="entry-founding-sun"></span>
          <span class="entry-founding-emblem">${ENTRY_FACTION_ICON[state.faction] || "🏰"}</span>
        </div>
        <h2 class="entry-title">${escHtml(t("entry.foundingTitle"))}</h2>
        <div class="entry-founding-story">
          <p>${escHtml(t("entry.foundingWhy", { faction: fName }))}</p>
          <p class="entry-founding-threat">⚠️ ${escHtml(t("entry.foundingThreat"))}</p>
          <p>${escHtml(t("entry.foundingDoctrine." + state.doctrine))}</p>
        </div>
        <div class="entry-actions">
          ${skipBtnHtml()}
          <button type="button" class="btn gold entry-found-btn" data-testid="entry-found">${escHtml(t("entry.foundBtn"))}</button>
        </div>
      </div>`;
      wireSkip();
      ov.querySelector('[data-testid="entry-found"]').onclick = () => {
        const d = ENTRY_DOCTRINES.find(x => x.id === state.doctrine) || ENTRY_DOCTRINES[0];
        finish({
          desired_name: state.name,
          faction_id: state.faction,
          doctrine_tactic: d.tactic
        });
      };
    }

    renderStep1();
  });
}

window.entryFlowShouldRun = entryFlowShouldRun;
window.runEntryFlow = runEntryFlow;
