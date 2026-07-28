"use strict";
async function creditCombat(){
  try{
    const feed=(S.status&&S.status.player_feed)||[];
    const combats=feed.filter(f=>f&&f.kind==="RAID_RESULT");
    const travels=typeof activeTravels==="function"?activeTravels().length:0;
    const marchReturned=S._creditTravelCount!=null&&S._creditTravelCount>travels;
    S._creditTravelCount=travels;
    if(!combats.length&&!marchReturned) return;
    const tk=combats.reduce((m,f)=>Math.max(m,Number(f.tick)||0),0);
    if(S._creditedTick===tk&&!marchReturned) return;
    S._creditedTick=tk;
    await apiGet("/api/game/reports/recent?limit=10");
    if(marchReturned&&typeof markReportsNew==="function") markReportsNew();
  }catch(_e){}
}

function updateStudioCtaVisibility(){
  const el=$("#studioCta");
  if(!el) return;
  // Owner 2026-07-22: Studio is out of scope for the player slice — gate the CTA
  // through the same vertical_slice.ui_hide mechanism that hides unfinished systems.
  const hidden=(typeof vsUiHidden==="function")&&vsUiHidden("studio");
  const qr=((S.status&&S.status.player_flow)||{}).quest_rail||{};
  const show=!hidden&&!!qr.first_combat_done;
  el.style.display=show?"inline-flex":"none";
  el.title=show?"Custom software on the same deterministic engine":"";
}

// A5 (owner: "the game eats clicks"). A silent poll fires every ~tick and
// re-renders the active tab, replacing the DOM node under the player's cursor —
// so a click that lands mid-poll hits a detached/replaced node and is dropped
// (the "click twice, the third works" symptom). While an interactive surface is
// open — a tile sheet, the More menu, a modal/combat overlay — the poll must NOT
// re-render the tab out from under it. It resumes on the next poll after close.
function interactiveOverlayOpen(){
  try{
    if(typeof hasBlockingOverlay==="function" && hasBlockingOverlay()) return true;
    if(typeof MapSelectionFSM!=="undefined" && MapSelectionFSM && MapSelectionFSM.state==="SHEET_OPEN") return true;
    const more=document.getElementById("navMoreMenu");
    if(more && !more.hidden) return true;
    if(document.querySelector(".combat-modal-overlay")) return true;
    if(document.querySelector("#gameModalRoot.open, .game-modal-box.open, .map-bottom-sheet.open")) return true;
    return false;
  }catch(_e){ return false; }
}
window.interactiveOverlayOpen=interactiveOverlayOpen;
async function refresh(silent){
  try{
    // Multi-Village Phase 1 (2026-07-13): forward the selected village so
    // status/village/etc. describe it instead of always the default-first.
    const _vSel=S.activeVillageId?("?village_id="+encodeURIComponent(S.activeVillageId)):"";
    S.status = await apiGet("/api/game/status"+_vSel);
    // i18n #32: the backend emits disabled_reason_key + params (English-SSOT fallback string);
    // resolve it in-place to locale copy here so every string-render site (village cards,
    // taskmaster dock) shows the localized reason instead of the fallback or a raw key.
    try{
      const _acts=((S.status&&S.status.player_flow)||{}).available_actions;
      if(Array.isArray(_acts)) for(const a of _acts){
        if(a&&a.disabled_reason_key&&typeof t==="function"){
          const s=t(a.disabled_reason_key, a.disabled_reason_params||{});
          if(s&&s!==a.disabled_reason_key) a.disabled_reason=s;
        }
      }
    }catch(_e){}
    if(statusHasVillage()){
      try{ S.uiHome = await apiGet("/api/game/ui/home"); }catch(_e){ S.uiHome=null; }
    } else {
      S.uiHome=null;
    }
    if(!statusHasVillage()){
      const pf=(S.status&&S.status.player_flow)||{};
      if((pf.phase==="spawn" || !S.status.village_id) && !S._repairingVillage){
        await repairMissingVillage();
        return;
      }
    } else if(S.sess && S.status.village_id){
      S.sess.village_id=S.status.village_id;
      try{ localStorage.setItem(SKEY, JSON.stringify(S.sess)); }catch(_e){}
    }
    notifyRejection();
    clampSquadSelection();
    const vs=(S.status&&S.status.vertical_slice)||{};
    if(vs.enabled) document.body.classList.add("vs-mode");
    else document.body.classList.remove("vs-mode");
    await creditCombat();
    detectReportsAttention();
    if(typeof detectArrivedCombatReplay==="function") detectArrivedCombatReplay();
    if(typeof detectCombatVictoryReplay==="function") detectCombatVictoryReplay();
    const _tk=(S.status&&S.status.tick)||0;
    if(S._lastTick===_tk){ S._stall=(S._stall||0)+1; } else { S._stall=0; S._lastTick=_tk; }
    if(typeof observeTickPulse==="function") observeTickPulse(_tk);
    renderTop();
    updateStudioCtaVisibility();
    if(typeof renderTaskmasterDock==="function") renderTaskmasterDock();
    if(typeof renderActiveOrders==="function") renderActiveOrders();
    if(typeof renderBuildQueueDock==="function") renderBuildQueueDock();
    if(typeof refreshDefense==="function") await refreshDefense();
    if(typeof renderDefenseWarningBanner==="function") renderDefenseWarningBanner();
    if(typeof renderMarchesDock==="function") renderMarchesDock();
    if(typeof defenseMarchesRowHook==="function") defenseMarchesRowHook();
    if(typeof applyDockNavGate==="function") applyDockNavGate();
    applySessionTempo();
    if(S.useLegacyStrips){
      renderFlowBoard();
      if(statusHasVillage()){
        renderRetentionSurface();
        renderSocialSurface();
        renderContentArc();
        renderMidgameSurface();
        renderSeasonAllianceSurface();
        renderGovernanceSurface();
      } else {
        ["retentionStrip","socialStrip","actBadge","midgameStrip","seasonStrip","govStrip"].forEach(id=>{
          const e=$("#"+id); if(e) e.style.display="none";
        });
      }
      renderFirstSessionPanels();
    } else {
      const leg=$(".legacy-strips"); if(leg) leg.style.display="none";
      renderGameShell();
    }
    checkVictoryMoment();
    if(typeof checkDefeatMoment==="function") checkDefeatMoment();
    resetInactivityTimer();
    if(typeof renderOnboardPlay==="function") renderOnboardPlay();
    if(typeof renderOnboardFunnel==="function") renderOnboardFunnel();
    if(typeof renderFirstDayChecklist==="function") renderFirstDayChecklist();
    if(typeof renderVsProgressWidget==="function") renderVsProgressWidget();
    if(typeof renderNotificationBell==="function") renderNotificationBell();
    if(typeof onRefreshJuice==="function") onRefreshJuice();
    if(typeof refreshDefenseTacticPanel==="function") refreshDefenseTacticPanel();
    if(typeof refreshExpeditionUi==="function") refreshExpeditionUi();
  // A5: a silent poll must not re-render the active tab while an interactive
  // surface is open — that replaces the node under the cursor and eats the click.
  // Defer; the next poll after the overlay closes renders the fresh state (and
  // close handlers re-render explicitly). A user-driven refresh (silent=false)
  // always renders — the player asked for the result.
  if(silent && interactiveOverlayOpen()){
    S._tabRenderDeferred = true;
  } else {
    S._tabRenderDeferred = false;
    if(S.tab==="village") renderVillage();
    else if(S.tab==="army") renderArmy();
    else if(S.tab==="reports" && !(typeof isTravianShell==="function" && isTravianShell())) renderReports();
    else if(S.tab==="map") renderMap();
    else if(S.tab==="research"&&typeof renderResearchPanelPage==="function") renderResearchPanelPage();
    else if(S.tab==="expedition"&&typeof renderExpeditionPanel==="function") renderExpeditionPanel();
  }
    if(typeof renderSpawnOverlay==="function") renderSpawnOverlay();
    if(typeof renderNextActionChip==="function") renderNextActionChip();
    refreshQuestBadge();
    refreshReportsBadge();
    loadOnboarding();
  }catch(e){ if(!silent) toast(t("common.refreshFailed",{msg:e.message}), true); }
}

// Multi-Village Phase 1 (2026-07-13): switch which owned village is active.
async function switchActiveVillage(villageId){
  const current=(S.status&&S.status.village_id)||null;
  if(!villageId||villageId===current) return;
  if(busyGate()) return;
  S.busy=true;
  try{
    S.activeVillageId=villageId;
    await refresh(true);
  }catch(e){ toast(t("common.refreshFailed",{msg:e.message}), true); }
  finally{ S.busy=false; }
}

async function doFlowAction(a){
  if(!a) return;
  if(a.tab&&!a.api){
    switchTab(String(a.tab));
    if(a.building&&typeof selectBuildingPlot==="function") setTimeout(()=>selectBuildingPlot(String(a.building)),120);
    return;
  }
  if(!a.api) return;
  if(!statusHasVillage()){
    toast(t("common.needVillageFirst"), true);
    await repairMissingVillage();
    return;
  }
  if(typeof interceptScoutFlowAction==="function") interceptScoutFlowAction(a);
  if(typeof interceptRaidFlowAction==="function"&&interceptRaidFlowAction(a)) return;
  if(typeof interceptDungeonEnterFlowAction==="function"&&interceptDungeonEnterFlowAction(a)) return;
  if(busyGate()) return; S.busy=true;
  const api=String(a.api||"");
  try{
    const q=a.query||{}; const qs=Object.keys(q).map(k=>encodeURIComponent(k)+"="+encodeURIComponent(q[k])).join("&");
    const url=api+(qs?("?"+qs):"");
    const r=await apiPostConfirm(url, a.payload||{});
    if(!r.ok) return;
    toast(t("common.actionSent",{label:resolveLabel(a)||t("common.action")}));
    if(/\/quick\/scout/.test(api)){
      await refresh(true);
      if(typeof detectCombatVictoryReplay==="function") detectCombatVictoryReplay();
      const deck=(S.status&&Array.isArray(S.status.target_deck))?S.status.target_deck:[];
      const top=deck.find(t=>t&&t.action_kind==="raid")||deck[0];
      if(top&&String(top.action_kind||"")==="raid") toast(t("map.scoutReadyRaid"));
      if(S.tab==="map"&&typeof renderMap==="function") await renderMap();
    } else if(/\/quests\/claim/.test(api)){
      // Round 6 KROK 1 (per-quest): mark the target quest locally so all
      // claim CTAs vanish before the 2.4s server-refresh window. Marking also
      // fires from the taskmaster + next-action-chip onclick handlers as a
      // belt-and-suspenders (doFlowAction may take an early-return path).
      const _qid = (a.payload && a.payload.quest_id) || null;
      if(_qid && typeof markQuestClaimedLocally==="function") markQuestClaimedLocally(_qid);
      await refresh(true);
      toast(t("quests.rewardClaimed"));
      if(typeof renderTaskmasterDock==="function") renderTaskmasterDock();
      if(typeof renderNextActionChip==="function") renderNextActionChip();
      refreshQuestBadge();
    } else if(/\/quick\/(build|train)/.test(api)){
      if(typeof registerPendingOrder==="function"){
        const kind=/\/quick\/build/.test(api)?"build":"train";
        const key=String((a.query&&a.query.building)||(a.payload&&a.payload.unit)||"");
        const label=(kind==="build"&&typeof bldName==="function"&&bldName(key))||resolveLabel(a)||key;
        registerPendingOrder(kind, key, label);
      }
      setTimeout(()=>refresh(true),900);
    } else {
      setTimeout(async()=>{
        try{
          await refresh(true);
          if(S.tab==="map"&&typeof renderMap==="function") await renderMap();
        }catch(_e){}
      },1200);
    }
  }catch(e){ toast((a.label||t("common.action"))+": "+e.message, true); }
  finally{ S.busy=false; }
}

function switchTab(name){
  // A scene must open at its top — the primary CTA is above the fold, and scroll from the
  // previous scene must not leak in. Modals (quests/market/...) keep the scroll: they overlay.
  const prevTab=S.tab;
  const resetSceneScroll=()=>{
    if(prevTab===name) return;
    window.scrollTo(0,0);
    const sc=document.scrollingElement; if(sc) sc.scrollTop=0;
    const wrap=document.querySelector(".wrap.game-wrap"); if(wrap) wrap.scrollTop=0;
  };
  // The Fields/Village toggle is relocated into the persistent edge panel on mobile; it is
  // village-only, so drop it when leaving the village scene (village re-creates it on render).
  if(name==="map"||name==="army"||name==="reports"){
    document.querySelectorAll(".travian-edge-panel > .village-view-dock").forEach(n=>n.remove());
  }
  if(name==="quests"){
    if(typeof openQuestsModal==="function") openQuestsModal();
    return;
  }
  if(name==="market"){
    if(typeof openMarketModal==="function") openMarketModal();
    return;
  }
  if(name==="kingdom"){
    if(typeof openKingdomHubModal==="function") openKingdomHubModal();
    return;
  }
  if(name==="alliance"){
    if(typeof openAllianceHubModal==="function") openAllianceHubModal();
    return;
  }
  if(name==="reports"){
    S.tab=name;
    try{ localStorage.setItem("aurion.tab.v1", name); }catch(_e){}
    resetSceneScroll();
    if(typeof applySceneChrome==="function") applySceneChrome(name);
    if(typeof closeGameModal==="function") closeGameModal();
    if(typeof closeCombatModal==="function") closeCombatModal();
    if(typeof closeMapBottomSheet==="function") closeMapBottomSheet();
    clearReportsNew();
    document.querySelectorAll("#tabs .tab[data-tab]").forEach(t=>t.classList.toggle("on", t.dataset.tab===name));
    renderReports();
    if(typeof renderGameShell==="function") renderGameShell();
    if(typeof onboardFunnelTabSwitch==="function") onboardFunnelTabSwitch(name);
    return;
  }
  S.tab=name;
  // CONTRACT art.3 (2026-07-17): the scene survives a page refresh — a
  // refresh mid-map must land back on the map (where the persisted tile
  // selection re-projects), not dump the player into the village.
  try{ localStorage.setItem("aurion.tab.v1", name); }catch(_e){}
  resetSceneScroll();
  if(typeof applySceneChrome==="function") applySceneChrome(name);
  if(name!=="village") closeBuildingInspector();
  if(typeof closeGameModal==="function") closeGameModal();
  // A "Raid" CTA opens the combat modal over the whole UI; if the player
  // navigates away without confirming, the modal must not sit there
  // blocking the rest of the CTAs. Symmetric to closeGameModal above.
  if(typeof closeCombatModal==="function") closeCombatModal();
  if(name==="reports") clearReportsNew();
  document.querySelectorAll("#tabs .tab[data-tab]").forEach(t=>t.classList.toggle("on", t.dataset.tab===name));
  if(name==="village") renderVillage();
  else if(name==="map"){
    if(typeof ensureMapCenteredOnMission==="function") ensureMapCenteredOnMission();
    renderMap();
  }
  else if(name==="army") renderArmy();
  else if(name==="reports") renderReports();
  else if(name==="research"&&typeof renderResearchPanelPage==="function") renderResearchPanelPage();
  else if(name==="expedition"&&typeof renderExpeditionPanel==="function") renderExpeditionPanel();
  if(typeof renderGameShell==="function") renderGameShell();
  if(typeof onboardFunnelTabSwitch==="function") onboardFunnelTabSwitch(name);
  if(typeof renderOnboardPlay==="function") setTimeout(renderOnboardPlay, 60);
  if(name==="quests") S._inspectorQuestFocus=true;
  else S._inspectorQuestFocus=false;
  if(name!=="village") S._showResearchInspector=false;
}

document.getElementById("tabs").addEventListener("click",e=>{
  const modalBtn=e.target.closest("[data-modal]");
  if(modalBtn){
    const m=modalBtn.dataset.modal;
    if(m==="quests"&&typeof openQuestsModal==="function") openQuestsModal();
    else if(m==="market"&&typeof openMarketModal==="function") openMarketModal();
    else if(m==="expedition"&&typeof openExpeditionHallModal==="function") openExpeditionHallModal();
    else if(m==="research"&&typeof openResearchHallModal==="function") openResearchHallModal();
    else if(m==="kingdom"&&typeof openKingdomHubModal==="function") openKingdomHubModal();
    return;
  }
  const t=e.target.closest(".tab[data-tab]");
  if(t) switchTab(t.dataset.tab);
});
window.questCta=questCta; window.doScout=doScout; window.doTravel=doTravel; window.doRaid=doRaid; window.doAttackNpc=doAttackNpc; window.doFlowAction=doFlowAction; window.doRecruitHero=doRecruitHero;
window.doSetDefaultDefenseTactic=typeof doSetDefaultDefenseTactic==="function"?doSetDefaultDefenseTactic:undefined;
window.openReplayViewer=typeof openReplayViewer==="function"?openReplayViewer:undefined;
window.centerMapOnTile=centerMapOnTile;
window.centerMapOnGuide=centerMapOnGuide;
window.dismissVictory=dismissVictory;
window.S=S;
window.onbAck=onbAck; window.onbFocus=onbFocus; window.onbHide=onbHide; window.onbGoal=onbGoal;

function aurionRerender(){
  applyStaticI18n();
  if(!S.sess) return;
  renderTop();
  if(S.useLegacyStrips){
    renderFlowBoard();
    renderFirstSessionPanels();
    renderCoach();
  } else {
    renderGameShell();
  }
  if(S.tab==="village") renderVillage();
  else if(S.tab==="army") renderArmy();
  else if(S.tab==="map") renderMap();
  else if(S.tab==="quests") renderQuests();
  else if(S.tab==="market") renderMarket();
  else if(S.tab==="reports") renderReports();
}
window.aurionRerender=aurionRerender;

boot();
