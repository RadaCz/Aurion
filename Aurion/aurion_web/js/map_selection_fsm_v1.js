"use strict";
/*
 * R17 map selection FSM — single owner of tile-selection + sheet state.
 *
 * Owner-reported 5x (R5, R11, R15, R16, today): tile is selected visually,
 * but scout/raid CTAs cannot be sent. Every prior fix (R7 P1-4's
 * S._selClosed flag, R11-0's DOM/flag split) has been a patch on top of
 * an implicit coupling between:
 *   - S.sel (selected tile)
 *   - S._selClosed (user-close intent flag)
 *   - openMapBottomSheet / closeMapBottomSheet DOM lifecycle
 *   - paintMapFromData's ~6s background wipe of #view.innerHTML
 *   - selectTile / reopenMapTileModal / mapTileModalHtml callers
 * mutated from world.js + game_modal.js + village.js.
 *
 * This FSM removes the coupling: three explicit states, one owner.
 * Legacy S.sel / S._selClosed stay written for back-compat during rollout,
 * but the FSM's own state is authoritative — code that reads S.sel is
 * reading a mirror.
 *
 * States:
 *   IDLE       — no tile selected, no sheet
 *   SHEET_OPEN — sheet rendered for a specific tile; may need re-projection
 *                after a renderMap wipe
 *
 * Transitions:
 *   IDLE       -- select(tile)    --> SHEET_OPEN
 *   SHEET_OPEN -- select(tile')   --> SHEET_OPEN  (re-project for tile')
 *   SHEET_OPEN -- close()         --> IDLE
 *   any        -- afterRender()   --> re-highlight; if SHEET_OPEN, re-project
 */

const MapSelectionFSM = {
  _state: "IDLE",
  _tile: null,

  get state() { return this._state; },
  get tile() { return this._tile; },

  // CONTRACT art.3 (2026-07-17): "výběr je stabilní, přežije refresh" —
  // the selection coords persist across a page reload. Written on select,
  // cleared on close (a closed selection must NOT resurrect after refresh).
  _STORE_KEY: "aurion.map.sel.v1",

  select(tile) {
    if (!tile) { this.close(); return; }
    this._tile = tile;
    try {
      localStorage.setItem(this._STORE_KEY,
        JSON.stringify({ x: Number(tile.x), y: Number(tile.y) }));
    } catch (_e) {}
    // Legacy mirrors — back-compat with world.js/village.js reads.
    if (typeof S !== "undefined") {
      S.sel = tile;
      S._selClosed = false;
      S.selectedBuilding = null;
    }
    this._paintSelection();
    if (typeof isOwnTile === "function" && isOwnTile(tile)) {
      // Own-tile stays in the sheet path — mapTileModalHtml renders an
      // "Open village" primary CTA (Round 7 P1-6). The FSM does NOT
      // divert to switchTab here; the CTA is what does it.
    }
    this._openSheet();
    this._state = "SHEET_OPEN";
  },

  close() {
    if (typeof S !== "undefined") { S._selClosed = true; }
    try { localStorage.removeItem(this._STORE_KEY); } catch (_e) {}
    this._detachSheet();
    this._state = "IDLE";
    // Keep this._tile and S.sel so any residual read (side panel) still
    // shows the last selection; the state gate blocks re-projection.
  },

  afterRender(grid) {
    // Called by paintMapFromData after it wipes and rebuilds the grid.
    // Rehighlight the selected tile and, if the sheet was open, project
    // it again (the wipe destroyed the DOM node).
    // Fresh page (IDLE, no tile yet): restore a selection persisted before
    // the refresh — the map data now exists, so the coords resolve to a
    // real tile object (CONTRACT art.3).
    if (this._state === "IDLE" && !this._tile) {
      let stored = null;
      try { stored = JSON.parse(localStorage.getItem(this._STORE_KEY) || "null"); } catch (_e) {}
      if (stored && typeof tileAtCoords === "function") {
        const tl = tileAtCoords(Number(stored.x), Number(stored.y));
        if (tl) { this.select(tl); return; }
      }
    }
    this._paintSelection(grid);
    if (this._state === "SHEET_OPEN" && this._tile) {
      this._openSheet();
    }
  },

  _openSheet() {
    const tile = this._tile;
    if (!tile) return;
    const guide = (typeof mapPrimaryGuide === "function") ? mapPrimaryGuide() : null;
    const coords = (typeof formatMapCoords === "function")
      ? formatMapCoords(tile.x, tile.y)
      : (tile.x + "," + tile.y);
    const label = (typeof t === "function") ? t("map.selectedTile") : "Selected tile";
    const title = label + " · " + coords;
    const body = (typeof mapTileModalHtml === "function")
      ? mapTileModalHtml(tile, guide)
      : "";
    if (typeof isTravianShell === "function" && isTravianShell()
        && typeof openMapBottomSheet === "function") {
      openMapBottomSheet(body, title);
      return;
    }
    if (typeof openGameModal === "function") {
      openGameModal({ title: title, bodyHtml: body, testId: "map-tile-modal" });
    }
  },

  _detachSheet() {
    if (typeof _detachMapBottomSheetDOM === "function") _detachMapBottomSheetDOM();
    const root = document.getElementById("gameModalRoot");
    if (root && root.classList.contains("open")
        && root.dataset && root.dataset.testid === "map-tile-modal") {
      root.classList.remove("open");
    }
  },

  _paintSelection(grid) {
    const scope = grid || document;
    scope.querySelectorAll && scope.querySelectorAll(".tile.sel")
      .forEach(function(e){ e.classList.remove("sel"); });
    if (!this._tile) return;
    const sx = Number(this._tile.x), sy = Number(this._tile.y);
    const sel = (scope.querySelector || document.querySelector.bind(document))
      .call(scope, '[data-testid="map-tile-' + sx + '-' + sy + '"]');
    if (sel) sel.classList.add("sel");
  },
};

function isOwnTile(tile) {
  if (!tile || typeof S === "undefined" || !S.sess) return false;
  return tile.occupied_by && tile.occupied_by === S.sess.village_id;
}

window.MapSelectionFSM = MapSelectionFSM;
window.isOwnTile = isOwnTile;
