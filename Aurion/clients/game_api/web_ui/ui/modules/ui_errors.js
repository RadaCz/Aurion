// UI Errors Module (Wave 4)
//
// Purpose: Unified error handling with reason_text support from API responses.
// Integrates with existing apiGet/apiPost wrappers.

(function () {
  "use strict";

  // Last rejection state (single message, no history)
  let lastRejection = null;

  // Refusal reason registry (UI-side mirror). Keep short and player-grade.
  // If the API sends reason_text, it always wins.
  const REFUSAL_EXPLAIN = {
    "tile_occupied": "Tile is already occupied",
    "spawn_occupied": "Spawn tile is already occupied",
    "invalid_coords": "Invalid coordinates",
    "scan_cooldown": "Scan is on cooldown (wait for the next tick)",
    "world_frozen": "World is frozen: commands are rejected",
    "pvp_protected": "PVP blocked: at least one player is protected",
    "rate_limited": "Too many requests (rate limited)",
    "missing_player_id": "Player ID is required",
    "missing_report_id": "Missing report ID",
  };

  function _pickReasonCode(payload){
    try {
      if (!payload || typeof payload !== 'object') return '';
      const rc = payload.reason_code || payload.code || payload.reason;
      return rc ? String(rc) : '';
    } catch(e) {
      return '';
    }
  }

  function _pickReasonText(payload){
    try {
      if (!payload || typeof payload !== 'object') return '';
      const t = payload.reason_text || payload.detail || payload.message;
      return t ? String(t) : '';
    } catch(e) {
      return '';
    }
  }

  /**
   * Format a rejection for player-grade UI surfaces (toasts / last-action HUD).
   * Returns a structured object so callers can choose severity.
   */
  function formatRejection(payload, statusCode){
    const status = Number(statusCode || 0) || 0;
    const reasonCode = _pickReasonCode(payload);
    const reasonText = _pickReasonText(payload);

    const explained = reasonText || (reasonCode ? (REFUSAL_EXPLAIN[reasonCode] || ("Action rejected: " + reasonCode)) : "Action failed");
    const kind = (status === 409 || status === 429) ? 'warn' : 'err';
    const title = (status === 429) ? 'Rate limited' : (status >= 500 ? 'Server error' : 'Action rejected');

    return {
      status: status,
      kind: kind,
      title: title,
      reason_code: reasonCode,
      reason_text: reasonText,
      message: explained,
    };
  }

  /**
   * Show error message from API response.
   * @param {Object} payload - Response payload (may contain error, reason_code, reason_text)
   * @param {number} statusCode - HTTP status code (optional)
   */
  function showError(payload, statusCode) {
    if (!payload) {
      showErrorFallback("Unknown error", statusCode);
      return;
    }

    // Soft-fail for missing/gated endpoints.
    // UI must not spam doctorOut or crash on 404 surfaces.
    try {
      const sc = Number(statusCode || 0) || 0;
      const rc = _pickReasonCode(payload);
      if (sc === 404 || rc === "not_found") {
        if (typeof window.betaToast === "function") {
          window.betaToast("Not available yet (feature missing / gated).");
        }
        return;
      }
    } catch (e) {
      // UI-only best effort
    }

    // Prefer reason_text (human-readable) from Wave 3
    let message = payload.reason_text || payload.error || "Action failed";

    // Fallback to reason_code if no reason_text
    if (!payload.reason_text && payload.reason_code) {
      message = `Action rejected: ${payload.reason_code}`;
    }

    // Fallback to HTTP status if nothing else
    if (!message && statusCode) {
      message = `HTTP ${statusCode}`;
    }

    // Update last rejection state
    lastRejection = {
      message: message,
      code: payload.reason_code || payload.error || String(statusCode || "unknown"),
      // UI must remain deterministic and must not rely on wall-clock time.
      // (Timestamp is not used by any contract surface; keep a stable sentinel.)
      timestamp: 0,
    };

    // Display error (integrate with existing UI)
    showErrorFallback(message, statusCode);
  }

  /**
   * Fallback error display (uses existing UI mechanisms).
   */
  function showErrorFallback(message, statusCode) {
    try {
      // Try to use existing doctor output
      const doctorOut = window.__AURION_$ && window.__AURION_$("doctorOut");
      if (doctorOut) {
        const prev = doctorOut.textContent || "";
        const line = `ERROR: ${message}`;
        doctorOut.textContent = prev ? `${prev}\n${line}` : line;
      }

      // Try to show in console
      console.error("[UI_ERROR]", message, statusCode ? `(HTTP ${statusCode})` : "");
    } catch (e) {
      // Silent fallback - at least log to console
      console.error("[UI_ERROR]", message);
    }
  }

  /**
   * Get last rejection message (for UI panels).
   * @returns {Object|null} Last rejection state or null
   */
  function getLastRejection() {
    return lastRejection;
  }

  /**
   * Clear last rejection state.
   */
  function clearLastRejection() {
    lastRejection = null;
  }

  // Expose public API
  window.__ui_errors = {
    showError: showError,
    getLastRejection: getLastRejection,
    clearLastRejection: clearLastRejection,
    formatRejection: formatRejection,
    // Crash-guard layer uses this as a minimal deterministic surface.
    showErrorFallback: showErrorFallback,
  };
})();
