"use strict";
/* ---------------- ARMY ---------------- */
// Unit accounting (Fáze 2 #31/#51): available (village.troops, already shown per card)
// + away (this) + training (renderTrainQueueStrip, already exists). No "wounded" state —
// the engine has no such concept (survivors/losses only), so it is never fabricated here.
function armyAwayCounts(){
  const out={militia:0,archer:0,scout:0};
  if(typeof activeTravels!=="function") return out;
  activeTravels().forEach(tr=>{
    if(typeof isHostileTravel==="function"&&isHostileTravel(tr)) return; // not mine
    const troops=(tr&&(tr.troops||tr.squad))||{};
    if(typeof troops!=="object") return;
    Object.keys(out).forEach(k=>{ out[k]+=Math.floor(Number(troops[k])||0); });
  });
  return out;
}
function collectUnitgearCounts(){
  const st=S.status||{};
  const out={};
  const merge=(src)=>{
    if(!src||typeof src!=="object") return;
    Object.keys(src).forEach(k=>{
      if(!String(k).startsWith("unitgear/")) return;
      const n=Math.floor(Number(src[k])||0);
      if(n>0) out[k]=(out[k]||0)+n;
    });
  };
  merge(st.unitgear_owned);
  merge(st.items_fungible);
  const inv=st.inventory;
  if(inv&&typeof inv.unitgear==="object") merge(inv.unitgear);
  const vGear=((st.village||{}).militia_gear);
  if(vGear&&typeof vGear==="object") merge(vGear);
  return out;
}
function totalUnitgearCount(counts){
  return Object.keys(counts||{}).reduce((s,k)=>s+Math.floor(Number(counts[k])||0),0);
}
function unitgearOwnedTotal(){
  const ug=(S.status&&S.status.unitgear_owned)||{};
  if(!ug||typeof ug!=="object") return 0;
  return Object.keys(ug).reduce((s,k)=>s+Math.max(0,Math.floor(Number(ug[k])||0)),0);
}
function gearRoleCountsFromStatus(){
  const st=S.status||{};
  const raw=st.gear_by_role||st.gear_role_counts||((st.village||{}).gear_by_role);
  if(!raw||typeof raw!=="object") return null;
  const out={};
  let any=false;
  ["reaver","phalanx","assassin","ranger"].forEach(role=>{
    const n=Math.floor(Number(raw[role])||0);
    if(n>0){ out[role]=n; any=true; }
  });
  return any?out:null;
}
function gearRoleLabel(role){
  const key="army.gearRole"+String(role||"").charAt(0).toUpperCase()+String(role||"").slice(1);
  return (t(key)!==key)?t(key):String(role||"");
}
function gearRoleIcon(role){
  const r=String(role||"").toLowerCase();
  if(r==="reaver") return "🗡️";
  if(r==="phalanx") return "🛡️";
  if(r==="assassin") return "🗡️";
  if(r==="ranger") return "🏹";
  return "⚔️";
}
function renderTrainQueueStrip(){
  const trainQ=((S.status&&S.status.queues)||{}).train||[];
  const strip=el("div","train-queue-strip");
  strip.dataset.testid="train-queue-strip";
  strip.appendChild(el("div","train-queue-label",t("army.trainQueue")));
  if(!trainQ.length){
    strip.appendChild(el("div","train-queue-empty",t("army.trainQueueEmpty")));
    return strip;
  }
  const row=el("div","train-queue-items");
  trainQ.slice(0,6).forEach(it=>{
    const unit=String(it.unit||it.unit_id||"militia");
    const n=Math.floor(Number(it.count||it.n||1));
    const chip=el("span","train-queue-chip");
    chip.dataset.testid="train-queue-item";
    chip.innerHTML=`<span class="unit-sil unit-sil-${unit}"></span><b>${n}</b> ${escHtml(t(unit==="scout"?"army.scout":(unit==="archer"?"army.archer":"army.militia")))}`;
    row.appendChild(chip);
  });
  strip.appendChild(row);
  return strip;
}
/* Owner directive 2026-07-13 D2 close: status ships hero.combat_modifiers
   (deltas in milli — 0 = no bonus). Render only the non-zero mods so an
   awakened commander without combat gear shows nothing (identity keeps the
   card lean); a hero with equipped combat gear shows one chip per non-zero
   mod. Keys mirror battle_v1._hero_combat_modifiers. */
function heroCombatModChipsHtml(hero){
  const cm=(hero&&typeof hero==="object"&&hero.combat_modifiers)||{};
  if(!cm||typeof cm!=="object") return "";
  const rows=[
    {k:"damage_mult_milli",labelKey:"army.gearMod.damage"},
    {k:"hp_mult_milli",labelKey:"army.gearMod.hp"},
    {k:"losses_mult_milli",labelKey:"army.gearMod.losses"},
    {k:"loot_mult_milli",labelKey:"army.gearMod.loot"},
  ];
  let out="";
  rows.forEach(r=>{
    const delta=Math.floor(Number(cm[r.k])||0);
    if(delta===0) return;
    const pct=(delta*10)/100; // milli delta -> percent (100 milli = 10%)
    const sign=delta>0?"+":"";
    const label=t(r.labelKey);
    out+=`<span class="chip hero-gear-mod-chip" data-testid="hero-gear-mod-${r.k}">${escHtml(label)} ${sign}${pct}%</span>`;
  });
  return out;
}
function heroClassBadgeHtml(hero){
  if(!hero||typeof hero!=="object") return "";
  const cls=String(hero.class||"").toLowerCase();
  const key=cls==="warrior"?"army.heroClassWarrior":cls==="rogue"?"army.heroClassRogue":cls==="mage"?"army.heroClassMage":null;
  if(!key) return "";
  const label=t(key);
  if(!label||label===key) return "";
  return `<span class="hero-class-badge hero-class-badge-${escHtml(cls)}" data-testid="hero-class-badge-${escHtml(cls)}">${escHtml(label)}</span>`;
}
function unitRoleBadgeHtml(unitKey){
  const k=String(unitKey||"").toLowerCase();
  const key=k==="militia"?"army.roleBadgeMilitia":k==="archer"?"army.roleBadgeArcher":k==="scout"?"army.roleBadgeScout":null;
  if(!key) return "";
  const label=t(key);
  return `<span class="army-role-badge army-role-badge-${escHtml(k)}" data-testid="army-role-badge-${escHtml(k)}">${escHtml(label)}</span>`;
}
function unitGearBadgesHtml(unitKey){
  const roleCounts=gearRoleCountsFromStatus();
  if(!roleCounts) return "";
  const chips=Object.keys(roleCounts).slice(0,2).map(role=>
    `<span class="chip gear-role-chip unit-gear-badge" data-role="${escHtml(role)}"><span class="gear-role-ic">${gearRoleIcon(role)}</span>${escHtml(gearRoleLabel(role))}</span>`
  ).join("");
  return chips?`<div class="unit-gear-badges" data-testid="unit-gear-badges-${unitKey}">${chips}</div>`:"";
}
function renderGearRolesRow(){
  const roleCounts=gearRoleCountsFromStatus();
  const total=roleCounts
    ?Object.values(roleCounts).reduce((s,n)=>s+Math.floor(Number(n)||0),0)
    :unitgearOwnedTotal();
  if(total<=0) return null;
  let chips="";
  if(roleCounts){
    chips=Object.keys(roleCounts).sort().map(role=>
      `<span class="chip gear-role-chip" data-role="${escHtml(role)}"><span class="gear-role-ic">${gearRoleIcon(role)}</span>${escHtml(gearRoleLabel(role))} ×${roleCounts[role]}</span>`
    ).join("");
  } else {
    chips=`<span class="chip gear-role-chip">${t("army.gearEquipped",{n:total})}</span>`;
  }
  const row=el("div","army-gear-roles");
  row.dataset.testid="army-gear-roles";
  row.innerHTML=`<div class="legend" style="margin-top:8px"><span class="hint">${t("army.gearRolesTitle")}</span></div>
    <div style="margin-top:6px;display:flex;flex-wrap:wrap;gap:6px">${chips}</div>`;
  return row;
}
function heroSquadsLedCount(hero){
  if(hero&&hero.squads_led!=null) return Math.floor(Number(hero.squads_led)||0);
  const travels=(S.status&&Array.isArray(S.status.travels))?S.status.travels:[];
  const done=new Set(["done","returned","complete","cancelled"]);
  return travels.filter(tr=>tr&& !done.has(String(tr.phase||"").toLowerCase())).length;
}
function spellLabel(key){
  const id=String(key||"").trim().toLowerCase();
  const i18nKey="spell."+id;
  if(id&&t(i18nKey)!==i18nKey) return t(i18nKey);
  return id.replace(/_/g," ");
}
function heroSpellChipHtml(hero){
  const sb=(hero&&hero.spellbook)||[];
  const count=Array.isArray(sb)?sb.filter(x=>x&&String(x).trim()).length:0;
  if(count>0){
    return `<span class="chip" data-testid="hero-spell-count">${t("army.spellCount",{n:count})}</span>`;
  }
  return ""; // no magic chip until spell gameplay ships (UI audit P0: no "deferred" copy for players)
}
function heroSpellListHtml(hero){
  const sb=(hero&&hero.spellbook)||[];
  const spells=Array.isArray(sb)?sb.filter(x=>x&&String(x).trim()):[];
  if(!spells.length) return "";
  const rem=(hero&&hero.spell_cooldowns_remaining)||{};
  const chips=spells.map(sk=>{
    const cd=Math.floor(Number(rem[sk])||0);
    const cdTxt=cd>0?(` · ${t("army.spellCd",{n:cd})}`):"";
    return `<span class="chip" data-testid="hero-spell-item">${escHtml(spellLabel(sk))}${cdTxt}</span>`;
  }).join("");
  return `<div class="hero-spellbook" data-testid="hero-spell-list"><div class="legend"><span class="hint">${t("army.spellbookTitle")}</span></div><div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px">${chips}</div></div>`;
}
// #42 open-on-intent: every entry that promises "arm your villagers" must
// land on the OPEN armory drawer at the squad workshop — not on a screen
// where the transformation flow is collapsed at the bottom.
function openArmyGearDrawer(){
  S._openGearDrawer=true;
  S._gearDrawerOpen=true;
  switchTab("army");
}
window.openArmyGearDrawer=openArmyGearDrawer;
function armyGearDrawerTeaser(){
  const sg=(S.status&&S.status.squad_gear)||{};
  const avail=Array.isArray(sg.available_gear)?sg.available_gear:[];
  if(!avail.length) return "";
  const top=avail[0];
  const unit=(typeof squadUnitLabel==="function")?squadUnitLabel(top.unit_type):String(top.unit_type||"");
  const total=avail.reduce((n,g)=>n+Math.max(0,Math.floor(Number(g&&g.quantity)||0)),0);
  return t("army.gearDrawerTeaser",{n:total,unit:unit,
    a:Math.floor(Number(top.attack_per_unit)||0),d:Math.floor(Number(top.defense_per_unit)||0)});
}
function openGearFlowAction(kind){
  const pf=(S.status&&S.status.player_flow)||{};
  const acts=(pf.available_actions||[]);
  const pref=kind==="craft"?"craft_":"salvage_";
  const act=acts.find(a=>a&&String(a.id||"").startsWith(pref)&&a.enabled!==false);
  if(act){ doFlowAction(act); return; }
  switchTab("village");
  setTimeout(()=>{
    const btn=document.querySelector('[data-testid="attention-primary-cta"]');
    if(btn) btn.classList.add("onboard-funnel-highlight");
  }, 80);
}
window.openGearFlowAction=openGearFlowAction;
function heroProgressHintHtml(hero){
  if(heroIsDormant(hero)) return `<div class="hero-progress-hint" data-testid="hero-progress-hint"><span class="hint">${t("army.heroProgressAwaken")}</span></div>`;
  const xp=hero&&hero.xp!=null?Math.floor(Number(hero.xp)||0):null;
  const sb=(hero&&hero.spellbook)||[];
  const spellN=Array.isArray(sb)?sb.filter(x=>x&&String(x).trim()).length:0;
  if(spellN>0) return `<div class="hero-progress-hint" data-testid="hero-progress-hint"><span class="hint">${t("army.heroProgressSpells",{n:spellN})}</span></div>`;
  if(xp!=null&&xp>0) return `<div class="hero-progress-hint" data-testid="hero-progress-hint"><span class="hint">${t("army.heroProgressXp",{n:xp})}</span></div>`;
  return `<div class="hero-progress-hint" data-testid="hero-progress-hint"><span class="hint">${t("army.heroProgressRaid")}</span></div>`;
}
function squadGearRolesHtml(){
  const roleCounts=gearRoleCountsFromStatus();
  if(!roleCounts) return "";
  const chips=Object.keys(roleCounts).sort().map(role=>
    `<span class="chip">${escHtml(gearRoleLabel(role))} ×${roleCounts[role]}</span>`
  ).join("");
  return `<div class="squad-gear-roles" data-testid="squad-gear-roles" style="margin-top:8px;display:flex;flex-wrap:wrap;gap:6px">${chips}</div>`;
}
function renderCraftSalvagePanel(){
  const sal=(S.status&&S.status.salvage_suggestion)||null;
  const craft=(S.status&&S.status.craft_suggestion)||null;
  const shards=(S.status&&S.status.salvage_shards)||{};
  const shardTotal=Object.keys(shards||{}).reduce((s,k)=>s+Math.floor(Number(shards[k])||0),0);
  const panel=el("div","craft-salvage-panel");
  panel.dataset.testid="craft-salvage-panel";
  panel.appendChild(el("div","panelhead",`<h2 style="font-size:14px">${t("army.blueprintTitle")}</h2>`));
  if(shardTotal>0){
    const shardLine=el("div","legend");
    shardLine.innerHTML=`<span class="chip" data-testid="craft-shard-count">${t("army.shardCount",{n:shardTotal})}</span>`;
    panel.appendChild(shardLine);
  }
  const chips=el("div","legend");
  chips.style.cssText="margin-top:8px;display:flex;flex-wrap:wrap;gap:6px";
  if(sal){
    const b=el("button","chip clickable");
    b.type="button"; b.dataset.testid="army-salvage-chip";
    b.textContent="🔧 "+(resolveLabel(sal)||t("army.salvageHint"));
    b.onclick=()=>openGearFlowAction("salvage");
    chips.appendChild(b);
  }
  if(craft){
    const b=el("button","chip clickable");
    b.type="button"; b.dataset.testid="army-craft-chip";
    b.textContent="⚒️ "+(resolveLabel(craft)||t("army.craftHint"));
    b.onclick=()=>openGearFlowAction("craft");
    chips.appendChild(b);
  }
  if(chips.childNodes.length) panel.appendChild(chips);
  else {
    const empty=el("div","rs");
    empty.style.cssText="color:var(--ink3);font-size:12px;margin-top:6px";
    empty.textContent=t("army.blueprintEmpty");
    panel.appendChild(empty);
  }
  const wrap=el("div","army-hero-gear");
  wrap.dataset.testid="army-hero-gear";
  wrap.appendChild(panel);
  return wrap;
}
function heroXpBarHtml(hero){
  if(!hero||typeof hero!=="object") return "";
  const xp=Math.floor(Number(hero.xp)||0);
  const xpNext=Math.floor(Number(hero.xp_to_next||hero.xp_next)||0)||100;
  const within=xpNext>0?(xp%xpNext):xp;
  const pct=xpNext>0?Math.min(100,Math.round(within/xpNext*100)):Math.min(100,xp%100);
  const lbl=t("army.heroXpLabel",{n:xp,next:xpNext});
  return `<div class="hero-xp-bar" data-testid="hero-xp-bar" style="margin-top:8px">
    <div class="bar hero-xp-bar-track" style="height:8px"><i style="width:${pct}%;background:var(--gold)"></i></div>
    <div class="hint hero-xp-bar-label" style="font-size:10px;margin-top:4px">${escHtml(lbl)}</div>
  </div>`;
}
function heroSpellProgressHtml(hero){
  if(heroIsDormant(hero)) return "";
  const sb=(hero&&hero.spellbook)||[];
  const spells=Array.isArray(sb)?sb.filter(x=>x&&String(x).trim()):[];
  const spellN=spells.length;
  const xp=Math.floor(Number(hero.xp)||0);
  let stepKey="army.heroProgressRaid";
  if(spellN>=3) stepKey="army.heroProgressMaster";
  else if(spellN>0) stepKey="army.heroProgressSpells";
  else if(xp>0) stepKey="army.heroProgressXp";
  const slots=Math.max(3,spellN+1);
  const filled=Math.min(spellN,slots);
  const dots=Array.from({length:slots},(_,i)=>`<span class="hero-spell-dot${i<filled?" on":""}"></span>`).join("");
  return `<div class="hero-spell-progress" data-testid="hero-spell-progress">
    <div class="hero-spell-dots">${dots}</div>
    <span class="hint">${t(stepKey,{n:spellN||xp})}</span>
  </div>`;
}
function heroIsDormant(hero){
  if(!hero) return true;
  if(hero.registered===false) return true;
  if(hero.registered===true) return false;
  const st=String(hero.status||"").toLowerCase();
  if(st==="dormant"||st==="neprobuzen") return true;
  return !(hero.awakened||((hero.level||0)>=1&&hero.class));
}
function heroPaperDollHtml(hero){
  if(!hero||heroIsDormant(hero)) return "";
  // v711: the engine has exactly THREE hero gear slots (head/body/weapon —
  // hero_gear_state_v1). The old doll invented six and read hero.gear.* keys
  // the store never writes; it now reads the SAME truth the Armory panel does
  // (status.inventory.equipped) with the same gear.slot* names.
  const equipped=(((S.status&&S.status.inventory)||{}).equipped)||{};
  const slots=[
    {id:"head",testid:"hero-slot-head",icon:"⛑️",label:t("gear.slotHead"),filled:!!equipped.head},
    {id:"body",testid:"hero-slot-body",icon:"🛡️",label:t("gear.slotBody"),filled:!!equipped.body},
    {id:"weapon",testid:"hero-slot-weapon",icon:"⚔️",label:t("gear.slotWeapon"),filled:!!equipped.weapon}
  ];
  let h=`<div class="hero-paper-doll" data-testid="hero-paper-doll"><div class="legend"><b>${t("hero.equipment")}</b></div><div class="hero-paper-grid">`;
  slots.forEach(s=>{
    h+=`<div class="hero-slot${s.filled?" filled":""}" title="${escHtml(s.label)}" data-testid="${s.testid}">${s.filled?s.icon:s.icon}</div>`;
  });
  return h+`</div></div>`;
}

function renderBarracksModalBody(){
  const tr=(S.status&&S.status.troops)||{};
  const hero=(S.status&&S.status.hero)||null;
  const mil=Math.floor(tr.militia||0);
  const arch=Math.floor(tr.archer||0);
  let h=`<div class="barracks-modal-body" data-testid="barracks-modal">`;
  h+=`<div class="army-summary" style="margin-bottom:10px"><div class="army-total"><span class="army-total-num">${mil+arch}</span><span class="army-total-lbl">${escHtml(t("army.unitsInVillage"))}</span></div></div>`;
  const doll=heroPaperDollHtml(hero);
  if(doll) h+=doll;
  const units=[{k:"militia",key:"army.militia",e:"🗡️"},{k:"archer",key:"army.archer",e:"🏹"}];
  if(scoutUnlocked()) units.push({k:"scout",key:"army.scout",e:"🔭"});
  units.forEach(u=>{
    const count=Math.floor(tr[u.k]||0);
    h+=`<div class="army-card army-card-parchment" data-testid="army-unit-${u.k}" style="margin-top:8px">
      <div class="army-card-head"><span>${u.e}</span><b>${escHtml(t(u.key))}</b><span class="army-count">${count}</span></div>
      <div class="army-actions" style="display:flex;gap:6px;margin-top:8px">
        <button class="btn sm gold" data-testid="army-train-${u.k}-1" onclick="wrapPendingAck(this,()=>doTrain('${u.k}',1))">${escHtml(t("army.train",{n:1}))}</button>
        <button class="btn sm gold" data-testid="army-train-${u.k}-5" onclick="wrapPendingAck(this,()=>doTrain('${u.k}',5))">${escHtml(t("army.train",{n:5}))}</button>
      </div></div>`;
  });
  const tq=(((S.status&&S.status.queues)||{}).train)||[];
  if(tq.length){
    h+=`<div class="train-queue-strip" style="margin-top:10px"><div class="train-queue-label">${escHtml(t("army.trainQueue"))}</div>`;
    tq.slice(0,6).forEach(it=>{
      const unit=String(it.unit||it.unit_id||"militia");
      const n=Math.floor(Number(it.count||it.n||1));
      h+=`<span class="train-queue-chip"><b>${n}</b> ${escHtml(t(unit==="scout"?"army.scout":(unit==="archer"?"army.archer":"army.militia")))}</span>`;
    });
    h+=`</div>`;
  }
  if(!heroIsDormant(hero)){
    h+=`<div class="legend" style="margin-top:10px"><span class="chip">Lv ${hero.level||1}</span> ${heroSpellChipHtml(hero)}</div>`;
  } else {
    h+=`<button class="btn gold sm" style="width:100%;margin-top:10px" data-testid="army-awaken-hero" onclick="wrapPendingAck(this,()=>doRecruitHero())">${escHtml(t("army.awakenHero"))}</button>`;
  }
  h+=`<button class="btn sm" style="width:100%;margin-top:10px" data-testid="barracks-send-troops" onclick="openSendTroopsModal()">${escHtml(t("army.expeditionTitle"))}</button>`;
  h+=`</div>`;
  return h;
}
window.renderBarracksModalBody=renderBarracksModalBody;

function renderSendTroopsModalBody(){
  clampSquadSelection();
  let h=`<div class="send-troops-modal" data-testid="send-troops-modal"><p class="hint">${escHtml(t("army.expeditionHint"))}</p>`;
  SQUAD_UNITS.filter(k=>k!=="archer"||archerUnlocked()).forEach(k=>{
    const home=homeTroopCount(k);
    const sel=Math.floor(S.selectedSquad[k]||0);
    const uname=t(k==="militia"?"army.militia":"army.archer");
    h+=`<div class="army-card army-card-parchment" data-testid="squad-select-${k}" style="margin-top:8px">
      <div class="army-card-head"><b>${escHtml(uname)}</b><span>${t("army.atHome")}: ${home}</span><span class="army-count">${sel}</span></div>
      <div class="army-actions" style="display:flex;gap:4px;margin-top:6px">
        <button class="btn sm" onclick="adjustSquadSelect('${k}',-5);openSendTroopsModal()">-5</button>
        <button class="btn sm" onclick="adjustSquadSelect('${k}',-1);openSendTroopsModal()">-1</button>
        <button class="btn sm gold" onclick="adjustSquadSelect('${k}',1);openSendTroopsModal()">+1</button>
        <button class="btn sm gold" onclick="adjustSquadSelect('${k}',5);openSendTroopsModal()">+5</button>
      </div></div>`;
  });
  h+=`<button class="btn sm" style="width:100%;margin-top:12px" data-testid="squad-go-to-map" onclick="closeGameModal();switchTab('map')">${escHtml(t("army.goToMap"))}</button>`;
  h+=`</div>`;
  return h;
}

function openSendTroopsModal(){
  if(typeof openGameModal!=="function") return;
  openGameModal({
    title:t("army.expeditionTitle"),
    bodyHtml:renderSendTroopsModalBody(),
    testId:"send-troops-modal"
  });
}
window.openSendTroopsModal=openSendTroopsModal;
window.renderSendTroopsModalBody=renderSendTroopsModalBody;

function archerUnlocked(){
  const blds=((S.status&&S.status.village)||{}).buildings||{};
  const barracksLv=Number(blds.barracks||0);
  const research=((S.status&&S.status.village)||{}).research_done||[];
  const rd=Array.isArray(research)?research:[];
  return barracksLv>=2||rd.includes("archery")||rd.includes("archery_1")||rd.includes("ranged_1");
}
window.archerUnlocked=archerUnlocked;

// Scout needs only a barracks (lvl >= 1) — the same gate the backend enforces.
function scoutUnlocked(){
  const blds=((S.status&&S.status.village)||{}).buildings||{};
  return Number(blds.barracks||0)>=1;
}
window.scoutUnlocked=scoutUnlocked;

function armyShouldBeSoftLocked(){
  const blds=((S.status&&S.status.village)||{}).buildings||{};
  const barracks=Number(blds.barracks||0);
  const pf=(S.status&&S.status.player_flow)||{};
  const gid=String((pf.current_goal||{}).id||"");
  return barracks<=0&&!gid.includes("barracks")&&!gid.includes("train");
}

function armyUnlockPathHtml(activeStep){
  const steps=[
    t("army.unlockVillage"),
    t("army.unlockBarracks"),
    t("army.unlockMilitia"),
    t("army.unlockRaid")
  ];
  return `<div class="army-unlock-path" aria-label="${escHtml(t("army.unlockPath"))}">
    <div class="army-unlock-kicker">${escHtml(t("army.unlockPath"))}</div>
    <div class="army-unlock-steps">${steps.map((label,index)=>`<div class="army-unlock-step ${index<activeStep?"done":(index===activeStep?"active":"")}">
      <span class="army-unlock-mark">${index<activeStep?"✓":String(index+1)}</span>
      <span>${escHtml(label)}</span>
    </div>`).join("")}</div>
  </div>`;
}

function renderArmyComingSoon(){
  const fullscreen=isTravianShell();
  const root=el("div",fullscreen?"army-scene-full army-scene-locked":"");
  const p=el("div",fullscreen?"army-panel-full panel army-locked-panel typo-premium":"panel army-locked-panel typo-premium");
  p.dataset.testid="army-panel-locked";
  // Playtester finding (2026-07-29): the 18-perk system was totally
  // invisible in this soft-locked state — no discoverability. Adding a
  // one-line peek + a "path" strip under the CTA so the player at least
  // knows the ladder exists before Barracks lands.
  p.innerHTML=`<div class="panelhead"><h2>${escHtml(t("army.title"))}</h2><span class="hint">${escHtml(t("common.locked"))}</span></div>
    <div class="lead">${escHtml(t("army.softLockLead"))}</div>
    ${armyUnlockPathHtml(0)}
    <button type="button" class="btn gold" data-testid="army-soft-lock-cta" onclick="switchTab('village')">${escHtml(t("army.backToVillage"))}</button>
    <div class="army-perks-peek" data-testid="army-perks-peek" style="margin-top:12px;padding-top:10px;border-top:1px dashed rgba(109,74,40,.28);opacity:.75;font-size:11.5px">
      <b>🎖️ ${escHtml(t("perks.peek.title"))}</b>
      <div class="hint" style="margin-top:2px">${escHtml(t("perks.peek.body"))}</div>
    </div>`;
  root.appendChild(p);
  $("#view").innerHTML="";
  $("#view").appendChild(root);
}

function renderArmyLocked(){
  // Repurposed (owner decision 2026-07-09, see DECISIONS.md): militia trains
  // WITHOUT barracks, so the full-screen lock is retired. This now returns the
  // ONE shared unlock card under the roster — the single barracks CTA for the
  // still-locked units (scout: barracks 1, archer: barracks 2 / research).
  // Copy branches on the ACTUAL barracks level: with one standing, "build it
  // first" contradicted the roster header ("Barracks Lv 1") on the same screen.
  const bLvl=Math.floor(Number((((S.status||{}).village||{}).buildings||{}).barracks)||0);
  const has=bLvl>=1;
  const lock=el("div","empty-state-illus army-lock-empty");
  lock.dataset.testid="army-locked-empty";
  lock.innerHTML=`<div class="empty-state-art" aria-hidden="true">🏰</div>
    <div class="empty-state-title">${escHtml(has?t("army.upgradeBarracksTitle",{n:bLvl}):t("army.needBarracksVillage"))}</div>
    <div class="empty-state-hint">${escHtml(has?t("army.upgradeBarracksHint"):t("empty.armyLockedHint"))}</div>`;
  const b=el("button","btn gold sm empty-state-cta",has?t("army.upgradeBarracksCta"):t("empty.armyLockedCta"));
  b.dataset.testid="army-locked-cta";
  b.onclick=()=>{ switchTab("village"); setTimeout(()=>selectBuildingPlot("barracks"),120); };
  lock.appendChild(b);
  return lock;
}

function renderArmy(){
  if(!statusHasVillage()){
    const root=el("div"); const p=el("div","panel army-panel");
    p.dataset.testid="army-panel";
    p.appendChild(el("div","panelhead",`<h2>${t("army.title")}</h2><span class="hint">${t("common.locked")}</span>`));
    p.appendChild(el("div","lead",t("army.lockedLead")));
    const b=el("button","btn gold",t("common.startVillage"));
    b.dataset.testid="army-start-village";
    b.onclick=()=>restartSessionFromUi();
    p.appendChild(b); root.appendChild(p);
    $("#view").innerHTML=""; $("#view").appendChild(root);
    return;
  }
  const blds=((S.status&&S.status.village)||{}).buildings||{};
  const barracksLv=Number(blds.barracks||0);
  if(armyShouldBeSoftLocked()){
    renderArmyComingSoon();
    return;
  }
  // No hard lock at barracks 0 (owner decision 2026-07-09): the engine never
  // required barracks for militia — the roster renders with per-unit gates.
  const tr=(S.status&&S.status.troops)||{}; const hero=(S.status&&S.status.hero)||null;
  const mil=Math.floor(tr.militia||0); const arch=Math.floor(tr.archer||0);
  const fullscreen=isTravianShell();
  const root=el("div",fullscreen?"army-scene-full":"");
  const p=el("div",(fullscreen?"army-panel-full panel army-panel typo-premium":"panel army-panel typo-premium")+" army-command-screen");
  p.dataset.testid="army-panel";
  const selTotal=squadSelectedTotal();
  const headerHint=t("army.hintBarracks",{n:barracksLv})+(selTotal>0?(" · "+t("army.selectedCount",{n:selTotal})):"");
  p.appendChild(el("div","panelhead",`<h2>${t("army.titleCommander")}</h2><span class="hint" data-testid="army-selected-header">${headerHint}</span>`));
  p.appendChild(el("div","lead",t("army.lead")));

  const summary=el("div","army-summary");
  // Owner directive 2026-07-13: server ships squad_gear.preview.power as the
  // battle-rating truth (same formula the raid engine sums). It was projected
  // but never surfaced, so a roster full of gear read as counts alone. Show
  // the rating as the summary headline; unit counts stay as the breakdown.
  const sg=(S.status&&S.status.squad_gear)||{};
  const preview=(sg&&sg.preview)||{};
  const rating=Math.max(0, Math.floor(Number(preview.power)||0));
  const gearAtk=Math.floor(Number((preview.gear_delta||{}).attack)||0);
  const gearDef=Math.floor(Number((preview.gear_delta||{}).defense)||0);
  const gearDelta=gearAtk+gearDef;
  const ratingHtml=rating>0
    ? `<div class="army-total" data-testid="army-battle-rating"><span class="army-total-num">${rating}</span><span class="army-total-lbl">${escHtml(t("army.battleRatingLbl"))}</span>${gearDelta>0?` <span class="army-rating-gear-chip" data-testid="army-battle-rating-gear">${escHtml(t("army.battleRatingGear",{n:gearDelta}))}</span>`:""}</div>`
    : `<div class="army-total" data-testid="army-total-count"><span class="army-total-num">${mil+arch}</span><span class="army-total-lbl">${t("army.unitsInVillage")}</span></div>`;
  summary.innerHTML=`${ratingHtml}
    <div class="army-total-breakdown"><span class="chip">🗡️ ${mil} ${t("army.militia").toLowerCase()}</span><span class="chip">🏹 ${arch} ${t("army.archer").toLowerCase()}</span>${rating>0?` <span class="chip">👥 ${mil+arch} ${escHtml(t("army.unitsInVillage").toLowerCase())}</span>`:""}</div>`;
  p.appendChild(summary);

  // Commit C — war-room hierarchy: COMMANDER BAR first (who leads), then ROSTER
  // (who I have), then RALLY (who I send), then the ARMORY drawer as a collapsed
  // SECOND layer (gear is detail, not the main chaos).
  const cbar=el("div","army-commander-bar");
  cbar.dataset.testid="army-commander-bar";
  const h=el("div","army-hero-card"); h.dataset.testid="army-hero-section";
  const squadsLed=heroSquadsLedCount(hero);
  const leadsLine=`<div class="rs" style="color:var(--ink2);font-size:12px;margin-top:6px" data-testid="army-hero-leads">${t("army.heroLeads",{n:squadsLed})}</div>`;
  if(!heroIsDormant(hero)){
    // Readability (P3, presentation only): one headline number first — the
    // same "big number + label, then breakdown chips" grammar the roster's
    // own army-total block already uses on this screen — instead of Lv/HP/
    // ATK/spell competing as same-weight chips.
    h.innerHTML=`<div class="panelhead"><h2 style="font-size:15px">${t("army.commanderBarTitle")} ${heroClassBadgeHtml(hero)}</h2></div>
      <div class="army-hero-headline">
        <span class="army-hero-level-num" data-testid="army-hero-level-num">${hero.level||1}</span>
        <span class="army-hero-level-lbl">${escHtml(t("army.commanderLevelLabel"))}</span>
      </div>
      <div class="legend">
        <span class="chip">HP ${hero.hp!=null?hero.hp:"?"}${hero.hp_max?("/"+hero.hp_max):""}</span>
        <span class="chip">ATK ${hero.atk!=null?hero.atk:(hero.attack||"?")}</span>
        ${heroSpellChipHtml(hero)}
        ${heroCombatModChipsHtml(hero)}
      </div>
      ${heroXpBarHtml(hero)}
      ${heroSpellProgressHtml(hero)}
      ${leadsLine}
      ${heroSpellListHtml(hero)}`;
      // A3 (owner playtest): the "win a raid to earn commander XP" guidance printed
      // three times here — heroSpellProgressHtml (dots + step text) already carries it,
      // so heroProgressHintHtml (identical step text) and the inline heroAwakened flavor
      // line were dropped. Say it once.
  } else {
    h.innerHTML=`<div class="hero-awaken-banner" data-testid="hero-awaken-banner">
      <div class="hero-awaken-glow"></div>
      <div class="panelhead"><h2 style="font-size:15px">${t("army.commanderBarTitle")}</h2><span class="hint">${t("army.heroDormant")}</span></div>
      <div class="legend">${heroSpellChipHtml(hero)}</div>
      <div class="rs" style="color:var(--ink2);font-size:12px;line-height:1.4">${t("army.heroAwakenLead")}</div>
      ${hero&&hero.xp!=null?heroXpBarHtml(hero):""}
      ${leadsLine}
      ${heroSpellListHtml(hero)}
      ${heroProgressHintHtml(hero)}
      <button class="btn gold army-awaken-cta" style="margin-top:12px;width:100%" data-testid="army-awaken-hero" onclick="wrapPendingAck(this,()=>doRecruitHero())">${t("army.awakenHero")}</button>
    </div>`;
  }
  cbar.appendChild(h);
  p.appendChild(cbar);

  // A5 (solo-core brief 2026-07-28, playtest gate): gear was buried in a
  // <details> below training — a fresh player never saw the core payoff
  // "clear dungeon → drop → equip → stronger". Paperdoll + stash + shards
  // now sit RIGHT UNDER the commander card (they wear on this commander),
  // and the squad workshop sits BEFORE the expedition/rally panel (arm the
  // squad, then send them). The drawer stays as the second-layer roles ref.
  if(typeof renderHeroGearPanel==="function"){
    const gp=renderHeroGearPanel();
    if(gp){
      // Wrap so we can tag the inline placement without clobbering the panel's
      // own hero-gear-panel testid (locked by test_hero_panel_polish_v1).
      const wrap=el("div","army-hero-gear-panel-inline");
      wrap.dataset.testid="army-hero-gear-panel-inline";
      wrap.appendChild(gp);
      p.appendChild(wrap);
    }
  }
  // Phase C2: perks tree lives directly under the gear paperdoll — same
  // "wear on this commander" cluster. Same wrap pattern so the panel's own
  // hero-perks-panel testid stays intact.
  if(typeof renderHeroPerksPanel==="function"){
    const pp=renderHeroPerksPanel();
    if(pp){
      const wrap=el("div","army-hero-perks-panel-inline");
      wrap.dataset.testid="army-hero-perks-panel-inline";
      wrap.appendChild(pp);
      p.appendChild(wrap);
    }
  }

  const roster=el("div","army-roster");
  roster.dataset.testid="army-roster";
  // Per-unit gates matching the engine (KROK 46): militia always; scout needs
  // barracks 1; archer needs barracks 2 or archery research. Locked units stay
  // VISIBLE with an inline reason — hiding them lied about what exists.
  const units=[
    {k:"militia",key:"army.militia",roleKey:"army.militiaRole",e:"🗡️",trainable:true},
    {k:"archer",key:"army.archer",roleKey:"army.archerRole",e:"🏹",trainable:archerUnlocked(),lockKey:"army.unlockArcherHint"},
    {k:"scout",key:"army.scout",roleKey:"army.scoutRole",e:"🔭",trainable:scoutUnlocked(),lockKey:"army.unlockScoutHint"},
  ];
  const away=armyAwayCounts();
  units.forEach(u=>{
    const count=Math.floor(tr[u.k]||0);
    const awayN=Math.floor(away[u.k]||0);
    const uname=t(u.key);
    const card=el("div","army-card army-card-parchment");
    card.dataset.testid="army-unit-"+u.k;
    const fig=typeof unitFigurineHtml==="function"?unitFigurineHtml(u.k,{size:40}):`<span class="unit-sil unit-sil-${u.k} army-card-sil" aria-hidden="true"></span>`;
    const wchip=typeof unitWeaponChipHtml==="function"?unitWeaponChipHtml(u.k):"";
    const awayBadge=awayN>0?`<span class="army-away" data-testid="army-away-${u.k}">${escHtml(t("army.awayCount",{n:awayN}))}</span>`:"";
    const roleBadge=unitRoleBadgeHtml(u.k);
    card.innerHTML=`<div class="army-card-head">
        ${fig}
        <div><div class="army-card-name">${uname} ${roleBadge}</div><div class="army-card-role">${t(u.roleKey)} ${wchip}</div></div>
        <div><div class="army-count" data-testid="army-count-${u.k}">${count}</div>${awayBadge}</div>
      </div>`;
    const gearBadges=unitGearBadgesHtml(u.k);
    if(gearBadges){
      const gWrap=el("div");
      gWrap.innerHTML=gearBadges;
      card.appendChild(gWrap.firstChild);
    }
    const actions=el("div","army-actions");
    const canTrain=(u.trainable!==false); // per-unit gate (militia never locks)
    [1,5].forEach(n=>{
      const b=el("button","btn sm",t("army.train",{n}));
      b.dataset.testid="army-train-"+u.k+"-"+n;
      b.disabled=!canTrain;
      b.title=canTrain?"":t(u.lockKey||"army.needBarracks");
      b.onclick=()=>wrapPendingAck(b,()=>doTrain(u.k,n,uname));
      actions.appendChild(b);
    });
    card.appendChild(actions);
    if(!canTrain){
      const note=el("div","hint army-unit-lock-note",t(u.lockKey||"army.needBarracks"));
      note.dataset.testid="army-lock-note-"+u.k;
      card.appendChild(note);
    }
    // Honest bookkeeping: cost + time from status.unit_economy (SSOT projection).
    const ue=((S.status&&S.status.unit_economy)||{})[u.k];
    if(ue&&ue.cost){
      const parts=Object.keys(ue.cost).filter(k=>Number(ue.cost[k])>0)
        .map(k=>`${Number(ue.cost[k])} ${resName(k)||k}`).join(" · ");
      if(parts){
        const line=el("div","army-train-cost hint",
          escHtml(t("army.trainCostLine",{cost:parts,n:Math.max(1,Number(ue.duration_ticks)||1)})));
        line.dataset.testid="army-train-cost-"+u.k;
        card.appendChild(line);
      }
    }
    roster.appendChild(card);
  });
  // ONE shared unlock card for whatever is still locked (repurposed
  // renderArmyLocked) — per-card duplicates would multiply the gold CTA.
  if(units.some(u=>u.trainable===false)) roster.appendChild(renderArmyLocked());
  p.appendChild(roster);
  p.appendChild(renderTrainQueueStrip());

  // A5: Squad workshop (forge + squad gear) sits BEFORE the rally/expedition
  // panel so the arm→send flow reads top-to-bottom.
  if(typeof renderSquadWorkshop==="function"){
    const sw=renderSquadWorkshop();
    if(sw){
      // Wrap so we don't overwrite the workshop panel's own testid.
      const wrap=el("div","squad-workshop-inline");
      wrap.dataset.testid="squad-workshop-inline";
      wrap.appendChild(sw);
      p.appendChild(wrap);
    }
  }

  const squadPanel=el("div","squad-panel expedition-panel");
  squadPanel.dataset.testid="squad-panel";
  squadPanel.dataset.expeditionPanel="1";
  squadPanel.appendChild(el("div","panelhead",`<h2 style="font-size:15px">${t("army.expeditionTitle")}</h2><span class="hint">${t("army.expeditionHint")}</span>`));
  clampSquadSelection();
  const squadGrid=el("div","army-roster");
  SQUAD_UNITS.filter(k=>k!=="archer"||archerUnlocked()).forEach(k=>{
    const home=homeTroopCount(k);
    const march=typeof marchingTroopCount==="function"?marchingTroopCount(k):0;
    const sel=Math.floor(S.selectedSquad[k]||0);
    const uname=t(k==="militia"?"army.militia":"army.archer");
    const row=el("div","army-card army-card-parchment");
    row.dataset.testid="squad-select-"+k;
    const sfig=typeof unitFigurineHtml==="function"?unitFigurineHtml(k,{size:36}):`<span class="unit-sil unit-sil-${k} army-card-sil" aria-hidden="true"></span>`;
    const sqRoleBadge=unitRoleBadgeHtml(k);
    row.innerHTML=`<div class="army-card-head">
      ${sfig}
      <span class="army-card-name">${uname} ${sqRoleBadge}</span>
      <div class="army-count" data-testid="squad-selected-${k}">${sel}</div></div>
      <div class="legend" style="margin-top:6px">
        <span class="chip">${t("army.atHome")}: ${home}</span>
        ${march?`<span class="chip">${t("army.onMarch")}: ${march}</span>`:""}
      </div>`;
    const ctrl=el("div","army-actions");
    [-5,-1,1,5].forEach(d=>{
      const b=el("button","btn sm",d>0?"+"+d:String(d));
      b.onclick=()=>{ adjustSquadSelect(k,d); clampSquadSelection(); renderArmy(); };
      ctrl.appendChild(b);
    });
    row.appendChild(ctrl);
    squadGrid.appendChild(row);
  });
  squadPanel.appendChild(squadGrid);
  const squadGear=squadGearRolesHtml();
  if(squadGear){
    const wrap=el("div");
    wrap.innerHTML=`<div class="legend" style="margin-top:8px"><span class="hint">${t("army.squadGearTitle")}</span></div>${squadGear}`;
    squadPanel.appendChild(wrap);
  }
  // Contextual CTA (P2.2, owner-approved 2026-07-12): reads the SAME
  // squad_gear projection the gear drawer below already uses -- no new
  // state. Equipped gear -> one dominant raid CTA. Equippable-but-idle
  // gear -> the CTA demotes and a nudge toward the drawer appears (reusing
  // the existing S._openGearDrawer scroll flag). Neither -> unchanged
  // default (a player who hasn't touched the gear system at all yet).
  const swProj=(typeof squadWsProjection==="function")?squadWsProjection():null;
  const swEquipped=!!(swProj&&swProj.squad&&Array.isArray(swProj.squad.gear_items)&&swProj.squad.gear_items.length>0);
  const swEquippable=!!(swProj&&Array.isArray(swProj.available_gear)&&swProj.available_gear.length>0);
  if(!swEquipped&&swEquippable){
    const nudge=el("div","hint army-gear-up-nudge",escHtml(t("army.gearUpNudge")));
    nudge.dataset.testid="squad-gear-up-nudge";
    nudge.style.cssText="cursor:pointer;margin-top:10px";
    nudge.onclick=()=>{ S._openGearDrawer=true; renderArmy(); };
    squadPanel.appendChild(nudge);
  }
  const goBtnCls=swEquipped?"btn gold army-rally-cta":(swEquippable?"btn army-rally-cta":"btn gold army-rally-cta");
  const goBtnLabel=swEquipped?t("army.raidWithSquadCta"):t("army.goToMap");
  const goBtn=el("button",goBtnCls,escHtml(goBtnLabel));
  goBtn.dataset.testid="squad-go-to-map";
  goBtn.style.cssText="margin-top:12px;width:100%";
  goBtn.onclick=()=>switchTab("map");
  squadPanel.appendChild(goBtn);
  p.appendChild(squadPanel);

  // ARMORY — second layer (default collapsed): hero gear, squad workshop, gear
  // roles, salvage/craft. Real D2/D3 panels, only moved under a drawer so the
  // command screen leads with commander/roster/rally, not an inventory wall.
  const drawerWrap=el("div");
  // live teaser (#42): the drawer advertises the real transformation on offer
  const teaser=armyGearDrawerTeaser();
  const summaryTxt=teaser||t("army.gearDrawerTitle");
  drawerWrap.innerHTML=`<details class="army-gear-drawer" data-testid="army-gear-drawer"><summary class="army-gear-drawer-summary" data-testid="army-gear-drawer-summary">🛠️ ${escHtml(summaryTxt)}</summary><div class="army-gear-drawer-body" data-testid="army-gear-drawer-body"></div></details>`;
  const gearDrawer=drawerWrap.firstElementChild;
  // the open state survives the tick re-renders (the details element is
  // rebuilt every render — without this the drawer slammed shut after ~3s)
  if(S._gearDrawerOpen) gearDrawer.open=true;
  gearDrawer.addEventListener("toggle",()=>{ S._gearDrawerOpen=gearDrawer.open; });
  if(S._openGearDrawer){
    S._openGearDrawer=false;
    gearDrawer.open=true;
    gearDrawer.setAttribute("open", "");  // R11-3: ensure attribute-form for testid selector
    setTimeout(()=>{
      // A5: the workshop is now inline (not in the drawer) — scroll from the
      // document root so the "arm villagers" CTAs still land on it.
      const ws=document.querySelector('[data-testid="squad-workshop"],[data-testid="squad-ws-gear-list"]');
      if(ws&&typeof ws.scrollIntoView==="function") ws.scrollIntoView({block:"start"});
    },80);
  }
  const drawerBody=gearDrawer.querySelector('[data-testid="army-gear-drawer-body"]');
  // A5: paperdoll + workshop promoted to first-class panels ABOVE the roster
  // and BEFORE the rally/expedition panel (above). The drawer stays as the
  // gear-roles reference — the only genuinely second-layer content left.
  const gearRow=renderGearRolesRow();
  if(gearRow) drawerBody.appendChild(gearRow);
  // Legacy suggestion-chip salvage/craft only when the canonical gear panel is absent.
  if(typeof renderHeroGearPanel!=="function") drawerBody.appendChild(renderCraftSalvagePanel());
  p.appendChild(gearDrawer);
  root.appendChild(p);
  if(fullscreen&&typeof renderRallyHubPanel==="function") root.insertBefore(renderRallyHubPanel(),p);
  if(typeof renderExpeditionArcBanner==="function") renderExpeditionArcBanner(root);
  $("#view").innerHTML=""; $("#view").appendChild(root);
}
async function doRecruitHero(){
  if(busyGate()) return; S.busy=true;
  try{
    await apiPost("/api/game/command",{type:"HERO_CREATE",payload:{class:"warrior"}});
    toast(t("army.awakening"));
    setTimeout(()=>refresh(true),1400);
  }catch(e){ toast(t("army.awakeningErr",{msg:e.message}),true); }
  finally{ S.busy=false; }
}
function raidTroopChoices(recMil,mil){
  recMil=Math.max(1,Math.floor(recMil||1)); mil=Math.max(0,Math.floor(mil||0));
  if(mil<=0) return {safe:0,full:0,greedy:0};
  const safe=Math.min(recMil,mil);
  const full=mil;
  const greedy=Math.max(1,Math.min(mil,Math.max(1,Math.floor(recMil*0.6)||1)));
  return {safe,full,greedy};
}
function deckTargetAt(x,y){
  const deck=(S.status&&Array.isArray(S.status.target_deck))?S.status.target_deck:[];
  return deck.find(tgt=>tgt&&tgt.tile&&Number(tgt.tile.x)===Number(x)&&Number(tgt.tile.y)===Number(y))||null;
}
function buildTargetCard(tgt, rank){
  if(!tgt || !tgt.tile) return null;
  const riskCol=riskColor(tgt.risk);
  const rec=((tgt.recommended_troops||{}).militia)||0;
  const stakes=(tgt.stakes||{});
  const flavor=(tgt.target_flavor||{});
  const action=(tgt.action&&typeof tgt.action.api==="string"&&tgt.action.api)?tgt.action:null;
  const act=typeof deckFlowAction==="function"?deckFlowAction(tgt):(action?{api:action.api,payload:action.payload||{},label:(tgt.action_kind==="raid"?t("army.raid"):t("army.scout"))+" ("+tgt.tile.x+","+tgt.tile.y+")"}:null);
  const card=el("div","target-card"+(rank===0?" primary":"")+(tgt.known?" scout-reveal":""));
  card.innerHTML=`<div class="tc-rank">#${rank+1} · ${escHtml(tgt.poi_category||tgt.decision_type||t("army.target"))}</div>
    <div class="tc-name">${escHtml(resolveDeckHeadline(tgt)||resolveLabel(tgt)||t("army.target"))}</div>
    <div class="tc-hook">${escHtml(typeof scoutFlavorHook==="function"?scoutFlavorHook(flavor):(flavor.hook||""))}${stakes.risk_text?(" · "+t("army.riskLabel")+": <b style=\"color:"+riskCol+"\">"+escHtml(stakes.risk_text)+"</b>"):""}</div>
    <div class="tc-row">
      ${stakes.reward_text?`<span class="chip">🎁 ${escHtml(stakes.reward_text)}</span>`:""}
      ${rec?`<span class="chip">${t("army.militiaCount",{n:rec})}</span>`:""}
      ${!tgt.known?`<span class="chip">${t("army.scoutFirst")}</span>`:""}
    </div>
    <div class="tc-actions">
      ${act?`<button class="btn ${tgt.action_kind==='raid'?'gold ':''}sm" data-testid="army-deck-action" onclick='doFlowAction(${JSON.stringify(act).replace(/'/g,"&#39;")})'>${tgt.action_kind==='raid'?'⚔️ '+t("army.raid"):'🔭 '+t("army.scout")}</button>`:'<span class="hint">'+t("army.actionUnavailable")+'</span>'}
      ${tgt.action_kind==='raid'&&tgt.known&&!act?renderRaidChoiceButtons(tgt.tile.x,tgt.tile.y,rec,homeTroopCount("militia")).replace(/width:100%/g,"width:100%;font-size:11px"):""}
    </div>`;
  return card;
}
function renderTargetHuntCards(deck, parent){
  const wrap=el("div");
  wrap.appendChild(el("div","panelhead",`<h2 style="font-size:20px;color:var(--gold)">${t("army.targetsTitle")}</h2>
    <span class="hint">${t("army.targetsHint")}</span>`));
  const cards=el("div","target-cards");
  const top=sortDeckForSession(deck).slice(0,3);
  if(!top.length){
    wrap.appendChild(el("div","empty",t("army.noTargets")));
  } else {
    top.forEach((tgt,i)=>{ const card=buildTargetCard(tgt,i); if(card) cards.appendChild(card); });
    wrap.appendChild(cards);
  }
  parent.appendChild(wrap);
}
function renderRaidChoiceButtons(x,y,recMil,mil){
  const c=raidTroopChoices(recMil,mil);
  if(mil<=0) return '<div class="k" style="color:var(--bad);font-size:11px;margin-top:6px">'+t("army.needMilitiaTab")+'</div>';
  return `<button class="btn gold sm" style="margin-top:9px;width:100%" onclick="doAttackNpc(${x},${y},${c.safe})">${t("army.safeRaid",{n:c.safe})}</button>
    <button class="btn sm" style="margin-top:6px;width:100%" onclick="doAttackNpc(${x},${y},${c.full})">${t("army.fullRaid",{n:c.full})}</button>
    <button class="btn sm" style="margin-top:6px;width:100%" onclick="doAttackNpc(${x},${y},${c.greedy})">${t("army.greedyRaid",{n:c.greedy})}</button>`;
}
async function doTrain(unit,n,name){
  if(!statusHasVillage()){
    toast(t("common.needVillageFirst"), true);
    await repairMissingVillage();
    return;
  }
  const blds=((S.status&&S.status.village)||{}).buildings||{};
  if(Number(blds.barracks||0)<=0){
    toast(t("army.needBarracks"), true);
    switchTab("village");
    return;
  }
  if(busyGate()) return; S.busy=true;
  try{
    const r=await apiPostConfirm("/api/game/quick/train?unit="+encodeURIComponent(unit)+"&n="+n,{});
    if(r.ok){
      toast(t("army.trainQueued",{n,name}));
      // P1-1b: the queue row only appears on the NEXT tick — acknowledge the
      // order instantly (same pending-chip path the flow actions already use).
      if(typeof registerPendingOrder==="function")
        registerPendingOrder("train", unit, t("orders.trainLine",{n:n, unit:name||unit}));
      // R13-B-FIX: eager tick-aligned poll so army card counts + HUD food
      // upkeep update within ~1 tick instead of the next scheduled poll.
      if(typeof pollSchedulerNow==="function") pollSchedulerNow();
    }
  }catch(e){ toast(name+": "+e.message,true); } finally{ S.busy=false; }
}
