// UI Alliance Module: alliance create/join/roster
// KROK 17.1: Alliance UI minimum

// Helper functions (if not available globally)
if (typeof escapeHtml === 'undefined') {
  window.escapeHtml = function escapeHtml(s) {
    if (typeof s !== 'string') s = String(s || '');
    const div = document.createElement('div');
    div.textContent = s;
    return div.innerHTML;
  };
}

function __ui_isDevOn() {
  try {
    if (document.body && document.body.classList && document.body.classList.contains('devOn')) return true;
  } catch (e) {
    // ignore
  }
  return false;
}

function __ui_alliance_showRaw(r) {
  if (__ui_isDevOn()) {
    show('allianceOut', r);
  }
}

function __ui_alliance_bindJoinButtons(outEl) {
  if (!outEl) return;
  if (outEl.__aurionAllianceJoinBound) return;
  outEl.__aurionAllianceJoinBound = true;

  outEl.addEventListener('click', (ev) => {
    const tgt = ev && ev.target ? ev.target : null;
    if (!tgt || typeof tgt.closest !== 'function') return;
    const btn = tgt.closest('button[data-action="join-alliance"]');
    if (!btn) return;
    const aid = btn.getAttribute('data-alliance-id') || '';
    if (typeof window.__ui_alliance_joinAlliance === 'function') {
      window.__ui_alliance_joinAlliance(aid);
    }
  });
}

// Load alliance list
window.__ui_alliance_loadAlliances = async function loadAlliances() {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/alliances` : `/api/game/alliances?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  const out = window.__AURION_$("allianceOut");
  if (out) {
    __ui_alliance_showRaw(r);
    if (!__ui_isDevOn()) {
      __ui_alliance_bindJoinButtons(out);
      const items = (r && r.data && Array.isArray(r.data.items)) ? r.data.items : [];
      if (!items.length) {
        out.innerHTML = '<div class="muted">(no alliances)</div>';
      } else {
        const rows = items.slice(0, 50).map((a) => {
          const id = escapeHtml(a && a.alliance_id ? a.alliance_id : '');
          const tag = escapeHtml(a && a.tag ? a.tag : '');
          const name = escapeHtml(a && a.name ? a.name : '');
          const members = (a && typeof a.members_count === 'number') ? a.members_count : (a && Array.isArray(a.members) ? a.members.length : null);
          const m = (members === null) ? '' : ` <span class="muted">(${members})</span>`;
          return `
            <div class="card" style="padding:10px;margin:8px 0;">
              <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                <div style="font-weight:700">${tag}</div>
                <div class="muted">${name}</div>
                <div style="margin-left:auto"></div>
                ${m}
                <button class="btn" data-action="join-alliance" data-alliance-id="${id}">Join</button>
              </div>
            </div>
          `;
        }).join('');
        out.innerHTML = rows;
      }
    }
  }
  return r;
};

// Create alliance
window.__ui_alliance_createAlliance = async function createAlliance(tag, name) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const r = await apiPost("/api/game/alliances/create", {
    player_id: pid,
    tag: String(tag || "").trim(),
    name: String(name || "").trim()
  });
  __ui_alliance_showRaw(r);
  await refreshAll();
  await loadAlliances();
  return r;
};

// Join alliance
window.__ui_alliance_joinAlliance = async function joinAlliance(allianceId) {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const r = await apiPost("/api/game/alliances/join", {
    player_id: pid,
    alliance_id: String(allianceId || "").trim()
  });
  __ui_alliance_showRaw(r);
  
  // KROK 27: Show banner
  if (r && r.status === 200) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('ok', 'Joined alliance!');
    }
  } else {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Failed to join alliance');
    }
  }
  
  await refreshAll();
  await loadAlliances();
  return r;
};

// Leave alliance
window.__ui_alliance_leaveAlliance = async function leaveAlliance() {
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const r = await apiPost("/api/game/alliances/leave", {
    player_id: pid
  });
  __ui_alliance_showRaw(r);
  await refreshAll();
  await loadAlliances();
  return r;
};

// KROK 31: Render alliance roster and social info
window.__ui_alliance_renderAlliance = function renderAlliance(allianceData) {
  const out = window.__AURION_$("allianceOut");
  if (!out) return;
  if (!allianceData) {
    if (!__ui_isDevOn()) {
      out.innerHTML = '<div class="muted">Not in an alliance yet. Create one or join by TAG.</div>';
    }
    return;
  }
  
  try {
    const tag = allianceData.tag || "";
    const name = allianceData.name || "";
    const members = Array.isArray(allianceData.members) ? allianceData.members : [];
    const roles = (allianceData.roles && typeof allianceData.roles === 'object') ? allianceData.roles : {};
    const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
    const myRole = roles[pid] || "member";
    
    let html = `<div style="font-weight:600; margin-bottom:8px;">Alliance: [${escapeHtml(tag)}] ${escapeHtml(name)}</div>`;
    html += `<div class="small" style="margin-bottom:4px;">Your role: ${escapeHtml(myRole)}</div>`;
    html += `<div class="small" style="margin-bottom:8px;"><b>Roster (${members.length}):</b></div>`;
    html += `<ul style="margin:0; padding-left:20px;">`;
    for (const memberId of members) {
      const role = roles[memberId] || "member";
      html += `<li class="small">${escapeHtml(String(memberId))} (${escapeHtml(role)})</li>`;
    }
    html += `</ul>`;
    
    out.innerHTML = html;
  } catch(e) {
    out.innerHTML = `<div class="small">Error rendering alliance: ${e}</div>`;
  }
};

// KROK 26: Unified refresh entrypoint
window.__ui_alliance_refresh = async function refreshAlliance(status) {
  if (!status) return null;
  
  // Check if player is in alliance
  const alliance = status.alliance || {};
  if (alliance.tag || alliance.alliance_id) {
    // Load full alliance data
    const r = await loadAlliances();
    if (r && r.status === 200 && r.data && r.data.alliance) {
      window.__ui_alliance_renderAlliance(r.data.alliance);
    }
  }
  return null;
};
