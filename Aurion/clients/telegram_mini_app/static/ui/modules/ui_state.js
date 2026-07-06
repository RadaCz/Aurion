// UI State Module: state fetch + cache
// Extracted from ui_core_impl.js for modularity

// KROK 27: Action result banner
window.uiShowBanner = function uiShowBanner(kind, text) {
  try {
    const banner = document.getElementById('actionBanner') || (typeof window.__AURION_$ === 'function' ? window.__AURION_$('actionBanner') : null);
    if (!banner) return;
    
    const colors = {
      ok: 'rgba(126,231,135,0.2)',
      warn: 'rgba(255,215,0,0.2)',
      error: 'rgba(255,100,100,0.2)'
    };
    const borders = {
      ok: '1px solid rgba(126,231,135,0.5)',
      warn: '1px solid rgba(255,215,0,0.5)',
      error: '1px solid rgba(255,100,100,0.5)'
    };
    
    banner.style.display = 'block';
    banner.style.background = colors[kind] || colors.ok;
    banner.style.border = borders[kind] || borders.ok;
    banner.style.padding = '8px 12px';
    banner.style.borderRadius = '8px';
    banner.style.marginTop = '8px';
    banner.textContent = String(text || '');
    
    // Auto-hide after 5 seconds
    setTimeout(() => {
      try { banner.style.display = 'none'; } catch(e) {}
    }, 5000);
  } catch(e) {
    console.error('uiShowBanner failed:', e);
  }
};

// KROK 4: Doctor log - unified logging for critical actions
window.uiDoctorLog = function uiDoctorLog(msg) {
  try {
    const doctor = document.getElementById('doctorOut') || (typeof window.__AURION_$ === 'function' ? window.__AURION_$('doctorOut') : null);
    if (doctor) {
      const prev = doctor.textContent || '';
      const timestamp = new Date().toISOString().substring(11, 19);
      doctor.textContent = (prev && prev !== '(empty)' ? (prev + '\n') : '') + `[${timestamp}] ${String(msg)}`;
    }
  } catch(e) {
    console.error('Doctor log failed:', e);
  }
};

// KROK 10: Structured Doctor log - session header
window.uiDoctorHeader = function uiDoctorHeader(label) {
  try {
    const doctor = document.getElementById('doctorOut') || (typeof window.__AURION_$ === 'function' ? window.__AURION_$('doctorOut') : null);
    if (doctor) {
      const prev = doctor.textContent || '';
      doctor.textContent = (prev && prev !== '(empty)' ? (prev + '\n') : '') + `\n==== ${String(label)} ====`;
    }
  } catch(e) {
    console.error('Doctor header failed:', e);
  }
};

// KROK 10: Structured Doctor log - key-value pair
window.uiDoctorKV = function uiDoctorKV(k, v) {
  try {
    const doctor = document.getElementById('doctorOut') || (typeof window.__AURION_$ === 'function' ? window.__AURION_$('doctorOut') : null);
    if (doctor) {
      const prev = doctor.textContent || '';
      doctor.textContent = (prev && prev !== '(empty)' ? (prev + '\n') : '') + `${String(k)}=${String(v)}`;
    }
  } catch(e) {
    console.error('Doctor KV failed:', e);
  }
};

// KROK 13.2: Mode management (PLAY/DEV)
window.uiGetMode = function uiGetMode() {
  try {
    const qs = new URLSearchParams(window.location.search || '');
    const forced = (qs.get('mode') || '').toLowerCase();
    const devFlag = (qs.get('dev') || '').toLowerCase();
    if (forced === 'dev' || devFlag === '1' || devFlag === 'true') return 'dev';
    if (forced === 'play') return 'play';

    // Default to play mode unless explicitly requested via query param.
    return 'play';
  } catch(e) {
    return 'play';
  }
};

window.uiSetMode = function uiSetMode(mode) {
  try {
    if (mode !== 'play' && mode !== 'dev') mode = 'play';
    window.localStorage.setItem('aurion.ui_mode', mode);
    // Update checkbox if exists
    const toggle = document.getElementById('modeToggle');
    if (toggle) toggle.checked = (mode === 'dev');
  } catch(e) {
    console.error('uiSetMode failed:', e);
  }
};

// KROK 16: Play HUD helper functions
window.__ui_state_calcPower = function calcPower(state) {
  try {
    const troops = state.troops || {};
    const buildings = (state.village && state.village.buildings) ? state.village.buildings : {};
    let power = 0;
    // Troop power
    power += Number(troops.militia || 0) * 1;
    power += Number(troops.archer || 0) * 2;
    power += Number(troops.scout || 0) * 1;
    // Building power
    power += Number(buildings.farm || 0) * 5;
    power += Number(buildings.barracks || 0) * 10;
    power += Number(buildings.warehouse || 0) * 5;
    power += Number(buildings.wall || 0) * 10;
    return power;
  } catch(e) {
    return 0;
  }
};

window.__ui_state_calcIncome = function calcIncome(state) {
  try {
    const prod = (state.village && state.village.production) ? state.village.production : {};
    return {
      wood: Number(prod.wood || 0),
      clay: Number(prod.clay || 0),
      iron: Number(prod.iron || 0),
      food: Number(prod.food || prod.crop || 0)
    };
  } catch(e) {
    return { wood: 0, clay: 0, iron: 0, food: 0 };
  }
};

window.__ui_state_getNextGoal = function getNextGoal(state) {
  try {
    // Use active quest step as next goal
    if (typeof window.__ui_quests_getActiveQuestStep === 'function') {
      const step = window.__ui_quests_getActiveQuestStep(state);
      if (step) {
        return step.title;
      }
    }
    return "Complete quests";
  } catch(e) {
    return "Continue playing";
  }
};

// KROK 72: Weekly score calculation
window.__ui_state_calcWeeklyScore = function calcWeeklyScore(state) {
  try {
    // Score = raid wins + dungeon clears + trades + votes
    const stats = state.stats || {};
    const weekly = stats.weekly || {};
    const score = Number(weekly.raid_wins || 0) + 
                  Number(weekly.dungeon_clears || 0) + 
                  Number(weekly.trades || 0) + 
                  Number(weekly.votes || 0);
    return score;
  } catch(e) {
    return 0;
  }
};

// KROK 12: Single source of truth for player/session
window.uiGetPlayerId = function uiGetPlayerId() {
  // Single source of truth for player/session.
  // IMPORTANT: Must be recursion-safe. This helper MUST NOT call playerId().
  // UI-only code is allowed to be defensive; runtime correctness must remain server-side.
  try {
    // Prefer cached value if already resolved by ui_core_impl.
    const cached = String(window.__aurion_cached_player_id || "").trim();
    if (cached) return cached;

    const stored = window.localStorage.getItem('aurion.last_player_id');
    if (stored && String(stored).trim()) return String(stored).trim();

    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.initDataUnsafe && Telegram.WebApp.initDataUnsafe.user) {
      const uid = Telegram.WebApp.initDataUnsafe.user.id;
      if (uid != null) return `tg_${uid}`;
    }
    return "";
  } catch (e) {
    console.error('uiGetPlayerId failed:', e);
    return "";
  }
};

window.uiGetSessionToken = function uiGetSessionToken() {
  try {
    const stored = window.localStorage.getItem('aurion_session_token');
    if (stored && String(stored).trim()) return String(stored).trim();
    return '';
  } catch(e) {
    console.error('uiGetSessionToken failed:', e);
    return '';
  }
};

// UI Game Mode: helper functions for village state and advanced panels
function hasVillageFromStatus(s) {
  try { return !!(s && s.village_id); } catch (e) { return false; }
}

function hasQuestCompleted(s, questId) {
  try {
    const quests = (s && s.quests && Array.isArray(s.quests)) ? s.quests : [];
    const q = quests.find(x => x && x.quest_id === questId);
    return !!(q && q.completed);
  } catch (e) { return false; }
}

function setAdvancedPanelsVisible(yes) {
  const nodes = document.querySelectorAll("[data-advanced='1']");
  for (let i = 0; i < nodes.length; i++) {
    try {
      nodes[i].style.display = yes ? "" : "none";
    } catch(e) {}
  }
}

async function loadStatus() {
  // Keep raw/debug output in statusOut, but the main cockpit is Village Home.
  const r = await loadVillageHome();
  show("statusOut", _annotateStatusForUI(r));
}

async function loadVillageHome() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);

  // Primary state call (canonical).
  const url = hasInit ? `/api/game/state` : `/api/game/state?player_id=${encodeURIComponent(pid)}`;
  let r = await apiGet(url);

  // Keep the last canonical state available for other UI components (replay viewer, map overlays).
  try {
    const d = (r && r.data && typeof r.data === "object") ? r.data : null;
    if (d) window.__ui_lastStatus = d;
  } catch (e) {
    // must never block rendering
  }

  // If the state payload does not include a fully-shaped village object (player-facing UI needs it),
  // enrich from existing endpoints without changing backend semantics.
  try {
    const d = (r && r.data && typeof r.data === "object") ? r.data : null;
    const v = d ? (d.village || {}) : {};
    const hasVillageId = !!String(v.id || d.village_id || v.village_id || "").trim();
    const hasRes = v && v.resources && typeof v.resources === "object";
    const hasCaps = v && v.caps && typeof v.caps === "object";
    const hasProd = v && v.production && typeof v.production === "object";

    if (d && (!hasVillageId || !hasRes || !hasCaps || !hasProd)) {
      // 1) discover village_id from villages list (owned by player if possible)
      const vr = await apiGet(hasInit ? `/api/game/villages` : `/api/game/villages?player_id=${encodeURIComponent(pid)}`);
      let vid = "";
      if (vr && vr.status === 200 && vr.data && Array.isArray(vr.data.items)) {
        const items = vr.data.items;
        // prefer owned
        const owned = items.find(x => x && String(x.owner_id||"")===String(pid));
        if (owned) vid = String(owned.village_id || "");
      }
      if (vid) {
        const vv = await apiGet(hasInit ? `/api/game/village?vid=${encodeURIComponent(vid)}` : `/api/game/village?vid=${encodeURIComponent(vid)}&player_id=${encodeURIComponent(pid)}`);
        if (vv && vv.status === 200 && vv.data && vv.data.schema === "village_view_v1") {
          d.village_id = String(vid);
          d.village = d.village || {};
          d.village.id = String(vid);
          d.village.resources = vv.data.resources || {};
          // caps: backend returns single storage_cap; UI expects per-resource caps.
          const cap = Number(vv.data.storage_cap || 0);
          d.village.caps = { wood: cap, clay: cap, iron: cap, food: cap };
          const pp = vv.data.production_per_tick || {};
          d.village.production = { wood: Number(pp.wood||0), clay: Number(pp.clay||0), iron: Number(pp.iron||0), food: Number(pp.food||0) };
          d.village.buildings = vv.data.buildings || {};
          d.village.fields = vv.data.fields || null;
          // troops in state are top-level; keep it, but if missing, use village troops.
          if (!d.troops) d.troops = vv.data.troops || {};
          // also expose coords for map centering
          d.village.x = vv.data.x;
          d.village.y = vv.data.y;
        }
      }
    }
  } catch(e) {
    // must never block rendering
  }

  renderVillageHome(r);
  try { await loadTutorial(); } catch(e) { /* must never block */ }
  return r;
}

// KROK 60: Unit catalog - map unit_id to display name, role, tier
window.__ui_state_unitCatalog = function uiUnitCatalog(status) {
  try {
    // Default catalog (can be overridden by backend)
    const catalog = {
      militia: { name: "Militia", role: "Villager", tier: 1, regen: "1/hour" },
      archer: { name: "Archer", role: "Villager", tier: 2, regen: "1/hour" },
      scout: { name: "Scout", role: "Villager", tier: 1, regen: "1/hour" }
    };
    
    // If backend provides unit catalog, merge it
    const backendCatalog = (status && status.unit_catalog) ? status.unit_catalog : {};
    for (const [unitId, info] of Object.entries(backendCatalog)) {
      if (info && typeof info === 'object') {
        catalog[unitId] = {
          name: info.display_name || info.name || unitId,
          role: info.role || "Villager",
          tier: Number(info.tier || 1),
          regen: info.regen || "1/hour"
        };
      }
    }
    
    return catalog;
  } catch(e) {
    // Fallback catalog
    return {
      militia: { name: "Militia", role: "Villager", tier: 1, regen: "1/hour" },
      archer: { name: "Archer", role: "Villager", tier: 2, regen: "1/hour" },
      scout: { name: "Scout", role: "Villager", tier: 1, regen: "1/hour" }
    };
  }
};
