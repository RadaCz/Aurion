"use strict";
/* v8b ONB3 — collapsible First day quest tracker in HUD. */
const FIRST_DAY_COLLAPSE_KEY = "aurion.firstday.collapsed";

function firstDayCollapsed(){
  try{ return localStorage.getItem(FIRST_DAY_COLLAPSE_KEY) === "1"; }catch(_e){ return false; }
}

function toggleFirstDayChecklist(){
  try{
    localStorage.setItem(FIRST_DAY_COLLAPSE_KEY, firstDayCollapsed() ? "0" : "1");
  }catch(_e){}
  renderFirstDayChecklist();
}

function firstDayQuestItems(){
  if(S.quests && Array.isArray(S.quests.items) && S.quests.items.length) return S.quests.items;
  const qr = ((S.status && S.status.player_flow) || {}).quest_rail || {};
  const items = (qr.items || qr.quests || []);
  return Array.isArray(items) ? items : [];
}

function renderFirstDayChecklist(){
  const el = document.getElementById("firstDayChecklist");
  if(!el || !statusHasVillage()){ if(el) el.style.display = "none"; return; }
  if(typeof isTravianShell==="function" && isTravianShell()){
    el.style.display = "none";
    return;
  }

  const items = firstDayQuestItems();
  if(!items.length){ el.style.display = "none"; return; }

  const done = items.filter(q => q && q.done).length;
  const total = items.length;
  const collapsed = firstDayCollapsed();
  const visible = items.slice(0, 2);
  const toggleLbl = collapsed
    ? (typeof t === "function" ? t("firstDay.expand") : "Show")
    : (typeof t === "function" ? t("firstDay.collapse") : "Hide");

  let rows = "";
  visible.forEach(q => {
    const title = escHtml(resolveLabel(q) || q.title || "?");
    const icon = q.done ? "✅" : "⬜";
    rows += `<div class="first-day-row${q.done ? " done" : ""}" data-testid="first-day-quest-row">${icon} ${title}</div>`;
  });

  el.className = "first-day-checklist" + (collapsed ? " collapsed" : "");
  el.dataset.testid = "first-day-checklist";
  el.style.display = "";
  el.innerHTML =
    `<button type="button" class="first-day-toggle" data-testid="first-day-toggle" onclick="toggleFirstDayChecklist()" aria-expanded="${collapsed ? "false" : "true"}">` +
    `<span class="first-day-label">${escHtml(typeof t === "function" ? t("firstDay.title") : "First day")}</span>` +
    `<span class="first-day-prog" data-testid="first-day-progress">${done}/${total}</span>` +
    `<span class="first-day-chev">${collapsed ? "▸" : "▾"}</span>` +
    `</button>` +
    `<div class="first-day-body" data-testid="first-day-body" style="${collapsed ? "display:none" : ""}">${rows}` +
    (total > 2 ? `<button type="button" class="btn sm gold first-day-more" data-testid="first-day-open-quests" onclick="switchTab('quests')">${escHtml(typeof t === "function" ? t("firstDay.openQuests") : "All quests")}</button>` : "") +
    `</div>`;
}

window.toggleFirstDayChecklist = toggleFirstDayChecklist;
window.renderFirstDayChecklist = renderFirstDayChecklist;
window.firstDayQuestItems = firstDayQuestItems;
