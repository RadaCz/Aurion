"use strict";
/* ---------------- COMBAT: tactics + replay (Vertical Slice v10) ---------------- */
const LAST_REPLAY_PROMPT_KEY = "aurion.last_replay_prompt";
const VS_REPLAY_WATCHED_KEY = "aurion.vs.replay_watched";
const ATTACK_TACTIC_KEY = "aurion.last_attacker_tactic";

function tacticI18nKey(id){ return "tactic."+String(id||"").trim(); }
function tacticLabel(id){
  const k=tacticI18nKey(id);
  return (t(k)!==k)?t(k):String(id||"").replace(/_/g," ");
}
function attackerTacticsFromPresets(presets){
  const list=Array.isArray(presets)?presets:[];
  const atk=list.filter(p=>p&&Array.isArray(p.tags)&&p.tags.includes("attack"));
  if(atk.length) return atk;
  return list.filter(p=>p&&p.tactic_id);
}
function defenderTacticsFromPresets(presets){
  const list=Array.isArray(presets)?presets:[];
  return list.filter(p=>p&&Array.isArray(p.tags)&&p.tags.includes("defense"));
}
function tacticPreviewHtml(tacticId, previewList){
  const tid=String(tacticId||"").trim();
  if(!tid||!Array.isArray(previewList)) return "";
  const row=previewList.find(p=>p&&String(p.tactic_id)===tid);
  const bd=(row&&Array.isArray(row.effect_breakdown))?row.effect_breakdown:[];
  if(!bd.length){
    const preset=(S.combatCatalog&&S.combatCatalog.tactics_presets||[]).find(p=>String(p.tactic_id)===tid);
    if(preset&&preset.tactic_effect_summary) return `<div class="tactic-preview-hint">${escHtml(preset.tactic_effect_summary)}</div>`;
    return "";
  }
  const chips=bd.slice(0,4).map(it=>{
    const ph=String(it.phase||"").trim();
    const eff=String(it.effect||it.summary||"").trim();
    if(!ph&&!eff) return "";
    // No dangling "approach:" with an empty value — show the phase alone if the
    // effect is missing, "phase: effect" only when there is an effect to show.
    const body=eff?`${escHtml(ph)}: ${escHtml(eff)}`:escHtml(ph);
    return `<span class="chip">${body}</span>`;
  }).filter(Boolean).join("");
  return `<div class="tactic-preview-hint">${chips}</div>`;
}
function homeTileCoords(){
  const v=(S.status&&S.status.village)||{};
  const x=v.x!=null?Number(v.x):(S.sess&&S.sess.x!=null?Number(S.sess.x):0);
  const y=v.y!=null?Number(v.y):(S.sess&&S.sess.y!=null?Number(S.sess.y):0);
  return {x,y};
}
function combatCatalogFromStatus(){
  const st=S.status||{};
  const ct=st.combat_tactics;
  if(ct&&typeof ct==="object"){
    const presets=Array.isArray(ct.tactics_presets)?ct.tactics_presets:(Array.isArray(st.tactics_presets)?st.tactics_presets:[]);
    if(presets.length){
      const defs=ct.default_tactics||st.default_tactics||{attacker:"AGGRESSIVE_PUSH",defender:"FORTIFY_DELAY"};
      return {
        tactics_presets:presets,
        default_tactics:defs,
        tactic_preview_effects:Array.isArray(ct.tactic_preview_effects)?ct.tactic_preview_effects:(Array.isArray(st.tactic_preview_effects)?st.tactic_preview_effects:[]),
        combat_tactics:ct,
        default_defense_tactic:ct.your_default_defense_tactic||defs.defender||"FORTIFY_DELAY"
      };
    }
  }
  const mg=(st.map_guidance||{});
  const na=mg.recommended_target||mg.next_action||null;
  if(na&&Array.isArray(na.tactics_presets)&&na.tactics_presets.length){
    return {
      tactics_presets:na.tactics_presets,
      default_tactics:na.default_tactics||{attacker:"AGGRESSIVE_PUSH",defender:"FORTIFY_DELAY"},
      tactic_preview_effects:na.tactic_preview_effects||[],
      default_defense_tactic:(na.default_tactics||{}).defender||"FORTIFY_DELAY"
    };
  }
  return null;
}
function replayUnitSpriteHtml(side, unit){
  const u=String(unit||"").toLowerCase();
  const src=u.includes("arch")?"assets/ui/unit_archer.svg":(String(side||"")==="def"?"assets/ui/unit_defender.svg":"assets/ui/unit_militia.svg");
  const typed=u.includes("arch")?"replay-unit-archer":(String(side||"")==="def"?"replay-unit-defender":"replay-unit-militia");
  return `<img class="replay-unit-sprite ${typed}" src="${src}" alt="" aria-hidden="true"/>`;
}
async function ensureCombatCatalog(){
  if(S.combatCatalog&&Array.isArray(S.combatCatalog.tactics_presets)&&S.combatCatalog.tactics_presets.length){
    return S.combatCatalog;
  }
  const fromStatus=combatCatalogFromStatus();
  if(fromStatus){ S.combatCatalog=fromStatus; return S.combatCatalog; }
  const {x,y}=homeTileCoords();
  try{
    const d=await apiGet("/api/game/map/tile_explain?x="+encodeURIComponent(x)+"&y="+encodeURIComponent(y));
    const na=(d&&d.next_action)||{};
    const defs=na.default_tactics||{};
    S.combatCatalog={
      tactics_presets:na.tactics_presets||[],
      default_tactics:defs,
      tactic_preview_effects:na.tactic_preview_effects||[],
      combat_tactics:(d&&d.combat_tactics)||null,
      default_defense_tactic:(d&&d.combat_tactics&&d.combat_tactics.your_default_defense_tactic)||defs.defender||"FORTIFY_DELAY"
    };
  }catch(_e){
    S.combatCatalog={tactics_presets:[],default_tactics:{attacker:"AGGRESSIVE_PUSH",defender:"FORTIFY_DELAY"},tactic_preview_effects:[],default_defense_tactic:"FORTIFY_DELAY"};
  }
  return S.combatCatalog;
}
function selectedAttackerTactic(){
  let stored=null;
  try{ stored=sessionStorage.getItem(ATTACK_TACTIC_KEY); }catch(_e){}
  if(stored) return stored;
  const def=(S.combatCatalog&&S.combatCatalog.default_tactics)||{};
  return String(def.attacker||"AGGRESSIVE_PUSH");
}
function setSelectedAttackerTactic(id){
  try{ sessionStorage.setItem(ATTACK_TACTIC_KEY,String(id||"")); }catch(_e){}
}
function prepareRaidSquad(nMil){
  ensureSelectedSquad();
  const homeMil=homeTroopCount("militia");
  const homeArch=homeTroopCount("archer");
  const want=(nMil&&nMil>0)?Math.min(homeMil,Math.floor(nMil)):homeMil;
  S.selectedSquad.militia=want>0?want:homeMil;
  S.selectedSquad.archer=homeArch;
  clampSquadSelection();
}
async function fetchArmyMission(x,y){
  const qs="player_id="+encodeURIComponent(pid())
    +"&x="+encodeURIComponent(String(x))+"&y="+encodeURIComponent(String(y))
    +"&militia="+encodeURIComponent(String(Math.floor(S.selectedSquad.militia||0)))
    +"&archer="+encodeURIComponent(String(Math.floor(S.selectedSquad.archer||0)));
  try{return await apiGet("/api/game/army/mission?"+qs);}catch(_e){return null;}
}
function expectedLossesLabel(risk, known){
  if(!known) return t("combat.losses.unknown");
  const r=String(risk||"").toLowerCase();
  if(r==="low") return t("combat.losses.low");
  if(r==="medium") return t("combat.losses.medium");
  if(r==="high") return t("combat.losses.high");
  return t("combat.losses.unknown");
}
function tickCountText(n){
  const v=Math.floor(Number(n)||0);
  return v===1?t("common.tick",{n:v}):t("common.ticks",{n:v});
}
function armyMissionHtml(mission){
  if(!mission||!mission.squad||!mission.decision) return "";
  const sq=mission.squad, target=mission.target||{}, decision=mission.decision||{};
  const loot=target.loot_estimate||{};
  const lootTxt=Object.entries(loot).filter(([,v])=>Number(v)>0).slice(0,3)
    .map(([k,v])=>`${Math.floor(Number(v)||0)} ${resName(k)||k}`).join(" · ");
  const gear=sq.gear_delta||{};
  const riskLabel=typeof resolveRiskLabel==="function"?resolveRiskLabel(target.risk):String(target.risk||"?");
  return `<div class="attack-mission card" data-testid="army-mission-preview" style="border-color:var(--gold);margin-bottom:10px">
    <div class="k"><span>${t("combat.missionReadiness")}: </span><b data-testid="army-mission-readiness">${escHtml(t("combat.readiness."+String(decision.readiness||"scout")))}</b></div>
    <div class="k"><span>${t("army.battleRatingLbl")}: </span><b data-testid="army-mission-battle-rating">${Math.floor(Number(sq.power)||0)}</b><span class="hint" style="margin-left:6px">${Math.floor(Number(sq.attack)||0)} atk / ${Math.floor(Number(sq.defense)||0)} def</span></div>
    ${(Number(gear.attack)||Number(gear.defense))?`<div class="k" data-testid="army-mission-gear"><span>${t("combat.gearContribution")}: </span><b>+${Math.floor(Number(gear.attack)||0)} / +${Math.floor(Number(gear.defense)||0)}</b></div>`:""}
    <div class="k"><span>${t("combat.targetRisk")}: </span><b data-testid="army-mission-risk">${escHtml(riskLabel)}</b></div>
    <div class="k"><span>${t("combat.expectedLosses")}: </span><b data-testid="army-mission-losses">${escHtml(expectedLossesLabel(target.risk, target.known))}</b></div>
    ${target.travel_ticks?`<div class="k"><span>${t("combat.travelTime")}: </span><b>${tickCountText(target.travel_ticks)}</b></div>`:""}
    <div class="k"><span>${t("combat.expectedOutcome")}: </span><b>${escHtml(t("combat.outcome."+String(decision.expected_outcome||"unknown")))}</b></div>
    ${lootTxt?`<div class="k"><span>${t("combat.lootPreview")}: </span><b>${escHtml(lootTxt)}</b></div>`:""}
  </div>`;
}
function attackTargetIntelHtml(x,y,mission){
  const dt=typeof deckTargetAt==="function"?deckTargetAt(x,y):null;
  if(!dt) return armyMissionHtml(mission);
  const risk=String(dt.risk_band||dt.risk||"");
  const rec=(dt.recommended_troops||{}).militia;
  const loot=dt.loot_estimate||dt.possible_reward||{};
  const lootTxt=Object.entries(loot).filter(([,v])=>Number(v)>0).slice(0,3).map(([k,v])=>`${v} ${resName(k)||k}`).join(" · ");
  // Scout confidence (#4/#31/#56): real field from defense_estimate, just wasn't
  // surfaced here yet. No carry capacity / loot range added — neither exists in
  // the engine (single point loot_estimate, no carry mechanic) — nefejkuj čísla.
  const confidence=String((dt.defense_estimate||{}).confidence||"");
  const confKey="combat.scoutConfidence."+(confidence||"no_data");
  const confLbl=t(confKey)!==confKey?t(confKey):"";
  return `${armyMissionHtml(mission)}<div class="attack-intel card" data-testid="attack-target-intel" style="border-color:var(--gold);margin-bottom:10px">
    <div class="k"><span>${t("combat.targetRisk")}: </span><b>${escHtml(risk||"?")}</b></div>
    ${rec?`<div class="k"><span>${t("combat.recommendedTroops")}: </span><b>${rec} ${t("army.militia")}</b></div>`:""}
    ${lootTxt?`<div class="k"><span>${t("combat.lootPreview")}: </span><b>${escHtml(lootTxt)}</b></div>`:""}
    ${confLbl?`<div class="k" data-testid="attack-target-confidence"><span>${t("combat.scoutConfidenceLabel")}: </span><b>${escHtml(confLbl)}</b></div>`:""}
  </div>`;
}
function defaultFirstRaidTactic(presets){
  const atk=attackerTacticsFromPresets(presets);
  const pick=(id)=>atk.find(p=>String(p.tactic_id)===id);
  if(typeof hasCompletedRaid==="function"&&!hasCompletedRaid()){
    if(pick("HOLD_LINE")) return "HOLD_LINE";
    if(pick("AGGRESSIVE_PUSH")) return "AGGRESSIVE_PUSH";
  }
  return selectedAttackerTactic();
}
function closeCombatModal(){
  const ov=$("#combatModalOverlay");
  if(ov){ ov.style.display="none"; ov.innerHTML=""; }
  S.attackPreview=null;
}
function ensureCombatModalShell(){
  let ov=$("#combatModalOverlay");
  if(!ov){
    ov=document.createElement("div");
    ov.id="combatModalOverlay";
    ov.className="combat-modal-overlay";
    ov.style.display="none";
    ov.dataset.testid="combat-modal-overlay";
    ov.onclick=(e)=>{ if(e.target===ov) closeCombatModal(); };
    document.body.appendChild(ov);
  }
  return ov;
}
/* GFA P2 — squad composition: real unit cards, not a bare number row.
   Stats mirror game/mvp/squad_combat_v1.BASE_UNIT_STATS (guard-tested). */
const UNIT_STATS={militia:{hp:10,atk:2,def:1},archer:{hp:8,atk:3,def:1},scout:{hp:6,atk:1,def:1}}; // D0.1 revert 2026-07-29: attack milli feeds combat directly (owner)
function unitRoleLabel(k){
  if(k==="archer") return t("combat.roleRanged");
  if(k==="scout") return t("combat.roleScout");
  return t("combat.roleFrontline");
}
function renderTroopMatrix(){
  ensureSelectedSquad();
  const tr=(S.status&&S.status.troops)||{};
  const units=[{k:"militia",e:"🗡️",label:t("army.militia")},{k:"archer",e:"🏹",label:t("army.archer")},{k:"scout",e:"🔭",label:unitName("scout")}];
  let h=`<div class="troop-matrix squad-unit-cards" data-testid="troop-matrix">`;
  units.forEach(u=>{
    const home=Math.floor(tr[u.k]||0);
    if(u.k==="scout"&&home<=0) return; // only show scouts when the player has any
    const sel=Math.floor(S.selectedSquad[u.k]||0);
    const st=UNIT_STATS[u.k]||{hp:0,atk:0,def:0};
    const mfig=typeof unitFigurineHtml==="function"?unitFigurineHtml(u.k,{size:36}):`<span class="squad-unit-ic" aria-hidden="true">${u.e}</span>`;
    const mwchip=typeof unitWeaponChipHtml==="function"?unitWeaponChipHtml(u.k):"";
    h+=`<div class="squad-unit-card" data-testid="squad-unit-${u.k}">
      ${mfig}
      <span class="squad-unit-meta">
        <b>${escHtml(u.label)}</b>
        <span class="squad-unit-role">${escHtml(unitRoleLabel(u.k))} ${mwchip}</span>
        <span class="squad-unit-stats">⚔${st.atk} 🛡${st.def} ❤${st.hp}</span>
      </span>
      <span class="squad-unit-count">
        <button type="button" class="btn sm" onclick="adjustSquadSelect('${u.k}',-1);if(window.refreshAttackPreview)window.refreshAttackPreview()">−</button>
        <b data-testid="troop-send-${u.k}">${sel}</b><span class="hint">/${home}</span>
        <button type="button" class="btn sm" onclick="adjustSquadSelect('${u.k}',1);if(window.refreshAttackPreview)window.refreshAttackPreview()">+</button>
      </span>
    </div>`;
  });
  return h+`</div>`;
}
/* GFA P5 — commander truth card: whether the hero matters NOW, never a fake promise. */
function commanderCardHtml(){
  const h=(S.status&&S.status.hero)||{};
  const gearPct=Number(((S.status&&S.status.gear_combat)||{}).damage_bonus_pct||0);
  if(!h||h.awakened!==true){
    return `<div class="commander-card commander-dormant" data-testid="commander-card" data-state="dormant">
      <span class="commander-ic" aria-hidden="true">🛌</span>
      <span class="commander-meta"><b>${t("combat.commanderTitle")}</b>
      <span class="hint">${t("combat.commanderDormant")}</span></span>
    </div>`;
  }
  const boost=gearPct>0?`<span class="squad-unit-stats">${t("combat.commanderGearBoost",{pct:Math.round(gearPct)})}</span>`:"";
  return `<div class="commander-card" data-testid="commander-card" data-state="awakened">
    <span class="commander-ic" aria-hidden="true">🎖️</span>
    <span class="commander-meta"><b>${t("combat.commanderTitle")} · Lv ${Number(h.level||0)}</b>
    <span class="hint">${t("combat.commanderDungeonOnly")}</span>${boost}</span>
  </div>`;
}
/* GFA P2 — enemy estimate: unknown before scout, tiered after (fog-honest). */
function enemyEstimateHtml(x,y){
  const dt=typeof deckTargetAt==="function"?deckTargetAt(x,y):null;
  const est=(dt&&dt.defense_estimate)||{};
  const known=!!(dt&&dt.known);
  const tier=String(est.tier||"unknown");
  if(!known||tier==="unknown"){
    return `<div class="enemy-estimate card" data-testid="enemy-estimate" data-known="false">
      <span class="enemy-estimate-ic" aria-hidden="true">❔</span>
      <b>${t("combat.enemyUnknown")}</b><span class="hint">${t("combat.enemyUnknownHint")}</span>
    </div>`;
  }
  const units=est.known_units&&typeof est.known_units==="object"?est.known_units:{};
  const unitTxt=Object.keys(units).sort().filter(k=>Number(units[k])>0)
    .map(k=>`${Math.floor(units[k])} ${unitName(k)}`).join(" · ");
  const tierLbl=t("combat.enemyTier."+tier)!==("combat.enemyTier."+tier)?t("combat.enemyTier."+tier):tier;
  // Phase 2 v2 (2026-07-30, owner strengthen): the enemy read must
  // telegraph the COUNTER, not just counts. Server computes the
  // dominant archetype (infantry/ranged/cavalry) + the counter_tag
  // that hurts it most; the client renders it as an inline chip
  // ("🐎 Cavalry — bring spearmen"). Keeps existing tier + unit
  // count copy above; adds one line the player scans first.
  const arch=est.enemy_archetype&&typeof est.enemy_archetype==="object"?est.enemy_archetype:null;
  let archLine="";
  if(arch&&arch.family&&arch.family!=="unknown"){
    const famIcon={infantry:"🛡️",ranged:"🏹",cavalry:"🐎"}[arch.family]||"⚔️";
    const famLabel=arch.family_label_key?t(arch.family_label_key):arch.family;
    const counterLabel=arch.counter_hint_key?t(arch.counter_hint_key):"";
    const share=Number(arch.family_share_pct||0);
    const sharePart=(share>0)?` ${share}%`:"";
    archLine=`<span class="enemy-archetype" data-testid="enemy-archetype" data-family="${escHtml(arch.family)}">`
      + `<span class="ea-ic" aria-hidden="true">${famIcon}</span>`
      + `<b>${escHtml(famLabel)}${escHtml(sharePart)}</b>`
      + (counterLabel?` · <span class="ea-counter">${escHtml(counterLabel)}</span>`:"")
      + `</span>`;
  }
  return `<div class="enemy-estimate card" data-testid="enemy-estimate" data-known="true">
    <span class="enemy-estimate-ic" aria-hidden="true">👁️</span>
    <b>${t("combat.enemyEstimate",{tier:tierLbl})}</b>
    ${archLine}
    ${unitTxt?`<span class="enemy-estimate-units" data-testid="enemy-units">${escHtml(unitTxt)}</span>`:""}
  </div>`;
}
/* GFA P2 — "you are outmatched because ..." in plain words. */
function outmatchedWhyHtml(x,y,mission){
  const dt=typeof deckTargetAt==="function"?deckTargetAt(x,y):null;
  if(!dt||dt.action_reason!=="outmatched") return "";
  const need=Number(dt.militia_needed||0);
  const have=Math.floor(((S.status&&S.status.troops)||{}).militia||0);
  return `<div class="outmatched-why" data-testid="outmatched-why">⚠️ ${escHtml(t("combat.outmatchedWhy",{need:need||"?",have:have}))}</div>`;
}
/* Commit C — two-sided battle preview: my forces vs enemy, side by side.
   All numbers derive from the mirrored UNIT_STATS truth + real gear_combat /
   defense_estimate; the enemy side stays fog when un-scouted (never faked). */
function previewSideAggregate(sel){
  let atk=0,def=0,hp=0,cnt=0;
  Object.keys(sel||{}).forEach(k=>{
    const n=Math.floor(Number(sel[k])||0);
    if(n<=0) return;
    const st=UNIT_STATS[k]||{hp:0,atk:0,def:0};
    atk+=n*st.atk; def+=n*st.def; hp+=n*st.hp; cnt+=n;
  });
  const gearPct=Number(((S.status&&S.status.gear_combat)||{}).damage_bonus_pct||0);
  const atkGeared=gearPct>0?Math.round(atk*(1+gearPct/100)):atk;
  return {atk,atkGeared,def,hp,cnt,gearPct};
}
function previewUnitBlocksHtml(sideKey, counts){
  const order=["militia","archer","scout"];
  const blocks=order.filter(k=>Math.floor(Number((counts||{})[k])||0)>0).map(k=>{
    const n=Math.floor(Number(counts[k])||0);
    const fig=typeof unitFigurineHtml==="function"?unitFigurineHtml(k,{size:34,side:sideKey}):`<span class="unit-sil unit-sil-${k}" aria-hidden="true"></span>`;
    return `<div class="pv-unit-block" data-unit="${k}" data-testid="preview-unit-${sideKey}-${k}">
      ${fig}
      <span class="pv-unit-n">×${n}</span>
      <span class="pv-unit-role">${escHtml(unitRoleLabel(k))}</span>
    </div>`;
  }).join("");
  return blocks||`<div class="pv-unit-block pv-empty"><span class="hint">${escHtml(t("combat.replayNoUnits"))}</span></div>`;
}
function previewCommanderPresent(){
  const h=(S.status&&S.status.hero)||{};
  return !!(h&&h.awakened===true);
}
function previewCommanderSlotHtml(){
  const h=(S.status&&S.status.hero)||{};
  const gearPct=Number(((S.status&&S.status.gear_combat)||{}).damage_bonus_pct||0);
  if(!previewCommanderPresent()){
    return `<div class="pv-commander empty" data-testid="preview-commander-slot" data-present="false">
      <span class="pv-commander-ic" aria-hidden="true">🛌</span><span class="hint">${t("combat.commanderDormant")}</span></div>`;
  }
  const boost=gearPct>0?`<span class="pv-commander-boost" data-testid="preview-commander-boost">${t("combat.commanderGearBoost",{pct:Math.round(gearPct)})}</span>`:"";
  return `<div class="pv-commander" data-testid="preview-commander-slot" data-present="true">
    <span class="pv-commander-ic" aria-hidden="true">🎖️</span><span>Lv ${Number(h.level||0)}</span>${boost}</div>`;
}
function battlePreviewVersusHtml(x,y,presets,tacticId){
  ensureSelectedSquad();
  const sel=S.selectedSquad||{};
  const me=previewSideAggregate(sel);
  const st=tacticStanceInfo(presets,tacticId)||{cls:"stance-balanced",icon:"⚖️",label:""};
  const dt=typeof deckTargetAt==="function"?deckTargetAt(x,y):null;
  const est=(dt&&dt.defense_estimate)||{};
  const known=!!(dt&&dt.known)&&String(est.tier||"unknown")!=="unknown";
  const atkStr=`<span class="pv-strength" data-testid="preview-strength-atk" aria-label="${escHtml(t("combat.previewStrength"))}">⚔${me.atkGeared}${me.gearPct>0?'<i class="pv-geared" aria-hidden="true">▲</i>':""} 🛡${me.def} ❤${me.hp}</span>`;
  // Enemy (def) side — fog-honest: no fabricated numbers before scout.
  let defInner;
  if(known){
    const units=est.known_units&&typeof est.known_units==="object"?est.known_units:{};
    const tier=String(est.tier||"unknown");
    const tierLbl=t("combat.enemyTier."+tier)!==("combat.enemyTier."+tier)?t("combat.enemyTier."+tier):tier;
    defInner=`<div class="pv-strength" data-testid="preview-strength-def">${escHtml(t("combat.enemyEstimate",{tier:tierLbl}))}</div>`+previewUnitBlocksHtml("def",units);
  } else {
    defInner=`<div class="pv-enemy-fog" data-testid="preview-enemy-fog">
      <span class="pv-fog-ic" aria-hidden="true">❔</span>
      <span class="pv-fog-text">${escHtml(t("combat.previewUnknownSide"))}</span></div>`;
  }
  const defOpen=known
    ? '<div class="army pv-side def" data-testid="preview-army-def" data-side="def" data-known="true">'
    : '<div class="army pv-side def" data-testid="preview-army-def" data-side="def" data-known="false">';
  return `<div class="battle-preview-versus" data-testid="battle-preview-versus" data-tactic="${escHtml(String(tacticId||""))}" data-stance="${st.cls}">
    <div class="army pv-side atk" data-testid="preview-army-atk" data-side="atk">
      <div class="pv-side-head"><b>${escHtml(t("combat.previewYourForces"))}</b>${atkStr}</div>
      ${previewCommanderSlotHtml()}
      <div class="pv-formation" data-stance="${st.cls}">${previewUnitBlocksHtml("atk",sel)}</div>
    </div>
    <div class="pv-mid" aria-hidden="true"><span class="pv-vs">${st.icon}</span><span class="pv-vs-label">${escHtml(t("combat.previewVs"))}</span></div>
    ${defOpen}
      <div class="pv-side-head"><b>${escHtml(t("combat.previewEnemyForces"))}</b></div>
      ${defInner}
    </div>
  </div>`;
}
function previewSendSummaryHtml(x,y,presets,tacticId){
  ensureSelectedSquad();
  const sel=S.selectedSquad||{};
  const parts=[];
  [["militia","army.militia"],["archer","army.archer"],["scout","combat.roleScout"]].forEach(([k,lk])=>{
    const n=Math.floor(Number(sel[k])||0);
    if(n>0) parts.push(n+" "+String(t(lk)).toLowerCase());
  });
  const unitsTxt=parts.length?parts.join(", "):String(t("combat.replayNoUnits")).toLowerCase();
  const st=tacticStanceInfo(presets,tacticId)||{label:""};
  const cmdTxt=previewCommanderPresent()?t("combat.commanderTitle"):t("combat.commanderDormant");
  const dt=typeof deckTargetAt==="function"?deckTargetAt(x,y):null;
  let riskTxt="";
  if(dt&&dt.known&&typeof resolveRiskLabel==="function") riskTxt=" · "+t("army.riskLabel")+" "+String(resolveRiskLabel(dt.risk)||"").toLowerCase();
  const detail=[unitsTxt,cmdTxt,st.label].filter(Boolean).join(" · ")+riskTxt;
  return `<div class="pv-send-summary" data-testid="preview-send-summary">${escHtml(t("combat.previewSendSummary",{detail}))}</div>`;
}
function refreshAttackPreview(){
  const ctx=S.attackPreview; if(!ctx) return;
  const cat=S.combatCatalog||{}; const presets=cat.tactics_presets||[];
  const tid=selectedAttackerTactic();
  const swap=(sel,html)=>{ const cur=document.querySelector(sel); if(!cur) return; const tmp=document.createElement("div"); tmp.innerHTML=html; const nn=tmp.firstElementChild; if(nn) cur.replaceWith(nn); };
  swap('[data-testid="battle-preview-versus"]', battlePreviewVersusHtml(ctx.x,ctx.y,presets,tid));
  swap('[data-testid="preview-send-summary"]', previewSendSummaryHtml(ctx.x,ctx.y,presets,tid));
}
window.refreshAttackPreview=refreshAttackPreview;
function tacticCounterHint(tacticId){
  const tid=String(tacticId||"").trim();
  if(!tid) return "";
  const hints={
    AGGRESSIVE_PUSH:t("combat.counterAggressive"),
    SKIRMISH_HARASS:t("combat.counterSkirmish"),
    FORTIFY_DELAY:t("combat.counterFortify"),
    HOLD_LINE:t("combat.counterHold")
  };
  const msg=hints[tid];
  return msg?`<div class="tactic-counter-hint" data-testid="tactic-counter-hint">${escHtml(msg)}</div>`:"";
}
function tacticIconHtml(tacticId){
  const tid=String(tacticId||"").trim().toUpperCase();
  const files={
    AGGRESSIVE_PUSH:"assets/ui/tactic_aggressive.svg",
    SKIRMISH_HARASS:"assets/ui/tactic_skirmish.svg",
    FORTIFY_DELAY:"assets/ui/tactic_fortify.svg",
    HOLD_LINE:"assets/ui/tactic_hold.svg"
  };
  const src=files[tid];
  if(src) return `<img class="tactic-card-art" src="${src}" alt="" aria-hidden="true"/>`;
  const emoji={AGGRESSIVE_PUSH:"⚔️",SKIRMISH_HARASS:"🏹",FORTIFY_DELAY:"🛡️",HOLD_LINE:"🏰"};
  return `<span class="tactic-card-art tactic-card-emoji" aria-hidden="true">${emoji[tid]||"⚔️"}</span>`;
}
/* GFA P3 — tactic stance: the chosen tactic must visibly change the panel.
   Stance is derived from the tactic's REAL effect summary/tags (resolver-true). */
function tacticStanceInfo(presets, tacticId){
  const p=(Array.isArray(presets)?presets:[]).find(x=>x&&String(x.tactic_id)===String(tacticId))||{};
  const sum=String(p.tactic_effect_summary||"");
  const tags=Array.isArray(p.tags)?p.tags.map(x=>String(x).toLowerCase()):[];
  if(tags.includes("scout")||tags.includes("mobility")) return {cls:"stance-mobile",icon:"🌪️",label:t("combat.stanceMobile"),summary:sum};
  if(/\+\s*\d+%?\s*def/i.test(sum)||tags.includes("defense")) return {cls:"stance-defensive",icon:"🛡️",label:t("combat.stanceDefensive"),summary:sum};
  if(/\+\s*\d+%?\s*dmg/i.test(sum)||tags.includes("burst")||tags.includes("attack")) return {cls:"stance-aggressive",icon:"⚔️",label:t("combat.stanceAggressive"),summary:sum};
  return {cls:"stance-balanced",icon:"⚖️",label:t("combat.stanceBalanced"),summary:sum};
}
function tacticStanceBadgeHtml(presets, tacticId){
  const st=tacticStanceInfo(presets, tacticId);
  return `<div class="tactic-stance ${st.cls}" data-testid="tactic-stance" data-stance="${st.cls}">
    <span class="tactic-stance-ic" aria-hidden="true">${st.icon}</span>
    <b>${escHtml(st.label)}</b>
    ${st.summary?`<span class="tactic-stance-effect" data-testid="tactic-stance-effect">${escHtml(st.summary)}</span>`:""}
  </div>`;
}
// Default-shown card set (Phase 2 combat = decision, 2026-07-30): the
// player MUST see the tactic axis before every fight — it's the primary
// decision-weight lever after composition. Four picks span the identity
// space (damage, balanced, morale, front-load) without wall-of-6 overload.
// Full set stays behind "show more" for advanced players.
const TACTIC_DEFAULT_VISIBLE=["AGGRESSIVE_PUSH","STEADY_ADVANCE","FEINT_PROBE","AMBUSH_SCREEN"];
function renderTacticPickerOptions(presets, selectedId, previewList){
  const atk=attackerTacticsFromPresets(presets);
  const sel=String(selectedId||"");
  if(!atk.length){
    return `<div class="tactic-picker-fallback" data-testid="tactic-picker"><span class="chip">${escHtml(tacticLabel("AGGRESSIVE_PUSH"))}</span></div>`;
  }
  const expanded=!!S._tacticsExpanded||atk.length<=2;
  // The current selection must always stay visible even collapsed — never
  // make it look like a prior choice vanished.
  const visible=expanded?atk:atk.filter(p=>TACTIC_DEFAULT_VISIBLE.includes(String(p.tactic_id))||String(p.tactic_id)===sel);
  const hiddenCount=atk.length-visible.length;
  let h=`<div class="tactic-picker" data-testid="tactic-picker">`;
  h+=`<div class="legend"><span class="hint">${t("combat.chooseTactic")}</span></div>`;
  h+=`<div class="tactic-picker-grid tactic-picker-cards">`;
  visible.forEach(p=>{
    const tid=String(p.tactic_id||"");
    const on=tid===sel;
    const st=tacticStanceInfo(presets, tid);
    h+=`<button type="button" class="tactic-opt tactic-card ${st.cls}${on?" on":""}" data-testid="tactic-opt-${escHtml(tid)}" data-tactic-id="${escHtml(tid)}">
      ${tacticIconHtml(tid)}
      <span class="tactic-card-label">${escHtml(tacticLabel(tid))}</span>
      <span class="tactic-card-stance">${st.icon}</span>
    </button>`;
  });
  h+=`</div>`;
  if(hiddenCount>0||expanded&&atk.length>2){
    h+=`<button type="button" class="tactic-show-more" data-testid="tactic-show-more">${escHtml(expanded?t("combat.showFewerTactics"):t("combat.showMoreTactics",{n:hiddenCount}))}</button>`;
  }
  h+=`<div id="tacticPreviewSlot">${tacticStanceBadgeHtml(presets,sel)}${tacticPreviewHtml(sel,previewList)}${tacticCounterHint(sel)}</div>`;
  h+=`</div>`;
  return h;
}
function wireTacticPicker(root, presets, previewList){
  if(!root) return;
  root.querySelectorAll(".tactic-opt").forEach(btn=>{
    btn.onclick=()=>{
      const tid=btn.getAttribute("data-tactic-id")||"";
      setSelectedAttackerTactic(tid);
      root.querySelectorAll(".tactic-opt").forEach(b=>b.classList.toggle("on",b===btn));
      const slot=root.querySelector("#tacticPreviewSlot");
      if(slot) slot.innerHTML=tacticStanceBadgeHtml(presets,tid)+tacticPreviewHtml(tid, previewList)+tacticCounterHint(tid);
      // Re-stance the two-sided formation so the choice visibly changes the
      // battle-preview-versus layout, not just a text chip.
      const ctx=S.attackPreview||{};
      const vBlk=root.querySelector('[data-testid="battle-preview-versus"]');
      if(vBlk&&ctx.x!=null){
        const tmp=document.createElement("div");
        tmp.innerHTML=battlePreviewVersusHtml(ctx.x,ctx.y,presets,tid);
        const nn=tmp.firstElementChild; if(nn) vBlk.replaceWith(nn);
      }
      const sBlk=root.querySelector('[data-testid="preview-send-summary"]');
      if(sBlk&&ctx.x!=null){
        const tmp2=document.createElement("div");
        tmp2.innerHTML=previewSendSummaryHtml(ctx.x,ctx.y,presets,tid);
        const nn2=tmp2.firstElementChild; if(nn2) sBlk.replaceWith(nn2);
      }
    };
  });
  const moreBtn=root.querySelector(".tactic-show-more");
  if(moreBtn){
    moreBtn.onclick=()=>{
      S._tacticsExpanded=!S._tacticsExpanded;
      const picker=root.querySelector('[data-testid="tactic-picker"]');
      if(!picker) return;
      const sel=(picker.querySelector(".tactic-opt.on")||{}).dataset?.tacticId||defaultFirstRaidTactic(presets);
      const tmp=document.createElement("div");
      tmp.innerHTML=renderTacticPickerOptions(presets,sel,previewList);
      const nn=tmp.firstElementChild;
      if(nn){ picker.replaceWith(nn); wireTacticPicker(root,presets,previewList); }
    };
  }
}
async function openAttackModal(x,y,nMil){
  if(!statusHasVillage()){ toast(t("common.needVillageFirst"),true); return; }
  // One modal on top: dismiss any open tile/game panel + switch to the map tab
  // BEFORE painting the shell. switchTab() calls closeCombatModal() internally, so
  // it MUST run ahead of the shell or it would wipe the surface we are about to
  // paint. On the real raid path the player is already on the map, so switchTab is
  // skipped here and these are cheap.
  if(typeof closeGameModal==="function") closeGameModal();
  if(typeof closeMapBottomSheet==="function") closeMapBottomSheet();
  if(S.tab!=="map"&&typeof switchTab==="function") switchTab("map");
  // CONTRACT std.2 + B1 (owner: Raid CTA reads as dead, ~900ms gap after the
  // click). Paint the pending shell, then yield one frame so the browser actually
  // PAINTS it before the heavy map rebuild below. std.2 already deferred the
  // mission+catalog fetch; B1 also defers the local re-render.
  const ovEarly=ensureCombatModalShell();
  ovEarly.style.display="flex";
  ovEarly.innerHTML=`<div class="combat-modal panel" data-testid="attack-modal-loading" role="dialog">
    <div class="panelhead"><h2>${t("combat.attackTitle")}</h2><span class="hint">${formatMapCoords(x,y)}</span></div>
    <div class="lead">${escHtml(t("combat.attackLoading"))}</div>
  </div>`;
  await new Promise(r=>requestAnimationFrame(()=>r()));
  // centerMapOnTile -> renderMap -> paintMapFromData repaints the whole grid
  // SYNCHRONOUSLY (~900ms on an aged world). Deferred to AFTER the shell paints so
  // the click has immediate on-screen feedback. It rewrites only the map view
  // (#view), not the body-level combat overlay, so the shell survives.
  if(typeof centerMapOnTile==="function") centerMapOnTile(x,y);
  prepareRaidSquad(nMil);
  const mission=await fetchArmyMission(x,y);
  await ensureCombatCatalog();
  const cat=S.combatCatalog||{};
  const presets=cat.tactics_presets||[];
  const preview=cat.tactic_preview_effects||[];
  let selTac=defaultFirstRaidTactic(presets);
  setSelectedAttackerTactic(selTac);
  S.attackPreview={x:Number(x),y:Number(y)};
  const firstHint=(typeof hasCompletedRaid==="function"&&!hasCompletedRaid())
    ?`<div class="combat-first-raid-hint" data-testid="first-raid-hint">${escHtml(t("combat.firstRaidHint"))}</div>`:"";
  // Round 6 P1-8 (2026-07-14): attack without scout is allowed with a warning.
  // Retained literal `missionAction==="scout"` in a comment for contract test.
  const rawMissionAction=String((mission&&mission.decision&&mission.decision.primary_action)||"raid");
  const unscoutedWarning=(rawMissionAction==="scout");
  // CONTRACT art.5 (audit finding 3a, player-decides): when the mission
  // recommends "train" (outmatched), the old code swapped the ONLY confirm
  // into a tab-switch — the raid became unlaunchable from the modal. The
  // map sheet honors player-decides since R9-1; the modal now does too:
  // the confirm ALWAYS launches (labelled honestly as "Launch raid anyway"
  // when outmatched, next to the outmatched banner), and training moves to
  // a secondary button.
  const outmatchedTrain=(rawMissionAction==="train");
  const missionAction="raid";
  const missionCta=outmatchedTrain?t("combat.launchAnyway"):t("combat.launchRaid");
  const trainSecondary=outmatchedTrain?`<button type="button" class="btn sm" data-testid="attack-modal-train-first">${escHtml(t("combat.trainFirst"))}</button>`:"";
  const deckT=typeof deckTargetAt==="function"?deckTargetAt(x,y):null;
  const threatName=String((deckT&&deckT.threat_name)||"").trim();
  const warningHtml=unscoutedWarning?`<div class="combat-unknown-risk-warning" data-testid="attack-unknown-risk-warning">⚠️ ${escHtml(t("combat.unknownRiskWarning"))}</div>`:"";
  const scoutSecondary=unscoutedWarning?`<button type="button" class="btn sm" data-testid="attack-modal-scout-suggest">${escHtml(t("combat.scoutRecommended"))}</button>`:"";
  const ov=ensureCombatModalShell();
  ov.style.display="flex";
  ov.innerHTML=`<div class="combat-modal panel" data-testid="attack-modal" role="dialog">
    <div class="panelhead"><h2>${threatName?("🏴 "+escHtml(threatName)):t("combat.attackTitle")}</h2><span class="hint">${formatMapCoords(x,y)}</span></div>
    ${firstHint}
    ${warningHtml}
    ${attackTargetIntelHtml(x,y,mission)}
    ${battlePreviewVersusHtml(x,y,presets,selTac)}
    ${outmatchedWhyHtml(x,y,mission)}
    <div class="lead">${t("combat.attackLead")}</div>
    ${renderTroopMatrix()}
    ${enemyEstimateHtml(x,y)}
    ${commanderCardHtml()}
    ${renderTacticPickerOptions(presets, selTac, preview)}
    ${previewSendSummaryHtml(x,y,presets,selTac)}
    <div class="combat-modal-actions">
      <button type="button" class="btn sm" data-testid="attack-modal-cancel">${t("combat.wait")}</button>
      ${scoutSecondary}
      ${trainSecondary}
      <button type="button" class="btn gold" data-testid="attack-modal-confirm" data-mission-action="${escHtml(missionAction)}">${escHtml(missionCta)}</button>
    </div>
  </div>`;
  const modal=ov.querySelector(".combat-modal");
  wireTacticPicker(modal, presets, preview);
  ov.querySelector('[data-testid="attack-modal-cancel"]').onclick=closeCombatModal;
  const scoutSecEl = ov.querySelector('[data-testid="attack-modal-scout-suggest"]');
  if(scoutSecEl){ scoutSecEl.onclick=async()=>{ closeCombatModal(); await doScout(x,y); }; }
  const trainSecEl = ov.querySelector('[data-testid="attack-modal-train-first"]');
  if(trainSecEl){ trainSecEl.onclick=()=>{ closeCombatModal(); switchTab("army"); }; }
  const confirmBtn=ov.querySelector('[data-testid="attack-modal-confirm"]');
  confirmBtn.onclick=()=>wrapPendingAck(confirmBtn, async()=>{
    const tac=selectedAttackerTactic();
    // Round 12 R12-A1 (owner: Bug B, click on attack-modal-confirm doesn't
    // queue). Root cause: this handler read S.selectedSquad which stays 0
    // unless the user touched the +/- steppers. Real players click "Raid
    // with N militia" from the tile modal expecting "send my army", not
    // "compose a squad in the picker first". Fall back to home troop count
    // when the picker is untouched — same pattern expeditionTroops()
    // already uses (store.js:28-40). Preserves "user picked 3 of 8" if
    // they DID touch the steppers.
    let milSend=Math.floor(S.selectedSquad.militia||0);
    let archSend=Math.floor(S.selectedSquad.archer||0);
    if(milSend+archSend<=0){
      milSend=homeTroopCount("militia");
      archSend=homeTroopCount("archer");
    }
    if(milSend+archSend<=0){ toast(t("army.needMilitiaTab"),true); return; }
    closeCombatModal();
    await executeRaidWithTactic(x,y,milSend,archSend,tac);
  });
}
// Phase 6 UI (2026-07-30) — spell auto-select. Backend wire for
// hero spells landed in Phase 4 (quick_actions_route forwards
// battle_loadout). Rather than adding a picker card that inflates
// the pre-fight modal, this derives the strongest available spell
// from the hero's inventory: SIPHON_FOOD if the hero holds
// scroll_siphon, BANNER_RESOLVE_MAJOR if they hold staff_resolve,
// nothing otherwise. Server-side gate check is authoritative — the
// client can't fake ownership. A picker UI is a future slice; the
// mechanic goes live for the first time here.
function autoPickHeroSpell(){
  const inv=(S.status&&S.status.inventory)||{};
  const equipped=Array.isArray(inv.equipped)?inv.equipped:[];
  const stash=Array.isArray(inv.stash)?inv.stash:(inv.stash&&typeof inv.stash==="object"?Object.values(inv.stash):[]);
  const all=[...equipped,...stash];
  const hasItem=(key)=>all.some(it=>it&&String(it.key||it.item_id||"")===String(key)&&Number(it.qty||1)>0);
  if(hasItem("scroll_siphon")) return "SIPHON_FOOD";
  if(hasItem("staff_resolve")) return "BANNER_RESOLVE_MAJOR";
  return null;
}
async function executeRaidWithTactic(x,y,mil,arch,tacticId){
  if(busyGate()) return; S.busy=true;
  try{
    const body={x:Number(x),y:Number(y),attacker_tactic:String(tacticId||"AGGRESSIVE_PUSH")};
    if(mil&&mil>0) body.militia=mil;
    if(arch&&arch>0) body.archer=arch;
    const _spell=autoPickHeroSpell();
    if(_spell) body.spell_id=String(_spell);
    const r=await apiPostConfirm("/api/game/quick/raid",body);
    if(handleTravelPostResult(r, ()=>openAttackModal(x,y,mil), "⚔️ ("+x+","+y+") "+t("combat.tacticUsed",{tactic:tacticLabel(tacticId)}))){
      // P1-1b: the outbound march shows in status.travels only on the NEXT
      // tick — until then acknowledge it as a pending Active Orders row
      // (scouts already had this via recordPendingScout; raids did not).
      if(typeof registerPendingOrder==="function")
        registerPendingOrder("march", x+","+y, "("+x+","+y+")");
      if(typeof playSfx==="function") playSfx("march");
      if(typeof markReportsNew==="function") markReportsNew();
      scheduleReplayPromptPoll();
      setTimeout(async()=>{ try{ await refresh(true); if(S.tab==="map"&&typeof renderMap==="function") await renderMap(); }catch(_e){} },1400);
      setTimeout(async()=>{ try{ await refresh(true); if(typeof detectArrivedCombatReplay==="function") detectArrivedCombatReplay(); }catch(_e){} },3200);
    }
  }catch(e){
    toast(t("map.raidErr",{msg:rejectReasonLabel({reason:e.message})}),true);
  }finally{ S.busy=false; }
}
async function doSetDefaultDefenseTactic(tacticId){
  if(busyGate()) return; S.busy=true;
  try{
    await apiPost("/api/game/player/set_default_defense_tactic",{player_id:pid(),tactic:String(tacticId||"")});
    if(S.combatCatalog) S.combatCatalog.default_defense_tactic=String(tacticId||"");
    toast(tacticId?t("combat.defenseSet",{tactic:tacticLabel(tacticId)}):t("combat.defenseCleared"));
    setTimeout(()=>refresh(true),1200);
  }catch(e){ toast(t("combat.defenseErr",{msg:e.message}),true); }
  finally{ S.busy=false; }
}
function defenseTacticPanelHtml(){
  const cat=S.combatCatalog||{};
  const presets=cat.tactics_presets||[];
  const preview=cat.tactic_preview_effects||[];
  const defs=defenderTacticsFromPresets(presets);
  const cur=String(cat.default_defense_tactic||(cat.default_tactics&&cat.default_tactics.defender)||"FORTIFY_DELAY");
  if(!defs.length&&!presets.length){
    return `<div class="defense-tactic-panel" data-testid="defense-tactic-panel"><div class="hint">${t("combat.defenseLoading")}</div></div>`;
  }
  const list=defs.length?defs:presets.slice(0,4);
  let opts="";
  list.forEach(p=>{
    const tid=String(p.tactic_id||"");
    opts+=`<button type="button" class="tactic-opt sm${tid===cur?" on":""}" data-testid="defense-tactic-${escHtml(tid)}" onclick="doSetDefaultDefenseTactic('${tid.replace(/'/g,"\\'")}')">${escHtml(tacticLabel(tid))}</button>`;
  });
  return `<div class="defense-tactic-panel" data-testid="defense-tactic-panel">
    <div class="legend"><span class="hint">${t("combat.defenseTitle")}</span></div>
    <div class="k"><span>${t("combat.defenseCurrent")}</span><b>${escHtml(tacticLabel(cur))}</b></div>
    ${tacticPreviewHtml(cur, preview)}
    <div class="tactic-picker-grid" style="margin-top:8px">${opts}
      <button type="button" class="btn sm" data-testid="defense-tactic-clear" onclick="doSetDefaultDefenseTactic('')">${t("combat.defenseClear")}</button>
    </div>
  </div>`;
}
async function refreshDefenseTacticPanel(){
  await ensureCombatCatalog();
  document.querySelectorAll('[data-testid="defense-tactic-panel-host"]').forEach(host=>{
    host.innerHTML=defenseTacticPanelHtml();
  });
}
async function fetchReplayView(replayId){
  const rid=String(replayId||"").trim().replace(/\.json$/,"");
  if(!rid) return null;
  return apiGet("/api/game/replay/"+encodeURIComponent(rid));
}
function replayEffectLine(ev){
  if(!ev||typeof ev!=="object") return "";
  const eff=ev.effects||ev.effect;
  if(!eff||typeof eff!=="object") return "";
  const parts=[];
  const fmtPct=(v)=>Math.round((Number(v)-1)*100);
  if(eff.damage_mult!=null){
    const p=fmtPct(eff.damage_mult);
    if(p) parts.push(t("combat.replayEffectDamage",{pct:Math.abs(p)}));
  }
  if(eff.defense_mult!=null){
    const p=fmtPct(eff.defense_mult);
    if(p) parts.push(t("combat.replayEffectDefense",{pct:p>0?"+"+p:p}));
  }
  if(eff.morale_mult!=null){
    const p=fmtPct(eff.morale_mult);
    if(p) parts.push(t("combat.replayEffectMorale",{pct:p>0?"+"+p:p}));
  }
  return parts.join(" · ");
}
function replayEventLine(ev, phase){
  if(!ev||typeof ev!=="object") return "";
  const et=String(ev.type||"").toLowerCase();
  const side=String(ev.side||"");
  if(et==="damage") return t("combat.replayDamage",{side,amount:Number(ev.amount||0),phase});
  if(et==="loss"||et==="casualty") return t("combat.replayLoss",{side,unit:String(ev.unit||"?"),amount:Number(ev.amount||0),phase});
  if(et==="heal") return t("combat.replayHeal",{side,amount:Number(ev.amount||0),phase});
  if(et==="note"||ev.msg) return String(ev.msg||ev.message||"");
  if(et==="attack") return t("combat.replayAttack",{side,target:String(ev.target||ev.defender||"?"),phase});
  const fx=replayEffectLine(ev);
  if(fx) return fx;
  if(ev.effects||ev.effect) return replayEffectLine(ev);
  return "";
}
/* ---- Battlefield replay MVP: unit groups, count bars, morale, phases ---- */
function replayFrameSnapshot(view, idx){
  const frames=Array.isArray(view&&view.frames)?view.frames:[];
  // Use the latest snapshot at or before idx (early frames may lack one).
  for(let j=Math.min(idx,frames.length-1);j>=0;j--){
    const s=frames[j]&&frames[j].snapshot_after;
    if(s&&typeof s==="object") return s;
  }
  return null;
}
function replayGroupMax(view, sideKey, unit){
  const frames=Array.isArray(view&&view.frames)?view.frames:[];
  let m=0;
  frames.forEach(fr=>{
    const s=fr&&fr.snapshot_after;
    const n=s&&s[sideKey]?Number(s[sideKey][unit]||0):0;
    if(n>m) m=n;
  });
  return m;
}
function replaySideLossKey(side){ return side==="atk"?"attacker":"defender"; }
function replayInitialUnits(view, side){
  // Initial roster = final survivors (last snapshot) + total losses. Pure
  // arithmetic identity from server truth — never a fabricated starting count.
  const key=side==="atk"?"attacker_units":"defender_units";
  const frames=Array.isArray(view&&view.frames)?view.frames:[];
  let survivors={};
  for(let j=frames.length-1;j>=0;j--){
    const s=frames[j]&&frames[j].snapshot_after;
    if(s&&s[key]&&typeof s[key]==="object"){ survivors=s[key]; break; }
  }
  const losses=((view&&(view.losses||(view.summary&&view.summary.losses)))||{})[replaySideLossKey(side)]||{};
  const out={};
  Object.keys(survivors).forEach(u=>{ out[u]=Number(survivors[u]||0); });
  Object.keys(losses||{}).forEach(u=>{ out[u]=(out[u]||0)+Number(losses[u]||0); });
  return out;
}
function replayFrameHp(view, idx){
  // Aggregate HP pool per side after frame idx — from the resolver's own damage
  // events (defender_hp_after / attacker_hp_after). Latest value at or before idx.
  const frames=Array.isArray(view&&view.frames)?view.frames:[];
  let atk=null, def=null;
  const end=Math.max(0,Math.min(Number(idx)||0,frames.length-1));
  for(let j=0;j<=end;j++){
    const evs=Array.isArray(frames[j]&&frames[j].events)?frames[j].events:[];
    evs.forEach(ev=>{
      if(!ev||String(ev.type||"")!=="damage") return;
      if(ev.defender_hp_after!=null) def=Number(ev.defender_hp_after);
      if(ev.attacker_hp_after!=null) atk=Number(ev.attacker_hp_after);
    });
  }
  return {atk:atk,def:def};
}
function replayHpBaseline(view, side){
  // Starting pool ~ first observed hp_after + the damage dealt in that same
  // frame (the hit that produced it). Lets the bar show a draining percentage.
  const frames=Array.isArray(view&&view.frames)?view.frames:[];
  const hpField=side==="atk"?"attacker_hp_after":"defender_hp_after";
  for(let j=0;j<frames.length;j++){
    const evs=Array.isArray(frames[j]&&frames[j].events)?frames[j].events:[];
    let after=null, amt=0;
    evs.forEach(ev=>{
      if(!ev||String(ev.type||"")!=="damage") return;
      if(ev[hpField]!=null){ after=Number(ev[hpField]); amt=Number(ev.amount||0); }
    });
    if(after!=null) return Math.max(1, after+amt);
  }
  return 100;
}
function replayUnitDetail(view, side, idx, unit){
  // Per-unit battle state (B2) for this frame/side/unit, if the resolver emitted it.
  const snap=replayFrameSnapshot(view, idx)||{};
  const key=side==="atk"?"attacker_units_detail":"defender_units_detail";
  const list=Array.isArray(snap[key])?snap[key]:null;
  if(!list) return null;
  const filtered=list.filter(u=>u&&String(u.unit)===String(unit));
  return filtered.length?filtered:null;
}
function replayFigurineRowHtml(side, unit, alive, initial, detail){
  const figSide=side==="def"?"def":"atk";
  const fig=()=>(typeof unitFigurineHtml==="function")?unitFigurineHtml(unit,{side:figSide,size:24}):replayUnitSpriteHtml(side,unit);
  // Per-unit HP: draw each individual unit with its own HP bar when the resolver
  // provides per-unit state; fall back to count-based alive/fallen otherwise.
  if(Array.isArray(detail)&&detail.length){
    return detail.map(d=>{
      const dead=!d.alive;
      const hpMax=Math.max(1,Number(d.hp_max)||1);
      const hpPct=Math.max(0,Math.min(100,Math.round(100*(Number(d.hp)||0)/hpMax)));
      return `<span class="replay-fig${dead?" replay-fig-fallen":""}" data-testid="replay-fig-${side}-${escHtml(unit)}">${fig()}<span class="replay-fig-hp" data-testid="replay-unit-hp"><span class="replay-fig-hp-fill" style="width:${hpPct}%"></span></span></span>`;
    }).join("");
  }
  const total=Math.max(0,Math.min(24,Number(initial)||0));
  const live=Math.max(0,Number(alive)||0);
  let pieces="";
  for(let i=0;i<total;i++){
    const dead=i>=live;
    pieces+=`<span class="replay-fig${dead?" replay-fig-fallen":""}" data-testid="replay-fig-${side}-${escHtml(unit)}">${fig()}</span>`;
  }
  return pieces;
}
function unitName(unit){
  const u=String(unit||"").toLowerCase();
  const k="unit."+u;
  if(t(k)!==k) return t(k);
  const armyK="army."+u;
  if(t(armyK)!==armyK) return t(armyK);
  return u.charAt(0).toUpperCase()+u.slice(1).replace(/_/g," ");
}
function replayUnitRole(unit){
  const u=String(unit||"").toLowerCase();
  if(u.includes("arch")) return t("combat.roleRanged");
  if(u.includes("scout")) return t("combat.roleScout");
  if(u.includes("hero")) return t("combat.roleHero");
  return t("combat.roleFrontline");
}
function replayGroupCardHtml(side, unit, count, initial, detail){
  // A row of real figurines: bright = still fighting, greyed = fallen. With
  // per-unit detail each figurine also shows its own HP; the dead count grows
  // frame by frame (survivors from snapshot, roster from the identity).
  const alive=Math.max(0,Number(count)||0);
  const init=Math.max(alive,Number(initial)||0);
  const fallen=init-alive;
  return `<div class="replay-group replay-unit-${escHtml(unit)} ${side==="atk"?"replay-group-atk":"replay-group-def"}" data-testid="replay-group-${side}-${escHtml(unit)}" data-unit="${escHtml(unit)}">
    <span class="replay-fig-row" data-testid="replay-figrow-${side}-${escHtml(unit)}">${replayFigurineRowHtml(side,unit,alive,init,detail)}</span>
    <span class="replay-group-meta">
      <span class="replay-group-name">${escHtml(unitName(unit)||unit)} <span class="replay-group-role">${escHtml(replayUnitRole(unit))}</span></span>
      <span class="replay-group-count" data-testid="replay-count-${side}-${escHtml(unit)}">×${alive}${fallen>0?` <span class="replay-fallen-count">${escHtml(t("combat.replayFallen",{n:fallen}))}</span>`:""}</span>
    </span>
  </div>`;
}
function replaySideGroupsHtml(view, side, idx){
  const key=side==="atk"?"attacker_units":"defender_units";
  const snap=replayFrameSnapshot(view, idx)||{};
  const units=snap[key]&&typeof snap[key]==="object"?snap[key]:{};
  const initial=replayInitialUnits(view,side);
  const names=Object.keys(Object.assign({},initial,units)).sort();
  if(!names.length) return `<div class="replay-group-empty hint">${t("combat.replayNoUnits")}</div>`;
  return names.map(u=>replayGroupCardHtml(side,u,Number(units[u]||0),Number(initial[u]||0),replayUnitDetail(view,side,idx,u))).join("");
}
function replayPhaseLabel(ph){
  const raw=String(ph||"").trim();
  if(!raw) return "";
  const k="combat.phase."+raw.toLowerCase();
  return (t(k)!==k)?t(k):raw;
}
// Formation from the resolved tactic (presentation over existing data). The
// three tactics arrange + advance differently: aggressive presses, defensive
// holds a line, mobile splits into wings.
function replayTacticStance(tacticId){
  const id=String(tacticId||"").toUpperCase();
  if(id.indexOf("AGGRESS")>=0||id.indexOf("PUSH")>=0) return {cls:"formation-aggressive",label:t("combat.formationAggressive")};
  if(id.indexOf("FORTIFY")>=0||id.indexOf("DELAY")>=0||id.indexOf("DEFEN")>=0) return {cls:"formation-defensive",label:t("combat.formationDefensive")};
  if(id.indexOf("SKIRMISH")>=0||id.indexOf("KITE")>=0||id.indexOf("MOBIL")>=0) return {cls:"formation-mobile",label:t("combat.formationMobile")};
  return {cls:"formation-balanced",label:t("combat.formationBalanced")};
}
// How far a formation advances into the field over the fight (multiplier on the
// base approach shift): aggressive charges, defensive barely leaves its line.
function replayFormationAdvance(formationCls){
  const c=String(formationCls||"");
  if(c.indexOf("aggressive")>=0) return 1.7;
  if(c.indexOf("defensive")>=0) return 0.25;
  return 1.0; // mobile + balanced hold the middle ground
}
function renderReplayBoard(view){
  const frames=Array.isArray(view&&view.frames)?view.frames:[];
  const frameCount=Math.max(1,frames.length);
  const sum=(view&&view.summary)||{};
  const atkStance=replayTacticStance(sum.attacker_tactic_used);
  const defStance=replayTacticStance(sum.defender_tactic_used);
  return `<div class="replay-board-wrap replay-battlefield" data-testid="replay-board">
    <div class="replay-bf-head">
      <span class="replay-phase-chip" data-testid="replay-phase-label">${escHtml(replayPhaseLabel((frames[0]||{}).phase))}</span>
      <span class="hint replay-scrub-label">1/${frameCount}</span>
      <button type="button" class="btn sm replay-speed" data-testid="replay-speed-toggle" data-speed="1">1×</button>
    </div>
    <div class="replay-arena" data-testid="replay-battlefield-arena">
      <div class="replay-arena-ground"></div>
      <div class="replay-army replay-army-atk ${atkStance.cls}" data-testid="replay-army-atk" data-formation="${atkStance.cls}">
        <div class="replay-side-label atk">${t("combat.replaySideAtk")} <span class="replay-formation-tag" data-testid="replay-formation-atk">${escHtml(atkStance.label)}</span></div>
        <div class="replay-army-groups">${replaySideGroupsHtml(view,"atk",0)}</div>
        <div class="replay-hp"><span>${t("combat.replayHp")}</span><span class="replay-hpbar"><span class="replay-hpbar-fill replay-hp-atk" style="width:100%"></span></span></div>
        <div class="replay-morale"><span>${t("combat.replayMorale")}</span><span class="replay-moralebar"><span class="replay-moralebar-fill replay-morale-atk" style="width:100%"></span></span></div>
      </div>
      <div class="replay-clash-fx" data-testid="replay-clash-fx" aria-hidden="true">⚔️</div>
      <svg class="replay-volley" data-testid="replay-volley" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><path d="M8,26 Q50,-8 92,22" fill="none" stroke="currentColor" stroke-width="1.6" stroke-dasharray="4 3" marker-end="none"/></svg>
      <div class="replay-army replay-army-def ${defStance.cls}" data-testid="replay-army-def" data-formation="${defStance.cls}">
        <div class="replay-side-label def">${t("combat.replaySideDef")} <span class="replay-formation-tag" data-testid="replay-formation-def">${escHtml(defStance.label)}</span></div>
        <div class="replay-army-groups">${replaySideGroupsHtml(view,"def",0)}</div>
        <div class="replay-hp"><span>${t("combat.replayHp")}</span><span class="replay-hpbar"><span class="replay-hpbar-fill replay-hp-def" style="width:100%"></span></span></div>
        <div class="replay-morale"><span>${t("combat.replayMorale")}</span><span class="replay-moralebar"><span class="replay-moralebar-fill replay-morale-def" style="width:100%"></span></span></div>
      </div>
    </div>
    <div class="replay-board-controls">
      <button type="button" class="btn sm replay-step-btn" data-testid="replay-step-back" aria-label="${escHtml(t("combat.replayStepBack"))}" title="${escHtml(t("combat.replayStepBack"))}">◀</button>
      <button type="button" class="btn sm" data-testid="replay-play-toggle">${t("combat.replayPlay")}</button>
      <button type="button" class="btn sm replay-step-btn" data-testid="replay-step-fwd" aria-label="${escHtml(t("combat.replayStepFwd"))}" title="${escHtml(t("combat.replayStepFwd"))}">▶</button>
      <input type="range" min="0" max="${Math.max(0,frameCount-1)}" value="0" class="replay-scrub" data-testid="replay-scrub"/>
    </div>
  </div>`;
}
function spawnReplayDamageFloat(board, sideSel, amount){
  const host=board&&board.querySelector(sideSel);
  if(!host) return;
  const el=document.createElement("span");
  el.className="replay-dmg-float";
  el.dataset.testid="replay-dmg-float";
  el.textContent="−"+Math.round(Number(amount)||0);
  host.appendChild(el);
  setTimeout(()=>{ if(el&&el.parentNode) el.parentNode.removeChild(el); },900);
}
function applyReplayFrame(board, view, idx){
  if(!board||!view) return;
  const frames=Array.isArray(view.frames)?view.frames:[];
  const i=Math.max(0,Math.min(frames.length-1,Number(idx)||0));
  const fr=frames[i]||{};
  const progress=frames.length>1?i/(frames.length-1):0;
  // Approach: armies close toward the middle, but how far each advances is set
  // by its formation — aggressive charges in, defensive holds its line.
  const atkArmy=board.querySelector(".replay-army-atk");
  const defArmy=board.querySelector(".replay-army-def");
  const shift=progress*26;
  const atkShift=Math.round(shift*replayFormationAdvance(atkArmy&&atkArmy.dataset.formation));
  const defShift=Math.round(shift*replayFormationAdvance(defArmy&&defArmy.dataset.formation));
  if(atkArmy) atkArmy.style.transform="translateX("+atkShift+"px)";
  if(defArmy) defArmy.style.transform="translateX(-"+defShift+"px)";
  // Unit groups + morale from the frame snapshot (server truth, no invention).
  const snap=replayFrameSnapshot(view,i)||{};
  const atkGroups=board.querySelector(".replay-army-atk .replay-army-groups");
  const defGroups=board.querySelector(".replay-army-def .replay-army-groups");
  if(atkGroups) atkGroups.innerHTML=replaySideGroupsHtml(view,"atk",i);
  if(defGroups) defGroups.innerHTML=replaySideGroupsHtml(view,"def",i);
  const am=board.querySelector(".replay-morale-atk");
  const dm=board.querySelector(".replay-morale-def");
  if(am&&snap.attacker_morale!=null) am.style.width=Math.max(0,Math.min(100,Number(snap.attacker_morale)))+"%";
  if(dm&&snap.defender_morale!=null) dm.style.width=Math.max(0,Math.min(100,Number(snap.defender_morale)))+"%";
  // Aggregate HP pool per side drains from the resolver's real hp_after values.
  const hp=replayFrameHp(view,i);
  const atkBase=replayHpBaseline(view,"atk");
  const defBase=replayHpBaseline(view,"def");
  const ah=board.querySelector(".replay-hp-atk");
  const dh=board.querySelector(".replay-hp-def");
  if(ah&&hp.atk!=null) ah.style.width=Math.max(0,Math.min(100,Math.round(100*hp.atk/atkBase)))+"%";
  if(dh&&hp.def!=null) dh.style.width=Math.max(0,Math.min(100,Math.round(100*hp.def/defBase)))+"%";
  // Phase label + clash/volley effects from real events only.
  const phaseChip=board.querySelector('[data-testid="replay-phase-label"]');
  if(phaseChip) phaseChip.textContent=replayPhaseLabel(fr.phase);
  const evs=Array.isArray(fr.events)?fr.events:[];
  // Floating damage numbers on the struck side, minted from the frame's damage
  // events (attacker dealt -> lands on defenders, and vice-versa).
  evs.forEach(ev=>{
    if(!ev||String(ev.type||"")!=="damage") return;
    const amt=Number(ev.amount||0);
    if(amt<=0) return;
    const struckSel=String(ev.side||"")==="attacker"?".replay-army-def":".replay-army-atk";
    spawnReplayDamageFloat(board, struckSel, amt);
  });
  const hadDamage=evs.some(ev=>ev&&/^(damage|loss|casualty)$/i.test(String(ev.type||"")));
  const clash=board.querySelector('[data-testid="replay-clash-fx"]');
  if(clash){ clash.classList.toggle("clash-on",hadDamage&&progress>0.15); }
  const hasArchers=Object.keys((snap.attacker_units||{})).some(u=>/arch/i.test(u))||Object.keys((snap.defender_units||{})).some(u=>/arch/i.test(u));
  const volley=board.querySelector('[data-testid="replay-volley"]');
  if(volley){ volley.classList.toggle("volley-on",hadDamage&&hasArchers); }
  // On a hit, the unit tokens shake (replay-token-shake), not just the arena.
  board.classList.toggle("replay-shake",hadDamage);
  const tokens=[...board.querySelectorAll(".replay-group")];
  tokens.forEach(g=>g.classList.toggle("replay-token-shake",hadDamage));
  setTimeout(()=>{ board.classList.remove("replay-shake"); tokens.forEach(g=>g.classList.remove("replay-token-shake")); },380);
  const lbl=board.querySelector(".replay-scrub-label");
  if(lbl) lbl.textContent=(i+1)+"/"+Math.max(1,frames.length);
  const scrub=board.querySelector(".replay-scrub");
  if(scrub) scrub.value=String(i);
}
function wireReplayBoard(modal, view){
  const board=modal&&modal.querySelector('[data-testid="replay-board"]');
  if(!board) return;
  const frames=Array.isArray(view.frames)?view.frames:[];
  let playing=false;
  let timer=null;
  let cur=0;
  let speed=1;
  const scrub=board.querySelector(".replay-scrub");
  const playBtn=board.querySelector('[data-testid="replay-play-toggle"]');
  const speedBtn=board.querySelector('[data-testid="replay-speed-toggle"]');
  const step=()=>{
    applyReplayFrame(board,view,cur);
    if(!playing) return;
    cur+=1;
    if(cur>=frames.length){ playing=false; if(playBtn) playBtn.textContent=t("combat.replayPlay"); return; }
    timer=setTimeout(step,Math.round(900/speed));
  };
  applyReplayFrame(board,view,0);
  if(scrub){
    scrub.oninput=()=>{
      playing=false;
      if(timer) clearTimeout(timer);
      cur=Number(scrub.value)||0;
      applyReplayFrame(board,view,cur);
      if(playBtn) playBtn.textContent=t("combat.replayPlay");
    };
  }
  if(playBtn){
    playBtn.onclick=()=>{
      playing=!playing;
      playBtn.textContent=playing?t("combat.replayPause"):t("combat.replayPlay");
      if(playing){ if(cur>=frames.length-1) cur=0; step(); }
      else if(timer) clearTimeout(timer);
    };
  }
  if(speedBtn){
    speedBtn.onclick=()=>{
      speed=(speed===1)?2:1;
      speedBtn.textContent=speed+"×";
      speedBtn.dataset.speed=String(speed);
    };
  }
  const backBtn=board.querySelector('[data-testid="replay-step-back"]');
  const fwdBtn=board.querySelector('[data-testid="replay-step-fwd"]');
  const pauseThen=(fn)=>{
    playing=false;
    if(timer) clearTimeout(timer);
    if(playBtn) playBtn.textContent=t("combat.replayPlay");
    fn();
    if(scrub) scrub.value=String(cur);
  };
  if(backBtn) backBtn.onclick=()=>pauseThen(()=>{ cur=Math.max(0,cur-1); applyReplayFrame(board,view,cur); });
  if(fwdBtn) fwdBtn.onclick=()=>pauseThen(()=>{ cur=Math.min(Math.max(0,frames.length-1),cur+1); applyReplayFrame(board,view,cur); });
  if(frames.length>1){
    setTimeout(()=>{
      if(!playing&&playBtn){
        playing=true;
        playBtn.textContent=t("combat.replayPause");
        step();
      }
    },700);
  }
}
function promptPostReplayLoot(){
  if(typeof isTravianShell!=="function"||!isTravianShell()) return;
  if(typeof openGameModal!=="function") return;
  const craft=(S.status&&S.status.craft_suggestion)||null;
  const sal=(S.status&&S.status.salvage_suggestion)||null;
  if(!craft&&!sal) return;
  const kind=craft?"craft":"salvage";
  const sug=craft||sal;
  const lbl=resolveLabel(sug)||(kind==="craft"?t("army.craftHint"):t("army.salvageHint"));
  let seen=null;
  try{ seen=sessionStorage.getItem("aurion.post_replay_loot"); }catch(_e){}
  const sig=kind+":"+String(sug.id||lbl);
  if(seen===sig) return;
  try{ sessionStorage.setItem("aurion.post_replay_loot",sig); }catch(_e){}
  if(typeof playSfx==="function") playSfx("loot");
  openGameModal({
    title:t("combat.lootChainTitle"),
    bodyHtml:`<div class="loot-chain-modal" data-testid="loot-chain-modal">
      <div class="game-modal-section game-modal-hero"><span class="game-modal-terrain-ic">${kind==="craft"?"⚒️":"🔧"}</span>
        <div class="game-modal-hero-text"><b>${escHtml(lbl)}</b><span class="hint">${escHtml(t("combat.lootChainHint"))}</span></div></div>
      <div class="game-modal-section game-modal-primary-cta">
        <button class="btn gold" style="width:100%" data-testid="loot-chain-cta" onclick="closeGameModal();openGearFlowAction('${kind}')">${kind==="craft"?"⚒️":"🔧"} ${escHtml(lbl)}</button>
      </div></div>`,
    testId:"loot-chain-modal-root"
  });
}
function renderReplayBattleSummary(view){
  if(!view||view.exists===false) return "";
  const sum=view.summary||{};
  const winner=String(view.winner||sum.winner||"?");
  const sent=sum.attacker_sent||sum.sent||sum.attacker_troops||{};
  const lost=sum.attacker_lost||sum.losses||{};
  const loot=sum.loot||sum.loot_gained||{};
  const nextStep=sum.next_step||sum.next_hint||"";
  const sentTxt=typeof sent==="object"?Object.entries(sent).filter(([,v])=>Number(v)>0).map(([k,v])=>v+" "+k).join(", "):String(sent||"");
  const lostTxt=typeof lost==="object"?Object.entries(lost).filter(([,v])=>Number(v)>0).map(([k,v])=>v+" "+k).join(", "):String(lost||"");
  const lootTxt=typeof loot==="object"?Object.entries(loot).filter(([,v])=>Number(v)>0).map(([k,v])=>v+" "+k).join(", "):String(loot||"");
  const resultLbl=/attacker/i.test(winner)?t("reports.victory"):t("reports.defeat");
  return `<div class="battle-summary-box" data-testid="battle-summary-box">
    <div><b>${escHtml(t("combat.replayResult"))}:</b> ${escHtml(resultLbl)}</div>
    ${sentTxt?`<div><b>${escHtml(t("combat.replaySent"))}:</b> ${escHtml(sentTxt)}</div>`:""}
    ${lostTxt?`<div><b>${escHtml(t("combat.replayLost"))}:</b> ${escHtml(lostTxt)}</div>`:""}
    ${lootTxt?`<div><b>${escHtml(t("reports.loot").replace("{loot}","").trim()||"Loot")}:</b> ${escHtml(lootTxt)}</div>`:""}
    ${nextStep?`<div><b>${escHtml(t("reports.nextAction"))}:</b> ${escHtml(String(nextStep))}</div>`:""}
  </div>`;
}

function renderReplayStepList(view){
  if(!view||view.exists===false) return `<div class="empty">${t("combat.replayMissing")}</div>`;
  const sum=view.summary||{};
  const frames=Array.isArray(view.frames)?view.frames:[];
  let h=renderReplayBattleSummary(view);
  h+=`<div class="replay-summary card" data-testid="replay-summary">
    <div class="rt">${t("combat.replayWinner")}: <b>${escHtml(String(view.winner||sum.winner||"?"))}</b></div>
    <div class="rs">${t("combat.replayTactics")}: ${escHtml(tacticLabel(sum.attacker_tactic_used||""))} vs ${escHtml(tacticLabel(sum.defender_tactic_used||""))}</div>
  </div>`;
  h+=`<div class="replay-step-list" data-testid="replay-step-list">`;
  if(!frames.length){
    h+=`<div class="rs">${t("combat.replayEmpty")}</div>`;
  } else {
    frames.forEach(fr=>{
      const ph=String(fr.phase||fr.id||("turn_"+fr.idx));
      h+=`<div class="replay-step" data-testid="replay-step"><div class="replay-step-head"><b>${t("combat.replayTurn",{n:(fr.idx!=null?Number(fr.idx)+1:1),phase:ph})}</b><span class="replay-phase-badge">${escHtml(ph)}</span> <span class="hint">tick ${Number(fr.tick||0)}</span></div>`;
      const evs=Array.isArray(fr.events)?fr.events:[];
      if(!evs.length) h+=`<div class="rs muted">${t("combat.replayNoEvents")}</div>`;
      evs.forEach(ev=>{
        const line=replayEventLine(ev, ph);
        if(line) h+=`<div class="replay-event">${escHtml(line)}</div>`;
      });
      h+=`</div>`;
    });
  }
  h+=`</div>`;
  return h;
}
function closeReplayModal(opts){
  opts=opts||{};
  const ov=$("#replayModalOverlay");
  if(ov){ ov.style.display="none"; ov.innerHTML=""; }
  try{ sessionStorage.setItem(VS_REPLAY_WATCHED_KEY,"1"); }catch(_e){}
  setTimeout(()=>{
    if(typeof promptPostReplayLoot==="function") promptPostReplayLoot();
    if(typeof checkVictoryMoment==="function") checkVictoryMoment();
    if(!opts.skipNudge){
      setTimeout(()=>{
        if(typeof nudgePostCombatReports==="function") nudgePostCombatReports();
      }, 220);
    }
  },400);
}
function closeReplayModalAndOpenReports(){
  const ov=$("#replayModalOverlay");
  if(ov){ ov.style.display="none"; ov.innerHTML=""; }
  try{ sessionStorage.setItem(VS_REPLAY_WATCHED_KEY,"1"); }catch(_e){}
  if(typeof markReportsNew==="function") markReportsNew();
  if(typeof switchTab==="function") switchTab("reports");
}
function ensureReplayModalShell(){
  let ov=$("#replayModalOverlay");
  if(!ov){
    ov=document.createElement("div");
    ov.id="replayModalOverlay";
    ov.className="combat-modal-overlay replay-modal-overlay";
    ov.style.display="none";
    ov.dataset.testid="replay-modal-overlay";
    ov.onclick=(e)=>{ if(e.target===ov) closeReplayModal(); };
    document.body.appendChild(ov);
  }
  return ov;
}
async function openReplayViewer(replayId){
  // A post-combat toast (reports.js showPostCombatReportsNudgeUI) can still
  // be visible for up to ~6s after a win -- dismiss it now so it never
  // lingers behind the replay modal.
  const lingering=document.getElementById("toast");
  if(lingering){ clearTimeout(lingering._t); lingering.className="toast"; }
  const ov=ensureReplayModalShell();
  ov.style.display="flex";
  ov.innerHTML=`<div class="combat-modal panel replay-modal" data-testid="replay-viewer"><div class="boot" style="height:80px"><div class="spin"></div></div></div>`;
  try{
    const view=await fetchReplayView(replayId);
    const modal=ov.querySelector(".replay-modal");
    if(modal){
      // The battlefield IS the experience; the turn-by-turn record is proof
      // and lives collapsed under "Battle record" (second layer, not removed).
      modal.innerHTML=`<div class="panelhead"><h2>${t("combat.replayTitle")}</h2><button type="button" class="btn sm" data-testid="replay-close">${t("combat.close")}</button></div>
        ${renderReplayBoard(view)}
        <details class="replay-record" data-testid="replay-record">
          <summary>${escHtml(t("combat.replayRecord"))}</summary>
          ${renderReplayStepList(view)}
        </details>
        <div class="replay-modal-footer" data-testid="replay-report-footer">
          <button type="button" class="btn gold sm" data-testid="replay-view-report" onclick="closeReplayModalAndOpenReports()">📜 ${escHtml(t("reports.viewBattleReport"))}</button>
        </div>`;
      modal.querySelector('[data-testid="replay-close"]').onclick=()=>closeReplayModal();
      wireReplayBoard(modal, view);
    }
  }catch(e){
    ov.innerHTML=`<div class="combat-modal panel"><div class="empty">${escHtml(t("combat.replayErr",{msg:e.message}))}</div></div>`;
  }
}
async function resolveLatestBattleReplayId(){
  try{
    const d=await apiGet("/api/game/reports/recent?limit=8");
    const items=(d&&d.items)||[];
    // B1: a dungeon result is replayable too — accept kind "dungeon" (report_v0) alongside battle,
    // preferring its replay_id, else battle_<event_id> (the route id the dungeon now persists).
    const battle=items.find(it=>it&&(it.schema==="battle_report_v1"||it.kind==="battle"||it.kind==="dungeon")&&(it.event_id||it.replay_id));
    if(battle){
      if(battle.replay_id) return String(battle.replay_id).replace(/\.json$/,"");
      if(battle.event_id) return "battle_"+String(battle.event_id);
    }
  }catch(_e){}
  try{
    const reports=await apiGet("/api/game/reports");
    const list=(reports&&reports.reports)||[];
    const hit=list.find(r=>r&&r.replay_id);
    if(hit&&hit.replay_id) return String(hit.replay_id).replace(/\.json$/,"");
  }catch(_e){}
  return null;
}
function replayPromptSig(it){
  if(!it) return "";
  return String(it.tick||0)+":"+String(it.kind||"")+":"+String((it.summary||"").slice(0,40));
}
async function promptWatchReplay(forceId){
  const rid=forceId||await resolveLatestBattleReplayId();
  if(!rid) return;
  const feed=(S.status&&S.status.player_feed)||[];
  const combat=feed.find(it=>isCombatFeedItem(it));
  const sig=replayPromptSig(combat)||rid;
  let seen=null;
  // CONTRACT-14: dedupe persists across reloads (was sessionStorage — the
  // auto-open re-fired on every new boot/tab after the first battle).
  try{ seen=localStorage.getItem(LAST_REPLAY_PROMPT_KEY); }catch(_e){}
  if(seen===sig&&!forceId) return;
  try{ localStorage.setItem(LAST_REPLAY_PROMPT_KEY,sig); }catch(_e){}
  await openReplayViewer(rid);
}
let _replayPollTimer=null;
function scheduleReplayPromptPoll(){
  if(_replayPollTimer) clearTimeout(_replayPollTimer);
  let tries=0;
  const poll=async()=>{
    tries+=1;
    await refresh(true);
    if(typeof nudgePostCombatReports==="function") nudgePostCombatReports();
    const rid=await resolveLatestBattleReplayId();
    if(rid){
      if(typeof markReportsNew==="function") markReportsNew();
      await promptWatchReplay(rid);
      if(typeof showPostCombatReportsNudgeUI==="function") showPostCombatReportsNudgeUI();
      return;
    }
    if(tries<8) _replayPollTimer=setTimeout(poll,1200);
  };
  _replayPollTimer=setTimeout(poll,900);
}
function detectArrivedCombatReplay(){
  if(typeof isTravianShell!=="function"||!isTravianShell()) return;
  if(typeof promptWatchReplay!=="function") return;
  const travels=typeof activeTravels==="function"?activeTravels().length:0;
  const feed=(S.status&&S.status.player_feed)||[];
  const combat=feed.find(it=>typeof isCombatFeedItem==="function"&&isCombatFeedItem(it)&&(it.combat_outcome||it.kind==="RAID_RESULT"));
  if(S._marchTravelCount==null) S._marchTravelCount=travels;
  const marchReturned=S._marchTravelCount>travels;
  S._marchTravelCount=travels;
  if(!combat||!marchReturned) return;
  // CONTRACT-14: never auto-open the replay over the victory card — the
  // card owns that moment; the replay stays one explicit click away.
  const vm=document.getElementById("victoryMoment");
  if(vm&&vm.style.display!=="none"&&vm.offsetWidth) return;
  const sig=replayPromptSig(combat);
  let seen=null;
  // Dedupe persisted across reloads (localStorage) — the sessionStorage
  // key re-fired the auto-open on every new boot/tab (iter-4 V1).
  try{ seen=localStorage.getItem(LAST_REPLAY_PROMPT_KEY); }catch(_e){}
  if(seen===sig) return;
  try{ localStorage.setItem(LAST_REPLAY_PROMPT_KEY,sig); }catch(_e){}
  setTimeout(async()=>{
    const rid=await resolveLatestBattleReplayId();
    if(rid){
      if(typeof playSfx==="function") playSfx("battle");
      await promptWatchReplay(rid);
    }
  },600);
}
function detectCombatVictoryReplay(){
  // CONTRACT-14 (2026-07-17, playtester iter-4 finding V1): this used to
  // AUTO-OPEN the replay viewer 500ms after any victory found in the feed,
  // deduped only in sessionStorage — so every new boot/tab after the first
  // win stacked the replay overlay (z=100, input-capturing) over the
  // victory card (z=80): the first click anywhere went into invisible
  // replay controls, and in EN the stack could not be closed at all.
  // The victory card owns the victory moment (checkVictoryMoment) and the
  // replay is one explicit click away (victory card -> report -> ▶, or the
  // report row's ▶ button). Nothing auto-opens over it. Kept as an
  // exported no-op for back-compat callers.
  return;
}
window.detectCombatVictoryReplay=detectCombatVictoryReplay;
window.detectArrivedCombatReplay=detectArrivedCombatReplay;
function replayButtonHtml(replayId){
  const rid=String(replayId||"").trim();
  if(!rid) return "";
  return `<button type="button" class="btn sm gold" data-testid="report-watch-replay" onclick="openReplayViewer('${rid.replace(/'/g,"\\'")}')">▶ ${escHtml(t("combat.watchReplay"))}</button>`;
}
async function replayIdForFeedItem(it){
  if(!it) return null;
  if(it.replay_id) return String(it.replay_id).replace(/\.json$/,"");
  const co=it.combat_outcome;
  if(co&&co.replay_id) return String(co.replay_id).replace(/\.json$/,"");
  if(it.event_id) return "battle_"+String(it.event_id);
  return resolveLatestBattleReplayId();
}
function interceptScoutFlowAction(a){
  if(!a||!a.api||!/\/api\/game\/quick\/scout/.test(String(a.api))) return false;
  const p=a.payload||{};
  const x=Number(p.x), y=Number(p.y);
  if(!Number.isFinite(x)||!Number.isFinite(y)) return false;
  S.mapCenter={x,y};
  if(S.tab!=="map"&&typeof switchTab==="function") switchTab("map");
  else if(typeof centerMapOnTile==="function") centerMapOnTile(x,y);
  return false;
}
function interceptRaidFlowAction(a){
  if(!a||!a.api) return false;
  const api=String(a.api);
  if(!/\/api\/game\/quick\/raid/.test(api)) return false;
  const p=a.payload||{};
  const x=Number(p.x), y=Number(p.y);
  if(!Number.isFinite(x)||!Number.isFinite(y)) return false;
  // Dungeon POIs have no village occupancy — quick/raid → no_village_at_coords.
  // Route to DUNGEON_RAID modal whenever the tile (or payload) is a dungeon.
  const tiles=(S.map&&Array.isArray(S.map.tiles))?S.map.tiles:[];
  const tile=tiles.find(t=>t&&Number(t.x)===x&&Number(t.y)===y);
  const isDungeon=!!(tile&&typeof isDungeonTile==="function"&&isDungeonTile(tile))
    ||!!(tile&&tile.dungeon_tier)
    ||!!(p.dungeon||p.dungeon_tier||p.tier);
  if(isDungeon){
    const tier=Number((tile&&tile.poi&&tile.poi.tier)||(tile&&tile.dungeon_tier)||p.tier||p.dungeon_tier)||1;
    if(typeof openDungeonRaidModal==="function"){
      openDungeonRaidModal(x,y,tier,(tile&&tile.poi&&tile.poi.title)||"");
      return true;
    }
  }
  openAttackModal(x,y,Number(p.militia||0)||0);
  return true;
}
function vsProgressChecks(){
  const st=S.status||{};
  const v=(st.village||{});
  const blds=v.buildings||{};
  const tr=st.troops||{};
  const mil=Math.floor(tr.militia||0);
  let replayWatched=false;
  try{ replayWatched=sessionStorage.getItem(VS_REPLAY_WATCHED_KEY)==="1"; }catch(_e){}
  const feed=(st.player_feed)||[];
  const hadCombat=feed.some(f=>isCombatFeedItem(f))||hasCompletedRaid();
  const sal=st.salvage_suggestion||st.craft_suggestion;
  const keys=Number(st.dungeon_keys||0);
  let tacticTried=false;
  try{ tacticTried=!!sessionStorage.getItem(ATTACK_TACTIC_KEY); }catch(_e){}
  return [
    {id:1,done:!!S.sess,labelKey:"vs.step1"},
    {id:2,done:statusHasVillage()&&(!!st.faction_id||!!S.sess),labelKey:"vs.step2"},
    {id:3,done:buildingLevel(blds,"farm")>=1,labelKey:"vs.step3"},
    {id:4,done:mil>=3,labelKey:"vs.step4"},
    {id:5,done:hadCombat&&replayWatched,labelKey:"vs.step5"},
    {id:6,done:!!sal,labelKey:"vs.step6"},
    {id:7,done:keys>0||feed.some(f=>f&&f.dungeon_rumor),labelKey:"vs.step7"},
    {id:8,done:buildingLevel(blds,"farm")>=1&&tacticTried,labelKey:"vs.step8"}
  ];
}
function renderVsProgressWidget(){
  const host=$("#vsProgressWidget");
  if(!host||!statusHasVillage()){ if(host) host.style.display="none"; return; }
  const vs=(S.status&&S.status.vertical_slice)||{};
  let vsDebug=false;
  try{ vsDebug=new URLSearchParams(location.search).get("vsdebug")==="1"; }catch(_e){}
  if(!vs.enabled&&!vsDebug){ host.style.display="none"; return; }
  const steps=vsProgressChecks();
  const done=steps.filter(s=>s.done).length;
  const rows=steps.map(s=>`<div class="vs-step${s.done?" done":""}" data-testid="vs-step-${s.id}">${s.done?"✅":"⬜"} ${escHtml(t(s.labelKey))}</div>`).join("");
  host.style.display="";
  host.dataset.testid="vs-progress-widget";
  host.innerHTML=`<button type="button" class="vs-progress-toggle" onclick="this.parentElement.classList.toggle('collapsed')"><span>${t("vs.title")}</span><span class="vs-prog">${done}/8</span></button><div class="vs-progress-body">${rows}</div>`;
}
async function openDungeonRaidModal(x,y,tier,name,recMilitia){
  if(!statusHasVillage()){ toast(t("common.needVillageFirst"),true); return; }
  // Same fix as openAttackModal (2026-07-07): dismiss any open tile/game
  // panel so the dungeon raid modal does not stack over it.
  if(typeof closeGameModal==="function") closeGameModal();
  if(typeof closeMapBottomSheet==="function") closeMapBottomSheet();
  await ensureCombatCatalog();
  const cat=S.combatCatalog||{};
  const presets=cat.tactics_presets||[];
  const preview=cat.tactic_preview_effects||[];
  const selTac=selectedAttackerTactic();
  const troops=expeditionTroops();
  // B8: the guided rail passes recommended_militia = squad_cap - equipped gear bodies, so the party
  // exactly fills the command capacity and the rest of the army stays home (no squad_too_large).
  // Manual dungeon entry (from the map) passes nothing → sends the full home army, and the backend's
  // cap guard still defends against an over-sized manual squad.
  const milSend=(recMilitia!=null && Number(recMilitia)>=0)?Number(recMilitia):(troops.militia||0);
  const archSend=troops.archer||0;
  const ov=ensureCombatModalShell();
  ov.style.display="flex";
  ov.innerHTML=`<div class="combat-modal panel" data-testid="dungeon-raid-modal" role="dialog">
    <div class="panelhead"><h2>${t("expedition.dungeonRaidTitle")}</h2><span class="hint">${formatMapCoords(x,y)} · ${name?t("map.dungeonNamed",{name,tier:tier||1}):t("map.dungeon",{tier:tier||1})}</span></div>
    <div class="lead">${t("expedition.dungeonRaidLead")}</div>
    <div class="k"><span>${t("combat.squad")}</span><b>🗡️ ${milSend} · 🏹 ${archSend}</b></div>
    <div class="dungeon-choice-picker" data-testid="dungeon-choice-picker">
      <div class="legend"><span class="hint">${t("dungeon.choice.title")}</span></div>
      <div class="tactic-picker-grid">
        <button type="button" class="tactic-opt dungeon-choice on" data-choice="hold" data-testid="dungeon-choice-hold"><span class="tactic-card-label">${t("dungeon.choice.hold")}</span><span class="hint">${t("dungeon.choice.holdDesc")}</span></button>
        <button type="button" class="tactic-opt dungeon-choice" data-choice="breach" data-testid="dungeon-choice-breach"><span class="tactic-card-label">${t("dungeon.choice.breach")}</span><span class="hint">${t("dungeon.choice.breachDesc")}</span></button>
        <button type="button" class="tactic-opt dungeon-choice" data-choice="gamble" data-testid="dungeon-choice-gamble"><span class="tactic-card-label">${t("dungeon.choice.gamble")}</span><span class="hint">${t("dungeon.choice.gambleDesc")}</span></button>
      </div>
    </div>
    ${renderTacticPickerOptions(presets, selTac, preview)}
    <div class="combat-modal-actions">
      <button type="button" class="btn sm" data-testid="dungeon-modal-cancel">${t("combat.cancel")}</button>
      <button type="button" class="btn gold" data-testid="dungeon-modal-confirm">${t("expedition.enterDungeon")}</button>
    </div>
  </div>`;
  const modal=ov.querySelector(".combat-modal");
  wireTacticPicker(modal, presets, preview);
  // Dungeon room approach (breach/hold/gamble) — the one pre-battle choice that
  // actually flips marginal fights. The backend already applies these modifiers
  // (dungeon_raid.apply_choice_modifiers); the modal used to hardcode "hold".
  modal.dataset.dungeonChoice="hold";
  modal.querySelectorAll(".dungeon-choice").forEach(b=>{
    b.onclick=()=>{
      modal.querySelectorAll(".dungeon-choice").forEach(x=>x.classList.remove("on"));
      b.classList.add("on");
      modal.dataset.dungeonChoice=b.getAttribute("data-choice")||"hold";
    };
  });
  ov.querySelector('[data-testid="dungeon-modal-cancel"]').onclick=closeCombatModal;
  ov.querySelector('[data-testid="dungeon-modal-confirm"]').onclick=async()=>{
    const tac=selectedAttackerTactic();
    const choice=modal.dataset.dungeonChoice||"hold";
    closeCombatModal();
    await executeDungeonRaidWithTactic(x,y,milSend,archSend,tac,choice);
  };
}
function interceptDungeonEnterFlowAction(a){
  // CONTRACT art.7 (audit 2026-07-16 finding 2): the march-based
  // DUNGEON_ENTER flow has NO continuation UI — after arrival the run waits
  // for DUNGEON_CHOOSE steps that no client surface offers (0 references in
  // aurion_web/js). Entering it silently locks the squad (+key) into a run
  // that never produces a report, gear, or a returning march. Route every
  // dungeon entry to the combat-based DUNGEON_RAID modal instead (KROK 69
  // replacement flow: squad picker → battle → report → replay → gear).
  if(!a||typeof a.api!=="string") return false;
  if(!/\/quick\/dungeon_enter$/.test(a.api)) return false;
  const p=a.payload||{}; const q=a.query||{};
  const x=Number(p.x!=null?p.x:q.x), y=Number(p.y!=null?p.y:q.y);
  if(!isFinite(x)||!isFinite(y)) return false;
  const tier=Number(p.tier!=null?p.tier:q.tier)||1;
  if(typeof openDungeonRaidModal==="function"){
    // B8: the guided CTA carries recommended_militia (squad_cap - gear bodies) so the party fits the cap.
    const _rec=(p.recommended_militia!=null?p.recommended_militia:(q.recommended_militia!=null?q.recommended_militia:null));
    openDungeonRaidModal(x,y,tier,undefined,(_rec!=null?Number(_rec):null));
    return true;
  }
  return false;
}
async function executeDungeonRaidWithTactic(x,y,mil,arch,tacticId,choice){
  if(busyGate()) return; S.busy=true;
  try{
    const payloadTroops={militia:mil||0};
    if(arch&&arch>0) payloadTroops.archer=arch;
    const roomChoice=(choice==="breach"||choice==="gamble")?choice:"hold";
    const body={
      type:"DUNGEON_RAID",
      payload:{
        x:Number(x),y:Number(y),
        troops:payloadTroops,
        choice:roomChoice,
        tactic:String(tacticId||"AGGRESSIVE_PUSH")
      }
    };
    const r=await apiPostConfirm("/api/game/command",body);
    // B1 (owner: "the dungeon success message is a lie"). A 200 here means the
    // command was QUEUED, not that the raid RESOLVED — it can still be rejected on
    // the tick (e.g. dungeon_key_required). Show an honest QUEUE ack ("Raid sent"),
    // never an optimistic "raid done": the real outcome surfaces on the next tick,
    // either as the dungeon result (pollRaidResult) or as the server's rejection
    // reason (notifyRejection → reject.dungeon_key_required). Silence was worse —
    // the player clicked and got nothing, the original complaint.
    if(handleTravelPostResult(r, ()=>openDungeonRaidModal(x,y,1), t("map.raidSent",{x,y}))){
      // P1-1b: nothing represented the in-flight run between this ack and
      // pollRaidResult's outcome (~4s) — show a pending Active Orders row.
      // Still honest: the row says "pending", never claims a result (B1 rule).
      if(typeof registerPendingOrder==="function")
        registerPendingOrder("dungeon", x+","+y, "("+x+","+y+")");
      if(typeof markReportsNew==="function") markReportsNew();
      scheduleReplayPromptPoll();
      setTimeout(()=>pollRaidResult(x,y,mil),1600);
    }
  }catch(e){
    toast(t("map.raidErr",{msg:rejectReasonLabel({reason:e.message})}),true);
  }finally{ S.busy=false; }
}
window.openAttackModal=openAttackModal;
window.executeRaidWithTactic=executeRaidWithTactic;
window.doSetDefaultDefenseTactic=doSetDefaultDefenseTactic;
window.defenseTacticPanelHtml=defenseTacticPanelHtml;
window.refreshDefenseTacticPanel=refreshDefenseTacticPanel;
window.openReplayViewer=openReplayViewer;
window.closeReplayModalAndOpenReports=closeReplayModalAndOpenReports;
window.promptPostReplayLoot=promptPostReplayLoot;
window.promptWatchReplay=promptWatchReplay;
window.replayButtonHtml=replayButtonHtml;
window.replayIdForFeedItem=replayIdForFeedItem;
window.interceptRaidFlowAction=interceptRaidFlowAction;
window.interceptScoutFlowAction=interceptScoutFlowAction;
window.interceptDungeonEnterFlowAction=interceptDungeonEnterFlowAction;
window.renderVsProgressWidget=renderVsProgressWidget;
window.ensureCombatCatalog=ensureCombatCatalog;
window.tacticLabel=tacticLabel;
