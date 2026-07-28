"use strict";
/* ---------------- ONBOARDING COACH ---------------- */
async function loadOnboarding(){
  try{
    let o = await apiGet("/api/game/onboarding/state");
    if(o && o.status!=="DONE" && (((o.current||{}).complete_when)||{}).type==="STATE_CHECK"){
      try{ await apiPost("/api/game/onboarding/advance",{}); o = await apiGet("/api/game/onboarding/state"); }catch(_e){}
    }
    S.onb = o;
  }catch(_e){}
  renderCoach();
}
function renderCoach(){
  const c=$("#coach"); if(!c) return;
  if(!S.useLegacyStrips){ c.style.display="none"; return; }
  const o=S.onb;
  const pf=(S.status&&S.status.player_flow)||null;
  const sm=(pf&&pf.session_moment)||null;
  const flowPrimary=(pf&&pf.available_actions||[]).find(a=>a.enabled!==false);
  if(!o || o.status==="DONE" || S.onbHidden){ c.style.display="none"; return; }
  if(sm&&isEarlyActionPhase()){ c.classList.add("collapsed-by-flow"); c.style.display="none"; return; }
  c.classList.remove("collapsed-by-flow");
  const cur=o.current||{}; const cw=cur.complete_when||{};
  const dirs=(o.ui_directives&&o.ui_directives.length?o.ui_directives:(cur.ui_directives||[]));
  const focus=(dirs.find(d=>d&&d.type==="FOCUS")||{}).panel;
  const stepN=o.step||1, tot=o.steps_total||1; const pct=Math.max(8,Math.round(stepN/tot*100));
  const goal=cur.goal||{};
  const coachTitle=escHtml((sm&&sm.headline)||cur.title||t("coach.nextStep"));
  const coachHint=escHtml((sm&&sm.subhead)||cur.hint||"");
  let cta="";
  if(flowPrimary){
    cta=`<span class="rs" style="color:var(--gold);font-size:12px">▶ ${escHtml(resolveLabel(flowPrimary))}</span>`;
    cta+=`<span class="rs" style="color:var(--ink3);display:block;margin-top:4px">${isEarlyActionPhase()?t("coach.scoutHint"):t("coach.flowHint")}</span>`;
  } else if(cw.type==="CLIENT_ACK" && cw.key){
    const lbl = cur.id==="welcome" ? t("coach.letsGo") : (cur.id==="open_map" ? t("coach.looked") : t("coach.continue"));
    if(focus) cta += `<button class="btn sm" onclick="onbFocus('${focus}')">${t("coach.show")}</button>`;
    cta += `<button class="btn gold sm" onclick="onbAck('${cw.key}')">${lbl}</button>`;
  } else if(goal.cmd==="BUILD" || goal.cmd==="TRAIN" || goal.cmd==="ATTACK"){
    const lbl = goal.cmd==="BUILD" ? t("coach.build",{name:bldName(goal.building)||goal.building||"?"})
              : goal.cmd==="TRAIN" ? t("coach.train",{n:goal.count||5,unit:t("army.militia")})
              : t("coach.attackNpc");
    cta += `<button class="btn gold sm" onclick="onbGoal()">${lbl}</button>`;
  } else if(focus){
    const lbl={village:t("coach.openVillage"),map:t("coach.openMap"),reports:t("coach.openReports")}[focus]||t("coach.open",{panel:focus});
    cta += `<button class="btn gold sm" onclick="onbFocus('${focus}')">${lbl}</button>`;
  }
  c.style.display="";
  c.innerHTML=`<div class="coachIco">🧭</div>
    <div class="coachBody">
      <div class="coachTop"><b>${coachTitle}</b><span class="coachStep">${t("coach.step",{n:stepN,total:tot})}</span></div>
      <div class="coachHint">${coachHint}</div>
      <div class="coachBar"><i style="width:${pct}%"></i></div>
    </div>
    <div class="coachCta">${cta}</div>
    <button class="coachX" title="${t("coach.hide")}" onclick="onbHide()">×</button>`;
}
async function onbAck(key){
  try{ await apiPost("/api/game/onboarding/ack",{key:key}); await apiPost("/api/game/onboarding/advance",{}); }catch(_e){}
  await loadOnboarding();
  const f=((S.onb&&(S.onb.ui_directives||[]))||[]).find(d=>d&&d.type==="FOCUS");
  if(f&&f.panel) switchTab(f.panel);
}
function onbFocus(panel){ if(panel) switchTab(panel); }
async function onbGoal(){
  const g=((S.onb&&S.onb.current)||{}).goal||{};
  try{
    if(g.cmd==="BUILD" && g.building){ switchTab("village"); await doBuild(g.building); }
    else if(g.cmd==="TRAIN" && g.unit){ switchTab("army"); await doTrain(g.unit, g.count||5, g.unit); }
    else if(g.cmd==="ATTACK"){
      switchTab("map");
      let d=null; try{ d=await apiGet("/api/game/map?cx="+S.mapCenter.x+"&cy="+S.mapCenter.y+"&r=6"); S.map=d; }catch(_e){}
      const tiles=(d&&d.tiles)||((S.map&&S.map.tiles)||[]);
      const tgt=tiles.find(tile=>(tile.occupied_by && !(S.sess&&tile.occupied_by===S.sess.village_id)) || (tile.poi && /npc|camp/i.test(String(tile.poi.type||tile.poi.kind||""))));
      if(tgt){ await doAttackNpc(tgt.x,tgt.y); }
      else toast(t("army.noTargets"), true);
    }
  }catch(e){ toast(e.message, true); }
  setTimeout(()=>loadOnboarding(), 1400);
}
function onbHide(){ S.onbHidden=true; const c=$("#coach"); if(c) c.style.display="none"; }

function renderIdentityStrip(){
  const el=$("#aurionIdentityStrip"); if(!el||!S.sess||!S.useLegacyStrips) return;
  const pf=(S.status&&S.status.player_flow)||{};
  const nfu=(pf.near_future_unlocks||[]);
  const loot=nfu.find(u=>u&&String(u.id||"")==="loot_chain");
  const chip=loot?escHtml(resolveLabel(loot)||t("flow.loot_chain")):escHtml(t("flow.loot_chain"));
  el.innerHTML=`<span class="id-chip">${chip}</span>`;
  el.style.display="flex";
}

function shouldShowKingdomMeta(){
  if(!statusHasVillage()) return false;
  const vs=(S.status&&S.status.vertical_slice)||{};
  if(vs.enabled) return false;
  const blds=((S.status&&S.status.village)||{}).buildings||{};
  const qr=((S.status&&S.status.player_flow)||{}).quest_rail||(S.status&&S.status.quest_rail)||{};
  const qidx=Number(qr.highest_index||qr.highest_quest_index||0);
  return qidx>=10||Number(blds.barracks||0)>=1;
}

function shouldShowMarketDock(){
  if(shouldShowKingdomMeta()) return true;
  const pf=(S.status&&S.status.player_flow)||{};
  const phase=String(pf.phase||"");
  const qr=pf.quest_rail||(S.status&&S.status.quest_rail)||{};
  const qid=String(qr.id||qr.quest_id||"");
  return phase==="market"||qid.includes("market")||String(pf.current_goal&&pf.current_goal.id||"").includes("market");
}

function applyDockNavGate(){
  const kingdomBtn=$("#navKingdomBtn");
  const marketBtn=$("#navMarketBtn");
  const showMeta=shouldShowKingdomMeta();
  const showMarket=shouldShowMarketDock();
  if(kingdomBtn) kingdomBtn.style.display=showMeta?"":"none";
  if(marketBtn) marketBtn.style.display=showMarket?"":"none";
}
window.applyDockNavGate=applyDockNavGate;

function primaryFlowAction(){
  const pf=(S.status&&S.status.player_flow)||{};
  const actions=pf.available_actions||[];
  return actions.find(a=>a.primary||a.recommended)||actions.find(a=>a.enabled!==false)||null;
}

function renderAllianceHudBtn(){
  if(!statusHasVillage()) return;
  let btn=$("#allianceHudBtn");
  if(!shouldShowKingdomMeta()){
    if(btn) btn.style.display="none";
    return;
  }
  if(!btn){
    btn=el("button","pill meta-hud-pill");
    btn.type="button";
    btn.id="allianceHudBtn";
    btn.dataset.testid="alliance-hud-btn";
    const topRow=$("#topRow");
    const season=$("#seasonHudPill");
    if(topRow&&season) topRow.insertBefore(btn, season);
    else if(topRow) topRow.appendChild(btn);
  }
  const al=(S.status&&S.status.alliance)||null;
  const tag=al&&al.tag?String(al.tag):"";
  btn.textContent=tag?("🤝 "+tag):("🤝 "+t("alliance.hubShort"));
  btn.title=t("alliance.hubTitle")+" · "+t("kingdom.viaTab");
  btn.style.display="flex";
  btn.onclick=()=>{ if(typeof openAllianceHubModal==="function") openAllianceHubModal(); };
}

function wireDungeonHubUi(){
  const badge=$("#dungeonKeyHud");
  if(!badge) return;
  badge.style.cursor="pointer";
  badge.title=t("dungeon.hubModalTitle");
  badge.onclick=(e)=>{
    e.stopPropagation();
    if(typeof openDungeonHubModal==="function") openDungeonHubModal();
  };
}

function renderSeasonHudPill(){
  const el=$("#seasonHudPill"); if(!el||!S.sess) return;
  if(!shouldShowKingdomMeta()){
    el.style.display="none";
    el.innerHTML="";
    return;
  }
  const ss=(S.status&&S.status.alliance_season_surface)||{};
  const sid=ss.season_id?String(ss.season_id):"";
  const left=Math.floor(Number(ss.ticks_left||0));
  if(!sid&&!left&&!ss.headline){
    el.style.display="none";
    el.innerHTML="";
    return;
  }
  const parts=[];
  if(sid) parts.push(t("season.id",{id:sid}));
  if(left>0) parts.push(t("season.ticksLeft",{n:left}));
  el.innerHTML=`<span class="ui-ic ui-ic-clock"></span> <b>${escHtml(parts.join(" · ")||String(ss.headline||""))}</b>`;
  el.style.display="flex";
  el.title=(parts.join(" · ")||String(ss.headline||""))+" · "+t("kingdom.viaTab");
  el.style.cursor="pointer";
  el.onclick=()=>{ if(typeof openSeasonHubModal==="function") openSeasonHubModal(); };
}

function renderHeroPortraitHud(){
  if(!statusHasVillage()) return;
  const hero=(S.status&&S.status.hero)||null;
  let pill=$("#heroPortraitHud");
  if(typeof isTravianShell==="function"&&isTravianShell()&&typeof shouldShowKingdomMeta==="function"&&!shouldShowKingdomMeta()){
    if(pill) pill.style.display="none";
    return;
  }
  if(!pill){
    pill=el("button","hero-portrait-hud");
    pill.type="button";
    pill.id="heroPortraitHud";
    pill.dataset.testid="hero-portrait-hud";
    pill.title=t("army.hero");
    const bar=$("#resbar");
    const topRow=$("#topRow");
    if(topRow&&bar) topRow.insertBefore(pill, bar);
    else if(topRow) topRow.insertBefore(pill, topRow.firstChild);
  }
  const state=(typeof heroExpeditionState==="function")?heroExpeditionState():((typeof heroIsDormant==="function"&&heroIsDormant(hero))?"dormant":"awake");
  const cls={dormant:" dormant",awake:" awake",traveling:" traveling",arrived:" expedition-ready",in_progress:" expedition",claim:" returned"}[state]||" awake";
  pill.className="hero-portrait-hud"+cls+(state==="expedition-ready"||state==="claim"?" hero-portrait-pulse":"");
  pill.dataset.heroState=state;
  const faces={dormant:"💤",ready:"⚔️",awake:"⚔️",traveling:"🚶",arrived:"🧭",in_progress:"🧭",claim:"🎁"};
  const face=faces[state]||faces.ready;
  pill.onclick=()=>{
    if(state==="dormant"){ switchTab("army"); return; }
    if(state==="claim"||state==="arrived"||state==="in_progress"||state==="traveling"){ switchTab("map"); return; }
    switchTab("army");
  };
  const lv=hero&&hero.level?hero.level:0;
  pill.innerHTML=`<span class="hero-portrait-ring hero-portrait-ring-outer"></span><span class="hero-portrait-ring hero-portrait-ring-gold"></span><span class="hero-portrait-face">${face}</span>${lv?`<span class="hero-portrait-lv">Lv${lv}</span>`:""}`;
}

/* GFA P6 — tick liveness: measured cadence, next-tick countdown, alive dot.
   UI-only (no truth writes); the deterministic tick stays the sole authority. */
function observeTickPulse(tick){
  const now=Date.now();
  const p=S._tickPulse||(S._tickPulse={lastTick:null,lastMs:0,intervalMs:0});
  if(p.lastTick!==tick){
    if(p.lastTick!=null&&p.lastMs>0){
      // A1 FIX: normalize by the tick DELTA — a poll gap spanning N ticks
      // measured as ONE tick period inflated the cadence estimate (and with
      // it the "next in ~Xs" chip + every eta_live countdown) once the
      // server ticked faster than the poll loop.
      const dTicks=Math.max(1, Math.abs(Number(tick)-Number(p.lastTick)));
      const d=(now-p.lastMs)/dTicks;
      if(d>300&&d<120000) p.intervalMs=p.intervalMs?Math.round(p.intervalMs*0.6+d*0.4):d;
    }
    p.lastTick=tick; p.lastMs=now;
  }
  if(!S._tickPulseTimer) S._tickPulseTimer=setInterval(renderTickPulse,1000);
  renderTickPulse();
}
function renderTickPulse(){
  let chip=$("#tickPulse");
  if(!chip){
    const topRow=$("#topRow"); if(!topRow) return;
    chip=el("div","tick-pulse");
    chip.id="tickPulse";
    chip.dataset.testid="tick-pulse";
    topRow.appendChild(chip);
  }
  const p=S._tickPulse||{};
  const tick=(S.status&&S.status.tick)!=null?S.status.tick:"?";
  const stalled=(S._stall||0)>=3;
  if(stalled){
    chip.className="tick-pulse tick-pulse-stalled";
    chip.innerHTML=`<span class="tick-dot" aria-hidden="true"></span><span>${escHtml(t("shell.tickPaused",{tick:tick}))}</span>`;
    chip.title=t("shell.tickPausedHint");
    return;
  }
  let eta="";
  if(p.intervalMs>0&&p.lastMs){
    const left=Math.max(0,Math.ceil((p.lastMs+p.intervalMs-Date.now())/1000));
    eta=" · "+t("shell.tickNext",{s:left});
  }
  chip.className="tick-pulse tick-pulse-alive";
  chip.innerHTML=`<span class="tick-dot" aria-hidden="true"></span><span>${escHtml(t("shell.tickAlive",{tick:tick}))}${escHtml(eta)}</span>`;
  chip.title=t("shell.tickAliveHint");
}
window.observeTickPulse=observeTickPulse;

function renderWorldProgressBanner(){
  const el=$("#worldProgressBanner"); if(!el||!S.sess) return;
  const wp=(S.status&&S.status.world_progress)||((S.status&&S.status.player_flow)||{}).world_progress||{};
  const frozen=(S._stall||0)>=3;
  const err=wp.last_tick_error?String(wp.last_tick_error):"";
  if(err){
    // Human copy first; the raw engine code stays in the tooltip for triage.
    el.innerHTML=`<span class="wp-icon" aria-hidden="true">⛔</span><span>${escHtml(t("shell.tickerErrorHuman"))}</span>`;
    el.title=err.slice(0,200);
    el.className="world-progress-banner wp-error";
    el.style.display="flex";
    return;
  }
  if(frozen){
    el.innerHTML=`<span class="wp-icon" aria-hidden="true">⏸</span><span>${escHtml(t("shell.worldFrozen",{tick:wp.tick!=null?wp.tick:((S.status&&S.status.tick)||"?")}))}</span>`;
    el.className="world-progress-banner wp-frozen";
    el.style.display="flex";
    return;
  }
  el.style.display="none";
  el.innerHTML="";
}

function renderTop(){
  renderHeroPortraitHud();
  if(typeof renderDungeonKeyHud==="function") renderDungeonKeyHud();
  renderWorldProgressBanner();
  const v = (S.status&&S.status.village)||{};
  const res = v.resources||{}; const eff=v.building_effects||{};
  const prod = eff.estimated_base_production_per_tick||{}; const cap=eff.resource_cap||0;
  // Granary raises the food cap only (Village Depth Wave 1, 2026-07-12) --
  // food reads its own cap, wood/clay/iron keep the shared warehouse cap.
  const foodCap=eff.food_cap||cap;
  const bar = $("#resbar"); bar.innerHTML="";
  const primary=primaryFlowAction();
  const actionCost=(primary&&primary.cost)||{};
  // above-production gain detection (#40): a jump bigger than the ticks-elapsed production is
  // loot/reward-like and worth a flash; plain production must never flash. State diff only.
  const prevRes=S._prevTopRes||null; const prevTick=S._prevTopTick;
  const curTick=(S.status&&S.status.tick!=null)?Number(S.status.tick):null;
  // net-food truth (v713 slice 4): the tick drains upkeep after production,
  // so the plannable food rate is production minus the projected sink
  const upkeep=(S.status&&S.status.troop_upkeep)||{};
  const upkeepFood=Math.max(0,Math.floor(Number(upkeep.food_per_tick)||0));
  const RES_BUILDING={wood:"lumberyard",clay:"clay_pit",iron:"iron_mine",food:"crop_field"};
  RES.forEach(r=>{
    const rcap = r.k==="food" ? foodCap : cap;
    const val=Math.floor(res[r.k]||0); const pp=prod[r.k]||0;
    const rate=r.k==="food"?pp-upkeepFood:pp;
    const pct = rcap>0 ? Math.min(100, Math.round(val/rcap*100)) : 0;
    const nearFull = rcap>0 && pct>=90;
    const col = getComputedStyle(document.documentElement).getPropertyValue(r.c);
    const need=Number(actionCost[r.k]||0);
    const needHtml=need?`<div class="res-need${val>=need?" ok":""}" data-testid="res-need-${r.k}">${t("res.need",{n:need})}${val>=need?" ✓":" ✗"}</div>`:"";
    const ticksElapsed=(curTick!=null&&prevTick!=null)?Math.max(1,curTick-prevTick):1;
    const delta=prevRes?val-Math.floor(prevRes[r.k]||0):0;
    const gainFlash=prevRes!=null && delta > pp*ticksElapsed;
    // fill/empty ETA — computed from the resource's own cap and net rate, or not shown at all
    let etaHtml="";
    if(rcap>0&&rate>0&&val<rcap){
      etaHtml=`<div class="res-eta" data-testid="res-eta-${r.k}">⏳ ${escHtml(t("res.fullEta",{n:Math.ceil((rcap-val)/rate)}))}</div>`;
    } else if(rate<0&&val>0){
      etaHtml=`<div class="res-eta res-eta-empty" data-testid="res-eta-${r.k}">⚠ ${escHtml(t("res.emptyEta",{n:Math.ceil(val/(-rate))}))}</div>`;
    }
    const e=el("div","res res-compact res-ornate"+(gainFlash?" res-gain-flash":""));
    e.dataset.testid="res-"+r.k;
    // operational HUD (#13): a resource is a door to its production — click
    // jumps to the building that makes it (falls back to the fields view)
    e.title=t("res.goFields");
    e.setAttribute("role","button");
    e.tabIndex=0;
    e.onclick=()=>{
      if(typeof switchTab==="function") switchTab("village");
      if(typeof villageFocusBuilding==="function") villageFocusBuilding(RES_BUILDING[r.k]);
      else if(typeof setVillageView==="function") setVillageView("fields");
    };
    e.onkeydown=(ev)=>{ if(ev.key==="Enter"||ev.key===" "){ ev.preventDefault(); e.onclick(); } };
    const prodArrow=pp>0?`<span class="res-prod-arrow" aria-hidden="true">▲</span>`:"";
    // storage accounting (#3): the value alone hides how close the warehouse is to overflow —
    // show val/cap, and past 90% warn that production is about to be wasted.
    const capHtml=rcap?`<span class="res-cap${nearFull?" res-storage-warn":""}" data-testid="res-cap-${r.k}">/${rcap.toLocaleString()}</span>`:"";
    if(nearFull) e.title=t("res.storageNearFull",{res:resName(r.k)});
    // R13-A: expose the numeric value in a dedicated span so the
    // resource_interp_v1 rAF loop can update it in-place without
    // touching cap chip / prod arrow / production rate display.
    // The cap and arrow stay static between ticks.
    e.innerHTML=`<span class="ic res-ic res-ic-${r.k}" aria-hidden="true"></span><div class="res-body">
        <div class="v"><span class="res-val" data-testid="res-val-${r.k}" data-server-val="${val}" data-rate="${pp}">${val.toLocaleString()}</span>${capHtml}${prodArrow} ${pp?`<span class="pp">+${pp}</span>`:"<span class='pp muted'>+0</span>"}</div>
        <div class="sub">${resName(r.k)}</div>
        ${needHtml}${etaHtml}
        ${rcap?`<div class="bar res-storage-bar${nearFull?" res-storage-warn":""}" data-testid="res-storage-bar"><i style="width:${pct}%;background:${col}"></i></div>`:""}
      </div>`;
    bar.appendChild(e);
  });
  const snap={}; RES.forEach(r=>{ snap[r.k]=Math.floor(res[r.k]||0); });
  S._prevTopRes=snap;
  S._prevTopTick=curTick;
  renderFactionBadge();
  renderSocialRankHud();
  renderAllianceBadge();
  renderIdentityStrip();
  renderAllianceHudBtn();
  renderSeasonHudPill();
  wireDungeonHubUi();
  $("#tickV").textContent = (S.status&&S.status.tick!=null)?S.status.tick:"—";
  // home coords pill (#44): where am I — one glance, click centers the map on home
  (function(){
    let pill=$("#hudCoordsPill");
    const hx=Number(v.x), hy=Number(v.y);
    if(!statusHasVillage()||!isFinite(hx)||!isFinite(hy)){ if(pill) pill.remove(); return; }
    if(!pill){
      pill=el("div","pill hud-coords-pill");
      pill.id="hudCoordsPill";
      pill.dataset.testid="hud-coords";
      const tickPill=$("#tickPill");
      if(tickPill&&tickPill.parentNode) tickPill.parentNode.insertBefore(pill,tickPill);
      else $("#topRow").appendChild(pill);
    }
    pill.title=t("hud.coords");
    pill.setAttribute("role","button");
    pill.tabIndex=0;
    pill.textContent=`(${hx}|${hy})`;
    pill.onclick=()=>{ if(typeof switchTab==="function") switchTab("map"); if(typeof centerMapOnTile==="function") centerMapOnTile(hx,hy); };
  })();
  const studio=$("#studioCta");
  // Studio is out of scope for the player slice — respect vertical_slice.ui_hide
  // (owner 2026-07-22), same gate as updateStudioCtaVisibility.
  const studioHidden=(typeof vsUiHidden==="function")&&vsUiHidden("studio");
  if(studio) studio.style.display = (!studioHidden&&statusHasVillage()) ? "" : "none";
  // Phase C3: progression chips (ambition arc at a glance) share the topbar
  // refresh loop — cheap DOM writes, no server hit.
  if(typeof renderProgressionChips==="function") renderProgressionChips();
}

function factionLabel(fid){
  const key="faction."+String(fid||"").trim();
  return (fid&&t(key)!==key)?t(key):String(fid||"");
}

function factionEconomyHint(fid){
  const key="faction."+String(fid||"").trim()+".economy";
  return (fid&&t(key)!==key)?t(key):t("faction.economyGeneric",{name:factionLabel(fid)});
}

function renderFactionBadge(){
  let badge=$("#factionBadge");
  const fid=(S.status&&S.status.faction_id)||"";
  if(!fid||!statusHasVillage()){
    if(badge) badge.remove();
    return;
  }
  if(!badge){
    badge=el("div","pill");
    badge.id="factionBadge";
    badge.dataset.testid="faction-badge";
    const topRow=$("#topRow");
    const locale=$("#localeSwitch");
    if(topRow&&locale) topRow.insertBefore(badge, locale);
    else if(topRow) topRow.appendChild(badge);
  }
  const hint=factionEconomyHint(fid);
  badge.title=hint;
  badge.setAttribute("aria-label", hint);
  badge.innerHTML=`<span class="ui-ic ui-ic-user"></span> <b>${escHtml(factionLabel(fid))}</b>`;
}

function renderAllianceBadge(){
  let badge=$("#allianceBadge");
  const al=(S.status&&S.status.alliance)||null;
  const tag=(al&&al.tag)?String(al.tag).trim():"";
  if(!tag||!statusHasVillage()||!shouldShowKingdomMeta()){
    if(badge) badge.remove();
    return;
  }
  if(!badge){
    badge=el("div","pill");
    badge.id="allianceBadge";
    badge.dataset.testid="alliance-badge";
    const topRow=$("#topRow");
    const faction=$("#factionBadge");
    if(topRow&&faction&&faction.nextSibling) topRow.insertBefore(badge, faction.nextSibling);
    else if(topRow&&faction) topRow.insertBefore(badge, faction);
    else if(topRow) topRow.appendChild(badge);
  }
  const name=(al&&al.name)?String(al.name):"";
  badge.title=t("alliance.badgeHint",{tag,name:name||tag});
  badge.setAttribute("aria-label", badge.title);
  badge.innerHTML=`<span>🤝</span> <b>${escHtml(tag)}</b>`;
}

function renderSocialRankHud(){
  const soc=(S.status&&S.status.social_surface)||{};
  const rank=soc.rank!=null?Number(soc.rank):null;
  let pill=$("#socialRankHud");
  if(!shouldShowKingdomMeta()||rank==null||!statusHasVillage()){
    if(pill) pill.remove();
    return;
  }
  if(!pill){
    pill=el("button","pill meta-hud-pill social-rank-hud");
    pill.type="button";
    pill.id="socialRankHud";
    pill.dataset.testid="social-rank-hud";
    const topRow=$("#topRow");
    const faction=$("#factionBadge");
    if(topRow&&faction) topRow.insertBefore(pill, faction.nextSibling||null);
    else if(topRow) topRow.appendChild(pill);
  }
  pill.textContent="📊 #"+rank;
  pill.title=t("social.rank",{n:rank})+" · "+t("kingdom.viaTab");
  pill.style.display="flex";
  pill.onclick=()=>{
    if(typeof openKingdomHubModal==="function") openKingdomHubModal();
    else switchTab("map");
  };
}
