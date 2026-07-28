"use strict";
// Round 6 KROK 1 (2026-07-14): recent-claims client-side set. Server tick-
// runner IS idempotent (verified), so no economic double-mint. But server
// state (claimed_quests list) only updates AFTER the tick applies CLAIM_REWARD
// (~6s cadence), during which all claim CTAs on the UI (inspector, quests
// modal, taskmaster dock, next-action chip) stay rendered from stale
// `available_actions`. Owner reads that as "multi-claim". Fix: on successful
// claim response, IMMEDIATELY add the quest id to __aurionRecentClaims and
// have every render site treat it as claimed. Auto-expires after 30s so the
// set never grows unbounded even if server never confirms.
window.__aurionRecentClaims = window.__aurionRecentClaims || new Map();  // quest_id -> ts
function markQuestClaimedLocally(id){
  if(!id) return;
  window.__aurionRecentClaims.set(String(id), Date.now());
  // Best-effort re-render of every claim surface
  try { if(typeof renderTaskmasterDock==="function") renderTaskmasterDock(); } catch(_e){}
  try { if(typeof renderNextActionChip==="function") renderNextActionChip(); } catch(_e){}
  try { if(typeof rebuildInspector==="function") rebuildInspector(); } catch(_e){}
  try { if(typeof renderQuests==="function") renderQuests(); } catch(_e){}
}
function isQuestClaimedLocally(id){
  if(!id||!window.__aurionRecentClaims) return false;
  const ts = window.__aurionRecentClaims.get(String(id));
  if(!ts) return false;
  // Auto-expire after 30s so a rejected/lost claim doesn't hide forever
  if(Date.now() - ts > 30000){
    window.__aurionRecentClaims.delete(String(id));
    return false;
  }
  return true;
}
window.markQuestClaimedLocally = markQuestClaimedLocally;
window.isQuestClaimedLocally = isQuestClaimedLocally;
function questDefaultVisible(items){
  const visible=[];
  const seen=new Set();
  const add=(q)=>{
    const id=String((q&&q.id)||"");
    if(!q||seen.has(id)) return;
    seen.add(id);
    visible.push(q);
  };
  items.filter(q=>q&&q.done&&!q.claimed).forEach(add);
  const activeIdx=items.findIndex(q=>q&&!q.done);
  if(activeIdx>=0){
    add(items[activeIdx]);
    items.slice(activeIdx+1, activeIdx+3).filter(q=>q&&!q.done).forEach(add);
  } else if(!visible.length&&items.length){
    add(items[0]);
  }
  return visible;
}

async function renderQuestsBodyHtml(){
  const ql=(S.status&&S.status.questline_id)||((S.status&&S.status.quest_rail&&S.status.quest_rail.questline_id)||"");
  const qUrl=ql?`/api/game/quests?questline=${encodeURIComponent(ql)}`:"/api/game/quests";
  try{ S.quests=await apiGet(qUrl); }
  catch(e){ return `<div class="empty">${escHtml(t("quests.unavailable",{msg:e.message}))}</div>`; }
  const qdoc=S.quests||{}; const items=(qdoc.items||[]).slice();
  const activeIdx=items.findIndex(q=>q&&!q.done);
  const showAll=S.showAllQuests;
  const visible=showAll?items:questDefaultVisible(items);
  let h=`<div class="quests-modal-body" data-testid="quests-modal">
    <p class="hint">${escHtml(t("quests.doneCount",{done:items.filter(q=>q.done).length,total:items.length}))}</p>
    <p class="lead">${escHtml(t("quests.lead"))}</p>`;
  if(!items.length) h+=`<div class="empty">${escHtml(t("quests.empty"))}</div>`;
  visible.forEach(q=>{
    const done=!!q.done;
    const active=!done && items.indexOf(q)===activeIdx;
    const pct=Math.min(100,Math.round(100*(q.progress||0)/(q.target||1)));
    const rew=Object.entries(q.reward||{}).map(([k,v])=>`<span class="chip">+${v} ${k}</span>`).join("");
    const tag = done?`<span class="tag ok">${t("quests.done")}</span>`:(active?`<span class="tag now">${t("quests.now")}</span>`:"");
    let ctaBtn="";
    if(done && !q.claimed && !isQuestClaimedLocally(q.id)){ ctaBtn=`<button class="btn gold sm" style="margin-top:9px" onclick="claimQuest('${q.id}')">${t("quests.claimReward")}</button>`; }
    else if(!done && q.cta){ const act=q.cta.action||""; const ctaLbl=(q.cta.label_key&&t(q.cta.label_key)!==q.cta.label_key)?t(q.cta.label_key):(q.cta.label||t("quests.go")); ctaBtn=`<button class="btn gold sm" style="margin-top:9px" onclick="closeGameModal();questCta('${act}')">${escHtml(ctaLbl)}</button>`; }
    const qDesc=(q.desc_key&&t(q.desc_key)!==q.desc_key)?t(q.desc_key):(q.description||"");
    h+=`<div class="quest${done?" done":(active?" active":"")}" style="margin-top:10px">
      <div class="qic">${done?"✅":(active?"⭐":"⬜")}</div>
      <div class="qbody"><div class="qt">${escHtml(resolveLabel(q)||q.title||"")} ${tag}</div>
      <div class="qd">${escHtml(qDesc)}</div>
      <div class="qpb"><i style="width:${pct}%"></i></div>
      <div style="margin-top:8px">${rew}</div>${ctaBtn}</div></div>`;
  });
  if(items.length>1){
    h+=`<button class="btn sm" style="margin-top:10px" onclick="toggleQuestsModalView()">${escHtml(showAll?t("quests.hideAll"):t("quests.showAll",{n:items.length}))}</button>`;
  }
  h+=`</div>`;
  refreshQuestBadge();
  return h;
}

function toggleQuestsModalView(){
  S.showAllQuests=!S.showAllQuests;
  openQuestsModal();
}

async function openQuestsModal(){
  if(typeof openGameModal!=="function") return;
  const body=await renderQuestsBodyHtml();
  openGameModal({title:t("quests.firstDay"), bodyHtml:body, testId:"quests-modal"});
}
window.openQuestsModal=openQuestsModal;

async function renderQuests(){
  $("#view").innerHTML='<div class="panel"><div class="boot" style="height:160px"><div class="spin"></div></div></div>';
  const body=await renderQuestsBodyHtml();
  const root=el("div"); root.innerHTML=`<div class="panel">${body}</div>`;
  $("#view").innerHTML=""; $("#view").appendChild(root.firstChild||root);
}
function questCta(action){
  if(action==="system:start_village"){
    restartSessionFromUi();
    return;
  }
  const primary=(typeof flowPrimaryAction==="function")?flowPrimaryAction():null;
  if(primary&&primary.enabled!==false&&primary.api&&typeof doFlowAction==="function"){
    doFlowAction(primary);
    return;
  }
  if(action==="tab:season_meta"||action==="tab:market"){
    if(typeof openMarketModal==="function"){ openMarketModal(); return; }
  }
  if(action==="tab:inventory"||action==="craft:shards"){
    switchTab("army");
    if(typeof openGearFlowAction==="function") openGearFlowAction(action==="craft:shards"?"craft":"salvage");
    return;
  }
  if(action&&action.indexOf("dungeon:")===0){
    if(typeof dungeonSuggestionAction==="function"){ dungeonSuggestionAction(); return; }
    if(typeof openDungeonHubModal==="function"){ openDungeonHubModal(); return; }
  }
  if(action==="map:claim:best"||(action&&action.indexOf("map:claim")===0)){
    switchTab("map");
    const claim=(S.status&&S.status.claim_suggestion)||null;
    if(claim&&claim.x!=null&&typeof doClaimTile==="function"){
      setTimeout(()=>doClaimTile(Number(claim.x),Number(claim.y)),400);
    }
    return;
  }
  if(action==="map:attack:npc:safe"||(action&&action.indexOf("map:attack")===0)){
    const flowAct=(typeof flowPrimaryAction==="function")?flowPrimaryAction():null;
    if(flowAct&&flowAct.api&&typeof doFlowAction==="function"){ doFlowAction(flowAct); return; }
    switchTab("map");
    setTimeout(()=>{ if(typeof centerMapOnGuide==="function") centerMapOnGuide(); },400);
    return;
  }
  if(action&&action.indexOf("tab:")===0){
    const tab=action.slice(4);
    if(tab==="quests"){ if(typeof openQuestsModal==="function") openQuestsModal(); else switchTab(tab); return; }
    switchTab(tab);
    return;
  }
  if(action&&action.indexOf("map:")===0){
    switchTab("map");
    return;
  }
  switchTab("village");
}
async function claimQuest(id){
  // Round 5 investigation (2026-07-14): server tick-runner IS exactly-once for
  // CLAIM_REWARD, but the UI lock was releasing before the deferred refresh
  // hid the "Claim reward" button — during the 2.4s gap rapid clicks queued
  // extra API calls and fired extra "Reward claimed" toasts. The economic
  // reward stayed single-mint (server dedups), but the animation storm reads
  // as "claimed multiple times" to a player. Fix: hold S.busy across the
  // setTimeout so the lock releases only AFTER refresh removes the button.
  // Guarded by test_quest_claim_button_lock_v1.
  if(busyGate()) return; S.busy=true;
  // P1-1d: capture the reward BEFORE the claim wipes it from quest_rail, so the
  // celebration can float the actual reward chips.
  let _claimReward=null;
  try{
    const qr=(S.status&&S.status.quest_rail)||{};
    const q=(Array.isArray(qr.claimable)?qr.claimable:[]).find(x=>x&&String(x.id||x.quest_id||"")===String(id));
    _claimReward=q&&(q.reward||q.rewards)||null;
  }catch(_e){}
  try{
    await apiPostConfirm("/api/game/quests/claim", {quest_id: id});
  }catch(e){
    toast(t("quests.rewardErr",{msg:e.message}), true);
    S.busy=false;
    return;
  }
  // P1-1d: one-shot reward celebration (chips float up from screen center).
  if(typeof animateRewardClaim==="function") animateRewardClaim(_claimReward);
  // Round 6 KROK 1: mark locally + re-render immediately so all claim CTAs
  // vanish before the 2.4s server-refresh window.
  markQuestClaimedLocally(id);
  setTimeout(async()=>{
    try{
      await refresh(true);
      if(typeof openQuestsModal==="function"&&$("#gameModalRoot")&&$("#gameModalRoot").classList.contains("open")) await openQuestsModal();
      else if(S.tab==="quests") await renderQuests();
    }catch(_e){}
    finally{ S.busy=false; }
  }, 2400);
}
function refreshQuestBadge(){
  const b=$("#qBadge"); if(!b) return;
  const qr=(S.status&&S.status.quest_rail)||{};
  const claimable=Array.isArray(qr.claimable)?qr.claimable.length:0;
  const items=(S.quests&&S.quests.items)||[];
  const open=items.filter(q=>q&&!q.done).length;
  const n=claimable||open;
  if(n>0){ b.style.display=""; b.textContent=String(n); } else b.style.display="none";
  if(typeof navMoreSyncBadge==="function") navMoreSyncBadge();
}
