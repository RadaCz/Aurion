"use strict";
function pid(){ return S.sess ? S.sess.player_id : ""; }
function hdr(){ return S.sess && S.sess.session_token ? {"X-AURION-SESSION":S.sess.session_token} : {}; }

function statusHasVillage(){
  const s=S.status||{};
  const v=s.village||{};
  if(s.has_village===true) return true;
  if(s.village_id) return true;
  if(v.exists===true) return true;
  if(v.id) return true;
  return false;
}

async function waitForGameApi(maxSec){
  const deadline=Date.now()+(maxSec||12)*1000;
  while(Date.now()<deadline){
    try{
      const r=await fetch(API+"/api/health",{cache:"no-store"});
      if(r.ok) return true;
    }catch(_e){}
    await new Promise(res=>setTimeout(res,400));
  }
  throw new Error(t("api.serverNotReady"));
}

async function startFreshSession(opts){
  localStorage.removeItem(SKEY);
  await waitForGameApi(15);
  // Entry flow may pass a chosen commander name + faction; both are optional.
  const body={};
  if(opts&&opts.desired_name) body.desired_name=String(opts.desired_name);
  if(opts&&opts.faction_id) body.faction_id=String(opts.faction_id);
  const r = await fetch(API+"/api/game/beta/start",{
    method:"POST",
    headers:{"content-type":"application/json"},
    body:JSON.stringify(body)
  });
  const txt=await r.text();
  let d=null;
  try{ d=JSON.parse(txt); }catch(_e){
    const hint=txt&&txt.trim()?txt.trim().slice(0,80):"invalid JSON";
    throw new Error(r.ok?("beta_start_bad_json: "+hint):("beta/start "+r.status+": "+hint));
  }
  if(!d || d.ok===false || !d.player_id){
    throw new Error((d&&d.error)||"beta_start_failed");
  }
  S.sess={
    player_id:d.player_id,
    session_token:d.session_token,
    village_id:d.village_id,
    // CONTRACT art.1 (audit finding: "chosen name discarded — shows Velitel
    // + guest id"): S.sess never stored the commander name, so every
    // display-name read (#meV pill, shell greeting) fell back to the
    // anonymous label. Keep the server-resolved display name (or the
    // requested one as a fallback) in the persisted session.
    display_name:String(d.display_name||(opts&&opts.desired_name)||"").trim(),
    x:(d.spawn&&d.spawn.x)||0,
    y:(d.spawn&&d.spawn.y)||0
  };
  localStorage.setItem(SKEY, JSON.stringify(S.sess));
  if(typeof AurionGuestSession!=="undefined") AurionGuestSession.write(d.player_id);
  S.mapCenter={x:S.sess.x||0,y:S.sess.y||0};
  // R15 BLOK E: no raw player_id in the top-HUD "me" pill. Prefer
  // display_name (from entry flow's desired_name) or a localized guest
  // label. Raw id kept accessible via data attribute for owner debug.
  const meEl=$("#meV");
  if(meEl){
    let dispName=String(S.sess.display_name||S.sess.desired_name||"").trim();
    if(!dispName || /^guest_/i.test(dispName)) dispName=(typeof t==="function"?t("common.anonymous"):"Anonymous");
    meEl.textContent=dispName;
    try{ meEl.dataset.playerId=String(S.sess.player_id||""); }catch(_e){}
  }
  return d;
}

async function repairMissingVillage(){
  if(S._repairingVillage) return false;
  S._repairingVillage=true;
  try{
    await startFreshSession();
    toast(t("village.founded"));
    await refresh(true);
    return true;
  }finally{
    S._repairingVillage=false;
  }
}

// CONTRACT std.1/2 (audit 2026-07-16 finding 4): ~12 action handlers guard
// on the global S.busy mutex with a bare `return` — a click swallowed while
// another action is in flight used to be a silent no-op, so players
// re-clicked into the void ("4x Train +5 = 1 batch, nothing said why").
// Every gated click now gives immediate visible feedback. Throttled so a
// click burst produces one toast, not a stack.
function busyGate(){
  if(!S.busy) return false;
  const now=Date.now();
  if(!S._busyToastAt || (now - S._busyToastAt) > 1400){
    S._busyToastAt = now;
    if(typeof toast==="function") toast(t("common.busyWait"), true);
  }
  return true;
}
window.busyGate=busyGate;

async function restartSessionFromUi(){
  if(busyGate()) return;
  S.busy=true;
  try{
    await startFreshSession();
    await refresh(true);
    switchTab("village");
  }catch(e){
    toast(t("api.villageStartErr",{msg:e.message}), true);
  }finally{
    S.busy=false;
  }
}

function markRejectHandled(){
  const lr=S.status&&S.status.last_rejected;
  const id=(lr&&lr.id)?lr.id:null;
  if(id) S._rejHandled=id;
}

function rejectReasonCode(lr){
  return String((lr&&lr.reason)||"");
}

function rejectReasonLabel(lr){
  // Accepts a bare code ("no_scouts"), a code with detail ("no_scouts: ..."),
  // a code suffix ("Action rejected: no_scouts"), or an already-translated
  // message (returned as-is; reason codes never contain whitespace).
  // Also map known English refusal_explain sentences → codes so a stale
  // detail string never leaks as a dead-end toast.
  const ENGLISH_TO_CODE={
    "No village found at specified coordinates":"no_village_at_coords",
    "No village found at the specified coordinates":"no_village_at_coords",
  };
  const raw=rejectReasonCode(lr);
  const mappedEn=ENGLISH_TO_CODE[raw.trim()];
  const candidates=[mappedEn||"", raw].concat(raw.split(":").map(function(s){ return s.trim(); }));
  for(const c of candidates){ const k="reject."+c; if(c && t(k)!==k) return t(k); }
  if(/\s/.test(raw.trim())) return raw.trim();
  return t("reject.fallback");
}
