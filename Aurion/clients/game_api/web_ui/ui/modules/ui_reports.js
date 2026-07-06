// UI Reports Module: replay first (KROK 43)

function __ui_reports__sortedKeys(obj) {
  if (!obj || typeof obj !== 'object') return [];
  return Object.keys(obj).sort();
}

function __ui_reports__sumNumbers(obj) {
  let s = 0;
  if (!obj || typeof obj !== 'object') return 0;
  for (const k of __ui_reports__sortedKeys(obj)) {
    const v = Number(obj[k] || 0);
    if (Number.isFinite(v)) s += v;
  }
  return s;
}

function __ui_reports__formatTopItems(obj, maxItems) {
  const items = [];
  if (!obj || typeof obj !== 'object') return { items, more: 0 };
  for (const k of __ui_reports__sortedKeys(obj)) {
    const v = Number(obj[k] || 0);
    if (!(Number.isFinite(v) && v > 0)) continue;
    items.push([String(k), v]);
  }
  // Deterministic order: value desc, key asc
  items.sort((a, b) => {
    if (b[1] !== a[1]) return b[1] - a[1];
    return a[0] < b[0] ? -1 : (a[0] > b[0] ? 1 : 0);
  });
  const head = items.slice(0, maxItems);
  return { items: head, more: Math.max(0, items.length - head.length) };
}

function __ui_reports__extractOutcome(report) {
  const battleReport = (report && (report.battle_report || report)) || {};
  const loot = battleReport.loot || report.loot || {};
  const losses = report.losses || battleReport.losses || {};
  const attackerLosses = report.attacker_losses || battleReport.attacker_losses || {};
  const defenderLosses = report.defender_losses || battleReport.defender_losses || {};

  // Prefer explicit attacker/defender, otherwise single losses bucket.
  const lossesA = (attackerLosses && typeof attackerLosses === 'object' && Object.keys(attackerLosses).length > 0)
    ? attackerLosses
    : (losses.attacker && typeof losses.attacker === 'object' ? losses.attacker : losses);
  const lossesD = (defenderLosses && typeof defenderLosses === 'object' && Object.keys(defenderLosses).length > 0)
    ? defenderLosses
    : (losses.defender && typeof losses.defender === 'object' ? losses.defender : {});

  const lootTop = __ui_reports__formatTopItems(loot, 4);
  const lossATop = __ui_reports__formatTopItems(lossesA, 4);
  const lossDTop = __ui_reports__formatTopItems(lossesD, 4);

  const lootSum = __ui_reports__sumNumbers(loot);
  const lossASum = __ui_reports__sumNumbers(lossesA);
  const lossDSum = __ui_reports__sumNumbers(lossesD);

  return {
    loot,
    lossesA,
    lossesD,
    lootTop,
    lossATop,
    lossDTop,
    lootSum,
    lossASum,
    lossDSum,
  };
}

function __ui_reports__renderReplayOutcomeHud(report) {
  const hud = window.__AURION_$('replayOutcomeHud');
  if (!hud) return;
  const out = __ui_reports__extractOutcome(report || {});
  const parts = [];

  if (out.lootSum > 0) {
    const lootItems = out.lootTop.items.map(([k, v]) => `${escapeHtml(k)}:${escapeHtml(String(v))}`);
    const more = out.lootTop.more > 0 ? ` +${out.lootTop.more} more` : '';
    parts.push(`<div><b>Loot</b>: ${escapeHtml(lootItems.join(' '))}${escapeHtml(more)} <span style="opacity:.75">(sum ${escapeHtml(String(out.lootSum))})</span></div>`);
  }

  if (out.lossASum > 0 || out.lossDSum > 0) {
    const aItems = out.lossATop.items.map(([k, v]) => `${escapeHtml(k)}:${escapeHtml(String(v))}`);
    const dItems = out.lossDTop.items.map(([k, v]) => `${escapeHtml(k)}:${escapeHtml(String(v))}`);
    const aMore = out.lossATop.more > 0 ? ` +${out.lossATop.more} more` : '';
    const dMore = out.lossDTop.more > 0 ? ` +${out.lossDTop.more} more` : '';
    parts.push(`<div><b>Losses</b>: you ${escapeHtml(String(out.lossASum))}${escapeHtml(aMore)} | enemy ${escapeHtml(String(out.lossDSum))}${escapeHtml(dMore)}</div>`);
    if (aItems.length > 0) parts.push(`<div style="opacity:.85">You: ${escapeHtml(aItems.join(' '))}</div>`);
    if (dItems.length > 0) parts.push(`<div style="opacity:.85">Enemy: ${escapeHtml(dItems.join(' '))}</div>`);
  }

  if (parts.length === 0) {
    hud.style.display = 'none';
    hud.innerHTML = '';
    return;
  }

  hud.innerHTML = parts.join('');
  hud.style.display = '';
}

function __ui_reports__isHighlightKey(k) {
  const s = String(k || '').toLowerCase();
  return (
    s.includes('shard') ||
    s.includes('key') ||
    s.includes('premium') ||
    s.includes('token') ||
    s.includes('gem')
  );
}

function __ui_reports__getReplayOverlayPref() {
  let raw = '';
  try { raw = String(localStorage.getItem('aurion.ui.replay_overlay_visible.v1') || ''); } catch (_e) { raw = ''; }
  // default visible unless explicitly disabled
  return raw !== '0';
}

window.__ui_reports_setReplayOverlayVisible = function __ui_reports_setReplayOverlayVisible(isVisible) {
  const v = isVisible ? '1' : '0';
  try { localStorage.setItem('aurion.ui.replay_overlay_visible.v1', v); } catch (_e) {}
  const el = window.__AURION_$('replayOutcomeOverlay');
  if (!el) return;
  if (!el.innerHTML || String(el.innerHTML).trim() === '') {
    el.style.display = 'none';
    return;
  }
  el.style.display = isVisible ? '' : 'none';
};

function __ui_reports__renderReplayOutcomeOverlay(report) {
  const el = window.__AURION_$('replayOutcomeOverlay');
  if (!el) return;

  const out = __ui_reports__extractOutcome(report || {});
  const lootPairs = out.lootTop.items;
  const highlights = [];
  for (const [k, v] of lootPairs) {
    if (__ui_reports__isHighlightKey(k)) highlights.push([k, v]);
  }
  highlights.sort((a, b) => {
    if (b[1] !== a[1]) return b[1] - a[1];
    return a[0] < b[0] ? -1 : (a[0] > b[0] ? 1 : 0);
  });

  const lootShort = lootPairs.map(([k, v]) => `${escapeHtml(k)}:${escapeHtml(String(v))}`).join(' ');
  const highlightShort = highlights.slice(0, 4).map(([k, v]) => `${escapeHtml(k)}:${escapeHtml(String(v))}`).join(' ');

  const hasAny = (out.lootSum > 0) || (out.lossASum > 0) || (out.lossDSum > 0);
  if (!hasAny) {
    el.style.display = 'none';
    el.innerHTML = '';
    return;
  }

  const rows = [];
  const title = '<div style="display:flex; align-items:center; justify-content:space-between; gap:10px;">'
    + '<div><b>Outcome overlay</b> <span style="opacity:.7">(sticky)</span></div>'
    + '<div style="opacity:.7">Replay</div>'
    + '</div>';
  rows.push(title);

  if (out.lootSum > 0) {
    rows.push(`<div style="margin-top:4px;"><b>Loot</b>: ${lootShort} <span style="opacity:.75">(sum ${escapeHtml(String(out.lootSum))})</span></div>`);
  }
  rows.push(`<div style="margin-top:2px;"><b>Losses</b>: you ${escapeHtml(String(out.lossASum))} | enemy ${escapeHtml(String(out.lossDSum))}</div>`);

  if (highlightShort) {
    rows.push(`<div style="margin-top:2px; opacity:.85;"><b>Highlights</b>: ${highlightShort}</div>`);
  }

  el.innerHTML = rows.join('');
  el.style.display = __ui_reports__getReplayOverlayPref() ? '' : 'none';
}

window.__ui_reports_setReplayOutcome = function __ui_reports_setReplayOutcome(report) {
  __ui_reports__renderReplayOutcomeHud(report);
  __ui_reports__renderReplayOutcomeOverlay(report);
};

// KROK 43: Open report - always opens replay first
window.__ui_reports_openReport = async function openReportById(reportId) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  
  try {
    // Load report
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit 
      ? `/api/game/reports/${encodeURIComponent(reportId)}`
      : `/api/game/reports/${encodeURIComponent(reportId)}?player_id=${encodeURIComponent(pid)}`;
    const r = await apiGet(url);
    
    if (!(r && r.status === 200 && r.data)) {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Failed to load report');
      }
      return;
    }
    
    const report = r.data.report || r.data;
    const replayRef = report.replay_ref || report.battle_replay?.replay_ref;
    
    // KROK 43: Always open replay first
    if (replayRef && typeof loadReplay === 'function') {
      // Set replay ID
      const replayIdEl = window.__AURION_$("replayId");
      if (replayIdEl) replayIdEl.value = String(replayRef);
      
      // Load replay
      await loadReplay();

      // v192: Replay micro-HUD (Outcome summary) inside replay panel
      window.__ui_reports_setReplayOutcome(report);
      
      // Show replay panel
      const replayPanel = window.__AURION_$("replayPanel");
      if (replayPanel) replayPanel.style.display = "";
    }
    
    // KROK 61: Show losses per unit type after battle report
    const reportOut = window.__AURION_$("reportOut");
    if (reportOut) {
      let reportHtml = '<div style="margin-bottom:12px;">';
      
      // KROK 115: After-action recap - summary box at top
      const battleReport = report.battle_report || report;
      const dungeonTactics = battleReport.dungeon_tactics || {};
      const choice = dungeonTactics.choice || "";
      const loot = battleReport.loot || report.loot || {};
      const keyConsumed = report.key_consumed || false;
      const losses = report.losses || battleReport.attacker_losses || {};
      const totalLosses = Object.values(losses).reduce((sum, v) => sum + Number(v || 0), 0);
      
      if (choice || totalLosses > 0 || Object.values(loot).some(v => Number(v || 0) > 0) || keyConsumed) {
        reportHtml += '<div style="padding:10px; border:2px solid #7ee787; border-radius:8px; background:rgba(126,231,135,0.1); margin-bottom:10px;">';
        reportHtml += '<div style="font-weight:700; color:#7ee787; margin-bottom:6px; font-size:14px;">📊 After-Action Recap</div>';
        
        if (choice) {
          const choiceNames = { "breach": "BREACH", "hold": "HOLD", "gamble": "GAMBLE", "cautious": "CAUTIOUS", "brutal": "BRUTAL", "balanced": "BALANCED" };
          reportHtml += `<div style="margin-bottom:4px; color:#7ee787; font-size:13px;"><b>You chose:</b> ${escapeHtml(choiceNames[choice] || choice.toUpperCase())}</div>`;
        }
        
        if (totalLosses > 0) {
          reportHtml += `<div style="margin-bottom:4px; color:#7ee787; font-size:13px;"><b>Losses:</b> ${totalLosses} units</div>`;
        }
        
        const lootList = [];
        if (Number(loot.wood || 0) > 0) lootList.push(`W:${loot.wood}`);
        if (Number(loot.clay || 0) > 0) lootList.push(`C:${loot.clay}`);
        if (Number(loot.iron || 0) > 0) lootList.push(`I:${loot.iron}`);
        if (Number(loot.food || 0) > 0) lootList.push(`F:${loot.food}`);
        if (lootList.length > 0) {
          reportHtml += `<div style="margin-bottom:4px; color:#7ee787; font-size:13px;"><b>Loot:</b> ${escapeHtml(lootList.join(' '))}</div>`;
        }
        
        if (keyConsumed) {
          reportHtml += `<div style="margin-bottom:4px; color:#fa0; font-size:13px;"><b>Key consumed:</b> yes</div>`;
        }
        
        reportHtml += '</div>';
      }
      
      // KROK 110: Loss narrative - show pain message and lost villagers FIRST (no scrolling)
      // Pain messages (KROK 87)
      if (report.pain_messages || (report.battle_report && report.battle_report.pain_messages)) {
        const pain = report.pain_messages || (report.battle_report && report.battle_report.pain_messages) || {};
        if (pain.attacker || pain.defender) {
          reportHtml += '<div style="padding:10px; border:2px solid #a33; border-radius:8px; background:rgba(255,100,100,0.15); margin-bottom:10px;">';
          reportHtml += '<div style="font-weight:700; color:#faa; margin-bottom:6px; font-size:14px;">💔 Loss Story</div>';
          if (pain.attacker) {
            reportHtml += `<div style="margin-bottom:4px; color:#faa; font-size:13px;">${escapeHtml(pain.attacker)}</div>`;
          }
          if (pain.defender) {
            reportHtml += `<div style="margin-bottom:4px; color:#faa; font-size:13px;">${escapeHtml(pain.defender)}</div>`;
          }
          reportHtml += '</div>';
        }
      }
      
      // Lost villager names (KROK 88)
      if (report.lost_villager_names || (report.battle_report && report.battle_report.lost_villager_names)) {
        const names = report.lost_villager_names || (report.battle_report && report.battle_report.lost_villager_names) || {};
        const attackerNames = names.attacker || [];
        const defenderNames = names.defender || [];
        if (attackerNames.length > 0 || defenderNames.length > 0) {
          reportHtml += '<div style="padding:10px; border:2px solid #a33; border-radius:8px; background:rgba(255,100,100,0.15); margin-bottom:10px;">';
          reportHtml += '<div style="font-weight:700; color:#faa; margin-bottom:6px; font-size:14px;">👥 Lost Villagers</div>';
          if (attackerNames.length > 0) {
            reportHtml += `<div style="margin-bottom:4px; color:#faa; font-size:13px;"><b>Attacker:</b> ${escapeHtml(attackerNames.join(', '))}</div>`;
          }
          if (defenderNames.length > 0) {
            reportHtml += `<div style="margin-bottom:4px; color:#faa; font-size:13px;"><b>Defender:</b> ${escapeHtml(defenderNames.join(', '))}</div>`;
          }
          reportHtml += '</div>';
        }
      }
      
      // KROK 61: Display losses per unit type if available
      if (report.losses && typeof report.losses === 'object') {
        const catalog = (typeof window.__ui_state_unitCatalog === 'function') 
          ? window.__ui_state_unitCatalog(window.__lastStatus || {}) 
          : {};
        
        reportHtml += '<div style="padding:8px; border:1px solid #a33; border-radius:6px; background:rgba(255,100,100,0.1); margin-bottom:8px;">';
        reportHtml += '<div style="font-weight:600; color:#faa; margin-bottom:4px;">Losses:</div>';
        
        let hasLosses = false;
        for (const [unitType, count] of Object.entries(report.losses)) {
          if (Number(count) > 0) {
            hasLosses = true;
            const unitInfo = catalog[unitType] || { name: unitType };
            const displayName = unitInfo.name || unitType;
            reportHtml += `<div class="small" style="margin-bottom:2px;">${escapeHtml(displayName)}: ${Number(count)}</div>`;
          }
        }
        
        if (hasLosses) {
          reportHtml += '<div class="small" style="margin-top:6px; padding-top:6px; border-top:1px solid rgba(255,100,100,0.3); color:#faa;">Replacements begin regenerating (1/hour)</div>';
        } else {
          reportHtml += '<div class="small" style="opacity:.7;">No losses</div>';
        }
        reportHtml += '</div>';
      }
      
      // KROK 61: Show wounded count if available (UI-only marker for now)
      if (report.wounded && Number(report.wounded) > 0) {
        reportHtml += `<div style="padding:6px; border:1px solid #fa0; border-radius:4px; background:rgba(255,200,0,0.1); margin-bottom:8px; color:#fa0; font-size:12px;"><b>Wounded:</b> ${Number(report.wounded)}</div>`;
      }
      
      // (KROK 110: Pain messages and lost villagers moved to top - see above)
      
      // KROK 63: Show dropped items if player lost
      if (typeof window.__ui_gear_showDroppedItems === 'function') {
        const droppedHtml = window.__ui_gear_showDroppedItems(report);
        if (droppedHtml) {
          reportHtml += droppedHtml;
        }
      }

      // P153: Next step box (questline-driven) - close the loop.
      // Purpose: after the player sees proof, immediately show "what next".
      try {
        const qd = (window.__lastQuestsData && typeof window.__lastQuestsData === 'object') ? window.__lastQuestsData : null;
        const qItems = Array.isArray(window.__lastQuestsItems) ? window.__lastQuestsItems : [];
        let next = null;
        const activeId = qd && (qd.active_quest_id || qd.activeQuestId || qd.active) ? String(qd.active_quest_id || qd.activeQuestId || qd.active) : '';
        if (activeId) {
          for (let i = 0; i < qItems.length; i++) {
            const it = qItems[i];
            if (!it || typeof it !== 'object') continue;
            const id = String(it.quest_id || it.id || '');
            if (id === activeId && !it.done && !it.claimed) { next = it; break; }
          }
        }
        if (!next) {
          for (let i = 0; i < qItems.length; i++) {
            const it = qItems[i];
            if (!it || typeof it !== 'object') continue;
            if (!it.done && !it.claimed) { next = it; break; }
          }
        }
        if (next) {
          const title2 = String(next.title || next.quest_id || next.id || 'Next');
          const desc2 = String(next.description || '').trim();
          const cta2 = (next.cta && typeof next.cta === 'object') ? next.cta : {};
          const lbl2 = String(cta2.label || 'Go');
          const act2 = String(cta2.action || '');
          const js2 = act2
            ? `try{ if(window.__ui_map_executeCtaAction){ window.__ui_map_executeCtaAction(${JSON.stringify(act2)}); } else if(window.uiSetTab && act2.startsWith('tab:')){ uiSetTab(act2.slice(4)); } else { refreshAll(); } }catch(e){ refreshAll(); }`
            : 'refreshAll();';
          const js2b64 = (typeof btoa === 'function') ? btoa(unescape(encodeURIComponent(String(js2 || '')))) : '';
          reportHtml += '<div style="padding:10px; border:2px solid #58a6ff; border-radius:8px; background:rgba(88,166,255,0.10); margin:10px 0;">';
          reportHtml += '<div style="font-weight:700; color:#58a6ff; margin-bottom:6px; font-size:14px;">➡️ Next Step</div>';
          reportHtml += `<div style="margin-bottom:6px; color:#c9d1d9; font-size:13px;"><b>${escapeHtml(title2)}</b></div>`;
          if (desc2) reportHtml += `<div style="margin-bottom:8px; color:#c9d1d9; font-size:12px; opacity:.9;">${escapeHtml(desc2)}</div>`;
          reportHtml += `<button class="btn" style="padding:8px 10px;" data-action="reports-nextstep" data-js="${escapeHtml(js2)}">${escapeHtml(lbl2)}</button>`;
          reportHtml += '</div>';
        }
      } catch(e) {}
      
      // Show full JSON report (DEV mode or collapsed)
      const isDev = (typeof uiGetMode === 'function' ? uiGetMode() : 'play') === 'dev';
      if (isDev) {
        reportHtml += '<details><summary style="cursor:pointer; margin-bottom:4px;">Full Report JSON</summary>';
        reportHtml += '<pre style="font-size:10px; overflow:auto; max-height:300px; padding:8px; background:rgba(0,0,0,0.3); border-radius:4px;">';
        reportHtml += escapeHtml(JSON.stringify(report, null, 2));
        reportHtml += '</pre></details>';
      } else {
        reportHtml += '<details style="margin-top:8px;"><summary style="cursor:pointer; font-size:11px; opacity:.7;">Show full report</summary>';
        reportHtml += '<pre style="font-size:10px; overflow:auto; max-height:200px; padding:8px; background:rgba(0,0,0,0.3); border-radius:4px;">';
        reportHtml += escapeHtml(JSON.stringify(report, null, 2));
        reportHtml += '</pre></details>';
      }
      
      reportHtml += '</div>';
      reportOut.innerHTML = reportHtml;
    }
    


    // P149: Remember that the player actually opened this report (player-belief signal).
    try {
      const rid = String(reportId || '');
      if (rid) window.localStorage.setItem('aurion_last_report_opened_' + String(pid || ''), rid);
    } catch(e) {}

    // P153: After-action -> immediately pull quests so the next step is visible.
    try {
      if (typeof window.__ui_quests_loadQuests === 'function') {
        await window.__ui_quests_loadQuests('tutorial_v2');
      }
    } catch(e) {}

    // P153: Make map Mission panel reflect the next quest right after report is opened.
    try { if (typeof window.__ui_map_updateMissionPanel === 'function') window.__ui_map_updateMissionPanel(); } catch(e) {}
    // Switch to reports tab
    if (typeof travianTab === 'function') {
      travianTab("reports");
    }
  } catch(e) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Report open error: ' + e);
    }
  }
};

// KROK 44: Replay controls
window.__ui_reports_initReplayControls = function initReplayControls() {
  const playBtn = window.__AURION_$("replayPlayBtn");
  const pauseBtn = window.__AURION_$("replayPauseBtn");
  const stepBtn = window.__AURION_$("replayStepBtn");
  const speedSelect = window.__AURION_$("replaySpeedSelect");
  
  if (playBtn) {
    playBtn.onclick = () => {
      window.__replayPlaying = true;
      if (window.__replayInterval) clearInterval(window.__replayInterval);
      const speed = Number(speedSelect?.value || 1);
      window.__replayInterval = setInterval(() => {
        if (typeof replayNext === 'function') replayNext();
      }, 1000 / speed);
    };
  }
  
  if (pauseBtn) {
    pauseBtn.onclick = () => {
      window.__replayPlaying = false;
      if (window.__replayInterval) {
        clearInterval(window.__replayInterval);
        window.__replayInterval = null;
      }
    };
  }
  
  if (stepBtn) {
    stepBtn.onclick = () => {
      if (typeof replayNext === 'function') replayNext();
    };
  }
  
  if (speedSelect) {
    speedSelect.onchange = () => {
      if (window.__replayPlaying && window.__replayInterval) {
        clearInterval(window.__replayInterval);
        const speed = Number(speedSelect.value || 1);
        window.__replayInterval = setInterval(() => {
          if (typeof replayNext === 'function') replayNext();
        }, 1000 / speed);
      }
    };
  }
};

// Initialize replay controls on load
if (typeof document !== 'undefined' && document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => {
    if (typeof window.__ui_reports_initReplayControls === 'function') {
      window.__ui_reports_initReplayControls();
    }
  });
} else {
  if (typeof window.__ui_reports_initReplayControls === 'function') {
    window.__ui_reports_initReplayControls();
  }
}

// KROK 82: Extract replay highlights (significant moments)
window.__ui_reports_extractHighlights = function extractReplayHighlights(replay) {
  try {
    if (!replay || typeof replay !== 'object') return [];
    
    const highlights = [];
    const phases = replay.phases || [];
    let firstBloodFound = false;
    let maxLossPhase = null;
    let maxLossCount = 0;
    
    for (let phaseIdx = 0; phaseIdx < phases.length; phaseIdx++) {
      const phase = phases[phaseIdx];
      if (!phase || typeof phase !== 'object') continue;
      
      const events = phase.events || [];
      const phaseId = String(phase.id || phaseIdx);
      
      for (const event of events) {
        if (!event || typeof event !== 'object') continue;
        
        const eventType = String(event.type || "");
        
        // First blood: first unit losses
        if (!firstBloodFound && eventType === "combat_resolved") {
          const losses = event.losses || {};
          const attackerLosses = losses.attacker || {};
          const defenderLosses = losses.defender || {};
          
          let totalLosses = 0;
          for (const count of Object.values(attackerLosses)) {
            totalLosses += Number(count || 0);
          }
          for (const count of Object.values(defenderLosses)) {
            totalLosses += Number(count || 0);
          }
          
          if (totalLosses > 0) {
            highlights.push({
              tag: "first_blood",
              label: "First Blood",
              phase: phaseId,
              tick: Number(replay.tick || 0),
              description: `${totalLosses} units lost in ${phaseId}`
            });
            firstBloodFound = true;
          }
        }
        
        // Spell cast
        if (eventType === "spell_cast") {
          const spell = String(event.spell || "");
          highlights.push({
            tag: "spell_cast",
            label: "Spell Cast",
            phase: phaseId,
            tick: Number(replay.tick || 0),
            description: `Spell: ${spell} in ${phaseId}`
          });
        }
        
        // Track biggest loss phase
        if (eventType === "combat_resolved") {
          const losses = event.losses || {};
          const attackerLosses = losses.attacker || {};
          const defenderLosses = losses.defender || {};
          
          let phaseLosses = 0;
          for (const count of Object.values(attackerLosses)) {
            phaseLosses += Number(count || 0);
          }
          for (const count of Object.values(defenderLosses)) {
            phaseLosses += Number(count || 0);
          }
          
          if (phaseLosses > maxLossCount) {
            maxLossCount = phaseLosses;
            maxLossPhase = phaseId;
          }
        }
      }
    }
    
    // Add biggest loss phase highlight
    if (maxLossPhase && maxLossCount > 0) {
      highlights.push({
        tag: "biggest_loss",
        label: "Biggest Loss",
        phase: maxLossPhase,
        tick: Number(replay.tick || 0),
        description: `${maxLossCount} units lost in ${maxLossPhase}`
      });
    }
    
    return highlights;
  } catch(e) {
    return [];
  }
};

// KROK 82: Render replay highlights in UI
window.__ui_reports_renderHighlights = function renderReplayHighlights(replay) {
  try {
    const highlights = window.__ui_reports_extractHighlights(replay);
    if (highlights.length === 0) return "";
    
    let html = '<div style="margin-top:12px; padding:8px; border:1px solid rgba(126,231,135,0.3); border-radius:6px; background:rgba(126,231,135,0.1);">';
    html += '<div style="font-weight:600; color:#7ee787; margin-bottom:6px;">Highlights:</div>';
    html += '<div style="display:flex; flex-direction:column; gap:4px;">';
    
    for (const hl of highlights) {
      const icon = hl.tag === "first_blood" ? "🩸" : hl.tag === "spell_cast" ? "✨" : hl.tag === "dungeon_tactic" ? "⚔️" : "💥";
      html += `<div class="small" style="display:flex; align-items:center; gap:6px;">`;
      html += `<span>${icon}</span>`;
      html += `<span style="font-weight:600;">${escapeHtml(hl.label)}:</span>`;
      html += `<span style="opacity:.85;">${escapeHtml(hl.description)}</span>`;
      // KROK 94: Add CTA button for significant moments
      if (hl.phase && hl.tag !== "dungeon_tactic") {
        html += `<button data-action="replay-jump-phase" data-phase="${escapeHtml(hl.phase)}" style="margin-left:8px; font-size:10px; padding:2px 6px;">Jump to turn</button>`;
      }
      html += `</div>`;
    }
    
    html += '</div></div>';
    return html;
  } catch(e) {
    return "";
  }
};

// Global wrapper
window.openReportById = window.__ui_reports_openReport;

// Attach event listeners (no inline onclick)
if (!window.__ui_reports_listeners_added) {
  window.__ui_reports_listeners_added = true;
  document.addEventListener('click', async (ev) => {
    const btn = ev.target && ev.target.closest ? ev.target.closest('button[data-action]') : null;
    if (!btn) return;
    const action = String(btn.getAttribute('data-action') || '').trim();
    if (!action) return;
    
    
    if (action === 'reports-nextstep') {
      ev.preventDefault();
      ev.stopPropagation();
      const jsb64 = String(btn.getAttribute('data-jsb64') || '');
      if (jsb64) {
        try {
          const js = decodeURIComponent(escape(atob(jsb64)));
          if (js) { (new Function(js))(); }
        } catch (e) { try { if (typeof refreshAll === 'function') refreshAll(); } catch (e2) {} }
      } else {
        try { if (typeof refreshAll === 'function') refreshAll(); } catch (e) {}
      }
      return;
    }

if (action === 'replay-jump-phase') {
      ev.preventDefault();
      ev.stopPropagation();
      const phase = String(btn.getAttribute('data-phase') || '');
      if (phase && typeof jumpToPhase === 'function') {
        jumpToPhase(phase);
      }
    }
  });
}

// 627: export proof panel — fetches /api/game/export and renders human-readable status into #exportProofPanel
async function loadExportProof() {
  try {
    const resp = await fetch('/api/game/export?stage=MVP_READY', { headers: { Accept: 'application/json' } });
    const data = await resp.json();
    const panel = document.getElementById('exportProofPanel');
    if (panel) {
      if (data && data.schema === 'game_export_response_v1') {
        const sha = String(data.bundle_sha256 || '').substring(0, 12);
        panel.textContent = `[export] ${data.stage || 'MVP_READY'} verified — bundle_sha=${sha}... ✓`;
      } else {
        const err = String((data && (data.error || data.reason)) || 'not ready');
        panel.textContent = `[export] proof not ready — ${err}`;
      }
      panel.style.display = 'block';
    }
    return data;
  } catch (e) { return null; }
}

// 626: mafia status panel — fetches /api/game/mafia and renders into #mafiaStatusPanel
async function loadMafiaStatus(playerId) {
  if (!playerId) return null;
  try {
    const url = `/api/game/mafia?player_id=${encodeURIComponent(String(playerId))}`;
    const resp = await fetch(url, { headers: { Accept: 'application/json' } });
    if (!resp.ok) return null;
    const data = await resp.json();
    const panel = document.getElementById('mafiaStatusPanel');
    if (panel) {
      const tick = String(data.tick != null ? data.tick : '?');
      const ops = Array.isArray(data.ops) ? data.ops.length : 0;
      panel.textContent = `[mafia] tick=${tick} ops=${ops}`;
      panel.style.display = 'block';
    }
    return data;
  } catch (e) { return null; }
}

// 619: after-action report panel — fetches /api/game/last_action_report and renders into #lastActionReportPanel
async function loadLastActionReport(playerId) {
  if (!playerId) return null;
  try {
    const url = `/api/game/last_action_report?player_id=${encodeURIComponent(String(playerId))}`;
    const resp = await fetch(url, { headers: { Accept: 'application/json' } });
    if (!resp.ok) return null;
    const data = await resp.json();
    const panel = document.getElementById('lastActionReportPanel');
    if (panel) {
      const at = String(data.action_type || '?');
      const st = String(data.status || '?');
      const sm = String(data.summary || '');
      const nextHint = String(data.next_hint || '');
      // v12 UI contract: last_action_report.next_hint must have a visible home.
      // This keeps the player in a "what next" loop after build/travel/report actions.
      panel.textContent = `[${at}] ${st} — ${sm}${nextHint ? ' | Next: ' + nextHint : ''}`;
      panel.style.display = 'block';
    }
    return data;
  } catch (e) {
    return null;
  }
}