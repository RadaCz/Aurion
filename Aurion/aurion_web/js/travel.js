"use strict";

function activeTravels(){
  const fromHome=(S.uiHome&&Array.isArray(S.uiHome.movements))?S.uiHome.movements:null;
  const raw=fromHome||(S.status&&Array.isArray(S.status.travels)?S.status.travels:[]);
  return raw.filter(tr=>tr&&typeof tr==="object");
}

function isHostileTravel(tr){
  // An incoming enemy strike (NPC retaliation), not one of our own marches.
  if(!tr||typeof tr!=="object") return false;
  if(tr.hostile===true) return true;
  const typ=String(tr.type||"").toUpperCase();
  return String(tr.mission||"")==="retaliation"||typ.indexOf("RETALIATION")>=0;
}
window.isHostileTravel=isHostileTravel;
function travelMissionLabel(tr){
  if(!tr||typeof tr!=="object") return t("travel.march");
  const typ=String(tr.type||"").toUpperCase();
  if(tr.phase==="return"||tr.mission==="return") return t("travel.return");
  if(typ.includes("RETALIATION")||String(tr.mission||"")==="retaliation"||tr.hostile) return t("defense.travelLabel");
  if(typ.includes("SCOUT")) return t("travel.scout");
  if(typ.includes("RAID")||typ.includes("BATTLE")) return t("travel.raid");
  if(typ.includes("EXPEDITION")) return t("travel.expedition");
  return t("travel.march");
}

function travelTroopIcon(tr){
  const hint=(tr&&tr.troop_hint)||"infantry";
  if(hint==="scout") return "🔭";
  if(hint==="archer") return "🏹";
  return "⚔️";
}
function travelTroopUnitKey(tr){
  const hint=(tr&&tr.troop_hint)||"infantry";
  if(hint==="scout") return "scout";
  if(hint==="archer") return "archer";
  return "militia";
}
function travelTroopFigurineHtml(tr, size){
  if(typeof unitFigurineHtml!=="function") return travelTroopIcon(tr);
  return unitFigurineHtml(travelTroopUnitKey(tr), {size:Number(size)||22});
}
window.travelTroopFigurineHtml=travelTroopFigurineHtml;
window.travelTroopUnitKey=travelTroopUnitKey;

function travelEtaTicks(tr){
  const tick=(S.status&&S.status.tick)||0;
  const end=Number(tr.execute_tick||tr.arrival_tick||0);
  return Math.max(0,end-tick);
}

function formatTravelLine(tr){
  const eta=travelEtaTicks(tr);
  const fx=Number(tr.from_x), fy=Number(tr.from_y);
  const tx=Number(tr.to_x), ty=Number(tr.to_y);
  const coords=`(${fx},${fy})→(${tx},${ty})`;
  const phase=tr.phase==="return"?t("travel.returnPhase"):"";
  return `${travelMissionLabel(tr)} ${coords}${phase} · ${eta||"?"} ticks`;
}

function travelsAtTile(x,y){
  return activeTravels().filter(tr=>{
    const fx=Number(tr.from_x), fy=Number(tr.from_y);
    const tx=Number(tr.to_x), ty=Number(tr.to_y);
    return (fx===x&&fy===y)||(tx===x&&ty===y);
  });
}

function travelOverlayForTile(x,y){
  const list=travelsAtTile(x,y);
  if(!list.length) return null;
  const outbound=list.find(tr=>Number(tr.to_x)===x&&Number(tr.to_y)===y&&tr.phase!=="return");
  const inbound=list.find(tr=>Number(tr.to_x)===x&&Number(tr.to_y)===y);
  const trip=outbound||inbound||list[0];
  return {travel:trip, icon:travelTroopIcon(trip), label:formatTravelLine(trip)};
}

function activeSieges(){
  const st=S.status||{};
  if(Array.isArray(st.sieges_view)) return st.sieges_view;
  if(Array.isArray(st.sieges)) return st.sieges;
  return [];
}

function siegeAtTile(x,y){
  return activeSieges().find(s=>Number(s.target_x)===Number(x)&&Number(s.target_y)===Number(y))||null;
}

function marchingTroopCount(unit){
  let n=0;
  activeTravels().forEach(tr=>{
    if(tr.phase==="return") return;
    const troops=tr.troops||tr.squad||{};
    if(typeof tr[unit]==="number") n+=Math.floor(tr[unit]);
    else if(troops[unit]) n+=Math.floor(troops[unit]);
  });
  return n;
}

function travelRejectToast(retryFn){
  const lr=S.status&&S.status.last_rejected;
  const msg=rejectMsg(lr)+" · "+t("reject.retryHint");
  markRejectHandled();
  toastRetry(msg, retryFn);
}

function handleTravelPostResult(r, retryFn, okToast){
  if(r&&r.ok){
    if(okToast) toast(okToast);
    return true;
  }
  travelRejectToast(retryFn);
  return false;
}
