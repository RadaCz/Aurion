// UI Research Module: research tree (KROK 39)
// UI is just frontend, no logic

// Load research status
window.__ui_research_loadResearch = async function loadResearch() {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/state` : `/api/game/state?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  
  const out = window.__AURION_$("researchOut");
  if (!out) return r;
  
  try {
    const status = (r && r.status === 200 && r.data) ? r.data : null;
    if (!status) {
      out.textContent = "No research data";
      return r;
    }
    
    // KROK 39: Get research from backend (no UI logic)
    const research = status.research || {};
    const available = research.available || [];
    const completed = research.completed || [];
    const locked = research.locked || [];
    
    let html = '<div style="margin-top:8px;">';
    
    if (available.length > 0) {
      html += '<div class="small" style="font-weight:600; margin-bottom:6px;">Available Research</div>';
      for (const tech of available) {
        const techId = tech.id || tech;
        const techName = tech.name || techId;
        const techDesc = tech.description || "";
        const prerequisites = tech.prerequisites || [];
        const effect = tech.effect || tech.effect_summary || "";
        
        html += `<div style="padding:8px; border:1px solid #7ee787; border-radius:6px; margin-bottom:6px;">`;
        html += `<div style="font-weight:600;">${escapeHtml(techName)}</div>`;
        if (techDesc) html += `<div class="small" style="opacity:.85; margin-top:4px;">${escapeHtml(techDesc)}</div>`;
        if (prerequisites.length > 0) {
          html += `<div class="small" style="opacity:.7; margin-top:4px;">Requires: ${prerequisites.map(p => escapeHtml(String(p))).join(", ")}</div>`;
        }
        if (effect) html += `<div class="small" style="opacity:.9; margin-top:4px; color:var(--accent);">Effect: ${escapeHtml(String(effect))}</div>`;
        html += `<button data-action="research-start" data-tech-id="${escapeHtml(techId)}" style="margin-top:6px;">Start Research</button>`;
        html += `</div>`;
      }
    }
    
    if (completed.length > 0) {
      html += '<div class="small" style="font-weight:600; margin-top:12px; margin-bottom:6px;">Completed</div>';
      for (const tech of completed) {
        const techName = tech.name || tech.id || tech;
        html += `<div class="small" style="opacity:.7; padding:4px;">✓ ${escapeHtml(String(techName))}</div>`;
      }
    }
    
    if (locked.length > 0) {
      html += '<div class="small" style="font-weight:600; margin-top:12px; margin-bottom:6px;">Locked</div>';
      for (const tech of locked) {
        const techName = tech.name || tech.id || tech;
        const lockReason = tech.lock_reason || tech.why_locked || "Requirements not met";
        html += `<div style="padding:6px; border:1px solid #666; border-radius:4px; margin-bottom:4px; opacity:.6;">`;
        html += `<div>${escapeHtml(String(techName))}</div>`;
        html += `<div class="small" style="margin-top:2px;">${escapeHtml(String(lockReason))}</div>`;
        html += `</div>`;
      }
    }
    
    html += '</div>';
    out.innerHTML = html;
  } catch(e) {
    out.textContent = "Error loading research: " + e;
  }
  
  return r;
};

// Start research (backend handles logic)
window.__ui_research_startResearch = async function startResearch(techId) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const r = await apiPost("/api/game/command", {
    player_id: pid,
    type: "RESEARCH",
    payload: { tech_id: String(techId || "").trim() },
    client_request_id: reqId(`research_${techId}`)
  });
  
  if (r && r.status === 200) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('ok', 'Research started!');
    }
  } else {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Failed to start research');
    }
  }
  
  await refreshAll();
  if (typeof window.__ui_research_loadResearch === 'function') {
    await window.__ui_research_loadResearch();
  }
  return r;
};

// Global wrapper
window.loadResearch = window.__ui_research_loadResearch;
window.startResearch = window.__ui_research_startResearch;

// Attach event listeners (no inline onclick)
if (!window.__ui_research_listeners_added) {
  window.__ui_research_listeners_added = true;
  document.addEventListener('click', async (ev) => {
    const btn = ev.target && ev.target.closest ? ev.target.closest('button[data-action]') : null;
    if (!btn) return;
    const action = String(btn.getAttribute('data-action') || '').trim();
    if (!action) return;
    
    if (action === 'research-start') {
      ev.preventDefault();
      ev.stopPropagation();
      const techId = String(btn.getAttribute('data-tech-id') || '');
      if (techId && typeof window.__ui_research_startResearch === 'function') {
        await window.__ui_research_startResearch(techId);
      }
    }
  });
}
