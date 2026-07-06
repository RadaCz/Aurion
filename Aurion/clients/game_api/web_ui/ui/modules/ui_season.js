// UI Season Module: season summary + claim rewards
// KROK 17.3: Season UI minimum

// Helper functions (if not available globally)
if (typeof escapeHtml === 'undefined') {
  window.escapeHtml = function escapeHtml(s) {
    if (typeof s !== 'string') s = String(s || '');
    const div = document.createElement('div');
    div.textContent = s;
    return div.innerHTML;
  };
}

// Load season summary
window.__ui_season_loadSummary = async function loadSeasonSummary() {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/season` : `/api/game/season?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  const out = window.__AURION_$("seasonOut");
  
  // KROK 33: Render season progress bar
  if (out && r && r.status === 200 && r.data) {
    try {
      const season = r.data.season || r.data;
      const seasonId = season.season_id || season.id || "?";
      const currentTick = Number(season.current_tick || season.tick || 0);
      const endTick = Number(season.end_tick || season.max_tick || 1000);
      const progress = endTick > 0 ? Math.min(100, Math.floor((currentTick / endTick) * 100)) : 0;
      
      let html = `<div style="font-weight:600; margin-bottom:8px;">Season: ${escapeHtml(String(seasonId))}</div>`;
      html += `<div class="small" style="margin-bottom:4px;">Progress: ${currentTick}/${endTick} ticks</div>`;
      html += `<progress value="${progress}" max="100" style="width:100%;"></progress>`;
      
      // Next reward milestone if available
      if (season.next_milestone_tick) {
        const nextMilestone = Number(season.next_milestone_tick);
        const ticksToMilestone = Math.max(0, nextMilestone - currentTick);
        html += `<div class="small" style="margin-top:6px; opacity:.85;">Next milestone: ${ticksToMilestone} ticks</div>`;
      }
      
      out.innerHTML = html;
    } catch(e) {
      show("seasonOut", r);
    }
  } else if (out) {
    show("seasonOut", r);
  }
  return r;
};

// Load static season content pack (daily/weekly loops)
window.__ui_season_loadContentPack = async function loadSeasonContentPack() {
  const out = window.__AURION_$("seasonContentOut");
  if (!out) return null;
  const r = await apiGet("/api/game/season/content");
  if (!r || r.status !== 200 || !r.data) {
    out.innerHTML = "";
    return r;
  }
  try {
    const d = r.data;
    const daily = Array.isArray(d.daily) ? d.daily : [];
    const weekly = Array.isArray(d.weekly) ? d.weekly : [];
    let html = `<div style="margin-top:10px; font-weight:600;">Content loops</div>`;
    html += `<div class="small" style="opacity:.85; margin:4px 0 8px;">Daily + weekly goals are deterministic and season-scoped.</div>`;
    if (daily.length) {
      html += `<div style="margin-top:6px; font-weight:600;">Daily</div>`;
      html += `<ul class="small" style="margin:6px 0 0 18px;">`;
      for (const it of daily.slice(0, 8)) {
        const name = escapeHtml(String(it.name || it.id || "daily"));
        const desc = escapeHtml(String(it.desc || ""));
        html += `<li><span style="font-weight:600;">${name}</span> <span style="opacity:.85;">${desc}</span></li>`;
      }
      html += `</ul>`;
    }
    if (weekly.length) {
      html += `<div style="margin-top:10px; font-weight:600;">Weekly</div>`;
      html += `<ul class="small" style="margin:6px 0 0 18px;">`;
      for (const it of weekly.slice(0, 8)) {
        const name = escapeHtml(String(it.name || it.id || "weekly"));
        const desc = escapeHtml(String(it.desc || ""));
        html += `<li><span style="font-weight:600;">${name}</span> <span style="opacity:.85;">${desc}</span></li>`;
      }
      html += `</ul>`;
    }
    out.innerHTML = html;
  } catch (e) {
    out.innerHTML = "";
  }
  return r;
};

// Claim season rewards
window.__ui_season_claimRewards = async function claimSeasonRewards() {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const req = reqId("season_claim");
  const r = await apiPost("/api/game/season/claim", {
    player_id: pid,
    client_request_id: req
  });
  show("seasonOut", r);
  
  if (r && r.status === 200) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('ok', 'Season rewards claimed!');
    }
  } else {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Failed to claim season rewards');
    }
  }
  
  await refreshAll();
  await loadSeasonSummary();
  return r;
};

// KROK 26: Unified refresh entrypoint
window.__ui_season_refresh = async function refreshSeason(status) {
  await loadSeasonSummary();
  await loadSeasonContentPack();
  return true;
};
