"use strict";
/* Fáze 4 — notification bell + drawer */
function notificationItems(){
  const items=[];
  const q=((S.status&&S.status.queues)||{}).build||[];
  q.slice(0,3).forEach(it=>{
    const bid=it.building||it.building_id;
    items.push({icon:"🛠️",text:t("notif.building",{name:bldName(bid)||bid}),action:()=>{ switchTab("village"); selectBuildingPlot(bid); }});
  });
  (typeof activeTravels==="function"?activeTravels():[]).slice(0,4).forEach(tr=>{
    items.push({icon:travelTroopIcon(tr),text:formatTravelLine(tr),action:()=>{ switchTab("map"); centerMapOnTile(tr.to_x,tr.to_y); }});
  });
  const feed=(S.status&&Array.isArray(S.status.player_feed))?S.status.player_feed:[];
  feed.slice(0,5).forEach(it=>{
    if(!it||typeof it!=="object") return;
    const kind=String(it.kind||"").toUpperCase();
    if(kind!=="RAID_RESULT"&&kind!=="BATTLE"&&!it.combat_outcome) return;
    const summary=String(it.summary||"").slice(0,72)||t("notif.combat");
    items.push({icon:"⚔️",text:summary,action:()=>{ if(typeof openFeedCombatItem==="function") openFeedCombatItem(it); else switchTab("reports"); }});
  });
  try{
    if(sessionStorage.getItem("aurion.reports_new")==="1"){
      items.push({icon:"📜",text:t("notif.newReports"),action:()=>switchTab("reports")});
    }
  }catch(_e){}
  const lr=S.status&&S.status.last_rejected;
  if(lr&&lr.reason){
    items.push({icon:"⛔",text:rejectMsg(lr),action:()=>switchTab("reports")});
  }
  return items;
}

function renderNotificationBell(){
  let btn=$("#notifBell");
  if(!btn){
    btn=el("button","notification-bell");
    btn.id="notifBell";
    btn.type="button";
    btn.dataset.testid="notification-bell";
    btn.title=t("notif.title");
    const topRow=$("#topRow");
    const tick=$("#tickPill");
    if(topRow&&tick) topRow.insertBefore(btn,tick);
    btn.onclick=()=>toggleNotifDrawer();
  }
  const n=notificationItems().length;
  btn.innerHTML=n?`<span aria-hidden="true">🔔</span><span class="notif-badge">${n}</span>`:`<span aria-hidden="true">🔔</span>`;
}

function toggleNotifDrawer(){
  let d=$("#notifDrawer");
  if(!d){
    d=el("div","notif-drawer");
    d.id="notifDrawer";
    d.dataset.testid="notification-drawer";
    document.body.appendChild(d);
  }
  const open=d.classList.toggle("open");
  if(!open){ d.innerHTML=""; return; }
  const items=notificationItems();
  if(!items.length){
    d.innerHTML=`<div class="hint" style="padding:8px">${escHtml(t("notif.empty"))}</div>`;
    return;
  }
  d.innerHTML=items.map((it,i)=>`<div class="notif-item" data-idx="${i}">${it.icon} ${escHtml(it.text)}</div>`).join("");
  d.querySelectorAll(".notif-item").forEach(node=>{
    node.onclick=()=>{
      const it=items[Number(node.dataset.idx)];
      if(it&&it.action) it.action();
      d.classList.remove("open");
    };
  });
}

window.renderNotificationBell=renderNotificationBell;
window.toggleNotifDrawer=toggleNotifDrawer;
