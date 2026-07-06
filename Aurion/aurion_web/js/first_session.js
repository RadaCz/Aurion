"use strict";
function betaPlayerSetReward(title, detail){
  const p=$("#playerFirstRewardPanel"); if(!p) return;
  p.innerHTML=`<div class="card" style="border-color:var(--good);background:linear-gradient(180deg,rgba(90,200,120,.08),transparent)">
    <div class="rt">🎁 ${escHtml(title||t("firstSession.reward"))}</div>${detail?`<div class="rs">${escHtml(detail)}</div>`:""}</div>`;
  p.style.display="block";
}
function betaPlayerFirstGoalStarted(){
  const el=$("#first10MinPlan"); if(el) el.style.display="block";
}
function renderFirst10MinPlan(){
  const el=$("#first10MinPlan"); if(!el) return;
  if(!S.sess){ el.style.display="none"; return; }
  const sm=sessionMoment();
  const early=isEarlyActionPhase();
  const railSteps=(sm&&sm.flow_rail&&sm.flow_rail.steps)||null;
  const active=(sm&&sm.flow_rail&&sm.flow_rail.active_index)||0;
  const steps=railSteps||(early
    ? [t("flow.scout"),t("flow.strike"),t("flow.loot"),t("flow.grow"),t("firstSession.step.map"),t("firstSession.step.village"),t("firstSession.step.farm")]
    : [t("firstSession.step.village"),t("firstSession.step.farm"),t("firstSession.step.map"),t("firstSession.step.train"),t("firstSession.step.firstFight"),t("firstSession.step.report")]);
  const lead=sm
    ? t("firstSession.plan.phase",{phase:(sm.phase||"").replace(/_/g," ")})
    : (early ? t("firstSession.plan.early") : t("firstSession.plan.default"));
  el.innerHTML=`<div class="card" style="padding:10px 13px;margin:8px 0">
    <div class="rs" style="color:var(--ink3);font-size:11px;margin-bottom:6px">${lead}</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap">${steps.map((s,i)=>`<span class="chip"${railSteps&&i===active?' style="border-color:var(--gold);color:var(--gold)"':""}>${i+1}. ${s}</span>`).join("")}</div>
  </div>`;
  const ignoreBuild=(S._actionFirstRefreshes||0)>=2;
  el.style.display=(early&&!ignoreBuild)?"none":"block";
}
function renderNextStepPanel(){
  const el=$("#nextStepPanel"); if(!el) return;
  const pf=(S.status&&S.status.player_flow)||{};
  const sm=pf.session_moment||{};
  const g=pf.current_goal||{};
  const rep=(S.status&&S.status.last_action_report)||{};
  const hint=sm.subhead||rep.next_hint||g.reason||"";
  if(!hint||!S.sess){ el.style.display="none"; return; }
  el.innerHTML=`<div class="card" style="padding:9px 12px;margin:6px 0;border-color:var(--line)">
    <div class="rs"><b>${t("firstSession.nextStep")}</b> ${escHtml(hint)}</div></div>`;
  el.style.display="block";
}
function renderFirstSessionPanels(){
  if(!statusHasVillage()){
    ["first10MinPlan","playerFirstRewardPanel","nextStepPanel"].forEach(id=>{
      const e=$("#"+id); if(e) e.style.display="none";
    });
    return;
  }
  renderFirst10MinPlan();
  const early=isEarlyActionPhase();
  const nsp=$("#nextStepPanel");
  if(nsp) nsp.classList.toggle("collapsed-secondary", early);
  const rpp=$("#playerFirstRewardPanel");
  if(rpp) rpp.classList.toggle("panel-secondary", true);
  if(!early) renderNextStepPanel();
  else if(nsp) nsp.style.display="none";
  const feed=(S.status&&S.status.player_feed)||[];
  const done=feed.find(f=>f&&f.status==="completed"&&/BUILD_FINISHED|TRAIN_COMPLETE|RAID_RESULT/.test(String(f.kind||"")));
  if(done){
    betaPlayerSetReward(t("firstSession.progress"), (done.summary||"")+t("firstSession.continueGold"));
  }
  const qr=((S.status&&S.status.player_flow)||{}).quest_rail||{};
  const claim=(qr.claimable||[])[0];
  if(claim&&claim.label){
    const rw=Object.entries(claim.reward||{}).filter(([,v])=>v>0).map(([k,v])=>"+"+v+" "+k).join(", ");
    betaPlayerSetReward(t("firstSession.questDone"), `${escHtml(resolveLabel(claim)||claim.label||"")}${rw?` · ${t("shell.reward")} ${escHtml(rw)}`:""}${t("firstSession.claimHint")}`);
  }
}
