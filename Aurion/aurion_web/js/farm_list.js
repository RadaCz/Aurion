"use strict";
/* Farm list (Fáze 2, #41) — a player's personal shortlist of raid/scout targets.
   This is NOT game truth: it is a client-side bookmark (localStorage, same tier as
   S.mapFilters / locale prefs), scoped per player_id so a shared browser doesn't
   bleed lists across accounts. Every detail column (risk, loot, last scout, last
   result) is looked up LIVE from target_deck / player_feed at render time — nothing
   is cached or duplicated here, so the list can never go stale or show fake numbers
   for a target that's since changed or fallen out of range. */

function _farmListKey(){
  const pid=(S.sess&&S.sess.player_id)||"anon";
  return "aurion.farmList."+pid;
}
function farmListGet(){
  try{
    const raw=(typeof localStorage!=="undefined")?localStorage.getItem(_farmListKey()):null;
    const arr=raw?JSON.parse(raw):[];
    return Array.isArray(arr)?arr.filter(e=>e&&Number.isFinite(Number(e.x))&&Number.isFinite(Number(e.y))):[];
  }catch(_e){ return []; }
}
function farmListSet(list){
  try{ if(typeof localStorage!=="undefined") localStorage.setItem(_farmListKey(),JSON.stringify(list||[])); }catch(_e){}
}
function farmListHas(x,y){
  return farmListGet().some(e=>Number(e.x)===Number(x)&&Number(e.y)===Number(y));
}
function farmListToggle(x,y){
  const list=farmListGet();
  const idx=list.findIndex(e=>Number(e.x)===Number(x)&&Number(e.y)===Number(y));
  if(idx>=0) list.splice(idx,1); else list.push({x:Number(x),y:Number(y)});
  farmListSet(list);
  return idx<0; // true when the coord was just added
}
window.farmListGet=farmListGet;
window.farmListHas=farmListHas;
window.farmListToggle=farmListToggle;

// Live enrichment: pull risk/loot/recommended troops from the CURRENT target_deck
// (if the coord is still in range) and last-scout/last-result from the player feed
// by matching coords the same way reportViewModel already does (reportCoordsFrom).
function farmListEnrich(entry){
  const x=Number(entry.x), y=Number(entry.y);
  const dt=(typeof deckTargetAt==="function")?deckTargetAt(x,y):null;
  const feed=(S.status&&Array.isArray(S.status.player_feed))?S.status.player_feed:[];
  const wantCoords=x+"|"+y;
  let lastScoutTick=null, lastCombatOutcome=null;
  for(let i=0;i<feed.length;i++){
    const it=feed[i];
    if(!it||typeof it!=="object") continue;
    const co=it.combat_outcome;
    const coords=(typeof reportCoordsFrom==="function")
      ?(reportCoordsFrom((co&&co.headline)||it.summary||"")||null):null;
    if(coords!==wantCoords) continue;
    if(lastScoutTick==null&&String(it.kind||"")==="SCOUT_RESULT") lastScoutTick=(it.tick!=null?it.tick:null);
    if(lastCombatOutcome==null&&co&&co.verdict) lastCombatOutcome=co; // newest match only
    if(lastScoutTick!=null&&lastCombatOutcome!=null) break;
  }
  // Fog gate (mirrors scout_intel_v1's own invariant): defender composition is
  // only ever shown once the LIVE deck confirms this target is actually scouted —
  // never leak troop counts on an unscouted or stale-out-of-range tile.
  const defEst=dt&&dt.defense_estimate;
  const knownDefenders=(defEst&&defEst.confidence==="scouted"&&defEst.known_units)?defEst.known_units:null;
  return {
    x, y, inDeck:!!dt,
    risk:dt?String(dt.risk_band||dt.risk||""):"",
    lootEstimate:dt?(dt.loot_estimate||dt.possible_reward||{}):{},
    recommendedTroops:dt?((dt.recommended_troops||{}).militia):null,
    knownDefenders,
    lastScoutTick,
    lastResult:lastCombatOutcome?String(lastCombatOutcome.verdict):null,
    lastLoot:lastCombatOutcome?(lastCombatOutcome.loot_gained||{}):null,
    lastLosses:lastCombatOutcome?(lastCombatOutcome.units_lost||{}):null
  };
}

function _farmListUnitDictText(dict){
  return Object.entries(dict||{}).filter(([,v])=>Number(v)>0).slice(0,3)
    .map(([k,v])=>`${v} ${(typeof unitName==="function"?unitName(k):null)||resName(k)||k}`).join(", ");
}

function farmListChipsHtml(e){
  const lootTxt=Object.entries(e.lootEstimate||{}).filter(([,v])=>Number(v)>0).slice(0,2)
    .map(([k,v])=>`${v} ${resName(k)||k}`).join(" · ");
  const defendersTxt=_farmListUnitDictText(e.knownDefenders);
  const lastLootTxt=_farmListUnitDictText(e.lastLoot);
  const lastLossesTxt=_farmListUnitDictText(e.lastLosses);
  const chips=[];
  // Round 7 P1-6: skip the "Riziko: unknown" placeholder — either show a
  // real risk band or hide the row entirely.
  if(e.risk && String(e.risk).toLowerCase() !== "unknown") chips.push(`<span class="farm-list-chip">${escHtml(t("combat.targetRisk"))}: ${escHtml(e.risk)}</span>`);
  if(e.recommendedTroops) chips.push(`<span class="farm-list-chip">${escHtml(t("combat.recommendedTroops"))}: ${e.recommendedTroops}</span>`);
  if(lootTxt) chips.push(`<span class="farm-list-chip">${escHtml(lootTxt)}</span>`);
  if(defendersTxt) chips.push(`<span class="farm-list-chip" data-testid="farm-list-known-defenders">${escHtml(t("farmList.knownDefenders",{units:defendersTxt}))}</span>`);
  if(e.lastScoutTick!=null) chips.push(`<span class="farm-list-chip">${escHtml(t("farmList.lastScout",{n:e.lastScoutTick}))}</span>`);
  if(e.lastResult) chips.push(`<span class="farm-list-chip">${escHtml(t("farmList.lastResult",{v:e.lastResult}))}</span>`);
  if(lastLootTxt) chips.push(`<span class="farm-list-chip">${escHtml(t("farmList.lastLoot",{units:lastLootTxt}))}</span>`);
  if(lastLossesTxt) chips.push(`<span class="farm-list-chip">${escHtml(t("farmList.lastLosses",{units:lastLossesTxt}))}</span>`);
  if(!e.inDeck) chips.push(`<span class="farm-list-chip farm-list-oor">${escHtml(t("farmList.outOfRange"))}</span>`);
  return chips.join("");
}

function farmListRowHtml(entry){
  const e=farmListEnrich(entry);
  return `<div class="farm-list-row" data-testid="farm-list-row" data-coords="${e.x}|${e.y}">
    <div class="farm-list-coords">(${e.x},${e.y})</div>
    <div class="farm-list-detail">${farmListChipsHtml(e)}</div>
    <div class="farm-list-actions">
      <button type="button" class="btn sm" data-testid="farm-list-open" onclick="closeGameModal();switchTab('map');if(typeof centerMapOnTile==='function')centerMapOnTile(${e.x},${e.y})">${escHtml(t("farmList.openOnMap"))}</button>
      <button type="button" class="btn sm ghost" data-testid="farm-list-remove" onclick="farmListToggle(${e.x},${e.y});renderFarmListModalBody()">${escHtml(t("farmList.remove"))}</button>
    </div>
  </div>`;
}

function farmListBodyHtml(){
  const list=farmListGet().slice().sort((a,b)=>(a.x-b.x)||(a.y-b.y));
  if(!list.length){
    return `<div class="empty-state-illus" data-testid="farm-list-empty">
      <div class="empty-state-art" aria-hidden="true">🎯</div>
      <div class="empty-state-title">${escHtml(t("farmList.emptyTitle"))}</div>
      <div class="empty-state-hint">${escHtml(t("farmList.emptyHint"))}</div>
    </div>`;
  }
  return `<div class="farm-list-body" data-testid="farm-list-body">${list.map(farmListRowHtml).join("")}</div>`;
}
function renderFarmListModalBody(){
  const body=document.getElementById("gameModalBody");
  if(body) body.innerHTML=farmListBodyHtml();
}
window.renderFarmListModalBody=renderFarmListModalBody;

function openFarmListModal(){
  if(typeof openGameModal!=="function") return;
  openGameModal({title:t("farmList.title"),bodyHtml:farmListBodyHtml(),testId:"farm-list-modal"});
}
window.openFarmListModal=openFarmListModal;
