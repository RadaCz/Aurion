"use strict";
/* Active Orders — one persistent panel (not a modal) that surfaces everything
   in flight from the EXISTING status: build + train queues (status.queues),
   research (status.research_surface) and marches (status.travels). Read-only. */

function _aoTick(){ return Math.floor(Number((S.status&&S.status.tick)||0)); }

// Round 12 R12-C4 (owner: "Každé „→ tick N" v UI doplň ~reálným časem").
// Convert an absolute tick number to a "→ tick N · ~X min" label using
// the client's known tick interval (3s per goal). Falls back to the
// original bare "→ tick N" when eta is unknown.
const AO_TICK_SECONDS = 1.5;
function _aoTickEtaLabel(etaTick){
  const now = _aoTick();
  const delta = Math.max(0, Number(etaTick) - now);
  if (delta <= 0) return t("orders.doneAt", { n: etaTick });
  const mins = Math.round((delta * AO_TICK_SECONDS) / 60);
  if (mins < 1) return t("orders.doneAtEtaSoon", { n: etaTick });
  return t("orders.doneAtEta", { n: etaTick, mins });
}

function activeOrdersBuildRow(){
  const buildQ=(((S.status&&S.status.queues)||{}).build)||[];
  const a=buildQ[0];
  if(!a){
    // Just queued (command lands on the next tick): acknowledge instead of
    // falling through to the "Nothing running" empty state.
    const p=((typeof pendingOrders==="function")?pendingOrders("build"):[])[0];
    if(p) return {icon:"🏗️", type:t("orders.building"), text:p.label+" · "+t("orders.pending"), eta:null};
    return null;
  }
  const bid=a.building_id||a.building||"?";
  const lv=Math.floor(Number(a.level||a.target_level||0));
  const eta=Math.floor(Number(a.eta_tick||a.finish_tick||a.done_tick||a.ready_tick||0));
  const name=(typeof bldName==="function"&&bldName(bid))||bid;
  const label=name+(lv?(" Lv"+lv):"")+(buildQ.length>1?(" +"+(buildQ.length-1)):"");
  return {icon:"🏗️", type:t("orders.building"), text:label, eta:eta>_aoTick()?eta:null};
}

function activeOrdersTrainRows(){
  const trainQ=(((S.status&&S.status.queues)||{}).train)||[];
  if(!trainQ.length){
    const p=((typeof pendingOrders==="function")?pendingOrders("train"):[])[0];
    if(p) return [{icon:"⚔️", type:t("orders.training"), text:p.label+" · "+t("orders.pending"), eta:null}];
  }
  return trainQ.slice(0,3).map(it=>{
    const unit=String(it.unit||it.unit_id||"militia");
    const n=Math.floor(Number(it.count||it.n||1));
    const uname=t({militia:"army.militia",archer:"army.archer",scout:"army.scout"}[unit]||"army.militia");
    const eta=Math.floor(Number(it.eta_tick||it.finish_tick||it.ready_tick||0));
    return {icon:"⚔️", type:t("orders.training"), text:t("orders.trainLine",{n:n,unit:uname}), eta:eta>_aoTick()?eta:null};
  });
}

function activeOrdersResearchRow(){
  const rs=(typeof researchSurface==="function")?researchSurface():null;
  if(!rs||!rs.research_active||!rs.active_key){
    // P1-1b: just started (command lands on the next tick) — acknowledge now.
    const p=((typeof pendingOrders==="function")?pendingOrders("research"):[])[0];
    if(p) return {icon:"🔬", type:t("orders.research"), text:p.label+" · "+t("orders.pending"), eta:null};
    return null;
  }
  const label=(typeof researchTechLabel==="function")
    ? researchTechLabel({label_key:"research."+rs.active_key,research_key:rs.active_key,name:rs.active_key})
    : String(rs.active_key);
  const left=Math.max(0,Number(rs.ticks_left)||0);
  return {icon:"🔬", type:t("orders.research"), text:label, eta:left>0?_aoTick()+left:null};
}

function activeOrdersMarchRows(){
  const mio=(typeof marchesIncomingOutgoing==="function")?marchesIncomingOutgoing():{travels:[],exp:null};
  const rows=[];
  const v=(S.status&&S.status.village)||{};
  const vx=Number(v.x), vy=Number(v.y);
  if(mio.exp){
    const eta=Math.max(0,Number(mio.exp.arrive_tick||0)-_aoTick());
    rows.push({icon:"🧭", type:t("orders.expedition"), text:t("travel.expedition"), eta:eta>0?_aoTick()+eta:null, x:null, y:null});
  } else {
    // P1-1b: expedition just sent (lands on the next tick) — acknowledge now.
    const pe=((typeof pendingOrders==="function")?pendingOrders("expedition"):[])[0];
    if(pe) rows.push({icon:"🧭", type:t("orders.expedition"), text:pe.label+" · "+t("orders.pending"), eta:null, x:null, y:null});
  }
  // P1-1b: outbound raids just queued — the march shows in status.travels only
  // on the NEXT tick; until then (or until superseded) acknowledge it here.
  ((typeof pendingOrders==="function")?pendingOrders("march"):[]).slice(0,3).forEach(p=>{
    rows.push({icon:"⚔️", type:t("orders.march"), text:p.label+" · "+t("orders.pending"), eta:null, x:null, y:null});
  });
  (mio.travels||[]).filter(tr=>!(typeof isHostileTravel==="function"&&isHostileTravel(tr))).slice(0,5).forEach(tr=>{
    const inbound=Number(tr.to_x)===vx&&Number(tr.to_y)===vy;
    let eta=(typeof travelEtaTicks==="function")?travelEtaTicks(tr):null;
    if(!(eta>0)) eta=Number(tr.eta_ticks||0);
    const etaTick=Number(tr.arrive_tick)||(eta>0?_aoTick()+eta:null);
    const tx=Number(tr.to_x), ty=Number(tr.to_y);
    const target=(Number.isFinite(tx)&&Number.isFinite(ty))
      ? (inbound?t("orders.home"):`(${tx},${ty})`) : "";
    rows.push({
      icon:(typeof travelTroopIcon==="function")?travelTroopIcon(tr):"🚶",
      type:inbound?t("orders.returning"):t("orders.march"),
      text:target, eta:etaTick||null, x:tx, y:ty,
    });
  });
  return rows;
}

function activeOrdersThreatRows(){
  // Hostile incoming (NPC retaliation) surfaced as a clear warning, not a friendly march.
  // Phase 1 legibility (2026-07-30): each threat row carries a forecast
  // chip — "Strike N · Xb, Y%" — so the player sees the mounting cost curve
  // and can prep (patrol / recall / wall) BEFORE the hit lands. Reads from
  // status.retaliation_forecast, which the server builds off the same JSON
  // config as retaliation_damage — projection can never diverge from the
  // actual application.
  const travels=(typeof activeTravels==="function")?activeTravels():((S.status&&S.status.travels)||[]);
  const forecast=(S.status&&S.status.retaliation_forecast)||null;
  return (travels||[]).filter(tr=>typeof isHostileTravel==="function"&&isHostileTravel(tr)).slice(0,3).map(tr=>{
    const fx=Number(tr.from_x), fy=Number(tr.from_y);
    const at=Number(tr.execute_tick||tr.arrive_tick||0);
    const from=(Number.isFinite(fx)&&Number.isFinite(fy))?`(${fx},${fy})`:"?";
    return {
      icon:"⚠️", type:t("threat.incomingAttack"), threat:true, testid:"active-orders-threat",
      text:t("threat.arrivesFrom",{n:Math.max(0,at-_aoTick()),x:fx,y:fy}),
      eta:at>_aoTick()?at:null, x:Number(tr.to_x), y:Number(tr.to_y),
      _from:from,
      forecast:forecast,
    };
  });
}

function threatForecastChipHtml(fc){
  if(!fc||!fc.next_strike) return "";
  const ns=fc.next_strike;
  const n=Math.floor(Number(fc.next_strike_number)||1);
  const b=Math.floor(Number(ns.buildings)||0);
  const p=Math.floor(Number(ns.resource_siphon_pct)||0);
  // Compact: "Strike N · Nb · N% res" — full escalation summary in one line.
  const bandKey=String(ns.band_label_key||"threat.forecast.band.mercy");
  const bandLabel=(typeof t==="function")?t(bandKey):bandKey;
  const impactBits=[];
  if(b>0) impactBits.push(t("threat.forecast.impact.buildings",{n:b}));
  if(p>0) impactBits.push(t("threat.forecast.impact.res",{n:p}));
  const impact=impactBits.length?impactBits.join(" · "):t("threat.forecast.impact.none");
  return `<span class="ao-forecast" data-testid="ao-threat-forecast" data-strike="${n}">`
    + `<b>${escHtml(t("threat.forecast.strikeN",{n}))}</b> · `
    + `<span class="ao-forecast-band">${escHtml(bandLabel)}</span> · `
    + `<span class="ao-forecast-impact">${escHtml(impact)}</span>`
    + `</span>`;
}

function activeOrdersScoutRows(){
  // In-flight scouts tracked client-side (world.js), with a countdown to arrival.
  const list=(typeof pendingScoutsActive==="function")?pendingScoutsActive():[];
  return list.slice(0,4).map(p=>{
    const x=Number(p.x), y=Number(p.y), n=Math.floor(Number(p.count)||0);
    const at=Number(p.arrive_tick);
    return {
      icon:"🔭", type:t("orders.scouting"),
      text:`(${x},${y})`+(n?" ·"+n:""),
      eta:at>_aoTick()?at:null, x:x, y:y,
    };
  });
}

function activeOrdersDungeonRows(){
  // P1-1b: a queued DUNGEON_RAID resolves on the next tick and never appears in
  // status.travels — without this row nothing represents the in-flight run
  // between the confirm click and pollRaidResult's outcome (~4s later).
  return ((typeof pendingOrders==="function")?pendingOrders("dungeon"):[]).slice(0,2).map(p=>{
    const parts=String(p.key||"").split(",");
    const x=Number(parts[0]), y=Number(parts[1]);
    return {icon:"🗝️", type:t("orders.dungeon"), text:p.label+" · "+t("orders.pending"),
            eta:null, x:Number.isFinite(x)?x:null, y:Number.isFinite(y)?y:null};
  });
}

function activeOrdersRowHtml(r, i){
  // P1-1a: the ETA is a LIVE span — eta_live_v1's 1s loop rewrites it every
  // second so the countdown visibly ticks between polls (R12-C4 label kept as
  // the tick anchor; _aoTickEtaLabel stays the no-module fallback).
  let eta="";
  if(r.eta!=null){
    const live=(typeof etaLiveSpanHtml==="function")?etaLiveSpanHtml(r.eta):"";
    eta=live
      ? `<span class="ao-eta" data-testid="ao-eta">${escHtml(t("orders.doneAt",{n:r.eta}))} · ${live}</span>`
      : `<span class="ao-eta" data-testid="ao-eta">${escHtml(_aoTickEtaLabel(r.eta))}</span>`;
  }
  const coord=(r.x!=null&&r.y!=null)?` data-map-x="${r.x}" data-map-y="${r.y}"`:"";
  const cls="ao-row"+(r.threat?" ao-threat":"");
  const tid=r.testid||"active-orders-row";
  const forecastLine=r.forecast?threatForecastChipHtml(r.forecast):"";
  return `<div class="${cls}" data-testid="${tid}"${coord}>
    <span class="ao-ic" aria-hidden="true">${r.icon}</span>
    <span class="ao-type">${escHtml(r.type)}</span>
    <b class="ao-text">${escHtml(String(r.text).slice(0,48))}</b>
    ${eta}
    ${forecastLine}
  </div>`;
}

function renderActiveOrders(){
  const dock=$("#activeOrdersDock");
  if(!dock) return;
  if(typeof isTravianShell==="function"&&!isTravianShell()){ dock.style.display="none"; dock.innerHTML=""; return; }
  if(!statusHasVillage()){ dock.style.display="none"; dock.innerHTML=""; return; }
  dock.style.display="block";
  const rows=[];
  activeOrdersThreatRows().forEach(r=>rows.push(r)); // hostile incoming first — most urgent
  // De-dup with the village scene (v713 slice 6): the village owns its build
  // and train queues there (build-focus panel + training overlay), so this
  // panel stays the GLOBAL spine — threats, marches, scouts, expeditions —
  // and repeats build/train only on the other scenes.
  const villageOwnsQueues=(S.tab==="village");
  let suppressedRunning=false;
  if(!villageOwnsQueues){
    const b=activeOrdersBuildRow(); if(b) rows.push(b);
    activeOrdersTrainRows().forEach(r=>rows.push(r));
  } else {
    // The village scene owns build/train display there — but the dock must
    // not claim "Nothing running" while they ARE running (or just queued).
    suppressedRunning=!!(activeOrdersBuildRow()||activeOrdersTrainRows().length);
  }
  const rr=activeOrdersResearchRow(); if(rr) rows.push(rr);
  activeOrdersMarchRows().forEach(r=>rows.push(r));
  activeOrdersDungeonRows().forEach(r=>rows.push(r));
  activeOrdersScoutRows().forEach(r=>rows.push(r));
  if(!rows.length&&suppressedRunning){ dock.style.display="none"; dock.innerHTML=""; return; }
  const body=rows.length
    ? `<div class="ao-list">${rows.map(activeOrdersRowHtml).join("")}</div>`
    : `<div class="ao-empty">
        <div class="hint">${escHtml(t("orders.emptyLead"))}</div>
        <div class="ao-empty-actions">
          <button type="button" class="btn sm" data-testid="ao-start-build" data-ao-go="village">${escHtml(t("orders.startBuild"))}</button>
          <button type="button" class="btn sm" data-testid="ao-start-train" data-ao-go="army">${escHtml(t("orders.startTrain"))}</button>
          <button type="button" class="btn sm" data-testid="ao-start-scout" data-ao-go="map">${escHtml(t("orders.startScout"))}</button>
        </div>
      </div>`;
  dock.innerHTML=`<div class="active-orders-card${rows.length?"":" active-orders-idle"}" data-testid="active-orders">
    <div class="ao-head"><span class="ao-title">${escHtml(t("orders.title"))}</span>
      ${rows.length?`<span class="ao-count" data-testid="active-orders-count">${rows.length}</span>`:""}</div>
    ${body}
  </div>`;
  dock.querySelectorAll(".ao-row[data-map-x]").forEach(row=>{
    row.style.cursor="pointer";
    row.onclick=()=>{
      const x=Number(row.dataset.mapX), y=Number(row.dataset.mapY);
      if(typeof switchTab==="function") switchTab("map");
      if(Number.isFinite(x)&&Number.isFinite(y)&&typeof centerMapOnTile==="function") centerMapOnTile(x,y);
    };
  });
  dock.querySelectorAll("[data-ao-go]").forEach(btn=>{
    btn.onclick=()=>{ if(typeof switchTab==="function") switchTab(btn.dataset.aoGo); };
  });
}

window.renderActiveOrders=renderActiveOrders;
