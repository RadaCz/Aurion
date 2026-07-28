"use strict";
function researchSurface(){
  return (S.status&&S.status.research_surface&&typeof S.status.research_surface==="object")
    ? S.status.research_surface : null;
}
function researchHasContent(rs){
  if(!rs||typeof rs!=="object") return false;
  if(rs.has_lab||rs.research_active||rs.visible) return true;
  const tree=Array.isArray(rs.tree)?rs.tree:[];
  const catalog=Array.isArray(rs.catalog)?rs.catalog:[];
  return tree.length>0||catalog.length>0||Number(rs.completed_count||0)>0;
}
function researchTechLabel(entry){
  if(!entry||typeof entry!=="object") return "";
  const lk=String(entry.label_key||"").trim();
  if(lk&&t(lk)!==lk) return t(lk);
  return String(entry.name||entry.research_key||"");
}
function researchTechIcon(key){
  const k=String(key||"").toLowerCase();
  if(k.includes("industry")) return "⚙️";
  if(k.includes("logistics")||k.includes("craft")) return "📦";
  if(k.includes("intel")||k.includes("scout")) return "🔭";
  if(k.includes("warfare")||k.includes("pve")) return "⚔️";
  if(k.includes("economy")) return "💰";
  return "🔬";
}
function researchStatusLabel(status){
  const key="research.status."+String(status||"available");
  return (t(key)!==key)?t(key):String(status||"");
}
function researchStatusClass(status){
  const st=String(status||"available");
  if(st==="completed") return "research-state-done";
  if(st==="active") return "research-state-active";
  if(st.startsWith("locked")) return "research-state-locked";
  return "research-state-available";
}
function researchPrereqChips(entry){
  const prereqs=(Array.isArray(entry.prereqs)?entry.prereqs:[]).filter(x=>x&&String(x).trim());
  if(!prereqs.length) return "";
  const chips=prereqs.map(pk=>{
    const lbl=researchTechLabel({label_key:"research."+pk,research_key:pk,name:pk});
    return `<span class="chip tag research-prereq-chip" data-prereq="${escHtml(pk)}">${escHtml(lbl)}</span>`;
  }).join("");
  return `<span class="research-prereqs" data-testid="research-prereq-chips">${chips}</span>`;
}
function researchProgressBarHtml(pct,label){
  const p=Math.max(0,Math.min(100,Math.round(Number(pct)||0)));
  return `<div class="research-progress" data-testid="research-progress-bar">
    <div class="bar research-progress-track"><i style="width:${p}%"></i></div>
    ${label?`<span class="hint research-progress-label">${escHtml(label)}</span>`:""}
  </div>`;
}
/* Owner directive 2026-07-13 visibility-of-depth arc: research nodes carry
   `depth` from the prereq graph (see research_surface_v1._tech_depth) but the
   list/graph never surfaced it as a visible tier. Small colour-typed chip
   (T1 green base, T2 blue mid, T3 gold deep) — same grammar as squad workshop
   gear tiers. Depth 0 -> T1, 1 -> T2, 2+ -> T3. */
function researchTierBadgeHtml(entry){
  const d=Math.max(0, Math.floor(Number((entry||{}).depth)||0));
  const tier=Math.min(3, d+1);
  const label=(typeof t==="function")?t("squad.tierLabel",{t:tier}):("tier "+tier);
  return `<span class="research-tier-badge research-tier-badge-t${tier}" data-testid="research-tier-badge-t${tier}">${escHtml(label)}</span>`;
}
function renderResearchTreeRows(nodes){
  const list=(Array.isArray(nodes)?nodes:[]).slice();
  if(!list.length) return "";
  const rows=list.map(entry=>{
    const st=String(entry.status||"available");
    const key=String(entry.research_key||"");
    const cls=researchStatusClass(st);
    const chipCls=st==="completed"?"chip ok":(st==="active"?"chip ok":(st.startsWith("locked")?"chip tag":"chip"));
    const prereqHtml=(st==="locked_prereq"||st.startsWith("locked"))?researchPrereqChips(entry):"";
    const prog=(st==="active"&&entry.progress_pct!=null)?researchProgressBarHtml(entry.progress_pct,t("research.progressPct",{n:Math.round(entry.progress_pct)})):"";
    // Payoff per node (Travian spine B3): effect text (i18n — the raw content-JSON
    // desc is English source text, never shown as a literal) + real unlocks
    // (derived server-side from the prereq graph, not invented). No cost line —
    // research genuinely has none (gated by lab level + prereq + duration only).
    const descKey="research."+key+".desc";
    const descTxt=t(descKey)!==descKey?t(descKey):"";
    const unlockKeys=Array.isArray(entry.unlocks)?entry.unlocks:[];
    const unlockNames=unlockKeys.map(uk=>researchTechLabel({label_key:"research."+uk,research_key:uk,name:uk})).join(", ");
    // Round 11 R11-5 (owner playtest 15.7.: "seznam vidíš, ale nic nejde
    // zkoumat"). Add a Start button on every AVAILABLE research row —
    // backend has RESEARCH_START (commands.py:331) but the UI had no way
    // to fire it. Owner rule: every clickable thing does something visible.
    const startBtn=(st==="available")
      ? `<button type="button" class="btn sm gold research-tree-start" data-testid="research-tree-start-${escHtml(key)}" onclick="wrapPendingAck(this,()=>doResearchStart('${escHtml(key.replace(/'/g,""))}'))">🔬 ${escHtml(t("research.startBtn"))}</button>`
      : "";
    return `<div class="research-tree-row ${cls}" data-testid="research-tree-row" data-key="${escHtml(key)}">
      <span class="research-tree-icon">${researchTechIcon(key)}</span>
      ${researchTierBadgeHtml(entry)}
      <span class="${chipCls} research-tree-status">${escHtml(researchStatusLabel(st))}</span>
      <span class="research-tree-label">${escHtml(researchTechLabel(entry))}</span>
      ${entry.duration_ticks?`<span class="hint research-tree-dur"> · ${t("common.ticks",{n:entry.duration_ticks})}</span>`:""}
      ${prog}${prereqHtml}
      ${descTxt?`<div class="research-tree-desc" data-testid="research-tree-desc">${escHtml(descTxt)}</div>`:""}
      ${unlockNames?`<div class="research-tree-unlocks" data-testid="research-tree-unlocks">${escHtml(t("research.unlocksLabel",{names:unlockNames}))}</div>`:""}
      ${startBtn}
    </div>`;
  }).join("");
  return `<div class="research-tree-rows" data-testid="research-tree-rows">${rows}</div>`;
}
function renderResearchGraph(nodes){
  const list=(Array.isArray(nodes)?nodes:[]).slice();
  if(!list.length) return "";
  const maxDepth=Math.max(0,...list.map(n=>Number(n.depth)||0));
  const cols=[];
  for(let d=0;d<=maxDepth;d++){
    const tier=list.filter(n=>Number(n.depth)===d);
    if(!tier.length) continue;
    const rows=tier.map(entry=>{
      const st=String(entry.status||"available");
      const key=String(entry.research_key||"");
      const cls=researchStatusClass(st);
      const chipCls=st==="completed"?"chip ok":(st==="active"?"chip ok":(st.startsWith("locked")?"chip tag":"chip"));
      const prereqHtml=(st==="locked_prereq"||st.startsWith("locked"))?researchPrereqChips(entry):"";
      return `<div class="research-graph-node ${cls}" data-testid="research-graph-node" data-key="${escHtml(key)}" data-depth="${Number(entry.depth)||0}">
        <span class="research-tree-icon">${researchTechIcon(key)}</span>
        ${researchTierBadgeHtml(entry)}
        <span class="${chipCls}">${escHtml(researchStatusLabel(st))}</span>
        <span class="research-graph-label">${escHtml(researchTechLabel(entry))}</span>
        ${entry.duration_ticks?`<span class="hint"> · ${t("common.ticks",{n:entry.duration_ticks})}</span>`:""}
        ${prereqHtml}
      </div>`;
    }).join("");
    cols.push(`<div class="research-graph-col" data-testid="research-graph-col" data-depth="${d}">${rows}</div>`);
  }
  return `<div class="research-tree-graph" data-testid="research-tree-graph">
    <div class="legend"><span class="hint">${t("research.treeTitle")}</span></div>
    <div class="research-graph-cols">${cols.join("")}</div>
  </div>`;
}
function researchLockedHtml(rs){
  // No lab yet: one focused CTA + a short teaser of what the lab unlocks —
  // NOT the full tech tree greyed out (UI audit #16 "grey wall of locks").
  // Teasers come from the curated surface catalog (first three), never the
  // whole node set. The CTA routes to the village lab plot (the workshop slot
  // renderLabSlotPreview already builds through).
  const catalog=(rs&&Array.isArray(rs.catalog))?rs.catalog.slice(0,3):[];
  const unlocks=catalog.map(entry=>{
    const key=String(entry.research_key||"");
    return `<li class="research-locked-unlock" data-testid="research-locked-unlock">
      <span class="research-tree-icon">${researchTechIcon(key)}</span>
      <span class="research-locked-unlock-name">${escHtml(researchTechLabel(entry))}</span>
    </li>`;
  }).join("");
  const unlocksBlock=unlocks?`<div class="research-locked-unlocks-label">${escHtml(t("research.lockedUnlocksLabel"))}</div>
    <ul class="research-locked-unlocks" data-testid="research-locked-unlocks">${unlocks}</ul>`:"";
  return `<div class="research-locked" data-testid="research-locked">
    <div class="research-locked-art" aria-hidden="true">🔬</div>
    <div class="research-locked-title">${escHtml(t("research.lockedTitle"))}</div>
    <div class="research-locked-lead">${escHtml(t("research.lockedLead"))}</div>
    ${unlocksBlock}
    <button type="button" class="btn gold research-locked-cta" data-testid="research-locked-cta" onclick="closeGameModal&&closeGameModal();switchTab('village');setTimeout(function(){if(window.selectBuildingPlot)selectBuildingPlot('workshop')},120)">🔬 ${escHtml(t("research.buildLabCta"))}</button>
  </div>`;
}
function renderResearchPanel(){
  const rs=researchSurface();
  const panel=el("div","research-panel");
  panel.id="village-research-panel";
  panel.dataset.testid="village-research-panel";
  if(!researchHasContent(rs)){
    panel.innerHTML=`<div class="panelhead panelhead-v6"><h2>${t("research.panelTitle")}</h2></div>
      <div class="rs" style="color:var(--ink3);font-size:12px;line-height:1.4">${t("research.deferredHint")}</div>`;
    return panel;
  }
  // No Research Lab yet -> focused locked hero, one CTA, no grey wall of locks.
  if(rs&&!rs.has_lab&&!rs.research_active){
    panel.innerHTML=`<div class="panelhead panelhead-v6"><h2>${t("research.panelTitle")}</h2></div>
      ${researchLockedHtml(rs)}`;
    return panel;
  }
  let queueHtml="";
  if(rs.research_active&&rs.active_key){
    const lbl=researchTechLabel({label_key:"research."+rs.active_key,research_key:rs.active_key,name:rs.active_key});
    const eta=Math.max(0,Number(rs.ticks_left)||0);
    const dur=Math.max(1,Number(rs.active_duration_ticks)||eta||1);
    const pct=eta>0?Math.max(5,Math.min(95,Math.round((dur-eta)/dur*100))):100;
    queueHtml=`<div class="research-queue" data-testid="research-queue-active">
      <span class="chip ok">${t("research.inProgress")}</span>
      <b>${escHtml(lbl)}</b>
      ${eta?`<span class="hint"> · ${t("research.eta",{n:eta})}</span>`:""}
      ${researchProgressBarHtml(pct,t("research.eta",{n:eta}))}
    </div>`;
  } else if(!rs.has_lab){
    queueHtml=`<div class="rs" style="color:var(--ink2);font-size:12px">${t("research.needLab")}</div>`;
  } else {
    queueHtml=`<div class="rs" style="color:var(--ink3);font-size:12px">${t("research.idleHint")}</div>`;
  }
  const treeNodes=(Array.isArray(rs.tree)&&rs.tree.length)?rs.tree:(Array.isArray(rs.catalog)?rs.catalog:[]);
  const graphHtml=treeNodes.length?renderResearchGraph(treeNodes):"";
  const rowsHtml=treeNodes.length?renderResearchTreeRows(treeNodes):"";
  panel.innerHTML=`<div class="panelhead panelhead-v6"><h2>${t("research.panelTitle")}</h2>
    ${rs.completed_count?`<span class="hint">${t("research.completedCount",{n:rs.completed_count})}</span>`:""}
    ${rs.tree_node_count?`<span class="hint"> · ${t("research.treeNodeCount",{n:rs.tree_node_count})}</span>`:""}
    </div>${queueHtml}${graphHtml}${rowsHtml}`;
  return panel;
}
function openResearchPanel(){
  if(typeof renderResearchPanel==="function") S._showResearchInspector=true;
  S.selectedBuilding=null;
  if(typeof renderInspectorPanel==="function") renderInspectorPanel();
  const rail=document.getElementById("attentionRail");
  if(rail&&rail.classList.contains("rail-collapsed")) rail.classList.remove("rail-collapsed");
  if(S.useLegacyStrips){
    switchTab("village");
    setTimeout(()=>{
      const el=document.getElementById("village-research-panel");
      if(el){
        el.classList.add("research-panel-highlight");
        el.scrollIntoView({behavior:"smooth",block:"nearest"});
        setTimeout(()=>el.classList.remove("research-panel-highlight"),1800);
      }
    },60);
  }
}
/* Research Hall — reachable nav entry to the tech tree, and the visible
   expedition<->research loop (master_loop_v1): expeditions earn keys, research
   sharpens expeditions/dungeons. Reuses renderResearchPanel; no new mechanic. */
function researchLoopBannerHtml(){
  return `<div class="research-loop" data-testid="research-loop">
    <span class="research-loop-text">${escHtml(t("research.loopLine"))}</span>
    <button type="button" class="btn sm research-loop-cta" data-testid="research-open-expeditions" onclick="closeGameModal();if(window.openExpeditionHallModal)openExpeditionHallModal()">🧭 ${escHtml(t("research.openExpeditions"))}</button>
  </div>`;
}
// Research is a PANEL in the persistent frame, not a fullscreen modal.
function renderResearchPanelPage(){
  const view=$("#view"); if(!view) return;
  const panel=(typeof renderResearchPanel==="function")?renderResearchPanel():null;
  const treeHtml=panel?panel.outerHTML:`<div class="hint">${escHtml(t("research.deferredHint"))}</div>`;
  const root=el("div","research-page panel typo-premium");
  root.dataset.testid="research-panel-page";
  root.innerHTML=`<div class="panelhead"><h2>${escHtml(t("research.hallTitle"))}</h2></div>
    <div class="research-hall" data-testid="research-hall">${researchLoopBannerHtml()}${treeHtml}</div>`;
  view.innerHTML=""; view.appendChild(root);
}
function openResearchHallModal(){
  // Back-compat entry point: route to the panel instead of a modal.
  if(typeof switchTab==="function") switchTab("research");
}

// Round 11 R11-5 (owner: "seznam vidíš, ale nic nejde zkoumat"). Wire the
// missing UI entry to RESEARCH_START. Backend already accepts this command
// (game/mvp/commands.py:331) — we just never sent it.
async function doResearchStart(techId){
  const tid=String(techId||"").trim();
  if(!tid){ toast(t("research.startErr",{msg:"missing_tech_id"}),true); return; }
  if(busyGate()) return; S.busy=true;
  try{
    const r=await apiPost("/api/game/command",{
      type:"RESEARCH_START",
      payload:{tech_id:tid},
    });
    if(r && (r.ok!==false)){
      toast(t("research.startedToast",{tech:tid}));
      // P1-1b: research turns active in status only on the NEXT tick —
      // acknowledge the start instantly in the Active Orders dock.
      if(typeof registerPendingOrder==="function"){
        const lbl=(typeof researchTechLabel==="function")
          ? researchTechLabel({label_key:"research."+tid,research_key:tid,name:tid}) : tid;
        registerPendingOrder("research", tid, lbl);
      }
      // R13-B-FIX: eager poll so research panel + HUD cost drop reflect
      // within ~1 tick instead of the 1200ms setTimeout fallback.
      if(typeof pollSchedulerNow==="function") pollSchedulerNow();
      setTimeout(()=>refresh(true),1200);
    } else {
      const reason=(r&&(r.error||r.reason))||"unknown";
      toast(t("research.startErr",{msg:reason}),true);
    }
  }catch(e){
    toast(t("research.startErr",{msg:e.message||"error"}),true);
  }finally{ S.busy=false; }
}
window.doResearchStart=doResearchStart;
window.renderResearchPanelPage=renderResearchPanelPage;
window.openResearchHallModal=openResearchHallModal;
window.openResearchPanel=openResearchPanel;
