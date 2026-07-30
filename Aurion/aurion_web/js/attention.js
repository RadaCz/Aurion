"use strict";
// Phase E (owner brief 2026-07-29): MMO / endgame surfaces are gated
// under vertical_slice.ui_hide. Every surface accessor here early-returns
// null when the flag is set — the render functions already treat null as
// "hide the element" (existing display:none path), so a single-line
// guard per accessor removes each surface from the player's view without
// touching status_cli output (server keeps emitting the objects; other
// consumers stay intact).
function _phaseEHidden(surface){
  return (typeof vsUiHidden === "function") && vsUiHidden(surface);
}
function retentionSurface(){
  if (_phaseEHidden("retention_surface")) return null;
  return (S.status&&S.status.retention_surface&&typeof S.status.retention_surface==="object")
    ? S.status.retention_surface : null;
}
function renderRetentionSurface(){
  const el=$("#retentionStrip"); if(!el||!S.sess) return;
  const rs=retentionSurface();
  if(!rs){ el.style.display="none"; return; }
  const daily=rs.daily||{};
  const cliff=rs.primary_cliffhanger;
  const hasDaily=daily.enabled===true;
  const hasCliff=!!(cliff&&cliff.headline);
  if(!hasDaily&&!hasCliff){ el.style.display="none"; return; }
  let h="";
  if(hasDaily){
    const items=(daily.items||[]).slice(0,4);
    const rw=formatLootChips(daily.reward_preview||{});
    const prog=`${daily.quests_done||0}/${daily.quests_total||0}`;
    const resetTxt=daily.ticks_until_reset?t("daily.resetIn",{n:daily.ticks_until_reset}):"";
    let cta="";
    if(daily.can_claim){
      cta=`<button class="btn gold sm" onclick="claimDailyReward()">${t("daily.claim")}</button>`;
    }else if(daily.claimed_today){
      cta=`<span class="chip tag ok">${t("daily.claimedToday")}</span>`;
    }else{
      cta=`<span class="chip">${t("daily.completeForReward")}</span>`;
    }
    h+=`<div class="retention-card daily" data-testid="retention-daily-card">
      <div class="rc-label">${t("daily.loop",{day:daily.day_id||0})}</div>
      <div class="rc-head">${daily.can_claim?t("daily.rewardReady"):t("daily.tasks",{prog})}</div>
      <div class="rc-sub">${resetTxt}${rw?` · ${t("daily.reward")} ${rw.replace(/<[^>]+>/g," ").trim()}`:""}</div>
      <div class="retention-daily-items">${items.map(it=>{
        const done=!!it.done;
        return `<div class="di${done?" done":""}"><span>${done?"✓":"○"} ${escHtml(it.title||it.id||"")}</span><span>${it.have||0}/${it.need||1}</span></div>`;
      }).join("")}</div>${cta}</div>`;
  }
  if(hasCliff){
    h+=`<div class="retention-card cliff">
      <div class="rc-label">${t("daily.cliff")}</div>
      <div class="rc-head">${escHtml(cliff.headline||"")}</div>
      <div class="rc-sub">${escHtml(cliff.detail||"")}</div>
      <button class="btn sm" onclick="showSessionSummary()">${t("daily.whyReturn")}</button></div>`;
  }else if(hasDaily){
    const nfu=((S.status&&S.status.player_flow)||{}).near_future_unlocks||[];
    const dungeonHint=nfu.find(u=>u&&/dungeon|ruin|dungeon/i.test(String(u.label||u.id||"")));
    const hintTxt=dungeonHint?(resolveLabel(dungeonHint)||dungeonHint.hint||""):t("daily.tomorrowDefault");
    h+=`<div class="retention-card cliff">
      <div class="rc-label">${t("daily.tomorrow")}</div>
      <div class="rc-head">${escHtml((rs.session_summary&&rs.session_summary.headline)||hintTxt)}</div>
      <div class="rc-sub">${escHtml(dungeonHint?(dungeonHint.hint||t("daily.dungeonHint")):t("daily.offlineHint"))}</div>
      <button class="btn sm" onclick="showSessionSummary()">${t("daily.sessionSummary")}</button></div>`;
  }
  el.innerHTML=h;
  el.style.display="grid";
  try{
    if(rs.session_summary) localStorage.setItem("aurion.session_summary.v1", JSON.stringify(rs.session_summary));
  }catch(_e){}
}
async function claimDailyReward(){
  if(busyGate()) return; S.busy=true;
  try{
    const r=await apiPostConfirm("/api/game/daily/claim", {});
    if(r.ok) toast(t("daily.claimed"));
  }catch(e){ toast(t("daily.err",{msg:e.message}), true); }
  finally{ S.busy=false; }
}
function showSessionSummary(force){
  const rs=retentionSurface();
  let sum=(rs&&rs.session_summary)||null;
  if(!sum){
    try{ sum=JSON.parse(localStorage.getItem("aurion.session_summary.v1")||"null"); }catch(_e){}
  }
  if(!sum&&!force) return;
  const ov=$("#sessionSummaryModal"); if(!ov) return;
  const hooks=(sum&&sum.hooks)||[];
  ov.innerHTML=`<div class="session-summary-card" onclick="event.stopPropagation()">
    <div class="ss-head">${t("session.title")}</div>
    <div class="ss-title">${escHtml((sum&&sum.headline)||t("session.headline"))}</div>
    ${hooks.length?`<ul class="ss-hooks">${hooks.map(x=>`<li>${escHtml(x)}</li>`).join("")}</ul>`:""}
    <button class="btn gold" style="width:100%" onclick="dismissSessionSummary()">${t("session.continue")}</button>
  </div>`;
  ov.style.display="flex";
}
function dismissSessionSummary(){
  const ov=$("#sessionSummaryModal"); if(ov) ov.style.display="none";
}
function resetInactivityTimer(){
  if(_inactivityTimer) clearTimeout(_inactivityTimer);
  if(!S.sess) return;
  _inactivityTimer=setTimeout(()=>{
    if(document.visibilityState!=="hidden") showSessionSummary(true);
  }, INACTIVITY_MS);
}
document.addEventListener("visibilitychange", ()=>{
  if(document.visibilityState==="hidden"&&S.sess){
    try{
      const rs=retentionSurface();
      if(rs&&rs.session_summary) localStorage.setItem("aurion.session_summary.v1", JSON.stringify(rs.session_summary));
    }catch(_e){}
  }
});
["click","keydown","touchstart"].forEach(ev=>document.addEventListener(ev, ()=>{ if(S.sess) resetInactivityTimer(); }, {passive:true}));

function renderSocialSurface(){
  const el=$("#socialStrip"); if(!el||!S.sess) return;
  if(_phaseEHidden("social_surface")){ el.style.display="none"; return; }
  const soc=(S.status&&S.status.social_surface)||null;
  if(!soc){ el.style.display="none"; return; }
  const rank=Math.floor(Number(soc.rank)||0);
  let headline=(soc.headline_key&&t(soc.headline_key)!==soc.headline_key)
    ?t(soc.headline_key,soc.headline_params||{})
    :String(soc.headline||"").trim();
  if(!headline&&rank>0) headline=t("social.rankFallback",{n:rank});
  if(!headline){ el.style.display="none"; return; }
  const top=(soc.top_players||[]).slice(0,3).map((p,i)=>{
    const me=p.player_id===pid()?" style=\"border-color:var(--gold);color:var(--gold)\"":"";
    let label=String(p.display_name||p.name||p.desired_name||"").trim();
    if(!label || /^guest_/i.test(label)) {
      const raw=String(p.player_id||"");
      label=(/^guest_/i.test(raw)?(typeof t==="function"?t("common.anonymous"):"Commander"):raw).slice(0,16);
    } else label=label.slice(0,16);
    return `<span class="soc-chip"${me}>#${i+1} ${escHtml(label)} · ${p.score_total||0}</span>`;
  }).join("");
  const rival=soc.rival_nearby;
  let rivalLabel=rival?String(rival.display_name||rival.name||"").trim():"";
  if(rival && (!rivalLabel || /^guest_/i.test(rivalLabel) || /^guest_/i.test(String(rival.player_id||"")))){
    rivalLabel=(typeof t==="function"?t("common.anonymous"):"Commander");
  } else if(rival && !rivalLabel) rivalLabel=String(rival.player_id||"?").slice(0,16);
  const rivalTxt=rival?`<span class="soc-chip">⚔️ ${escHtml(rivalLabel)} @ ${escHtml(rival.distance||"?")} tiles</span>`:"";
  const teaseHeadline=soc.alliance_tease&&(soc.alliance_tease.headline_key&&t(soc.alliance_tease.headline_key)!==soc.alliance_tease.headline_key
    ?t(soc.alliance_tease.headline_key)
    :String(soc.alliance_tease.headline||""));
  const alTease=soc.alliance_tease&&!soc.in_alliance?`<span class="soc-chip">🤝 ${escHtml(teaseHeadline)}</span>`:"";
  el.innerHTML=`<span class="soc-rank">${escHtml(headline)}</span><span class="soc-top">${top}${rivalTxt}${alTease}</span>`;
  el.style.display="flex";
}
function renderContentArc(){
  const el=$("#actBadge"); if(!el||!S.sess) return;
  if(_phaseEHidden("content_arc")){ el.style.display="none"; return; }
  const arc=(S.status&&S.status.content_arc)||null;
  if(!arc||!arc.title){ el.style.display="none"; return; }
  const tease=arc.next_act_tease?` · ${arc.next_act_tease}`:"";
  el.textContent=`${arc.title}${tease}`;
  el.style.display="inline-block";
}
function midgameFlowAction(kind){
  const pf=(S.status&&S.status.player_flow)||{};
  const acts=pf.available_actions||[];
  const pref={market:"market_",salvage:"salvage_",craft:"craft_",dungeon:"dungeon_"}[kind];
  if(!pref) return null;
  return acts.find(a=>a&&a.api&&String(a.id||"").startsWith(pref)&&a.enabled!==false)||null;
}
function renderMidgameSurface(){
  const el=$("#midgameStrip"); if(!el||!S.sess) return;
  if(_phaseEHidden("midgame_surface")){ el.style.display="none"; return; }
  const mg=(S.status&&S.status.midgame_surface)||null;
  const chips=(mg&&Array.isArray(mg.chips))?mg.chips:[];
  const stripChips=chips.filter(c=>c&&!c.pinned);
  if(!stripChips.length){ el.style.display="none"; return; }
  el.innerHTML=stripChips.map(c=>{
    const hintText=(c.hint_key&&t(c.hint_key)!==c.hint_key)?t(c.hint_key,c.hint_params||{}):c.hint;
    const hint=hintText?`<span class="mg-hint"> — ${escHtml(hintText)}</span>`:"";
    const act=midgameFlowAction(c.kind);
    const cls="midgame-chip"+(act?" clickable":"");
    const click=act?` onclick='doFlowAction(${JSON.stringify(act).replace(/'/g,"&#39;")})'`:"";
    return `<span class="${cls}" data-kind="${c.kind||""}"${click}><b>${escHtml(resolveLabel(c))}</b>${hint}</span>`;
  }).join("");
  el.style.display="flex";
}
async function joinAllianceFromStrip(join){
  if(!join||!S.sess||S.busy) return;
  S.busy=true;
  try{
    const body={player_id:pid(), client_request_id:"al_"+Date.now()};
    if(join.tag) body.tag=join.tag;
    if(join.name) body.name=join.name;
    await apiPost(join.api||"/api/game/alliances/join", body);
    toast(t("alliance.joined",{label:join.label||t("alliance.join")}));
    setTimeout(()=>refresh(true), 1200);
  }catch(e){ toast(t("alliance.err",{msg:e.message}), true); }
  finally{ S.busy=false; }
}
function renderSeasonAllianceSurface(){
  const el=$("#seasonStrip"); if(!el||!S.sess) return;
  if(_phaseEHidden("alliance_season_surface")||_phaseEHidden("season")||_phaseEHidden("alliance")){ el.style.display="none"; return; }
  const ss=(S.status&&S.status.alliance_season_surface)||null;
  if(!ss||(!ss.headline&&!ss.alliance_join)){ el.style.display="none"; return; }
  const sid=ss.season_id;
  const left=Math.floor(Number(ss.ticks_left||0));
  const rank=Math.floor(Number(ss.rank||0));
  const delta=Math.floor(Number(ss.rank_delta_today||0));
  const headParts=[];
  if(sid) headParts.push(t("season.id",{id:sid}));
  if(left>0) headParts.push(t("season.ticksLeft",{n:left}));
  if(rank>0) headParts.push(t("season.rank",{n:rank}));
  if(delta>0) headParts.push(t("season.rankUp",{n:delta}));
  else if(delta<0) headParts.push(t("season.rankDown",{n:Math.abs(delta)}));
  const headline=headParts.length?headParts.join(" · "):(ss.headline||t("season.headline"));
  const join=ss.alliance_join;
  const joinDetail=join&&(join.detail_key&&t(join.detail_key)!==join.detail_key?t(join.detail_key,join.detail_params||{}):join.detail);
  const joinBtn=join?`<button type="button" class="ss-join" onclick='joinAllianceFromStrip(${JSON.stringify(join).replace(/'/g,"&#39;")})'>▶ ${escHtml(resolveLabel(join)||t("alliance.join"))}</button>`:"";
  el.innerHTML=`<span class="ss-head">🏆 ${escHtml(headline)}</span>${joinDetail?`<span class="rs" style="color:var(--ink3);font-size:11px">${escHtml(joinDetail)}</span>`:""}${joinBtn}`;
  el.style.display="flex";
}
async function openGovChip(chip){
  if(!chip||!S.sess||S.busy) return;
  if(chip.kind==="dao_vote"&&chip.open_modal){
    showDaoVoteModal();
    return;
  }
  if(chip.kind==="dao"&&chip.api){
    try{
      const r=await apiGet(chip.api);
      const n=(r&&r.active_proposals)?r.active_proposals.length:0;
      toast("🗳️ "+(n?t("dao.activeProposals",{n}):String(chip.hint||"DAO")));
    }catch(e){ toast("DAO: "+e.message,true); }
    return;
  }
  toast(String(chip.hint||chip.label||"Meta"));
}
function renderGovernanceSurface(){
  const el=$("#govStrip"); if(!el||!S.sess) return;
  if(_phaseEHidden("governance_surface")){ el.style.display="none"; return; }
  const gv=(S.status&&S.status.governance_surface)||null;
  const chips=(gv&&Array.isArray(gv.chips))?gv.chips:[];
  if(!gv||!gv.visible||!chips.length){ el.style.display="none"; return; }
  const headline=(gv.headline_key&&t(gv.headline_key)!==gv.headline_key)?t(gv.headline_key):gv.headline;
  const head=headline?`<span class="gv-head">${escHtml(headline)}</span>`:"";
  el.innerHTML=head+chips.map(c=>{
    const hintText=(c.hint_key&&t(c.hint_key)!==c.hint_key)?t(c.hint_key,c.hint_params||{}):c.hint;
    const hint=hintText?`<span style="color:var(--ink3);font-size:11px"> — ${escHtml(hintText)}</span>`:"";
    return `<span class="gov-chip" onclick='openGovChip(${JSON.stringify(c).replace(/'/g,"&#39;")})'><b>${escHtml(resolveLabel(c))}</b>${hint}</span>`;
  }).join("");
  el.style.display="flex";
  const sbv=(gv&&gv.season_buff_vote&&gv.season_buff_vote.featured)?gv.season_buff_vote.featured:null;
  if(sbv&&sbv.can_vote&&!S._daoVoteTeased&&statusHasVillage()){
    S._daoVoteTeased=true;
    setTimeout(()=>showDaoVoteModal(), 400);
  }
}
function dismissDaoVoteModal(){
  const m=$("#daoVoteModal"); if(m) m.style.display="none";
}
function showDaoVoteModal(){
  const gv=(S.status&&S.status.governance_surface)||null;
  const sbv=(gv&&gv.season_buff_vote)||null;
  const f=(sbv&&sbv.featured)||null;
  const m=$("#daoVoteModal"); if(!m||!f){ toast(t("dao.voteUnavailable"),true); return; }
  const voted=f.my_vote?`<div class="rs" style="margin-top:10px;color:var(--gold)">${t("dao.yourVote",{vote:f.my_vote==="yes"?t("dao.voteYes"):t("dao.voteNo")})}</div>`:"";
  const btns=f.can_vote?`<div class="dao-vote-actions">
    <button type="button" class="yes" onclick="castDaoVote('${f.proposal_id}','yes')">${t("dao.voteFor")}</button>
    <button type="button" class="no" onclick="castDaoVote('${f.proposal_id}','no')">${t("dao.voteAgainst")}</button>
  </div>`:"";
  m.innerHTML=`<div class="dao-vote-card" onclick="event.stopPropagation()">
    <div class="rt" style="color:var(--violet)">${escHtml(f.title||t("dao.seasonVote"))}</div>
    <div class="rs" style="margin-top:8px">${escHtml(f.buff_summary||"")}</div>
    <div class="rs" style="color:var(--ink3);font-size:11px;margin-top:6px">${escHtml(f.campaign_line||"")}</div>
    <div class="rs" style="margin-top:10px">${t("dao.votes",{yes:f.votes_yes||0,no:f.votes_no||0})}</div>${voted}${btns}
    <button type="button" style="margin-top:12px;width:100%;padding:8px;border-radius:8px;border:1px solid var(--line2);background:transparent;color:var(--ink2);cursor:pointer" onclick="dismissDaoVoteModal()">${t("dao.close")}</button>
  </div>`;
  m.style.display="flex";
}
async function castDaoVote(proposalId, vote){
  if(!S.sess||S.busy||!proposalId) return;
  S.busy=true;
  try{
    await apiPost("/api/dao/vote",{voter:pid(),proposal_id:proposalId,vote,client_request_id:"dao_"+Date.now()});
    toast(vote==="yes"?t("dao.votedYes"):t("dao.votedNo"));
    dismissDaoVoteModal();
    setTimeout(()=>refresh(true), 900);
  }catch(e){ toast(t("dao.voteErr",{msg:e.message}),true); }
  finally{ S.busy=false; }
}
