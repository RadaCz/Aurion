"use strict";
/* ---------- Session flow + presentation tempo ---------- */
function sessionMoment(){
  const pf=(S.status&&S.status.player_flow)||{};
  return (pf.session_moment&&typeof pf.session_moment==="object")?pf.session_moment:null;
}
function hasCompletedRaid(){
  const sm=sessionMoment();
  if(sm&&sm.raids_won>=1) return true;
  const feed=(S.status&&S.status.player_feed)||[];
  return feed.some(f=>f&&String(f.kind||"")==="RAID_RESULT"&&f.status!=="failed");
}
function isEarlyActionPhase(){
  const sm=sessionMoment();
  if(sm&&sm.ui_mode) return sm.ui_mode==="action_first";
  return !hasCompletedRaid();
}
function sortDeckForSession(deck){
  const sorted=(deck||[]).slice();
  sorted.sort((a,b)=>{
    const fa=(a&&a.fun_rank==="first_blood")?0:1;
    const fb=(b&&b.fun_rank==="first_blood")?0:1;
    if(fa!==fb) return fa-fb;
    const ra={low:0,medium:1,high:2,unknown:3}[String(a&&a.risk||"unknown")]||4;
    const rb={low:0,medium:1,high:2,unknown:3}[String(b&&b.risk||"unknown")]||4;
    return ra-rb;
  });
  return sorted;
}
function bestTarget(){
  const deck=sortDeckForSession((S.status&&Array.isArray(S.status.target_deck))?S.status.target_deck:[]);
  return deck[0]||null;
}
function phaseSkipsClaimReward(phase){
  const p=String(phase||"");
  if(p==="spawn"||p==="first_scout") return true;
  if(p.indexOf("building_")===0||p.indexOf("training_")===0) return true;
  if(p.indexOf("ready_to_")===0) return true;
  return false;
}
function flowPrimaryAction(){
  const pf=(S.status&&S.status.player_flow)||{};
  const acts=pf.available_actions||[];
  // claim never outranks an enabled strategic action (audit P0 #5)
  const skip=acts.some(a=>a&&a.id!=="claim_reward"&&a.enabled!==false&&a.api)||phaseSkipsClaimReward(pf.phase);
  const pool=skip?acts.filter(a=>a&&a.id!=="claim_reward"):acts;
  return pool.find(a=>a&&(a.primary||a.recommended))
    ||pool.find(a=>a&&a.enabled!==false)
    ||acts.find(a=>a&&a.enabled!==false)
    ||acts[0]||null;
}
window.flowPrimaryAction=flowPrimaryAction;
function deckFlowAction(tgt){
  if(!tgt||typeof tgt!=="object") return null;
  const action=tgt.action;
  if(!action||typeof action.api!=="string"||!action.api) return null;
  const kind=String(tgt.action_kind||"").toLowerCase();
  const tx=tgt.tile&&tgt.tile.x!=null?Number(tgt.tile.x):"?";
  const ty=tgt.tile&&tgt.tile.y!=null?Number(tgt.tile.y):"?";
  const label=(kind==="raid"?t("army.raid"):t("army.scout"))+" ("+tx+","+ty+")";
  return {api:action.api,payload:action.payload||{},query:action.query||{},label:label};
}
function deckActionButtonHtml(tgt,opts){
  const act=deckFlowAction(tgt);
  if(!act) return "";
  const rawAction=(tgt&&tgt.action)||{};
  const disabled=rawAction.enabled===false;
  const kind=String((tgt&&tgt.action_kind)||"").toLowerCase();
  const ic=kind==="raid"?"⚔️":"🔭";
  const cls=(opts&&opts.cls)||"btn gold sm";
  const style=(opts&&opts.style)||"width:100%;margin-top:8px";
  const testid=(opts&&opts.testid)||"deck-action-btn";
  const reason=disabled&&rawAction.reason?` title="${escHtml(resolveActionReason(rawAction))}"`:"";
  // CONTRACT std.2 (2026-07-18, playtest F4): this fired doFlowAction bare, so a
  // Scout/Raid click produced no spinner, no disable, no toast — the modal stayed
  // byte-identical and the player re-dispatched. Acknowledge like build/train/
  // expedition/research already do.
  const onclick=disabled?"":` onclick='wrapPendingAck(this,()=>doFlowAction(${JSON.stringify(act).replace(/'/g,"&#39;")}))'`;
  // CONTRACT D (playtest F9): player_flow already ships labels carrying their own
  // icon ("🔭 Scout (3,0)"), so prefixing unconditionally rendered "🔭 🔭 Scout".
  const label=String(act.label||t("shell.do"));
  const prefix=label.startsWith(ic)?"":(ic+" ");
  return `<button type="button" class="${cls}" style="${style}" data-testid="${testid}"${reason}${disabled?" disabled":""}${onclick}>${prefix}${escHtml(label)}</button>`;
}
function feedItemIcon(it){
  if(!it||typeof it!=="object") return "📋";
  const kind=String(it.kind||"").toUpperCase();
  if(kind==="RAID_RESULT"||kind==="BATTLE"||kind==="COMBAT") return "⚔️";
  if(kind.includes("SCOUT")) return "🔭";
  if(kind.includes("BUILD")) return "🛠️";
  if(kind.includes("TRAIN")) return "🎖️";
  if(it.status==="failed") return "⛔";
  return "✅";
}
function feedItemTitle(it){
  if(typeof reportItemTitle==="function") return reportItemTitle(it);
  return String((it&&it.summary)||(it&&it.kind)||"?");
}
function applySessionTempo(){
  const sm=sessionMoment();
  const uiMode=(sm&&sm.ui_mode)||(isEarlyActionPhase()?"action_first":"full");
  const tabs=$("#tabs");
  if(tabs) tabs.classList.toggle("tempo-action-first", uiMode==="action_first" && S.useLegacyStrips);
  document.body.classList.toggle("early-session", uiMode==="action_first");
  document.body.classList.toggle("ui-action-first", uiMode==="action_first");
  document.body.classList.toggle("ui-build-allowed", uiMode==="build_allowed");
  document.body.classList.toggle("ui-full", uiMode==="full");
  if(uiMode==="action_first"){
    S._actionFirstRefreshes=(S._actionFirstRefreshes||0)+1;
  } else {
    S._actionFirstRefreshes=0;
  }
  renderFlowRail(sm);
  const plan=$("#first10MinPlan");
  const reward=$("#playerFirstRewardPanel");
  const ignoreBuild=(S._actionFirstRefreshes||0)>=2;
  if(plan) plan.classList.toggle("collapsed-secondary", uiMode==="action_first"&&!ignoreBuild);
  if(reward) reward.classList.toggle("collapsed-secondary", uiMode==="action_first");
}
function renderFlowRail(sm){
  const rail=$("#flowRail"); if(!rail) return;
  if(!sm||!sm.flow_rail){ rail.style.display="none"; return; }
  const fr=sm.flow_rail;
  const steps=fr.steps||[t("flow.scout"),t("flow.strike"),t("flow.loot"),t("flow.grow")];
  const active=Number(fr.active_index)||0;
  let h="";
  steps.forEach((label,i)=>{
    if(i>0) h+=`<span class="flow-arrow">→</span>`;
    const cls="flow-step"+(i<active?" done":"")+(i===active?" active":"");
    h+=`<span class="${cls}">${label}</span>`;
  });
  rail.innerHTML=h; rail.style.display="flex";
}
function dismissVictory(){
  const ov=$("#victoryMoment");
  if(ov) ov.style.display="none";
  document.body.classList.remove("victory-active");
  const edge=$("#travianEdgePanel");
  if(edge) edge.style.display="";
  ["taskmasterDock"].forEach(id=>{
    const e=$("#"+id);
    if(e){
      e.style.display=e.dataset.prevDisplay||"";
      delete e.dataset.prevDisplay;
    }
  });
  let reportsNew=false;
  try{ reportsNew=sessionStorage.getItem("aurion.reports_new")==="1"; }catch(_e){}
  if(reportsNew&&S.tab!=="reports"){
    setTimeout(()=>{
      if(typeof showPostCombatReportsNudgeUI==="function") showPostCombatReportsNudgeUI();
    }, 180);
  }
}
function viewVictoryReport(){
  dismissVictory();
  if(typeof markReportsNew==="function") markReportsNew();
  if(typeof switchTab==="function") switchTab("reports");
}
window.viewVictoryReport=viewVictoryReport;
function riskColor(risk){
  return risk==="low"?"var(--good)":(risk==="medium"?"var(--amber)":(risk==="high"?"var(--bad)":"var(--ink3)"));
}
function formatLootChips(obj){
  if(!obj||typeof obj!=="object") return "";
  const icons={wood:"🪵",clay:"🧱",iron:"⛏️",food:"🌾",crop:"🌾"};
  return Object.entries(obj).filter(([,v])=>Number(v)>0)
    .map(([k,v])=>`<span class="loot-chip">${icons[k]||""} ${Number(v).toLocaleString()} ${k}</span>`).join("");
}

function renderFlowBoard(){
  const fb=$("#flowboard"); const sp=$("#situationPanel"); if(!fb) return;
  if(!S.useLegacyStrips){ fb.innerHTML=""; fb.style.display="none"; if(sp) sp.style.display="none"; return; }
  const pf=(S.status&&S.status.player_flow)||null;
  if(!pf||!pf.current_goal){ fb.innerHTML=""; fb.style.display="none"; if(sp) sp.style.display="none"; return; }
  const g=pf.current_goal||{}; const acts=pf.available_actions||[]; const res=(pf.latest_results||[])[0]||null; const warns=pf.warnings||[];
  const sm=pf.session_moment||null;
  const primary=flowPrimaryAction();
  const bt=bestTarget();
  const flavor=(bt&&bt.target_flavor)||{};
  const stakes=(bt&&bt.stakes)||{};
  const riskTxt=stakes.risk_text||(bt&&bt.risk)||"";
  const rewardTxt=stakes.reward_text||"";
  const flavorTitle=typeof scoutFlavorTitle==="function"?scoutFlavorTitle(flavor):(flavor.title||"");
  const flavorHook=typeof scoutFlavorHook==="function"?scoutFlavorHook(flavor):(flavor.hook||"");
  const targetHead=escHtml((sm&&resolveLabel(sm))||(sm&&sm.headline)||flavorTitle||(bt&&(bt.headline||bt.label))||resolveLabel(g)||t("shell.nextStep"));
  const targetHook=escHtml((sm&&sm.subhead)||flavorHook||g.reason||"");
  const phaseBadge=escHtml((sm&&sm.phase)||pf.phase||"");
  let h=`<div class="situation-inner">
    <div class="situation-badge">⚡ ${phaseBadge.replace(/_/g," ")}</div>
    <div class="situation-headline">${targetHead}</div>
    ${targetHook?`<div class="situation-sub">${targetHook}</div>`:""}
    <div class="situation-meta">
      ${riskTxt?`<span class="meta-pill">${t("shell.risk")} <b style="color:${riskColor(bt&&bt.risk)}">${escHtml(riskTxt)}</b></span>`:""}
      ${rewardTxt?`<span class="meta-pill">🎁 ${escHtml(rewardTxt)}</span>`:""}
      ${g.label&&g.label!==(sm&&sm.headline)&&!sm?`<span class="meta-pill">🎯 ${escHtml(resolveLabel(g))}</span>`:""}
    </div>
    <div class="situation-cta">`;
  if(primary){
    const pl=escHtml(resolveLabel(primary));
    h+=`<button class="btn gold" ${primary.enabled===false?"disabled":""}
        onclick='doFlowAction(${JSON.stringify(primary).replace(/'/g,"&#39;")})'>▶ ${pl||t("shell.do")}</button>`;
    if(primary.enabled===false&&primary.reason){ h+=`<div class="rs" style="color:var(--bad);margin-top:6px;font-size:12px">${escHtml(resolveActionReason(primary))}</div>`; }
  }
  h+=`</div>`;
  const dt=(sm&&sm.depth_tease)||null;
  if(dt&&dt.label){
    h+=`<div class="depth-tease"><b>${escHtml(resolveLabel(dt))}</b>${dt.hint?(" — "+escHtml(dt.hint)):""}</div>`;
  }
  const nfu=(pf.near_future_unlocks||[]);
  if(nfu.length&&isEarlyActionPhase()){
    h+=`<div class="depth-tease" style="margin-top:8px"><b>${t("shell.whatNext")}</b> ${nfu.map(u=>escHtml(resolveLabel(u))+(u.hint?(" — "+escHtml(u.hint)):"")).join(" · ")}</div>`;
  }
  const claimAct=acts.find(a=>a.id==="claim_reward"&&a.enabled!==false);
  if(claimAct&&claimAct!==primary&&!(typeof isTravianShell==="function"&&isTravianShell())){
    h+=`<button class="btn sm" style="margin-top:8px;width:100%"
        onclick='doFlowAction(${JSON.stringify(claimAct).replace(/'/g,"&#39;")})'>▶ ${escHtml(resolveLabel(claimAct))||t("shell.claimReward")}</button>`;
  }
  if(res){
    const co=res.combat_outcome;
    if(co&&co.headline){
      const fb=co.first_blood||{};
      const fbLine=(fb.resources||fb.hero_xp)?`<div class="rs" style="color:var(--gold);font-size:11px;margin-top:4px">🩸 ${t("reports.firstBlood")}: ${formatLootChips(fb.resources||{})}${fb.hero_xp?(" · +"+fb.hero_xp+" "+t("reports.heroXp")):""}</div>`:"";
      // First-win loot floor (2026-07-13): the topup on a player's first-ever raid win.
      const fwb=co.first_win_bounty||{};
      const fwbTop=fwb.topup||{};
      const fwbHas=Object.keys(fwbTop).length>0;
      const fwbLine=fwbHas?`<div class="rs" style="color:var(--gold);font-size:11px;margin-top:4px">🎁 ${t("reports.firstRaidBounty")}: ${formatLootChips(fwbTop)}</div>`:"";
      h+=`<div class="card" style="margin-top:10px;border-color:${co.verdict==="Victory"?"var(--good)":"var(--bad)"}">
        <div class="rt">${co.verdict==="Victory"?"🏆":"💀"} ${escHtml(co.headline)}</div>
        ${co.body?`<div class="rs">${escHtml(co.body)}</div>`:""}
        ${fbLine}
        ${fwbLine}
        ${co.next_step?`<div class="rs" style="color:var(--gold);font-size:11px">▸ ${escHtml(co.next_step)}</div>`:""}
      </div>`;
    } else {
      h+=`<div class="rs" style="margin-top:8px;font-size:12px"><b>${t("shell.lastResult")}</b> ${escHtml(res.summary||res.kind||"")}</div>`;
    }
  }
  h+=`<details class="situation-secondary"><summary>${t("shell.moreDetails")}</summary>`;
  if(nfu.length&&!isEarlyActionPhase()){
    h+=`<div class="rs" style="margin-top:6px"><b>${t("shell.whatNextPlain")}</b> ${nfu.map(u=>escHtml(resolveLabel(u))+(u.hint?(" — "+escHtml(u.hint)):"")).join(" · ")}</div>`;
  } else if(nfu.length){
    h+=`<div class="rs" style="margin-top:6px;color:var(--ink3);font-size:11px">${t("shell.unlockHint")}</div>`;
  }
  const qr=pf.quest_rail;
  if(qr&&qr.label&&!qr.all_complete){
    const pr=qr.progress||{}; const rew=Object.entries(qr.reward||{}).filter(([,v])=>v>0).map(([k,v])=>"+"+v+" "+k).join(", ");
    h+=`<div class="rs" style="margin-top:6px">${t("shell.quest")} ${escHtml(resolveLabel(qr))} (${pr.current||0}/${pr.target||1})${rew?` · ${t("shell.reward")} ${escHtml(rew)}`:""}${qr.next_preview?` <span style="color:var(--ink3)">${t("shell.then")} ${escHtml(resolveQuestPreview(qr))}</span>`:""}</div>`;
  }
  if(warns.length){ h+=`<div class="rs" style="color:var(--amber);margin-top:5px">⚠ ${escHtml(warns.map(w=>w.summary).filter(Boolean).join(" · "))}</div>`; }
  const wp=pf.world_progress||{}; const frozen=(S._stall||0)>=3;
  if(wp.last_tick_error){ h+=`<div class="rs" style="color:var(--bad);margin-top:5px">${t("shell.tickerError",{msg:String(wp.last_tick_error).slice(0,80)})}</div>`; }
  else if(frozen){ h+=`<div class="rs" style="color:var(--bad);margin-top:5px">${t("shell.worldFrozen",{tick:wp.tick})}</div>`; }
  else { h+=`<div class="rs" style="margin-top:5px">${t("shell.worldRunning",{tick:wp.tick})}</div>`; }
  h+=`</details></div>`;
  fb.innerHTML=h; fb.style.display="block"; if(sp) sp.style.display="block";
}

async function apiGet(path){
  const u = API + path + (path.includes("?")?"&":"?") + "player_id=" + encodeURIComponent(pid());
  const r = await fetch(u, {headers:hdr(), cache:"no-store"});
  const txt=await r.text();
  if(!r.ok){
    const hint=txt&&txt.trim()?txt.trim().slice(0,80):"";
    throw new Error("GET "+path+" "+r.status+(hint?(": "+hint):""));
  }
  try{ return JSON.parse(txt); }catch(_e){ throw new Error("GET "+path+" invalid JSON"); }
}
async function apiPost(path, body){
  // Writes read player_id + client_request_id from the BODY (action params stay in the query).
  const b = Object.assign({}, body||{});
  if(b.player_id==null) b.player_id = pid();
  if(b.client_request_id==null) b.client_request_id = "ui_"+Date.now().toString(36)+Math.random().toString(36).slice(2,7);
  const r = await fetch(API+path, {method:"POST", headers:{"content-type":"application/json", ...hdr()}, body:JSON.stringify(b)});
  const txt = await r.text(); let j=null; try{ j=JSON.parse(txt); }catch(_e){}
  if(!r.ok){
    if(j&&(j.error==="bad_origin"||j.reason_code==="bad_origin")){ throw new Error(t("common.badOrigin")); }
    // Known reject codes become player copy (i18n reject.*) — a raw code or the
    // generic "Action rejected: <code>" must not reach a toast (v709 preflight).
    const rcode=String((j&&(j.reason_code||j.error))||"").split(":")[0].trim();
    if(rcode && t("reject."+rcode)!==("reject."+rcode)){ throw new Error(t("reject."+rcode)); }
    // Prefer mapping English detail through rejectReasonLabel before leaking it.
    const detail=String((j&&(j.reason_text||j.detail||j.error))||("HTTP "+r.status));
    if(typeof rejectReasonLabel==="function"){
      const labeled=rejectReasonLabel({reason:detail});
      if(labeled && labeled!==t("reject.fallback")) throw new Error(labeled);
    }
    throw new Error(detail);
  }
  return j||{};
}
function lastRejId(){
  const lr=S.status&&S.status.last_rejected;
  return (lr&&lr.id)?lr.id:null;
}
// POST then refresh; toast success only when server did not record a NEW rejection.
async function apiPostConfirm(path, body){
  const rejBefore=lastRejId();
  const j=await apiPost(path, body||{});
  await refresh(true);
  const rejected=lastRejId()!=null && lastRejId()!==rejBefore;
  return {ok:!rejected, j};
}

// A6 / P17 (owner): shown when a stored session fails validation (e.g. the
// server restarted and invalidated its token). Instead of silently minting a
// new identity onto a fresh/shared guest — which drops the player's village —
// we surface it and only proceed to (re-)found once the player clicks. Returns
// a promise that resolves on that click. Reuses the entry-overlay chrome.
function promptSessionExpired(){
  return new Promise((resolve)=>{
    let ov=document.getElementById("entryOverlay");
    if(!ov){ ov=el("div","entry-overlay"); ov.id="entryOverlay"; ov.dataset.testid="entry-overlay"; document.body.appendChild(ov); }
    ov.style.display="flex";
    ov.innerHTML=`<div class="entry-panel panel" data-testid="session-expired" role="dialog" aria-live="polite">
      <h2 class="entry-title">${escHtml(t("session.expiredTitle"))}</h2>
      <div class="entry-lead">${escHtml(t("session.expiredLead"))}</div>
      <div class="entry-actions">
        <button type="button" class="btn gold" data-testid="session-expired-restart">${escHtml(t("session.expiredRestart"))}</button>
      </div>
    </div>`;
    const btn=ov.querySelector('[data-testid="session-expired-restart"]');
    if(btn){ btn.onclick=()=>{ ov.style.display="none"; ov.innerHTML=""; resolve(); }; }
    else { resolve(); }
  });
}
async function boot(){
  try{
    // Round 12 R12-D2 + R15 BLOK C (2026-07-16): `?fresh=1` URL param
    // clears the local session so the boot mints a NEW guest world.
    // R15 update per owner playtest 16.7. ("hráč vhozen rovnou jako
    // guest_N — žádné jméno, žádná frakce"): also clear
    // `aurion.entry_done` so the entry flow (identity + faction +
    // doctrine + founding) shows on a fresh reset. Previously R12-D2
    // preserved entry_done under the assumption a returning tester
    // wanted a shortcut into a village — but owner reports that led
    // to guests never seeing the entry flow. `?fresh=1` = "wipe
    // everything, show me the first-time experience"; if a tester
    // wants a fast village they use the returning-session path
    // (localStorage sess restored on boot).
    try {
      const params = new URLSearchParams(location.search);
      if (params.get("fresh") === "1" || params.get("reset") === "1") {
        try { localStorage.removeItem(SKEY); } catch(_e){}
        try { localStorage.removeItem("aurion_onboard_step"); } catch(_e){}
        try { localStorage.removeItem("aurion.entry_done"); } catch(_e){}
        // A6 (owner: "reload mění hráče… v localStorage jsou dva klíče"). The
        // game keeps THREE identity stores — SKEY (this game session), the
        // shared guest stub (aurion.session.guest, for the studio↔game
        // handoff), and its cookie. A fresh reset only cleared SKEY, so the
        // stub + cookie kept a stale guest that could later reseed a diverging
        // identity. Clear all three together so a reset truly starts clean.
        try { localStorage.removeItem("aurion.session.guest"); } catch(_e){}
        try { localStorage.removeItem("aurion.village.last_seen_tick.v1"); } catch(_e){}
        try { document.cookie = "aurion_guest=; Path=/; Max-Age=0; SameSite=Lax"; } catch(_e){}
      }
    } catch(_e){}
    let s=null; try{ s=JSON.parse(localStorage.getItem(SKEY)||"null"); }catch(_e){}
    let _sessionExpired=false;
    if(s && s.player_id){
      S.sess=s;
      // A6 / P17, actual code shape (verified 2026-07-21): /api/game/me does NOT
      // fail for an unknown/stale player in dev — it returns 200 with
      // has_village:false. So a stored session whose village is gone (server
      // restart wiped the world; SKEY still claims a village_id) surfaces here as
      // has_village:false, and WITHOUT this guard `refresh()` → repairMissingVillage
      // would silently mint a fresh guest and drop the player onto a new village.
      // Treat both "me threw" and "me ok but village gone" as an expired session.
      try{
        const _me=await apiGet("/api/game/me");
        if(_me && _me.has_village===false && s.village_id){ S.sess=null; _sessionExpired=true; }
      }catch(_e){ S.sess=null; _sessionExpired=true; }
    }
    if(!S.sess){
      // A6 / P17 (owner conservative decision): a STORED session that fails
      // validation — most often a server restart invalidating its token — must
      // NOT silently mint a new identity. Silently re-minting drops the player's
      // village onto a fresh/shared guest ("reload mění hráče"). Surface it:
      // "Sezení vypršelo — začít znovu?" and mint only after the player clicks.
      // A first visit (no stored session, s=null) skips this and keeps the entry
      // flow below exactly as before. The server-side minting is untouched.
      if(_sessionExpired && typeof promptSessionExpired==="function"){
        const _bm=$("#bootMsg"); if(_bm) _bm.textContent="";
        await promptSessionExpired();
      }
      // F20 entry flow: identity → faction → doctrine → founding, once, skippable.
      let entryOpts=null;
      if(typeof entryFlowShouldRun==="function"&&entryFlowShouldRun()&&typeof runEntryFlow==="function"){
        entryOpts=await runEntryFlow();
      }
      $("#bootMsg").textContent=t("boot.founding");
      await startFreshSession(entryOpts||undefined);
      if(entryOpts&&entryOpts.doctrine_tactic){
        try{ await apiPost("/api/game/player/set_default_defense_tactic",{tactic:entryOpts.doctrine_tactic}); }catch(_e){}
      }
    }
    S.mapCenter={x:S.sess.x||0,y:S.sess.y||0};
    if(typeof AurionGuestSession!=="undefined"&&S.sess&&S.sess.player_id) AurionGuestSession.write(S.sess.player_id);
    // R15 BLOK E: no raw player_id in the "me" pill (see api.js:startFreshSession).
    (function(){
      const meEl=$("#meV");
      if(!meEl) return;
      const dispName=String((S.sess&&S.sess.display_name)||(S.sess&&S.sess.desired_name)||"").trim();
      meEl.textContent=dispName||(typeof t==="function"?t("common.anonymous"):"Commander");
      try{ meEl.dataset.playerId=String((S.sess&&S.sess.player_id)||""); }catch(_e){}
    })();
    betaPlayerFirstGoalStarted();
    if(typeof enableGamePlayMode==="function") enableGamePlayMode();
    if(typeof initChromeFabs==="function") initChromeFabs();
    // CONTRACT art.3 (2026-07-17): restore the last scene tab so a refresh
    // mid-map returns to the map (where the persisted tile selection
    // re-projects). Only real scene tabs — modal pseudo-tabs never persist.
    try{
      const _lt=localStorage.getItem("aurion.tab.v1");
      if(_lt&&["village","map","army","reports","research","expedition"].indexOf(_lt)>=0) S.tab=_lt;
    }catch(_e){}
    if(typeof applySceneChrome==="function") applySceneChrome(S.tab||"village");
    document.querySelectorAll("#tabs .tab[data-tab]").forEach(t=>t.classList.toggle("on", t.dataset.tab===S.tab));
    await refresh();
    // CONTRACT-15 (iter-4 finding RB1): the refresh render path skips the
    // reports scene in the Travian shell (poll-render would eat scroll), so
    // a boot restored into tab=reports never replaced the founding spinner
    // in #view — "Zakládám vesnici…" forever. Render it once explicitly.
    if(S.tab==="reports"&&typeof renderReports==="function"&&typeof isTravianShell==="function"&&isTravianShell()){
      try{ renderReports(); }catch(_e){}
    }
    // R13-B: replace fixed 6000ms poll with a tick-aligned scheduler
    // (poll_scheduler_v1). Fires ~200ms after each estimated tick, backs
    // off on stall (no double-poll), and sleeps at 10s on background tabs.
    // Fallback path: if the scheduler module didn't load, keep the old
    // interval so a broken script tag never leaves the HUD frozen.
    if (typeof installTickAlignedPollScheduler === "function") {
      installTickAlignedPollScheduler();
    } else {
      setInterval(()=>refresh(true), 6000);
    }
  }catch(e){
    // C7 (playtester finding 2026-07-29 BLOCKS-LOOP): startFreshSession
    // now throws stable i18n slugs on timeout / upstream stall. Translate
    // them into player copy before feeding {msg} to bootFailed, so a hang
    // reads as "Founding took too long — click Retry" instead of the raw
    // "beta_start_timeout" token.
    const raw = (e && e.message) || "";
    let msg = raw;
    if (raw === "beta_start_timeout") {
      msg = t("beta.start.timeout");
    } else if (raw.indexOf("beta_start_upstream") === 0) {
      const detail = raw.slice("beta_start_upstream: ".length) || "server";
      msg = t("beta.start.upstream", {detail: detail});
    }
    $("#view").innerHTML='<div class="empty" data-testid="boot-failed">'+escHtml(t("common.bootFailed",{msg:msg}))+'<br><br><button class="btn gold" data-testid="boot-retry" onclick="location.reload()">'+t("common.retry")+'</button></div>';
  }
}

// Map a rejected-command reason to a short, actionable message.
function rejectMsg(lr){
  const cmdType=(lr&&lr.command_type)||"";
  const cmdKey="reject.cmd."+cmdType;
  const lbl=(cmdType && t(cmdKey)!==cmdKey)?t(cmdKey):t("common.action");
  const reason=(lr&&lr.reason)||"";
  const reasonKey="reject."+reason;
  const why=(reason && t(reasonKey)!==reasonKey)?t(reasonKey):t("reject.fallback");
  return "⚠️ "+lbl+" — "+why;
}
// Surface a NEW rejection as a toast (never silent). Baselines pre-existing rejections on first poll.
function notifyRejection(){
  const lr=S.status&&S.status.last_rejected; const id=(lr&&lr.id)?lr.id:null;
  if(S.lastRejSeen===undefined){ S.lastRejSeen=id; return; }   // first poll: baseline only
  if(S._rejHandled===id){ S._rejHandled=null; S.lastRejSeen=id; return; }
  if(id && id!==S.lastRejSeen){ S.lastRejSeen=id; toast(rejectMsg(lr), true); }
}
// A battle resolves in the tick; the win is CREDITED (npc_tier1_wins -> quest reward, camp refill)
// when a battle report surfaces through reports/recent. The feed shows the result, so when a NEW
// combat result appears we ping reports/recent once to trigger the server's idempotent crediting.

function playGameSfx(_kind){ /* disabled — no audio */ }
function checkVictoryMoment(){
  const ov=$("#victoryMoment"); if(!ov||!S.status) return;
  const sm=(S.status.player_flow||{}).session_moment||{};
  const phase=sm.phase||"";
  const feed=(S.status.player_feed)||[];
  // Only real raid victories — never dungeon enqueue, expedition, or other feed noise.
  const victories=feed.filter(f=>{
    if(!f||!f.combat_outcome) return false;
    const kind=String(f.kind||"").toUpperCase();
    if(kind.includes("DUNGEON")||kind.includes("EXPEDITION")) return false;
    if(kind!=="RAID_RESULT"&&kind!=="ATTACK_RESULT"&&kind!=="RETALIATION_RESULT") return false;
    return String(f.combat_outcome.verdict||"")==="Victory";
  });
  S._lastSessionPhase=phase;
  if(!victories.length) return;
  const latest=victories[0]||{};
  const co0=latest.combat_outcome||{};
  if(String(co0.verdict||"")!=="Victory") return;
  const key=String(latest.tick||0)+":"+String(latest.id||latest.summary||"").slice(0,80);
  S._shownVictories=S._shownVictories||{};
  if(S._shownVictories[key]) return;
  // CONTRACT-14 (iter-4 V1/C-B family): the in-memory dedupe reset on every
  // page load, so the victory card (and its input-stealing scene bleed)
  // re-opened on EVERY boot for as long as the victory stayed in the feed
  // (600+ ticks observed). One victory = one card, ever.
  try{ if(localStorage.getItem("aurion.victory_shown.v1")===key) return; }catch(_e){}
  try{ localStorage.setItem("aurion.victory_shown.v1",key); }catch(_e){}
  S._shownVictories[key]=true;
  const co=latest.combat_outcome||{};
  const intel=latest.intel||{};
  const loot=formatLootChips(intel.possible_loot||{});
  const hero=(S.status.hero)||{};
  const fb=co.first_blood||{};
  const fbLoot=formatLootChips(fb.resources||{});
  const heroXp=hero.xp!=null?`<div>${t("shell.commanderXp")} <b>${hero.xp}</b></div>`:"";
  const fbBonus=(fbLoot||fb.hero_xp)?`<div class="victory-loot">${fbLoot}${fb.hero_xp?`<span class="loot-chip">+${fb.hero_xp} ${t("reports.heroXp")}</span>`:""}</div>`:"";
  const nextT=bestTarget();
  const dt=sm.depth_tease||{};
  const depthHint=dt.hint?`<div class="victory-next">🔮 ${escHtml(resolveLabel(dt))}: ${escHtml(dt.hint)}</div>`:"";
  const nextHint=escHtml(co.next_step||(nextT?(nextT.headline||nextT.label):""));
  const smHead=resolveLabel(sm)||sm.headline||t("shell.victory");
  const smSub=sm.subhead_key?t(sm.subhead_key, sm.subhead_params||{}):(sm.subhead||"");
  ov.classList.add("victory-scene-bleed");
  document.body.classList.add("victory-active");
  const edge=$("#travianEdgePanel"); if(edge) edge.style.display="none";
  ["taskmasterDock"].forEach(id=>{
    const e=$("#"+id);
    if(e){
      e.dataset.prevDisplay=e.style.display||"";
      e.style.display="none";
    }
  });
  const pf=(S.status&&S.status.player_flow)||{};
  const claimAct=(pf.available_actions||[]).find(a=>a&&a.id==="claim_reward"&&a.enabled!==false);
  let claimBtn="";
  if(claimAct){
    const cp=JSON.stringify(claimAct).replace(/'/g,"&#39;");
    claimBtn=`<button class="btn gold" style="width:100%" data-testid="victory-claim-reward" onclick='doFlowAction(${cp});dismissVictory()'>${escHtml(resolveLabel(claimAct)||t("quests.claimReward"))}</button>`;
  }
  ov.innerHTML=`<div class="victory-card" onclick="event.stopPropagation()">
    <div class="v-head">🏆 ${escHtml((co.headline?humanizeEntityText(co.headline.replace(/^Victory: ?|^Defeat: ?/i,"")):smHead).replace(/^Victory: ?/i,""))}</div>
    <div class="v-sub">${escHtml(humanizeEntityText(co.body||latest.summary||smSub||t("shell.raidSuccess")))}</div>
    ${loot?`<div class="victory-loot">${loot}</div>`:""}
    ${fbBonus}
    <div class="victory-stats">${heroXp}</div>
    ${depthHint||(nextHint?`<div class="victory-next">${t("shell.nextTarget",{hint:nextHint})}</div>`:"")}
    ${claimBtn||`<button class="btn gold" style="width:100%" data-testid="victory-view-report" onclick="viewVictoryReport()">📜 ${escHtml(t("reports.viewBattleReport"))}</button>`}
    ${claimBtn?`<button class="btn sm ghost-secondary" style="width:100%;margin-top:8px" data-testid="victory-view-report" onclick="viewVictoryReport()">📜 ${escHtml(t("reports.viewBattleReport"))}</button>`:""}
    <button class="btn sm ghost-secondary" style="width:100%;margin-top:8px" onclick="dismissVictory()">${t("shell.continueHunt")}</button>
  </div>`;
  ov.style.display="flex";
  playGameSfx("victory");
}

// P1-1d: raid/attack DEFEAT — a short felt "sting" (red edge vignette + honest
// toast), deliberately NOT the victory ceremony: defeats are frequent mid-game
// and a full-screen card would punish, not inform. The report row + pulsing
// Reports badge stay the durable record. Same feed-scan + dedupe shape as
// checkVictoryMoment (one defeat = one sting, ever).
function checkDefeatMoment(){
  if(!S.status) return;
  const feed=(S.status.player_feed)||[];
  const defeats=feed.filter(f=>{
    if(!f||!f.combat_outcome) return false;
    const kind=String(f.kind||"").toUpperCase();
    if(kind!=="RAID_RESULT"&&kind!=="ATTACK_RESULT"&&kind!=="RETALIATION_RESULT") return false;
    return String(f.combat_outcome.verdict||"")==="Defeat";
  });
  if(!defeats.length) return;
  const latest=defeats[0];
  const key=String(latest.tick||0)+":"+String(latest.id||latest.summary||"").slice(0,80);
  S._shownDefeats=S._shownDefeats||{};
  if(S._shownDefeats[key]) return;
  try{ if(localStorage.getItem("aurion.defeat_shown.v1")===key) return; }catch(_e){}
  try{ localStorage.setItem("aurion.defeat_shown.v1",key); }catch(_e){}
  S._shownDefeats[key]=true;
  if(typeof animateDefeatSting==="function") animateDefeatSting();
  const co=latest.combat_outcome||{};
  toast("💀 "+humanizeEntityText(String(co.headline||latest.summary||t("shell.defeatToast"))), true);
}

// P1-1d: dungeon fully CLEARED — the payoff moment of the solo loop. Reuses the
// victory overlay chrome; triggered from pollRaidResult's CLEARED branch
// (world.js), the one place the client knows a run just fully cleared.
function showDungeonClearedMoment(x,y){
  const ov=$("#victoryMoment");
  if(!ov||document.body.classList.contains("victory-active")) return false;
  ov.classList.add("victory-scene-bleed");
  document.body.classList.add("victory-active");
  const edge=$("#travianEdgePanel"); if(edge) edge.style.display="none";
  ["taskmasterDock"].forEach(id=>{
    const e=$("#"+id);
    if(e){ e.dataset.prevDisplay=e.style.display||""; e.style.display="none"; }
  });
  ov.innerHTML=`<div class="victory-card" onclick="event.stopPropagation()">
    <div class="v-head">🗝️ ${escHtml(t("shell.dungeonClearedHead"))}</div>
    <div class="v-sub">${escHtml(t("dungeon.clearedLoot"))}</div>
    <button class="btn gold" style="width:100%" data-testid="dungeon-clear-view-gear" onclick="dismissVictory();switchTab('army')">🛡️ ${escHtml(t("shell.viewGear"))}</button>
    <button class="btn sm ghost-secondary" style="width:100%;margin-top:8px" onclick="dismissVictory()">${t("shell.continueHunt")}</button>
  </div>`;
  ov.style.display="flex";
  return true;
}
window.checkDefeatMoment=checkDefeatMoment;
window.showDungeonClearedMoment=showDungeonClearedMoment;

