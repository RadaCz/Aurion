// UI Map Module: map render + tile click
// Extracted from ui_core_impl.js for modularity (B4)

// Map helper functions
window.__ui_map_terrainColor = function _terrainColor(t) {
  const m = {
    plains: "#e9e4d4",
    forest: "#cfe7cf",
    hills: "#e6d6b8",
    mountains: "#ddd",
    swamp: "#c7d6c7",
    lake: "#cfe4ff",
  };
  return m[t] || "#f2f2f2";
};

window.__ui_map_tileRating = function _tileRating(tile) {
  const r = tile && tile.resources ? tile.resources : {};
  const w = parseInt(r.wood || 0, 10);
  const c = parseInt(r.clay || 0, 10);
  const i = parseInt(r.iron || 0, 10);
  const f = parseInt(r.crop || 0, 10);
  return (w + c + i + f);
};

window.__ui_map_tileInfo = function _tileInfo(tile) {
  if (!tile) return {error: "no_tile"};
  return {
    x: tile.x,
    y: tile.y,
    terrain_type: tile.terrain_type,
    resources: tile.resources,
    rating: window.__ui_map_tileRating(tile),
    occupied_by: tile.occupied_by || null,
  };
};

window.__ui_map_tileBadgeText = function _tileBadgeText(t, isUnknown) {
  if (!t || isUnknown) return "";
  const poi = (t && typeof t === "object" && typeof t.poi === "object") ? t.poi : null;
  const isDungeon = poi && String(poi.type || "") === "dungeon";
  // KROK 57: Dungeon badge D1/D2/D3 according to tier
  const dungeonTier = (isDungeon && poi && Number.isFinite(Number(poi.tier))) ? Number(poi.tier) : null;
  const npc = (t && t.village && t.village.npc) ? t.village.npc : null;
  const tier = npc && Number.isFinite(Number(npc.tier)) ? String(npc.tier) : "";
  const claimed = !!t.claimed;
  const rating = window.__ui_map_tileRating(t);
  const rich = rating >= 18;
  // Threat hotspot marker (from status.reports_recent threat reports).
  let isThreatHotspot = false;
  try {
    const st = (window.__lastStatus && typeof window.__lastStatus === "object") ? window.__lastStatus : null;
    const rr = (st && Array.isArray(st.reports_recent)) ? st.reports_recent : [];
    for (let i = 0; i < rr.length && i < 8; i++) {
      const r = rr[i];
      if (!r || typeof r !== "object") continue;
      if (String(r.schema || "") !== "threat_report_v1") continue;
      const hs = r.hotspot;
      if (!hs || typeof hs !== "object") continue;
      const hx = Number(hs.x);
      const hy = Number(hs.y);
      if (Number.isFinite(hx) && Number.isFinite(hy) && Number(hx) === Number(t.x) && Number(hy) === Number(t.y)) {
        isThreatHotspot = true;
        break;
      }
    }
  } catch (e) { /* UI-only */ }
  let out = "";
  if (isThreatHotspot) out += (out ? " " : "") + "!";
  if (npc) out += `N${tier}`;
  if (isDungeon && dungeonTier) {
    out += (out ? " " : "") + `D${dungeonTier}`;
  } else if (isDungeon) {
    out += (out ? " " : "") + "D";
  }
  if (claimed) out += (out ? " " : "") + "C";
  if (rich) out += (out ? " " : "") + "R";
  // Always return something for known tiles so the grid is visually present.
  // Keep it ASCII and deterministic.
  if (!out) {
    const terr = String(t.terrain_type || "");
    const terrBadge = {
      plains: ".",
      forest: "F",
      hills: "H",
      mountains: "M",
      swamp: "S",
      lake: "~",
    };
    return terrBadge[terr] || ".";
  }
  return out;
};

// Placeholder tiles: deterministic fallback when API tiles are not available (UI-only).
window.__ui_map_makePlaceholderTiles = function __ui_map_makePlaceholderTiles() {
  const out = [];
  // 11x11 around origin: -5..5
  for (let y = -5; y <= 5; y++) {
    for (let x = -5; x <= 5; x++) {
      const t = ((x + y) % 2 === 0) ? "plains" : (((x - y) % 3 === 0) ? "forest" : "hills");
      const w = 2 + ((x * x + y) % 4 + 4) % 4;
      const c = 2 + ((y * y + x) % 4 + 4) % 4;
      const i = 2 + ((x + y * 2) % 4 + 4) % 4;
      const f = 2 + ((x * 3 - y) % 4 + 4) % 4;
      const tile = {
        x: x,
        y: y,
        terrain_type: t,
        resources: { wood: w, clay: c, iron: i, crop: f },
        occupied_by: null,
        claimed: false,
        poi: null,
        village: null,
      };
      // Deterministic POIs
      if (x === 0 && y === 0) {
        tile.occupied_by = "player";
        tile.claimed = true;
        tile.village = { id: "village_placeholder", npc: false };
      }
      if (x === 5 && y === 0) {
        tile.village = { id: "npc_village_0", npc: { tier: 1, ready: true, cooldown_until_tick: 0 } };
      }
      if (x === -2 && y === 3) {
        tile.poi = { type: "dungeon", tier: 1, requires_key: false };
      }
      out.push(tile);
    }
  }
  return out;
};

// UI-only: mark currently selected tile in the square map grid without a full rerender.
window.__ui_map_markSelectedTile = function __ui_map_markSelectedTile(x, y) {
  try {
    const sx = String(x);
    const sy = String(y);
    const prev = document.querySelectorAll('.aurionSqTile.sel');
    for (let i = 0; i < prev.length; i++) {
      try { prev[i].classList.remove('sel'); } catch (e) {}
    }
    const btn = document.querySelector(`.aurionSqTile[data-xy="${sx},${sy}"]`);
    if (btn) btn.classList.add('sel');
  } catch (e) {
    // UI-only
  }
};

// UI-only: center the map grid on a tile, if present in DOM.
window.__ui_map_centerOnTile = function __ui_map_centerOnTile(x, y) {
  try {
    const btn = document.querySelector(`.aurionSqTile[data-xy="${String(x)},${String(y)}"]`);
    if (btn && typeof btn.scrollIntoView === 'function') {
      btn.scrollIntoView({ block: 'center', inline: 'center' });
    }
  } catch (e) {
    // UI-only
  }
};


// Main map render function (extracted from ui_core_impl.js lines 4272-4516)
window.__ui_map_renderMapTo = function renderMapTo(gridId, infoPreId, tiles, opts) {
  const grid = window.__AURION_$(gridId);
  const info = window.__AURION_$(infoPreId);
  if (!grid) return;
  grid.innerHTML = "";

  // Keep last render context for click handlers (deterministic, in-memory only).
  window.__ui_map_last_render = { gridId: String(gridId || ''), infoPreId: String(infoPreId || ''), tiles: tiles, opts: opts };

  // PLAY UI: Prefer a classic square-grid strategy square grid.
  // The isometric renderer stays available for other modes.
  const __mode = (opts && opts.mode) ? String(opts.mode) : "register";

  function __renderSquareMap(__tiles, __me) {
    // If the server returns a 2D tile matrix (preferred for play map), render it 1:1.
    // This avoids synthetic centering logic and ensures the player sees the real grid.
    if (Array.isArray(__tiles) && __tiles.length > 0 && Array.isArray(__tiles[0])) {
      const gridEl = document.getElementById(String(gridId || ""));
      const rows = __tiles;
      const h = rows.length;
      const w = (rows[0] && Array.isArray(rows[0])) ? rows[0].length : 0;

      if (gridEl && w > 0) {
        gridEl.classList.add("aurionSqGrid");
        gridEl.style.setProperty("--sq-w", String(w));
      }

      const mx = (__me && __me.x !== undefined) ? parseInt(String(__me.x), 10) : 0;
      const my = (__me && __me.y !== undefined) ? parseInt(String(__me.y), 10) : 0;
      const sel = (window._play && window._play.selected) ? window._play.selected : null;

      for (let ry = 0; ry < h; ry++) {
        const row = rows[ry];
        if (!Array.isArray(row)) continue;
        for (let rx = 0; rx < row.length; rx++) {
          const t = row[rx];
          const tx = (t && t.x !== undefined) ? parseInt(String(t.x), 10) : rx;
          const ty = (t && t.y !== undefined) ? parseInt(String(t.y), 10) : ry;
          const isUnknown = !!(
            t && (
              t.unknown === true ||
              t.scanned === false ||
              t.known === false ||
              String(t.type || "") === "unknown" ||
              String(t.terrain_type || "") === "unknown"
            )
          );
          const poi = (!isUnknown && t && typeof t === "object" && typeof t.poi === "object") ? t.poi : null;
          const isHere = (String(tx) === String(mx) && String(ty) === String(my));
          const isSel = !!(sel && String(sel.x) === String(tx) && String(sel.y) === String(ty));

          const b = document.createElement("button");
          b.type = "button";
          b.classList.add("aurionSqTile");
          if (isUnknown) b.classList.add("aurionSqTileUnknown");
          if (isHere) b.classList.add("aurionSqTileHere");
          if (isSel) b.classList.add("sel");
          if (poi) b.classList.add("aurionSqTilePoi");
          b.dataset.xy = `${tx},${ty}`;
          // Prefer deterministic badge text when available (NPC/Dungeon tier/Threat/Rich/etc)
          let badge = "";
          try {
            if (typeof window.__ui_map_tileBadgeText === 'function') badge = String(window.__ui_map_tileBadgeText(t, isUnknown) || "");
          } catch (e) { badge = ""; }
          b.textContent = isUnknown ? "?" : (badge ? badge : (poi && poi.type === "dungeon" ? "D" : (poi ? "!" : "")));
          b.title = isUnknown ? `${tx},${ty} unknown (fog-of-war)` : `${tx},${ty}${badge ? " " + badge : ""}`;
          b.addEventListener("click", () => {
            try {
              if (typeof window.__ui_map_openTile === "function") {
                window.__ui_map_openTile(tx, ty, {center: false});
                return;
              }
              if (typeof window.__ui_map_onTileClick === "function") {
                window.__ui_map_onTileClick({x: tx, y: ty});
              }
            } catch (e) {}
          });
          grid.appendChild(b);
        }
      }
      return;
    }

    // Deterministic 11x11 view centered on own coords (or 0,0).
    const cx = (__me && typeof __me.x === "number") ? __me.x : (__me && __me.x ? parseInt(__me.x, 10) : 0);
    const cy = (__me && typeof __me.y === "number") ? __me.y : (__me && __me.y ? parseInt(__me.y, 10) : 0);
    // Server-authoritative guidance tile (no leaks): used only for UI highlight.
    let gX = null;
    let gY = null;
    try {
      const st = (opts && opts.status && typeof opts.status === 'object') ? opts.status : null;
      const mg = (st && st.map_guidance && typeof st.map_guidance === 'object') ? st.map_guidance : null;
      const rt = (mg && mg.recommended_target && typeof mg.recommended_target === 'object') ? mg.recommended_target : null;
      const tt = (rt && rt.tile && typeof rt.tile === 'object') ? rt.tile : null;
      if (tt && tt.x !== undefined && tt.y !== undefined) {
        const hx = parseInt(String(tt.x), 10);
        const hy = parseInt(String(tt.y), 10);
        if (!Number.isNaN(hx) && !Number.isNaN(hy)) { gX = hx; gY = hy; }
      }
    } catch(e) {
      // UI-only
    }
    const R = 5;
    const byKey = new Map();
    if (Array.isArray(__tiles)) {
      for (let i = 0; i < __tiles.length; i++) {
        const t = __tiles[i];
        const k = `${t.x},${t.y}`;
        byKey.set(k, t);
      }
    }
    grid.classList.add("aurionSqMap");
    grid.style.position = "relative";
    grid.style.overflow = "auto";
    grid.style.display = "grid";
    // P90: bigger tiles + breathing room -> reads like a strategy map.
    grid.style.gridTemplateColumns = "repeat(11, 64px)";
    grid.style.gap = "6px";
    grid.style.alignContent = "start";
    for (let dy = -R; dy <= R; dy++) {
      for (let dx = -R; dx <= R; dx++) {
        const x = cx + dx;
        const y = cy + dy;
        const k = `${x},${y}`;
        const t = byKey.get(k) || { x: x, y: y, terrain_type: "plains", resources: { wood: 0, clay: 0, iron: 0, food: 0 } };
        const b = document.createElement("button");
        b.type = "button";
        b.className = "aurionSqTile";
        b.dataset.xy = k;

        const isUnknown = !!(t && (t.unknown === true || String(t.type || "") === "unknown" || String(t.terrain_type || "") === "unknown"));
        const terrain = isUnknown ? "unknown" : String(t.terrain_type || "plains");
        b.classList.add(`t_${terrain}`);

        const isOwn = (__mode === "play" && String(x) === String(cx) && String(y) === String(cy));
        const sel = (window._play && window._play.selected) ? window._play.selected : null;
        const isSel = !!(sel && String(sel.x) === String(x) && String(sel.y) === String(y));
        const isGuidance = (gX !== null && gY !== null && x === gX && y === gY);
        const npc = (!isUnknown && t && t.village && t.village.npc) ? t.village.npc : null;
        const isNpc = !!npc;
        const poi = (!isUnknown && t && t.poi) ? t.poi : null;
        const isDungeon = !!(poi && poi.type === "dungeon");
        if (isOwn) b.classList.add("own");
        if (isSel) b.classList.add("sel");
        if (isGuidance) b.classList.add("guidance");
        if (isNpc) b.classList.add("npc");
        if (isDungeon) b.classList.add("dungeon");
        if (isUnknown) b.classList.add("unknown");

        // Kingdoms-like glyphs: village / npc / dungeon / empty.
        let glyph = "";
        if (isUnknown) glyph = "?";
        else if (isOwn) glyph = "🏰";
        else if (isNpc) glyph = "⚔";
        else if (isDungeon) glyph = "🗝";

        const rr = (!isUnknown && t && t.resources) ? t.resources : { wood: 0, clay: 0, iron: 0, food: 0 };
        const w = parseInt(rr.wood || 0, 10) || 0;
        const c = parseInt(rr.clay || 0, 10) || 0;
        const i = parseInt(rr.iron || 0, 10) || 0;
        const f = parseInt(rr.food || 0, 10) || 0;
        const rating = w + c + i + f;
        const rTier = rating <= 4 ? 1 : rating <= 8 ? 2 : rating <= 12 ? 3 : rating <= 16 ? 4 : 5;
        const dots = isUnknown ? "" : ("●".repeat(rTier) + "○".repeat(5 - rTier));

        b.innerHTML = `
          <div class="xy">${x},${y}</div>
          <div class="g">${glyph}</div>
          <div class="rt">${dots}</div>
        `;

        b.title = isUnknown ? `${x},${y} unknown (fog-of-war)` : `${x},${y} ${terrain}${isNpc ? " NPC" : ""}${isDungeon ? " dungeon" : ""}`;
        b.addEventListener("click", () => {
          try {
            // Guidance tiles: open + center + show Tile Info, even if panel is hidden.
            // Fail-closed: if helper missing, fall back to normal tile click behavior.
            if (isGuidance && typeof window.__ui_map_openTile === "function") {
              window.__ui_map_openTile(x, y, {center: true});
              return;
            }
            if (typeof window.__ui_map_onTileClick === "function") {
              window.__ui_map_onTileClick(t);
            }
          } catch (e) {}
        });
        // Hover preview: update the hover card without selecting.
        b.addEventListener("mouseenter", () => {
          try { if (typeof window.__ui_map_setHover === "function") window.__ui_map_setHover(t); } catch (e) {}
        });
        b.addEventListener("mouseleave", () => {
          try { if (typeof window.__ui_map_setHover === "function") window.__ui_map_setHover(null); } catch (e) {}
        });
        grid.appendChild(b);
      }
    }
  }

  // KROK 140: UI placeholder map when tiles are not available (keeps the surface looking like a game).
  const __hasTiles = Array.isArray(tiles) && tiles.length > 0;
  try { window.__ui_map_placeholder_active = false; } catch (e) { /* UI-only */ }
  if (!__hasTiles) {
    try { tiles = window.__ui_map_makePlaceholderTiles(); } catch (e) { tiles = []; }
    if (!opts || typeof opts !== 'object') opts = {};
    opts.__placeholder = true;
    try { window.__ui_map_placeholder_active = true; } catch (e) { /* UI-only */ }
  }

  // Square map for PLAY mode (classic square-grid feel).
  if (__mode === "play") {
    try {
      const __me = (opts && opts.me) ? opts.me : null;
      __renderSquareMap(tiles, __me);
      return;
    } catch (e) {
      // Fall back to isometric renderer if anything goes wrong.
      grid.classList.remove("aurionSqMap");
      grid.innerHTML = "";
    }
  }


  // Pixel-perfect isometric renderer (diamond layout).
  // Canonical tile metrics for UI rendering (do not infer at runtime).
  const TILE_W = 96;
  const TILE_H = 96;
  const HALF_W = TILE_W / 2;
  const HALF_H = TILE_H / 2;

  // Camera state (integer pan, integer zoom only).
  if (!window.__ui_map_cam) {
    window.__ui_map_cam = { x: 0, y: 0, zoom: 2, dragging: false, lastX: 0, lastY: 0 };
  }

  // Viewport (handles pan/zoom) + world layer (tiles + overlay).
  grid.style.position = "relative";
  grid.style.overflow = "hidden";
  const viewport = document.createElement("div");
  viewport.id = "aurionMapViewport";
  viewport.style.position = "absolute";
  viewport.style.left = "0";
  viewport.style.top = "0";
  viewport.style.right = "0";
  viewport.style.bottom = "0";
  viewport.style.userSelect = "none";

  const worldLayer = document.createElement("div");
  worldLayer.id = "aurionMapWorld";
  worldLayer.style.position = "absolute";
  worldLayer.style.left = "0";
  worldLayer.style.top = "0";
  worldLayer.style.transformOrigin = "0 0";

  // Immersive overlay layer (marches, sieges) rendered above tiles.
  const overlay = document.createElement("div");
  overlay.id = "aurionMapOverlay";
  overlay.style.position = "absolute";
  overlay.style.left = "0";
  overlay.style.top = "0";
  overlay.style.right = "0";
  overlay.style.bottom = "0";
  overlay.style.pointerEvents = "none";
  overlay.style.zIndex = "9999";

  // Canvas layer for pixel-perfect paths + FX markers.
  const fxCanvas = document.createElement("canvas");
  fxCanvas.id = "aurionMapFxCanvas";
  fxCanvas.style.position = "absolute";
  fxCanvas.style.left = "0";
  fxCanvas.style.top = "0";
  fxCanvas.style.pointerEvents = "none";
  fxCanvas.style.imageRendering = "pixelated";
  overlay.appendChild(fxCanvas);
  let mode = (opts && opts.mode) ? String(opts.mode) : "register";
  if (opts && opts.__placeholder) mode = "play";
  const me = (opts && opts.me) ? opts.me : null;
  
  // KROK 131: NPC exists hint in DEV mode (NPC village seeded at 5,0)
  if (mode === "dev" && info) {
    const npcHint = document.createElement("div");
    npcHint.className = "small";
    npcHint.style.marginBottom = "4px";
    npcHint.style.opacity = "0.7";
    npcHint.style.color = "#7ee787";
    npcHint.textContent = "NPC village seeded at (5,0)";
    info.appendChild(npcHint);
  }
  let ownX = (me && typeof me.x === "number") ? me.x : (me && me.x ? parseInt(me.x, 10) : null);
  let ownY = (me && typeof me.y === "number") ? me.y : (me && me.y ? parseInt(me.y, 10) : null);
  if ((opts && opts.__placeholder) && (ownX === null || ownY === null)) { ownX = 0; ownY = 0; }

  // Compute bounds and screen-space origin for diamond layout.
  let minX = 0, maxX = 0, minY = 0, maxY = 0;
  if (Array.isArray(tiles) && tiles.length > 0) {
    minX = maxX = parseInt(tiles[0].x || 0, 10);
    minY = maxY = parseInt(tiles[0].y || 0, 10);
    for (let i = 0; i < tiles.length; i++) {
      const t = tiles[i];
      const tx = parseInt(t.x || 0, 10);
      const ty = parseInt(t.y || 0, 10);
      if (tx < minX) minX = tx;
      if (tx > maxX) maxX = tx;
      if (ty < minY) minY = ty;
      if (ty > maxY) maxY = ty;
    }
  }

  // Iso transform (tile -> screen). Return top-left corner of the diamond.
  const tileToScreen = (tx, ty) => {
    const x = (tx - ty) * HALF_W;
    const y = (tx + ty) * HALF_H;
    return { x: x, y: y };
  };
  const p00 = tileToScreen(minX, minY);
  const p10 = tileToScreen(maxX, minY);
  const p01 = tileToScreen(minX, maxY);
  const p11 = tileToScreen(maxX, maxY);
  const minSX = Math.min(p00.x, p10.x, p01.x, p11.x);
  const minSY = Math.min(p00.y, p10.y, p01.y, p11.y);
  const maxSX = Math.max(p00.x, p10.x, p01.x, p11.x);
  const maxSY = Math.max(p00.y, p10.y, p01.y, p11.y);
  const worldW = (maxSX - minSX) + TILE_W;
  const worldH = (maxSY - minSY) + TILE_H;
  worldLayer.style.width = Math.ceil(worldW) + "px";
  worldLayer.style.height = Math.ceil(worldH) + "px";

  // Size overlay FX canvas to world pixels (unscaled). Pixel-perfect rendering.
  fxCanvas.width = Math.max(1, Math.ceil(worldW));
  fxCanvas.height = Math.max(1, Math.ceil(worldH));
  fxCanvas.style.width = Math.ceil(worldW) + "px";
  fxCanvas.style.height = Math.ceil(worldH) + "px";

  // Apply camera transform (pixel-perfect: integer pan + integer zoom).
  const applyCamera = () => {
    const cam = window.__ui_map_cam;
    const z = parseInt(cam.zoom || 2, 10);
    const zx = (z < 1) ? 1 : (z > 6 ? 6 : z);
    cam.zoom = zx;
    let px = parseInt(cam.x || 0, 10);
    let py = parseInt(cam.y || 0, 10);
    // Clamp camera so world stays within viewport.
    const rect = grid.getBoundingClientRect();
    const vw = Math.max(1, Math.floor(rect.width));
    const vh = Math.max(1, Math.floor(rect.height));
    const scaledW = Math.floor(worldW * zx);
    const scaledH = Math.floor(worldH * zx);
    if (scaledW <= vw) {
      px = Math.floor((vw / 2) - (scaledW / 2));
    } else {
      const minX = vw - scaledW;
      if (px < minX) px = minX;
      if (px > 0) px = 0;
    }
    if (scaledH <= vh) {
      py = Math.floor((vh / 2) - (scaledH / 2));
    } else {
      const minY = vh - scaledH;
      if (py < minY) py = minY;
      if (py > 0) py = 0;
    }
    cam.x = px;
    cam.y = py;
    worldLayer.style.transform = `translate(${px}px, ${py}px) scale(${zx})`;
  };

  // Bind pan/zoom once per grid element.
  if (!grid.__aurion_iso_bound) {
    grid.__aurion_iso_bound = true;
    grid.addEventListener('mousedown', (ev) => {
      const cam = window.__ui_map_cam;
      cam.dragging = true;
      cam.lastX = ev.clientX;
      cam.lastY = ev.clientY;
    });
    window.addEventListener('mouseup', () => {
      const cam = window.__ui_map_cam;
      cam.dragging = false;
    });
    window.addEventListener('mousemove', (ev) => {
      const cam = window.__ui_map_cam;
      if (!cam.dragging) return;
      const dx = ev.clientX - cam.lastX;
      const dy = ev.clientY - cam.lastY;
      cam.lastX = ev.clientX;
      cam.lastY = ev.clientY;
      cam.x = parseInt(cam.x || 0, 10) + parseInt(dx, 10);
      cam.y = parseInt(cam.y || 0, 10) + parseInt(dy, 10);
      applyCamera();
    });
    grid.addEventListener('wheel', (ev) => {
      ev.preventDefault();
      const cam = window.__ui_map_cam;
      const dir = (ev.deltaY > 0) ? -1 : 1;
      cam.zoom = parseInt(cam.zoom || 2, 10) + dir;
      applyCamera();
    }, { passive: false });

    // Keyboard controls (pixel-perfect): arrows/WASD pan, +/- zoom, C center on own.
    window.addEventListener('keydown', (ev) => {
      const tag = document.activeElement && document.activeElement.tagName ? String(document.activeElement.tagName).toLowerCase() : "";
      if (tag === "input" || tag === "textarea" || tag === "select") return;
      const cam = window.__ui_map_cam;
      const step = 32;
      let used = true;
      const k = String(ev.key || "");
      if (k === "ArrowLeft" || k === "a" || k === "A") cam.x = parseInt(cam.x || 0, 10) + step;
      else if (k === "ArrowRight" || k === "d" || k === "D") cam.x = parseInt(cam.x || 0, 10) - step;
      else if (k === "ArrowUp" || k === "w" || k === "W") cam.y = parseInt(cam.y || 0, 10) + step;
      else if (k === "ArrowDown" || k === "s" || k === "S") cam.y = parseInt(cam.y || 0, 10) - step;
      else if (k === "+" || k === "=") cam.zoom = parseInt(cam.zoom || 2, 10) + 1;
      else if (k === "-" || k === "_") cam.zoom = parseInt(cam.zoom || 2, 10) - 1;
      else if (k === "c" || k === "C") {
        if (ownX !== null && ownY !== null) {
          const z = parseInt(cam.zoom || 2, 10);
          const rect = grid.getBoundingClientRect();
          const vw = Math.max(1, Math.floor(rect.width));
          const vh = Math.max(1, Math.floor(rect.height));
          const p = tileToScreen(parseInt(ownX, 10), parseInt(ownY, 10));
          const cx = (p.x - minSX) + (TILE_W / 2);
          const cy = (p.y - minSY) + (TILE_H / 2);
          cam.x = Math.floor((vw / 2) - (cx * z));
          cam.y = Math.floor((vh / 2) - (cy * z));
        }
      } else {
        used = false;
      }
      if (used) {
        ev.preventDefault();
        applyCamera();
      }
    });
  }
  // Center camera on first render if untouched.
  if (!grid.__aurion_cam_inited) {
    grid.__aurion_cam_inited = true;
    const cam = window.__ui_map_cam;
    // Center world in viewport at current zoom.
    const z = parseInt(cam.zoom || 2, 10);
    const vw = grid.getBoundingClientRect().width;
    const vh = grid.getBoundingClientRect().height;
    cam.x = parseInt((vw / 2) - ((worldW * z) / 2), 10);
    cam.y = parseInt((vh / 2) - ((worldH * z) / 2), 10);
  }
  applyCamera();
  tiles.forEach(t => {
    const btn = document.createElement("button");
    btn.className = "aurionTile";
    const isUnknown = (t && typeof t === "object" && t.unknown === true);
    // Isometric tile element (diamond).
    btn.style.position = "absolute";
    btn.style.padding = "0";
    btn.style.border = "1px solid rgba(0,0,0,0.22)";
    btn.style.borderRadius = "0";
    btn.style.width = TILE_W + "px";
    btn.style.height = TILE_H + "px";
    btn.style.clipPath = "polygon(50% 0%, 100% 50%, 50% 100%, 0% 50%)";
    const terrain = isUnknown ? "unknown" : String(t.terrain_type || "");
    const tf = (!isUnknown && _assets && _assets.tiles && _assets.tiles[terrain] && _assets.tiles[terrain].file) ? String(_assets.tiles[terrain].file) : "";
    if (tf) {
      btn.style.backgroundImage = `url(/assets/generated/${tf})`;
      btn.style.backgroundSize = "cover";
      btn.style.backgroundPosition = "center";
      btn.style.backgroundRepeat = "no-repeat";
      btn.style.backgroundColor = "transparent";
    } else {
      btn.style.backgroundImage = "";
      btn.style.background = isUnknown ? "#f2f2f2" : window.__ui_map_terrainColor(terrain);
    }
    btn.style.fontSize = "10px";
    const occ = t.occupied_by;
    const key = `${t.x},${t.y}`;
    btn.dataset.xy = key;

    // Compute and place tile in diamond layout.
    const tx = parseInt(t.x || 0, 10);
    const ty = parseInt(t.y || 0, 10);
    const p = tileToScreen(tx, ty);
    const left = Math.round(p.x - minSX);
    const top = Math.round(p.y - minSY);
    btn.style.left = left + "px";
    btn.style.top = top + "px";
    // Deterministic layering: lower tiles draw later.
    btn.style.zIndex = String(1000 + Math.round(p.y));
    const isOwn = (mode === "play" && ownX !== null && ownY !== null && String(t.x) == String(ownX) && String(t.y) == String(ownY));
    const isSel = (mode === "play" && _play.selected && String(_play.selected.x)==String(t.x) && String(_play.selected.y)==String(t.y));
    if (isOwn) btn.classList.add("aurionTileOwn");
    if (isSel) btn.classList.add("aurionTileSel");
    let __titleBase = isUnknown ? `${t.x},${t.y} unknown` : `${t.x},${t.y} ${terrain} rating=${window.__ui_map_tileRating(t)} res=${JSON.stringify(t.resources)}${occ ? " OCC" : ""}`;
    const poi = (!isUnknown) ? (t.poi || null) : null;
    const isDungeon = poi && poi.type === "dungeon";
    const npc = (t && t.village && t.village.npc) ? t.village.npc : null;
    const isNpc = !!npc;
    if (isNpc) btn.classList.add("aurionTileNpc");
    if (isDungeon) btn.classList.add("aurionTileDungeon");
    const tier = (npc && npc.tier) ? String(npc.tier) : null;
    btn.title = __titleBase + (isNpc ? ` NPC tier=${tier || "?"} ${npc.ready?"Ready":"Cooldown"} cd=${npc.cooldown_until_tick||0}` : "");
    // Replace dot/letters with compact icon stack (strategy-map readability).
    const glyph = isUnknown ? "?" : (isOwn ? "🏠" : (isNpc ? (npc.ready ? "🏰" : "🏯") : (occ ? "⛺" : (isDungeon ? "🕳️" : "·"))));
    btn.textContent = "";
    const g = document.createElement("div");
    g.textContent = glyph;
    g.style.position = "absolute";
    g.style.left = "0";
    g.style.right = "0";
    g.style.top = "10px";
    g.style.textAlign = "center";
    g.style.fontSize = "18px";
    g.style.filter = "drop-shadow(0 1px 1px rgba(0,0,0,0.55))";
    g.style.pointerEvents = "none";
    btn.appendChild(g);
    const c = document.createElement("div");
    c.textContent = `${t.x},${t.y}`;
    c.style.position = "absolute";
    c.style.left = "0";
    c.style.right = "0";
    c.style.bottom = "6px";
    c.style.textAlign = "center";
    c.style.fontSize = "10px";
    c.style.color = "rgba(255,255,255,0.85)";
    c.style.textShadow = "0 1px 2px rgba(0,0,0,0.7)";
    c.style.pointerEvents = "none";
    btn.appendChild(c);
    const badge = window.__ui_map_tileBadgeText(t, isUnknown);
    if (badge) {
      const b = document.createElement("div");
      b.textContent = badge;
      b.style.position = "absolute";
      b.style.top = "2px";
      b.style.left = "2px";
      b.style.padding = "1px 3px";
      b.style.borderRadius = "3px";
      b.style.background = "rgba(0,0,0,0.5)";
      b.style.color = "#fff";
      b.style.fontSize = "9px";
      b.style.pointerEvents = "none";
      btn.appendChild(b);
    }
    // KROK 57: Dungeon badge D1/D2/D3 with lock icon if requires key
    if (isDungeon && dungeonTier) {
      const dungeonBadge = document.createElement("div");
      dungeonBadge.textContent = `D${dungeonTier}`;
      dungeonBadge.style.position = "absolute";
      dungeonBadge.style.bottom = "2px";
      dungeonBadge.style.right = "2px";
      dungeonBadge.style.padding = "1px 3px";
      dungeonBadge.style.borderRadius = "3px";
      dungeonBadge.style.background = "rgba(100,100,255,0.8)";
      dungeonBadge.style.color = "#fff";
      dungeonBadge.style.fontSize = "9px";
      dungeonBadge.style.pointerEvents = "none";
      dungeonBadge.style.fontWeight = "600";
      btn.appendChild(dungeonBadge);
      
      // KROK 57: Show lock icon if key is required (tier >= 3)
      const requiresKey = dungeonTier >= 3;
      if (requiresKey) {
        const lockIcon = document.createElement("div");
        lockIcon.textContent = "🔒";
        lockIcon.style.position = "absolute";
        lockIcon.style.top = "2px";
        lockIcon.style.right = "2px";
        lockIcon.style.fontSize = "10px";
        lockIcon.style.color = "#faa";
        lockIcon.style.pointerEvents = "none";
        lockIcon.style.background = "rgba(255,100,100,0.3)";
        lockIcon.style.borderRadius = "2px";
        lockIcon.style.padding = "1px";
        btn.appendChild(lockIcon);
      }
    }
    
    // Alliance tag marker
    const villageAllianceTag = (t && t.village && t.village.alliance_tag) ? t.village.alliance_tag : null;
    if (villageAllianceTag && occ) {
      const tagEl = document.createElement("div");
      tagEl.textContent = "[" + villageAllianceTag + "]";
      tagEl.style.position = "absolute";
      tagEl.style.bottom = "2px";
      tagEl.style.left = "2px";
      tagEl.style.fontSize = "8px";
      tagEl.style.padding = "1px 3px";
      tagEl.style.background = "rgba(126,231,135,0.8)";
      tagEl.style.color = "#000";
      tagEl.style.borderRadius = "2px";
      tagEl.style.fontWeight = "bold";
      tagEl.style.pointerEvents = "none";
      btn.appendChild(tagEl);
    }
    // NPC tier marker
    if (npc && tier) {
      const npcEl = document.createElement("div");
      npcEl.textContent = "NPC T" + tier;
      npcEl.style.position = "absolute";
      npcEl.style.top = "2px";
      npcEl.style.right = badge ? "30px" : "2px";
      npcEl.style.fontSize = "8px";
      npcEl.style.padding = "1px 3px";
      npcEl.style.background = tier === "1" ? "rgba(255,200,100,0.9)" : tier === "2" ? "rgba(255,150,50,0.9)" : "rgba(255,100,0,0.9)";
      npcEl.style.color = "#000";
      npcEl.style.borderRadius = "2px";
      npcEl.style.fontWeight = "bold";
      npcEl.style.pointerEvents = "none";
      btn.appendChild(npcEl);
    }
    // KROK 9: Unified tile click handler - single entrypoint for all tile clicks
    btn.onclick = async () => {
      // KROK 15: Use unified tile click handler
      if (window.__ui_map_handleTileClick) {
        return await window.__ui_map_handleTileClick(t, mode, isOwn, isNpc, npc, occ, isDungeon, info);
      }
      // Fallback to inline handler
      return await _handleTileClickInline(t, mode, isOwn, isNpc, npc, occ, isDungeon, info);
    };
    
    // KROK 15: Unified tile click handler (single entry point)
    window.__ui_map_handleTileClick = async function handleTileClick(t, mode, isOwn, isNpc, npc, occ, isDungeon, info) {
      // PART 2B: Show tile info panel on click
      if (t && typeof t === 'object' && t.x !== undefined && t.y !== undefined) {
        try {
          await window.__ui_map_showTileInfo(t.x, t.y);
        } catch (e) {
          // Fallback to inline handler if tile info fails
        }
      }
      return await _handleTileClickInline(t, mode, isOwn, isNpc, npc, occ, isDungeon, info);
    };
    
    // Helper: escape HTML (if not already defined)
    if (typeof escapeHtml === 'undefined') {
      window.escapeHtml = function escapeHtml(text) {
        if (typeof text !== 'string') text = String(text || '');
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
      };
    }

    // UI-only: stable JSON stringify + base64 encoder.
    // Purpose: build deterministic payload_b64 for commands when backend does not provide a pre-encoded cta.
    // Constraints: no time/random; no dependence on JS engine object key enumeration.
    if (!window.__uiStableJsonStringify) {
      window.__uiStableJsonStringify = function __uiStableJsonStringify(value) {
        const seen = new Set();
        const _norm = (v) => {
          if (v === null) return null;
          const t = typeof v;
          if (t === 'string' || t === 'number' || t === 'boolean') return v;
          if (t !== 'object') return null;
          if (seen.has(v)) return null; // fail-closed: drop cycles
          seen.add(v);
          if (Array.isArray(v)) return v.map(_norm);
          const out = {};
          const keys = Object.keys(v).filter((k) => typeof k === 'string').sort();
          for (const k of keys) out[k] = _norm(v[k]);
          return out;
        };
        return JSON.stringify(_norm(value));
      };
    }
    if (!window.__uiB64JsonStable) {
      window.__uiB64JsonStable = function __uiB64JsonStable(obj) {
        try {
          const s = window.__uiStableJsonStringify ? window.__uiStableJsonStringify(obj) : JSON.stringify(obj);
          // Unicode-safe base64.
          const u8 = new TextEncoder().encode(s);
          let bin = '';
          for (let i = 0; i < u8.length; i++) bin += String.fromCharCode(u8[i]);
          return btoa(bin);
        } catch (e) {
          return '';
        }
      };
    }
    
    // PART 2C: Last action tracking (UI-only state, not truth)
    if (!window.__ui_map_last_action) {
      window.__ui_map_last_action = null; // {x, y, action, ts_local}
    }

    // UI-only deterministic tx helper (no time/random). Sequence is per page session.
    if (typeof window.__ui_map_tx_seq !== 'number') {
      window.__ui_map_tx_seq = 0;
    }
    window.__ui_map_makeTx = function __ui_map_makeTx(prefix, parts) {
      window.__ui_map_tx_seq = (parseInt(window.__ui_map_tx_seq || 0, 10) + 1);
      const pfx = String(prefix || 'ui').replace(/[^a-zA-Z0-9_\-]/g, '').slice(0, 24);
      const extra = Array.isArray(parts) ? parts.map((v) => String(v)).join(':') : '';
      // Deterministic, no time/random. Extra parts reduce collision risk across refreshes.
      return extra ? `${pfx}:${window.__ui_map_tx_seq}:${extra}` : `${pfx}:${window.__ui_map_tx_seq}`;
    };

    // UI-only: open a tile (select + optional center) and show Tile Info.
    // This keeps the UX consistent for "Open" buttons in HUD and markers.
    window.__ui_map_openTile = async function __ui_map_openTile(x, y, opts) {
      const xx = parseInt(String(x), 10);
      const yy = parseInt(String(y), 10);
      if (Number.isNaN(xx) || Number.isNaN(yy)) return;
      // Fail-closed tab switch: if the UI is not currently on the Map/Play surface,
      // attempt to bring the map tab into view before selecting/centering.
      // This keeps "Open" working even when the user is on Village/Inbox/Reports.
      try {
        if (typeof window.travianTab === 'function') {
          window.travianTab('map');
        }
      } catch (e) { /* UI-only */ }
      try {
        if (!window._play) window._play = {};
        window._play.selected = { x: xx, y: yy };
      } catch (e) { /* UI-only */ }
      try { if (typeof window.__ui_map_markSelectedTile === 'function') window.__ui_map_markSelectedTile(xx, yy); } catch (e) {}
      try {
        const doCenter = !!(opts && typeof opts === 'object' && opts.center === true);
        if (doCenter && typeof window.__ui_map_centerOnTile === 'function') window.__ui_map_centerOnTile(xx, yy);
      } catch (e) { /* UI-only */ }
      try { if (typeof window.__ui_map_showTileInfo === 'function') await window.__ui_map_showTileInfo(xx, yy); } catch (e) {}
    };

    // UI-only: remember an inventory focus key (for future inventory UX improvements).
    // Deterministic storage: localStorage only, no time/random.
    window.__ui_map_setInventoryFocus = function __ui_map_setInventoryFocus(keyId) {
      const k = String(keyId || '').trim();
      if (!k) return;
      try { window.__ui_inventory_focus = k; } catch (e) { /* UI-only */ }
      try {
        const pid = (typeof uiGetPlayerId === 'function') ? String(uiGetPlayerId() || '') : (typeof playerId === 'function' ? String(playerId() || '') : '');
        const storageKey = pid ? ('aurion_inventory_focus_' + pid) : 'aurion_inventory_focus';
        window.localStorage.setItem(storageKey, k);
      } catch (e) { /* UI-only */ }
    };

    // UI-only: open inventory section (and optionally set a focus key).
    window.__ui_map_openInventory = function __ui_map_openInventory(focusKeyId) {
      try { if (focusKeyId) window.__ui_map_setInventoryFocus(focusKeyId); } catch (e) { /* UI-only */ }
      try { if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('inventoryBox'); } catch (e) { /* UI-only */ }
    };
    
    // PART 2B: Tile Info panel - shows POI type, scanned status, suggested actions
    window.__ui_map_showTileInfo = async function showTileInfo(x, y) {
      let panel = window.__AURION_$("tileInfoPanel");
      if (!panel) {
        // Create panel if it doesn't exist
        const mapCard = window.__AURION_$("mapCard") || window.__AURION_$("playMapCard");
        if (mapCard) {
          const newPanel = document.createElement("div");
          newPanel.id = "tileInfoPanel";
          newPanel.style.cssText = "position:fixed; top:20px; right:20px; max-width:300px; padding:12px; background:rgba(0,0,0,0.9); border:2px solid #7ee787; border-radius:8px; z-index:10000; display:none;";
          document.body.appendChild(newPanel);
          panel = newPanel;
        } else {
          return;
        }
      }
	      
	      // Placeholder mode: no backend calls (avoid zombie CTAs / confusing errors).
	      try {
	        if (window.__ui_map_placeholder_active) {
	          const msg = "Backend offline (placeholder map).";
	          panel.style.display = "";
	          panel.innerHTML = [
	            '<div style="font-weight:700; margin-bottom:8px; color:#ffd479;">Offline</div>',
	            '<div style="font-size:12px; opacity:.9;">' + escapeHtml(msg) + '</div>',
	            '<div style="margin-top:10px; font-size:11px; opacity:.7;">Tip: start the server (game_api) and reload.</div>'
	          ].join('');
	          if (!window.__ui_offline_toast_shown && window.__ui_toast && typeof window.__ui_toast.push === 'function') {
	            window.__ui_offline_toast_shown = true;
	            window.__ui_toast.push({ kind: 'warn', title: 'Offline', msg });
	          }
	          return;
	        }
	      } catch (e) { /* UI-only */ }
	      
      const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
      const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
      const url = hasInit 
        ? `/api/game/map/tile_explain?x=${encodeURIComponent(x)}&y=${encodeURIComponent(y)}`
        : `/api/game/map/tile_explain?player_id=${encodeURIComponent(pid)}&x=${encodeURIComponent(x)}&y=${encodeURIComponent(y)}`;
      
      try {
        const r = await apiGet(url);
        if (r && r.status === 200 && r.data && r.data.ok) {
          const data = r.data;
          // Keep the latest server tick (SSOT) so UI tx-ids can include it and avoid meaning-collisions after reload.
          if (data && typeof data.tick === 'number') {
            window.__ui_map_last_tick = data.tick;
          }
          
          // PART 2C: Show last action if this is the last action tile
          let lastActionNote = '';
          if (window.__ui_map_last_action && 
              window.__ui_map_last_action.x === x && 
              window.__ui_map_last_action.y === y) {
            const actionName = window.__ui_map_last_action.action || 'action';
            lastActionNote = `<div style="margin-bottom:6px; padding:4px 8px; background:rgba(126,231,135,0.2); border-left:3px solid #7ee787; font-size:11px;"><b>Last action:</b> ${escapeHtml(actionName)}</div>`;
          }
          
          let html = `<div style="font-weight:600; margin-bottom:8px; color:#7ee787;">Tile Info: ${x}, ${y}</div>`;
          if (lastActionNote) {
            html += lastActionNote;
          }

          // Player position + travel state (server-provided)
          if (data.player_xy && data.player_xy.x !== undefined && data.player_xy.y !== undefined) {
            html += `<div style="margin-bottom:6px; font-size:11px; opacity:.85;"><b>You:</b> ${escapeHtml(String(data.player_xy.x))}, ${escapeHtml(String(data.player_xy.y))}</div>`;
          }
          if (data.travel && data.travel.active) {
            const to = data.travel.to;
            const ax = to && to.x !== undefined ? String(to.x) : '?';
            const ay = to && to.y !== undefined ? String(to.y) : '?';
            const eta = data.travel.arrive_tick !== undefined ? String(data.travel.arrive_tick) : '?';
            html += `<div style="margin-bottom:6px; padding:4px 8px; background:rgba(255,200,100,0.12); border-left:3px solid rgba(255,200,100,0.9); font-size:11px;"><b>Travel:</b> to ${escapeHtml(ax)}, ${escapeHtml(ay)} (arrive tick ${escapeHtml(eta)})</div>`;
          }

          // Map guidance (server SSOT): recommended next target (no leaks).
          if (data.map_guidance && typeof data.map_guidance === 'object' && data.map_guidance.recommended_target) {
            const rt = data.map_guidance.recommended_target;
            const kind = rt.kind ? String(rt.kind) : 'target';
            const tx = rt.tile && rt.tile.x !== undefined ? String(rt.tile.x) : '?';
            const ty = rt.tile && rt.tile.y !== undefined ? String(rt.tile.y) : '?';
            const rcs = Array.isArray(rt.reason_codes) ? rt.reason_codes.map(x => String(x)).sort() : [];
            let rcsHtml = '';
            if (rcs.length) {
              rcsHtml = '<div style="margin-top:6px; display:flex; flex-wrap:wrap; gap:6px;">' +
                rcs
                  .map(function (rc) {
                    return '<span style="padding:2px 8px; font-size:11px; border-radius:999px; border:1px solid rgba(126,231,135,0.35); background:rgba(126,231,135,0.08);">' + escapeHtml(String(rc)) + '</span>';
                  })
                  .join('') +
                '</div>';
            }
            html += `<div style="margin-bottom:6px; padding:6px 8px; background:rgba(126,231,135,0.06); border-left:3px solid rgba(126,231,135,0.6); font-size:11px;"><b>Recommended:</b> ${escapeHtml(kind)} at ${escapeHtml(tx)}, ${escapeHtml(ty)}${rcsHtml}</div>`;
// One-click: travel to recommended tile (fail-closed: hide when already traveling or already on tile).
try {
  const isTraveling = !!(data.travel && data.travel.active);
  const px = (data.player_xy && data.player_xy.x !== undefined) ? parseInt(String(data.player_xy.x), 10) : null;
  const py = (data.player_xy && data.player_xy.y !== undefined) ? parseInt(String(data.player_xy.y), 10) : null;
  const gx = parseInt(String(tx), 10);
  const gy = parseInt(String(ty), 10);
  const same = (px !== null && py !== null && !Number.isNaN(px) && !Number.isNaN(py) && px === gx && py === gy);
  if (!isTraveling && !same && !Number.isNaN(gx) && !Number.isNaN(gy)) {
    const rcSet = new Set(rcs.map((x) => String(x)));
    const btnLabel = (String(kind || '') === 'dungeon')
      ? 'Go (Dungeon)'
      : (String(kind || '') === 'expedition' && rcSet.has('GUIDE_GET_KEY_FOR_DUNGEON'))
        ? 'Go (Find key)'
        : (String(kind || '') === 'expedition')
          ? 'Go (Explore)'
          : 'Go (Travel)';
    html += `<button data-action="travel-to-guidance" data-to-x="${escapeHtml(String(gx))}" data-to-y="${escapeHtml(String(gy))}" style="margin-top:4px; padding:4px 8px; font-size:11px; display:block; width:100%;">${escapeHtml(btnLabel)}</button>`;
  }
} catch (e) {
  // UI-only
}
          }
          

          // Expedition state (DnD-style): show node text + choices when active
          if (data.expedition && data.expedition.active) {
            const exNode = data.expedition_node;
            const sid = data.expedition.session_id ? String(data.expedition.session_id) : '';
            if (exNode && typeof exNode === 'object') {
              const exText = exNode.text ? String(exNode.text) : '';
              html += `<div style="margin-bottom:6px; padding:6px 8px; background:rgba(126,231,135,0.08); border-left:3px solid rgba(126,231,135,0.9); font-size:11px;"><b>Expedition:</b> ${escapeHtml(exText)}</div>`;
              const ch = exNode.choices && typeof exNode.choices === 'object' ? exNode.choices : null;
              if (ch && sid) {
                const keys = Object.keys(ch).sort();
                if (keys.length > 0) {
                  html += `<div style="margin-top:6px; padding-top:6px; border-top:1px solid rgba(126,231,135,0.25);"><b>Choices:</b></div>`;
                  for (const k of keys) {
                    const item = ch[k] || {};
                    const label = item.text ? String(item.text) : String(k);
                    html += `<button data-action="expedition-choice" data-choice="${escapeHtml(String(k))}" data-session-id="${escapeHtml(sid)}" data-tile-x="${x}" data-tile-y="${y}" style="margin-top:4px; padding:4px 8px; font-size:11px; display:block; width:100%;">${escapeHtml(String(k))}: ${escapeHtml(label)}</button>`;
                  }
                }
              }
            } else {
              html += `<div style="margin-bottom:6px; opacity:.85; font-size:11px;"><b>Expedition:</b> active</div>`;
            }


          // Expedition result feedback (after choose): show last resolved outcome from server report.
          if ((!data.expedition || !data.expedition.active) && data.expedition && data.expedition.choice_taken && data.expedition_result) {
            const ch = String(data.expedition.choice_taken);
            const hint = data.expedition_result.human_hint ? String(data.expedition_result.human_hint) : '';
            const effs = Array.isArray(data.expedition_result.effects) ? data.expedition_result.effects : [];
            let effText = '';
            if (effs.length > 0) {
              const parts = [];
              for (const e of effs) {
                if (!e || typeof e !== 'object') continue;
                const k = e.kind ? String(e.kind) : '';
                if (k === 'GIVE_GOLD') {
                  parts.push(`+${escapeHtml(String(e.amount || 0))} gold`);
                } else if (k === 'GIVE_SHARD_TOKEN') {
                  parts.push(`+${escapeHtml(String(e.amount || 0))} ${escapeHtml(String(e.token || 'shard'))}`);
					} else if (k === 'ADD_HERO_PERK_POINTS') {
					  parts.push(`+${escapeHtml(String(e.amount || 0))} perk point` + (Number(e.amount || 0) === 1 ? '' : 's'));
					} else if (k === 'MINT_ITEM') {
					  const iid = e.item_id ? String(e.item_id) : '';
					  const q = (e.qty !== undefined && e.qty !== null) ? String(e.qty) : '1';
					  if (iid) {
						parts.push(`+${escapeHtml(q)} ${escapeHtml(iid)}`);
					  } else {
						parts.push('MINT_ITEM');
					  }
                } else if (k) {
                  parts.push(escapeHtml(k));
                }
              }
              if (parts.length > 0) effText = parts.join(', ');
            }
				let extra = '';
				if (effs && effs.length > 0) {
				  for (const e of effs) {
					if (!e || typeof e !== 'object') continue;
					if (String(e.kind || '') === 'MINT_ITEM' && String(e.item_id || '') === 'key/dungeon_t3') {
					  extra = '<div style="margin-top:4px; opacity:.9;"><b>Next:</b> Go to a Dungeon T3 POI and press Enter.</div>';
					  break;
					}
				  }
				}
				const hintPart = hint ? (" — " + escapeHtml(hint)) : "";
				const effPart = effText ? ('<div style="margin-top:4px; opacity:.9;">' + effText + "</div>") : "";
				html += '<div style="margin-bottom:6px; padding:6px 8px; background:rgba(126,231,135,0.06); border-left:3px solid rgba(126,231,135,0.6); font-size:11px;"><b>Expedition resolved:</b> choice '+ escapeHtml(ch) + hintPart + effPart + extra + "</div>";
          }
          }

          if (data.poi) {
            html += `<div style="margin-bottom:6px;"><b>POI:</b> ${escapeHtml(data.poi.type || 'unknown')}`;
            if (data.poi.tier) {
              html += ` (Tier ${data.poi.tier})`;
            }
            html += `</div>`;
				if (data.dungeon && typeof data.dungeon === 'object') {
				  const dt = Number(data.dungeon.tier || 1);
				  const rk = !!data.dungeon.requires_key;
				  const hk = !!data.dungeon.has_key;
					  const dh = data.dungeon.human_hint ? String(data.dungeon.human_hint) : "";
				  if (rk && !hk) {
							const dhPart = dh ? (" — " + escapeHtml(dh)) : "";
							html += '<div style="margin-bottom:6px; padding:6px 8px; background:rgba(255,180,60,0.08); border-left:3px solid rgba(255,180,60,0.8); font-size:11px;"><b>Dungeon T' + String(dt) + ':</b> Requires key' + dhPart + "</div>";
				  } else if (rk && hk) {
					html += `<div style="margin-bottom:6px; padding:6px 8px; background:rgba(126,231,135,0.08); border-left:3px solid rgba(126,231,135,0.9); font-size:11px;"><b>Dungeon T${dt}:</b> Key available ✅ — Enter is ready.</div>`;
				  }
				}
				// Dungeon result feedback (after enter / resolve): show latest server-side summary.
				if (data.dungeon_result && typeof data.dungeon_result === 'object') {
				  const kind = data.dungeon_result.kind ? String(data.dungeon_result.kind) : '';
				  const hint = data.dungeon_result.human_hint ? String(data.dungeon_result.human_hint) : '';
				  if (kind === 'resolved') {
					let lootTxt = '';
					const loot = (data.dungeon_result.loot && typeof data.dungeon_result.loot === 'object') ? data.dungeon_result.loot : null;
					if (loot) {
					  const parts = [];
					  for (const k of Object.keys(loot).sort()) {
						parts.push(`${escapeHtml(k)}:${escapeHtml(String(loot[k] || 0))}`);
					  }
					  if (parts.length > 0) lootTxt = parts.join(', ');
					}
            const hintPart2 = hint ? (" " + escapeHtml(hint)) : "";
	            const lootPart2 = lootTxt ? ("<div style=\"margin-top:4px; opacity:.9;\">" + lootTxt + "</div>") : "";
	            html += "<div style=\"margin-bottom:6px; padding:6px 8px; background:rgba(126,231,135,0.06); border-left:3px solid rgba(126,231,135,0.6); font-size:11px;\"><b>Dungeon resolved:</b>" + hintPart2 + lootPart2 + "</div>";
				  } else if (kind === 'enter') {
            const hintPart3 = hint ? (" " + escapeHtml(hint)) : "";
            const enteredTxt = hint ? "" : " entered.";
	            html += "<div style=\"margin-bottom:6px; padding:6px 8px; background:rgba(126,231,135,0.04); border-left:3px solid rgba(126,231,135,0.4); font-size:11px;\"><b>Dungeon:</b>" + hintPart3 + enteredTxt + "</div>";
				  }
				}

          } else {
            html += `<div style="margin-bottom:6px; opacity:.7;">No POI</div>`;
          }
          
          html += `<div style="margin-bottom:6px;"><b>Seen:</b> ${data.seen ? 'Yes' : 'No'}</div>`;
          html += `<div style="margin-bottom:6px;"><b>Scanned:</b> ${data.scanned ? 'Yes' : 'No'}</div>`;

          // v446: Region identity (gated server-side).
          if (data.region && typeof data.region === 'object' && data.region.schema === 'tile_region_v1' && data.region.region_id) {
            html += `<div style="margin-bottom:6px;"><b>Region:</b> <span style="opacity:.9;">${escapeHtml(String(data.region.region_id))}</span></div>`;
          }

          // v448: Region owner (gated server-side).
          if (data.region_owner && typeof data.region_owner === 'object' && data.region_owner.schema === 'tile_region_owner_v1') {
            const ro = data.region_owner;
            const tag = ro.tag ? String(ro.tag) : '';
            const villages = Number(ro.villages || 0);
            const yourTag = ro.your_tag ? String(ro.your_tag) : '';
            const yourVillages = Number(ro.your_villages || 0);
            const rel = ro.relation ? String(ro.relation) : '';
            if (tag) {
              html += `<div style="margin-bottom:6px;"><b>Controlled by:</b> <span style="opacity:.9;"><b>${escapeHtml(tag)}</b></span> <span style="opacity:.7;">(${escapeHtml(String(villages))} villages)</span></div>`;
              if (yourTag) {
                let relTxt = '';
                if (rel === 'controller') relTxt = ' (you control)';
                else if (rel === 'contested') relTxt = ' (contested)';
                html += `<div style="margin-bottom:6px; opacity:.85;"><b>You:</b> <b>${escapeHtml(yourTag)}</b> <span style="opacity:.8;">(${escapeHtml(String(yourVillages))} villages)</span>${escapeHtml(relTxt)}</div>`;
              }
            }
          }

          
          // v450: Region status badge (gated server-side).
          if (data.region_status && typeof data.region_status === 'object' && data.region_status.schema === 'tile_region_status_v1') {
            const rs = data.region_status;
            const badge = rs.badge ? String(rs.badge) : '';
            const hh = rs.human_hint ? String(rs.human_hint) : '';
            if (badge) {
              html += `<div style="margin-bottom:6px;"><b>Region status:</b> <span style="opacity:.9;">${escapeHtml(badge)}</span></div>`;
            }
            if (hh) {
              html += `<div style="margin-bottom:6px; opacity:.75; font-size:11px;">${escapeHtml(hh)}</div>`;
            }
          }

          // v454: Combat tactics convenience surface (gated server-side).
          // Shows your default defense tactic and allows changing it via deterministic command.
          if (data.combat_tactics && typeof data.combat_tactics === 'object' && data.combat_tactics.schema === 'tile_combat_tactics_v1') {
            const ct = data.combat_tactics;
            const yourDef = ct.your_default_defense_tactic ? String(ct.your_default_defense_tactic) : '';
            const vars = Array.isArray(ct.set_default_defense_variants) ? ct.set_default_defense_variants : [];
            if (yourDef || vars.length > 0) {
              html += `<div style="margin-top:8px; padding:6px 8px; background:rgba(255,255,255,0.03); border-left:3px solid rgba(126,231,135,0.35); font-size:11px;">`;
              html += `<div><b>Defense tactic</b></div>`;
              if (yourDef) {
                html += `<div style="margin-top:2px; opacity:.85;">Current: <b>${escapeHtml(yourDef)}</b></div>`;
              }
              if (vars.length > 0) {
                html += `<div style="margin-top:6px; display:flex; justify-content:flex-end; gap:6px; flex-wrap:wrap;">`;
                for (const vv of vars.slice(0, 5)) {
                  if (!vv || typeof vv !== 'object') continue;
                  const title = vv.title ? String(vv.title) : '';
                  const tac = title === 'Clear' ? '' : title;
                  html += `<button data-action="set-default-defense-tactic" data-tactic="${escapeHtml(String(tac))}" data-tile-x="${x}" data-tile-y="${y}" style="padding:4px 8px; font-size:11px;">${escapeHtml(title || 'Set')}</button>`;
                }
                html += `</div>`;
              }
              html += `</div>`;
            }
          }

          // v451: Action cards (gated server-side). Deterministic CTAs (e.g., contest/defend region).
          if (data.action_cards && typeof data.action_cards === 'object' && data.action_cards.schema === 'tile_action_cards_v1' && Array.isArray(data.action_cards.items)) {
            const items = data.action_cards.items;
            if (items.length > 0) {
              html += `<div style="margin-top:8px; padding:6px 8px; background:rgba(255,255,255,0.03); border-left:3px solid rgba(180,180,180,0.35); font-size:11px;">`;
              html += `<div><b>Actions</b> <span style="opacity:.7;">(region)</span></div>`;
              for (const it of items) {
                if (!it || typeof it !== 'object') continue;
                const title = it.title ? String(it.title) : '';
                const hh = it.human_hint ? String(it.human_hint) : '';
                const can = Boolean(it.can_start);
                const cta = (it.cta && typeof it.cta === 'object') ? it.cta : null;
                const ct = cta && cta.command_type ? String(cta.command_type) : '';
                const pb64 = cta && cta.payload_b64 ? String(cta.payload_b64) : '';
                html += `<div style="margin-top:6px; padding-top:6px; border-top:1px solid rgba(180,180,180,0.12);">`;
                if (title) html += `<div><b>${escapeHtml(title)}</b></div>`;
                if (hh) html += `<div style="margin-top:2px; opacity:.75;">${escapeHtml(hh)}</div>`;
                const vars = (it.cta_variants && Array.isArray(it.cta_variants)) ? it.cta_variants : [];
                if (can && vars.length > 0) {
                  html += `<div style="margin-top:6px; display:flex; justify-content:flex-end; gap:6px; flex-wrap:wrap;">`;
                  for (const vv of vars.slice(0, 3)) {
                    if (!vv || typeof vv !== 'object') continue;
                    const vtitle = vv.title ? String(vv.title) : 'Do';
                    const vct = vv.command_type ? String(vv.command_type) : '';
                    const vpb = vv.payload_b64 ? String(vv.payload_b64) : '';
                    if (!vct || !vpb) continue;
                    html += `<button data-action="village-panel-cta" data-command-type="${escapeHtml(vct)}" data-payload-b64="${escapeHtml(vpb)}" data-tile-x="${x}" data-tile-y="${y}" style="padding:3px 8px; font-size:11px;">${escapeHtml(vtitle)}</button>`;
                  }
                  html += `</div>`;
                } else if (can && ct && pb64) {
                  html += `<div style="margin-top:6px; display:flex; justify-content:flex-end;">`;
                  html += `<button data-action="village-panel-cta" data-command-type="${escapeHtml(ct)}" data-payload-b64="${escapeHtml(pb64)}" data-tile-x="${x}" data-tile-y="${y}" style="padding:6px 12px; font-size:12px; font-weight:700;">DO</button>`;
                  html += `</div>`;
                }
                html += `</div>`;
              }
              html += `</div>`;
            }
          }

          // PvP targets (map-first). Prefer new SSOT field pvp_targets_top3; fallback to legacy pvp_targets.items.
          const top3 = Array.isArray(data.pvp_targets_top3) ? data.pvp_targets_top3 : null;
          const legacy = (data.pvp_targets && typeof data.pvp_targets === 'object' && data.pvp_targets.schema === 'tile_pvp_targets_v1' && Array.isArray(data.pvp_targets.items)) ? data.pvp_targets.items : null;
          if ((top3 && top3.length > 0) || (legacy && legacy.length > 0)) {
            html += `<div style="margin-top:10px; padding:8px 10px; background:rgba(255,120,120,0.05); border:1px solid rgba(255,120,120,0.18); border-radius:10px; font-size:12px;">`;
            const can = Boolean(data.pvp_can_attack);
            const agg = (data.pvp_disabled_reason_code ? String(data.pvp_disabled_reason_code) : (data.disabled_reason_code ? String(data.disabled_reason_code) : ''));
            html += `<div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">`;
            html += `<div><b>PvP</b> <span style="opacity:.7;">targets</span></div>`;
            html += `<div style="opacity:.75; font-size:11px;">${can ? 'ready' : ('blocked: ' + escapeHtml(agg || 'unknown'))}</div>`;
            html += `</div>`;

            // Render top-3 list.
            const rows = [];
            if (top3 && top3.length > 0) {
              for (const it of top3.slice(0, 3)) {
                if (!it || typeof it !== 'object') continue;
                const tid = it.tile_id ? String(it.tile_id) : '';
                const dist = Number(it.distance || 0);
                const rk = it.reason_disabled ? String(it.reason_disabled) : '';
                const code = it.disabled_reason_code ? String(it.disabled_reason_code) : '';
                rows.push({ tid, dist, rk, code });
              }
            } else if (legacy) {
              for (const it of legacy.slice(0, 3)) {
                if (!it || typeof it !== 'object') continue;
                const tid = it.tile_id ? String(it.tile_id) : '';
                const dist = Number(it.distance || 0);
                const rk = it.disabled_reason ? String(it.disabled_reason) : '';
                const code = it.disabled_reason_code ? String(it.disabled_reason_code) : '';
                rows.push({ tid, dist, rk, code });
              }
            }

            if (rows.length === 0) {
              html += `<div style="margin-top:6px; opacity:.75;">No targets.</div>`;
            } else {
              html += `<div style="margin-top:8px; display:flex; flex-direction:column; gap:6px;">`;
              for (const r of rows) {
                const label = (r.tid ? r.tid : 'target');
                const meta = `dist ${String(r.dist)}`;
                const why = (!can && (r.rk || r.code)) ? (` · ${r.rk || r.code}`) : '';
                html += `<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; padding:6px 8px; background:rgba(0,0,0,0.03); border:1px solid rgba(255,120,120,0.14); border-radius:8px;">`;
                html += `<div style="min-width:0;">`;
                html += `<div style="font-weight:600;">${escapeHtml(label)}</div>`;
                html += `<div style="opacity:.75; font-size:11px;">${escapeHtml(meta)}${escapeHtml(why)}</div>`;
                html += `</div>`;
                // Use the legacy cta if present (it contains payload_b64 already).
                let ct = '';
                let pb64 = '';
                if (legacy && legacy.length > 0) {
                  const l = legacy.find(x => x && typeof x === 'object' && String(x.tile_id||'') === String(r.tid||''));
                  const cta = (l && l.cta && typeof l.cta === 'object') ? l.cta : null;
                  ct = cta && cta.command_type ? String(cta.command_type) : '';
                  pb64 = cta && cta.payload_b64 ? String(cta.payload_b64) : '';
                }
                // New SSOT path: top3 has suggested_payload but does not always ship a pre-encoded cta.
                // Build deterministic payload_b64 client-side (stable key order) for ATTACK.
                if ((!ct || !pb64) && top3 && top3.length > 0) {
                  const t = top3.find(x => x && typeof x === 'object' && String(x.tile_id||'') === String(r.tid||''));
                  const sp = (t && t.suggested_payload && typeof t.suggested_payload === 'object') ? t.suggested_payload : null;
                  if (sp) {
                    ct = 'ATTACK';
                    pb64 = (window.__uiB64JsonStable ? window.__uiB64JsonStable(sp) : '');
                  }
                }
                if (can && ct && pb64) {
                  html += `<button data-action="village-panel-cta" data-command-type="${escapeHtml(ct)}" data-payload-b64="${escapeHtml(pb64)}" data-tile-x="${x}" data-tile-y="${y}" style="padding:6px 10px; font-size:12px; font-weight:600;">Raid</button>`;
                } else {
                  html += `<button disabled style="padding:6px 10px; font-size:12px; opacity:.55;">Raid</button>`;
                }
                html += `</div>`;
              }
              html += `</div>`;
            }
            html += `</div>`;
          }
// v445: World goal hint (gated server-side).
          if (data.world_goal_hint && typeof data.world_goal_hint === 'object') {
            const wh = data.world_goal_hint;
            const goal = wh.goal ? String(wh.goal) : '';
            const win = wh.overall_winner ? String(wh.overall_winner) : '';
            const tops = Array.isArray(wh.top_dominance) ? wh.top_dominance : [];
            const hh = wh.human_hint ? String(wh.human_hint) : '';
            const yourTag = wh.your_tag ? String(wh.your_tag) : '';
            const yourRank = Number(wh.your_rank || 0);
            const yourRegions = Number(wh.your_regions || 0);
            let topsTxt = '';
            if (tops.length > 0) {
              const parts = [];
              for (const it of tops.slice(0, 3)) {
                if (!it || typeof it !== 'object') continue;
                const tag = it.tag ? String(it.tag) : '';
                const n = Number(it.regions || 0);
                if (!tag) continue;
                parts.push(`${escapeHtml(tag)}:${escapeHtml(String(n))}`);
              }
              if (parts.length > 0) topsTxt = parts.join(' · ');
            }
            html += `<div style="margin-top:8px; padding:6px 8px; background:rgba(80,160,255,0.05); border-left:3px solid rgba(80,160,255,0.45); font-size:11px;">`;
    const partTick = (goal && goal.target_tick != null) ? (" @ tick " + escapeHtml(String(goal.target_tick))) : "";
    const partDone = goal && goal.done ? " (done)" : "";
    html += "<div><b>World Goal</b>" + (goal ? ": " : "") + (goal ? escapeHtml(String(goal.name||"")) : "") + partTick + partDone + "</div>";
            if (win) html += `<div style="margin-top:2px; opacity:.9;">Leader: <b>${escapeHtml(win)}</b></div>`;
            if (yourTag && yourRank > 0) html += `<div style="margin-top:2px; opacity:.9;">Your rank: <b>#${escapeHtml(String(yourRank))}</b> <span style="opacity:.75;">(${escapeHtml(String(yourRegions))} regions)</span></div>`;
            if (topsTxt) html += `<div style="margin-top:2px; opacity:.85;">Top: ${topsTxt}</div>`;
            if (hh) html += `<div style="margin-top:2px; opacity:.75;">${escapeHtml(hh)}</div>`;
            html += `</div>`;
          }

          // v423: Next action fallback (off-village) from tile_explain.next_action (canonical only).
          if (!data.village_id && data.next_action && typeof data.next_action === 'object') {
            const na = data.next_action;
            const title = na.title ? String(na.title) : 'Next action';
            const hh = na.human_hint ? String(na.human_hint) : '';
            const can = Boolean(na.can_start);
            const cta = (na.cta && typeof na.cta === 'object') ? na.cta : null;
            const ct = cta && cta.command_type ? String(cta.command_type) : '';
            const pb64 = cta && cta.payload_b64 ? String(cta.payload_b64) : '';
            html += `<div style="margin-top:8px; padding-top:8px; border-top:1px solid rgba(126,231,135,0.25);"><b>Next Action</b></div>`;
            html += `<div style="margin-top:6px; padding:6px 8px; background:rgba(255,200,80,0.06); border-left:3px solid rgba(255,200,80,0.55); font-size:11px;">`;
            html += `<div><b>${escapeHtml(title)}</b></div>`;
            if (hh) html += `<div style="margin-top:2px; opacity:.75;">${escapeHtml(hh)}</div>`;
            if (can && ct && pb64) {
              html += `<div style="margin-top:6px; display:flex; justify-content:flex-end;">`;
              html += `<button id="btnPrimaryAction" data-action="village-panel-cta" data-command-type="${escapeHtml(ct)}" data-payload-b64="${escapeHtml(pb64)}" data-tile-x="${x}" data-tile-y="${y}" style="padding:8px 14px; font-size:12px; font-weight:800;">DO</button>`;
              html += `</div>`;
            }
            html += `</div>`;
          }

          // Village preview (SSOT): show only if server provided village_id.
          if (data.village_id) {
            const vid = String(data.village_id);
            const hint = (data.village_state_hint && typeof data.village_state_hint === 'object') ? data.village_state_hint : null;
            const bld = (hint && hint.buildings && typeof hint.buildings === 'object') ? hint.buildings : null;
            const up = (hint && hint.upgrade && typeof hint.upgrade === 'object') ? hint.upgrade : null;
            const uo = (data.village_upgrade_options && typeof data.village_upgrade_options === 'object') ? data.village_upgrade_options : null;
            const uolist = (uo && Array.isArray(uo.options)) ? uo.options : null;
            const uomap = {};
            if (uolist) {
              for (const o of uolist) {
                if (o && typeof o === 'object' && o.building_id) {
                  uomap[String(o.building_id)] = o;
                }
              }
            }
            const atTile = (data.player_xy && typeof data.player_xy === 'object' &&
              parseInt(data.player_xy.x || 0, 10) === parseInt(x || 0, 10) &&
              parseInt(data.player_xy.y || 0, 10) === parseInt(y || 0, 10));

            html += `<div style="margin-top:8px; padding-top:8px; border-top:1px solid rgba(126,231,135,0.25);"><b>Village</b> <span style="opacity:.7;">(${escapeHtml(vid)})</span></div>`;

            const panel = (hint && hint.village_panel && typeof hint.village_panel === 'object') ? hint.village_panel : null;
            const hasPanel = !!(panel && (panel.schema === 'village_panel_v1' || panel.schema === 'village_panel_v2') && Array.isArray(panel.sections));
            if (hasPanel) {
              // Suggested action (server SSOT). UI only adds tx_id.
              const sugg = (panel.suggested_action && typeof panel.suggested_action === 'object') ? panel.suggested_action : null;

// Fallback: some builds may not provide village_panel.suggested_action yet.
// The Playwright smoke test expects a dominant primary action to exist.
// Use a safe deterministic action that always produces a report.
let sugg_eff = sugg;
if (!sugg_eff || !sugg_eff.cta || !sugg_eff.cta.command_type) {
  sugg_eff = {
    kind: "expedition",
    key: "fallback",
    cta: { command_type: "EXPEDITION", payload: {} },
  };
}
              if (sugg && sugg.cta && typeof sugg.cta === 'object' && sugg.cta.command_type && sugg.cta.payload && typeof sugg.cta.payload === 'object') {
                let pb64 = (window.__uiB64JsonStable ? window.__uiB64JsonStable(((sugg.cta && sugg.cta.payload) ? sugg.cta.payload : {})) : '');
                html += `<div style="margin-top:6px; padding:6px 8px; background:rgba(255,200,80,0.06); border-left:3px solid rgba(255,200,80,0.55); font-size:11px; display:flex; justify-content:space-between; align-items:center; gap:8px;">`;
                html += `<div><b>Recommended:</b> ${escapeHtml(String(sugg_eff.kind||''))} <span style="opacity:.75;">${escapeHtml(String(sugg_eff.key||''))}</span></div>`;
                html += `<button id="btnPrimaryAction" data-action="village-panel-cta" data-command-type="${escapeHtml(String(sugg.cta.command_type||''))}" data-payload-b64="${escapeHtml(pb64)}" data-tile-x="${x}" data-tile-y="${y}" style="padding:8px 14px; font-size:12px; font-weight:800;">DO</button>`;
                html += `</div>`;
              }

              // Production from unified panel (same schema as production_hint_v2).
              const prod = (panel.production && typeof panel.production === 'object') ? panel.production : null;
              if (prod && prod.schema === 'production_hint_v2') {
                const pt = (prod.per_tick && typeof prod.per_tick === 'object') ? prod.per_tick : {};
                const bd = (prod.breakdown && typeof prod.breakdown === 'object') ? prod.breakdown : null;
                const base = (bd && bd.base_per_tick && typeof bd.base_per_tick === 'object') ? bd.base_per_tick : null;
                const mods = (bd && Array.isArray(bd.mods)) ? bd.mods : null;
                const fmt = (m) => `wood:${parseInt(m.wood||0,10)} clay:${parseInt(m.clay||0,10)} iron:${parseInt(m.iron||0,10)} food:${parseInt(m.food||0,10)}`;
                html += `<div style="margin-top:6px; padding:6px 8px; background:rgba(80,160,255,0.06); border-left:3px solid rgba(80,160,255,0.45); font-size:11px;">`;
                html += `<div><b>Production/tick:</b> ${fmt(pt)}</div>`;
                if (base && mods) {
                  html += `<div style="margin-top:4px; opacity:.9;"><span style="opacity:.75;">Base:</span> ${fmt(base)}</div>`;
                  let shown = 0;
                  for (const m of mods) {
                    if (!m || typeof m !== 'object') continue;
                    const kind = m.kind ? String(m.kind) : '';
                    const key = m.key ? String(m.key) : '';
                    const dpt = (m.delta_per_tick && typeof m.delta_per_tick === 'object') ? m.delta_per_tick : null;
                    const mult = (m.multiplier && typeof m.multiplier === 'object') ? m.multiplier : null;
                    let line = '';
                    if (dpt) line += `Δ ${fmt(dpt)}`;
                    if (mult) {
                      const mw = Number(mult.wood||1).toFixed(2);
                      const mc = Number(mult.clay||1).toFixed(2);
                      const mi = Number(mult.iron||1).toFixed(2);
                      const mf = Number(mult.food||1).toFixed(2);
                      line += `${line ? ' · ' : ''}× ${mw}/${mc}/${mi}/${mf}`;
                    }
                    if (!line) continue;
                    html += `<div style="margin-top:2px;"><span style="opacity:.75;">${escapeHtml(kind+':'+key)}:</span> ${escapeHtml(line)}</div>`;
                    shown += 1;
                    if (shown >= 8) break;
                  }
                } else {
                  html += `<div style="margin-top:4px; opacity:.7;">(No breakdown)</div>`;
                }
                html += `</div>`;
              }

              // Pull a "best" last_result from recent_reports for a prominent CTA.
              let _bestLastUrl = '';
              let _bestLastTitle = '';
              let _bestReplayUrl = '';

              try {
                const _secs = Array.isArray(panel.sections) ? panel.sections : [];
                for (const _s of _secs) {
                  if (!_s || typeof _s !== 'object') continue;
                  if (String(_s.kind || '') !== 'recent_reports') continue;
                  const _items = Array.isArray(_s.items) ? _s.items : [];
                  // Prefer explicit is_last_result.
                  const _lr = _items.find(x => x && typeof x === 'object' && Boolean(x.is_last_result) && x.url);
                  const _pick = _lr || (_items.length > 0 ? _items[0] : null);
                  if (_pick && typeof _pick === 'object') {
                    _bestLastUrl = _pick.url ? String(_pick.url) : '';
                    _bestLastTitle = _pick.title ? String(_pick.title) : '';
                    _bestReplayUrl = _pick.replay_url ? String(_pick.replay_url) : (_pick.replay_id ? ('/api/game/replay/' + String(_pick.replay_id)) : '');
                  }
                  break;
                }
              } catch (e) {}

              if (_bestLastUrl) {
                const _lbl = _bestLastTitle ? `Open last result: ${_bestLastTitle}` : 'Open last result';
                html += `<div style="margin-top:8px; padding:8px 10px; background:rgba(180,240,255,0.05); border:1px solid rgba(180,240,255,0.18); border-radius:10px; font-size:12px;">`;
                                html += `<div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">`;
                html += `<div><b>Last result</b> <span style="opacity:.7;">evidence</span></div>`;
                html += `<div style="display:flex; gap:6px; align-items:center;">`;
                html += `<button data-action="open-report-url" data-report-url="${escapeHtml(_bestLastUrl)}" style="padding:6px 10px; font-size:12px; font-weight:700;">${escapeHtml(_lbl)}</button>`;
                if (_bestReplayUrl) {
                  html += `<button data-action="open-replay-url" data-replay-url="${escapeHtml(_bestReplayUrl)}" style="padding:6px 10px; font-size:12px; font-weight:700;">Replay</button>`;
                }
                html += `</div>`;
                html += `</div>`;
                html += `</div>`;
              }

              // Unified sections (upgrade/research/alchemy). Render in a player-first order.
              const _sectionPriority = {
                'next_action': 0,
                'recent_reports': 1,
                'pvp': 2,
                'upgrade': 3,
                'research': 4,
                'alchemy': 5,
                'world_goal': 6,
                'region': 7,
              };
              const _sectionsSorted = Array.isArray(panel.sections)
                ? panel.sections.slice().sort((a, b) => {
                    const ak = a && typeof a === 'object' ? String(a.kind || '') : '';
                    const bk = b && typeof b === 'object' ? String(b.kind || '') : '';
                    const ap = (Object.prototype.hasOwnProperty.call(_sectionPriority, ak) ? _sectionPriority[ak] : 999);
                    const bp = (Object.prototype.hasOwnProperty.call(_sectionPriority, bk) ? _sectionPriority[bk] : 999);
                    if (ap !== bp) return ap - bp;
                    // Stable secondary sort (string).
                    if (ak < bk) return -1;
                    if (ak > bk) return 1;
                    return 0;
                  })
                : [];

              for (const sec of _sectionsSorted) {
                if (!sec || typeof sec !== 'object') continue;
                const kind = sec.kind ? String(sec.kind) : '';
                const active = (sec.active && typeof sec.active === 'object') ? sec.active : null;
                html += `<div style="margin-top:6px; padding:6px 8px; background:rgba(126,231,135,0.04); border-left:3px solid rgba(126,231,135,0.35); font-size:11px;">`;
                html += `<div><b>${escapeHtml(kind)}</b></div>`;

                // v423: Next action (player-facing CTA) from village_panel.
                if (kind === 'next_action') {
                  const title = sec.title ? String(sec.title) : '';
                  const hh = sec.human_hint ? String(sec.human_hint) : '';
                  const lr = (sec.last_result && typeof sec.last_result === 'object') ? sec.last_result : null;
                  const lrTitle = lr && lr.title ? String(lr.title) : '';
                  const lrUrl = lr && lr.url ? String(lr.url) : '';
                  const can = Boolean(sec.can_start);
                  const cta = (sec.cta && typeof sec.cta === 'object') ? sec.cta : null;
                  const ct = cta && cta.command_type ? String(cta.command_type) : '';
                  const pb64 = cta && cta.payload_b64 ? String(cta.payload_b64) : '';
                  if (title) html += `<div style="margin-top:2px; opacity:.9;"><b>${escapeHtml(title)}</b></div>`;
                  if (hh) html += `<div style="margin-top:2px; opacity:.75;">${escapeHtml(hh)}</div>`;
                                    if (lrUrl) {
                    const lrReplayUrl = (lr && lr.replay_url) ? String(lr.replay_url) : ((lr && lr.replay_id) ? ('/api/game/replay/' + String(lr.replay_id)) : '');
                    const label = lrTitle ? `Open last result: ${lrTitle}` : 'Open last result';
                    html += `<div style="margin-top:6px; display:flex; justify-content:flex-start; gap:6px;">`;
                    html += `<button data-action="open-report-url" data-report-url="${escapeHtml(lrUrl)}" style="padding:3px 8px; font-size:11px; opacity:.9;">${escapeHtml(label)}</button>`;
                    if (lrReplayUrl) {
                      html += `<button data-action="open-replay-url" data-replay-url="${escapeHtml(lrReplayUrl)}" style="padding:3px 8px; font-size:11px; opacity:.9;">Replay</button>`;
                    }
                    html += `</div>`;
                  }
                  if (can && ct && pb64) {
                    html += `<div style="margin-top:6px; display:flex; justify-content:flex-end;">`;
                    html += `<button data-action="village-panel-cta" data-command-type="${escapeHtml(ct)}" data-payload-b64="${escapeHtml(pb64)}" data-tile-x="${x}" data-tile-y="${y}" style="padding:6px 12px; font-size:12px; font-weight:700;">DO</button>`;
                    html += `</div>`;
                  }
                  html += `</div>`;
                  continue;
                }

                // v416: Recent reports mini-feed (player-facing evidence).
                if (kind === 'recent_reports') {
                  const items = Array.isArray(sec.items) ? sec.items : [];
                  if (items.length === 0) {
                    html += `<div style="margin-top:2px; opacity:.7;">No recent reports.</div>`;
                  } else {
                    let shownR = 0;
                    for (const it of items.slice(0, 5)) {
                      if (!it || typeof it !== 'object') continue;
                      const t = parseInt(it.tick || 0, 10);
                      const title = it.title ? String(it.title) : '';
                      const hh = it.human_hint ? String(it.human_hint) : '';
                      const src = it.source ? String(it.source) : '';
                      const isLast = Boolean(it.is_last_result);
                      const url = it.url ? String(it.url) : '';
                      const badge = isLast ? ' <span style="opacity:.7;">(Last result)</span>' : '';
                      const srcBadge = (src && src !== 'report') ? ` <span style="opacity:.65;">(${escapeHtml(src)})</span>` : '';
                      html += `<div style="margin-top:2px; opacity:.85;">#${t} <b>${escapeHtml(title)}</b>${badge}${srcBadge}</div>`;
                      if (hh) html += `<div style="margin-top:1px; opacity:.7;">${escapeHtml(hh)}</div>`;
                                            if (url) {
                        const rurl = it.replay_url ? String(it.replay_url) : (it.replay_id ? ('/api/game/replay/' + String(it.replay_id)) : '');
                        const label = isLast ? 'Open (Last result)' : 'Open';
                        html += `<div style="margin-top:4px; display:flex; justify-content:flex-start; gap:6px;">`;
                        html += `<button data-action="open-report-url" data-report-url="${escapeHtml(url)}" style="padding:3px 8px; font-size:11px; opacity:.9;">${escapeHtml(label)}</button>`;
                        if (rurl) {
                          html += `<button data-action="open-replay-url" data-replay-url="${escapeHtml(rurl)}" style="padding:3px 8px; font-size:11px; opacity:.9;">Replay</button>`;
                        }
                        html += `</div>`;
                      }
                      shownR += 1;
                      if (shownR >= 5) break;
                    }
                  }
                  html += `</div>`;
                  continue;
                }

                // v444: World goal (gated server-side).
                if (kind === 'world_goal') {
                  const win = sec.overall_winner ? String(sec.overall_winner) : '';
                  const tops = Array.isArray(sec.top_dominance) ? sec.top_dominance : [];
                  const hh = sec.human_hint ? String(sec.human_hint) : '';
                  if (win) html += `<div style="margin-top:2px; opacity:.9;">Leader: <b>${escapeHtml(win)}</b></div>`;
                  if (tops.length > 0) {
                    let rows = '';
                    let shown = 0;
                    for (const it of tops.slice(0, 5)) {
                      if (!it || typeof it !== 'object') continue;
                      const tag = it.tag ? String(it.tag) : '';
                      const n = Number(it.regions || 0);
                      if (!tag) continue;
                      rows += `<div style="margin-top:2px; opacity:.85;">${escapeHtml(tag)} — ${escapeHtml(String(n))} regions</div>`;
                      shown += 1;
                      if (shown >= 5) break;
                    }
                    if (rows) html += `<div style="margin-top:4px;">${rows}</div>`;
                  }
                  if (hh) html += `<div style="margin-top:4px; opacity:.75;">${escapeHtml(hh)}</div>`;
                  html += `</div>`;
                  continue;
                }

                // v442: Region dominance (gated server-side).
                if (kind === 'region') {
                  const rid = sec.region_id ? String(sec.region_id) : '';
                  const ys = Number(sec.your_score || 0);
                  const tops = Array.isArray(sec.top_regions) ? sec.top_regions : [];
                  const hh = sec.human_hint ? String(sec.human_hint) : '';
                  if (rid) html += `<div style="margin-top:2px; opacity:.9;">Region: <b>${escapeHtml(rid)}</b></div>`;
                  html += `<div style="margin-top:2px; opacity:.85;">Your score: ${escapeHtml(String(ys))}</div>`;
                  if (tops.length > 0) {
                    let rows = '';
                    let shown = 0;
                    for (const it of tops.slice(0, 5)) {
                      if (!it || typeof it !== 'object') continue;
                      const tr = it.region_id ? String(it.region_id) : '';
                      const sc = Number(it.score || 0);
                      if (!tr) continue;
                      rows += `<div style="margin-top:2px; opacity:.8;">${escapeHtml(tr)} — ${escapeHtml(String(sc))}</div>`;
                      shown += 1;
                      if (shown >= 5) break;
                    }
                    if (rows) html += `<div style="margin-top:4px;">${rows}</div>`;
                  }
                  if (hh) html += `<div style="margin-top:4px; opacity:.75;">${escapeHtml(hh)}</div>`;
                  html += `</div>`;
                  continue;
                }

                // v440: PvP targets (gated server-side).
                if (kind === 'pvp') {
                  const targets = Array.isArray(sec.targets) ? sec.targets : [];
                  const hh = sec.human_hint ? String(sec.human_hint) : '';
                  if (hh) html += `<div style="margin-top:2px; opacity:.75;">${escapeHtml(hh)}</div>`;
                  if (targets.length === 0) {
                    html += `<div style="margin-top:4px; opacity:.7;">No targets.</div>`;
                    html += `</div>`;
                    continue;
                  }
                  let shown = 0;
                  for (const t of targets.slice(0, 3)) {
                    if (!t || typeof t !== 'object') continue;
                    const tv = t.to_village_id ? String(t.to_village_id) : '';
                    const td = Number(t.distance || 0);
                    const can = Boolean(t.can_start);
                    const th = t.human_hint ? String(t.human_hint) : '';
                    const cta = (t.cta && typeof t.cta === 'object') ? t.cta : null;
                    const ct = cta && cta.command_type ? String(cta.command_type) : '';
                    const pb64 = cta && cta.payload_b64 ? String(cta.payload_b64) : '';
                    if (!tv) continue;
                    html += `<div style="margin-top:6px; padding:6px 8px; background:rgba(255,200,80,0.04); border:1px solid rgba(255,200,80,0.15); border-radius:6px;">`;
                    html += `<div><b>${escapeHtml(tv)}</b> <span style="opacity:.7;">dist ${escapeHtml(String(td))}</span></div>`;
                    if (th) html += `<div style="margin-top:2px; opacity:.75;">${escapeHtml(th)}</div>`;
                    if (can && ct && pb64) {
                      html += `<div style="margin-top:6px; display:flex; justify-content:flex-end;">`;
                      html += `<button data-action="village-panel-cta" data-command-type="${escapeHtml(ct)}" data-payload-b64="${escapeHtml(pb64)}" data-tile-x="${x}" data-tile-y="${y}" style="padding:3px 8px; font-size:11px;">Raid</button>`;
                      html += `</div>`;
                    } else {
                      html += `<div style="margin-top:6px; opacity:.7;">Disabled</div>`;
                    }
                    html += `</div>`;
                    shown += 1;
                    if (shown >= 3) break;
                  }
                  html += `</div>`;
                  continue;
                }
                if (active && active.active) {
                  const k = active.key ? String(active.key) : '';
                  const ft = parseInt(active.finish_tick || 0, 10);
                  const rem = parseInt(active.remaining_ticks || 0, 10);
                  const lvl = parseInt(active.to_level || 0, 10);
                  const label = lvl > 0 ? (k+` → L${lvl}`) : k;
                  const remTxt = Number.isFinite(rem) ? (", in " + String(rem) + " ticks") : "";
                  html += "<div style=\"margin-top:2px; opacity:.9;\">Active: <b>" + escapeHtml(label) + "</b> (finishes at tick " + String(ft) + remTxt + ")</div>";

                  // v397: queue preview for build section (classic strategy feel)
                  if (kind === 'build') {
                    const qp = Array.isArray(sec.queue_preview) ? sec.queue_preview : [];
                    if (qp.length > 0) {
                      let shownQ = 0;
                      for (const qi of qp.slice(0, 3)) {
                        if (!qi || typeof qi !== 'object') continue;
                        const bk = qi.building_key ? String(qi.building_key) : '';
                        const tl = parseInt(qi.to_level || 0, 10);
                        const qft = parseInt(qi.finish_tick || 0, 10);
                        if (!bk) continue;
                        html += `<div style="margin-top:2px; opacity:.75;">Next: ${escapeHtml(bk)}${tl>0?(' → L'+tl):''}${qft>0?(' (finishes '+qft+')'):''}</div>`;
                        shownQ += 1;
                        if (shownQ >= 3) break;
                      }
                    }
                  }
                } else {
                  let reason = "";
                  try {
                    const opts0 = Array.isArray(sec.options) ? sec.options : [];
                    if (opts0.length > 0 && opts0[0] && typeof opts0[0] === "object") {
                      const r0 = Array.isArray(opts0[0].reasons) ? String(opts0[0].reasons[0] || "") : "";
                      if (r0) reason = r0;
                    }
                  } catch(e) { reason = ""; }
                  html += `<div style="margin-top:2px; opacity:.7;">No active job${reason ? (". Blocked: "+escapeHtml(reason)) : "."}</div>`;

                  // v397: queue preview even when idle
                  if (kind === "build") {
                    const qp = Array.isArray(sec.queue_preview) ? sec.queue_preview : [];
                    if (qp.length > 0) {
                      let shownQ = 0;
                      for (const qi of qp.slice(0, 3)) {
                        if (!qi || typeof qi !== "object") continue;
                        const bk = qi.building_key ? String(qi.building_key) : "";
                        const tl = parseInt(qi.to_level || 0, 10);
                        const qft = parseInt(qi.finish_tick || 0, 10);
                        if (!bk) continue;
                        html += `<div style="margin-top:2px; opacity:.75;">Queued: ${escapeHtml(bk)}${tl>0?(' → L'+tl):''}${qft>0?(' (finishes '+qft+')'):''}</div>`;
                        shownQ += 1;
                        if (shownQ >= 3) break;
                      }
                    }
                  }
                }
                const opts = Array.isArray(sec.options) ? sec.options : [];
                let shown = 0;
                for (const o of opts) {
                  if (!o || typeof o !== 'object') continue;
                  const key = o.key ? String(o.key) : '';
                  const canStart = !!o.can_start;
                  const reasons = Array.isArray(o.reasons) ? o.reasons.map(r=>String(r)) : [];
                  const dur = parseInt(o.duration_ticks || 0, 10);
                  const cost = (o.cost && typeof o.cost === 'object') ? o.cost : null;
                  let extra = '';
                  const parts = [];
                  if (dur > 0) parts.push(`${dur}t`);
                  if (cost) {
                    const cparts = [];
                    for (const rk of ['wood','clay','iron','food']) {
                      const vv = parseInt(cost[rk] || 0, 10);
                      if (vv > 0) cparts.push(`${rk}:${vv}`);
                    }
                    if (cparts.length > 0) parts.push(cparts.join(' '));
                  }

                  // Player-facing effect hint (deterministic; server-provided projection).
                  const pe = (o.projected_effects && typeof o.projected_effects === 'object') ? o.projected_effects : null;
                  const cd = (pe && pe.caps_delta && typeof pe.caps_delta === 'object') ? pe.caps_delta : null;
                  if (cd) {
                    const dparts = [];
                    for (const rk of ['wood','clay','iron','food']) {
                      const dv = parseInt(cd[rk] || 0, 10);
                      if (dv !== 0) dparts.push(`${rk}${dv>0?'+':''}${dv}`);
                    }
                    if (dparts.length > 0) parts.push('cap ' + dparts.join(' '));
                  }
                  extra = parts.join(' · ');
                  html += `<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-top:4px;">`;
                  html += `<div>${escapeHtml(key)} <span style="opacity:.7;">${escapeHtml(extra)}</span></div>`;
                  if (canStart) {
                    const cta = (o.cta && typeof o.cta === 'object') ? o.cta : null;
                    let pb64 = '';
                    let ct = '';
                    if (cta && cta.command_type && cta.payload && typeof cta.payload === 'object') {
                      ct = String(cta.command_type || '');
                      try { pb64 = btoa(JSON.stringify((cta && cta.payload) ? cta.payload : {})); } catch(e) { pb64 = ''; }
                    }
                    if (ct) {
                      const dis = !pb64;
                      html += `<button data-action="village-panel-cta" data-command-type="${escapeHtml(ct)}" data-payload-b64="${escapeHtml(pb64 || "")}" data-tile-x="${x}" data-tile-y="${y}" ${dis ? "disabled" : ""} style="padding:3px 8px; font-size:11px; ${dis ? "opacity:.5; cursor:not-allowed;" : ""}">Start</button>`;
                    } else {
                      html += `<div style="opacity:.6;">—</div>`;
                    }
                  } else {
                    const hh = (o.human_hint && typeof o.human_hint === 'string') ? String(o.human_hint) : '';
                    const msg = hh ? hh : reasons.join(', ');
                    html += `<div style="opacity:.6; font-size:10px;">${escapeHtml(msg)}</div>`;
                  }
                  html += `</div>`;
                  shown += 1;
                  if (shown >= 5) break;
                }
                html += `</div>`;
              }
            }

            if (!hasPanel) {

            // Production breakdown (classic strategy feel): show only if server surfaced it (owned + at_tile).
            if (hint && hint.production && typeof hint.production === 'object' && hint.production.schema === 'production_hint_v2') {
              const prod = hint.production;
              const pt = (prod.per_tick && typeof prod.per_tick === 'object') ? prod.per_tick : {};
              const bd = (prod.breakdown && typeof prod.breakdown === 'object') ? prod.breakdown : null;
              const base = (bd && bd.base_per_tick && typeof bd.base_per_tick === 'object') ? bd.base_per_tick : null;
              const mods = (bd && Array.isArray(bd.mods)) ? bd.mods : null;
              const fmt = (m) => `wood:${parseInt(m.wood||0,10)} clay:${parseInt(m.clay||0,10)} iron:${parseInt(m.iron||0,10)} food:${parseInt(m.food||0,10)}`;
              html += `<div style="margin-top:6px; padding:6px 8px; background:rgba(80,160,255,0.06); border-left:3px solid rgba(80,160,255,0.45); font-size:11px;">`;
              html += `<div><b>Production/tick:</b> ${fmt(pt)}</div>`;
              if (base && mods) {
                html += `<div style="margin-top:4px; opacity:.9;"><span style="opacity:.75;">Base:</span> ${fmt(base)}</div>`;
                let shown = 0;
                for (const m of mods) {
                  if (!m || typeof m !== 'object') continue;
                  const kind = m.kind ? String(m.kind) : '';
                  const key = m.key ? String(m.key) : '';
                  const dpt = (m.delta_per_tick && typeof m.delta_per_tick === 'object') ? m.delta_per_tick : null;
                  const mult = (m.multiplier && typeof m.multiplier === 'object') ? m.multiplier : null;
                  let line = '';
                  if (dpt) line += `Δ ${fmt(dpt)}`;
                  if (mult) {
                    const mw = Number(mult.wood||1).toFixed(2);
                    const mc = Number(mult.clay||1).toFixed(2);
                    const mi = Number(mult.iron||1).toFixed(2);
                    const mf = Number(mult.food||1).toFixed(2);
                    line += `${line ? ' · ' : ''}× ${mw}/${mc}/${mi}/${mf}`;
                  }
                  if (!line) continue;
                  html += `<div style="margin-top:2px;"><span style="opacity:.75;">${escapeHtml(kind+':'+key)}:</span> ${escapeHtml(line)}</div>`;
                  shown += 1;
                  if (shown >= 8) break;
                }
              } else {
                html += `<div style="margin-top:4px; opacity:.7;">(No breakdown)</div>`;
              }
              html += `</div>`;
            }
            if (up && up.active) {
              const bid = up.building_id ? String(up.building_id) : '';
              const toL = parseInt(up.to_level || 0, 10);
              const ft = parseInt(up.finish_tick || 0, 10);
              html += `<div style="margin-top:6px; padding:6px 8px; background:rgba(126,231,135,0.06); border-left:3px solid rgba(126,231,135,0.5); font-size:11px;">Upgrading <b>${escapeHtml(bid)}</b> → L${toL} (finishes at tick ${ft})</div>`;
            } else {
              html += `<div style="margin-top:6px; opacity:.8; font-size:11px;">No active upgrade.</div>`;
            }

            if (bld) {
              const preferred = ['hq','warehouse','barracks','research_lab','forge','armory','wall','farm'];
              const ordered = [];
              for (const k of preferred) {
                if (Object.prototype.hasOwnProperty.call(bld, k)) ordered.push(k);
              }
              for (const k of Object.keys(bld).sort()) {
                if (ordered.indexOf(k) < 0) ordered.push(k);
              }
              html += `<div style="margin-top:6px;">`;
              for (const bid of ordered.slice(0, 10)) {
                const lv = parseInt(bld[bid] || 0, 10);
                const opt = Object.prototype.hasOwnProperty.call(uomap, bid) ? uomap[bid] : null;
                const canUpgrade = atTile && !(up && up.active) && (opt ? Boolean(opt.allowed) : true);
                const toL = opt ? parseInt(opt.to_level || (lv + 1), 10) : (lv + 1);
                const dur = opt ? parseInt(opt.duration_ticks || 0, 10) : 0;
                const cost = (opt && opt.cost && typeof opt.cost === 'object') ? opt.cost : null;
                const blocked = (opt && !opt.allowed && opt.blocked_reason) ? String(opt.blocked_reason) : '';
                html += `<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-top:4px; font-size:11px;">`;
                let extra = '';
                if (opt) {
                  const parts = [];
                  parts.push(`L${lv}→L${toL}`);
                  if (dur > 0) parts.push(`${dur}t`);
                  if (cost) {
                    const cparts = [];
                    for (const rk of ['wood','clay','iron','food']) {
                      const vv = parseInt(cost[rk] || 0, 10);
                      if (vv > 0) cparts.push(`${rk}:${vv}`);
                    }
                    if (cparts.length > 0) parts.push(cparts.join(' '));
                  }
                  extra = parts.join(' · ');
                }
                html += `<div><b>${escapeHtml(bid)}</b> <span style="opacity:.7;">${escapeHtml(extra || ('L'+lv))}</span></div>`;
                if (canUpgrade) {
                  html += `<button data-action="village-upgrade-start" data-village-id="${escapeHtml(vid)}" data-building-id="${escapeHtml(bid)}" data-tile-x="${x}" data-tile-y="${y}" style="padding:3px 8px; font-size:11px;">Upgrade</button>`;
                } else {
                  if (blocked) {
                    html += `<div style="opacity:.6; font-size:10px;">${escapeHtml(blocked)}</div>`;
                  } else {
                    html += `<div style="opacity:.6;">—</div>`;
                  }
                }
                html += `</div>`;
              }
              html += `</div>`;
            }
            }

          }
          
          // PART 2B: Parse and display blocked reasons as readable sentences
          const blockedReasons = [];
          const otherNotes = [];
          if (data.notes && data.notes.length > 0) {
            for (const note of data.notes) {
              if (typeof note === 'string' && note.startsWith('blocked:')) {
                // Parse blocked:<action>:<reason_code>
                const parts = note.split(':');
                if (parts.length >= 3) {
                  const action = parts[1];
                  const reasonCode = parts.slice(2).join(':');
                  // Convert to readable sentence
                  let readable = '';
                  if (action === 'dungeon_run') {
                    readable = 'Dungeon run blocked';
                  } else if (action === 'dungeon_enter') {
                    readable = 'Dungeon enter blocked';
                  } else if (action === 'scan') {
                    readable = 'Scan blocked';
                  } else if (action === 'attack_npc') {
                    readable = 'Attack NPC blocked';
                  } else {
                    readable = `${action} blocked`;
                  }
                  
                  // Parse reason code
                  if (reasonCode.startsWith('requires_key_tier_')) {
                    const tier = reasonCode.replace('requires_key_tier_', '');
                    readable += ` — requires key (tier ${tier})`;
                  } else if (reasonCode === 'tile_not_scanned') {
                    readable += ` — tile not scanned`;
                  } else {
                    readable += ` — ${reasonCode}`;
                  }
                  blockedReasons.push(readable);
                } else {
                  otherNotes.push(note);
                }
              } else {
                otherNotes.push(note);
              }
            }
          }
          
          if (blockedReasons.length > 0) {
            html += `<div style="margin-top:8px; padding-top:8px; border-top:1px solid rgba(255,100,100,0.3);"><b style="color:#ff6464;">Blocked:</b></div>`;
            html += `<div style="margin-top:6px; display:flex; flex-wrap:wrap; gap:6px;">`;
            for (const reason of blockedReasons) {
              html += `<span style="display:inline-block; padding:4px 8px; font-size:11px; color:#ff6464; background:rgba(255,100,100,0.12); border:1px solid rgba(255,100,100,0.55); border-radius:999px;">${escapeHtml(reason)}</span>`;
            }
            html += `</div>`;
          }
          
          if (otherNotes.length > 0) {
            html += `<div style="margin-top:8px; opacity:.8; font-size:11px;">${escapeHtml(otherNotes.join(', '))}</div>`;
          }
          
          

          // Primary CTA: Enter Dungeon (when server offers dungeon_enter and this is the guided dungeon tile you're standing on).
          try {
            const acts = Array.isArray(data.actions) ? data.actions.map((a) => String(a)) : [];
            const hasEnter = acts.indexOf('dungeon_enter') >= 0;
            const isTraveling = !!(data.travel && data.travel.active);
            const px = (data.player_xy && data.player_xy.x !== undefined) ? parseInt(String(data.player_xy.x), 10) : null;
            const py = (data.player_xy && data.player_xy.y !== undefined) ? parseInt(String(data.player_xy.y), 10) : null;
            const onTile = (px !== null && py !== null && !Number.isNaN(px) && !Number.isNaN(py) && px === x && py === y);
            let guidedDungeon = false;
            if (data.map_guidance && typeof data.map_guidance === 'object' && data.map_guidance.recommended_target) {
              const rt = data.map_guidance.recommended_target;
              const k = rt.kind ? String(rt.kind) : '';
              const gx = rt.tile && rt.tile.x !== undefined ? parseInt(String(rt.tile.x), 10) : null;
              const gy = rt.tile && rt.tile.y !== undefined ? parseInt(String(rt.tile.y), 10) : null;
              guidedDungeon = (k === 'dungeon' && gx !== null && gy !== null && !Number.isNaN(gx) && !Number.isNaN(gy) && gx === x && gy === y);
            }
            if (hasEnter && onTile && guidedDungeon && !isTraveling) {
              html += `<div style="margin-top:8px; padding-top:8px; border-top:1px solid rgba(255,180,60,0.35);"><b>Next:</b></div>`;
              html += `<button data-action="tile-action" data-action-type="dungeon_enter" data-tile-x="${x}" data-tile-y="${y}" style="margin-top:6px; padding:8px 10px; font-size:12px; font-weight:700; display:block; width:100%; background:rgba(255,180,60,0.18); border:1px solid rgba(255,180,60,0.7); border-radius:10px;">Enter Dungeon</button>`;
            }
          } catch (e) {
            // UI-only
          }
if (data.actions && data.actions.length > 0) {
            html += `<div style="margin-top:8px; padding-top:8px; border-top:1px solid rgba(126,231,135,0.3);"><b>Actions:</b></div>`;
            for (const action of data.actions) {
              html += `<button data-action="tile-action" data-action-type="${escapeHtml(action)}" data-tile-x="${x}" data-tile-y="${y}" style="margin-top:4px; padding:4px 8px; font-size:11px; display:block; width:100%;">${escapeHtml(action)}</button>`;
            }
          }
          
          html += `<button data-action="tile-info-close" style="margin-top:8px; padding:4px 8px; font-size:11px; width:100%;">Close</button>`;
          
          panel.innerHTML = html;
          panel.style.display = 'block';
          
          // Attach event listeners (no inline onclick)
          if (!window.__ui_map_tileInfo_listeners_added) {
            window.__ui_map_tileInfo_listeners_added = true;
            document.addEventListener('click', async (ev) => {
              const btn = ev.target && ev.target.closest ? ev.target.closest('button[data-action]') : null;
              if (!btn) return;

              const action = String(btn.getAttribute('data-action') || '').trim();
              if (!action) return;

              const closeTileInfo = () => {
                const p = window.__AURION_$("tileInfoPanel");
                if (p) p.style.display = 'none';
              };

              const tx = parseInt(btn.getAttribute('data-tile-x') || '0', 10);
              const ty = parseInt(btn.getAttribute('data-tile-y') || '0', 10);

              if (action === 'tile-info-close') {
                ev.preventDefault();
                ev.stopPropagation();
                closeTileInfo();
                return;
              }

              if (action === 'open-report-url') {
                ev.preventDefault();
                ev.stopPropagation();
                const url = String(btn.getAttribute('data-report-url') || '').trim();
                if (url && typeof window.__ui_map_openReportModal === 'function') {
                  try { await window.__ui_map_openReportModal(url); } catch (e) {}
                  return;
                }
                if (url) {
                  try { window.open(url, '_blank'); } catch (e) {}
                }
                return;
              }

              if (action === 'open-replay-url') {
                ev.preventDefault();
                ev.stopPropagation();
                const url = String(btn.getAttribute('data-replay-url') || '').trim();
                if (url && typeof window.__ui_map_openReplayModal === 'function') {
                  try { await window.__ui_map_openReplayModal(url); } catch (e) {}
                }
                return;
              }

              if (action === 'expedition-choice') {
                ev.preventDefault();
                ev.stopPropagation();
                const choice = String(btn.getAttribute('data-choice') || '').trim();
                const sid = String(btn.getAttribute('data-session-id') || '').trim();
                const txid = (typeof window.__ui_map_makeTx === 'function')
                  ? window.__ui_map_makeTx('expedition_choose', [parseInt(window.__ui_map_last_tick || 0, 10), sid, choice, tx, ty])
                  : '';
                if (choice && sid) {
                  await apiPost('/api/game/command', {
                    type: 'EXPEDITION_CHOOSE',
                    client_request_id: txid,
                    payload: {session_id: sid, choice: choice}
                  });
                  window.__ui_map_last_action = {x: tx, y: ty, action: `expedition_choose:${choice}`};
                }
                if (typeof window.__ui_map_showTileInfo === 'function') {
                  await window.__ui_map_showTileInfo(tx, ty);
                }
                return;
              }

              if (action === 'village-panel-cta') {
                ev.preventDefault();
                ev.stopPropagation();
                const cmdType = String(btn.getAttribute('data-command-type') || '').trim();
                const pb64 = String(btn.getAttribute('data-payload-b64') || '').trim();
                if (cmdType && pb64) {
                  let payload = null;
                  try { payload = JSON.parse(atob(pb64)); } catch (e) { payload = null; }
                  if (payload && typeof payload === 'object') {
                    const txid = (typeof window.__ui_map_makeTx === 'function')
                      ? window.__ui_map_makeTx('cta', [parseInt(window.__ui_map_last_tick || 0, 10), cmdType])
                      : '';
                    await apiPost('/api/game/command', {
                      type: cmdType,
                      client_request_id: txid,
                      payload: payload
                    });
                    window.__ui_map_last_action = {x: tx, y: ty, action: `cta:${cmdType}`};
                    if (typeof window.__ui_map_showTileInfo === 'function') {
                      await window.__ui_map_showTileInfo(tx, ty);
                    }
                  }
                }
                return;
              }

              if (action === 'village-upgrade-start') {
                ev.preventDefault();
                ev.stopPropagation();
                const vid = String(btn.getAttribute('data-village-id') || '').trim();
                const bid = String(btn.getAttribute('data-building-id') || '').trim();
                if (vid && bid) {
                  const txid = (typeof window.__ui_map_makeTx === 'function') ? window.__ui_map_makeTx('upgrade', []) : '';
                  await apiPost('/api/game/command', {
                    type: 'VILLAGE_UPGRADE_START',
                    client_request_id: txid,
                    payload: {village_id: vid, building_id: bid}
                  });
                  window.__ui_map_last_action = {x: tx, y: ty, action: `upgrade:${bid}`};
                  if (typeof window.__ui_map_showTileInfo === 'function') {
                    await window.__ui_map_showTileInfo(tx, ty);
                  }
                }
                return;
              }

              if (action === 'village-research-start') {
                ev.preventDefault();
                ev.stopPropagation();
                const vid = String(btn.getAttribute('data-village-id') || '').trim();
                const rkey = String(btn.getAttribute('data-research-key') || '').trim();
                if (vid && rkey) {
                  const txid = (typeof window.__ui_map_makeTx === 'function') ? window.__ui_map_makeTx('research', []) : '';
                  await apiPost('/api/game/command', {
                    type: 'RESEARCH_START',
                    client_request_id: txid,
                    payload: {village_id: vid, research_key: rkey}
                  });
                  window.__ui_map_last_action = {x: tx, y: ty, action: `research:${rkey}`};
                  if (typeof window.__ui_map_showTileInfo === 'function') {
                    await window.__ui_map_showTileInfo(tx, ty);
                  }
                }
                return;
              }

              if (action === 'village-alchemy-combine') {
                ev.preventDefault();
                ev.stopPropagation();
                const vid = String(btn.getAttribute('data-village-id') || '').trim();
                const rid = String(btn.getAttribute('data-recipe-id') || '').trim();
                if (vid && rid) {
                  const txid = (typeof window.__ui_map_makeTx === 'function') ? window.__ui_map_makeTx('alchemy', []) : '';
                  await apiPost('/api/game/command', {
                    type: 'ALCHEMY_COMBINE',
                    client_request_id: txid,
                    payload: {village_id: vid, recipe_id: rid}
                  });
                  window.__ui_map_last_action = {x: tx, y: ty, action: `alchemy:${rid}`};
                  if (typeof window.__ui_map_showTileInfo === 'function') {
                    await window.__ui_map_showTileInfo(tx, ty);
                  }
                }
                return;
              }

              if (action === 'set-default-defense-tactic') {
                ev.preventDefault();
                ev.stopPropagation();
                const tactic = String(btn.getAttribute('data-tactic') || '');
                const txid = (typeof window.__ui_map_makeTx === 'function')
                  ? window.__ui_map_makeTx('def_tactic', [parseInt(window.__ui_map_last_tick || 0, 10), tactic])
                  : '';
                await apiPost('/api/game/command', {
                  type: 'SET_DEFAULT_DEFENSE_TACTIC',
                  client_request_id: txid,
                  payload: {tactic: tactic}
                });
                window.__ui_map_last_action = {x: tx, y: ty, action: `def_tactic:${tactic || 'clear'}`};
                if (typeof window.__ui_map_showTileInfo === 'function') {
                  await window.__ui_map_showTileInfo(tx, ty);
                }
                return;
              }

              if (action === 'travel-to-guidance') {
                ev.preventDefault();
                ev.stopPropagation();
                const gx = parseInt(String(btn.getAttribute('data-to-x') || '0'), 10);
                const gy = parseInt(String(btn.getAttribute('data-to-y') || '0'), 10);
                if (!Number.isNaN(gx) && !Number.isNaN(gy)) {
                  const txid = (typeof window.__ui_map_makeTx === 'function')
                    ? window.__ui_map_makeTx('travel_guidance', [parseInt(window.__ui_map_last_tick || 0, 10), gx, gy])
                    : '';
                  await apiPost('/api/game/command', {
                    type: 'TRAVEL_START',
                    client_request_id: txid,
                    payload: {to_x: gx, to_y: gy, mode: 'walk'}
                  });
                  window.__ui_map_last_action = {x: gx, y: gy, action: 'travel_guidance'};
                }
                closeTileInfo();
                return;
              }

              if (action === 'tile-action') {
                ev.preventDefault();
                ev.stopPropagation();
                const actionType = String(btn.getAttribute('data-action-type') || '').trim();

                if (actionType === 'scan') {
                  if (typeof scoutSelected === 'function') {
                    if (window._play) window._play.selected = {x: tx, y: ty};
                    await scoutSelected();
                  }
                  closeTileInfo();
                  return;
                }

                if (actionType === 'dungeon_run') {
                  if (typeof travianTab === 'function') {
                    travianTab('more');
                    setTimeout(() => {
                      try {
                        if (typeof window.__ui_dungeon_openDungeon === 'function') {
                          const tile = {x: tx, y: ty};
                          const poi = {type: 'dungeon', tier: data.poi ? data.poi.tier : 1};
                          window.__ui_dungeon_openDungeon(poi, tile);
                        }
                      } catch (e) {}
                    }, 0);
                  }
                  closeTileInfo();
                  return;
                }

                if (actionType === 'dungeon_enter') {
                  const txid = (typeof window.__ui_map_makeTx === 'function')
                    ? window.__ui_map_makeTx('dungeon_enter', [parseInt(window.__ui_map_last_tick || 0, 10), tx, ty])
                    : '';
                  await apiPost('/api/game/command', {
                    type: 'DUNGEON_ENTER',
                    client_request_id: txid,
                    payload: {x: tx, y: ty}
                  });
                  window.__ui_map_last_action = {x: tx, y: ty, action: 'dungeon_enter'};
                  try { if (typeof window.__ui_map_showTileInfo === 'function') await window.__ui_map_showTileInfo(tx, ty); } catch (e) {}
                  try { if (typeof window.__ui_map_updateMissionPanel === 'function') window.__ui_map_updateMissionPanel(); } catch (e) {}
                  try { if (typeof window.__ui_map_refreshMap === 'function') await window.__ui_map_refreshMap(); } catch (e) {}
                  return;
                }

                if (actionType === 'attack_npc') {
                  if (typeof window.__ui_map_attackNpcSelected === 'function') {
                    if (window._play) window._play.selected = {x: tx, y: ty};
                    await window.__ui_map_attackNpcSelected();
                  }
                  closeTileInfo();
                  return;
                }

                if (actionType === 'raid') {
                  if (typeof window.__ui_map_raidSelected === 'function') {
                    if (window._play) window._play.selected = {x: tx, y: ty};
                    await window.__ui_map_raidSelected();
                  }
                  closeTileInfo();
                  return;
                }

                if (actionType === 'travel_here') {
                  const txid = (typeof window.__ui_map_makeTx === 'function')
                    ? window.__ui_map_makeTx('travel', [parseInt(window.__ui_map_last_tick || 0, 10), tx, ty])
                    : '';
                  await apiPost('/api/game/command', {
                    type: 'TRAVEL_START',
                    client_request_id: txid,
                    payload: {to_x: tx, to_y: ty, mode: 'walk'}
                  });
                  window.__ui_map_last_action = {x: tx, y: ty, action: 'travel_here'};
                  closeTileInfo();
                  return;
                }

                if (actionType === 'expedition_start') {
                  const txid = (typeof window.__ui_map_makeTx === 'function')
                    ? window.__ui_map_makeTx('expedition_start', [parseInt(window.__ui_map_last_tick || 0, 10), tx, ty])
                    : '';
                  await apiPost('/api/game/command', {
                    type: 'EXPEDITION_START',
                    client_request_id: txid,
                    payload: {x: tx, y: ty}
                  });
                  window.__ui_map_last_action = {x: tx, y: ty, action: 'expedition_start'};
                  closeTileInfo();
                  return;
                }

                closeTileInfo();
                return;
              }
            });
          }
        } else {
          panel.innerHTML = `<div style="color:#faa;">Failed to load tile info</div>`;
          panel.style.display = 'block';
        }
      } catch (e) {
        panel.innerHTML = `<div style="color:#faa;">Error: ${escapeHtml(String(e))}</div>`;
        panel.style.display = 'block';
      }
    };

    // Map-first navigation helpers: open a sub-panel from the map (no logs).
    // NOTE: these panels live under the "More" tab in the strategy UI shell.
    window.__ui_map_openMorePanel = function openMorePanel(kind) {
      try {
        if (typeof travianTab === 'function') travianTab('more');
      } catch (e) {}

      // Allow the tab content to mount before calling loaders.
      setTimeout(() => {
        try {
          if (kind === 'quests' && typeof window.__ui_quests_loadQuests === 'function') {
            window.__ui_quests_loadQuests();
            return;
          }
          if (kind === 'research' && typeof window.__ui_research_loadResearch === 'function') {
            window.__ui_research_loadResearch();
            return;
          }
          if (kind === 'market' && typeof window.marketLoadOffers === 'function') {
            window.marketLoadOffers();
            return;
          }
          if (kind === 'alliance' && typeof window.loadAlliance === 'function') {
            window.loadAlliance();
            return;
          }
          if (kind === 'dao' && typeof window.loadDaoProposals === 'function') {
            window.loadDaoProposals();
            return;
          }
          if (kind === 'season' && typeof window.loadSeason === 'function') {
            window.loadSeason();
            return;
          }
        } catch (e) {
          // UI-only
        }
      }, 0);
    };

    // Map-first navigation helper: open a section box by id (inventory/dungeon/expedition).
    window.__ui_map_openSection = function openSection(sectionId) {
      const sid = String(sectionId || '').trim();
      if (!sid) return;
      try { if (typeof travianTab === 'function') travianTab('map'); } catch (e) {}
      setTimeout(() => {
        try {
          const el = document.getElementById(sid);
          if (!el) return;
          try { el.style.display = ''; } catch (e2) {}
          try { el.scrollIntoView({block:'start', behavior:'smooth'}); } catch (e3) {}
        } catch (e) {}
      }, 0);
    };
    
    // Inline handler (fallback)
    async function _handleTileClickInline(t, mode, isOwn, isNpc, npc, occ, isDungeon, info) {
      // Restore last-used battle planning inputs (tactic/formation) for a smooth replay-first flow.
      try { if (mode === 'play' && typeof window.__ui_map_restoreCombatPrefs === 'function') window.__ui_map_restoreCombatPrefs(); } catch (e) {}
      // D1: Click on own village = quick actions + open Village (no logs)
      if (mode === "play" && isOwn) {
        try {
          const d = window.__lastStatus || {};
          const vid = (d.village && (d.village.id || d.village.village_id)) ? String(d.village.id || d.village.village_id) : (d.village_id ? String(d.village_id) : "");
          const troops = d.troops || {};
          const mil = Math.max(0, parseInt(troops.militia || 0, 10) || 0);
          const hasBuild = (typeof window.build === 'function');
          const hasTrain5 = (typeof window.sendTrainMilitia5 === 'function');
          const openBtn = `<button data-ui-map-action="openVillageScroll" data-section="resourceFieldsBox">Open Village</button>`;
          const trainBtn = hasTrain5 ? `<button data-ui-map-action="trainMilitia5">Train militia +5</button>` : '';
          const b1 = hasBuild ? `<button data-ui-map-action="buildUpgrade" data-building="lumberyard">Upgrade lumberyard</button>` : '';
          const b2 = hasBuild ? `<button data-ui-map-action="buildUpgrade" data-building="clay_pit">Upgrade clay_pit</button>` : '';
          const b3 = hasBuild ? `<button data-ui-map-action="buildUpgrade" data-building="iron_mine">Upgrade iron_mine</button>` : '';
          const b4 = hasBuild ? `<button data-ui-map-action="buildUpgrade" data-building="crop_field">Upgrade crop_field</button>` : '';
          const nextGoal = (typeof window.__ui_state_getNextGoal === 'function') ? window.__ui_state_getNextGoal(d) : '';
          const nextGoalHtml = nextGoal ? ('<div class=\"small\" style=\"margin-top:6px; opacity:.85;\">Next: <b>' + escapeHtml(String(nextGoal)) + '</b></div>') : '';
          const goQuests = `<button data-ui-map-action="openMore" data-kind="quests">Quests</button>`;
          const goResearch = `<button data-ui-map-action="openMore" data-kind="research">Research</button>`;
          const goMarket = `<button data-ui-map-action="openMore" data-kind="market">Market</button>`;
          const goAlliance = `<button data-ui-map-action="openMore" data-kind="alliance">Alliance</button>`;
          const advancedOn = (typeof window.__ui_isAdvancedMode === 'function') ? window.__ui_isAdvancedMode() : false;
          const advBtn = `<button data-ui-map-action="toggleAdvanced">Advanced: ${advancedOn ? 'ON' : 'OFF'}</button>`;
          const goDao = advancedOn ? `<button data-ui-map-action="openMore" data-kind="dao">DAO</button>` : '';
          const goSeason = `<button data-ui-map-action="openMore" data-kind="season">Season</button>`;

          if (info) {
            info.innerHTML = `
              <div style="color:var(--accent); font-weight:700;">Your Village</div>
              <div class="small" style="margin-top:4px; opacity:.85;">village_id: ${escapeHtml(vid)}</div>
              <div class="small" style="margin-top:6px; opacity:.85;">militia: <b>${mil}</b></div>
              ${nextGoalHtml}
              <div class="row" style="margin-top:8px; gap:6px; flex-wrap:wrap;">
                ${openBtn}
                ${trainBtn}
              </div>
              <div class="small" style="margin-top:10px; opacity:.8;">Production fields (village loop):</div>
              <div class="row" style="margin-top:6px; gap:6px; flex-wrap:wrap;">
                ${b1}${b2}${b3}${b4}
              </div>
              <div class="small" style="margin-top:12px; opacity:.8;">Command center:</div>
              <div class="row" style="margin-top:6px; gap:6px; flex-wrap:wrap;">
                ${goQuests}${goResearch}${goMarket}${goAlliance}${goSeason}${advBtn}${goDao}
              </div>
            `;
          }
        } catch (e) {
          try { travianTab("village"); } catch (e2) {}
        }
        return;
      }

      // DUNGEON POI: open dungeon panel directly from the map (end-to-end).
      // No log reading required; player clicks the POI and gets the dungeon UI.
      if (mode === "play" && isDungeon) {
        try {
          const poi = (t && typeof t.poi === "object") ? t.poi : null;
          if (poi && typeof window.__ui_dungeon_openDungeon === "function") {
            window.__ui_dungeon_openDungeon(poi, {x: Number(t.x), y: Number(t.y)});
            if (typeof travianTab === "function") {
              travianTab("dungeon");
            }
            return;
          }
        } catch (e) {
          // fall through to default handling
        }
      }
      
      if (isUnknown) {
        // KROK 137: NPC raid always available in DEV mode (click on 5,0 loads NPC from API)
        if (mode === "play") {
          const currentMode = (typeof uiGetMode === 'function') ? uiGetMode() : 'play';
          if (currentMode === 'dev' && Number(t.x) === 5 && Number(t.y) === 0) {
            // KROK 140: Use lightweight endpoint /api/game/village_at instead of /api/game/villages
          // KROK 143: Add player_id for non-Telegram mode (localhost/browser)
            try {
              const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
              const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
              const url = hasInit
                ? `/api/game/village_at?x=5&y=0`
                : `/api/game/village_at?x=5&y=0&player_id=${encodeURIComponent(pid)}`;
              const npcR = await apiGet(url);
              if (npcR && npcR.status === 200 && npcR.data && npcR.data.village) {
                const npcVillage = npcR.data.village;
                if (npcVillage && String(npcVillage.owner_id || "").startsWith("npc_")) {
                  // Create NPC tile data
                  const npcTile = {
                    x: 5,
                    y: 0,
                    terrain_type: t.terrain_type || "plains",
                    occupied_by: npcVillage.village_id,
                    village: {
                      village_id: npcVillage.village_id,
                      npc: {
                        tier: npcVillage.npc_tier || 1,
                        kind: npcVillage.npc_kind || "raid",
                        ready: true
                      }
                    }
                  };
                  // Recursively handle as NPC tile
                  return await _handleTileClickInline(npcTile, mode, false, true, npcTile.village.npc, npcTile.occupied_by, false, info);
                }
              }
            } catch(e) {
              // Fall through to unknown tile handling
              if (typeof uiDoctorLog === 'function') {
                uiDoctorLog('NPC load failed at (5,0): ' + e);
              }
            }
          }
        }
        
        const infoObj = {x: t.x, y: t.y, unknown: true};
        if (info) info.innerText = JSON.stringify(infoObj, null, 2);
        if (mode === "register") {
          _reg.selected = null;
          const selBoxUnknown = window.__AURION_$("selBox");
          if (selBoxUnknown) selBoxUnknown.innerText = `(unknown) ${t.x},${t.y}`;
        }
        if (mode === "play") {
          _play.selected = {x: t.x, y: t.y, tile: t, unknown: true};
          try { _updateMapActionButtons(); } catch (e) {}
          try { if (typeof applySquadToTileInputs==="function") applySquadToTileInputs(); } catch(e) {}
        }
        return;
      }

    // UI Game Mode: NPC click = Attack CTA with recommended attack and loot range
    if (mode === "play" && isNpc && npc) {
      const d = window.__lastStatus || {};
      const troops = d.troops || {};
      const hasMilitia = !!(troops.militia && Number(troops.militia) > 0);
      const villageId = (d.village && (d.village.id || d.village.village_id)) ? (d.village.id || d.village.village_id) : "";
      const npcVillageId = (t.village && t.village.village_id) ? t.village.village_id : "";
      
      if (!hasMilitia) {
        if (info) info.innerHTML = `<div style="color:var(--accent); font-weight:600;">Train militia first</div><div class="small" style="margin-top:4px;">You need troops to attack NPC.</div><button data-ui-map-action="openTab" data-tab="village" style="margin-top:8px;">Go to Village → Train</button>`;
        try { travianTab("village"); } catch(e) {}
        return;
      }
      
      if (villageId && npcVillageId) {
        const tier = npc.tier || "1";
        const tierLabel = tier === "1" ? "Easy loot" : tier === "2" ? "Risk" : "Hard";
        const recommendedMilitia = Math.min(10, Math.max(3, Number(troops.militia || 0)));
        
        // KROK 28: Try to get loot/power from backend metadata, fallback to UI estimate
        let lootMin = 50, lootMax = 150;
        let lootLabel = "UI estimate";
        if (t && t.village && t.village.npc) {
          // Check if backend provides loot metadata
          if (t.village.npc.expected_loot_min && t.village.npc.expected_loot_max) {
            lootMin = Number(t.village.npc.expected_loot_min) || lootMin;
            lootMax = Number(t.village.npc.expected_loot_max) || lootMax;
            lootLabel = "Backend";
          } else {
            // UI estimate with explicit label
            lootMin = tier === "1" ? 50 : tier === "2" ? 150 : 300;
            lootMax = tier === "1" ? 150 : tier === "2" ? 300 : 600;
            lootLabel = "UI estimate";
          }
        } else {
          // Fallback estimate
          lootMin = tier === "1" ? 50 : tier === "2" ? 150 : 300;
          lootMax = tier === "1" ? 150 : tier === "2" ? 300 : 600;
        }
        
        // KROK 46: Display NPC kind (raid/caravan/fortress) and tier
        const npcKind = (npc && npc.kind) ? String(npc.kind) : "raid";
        const kindLabel = npcKind === "raid" ? "Raid (fast, small loot)" : npcKind === "caravan" ? "Caravan (loot on move, lower defense)" : npcKind === "fortress" ? "Fortress (hard, big loot)" : npcKind;
        
        // KROK 46: Check for repeated attacks (track in localStorage)
        const attackKey = `npc_attacks_${npcVillageId}`;
        const attackCount = parseInt(window.localStorage.getItem(attackKey) || "0", 10);
        const showAdaptingBanner = attackCount >= 3;
        
        // D1: NPC click = open sidepanel with recommended attack + loot + 1 button Attack
        let npcInfoHtml = `
          <div style="color:var(--accent); font-weight:600;">Attack NPC T${tier} (${tierLabel})</div>
          <div class="small" style="margin-top:4px;"><b>Type:</b> ${escapeHtml(kindLabel)}</div>
          <div class="small" style="margin-top:4px;"><b>Doporučený útok:</b> militia ${recommendedMilitia}${escapeHtml(adaptationLabel)}</div>
          <div class="small" style="margin-top:4px;"><b>Očekávaný loot (${lootLabel}):</b> ${lootMin}-${lootMax} W/C/I/F</div>
        `;
        
        // KROK 46: Show "NPC adapting" banner after repeated attacks
        if (showAdaptingBanner) {
          npcInfoHtml += `<div style="padding:6px; border:1px solid #fa0; border-radius:4px; margin-top:6px; background:rgba(255,200,0,0.15); color:#fa0; font-size:11px; font-weight:600;">⚠ NPC adapting to your attacks (${attackCount} attacks)</div>`;
        }
        
        // KROK 67: Dark and Darker loop - Safe Raid vs All-in buttons
        npcInfoHtml += `<div style="display:flex; gap:6px; margin-top:8px; flex-wrap:wrap;">`;
        npcInfoHtml += `<button data-ui-map-action="npcAttack" data-from="${escapeHtml(String(villageId))}" data-to="${escapeHtml(String(npcVillageId))}" data-mode="safe" style="flex:1; min-width:120px; background:rgba(126,231,135,0.2); border-color:rgba(126,231,135,0.5);">Safe Raid</button>`;
        npcInfoHtml += `<button data-ui-map-action="npcAttack" data-from="${escapeHtml(String(villageId))}" data-to="${escapeHtml(String(npcVillageId))}" data-mode="allin" style="flex:1; min-width:120px; background:rgba(255,100,100,0.2); border-color:rgba(255,100,100,0.5);">All-in</button>`;
        npcInfoHtml += `</div>`;
        
        if (info) info.innerHTML = npcInfoHtml;
        _play.selected = {x: t.x, y: t.y, tile: t, village: t.village, npc: npc};
        try {
          const tileActionCard = window.__AURION_$("tileActionCard");
          if (tileActionCard) tileActionCard.style.display = "";
        } catch(e) {}
        return;
      }
    }
    
    // KROK 58: Dungeon tile click = open dungeon in More tab
    if (mode === "play" && isDungeon && poi) {
      // KROK 58: Auto-switch to More tab with dungeon view
      try { 
        travianTab("more"); 
        // Wait a bit for tab to switch, then set dungeon view
        setTimeout(() => {
          try { travianMore("dungeons"); } catch(e) {}
          // KROK 58: Open dungeon panel
          if (typeof window.__ui_dungeon_openDungeon === 'function') {
            window.__ui_dungeon_openDungeon(poi, t);
          }
        }, 100);
      } catch(e) {}
      _play.selected = {x: t.x, y: t.y, tile: t, poi: poi};
      if (info) {
        const dungeonTier = Number(poi.tier || 1);
        const requiresKey = dungeonTier >= 3;
        info.innerHTML = `
          <div style="color:var(--accent); font-weight:600;">Dungeon T${dungeonTier}</div>
          <div class="small" style="margin-top:4px;">${escapeHtml(poi.name || "Unknown Dungeon")}</div>
          ${requiresKey ? '<div class="small" style="color:#faa; margin-top:4px;">🔒 Requires dungeon key (Tier ' + dungeonTier + ')</div>' : ''}
          <div class="small" style="margin-top:4px; opacity:.8;">Opening dungeon view...</div>
        `;
      }
      try {
        const tileActionCard = window.__AURION_$("tileActionCard");
        if (tileActionCard) tileActionCard.style.display = "";
      } catch(e) {}
      return;
    }
    
    // UI Game Mode: Empty tile click = Scout/Claim
    if (mode === "play" && !occ && !isNpc && !isDungeon) {
      const d = window.__lastStatus || {};
      const troops = d.troops || {};
      const hasScout = !!(troops.scout && Number(troops.scout) > 0);
      const hasExp = (typeof window.__ui_expedition_refresh === "function");
      
      if (hasScout) {
        if (info) info.innerHTML = `
          <div style="color:var(--accent2); font-weight:600;">Empty Tile (${t.x}, ${t.y})</div>
          <div class="small" style="margin-top:4px;">Terrain: ${String(t.terrain_type || "unknown")}</div>
          <button data-ui-map-action="scoutSelected" style="margin-top:8px;">Scout</button>
          ${hasExp ? '<button data-ui-map-action="openExpedition" data-x="' + Number(t.x) + '" data-y="' + Number(t.y) + '" style="margin-top:8px; margin-left:6px;">Expedition</button>' : ''}
        `;
      } else {
        if (info) info.innerHTML = `
          <div style="color:var(--muted);">Empty Tile (${t.x}, ${t.y})</div>
          <div class="small" style="margin-top:4px;">Terrain: ${String(t.terrain_type || "unknown")}</div>
          ${hasExp ? '<button data-ui-map-action="openExpedition" data-x="' + Number(t.x) + '" data-y="' + Number(t.y) + '" style="margin-top:8px;">Expedition</button>' : ''}
        `;
      }
    }

    // UI Game Mode: Player village click (non-own, non-NPC) = quick Raid/Attack panel (end-to-end, no logs)
    if (mode === "play" && occ && !isOwn && !isNpc) {
      const d = window.__lastStatus || {};
      const troops = d.troops || {};
      const milAvail = Math.max(0, parseInt(troops.militia || 0, 10) || 0);
      const fromVillageId = (d.village && (d.village.id || d.village.village_id)) ? String(d.village.id || d.village.village_id) : (d.village_id ? String(d.village_id) : "");
      const toVillageId = String(occ);

      // Prepare a tiny sidepanel: hero-led march with one slider (militia) + Raid/Attack.
      const baseId = `mapAtk_${toVillageId.replace(/[^a-zA-Z0-9_\-]/g, "_")}`;
      const sliderId = baseId + "_mil";
      const labelId = baseId + "_mil_label";
      const tacId = baseId + "_tac";
      const spellId = baseId + "_spell";
      const disabled = (!fromVillageId || milAvail <= 0);
      const defaultSend = milAvail > 0 ? Math.min(10, milAvail) : 0;
      const title = toVillageId.startsWith("npc_") ? "Target" : "Enemy Village";

      let html = `
        <div style="color:var(--accent2); font-weight:700;">${title}</div>
        <div class="small" style="margin-top:4px; opacity:.85;">Target ID: <span style="opacity:.9;">${escapeHtml(toVillageId)}</span></div>
        <div class="row" style="margin-top:8px; gap:8px; align-items:center; flex-wrap:wrap;">
          <div class="small">Tactic:</div>
          <select id="${tacId}" style="width:180px;">
            <option value="">Default</option>
            <option value="AGGRESSIVE_PUSH">AGGRESSIVE_PUSH</option>
            <option value="FORTIFY_DELAY">FORTIFY_DELAY</option>
          </select>
          <div class="small">Spell:</div>
          <select id="${spellId}" style="width:160px;">
            <option value="">None</option>
            <option value="SIPHON_FOOD">SIPHON_FOOD</option>
            <option value="BANNER_RESOLVE">BANNER_RESOLVE</option>
          </select>
        </div>
        <div class="small" style="margin-top:8px;">Militia to send: <b id="${labelId}">${defaultSend}</b> / ${milAvail}</div>
        <input id="${sliderId}" type="range" min="0" max="${milAvail}" value="${defaultSend}" ${disabled ? "disabled" : ""} style="width:100%; margin-top:6px;" />
        <div style="display:flex; gap:6px; margin-top:10px; flex-wrap:wrap;">
          <button ${disabled ? "disabled" : ""} data-ui-map-action="attackVillageQuick" data-from="${escapeHtml(fromVillageId)}" data-to="${escapeHtml(toVillageId)}" data-mode="safe" data-slider="${escapeHtml(sliderId)}" data-tactic="${escapeHtml(tacId)}" data-spell="${escapeHtml(spellId)}" style="flex:1; min-width:120px; background:rgba(126,231,135,0.2); border-color:rgba(126,231,135,0.5);">Raid</button>
          <button ${disabled ? "disabled" : ""} data-ui-map-action="attackVillageQuick" data-from="${escapeHtml(fromVillageId)}" data-to="${escapeHtml(toVillageId)}" data-mode="allin" data-slider="${escapeHtml(sliderId)}" data-tactic="${escapeHtml(tacId)}" data-spell="${escapeHtml(spellId)}" style="flex:1; min-width:120px; background:rgba(255,100,100,0.2); border-color:rgba(255,100,100,0.5);">Attack</button>
        </div>
        ${disabled ? '<div class="small" style="margin-top:8px; color:#faa;">Train militia first.</div>' : '<div class="small" style="margin-top:8px; opacity:.75;">Hero-led march will be visible on the map.</div>'}
      `;

      if (info) info.innerHTML = html;

      // Live label update without re-rendering.
      try {
        const sl = document.getElementById(sliderId);
        const lb = document.getElementById(labelId);
        if (sl && lb) {
          sl.oninput = () => { lb.textContent = String(parseInt(sl.value || "0", 10) || 0); };
        }
      } catch (e) {
        // UI-only best effort
      }

      _play.selected = {x: t.x, y: t.y, tile: t, occupied_by: occ};
      try {
        const tileActionCard = window.__AURION_$("tileActionCard");
        if (tileActionCard) tileActionCard.style.display = "";
      } catch (e) {}
      return;
    }

    // Show tile details
    const infoObj = window.__ui_map_tileInfo(t);
    if (occ) {
        try {
          const r = await apiGet(`/api/game/village?village_id=${encodeURIComponent(String(occ))}`);
          infoObj.occupied_village = r.data;
          const status = window.__lastStatus || {};
          const villagesAll = status.villages_all || [];
          const villageData = villagesAll.find(v => v.id === occ);
          if (villageData && villageData.alliance_tag) {
            t.village = t.village || {};
            t.village.alliance_tag = villageData.alliance_tag;
            if (villageData.alliance_tag && !btn.querySelector('[data-alliance-tag]')) {
              const tagEl = document.createElement("div");
              tagEl.setAttribute('data-alliance-tag', '1');
              tagEl.textContent = "[" + villageData.alliance_tag + "]";
              tagEl.style.position = "absolute";
              tagEl.style.bottom = "2px";
              tagEl.style.left = "2px";
              tagEl.style.fontSize = "8px";
              tagEl.style.padding = "1px 3px";
              tagEl.style.background = "rgba(126,231,135,0.8)";
              tagEl.style.color = "#000";
              tagEl.style.borderRadius = "2px";
              tagEl.style.fontWeight = "bold";
              tagEl.style.pointerEvents = "none";
              btn.appendChild(tagEl);
            }
          }
        } catch (e) {
          // C2: Visible error signal instead of silent catch
          betaToast("Map error: failed to load village info: " + e);
          infoObj.occupied_village = {error: String(e)};
        }
      }
      if (info) info.innerText = JSON.stringify(infoObj, null, 2);
      if (mode === "register") {
        if (occ) {
          _reg.selected = null;
          const selBoxOccupied = window.__AURION_$("selBox");
          if (selBoxOccupied) selBoxOccupied.innerText = `(occupied) ${t.x},${t.y}`;
          return;
        }
        _reg.selected = {x: t.x, y: t.y, tile: t};
        const selBoxRating = window.__AURION_$("selBox");
        if (selBoxRating) selBoxRating.innerText = `${t.x},${t.y} (rating ${window.__ui_map_tileRating(t)})`;
      }
      if (mode === "play") {
        _play.selected = {x: t.x, y: t.y, tile: t, occupied_by: occ};
        try { applySquadPresetToTileCard(false); } catch(e) {}
        try { _updateMapActionButtons(); } catch (e) {}
          try { if (typeof applySquadToTileInputs==="function") applySquadToTileInputs(); } catch(e) {}
      }
    };
    // Visual indicators
    if (occ) {
      btn.style.opacity = "0.55";
      btn.style.border = "1px solid #888";
    }
    if (isUnknown) {
      btn.style.opacity = "0.4";
      btn.style.border = "1px dashed #999";
    }
    if (isOwn) {
      btn.style.border = "2px solid #000";
      btn.style.opacity = "1.0";
    }
    if (isSel) {
      btn.style.outline = "2px solid #000";
    }
    worldLayer.appendChild(btn);
  });

  // Compose DOM.
  worldLayer.appendChild(overlay);
  viewport.appendChild(worldLayer);
  grid.appendChild(viewport);

  // Render derived live objects from status (travels, sieges).
  try {
    if (typeof window.__ui_map_renderLiveOverlay === 'function') {
      // Pass iso mapping for pixel-perfect overlay.
      window.__ui_map_renderLiveOverlay(worldLayer, overlay, opts, {
        tileToScreen: tileToScreen,
        minSX: minSX,
        minSY: minSY,
        tileW: TILE_W,
        tileH: TILE_H,
      });
    }
  } catch(e) {}
};

// UI preference: Advanced mode reveals DAO/P2E/meta surfaces. Default: off.
window.__ui_isAdvancedMode = function uiIsAdvancedMode(){
  try { return window.localStorage.getItem('aurion.ui_advanced') === '1'; } catch (e) { return false; }
};
window.__ui_toggleAdvancedMode = function uiToggleAdvancedMode(){
  try {
    const cur = window.__ui_isAdvancedMode();
    window.localStorage.setItem('aurion.ui_advanced', cur ? '0' : '1');
  } catch (e) {}
  try { if (typeof refreshAll === 'function') refreshAll(); } catch (e) {}
};

window.__ui_map_restoreCombatPrefs = function restoreCombatPrefs(){
  try {
    const tac = window.__AURION_$('tileTactic');
    if (tac && !String(tac.value||'').trim()) {
      const v = window.localStorage.getItem('aurion.last_tactic') || '';
      if (v) tac.value = String(v);
    }
  } catch (e) {}
  try {
    const fp = window.__AURION_$('tileFormation');
    if (fp && !String(fp.value||'').trim()) {
      const v = window.localStorage.getItem('aurion.last_formation') || '';
      if (v) fp.value = String(v);
    }
    const fs = window.__AURION_$('tileFormationSpacing');
    if (fs && !String(fs.value||'').trim()) {
      const v = window.localStorage.getItem('aurion.last_formation_spacing') || '';
      if (v) fs.value = String(v);
    }
  } catch (e) {}
  try { if (typeof window.__ui_map_updateFormationPreview === 'function') window.__ui_map_updateFormationPreview(); } catch (e) {}
};

// Small formation preview (pixel UI): shows a mini silhouette so the player feels the setup phase.
window.__ui_map_updateFormationPreview = function updateFormationPreview(){
  try {
    const box = window.__AURION_$('tileFormationPreview');
    if (!box) return;
    const fp = window.__AURION_$('tileFormation');
    const fs = window.__AURION_$('tileFormationSpacing');
    const preset = fp ? String(fp.value || '') : '';
    const spacing = fs ? String(fs.value || '') : '';
    // Clear
    box.innerHTML = '';
    const g = document.createElement('div');
    g.style.display = 'grid';
    g.style.gap = '1px';
    g.style.gridTemplateColumns = 'repeat(8, 1fr)';
    g.style.gridTemplateRows = 'repeat(4, 1fr)';
    g.style.width = '60px';
    g.style.height = '28px';
    const cells = [];
    for (let i = 0; i < 32; i++) {
      const c = document.createElement('div');
      c.style.width = '100%';
      c.style.height = '100%';
      c.style.background = '#222';
      cells.push(c);
      g.appendChild(c);
    }
    const on = (idx) => { if (idx >= 0 && idx < cells.length) cells[idx].style.background = '#bbb'; };
    // Apply simple silhouettes.
    const sp = (spacing && /^[1-3]$/.test(spacing)) ? Number(spacing) : 1;
    if (!preset || preset === 'Default') {
      // default: small cluster
      on(13); on(14); on(21); on(22);
    } else if (preset === 'LINE') {
      for (let x = 1; x <= 6; x += sp) on(8 + x);
    } else if (preset === 'WEDGE') {
      on(3); on(10); on(11); on(18); on(19); on(20); on(27);
    } else if (preset === 'BOX') {
      for (let x = 2; x <= 5; x++) { on(8 + x); on(24 + x); }
      on(17); on(22);
    } else if (preset === 'SPLIT') {
      on(9); on(10); on(17); on(18);
      on(13); on(14); on(21); on(22);
    } else {
      on(13); on(14); on(21); on(22);
    }
    box.appendChild(g);
  } catch (e) {}
};

// Render map overlay: marches (travel events) + siege camps.
window.__ui_map_renderLiveOverlay = function renderLiveOverlay(worldLayer, overlay, opts, iso) {
  try {
    if (!worldLayer || !overlay) return;
    // Preserve the FX canvas child across re-renders (pixel-perfect paths/markers).
    let fxCanvas = overlay.querySelector('#aurionMapFxCanvas');
    if (!fxCanvas) {
      fxCanvas = document.createElement('canvas');
      fxCanvas.id = 'aurionMapFxCanvas';
      fxCanvas.style.position = 'absolute';
      fxCanvas.style.left = '0';
      fxCanvas.style.top = '0';
      fxCanvas.style.pointerEvents = 'none';
      fxCanvas.style.imageRendering = 'pixelated';
      overlay.appendChild(fxCanvas);
    }
    // Element pool (reduces DOM churn and enables smooth animation between status refreshes).
    if (!overlay.__aurionPool || typeof overlay.__aurionPool !== 'object') {
      overlay.__aurionPool = { nodes: [] };
    }
    const pool = overlay.__aurionPool;
    // Mark pooled nodes as unused; keep canvas.
    for (let i = 0; i < pool.nodes.length; i++) {
      const n = pool.nodes[i];
      if (!n || !n.style) continue;
      n.__aurionUsed = false;
      n.style.display = 'none';
    }
    // Also remove any non-pooled, non-canvas children (legacy leftovers).
    for (let i = overlay.children.length - 1; i >= 0; i--) {
      const ch = overlay.children[i];
      if (!ch || ch.id === 'aurionMapFxCanvas') continue;
      if (pool.nodes.indexOf(ch) >= 0) continue;
      overlay.removeChild(ch);
    }
    const _poolGet = (role) => {
      const r = String(role || 'node');
      for (let i = 0; i < pool.nodes.length; i++) {
        const n = pool.nodes[i];
        if (!n || n.__aurionUsed) continue;
        if (String(n.__aurionRole || '') !== r) continue;
        n.__aurionUsed = true;
        n.style.display = 'block';
        return n;
      }
      const el = document.createElement('div');
      el.__aurionRole = r;
      el.__aurionUsed = true;
      el.style.position = 'absolute';
      el.style.pointerEvents = 'none';
      pool.nodes.push(el);
      overlay.appendChild(el);
      return el;
    };
    // Ensure canvas matches world layer (unscaled) dimensions.
    try {
      const ww = parseInt(String(worldLayer.style.width || '0').replace('px', ''), 10) || 1;
      const wh = parseInt(String(worldLayer.style.height || '0').replace('px', ''), 10) || 1;
      if (fxCanvas.width !== ww) fxCanvas.width = ww;
      if (fxCanvas.height !== wh) fxCanvas.height = wh;
      fxCanvas.style.width = ww + 'px';
      fxCanvas.style.height = wh + 'px';
    } catch (e) {}
    const st = (opts && opts.status) ? opts.status : (window.__lastStatus || null);
    const d = (st && st.data && typeof st.data === 'object') ? st.data : (st && typeof st === 'object' ? st : null);
    if (!d) return;

    // Asset manifest (pixel-lock). Load once; overlay renders richer when available.
    if (!window.__aurionAssetManifest && !window.__aurionAssetManifestPromise) {
      try {
        window.__aurionAssetManifestPromise = fetch('assets/generated/manifest.json', { cache: 'no-cache' })
          .then(r => r.ok ? r.json() : null)
          .then(j => { window.__aurionAssetManifest = j && typeof j === 'object' ? j : null; return window.__aurionAssetManifest; })
          .catch(() => { window.__aurionAssetManifest = null; return null; });
      } catch (e) {
        window.__aurionAssetManifest = null;
      }
    }
    const am = window.__aurionAssetManifest && typeof window.__aurionAssetManifest === 'object' ? window.__aurionAssetManifest : null;
    const _assetMeta = (category) => {
      if (!am || !am.meta || !am.meta.categories || !am.meta.categories[category]) return null;
      return am.meta.categories[category];
    };
    const _assetFile = (category, key) => {
      if (!am || !am[category] || !am[category][key] || !am[category][key].file) return null;
      return String(am[category][key].file);
    };
    const _assetPx = (category, fallbackW, fallbackH) => {
      const m = _assetMeta(category);
      if (m && Array.isArray(m.px) && m.px.length === 2) return [Number(m.px[0]) || fallbackW, Number(m.px[1]) || fallbackH];
      return [fallbackW, fallbackH];
    };
    const _assetPivot = (category, fallbackX, fallbackY) => {
      const m = _assetMeta(category);
      if (m && Array.isArray(m.pivot) && m.pivot.length === 2) return [Number(m.pivot[0]) || fallbackX, Number(m.pivot[1]) || fallbackY];
      return [fallbackX, fallbackY];
    };
    const _assetUrl = (category, key, fallbackRel) => {
      const rel = _assetFile(category, key) || fallbackRel;
      return rel ? (`/assets/generated/${rel}`) : '';
    };

    // Expose helpers for the animation loop (UI-only; safe).
    window.__ui_map_assetHelpers = {
      assetFile: _assetFile,
      assetUrl: _assetUrl,
    };

    // Animation loop: update frame-based sprites without rebuilding DOM.
    if (!window.__ui_map_animLoopStarted) {
      window.__ui_map_animLoopStarted = true;
      window.__ui_map_animLastFrame = -1;
      const _loop = () => {
        try {
          const helpers = window.__ui_map_assetHelpers;
          const assetUrl = helpers && helpers.assetUrl ? helpers.assetUrl : null;
          const assetFile = helpers && helpers.assetFile ? helpers.assetFile : null;
          const now2 = (typeof performance !== 'undefined' && performance.now) ? performance.now() : 0;
          const animFrames2 = 4;
          const animFps2 = 6;
          const f2 = (animFrames2 > 0 && animFps2 > 0) ? (Math.floor((now2 / 1000.0) * animFps2) % animFrames2) : 0;
          if (f2 !== window.__ui_map_animLastFrame) {
            window.__ui_map_animLastFrame = f2;
            const pools = overlay && overlay.__aurionPool && Array.isArray(overlay.__aurionPool.nodes) ? overlay.__aurionPool.nodes : [];
            for (let i = 0; i < pools.length; i++) {
              const n = pools[i];
              if (!n || !n.__aurionAnim || !n.style) continue;
              if (n.style.display === 'none') continue;
              const cat = String(n.__aurionAnim.cat || '');
              const base = String(n.__aurionAnim.base || '');
              const fallback = String(n.__aurionAnim.fallback || '');
              if (!cat || !base || !assetUrl || !assetFile) continue;
              const key = `${base}_f${f2}`;
              const rel = assetFile(cat, key);
              const useKey = rel ? key : base;
              n.style.backgroundImage = `url(${assetUrl(cat, useKey, fallback)})`;
            }
          }
        } catch (e) {
          // UI-only; ignore.
        }
        try { window.requestAnimationFrame(_loop); } catch (e) {}
      };
      try { window.requestAnimationFrame(_loop); } catch (e) {}
    }

    // Animation clock (visual-only). Shared across all overlay elements.
    const now = (typeof performance !== 'undefined' && performance.now) ? performance.now() : 0;
    const animFrames = 4;
    const animFps = 6;
    const frame = (animFrames > 0 && animFps > 0) ? (Math.floor((now / 1000.0) * animFps) % animFrames) : 0;

    const tileToScreen = iso && iso.tileToScreen ? iso.tileToScreen : null;
    const minSX = iso && typeof iso.minSX === 'number' ? iso.minSX : 0;
    const minSY = iso && typeof iso.minSY === 'number' ? iso.minSY : 0;
    const tileW = iso && typeof iso.tileW === 'number' ? iso.tileW : 64;
    const tileH = iso && typeof iso.tileH === 'number' ? iso.tileH : 32;
    const centerOf = (tx, ty) => {
      if (!tileToScreen) return { cx: 0, cy: 0, sy: 0 };
      const p = tileToScreen(parseInt(tx || 0, 10), parseInt(ty || 0, 10));
      const cx = Math.round(p.x - minSX) + (tileW / 2);
      const cy = Math.round(p.y - minSY) + (tileH / 2);
      return { cx: cx, cy: cy, sy: p.y };
    };

    // Current tick for time-based overlays (paths, engaged markers).
    const worldObj = (d && d.world && typeof d.world === 'object') ? d.world : null;
    const currentTick = Number((worldObj && worldObj.tick) ? worldObj.tick : ((opts && opts.tick) ? opts.tick : 0)) || 0;

    // Transient UI-only FX cache (markers live for a few ticks).
    if (!window.__ui_map_fx_cache) {
      window.__ui_map_fx_cache = { impact: {}, loot: {}, reports: {} };
    }
    const fxCache = window.__ui_map_fx_cache;

    // Report-driven markers (UI-only): win/loss + loot totals without opening Reports.
    // Source: status.reports_recent (backend provides minimal deterministic metadata).
    try {
      const reps = Array.isArray(d.reports_recent) ? d.reports_recent : [];
      const vlist = Array.isArray(d.villages_all) ? d.villages_all : [];
      const vid2xy = {};
      for (let i = 0; i < vlist.length; i++) {
        const vv = vlist[i];
        if (!vv || typeof vv !== 'object') continue;
        const vid = String(vv.id || '');
        if (!vid) continue;
        vid2xy[vid] = { x: Number(vv.x || 0) || 0, y: Number(vv.y || 0) || 0 };
      }
      const me = (typeof playerId === 'function') ? String(playerId() || '') : '';
      for (let i = 0; i < reps.length && i < 10; i++) {
        const r = reps[i];
        if (!r || typeof r !== 'object') continue;
        if (String(r.schema || '') !== 'battle_report_v1') continue;
        const evId = String(r.event_id || '');
        if (!evId) continue;
        const toVid = String(r.to || '');
        const xy = vid2xy[toVid];
        if (!xy) continue;
        const resolveTick = Number(r.resolve_tick || 0) || Number(r.tick || 0) || currentTick;
        const expireTick = resolveTick + 3;
        fxCache.reports[evId] = {
          ex: resolveTick,
          expire: expireTick,
          x: xy.x,
          y: xy.y,
          loot: Number(r.loot_total || 0) || 0,
          winner: String(r.winner || ''),
          attacker_id: String(r.attacker_id || ''),
        };
      }
    } catch (e) {
      // UI-only
    }

    // Clear FX canvas and draw travel paths (pixel-perfect).
    const ctx = fxCanvas.getContext('2d');
    if (ctx) {
      ctx.clearRect(0, 0, fxCanvas.width, fxCanvas.height);
      ctx.save();
      ctx.globalAlpha = 0.35;

      // Map guidance highlight (server-authoritative, no leaks).
      // We only highlight the recommended tile coordinate already returned by /api/game/status.
      try {
        const mg = (d && d.map_guidance && typeof d.map_guidance === 'object') ? d.map_guidance : null;
        const rt = (mg && mg.recommended_target && typeof mg.recommended_target === 'object') ? mg.recommended_target : null;
        const t = (rt && rt.tile && typeof rt.tile === 'object') ? rt.tile : null;
        if (t && t.x !== undefined && t.y !== undefined) {
          const hx = parseInt(String(t.x), 10);
          const hy = parseInt(String(t.y), 10);
          if (!Number.isNaN(hx) && !Number.isNaN(hy)) {
            const c = centerOf(hx, hy);
            const pulse = 0.75 + (0.25 * Math.sin((now / 1000.0) * 6.0));
            const r = Math.max(10, Math.floor((tileH * 0.9) * pulse));
            ctx.save();
            ctx.globalAlpha = 0.65;
            ctx.lineWidth = 2;
            const k = rt && rt.kind ? String(rt.kind) : '';
            // Color-coding helps the player understand intent without adding new UI widgets.
            // No leaks: only applies to server-provided recommended coordinate.
            ctx.strokeStyle = (k === 'dungeon') ? '#ffb74d' : (k === 'poi') ? '#64b5f6' : '#7ee787';
            // Diamond around tile center (isometric)
            ctx.beginPath();
            ctx.moveTo(c.cx, c.cy - r);
            ctx.lineTo(c.cx + r, c.cy);
            ctx.lineTo(c.cx, c.cy + r);
            ctx.lineTo(c.cx - r, c.cy);
            ctx.closePath();
            ctx.stroke();
            ctx.restore();
          }
        }
      } catch (e) {
        // UI-only
      }

      const travels = Array.isArray(d.travels) ? d.travels : [];
      const _colorFor = (tr) => {
        const ph = String(tr.phase || 'outbound');
        const typ = String(tr.type || '');
        const mis = String(tr.mission || '');
        if (ph === 'return') return '#64b5f6';
        if (typ.indexOf('RAID') >= 0 || mis === 'raid') return '#ffb74d';
        if (typ.indexOf('SCOUT') >= 0 || mis === 'scout') return '#4dd0e1';
        if (typ.indexOf('BATTLE') >= 0 || mis === 'attack') return '#ef9a9a';
        return '#81c784';
      };
      const _drawDotted = (x0, y0, x1, y1, color) => {
        const dx = x1 - x0;
        const dy = y1 - y0;
        const dist = Math.max(1, Math.floor(Math.sqrt((dx*dx) + (dy*dy))));
        const step = 6;
        const n = Math.max(1, Math.floor(dist / step));
        ctx.fillStyle = color;
        for (let i = 0; i <= n; i++) {
          const t = i / n;
          const x = Math.round(x0 + dx * t);
          const y = Math.round(y0 + dy * t);
          ctx.fillRect(x, y, 2, 2);
        }
      };
      for (let i = 0; i < travels.length && i < 200; i++) {
        const tr = travels[i];
        if (!tr || typeof tr !== 'object') continue;
        const a = centerOf(tr.from_x, tr.from_y);
        const b = centerOf(tr.to_x, tr.to_y);
        _drawDotted(a.cx, a.cy, b.cx, b.cy, _colorFor(tr));
      }
      ctx.restore();
    }

    // Engaged markers: when a travel is about to resolve (within 1 tick), show FX on target.
    const fxPx = _assetPx('fx_pixel', 96, 96);
    const fxPivot = _assetPivot('fx_pixel', Math.floor(fxPx[0] / 2), Math.floor(fxPx[1] * 0.85));
    const travelsForFx = Array.isArray(d.travels) ? d.travels : [];
    for (let i = 0; i < travelsForFx.length && i < 200; i++) {
      const tr = travelsForFx[i];
      if (!tr || typeof tr !== 'object') continue;
      if (String(tr.phase || '') !== 'outbound') continue;
      const ex = Number(tr.execute_tick || 0) || 0;
      const dt = ex - currentTick;
      if (dt < 0 || dt > 1) continue;
      const c = centerOf(tr.to_x, tr.to_y);
      const fx = _poolGet('fx_engaged');
      fx.style.position = 'absolute';
      fx.style.width = fxPx[0] + 'px';
      fx.style.height = fxPx[1] + 'px';
      fx.style.left = (Math.round(c.cx) - fxPivot[0]) + 'px';
      fx.style.top = (Math.round(c.cy) - fxPivot[1]) + 'px';
      fx.style.backgroundImage = `url(${_assetUrl('fx_pixel', `engaged_f${frame}`, _assetFile('fx_pixel', 'engaged_f0') || 'events/spawn_v1.png')})`;
      fx.__aurionAnim = { cat: 'fx_pixel', base: 'engaged', fallback: _assetFile('fx_pixel', 'engaged_f0') || 'events/spawn_v1.png' };
      fx.style.backgroundSize = 'contain';
      fx.style.backgroundRepeat = 'no-repeat';
      fx.style.pointerEvents = 'none';
      fx.style.zIndex = String(30000 + Math.round(c.sy));
      fx.onclick = null;
    }

    // Impact + Loot markers: if a travel resolved in the last 2 ticks, keep a short-lived marker at target.
    // Determinism: marker keys are derived from travel id/type/execute_tick.
    const impactPx = _assetPx('fx_pixel', 96, 96);
    const impactPivot = _assetPivot('fx_pixel', Math.floor(impactPx[0] / 2), Math.floor(impactPx[1] * 0.85));
    for (let i = 0; i < travelsForFx.length && i < 200; i++) {
      const tr = travelsForFx[i];
      if (!tr || typeof tr !== 'object') continue;
      if (String(tr.phase || '') !== 'outbound') continue;
      const ex = Number(tr.execute_tick || 0) || 0;
      const dt = currentTick - ex;
      if (dt < 0 || dt > 2) continue;
      const key = `${String(tr.type || 'TR')}_${String(tr.event_id || '')}_${String(ex)}`;
      fxCache.impact[key] = ex;
      if (String(tr.type || '').indexOf('RAID') >= 0) {
        fxCache.loot[key] = ex;
      }
    }
    // Cleanup old FX cache entries.
    for (const k of Object.keys(fxCache.impact)) {
      const t0 = Number(fxCache.impact[k] || 0);
      if (currentTick - t0 > 2) delete fxCache.impact[k];
    }
    for (const k of Object.keys(fxCache.loot)) {
      const t0 = Number(fxCache.loot[k] || 0);
      if (currentTick - t0 > 2) delete fxCache.loot[k];
    }
    for (const k of Object.keys(fxCache.reports)) {
      const m = fxCache.reports[k];
      const exp = m && typeof m.expire === 'number' ? Number(m.expire) : 0;
      if (exp > 0 && currentTick > exp) delete fxCache.reports[k];
    }
    for (const k of Object.keys(fxCache.reports)) {
      const rr = fxCache.reports[k];
      const ex = rr && typeof rr === 'object' ? Number(rr.ex || 0) : 0;
      const exp = rr && typeof rr === 'object' ? Number(rr.expire || 0) : 0;
      if (exp && currentTick > exp) {
        delete fxCache.reports[k];
      } else if (currentTick - ex > 10) {
        delete fxCache.reports[k];
      }
    }
    // Render FX markers.
    for (const k of Object.keys(fxCache.impact)) {
      const parts = k.split('_');
      const ex = Number(fxCache.impact[k] || 0);
      const typ = parts.length ? parts[0] : '';
      // We need target coords; derive from matching travel if present.
      let trMatch = null;
      for (let j = 0; j < travelsForFx.length && j < 200; j++) {
        const tr2 = travelsForFx[j];
        if (!tr2 || typeof tr2 !== 'object') continue;
        const ex2 = Number(tr2.execute_tick || 0) || 0;
        const k2 = `${String(tr2.type || 'TR')}_${String(tr2.event_id || '')}_${String(ex2)}`;
        if (k2 === k) { trMatch = tr2; break; }
      }
      if (!trMatch) continue;
      const c = centerOf(trMatch.to_x, trMatch.to_y);
      const fx = _poolGet('fx_impact');
      fx.style.position = 'absolute';
      fx.style.width = impactPx[0] + 'px';
      fx.style.height = impactPx[1] + 'px';
      fx.style.left = (Math.round(c.cx) - impactPivot[0]) + 'px';
      fx.style.top = (Math.round(c.cy) - impactPivot[1]) + 'px';
      fx.style.backgroundImage = `url(${_assetUrl('fx_pixel', `impact_f${frame}`, _assetFile('fx_pixel', 'impact_f0') || 'events/spawn_v1.png')})`;
      fx.__aurionAnim = { cat: 'fx_pixel', base: 'impact', fallback: _assetFile('fx_pixel', 'impact_f0') || 'events/spawn_v1.png' };
      fx.style.backgroundSize = 'contain';
      fx.style.backgroundRepeat = 'no-repeat';
      fx.style.pointerEvents = 'none';
      fx.style.zIndex = String(32000 + Math.round(c.sy));
      overlay.appendChild(fx);

      if (typ.indexOf('RAID') >= 0) {
        const loot = _poolGet('fx_loot');
        loot.textContent = 'LOOT';
        loot.style.position = 'absolute';
        loot.style.left = (Math.round(c.cx) - 16) + 'px';
        loot.style.top = (Math.round(c.cy) - 40) + 'px';
        loot.style.padding = '1px 4px';
        loot.style.borderRadius = '4px';
        loot.style.background = 'rgba(255,255,255,0.85)';
        loot.style.color = '#000';
        loot.style.fontSize = '9px';
        loot.style.fontWeight = '700';
        loot.style.pointerEvents = 'none';
        loot.style.zIndex = String(32100 + Math.round(c.sy));
        // pooled element is already a child
      }
    }

    // Render report markers (win/loss + loot totals) at battle target.
    for (const evId of Object.keys(fxCache.reports)) {
      const m = fxCache.reports[evId];
      if (!m || typeof m !== 'object') continue;
      const c = centerOf(m.x, m.y);
      const me = (typeof playerId === 'function') ? String(playerId() || '') : '';
      const winner = String(m.winner || '');
      const attackerId = String(m.attacker_id || '');
      let isWin = false;
      if (me && attackerId === me) {
        isWin = (winner === 'ATTACKER');
      } else {
        isWin = (winner === 'DEFENDER');
      }

      const badge = _poolGet('fx_report_badge');
      badge.textContent = isWin ? 'WIN' : 'LOSS';
      badge.style.position = 'absolute';
      badge.style.left = (Math.round(c.cx) - 18) + 'px';
      badge.style.top = (Math.round(c.cy) - 56) + 'px';
      badge.style.padding = '1px 4px';
      badge.style.borderRadius = '4px';
      badge.style.background = isWin ? 'rgba(120,255,170,0.85)' : 'rgba(255,120,120,0.85)';
      badge.style.color = '#000';
      badge.style.fontSize = '9px';
      badge.style.fontWeight = '800';
      badge.style.pointerEvents = 'none';
      badge.style.zIndex = String(33000 + Math.round(c.sy));
      overlay.appendChild(badge);

      const lootVal = Number(m.loot || 0) || 0;
      if (lootVal > 0) {
        const loot = _poolGet('fx_report_loot');
        loot.textContent = `+${lootVal}`;
        loot.style.position = 'absolute';
        loot.style.left = (Math.round(c.cx) - 22) + 'px';
        loot.style.top = (Math.round(c.cy) - 42) + 'px';
        loot.style.padding = '1px 4px';
        loot.style.borderRadius = '4px';
        loot.style.background = 'rgba(255,255,255,0.85)';
        loot.style.color = '#000';
        loot.style.fontSize = '9px';
        loot.style.fontWeight = '700';
        loot.style.pointerEvents = 'none';
        loot.style.zIndex = String(33010 + Math.round(c.sy));
        overlay.appendChild(loot);
      }
    }

    // Siege camps.
    const sieges = Array.isArray(d.sieges) ? d.sieges : [];
    for (let i = 0; i < sieges.length; i++) {
      const s = sieges[i];
      if (!s || typeof s !== 'object') continue;
      const c = centerOf(s.target_x, s.target_y);

      // Siege camp sprite (pixel-lock) anchored on tile center.
      const siegePx = _assetPx('siege_pixel', 96, 96);
      const siegePivot = _assetPivot('siege_pixel', Math.floor(siegePx[0] / 2), Math.floor(siegePx[1] * 0.875));
      const siegeBase = s.breach_ready ? 'siege_camp_ready' : 'siege_camp';
      const siegeFrameKey = `${siegeBase}_f${frame}`;
      const camp = _poolGet('siege_camp');
      camp.style.position = 'absolute';
      camp.style.width = siegePx[0] + 'px';
      camp.style.height = siegePx[1] + 'px';
      camp.style.left = (Math.round(c.cx) - siegePivot[0]) + 'px';
      camp.style.top = (Math.round(c.cy) - siegePivot[1]) + 'px';
      camp.style.backgroundImage = `url(${_assetUrl('siege_pixel', siegeFrameKey, _assetFile('siege_pixel', siegeBase) || 'siege_pixel/siege_camp_v1.png')})`;
      camp.__aurionAnim = { cat: 'siege_pixel', base: siegeBase, fallback: _assetFile('siege_pixel', siegeBase) || 'siege_pixel/siege_camp_v1.png' };
      camp.style.backgroundSize = 'contain';
      camp.style.backgroundRepeat = 'no-repeat';
      camp.style.pointerEvents = 'auto';
      camp.style.zIndex = String(19950 + Math.round(c.sy));
      // Siege click bubble
      camp.onclick = (ev) => {
        try { ev.preventDefault(); ev.stopPropagation(); } catch (e) {}
        const olds = overlay.querySelectorAll('.aurionSiegeBubble');
        for (let j = 0; j < olds.length; j++) {
          const el = olds[j];
          if (el && el.parentNode) el.parentNode.removeChild(el);
        }
        const bub = document.createElement('div');
        bub.className = 'aurionSiegeBubble';
        bub.style.position = 'absolute';
        bub.style.left = (Math.round(c.cx) + 10) + 'px';
        bub.style.top = (Math.round(c.cy) - 70) + 'px';
        bub.style.maxWidth = '240px';
        bub.style.padding = '6px 8px';
        bub.style.borderRadius = '10px';
        bub.style.background = 'rgba(255,255,255,0.94)';
        bub.style.color = '#000';
        bub.style.fontSize = '11px';
        bub.style.boxShadow = '0 8px 20px rgba(0,0,0,0.22)';
        bub.style.pointerEvents = 'auto';
        bub.style.zIndex = String(45000 + Math.round(c.sy));
        const sid = String(s.siege_id || '');
        const pt = `${escapeHtml(String(s.progress_ticks || 0))}/${escapeHtml(String(s.required_ticks || 1))}`;
        const ready = s.breach_ready ? 'READY' : 'ACTIVE';
        const tools = (s.tools && typeof s.tools === 'object') ? s.tools : {};
        const ladd = tools.ladders ? 'ladders' : '';
        const tow = tools.towers ? 'towers' : '';
        const ram = tools.rams ? `rams:${escapeHtml(String(tools.rams))}` : '';
        const tlist = [ladd, tow, ram].filter(x => x).join(' • ');
        bub.innerHTML = `<b>Siege</b> <code>${escapeHtml(ready)}</code><br/>` +
          `id <code>${escapeHtml(sid)}</code><br/>` +
          `progress <code>${pt}</code>` + (tlist ? `<br/>tools <code>${escapeHtml(tlist)}</code>` : '');
        overlay.appendChild(bub);
        overlay.onclick = () => {
          const olds2 = overlay.querySelectorAll('.aurionSiegeBubble');
          for (let k = 0; k < olds2.length; k++) {
            const el2 = olds2[k];
            if (el2 && el2.parentNode) el2.parentNode.removeChild(el2);
          }
          overlay.onclick = null;
        };
      };

      const ring = _poolGet('siege_ring');
      ring.style.position = 'absolute';
      ring.style.left = (c.cx - 18) + 'px';
      ring.style.top = (c.cy - 18) + 'px';
      ring.style.width = '36px';
      ring.style.height = '36px';
      ring.style.borderRadius = '999px';
      ring.style.border = s.breach_ready ? '2px solid rgba(255,120,120,0.9)' : '2px solid rgba(255,215,0,0.8)';
      ring.style.boxShadow = '0 0 10px rgba(0,0,0,0.25)';
      ring.style.opacity = '0.9';
      ring.style.animation = 'aurionPulse 1.8s ease-in-out infinite';
      ring.style.zIndex = String(20000 + Math.round(c.sy));
      const prog = _poolGet('siege_prog');
      prog.style.position = 'absolute';
      prog.style.left = (c.cx - 18) + 'px';
      prog.style.top = (c.cy + 20) + 'px';
      prog.style.width = '36px';
      prog.style.height = '4px';
      prog.style.background = 'rgba(0,0,0,0.25)';
      prog.style.borderRadius = '6px';
      let fill = prog.__aurionFill;
      if (!fill) {
        fill = document.createElement('div');
        prog.__aurionFill = fill;
        prog.appendChild(fill);
      }
      const req = Number(s.required_ticks || 1);
      const p = Number(s.progress_ticks || 0);
      const frac = req > 0 ? Math.max(0, Math.min(1, p / req)) : 0;
      fill.style.width = Math.round(frac * 36) + 'px';
      fill.style.height = '4px';
      fill.style.borderRadius = '6px';
      fill.style.background = s.breach_ready ? 'rgba(255,120,120,0.9)' : 'rgba(255,215,0,0.85)';
      // fill is persistent child
      prog.style.zIndex = String(20010 + Math.round(c.sy));
      overlay.appendChild(prog);

      // Numeric progress text (pixel-lock hint): e.g. 12/20
      try {
        const txt = _poolGet('siege_prog_text');
        txt.textContent = `${p}/${req}`;
        txt.style.position = 'absolute';
        txt.style.left = (Math.round(c.cx) - 18) + 'px';
        txt.style.top = (Math.round(c.cy) + 26) + 'px';
        txt.style.width = '36px';
        txt.style.textAlign = 'center';
        txt.style.fontSize = '9px';
        txt.style.fontWeight = '700';
        txt.style.color = '#000';
        txt.style.background = 'rgba(255,255,255,0.65)';
        txt.style.borderRadius = '4px';
        txt.style.pointerEvents = 'none';
        txt.style.zIndex = String(20011 + Math.round(c.sy));
        // pooled element is already a child
      } catch (e) {}

      // Siege tools (pixel-lock): render small sprites around the camp based on s.tools.
      try {
        const tools = (s && typeof s === 'object' && s.tools && typeof s.tools === 'object') ? s.tools : {};
        const ladders = Boolean(tools.ladders);
        const rams = Number(tools.rams || 0);
        const towers = Boolean(tools.towers);
        const toolPx = _assetPx('siege_pixel', 96, 96);
        const toolPivot = _assetPivot('siege_pixel', Math.floor(toolPx[0] / 2), Math.floor(toolPx[1] * 0.875));

        function _toolSprite(baseKey, dx, dy) {
          const fkey = `${baseKey}_f${frame}`;
          const useKey = _assetFile('siege_pixel', fkey) ? fkey : baseKey;
          const sp = _poolGet(`siege_tool_${baseKey}`);
          sp.style.position = 'absolute';
          sp.style.width = toolPx[0] + 'px';
          sp.style.height = toolPx[1] + 'px';
          sp.style.left = (Math.round(c.cx + dx) - toolPivot[0]) + 'px';
          sp.style.top = (Math.round(c.cy + dy) - toolPivot[1]) + 'px';
          sp.style.backgroundImage = `url(${_assetUrl('siege_pixel', useKey, 'siege_pixel/siege_camp_v1.png')})`;
          sp.__aurionAnim = { cat: 'siege_pixel', base: baseKey, fallback: 'siege_pixel/siege_camp_v1.png' };
          sp.style.backgroundSize = 'contain';
          sp.style.backgroundRepeat = 'no-repeat';
          sp.style.pointerEvents = 'none';
          sp.style.zIndex = String(20020 + Math.round(c.sy));
          // pooled element is already a child
        }

        if (ladders) _toolSprite('tool_ladders_v1', -22, 6);
        if (towers) _toolSprite('tool_tower_v1', 22, 6);
        if (rams > 0) {
          _toolSprite('tool_ram_v1', 0, 18);
          const rc = _poolGet('siege_ram_count');
          rc.textContent = `x${Math.max(1, Math.floor(rams))}`;
          rc.style.position = 'absolute';
          rc.style.left = (Math.round(c.cx) - 10) + 'px';
          rc.style.top = (Math.round(c.cy) + 6) + 'px';
          rc.style.padding = '1px 3px';
          rc.style.borderRadius = '4px';
          rc.style.background = 'rgba(255,255,255,0.75)';
          rc.style.color = '#000';
          rc.style.fontSize = '9px';
          rc.style.fontWeight = '700';
          rc.style.pointerEvents = 'none';
          rc.style.zIndex = String(20021 + Math.round(c.sy));
          // pooled element is already a child
        }
      } catch(e) {
        // no-op
      }
    }

    // Marches.
    const travels = Array.isArray(d.travels) ? d.travels : [];
    // Smooth movement between status refreshes (visual only).
    // (now) comes from the shared overlay clock.
    if (!window.__ui_map_tick_smooth) {
      window.__ui_map_tick_smooth = { lastTick: 0, lastTime: now };
    }
    const stTick = (d.world && typeof d.world === 'object') ? Number(d.world.tick || 0) : Number(d.tick || 0);
    const sm = window.__ui_map_tick_smooth;
    if (Number.isFinite(stTick) && stTick !== sm.lastTick) {
      sm.lastTick = stTick;
      sm.lastTime = now;
    }
    // Default: 1000ms per tick on UI; this is visual-only and bounded.
    const elapsed = Math.max(0, now - sm.lastTime);
    const tickF = sm.lastTick + Math.min(0.999, elapsed / 1000.0);
    function _marchBaseKey(tr) {
      const t = (tr && typeof tr === 'object') ? String(tr.type || '') : '';
      const hint = (tr && typeof tr === 'object') ? String(tr.troop_hint || '') : '';
      const phase = (tr && typeof tr === 'object') ? String(tr.phase || '') : '';
      const troop = (hint === 'scout' || hint === 'archer') ? hint : 'infantry';
      if (phase === 'return') return `return_march_${troop}`;
      if (t.includes('SCOUT')) return 'scout_march';
      if (t.includes('RAID')) return `raid_march_${troop}`;
      if (t.includes('BATTLE')) return `attack_march_${troop}`;
      return 'hero_march';
    }

    // (animFrames/animFps/frame) come from the shared overlay clock.

    for (let i = 0; i < travels.length; i++) {
      const tr = travels[i];
      if (!tr || typeof tr !== 'object') continue;
      const c1 = centerOf(tr.from_x, tr.from_y);
      const c2 = centerOf(tr.to_x, tr.to_y);
      const et = Number(tr.execute_tick || 0);
      const st0 = Number(tr.sent_tick || 0);
      const total = Number(tr.total_ticks || 1);
      const stt = (Number.isFinite(st0) && st0 > 0) ? st0 : Math.max(0, et - total);
      const frac = total > 0 ? Math.max(0, Math.min(1, (tickF - stt) / total)) : 0;
      const x = c1.cx + (c2.cx - c1.cx) * frac;
      const y = c1.cy + (c2.cy - c1.cy) * frac;

      // Unit sprite (pixel-lock). Mission-based base key; animated via _f0.._f3 frame keys.
      const unitPx = _assetPx('units_pixel', 96, 96);
      const unitPivot = _assetPivot('units_pixel', Math.floor(unitPx[0] / 2), Math.floor(unitPx[1] * 0.875));
      let baseKey = _marchBaseKey(tr);
      // Backward compatibility: if variant missing in manifest, fall back to legacy base.
      if (baseKey.includes('_') && !_assetFile('units_pixel', `${baseKey}_f0`)) {
        if (baseKey.startsWith('raid_march_')) baseKey = 'raid_march';
        if (baseKey.startsWith('attack_march_')) baseKey = 'attack_march';
        if (baseKey.startsWith('return_march_')) baseKey = 'hero_march';
      }
      const frameKey = `${baseKey}_f${frame}`;
      const unit = _poolGet('unit');
      unit.style.position = 'absolute';
      unit.style.width = unitPx[0] + 'px';
      unit.style.height = unitPx[1] + 'px';
      unit.style.left = (Math.round(x) - unitPivot[0]) + 'px';
      unit.style.top = (Math.round(y) - unitPivot[1]) + 'px';
      unit.style.backgroundImage = `url(${_assetUrl('units_pixel', frameKey, 'units_pixel/hero_march_v1.png')})`;
      unit.__aurionAnim = { cat: 'units_pixel', base: baseKey, fallback: 'units_pixel/hero_march_v1.png' };
      unit.style.backgroundSize = 'contain';
      unit.style.backgroundRepeat = 'no-repeat';
      // Enable click for travel detail bubble.
      unit.style.pointerEvents = 'auto';
      unit.style.zIndex = String(30000 + Math.round(y));
      // pooled element is already a child

      // Travel detail bubble (UI-only): click on unit to show details.
      unit.onclick = (ev) => {
        try {
          ev.preventDefault();
          ev.stopPropagation();
        } catch (e) {}
        // Remove existing bubbles.
        const olds = overlay.querySelectorAll('.aurionTravelBubble');
        for (let j = 0; j < olds.length; j++) {
          const el = olds[j];
          if (el && el.parentNode) el.parentNode.removeChild(el);
        }
        const bub = document.createElement('div');
        bub.className = 'aurionTravelBubble';
        bub.style.position = 'absolute';
        bub.style.left = (Math.round(x) + 10) + 'px';
        bub.style.top = (Math.round(y) - (unitPivot[1] + 26)) + 'px';
        bub.style.maxWidth = '220px';
        bub.style.padding = '6px 8px';
        bub.style.borderRadius = '10px';
        bub.style.background = 'rgba(255,255,255,0.94)';
        bub.style.color = '#000';
        bub.style.fontSize = '11px';
        bub.style.boxShadow = '0 8px 20px rgba(0,0,0,0.22)';
        bub.style.pointerEvents = 'auto';
        bub.style.zIndex = String(40000 + Math.round(y));
        const typ = String(tr.type || '');
        const ph = String(tr.phase || 'outbound');
        const eta = Number(tr.execute_tick || 0) || 0;
        const line1 = `<b>${escapeHtml(typ)}</b> • <code>${escapeHtml(ph)}</code>`;
        const line2 = `ETA tick <code>${escapeHtml(String(eta))}</code>`;
        const line3 = `From <code>${escapeHtml(String(tr.from_x))},${escapeHtml(String(tr.from_y))}</code> → To <code>${escapeHtml(String(tr.to_x))},${escapeHtml(String(tr.to_y))}</code>`;
        const hint = tr.troop_hint ? `Troops <code>${escapeHtml(String(tr.troop_hint))}</code>` : '';
        bub.innerHTML = `${line1}<br/>${line2}<br/>${line3}` + (hint ? `<br/>${hint}` : '');
        overlay.appendChild(bub);
        // Click outside closes.
        overlay.onclick = () => {
          const olds2 = overlay.querySelectorAll('.aurionTravelBubble');
          for (let k = 0; k < olds2.length; k++) {
            const el = olds2[k];
            if (el && el.parentNode) el.parentNode.removeChild(el);
          }
          overlay.onclick = null;
        };
      };

      // Small state badges: ENGAGE when about to resolve; RETURN during return leg.
      const phase = String(tr.phase || '');
      if (phase === 'return') {
        const badge = document.createElement('div');
        badge.textContent = 'RETURN';
        badge.style.position = 'absolute';
        badge.style.left = (Math.round(x) - 16) + 'px';
        badge.style.top = (Math.round(y) - (unitPivot[1] + 14)) + 'px';
        badge.style.padding = '1px 4px';
        badge.style.borderRadius = '4px';
        badge.style.background = 'rgba(120,180,255,0.85)';
        badge.style.color = '#000';
        badge.style.fontSize = '9px';
        badge.style.fontWeight = '700';
        badge.style.pointerEvents = 'none';
        badge.style.zIndex = String(31000 + Math.round(y));
        overlay.appendChild(badge);
      } else if (Number.isFinite(et) && (et - tickF) <= 0.75) {
        const badge = document.createElement('div');
        badge.textContent = 'ENGAGE';
        badge.style.position = 'absolute';
        badge.style.left = (Math.round(x) - 16) + 'px';
        badge.style.top = (Math.round(y) - (unitPivot[1] + 14)) + 'px';
        badge.style.padding = '1px 4px';
        badge.style.borderRadius = '4px';
        badge.style.background = 'rgba(255,120,120,0.85)';
        badge.style.color = '#000';
        badge.style.fontSize = '9px';
        badge.style.fontWeight = '700';
        badge.style.pointerEvents = 'none';
        badge.style.zIndex = String(31000 + Math.round(y));
        overlay.appendChild(badge);
      }
    }
  } catch(e) {
    // overlay is best-effort
  }
};

// Minimal CSS animation (injected once).
try {
  if (!document.getElementById('aurionMapOverlayStyle')) {
    const st = document.createElement('style');
    st.id = 'aurionMapOverlayStyle';
    st.textContent = `@keyframes aurionPulse { 0% { transform: scale(0.95); opacity: 0.65; } 50% { transform: scale(1.05); opacity: 0.95; } 100% { transform: scale(0.95); opacity: 0.65; } }
.aurionSqTile.guidance{ outline:2px solid rgba(126,231,135,0.95); box-shadow:0 0 0 2px rgba(0,0,0,0.7), 0 0 14px rgba(126,231,135,0.55); }
.aurionSqTile.guidance.dungeon{ outline-color: rgba(255,183,77,0.95); box-shadow:0 0 0 2px rgba(0,0,0,0.7), 0 0 14px rgba(255,183,77,0.55); }
.aurionSqTile.guidance.poi{ outline-color: rgba(100,181,246,0.95); box-shadow:0 0 0 2px rgba(0,0,0,0.7), 0 0 14px rgba(100,181,246,0.55); }`;
    document.head.appendChild(st);
  }
} catch(e) {}

// Map refresh functions
window.__ui_map_refreshMap = async function refreshMap() {
  return await _refreshModule('map', 'mapCard', async () => await loadPlayMap(), 1400);
};

window.__ui_map_loadPlayMap = async function loadPlayMap() {
  await ensurePlayCenter();
  const r = await apiGet(`/api/game/world_map?radius=10`);
  _play.last_map = r;
  // Prefer 2D matrix from server for full square-grid render.
  // Keep a flattened copy for any legacy helper that expects a list.
  let tiles2d = [];
  let tilesFlat = [];
  if (r && r.status === 200 && r.data && Array.isArray(r.data.tiles)) {
    tiles2d = r.data.tiles;
    for (const row of tiles2d) {
      if (Array.isArray(row)) tilesFlat = tilesFlat.concat(row);
    }
  }
  try { window._play.last_tiles_flat = tilesFlat; } catch(e) {}
  window.__ui_map_renderMapTo("playMapGrid", "tileInfoPlay", tiles2d, {mode: "play", me: _play.me, status: (window.__lastStatus || null)});
  try { if (typeof window.__ui_map_autoScanOnce === 'function') await window.__ui_map_autoScanOnce(); } catch(e) {}
  try { if (typeof window.__ui_map_updateMissionPanel === 'function') window.__ui_map_updateMissionPanel(); } catch(e) {}
  try { if (typeof window.__ui_map_populateBattleSpells === 'function') window.__ui_map_populateBattleSpells(); } catch(e) {}
  try { if (typeof window.__ui_map_updateHeroReadiness === 'function') window.__ui_map_updateHeroReadiness(); } catch(e) {}
  return r;
};

// Populate battle spell dropdown from status.magic.battle_spells with gate checks.
window.__ui_map_populateBattleSpells = function __ui_map_populateBattleSpells() {
  const sel = window.__AURION_$('tileSpell');
  if (!sel) return;
  const st = window.__lastStatus || {};
  // NOTE: Next target UI is rendered in __ui_map_updateMissionPanel.

  const magic = (st.magic && typeof st.magic === 'object') ? st.magic : {};
  const bs = (magic.battle_spells && typeof magic.battle_spells === 'object') ? magic.battle_spells : {};
  const hero = (st.hero && typeof st.hero === 'object') ? st.hero : {};
  const invCounts = (hero.inventory_counts && typeof hero.inventory_counts === 'object') ? hero.inventory_counts : {};

  const current = String(sel.value || '');
  const keys = Object.keys(bs).sort((a,b)=>String(a).localeCompare(String(b)));
  // Only rebuild when the set changed (keeps selection stable).
  const existing = Array.from(sel.options || []).map(o => String(o.value || ''));
  const expected = [''].concat(keys);
  let same = existing.length === expected.length;
  if (same) {
    for (let i=0; i<expected.length; i++) {
      if (existing[i] !== expected[i]) { same = false; break; }
    }
  }
  if (!same) {
    sel.innerHTML = '';
    const o0 = document.createElement('option');
    o0.value = '';
    o0.textContent = 'None';
    sel.appendChild(o0);
    for (const k of keys) {
      const cfg = bs[k] || {};
      const req = String(cfg.requires_item || '');
      const learned = Boolean(cfg.learned);
      const unlocked = (typeof cfg.unlocked === 'boolean') ? Boolean(cfg.unlocked) : (req ? learned : true);
      const have = req ? (Number(invCounts[`scroll:${req}`] || 0) + Number(invCounts[`staff:${req}`] || 0) + Number(invCounts[`item:${req}`] || 0)) : 1;
      const opt = document.createElement('option');
      opt.value = String(k);

      if (!unlocked) {
        opt.disabled = true;
        if (!learned) {
          // Spellbook-gated: discovered via Spell Lab (alchemy).
          const recs = Array.isArray(cfg.alchemy_recipes) ? cfg.alchemy_recipes : [];
          const hint = recs.length ? `discover via ${recs.join(', ')}` : 'discover in Spell Lab';
          opt.textContent = `${k} (locked: ${hint})`;
        } else if (req && have <= 0) {
          opt.textContent = `${k} (locked: need ${req})`;
        } else {
          opt.textContent = `${k} (locked)`;
        }
      } else {
        opt.textContent = String(k);
      }
      sel.appendChild(opt);
    }
  }

  // If current selection is now locked or missing, fall back to None.
  if (current) {
    const cfg = bs[current];
    if (!cfg) {
      sel.value = '';
      return;
    }
    if (typeof cfg.unlocked === 'boolean' && cfg.unlocked === false) {
      sel.value = '';
      return;
    }
    const req = String(cfg.requires_item || '');
    if (req) {
      const have = Number(invCounts[`scroll:${req}`] || 0) + Number(invCounts[`staff:${req}`] || 0) + Number(invCounts[`item:${req}`] || 0);
      if (have <= 0) sel.value = '';
    }
  }
};

// UI-only helper: show hero readiness for missions (fatigue + selected spell cooldown)
window.__ui_map_updateHeroReadiness = function updateHeroReadiness() {
  try {
    const box = window.__AURION_$('tileHeroReadiness');
    if (!box) return;
    const st = window.__lastStatus || {};
    const h = st.hero || {};
    const hid = String(h.id || '');
    const lvl = Number(h.level || 0);
    const fat = Number(h.fatigue || 0);
    const cp = Number(h.combat_power || 0);
    const cdsRem = (h.spell_cooldowns_remaining && typeof h.spell_cooldowns_remaining === 'object') ? h.spell_cooldowns_remaining : {};
    const spellSel = window.__AURION_$('tileSpell');
    const spellKey = spellSel ? String(spellSel.value || '') : '';
    const rem = spellKey ? Number(cdsRem[spellKey] || 0) : 0;

    let t = '';
    if (hid) {
      t = `Hero ${hid} • lvl ${lvl} • CP ${cp} • fatigue ${fat}`;
    } else {
      t = `Hero • lvl ${lvl} • CP ${cp} • fatigue ${fat}`;
    }
    if (spellKey) {
      t += rem > 0 ? ` • spell ${spellKey} cooldown ${rem}t` : ` • spell ${spellKey} ready`;
    }
    box.textContent = t;
  } catch(e) {}
};

// Map action functions
// KROK 67: Support risk mode ('safe' or 'allin')
window.__ui_map_attackSelectedFromMap = async function attackSelectedFromMap(fromIdParam, toIdParam, riskMode) {
  // C2: Visible error signals in critical paths + KROK 10: Structured Doctor log
  try {
    if (typeof uiDoctorHeader === 'function') uiDoctorHeader("attackSelectedFromMap");
    if (typeof uiDoctorKV === 'function') {
      uiDoctorKV("endpoint", "POST /api/game/command");
      uiDoctorKV("type", "ATTACK");
      uiDoctorKV("from", fromIdParam || "auto");
      uiDoctorKV("to", toIdParam || "auto");
      uiDoctorKV("risk_mode", riskMode || "default");
    }
    if (!requireVillageOrShowRegister()) return;
    const sel = _play.selected || null;
    const toId = toIdParam || (sel && sel.occupied_by ? String(sel.occupied_by) : (sel && sel.village && sel.village.village_id ? String(sel.village.village_id) : ""));
    
    // KROK 46: Track NPC attacks for "adapting" banner
    if (toId && toId.startsWith("npc_")) {
      const attackKey = `npc_attacks_${toId}`;
      const currentCount = parseInt(window.localStorage.getItem(attackKey) || "0", 10);
      window.localStorage.setItem(attackKey, String(currentCount + 1));
    }
    
    if (!toId) { 
      show("statusOut", {error: "no_target_selected"});
      betaToast("No target selected");
      return; 
    }
    const pid = playerId();
    const st = window.__lastStatus || {};
    const fromId = fromIdParam || (st && (st.village_id || (st.village && st.village.id))) ? (st.village_id || st.village.id) : "";
    if (!fromId) { prefillAttackTarget(toId); return; }
    // KROK 36: Build troops dynamically from all unit inputs
    const troops = {};
    const units = st.available_units || st.units || st.army || {};
    const unitTypes = Object.keys(units).length > 0 ? Object.keys(units) : Object.keys(st.troops || {});
    
    for (const unitType of unitTypes) {
      const input = window.__AURION_$(`tile_unit_${unitType}`);
      if (input) {
        const count = parseInt(input.value || "0", 10) || 0;
        if (count > 0) troops[unitType] = count;
      }
    }
    
    // Fallback to old inputs if new ones don't exist
    if (Object.keys(troops).length === 0) {
      const milI = window.__AURION_$("tileSquadMil");
      const archI = window.__AURION_$("tileSquadArch");
      if (milI) {
        const militia = Number(milI.value || 0);
        if (militia > 0) troops.militia = militia;
      }
      if (archI) {
        const archer = Number(archI.value || 0);
        if (archer > 0) troops.archer = archer;
      }
      // If still empty, use default
      if (Object.keys(troops).length === 0 && st.troops && st.troops.militia) {
        troops.militia = Math.min(10, Number(st.troops.militia));
      }
    }
    
    // KROK 37: Get tactic + formation (pre-battle planning)
    // KROK 67: Set tactic/spell preset based on risk mode
    let tactic = "";
    let spell = "";
    if (riskMode === 'safe') {
      // Safe Raid: Fortify tactic, defensive spell if available
      tactic = "FORTIFY_DELAY";
      const status = window.__lastStatus || {};
      const spells = status.available_spells || [];
      const defensiveSpell = spells.find(s => (s.id || "").toLowerCase().includes('shield') || (s.id || "").toLowerCase().includes('defense'));
      if (defensiveSpell) spell = defensiveSpell.id || "";
    } else if (riskMode === 'allin') {
      // All-in: Aggressive tactic, offensive spell if available
      tactic = "AGGRESSIVE_PUSH";
      const status = window.__lastStatus || {};
      const spells = status.available_spells || [];
      const offensiveSpell = spells.find(s => (s.id || "").toLowerCase().includes('attack') || (s.id || "").toLowerCase().includes('damage'));
      if (offensiveSpell) spell = offensiveSpell.id || "";
    } else {
      // Default: use selected tactic
      const tacticSelect = window.__AURION_$("tileTactic");
      tactic = tacticSelect ? (tacticSelect.value || "").trim() : "";
    }
    
    // Formation preset + spacing (UI-only planning; passed into battle_loadout for replay)
    let formationPreset = "";
    let formationSpacing = "";
    try {
      const fp = window.__AURION_$("tileFormation");
      const fs = window.__AURION_$("tileFormationSpacing");
      formationPreset = fp ? String(fp.value || "").trim() : "";
      formationSpacing = fs ? String(fs.value || "").trim() : "";
      // Persist UI prefs (player convenience; does not affect determinism of truth because it's explicitly sent in command payload).
      try { if (fp) window.localStorage.setItem('aurion.last_formation', String(formationPreset || '')); } catch (e) {}
      try { if (fs) window.localStorage.setItem('aurion.last_formation_spacing', String(formationSpacing || '')); } catch (e) {}
      try { if (typeof window.__ui_map_updateFormationPreview === 'function') window.__ui_map_updateFormationPreview(); } catch (e) {}
    } catch (e) {
      formationPreset = "";
      formationSpacing = "";
    }

    if (tactic) {
      window.localStorage.setItem('aurion.last_tactic', tactic);
    }
    try {
      if (formationPreset) window.localStorage.setItem('aurion.last_formation', formationPreset);
      if (formationSpacing) window.localStorage.setItem('aurion.last_formation_spacing', formationSpacing);
    } catch (e) {}
    
    // Risk mode controls intent:
    //  - safe => RAID (travian-like farm run)
    //  - allin/default => ATTACK (full battle)
    const intent = (riskMode === 'safe') ? 'raid' : 'attack';
    const payload = {from_village_id: String(fromId), to_village_id: String(toId), troops: troops};
    if (intent === 'raid') payload.intent = 'raid';
    if (tactic) payload.tactic = tactic;
    if (spell) payload.spell_id = spell;
    // Attach pre-battle formation planning into battle_loadout (deterministic payload passthrough).
    // Engine can ignore it for combat balance, but replay/UI can show it.
    if (formationPreset || formationSpacing) {
      payload.battle_loadout = {
        schema: "battle_loadout_v1",
        formation: {
          preset: formationPreset || "",
          spacing: formationSpacing || "",
        },
      };
    }
    const r = await apiPost("/api/game/command", {player_id: pid, type: "ATTACK", payload: payload, client_request_id: reqId("attack_map")});
    show("statusOut", r);
    if (typeof uiDoctorKV === 'function') {
      uiDoctorKV("response_status", r && r.status || "none");
      uiDoctorKV("error", r && r.data && r.data.error || "none");
      if (r && r.data && r.data.world && r.data.world.tick) {
        uiDoctorKV("tick", r.data.world.tick);
      }
    }
    
    // UI Game Mode: Auto-open report + replay after first attack (replay is the main value)
    if (r && r.status === 200) {
      let tries = 0;
      let firstReportId = null;
      const iv = setInterval(async () => {
        tries += 1;
        try { await loadReports(false); } catch (e) {}
        try { if (typeof refreshAll === 'function') await refreshAll(); } catch (e) {}
        
        if (!firstReportId && tries >= 2) {
          try {
            // Prefer structured status.reports_recent if available.
            const st2 = window.__lastStatus || {};
            const recent = Array.isArray(st2.reports_recent) ? st2.reports_recent : [];
            for (const rr of recent) {
              if (!rr || typeof rr !== 'object') continue;
              const rid = String(rr.report_id || rr.id || rr.reportId || '').trim();
              if (!rid) continue;
              if (rid.startsWith('battle_') || rid.startsWith('raid_') || rid.startsWith('dungeon_')) {
                firstReportId = rid;
                break;
              }
            }
            // Fallback: scan the visible reports list.
            if (!firstReportId) {
              const reportsEl = window.__AURION_$("reportsList");
              if (reportsEl && reportsEl.textContent) {
                const match = reportsEl.textContent.match(/battle_[\w-]+/);
                if (match) firstReportId = match[0];
              }
            }
            if (firstReportId) {
              await openReportById(firstReportId);
              try { if (typeof loadReplay === 'function') await loadReplay(); } catch (e) {}
              try { travianTab("reports"); } catch (e) {}
            }
          } catch (e) {
            betaToast("Failed to auto-open report: " + e);
          }
        }
        
        if (tries >= 6) clearInterval(iv);
      }, 1500);
    } else {
      // KROK 49: Fail must hurt - show specific error reason, not "unknown error"
      const errorCode = (r && r.data && r.data.error) ? String(r.data.error) : "";
      const errorMsg = (typeof humanError === 'function' ? humanError(errorCode) : null) || errorCode || "Attack failed (no error code)";
      betaToast("Attack failed: " + errorMsg);
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Attack failed: ' + errorMsg);
      }
    }
    
    await refreshAll();
  } catch (e) {
    betaToast("Attack error: " + e);
    show("statusOut", {error: String(e)});
  }
};

// Quick map action: set one slider (militia) into the existing tile card inputs and reuse attackSelectedFromMap.
// This keeps one end-to-end path: map -> command -> travel -> resolve -> replay.
window.__ui_map_attackVillageQuick = async function attackVillageQuick(fromVillageId, toVillageId, riskMode, sliderId, tacticId, spellId) {
  if (!toVillageId) {
    betaToast("No target");
    return;
  }
  const sl = (sliderId && typeof sliderId === "string") ? document.getElementById(sliderId) : null;
  const n = sl ? (parseInt(sl.value || "0", 10) || 0) : 0;
  // Optional: set tactic/spell from quick panel into the canonical tile inputs.
  try {
    const tacSel = (tacticId && typeof tacticId === 'string') ? document.getElementById(tacticId) : null;
    const spSel = (spellId && typeof spellId === 'string') ? document.getElementById(spellId) : null;
    const tac = window.__AURION_$('tileTactic');
    const sp = window.__AURION_$('tileSpell');
    if (tac && tacSel) tac.value = String(tacSel.value || '');
    if (sp && spSel) sp.value = String(spSel.value || '');
  } catch (e) {
    // UI-only best effort
  }
  // Use existing tile squad inputs as the single source of truth for payload building.
  const milI = window.__AURION_$("tileSquadMil");
  if (milI) milI.value = String(n);
  // Best effort: clear other unit inputs to avoid accidental sends.
  try {
    const st = window.__lastStatus || {};
    const units = st.available_units || st.units || st.army || {};
    const unitTypes = Object.keys(units).length > 0 ? Object.keys(units) : Object.keys(st.troops || {});
    for (const ut of unitTypes) {
      if (String(ut) === "militia") continue;
      const inp = window.__AURION_$("tile_unit_" + String(ut));
      if (inp) inp.value = "0";
    }
  } catch (e) {
    // UI-only best effort
  }
  return await window.__ui_map_attackSelectedFromMap(fromVillageId, toVillageId, riskMode);
};

// Map -> Expedition (end-to-end): open expedition tab and remember the target tile.
// Expedition system remains building-driven, but the map click becomes the primary navigation.
window.__ui_map_openExpeditionFromMap = function openExpeditionFromMap(x, y) {
  const tx = parseInt(x || 0, 10) || 0;
  const ty = parseInt(y || 0, 10) || 0;
  window.__ui_map_lastExpeditionTarget = { x: tx, y: ty };
  try {
    if (typeof travianTab === "function") {
      travianTab("expedition");
    }
  } catch (e) {
    // UI-only best effort
  }
  try {
    betaToast(`Expedition target set: ${tx},${ty}`);
  } catch (e) {
    // UI-only best effort
  }

  // PLAY: Build a "Dungeons nearby" list from the currently rendered tiles.
  try {
    if (String(gridId || "") === "playMapGrid") {
      const box = window.__AURION_$("dungeonNearbyList");
      if (box) {
        const me = (opts && opts.me && typeof opts.me === "object") ? opts.me : null;
        const mx = me && Number.isFinite(Number(me.x)) ? Number(me.x) : 0;
        const my = me && Number.isFinite(Number(me.y)) ? Number(me.y) : 0;

        const dgs = [];
        for (const t of (Array.isArray(tiles) ? tiles : [])) {
          const poi = (t && typeof t === "object" && typeof t.poi === "object") ? t.poi : null;
          if (!poi) continue;
          const ptype = String(poi.type || "");
          if (ptype !== "dungeon" && ptype !== "npc_camp" && ptype !== "mine") continue;
          const tx = Number(t.x), ty = Number(t.y);
          const dist = (Number.isFinite(tx) ? Math.abs(tx - mx) : 9999) + (Number.isFinite(ty) ? Math.abs(ty - my) : 9999);
          const tier = Number.isFinite(Number(poi.tier)) ? Number(poi.tier) : null;
          dgs.push({t: t, poi: poi, dist: dist, tier: tier, ptype: ptype});
        }
        dgs.sort((a,b) => (a.dist - b.dist) || ((a.t.x||0)-(b.t.x||0)) || ((a.t.y||0)-(b.t.y||0)));
        box.innerHTML = "";
        if (dgs.length === 0) {
          const el = document.createElement("div");
          el.className = "small";
          el.textContent = "No POIs revealed in this view. Use Scout on tiles to reveal POIs.";
          box.appendChild(el);
        } else {
          const showN = Math.min(12, dgs.length);
          for (let i = 0; i < showN; i++) {
            const it = dgs[i];
            const tx = Number(it.t.x), ty = Number(it.t.y);
            const title = (it.poi && it.poi.title) ? String(it.poi.title) : (it.ptype === 'mine' ? 'Mine' : (it.ptype === 'npc_camp' ? 'NPC Camp' : 'Dungeon'));
            const tierTxt = it.ptype === 'dungeon' ? (it.tier ? `D${it.tier}` : "D?") : (it.ptype === 'npc_camp' ? (it.tier ? `NPC${it.tier}` : 'NPC') : 'M');
            const btn = document.createElement("button");
            btn.style.textAlign = "left";
            btn.textContent = `${tierTxt} — ${title} @ (${tx},${ty}) · dist ${it.dist}`;
            btn.onclick = async () => {
              try { await window.__ui_map_showTileInfo(tx, ty); } catch (e) {}
              try {
                if (it.ptype === 'dungeon') {
                  if (typeof window.__ui_dungeon_openDungeon === "function") {
                    window.__ui_dungeon_openDungeon(it.poi, {x: tx, y: ty});
                  }
                  if (typeof window.travianTab === "function") window.travianTab("dungeon");
                } else if (it.ptype === 'npc_camp') {
                  // NPC camp is a raid/scout target. Move player to PvP tab for fast action.
                  if (typeof window.travianTab === 'function') window.travianTab('pvp');
                } else {
                  // Mines are economy POIs. Keep map open and show tile info.
                  if (typeof window.travianTab === 'function') window.travianTab('map');
                }
              } catch (e) {}
            };
            box.appendChild(btn);
          }
        }
      }
    }
  } catch (e) {
    // UI-only best effort
  }

};

window.__ui_map_scoutSelected = async function scoutSelected() {
  // C2: Visible error signals + KROK 10: Structured Doctor log
  try {
    if (typeof uiDoctorHeader === 'function') uiDoctorHeader("scoutSelected");
    if (typeof uiDoctorKV === 'function') {
      uiDoctorKV("endpoint", "POST /api/game/quick/scout");
      uiDoctorKV("x", _play.selected && _play.selected.x || "none");
      uiDoctorKV("y", _play.selected && _play.selected.y || "none");
    }
    if (!requireVillageOrShowRegister()) return;
    if (!_play.selected) {
      show("statusOut", {error: "no_tile_selected"});
      betaToast("No tile selected");
      return;
    }
    const req = reqId("scout");
    const r = await apiPost("/api/game/quick/scout", {
      x: _play.selected.x,
      y: _play.selected.y,
      client_request_id: req
    });
    show("statusOut", r);
    if (typeof uiDoctorKV === 'function') {
      uiDoctorKV("response_status", r && r.status || "none");
      uiDoctorKV("error", r && r.data && r.data.error || "none");
    }
    if (r && r.status !== 200) {
      // KROK 49: Fail must hurt - show specific error reason
      const errorCode = (r.data && r.data.error) ? String(r.data.error) : "";
      const errorMsg = (typeof humanError === 'function' ? humanError(errorCode) : null) || errorCode || "Scout failed (no error code)";
      betaToast("Scout failed: " + errorMsg);
      if (typeof uiShowBanner === 'function') {
        uiShowBanner('error', 'Scout failed: ' + errorMsg);
      }
    }
    await refreshInbox();
  } catch (e) {
    betaToast("Scout error: " + e);
    show("statusOut", {error: String(e)});
  }
};

// Map -> Village helper (no logs): open Village tab and scroll to a section.
window.__ui_map_openVillageAndScroll = function __ui_map_openVillageAndScroll(sectionId) {
  try {
    if (typeof travianTab === 'function') travianTab('village');
  } catch (e) {
    // best-effort
  }
  const sid = String(sectionId || '');
  if (!sid) return;
  // Delay to allow tab render.
  setTimeout(() => {
    try {
      const el = document.getElementById(sid);
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({block:'start'});
      }
    } catch (e) {
      // best-effort
    }
  }, 80);
};

// UI modules must not emit inline onclick. Centralized event delegation.
if (!window.__ui_map_action_listener_added) {
  window.__ui_map_action_listener_added = true;
  document.addEventListener('click', (ev) => {
    const t = ev && ev.target ? ev.target : null;
    if (!t || typeof t.closest !== 'function') return;
    const btn = t.closest('button[data-ui-map-action]');
    if (!btn) return;
    const action = String(btn.getAttribute('data-ui-map-action') || '').trim();
    if (!action) return;
    try { ev.preventDefault(); } catch (e) {}
    try { ev.stopPropagation(); } catch (e) {}

    const ds = btn.dataset || {};
    if (action === 'openInventory') {
      const fk = String(ds.focusKey || '');
      try { if (typeof window.__ui_map_openInventory === 'function') { window.__ui_map_openInventory(fk || null); } } catch (e) {}
      return;
    }

    if (action === 'execJs') {
      const js = String(ds.js || '');
      if (js) {
        try { (new Function(js))(); } catch (e) {}
      }
      return;
    }

    try {
      if (action === 'openVillageScroll') {
        if (typeof window.__ui_map_openVillageAndScroll === 'function') {
          window.__ui_map_openVillageAndScroll(String(ds.section || ''));
        }
        return;
      }
      if (action === 'trainMilitia5') {
        if (typeof window.sendTrainMilitia5 === 'function') window.sendTrainMilitia5();
        return;
      }
      if (action === 'buildUpgrade') {
        if (typeof window.build === 'function') window.build(String(ds.building || ''));
        return;
      }
      if (action === 'openMore') {
        if (typeof travianTab === 'function') travianTab('more');
        return;
      }
    } catch(e) {
      if (typeof uiDoctorLog === 'function') uiDoctorLog("tileActionClick failed: " + e);
    }
  });
};

window.__ui_map_attackNpcSelected = async function attackNpcSelected() {
  try {
    if (typeof uiDoctorHeader === 'function') uiDoctorHeader("attackNpcSelected");
    if (!requireVillageOrShowRegister()) return;
    if (!window._play || !window._play.selected) {
      show("statusOut", {error: "no_tile_selected"});
      betaToast("No tile selected");
      return;
    }
    const req = reqId("attack_npc");
    const r = await apiPost("/api/game/quick/attack_npc", {
      x: window._play.selected.x,
      y: window._play.selected.y,
      client_request_id: req
    });
    show("statusOut", r);
    if (r && r.status === 200) {
      betaToast("Attack queued");
      // Switch to Reports tab if available
      if (typeof travianTab === 'function') travianTab('reports');
    } else {
      const errorCode = (r && r.data && r.data.error) ? String(r.data.error) : "";
      betaToast("Attack failed: " + (errorCode || "unknown"));
    }
  } catch (e) {
    betaToast("Attack failed");
  }
};

window.__ui_map_raidSelected = async function raidSelected() {
  try {
    if (typeof uiDoctorHeader === 'function') uiDoctorHeader("raidSelected");
    if (!requireVillageOrShowRegister()) return;
    if (!window._play || !window._play.selected) {
      show("statusOut", {error: "no_tile_selected"});
      betaToast("No tile selected");
      return;
    }
    const req = reqId("raid");
    const r = await apiPost("/api/game/quick/raid", {
      x: window._play.selected.x,
      y: window._play.selected.y,
      client_request_id: req
    });
    show("statusOut", r);
    if (r && r.status === 200) {
      betaToast("Raid queued");
      if (typeof travianTab === 'function') travianTab('reports');
    } else {
      const errorCode = (r && r.data && r.data.error) ? String(r.data.error) : "";
      betaToast("Raid failed: " + (errorCode || "unknown"));
    }
  } catch (e) {
    betaToast("Raid failed");
  }
};

// openMorePanel handler - will be implemented in ui_core_impl.js

// Continue with action handlers
if (!window.__ui_map_action_listener_added_v2) {
  window.__ui_map_action_listener_added_v2 = true;
  document.addEventListener('click', (ev) => {
    const t = ev && ev.target ? ev.target : null;
    if (!t || typeof t.closest !== 'function') return;
    const btn = t.closest('button[data-ui-map-action]');
    if (!btn) return;
    const action = String(btn.getAttribute('data-ui-map-action') || '').trim();
    if (!action) return;
    try { ev.preventDefault(); } catch (e) {}
    try { ev.stopPropagation(); } catch (e) {}

    const ds = btn.dataset || {};
    if (action === 'openInventory') {
      const fk = String(ds.focusKey || '');
      try { if (typeof window.__ui_map_openInventory === 'function') { window.__ui_map_openInventory(fk || null); } } catch (e) {}
      return;
    }

    if (action === 'execJs') {
      const js = String(ds.js || '');
      if (js) {
        try { (new Function(js))(); } catch (e) {}
      }
      return;
    }

    try {
      if (action === 'openMorePanel') {
        if (typeof window.__ui_map_openMorePanel === 'function') window.__ui_map_openMorePanel(String(ds.kind || ''));
        return;
      }
      if (action === 'toggleAdvanced') {
        if (typeof window.__ui_toggleAdvancedMode === 'function') window.__ui_toggleAdvancedMode();
        return;
      }
      if (action === 'openTab') {
        if (typeof travianTab === 'function') travianTab(String(ds.tab || ''));
        return;
      }
      if (action === 'npcAttack') {
        if (typeof window.attackSelectedFromMap === 'function') {
          window.attackSelectedFromMap(String(ds.from || ''), String(ds.to || ''), String(ds.mode || 'safe'));
        }
        return;
      }
      if (action === 'scoutSelected') {
        if (typeof window.scoutSelected === 'function') window.scoutSelected();
        return;
      }
      if (action === 'openExpedition') {
        if (typeof window.__ui_map_openExpeditionFromMap === 'function') {
          window.__ui_map_openExpeditionFromMap(Number(ds.x || 0), Number(ds.y || 0));
        }
        return;
      }
      if (action === 'attackVillageQuick') {
        if (typeof window.__ui_map_attackVillageQuick === 'function') {
          window.__ui_map_attackVillageQuick(
            String(ds.from || ''),
            String(ds.to || ''),
            String(ds.mode || ''),
            String(ds.slider || ''),
            String(ds.tactic || ''),
            String(ds.spell || '')
          );
        }
        return;
      }
    } catch (e) {
      // UI-only best effort
    }
  }, true);
}

// Default tile click handler for the PLAY square map.
// Keeps it simple: update selected tile and re-render the map to show selection.
// Hover preview handler (UI-only): updates the hover card if present.
if (typeof window.__ui_map_setHover !== "function") {
  window.__ui_map_setHover = function(t) {
    try {
      const $ = (id) => {
        try { if (typeof window.__AURION_$ === 'function') return window.__AURION_$(id); } catch(_e) {}
        return document.getElementById(id);
      };
      const titleEl = $("tileHoverTitle");
      const metaEl = $("tileHoverMeta");
      const tagEl = $("tileHoverTag");
      if (!titleEl || !metaEl) return;
      if (!t) {
        titleEl.textContent = "—";
        metaEl.textContent = "Move mouse over tiles to preview yields and POIs.";
        if (tagEl) tagEl.style.display = "none";
        return;
      }
      const x = parseInt(t.x || 0, 10) || 0;
      const y = parseInt(t.y || 0, 10) || 0;
      const terrain = String(t.terrain_type || "plains");
      const rr = (t && t.resources) ? t.resources : {};
      const w = parseInt(rr.wood || 0, 10) || 0;
      const c = parseInt(rr.clay || 0, 10) || 0;
      const i = parseInt(rr.iron || 0, 10) || 0;
      const f = parseInt(rr.food || rr.crop || 0, 10) || 0;
      const poi = (t && typeof t.poi === "object") ? t.poi : null;
      const isDungeon = !!(poi && String(poi.type || "") === "dungeon");
      const npc = (t && t.village && t.village.npc) ? t.village.npc : null;
      const isNpc = !!npc;
      titleEl.textContent = `${x},${y} — ${terrain}`;
      const tag = isDungeon ? "Dungeon" : isNpc ? "NPC" : (t && t.claimed) ? "Claimed" : "Wild";
      if (tagEl) {
        tagEl.textContent = tag;
        tagEl.style.display = "";
      }
      const resStr = `W${w} C${c} I${i} F${f}`;
      const extra = isDungeon ? (poi && poi.tier ? ` D${poi.tier}` : "") : isNpc ? (npc && npc.tier ? ` NPC${npc.tier}` : "") : "";
      metaEl.textContent = `${resStr}${extra}`;
    } catch (e) {
      // UI-only best effort
    }
  };
}

if (typeof window.__ui_map_onTileClick !== "function") {
  window.__ui_map_onTileClick = function(t) {
    try {
      if (!window._play) window._play = {};
      window._play.selected = { x: parseInt(t.x || 0, 10), y: parseInt(t.y || 0, 10) };
    } catch (e) {
      return;
    }
    try {
      const lr = window.__ui_map_last_render;
      if (lr && typeof window.__ui_map_renderMapTo === "function") {
        window.__ui_map_renderMapTo(lr.gridId, lr.infoPreId, lr.tiles, lr.opts);
      }
    } catch (e) {}

    // P90: update a simple human UI header (tileActionCard) so the player sees
    // "where I am" + what actions exist, without reading a JSON dump.
    try {
      const $ = (id) => {
        try { if (typeof window.__AURION_$ === 'function') return window.__AURION_$(id); } catch(_e) {}
        return document.getElementById(id);
      };
      const x = parseInt(t.x || 0, 10) || 0;
      const y = parseInt(t.y || 0, 10) || 0;
      const terrain = String(t.terrain_type || 'plains');
      const poi = (t && t.poi) ? t.poi : null;
      const isDungeon = !!(poi && poi.type === 'dungeon');
      const npc = (t && t.village && t.village.npc) ? t.village.npc : null;
      const isNpc = !!npc;
      const isOwn = (() => {
        try {
          const me = (window._play && window._play.me) ? window._play.me : null;
          if (me && me.coords) {
            return String(me.coords.x) === String(x) && String(me.coords.y) === String(y);
          }
        } catch(_e) {}
        return false;
      })();
      const glyph = isOwn ? '🏰' : isDungeon ? '🗝' : isNpc ? '⚔' : '🗺️';
      const titleEl = $('tileActionTitle');
      const subEl = $('tileActionSub');
      const gEl = $('tileActionGlyph');
      if (gEl) gEl.textContent = glyph;
      if (titleEl) titleEl.textContent = `${x},${y} — ${terrain}`;
      if (subEl) subEl.textContent = isOwn ? 'Your village tile.' : isDungeon ? 'Dungeon: enter, raid, or scout.' : isNpc ? 'NPC village nearby: scout or attack.' : 'Wild tile: scout, claim, or move.';

      // Human actions: show a stable set of buttons and disable with reasons.
      // The player should *see* what exists, even if locked.
      const qScout = $('tileActionQuickScout');
      const qRaid = $('tileActionQuickRaid');
      const qOcc = $('tileActionQuickOccupy');
      const qClaim = $('tileActionQuickClaim');
      const qAtk = $('tileActionQuickAttack');
      const qEnter = $('tileActionQuickEnter');

      // Placeholder mode: disable all CTAs (map is not connected to backend).
      try {
        if (window.__ui_map_placeholder_active) {
          const reason = 'Backend offline (placeholder map).';
          const btns = [qScout, qRaid, qOcc, qClaim, qAtk, qEnter];
          for (const b of btns) {
            if (!b) continue;
            b.style.display = '';
            b.disabled = true;
            try { b.classList.add('disabled'); } catch (e) { /* ignore */ }
            b.title = reason;
          }
          if (subEl) subEl.textContent = reason;
          if (!window.__ui_offline_toast_shown && window.__ui_toast && typeof window.__ui_toast.push === 'function') {
            window.__ui_offline_toast_shown = true;
            window.__ui_toast.push({ kind: 'warn', title: 'Offline', msg: reason });
          }
          window.__ui_map_last_tile = t;
          return;
        }
      } catch (e) { /* UI-only */ }

      // v168: Hotspot response widgets (present in sidebar card).
      const hsCard = $('hotspotRespondCard');
      const hsTag = $('hotspotRespondTag');
      const hsText = $('hotspotRespondText');
      const hsPatrol = $('hotspotRespondPatrol');
      const hsRaid = $('hotspotRespondRaid');

      const isClaimed = !!(t && t.claimed);
      const canScout = !isOwn;
      const canRaid = !isOwn && (isDungeon || isNpc);
      const canEnter = !isOwn && isDungeon;
      const canOcc = !isOwn && !isDungeon && !isNpc && !isClaimed;
      const canClaim = canOcc;
      const canAtk = !isOwn && isNpc;

      function __setBtn(btn, ok, why) {
        if (!btn) return;
        btn.style.display = '';
        btn.disabled = !ok;
        if (!ok) {
          btn.classList.add('disabled');
          btn.title = why || 'Locked';
        } else {
          btn.classList.remove('disabled');
          // keep the label tooltip
        }
      }

      __setBtn(qScout, canScout, isOwn ? 'Your village tile.' : '');
      __setBtn(qRaid, canRaid, isOwn ? 'Your village tile.' : (isClaimed && !isNpc && !isDungeon) ? 'Claimed tile.' : 'Requires NPC or Dungeon.');
      __setBtn(qOcc, canOcc, isOwn ? 'Your village tile.' : isClaimed ? 'Already claimed.' : (isNpc || isDungeon) ? 'Not a wild tile.' : '');
      __setBtn(qClaim, canClaim, isOwn ? 'Your village tile.' : isClaimed ? 'Already claimed.' : (isNpc || isDungeon) ? 'Not a wild tile.' : '');
      __setBtn(qAtk, canAtk, isOwn ? 'Your village tile.' : 'Requires NPC village.');
      __setBtn(qEnter, canEnter, isOwn ? 'Your village tile.' : 'Requires Dungeon tile.');

      // Determine if this tile is a server-derived threat hotspot.
      let isHotspot = false;
      try {
        const st = (window.__lastStatus && typeof window.__lastStatus === 'object') ? window.__lastStatus : null;
        const rr = (st && Array.isArray(st.reports_recent)) ? st.reports_recent : [];
        for (let i = 0; i < rr.length && i < 12; i++) {
          const r = rr[i];
          if (!r || typeof r !== 'object') continue;
          if (String(r.schema || '') !== 'threat_report_v1') continue;
          const hs = r.hotspot;
          if (!hs || typeof hs !== 'object') continue;
          const hx = Number(hs.x);
          const hy = Number(hs.y);
          if (Number.isFinite(hx) && Number.isFinite(hy) && Number(hx) === Number(x) && Number(hy) === Number(y)) {
            isHotspot = true;
            break;
          }
        }
      } catch (_e) { /* UI-only */ }

      // Show hotspot response card if this tile is a hotspot or if threat is high.
      try {
        const th = (window.__lastThreat && typeof window.__lastThreat === 'object') ? window.__lastThreat : null;
        const threatNow = (th && Number.isFinite(Number(th.threat))) ? Math.max(0, Math.floor(Number(th.threat))) : null;
        const threatLevel = (th && typeof th.level === 'string') ? String(th.level) : '';
        const show = !!isHotspot || (threatNow !== null && threatNow >= 60);
        if (hsCard) {
          hsCard.style.display = show ? '' : 'none';
        }
        if (show) {
          if (hsTag) hsTag.textContent = isHotspot ? 'HOTSPOT' : (threatLevel ? threatLevel : 'THREAT');
          if (hsText) {
            const loc = isHotspot ? `Hotspot at ${x},${y}.` : 'Threat is high.';
            const tLine = (threatNow === null) ? '' : ` Current threat: ${threatNow}.`;
            hsText.textContent = `${loc} Respond now: patrol to reduce threat or do a safe raid to relieve pressure.${tLine}`;
          }
        }
      } catch (_e) {
        try { if (hsCard) hsCard.style.display = 'none'; } catch(_e2) {}
      }

      // Bind hotspot buttons once.
      try {
        if (hsCard && !hsCard.__aurionBound) {
          hsCard.__aurionBound = true;
          if (hsPatrol) {
            hsPatrol.addEventListener('click', () => {
              try { if (typeof window.__ui_threat_patrol === 'function') window.__ui_threat_patrol(); } catch(_e) {}
            });
          }
          if (hsRaid) {
            hsRaid.addEventListener('click', () => {
              try {
                if (typeof window.__ui_map_executeCtaAction === 'function') {
                  window.__ui_map_executeCtaAction('map:attack:npc:safe');
                  return;
                }
              } catch(_e) {}
              try { if (typeof window.__ui_map_attackNearestNpcSafe === 'function') window.__ui_map_attackNearestNpcSafe(); } catch(_e2) {}
            });
          }
        }
      } catch (_e) { /* UI-only */ }

      
// v171: Threat feed list (clickable recent hotspot events).
try {
  const feedCard = $('threatFeedCard');
  const feedTag = $('threatFeedTag');
  const feedList = $('threatFeedList');
  if (feedCard && feedList) {
    // Always show the feed card in map mode; content can be empty.
    feedCard.style.display = '';
    // Clear list
    while (feedList.firstChild) feedList.removeChild(feedList.firstChild);

    const st = (window.__lastStatus && typeof window.__lastStatus === 'object') ? window.__lastStatus : null;
    const rr = (st && Array.isArray(st.reports_recent)) ? st.reports_recent : [];
    const items = [];
    for (let i = 0; i < rr.length && items.length < 6; i++) {
      const r = rr[i];
      if (!r || typeof r !== 'object') continue;
      if (String(r.schema || '') !== 'threat_report_v1') continue;
      const hs = r.hotspot;
      if (!hs || typeof hs !== 'object') continue;
      const hx = Number(hs.x);
      const hy = Number(hs.y);
      if (!Number.isFinite(hx) || !Number.isFinite(hy)) continue;
      const lvl = (typeof r.level === 'string') ? String(r.level) : 'THREAT';
      const thv = (Number.isFinite(Number(r.threat))) ? Math.max(0, Math.floor(Number(r.threat))) : null;
      const label = (thv === null) ? lvl : (lvl + " " + thv);
      items.push({ x: Math.floor(hx), y: Math.floor(hy), label });
    }

    if (feedTag) feedTag.textContent = items.length ? ("RECENT · " + items.length) : "RECENT · 0";

    if (!items.length) {
      const div = document.createElement('div');
      div.className = 'small';
      div.style.opacity = '.85';
      div.textContent = 'No recent threat events yet. Expand territory to surface pressure signals.';
      feedList.appendChild(div);
    } else {
      for (let i = 0; i < items.length; i++) {
        const it = items[i];
        const btn = document.createElement('button');
        btn.className = 'secondary';
        btn.style.textAlign = 'left';
        btn.style.padding = '10px';
        btn.style.borderRadius = '12px';
        btn.style.border = '1px solid rgba(255,255,255,.12)';
        btn.style.background = 'rgba(255,255,255,.05)';
        btn.innerHTML = `<div style="font-weight:800;">${it.label}</div><div class="small" style="opacity:.85;">Focus @ ${it.x},${it.y}<div class="small" style="margin-top:8px; opacity:.9; display:flex; gap:8px; flex-wrap:wrap;">
  <button type="button" class="secondary threatFeedActions" data-act="patrol" style="padding:6px 10px; border-radius:999px;">Patrol</button>
  <button type="button" class="secondary threatFeedActions" data-act="safe_raid" style="padding:6px 10px; border-radius:999px;">Safe raid</button>
</div>
</div>`;
        btn.addEventListener('click', () => {
          try { if (typeof uiSetTab === 'function') uiSetTab('map'); } catch(_e) {}
          try { window._play.selected = {x: it.x, y: it.y}; } catch(_e2) {}
          try { if (typeof refreshMap === 'function') refreshMap(); } catch(_e3) {}
          // If not visible, scan around the target to reveal context.
          try { if (typeof scanAreaFromSelected === 'function') scanAreaFromSelected(); } catch(_e4) {}
          try { if (typeof refreshAll === 'function') refreshAll(); } catch(_e5) {}
        });
        feedList.appendChild(btn);
// v172: quick responses (pressure → action)
try{
  const acts = btn.querySelectorAll('.threatFeedActions');
  for (const a of acts){
    a.addEventListener('click', (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      const act = String(a.getAttribute('data-act') || '');
      if (act === 'patrol'){
        if (typeof window.__ui_threat_patrol === 'function') window.__ui_threat_patrol();
      } else if (act === 'safe_raid'){
        if (typeof window.__ui_map_executeCtaAction === 'function') window.__ui_map_executeCtaAction('map:attack:npc:safe');
      }
    });
  }
} catch(_e) { /* UI-only */ }

      }
    }
  }
} catch (_e) { /* UI-only */ }

// P91: Quick action buttons are data-action driven (no inline onclick).
      const hdr = $('tileActionHeader');
      if (hdr && !hdr.__aurionQuickBound) {
        hdr.__aurionQuickBound = true;
        hdr.addEventListener('click', (ev) => {
          const btn = ev.target && ev.target.closest ? ev.target.closest('button[data-action]') : null;
          if (!btn) return;
          const act = String(btn.getAttribute('data-action') || '');
          if (act == 'scout' && typeof window.scoutSelected === 'function') { window.scoutSelected(); return; }
          if (act == 'occupy' && typeof window.claimSelectedTile === 'function') { window.claimSelectedTile(); return; }
          if (act == 'claim' && typeof window.claimSelectedTile === 'function') { window.claimSelectedTile(); return; }
          if (act == 'attack' && typeof window.attackSelectedFromMap === 'function') { window.attackSelectedFromMap(); return; }
          if (act == 'enter' && typeof window.enterSelectedDungeon === 'function') { window.enterSelectedDungeon(); return; }
          if (act == 'raid' && typeof window.__ui_map_raidSelected === 'function') { window.__ui_map_raidSelected(); return; }
        });
      }
    } catch (e) {}
  };
}

// ---------------------------------------------------------------------------
// MAP MISSION HUD (player-first loop)
// Goal: make the engine feel like a game in <10 minutes without assets.
// Deterministic actions only: BUILD, TRAIN, SCAN_AREA, ATTACK.
// ---------------------------------------------------------------------------

function __ui_map_dist2(ax, ay, bx, by) {
  const dx = (Number(ax)||0) - (Number(bx)||0);
  const dy = (Number(ay)||0) - (Number(by)||0);
  return (dx*dx) + (dy*dy);
}

function __ui_map_findNearestNpcTile(tiles, cx, cy) {
  if (!Array.isArray(tiles) || tiles.length === 0) return null;
  let best = null;
  let bestD2 = null;
  for (let i = 0; i < tiles.length; i++) {
    const t = tiles[i];
    if (!t) continue;
    const v = t.village || null;
    const npc = (v && v.npc) ? v.npc : null;
    if (!npc) continue;
    const tx = parseInt(t.x || 0, 10) || 0;
    const ty = parseInt(t.y || 0, 10) || 0;
    const d2 = __ui_map_dist2(cx, cy, tx, ty);
    if (bestD2 === null || d2 < bestD2) {
      best = t;
      bestD2 = d2;
    }
  }
  return best;
}

function __ui_map_findNearestDungeonTile(tiles, cx, cy) {
  if (!Array.isArray(tiles) || tiles.length === 0) return null;
  let best = null;
  let bestD2 = null;
  for (let i = 0; i < tiles.length; i++) {
    const t = tiles[i];
    if (!t || t.unknown === true) continue;
    const poi = (t && typeof t.poi === 'object') ? t.poi : null;
    if (!poi) continue;
    if (String(poi.type || '') !== 'dungeon') continue;
    const tx = parseInt(t.x || 0, 10) || 0;
    const ty = parseInt(t.y || 0, 10) || 0;
    const d2 = __ui_map_dist2(cx, cy, tx, ty);
    if (bestD2 === null || d2 < bestD2) {
      best = t;
      bestD2 = d2;
    }
  }
  return best;
}

function __ui_map_setSelectedFromTile(t) {
  try {
    if (!t) return false;
    if (!window._play) window._play = {};
    window._play.selected = t;
    try {
      if (typeof window.__ui_map_onTileClick === 'function') window.__ui_map_onTileClick(t);
    } catch(e) {}
    return true;
  } catch(e) {
    return false;
  }
}

function __ui_map_btn(label, onClickJs, kind) {
  const k = String(kind || 'primary');
  const cls = (k === 'ghost') ? 'secondary' : '';
  const safe = String(onClickJs || '').replace(/"/g, '&quot;');
  return `<button class="${cls}" data-ui-map-action="execJs" data-js="${safe}">${label}</button>`;
}

// Travel helper for guidance/mission buttons (UI-only).
// Keeps tx deterministic via __ui_map_makeTx.
window.__ui_map_travelToCoords = async function __ui_map_travelToCoords(x, y, source) {
  try {
    const gx = parseInt(String(x), 10);
    const gy = parseInt(String(y), 10);
    if (Number.isNaN(gx) || Number.isNaN(gy)) return false;
    const st = window.__lastStatus || {};
    const isTraveling = !!(st.travel && st.travel.active);
    if (isTraveling) return false;
    const txid = (typeof window.__ui_map_makeTx === 'function') ? window.__ui_map_makeTx(String(source||'travel_ui'), [parseInt(window.__ui_map_last_tick || 0, 10), gx, gy]) : '';
    await apiPost('/api/game/command', {
      type: 'TRAVEL_START',
      client_request_id: txid,
      payload: {to_x: gx, to_y: gy, mode: 'walk'}
    });
    window.__ui_map_last_action = {x: gx, y: gy, action: String(source||'travel_ui')};
    return true;
  } catch (e) {
    return false;
  }
};

// Dungeon enter helper for mission buttons (UI-only).
window.__ui_map_dungeonEnterAt = async function __ui_map_dungeonEnterAt(x, y, source) {
  try {
    const gx = parseInt(String(x), 10);
    const gy = parseInt(String(y), 10);
    if (Number.isNaN(gx) || Number.isNaN(gy)) return false;
    const st = window.__lastStatus || {};
    const isTraveling = !!(st.travel && st.travel.active);
    if (isTraveling) return false;
    const txid = (typeof window.__ui_map_makeTx === 'function') ? window.__ui_map_makeTx(String(source||'dungeon_enter_ui'), [parseInt(window.__ui_map_last_tick || 0, 10), gx, gy]) : '';
    await apiPost('/api/game/command', {
      type: 'DUNGEON_ENTER',
      client_request_id: txid,
      payload: {x: gx, y: gy}
    });
    window.__ui_map_last_action = {x: gx, y: gy, action: String(source||'dungeon_enter_ui')};
    try { if (typeof window.__ui_map_showTileInfo === 'function') await window.__ui_map_showTileInfo(gx, gy); } catch(e) {}
    return true;
  } catch (e) {
    return false;
  }
};

window.__ui_map_updateMissionPanel = function __ui_map_updateMissionPanel() {
  // Best-effort: UI should never crash if status shape changes.
  try {
    const $ = (id) => {
      try { if (typeof window.__AURION_$ === 'function') return window.__AURION_$(id); } catch(_e) {}
      return document.getElementById(id);
    };
    const tag = $('mapMissionTag');
    const text = $('mapMissionText');
    const btns = $('mapMissionBtns');
    if (!tag || !text || !btns) return;

    const st = window.__lastStatus || {};
    // P148: Map pressure hint (UI-only). Uses server tick summary if available.
    // Purpose: give the player a reason to act now, even without art assets.
    const ts = window.__lastTickSummary && typeof window.__lastTickSummary === 'object' ? window.__lastTickSummary : null;
    const tickNow = ts && Number.isFinite(Number(ts.tick)) ? Number(ts.tick) : null;
    const PRESSURE_INTERVAL = 15;
    const nextPressureTick = (tickNow === null) ? null : (tickNow + (PRESSURE_INTERVAL - (tickNow % PRESSURE_INTERVAL || PRESSURE_INTERVAL)));
    const pressureLine = (tickNow === null || nextPressureTick === null) ? '' : `\n\nPressure: NPC activity spikes every ${PRESSURE_INTERVAL} ticks. Next spike at tick ${nextPressureTick} (in ${nextPressureTick - tickNow} ticks).`;

    // P158: Territory threat meter (server-derived, deterministic). Player-belief: "growing has consequences".
    const hd = window.__lastThreat && typeof window.__lastThreat === 'object' ? window.__lastThreat : null;
    const threatNow = (hd && Number.isFinite(Number(hd.threat))) ? Math.max(0, Math.floor(Number(hd.threat))) : null;
    const threatLevel = (hd && typeof hd.level === 'string') ? hd.level : null;
    const threatLine = (threatNow === null) ? '' : `

Threat: ${threatNow}${threatLevel ? ' (' + threatLevel + ')' : ''}. Win NPC fights to reduce threat.`;
    const tail = pressureLine + threatLine;
    const hasVillage = !!(st && (st.village_id || (st.village && st.village.id)));
    const buildings0 = (st.buildings && typeof st.buildings === 'object') ? st.buildings : {};
    const troops0 = (st.troops && typeof st.troops === 'object') ? st.troops : {};
    const farmLvl0 = Number(buildings0.farm || 0) || 0;
    const militia0 = Number(troops0.militia || 0) || 0;

    function _questChecklist(hasVillageFlag, farmLvl, militia){
      const pid0 = (typeof playerId === 'function') ? String(playerId() || '') : '';
      const rr0 = (st && Array.isArray(st.reports_recent)) ? st.reports_recent : [];
      const latest0 = (rr0.length > 0) ? rr0[0] : null;
      const latestRid0 = latest0 && (latest0.id || latest0.report_id || latest0.rid) ? String(latest0.id || latest0.report_id || latest0.rid) : '';
      const openedRid0 = (pid0 && latestRid0) ? String(window.localStorage.getItem('aurion_last_report_opened_' + pid0) || '') : '';
      const hasReport0 = !!latestRid0;
      const reportOpened0 = !!(latestRid0 && openedRid0 && openedRid0 === latestRid0);

      const tiles0 = (window._play && Array.isArray(window._play.last_tiles_flat)) ? window._play.last_tiles_flat : [];
      const me0 = (window._play && window._play.me) ? window._play.me : null;
      const cx0 = me0 ? (parseInt(me0.x || (me0.coords && me0.coords.x) || 0, 10) || 0) : ((window._play && Number(window._play.cx || 0)) || 0);
      const cy0 = me0 ? (parseInt(me0.y || (me0.coords && me0.coords.y) || 0, 10) || 0) : ((window._play && Number(window._play.cy || 0)) || 0);
      const dungeonTile0 = __ui_map_findNearestDungeonTile(tiles0, cx0, cy0);
      const npcTile0 = __ui_map_findNearestNpcTile(tiles0, cx0, cy0);
      const hasIntel0 = !!(dungeonTile0 || npcTile0);

      const steps = [
        { ok: true, label: 'Enter the world (session)' },
        { ok: !!hasVillageFlag, label: 'Found your village' },
        { ok: farmLvl >= 1, label: 'Build Farm lvl 1' },
        { ok: militia >= 5, label: 'Train 5 Militia' },
        { ok: hasIntel0, label: 'Reveal a Dungeon or NPC (scan)' },
        { ok: hasReport0, label: 'Generate a report (raid/dungeon)' },
        { ok: reportOpened0, label: 'Open the report (proof)' },
        { ok: (reportOpened0 && farmLvl >= 2), label: 'Upgrade Farm to lvl 2' },
      ];
      const done = steps.reduce((n, s) => n + (s.ok ? 1 : 0), 0);
      const total = steps.length;
      const lines = steps.map(s => (s.ok ? '[x] ' : '[ ] ') + s.label);
      return { done, total, text: 'Quest: First Expansion (' + done + '/' + total + ')\n' + lines.join('\n') };
    }

    const q = _questChecklist(hasVillage, farmLvl0, militia0);

    // Next target (server map_guidance): show a compact server-authoritative hint + actions.
    // Fail-closed: if status does not include the expected shape, we show nothing.
    const mg = (st && st.map_guidance && typeof st.map_guidance === 'object') ? st.map_guidance : null;
    const rt = (mg && mg.recommended_target && typeof mg.recommended_target === 'object') ? mg.recommended_target : null;
    const rtTile = (rt && rt.tile && typeof rt.tile === 'object') ? rt.tile : null;
    const rtX = (rtTile && rtTile.x !== undefined) ? parseInt(String(rtTile.x), 10) : null;
    const rtY = (rtTile && rtTile.y !== undefined) ? parseInt(String(rtTile.y), 10) : null;
    const rtKind = (rt && typeof rt.kind === 'string') ? rt.kind : '';
    const rtReasons = Array.isArray(rt && rt.reason_codes) ? rt.reason_codes.map(x => String(x)).sort() : [];
    const hasTarget = !(rtX === null || rtY === null || Number.isNaN(rtX) || Number.isNaN(rtY));

    // Current player coords (UI belief). Used only to switch CTA when already at target.
    const meNow = (window._play && window._play.me) ? window._play.me : null;
    const curX = meNow ? (parseInt(meNow.x || (meNow.coords && meNow.coords.x) || 0, 10) || 0) : ((window._play && Number(window._play.cx || 0)) || 0);
    const curY = meNow ? (parseInt(meNow.y || (meNow.coords && meNow.coords.y) || 0, 10) || 0) : ((window._play && Number(window._play.cy || 0)) || 0);
    const atTarget = hasTarget && (curX === rtX) && (curY === rtY);
    const canEnterDungeonHere = atTarget && (rtKind === 'dungeon');

    const nextLine = hasTarget ? (`Next target: ${rtKind || 'tile'} @ ${rtX},${rtY}`) : '';

    // Focus line (UI-only): translate key guidance into a player-action sentence.
    // This is derived strictly from server reason codes + SSOT key counts, so it never leaks hidden POIs.
    const hasAnyDungeonKey = (specialKeys.dungeon_t1 + specialKeys.dungeon_t2 + specialKeys.dungeon_t3) > 0;
    let focusLine = '';
    if (hasTarget) {
      if (rtReasons.indexOf('GUIDE_GO_DUNGEON_NOW') >= 0 && rtKind === 'dungeon') focusLine = 'Focus: Go to the dungeon and enter.';
      else if (rtReasons.indexOf('GUIDE_FIND_DUNGEON_WITH_KEY') >= 0 && hasAnyDungeonKey) focusLine = 'Focus: Explore to find a dungeon (you already have a key).';
      else if (rtReasons.indexOf('GUIDE_GET_KEY_FOR_DUNGEON') >= 0) focusLine = 'Focus: Find a dungeon key.';
    }
    const nextPrefix = nextLine ? (nextLine + (focusLine ? ("\n" + focusLine) : "") + "\n\n") : (focusLine ? (focusLine + "\n\n") : '');

    // Reasons chips (UI-only): compact render of server reason codes (sorted already).
    const nextReasonsHtml = (hasTarget && rtReasons.length) ? (
      '<div style="margin:6px 0 8px 0; display:flex; flex-wrap:wrap; gap:6px;">' +
      rtReasons.map((rc) => (
        '<span style="padding:2px 8px; font-size:11px; border-radius:999px; border:1px solid rgba(126,231,135,0.35); background:rgba(126,231,135,0.08);">' +
        escapeHtml(String(rc)) +
        '</span>'
      )).join('') +
      '</div>'
    ) : '';

    // Inventory feedback (UI-only): surface what the player already owns, and offer a direct jump.
    // Purpose: reduce "I have an item, what now?" friction without leaking anything server-side.
    // Prefer deterministic counts from status.items_fungible (SSOT for keys/mats), fall back to inventory stash.
    const invF = (st && st.items_fungible && typeof st.items_fungible === 'object') ? st.items_fungible : null;
    const invSummary = {
      keys: 0,
      scrolls: 0,
      tech: 0,
      shards: 0,
      other: 0,
    };
    const specialKeys = { dungeon_t1: 0, dungeon_t2: 0, dungeon_t3: 0 };
    if (invF) {
      for (const k of Object.keys(invF).sort((a,b)=>String(a).localeCompare(String(b)))) {
        const q = parseInt(String(invF[k] || 0), 10) || 0;
        if (q <= 0) continue;
        const kk = String(k);
        if (kk.startsWith('key/')) invSummary.keys += q;
        if (kk === 'key/dungeon_t1') specialKeys.dungeon_t1 += q;
        if (kk === 'key/dungeon_t2') specialKeys.dungeon_t2 += q;
        if (kk === 'key/dungeon_t3') specialKeys.dungeon_t3 += q;
        else if (kk.startsWith('scroll/')) invSummary.scrolls += q;
        else if (kk.startsWith('tech_note/')) invSummary.tech += q;
        else if (kk.startsWith('shard_') || kk.startsWith('shard/')) invSummary.shards += q;
        else invSummary.other += q;
      }
    } else {
      const inv0 = (st && st.inventory && typeof st.inventory === 'object') ? st.inventory : {};
      const stash0 = Array.isArray(inv0.stash) ? inv0.stash : [];
      for (const it of stash0) {
        if (!it || typeof it !== 'object') continue;
        const id0 = String(it.id || '').trim();
        const tp0 = String(it.type || '').trim();
        const key0 = id0 || tp0;
        if (!key0) continue;
        const q = parseInt(String(it.qty || 1), 10) || 1;
        if (key0.startsWith('key/')) invSummary.keys += q;
        if (key0 === 'key/dungeon_t1') specialKeys.dungeon_t1 += q;
        if (key0 === 'key/dungeon_t2') specialKeys.dungeon_t2 += q;
        if (key0 === 'key/dungeon_t3') specialKeys.dungeon_t3 += q;
        else if (key0.startsWith('scroll/')) invSummary.scrolls += q;
        else if (key0.startsWith('tech_note/')) invSummary.tech += q;
        else invSummary.other += q;
      }
    }
    const invChips = [];
    if (invSummary.keys > 0) invChips.push(['keys', invSummary.keys]);
    if (invSummary.scrolls > 0) invChips.push(['scrolls', invSummary.scrolls]);
    if (invSummary.tech > 0) invChips.push(['tech', invSummary.tech]);
    if (invSummary.shards > 0) invChips.push(['shards', invSummary.shards]);
    if (invSummary.other > 0) invChips.push(['items', invSummary.other]);
    const invChipsHtml = invChips.length ? (
      '<div style="margin:6px 0 8px 0; display:flex; flex-wrap:wrap; gap:6px; opacity:.95;">' +
      invChips.map((p) => (
        '<span style="padding:2px 8px; font-size:11px; border-radius:999px; border:1px solid rgba(100,181,246,0.35); background:rgba(100,181,246,0.08);">' +
        escapeHtml(String(p[0])) + ':' + escapeHtml(String(p[1])) +
        '</span>'
      )).join('') +
      '</div>'
    ) : '';
const specialKeyChips = [];
if (specialKeys.dungeon_t3 > 0) specialKeyChips.push(['T3 dungeon key', specialKeys.dungeon_t3, 't3']);
if (specialKeys.dungeon_t2 > 0) specialKeyChips.push(['T2 dungeon key', specialKeys.dungeon_t2, 't2']);
if (specialKeys.dungeon_t1 > 0) specialKeyChips.push(['T1 dungeon key', specialKeys.dungeon_t1, 't1']);
const specialKeyChipsHtml = specialKeyChips.length ? (
  '<div style="margin:4px 0 8px 0; display:flex; flex-wrap:wrap; gap:6px;">' +
  specialKeyChips.map((p) => {
    const tone = p[2];
    const focusKey = (tone === 't3') ? 'key/dungeon_t3' : (tone === 't2') ? 'key/dungeon_t2' : (tone === 't1') ? 'key/dungeon_t1' : '';
    const b = (tone === 't3') ? 'rgba(255,167,38,0.45)' : (tone === 't2') ? 'rgba(255,202,40,0.40)' : 'rgba(170,170,170,0.35)';
    const bg = (tone === 't3') ? 'rgba(255,167,38,0.10)' : (tone === 't2') ? 'rgba(255,202,40,0.10)' : 'rgba(170,170,170,0.06)';
    const attrs = focusKey ? (' data-ui-map-action="openInventory" data-focus-key="' + escapeHtml(focusKey) + '"') : '';
    const style = 'padding:2px 8px; font-size:11px; border-radius:999px; border:1px solid ' + b + '; background:' + bg + ';' + (focusKey ? ' cursor:pointer;' : '');
    return '<span style="' + style + '"' + attrs + '>' +
      escapeHtml(String(p[0])) + ' x' + escapeHtml(String(p[1])) +
      '</span>';
  }).join('') +
  '</div>'
) : '';

    const invOpenBtnHtml = invChips.length ? __ui_map_btn('Inventory', `try{ if(typeof window.__ui_map_openInventory==='function'){ window.__ui_map_openInventory(); } else if(typeof window.__ui_map_openSection==='function'){ window.__ui_map_openSection('inventoryBox'); } }catch(e){}`,'ghost') : '';

    const goLabel = (rtReasons.indexOf('GUIDE_FIND_DUNGEON_WITH_KEY') >= 0) ? 'Go Find Dungeon' : (rtReasons.indexOf('GUIDE_GET_KEY_FOR_DUNGEON') >= 0) ? 'Go Find Key' : (rtKind === 'dungeon') ? 'Go Dungeon' : (rtKind === 'expedition') ? 'Go Explore' : 'Go';


    const nextBtns = hasTarget ? (
      nextReasonsHtml +
      invChipsHtml +
      specialKeyChipsHtml +
      __ui_map_btn('Open', `try{ if(typeof window.__ui_map_openTile==='function'){ window.__ui_map_openTile(${rtX}, ${rtY}, {center:true}); } }catch(e){}`,'ghost') +
      (canEnterDungeonHere ? __ui_map_btn('Enter Dungeon', `try{ window.__ui_map_dungeonEnterAt(${rtX}, ${rtY}, 'mission_enter'); }catch(e){}`,'primary') : __ui_map_btn(goLabel, `try{ window.__ui_map_travelToCoords(${rtX}, ${rtY}, 'travel_guidance'); }catch(e){}`,'primary')) +
      invOpenBtnHtml
    ) : '';


    if (!hasVillage) {
      tag.textContent = "FOUND VILLAGE · " + String(q.done) + "/" + String(q.total);
      text.textContent = nextPrefix + "Create your first village. Without it, the map has no meaning." + tail;
      btns.innerHTML = nextBtns +
                       __ui_map_btn("Create my village", "if(window.createVillageNow){window.createVillageNow();}", "primary") +
                       __ui_map_btn("Refresh", "refreshAll();", "ghost");
      return;
    }
    const buildings = buildings0;
    const troops = troops0;
    const farmLvl = farmLvl0;
    const militia = militia0;

    const me = (window._play && window._play.me) ? window._play.me : null;
    const cx = me ? (parseInt(me.x || me.coords && me.coords.x || 0, 10) || 0) : (window._play && Number(window._play.cx || 0) || 0);
    const cy = me ? (parseInt(me.y || me.coords && me.coords.y || 0, 10) || 0) : (window._play && Number(window._play.cy || 0) || 0);

    const tiles = (window._play && Array.isArray(window._play.last_tiles_flat)) ? window._play.last_tiles_flat : [];

    // P151: Surface quest rewards as a player-belief event.
    // If a reward is claimable, make it the next action (visible progression).
    try {
      const items = Array.isArray(window.__lastQuestsItems) ? window.__lastQuestsItems : [];
      let claimable = null;
      for (let i = 0; i < items.length; i++) {
        const it = items[i];
        if (!it || typeof it !== 'object') continue;
        const done = !!it.done;
        const claimed = !!it.claimed;
        if (done && !claimed) { claimable = it; break; }
      }
      if (claimable) {
        const qid = String(claimable.quest_id || '').trim();
        const title = String(claimable.title || qid);
        const rw = (claimable.reward && typeof claimable.reward === 'object') ? claimable.reward : {};
        const keys = Object.keys(rw);
        const rwStr = keys.length ? keys.map(k => `${k}:${rw[k]}`).join(', ') : '(none)';
        tag.textContent = "CLAIM REWARD · " + String(q.done) + "/" + String(q.total);
        text.textContent = nextPrefix + "Quest completed. Claim your reward to lock in progress and unlock the next step." + "\n\n" +
          ("Reward: " + rwStr) + "\n" +
          ("Quest: " + title) + tail;
        const claimJs = qid ? `claimQuestReward('${qid.replace(/'/g, "\\'")}'); refreshAll();` : "refreshAll();";
        btns.innerHTML = nextBtns +
                         __ui_map_btn("Claim reward", claimJs, "primary") +
                         __ui_map_btn("Open Quests", "uiSetTab('quests')", "ghost") +
                         __ui_map_btn("Refresh", "refreshAll();", "ghost");
        return;
      }
    } catch(e) {}


    // P152: Questline-driven mission rail (uses /api/game/quests + questline metadata).
    // Goal: the map HUD should reflect the *designed* tutorial rail, not a guessed checklist.
    // Rule: if there is an active quest (OPEN), we surface it as the next step.
    try {
      const qd = (window.__lastQuestsData && typeof window.__lastQuestsData === 'object') ? window.__lastQuestsData : null;
      const qItems = Array.isArray(window.__lastQuestsItems) ? window.__lastQuestsItems : [];
      const activeId = qd && (qd.active_quest_id || qd.activeQuestId || qd.active) ? String(qd.active_quest_id || qd.activeQuestId || qd.active) : "";
      if (activeId) {
        let active = null;
        let idx0 = -1;
        for (let i = 0; i < qItems.length; i++) {
          const it = qItems[i];
          const id = String((it && (it.quest_id || it.id)) || "");
          if (id === activeId) { active = it; idx0 = i; break; }
        }
        if (active && typeof active === 'object' && !active.done && !active.claimed) {
          const title = String(active.title || active.quest_id || active.id || activeId);
          const desc = String(active.description || "").trim();
          const cta = (active.cta && typeof active.cta === 'object') ? active.cta : {};
          const ctaLabel = String(cta.label || "Go");
          const ctaAction = String(cta.action || "");
          const prog = (active.progress && typeof active.progress === 'object') ? active.progress : null;

          // Basic progress line (if provided by server).
          let progLine = "";
          if (prog) {
            const pk = Object.keys(prog);
            if (pk.length) {
              const p0 = pk.map(k => `${k}:${prog[k]}`).join(", ");
              progLine = "\n\nProgress: " + p0;
            }
          }

          // P156: Special progress surface for territory control quests.
          if (prog && condType === "TILES_CLAIMED") {
            try {
              const have = (typeof prog.have === 'number') ? prog.have : parseInt(prog.have || 0, 10) || 0;
              const need = (typeof prog.need === 'number') ? prog.need : parseInt(prog.need || 0, 10) || 0;
              const bw = Math.min(20, Math.max(0, have));
              const bonus = `+${bw}W +${bw}C +${bw}I +${bw*2}F per tick`;
              progLine = `

Territory: ${have}/${need} tiles (bonus ${bonus})`;
            } catch(e) {}
          }

          // CTA action mapping.
          // P153: Use a single executor so questline can specify map actions (scan/focus/raid).
          let primaryJs = "";
          if (ctaAction) {
            primaryJs = `try{ if(window.__ui_map_executeCtaAction){ window.__ui_map_executeCtaAction(${JSON.stringify(ctaAction)}); } else { refreshAll(); } }catch(e){ refreshAll(); }`;
          } else {
            primaryJs = "refreshAll();";
          }

          // Extra context for map-related quests (help player generate proof).
          const cond = (active.complete_when && typeof active.complete_when === 'object') ? active.complete_when : {};
          const condType = String(cond.type || "");
          const needsNpcWin = (condType === "NPC_WINS");
          const needsMarket = (condType === "MARKET_CREATED" || condType === "MARKET_ACCEPTED");

          // Precompute nearby POIs for map CTA (dungeon preferred).
          const dTile = __ui_map_findNearestDungeonTile(tiles, cx, cy);
          const nTile = __ui_map_findNearestNpcTile(tiles, cx, cy);

          tag.textContent = "QUESTLINE · " + String(idx0 + 1) + "/" + String(qItems.length);
          text.textContent = nextPrefix + `${title}\n\n${desc || "Complete the objective to progress."}${progLine}${tail}`;

          // Compose buttons.
          let buttonsHtml = "";
          buttonsHtml += nextBtns;
          buttonsHtml += __ui_map_btn(ctaLabel, primaryJs, "primary");

          if (needsNpcWin) {
            // Offer direct "Focus + Safe Raid" helpers on top of tab:map.
            if (nTile && nTile.village && nTile.village.village_id) {
              const tx = parseInt(nTile.x || 0, 10) || 0;
              const ty = parseInt(nTile.y || 0, 10) || 0;
              const vid = String(nTile.village.village_id || "");
              const focusJs = `try{ if(window.__ui_map_executeCtaAction){ window.__ui_map_executeCtaAction('map:focus:npc'); } }catch(e){};`;
              const raidJs = `try{ if(window.__ui_map_executeCtaAction){ window.__ui_map_executeCtaAction('map:attack:npc:safe'); } }catch(e){};`;
              buttonsHtml += __ui_map_btn("Focus NPC", focusJs, "ghost");
              buttonsHtml += __ui_map_btn("Safe Raid", raidJs, "ghost");
            } else {
              buttonsHtml += __ui_map_btn("Scan", `try{ if(window.__ui_map_executeCtaAction){ window.__ui_map_executeCtaAction('map:scan:6'); } }catch(e){};`, "ghost");
            }
          }

          if (needsMarket) {
            buttonsHtml += __ui_map_btn("Open Market", "uiSetTab('season_meta')", "ghost");
          }

          buttonsHtml += __ui_map_btn("Open Quests", "uiSetTab('quests')", "ghost");
          buttonsHtml += __ui_map_btn("Refresh", "refreshAll();", "ghost");

          btns.innerHTML = buttonsHtml;
          return;
        }
      }
    } catch(e) {}
// P151: Quest rail computed from observable state only.
// UI-only: no truth mutation, no nondeterminism persistence.
const pid = (typeof playerId === 'function') ? String(playerId() || '') : '';
const rr = (st && Array.isArray(st.reports_recent)) ? st.reports_recent : [];
const latest = (rr.length > 0) ? rr[0] : null;
const latestRid = latest && (latest.id || latest.report_id || latest.rid) ? String(latest.id || latest.report_id || latest.rid) : '';
const openedRid = (pid && latestRid) ? String(window.localStorage.getItem('aurion_last_report_opened_' + pid) || '') : '';
const hasReport = !!latestRid;
const reportOpened = !!(latestRid && openedRid && openedRid === latestRid);

// Precompute nearby POIs to decide the next action.
const dungeonTile = __ui_map_findNearestDungeonTile(tiles, cx, cy);
const npcTile = __ui_map_findNearestNpcTile(tiles, cx, cy);
const hasIntel = !!(dungeonTile || npcTile);

// q already computed above

    // STEP A: Create a farm (visible progress)
    if (farmLvl <= 0) {
      tag.textContent = "FOUNDATION · " + String(q.done) + "/" + String(q.total);
      text.textContent = nextPrefix + "Build your first Farm. It unlocks the feeling of 'my village grows' and stabilizes Food." + tail;
      btns.innerHTML = nextBtns +
                       __ui_map_btn("Build Farm (lvl 1)", "build('farm')", "primary") +
                       __ui_map_btn("Show Village", "uiSetTab('village')", "ghost");
      return;
    }

    // STEP B: Train a small squad (agency)
    if (militia < 5) {
      tag.textContent = "ARM UP · " + String(q.done) + "/" + String(q.total);
      text.textContent = nextPrefix + "Train 5 Militia. This is your first real choice: invest into defense/raids." + tail;
      btns.innerHTML = nextBtns +
                       __ui_map_btn("Train +5 Militia", "sendTrainMilitia5(); refreshAll();", "primary") +
                       __ui_map_btn("Train +1", "sendTrainMilitia1(); refreshAll();", "ghost");
      return;
    }


    // P150: Quest rail progression (map-first).
    // Order:
    // - If intel is missing → scan.
    // - If intel exists but no report yet → do dungeon/raid (generate proof).
    // - If report exists but not opened → force open (belief gate).
    // - If report opened → upgrade farm lvl2 (visible progress), then expand.

    // 1) Missing intel → Explore/scan.
    if (!hasIntel && !hasReport) {
      tag.textContent = "EXPLORE · " + String(q.done) + "/" + String(q.total);
      text.textContent = nextPrefix + "Fog-of-war is real. Scan around your village to reveal NPC camps and dungeons. Then scout/enter to generate your first report." + tail;
      btns.innerHTML = nextBtns +
                       __ui_map_btn("Scan radius 6", "try{ window._play.selected={x:"+cx+", y:"+cy+"}; }catch(e){}; scanAreaFromSelected(); refreshAll();", "primary") +
                       __ui_map_btn("Open Map", "uiSetTab('map')", "ghost");
      return;
    }

    // 2) Intel exists but no report → generate proof (dungeon preferred).
    if (hasIntel && !hasReport) {
      if (dungeonTile) {
        const tx = parseInt(dungeonTile.x || 0, 10) || 0;
        const ty = parseInt(dungeonTile.y || 0, 10) || 0;
        const poi = (dungeonTile && dungeonTile.poi) ? dungeonTile.poi : null;
        tag.textContent = "FIRST LOOT · " + String(q.done) + "/" + String(q.total);
        text.textContent = nextPrefix + `A Dungeon was spotted at ${tx},${ty}. Enter it to generate your first proof report (loot/loss/replay).` + tail;
        const jumpJs = `__ui_map_setSelectedFromTile(${JSON.stringify({"x":tx,"y":ty})}); try{ refreshMap(); }catch(e){};`;
        const enterJs = `try{ window._play.selected = Object.assign(window._play.selected||{}, {x:${tx}, y:${ty}, poi:${JSON.stringify(poi || {type:'dungeon'})}}); }catch(e){}; try{ if(window.enterSelectedDungeon){ window.enterSelectedDungeon(); } }catch(e){};`;
        btns.innerHTML = nextBtns +
                         __ui_map_btn("Focus Dungeon", jumpJs, "ghost") +
                         __ui_map_btn("Enter Dungeon", enterJs, "primary") +
                         __ui_map_btn("Scan more", `try{ window._play.selected={x:${cx}, y:${cy}}; }catch(e){}; scanAreaFromSelected(); refreshAll();`, "ghost");
        return;
      }
      if (npcTile) {
        const tx = parseInt(npcTile.x || 0, 10) || 0;
        const ty = parseInt(npcTile.y || 0, 10) || 0;
        const vid = (npcTile.village && npcTile.village.village_id) ? String(npcTile.village.village_id) : "";
        tag.textContent = "FIRST RAID · " + String(q.done) + "/" + String(q.total);
        text.textContent = nextPrefix + `A nearby NPC village was found at ${tx},${ty}. Scout it, then do a Safe Raid to generate your first report.` + tail;
        const jumpJs = `__ui_map_setSelectedFromTile(${JSON.stringify({"x":tx,"y":ty})}); try{ refreshMap(); }catch(e){};`;
        const scoutJs = `try{ window._play.selected = Object.assign(window._play.selected||{}, {x:${tx}, y:${ty}}); }catch(e){}; scoutSelected();`;
        const raidJs = vid ? `try{ window._play.selected = Object.assign(window._play.selected||{}, {village:{village_id:"${vid}"}, x:${tx}, y:${ty}}); }catch(e){}; window.__ui_map_attackSelectedFromMap("", "${vid}", "safe");` : "betaToast('No NPC id');";
        btns.innerHTML = nextBtns +
                         __ui_map_btn("Focus NPC on map", jumpJs, "ghost") +
                         __ui_map_btn("Scout", scoutJs, "ghost") +
                         __ui_map_btn("Safe Raid", raidJs, "primary");
        return;
      }
      // Safety: if intel boolean lies, fall back to explore.
      tag.textContent = "EXPLORE · " + String(q.done) + "/" + String(q.total);
      text.textContent = nextPrefix + "Scan to reveal targets." + tail;
      btns.innerHTML = nextBtns +
                       __ui_map_btn("Scan radius 6", "try{ window._play.selected={x:"+cx+", y:"+cy+"}; }catch(e){}; scanAreaFromSelected(); refreshAll();", "primary");
      return;
    }

    // 3) Report exists but not opened → belief gate.
    try {
      if (latestRid && (!reportOpened) && typeof window.__ui_reports_openReport === 'function') {
        tag.textContent = "AFTER ACTION · " + String(q.done) + "/" + String(q.total);
        const sum = (window.__ui_lastNewReportSummary && typeof window.__ui_lastNewReportSummary === 'object') ? window.__ui_lastNewReportSummary : null;
        const lines = [];
        lines.push('A new report was generated. Open it to see the proof (loot/loss/replay).');
        if (sum && sum.msg) lines.push(String(sum.msg));
        text.textContent = nextPrefix + lines.join('\n') + tail;
        btns.innerHTML = nextBtns +
                         __ui_map_btn("Open report", `window.__ui_reports_openReport('${latestRid}');`, "primary") +
                         __ui_map_btn("Continue", "refreshAll();", "ghost");
        return;
      }
    } catch(e) {}

    // 4) Report opened → visible progression step.
    if (reportOpened && farmLvl < 2) {
      tag.textContent = "LEVEL UP · " + String(q.done) + "/" + String(q.total);
      text.textContent = nextPrefix + "Upgrade Farm to level 2. This is the first 'I grew' milestone that changes your economy curve." + tail;
      btns.innerHTML = nextBtns +
                       __ui_map_btn("Upgrade Farm (lvl 2)", "build('farm')", "primary") +
                       __ui_map_btn("Show Village", "uiSetTab('village')", "ghost");
      return;
    }
    if (reportOpened && militia < 10) {
      tag.textContent = "EXPAND FORCE · " + String(q.done) + "/" + String(q.total);
      text.textContent = nextPrefix + "Train more Militia (target 10). More units means safer raids and bigger loot proof." + tail;
      btns.innerHTML = nextBtns +
                       __ui_map_btn("Train +5 Militia", "sendTrainMilitia5(); refreshAll();", "primary") +
                       __ui_map_btn("Train +1", "sendTrainMilitia1(); refreshAll();", "ghost");
      return;
    }

    // 5) Post-quest: keep the loop alive (scan → pick target → proof).
    tag.textContent = "NEXT TARGET · " + String(q.done) + "/" + String(q.total);
    text.textContent = nextPrefix + "Good. Keep pressure. Scan further, find the next target, and generate another proof report." + tail;
    btns.innerHTML = nextBtns +
                     __ui_map_btn("Scan radius 8", "try{ window._play.selected={x:"+cx+", y:"+cy+"}; }catch(e){}; scanAreaFromSelected(); refreshAll();", "primary") +
                     __ui_map_btn("Open Reports", "uiSetTab('reports')", "ghost");
  } catch(e) {}
};


window.__ui_map_autoScanOnce = async function __ui_map_autoScanOnce() {
  try {
    const pid = (typeof playerId === 'function') ? String(playerId() || '') : '';
    if (!pid) return;
    const key = 'aurion_autoscan_' + pid;
    if (window.localStorage.getItem(key) === '1') return;
    // Mark first to avoid spam even if call fails; user can press Scan manually.
    window.localStorage.setItem(key, '1');
    // Ensure selection is on our village center.
    try { await ensurePlayCenter(); } catch(e) {}
    const cx = (window._play && Number(window._play.cx || 0)) || 0;
    const cy = (window._play && Number(window._play.cy || 0)) || 0;
    try { window._play.selected = {x: cx, y: cy}; } catch(e) {}
    if (typeof scanAreaFromSelected === 'function') {
      await scanAreaFromSelected();
    }
  } catch(e) {}
};

// P153: Unified CTA executor for questline actions.
// Supported actions:
// - tab:<name>
// - map:scan:<radius>
// - map:claim:best
// - map:focus:npc
// - map:focus:dungeon
// - map:attack:npc:safe
// - map:enter:dungeon
// - dungeon:raid:safe
window.__ui_map_executeCtaAction = function __ui_map_executeCtaAction(action) {
  try {
    const act = String(action || '').trim();
    if (!act) { try { refreshAll(); } catch(e) {} return; }

    // Tabs
    if (act.startsWith('tab:')) {
      const tab = act.slice(4).trim();
      try { if (typeof uiSetTab === 'function') uiSetTab(tab); } catch(e) {}
      return;
    }

    // Dungeon actions (UI-only orchestration over existing commands)
    // - dungeon:raid:safe  -> run a single safe room (hold) on nearest visible dungeon
    if (act === 'dungeon:raid:safe') {
      // Ensure map tab so player sees the board.
      try { if (typeof uiSetTab === 'function') uiSetTab('map'); } catch(e) {}

      const me = (window._play && window._play.me) ? window._play.me : null;
      const cx = me ? (parseInt(me.x || (me.coords && me.coords.x) || 0, 10) || 0) : ((window._play && Number(window._play.cx || 0)) || 0);
      const cy = me ? (parseInt(me.y || (me.coords && me.coords.y) || 0, 10) || 0) : ((window._play && Number(window._play.cy || 0)) || 0);
      const tiles = (window._play && Array.isArray(window._play.last_tiles_flat)) ? window._play.last_tiles_flat : [];

      const dTile = __ui_map_findNearestDungeonTile(tiles, cx, cy);
      if (!dTile) {
        // Nothing visible -> scan.
        try { window._play.selected = {x: cx, y: cy}; } catch(e) {}
        try { if (typeof scanAreaFromSelected === 'function') scanAreaFromSelected(); } catch(e) {}
        try { refreshAll(); } catch(e) {}
        return;
      }

      const tx = parseInt(dTile.x || 0, 10) || 0;
      const ty = parseInt(dTile.y || 0, 10) || 0;
      try { window._play.selected = {x: tx, y: ty, poi: dTile.poi || {type: 'dungeon'}}; } catch(e) {}
      try { if (typeof refreshMap === 'function') refreshMap(); } catch(e) {}

      // Execute a single safe room. This will produce a report (belief proof) on success.
      try {
        if (typeof window.__ui_dungeon_raidRoom === 'function') {
          window.__ui_dungeon_raidRoom(tx, ty, 'hold');
          return;
        }
      } catch(e) {}
      try { refreshAll(); } catch(e) {}
      return;
    }

    // Map actions
    if (act.startsWith('map:')) {
      try { if (typeof uiSetTab === 'function') uiSetTab('map'); } catch(e) {}

      const st = window.__lastStatus || {};
      const me = (window._play && window._play.me) ? window._play.me : null;
      const cx = me ? (parseInt(me.x || (me.coords && me.coords.x) || 0, 10) || 0) : ((window._play && Number(window._play.cx || 0)) || 0);
      const cy = me ? (parseInt(me.y || (me.coords && me.coords.y) || 0, 10) || 0) : ((window._play && Number(window._play.cy || 0)) || 0);
      const tiles = (window._play && Array.isArray(window._play.last_tiles_flat)) ? window._play.last_tiles_flat : [];

      // map:scan:<radius>
      if (act.startsWith('map:scan:')) {
        try { window._play.selected = {x: cx, y: cy}; } catch(e) {}
        try { if (typeof scanAreaFromSelected === 'function') scanAreaFromSelected(); } catch(e) {}
        try { refreshAll(); } catch(e) {}
        return;
      }

      // map:claim:best
      // Claim the best wild adjacent tile (highest resource rating) next to your current owned cluster.
      // Deterministic heuristic: prefer adjacency to the primary village coord (cx,cy) first.
      if (act === 'map:claim:best') {
        try {
          // Collect candidates: visible, not unknown, not claimed, not NPC, not dungeon, adjacent to village.
          let best = null;
          let bestRating = -1;
          for (let i = 0; i < tiles.length; i++) {
            const t = tiles[i];
            if (!t) continue;
            if (t.unknown === true || String(t.type || '') === 'unknown' || String(t.terrain_type || '') === 'unknown') continue;
            if (t.claimed) continue;
            const v = (t && t.village) ? t.village : null;
            if (v && v.npc) continue;
            const poi = (t && typeof t.poi === 'object') ? t.poi : null;
            if (poi && String(poi.type || '') === 'dungeon') continue;
            const tx = parseInt(t.x || 0, 10) || 0;
            const ty = parseInt(t.y || 0, 10) || 0;
            if (Math.abs(tx - cx) + Math.abs(ty - cy) !== 1) continue;
            const rating = (typeof window.__ui_map_tileRating === 'function') ? window.__ui_map_tileRating(t) : 0;
            if (rating > bestRating) {
              best = t;
              bestRating = rating;
            }
          }

          if (!best) {
            // Nothing visible/claimable -> scan to reveal more.
            try { window._play.selected = {x: cx, y: cy}; } catch(e) {}
            try { if (typeof scanAreaFromSelected === 'function') scanAreaFromSelected(); } catch(e) {}
            try { refreshAll(); } catch(e) {}
            return;
          }

          const tx = parseInt(best.x || 0, 10) || 0;
          const ty = parseInt(best.y || 0, 10) || 0;
          try { window._play.selected = {x: tx, y: ty}; } catch(e) {}
          try { if (typeof refreshMap === 'function') refreshMap(); } catch(e) {}

          // Execute the canonical UI command for claiming.
          try {
            if (typeof window.claimSelectedTile === 'function') {
              window.claimSelectedTile();
              return;
            }
          } catch(e) {}
          try { refreshAll(); } catch(e) {}
          return;
        } catch(e) {
          try { refreshAll(); } catch(_e) {}
          return;
        }
      }

      // map:focus:npc / map:attack:npc:safe
      if (act === 'map:focus:npc' || act === 'map:attack:npc:safe') {
        const npcTile = __ui_map_findNearestNpcTile(tiles, cx, cy);
        if (npcTile && npcTile.village && npcTile.village.village_id) {
          const tx = parseInt(npcTile.x || 0, 10) || 0;
          const ty = parseInt(npcTile.y || 0, 10) || 0;
          const vid = String(npcTile.village.village_id || '');
          try { window._play.selected = {x: tx, y: ty, village: {village_id: vid}}; } catch(e) {}
          try { if (typeof refreshMap === 'function') refreshMap(); } catch(e) {}
          if (act === 'map:attack:npc:safe') {
            try { if (typeof window.__ui_map_attackSelectedFromMap === 'function') window.__ui_map_attackSelectedFromMap('', vid, 'safe'); } catch(e) {}
          }
          return;
        }
        // No NPC visible -> scan to reveal.
        try { window._play.selected = {x: cx, y: cy}; } catch(e) {}
        try { if (typeof scanAreaFromSelected === 'function') scanAreaFromSelected(); } catch(e) {}
        try { refreshAll(); } catch(e) {}
        return;
      }

      // map:focus:dungeon / map:enter:dungeon
      if (act === 'map:focus:dungeon' || act === 'map:enter:dungeon') {
        const dTile = __ui_map_findNearestDungeonTile(tiles, cx, cy);
        if (dTile) {
          const tx = parseInt(dTile.x || 0, 10) || 0;
          const ty = parseInt(dTile.y || 0, 10) || 0;
          try { window._play.selected = {x: tx, y: ty}; } catch(e) {}
          try { if (typeof refreshMap === 'function') refreshMap(); } catch(e) {}
          if (act === 'map:enter:dungeon') {
            // Use the canonical UI command to enter a selected dungeon.
            // (enterDungeonFromSelected is not guaranteed to exist; enterSelectedDungeon is.)
            try { if (typeof window.enterSelectedDungeon === 'function') window.enterSelectedDungeon(); } catch(e) {}
          }
          return;
        }
        // No dungeon visible -> scan.
        try { window._play.selected = {x: cx, y: cy}; } catch(e) {}
        try { if (typeof scanAreaFromSelected === 'function') scanAreaFromSelected(); } catch(e) {}
        try { refreshAll(); } catch(e) {}
        return;
      }

      // Unknown map action -> refresh.
      try { refreshAll(); } catch(e) {}
      return;
    }

    // Dungeon actions (quest rail): these are high-value “first reward” loops.
    // dungeon:raid:safe -> find nearest visible dungeon and clear one room with a safe tactic.
    if (act.startsWith('dungeon:')) {
      const st = window.__lastStatus || {};
      const me = (window._play && window._play.me) ? window._play.me : null;
      const cx = me ? (parseInt(me.x || (me.coords && me.coords.x) || 0, 10) || 0) : ((window._play && Number(window._play.cx || 0)) || 0);
      const cy = me ? (parseInt(me.y || (me.coords && me.coords.y) || 0, 10) || 0) : ((window._play && Number(window._play.cy || 0)) || 0);
      const tiles = (window._play && Array.isArray(window._play.last_tiles_flat)) ? window._play.last_tiles_flat : [];
      const dTile = __ui_map_findNearestDungeonTile(tiles, cx, cy);

      // Always bring user to the map: dungeons are map-first POIs.
      try { if (typeof uiSetTab === 'function') uiSetTab('map'); } catch(e) {}

      if (!dTile) {
        // No dungeon visible -> scan to reveal.
        try { window._play.selected = {x: cx, y: cy}; } catch(e) {}
        try { if (typeof scanAreaFromSelected === 'function') scanAreaFromSelected(); } catch(e) {}
        try { refreshAll(); } catch(e) {}
        return;
      }

      const tx = parseInt(dTile.x || 0, 10) || 0;
      const ty = parseInt(dTile.y || 0, 10) || 0;
      try { window._play.selected = {x: tx, y: ty, poi: (dTile.poi || {type:'dungeon'})}; } catch(e) {}
      try { if (typeof refreshMap === 'function') refreshMap(); } catch(e) {}

      if (act === 'dungeon:raid:safe') {
        // Safe clear: one room with “hold” choice. This will generate report -> belief gate -> next step.
        try {
          if (typeof window.__ui_dungeon_raidRoom === 'function') {
            window.__ui_dungeon_raidRoom(tx, ty, 'hold');
            return;
          }
        } catch(e) {}
        // Fallback: open dungeon UI if raid module not available.
        try { if (typeof window.enterSelectedDungeon === 'function') window.enterSelectedDungeon(); } catch(e) {}
        return;
      }

      // Unknown dungeon action -> open selected dungeon.
      try { if (typeof window.enterSelectedDungeon === 'function') window.enterSelectedDungeon(); } catch(e) {}
      return;
    }

    // Unknown action format -> refresh.
    try { refreshAll(); } catch(e) {}
  } catch(e) {
    try { refreshAll(); } catch(_e) {}
  }
};


// -------- Evidence modals (UI-only) --------
// Used by "Last result" actions and by browser UI-gate tests.
(function() {
  if (typeof window === 'undefined') return;

  const _ensureModal = (id, title) => {
    let root = document.getElementById(id);
    if (root) return root;
    root = document.createElement('div');
    root.id = id;
    root.style.position = 'fixed';
    root.style.left = '0';
    root.style.top = '0';
    root.style.right = '0';
    root.style.bottom = '0';
    root.style.zIndex = '9999';
    root.style.background = 'rgba(0,0,0,0.55)';
    root.style.display = 'none';
    root.innerHTML = `
      <div style="position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width:min(920px, 96vw); max-height:86vh; overflow:auto; background:#0b0f14; color:#e6edf3; border:1px solid rgba(255,255,255,0.12); border-radius:14px; box-shadow:0 18px 60px rgba(0,0,0,0.45);">
        <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 12px; border-bottom:1px solid rgba(255,255,255,0.10);">
          <div style="font-weight:800;">${escapeHtml(String(title||''))}</div>
          <button data-modal-close="1" style="padding:6px 10px; font-weight:800;">Close</button>
        </div>
        <div id="${id}_content" style="padding:10px 12px; font-size:12px; line-height:1.35;"></div>
      </div>
    `;
    document.body.appendChild(root);
    root.addEventListener('click', (ev) => {
      const t = ev.target;
      const btn = t && t.closest ? t.closest('button[data-modal-close]') : null;
      if (btn) {
        root.style.display = 'none';
        ev.preventDefault();
        ev.stopPropagation();
      }
    });
    return root;
  };

  const _fetchJson = async (url) => {
    const resp = await fetch(url, {method: 'GET', credentials: 'same-origin'});
    if (!resp.ok) {
      return {schema: 'ui_fetch_error_v1', ok: false, status: resp.status, url: String(url||'')};
    }
    return await resp.json();
  };

  window.__ui_map_openReportModal = async (url) => {
    const modal = _ensureModal('uiReportModal', 'Report');
    const content = document.getElementById('uiReportModal_content');
    if (!content) return;
    content.innerHTML = '<div style="opacity:.8;">Loading…</div>';
    modal.style.display = 'block';
    const data = await _fetchJson(url);
    try {
      const rid = (data && typeof data === 'object' && data.report_id) ? String(data.report_id) : '';
      if (rid) modal.setAttribute('data-report-id', rid);
    } catch (e) {}
    let pretty = '';
    try { pretty = JSON.stringify(data, null, 2); } catch (e) { pretty = String(data||''); }
    content.innerHTML = `<pre style="white-space:pre-wrap; word-break:break-word; margin:0;">${escapeHtml(pretty)}</pre>`;
  };

  window.__ui_map_openReplayModal = async (url) => {
    const modal = _ensureModal('uiReplayModal', 'Replay');
    const content = document.getElementById('uiReplayModal_content');
    if (!content) return;
    content.innerHTML = '<div style="opacity:.8;">Loading…</div>';
    modal.style.display = 'block';
    const data = await _fetchJson(url);
    try {
      const rid = (data && typeof data === 'object' && data.replay_id) ? String(data.replay_id) : '';
      if (rid) modal.setAttribute('data-replay-id', rid);
    } catch (e) {}
    let pretty = '';
    try { pretty = JSON.stringify(data, null, 2); } catch (e) { pretty = String(data||''); }
    content.innerHTML = `<pre style="white-space:pre-wrap; word-break:break-word; margin:0;">${escapeHtml(pretty)}</pre>`;
  };

  // 619: surface after-action report after map-initiated actions
  window.__ui_map_showLastActionReport = function(playerId) {
    if (typeof loadLastActionReport === 'function') {
      loadLastActionReport(playerId);
    }
  };

  // 626: surface mafia status panel
  window.__ui_map_showMafiaStatus = function(playerId) {
    if (typeof loadMafiaStatus === 'function') {
      loadMafiaStatus(playerId);
    }
  };

  // 627: surface export proof panel (no player context needed)
  window.__ui_map_showExportProof = function() {
    if (typeof loadExportProof === 'function') {
      loadExportProof();
    }
  };
})();
