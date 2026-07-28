"use strict";

const ISO_POS = {

  lumberyard:[0,0], farm:[1,0], clay_pit:[2,0],

  barracks:[0,1],   hq:[1,1],   warehouse:[2,1],

  iron_mine:[0,2],  wall:[1,2], crop_field:[2,2],

  workshop:[3,1],

};

const FIELD_SET = new Set(FIELD_ORDER);

const CENTER_SET = new Set(CENTER_ORDER);



function selectBuildingPlot(id, slotIndex){
  // R15 BLOK A (2026-07-16) — slot contract: click NEVER steals build.
  // R11-3 + R11-4 introduced auto-routing (workshop/barracks → Army,
  // market → openMarketModal) that fired unconditionally on click. Owner
  // R15 playtest hit two regressions from this: (1) empty barracks/workshop
  // slot click jumps to an empty Army tab instead of showing the Build
  // CTA — game unbuildable; (2) empty market slot opens the trade modal
  // (with no wares because unbuilt) instead of the Build CTA. Fix: ALWAYS
  // show the inspector; the "Open <section>" affordance moves to a
  // secondary CTA inside the inspector, visible only when the building
  // is already built (lv >= 1). Primary CTA stays Build/Upgrade.
  S.selectedBuilding=id;
  // field_slots_v1: remember WHICH ring slot is selected so the inspector and
  // the upgrade command target this one field, not the whole type.
  S.selectedFieldSlot=(slotIndex!=null&&FIELD_RING_PATTERN[slotIndex]===id)?Number(slotIndex):null;
  S._showResearchInspector=false;
  renderBuildingInspector(id);

  document.querySelectorAll(".isoBld.sel,.village-slot.sel").forEach(e=>e.classList.remove("sel"));

  const tok=(S.selectedFieldSlot!=null)
    ?document.querySelector(`.village-slot[data-slot-index="${S.selectedFieldSlot}"]`)
    :document.querySelector(`.isoBld[data-bid="${id}"], .village-slot[data-bid="${id}"]`);

  if(tok) tok.classList.add("sel");

}

/* field_slots_v1 — per-slot level truth from status (falls back to type level). */
function fieldSlotLevel(slotIndex){
  const v=(S.status&&S.status.village)||{};
  const fs=v.field_slots;
  if(fs&&typeof fs==="object"&&fs[String(slotIndex)]!=null) return Number(fs[String(slotIndex)])||0;
  const id=FIELD_RING_PATTERN[slotIndex];
  return Number((v.buildings||{})[id]||0);
}
function fieldSlotOrdinal(slotIndex){
  const id=FIELD_RING_PATTERN[slotIndex];
  let n=0;
  for(let i=0;i<=slotIndex&&i<FIELD_RING_PATTERN.length;i++){ if(FIELD_RING_PATTERN[i]===id) n++; }
  return n;
}
function fieldSlotDisplayName(id, slotIndex){
  const name=bldName(id);
  if(slotIndex==null||FIELD_RING_PATTERN[slotIndex]!==id) return name;
  return t("village.fieldSlotName",{name:name,n:fieldSlotOrdinal(slotIndex)});
}



function inspectorEffectHint(id, lv, eff){

  const prod=eff.estimated_base_production_per_tick||{};

  if(FIELD_SET.has(id)||id==="farm"){

    const k={lumberyard:"wood",clay_pit:"clay",iron_mine:"iron",crop_field:"food",farm:"food"}[id];

    // The winning village.effectProd template uses {n}+{res} (localized). Passing
    // {val}+raw key leaked a literal "{n}" and an English resource name.
    if(k&&prod[k]) return t("village.effectProd", {n:prod[k], res:resName(k)||k});

  }

  if(id==="warehouse"&&eff.resource_cap) return t("village.effectCap", {cap:Number(eff.resource_cap).toLocaleString()});

  if(id==="barracks"&&lv>0) return t("village.effectBarracks");

  if(id==="hq"&&lv>0) return t("village.effectHq");

  return "";

}

function projectionHint(proj){
  if(!proj||typeof proj!=="object") return "";
  const key=proj.hint_key;
  if(!key) return "";
  const params=Object.assign({}, proj.hint_params||{});
  if(params.res) params.res=resName(params.res)||params.res;
  return t(key, params);
}



function villageResearchChipHtml(){
  const st=S.status||{};
  const rs=st.research_surface||{};
  const rq=st.research_queue;
  const active=st.research_active||rs.research_active||((Array.isArray(rq)&&rq.length)?true:false);
  const hasTree=(Array.isArray(rs.tree)&&rs.tree.length)||(Array.isArray(rs.catalog)&&rs.catalog.length);
  const hasLab=!!rs.has_lab;
  let label="";
  if(active&&rs.active_key){
    label=researchTechLabel({label_key:"research."+rs.active_key,research_key:rs.active_key,name:rs.active_key});
    const eta=Math.max(0,Number(rs.ticks_left)||0);
    if(eta) label+=" · "+t("research.eta",{n:eta});
  } else if(hasLab||hasTree){
    label=t("village.researchChipReady");
  } else if(active){
    label=t("village.researchActive");
  } else {
    label=t("village.researchDeferred");
  }
  if(!label&&Array.isArray(rq)&&rq.length){
    const resolved=resolveLabel(rq[0]);
    if(resolved) label=resolved;
  }
  const cls=active?"chip research-chip-active":"chip"+((hasLab||hasTree)?" research-chip-ready":" tag");
  const click=(hasLab||hasTree||active)?` role="button" tabindex="0" class="${cls} clickable research-chip-open" onclick="openResearchPanel()"`:` class="${cls}"`;
  return `<span${click} data-testid="village-research-chip">${escHtml(label)}</span>`;
}
/* research panel rendered via renderResearchPanel() in inspector — see openResearchPanel() */

function villageGearInspectorLink(){
  const sal=(S.status&&S.status.salvage_suggestion)||null;
  const craft=(S.status&&S.status.craft_suggestion)||null;
  if(!sal&&!craft) return "";
  const kind=craft?"craft":"salvage";
  const lbl=craft?(resolveLabel(craft)||t("village.gearCraftLink")):(resolveLabel(sal)||t("village.gearSalvageLink"));
  return `<button type="button" class="btn sm gold" style="width:100%;margin-top:10px" data-testid="village-gear-flow-link" onclick="openGearFlowAction('${kind}')">${escHtml(lbl)}</button>`;
}

function villagerPoolSummary(){
  const pool=(S.status&&S.status.villager_pool)||null;
  if(!pool||typeof pool!=="object") return null;
  const alive=Number(pool.alive||0);
  const wounded=Number(pool.wounded||0);
  const total=Number(pool.total||0);
  if(!total&&!alive&&!wounded) return null;
  return {alive,wounded,total};
}

function renderVillagerPoolChip(){
  const s=villagerPoolSummary();
  if(!s){
    if(typeof villagersEnabled==="function"&&villagersEnabled()) return "";
    return `<span class="chip villager-pool-chip" data-testid="villager-pool-chip" title="${escHtml(t("villager.poolTotalHint"))}">👷 ${escHtml(t("villager.poolTotalHint"))}</span>`;
  }
  const woundedLine=s.wounded>0?` · ${t("villager.wounded",{n:s.wounded})}`:"";
  return `<span class="chip villager-pool-chip" data-testid="villager-pool-chip" title="${escHtml(t("villager.poolHint"))}">👷 ${t("villager.alive",{n:s.alive})}${woundedLine}</span>`;
}

function renderEconomyPressureBanner(){
  const ep=(S.status&&Array.isArray(S.status.economy_pressure))?S.status.economy_pressure:[];
  const top=ep[0];
  if(!top||!top.summary) return null;
  const rec=top.recommend?String(top.recommend):"";
  const click=rec?` onclick="selectBuildingPlot('${rec}')"`:"";
  const cls="economy-pressure-banner"+(rec?" clickable":"");
  return `<div class="${cls}" data-testid="economy-pressure-banner"${click}><span class="ep-icon" aria-hidden="true">💡</span><span><b>${escHtml(t("economy.recommendedNext"))}</b> ${escHtml(feedSummaryText(top))}${rec?`<span class="ep-build"> → ${escHtml(bldName(rec)||rec)}</span>`:""}</span></div>`;
}

// Storage pressure from the aggregate resource_cap (building_effects). Only when
// the backend actually provides a cap — no fabricated numbers.
function villageStoragePct(){
  const v=(S.status&&S.status.village)||{};
  const cap=Math.floor(Number((v.building_effects||{}).resource_cap||0));
  if(cap<=0) return null;
  const res=v.resources||{};
  const maxRes=Math.max(0,...["wood","clay","iron","food"].map(k=>Math.floor(Number(res[k]||0))));
  return {pct:Math.min(100,Math.round(maxRes/cap*100)), cap:cap};
}
// Jump to a building: switch to the view that holds it, then select its slot.
function villageFocusBuilding(id){
  const bid=String(id||""); if(!bid) return;
  const isField=(typeof FIELD_SET!=="undefined"&&FIELD_SET.has(bid));
  if(typeof setVillageView==="function") setVillageView(isField?"fields":"interior");
  setTimeout(()=>{ if(typeof selectBuildingPlot==="function") selectBuildingPlot(bid); },40);
}
window.villageFocusBuilding=villageFocusBuilding;
// Compact command bar for the DOMINANT fullscreen village: what to build next
// (economy bottleneck + recommended building) and storage pressure — the guidance
// that previously only showed in the non-fullscreen panel.
// Defense posture from existing status: how many units are home to defend, the
// wall level, and whether the army is out on a raid (exposed).
function villageDefenseState(){
  const troops=(S.status&&S.status.troops)||{};
  const home=Math.floor(Number(troops.militia||0))+Math.floor(Number(troops.archer||0))+Math.floor(Number(troops.scout||0));
  const v=(S.status&&S.status.village)||{};
  const wall=Math.floor(Number((v.buildings||{}).wall||0));
  const travels=(typeof activeTravels==="function")?activeTravels():((S.status&&S.status.travels)||[]);
  const away=(travels||[]).some(tr=>{
    if(typeof isHostileTravel==="function"&&isHostileTravel(tr)) return false; // enemy incoming, not our army
    if(tr.phase==="return"||tr.mission==="return") return false;               // troops coming back
    return Number(tr.from_x)===Number(v.x)&&Number(tr.from_y)===Number(v.y);   // outbound from home
  });
  return {home:home, wall:wall, away:away};
}
// Priority alert strip (v713 slice 5): at most 3 alerts, priority-ordered,
// each with a REAL trigger read from status and a click that leads to the
// fix. Incoming always outranks the rest. Renders in the fullscreen scene
// (the legacy economy-pressure banner stays on the legacy panel only).
function renderVillagePriorityAlerts(){
  const s=S.status||{};
  const v=s.village||{};
  if(!v||!(typeof statusHasVillage==="function"?statusHasVillage():v.id)) return null;
  const alerts=[];
  const travels=(typeof activeTravels==="function")?activeTravels():[];
  const hostile=travels.filter(tr=>typeof isHostileTravel==="function"&&isHostileTravel(tr));
  if(hostile.length){
    const eta=(typeof travelEtaTicks==="function")?travelEtaTicks(hostile[0]):0;
    alerts.push({id:"va-incoming",cls:"va-danger",ic:"🛡",txt:t("village.alert.incoming",{n:eta}),go:()=>switchTab("army")});
  }
  const prod=((v.building_effects||{}).estimated_base_production_per_tick)||{};
  const upkeep=s.troop_upkeep||{};
  const netFood=Math.floor(Number(prod.food)||0)-Math.max(0,Math.floor(Number(upkeep.food_per_tick)||0));
  const foodNow=Math.floor(Number((v.resources||{}).food)||0);
  if(netFood<0||(upkeep.enabled&&Number(upkeep.food_per_tick)>0&&foodNow<=0)){
    alerts.push({id:"va-food",cls:"va-danger",ic:"‼",txt:t("village.alert.foodDeficit"),go:()=>villageFocusBuilding("crop_field")});
  }
  const st=villageStoragePct();
  if(st&&st.pct>=100){
    alerts.push({id:"va-storage",cls:"va-warn",ic:"📦",txt:t("village.alert.storageFull"),go:()=>villageFocusBuilding("warehouse")});
  }
  const ds=(typeof villageDefenseState==="function")?villageDefenseState():{home:0,away:false};
  if(ds.home>0&&!ds.away){
    alerts.push({id:"va-army",cls:"va-info",ic:"⚔",txt:t("village.alert.armyReady",{n:ds.home}),go:()=>switchTab("army")});
  }
  const buildQ=((s.queues||{}).build)||[];
  const pendingB=(typeof pendingOrders==="function")?pendingOrders("build"):[];
  // A fast build can start AND finish between poll cycles, so it never
  // populates queues.build -- once the optimistic pending entry's grace
  // window expires, both signals above read empty for one render even
  // though the build just succeeded. Reuse the existing player_feed (no
  // new state): a BUILD_FINISHED within the last couple ticks counts too.
  const curTick=Math.floor(Number(s.tick)||0);
  const feed=(Array.isArray(s.player_feed)?s.player_feed:[]);
  const justFinished=feed.length&&String(feed[0].kind||"")==="BUILD_FINISHED"
    &&curTick-Math.floor(Number(feed[0].tick)||0)<=2;
  if(!buildQ.length&&!pendingB.length&&!justFinished){
    const rec=(((s.economy_pressure||[])[0])||{}).recommend;
    alerts.push({id:"va-build",cls:"va-info",ic:"🏗",txt:t("village.alert.buildersIdle"),
      go:()=>{ if(rec) villageFocusBuilding(String(rec)); else if(typeof setVillageView==="function") setVillageView("interior"); }});
  }
  const top=alerts.slice(0,3);
  if(!top.length) return null;
  const strip=el("div","village-alert-strip");
  strip.dataset.testid="village-alert-strip";
  top.forEach(a=>{
    const b=el("button","va-item "+a.cls,`<span class="va-ic" aria-hidden="true">${a.ic}</span><span class="va-txt">${escHtml(a.txt)}</span>`);
    b.type="button";
    b.dataset.testid=a.id;
    b.onclick=a.go;
    strip.appendChild(b);
  });
  return strip;
}
window.renderVillagePriorityAlerts=renderVillagePriorityAlerts;

function renderVillageIdentityStrip(){
  // My fortress at a glance (#34): handle+faction, coords, population, production/tick,
  // current focus, named threat. Everything read from status — a village NAME does not
  // exist as a concept, so none is invented.
  const s=S.status||{};
  const v=s.village||{};
  if(!v||!(typeof statusHasVillage==="function"?statusHasVillage():v.id)) return null;
  const strip=el("div","village-identity");
  strip.dataset.testid="village-identity";
  // CONTRACT art.1/2 D (2026-07-18, playtest F1+F2): the entry flow persists the
  // chosen commander name as `display_name` (not `nickname`), so this used to fall
  // through to `player_id` and render the raw internal id ("guest_00010 · Humans")
  // as the village headline — while the name the player typed was never shown
  // anywhere. Same contract as the me-pill in shell.js (R15 BLOK E): prefer the
  // chosen name, never expose the raw id, fall back to a neutral label.
  let nick=String((S.sess&&(S.sess.display_name||S.sess.desired_name||S.sess.nickname))||"").trim();
  // beta/start may echo player_id into display_name when entry was skipped — never show it.
  if(!nick || /^guest_/i.test(nick)) nick=(typeof t==="function"?t("common.anonymous"):"Commander");
  const fid=s.faction_id||"";
  const fac=fid&&typeof factionLabel==="function"?factionLabel(fid):"";
  const hx=Number(v.x), hy=Number(v.y);
  const coords=(isFinite(hx)&&isFinite(hy))?`(${hx}|${hy})`:"";
  const pop=Number((v.villagers&&v.villagers.total)||0);
  const prod=((v.building_effects||{}).estimated_base_production_per_tick)||{};
  const prodHtml=["wood","clay","iron","food"].map(k=>{
    const n=Number(prod[k]||0);
    return n?`<span class="vi-prod-item"><span class="ic res-ic res-ic-${k}" aria-hidden="true"></span>+${n}</span>`:"";
  }).filter(Boolean).join("");
  // B5 (owner playthrough): the "Focus:" chip must show the SAME "what am I
  // doing" the taskmaster dock leads with. Reading current_goal.label alone let
  // the two diverge — the dock reconciles task-vs-claim into one effective
  // primary (and localizes it), while current_goal.label was the raw, sometimes
  // English, goal. So the chip read "Focus: Build Crop Field Level 1" next to a
  // dock saying "Postavit Pole", or "Focus: Claim reward" next to "Train
  // militia". Derive from the dock's effective primary so they can't contradict.
  let goal=((s.player_flow||{}).current_goal||{}).label||"";
  if(typeof taskmasterPrimaryAction==="function"&&typeof taskmasterEffectivePrimary==="function"){
    const claimAct=((s.player_flow||{}).available_actions||[]).find(a=>a&&a.id==="claim_reward"&&a.enabled!==false);
    const eff=taskmasterEffectivePrimary(taskmasterPrimaryAction(),claimAct);
    const effLabel=eff&&(typeof resolveLabel==="function"?resolveLabel(eff):null)||(eff&&eff.label);
    if(effLabel) goal=effLabel;
  }
  const threatName=(((s.target_deck||[]).find(e=>e&&String(e.threat_name||"").trim()))||{}).threat_name||"";
  // #4a: persistent threat-level chip (status.threat, same truth /api/game/threat serves) so the
  // player sees the defense beat rising BEFORE a strike schedules — not only during its brief warning
  // window. CALM stays quiet (no chip); the prominent incoming alert + defense banner cover imminence.
  const threatLevel=String(((s.threat||{}).level)||"CALM");
  const threatLevelChip=(threatLevel==="WARY"||threatLevel==="DANGER")
    ?`<span class="vi-chip vi-threat-level vi-threat-${threatLevel.toLowerCase()}" data-testid="village-identity-threat-level">${escHtml(t("village.identity.threatLevel."+threatLevel.toLowerCase()))}</span>`
    :"";
  // army/hero/wall status chips (v713 slice 5) — existing aggregates only
  const troops=s.troops||{};
  const home=["militia","archer","scout"].reduce((n,k)=>n+Math.max(0,Math.floor(Number(troops[k])||0)),0);
  const travels=(typeof activeTravels==="function")?activeTravels():[];
  const marching=travels.filter(tr=>!(typeof isHostileTravel==="function"&&isHostileTravel(tr))).length;
  const training=(((s.queues||{}).train)||[]).reduce((n,it)=>n+Math.max(1,Math.floor(Number(it&&it.amount)||1)),0);
  const armyChip=(home||marching||training)
    ?`<span class="vi-chip vi-army" data-testid="village-identity-army">⚔ ${escHtml(t("village.identity.army",{home:home,out:marching,train:training}))}</span>`:"";
  const expItems=((s.active_expeditions||{}).items)||[];
  const heroAway=expItems.some(it=>it&&["SENT","ARRIVED","IN_PROGRESS"].includes(String(it.status||"")));
  const heroChip=(s.hero&&s.hero.id)
    ?`<span class="vi-chip vi-hero" data-testid="village-identity-hero">🧙 ${escHtml(heroAway?t("village.identity.heroExpedition"):t("village.identity.heroHome"))}</span>`:"";
  const wallLv=Math.floor(Number((v.buildings||{}).wall)||0);
  const wallChip=wallLv?`<span class="vi-chip vi-wall" data-testid="village-identity-wall">🧱 ${escHtml(t("village.identity.wall",{n:wallLv}))}</span>`:"";
  strip.innerHTML=
    `<span class="vi-title" data-testid="village-identity-title">${escHtml(nick)}${fac?` · ${escHtml(fac)}`:""}</span>`+
    // #4a: the danger signal LEADS the strip (never trails behind the wider chips where the
    // right-side task panel would occlude it on desktop) — a threat you can't see is no warning.
    threatLevelChip+
    (coords?`<span class="vi-chip vi-coords">${coords}</span>`:"")+
    (pop?`<span class="vi-chip vi-pop" title="${escHtml(t("village.identity.population",{n:pop}))}"><span class="ui-ic ui-ic-user" aria-hidden="true"></span> ${pop}</span>`:"")+
    (prodHtml?`<span class="vi-chip vi-prod">${prodHtml}</span>`:"")+
    armyChip+heroChip+wallChip+
    (goal?`<span class="vi-chip vi-focus">${escHtml(t("village.identity.focus",{label:goal}))}</span>`:"")+
    (threatName?`<span class="vi-chip vi-threat" data-testid="village-identity-threat">${escHtml(t("village.identity.threat",{name:threatName}))}</span>`:"");
  return strip;
}

// Multi-Village Phase 1 (2026-07-13): lets the player pick which owned
// village status/village describe. Nothing to switch to with 0-1 villages,
// so it renders nothing rather than an empty/single-item control.
function renderVillageSwitcher(){
  const villages=(S.status&&S.status.villages)||[];
  if(villages.length<2) return null;
  const wrap=el("div","village-switcher");
  wrap.dataset.testid="village-switcher";
  villages.forEach(vv=>{
    const btn=el("button","village-switcher-item"+(vv.active?" active":""));
    btn.type="button";
    btn.dataset.testid="village-switcher-item";
    btn.textContent=vv.name||vv.id;
    if(vv.active) btn.setAttribute("aria-current","true");
    btn.onclick=()=>{ if(!vv.active&&typeof switchActiveVillage==="function") switchActiveVillage(vv.id); };
    wrap.appendChild(btn);
  });
  return wrap;
}

function renderVillageCommandBar(){
  const ep=((S.status&&S.status.economy_pressure)||[])[0];
  const st=villageStoragePct();
  const hasV=(typeof statusHasVillage==="function")?statusHasVillage():!!(S.status&&S.status.village);
  if((!ep||!ep.summary)&&!st&&!hasV) return null;
  const bar=el("div","village-command-bar");
  bar.dataset.testid="village-command-bar";
  let h="";
  if(ep&&ep.summary){
    const rec=ep.recommend?String(ep.recommend):"";
    const recChip=rec?`<button type="button" class="vcb-rec-chip" data-testid="vcb-recommend" data-bid="${escHtml(rec)}" onclick="villageFocusBuilding('${rec.replace(/'/g,"\\'")}')">→ ${escHtml(bldName(rec)||rec)}</button>`:"";
    h+=`<div class="vcb-item vcb-bottleneck" data-testid="vcb-bottleneck"><span class="vcb-ic" aria-hidden="true">💡</span><span class="vcb-text">${escHtml(feedSummaryText(ep))}</span>${recChip}</div>`;
  }
  if(st){
    const warn=st.pct>=85;
    h+=`<div class="vcb-item vcb-storage${warn?" warn":""}" data-testid="vcb-storage"><span class="vcb-ic" aria-hidden="true">📦</span><span class="vcb-text">${escHtml(t("village.storagePct",{pct:st.pct}))}</span></div>`;
  }
  if(hasV){
    const ds=villageDefenseState();
    const vuln=ds.away||ds.home<=0;
    h+=`<div class="vcb-item vcb-defense${vuln?" warn":""}" data-testid="vcb-defense"><span class="vcb-ic" aria-hidden="true">🛡️</span><span class="vcb-text">${escHtml(t("village.defenders",{n:ds.home}))} · ${escHtml(t("village.wallLevel",{n:ds.wall}))}</span>${vuln?`<span class="vcb-vuln" data-testid="vcb-vulnerable">${escHtml(t("village.vulnerable"))}</span>`:""}</div>`;
  }
  // live research + workshop chips (v713 slice 6) — read-time projections only
  if(hasV){
    const rs=(S.status&&S.status.research_surface)||{};
    if(rs.research_active&&rs.active_key){
      const lbl=(typeof researchTechLabel==="function")
        ? researchTechLabel({label_key:"research."+rs.active_key,research_key:rs.active_key,name:rs.active_key})
        : String(rs.active_key);
      const left=Math.max(0,Number(rs.ticks_left)||0);
      h+=`<div class="vcb-item vcb-research" data-testid="vcb-research"><span class="vcb-ic" aria-hidden="true">🔬</span><span class="vcb-text">${escHtml(lbl)}${left?` · ${escHtml(t("research.eta",{n:left}))}`:""}</span></div>`;
    }
    const sg=(S.status&&S.status.squad_gear)||{};
    const avail=Array.isArray(sg.available_gear)?sg.available_gear:[];
    const ready=avail.reduce((n,g)=>n+Math.max(0,Math.floor(Number(g&&g.quantity)||0)),0);
    const crafts=Array.isArray(sg.craftable)?sg.craftable:[];
    const now=crafts.filter(c=>c&&c.unlocked&&c.workshop_ok&&c.affordable).length;
    const missing=crafts.filter(c=>c&&c.unlocked&&c.workshop_ok&&!c.affordable).length;
    if(ready||now||missing){
      const gearPct=Math.floor(Number(((S.status||{}).gear_combat||{}).damage_bonus_pct)||0);
      let txt=`${t("village.workshop.ready",{n:ready})} · ${t("village.workshop.craftable",{n:now})}`;
      if(missing) txt+=` · ${t("village.workshop.missingMat",{n:missing})}`;
      if(gearPct>0) txt+=` · ${t("village.gearScore",{n:gearPct})}`;
      h+=`<div class="vcb-item vcb-workshop clickable" data-testid="vcb-workshop" role="button" tabindex="0"><span class="vcb-ic" aria-hidden="true">🔨</span><span class="vcb-text">${escHtml(txt)}</span></div>`;
    }
  }
  if(!h) return null;
  bar.innerHTML=h;
  const ws=bar.querySelector(".vcb-workshop");
  // the chip promises gear — land on the OPEN squad workshop, not a closed drawer
  if(ws) ws.onclick=()=>{ if(typeof openArmyGearDrawer==="function") openArmyGearDrawer(); else villageFocusBuilding("workshop"); };
  return bar;
}
window.villageDefenseState=villageDefenseState;
window.renderVillageCommandBar=renderVillageCommandBar;

// Build-queue focus (v713 slice 6): the village scene OWNS the build queue —
// one dominant panel with the running build and its finish tick straight from
// queues.build (Active Orders drops its build/train rows on this scene so the
// two surfaces never say the same thing twice).
function renderVillageBuildFocus(){
  const buildQ=(((S.status&&S.status.queues)||{}).build)||[];
  const pendingB=(typeof pendingOrders==="function")?pendingOrders("build"):[];
  if(!buildQ.length&&pendingB.length){
    // Just queued, not yet on a tick: acknowledge the click right away.
    const wrapP=el("div","village-build-focus");
    wrapP.dataset.testid="village-build-focus";
    wrapP.innerHTML=`<div class="vbf-title">${escHtml(t("village.buildFocus.title"))}</div>`+
      pendingB.slice(0,3).map(p=>`<div class="vbf-row vbf-current" data-testid="village-build-row-pending">🏗 <b>${escHtml(p.label)}</b> · ${escHtml(t("orders.pending"))}</div>`).join("");
    return wrapP;
  }
  if(!buildQ.length) return null;
  const tick=Math.floor(Number((S.status&&S.status.tick)||0));
  const wrap=el("div","village-build-focus");
  wrap.dataset.testid="village-build-focus";
  const rows=buildQ.slice(0,3).map((a,i)=>{
    const bid=String(a.building_id||a.building||"?");
    const lv=Math.floor(Number(a.level||a.target_level||0));
    const eta=Math.floor(Number(a.eta_tick||a.finish_tick||a.done_tick||a.ready_tick||0));
    const left=eta>tick?eta-tick:0;
    const name=(typeof bldName==="function"&&bldName(bid))||bid;
    // P1-1a: live-ticking remainder appended so the build countdown visibly
    // ticks between polls (eta_live_v1 rewrites the span every second).
    const live=(left&&typeof etaLiveSpanHtml==="function")?etaLiveSpanHtml(eta):"";
    const etaTxt=left?` · ⏳ ${escHtml(t("village.buildFocus.eta",{left:left,tick:eta}))}${live?(" · "+live):""}`:"";
    return `<div class="vbf-row${i===0?" vbf-current":""}" data-testid="village-build-row" data-bid="${escHtml(bid)}">🏗 <b>${escHtml(name)}</b>${lv?` → Lv${lv}`:""}${etaTxt}</div>`;
  }).join("");
  const more=buildQ.length>3?`<div class="vbf-more">+${buildQ.length-3}</div>`:"";
  wrap.innerHTML=`<div class="vbf-title">${escHtml(t("village.buildFocus.title"))}</div>${rows}${more}`;
  wrap.querySelectorAll(".vbf-row").forEach(row=>{
    row.onclick=()=>{ if(typeof villageFocusBuilding==="function") villageFocusBuilding(row.dataset.bid); };
  });
  return wrap;
}
window.renderVillageBuildFocus=renderVillageBuildFocus;

// Welcome-back summary (v713 slice 1, evolved from Travian spine B2):
// "since last time" now means it — events are filtered by the tick the
// player last saw the village (localStorage, per player), army/incoming
// rows read live travels, and exactly ONE gold Next action comes from the
// flow. Nothing new and no incoming -> no panel. Still read-only over
// existing feed/flow/travel data — no new events, no new store.
const VSL_SEEN_KEY="aurion.village.last_seen_tick.v1";
function vslLastSeenTick(){
  try{
    const raw=JSON.parse(localStorage.getItem(VSL_SEEN_KEY)||"null");
    const pid=String((S.sess&&S.sess.player_id)||"");
    if(raw&&typeof raw==="object"&&raw[pid]!=null) return Number(raw[pid]);
  }catch(_e){}
  return NaN;
}
function vslMarkSeen(tick){
  try{
    const pid=String((S.sess&&S.sess.player_id)||"");
    let raw=null;
    try{ raw=JSON.parse(localStorage.getItem(VSL_SEEN_KEY)||"null"); }catch(_e2){ raw=null; }
    if(!raw||typeof raw!=="object") raw={};
    raw[pid]=Math.floor(Number(tick)||0);
    localStorage.setItem(VSL_SEEN_KEY, JSON.stringify(raw));
  }catch(_e){}
}
function dismissWelcomeBack(){
  S._vslSnap=[];
  if(S.tab==="village"&&typeof renderVillage==="function") renderVillage();
}
window.dismissWelcomeBack=dismissWelcomeBack;
const VSL_KIND_ICONS={BUILD_FINISHED:"🏗",TRAIN_FINISHED:"🛡",RAID_RESULT:"⚔",
  DUNGEON_RESULT:"⚔",RETALIATION_RESULT:"⚔",SCOUT_RESULT:"🔭",QUEST_REWARD_CLAIMED:"🎁"};
function villageSinceLastTimeHtml(){
  const feed=((S.status&&Array.isArray(S.status.player_feed))?S.status.player_feed:[])
    .filter(it=>typeof isRejectedFeedItem!=="function"||!isRejectedFeedItem(it));
  const curTick=Math.floor(Number(S.status&&S.status.tick)||0);
  if(S._vslSnap===undefined){
    const last=vslLastSeenTick();
    // first ever visit (no stored tick): nothing is "since last time" — don't dump history
    S._vslSnap=isFinite(last)
      ?feed.filter(it=>it&&String(it.status||"")!=="failed"&&Number(it.tick)>last).slice(0,3)
      :[];
    vslMarkSeen(curTick);
  }
  const snap=S._vslSnap||[];
  const travels=(typeof activeTravels==="function")?activeTravels():[];
  const incoming=travels.filter(tr=>typeof isHostileTravel==="function"&&isHostileTravel(tr));
  if(!snap.length&&!incoming.length) return null;
  const wrap=el("div","village-since-last village-welcome-back");
  wrap.dataset.testid="village-since-last";
  let h=`<button type="button" class="vsl-dismiss" data-testid="vsl-dismiss" aria-label="${escHtml(t("village.welcomeBack.dismiss"))}">✕</button>`;
  // a threat outranks good news — incoming renders first, red
  incoming.slice(0,1).forEach(tr=>{
    const eta=(typeof travelEtaTicks==="function")?travelEtaTicks(tr):0;
    h+=`<div class="vsl-row vsl-incoming" data-testid="vsl-incoming">🛡 ${escHtml(t("village.welcomeBack.incoming",{n:eta}))}</div>`;
  });
  if(snap.length){
    const rows=snap.map(it=>{
      const txt=(typeof reportItemTitle==="function"?reportItemTitle(it):null)||it.summary||"";
      const ic=VSL_KIND_ICONS[String(it.kind||"")]||"•";
      return `<div class="vsl-row" data-testid="vsl-event">${ic} ${escHtml(txt)}</div>`;
    }).join("");
    h+=`<div class="vsl-section"><div class="vsl-title">${escHtml(t("village.sinceLastTitle"))}</div>${rows}</div>`;
  }
  const own=travels.filter(tr=>!(typeof isHostileTravel==="function"&&isHostileTravel(tr)));
  const returning=own.filter(tr=>tr.phase==="return"||tr.mission==="return").length;
  if(own.length){
    h+=`<div class="vsl-row vsl-army" data-testid="vsl-army">⚔ ${escHtml(t("village.welcomeBack.armyAway",{out:own.length-returning,ret:returning}))}</div>`;
  }
  // Next = the flow's own ranking (player_flow.available_actions), one gold CTA
  let next=(typeof flowPrimaryAction==="function")?flowPrimaryAction():null;
  if(!next){
    const acts=((S.status&&S.status.player_flow)||{}).available_actions;
    next=(Array.isArray(acts)?acts:[]).find(a=>a&&a.enabled!==false)||null;
  }
  if(next){
    const lbl=(typeof resolveLabel==="function"?resolveLabel(next):null)||next.label||next.id||"";
    h+=`<div class="vsl-section vsl-next-wrap"><span class="vsl-title">${escHtml(t("village.welcomeBack.next"))}</span> <button type="button" class="btn sm gold vsl-next" data-testid="vsl-next">${escHtml(lbl)}</button></div>`;
  }
  wrap.innerHTML=h;
  const dis=wrap.querySelector(".vsl-dismiss"); if(dis) dis.onclick=dismissWelcomeBack;
  const nx=wrap.querySelector(".vsl-next");
  if(nx) nx.onclick=()=>{ if(typeof doFlowAction==="function") doFlowAction(next); };
  return wrap;
}
window.villageSinceLastTimeHtml=villageSinceLastTimeHtml;

function renderBuildingInspector(id){
  const drawer=$("#inspectorDrawer");
  const inner=buildingInspectorInnerHtml(id);
  if(!inner){
    if(typeof closeGameModal==="function") closeGameModal();
    if(drawer) drawer.classList.remove("open");
    if(typeof renderInspectorPanel==="function") renderInspectorPanel();
    return;
  }
  if(isTravianShell()){
    let body=inner;
    const lv=Number((((S.status&&S.status.village)||{}).buildings||{})[id]||0);
    if(id==="barracks"&&lv>0&&typeof renderBarracksModalBody==="function"){
      body+=renderBarracksModalBody();
    }
    if(drawer){
      drawer.classList.add("open","village-edge-panel");
      drawer.innerHTML=`<div class="inspector-card village-edge-card">${body}</div>`;
    }
    return;
  }
  if(S.useLegacyStrips&&drawer){
    drawer.classList.add("open");
    drawer.innerHTML=`<div class="inspector-card">${inner}</div>`;
  } else if(drawer){
    drawer.classList.remove("open");
    drawer.innerHTML="";
  }
  if(typeof renderInspectorPanel==="function") renderInspectorPanel();
}



function closeBuildingInspector(){
  S.selectedBuilding=null;
  S._showResearchInspector=false;
  if(typeof closeGameModal==="function") closeGameModal();
  const drawer=$("#inspectorDrawer");
  if(drawer){ drawer.classList.remove("open","village-edge-panel"); drawer.innerHTML=""; }
  document.querySelectorAll(".isoBld.sel,.village-slot.sel").forEach(e=>e.classList.remove("sel"));
  if(typeof renderInspectorPanel==="function") renderInspectorPanel();
}

window.closeBuildingInspector=closeBuildingInspector;



const FIELD_RING_SLOTS = 18;
const FIELD_RING_PATTERN = [
  "lumberyard","lumberyard","lumberyard","lumberyard",
  "clay_pit","clay_pit","clay_pit","clay_pit","clay_pit",
  "iron_mine","iron_mine","iron_mine","iron_mine",
  "crop_field","crop_field","crop_field","crop_field","crop_field"
];
const INTERIOR_RING = ["warehouse","granary","market","barracks","wall","workshop"];

function hasResearchLab(){
  const rs=(S.status&&S.status.research_surface)||{};
  return !!(rs.has_lab||Number(((S.status&&S.status.village)||{}).buildings||{}).workshop>0);
}

// v718: the village is ONE merged screen — setVillageView stays as a
// back-compat shim (old callers meant "focus the village scene"), the
// Fields/Village toggle itself is retired.
function setVillageView(_view){
  S.villageView="all";
  if(S.tab==="village") renderVillage();
}
window.setVillageView=setVillageView;

function polarPos(i,total,radius){
  const angle=(i/total)*Math.PI*2-Math.PI/2;
  return {x:Math.cos(angle)*radius,y:Math.sin(angle)*radius};
}

// A fresh village used to read as an empty grid of "+" slots on a dark platter.
// This lays a deterministic (no RNG) ring of Tiny Swords nature — a forest edge of
// trees behind the field ring and low bushes in the inner gaps — so the clearing
// reads as a settlement in the woods. Non-interactive, behind the slots (CSS z-index).
// Angles are in degrees (0=right, 90=down, since y grows downward); r is a fraction
// of the field-ring radius so decorations scale with the scene.
const VILLAGE_AMBIENT = [
  // Owner 2026-07-22: fewer trees — a small cluster framing the clearing, not one at
  // every field. Pushed further out (r~1.15) so they edge the scene, plus a few bushes.
  {k:"tree",a:208,r:1.16,s:1.2},{k:"tree",a:228,r:1.13,s:1.0},{k:"tree",a:322,r:1.15,s:1.16},
  {k:"bush",a:150,r:0.74,s:.8},{k:"bush",a:36,r:1.06,s:.75},{k:"bush",a:300,r:0.70,s:.82},
  // slice 3: sparse scatter (rocks + a couple small bushes) spread wide and deterministic
  // so the eye stops reading the repeating grass tile as a grid. Small, not clustered.
  {k:"rock",a:14,r:0.9,s:.55},{k:"rock",a:128,r:1.24,s:.6},{k:"rock",a:252,r:0.55,s:.5},
  {k:"rock",a:338,r:0.78,s:.5},{k:"rock2",a:100,r:0.42,s:.5},{k:"rock2",a:196,r:1.26,s:.55},
  {k:"bush",a:76,r:1.3,s:.55},
];
const VILLAGE_AMBIENT_STRIPS = {
  tree:{png:"tree1.png",frames:6}, bush:{png:"bushes.png",frames:8},
  rock:{png:"rock1.png",frames:1}, rock2:{png:"rock2.png",frames:1},
};
function renderVillageAmbient(scene,m){
  const layer=el("div","village-ambient");
  layer.dataset.testid="village-ambient";
  VILLAGE_AMBIENT.forEach((d,i)=>{
    const rad=d.a*Math.PI/180;
    const px=Math.round(Math.cos(rad)*m.radius*d.r);
    const py=Math.round(Math.sin(rad)*m.radius*d.r);
    const sp=VILLAGE_AMBIENT_STRIPS[d.k];
    const it=el("div","village-decor decor-"+d.k);
    it.dataset.testid="village-decor-"+i;
    it.style.left="calc(50% + "+px+"px)";
    it.style.top="calc(50% + "+py+"px)";
    it.style.setProperty("--decor-scale",String(d.s));
    it.style.backgroundImage="url(assets/tiny_swords/"+sp.png+")";
    it.style.backgroundSize=(sp.frames*100)+"% 100%";
    layer.appendChild(it);
  });
  scene.appendChild(layer);
}

function villageSceneMetrics(){
  const W=window.innerWidth||1280;
  const H=window.innerHeight||800;
  // Mobile: the ring MUST fit the real available width. Do NOT apply the desktop
  // ringScale floor (1.05) — that made the ring wider than a 390px screen. Instead
  // size the radius from the scene half-width so no slot spills outside the viewport.
  if(W<=720){
    const sceneW=Math.min(920, W*0.96);
    const slotHalf=48;           // ~half slot width incl. breathing room
    const half=sceneW/2 - slotHalf - 6;
    let ringScale=half/168;
    ringScale=Math.max(0.5, Math.min(1.0, ringScale));
    const scale=1.0;             // no extra transform blow-up on mobile (avoids double-scale overflow)
    const center=Math.round(200*ringScale);
    return {scale,center,radius:Math.round(168*ringScale),ringPx:Math.round(380*ringScale),interiorRadius:Math.round(118*ringScale)};
  }
  const vmin=Math.min(W,Math.max(480,(H)-140));
  let scale=Math.min(2.6,Math.max(1.15,vmin/420));
  let ringScale=Math.min(2.6,Math.max(1.05,vmin/480));
  // Round 11 R11-2 (owner playtest 15.7.: "spodní budovy — železné doly,
  // hliniště č.3/4 — jsou na hraně/za hranou viewportu"). scale (CSS
  // transform) compounds with ringScale (slot position offsets), so the
  // full ring footprint = (168*ringScale + slotHalf) * scale can exceed
  // the available height once HUD + dock take their share.
  // Fix: cap ONLY the CSS transform scale, keep ringScale intact so
  // ring-slot spacing stays wide enough for the 52px field slots to not
  // overlap each other (18 slots × 52px need 2π·r ≥ 936, so r ≥ 149).
  // Round 11 R11-2 + Round 12 R12-D4: cap ringScale directly (position
  // offsets are ringScale * 168 + slot centered at the scene). The CSS
  // transform handles compound visual scaling but only when the selector
  // matches; capping ringScale gives us a guaranteed fallback bound.
  // R12-D4 raised chromeH 260→320 after CSS min-height clamp: parent
  // flex still centers scene ~22px lower than the max-height alone
  // would predict, so we reserve more headroom on both halves to keep
  // the outer-ring slots fully inside 1280×800.
  const chromeH = 320;
  const availH = Math.max(320, H - chromeH);
  const slotHalfPx = 48;
  const maxHalf = availH / 2;
  const maxRingScale = (maxHalf - slotHalfPx) / 168;
  if (ringScale > maxRingScale){
    ringScale = Math.max(0.7, maxRingScale);
  }
  const maxScale = maxHalf / (168 * ringScale + slotHalfPx);
  if (scale > maxScale){
    scale = Math.max(0.7, maxScale);
  }
  const center=Math.round(200*ringScale);
  return {scale,center,radius:Math.round(168*ringScale),ringPx:Math.round(380*ringScale),interiorRadius:Math.round(118*ringScale)};
}

function attachTravianSceneScale(scene){
  if(!isTravianShell()||!scene) return;
  const m=villageSceneMetrics();
  scene.classList.add("travian-scene-scaled");
  scene.style.setProperty("--travian-scale",String(m.scale));
  scene.dataset.sceneScale=String(m.scale.toFixed(2));
}

function applyStageViewportScale(stage){
  if(!stage||!isTravianShell()) return;
  stage.querySelectorAll(".travian-fields-scene,.travian-interior-scene").forEach(attachTravianSceneScale);
}
window.applyStageViewportScale=applyStageViewportScale;

function fieldResourceKey(id){
  return {lumberyard:"wood",clay_pit:"clay",iron_mine:"iron",crop_field:"food",farm:"food"}[id]||"";
}

function fieldProdRate(id, eff){
  const k=fieldResourceKey(id);
  if(!k||!eff) return 0;
  const prod=(eff.estimated_base_production_per_tick)||{};
  return Number(prod[k]||0);
}

function fieldBuildCostHtml(action){
  if(!action||!action.cost||typeof action.cost!=="object") return "";
  const parts=Object.keys(action.cost).filter(k=>Number(action.cost[k])>0).map(k=>{
    return `${Number(action.cost[k])} ${escHtml(resName(k)||k)}`;
  });
  if(!parts.length) return "";
  return `<span class="field-build-cost">${escHtml(t("village.costLabel"))}: ${parts.join(", ")}</span>`;
}

function fieldSlotLabelHtml(id, lv, prodRate, action, displayName){
  const name=displayName||bldName(id);
  if(lv>0){
    const prodPart=prodRate>0?`<span class="prod">+${prodRate}/tick</span>`:"";
    return `<div class="field-card-label" data-testid="field-slot-label"><b>${escHtml(name)} Lv${lv}</b>${prodPart}</div>`;
  }
  const costHtml=fieldBuildCostHtml(action);
  return `<div class="field-card-label" data-testid="field-slot-label"><b>${escHtml(name)}</b><span class="build-hint">${escHtml(t("village.buildShort"))}</span>${costHtml}</div>`;
}

function fieldIllustrationSvg(id, lv){
  const built=Number(lv)>0;
  const lvBadge=`<span class="field-lv-badge">${built?("L"+lv):"+"}</span>`;
  const emptyCls=built?"":" field-art-empty";
  const typeCls="field-art-"+String(id).replace(/_/g,"-");
  // v720 phase 2: resource parcels prefer the stylized isometric sprites;
  // ghost state rides the existing field-art-empty class.
  const styled=(typeof stylizedBuildingSpriteSvg==="function")?stylizedBuildingSpriteSvg(id):null;
  const sprite=styled||(typeof buildingSpriteHtml==="function"?buildingSpriteHtml(id, lv, fieldTypeIcon(id)):`<span class="bld-fallback">${fieldTypeIcon(id)}</span>`);
  return `<div class="field-art field-art-asset${emptyCls} ${typeCls}" data-field-type="${id}"><div class="field-art-img">${sprite}</div>${lvBadge}</div>`;
}

function interiorBuildingArt(id, lv){
  const built=Number(lv)>0;
  // R15 BLOK D: for UNBUILT interior slots, don't render the sprite at
  // all — return an empty container so only the empty-slot "+" marker
  // shows through. Owner rule "prázdný slot = malý decentní marker,
  // ŽÁDNÁ ghost-silueta". Built slots still get the full-colour sprite.
  if(!built){
    return `<div class="interior-building-art interior-art-empty" data-testid="interior-empty-${id}"></div>`;
  }
  // v720 phase 1: the stylized isometric sprites (building_sprites.js) take
  // precedence; buildings not yet redrawn keep the older flat art below.
  const styled=(typeof stylizedBuildingSpriteSvg==="function")?stylizedBuildingSpriteSvg(id):null;
  if(styled){
    return `<div class="interior-building-art interior-art-${id}">${styled}<span class="field-lv-badge">L${lv}</span></div>`;
  }
  const svgs={
    hq:`<svg class="interior-building-svg" viewBox="0 0 64 72" xmlns="http://www.w3.org/2000/svg"><polygon points="32,6 58,28 58,62 6,62 6,28" fill="#c49860" stroke="#3a2810" stroke-width="1.5"/><polygon points="32,6 58,28 32,22 6,28" fill="#d4ab63"/><rect x="26" y="38" width="12" height="24" fill="#5a3820" stroke="#2a1808" stroke-width="1"/><rect x="14" y="32" width="8" height="8" fill="#9aa6bf" opacity=".6"/><rect x="42" y="32" width="8" height="8" fill="#9aa6bf" opacity=".6"/></svg>`,
    warehouse:`<svg class="interior-building-svg" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg"><rect x="10" y="28" width="44" height="28" fill="#9a8550" stroke="#3a2810" stroke-width="1.2"/><polygon points="8,28 56,28 32,14" fill="#b09860" stroke="#3a2810" stroke-width="1"/><rect x="26" y="38" width="12" height="18" fill="#6a5530" stroke="#2a1808" stroke-width="1"/><line x1="10" y1="36" x2="54" y2="36" stroke="#3a2810" stroke-width="1"/></svg>`,
    granary:`<svg class="interior-building-svg" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg"><rect x="16" y="30" width="32" height="26" fill="#c4a050" stroke="#3a2810" stroke-width="1.2"/><ellipse cx="32" cy="30" rx="16" ry="8" fill="#d4b060" stroke="#3a2810" stroke-width="1.2"/><path d="M18 22 Q32 6 46 22 Z" fill="#a88840" stroke="#3a2810" stroke-width="1.2"/><rect x="27" y="40" width="10" height="16" fill="#6a5020" stroke="#2a1808" stroke-width="1"/><line x1="20" y1="36" x2="44" y2="36" stroke="#3a2810" stroke-width="1"/></svg>`,
    market:`<svg class="interior-building-svg" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg"><rect x="12" y="34" width="40" height="8" fill="#8a6a4a" stroke="#3a2810" stroke-width="1.2"/><polygon points="8,34 56,34 48,18 16,18" fill="#c05840" stroke="#3a2810" stroke-width="1.2"/><line x1="16" y1="34" x2="16" y2="58" stroke="#5a4030" stroke-width="2.5"/><line x1="48" y1="34" x2="48" y2="58" stroke="#5a4030" stroke-width="2.5"/><circle cx="24" cy="46" r="4" fill="#c49040" stroke="#3a2810" stroke-width="1"/><circle cx="34" cy="48" r="4" fill="#a8b060" stroke="#3a2810" stroke-width="1"/><circle cx="42" cy="45" r="3.5" fill="#c05840" stroke="#3a2810" stroke-width="1"/></svg>`,
    barracks:`<svg class="interior-building-svg" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg"><rect x="12" y="26" width="40" height="30" fill="#8a6a4a" stroke="#3a2810" stroke-width="1.2"/><polygon points="10,26 54,26 32,12" fill="#a08058" stroke="#3a2810" stroke-width="1"/><rect x="28" y="36" width="8" height="20" fill="#5a4030"/><path d="M18 30 L22 22 M46 30 L42 22" stroke="#c04040" stroke-width="2"/></svg>`,
    wall:`<svg class="interior-building-svg" viewBox="0 0 64 48" xmlns="http://www.w3.org/2000/svg"><rect x="6" y="20" width="52" height="22" fill="#6a6a70" stroke="#3a3a40" stroke-width="1.2"/><rect x="6" y="14" width="10" height="12" fill="#7a7a82"/><rect x="24" y="10" width="16" height="16" fill="#7a7a82"/><rect x="48" y="14" width="10" height="12" fill="#7a7a82"/></svg>`,
    workshop:`<svg class="interior-building-svg" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg"><rect x="14" y="30" width="36" height="26" fill="#8a7060" stroke="#3a2810" stroke-width="1.2"/><polygon points="12,30 50,30 32,16" fill="#a08870" stroke="#3a2810" stroke-width="1"/><circle cx="32" cy="42" r="8" fill="#5a4838" stroke="#2a1808" stroke-width="1"/><path d="M28 42 L36 42 M32 38 L32 46" stroke="#d4a870" stroke-width="2"/></svg>`
  };
  const art=svgs[id];
  if(!art) return buildingSpriteHtml(id, lv, (BLD[id]||{}).e);
  // Fallback SVG path is only reachable for BUILT slots now (see the
  // early empty-return above), so no ghost class is needed.
  return `<div class="interior-building-art interior-art-${id}">${art}<span class="field-lv-badge">L${lv}</span></div>`;
}

function renderLandscapeBackdrop(container){
  const bd=el("div","landscape-backdrop");
  bd.dataset.testid="landscape-backdrop";
  bd.innerHTML=`<div class="landscape-sky"></div><div class="landscape-hills"></div><div class="landscape-grass"></div><div class="landscape-vignette"></div><div class="ambient-motes" aria-hidden="true"></div>`;
  container.insertBefore(bd, container.firstChild);
}

function fieldTypeIcon(id){
  const meta=BLD[id];
  return meta?meta.e:"➕";
}

function questBuildTargetId(){
  const pf=(S.status&&S.status.player_flow)||{};
  const primary=(typeof flowPrimaryAction==="function")?flowPrimaryAction():null;
  if(primary&&String(primary.id||"").startsWith("build_")){
    const b=String(primary.id).slice(6);
    return b==="farm"?"crop_field":b;
  }
  const gid=String((pf.current_goal||{}).id||"");
  if(gid.startsWith("t2_build_")){
    const b=gid.slice("t2_build_".length);
    return b==="farm"?"crop_field":b;
  }
  return null;
}

/* Owner directive 2026-07-13: village inspector already leads with slot layer
   (Fields / Village center) but a Lumberyard vs. a Warehouse read as the same
   card. Show a functional-role badge (Civil / Production / Military / Crafting)
   with the same colour-typed grammar the army roster and expedition offers
   already use, so the strategic type reads at first glance. */
const BUILDING_ROLE={
  hq:"civil", warehouse:"civil", granary:"civil", market:"civil",
  barracks:"military", wall:"military", forge:"military",
  workshop:"crafting",
  lumberyard:"production", clay_pit:"production", iron_mine:"production", crop_field:"production",
};
function buildingRoleBadgeHtml(id){
  const role=BUILDING_ROLE[String(id||"")];
  if(!role) return "";
  const key="village.role"+role.charAt(0).toUpperCase()+role.slice(1);
  const label=t(key);
  if(!label||label===key) return "";
  return `<span class="village-role-badge village-role-badge-${escHtml(role)}" data-testid="village-role-badge-${escHtml(role)}">${escHtml(label)}</span>`;
}
function buildingInspectorInnerHtml(id){
  const meta=BLD[id]; if(!meta) return "";
  const v=(S.status&&S.status.village)||{};
  const blds=v.buildings||{};
  const eff=v.building_effects||{};
  // field_slots_v1: a selected ring slot inspects THAT field's level, not the type's.
  const slotIdx=(S.selectedFieldSlot!=null&&FIELD_RING_PATTERN[S.selectedFieldSlot]===id)?S.selectedFieldSlot:null;
  const lv=(slotIdx!=null)?fieldSlotLevel(slotIdx):Number(blds[id]||0);
  const nextLv=lv+1;
  const ep=((S.status&&S.status.economy_pressure)||[]).find(it=>it.recommend===id);
  const res=v.resources||{};
  const projAll=v.building_projections||{};
  const proj=projAll[id]||{};
  const hint=projectionHint(proj)||inspectorEffectHint(id, Number(blds[id]||0), eff);
  const layer=FIELD_SET.has(id)?t("village.layerFields"):t("village.layerCenter");
  const name=fieldSlotDisplayName(id, slotIdx);
  const slotArg=(slotIdx!=null)?(",'"+slotIdx+"'"):"";
  const action=flowActionForBuilding(id);
  const locked=action&&action.enabled===false;
  const lockReason=locked?(action.disabled_reason||action.reason||""):"";
  // Cost with per-resource affordability (icon, no "Need" word).
  // CONTRACT art.2 D (audit 2026-07-16: "inspector shows NO cost/time"):
  // the flow-action surface only carries cost/duration for the handful of
  // RECOMMENDED actions, so most buildings rendered a cost-less inspector.
  // building_projections (already in status, computed by the same engine
  // preview as /quick/build) carry cost + duration_ticks for EVERY
  // projectable building — fall back to them so the promise "klik na
  // prázdný slot = postavit (cena, čas)" holds for all slots.
  const actionCost=(action&&action.cost&&typeof action.cost==="object"
    &&Object.keys(action.cost).length)?action.cost:null;
  const projCost=(proj&&proj.cost&&typeof proj.cost==="object"
    &&Object.keys(proj.cost).length)?proj.cost:null;
  const cost=actionCost||projCost;
  let costHtml="";
  if(cost){
    const parts=Object.keys(cost).filter(k=>Number(cost[k])>0).map(k=>{
      const need=Number(cost[k]);
      const have=Math.floor(Number(res[k]||0));
      return `<span class="insp-cost${have>=need?" ok":" short"}">${escHtml(resName(k)||k)} ${need}${have>=need?" ✓":" ✗"}</span>`;
    });
    if(parts.length) costHtml=`<div class="inspector-row inspector-cost"><span>${t("village.costLabel")}</span><span class="insp-cost-row">${parts.join("")}</span></div>`;
  }
  let durText=buildTimeText(action);
  if(durText==null&&proj&&proj.duration_ticks!=null){
    durText=buildTimeText({duration_ticks:proj.duration_ticks});
  }
  const durHtml=durText!=null?`<div class="inspector-row"><span>${t("taskmaster.timeLabel")}</span><b>${escHtml(durText)}</b></div>`:"";
  const ctaLabel=lv>0?t("village.upgrade",{n:nextLv}):t("village.build",{name:name});
  const ctaHtml=locked
    ? `<button class="btn sm btn-locked" disabled data-testid="inspector-build-cta">${escHtml(lockReason||t("taskmaster.wait"))}</button>`
    : `<button class="btn gold sm" style="width:100%" data-testid="inspector-build-cta" onclick="wrapPendingAck(this,()=>doBuild('${id}'${slotArg}))">${escHtml(ctaLabel)}</button>`;
  // R15 BLOK A slot contract: built specialist buildings get a SECONDARY
  // "Open <section>" CTA below the primary Upgrade CTA. Order preserved
  // so upgrade is always the eye-first target — the "Open" is the
  // one-click shortcut, not a click-steal.
  const armCta=(id==="workshop"&&lv>0)
    ? `<button class="btn sm" style="width:100%;margin-top:6px" data-testid="workshop-arm-cta" onclick="closeBuildingInspector();openArmyGearDrawer()">⚒️ ${escHtml(t("village.armVillagers"))}</button>`
    : "";
  const barracksOpenCta=(id==="barracks"&&lv>0)
    ? `<button class="btn sm" style="width:100%;margin-top:6px" data-testid="barracks-open-cta" onclick="closeBuildingInspector();switchTab('army')">🎖️ ${escHtml(t("village.openArmy")||"Open Army")}</button>`
    : "";
  const marketOpenCta=(id==="market"&&lv>0&&typeof openMarketModal==="function")
    ? `<button class="btn sm" style="width:100%;margin-top:6px" data-testid="market-open-cta" onclick="closeBuildingInspector();openMarketModal()">💱 ${escHtml(t("village.openMarket")||"Open Market")}</button>`
    : "";
  return `
    <div class="inspector-head"><span class="inspector-layer">${layer}</span>${buildingRoleBadgeHtml(id)}<button type="button" class="inspector-close" data-testid="inspector-close" onclick="closeBuildingInspector()">×</button></div>
    <div class="inspector-title">${buildingSpriteHtml(id, lv, meta.e)} <div><b data-testid="inspector-slot-name">${escHtml(name)}</b><div class="hint">Lv ${lv} → Lv ${nextLv}</div></div></div>
    <div class="inspector-desc">${escHtml(bldDesc(id))}</div>
    ${hint?`<div class="inspector-row"><span>${t("village.impact")}</span><b>${escHtml(hint)}</b></div>`:""}
    ${costHtml}
    ${durHtml}
    ${lockReason?`<div class="inspector-row inspector-lock"><span>${t("village.requires")}</span><b>${escHtml(lockReason)}</b></div>`:""}
    <div class="inspector-cta-row">${ctaHtml}${armCta}${barracksOpenCta}${marketOpenCta}</div>
    ${(ep&&ep.summary)?`<details class="inspector-details" data-testid="inspector-details"><summary>${escHtml(t("village.whyNow"))}</summary><div>${escHtml(feedSummaryText(ep))}</div></details>`:""}`;
}
window.buildingInspectorInnerHtml=buildingInspectorInnerHtml;

// Role-based visual tiers (v713 slice 2): a village must read as a hierarchy,
// not a grid of equal tokens. A = dominant anchors (HQ center, warehouse,
// barracks), B = support interior (workshop, wall), C = resource fields in
// the ring. Sizes/weights live in CSS (.vslot-tier-*) — feel values are the
// owner's to tune.
const VSLOT_TIER={hq:"a",warehouse:"a",barracks:"a",workshop:"b",wall:"b",granary:"b",market:"b"};
function villageSlotTier(id){
  return VSLOT_TIER[id]||(FIELD_SET.has(id)?"c":"b");
}
function buildVillageSlot(id,lv,opts){
  const o=opts||{};
  const meta=BLD[id]||{e:"➕",key:id};
  const built=lv>0;
  const buildQ=((S.status&&S.status.queues)||{}).build||[];
  const underConstruction=buildQ.some(it=>(it.building_id||it.building)===id);
  const isHq=id==="hq";
  const isField=FIELD_SET.has(id);
  const name=bldName(id);
  const tok=el("div","village-slot isoBld"+(built?"":" ghost")+(isField?" isoField field-ring-slot":" isoCenter")+(isHq?" isoHq":"")+(S.selectedBuilding===id?" sel":"")+(underConstruction?" under-construction":"")+(" bld-sil-"+id)+(" vslot-tier-"+villageSlotTier(id))+(o.extraClass?" "+o.extraClass:""));
  tok.dataset.bid=id;
  // Level band drives visual GROWTH (size) by level, not just a border colour.
  tok.dataset.lvlBand = (lv<=0?"0":(lv===1?"1":(lv===2?"2":"3")));
  if(isField) tok.dataset.fieldType=id;
  if(o.slotIndex!=null) tok.dataset.slotIndex=String(o.slotIndex);
  tok.dataset.testid=o.testid||("village-slot-"+id);
  tok.title=name;
  let sprite;
  if(isField){
    sprite=fieldIllustrationSvg(id, lv);
  } else if(o.useInteriorArt){
    // v720: built = full-colour stylized sprite; empty slot = the SAME
    // sprite as a pale ghost ("you can build here"), not an emoji token.
    sprite=interiorBuildingArt(id, lv);
  } else {
    sprite=buildingSpriteHtml(id, built?lv:0, meta.e);
  }
  const share=(isField&&typeof fieldWorkerShareLabel==="function")?fieldWorkerShareLabel(id):"";
  const slotName=(isField&&o.slotIndex!=null)?fieldSlotDisplayName(id,o.slotIndex):name;
  // Presentation state (Commit B): one attribute drives the whole visual grammar.
  // locked only when a build action exists AND is explicitly disabled; otherwise
  // an unbuilt slot is buildable (fields always are).
  const state=underConstruction?"building":(built?"built":
    ((o.buildAction&&o.buildAction.enabled===false)?"locked":"buildable"));
  tok.dataset.state=state;
  tok.title=slotName;
  // The village scene no longer carries 18 permanent text labels. A parcel shows
  // a small level badge (in the art) always; its name/production/cost live in a
  // tip revealed on hover / focus / selection only (CSS-gated).
  const tipRows=[];
  if(isField&&o.prodRate>0) tipRows.push(`<span>${escHtml(t("village.fieldProdTooltip",{rate:o.prodRate,res:resName(fieldResourceKey(id))}))}</span>`);
  if(share) tipRows.push(`<span class="parcel-tip-share">${escHtml(share)}</span>`);
  if(state==="buildable"&&o.buildAction&&o.buildAction.cost){
    const costParts=Object.keys(o.buildAction.cost).filter(k=>Number(o.buildAction.cost[k])>0)
      .map(k=>`${Number(o.buildAction.cost[k])} ${escHtml(resName(k)||k)}`);
    if(costParts.length) tipRows.push(`<span class="parcel-tip-cost">${escHtml(t("village.costLabel"))}: ${costParts.join(", ")}</span>`);
  }
  const tipHtml=`<div class="parcel-tip" data-testid="parcel-tip"><b>${escHtml(slotName)}${lv>0?(" · Lv"+lv):""}</b>${tipRows.join("")}</div>`;
  // R15 BLOK D (2026-07-16, owner playtest 16.7.) — visual contract:
  // "postavené = plné/syté/label+level; prázdný slot = malý decentní
  // marker, ŽÁDNÝ ghost sprite; ŽÁDNÉ plovoucí labely bez objektu".
  // Diagnosis: 18 permanent name plates on empty slots drowned the 3
  // real buildings ("Barracks" in the grass). Fix: name plates only
  // render on BUILT interior slots; empty interior slots get a small
  // "+ Build" marker plate (visible affordance without pretending
  // there's a building). Fields keep their name tag because the field
  // ring is a static crop-strip pattern, not an empty-slot invitation.
  const nameHtml=isField
    ?`<div class="slot-name-tag">${escHtml(slotName)}</div>`
    :(built
      ?`<div class="nm building-name-plate">${escHtml(slotName)}</div>`
      :`<div class="nm building-empty-marker" data-testid="empty-slot-marker-${escHtml(id)}">+</div>`);
  // R16 BLOK B rule 2: only ONE recommended next-slot may highlight.
  // Previously `slot-build-hint` was added to EVERY buildable field slot,
  // painting the whole ring gold — owner's "18 highlights drown 1
  // recommendation". The recommended-slot uses `.slot-quest-target`
  // (added by renderVillage below at recIdx), which is the ONE visual
  // signal. Removed the broadcast `slot-build-hint` class-add.
  tok.innerHTML=`${built&&!isField?`<div class="lvtag">L${lv}</div>`:""}
    <div class="slot-ring"></div>
    <div class="parcel-ground" aria-hidden="true"></div>
    <div class="em">${sprite}</div>
    ${o.showPlinth!==false&&!isField?`<div class="plinth"></div>`:""}
    ${underConstruction?`<div class="scaffold-overlay" data-testid="building-scaffold" aria-hidden="true">${slotConstructionEtaHtml(id)}</div>`:""}
    ${nameHtml}${tipHtml}`;
  tok.onclick=()=>selectBuildingPlot(id, o.slotIndex);
  return tok;
}

function renderLabSlotPreview(container,blds,x,y){
  const slot=el("div","village-slot lab-slot-preview ghost bld-sil-workshop isoBld vslot-tier-"+villageSlotTier("workshop"));
  slot.dataset.bid="workshop";
  slot.dataset.testid="village-lab-cta-slot";
  // x,y are ring offsets from the scene centre (interior is centred like Fields).
  slot.style.left="calc(50% + "+Math.round(x)+"px)"; slot.style.top="calc(50% + "+Math.round(y)+"px)";
  slot.style.position="absolute"; slot.style.transform="translate(-50%,-62%)";
  // R16 OPENER launcher walk caught this — R15-D retired the empty-slot
  // ghost silhouettes for all interior slots; this lab-preview was the
  // last holdout. Owner rule (R15-D): empty slot = decent marker, no
  // ghost. Empty container + "+" marker per that contract.
  slot.innerHTML=`<div class="slot-ring"></div>
    <div class="em"><div class="interior-building-art interior-art-empty"></div></div>
    <div class="plinth"></div>
    <div class="nm building-empty-marker" data-testid="lab-empty-marker">+</div>
    <div class="lab-cta-badge">${t("village.buildLabCta")}</div>`;
  slot.title=t("village.buildLabHint");
  slot.onclick=()=>selectBuildingPlot("workshop");
  container.appendChild(slot);
}

function renderInteriorPathsSvg(cx,cy,points){
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("class","interior-paths");
  svg.dataset.testid="village-interior-paths";
  svg.setAttribute("viewBox","0 0 400 400");
  svg.setAttribute("preserveAspectRatio","xMidYMid meet");
  const defs=document.createElementNS("http://www.w3.org/2000/svg","defs");
  const pattern=document.createElementNS("http://www.w3.org/2000/svg","pattern");
  pattern.setAttribute("id","cobble-pattern");
  pattern.setAttribute("patternUnits","userSpaceOnUse");
  pattern.setAttribute("width","8");
  pattern.setAttribute("height","8");
  const cobble=document.createElementNS("http://www.w3.org/2000/svg","rect");
  cobble.setAttribute("width","8");
  cobble.setAttribute("height","8");
  cobble.setAttribute("fill","#5a5040");
  const stone1=document.createElementNS("http://www.w3.org/2000/svg","circle");
  stone1.setAttribute("cx","2"); stone1.setAttribute("cy","2"); stone1.setAttribute("r","1.8");
  stone1.setAttribute("fill","#7a7060");
  const stone2=document.createElementNS("http://www.w3.org/2000/svg","circle");
  stone2.setAttribute("cx","6"); stone2.setAttribute("cy","6"); stone2.setAttribute("r","1.6");
  stone2.setAttribute("fill","#6a6050");
  pattern.appendChild(cobble); pattern.appendChild(stone1); pattern.appendChild(stone2);
  defs.appendChild(pattern);
  svg.appendChild(defs);
  points.forEach(pt=>{
    const line=document.createElementNS("http://www.w3.org/2000/svg","line");
    line.setAttribute("x1",String(cx));
    line.setAttribute("y1",String(cy));
    line.setAttribute("x2",String(pt.x+200));
    line.setAttribute("y2",String(pt.y+200));
    line.setAttribute("class","interior-path");
    line.setAttribute("stroke","url(#cobble-pattern)");
    line.setAttribute("stroke-width","5");
    line.setAttribute("stroke-linecap","round");
    svg.appendChild(line);
  });
  return svg;
}

const PRODUCTION_FIELD_ORDER=["lumberyard","clay_pit","iron_mine","farm"];

function flowActionForBuilding(buildingId){
  const pf=(S.status&&S.status.player_flow)||{};
  const actions=pf.available_actions||[];
  const bid=String(buildingId||"");
  return actions.find(a=>String(a.id||"")==="build_"+bid)||actions.find(a=>{
    const q=a.query||{};
    return String(q.building||"")===bid;
  })||null;
}

function actionEconomyMetaHtml(action){
  if(!action||typeof action!=="object") return "";
  let h="";
  if(action.cost&&typeof action.cost==="object"){
    const parts=Object.keys(action.cost).filter(k=>Number(action.cost[k])>0).map(k=>{
      const need=Number(action.cost[k]);
      const have=Math.floor(Number((((S.status&&S.status.village)||{}).resources||{})[k]||0));
      return `<span class="action-cost-chip${have>=need?" ok":""}">${escHtml(resName(k)||k)} ${need}</span>`;
    });
    if(parts.length) h+=`<div class="action-meta-row action-cost-row">${parts.join("")}</div>`;
  }
  if(action.duration_ticks!=null) h+=`<div class="action-meta-row">${escHtml(t("taskmaster.duration",{n:action.duration_ticks}))}</div>`;
  const eff=action.effect;
  if(eff&&eff.production_delta){
    const k=Object.keys(eff.production_delta)[0];
    const v=eff.production_delta[k];
    if(k) h+=`<div class="action-meta-row action-effect-row">${escHtml(t("village.effectProd",{res:resName(k)||k,n:v}))}</div>`;
  } else if(eff&&eff.capacity_delta){
    h+=`<div class="action-meta-row action-effect-row">${escHtml(t("village.effectCapacity",{n:eff.capacity_delta.storage||0}))}</div>`;
  } else if(eff&&eff.unlock){
    h+=`<div class="action-meta-row action-effect-row">${escHtml(t("village.effectUnlock"))}</div>`;
  }
  if(action.disabled_reason) h+=`<div class="action-meta-row action-disabled-reason">${escHtml(action.disabled_reason)}</div>`;
  return h;
}

function actionUsesQuickBuild(action){
  if(!action||!action.api) return false;
  return String(action.api).indexOf("quick/build")>=0;
}

function hasActiveBuildQueue(){
  const buildQ=(((S.status&&S.status.queues)||{}).build)||[];
  return buildQ.length>0;
}

// The time label is driven by the backend's real duration_ticks. "Instant" is
// shown ONLY when the backend says the build genuinely costs <=0 ticks — never
// inferred from the route/queue. Returns null when there is no duration to show.
function buildTimeText(action){
  if(!action) return null;
  const raw=action.duration_ticks;
  if(raw==null) return null;
  const n=Number(raw);
  if(!Number.isFinite(n)) return null;
  return n<=0?t("taskmaster.instantBuild"):t("taskmaster.duration",{n:n});
}

function playerActionStackHtml(action){
  if(!action||typeof action!=="object") return "";
  let h="";
  if(action.cost&&typeof action.cost==="object"){
    const parts=Object.keys(action.cost).filter(k=>Number(action.cost[k])>0).map(k=>{
      const need=Number(action.cost[k]);
      const have=Math.floor(Number((((S.status&&S.status.village)||{}).resources||{})[k]||0));
      return `<span class="task-cost-chip${have>=need?" ok":""}">${escHtml(resName(k)||k)} ${need}${have>=need?" ✓":" ✗"}</span>`;
    });
    if(parts.length) h+=`<div class="task-line task-line-cost"><span class="task-line-k">${escHtml(t("taskmaster.costLabel"))}</span><span class="task-line-v">${parts.join("")}</span></div>`;
  }
  const timeVal=buildTimeText(action);
  if(timeVal!=null){
    const timeKey=actionUsesQuickBuild(action)?"taskmaster.buildTimeEstimate":"taskmaster.timeLabel";
    h+=`<div class="task-line task-line-time"><span class="task-line-k">${escHtml(t(timeKey))}</span><span class="task-line-v">${escHtml(timeVal)}</span></div>`;
  }
  const eff=action.effect;
  if(eff&&eff.production_delta){
    const k=Object.keys(eff.production_delta)[0];
    const v=eff.production_delta[k];
    if(k) h+=`<div class="task-line task-line-result"><span class="task-line-k">${escHtml(t("taskmaster.resultLabel"))}</span><span class="task-line-v task-line-ok">${escHtml(t("village.effectProd",{res:resName(k)||k,n:v}))}</span></div>`;
  } else if(eff&&eff.capacity_delta){
    h+=`<div class="task-line task-line-result"><span class="task-line-k">${escHtml(t("taskmaster.resultLabel"))}</span><span class="task-line-v task-line-ok">${escHtml(t("village.effectCapacity",{n:eff.capacity_delta.storage||0}))}</span></div>`;
  } else if(eff&&eff.unlock){
    h+=`<div class="task-line task-line-result"><span class="task-line-k">${escHtml(t("taskmaster.resultLabel"))}</span><span class="task-line-v task-line-ok">${escHtml(t("village.effectUnlock"))}</span></div>`;
  } else if(action.next_hint_key){
    h+=`<div class="task-line task-line-result"><span class="task-line-k">${escHtml(t("taskmaster.resultLabel"))}</span><span class="task-line-v">${escHtml(t(action.next_hint_key, action.next_hint_params||{}))}</span></div>`;
  } else if(action.result_hint){
    h+=`<div class="task-line task-line-result"><span class="task-line-k">${escHtml(t("taskmaster.resultLabel"))}</span><span class="task-line-v">${escHtml(action.result_hint)}</span></div>`;
  }
  if(action.enabled===false&&(action.disabled_reason||action.reason)){
    h+=`<div class="task-line task-line-warn"><span class="task-line-v task-line-danger">${escHtml(action.disabled_reason||action.reason||"")}</span></div>`;
  }
  return h?`<div class="task-stack player-action-stack">${h}</div>`:"";
}

window.actionUsesQuickBuild=actionUsesQuickBuild;
window.hasActiveBuildQueue=hasActiveBuildQueue;
window.buildTimeText=buildTimeText;
window.playerActionStackHtml=playerActionStackHtml;

function slotConstructionEtaHtml(id){
  // Compact ETA on the parcel itself so the build queue is felt in place,
  // not only in a side dock. ticks -> seconds via the measured tick pulse.
  const buildQ=((((S.status&&S.status.queues)||{}).build)||[]);
  const it=buildQ.find(j=>(j.building_id||j.building)===id);
  if(!it) return "";
  const tick=Math.floor(Number((S.status&&S.status.tick)||0));
  const eta=Math.floor(Number(it.eta_tick||it.finish_tick||it.done_tick||it.ready_tick||0));
  let remain=eta>tick?eta-tick:Math.floor(Number(it.ticks_left||it.remaining||0));
  if(!(remain>0)) return "";
  // P1-1a: prefer the live seconds countdown (ticks visibly every second via
  // eta_live_v1); fall back to the static tick count when the module or the
  // absolute eta tick is unavailable.
  const live=(eta>tick&&typeof etaLiveSpanHtml==="function")?etaLiveSpanHtml(eta):"";
  if(live) return `<span class="parcel-eta" data-testid="parcel-eta">${live}</span>`;
  return `<span class="parcel-eta" data-testid="parcel-eta">${escHtml(t("common.ticks",{n:remain}))}</span>`;
}

function renderConstructionOverlay(stage){
  const buildQ=((((S.status&&S.status.queues)||{}).build)||[]);
  if(!buildQ.length) return;
  const it=buildQ[0];
  const bid=it.building_id||it.building||"?";
  const overlay=el("div","village-construction-site");
  overlay.dataset.testid="village-construction-site";
  overlay.innerHTML=`<div class="construction-workers" aria-hidden="true">👷👷</div>
    <div class="construction-label">${escHtml(t("buildQueue.building"))}: ${escHtml(bldName(bid)||bid)}</div>`;
  stage.appendChild(overlay);
}

function centerBuildingEffectHint(id, lv){
  if(id==="warehouse") return t("village.effectCapacity",{n:50*Math.max(1,lv+1)});
  if(id==="barracks") return t("village.effectUnlock");
  if(id==="wall") return t("village.wallHint");
  if(id==="workshop") return t("village.workshopHint");
  if(id==="hq") return t("village.hqHint");
  return "";
}

function renderCenterBuildingCards(stage,blds){
  const wrap=el("div","center-cards-grid");
  wrap.dataset.testid="village-center-cards";
  CENTER_ORDER.filter(id=>id!=="hq").forEach((id,idx)=>{
    const meta=BLD[id]||{e:"➕",key:id};
    const lv=Number(blds[id]||0);
    const action=flowActionForBuilding(id);
    const col=idx%3, row=Math.floor(idx/3);
    const card=el("button","center-node field-node");
    card.type="button";
    card.dataset.testid="center-node-"+id;
    card.style.left=(8+col*30)+"%";
    card.style.top=(12+row*38)+"%";
    if(lv>0) card.classList.add("center-node-built","field-node-lv-"+Math.min(lv,5));
    const cta=action&&(action.enabled!==false)?(resolveLabel(action)||action.label||t("village.upgrade",{n:lv+1})):(
      action&&action.disabled_reason?action.disabled_reason:(lv>0?t("village.upgrade",{n:lv+1}):t("village.build",{name:bldName(id)}))
    );
    card.innerHTML=`<span class="ico">${meta.e||"🏗"}</span>
      <div class="name">${escHtml(bldName(id))}</div>
      <div class="meta">Lv ${lv}</div>
      <div class="prod">${escHtml(centerBuildingEffectHint(id,lv))}</div>
      ${actionEconomyMetaHtml(action)}
      <span class="field-node-cta">${escHtml(String(cta))}</span>`;
    card.onclick=()=>{ selectBuildingPlot(id); };
    if(action&&action.enabled===false) card.classList.add("field-node-disabled");
    wrap.appendChild(card);
  });
  stage.appendChild(wrap);
}

function renderProductionFieldCards(stage,blds,eff){
  const wrap=el("div","field-cards-grid");
  wrap.dataset.testid="village-field-cards";
  const positions=[
    {left:"8%",top:"18%"},{left:"68%",top:"12%"},{left:"6%",top:"58%"},{left:"70%",top:"62%"}
  ];
  PRODUCTION_FIELD_ORDER.forEach((id,idx)=>{
    const meta=BLD[id]||{e:"➕",key:id};
    const lv=Number(blds[id]||0);
    const prod=fieldProdRate(id, eff);
    const action=flowActionForBuilding(id);
    const questTarget=questBuildTargetId();
    const card=el("button","field-node"+(lv>0?" field-node-lv-"+Math.min(lv,5):"")+(questTarget===id?" field-node-quest-target":""));
    card.type="button";
    card.dataset.testid="field-node-"+id;
    card.style.left=positions[idx].left;
    card.style.top=positions[idx].top;
    card.innerHTML=`<span class="ico">${fieldTypeIcon(id)}</span>
      <div class="name">${escHtml(bldName(id))}</div>
      <div class="meta">Lv ${lv}</div>
      <div class="prod">${prod>0?("+"+prod+"/tick"):t("village.notBuilt")}</div>
      ${actionEconomyMetaHtml(action)}
      <span class="field-node-cta">${lv>0?t("village.upgrade",{n:lv+1}):t("village.build",{name:bldName(id)})}</span>`;
    if(action&&action.enabled===false) card.classList.add("field-node-disabled");
    card.onclick=()=>{ selectBuildingPlot(id); };
    wrap.appendChild(card);
  });
  stage.appendChild(wrap);
}

// v718: ONE merged village screen — HQ dominant in the middle, the interior
// buildings on an inner radius, the 18 resource fields on the outer ring.
// Presentation only: slots, build routing and the inspector are the same
// buildVillageSlot/selectBuildingPlot wiring both old scenes used.
function renderMergedVillageView(stage,blds,eff){
  const scene=el("div","travian-fields-scene village-scene-full village-merged-scene");
  scene.dataset.testid="village-merged-scene";
  renderLandscapeBackdrop(scene);
  const m=villageSceneMetrics();
  const innerR=Math.round(m.radius*0.45);
  // outer decorative ring around the fields
  const ring=el("div","isoRing isoRing-fields travian-fields-ring");
  ring.style.width=m.ringPx+"px";
  ring.style.height=m.ringPx+"px";
  ring.style.position="absolute";
  ring.style.left="50%";
  ring.style.top="50%";
  ring.style.transform="translate(-50%,-50%)";
  scene.appendChild(ring);
  // ambient nature so the fresh village reads as inhabited, not an empty grid
  renderVillageAmbient(scene,m);
  // village identity in the centre: platform + walls + corner towers sized
  // to the inner cluster (CSS: .village-merged-scene overrides)
  const platform=el("div","interior-platform");
  platform.dataset.testid="village-interior-platform";
  const pw=Math.round(2*innerR+96);
  platform.style.width=pw+"px"; platform.style.height=Math.round(pw*0.62)+"px";
  scene.appendChild(platform);
  ["nw","ne","sw","se"].forEach(corner=>{
    const tower=el("div","interior-tower interior-tower-"+corner);
    tower.dataset.testid="village-interior-tower-"+corner;
    scene.appendChild(tower);
  });
  const walls=el("div","interior-walls");
  walls.dataset.testid="village-interior-walls";
  scene.appendChild(walls);
  renderConstructionOverlay(scene);
  // Exactly ONE recommended slot across the WHOLE village: a center target
  // highlights the center building, otherwise the first matching field slot
  // (prefer unbuilt) — same sources both old scenes used.
  const questTarget=questBuildTargetId();
  const isCenterTarget=!!questTarget&&(questTarget==="hq"||INTERIOR_RING.includes(questTarget));
  // center cluster: HQ + interior ring
  const hqLv=Number(blds.hq||0);
  const hq=buildVillageSlot("hq",hqLv,{testid:"interior-slot-hq",useInteriorArt:true,buildAction:flowActionForBuilding("hq")});
  hq.style.left="50%"; hq.style.top="50%";
  hq.style.position="absolute"; hq.style.transform="translate(-50%,-62%)";
  if(questTarget==="hq") hq.classList.add("slot-quest-target");
  scene.appendChild(hq);
  const pathPts=[];
  INTERIOR_RING.forEach((id,idx)=>{
    // half-step rotation (45°): the four center buildings sit diagonally,
    // BETWEEN the outer field slots instead of colliding with the top one
    const pos=polarPos(idx+0.5,INTERIOR_RING.length,innerR);
    pathPts.push(pos);
    if(id==="workshop"&&!hasResearchLab()){
      renderLabSlotPreview(scene,blds,pos.x,pos.y);
      return;
    }
    const lv=Number(blds[id]||0);
    const slot=buildVillageSlot(id,lv,{testid:"interior-slot-"+id,useInteriorArt:true,buildAction:flowActionForBuilding(id)});
    slot.style.left="calc(50% + "+Math.round(pos.x)+"px)";
    slot.style.top="calc(50% + "+Math.round(pos.y)+"px)";
    slot.style.position="absolute"; slot.style.transform="translate(-50%,-62%)";
    if(isCenterTarget&&id===questTarget) slot.classList.add("slot-quest-target");
    scene.appendChild(slot);
  });
  // HQ->building connector paths; a fixed 400px box keeps the SVG's 400-unit
  // viewBox 1:1 so the lines land exactly on the inner-ring buildings.
  const paths=renderInteriorPathsSvg(200,200,pathPts);
  paths.style.position="absolute"; paths.style.left="50%"; paths.style.top="50%";
  paths.style.width="400px"; paths.style.height="400px";
  paths.style.transform="translate(-50%,-50%)";
  scene.insertBefore(paths, platform.nextSibling);
  // field ring: 18 slots on the outer radius
  let recIdx=-1;
  if(questTarget&&!isCenterTarget){
    for(let j=0;j<FIELD_RING_SLOTS;j++){
      if(FIELD_RING_PATTERN[j]!==questTarget) continue;
      if(fieldSlotLevel(j)===0){ recIdx=j; break; }
      if(recIdx===-1) recIdx=j;
    }
  }
  for(let i=0;i<FIELD_RING_SLOTS;i++){
    const fieldId=FIELD_RING_PATTERN[i];
    const lv=fieldSlotLevel(i);
    const pos=polarPos(i,FIELD_RING_SLOTS,m.radius);
    const prodRate=fieldProdRate(fieldId, eff);
    const buildAction=flowActionForBuilding(fieldId);
    const slot=buildVillageSlot(fieldId,lv,{slotIndex:i,testid:"field-slot-"+i,showPlinth:false,prodRate:prodRate,buildAction:buildAction});
    if(i===recIdx) slot.classList.add("slot-quest-target");
    if(prodRate>0) slot.dataset.prodRate=String(prodRate);
    slot.style.left="calc(50% + "+Math.round(pos.x)+"px)";
    slot.style.top="calc(50% + "+Math.round(pos.y)+"px)";
    slot.style.transform="translate(-50%,-50%)";
    slot.style.position="absolute";
    scene.appendChild(slot);
  }
  attachTravianSceneScale(scene);
  stage.appendChild(scene);
}

function renderVillageLayers(stage, blds){
  const eff=((S.status&&S.status.village)||{}).building_effects||{};
  renderMergedVillageView(stage,blds,eff);
}



function renderVillage(){

  if(!statusHasVillage()){

    closeBuildingInspector();

    const root=el("div");

    const p=el("div","panel");

    p.appendChild(el("div","panelhead",`<h2>${t("village.startTitle")}</h2><span class="hint">${t("village.startHint")}</span>`));

    p.appendChild(el("div","lead",t("village.startLead")));

    const b=el("button","btn gold",t("common.startVillage"));

    b.onclick=()=>restartSessionFromUi();

    p.appendChild(b);

    root.appendChild(p);

    $("#view").innerHTML="";

    $("#view").appendChild(root);

    return;

  }

  const v=(S.status&&S.status.village)||{};

  const blds=v.buildings||{};

  // v718: one merged screen — no view mode, no toggle.
  const fullscreen=isTravianShell();

  const root=el("div",fullscreen?"village-scene-full":"village-scene");

  if(fullscreen){
    const switcher=renderVillageSwitcher();
    if(switcher) root.appendChild(switcher);
    const idStrip=renderVillageIdentityStrip();
    if(idStrip) root.appendChild(idStrip);
    const alerts=renderVillagePriorityAlerts();
    if(alerts) root.appendChild(alerts);
    const sinceLast=villageSinceLastTimeHtml();
    if(sinceLast) root.appendChild(sinceLast);
    const cmdBar=renderVillageCommandBar();
    if(cmdBar) root.appendChild(cmdBar);
    const buildFocus=renderVillageBuildFocus();
    if(buildFocus) root.appendChild(buildFocus);
    const stage=el("div","isoStage travian-stage view-merged");
    stage.dataset.testid="village-stage";
    renderLandscapeBackdrop(stage);
    renderVillageLayers(stage, blds);
    root.appendChild(stage);
    if(typeof mountVillageJuice==="function") mountVillageJuice(root);
    applyStageViewportScale(stage);
    if(typeof mountTrainingQueueOverlay==="function") mountTrainingQueueOverlay(root);
    $("#view").innerHTML="";
    $("#view").appendChild(root);
    if(S.selectedBuilding) renderBuildingInspector(S.selectedBuilding);
    if(!S._villageResizeWired){
      S._villageResizeWired=true;
      window.addEventListener("resize",()=>{ if(S.tab==="village"&&isTravianShell()) renderVillage(); });
    }
    return;
  }

  const p=el("div","village-panel game-canvas-panel typo-premium");
  const fid=(S.status&&S.status.faction_id)||"";
  const factionHint=fid&&typeof factionEconomyHint==="function"?factionEconomyHint(fid):"";
  const factionChip=fid?`<span class="chip" data-testid="faction-badge-inline" title="${escHtml(factionHint)}">${escHtml(factionLabel(fid))}</span>`:"";
  const poolChip=renderVillagerPoolChip();
  const researchChip=villageResearchChipHtml();
  p.appendChild(el("div","panelhead village-panelhead",`<h2>${t("village.title")}</h2><span class="hint">${t("village.fieldsHint")}${factionChip?(" · "+factionChip):""}${poolChip?(" · "+poolChip):""}${researchChip?(" · "+researchChip):""}</span>`));

  const econBanner=renderEconomyPressureBanner();
  if(econBanner) p.appendChild(el("div","economy-pressure-wrap",econBanner));

  if(typeof renderRallyPointStrip==="function"){
    const rally=renderRallyPointStrip();
    if(rally) p.appendChild(rally);
  }
  if(typeof renderWorkerAllocPanel==="function"){
    const wa=el("div","worker-alloc-host");
    wa.innerHTML=renderWorkerAllocPanel();
    p.appendChild(wa);
    setTimeout(()=>wireWorkerAllocPanel(p),0);
  }

  if(typeof defenseTacticPanelHtml==="function"){
    const defHost=el("div","defense-tactic-strip");
    defHost.dataset.testid="defense-tactic-panel-host";
    defHost.innerHTML=defenseTacticPanelHtml();
    p.appendChild(defHost);
  }

  const stage=el("div","isoStage travian-stage view-merged");
  stage.dataset.testid="village-stage";
  renderLandscapeBackdrop(stage);
  renderVillageLayers(stage, blds);

  p.appendChild(stage);

  root.appendChild(p);

  $("#view").innerHTML="";

  $("#view").appendChild(root);

  if(S.selectedBuilding) renderBuildingInspector(S.selectedBuilding);
  else if(typeof renderInspectorPanel==="function") renderInspectorPanel();
}



async function doBuild(id, slotIndex){

  // field_slots_v1: an explicit ring slot upgrades THAT field only.
  const slot=(slotIndex!=null&&slotIndex!=="")?Number(slotIndex):
    ((S.selectedFieldSlot!=null&&FIELD_RING_PATTERN[S.selectedFieldSlot]===id)?S.selectedFieldSlot:null);
  const name=(slot!=null)?fieldSlotDisplayName(id, slot):bldName(id);

  if(!statusHasVillage()){

    toast(t("common.needVillageFirst"), true);

    await repairMissingVillage();

    return;

  }

  if(busyGate()) return; S.busy=true;

  try{

    const url="/api/game/quick/build?building="+encodeURIComponent(id)+(slot!=null?("&slot="+encodeURIComponent(slot)):"");
    const r=await apiPostConfirm(url, {});

    if(r.ok){
      toast(t("village.buildQueued", {name}));
      // Acknowledge immediately: the command lands in status.queues.build
      // only on the NEXT tick, so panels would deny the click until then.
      if(typeof registerPendingOrder==="function") registerPendingOrder("build", id, name);
      // R13-B-FIX: eager poll so build queue dock + HUD wood drop reflect
      // within ~1 tick instead of the 900ms setTimeout fallback.
      if(typeof pollSchedulerNow==="function") pollSchedulerNow();
      setTimeout(()=>refresh(true),900);
    }
    if(typeof playSfx==="function") playSfx("build");

  }catch(e){ toast(name+": "+e.message, true); }

  finally{ S.busy=false; }

}

