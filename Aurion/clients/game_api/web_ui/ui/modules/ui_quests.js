// UI Quests Module: quest render + gating
// Extracted from ui_core_impl.js for modularity (B4)

// KROK 14.1: Get active quest step (single step model for UI)
window.__ui_quests_getActiveQuestStep = function uiGetActiveQuestStep(state) {
  if (!state || typeof state !== 'object') return null;
  
  const village = state.village || {};
  const buildings = village.buildings || {};
  const troops = state.troops || {};
  const reports = Array.isArray(state.reports_recent) ? state.reports_recent : [];
  const events = Array.isArray(state.events_recent) ? state.events_recent : [];
  
  // Quest steps in order (PLAY mode)
  const steps = [
    {
      id: "q1_village",
      title: "Create Your Village",
      desc: "Start your journey by creating your first village.",
      cta_label: "Create Village",
      // CTA must be actionable: attempt to create village via exported helper.
      // Fallback: just open the Village tab.
      cta_action: () => {
        try {
          if (typeof window.createVillageNow === 'function') {
            window.createVillageNow();
            return;
          }
        } catch (e) {}
        try { travianTab("village"); } catch (e) {}
      },
      done_predicate: () => !!(state.village_id || village.id),
      reward_preview: "50 food"
    },
    {
      id: "q2_farm",
      title: "Build a Farm",
      desc: "Your village needs food production. Build a farm to start generating resources.",
      cta_label: "Build Farm",
      cta_action: () => { try { travianTab("village"); } catch(e) {} },
      done_predicate: () => Number(buildings.farm || 0) >= 1,
      reward_preview: "50 wood"
    },
    {
      id: "q3_militia",
      title: "Train 10 Militia",
      desc: "Protect your village! Train at least 10 militia units.",
      cta_label: "Train Militia",
      cta_action: () => { try { travianTab("village"); } catch(e) {} },
      done_predicate: () => Number(troops.militia || 0) >= 10,
      reward_preview: "30 wood, 30 clay"
    },
    {
      id: "q4_attack_t1",
      title: "Attack NPC Tier 1",
      desc: "Time for your first battle! Attack an NPC village (Tier 1 - Easy loot).",
      cta_label: "Attack NPC",
      cta_action: () => { try { travianTab("map"); } catch(e) {} },
      done_predicate: () => {
        const hasT1Win = reports.some(r => {
          const tier = r.npc_tier || (r.battle_replay && r.battle_replay.npc_tier);
          return tier === 1 && (r.outcome && r.outcome.winner === "attacker" || r.winner === "attacker");
        });
        return hasT1Win || events.some(e => e.type === 'BATTLE_RESOLVE' && e.npc_tier === 1);
      },
      reward_preview: "60 food, 60 iron"
    },
    {
      id: "q5_open_report",
      title: "Open Battle Report",
      desc: "Review your battle results. Open the latest battle report.",
      cta_label: "Open Reports",
      cta_action: () => { try { travianTab("reports"); loadReports(false); } catch(e) {} },
      done_predicate: () => {
        // Check if player has opened a report (simplified: if reports exist, assume opened)
        return reports.length > 0;
      },
      reward_preview: "None (tutorial)"
    },
    {
      id: "q6_open_replay",
      title: "Watch Battle Replay",
      desc: "See how your battle unfolded. Open the replay of your latest victory.",
      cta_label: "Open Replay",
      cta_action: () => { try { travianTab("reports"); loadReplay(); } catch(e) {} },
      done_predicate: () => {
        // Simplified: if reports exist with replay_ref, assume opened
        return reports.some(r => r.replay_ref || (r.battle_replay && r.battle_replay.replay_ref));
      },
      reward_preview: "None (tutorial)"
    },
    {
      id: "q7_scout",
      title: "Scout an Empty Tile",
      desc: "Explore the world! Use a scout to reveal information about an empty tile.",
      cta_label: "Scout Tile",
      cta_action: () => { try { travianTab("map"); } catch(e) {} },
      done_predicate: () => {
        return events.some(e => e.type === 'SCOUT_COMPLETE' || e.type === 'SCOUT_RESOLVED');
      },
      reward_preview: "Scout experience"
    },
    {
      id: "q8_alliance",
      title: "Join an Alliance",
      desc: "Team up with other players! Join or create an alliance.",
      cta_label: "Go to Alliance",
      cta_action: () => { try { travianTab("more"); travianMore("alliance"); } catch(e) {} },
      done_predicate: () => {
        const alliance = state.alliance || {};
        return !!(alliance.alliance_id || alliance.id);
      },
      reward_preview: "30 iron, 30 wood"
    },
    {
      id: "q9_market",
      title: "Create a Market Offer",
      desc: "Trade resources with other players. Create your first market offer.",
      cta_label: "Go to Market",
      cta_action: () => { try { travianTab("more"); travianMore("market"); } catch(e) {} },
      done_predicate: () => {
        return events.some(e => e.type === 'MARKET_OFFER_CREATED' || e.type === 'MARKET_CREATE');
      },
      reward_preview: "40 clay, 40 wood"
    },
    {
      id: "q10_season",
      title: "View Season Summary",
      desc: "Check the season leaderboard and prepare for the end of season rewards.",
      cta_label: "View Season",
      cta_action: () => { try { travianTab("season"); } catch(e) {} },
      done_predicate: () => {
        // Simplified: if season data exists, assume viewed
        return !!(state.season || state.season_summary);
      },
      reward_preview: "Season rewards"
    },
    {
      id: "q7_alliance",
      title: "Join an Alliance",
      desc: "Team up with other players! Join or create an alliance.",
      cta_label: "Go to Alliance",
      cta_action: () => { try { travianTab("more"); travianMore("alliance"); } catch(e) {} },
      done_predicate: () => {
        const alliance = state.alliance || {};
        return !!(alliance.alliance_id || alliance.id || alliance.tag);
      },
      reward_preview: "30 iron, 30 wood"
    },
    {
      id: "q8_market",
      title: "Create a Market Offer",
      desc: "Trade resources with other players. Create your first market offer.",
      cta_label: "Go to Market",
      cta_action: () => { try { travianTab("more"); travianMore("market"); } catch(e) {} },
      done_predicate: () => {
        return events.some(e => e.type === 'MARKET_OFFER_CREATED' || e.type === 'MARKET_CREATE');
      },
      reward_preview: "40 clay, 40 wood"
    },
    {
      id: "q9_season",
      title: "View Season Summary",
      desc: "Check the season leaderboard and prepare for the end of season rewards.",
      cta_label: "View Season",
      cta_action: () => { 
        try { 
          travianTab("more"); 
          travianMore("season");
          // Mark as viewed
          window.localStorage.setItem('aurion.season_viewed', '1');
        } catch(e) {} 
      },
      done_predicate: () => {
        // Check UI marker
        return window.localStorage.getItem('aurion.season_viewed') === '1' || !!(state.season || state.season_summary);
      },
      reward_preview: "Season rewards"
    },
    {
      id: "q10_dao",
      title: "Vote on a DAO Proposal",
      desc: "Participate in governance! Vote on a DAO proposal.",
      cta_label: "Go to DAO",
      cta_action: () => { 
        try { 
          travianTab("more"); 
          travianMore("dao");
          // Mark as voted if vote succeeds (handled in ui_dao.js)
        } catch(e) {} 
      },
      done_predicate: () => {
        // Check UI marker or events
        return window.localStorage.getItem('aurion.dao_voted') === '1' || events.some(e => e.type === 'DAO_VOTE' || e.type === 'PROPOSAL_VOTED');
      },
      reward_preview: "Governance participation"
    },
    {
      id: "q11_research",
      title: "Start First Research",
      desc: "Advance your technology! Start your first research project.",
      cta_label: "Go to Research",
      cta_action: () => { 
        try { 
          travianTab("more"); 
          // Research is in More menu (if exists) or Village
          if (typeof loadResearch === 'function') loadResearch();
        } catch(e) {} 
      },
      done_predicate: () => {
        const research = state.research || {};
        const current = research.current || {};
        const completed = research.completed || [];
        return !!(current.tech_id || completed.length > 0) || events.some(e => e.type === 'RESEARCH_START' || e.type === 'RESEARCH_COMPLETE');
      },
      reward_preview: "Research bonus"
    }
  ];
  
  // Find first incomplete step
  for (const step of steps) {
    if (!step.done_predicate()) {
      return step;
    }
  }
  
  // All steps done
  return {
    id: "complete",
    title: "All Quests Complete!",
    desc: "Congratulations! You've completed the tutorial. Continue exploring the world.",
    cta_label: "Explore Map",
    cta_action: () => { try { travianTab("map"); } catch(e) {} },
    done_predicate: () => true,
    reward_preview: "Continue playing"
  };
};

// KROK 3.2: Quest loading function
window.__ui_quests_loadQuests = async function loadQuests(questline) {
  const pid = playerId();
  const questlineParam = questline ? `&questline=${encodeURIComponent(questline)}` : '';
  const r = await apiGet(`/api/game/quests?player_id=${encodeURIComponent(pid)}${questlineParam}`);
  const out = window.__AURION_$("questsOut");
  const raw = window.__AURION_$("questsRaw");
  if (raw) raw.textContent = JSON.stringify(r, null, 2);
  if (!(out && r && r.status === 200 && r.data && Array.isArray(r.data.items))) {
    if (out) out.textContent = JSON.stringify(r, null, 2);
    return r;
  }

  // Cache latest quests for other UI modules (map mission rail, HUD).
  // UI-only state: does not affect truth, determinism, or server behavior.
  try {
    if (r && r.status === 200 && r.data && typeof r.data === 'object') {
      window.__lastQuestsData = r.data;
      window.__lastQuestsItems = Array.isArray(r.data.items) ? r.data.items : [];
    }
  } catch(e) {}

  const items = r.data.items;
  const activeQuestId = r.data.active_quest_id || null;
  
  // Render "Next Step" panel if active quest exists
  if (activeQuestId && typeof window.__ui_quests_renderNextStep === 'function') {
    const activeQuest = items.find(q => String(q.id || q.quest_id || "") === String(activeQuestId));
    if (activeQuest) {
      window.__ui_quests_renderNextStep(activeQuest, r.data);
    }
  }
  
  const beta = [];
  const other = [];
  const tutorial = [];
  for (const q of items) {
    const qid = String(q.quest_id || "");
    if (qid.startsWith("t2_")) tutorial.push(q);
    else if (qid.startsWith("qB")) beta.push(q);
    else other.push(q);
  }

  function rewardStr(rewardObj){
    const ro = (rewardObj && typeof rewardObj === "object") ? rewardObj : {};
    const keys = Object.keys(ro);
    if (!keys.length) return "(none)";
    return keys.map(k => `${k}:${ro[k]}`).join(", ");
  }

  function renderList(list, title){
    let html = `<div class='travianCard' style='margin-top:8px;'>`;
    html += `<h3 style='margin:0 0 6px 0;'>${escapeHtml(title)}</h3>`;
    for (const q of list) {
      const qid = String(q.quest_id || "").trim();
      const title = String(q.title || qid);
      const done = !!q.done;
      const claimed = !!q.claimed;
      const canClaim = done && !claimed;
      const status = claimed ? "CLAIMED" : done ? "DONE" : "OPEN";
      const statusCls = claimed ? "pill" : done ? "pill" : "pill";
      const rw = rewardStr(q.reward);
      html += `<div style='display:flex; align-items:flex-start; gap:10px; padding:8px 0; border-top:1px solid #eee;'>`;
      html += `<div style='min-width:72px;'><span class='${statusCls}'>${escapeHtml(status)}</span></div>`;
      html += `<div style='flex:1; min-width:0;'>`;
      html += `<div><b>${escapeHtml(title)}</b></div>`;
      html += `<div class='small' style='opacity:.8; margin-top:2px;'>${escapeHtml(String(q.description || ""))}</div>`;
      html += `<div class='small' style='opacity:.7; margin-top:4px;'>Reward: ${escapeHtml(rw)}</div>`;
      if (canClaim) {
        html += `<button data-action="quest-claim" data-quest-id="${escapeHtml(qid)}" style='margin-top:6px; padding:4px 8px;'>Claim Reward</button>`;
      }
      html += `</div></div>`;
    }
    html += `</div>`;
    return html;
  }

  let html = "";
  if (tutorial.length) html += renderList(tutorial, "Tutorial Quests");
  if (beta.length) html += renderList(beta, "Beta Quests");
  if (other.length) html += renderList(other, "Other Quests");
  if (!html) html = "<div class='small'>No quests available.</div>";
  out.innerHTML = html;
  return r;
};

// Render "Next Step" panel (Tutorial Questline v2)
window.__ui_quests_renderNextStep = function renderNextStep(activeQuest, questData) {
  const panel = window.__AURION_$("nextStepPanel");
  if (!panel) return;
  
  if (!activeQuest || activeQuest.done || activeQuest.claimed) {
    panel.style.display = 'none';
    return;
  }
  
  panel.style.display = '';
  const title = String(activeQuest.title || 'Next Step');
  const description = String(activeQuest.description || '');
  const cta = activeQuest.cta || {};
  const ctaLabel = String(cta.label || 'Continue');
  const ctaAction = String(cta.action || 'noop');
  const progress = activeQuest.progress || {};
  const have = Number(progress.have || 0);
  const need = Number(progress.need || 0);
  
  let html = '<div style="padding:12px; border:1px solid rgba(126,231,135,0.3); border-radius:8px; background:rgba(126,231,135,0.1);">';
  html += `<div style="font-weight:600; color:#7ee787; margin-bottom:8px;">📋 ${escapeHtml(title)}</div>`;
  if (description) {
    html += `<div class="small" style="opacity:.9; margin-bottom:8px;">${escapeHtml(description)}</div>`;
  }
  if (need > 0) {
    const progressPercent = Math.min(100, Math.floor((have / need) * 100));
    html += `<div class="small" style="margin-bottom:4px;">Progress: ${have}/${need}</div>`;
    html += `<progress value="${progressPercent}" max="100" style="width:100%; height:6px; margin-bottom:8px;"></progress>`;
  }
  html += `<button data-action="quest-cta" data-cta="${escapeHtml(ctaAction)}" style="font-size:12px; padding:6px 12px; background:#7ee787; color:#000; border:none; border-radius:4px; cursor:pointer;">${escapeHtml(ctaLabel)}</button>`;
  html += '</div>';
  
  panel.innerHTML = html;
  
  // Bind click handler (event delegation)
  const btn = panel.querySelector('button[data-action="quest-cta"]');
  if (btn) {
    btn.addEventListener('click', async function() {
      const action = btn.getAttribute('data-cta') || '';
      if (action.startsWith('tab:')) {
        const tabName = action.replace('tab:', '');
        try {
          if (typeof travianTab === 'function') {
            travianTab(tabName);
          }
          if (tabName === 'season_meta' && typeof travianMore === 'function') {
            travianMore('season');
          }
          // Emit UI ping for season views
          if (tabName === 'season_meta') {
            const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
            try {
              await apiPost('/api/game/ui/ping', {
                player_id: pid,
                type: 'UI_SEASON_META_VIEW'
              });
            } catch(e) {
              // Best-effort: don't fail if ping fails
            }
          }
        } catch(e) {
          if (typeof uiDoctorLog === 'function') uiDoctorLog("quest CTA tab action failed: " + e);
        }
      } else if (action.startsWith('api:')) {
        const endpoint = action.replace('api:', '');
        // Open debug modal (if exists)
        if (typeof uiShowBanner === 'function') {
          uiShowBanner('info', 'API endpoint: ' + endpoint);
        }
      }
      // noop: do nothing
    });
  }
};

// KROK 14.3: Render quest panel (single step only)
window.__ui_quests_renderQuestPanel = function renderQuestPanel(state) {
  const panel = window.__AURION_$('firstQuestPanel');
  if (!panel) return;
  
  const step = (typeof window.__ui_quests_getActiveQuestStep === 'function') 
    ? window.__ui_quests_getActiveQuestStep(state) 
    : null;
  
  if (!step) {
    panel.style.display = 'none';
    return;
  }
  
  panel.style.display = '';
  const statusEl = window.__AURION_$('questStatus');
  const actionsEl = window.__AURION_$('questActions');
  
  if (statusEl) {
    statusEl.innerHTML = `
      <div style="font-weight:600; margin-bottom:4px;">${escapeHtml(step.title)}</div>
      <div style="opacity:.85; margin-top:4px;">${escapeHtml(step.desc)}</div>
      <div style="opacity:.7; margin-top:6px; font-size:11px;">Reward: ${escapeHtml(step.reward_preview)}</div>
    `;
  }
  
  if (actionsEl) {
    const btn = document.createElement('button');
    btn.textContent = step.cta_label;
    btn.onclick = () => {
      try {
        if (typeof step.cta_action === 'function') step.cta_action();
      } catch(e) {
        if (typeof uiDoctorLog === 'function') uiDoctorLog("quest CTA action failed: " + e);
      }
    };
    actionsEl.innerHTML = '';
    actionsEl.appendChild(btn);
  }
};

// KROK 8: Quest claim handler
window.__ui_quests_claimQuest = async function claimQuest(questId) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const qid = String(questId || "").trim();
  if (!qid) return;
  const req = reqId(`quest_${qid}`);
  
  if (typeof uiDoctorLog === 'function') {
    uiDoctorHeader("claimQuest");
    uiDoctorKV("quest_id", qid);
    uiDoctorKV("player_id", pid);
  }
  
  const r = await apiPost("/api/game/quests/claim", {
    player_id: pid,
    quest_id: qid,
    client_request_id: req
  });
  
  if (typeof uiDoctorLog === 'function') {
    uiDoctorKV("response_status", r && r.status || "none");
    uiDoctorKV("error", r && r.data && r.data.error || "none");
  }
  
  show("statusOut", r);
  await refreshAll();
  await loadQuests();
};
