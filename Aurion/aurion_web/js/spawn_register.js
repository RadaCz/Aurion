"use strict";
/* Immersion v7 — REG1 spawn overlay: name, village, faction */

const SPAWN_FACTIONS=["ferrogoth","sylvan","astra","nocturna","humans"];
const SPAWN_PROFILE_KEY="aurion.spawn_profile";

function spawnDefaultNames(){
  const pid=(S.sess&&S.sess.player_id)||"commander";
  return {player:pid.replace(/^guest_/i,"Guest "), village:t("spawn.defaultVillage",{name:pid.replace(/^guest_/i,"")})};
}

function renderSpawnOverlay(){
  if(typeof isOnboardPlayActive==="function"&&isOnboardPlayActive()&&statusHasVillage()){ hideSpawnOverlay(); return; }
  try{
    if(new URLSearchParams(location.search).get("onboard")==="1"&&statusHasVillage()){ hideSpawnOverlay(); return; }
  }catch(_e){}
  if(statusHasVillage()){
    hideSpawnOverlay();
    return;
  }
  let ov=$("#spawnOverlay");
  if(!ov){
    ov=el("div","spawn-overlay");
    ov.id="spawnOverlay";
    ov.dataset.testid="spawn-overlay";
    document.body.appendChild(ov);
  }
  ov.style.display="flex";
  const defs=spawnDefaultNames();
  let saved=null;
  try{ saved=JSON.parse(localStorage.getItem(SPAWN_PROFILE_KEY)||"null"); }catch(_e){}
  const pName=(saved&&saved.player_name)||defs.player;
  const vName=(saved&&saved.village_name)||defs.village;
  const faction=(saved&&saved.faction_id)||"ferrogoth";
  const factionCards=SPAWN_FACTIONS.map(fid=>{
    const on=fid===faction;
    const hint=typeof factionEconomyHint==="function"?factionEconomyHint(fid):"";
    return `<button type="button" class="spawn-faction-card${on?" on":""}" data-faction="${escHtml(fid)}" data-testid="spawn-faction-${escHtml(fid)}" title="${escHtml(hint)}">
      <span class="spawn-faction-name">${escHtml(factionLabel(fid))}</span>
      <span class="spawn-faction-hint">${escHtml(hint)}</span>
    </button>`;
  }).join("");
  ov.innerHTML=`<div class="spawn-panel panel" data-testid="spawn-panel" role="dialog">
    <div class="panelhead"><h2>${t("spawn.title")}</h2><span class="hint">${t("spawn.subtitle")}</span></div>
    <div class="spawn-form">
      <label class="spawn-field"><span>${t("spawn.playerName")}</span>
        <input type="text" id="spawnPlayerName" data-testid="spawn-player-name" maxlength="32" value="${escHtml(pName)}"/></label>
      <label class="spawn-field"><span>${t("spawn.villageName")}</span>
        <input type="text" id="spawnVillageName" data-testid="spawn-village-name" maxlength="32" value="${escHtml(vName)}"/></label>
      <div class="spawn-faction-grid" data-testid="spawn-faction-grid">${factionCards}</div>
    </div>
    <button type="button" class="btn gold" style="width:100%;margin-top:14px" data-testid="spawn-submit" id="spawnSubmitBtn">${t("spawn.foundBtn")}</button>
  </div>`;
  ov.querySelectorAll(".spawn-faction-card").forEach(btn=>{
    btn.onclick=()=>{
      ov.querySelectorAll(".spawn-faction-card").forEach(b=>b.classList.remove("on"));
      btn.classList.add("on");
    };
  });
  ov.querySelector("#spawnSubmitBtn").onclick=()=>submitSpawnRegister();
}

function hideSpawnOverlay(){
  const ov=$("#spawnOverlay");
  if(ov){ ov.style.display="none"; ov.innerHTML=""; }
}

async function submitSpawnRegister(){
  const ov=$("#spawnOverlay");
  const playerName=(ov&&ov.querySelector("#spawnPlayerName")||{}).value||"";
  const villageName=(ov&&ov.querySelector("#spawnVillageName")||{}).value||"";
  const factionEl=ov&&ov.querySelector(".spawn-faction-card.on");
  const factionId=factionEl?factionEl.getAttribute("data-faction"):"ferrogoth";
  if(!String(playerName).trim()||!String(villageName).trim()){
    toast(t("spawn.missingFields"),true);
    return;
  }
  if(busyGate()) return;
  S.busy=true;
  const btn=ov&&ov.querySelector("#spawnSubmitBtn");
  if(btn) btn.disabled=true;
  try{
    if(!S.sess) await startFreshSession();
    if(statusHasVillage()){
      hideSpawnOverlay();
      await refresh(true);
      return;
    }
    const body={
      player_name:String(playerName).trim(),
      nickname:String(playerName).trim(),
      village_name:String(villageName).trim(),
      faction_id:String(factionId||"ferrogoth")
    };
    const j=await apiPost("/api/game/register",body);
    try{
      localStorage.setItem(SPAWN_PROFILE_KEY,JSON.stringify({
        player_name:body.player_name,
        village_name:body.village_name,
        faction_id:body.faction_id
      }));
    }catch(_e){}
    if(j&&j.village_id&&S.sess) S.sess.village_id=j.village_id;
    toast(t("spawn.founded"));
    hideSpawnOverlay();
    await refresh(true);
    switchTab("village");
  }catch(e){
    toast(t("spawn.err",{msg:e.message}),true);
  }finally{
    S.busy=false;
    if(btn) btn.disabled=false;
  }
}

window.renderSpawnOverlay=renderSpawnOverlay;
window.hideSpawnOverlay=hideSpawnOverlay;
window.submitSpawnRegister=submitSpawnRegister;
