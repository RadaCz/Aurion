// UI Markers Module: marker list + filters (UI-only)
// KROK 176: Human-signal assist — surface "what to click next" without reading raw map.
//
// Determinism note:
// - This is UI-only.
// - All ordering is stable (sorted).
// - No randomness, no time-based logic.

(function(){
  function _safeInt(v, d){
    const n = parseInt(v, 10);
    return Number.isFinite(n) ? n : (d||0);
  }
  function _dist2(ax, ay, bx, by){
    const dx = _safeInt(ax,0) - _safeInt(bx,0);
    const dy = _safeInt(ay,0) - _safeInt(by,0);
    return dx*dx + dy*dy;
  }
  function _tileRating(t){
    try{
      const r = (t && t.resources && typeof t.resources === 'object') ? t.resources : {};
      const w = _safeInt(r.wood||0,0);
      const c = _safeInt(r.clay||0,0);
      const i = _safeInt(r.iron||0,0);
      const f = _safeInt(r.food||r.crop||0,0);
      return w+c+i+f;
    }catch(e){ return 0; }
  }

  function _extractTiles(status){
    // Status shape evolves; accept multiple fields.
    if (!status || typeof status !== 'object') return [];
    const candidates = [];
    const keys = ["tiles","map_tiles","map","map_view","territory_tiles","visible_tiles"];
    for (let i=0;i<keys.length;i++){
      const k = keys[i];
      const v = status[k];
      if (Array.isArray(v)){
        for (let j=0;j<v.length;j++){
          const t = v[j];
          if (t && typeof t === 'object') candidates.push(t);
        }
      } else if (v && typeof v === 'object' && Array.isArray(v.tiles)){
        for (let j=0;j<v.tiles.length;j++){
          const t = v.tiles[j];
          if (t && typeof t === 'object') candidates.push(t);
        }
      }
    }
    // De-dup by "x,y"
    const byKey = new Map();
    for (let i=0;i<candidates.length;i++){
      const t = candidates[i];
      const x = _safeInt(t.x, null);
      const y = _safeInt(t.y, null);
      if (x === null || y === null) continue;
      const key = String(x)+","+String(y);
      if (!byKey.has(key)) byKey.set(key, t);
    }
    return Array.from(byKey.values());
  }

  function _extractThreatHotspots(status){
    const out = [];
    try{
      const rr = (status && Array.isArray(status.reports_recent)) ? status.reports_recent : [];
      for (let i=0;i<rr.length && i<16;i++){
        const r = rr[i];
        if (!r || typeof r !== 'object') continue;
        if (String(r.schema||"") !== "threat_report_v1") continue;
        const hs = r.hotspot;
        if (!hs || typeof hs !== 'object') continue;
        const x = _safeInt(hs.x, null);
        const y = _safeInt(hs.y, null);
        if (x === null || y === null) continue;
        out.push({x:x, y:y});
      }
    }catch(e){}
    // stable order
    out.sort((a,b)=> (a.x-b.x) || (a.y-b.y));
    // de-dup
    const seen = new Set();
    const uniq = [];
    for (let i=0;i<out.length;i++){
      const k = out[i].x+","+out[i].y;
      if (seen.has(k)) continue;
      seen.add(k);
      uniq.push(out[i]);
    }
    return uniq;
  }

  function _loadFilters(){
    // default: show the "actionable" ones
    const def = {npc:true, dungeon:true, threat:true, rich:true, claimed:false};
    try{
      const raw = localStorage.getItem("aurion.ui.marker_filters.v1");
      if (!raw) return def;
      const obj = JSON.parse(raw);
      if (!obj || typeof obj !== 'object') return def;
      const out = {};
      for (const k of Object.keys(def).sort()){
        out[k] = (k in obj) ? !!obj[k] : !!def[k];
      }
      return out;
    }catch(e){ return def; }
  }

  function _saveFilters(f){
    try{
      const out = {};
      const keys = Object.keys(f||{}).sort();
      for (let i=0;i<keys.length;i++){
        const k = keys[i];
        out[String(k)] = !!f[k];
      }
      localStorage.setItem("aurion.ui.marker_filters.v1", JSON.stringify(out));
    }catch(e){}
  }

  function _meXY(status){
    // Prefer village coords (play map center).
    try{
      const v = status && status.village ? status.village : null;
      const x = _safeInt((v && (v.x ?? v.tile_x ?? v.cx)) ?? status.x ?? 0, 0);
      const y = _safeInt((v && (v.y ?? v.tile_y ?? v.cy)) ?? status.y ?? 0, 0);
      return {x:x, y:y};
    }catch(e){ return {x:0,y:0}; }
  }

  function _buildMarkers(status){
    const tiles = _extractTiles(status);
    const me = _meXY(status);
    const filters = _loadFilters();
    const out = [];

    // Threat markers can exist even if tile not visible.
    if (filters.threat){
      const hs = _extractThreatHotspots(status);
      for (let i=0;i<hs.length;i++){
        const h = hs[i];
        out.push({
          kind: "threat",
          x: h.x, y: h.y,
          label: "Threat hotspot",
          sub: `(${h.x},${h.y})`,
          prio: 90,
          dist2: _dist2(me.x, me.y, h.x, h.y),
        });
      }
    }

    for (let i=0;i<tiles.length;i++){
      const t = tiles[i];
      const x = _safeInt(t.x, null);
      const y = _safeInt(t.y, null);
      if (x === null || y === null) continue;

      const claimed = !!t.claimed;
      if (!filters.claimed && claimed) {
        // Allow claimed only if the tile is also an actionable marker (npc/dungeon/threat/rich).
        // So players don't lose signal under a sea of claimed land.
      }

      const v = (t.village && typeof t.village === 'object') ? t.village : null;
      const npc = (v && v.npc && typeof v.npc === 'object') ? v.npc : null;
      const poi = (t.poi && typeof t.poi === 'object') ? t.poi : null;
      const isDungeon = !!(poi && String(poi.type||"") === "dungeon");
      const rating = _tileRating(t);

      const isRich = rating >= 18;
      const isNpc = !!npc;

      // Build markers (each tile can yield multiple; keep them distinct).
      if (filters.npc && isNpc){
        const tier = _safeInt(npc.tier, 0);
        out.push({
          kind:"npc",
          x:x,y:y,
          label:`NPC Tier ${tier||"?"}`,
          sub:`(${x},${y})`,
          prio: 80 + Math.min(9, Math.max(0, tier)),
          dist2:_dist2(me.x, me.y, x, y),
          tile:t,
        });
      }
      if (filters.dungeon && isDungeon){
        const tier = _safeInt(poi.tier, 0);
        out.push({
          kind:"dungeon",
          x:x,y:y,
          label:`Dungeon ${tier?("T"+tier):""}`.trim(),
          sub:`(${x},${y})`,
          prio: 75 + Math.min(9, Math.max(0, tier)),
          dist2:_dist2(me.x, me.y, x, y),
          tile:t,
        });
      }
      if (filters.rich && isRich){
        out.push({
          kind:"rich",
          x:x,y:y,
          label:`Rich tile (${rating})`,
          sub:`(${x},${y})`,
          prio: 60 + Math.min(20, rating),
          dist2:_dist2(me.x, me.y, x, y),
          tile:t,
        });
      }
      if (filters.claimed && claimed){
        out.push({
          kind:"claimed",
          x:x,y:y,
          label:`Claimed tile`,
          sub:`(${x},${y})`,
          prio: 10,
          dist2:_dist2(me.x, me.y, x, y),
          tile:t,
        });
      }
    }

    // Stable ordering:
    // 1) higher priority, 2) closer distance, 3) x then y then kind
    out.sort((a,b)=>{
      const p = (b.prio - a.prio);
      if (p) return p;
      const d = (a.dist2 - b.dist2);
      if (d) return d;
      const x = (a.x - b.x);
      if (x) return x;
      const y = (a.y - b.y);
      if (y) return y;
      return String(a.kind).localeCompare(String(b.kind));
    });

    // If claimed is disabled, still keep claimed NPC/Dungeon/Rich (actionable).
    if (!filters.claimed){
      const keep = [];
      for (let i=0;i<out.length;i++){
        const m = out[i];
        if (m.kind === "claimed") continue;
        keep.push(m);
      }
      return keep;
    }

    return out;
  }

  function _render(status){
    const card = window.__AURION_$ ? window.__AURION_$("markerListCard") : document.getElementById("markerListCard");
    const body = window.__AURION_$ ? window.__AURION_$("markerListBody") : document.getElementById("markerListBody");
    const filtersWrap = window.__AURION_$ ? window.__AURION_$("markerListFilters") : document.getElementById("markerListFilters");
    if (!card || !body || !filtersWrap) return;

    // Only show in play mode (map sidebar exists).
    try{
      const st = status || window.__lastStatus || null;
      const mode = (window._play && window._play.mode) ? String(window._play.mode) : "";
      const hasVillage = !!(st && st.village && st.village.id);
      const shouldShow = hasVillage || mode === "play";
      card.style.display = shouldShow ? "block" : "none";
    }catch(e){ card.style.display = "none"; }

    const filters = _loadFilters();

    // Sync checkboxes
    const boxes = filtersWrap.querySelectorAll('input[type="checkbox"][data-mk]');
    for (let i=0;i<boxes.length;i++){
      const b = boxes[i];
      const k = String(b.getAttribute("data-mk")||"");
      if (!k) continue;
      b.checked = !!filters[k];
    }

    const markers = _buildMarkers(status || window.__lastStatus || {});
    const maxN = 12;
    const shown = markers.slice(0, maxN);

    if (shown.length === 0){
      body.innerHTML = `<div class="small" style="opacity:.75;">(no markers in view)</div>`;
      return;
    }

    const rows = [];
    for (let i=0;i<shown.length;i++){
      const m = shown[i];
      const kind = String(m.kind||"");
      const icon = (kind==="npc") ? "⚔" : (kind==="dungeon") ? "🗝" : (kind==="threat") ? "!" : (kind==="rich") ? "⛏" : "•";
      const label = (typeof window.escapeHtml === "function") ? window.escapeHtml(String(m.label||"")) : String(m.label||"");
      const sub = (typeof window.escapeHtml === "function") ? window.escapeHtml(String(m.sub||"")) : String(m.sub||"");
      rows.push(
        `<button type="button" class="aurionMarkerRow" data-x="${m.x}" data-y="${m.y}" data-kind="${kind}" `+
        `style="width:100%; text-align:left; padding:8px 10px; border-radius:12px; `+
        `border:1px solid rgba(255,255,255,.10); background: rgba(0,0,0,.18); margin-top:8px;">`+
        `<div style="display:flex; align-items:center; gap:10px;">`+
          `<div style="min-width:26px; text-align:center; font-weight:800;">${icon}</div>`+
          `<div style="flex:1;">`+
            `<div style="font-weight:800;">${label}</div>`+
            `<div class="small" style="opacity:.75;">${sub}</div>`+
          `</div>`+
        `</div>`+
        `</button>`
      );
    }
    body.innerHTML = rows.join("");
  }

  function _select(x, y){
    const st = window.__lastStatus || null;
    const tiles = _extractTiles(st || {});
    let t = null;
    for (let i=0;i<tiles.length;i++){
      const it = tiles[i];
      if (!it || typeof it !== 'object') continue;
      if (String(it.x) === String(x) && String(it.y) === String(y)){ t = it; break; }
    }
    if (!t){
      t = {x: _safeInt(x,0), y:_safeInt(y,0), terrain_type:"unknown", resources:{wood:0,clay:0,iron:0,food:0}, unknown:true};
    }
    if (!window._play) window._play = {};
    window._play.selected = t;
    try{
      if (typeof window.__ui_map_onTileClick === "function") window.__ui_map_onTileClick(t);
    }catch(e){}
  }

  function _installOnce(){
    if (window.__ui_markers_installed) return;
    window.__ui_markers_installed = true;

    const filtersWrap = window.__AURION_$ ? window.__AURION_$("markerListFilters") : document.getElementById("markerListFilters");
    const refreshBtn = window.__AURION_$ ? window.__AURION_$("markerListRefresh") : document.getElementById("markerListRefresh");

    if (filtersWrap){
      filtersWrap.addEventListener("change", (ev)=>{
        const el = ev && ev.target ? ev.target : null;
        if (!el) return;
        const k = String(el.getAttribute("data-mk")||"");
        if (!k) return;
        const f = _loadFilters();
        f[k] = !!el.checked;
        _saveFilters(f);
        _render(window.__lastStatus || null);
      });
    }

    document.addEventListener("click", (ev)=>{
      const btn = ev && ev.target && ev.target.closest ? ev.target.closest("button.aurionMarkerRow") : null;
      if (!btn) return;
      const x = _safeInt(btn.getAttribute("data-x"), 0);
      const y = _safeInt(btn.getAttribute("data-y"), 0);
      try{
        if (typeof window.travianTab === "function") window.travianTab("map");
      }catch(e){}
      _select(x,y);
    });

    if (refreshBtn){
      refreshBtn.addEventListener("click", (ev)=>{
        ev.preventDefault();
        ev.stopPropagation();
        _render(window.__lastStatus || null);
      });
    }
  }

  window.__ui_markers_refresh = function(status){
    _installOnce();
    _render(status || window.__lastStatus || null);
  };
})();
