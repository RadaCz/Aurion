"use strict";
// ---- API base: same-origin (the stack serves play.html and /api behind one proxy).
// Override order: ?api=<origin> query param, then window.AURION_API, else same-origin "". ----
const API = (()=>{
  try{ const q=new URLSearchParams(location.search).get("api"); if(q) return String(q); }catch(_e){}
  return (typeof window!=="undefined" && window.AURION_API) ? String(window.AURION_API) : "";
})();
const SKEY = "aurion.play.session.v1";
const SQUAD_UNITS = ["militia", "archer"];
const S = { sess:null, status:null, tab:"village", villageView:"fields", map:null, mapCenter:{x:0,y:0}, sel:null, quests:null, busy:false, onb:null, onbHidden:false, useLegacyStrips:false, selectedBuilding:null, selectedSquad:{militia:0, archer:0}, activeVillageId:null };
function buildingLevel(blds, name){
  const b=blds||{};
  const n=String(name||"");
  if(n==="farm"||n==="crop_field") return Math.max(Number(b.farm||0), Number(b.crop_field||0));
  return Number(b[n]||0);
}
function ensureSelectedSquad(){ SQUAD_UNITS.forEach(k=>{ if(typeof S.selectedSquad[k]!=="number") S.selectedSquad[k]=0; }); }
function homeTroopCount(unit){ return Math.floor(((S.status&&S.status.troops)||{})[unit]||0); }
function clampSquadSelection(){
  ensureSelectedSquad();
  SQUAD_UNITS.forEach(k=>{ S.selectedSquad[k]=Math.max(0, Math.min(homeTroopCount(k), Math.floor(S.selectedSquad[k]||0))); });
}
function setSquadSelect(unit,n){ ensureSelectedSquad(); S.selectedSquad[unit]=Math.max(0, Math.min(homeTroopCount(unit), Math.floor(n||0))); }
function adjustSquadSelect(unit,delta){ setSquadSelect(unit, (S.selectedSquad[unit]||0)+delta); }
function squadSelectedTotal(){ ensureSelectedSquad(); return SQUAD_UNITS.reduce((sum,k)=>sum+(S.selectedSquad[k]||0), 0); }
function selectedMilitiaForExpedition(){ return Math.floor(S.selectedSquad.militia||0); }
function selectedArcherForExpedition(){ return Math.floor(S.selectedSquad.archer||0); }
function expeditionMilitia(){
  const sel=selectedMilitiaForExpedition();
  if(sel>0) return sel;
  return homeTroopCount("militia");
}
function expeditionArcher(){
  const sel=selectedArcherForExpedition();
  if(sel>0) return sel;
  return homeTroopCount("archer");
}
function expeditionTroops(){
  return {militia: expeditionMilitia(), archer: expeditionArcher()};
}
const INACTIVITY_MS = 15 * 60 * 1000;
let _inactivityTimer = null;

const BLD = {
  hq:        {key:"building.hq", e:"🏰", descKey:"building.hq.desc"},
  lumberyard:{key:"building.lumberyard", e:"🪵", descKey:"building.lumberyard.desc"},
  clay_pit:  {key:"building.clay_pit", e:"🧱", descKey:"building.clay_pit.desc"},
  iron_mine: {key:"building.iron_mine", e:"⛏️", descKey:"building.iron_mine.desc"},
  crop_field:{key:"building.crop_field", e:"🌾", descKey:"building.crop_field.desc"},
  farm:      {key:"building.farm", e:"🍞", descKey:"building.farm.desc"},
  warehouse: {key:"building.warehouse", e:"📦", descKey:"building.warehouse.desc"},
  granary:   {key:"building.granary", e:"🌾", descKey:"building.granary.desc"},
  market:    {key:"building.market", e:"🏪", descKey:"building.market.desc"},
  barracks:  {key:"building.barracks", e:"⚔️", descKey:"building.barracks.desc"},
  wall:      {key:"building.wall", e:"🛡️", descKey:"building.wall.desc"},
  workshop:  {key:"building.workshop", e:"🛠️", descKey:"building.workshop.desc"},
};
function bldName(k){ return t(BLD[k]?.key || k); }
function bldDesc(k){ return t(BLD[k]?.descKey || ""); }
// v711: crop_field is THE food building in the build UI; `farm` stays only as
// a hidden data alias (engine seeds write it; bldLevel maxes the two keys).
const BLD_ORDER = ["hq","lumberyard","clay_pit","iron_mine","crop_field","warehouse","barracks","wall","workshop"];
const FIELD_ORDER = ["lumberyard","clay_pit","iron_mine","crop_field"];
// v711: market + rally_point removed — phantom BUILDINGS the canonical catalog
// never knew (the Market feature/NPC trader keeps its modal; only the fake
// building identity is gone).
const CENTER_ORDER = ["hq","warehouse","barracks","wall","workshop"];
const RES = [
  {k:"wood", key:"resource.wood", e:"🪵", c:"--wood"},
  {k:"clay", key:"resource.clay", e:"🧱", c:"--clay"},
  {k:"iron", key:"resource.iron", e:"⛏️", c:"--iron"},
  {k:"food", key:"resource.food", e:"🌾", c:"--food"},
];
function resName(k){ const r=RES.find(x=>x.k===k); return r ? t(r.key) : k; }
const TERR = {
  plains:   {c:"#3f7a3a", e:"", key:"terrain.plains"},
  plain:    {c:"#3f7a3a", e:"", key:"terrain.plain"},
  forest:   {c:"#1f4a26", e:"🌲", key:"terrain.forest"},
  mountains:{c:"#5a5f6e", e:"⛰️", key:"terrain.mountains"},
  hills:    {c:"#6e6a3e", e:"⛰", key:"terrain.hills"},
  lake:     {c:"#2a5a86", e:"🌊", key:"terrain.lake"},
  water:    {c:"#2a5a86", e:"🌊", key:"terrain.water"},
  swamp:    {c:"#3a4a3a", e:"🦟", key:"terrain.swamp"},
  desert:   {c:"#9a8550", e:"🏜️", key:"terrain.desert"},
};
const terrLabel = k => (TERR[k] && t(TERR[k].key)) || k || "?";
const $ = s => document.querySelector(s);
const el = (t,c,h)=>{const e=document.createElement(t); if(c)e.className=c; if(h!=null)e.innerHTML=h; return e;};
function toast(msg, bad){ const el=$("#toast"); el.textContent=msg; el.className="toast show"+(bad?" bad":""); clearTimeout(el._t); el._t=setTimeout(()=>{ el.className="toast"; el.textContent=""; }, bad?4200:2600); }
function toastRetry(msg, retryFn){
  const el=$("#toast"); if(!el) return;
  el.className="toast show bad";
  el.innerHTML=escHtml(msg)+' <button type="button" class="btn sm gold toast-retry">'+t("common.retry")+'</button>';
  const btn=el.querySelector(".toast-retry");
  if(btn) btn.onclick=()=>{ el.className="toast"; el.textContent=""; if(typeof retryFn==="function") retryFn(); };
  clearTimeout(el._t);
  el._t=setTimeout(()=>{ el.className="toast"; el.textContent=""; }, 8000);
}
