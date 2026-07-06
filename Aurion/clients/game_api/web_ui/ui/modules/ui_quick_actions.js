// UI Quick Actions Module: 1-click macro actions (belief: player can act without reading)
// v183: Surface deterministic command templates that already exist in __ui_map_executeCtaAction.
//
// Determinism note:
// - UI only. No randomness.
// - Ordering is stable (sorted keys).
// - Decisions are derived from the current status snapshot.

(function(){
  const LAST_ACTION_KEY = 'aurion.ui.last_action.v1';
  const PENDING_ACTION_KEY = 'aurion.ui.pending_action.v1';
  let _lastTick = 0;

  function $(id){
    try{ if (typeof window.__AURION_$ === 'function') return window.__AURION_$(id); }catch(e){}
    return document.getElementById(id);
  }
  function _safeInt(v, d){
    const n = parseInt(v, 10);
    return Number.isFinite(n) ? n : (d||0);
  }
  function _dist2(ax, ay, bx, by){
    const dx = _safeInt(ax,0) - _safeInt(bx,0);
    const dy = _safeInt(ay,0) - _safeInt(by,0);
    return dx*dx + dy*dy;
  }

  function _meXY(status){
    try{
      const v = status && status.village ? status.village : null;
      const x = _safeInt((v && (v.x ?? v.tile_x ?? v.cx)) ?? status.x ?? 0, 0);
      const y = _safeInt((v && (v.y ?? v.tile_y ?? v.cy)) ?? status.y ?? 0, 0);
      return {x:x, y:y};
    }catch(e){ return {x:0,y:0}; }
  }

  function _tilesFlat(){
    const tiles = (window._play && Array.isArray(window._play.last_tiles_flat)) ? window._play.last_tiles_flat : [];
    return tiles;
  }

  function _findNearestNpcTier1(status){
    const me = _meXY(status||{});
    const tiles = _tilesFlat();
    let best = null;
    let bestD = null;
    for (let i=0;i<tiles.length;i++){
      const t = tiles[i];
      if (!t || typeof t !== 'object') continue;
      const v = t.village && typeof t.village === 'object' ? t.village : null;
      const npc = v && v.npc && typeof v.npc === 'object' ? v.npc : null;
      if (!npc) continue;
      const tier = _safeInt(npc.tier, 0);
      if (tier !== 1) continue;
      const x = _safeInt(t.x, null);
      const y = _safeInt(t.y, null);
      if (x === null || y === null) continue;
      const d = _dist2(me.x, me.y, x, y);
      if (bestD === null || d < bestD || (d === bestD && ((x - best.x) || (y - best.y)))){
        best = {x:x, y:y, tier:tier};
        bestD = d;
      }
    }
    return best;
  }

  function _findNearestDungeon(status){
    const me = _meXY(status||{});
    const tiles = _tilesFlat();
    let best = null;
    let bestD = null;
    for (let i=0;i<tiles.length;i++){
      const t = tiles[i];
      if (!t || typeof t !== 'object') continue;
      const poi = (t.poi && typeof t.poi === 'object') ? t.poi : null;
      if (!poi || String(poi.type||'') !== 'dungeon') continue;
      const x = _safeInt(t.x, null);
      const y = _safeInt(t.y, null);
      if (x === null || y === null) continue;
      const tier = _safeInt(poi.tier, 0);
      const d = _dist2(me.x, me.y, x, y);
      if (bestD === null || d < bestD || (d === bestD && ((x - best.x) || (y - best.y)))){
        best = {x:x, y:y, tier:tier};
        bestD = d;
      }
    }
    return best;
  }

  function _btn(label, action, css){
    const safeLabel = (typeof window.escapeHtml === 'function') ? window.escapeHtml(String(label||'')) : String(label||'');
    const cls = css ? String(css) : '';
    return `<button type="button" class="${cls}" data-qa="${String(action||'')}">${safeLabel}</button>`;
  }

  function _render(status){
    const card = $("quickActionsCard");
    const body = $("quickActionsBody");
    const meta = $("quickActionsMeta");
    if (!card || !body || !meta) return;

    // Only show when player exists (game mode).
    try{
      const st = status || window.__lastStatus || null;
      const hasVillage = !!(st && st.village && st.village.id);
      const mode = (window._play && window._play.mode) ? String(window._play.mode) : '';
      const shouldShow = hasVillage || mode === 'play';
      card.style.display = shouldShow ? 'block' : 'none';
      if (!shouldShow) return;
    }catch(e){ card.style.display = 'none'; return; }

    const st = status || window.__lastStatus || {};
    const npc = _findNearestNpcTier1(st);
    const dg = _findNearestDungeon(st);
    const tick = _safeInt(st && st.world ? st.world.tick : 0, 0);
    _lastTick = tick;

    const parts = [];
    parts.push(`tick ${tick}`);
    parts.push(npc ? `nearest NPC T1 @ (${npc.x},${npc.y})` : 'no NPC T1 visible');
    parts.push(dg ? `nearest dungeon @ (${dg.x},${dg.y})` : 'no dungeon visible');
    meta.textContent = parts.join(' · ');

    // v190: loop glue — show last action + pending/resolved state.
    const loopEl = $("quickActionsLoopMeta");
    if (loopEl) {
      const last = _loadJson(LAST_ACTION_KEY);
      const pending = _loadJson(PENDING_ACTION_KEY);
      const lastLabel = last && last.label ? String(last.label) : '';
      const lastAct = last && last.action ? String(last.action) : '';
      const lastTick = _safeInt(last && last.tick ? last.tick : 0, 0);
      const pendAct = pending && pending.action ? String(pending.action) : '';
      const pendTick = _safeInt(pending && pending.tick ? pending.tick : 0, 0);
      const statusText = pendAct ? ('PENDING: ' + pendAct + ' @ tick ' + pendTick) : 'READY';
      loopEl.textContent = (lastLabel || lastAct) ? ('Last: ' + (lastLabel || lastAct) + ' @ tick ' + lastTick + ' · ' + statusText) : statusText;
    }

    // Action set is stable and intentional.
    const rows = [];
    rows.push(_btn('Safe raid nearest NPC', 'map:attack:npc:safe', 'primary'));
    rows.push(_btn('Dungeon raid (safe)', 'dungeon:raid:safe', 'secondary'));
    rows.push(_btn('Claim best adjacent', 'map:claim:best', 'secondary'));
    rows.push(_btn('Scan (radius 8)', 'map:scan:8', 'ghost'));
    body.innerHTML = rows.join('');
  }

  function _installOnce(){
    if (window.__ui_quick_actions_installed) return;
    window.__ui_quick_actions_installed = true;
    const card = $("quickActionsCard");
    const body = $("quickActionsBody");
    const refreshBtn = $("quickActionsRefresh");
    if (refreshBtn){
      refreshBtn.addEventListener('click', (ev)=>{
        ev.preventDefault();
        ev.stopPropagation();
        _render(window.__lastStatus || null);
      });
    }
    if (body){
      body.addEventListener('click', (ev)=>{
        const btn = ev && ev.target && ev.target.closest ? ev.target.closest('button[data-qa]') : null;
        if (!btn) return;
        const action = String(btn.getAttribute('data-qa')||'').trim();
        if (!action) return;
        const label = String((btn.textContent||'') ).trim();
        _rememberAction(action, label, _lastTick);
        try{
          if (typeof window.__ui_map_executeCtaAction === 'function') {
            window.__ui_map_executeCtaAction(action);
          }
        }catch(e){
          try{ if (typeof window.betaToast === 'function') window.betaToast('Quick action failed: ' + e); }catch(_e){}
        }
      });
    }
    if (card){
      // Mark anchor for static tests.
      try{ card.setAttribute('data-belief', 'quick_actions_v1'); }catch(e){}
    }
  }

  function _loadJson(key){
    try{
      const raw = localStorage.getItem(String(key||''));
      if (!raw) return null;
      const j = JSON.parse(String(raw));
      return (j && typeof j === 'object') ? j : null;
    }catch(_e){
      return null;
    }
  }

  function _saveJson(key, obj){
    try{
      if (!key) return;
      localStorage.setItem(String(key), JSON.stringify(obj));
    }catch(_e){
      // no-op
    }
  }

  function _rememberAction(action, label, tick){
    const a = String(action||'').trim();
    if (!a) return;
    const t = _safeInt(tick, 0);
    _saveJson(LAST_ACTION_KEY, { action: a, label: String(label||''), tick: t, resolved_report_id: '' });
    _saveJson(PENDING_ACTION_KEY, { action: a, tick: t });
    try{ _render(window.__lastStatus || null); }catch(_e){}
  }

  window.__ui_quick_actions_refresh = function(status){
    _installOnce();
    _render(status || window.__lastStatus || null);
  };
})();
