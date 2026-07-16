"use strict";
/* Open Beta 1.0 — dungeon navigator + recent runs */

async function fetchDungeonNavigator(){
  try{
    return await apiGet("/api/game/dungeons/navigator");
  }catch(_e){ return null; }
}

async function fetchDungeonRecent(limit){
  try{
    return await apiGet("/api/game/dungeons/recent?limit="+(limit||10));
  }catch(_e){ return null; }
}

function dungeonHubKeysHtml(keys){
  const k=keys||{};
  const parts=[];
  if(Number(k.t2||0)>0) parts.push(t("dungeon.keyTier",{tier:2,n:k.t2}));
  if(Number(k.t3||0)>0) parts.push(t("dungeon.keyTier",{tier:3,n:k.t3}));
  if(Number(S.status&&S.status.dungeon_keys||0)>0&&!parts.length){
    parts.push(t("dungeon.keysCount",{n:Number(S.status.dungeon_keys)}));
  }
  if(!parts.length) return `<div class="hint">${escHtml(t("dungeon.noKeys"))}</div>`;
  return `<div class="dungeon-keys-row" data-testid="dungeon-keys-row">${parts.map(p=>`<span class="chip">${escHtml(p)}</span>`).join("")}</div>`;
}

function dungeonHubPoiRow(poi){
  const x=Number(poi.x||0), y=Number(poi.y||0), tier=Number(poi.tier||1);
  const dist=Number(poi.distance||0);
  return `<div class="dungeon-poi-row" data-testid="dungeon-poi-${x}-${y}">
    <div class="dungeon-poi-meta"><b>${escHtml(t("dungeon.tierAt",{tier,x,y}))}</b>
      <span class="hint">${escHtml(t("dungeon.distance",{n:dist}))}</span></div>
    <div class="game-modal-actions-row">
      <button type="button" class="btn sm gold" data-testid="dungeon-start-${x}-${y}"
        onclick="dungeonHubStartRun(${x},${y},${tier})">${escHtml(t("dungeon.startRun"))}</button>
      <button type="button" class="btn sm" data-testid="dungeon-map-${x}-${y}"
        onclick="dungeonHubGoMap(${x},${y})">${escHtml(t("dungeon.goMap"))}</button>
    </div></div>`;
}

function dungeonHubRecentRow(report){
  const tick=Number(report.tick||0);
  const tier=report.dungeon_tier||"?";
  const room=report.dungeon_room||"?";
  const x=report.x||"?", y=report.y||"?";
  const winner=String(report.winner||"?");
  const eventId=String(report.event_id||report.replay_id||"").trim();
  let btns="";
  if(eventId){
    btns=`<button type="button" class="btn sm" data-testid="dungeon-replay-${escHtml(eventId.slice(0,12))}"
      onclick="dungeonHubViewReplay('${escHtml(eventId.replace(/'/g,""))}')">${escHtml(t("dungeon.viewReport"))}</button>`;
  }
  // D2: authoritative gear contribution of the battle (server-computed).
  const gearPct=Math.floor(Number(report.gear_damage_bonus_pct)||0);
  const gearNames=Array.isArray(report.gear_items)?report.gear_items.filter(Boolean):[];
  const gearLine=gearPct>0
    ?`<div class="hint" data-testid="dungeon-gear-line">⚔️ ${escHtml(t("gear.reportLine",{n:gearPct,items:gearNames.join(", ")}))}</div>`
    :"";
  // D3: squad-gear contribution + survivors (server-computed).
  const sqd=(report.squad_gear_delta&&typeof report.squad_gear_delta==="object")?report.squad_gear_delta:{};
  const sqa=Math.floor(Number(sqd.attack)||0), sqf=Math.floor(Number(sqd.defense)||0);
  const surv=(report.squad_survivors&&typeof report.squad_survivors==="object")?report.squad_survivors:{};
  const survTotal=Object.keys(surv).reduce((n,k)=>n+Math.floor(Number(surv[k])||0),0);
  const squadLine=(sqa>0||sqf>0)
    ?`<div class="hint" data-testid="dungeon-squad-line">🛡️ ${escHtml(t("squad.reportLine",{a:sqa,d:sqf,s:survTotal}))}</div>`
    :"";
  return `<div class="dungeon-recent-row" data-testid="dungeon-recent-row">
    <div class="hint"><b>t${tick}</b> · ${escHtml(t("dungeon.recentLine",{tier,room,x,y,winner}))}</div>${gearLine}${squadLine}${btns}</div>`;
}

function dungeonHubBodyHtml(nav, recent){
  let h=`<div class="dungeon-hub" data-testid="dungeon-hub">`;
  h+=`<div class="game-modal-section game-modal-hero">
    <span class="game-modal-terrain-ic">🗝️</span>
    <div class="game-modal-hero-text"><b>${escHtml(t("dungeon.hubTitle"))}</b>
      <span class="hint">${escHtml(t("dungeon.hubHint"))}</span></div></div>`;
  h+=`<div class="game-modal-section">${dungeonHubKeysHtml(nav&&nav.keys)}</div>`;
  const rec=(nav&&nav.recommended)||[];
  h+=`<div class="game-modal-section"><div class="game-modal-section-title">${escHtml(t("dungeon.nearest"))}</div>`;
  if(rec.length){
    rec.slice(0,5).forEach(p=>{ h+=dungeonHubPoiRow(p); });
  } else {
    h+=`<div class="dungeon-empty-state" data-testid="dungeon-empty-state">
      <div class="empty-art">🏚️</div>
      <div class="report-headline">${escHtml(t("dungeon.noPoi"))}</div>
      <div class="report-detail">${escHtml(t("dungeon.emptyRaidHint"))}</div>
      <button type="button" class="btn sm gold" style="width:100%;margin-top:10px" data-testid="dungeon-find-nearest"
      onclick="switchTab('map')">${escHtml(t("dungeon.scanMap"))}</button></div>`;
  }
  h+=`</div>`;
  const items=(recent&&recent.items)||[];
  h+=`<div class="game-modal-section"><div class="game-modal-section-title">${escHtml(t("dungeon.recentRuns"))}</div>`;
  if(items.length){
    items.slice(0,8).forEach(r=>{ h+=dungeonHubRecentRow(r); });
  } else {
    h+=`<div class="hint">${escHtml(t("dungeon.noRecent"))}</div>`;
  }
  h+=`</div></div>`;
  return h;
}

async function openDungeonHubModal(){
  if(typeof openGameModal!=="function") return;
  const nav=await fetchDungeonNavigator();
  const recent=await fetchDungeonRecent(10);
  openGameModal({
    title:t("dungeon.hubModalTitle"),
    bodyHtml:dungeonHubBodyHtml(nav,recent),
    testId:"dungeon-hub-modal",
    wide:true
  });
}

function dungeonHubGoMap(x,y){
  if(typeof closeGameModal==="function") closeGameModal();
  if(typeof centerMapOnTile==="function") centerMapOnTile(x,y);
  else switchTab("map");
}

function dungeonHubStartRun(x,y,tier){
  if(typeof closeGameModal==="function") closeGameModal();
  dungeonHubGoMap(x,y);
  setTimeout(()=>{
    if(typeof openDungeonRaidModal==="function") openDungeonRaidModal(x,y,tier||1);
  },400);
}

async function dungeonHubViewReplay(eventId){
  const rid=String(eventId||"").trim();
  if(!rid) return;
  if(typeof openReplayViewer==="function"){
    if(typeof closeGameModal==="function") closeGameModal();
    await openReplayViewer(rid);
  } else {
    toast(t("combat.replayUnavailable"),true);
  }
}

async function dungeonSuggestionAction(){
  const ds=(S.status&&S.status.dungeon_suggestion)||null;
  if(!ds||ds.x==null||ds.y==null) return;
  const x=Number(ds.x), y=Number(ds.y);
  if(ds.action&&ds.action.api){
    // doFlowAction routes quick/dungeon_enter through
    // interceptDungeonEnterFlowAction → dungeon raid modal (CONTRACT art.7).
    await doFlowAction(ds.action);
    return;
  }
  // CONTRACT art.7 (audit finding 2): never POST quick/dungeon_enter from
  // here — the march-based flow has no continuation UI and silently locks
  // the squad. Open the combat-based raid modal instead.
  dungeonHubStartRun(x,y,Number(ds.tier||1));
}

window.openDungeonHubModal=openDungeonHubModal;
window.dungeonHubStartRun=dungeonHubStartRun;
window.dungeonHubGoMap=dungeonHubGoMap;
window.dungeonHubViewReplay=dungeonHubViewReplay;
window.dungeonSuggestionAction=dungeonSuggestionAction;
