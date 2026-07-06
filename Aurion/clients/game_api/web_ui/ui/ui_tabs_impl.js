/* AURION TAB NAV (v8)
   Exposes already-existing UI panels via a stable 5-tab shell.
   Implementation: move existing DOM nodes into travian slots; no rewrites.
*/
(function(){
  // v95: Village-first in PLAY mode (classic strategy feel). Map remains a core tab,
  // but the first paint should show buildings + upgrades, not a tool panel.
  const T={inited:false,active:"map",more:"alliance"};
  const $=id=>window.__AURION_$(id);

  function clear(n){ if(!n) return; while(n.firstChild) n.removeChild(n.firstChild); }
  function show(n){ if(n) n.style.display=""; }
  function hide(n){ if(n) n.style.display="none"; }
  function move(id,slot,forceShow=true){ const el=$(id); if(!el||!slot) return; if(forceShow) show(el); slot.appendChild(el); }
function updateMoreTabVisibility() {
  // Safety guard: older builds called this but it was missing, crashing the whole UI.
  // "More" tab is always available (debug/tools), so default to visible if present.
  try {
    const ids = ["tabMore", "btnTabMore", "tab_more", "btn_more", "moreTab"];
    for (const id of ids) {
      const el = $(id);
      if (el) {
        show(el);
      }
    }
  } catch (e) {}
}

// Defensive export: a couple of click paths (and some browsers with aggressive
// caching) can end up calling this from outside the IIFE. Keep it reachable.
if (typeof window.updateMoreTabVisibility !== "function") {
  window.updateMoreTabVisibility = updateMoreTabVisibility;
}

  function setActiveBtn(tab){
    ["map","village","inbox","reports","leaderboard","more"].forEach(t=>{
      const b=$("tab_"+t);
      if(!b) return;
      if(t===tab) b.classList.add("active"); else b.classList.remove("active");
    });
  }

  function mkCard(title){
    const d=document.createElement("div");
    d.className="travianCard";
    const h=document.createElement("h3");
    h.textContent=title;
    d.appendChild(h);
    return d;
  }

  function mkMoreMenu(){
    const card=mkCard("More");
    card.id = "moreMenuCard";
    const row=document.createElement("div");
    row.className="compactRow";
    row.style.marginTop="6px";
    // KROK 79: Advanced panels appear only when Dev mode is enabled.
    const isDevMode = (typeof uiGetMode === 'function' ? uiGetMode() : 'play') === 'dev';
    const itemsAll=[
      ['quests','Quests'],
      ['market','Market'],
      ['alliance','Alliance'],
      ['inventory','Inventory'],
      ['dungeons','Dungeons'],
      ['expeditions','Expeditions'],
      ['wallet','Wallet'],
      ['regions','Regions'],
      ['crafting','Crafting'],
      ['shop','Shop'],
      ['activity','Activity'],
      ['tick','Tick delta'],
      ['villages','Villages'],
      ['doctor','Doctor'],
      ['season_meta','Season / Meta'],
      ['research_meta','Research Effects'],
      ['demo_60s','Demo 60s'],
    ];
    // PLAY mode must not be a graveyard of gated / dev-only panels.
    // Keep a minimal, playable surface in PLAY; expose everything in DEV.
    const itemsPlay=[
      ['quests','Quests'],
      ['market','Market'],
      ['alliance','Alliance'],
      ['inventory','Inventory'],
      ['dungeons','Dungeons'],
      ['expeditions','Expeditions'],
    ];
    const items = isDevMode ? itemsAll : itemsPlay;
    if (isDevMode || window.__devToolsShown){
      items.push(['ops','Ops (Mafia)']);
      items.push(['dev','Dev']);
    }
    items.forEach(([k,label])=>{
      const b=document.createElement("button");
      b.textContent=label;
      b.dataset.more=k;
      b.onclick=()=>window.travianMore(k);
      row.appendChild(b);
    });
    const hint=document.createElement("div");
    hint.className="small";
    hint.style.marginTop="8px";
    hint.style.opacity=".85";
    hint.textContent="These panels already exist in the build; this just exposes them cleanly.";
    card.appendChild(row);
    card.appendChild(hint);
    return card;
  }

  function setMoreActive(view){
    const slot=$("travianMapSlot");
    if(!slot) return;
    slot.querySelectorAll("button[data-more]").forEach(b=>{
      b.style.borderWidth = (b.dataset.more===view?"2px":"1px");
    });
  }

  function ensure(){
    if(T.inited) return;
    T.inited=true;
    const root=$("travianRoot");
    if(root) {
      root.style.display="";
      // Setup strategy layout if not already done
      if (typeof setupTravianLayout === 'function' && !window.__travianLayoutApplied) {
        try { setupTravianLayout(); } catch(e) {}
      }
    }
    // Hide beta open card in PLAY mode
    const mode = (typeof uiGetMode === 'function') ? uiGetMode() : 'play';
    if (mode !== 'dev') {
      try{ const c=$("betaOpenCard"); if(c) c.style.display="none"; }catch(e){}
    }
    try{ const pc=$("playCard"); if(pc) pc.style.display=""; }catch(e){}
  }

  // P91: Auto-enter the game shell safely.
  // Regression fixed: P90 used a load+setTimeout(0) which can run before
  // the tab surface exists; that yields a blank/half UI and breaks first click.
  function autoEnterGameShellSafe(){
    const mode = (typeof uiGetMode === 'function') ? uiGetMode() : 'play';
    if (mode === 'dev') return;

    let tries = 0;
    const maxTries = 180;
    const tick = () => {
      tries += 1;
      try {
        // Ensure the tab DOM exists.
        ensure();
        const mapSlot = $("travianMapSlot");
        const sideSlot = $("travianSideSlot");
        const playCard = $("playCard");
        if (playCard && playCard.style && playCard.style.display === 'none') {
          return; // Not in play surface.
        }
        if (!mapSlot || !sideSlot) {
          if (tries < maxTries) return requestAnimationFrame(tick);
          return;
        }
        if (typeof window.travianTab === 'function') {
          // v95: Village-first for onboarding / player-belief.
          window.travianTab('map');
        }
      } catch (_e) {
        if (tries < maxTries) return requestAnimationFrame(tick);
      }
    };
    requestAnimationFrame(tick);
  }
  if (!window.__aurionAutoShellInstalled) {
    window.__aurionAutoShellInstalled = true;
    window.addEventListener('DOMContentLoaded', autoEnterGameShellSafe);
  }

  function tabMap(){
    const mapSlot=$("travianMapSlot");
    const sideSlot=$("travianSideSlot");
    clear(mapSlot); clear(sideSlot);
    move("mapCard", mapSlot);
    // keep action bar visible (already sticky at bottom)
    move("tileActionCard", sideSlot);
    move("quickActionsCard", sideSlot);
    move("proofStripCard", sideSlot);
    move("markerListCard", sideSlot);
    move("weeklyQuestCard", sideSlot);

    // v175: Player-belief surface
    // Requirement: when the player enters the game, map is visible AND the first quest CTA
    // is visible immediately (without switching tabs). Keep it on the side slot.
    move("firstQuestPanel", sideSlot, true);
  }

  function tabVillage(){
    const mapSlot=$("travianMapSlot");
    const sideSlot=$("travianSideSlot");
    clear(mapSlot); clear(sideSlot);

    // v95: Village-first surface should look like a "scene" + build board.
    // Keep only ONE village surface in the main slot to avoid dashboard feel.
    move("villageHomeCard", mapSlot);

    // Guidance in the side slot.
    move("tutorialCard", sideSlot, true);
    move("happyPathCard", sideSlot);
    move("tickSummaryCard", sideSlot);

    // v175: Keep the first quest CTA visible even when village is the active tab.
    // (The quest panel is a standalone card; it can live in the side slot.)
    move("firstQuestPanel", sideSlot, true);

    // v183: Keep quick actions accessible even if player flips to Village.
    // (This is UI-only; actions resolve via existing map command templates.)
    move("quickActionsCard", sideSlot);
    move("proofStripCard", sideSlot);

    // Best-effort: refresh the village scene / build board (UI-only).
    try{ if (typeof window.__ui_village_renderBuildBoard === 'function' && window.__lastStatus) window.__ui_village_renderBuildBoard(window.__lastStatus); }catch(e){}
  }

  function tabInbox(){
    const mapSlot=$("travianMapSlot");
    const sideSlot=$("travianSideSlot");
    clear(mapSlot); clear(sideSlot);

    // V8: compatibility tab id, player-facing purpose = Quests.
    move("firstQuestPanel", mapSlot, true);
    move("tutorialCard", mapSlot, true);
    move("questsCard", mapSlot, true);
    move("weeklyQuestCard", sideSlot, true);
    move("dailyQuestCard", sideSlot, true);
    move("inboxWrap", sideSlot);
    move("feedWrap", sideSlot);

    try{ if(typeof loadQuests === 'function') loadQuests(); }catch(e){}
    try{ if(typeof loadInbox === 'function') loadInbox(); }catch(e){}
  }

  function tabReports(){
    const mapSlot=$("travianMapSlot");
    const sideSlot=$("travianSideSlot");
    clear(mapSlot); clear(sideSlot);
    move("reportsWrap", mapSlot);
    // show last report / events if present
    move("homeLastReport", sideSlot, true);
    move("homeEvents", sideSlot, true);
    move("homeQueues", sideSlot, true);
  }

  function tabLeaderboard(){
    const mapSlot=$("travianMapSlot");
    const sideSlot=$("travianSideSlot");
    const leaderboardSlot=$("travianLeaderboardSlot");
    clear(mapSlot); clear(sideSlot);
    if(leaderboardSlot) clear(leaderboardSlot);
    if(leaderboardSlot) leaderboardSlot.style.display="";
    if(mapSlot) mapSlot.style.display="none";
    if(sideSlot) sideSlot.style.display="none";
    // KROK 41: Mark leaderboard as opened
    try { window.__questLeaderboardOpened = true; } catch(e) {}
    // Load leaderboard data
    try{ if(typeof loadLeaderboard==="function") loadLeaderboard(); }catch(e){}
  }

  function tabMore(){
    const mapSlot=$("travianMapSlot");
    const sideSlot=$("travianSideSlot");
    const leaderboardSlot=$("travianLeaderboardSlot");
    clear(mapSlot); clear(sideSlot);
    if(leaderboardSlot) leaderboardSlot.style.display="none";
    if(mapSlot) mapSlot.style.display="";
    if(sideSlot) sideSlot.style.display="";
    const menu=mkMoreMenu();
    mapSlot.appendChild(menu);
    const host=document.createElement("div");
    host.id="travianMoreHost";
    mapSlot.appendChild(host);

    const quick=mkCard("Quick");
    const r=document.createElement("div");
    r.className="compactRow";
    r.innerHTML='<button onclick="refreshAll()">Refresh</button><button onclick="loadHealth()">Health</button><button onclick="loadCatalog()">Costs</button><button onclick=\"toggleDevTools\(\)\">Dev tools</button>';
    quick.appendChild(r);
    sideSlot.appendChild(quick);

    window.travianMore(T.more);
  }

  window.travianMore=function(view){
    ensure();
    T.more=view||"quests";
    const host=$("travianMoreHost");
    if(!host) return;
    clear(host);

    // some boxes are hidden by default; toggle if needed
    const inv=$("inventoryBox"); if(inv) inv.style.display="none";
    const dng=$("dungeonBox"); if(dng) dng.style.display="none";
    const exp=$("expeditionBox"); if(exp) exp.style.display="none";

    function put(id, makeVisible=false){
      const el=$(id);
      if(!el) return;
      if(makeVisible) el.style.display="";
      move(id, host);
    }

    if(T.more==="quests"){ put("tutorialCard", true); put("questsCard", true); }
    else if(T.more==="market"){ put("marketCard"); }
    else if(T.more==="alliance"){ put("allianceCard"); }
    else if(T.more==="inventory"){ put("inventoryBox", true); }
    else if(T.more==="dungeons"){ 
      put("dungeonBox", true); 
      // KROK 58: Auto-load dungeons when viewing
      try{ if(typeof window.__ui_dungeon_refresh==="function") {
        const st = window.__lastStatus || {};
        window.__ui_dungeon_refresh(st);
      } else if(typeof loadDungeonsV1==="function") loadDungeonsV1(); }catch(e){}
    }
    else if(T.more==="expeditions"){ 
      put("expeditionBox", true); 
      // KROK 59: Auto-load expeditions when viewing
      try{ if(typeof window.__ui_expedition_refresh==="function") {
        const st = window.__lastStatus || {};
        window.__ui_expedition_refresh(st);
      } }catch(e){}
    }
    else if(T.more==="wallet"){ put("walletCard"); try{ if(typeof loadWallet==="function") loadWallet(); }catch(e){} }
    else if(T.more==="regions"){ put("regionsCard"); try{ if(typeof loadRegions==="function") loadRegions(); }catch(e){} }
    else if(T.more==="crafting"){ put("craftingCard"); try{ if(typeof loadCrafting==="function") loadCrafting(); }catch(e){} }
    else if(T.more==="shop"){ put("shopCard"); try{ if(typeof loadShop==="function") loadShop(); }catch(e){} }
    else if(T.more==="activity"){ put("activityCard"); }
    else if(T.more==="tick"){ put("tickSummaryCard"); }
    else if(T.more==="villages"){ put("villagesCard"); }
    else if(T.more==="doctor"){ put("doctorWrap"); }
    else if(T.more==="season_meta"){ 
      put("seasonMetaCard", true);
      // Auto-load when viewing
      try{ if(typeof window.__ui_season_meta_render==="function") {
        window.__ui_season_meta_render();
      } }catch(e){}
    }
    else if(T.more==="research_meta"){ 
      put("researchMetaCard", true);
      // Auto-load when viewing
      try{ if(typeof window.__ui_research_meta_render==="function") {
        window.__ui_research_meta_render();
      } }catch(e){}
    }
    else if(T.more==="ops"){ put("mafiaCard"); }
    else if(T.more==="dev"){ put("devConsoleBox"); put("determinismCard"); put("seasonBox"); put("balanceDevCard");; }
    else { put("questsCard"); }

    setMoreActive(T.more);

    // best-effort: refresh the panel's data
    try{
      if(T.more==="inventory" && typeof loadInventory==="function") loadInventory();
      if(T.more==="market" && typeof marketRefresh==="function") marketRefresh();
      if(T.more==="alliance" && typeof loadAlliance==="function") loadAlliance();
      if(T.more==="quests" && typeof loadQuests==="function") loadQuests();
      if(T.more==="activity" && typeof loadRecentActivity==="function") loadRecentActivity();
    }catch(e){}
  };


  // --- Game HUD + Dev tools (v21) ---
  window.__devToolsShown = false;
  function setDevToolsShown(v){
    window.__devToolsShown = !!v;
    try{ document.body.classList.toggle('devOn', window.__devToolsShown); }catch(e){}
  }
  window.toggleDevTools=function(){
    setDevToolsShown(!window.__devToolsShown);
    try{ if(T.active==='more') tabMore(); }catch(e){}
  };
  // Enable dev tools via URL param ?dev=1
  try{
    const u = new URL(window.location.href);
    if (u.searchParams.get('dev') === '1') setDevToolsShown(true);
  }catch(e){}


  function _hudP(label, val){
    return `<span class="hudPill"><b>${label}</b> ${escapeHtml(String(val))}</span>`;
  }

  window.updateTravianTopFromStatus=function(d){
    try{
      const w=(d&&d.world)||{};
      const v=(d&&d.village)||{};
      const tickEl=window.__AURION_$('travianTick');
      if(tickEl) tickEl.textContent = `Tick: ${Number(w.tick||0)}`;
      const resEl=window.__AURION_$('travianRes');
      if(!resEl) return;
      const r = (v && v.resources) ? v.resources : (d && d.resources) ? d.resources : {};
      const wood = Number(r.wood||0);
      const clay = Number(r.clay||0);
      const iron = Number(r.iron||0);
      const food = Number(r.food||r.crop||0);
      let html = `<div class="hudRow">` + _hudP('W', wood) + _hudP('C', clay) + _hudP('I', iron) + _hudP('F', food);
      try{
        const vv = v.villagers || {};
        if(vv && typeof vv==='object' && vv.total!=null){
          html += _hudP('👥', Number(vv.total||0));
        }
      }catch(e){}
      // v108: Build queue pill (best-effort)
      try{
        const q0 = (d && d.ui && d.ui.build_queue) ? d.ui.build_queue : null;
        let q = null;
        if (Array.isArray(q0) && q0.length) q = q0[0];
        else if (q0 && typeof q0 === "object") q = q0;
        if (q && (q.building || q.key || q.name)) {
          const b = String(q.building || q.key || q.name);
          const rem = Number(q.remaining_ticks != null ? q.remaining_ticks : (q.eta_ticks != null ? q.eta_ticks : (q.eta != null ? q.eta : 0)));
          html += _hudP("⏳", `${b} ${rem}t`);
        }
      }catch(e){}

      html += `</div>`;
      resEl.innerHTML = html;
      
      // KROK 16: Update Play HUD metrics
      try {
        const powerEl = window.__AURION_$('playHudPower');
        const incomeEl = window.__AURION_$('playHudIncome');
        const nextGoalEl = window.__AURION_$('playHudNextGoal');
        const weeklyScoreEl = window.__AURION_$('playHudWeeklyScore');
        
        if (powerEl && typeof window.__ui_state_calcPower === 'function') {
          const power = window.__ui_state_calcPower(d);
          powerEl.textContent = `Power: ${power}`;
        }
        
        if (incomeEl && typeof window.__ui_state_calcIncome === 'function') {
          const income = window.__ui_state_calcIncome(d);
          incomeEl.textContent = `Income: W${income.wood} C${income.clay} I${income.iron} F${income.food}`;
        }
        
        if (nextGoalEl && typeof window.__ui_state_getNextGoal === 'function') {
          const goal = window.__ui_state_getNextGoal(d);
          nextGoalEl.textContent = `Next: ${goal}`;
        }
        
        // KROK 72: Weekly score
        // KROK 91: Weekly badges
        // KROK 119: Weekly badge progress bars
        if (weeklyScoreEl && typeof window.__ui_state_calcWeeklyScore === 'function') {
          const weeklyScore = window.__ui_state_calcWeeklyScore(d);
          const stats = (d.stats && d.stats.weekly) || {};
          const badges = (d.stats && d.stats.weekly_badges) || [];
          // KROK 133: Weekly badge thresholds (single source of truth)
          const thresholds = (d.stats && d.stats.weekly_thresholds) || {};
          
          // KROK 119: Progress bars for 4 badges
          const badgeThresholds = {
            "Raider":  { stat: "raid_wins",       threshold: Number(thresholds.raid_wins || 5) },
            "Delver":  { stat: "dungeon_clears",  threshold: Number(thresholds.dungeon_clears || 3) },
            "Trader":  { stat: "trades",          threshold: Number(thresholds.trades || 10) },
            "Citizen": { stat: "votes",           threshold: Number(thresholds.votes || 5) }
          };
          
          let badgeHtml = `<div style="font-weight:600; margin-bottom:4px;">Weekly Progress:</div>`;
          for (const [badgeName, config] of Object.entries(badgeThresholds)) {
            const current = Number(stats[config.stat] || 0);
            const threshold = config.threshold;
            const progress = Math.min(100, (current / threshold) * 100);
            const earned = badges.includes(badgeName);
            
            badgeHtml += `<div style="margin-bottom:3px; font-size:11px;">`;
            badgeHtml += `<div style="display:flex; align-items:center; gap:6px;">`;
            badgeHtml += `<span style="min-width:60px; ${earned ? 'color:#7ee787; font-weight:600;' : ''}">${badgeName}:</span>`;
            badgeHtml += `<div style="flex:1; height:12px; background:rgba(0,0,0,0.3); border-radius:6px; overflow:hidden;">`;
            badgeHtml += `<div style="height:100%; width:${progress}%; background:${earned ? '#7ee787' : '#fa0'}; transition:width 0.3s;"></div>`;
            badgeHtml += `</div>`;
            badgeHtml += `<span style="min-width:40px; text-align:right; font-size:10px; opacity:.8;">${current}/${threshold}</span>`;
            badgeHtml += `</div>`;
            badgeHtml += `</div>`;
          }
          
          weeklyScoreEl.innerHTML = badgeHtml;
          
          // KROK 138: Daily + Weekly goals (retention HUD)
          let goalsHtml = '';
          
          // Daily goal: daily_quest comes from /api/game/state (ui_daily.js uses d.daily_quest)
          const dailyQuest = (d && d.daily_quest && typeof d.daily_quest === 'object') ? d.daily_quest : null;
          if (dailyQuest) {
            const dailyTitle = String(dailyQuest.title || "Complete daily objective");
            goalsHtml += `<div style="font-size:11px; margin-top:8px; padding:6px; background:rgba(126,231,135,0.1); border:1px solid #7ee787; border-radius:4px;">`;
            goalsHtml += `<div style="font-weight:600; color:#7ee787; margin-bottom:2px;">Daily:</div>`;
            goalsHtml += `<div style="opacity:.9;">${escapeHtml(dailyTitle)}</div>`;
            goalsHtml += `</div>`;
          }
          
          // Weekly goal: Next badge in reach
          let nextBadge = null;
          let nextBadgeProgress = null;
          for (const [badgeName, config] of Object.entries(badgeThresholds)) {
            if (badges.includes(badgeName)) continue; // Already earned
            const current = Number(stats[config.stat] || 0);
            const threshold = config.threshold;
            if (current < threshold) {
              const remaining = threshold - current;
              if (!nextBadge || remaining < nextBadgeProgress) {
                nextBadge = badgeName;
                nextBadgeProgress = remaining;
              }
            }
          }
          if (nextBadge) {
            const badgeConfig = badgeThresholds[nextBadge];
            const current = Number(stats[badgeConfig.stat] || 0);
            const threshold = badgeConfig.threshold;
            goalsHtml += `<div style="font-size:11px; margin-top:6px; padding:6px; background:rgba(255,200,0,0.1); border:1px solid #fa0; border-radius:4px;">`;
            goalsHtml += `<div style="font-weight:600; color:#fa0; margin-bottom:2px;">Weekly:</div>`;
            goalsHtml += `<div style="opacity:.9;">Next badge: ${escapeHtml(nextBadge)} (${current}/${threshold}, ${nextBadgeProgress} remaining)</div>`;
            goalsHtml += `</div>`;
          }
          
          if (goalsHtml) {
            weeklyScoreEl.innerHTML += goalsHtml;
          }
        }
      } catch(e) {
        // Fail silently for HUD updates
        // KROK 136: Doctor log for debugging UI failures
        if (typeof uiDoctorLog === 'function') {
          uiDoctorLog('HUD weekly render failed: ' + e);
        }
      }
    }catch(e){}
  };

  window.updateTravianTopbar=function(){
    try{
      const d = window.__lastStatus;
      if(d) window.updateTravianTopFromStatus(d);
    }catch(e){}
  };

  window.__vsHighlightId = null;
  function _highlightIdForStepKey(k){
    if(k==='register') return 'registerBox';
    if(k==='build_farm') return 'cbBuildBtn';
    if(k==='train_units') return 'cbTrainBtn';
    if(k==='attack_npc') return 'cbAttackBtn';
    if(k==='salvage') return 'inventoryBox';
    if(k==='craft') return 'forgeWrap';
    return null;
  }

  function applyVsHighlight(){
    const id = window.__vsHighlightId;
    if(!id) return;
    const el = window.__AURION_$(id);
    if(!el) return;
    el.classList.add('tvHighlight');
    setTimeout(()=>{ try{ el.classList.remove('tvHighlight'); }catch(e){} }, 2500);
  }

  // KROK 24: More tab handler (legacy, kept for compatibility)
  function tabMoreLegacy(view){
    const mapSlot=$("travianMapSlot");
    const sideSlot=$("travianSideSlot");
    clear(mapSlot); clear(sideSlot);
    
    const moreCard=$("moreCard");
    if(moreCard) moreCard.style.display="";
    
    const moreContent=$("moreContent");
    if(!moreContent) return;
    
    // Set active tab button
    ["alliance","market","season","dao","daily"].forEach(t=>{
      const b=$("moreTab_"+t);
      if(b){
        if(t===view) b.classList.add("active");
        else b.classList.remove("active");
      }
    });
    
    // Load content based on view
    if(view==="alliance"){
      const allianceCard=$("allianceCard");
      if(allianceCard) moreContent.appendChild(allianceCard);
      try{ if(typeof window.__ui_alliance_loadAlliances==='function') window.__ui_alliance_loadAlliances(); }catch(e){}
    }else if(view==="market"){
      const marketCard=$("marketCard");
      if(marketCard) moreContent.appendChild(marketCard);
      try{ if(typeof window.__ui_market_loadOffers==='function') window.__ui_market_loadOffers(); }catch(e){}
    }else if(view==="season"){
      const seasonCard=$("seasonCard");
      if(seasonCard) moreContent.appendChild(seasonCard);
      try{ if(typeof window.__ui_season_loadSeasonSummary==='function') window.__ui_season_loadSeasonSummary(); }catch(e){}
    }else if(view==="dao"){
      const daoCard=$("daoCard");
      if(daoCard) moreContent.appendChild(daoCard);
      try{ if(typeof window.__ui_dao_loadProposals==='function') window.__ui_dao_loadProposals(); }catch(e){}
    }else if(view==="daily"){
      const dailyCard=$("dailyQuestCard");
      if(dailyCard) moreContent.appendChild(dailyCard);
      try{ if(typeof window.__ui_daily_loadDailyQuest==='function') window.__ui_daily_loadDailyQuest(); }catch(e){}
    }
  }

  window.travianTab=function(tab){
    ensure();
    T.active=tab||"map";
    setActiveBtn(T.active);
    if (typeof window.updateMoreTabVisibility === "function") {
      window.updateMoreTabVisibility();
    } // KROK 24: Update More tab visibility
    if(T.active==="map") tabMap();
    else if(T.active==="village") tabVillage();
    else if(T.active==="inbox") tabInbox();
    else if(T.active==="more") tabMore(); // KROK 58/59: Use main tabMore function
    else if(T.active==="reports") tabReports();
    else if(T.active==="leaderboard") tabLeaderboard();
    else tabMore();
    try{ if (window.__ui_safe && typeof window.__ui_safe.afterRender === 'function') { window.__ui_safe.afterRender(); } } catch(e) {}
  };
})();




async function saveVillagerAlloc() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const state = await apiGet(hasInit ? `/api/game/state` : `/api/game/state?player_id=${encodeURIComponent(pid)}`);
  const d = (state && state.data && typeof state.data === 'object') ? state.data : {};
  const vid = String((d.village && (d.village.id || d.village.village_id)) || d.village_id || '');
  if (!vid) {
    window.__AURION_$('villagerAllocOut').textContent = 'No village_id in state.';
    return;
  }
  const w = Number(window.__AURION_$('villAllocWood').value || 0);
  const c = Number(window.__AURION_$('villAllocClay').value || 0);
  const i = Number(window.__AURION_$('villAllocIron').value || 0);
  const f = Number(window.__AURION_$('villAllocFood').value || 0);
  const s = w + c + i + f;
  if (s !== 100) {
    window.__AURION_$('villagerAllocOut').textContent = `Allocation must sum to 100 (got ${s}).`;
    return;
  }
  const body = {player_id: pid, type: 'VILLAGER_ALLOCATE', payload: {village_id: vid, alloc: {wood: w, clay: c, iron: i, food: f}}, client_request_id: reqId(`vill_alloc_${vid}_${w}_${c}_${i}_${f}`)};
  const r = await apiPost('/api/game/command', body);
  window.__AURION_$('villagerAllocOut').textContent = JSON.stringify(r, null, 2);
  await loadVillageHome();
}
;window.replayFromLoadedReport = replayFromLoadedReport;
