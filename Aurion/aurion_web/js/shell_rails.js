"use strict";
function vsUiHidden(surface){
  // Round 11 R11-6 (owner playtest 15.7.: "Aliance 'Action rejected: not_found':
  // create nefunguje. Aliance jsou A3/A4 scope — SCHOVEJ alianční UI"). Alliance
  // create is broken and the whole alliance surface is out-of-scope until
  // program A3/A4 (per DECISIONS.md). Unconditionally hide until then — no
  // dead CTAs producing 'not_found' errors reach the player.
  if(String(surface||"")==="alliance") return true;
  const vs=(S.status&&S.status.vertical_slice)||{};
  if(!vs.enabled) return false;
  const hide=vs.ui_hide||{};
  if(hide[String(surface||"")]!==true) return false;
  const qr=((S.status&&S.status.player_flow)||{}).quest_rail||(S.status&&S.status.quest_rail)||{};
  const fcd=!!qr.first_combat_done;
  const qidx=Number(qr.highest_index||qr.highest_quest_index||0);
  if(surface==="research"&&fcd) return false;
  if(surface==="mafia"&&fcd&&qidx>=5) return false;
  return true;
}
function allianceSeasonSurface(){
  return (S.status&&S.status.alliance_season_surface&&typeof S.status.alliance_season_surface==="object")
    ? S.status.alliance_season_surface : null;
}
function mafiaSurface(){
  // Phase E gate: mafia_surface is a separate flag from `mafia`; both hidden by VS1.
  if(typeof vsUiHidden==="function"&&(vsUiHidden("mafia")||vsUiHidden("mafia_surface"))) return null;
  return (S.status&&S.status.mafia_surface&&typeof S.status.mafia_surface==="object")
    ? S.status.mafia_surface : null;
}
function mafiaOpLabel(op){
  if(!op||typeof op!=="object") return t("rails.mafia");
  const lk=String(op.label_key||"").trim();
  if(lk&&t(lk)!==lk) return t(lk);
  const type=String(op.type||"").toLowerCase();
  const key="mafia.op."+type;
  if(type&&t(key)!==key) return t(key);
  return String(op.label||type||t("rails.mafia"));
}
const MAFIA_CMD_TYPES={EXTORT:"MAFIA_EXTORT",SABOTAGE:"MAFIA_SABOTAGE",INFILTRATE:"MAFIA_INFILTRATE"};
function mafiaSuggestedTarget(){
  const ms=mafiaSurface();
  const fromSurf=ms&&String(ms.suggested_target_village_id||"").trim();
  if(fromSurf) return fromSurf;
  const map=S.map;
  if(map&&Array.isArray(map.tiles)){
    const mine=S.sess&&S.sess.village_id;
    for(const tile of map.tiles){
      const id=String(tile.occupied_by||"").trim();
      if(id&&id!==mine&&id.startsWith("v")) return id;
    }
  }
  return "";
}
async function launchMafiaOp(opType){
  if(busyGate()) return;
  const ms=mafiaSurface();
  if(!ms||!ms.has_hq){
    toast(t("mafia.needHq"), true);
    switchTab("village");
    return;
  }
  const cmd=MAFIA_CMD_TYPES[String(opType||"").toUpperCase()];
  if(!cmd){ toast(t("mafia.launchFailed"), true); return; }
  const targetId=mafiaSuggestedTarget();
  if(!targetId){
    toast(t("mafia.needTarget"), true);
    switchTab("map");
    return;
  }
  S.busy=true;
  try{
    const r=await apiPostConfirm("/api/game/command",{type:cmd,payload:{target_village_id:targetId}});
    if(r.ok) toast(t("mafia.launchSent",{op:t("mafia.op."+String(opType||"").toLowerCase())}));
    else toast(t("mafia.launchRejected"), true);
  }catch(e){ toast(t("mafia.launchFailed")+": "+e.message, true); }
  finally{ S.busy=false; }
}
window.launchMafiaOp=launchMafiaOp;
function mafiaBranchIcon(type){
  const tpe=String(type||"").toUpperCase();
  if(tpe==="EXTORT") return "💸";
  if(tpe==="SABOTAGE") return "💣";
  if(tpe==="INFILTRATE") return "🕵️";
  return "🕶️";
}
function toggleRailSection(btn){
  const sec=btn&&btn.closest(".rail-section");
  if(!sec) return;
  sec.classList.toggle("rail-collapsed");
  const collapsed=sec.classList.contains("rail-collapsed");
  btn.setAttribute("aria-expanded", collapsed?"false":"true");
  btn.textContent=collapsed?t("rails.expand"):t("rails.collapse");
}
window.toggleRailSection=toggleRailSection;
function railSectionHead(label, collapsible){
  if(!collapsible) return `<div class="rail-label">${label}</div>`;
  return `<div class="rail-section-head"><div class="rail-label">${label}</div>
    <button type="button" class="rail-collapse-btn" aria-expanded="true" onclick="toggleRailSection(this)">${t("rails.collapse")}</button></div>`;
}
function seasonPressureLine(){
  const ep=(S.status&&Array.isArray(S.status.economy_pressure))?S.status.economy_pressure:[];
  if(ep[0]&&ep[0].summary) return String(ep[0].summary);
  const rs=typeof retentionSurface==="function"?retentionSurface():null;
  const cliff=rs&&rs.primary_cliffhanger;
  if(cliff&&cliff.headline) return String(cliff.headline);
  return "";
}
function compactSeasonStripHtml(opts){
  if(S.useLegacyStrips||!S.sess) return "";
  if((S.status&&S.status.vertical_slice&&S.status.vertical_slice.enabled)) return "";
  const ss=allianceSeasonSurface();
  if(!ss) return "";
  const sid=ss.season_id;
  const left=Number(ss.ticks_left||0);
  const rank=Number(ss.rank||0);
  const delta=Number(ss.rank_delta_today||0);
  const pressure=seasonPressureLine();
  if(!sid&&!left&&!rank&&!ss.headline&&!pressure) return "";
  const headParts=[];
  if(sid) headParts.push(t("season.id",{id:sid}));
  if(left>0) headParts.push(t("season.ticksLeft",{n:left}));
  if(rank>0) headParts.push(t("season.rank",{n:rank}));
  if(delta>0) headParts.push(t("season.rankUp",{n:delta}));
  else if(delta<0) headParts.push(t("season.rankDown",{n:Math.abs(delta)}));
  let head=headParts.length?escHtml(headParts.join(" · ")):(ss.headline?escHtml(ss.headline):escHtml(t("season.headline")));
  // R11-6: alliance surface is A3/A4 scope; suppress the join CTA so the
  // 'not_found' create/join path never surfaces to the player.
  const join=vsUiHidden("alliance")?null:ss.alliance_join;
  const joinBtn=join&&!opts?.mapContext?`<button type="button" class="ss-join sm" onclick='joinAllianceFromStrip(${JSON.stringify(join).replace(/'/g,"&#39;")})'>▶ ${escHtml(resolveLabel(join)||t("alliance.join"))}</button>`:"";
  const pressureHtml=pressure?`<div class="season-pressure">${escHtml(pressure)}</div>`:"";
  return `<div class="season-compact" data-testid="season-compact-strip"><div class="season-compact-head">${head}</div>${pressureHtml}${joinBtn}</div>`;
}
function emptyStateHtml(opts){
  const icon=opts.icon||"📋";
  const title=escHtml(opts.title||"");
  const hint=opts.hint?`<div class="empty-state-hint">${escHtml(opts.hint)}</div>`:"";
  const cta=opts.ctaHtml||"";
  return `<div class="empty-state-illus" data-testid="${escHtml(opts.testid||"empty-state")}">
    <div class="empty-state-art" aria-hidden="true">${icon}</div>
    <div class="empty-state-title">${title}</div>${hint}${cta}
  </div>`;
}

function renderActivityRail(){
  const body=$("#activityRailBody"); if(!body) return;
  if(!statusHasVillage()){
    body.innerHTML=emptyStateHtml({icon:"🏘️",title:t("rails.queueLocked"),testid:"queue-empty-locked",
      ctaHtml:`<button class="btn gold sm empty-state-cta" data-testid="queue-empty-cta" onclick="restartSessionFromUi()">${escHtml(t("common.startVillage"))}</button>`});
    return;
  }
  const qdoc=(S.status&&S.status.queues)||{};
  const builds=(qdoc.build||[]).slice(0,5);
  const tick=(S.status&&S.status.tick)||0;
  let h=`<div class="rail-section"><div class="rail-label">${t("rails.build")}</div>`;
  if(!builds.length){
    const pf=(S.status&&S.status.player_flow)||{};
    const acts=(pf.available_actions||[]);
    const primary=(typeof flowPrimaryAction==="function"?flowPrimaryAction():null)
      ||acts.find(a=>a&&a.enabled!==false)||acts[0]||null;
    let cta=`<button class="btn gold sm empty-state-cta" data-testid="queue-empty-cta" onclick="switchTab('village')">${escHtml(t("empty.queueCta"))}</button>`;
    if(primary){
      cta=`<button class="btn gold sm empty-state-cta" data-testid="queue-empty-cta" onclick='doFlowAction(${JSON.stringify(primary).replace(/'/g,"&#39;")})'>▶ ${escHtml(resolveLabel(primary))}</button>`;
    }
    h+=emptyStateHtml({icon:"🛠️",title:t("rails.buildEmpty"),hint:t("empty.queueHint"),testid:"build-queue-empty",ctaHtml:cta});
  } else {
    builds.forEach(it=>{
      const bid=it.building_id||it.building;
      const meta=BLD[bid]||{};
      const fin=it.ready_tick||it.finish_tick||it.done_tick||0;
      const start=it.started_tick||it.start_tick||tick;
      const tot=Math.max(1,fin-start);
      const pct=fin?Math.max(0,Math.min(100,Math.round((tick-start)/tot*100))):0;
      const eta=fin?Math.max(0,fin-tick):0;
      h+=`<div class="rail-item build-queue-item" data-testid="build-queue-item"><span>${meta.e||"🛠️"}</span><div class="rail-item-body build-queue-pulse"><b>${bldName(bid)||bid}</b><div class="pb"><i style="width:${pct}%"></i></div><span class="hint">${eta?t("common.ticks",{n:eta}):""}</span></div></div>`;
    });
  }
  h+=`</div>`;
  const feedAll=(S.status&&Array.isArray(S.status.player_feed))?S.status.player_feed:[];
  // Rejected commands (toasted at action time) don't belong in the activity feed.
  const feed=(typeof isRejectedFeedItem==="function")?feedAll.filter(it=>!isRejectedFeedItem(it)):feedAll;
  const showTick=(typeof debugMode==="function")&&debugMode();
  if(feed.length){
    h+=`<div class="rail-section"><div class="rail-label">${t("rails.activity")}</div>`;
    feed.slice(0,4).forEach(it=>{
      const icon=typeof feedItemIcon==="function"?feedItemIcon(it):"📋";
      const title=typeof feedItemTitle==="function"?feedItemTitle(it):String(it.summary||it.kind||"");
      const feedOnClick=(typeof isCombatFeedItem==="function"&&isCombatFeedItem(it))
        ? `onclick='openFeedCombatItem(${JSON.stringify(it).replace(/'/g,"&#39;")})'`
        : `onclick="switchTab('reports')"`;
      h+=`<div class="rail-item compact clickable feed-rail-item" data-testid="feed-rail-item" ${feedOnClick}><span>${icon}</span><div class="rail-item-body"><b>${escHtml(String(title).slice(0,72))}</b>${(showTick&&it.tick!=null)?`<span class="hint"> · tick ${it.tick}</span>`:""}</div></div>`;
    });
    h+=`</div>`;
  }
  const travels=activeTravels();
  if(travels.length){
    h+=`<div class="rail-section"><div class="rail-label">${t("rails.marches")}</div>`;
    travels.slice(0,5).forEach(tr=>{
      h+=`<div class="rail-item clickable march-rail-item" data-testid="march-rail-item" onclick="switchTab('map')"><span>${travelTroopIcon(tr)}</span><div class="rail-item-body"><b>${travelMissionLabel(tr)}</b><span class="hint">${formatTravelLine(tr)}</span></div></div>`;
    });
    h+=`</div>`;
  }
  const sieges=activeSieges();
  if(sieges.length){
    h+=`<div class="rail-section"><div class="rail-label">${t("rails.siege")}</div>`;
    sieges.slice(0,3).forEach(s=>{
      const pct=Math.min(100,Math.round(100*Number(s.progress_ticks||0)/Math.max(1,Number(s.required_ticks||1))));
      h+=`<div class="rail-item"><span>🏰</span><div class="rail-item-body"><b>(${s.target_x},${s.target_y})</b><div class="pb"><i style="width:${pct}%"></i></div><span class="hint">${pct}%${s.breach_ready?t("rails.breach"):""}</span></div></div>`;
    });
    h+=`</div>`;
  }
  body.innerHTML=h;
}

function inspectorBuildingHtml(id){
  if(!id||typeof buildingInspectorInnerHtml!=="function") return "";
  return buildingInspectorInnerHtml(id);
}

function inspectorMapTileHtml(){
  if(S.tab!=="map"||!S.sel||typeof sidePanel!=="function") return "";
  const guide=((S.status&&S.status.map_guidance)||{}).recommended_target||null;
  const seasonStrip=compactSeasonStripHtml({mapContext:true});
  return `${seasonStrip}<div class="inspector-context inspector-map" data-testid="inspector-map-tile">${sidePanel(S.sel, guide)}</div>`;
}

function inspectorQuestHtml(){
  const items=firstDayQuestItems&&typeof firstDayQuestItems==="function"?firstDayQuestItems():[];
  const active=items.find(q=>q&&!q.done)||items[0];
  if(!active) return "";
  const pct=Math.min(100,Math.round(100*(active.progress||0)/(active.target||1)));
  let cta="";
  const locallyClaimed = typeof isQuestClaimedLocally==="function" && isQuestClaimedLocally(active.id);
  if(active.done&&!active.claimed&&!locallyClaimed){
    cta=`<button class="btn gold sm" style="width:100%;margin-top:10px" data-testid="inspector-quest-claim" onclick="claimQuest('${active.id}')">${escHtml(t("quests.claimReward"))}</button>`;
  } else if(!active.done&&active.cta){
    cta=`<button class="btn gold sm" style="width:100%;margin-top:10px" data-testid="inspector-quest-cta" onclick="questCta('${active.cta.action||""}')">${escHtml(active.cta.label||t("quests.go"))}</button>`;
  }
  return `<div class="inspector-context inspector-quest" data-testid="inspector-quest-detail">
    <div class="inspector-layer">${escHtml(t("quests.firstDay"))}</div>
    <div class="inspector-title"><span>⭐</span><div><b>${escHtml(resolveLabel(active)||active.title||"")}</b></div></div>
    <div class="inspector-desc">${escHtml(active.description||"")}</div>
    <div class="qpb" style="margin-top:8px"><i style="width:${pct}%"></i></div>${cta}
  </div>`;
}

function inspectorResearchHtml(){
  if(vsUiHidden("research")) return "";
  if(typeof renderResearchPanel!=="function"||!hasResearchLab||!hasResearchLab()) return "";
  const panel=renderResearchPanel();
  if(!panel) return "";
  return `<div class="inspector-context inspector-research" data-testid="inspector-research">${panel.outerHTML}</div>`;
}

function renderAttentionMetaStrip(){
  let h="";
  const gv=(S.status&&S.status.governance_surface)||null;
  const gvChips=(gv&&Array.isArray(gv.chips))?gv.chips:[];
  if(!vsUiHidden("dao")&&!vsUiHidden("governance_surface")&&gv&&gv.visible&&gvChips.length){
    h+=`<div class="rail-section gov-rail-section" data-testid="gov-rail-section">${railSectionHead(t("rails.governance"),true)}<div class="rail-section-body">`;
    if(gv.headline) h+=`<div class="rs" style="color:var(--ink3);font-size:11px;margin-bottom:6px">${escHtml(gv.headline)}</div>`;
    gvChips.slice(0,2).forEach(c=>{
      h+=`<div class="rail-item compact clickable" onclick='openGovChip(${JSON.stringify(c).replace(/'/g,"&#39;")})'><span>🗳️</span><div class="rail-item-body"><b>${escHtml(resolveLabel(c))}</b>${c.hint?`<span class="hint">${escHtml(c.hint)}</span>`:""}</div></div>`;
    });
    h+=`</div></div>`;
  }
  const arc=(S.status&&S.status.content_arc)||null;
  if(!vsUiHidden("content_arc")&&arc&&arc.title){
    h+=`<div class="rail-section content-arc-rail" data-testid="content-arc-rail"><div class="rail-label">${t("rails.story")}</div><div class="rail-item compact"><span>📜</span><div class="rail-item-body"><b>${escHtml(arc.title)}</b>${arc.next_act_tease?`<span class="hint">${escHtml(arc.next_act_tease)}</span>`:""}</div></div></div>`;
  }
  const rs=typeof retentionSurface==="function"?retentionSurface():null;
  const daily=rs&&rs.daily;
  if(daily&&daily.enabled){
    const prog=`${daily.quests_done||0}/${daily.quests_total||0}`;
    h+=`<div class="rail-section retention-daily-rail" data-testid="retention-daily-rail"><div class="rail-label">${t("rails.daily")}</div><div class="rail-item compact"><span>☀️</span><div class="rail-item-body"><b>${daily.can_claim?t("daily.rewardReady"):t("daily.tasks",{prog})}</b>${daily.ticks_until_reset?`<span class="hint"> · ${t("daily.resetIn",{n:daily.ticks_until_reset})}</span>`:""}</div></div></div>`;
  }
  const incoming=[];
  const lr=S.status&&S.status.last_rejected;
  if(lr&&lr.reason) incoming.push({icon:"⛔",text:rejectMsg(lr)});
  const cliff=rs&&rs.primary_cliffhanger;
  if(cliff&&cliff.headline) incoming.push({icon:"⏳",text:escHtml(cliff.headline)});
  activeTravels().slice(0,2).forEach(tr=>{
    if(travelEtaTicks(tr)<=3) incoming.push({icon:travelTroopIcon(tr),text:t("travel.soon")+formatTravelLine(tr)});
  });
  activeSieges().slice(0,1).forEach(s=>{
    incoming.push({icon:"🏰",text:t("rails.siegeAt",{x:s.target_x,y:s.target_y})});
  });
  if(incoming.length){
    h+=`<div class="rail-section"><div class="rail-label">${t("rails.incoming")}</div>`;
    incoming.slice(0,3).forEach(it=>{
      h+=`<div class="rail-item compact"><span>${it.icon}</span><div class="rail-item-body">${it.text}</div></div>`;
    });
    h+=`</div>`;
  }
  const soc=(S.status&&S.status.social_surface)||null;
  if(!vsUiHidden("social_surface")&&soc&&!S.useLegacyStrips){
    h+=`<div class="rail-section social-rail-section" data-testid="social-rail-section"><div class="rail-label">${t("rails.social")}</div>`;
    if(soc.rank!=null) h+=`<div class="hint">${escHtml(t("social.rank",{n:soc.rank}))}</div>`;
    const tops=Array.isArray(soc.top_players)?soc.top_players:[];
    tops.slice(0,3).forEach((p,i)=>{
      // R15 BLOK E: prefer human display name; raw player_id (guest_00001)
      // is a bug per "no raw IDs in player copy" rule.
      const displayName=String(p.display_name||p.name||p.desired_name||p.player_id||"?").slice(0,16);
      h+=`<div class="rail-item compact" data-player-id="${escHtml(String(p.player_id||""))}"><span>${i+1}.</span><div class="rail-item-body"><b>${escHtml(displayName)}</b><span class="hint"> · ${escHtml(String(p.score||0))}</span></div></div>`;
    });
    if(soc.rival_nearby) h+=`<div class="hint">${escHtml(t("social.rivalNear"))}</div>`;
    h+=`</div>`;
  }
  const ds=(S.status&&S.status.dungeon_suggestion)||null;
  if(ds&&ds.x!=null&&ds.y!=null){
    h+=`<div class="rail-section dungeon-suggest-rail" data-testid="dungeon-suggest-rail"><div class="rail-label">${t("dungeon.suggestRail")}</div>
      <div class="rail-item compact clickable" onclick="dungeonSuggestionAction()"><span>🗝️</span>
      <div class="rail-item-body"><b>${escHtml(t("flow.dungeon_enter",{x:ds.x,y:ds.y}))}</b></div></div></div>`;
  }
  const seasonInline=compactSeasonStripHtml({});
  if(seasonInline) h+=seasonInline;
  return h;
}

function renderInspectorPanel(){
  const body=$("#attentionRailBody"); if(!body) return;
  if(!statusHasVillage()){
    body.innerHTML=emptyStateHtml({icon:"🏘️",title:t("rail.now.empty"),testid:"inspector-empty",
      ctaHtml:`<button class="btn gold sm empty-state-cta" data-testid="attention-primary-cta" onclick="restartSessionFromUi()">${escHtml(t("common.startVillage"))}</button>`});
    return;
  }
  if(S.selectedBuilding&&inspectorBuildingHtml(S.selectedBuilding)){
    let inner=inspectorBuildingHtml(S.selectedBuilding);
    if((S.selectedBuilding==="wall"||S.selectedBuilding==="barracks")&&typeof defenseTacticPanelHtml==="function"){
      inner+=`<div data-testid="defense-tactic-panel-host">${defenseTacticPanelHtml()}</div>`;
    }
    body.innerHTML=`<div class="inspector-card" data-testid="inspector-building">${inner}</div>`;
    return;
  }
  if(S.tab==="map"&&S.sel){
    body.innerHTML=inspectorMapTileHtml();
    return;
  }
  if(S.tab==="quests"||S._inspectorQuestFocus){
    const qh=inspectorQuestHtml();
    if(qh){ body.innerHTML=qh; return; }
  }
  if(S._showResearchInspector&&inspectorResearchHtml()){
    body.innerHTML=inspectorResearchHtml();
    return;
  }
  const pf=(S.status&&S.status.player_flow)||{};
  const acts=(pf.available_actions||[]);
  const primary=(typeof flowPrimaryAction==="function"?flowPrimaryAction():null)
    ||acts.find(a=>a&&a.enabled!==false)||acts[0]||null;
  let h=`<div class="inspector-context inspector-now" data-testid="inspector-now">`;
  if(primary){
    const pl=escHtml(resolveLabel(primary));
    h+=`<div class="attention-primary">${pl||t("shell.nextStep")}</div>`;
    h+=`<button class="btn gold sm empty-state-cta" style="width:100%;margin-top:10px" data-testid="attention-primary-cta" ${primary.enabled===false?"disabled":""}
      onclick='doFlowAction(${JSON.stringify(primary).replace(/'/g,"&#39;")})'>▶ ${pl||t("shell.do")}</button>`;
    if(primary.enabled===false&&primary.reason){
      h+=`<div class="rs" style="color:var(--bad);font-size:11px;margin-top:6px">${escHtml(resolveActionReason(primary))}</div>`;
    }
  } else {
    h+=emptyStateHtml({icon:"🎯",title:t("rails.fulfillQuest"),hint:t("empty.inspectorHint"),testid:"inspector-empty-action",
      ctaHtml:`<button class="btn gold sm empty-state-cta" data-testid="attention-primary-cta" onclick="switchTab('quests')">${escHtml(t("firstDay.openQuests"))}</button>`});
  }
  h+=`</div>`;

  h+=renderInspectorDepthSections();

  body.innerHTML=h;
}

function renderInspectorDepthSections(){
  let h="";
  const ms=vsUiHidden("mafia")?null:mafiaSurface();
  const mafiaOps=(ms&&Array.isArray(ms.active_ops))?ms.active_ops:[];
  const branchChoices=(ms&&Array.isArray(ms.branch_choices))?ms.branch_choices:[];
  if(mafiaOps.length){
    h+=`<div class="rail-section" data-testid="mafia-rail-section"><div class="rail-label">${t("rails.mafia")}</div>`;
    mafiaOps.slice(0,3).forEach(op=>{
      const eta=Math.max(0,Number(op.ticks_left||0));
      h+=`<div class="rail-item compact" data-testid="mafia-rail-item"><span>🕶️</span><div class="rail-item-body"><b>${escHtml(mafiaOpLabel(op))}</b>${eta?`<span class="hint"> · ${t("common.ticks",{n:eta})}</span>`:""}</div></div>`;
    });
    h+=`</div>`;
  } else if(branchChoices.length){
    h+=`<div class="rail-section" data-testid="mafia-branch-section">${railSectionHead(t("rails.mafia"),true)}`;
    h+=`<div class="rail-section-body"><div class="rs" style="color:var(--ink3);font-size:11px;margin-bottom:6px">${ms&&ms.has_hq?t("mafia.branchHint"):t("mafia.needHq")}</div>`;
    h+=`<div class="mafia-choice-cards">`;
    branchChoices.forEach(ch=>{
      const lk=String(ch.label_key||"").trim();
      const lbl=(lk&&t(lk)!==lk)?t(lk):String(ch.type||"");
      const locked=!ch.available;
      const click=!locked?` onclick="launchMafiaOp('${escHtml(String(ch.type||""))}')"`: "";
      const launchCls=!locked?" clickable mafia-branch-launch":"";
      const ic=mafiaBranchIcon(ch.type);
      h+=`<div class="mafia-choice-card mafia-branch-item mafia-choice-illustrated${launchCls}" data-testid="mafia-branch-item" data-type="${escHtml(ch.type||"")}"${click}>
        <span class="mafia-choice-art mafia-art-${escHtml(String(ch.type||"default"))}"></span>
        <span class="mafia-choice-icon">${ic}</span>
        <div class="mafia-choice-body"><b>${escHtml(lbl)}</b>${locked?`<span class="hint"> · ${t("mafia.locked")}</span>`:""}</div>
      </div>`;
    });
    h+=`</div></div></div>`;
  }

  if(S.tab!=="map"){
    h+=`<div class="rail-section rail-section-collapsible">${railSectionHead(t("rails.opportunity"),true)}`;
    h+=`<div class="rail-section-body">`;
    const deck=sortDeckForSession((S.status&&S.status.target_deck)||[]).slice(0,2);
    if(!deck.length){
      h+=`<div class="rail-empty">${t("rails.scoutForTargets")}</div>`;
    } else {
      deck.forEach(tgt=>{
        const flavor=(tgt.target_flavor||{});
        const tx=tgt.tile&&tgt.tile.x!=null?Number(tgt.tile.x):null;
        const ty=tgt.tile&&tgt.tile.y!=null?Number(tgt.tile.y):null;
        const jump=(tx!=null&&ty!=null)?`centerMapOnTile(${tx},${ty})`:"switchTab('map')";
        const deckAct=typeof deckFlowAction==="function"?deckFlowAction(tgt):null;
        const deckBtn=deckAct?`<button type="button" class="btn sm gold deck-rail-action" data-testid="deck-rail-action" onclick='doFlowAction(${JSON.stringify(deckAct).replace(/'/g,"&#39;")})'>▶</button>`:"";
        h+=`<div class="rail-item compact clickable" onclick="${jump}"><span>🎯</span><div class="rail-item-body"><b>${escHtml(resolveDeckHeadline(tgt)||resolveLabel(tgt)||t("army.target"))}</b><span class="hint">${escHtml(typeof scoutFlavorHook==="function"?scoutFlavorHook(flavor):(flavor.hook||""))}</span>${deckBtn}</div></div>`;
      });
    }
    h+=`</div></div>`;
  }
  return h;
}

function renderAttentionRail(){
  renderInspectorPanel();
}

function renderGameShell(){
  renderActivityRail();
  renderInspectorPanel();
  if(S.selectedBuilding) renderBuildingInspector(S.selectedBuilding);
  initRailPanelToggles();
  initRailHoverExpand();
}

let _railTogglesBound = false;
function initRailPanelToggles(){
  if(_railTogglesBound) return;
  document.querySelectorAll(".rail-panel-toggle").forEach(btn=>{
    btn.addEventListener("click", function(e){
      e.stopPropagation();
      const rail = btn.closest(".activity-rail, .attention-rail, .inspector-panel");
      if(!rail) return;
      const collapsed = rail.classList.toggle("rail-collapsed");
      btn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      const isLeft = rail.classList.contains("activity-rail");
      btn.textContent = collapsed ? (isLeft ? "▶" : "◀") : (isLeft ? "◀" : "▶");
    });
  });
  _railTogglesBound = true;
}

let _railHoverBound = false;
function initRailHoverExpand(){
  if(_railHoverBound) return;
  document.querySelectorAll(".activity-rail.rail-icon-strip").forEach(rail=>{
    rail.addEventListener("mouseenter", function(){
      if(window.matchMedia("(hover: hover)").matches) rail.classList.remove("rail-collapsed");
    });
    rail.addEventListener("mouseleave", function(){
      if(window.matchMedia("(hover: hover)").matches && document.getElementById("gameShell")?.classList.contains("rail-collapse-default")){
        rail.classList.add("rail-collapsed");
      }
    });
  });
  _railHoverBound = true;
}
window.renderInspectorPanel=renderInspectorPanel;
window.renderAttentionRail=renderAttentionRail;
window.renderGameShell=renderGameShell;
window.vsUiHidden=vsUiHidden;
