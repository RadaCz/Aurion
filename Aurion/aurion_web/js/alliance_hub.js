"use strict";
/* Open beta — Alliance hub modal */

async function fetchAlliancesList(){
  // NOTE: there is currently no backend endpoint that lists OTHER
  // alliances in the world to browse/join — GET /api/game/alliances only
  // ever returns the calling player's own alliance (or null). This stays
  // an empty list until such a directory endpoint exists; it is not a bug
  // to fix on the frontend alone.
  try{
    const d=await apiGet("/api/game/alliances");
    return (d&&d.alliances)||(d&&d.items)||[];
  }catch(_e){ return []; }
}

async function fetchMyAllianceDoc(){
  // The only place the full member roster (members + members_map) lives —
  // status.alliance (S.status.alliance) is a thin summary with no members.
  try{
    const d=await apiGet("/api/game/alliances");
    return (d&&d.alliance)||null;
  }catch(_e){ return null; }
}

async function fetchAllianceWars(){
  try{
    return await apiGet("/api/game/alliance_wars");
  }catch(_e){ return null; }
}

function allianceWarsSectionHtml(warsDoc){
  if(!warsDoc) return "";
  const items=Array.isArray(warsDoc.items)?warsDoc.items:[];
  const tag=warsDoc.player_tag||"";
  const role=warsDoc.player_role||"none";
  let h=`<div class="game-modal-section alliance-wars-section" data-testid="alliance-wars-section">
    <div class="game-modal-section-title">${escHtml(t("alliance.warsTitle"))}</div>`;
  if(tag) h+=`<div class="hint">${escHtml(t("alliance.warsTag",{tag,role}))}</div>`;
  if(!items.length){
    h+=`<div class="hint">${escHtml(t("alliance.warsEmpty"))}</div>`;
  } else {
    items.slice(0,6).forEach(w=>{
      h+=`<div class="alliance-war-row" data-testid="alliance-war-${escHtml(String(w.war_id||""))}">
        <div class="hint"><b>${escHtml(String(w.status||"?"))}</b> · ${escHtml(String(w.attacker_tag||"?"))} vs ${escHtml(String(w.defender_tag||"?"))}</div>
        <div class="hint">${escHtml(String(w.goal||""))}</div>
        <div class="game-modal-actions-row">`;
      if(w.can_accept){
        h+=`<button type="button" class="btn sm gold" data-testid="alliance-war-accept-${escHtml(String(w.war_id||""))}"
          onclick="doAllianceWarAccept('${escHtml(String(w.war_id||"").replace(/'/g,""))}')">${escHtml(t("alliance.warAccept"))}</button>`;
      }
      if(w.can_surrender){
        h+=`<button type="button" class="btn sm" data-testid="alliance-war-surrender-${escHtml(String(w.war_id||""))}"
          onclick="doAllianceWarSurrender('${escHtml(String(w.war_id||"").replace(/'/g,""))}')">${escHtml(t("alliance.warSurrender"))}</button>`;
      }
      h+=`</div></div>`;
    });
  }
  if(tag&&role!=="none"){
    h+=`<div class="alliance-war-declare" style="margin-top:10px">
      <label class="spawn-field"><span>${escHtml(t("alliance.warDefenderTag"))}</span>
        <input type="text" id="allianceWarDefTag" data-testid="alliance-war-def-tag" maxlength="8" placeholder="TAG"/></label>
      <label class="spawn-field"><span>${escHtml(t("alliance.warGoal"))}</span>
        <select id="allianceWarGoal" data-testid="alliance-war-goal">
          <option value="raid_tribute">${escHtml(t("alliance.warGoalRaid"))}</option>
          <option value="capture_tile">${escHtml(t("alliance.warGoalTile"))}</option>
        </select></label>
      <button type="button" class="btn sm gold" style="width:100%;margin-top:8px" data-testid="alliance-war-declare-btn"
        onclick="doAllianceWarDeclare()">${escHtml(t("alliance.warDeclare"))}</button></div>`;
  }
  h+=`</div>`;
  return h;
}

function allianceHubBodyHtml(alliances, mine, warsDoc){
  const tag=(mine&&mine.tag)||"";
  const name=(mine&&mine.name)||"";
  let h=`<div class="alliance-hub" data-testid="alliance-hub">`;
  if(mine){
    h+=`<div class="game-modal-section game-modal-hero">
      <span class="game-modal-terrain-ic">🤝</span>
      <div class="game-modal-hero-text"><b>[${escHtml(tag)}] ${escHtml(name)}</b>
        <span class="hint">${escHtml(t("alliance.hubMember"))}</span></div></div>`;
    // Backend shape: mine.members is a flat list of player-id strings;
    // each member's role lives separately in mine.members_map[pid].
    const memberIds=Array.isArray(mine.members)?mine.members:[];
    const membersMap=(mine.members_map&&typeof mine.members_map==="object")?mine.members_map:{};
    const members=memberIds.slice(0,12).map(pid=>({
      player_id:pid,
      role:(membersMap[pid]&&membersMap[pid].role)||""
    }));
    if(members.length){
      h+=`<div class="game-modal-section"><div class="game-modal-section-title">${t("alliance.members")}</div>`;
      members.forEach(m=>{
        h+=`<div class="hint">${escHtml(String(m.player_id||"?").slice(0,20))}${m.role?(" · "+escHtml(m.role)):""}</div>`;
      });
      h+=`</div>`;
    }
    h+=`<div class="game-modal-actions-row">
      <button type="button" class="btn sm" data-testid="alliance-leave-btn" onclick="doAllianceLeave()">${escHtml(t("alliance.leave"))}</button>
    </div>`;
    h+=allianceWarsSectionHtml(warsDoc);
  } else {
    h+=`<div class="game-modal-section"><p class="hint">${escHtml(t("alliance.hubHint"))}</p></div>`;
    h+=`<div class="game-modal-section">
      <label class="spawn-field"><span>${escHtml(t("alliance.createTag"))}</span>
        <input type="text" id="allianceCreateTag" data-testid="alliance-create-tag" maxlength="6" placeholder="AUR"/></label>
      <label class="spawn-field"><span>${escHtml(t("alliance.createName"))}</span>
        <input type="text" id="allianceCreateName" data-testid="alliance-create-name" maxlength="32"/></label>
      <button type="button" class="btn gold sm" style="width:100%;margin-top:8px" data-testid="alliance-create-btn" onclick="doAllianceCreate()">${escHtml(t("alliance.create"))}</button>
    </div>`;
    if(alliances.length){
      h+=`<div class="game-modal-section"><div class="game-modal-section-title">${escHtml(t("alliance.openList"))}</div>`;
      alliances.slice(0,8).forEach(a=>{
        const id=a.alliance_id||a.id||"";
        h+=`<div class="market-offer" style="margin-top:6px;display:flex;justify-content:space-between;align-items:center;gap:8px">
          <span><b>[${escHtml(a.tag||"?")}]</b> ${escHtml(a.name||"")}</span>
          <button type="button" class="btn sm gold" data-testid="alliance-join-${escHtml(String(id))}" onclick="doAllianceJoin('${escHtml(String(id).replace(/'/g,""))}')">${escHtml(t("alliance.joinBtn"))}</button>
        </div>`;
      });
      h+=`</div>`;
    }
  }
  h+=`</div>`;
  return h;
}

async function openAllianceHubModal(){
  if(typeof openGameModal!=="function") return;
  const mine=await fetchMyAllianceDoc();
  const alliances=mine?[]:await fetchAlliancesList();
  const warsDoc=await fetchAllianceWars();
  openGameModal({
    title:t("alliance.hubTitle"),
    bodyHtml:allianceHubBodyHtml(alliances,mine,warsDoc),
    testId:"alliance-hub-modal",
    wide:true
  });
}

async function doAllianceCreate(){
  const tag=(document.getElementById("allianceCreateTag")||{}).value||"";
  const name=(document.getElementById("allianceCreateName")||{}).value||"";
  if(!tag.trim()||!name.trim()){ toast(t("alliance.missingFields"),true); return; }
  if(busyGate()) return; S.busy=true;
  try{
    await apiPostConfirm("/api/game/alliance/create",{tag:tag.trim(),name:name.trim()});
    toast(t("alliance.created"));
    closeGameModal();
    await refresh(true);
  }catch(e){ toast(t("alliance.err",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

async function doAllianceJoin(allianceId){
  if(S.busy||!allianceId) return; S.busy=true;
  try{
    await apiPostConfirm("/api/game/alliance/join",{alliance_id:allianceId});
    toast(t("alliance.joined",{label:allianceId}));
    closeGameModal();
    await refresh(true);
  }catch(e){ toast(t("alliance.err",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

async function doAllianceLeave(){
  if(busyGate()) return; S.busy=true;
  try{
    await apiPostConfirm("/api/game/alliances/leave",{});
    toast(t("alliance.left"));
    closeGameModal();
    await refresh(true);
  }catch(e){ toast(t("alliance.err",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

async function doAllianceWarDeclare(){
  const tagEl=document.getElementById("allianceWarDefTag");
  const goalEl=document.getElementById("allianceWarGoal");
  const defender_tag=String((tagEl&&tagEl.value)||"").trim();
  const goal=String((goalEl&&goalEl.value)||"raid_tribute");
  if(!defender_tag){ toast(t("alliance.warMissingTag"),true); return; }
  if(busyGate()) return; S.busy=true;
  try{
    await apiPostConfirm("/api/game/command",{type:"ALLIANCE_WAR_DECLARE",payload:{defender_tag,goal}});
    toast(t("alliance.warDeclared"));
    closeGameModal();
    await refresh(true);
    openAllianceHubModal();
  }catch(e){ toast(t("alliance.err",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

async function doAllianceWarAccept(warId){
  if(S.busy||!warId) return; S.busy=true;
  try{
    await apiPostConfirm("/api/game/command",{type:"ALLIANCE_WAR_ACCEPT",payload:{war_id:warId}});
    toast(t("alliance.warAccepted"));
    closeGameModal();
    await refresh(true);
    openAllianceHubModal();
  }catch(e){ toast(t("alliance.err",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

async function doAllianceWarSurrender(warId){
  if(S.busy||!warId) return; S.busy=true;
  try{
    await apiPostConfirm("/api/game/command",{type:"ALLIANCE_WAR_SURRENDER",payload:{war_id:warId}});
    toast(t("alliance.warSurrendered"));
    closeGameModal();
    await refresh(true);
    openAllianceHubModal();
  }catch(e){ toast(t("alliance.err",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

window.openAllianceHubModal=openAllianceHubModal;
window.doAllianceCreate=doAllianceCreate;
window.doAllianceJoin=doAllianceJoin;
window.doAllianceLeave=doAllianceLeave;
window.doAllianceWarDeclare=doAllianceWarDeclare;
window.doAllianceWarAccept=doAllianceWarAccept;
window.doAllianceWarSurrender=doAllianceWarSurrender;
