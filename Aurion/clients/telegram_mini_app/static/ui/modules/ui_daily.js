// UI Daily Module: daily quest window
// KROK 18: Daily loop UI

// Load daily quest status
window.__ui_daily_loadDailyQuest = async function loadDailyQuest() {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  // Daily quest status is part of /api/game/state
  const url = hasInit ? `/api/game/state` : `/api/game/state?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  
  const card = window.__AURION_$("dailyQuestCard");
  const statusEl = window.__AURION_$("dailyQuestStatus");
  const progressEl = window.__AURION_$("dailyQuestProgress");
  const actionsEl = window.__AURION_$("dailyQuestActions");
  
  if (!card || !statusEl) return r;
  
  try {
    const d = (r && r.status === 200 && r.data) ? r.data : null;
    if (!d) {
      statusEl.textContent = "No daily quest data";
      return r;
    }
    
    // Extract daily quest info from state (if available)
    const dailyQuest = d.daily_quest || {};
    const questTitle = dailyQuest.title || "Complete daily objective";
    const questDesc = dailyQuest.description || "Complete your daily quest to earn rewards";
    const questProgress = Number(dailyQuest.progress || 0);
    const questTarget = Number(dailyQuest.target || 1);
    const questDone = questProgress >= questTarget;
    const questReward = dailyQuest.reward || {};
    
    // KROK 30: Visible rewards display
    const rewardWood = Number(questReward.wood || 0);
    const rewardClay = Number(questReward.clay || 0);
    const rewardIron = Number(questReward.iron || 0);
    const rewardFood = Number(questReward.food || 0);
    const rewardText = [];
    if (rewardWood > 0) rewardText.push(`${rewardWood}W`);
    if (rewardClay > 0) rewardText.push(`${rewardClay}C`);
    if (rewardIron > 0) rewardText.push(`${rewardIron}I`);
    if (rewardFood > 0) rewardText.push(`${rewardFood}F`);
    const rewardDisplay = rewardText.length > 0 ? rewardText.join(", ") : "None";
    
    statusEl.innerHTML = `
      <div style="font-weight:600; margin-bottom:4px;">${escapeHtml(questTitle)}</div>
      <div style="opacity:.85; margin-top:4px;">${escapeHtml(questDesc)}</div>
      <div style="opacity:.9; margin-top:6px; font-weight:600; color:var(--accent);">Reward: ${escapeHtml(rewardDisplay)}</div>
    `;
    
    if (progressEl) {
      const percent = questTarget > 0 ? Math.min(100, Math.floor((questProgress / questTarget) * 100)) : 0;
      progressEl.innerHTML = `
        <div class="small" style="margin-bottom:4px;">Progress: ${questProgress}/${questTarget}</div>
        <progress value="${percent}" max="100" style="width:100%;"></progress>
      `;
    }
    
    if (actionsEl) {
      if (questDone) {
        actionsEl.innerHTML = `<button data-action="daily-claim" style="margin-top:4px; padding:4px 8px;">Claim Reward (${escapeHtml(rewardDisplay)})</button>`;
      } else {
        // KROK 30: Show CTA to go to map/village based on quest type
        let ctaAction = "";
        let ctaLabel = "Complete objective";
        if (questTitle.toLowerCase().includes("attack") || questTitle.toLowerCase().includes("npc")) {
          ctaAction = "map";
          ctaLabel = "Go to Map → Attack";
        } else if (questTitle.toLowerCase().includes("build") || questTitle.toLowerCase().includes("train")) {
          ctaAction = "village";
          ctaLabel = "Go to Village";
        }
        if (ctaAction) {
          actionsEl.innerHTML = `<button data-action="daily-navigate" data-tab="${escapeHtml(ctaAction)}" style="margin-top:4px; padding:4px 8px;">${escapeHtml(ctaLabel)}</button>`;
        } else {
          actionsEl.innerHTML = `<div class="small" style="opacity:.7;">Complete the objective to claim reward</div>`;
        }
      }
    }
    
    // Attach event listeners (no inline onclick)
    if (!window.__ui_daily_listeners_added) {
      window.__ui_daily_listeners_added = true;
      document.addEventListener('click', async (ev) => {
        const btn = ev.target && ev.target.closest ? ev.target.closest('button[data-action]') : null;
        if (!btn) return;
        const action = String(btn.getAttribute('data-action') || '').trim();
        if (!action) return;
        
        if (action === 'daily-claim') {
          ev.preventDefault();
          ev.stopPropagation();
          if (typeof window.__ui_daily_claimDailyQuest === 'function') {
            await window.__ui_daily_claimDailyQuest();
          }
        } else if (action === 'daily-navigate') {
          ev.preventDefault();
          ev.stopPropagation();
          const tab = String(btn.getAttribute('data-tab') || '');
          if (tab && typeof travianTab === 'function') {
            travianTab(tab);
          }
        }
      });
    }
  } catch(e) {
    statusEl.textContent = "Error loading daily quest: " + e;
  }
  
  return r;
};

// Claim daily quest reward
window.__ui_daily_claimDailyQuest = async function claimDailyQuest() {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const req = reqId("daily_claim");
  const r = await apiPost("/api/game/daily/claim", {
    player_id: pid,
    client_request_id: req
  });
  show("dailyQuestOut", r);
  
  // KROK 30: Show banner and refresh
  if (r && r.status === 200) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('ok', 'Daily reward claimed!');
    }
    await refreshAll();
    // Quest panel will switch to next step automatically
    if (typeof window.__ui_daily_loadDailyQuest === 'function') {
      await window.__ui_daily_loadDailyQuest();
    }
  } else {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Failed to claim daily reward');
    }
  }
  return r;
};

// KROK 26: Unified refresh entrypoint
window.__ui_daily_refresh = async function refreshDaily(status) {
  if (typeof window.__ui_daily_loadDailyQuest === 'function') {
    return await window.__ui_daily_loadDailyQuest();
  }
  return null;
};

// Global wrapper for onclick handlers
window.claimDailyQuest = window.__ui_daily_claimDailyQuest;
window.loadDailyQuest = window.__ui_daily_loadDailyQuest;
