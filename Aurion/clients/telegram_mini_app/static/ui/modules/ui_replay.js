// UI Replay Module (Wave 5)
//
// Purpose: Player-grade replay viewer surface.
// The heavy lifting (loadReplay + renderReplayViewer) lives in ui_core_impl.js.
// This module provides:
// - small helpers for timeline navigation
// - deterministic formatting helpers (no randomness)
// - a stable public facade for future UI refactors

(function(){
  "use strict";

  function _isReplayViewV1(doc){
    try { return !!(doc && typeof doc === 'object' && String(doc.schema||'') === 'replay_view_v1' && Array.isArray(doc.frames)); }
    catch(_e){ return false; }
  }

  function getCurrent(){
    try {
      const rep = window.__lastReplay;
      if (!_isReplayViewV1(rep)) return null;
      return rep;
    } catch(_e){ return null; }
  }

  function getFrameIndex(){
    const v = Number(window.__replayStepIdx || 0);
    return Number.isFinite(v) ? v : 0;
  }

  function setFrameIndex(idx){
    const rep = getCurrent();
    const n = rep && Array.isArray(rep.frames) ? rep.frames.length : 0;
    const i = Number(idx || 0);
    const clamped = (!Number.isFinite(i) ? 0 : Math.max(0, Math.min(n > 0 ? n - 1 : 0, i)));
    window.__replayStepIdx = clamped;
    try { if (typeof window.renderReplayViewer === 'function') window.renderReplayViewer(); } catch(_e) {}
    return clamped;
  }

  function jump(delta){
    return setFrameIndex(getFrameIndex() + Number(delta || 0));
  }

  function jumpToTick(tick){
    const rep = getCurrent();
    if (!rep) return 0;
    const frames = rep.frames || [];
    const t = Number(tick);
    if (!Number.isFinite(t)) return setFrameIndex(0);
    // Find first frame with frame.tick >= t (monotonic ticks contract)
    let best = 0;
    for (let i = 0; i < frames.length; i++) {
      const ft = Number((frames[i] || {}).tick);
      if (Number.isFinite(ft) && ft >= t) { best = i; break; }
      best = i;
    }
    return setFrameIndex(best);
  }

  window.__ui_replay = {
    getCurrent,
    getFrameIndex,
    setFrameIndex,
    jump,
    jumpToTick,
  };
})();
