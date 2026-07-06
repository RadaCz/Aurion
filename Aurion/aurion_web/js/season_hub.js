"use strict";
/* Open Beta 1.0 — Season hub modal */

async function fetchSeasonStatus(){
  try{
    return await apiGet("/api/game/season/status");
  }catch(_e){ return null; }
}

async function fetchSeasonObjectives(){
  try{
    return await apiGet("/api/game/season/objectives");
  }catch(_e){ return null; }
}

function seasonHubBodyHtml(ss, statusDoc, objectivesDoc){
  let h=`<div class="season-hub" data-testid="season-hub">`;
  const sid=(ss&&ss.season_id)||(statusDoc&&statusDoc.season_id)||"S1";
  const left=Number((ss&&ss.ticks_remaining)||(ss&&ss.ticks_left)||0);
  const rank=Number((ss&&ss.rank)||0);
  h+=`<div class="game-modal-section game-modal-hero">
    <span class="game-modal-terrain-ic">🏆</span>
    <div class="game-modal-hero-text"><b>${escHtml(t("season.hubTitle",{id:sid}))}</b>
      <span class="hint">${left>0?escHtml(t("season.ticksLeft",{n:left})):""}${rank>0?(" · "+escHtml(t("season.rank",{n:rank}))):""}</span></div></div>`;

  const victory=(statusDoc&&statusDoc.victory)||null;
  if(victory&&victory.mode){
    h+=`<div class="game-modal-section hint">${escHtml(t("season.victoryMode",{mode:String(victory.mode)}))}</div>`;
  }

  const objs=(objectivesDoc&&objectivesDoc.objectives)||(ss&&ss.objectives)||[];
  if(objs.length){
    h+=`<div class="game-modal-section"><div class="game-modal-section-title">${escHtml(t("season.objectives"))}</div>`;
    objs.slice(0,6).forEach(o=>{
      const label=resolveLabel(o)||o.summary||o.id||"";
      const prog=o.have!=null&&o.need!=null?` (${o.have}/${o.need})`:"";
      h+=`<div class="hint">• ${escHtml(String(label)+prog)}</div>`;
    });
    h+=`</div>`;
  } else if(ss&&ss.headline){
    h+=`<div class="game-modal-section hint">${escHtml(ss.headline)}</div>`;
  }

  const topPlayers=(statusDoc&&statusDoc.top_players)||[];
  const topAlliances=(statusDoc&&statusDoc.top_alliances)||[];
  const rows=topPlayers.length?topPlayers:topAlliances;
  if(rows.length){
    h+=`<div class="game-modal-section"><div class="game-modal-section-title">${escHtml(t("season.standings"))}</div>`;
    rows.slice(0,10).forEach((row,i)=>{
      const name=row.player_id||row.alliance_tag||row.name||row.tag||"?";
      const score=row.score||row.points||0;
      h+=`<div class="hint">${i+1}. ${escHtml(String(name).slice(0,24))} — ${escHtml(String(score))}</div>`;
    });
    h+=`</div>`;
  }

  h+=`<div class="game-modal-actions-row">
    <button type="button" class="btn sm gold" data-testid="season-end-tease" onclick="toast(t('season.endTease'))">${escHtml(t("season.endCeremony"))}</button>
  </div>`;
  h+=`</div>`;
  return h;
}

async function openSeasonHubModal(){
  if(typeof openGameModal!=="function") return;
  const ss=(S.status&&S.status.alliance_season_surface)||{};
  const statusDoc=await fetchSeasonStatus();
  const objectivesDoc=await fetchSeasonObjectives();
  openGameModal({
    title:t("season.hubModalTitle"),
    bodyHtml:seasonHubBodyHtml(ss,statusDoc,objectivesDoc),
    testId:"season-hub-modal"
  });
}

window.openSeasonHubModal=openSeasonHubModal;
