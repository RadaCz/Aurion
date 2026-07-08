"use strict";
/* v693 — persistent build queue panel (Travian rhythm) */

function buildQueuePrimaryRecommend(){
  const pf=(S.status&&S.status.player_flow)||{};
  const actions=pf.available_actions||[];
  const build=actions.find(a=>String(a.id||"").startsWith("build_")&&a.enabled!==false)
    ||actions.find(a=>String(a.id||"").startsWith("build_"));
  return build||null;
}

function buildQueueItemLabel(it){
  const bid=it.building_id||it.building||"?";
  const lv=Math.floor(Number(it.level||it.target_level||(Number((((S.status&&S.status.village)||{}).buildings||{})[bid]||0)+1)));
  return `${bldName(bid)||bid} Lv${lv}`;
}

function renderBuildQueueDock(){
  const dock=$("#buildQueueDock");
  if(!dock) return;
  // Subsumed by the consolidated Active Orders panel — hide to avoid duplication.
  if(typeof renderActiveOrders==="function"){ dock.style.display="none"; dock.innerHTML=""; return; }
  if(typeof isTravianShell==="function"&&!isTravianShell()){
    dock.style.display="none";
    dock.innerHTML="";
    return;
  }
  dock.style.display="block";
  if(!statusHasVillage()){
    dock.innerHTML=`<div class="build-queue-card build-queue-idle" data-testid="build-queue-dock">
      <div class="build-queue-title">${escHtml(t("buildQueue.title"))}</div>
      <div class="build-queue-hint">${escHtml(t("buildQueue.noVillage"))}</div>
    </div>`;
    return;
  }
  const buildQ=((((S.status&&S.status.queues)||{}).build)||[]);
  const tick=Math.floor(Number((S.status&&S.status.tick)||0));
  const active=buildQ[0];
  if(active){
    const label=buildQueueItemLabel(active);
    const eta=Math.floor(Number(active.eta_tick||active.finish_tick||active.done_tick||0));
    const remain=eta>tick?eta-tick:Math.floor(Number(active.ticks_left||active.remaining||0));
    dock.innerHTML=`<div class="build-queue-card build-queue-active" data-testid="build-queue-dock">
      <div class="build-queue-title">${escHtml(t("buildQueue.building"))}</div>
      <div class="build-queue-main"><b>${escHtml(label)}</b></div>
      <div class="build-queue-meta">
        <span>${escHtml(t("buildQueue.remain",{n:remain}))}</span>
        ${eta?`<span> · ${escHtml(t("buildQueue.doneAt",{n:eta}))}</span>`:""}
      </div>
      ${buildQ.length>1?`<div class="build-queue-more">${escHtml(t("buildQueue.more",{n:buildQ.length-1}))}</div>`:""}
    </div>`;
    return;
  }
  dock.innerHTML=`<div class="build-queue-card build-queue-idle" data-testid="build-queue-dock">
    <div class="build-queue-title">${escHtml(t("buildQueue.title"))}</div>
    <div class="build-queue-hint">${escHtml(buildQueueIdleHint())}</div>
  </div>`;
}

function buildQueueIdleHint(){
  const pf=(S.status&&S.status.player_flow)||{};
  const actions=pf.available_actions||[];
  const quickBuild=actions.some(a=>a&&typeof actionUsesQuickBuild==="function"&&actionUsesQuickBuild(a));
  if(quickBuild&&typeof hasActiveBuildQueue==="function"&&!hasActiveBuildQueue()){
    return t("buildQueue.instantHint");
  }
  return t("buildQueue.idle");
}

window.renderBuildQueueDock=renderBuildQueueDock;
