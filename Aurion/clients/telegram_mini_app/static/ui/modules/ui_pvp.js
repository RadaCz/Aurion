// UI PvP Module: attack panel + loadout
// Extracted from ui_core_impl.js for modularity (B4)

// KROK 36: Dynamic units from backend
window.__ui_pvp_renderUnits = function renderUnits(status) {
  const container = window.__AURION_$("attackUnitsContainer") || window.__AURION_$("tileSquadContainer");
  if (!container) return;
  
  try {
    // KROK 36: Get units from backend status
    const units = status.available_units || status.units || status.army || {};
    const troops = status.troops || {};
    
    // If backend doesn't provide available_units, fallback to troops keys
    const unitTypes = Object.keys(units).length > 0 ? Object.keys(units) : Object.keys(troops);
    
    if (unitTypes.length === 0) {
      container.innerHTML = '<div class="small">No units available</div>';
      return;
    }
    
    // KROK 60: Get unit catalog for display names
    const catalog = (typeof window.__ui_state_unitCatalog === 'function') 
      ? window.__ui_state_unitCatalog(status) 
      : {};
    
    let html = '<div class="row" style="flex-wrap:wrap; gap:6px; margin-top:8px;">';
    for (const unitType of unitTypes) {
      const count = Number(troops[unitType] || 0);
      const max = Number(units[unitType] || count);
      const unitInfo = catalog[unitType] || { name: unitType, role: "Villager", regen: "1/hour" };
      const displayName = unitInfo.name || unitType;
      const roleLabel = unitInfo.role ? ` (${unitInfo.role})` : "";
      html += `
        <div style="display:flex; align-items:center; gap:4px;">
          <label class="small" style="min-width:120px;">${escapeHtml(displayName)}${escapeHtml(roleLabel)}:</label>
          <input type="number" id="unit_${escapeHtml(unitType)}" min="0" max="${max}" value="0" style="width:80px;" />
          <span class="small" style="opacity:.7;">(${count} available, regen: ${escapeHtml(unitInfo.regen || "1/hour")})</span>
        </div>
      `;
    }
        html += '</div>';
        
        // KROK 98: Show recommended loadout for current context
        const context = window.__pvp_context || "pvp"; // pvp, raid, dungeon
        if (context === "dungeon") {
          html += '<div style="margin-top:8px; padding:6px; border:1px solid rgba(126,231,135,0.3); border-radius:4px; background:rgba(126,231,135,0.1);">';
          html += '<div class="small" style="color:#7ee787; font-weight:600;">Recommended: Dungeon Build (survival focus)</div>';
          html += '<div class="small" style="opacity:.8; margin-top:2px;">Prioritize: Hold tactic, loss reduction gear, balanced units</div>';
          html += '</div>';
        } else if (context === "raid") {
          html += '<div style="margin-top:8px; padding:6px; border:1px solid rgba(255,200,0,0.3); border-radius:4px; background:rgba(255,200,0,0.1);">';
          html += '<div class="small" style="color:#ffc800; font-weight:600;">Recommended: Raid Build (loot focus)</div>';
          html += '<div class="small" style="opacity:.8; margin-top:2px;">Prioritize: Aggressive tactic, loot boost gear, high damage units</div>';
          html += '</div>';
        } else {
          html += '<div style="margin-top:8px; padding:6px; border:1px solid rgba(255,100,100,0.3); border-radius:4px; background:rgba(255,100,100,0.1);">';
          html += '<div class="small" style="color:#faa; font-weight:600;">Recommended: PvP Build (burst focus)</div>';
          html += '<div class="small" style="opacity:.8; margin-top:2px;">Prioritize: Aggressive tactic, damage boost gear, scout units</div>';
          html += '</div>';
        }
        
        container.innerHTML = html;
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("renderUnits failed: " + e);
  }
};

// KROK 37: Render tactics dropdown from backend
window.__ui_pvp_renderTactics = function renderTactics(status) {
  const select = window.__AURION_$("atkTactic") || window.__AURION_$("tileTactic");
  if (!select) return;
  
  try {
    const tactics = status.tactics || status.available_tactics || [
      {id: "", name: "Default", desc: "Standard combat"},
      {id: "AGGRESSIVE_PUSH", name: "Aggressive Push", desc: "Higher attack, lower defense"},
      {id: "FORTIFY_DELAY", name: "Fortify Delay", desc: "Higher defense, lower attack"}
    ];
    
    // Load last selected tactic
    const lastTactic = window.localStorage.getItem('aurion.last_tactic') || "";
    
    select.innerHTML = '';
    for (const tactic of tactics) {
      const opt = document.createElement('option');
      opt.value = tactic.id || tactic;
      opt.textContent = (tactic.name || tactic.id || tactic) + (tactic.desc ? ` - ${tactic.desc}` : '');
      if (tactic.id === lastTactic || (!lastTactic && opt.value === "")) {
        opt.selected = true;
      }
      select.appendChild(opt);
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("renderTactics failed: " + e);
  }
};

// KROK 38: Render spells dropdown from backend
// KROK 65: In PLAY mode, show only 1-2 early spells
window.__ui_pvp_renderSpells = function renderSpells(status) {
  const select = window.__AURION_$("atkSpell");
  if (!select) return;
  
  try {
    const mode = (typeof uiGetMode === 'function' ? uiGetMode() : 'play');
    const allSpells = status.available_spells || status.spells || [];
    const mana = Number(status.mana || status.resources?.mana || 0);
    
    // KROK 65: Filter spells in PLAY mode
    let spells = allSpells;
    if (mode === 'play') {
      // PLAY: Only show spells tagged early=true, or whitelist if backend lacks tags
      spells = allSpells.filter(spell => {
        // Check if backend provides early tag
        if (spell.early === true || spell.tags && spell.tags.includes('early')) {
          return true;
        }
        // Whitelist common early spell IDs if backend doesn't tag
        const spellId = (spell.id || "").toLowerCase();
        const earlyWhitelist = ['heal', 'shield', 'boost', 'minor_heal', 'basic_shield'];
        return earlyWhitelist.some(early => spellId.includes(early));
      });
      // Limit to max 2 spells in PLAY mode
      if (spells.length > 2) {
        spells = spells.slice(0, 2);
      }
    }
    // DEV: Show all spells
    
    select.innerHTML = '<option value="">None</option>';
    for (const spell of spells) {
      const opt = document.createElement('option');
      const spellId = spell.id || spell;
      const spellName = spell.name || spellId;
      const cost = Number(spell.cost || spell.mana_cost || 0);
      const cooldown = Number(spell.cooldown_until_tick || 0);
      const currentTick = Number((status.world && status.world.tick) || 0);
      const onCooldown = cooldown > currentTick;
      const canAfford = mana >= cost;
      
      opt.value = spellId;
      let label = spellName;
      if (cost > 0) label += ` (${cost} mana)`;
      if (onCooldown) label += ` [CD: ${cooldown - currentTick} ticks]`;
      if (!canAfford) label += ` [insufficient mana]`;
      opt.textContent = label;
      opt.disabled = onCooldown || !canAfford;
      select.appendChild(opt);
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("renderSpells failed: " + e);
  }
};

// KROK 3.3: PvP attack function
window.__ui_pvp_sendAttack = async function sendAttack() {
  // C2: Visible error signals in critical paths + KROK 4: Doctor log
  try {
    const pid = playerId();
    const fromId = (window.__AURION_$("atkFrom").value || "").trim();
    const toId = (window.__AURION_$("atkTo").value || "").trim();
    
    // KROK 36: Build troops dynamically from all unit inputs
    const status = window.__lastStatus || {};
    const units = status.available_units || status.units || status.army || {};
    const unitTypes = Object.keys(units).length > 0 ? Object.keys(units) : Object.keys(status.troops || {});
    
    const troops = {};
    let totalTroops = 0;
    for (const unitType of unitTypes) {
      const input = window.__AURION_$(`unit_${unitType}`);
      if (input) {
        const count = parseInt(input.value || "0", 10) || 0;
        if (count > 0) {
          troops[unitType] = count;
          totalTroops += count;
        }
      }
    }
    
    // Fallback to old inputs if new ones don't exist
    if (totalTroops === 0) {
      const n = parseInt(window.__AURION_$("atkCount").value || "0", 10);
      if (n > 0) troops.militia = n;
      totalTroops = n;
    }

    if (!fromId || !toId || totalTroops === 0) {
      show("attackOut", {error: "missing from/to/count"});
      betaToast("Attack: missing from/to/count");
      if (typeof uiDoctorLog === 'function') uiDoctorLog("sendAttack: missing from/to/count");
      return;
    }
    
    // KROK 37: Get tactic from dropdown
    const tacticSelect = window.__AURION_$("atkTactic") || window.__AURION_$("tileTactic");
    const tactic = tacticSelect ? (tacticSelect.value || "").trim() : "";
    if (tactic) {
      // Save to localStorage
      window.localStorage.setItem('aurion.last_tactic', tactic);
    }
    
    // KROK 38: Get spell from dropdown
    const spellSelect = window.__AURION_$("atkSpell");
    const spell = spellSelect ? (spellSelect.value || "").trim() : "";

    const body = {
      player_id: pid,
      type: "ATTACK",
      payload: {
        from_village_id: fromId,
        to_village_id: toId,
        troops: troops
      }
    };
    
    // KROK 37: Add tactic if selected
    if (tactic) {
      body.payload.tactic = tactic;
    }
    
    // KROK 38: Add spell if selected
    if (spell) {
      body.payload.spell_id = spell;
    }

    // KROK 10: Structured Doctor log
    if (typeof uiDoctorHeader === 'function') uiDoctorHeader("sendAttack");
    if (typeof uiDoctorKV === 'function') {
      uiDoctorKV("endpoint", "POST /api/game/command");
      uiDoctorKV("type", "ATTACK");
      uiDoctorKV("from", fromId);
      uiDoctorKV("to", toId);
      uiDoctorKV("troops", JSON.stringify(troops));
    }
    const r = await apiPost("/api/game/command", body);
    if (typeof uiDoctorKV === 'function') {
      uiDoctorKV("response_status", r && r.status || "none");
      uiDoctorKV("error", r && r.data && r.data.error || "none");
      if (r && r.data && r.data.world && r.data.world.tick) {
        uiDoctorKV("tick", r.data.world.tick);
      }
    }
  
    // KROK 29 & KROK 53: Show PvP error feedback with cooldown/newbie protection info
    if (r && r.status >= 400 && r.data) {
      const errorCode = r.data.error || r.data.reason || "";
      const errorMsg = (typeof humanError === 'function' ? humanError(errorCode) : null) || errorCode;
      const protectionUntil = r.data.protection_until_tick || null;
      const cooldownUntil = r.data.cooldown_until_tick || null;
      
      let msg = errorMsg;
      if (protectionUntil) {
        const st = window.__lastStatus || {};
        const currentTick = Number((st.world && st.world.tick) || 0);
        const ticksLeft = Math.max(0, protectionUntil - currentTick);
        msg += ` (protected: ${ticksLeft} ticks left)`;
      }
      if (cooldownUntil) {
        const st = window.__lastStatus || {};
        const currentTick = Number((st.world && st.world.tick) || 0);
        const ticksLeft = Math.max(0, cooldownUntil - currentTick);
        msg += ` (cooldown: ${ticksLeft} ticks left)`;
      }
      
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', msg);
      } else {
        betaToast(msg);
      }
      show("attackOut", {error: errorCode, protection_until_tick: protectionUntil, cooldown_until_tick: cooldownUntil});
      return;
    }
    
    // KROK 27: Show success banner
    if (r && r.status === 200) {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('ok', 'Attack sent!');
      }
    }
    
    show("attackOut", r);
    
    // KROK 6: Auto-open report + replay after first attack (using API, not DOM regex)
    if (r && r.status === 200) {
      let tries = 0;
      let firstReportId = null;
      const iv = setInterval(async () => {
        try {
          tries += 1;
          await loadReports(false);
          
          if (!firstReportId && tries >= 2) {
            try {
              // KROK 6: Use API instead of DOM regex
              const pid = playerId();
              const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
              const listUrl = hasInit ? `/api/game/reports` : `/api/game/reports?player_id=${encodeURIComponent(pid)}`;
              const rr = await apiGet(listUrl);
              
              if (rr && rr.status === 200 && rr.data && Array.isArray(rr.data.reports)) {
                const battleReport = rr.data.reports.find(x => typeof x === "string" && x.startsWith("battle_"));
                if (battleReport) {
                  firstReportId = battleReport;
                  await openReportById(battleReport);
                  try {
                    if (typeof loadReplay === 'function') {
                      await loadReplay();
                    }
                  } catch(e) {
                    betaToast("Failed to load replay: " + e);
                  }
                  try { travianTab("reports"); } catch(e) {}
                }
              }
            } catch(e) {
              betaToast("Failed to auto-open report: " + e);
              if (typeof uiDoctorLog === 'function') uiDoctorLog("sendAttack: auto-open report failed: " + e);
            }
          }
          
          if (tries >= 6) clearInterval(iv);
        } catch(e) {
          if (tries >= 6) clearInterval(iv);
        }
      }, 1500);
    }
    
    await refreshAll();
  } catch (e) {
    betaToast("Attack error: " + e);
    show("attackOut", {error: String(e)});
    if (typeof uiDoctorLog === 'function') uiDoctorLog("sendAttack: error: " + e);
  }
};

// Global wrapper
window.sendAttack = window.__ui_pvp_sendAttack;
