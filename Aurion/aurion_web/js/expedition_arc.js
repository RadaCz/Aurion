"use strict";
/* Phase C — Week-1 expedition → dungeon arc banner */

function expeditionArcActive(){
  const rail=(S.status&&S.status.quest_rail)||{};
  const qid=String(rail.quest_id||rail.id||"").toLowerCase();
  if(qid.includes("keyrun")||qid.includes("dungeon")||qid.includes("expedition")) return true;
  const flow=(S.status&&S.status.player_flow)||{};
  const phase=String(flow.phase||"").toLowerCase();
  return phase.includes("expedition")||phase.includes("dungeon");
}

function renderExpeditionArcBanner(host){
  if(!expeditionArcActive()||!host) return;
  if(host.querySelector('[data-testid="expedition-arc-banner"]')) return;
  const keys=Number(S.status&&S.status.dungeon_keys||0);
  const banner=el("div","expedition-arc-banner");
  banner.dataset.testid="expedition-arc-banner";
  banner.innerHTML=`<span class="expedition-arc-ic">🗝️</span>
    <div class="expedition-arc-text"><b>${escHtml(t("expedition.arcTitle"))}</b>
      <span class="hint">${escHtml(t("expedition.arcHint",{keys:keys}))}</span></div>
    <button type="button" class="btn sm gold" data-testid="expedition-arc-cta" onclick="switchTab('map')">${escHtml(t("expedition.arcCta"))}</button>`;
  host.insertBefore(banner, host.firstChild);
}

window.renderExpeditionArcBanner=renderExpeditionArcBanner;
window.expeditionArcActive=expeditionArcActive;
