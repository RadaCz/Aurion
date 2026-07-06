// UI Hotkeys (balanced): minimal, deterministic, and opt-in by existence of replay-ready state.
// Belief key: aurion.ui.last_replay_ready.v1
// Belief key: aurion.ui.replay_overlay_visible.v1
// Belief key: aurion.ui.replay_speed.v1

(function () {
  'use strict';

  function safeJsonParse(s) {
    if (typeof s !== 'string' || s.trim() === '') return null;
    try { return JSON.parse(s); } catch (_e) { return null; }
  }

  function isTypingTarget(el) {
    if (!el) return false;
    const tag = String(el.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select') return true;
    if (el.isContentEditable === true) return true;
    return false;
  }

  function getReplayReady() {
    let raw = '';
    try { raw = String(localStorage.getItem('aurion.ui.last_replay_ready.v1') || ''); } catch (_e) { raw = ''; }
    const j = safeJsonParse(raw);
    if (!j || typeof j !== 'object') return null;
    const reportId = String(j.report_id || '').trim();
    const replayRef = String(j.replay_ref || '').trim();
    if (!reportId || !replayRef) return null;
    return { report_id: reportId, replay_ref: replayRef };
  }

  function getOverlayPref() {
    // default: visible
    let raw = '';
    try { raw = String(localStorage.getItem('aurion.ui.replay_overlay_visible.v1') || ''); } catch (_e) { raw = ''; }
    if (raw === '0') return false;
    return true;
  }

  function setOverlayPref(isVisible) {
    const v = isVisible ? '1' : '0';
    try { localStorage.setItem('aurion.ui.replay_overlay_visible.v1', v); } catch (_e) {}
  }

  function replayHasData() {
    const el = document.getElementById('replayStepInfo');
    if (!el) return false;
    const t = String(el.textContent || '').trim();
    if (!t) return false;
    if (t.indexOf('(no replay)') >= 0) return false;
    return true;
  }

  function toggleReplayOverlay() {
    const cur = getOverlayPref();
    const next = !cur;
    setOverlayPref(next);
    if (typeof window.__ui_reports_setReplayOverlayVisible === 'function') {
      window.__ui_reports_setReplayOverlayVisible(next);
      return;
    }
    const el = document.getElementById('replayOutcomeOverlay');
    if (el) el.style.display = next ? '' : 'none';
  }

  function onKeyDown(ev) {
    if (!ev) return;
    if (ev.defaultPrevented) return;
    if (isTypingTarget(document.activeElement)) return;

    const key = String(ev.key || '').toLowerCase();

    // R: open last replay-ready report (replay-first)
    if (key === 'r') {
      const rr = getReplayReady();
      if (!rr) return;

      if (typeof window.__ui_reports_openReport === 'function') {
        ev.preventDefault();
        window.__ui_reports_openReport(String(rr.report_id));
        return;
      }
      if (typeof window.uiSetTab === 'function') {
        ev.preventDefault();
        window.uiSetTab('reports');
      }
      return;
    }

    // O: toggle replay outcome overlay visibility
    if (key === 'o') {
      // Only meaningful if replay panel exists.
      if (!document.getElementById('replayOutcomeOverlay')) return;
      ev.preventDefault();
      toggleReplayOverlay();
      return;
    }

    // J/K or ArrowLeft/ArrowRight: replay step navigation (only when replay is loaded)
    if (key === 'j' || key === 'arrowleft') {
      if (!replayHasData()) return;
      if (typeof window.replayPrev === 'function') {
        ev.preventDefault();
        window.replayPrev();
      }
      return;
    }
    if (key === 'k' || key === 'arrowright') {
      if (!replayHasData()) return;
      if (typeof window.replayNext === 'function') {
        ev.preventDefault();
        window.replayNext();
      }
      return;
    }

    // P or Space: play/pause replay (only when replay is loaded)
    if (key === 'p' || key === ' ') {
      if (!replayHasData()) return;
      if (typeof window.replayTogglePlay === 'function') {
        ev.preventDefault();
        window.replayTogglePlay();
      }
      return;
    }

    // 1/2: set replay speed (only when replay is loaded)
    if (key === '1') {
      if (!replayHasData()) return;
      if (typeof window.replaySetSpeed === 'function') {
        ev.preventDefault();
        window.replaySetSpeed(1);
      }
      return;
    }
    if (key === '2') {
      if (!replayHasData()) return;
      if (typeof window.replaySetSpeed === 'function') {
        ev.preventDefault();
        window.replaySetSpeed(2);
      }
      return;
    }
  }

  if (!window.__aurion_hotkeys_v195) {
    window.__aurion_hotkeys_v195 = true;
    document.addEventListener('keydown', onKeyDown, false);
  }
})();
