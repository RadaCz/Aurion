"use strict";
/* v708 — Travian-style incoming/outgoing marches panel (village edge + always visible) */

function marchesIncomingOutgoing(){
  const travels=typeof activeTravels==="function"?activeTravels():[];
  const v=(S.status&&S.status.village)||{};
  const vx=Number(v.x), vy=Number(v.y);
  let incoming=0, outgoing=0;
  travels.forEach(tr=>{
    const toMe=Number(tr.to_x)===vx&&Number(tr.to_y)===vy;
    if(toMe) incoming+=1; else outgoing+=1;
  });
  return {travels,incoming,outgoing,exp:(typeof travelingExpedition==="function")?travelingExpedition():null};
}

function renderMarchesDock(){
  const dock=$("#marchesDock");
  if(!dock) return;
  // Subsumed by the consolidated Active Orders panel — hide to avoid duplication.
  if(typeof renderActiveOrders==="function"){ dock.style.display="none"; dock.innerHTML=""; return; }
  if(typeof isTravianShell==="function"&&!isTravianShell()){
    dock.style.display="none";
    dock.innerHTML="";
    return;
  }
  if(!statusHasVillage()){
    dock.style.display="none";
    dock.innerHTML="";
    return;
  }
  dock.style.display="block";
  const {travels,incoming,outgoing,exp}=marchesIncomingOutgoing();
  const rows=[];
  if(exp){
    const eta=Math.max(0,Number(exp.arrive_tick||0)-Number((S.status&&S.status.tick)||0));
    rows.push(`<div class="marches-row expedition" data-testid="marches-row-expedition">
      <span>🧭 ${escHtml(t("travel.expedition"))}</span>
      <span class="marches-eta">${escHtml(t("common.ticks",{n:eta}))}</span>
    </div>`);
  }
  travels.slice(0,6).forEach((tr,i)=>{
    const inbound=Number(tr.to_x)===Number((S.status&&S.status.village||{}).x)&&Number(tr.to_y)===Number((S.status&&S.status.village||{}).y);
    const eta=typeof travelEtaTicks==="function"?travelEtaTicks(tr):null;
    rows.push(`<div class="marches-row ${inbound?"inbound":"outbound"}" data-testid="marches-row-${i}" data-map-x="${Number(tr.to_x)}" data-map-y="${Number(tr.to_y)}">
      <span>${travelTroopIcon(tr)} ${escHtml(formatTravelLine(tr))}</span>
      <span class="marches-eta">${eta!=null?escHtml(t("common.ticks",{n:eta})):""}</span>
    </div>`);
  });
  const body=rows.length
    ?`<div class="marches-list">${rows.join("")}</div>`
    :`<div class="marches-empty hint">${escHtml(t("marches.empty"))}</div>`;
  dock.innerHTML=`<div class="marches-card${rows.length?"":" marches-card-idle"}" data-testid="marches-dock">
    <div class="marches-head">
      <span class="marches-title">${escHtml(t("marches.title"))}</span>
      <span class="marches-counts">
        <span class="marches-count inbound" data-testid="marches-incoming">↓ ${incoming}</span>
        <span class="marches-count outbound" data-testid="marches-outgoing">↑ ${outgoing}</span>
      </span>
    </div>
    ${body}
    ${rows.length?`<button type="button" class="btn sm ghost-secondary marches-map-btn" data-testid="marches-open-map" onclick="switchTab('map')">${escHtml(t("marches.openMap"))}</button>`:""}
  </div>`;
  dock.querySelectorAll(".marches-row[data-map-x]").forEach(row=>{
    row.style.cursor="pointer";
    row.onclick=()=>{
      const x=Number(row.dataset.mapX), y=Number(row.dataset.mapY);
      switchTab("map");
      if(Number.isFinite(x)&&Number.isFinite(y)&&typeof centerMapOnTile==="function") centerMapOnTile(x,y);
    };
  });
}

window.renderMarchesDock=renderMarchesDock;
window.marchesIncomingOutgoing=marchesIncomingOutgoing;
