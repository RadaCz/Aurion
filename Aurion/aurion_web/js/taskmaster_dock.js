"use strict";
/* v709 — taskmaster: one gold CTA + player action stack */

function taskmasterPrimaryAction(){
  if(typeof flowPrimaryAction==="function") return flowPrimaryAction();
  const pf=(S.status&&S.status.player_flow)||{};
  const actions=pf.available_actions||[];
  return actions.find(a=>a.primary||a.recommended)||actions.find(a=>a.enabled!==false)||actions[0]||null;
}

function taskmasterEffectivePrimary(primary, claimAct){
  if(primary&&primary.enabled!==false&&primary.api) return primary;
  if(claimAct&&claimAct.enabled!==false) return claimAct;
  return primary||claimAct||null;
}

function taskmasterShouldShowClaimSecondary(effective, claimAct){
  // Optional reward stays reachable as a small link whenever it is not the
  // main CTA itself (UI audit: reward below the strategic action, never above).
  if(!claimAct||claimAct.enabled===false||!effective) return false;
  return claimAct.id!==effective.id;
}

function taskmasterClaimLinkHtml(claimAct){
  if(!claimAct||claimAct.enabled===false) return "";
  // Round 6 KROK 1 (per-quest, owner correction 2026-07-14): hide only if the
  // TARGET quest was locally claimed. Coarse "any recent claim" hid legitimate
  // claim buttons for other quests.
  const targetId = claimAct.payload && claimAct.payload.quest_id;
  if(targetId && typeof isQuestClaimedLocally==="function" && isQuestClaimedLocally(targetId)) return "";
  const cp=JSON.stringify(claimAct).replace(/'/g,"&#39;");
  // Mark locally BEFORE dispatch so the visual hide fires even if doFlowAction
  // takes the S.busy early-return path or an interceptor swallows it.
  const markCall = targetId ? `markQuestClaimedLocally(${JSON.stringify(String(targetId))});` : '';
  return `<button type="button" class="task-claim-link" data-testid="taskmaster-claim-link" onclick='${markCall}doFlowAction(${cp})'>${escHtml(resolveLabel(claimAct)||t("quests.claimReward"))}</button>`;
}

function taskmasterRewardHtml(rw){
  if(!rw||typeof rw!=="object") return "";
  const ic={wood:"🪵",clay:"🧱",iron:"⛏",food:"🌾",crop:"🌾"};
  return Object.keys(rw).filter(k=>Number(rw[k])>0).map(k=>{
    return `<span class="task-reward-chip">${ic[k]||""}+${Number(rw[k])} ${escHtml(resName(k)||k)}</span>`;
  }).join("");
}

function taskmasterActionStackHtml(primary){
  if(typeof playerActionStackHtml==="function") return playerActionStackHtml(primary);
  return "";
}

function renderTaskmasterDock(){
  const dock=$("#taskmasterDock");
  if(!dock) return;
  if(typeof isTravianShell==="function"&&!isTravianShell()){
    dock.style.display="none";
    dock.innerHTML="";
    return;
  }
  if(typeof hasBlockingOverlay==="function"&&hasBlockingOverlay()){
    dock.style.display="none";
    dock.innerHTML="";
    return;
  }
  dock.style.display="block";
  const pf=(S.status&&S.status.player_flow)||{};
  const qr=pf.quest_rail||(S.status&&S.status.quest_rail)||{};
  const goal=pf.current_goal||{};
  const primary=taskmasterPrimaryAction();
  const claimAct=(pf.available_actions||[]).find(a=>a&&a.id==="claim_reward"&&a.enabled!==false);
  const effective=taskmasterEffectivePrimary(primary, claimAct);

  if(!statusHasVillage()){
    dock.innerHTML=`<div class="task-card" data-testid="taskmaster-card">
      <div class="task-kicker">${escHtml(t("taskmaster.kickerStart"))}</div>
      <div class="task-title">${escHtml(t("village.startTitle"))}</div>
      <div class="task-why">${escHtml(t("village.startLead"))}</div>
      <button type="button" class="btn gold" data-testid="taskmaster-cta" onclick="restartSessionFromUi()">${escHtml(t("common.startVillage"))}</button>
    </div>`;
    return;
  }

  const effectiveLabel=effective&&(resolveLabel(effective)||effective.label||"");
  const title=effectiveLabel||goal.label||goal.title||resolveLabel(qr)||t("taskmaster.defaultTitle");
  const showClaimLink=taskmasterShouldShowClaimSecondary(effective, claimAct);
  // #4b: a defense interrupt (defend_*) is NOT the quest — hide the quest's pending reward chip so the
  // patrol CTA doesn't read as "patrol grants +50 wood" (goal != reward). The reward returns once the
  // strike is handled and the quest CTA is primary again.
  const isDefenseInterrupt=effective&&String(effective.id||"").startsWith("defend_");
  const rewardSource=isDefenseInterrupt?{}:((showClaimLink&&claimAct)?((qr.claimable||[])[0]||{}).reward:qr.reward||{});
  const rewards=taskmasterRewardHtml(rewardSource);
  const claimLinkHtml=showClaimLink?taskmasterClaimLinkHtml(claimAct):"";
  const stackHtml=taskmasterActionStackHtml(effective);

  let btnHtml="";
  if(effective&&effective.enabled!==false&&effective.api){
    const payload=JSON.stringify(effective).replace(/'/g,"&#39;");
    btnHtml=`<button type="button" class="btn gold" data-testid="taskmaster-cta" onclick='doFlowAction(${payload})'>${escHtml(resolveLabel(effective)||effective.label||t("taskmaster.doIt"))}</button>`;
  } else if(effective){
    const reason=effective.disabled_reason||effective.reason||t("taskmaster.wait");
    btnHtml=`<button type="button" class="btn btn-locked" disabled data-testid="taskmaster-cta-disabled">${escHtml(reason)}</button>`;
  } else {
    btnHtml=`<button type="button" class="btn btn-locked" disabled>${escHtml(t("taskmaster.wait"))}</button>`;
  }

  const cardCls="task-card"+(effective&&effective.id==="claim_reward"?" task-card-claim":"");
  dock.innerHTML=`<div class="${cardCls}" data-testid="taskmaster-card">
    <div class="task-kicker">${escHtml(t("taskmaster.kicker"))}</div>
    <div class="task-title task-line-title">${escHtml(title)}</div>
    <div class="task-detail-collapsible">
      ${stackHtml}
      ${rewards||claimLinkHtml?`<div class="task-reward-row">${rewards}${claimLinkHtml}</div>`:""}
    </div>
    <div class="task-actions">${btnHtml}</div>
    <button type="button" class="btn sm ghost-secondary task-all-quests task-detail-collapsible" data-testid="taskmaster-all-quests" onclick="openQuestsModal()">${escHtml(t("taskmaster.allQuests"))}</button>
    <button type="button" class="task-expand-toggle" data-testid="taskmaster-expand" aria-label="Detail" onclick="var c=this.closest('.task-card'); if(c){c.classList.toggle('tm-expanded');this.classList.toggle('on');}">&#8942;</button>
  </div>`;
}

window.renderTaskmasterDock=renderTaskmasterDock;
window.taskmasterShouldShowClaimSecondary=taskmasterShouldShowClaimSecondary;
