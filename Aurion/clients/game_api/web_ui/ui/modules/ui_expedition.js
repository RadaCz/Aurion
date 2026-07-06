// UI Expedition Module: text-based D&D adventure (KROK 92)
// KROK 92: Expedition = text story and choices, NOT tactical combat

// Start expedition from village
window.__ui_expedition_start = async function startExpedition(expeditionId) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const status = window.__lastStatus || {};
  const villageId = status.village_id || (status.village && status.village.id) || "";
  
  if (!villageId) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'No village');
    }
    return;
  }
  
  // KROK 112: Check fatigue before starting expedition
  const fatigue = Number(status.fatigue || status.expedition_fatigue || 0);
  if (fatigue >= 5) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', `High fatigue (${fatigue}) - expeditions disabled. Rest required.`);
    }
    return;
  }
  
  try {
    const r = await apiPost("/api/game/command", {
      player_id: pid,
      type: "EXPEDITION",
      payload: {
        expedition_id: String(expeditionId || ""),
        village_id: String(villageId)
      },
      client_request_id: reqId(`expedition_${expeditionId}`)
    });
    
    if (r && r.status === 200) {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('ok', 'Expedition started!');
      }
      // Start monitoring
      await monitorExpedition(expeditionId);
    } else {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Failed to start expedition');
      }
    }
    
    await refreshAll();
  } catch(e) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Expedition error: ' + e);
    }
  }
};

// KROK 42: Monitor expedition progress
window.__ui_expedition_monitor = async function monitorExpedition(expeditionId) {
  const panel = window.__AURION_$("expeditionPanel");
  if (!panel) return;
  
  panel.style.display = "";
  
  const pollInterval = setInterval(async () => {
    try {
      const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
      const r = await apiGet(`/api/game/expeditions/${encodeURIComponent(expeditionId)}?player_id=${encodeURIComponent(pid)}`);
      
      if (!(r && r.status === 200 && r.data)) {
        clearInterval(pollInterval);
        return;
      }
      
      const exp = r.data.expedition || r.data;
      const status = exp.status || "";
      const eta = exp.eta_tick || exp.arrive_tick || null;
      const currentTick = Number((r.data.world && r.data.world.tick) || 0);
      const fatigue = exp.fatigue || 0;
      const progress = exp.progress || [];
      
      let html = `<div style="font-weight:600; margin-bottom:8px;">Expedition: ${escapeHtml(expeditionId)}</div>`;
      html += `<div class="small" style="margin-bottom:4px;">Status: <code>${escapeHtml(status)}</code></div>`;
      
      if (eta && status === "TRAVELING") {
        const ticksLeft = Math.max(0, eta - currentTick);
        html += `<div class="small" style="margin-bottom:4px;">ETA: ${ticksLeft} ticks</div>`;
      }
      
      // KROK 112: Expedition fatigue CTA
      if (fatigue > 0) {
        const fatigueHigh = fatigue >= 5; // Threshold for "high fatigue"
        const restTicks = Math.ceil(fatigue / 2);
        html += `<div style="padding:8px; border:1px solid ${fatigueHigh ? '#fa0' : '#444'}; border-radius:6px; margin-bottom:8px; background:rgba(${fatigueHigh ? '255,200,0' : '0,0,0'},0.1);">`;
        html += `<div class="small" style="font-weight:600; color:${fatigueHigh ? '#fa0' : '#aaa'}; margin-bottom:4px;">Fatigue: ${fatigue}</div>`;
        if (fatigueHigh) {
          html += `<div class="small" style="color:#fa0; margin-bottom:6px;">⚠ High fatigue - expeditions disabled</div>`;
          html += `<div class="small" style="opacity:.8; margin-bottom:6px;">Rest: Wait ${restTicks} ticks for fatigue to reduce, or use rest command.</div>`;
          html += `<button id="expRestInfoBtn_${expeditionId || 'default'}" style="padding:4px 8px; font-size:11px; background:rgba(255,200,0,0.2); border:1px solid #fa0; color:#fa0; border-radius:4px;">Rest Info</button>`;
        } else {
          html += `<div class="small" style="opacity:.7;">Fatigue is manageable</div>`;
        }
        html += `</div>`;
      }
      
      // KROK 121: Expedition rewards - always show reward (even on fail)
      if (status === "COMPLETED" || status === "RESOLVED" || status === "FAILED") {
        const rewards = exp.rewards || exp.outcome || {};
        const loot = rewards.loot || {};
        const hasLoot = Object.values(loot).some(v => Number(v || 0) > 0);
        
        html += `<div style="padding:8px; border:1px solid ${status === 'FAILED' ? '#fa0' : '#7ee787'}; border-radius:6px; margin-top:8px; background:rgba(${status === 'FAILED' ? '255,200,0' : '126,231,135'},0.1);">`;
        html += `<div class="small" style="font-weight:600; color:${status === 'FAILED' ? '#fa0' : '#7ee787'}; margin-bottom:4px;">${status === 'FAILED' ? '⚠ Expedition Failed' : '✓ Expedition Completed'}</div>`;
        
        if (hasLoot) {
          const lootList = [];
          if (Number(loot.wood || 0) > 0) lootList.push(`W:${loot.wood}`);
          if (Number(loot.clay || 0) > 0) lootList.push(`C:${loot.clay}`);
          if (Number(loot.iron || 0) > 0) lootList.push(`I:${loot.iron}`);
          if (Number(loot.food || 0) > 0) lootList.push(`F:${loot.food}`);
          html += `<div class="small" style="color:${status === 'FAILED' ? '#fa0' : '#7ee787'}; margin-bottom:4px;"><b>Loot:</b> ${escapeHtml(lootList.join(' '))}</div>`;
        } else if (status === "FAILED") {
          html += `<div class="small" style="color:#fa0; margin-bottom:4px;">Partial reward: Small intel / fatigue only</div>`;
        }
        
        if (rewards.key_drop) {
          html += `<div class="small" style="color:#7ee787; margin-bottom:4px;">🔑 Key drop: ${escapeHtml(String(rewards.key_drop))}</div>`;
        }
        if (rewards.gear_shard) {
          html += `<div class="small" style="color:#7ee787; margin-bottom:4px;">⚔️ Gear shard: ${escapeHtml(String(rewards.gear_shard))}</div>`;
        }
        html += `</div>`;
      }
      
      if (progress.length > 0) {
        html += `<div class="small" style="font-weight:600; margin-top:8px; margin-bottom:4px;">Progress Log:</div>`;
        html += `<div style="max-height:200px; overflow:auto; padding:6px; border:1px solid #444; border-radius:4px; background:rgba(0,0,0,0.2);">`;
        for (const entry of progress.slice(-10)) {
          html += `<div class="small" style="margin-bottom:2px; opacity:.8;">${escapeHtml(String(entry))}</div>`;
        }
        html += `</div>`;
      }
      
      panel.innerHTML = html;
      
      // KROK 112: Attach event listener to Rest Info button (no inline onclick)
      if (fatigue >= 5) {
        const restBtnId = `expRestInfoBtn_${expeditionId || 'default'}`;
        const restBtn = window.__AURION_$ ? window.__AURION_$(restBtnId) : document.getElementById(restBtnId);
        if (restBtn) {
          const restTicks = Math.ceil(fatigue / 2);
          restBtn.addEventListener("click", () => {
            alert(`Rest: Wait for fatigue to reduce naturally (${restTicks} ticks) or use REST command.`);
          });
        }
      }
      
      // KROK 42: Auto-open report when completed
      if (status === "COMPLETED" || status === "RESOLVED") {
        clearInterval(pollInterval);
        const reportId = exp.report_id || exp.report_ref;
        if (reportId && typeof openReportById === 'function') {
          await openReportById(reportId);
          if (typeof travianTab === 'function') {
            travianTab("reports");
          }
        }
      }
    } catch(e) {
      clearInterval(pollInterval);
      if (panel) panel.innerHTML = '<div class="small">Error monitoring expedition: ' + escapeHtml(String(e)) + '</div>';
    }
  }, 2000); // Poll every 2 seconds
  
  // Stop after 5 minutes max
  setTimeout(() => clearInterval(pollInterval), 300000);
};

// KROK 56: Send expedition (wrapper for legacy compatibility)
window.__ui_expedition_sendExpedition = async function sendExpedition(templateKey, villageId, squad) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const st = window.__lastStatus || {};
  const heroId = (st.hero && st.hero.id) ? String(st.hero.id) : `hero_${pid}`;
  
  try {
    const r = await apiPost("/api/game/command", {
      player_id: pid,
      type: "EXPEDITION_SEND",
      payload: {
        template_key: templateKey,
        hero_id: heroId,
        village_id: villageId,
        squad: squad
      },
      client_request_id: reqId("expedition_send")
    });
    if (r && r.status === 200) {
      if (typeof uiShowBanner === 'function') uiShowBanner('ok', `Expedition ${templateKey} sent!`);
    } else {
      if (typeof uiShowBanner === 'function') uiShowBanner('error', `Failed to send expedition: ${r.data.error || "unknown"}`);
    }
    if (typeof refreshAll === 'function') refreshAll();
  } catch(e) {
    if (typeof uiShowBanner === 'function') uiShowBanner('error', `Expedition send error: ${e}`);
    if (typeof uiDoctorLog === 'function') uiDoctorLog("sendExpedition failed: " + e);
  }
};

// KROK 56: Choose expedition (wrapper for legacy compatibility)
window.__ui_expedition_choose = async function chooseExpedition(expeditionId, choiceId) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  try {
    const r = await apiPost("/api/game/command", {
      player_id: pid,
      type: "EXPEDITION_CHOOSE",
      payload: {
        expedition_id: expeditionId,
        choice_id: choiceId
      },
      client_request_id: reqId(`expedition_choose_${expeditionId}`)
    });
    if (r && r.status === 200) {
      if (typeof uiShowBanner === 'function') uiShowBanner('ok', `Choice ${choiceId} made!`);
      await window.__ui_expedition_monitor(expeditionId); // Refresh scene
    } else {
      if (typeof uiShowBanner === 'function') uiShowBanner('error', `Failed to make choice: ${r.data.error || "unknown"}`);
    }
    if (typeof refreshAll === 'function') refreshAll();
  } catch(e) {
    if (typeof uiShowBanner === 'function') uiShowBanner('error', `Expedition choice error: ${e}`);
    if (typeof uiDoctorLog === 'function') uiDoctorLog("chooseExpedition failed: " + e);
  }
};

// KROK 56: Refresh expedition list (wrapper for legacy compatibility)
window.__ui_expedition_renderExpeditionPanel = function renderExpeditionPanel(status) {
  // Keep UI resilient: this panel might not exist in some layouts.
  const el = (typeof window.__AURION_$ === 'function' ? window.__AURION_$('expeditionPanel') : null) ||
             document.getElementById('expeditionPanel');
  if (!el) return;

  // Minimal, safe rendering. Full expedition UX is handled elsewhere.
  const hint = status && (status.expedition_hint || status.expedition || null);
  if (!hint) {
    el.innerText = '(no active expedition)';
    return;
  }
  try {
    el.innerText = JSON.stringify(hint, null, 2);
  } catch (_) {
    el.innerText = '(expedition active)';
  }
};

window.__ui_expedition_refresh = async function refresh(status) {
  window.__ui_expedition_renderExpeditionPanel(status);
};

// Global wrappers
window.startExpedition = window.__ui_expedition_start;
window.monitorExpedition = window.__ui_expedition_monitor;
window.sendExpedition = window.__ui_expedition_sendExpedition;
window.chooseExpedition = window.__ui_expedition_choose;