// UI Season Meta Module: season objectives + key economy + key audit + recent reports
// Displays meta/ops information in a unified panel

// Helper functions (if not available globally)
if (typeof escapeHtml === 'undefined') {
  window.escapeHtml = function escapeHtml(s) {
    if (typeof s !== 'string') s = String(s || '');
    const div = document.createElement('div');
    div.textContent = s;
    return div.innerHTML;
  };
}

// Main render function
window.__ui_season_meta_render = async function renderSeasonMeta() {
  const out = window.__AURION_$("seasonMetaOut");
  if (!out) return;
  
  // Emit UI ping for season meta view
  try {
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    if (pid) {
      await apiPost('/api/game/ui/ping', {
        player_id: pid,
        type: 'UI_SEASON_META_VIEW'
      });
    }
  } catch(e) {
    // Best-effort: don't fail if ping fails
  }
  
  let html = '<div style="display:flex; flex-direction:column; gap:16px;">';
  
  // Section 1: Season Objectives
  html += '<div style="padding:12px; border:1px solid rgba(126,231,135,0.3); border-radius:8px; background:rgba(126,231,135,0.1);">';
  html += '<div style="font-weight:600; color:#7ee787; margin-bottom:8px;">📊 Season Objectives</div>';
  try {
    const r = await apiGet('/api/game/ops/season_objectives');
    if (r && r.status === 200 && r.data) {
      const data = r.data;
      const score = Number(data.score || data.total_score || 0);
      const seasonId = data.season_id || '?';
      const tick = Number(data.tick || 0);
      const objectives = Array.isArray(data.objectives) ? data.objectives : [];
      
      html += `<div class="small" style="margin-bottom:6px;">Season: ${escapeHtml(String(seasonId))} | Tick: ${tick}</div>`;
      html += `<div style="font-weight:600; margin-bottom:8px;">Score: ${score}</div>`;
      
      if (objectives.length > 0) {
        // Sort by progress ratio (done first, then by remaining need-have)
        const sorted = objectives.slice().sort((a, b) => {
          const aDone = Boolean(a.done);
          const bDone = Boolean(b.done);
          if (aDone !== bDone) return aDone ? -1 : 1;
          const aNeed = Number(a.need || 0);
          const aHave = Number(a.have || 0);
          const bNeed = Number(b.need || 0);
          const bHave = Number(b.have || 0);
          const aRemaining = Math.max(0, aNeed - aHave);
          const bRemaining = Math.max(0, bNeed - bHave);
          return aRemaining - bRemaining;
        });
        
        html += '<div style="display:flex; flex-direction:column; gap:4px;">';
        for (const obj of sorted.slice(0, 5)) {
          const title = String(obj.title || obj.id || '?');
          const have = Number(obj.have || 0);
          const need = Number(obj.need || 0);
          const done = Boolean(obj.done);
          const progress = need > 0 ? Math.min(100, Math.floor((have / need) * 100)) : 0;
          
          html += '<div style="padding:6px; background:rgba(0,0,0,0.2); border-radius:4px;">';
          html += `<div style="font-weight:600; margin-bottom:2px;">${escapeHtml(title)}</div>`;
          html += `<div class="small" style="margin-bottom:4px;">${have}/${need} ${done ? '✓' : ''}</div>`;
          html += `<progress value="${progress}" max="100" style="width:100%; height:6px;"></progress>`;
          html += '</div>';
        }
        html += '</div>';
      } else {
        html += '<div class="small" style="opacity:.7;">No objectives available</div>';
      }
    } else {
      html += '<div class="small" style="opacity:.7;">Season objectives not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading season objectives</div>';
  }
  html += '</div>';
  
  // Section 2: Key Economy
  html += '<div style="padding:12px; border:1px solid rgba(255,200,0,0.3); border-radius:8px; background:rgba(255,200,0,0.1);">';
  html += '<div style="font-weight:600; color:#fa0; margin-bottom:8px;">🔑 Key Economy</div>';
  try {
    const r = await apiGet('/api/game/ops/key_economy');
    if (r && r.status === 200 && r.data) {
      const data = r.data;
      if (data.enabled === false) {
        html += '<div class="small" style="opacity:.7;">Key economy tracking disabled (pve.track_key_economy=false)</div>';
      } else if (data.data) {
        const stats = data.data;
        const minted = Number(stats.keys_minted_total || 0);
        const spent = Number(stats.keys_spent_total || 0);
        const traded = Number(stats.keys_traded_total || 0);
        const mintedByTier = stats.keys_minted_by_tier || {};
        const spentByTier = stats.keys_spent_by_tier || {};
        const tradedByTier = stats.keys_traded_by_tier || {};
        
        html += `<div class="small" style="margin-bottom:4px;"><b>Minted:</b> ${minted}</div>`;
        html += `<div class="small" style="margin-bottom:4px;"><b>Spent:</b> ${spent}</div>`;
        html += `<div class="small" style="margin-bottom:4px;"><b>Traded:</b> ${traded}</div>`;
        
        // Show by_tier if available
        const tiers = ['t2', 't3', 't4', 't5'].filter(t => 
          (mintedByTier[t] && Number(mintedByTier[t]) > 0) ||
          (spentByTier[t] && Number(spentByTier[t]) > 0) ||
          (tradedByTier[t] && Number(tradedByTier[t]) > 0)
        );
        if (tiers.length > 0) {
          html += '<div style="margin-top:6px; padding:6px; background:rgba(0,0,0,0.2); border-radius:4px;">';
          html += '<div class="small" style="font-weight:600; margin-bottom:4px;">By Tier:</div>';
          for (const tier of tiers) {
            const m = Number(mintedByTier[tier] || 0);
            const s = Number(spentByTier[tier] || 0);
            const t = Number(tradedByTier[tier] || 0);
            if (m > 0 || s > 0 || t > 0) {
              html += `<div class="small">${tier}: M:${m} S:${s} T:${t}</div>`;
            }
          }
          html += '</div>';
        }
      } else {
        html += '<div class="small" style="opacity:.7;">Key economy data not available</div>';
      }
    } else {
      html += '<div class="small" style="opacity:.7;">Key economy not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading key economy</div>';
  }
  html += '</div>';
  
  // Section 3: Key Audit (recent events)
  html += '<div style="padding:12px; border:1px solid rgba(126,231,135,0.3); border-radius:8px; background:rgba(126,231,135,0.1);">';
  html += '<div style="font-weight:600; color:#7ee787; margin-bottom:8px;">📝 Key Audit (Recent)</div>';
  try {
    const r = await apiGet('/api/game/ops/key_audit?limit=50');
    if (r && r.status === 200 && r.data && Array.isArray(r.data.items)) {
      const items = r.data.items;
      if (items.length === 0) {
        html += '<div class="small" style="opacity:.7;">No key audit events</div>';
      } else {
        // Group by kind
        const byKind = { mint: [], spend: [], trade: [] };
        for (const item of items) {
          const kind = String(item.kind || '');
          if (kind === 'mint' || kind === 'spend' || kind === 'trade') {
            byKind[kind].push(item);
          }
        }
        
        const kindLabels = { mint: 'Mint', spend: 'Spend', trade: 'Trade' };
        for (const [kind, label] of Object.entries(kindLabels)) {
          const events = byKind[kind];
          if (events.length > 0) {
            html += `<div style="margin-top:8px;"><div class="small" style="font-weight:600; margin-bottom:4px;">${label}:</div>`;
            html += '<div style="display:flex; flex-direction:column; gap:2px; max-height:120px; overflow-y:auto;">';
            for (const ev of events.slice(0, 10)) {
              const tick = Number(ev.tick || 0);
              const itemId = String(ev.item_id || '?');
              const qty = Number(ev.qty || 0);
              const tier = String(ev.tier || '?');
              const playerId = ev.player_id ? String(ev.player_id).substring(0, 8) : '?';
              const source = ev.meta && ev.meta.source ? String(ev.meta.source) : '';
              
              html += '<div class="small" style="padding:3px; background:rgba(0,0,0,0.2); border-radius:3px;">';
              html += `t${tick} | ${escapeHtml(itemId)} ×${qty} (${tier})`;
              if (playerId !== '?') html += ` | P:${escapeHtml(playerId)}`;
              if (source) html += ` | ${escapeHtml(source)}`;
              html += '</div>';
            }
            html += '</div></div>';
          }
        }
      }
    } else {
      html += '<div class="small" style="opacity:.7;">Key audit not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading key audit</div>';
  }
  html += '</div>';
  
  // Section 4: Recent Combat Reports
  html += '<div style="padding:12px; border:1px solid rgba(255,100,100,0.3); border-radius:8px; background:rgba(255,100,100,0.1);">';
  html += '<div style="font-weight:600; color:#faa; margin-bottom:8px;">⚔️ Recent Combat Reports</div>';
  try {
    const r = await apiGet('/api/game/reports/recent?limit=20');
    if (r && r.status === 200 && r.data && Array.isArray(r.data.items)) {
      const items = r.data.items;
      if (items.length === 0) {
        html += '<div class="small" style="opacity:.7;">No recent reports</div>';
      } else {
        html += '<div style="display:flex; flex-direction:column; gap:4px; max-height:200px; overflow-y:auto;">';
        for (const report of items.slice(0, 10)) {
          const eventId = String(report.event_id || report.file || '?');
          const tick = Number(report.tick || 0);
          const from = String(report.from || '?');
          const to = String(report.to || '?');
          const winner = String(report.winner || '?');
          const hasExplain = Boolean(report.explain_ref || false);
          
          html += '<div style="padding:6px; background:rgba(0,0,0,0.2); border-radius:4px;">';
          html += `<div class="small" style="margin-bottom:2px;"><b>t${tick}:</b> ${escapeHtml(from)} vs ${escapeHtml(to)} → ${escapeHtml(winner)}</div>`;
          if (hasExplain) {
            html += `<button data-action="explain" data-event-id="${escapeHtml(eventId)}" style="font-size:10px; padding:2px 6px; margin-top:2px;">Explain</button>`;
          }
          html += '</div>';
        }
        html += '</div>';
      }
    } else {
      html += '<div class="small" style="opacity:.7;">Recent reports not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading recent reports</div>';
  }
  html += '</div>';
  
  // Section 4.5: Dungeon Keys & Recent Runs
  html += '<div style="padding:12px; border:1px solid rgba(255,200,0,0.3); border-radius:8px; background:rgba(255,200,0,0.1);">';
  html += '<div style="font-weight:600; color:#fc0; margin-bottom:8px;">🗝️ Dungeon Keys & Runs</div>';
  try {
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    
    // Load navigator for keys
    const navUrl = hasInit ? `/api/game/dungeons/navigator` : `/api/game/dungeons/navigator?player_id=${encodeURIComponent(pid)}`;
    const navR = await apiGet(navUrl);
    
    if (navR && navR.status === 200 && navR.data) {
      const keys = navR.data.keys || {};
      const keysHtml = [];
      if (keys.t2) keysHtml.push(`T2: ${keys.t2}`);
      if (keys.t3) keysHtml.push(`T3: ${keys.t3}`);
      if (keysHtml.length === 0) {
        html += '<div class="small" style="opacity:.7; margin-bottom:8px;">No dungeon keys</div>';
      } else {
        html += `<div class="small" style="margin-bottom:8px;"><b>Keys:</b> ${keysHtml.join(', ')}</div>`;
      }
    } else {
      html += '<div class="small" style="opacity:.7; margin-bottom:8px;">Keys: N/A</div>';
    }
    
    // Load recent dungeon runs
    const recentUrl = hasInit ? `/api/game/dungeons/recent?limit=10` : `/api/game/dungeons/recent?player_id=${encodeURIComponent(pid)}&limit=10`;
    const recentR = await apiGet(recentUrl);
    
    if (recentR && recentR.status === 200 && recentR.data && Array.isArray(recentR.data.items)) {
      const items = recentR.data.items;
      if (items.length === 0) {
        html += '<div class="small" style="opacity:.7;">No recent dungeon runs</div>';
      } else {
        html += '<div style="margin-top:8px;"><b>Recent runs:</b></div>';
        html += '<div style="display:flex; flex-direction:column; gap:4px; max-height:150px; overflow-y:auto; margin-top:4px;">';
        for (const report of items.slice(0, 5)) {
          const tick = Number(report.tick || 0);
          const tier = report.dungeon_tier || '?';
          const room = report.dungeon_room || '?';
          const x = report.x || '?';
          const y = report.y || '?';
          const winner = String(report.winner || '?');
          const eventId = String(report.event_id || '?');
          
          html += '<div style="padding:6px; background:rgba(0,0,0,0.2); border-radius:4px;">';
          html += `<div class="small" style="margin-bottom:2px;"><b>t${tick}:</b> T${tier} R${room} at (${x}, ${y}) → ${escapeHtml(winner)}</div>`;
          if (eventId && eventId !== '?') {
            html += `<button data-action="explain" data-event-id="${escapeHtml(eventId)}" style="font-size:10px; padding:2px 6px; margin-top:2px;">View</button>`;
          }
          html += '</div>';
        }
        html += '</div>';
      }
    } else {
      html += '<div class="small" style="opacity:.7;">Recent runs: N/A</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading dungeon data</div>';
  }
  html += '</div>';
  
  // Section 5: Alliance Wars
  html += '<div style="padding:12px; border:1px solid rgba(126,231,135,0.3); border-radius:8px; background:rgba(126,231,135,0.1);">';
  html += '<div style="font-weight:600; color:#7ee787; margin-bottom:8px;">⚔️ Alliance Wars</div>';
  try {
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit ? `/api/game/alliance_wars` : `/api/game/alliance_wars?player_id=${encodeURIComponent(pid)}`;
    const r = await apiGet(url);
    if (r && r.status === 200 && r.data) {
      const data = r.data;
      const playerTag = data.player_tag || '';
      const playerRole = data.player_role || 'none';
      const counts = data.counts || {};
      const items = Array.isArray(data.items) ? data.items : [];
      
      html += `<div class="small" style="margin-bottom:6px;">Tag: ${escapeHtml(playerTag || '(none)')} | Role: ${escapeHtml(playerRole)}</div>`;
      html += `<div class="small" style="margin-bottom:8px;">Counts: Declared: ${counts.declared || 0}, Active: ${counts.active || 0}, Ended: ${counts.ended || 0}</div>`;
      
      if (items.length === 0) {
        html += '<div class="small" style="opacity:.7;">No alliance wars</div>';
      } else {
        html += '<div style="display:flex; flex-direction:column; gap:6px; max-height:300px; overflow-y:auto;">';
        for (const war of items) {
          const warId = String(war.war_id || '?');
          const status = String(war.status || '?');
          const goal = String(war.goal || '?');
          const attackerTag = String(war.attacker_tag || '?');
          const defenderTag = String(war.defender_tag || '?');
          const declaredTick = Number(war.declared_tick || 0);
          const activeTick = war.active_tick;
          const endedTick = war.ended_tick;
          const winnerTag = war.winner_tag;
          const canAccept = Boolean(war.can_accept);
          const canSurrender = Boolean(war.can_surrender);
          
          html += '<div style="padding:8px; background:rgba(0,0,0,0.2); border-radius:4px;">';
          html += `<div class="small" style="font-weight:600; margin-bottom:2px;">${escapeHtml(warId)}</div>`;
          html += `<div class="small" style="margin-bottom:2px;">Status: <b>${escapeHtml(status)}</b> | Goal: ${escapeHtml(goal)}</div>`;
          html += `<div class="small" style="margin-bottom:2px;">${escapeHtml(attackerTag)} vs ${escapeHtml(defenderTag)}</div>`;
          html += `<div class="small" style="margin-bottom:4px;">Declared: t${declaredTick}`;
          if (activeTick) html += ` | Active: t${activeTick}`;
          if (endedTick) html += ` | Ended: t${endedTick}`;
          if (winnerTag) html += ` | Winner: ${escapeHtml(winnerTag)}`;
          html += '</div>';
          
          // Action buttons (copy command JSON)
          if (canAccept || canSurrender) {
            html += '<div style="display:flex; gap:4px; margin-top:4px; flex-wrap:wrap;">';
            if (canAccept) {
              const acceptCmd = JSON.stringify({
                schema: "command_v0",
                id: `ui_awar_accept_${warId}_${pid}_${data.tick || 0}`,
                tick: data.tick || 0,
                player_id: pid,
                type: "ALLIANCE_WAR_ACCEPT",
                payload: { war_id: warId }
              }, null, 2);
              html += `<button data-action="copy" data-clip="${escapeHtml(encodeURIComponent(acceptCmd))}" style="font-size:10px; padding:2px 6px;">Copy ACCEPT Command</button>`;
            }
            if (canSurrender) {
              const surrenderCmd = JSON.stringify({
                schema: "command_v0",
                id: `ui_awar_surrender_${warId}_${pid}_${data.tick || 0}`,
                tick: data.tick || 0,
                player_id: pid,
                type: "ALLIANCE_WAR_SURRENDER",
                payload: { war_id: warId }
              }, null, 2);
              html += `<button data-action="copy" data-clip="${escapeHtml(encodeURIComponent(surrenderCmd))}" style="font-size:10px; padding:2px 6px;">Copy SURRENDER Command</button>`;
            }
            html += '</div>';
          }
          html += '</div>';
        }
        html += '</div>';
      }
      
      // Declare war form
      html += '<div style="margin-top:12px; padding:8px; background:rgba(0,0,0,0.2); border-radius:4px;">';
      html += '<div class="small" style="font-weight:600; margin-bottom:4px;">Declare War:</div>';
      html += '<div style="display:flex; flex-direction:column; gap:4px;">';
      html += '<input type="text" id="awarDefenderTag" placeholder="Defender tag" style="max-width:200px; font-size:11px; padding:4px;" />';
      html += '<select id="awarGoal" style="max-width:200px; font-size:11px; padding:4px;">';
      html += '<option value="raid_tribute">Raid Tribute</option>';
      html += '<option value="capture_tile">Capture Tile</option>';
      html += '<option value="conquer_village">Conquer Village</option>';
      html += '<option value="break_wall">Break Wall</option>';
      html += '</select>';
      html += `<button data-action="copy_declare" data-player-id="${escapeHtml(pid)}" data-tick="${escapeHtml(String(data.tick || 0))}" style="font-size:10px; padding:4px 8px; max-width:200px;">Copy DECLARE Command</button>`;
      html += '</div></div>';
    } else {
      html += '<div class="small" style="opacity:.7;">Alliance wars not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading alliance wars</div>';
  }
  html += '</div>';
  
  // Section 6: Trade War Context
  html += '<div style="padding:12px; border:1px solid rgba(255,200,0,0.3); border-radius:8px; background:rgba(255,200,0,0.1);">';
  html += '<div style="font-weight:600; color:#fa0; margin-bottom:8px;">💰 Trade War Context</div>';
  html += '<div style="display:flex; flex-direction:column; gap:4px;">';
  html += '<input type="text" id="warContextSellerId" placeholder="Seller player_id" style="max-width:300px; font-size:11px; padding:4px;" />';
  html += `<button data-action="check_context" data-player-id="${escapeHtml(String(typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId()))}" style="font-size:10px; padding:4px 8px; max-width:200px;">Check Context</button>`;
  html += '<div id="warContextOut" style="margin-top:8px; font-size:11px;"></div>';
  html += '</div></div>';
  
  // Section 7: Daily Quests v2
  html += '<div style="padding:12px; border:1px solid rgba(126,231,135,0.3); border-radius:8px; background:rgba(126,231,135,0.1);">';
  html += '<div style="font-weight:600; color:#7ee787; margin-bottom:8px;">📅 Daily Quests</div>';
  try {
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    const r = await apiGet(`/api/game/daily?player_id=${encodeURIComponent(pid)}`);
    if (r && r.status === 200 && r.data) {
      const data = r.data;
      if (data.enabled === false) {
        html += '<div class="small" style="opacity:.7;">Daily v2 not enabled (daily.v2_enabled=false)</div>';
      } else {
      const items = Array.isArray(data.items) ? data.items : [];
        const summary = data.summary || {};
        const total = Number(summary.total || 0);
        const done = Number(summary.done || 0);
        const dayId = Number(data.day_id || 0);
        
        html += `<div class="small" style="margin-bottom:4px;">Day ${dayId} | ${done}/${total} completed</div>`;
        
        if (items.length > 0) {
          html += '<div style="display:flex; flex-direction:column; gap:4px;">';
          for (const item of items) {
            const itemId = String(item.id || '?');
            const title = String(item.title || itemId);
            const have = Number(item.have || 0);
            const need = Number(item.need || 0);
            const done = Boolean(item.done);
            const progress = need > 0 ? Math.min(100, Math.floor((have / need) * 100)) : 0;
            
            html += '<div style="padding:6px; background:rgba(0,0,0,0.2); border-radius:4px;">';
            html += `<div style="font-weight:600; margin-bottom:2px;">${escapeHtml(title)} ${done ? '✓' : ''}</div>`;
            html += `<div class="small" style="margin-bottom:4px;">${have}/${need}</div>`;
            html += `<progress value="${progress}" max="100" style="width:100%; height:6px;"></progress>`;
            html += '</div>';
          }
          html += '</div>';
          
          // Claim button if all done
          if (done === total && total > 0 && done > 0) {
            html += '<div style="margin-top:8px;">';
            html += `<button data-action="claim_daily" data-player-id="${escapeHtml(pid)}" style="font-size:12px; padding:6px 12px; background:#7ee787; color:#000; border:none; border-radius:4px; cursor:pointer;">Claim Daily Reward</button>`;
            html += '</div>';
          }
        } else {
          html += '<div class="small" style="opacity:.7;">No daily quests available</div>';
        }
      }
    } else {
      html += '<div class="small" style="opacity:.7;">Daily quests not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading daily quests</div>';
  }
  html += '</div>';
  
  // Section 8: DD Expeditions
  html += '<div style="padding:12px; border:1px solid rgba(126,231,135,0.3); border-radius:8px; background:rgba(126,231,135,0.1);">';
  html += '<div style="font-weight:600; color:#7ee787; margin-bottom:8px;">🗺️ DD Expeditions</div>';
  try {
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    const r = await apiGet(`/api/game/expeditions/dd_state?player_id=${encodeURIComponent(pid)}`);
    if (r && r.status === 200 && r.data) {
      const data = r.data;
      const activeRun = data.active_run;
      
      if (!activeRun) {
        html += '<div class="small" style="opacity:.7;">No active DD expedition run</div>';
      } else {
        const expId = String(activeRun.expedition_id || '?');
        const node = activeRun.node || {};
        const nodeId = String(activeRun.node_id || '?');
          const nodeTitle = String(node.title || '?');
        const nodeText = String(node.text || '');
          const choices = Array.isArray(node.choices) ? node.choices : [];
          
          html += '<div style="padding:8px; background:rgba(0,0,0,0.2); border-radius:4px;">';
        html += `<div class="small" style="font-weight:600; margin-bottom:2px;">${escapeHtml(expId)}</div>`;
        html += `<div class="small" style="margin-bottom:2px;">Node: ${escapeHtml(nodeId)}</div>`;
          html += `<div class="small" style="margin-bottom:4px;"><b>${escapeHtml(nodeTitle)}</b></div>`;
        html += `<div class="small" style="margin-bottom:4px; opacity:.9;">${escapeHtml(nodeText)}</div>`;
          
          if (choices.length > 0) {
            html += '<div style="display:flex; flex-direction:column; gap:4px; margin-top:6px;">';
            for (const choice of choices) {
              const choiceId = String(choice.id || '?');
              const choiceLabel = String(choice.label || choiceId);
              const cmd = JSON.stringify({
                schema: "command_v0",
              id: `ui_dd_choose_${expId}_${choiceId}_${pid}_${Date.now()}`,
                player_id: pid,
                type: "EXPEDITION_CHOOSE",
                payload: { expedition_id: expId, choice_id: choiceId }
              }, null, 2);
              html += `<button data-action="copy" data-clip="${escapeHtml(encodeURIComponent(cmd))}" style="font-size:10px; padding:4px 8px; text-align:left;">${escapeHtml(choiceId)}: ${escapeHtml(choiceLabel)}</button>`;
            }
            html += '</div>';
          } else {
            html += '<div class="small" style="opacity:.7; margin-top:4px;">Terminal node (expedition resolved)</div>';
          }
          html += '</div>';
      }
    } else {
      html += '<div class="small" style="opacity:.7;">DD expedition state not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading DD expedition state</div>';
  }
  html += '</div>';
  
  // Section 9: Progression Guard
  html += '<div style="padding:12px; border:1px solid rgba(255,150,0,0.3); border-radius:8px; background:rgba(255,150,0,0.1);">';
  html += '<div style="font-weight:600; color:#ff9600; margin-bottom:8px;">🛡️ Progression Guard</div>';
  try {
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    const r = await apiGet(`/api/game/progression_guard?player_id=${encodeURIComponent(pid)}`);
    if (r && r.status === 200 && r.data) {
      const data = r.data;
      if (data.enabled === false) {
        html += '<div class="small" style="opacity:.7;">Progression Guard not enabled</div>';
      } else {
        const dayId = Number(data.day_id || 0);
        const weekId = Number(data.week_id || 0);
        const dailyUsage = data.usage?.daily || {};
        const weeklyUsage = data.usage?.weekly || {};
        const dailyCaps = data.caps?.daily || {};
        const weeklyCaps = data.caps?.weekly || {};
        const dailyStatus = data.status?.daily || {};
        const weeklyStatus = data.status?.weekly || {};
        const dailySoft = Array.isArray(dailyStatus.soft_cap_reached) ? dailyStatus.soft_cap_reached : [];
        const dailyHard = Array.isArray(dailyStatus.hard_cap_reached) ? dailyStatus.hard_cap_reached : [];
        const weeklySoft = Array.isArray(weeklyStatus.soft_cap_reached) ? weeklyStatus.soft_cap_reached : [];
        const weeklyHard = Array.isArray(weeklyStatus.hard_cap_reached) ? weeklyStatus.hard_cap_reached : [];
        
        html += `<div class="small" style="margin-bottom:4px;">Day ${dayId} | Week ${weekId}</div>`;
        
        // Daily usage
        if (Object.keys(dailyUsage).length > 0) {
          html += '<div style="margin-top:8px;"><div style="font-weight:600; margin-bottom:4px;">Daily Usage:</div>';
          for (const key of Object.keys(dailyUsage).sort()) {
            const usage = Number(dailyUsage[key] || 0);
            const capDef = dailyCaps[key] || {};
            const soft = Number(capDef.soft || 0);
            const hard = Number(capDef.hard || 0);
            let statusIcon = '';
            let statusColor = '';
            if (hard > 0 && usage >= hard) {
              statusIcon = '🔴';
              statusColor = '#f00';
            } else if (soft > 0 && usage >= soft) {
              statusIcon = '🟡';
              statusColor = '#fa0';
            }
            html += `<div class="small" style="margin-bottom:2px;">${statusIcon} ${escapeHtml(key)}: ${usage} / ${soft} (soft) / ${hard} (hard)</div>`;
          }
          html += '</div>';
        }
        
        // Weekly usage
        if (Object.keys(weeklyUsage).length > 0) {
          html += '<div style="margin-top:8px;"><div style="font-weight:600; margin-bottom:4px;">Weekly Usage:</div>';
          for (const key of Object.keys(weeklyUsage).sort()) {
            const usage = Number(weeklyUsage[key] || 0);
            const capDef = weeklyCaps[key] || {};
            const soft = Number(capDef.soft || 0);
            const hard = Number(capDef.hard || 0);
            let statusIcon = '';
            if (hard > 0 && usage >= hard) {
              statusIcon = '🔴';
            } else if (soft > 0 && usage >= soft) {
              statusIcon = '🟡';
            }
            html += `<div class="small" style="margin-bottom:2px;">${statusIcon} ${escapeHtml(key)}: ${usage} / ${soft} (soft) / ${hard} (hard)</div>`;
          }
          html += '</div>';
        }
        
        // Warnings
        if (dailyHard.length > 0 || weeklyHard.length > 0) {
          html += '<div style="margin-top:8px; padding:6px; background:rgba(255,0,0,0.2); border-radius:4px;">';
          html += '<div class="small" style="color:#f00; font-weight:600;">🔴 Hard caps reached (rewards reduced to 0%)</div>';
          html += '</div>';
        } else if (dailySoft.length > 0 || weeklySoft.length > 0) {
          html += '<div style="margin-top:8px; padding:6px; background:rgba(255,200,0,0.2); border-radius:4px;">';
          html += '<div class="small" style="color:#fa0; font-weight:600;">🟡 Soft caps reached (rewards reduced to 50%)</div>';
          html += '</div>';
        }
      }
    } else {
      html += '<div class="small" style="opacity:.7;">Progression Guard not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading Progression Guard</div>';
  }
  html += '</div>';
  
  // Section 10: New Player Demo Script
  html += '<div style="padding:12px; border:1px solid rgba(255,200,0,0.3); border-radius:8px; background:rgba(255,200,0,0.1);">';
  html += '<div style="font-weight:600; color:#fa0; margin-bottom:8px;">🚀 New Player in 60 seconds</div>';
  html += '<div class="small" style="margin-bottom:8px; opacity:.9;">Get started quickly with a demo script</div>';
  html += `<button data-action="load_demo_script" data-player-id="${escapeHtml(String(typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId()))}" style="font-size:12px; padding:6px 12px; background:#fa0; color:#000; border:none; border-radius:4px; cursor:pointer;">Load Demo Script</button>`;
  html += '<div id="demoScriptOut" style="margin-top:8px; font-size:11px;"></div>';
  html += '</div>';
  
  // Section 11: Season End
  html += '<div style="padding:12px; border:1px solid rgba(255,100,100,0.3); border-radius:8px; background:rgba(255,100,100,0.1);">';
  html += '<div style="font-weight:600; color:#f66; margin-bottom:8px;">🏁 Season End</div>';
  try {
    // Emit UI ping for season end view
    try {
      const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
      if (pid) {
        await apiPost('/api/game/ui/ping', {
          player_id: pid,
          type: 'UI_SEASON_END_VIEW'
        });
      }
    } catch(e) {
      // Best-effort: don't fail if ping fails
    }
    const endStateR = await apiGet('/api/game/season/end_state');
    if (endStateR && endStateR.status === 200 && endStateR.data) {
      const endState = endStateR.data;
      const shouldEnd = Boolean(endState.should_end);
      const reason = String(endState.reason || '');
      const seasonId = String(endState.season_id || '?');
      const tick = Number(endState.tick || 0);
      const stats = endState.stats || {};
      const endTick = Number(stats.end_tick || 0);
      const ticksElapsed = Number(stats.ticks_elapsed || 0);
      
      html += `<div class="small" style="margin-bottom:4px;">Season: ${escapeHtml(seasonId)} | Tick: ${tick}</div>`;
      
      if (shouldEnd) {
        html += `<div style="font-weight:600; color:#f66; margin-bottom:4px;">🔴 Season Ended (${escapeHtml(reason)})</div>`;
      } else {
        const ticksLeft = Math.max(0, endTick - tick);
        html += `<div style="font-weight:600; color:#fa0; margin-bottom:4px;">⏳ ${ticksLeft} ticks remaining</div>`;
      }
      
      html += `<div class="small" style="margin-bottom:4px;">Elapsed: ${ticksElapsed} ticks</div>`;
      
      // Load scores
      try {
        const scoresR = await apiGet('/api/game/season/scores');
        if (scoresR && scoresR.status === 200 && scoresR.data) {
          const scores = scoresR.data;
          const players = Array.isArray(scores.players) ? scores.players : [];
          const alliances = Array.isArray(scores.alliances) ? scores.alliances : [];
          
          // Top 5 players
          html += '<div style="margin-top:8px; font-weight:600;">Top 5 Players:</div>';
          html += '<div style="display:flex; flex-direction:column; gap:2px; margin-top:4px;">';
          for (const p of players.slice(0, 5)) {
            const pid = String(p.player_id || '?');
            const score = Number(p.score || 0);
            html += `<div class="small">${escapeHtml(pid)}: ${score}</div>`;
          }
          html += '</div>';
          
          // Top 3 alliances
          if (alliances.length > 0) {
            html += '<div style="margin-top:8px; font-weight:600;">Top 3 Alliances:</div>';
            html += '<div style="display:flex; flex-direction:column; gap:2px; margin-top:4px;">';
            for (const a of alliances.slice(0, 3)) {
              const tag = String(a.tag || '?');
              const score = Number(a.score || 0);
              html += `<div class="small">${escapeHtml(tag)}: ${score}</div>`;
            }
            html += '</div>';
          }
        }
      } catch(e) {
        html += '<div class="small" style="opacity:.7;">Error loading scores</div>';
      }
      
      // Archive list
      try {
        const archiveR = await apiGet('/api/game/season/archive/list');
        if (archiveR && archiveR.status === 200 && archiveR.data) {
          const archives = Array.isArray(archiveR.data.archives) ? archiveR.data.archives : [];
          if (archives.length > 0) {
            html += '<div style="margin-top:8px; font-weight:600;">Archives:</div>';
            html += '<div style="display:flex; flex-direction:column; gap:2px; margin-top:4px;">';
            for (const arch of archives.slice(0, 3)) {
              const sid = String(arch.season_id || '?');
              const archTick = Number(arch.tick || 0);
              html += `<div class="small">Season ${escapeHtml(sid)} (tick ${archTick})</div>`;
        }
        html += '</div>';
          }
        }
      } catch(e) {
        html += '<div class="small" style="opacity:.7;">Error loading archives</div>';
      }
    } else {
      html += '<div class="small" style="opacity:.7;">Season end state not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading season end state</div>';
  }
  html += '</div>';
  
  html += '</div>';
  out.innerHTML = html;
  if (typeof window.__ui_season_meta_bind === 'function') {
    window.__ui_season_meta_bind(out);
  }
};

// Bind click actions without inline onclick attributes.
window.__ui_season_meta_bind = function bindSeasonMeta(rootEl) {
  const root = rootEl || window.__AURION_$("seasonMetaOut");
  if (!root || root.__seasonMetaBound) return;
  root.__seasonMetaBound = true;
  root.addEventListener('click', async (ev) => {
    const btn = ev.target && ev.target.closest ? ev.target.closest('button') : null;
    if (!btn) return;
    const act = btn.getAttribute('data-action');
    if (!act) return;
    if (act === 'explain') {
      const eid = String(btn.getAttribute('data-event-id') || '').trim();
      if (eid && typeof window.__ui_season_meta_showExplain === 'function') {
        window.__ui_season_meta_showExplain(eid);
      }
      return;
    }
    if (act === 'claim_daily') {
      const pid = String(btn.getAttribute('data-player-id') || '').trim();
      if (!pid) {
        if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Missing player_id');
        return;
      }
      try {
        const reqId = `daily_claim_${pid}_${Date.now()}`;
        const r = await apiPost('/api/game/daily/claim', {
          player_id: pid,
          client_request_id: reqId,
        });
        if (r && r.status === 200 && r.data && r.data.ok) {
          if (r.data.idempotent) {
            if (typeof uiShowBanner === 'function') uiShowBanner('info', 'Already claimed today');
          } else {
            if (typeof uiShowBanner === 'function') uiShowBanner('ok', 'Daily reward claimed!');
          }
          // Refresh UI
          if (typeof window.__ui_season_meta_render === 'function') {
            await window.__ui_season_meta_render();
          }
        } else {
          const err = r && r.data && r.data.error ? r.data.error : 'Claim failed';
          if (typeof uiShowBanner === 'function') uiShowBanner('error', err);
        }
      } catch (e) {
        if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Claim failed: ' + String(e));
      }
      return;
    }
    if (act === 'load_demo_script') {
      const pid = String(btn.getAttribute('data-player-id') || '').trim();
      const outEl = window.__AURION_$('demoScriptOut');
      if (!pid) {
        if (outEl) outEl.textContent = 'Missing player_id';
        return;
      }
      try {
        const r = await apiGet(`/api/game/demo/new_player_60s?player_id=${encodeURIComponent(pid)}`);
        if (r && r.status === 200 && r.data) {
          const data = r.data;
          const commands = Array.isArray(data.commands) ? data.commands : [];
          const notes = Array.isArray(data.notes) ? data.notes : [];
          
          let html = '';
          if (notes.length > 0) {
            html += '<div style="margin-bottom:8px;">';
            for (const note of notes) {
              html += `<div class="small" style="opacity:.8; margin-bottom:2px;">${escapeHtml(String(note))}</div>`;
            }
            html += '</div>';
          }
          
          if (commands.length > 0) {
            html += '<div style="display:flex; flex-direction:column; gap:4px;">';
            for (let i = 0; i < commands.length; i++) {
              const cmd = commands[i];
              const cmdJson = JSON.stringify(cmd, null, 2);
              html += `<div style="padding:6px; background:rgba(0,0,0,0.2); border-radius:4px;">`;
              html += `<div class="small" style="font-weight:600; margin-bottom:2px;">Step ${i + 1}: ${escapeHtml(String(cmd.type || '?'))}</div>`;
              html += `<button data-action="copy" data-clip="${escapeHtml(encodeURIComponent(cmdJson))}" style="font-size:10px; padding:4px 8px; text-align:left;">Copy Command ${i + 1}</button>`;
              html += '</div>';
            }
            html += '</div>';
          } else {
            html += '<div class="small" style="opacity:.7;">No commands available</div>';
          }
          
          if (outEl) outEl.innerHTML = html;
        } else {
          if (outEl) outEl.textContent = 'Failed to load demo script';
        }
      } catch (e) {
        if (outEl) outEl.textContent = 'Error: ' + String(e);
      }
      return;
    }
    if (act === 'copy') {
      const clip = String(btn.getAttribute('data-clip') || '');
      const text = clip ? decodeURIComponent(clip) : '';
      try {
        await navigator.clipboard.writeText(text);
        if (typeof uiShowBanner === 'function') uiShowBanner('ok', 'Command copied!');
      } catch (e) {
        if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Copy failed');
      }
      return;
    }
    if (act === 'copy_declare') {
      const pid = String(btn.getAttribute('data-player-id') || '').trim();
      const tick = parseInt(String(btn.getAttribute('data-tick') || '0'), 10) || 0;
      if (pid && typeof window.__ui_season_meta_copyDeclareCommand === 'function') {
        window.__ui_season_meta_copyDeclareCommand(pid, tick);
      }
      return;
    }
    if (act === 'check_context') {
      const pid = String(btn.getAttribute('data-player-id') || '').trim();
      if (pid && typeof window.__ui_season_meta_checkWarContext === 'function') {
        window.__ui_season_meta_checkWarContext(pid);
      }
      return;
    }
  });
};

// Copy declare command
window.__ui_season_meta_copyDeclareCommand = function copyDeclareCommand(playerId, tick) {
  try {
    const defenderTag = String(document.getElementById('awarDefenderTag')?.value || '').trim();
    const goal = String(document.getElementById('awarGoal')?.value || 'raid_tribute');
    if (!defenderTag) {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Enter defender tag');
      }
      return;
    }
    const cmd = JSON.stringify({
      schema: "command_v0",
      id: `ui_awar_declare_${playerId}_${tick}_${defenderTag}_${goal}`,
      tick: tick,
      player_id: playerId,
      type: "ALLIANCE_WAR_DECLARE",
      payload: { defender_tag: defenderTag, goal: goal }
    }, null, 2);
    navigator.clipboard.writeText(cmd).then(() => {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('ok', 'Command copied!');
      }
    }).catch(() => {});
  } catch(e) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Copy failed: ' + e);
    }
  }
};

// Check war context
window.__ui_season_meta_checkWarContext = async function checkWarContext(buyerId) {
  const out = window.__AURION_$("warContextOut");
  if (!out) return;
  try {
    const sellerId = String(document.getElementById('warContextSellerId')?.value || '').trim();
    if (!sellerId) {
      out.innerHTML = '<div class="small" style="opacity:.7;">Enter seller player_id</div>';
      return;
    }
    const r = await apiGet(`/api/game/market/war_context?buyer_id=${encodeURIComponent(buyerId)}&seller_id=${encodeURIComponent(sellerId)}`);
    if (r && r.status === 200 && r.data) {
      const data = r.data;
      let html = '<div style="display:flex; flex-direction:column; gap:4px;">';
      html += `<div class="small"><b>Buyer:</b> ${escapeHtml(buyerId)} (${escapeHtml(data.buyer_tag || 'no tag')})</div>`;
      html += `<div class="small"><b>Seller:</b> ${escapeHtml(sellerId)} (${escapeHtml(data.seller_tag || 'no tag')})</div>`;
      if (data.notes && Array.isArray(data.notes)) {
        html += '<div style="margin-top:6px;"><div class="small" style="font-weight:600;">Notes:</div>';
        for (const note of data.notes) {
          html += `<div class="small" style="margin-left:8px;">• ${escapeHtml(String(note))}</div>`;
        }
        html += '</div>';
      }
      if (data.player_war && data.player_war.war_id) {
        html += `<div class="small" style="margin-top:4px;"><b>Player War:</b> ${escapeHtml(data.player_war.war_id)}`;
        if (data.player_war.embargo) html += ' (EMBARGO)';
        if (data.player_war.tax_bps > 0) html += ` Tax: ${data.player_war.tax_bps}bps`;
        html += '</div>';
      }
      if (data.alliance_war && data.alliance_war.war_id) {
        html += `<div class="small" style="margin-top:4px;"><b>Alliance War:</b> ${escapeHtml(data.alliance_war.war_id)}`;
        if (data.alliance_war.embargo) html += ' (EMBARGO)';
        if (data.alliance_war.tax_bps > 0) html += ` Tax: ${data.alliance_war.tax_bps}bps`;
        html += '</div>';
      }
      html += '</div>';
      out.innerHTML = html;
    } else {
      out.innerHTML = '<div class="small" style="opacity:.7;">Failed to load war context</div>';
    }
  } catch(e) {
    out.innerHTML = '<div class="small" style="opacity:.7;">Error: ' + escapeHtml(String(e)) + '</div>';
  }
};

// Show explain modal
window.__ui_season_meta_showExplain = async function showExplain(eventId) {
  try {
    const r = await apiGet(`/api/game/reports/explain?event_id=${encodeURIComponent(eventId)}`);
    if (r && r.status === 200 && r.data) {
      const explain = r.data;
      const modal = window.__AURION_$("seasonMetaExplainModal");
      if (modal) {
        const content = window.__AURION_$("seasonMetaExplainContent");
        if (content) {
          content.innerHTML = `<pre style="font-size:11px; overflow:auto; max-height:400px; padding:8px; background:rgba(0,0,0,0.3); border-radius:4px;">${escapeHtml(JSON.stringify(explain, null, 2))}</pre>`;
        }
        modal.style.display = "block";
      }
    } else {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Failed to load explain');
      }
    }
  } catch(e) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Explain error: ' + e);
    }
  }
};

// Close explain modal
window.__ui_season_meta_closeExplain = function closeExplain() {
  const modal = window.__AURION_$("seasonMetaExplainModal");
  if (modal) modal.style.display = "none";
};
