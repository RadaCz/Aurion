"use strict";
/* Immersion v5 — floating next-action chip (Travian shell) */

function resolveNextActionChip(){
  const pf=(S.status&&S.status.player_flow)||{};
  // Guard test_post_combat_reports_contract_v1::test_next_action_chip_claim_before_reports
  // asserts the literal `id==="claim_reward"` appears BEFORE the `tab:"reports"`
  // branch — keep the check inline so that structural assertion holds.
  const claimAct=(pf.available_actions||[]).find(a=>{
    if(!(a && a.id==="claim_reward" && a.enabled!==false)) return false;
    // Round 6 KROK 1 (per-quest, owner correction 2026-07-14): server still
    // reports claim_reward as available until its tick applies CLAIM_REWARD;
    // hide the chip only if THIS quest_id was locally claimed.
    const qid=a.payload && a.payload.quest_id;
    if(qid && typeof isQuestClaimedLocally==="function" && isQuestClaimedLocally(qid)) return false;
    return true;
  });
  if(claimAct){
    return {
      kind:"flow",
      icon:"🎁",
      label:resolveLabel(claimAct)||t("quests.claimReward"),
      sub:t("flow.chipTapGo"),
      action:claimAct
    };
  }
  if(typeof defenseIncoming==="function"&&defenseIncoming()&&S.defense){
    return {
      kind:"defense",
      icon:"⚠️",
      label:t("defense.chipLabel"),
      sub:t("defense.chipSub",{eta:Number(S.defense.eta_ticks||0)}),
    };
  }
  const claim=(S.status&&S.status.claim_suggestion)||null;
  if(claim&&claim.x!=null&&claim.y!=null){
    return {
      kind:"claim",
      icon:"🏴",
      label:t("map.claimBtn"),
      sub:formatMapCoords(claim.x,claim.y),
      claim
    };
  }
  let reportsNew=false;
  try{ reportsNew=sessionStorage.getItem("aurion.reports_new")==="1"; }catch(_e){}
  let replayWatched=false;
  try{ replayWatched=sessionStorage.getItem("aurion.vs.replay_watched")==="1"; }catch(_e){}
  if(reportsNew&&replayWatched&&S.tab!=="reports"){
    return {kind:"tab", icon:"📜", label:t("reports.viewBattleReport"), sub:t("reports.postCombatChipHint"), tab:"reports"};
  }
  const ds=(S.status&&S.status.dungeon_suggestion)||null;
  if(ds&&ds.x!=null&&ds.y!=null){
    return {
      kind:"dungeon",
      icon:"🗝️",
      label:t("flow.dungeon_enter",{x:ds.x,y:ds.y}),
      sub:t("flow.chipTapGo"),
      ds
    };
  }
  // Phase E gate: alliance/season chips hidden under VS1.
  const ss=(S.status&&S.status.alliance_season_surface)||{};
  const join=ss.alliance_join;
  const _allianceHidden=(typeof vsUiHidden==="function")&&(vsUiHidden("alliance")||vsUiHidden("alliance_season_surface"));
  if(join&&!_allianceHidden){
    return {
      kind:"alliance_join",
      icon:"🤝",
      label:resolveLabel(join)||t("alliance.joinBtn"),
      sub:t("flow.chipTapGo"),
      join
    };
  }
  const craft=(S.status&&S.status.craft_suggestion)||null;
  const sal=(S.status&&S.status.salvage_suggestion)||null;
  if(craft){
    return {kind:"gear", icon:"⚒️", label:resolveLabel(craft)||t("army.craftHint"), sub:t("flow.chipCraftHint"), gearKind:"craft"};
  }
  if(sal){
    return {kind:"gear", icon:"🔧", label:resolveLabel(sal)||t("army.salvageHint"), sub:t("flow.chipSalvageHint"), gearKind:"salvage"};
  }
  const primary=(typeof flowPrimaryAction==="function"?flowPrimaryAction():null)
    ||((pf.available_actions||[]).find(a=>a&&a.enabled!==false)||null);
  if(primary){
    return {
      kind:"flow",
      icon:nextActionIcon(primary),
      label:resolveLabel(primary)||t("shell.nextStep"),
      sub:nextActionSub(primary),
      action:primary
    };
  }
  const guide=((S.status&&S.status.map_guidance)||{}).recommended_target||null;
  if(guide&&guide.tile){
    const actKind=String(guide.action_kind||guide.kind||"").toLowerCase();
    const ic=actKind.includes("raid")?"⚔️":(actKind.includes("scout")?"🔭":"🎯");
    return {
      kind:"guide",
      icon:ic,
      label:resolveLabel(guide)||t("map.recommended"),
      sub:formatMapCoords(guide.tile.x,guide.tile.y),
      guide
    };
  }
  const buildQ=(((S.status&&S.status.queues)||{}).build)||[];
  const blds=((S.status&&S.status.village)||{}).buildings||{};
  if(!buildQ.length&&buildingLevel(blds,"farm")<1){
    return {kind:"build", icon:"🌾", label:t("village.build",{name:bldName("farm")}), sub:t("flow.chipBuildHint"), building:"crop_field"};
  }
  const mil=Math.floor((((S.status&&S.status.troops)||{}).militia)||0);
  if(mil>=3&&S.tab!=="map"){
    return {kind:"tab", icon:"🗺️", label:t("reports.emptyCtaMap"), sub:t("flow.chipMapHint"), tab:"map"};
  }
  return null;
}

function nextActionIcon(a){
  const id=String(a.id||a.action_type||"").toLowerCase();
  if(/scout|explore/.test(id)) return "🔭";
  if(/raid|attack|battle/.test(id)) return "⚔️";
  if(/build|upgrade|farm|warehouse/.test(id)) return "🛠️";
  if(/train|militia|army|barracks/.test(id)) return "🎖️";
  if(/expedition|hero|dungeon/.test(id)) return "🧭";
  if(a.ui_tab==="map"||a.tab==="map") return "🗺️";
  return "▶";
}

function nextActionSub(a){
  if(a.ui_tab||a.tab) return t("flow.chipTapGo");
  if(a.reason&&a.enabled===false) return resolveActionReason(a);
  return t("flow.chipTapGo");
}

function runNextActionChip(item){
  if(!item) return;
  if(item.kind==="defense"){
    if(typeof openDefenseDecision==="function") openDefenseDecision();
    return;
  }
  if(item.kind==="dungeon"){
    if(typeof dungeonSuggestionAction==="function") dungeonSuggestionAction();
    else if(typeof openDungeonHubModal==="function") openDungeonHubModal();
    return;
  }
  if(item.kind==="claim"&&item.claim){
    switchTab("map");
    setTimeout(()=>{
      const c=item.claim;
      if(typeof centerMapOnTile==="function") centerMapOnTile(Number(c.x),Number(c.y));
      if(typeof doClaimTile==="function") doClaimTile(Number(c.x),Number(c.y));
    },320);
    return;
  }
  if(item.kind==="alliance_join"){
    if(typeof openAllianceHubModal==="function") openAllianceHubModal();
    return;
  }
  if(item.kind==="gear"&&item.gearKind){
    if(typeof openGearFlowAction==="function") openGearFlowAction(item.gearKind);
    return;
  }
  if(item.kind==="flow"&&item.action){
    if(typeof interceptRaidFlowAction==="function"&&interceptRaidFlowAction(item.action)) return;
    if(item.action.ui_tab||item.action.tab){ switchTab(item.action.ui_tab||item.action.tab); return; }
    // Round 6 KROK 1 (per-quest, 2026-07-14): mark BEFORE dispatch so the
    // chip vanishes on next render even if doFlowAction takes an early return.
    if(item.action.id==="claim_reward"){
      const qid = item.action.payload && item.action.payload.quest_id;
      if(qid && typeof markQuestClaimedLocally==="function") markQuestClaimedLocally(String(qid));
    }
    doFlowAction(item.action);
    return;
  }
  if(item.kind==="guide"){
    switchTab("map");
    setTimeout(()=>{
      if(typeof centerMapOnGuide==="function") centerMapOnGuide();
    },320);
    return;
  }
  if(item.kind==="build"&&item.building){
    switchTab("village");
    setTimeout(()=>{
      if(typeof selectBuildingPlot==="function") selectBuildingPlot(item.building);
    },280);
    return;
  }
  if(item.kind==="tab"&&item.tab){ switchTab(item.tab); }
}

function hasBlockingOverlay(){
  // B7 (2026-07-26): the post-raid battle-replay modal (and the attack / dungeon-raid modals) are
  // `.combat-modal-overlay` elements at z-index:8700, above the taskmaster (z-index:25/45). While one
  // is open the guided gold CTA rendered VISIBLE but pointer-dead behind it — a real player read the
  // dead button as broken until they pressed Close. Treat any OPEN combat modal as blocking so the
  // taskmaster CTA + next-action chip stand down under it (single_primary_cta contract).
  var combatOpen = Array.prototype.some.call(
    document.querySelectorAll(".combat-modal-overlay"),
    function(el){ return el && getComputedStyle(el).display !== "none"; });
  return document.body.classList.contains("victory-active")
    || combatOpen
    || !!document.querySelector("#gameModalRoot.open")
    || !!document.querySelector(".game-modal-box.open")
    || !!document.querySelector(".map-bottom-sheet.open");
}

function shouldShowNextActionChip(){
  if(hasBlockingOverlay()) return false;
  if(typeof isTravianShell!=="function"||!isTravianShell()||!statusHasVillage()) return false;
  const pf=(S.status&&S.status.player_flow)||{};
  // UI dieta: one brain — Play Loop / taskmaster owns the primary CTA.
  // Never stack a floating chip on top when player_flow already has a next step.
  const flowPrimary=(pf.available_actions||[]).find(a=>a&&a.primary&&a.enabled!==false&&a.api);
  if(flowPrimary) return false;
  const claimAct=(pf.available_actions||[]).find(a=>a&&a.id==="claim_reward"&&a.enabled!==false);
  if(claimAct) return false;
  const tmDock=$("#taskmasterDock");
  if(tmDock&&tmDock.offsetParent!==null&&tmDock.style.display!=="none"&&tmDock.textContent.trim()) return false;
  return true;
}

function renderNextActionChip(){
  if(!shouldShowNextActionChip()){
    const old=$("#nextActionChip"); if(old) old.remove();
    return;
  }
  const item=resolveNextActionChip();
  let chip=$("#nextActionChip");
  if(!item){
    if(chip) chip.remove();
    return;
  }
  if(!chip){
    chip=el("button","next-action-chip");
    chip.id="nextActionChip";
    chip.type="button";
    chip.dataset.testid="next-action-chip";
    document.body.appendChild(chip);
  }
  chip.classList.toggle("next-action-chip-pulse", item.kind==="guide"||item.kind==="flow"||item.kind==="dungeon"||item.kind==="claim"||item.kind==="defense"||item.kind==="tab"&&item.tab==="reports");
  chip.innerHTML=`<span class="next-action-chip-icon" aria-hidden="true">${item.icon}</span>
    <span class="next-action-chip-body">
      <span class="next-action-chip-label">${escHtml(item.label)}</span>
      ${item.sub?`<span class="next-action-chip-sub">${escHtml(item.sub)}</span>`:""}
    </span>
    <span class="next-action-chip-go" aria-hidden="true">▶</span>`;
  chip.onclick=()=>runNextActionChip(item);
}

window.renderNextActionChip=renderNextActionChip;
window.resolveNextActionChip=resolveNextActionChip;
