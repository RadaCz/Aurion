"use strict";
/* Portal Phase 8.3 — guest golden-loop funnel (?onboard=1). Step persisted in sessionStorage. */
const ONBOARD_FUNNEL_STEP_KEY = "aurion.onboard.funnel.step";
const ONBOARD_FUNNEL_HIDE_KEY = "aurion.onboard.funnel.hideStep";
const ONBOARD_FUNNEL_ORDER = ["build_train", "map", "report", "done"];

function isOnboardFunnel(){
  try{
    return new URLSearchParams(location.search).get("onboard") === "1";
  }catch(_e){
    return false;
  }
}

function funnelStoredStep(){
  try{
    const s = sessionStorage.getItem(ONBOARD_FUNNEL_STEP_KEY);
    return ONBOARD_FUNNEL_ORDER.includes(s) ? s : "build_train";
  }catch(_e){
    return "build_train";
  }
}

function funnelSetStep(step){
  if(!ONBOARD_FUNNEL_ORDER.includes(step)) return;
  try{ sessionStorage.setItem(ONBOARD_FUNNEL_STEP_KEY, step); }catch(_e){}
}

function funnelHideStep(){
  try{ sessionStorage.setItem(ONBOARD_FUNNEL_HIDE_KEY, funnelStoredStep()); }catch(_e){}
}

function funnelHiddenForCurrentStep(){
  try{ return sessionStorage.getItem(ONBOARD_FUNNEL_HIDE_KEY) === funnelStoredStep(); }catch(_e){
    return false;
  }
}

function funnelHasSquad(){
  const tr = (S.status && S.status.troops) || {};
  const mil = Math.floor(tr.militia || 0);
  const arch = Math.floor(tr.archer || 0);
  return (mil + arch) > 0 || (typeof squadSelectedTotal === "function" && squadSelectedTotal() > 0);
}

function funnelNeedsBuildTrain(){
  if(!statusHasVillage()) return true;
  const blds = ((S.status && S.status.village) || {}).buildings || {};
  const q = (S.status && S.status.queues) || {};
  const builds = q.build || [];
  const trains = q.train || [];
  const hasBarracks = Number(blds.barracks || 0) > 0;
  const buildingBarracks = builds.some(it => String(it.building_id || it.building || "") === "barracks");
  if(!hasBarracks && !buildingBarracks) return true;
  if(!funnelHasSquad() && !trains.length) return true;
  return false;
}

function funnelHasCombat(){
  const feed=(S.status&&S.status.player_feed)||[];
  if(typeof isCombatFeedItem==="function") return feed.some(it=>isCombatFeedItem(it));
  return typeof hasCompletedRaid==="function"&&hasCompletedRaid();
}

function funnelTargetStep(){
  if(!statusHasVillage()) return "build_train";
  if(funnelNeedsBuildTrain()) return "build_train";
  if(S.tab!=="map"&&!funnelHasCombat()) return "map";
  if(funnelHasCombat()&&S.tab!=="reports") return "report";
  return "done";
}

function syncOnboardFunnelStep(){
  if(!isOnboardFunnel()) return null;
  const target = funnelTargetStep();
  const stored = funnelStoredStep();
  const ti = ONBOARD_FUNNEL_ORDER.indexOf(target);
  const si = ONBOARD_FUNNEL_ORDER.indexOf(stored);
  if(ti > si){
    funnelSetStep(target);
    try{ sessionStorage.removeItem(ONBOARD_FUNNEL_HIDE_KEY); }catch(_e){}
  }
  return funnelStoredStep();
}

function clearOnboardFunnelHighlights(){
  document.querySelectorAll(".onboard-funnel-highlight").forEach(el=>{
    el.classList.remove("onboard-funnel-highlight");
  });
}

function renderOnboardFunnel(){
  if(typeof isOnboardPlayActive==="function" && isOnboardPlayActive()) return;
  if(!isOnboardFunnel()) return;
  const banner = document.getElementById("onboardBanner");
  if(!banner) return;
  clearOnboardFunnelHighlights();
  const step = syncOnboardFunnelStep();
  if(step === "done" || funnelHiddenForCurrentStep()){
    banner.style.display = "none";
    return;
  }
  if(typeof isTravianShell==="function" && isTravianShell()){
    banner.style.display = "none";
    return;
  }
  const dismiss = typeof t === "function" ? t("onboard.funnel.dismiss") : "Dismiss";
  const portalBack = typeof t === "function" ? t("portal.onboard.back") : "Portal";
  let testid = "onboard-funnel-step-1";
  let body = "";
  let cta = "";
  if(step === "build_train"){
    body = typeof t === "function" ? t("onboard.funnel.step1") : "Step 1 — build or train: use Now panel or quest rail for your first squad.";
    testid = "onboard-funnel-step-1";
    const ctaBtn = document.querySelector('[data-testid="attention-primary-cta"]');
    if(ctaBtn) ctaBtn.classList.add("onboard-funnel-highlight");
    const villageTab = document.querySelector('#tabs .tab[data-tab="village"]');
    if(villageTab) villageTab.classList.add("onboard-funnel-highlight");
    const armyTab = document.querySelector('#tabs .tab[data-tab="army"]');
    if(armyTab && funnelHasSquad() === false) armyTab.classList.add("onboard-funnel-highlight");
  } else if(step === "map"){
    body = typeof t === "function" ? t("onboard.funnel.step2") : "Step 2 — squad ready: open Map to scout and raid.";
    testid = "onboard-funnel-step-2";
    const mapTab = document.querySelector('#tabs .tab[data-tab="map"]');
    if(mapTab) mapTab.classList.add("onboard-funnel-highlight");
    const mapLbl = typeof t === "function" ? t("tab.map") : "Map";
    cta = `<button type="button" class="btn sm gold onboard-funnel-map-cta" data-testid="onboard-funnel-map-cta" onclick="switchTab('map');renderOnboardFunnel();">${escHtml(mapLbl)}</button>`;
  } else if(step === "report"){
    body = typeof t === "function" ? t("onboard.funnel.step3") : "Step 3 — battle done: open Reports for proof and claim your quest reward.";
    testid = "onboard-funnel-step-3";
    const reportsTab = document.querySelector('#tabs .tab[data-tab="reports"]');
    if(reportsTab) reportsTab.classList.add("onboard-funnel-highlight");
    const ctaBtn = document.querySelector('[data-testid="taskmaster-claim-secondary"],[data-testid="taskmaster-cta"]');
    if(ctaBtn) ctaBtn.classList.add("onboard-funnel-highlight");
    const repLbl = typeof t === "function" ? t("tab.reports") : "Reports";
    cta = `<button type="button" class="btn sm gold onboard-funnel-map-cta" data-testid="onboard-funnel-reports-cta" onclick="switchTab('reports');renderOnboardFunnel();">${escHtml(repLbl)}</button>`;
  }
  banner.className = "onboard-banner onboard-funnel-banner";
  banner.dataset.testid = testid;
  banner.innerHTML =
    `<span class="onboard-banner-text" data-testid="onboard-funnel-banner">${escHtml(body)}` +
    ` <a href="/onboard.html">${escHtml(portalBack)}</a></span>` +
    cta +
    `<button type="button" class="onboard-banner-dismiss" data-testid="onboard-funnel-dismiss" aria-label="${escHtml(dismiss)}">×</button>`;
  banner.style.display = "flex";
  banner.querySelector(".onboard-banner-dismiss")?.addEventListener("click", function(){
    funnelHideStep();
    banner.style.display = "none";
    clearOnboardFunnelHighlights();
  });
}

function onboardFunnelTabSwitch(tab){
  if(!isOnboardFunnel()) return;
  if(tab === "map" && funnelStoredStep() === "map"){
    funnelSetStep("report");
    try{ sessionStorage.removeItem(ONBOARD_FUNNEL_HIDE_KEY); }catch(_e){}
  } else if(tab === "reports" && funnelStoredStep() === "report"){
    funnelSetStep("done");
    try{ sessionStorage.removeItem(ONBOARD_FUNNEL_HIDE_KEY); }catch(_e){}
  }
  setTimeout(renderOnboardFunnel, 0);
}

window.renderOnboardFunnel = renderOnboardFunnel;
window.onboardFunnelTabSwitch = onboardFunnelTabSwitch;
