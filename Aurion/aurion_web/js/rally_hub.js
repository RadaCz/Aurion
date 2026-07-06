"use strict";
/* Phase B — Rally / incoming-outgoing panel for Army tab */

function renderRallyHubPanel(){
  const travels=typeof activeTravels==="function"?activeTravels():[];
  const sieges=typeof activeSieges==="function"?activeSieges():[];
  const exp=(typeof travelingExpedition==="function")?travelingExpedition():null;
  const wrap=el("div","rally-hub-panel");
  wrap.dataset.testid="rally-hub-panel";
  const v=(S.status&&S.status.village)||{};
  const vx=Number(v.x), vy=Number(v.y);
  let incoming=0, outgoing=0;
  travels.forEach(tr=>{
    const toMe=Number(tr.to_x)===vx&&Number(tr.to_y)===vy;
    if(toMe) incoming+=1; else outgoing+=1;
  });
  const head=el("div","rally-hub-head");
  head.innerHTML=`<span class="rally-hub-title">${escHtml(t("rally.title"))}</span>
    <span class="rally-hub-counts">
      <span class="rally-count inbound" data-testid="rally-incoming-count">↓ ${incoming}</span>
      <span class="rally-count outbound" data-testid="rally-outgoing-count">↑ ${outgoing}</span>
    </span>`;
  wrap.appendChild(head);
  const list=el("div","rally-hub-list");
  if(!travels.length&&!exp&&!sieges.length){
    wrap.classList.add("rally-hub-idle");
    list.innerHTML=`<div class="hint rally-empty">${escHtml(t("rally.empty"))}</div>`;
  } else {
    if(exp){
      const eta=Math.max(0,Number(exp.arrive_tick||0)-Number((S.status&&S.status.tick)||0));
      const row=el("div","rally-row expedition");
      row.innerHTML=`<span>🧭 ${escHtml(t("travel.expedition"))}</span><span class="rally-eta">${escHtml(t("common.ticks",{n:eta}))}</span>`;
      row.onclick=()=>switchTab("map");
      list.appendChild(row);
    }
    travels.forEach(tr=>{
      const inbound=Number(tr.to_x)===vx&&Number(tr.to_y)===vy;
      const row=el("div","rally-row "+(inbound?"inbound":"outbound"));
      row.dataset.testid="rally-row";
      const eta=typeof travelEtaTicks==="function"?travelEtaTicks(tr):null;
      row.innerHTML=`<span>${travelTroopIcon(tr)} ${escHtml(formatTravelLine(tr))}</span>
        <span class="rally-eta">${eta!=null?escHtml(t("common.ticks",{n:eta})):""}</span>`;
      row.onclick=()=>{ switchTab("map"); if(tr.to_x!=null) centerMapOnTile(tr.to_x,tr.to_y); };
      list.appendChild(row);
    });
    sieges.slice(0,4).forEach(s=>{
      const row=el("div","rally-row siege");
      row.innerHTML=`<span>🏰 ${escHtml(t("map.siege"))} (${s.target_x},${s.target_y})</span>`;
      row.onclick=()=>{ switchTab("map"); centerMapOnTile(s.target_x,s.target_y); };
      list.appendChild(row);
    });
  }
  wrap.appendChild(list);
  return wrap;
}

window.renderRallyHubPanel=renderRallyHubPanel;
