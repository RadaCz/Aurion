// UI Dungeon Module: text-based D&D gameplay (KROK 41)
// Flow: ENTER → TEXT EVENT → CHOICE A/B/C

// KROK 124: Load last dungeon report for end-of-run summary
async function loadLastDungeonReport(x, y, callback) {
  try {
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit ? `/api/game/reports` : `/api/game/reports?player_id=${encodeURIComponent(pid)}`;
    const r = await apiGet(url);
    
    if (r && r.status === 200 && r.data) {
      const items = (r.data.items || r.data.reports || r.data || []);
      const reports = Array.isArray(items) ? items : [];
      
      // Find last dungeon report (dungeon_room or dungeon_tier present, match by coords if available)
      const dungeonReports = reports.filter(r => r && (r.dungeon_room !== undefined || r.dungeon_tier !== undefined));
      // Prefer report matching this dungeon location (KROK 131: numeric comparison to handle type mismatch)
      let matchingReport = dungeonReports.find(r => Number(r.x) === Number(x) && Number(r.y) === Number(y));
      if (!matchingReport && dungeonReports.length > 0) {
        // Otherwise take the most recent dungeon report (by tick)
        dungeonReports.sort((a, b) => (Number(b.tick || 0) - Number(a.tick || 0)));
        matchingReport = dungeonReports[0];
      }
      
      callback(matchingReport || null);
    } else {
      callback(null);
    }
  } catch(e) {
    callback(null);
  }
}

// KROK 129: Load weekly stats for badge progress
async function loadWeeklyBadgeProgress(callback) {
  try {
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit ? `/api/game/state` : `/api/game/state?player_id=${encodeURIComponent(pid)}`;
    const r = await apiGet(url);
    
    if (r && r.status === 200 && r.data) {
      const stats = r.data.stats || {};
      const weekly = stats.weekly || {};
      const thresholds = stats.weekly_thresholds || {};
      // KROK 133: Include thresholds from backend (single source of truth)
      callback({ weekly, thresholds });
    } else {
      callback({ weekly: {}, thresholds: {} });
    }
  } catch(e) {
    callback({});
  }
}

// KROK 71: Open dungeon panel from map click (combat-based)
window.__ui_dungeon_openDungeon = function openDungeon(poi, tile) {
  const panel = window.__AURION_$("dungeonPanel");
  if (!panel) return;
  
  try {
    const dungeonId = poi.id || poi.dungeon_id || "";
    const tier = Number(poi.tier || 1);
    const requiresKey = tier >= 3;
    
    // Check if player has key
    const status = window.__lastStatus || {};
    const inventory = status.inventory || {};
    const hasKey = !!(inventory.dungeon_key || inventory[`dungeon_key_tier_${tier}`]);
    
    // KROK 73: Key gate UI
    const isLocked = requiresKey && !hasKey;
    
    // Load dungeon run state
    loadDungeonRunState(tile.x, tile.y, (runState) => {
      const currentRoom = runState ? Number(runState.room || 1) : 1;
      const status = runState ? String(runState.status || "ACTIVE") : "ACTIVE";
      const isCleared = status === "CLEARED";
      const isFailed = status === "FAILED";
      
      let html = `<div style="font-weight:600; margin-bottom:8px;">Dungeon: ${escapeHtml(poi.name || dungeonId)}</div>`;
      html += `<div class="small" style="margin-bottom:4px;">Tier: ${tier}</div>`;
      html += `<div class="small" style="margin-bottom:4px;">Room: ${currentRoom} / 3</div>`;
      
      // KROK 73: Key gate message
      if (isLocked) {
        html += `<div style="padding:8px; border:1px solid #a33; border-radius:6px; margin-top:8px; background:rgba(255,100,100,0.1);">`;
        html += `<div class="small" style="color:#faa;">🔒 Requires dungeon key (Tier ${tier})</div>`;
        html += `<div class="small" style="opacity:.8; margin-top:4px;">You don't have the required key.</div>`;
        html += `</div>`;
      }
      
      if (isCleared) {
        // KROK 120: End-of-run screen after room 3
        // KROK 124: Load actual report data (async, will be populated after API call)
        html += `<div style="padding:12px; border:2px solid #7ee787; border-radius:8px; margin-top:8px; background:rgba(126,231,135,0.15);">`;
        html += `<div style="font-weight:700; color:#7ee787; margin-bottom:8px; font-size:16px;">🎉 Dungeon Cleared!</div>`;
        
        // KROK 124: Summary placeholder (will be populated with real data)
        html += `<div id="dungeonEndSummary" style="margin-top:8px; padding:8px; background:rgba(0,0,0,0.2); border-radius:4px;">`;
        html += `<div class="small" style="margin-bottom:4px;"><b>Run Summary:</b></div>`;
        html += `<div class="small" style="opacity:.9;">Loading summary...</div>`;
        html += `</div>`;
        
        // KROK 129: Weekly badge progress banner (Delver badge)
        html += `<div id="dungeonEndBadgeProgress" style="margin-top:8px; padding:8px; background:rgba(126,231,135,0.1); border:1px solid #7ee787; border-radius:6px;">`;
        html += `<div class="small" style="opacity:.8;">Loading badge progress...</div>`;
        html += `</div>`;
        
        // KROK 120: CTA buttons (KROK 123.2: no inline onclick)
        html += `<div style="display:flex; gap:6px; margin-top:10px;">`;
        html += `<button id="dungeonEndBackBtn" style="flex:1; padding:6px; background:rgba(126,231,135,0.2); border:1px solid #7ee787; color:#7ee787; border-radius:4px; font-size:12px;">Go back to map</button>`;
        html += `<button id="dungeonEndOpenReplayBtn" style="flex:1; padding:6px; background:rgba(126,231,135,0.2); border:1px solid #7ee787; color:#7ee787; border-radius:4px; font-size:12px;">Open replay</button>`;
        html += `</div>`;
        html += `</div>`;
        
        // KROK 124: Load last dungeon report and populate summary
        // KROK 129: Load weekly stats for badge progress
        loadLastDungeonReport(tile.x, tile.y, (report) => {
          const summaryEl = window.__AURION_$ ? window.__AURION_$("dungeonEndSummary") : document.getElementById("dungeonEndSummary");
          if (!summaryEl) return;
          
          let summaryHtml = `<div class="small" style="margin-bottom:4px;"><b>Run Summary:</b></div>`;
          
          if (report) {
            // KROK 128: Chosen tactic (dopamin)
            const choice = report.choice || "";
            if (choice) {
              const choiceNames = {
                "breach": "Breach",
                "hold": "Hold",
                "gamble": "Gamble"
              };
              const choiceText = choiceNames[choice.toLowerCase()] || choice.toUpperCase();
              summaryHtml += `<div class="small" style="opacity:.9; margin-bottom:4px; color:#7ee787;"><b>You chose:</b> ${escapeHtml(choiceText)}</div>`;
            }
            
            // KROK 128: Pain message (narrative punch)
            const painMessages = report.pain_messages || {};
            if (painMessages.attacker) {
              summaryHtml += `<div class="small" style="opacity:.9; margin-bottom:4px; color:#faa;"><b>Pain:</b> ${escapeHtml(String(painMessages.attacker))}</div>`;
            } else if (painMessages && typeof painMessages === 'string') {
              summaryHtml += `<div class="small" style="opacity:.9; margin-bottom:4px; color:#faa;"><b>Pain:</b> ${escapeHtml(painMessages)}</div>`;
            }
            
            // Loot
            const loot = report.loot || {};
            const lootParts = [];
            if (Number(loot.wood || 0) > 0) lootParts.push(`W:${loot.wood}`);
            if (Number(loot.clay || 0) > 0) lootParts.push(`C:${loot.clay}`);
            if (Number(loot.iron || 0) > 0) lootParts.push(`I:${loot.iron}`);
            if (Number(loot.food || 0) > 0) lootParts.push(`F:${loot.food}`);
            if (lootParts.length > 0) {
              summaryHtml += `<div class="small" style="opacity:.9; margin-bottom:4px;"><b>Loot:</b> ${escapeHtml(lootParts.join(' '))}</div>`;
            }
            
            // Losses
            const losses = report.attacker_losses || {};
            const lossParts = [];
            for (const [unit, count] of Object.entries(losses)) {
              if (Number(count) > 0) {
                lossParts.push(`${unit}:${count}`);
              }
            }
            if (lossParts.length > 0) {
              summaryHtml += `<div class="small" style="opacity:.9; margin-bottom:4px;"><b>Losses:</b> ${escapeHtml(lossParts.join(', '))}</div>`;
            }
            
            // Villager names (KROK 88, KROK 124: fix type mismatch - lost_villager_names is dict)
            const lvn = report.lost_villager_names || {};
            const villagerNames = Array.isArray(lvn) ? lvn : (lvn.attacker || []);
            if (villagerNames.length > 0) {
              summaryHtml += `<div class="small" style="opacity:.9; margin-bottom:4px;"><b>Lost villagers:</b> ${escapeHtml(villagerNames.slice(0, 5).join(', '))}${villagerNames.length > 5 ? '...' : ''}</div>`;
            }
            
            // Key consumed
            if (report.key_consumed) {
              summaryHtml += `<div class="small" style="opacity:.9; margin-bottom:4px;"><b>Key consumed:</b> Yes</div>`;
            }
            
            // Key drop / Gear shard (from inventory or report metadata)
            // Note: These might be in inventory, not report - simplified for now
            if (report.key_drop) {
              summaryHtml += `<div class="small" style="opacity:.9; margin-bottom:4px;"><b>Key drop:</b> ${escapeHtml(String(report.key_drop))}</div>`;
            }
            if (report.gear_shard) {
              summaryHtml += `<div class="small" style="opacity:.9; margin-bottom:4px;"><b>Gear shard:</b> ${escapeHtml(String(report.gear_shard))}</div>`;
            }
            
            // Store report ID for "Open replay" button
            if (report.battle_id || report.id) {
              window.__lastDungeonReportId = String(report.battle_id || report.id);
            }
          } else {
            summaryHtml += `<div class="small" style="opacity:.7;">Summary not available</div>`;
          }
          
          summaryEl.innerHTML = summaryHtml;
        });
        
        // KROK 129: Load weekly stats and show Delver badge progress
        loadWeeklyBadgeProgress((bundle) => {
          const badgeEl = window.__AURION_$ ? window.__AURION_$("dungeonEndBadgeProgress") : document.getElementById("dungeonEndBadgeProgress");
          if (!badgeEl) return;
          
          const stats = (bundle && bundle.weekly) ? bundle.weekly : {};
          const thresholds = (bundle && bundle.thresholds) ? bundle.thresholds : {};
          const dungeonClears = Number(stats.dungeon_clears || 0);
          // KROK 133: Use thresholds from backend (single source of truth)
          const threshold = Number(thresholds.dungeon_clears || 3);
          const progress = Math.min(100, (dungeonClears / threshold) * 100);
          const earned = dungeonClears >= threshold;
          
          let badgeHtml = '';
          if (earned) {
            badgeHtml = `<div class="small" style="color:#7ee787; font-weight:600;">✅ Delver badge earned! (${dungeonClears}/${threshold} clears)</div>`;
            // KROK 141: Earned event banner (dopamin)
            if (dungeonClears === threshold && typeof uiShowBanner === 'function') {
              uiShowBanner('ok', '✅ Delver badge earned!');
            }
          } else {
            badgeHtml = `<div class="small" style="color:#7ee787; margin-bottom:4px;"><b>Delver progress:</b> ${dungeonClears}/${threshold} clears</div>`;
            badgeHtml += `<div style="height:8px; background:rgba(0,0,0,0.3); border-radius:4px; overflow:hidden; margin-top:4px;">`;
            badgeHtml += `<div style="height:100%; width:${progress}%; background:#7ee787; transition:width 0.3s;"></div>`;
            badgeHtml += `</div>`;
          }
          badgeHtml += `<button id="dungeonEndViewBadgesBtn" style="margin-top:6px; padding:4px 8px; font-size:11px; background:rgba(126,231,135,0.2); border:1px solid #7ee787; color:#7ee787; border-radius:4px;">View weekly badges</button>`;
          
          badgeEl.innerHTML = badgeHtml;
          
          // Attach event listener for "View weekly badges" button
          const viewBadgesBtn = window.__AURION_$ ? window.__AURION_$("dungeonEndViewBadgesBtn") : document.getElementById("dungeonEndViewBadgesBtn");
          if (viewBadgesBtn) {
            viewBadgesBtn.addEventListener("click", () => {
              if (typeof travianTab === 'function') travianTab('season');
            });
          }
        });
      } else if (isFailed) {
        html += `<div style="padding:8px; border:1px solid #fa0; border-radius:6px; margin-top:8px; background:rgba(255,200,0,0.1);">`;
        html += `<div class="small" style="color:#fa0;">⚠ Run Failed - Start New Run</div>`;
        html += `</div>`;
      } else if (!isLocked) {
        // KROK 92: Dungeon = tactical combat, not text story
        html += `<div style="padding:8px; border:1px solid #444; border-radius:6px; margin-top:8px; background:rgba(0,0,0,0.3);">`;
        html += `<div class="small" style="font-weight:600; margin-bottom:4px;">Tactical Combat</div>`;
        html += `<div class="small" style="opacity:.9;">Room ${currentRoom}/3: Choose your tactical approach before battle.</div>`;
        html += `</div>`;
        
        // KROK 71: Squad preview (from current troops)
        const troops = status.troops || {};
        html += `<div style="margin-top:12px;"><b>Squad:</b></div>`;
        html += `<div class="small" style="margin-top:4px;">`;
        const catalog = (typeof window.__ui_state_unitCatalog === 'function') 
          ? window.__ui_state_unitCatalog(status) 
          : {};
        for (const [unitType, count] of Object.entries(troops)) {
          if (Number(count) > 0) {
            const unitInfo = catalog[unitType] || { name: unitType };
            html += `${escapeHtml(unitInfo.name || unitType)}: ${Number(count)} `;
          }
        }
        html += `</div>`;
        
        // KROK 71: Tactic selector (limited)
        html += `<div style="margin-top:12px;"><b>Tactic:</b></div>`;
        html += `<select id="dungeonTactic" style="width:100%; margin-top:4px;">`;
        const mode = (typeof uiGetMode === 'function' ? uiGetMode() : 'play');
        if (mode === 'play') {
          html += `<option value="">Default</option>`;
          html += `<option value="AGGRESSIVE_PUSH">Aggressive</option>`;
          html += `<option value="FORTIFY_DELAY">Fortify</option>`;
        } else {
          // DEV: show all tactics
          const tactics = status.tactics || status.available_tactics || [];
          html += `<option value="">Default</option>`;
          for (const tactic of tactics) {
            const tacticId = tactic.id || tactic;
            const tacticName = tactic.name || tacticId;
            html += `<option value="${escapeHtml(tacticId)}">${escapeHtml(tacticName)}</option>`;
          }
        }
        html += `</select>`;
        
                // KROK 93: Dungeon tactical choices (Breach/Hold/Gamble)
                // KROK 107: Add UI sublabels showing what each choice does
                // KROK 114: Risk preview - exact multipliers from backend contract
                // KROK 127: No inline onclick - use data attributes + event listeners
                html += `<div style="margin-top:12px;"><b>Choose Tactical Approach:</b></div>`;
                html += `<div style="display:flex; gap:6px; margin-top:6px; flex-wrap:wrap;">`;
                html += `<button class="dungeonChoiceBtn" data-x="${tile.x}" data-y="${tile.y}" data-choice="breach" id="dungeonChoiceBreach" style="flex:1; min-width:100px; background:rgba(255,100,100,0.2); border-color:rgba(255,100,100,0.5);">`;
                html += `<div style="font-weight:600;">Breach</div>`;
                html += `<div class="small" style="font-size:0.85em; opacity:0.9; font-weight:500;">damage ×1.2, losses ×1.2</div>`;
                html += `</button>`;
                html += `<button class="dungeonChoiceBtn" data-x="${tile.x}" data-y="${tile.y}" data-choice="hold" id="dungeonChoiceHold" style="flex:1; min-width:100px; background:rgba(126,231,135,0.2); border-color:rgba(126,231,135,0.5);">`;
                html += `<div style="font-weight:600;">Hold</div>`;
                html += `<div class="small" style="font-size:0.85em; opacity:0.9; font-weight:500;">losses ×0.8</div>`;
                html += `</button>`;
                html += `<button class="dungeonChoiceBtn" data-x="${tile.x}" data-y="${tile.y}" data-choice="gamble" id="dungeonChoiceGamble" style="flex:1; min-width:100px; background:rgba(255,200,0,0.2); border-color:rgba(255,200,0,0.5);">`;
                html += `<div style="font-weight:600;">Gamble</div>`;
                html += `<div class="small" style="font-size:0.85em; opacity:0.9; font-weight:500;">damage ×1.5, losses ×1.5, loot ×1.3</div>`;
                html += `</button>`;
                html += `</div>`;
      }
      
      panel.innerHTML = html;
      panel.style.display = "";
      
      // KROK 127: Attach event listeners for dungeon choice buttons (no inline onclick)
      const choiceBtns = panel.querySelectorAll(".dungeonChoiceBtn");
      choiceBtns.forEach(b => {
        b.addEventListener("click", () => {
          const x = Number(b.getAttribute("data-x"));
          const y = Number(b.getAttribute("data-y"));
          const choice = String(b.getAttribute("data-choice") || "");
          if (typeof window.__ui_dungeon_raidRoom === "function") {
            window.__ui_dungeon_raidRoom(x, y, choice);
          }
        });
      });
      
      // KROK 123.2: Attach event listeners for end-of-run buttons (no inline onclick)
      if (isCleared) {
        const backBtn = window.__AURION_$ ? window.__AURION_$("dungeonEndBackBtn") : document.getElementById("dungeonEndBackBtn");
        if (backBtn) {
          backBtn.addEventListener("click", () => {
            if (typeof travianTab === 'function') travianTab('map');
          });
        }
        
        const replayBtn = window.__AURION_$ ? window.__AURION_$("dungeonEndOpenReplayBtn") : document.getElementById("dungeonEndOpenReplayBtn");
        if (replayBtn) {
          replayBtn.addEventListener("click", () => {
            // KROK 124: Open specific dungeon report if available
            if (window.__lastDungeonReportId) {
              // Use ui_reports module function if available
              if (typeof window.__ui_reports_openReport === 'function') {
                window.__ui_reports_openReport(window.__lastDungeonReportId);
              } else if (typeof openReportById === 'function') {
                openReportById(window.__lastDungeonReportId);
              }
            }
            if (typeof travianTab === 'function') travianTab('reports');
          });
        }
      }
    });
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("openDungeon failed: " + e);
  }
};

// KROK 71: Get room flavor text
function getRoomFlavorText(room) {
  const texts = {
    1: "You enter the first chamber. Shadows dance on the walls.",
    2: "The second room is larger. Ancient runes glow faintly.",
    3: "The final chamber. A massive door blocks your path."
  };
  return texts[Number(room)] || "You explore deeper into the dungeon.";
}

// KROK 71: Load dungeon run state from backend
async function loadDungeonRunState(x, y, callback) {
  try {
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit 
      ? `/api/game/dungeon_run?x=${x}&y=${y}`
      : `/api/game/dungeon_run?x=${x}&y=${y}&player_id=${encodeURIComponent(pid)}`;
    const r = await apiGet(url);
    if (r && r.status === 200 && r.data) {
      callback(r.data.run || null);
    } else {
      callback(null);
    }
  } catch(e) {
    callback(null);
  }
}

// KROK 71: Raid dungeon room
// KROK 111: Gamble confirmation (two-step to prevent autoklik)
window.__ui_dungeon_raidRoom = async function raidDungeonRoom(x, y, choice) {
  // KROK 111: Gamble requires confirmation
  if (choice === 'gamble') {
    const confirmed = confirm(
      "Gamble: +50% damage, +50% losses, +30% loot.\n\n" +
      "High risk, high reward. Continue?"
    );
    if (!confirmed) {
      return; // User cancelled
    }
  }
  
  // Continue with original function
  return await __ui_dungeon_raidRoomImpl(x, y, choice);
};

window.__ui_dungeon_raidRoomImpl = async function raidDungeonRoomImpl(x, y, choice) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const status = window.__lastStatus || {};
  const villageId = status.village_id || (status.village && status.village.id) || "";
  
  if (!villageId) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'No village');
    }
    return;
  }
  
  try {
    // Get troops from current status
    const troops = status.troops || {};
    const troopsPayload = {};
    for (const [unitType, count] of Object.entries(troops)) {
      if (Number(count) > 0) {
        troopsPayload[unitType] = Number(count);
      }
    }
    
    if (Object.keys(troopsPayload).length === 0) {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'No troops available');
      }
      return;
    }
    
    // Get tactic
    const tacticSelect = window.__AURION_$("dungeonTactic");
    const tactic = tacticSelect ? (tacticSelect.value || "").trim() : "";
    
    const body = {
      player_id: pid,
      type: "DUNGEON_RAID",
      payload: {
        x: Number(x),
        y: Number(y),
        troops: troopsPayload,
        choice: String(choice || "hold")
      },
      client_request_id: reqId(`dungeon_raid_${x}_${y}_${choice}`)
    };
    
    if (tactic) {
      body.payload.tactic = tactic;
    }
    
    const r = await apiPost("/api/game/command", body);
    
    if (r && r.status === 200 && r.data && r.data.applied) {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('ok', `Room ${r.data.room || 1} completed!`);
      }
      
      // KROK 101 UX: inform player that a key was consumed
      if (r.data && r.data.key_consumed) {
        const kid = r.data.consumed_key ? ` (${r.data.consumed_key})` : '';
        if (typeof uiShowBanner === 'function') {
          uiShowBanner('warn', `Key consumed${kid}`);
        }
      }
      
      // KROK 72: Auto-open report + replay
      if (r.data.report_id) {
        await openReportById(r.data.report_id);
        if (r.data.replay_ref && typeof loadReplay === 'function') {
          const replayIdEl = window.__AURION_$("replayId");
          if (replayIdEl) replayIdEl.value = String(r.data.replay_ref);
          await loadReplay();
        }
        if (typeof travianTab === 'function') {
          travianTab("reports");
        }
      }
      
      // Refresh dungeon panel
      await refreshAll();
      if (typeof window.__ui_dungeon_openDungeon === 'function') {
        const tile = {x: Number(x), y: Number(y)};
        const poi = {id: `dungeon_${x}_${y}`, tier: 1}; // Will be loaded from backend
        window.__ui_dungeon_openDungeon(poi, tile);
      }
    } else {
      const error = (r && r.data && r.data.error) || "unknown";
      const detail = (r && r.data && r.data.detail) || "";
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', `Dungeon raid failed: ${error}${detail ? ' - ' + detail : ''}`);
      }
    }
  } catch(e) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Dungeon raid error: ' + e);
    }
  }
};

// Global wrapper
window.raidDungeonRoom = window.__ui_dungeon_raidRoom;

// P154: Robust panel resolver for web UI + telegram UI.
// Web UI uses dungeonSceneBox/dungeonOut, older versions used dungeonPanel.
function __ui_dungeon_getPanel() {
  try {
    return window.__AURION_$("dungeonPanel") || window.__AURION_$("dungeonSceneBox") || window.__AURION_$("dungeonOut") || null;
  } catch(e) {
    try { return document.getElementById("dungeonSceneBox") || document.getElementById("dungeonOut") || document.getElementById("dungeonPanel") || null; } catch(_e) {}
    return null;
  }
}

// KROK 41: Enter dungeon (text-based D&D)
// P154: Accept both calling conventions:
//  (dungeonId, x, y)  OR  (x, y, villageId, troops, tactic) from ui_core_impl.js
window.__ui_dungeon_enterDungeon = async function enterDungeonFromMap(dungeonId, x, y) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const status = window.__lastStatus || {};
  let villageId = status.village_id || (status.village && status.village.id) || "";

  // Detect alternate signature: (x, y, villageId, troops, tactic)
  const a0 = dungeonId;
  const a1 = x;
  const a2 = y;
  const a3 = arguments.length >= 3 ? arguments[2] : undefined;
  const a4 = arguments.length >= 4 ? arguments[3] : undefined;

  let dx = x;
  let dy = y;
  let did = dungeonId;

  const a0n = (typeof a0 === 'number') ? a0 : parseInt(String(a0 || ''), 10);
  const a1n = (typeof a1 === 'number') ? a1 : parseInt(String(a1 || ''), 10);
  const looksLikeXY = Number.isFinite(a0n) && Number.isFinite(a1n) && String(dungeonId||'').indexOf('dungeon_') !== 0;
  if (looksLikeXY) {
    dx = a0n;
    dy = a1n;
    // Third arg in the alt signature is villageId.
    const vidMaybe = (typeof a2 === 'string') ? a2 : String(a2 || '');
    if (vidMaybe) villageId = vidMaybe;
    did = `dungeon_${dx}_${dy}`;
  }
  
  if (!villageId) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'No village');
    }
    return;
  }
  
  try {
    const r = await apiPost("/api/game/command", {
      player_id: pid,
      type: "DUNGEON_ENTER",
      payload: {
        dungeon_id: String(did || ""),
        x: Number(dx || 0),
        y: Number(dy || 0),
        village_id: String(villageId)
      },
      client_request_id: reqId(`dungeon_enter_${did}`)
    });
    
    if (r && r.status === 200) {
      // KROK 41: Load dungeon scene (text event)
      try {
        if (typeof window.__ui_dungeon_loadScene === 'function') {
          await window.__ui_dungeon_loadScene(did);
        }
      } catch(_e) {}
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('ok', 'Entered dungeon!');
      }
    } else {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Failed to enter dungeon');
      }
    }
    
    await refreshAll();
  } catch(e) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Dungeon enter error: ' + e);
    }
  }
};

// KROK 41: Load dungeon scene (text + choices)
window.__ui_dungeon_loadScene = async function loadDungeonScene(dungeonId) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const panel = __ui_dungeon_getPanel();
  if (!panel) return;
  
  try {
    const r = await apiGet(`/api/game/dungeons/${encodeURIComponent(dungeonId)}?player_id=${encodeURIComponent(pid)}`);
    
    if (!(r && r.status === 200 && r.data)) {
      panel.innerHTML = '<div class="small">Failed to load dungeon scene</div>';
      return;
    }
    
    const scene = r.data.scene || {};
    const text = scene.text || scene.description || "You enter the dungeon...";
    const choices = scene.choices || [];
    const status = scene.status || "";
    
    let html = `<div style="font-weight:600; margin-bottom:8px;">Dungeon Scene</div>`;
    html += `<div style="padding:12px; border:1px solid #444; border-radius:8px; background:rgba(0,0,0,0.3); margin-bottom:12px; white-space:pre-wrap;">${escapeHtml(String(text))}</div>`;
    
    if (choices.length > 0) {
      html += `<div class="small" style="font-weight:600; margin-bottom:6px;">Choose:</div>`;
      for (const choice of choices) {
        const choiceId = choice.id || choice.choice_id || "";
        const choiceLabel = choice.label || choice.text || choiceId;
        html += `<button data-action="dungeon-choice" data-dungeon-id="${escapeHtml(dungeonId)}" data-choice-id="${escapeHtml(choiceId)}" style="display:block; width:100%; margin-bottom:6px; padding:8px;">${escapeHtml(String(choiceLabel))}</button>`;
      }
    } else if (status === "COMPLETED" || status === "RESOLVED") {
      html += `<div class="small" style="opacity:.7;">Dungeon completed. Check reports for rewards.</div>`;
    }
    
    panel.innerHTML = html;
    
    // Attach event listeners for dungeon choice buttons (no inline onclick)
    const choiceBtns = panel.querySelectorAll('button[data-action="dungeon-choice"]');
    choiceBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        const dungeonId = String(btn.getAttribute('data-dungeon-id') || '');
        const choiceId = String(btn.getAttribute('data-choice-id') || '');
        if (typeof window.__ui_dungeon_makeChoice === 'function') {
          window.__ui_dungeon_makeChoice(dungeonId, choiceId);
        }
      });
    });
  } catch(e) {
    panel.innerHTML = '<div class="small">Error loading scene: ' + escapeHtml(String(e)) + '</div>';
  }
};

// KROK 41: Make dungeon choice
window.__ui_dungeon_makeChoice = async function makeDungeonChoice(dungeonId, choiceId) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  
  try {
    const r = await apiPost("/api/game/command", {
      player_id: pid,
      type: "DUNGEON_CHOOSE",
      payload: {
        dungeon_id: String(dungeonId || ""),
        choice_id: String(choiceId || "")
      },
      client_request_id: reqId(`dungeon_choice_${dungeonId}_${choiceId}`)
    });
    
    if (r && r.status === 200) {
      // Reload scene to show next event
      await loadDungeonScene(dungeonId);
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('ok', 'Choice made!');
      }
    } else {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Failed to make choice');
      }
    }
    
    await refreshAll();
  } catch(e) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Choice error: ' + e);
    }
  }
};

// KROK 56: Load dungeons list (wrapper for legacy compatibility)
window.__ui_dungeon_loadDungeonsV1 = async function loadDungeonsV1() {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const box = window.__AURION_$("dungeonBox");
  if (box) box.style.display = "";
  
  try {
    const r = await apiGet(`/api/game/dungeons?player_id=${encodeURIComponent(pid)}`);
    const out = window.__AURION_$("dungeonOut");
    if (out) out.innerText = JSON.stringify(r.data, null, 2);
    
    // Auto-open latest active if exists
    const items = (r.data && r.data.items) ? r.data.items : [];
    const active = items.filter(x => x && x.status === "ACTIVE");
    const traveling = items.filter(x => x && x.status === "TRAVELING");
    if (active.length > 0) {
      await window.__ui_dungeon_loadDungeonRun(String(active[active.length-1].dungeon_id));
    } else if (traveling.length > 0) {
      await window.__ui_dungeon_loadDungeonRun(String(traveling[traveling.length-1].dungeon_id));
    }
  } catch (e) {
    const out = window.__AURION_$("dungeonOut");
    if (out) out.innerText = String(e);
  }
};

// KROK 56: Open dungeon run (wrapper for legacy compatibility)
window.__ui_dungeon_loadDungeonRun = async function loadDungeonRun(dungeonId) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  try {
    const r = await apiGet(`/api/game/dungeons/${encodeURIComponent(dungeonId)}?player_id=${encodeURIComponent(pid)}`);
    const box = window.__AURION_$("dungeonSceneBox");
    const out = window.__AURION_$("dungeonOut");
    if (out) out.innerText = JSON.stringify(r.data, null, 2);
    if (!box) return;
    
    const item = (r.data && r.data.item) ? r.data.item : null;
    const status = item ? String(item.status || "") : "";
    const arriveTick = item && (item.arrive_tick != null || item.eta_tick != null) ? (item.arrive_tick != null ? item.arrive_tick : item.eta_tick) : null;
    const currentTick = Number((r.data.world && r.data.world.tick) || 0);
    
    let html = `<div><b>Status</b>: <code>${escapeHtml(status || "(n/a)")}</code>`;
    if (arriveTick != null && status === "TRAVELING") {
      const ticksLeft = Math.max(0, arriveTick - currentTick);
      html += ` • Arrives in ${ticksLeft} ticks`;
    }
    html += `</div>`;
    
    const scene = r.data.scene || null;
    if (!scene) {
      box.innerHTML = html + `<div class="small" style="margin-top:6px;">(No scene yet — traveling or resolved)</div>`;
      return;
    }
    
    const stepText = String(scene.text || "");
    const opts = scene.options || scene.choices || [];
    html += `<div style="margin-top:6px;"><b>Step:</b> ${escapeHtml(String(scene.step_id || ""))}</div>`;
    html += `<div style="margin-top:6px; white-space:pre-wrap;">${escapeHtml(stepText)}</div>`;
    html += `<div style="margin-top:8px;">`;
    ["A","B","C"].forEach(ch => {
      const o = opts.find(x => x && (String(x.id)===ch || String(x.choice_id)===ch));
      const label = o ? String(o.label || o.text || ch) : ch;
      html += `<button data-action="dungeon-choose-legacy" data-dungeon-id="${escapeHtml(dungeonId)}" data-choice="${escapeHtml(ch)}" style="margin-right:6px;">Choose ${ch}: ${escapeHtml(label)}</button>`;
    });
    html += `</div>`;
    box.innerHTML = html;
    box.style.display = "";
    
    // Attach event listeners for legacy dungeon choice buttons (no inline onclick)
    const legacyChoiceBtns = box.querySelectorAll('button[data-action="dungeon-choose-legacy"]');
    legacyChoiceBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        const dungeonId = String(btn.getAttribute('data-dungeon-id') || '');
        const choice = String(btn.getAttribute('data-choice') || '');
        if (typeof window.__ui_dungeon_chooseDungeon === 'function') {
          window.__ui_dungeon_chooseDungeon(dungeonId, choice);
        }
      });
    });
  } catch (e) {
    const box = window.__AURION_$("dungeonSceneBox");
    if (box) box.innerHTML = '<div class="small">Error loading dungeon: ' + escapeHtml(String(e)) + '</div>';
  }
};

// KROK 56: Choose dungeon (alias for makeChoice)
window.__ui_dungeon_chooseDungeon = async function chooseDungeon(dungeonId, choice) {
  await window.__ui_dungeon_makeChoice(dungeonId, choice);
};

// KROK 5: Dungeon Navigator (sloučeno z ui_dungeon_flow.js)
window.__ui_dungeon_renderNavigator = async function renderDungeonNavigator() {
  const panel = window.__AURION_$("dungeonPanel");
  if (!panel) return;
  
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  if (!pid) return;
  
  try {
    // Emit UI ping for dungeon view
    try {
      await apiPost('/api/game/ui/ping', {
        player_id: pid,
        type: 'UI_DUNGEON_VIEW'
      });
    } catch(e) { /* Best-effort */ }
    
    // Load navigator data
    const navUrl = `/api/game/dungeons/navigator?player_id=${encodeURIComponent(pid)}`;
    const navR = await apiGet(navUrl);
    
    let html = '<div style="font-weight:600; margin-bottom:8px;">🗝️ Dungeon Keys & Navigation</div>';
    
    // Show keys
    if (navR && navR.status === 200 && navR.data) {
      const keys = navR.data.keys || {};
      const keysHtml = [];
      if (keys.t2) keysHtml.push(`Tier 2: ${keys.t2}`);
      if (keys.t3) keysHtml.push(`Tier 3: ${keys.t3}`);
      if (keysHtml.length === 0) {
        html += '<div class="small" style="opacity:.7; margin-bottom:8px;">No dungeon keys</div>';
      } else {
        html += `<div class="small" style="margin-bottom:8px;"><b>Your keys:</b> ${keysHtml.join(', ')}</div>`;
      }
      
      // Show recommended POIs
      const recommended = navR.data.recommended || [];
      if (recommended.length > 0) {
        html += '<div style="margin-top:8px; margin-bottom:8px;"><b>Nearest dungeons:</b></div>';
        html += '<div style="display:flex; flex-direction:column; gap:4px;">';
        for (const poi of recommended.slice(0, 5)) {
          const poiId = poi.poi_id || '';
          const x = poi.x || 0;
          const y = poi.y || 0;
          const tier = poi.tier || 1;
          const distance = poi.distance || 999;
          html += `<div style="padding:6px; background:rgba(0,0,0,0.2); border-radius:4px;">`;
          html += `<div class="small">Tier ${tier} at (${x}, ${y}) - ${distance} tiles away</div>`;
          html += `<div style="display:flex; gap:4px; margin-top:4px;">`;
          html += `<button data-action="dungeon-start-run" data-poi-id="${escapeHtml(poiId)}" data-x="${x}" data-y="${y}" data-tier="${tier}" style="flex:1; font-size:11px; padding:4px 8px; background:rgba(126,231,135,0.2); border:1px solid #7ee787; color:#7ee787;">Start Run</button>`;
          html += `<button data-action="dungeon-navigate" data-poi-id="${escapeHtml(poiId)}" data-x="${x}" data-y="${y}" style="flex:1; font-size:11px; padding:4px 8px;">Map</button>`;
          html += `</div>`;
          html += `</div>`;
        }
        html += '</div>';
      } else {
        html += '<div class="small" style="opacity:.7; margin-top:8px;">No dungeons found nearby</div>';
      }
      
      // Find nearest dungeon button
      html += `<button data-action="dungeon-find-nearest" style="margin-top:8px; width:100%; padding:8px; background:rgba(126,231,135,0.2); border:1px solid #7ee787; color:#7ee787; border-radius:4px;">Find Nearest Dungeon</button>`;
    } else {
      html += '<div class="small" style="opacity:.7;">Failed to load navigator data</div>';
    }
    
    // Recent dungeon runs
    html += '<div style="margin-top:16px; padding-top:12px; border-top:1px solid rgba(255,255,255,0.1);">';
    html += '<div style="font-weight:600; margin-bottom:8px;">📜 Recent Dungeon Runs</div>';
    
    try {
      const recentUrl = `/api/game/dungeons/recent?player_id=${encodeURIComponent(pid)}&limit=10`;
      const recentR = await apiGet(recentUrl);
      
      if (recentR && recentR.status === 200 && recentR.data && Array.isArray(recentR.data.items)) {
        const items = recentR.data.items;
        if (items.length === 0) {
          html += '<div class="small" style="opacity:.7;">No recent dungeon runs</div>';
        } else {
          html += '<div style="display:flex; flex-direction:column; gap:4px; max-height:200px; overflow-y:auto;">';
          for (const report of items.slice(0, 10)) {
            const tick = Number(report.tick || 0);
            const tier = report.dungeon_tier || '?';
            const room = report.dungeon_room || '?';
            const x = report.x || '?';
            const y = report.y || '?';
            const winner = String(report.winner || '?');
            const eventId = String(report.event_id || '?');
            
            html += '<div style="padding:6px; background:rgba(0,0,0,0.2); border-radius:4px;">';
            html += `<div class="small" style="margin-bottom:2px;"><b>t${tick}:</b> Tier ${tier}, Room ${room} at (${x}, ${y}) → ${escapeHtml(winner)}</div>`;
            if (eventId && eventId !== '?') {
              html += `<button data-action="dungeon-view-report" data-event-id="${escapeHtml(eventId)}" style="font-size:10px; padding:2px 6px; margin-top:2px;">View Report</button>`;
            }
            html += '</div>';
          }
          html += '</div>';
        }
      } else {
        html += '<div class="small" style="opacity:.7;">Failed to load recent runs</div>';
      }
    } catch(e) {
      html += '<div class="small" style="opacity:.7;">Error loading recent runs</div>';
    }
    
    html += '</div>';
    
    // Prepend navigator to panel (or replace if panel is empty)
    const existingContent = panel.innerHTML;
    panel.innerHTML = html + (existingContent ? '<div style="margin-top:16px; padding-top:12px; border-top:1px solid rgba(255,255,255,0.1);">' + existingContent + '</div>' : '');
    
    // Attach event listeners (no inline onclick)
    if (!window.__ui_dungeon_navigator_listeners_added) {
      window.__ui_dungeon_navigator_listeners_added = true;
      document.addEventListener('click', async (ev) => {
        const btn = ev.target && ev.target.closest ? ev.target.closest('button[data-action]') : null;
        if (!btn) return;
        const action = String(btn.getAttribute('data-action') || '').trim();
        if (!action) return;
        
        const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
        
        if (action === 'dungeon-navigate') {
          ev.preventDefault();
          ev.stopPropagation();
          const x = Number(btn.getAttribute('data-x') || 0);
          const y = Number(btn.getAttribute('data-y') || 0);
          
          // Emit UI ping for navigation
          try {
            await apiPost('/api/game/ui/ping', {
              player_id: pid,
              type: 'UI_DUNGEON_NAVIGATE'
            });
          } catch(e) { /* Best-effort */ }
          
          // Switch to map tab
          if (typeof travianTab === 'function') {
            travianTab('map');
          }
          
          // Try to focus/highlight POI (if map supports it)
          if (typeof window.__ui_map_focusPoi === 'function') {
            window.__ui_map_focusPoi(x, y);
          }
        } else if (action === 'dungeon-start-run') {
          ev.preventDefault();
          ev.stopPropagation();
          const x = Number(btn.getAttribute('data-x') || 0);
          const y = Number(btn.getAttribute('data-y') || 0);
          const tier = Number(btn.getAttribute('data-tier') || 1);
          
          // Check state first
          try {
            const stateUrl = `/api/game/dungeons/state?player_id=${encodeURIComponent(pid)}&x=${x}&y=${y}`;
            const stateR = await apiGet(stateUrl);
            
            if (!stateR || stateR.status !== 200 || !stateR.data) {
              if (typeof uiShowBanner === 'function') {
                uiShowBanner('error', 'Failed to check dungeon state');
              }
              return;
            }
            
            const state = stateR.data;
            if (!state.can_start) {
              const reason = state.notes && state.notes.length > 0 ? state.notes[0] : 'Cannot start';
              if (typeof uiShowBanner === 'function') {
                uiShowBanner('warn', `Cannot start: ${reason}`);
              }
              return;
            }
            
            // Get troops from current status
            const status = window.__lastStatus || {};
            const troops = status.troops || {};
            const troopsPayload = {};
            for (const [unitType, count] of Object.entries(troops)) {
              if (Number(count) > 0) {
                troopsPayload[unitType] = Number(count);
              }
            }
            
            if (Object.keys(troopsPayload).length === 0) {
              if (typeof uiShowBanner === 'function') {
                uiShowBanner('error', 'No troops available');
              }
              return;
            }
            
            // Build command from state.command template
            const cmdTemplate = state.command || {};
            const command = {
              type: 'DUNGEON_RAID',
              player_id: pid,
              payload: {
                x: Number(x),
                y: Number(y),
                troops: troopsPayload,
                choice: 'hold'  // Default choice
              },
              client_request_id: typeof reqId === 'function' ? reqId(`dungeon_${x}_${y}`) : `dungeon_${x}_${y}_${Date.now()}`
            };
            
            // Submit command
            const cmdR = await apiPost('/api/game/command', command);
            
            if (cmdR && cmdR.status === 200 && cmdR.data && cmdR.data.applied) {
              if (typeof uiShowBanner === 'function') {
                uiShowBanner('ok', 'Dungeon run started!');
              }
              
              // Wait for tick advance (poll status)
              let attempts = 0;
              const maxAttempts = 30;
              const pollInterval = 1000;
              
              const pollTick = async () => {
                try {
                  const statusUrl = typeof uiGetPlayerId === 'function' && typeof window.Telegram !== 'undefined' && window.Telegram.WebApp && window.Telegram.WebApp.initData
                    ? '/api/game/status'
                    : `/api/game/status?player_id=${encodeURIComponent(pid)}`;
                  const statusR = await apiGet(statusUrl);
                  
                  if (statusR && statusR.status === 200 && statusR.data) {
                    const newTick = Number(statusR.data.world?.tick || 0);
                    const oldTick = Number((window.__lastStatus?.world?.tick || 0));
                    
                    if (newTick > oldTick) {
                      // Tick advanced, refresh
                      await window.__ui_dungeon_renderNavigator();
                      if (typeof refreshAll === 'function') {
                        await refreshAll();
                      }
                      return;
                    }
                  }
                  
                  attempts++;
                  if (attempts < maxAttempts) {
                    setTimeout(pollTick, pollInterval);
                  }
                } catch(e) {
                  attempts++;
                  if (attempts < maxAttempts) {
                    setTimeout(pollTick, pollInterval);
                  }
                }
              };
              
              setTimeout(pollTick, pollInterval);
            } else {
              const error = (cmdR && cmdR.data && cmdR.data.error) || 'unknown';
              const detail = (cmdR && cmdR.data && cmdR.data.detail) || '';
              if (typeof uiShowBanner === 'function') {
                uiShowBanner('error', `Failed to start: ${error}${detail ? ' - ' + detail : ''}`);
              }
            }
          } catch(e) {
            if (typeof uiShowBanner === 'function') {
              uiShowBanner('error', 'Error starting dungeon: ' + e);
            }
          }
        } else if (action === 'dungeon-find-nearest') {
          ev.preventDefault();
          ev.stopPropagation();
          
          // Emit UI ping for navigation
          try {
            await apiPost('/api/game/ui/ping', {
              player_id: pid,
              type: 'UI_DUNGEON_NAVIGATE'
            });
          } catch(e) { /* Best-effort */ }
          
          // Switch to map tab
          if (typeof travianTab === 'function') {
            travianTab('map');
          }
          
          // Re-render to show updated recommendations
          await window.__ui_dungeon_renderNavigator();
        } else if (action === 'dungeon-view-report') {
          ev.preventDefault();
          ev.stopPropagation();
          const eventId = String(btn.getAttribute('data-event-id') || '');
          if (eventId && eventId !== '?') {
            if (typeof window.__ui_reports_openReport === 'function') {
              window.__ui_reports_openReport(eventId);
            } else if (typeof openReportById === 'function') {
              openReportById(eventId);
            }
            if (typeof travianTab === 'function') {
              travianTab('reports');
            }
          }
        }
      });
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') {
      uiDoctorLog('renderDungeonNavigator failed: ' + e);
    }
  }
};

// Global wrappers
window.enterDungeonFromMap = window.__ui_dungeon_enterDungeon;
window.loadDungeonScene = window.__ui_dungeon_loadScene;
window.makeDungeonChoice = window.__ui_dungeon_makeChoice;
window.chooseDungeon = window.__ui_dungeon_chooseDungeon;
window.loadDungeonsV1 = window.__ui_dungeon_loadDungeonsV1;
window.openDungeonRun = window.__ui_dungeon_loadDungeonRun;