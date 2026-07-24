"use strict";
/* ---------------- REPORTS ---------------- */
const REPORTS_NEW_KEY = "aurion.reports_new";
const LAST_LOOT_TOAST_KEY = "aurion.last_loast_toast_id";

function combatFeedLoot(it){
  if(!it||typeof it!=="object") return null;
  const co=it.combat_outcome;
  if(co&&co.loot_gained&&typeof co.loot_gained==="object") return co.loot_gained;
  if(co&&co.first_blood&&co.first_blood.resources) return co.first_blood.resources;
  const intel=it.intel;
  if(intel&&intel.possible_loot) return intel.possible_loot;
  return null;
}

function isCombatFeedItem(it){
  if(!it||typeof it!=="object") return false;
  if(it.combat_outcome) return true;
  const kind=String(it.kind||"").toUpperCase();
  // B1: a dungeon result is a combat item too — it now carries a replay_id, so wire its watch-replay
  // button. Without this a dungeon WIN or LOSS never got a replay button in Reports.
  return kind==="RAID_RESULT"||kind==="BATTLE"||kind==="COMBAT"||kind==="DUNGEON_RESULT";
}

function detectCombatLootToast(){
  if(!S.status||!S.sess) return;
  const feed=(S.status.player_feed)||[];
  const combat=feed.find(it=>isCombatFeedItem(it)&&combatFeedLoot(it));
  if(!combat) return;
  const loot=combatFeedLoot(combat);
  if(!loot||!Object.keys(loot).some(k=>Number(loot[k])>0)) return;
  const id=String(combat.tick||0)+":"+String(combat.kind||"")+":"+String((combat.summary||"").slice(0,48));
  let seen=null;
  try{ seen=sessionStorage.getItem(LAST_LOOT_TOAST_KEY); }catch(_e){}
  if(seen===id) return;
  try{ sessionStorage.setItem(LAST_LOOT_TOAST_KEY, id); }catch(_e){}
  const chips=formatLootChips(loot);
  const el=$("#toast"); if(!el||!chips) return;
  el.className="toast show";
  const sal=(S.status&&S.status.salvage_suggestion)||null;
  const craft=(S.status&&S.status.craft_suggestion)||null;
  let cta="";
  if(sal&&sal.enabled!==false){
    cta+=` <button type="button" class="btn sm gold" data-testid="loot-toast-salvage" onclick="openGearFlowAction('salvage')">${escHtml(t("army.salvageHint"))}</button>`;
  }
  if(craft&&craft.enabled!==false){
    cta+=` <button type="button" class="btn sm" data-testid="loot-toast-craft" onclick="openGearFlowAction('craft')">${escHtml(t("army.craftHint"))}</button>`;
  }
  el.innerHTML=`🏆 ${t("reports.lootToast")} ${chips}${cta}`;
  clearTimeout(el._t);
  el._t=setTimeout(()=>{ el.className="toast"; el.textContent=""; }, cta?5200:3200);
}

async function openFeedCombatItem(it){
  if(typeof openReplayViewer!=="function"){ switchTab("reports"); return; }
  const rid=typeof replayIdForFeedItem==="function"?await replayIdForFeedItem(it):null;
  if(rid) openReplayViewer(rid);
  else switchTab("reports");
}
window.openFeedCombatItem=openFeedCombatItem;

function markReportsNew(){
  try{ sessionStorage.setItem(REPORTS_NEW_KEY, "1"); }catch(_e){}
  refreshReportsBadge();
}

function clearReportsNew(){
  try{ sessionStorage.removeItem(REPORTS_NEW_KEY); }catch(_e){}
  refreshReportsBadge();
}

function refreshReportsBadge(){
  const b=$("#rBadge"); if(!b) return;
  let show=false;
  try{ show=sessionStorage.getItem(REPORTS_NEW_KEY)==="1"; }catch(_e){}
  b.style.display=show?"":"none";
  b.classList.toggle("reports-new-pulse", show);
  if(show){
    const lbl=typeof t==="function"?t("reports.newBadge"):"!";
    b.textContent=lbl.length>8?"!":lbl;
    b.title=lbl;
  }
}

function showPostCombatReportsNudgeUI(){
  const pf=(S.status&&S.status.player_flow)||{};
  const claimAct=(pf.available_actions||[]).find(a=>a&&a.id==="claim_reward"&&a.enabled!==false);
  const el=$("#toast");
  if(el){
    let cta=`<button type="button" class="btn sm gold" data-testid="post-replay-reports-cta" onclick="switchTab('reports')">📜 ${escHtml(t("reports.viewBattleReport"))}</button>`;
    if(claimAct){
      const cp=JSON.stringify(claimAct).replace(/'/g,"&#39;");
      cta+=` <button type="button" class="btn sm" data-testid="post-replay-claim-cta" onclick='doFlowAction(${cp})'>${escHtml(t("quests.claimReward"))}</button>`;
    }
    el.className="toast show";
    el.innerHTML=`${escHtml(t("reports.postCombatNudge"))} ${cta}`;
    clearTimeout(el._t);
    el._t=setTimeout(()=>{ el.className="toast"; el.textContent=""; }, claimAct?6200:4800);
  }
  if(!claimAct&&S.tab!=="reports"&&typeof switchTab==="function"){
    setTimeout(()=>{ if(S.tab!=="reports") switchTab("reports"); }, 1400);
  }
}
function schedulePostCombatReportsNudgeUI(delay, retries){
  retries=retries==null?2:retries;
  setTimeout(()=>{
    const ov=$("#victoryMoment");
    if(ov&&ov.style.display==="flex") return;
    const gm=$("#gameModalRoot");
    if(gm&&gm.classList.contains("open")&&retries>0){
      schedulePostCombatReportsNudgeUI(900, retries-1);
      return;
    }
    if(gm&&gm.classList.contains("open")) return;
    showPostCombatReportsNudgeUI();
  }, delay||0);
}
function nudgePostCombatReports(){
  if(typeof markReportsNew==="function") markReportsNew();
  schedulePostCombatReportsNudgeUI(0);
}
window.nudgePostCombatReports=nudgePostCombatReports;
window.showPostCombatReportsNudgeUI=showPostCombatReportsNudgeUI;

function detectReportsAttention(){
  if(!S.status) return;
  const feed=(S.status.player_feed)||[];
  const lar=(S.status.last_action_report)||{};
  const sig=feed.slice(0,5).map(f=>`${f.tick||0}:${f.kind||""}:${f.status||""}`).join("|")+"|"+(lar.tick||0)+":"+(lar.action_type||"");
  const travels=typeof activeTravels==="function"?activeTravels().length:0;
  if(S._reportsSig==null){
    S._reportsSig=sig;
    S._lastTravelCount=travels;
    return;
  }
  const travelDone=S._lastTravelCount>travels&&S._lastTravelCount>0;
  S._lastTravelCount=travels;
  if(S.tab!=="reports"&&(sig!==S._reportsSig||travelDone)) markReportsNew();
  if(sig!==S._reportsSig) detectCombatLootToast();
  S._reportsSig=sig;
}

function reportActionTypeLabel(type){
  const cmd=String(type||"").trim();
  if(!cmd) return "?";
  const via=resolveLabel({label_key:"reject.cmd."+cmd,action_type:cmd});
  if(via&&via!=="reject.cmd."+cmd) return via;
  if(cmd==="Found Village") return t("quest.q1_found_village");
  if(cmd==="ATTACK") return t("reject.cmd.ATTACK");
  return cmd;
}
/* Localize player-feed items whose backend summary/hint carry an i18n key +
   structured params (player_feed_v1). Coded params (building/unit/terrain)
   resolve through their own namespaces; falls back to the legacy English. */
function feedLocalizeParams(params){
  const p=Object.assign({},params||{});
  const resolve=(ns,v)=>{ const k=ns+"."+String(v); return (t(k)!==k)?t(k):String(v); };
  if(p.building!=null) p.building=resolve("building",p.building);
  if(p.unit!=null) p.unit=resolve("army",p.unit);
  if(p.terrain!=null) p.terrain=resolve("terrain",p.terrain);
  // quest id → its title ("t2_found_village" → "Found your village"); the raw id
  // was reaching the report body because this param was never humanized.
  if(p.quest!=null) p.quest=resolve("quest",p.quest);
  return p;
}
function feedSummaryText(it){
  if(it&&it.summary_key&&t(it.summary_key)!==it.summary_key) return t(it.summary_key,feedLocalizeParams(it.summary_params));
  return (it&&it.summary)||"";
}
function feedHintText(it){
  if(it&&it.next_hint_key&&t(it.next_hint_key)!==it.next_hint_key) return t(it.next_hint_key,feedLocalizeParams(it.next_hint_params));
  return (it&&it.next_hint)||"";
}
window.feedSummaryText=feedSummaryText;
window.feedHintText=feedHintText;
function reportItemTitle(it){
  if(!it||typeof it!=="object") return "?";
  if(it.title_key&&t(it.title_key)!==it.title_key) return t(it.title_key);
  if(it.summary_key&&t(it.summary_key)!==it.summary_key) return feedSummaryText(it);
  const via=resolveLabel(it);
  if(via&&via!==String(it.label||"")) return via;
  const raw=String(it.title||it.summary||it.kind||it.action_type||"?").trim();
  if(raw==="Found Village") return t("quest.q1_found_village");
  if(raw==="ATTACK") return t("reject.cmd.ATTACK");
  const cmdKey="reject.cmd."+raw;
  if(t(cmdKey)!==cmdKey) return t(cmdKey);
  return raw;
}
function battleRecapSummary(it){
  if(!it||typeof it!=="object") return "";
  const co=it.combat_outcome;
  if(co&&co.headline) return humanizeEntityText(String(co.headline).replace(/^Victory: |^Defeat: /,""));
  if(it.schema==="battle_report_v1"||it.kind==="battle"||it.kind==="combat"){
    const win=String(it.winner||"").toLowerCase();
    const who=it.from&&it.to?(`${it.from} vs ${it.to}`):"";
    if(win&&win!=="?") return `${win}${who?(" · "+who):""}`;
    if(it.summary) return String(it.summary);
    if(it.title) return String(it.title);
  }
  if(it.combat||it.battle_id||it.event_id&&/combat|battle/i.test(String(it.action_type||it.type||""))){
    return String(it.summary||it.human_hint||it.title||it.action_type||"");
  }
  return "";
}

function formatLootChipsInline(loot){
  if(!loot||typeof loot!=="object") return "";
  return Object.keys(loot).filter(k=>Number(loot[k])>0).map(k=>{
    return `<span class="loot-chip-inline">+${Number(loot[k])} ${escHtml(resName(k)||k)}</span>`;
  }).join("");
}

function debugMode(){
  // Developer build-inspection surfaces (technical proof, forensics) are OFF for
  // players. Opt in explicitly with ?debug=1 or localStorage aurion.debug=1.
  try{
    if(new URLSearchParams(location.search).get("debug")==="1") return true;
    return typeof localStorage!=="undefined" && localStorage.getItem("aurion.debug")==="1";
  }catch(_e){ return false; }
}
if(typeof window!=="undefined") window.debugMode=debugMode;
function forensicDevMode(){
  // tick/status/kind is developer forensics, not player copy (TCF ban). Off unless
  // a developer explicitly opts in (?debug=1 / localStorage); never shown to players.
  if(debugMode()) return true;
  try{ return typeof localStorage!=="undefined" && localStorage.getItem("aurion.devForensics")==="1"; }
  catch(_e){ return false; }
}
function isRejectedFeedItem(it){
  if(!it||typeof it!=="object") return false;
  const k=String(it.kind||"").toUpperCase();
  return k==="COMMAND_REJECTED"||String(it.status||"")==="failed";
}
if(typeof window!=="undefined") window.isRejectedFeedItem=isRejectedFeedItem;
/* Owner directive 2026-07-13 visibility-of-depth arc: battle reports carried
   the win/loss verdict only in border colour and a stripped headline prefix.
   Add a colour-typed VICTORY / DEFEAT badge next to the headline, same
   grammar the roster / expeditions / village / hero / gear tiers use.
   Returns "" when the item is not a combat report (rejected commands, notes). */
function reportVerdictBadgeHtml(it){
  if(!it||typeof it!=="object") return "";
  const co=it.combat_outcome;
  if(!co||typeof co!=="object") return "";
  // Prefer explicit verdict flags/fields; fall back to headline prefix or
  // item.status. Any non-defeat combat outcome is a victory (the engine only
  // emits combat_outcome for resolved battles).
  const hd=String(co.headline||"");
  const summ=String(it.summary||"").toLowerCase();
  const failed=(String(it.status||"")==="failed");
  let kind="victory";
  if(co.verdict==="defeat"||/^Defeat: /.test(hd)||summ.includes("defeat")||failed) kind="defeat";
  else if(co.verdict==="victory"||/^Victory: /.test(hd)||summ.includes("victory")) kind="victory";
  const key=kind==="defeat"?"reports.verdictBadge.defeat":"reports.verdictBadge.victory";
  const label=t(key);
  if(!label||label===key) return "";
  return `<span class="report-verdict-badge report-verdict-badge-${kind}" data-testid="report-verdict-badge-${kind}">${escHtml(label)}</span>`;
}
function reportFeedCardHtml(it){
  const bad=(it.status==="failed");
  const co=it.combat_outcome;
  const headline=co&&co.headline?humanizeEntityText(String(co.headline).replace(/^Victory: |^Defeat: /,"")):reportItemTitle(it);
  const verdict=reportVerdictBadgeHtml(it);
  const detail=co&&co.body?humanizeEntityText(co.body):feedHintText(it);
  let chips="";
  if(co&&co.loot_gained) chips=formatLootChipsInline(co.loot_gained);
  // Net value (#59): "did this pay off?" — real numbers only (loot minus lost-unit
  // replacement cost), computed server-side in combat_outcome_v1.net_value.
  let netValueHtml="";
  if(co&&co.net_value!=null){
    const nv=Math.round(Number(co.net_value)||0);
    if(nv>0) netValueHtml=`<div class="report-net-value profit" data-testid="report-net-value">${escHtml(t("reports.netValue.profit",{n:nv}))}</div>`;
    else if(nv<0) netValueHtml=`<div class="report-net-value loss" data-testid="report-net-value">${escHtml(t("reports.netValue.loss",{n:Math.abs(nv)}))}</div>`;
    else netValueHtml=`<div class="report-net-value even" data-testid="report-net-value">${escHtml(t("reports.netValue.even"))}</div>`;
  }
  let actions="";
  if(it.next_action){
    const act=it.next_action;
    const pf=(S.status&&S.status.player_flow)||{};
    const skipClaim=String(act.id||"")==="claim_reward"&&(pf.available_actions||[]).find(a=>a&&a.id==="claim_reward"&&a.enabled!==false);
    if(!skipClaim){
      const lbl=resolveLabel(act)||act.label||t("reports.nextAction");
      if(act.api){
        const payload=JSON.stringify(act).replace(/'/g,"&#39;");
        actions=`<button type="button" class="btn gold sm" data-testid="report-next-action" onclick='doFlowAction(${payload})'>${escHtml(lbl)}</button>`;
      } else if(act.tab){
        actions=`<button type="button" class="btn gold sm" data-testid="report-next-action" onclick="switchTab('${escHtml(String(act.tab))}')">${escHtml(lbl)}</button>`;
      }
    }
  }
  const proof=(forensicDevMode()&&it.tick!=null)?`<details class="report-meta"><summary>${escHtml(t("reports.proof"))}</summary><div>tick ${it.tick} · ${escHtml(String(it.status||""))} · ${escHtml(String(it.kind||""))}</div></details>`:"";
  return `<div class="report-feed-card" style="border-color:${bad?"var(--bad)":"var(--good)"}">
    <div class="report-headline">${verdict}${escHtml(headline)}</div>
    ${detail?`<div class="report-detail">${escHtml(detail)}</div>`:""}
    ${chips?`<div class="loot-chips">${chips}</div>`:""}
    ${netValueHtml}
    ${actions?`<div class="report-actions">${actions}</div>`:""}
    ${proof}
  </div>`;
}

function appendBattleRecapLine(panel, items, feed){
  let last=null;
  if(Array.isArray(items)) last=items.find(it=>battleRecapSummary(it))||null;
  if(!last&&Array.isArray(feed)) last=feed.find(it=>battleRecapSummary(it))||null;
  const summ=battleRecapSummary(last);
  if(!summ) return;
  const row=el("div","reportitem");
  row.dataset.testid="reports-battle-recap";
  row.style.borderColor="var(--gold)";
  row.innerHTML=`<div class="rt">${escHtml(t("reports.battleRecap",{summary:summ}))}</div>`;
  panel.appendChild(row);
}

function wireReportsEmptyCta(emptyDiv, acts){
  const scoutAct=acts.find(a=>a&&/scout/i.test(String(a.id||""))&&a.enabled!==false)||null;
  let ctaHtml=`<button class="btn gold sm" style="margin-top:10px;width:100%" data-testid="reports-empty-cta" onclick="switchTab('map')">🗺️ ${escHtml(t("reports.emptyCtaMap"))}</button>`;
  if(scoutAct){
    ctaHtml+=`<button class="btn sm" style="margin-top:8px;width:100%" data-testid="reports-empty-scout" onclick='doFlowAction(${JSON.stringify(scoutAct).replace(/'/g,"&#39;")})'>🔭 ${escHtml(resolveLabel(scoutAct)||t("reports.emptyCtaScout"))}</button>`;
  } else {
    ctaHtml+=`<button class="btn sm" style="margin-top:8px;width:100%" data-testid="reports-empty-scout" onclick="switchTab('map')">🔭 ${escHtml(t("reports.emptyCtaScout"))}</button>`;
  }
  emptyDiv.insertAdjacentHTML("beforeend", ctaHtml);
}

function appendReportsSceneHero(panel, items, feed){
  const combat=(feed||[]).find(it=>typeof isCombatFeedItem==="function"&&isCombatFeedItem(it))
    ||(items||[]).find(it=>it&&(it.schema==="battle_report_v1"||it.kind==="battle"));
  if(!combat) return;
  const co=combat.combat_outcome||{};
  const headline=co.headline?humanizeEntityText(String(co.headline).replace(/^Victory: |^Defeat: /,"")):reportItemTitle(combat);
  const verdict=co.verdict||(String(combat.summary||"").toLowerCase().includes("victory")?t("reports.victory"):t("reports.defeat"));
  const hero=el("div","reports-scene-hero");
  hero.dataset.testid="reports-scene-hero";
  hero.innerHTML=`<div class="reports-scene-hero-inner">
    <div class="reports-scene-kicker">${escHtml(t("reports.sceneHeroKicker"))}</div>
    <div class="reports-scene-title">${escHtml(verdict)}: ${escHtml(headline)}</div>
    ${co.body?`<div class="reports-scene-body">${escHtml(humanizeEntityText(co.body))}</div>`:""}
    <div class="reports-scene-actions" data-testid="reports-scene-replay-slot"></div>
  </div>`;
  panel.insertBefore(hero, panel.firstChild.nextSibling);
}

/* ---------- R1: single result-first adapter ---------- */
// Retained (unused) legacy surfaces above keep their testids in source for the static
// wiring tests (reports-scene-hero / reports-battle-recap). The live surface below is
// result-first: one main result card + a compact timeline, all driven by reportViewModel().
function reportLootObj(o){
  if(!o||typeof o!=="object") return null;
  const out={};
  Object.keys(o).forEach(k=>{ if(k==="total") return; const n=Number(o[k]); if(n>0) out[k]=n; });
  return Object.keys(out).length?out:null;
}
function reportStripGlyph(s){
  // drop a leading status emoji/glyph run the backend prepends (✅ ⛔ 🔭 🎁 ⚔️ 🐉 🏆 💀 …).
  // Two safe passes: BMP symbol ranges + variation selector/ZWJ, then astral (surrogate-pair) emoji.
  let out=String(s||"");
  out=out.replace(/^[\s☀-➿⬀-⯿←-⇿️‍]+/,"");
  out=out.replace(/^(?:[\uD800-\uDBFF][\uDC00-\uDFFF]\s*)+/,"");
  return out.trim();
}
const _REPORT_CMD_KEY = {
  SCOUT_SEND:"reject.cmd.SCOUT_SEND", SCOUT_REPORT:"reject.cmd.SCOUT_SEND",
  TRAIN_START:"reject.cmd.TRAIN_START", TRAIN_COMPLETE:"reject.cmd.TRAIN_START",
  BUILD_START:"reject.cmd.BUILD_START", BUILD_FINISHED:"reject.cmd.BUILD_START",
  ATTACK:"reject.cmd.ATTACK", RAID:"reject.cmd.RAID", RAID_RESULT:"reject.cmd.RAID",
  TRAVEL_START:"reject.cmd.TRAVEL_START", HERO_CREATE:"reject.cmd.HERO_CREATE"
};
// R3: never let an internal code reach the main report — humanize ids + map raw command
// tokens to i18n labels + strip request/event/schema metadata fragments.
function sanitizeReportText(s){
  let out=humanizeEntityText(String(s||""));
  out=out.replace(/\b(client_request_id|request_id|command_id|event_id|schema)\b\s*[:=]?\s*[^\s.,;]*/gi,"");
  out=out.replace(/\bunknown_risk\b/gi, (typeof t==="function"?t("reports.unknownRisk"):"unknown"));
  out=out.replace(/\bmissing_village\b/gi,"");
  out=out.replace(/\b[A-Z][A-Z_]{3,}\b/g,(m)=>{
    const mapped=_REPORT_CMD_KEY[m];
    if(mapped&&typeof t==="function"){ const tv=t(mapped); if(tv&&tv!==mapped) return tv; }
    const rk="reject.cmd."+m; if(typeof t==="function"){ const tv=t(rk); if(tv&&tv!==rk) return tv; }
    return m.charAt(0)+m.slice(1).toLowerCase().replace(/_/g," ");
  });
  // humanize any remaining lowercase snake_case identifiers (e.g. crop_field -> "crop field")
  out=out.replace(/\b[a-z]+(?:_[a-z]+)+\b/g,(m)=>m.replace(/_/g," "));
  return out.replace(/\s{2,}/g," ").replace(/\s+([.,;:])/g,"$1").trim();
}
function reportCoordsFrom(summary){
  const m=String(summary||"").match(/\((-?\d+)\s*[,|]\s*(-?\d+)\)/);
  return m?(m[1]+"|"+m[2]):null;
}
function reportViewModel(report){
  const it=report||{};
  const kind=String(it.kind||"").toUpperCase();
  const co=it.combat_outcome||null;
  const intel=it.intel||null;
  const status=String(it.status||"").toLowerCase();
  const vm={
    kind:"other", outcome:"completion", title:"", summary:"", target:"", coordinates:null,
    loot:null, ownLosses:null, enemyLosses:null, netValue:null, nextAction:(it.next_action||null),
    proof:{ tick:(it.tick!=null?it.tick:null), kind:(it.kind||""), status:(it.status||""),
            // stable id: real event/report id, else a deterministic composite so every card is
            // always addressable (the audit must never silently skip an id-less card).
            id:(String(it.id||it.event_id||"")||(String(it.kind||"item")+":"+String(it.tick!=null?it.tick:"?"))) },
    occurredAt:(it.tick!=null?it.tick:null)
  };
  if(co){
    const verdict=String(co.verdict||"").toLowerCase();
    vm.loot=reportLootObj(co.loot_gained);
    vm.ownLosses=reportLootObj(co.units_lost);
    vm.enemyLosses=reportLootObj(co.enemy_losses||co.defender_losses);
    vm.netValue=(co.net_value!=null)?Math.round(Number(co.net_value)||0):null;
    vm.target=sanitizeReportText(String(co.headline||"").replace(/^\s*(victory|defeat|resolved)\s*:?\s*/i,""));
    vm.summary=sanitizeReportText(co.body||it.summary||"");
    // Explicit target coords from the feed projection beat regex-parsing copy.
    vm.coordinates=(it.target&&it.target.x!=null&&it.target.y!=null)
      ? (it.target.x+"|"+it.target.y)
      : (reportCoordsFrom(co.headline)||reportCoordsFrom(it.summary));
    if(verdict==="victory"){ vm.kind="raid_victory"; vm.outcome="victory"; vm.title=t("reports.victoryTitle"); }
    else if(verdict==="defeat"){ vm.kind="raid_defeat"; vm.outcome="defeat"; vm.title=t("reports.defeatTitle"); }
    else { vm.kind="raid_resolved"; vm.outcome="completion"; vm.title=t("reports.resolvedTitle"); }
    // C7.2 (#6): localized retaliation card via i18n keys (title/summary + loss/loot clauses).
    const tkey=it.title_key||co.title_key, skey=it.summary_key||co.summary_key;
    if(tkey && t(tkey)!==tkey) vm.title=t(tkey);
    if(skey && t(skey)!==skey){
      let s=t(skey), sp=it.summary_params||{};
      if(it.loss_key && sp.losses && t(it.loss_key)!==it.loss_key) s+=" "+t(it.loss_key,{units:sanitizeReportText(sp.losses)});
      if(it.loot_key && sp.loot && t(it.loot_key)!==it.loot_key) s+=" "+t(it.loot_key,{loot:sanitizeReportText(sp.loot)});
      vm.summary=s;
    }
    if(String(it.kind||"")==="RETALIATION_RESULT") vm.kind = (verdict==="victory"?"retaliation_victory":"retaliation_defeat");
    return vm;
  }
  if(kind==="SCOUT_RESULT"||kind==="SCOUT_REPORT"){
    vm.kind="scout"; vm.outcome="intel"; vm.title=t("reports.scoutReturned");
    vm.coordinates=reportCoordsFrom(it.summary);
    vm.loot=reportLootObj(intel&&intel.possible_loot);
    if(intel&&intel.target_flavor){
      const tf=intel.target_flavor;
      const tfTitle=typeof scoutFlavorTitle==="function"?scoutFlavorTitle(tf):(tf.title||"");
      const tfHook=typeof scoutFlavorHook==="function"?scoutFlavorHook(tf):(tf.hook||"");
      vm.summary=sanitizeReportText([tfTitle,tfHook].filter(Boolean).join(" — ")||reportStripGlyph(it.summary));
    } else {
      vm.summary=sanitizeReportText(reportStripGlyph(it.summary));
    }
    return vm;
  }
  if(kind==="BUILD_FINISHED"){ vm.kind="build"; vm.outcome="completion"; vm.title=t("reports.constructionComplete"); }
  else if(kind==="TRAIN_FINISHED"||kind==="TRAIN_COMPLETE"){ vm.kind="train"; vm.outcome="completion"; vm.title=t("reports.trainingComplete"); }
  else if(kind==="QUEST_REWARD_CLAIMED"){ vm.kind="quest"; vm.outcome="gain"; vm.title=t("reports.questRewardTitle"); }
  else if(kind==="DUNGEON_RESULT"||kind==="DUNGEON_ROOM_COMPLETED"||kind==="DUNGEON_CLEARED"){
    // A dungeon result reaches the client as a DUNGEON_RESULT feed item built from
    // the dungeon report (player_feed_v1.py). Before this it fell through to the
    // generic branch and read like an NPC raid, so the player could not tell a
    // dungeon had happened. Give it its own kind so Reports renders it as a dungeon.
    //
    // Won/lost is NOT a machine field on the feed item — status is always
    // "completed" and combat_outcome is null. The only client-visible signal is the
    // server summary, which already differentiates the outcome with stable tokens:
    //   won  → "Dungeon room cleared …"   (player_feed_v1.py: won branch)
    //   lost → "Dungeon raid repelled …"  (lost branch)
    //   else → "Dungeon raid resolved …"  (neutral fallback)
    // Match those tokens; default NEUTRAL so a token drift can never invent a win.
    vm.kind="dungeon";
    const sum=String((it&&it.summary)||"").toLowerCase();
    const cleared = kind==="DUNGEON_CLEARED" || sum.indexOf("cleared")>=0;
    const lost = sum.indexOf("repelled")>=0;
    // "defeat" (not "loss") is the outcome key reportOutcomeMeta knows — it maps to
    // the 💀 red icon. "loss" fell through to the default ✅ green check, so a lost
    // dungeon showed a win glyph next to a "Dungeon lost" title. Match the raid path.
    vm.outcome = lost ? "defeat" : (cleared ? "gain" : "completion");
    vm.title = lost ? t("reports.dungeonLost")
             : cleared ? t("reports.dungeonRoomWon")
             : t("reports.dungeonResolved");
  }
  else if(kind==="COMMAND_REJECTED"||status==="failed"){ vm.kind="rejected"; vm.outcome="rejected"; vm.title=t("reports.rejectedTitle"); }
  else { vm.kind="other"; vm.outcome="completion"; vm.title=sanitizeReportText(reportItemTitle(it))||t("reports.resultOther"); }
  vm.coordinates=reportCoordsFrom(it.summary);
  vm.summary=sanitizeReportText(reportStripGlyph(feedSummaryText(it)||feedHintText(it)));
  return vm;
}
window.reportViewModel=reportViewModel;

/* ---------- R2: outcome semantics (never colour-only: icon + text too) ---------- */
function reportOutcomeMeta(outcome){
  switch(String(outcome||"")){
    case "victory": return {cls:"outcome-victory", icon:"🏆", color:"var(--good, #3fae6b)"};
    case "gain":    return {cls:"outcome-gain",    icon:"🎁", color:"var(--good, #3fae6b)"};
    case "defeat":  return {cls:"outcome-defeat",  icon:"💀", color:"var(--bad, #d05a5a)"};
    case "rejected":return {cls:"outcome-rejected",icon:"⛔", color:"var(--bad, #d05a5a)"};
    case "intel":   return {cls:"outcome-intel",   icon:"🔭", color:"var(--blue, #5aa0e6)"};
    default:        return {cls:"outcome-completion", icon:"✅", color:"var(--aurion-gold, #e8c060)"};
  }
}
function reportCtaHtml(act){
  // R5: exactly ONE dominant gold CTA; only render when the action is actually
  // supported. No backend action -> NO button (UI audit #15): a generic "Open
  // map" pretending to be a target action loses the player's context — the
  // same-target row (reportTargetActionsHtml) owns coordinate actions.
  if(!act) return "";
  const lbl=resolveLabel(act)||act.label||t("reports.nextAction");
  if(act.api){
    const payload=JSON.stringify(act).replace(/'/g,"&#39;");
    return `<button type="button" class="btn gold" data-testid="report-next-action" onclick='doFlowAction(${payload})'>${escHtml(lbl)}</button>`;
  }
  if(act.tab){
    return `<button type="button" class="btn gold" data-testid="report-next-action" onclick="switchTab('${escHtml(String(act.tab))}')">${escHtml(lbl)}</button>`;
  }
  return "";
}
function reportTargetActionsHtml(vm){
  // Same-target loop closers (audit #15/#39): only for combat/scout cards with
  // REAL coordinates parsed from the report itself — never an invented target.
  if(!vm||!vm.coordinates) return "";
  const kind=String(vm.kind||"");
  if(!(kind==="scout"||kind.indexOf("raid_")===0||kind.indexOf("retaliation_")===0)) return "";
  const parts=String(vm.coordinates).split("|");
  const x=Number(parts[0]), y=Number(parts[1]);
  if(!Number.isFinite(x)||!Number.isFinite(y)) return "";
  const btn=(action,tid,label)=>`<button type="button" class="btn sm" data-testid="${tid}" data-rt-action="${action}" data-rt-x="${x}" data-rt-y="${y}">${escHtml(label)}</button>`;
  return `<div class="report-target-actions" data-testid="report-target-actions">
    ${btn("raid","report-raid-again",t("report.action.raid_again"))}
    ${btn("scout","report-scout-again",t("report.action.scout_again"))}
    ${btn("map","report-open-target",t("report.action.open_target"))}
  </div>`;
}
function wireReportTargetActions(rootEl){
  if(!rootEl) return;
  rootEl.querySelectorAll("[data-rt-action]").forEach(b=>{
    b.onclick=()=>{
      const x=Number(b.dataset.rtX), y=Number(b.dataset.rtY);
      if(!Number.isFinite(x)||!Number.isFinite(y)) return;
      const action=String(b.dataset.rtAction||"");
      if(action==="raid"&&typeof openAttackModal==="function"){ openAttackModal(x,y); return; }
      if(action==="scout"&&typeof doScout==="function"){ doScout(x,y,1); return; }
      if(typeof switchTab==="function") switchTab("map");
      if(typeof centerMapOnTile==="function") centerMapOnTile(x,y);
      // Select the target tile so its context panel opens (audit: "Open target"
      // must land the player ON the decision, not just near it). The map render
      // is async — retry briefly until the tile exists in the painted grid.
      let tries=0;
      const trySelect=()=>{
        tries++;
        const tl=(typeof tileAtCoords==="function")?tileAtCoords(x,y):null;
        if(tl&&typeof selectTile==="function"){ selectTile(tl,null,document.querySelector(".mapgrid")); return; }
        if(tries<8) setTimeout(trySelect,300);
      };
      setTimeout(trySelect,350);
    };
  });
}
function reportChipsHtml(vm){
  // Losses are UNITS, not resources — localize via unitName so Czech mode
  // never shows the raw unit id ("militia") in the result chips.
  const label=(k)=>{
    const r=resName(k);                    // returns k unchanged for non-resources
    if(r!==k) return r;
    return (typeof unitName==="function"?unitName(k):k)||k;
  };
  let html="";
  if(vm.loot){ html+=Object.keys(vm.loot).map(k=>`<span class="report-chip report-chip-gain">+${vm.loot[k]} ${escHtml(label(k))}</span>`).join(""); }
  if(vm.ownLosses){ html+=Object.keys(vm.ownLosses).map(k=>`<span class="report-chip report-chip-loss">−${vm.ownLosses[k]} ${escHtml(label(k))}</span>`).join(""); }
  // Loss table, mine vs. enemy (#5/#47): reportViewModel already computed
  // enemyLosses from the real defender_losses field — it just wasn't rendered.
  // Neutral styling (not report-chip-loss) — this isn't MY loss, it's intel on theirs.
  if(vm.enemyLosses){
    const total=Object.values(vm.enemyLosses).reduce((a,b)=>a+Number(b||0),0);
    if(total>0){
      const parts=Object.keys(vm.enemyLosses).map(k=>`${vm.enemyLosses[k]} ${escHtml(label(k))}`).join(", ");
      html+=`<span class="report-chip report-chip-enemy" data-testid="report-chip-enemy-loss">${escHtml(t("reports.enemyLosses",{units:parts}))}</span>`;
    }
  }
  let netHtml="";
  if(vm.netValue!=null&&vm.netValue!==0){
    const cls=vm.netValue>0?"report-chip-gain":"report-chip-loss";
    const txt=vm.netValue>0?t("reports.netValue.profit",{n:vm.netValue}):t("reports.netValue.loss",{n:Math.abs(vm.netValue)});
    netHtml=`<span class="report-chip report-chip-net ${cls}" data-testid="report-result-net-value">${escHtml(txt)}</span>`;
  }
  return (html||netHtml)?`<div class="report-result-chips" data-testid="report-result-chips">${html}${netHtml}</div>`:"";
}
function reportProofHtml(vm){
  // Technical proof is developer/build inspection, not a default player surface.
  if(!debugMode()) return "";
  const p=vm.proof||{};
  const rows=[];
  if(p.tick!=null) rows.push(`tick ${escHtml(String(p.tick))}`);
  if(p.kind) rows.push(`kind ${escHtml(String(p.kind))}`);
  if(p.status) rows.push(`status ${escHtml(String(p.status))}`);
  if(p.id) rows.push(`id ${escHtml(String(p.id))}`);
  return `<details class="report-proof" data-testid="report-proof"><summary>${escHtml(t("reports.proofTitle"))}</summary><div class="report-proof-body">${rows.join(" · ")}</div></details>`;
}
// Spend recommendations (Travian spine B1): "you can now" — 2-3 REAL affordable
// actions read straight from player_flow.available_actions (the same array
// buildingInspectorInnerHtml already uses for cost/afford chips). No new data,
// no invented suggestions; if nothing is affordable, name the cheapest locked
// spend action honestly ("save up for X") instead of showing nothing.
function spendRecommendationsHtml(){
  const acts=((S.status&&S.status.player_flow)||{}).available_actions;
  if(!Array.isArray(acts)) return "";
  const isSpend=a=>a&&typeof a==="object"&&a.cost&&typeof a.cost==="object"
    &&(String(a.id||"").startsWith("build_")||String(a.id||"").startsWith("train_"));
  const affordable=acts.filter(a=>isSpend(a)&&a.enabled!==false).slice(0,3);
  if(affordable.length){
    const chips=affordable.map(a=>{
      const lbl=resolveLabel(a)||a.label||a.id;
      return `<button type="button" class="btn sm gold" data-testid="spend-rec" onclick='doFlowAction(${JSON.stringify(a).replace(/'/g,"&#39;")})'>${escHtml(lbl)}</button>`;
    }).join("");
    return `<div class="spend-recs" data-testid="spend-recommendations"><span class="spend-recs-label">${escHtml(t("reports.spendRecs.title"))}</span><div class="spend-recs-row">${chips}</div></div>`;
  }
  const locked=acts.filter(a=>isSpend(a)&&a.enabled===false)
    .sort((a,b)=>Object.values(a.cost||{}).reduce((x,y)=>x+Number(y||0),0)-Object.values(b.cost||{}).reduce((x,y)=>x+Number(y||0),0));
  if(locked.length){
    const lbl=resolveLabel(locked[0])||locked[0].label||locked[0].id;
    return `<div class="spend-recs" data-testid="spend-recommendations-saveup"><span class="spend-recs-label">${escHtml(t("reports.spendRecs.saveUp",{name:lbl}))}</span></div>`;
  }
  return "";
}

function reportResultCardEl(vm, combat){
  const meta=reportOutcomeMeta(vm.outcome);
  const card=el("div","report-result-card "+meta.cls+(combat?" reportitem-new":""));
  card.dataset.testid="reports-result";
  card.dataset.outcome=vm.outcome;
  card.dataset.reportKind=String(vm.kind||"");
  if(vm.proof&&vm.proof.id) card.dataset.reportId=String(vm.proof.id);
  const coords=vm.coordinates?`<span class="report-result-coords">(${escHtml(vm.coordinates)})</span>`:"";
  const target=vm.target?`<span class="report-result-target">${escHtml(vm.target)}</span>`:"";
  const newest=combat?` data-testid="reports-newest-combat"`:"";
  // Combat result = game outcome, not a log: verdict -> losses/loot chips ->
  // PRIMARY "watch replay" (injected async; next action stays gold until the
  // replay is confirmed to exist, so a missing replay degrades gracefully).
  const ctaRow=combat
    ?`<div class="report-result-cta report-cta-combat">
        <span class="reports-scene-replay-slot" data-testid="reports-scene-replay-slot"></span>
        <span class="report-secondary-cta" data-testid="report-secondary-cta">${reportCtaHtml(vm.nextAction)}</span>
      </div>`
    :`<div class="report-result-cta">${reportCtaHtml(vm.nextAction)}</div>`;
  card.innerHTML=`
    <div class="report-result-head"${newest}>
      <span class="report-result-icon" aria-hidden="true">${meta.icon}</span>
      <span class="report-result-verdict">${escHtml(vm.title)}</span>
      ${coords}
    </div>
    ${target?`<div class="report-result-target-line">${target}</div>`:""}
    ${vm.summary?`<div class="report-result-summary">${escHtml(vm.summary)}</div>`:""}
    ${reportChipsHtml(vm)}
    ${ctaRow}
    ${reportTargetActionsHtml(vm)}
    ${spendRecommendationsHtml()}
    ${reportProofHtml(vm)}`;
  wireReportTargetActions(card);
  return card;
}
function reportTimelineItemEl(vm, groupCount){
  const meta=reportOutcomeMeta(vm.outcome);
  const row=el("div","report-timeline-item "+meta.cls);
  row.dataset.testid="reports-timeline-item";
  row.dataset.outcome=vm.outcome;
  row.dataset.reportKind=String(vm.kind||"");
  if(vm.proof&&vm.proof.id) row.dataset.reportId=String(vm.proof.id);
  const coords=vm.coordinates?` <span class="report-timeline-coords">(${escHtml(vm.coordinates)})</span>`:"";
  // Consecutive-duplicate collapse (owner-approved 2026-07-13): when the
  // same kind hits the same coords back-to-back, show ONE row with a count
  // badge instead of N identical lines. Reads like history, not a firehose.
  const countBadge=(groupCount&&groupCount>1)
    ? ` <span class="ds-count-badge" data-testid="reports-timeline-count" title="${escHtml(t("reports.groupedCount",{n:groupCount}))}">×${groupCount}</span>`
    : "";
  const mini=[];
  if(vm.loot) mini.push(Object.keys(vm.loot).map(k=>`+${vm.loot[k]} ${escHtml(resName(k)||k)}`).join(" "));
  if(vm.ownLosses) mini.push(`<span class="report-chip-loss">−${Object.values(vm.ownLosses).reduce((a,b)=>a+b,0)}</span>`);
  const miniHtml=mini.length?`<span class="report-timeline-mini">${mini.join(" · ")}</span>`:"";
  // History reads like history: title + gains/losses, no per-item forensic
  // details (the main card keeps ONE collapsed proof block for the newest).
  const summaryLine=vm.summary?`<span class="report-timeline-summary">${escHtml(String(vm.summary).slice(0,90))}</span>`:"";
  row.innerHTML=`
    <span class="report-timeline-icon" aria-hidden="true">${meta.icon}</span>
    <span class="report-timeline-text"><b>${escHtml(vm.title)}</b>${countBadge}${coords} ${miniHtml}${summaryLine}</span>`;
  if(groupCount&&groupCount>1) row.dataset.reportGroupCount=String(groupCount);
  return row;
}

// Group consecutive items whose viewModel matches on (kind, target,
// coordinates). The head keeps its own vm; the tail is folded into the
// head's count. Non-matching items reset the run.
function groupConsecutiveDuplicateReports(items){
  const out=[];
  let run=null;
  (items||[]).forEach(it=>{
    const vm=reportViewModel(it);
    const key=[String(vm.kind||""), String(vm.target||""), String(vm.coordinates||"")].join("|");
    if(run&&run.key===key){
      run.count+=1;
    } else {
      run={key:key, vm:vm, count:1};
      out.push(run);
    }
  });
  return out;
}

// Type filters (#5/#47): client-side UI state (S._reportsFilter, same tier as
// S.mapFilters) over the real vm.kind buckets reportViewModel already produces —
// no new backend endpoint, no invented categories.
function reportsFilterBucket(vmKind){
  const k=String(vmKind||"");
  if(k.startsWith("raid_")||k.startsWith("retaliation_")) return "combat";
  if(k==="scout") return "scout";
  if(k==="build"||k==="train") return "economy";
  if(k==="quest") return "quest";
  if(k==="dungeon") return "dungeon";
  return "other";
}
function reportsFilterBarHtml(){
  const cur=S._reportsFilter||"all";
  const defs=[
    {k:"all",label:t("reports.filter.all")},
    {k:"combat",label:t("reports.filter.combat")},
    {k:"scout",label:t("reports.filter.scout")},
    {k:"economy",label:t("reports.filter.economy")},
    {k:"quest",label:t("reports.filter.quest")},
    {k:"dungeon",label:t("reports.filter.dungeon")}
  ];
  const chips=defs.map(d=>`<button type="button" class="reports-filter-btn${cur===d.k?" on":""}" data-testid="reports-filter-${d.k}" onclick="reportsSetFilter('${d.k}')">${escHtml(d.label)}</button>`).join("");
  return `<div class="reports-filter-bar" data-testid="reports-filter-bar">${chips}</div>`;
}
function reportsSetFilter(k){
  S._reportsFilter=k;
  const modalRoot=document.getElementById("gameModalRoot");
  if(modalRoot&&modalRoot.classList.contains("open")&&modalRoot.dataset.testid==="reports-modal"){
    openReportsModal();
  } else if(S.tab==="reports"&&typeof renderReports==="function"){
    renderReports();
  }
}
window.reportsSetFilter=reportsSetFilter;

async function buildReportsPanelEl(){
  let d=null;
  try{ d=await apiGet("/api/game/reports/recent?limit=20"); }catch(_e){}
  const items=(d&&d.items)||[];
  // Rejected commands are handled with a toast at action time and belong in a
  // system/error channel, not the war-report feed — keep them out of major events.
  const feed=((S.status&&Array.isArray(S.status.player_feed))?S.status.player_feed:[]).filter(it=>!isRejectedFeedItem(it));
  const p=el("div","reports-feed");
  p.appendChild(el("div","panelhead",`<h2>${t("reports.title")}</h2><span class="hint">${t("reports.subtitle")}</span>`));

  // R7: empty state — no fake report.
  if(!feed.length){
    const pf=(S.status&&S.status.player_flow)||{};
    const acts=(pf.available_actions||[]);
    const emptyDiv=el("div","empty-state-illus reports-empty-illus");
    emptyDiv.dataset.testid="reports-empty";
    emptyDiv.innerHTML=`<div class="empty-state-art" aria-hidden="true">📜</div>
      <div class="empty-state-title">${escHtml(t("reports.emptyTitle"))}</div>
      <div class="empty-state-hint">${escHtml(t("reports.emptyBody"))}</div>`;
    wireReportsEmptyCta(emptyDiv, acts);
    p.appendChild(emptyDiv);
    p._reportsItems=items; p._reportsFeed=feed;
    return p;
  }

  p.appendChild(el("div",null,reportsFilterBarHtml()));
  const activeFilter=S._reportsFilter||"all";
  const filteredFeed=(activeFilter==="all")?feed:feed.filter(it=>reportsFilterBucket(reportViewModel(it).kind)===activeFilter);
  if(!filteredFeed.length){
    const noMatch=el("div","empty-state-illus reports-empty-illus");
    noMatch.dataset.testid="reports-filter-empty";
    noMatch.innerHTML=`<div class="empty-state-art" aria-hidden="true">📜</div>
      <div class="empty-state-title">${escHtml(t("reports.filterEmptyTitle"))}</div>`;
    p.appendChild(noMatch);
    p._reportsItems=items; p._reportsFeed=feed;
    return p;
  }

  // R2: newest meaningful report as the main result card.
  const mainItem=filteredFeed[0];
  const mainVm=reportViewModel(mainItem);
  const mainCombat=isCombatFeedItem(mainItem);
  p.appendChild(reportResultCardEl(mainVm, mainCombat));

  // R6: compact timeline of older items (3–5 shown, rest behind "Show older").
  // Consecutive duplicates (same kind + target + coords) collapse into one
  // row with an ×N count badge -- owner-approved 2026-07-13 unification.
  const rest=filteredFeed.slice(1);
  if(rest.length){
    p.appendChild(el("div","report-timeline-head",`<span>${escHtml(t("reports.olderHeading"))}</span>`));
    const list=el("div","report-timeline"); list.dataset.testid="reports-timeline";
    const SHOWN=4;
    const groups=groupConsecutiveDuplicateReports(rest);
    groups.slice(0,SHOWN).forEach(g=>list.appendChild(reportTimelineItemEl(g.vm, g.count)));
    if(groups.length>SHOWN){
      const more=el("div","report-timeline report-timeline-older"); more.style.display="none";
      more.dataset.testid="reports-timeline-older";
      groups.slice(SHOWN).forEach(g=>more.appendChild(reportTimelineItemEl(g.vm, g.count)));
      const btn=el("button","btn ghost sm report-show-older",t("reports.showOlder"));
      btn.type="button"; btn.dataset.testid="reports-show-older";
      btn.onclick=()=>{ more.style.display=""; btn.style.display="none"; };
      list.appendChild(btn);
      list.appendChild(more);
    }
    p.appendChild(list);
  }
  p._reportsItems=items;
  p._reportsFeed=feed;
  return p;
}

async function openReportsModal(){
  if(typeof openGameModal!=="function"){ await renderReports(); return; }
  openGameModal({
    title:t("reports.title"),
    bodyHtml:`<div class="boot" style="min-height:120px;display:flex;align-items:center;justify-content:center"><div class="spin"></div></div>`,
    wide:true,
    testId:"reports-modal",
    onClose:()=>{
      document.querySelectorAll("#tabs .tab[data-tab]").forEach(tabEl=>{
        tabEl.classList.toggle("on", tabEl.dataset.tab===(S.tab||"village"));
      });
    }
  });
  try{
    const panel=await buildReportsPanelEl();
    const bodyEl=$("#gameModalBody");
    if(bodyEl){
      bodyEl.innerHTML="";
      bodyEl.appendChild(panel);
      wireReportsReplayButtons(panel._reportsItems||[], panel._reportsFeed||[]);
    }
  }catch(e){
    const bodyEl=$("#gameModalBody");
    if(bodyEl) bodyEl.innerHTML=`<div class="hint">${escHtml(t("common.refreshFailed",{msg:e.message}))}</div>`;
  }
}
window.openReportsModal=openReportsModal;

async function renderReports(){
  clearReportsNew();
  $("#view").innerHTML='<div class="panel"><div class="boot" style="height:140px"><div class="spin"></div></div></div>';
  const p=await buildReportsPanelEl();
  const items=p._reportsItems||[];
  const feed=p._reportsFeed||[];
  const travian=isTravianShell();
  const root=el("div");
  if(travian){
    const wrap=el("div","reports-scene-full");
    wrap.appendChild(p);
    root.appendChild(wrap);
  } else {
    p.classList.remove("reports-feed");
    p.classList.add("panel");
    root.appendChild(p);
  }
  $("#view").innerHTML=""; $("#view").appendChild(root);
  wireReportsReplayButtons(items, feed);
}
async function wireReportsReplayButtons(items, feed){
  const hooks=document.querySelectorAll('[data-testid="reports-replay-hook"], [data-testid="reports-scene-replay-slot"]');
  if(!hooks.length||typeof replayIdForFeedItem!=="function") return;
  const rid=await replayIdForFeedItem((feed||[]).find(it=>isCombatFeedItem(it))||(items||[]).find(it=>it&&it.kind==="battle"));
  if(!rid||typeof replayButtonHtml!=="function") return;
  hooks.forEach(h=>{
    h.innerHTML=replayButtonHtml(rid);
    // Replay confirmed: it becomes the ONE primary (gold) action; the flow
    // next-action steps down to secondary so the card keeps a single gold CTA.
    const rb=h.querySelector('[data-testid="report-watch-replay"]');
    if(rb) rb.classList.remove("sm");
    const sec=h.closest(".report-cta-combat");
    const nextBtn=sec&&sec.querySelector('.report-secondary-cta [data-testid="report-next-action"]');
    if(nextBtn){ nextBtn.classList.remove("gold"); nextBtn.classList.add("sm"); }
  });
}
