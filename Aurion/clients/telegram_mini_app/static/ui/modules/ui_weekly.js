// UI Weekly Module: weekly chest window (optional, config-gated)
// KROK 176: "Longer arc" reward loop to reduce churn between daily sessions.
//
// Contract:
// - Reads weekly_quest from /api/game/state (if present).
// - Claims via POST /api/game/weekly/claim (idempotent server-side).

(function(){
  function _safeInt(v, d){
    const n = parseInt(v, 10);
    return Number.isFinite(n) ? n : (d||0);
  }

  window.__ui_weekly_loadWeeklyQuest = async function loadWeeklyQuest(){
    const pid = (typeof uiGetPlayerId === 'function') ? uiGetPlayerId() : (typeof playerId === 'function' ? playerId() : "");
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);

    const url = hasInit ? `/api/game/state` : `/api/game/state?player_id=${encodeURIComponent(pid)}`;
    const r = await apiGet(url);

    const card = window.__AURION_$("weeklyQuestCard");
    const statusEl = window.__AURION_$("weeklyQuestStatus");
    const progressEl = window.__AURION_$("weeklyQuestProgress");
    const actionsEl = window.__AURION_$("weeklyQuestActions");

    if (!card || !statusEl) return r;

    try{
      const d = (r && r.status === 200 && r.data) ? r.data : null;
      const wq = (d && d.weekly_quest && typeof d.weekly_quest === 'object') ? d.weekly_quest : null;

      if (!wq || wq.enabled === false){
        card.style.display = "none";
        return r;
      }

      card.style.display = "block";

      const title = String(wq.title || "Weekly Chest");
      const desc = String(wq.description || "Earn points all week and claim a chest.");
      const progress = _safeInt(wq.progress, 0);
      const target = Math.max(1, _safeInt(wq.target, 1));
      const done = progress >= target;
      const reward = (wq.reward && typeof wq.reward === 'object') ? wq.reward : {};
      const rewardText = [];
      for (const k of ["wood","clay","iron","food"]){
        const v = _safeInt(reward[k], 0);
        if (v > 0) rewardText.push(`${v}${k[0].toUpperCase()}`);
      }
      const rewardDisplay = rewardText.length ? rewardText.join(", ") : "None";

      statusEl.innerHTML = `
        <div style="font-weight:800; margin-bottom:4px;">${escapeHtml(title)}</div>
        <div style="opacity:.85; margin-top:4px;">${escapeHtml(desc)}</div>
        <div style="opacity:.9; margin-top:6px; font-weight:800; color:var(--accent);">Chest: ${escapeHtml(rewardDisplay)}</div>
      `;

      if (progressEl){
        const percent = Math.min(100, Math.floor((progress / target) * 100));
        progressEl.innerHTML = `
          <div class="small" style="margin-bottom:4px;">Progress: ${progress}/${target} points</div>
          <progress value="${percent}" max="100" style="width:100%;"></progress>
        `;
      }

      if (actionsEl){
        if (done){
          actionsEl.innerHTML = `<button data-action="weekly-claim" style="margin-top:4px; padding:4px 8px;">Claim Weekly Chest (${escapeHtml(rewardDisplay)})</button>`;
        } else {
          actionsEl.innerHTML = `
            <div class="small" style="opacity:.8;">
              Earn points by playing: raids, dungeons, market trades, DAO votes.
            </div>
          `;
        }
      }

      if (!window.__ui_weekly_listeners_added){
        window.__ui_weekly_listeners_added = true;
        document.addEventListener('click', async (ev)=>{
          const btn = ev.target && ev.target.closest ? ev.target.closest('button[data-action="weekly-claim"]') : null;
          if (!btn) return;
          ev.preventDefault();
          ev.stopPropagation();
          if (typeof window.__ui_weekly_claimWeeklyQuest === 'function'){
            await window.__ui_weekly_claimWeeklyQuest();
          }
        });
      }

    }catch(e){
      statusEl.textContent = "Error loading weekly quest: " + e;
    }

    return r;
  };

  window.__ui_weekly_claimWeeklyQuest = async function claimWeeklyQuest(){
    const pid = (typeof uiGetPlayerId === 'function') ? uiGetPlayerId() : (typeof playerId === 'function' ? playerId() : "");
    const req = (typeof reqId === 'function') ? reqId("weekly_claim") : ("weekly_claim");
    const r = await apiPost("/api/game/weekly/claim", { player_id: pid, client_request_id: req });
    show("weeklyQuestOut", r);

    if (r && r.status === 200){
      if (typeof uiShowBanner === 'function') uiShowBanner('ok', 'Weekly chest claimed!');
      if (typeof refreshAll === 'function') await refreshAll();
      if (typeof window.__ui_weekly_loadWeeklyQuest === 'function') await window.__ui_weekly_loadWeeklyQuest();
    } else {
      if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Failed to claim weekly chest');
    }
    return r;
  };

  window.__ui_weekly_refresh = async function refreshWeekly(status){
    // status arg unused; weekly reads from /api/game/state for simplicity
    if (typeof window.__ui_weekly_loadWeeklyQuest === 'function'){
      return await window.__ui_weekly_loadWeeklyQuest();
    }
    return null;
  };

  window.loadWeeklyQuest = window.__ui_weekly_loadWeeklyQuest;
  window.claimWeeklyQuest = window.__ui_weekly_claimWeeklyQuest;
})();
