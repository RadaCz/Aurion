// UI Research Meta Module: research effects display
// Shows current research effects from research.json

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
window.__ui_research_meta_render = async function renderResearchMeta() {
  const out = window.__AURION_$("researchMetaOut");
  if (!out) return;
  
  const pid = window.__AURION_player_id || '';
  if (!pid) {
    out.innerHTML = '<div class="small" style="opacity:.7;">Player ID required</div>';
    return;
  }
  
  let html = '<div style="display:flex; flex-direction:column; gap:16px;">';
  
  // Section: Research Effects
  html += '<div style="padding:12px; border:1px solid rgba(100,150,255,0.3); border-radius:8px; background:rgba(100,150,255,0.1);">';
  html += '<div style="font-weight:600; color:#6496ff; margin-bottom:8px;">🔬 Research Effects</div>';
  
  try {
    const r = await apiGet(`/api/game/research/effects?player_id=${encodeURIComponent(pid)}`);
    if (r && r.status === 200 && r.data) {
      const data = r.data;
      const enabled = Boolean(data.enabled);
      const effects = data.effects || {};
      
      if (!enabled) {
        html += '<div class="small" style="opacity:.7;">Research effects hooks disabled (world_config.research.enable_effect_hooks=false)</div>';
      } else if (Object.keys(effects).length === 0) {
        html += '<div class="small" style="opacity:.7;">No research effects active</div>';
      } else {
        html += '<div style="display:flex; flex-direction:column; gap:6px;">';
        
        // Display effects
        for (const [key, value] of Object.entries(effects)) {
          let displayValue = String(value);
          let label = key;
          
          // Format based on effect type
          if (key.includes('_milli')) {
            const milli = Number(value) || 1000;
            const percent = ((milli - 1000) / 10).toFixed(1);
            displayValue = percent >= 0 ? `+${percent}%` : `${percent}%`;
            label = key.replace('_milli', '').replace(/_/g, ' ');
          } else if (key.includes('_bp')) {
            const bp = Number(value) || 0;
            const percent = (bp / 100).toFixed(1);
            displayValue = bp >= 0 ? `-${percent}%` : `+${Math.abs(percent)}%`;
            label = key.replace('_bp', '').replace(/_/g, ' ');
          }
          
          html += '<div style="padding:6px; background:rgba(0,0,0,0.2); border-radius:4px;">';
          html += `<div style="font-weight:600; margin-bottom:2px;">${escapeHtml(label)}</div>`;
          html += `<div class="small">${escapeHtml(displayValue)}</div>`;
          html += '</div>';
        }
        
        html += '</div>';
      }
    } else {
      html += '<div class="small" style="opacity:.7;">Research effects not available</div>';
    }
  } catch(e) {
    html += '<div class="small" style="opacity:.7;">Error loading research effects</div>';
  }
  
  html += '</div>';
  html += '</div>';
  
  out.innerHTML = html;
};

// Auto-render on load if element exists
if (typeof window.__AURION_$ !== 'undefined') {
  const el = window.__AURION_$("researchMetaOut");
  if (el) {
    window.__ui_research_meta_render();
  }
}
