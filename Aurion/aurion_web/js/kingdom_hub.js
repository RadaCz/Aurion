"use strict";
/* v691 — Kingdom hub modal (alliance, season, dungeon, rally, quests, market, social) */

function kingdomCardHtml(icon, title, hint, testid, onclick){
  return `<button type="button" class="kingdom-hub-card" data-testid="${escHtml(testid)}"
    onclick="${onclick}">
    <span class="kingdom-hub-card-icon" aria-hidden="true">${icon}</span>
    <span class="kingdom-hub-card-body">
      <b class="kingdom-hub-card-title">${escHtml(title)}</b>
      <span class="kingdom-hub-card-hint">${escHtml(hint)}</span>
    </span>
    <span class="kingdom-hub-card-go" aria-hidden="true">▶</span>
  </button>`;
}

function kingdomHubBodyHtml(){
  const al=(S.status&&S.status.alliance)||null;
  const tag=(al&&al.tag)?String(al.tag):"";
  const ss=(S.status&&S.status.alliance_season_surface)||{};
  const sid=ss.season_id?String(ss.season_id):"";
  const left=Math.floor(Number(ss.ticks_left||0));
  const soc=(S.status&&S.status.social_surface)||{};
  const rank=soc.rank!=null?Number(soc.rank):null;
  const n=typeof expeditionKeyCount==="function"?expeditionKeyCount():Number((S.status&&S.status.dungeon_keys)||0);
  const travels=typeof activeTravels==="function"?activeTravels():[];
  const inC=travels.filter(tr=>String(tr.phase||"").toLowerCase()==="inbound").length;
  const outC=travels.length-inC;

  const claim=(S.status&&S.status.claim_suggestion)||null;
  const tilesOwned=claim&&claim.tiles_owned!=null?Number(claim.tiles_owned):null;

  let h=`<div class="kingdom-hub" data-testid="kingdom-hub">
    <div class="game-modal-section game-modal-hero">
      <span class="game-modal-terrain-ic">👑</span>
      <div class="game-modal-hero-text"><b>${escHtml(t("kingdom.hubTitle"))}</b>
        <span class="hint">${escHtml(t("kingdom.hubHint"))}</span></div></div>
    <div class="kingdom-hub-grid">`;

  if(tilesOwned!=null){
    h+=kingdomCardHtml("🗺️", t("kingdom.cardTerritory"), t("kingdom.cardTerritoryHint",{n:tilesOwned}), "kingdom-card-territory", "kingdomHubOpenMap()");
  }

  // Round 11 R11-6 (owner: alliance is A3/A4 scope; hide until then per
  // DECISIONS.md). vsUiHidden returns true unconditionally for 'alliance'
  // so this card is suppressed even when a player already joined an alliance
  // via a legacy path — no dead 'not_found' create/manage CTAs.
  if(typeof vsUiHidden!=="function"||!vsUiHidden("alliance")){
    const allianceHint=tag
      ? t("kingdom.cardAllianceMember",{tag})
      : t("kingdom.cardAllianceHint");
    h+=kingdomCardHtml("🤝", t("kingdom.cardAlliance"), allianceHint, "kingdom-card-alliance", "kingdomHubOpenAlliance()");
  }

  // Phase E gate: season/alliance_season_surface are MMO breadth, hidden
  // by VS1 default ui_hide keys.
  if(typeof vsUiHidden!=="function"||(!vsUiHidden("season")&&!vsUiHidden("alliance_season_surface"))){
    const seasonHint=sid
      ? (left>0?t("season.ticksLeft",{n:left}):t("kingdom.cardSeasonActive",{id:sid}))
      : t("kingdom.cardSeasonHint");
    h+=kingdomCardHtml("🏆", t("kingdom.cardSeason"), seasonHint, "kingdom-card-season", "kingdomHubOpenSeason()");
  }

  const dungeonHint=n>0?t("map.dungeonKeyHint",{n}):t("kingdom.cardDungeonHint");
  h+=kingdomCardHtml("🗝️", t("kingdom.cardDungeon"), dungeonHint, "kingdom-card-dungeon", "kingdomHubOpenDungeon()");

  const rallyHint=outC||inC
    ? t("kingdom.cardRallyMarches",{out:outC,in:inC})
    : t("kingdom.cardRallyHint");
  h+=kingdomCardHtml("📯", t("kingdom.cardRally"), rallyHint, "kingdom-card-rally", "kingdomHubOpenRally()");

  h+=kingdomCardHtml("⭐", t("kingdom.cardQuests"), t("kingdom.cardQuestsHint"), "kingdom-card-quests", "kingdomHubOpenQuests()");
  h+=kingdomCardHtml("🏪", t("kingdom.cardMarket"), t("kingdom.cardMarketHint"), "kingdom-card-market", "kingdomHubOpenMarket()");

  // Phase E gate: social_surface is MMO breadth, hidden by VS1.
  if(typeof vsUiHidden!=="function"||!vsUiHidden("social_surface")){
    let socialHint=t("kingdom.cardSocialHint");
    if(rank!=null) socialHint=t("social.rank",{n:rank});
    if(soc.rival_nearby) socialHint+=" · "+t("social.rivalNear");
    h+=kingdomCardHtml("📊", t("kingdom.cardSocial"), socialHint, "kingdom-card-social", "kingdomHubOpenSocial()");
  }

  return h+`</div></div>`;
}

function openKingdomHubModal(){
  if(!statusHasVillage()){
    toast(t("common.needVillageFirst"),true);
    return;
  }
  openGameModal({
    title:t("kingdom.hubModalTitle"),
    bodyHtml:kingdomHubBodyHtml(),
    testId:"kingdom-hub-modal",
    wide:true
  });
}

function kingdomHubOpenAlliance(){
  if(typeof closeGameModal==="function") closeGameModal();
  if(typeof openAllianceHubModal==="function") openAllianceHubModal();
}

function kingdomHubOpenSeason(){
  if(typeof closeGameModal==="function") closeGameModal();
  if(typeof openSeasonHubModal==="function") openSeasonHubModal();
}

function kingdomHubOpenDungeon(){
  if(typeof closeGameModal==="function") closeGameModal();
  if(typeof openDungeonHubModal==="function") openDungeonHubModal();
}

function kingdomHubOpenRally(){
  if(typeof closeGameModal==="function") closeGameModal();
  switchTab("army");
  setTimeout(()=>{
    const panel=document.querySelector('[data-testid="rally-hub-panel"]');
    if(panel) panel.scrollIntoView({behavior:"smooth",block:"nearest"});
  },320);
}

function kingdomHubOpenQuests(){
  if(typeof closeGameModal==="function") closeGameModal();
  if(typeof openQuestsModal==="function") openQuestsModal();
}

function kingdomHubOpenMarket(){
  if(typeof closeGameModal==="function") closeGameModal();
  if(typeof openMarketModal==="function") openMarketModal();
}

function kingdomHubOpenSocial(){
  if(typeof closeGameModal==="function") closeGameModal();
  const soc=(S.status&&S.status.social_surface)||{};
  const rank=soc.rank!=null?Number(soc.rank):null;
  const rivalNearby=soc.rival_nearby&&typeof soc.rival_nearby==="object"?soc.rival_nearby:null;
  const rival=rivalNearby&&rivalNearby.player_id
    ? t("social.rivalNearDetail",{player:String(rivalNearby.player_id), n:Math.round(Number(rivalNearby.distance)||0)})
    : "";
  let body=`<div class="social-leaderboard-panel" data-testid="social-leaderboard-panel">`;
  if(rank!=null) body+=`<div class="k"><span>${escHtml(t("social.yourRank"))}</span><b>#${rank}</b></div>`;
  if(rival) body+=`<div class="hint">${escHtml(t("social.rivalNear"))}: ${escHtml(rival)}</div>`;
  if(!rank&&!rival) body+=`<div class="hint">${escHtml(t("kingdom.cardSocialHint"))}</div>`;
  body+=`<button type="button" class="btn sm gold" style="margin-top:10px" onclick="closeGameModal();switchTab('map')">${escHtml(t("social.openMap"))}</button></div>`;
  openGameModal({title:t("kingdom.cardSocial"), bodyHtml:body, testId:"social-leaderboard-modal"});
}

function kingdomHubOpenMap(){
  if(typeof closeGameModal==="function") closeGameModal();
  switchTab("map");
}

window.openKingdomHubModal=openKingdomHubModal;
window.kingdomHubOpenAlliance=kingdomHubOpenAlliance;
window.kingdomHubOpenSeason=kingdomHubOpenSeason;
window.kingdomHubOpenDungeon=kingdomHubOpenDungeon;
window.kingdomHubOpenRally=kingdomHubOpenRally;
window.kingdomHubOpenQuests=kingdomHubOpenQuests;
window.kingdomHubOpenMarket=kingdomHubOpenMarket;
window.kingdomHubOpenSocial=kingdomHubOpenSocial;
window.kingdomHubOpenMap=kingdomHubOpenMap;
