"use strict";
/* ---------------- EXPEDITION: hero travel + text adventure + dungeon keys (v11) ---------------- */
const EXP_LAST_ARRIVAL_KEY = "aurion.expedition.last_arrival";
const EXP_LAST_KEY_TOAST_KEY = "aurion.expedition.last_key_toast";

function expeditionKeyCount(){
  const st=S.status||{};
  let n=Number(st.dungeon_keys||0);
  if(!n&&st.keys_owned&&typeof st.keys_owned==="object"){
    n=Object.values(st.keys_owned).reduce((a,v)=>a+Math.max(0,Number(v||0)),0);
  }
  return Math.max(0,Math.floor(n));
}

// A6: per-tier dungeon keys + usability. keys_owned holds {key/dungeon_tN: qty}.
// Tier-gating (server flag dungeon_key_tier_gating) only bites when the hero model
// is on; then a tier-2+ key needs commander level 2 OR commander gear. We never
// claim a key is flatly "locked" — we name the requirement and acknowledge the gear
// path, so the player can tell whether their key opens anything without being lied to.
function dungeonKeyTiers(){
  const st=S.status||{};
  const ko=(st.keys_owned&&typeof st.keys_owned==="object")?st.keys_owned:{};
  const tiers={};
  Object.keys(ko).forEach(k=>{
    const m=/^key\/dungeon_t(\d+)$/.exec(String(k));
    if(m){ const tr=Number(m[1]); const n=Math.max(0,Math.floor(Number(ko[k]||0))); if(n>0) tiers[tr]=(tiers[tr]||0)+n; }
  });
  return tiers;
}
function dungeonKeyLabel(){
  const tiers=dungeonKeyTiers();
  const keys=Object.keys(tiers).map(Number).sort((a,b)=>a-b);
  if(!keys.length) return t("expedition.keysNone");
  const st=S.status||{};
  const gating=!!st.dungeon_key_tier_gating;
  const lvl=Math.floor(Number(((st.hero)||{}).level)||0);
  const parts=keys.map(tr=>t("expedition.keysTier",{n:tiers[tr],t:tr}));
  let s=t("expedition.keysHeldTiers",{list:parts.join(" · ")});
  if(keys.some(tr=>tr>=2 && gating && lvl<2)) s+=" "+t("expedition.keysTierLocked",{lvl:2});
  return s;
}
window.dungeonKeyLabel=dungeonKeyLabel;
function expeditionHeroId(){
  const hero=(S.status&&S.status.hero)||{};
  if(hero.id) return String(hero.id);
  return "hero_"+pid();
}

function heroRegisteredForExpedition(){
  const hero=(S.status&&S.status.hero)||{};
  if(hero.registered===true) return true;
  if(hero.registered===false) return false;
  return !!(hero.awakened&&hero.class);
}

function heroExpeditionState(){
  if(travelingExpedition()) return "traveling";
  if(arrivedExpedition()) return "arrived";
  if(inProgressExpedition()) return "in_progress";
  if(resolvedUnclaimedExpedition()) return "claim";
  return heroRegisteredForExpedition()?"ready":"dormant";
}

async function promptAwakenHeroForExpedition(){
  // Awaken in place: HERO_CREATE has no building requirement, and routing a
  // barracks-less player to the Army tab strands them on its locked panel,
  // which contains no awaken button — the hall's own CTA became a dead end.
  if(typeof doRecruitHero==="function"){
    await doRecruitHero();
    return;
  }
  toast(t("expedition.needHero"), true);
  switchTab("army");
}

function expeditionVillageId(){
  const st=S.status||{};
  return String(st.village_id||(st.village&&st.village.id)||(S.sess&&S.sess.village_id)||"");
}

function defaultExpeditionKey(){
  if(expeditionKeyCount()<=0) return "tutorial_keyrun";
  return "ruins_01";
}
// Human route name for an internal expedition key (never show the raw id).
function expeditionRouteLabel(key){
  const k=String(key||"").trim();
  if(!k) return "";
  const i18nKey="expedition.route."+k;
  if(typeof t==="function"&&t(i18nKey)!==i18nKey) return t(i18nKey);
  return k.replace(/_/g," ").replace(/\b\w/g,c=>c.toUpperCase());
}
window.expeditionRouteLabel=expeditionRouteLabel;

function expeditionSidePanelVisible(tile, guide){
  const g=guide||((S.status&&S.status.map_guidance)||{}).recommended_target||null;
  const gKind=String((g&&g.kind)||"").toLowerCase();
  if(gKind.includes("expedition")) return true;
  if(tile&&g&&g.tile&&Number(tile.x)===Number(g.tile.x)&&Number(tile.y)===Number(g.tile.y)&&gKind.includes("expedition")) return true;
  const items=(S.expeditions&&S.expeditions.items)||[];
  return items.some(it=>it&&["SENT","ARRIVED","IN_PROGRESS"].includes(String(it.status||"")));
}

async function fetchExpeditionsList(){
  try{
    const d=await apiGet("/api/game/expeditions");
    S.expeditions=d||{items:[]};
    return S.expeditions;
  }catch(_e){
    S.expeditions={items:[]};
    return S.expeditions;
  }
}

function syncExpeditionsFromStatus(){
  const st=S.status||{};
  if(!Object.prototype.hasOwnProperty.call(st,"active_expeditions")) return false;
  const projected=st.active_expeditions;
  S.expeditions=(projected&&typeof projected==="object")?projected:{schema:"active_expeditions_v1",items:[]};
  return true;
}

async function fetchExpeditionDetail(expeditionId){
  const id=String(expeditionId||"").trim();
  if(!id) return null;
  try{
    return await apiGet("/api/game/expeditions/"+encodeURIComponent(id));
  }catch(_e){ return null; }
}

function activeExpeditionInstances(){
  const items=(S.expeditions&&S.expeditions.items)||[];
  return items.filter(it=>it&&typeof it==="object"&&["SENT","ARRIVED","IN_PROGRESS","RESOLVED"].includes(String(it.status||"")));
}

function travelingExpedition(){
  return activeExpeditionInstances().find(it=>String(it.status||"")==="SENT")||null;
}

function arrivedExpedition(){
  return activeExpeditionInstances().find(it=>String(it.status||"")==="ARRIVED")||null;
}

function inProgressExpedition(){
  return activeExpeditionInstances().find(it=>String(it.status||"")==="IN_PROGRESS")||null;
}

function resolvedUnclaimedExpedition(){
  return activeExpeditionInstances().find(it=>String(it.status||"")==="RESOLVED"&&!it.claimed)||null;
}

function expeditionChoiceLabel(choice){
  if(!choice||typeof choice!=="object") return "";
  if(choice.label_key){
    const lk=t(choice.label_key, choice.label_params||{});
    if(lk&&lk!==choice.label_key) return lk;
  }
  return String(choice.label||choice.text||choice.id||"");
}

function renderExpeditionSidePanelHtml(tile, guide, opts){
  if(!statusHasVillage()) return "";
  if(!expeditionSidePanelVisible(tile, guide)) return "";
  const btnCls=(opts&&opts.secondaryOnly)?"btn sm":"btn gold sm";
  const trav=travelingExpedition();
  const arr=arrivedExpedition();
  const prog=inProgressExpedition();
  const expKey=defaultExpeditionKey();
  const travelTicks=Number(((S.status&&S.status.world)||{}).expedition_travel_ticks||2);
  let h=`<div class="card expedition-side-card" data-testid="expedition-side-panel" style="border-color:var(--gold);margin-top:10px">
    <h3 style="color:var(--gold)">${t("expedition.panelTitle")}</h3>`;
  if(trav){
    const eta=Math.max(0,Number(trav.eta_ticks||trav.arrive_tick||0)-Number((S.status&&S.status.tick)||0));
    h+=`<div class="k"><span>${t("expedition.heroTraveling")}</span><b>${t("common.ticks",{n:eta||"?"})}</b></div>`;
    h+=`<div class="k" style="font-size:11px;color:var(--ink3)">${escHtml(expeditionRouteLabel(trav.expedition_key))}</div>`;
  } else if(arr){
    h+=`<div class="k" style="color:var(--gold)">${t("expedition.readyToStart")}</div>`;
    h+=`<button type="button" class="${btnCls}" style="width:100%;margin-top:8px" data-testid="expedition-start-btn" onclick="wrapPendingAck(this,()=>doExpeditionStart('${escHtml(String(arr.expedition_id||""))}'))">${t("expedition.startBtn")}</button>`;
  } else if(prog){
    h+=`<div class="k">${t("expedition.inProgress")}</div>`;
    h+=`<button type="button" class="${btnCls}" style="width:100%;margin-top:8px" data-testid="expedition-continue-btn" onclick="openActiveExpeditionModal()">${t("expedition.continueBtn")}</button>`;
  } else {
    h+=`<div class="k" style="font-size:11px;color:var(--ink3);line-height:1.4">${t("expedition.sendHint")}</div>`;
    h+=`<div class="k"><span>${t("expedition.route")}</span><b>${escHtml(expeditionRouteLabel(expKey))}</b></div>`;
    h+=`<div class="k"><span>${t("expedition.travelEta")}</span><b>${t("common.ticks",{n:travelTicks})}</b></div>`;
    if(!heroRegisteredForExpedition()){
      h+=`<div class="k" style="color:var(--amber);font-size:11px;line-height:1.4">${t("expedition.awakenFirst")}</div>`;
      h+=`<button type="button" class="${btnCls}" style="width:100%;margin-top:8px" data-testid="expedition-awaken-btn" onclick="promptAwakenHeroForExpedition()">${t("army.awakenHero")}</button>`;
    } else {
      h+=`<button type="button" class="${btnCls}" style="width:100%;margin-top:8px" data-testid="expedition-send-btn" onclick="wrapPendingAck(this,()=>doExpeditionSend('${escHtml(expKey)}'))">${t("expedition.sendBtn")}</button>`;
    }
  }
  h+=`</div>`;
  return h;
}

async function doExpeditionSend(expeditionKey){
  if(!statusHasVillage()){ toast(t("common.needVillageFirst"),true); return; }
  if(!heroRegisteredForExpedition()){ promptAwakenHeroForExpedition(); return; }
  if(busyGate()) return; S.busy=true;
  try{
    const key=String(expeditionKey||defaultExpeditionKey()).trim();
    const r=await apiPostConfirm("/api/game/command",{
      type:"EXPEDITION_SEND",
      payload:{
        hero_id:expeditionHeroId(),
        expedition_key:key,
        from_village_id:expeditionVillageId()
      }
    });
    if(r&&r.ok){
      toast(t("expedition.sentToast",{key:expeditionRouteLabel(key)}));
      // P1-1b: the hero's outbound travel appears in status only on the NEXT
      // tick — acknowledge the send instantly in the Active Orders dock.
      if(typeof registerPendingOrder==="function")
        registerPendingOrder("expedition", key, expeditionRouteLabel(key));
      await fetchExpeditionsList();
      // R13-B-FIX: eager tick-aligned poll (bypasses backoff) so the
      // active-orders dock reflects the send within ~1 tick instead of
      // waiting for the setTimeout fallback below.
      if(typeof pollSchedulerNow==="function") pollSchedulerNow();
      setTimeout(()=>refresh(true),1400);
    } else {
      // R15 BLOK B silent-fail fix (same pattern as doExpeditionStart):
      // prefer backend human_hint, fall back to i18n reject.<code>, then
      // raw code — never leave the player with no explanation.
      const reason=(r&&(r.error||r.reason))||"unknown";
      const hint=(r&&(r.human_hint||r.hint))||"";
      const msg=hint&&String(hint).trim()?String(hint).trim():rejectReasonLabel({reason});
      toast(t("expedition.sendErr",{msg}),true);
      window.__lastExpeditionSendError={reason,hint,response:r};
    }
  }catch(e){ toast(t("expedition.sendErr",{msg:rejectReasonLabel({reason:e.message})}),true); }
  finally{ S.busy=false; }
}

async function doExpeditionStart(expeditionId){
  // Round 5 P1-11 (2026-07-14, owner: "Expedici nejde spustit z expedičního
  // okna — stejná třída jako 46d4e94"). Two silent-failure paths lived here:
  // (1) `expeditionId` falsy → server rejected the empty ID with no toast,
  //     button looked dead; (2) `r.ok=false` fell through without any user
  //     feedback (same silence pattern that 46d4e94 fixed in
  //     openActiveExpeditionModal). Both now surface expedition.startErr with
  //     an explicit reason. Guarded by test_expedition_start_no_silent_fail_v1.
  const expId=String(expeditionId||"").trim();
  if(!expId){
    toast(t("expedition.startErr",{msg:rejectReasonLabel({reason:"missing_expedition_id"})}),true);
    return;
  }
  if(busyGate()) return; S.busy=true;
  try{
    const r=await apiPostConfirm("/api/game/command",{
      type:"EXPEDITION_START",
      payload:{expedition_id:expId}
    });
    if(r&&r.ok){
      toast(t("expedition.startedToast"));
      dismissExpeditionArrivalBanner();
      await fetchExpeditionsList();
      // R13-B-FIX: eager poll so the modal + docks reflect the started
      // expedition within ~1 tick, not the 1600ms setTimeout window.
      if(typeof pollSchedulerNow==="function") pollSchedulerNow();
      setTimeout(async()=>{
        await refresh(true);
        await openActiveExpeditionModal();
      },1600);
    // R15 BLOK B — silent-fail branch: prefer backend human_hint, fall
    // back to reject.<code>, then raw code. Order matters — toast must
    // come first with no brace-object between else and toast so the
    // no-silent-fail guard regex matches.
    } else {
      const hint=(r&&(r.human_hint||r.hint))||"";
      toast(t("expedition.startErr",{msg:hint||rejectReasonLabel(r)}),true);
      const reason=(r&&(r.error||r.reason))||"unknown";
      window.__lastExpeditionStartError={reason,hint,response:r};
    }
  }catch(e){ toast(t("expedition.startErr",{msg:rejectReasonLabel({reason:e.message})}),true); }
  finally{ S.busy=false; }
}

async function doExpeditionChoose(expeditionId, choiceId){
  if(busyGate()) return; S.busy=true;
  try{
    const r=await apiPostConfirm("/api/game/command",{
      type:"EXPEDITION_CHOOSE",
      payload:{expedition_id:String(expeditionId||""), choice_id:String(choiceId||"")}
    });
    if(r&&r.ok){
      await fetchExpeditionsList();
      const det=await fetchExpeditionDetail(expeditionId);
      const exp=(det&&det.expedition)||{};
      if(String(exp.status||"")==="RESOLVED"){
        closeExpeditionModal();
        await doExpeditionClaim(expeditionId);
      } else {
        await openExpeditionModalFromDetail(det);
      }
      setTimeout(()=>refresh(true),1200);
    }
  }catch(e){ toast(t("expedition.chooseErr",{msg:rejectReasonLabel({reason:e.message})}),true); }
  finally{ S.busy=false; }
}

async function doExpeditionClaim(expeditionId){
  try{
    const keysBefore=expeditionKeyCount();
    await apiPostConfirm("/api/game/command",{
      type:"EXPEDITION_CLAIM",
      payload:{expedition_id:String(expeditionId||"")}
    });
    await refresh(true);
    const keysAfter=expeditionKeyCount();
    if(keysAfter>keysBefore){
      toast(t("expedition.keyEarnedToast",{n:keysAfter-keysBefore}));
      if(typeof animateKeyEarned==="function") animateKeyEarned();
      try{ sessionStorage.setItem(EXP_LAST_KEY_TOAST_KEY,String(keysAfter)); }catch(_e){}
    } else {
      toast(t("expedition.completeToast"));
    }
  }catch(_e){}
}

function ensureExpeditionModalShell(){
  let ov=$("#expeditionModalOverlay");
  if(!ov){
    ov=document.createElement("div");
    ov.id="expeditionModalOverlay";
    ov.className="combat-modal-overlay expedition-modal-overlay expedition-modal-fullscreen";
    ov.style.display="none";
    ov.dataset.testid="expedition-modal-overlay";
    ov.onclick=(e)=>{ if(e.target===ov) closeExpeditionModal(); };
    document.body.appendChild(ov);
  }
  return ov;
}

function closeExpeditionModal(){
  const ov=$("#expeditionModalOverlay");
  if(ov){ ov.style.display="none"; ov.innerHTML=""; }
}

function expeditionSceneArtClass(scene){
  const sid=String((scene&&scene.step_id)||(scene&&scene.id)||"").toLowerCase();
  if(sid.includes("end")||sid.includes("cache")||sid.includes("s3")) return "scene-cache";
  if(sid.includes("corridor")||sid.startsWith("s1")||sid.startsWith("s2")) return "scene-corridor";
  return "scene-ruin";
}

async function openExpeditionModalFromDetail(det){
  if(!det) return;
  const exp=det.expedition||{};
  const scene=det.current_scene||null;
  const expId=String(exp.expedition_id||"");
  if(String(exp.status||"")==="RESOLVED"){
    await doExpeditionClaim(expId);
    return;
  }
  if(!scene||!expId) return;
  const ov=ensureExpeditionModalShell();
  ov.style.display="flex";
  const choices=Array.isArray(scene.choices)?scene.choices:[];
  let choiceHtml="";
  choices.forEach(ch=>{
    const cid=String((ch&&ch.id)||"");
    const lbl=escHtml(expeditionChoiceLabel(ch));
    choiceHtml+=`<button type="button" class="btn sm expedition-choice-btn" data-testid="expedition-choice-${escHtml(cid)}" onclick="doExpeditionChoose('${expId.replace(/'/g,"\\'")}','${cid.replace(/'/g,"\\'")}')">${lbl}</button>`;
  });
  ov.innerHTML=`<div class="combat-modal panel expedition-modal parchment-modal" data-testid="expedition-modal" role="dialog">
    <div class="panelhead"><h2>${t("expedition.modalTitle")}</h2><span class="hint">${escHtml(expeditionRouteLabel(exp.expedition_key))}</span></div>
    <div class="expedition-scene-art ${expeditionSceneArtClass(scene)}" data-testid="expedition-scene-art" aria-hidden="true"></div>
    <div class="expedition-scene-text lead">${escHtml(String(scene.text||"")).replace(/\n/g,"<br>")}</div>
    <div class="expedition-choice-grid">${choiceHtml||`<div class="hint">${t("expedition.noChoices")}</div>`}</div>
    <div class="combat-modal-actions">
      <button type="button" class="btn sm" data-testid="expedition-modal-close" onclick="closeExpeditionModal()">${t("expedition.closeBtn")}</button>
    </div>
  </div>`;
}

async function openActiveExpeditionModal(){
  const prog=inProgressExpedition();
  if(!prog){ return; }
  const det=await fetchExpeditionDetail(prog.expedition_id);
  // An expedition IS running here — a missing detail/scene means the load
  // failed, and saying nothing makes "Start expedition" look broken.
  const detStatus=String(((det||{}).expedition||{}).status||"");
  if(!det||(!det.current_scene&&detStatus!=="RESOLVED")){
    toast(t("expedition.sceneLoadErr"), true);
    return;
  }
  await openExpeditionModalFromDetail(det);
}

function renderExpeditionArrivalBanner(){
  let el=$("#expeditionArrivalBanner");
  const arr=arrivedExpedition();
  if(!arr){
    if(el) el.style.display="none";
    return;
  }
  if(!el){
    el=document.createElement("div");
    el.id="expeditionArrivalBanner";
    el.className="world-progress-banner expedition-arrival-banner";
    el.dataset.testid="expedition-arrival-banner";
    const host=$("#worldProgressBanner");
    if(host&&host.parentNode) host.parentNode.insertBefore(el, host.nextSibling);
    else document.body.insertBefore(el, document.body.firstChild);
  }
  el.style.display="flex";
  const expId=String(arr.expedition_id||"");
  el.innerHTML=`<span class="wp-icon" aria-hidden="true">🧭</span>
    <span>${escHtml(t("expedition.arrivalBanner"))}</span>
    <button type="button" class="btn gold sm" data-testid="expedition-arrival-start" onclick="wrapPendingAck(this,()=>doExpeditionStart('${expId.replace(/'/g,"\\'")}'))">${t("expedition.startBtn")}</button>`;
}

function dismissExpeditionArrivalBanner(){
  const el=$("#expeditionArrivalBanner");
  if(el) el.style.display="none";
}

function detectExpeditionFeedEvents(){
  const feed=(S.status&&S.status.player_feed)||[];
  feed.forEach(it=>{
    if(!it||typeof it!=="object") return;
    const kind=String(it.kind||"").toUpperCase();
    if(kind!=="EXPEDITION_ARRIVED") return;
    const id=String((it.detail&&it.detail.expedition_id)||it.expedition_id||it.id||"");
    let seen=null;
    try{ seen=sessionStorage.getItem(EXP_LAST_ARRIVAL_KEY); }catch(_e){}
    if(id&&seen===id) return;
    try{ if(id) sessionStorage.setItem(EXP_LAST_ARRIVAL_KEY,id); }catch(_e){}
    toast(t("expedition.arrivedToast"));
  });
}

function renderDungeonKeyHud(){
  if(!statusHasVillage()) return;
  const n=expeditionKeyCount();
  let badge=$("#dungeonKeyHud");
  // R14 BLOK B / F5 (2026-07-15) — R13-D real-arc playtester finding:
  // fresh guest has no obvious path to a dungeon. This badge (which
  // already opens openDungeonHubModal on click) was gated behind
  // shouldShowKingdomMeta, invisible until late in the arc. That gate
  // hid the ONLY dungeon-hub surface for the middle third of the 20min
  // arc — the ledger's "dungeony částečně, rozšířit surfacing" item.
  // Now: always visible once the guest has a village (i.e., during the
  // whole active game). No new UI built — just surfacing what exists.
  if(!badge){
    badge=el("button","pill meta-hud-pill dungeon-key-hud");
    badge.type="button";
    badge.id="dungeonKeyHud";
    badge.dataset.testid="dungeon-key-hud";
    const topRow=$("#topRow");
    const hero=$("#heroPortraitHud");
    if(topRow&&hero) topRow.insertBefore(badge, hero.nextSibling||null);
    else if(topRow) topRow.appendChild(badge);
  }
  badge.style.cursor="pointer";
  badge.style.display="flex";
  badge.title=n>0?t("map.dungeonKeyHint",{n}):t("dungeon.hubModalTitle");
  badge.textContent=n>0?`🗝️ ${n}`:`🗝️ ${t("kingdom.cardDungeonShort")}`;
  badge.onclick=(e)=>{
    e.stopPropagation();
    if(typeof openDungeonHubModal==="function") openDungeonHubModal();
  };
}

async function refreshExpeditionUi(){
  if(!statusHasVillage()) return;
  if(!syncExpeditionsFromStatus()) await fetchExpeditionsList();
  detectExpeditionFeedEvents();
  renderExpeditionArrivalBanner();
  renderDungeonKeyHud();
  const resolved=resolvedUnclaimedExpedition();
  if(resolved) await doExpeditionClaim(resolved.expedition_id);
  const prog=inProgressExpedition();
  if(prog&&S._autoOpenExpedition){
    S._autoOpenExpedition=false;
    await openActiveExpeditionModal();
  }
}

function renderDungeonSidePanelHtml(x,y,tier,mil,name){
  const keyCount=expeditionKeyCount();
  const needsKey=Number(tier||1)>=3;
  const locked=needsKey&&keyCount<=0;
  // Owner (2026-07-21): use the POI's own name ("Ruins") so this panel matches
  // the tile it sits next to, instead of the generic "Dungeon · Tier 1".
  const hdr=name?t("map.dungeonNamed",{name,tier}):t("map.dungeon",{tier});
  let h=`<div class="card" style="border-color:var(--violet)" data-testid="dungeon-side-panel">
    <h3 style="color:var(--violet)">${hdr}</h3>`;
  if(locked){
    h+=`<div class="k" style="color:var(--amber);font-size:11px;line-height:1.4">${t("expedition.dungeonLocked")}</div>`;
    h+=`<div class="k" style="font-size:11px;color:var(--ink3)">${t("map.reason.get_dungeon_key")}</div>`;
  } else {
    h+=`<div class="k"><span>${t("map.yourMilitia")}</span><b>${mil}</b></div>`;
    if(keyCount>0) h+=`<div class="k"><span>🗝️</span><b>${t("expedition.keysHeld",{n:keyCount})}</b></div>`;
    h+=`<div class="k" style="color:var(--ink3);font-size:11px;line-height:1.4">${t("map.dungeonDesc")}</div>`;
    h+=`<button class="btn gold sm" style="margin-top:9px;width:100%" ${mil<=0?"disabled":""} data-testid="dungeon-enter-btn" onclick="doDungeonEnter(${x},${y},${tier})">${t("expedition.enterDungeon")}</button>`;
    if(mil<=0) h+=`<div class="k" style="color:var(--bad);font-size:11px;margin-top:6px">${t("army.needMilitiaTab")}</div>`;
  }
  h+=`</div>`;
  return h;
}

async function doDungeonEnter(x,y,tier){
  if(!statusHasVillage()){ toast(t("common.needVillageFirst"),true); return; }
  const needsKey=Number(tier||1)>=3;
  if(needsKey&&expeditionKeyCount()<=0){
    toast(t("expedition.needKey"),true);
    return;
  }
  if(typeof openDungeonRaidModal==="function"){
    openDungeonRaidModal(x,y,tier);
    return;
  }
  if(typeof doRaid==="function") await doRaid(x,y);
}

/* Expedition Hall — the reachable entry point (nav) into the D&D adventure.
   v715: the idle hall shows REAL offers from the content catalog (title,
   duration, difficulty-as-risk, reward preview) instead of a single vague
   "an expedition awaits" card. Still a read-only wrapper over the existing
   state machine and send/start/continue/claim actions. */
function ensureExpeditionCatalog(){
  if(S._expedCatalog!==undefined) return;
  S._expedCatalog=null; // fetch in flight — render shows a skeleton, not a lie
  apiGet("/api/game/expedition_templates").then(doc=>{
    S._expedCatalog=(doc&&Array.isArray(doc.items))?doc.items:[];
    if(S.tab==="expedition"&&typeof renderExpeditionPanel==="function") renderExpeditionPanel();
  }).catch(()=>{ S._expedCatalog=[]; });
}
function expeditionRiskLabel(difficulty){
  const d=Math.floor(Number(difficulty)||0);
  if(d<=1) return {cls:"risk-low",label:t("expedition.riskLow")};
  if(d<=3) return {cls:"risk-medium",label:t("expedition.riskMedium")};
  return {cls:"risk-high",label:t("expedition.riskHigh")};
}
/* Owner directive 2026-07-13: expedition list read as sameness. Give each
   offer a strategic type badge (Training/Adventure/Peril, same colour-typed
   grammar the army roster uses) so a player can size up the row at a glance
   instead of reading five equal chips. */
function expeditionTierBadge(difficulty){
  const d=Math.floor(Number(difficulty)||0);
  if(d<=1) return {cls:"expedition-tier-training",key:"expedition.tierTraining"};
  if(d<=3) return {cls:"expedition-tier-adventure",key:"expedition.tierAdventure"};
  return {cls:"expedition-tier-peril",key:"expedition.tierPeril"};
}
/* Primary reward = the single most valuable thing on offer. Key > best loot
   (highest resource count) > xp. Everything else demotes to meta chips. */
function expeditionPrimaryReward(rw){
  if(!rw||typeof rw!=="object") return null;
  if(rw.key===true) return {kind:"key",html:`🗝 ${escHtml(t("expedition.primaryKey"))}`};
  const loot=rw.loot||{};
  let bestKey=null, bestN=0;
  Object.keys(loot).forEach(k=>{
    const n=Math.floor(Number(loot[k])||0);
    if(n>bestN){ bestN=n; bestKey=k; }
  });
  if(bestKey){
    const res=(typeof resName==="function"&&resName(bestKey))||bestKey;
    return {kind:"loot",html:escHtml(t("expedition.primaryLoot",{n:bestN,res:res})),bestKey:bestKey};
  }
  if(Number(rw.xp)>0) return {kind:"xp",html:escHtml(t("expedition.primaryXp",{n:Math.floor(Number(rw.xp))}))};
  return null;
}
function expeditionOfferCardHtml(o,selected){
  const risk=expeditionRiskLabel(o.difficulty);
  const tier=expeditionTierBadge(o.difficulty);
  const rw=o.reward||{};
  const primary=expeditionPrimaryReward(rw);
  // Meta chips = everything except the primary reward. Duration first,
  // then risk, then leftover loot/xp — same .ds-chip visual as the rest
  // of the game, just muted next to the headline.
  const meta=[];
  if(o.travel_ticks!=null) meta.push(`<span class="chip ds-chip">⏱ ${escHtml(t("expedition.offerDuration",{n:Math.floor(Number(o.travel_ticks)||0)}))}</span>`);
  meta.push(`<span class="chip ds-chip expedition-risk ${risk.cls}">${escHtml(risk.label)}</span>`);
  Object.keys(rw.loot||{}).forEach(k=>{
    if(primary&&primary.kind==="loot"&&primary.bestKey===k) return; // headline already shows it
    const n=Math.floor(Number(rw.loot[k])||0);
    if(n>0) meta.push(`<span class="chip ds-chip">+${n} ${escHtml((typeof resName==="function"&&resName(k))||k)}</span>`);
  });
  if(Number(rw.xp)>0 && !(primary&&primary.kind==="xp")){
    meta.push(`<span class="chip ds-chip">${escHtml(t("expedition.rewardXp",{n:Math.floor(Number(rw.xp))}))}</span>`);
  }
  if(rw.key===true && !(primary&&primary.kind==="key")){
    meta.push(`<span class="chip ds-chip expedition-reward-key">🗝 ${escHtml(t("expedition.rewardKey"))}</span>`);
  }
  const tierBadge=`<span class="expedition-tier-badge ${tier.cls}" data-testid="expedition-tier-badge">${escHtml(t(tier.key))}</span>`;
  const primaryHtml=primary?`<div class="expedition-offer-primary expedition-primary-${primary.kind}" data-testid="expedition-offer-primary">${primary.html}</div>`:"";
  return `<div class="expedition-offer-card ds-card${selected?" selected":""}" data-testid="expedition-offer-card" data-offer="${escHtml(String(o.key))}" role="button" tabindex="0">
      <div class="expedition-offer-head">${tierBadge}<b>${escHtml(String(o.title||o.key))}</b>${selected?`<span class="tag now">${escHtml(t("expedition.offerSelected"))}</span>`:""}${primaryHtml}</div>
      <div class="expedition-offer-chips">${meta.join("")}</div>
    </div>`;
}
function expeditionHallBodyHtml(){
  const st=heroExpeditionState();
  const keys=expeditionKeyCount();
  const hero=(S.status&&S.status.hero)||{};
  const stateLabel=t("expedition.state."+st)!==("expedition.state."+st)?t("expedition.state."+st):st;
  let body=`<div class="expedition-hall" data-testid="expedition-hall" data-state="${escHtml(st)}">
    <div class="expedition-hall-commander" data-testid="expedition-hall-commander">🧙 ${escHtml(t("expedition.commanderStatus",{lv:Math.floor(Number(hero.level)||0),state:stateLabel}))}</div>
    <p class="lead">${escHtml(t("expedition.hallLead"))}</p>
    <div class="expedition-hall-reward" data-testid="expedition-hall-reward">🗝️ ${escHtml(dungeonKeyLabel())}</div>`;
  const cta=(tid,label,onclick)=>`<button type="button" class="btn gold" style="width:100%;margin-top:12px" data-testid="${tid}" onclick="${onclick}">${escHtml(label)}</button>`;
  if(st==="dormant"){
    body+=`<div class="expedition-hall-state">${escHtml(t("expedition.hallDormant"))}</div>`;
    body+=cta("expedition-hall-awaken",t("army.awakenHero"),"closeGameModal();promptAwakenHeroForExpedition()");
  } else if(st==="traveling"){
    const trav=travelingExpedition()||{};
    const eta=Math.max(0,Number(trav.eta_ticks||trav.arrive_tick||0)-Number((S.status&&S.status.tick)||0));
    body+=`<div class="expedition-hall-state">${escHtml(t("expedition.heroTraveling"))} · ${escHtml(t("common.ticks",{n:eta||"?"}))}</div>`;
  } else if(st==="arrived"){
    const arr=arrivedExpedition()||{};
    body+=`<div class="expedition-hall-state">${escHtml(t("expedition.readyToStart"))}</div>`;
    body+=cta("expedition-hall-start",t("expedition.startBtn"),"wrapPendingAck(this,()=>{closeGameModal();return doExpeditionStart('"+String(arr.expedition_id||"").replace(/'/g,"\\'")+"');})");
  } else if(st==="in_progress"){
    body+=`<div class="expedition-hall-state">${escHtml(t("expedition.inProgress"))}</div>`;
    body+=cta("expedition-hall-continue",t("expedition.continueBtn"),"closeGameModal();openActiveExpeditionModal()");
  } else if(st==="claim"){
    const r=resolvedUnclaimedExpedition()||{};
    body+=`<div class="expedition-hall-state">${escHtml(t("expedition.completeToast"))}</div>`;
    body+=cta("expedition-hall-claim",t("expedition.hallClaim"),"closeGameModal();doExpeditionClaim('"+String(r.expedition_id||"").replace(/'/g,"\\'")+"')");
  } else {
    ensureExpeditionCatalog();
    const catalog=Array.isArray(S._expedCatalog)?S._expedCatalog:null;
    const sel=String(S._expedSelected||defaultExpeditionKey());
    if(catalog===null){
      body+=`<div class="expedition-hall-card" data-testid="expedition-hall-available"><div class="hint">${escHtml(t("expedition.offersLoading"))}</div></div>`;
    } else if(!catalog.length){
      body+=`<div class="expedition-hall-card" data-testid="expedition-hall-available">
          <div class="expedition-hall-card-head"><b>${escHtml(t("expedition.hallAvailable"))}</b></div>
          <div class="hint">${escHtml(t("expedition.sendHint"))}</div>
        </div>`;
    } else {
      body+=`<div class="expedition-offers" data-testid="expedition-offers">`;
      catalog.forEach(o=>{ body+=expeditionOfferCardHtml(o, String(o.key)===sel); });
      body+=`</div>`;
    }
    const sendKey=(catalog&&catalog.length&&catalog.some(o=>String(o.key)===sel))?sel:defaultExpeditionKey();
    // Owner (2026-07-21): "karta se označí selected a dál nic". The ~15 offers
    // push the single Send button far below the fold, so selecting a card left
    // the player with no visible way to start. Pin the Send CTA to the bottom of
    // the scroll area so the start action is always on screen next to the
    // selection. Kept as the one gold CTA (TCF one-primary rule) with the same
    // testid + onclick the click-through/ack guards assert.
    body+=`<div class="expedition-hall-send-dock" style="position:sticky;bottom:0;z-index:3;padding:8px 0 2px;margin-top:4px;background:linear-gradient(to top, var(--panel-bg, rgba(20,17,12,0.97)) 62%, transparent)">`
      +cta("expedition-hall-send",t("expedition.sendBtn"),"wrapPendingAck(this,()=>{closeGameModal();return doExpeditionSend('"+String(sendKey).replace(/'/g,"\\'")+"');})")
      +`</div>`;
  }
  body+=`</div>`;
  return body;
}
function wireExpeditionOfferCards(root){
  (root||document).querySelectorAll('[data-testid="expedition-offer-card"]').forEach(card=>{
    const pick=()=>{ S._expedSelected=String(card.dataset.offer||""); renderExpeditionPanel(); };
    card.onclick=pick;
    card.onkeydown=(ev)=>{ if(ev.key==="Enter"||ev.key===" "){ ev.preventDefault(); pick(); } };
    card.title=t("expedition.selectOffer");
  });
}
// Expedition is a PANEL in the persistent frame (resource bar + Active Orders
// stay visible), not a fullscreen modal. The in-progress D&D scene remains its
// own focused overlay, launched from here.
function renderExpeditionPanel(){
  const view=$("#view"); if(!view) return;
  if(typeof syncExpeditionsFromStatus==="function") syncExpeditionsFromStatus();
  const root=el("div","expedition-page panel typo-premium");
  root.dataset.testid="expedition-panel";
  root.innerHTML=`<div class="panelhead"><h2>${escHtml(t("expedition.hallTitle"))}</h2></div>${expeditionHallBodyHtml()}`;
  wireExpeditionOfferCards(root);
  view.innerHTML=""; view.appendChild(root);
}
function openExpeditionHallModal(){
  // Back-compat entry point: route to the panel instead of a modal.
  if(typeof switchTab==="function") switchTab("expedition");
}
window.renderExpeditionPanel=renderExpeditionPanel;
window.openExpeditionHallModal=openExpeditionHallModal;
window.doExpeditionSend=doExpeditionSend;
window.promptAwakenHeroForExpedition=promptAwakenHeroForExpedition;
window.heroRegisteredForExpedition=heroRegisteredForExpedition;
window.heroExpeditionState=heroExpeditionState;
window.doExpeditionStart=doExpeditionStart;
window.doExpeditionChoose=doExpeditionChoose;
window.doExpeditionClaim=doExpeditionClaim;
window.openActiveExpeditionModal=openActiveExpeditionModal;
window.closeExpeditionModal=closeExpeditionModal;
window.renderExpeditionSidePanelHtml=renderExpeditionSidePanelHtml;
window.renderDungeonSidePanelHtml=renderDungeonSidePanelHtml;
window.refreshExpeditionUi=refreshExpeditionUi;
window.doDungeonEnter=doDungeonEnter;
window.expeditionKeyCount=expeditionKeyCount;
window.syncExpeditionsFromStatus=syncExpeditionsFromStatus;
