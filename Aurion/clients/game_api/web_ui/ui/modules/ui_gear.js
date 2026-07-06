// UI Gear Module: equipment slots + stash (KROK 62)

// Helper: escape HTML
function escapeHtml(text) {
  if (typeof text !== 'string') text = String(text || '');
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

// KROK 62: Render gear slots (head/body/weapon) and stash
window.__ui_gear_renderGear = function renderGear(status) {
  const panel = window.__AURION_$("gearPanel") || window.__AURION_$("inventoryBox");
  if (!panel) return;
  
  try {
    // KROK 123.1: Declare isPlay at function start (not inside loop) to prevent ReferenceError
    const mode = (typeof uiGetMode === 'function') ? uiGetMode() : 'play';
    const isPlay = (mode === 'play');
    
    const inventory = status.inventory || {};
    const equipped = inventory.equipped || {};
    const stash = inventory.stash || inventory.items || [];

    // Inventory focus (UI-only): allow Map HUD to deep-link into Inventory with context.
    let invFocus = null;
    try {
      if (typeof localStorage !== 'undefined') {
        invFocus = localStorage.getItem('aurion_inventory_focus_v1');
      }
    } catch (e) { /* UI-only */ }
    
    let html = '<h3>Gear</h3>';

    if (invFocus) {
      html += '<div style="margin-top:10px; padding:8px; border:1px solid #3aa; border-radius:8px; background:rgba(80,180,200,0.10);">';
      html += `<div class="small" style="font-weight:600; margin-bottom:6px;">Focus: <span style="opacity:.9;">${escapeHtml(invFocus)}</span></div>`;
      if (String(invFocus || '').startsWith('key/')) {
        html += '<div class="small" style="opacity:.85; margin-bottom:6px;">Tip: Use Map guidance (Next target) to find / enter the dungeon.</div>';
      }
      html += '<div style="display:flex; gap:6px; flex-wrap:wrap;">';
      html += '<button style="font-size:10px; padding:4px 8px;" data-action="inv_focus_map">Map</button>';
      html += '<button style="font-size:10px; padding:4px 8px;" data-action="inv_focus_clear">Clear</button>';
      html += '</div>';
      html += '</div>';
    }
    
    // KROK 62: Gear slots (head/body/weapon)
    html += '<div style="margin-top:12px;"><b>Equipped:</b></div>';
    html += '<div style="display:flex; gap:8px; margin-top:6px; flex-wrap:wrap;">';
    
    const slots = [
      {id: 'head', name: 'Head'},
      {id: 'body', name: 'Body'},
      {id: 'weapon', name: 'Weapon'}
    ];
    
    for (const slot of slots) {
      const item = equipped[slot.id] || null;
      html += `<div style="padding:8px; border:1px solid #444; border-radius:6px; min-width:100px; background:rgba(0,0,0,0.3);">`;
      html += `<div class="small" style="font-weight:600; margin-bottom:4px;">${escapeHtml(slot.name)}</div>`;
      if (item) {
        html += `<div class="small">${escapeHtml(item.name || item.id || "Item")}</div>`;
        // KROK 108: Lock gear actions in PLAY mode (Varianta A)
        const mode = (typeof uiGetMode === 'function') ? uiGetMode() : 'play';
        const isPlay = (mode === 'play');
        if (isPlay) {
          html += `<div class="small" style="margin-top:4px; opacity:.6; font-size:9px;">🔒 Gear effects coming soon</div>`;
        } else {
          html += `<button data-action="gear-unequip" data-slot="${escapeHtml(slot.id)}" style="margin-top:4px; font-size:10px; padding:4px;">Unequip</button>`;
        }
      } else {
        html += `<div class="small" style="opacity:.5;">Empty</div>`;
      }
      html += `</div>`;
    }
    
    html += '</div>';
    
    // KROK 62: Stash (list of items)
    html += '<div style="margin-top:16px;"><b>Stash:</b></div>';
    if (Array.isArray(stash) && stash.length > 0) {
      html += '<div style="max-height:200px; overflow:auto; margin-top:6px;">';
      for (const item of stash) {
        const itemId = item.id || item.item_id || "";
        const itemName = item.name || itemId;
        const itemRarity = item.rarity || "common";
        const itemAffix = item.affix || null;
        const canEquip = item.slot && ['head', 'body', 'weapon'].includes(item.slot);
        
        // KROK 89: Display rarity and affix
        const rarityColors = {
          "common": "#888",
          "rare": "#4a9",
          "epic": "#a4a"
        };
        const rarityColor = rarityColors[itemRarity] || "#888";
        
        html += `<div style="padding:6px; border:1px solid ${rarityColor}; border-radius:4px; margin-bottom:4px; display:flex; justify-content:space-between; align-items:center; background:rgba(0,0,0,0.2);">`;
        html += `<div class="small" style="flex:1;">`;
        html += `<span style="color:${rarityColor}; font-weight:600;">${escapeHtml(itemRarity.toUpperCase())}</span> `;
        html += `${escapeHtml(itemName)}`;
        if (itemAffix) {
          html += ` <span style="opacity:.7;">(${escapeHtml(itemAffix)})</span>`;
        }
        
        // KROK 122: Preview value (what gear would give)
        // Note: isPlay is declared at function start (KROK 123.1)
        if (itemAffix && isPlay) {
          // Map affix to preview value
          const affixPreview = {
            "hp_boost": "+HP squad",
            "damage_boost": "+DMG",
            "armor_boost": "+Armor",
            "losses_reduction": "-LOSSES",
            "loot_boost": "+Loot (PvE)",
            "first_strike": "+First strike chance"
          };
          const preview = affixPreview[itemAffix] || `+${itemAffix}`;
          html += `<div class="small" style="margin-top:2px; color:#7ee787; font-size:9px; opacity:.8;">Preview: ${escapeHtml(preview)}</div>`;
        }
        html += `</div>`;
        if (canEquip) {
          // KROK 108: Lock gear actions in PLAY mode (Varianta A)
          // KROK 122: Show preview but keep buttons locked
          // Note: isPlay is declared at function start (KROK 123.1)
          if (isPlay) {
            html += `<div class="small" style="opacity:.6; font-size:9px; text-align:right;">🔒 Locked</div>`;
          } else {
            html += `<button data-action="gear-equip" data-item-id="${escapeHtml(itemId)}" data-slot="${escapeHtml(item.slot)}" style="font-size:10px; padding:4px 8px;">Equip</button>`;
          }
        }
        html += `</div>`;
      }
      html += '</div>';
    } else {
      html += '<div class="small" style="opacity:.7; margin-top:6px;">No items in stash</div>';
    }
    
    panel.innerHTML = html;
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("renderGear failed: " + e);
  }
};

// KROK 62: Equip gear
window.__ui_gear_equip = async function equipGear(itemId, slot) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  
  try {
    const r = await apiPost("/api/game/command", {
      player_id: pid,
      type: "EQUIP_GEAR",
      payload: {
        item_id: String(itemId || ""),
        slot: String(slot || "")
      },
      client_request_id: reqId(`equip_${itemId}_${slot}`)
    });
    
    if (r && r.status === 200) {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('ok', 'Gear equipped!');
      }
      await refreshAll();
    } else {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Failed to equip gear');
      }
    }
  } catch(e) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Equip error: ' + e);
    }
  }
};

// KROK 62: Unequip gear
window.__ui_gear_unequip = async function unequipGear(slot) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  
  try {
    const r = await apiPost("/api/game/command", {
      player_id: pid,
      type: "UNEQUIP_GEAR",
      payload: {
        slot: String(slot || "")
      },
      client_request_id: reqId(`unequip_${slot}`)
    });
    
    if (r && r.status === 200) {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('ok', 'Gear unequipped!');
      }
      await refreshAll();
    } else {
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Failed to unequip gear');
      }
    }
  } catch(e) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Unequip error: ' + e);
    }
  }
};

// KROK 63: Show dropped items after battle loss
window.__ui_gear_showDroppedItems = function showDroppedItems(report) {
  if (!report || report.outcome !== "DEFEAT") return;
  
  const dropped = report.dropped_items || report.lost_items || [];
  if (dropped.length === 0) return;
  
  let html = '<div style="padding:8px; border:1px solid #a33; border-radius:6px; margin-top:8px; background:rgba(255,100,100,0.1);">';
  html += '<div style="font-weight:600; color:#faa; margin-bottom:4px;">Dropped items:</div>';
  for (const item of dropped) {
    html += `<div class="small" style="margin-bottom:2px;">${escapeHtml(item.name || item.id || "Item")}</div>`;
  }
  html += '</div>';
  
  return html;
};

// Global wrappers
window.__ui_gear_refresh = function refresh(status) {
  window.__ui_gear_renderGear(status);
};

window.equipGear = window.__ui_gear_equip;
window.unequipGear = window.__ui_gear_unequip;
