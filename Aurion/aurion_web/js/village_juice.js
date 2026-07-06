"use strict";
/* Immersion v6 — village production floaters + build hints */

const PROD_FLOAT_EMOJI={wood:"🪵",clay:"🧱",iron:"⛏",food:"🌾",crop:"🌾"};

function prodFloaterIcon(fieldId){
  const k=typeof fieldResourceKey==="function"?fieldResourceKey(fieldId):"food";
  return PROD_FLOAT_EMOJI[k]||"+";
}

function resolveBuildHintId(){
  const pf=(S.status&&S.status.player_flow)||{};
  const primary=(pf.available_actions||[]).find(a=>a&&a.enabled!==false);
  if(primary){
    if(primary.payload&&primary.payload.building) return String(primary.payload.building);
    const id=String(primary.id||"").toLowerCase();
    const m=id.match(/build[_-]?([a-z_]+)/);
    if(m) return m[1];
    if(/farm/.test(id)) return "farm";
    if(/barracks/.test(id)) return "barracks";
    if(/warehouse/.test(id)) return "warehouse";
  }
  const blds=((S.status&&S.status.village)||{}).buildings||{};
  if(buildingLevel(blds,"farm")<1) return "farm";
  return null;
}

function highlightBuildTargets(container){
  if(!container) return;
  container.querySelectorAll(".slot-build-hint").forEach(e=>e.classList.remove("slot-build-hint"));
  const bid=resolveBuildHintId();
  if(!bid) return;
  container.querySelectorAll('.village-slot[data-bid="'+bid+'"].ghost').forEach(s=>s.classList.add("slot-build-hint"));
}

function spawnProductionFloater(layer, container, slot){
  const rate=Number(slot.dataset.prodRate||0);
  if(rate<=0||!layer) return;
  const bid=slot.dataset.bid||"";
  const floater=el("span","prod-floater");
  floater.dataset.testid="prod-floater";
  floater.textContent="+"+rate+" "+prodFloaterIcon(bid);
  const sRect=slot.getBoundingClientRect();
  const cRect=container.getBoundingClientRect();
  floater.style.left=(sRect.left-cRect.left+sRect.width/2)+"px";
  floater.style.top=(sRect.top-cRect.top+8)+"px";
  layer.appendChild(floater);
  setTimeout(()=>{ if(floater.parentNode) floater.remove(); },2400);
}

function spawnProductionFloaters(layer, container){
  if(!layer||!container) return;
  const slots=[].slice.call(container.querySelectorAll(".field-ring-slot[data-prod-rate]"));
  if(!slots.length) return;
  const active=slots.filter(s=>Number(s.dataset.prodRate||0)>0);
  if(!active.length) return;
  const slot=active[Math.floor(Math.random()*active.length)];
  spawnProductionFloater(layer, container, slot);
}

function mountVillageJuice(container){
  if(typeof isTravianShell!=="function"||!isTravianShell()||!container) return;
  container.querySelectorAll(".village-juice-layer").forEach(e=>e.remove());
  if(S._villageJuiceTimer){ clearInterval(S._villageJuiceTimer); S._villageJuiceTimer=null; }
  const layer=el("div","village-juice-layer");
  layer.dataset.testid="village-juice-layer";
  container.appendChild(layer);
  highlightBuildTargets(container);
  spawnProductionFloaters(layer, container);
  S._villageJuiceTimer=setInterval(()=>spawnProductionFloaters(layer, container),3400);
}

window.mountVillageJuice=mountVillageJuice;
window.highlightBuildTargets=highlightBuildTargets;
