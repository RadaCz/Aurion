// [UI_CORE_IMPL] singleton guard
;(function(){
  if (window.__AURION_UI_CORE_IMPL_LOADED) return;
  window.__AURION_UI_CORE_IMPL_LOADED = true;
})();

  // Global UI crash guard: a single SyntaxError or runtime error should surface clearly.
  (function(){
    let _errorCount = 0;
    window.__hasErrors = false;
    function _showCrash(msg){
      try {
        _errorCount++;
        window.__hasErrors = true;
        var b = window.__AURION_$('uiCrashBanner');
        if (b) {
          // Only show if there are actual errors (not just warnings)
          if (_errorCount > 0) {
            b.style.display = 'block';
          } else {
            b.style.display = 'none';
          }
        }
        var d = window.__AURION_$('doctorOut');
        if (d) {
          var prev = d.textContent || '';
          var line = String(msg || 'unknown error');
          d.textContent = (prev && prev !== '(empty)' ? (prev + "\n") : '') + line;
        }
      } catch(e) {}
    }
    function _hideCrash(){
      try {
        var b = window.__AURION_$('uiCrashBanner');
        if (b) b.style.display = 'none';
        _errorCount = 0;
        window.__hasErrors = false;
      } catch(e) {}
    }
    // Hide crash banner on successful load
    window.addEventListener('load', function(){
      setTimeout(_hideCrash, 1000);
    });
    window.addEventListener('error', function(ev){
      // Filter out known non-critical errors
      if (ev && ev.message && (
        ev.message.includes('favicon') || 
        ev.message.includes('404') ||
        ev.message.includes('net::ERR')
      )) {
        return; // Ignore these
      }
      var m = 'UI_ERROR: ' + (ev && ev.message ? ev.message : 'unknown');
      if (ev && ev.filename) m += ' @ ' + ev.filename + ':' + (ev.lineno||0) + ':' + (ev.colno||0);
      _showCrash(m);
    });
    window.addEventListener('unhandledrejection', function(ev){
      var reason = (ev && ev.reason) ? ev.reason : 'unknown';
      // Filter out known non-critical rejections
      if (String(reason).includes('404') || String(reason).includes('network')) {
        return; // Ignore these
      }
      _showCrash('UI_PROMISE_REJECTION: ' + String(reason));
    });
  })();

// __AURION_DOM_CACHE (perf + determinism-safe)
(function(){
  const _cache = Object.create(null);
  function _getById(id){
    const k = String(id);
    const v = _cache[k];
    if (v && v.isConnected) return v;
    const el = document.getElementById(k);
    _cache[k] = el;
    return el;
  }
  function _qs(sel, root){
    const r = root || document;
    return r.querySelector(sel);
  }
  function _qsa(sel, root){
    const r = root || document;
    return Array.prototype.slice.call(r.querySelectorAll(sel));
  }
  window.__AURION_DOM_CACHE = { get: _getById, qs: _qs, qsa: _qsa };
  // local shorthand used in this file
  window.__AURION_$ = _getById;
})();

// --- Toast notifications (human signal for UI ↔ backend / actions) ---
(function(){
  function _host(){ return window.__AURION_$("uiToastHost"); }
  const _active = [];
  function _nowMs(){
    // perf.now is deterministic enough within one runtime for UI timings; no persistence.
    try { return (window.performance && typeof window.performance.now === "function") ? window.performance.now() : 0; } catch(e) { return 0; }
  }
  function _mkToast(kind, title, msg){
    const el = document.createElement("div");
    el.className = "toast " + kind;
    const bar = document.createElement("div"); bar.className = "bar";
    const body = document.createElement("div");
    const t = document.createElement("div"); t.className = "title"; t.textContent = String(title || "");
    const m = document.createElement("div"); m.className = "msg"; m.textContent = String(msg || "");
    body.appendChild(t); body.appendChild(m);
    const actions = document.createElement("div"); actions.className = "actions";
    const btn = document.createElement("button"); btn.type = "button"; btn.textContent = "Close";
    btn.onclick = () => { try { el.remove(); } catch(e) {} };
    actions.appendChild(btn);
    el.appendChild(bar); el.appendChild(body); el.appendChild(actions);
    return el;
  }
  function pushToast(opts){
    const o = opts || {};
    const kind = String(o.kind || "info"); // info|ok|warn|err
    const title = String(o.title || (kind === "err" ? "Error" : "Notice"));
    const msg = String(o.msg || "");
    const ttlMs = Math.max(1200, Math.min(12000, Number(o.ttl_ms || 4200)));
    // Quiet mode: show only errors by default (player UX).
    if (_isQuiet() && kind !== 'err') return;
    // Dedupe identical toasts within a short window.
    const sig = _sig(kind, title, msg);
    const now = _nowMs();
    const prev = _recent[sig];
    if (typeof prev === 'number' && (now - prev) < 2500) return;
    _recent[sig] = now;
    const host = _host();
    if (!host) return;
    const el = _mkToast(kind, title, msg);
    host.appendChild(el);
    const t0 = _nowMs();
    _active.push({el, t0, ttlMs});
    // auto-expire
    setTimeout(() => { try { el.remove(); } catch(e) {} }, ttlMs);
    // cap visible toasts
    while (host.childNodes.length > 4) {
      try { host.removeChild(host.firstChild); } catch(e) { break; }
    }
  }
  window.__ui_toast = { push: pushToast };
})();

// P149: After-action highlights (player-belief).
// Detects a new report in status and emits a compact toast summary.
(function(){
  function _getPid(){
    try { return (typeof playerId === 'function') ? String(playerId() || '') : ''; } catch(e) { return ''; }
  }
  function _lsKey(pid){ return 'aurion_last_report_seen_' + String(pid || ''); }
  function _num(v){ const n = Number(v||0); return Number.isFinite(n) ? n : 0; }
  function _firstReport(status){
    try {
      const rr = (status && Array.isArray(status.reports_recent)) ? status.reports_recent : [];
      for (let i=0;i<rr.length;i++) {
        const r = rr[i];
        const id = r && (r.id || r.report_id || r.rid);
        if (id) return r;
      }
      return null;
    } catch(e) { return null; }
  }
  function _lootParts(loot){
    const l = (loot && typeof loot === 'object') ? loot : {};
    const parts = [];
    if (_num(l.wood)>0) parts.push('W:' + String(_num(l.wood)));
    if (_num(l.clay)>0) parts.push('C:' + String(_num(l.clay)));
    if (_num(l.iron)>0) parts.push('I:' + String(_num(l.iron)));
    if (_num(l.food)>0) parts.push('F:' + String(_num(l.food)));
    return parts;
  }
  function _summarize(r){
    const kind = String(r && (r.kind || r.type || '') || 'report');
    const outcome = (r && typeof r.outcome === 'object') ? r.outcome : null;
    const winner = (outcome && outcome.winner) ? String(outcome.winner) : (r && r.winner ? String(r.winner) : '');
    const loot = (r && r.loot) ? r.loot : ((r && r.battle_report && r.battle_report.loot) ? r.battle_report.loot : null);
    const losses = (r && r.losses) ? r.losses : ((r && r.battle_report && r.battle_report.attacker_losses) ? r.battle_report.attacker_losses : null);
    const lossCount = (losses && typeof losses === 'object') ? Object.values(losses).reduce((s,v)=>s+_num(v),0) : 0;
    const lp = _lootParts(loot);
    const lootLine = (lp.length>0) ? ('Loot ' + lp.join(' ')) : '';
    const lossLine = (lossCount>0) ? ('Losses ' + String(lossCount)) : '';
    let headline = kind;
    if (kind === 'battle' || kind === 'BATTLE') headline = 'Battle';
    if (kind === 'dungeon' || kind === 'DUNGEON') headline = 'Dungeon';
    if (kind === 'threat' || kind === 'THREAT') headline = 'Threat';
    const lines = [];
    if (winner) lines.push('Winner: ' + winner);
    if (lootLine) lines.push(lootLine);
    if (lossLine) lines.push(lossLine);
    return { headline, msg: lines.join('\n') };
  }

  window.__ui_maybeToastNewReport = function __ui_maybeToastNewReport(status){
    try {
      const pid = _getPid();
      if (!pid) return;
      const r = _firstReport(status);
      if (!r) return;
      const rid = String(r.id || r.report_id || r.rid || '');
      if (!rid) return;
      const key = _lsKey(pid);
      const seen = (function(){ try { return String(window.localStorage.getItem(key) || ''); } catch(e) { return ''; } })();
      if (seen && seen === rid) return;

      // Mark seen first to avoid toast storms.
      try { window.localStorage.setItem(key, rid); } catch(e) {}

      const sum = _summarize(r);
      window.__ui_lastNewReportId = rid;
      window.__ui_lastNewReportSummary = sum;
      if (window.__ui_toast && typeof window.__ui_toast.push === 'function') {
        window.__ui_toast.push({ kind: 'ok', title: sum.headline + ' report', msg: sum.msg || ('Report ' + rid), ttl_ms: 6500 });
      }
    } catch(e) {}
  };
})();


// --- Last action HUD pill ---
(function(){
  function _pill(){ return window.__AURION_$("lastActionPill"); }
  function _setHtml(s){ const p = _pill(); if (p) p.innerHTML = s; }
  function setLast(action){
    const a = action || {};
    const status = Number(a.status || 0);
    const label = String(a.label || a.path || '').replace(/^\/api\//,'/');
    const detail = String(a.detail || '');
    const ok = status >= 200 && status <= 299;
    const k = ok ? 'ok' : ((status === 409 || status === 429) ? 'warn' : 'err');
    const short = ok ? 'ok' : (status ? String(status) : 'offline');
    const html = `Last: <b>${escapeHtml(label || '—')}</b> <span class="small" style="opacity:.85;">(${escapeHtml(short)})</span>`;
    _setHtml(html);
    const p = _pill();
    if (p) {
      p.classList.remove('ok','warn','err');
      p.classList.add(k);
      p.title = detail ? (label + " :: " + detail) : label;
    }
  }
  window.__ui_last_action = { set: setLast };
})();

(function(){
  // Capture last non-GET request so the UI can offer a safe retry when offline.
  window.__ui_last_request = window.__ui_last_request || null;
  window.__ui_retry_last = async function(){
    const r = window.__ui_last_request;
    if (!r || !r.method || !r.path) return;
    try {
      if (window.__ui_toast && typeof window.__ui_toast.push === 'function') {
        window.__ui_toast.push({kind:'info', title:'Retry', msg:'Retrying last action…', ttl_ms:1800});
      }
    } catch(e) {}
    // apiFetch is a global function in this bundle.
    return await apiFetch(r.method, r.path, r.body === undefined ? null : r.body, { _ui_retry: 1 });
  };
})();

(function(){
  // Onboarding hide/show (sticky per browser)
  try {
    const k = "aurion_onboarding_hidden";
    const box = window.__AURION_$("onboardingBox");
    const btn = window.__AURION_$("onboardingHide");
    if (box && window.localStorage.getItem(k) === "1") {
      box.style.display = "none";
    }
    if (btn) {
      btn.onclick = () => {
        try { window.localStorage.setItem(k, "1"); } catch(e) {}
        if (box) box.style.display = "none";
      };
    }
  } catch(e) {}
})();

// Web-launch helper:
// Allow the AAA portal (7070) to create a guest session on 8098 and then open
// the game UI with ?player_id=...&session_token=... (different origin).
// We persist these into localStorage on the game origin so subsequent API calls
// can attach X-AURION-SESSION.
(function(){
  try {
    if (!window.location || !window.location.search) return;
    const sp = new URLSearchParams(window.location.search);
    const token = String(sp.get("session_token") || "").trim();
    if (token) {
      try { window.localStorage.setItem("aurion_session_token", token); } catch(e) {}
    }
    const pid = String(sp.get("player_id") || "").trim();
    if (pid) {
      try { window.localStorage.setItem("aurion_dev_player_id", pid); } catch(e) {}
    }
    const name = String(sp.get("desired_name") || "").trim();
    if (name) {
      try { window.localStorage.setItem("aurion_desired_name", name); } catch(e) {}
    }

    // Clean URL to avoid leaking tokens in screenshots/history.
    if (token || pid || name) {
      sp.delete("session_token");
      sp.delete("player_id");
      sp.delete("desired_name");
      const q = sp.toString();
      const clean = window.location.pathname + (q ? ("?" + q) : "") + window.location.hash;
      try { window.history.replaceState({}, document.title, clean); } catch(e) {}
    }
  } catch(e) {}
})();

function _defaultApiBase() {
  const port = String(window.location.port || "");
  // If UI is served by the dedicated static server (default 8088/8080), API is on 8098.
  if (port === "8088" || port === "8080") return "http://127.0.0.1:8098"; // LOCAL_DEV_ONLY (dev static UI -> API on 8098; online falls through to same origin)
  // Single-origin mode: UI is served by the API process, so API base is the same origin.
  // UI paths already start with "/api/...".
  return window.location.origin;
}

const API_BASE = (new URLSearchParams(location.search).get("api") || _defaultApiBase()).replace(/\/$/, "");

// Fallback for builds where apiBase() is not provided by ui_actions.js.
function apiBase() {
  // Normalize to origin (no trailing '/api') to prevent '/api/api/*' URL storms.
  let b = (typeof API_BASE === 'string') ? String(API_BASE) : '';
  b = b.trim();
  if (!b) return '';
  // Trim trailing slashes.
  while (b.endsWith('/')) b = b.slice(0, -1);
  // If API_BASE ends with '/api', drop it.
  if (b.toLowerCase().endsWith('/api')) b = b.slice(0, -4);
  return b;
}

// API connectivity surface (player-facing):
// - #apiHealthPill in the topbar shows backend reachability + latency.
// - #apiErrorBanner shows a single, dismissible error when the backend is offline.
// This is UI-only; it does not change backend contract.
(function(){
  const _state = {
    last_ok_ts: 0,
    last_ms: null,
    last_label: 'checking…',
    last_banner_sig: '',
    dismissed_sig: '',
  };

  function _pill(){ return window.__AURION_$('apiHealthPill'); }
  function _banner(){ return window.__AURION_$('apiErrorBanner'); }
  function _bannerText(){ return window.__AURION_$('apiErrorBannerText'); }
  function _dismissBtn(){ return window.__AURION_$('apiErrorBannerDismiss'); }
  function _overlay(){ return window.__AURION_$('apiOfflineOverlay'); }
  function _overlayText(){ return window.__AURION_$('apiOfflineOverlayText'); }

  function _setPill(label){
    _state.last_label = String(label || '').trim() || 'checking…';
    const p = _pill();
    if (!p) return;
    const b = p.querySelector('b');
    if (b) b.textContent = _state.last_label;
  }

  function _showBanner(sig, title, detail){
    const s = String(sig || '').trim();
    if (!s) return;
    _state.last_banner_sig = s;
    if (_state.dismissed_sig === s) return;

    const wrap = _banner();
    const out = _bannerText();
    if (!wrap || !out) return;
    const t = String(title || 'Backend offline').trim();
    const d = String(detail || '').trim();
    out.textContent = d ? (t + "\n" + d) : t;
    wrap.style.display = '';

    const retry = window.__AURION_$('apiErrorBannerRetry');
    if (retry && !retry.__bound) {
      retry.__bound = true;
      retry.onclick = async function(){
        try {
          if (window.__ui_retry_last && typeof window.__ui_retry_last === 'function') {
            await window.__ui_retry_last();
          }
        } catch(e) {}
      };
    }
    try {
      if (retry) {
        const has = !!(window.__ui_last_request && window.__ui_last_request.method);
        retry.style.display = has ? '' : 'none';
      }
    } catch(e) {}

    const btn = _dismissBtn();
    if (btn && !btn.__bound) {
      btn.__bound = true;
      btn.onclick = function(){
        _state.dismissed_sig = _state.last_banner_sig;
        try { wrap.style.display = 'none'; } catch(e) {}
      };
    }
  }

  function _hideBanner(){
    const wrap = _banner();
    if (!wrap) return;
    try { wrap.style.display = 'none'; } catch(e) {}
  }

  function _showOverlay(title, detail){
    const ov = _overlay();
    const out = _overlayText();
    if (!ov || !out) return;
    const t = String(title || 'Backend offline').trim();
    const d = String(detail || '').trim();
    out.textContent = d ? (t + "\n" + d) : t;
    ov.style.display = '';
    // Bind overlay buttons once.
    const bRetry = window.__AURION_$('apiOfflineOverlayRetry');
    if (bRetry && !bRetry.__bound) {
      bRetry.__bound = true;
      bRetry.onclick = async function(){
        try {
          if (window.__ui_retry_last && typeof window.__ui_retry_last === 'function') {
            await window.__ui_retry_last();
          }
        } catch(e) {}
      };
    }
    const bReload = window.__AURION_$('apiOfflineOverlayReload');
    if (bReload && !bReload.__bound) {
      bReload.__bound = true;
      bReload.onclick = function(){
        try { location.reload(); } catch(e) {}
      };
    }
    const bDismiss = window.__AURION_$('apiOfflineOverlayDismiss');
    if (bDismiss && !bDismiss.__bound) {
      bDismiss.__bound = true;
      bDismiss.onclick = function(){
        try { ov.style.display = 'none'; } catch(e) {}
      };
    }
  }

  function _hideOverlay(){
    const ov = _overlay();
    if (!ov) return;
    try { ov.style.display = 'none'; } catch(e) {}
  }

  function _markOk(ms){
    _state.last_ok_ts = _nowTs();
    _state.last_ms = (typeof ms === 'number' && isFinite(ms)) ? ms : null;
    const label = (_state.last_ms !== null) ? ("ok (" + String(Math.round(_state.last_ms)) + "ms)") : 'ok';
    _setPill(label);
    _state.health_state = 'ok';
    _state.health_backoff_ms = 8000;
    _hideBanner();
    _hideOverlay();
  }

  function _markOffline(reason){
    _state.health_state = 'offline';
    const prev = Number(_state.health_backoff_ms||2000)||2000;
    _state.health_backoff_ms = Math.max(2000, Math.min(30000, prev * 2));
    _setPill('offline');
    _showBanner('offline', 'Backend offline', String(reason || '').trim());
    _showOverlay('Backend offline', String(reason || '').trim());
  }

  async function _pingOnce(){
    // Prefer stable game/API health endpoints; /health is only a legacy fallback.
    const base = apiBase();
    if (!base) return;
    const urls = [base + '/api/game/health', base + '/api/health', base + '/health'];

    const controller = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    const signal = controller ? controller.signal : undefined;
    const t0 = _nowTs();
    let timeoutId = null;
    try {
      if (controller) {
        timeoutId = setTimeout(function(){ try { controller.abort(); } catch(e) {} }, 1500);
      }
      let ok = false;
      for (let i = 0; i < urls.length; i++) {
        const u = urls[i];
        try {
          const r = await fetch(u, { method: 'GET', cache: 'no-store', signal });
          if (r && r.status >= 200 && r.status <= 499) { ok = true; break; }
        } catch(e) {
          // Try next URL.
        }
      }
      if (!ok) {
        _markOffline('health check failed');
        return;
      }
      _markOk(_nowTs() - t0);
    } catch(e) {
      const msg = String(e && (e.name || e.message || e) || '');
      if (msg.includes('Abort') || msg.includes('aborted')) {
        _markOffline('health timeout');
      } else {
        _markOffline(msg);
      }
    } finally {
      if (timeoutId !== null) {
        try { clearTimeout(timeoutId); } catch(e) {}
      }
    }
  }

  function _start(){
    // Run only once.
    if (window.__AURION_API_HEALTH_STARTED) return;
    window.__AURION_API_HEALTH_STARTED = true;
    // UI build pill: player-grade version signal.
    try {
      const pill = document.getElementById('uiBuildPill');
      const build = String(window.__AURION_UI_BUILD || '').trim();
      if (pill && build) pill.innerHTML = 'UI: <b>' + build + '</b>';
    } catch(e) {}

    // Net pill baseline.
    try {
      const net = document.getElementById('netInFlightPill');
      if (net) net.innerHTML = 'Net: <b>0</b>';
    } catch(e) {}
    _setPill('checking…');
    // Initial ping quickly, then adaptive periodic loop (reduced churn).
    _state.health_state = 'checking';
    _state.health_backoff_ms = 8000;
    let _timer = null;
    function _schedule(ms){
      const next = Math.max(2000, Math.min(30000, Number(ms||0)||8000));
      try { if (_timer !== null) clearTimeout(_timer); } catch(e) {}
      _timer = setTimeout(_loop, next);
    }
    async function _loop(){
      // When tab is hidden, poll slowly.
      const hidden = !!(document && document.hidden);
      await _pingOnce();
      if (hidden) { _schedule(15000); return; }
      if (_state.health_state === 'offline') {
        _schedule(_state.health_backoff_ms);
      } else {
        _schedule(8000);
      }
    }
    try { setTimeout(_loop, 150); } catch(e) {}
    try {
      document.addEventListener('visibilitychange', function(){
        _schedule(document.hidden ? 15000 : (_state.health_state === 'offline' ? _state.health_backoff_ms : 8000));
      });
    } catch(e) {}
  }

  // Export minimal hooks for the fetch layer.
  window.__AURION_API_HEALTH = {
    markOk: _markOk,
    markOffline: _markOffline,
    showBanner: _showBanner,
  };

  // Start after DOM is ready.
  if (document.readyState === 'complete' || document.readyState === 'interactive') {
    _start();
  } else {
    window.addEventListener('DOMContentLoaded', _start);
  }
})();

const UI_MODE = String(new URLSearchParams(location.search).get("mode") || "play").toLowerCase();
function isDevUI() { return UI_MODE === "dev"; }

// KROK 23: Quest panel state flags
window.__questReportOpened = window.__questReportOpened || false;
window.__questReplayOpened = window.__questReplayOpened || false;
window.__questLastReportId = window.__questLastReportId || "";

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

// KROK 13.3 + KROK 19: Apply mode visibility (PLAY vs DEV) + ALPHA panels to DEV-only
function applyModeVisibility() {
  try {
    const mode = (typeof uiGetMode === 'function') ? uiGetMode() : 'play';
    const isDev = (mode === 'dev');
    
    // Ensure strategy layout is visible in PLAY mode
    const travianRoot = window.__AURION_$('travianRoot');
    if (travianRoot) {
      if (!isDev) {
        travianRoot.style.display = '';
        // Setup strategy layout if not already done
        if (typeof setupTravianLayout === 'function' && !window.__travianLayoutApplied) {
          try { setupTravianLayout(); } catch(e) {}
        }
      } else {
        travianRoot.style.display = '';
      }
    }
    
    // Hide dev-only elements in PLAY mode
    if (!isDev) {
      // Hide legacy dev-only class nodes (older HTML uses class="devOnly").
      // Use style.display only; do not remove nodes to keep belief/contract anchors stable.
      const devOnlyByClass = document.querySelectorAll('.devOnly');
      for (let i = 0; i < devOnlyByClass.length; i++) {
        try { devOnlyByClass[i].style.display = 'none'; } catch(e) {}
      }

      // Hide all elements with data-dev-only="1"
      const devElements = document.querySelectorAll('[data-dev-only="1"]');
      devElements.forEach(el => {
        try { el.style.display = 'none'; } catch(e) {}
      });
      
      // Keep the start/continue launcher visible in PLAY mode.
      // (It will be hidden later by the session/bootstrap flow when the game is ready.)
      const betaOpen = window.__AURION_$('betaOpenCard');
      if (betaOpen) betaOpen.style.display = '';
      
      // Hide mode toggle in PLAY mode (only show in DEV)
      const modeToggle = window.__AURION_$('modeToggle');
      if (modeToggle && modeToggle.parentElement) {
        modeToggle.parentElement.style.display = 'none';
      }
      
      // Hide dev console
      const devConsole = window.__AURION_$('devConsoleBox');
      if (devConsole) devConsole.style.display = 'none';
      
      // Hide legacy dev onboarding box (player onboarding is betaOnboardingCard).
      const onboardingBox = window.__AURION_$('onboardingBox');
      if (onboardingBox) onboardingBox.style.display = 'none';
    } else {
      // DEV mode: show dev elements
      const devOnlyByClass = document.querySelectorAll('.devOnly');
      for (let i = 0; i < devOnlyByClass.length; i++) {
        try { devOnlyByClass[i].style.display = ''; } catch(e) {}
      }

      const devElements = document.querySelectorAll('[data-dev-only="1"]');
      devElements.forEach(el => {
        try { el.style.display = ''; } catch(e) {}
      });
      
      // Show mode toggle in DEV mode
      const modeToggle = window.__AURION_$('modeToggle');
      if (modeToggle && modeToggle.parentElement) {
        modeToggle.parentElement.style.display = '';
      }
    }
    
    // KROK 19: PLAY mode: hide ALPHA panels (Hero/Magic/Mafia/Research/Expeditions)
    const alphaPanels = [
      'heroWrap',           // Hero(ALPHA)
      'magicCard',          // Magic/Alchemy
      'mafiaCard',          // Mafia(ALPHA)
      'researchCard',       // Research(ALPHA) - if exists
      'expeditionBox',      // Expeditions(ALPHA)
      'advancedDetails',    // Advanced details
    ];
    
    // PLAY mode: hide dev-only panels
    const devOnlyNodes = document.querySelectorAll("[data-dev-only='1']");
    for (let i = 0; i < devOnlyNodes.length; i++) {
      try {
        devOnlyNodes[i].style.display = isDev ? "" : "none";
      } catch(e) {}
    }
    
    // KROK 19: PLAY mode: hide ALPHA panels
    if (!isDev) {
      for (const panelId of alphaPanels) {
        try {
          const el = window.__AURION_$(panelId);
          if (el) el.style.display = "none";
        } catch(e) {}
      }
      
      // Also hide all data-advanced panels unless quest-unlocked
      const advancedNodes = document.querySelectorAll("[data-advanced='1']");
      for (let i = 0; i < advancedNodes.length; i++) {
        try {
          const el = advancedNodes[i];
          if (el && !el.hasAttribute('data-quest-unlocked')) {
            el.style.display = "none";
          }
        } catch(e) {}
      }
    } else {
      // DEV mode: show all panels
      for (const panelId of alphaPanels) {
        try {
          const el = window.__AURION_$(panelId);
          if (el) el.style.display = "";
        } catch(e) {}
      }
    }
    
    // Update body class for CSS selectors
    if (isDev) {
      document.body.classList.add('devOn');
    } else {
      document.body.classList.remove('devOn');
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("applyModeVisibility failed: " + e);
  }
}

// UI Game Mode: Sessions first (session login flow)
async function bootSessionsFirst() {
  try {
    const pid = playerId();
    const r = await apiGet("/api/game/sessions?player_id=" + encodeURIComponent(pid));
    const sessionsBox = window.__AURION_$("sessionsBox");
    if (!sessionsBox) return;
    
    if (r && r.status === 200 && r.data && Array.isArray(r.data.items) && r.data.items.length > 0) {
      // Has sessions -> show Continue option
      sessionsBox.style.display = "";
      // Populate session select
      const sel = window.__AURION_$("sessionSelect");
      if (sel) {
        sel.innerHTML = '<option value="">default</option>';
        for (const s of r.data.items) {
          const opt = document.createElement("option");
          opt.value = String(s.session_id || "");
          opt.textContent = String(s.name || s.session_id || "Session");
          sel.appendChild(opt);
        }
      }
      // Setup Continue button
      const continueBtn = window.__AURION_$("sessionRefresh");
      if (continueBtn) {
        continueBtn.textContent = "Continue";
        continueBtn.onclick = async () => {
          const sel = window.__AURION_$("sessionSelect");
          const sessionId = sel ? String(sel.value || "") : "";
          if (sessionId) {
            try {
              window.localStorage.setItem("aurion_session_id", sessionId);
              await refreshAll();
              sessionsBox.style.display = "none";
              travianTab("village");
            } catch(e) {
              betaToast("Failed to continue session: " + e);
            }
          } else {
            await refreshAll();
            sessionsBox.style.display = "none";
          }
        };
      }
    } else {
      // No sessions -> hide sessions box, show New Game
      sessionsBox.style.display = "none";
    }
  } catch (e) {
    // fail-quiet: nech default start
    const sessionsBox = window.__AURION_$("sessionsBox");
    if (sessionsBox) sessionsBox.style.display = "none";
  }
}





// --- classic village-strategy PLAY layout (player POV) ---
function setupTravianLayout(){
  if (window.__travianLayoutApplied) return;
  window.__travianLayoutApplied = true;

  // PLAY surface: hide marketing/launcher chrome to keep the map dominant.
  try {
    const gb = document.getElementById('gameBrand');
    if (gb) gb.style.display = 'none';
    const beta = document.getElementById('betaOpenCard');
    if (beta) beta.style.display = 'none';
  } catch (e) {}

  const root = window.__AURION_$('app') || document.body;

  // KROK 141: Game HUD top bar + mission CTA (UI-only, obvious change).
  try {
    if (!document.getElementById('gameHudTop')) {
      const hud = document.createElement('div');
      hud.id = 'gameHudTop';
      hud.className = 'card';
      hud.style.margin = '10px auto 0 auto';
      hud.style.maxWidth = '1400px';
      hud.style.padding = '10px 12px';
      hud.style.display = 'flex';
      hud.style.alignItems = 'center';
      hud.style.justifyContent = 'space-between';
      hud.style.gap = '10px';
      hud.style.borderRadius = '14px';
      hud.style.position = 'sticky';
      hud.style.top = '60px';
      hud.style.zIndex = '60';
      hud.innerHTML = `
        <div style="display:flex; flex-direction:column; gap:2px;">
          <div style="font-weight:700; font-size:16px;">Aurion</div>
          <div class="small" style="opacity:.85;">Your next step is always one click away.</div>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
          <span class="pill" id="hudTick">tick: ?</span>
          <span class="pill" id="hudRes">W ?  C ?  I ?  F ?</span>
          <button class="btn primary" id="btnHudNext">Go to Village</button>
        </div>
      `;
      root.insertBefore(hud, root.firstChild);
      const b = document.getElementById('btnHudNext');
      if (b && !b.__aurion_bound) {
        b.__aurion_bound = true;
        // Default action: go to Village tab. This can be overridden by __ui_hud_refresh().
        window.__ui_hud_next_action = function(){ try { if (typeof window.travianTab === 'function') window.travianTab('village'); } catch(e) {} };
        b.addEventListener('click', () => { try { if (typeof window.__ui_hud_next_action === 'function') window.__ui_hud_next_action(); } catch (e) {} });
      }

      // HUD refresh hook: update tick/resources + the "Next" button to match the current game state.
      window.__ui_hud_refresh = function(status){
        try {
          const st = (status && typeof status === 'object') ? status : (window.__lastStatus || null);
          const tick = (st && (st.tick ?? (st.world && st.world.tick))) ?? 0;
          const hudTick = document.getElementById('hudTick');
          if (hudTick) hudTick.textContent = 'tick: ' + String(tick);

          // Resource pills are best-effort; keep placeholders when missing.
          const hudRes = document.getElementById('hudRes');
          if (hudRes) {
            const r = (st && (st.resources || (st.me && st.me.resources) || (st.wallet && st.wallet.resources))) || null;
            const w = (r && (r.wood ?? r.W)) ?? '?';
            const c = (r && (r.clay ?? r.C)) ?? '?';
            const i = (r && (r.iron ?? r.I)) ?? '?';
            const f = (r && (r.food ?? r.F)) ?? '?';
            hudRes.textContent = 'W ' + String(w) + '  C ' + String(c) + '  I ' + String(i) + '  F ' + String(f);
          }

          const btn = document.getElementById('btnHudNext');
          if (!btn) return;

          const pid = (typeof playerId === 'function') ? playerId() : '';
          const me = st && (st.me || st.player || null);
          const vid = (me && (me.village_id || (me.village && me.village.id))) || st.village_id || '';
          if (!pid) {
            btn.textContent = 'Register';
            window.__ui_hud_next_action = function(){
              try {
                if (typeof window.newGame === 'function') { window.newGame(); return; }
                if (typeof window.travianTab === 'function') window.travianTab('more');
              } catch(e) {}
            };
            return;
          }
          if (!vid) {
            btn.textContent = 'Create Village';
            window.__ui_hud_next_action = function(){
              try {
                if (typeof window.createVillageNow === 'function') { window.createVillageNow(); return; }
                if (typeof window.travianTab === 'function') window.travianTab('village');
              } catch(e) {}
            };
            return;
          }
          btn.textContent = 'Go to Village';
          window.__ui_hud_next_action = function(){ try { if (typeof window.travianTab === 'function') window.travianTab('village'); } catch(e) {} };
        } catch(e) {}
      };
    }
  } catch (e) {}

  // Create grid shell.
  const shell = document.createElement('div');
  shell.id = 'playShell';
  // Desktop-first: map is the primary surface.
  shell.style.maxWidth = '1400px';
  shell.style.margin = '10px auto 0 auto';
  shell.style.padding = '0 10px';
  shell.style.display = 'grid';
  shell.style.gridTemplateColumns = 'minmax(0, 1fr) 380px';
  shell.style.gridTemplateRows = '1fr auto';
  shell.style.gridTemplateAreas = '"map sidebar" "action action"';
  shell.style.gap = '12px';
  shell.style.alignItems = 'stretch';

  // Map
  const mapCard = window.__AURION_$('mapCard');
  if (mapCard){
    mapCard.style.gridArea = 'map';
    mapCard.style.marginTop = '0';
    // Make the map feel like the "screen", not a small widget.
    mapCard.style.minHeight = 'calc(100vh - 240px)';
  }

  // Sidebar should explain "what to do" and keep the player oriented.
  // Keep only: home (progress/next), tile detail/actions, village scene.
  // Everything else goes under a single collapsible "More" drawer.
  const sidebar = document.createElement('div');
  sidebar.id = 'playSidebar';
  sidebar.style.gridArea = 'sidebar';
  sidebar.style.display = 'flex';
  sidebar.style.flexDirection = 'column';
  sidebar.style.gap = '12px';
  sidebar.style.position = 'sticky';
  sidebar.style.top = '110px';
  sidebar.style.maxHeight = 'calc(100vh - 170px)';
  sidebar.style.overflow = 'auto';

  const homeCard = window.__AURION_$('villageHomeCard');
  if (homeCard){
    homeCard.style.marginTop = '0';
  }

  const tileActionCard = window.__AURION_$('tileActionCard');
  if (tileActionCard){
    tileActionCard.style.marginTop = '0';
  }

  const villageSceneCard = window.__AURION_$('villageSceneCard');
  if (villageSceneCard){
    villageSceneCard.style.marginTop = '0';
  }

  // Collapsible "More" drawer: shell owns the <details> element; here we only build card nodes.
  const loadoutCard = document.createElement('div');
  loadoutCard.className = 'card';
  loadoutCard.id = 'loadoutCard';
  loadoutCard.style.marginTop = '0';
  loadoutCard.innerHTML = `
      <details id="loadoutDetails">
        <summary><b>Loadout</b> <span class="small" style="opacity:.75; margin-left:6px">Squad + Gear + Spellbook</span></summary>
        <div style="margin-top:10px">
          <div class="small" style="opacity:.85;">Defaults auto-apply to Tile action.</div>
          <div class="row" style="margin-top:8px; gap:8px; flex-wrap:wrap; align-items:flex-end;">
            <div style="min-width:220px; flex:1;">
              <div class="small">Squad preset</div>
              <select id="loadoutSquad" style="width:100%;"></select>
            </div>
            <div style="min-width:120px;">
              <div class="small">tactic</div>
              <select id="loadoutTactic" style="width:100%;">
                <option value="raid">raid</option>
                <option value="defensive">defensive</option>
                <option value="aggressive">aggressive</option>
              </select>
            </div>
            <button id="saveLoadoutBtn" style="min-width:120px;">Save</button>
          </div>

          <div style="margin-top:10px;">
            <div class="small" style="opacity:.85;">Gear bonuses (flat, UI-only for now)</div>
            <div class="row" style="margin-top:6px; gap:8px; flex-wrap:wrap;">
              <div><div class="small">atk</div><input id="loadoutGearAtk" style="width:90px;" placeholder="0" /></div>
              <div><div class="small">def</div><input id="loadoutGearDef" style="width:90px;" placeholder="0" /></div>
              <div><div class="small">scan</div><input id="loadoutGearScan" style="width:90px;" placeholder="0" /></div>
              <div><div class="small">loot</div><input id="loadoutGearLoot" style="width:90px;" placeholder="0" /></div>
            </div>
          </div>

          <div style="margin-top:10px;">
            <div class="small" style="opacity:.85;">Spellbook (keys, up to 3)</div>
            <div class="row" style="margin-top:6px; gap:8px; flex-wrap:wrap;">
              <input id="loadoutSpell1" style="width:160px;" placeholder="spell_1" />
              <input id="loadoutSpell2" style="width:160px;" placeholder="spell_2" />
              <input id="loadoutSpell3" style="width:160px;" placeholder="spell_3" />
            </div>
            <div class="row" style="margin-top:6px; gap:8px; flex-wrap:wrap;">
              <button id="btnLoadoutCatalog">Catalog</button>
              <button id="btnLoadoutCast1">Cast #1 on selected tile</button>
            </div>
          </div>

          <div class="small" id="loadoutOut" style="margin-top:8px; opacity:.85;"></div>
        </div>
      </details>
    `;

  const logsDetails = document.createElement('details');
  logsDetails.id = 'playLogsDetails';
  logsDetails.open = false;
  logsDetails.innerHTML = `<summary>Log / Reports</summary><div id="playLogsBody" style="margin-top:8px;"></div>`;

  const supportDetails = document.createElement('details');
  supportDetails.id = 'playSupportDetails';
  supportDetails.open = false;
  supportDetails.innerHTML = `
    <summary>Support / Bug report</summary>
    <div style="margin-top:8px">
      <div class="small" style="opacity:.85;">If something breaks, export a deterministic support bundle and attach it to your report.</div>
      <div class="row" style="margin-top:8px; gap:8px; flex-wrap:wrap;">
        <button id="btnSupportBundle" style="min-width:220px;">Download support bundle</button>
        <button id="btnCopyActionLog" style="min-width:200px;">Copy action log</button>
      </div>
      <div class="small" id="supportOut" style="margin-top:8px; opacity:.85;"></div>
    </div>
  `;

  // Action bar (bottom)
  const actionBar = window.__AURION_$('actionBar');
  if (actionBar){
    actionBar.style.gridArea = 'action';
    actionBar.style.position = 'sticky';
    actionBar.style.bottom = '0';
    actionBar.style.zIndex = '50';
    actionBar.style.background = 'rgba(18,24,32,.95)';
    actionBar.style.backdropFilter = 'blur(6px)';
    actionBar.style.border = '1px solid rgba(255,255,255,.12)';
    actionBar.style.borderRadius = '14px';
    actionBar.style.padding = '10px';
    actionBar.style.marginTop = '0';
    actionBar.style.flexWrap = 'wrap';
    actionBar.style.maxHeight = '120px';
    actionBar.style.overflow = 'auto';
  }

  // Mount: we keep DOM nodes, but move the key ones into the shell.
  // We do NOT destroy dev/other sections; those will be moved into logsDetails in PLAY.
  if (mapCard) shell.appendChild(mapCard);

  if (homeCard) sidebar.appendChild(homeCard);
  if (tileActionCard) sidebar.appendChild(tileActionCard);
  if (villageSceneCard) sidebar.appendChild(villageSceneCard);

  // Collapsible "More" drawer (market, reports, loadout, logs...).
  const moreDetails = document.createElement('details');
  moreDetails.className = 'aurionMoreDrawer';
  moreDetails.open = false;
  const moreSummary = document.createElement('summary');
  moreSummary.textContent = 'More';
  moreSummary.style.cursor = 'pointer';
  moreSummary.style.userSelect = 'none';
  moreDetails.appendChild(moreSummary);
  moreDetails.appendChild(loadoutCard);
  moreDetails.appendChild(logsDetails);
  moreDetails.appendChild(supportDetails);
  sidebar.appendChild(moreDetails);
  shell.appendChild(sidebar);
  if (actionBar) shell.appendChild(actionBar);

  // Force advanced panels collapsed on fresh PLAY layout (players-first surface).
  try {
    const d = loadoutCard.querySelector('details');
    if (d) d.open = false;
  } catch (e) {}
  try {
    const ld = window.__AURION_$('playLogs');
    if (ld) ld.open = false;
  } catch (e) {}

  // Insert shell near top of root content.
  root.insertBefore(shell, root.firstChild);

  // Move heavy panels into Log / Reports (collapsed) in PLAY.
  try { _moveToPlayLogs(); } catch(e) {}

  // Init loadout UI.
  try { loadoutInitUI(); } catch(e) {}

  // Support buttons (no inline onclick).
  try {
    const sb = document.getElementById('btnSupportBundle');
    if (sb && !sb.__aurion_bound) {
      sb.__aurion_bound = true;
      sb.addEventListener('click', () => { try { supportBundleDownload(); } catch (e) {} });
    }
    const al = document.getElementById('btnCopyActionLog');
    if (al && !al.__aurion_bound) {
      al.__aurion_bound = true;
      al.addEventListener('click', () => { try { supportCopyActionLog(); } catch (e) {} });
    }
  } catch (e) {}

  // KROK 141: Loadout buttons use listeners (no inline onclick).
  try {
    const b1 = document.getElementById('btnLoadoutCatalog');
    if (b1 && !b1.__aurion_bound) {
      b1.__aurion_bound = true;
      b1.addEventListener('click', () => { try { if (typeof openSpells === 'function') openSpells(); } catch (e) {} });
    }
    const b2 = document.getElementById('btnLoadoutCast1');
    if (b2 && !b2.__aurion_bound) {
      b2.__aurion_bound = true;
      b2.addEventListener('click', () => { try { if (typeof castSpellFromLoadout === 'function') castSpellFromLoadout(); } catch (e) {} });
    }
  } catch (e) {}
}

async function supportBundleDownload(){
  const out = document.getElementById('supportOut');
  try { if (out) out.textContent = 'Exporting...'; } catch(e) {}
  const payload = { tick: (typeof currentTick === 'function' ? currentTick() : -1) };
  const r = await fetch(apiBase() + '/api/ops/support_bundle/export', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  let j = null;
  try { j = await r.json(); } catch(e) { j = null; }
  if (!r.ok || !j || !j.ok || !j.download_url){
    const msg = (j && (j.error || j.detail)) ? String(j.error || j.detail) : ('HTTP ' + r.status);
    try { if (out) out.textContent = 'Support bundle failed: ' + msg; } catch(e) {}
    throw new Error('support_bundle_failed: ' + msg);
  }
  try { if (out) out.textContent = 'Downloading...'; } catch(e) {}
  // Trigger browser download
  window.location.href = String(j.download_url);
  try { if (out) out.textContent = 'Downloaded: ' + String(j.bundle_name||'bundle'); } catch(e) {}
}

function supportCopyActionLog(){
  const out = document.getElementById('supportOut');
  const arr = (window.__ui_safe && typeof window.__ui_safe.getActionLog === 'function') ? window.__ui_safe.getActionLog() : [];
  const txt = Array.isArray(arr) ? arr.join('\n') : '';
  try {
    navigator.clipboard.writeText(txt);
    if (out) out.textContent = 'Action log copied.';
  } catch(e){
    if (out) out.textContent = 'Copy failed.';
  }
}

function setupTravianPlayLayout(){
  // Back-compat: earlier builds called this name
  try { setupTravianLayout(); } catch(e) {}
}


function _moveToPlayLogs(){
  const body = window.__AURION_$('playLogsBody');
  if (!body) return;
  // PLAY mode: move dev/ops-heavy panels away from the main surface.
  // Goal: map + village feel like a classic strategy game, not a toolbox of cards.
  const ids = [
    // Existing heavy panels
    'inventoryBox','dungeonBox','expeditionBox','inboxWrap','feedWrap','reportsWrap','doctorWrap','seasonBox','researchCard','mafiaCard','daoCard',
    // Product/ops cards that visually read as "dev console" for players
    'walletCard','regionsCard','craftingCard','shopCard',
    'allianceCard','marketCard','tickSummaryCard','villagesCard',
    'happyPathCard','commandBuilderCard'
  ];
  for (const id of ids){
    const el = window.__AURION_$(id);
    if (el) body.appendChild(el);
  }
}



// --- Loadout (Squad + Gear + Spellbook) ---
function _loadoutKey(){ return 'aurion.loadout.v1'; }
function loadoutGet(){
  try {
    const raw = String(localStorage.getItem(_loadoutKey())||'');
    if (!raw) return null;
    const o = JSON.parse(raw);
    return (o && typeof o === 'object') ? o : null;
  } catch(e){ return null; }
}
function loadoutSet(o){
  try { localStorage.setItem(_loadoutKey(), JSON.stringify(o||{})); } catch(e) {}
}
function loadoutInitUI(){
  const sel = window.__AURION_$('loadoutSquad');
  if (sel){
    sel.innerHTML='';
    const arr = (window.__squadPresets && Array.isArray(window.__squadPresets)) ? window.__squadPresets : [];
    for (let i=0;i<arr.length;i++){
      const it = arr[i];
      const opt = document.createElement('option');
      opt.value = String(i);
      opt.textContent = String(it.name||('squad_'+i));
      sel.appendChild(opt);
    }
  }
  const o = loadoutGet() || {};
  if (sel && sel.options.length){
    const v = String(o.squad_idx!=null ? o.squad_idx : '0');
    sel.value = v;
    if (!sel.value) sel.value = sel.options[0].value;
  }
  const g1=window.__AURION_$('gearAtk'); if(g1) g1.value=String((o.gear&&o.gear.atk)!=null?o.gear.atk:'');
  const g2=window.__AURION_$('gearDef'); if(g2) g2.value=String((o.gear&&o.gear.def)!=null?o.gear.def:'');
  const g3=window.__AURION_$('gearScan'); if(g3) g3.value=String((o.gear&&o.gear.scan)!=null?o.gear.scan:'');
  const g4=window.__AURION_$('gearLoot'); if(g4) g4.value=String((o.gear&&o.gear.loot)!=null?o.gear.loot:'');
  const s1=window.__AURION_$('spell1'); if(s1) s1.value=String((o.spells&&o.spells[0])||'');
  const s2=window.__AURION_$('spell2'); if(s2) s2.value=String((o.spells&&o.spells[1])||'');
  const s3=window.__AURION_$('spell3'); if(s3) s3.value=String((o.spells&&o.spells[2])||'');
}
function loadoutSave(){
  const sel = window.__AURION_$('loadoutSquad');
  const squad_idx = sel ? parseInt(String(sel.value||'0'),10) : 0;
  function _n(id){
    const el=window.__AURION_$(id);
    const v = el ? String(el.value||'').trim() : '';
    if (!v) return null;
    const n=parseInt(v,10);
    return Number.isFinite(n) ? n : null;
  }
  const o = {
    squad_idx: Number.isFinite(squad_idx)?squad_idx:0,
    gear: { atk:_n('gearAtk'), def:_n('gearDef'), scan:_n('gearScan'), loot:_n('gearLoot') },
    spells: [String((window.__AURION_$('spell1')||{}).value||'').trim(), String((window.__AURION_$('spell2')||{}).value||'').trim(), String((window.__AURION_$('spell3')||{}).value||'').trim()].filter(x=>x)
  };
  loadoutSet(o);
  const out=window.__AURION_$('loadoutOut'); if(out) out.textContent='saved';
  loadoutApplyToTile();
}
function loadoutApplyToTile(){
  // Apply squad part to tile action card fields.
  const o = loadoutGet() || {};
  const arr = (window.__squadPresets && Array.isArray(window.__squadPresets)) ? window.__squadPresets : [];
  const it = arr[(o.squad_idx!=null?o.squad_idx:0)] || arr[0] || null;
  if (it){
    const mil=window.__AURION_$('tileSquadMil'); if(mil) mil.value=String(it.militia??'');
    const arch=window.__AURION_$('tileSquadArch'); if(arch) arch.value=String(it.archer??'');
    const tac=window.__AURION_$('tileTactic'); if(tac && it.tactic) tac.value=String(it.tactic);
  }
  // Show gear/spellbook summary.
  const out=window.__AURION_$('loadoutOut');
  if (out){
    const g=o.gear||{};
    const sp=Array.isArray(o.spells)?o.spells:[];
    out.textContent = `applied: gear(atk:${g.atk??0}, def:${g.def??0}, scan:${g.scan??0}, loot:${g.loot??0}), spells=[${sp.join(', ')}]`;
  }
}
async function openSpells(){
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? '/api/game/spells' : `/api/game/spells?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  // Render compactly into statusOut (does not affect game state)
  show('statusOut', r);
}
function playerHasVillage(){
  try {
    const st = window.__lastStatus || null;
    if (!st || typeof st !== 'object') return false;
    const v = st.village || {};
    const vid = String(v.id || st.village_id || v.village_id || '');
    return !!vid.trim();
  } catch(e){ return false; }
}

// --- Squad defaults (simple preset stored locally) ---
function _squadPresetKey(){ return 'aurion.squad_preset.v1'; }
function getSquadPreset(){
  try {
    const raw = localStorage.getItem(_squadPresetKey()) || '';
    if (!raw) return {militia:5, archer:0, tactic:'raid'};
    const o = JSON.parse(raw);
    return {
      militia: Math.max(0, parseInt(o.militia||0,10)||0),
      archer: Math.max(0, parseInt(o.archer||0,10)||0),
      tactic: String(o.tactic||'raid')
    };
  } catch(e){ return {militia:5, archer:0, tactic:'raid'}; }
}
function setSquadPresetFromTileInputs(){
  try {
    const mil = parseInt(String((window.__AURION_$('tileSquadMil')||{}).value||'0'),10)||0;
    const arch = parseInt(String((window.__AURION_$('tileSquadArch')||{}).value||'0'),10)||0;
    const tac = String((window.__AURION_$('tileTactic')||{}).value||'raid');
    localStorage.setItem(_squadPresetKey(), JSON.stringify({militia:mil, archer:arch, tactic:tac}));
    const out = window.__AURION_$('mapActionEta');
    if (out) out.textContent = `Squad preset saved: mil=${mil} arch=${arch} tactic=${tac}`;
  } catch(e) {}
}
function applySquadPresetToTileCard(force){
  try {
    const s = getSquadPreset();
    const mil = window.__AURION_$('tileSquadMil');
    const arch = window.__AURION_$('tileSquadArch');
    const tac = window.__AURION_$('tileTactic');
    if (mil && (force || !String(mil.value||'').trim())) mil.value = String(s.militia||0);
    if (arch && (force || !String(arch.value||'').trim())) arch.value = String(s.archer||0);
    if (tac && (force || !String(tac.value||'').trim())) tac.value = String(s.tactic||'raid');
  } catch(e) {}
}

{
  const el = window.__AURION_$("apiBaseBox");
  if (el) el.innerText = API_BASE;
}

// P51: dev sessions. Selected session_id is appended to all API calls.
function getSessionId() {
  try { return String(localStorage.getItem("aurion.session_id") || ""); } catch(e) { return ""; }
}
function setSessionId(v) {
  try { localStorage.setItem("aurion.session_id", String(v || "")); } catch(e) {}
}

function _apiUrl(path) {
  // UI code historically used paths prefixed with "/api/...".
  // In single-origin mode API_BASE already ends with "/api", so avoid "/api/api/...".
  let p = String(path || "");
  if (!p.startsWith("/")) p = "/" + p;
  const base = String(API_BASE || "");
  if (base.endsWith("/api") && p.startsWith("/api/")) {
    p = p.slice(4); // remove leading "/api"
  }
  let url = `${base}${p}`;
  try {
    if (isDevUI()) {
      const sid = getSessionId();
      if (sid) {
        const u = new URL(url, window.location.origin);
        if (!u.searchParams.get("session_id")) u.searchParams.set("session_id", sid);
        url = u.toString();
      }
    }
  } catch(e) {}

  // Local dev convenience: when not running inside Telegram (no initData),
  // many endpoints allow explicit player_id for 127.0.0.1. Add it implicitly
  // to avoid 400s on quick actions (scout/attack/etc.).
  try {
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    if (!hasInit) {
      const u = new URL(url, window.location.origin);
      const isGameApi = u.pathname.startsWith("/api/game/");
      if (isGameApi && !u.searchParams.get("player_id")) {
        u.searchParams.set("player_id", playerId());
        url = u.toString();
      }
    }
  } catch (e) {}
  return url;
}

// Deterministic request ID counter (no time, no random)
window.__aurionReqSeq = window.__aurionReqSeq || 0;

function reqId(prefix){
  window.__aurionReqSeq = (window.__aurionReqSeq || 0) + 1;
  const pid = playerId();
  return `${prefix}_${pid || 'anon'}_${window.__aurionReqSeq}`;
}

function tgUserId() {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.initDataUnsafe && Telegram.WebApp.initDataUnsafe.user) {
      return Telegram.WebApp.initDataUnsafe.user.id;
    }
  } catch(e) {}
  return null;
}

// KROK 12: Use single source of truth for player ID
function playerId() {
  // Cache to prevent UI recursion storms (uiGetPlayerId <-> playerId).
  try {
    const cached = String(window.__aurion_cached_player_id || "").trim();
    if (cached) return cached;
  } catch (e) {}

  // Re-entrancy guard: if resolution is already in progress, use a stable fallback.
  if (window.__aurion_player_id_resolving) {
    try {
      const last = String(window.localStorage.getItem("aurion.last_player_id") || "").trim();
      if (last) return last;
    } catch (e) {}
    return "tg_123";
  }

  window.__aurion_player_id_resolving = true;
  try {
    // Prefer uiGetPlayerId if available (from ui_state.js). MUST be recursion-safe.
    if (typeof uiGetPlayerId === 'function') {
      const pid = String(uiGetPlayerId() || "").trim();
      if (pid) {
        window.__aurion_cached_player_id = pid;
        try { window.localStorage.setItem("aurion.last_player_id", pid); } catch (e) {}
        return pid;
      }
    }

    // Fallback: derive from Telegram user.
    const uid = tgUserId();
    if (uid != null) {
      const pid = `tg_${uid}`;
      window.__aurion_cached_player_id = pid;
      try { window.localStorage.setItem("aurion.last_player_id", pid); } catch (e) {}
      return pid;
    }

    // Fallback: stored last player.
    try {
      const last = String(window.localStorage.getItem("aurion.last_player_id") || "").trim();
      if (last) {
        window.__aurion_cached_player_id = last;
        return last;
      }
    } catch (e) {}

    // Final stable dev default.
    window.__aurion_cached_player_id = "tg_123";
    return "tg_123";
  } finally {
    window.__aurion_player_id_resolving = false;
  }
}

// UI-only guard: some actions should be disabled when the world is hard-blocked.
// Older UI builds referenced this helper but it was missing, causing runtime errors.
function _isWorldHardBlocked() {
  // We don't have a dedicated endpoint yet. Keep it simple: never hard-block in UI.
  // Any real restriction must be enforced server-side.
  return false;
}

// Back-compat: some buttons call runFastExpedition() but the implementation
// lives in runFastExpeditionInstant().
function runFastExpedition() {
  return runFastExpeditionInstant();
}

function getQS(name) {
  const u = new URL(window.location.href);
  return u.searchParams.get(name);
}
function setQS(name, value) {
  const u = new URL(window.location.href);
  u.searchParams.set(name, value);
  window.history.replaceState({}, "", u.toString());
}

function getWebToken() {
  try {
    const u = new URL(window.location.href);
    const q = String(u.searchParams.get("token") || "").trim();
    if (q) return q;
    const ls = String(window.localStorage.getItem("aurion_web_token") || "").trim();
    return ls;
  } catch {
    return "";
  }
}

// Web-only player id (guest session). Used for launcher-style deep links.
// Must never throw.
function getWebPlayerId() {
  try {
    const v = String(window.localStorage.getItem("aurion_player_id") || "").trim();
    if (v) return v;
  } catch(e) {}
  try {
    const last = String(window.localStorage.getItem("aurion.last_player_id") || "").trim();
    if (last) return last;
  } catch(e) {}
  try {
    return String(playerId() || "").trim() || "tg_123";
  } catch(e) {
    return "tg_123";
  }
}


// Web guest session creation must be single-flight.
// Multiple UI modules request session in parallel on cold load.
// Without a guard, the browser hammers /api/game/beta/start and trips the server rate limit.
let __web_guest_inflight = null;

function _lsGet(name){
  try { return String(window.localStorage.getItem(name) || ""); } catch (_e) { return ""; }
}
function _lsSet(name, value){
  try { window.localStorage.setItem(name, String(value)); } catch (_e) {}
}

// Back-compat: some UI codepaths still call lsGet/lsSet.
// Keep wrappers so the UI never crashes on ReferenceError.
function lsGet(name){
  return _lsGet(name);
}
function lsSet(name, value){
  return _lsSet(name, value);
}

function _betaStartBackoffMs(failCount){
  // Deterministic exponential backoff, no jitter.
  // 0 -> 0, 1 -> 2000, 2 -> 4000, 3 -> 8000, ... capped.
  const n = Math.max(0, Math.min(6, Number(failCount || 0) || 0));
  if (n <= 0) return 0;
  return Math.min(30000, 2000 * (2 ** (n - 1)));
}

function ensureWebGuestSession(desiredName){
  // If there is a token (launcher open), do not call beta/start.
  const tok = getWebToken();
  if (tok) return Promise.resolve({session_token: tok, player_id: getWebPlayerId()});

  // If we already have an API session token (prior web guest), reuse.
  const st = _lsGet("aurion_session_token").trim();
  const pid = _lsGet("aurion_player_id").trim();
  if (st) return Promise.resolve({session_token: st, player_id: pid || ""});

  // Cooldown after 429.
  const now = Date.now();
  const nextOk = Number(_lsGet("aurion_session_start_next_ms") || "0") || 0;
  if (nextOk && now < nextOk) {
    const waitMs = Math.max(0, nextOk - now);
    return Promise.reject(new Error("session/start backoff: wait " + waitMs + "ms"));
  }

  if (__web_guest_inflight) return __web_guest_inflight;

  // v5xx unified endpoint for web guest sessions.
  // Older builds used /api/game/beta/start which no longer exists.
  const body = {
    client: "web",
    version: (typeof window !== "undefined" && window.UI_VERSION) ? String(window.UI_VERSION) : null,
    desired_name: desiredName || "",
  };
  __web_guest_inflight = fetch("/api/game/session/start", {
    method: "POST",
    headers: {"content-type":"application/json"},
    body: JSON.stringify(body),
  }).then(async (r)=>{
    const t = await r.text();
    let data = null;
    try { data = JSON.parse(t); } catch (_e) {}

    if (!r.ok) {
      // Explicit rate-limit handling.
      if (r.status === 429) {
        const fails = (Number(_lsGet("aurion_session_start_fail_count") || "0") || 0) + 1;
        _lsSet("aurion_session_start_fail_count", String(fails));
        const backoff = _betaStartBackoffMs(fails);
        _lsSet("aurion_session_start_next_ms", String(Date.now() + backoff));
      }
      const tail = (t || "").slice(0, 200);
      const why = (data && data.reason_text) ? String(data.reason_text) : tail;
      throw new Error("session/start failed: " + r.status + " " + why);
    }

    if (!data || !data.session_token) {
      throw new Error("session/start invalid payload");
    }

    // Success -> reset backoff state.
    _lsSet("aurion_session_start_fail_count", "0");
    _lsSet("aurion_session_start_next_ms", "0");

    _lsSet("aurion_session_token", String(data.session_token));
    if (data.player_id) {
      const pid2 = String(data.player_id);
      _lsSet("aurion_player_id", pid2);
      // Back-compat keys expected by older launchers/tests.
      try { window.localStorage.setItem("aurion.last_player_id", pid2); } catch (e) {}
      try { window.localStorage.setItem("aurion_dev_player_id", pid2); } catch (e) {}
    }
    try { betaPlayerFirstGoalStarted(); } catch(_e) {}
    return data;
  }).finally(()=>{
    __web_guest_inflight = null;
  });

  return __web_guest_inflight;
}


function betaPlayerSetReward(title, msg, next){
  var panel = document.getElementById('playerFirstRewardPanel');
  if(!panel) return;
  panel.style.display = 'block';
  panel.innerHTML =
    '<b>' + String(title || 'Hotovo') + '</b>' +
    '<div style="margin-top:4px">' + String(msg || '') + '</div>' +
    '<div style="margin-top:6px; opacity:.88">Další krok: ' + String(next || 'Otevři mapu a vyber další akci.') + '</div>';
}

function betaPlayerFirstGoalStarted(){
  betaPlayerSetReward(
    'Vesnice založena',
    'Máš základnu, suroviny a první mapu okolí.',
    'Postav farmu nebo otevři mapu a vyber sousední tile.'
  );
}

try {
  window.betaPlayerSetReward = betaPlayerSetReward;
  window.betaPlayerFirstGoalStarted = betaPlayerFirstGoalStarted;
} catch(_e) {}

function _qsBool(name) {
  try {
    const u = new URL(window.location.href);
    const v = String(u.searchParams.get(name) || "").trim().toLowerCase();
    return v === "1" || v === "true" || v === "yes" || v === "on";
  } catch(e) {
    return false;
  }
}

async function _demoPickSpawnTile() {
  // Deterministic pick: scan a fixed square around origin.
  // Use map without player_id to avoid fog.
  const r = await apiGet("/api/game/map?cx=0&cy=0&r=10");
  if (!r || r.status !== 200 || !r.data || !Array.isArray(r.data.tiles)) {
    throw new Error("demo spawn: map unavailable");
  }
  const tiles = r.data.tiles;
  const ok = [];
  for (const t of tiles) {
    if (!t) continue;
    if (t.unknown) continue;
    if (t.occupied_by) continue;
    const tp = String(t.type || "").toLowerCase();
    if (!tp) continue;
    if (tp.indexOf("water") >= 0) continue;
    // avoid obvious POI tiles for demo (keep first village on neutral land)
    if (t.poi) continue;
    const x = Number(t.x);
    const y = Number(t.y);
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    ok.push({x, y, tp});
  }
  ok.sort((a, b) => (a.y - b.y) || (a.x - b.x) || (a.tp < b.tp ? -1 : a.tp > b.tp ? 1 : 0));
  if (ok.length <= 0) throw new Error("demo spawn: no free tile");
  return {x: ok[0].x, y: ok[0].y};
}

async function _demoRegisterIfNeeded(desiredNick) {
  const pid = String(getWebPlayerId() || playerId() || "").trim() || "tg_123";
  const nick = String(desiredNick || "Guest").trim() || "Guest";
  const village = "Village";
  const spot = await _demoPickSpawnTile();
  const body = {
    player_id: pid,
    nickname: nick,
    village_name: village,
    x: spot.x,
    y: spot.y,
    client_request_id: reqId("ui_demo_register"),
  };
  const r = await apiFetch("POST", "/api/game/register", body, {retry: true, dedupe: true, replace: true, key: `POST:/api/game/register:${pid}`});
  if (r.status === 200) return {registered: true, pid};
  if (r.status === 409) return {registered: false, pid};
  throw new Error("demo register failed: " + r.status);
}

async function runDemoNewPlayer60sFlow() {
  // Single-flight in UI.
  if (window.__aurion_demo_inflight) return window.__aurion_demo_inflight;
  window.__aurion_demo_inflight = (async ()=>{
    const desired = String(getQS("nick") || "").trim();
    try { _toast("Demo", "Starting quick onboarding…", { level: "info", timeout_ms: 2500 }); } catch(_e) {}
    await ensureWebGuestSession(desired);
    try {
      await _demoRegisterIfNeeded(desired || "Guest");
      try { _toast("Demo", "Village ready ✅", { level: "success", timeout_ms: 2500 }); } catch(_e) {}
    } catch (e) {
      const msg = (e && e.message) ? String(e.message) : String(e);
      try { _toast("Demo", "Onboarding failed: " + msg, { level: "error", timeout_ms: 9000 }); } catch(_e2) {}
      throw e;
    }
    // Refresh surfaces.
    try { await refreshAll(); } catch(e) {}
    try { travianTab("map"); } catch(e) {}
    try { await refreshMap(); } catch(e) {}
    try { travianTab("village"); } catch(e) {}
    try { await refreshVillage(); } catch(e) {}
    return true;
  })().finally(()=>{ window.__aurion_demo_inflight = null; });
  return window.__aurion_demo_inflight;
}


function tgHeadersFor(pid) {
  const uid = tgUserId();
  const initData = (window.Telegram && Telegram.WebApp && Telegram.WebApp.initData) ? Telegram.WebApp.initData : "";
  const h = {"Content-Type":"application/json"};
  if (initData) {
    h["X-TG-InitData"] = initData;
  } else if (uid != null) {
    // dev fallback (spoofable) - API will only accept this on localhost
    h["X-TG-UserId"] = String(uid);
  }
  const tok = getWebToken();
  if (tok) {
    h["X-AURION-TOKEN"] = tok;
  }
  try {
    const st = String(window.localStorage.getItem("aurion_session_token") || "").trim();
    if (st) {
      h["X-AURION-SESSION"] = st;
    }
  } catch(e) {}
  return h;
}

// Back-compat: many UI modules call authHeaders().
// This must always exist and never throw, even before registration.
function authHeaders() {
  try {
    return tgHeadersFor(playerId());
  } catch (e) {
    return {"Content-Type":"application/json"};
  }
}

{
  const el = window.__AURION_$("playerIdBox");
  if (el) el.innerText = playerId();
}

// DEV Web Mode panel (outside Telegram)
try {
  const isTelegram = !!(window.Telegram && window.Telegram.WebApp);
  const devBox = window.__AURION_$("devWebBox");
  const devProfile = window.__AURION_$("devProfile");
  const devApply = window.__AURION_$("devApply");
  const devActive = window.__AURION_$("devActive");
  const devToken = window.__AURION_$("devToken");
  const devTokenApply = window.__AURION_$("devTokenApply");
  const devTokenActive = window.__AURION_$("devTokenActive");
  if (!isTelegram) {
    if (devBox) devBox.style.display = "block";
    const current = getQS("player_id") || "tg_123";
    if (devProfile) devProfile.value = current;
    if (devActive) devActive.textContent = "active: " + current;
    if (devApply) {
      devApply.onclick = () => {
        setQS("player_id", devProfile ? devProfile.value : "tg_123");
        if (devActive) devActive.textContent = "active: " + (devProfile ? devProfile.value : "tg_123");
        window.location.reload();
      };
    }

    // LAN token convenience (stored in localStorage; optional query param token=... overrides)
    const curTok = getWebToken();
    if (devToken) devToken.value = curTok || "";
    if (devTokenActive) devTokenActive.textContent = curTok ? "token: set" : "token: (empty)";
    if (devTokenApply) {
      devTokenApply.onclick = () => {
        const t = String(devToken ? devToken.value : "").trim();
        try { window.localStorage.setItem("aurion_web_token", t); } catch(e) {}
        if (devTokenActive) devTokenActive.textContent = t ? "token: set" : "token: (empty)";
      };
    }
  }
} catch(e) {}

// P52: Season panel
async function loadSeason() {
  const out = window.__AURION_$("seasonOut");
  if (!out) return;
  const r = await apiGet(`/api/game/season?player_id=${encodeURIComponent(playerId())}`);
  if (r.status !== 200 || !r.data || typeof r.data !== "object") {
    out.innerHTML = `<span class="pill">error</span> ${escapeHtml(JSON.stringify(r.data||{}))}`;
    return;
  }
  const s = r.data;
  const left = s.ticks_left != null ? String(s.ticks_left) : "?";
  const sid = s.season_id ? String(s.season_id) : "?";
  const tick = s.tick != null ? String(s.tick) : "?";
  const end = s.end_tick != null ? String(s.end_tick) : "?";
  const frozen = !!s.frozen;
  const top10 = Array.isArray(s.top10) ? s.top10 : [];
  const t10 = top10.slice(0,10).map((it,i)=>{
    const pid = escapeHtml(String(it.player_id || it.id || ""));
    const sc = escapeHtml(String(it.score || 0));
    return `${i+1}. ${pid} (${sc})`;
  }).join("<br>");
  out.innerHTML =
    `<span class="pill">season</span> <code>${escapeHtml(sid)}</code> • tick <code>${escapeHtml(tick)}</code> / end <code>${escapeHtml(end)}</code> • left <code>${escapeHtml(left)}</code>` +
    (frozen ? ` • <span class="pill">FROZEN</span>` : "") +
    (t10 ? `<div style="margin-top:6px;"><b>Top10</b><br>${t10}</div>` : "");
}

try {
  const b = window.__AURION_$("seasonRefreshBtn");
  const o = window.__AURION_$("seasonOpenSummaryBtn");
  if (b) b.onclick = () => { loadSeason(); };
  if (o) o.onclick = async () => {
    const r = await apiGet("/api/game/season_end_report");
    const out = window.__AURION_$("seasonOut");
    if (!out) return;
    if (r.status === 200) {
      out.innerHTML = out.innerHTML + `<div style="margin-top:8px;"><b>Summary</b><pre style="max-height:240px;">${escapeHtml(JSON.stringify(r.data, null, 2))}</pre></div>`;
    } else {
      alert("No season summary report");
    }
  };
  setTimeout(() => { try { loadSeason(); } catch(e) {} }, 600);
} catch(e) {}

// --- Dev Console (browser-only)
const _devConsole = {
  enabled: false,
  commands: [],
  reports: [],
  lastError: null,
  hidden: false,
};

function _devConsoleInit() {
  try {
    const isTelegram = !!(window.Telegram && window.Telegram.WebApp);
    if (isTelegram) return;
    if (!_isDevMode()) return;
    _devConsole.enabled = true;
    const box = window.__AURION_$("devConsoleBox");
    if (box) box.style.display = "block";
    const smoke = window.__AURION_$("smokeBtn");
    if (smoke) smoke.onclick = devSmoke;
    _devConsoleRender();
  } catch(e) {}
}

function _devConsolePush(list, line) {
  list.unshift(line);
  while (list.length > 20) list.pop();
}

function _devConsoleRender() {
  if (!_devConsole.enabled) return;
  const cmds = window.__AURION_$("devConsoleCommands");
  const reps = window.__AURION_$("devConsoleReports");
  const err = window.__AURION_$("devConsoleError");
  if (cmds) cmds.textContent = _devConsole.commands.join("\n");
  if (reps) reps.textContent = _devConsole.reports.join("\n");
  if (err) err.textContent = _devConsole.lastError ? JSON.stringify(_devConsole.lastError, null, 2) : "";
  const body = window.__AURION_$("devConsoleBody");
  if (body) body.style.display = _devConsole.hidden ? "none" : "block";
}

function devConsoleClear() {
  _devConsole.commands = [];
  _devConsole.reports = [];
  _devConsole.lastError = null;
  _devConsoleRender();
}

function devConsoleToggle() {
  _devConsole.hidden = !_devConsole.hidden;
  _devConsoleRender();
}

async function devSmoke() {
  const out = window.__AURION_$("smokeOut");
  if (out) {
    out.style.display = "block";
    out.textContent = "Running...\n";
  }
  const log = (line) => { try { if (out) out.textContent += line + "\n"; } catch(e) {} };

  try {
    const pid = playerId();
    const r = await apiGet(`/api/smoke?player_id=${encodeURIComponent(pid)}`);
    if (!(r && r.status === 200 && r.data && r.data.ok)) {
      log("FAIL: server smoke failed");
      log(JSON.stringify(r, null, 2));
      return;
    }
    log("OK");
    log(JSON.stringify(r.data, null, 2));
  } catch(e) {
    log("FAIL: " + String(e));
  }
}

_devConsoleInit();
// Preload error catalog + initial health banner.
setTimeout(() => { try { loadErrorsCatalog(); loadHealth(); } catch(e) {} }, 200);

// P51: sessions UI
async function loadSessionsUI() {
  const sel = window.__AURION_$("sessionSelect");
  const act = window.__AURION_$("sessionActive");
  if (!sel) return;
  const cur = getSessionId();
  const r = await apiGet("/api/game/sessions");
  const items = (r.status === 200 && r.data && Array.isArray(r.data.items)) ? r.data.items : [];
  // rebuild options
  sel.innerHTML = "";
  const o0 = document.createElement("option");
  o0.value = "";
  o0.textContent = "default";
  sel.appendChild(o0);
  for (const it of items) {
    if (!it || typeof it !== "object") continue;
    const sid = String(it.session_id || "").trim();
    if (!sid) continue;
    const o = document.createElement("option");
    o.value = sid;
    o.textContent = sid;
    sel.appendChild(o);
  }
  sel.value = cur;
  if (act) act.textContent = cur ? (`active: ${cur}`) : "active: default";
}

try {
  const sel = window.__AURION_$("sessionSelect");
  const btnR = window.__AURION_$("sessionRefresh");
  const btnN = window.__AURION_$("sessionNew");
  const btnD = window.__AURION_$("sessionDelete");
  if (sel) sel.onchange = () => { setSessionId(sel.value); loadSessionsUI(); try { refreshAll(); } catch(e) {} };
  if (btnR) btnR.onclick = () => { loadSessionsUI(); };
  if (_mode() !== "dev") {
    // In non-dev mode, do not bind session manager actions (public UX mine).
    try { if (btnN) btnN.remove(); } catch(e) {}
    try { if (btnD) btnD.remove(); } catch(e) {}
  }
  if (btnN) btnN.onclick = async () => {
    if (_mode() !== "dev") return;
    const sid = prompt("New session id (optional)", "");
    const r = await apiPost("/api/game/session/create", {session_id: String(sid||"").trim()});
    await loadSessionsUI();
    if (r.status === 200 && r.data && r.data.session_id) {
      setSessionId(String(r.data.session_id));
      await loadSessionsUI();
      try { refreshAll(); } catch(e) {}
    }
  };
  if (btnD) btnD.onclick = async () => {
    if (_mode() !== "dev") return;
    const sid = getSessionId();
    if (!sid) { alert("No active session (default) to delete"); return; }
    if (!confirm(`Delete session ${sid}?`)) return;
    await apiPost("/api/game/session/delete", {session_id: sid});
    setSessionId("");
    await loadSessionsUI();
    try { refreshAll(); } catch(e) {}
  };
  // initial
  setTimeout(() => { try { loadSessionsUI(); } catch(e) {} }, 300);
} catch(e) {}


// -------------------------
// UI state + networking hardening (v184)
// -------------------------
const UI_STATE = {
  modules: {},
  net: {
    failures: 0,
    backoff_ms: 1000,
    backoff_max_ms: 10000,
  }
};

function _nowTs() { return Date.now(); }
function _fmtTs(ms) {
  try {
    const d = new Date(ms);
    const hh = String(d.getHours()).padStart(2, '0');
    const mm = String(d.getMinutes()).padStart(2, '0');
    const ss = String(d.getSeconds()).padStart(2, '0');
    return `${hh}:${mm}:${ss}`;
  } catch(e) {
    return '';
  }
}

function _ensurePanelMeta(cardId){
  const card = window.__AURION_$(cardId);
  if (!card) return null;
  let meta = card.querySelector('.panelMeta');
  if (meta) return meta;
  meta = document.createElement('div');
  meta.className = 'small panelMeta';
  meta.style.opacity = '.85';
  meta.style.display = 'flex';
  meta.style.alignItems = 'center';
  meta.style.gap = '8px';
  meta.style.marginTop = '4px';
  meta.innerHTML = "<span class='pill' data-role='loading' style='display:none;'>loading</span><span data-role='updated'></span>";
  const h = card.querySelector('h3');
  if (h && h.nextSibling) card.insertBefore(meta, h.nextSibling); else card.appendChild(meta);
  return meta;
}

function _panelLoading(cardId, isLoading){
  const meta = _ensurePanelMeta(cardId);
  if (!meta) return;
  const ld = meta.querySelector('[data-role="loading"]');
  if (ld) ld.style.display = isLoading ? '' : 'none';
}

function _panelUpdated(cardId){
  const meta = _ensurePanelMeta(cardId);
  if (!meta) return;
  const up = meta.querySelector('[data-role="updated"]');
  if (up) up.textContent = 'last updated: ' + _fmtTs(_nowTs());
}

async function _sleep(ms){
  return new Promise(r => setTimeout(r, ms));
}

function _qsFlag(name){
  try {
    const u = new URL(window.location.href);
    const v = u.searchParams.get(String(name||''));
    return v === '1' || v === 'true' || v === 'yes' || v === 'on';
  } catch(e) {
    return false;
  }
}

function _isDevMode(){
  // Dev surfaces are opt-in even outside Telegram: add ?dev=1 or localStorage aurion_dev=1
  try {
    if (_qsFlag('dev')) return true;
    const v = String(localStorage.getItem('aurion_dev')||'').trim();
    return v === '1' || v.toLowerCase() === 'true';
  } catch(e) {
    return false;
  }
}

async function apiFetch(method, path, body, opts){
  // Capture last non-GET action for retry.
  try {
    const m = String(method||'GET').toUpperCase();
    if (m !== 'GET') {
      window.__ui_last_request = { method: m, path: String(path||''), body: (body === undefined ? null : body) };
    }
  } catch(e) {}

  const o = opts || {};
  const retry = (o.retry !== false);
  const maxAttempts = retry ? 3 : 1;
  const key = String(o.key || (`${String(method||'GET')}:${String(path||'')}`));

  // Init inflight registry
  if (!UI_STATE.net) UI_STATE.net = {};
  if (!UI_STATE.net.inflight) UI_STATE.net.inflight = {};
  if (typeof UI_STATE.net.inflight_count !== 'number') UI_STATE.net.inflight_count = 0;

  function _setNetPill(n){
    try {
      const el = document.getElementById('netInFlightPill');
      if (!el) return;
      el.innerHTML = 'Net: <b>' + String(Math.max(0, Number(n||0)||0)) + '</b>';
    } catch(e) {}
  }

  // Dedupe: if the same request is already running, return the same promise.
  const existing = UI_STATE.net.inflight[key];
  if (o.dedupe && existing && existing.promise) {
    return await existing.promise;
  }

  // Replace: abort prior request with same key (useful for fast-changing GETs)
  if (o.replace && existing && existing.controller) {
    try { existing.controller.abort(); } catch(e) {}
  }

  const controller = (typeof AbortController !== 'undefined') ? new AbortController() : null;
  const signal = controller ? controller.signal : undefined;
  async function _do(){
    let attempt = 0;
    let last = null;
    while (attempt < maxAttempts) {
      attempt += 1;
      try {
        const t0 = _nowTs();
        const hasBody = body !== undefined;
        const headers = Object.assign({}, tgHeadersFor(playerId()));
        if (hasBody) headers['Content-Type'] = 'application/json';

        const res = await fetch(_apiUrl(path), {
          method: String(method || 'GET'),
          headers,
          body: hasBody ? JSON.stringify(body) : undefined,
          cache: 'no-store',
          signal,
        });
        const txt = await res.text();
        let obj;
        try { obj = JSON.parse(txt); } catch { obj = txt; }
        last = {status: res.status, data: obj};

        // Any HTTP response means the backend is reachable.
        try {
          if (window.__AURION_API_HEALTH && typeof window.__AURION_API_HEALTH.markOk === 'function') {
            window.__AURION_API_HEALTH.markOk(_nowTs() - t0);
          }
        } catch(e) {}

        // Human-facing error surface for actions (POST/PUT/DELETE) unless explicitly silenced.
        try {
          const m = String(method || 'GET').toUpperCase();
          const wantsToast = (o.toast !== false) && (m !== 'GET');
          if (wantsToast && res.status >= 400 && window.__ui_toast && typeof window.__ui_toast.push === 'function') {
            const fmt = (window.__ui_errors && typeof window.__ui_errors.formatRejection === 'function')
              ? window.__ui_errors.formatRejection(obj, res.status)
              : {kind: 'err', title: 'Action rejected', message: (typeof obj === 'string' ? obj : JSON.stringify(obj))};
            window.__ui_toast.push({
              kind: fmt.kind || 'err',
              title: fmt.title || 'Action rejected',
              msg: String(fmt.title || 'Action rejected') + ' (' + String(res.status) + ')\n' + String(fmt.message || '')
            });
          }
        } catch(e) {}

        // Update "Last action" HUD for non-GET calls unless silenced.
        try {
          const m2 = String(method || 'GET').toUpperCase();
          const wantsLast = (o.last_action !== false) && (m2 !== 'GET');
          if (wantsLast && window.__ui_last_action && typeof window.__ui_last_action.set === 'function') {
            const fmt2 = (window.__ui_errors && typeof window.__ui_errors.formatRejection === 'function')
              ? window.__ui_errors.formatRejection(obj, res.status)
              : {message: ''};
            const detail2 = String(fmt2.message || '');
            window.__ui_last_action.set({status: res.status, path: String(path||''), label: String(path||''), detail: detail2});
          }
        } catch(e) {}

        const isRetryable = (res.status === 429) || (res.status >= 500 && res.status <= 599);
        if (!retry || !isRetryable || attempt >= maxAttempts) {
          if (isRetryable) {
            UI_STATE.net.failures = Math.min(12, (UI_STATE.net.failures || 0) + 1);
          } else {
            UI_STATE.net.failures = 0;
          }
          return last;
        }

        // exponential backoff: 1s → 2s → 4s, max 10s
        UI_STATE.net.failures = Math.min(12, (UI_STATE.net.failures || 0) + 1);
        const base = Math.max(250, Number(UI_STATE.net.backoff_ms || 1000));
        const delay = Math.min(Number(UI_STATE.net.backoff_max_ms || 10000), base * Math.pow(2, Math.max(0, attempt - 1)));
        try { betaToastFromHttp(res.status, obj); } catch(e) {}
        await _sleep(delay);
      } catch(e) {
        // Abort is not an error surface; treat as silent cancel.
        const msg = String(e && (e.name || e.message || e) || '');
        if (msg.includes('Abort') || msg.includes('aborted')) {
          return {status: 0, data: {aborted: true}};
        }
        last = {status: 0, data: {error: 'network_error', detail: String(e)}};

        // Network error => surface offline state for players.
        try {
          if (window.__AURION_API_HEALTH && typeof window.__AURION_API_HEALTH.markOffline === 'function') {
            window.__AURION_API_HEALTH.markOffline(String(e));
          }
        } catch(ex) {}

        try {
          const m3 = String(method || 'GET').toUpperCase();
          const wantsLast3 = (o.last_action !== false) && (m3 !== 'GET');
          if (wantsLast3 && window.__ui_last_action && typeof window.__ui_last_action.set === 'function') {
            window.__ui_last_action.set({status: 0, path: String(path||''), label: String(path||''), detail: 'network_error'});
          }
        } catch(ex2) {}
        try {
          const m4 = String(method || 'GET').toUpperCase();
          const wantsToast4 = (o.toast !== false) && (m4 !== 'GET');
          if (wantsToast4 && window.__ui_toast && typeof window.__ui_toast.push === 'function') {
            window.__ui_toast.push({kind:'err', title:'Offline', msg:`Offline (network_error)\n${String(path||'')}`});
          }
        } catch(ex3) {}
        // For transient fetch errors, retry with backoff.
        if (!retry || attempt >= maxAttempts) return last;
        UI_STATE.net.failures = Math.min(12, (UI_STATE.net.failures || 0) + 1);
        const base = Math.max(250, Number(UI_STATE.net.backoff_ms || 1000));
        const delay = Math.min(Number(UI_STATE.net.backoff_max_ms || 10000), base * Math.pow(2, Math.max(0, attempt - 1)));
        await _sleep(delay);
      }
    }
    return last || {status: 0, data: {error: 'network_error'}};
  }

  const promise = _do();
  UI_STATE.net.inflight_count = (Number(UI_STATE.net.inflight_count)||0) + 1;
  _setNetPill(UI_STATE.net.inflight_count);
  UI_STATE.net.inflight[key] = {promise, controller, started: _nowTs()};
  try {
    return await promise;
  } finally {
    // Clean only if still same promise (avoid races)
    const cur = UI_STATE.net.inflight[key];
    if (cur && cur.promise === promise) {
      try { delete UI_STATE.net.inflight[key]; } catch(e) { UI_STATE.net.inflight[key] = null; }
    }
    UI_STATE.net.inflight_count = Math.max(0, (Number(UI_STATE.net.inflight_count)||0) - 1);
    _setNetPill(UI_STATE.net.inflight_count);
  }
}

async function apiGet(path) {
  const r = await apiFetch('GET', path, undefined, {retry: true, dedupe: true, replace: true, key: `GET:${String(path||'')}`});
  if (_devConsole.enabled) {
    try {
      if (r.status >= 400) {
        _devConsole.lastError = {method:"GET", path, status: r.status, data: r.data};
      }
      if (path.startsWith("/api/game/reports") || path.startsWith("/api/game/report")) {
        _devConsolePush(_devConsole.reports, `GET ${path} -> ${r.status}`);
      }
      _devConsoleRender();
    } catch(e) {}
  }
  // Wave 4: Show error with reason_text if available
  if (r.status >= 400 && window.__ui_errors && window.__ui_errors.showError) {
    try {
      window.__ui_errors.showError(r.data || {}, r.status);
    } catch(e) {}
  }
  return r;
}


// --- Error catalog (P10)
let _errorsCatalog = null;
function _catalogLookup(code) {
  if (!_errorsCatalog) return null;
  const c = String(code||"");
  // Support both formats:
  // 1) object map: { "code": "message" }
  // 2) list: { items: [{code, short, message}] }
  if (typeof _errorsCatalog === "object" && !Array.isArray(_errorsCatalog)) {
    if (_errorsCatalog[c]) return {code: c, message: String(_errorsCatalog[c])};
  }
  const items = (_errorsCatalog.items || _errorsCatalog.errors || []);
  if (Array.isArray(items)) {
    const it = items.find(x => x && (x.code === c || x.error_code === c));
    return it || null;
  }
  return null;
}
async function loadErrorsCatalog() {
  if (_errorsCatalog) return _errorsCatalog;
  const r = await apiGet("/api/game/errors");
  if (r.status === 200 && r.data) _errorsCatalog = r.data;
  return _errorsCatalog;
}
// KROK 53: PvP error code mapping
const _pvpErrorMessages = {
  "target_newbie_protected": "Target is protected (newbie shield)",
  "attack_cooldown": "Attack cooldown active",
  "rate_limited": "Rate limit exceeded",
  "insufficient_troops": "Not enough troops",
  "not_enough_troops": "Not enough troops",
  "unknown_village": "Village not found",
  "not_owner": "You don't own this village",
  "attack_disabled": "Attacks are disabled",
};

function humanError(code) {
  const c = String(code || "").toLowerCase();
  // KROK 53: Check PvP error messages first
  if (_pvpErrorMessages[c]) {
    return _pvpErrorMessages[c];
  }
  const it = _catalogLookup(c);
  if (!it) return null;
  return String(it.short || it.message || it.title || "").trim() || null;
}
function showUserError(whereId, apiResp) {
  // apiResp is {status, data}
  const el = window.__AURION_$(whereId);
  if (!el) return;
  if (!(apiResp && apiResp.status >= 400)) { return; }
  const d = apiResp.data || {};
  const code = d.error || d.code || d.error_code || "";
  const msg = humanError(code) || String(code || "error");
  const detail = (d.detail !== undefined) ? d.detail : d;
  el.textContent = JSON.stringify({error_code: code, message: msg, detail}, null, 2);
}

// --- Health (P11)
let __lastHealth = null;
async function loadHealth() {
  const r = await apiGet("/api/game/health");
  __lastHealth = (r.status === 200) ? r.data : null;
  // surface invariant failures as banner
  try {
    const b = window.__AURION_$("crashBanner");
    const t = window.__AURION_$("crashBannerText");
    if (b && t) {
      const inv = (__lastHealth && __lastHealth.invariant_fail_last) ? String(__lastHealth.invariant_fail_last) : "";
      if (inv) {
        b.style.display = "block";
        t.textContent = inv;
        window.__lastInvariantFail = inv;
      } else {
        b.style.display = "none";
        window.__lastInvariantFail = null;
      }
    }
  } catch(e) {}
  show("happyPathOut", r.status === 200 ? r.data : r);
  return r;
}
async function openInvariantFail() {
  const inv = window.__lastInvariantFail;
  if (!inv) return;
  // Show as report detail (raw)
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/report?id=${encodeURIComponent(inv.replace(".json",""))}` : `/api/game/report?id=${encodeURIComponent(inv.replace(".json",""))}&player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  show("reportsOut", r);
}

// --- Tick summary + catalog (P13/P15)
async function loadTickSummary() {
  const r = await apiGet("/api/game/tick_summary");
  if (r.status === 200 && r.data) {
    // P148: Keep last tick summary in-memory so other modules (Map mission HUD) can display pressure timers.
    // In-memory only: does not affect determinism or server truth.
    window.__lastTickSummary = r.data;
    show("tickSummaryOut", r.data);
  } else {
    show("tickSummaryOut", r);
  }
  return r;
}

async function loadCatalog() {
  const box = window.__AURION_$("catalogOut");
  if (box) box.style.display = "block";
  const r = await apiGet("/api/game/catalog");
  if (r && r.status === 200) { window.__catalog = r.data; }
  show("catalogOut", r.status === 200 ? r.data : r);
  try { updateFactionInfo(); } catch(e) {}
  try { updateAttackEta(); } catch(e) {}
  return r;
}

function updateFactionInfo() {
  const el = window.__AURION_$("factionInfo");
  const sel = window.__AURION_$("regFaction");
  if (!el || !sel) return;
  const fid = String(sel.value || "ferrogoth").trim();
  const cat = window.__catalog || {};
  const factions = (cat && typeof cat === "object") ? (cat.factions || {}) : {};
  const f = factions && typeof factions === "object" ? factions[fid] : null;
  if (!f || typeof f !== "object") {
    el.textContent = "(no faction details loaded)";
    return;
  }
  const pb = (f.production_bonus_milli && typeof f.production_bonus_milli === "object") ? f.production_bonus_milli : {};
  const parts = [];
  for (const k of ["wood", "clay", "iron", "food"]) {
    const v = Number(pb[k] || 0);
    if (v) parts.push(`${k.toUpperCase()} +${(v/10).toFixed(1)}%`);
  }
  const note = String(f.notes || "").trim();
  let txt = parts.length ? parts.join(" · ") : "(no bonuses)";
  if (note) txt = `${txt} — ${note}`;
  el.textContent = txt;
}

// --- Quests (MVP2)
// B3: Wrapper for loadQuests (delegating to ui_quests.js module)
async function loadQuests(questline) {
  // Default questline for the actual "game" experience.
  // If not provided, we force tutorial_v2 so the player gets a real rail, not a random mixed list.
  const ql = (questline === undefined || questline === null || String(questline).trim() === "") ? "tutorial_v2" : String(questline);
  if (window.__ui_quests_loadQuests) {
    return await window.__ui_quests_loadQuests(ql);
  }
  return await _loadQuestsImpl();
}

async function _loadQuestsImpl() {
  const pid = playerId();
  const r = await apiGet(`/api/game/quests?player_id=${encodeURIComponent(pid)}`);
  // Cache latest quests for other UI modules (map mission rail, HUD).
  // UI-only state: does not affect truth, determinism, or server behavior.
  try {
    if (r && r.status === 200 && r.data && typeof r.data === 'object') {
      window.__lastQuestsData = r.data;
      window.__lastQuestsItems = Array.isArray(r.data.items) ? r.data.items : [];
    }
  } catch(e) {}
  const out = window.__AURION_$("questsOut");
  const raw = window.__AURION_$("questsRaw");
  if (raw) raw.textContent = JSON.stringify(r, null, 2);
  if (!(out && r && r.status === 200 && r.data && Array.isArray(r.data.items))) {
    if (out) out.textContent = JSON.stringify(r, null, 2);
    return r;
  }

  const items = r.data.items;
  const beta = [];
  const other = [];
  for (const q of items) {
    const qid = String(q.quest_id || "");
    if (qid.startsWith("qB")) beta.push(q); else other.push(q);
  }

  function rewardStr(rewardObj){
    const ro = (rewardObj && typeof rewardObj === "object") ? rewardObj : {};
    const keys = Object.keys(ro);
    if (!keys.length) return "(none)";
    return keys.map(k => `${k}:${ro[k]}`).join(", ");
  }

  function renderList(list, title){
    let html = `<div class='travianCard' style='margin-top:8px;'>`;
    html += `<h3 style='margin:0 0 6px 0;'>${escapeHtml(title)}</h3>`;
    for (const q of list) {
      const qid = String(q.quest_id || "").trim();
      const title = String(q.title || qid);
      const done = !!q.done;
      const claimed = !!q.claimed;
      const canClaim = done && !claimed;
      const status = claimed ? "CLAIMED" : done ? "DONE" : "OPEN";
      const statusCls = claimed ? "pill" : done ? "pill" : "pill";
      const rw = rewardStr(q.reward);
      html += `<div style='display:flex; align-items:flex-start; gap:10px; padding:8px 0; border-top:1px solid #eee;'>`;
      html += `<div style='min-width:72px;'><span class='${statusCls}'>${escapeHtml(status)}</span></div>`;
      html += `<div style='flex:1; min-width:0;'>`;
      html += `<div><b>${escapeHtml(title)}</b></div>`;
      html += `<div class='small' style='opacity:.85;'>id: <code>${escapeHtml(qid)}</code> • reward: <code>${escapeHtml(rw)}</code></div>`;
      html += `</div>`;
      html += `<div><button style='width:auto; padding:6px 10px;' ${canClaim ? "" : "disabled"} onclick='claimQuestReward("${escapeHtml(qid)}")'>Claim</button></div>`;
      html += `</div>`;
    }
    html += `</div>`;
    return html;
  }

  let html = "";
  if (beta.length) {
    html += `<div class='small' style='margin-top:6px;'>Open Beta questline (recommended)</div>`;
    html += renderList(beta, "Open Beta quests");
  }
  html += `<div class='small' style='margin-top:10px;'>All quests</div>`;
  html += renderList(other, "All quests");

  out.innerHTML = html;
  try {
    const d = (r && r.data && typeof r.data === 'object') ? r.data : {};
    const v = d ? (d.village || {}) : {};
    const vv = v.villagers;
    if (vv && typeof vv === 'object') {
      vbox.style.display = 'block';
      const total = Number(vv.total || 0);
      const prog = Number(vv.progress_milli || 0);
      const am = vv.alloc_milli || {};
      vstat.textContent = `total=${total} progress_milli=${prog} alloc(wood=${am.wood||0}, clay=${am.clay||0}, iron=${am.iron||0}, food=${am.food||0})`;
      // prefill inputs if empty
      if (!window.__AURION_$('villAllocWood').value) window.__AURION_$('villAllocWood').value = String((am.wood||250)/10);
      if (!window.__AURION_$('villAllocClay').value) window.__AURION_$('villAllocClay').value = String((am.clay||250)/10);
      if (!window.__AURION_$('villAllocIron').value) window.__AURION_$('villAllocIron').value = String((am.iron||250)/10);
      if (!window.__AURION_$('villAllocFood').value) window.__AURION_$('villAllocFood').value = String((am.food||250)/10);
    } else {
      vbox.style.display = 'none';
    }
  } catch(e) {
    try { vbox.style.display = 'none'; } catch {}
  }

  return r;
}

// B3: Wrapper for claimQuest (delegating to ui_quests.js module)
async function claimQuestReward(questId) {
  if (window.__ui_quests_claimQuest) {
    return await window.__ui_quests_claimQuest(questId);
  }
  // Fallback implementation
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const qid = String(questId || "").trim();
  if (!qid) return;
  const req = reqId(`quest_${qid}`);
  const r = await apiPost("/api/game/quests/claim", {player_id: pid, quest_id: qid, client_request_id: req});
  show("statusOut", r);
  await refreshAll();
  await loadQuests();
}

// Alias for backward compatibility
async function claimQuest(questId) {
  return await claimQuestReward(questId);
}

// KROK 27: Enhanced Leaderboard with UI tab support
async function loadLeaderboard() {
  const sort = (window.__AURION_$('lbSort')?.value || 'score_total').toString();
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/leaderboard?limit=50&sort_by=${encodeURIComponent(sort)}` : `/api/game/leaderboard?limit=50&sort_by=${encodeURIComponent(sort)}&player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  
  // Render in leaderboard slot if tab is active
  const slot = window.__AURION_$('travianLeaderboardSlot');
  if (slot && slot.style.display !== 'none') {
    renderLeaderboard(r);
  }
  
  show('statusOut', r.status === 200 ? r.data : r);
  return r;
}

function renderLeaderboard(r) {
  const slot = window.__AURION_$('travianLeaderboardSlot');
  if (!slot) return;
  
  if (!(r && r.status === 200 && r.data && Array.isArray(r.data.items))) {
    slot.innerHTML = `<div class="small">Error loading leaderboard: ${escapeHtml(JSON.stringify(r.data || r))}</div>`;
    return;
  }
  
  const items = r.data.items || [];
  const tick = r.data.tick || 0;
  const sortBy = r.data.sort_by || 'score_total';
  const pid = playerId();
  
  let html = `<div class="travianCard"><h3>🏆 Leaderboard</h3>`;
  html += `<div class="small" style="margin-top:6px;">Tick: ${tick} | Sort: ${sortBy}</div>`;
  html += `<div class="row" style="margin-top:8px; gap:6px;"><select id="lbSort" style="flex:1;"><option value="score_total" ${sortBy==='score_total'?'selected':''}>Score</option><option value="loot_total" ${sortBy==='loot_total'?'selected':''}>Loot</option><option value="wins_total" ${sortBy==='wins_total'?'selected':''}>Wins</option><option value="build_sum" ${sortBy==='build_sum'?'selected':''}>Builds</option></select><button onclick="loadLeaderboard()">Refresh</button></div>`;
  html += `<table style="width:100%; margin-top:10px; border-collapse:collapse;"><tr><th style="text-align:left; padding:6px; border-bottom:1px solid #444;">Rank</th><th style="text-align:left; padding:6px; border-bottom:1px solid #444;">Player</th><th style="text-align:right; padding:6px; border-bottom:1px solid #444;">Score</th><th style="text-align:right; padding:6px; border-bottom:1px solid #444;">Loot</th><th style="text-align:right; padding:6px; border-bottom:1px solid #444;">Wins</th></tr>`;
  
  items.slice(0, 20).forEach((it, idx) => {
    const isMe = String(it.player_id || '') === String(pid);
    const rowStyle = isMe ? 'background:rgba(126,231,135,0.15);' : '';
    html += `<tr style="${rowStyle}"><td style="padding:6px;">${idx+1}</td><td style="padding:6px;">${escapeHtml(String(it.player_id || ''))}${isMe?' <span class="pill">You</span>':''}</td><td style="text-align:right; padding:6px;">${_fmt(it.score_total || 0)}</td><td style="text-align:right; padding:6px;">${_fmt(it.loot_total || 0)}</td><td style="text-align:right; padding:6px;">${_fmt(it.wins_total || 0)}</td></tr>`;
  });
  
  html += `</table></div>`;
  slot.innerHTML = html;
  
  // Auto-refresh every 10 seconds if tab is visible
  if (window.__leaderboardInterval) clearInterval(window.__leaderboardInterval);
  window.__leaderboardInterval = setInterval(() => {
    if (slot && slot.style.display !== 'none' && !document.hidden) {
      loadLeaderboard();
    }
  }, 10000);
}

// --- Villages list + attack helper (P14)
async function loadVillages() {
  const r = await apiGet("/api/game/villages");
  const out = window.__AURION_$("villagesOut");
  if (!out) return r;
  if (!(r && r.status === 200 && r.data && Array.isArray(r.data.items))) {
    out.textContent = JSON.stringify(r, null, 2);
    return r;
  }
  const items = r.data.items;
  window.__villagesById = {};
  for (const v of items) { try { window.__villagesById[String(v.village_id||"")] = v; } catch(e){} }

  // Security: never render server-provided fields via innerHTML.
  const pid = playerId();
  out.textContent = "";
  const tbl = document.createElement('table');
  tbl.style.width = '100%';
  tbl.style.borderCollapse = 'collapse';
  const trh = document.createElement('tr');
  const mkTh = (t) => {
    const th = document.createElement('th');
    th.style.textAlign = 'left';
    th.style.borderBottom = '1px solid #ddd';
    th.textContent = t;
    return th;
  };
  trh.appendChild(mkTh('village_id'));
  trh.appendChild(mkTh('owner'));
  trh.appendChild(mkTh('coords'));
  const th4 = mkTh(''); th4.style.textAlign = 'right'; trh.appendChild(th4);
  tbl.appendChild(trh);

  for (const v of items) {
    const vid = String(v.village_id||"");
    const owner = String(v.owner_id||"");
    const coords = (v.x !== undefined && v.y !== undefined) ? `${v.x},${v.y}` : "";
    const tr = document.createElement('tr');
    const td1 = document.createElement('td'); td1.style.padding = '4px 0';
    const c1 = document.createElement('code'); c1.textContent = vid; td1.appendChild(c1);
    const td2 = document.createElement('td'); td2.style.padding = '4px 0';
    const c2 = document.createElement('code'); c2.textContent = owner; td2.appendChild(c2);
    const td3 = document.createElement('td'); td3.style.padding = '4px 0'; td3.textContent = coords;
    const td4 = document.createElement('td'); td4.style.textAlign = 'right'; td4.style.padding = '4px 0';
    const b = document.createElement('button');
    b.style.width = 'auto'; b.style.padding = '6px 10px';
    b.textContent = 'Attack this';
    if (owner === pid) b.disabled = true;
    b.onclick = () => prefillAttackTarget(vid);
    td4.appendChild(b);
    tr.appendChild(td1); tr.appendChild(td2); tr.appendChild(td3); tr.appendChild(td4);
    tbl.appendChild(tr);
  }
  out.appendChild(tbl);

  // Also populate Mafia target picker.
  try {
    const sel = window.__AURION_$('mafiaTargetSel');
    if (sel) {
      sel.innerHTML = '';
      const o0 = document.createElement('option'); o0.value=''; o0.textContent='Select target village'; sel.appendChild(o0);
      for (const v of items) {
        const vid = String(v.village_id||"");
        const owner = String(v.owner_id||"");
        if (!vid) continue;
        if (owner === pid) continue;
        const o = document.createElement('option');
        o.value = vid;
        o.textContent = vid + (owner ? ` (owner:${owner})` : '');
        sel.appendChild(o);
      }
    }
  } catch(e) {}
  return r;
}
function prefillAttackTarget(vid) {
  const el = window.__AURION_$("cbAttackTarget");
  if (el) el.value = String(vid||"");
  const n = window.__AURION_$("cbAttackMilitia");
  if (n && !String(n.value||"").trim()) n.value = "5";
  updateAttackEta();
  try { window.scrollTo({top: window.__AURION_$("commandBuilderCard").offsetTop - 10, behavior:"smooth"}); } catch(e) {}
}

function _attackDistanceAndEta(fromVillageId, toVillageId) {
  const idx = window.__villagesById || {};
  const fromV = idx[String(fromVillageId||"")];
  const toV = idx[String(toVillageId||"")];
  if (!fromV || !toV) return null;
  const fx = parseInt(String(fromV.x), 10); const fy = parseInt(String(fromV.y), 10);
  const tx = parseInt(String(toV.x), 10); const ty = parseInt(String(toV.y), 10);
  if (!Number.isFinite(fx) || !Number.isFinite(fy) || !Number.isFinite(tx) || !Number.isFinite(ty)) return null;
  const dist = Math.abs(fx - tx) + Math.abs(fy - ty);
  const perTile = (window.__catalog && window.__catalog.params && window.__catalog.params.travel_time_ticks) ? parseInt(String(window.__catalog.params.travel_time_ticks),10) : null;
  const per = Number.isFinite(perTile) ? perTile : 3;
  const travel = Math.max(1, per * Math.max(1, dist));
  return {dist, travel, fx, fy, tx, ty};
}

function updateAttackEta() {
  const box = window.__AURION_$("cbAttackEta");
  if (!box) return;
  const s = window.__lastStatus || {};
  const fromId = (s && (s.village_id || (s.village && s.village.id))) ? (s.village_id || s.village.id) : "";
  const target = (window.__AURION_$("cbAttackTarget")?.value || "").trim();
  const info = _attackDistanceAndEta(fromId, target);
  if (!fromId || !target) { box.textContent = "ETA: (pick target)"; return; }
  if (!info) { box.textContent = "ETA: (unknown – refresh villages + costs)"; return; }
  box.textContent = `ETA: ${info.travel} ticks • distance: ${info.dist} tiles • from ${info.fx},${info.fy} → ${info.tx},${info.ty}`;
}

// --- Tutorial panel (P13)
function _tutorialState() {
  const st = window.__lastStatus || {};
  const v = st.village || {};
  const vid = v.id || st.village_id || "";
  if (!String(vid||"").trim()) {
    return {step: 1, title: "Found your village", action: "FOUND_VILLAGE"};
  }
  const b = v.buildings || {};
  const farmLvl = Number(b.farm || 0);
  if (farmLvl < 1) return {step: 2, title: "Build farm (level 1)", action: "BUILD_FARM"};
  const t = v.troops || {};
  const mil = Number(t.militia || 0);
  if (mil < 5) return {step: 3, title: "Train militia x5", action: "TRAIN_5"};
  return {step: 4, title: "Attack a target", action: "ATTACK"};
}
function updateTutorial() {
  const out = window.__AURION_$("tutorialOut");
  if (!out) return;
  const s = _tutorialState();
  const lines = [];
  lines.push(`<div><span class='pill'>Step ${s.step}</span><b>${s.title}</b></div>`);
  if (s.action === "ATTACK") {
    lines.push("<div class='small' style='margin-top:6px;'>Pick a target from <b>Known villages</b>, then click <b>Do next step</b>.</div>");
  } else {
    lines.push("<div class='small' style='margin-top:6px;'>Click <b>Do next step</b>.</div>");
  }
  out.innerHTML = lines.join("\n");

  // Game-first mirror: compact Mission HUD (map-first surface).
  const hud = window.__AURION_$("missionHud");
  const hudText = window.__AURION_$("missionHudText");
  const hudBtn = window.__AURION_$("missionHudBtn");
  if (hud && hudText && hudBtn) {
    hud.style.display = "flex";
    hudText.innerHTML = `Step ${s.step}: <b>${s.title}</b>`;
    // Deterministic labels (UI-only).
    const labelMap = {
      "FOUND_VILLAGE": "Create village",
      "BUILD_FARM": "Build farm",
      "TRAIN_5": "Train 5 militia",
      "ATTACK": "Attack target",
    };
    const lbl = labelMap[String(s.action || "")] || "Do next step";
    hudBtn.textContent = lbl;
  }
}

async function tutorialAction() {
  await loadErrorsCatalog();
  const fb = window.__AURION_$("tutorialFeedback");
  if (fb) fb.textContent = "(working...)";
  const s = _tutorialState();
  if (s.action === "FOUND_VILLAGE") {
    // Reuse existing registration flow (no new mechanic): open Registration card.
    showRegistrationCard();
    if (fb) fb.textContent = "Open Registration: fill nickname/village + confirm spawn.";
    return;
  }
  if (s.action === "BUILD_FARM") {
    window.__AURION_$("cbBuilding").value = "farm";
    window.__AURION_$("cbBuildLevel").value = "1";
    const r = await cbBuild(true);
    return;
  }
  if (s.action === "TRAIN_5") {
    window.__AURION_$("cbUnit").value = "militia";
    window.__AURION_$("cbTrainCount").value = "5";
    const r = await cbTrain(true);
    return;
  }
  if (s.action === "ATTACK") {
    const tgt = String((window.__AURION_$("cbAttackTarget")||{}).value || "").trim();
    if (!tgt) {
      if (fb) fb.textContent = "Pick a target in Known villages first.";
      return;
    }
    const r = await cbAttack(true);
    return;
  }
}

// After sending a command, show "Queued for tick X" and then poll last audit
// to show Applied/Rejected + reason (P13).
async function _postActionFeedback(apiResp, targetElId) {
  const el = window.__AURION_$(targetElId);
  if (!el) return;
  if (!(apiResp && apiResp.status === 200 && apiResp.data && apiResp.data.command_id)) return;
  const cmdId = String(apiResp.data.command_id);
  const tick = apiResp.data.tick;
  el.textContent = `Queued for tick ${tick} (command_id=${cmdId})`;
  // Poll a few times: command result should appear in audit.json after the tick.
  for (let i = 0; i < 20; i++) {
    await new Promise(res => setTimeout(res, 800));
    const r = await apiGet(`/api/game/command_result?command_id=${encodeURIComponent(cmdId)}`);
    if (r.status === 200 && r.data && r.data.found) {
      const result = r.data.result || {};
      const ok = !!result.applied;
      const rejected = !!result.rejected;
      if (ok) {
        el.textContent = `Applied ✅ (tick ${tick})`;
      } else if (rejected) {
        const reason = result.reason || "rejected";
        const msg = humanError(reason) || String(reason);
        el.textContent = `Rejected ❌: ${msg}`;
      } else {
        el.textContent = `Processed (tick ${tick})`;
      }
      return;
    }
  }
}

// --- One-click happy path (P9)
async function runHappyPath() {
  await loadErrorsCatalog();
  const pid = playerId();
  // capture last known battle report id to detect a new one
  let lastBattle = null;
  try {
    const arr = window.__lastReportsArr || [];
    const battles = arr.filter(it => String(it.battle_id || it.id || it.report_id || "").startsWith("battle_"));
    if (battles.length) lastBattle = String(battles[battles.length-1].battle_id || battles[battles.length-1].id || battles[battles.length-1].report_id || "");
  } catch(e) {}

  const runId = "ui_" + String(Date.now());
  show("happyPathOut", {status:"running", run_id: runId});

  const r = await apiPost("/api/game/happy_path", {player_id: pid, run_id: runId});
  if (r.status !== 200) {
    show("happyPathOut", r);
    showUserError("happyPathOut", r);
    return;
  }
  show("happyPathOut", r.data);

  // Poll reports until a new battle report appears, then auto-open report+replay.
  let tries = 0;
  const iv = setInterval(async () => {
    // Quiet UX: do not churn while tab is not visible.
    if (document.hidden) return;
    if (UI_STATE && UI_STATE.net && Number(UI_STATE.net.inflight_count || 0) > 0) return;
    tries += 1;
    await loadReports(false);
    const arr = window.__lastReportsArr || [];
    const battles = arr.filter(it => String(it.battle_id || it.id || it.report_id || "").startsWith("battle_"));
    const latest = battles.length ? String(battles[battles.length-1].battle_id || battles[battles.length-1].id || battles[battles.length-1].report_id || "") : null;
    if (latest && latest !== lastBattle) {
      clearInterval(iv);
      try { openReportById(latest); } catch(e) {}
      // if report has replay ref, load it
      try {
        const it = battles[battles.length-1];
        const rr = it.replay_ref || (it.report && it.report.replay_ref) || null;
        const rp = rr && rr.path ? String(rr.path) : latest;
        const rs = rr && rr.sha256 ? String(rr.sha256) : "";
        selectReplay(latest, rp, rs);
        await loadReplay();
      } catch(e) {}
    }
    if (tries >= 20) { clearInterval(iv); }
  }, 1500);
}

// --- Command builder (P9)
function cbFoundVillage() {
  // If no village exists, open registration flow.
  const s = window.__lastStatus || {};
  const hasVillage = !!(s && (s.village_id || (s.village && s.village.id)));
  if (hasVillage) {
    show("commandBuilderOut", {status:"ok", note:"already_has_village"});
    return;
  }
  // Pre-fill village name if provided.
  const vn = (window.__AURION_$("cbVillageName").value || "").trim();
  try { window.__AURION_$("regVillageName").value = vn || (window.__AURION_$("regVillageName").value || ""); } catch(e) {}
  // show registration card
  try { showCard("registerCard"); } catch(e) {}
  show("commandBuilderOut", {status:"open_registration"});
}

async function cbBuild(fromTutorial=false) {
  await loadErrorsCatalog();
  const pid = playerId();
  const building = (window.__AURION_$("cbBuilding").value || "").trim();
  const lvl = (window.__AURION_$("cbBuildLevel").value || "").trim();
  const payload = {building};
  if (lvl) payload.level_to = parseInt(lvl,10);
  const r = await apiPost("/api/game/command", {player_id: pid, type: "BUILD", payload, client_request_id: reqId("cb_build_"+building+"_"+(lvl||"auto"))});
  show("commandBuilderOut", r);
  if (r.status !== 200) showUserError("commandBuilderOut", r);
  await _postActionFeedback(r, fromTutorial ? "tutorialFeedback" : "commandBuilderOut");
  await loadReports(false);
}

async function cbTrain(fromTutorial=false) {
  await loadErrorsCatalog();
  const pid = playerId();
  const unit = (window.__AURION_$("cbUnit").value || "militia").trim();
  const cnt = parseInt((window.__AURION_$("cbTrainCount").value || "0").trim(), 10);
  if (!(cnt > 0)) {
    show("commandBuilderOut", {error:"invalid_amount", detail:"count must be > 0", unit, count: cnt});
    return;
  }
  const payload = {unit, count: cnt};
  const r = await apiPost("/api/game/command", {player_id: pid, type: "TRAIN", payload, client_request_id: reqId("cb_train_"+unit+"_"+String(cnt||0))});
  show("commandBuilderOut", r);
  if (r.status !== 200) showUserError("commandBuilderOut", r);
  await _postActionFeedback(r, fromTutorial ? "tutorialFeedback" : "commandBuilderOut");
  await loadReports(false);
}

async function cbAttack(fromTutorial=false) {
  await loadErrorsCatalog();
  const pid = playerId();
  const target = (window.__AURION_$("cbAttackTarget").value || "").trim();
  const n = parseInt((window.__AURION_$("cbAttackMilitia").value || "0").trim(), 10);
  const s = window.__lastStatus || {};
  const fromId = (s && (s.village_id || (s.village && s.village.id))) ? (s.village_id || s.village.id) : "";
  if (!fromId || !target || !(n>0)) {
    show("commandBuilderOut", {error:"missing from/target/militia", from_village_id: fromId, target, militia:n});
    return;
  }
  const payload = {from_village_id: String(fromId), to_village_id: String(target), troops: {militia: n}};
  const r = await apiPost("/api/game/command", {player_id: pid, type: "ATTACK", payload, client_request_id: reqId("cb_attack_"+String(target)+"_"+String(n))});
  show("commandBuilderOut", r);
  if (r.status !== 200) showUserError("commandBuilderOut", r);
  await _postActionFeedback(r, fromTutorial ? "tutorialFeedback" : "commandBuilderOut");
  await loadReports(false);
}


async function apiPost(path, body) {
  // DEV web mode (outside Telegram): many endpoints require an explicit player_id.
  // The UI derives playerId() from querystring (?player_id=...) so inject it into POST bodies
  // when missing, to avoid 400s on actions (scout/attack/build/etc.).
  let payload = body;
  try {
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    if (!hasInit && payload && typeof payload === 'object' && !Array.isArray(payload)) {
      if (!('player_id' in payload) || !String(payload.player_id || '').trim()) {
        payload = Object.assign({}, payload, {player_id: playerId()});
      }
    }
  } catch(e) {}

  const r = await apiFetch('POST', path, payload, {retry: true, key: `POST:${String(path||'')}`});
  if (_devConsole.enabled) {
    try {
      if (path.startsWith("/api/game/command")) {
        const ct = (payload && payload.type) ? String(payload.type) : "(unknown)";
        _devConsolePush(_devConsole.commands, `POST ${path} ${ct} -> ${r.status}`);
      }
      if (r.status >= 400) {
        _devConsole.lastError = {method:"POST", path, status: r.status, body: payload, data: r.data};
      }
      _devConsoleRender();
    } catch(e) {}
  }
  // Wave 4: Show error with reason_text if available
  if (r.status >= 400 && window.__ui_errors && window.__ui_errors.showError) {
    try {
      window.__ui_errors.showError(r.data || {}, r.status);
    } catch(e) {}
  }

  // Game UX: after a successful command in AUTOTICK mode, auto-open the newest report once.
  // This turns "click -> evidence" into a single loop without the player hunting for reports.
  try {
    const isCmd = !!(path && typeof path === 'string' && path.startsWith('/api/game/command'));
    const ok = !!(r && r.status === 200);
    const autoTick = !!(r && r.data && typeof r.data === 'object' && r.data.auto_tick_applied === true);
    if (isCmd && ok && autoTick) {
      const ct = (payload && payload.type) ? String(payload.type) : '';
      // Avoid noisy auto-opens for low-signal commands.
      const allow = (ct === 'ATTACK' || ct === 'EXPEDITION_SEND' || ct === 'EXPEDITION_START' || ct === 'EXPEDITION_CHOOSE' || ct === 'SCAN_AREA' || ct === 'CLAIM_TILE');
      if (allow) {
        window.__AURION_AUTOREPORT_PENDING = true;
        setTimeout(async () => {
          if (!window.__AURION_AUTOREPORT_PENDING) return;
          window.__AURION_AUTOREPORT_PENDING = false;
          try { if (typeof loadReports === 'function') await loadReports(false); } catch (_e) {}
          try { if (typeof refreshAll === 'function') await refreshAll(); } catch (_e) {}

          // Pick newest report id from status.
          const st = window.__lastStatus || {};
          const rr = Array.isArray(st.reports_recent) ? st.reports_recent : [];
          const latest = (rr.length > 0 && rr[0] && typeof rr[0] === 'object') ? rr[0] : null;
          const latestRid = latest ? String(latest.report_id || latest.id || latest.rid || '') : '';
          const pid = (typeof playerId === 'function') ? String(playerId() || '') : '';
          const openedRid = (pid && latestRid) ? String(window.localStorage.getItem('aurion_last_report_opened_' + pid) || '') : '';
          if (latestRid && (!openedRid || openedRid !== latestRid)) {
            if (window.__ui_reports_openReport && typeof window.__ui_reports_openReport === 'function') {
              await window.__ui_reports_openReport(latestRid);
            } else if (typeof openReportById === 'function') {
              await openReportById(latestRid);
            }
            try { if (typeof loadReplay === 'function') await loadReplay(); } catch (_e2) {}
          }
        }, 350);
      }
    }
  } catch (_e) {
    // UI-only best effort
  }
  return r;
}

// --- Asset manifest (optional). Served by miniapp server under /assets/...
let _assets = null;
let _lastVillage = null;
let _lastWorldTick = null;
let _lastRejected = null;
async function loadAssetsManifest() {
  if (_assets) return _assets;
  try {
    const r = await fetch("assets/generated/manifest.json", {method:"GET"});
    if (!r.ok) return null;
    _assets = await r.json();
    return _assets;
  } catch(e) {
    return null;
  }
}

async function _applyBuildingIcons() {
  const am = await loadAssetsManifest();
  if (!am || !am.buildings) return;
  const btns = document.querySelectorAll("button.buildBtn[data-building]");
  btns.forEach((b) => {
    const key = b.getAttribute("data-building");
    const file = (am.buildings[key] && am.buildings[key].file) ? String(am.buildings[key].file) : "";
    if (!file) return;
    const img = b.querySelector("img.icon");
    if (!img) return;
    img.src = `/assets/generated/${file}`;
    img.style.display = "inline-block";
  });
}

async function _applyBuildCostHints() {
  const btns = document.querySelectorAll("button.buildBtn[data-building]");
  btns.forEach((b) => {
    b.addEventListener("mouseenter", async () => {
      try {
        const key = String(b.getAttribute("data-building") || "");
        if (!key) return;
        // Ensure we have a cached village snapshot to compute next level.
        if (!_lastVillage) {
          await loadStatus();
        }
        const buildings = (_lastVillage && _lastVillage.buildings) ? _lastVillage.buildings : {};
        const cur = buildings && typeof buildings === "object" ? Number(buildings[key] || 0) : 0;
        const level_to = Math.max(1, cur + 1);
        const r = await apiGet(`/api/game/build_preview?building=${encodeURIComponent(key)}&level_to=${encodeURIComponent(String(level_to))}`);
        if (r.status !== 200 || !r.data) return;
        const cost = r.data.cost || {};
        const dur = r.data.duration_ticks;
        b.title = `Build ${key} -> lvl ${level_to} | cost: W${cost.wood||0} C${cost.clay||0} I${cost.iron||0} F${cost.food||0} | dur: ${dur} ticks`;
      } catch {
        // ignore
      }
    });
  });
}

function show(preId, obj) {
  const pre = document.getElementById(preId);
  if (!pre) return;

  // In PLAY mode, hide raw JSON dumps in advanced / More tabs (player-belief polish).
  try {
    const devOn = document.body && document.body.classList && document.body.classList.contains('devOn');
    if (!devOn && pre.tagName === 'PRE') {
      const inMore = !!pre.closest('[data-tab="more"]');
      const inAdvanced = !!pre.closest('[data-advanced="1"]') || !!pre.closest('[data-dev-only="1"]');
      if ((inMore || inAdvanced)) {
        pre.textContent = '';
        return;
      }
    }
  } catch(e) {
    // ignore
  }

  let text = '';
  try {
    if (typeof obj === 'string') {
      text = obj;
    } else {
      text = JSON.stringify(obj, null, 2);
    }
  } catch (e) {
    text = String(obj);
  }
  pre.textContent = text;
}

function _extractPrimaryVillage(statusObj) {
  if (!statusObj || typeof statusObj !== "object") return null;
  if (statusObj.village && typeof statusObj.village === "object") return statusObj.village;
  if (Array.isArray(statusObj.villages) && statusObj.villages.length) return statusObj.villages[0];
  return null;
}


async function sha256Hex(text) {
  const enc = new TextEncoder();
  const buf = await crypto.subtle.digest("SHA-256", enc.encode(text));
  const arr = Array.from(new Uint8Array(buf));
  return arr.map(b => b.toString(16).padStart(2, "0")).join("");
}

function escapeHtml(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
function escapeJs(s) {
  return String(s).replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/\n/g, "\\n").replace(/\r/g, "");
}

function _annotateStatusForUI(r) {
  if (!r || r.status !== 200 || !r.data || typeof r.data !== "object") return r;
  const v = _extractPrimaryVillage(r.data);
  const tick = (r.data.world && typeof r.data.world.tick !== "undefined") ? Number(r.data.world.tick) : null;
  _lastVillage = v;
  _lastWorldTick = tick;
  const q = v && Array.isArray(v.build_queue) ? v.build_queue : [];
  if (q.length) {
    const job = q[0];
    r.data.ui = r.data.ui || {};
    r.data.ui.build_queue = {
      building: job.building,
      level_to: job.level_to,
      finish_tick: job.finish_tick,
      eta_ticks: (tick != null && typeof job.finish_tick !== "undefined") ? (Number(job.finish_tick) - tick) : null,
    };
  } else {
    r.data.ui = r.data.ui || {};
    r.data.ui.build_queue = {empty: true};
  }

  // Cap pressure warnings (classic strategy feel: prevent wasting production).
  try {
    const cap = (r.data.world && r.data.world.params && r.data.world.params.resource_cap) ? Number(r.data.world.params.resource_cap) : null;
    if (cap && v && v.resources) {
      const warn = [];
      ["wood","clay","iron","food"].forEach((k) => {
        const val = Number(v.resources[k] || 0);
        if (val >= cap * 0.95) warn.push(`${k} near cap (${val}/${cap})`);
      });
      r.data.ui = r.data.ui || {};
      r.data.ui.cap_warnings = warn;
    }
  } catch {}

  // Last error (from inbox) for clearer UX.
  if (_lastRejected && typeof _lastRejected === "object") {
    r.data.ui = r.data.ui || {};
    r.data.ui.last_error = _lastRejected;
  }
  return r;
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

  // UI must not expose advanced gameplay panels before the player actually has a village.
  // (village rule: no village -> only registration/onboarding + map browsing.)
  try {
    const d0 = (r && r.data && typeof r.data === 'object') ? r.data : {};
    const vid0 = String((d0.village && d0.village.id) || d0.village_id || '').trim();
    setAdvancedPanelsVisible(!!vid0);
  } catch (e) {}

  renderVillageHome(r);
  try { await loadTutorial(); } catch(e) { /* must never block */ }
  return r;
}

// -----------------
// Vertical Slice: Tutorial (VS1)
// -----------------

let __lastTutorial = null;
let __vsNextCardId = null;
let __vsNextTab = null;

function _cardIdForNextTab(nextTab) {
  const t = String(nextTab || "").trim();
  if (t === "home") return "villageHomeCard";
  if (t === "map") return "mapCard";
  if (t === "hero") return "heroWrap";
  if (t === "command") return "commandBuilderCard";
  if (t === "reports") return "reportsCard";
  // fallback
  return "villageHomeCard";
}

async function loadTutorial() {
  const box = window.__AURION_$("tutorialBox");
  const out = window.__AURION_$("tutorialOut");
  if (!box || !out) return;

  const d = window.__lastStatus;
  const vs = (d && typeof d === "object") ? (d.vertical_slice || {}) : {};
  const enabled = !!vs.enabled;
  if (!enabled) {
    box.style.display = "none";
    __lastTutorial = null;
    __vsNextCardId = null;
    return;
  }
  box.style.display = "block";

  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/tutorial` : `/api/game/tutorial?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  __lastTutorial = r;
  if (!(r && r.status === 200 && r.data && r.data.schema === "tutorial_v1")) {
    out.innerHTML = `<b>Tutorial error</b><br/><pre>${escapeHtml(JSON.stringify(r, null, 2))}</pre>`;
    __vsNextCardId = null;
    return;
  }
  renderTutorial(r.data);
}

function renderTutorial(t) {
  const box = window.__AURION_$("tutorialBox");
  const out = window.__AURION_$("tutorialOut");
  const dbg = window.__AURION_$("tutorialDebug");
  if (!box || !out) return;

  // UI Game Mode: Hard state machine for "What to do next"
  const d = (window.__ui_lastStatus && typeof window.__ui_lastStatus === 'object') ? window.__ui_lastStatus : window.__lastStatus;
  const hv = hasVillageFromStatus(d);
  let uiModeHtml = "";
  const _pill = (label, state) => {
    const s = String(state || 'todo');
    const bg = (s === 'done') ? 'rgba(60,180,120,.18)' : ((s === 'now') ? 'rgba(70,140,255,.18)' : 'rgba(255,255,255,.06)');
    const br = (s === 'done') ? 'rgba(60,180,120,.35)' : ((s === 'now') ? 'rgba(70,140,255,.35)' : 'rgba(255,255,255,.10)');
    const fg = (s === 'done') ? 'rgba(190,255,220,.95)' : ((s === 'now') ? 'rgba(220,235,255,.95)' : 'rgba(235,235,235,.85)');
    const icon = (s === 'done') ? '✓' : ((s === 'now') ? '▶' : '•');
    return `<span style="display:inline-flex; align-items:center; gap:8px; padding:6px 10px; border-radius:999px; background:${bg}; border:1px solid ${br}; color:${fg}; margin:4px 6px 0 0; white-space:nowrap;"><span style="font-weight:900;">${icon}</span><span>${escapeHtml(String(label||''))}</span></span>`;
  };
  
  if (!hv) {
    uiModeHtml = `
      <div style="font-weight:900; color:var(--accent);">Start game</div>
      <div class="small" style="margin-top:6px;">Svět ještě nemá vesnici. Nejrychlejší cesta je demo flow.</div>
      <div style="margin-top:10px;">${_pill('Create village', 'now')}${_pill('Build farm', 'todo')}${_pill('Train militia', 'todo')}${_pill('Explore map', 'todo')}</div>
      <div class="small" style="margin-top:10px; opacity:.92;">Klikni nahoře na <b>Demo: New Player</b> nebo <b>New Game</b>.</div>
    `;
    out.innerHTML = uiModeHtml;
    return;
  }

  // Has village - check state machine (Open Beta Golden Path)
  const v = (d && d.village) || {};
  const buildings = (v && typeof v.buildings === 'object' && v.buildings) ? v.buildings : {};
  const troops = (d && typeof d.troops === 'object' && d.troops) ? d.troops : {};
  const hasFarm = !!(buildings.farm && Number(buildings.farm) > 0);
  const hasBarracks = !!(buildings.barracks && Number(buildings.barracks) > 0);
  const hasMilitia = !!(troops.militia && Number(troops.militia) > 0);

  // Prefer deterministic recommendations (Spell Lab / Armory / Equip) when present.
  const recs = (d && Array.isArray(d.recommendations)) ? d.recommendations : [];
  function _firstRecWithAction(action) {
    for (let i = 0; i < recs.length; i++) {
      const r = recs[i];
      const acts = (r && Array.isArray(r.actions)) ? r.actions : [];
      for (let j = 0; j < acts.length; j++) {
        const a = acts[j];
        if (a && String(a.type||'') === String(action)) return { rec: r, act: a };
      }
    }
    return null;
  }

  // Recent battle report/replay (if available) - open it.
  let reportId = null;
  try {
    const rr = (d && Array.isArray(d.reports_recent)) ? d.reports_recent : [];
    for (let i = 0; i < rr.length; i++) {
      const r = rr[i];
      const kind = String(r && r.kind || '');
      const rid = String(r && r.id || '');
      if (kind === 'battle' && rid) { reportId = rid; break; }
    }
  } catch(e) { reportId = null; }

  let nextAction = "";
  let nextButton = "";
  let stepNow = "";
  const steps = [
    { key: 'village', label: 'Create village' },
    { key: 'farm', label: 'Build farm' },
    { key: 'barracks', label: 'Build barracks' },
    { key: 'militia', label: 'Train militia' },
    { key: 'map', label: 'Explore map' },
    { key: 'dungeon', label: 'Enter dungeon' },
    { key: 'replay', label: 'Watch replay' },
  ];
  const doneSet = {};
  doneSet.village = true;
  doneSet.farm = !!hasFarm;
  doneSet.barracks = !!hasBarracks;
  doneSet.militia = !!hasMilitia;

  // 1) Build basics
  if (!hasFarm) {
    nextAction = "Build farm";
    nextButton = '<button onclick="cbBuild(); travianTab(\'village\');" style="margin-top:8px;">Build farm</button>';
    stepNow = 'farm';
  } else if (!hasBarracks) {
    nextAction = "Build barracks";
    nextButton = '<button onclick="cbBuild(); travianTab(\'village\');" style="margin-top:8px;">Build barracks</button>';
    stepNow = 'barracks';
  } else if (!hasMilitia) {
    nextAction = "Train militia";
    nextButton = '<button onclick="cbTrain(); travianTab(\'village\');" style="margin-top:8px;">Train militia</button>';
    stepNow = 'militia';
  } else {
    // 2) If we can combine a spell or craft gear, do it (recommended loop)
    const comb = _firstRecWithAction('combine');
    const craft = _firstRecWithAction('craft');
    const equip = _firstRecWithAction('equip');

    if (comb) {
      nextAction = "Discover spell (Alchemy)";
      nextButton = '<button onclick="travianTab(\'village\');" style="margin-top:8px;">Open Village → Spell Lab</button>';
      stepNow = 'map';
    } else if (craft) {
      nextAction = "Craft unit gear (Armory)";
      nextButton = '<button onclick="travianTab(\'village\');" style="margin-top:8px;">Open Village → Armory</button>';
      stepNow = 'map';
    } else if (equip) {
      nextAction = "Equip villagers";
      nextButton = '<button onclick="travianTab(\'village\');" style="margin-top:8px;">Open Village → Armory → Equip</button>';
      stepNow = 'map';
    } else if (reportId) {
      nextAction = "Watch battle replay";
      nextButton = `<button onclick="openReportById('${reportId}'); travianTab('reports');" style="margin-top:8px;">Open replay</button>`;
      stepNow = 'replay';
    } else {
      // 3) Map-first: Expedition is world-facing (ingredients/blueprints), Dungeon is keyed.
      const keys = (d && d.keys_owned && typeof d.keys_owned === 'object') ? d.keys_owned : {};
      const hasAnyKey = Object.keys(keys||{}).some(k => Number(keys[k]||0) > 0);
      if (hasAnyKey) {
        nextAction = "Enter dungeon (needs key)";
        nextButton = '<button onclick="travianTab(\'map\');" style="margin-top:8px;">Go to Map → Click a Dungeon</button>';
        stepNow = 'dungeon';
      } else {
        nextAction = "Send expedition (find blueprints/ingredients)";
        nextButton = '<button onclick="travianTab(\'map\');" style="margin-top:8px;">Go to Map → Click a Tile → Expedition</button>';
        stepNow = 'map';
      }
    }
  }

  // Mark map as done when we have at least one report or at least one scan journal entry.
  try {
    const rr = (d && Array.isArray(d.reports_recent)) ? d.reports_recent : [];
    if (rr.length > 0) doneSet.map = true;
  } catch(e) {}
  
  const pills = steps.map(s => {
    const st = doneSet[s.key] ? 'done' : ((s.key === stepNow) ? 'now' : 'todo');
    return _pill(s.label, st);
  }).join('');

  // v207: Balance HUD (tiny but actionable)
  // Goal: player immediately sees if they are resource-starved vs capped.
  // Determinism: stable ordering + explicit resources, never iterate object keys.
  function _balanceHudHtml(statusObj) {
    const dd = (statusObj && typeof statusObj === 'object') ? statusObj : {};
    const vv = (dd && dd.village && typeof dd.village === 'object') ? dd.village : {};
    const res = (vv && vv.resources && typeof vv.resources === 'object') ? vv.resources : {};
    const caps = (vv && vv.caps && typeof vv.caps === 'object') ? vv.caps : {};
    const order = [
      { k: 'wood', label: 'Wood' },
      { k: 'clay', label: 'Clay' },
      { k: 'iron', label: 'Iron' },
      { k: 'food', label: 'Food' },
    ];
    function _n(v) {
      const x = Number(v);
      return Number.isFinite(x) ? x : 0;
    }
    function _pct(cur, cap) {
      const c = Math.max(0, _n(cur));
      const m = Math.max(1, _n(cap));
      const p = Math.floor(Math.max(0, Math.min(100, (c / m) * 100)));
      return { c, m, p };
    }

    let minP = 100;
    let maxP = 0;
    const rows = [];
    for (let i = 0; i < order.length; i++) {
      const o = order[i];
      const cur = res[o.k];
      const cap = (o.k === 'food') ? (caps.food_cap ?? caps.food ?? vv.food_cap) : (caps[o.k] ?? vv[o.k + '_cap']);
      const r = _pct(cur, cap);
      minP = Math.min(minP, r.p);
      maxP = Math.max(maxP, r.p);
      rows.push({ label: o.label, p: r.p, cur: r.c, cap: r.m });
    }

    // Derive one line of actionable meaning.
    let hint = '';
    if (minP <= 15) hint = 'Low resources: prioritize production/raids.';
    else if (maxP >= 90) hint = 'Near cap: spend/queue builds to avoid waste.';
    else hint = 'Balanced: keep loop (expedition/dungeon/market).';

    const bar = (p) => {
      const pp = Math.max(0, Math.min(100, Number(p)||0));
      const bg = 'rgba(255,255,255,.06)';
      const fill = (pp <= 20) ? 'rgba(248,113,113,.65)' : ((pp >= 90) ? 'rgba(251,191,36,.65)' : 'rgba(74,222,128,.55)');
      return `<div style="height:8px; border-radius:999px; background:${bg}; border:1px solid rgba(255,255,255,.10); overflow:hidden;">
        <div style="height:8px; width:${pp}%; background:${fill};"></div>
      </div>`;
    };

    const lines = rows.map((r) => {
      return `<div style="display:grid; grid-template-columns: 64px 1fr 90px; gap:10px; align-items:center; margin-top:6px;">
        <div class="small" style="opacity:.92;">${escapeHtml(r.label)}</div>
        <div>${bar(r.p)}</div>
        <div class="small" style="text-align:right; opacity:.85;">${escapeHtml(String(r.cur))}/${escapeHtml(String(r.cap))}</div>
      </div>`;
    }).join('');

    return `
      <div style="margin-top:12px; padding-top:10px; border-top:1px solid rgba(255,255,255,.10);">
        <div class="small" style="opacity:.9;">Balance</div>
        <div class="small" style="margin-top:4px; opacity:.85;">${escapeHtml(hint)}</div>
        ${lines}
      </div>
    `;
  }

  const balanceHtml = _balanceHudHtml(d);

  uiModeHtml = `
    <div style="font-weight:900; color:var(--accent);">${escapeHtml(nextAction)}</div>
    <div class="small" style="margin-top:6px; opacity:.92;">One-click next step. Then refresh the tabs and keep moving.</div>
    <div style="margin-top:8px;">${nextButton}</div>
    <div style="margin-top:10px;">${pills}</div>
    ${balanceHtml}
  `;

  out.innerHTML = uiModeHtml;

  // Original tutorial rendering (fallback if vertical slice enabled)
  const step = (t && typeof t === "object") ? (t.step || {}) : {};
  const prog = (t && typeof t === "object") ? (t.progress || {}) : {};
  const enabled = !!(d && d.vertical_slice && d.vertical_slice.enabled);
  if (enabled) {
    const done = Number(prog.done || 0);
    const total = Number(prog.total || 0);
    const pct = (total > 0) ? Math.max(0, Math.min(100, Math.floor((done / total) * 100))) : 0;
    const title = String(step.title || "");
    const text = String(step.text || "");
    const nextTab = String(step.next_tab || "home");
    __vsNextCardId = _cardIdForNextTab(nextTab);
    __vsNextTab = nextTab;
    try { window.__vsHighlightId = _highlightIdForStepKey(String(step.key||'')); applyVsHighlight(); } catch(e) {}
    
    out.innerHTML = `
      ${uiModeHtml}
      <div class="hr" style="margin:12px 0;"></div>
      <div class="small" style="opacity:.9;">Tutorial: ${done}/${total} (${pct}%)</div>
      <div style="margin-top:6px; font-weight:900;">${escapeHtml(title)}</div>
      <div class="small" style="margin-top:6px;">${escapeHtml(text)}</div>
      <div class="small" style="margin-top:6px; opacity:.9;">Next tab: <b>${escapeHtml(nextTab)}</b></div>
    `;
  }
  
  try {
    if (dbg) {
      dbg.style.display = "none";
      dbg.textContent = JSON.stringify(t, null, 2);
    }
  } catch(e) {}
}

function vsGoToNext() {
  const tab = String(__vsNextTab || '').trim();
  try {
    if (tab === 'map') travianTab('map');
    else if (tab === 'reports') travianTab('reports');
    else if (tab === 'inbox') travianTab('inbox');
    else if (tab === 'more') travianTab('more');
    else travianTab('village');
  } catch (e) {}

  const id = __vsNextCardId;
  if (!id) return;
  const go = () => {
    try {
      const el = window.__AURION_$(id);
      if (el && el.scrollIntoView) {
        el.scrollIntoView({behavior: 'smooth', block: 'start'});
      }
    } catch (e) {}
    try { applyVsHighlight(); } catch (e) {}
  };
  setTimeout(go, 120);
}



function _fmt(n) {
  try { return String(Number(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ","); } catch { return String(n); }
}

// B3: Wrapper for renderVillageHome (delegating to ui_village.js module)
// KROK 7: Implementation moved to ui_village.js, wrapper remains here for backward compatibility
function renderVillageHome(r) {
  if (window.__ui_village_renderVillageHome) {
    return window.__ui_village_renderVillageHome(r);
  }
  
  // Fallback implementation (should not be reached if modules load correctly)
  try {
    const out = window.__AURION_$("homeOut");
    if (out) out.innerHTML = "<div class='small'>Village module not loaded. Please refresh.</div>";
  } catch(e) {
    console.error("renderVillageHome fallback failed:", e);
  }
  return null;
}

// KROK 7: Legacy implementation removed - now in ui_village.js
// _renderVillageHomeImpl was moved to ui/modules/ui_village.js as window.__ui_village_renderVillageHome

// KROK 24: Helper to get replay path from last opened report
function _lastOpenedReportReplayPath() {
  const box = window.__AURION_$('reportsOut');
  const raw = box ? (box.textContent || '') : '';
  if (!raw.trim()) return "";
  try {
    const r = JSON.parse(raw);
    const rep = r && r.data ? r.data : r; // show() někdy ukládá celé, někdy jen data
    const rr = rep && (rep.replay_ref || (rep.report && rep.report.replay_ref)) ? (rep.replay_ref || rep.report.replay_ref) : null;
    return (rr && rr.path) ? String(rr.path) : "";
  } catch(e) { return ""; }
}

// KROK 22: First Quest panel state machine
function updateFirstQuestPanel(status, reports) {
  const panel = window.__AURION_$('firstQuestPanel');
  const statusEl = window.__AURION_$('questStatus');
  const actionsEl = window.__AURION_$('questActions');
  if (!panel || !statusEl || !actionsEl) return;

  const v = status.village || {};
  const buildings = (v.buildings && typeof v.buildings === 'object') ? v.buildings : {};
  const troops = status.troops || {};
  const farmBuilt = Number(buildings.farm || 0) > 0;
  const militiaTrained = Number(troops.militia || 0) > 0;
  const hasReports = Array.isArray(reports) && reports.length > 0;
  // KROK 23: Use actual flags instead of hasReports
  const reportOpened = !!window.__questReportOpened;
  const replayOpened = !!window.__questReplayOpened;

  let statusText = '';
  let actionsHtml = '';

  if (!farmBuilt) {
    statusText = '1/5: Build a farm to start producing food.';
    actionsHtml = '<button onclick="abQuickBuild(\'farm\'); refreshAll();">Build Farm</button>';
  } else if (!militiaTrained) {
    statusText = '2/5: Train militia units to attack.';
    actionsHtml = '<button onclick="cbTrain(); refreshAll();">Train Militia</button>';
  } else if (!hasReports) {
    statusText = '3/5: Attack an NPC village to get your first battle report.';
    actionsHtml = '<button onclick="cbAttack(); refreshAll();">Attack NPC</button>';
  } else if (!reportOpened) {
    statusText = '4/5: Open your latest battle report.';
    const latestReport = reports[0];
    const reportId = latestReport.battle_id || latestReport.id || latestReport.report_id || '';
    actionsHtml = `<button onclick="openReportById('${reportId}'); refreshAll();">Open Latest Report</button>`;
  } else if (!replayOpened) {
    statusText = '5/5: Watch the replay to see how the battle unfolded.';
    // KROK 24: Get replay path from actually opened report, not from reports_recent
    const replayPath = _lastOpenedReportReplayPath();
    if (replayPath) {
      actionsHtml = `<button onclick="window.__AURION_$('replayId').value='${escapeJs(replayPath)}'; loadReplay(); refreshAll();">Open Replay</button>`;
    } else {
      // If no replay path yet, show message to open report first
      if (hasReports && reportOpened) {
        statusText = '5/5: This report has no replay. Quest complete!';
        actionsHtml = '<div class="small" style="color:#4a6fa5;">✓ All quest steps completed!</div>';
      } else {
        statusText = '4/5: Open your latest battle report first.';
        const latestReport = reports[0];
        const reportId = latestReport.battle_id || latestReport.id || latestReport.report_id || '';
        actionsHtml = `<button onclick="openReportById('${escapeJs(reportId)}'); refreshAll();">Open Latest Report</button>`;
      }
    }
  } else {
    statusText = '✓ Quest complete! You have completed First Blood.';
    actionsHtml = '<div class="small" style="color:#4a6fa5;">✓ All quest steps completed!</div>';
  }

  statusEl.textContent = statusText;
  actionsEl.innerHTML = actionsHtml;
}

// KROK 29: Quest 2 - Trade & Alliance onboarding
function updateQuest2Panel(status) {
  const panel = window.__AURION_$('quest2Panel');
  const statusEl = window.__AURION_$('quest2Status');
  const actionsEl = window.__AURION_$('quest2Actions');
  if (!panel || !statusEl || !actionsEl) return;
  
  // Check Quest 1 completion
  const v = status.village || {};
  const buildings = (v.buildings && typeof v.buildings === 'object') ? v.buildings : {};
  const troops = status.troops || {};
  const farmBuilt = Number(buildings.farm || 0) > 0;
  const militiaTrained = Number(troops.militia || 0) > 0;
  const hasReports = Array.isArray(status.reports_recent) && status.reports_recent.length > 0;
  const quest1Complete = farmBuilt && militiaTrained && hasReports && window.__questReportOpened && window.__questReplayOpened;
  
  if (!quest1Complete) {
    panel.style.display = 'none';
    return;
  }
  
  panel.style.display = 'block';
  
  // Quest 2 state
  const alliance = status.alliance || {};
  const allianceTag = alliance.tag || '';
  const allianceRole = alliance.role || '';
  const inAlliance = !!allianceTag;
  const isLeader = allianceRole === 'leader';
  
  const marketOffers = status.market_offers || [];
  const pid = playerId();
  const hasCreatedOffer = marketOffers.some(o => o.creator_id === pid && o.status === 'OPEN');
  
  // KROK 37: Check activity feed for real market_offer_taken (not fake) - async
  (async () => {
    let hasAcceptedOffer = false;
    try {
      const actR = await fetch(_apiUrl('/api/game/activity?player_id=' + encodeURIComponent(pid) + '&limit=50'), {headers: authHeaders()});
      const actJ = await actR.json();
      if (actR.ok && Array.isArray(actJ.items)) {
        hasAcceptedOffer = actJ.items.some(ev => {
          const type = String(ev.type || '').toLowerCase();
          const payload = ev.payload || {};
          return (type.includes('market_offer_taken') || type.includes('trade_accept')) && payload.buyer_id === pid;
        });
      }
    } catch(e) {}
    
    let statusText = '';
    let actionsHtml = '';
    let currentStep = 0;
    
    if (!inAlliance) {
      currentStep = 1;
      statusText = '1/5: Create an alliance to start social gameplay.';
      actionsHtml = '<button onclick="allianceCreate(); refreshAll();">Create Alliance</button>';
    } else if (isLeader && (alliance.members_count || 0) < 2) {
      currentStep = 2;
      statusText = '2/5: Invite another player to join your alliance (or use a second account).';
      actionsHtml = '<div class="small">Share your alliance tag: <strong>' + escapeHtml(allianceTag) + '</strong></div>';
    } else if (!hasCreatedOffer) {
      currentStep = 3;
      statusText = '3/5: Create a market offer to trade resources.';
      actionsHtml = '<button onclick="travianTab(\'more\'); refreshAll();">Go to Market</button>';
    } else if (!hasAcceptedOffer) {
      currentStep = 4;
      statusText = '4/5: Accept a market offer from another player.';
      // KROK 37: Single-player assist hint
      actionsHtml = '<button onclick="travianTab(\'more\'); marketLoadOffers(); refreshAll();">View Market Offers</button>';
      if (window.__devToolsShown) {
        actionsHtml += '<div class="small" style="margin-top:6px; opacity:.8;">Tip: Use "Playtest: 2 Players" to test with a second account.</div>';
      } else {
        actionsHtml += '<div class="small" style="margin-top:6px; opacity:.8;">Tip: Open a second window with a different player_id to test trading.</div>';
      }
    } else {
      currentStep = 5;
      statusText = '✓ Quest 2 Complete! You\'ve mastered trading and alliances.';
      actionsHtml = '<div class="small" style="color:#4a6fa5;">Congratulations!</div>';
    }
    
    statusEl.textContent = statusText;
    actionsEl.innerHTML = actionsHtml;
  })();
}

// KROK 41: Quest 3 - Season Ready
async function updateQuest3Panel(status) {
  const panel = window.__AURION_$('quest3Panel');
  const statusEl = window.__AURION_$('quest3Status');
  const actionsEl = window.__AURION_$('quest3Actions');
  if (!panel || !statusEl || !actionsEl) return;
  
  // Check Quest 2 completion
  const alliance = status.alliance || {};
  const allianceTag = alliance.tag || '';
  const marketOffers = status.market_offers || [];
  const pid = playerId();
  const hasCreatedOffer = marketOffers.some(o => o.creator_id === pid && o.status === 'OPEN');
  
  // Check if Quest 2 is complete (alliance + market accept)
  let quest2Complete = false;
  try {
    const actR = await fetch(_apiUrl('/api/game/activity?player_id=' + encodeURIComponent(pid) + '&limit=50'), {headers: authHeaders()});
    const actJ = await actR.json();
    if (actR.ok && Array.isArray(actJ.items)) {
      const MARKET_OFFER_ACCEPTED = 'market_offer_taken';
      const TRADE_ACCEPT_REQUEST = 'TRADE_ACCEPT_REQUEST';
      const hasAcceptedOffer = actJ.items.some(ev => {
        const type = String(ev.type || '');
        const payload = ev.payload || {};
        return (type === MARKET_OFFER_ACCEPTED || type === TRADE_ACCEPT_REQUEST) && payload.buyer_id === pid;
      });
      quest2Complete = !!allianceTag && hasCreatedOffer && hasAcceptedOffer;
    }
  } catch(e) {}
  
  if (!quest2Complete) {
    panel.style.display = 'none';
    return;
  }
  
  panel.style.display = 'block';
  
  // Quest 3 state
  const leaderboardOpened = !!window.__questLeaderboardOpened;
  
  // KROK 41: Check if score increased (battle win or trade commit)
  let scoreIncreased = false;
  try {
    const actR = await fetch(_apiUrl('/api/game/activity?player_id=' + encodeURIComponent(pid) + '&limit=100'), {headers: authHeaders()});
    const actJ = await actR.json();
    if (actR.ok && Array.isArray(actJ.items)) {
      const BATTLE_RESOLVED = 'BATTLE_RESOLVED';
      const TRADE_COMMITTED = 'TRADE_ACCEPT_COMMIT';
      const MARKET_OFFER_ACCEPTED = 'market_offer_taken';
      scoreIncreased = actJ.items.some(ev => {
        const type = String(ev.type || '');
        const payload = ev.payload || {};
        if (type === BATTLE_RESOLVED) {
          return payload.attacker_id === pid || payload.defender_id === pid;
        }
        if (type === TRADE_COMMITTED || type === MARKET_OFFER_ACCEPTED) {
          return payload.buyer_id === pid || payload.seller_id === pid;
        }
        return false;
      });
    }
  } catch(e) {}
  
  let statusText = '';
  let actionsHtml = '';
  let currentStep = 0;
  
  if (!leaderboardOpened) {
    currentStep = 1;
    statusText = '1/3: Open the Leaderboard to see your ranking.';
    actionsHtml = '<button onclick="travianTab(\'leaderboard\'); window.__questLeaderboardOpened = true; refreshAll();">Open Leaderboard</button>';
  } else if (!scoreIncreased) {
    currentStep = 2;
    statusText = '2/3: Increase your score by winning a battle or completing a trade.';
    actionsHtml = '<div class="small">Win a battle or complete a market trade to increase your score.</div>';
  } else {
    currentStep = 3;
    statusText = '✓ Quest 3 Complete! You understand how seasons and leaderboards work.';
    actionsHtml = '<div class="small" style="color:#4a6fa5;">Congratulations!</div>';
  }
  
  statusEl.textContent = statusText;
  actionsEl.innerHTML = actionsHtml;
}

async function loadReports(raw=false) {
  // Reports lane: fast + human-readable.
  // We intentionally use /reports/recent instead of the heavier legacy /reports list.
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);

  const onlyMine = !!(window.__AURION_$('reportsMine') && window.__AURION_$('reportsMine').checked);
  const search = (window.__AURION_$('reportsSearch') ? (window.__AURION_$('reportsSearch').value || '').trim() : '').toLowerCase();
  const kind = (window.__AURION_$('reportsKind') ? (window.__AURION_$('reportsKind').value || 'all') : 'all');

  // Build URL deterministically.
  let url = `/api/game/reports/recent?limit=60`;
  if (!hasInit) url += `&player_id=${encodeURIComponent(pid)}`;

  const r = await apiGet(url);

  if (raw) {
    show("reportsOut", r);
    return;
  }

  const el = window.__AURION_$("reportsList");
  if (!(r && r.status === 200 && r.data)) {
    if (el) el.innerHTML = `<div class="small" style="opacity:.8;">(reports fetch failed)</div>`;
    show("reportsOut", r);
    return;
  }

  const items = (r.data.items || r.data.reports || r.data || []);
  const arr0 = Array.isArray(items) ? items : [];
  let arr = arr0.slice();

  if (onlyMine) arr = arr.filter((it) => reportBelongsToPlayer(it, pid));

  if (kind && kind !== 'all') {
    arr = arr.filter((it) => {
      const rid = String(it.battle_id || it.id || it.report_id || "");
      const schema = String(it.schema || "");
      const isBattle = rid.startsWith("battle_") || schema.includes("battle_report");
      const isExp = rid.startsWith("expedition_") || schema.includes("expedition_report");
      if (kind === 'battles') return isBattle && !isExp;
      if (kind === 'expeditions') return isExp;
      return true;
    });
  }

  if (search) {
    arr = arr.filter((it) => String(it.battle_id || it.id || it.report_id || '').toLowerCase().includes(search));
  }

  // Signature caching: avoid flicker/noise if nothing changed (and preserve scroll).
  const sig = arr.slice(0, 25).map((it) => String(it.battle_id || it.id || it.report_id || '')).join("|");
  const filtSig = `${onlyMine ? "1" : "0"}|${kind}|${search}`;
  if (window.__reportsSig === sig && window.__reportsFiltSig === filtSig) {
    show("reportsOut", {status: r.status, count: arr.length, cached: true});
    return;
  }
  window.__reportsSig = sig;
  window.__reportsFiltSig = filtSig;

  window.__lastReportsArr = arr;

  if (!arr.length) {
    if (el) el.innerHTML = "<i>No reports yet.</i>";
    show("reportsOut", {status: r.status, count: 0});
    return;
  }

  if (el) el.innerHTML = "";

  const ul = document.createElement("div");
  ul.style.display = "flex";
  ul.style.flexDirection = "column";
  ul.style.gap = "6px";

  arr.slice(0, 25).forEach((it) => {
    const rid = String(it.battle_id || it.id || it.report_id || "");
    const tick = (it.tick_resolved ?? it.tick ?? it.tick_at ?? "");
    const schema = String(it.schema || "");

    const isExp = rid.startsWith("expedition_") || schema.includes("expedition_report");
    const isThreat = schema.includes("threat_report_v1") || rid.startsWith("threat_") || rid.startsWith("threat_patrol_");
    const icon = isThreat ? "⚠️" : (isExp ? "🧭" : "⚔️");

    const replayRef = it.replay_ref || (it.report && it.report.replay_ref) || null;
    const replayPath = (replayRef && replayRef.path) ? String(replayRef.path) : "";
    const replaySha = (replayRef && replayRef.sha256) ? String(replayRef.sha256) : "";

    const card = document.createElement("div");
    card.style.cursor = "pointer";
    card.style.padding = "8px 10px";
    card.style.borderRadius = "10px";
    card.style.border = "1px solid rgba(255,255,255,.12)";
    card.style.background = "rgba(255,255,255,.03)";
    card.onmouseenter = () => { card.style.background = "rgba(255,255,255,.06)"; };
    card.onmouseleave = () => { card.style.background = "rgba(255,255,255,.03)"; };

    const header = document.createElement("div");
    header.className = "row";
    header.style.alignItems = "baseline";
    header.style.gap = "10px";

    const left = document.createElement("div");
    left.style.flex = "1";
    left.innerHTML =
      `<b>${escapeHtml(icon)} ${escapeHtml(rid)}</b> ` +
      `<span class="small" style="opacity:.75; margin-left:6px;">t${escapeHtml(String(tick))}</span>`;

    const actions = document.createElement("div");
    actions.className = "row";
    actions.style.gap = "6px";

    const btnReplay = document.createElement("button");
    btnReplay.textContent = "Replay";
    btnReplay.disabled = !replayPath;
    btnReplay.onclick = (ev) => {
      ev.stopPropagation();
      if (replayPath) {
        selectReplay(rid, replayPath, replaySha);
        loadReplay();
      }
    };

    const btnCopy = document.createElement("button");
    btnCopy.textContent = "Copy";
    btnCopy.onclick = (ev) => {
      ev.stopPropagation();
      copyShareCode(rid, replaySha);
    };

    actions.appendChild(btnReplay);
    actions.appendChild(btnCopy);

    header.appendChild(left);
    header.appendChild(actions);

    const summary = document.createElement("div");
    summary.className = "small";
    summary.style.marginTop = "4px";
    summary.style.opacity = ".9";
    summary.textContent = summarizeReportForHumans(it);

    card.appendChild(header);
    card.appendChild(summary);

    card.onclick = async () => {
      await openReportById(rid);
      if (replayPath) {
        selectReplay(rid, replayPath, replaySha);
        await loadReplay();
      }
      // Keep UX predictable: moving from Reports list to details does not auto-switch tabs.
    };

    ul.appendChild(card);
  });

  if (el) el.appendChild(ul);

  show("reportsOut", {status: r.status, count: arr.length});
}


function summarizeInboxReport(payload){
  // Small formatter for Inbox list, using only data already present in activity payload.
  if(!payload) return '';
  const out=payload.outcome||payload.result||{};
  if(out && typeof out === 'object'){
    const winner=out.winner||'';
    if(winner) return `winner:${winner}`;
    const loot=out.loot||{};
    if(loot && typeof loot === 'object'){
      const ks=Object.keys(loot);
      if(ks.length){
        return `loot ${ks.slice(0,2).map(k=>k+':'+loot[k]).join(' ')}`;
      }
    }
  }
  const k=payload.kind||payload.type||payload.event||'';
  return k?String(k):'';
}

function summarizeReportForHumans(it) {
  // Pure formatting helper (no network / no time).
  if (!it) return "(empty)";
  const rid = String(it.battle_id || it.id || it.report_id || "");
  const schema = String(it.schema || "");
  const isExp = rid.startsWith("expedition_") || schema.includes("expedition_report");

  if (isExp) {
    const out = (it.payload && it.payload.outcome) ? it.payload.outcome : (it.outcome || (it.result && it.result.outcome) || {});
    const otype = String(out.type || out.kind || "expedition");
    const loot = out.loot || (out.rewards && out.rewards.loot) || {};
    const lootStr = (loot && typeof loot === "object")
      ? Object.keys(loot).slice(0, 4).map(k => `${k}:${loot[k]}`).join(" ")
      : "";
    const fat = (out.fatigue || out.fatigue_add || "");
    const lossPct = (out.loss_pct || "");
    const parts = [];
    parts.push(otype);
    if (lootStr) parts.push(`loot ${lootStr}`);
    if (fat !== "") parts.push(`fat+${fat}`);
    if (lossPct !== "") parts.push(`loss% ${lossPct}`);
    return parts.join(" • ");
  }

  // Battle-ish summary
  const winner = (it.outcome && it.outcome.winner) ? it.outcome.winner : (it.winner || "");
  const why = (it.why || (it.outcome && it.outcome.why) || {});
  const atkT = (why.attack_total ?? it.attack_total ?? (it.outcome && it.outcome.attack_total) ?? "");
  const defT = (why.defense_total ?? it.defense_total ?? (it.outcome && it.outcome.defense_total) ?? "");
  const wallB = (why.defense_bonus_from_wall ?? it.wall_bonus ?? "");
  const losses = (it.losses || (it.outcome && it.outcome.losses) || {});
  const aL = losses.attacker || {};
  const dL = losses.defender || {};
  const lossStr = `loss A[m:${aL.militia ?? 0},a:${aL.archer ?? 0}] D[m:${dL.militia ?? 0},a:${dL.archer ?? 0}]`;
  const totalsStr = (atkT !== "" && defT !== "") ? `totals ${atkT} vs ${defT}` : "";
  const wallStr = (wallB !== "" && Number(wallB) > 0) ? `wall+${wallB}` : "";
  const parts = [];
  if (winner) parts.push(`winner:${winner}`);
  parts.push(lossStr);
  if (totalsStr) parts.push(totalsStr);
  if (wallStr) parts.push(wallStr);
  return parts.join(" • ");
}


function reportBelongsToPlayer(it, pid) {
  if (!it || !pid) return true;
  const cand = [];
  // common top-level keys
  ["player_id","attacker_id","defender_id","owner_id"].forEach((k) => { if (it[k]) cand.push(String(it[k])); });
  try {
    const ri = it.result && it.result.inputs ? it.result.inputs : (it.inputs || null);
    if (ri) {
      ["attacker_id","defender_id","from_owner","to_owner"].forEach((k) => { if (ri[k]) cand.push(String(ri[k])); });
    }
  } catch {}
  return cand.includes(String(pid));
}

function showReportDetail(idx) {
  const arr = window.__lastReportsArr || [];
  const it = (idx >= 0 && idx < arr.length) ? arr[idx] : null;
  if (!it) { show("reportsOut", {error: "missing report detail"}); return; }
  show("reportsOut", it);
}

function replayFromLoadedReport() {
  // Reads the last report JSON from reportsOut and tries to load its replay_ref.
  // Deterministic: purely derived from already-fetched report JSON.
  const box = window.__AURION_$('reportsOut');
  const raw = box ? (box.textContent || '') : '';
  if (!raw.trim()) { show('reportsOut', {error:'no report loaded'}); return; }
  let rep = null;
  try { rep = JSON.parse(raw); } catch (e) { show('reportsOut', {error:'reportsOut_not_json'}); return; }
  const rr = (rep && (rep.replay_ref || (rep.report && rep.report.replay_ref))) ? (rep.replay_ref || rep.report.replay_ref) : null;
  if (!(rr && rr.path)) { show('reportsOut', {error:'report_has_no_replay_ref'}); return; }
  window.__AURION_$('replayId').value = String(rr.path);
  window.__lastReplaySha = String(rr.sha256 || '');
  loadReplay();
}


function selectReplay(battleId, replayPath, replaySha) {
  const v = replayPath || battleId;
  window.__AURION_$("replayId").value = v;
  window.__lastReplayPath = v;
  window.__lastReplaySha = replaySha || "";
}


function copyReplayLink() {
  const path = (window.__lastReplayPath || window.__AURION_$("replayId").value || "").trim();
  const sha = (window.__lastReplaySha || "").trim();
  const s = sha ? `${path}  sha256:${sha}` : path;
  if (!s) return;
  try {
    navigator.clipboard.writeText(s);
    show("replayOut", {ok: true, copied: s});
  } catch (e) {
    show("replayOut", {ok: true, copied: s, note: "clipboard unavailable"});
  }
}
async function loadReplay() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const rid = (window.__AURION_$("replayId").value || "").trim();
  if (!rid) {
    show("replayOut", {error: "Enter replay id/path first."});
    return;
  }

  // v468: UI-friendly replay story endpoint.
  // If user provides a bare replay id (no slash), prefer /api/game/replay/<id>
  // which returns replay_view_v1 (frames + summary).
  // Back-compat: if user provides a path, keep using /api/game/replay?path=...
  const raw = String(rid || "").trim();
  const isBareId = raw && !raw.includes("/") && !raw.includes("\\") && raw.indexOf("..") < 0;
  const url = isBareId
    ? (hasInit
        ? `/api/game/replay/${encodeURIComponent(raw)}`
        : `/api/game/replay/${encodeURIComponent(raw)}?player_id=${encodeURIComponent(pid)}`)
    : (() => {
        let replayPath = raw;
        if (!replayPath.includes("/")) replayPath = `replays/${replayPath}.json`;
        return hasInit
          ? `/api/game/replay?path=${encodeURIComponent(replayPath)}`
          : `/api/game/replay?player_id=${encodeURIComponent(pid)}&path=${encodeURIComponent(replayPath)}`;
      })();

  const r = await apiGet(url);
  show("replayOut", r);
  
  // KROK 23: Hook "replay opened" for quest panel
  try {
    if (r && r.status === 200) {
      window.__questReplayOpened = true;
    }
  } catch(e) {}
  
  if (r && r.status === 200) {
    window.__lastReplay = r.data;
    window.__lastReplayActualSha = (r.data && r.data.sha256) ? String(r.data.sha256) : "";
    window.__replayStepIdx = 0;
    renderReplayViewer();
  } else {
    window.__lastReplay = null;
    window.__lastReplayActualSha = "";
    renderReplayViewer();
  }
}


function _normalizeReportId(x) {
  let s = String(x || "").trim();
  if (!s) return "";
  if (s.startsWith("reports/")) s = s.slice("reports/".length);
  if (s.endsWith(".json")) s = s.slice(0, -5);
  return s;
}

function _normalizeReplayPath(x, fallbackId) {
  let s = String(x || "").trim();
  if (!s && fallbackId) s = String(fallbackId);
  if (!s) return "";
  if (!s.includes("/")) return `replays/${s}.json`;
  return s;
}

async function openReportById(reportId) {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const rid = _normalizeReportId(reportId);
  if (!rid) return;

  const url = hasInit
    ? `/api/game/reports/${encodeURIComponent(rid)}`
    : `/api/game/reports/${encodeURIComponent(rid)}?player_id=${encodeURIComponent(pid)}`;

  const r = await apiGet(url);
  show("reportsOut", r);

  // KROK 23: Hook "report opened" for quest panel
  try {
    if (r && r.status === 200) {
      window.__questReportOpened = true;
      window.__questLastReportId = String(rid || "");
    }
  } catch(e) {}

  try {
    if (r && r.status === 200 && r.data) {
      const rep = r.data;
      const rr = rep.replay_ref || (rep.report && rep.report.replay_ref) || null;
      if (rr && rr.path) {
        window.__AURION_$("replayId").value = String(rr.path);
        window.__lastReplaySha = String(rr.sha256 || "");
        // UX: when a report includes replay_ref, load it immediately
        await loadReplay();
      }
    }
  } catch (e) {}
}

async function openExpeditionFromEvent(e) {
  if (!e) return;
  const p = e.payload || e.detail || {};
  const repId = _normalizeReportId(p.report_id || p.report || "");
  const rpath = _normalizeReplayPath(p.replay_path || (p.replay_ref && p.replay_ref.path) || "", repId);
  if (repId) await openReportById(repId);
  if (rpath) {
    window.__AURION_$("replayId").value = rpath;
    window.__lastReplaySha = String((p.replay_sha256 || "") || "");
    await loadReplay();
  }
}

// KROK 56: Legacy expedition instant removed - now delegated to ui_expedition.js module
async function runFastExpeditionInstant() {
  return runFastExpedition();
}

function copyShareCode(reportId, sha256) {
  const rid = String(reportId || "").trim();
  const sha = String(sha256 || window.__lastReplaySha || "").trim();
  const s = sha ? `${rid}|${sha}` : `${rid}`;
  if (!navigator.clipboard) {
    show("reportsOut", {share: s});
    return;
  }
  navigator.clipboard.writeText(s).then(
    () => show("reportsOut", {copied: true, share: s}),
    () => show("reportsOut", {copied: false, share: s})
  );
}




function copyReportJson() {
  const box = window.__AURION_$("reportsOut");
  const txt = box ? (box.textContent || "") : "";
  if (!txt.trim()) { show("reportsOut", {error:"no report loaded"}); return; }
  copyToClipboard(txt);
  show("reportsOut", {copied:true, what:"report_json"});
}

function copyCommandTemplate() {
  const pid = playerId();
  const tpl = {
    player_id: pid,
    client_request_id: "CHANGE_ME",
    type: "BUILD",
    payload: { village_id: "CHANGE_ME", building: "farm" }
  };
  const s = JSON.stringify(tpl, null, 2);
  copyToClipboard(s);
  show("reportsOut", {copied:true, what:"command_template"});
}

function renderReplayViewer() {
  // v195: ensure replay controls reflect persisted preferences (UI-only)
  try {
    if (Number(window.__replaySpeed || 0) !== 1 && Number(window.__replaySpeed || 0) !== 2) {
      window.__replaySpeed = _replayGetSpeedPref();
    }
    const sp = window.__AURION_$ ? window.__AURION_$('replaySpeedBtn') : document.getElementById('replaySpeedBtn');
    if (sp) sp.textContent = `Speed: ${(Number(window.__replaySpeed || 0) === 2) ? 2 : 1}x`;
    const pb = window.__AURION_$ ? window.__AURION_$('replayPlayBtn') : document.getElementById('replayPlayBtn');
    if (pb) pb.textContent = window.__replayIsPlaying ? 'Pause' : 'Play';
  } catch (e) {}
  const info = window.__AURION_$("replayStepInfo");
  const stepsBox = window.__AURION_$("replaySteps");
  const rep = window.__lastReplay;
  
  // KROK 82: Render replay highlights if available
  if (rep && typeof window.__ui_reports_renderHighlights === 'function') {
    const highlightsHtml = window.__ui_reports_renderHighlights(rep);
    if (highlightsHtml && stepsBox) {
      // Insert highlights at the beginning of replay steps
      const existingHtml = stepsBox.innerHTML || "";
      stepsBox.innerHTML = highlightsHtml + existingHtml;
    }
  }
const shaBox = window.__AURION_$("replayShaBadge");
const expected = String(window.__lastReplaySha || "").trim();
const actual = String(window.__lastReplayActualSha || "").trim();
if (shaBox) {
  if (!actual) {
    shaBox.textContent = "sha: (n/a)";
  } else if (!expected) {
    shaBox.textContent = `sha: ${actual.slice(0, 12)}…`;
  } else if (actual === expected) {
    shaBox.textContent = `sha: OK ${actual.slice(0, 12)}…`;
  } else {
    shaBox.textContent = `sha: FAIL exp ${expected.slice(0, 8)}… got ${actual.slice(0, 8)}…`;
  }
}
  const idx = Number(window.__replayStepIdx || 0);
  if (!info || !stepsBox) return;

  // v468: Replay View v1 (frames + summary) viewer.
  // This is the UI-facing "battle story" form returned by /api/game/replay/<id>.
  if (rep && typeof rep === 'object' && String(rep.schema || '') === 'replay_view_v1' && Array.isArray(rep.frames)) {
    const frames = rep.frames;
    const n = frames.length;
    const cur = Math.max(0, Math.min(n > 0 ? n - 1 : 0, idx));
    window.__replayStepIdx = cur;
    const summary = (rep.summary && typeof rep.summary === 'object') ? rep.summary : {};
    const winner = String(rep.winner || summary.winner || '').trim();
    const tick0 = (summary.tick_start != null) ? summary.tick_start : (n > 0 ? (frames[0] || {}).tick : null);
    const tick1 = (summary.tick_end != null) ? summary.tick_end : (n > 0 ? (frames[n - 1] || {}).tick : null);
    info.textContent = `replay • frames:${n} • tick:${tick0 ?? '?'}→${tick1 ?? '?'}${winner ? ' • winner:' + winner : ''}`;

    const parts = [];
    // Summary block
    const losses = (summary.losses && typeof summary.losses === 'object') ? summary.losses : {};
    const loot = (summary.loot && typeof summary.loot === 'object') ? summary.loot : {};
    parts.push('<div class="small" style="display:grid; gap:6px;">');
    const winnerHtml = winner ? ` • winner <code>${escapeHtml(winner)}</code>` : '';
    parts.push(`<div><b>Summary</b>${winnerHtml}</div>`);
    if (summary.attacker_tactic_used || summary.defender_tactic_used) {
      const at = String(summary.attacker_tactic_used || '').trim();
      const dt = String(summary.defender_tactic_used || '').trim();
      parts.push(`<div>tactics: attacker <code>${escapeHtml(at)}</code> • defender <code>${escapeHtml(dt)}</code></div>`);
    }
    const lootKeys = Object.keys(loot).sort();
    const lossKeys = Object.keys(losses).sort();
    if (lootKeys.length) {
      const s = lootKeys.map(k => `${escapeHtml(k)}:${escapeHtml(String(loot[k] || 0))}`).join(' ');
      parts.push(`<div>loot: ${s}</div>`);
    }
    if (lossKeys.length) {
      const s = lossKeys.map(k => `${escapeHtml(k)}:${escapeHtml(String(losses[k] || 0))}`).join(' ');
      parts.push(`<div>losses: ${s}</div>`);
    }
    parts.push('</div>');

    // Timeline slider
    if (n > 0) {
      const sliderId = 'replayFrameSlider_v1';
      parts.push('<div style="margin-top:8px;">');
      parts.push(`<div class="small" style="display:flex; justify-content:space-between; gap:8px; align-items:center;">`
        + `<div><b>Timeline</b> • frame ${cur + 1}/${n}</div>`
        + `<div style="opacity:.75">tick ${(frames[cur] || {}).tick ?? '?'}</div>`
        + `</div>`);
      parts.push(`<input id="${sliderId}" type="range" min="0" max="${Math.max(0, n - 1)}" value="${cur}" style="width:100%" />`);
      parts.push('</div>');

      // Current frame details
      const fr = frames[cur] || {};
      const changes = Array.isArray(fr.changes) ? fr.changes : [];
      const lines = Array.isArray(fr.lines) ? fr.lines : [];
      parts.push('<div style="margin-top:8px; display:grid; gap:6px;">');
      parts.push(`<div><b>Frame</b> • tick <code>${escapeHtml(String(fr.tick ?? ''))}</code> • phase <code>${escapeHtml(String(fr.phase ?? ''))}</code></div>`);
      if (changes.length) {
        const ch = changes.slice(0, 12).map(x => `<div class="small" style="opacity:.9">• ${escapeHtml(String(x))}</div>`).join('');
        parts.push(`<div><b>Highlights</b>${ch}</div>`);
      }
      if (lines.length) {
        const ln = lines.slice(0, 40).map(x => `<div class="small">${escapeHtml(String(x))}</div>`).join('');
        parts.push(`<div><b>Log</b><div style="margin-top:4px; padding:6px; border:1px solid #3333; border-radius:8px; max-height:240px; overflow:auto;">${ln}</div></div>`);
      }
      parts.push('</div>');
    }

    stepsBox.innerHTML = parts.join('');

    // Attach slider handler (idempotent per render).
    try {
      const sl = document.getElementById('replayFrameSlider_v1');
      if (sl) {
        sl.oninput = (ev) => {
          const v = Number((ev && ev.target && ev.target.value) || 0);
          window.__replayStepIdx = Number.isFinite(v) ? v : 0;
          renderReplayViewer();
        };
      }
    } catch (e) {}
    return;
  }


  // Battle Replay v1 (phases/events) viewer (MAX BATTLE)
  if (rep && typeof rep === "object" && Array.isArray(rep.phases) && !Array.isArray(rep.steps)) {
    info.textContent = `battle • tick:${rep.tick ?? "?"} • phases:${rep.phases.length} • id:${rep.battle_id ?? ""}`;
    
    // KROK 82: Render replay highlights
    if (typeof window.__ui_reports_renderHighlights === 'function') {
      const highlightsHtml = window.__ui_reports_renderHighlights(rep);
      if (highlightsHtml) {
        const highlightsDiv = document.createElement("div");
        highlightsDiv.innerHTML = highlightsHtml;
        stepsBox.appendChild(highlightsDiv);
      }
    }
    
    // Build a simple event filter UI
    const allTypes = new Set();
    for (const ph of rep.phases) {
      const evs = (ph && typeof ph === "object" && Array.isArray(ph.events)) ? ph.events : [];
      for (const ev of evs) {
        if (ev && typeof ev === "object" && ev.type) allTypes.add(String(ev.type));
      }
    }
    const types = Array.from(allTypes).sort();
    window.__battleReplayFilter = window.__battleReplayFilter || {};
    const filt = window.__battleReplayFilter;
    // default: show everything
    if (!filt.__init) {
      for (const t of types) filt[t] = true;
      filt.__init = true;
    }

    const wrap = document.createElement("div");
    wrap.style.display = "grid";
    wrap.style.gap = "8px";

    // Header summary
    const hdr = document.createElement("div");
    hdr.className = "small";
    const atkT = (rep.attacker && rep.attacker.tactic) ? String(rep.attacker.tactic) : "";
    const defT = (rep.defender && rep.defender.tactic) ? String(rep.defender.tactic) : "";
    // Pre-battle plan (formation/loadout) is optional: gameplay can ignore, replay should show it.
    let formationTxt = "";
    try {
      const bl = rep.battle_loadout && typeof rep.battle_loadout === 'object' ? rep.battle_loadout : null;
      const fm = bl && bl.formation && typeof bl.formation === 'object' ? bl.formation : null;
      if (fm) {
        const p = String(fm.preset || "").trim();
        const s = String(fm.spacing || "").trim();
        const parts = [];
        if (p) parts.push(p);
        if (s) parts.push('spacing ' + s);
        if (parts.length) formationTxt = ` • formation <code>${escapeHtml(parts.join(' '))}</code>`;
      }
    } catch (e) {}
    hdr.innerHTML =
      `<b>Battle</b> • attacker tactic <code>${escapeHtml(atkT)}</code> • defender tactic <code>${escapeHtml(defT)}</code>` +
      formationTxt +
      (rep.outcome ? ` • winner <code>${escapeHtml(String(rep.outcome.winner || ""))}</code>` : "");
    wrap.appendChild(hdr);

    // Siege effects (deterministic explanation) if present in replay.
    try {
      const se = rep.siege_effects;
      if (se && typeof se === "object") {
        const sb = document.createElement("div");
        sb.className = "small";
        const tools = (se.tools && typeof se.tools === "object") ? se.tools : {};
        const parts = [];
        const rb = tools.rams != null ? Number(tools.rams || 0) : 0;
        if (rb > 0) parts.push(`rams=${rb}`);
        if (tools.ladders === true) parts.push("ladders");
        if (tools.towers === true) parts.push("towers");
        const wbRaw = (se.wall_bonus_raw != null) ? Number(se.wall_bonus_raw || 0) : null;
        const wbEff = (se.wall_bonus_effective != null) ? Number(se.wall_bonus_effective || 0) : null;
        const wbRed = (se.wall_bonus_reduction != null) ? Number(se.wall_bonus_reduction || 0) : null;
        const atkPow = (se.atk_power_bp != null) ? Number(se.atk_power_bp || 0) : null;
        const atkDef = (se.atk_def_bp != null) ? Number(se.atk_def_bp || 0) : null;
        const expl = [];
        if (parts.length) expl.push(`tools: ${parts.join(", ")}`);
        if (wbRaw != null && wbEff != null && wbRed != null) expl.push(`wall_bonus: raw ${wbRaw} - red ${wbRed} = ${wbEff}`);
        if (atkPow != null && atkPow !== 0) expl.push(`atk_power +${atkPow}bp`);
        if (atkDef != null && atkDef !== 0) expl.push(`atk_def +${atkDef}bp`);
        if (expl.length) {
          sb.innerHTML = `<b>Siege effects</b>: ${escapeHtml(expl.join(" • "))}`;
          wrap.appendChild(sb);
        }
      }
    } catch (e) {}

    // Why this outcome (Top 3 decisive factors; deterministic scoring; replay-first).
    try {
      const out = rep.outcome && typeof rep.outcome === 'object' ? rep.outcome : null;
      if (out && out.winner) {
        const facts = [];
        const winner = String(out.winner || '').trim();
        if (winner) facts.push({score: 999, text: `Winner: ${winner}`});
        // Siege effects
        const se = rep.siege_effects && typeof rep.siege_effects === 'object' ? rep.siege_effects : null;
        if (se) {
          const wbRed = Number(se.wall_bonus_reduction || 0) || 0;
          const wbRaw = Number(se.wall_bonus_raw || 0) || 0;
          const atkPow = Number(se.atk_power_bp || 0) || 0;
          const atkDef = Number(se.atk_def_bp || 0) || 0;
          if (wbRed > 0) facts.push({score: 300 + Math.min(200, wbRed), text: `Wall reduced: ${wbRed} (raw ${wbRaw})`});
          if (atkPow !== 0) facts.push({score: 200 + Math.min(150, Math.abs(atkPow)), text: `Attacker power: +${atkPow}bp`});
          if (atkDef !== 0) facts.push({score: 180 + Math.min(150, Math.abs(atkDef)), text: `Attacker defense: +${atkDef}bp`});
          const tools = se.tools && typeof se.tools === 'object' ? se.tools : null;
          if (tools) {
            const parts = [];
            const rams = Number(tools.rams || 0) || 0;
            if (rams > 0) parts.push(`rams=${rams}`);
            if (tools.ladders === true) parts.push('ladders');
            if (tools.towers === true) parts.push('towers');
            if (parts.length) facts.push({score: 140, text: `Siege tools: ${parts.join(', ')}`});
          }
        }
        // Tactics
        const atkT2 = (rep.attacker && rep.attacker.tactic) ? String(rep.attacker.tactic) : '';
        const defT2 = (rep.defender && rep.defender.tactic) ? String(rep.defender.tactic) : '';
        if (atkT2) facts.push({score: 120, text: `Attacker tactic: ${atkT2}`});
        if (defT2) facts.push({score: 110, text: `Defender tactic: ${defT2}`});

        // Spell events (deterministic). Prefer casted spell, otherwise show block reason.
        try {
          const phases = Array.isArray(rep.phases) ? rep.phases : [];
          let spellInfo = null;
          for (const ph of phases) {
            const evs = ph && Array.isArray(ph.events) ? ph.events : [];
            for (const ev of evs) {
              const t = ev && ev.type ? String(ev.type) : '';
              if (!t) continue;
              if (t === 'spell_cast' || t === 'spell_cooldown' || t === 'spell_skipped_no_item') {
                const sp = ev.spell ? String(ev.spell) : '';
                if (!sp) continue;
                if (t === 'spell_cast') {
                  const eff = (ev.effect && typeof ev.effect === 'object') ? ev.effect : null;
                  spellInfo = {kind: 'cast', spell: sp, effect: eff};
                  break;
                }
                if (!spellInfo) {
                  if (t === 'spell_cooldown') spellInfo = {kind: 'cooldown', spell: sp};
                  if (t === 'spell_skipped_no_item') spellInfo = {kind: 'no_item', spell: sp, required_item: ev.required_item ? String(ev.required_item) : ''};
                }
              }
            }
            if (spellInfo && spellInfo.kind === 'cast') break;
          }
          if (spellInfo) {
            if (spellInfo.kind === 'cast') {
              let extra = '';
              try {
                const eff = spellInfo.effect && typeof spellInfo.effect === 'object' ? spellInfo.effect : null;
                if (eff && eff.type) {
                  const et = String(eff.type);
                  if (et === 'drain_resource') {
                    const res = eff.resource ? String(eff.resource) : '';
                    const amt = (eff.amount !== undefined && eff.amount !== null) ? String(eff.amount) : '';
                    extra = res ? ` (${et} ${res}${amt ? ' ' + amt : ''})` : ` (${et})`;
                  } else if (et === 'morale_boost') {
                    const amt = (eff.amount !== undefined && eff.amount !== null) ? String(eff.amount) : '';
                    extra = amt ? ` (${et} ${amt})` : ` (${et})`;
                  } else {
                    extra = ` (${et})`;
                  }
                }
              } catch (e) {}
              facts.push({score: 160, text: `Spell cast: ${spellInfo.spell}${extra}`});
            }
            if (spellInfo.kind === 'cooldown') facts.push({score: 70, text: `Spell blocked (cooldown): ${spellInfo.spell}`});
            if (spellInfo.kind === 'no_item') {
              const ri = spellInfo.required_item ? ` need ${spellInfo.required_item}` : '';
              facts.push({score: 60, text: `Spell blocked (missing item): ${spellInfo.spell}${ri}`});
            }
          }
        } catch (e) {}
        // Formation
        try {
          const bl = rep.battle_loadout && typeof rep.battle_loadout === 'object' ? rep.battle_loadout : null;
          const fm = bl && bl.formation && typeof bl.formation === 'object' ? bl.formation : null;
          if (fm && fm.preset) {
            const sp = fm.spacing ? ` spacing ${fm.spacing}` : '';
            facts.push({score: 90, text: `Formation: ${String(fm.preset)}${sp}`});
          }
        } catch (e) {}

        // Sort deterministically: score desc, then text asc
        facts.sort((a, b) => {
          const da = Number(a.score||0), db = Number(b.score||0);
          if (db !== da) return db - da;
          const ta = String(a.text||''), tb = String(b.text||'');
          if (ta < tb) return -1;
          if (ta > tb) return 1;
          return 0;
        });
        const top = facts.slice(0, 3).map(x => String(x.text||''));
        if (top.length) {
          const wb = document.createElement('div');
          wb.className = 'small';
          wb.innerHTML = `<b>Top factors</b>: ${escapeHtml(top.join(' • '))}`;
          wrap.appendChild(wb);
        }
      }
    } catch (e) {}

    // Next steps (player-facing loop glue; no logs). Avoid inline onclick.
    try {
      const bar = document.createElement('div');
      bar.className = 'small';
      bar.style.marginTop = '8px';
      bar.style.display = 'flex';
      bar.style.gap = '6px';
      bar.style.flexWrap = 'wrap';
      bar.innerHTML = `
        <button data-ui-core-action="goto" data-ui-core-target="map">Map</button>
        <button data-ui-core-action="goto" data-ui-core-target="go_again">Go again</button>
        <button data-ui-core-action="goto" data-ui-core-target="spell_lab">Spell Lab</button>
        <button data-ui-core-action="goto" data-ui-core-target="armory">Armory</button>
        <button data-ui-core-action="goto" data-ui-core-target="inventory">Inventory</button>
        <button data-ui-core-action="goto" data-ui-core-target="gear">Gear</button>
        <button data-ui-core-action="goto" data-ui-core-target="quests">Quests</button>
      `;
      wrap.appendChild(bar);
    } catch (e) {}

    // Contextual recommendations (from /api/game/state, deterministic). No logs.
    try {
      const st = (window.__ui_lastStatus && typeof window.__ui_lastStatus === 'object') ? window.__ui_lastStatus : null;
      const recs = (st && Array.isArray(st.recommendations)) ? st.recommendations : [];
      if (recs.length) {
        const box = document.createElement('div');
        box.className = 'small';
        box.style.marginTop = '8px';
        const top = recs.slice(0, 3);
        let html = `<b>Recommended</b>`;
        for (let i = 0; i < top.length; i++) {
          const r = top[i];
          if (!r || typeof r !== 'object') continue;
          const label = String(r.label || '');
          const detail = String(r.detail || '');
          const target = String(r.target || '');
          let tgt = 'map';
          if (target === 'spell_lab') tgt = 'spell_lab';
          else if (target === 'armory') tgt = 'armory';
          else if (target === 'inventory') tgt = 'inventory';
          else if (target === 'map_dungeon') tgt = 'map';

          html += `<div style="margin-top:6px;">`;
          html += `<span style="opacity:.9;">• ${escapeHtml(label)}${detail ? ' — ' + escapeHtml(detail) : ''}</span>`;
          html += ` <button data-ui-core-action="goto" data-ui-core-target="${escapeHtml(tgt)}" style="padding:3px 8px; margin-left:6px;">Open</button>`;

          const acts = (r.actions && Array.isArray(r.actions)) ? r.actions : [];
          for (const a of acts.slice(0, 2)) {
            if (!a || typeof a !== 'object') continue;
            const aid = String(a.id || '');
            const alab = String(a.label || aid || 'Action');
            const payload = (a.payload && typeof a.payload === 'object') ? a.payload : {};
            const recipeKey = String(payload.recipe_key || '');
            const bpId = String(payload.blueprint_id || '');
            const qty = String(payload.quantity || '');
            let btn = ' <button data-ui-core-action="recAction" data-rec-action="' + escapeHtml(aid) + '"';
            if (recipeKey) btn += ' data-recipe-key="' + escapeHtml(recipeKey) + '"';
            if (bpId) btn += ' data-blueprint-id="' + escapeHtml(bpId) + '"';
            if (qty) btn += ' data-quantity="' + escapeHtml(qty) + '"';
            btn += ' style="padding:3px 8px; margin-left:6px;">' + escapeHtml(alab) + '</button>';
            html += btn;
          }
          html += `</div>`;
        }
        box.innerHTML = html;
        wrap.appendChild(box);
      }
    } catch (e) {}

    // Filters
    if (types.length) {
      const fbox = document.createElement("div");
      fbox.className = "small";
      fbox.innerHTML = "<b>Filter</b>: ";
      for (const t of types) {
        const id = "bf_" + t.replace(/[^a-zA-Z0-9_]/g, "_");
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.id = id;
        cb.checked = !!filt[t];
        cb.onchange = () => { filt[t] = cb.checked; renderReplayViewer(); };
        const lab = document.createElement("label");
        lab.htmlFor = id;
        lab.style.marginRight = "8px";
        lab.appendChild(document.createTextNode(t));
        fbox.appendChild(cb);
        fbox.appendChild(lab);
      }
      wrap.appendChild(fbox);
    }

    // Phase blocks
    for (const ph of rep.phases) {
      const pid = String((ph && ph.id) || "");
      const card = document.createElement("div");
      card.style.border = "1px solid #ddd";
      card.style.borderRadius = "8px";
      card.style.padding = "8px";

      const title = document.createElement("div");
      title.style.fontWeight = "700";
      title.textContent = `phase: ${pid}`;
      card.appendChild(title);

      const evs = (ph && typeof ph === "object" && Array.isArray(ph.events)) ? ph.events : [];
      const ul2 = document.createElement("ul");
      ul2.style.margin = "6px 0 0 0";
      ul2.style.paddingLeft = "18px";

      for (const ev of evs) {
        if (!ev || typeof ev !== "object") continue;
        const t = String(ev.type || "");
        if (t && filt.__init && filt[t] === false) continue;
        const li = document.createElement("li");
        li.className = "small";
        // compact event rendering
        if (t === "damage") {
          li.textContent = `${t} • ${ev.side} amount=${ev.amount}`;
        } else if (t.startsWith("spell_")) {
          li.textContent = `${t} • ${ev.spell || ""}` + (ev.cooldown_until_tick != null ? ` (until ${ev.cooldown_until_tick})` : "");
        } else if (t === "phase_mods_applied") {
          li.textContent = `${t} • atk dmg=${ev.attacker?.damage_mult} def dmg=${ev.defender?.damage_mult}`;
        } else {
          // fallback safe JSON
          li.textContent = `${t} • ` + JSON.stringify(ev);
        }
        ul2.appendChild(li);
      }
      card.appendChild(ul2);

      // Snapshot after
      const snap = ph.snapshot_after;
      if (snap && typeof snap === "object") {
        const sn = document.createElement("div");
        sn.className = "small";
        sn.style.marginTop = "6px";
        sn.innerHTML =
          `atk morale <code>${escapeHtml(String(snap.attacker_morale ?? ""))}</code> • def morale <code>${escapeHtml(String(snap.defender_morale ?? ""))}</code>`;
        card.appendChild(sn);
      }

      wrap.appendChild(card);
    }

    stepsBox.innerHTML = "";
    stepsBox.appendChild(wrap);
    return;
  }

  if (!rep || !Array.isArray(rep.steps)) {
    info.textContent = "(no replay)";
    stepsBox.innerHTML = "";
    return;
  }

  const steps = rep.steps;
  const safeIdx = Math.max(0, Math.min(idx, steps.length - 1));
  window.__replayStepIdx = safeIdx;
  info.textContent = "step " + (safeIdx + 1) + "/" + steps.length + " • seed:" + (rep.seed || "");

  const ul = document.createElement("ul");
  ul.style.margin = "0";
  ul.style.paddingLeft = "18px";

  steps.forEach((s, i) => {
    const li = document.createElement("li");
    li.style.margin = "2px 0";
    li.style.fontWeight = (i === safeIdx) ? "700" : "400";
    const t = (typeof s.t !== "undefined") ? ("t:" + s.t) : "";
    let label = "";
    if (s && typeof s === "object" && s.step_id) {
      // Expedition style step
      const sid = String(s.step_id || "");
      const cid = String(s.choice_id || "");
      const roll = (s.roll != null) ? String(s.roll) : "?";
      const sv = (s.stat_val != null) ? String(s.stat_val) : "?";
      const dc = (s.dc != null) ? String(s.dc) : "?";
      const ok = (s.success === true) ? "SUCCESS" : (s.success === false ? "FAIL" : "");
      label = `${sid} ▸ ${cid}  (${roll}+${sv} vs ${dc}) ${ok}`.trim();
    } else {
      const act = (s && typeof s === "object") ? (s.action || s.kind || "") : "";
      if (rep && typeof rep === "object" && String(rep.schema || "") === "battle_replay_v1") {
        if (act === "depart") {
          label = `depart • sent ${s.sent_tick ?? "?"} arrive ${s.arrive_tick ?? "?"} (travel ${s.travel_ticks ?? "?"}, dist ${s.distance ?? "?"})`;
        } else if (act === "engage") {
          label = `engage • wall ${s.wall_level ?? "?"} (def_bonus ${s.defense_bonus_from_wall ?? "?"})`;
        } else if (act === "round") {
          label = `round ${s.round ?? "?"} • atk deals ${s.attacker_deals ?? "?"} / def deals ${s.defender_deals ?? "?"} • hp atk ${s.atk_hp_after ?? "?"} def ${s.def_hp_after ?? "?"}`;
        } else if (act === "resolve") {
          label = `resolve • winner ${s.winner ?? "?"} • totals ${s.attack_total ?? "?"} vs ${s.defense_total ?? "?"}`;
        } else {
          label = act;
        }
      } else {
        label = act;
      }
    }
    li.textContent = (t + " " + label).trim();
    ul.appendChild(li);
  });

  stepsBox.innerHTML = "";
  stepsBox.appendChild(ul);

  // Outcome summary (battle or expedition)
  if (rep && typeof rep === "object" && String(rep.schema || "") === "battle_replay_v1") {
    // P35: human-readable battle timeline summary.
    const resolve = [...steps].reverse().find(x => x && typeof x === "object" && String(x.action||"") === "resolve") || null;
    if (resolve) {
      // P54: show tactic effect in human terms (milli multipliers).
      let tacticLine = "";
      try {
        const t = (rep.inputs && rep.inputs.tactic) ? String(rep.inputs.tactic) : "";
        const m = (rep.inputs && rep.inputs.tactic_multipliers) ? rep.inputs.tactic_multipliers : null;
        if (t && m && typeof m === "object") {
          const a = Number(m.tactic_attack_mult_milli || 1000);
          const d = Number(m.tactic_defense_mult_milli || 1000);
          const l = Number(m.tactic_loot_mult_milli || 1000);
          const pct = (x) => {
            const v = Math.round((x - 1000) / 10); // milli -> %
            if (v === 0) return "0%";
            return (v > 0 ? "+" : "") + String(v) + "%";
          };
          tacticLine = `Tactic: <code>${escapeHtml(t)}</code> (atk ${escapeHtml(pct(a))}, def ${escapeHtml(pct(d))}, loot ${escapeHtml(pct(l))})`;
        }
      } catch(e) { tacticLine = ""; }
      const losses = resolve.losses || {};
      const loot = resolve.loot || {};
      const lootStr = (loot && typeof loot === "object") ? Object.entries(loot).map(([k,v])=>`${k}:${v}`).join(", ") : String(loot||"");
      const reasonPart = resolve.reason ? (' • (' + escapeHtml(String(resolve.reason)) + ')') : "";
      const div = document.createElement("div");
      div.style.marginTop = "6px";
      div.innerHTML =
        `<div class="small"><b>Resolve</b>: winner <code>${escapeHtml(String(resolve.winner || ""))}</code>` +
        ` • totals <code>${escapeHtml(String(resolve.attack_total ?? "?"))}</code> vs <code>${escapeHtml(String(resolve.defense_total ?? "?"))}</code>` +
			reasonPart +
        `</div>` +
        `<div class="small">losses attacker <code>${escapeHtml(JSON.stringify(losses.attacker || {}))}</code> • defender <code>${escapeHtml(JSON.stringify(losses.defender || {}))}</code></div>` +
        (tacticLine ? `<div class="small">${tacticLine}</div>` : "") +
        (lootStr ? `<div class="small">loot: <code>${escapeHtml(lootStr)}</code></div>` : "");
      stepsBox.appendChild(div);
      _drawBattleHpGraph(stepsBox, steps);
    }
  } else if (rep && typeof rep === "object" && String(rep.schema || "").startsWith("expedition_")) {
    // Aggregate deltas across steps
    let totalXp = 0;
    let totalFat = 0;
    const loot = {};
    for (const s of steps) {
      const o = (s && typeof s === "object" && s.outcome) ? s.outcome : null;
      if (!o || typeof o !== "object") continue;
      if (o.xp != null) totalXp += parseInt(o.xp, 10) || 0;
      if (o.fatigue_added != null) totalFat += parseInt(o.fatigue_added, 10) || 0;
      const l = o.loot;
      if (l && typeof l === "object") {
        for (const [k, v] of Object.entries(l)) {
          const add = parseInt(v, 10) || 0;
          if (add > 0) loot[k] = (loot[k] || 0) + add;
        }
      }
    }
    const lootStr = Object.keys(loot).length ? Object.entries(loot).map(([k,v])=>`${k}:${v}`).join(", ") : "";
    const div = document.createElement("div");
    div.style.marginTop = "6px";
    const lootPart = lootStr ? (" • loot <code>" + escapeHtml(lootStr) + "</code>") : "";
    div.innerHTML = '<div class="small"><b>Summary</b>: xp <code>' + escapeHtml(String(totalXp)) + '</code> • fatigue <code>' + escapeHtml(String(totalFat)) + '</code>' + lootPart + '</div>';
    stepsBox.appendChild(div);
  } else {
    // Legacy / other replays (best-effort)
    const outcome = (rep.result && rep.result.outcome) ? rep.result.outcome : (rep.result && rep.result.result && rep.result.result.outcome ? rep.result.result.outcome : (rep.result || null));
    if (outcome) {
      const winner = outcome.winner || "";
      const reason = outcome.reason || "";
      const losses = outcome.losses || {};
      const loot = outcome.loot || {};
      const fmtLoss = (side) => {
        const o = losses[side] || {};
        const mil = (o.militia !== undefined) ? o.militia : (o.units && o.units.militia);
        return (mil !== undefined) ? `${side}: militia -${mil}` : `${side}: (n/a)`;
      };
      const lootStr = (loot && typeof loot === "object") ? Object.entries(loot).map(([k,v])=>`${k}:${v}`).join(", ") : String(loot||"");
      const div = document.createElement("div");
      div.style.marginTop = "6px";
      div.innerHTML =
        `<div class="small"><b>Summary</b>: winner <code>${escapeHtml(String(winner))}</code> ${reason ? "( " + escapeHtml(String(reason)) + " )" : ""}</div>` +
        `<div class="small">${escapeHtml(fmtLoss("attacker"))} • ${escapeHtml(fmtLoss("defender"))}</div>` +
        (lootStr ? `<div class="small">loot: <code>${escapeHtml(lootStr)}</code></div>` : "");
      stepsBox.appendChild(div);
    }
  }
}

// One-time event delegation for replay viewer buttons (no inline onclick).
try {
  if (!window.__ui_core_nextStepsBound) {
    window.__ui_core_nextStepsBound = true;
    document.addEventListener('click', (ev) => {
      const t = ev && ev.target ? ev.target : null;
      if (!t || !t.getAttribute) return;
      const act = t.getAttribute('data-ui-core-action');
      if (act !== 'goto' && act !== 'recAction') return;
      const ds = t.dataset || {};
      ev.preventDefault();

      if (act === 'goto') {
        const target = String(t.getAttribute('data-ui-core-target') || '').trim();
        if (!target) return;
        // Map-first core loop. Best-effort navigation.
        if (target === 'map') {
          try { if (typeof window.travianTab === 'function') window.travianTab('map'); } catch (e) {}
          return;
        }
        if (target === 'go_again') {
          try { if (typeof window.travianTab === 'function') window.travianTab('map'); } catch (e) {}
          return;
        }
        if (target === 'spell_lab') {
          try {
            if (typeof window.travianTab === 'function') window.travianTab('village');
            if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('spellLabBox');
          } catch (e) {}
          return;
        }
        if (target === 'armory') {
          try {
            if (typeof window.travianTab === 'function') window.travianTab('village');
            if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('armoryBox');
          } catch (e) {}
          return;
        }
        if (target === 'inventory') {
          try {
            if (typeof window.travianTab === 'function') window.travianTab('village');
            if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('inventoryBox');
          } catch (e) {}
          return;
        }
        if (target === 'gear') {
          try {
            if (typeof window.travianTab === 'function') window.travianTab('more');
            if (typeof window.__ui_map_openMorePanel === 'function') window.__ui_map_openMorePanel('gear');
          } catch (e) {}
          return;
        }
        if (target === 'quests') {
          try {
            if (typeof window.travianTab === 'function') window.travianTab('more');
            if (typeof window.__ui_map_openMorePanel === 'function') window.__ui_map_openMorePanel('quests');
          } catch (e) {}
          return;
        }
        return;
      }

      // Recommendation actions: best-effort preselect the relevant recipe/blueprint,
      // then navigate the player to the right screen. No implicit auto-craft from replay.
      if (act === 'recAction') {
        const ra = String(ds.recAction || ds.recActionId || ds.rec_action || t.getAttribute('data-rec-action') || '').trim();
        const recipeKey = String(ds.recipeKey || ds.recipe_key || t.getAttribute('data-recipe-key') || '').trim();
        const bpId = String(ds.blueprintId || ds.blueprint_id || t.getAttribute('data-blueprint-id') || '').trim();
        const qtyS = String(ds.quantity || t.getAttribute('data-quantity') || '').trim();
        // Navigate
        if (ra === 'combine' || ra === 'open_spell_lab') {
          try {
            if (typeof window.travianTab === 'function') window.travianTab('village');
            if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('spellLabBox');
            const sel = (typeof window.__AURION_$ === 'function') ? window.__AURION_$('spellLabRecipe') : document.getElementById('spellLabRecipe');
            if (sel && recipeKey) sel.value = recipeKey;
            if (typeof window.updateSpellLabRecipe === 'function') window.updateSpellLabRecipe();
          } catch (e) {}
          return;
        }
        if (ra === 'craft' || ra === 'open_armory' || ra === 'equip') {
          try {
            if (typeof window.travianTab === 'function') window.travianTab('village');
            if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('armoryBox');
            const sel = (typeof window.__AURION_$ === 'function') ? window.__AURION_$('armoryBpSel') : document.getElementById('armoryBpSel');
            const qel = (typeof window.__AURION_$ === 'function') ? window.__AURION_$('armoryCraftQty') : document.getElementById('armoryCraftQty');
            if (sel && bpId) sel.value = bpId;
            if (qel && qtyS) qel.value = String(qtyS);
          } catch (e) {}
          return;
        }
        // default rec action: map
        try { if (typeof window.travianTab === 'function') window.travianTab('map'); } catch (e) {}
        return;
      }
      if (target === 'go_again') {
        // Best-effort: send player back to map. If map remembers last target, it can use it.
        try { if (typeof window.travianTab === 'function') window.travianTab('map'); } catch (e) {}
        return;
      }
      if (target === 'spell_lab') {
        try {
          if (typeof window.travianTab === 'function') window.travianTab('village');
          if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('spellLabBox');
        } catch (e) {}
        return;
      }
      if (target === 'armory') {
        try {
          if (typeof window.travianTab === 'function') window.travianTab('village');
          if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('armoryBox');
        } catch (e) {}
        return;
      }
      if (target === 'inventory') {
        try {
          if (typeof window.travianTab === 'function') window.travianTab('village');
          if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('inventoryBox');
        } catch (e) {}
        return;
      }
      if (target === 'gear') {
        try {
          if (typeof window.travianTab === 'function') window.travianTab('more');
          if (typeof window.__ui_map_openMorePanel === 'function') window.__ui_map_openMorePanel('gear');
        } catch (e) {}
        return;
      }
      if (target === 'quests') {
        try {
          if (typeof window.travianTab === 'function') window.travianTab('more');
          if (typeof window.__ui_map_openMorePanel === 'function') window.__ui_map_openMorePanel('quests');
        } catch (e) {}
        return;
      }
    }, {capture: true});
  }
} catch (e) {}


function _drawBattleHpGraph(container, steps) {
  try {
    const rounds = (steps || []).filter(s => s && typeof s === "object" && String(s.action||"") === "round");
    if (!rounds.length) return;
    const ptsA = rounds.map(r => Number(r.atk_hp_after ?? 0));
    const ptsD = rounds.map(r => Number(r.def_hp_after ?? 0));
    const maxV = Math.max(1, ...ptsA, ...ptsD);
    const w = 320, h = 110, pad = 10;
    const cv = document.createElement("canvas");
    cv.width = w; cv.height = h;
    cv.style.marginTop = "8px";
    cv.title = "HP timeline (attacker solid, defender dashed)";
    const ctx = cv.getContext("2d");
    if (!ctx) return;
    // axes
    ctx.beginPath();
    ctx.moveTo(pad, pad);
    ctx.lineTo(pad, h-pad);
    ctx.lineTo(w-pad, h-pad);
    ctx.stroke();

    const nx = rounds.length > 1 ? (w-2*pad)/(rounds.length-1) : 0;

    function y(v){ return (h-pad) - ((v/maxV) * (h-2*pad)); }

    // attacker solid
    ctx.setLineDash([]);
    ctx.beginPath();
    ptsA.forEach((v, i) => {
      const xx = pad + i*nx;
      const yy = y(v);
      if (i === 0) ctx.moveTo(xx, yy); else ctx.lineTo(xx, yy);
    });
    ctx.stroke();

    // defender dashed
    ctx.setLineDash([4,3]);
    ctx.beginPath();
    ptsD.forEach((v, i) => {
      const xx = pad + i*nx;
      const yy = y(v);
      if (i === 0) ctx.moveTo(xx, yy); else ctx.lineTo(xx, yy);
    });
    ctx.stroke();
    ctx.setLineDash([]);

    container.appendChild(cv);
  } catch (e) {}
}

function replayPrev() {
  if (!window.__lastReplay || !Array.isArray(window.__lastReplay.steps)) return;
  window.__replayStepIdx = Math.max(0, Number(window.__replayStepIdx || 0) - 1);
  renderReplayViewer();
}

function replayNext() {
  if (!window.__lastReplay || !Array.isArray(window.__lastReplay.steps)) return;
  const n = window.__lastReplay.steps.length;
  window.__replayStepIdx = Math.min(n - 1, Number(window.__replayStepIdx || 0) + 1);
  renderReplayViewer();
}

// Replay autoplay (UI-only): improves replay ergonomics without touching deterministic truth.
// Belief key: aurion.ui.replay_speed.v1
function _replayGetSpeedPref() {
  let raw = '';
  try { raw = String(localStorage.getItem('aurion.ui.replay_speed.v1') || ''); } catch (e) { raw = ''; }
  if (raw === '2') return 2;
  return 1;
}

function _replaySetSpeedPref(v) {
  const n = (Number(v) === 2) ? '2' : '1';
  try { localStorage.setItem('aurion.ui.replay_speed.v1', n); } catch (e) {}
}

function replaySetSpeed(v) {
  const speed = (Number(v) === 2) ? 2 : 1;
  window.__replaySpeed = speed;
  _replaySetSpeedPref(speed);
  const btn = window.__AURION_$ ? window.__AURION_$('replaySpeedBtn') : document.getElementById('replaySpeedBtn');
  if (btn) btn.textContent = `Speed: ${speed}x`;
  // If playing, restart the timer with the new cadence.
  if (window.__replayIsPlaying) {
    replayStopPlay();
    replayStartPlay();
  }
}

function replayToggleSpeed() {
  const cur = (Number(window.__replaySpeed || 0) === 2) ? 2 : 1;
  replaySetSpeed(cur === 2 ? 1 : 2);
}

function replayStartPlay() {
  if (!window.__lastReplay || !Array.isArray(window.__lastReplay.steps)) return;
  if (window.__replayIsPlaying) return;
  window.__replayIsPlaying = true;
  const btn = window.__AURION_$ ? window.__AURION_$('replayPlayBtn') : document.getElementById('replayPlayBtn');
  if (btn) btn.textContent = 'Pause';

  const speed = (Number(window.__replaySpeed || 0) === 2) ? 2 : 1;
  const ms = speed === 2 ? 240 : 420;
  window.__replayPlayTimer = setInterval(() => {
    try {
      if (!window.__lastReplay || !Array.isArray(window.__lastReplay.steps)) { replayStopPlay(); return; }
      const n = window.__lastReplay.steps.length;
      const idx = Number(window.__replayStepIdx || 0);
      if (idx >= n - 1) { replayStopPlay(); return; }
      window.__replayStepIdx = Math.min(n - 1, idx + 1);
      renderReplayViewer();
    } catch (e) {
      replayStopPlay();
    }
  }, ms);
}

function replayStopPlay() {
  window.__replayIsPlaying = false;
  const t = window.__replayPlayTimer;
  window.__replayPlayTimer = null;
  if (t) { try { clearInterval(t); } catch (e) {} }
  const btn = window.__AURION_$ ? window.__AURION_$('replayPlayBtn') : document.getElementById('replayPlayBtn');
  if (btn) btn.textContent = 'Play';
}

function replayTogglePlay() {
  if (window.__replayIsPlaying) replayStopPlay(); else replayStartPlay();
}

async function _refreshModule(name, cardId, fn, minIntervalMs){
  const key = String(name || '').trim() || 'module';
  const rec = UI_STATE.modules[key] || {loading:false,last:0};
  UI_STATE.modules[key] = rec;
  const now = _nowTs();
  const minMs = Math.max(0, Number(minIntervalMs || 1500));
  if (rec.loading) return null;
  if (rec.last && (now - rec.last) < minMs) return null;
  rec.loading = true;
  _panelLoading(cardId, true);
  try {
    const r = await fn();
    rec.last = _nowTs();
    _panelUpdated(cardId);
    return r;
  } finally {
    rec.loading = false;
    _panelLoading(cardId, false);
  }
}

async function refreshMe(){
  return await _refreshModule('me', 'villageHomeCard', async () => await loadVillageHome(), 1200);
}
// B3: Wrapper for refreshMap (delegating to ui_map.js module)
async function refreshMap(){
  return window.__ui_map_refreshMap ? await window.__ui_map_refreshMap() : await _refreshModule('map', 'mapCard', async () => await loadPlayMap(), 1400);
}
async function refreshMarket(){
  return await _refreshModule('market', 'marketCard', async () => {
    if (typeof window.__ui_market_loadOffers === 'function') {
      return await window.__ui_market_loadOffers();
    }
    // Fallback to old function if exists
    if (typeof marketLoadOffers === 'function') {
      return await marketLoadOffers();
    }
    return null;
  }, 2500);
}
async function refreshAlliance(){
  const result = await _refreshModule('alliance', 'allianceCard', async () => {
    if (typeof window.__ui_alliance_loadAlliances === 'function') {
      return await window.__ui_alliance_loadAlliances();
    }
    // Fallback to old function if exists
    if (typeof loadAlliance === 'function') {
      return await loadAlliance();
    }
    return null;
  }, 2500);
  // KROK 26: Show alliance feed when alliance exists
  try{
    const pid = playerId();
    const r = await fetch(apiBase()+'/api/game/alliances?player_id='+encodeURIComponent(pid),{headers:authHeaders()});
    const j = await r.json();
    const feedBox = window.__AURION_$('allianceFeed');
    if(feedBox && j && j.alliance && j.alliance.tag){
      feedBox.style.display = 'block';
      await loadAllianceFeed(j.alliance.tag);
    }else if(feedBox){
      feedBox.style.display = 'none';
    }
  }catch(e){}
  return result;
}
async function refreshQuests(){
  return await _refreshModule('quests', 'questsCard', async () => await loadQuests(), 3500);
}
async function refreshActivity(){
  return await _refreshModule('activity', 'activityCard', async () => await loadActivity(), 2500);
}
async function refreshWallet(){
  return await _refreshModule('wallet', 'walletCard', async () => await loadWallet(), 2500);
}
async function refreshRegions(){
  return await _refreshModule('regions', 'regionsCard', async () => await loadRegions(), 4000);
}
async function refreshCrafting(){
  return await _refreshModule('crafting', 'craftingCard', async () => await loadCrafting(), 3000);
}
async function refreshShop(){
  return await _refreshModule('shop', 'shopCard', async () => await loadShop(), 3000);
}
async function refreshOps(){
  // ops status is rendered in a small line (not a full card); bind meta to Mafia card.
  return await _refreshModule('ops', 'mafiaCard', async () => { try { await betaLoadOpsStatus(); } catch(e) {} try { await mafiaRefresh(); } catch(e) {} }, 2000);
}
async function refreshReports(){
  // Reports are human-facing and should not flicker; keep refresh rate lower.
  return await _refreshModule('reports', 'playLogs', async () => await loadReports(false), 6000);
}


function ensureAutoRefreshLoop(){
  // Start once after the first successful refresh; keeps HUD fresh without storms.
  if (window.__autoRefreshAll) return;
  UI_STATE.lastAutoRefreshAt = UI_STATE.lastAutoRefreshAt || 0;
  window.__autoRefreshAll = setInterval(() => {
    try {
      if (document.hidden) return;
      const cb = window.__AURION_$('pauseAutoRefresh');
      if (cb && cb.checked) return;

      // Do not pile up background refresh while requests are in-flight.
      if (UI_STATE && UI_STATE.net && Number(UI_STATE.net.inflight_count || 0) > 0) return;

      // Hard gate: when not registered / no village yet, do NOT spam all modules.
      // Registration flow should be user-driven.
      if (UI_STATE.isRegMode) {
        try { loadDeterminismBadge(); } catch (e) {}
        return;
      }

      // Global throttle: ensure at most one refreshAll() per ~3s in background.
      const now = _nowTs();
      if (UI_STATE.lastAutoRefreshAt && (now - UI_STATE.lastAutoRefreshAt) < 3000) return;
      UI_STATE.lastAutoRefreshAt = now;

      // Single orchestrated refresh to coalesce calls.
      refreshAll();
      loadDeterminismBadge();

      const tab = String(UI_STATE.tab || UI_STATE.active_tab || 'map');
      if (tab === 'map') { try { refreshMap(); } catch (e) {} }
      if (tab === 'reports') { try { refreshReports(); } catch (e) {} }
    } catch(e) {}
  }, 4500);
}

// KROK 26: Unified refresh contract - all modules get status and refresh in order
async function refreshAll() {
  // Prevent refresh storms: coalesce concurrent calls into at most one queued refresh.
  if (UI_STATE.refreshAllRunning) { UI_STATE.refreshAllQueued = true; return; }
  UI_STATE.refreshAllRunning = true;
  UI_STATE.refreshAllQueued = false;
  try {
  // KROK 26: Step 1 - Load status once and store
  // KROK 139: Ensure /api/game/state is used (single source of truth for daily_quest)
  const st = await refreshMe();
  const status = (st && st.status === 200 && st.data) ? st.data : null;
  if (status) {
    window.__lastStatus = status;
    try { if (typeof window.__ui_hud_refresh === 'function') window.__ui_hud_refresh(status); } catch(e) {}
    try { if (typeof window.__ui_markers_refresh === 'function') window.__ui_markers_refresh(status); } catch(e) {}
    try { if (typeof window.__ui_quick_actions_refresh === 'function') window.__ui_quick_actions_refresh(status); } catch(e) {}
    try { if (typeof window.__ui_proof_strip_refresh === 'function') window.__ui_proof_strip_refresh(status); } catch(e) {}
    try { if (typeof window.__ui_weekly_refresh === 'function') await window.__ui_weekly_refresh(status); } catch(e) {}
    // P157: Deterministic territory summary (claimed tiles -> visible economy bonus)
    try {
      const pid = playerId();
      if (pid) {
        const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
        const urlT = hasInit ? `/api/game/territory` : `/api/game/territory?player_id=${encodeURIComponent(pid)}`;
        const tr = await apiGet(urlT);
        if (tr && tr.status === 200 && tr.data && typeof tr.data === 'object') {
          window.__lastTerritory = tr.data;
        }
      }
    } catch(e) {}

    // P158: Territory pressure summary (threat meter)
    try {
      const pid2 = playerId();
      if (pid2) {
        const hasInit2 = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
        const urlH = hasInit2 ? `/api/game/threat` : `/api/game/threat?player_id=${encodeURIComponent(pid2)}`;
        const hr = await apiGet(urlH);
        if (hr && hr.status === 200 && hr.data && typeof hr.data === 'object') {
          window.__lastThreat = hr.data;
        }
      }
    } catch(e2) {}
    try { if (typeof window.__ui_maybeToastNewReport === 'function') window.__ui_maybeToastNewReport(status); } catch(e) {}
    try { if (typeof window.__ui_map_updateMissionPanel === 'function') window.__ui_map_updateMissionPanel(); } catch(e) {}
  } else {
    // KROK 139: Fallback - try /api/game/state directly if refreshMe() failed
    try {
      const pid = playerId();
      const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
      const stateUrl = hasInit ? `/api/game/state` : `/api/game/state?player_id=${encodeURIComponent(pid)}`;
      const stateR = await apiGet(stateUrl);
      if (stateR && stateR.status === 200 && stateR.data) {
        window.__lastStatus = stateR.data;
        try { if (typeof window.__ui_hud_refresh === 'function') window.__ui_hud_refresh(stateR.data); } catch(e) {}
        try {
          const pid = playerId();
          if (pid) {
            const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
            const urlT = hasInit ? `/api/game/territory` : `/api/game/territory?player_id=${encodeURIComponent(pid)}`;
            const tr = await apiGet(urlT);
            if (tr && tr.status === 200 && tr.data && typeof tr.data === 'object') {
              window.__lastTerritory = tr.data;
            }
          }
        } catch(e) {}
        try { if (typeof window.__ui_maybeToastNewReport === 'function') window.__ui_maybeToastNewReport(stateR.data); } catch(e) {}
        try { if (typeof window.__ui_map_updateMissionPanel === 'function') window.__ui_map_updateMissionPanel(); } catch(e) {}
      }
    } catch(e) {
      // Fail silently - use existing __lastStatus if available
    }
  }
  try {
    // Show quick register panel if the profile has no village yet.
    const box = window.__AURION_$("registerBox");
    if (box && st && st.status === 200) {
      const unreg = _looksUnregistered(st.data);
      box.style.display = unreg ? "block" : "none";
      try { setPlayRegistrationMode(unreg); } catch(e) {}
      if (unreg) {
        // Prefill suggested coords if empty.
        const pid = playerId();
        const xy = _defaultSpawnXY(pid);
        const xEl = window.__AURION_$("regX");
        const yEl = window.__AURION_$("regY");
        if (xEl && !String(xEl.value || "").trim()) xEl.value = String(xy.x);
        if (yEl && !String(yEl.value || "").trim()) yEl.value = String(xy.y);
      }
    }
  } catch(e) {}
  // If player has no village yet, stop here (show Registration)
  try {
    if (st && st.status === 200 && st.data && _looksUnregistered(st.data)) {
      // Telegram mode: auto-bootstrap a village once (no manual registration UI).
      try {
        const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
        if (hasInit && !UI_STATE.tgBootTried) {
          UI_STATE.tgBootTried = true;
          const r = await apiPost('/api/telegram/bootstrap', {});
          // After bootstrap, wait a moment for ticker to apply REGISTER and refresh again.
          setTimeout(() => { try { refreshAll(); } catch(e) {} }, 700);
          return;
        }
      } catch(e) {}
      try { _show("registerCard", true); } catch(e) {}
      return;
    }
  } catch(e) {}

  // Player-first gate: handle the "registered but no village" dead-end.
  // In this state the engine is alive, UI loads, but the player has no next step.
  try {
    const status2 = (st && st.status === 200 && st.data) ? st.data : null;
    const hasVillage = !!(status2 && (status2.village_id || (status2.village && status2.village.id)));
    if (!hasVillage) {
      try {
        const box = window.__AURION_$('noVillageGate');
        if (box) box.style.display = 'block';
      } catch(e) {}
    } else {
      try {
        const box = window.__AURION_$('noVillageGate');
        if (box) box.style.display = 'none';
      } catch(e) {}
    }
  } catch(e) {}
  try { ensureAutoRefreshLoop(); } catch(e) {}
  try { await refreshHomeExpedition(); } catch(e) {}
  // Refresh by modules; avoids request storms and UI flicker.
  try { await refreshReports(); } catch(e) {}
  try { await refreshMap(); } catch(e) {}
  try { if (typeof renderVillageScene === 'function') renderVillageScene(); } catch(e) {}
  try { updateTutorial(); } catch(e) {}
  try { await _refreshModule('tickSummary','tickSummaryCard', async () => await loadTickSummary(), 2000); } catch(e) {}
  try { await _refreshModule('villages','villagesCard', async () => await loadVillages(), 4000); } catch(e) {}
  try { updateTravianTopbar(); } catch(e) {}
  try { await refreshOps(); } catch(e) {}
  // These are optional surfaces; keep them lazy.
  try { await refreshMarket(); } catch(e) {}
  try { await refreshAlliance(); } catch(e) {}
  try { await refreshQuests(); } catch(e) {}
  try { await refreshActivity(); } catch(e) {}
  // KROK 18: Refresh daily quest
  try { 
    if (typeof window.__ui_daily_loadDailyQuest === 'function') {
      await window.__ui_daily_loadDailyQuest();
    }
  } catch(e) {}
  // KROK 17: Refresh Season and DAO
  try {
    if (typeof window.__ui_season_loadSeasonSummary === 'function') {
      await window.__ui_season_loadSeasonSummary();
    }
  } catch(e) {}
  try {
    if (typeof window.__ui_dao_loadProposals === 'function') {
      await window.__ui_dao_loadProposals();
    }
  } catch(e) {}
  // KROK 30: Refresh inbox when refreshing all
  try { if(typeof loadInbox === 'function') await loadInbox(); } catch(e) {}
  // KROK 62: Refresh gear/inventory
  try {
    if (status && typeof window.__ui_gear_refresh === 'function') {
      window.__ui_gear_refresh(status);
    }
  } catch(e) {}
  // KROK 26: Module-specific refresh functions (they get status from window.__lastStatus)
  try {
    if (typeof window.__ui_quests_renderQuestPanel === 'function') {
      window.__ui_quests_renderQuestPanel(status);
    }
    if (typeof window.__ui_pvp_renderUnits === 'function') {
      window.__ui_pvp_renderUnits(status);
    }
    if (typeof window.__ui_pvp_renderTactics === 'function') {
      window.__ui_pvp_renderTactics(status);
    }
    if (typeof window.__ui_pvp_renderSpells === 'function') {
      window.__ui_pvp_renderSpells(status);
    }
  } catch(e) {}
  } finally {
    UI_STATE.refreshAllRunning = false;
    const again = !!UI_STATE.refreshAllQueued;
    UI_STATE.refreshAllQueued = false;
    if (again) {
      // Run one more refresh to catch up with missed triggers.
      setTimeout(() => { try { refreshAll(); } catch(e) {} }, 50);
    }
  }
}

function _looksUnregistered(statusData) {
  if (!statusData || typeof statusData !== "object") return false;
  const v = statusData.village || {};
  const vid = v.id || statusData.village_id || (v.village_id);
  return !(typeof vid === "string" && vid.trim());
}

function setPlayRegistrationMode(isReg){
  // Persist a simple flag for refresh loops.
  try { UI_STATE.isRegMode = !!isReg; } catch (e) {}
  // isReg=true => show ONLY registration flow (no village yet)
  const regCard=window.__AURION_$('registerCard');
  const regBox=window.__AURION_$('registerBox');
  const shell=window.__AURION_$('trvShell');
  const action=window.__AURION_$('actionBar');
  const vh=window.__AURION_$('villageHomeCard');
  const map=window.__AURION_$('mapCard');
  const logs=window.__AURION_$('playLogs');
  const season=window.__AURION_$('seasonBox');

  if (isReg){
    if (shell) shell.style.display='none';
    if (action) action.style.display='none';
    if (vh) vh.style.display='none';
    if (map) map.style.display='none';
    if (logs) logs.style.display='none';
    if (season) season.style.display='none';
    if (regBox) regBox.style.display='none';
    if (regCard){
      regCard.style.display='block';
      try { _show('regStep1', true); _show('regStep2', false); _show('regStep3', false); } catch(e) {}
    }
  } else {
    if (regCard) regCard.style.display='none';
    if (season) season.style.display='block';
    if (shell) shell.style.display='grid';
    if (action) action.style.display='block';
    if (vh) vh.style.display='block';
    if (map) map.style.display='block';
    if (logs) logs.style.display='block';
  }
}


function requireVillageOrShowRegister(){
  try {
    const st = window.__lastStatus || null;
    if (st && _looksUnregistered(st)) {
      const rc = window.__AURION_$('registerCard');
      if (rc) rc.style.display = 'block';
      // also scroll to registration
      try { rc.scrollIntoView({block:'start'}); } catch(e) {}
      return false;
    }
  } catch(e) {}
  return true;
}

function _defaultSpawnXY(pid) {
  // Deterministic per player_id; avoids everyone defaulting to (0,0).
  const s = String(pid || "");
  let h = 0;
  for (let i = 0; i < s.length; i++) {
    h = ((h * 31) + s.charCodeAt(i)) >>> 0;
  }
  // Keep within a small square around origin.
  let x = (h % 41) - 20;
  let y = ((Math.floor(h / 41)) % 41) - 20;
  if (x === 0 && y === 0) x = 1;
  return {x, y};
}

async function registerPlayer() {
  const pid = playerId();
  const nick = String((window.__AURION_$("regNick") || {}).value || "").trim();
  const vname = String((window.__AURION_$("regVillage") || {}).value || "").trim();
  const xRaw = String((window.__AURION_$("regX") || {}).value || "").trim();
  const yRaw = String((window.__AURION_$("regY") || {}).value || "").trim();
  const x = parseInt(xRaw, 10);
  const y = parseInt(yRaw, 10);
  const d = _defaultSpawnXY(pid);
  const body = {
    player_id: pid,
    nickname: nick,
    village_name: vname,
    x: Number.isFinite(x) ? x : d.x,
    y: Number.isFinite(y) ? y : d.y,
    client_request_id: reqId("reg"),
  };
  const r = await apiPost("/api/game/register", body);
  show("regOutMini", r);
  // Registration may be queued; refresh soon.
  setTimeout(() => { try { refreshAll(); } catch(e) {} }, 800);
}

async function buildAtSlot(buildingKey, slotId) {
  const pid = playerId();
  const b = String(buildingKey || '').trim();
  const sid = String(slotId || '').trim();
  const payload = sid ? {building: b, slot_id: sid} : {building: b};
  const r = await apiPost("/api/game/command", {player_id: pid, type: "BUILD", payload: payload, client_request_id: reqId(`build_${b}_${sid || 'auto'}`)});
  show("statusOut", r);
  await refreshAll();
  try { window.__AURION_$('homeWorld').scrollIntoView({block:'start'}); } catch(e) {}
}

async function build(key) {
  await buildAtSlot(String(key || ''), null);
}


async function sendTrainMilitia1() {
  const pid = playerId();
  const r = await apiPost("/api/game/command", {player_id: pid, type: "TRAIN", payload: {unit: "militia", count: 1}, client_request_id: reqId("train_militia")});
  show("statusOut", r);
}

async function sendTrainMilitia5() {
  const pid = playerId();
  const r = await apiPost("/api/game/command", {player_id: pid, type: "TRAIN", payload: {unit: "militia", count: 5}, client_request_id: reqId("train_militia_5")});
  show("statusOut", r);
}

// KROK 56: Legacy sendExpedition (no key) removed - now delegated to ui_expedition.js module
async function sendExpedition() {
  if (typeof window.__ui_expedition_sendExpedition === 'function') {
    const st = window.__lastStatus || {};
    const villageId = (st.village_id || (st.village && st.village.id) || "");
    const squad = { militia: 10 };
    const templateKey = "ruins_01";
    await window.__ui_expedition_sendExpedition(templateKey, villageId, squad);
  } else {
    if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Expedition module not loaded');
  }
}

async function loadProposals() {
  const r = await apiGet("/api/dao/proposals");
  show("daoOut", r);
  renderProposals((r.data && r.data.active_proposals) ? r.data.active_proposals : []);
}

function renderProposals(items) {
  const box = window.__AURION_$("proposalsBox");
  if (!items || items.length === 0) { box.innerHTML = "<span class='pill'>none</span> no active proposals"; return; }
  box.innerHTML = "";
  items.forEach(p => {
    const pid = p.proposal_id || "(missing)";
    const div = document.createElement("div");
    div.style.marginTop = "8px";
    div.innerHTML = `
      <div><span class="pill">${p.type}</span> <code>${pid}</code> by <code>${p.created_by}</code></div>
      <div class="small">${p.summary || ""}</div>
      <div class="row" style="margin-top:6px;">
        <button onclick="vote('${pid}','yes')">Vote YES</button>
        <button onclick="vote('${pid}','no')">Vote NO</button>
      </div>
    `;
    box.appendChild(div);
  });
}

async function proposeEpoch() {
  const pid = playerId();
  const rs = window.__AURION_$("rulesetId").value.trim();
  const payload = rs ? {ruleset_id: rs} : {};
  const r = await apiPost("/api/dao/propose", {created_by: pid, type: "START_NEW_EPOCH", payload, client_request_id: reqId("dao_epoch")});
  show("daoOut", r);
  await loadProposals();
}

async function proposeRuleset() {
  const pid = playerId();
  const rs = window.__AURION_$("rulesetId").value.trim() || "base_v1";
  const r = await apiPost("/api/dao/propose", {created_by: pid, type: "CHANGE_RULESET", payload: {ruleset_id: rs}, client_request_id: reqId("dao_ruleset")});
  show("daoOut", r);
  await loadProposals();
}

async function vote(proposal_id, vote) {
  const pid = playerId();
  const r = await apiPost("/api/dao/vote", {proposal_id, vote, voter: pid, client_request_id: `mini_vote_${proposal_id}_${vote}`});
  show("daoOut", r);
  await loadProposals();
}

// -----------------
// Registration flow
// -----------------

let _reg = {
  nickname: "",
  village_name: "",
  selected: null,
  last_map: null,
};

let _play = {
  cx: null,
  cy: null,
  me: null,
  lastExpeditionRunId: null,
  lastArrivedJobs: [],
};

function _show(elId, show) {
  const el = window.__AURION_$(elId);
  if (!el) return;
  el.style.display = show ? "block" : "none";
}

function showRegistrationCard() {
  _show("registerCard", true);
  _show("playCard", false);
  _show("tickerCard", false);
  _show("miniHelpCard", false);
  // Reset steps
  _show("regStep1", true);
  _show("regStep2", false);
  _show("regStep3", false);
  const el = window.__AURION_$("registerCard");
  if (el && el.scrollIntoView) el.scrollIntoView({behavior: "smooth", block: "start"});
}

async function copyToClipboard(text) {
  const s = String(text || "");
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(s);
      return {ok: true};
    }
  } catch (e) {
    // fall through
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = s;
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    return {ok: true};
  } catch (e) {
    return {ok: false, error: String(e)};
  }
}

async function goRegMap() {

  try { _reg.faction_id = (window.__AURION_$("regFaction").value || "ferrogoth").trim(); } catch(e) { _reg.faction_id = "ferrogoth"; }
  _reg.nickname = (window.__AURION_$("regNickname").value || "").trim();
  _reg.village_name = (window.__AURION_$("regVillageName").value || "").trim();
  if (!_reg.nickname || !_reg.village_name) {
    show("regOut", {error: "missing_fields", hint: "Nickname and village name are required"});
    return;
  }
  _show("regStep1", false);
  _show("regStep2", true);
  _show("regStep3", false);
  await loadMap();
}

function backToRegInfo() {
  _show("regStep1", true);
  _show("regStep2", false);
  _show("regStep3", false);
}

function backToRegMap() {
  _show("regStep1", false);
  _show("regStep2", true);
  _show("regStep3", false);
}

async function loadMap() {
  const r = await apiGet("/api/game/map?cx=0&cy=0&r=10");
  _reg.last_map = r;
  renderMapTo("mapGrid", "tileInfoReg", (r.data && r.data.tiles) ? r.data.tiles : [], {mode:"play"});
  show("regOut", r);
}

function _urlInt(name) {
  const v = new URLSearchParams(location.search).get(name);
  if (v === null || v === undefined || String(v).trim() === "") return null;
  const n = parseInt(String(v), 10);
  return Number.isFinite(n) ? n : null;
}

async function loadMe() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  // NOTE: /api/game/me is Web UI bootstrap (doctor-like payload).
  // Telegram Mini App uses /api/game/profile for coordinates / village info.
  const url = hasInit ? "/api/game/profile" : `/api/game/profile?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  if (r.status === 200 && r.data && typeof r.data === "object") {
    _play.me = r.data;
    _play.cx = intOrNull(r.data.x);
    _play.cy = intOrNull(r.data.y);
  }
  return r;
}

function intOrNull(v) {
  const n = parseInt(String(v), 10);
  return Number.isFinite(n) ? n : null;
}

async function ensurePlayCenter() {
  // Prefer explicit URL center (from /start), else derive from /api/game/profile.
  const cx = _urlInt("cx");
  const cy = _urlInt("cy");
  if (cx !== null && cy !== null) {
    _play.cx = cx;
    _play.cy = cy;
    return;
  }
  if (_play.cx === null || _play.cy === null) {
    await loadMe();
  }
}

// B3: Wrapper for loadPlayMap (delegating to ui_map.js module)
async function loadPlayMap() {
  return window.__ui_map_loadPlayMap ? await window.__ui_map_loadPlayMap() : (async () => {
    await ensurePlayCenter();
    const r = await apiGet(`/api/game/world_map?radius=15`);
    _play.last_map = r;
    // Prefer server 2D matrix for square grid.
    let tiles2d = [];
    if (r && r.status === 200 && r.data && Array.isArray(r.data.tiles)) {
      tiles2d = r.data.tiles;
    }
    renderMapTo("playMapGrid", "tileInfoPlay", tiles2d, {mode: "play", me: _play.me});
    return r;
  })();
}

async function waitForMeThenCenter() {
  // After REGISTER is queued (202), we wait until tick applies it and /profile exists.
  for (let i = 0; i < 20; i++) {
    const pid = playerId();
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit ? "/api/game/profile" : `/api/game/profile?player_id=${encodeURIComponent(pid)}`;
    const me = await apiGet(url);
    if (me.status === 200 && me.data && me.data.registered) {
      _play.me = me.data;
      _play.cx = intOrNull(me.data.x);
      _play.cy = intOrNull(me.data.y);
      if (_play.cx !== null && _play.cy !== null) return true;
    }
    await new Promise(r => setTimeout(r, 1000));
  }
  return false;
}

async function refreshInbox() {
  try {
    if (UI_STATE.isRegMode) return { status: 0, data: { ok: true, skipped: 'register_mode' } };
  } catch (e) {}
  const pid = playerId();
  if (!pid || !String(pid).trim()) return { status: 0, data: { ok: true, skipped: 'no_player_id' } };
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? "/api/game/inbox" : `/api/game/inbox?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  show("inboxOut", r);
  _lastRejected = (r.status === 200 && r.data) ? (r.data.last_rejected || null) : null;
  // Extract arrived jobs so user can start expedition.
  const arr = [];
  const arrived = [];
  if (r.status === 200 && r.data && Array.isArray(r.data.events)) {
    for (const ev of r.data.events) {
      if (ev && ev.type === "EXPEDITION_ARRIVED" && ev.payload && ev.payload.job_id) {
        arr.push(ev.payload.job_id);
        arrived.push({ job_id: String(ev.payload.job_id), expedition_id: String(ev.payload.expedition_id || "") });
      }
    }
  }
  _play.lastArrivedJobs = [...new Set(arr)];
  _play.lastArrived = arrived;
  // Render quick actions for ARRIVED expeditions (1-click open/start).
  try {
    const box = window.__AURION_$("inboxActions");
    if (box) {
      box.innerHTML = "";
      if (_play.lastArrivedJobs.length === 0) {
        const s = document.createElement("div");
        s.className = "small";
        s.textContent = "No ARRIVED expeditions.";
        box.appendChild(s);
      } else {
        for (const jobId of _play.lastArrivedJobs) {
          const row = document.createElement("div");
          row.className = "row";
          row.style.flexWrap = "wrap";
          row.style.gap = "6px";
          row.style.marginBottom = "6px";

          const lbl = document.createElement("span");
          lbl.className = "small";
          lbl.textContent = `ARRIVED: job=${jobId}`;
          row.appendChild(lbl);

          const b = document.createElement("button");
          b.textContent = "Start";
          b.onclick = () => expeditionStart(jobId);
          row.appendChild(b);

          // If server provides expedition_id, offer direct open.
          try {
            const hit = Array.isArray(_play.lastArrived) ? _play.lastArrived.find(x => x && x.job_id === String(jobId) && x.expedition_id) : null;
            if (hit && hit.expedition_id) {
              const o = document.createElement("button");
              o.textContent = "Open";
              o.onclick = () => openExpeditionV1(String(hit.expedition_id));
              row.appendChild(o);
            }
          } catch(e) {}

          box.appendChild(row);
        }
      }
    }
  } catch(e) {}
  renderExpeditionActions();
}

// ------------------------------
// Event feed (world log)
// ------------------------------
function resetFeedCursor() {
  window.__feedCursor = 0;
  try { localStorage.setItem("aurion_feed_cursor", "0"); } catch (e) {}
  show("feedOut", {cursor: 0});
}

async function refreshFeed() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  if (window.__feedCursor === undefined || window.__feedCursor === null) {
    try { window.__feedCursor = Number(localStorage.getItem("aurion_feed_cursor") || 0); } catch (e) { window.__feedCursor = 0; }
  }
  const cur = Number(window.__feedCursor || 0);
  const url = hasInit
    ? `/api/game/events?since=${encodeURIComponent(String(cur))}`
    : `/api/game/events?player_id=${encodeURIComponent(pid)}&since=${encodeURIComponent(String(cur))}`;
  const r = await apiGet(url);
  if (!(r && r.status === 200 && r.data)) {
    show("feedOut", r);
    return;
  }
  const next = Number(r.data.next_cursor || cur);
  window.__feedNextCursor = next;
  const evs = Array.isArray(r.data.events) ? r.data.events : [];
  // DEV banner: expedition arrived
  for (const e of evs) { try { maybeBannerExpeditionArrived(e); } catch (e2) {} }
  window.__feedLastEvents = evs;

  // Filter + render list
  const f = (window.__AURION_$("feedFilter") ? window.__AURION_$("feedFilter").value : "all") || "all";
  let arr = evs.slice();
  if (f === "battles") arr = arr.filter(e => (e && (e.type === "BATTLE_RESOLVED" || e.type === "BATTLE_RESOLVE")));
  if (f === "errors") arr = arr.filter(e => (e && e.type === "COMMAND_REJECTED"));
  if (f === "queues") arr = arr.filter(e => (e && (String(e.type||"").includes("BUILD") || String(e.type||"").includes("TRAIN"))));

  const list = window.__AURION_$("feedList");
  if (list) list.innerHTML = "";
  const warn = window.__AURION_$("feedWarn");
  if (warn) warn.textContent = "";

  // Highlight last COMMAND_REJECTED
  const rej = evs.filter(e => e && e.type === "COMMAND_REJECTED").slice(-1)[0];
  if (rej && warn) {
    warn.style.color = "#b00020";
    const msg = (rej.detail && rej.detail.error) ? rej.detail.error : (rej.error || "Command rejected");
    warn.textContent = `WARNING: COMMAND_REJECTED @tick ${rej.tick ?? ""} — ${msg}`;
  }

  if (list) {
    // Smart grouping: battles / queues / errors / other
    const groups = {Battles: [], Expeditions: [], "Build queue": [], "Training queue": [], Errors: [], Other: []};
    for (const e of arr.slice(Math.max(0, arr.length - 80))) {
      const t = String((e && e.type) || "");
      if (t.startsWith("BATTLE_")) groups.Battles.push(e);
      else if (t.startsWith("EXPEDITION_")) groups.Expeditions.push(e);
      else if (t.startsWith("BUILD_")) groups["Build queue"].push(e);
      else if (t.startsWith("TRAIN_")) groups["Training queue"].push(e);
      else if (t === "COMMAND_REJECTED") groups.Errors.push(e);
      else groups.Other.push(e);
    }

    const container = document.createElement("div");

    function renderGroup(title, items) {
      if (!items || !items.length) return;
      const h = document.createElement("div");
      h.className = "small";
      h.style.marginTop = "6px";
      h.innerHTML = `<b>${escapeHtml(title)}</b> <span style="opacity:.7;">(${items.length})</span>`;
      container.appendChild(h);

      const ul = document.createElement("ul");
      ul.style.margin = "0";
      ul.style.paddingLeft = "18px";

      for (const e of items.slice(-25)) {
        const li = document.createElement("li");
        const t = String(e.type || "");
        const tick = e.tick ?? "";
        let summary = "";
        let actions = "";

        if (t.startsWith("BATTLE_")) {
                    const bid = (e.battle_id || (e.detail && e.detail.battle_id) || (e.id ? (`battle_${e.id}`) : ""));
          const w = (e.winner || (e.detail && e.detail.winner) || "");
          summary = `battle ${bid} winner:${w}`;
          if (bid) {
            actions = ` <button onclick="openBattleReport('${escapeJs(bid)}')">Open report</button>` +
                      ` <button onclick="openBattleReplay('${escapeJs(bid)}')">Open replay</button>`;
          }
                } else if (t.startsWith("EXPEDITION_")) {
          const p = (e.payload || e.detail || {});
          const repIdRaw = p.report_id || p.report || "";
          const repId = _normalizeReportId(repIdRaw) || (e.id ? (`expedition_${e.id}`) : "");
          const rpath = _normalizeReplayPath(p.replay_path || "", repId);
          summary = `expedition ${repId}`;
          if (t === "EXPEDITION_RESOLVED" && (repId || rpath)) {
            actions = ` <button onclick="openReportById('${escapeJs(repId)}')">Open report</button>` +
                      ` <button onclick="window.__AURION_$('replayId').value='${escapeJs(rpath)}'; loadReplay();">Open replay</button>`;
          }
        } else if (t.startsWith("BUILD_")) {
          summary = `${(e.village_id || "")} ${t}`;
        } else if (t.startsWith("TRAIN_")) {
          summary = `${(e.village_id || "")} ${t}`;
        } else if (t === "RESOURCE_TICK") {
          summary = "resources tick";
        } else if (t === "COMMAND_REJECTED") {
          summary = (e.error || (e.detail && e.detail.error) || "rejected");
        }

        li.innerHTML =
          `<b>${escapeHtml(t)}</b> ` +
          `<span style="opacity:.7;">@tick ${escapeHtml(String(tick))}</span> ` +
          `<span>${escapeHtml(summary)}</span>` +
          actions;

        ul.appendChild(li);
      }
      container.appendChild(ul);
    }

    renderGroup("Battles", groups.Battles);
    renderGroup("Expeditions", groups.Expeditions);
    renderGroup("Build queue", groups["Build queue"]);
    renderGroup("Training queue", groups["Training queue"]);
    renderGroup("Errors", groups.Errors);
    renderGroup("Other", groups.Other);

    list.innerHTML = "";
    list.appendChild(container);
  }  show("feedOut", {cursor: cur, next_cursor: next, count: evs.length});
  return r;
}

function markFeedRead() {
  if (window.__feedNextCursor !== undefined && window.__feedNextCursor !== null) {
    window.__feedCursor = Number(window.__feedNextCursor || window.__feedCursor || 0);
    try { localStorage.setItem("aurion_feed_cursor", String(window.__feedCursor)); } catch (e) {}
    show("feedOut", {ok: true, cursor: window.__feedCursor});
    const list = window.__AURION_$("feedList");
    if (list) list.innerHTML = "<i>Marked read.</i>";
    const warn = window.__AURION_$("feedWarn");
    if (warn) warn.textContent = "";
  }
}

async function sendExpeditionMission() {
  const pid = playerId();
  const jobId = reqId("exp_send");
  _show("expeditionBox", true);
  show("expeditionOut", {info: "Expedition sent. Waiting for arrival… (Inbox auto-refreshes)", job_id: jobId});
  const r = await apiPost("/api/game/command", {player_id: pid, type: "EXPEDITION_SEND", payload: {mission_id: "beta"}, client_request_id: jobId});
  show("statusOut", r);
  await refreshInbox();
}

function renderExpeditionActions() {
  const actions = window.__AURION_$("expeditionActions");
  const choices = window.__AURION_$("expeditionChoices");
  if (!actions || !choices) return;
  actions.innerHTML = "";
  choices.innerHTML = "";
  if (_play.lastArrivedJobs.length === 0) {
    const s = document.createElement("div");
    s.className = "small";
    s.textContent = "No ARRIVED expedition. Send one and wait for arrival… then refresh inbox.";
    actions.appendChild(s);
    return;
  }
  for (const jobId of _play.lastArrivedJobs) {
    const wrap = document.createElement("div");
    wrap.className = "row";
    wrap.style.flexWrap = "wrap";
    wrap.style.gap = "6px";
    wrap.style.marginBottom = "6px";

    const b = document.createElement("button");
    b.textContent = `Start expedition (${jobId})`;
    b.onclick = () => expeditionStart(jobId);
    wrap.appendChild(b);

    // If server provides expedition_id, offer 1-click open for Expeditions v1.
    try {
      const hit = Array.isArray(_play.lastArrived) ? _play.lastArrived.find(x => x && x.job_id === String(jobId) && x.expedition_id) : null;
      if (hit && hit.expedition_id) {
        const o = document.createElement("button");
        o.textContent = "Open";
        o.onclick = () => openExpeditionV1(String(hit.expedition_id));
        wrap.appendChild(o);
      }
    } catch(e) {}

    actions.appendChild(wrap);
  }
}

async function expeditionStart(jobId) {
  const pid = playerId();
  const runId = reqId("exp_run");
  _play.lastExpeditionRunId = runId;
  _show("expeditionBox", true);
  show("expeditionOut", {info: "Expedition started. Choose A/B/C when ready.", job_id: jobId, run_id: runId});
  const r = await apiPost("/api/game/command", {player_id: pid, type: "EXPEDITION_START", payload: {job_id: String(jobId)}, client_request_id: runId});
  show("statusOut", r);
  // Render choices now (client-side UX); server validates on tick.
  renderExpeditionChoices();
  await refreshInbox();
}

function renderExpeditionChoices() {
  const box = window.__AURION_$("expeditionChoices");
  if (!box) return;
  box.innerHTML = "";
  ["A","B","C"].forEach(ch => {
    const b = document.createElement("button");
    b.textContent = `Choose ${ch}`;
    b.onclick = () => expeditionChoose(ch);
    box.appendChild(b);
  });
}

async function expeditionChoose(choice) {
  const pid = playerId();
  const runId = _play.lastExpeditionRunId;
  if (!runId) {
    show("expeditionOut", {error: "no_run", hint: "Start an expedition first"});
    return;
  }
  const crid = `exp_choose_${runId}_${choice}`;
  const r = await apiPost("/api/game/command", {player_id: pid, type: "EXPEDITION_CHOOSE", payload: {run_id: runId, choice: String(choice)}, client_request_id: crid});
  show("statusOut", r);
  // Dice animation is purely visual: server determines roll.
  show("expeditionOut", {info: "Rolling dice...", run_id: runId, choice: choice});
  const t0 = Date.now();
  const spinner = setInterval(() => {
    if (document.hidden) return;
    // Lower cadence to reduce UI "chatter" on slower machines.
    const d = ((Date.now() - t0) / 240) | 0;
    const face = (d % 20) + 1;
    window.__AURION_$("expeditionOut").textContent = JSON.stringify({rolling: true, face}, null, 2);
  }, 240);
  setTimeout(async () => {
    clearInterval(spinner);
    await refreshInbox();
    await loadReports();
  }, 1400);
}

// B3: Wrappers for map functions (delegating to ui_map.js module)
function _terrainColor(t) {
  return window.__ui_map_terrainColor ? window.__ui_map_terrainColor(t) : "#f2f2f2";
}

function _tileRating(tile) {
  return window.__ui_map_tileRating ? window.__ui_map_tileRating(tile) : 0;
}

function _tileInfo(tile) {
  return window.__ui_map_tileInfo ? window.__ui_map_tileInfo(tile) : {error: "no_tile"};
}

function _tileBadgeText(t, isUnknown) {
  return window.__ui_map_tileBadgeText ? window.__ui_map_tileBadgeText(t, isUnknown) : "";
}

function renderMapTo(gridId, infoPreId, tiles, opts) {
  return window.__ui_map_renderMapTo ? window.__ui_map_renderMapTo(gridId, infoPreId, tiles, opts) : null;
}

// Legacy renderMapTo removed - now delegated to ui_map.js module

// B3: Wrapper for scoutSelected (delegating to ui_map.js module)
async function scoutSelected() {
  return window.__ui_map_scoutSelected ? await window.__ui_map_scoutSelected() : null;
}

async function _waitForScoutReport(x, y) {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const listUrl = hasInit ? `/api/game/reports` : `/api/game/reports?player_id=${encodeURIComponent(pid)}`;
  // Poll for up to ~20 seconds.
  for (let i = 0; i < 20; i++) {
    const lst = await apiGet(listUrl);
    if (lst.status === 200 && lst.data && Array.isArray(lst.data.reports)) {
      // Prefer newest scout report (files are sorted in API, but we can scan reversed).
      const items = [...lst.data.reports].reverse();
      for (const fname of items) {
        if (typeof fname !== "string" || !fname.startsWith("scout_")) continue;
        const rep = await apiGet(`/api/game/report?report_id=${encodeURIComponent(fname)}`);
        if (rep.status !== 200 || !rep.data) continue;
        const p = rep.data.payload || {};
        if (String(p.x) == String(x) && String(p.y) == String(y)) {
          show("reportsOut", rep);
          return rep;
        }
      }
    }
    await new Promise((r) => setTimeout(r, 1000));
  }
  return null;
}

// --- Map actions (MVP2): claim + attack from map
function _isAdjacentToMe(x, y) {
  const me = _play.me || null;
  if (!(me && me.x != null && me.y != null)) return false;
  const mx = parseInt(String(me.x), 10); const my = parseInt(String(me.y), 10);
  const tx = parseInt(String(x), 10); const ty = parseInt(String(y), 10);
  if (!Number.isFinite(mx) || !Number.isFinite(my) || !Number.isFinite(tx) || !Number.isFinite(ty)) return false;
  return (Math.abs(mx - tx) + Math.abs(my - ty)) === 1;
}

function _updateMapActionButtons() {
  const claimBtn = window.__AURION_$("claimBtn");
  const atkBtn = window.__AURION_$("attackFromMapBtn");
  const enterBtn = window.__AURION_$("enterDungeonBtn");
  const card = window.__AURION_$("tileActionCard");
  const openRunBtn = window.__AURION_$("openDungeonRunBtn");
  const etaBox = window.__AURION_$("mapActionEta");
  const scanBtn = window.__AURION_$("scanAreaBtn");
  const scanRad = window.__AURION_$("tileScanRadius");
  let marchesBox = window.__AURION_$('mapMarchesBox');
  if (!marchesBox && card) {
    marchesBox = document.createElement("div");
    marchesBox.id = "mapMarchesBox";
    marchesBox.className = "small";
    marchesBox.style.marginTop = "6px";
    card.appendChild(marchesBox);
  }
  if (etaBox) etaBox.textContent = "";
  if (marchesBox) marchesBox.textContent = "";
  if (!claimBtn || !atkBtn || !enterBtn) return;
  if (card) card.style.display = "none";
  if (openRunBtn) openRunBtn.style.display = "none";
  claimBtn.style.display = "none";
  atkBtn.style.display = "none";
  enterBtn.style.display = "none";
  claimBtn.disabled = true;
  atkBtn.disabled = true;
  enterBtn.disabled = true;

  const sel = _play.selected || null;
  if (!sel) {
    if (scanBtn) scanBtn.disabled = true;
    return;
  }
  try {
    const me = _play.me || window.__lastStatus || {};
    const myVid = String((me && (me.village_id || (me.village && me.village.id))) || "");
    const selVid = (sel && sel.tile && sel.tile.village && sel.tile.village.village_id) ? String(sel.tile.village.village_id) : "";
    const evs = Array.isArray(window.__feedLastEvents) ? window.__feedLastEvents : [];
    const lines = [];
    for (const e of evs) {
      if (!e || !(e.type === "BATTLE_RESOLVE" || e.type === "BATTLE_RESOLVED")) continue;
      const pl = (e.payload && typeof e.payload === "object") ? e.payload : {};
      const from = String(pl.from || "");
      const to = String(pl.to || "");
      const eta = (e.execute_tick != null) ? `@${e.execute_tick}` : "";
      if (selVid && to === selVid) lines.push(`IN  ${from || "?"} ${eta}`.trim());
      if (selVid && from === selVid) lines.push(`OUT ${to || "?"} ${eta}`.trim());
      if (!selVid && myVid) {
        if (from === myVid) lines.push(`OUT ${to || "?"} ${eta}`.trim());
        if (to === myVid) lines.push(`IN  ${from || "?"} ${eta}`.trim());
      }
    }
    if (marchesBox) {
      marchesBox.textContent = lines.length ? `Marches: ${lines.slice(0,4).join(" | ")}` : "";
    }
  } catch(e) {}
  // P47.1: UI-side cooldown (best-effort). Server is authoritative.
  try {
    const tickNow = Number((window.__lastStatus && window.__lastStatus.world && window.__lastStatus.world.tick) || 0);
    const cd = Number(window.__scanCooldownUntilTick || 0);
    if (scanBtn) {
      scanBtn.disabled = (tickNow < cd);
      if (tickNow < cd) {
        scanBtn.textContent = `Scan cooldown (until ${cd})`;
      } else {
        scanBtn.textContent = "Scan Area";
      }
    }
    if (scanRad && !String(scanRad.value||"").trim()) scanRad.value = "6";
  } catch(e) {}
  if (card) {
    card.style.display = "block";
    // Default squad based on current village troops (best-effort).
    try {
      const st = window.__lastStatus || {};
      const v = st.village || {};
      const troops = (v && v.troops) ? v.troops : {};
      const haveMil = Number(troops.militia || 0);
      const haveArch = Number(troops.archer || 0);
      const milI = window.__AURION_$("tileSquadMil");
      const archI = window.__AURION_$("tileSquadArch");
      if (milI && !milI.value) milI.value = String(Math.max(0, Math.min(5, haveMil)));
      if (archI && !archI.value) archI.value = String(Math.max(0, Math.min(2, haveArch)));
    } catch (e) {}
  }
  const occ = sel.occupied_by || null;
  const canClaim = !occ && _isAdjacentToMe(sel.x, sel.y);
  if (canClaim) {
    claimBtn.style.display = "inline-block";
    claimBtn.disabled = false;
  }
  const poi = sel.poi || null;
  const isDungeon = poi && poi.type === "dungeon";
    const npc = (t && t.village && t.village.npc) ? t.village.npc : null;
    const isNpc = !!npc;
    btn.title = __titleBase + (isNpc ? ` NPC tier=${npc.tier} ${npc.ready?"Ready":"Cooldown"} cd=${npc.cooldown_until_tick||0}` : "");
  if (isDungeon) {
    enterBtn.style.display = "inline-block";
    enterBtn.disabled = false;
    // P33: show ETA ticks (best-effort) to make dungeon travel feel "world-bound".
    try {
      if (etaBox && _play.me && _play.me.x != null && _play.me.y != null) {
        const mx = parseInt(String(_play.me.x), 10);
        const my = parseInt(String(_play.me.y), 10);
        const tx = parseInt(String(sel.x), 10);
        const ty = parseInt(String(sel.y), 10);
        if (Number.isFinite(mx) && Number.isFinite(my) && Number.isFinite(tx) && Number.isFinite(ty)) {
          const dist = Math.abs(mx - tx) + Math.abs(my - ty);
          etaBox.textContent = `Dungeon ETA: ${dist} ticks (distance ${dist})`;
        }
      }
    } catch (e) {}
  }

  if (occ) {
    // Attack if occupied and not mine (prefill attack builder target).
    const pid = playerId();
    const occVillage = (window.__villagesById && window.__villagesById[String(occ)]) ? window.__villagesById[String(occ)] : null;
    const owner = occVillage ? String(occVillage.owner_id || "") : "";
    if (owner && owner === pid) {
      return;
    }
    atkBtn.style.display = "inline-block";
    atkBtn.disabled = false;
    // Show ETA best-effort (requires villages list + catalog)
    try {
      const st = window.__lastStatus || {};
      const fromId = (st && (st.village_id || (st.village && st.village.id))) ? (st.village_id || st.village.id) : "";
      const info = _attackDistanceAndEta(fromId, String(occ));
      if (etaBox && info) {
        etaBox.textContent = `Attack ETA: ${info.travel} ticks (distance ${info.dist})`;
      }
    } catch (e) {}
  }

  // If we already have a run for this dungeon tile, allow opening it from the same card.
  try {
    const dlist = _play.dungeons || [];
    const pid = playerId();
    const match = dlist.find(r => r && String(r.owner_id||"")===String(pid) && String(r.x)===String(sel.x) && String(r.y)===String(sel.y) && String(r.status||"")!="RESOLVED");
    if (match && openRunBtn) {
      _play.activeDungeonId = String(match.dungeon_id || "");
      openRunBtn.style.display = "inline-block";
    }
  } catch (e) {}
}

// KROK 73: Duplicitní scanAreaFromSelected odstraněna - nechána jen verze na řádku 4168

async function openSeasonSummary() {
  const out = window.__AURION_$("seasonSummaryOut");
  if (out) out.style.display = "block";
  const r = await apiGet("/api/game/season_end_report");
  if (out) {
    out.textContent = (r && r.status === 200 && r.data) ? JSON.stringify(r.data, null, 2) : JSON.stringify(r, null, 2);
  }
}

async function openSelectedDungeonRun(){
  if (_play.activeDungeonId) {
    _show("dungeonBox", true);
    await openDungeonRun(_play.activeDungeonId);
  }
}

async function claimSelectedTile() {
  if (!requireVillageOrShowRegister()) return;
  const sel = _play.selected || null;
  if (!sel) { show("statusOut", {error: "no_tile_selected"}); return; }
  const pid = playerId();
  const req = reqId("claim_tile");
  const r = await apiPost("/api/game/command", {player_id: pid, type: "CLAIM_TILE", payload: {x: sel.x, y: sel.y}, client_request_id: req});
  show("statusOut", r);
  await refreshAll();
  try { await loadQuests(); } catch(e) {}
}

// P47.1: Scan Area from tile action card
async function scanAreaFromSelected() {
  if (!requireVillageOrShowRegister()) { show('statusOut', {error:'no_village', hint:'Register first.'}); return; }
  const sel = _play.selected || null;
  if (!sel) { show("statusOut", {error: "no_tile_selected"}); return; }
  const pid = playerId();
  const rEl = window.__AURION_$("tileScanRadius");
  const radius = parseInt(String((rEl && rEl.value) || "6"), 10);
  const payload = {x: sel.x, y: sel.y, radius: (Number.isFinite(radius) ? radius : 6)};
  const req = reqId("scan_area");
  const r = await apiPost("/api/game/command", {player_id: pid, type: "SCAN_AREA", payload: payload, client_request_id: req});
  show("statusOut", r);
  // best-effort UI cooldown mirror (server is authoritative)
  try {
    if (r && r.data && r.data.result && typeof r.data.result.cooldown_until_tick !== "undefined") {
      window.__scanCooldownUntilTick = Number(r.data.result.cooldown_until_tick || 0);
    }
  } catch(e) {}
  await refreshAll();
}

// B3: Wrapper for attackSelectedFromMap (delegating to ui_map.js module)
// KROK 67: Support risk mode parameter
async function attackSelectedFromMap(fromIdParam, toIdParam, riskMode) {
  return window.__ui_map_attackSelectedFromMap ? await window.__ui_map_attackSelectedFromMap(fromIdParam, toIdParam, riskMode) : null;
}

async function goRegConfirm() {
  if (!_reg.selected) {
    show("regOut", {error: "missing_selection", hint: "Select a free tile"});
    return;
  }
  _show("regStep1", false);
  _show("regStep2", false);
  _show("regStep3", true);
  show("confirmOut", {
    nickname: _reg.nickname,
    village_name: _reg.village_name,
    faction_id: _reg.faction_id || "ferrogoth",
    x: _reg.selected.x,
    y: _reg.selected.y,
    terrain_type: _reg.selected.tile.terrain_type,
    resources: _reg.selected.tile.resources,
    faction_id: _reg.faction_id || "ferrogoth",
  });
}

async function confirmSpawn() {
  const pid = playerId();
  // Deterministic client_request_id for idempotent registration.
  const crid = `mini_reg_${pid}_${_reg.selected.x}_${_reg.selected.y}`;
  const payload = {
    player_id: pid, // ignored in Telegram mode; used only in localhost dev.
    player_name: _reg.nickname,
    nickname: _reg.nickname,
    village_name: _reg.village_name,
    faction_id: _reg.faction_id || "ferrogoth",
    x: _reg.selected.x,
    y: _reg.selected.y,
    client_request_id: crid,
  };
  const r = await apiPost("/api/game/register", payload);
  show("regOut", r);
  if (r.status === 200 || r.status === 202) {
    // switch to play mode; for 202 we must wait until tick applies REGISTER.
    _show("registerCard", false);
    _show("playCard", true);
    
  try { _enablePlayerMapLayout(); } catch(e) {}
if (r.status === 202) {
      show("statusOut", {info: "Queued. Waiting for tick to apply registration… (Inbox auto-refreshes)"});
      await waitForMeThenCenter();
    } else {
      await ensurePlayCenter();
    }
    await refreshAll();
  }
}

function _mode() {
  return (new URLSearchParams(location.search).get("mode") || "play").toLowerCase();
}


function _enablePlayerMapLayout() {
  // Map should be the main screen (classic village-strategy): map + right sidebar (village/home/actions).
  const mapBlock = window.__AURION_$("mapCard");
  const homeBlock = window.__AURION_$("villageHomeCard");
  if (!mapBlock || !homeBlock) return;

  // In PLAY mode, make Gameplay (and therefore Map) the main surface: move playCard above Season.
  const playCard = window.__AURION_$("playCard");
  const seasonBox = window.__AURION_$("seasonBox");
  if (playCard && playCard.parentElement && seasonBox && seasonBox.parentElement) {
    // Place playCard right after the main title, before Season.
    const h2 = document.querySelector("h2");
    if (h2 && h2.parentElement) {
      h2.insertAdjacentElement("afterend", playCard);
    }
  }

  // Where to mount the shell: inside playCard.
  const mount = window.__AURION_$("playCard") || document.body;

  // Create shell once.
  let shell = window.__AURION_$("mainMapShell");
  if (!shell) {
    shell = document.createElement("div");
    shell.id = "mainMapShell";
    shell.className = "playerShell";

    const mapCol = document.createElement("div");
    mapCol.className = "playerMapCol";
    mapCol.id = "mainMapCol";

    const sideCol = document.createElement("div");
    sideCol.className = "playerSideCol";
    sideCol.id = "mainSideCol";

    shell.appendChild(mapCol);
    shell.appendChild(sideCol);

    // Insert shell at top of the Gameplay card.
    mount.insertBefore(shell, mount.firstChild);
  }

  const mapCol = window.__AURION_$("mainMapCol");
  const sideCol = window.__AURION_$("mainSideCol");
  if (!mapCol || !sideCol) return;

  // Move blocks into columns (idempotent).
  if (mapBlock.parentElement !== mapCol) mapCol.appendChild(mapBlock);
  if (homeBlock.parentElement !== sideCol) sideCol.appendChild(homeBlock);

  // In PLAY mode: remove everything marked as dev-only from the DOM.
  // Hiding is not enough: dev blocks may contain UX mines (e.g., session prompts) that should not exist publicly.
  if (_mode() !== "dev") {
    document.querySelectorAll('[data-dev-only="1"]').forEach(el => {
      try { el.remove(); } catch(e) { try { el.style.display = "none"; } catch(_) {} }
    });
  }

  // Also hide a few test-centric gameplay helpers that are not core player loop.
  ["deltaCard","villagesCard","happyPathCard","commandBuilderCard"].forEach(id => {
    const el = window.__AURION_$(id);
    if (el) el.style.display = "none";
  });

  // Move Season into the sidebar (small info, not the main surface).
  if (seasonBox) {
    const sideCol = window.__AURION_$("mainSideCol");
    if (sideCol && seasonBox.parentElement !== sideCol) sideCol.insertBefore(seasonBox, sideCol.firstChild);
  }

  // Ensure map is visible and first.
  try { mapBlock.scrollIntoView({ block: "start" }); } catch(e) {}
}


async function boot() {

  // Ensure local web play works even when opening :8098 directly (no token in URL / no Telegram).
  try {
    const desired = (document.getElementById("webNickInput") && document.getElementById("webNickInput").value) ? document.getElementById("webNickInput").value : "";
    await ensureWebGuestSession(desired);
  } catch (e) {
    console.warn("ensureWebGuestSession failed", e);
  }

  // Demo mode: deterministic 60s new-player flow.
  // Keeps server-side rules (occupancy, idempotency) as the source of truth.
  try {
    if (_qsBool("demo") || _qsBool("autostart")) {
      await runDemoNewPlayer60sFlow();
    }
  } catch(e) {
    // Fail-quiet: normal boot should still work.
  }
  // KROK 4: Install event listeners from ui_boot.js module
  try {
    if (window.__ui_boot_installEventListeners) window.__ui_boot_installEventListeners();
    if (window.__ui_boot_applyQueryModes) window.__ui_boot_applyQueryModes();
    if (window.__ui_boot_ensureOnclickGlobals) window.__ui_boot_ensureOnclickGlobals();
  } catch (e) {
    try { if (typeof uiDoctorLog === 'function') uiDoctorLog("core boot: installEventListeners failed: " + e); } catch (_) {}
  }
  
  // KROK 13.3: Apply mode visibility on boot
  try {
    if (typeof applyModeVisibility === 'function') applyModeVisibility();
  } catch(e) {
    try { if (typeof uiDoctorLog === 'function') uiDoctorLog("core boot: applyModeVisibility failed: " + e); } catch (_) {}
  }
  
  // optional assets (no-op if not present)
  try { await _applyBuildingIcons(); } catch(e) {}
  try { await _applyBuildCostHints(); } catch(e) {}
  const mode = _mode();
  if (mode === "register") {
    _show("registerCard", true);
    _show("playCard", false);
    _show("regStep1", true);
    _show("regStep2", false);
    _show("regStep3", false);
    return;
  }
  _show("registerCard", false);
  _show("playCard", true);
  
  // KROK 20: Auto-continue if session exists (1 klik = návrat do hry)
  let autoContinued = false;
  try {
    const pid = playerId();
    const r = await apiGet("/api/game/sessions?player_id=" + encodeURIComponent(pid));
    if (r && r.status === 200 && r.data && Array.isArray(r.data.items) && r.data.items.length > 0) {
      // Auto-continue with first session
      const firstSession = r.data.items[0];
      const sessionId = String(firstSession.session_id || "");
      if (sessionId) {
        try {
          window.localStorage.setItem("aurion_session_id", sessionId);
          await refreshAll();
          // KROK 20: Switch to Map and refresh
          try { travianTab('map'); } catch(e) {}
          try { await refreshMap(); } catch(e) {}
          try { if(typeof loadInbox === 'function') await loadInbox(); } catch(e) {}
          autoContinued = true;
        } catch(e) {
          if (typeof uiDoctorLog === 'function') uiDoctorLog("auto-continue failed: " + e);
        }
      }
    }
  } catch(e) {
    // Fail-quiet: continue with normal flow
  }
  
  // UI Game Mode: Sessions first (session login flow) - only if no auto-continue
  if (!autoContinued) {
    setTimeout(() => { try { bootSessionsFirst(); } catch(e){} }, 50);
  }
  
  await ensurePlayCenter();
  await refreshAll();

  // classic village-strategy: map is the main surface in PLAY mode.
  if (mode !== "dev") {
    try { _enablePlayerMapLayout(); } catch (e) {}
    // Ensure strategy layout is visible and active
    try {
      const travianRoot = window.__AURION_$('travianRoot');
      if (travianRoot) {
        travianRoot.style.display = '';
        // Setup strategy layout if not already done
        if (typeof setupTravianLayout === 'function' && !window.__travianLayoutApplied) {
          setupTravianLayout();
        }
      }
      // Hide beta open card and dev elements
      const betaOpen = window.__AURION_$('betaOpenCard');
      if (betaOpen) betaOpen.style.display = 'none';
      // Hide crash banner if no errors
      const crashBanner = window.__AURION_$('uiCrashBanner');
      if (crashBanner && !window.__hasErrors) {
        crashBanner.style.display = 'none';
      }
    } catch(e) {}
    // UI contract: the first visible surface in PLAY is Map, and Map must render.
    if (!autoContinued) {
      try { travianTab('map'); } catch (e) {}
      try { await refreshMap(); } catch (e) {}
    }
  }

  // Beta: auto-refresh inbox periodically (ticker runs in stack).
  // Clear any existing inbox interval
  if (window.__inboxInterval) {
    clearInterval(window.__inboxInterval);
    window.__inboxInterval = null;
  }
  window.__inboxInterval = setInterval(() => {
    try {
      if (document.hidden) return;
      if (UI_STATE.isRegMode) return;
      refreshInbox();
    } catch (e) {
      // ignore
    }
  }, mode === "dev" ? 2000 : 5000);
}

// auto-load
boot();
loadProposals();
// ------------------------------
// MVP PvP Attack Wizard

// -------------------------
// ALPHA: Hero v1
// -------------------------

async function loadHero() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/hero` : `/api/game/hero?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  show("heroOut", r);

  const createBtn = window.__AURION_$("heroCreateBtn");
  const copyBtn = window.__AURION_$("heroCopyBtn");
  const resetBtn = window.__AURION_$("heroResetBtn");

  let hero = null;
  if (r && r.status === 200 && r.data && r.data.exists && r.data.hero) hero = r.data.hero;

  window.__lastHero = hero;

  if (!hero) {
    if (createBtn) createBtn.disabled = _isWorldHardBlocked();
    if (copyBtn) { copyBtn.disabled = true; }
  } else {
    const hc = (hero.class || "").toLowerCase();
    if (hc) window.__AURION_$("heroClass").value = hc;
    if (createBtn) createBtn.disabled = true;
    if (copyBtn) { copyBtn.disabled = false; }
  }

  // Hero capacity + elite count (GEAR_TRANSFORM UX)
  try {
    const ms = window.__AURION_$("heroMiniStats");
    if (ms) {
      if (hero && r && r.data && (r.data.hero_capacity !== undefined)) {
        const cap = parseInt(r.data.hero_capacity||0,10) || 0;
        const elite = parseInt(r.data.elite_total||0,10) || 0;
        ms.innerText = `capacity: ${cap} • elite: ${elite}`;
      } else {
        ms.innerText = "capacity: — • elite: —";
      }
    }
  } catch(e) {}

  // DEV-only reset button visibility (best-effort)
  try {
    const dev = !!(window.__lastDoctorResponse && window.__lastDoctorResponse.data && window.__lastDoctorResponse.data.dev_mode);
    if (resetBtn) resetBtn.style.display = dev ? "" : "none";
  } catch(e) {}

  // Update expedition send gating based on hero fatigue (best-effort).
  try { renderTemplateMeta(); } catch(e) {}
}

async function createHero() {
  if (_isWorldHardBlocked()) {
    show("heroOut", {error: "World frozen. Hero commands disabled."});
    return;
  }
  const pid = playerId();
  const cls = (window.__AURION_$("heroClass").value || "warrior").trim().toLowerCase();
  const body = {
    player_id: pid,
    client_request_id: reqId("hero_create"),
    type: "HERO_CREATE",
    payload: { class: cls }
  };
  const r = await apiPost("/api/game/command", body);
  show("heroOut", r);
  // refresh hero state
  setTimeout(() => loadHero(), 300);
}

function copyHeroId() {
  const h = window.__lastHero;
  if (!h || !h.hero_id) { show("heroOut", {error:"no hero loaded"}); return; }
  copyToClipboard(h.hero_id);
}

async function devResetHero() {
  const pid = playerId();
  const r = await apiPost("/api/game/dev_reset_hero", { player_id: pid });
  show("heroOut", r);
  setTimeout(() => loadHero(), 300);
}

// ------------------------------
// Magic / Alchemy / Enchant v1
// ------------------------------

async function loadSpells() {
  const pid = playerId();
  const r = await apiPost("/api/game/spells", { player_id: pid });
  show("magicOut", r);
  if (!(r && r.status === 200 && r.data)) return;
  const d = r.data;
  const catalog = d.catalog || {};
  const alch = d.alchemy || {};

  // Fill spell select
  const spellSel = window.__AURION_$("spellKey");
  if (spellSel) {
    spellSel.innerHTML = "";
    for (const k of Object.keys(catalog).sort()) {
      const opt = document.createElement("option");
      opt.value = k;
      opt.textContent = k;
      spellSel.appendChild(opt);
    }
    if (!spellSel.options.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "(no spells)";
      spellSel.appendChild(opt);
    }
  }

  // Fill alchemy recipe select
  const alchSel = window.__AURION_$("alchemyRecipe");
  if (alchSel) {
    alchSel.innerHTML = "";
    for (const k of Object.keys(alch).sort()) {
      const spec = alch[k] || {};
      const out = spec.out_scroll || "";
      const ls = spec.learn_spell || "";
      const opt = document.createElement("option");
      opt.value = k;
      opt.textContent = `${k} -> ${out}${ls ? " (learn " + ls + ")" : ""}`;
      alchSel.appendChild(opt);
    }
    if (!alchSel.options.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "(no alchemy recipes)";
      alchSel.appendChild(opt);
    }
  }
}

async function setSpellLoadout() {
  if (_isWorldHardBlocked()) {
    show("magicOut", { error: "World frozen. Loadout disabled." });
    return;
  }
  const h = window.__lastHero;
  if (!h || !h.hero_id) {
    show("magicOut", { error: "Hero missing. Load/Create hero first." });
    return;
  }
  const raw = (window.__AURION_$("spellLoadout").value || "").trim();
  const parts = raw ? raw.split(",") : [];
  const loadout = [];
  const seen = new Set();
  for (const p of parts) {
    const k = String(p || "").trim();
    if (!k) continue;
    if (seen.has(k)) continue;
    loadout.push(k);
    seen.add(k);
    if (loadout.length >= 3) break;
  }
  const pid = playerId();
  const body = {
    player_id: pid,
    client_request_id: reqId("loadout"),
    type: "HERO_SET_SPELL_LOADOUT",
    payload: { hero_id: h.hero_id, loadout: loadout }
  };
  const r = await apiPost("/api/game/command", body);
  show("magicOut", r);
  setTimeout(() => loadHero(), 250);
}

async function alchemyCombine() {
  if (_isWorldHardBlocked()) {
    show("magicOut", { error: "World frozen. Alchemy disabled." });
    return;
  }
  const h = window.__lastHero;
  if (!h || !h.hero_id) {
    show("magicOut", { error: "Hero missing. Load/Create hero first." });
    return;
  }
  const recipe_key = (window.__AURION_$("alchemyRecipe").value || "").trim();
  if (!recipe_key) {
    show("magicOut", { error: "Missing recipe_key" });
    return;
  }
  const pid = playerId();
  const body = {
    player_id: pid,
    client_request_id: reqId("alchemy"),
    type: "ALCHEMY_COMBINE",
    payload: { hero_id: h.hero_id, recipe_key }
  };
  const r = await apiPost("/api/game/command", body);
  show("magicOut", r);
  setTimeout(() => loadHero(), 250);
}

async function castSpell() {
  if (_isWorldHardBlocked()) {
    show("magicOut", { error: "World frozen. Spell casting disabled." });
    return;
  }
  const h = window.__lastHero;
  if (!h || !h.hero_id) {
    show("magicOut", { error: "Hero missing. Load/Create hero first." });
    return;
  }
  const vid = (window.__AURION_$("spellVillage").value || "").trim();
  const spell_key = (window.__AURION_$("spellKey").value || "").trim();
  const tvid = (window.__AURION_$("spellTargetVillage").value || "").trim();
  if (!vid || !spell_key) {
    show("magicOut", { error: "Missing village_id or spell_key" });
    return;
  }
  const pid = playerId();
  const body = {
    player_id: pid,
    client_request_id: reqId("spell"),
    type: "SPELL_CAST",
    payload: { hero_id: h.hero_id, village_id: vid, spell_key: spell_key, target_village_id: tvid }
  };
  const r = await apiPost("/api/game/command", body);
  show("magicOut", r);
  setTimeout(() => loadHero(), 250);
}

async function enchantItem() {
  if (_isWorldHardBlocked()) {
    show("magicOut", { error: "World frozen. Enchant disabled." });
    return;
  }
  const h = window.__lastHero;
  if (!h || !h.hero_id) {
    show("magicOut", { error: "Hero missing. Load/Create hero first." });
    return;
  }
  const item_id = (window.__AURION_$("enchantItemId").value || "").trim();
  if (!item_id) {
    show("magicOut", { error: "Missing item_id" });
    return;
  }
  const pid = playerId();
  const body = {
    player_id: pid,
    client_request_id: reqId("enchant"),
    type: "ENCHANT_ITEM",
    payload: { hero_id: h.hero_id, item_id }
  };
  const r = await apiPost("/api/game/command", body);
  show("magicOut", r);
  setTimeout(() => loadHero(), 250);
}

// ------------------------------
// Forge / Blueprints (Crafting)
// ------------------------------

async function loadCraftingCatalog() {
  const r = await apiGet("/api/game/crafting");
  show("forgeOut", r);
  if (!(r && r.status === 200 && r.data)) return;
  window.__crafting = r.data;
  const hero = window.__lastHero;
  const sel = window.__AURION_$("forgeBlueprint");
  if (sel) {
    sel.innerHTML = "";
    const recipes = (r.data.recipes || {});
    const inv = (hero && Array.isArray(hero.inventory)) ? hero.inventory : [];
    // List only blueprints the hero actually has.
    const bps = new Set(inv.filter(x => x && x.type === "blueprint" && x.key).map(x => x.key));
    const keys = Object.keys(recipes).filter(k => bps.has(k)).sort();
    for (const k of keys) {
      const rec = recipes[k] || {};
      const out = rec.out || "";
      const opt = document.createElement("option");
      opt.value = k;
      opt.textContent = `${k} -> ${out}`;
      sel.appendChild(opt);
    }
    if (!sel.options.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "(no blueprints in inventory)";
      sel.appendChild(opt);
    }
  }
}

function _invCount(inv, type, key) {
  let t = 0;
  for (const it of (inv || [])) {
    if (!it || it.type !== type || it.key !== key) continue;
    t += (it.qty || 0);
  }
  return t;
}

async function forgeCraftSelected() {
  if (_isWorldHardBlocked()) {
    show("forgeOut", { error: "World frozen. Crafting disabled." });
    return;
  }
  const hero = window.__lastHero;
  if (!hero || !hero.hero_id) {
    show("forgeOut", { error: "Hero missing. Load/Create hero first." });
    return;
  }
  const vid = (window.__AURION_$("forgeVillage").value || "").trim();
  const bp = (window.__AURION_$("forgeBlueprint").value || "").trim();
  if (!vid || !bp) {
    show("forgeOut", { error: "Missing village_id or blueprint" });
    return;
  }
  const cat = window.__crafting || {};
  const recipes = cat.recipes || {};
  const rec = recipes[bp];
  if (!rec) {
    show("forgeOut", { error: "Recipe not found for blueprint", blueprint_key: bp });
    return;
  }
  const mats = rec.mats || {};
  // Pre-check inventory
  const inv = Array.isArray(hero.inventory) ? hero.inventory : [];
  for (const k of Object.keys(mats).sort()) {
    const need = mats[k] || 0;
    const have = _invCount(inv, "salvage", k);
    if (have < need) {
      show("forgeOut", { error: "Missing materials", missing: { key: k, need, have }, blueprint_key: bp });
      return;
    }
  }
  const pid = playerId();
  const body = {
    player_id: pid,
    client_request_id: reqId("craft"),
    type: "CRAFT_ITEM",
    payload: { hero_id: hero.hero_id, village_id: vid, blueprint_key: bp, materials: mats }
  };
  const r = await apiPost("/api/game/command", body);
  show("forgeOut", r);
  setTimeout(() => loadHero(), 250);
}

// ------------------------------
async function loadAttackTargets() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/state` : `/api/game/state?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);

  if (!(r && r.status === 200 && r.data)) {
    show("attackOut", r);
    return;
  }

  const s = r.data;
  const myVillage = (s.village && (s.village.id || s.village.village_id)) ? (s.village.id || s.village.village_id) : "";
  if (myVillage) window.__AURION_$("atkFrom").value = myVillage;

  const all = s.villages_all || [];
  const targets = Array.isArray(all) ? all : [];
  const sel = window.__AURION_$("atkTo");
  sel.innerHTML = "";

  for (const v of targets) {
    const vid = v.id || v.village_id || "";
    if (!vid || vid === myVillage) continue;
    const opt = document.createElement("option");
    opt.value = vid;
    opt.textContent = vid;
    sel.appendChild(opt);
  }
  if (!sel.options.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "(no targets found)";
    sel.appendChild(opt);
  }

  // Store status for protection UX
  window.__attackStatus = s;
  try { sel.onchange = () => updateAttackProtection(); } catch (e) {}
  updateAttackProtection();

  show("attackOut", {ok: true, myVillage, targets: sel.options.length});
}

function attackPreset(mode) {
  const s = window.__lastStatus || {};
  const troops = s.troops || {};
  const cur = Number(troops.militia || 0);
  let n = 1;
  if (mode === 'scout') {
    n = 1;
  } else if (mode === 'raid') {
    n = Math.min(10, Math.max(1, Math.floor(cur * 0.10)));
  } else if (mode === 'allin') {
    n = Math.max(1, cur);
  }
  window.__AURION_$('atkCount').value = String(n);
}


function updateAttackProtection() {
  const s = window.__attackStatus || null;
  const btn = window.__AURION_$("atkBtn");
  const out = window.__AURION_$("attackOut");
  if (!btn) return;
  btn.disabled = false;
  btn.title = "";

  if (!(s && s.world && typeof s.world.tick === "number")) return;
  const nowTick = Number(s.world.tick || 0);

  const sel = window.__AURION_$("atkTo");
  const toId = sel ? (sel.value || "").trim() : "";
  if (!toId) return;

  const all = Array.isArray(s.villages_all) ? s.villages_all : [];
  const v = all.find(x => (x && (x.id === toId || x.village_id === toId)));
  const until = v ? Number(v.newbie_protection_until_tick || 0) : 0;

  if (until && nowTick < until) {
    btn.disabled = true;
    btn.title = `Target protected until tick ${until}`;
    if (out) out.textContent = `Target protected until tick ${until}`;
  }
}
// B3: Wrapper for sendAttack (delegating to ui_pvp.js module)
async function sendAttack() {
  if (window.__ui_pvp_sendAttack) {
    return await window.__ui_pvp_sendAttack();
  }
  return await _sendAttackImpl();
}

async function _sendAttackImpl() {
  // C2: Visible error signals in critical paths + KROK 4: Doctor log
  try {
    const pid = playerId();
    const fromId = (window.__AURION_$("atkFrom").value || "").trim();
    const toId = (window.__AURION_$("atkTo").value || "").trim();
    const n = parseInt(window.__AURION_$("atkCount").value || "0", 10);

    if (!fromId || !toId || !(n > 0)) {
      show("attackOut", {error: "missing from/to/count"});
      betaToast("Attack: missing from/to/count");
      if (typeof uiDoctorLog === 'function') uiDoctorLog("sendAttack: missing from/to/count");
      return;
    }

    const body = {
      player_id: pid,
      type: "ATTACK",
      payload: {
        from_village_id: fromId,
        to_village_id: toId,
        militia: n
      }
    };

    if (typeof uiDoctorLog === 'function') uiDoctorLog(`sendAttack: POST /api/game/command ATTACK from=${fromId} to=${toId} militia=${n}`);
    const r = await apiPost("/api/game/command", body);
    if (typeof uiDoctorLog === 'function') uiDoctorLog(`sendAttack: response status=${r && r.status} error=${r && r.data && r.data.error || 'none'}`);
  
  // KROK 53: Show PvP error feedback with cooldown/newbie protection info
  if (r && r.status >= 400 && r.data) {
    const errorCode = r.data.error || r.data.reason || "";
    const errorMsg = humanError(errorCode) || errorCode;
    const cooldownUntil = r.data.cooldown_until_tick || r.data.payload?.cooldown_until_tick;
    const newbieUntil = r.data.newbie_protection_until_tick || r.data.payload?.newbie_protection_until_tick;
    const s = window.__lastStatus || null;
    const tickNow = s && s.world ? Number(s.world.tick || 0) : null;
    
    let feedback = {error: errorCode, message: errorMsg};
    if (cooldownUntil && tickNow !== null) {
      feedback.cooldown_until_tick = Number(cooldownUntil);
      feedback.cooldown_remaining = Math.max(0, Number(cooldownUntil) - tickNow);
    }
    if (newbieUntil && tickNow !== null) {
      feedback.newbie_protection_until_tick = Number(newbieUntil);
      feedback.newbie_protection_remaining = Math.max(0, Number(newbieUntil) - tickNow);
    }
    show("attackOut", feedback);
    return;
  }
  
  // UX: after submit, keep refreshing reports briefly so the player sees the outcome.
  const s = window.__lastStatus || null;
  const tickNow = s && s.world ? Number(s.world.tick || 0) : null;
  const ttt = s && s.world ? Number(s.world.travel_time_ticks || 0) : 0;
  if (tickNow !== null && ttt > 0) {
    show("attackOut", {submitted:true, from: fromId, to: toId, militia:n, current_tick: tickNow, expected_resolve_tick: tickNow + ttt});
  } else {
    show("attackOut", {submitted:true, from: fromId, to: toId, militia:n, api: r});
  }

  // KROK 6: Auto-open report + replay after first attack (using API, not DOM regex)
  let tries = 0;
  let firstReportId = null;
  const iv = setInterval(async () => {
    if (document.hidden) return;
    if (UI_STATE && UI_STATE.net && Number(UI_STATE.net.inflight_count || 0) > 0) return;
    tries += 1;
    await loadReports(false);
    
    if (!firstReportId && tries >= 2) {
      try {
        // KROK 6: Use API instead of DOM regex
        const pid = playerId();
        const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
        const listUrl = hasInit ? `/api/game/reports` : `/api/game/reports?player_id=${encodeURIComponent(pid)}`;
        const rr = await apiGet(listUrl);
        
        if (rr && rr.status === 200 && rr.data && Array.isArray(rr.data.reports)) {
          const battleReport = rr.data.reports.find(x => typeof x === "string" && x.startsWith("battle_"));
          if (battleReport) {
            firstReportId = battleReport;
            await openReportById(battleReport);
            try {
              if (typeof loadReplay === 'function') {
                await loadReplay();
              }
            } catch(e) {
              betaToast("Failed to load replay: " + e);
            }
            try { travianTab("reports"); } catch(e) {}
          }
        }
      } catch(e) {
        betaToast("Failed to auto-open report: " + e);
        if (typeof uiDoctorLog === 'function') uiDoctorLog("_sendAttackImpl: auto-open report failed: " + e);
      }
    }
    
    if (tries >= 6) clearInterval(iv);
  }, 1500);
  
  return;
  } catch (e) {
    // C2: Visible error signals in critical paths
    try { show("attackOut", { error: String(e) }); } catch (_) {}
    try { betaToast("Attack error: " + e); } catch (_) {}
    try { if (typeof uiDoctorLog === 'function') uiDoctorLog("_sendAttackImpl: exception: " + e); } catch (_) {}
    return;
  }
}

// ------------------------------
// Determinism badge (debug)
// ------------------------------
async function loadDeterminismBadge() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/state` : `/api/game/state?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);

  const el = window.__AURION_$("detBadge");
  if (!el) return;
  if (!(r && r.status === 200 && r.data)) {
    el.innerHTML = "<i>Failed to load status.</i>";
    return;
  }
  const s = r.data || {};
  const w = s.world || {};
  const tick = w.tick ?? "";
  const seed = w.seed ?? "";
  const frozen = w.frozen ?? "";
  const proof = w.proof_hash ?? "";

  el.innerHTML = `
    <div><b>tick</b>: <code>${escapeHtml(String(tick))}</code></div>
    <div><b>seed</b>: <code>${escapeHtml(String(seed))}</code></div>
    <div><b>frozen</b>: <code>${escapeHtml(String(frozen))}</code></div>
    <div><b>proof</b>: <code>${escapeHtml(String(proof))}</code></div>
  `;
}

// A2: Helper function to wait for ticks (not wall-clock seconds)
async function waitTicks(delta, maxPolls = 30) {
  await loadStatus();
  const startState = window.__lastStatus || {};
  const startTick = Number((startState.world && startState.world.tick) || 0);
  if (startTick === 0) throw new Error("Cannot wait ticks: no world tick available");
  
  for (let i = 0; i < maxPolls; i++) {
    await loadStatus();
    const currentState = window.__lastStatus || {};
    const currentTick = Number((currentState.world && currentState.world.tick) || 0);
    if (currentTick - startTick >= delta) {
      return currentTick;
    }
    await new Promise(r => setTimeout(r, 1000)); // Poll every 1s
  }
  throw new Error(`Tick wait timeout: waited ${maxPolls} polls for ${delta} ticks`);
}

// D2: "60 sekund nový hráč" jako tvrdý skript s viditelným stavem
async function demoNewPlayer60s() {
  const out = window.__AURION_$("betaStartOut");
  if (!out) return;
  
  const steps = [
    { num: 1, name: "Start session", fn: async () => {
      const r = await fetch(apiBase() + "/api/game/session/start", {
        method: "POST",
        headers: Object.assign({"Content-Type":"application/json"}, authHeaders()),
        body: JSON.stringify({ client: "web", version: (window.RELEASE_LABEL||"").toString() || null, desired_name: null })
      });
      const j = await r.json();
    try { window.__AURION_ONB_ADV_INFLIGHT = false; } catch(e) {}
    if (!r.ok) throw new Error("Session start failed: " + JSON.stringify(j));
      try {
        window.localStorage.setItem("aurion.last_player_id", String(j.player_id||""));
        window.localStorage.setItem("aurion.last_session_stamp", String(Date.now()));
        if (j && j.session_token) window.localStorage.setItem("aurion_session_token", String(j.session_token));
      } catch(e) {}
      {
        const el = window.__AURION_$("playerIdBox");
        if (el) el.innerText = playerId();
      }
      return j;
    }},
    { num: 2, name: "Spawn village", fn: async () => {
      await loadStatus();
      const s = window.__lastStatus || {};
      if (!s.village_id) {
        // A2: Wait for village to be created (wait up to 10 ticks)
        await waitTicks(10, 30);
        await loadStatus();
        const s2 = window.__lastStatus || {};
        if (!s2.village_id) throw new Error("Village not created after waiting");
        return s2;
      }
      return s;
    }},
    { num: 3, name: "Build farm", fn: async () => {
      await loadStatus();
      const s = window.__lastStatus || {};
      const villageId = s.village_id || (s.village && s.village.id);
      if (!villageId) throw new Error("No village ID");
      const r = await apiPost("/api/game/command", {
        player_id: playerId(),
        client_request_id: reqId("demo_build_farm"),
        tick: Number((s.world && s.world.tick) || 0),
        type: "BUILD",
        payload: { village_id: villageId, building: "farm", level: 1 }
      });
      if (!r || r.status !== 200) throw new Error("Build farm failed: " + JSON.stringify(r));
      return r;
    }},
    { num: 4, name: "Train 10 militia", fn: async () => {
      await loadStatus();
      const s = window.__lastStatus || {};
      const villageId = s.village_id || (s.village && s.village.id);
      if (!villageId) throw new Error("No village ID");
      const r = await apiPost("/api/game/command", {
        player_id: playerId(),
        client_request_id: reqId("demo_train_militia"),
        tick: Number((s.world && s.world.tick) || 0),
        type: "TRAIN",
        payload: { village_id: villageId, unit: "militia", count: 10 }
      });
      if (!r || r.status !== 200) throw new Error("Train militia failed: " + JSON.stringify(r));
      // A2: Wait for training to complete (wait 3 ticks, not seconds)
      await waitTicks(3, 20);
      return r;
    }},
    { num: 5, name: "Attack NPC T1", fn: async () => {
      await loadStatus();
      const s = window.__lastStatus || {};
      const villageId = s.village_id || (s.village && s.village.id);
      if (!villageId) throw new Error("No village ID");
      
      // Find NPC T1 village
      const allVillages = s.villages_all || [];
      const npcVillage = allVillages.find(v => v && v.npc && v.npc.tier === "1");
      if (!npcVillage) throw new Error("No NPC T1 village found");
      const npcVillageId = npcVillage.id || npcVillage.village_id;
      
      const r = await apiPost("/api/game/command", {
        player_id: playerId(),
        client_request_id: reqId("demo_attack_npc"),
        tick: Number((s.world && s.world.tick) || 0),
        type: "ATTACK",
        payload: { from_village_id: villageId, to_village_id: npcVillageId, troops: { militia: 10 } }
      });
      if (!r || r.status !== 200) throw new Error("Attack failed: " + JSON.stringify(r));
      
      // A2: Wait for battle to resolve (wait 5 ticks, not seconds)
      await waitTicks(5, 30);
      return r;
    }},
    { num: 6, name: "Open report + replay", fn: async () => {
      // KROK 2: Use API instead of regex on DOM text
      const pid = playerId();
      const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
      const listUrl = hasInit ? `/api/game/reports` : `/api/game/reports?player_id=${encodeURIComponent(pid)}`;
      const r = await apiGet(listUrl);
      
      if (!(r && r.status === 200 && r.data && Array.isArray(r.data.reports))) {
        throw new Error("Failed to load reports: " + JSON.stringify(r));
      }
      
      // Find first battle report
      const battleReport = r.data.reports.find(fname => typeof fname === "string" && fname.startsWith("battle_"));
      if (!battleReport) {
        throw new Error("No battle report found in reports list");
      }
      
      await openReportById(battleReport);
      try {
        if (typeof loadReplay === 'function') {
          await loadReplay();
        }
      } catch(e) {
        betaToast("Failed to load replay: " + e);
      }
      try { travianTab("reports"); } catch(e) {}
      return { reportId: battleReport };
    }}
  ];
  
  try {
    if (typeof uiDoctorHeader === 'function') uiDoctorHeader("demoNewPlayer60s");
    for (const step of steps) {
      out.innerText = `Step ${step.num}/6: ${step.name}...`;
      if (typeof uiDoctorKV === 'function') uiDoctorKV(`step_${step.num}_start`, step.name);
      try {
        await step.fn();
        if (typeof uiDoctorKV === 'function') uiDoctorKV(`step_${step.num}_result`, "success");
      } catch (e) {
        out.innerText = `ERROR at Step ${step.num}/6 (${step.name}): ${e.message || e}`;
        betaToast(`Demo failed at step ${step.num}: ${step.name}`);
        if (typeof uiDoctorKV === 'function') {
          uiDoctorKV(`step_${step.num}_result`, "FAIL");
          uiDoctorKV(`step_${step.num}_error`, String(e.message || e).substring(0, 100));
          if (e.stack) uiDoctorKV(`step_${step.num}_stack`, String(e.stack).split('\n')[0]);
        }
        return;
      }
    }
    out.innerText = "Demo complete! Welcome to Aurion.";
    betaToast("Demo complete! Check Reports tab.");
    if (typeof uiDoctorKV === 'function') uiDoctorKV("result", "complete");
    await loadStatus();
    travianTab("village");
  } catch (e) {
    out.innerText = "ERROR: " + e;
    betaToast("Demo failed: " + e);
    if (typeof uiDoctorKV === 'function') {
      uiDoctorKV("error", String(e).substring(0, 100));
      if (e.stack) uiDoctorKV("stack", String(e.stack).split('\n')[0]);
    }
  }
}

async function demoNewPlayer() {
  const out = window.__AURION_$("betaStartOut");
  const pid = playerId();
  out.innerText = "Running Demo: New Player (60s)...";
  try {
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit 
      ? `/api/game/demo_new_player` 
      : `/api/game/demo_new_player?player_id=${encodeURIComponent(pid)}`;
    const r = await fetch(apiBase() + url, { headers: authHeaders() });
    const j = await r.json();
    if (!r.ok) {
      out.innerText = "ERROR: " + JSON.stringify(j);
      return;
    }
    out.innerText = "Demo complete: " + JSON.stringify(j);
    
    // Refresh status
    setTimeout(async () => {
      await loadStatus();
      // Open Reports tab
      const reportsTab = window.__AURION_$("reportsTab");
      if (reportsTab) reportsTab.click();
      
      // Load reports and auto-open the generated report
      await loadReports(false);
      
      // Auto-open report and replay
      if (j.report_id) {
        await openReportById(j.report_id);
      }
    }, 800);
  } catch (e) {
    out.innerText = "ERROR: " + e;
  }
}

// KROK 34: Two-player playtest
async function twoPlayerPlaytest() {
  const out = window.__AURION_$("betaStartOut");
  if (!out) return;
  out.innerText = "Running Two-Player Playtest...";
  
  try {
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const p1 = "playtest_p1";
    const p2 = "playtest_p2";
    
    // Step 1: Create p1 and p2
    out.innerText = "Creating players p1 and p2...";
    const url1 = hasInit ? `/api/game/demo_new_player?player_id=${encodeURIComponent(p1)}` : `/api/game/demo_new_player?player_id=${encodeURIComponent(p1)}`;
    const url2 = hasInit ? `/api/game/demo_new_player?player_id=${encodeURIComponent(p2)}` : `/api/game/demo_new_player?player_id=${encodeURIComponent(p2)}`;
    
    const r1 = await fetch(apiBase() + url1, { headers: authHeaders() });
    const j1 = await r1.json();
    if (!r1.ok) {
      out.innerText = "ERROR creating p1: " + JSON.stringify(j1);
      return;
    }
    
    const r2 = await fetch(apiBase() + url2, { headers: authHeaders() });
    const j2 = await r2.json();
    if (!r2.ok) {
      out.innerText = "ERROR creating p2: " + JSON.stringify(j2);
      return;
    }
    
    // Step 2: p1 creates alliance
    out.innerText = "p1 creating alliance...";
    const alUrl = hasInit ? `/api/game/alliance/create` : `/api/game/alliance/create?player_id=${encodeURIComponent(p1)}`;
    const alR = await fetch(apiBase() + alUrl, {
      method: 'POST',
      headers: Object.assign({'Content-Type':'application/json'}, authHeaders()),
      body: JSON.stringify({player_id: p1, tag: "TEST", name: "Test Alliance", client_request_id: reqId('al_create_test')})
    });
    const alJ = await alR.json();
    const allianceTag = alJ.tag || "TEST";
    
    // Step 3: p2 joins alliance
    out.innerText = "p2 joining alliance...";
    const joinUrl = hasInit ? `/api/game/alliance/join` : `/api/game/alliance/join?player_id=${encodeURIComponent(p2)}`;
    await fetch(apiBase() + joinUrl, {
      method: 'POST',
      headers: Object.assign({'Content-Type':'application/json'}, authHeaders()),
      body: JSON.stringify({player_id: p2, tag: allianceTag, client_request_id: reqId('al_join_test')})
    });
    
    // Step 4: p1 creates market offer
    out.innerText = "p1 creating market offer...";
    const mkUrl = hasInit ? `/api/game/market/create_offer` : `/api/game/market/create_offer?player_id=${encodeURIComponent(p1)}`;
    const mkR = await fetch(apiBase() + mkUrl, {
      method: 'POST',
      headers: Object.assign({'Content-Type':'application/json'}, authHeaders()),
      body: JSON.stringify({player_id: p1, give: {wood: 100}, get: {clay: 100}, client_request_id: reqId('mk_create_test')})
    });
    const mkJ = await mkR.json();
    const offerId = mkJ.offer_id;
    
    // Step 5: p2 accepts offer
    if (offerId) {
      out.innerText = "p2 accepting market offer...";
      const acceptUrl = hasInit ? `/api/game/market/accept_offer` : `/api/game/market/accept_offer?player_id=${encodeURIComponent(p2)}`;
      await fetch(apiBase() + acceptUrl, {
        method: 'POST',
        headers: Object.assign({'Content-Type':'application/json'}, authHeaders()),
        body: JSON.stringify({player_id: p2, offer_id: offerId, client_request_id: reqId('mk_accept_test')})
      });
    }
    
    // Step 6: p1 attacks p2 or NPC (KROK 36: Fix ATTACK payload schema)
    out.innerText = "p1 attacking...";
    const p1VillageId = j1.village_id || j1.vid || "";
    const p2VillageId = j2.village_id || j2.vid || "npc_1";
    if (!p1VillageId) {
      out.innerText = "ERROR: p1 has no village_id";
      return;
    }
    
    const attackUrl = hasInit ? `/api/game/command` : `/api/game/command?player_id=${encodeURIComponent(p1)}`;
    const attackR = await fetch(apiBase() + attackUrl, {
      method: 'POST',
      headers: Object.assign({'Content-Type':'application/json'}, authHeaders()),
      body: JSON.stringify({
        player_id: p1,
        type: "ATTACK",
        payload: {
          from_village_id: p1VillageId,
          to_village_id: p2VillageId,
          troops: {militia: 3}
        },
        client_request_id: reqId('attack_test')
      })
    });
    const attackJ = await attackR.json();
    
    // KROK 36: Wait loop for report
    out.innerText = "Waiting for battle report...";
    let reportFound = false;
    for (let i = 0; i < 6; i++) {
      await new Promise(r => setTimeout(r, 1500));
      try {
        const reportsUrl = hasInit ? `/api/game/reports?player_id=${encodeURIComponent(p1)}` : `/api/game/reports?player_id=${encodeURIComponent(p1)}`;
        const reportsR = await fetch(apiBase() + reportsUrl, { headers: authHeaders() });
        const reportsJ = await reportsR.json();
        const reports = Array.isArray(reportsJ.items) ? reportsJ.items : (Array.isArray(reportsJ.reports) ? reportsJ.reports : []);
        if (reports.length > 0) {
          const latestReport = reports[0];
          const reportId = latestReport.battle_id || latestReport.id || latestReport.report_id || "";
          if (reportId) {
            reportFound = true;
            out.innerText = "✓ Two-player playtest complete! Battle report generated.";
            betaToast("Two-player playtest complete");
            
            // Auto-open report and replay
            setTimeout(async () => {
              await refreshAll();
              await loadLeaderboard();
              travianTab('reports');
              await openReportById(reportId);
            }, 500);
            return;
          }
        }
      } catch (e) {
        // Continue waiting
      }
    }
    
    if (!reportFound) {
      out.innerText = "⚠ Playtest complete, but report not found yet. Check Reports tab.";
      betaToast("Playtest complete (report may be delayed)");
    }
    
    // Refresh UI
    setTimeout(async () => {
      await refreshAll();
      await loadLeaderboard();
    }, 1000);
    
  } catch (e) {
    out.innerText = "ERROR: " + e;
    betaToast("Playtest failed: " + e);
  }
}

async function devSeedDemo(silent=false) {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/dev_seed_demo` : `/api/game/dev_seed_demo?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  show("detBadge", (r && r.status === 200) ? "Seeded demo world." : r);
  // Refresh status + reports shortly after seeding.
  setTimeout(() => { loadDeterminismBadge(); loadReports(false); }, 800);
}


async function devLoadBalance() {
  const r = await apiGet("/api/game/dev_balance");
  if (r && r.status === 200 && r.data && r.data.data) {
    window.__AURION_$("balanceBox").value = JSON.stringify(r.data.data, null, 2);
    show("balanceOut", {ok: true, path: r.data.path});
    updateBalanceHash();
} else {
    show("balanceOut", r);
  }
}

function validateBalanceObject(obj) {
  const required = [
    "resource_rate_per_tick",
    "resource_cap",
    "travel_time_ticks",
    "loot_percent",
    "max_loot_percent",
    "newbie_shield_ticks",
    "attack_cooldown_ticks",
    "tick_interval_seconds",
  ];
  for (const k of required) {
    if (!(k in obj)) return {ok: false, detail: `missing key: ${k}`};
  }
  const num = (x) => (typeof x === "number" ? x : Number(x));
  const rr = num(obj.resource_rate_per_tick);
  const rc = num(obj.resource_cap);
  const tt = Math.trunc(num(obj.travel_time_ticks));
  const lp = num(obj.loot_percent);
  const mlp = num(obj.max_loot_percent);
  const ns = Math.trunc(num(obj.newbie_shield_ticks));
  const cd = Math.trunc(num(obj.attack_cooldown_ticks));
  const ti = num(obj.tick_interval_seconds);

  if (![rr, rc, tt, lp, mlp, ns, cd, ti].every((v) => Number.isFinite(v))) {
    return {ok: false, detail: "one or more numeric fields are not numbers"};
  }
  if (rr < 0 || rc < 0) return {ok: false, detail: "resource_rate_per_tick/resource_cap must be >= 0"};
  if (tt < 0) return {ok: false, detail: "travel_time_ticks must be >= 0"};
  if (!(lp >= 0 && lp <= 1)) return {ok: false, detail: "loot_percent must be in [0,1]"};
  if (!(mlp >= 0 && mlp <= 1)) return {ok: false, detail: "max_loot_percent must be in [0,1]"};
  if (mlp < lp) return {ok: false, detail: "max_loot_percent must be >= loot_percent"};
  if (ns < 0 || cd < 0) return {ok: false, detail: "newbie_shield_ticks/attack_cooldown_ticks must be >= 0"};
  if (ti <= 0) return {ok: false, detail: "tick_interval_seconds must be > 0"};
  return {ok: true};
}

function readBalanceBox() {
  let obj = null;
  try {
    obj = JSON.parse(window.__AURION_$("balanceBox").value || "{}");
  } catch (e) {
    return {ok: false, error: {error: "invalid json", detail: String(e)}};
  }
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
    return {ok: false, error: {error: "balance must be a JSON object"}};
  }
  const v = validateBalanceObject(obj);
  if (!v.ok) return {ok: false, error: {error: "invalid balance", detail: v.detail}};
  return {ok: true, obj};
}

async function devSaveBalance() {
  const r0 = readBalanceBox();
  if (!r0.ok) {
    show("balanceOut", r0.error);
    return;
  }
  const r = await apiPost("/api/game/dev_balance", {data: r0.obj});
  show("balanceOut", r);
}

async function devLoadProfile(slot) {
  const r = await apiGet(`/api/game/dev_balance_profile?slot=${encodeURIComponent(slot)}`);
  if (r && r.status === 200 && r.data && r.data.data) {
    window.__AURION_$("balanceBox").value = JSON.stringify(r.data.data, null, 2);
    show("balanceOut", {ok: true, slot: r.data.slot, path: r.data.path});
    updateBalanceHash();
} else {
    show("balanceOut", r);
  }
}

async function devSaveProfile(slot) {
  const r0 = readBalanceBox();
  if (!r0.ok) {
    show("balanceOut", r0.error);
    return;
  }
  const r = await apiPost(`/api/game/dev_balance_profile?slot=${encodeURIComponent(slot)}`, {data: r0.obj});
  show("balanceOut", r);
}

async function devExportBalance() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? "/api/game/dev_balance_export" : `/api/game/dev_balance_export?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  if (!(r && r.status === 200 && r.data)) {
    show("balanceOut", r);
    return;
  }
  const blob = new Blob([JSON.stringify(r.data, null, 2)], {type: "application/json"});
  const a = document.createElement("a");
  const ts = new Date().toISOString().replace(/[:.]/g, "-");
  a.href = URL.createObjectURL(blob);
  a.download = `aurion_balance_export_${ts}.json`;
  a.click();
  URL.revokeObjectURL(a.href);
  show("balanceOut", {ok: true, exported: true, meta: r.data.meta || {}});
}

async function devCopyExportString() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? "/api/game/dev_balance_export" : `/api/game/dev_balance_export?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  if (!(r && r.status === 200 && r.data)) {
    show("balanceOut", r);
    return;
  }
  const payload = JSON.stringify(r.data);
  const b64 = btoa(unescape(encodeURIComponent(payload)));
  const share = `AURION_BALANCE_V1:${b64}`;
  try {
    await navigator.clipboard.writeText(share);
    show("balanceOut", {ok: true, copied: true, kind: "share_string", bytes: payload.length, meta: r.data.meta || {}});
  } catch (e) {
    show("balanceOut", {ok: false, error: "clipboard_failed", detail: String(e), share});
  }
}

async function devImportShareString() {
  const el = window.__AURION_$("balanceShareIn");
  const box = window.__AURION_$("balanceBox");
  if (!el || !box) return;
  const raw = (el.value || "").trim();
  if (!raw) { show("balanceOut", {error: "paste share string first"}); return; }

  let obj = null;
  try {
    if (raw.startsWith("AURION_BALANCE_V1:")) {
      const b64 = raw.slice("AURION_BALANCE_V1:".length);
      const jsonText = decodeURIComponent(escape(atob(b64)));
      obj = JSON.parse(jsonText);
    } else if (raw.startsWith("{")) {
      obj = JSON.parse(raw);
    } else {
      // try base64 plain
      const jsonText = decodeURIComponent(escape(atob(raw)));
      obj = JSON.parse(jsonText);
    }
  } catch (e) {
    show("balanceOut", {error: "invalid_share_string", detail: String(e)});
    return;
  }

  // Accept either {meta,balance} export or direct balance dict
  const bal = (obj && obj.balance && typeof obj.balance === "object") ? obj.balance
            : (obj && obj.data && typeof obj.data === "object") ? obj.data
            : (obj && typeof obj === "object") ? obj
            : null;

  if (!bal) { show("balanceOut", {error: "no_balance_in_payload"}); return; }

  const v = validateBalanceObject(bal);
  if (!v.ok) { show("balanceOut", {error: "validate_failed", detail: v.detail}); return; }

  box.value = JSON.stringify(bal, null, 2);
  await updateBalanceHash();
  show("balanceOut", {ok: true, imported: true, meta: obj.meta || {}});
}

async function updateBalanceHash() {
  const el = window.__AURION_$("balanceHash");
  const box = window.__AURION_$("balanceBox");
  if (!el || !box) return;
  const txt = (box.value || "").trim();
  if (!txt) { el.textContent = "hash: (n/a)"; return; }
  try {
    const h = await sha256Hex(txt);
    el.textContent = `hash: ${h}`;
  } catch (e) {
    el.textContent = "hash: (sha256 unavailable)";
  }
}

async function devImportBalanceFile(file) {
  if (!file) return;
  const text = await file.text();
  let obj = null;
  try {
    obj = JSON.parse(text);
  } catch (e) {
    show("balanceOut", {error: "invalid json", detail: String(e)});
    return;
  }
  // Accept bundle: {balance:{...}} or raw object.
  const bal = (obj && typeof obj === "object" && obj.balance && typeof obj.balance === "object") ? obj.balance : obj;
  if (!bal || typeof bal !== "object" || Array.isArray(bal)) {
    show("balanceOut", {error: "invalid import", detail: "expected JSON object or {balance:{...}}"});
    return;
  }
  const v = validateBalanceObject(bal);
  if (!v.ok) {
    show("balanceOut", {error: "invalid balance", detail: v.detail});
    return;
  }
  window.__AURION_$("balanceBox").value = JSON.stringify(bal, null, 2);
  show("balanceOut", {ok: true, imported_to_editor: true});
}

async function devResetBalance() {
  await devLoadBalance();
}

async function openBattleReport(battleId) {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  if (!battleId) return;
  const url = hasInit
    ? `/api/game/reports/${encodeURIComponent(battleId)}`
    : `/api/game/reports/${encodeURIComponent(battleId)}?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  show("reportsOut", r);

  // Auto-select replay if present
  try {
    const rep = (r && r.data) ? r.data : null;
    const replayRef = (rep && rep.replay_ref) ? rep.replay_ref : ((rep && rep.report && rep.report.replay_ref) ? rep.report.replay_ref : null);
    if (replayRef && replayRef.path) {
      window.__AURION_$("replayId").value = replayRef.path;
      window.__lastReplaySha = replayRef.sha256 || replayRef.sha || "";
    } else {
      window.__AURION_$("replayId").value = battleId;
      window.__lastReplaySha = "";
    }
  } catch (e) {}
}

async function openBattleReplay(battleId) {
  await openBattleReport(battleId);
  await loadReplay();
}


async function dailyRitual() {
  const out = window.__AURION_$("ritualOut");
  const steps = [];
  const start = Date.now();

  function setLamp(level, msg) {
    if (!out) return;
    const color = level === "OK" ? "#1b5e20" : (level === "WARN" ? "#7a5c00" : "#b00020");
    out.innerHTML = `<b style="color:${color}">${escapeHtml(level)}</b> <span style="opacity:.85;">${escapeHtml(msg)}</span>`;
  }

  try {
    setLamp("WARN", "Running doctor…");
    const d = await runDoctor(true);
    steps.push({step:"doctor", ok: !!(d && d.status === 200), data: d});
    const okDoctor = _doctorIsOk(d);
    setLamp(okDoctor ? "OK" : "WARN", okDoctor ? "Doctor OK" : "Doctor warns");

    setLamp("WARN", "Seeding demo…");
    const sd = await devSeedDemo(true);
    steps.push({step:"seed_demo", ok: !!(sd && sd.status === 200), data: sd});

    setLamp("WARN", "Refreshing home/status…");
    await loadVillageHome();
    await loadDeterminismBadge();
    steps.push({step:"status", ok: true});

    setLamp("WARN", "Loading feed…");
    await refreshFeed();
    steps.push({step:"feed", ok: true});

    setLamp("WARN", "Loading reports…");
    await loadReports(false);
    steps.push({step:"reports", ok: true});

    const ms = Date.now() - start;
    const level = okDoctor ? "OK" : "WARN";
    setLamp(level, `Daily ritual done in ${ms}ms`);
    window.__lastDailyRitual = {ms, steps};
  } catch (e) {
    setLamp("FAIL", `Ritual failed: ${String(e)}`);
    window.__lastDailyRitual = {error: String(e), steps};
  }
}

async function alphaRitual() {
  // One-click PvE smoke (DEV): doctor -> seed -> hero -> send ruins_01 -> wait arrived -> start -> choose
  const out = (msg) => show("ritualOut", msg);
  out({phase:"doctor"});
  await runDoctor(true);
  out({phase:"seed"});
  await devSeedDemo(true);
  out({phase:"hero"});
  await loadHero();
  const h = window.__lastHero;
  if (!h || !h.hero_id) {
    await createHero();
    await loadHero();
  }
  out({phase:"send_expedition"});
  await sendExpedition("ruins_01");

  // Poll feed for ARRIVED then auto-start + choose first choice
  let tries = 0;
  const iv = setInterval(async () => {
    if (document.hidden) return;
    if (UI_STATE && UI_STATE.net && Number(UI_STATE.net.inflight_count || 0) > 0) return;
    tries += 1;
    const fr = await refreshFeed();
    const items = (fr && fr.data && Array.isArray(fr.data.events)) ? fr.data.events : [];
    const arrived = items.some(e => e && e.type === "EXPEDITION_ARRIVED");
    if (arrived || tries >= 10) {
      clearInterval(iv);
      out({phase:"start"});
      await loadExpeditions();
      await startExpedition();
      // auto choose first rendered choice (click first button if present)
      const el = window.__AURION_$("expChoices");
      const btn = el ? el.querySelector("button") : null;
      if (btn) btn.click();
      out({phase:"done"});
    }
  }, 1500);
}

function _doctorIsOk(r) {
  try {
    const d = (r && r.data) ? r.data : null;
    if (!d) return false;
    if (d.frozen) return false;
    if (d.proof_present === false) return false;
    if (d.tick_stalled) return false;
    if (d.invariants_ok === false) return false;
    return true;
  } catch (e) { return false; }
}

function renderWorldGateFromDoctor(r) {
  const el = window.__AURION_$("worldGate");
  if (!el) return;
  let level = "WARN";
  let text = "WORLD: unknown";
  try {
    const d = (r && r.data) ? r.data : null;
    if (!d) throw new Error("no data");
    if (d.frozen) { level = "FAIL"; text = "WORLD: FROZEN"; }
    else if (d.proof_present === false) { level = "FAIL"; text = "WORLD: PROOF MISSING"; }
    else if (d.tick_stalled) { level = "WARN"; text = "WORLD: TICK STALLED"; }
    else if (d.invariants_ok === false) { level = "FAIL"; text = "WORLD: INVARIANTS"; }
    else { level = "OK"; text = "WORLD: OK"; }
  } catch (e) {}
  const bg = level === "OK" ? "#e8f5e9" : (level === "WARN" ? "#fff8e1" : "#ffebee");
  const color = level === "OK" ? "#1b5e20" : (level === "WARN" ? "#7a5c00" : "#b00020");
  el.style.background = bg;
  el.style.border = `1px solid ${color}`;
  el.style.color = color;
  el.textContent = text;
}

async function copyDoctorReport() {
  const r = window.__lastDoctorResponse || null;
  const payload = r ? JSON.stringify(r.data || r, null, 2) : "(no doctor report yet)";
  try {
    await navigator.clipboard.writeText(payload);
    alert("Doctor report copied.");
  } catch (e) {
    // fallback: show in doctorOut
    show("doctorOut", {error:"clipboard failed", detail:String(e), report: payload});
  }
}

async function runDoctor(silent=false) {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/doctor` : `/api/game/doctor?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  // show in a dedicated box if exists, else reuse statusOut
  if (window.__AURION_$("doctorOut")) show("doctorOut", r);
  else show("statusOut", r);
  window.__lastDoctorResponse = r;
  try { renderWorldGateFromDoctor(r); } catch (e) {}
  if (!silent) {
    if (window.__AURION_$("doctorOut")) show("doctorOut", r);
    else show("statusOut", r);
  }
  return r;
}

function balancePreset(name) {
  // UI-only preset setter (DEV): fills editor with a safe baseline.
  const curTxt = (window.__AURION_$("balanceBox") && window.__AURION_$("balanceBox").value) ? window.__AURION_$("balanceBox").value : "{}";
  let base = {};
  try { base = JSON.parse(curTxt); } catch (e) { base = {}; }

  const presets = {
    fast_dev: {
      tick_interval_seconds: 1,
      travel_time_ticks: 1,
      resource_rate_per_tick: {wood: 80, clay: 80, iron: 80, food: 40},
      resource_cap: {wood: 5000, clay: 5000, iron: 5000, food: 2500},
      loot_percent: 0.25,
      max_loot_percent: 0.35,
      newbie_shield_ticks: 10,
      attack_cooldown_ticks: 2
    },
    slow_travian: {
      tick_interval_seconds: 60,
      travel_time_ticks: 6,
      resource_rate_per_tick: {wood: 4, clay: 4, iron: 4, food: 2},
      resource_cap: {wood: 800, clay: 800, iron: 800, food: 400},
      loot_percent: 0.12,
      max_loot_percent: 0.18,
      newbie_shield_ticks: 120,
      attack_cooldown_ticks: 20
    },
    pvp_harsh: {
      tick_interval_seconds: base.tick_interval_seconds || 10,
      travel_time_ticks: base.travel_time_ticks || 3,
      resource_rate_per_tick: base.resource_rate_per_tick || {wood: 10, clay: 10, iron: 10, food: 5},
      resource_cap: base.resource_cap || {wood: 1200, clay: 1200, iron: 1200, food: 600},
      loot_percent: 0.2,
      max_loot_percent: 0.4,
      newbie_shield_ticks: 5,
      attack_cooldown_ticks: 3
    }
  };

  const p = presets[name];
  if (!p) return;

  // Merge preset over base (preset wins)
  const merged = Object.assign({}, base, p);
  window.__AURION_$("balanceBox").value = JSON.stringify(merged, null, 2);
  show("balanceOut", {ok: true, preset: name});
}



// -----------------------------------------------------------------------------
// ALPHA: Expeditions (data-driven, report/replay like battles)
// -----------------------------------------------------------------------------
async function loadExpeditions() {
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/expeditions` : `/api/game/expeditions?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  show("expOut", r);

  if (!(r && r.status === 200 && r.data && Array.isArray(r.data.items))) return;

  // pick newest expedition into expId for convenience
  const items = r.data.items.slice().reverse();
  if (items.length) {
    const last = items[0];
    const eid = last.expedition_id || "";
    if (eid) window.__AURION_$("expId").value = eid;
    if (last.status === "IN_PROGRESS" && last.current_step_id) {
      // best-effort: show a hint to start/choose via Start
      window.__AURION_$("expChoices").innerHTML = "<i>In progress. Click Start to fetch scene.</i>";
    } else {
      window.__AURION_$("expChoices").innerHTML = "";
    }
  }
}

// KROK 56: Legacy sendExpedition removed - now delegated to ui_expedition.js module
async function sendExpedition(key) {
  if (typeof window.__ui_expedition_sendExpedition === 'function') {
    const st = window.__lastStatus || {};
    const villageId = (st.village_id || (st.village && st.village.id) || "");
    const squad = { militia: 10 }; // Default squad
    await window.__ui_expedition_sendExpedition(key, villageId, squad);
  } else {
    if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Expedition module not loaded');
  }
}

// KROK 56: Legacy startExpedition removed - now delegated to ui_expedition.js module
async function startExpedition() {
  const eid = (window.__AURION_$("expId") && window.__AURION_$("expId").value) ? window.__AURION_$("expId").value.trim() : (window.__lastExpeditionId || "");
  if (!eid) {
    if (typeof uiShowBanner === 'function') uiShowBanner('error', 'No expedition selected');
    return;
  }
  if (typeof window.__ui_expedition_start === 'function') {
    await window.__ui_expedition_start(eid);
  } else {
    if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Expedition module not loaded');
  }
}

// KROK 56: Legacy chooseExpedition removed - now delegated to ui_expedition.js module
async function chooseExpedition(expeditionId, choiceId) {
  if (typeof window.__ui_expedition_choose === 'function') {
    await window.__ui_expedition_choose(expeditionId, choiceId);
  } else {
    if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Expedition module not loaded');
  }
}



// ----------------------------
// ALPHA Expeditions v1 (SEND/START/CHOOSE) quest panel
// ----------------------------
let _expV1 = { activeId: null, lastList: [] };
let _expTemplates = { loaded: false, items: [] };

async function refreshHomeExpedition() {
  const out = window.__AURION_$("homeExpeditionOut");
  const act = window.__AURION_$("homeExpeditionActions");
  if (!out || !act) return;

  // Ensure templates exist (for one-click Send).
  if (!_expTemplates.loaded) {
    try { await loadExpeditionTemplates(); } catch(e) {}
  }

  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/expeditions` : `/api/game/expeditions?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  if (!(r && r.status === 200 && r.data && Array.isArray(r.data.items))) {
    out.textContent = "(failed to load expeditions)";
    act.innerHTML = "";
    return;
  }
  const items = r.data.items.slice();
  items.sort((a,b) => String(a.expedition_id||a.id||"").localeCompare(String(b.expedition_id||b.id||"")));
  const last = items.length ? items[items.length-1] : null;

  act.innerHTML = "";

  // One-click send (primary loop)
  const row = document.createElement("div");
  row.className = "row";
  row.style.flexWrap = "wrap";
  row.style.gap = "6px";

  const sel = document.createElement("select");
  sel.style.flex = "2";
  sel.style.minWidth = "220px";
  if (_expTemplates.loaded && Array.isArray(_expTemplates.items) && _expTemplates.items.length) {
    for (const it of _expTemplates.items) {
      if (!it || typeof it !== "object") continue;
      const key = String(it.key || "").trim();
      if (!key) continue;
      const opt = document.createElement("option");
      opt.value = key;
      opt.textContent = String(it.title || key);
      sel.appendChild(opt);
    }
  } else {
    const opt = document.createElement("option");
    opt.value = "woods_01";
    opt.textContent = "woods_01";
    sel.appendChild(opt);
  }

  const sendBtn = document.createElement("button");
  sendBtn.style.flex = "1";
  sendBtn.textContent = "Send";
  sendBtn.onclick = async () => {
    try {
      await sendExpedition(String(sel.value || "").trim());
      setTimeout(() => { try { refreshHomeExpedition(); } catch(e) {} }, 800);
    } catch(e) {
      // sendExpedition already writes to expOut
    }
  };

  row.appendChild(sel);
  row.appendChild(sendBtn);
  act.appendChild(row);

  if (!last) {
    out.textContent = "No expeditions yet. Send one to start.";
    return;
  }

  const eid = last.expedition_id || last.id || "";
  const st = last.status || "";
  const key = last.expedition_key || "";
  out.textContent = `${eid} / ${key} / status=${st}`;

  const openBtn = document.createElement("button");
  openBtn.textContent = (st === "RESOLVED") ? "Open report" : (st === "ARRIVED" ? "Start" : "Open" );
  openBtn.onclick = () => openExpeditionV1(String(eid));
  act.appendChild(openBtn);
}

async function loadExpeditionTemplates(){
  const r = await apiGet("/api/game/expedition_templates");
  show("expeditionOut", r);
  const sel = window.__AURION_$("expedTpl");
  if (!sel) return;
  sel.innerHTML = "";
  if (!(r && r.status === 200 && r.data && Array.isArray(r.data.items))){
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "(no templates)";
    sel.appendChild(opt);
    _expTemplates = {loaded:false, items:[]};
    return;
  }
  _expTemplates = {loaded:true, items:r.data.items};
  for (const it of r.data.items){
    if (!it || typeof it !== "object") continue;
    const key = it.key || "";
    if (!key) continue;
    const title = it.title || key;
    const diff = (it.difficulty != null) ? String(it.difficulty) : "";
    const tags = Array.isArray(it.tags) ? it.tags.join(",") : "";
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = diff ? `${title} (d${diff})` : title;
    opt.setAttribute("data-tags", tags);
    sel.appendChild(opt);
  }
  if (!sel.options.length){
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "(no templates)";
    sel.appendChild(opt);
  }
  sel.onchange = () => renderTemplateMeta();
  renderTemplateMeta();
}

function renderTemplateMeta(){
  const meta = window.__AURION_$("expedTplMeta");
  const sel = window.__AURION_$("expedTpl");
  if (!meta || !sel) return;
  const key = sel.value || "";
  const st = (window.__lastStatus && window.__lastStatus.world) ? window.__lastStatus : null;
  const w = st ? (st.world || {}) : {};
  const travel = w.expedition_travel_ticks != null ? w.expedition_travel_ticks : "?";
  const fatLimit = w.expedition_fatigue_limit != null ? w.expedition_fatigue_limit : "?";
  const opt = sel.selectedOptions && sel.selectedOptions.length ? sel.selectedOptions[0] : null;
  const tags = opt ? (opt.getAttribute("data-tags") || "") : "";
  meta.innerHTML = `<b>${escapeHtml(key || "(none)")}</b> <span style="opacity:.8;">travel: ${escapeHtml(String(travel))} ticks, fatigue limit: ${escapeHtml(String(fatLimit))}${tags?`, tags: ${escapeHtml(tags)}`:""}</span>`;
  // UI gating based on hero fatigue (best-effort)
  const btn = window.__AURION_$("expedSendBtn");
  if (btn){
    const hero = window.__lastHero || null;
    const curF = hero ? parseInt(hero.fatigue || 0, 10) : 0;
    const lim = (typeof fatLimit === "number") ? fatLimit : parseInt(fatLimit || "0", 10);
    if (lim > 0 && curF >= lim){
      btn.disabled = true;
      btn.title = `Hero too tired (fatigue ${curF}/${lim})`;
    } else {
      btn.disabled = false;
      btn.title = "";
    }
  }
}

async function sendSelectedExpedition(){
  const sel = window.__AURION_$("expedTpl");
  if (!sel){ show("expeditionOut", {error:"missing template selector"}); return; }
  const key = (sel.value || "").trim();
  if (!key){ show("expeditionOut", {error:"select template first"}); return; }
  await sendExpedition(key);
}

async function loadExpeditionsV1(){
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/expeditions` : `/api/game/expeditions?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  show("expeditionOut", r);
  const el = window.__AURION_$("expedV1List");
  if (!el) return;
  el.innerHTML = "";
  if (!(r && r.status === 200 && r.data && r.data.items)) return;

  const items = Array.isArray(r.data.items) ? r.data.items : [];
  _expV1.lastList = items;

  if (!items.length){
    el.innerHTML = "<i>No expeditions yet.</i>";
    return;
  }
  const ul = document.createElement("ul");
  ul.style.margin="0";
  ul.style.paddingLeft="18px";
  for (const it of items.slice(0,25)){
    const li = document.createElement("li");
    const id = it.expedition_id || it.id || "";
    const st = it.status || "";
    const key = it.expedition_key || "";
    li.innerHTML = `<b>${escapeHtml(id)}</b> <span style="opacity:.8;">${escapeHtml(key)} / ${escapeHtml(st)}</span>
      <button style="margin-left:6px;" onclick="openExpeditionV1('${escapeJs(id)}')">Open</button>`;
    if (st === "ARRIVED"){
      li.innerHTML += ` <button style="margin-left:6px;" onclick="startExpeditionV1('${escapeJs(id)}')">Start</button>`;
    }
    ul.appendChild(li);
  }
  el.appendChild(ul);
}

async function openExpeditionV1(expeditionId){
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/expeditions/${encodeURIComponent(expeditionId)}` : `/api/game/expeditions/${encodeURIComponent(expeditionId)}?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  show("expeditionOut", r);
  if (!(r && r.status === 200 && r.data && r.data.expedition)) return;

  _expV1.activeId = expeditionId;
  const it = r.data.expedition;
  renderExpeditionV1Card(r.data);
}

function renderExpeditionV1Card(resp){
  const actions = window.__AURION_$("expeditionActions");
  const choices = window.__AURION_$("expeditionChoices");
  if (!actions || !choices) return;
  actions.innerHTML = "";
  choices.innerHTML = "";

  const it = (resp && resp.expedition) ? resp.expedition : {};
  const st = it.status || "";
  const cta = resp.cta || "";
  const scene = resp.current_scene || null;

  const hdr = document.createElement("div");
  hdr.className = "small";
  const eta = (typeof it.eta_ticks === "number") ? it.eta_ticks : null;
  hdr.textContent = `Active: ${it.expedition_id || it.id || ""} / status=${st} / cta=${cta}` + (eta !== null ? ` / ETA(ticks)=${eta}` : "");
  actions.appendChild(hdr);

  if (st === "ARRIVED"){
    const b = document.createElement("button");
    b.textContent = "Start";
    b.onclick = () => startExpeditionV1(it.expedition_id || it.id || "");
    actions.appendChild(b);
    return;
  }

  if (st === "IN_PROGRESS" && scene){
    const txt = document.createElement("div");
    txt.style.marginTop="6px";
    txt.textContent = scene.text || "";
    actions.appendChild(txt);

    const chs = Array.isArray(scene.choices) ? scene.choices : [];
    if (!chs.length){
      const s = document.createElement("div");
      s.className="small";
      s.textContent="(no choices)";
      choices.appendChild(s);
      return;
    }
    for (const c of chs){
      const bid = c.id || "";
      const b = document.createElement("button");
      b.textContent = c.label || bid;
      b.onclick = () => chooseExpeditionV1(it.expedition_id || it.id || "", bid);
      choices.appendChild(b);
    }
    return;
  }

  if (st === "RESOLVED"){
    const rr = it.report_ref && it.report_ref.path ? it.report_ref.path : "";
    const btn = document.createElement("button");
    btn.textContent = "Open report";
    btn.onclick = () => openReportByPath(rr);
    actions.appendChild(btn);

    // Optional UX helper: "claim" just marks the expedition as claimed (server-side) so it stops feeling stuck.
    if (!it.claimed){
      const c = document.createElement("button");
      c.textContent = "Claim";
      c.onclick = () => expeditionClaim(it.expedition_id || it.id || "");
      actions.appendChild(c);
    }
    return;
  }
}

async function expeditionClaim(expeditionId){
  const pid = playerId();
  const body = { player_id: pid };
  const r = await apiPost(`/api/game/expeditions/${encodeURIComponent(expeditionId)}/claim`, body);
  show("expeditionOut", r);
  // Refresh detail and home panel.
  setTimeout(() => { openExpeditionV1(expeditionId); refreshAll(); }, 500);
}

async function sendExpeditionRuins01(){
  const pid = playerId();
  // ensure hero exists
  const heroResp = await apiGet(`/api/game/hero?player_id=${encodeURIComponent(pid)}`);
  if (!(heroResp && heroResp.status === 200 && heroResp.data)){
    show("expeditionOut", heroResp);
    return;
  }
  if (!heroResp.data.exists){
    show("expeditionOut", {error:"Hero missing. Create hero first."});
    return;
  }
  const heroId = (heroResp.data.hero || {}).hero_id;
  const body = {
    player_id: pid,
    type: "EXPEDITION_SEND",
    payload: { hero_id: heroId, expedition_key: "ruins_01" }
  };
  const r = await apiPost("/api/game/command", body);
  show("expeditionOut", r);
  // refresh list/feed quickly
  setTimeout(() => { loadExpeditionsV1(); refreshFeed(); }, 800);
}

async function startExpeditionV1(expeditionId){
  const pid = playerId();
  const body = { player_id: pid, type: "EXPEDITION_START", payload: { expedition_id: expeditionId } };
  const r = await apiPost("/api/game/command", body);
  show("expeditionOut", r);
  // reload detail to show scene
  setTimeout(() => openExpeditionV1(expeditionId), 600);
}

async function chooseExpeditionV1(expeditionId, choiceId){
  const pid = playerId();
  const body = { player_id: pid, type: "EXPEDITION_CHOOSE", payload: { expedition_id: expeditionId, choice_id: choiceId } };
  const r = await apiPost("/api/game/command", body);
  show("expeditionOut", r);

  // If resolved, open report + replay. If not, refresh detail to show next scene.
  if (r && r.status === 200 && r.data && (r.data.resolved || r.data.report)){
    const rep = r.data.report || {};
    const rr = rep.replay_ref || r.data.replay_ref || null;
    // open report into reportsOut as detail
    if (rep && rep.id){
      show("reportsOut", rep);
    }
    if (rr && rr.path){
      window.__AURION_$("replayId").value = rr.path;
      await loadReplay();
    }
    await loadReports(false);
    await refreshFeed();
    await loadExpeditionsV1();
    return;
  }
  setTimeout(() => openExpeditionV1(expeditionId), 600);
}

// helper: open report file path (best-effort through /api/game/reports/<id> isn't path-based)
// We keep it minimal: if path looks like reports/expedition_x.json, infer id.
function openReportByPath(p){
  if (!p) return;
  const m = /reports\/(.+)\.json$/.exec(p);
  if (m && m[1]){
    // expedition_<id> or battle_<id>
    show("reportsOut", {hint:"Use Reports tab to open the report by id.", report_id: m[1]});
  } else {
    show("reportsOut", {hint:"Unknown report path", path:p});
  }
}


async function loadDungeonTemplates() {
  try {
    const r = await apiGet(`/api/game/dungeon_templates`);
    var dungeonOutOk = window.__AURION_$("dungeonOut"); if (dungeonOutOk) dungeonOutOk.innerText = JSON.stringify(r.data, null, 2);
  } catch (e) {
    var dungeonOutErr = window.__AURION_$("dungeonOut"); if (dungeonOutErr) dungeonOutErr.innerText = String(e);
  }
}

async function loadDungeonsV1() {
  _show("dungeonBox", true);
  try {
    const pid = playerId();
    const r = await apiGet(`/api/game/dungeons?player_id=${encodeURIComponent(pid)}`);
    var dungeonOutOk = window.__AURION_$("dungeonOut"); if (dungeonOutOk) dungeonOutOk.innerText = JSON.stringify(r.data, null, 2);
    // auto-open latest active if exists
    const items = (r.data && r.data.items) ? r.data.items : [];
    const active = items.filter(x => x && x.status === "ACTIVE");
    const traveling = items.filter(x => x && x.status === "TRAVELING");
    if (active.length > 0) {
      await openDungeonRun(String(active[active.length-1].dungeon_id));
    } else if (traveling.length > 0) {
      await openDungeonRun(String(traveling[traveling.length-1].dungeon_id));
    }
  } catch (e) {
    var dungeonOutErr = window.__AURION_$("dungeonOut"); if (dungeonOutErr) dungeonOutErr.innerText = String(e);
  }
}

async function loadInventory(){
  _show("inventoryBox", true);
  try {
    const pid = playerId();
    const r = await apiGet(`/api/game/inventory?player_id=${encodeURIComponent(pid)}`);
    const data = r.data || {};
    const items = Array.isArray(data.items) ? data.items : [];

    const raw = window.__AURION_$("inventoryOut");
    if (raw) raw.innerText = JSON.stringify(data, null, 2);

    // Pretty view
    const box = window.__AURION_$("inventoryHtml");
    if (!box) return;

    const counts = {};
    for (const it of items) {
      if (!it || !it.key) continue;
      const k = String(it.key);
      const q = Number(it.qty || 0) || 0;
      counts[k] = (counts[k] || 0) + q;
    }

    const blueprints = items.filter(it => it && String(it.type||"") === "blueprint");

    let html = "";
    html += `<div class="small" style="margin-bottom:6px;">Inventory items: <b>${escapeHtml(String(items.length))}</b></div>`;

    html += `<div style="margin-bottom:10px;"><b>Counts</b></div>`;
    html += `<div class="small" style="margin-bottom:10px;">`;
    const keys = Object.keys(counts).sort();
    if (keys.length===0) {
      html += `(empty)`;
    } else {
      for (const k of keys) {
        html += `<div><code>${escapeHtml(k)}</code> × ${escapeHtml(String(counts[k]))}</div>`;
      }
    }
    html += `</div>`;

    // Crafting MVP1: one workflow (requires Workshop + blueprint + materials)
    const craftBox = window.__AURION_$("craftBox");
    if (craftBox) {
      const st = window.__lastStatus || {};
      const pid2 = playerId();
      const heroId = (st.hero && st.hero.id) ? String(st.hero.id) : `hero_${pid2}`;
      const villageId = (st.village_id || (st.village && st.village.id) || "");
      const buildings = (st.village && st.village.buildings) ? st.village.buildings : (st.buildings||{});
      const workshopLvl = buildings && buildings.workshop ? Number(buildings.workshop) : 0;

      const recipes = {
        "bp_archer_strings": {out:"archer_bow", mats:{"old_leather_scrap":2,"cracked_gem_dust":1}},
        "bp_farm_tools": {out:"archer_bow", mats:{"rusty_sword_shard":2,"old_leather_scrap":1}},
      };

      let chtml = `<div><b>Crafting</b> <span class="small">(Workshop lvl: ${escapeHtml(String(workshopLvl||0))})</span></div>`;
      if (!villageId) {
        chtml += `<div class="small" style="margin-top:6px;">No village selected yet.</div>`;
      } else if ((workshopLvl||0) < 1) {
        chtml += `<div class="small" style="margin-top:6px;">Build <code>workshop</code> first.</div>`;
      } else if (blueprints.length===0) {
        chtml += `<div class="small" style="margin-top:6px;">No blueprints in inventory yet.</div>`;
      } else {
        chtml += `<div class="small" style="margin-top:6px;">Blueprints:</div>`;
        for (const bp of blueprints) {
          const key = String(bp.key||"");
          const rec = recipes[key];
          if (!rec) {
            chtml += `<div class="small"><code>${escapeHtml(key)}</code> (no recipe yet)</div>`;
            continue;
          }
          // check mats
          let ok = true;
          for (const mk of Object.keys(rec.mats)) {
            if ((counts[mk]||0) < rec.mats[mk]) ok = false;
          }
          const label = ok ? "Craft" : "Need mats";
          chtml += `<div style="margin-top:6px;">`;
          chtml += `<code>${escapeHtml(key)}</code> → <code>${escapeHtml(rec.out)}</code> `;
          chtml += `<button ${ok?"":"disabled"} onclick="craftItem('${escapeHtml(heroId)}','${escapeHtml(villageId)}','${escapeHtml(key)}')">${escapeHtml(label)}</button>`;
          chtml += `</div>`;
          chtml += `<div class="small">mats: `;
          chtml += Object.keys(rec.mats).sort().map(mk => `<code>${escapeHtml(mk)}</code>×${escapeHtml(String(rec.mats[mk]))}`).join(" ");
          chtml += `</div>`;
        }
      }
      craftBox.innerHTML = chtml;
    }

    box.innerHTML = html;
  } catch (e) {
    const out = window.__AURION_$("inventoryOut");
    if (out) out.innerText = String(e);
  }
}




async function craftItem(heroId, villageId, blueprintKey){
  try {
    const recipes = {
      "bp_archer_strings": {materials:{"old_leather_scrap":2,"cracked_gem_dust":1}},
      "bp_farm_tools": {materials:{"rusty_sword_shard":2,"old_leather_scrap":1}},
    };
    const rec = recipes[String(blueprintKey||"")];
    if (!rec) throw new Error("unknown blueprint recipe");
    const pid = playerId();
    const payload = {hero_id:String(heroId), village_id:String(villageId), blueprint_key:String(blueprintKey), materials: rec.materials};
    const res = await apiPost('/api/game/command', {player_id: pid, command_type: 'CRAFT_ITEM', payload});
    const out = window.__AURION_$('inventoryOut');
    if (out) out.innerText = JSON.stringify(res.data, null, 2);
    await loadInventory();
  } catch (e) {
    const out = window.__AURION_$('inventoryOut');
    if (out) out.innerText = String(e);
  }
}
async function openDungeonRun(dungeonId) {
  try {
    const pid = playerId();
    const r = await apiGet(`/api/game/dungeons/${encodeURIComponent(dungeonId)}?player_id=${encodeURIComponent(pid)}`);
    const box = window.__AURION_$("dungeonSceneBox");
    const out = window.__AURION_$("dungeonOut");
    if (out) out.innerText = JSON.stringify(r.data, null, 2);
    if (!box) return;
    const item = (r.data && r.data.item) ? r.data.item : null;
    const status = item ? String(item.status || "") : "";
    const arriveTick = item && (item.arrive_tick != null || item.eta_tick != null) ? (item.arrive_tick != null ? item.arrive_tick : item.eta_tick) : null;
    const scene = r.data && r.data.scene ? r.data.scene : null;
    box.style.display = "block";
    let hdr = `<div><b>Status</b>: <code>${escapeHtml(status || "(n/a)")}</code>`;
    if (arriveTick != null && String(status) === "TRAVELING") {
      hdr += ` • arrive_tick <code>${escapeHtml(String(arriveTick))}</code>`;
    }
    hdr += `</div>`;
    if (!scene) {
      box.innerHTML = hdr + `<div class="small" style="margin-top:6px;">(No scene yet — traveling or resolved)</div>`;
      return;
    }
    const stepText = String(scene.text || "");
    const opts = scene.options || [];
    let html = hdr + `<div style="margin-top:6px;"><b>Step:</b> ${escapeHtml(String(scene.step_id || ""))}</div>`;
    html += `<div style="margin-top:6px; white-space:pre-wrap;">${escapeHtml(stepText)}</div>`;
    html += `<div style="margin-top:8px;">`;
    ["A","B","C"].forEach(ch => {
      const o = opts.find(x => x && String(x.id)===ch);
      const label = o ? String(o.label || ch) : ch;
      html += `<button style="margin-right:6px;" onclick="chooseDungeon('${escapeHtml(dungeonId)}','${ch}')">Choose ${ch}: ${escapeHtml(label)}</button>`;
    });
    html += `</div>`;
    box.innerHTML = html;
    _play.activeDungeonId = dungeonId;
  } catch (e) {
    var dungeonOutErr = window.__AURION_$("dungeonOut"); if (dungeonOutErr) dungeonOutErr.innerText = String(e);
  }
}

// KROK 56: Legacy dungeon enter removed - now delegated to ui_dungeon.js module
async function enterSelectedDungeon() {
  if (!requireVillageOrShowRegister()) return;
  const sel = _play.selected || null;
  if (!sel || !sel.poi || sel.poi.type !== "dungeon") {
    if (typeof uiShowBanner === 'function') uiShowBanner('warn', 'No dungeon tile selected');
    return;
  }
  // Delegate to module
  if (typeof window.__ui_dungeon_enterDungeon === 'function') {
    const st = window.__lastStatus || {};
    const villageId = (st.village_id || (st.village && st.village.id) || "");
    const troops = {};
    // KROK 36: Get troops dynamically
    const units = st.available_units || st.units || st.army || {};
    const unitTypes = Object.keys(units).length > 0 ? Object.keys(units) : Object.keys(st.troops || {});
    for (const unitType of unitTypes) {
      const input = window.__AURION_$(`tile_unit_${unitType}`) || window.__AURION_$(`tileSquad${unitType.charAt(0).toUpperCase() + unitType.slice(1)}`);
      if (input) {
        troops[unitType] = parseInt(input.value || "0", 10) || 0;
      }
    }
    const tacticSel = window.__AURION_$("tileTactic");
    const tactic = tacticSel ? String(tacticSel.value || "raid") : "raid";
    await window.__ui_dungeon_enterDungeon(sel.x, sel.y, villageId, troops, tactic);
  } else {
    if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Dungeon module not loaded');
  }
}

async function chooseDungeon(dungeonId, choice) {
  const pid = playerId();
  try {
    await apiPost(`/api/game/command`, {"id": "d_choose_"+Date.now(), "type":"DUNGEON_CHOOSE", "player_id": pid, "payload": {"dungeon_id": dungeonId, "choice": choice}});
    await openDungeonRun(dungeonId);
    await loadDungeonsV1();
  } catch (e) {
    alert("Choose failed: " + String(e));
  }
}

// --- Hero squads (server-backed; deterministic) ---
function _currentHeroIdForSquads(){
  const pid = playerId();
  const st = window.__lastStatus || {};
  const heroId = (st.hero && st.hero.id) ? String(st.hero.id) : `hero_${pid}`;
  return heroId;
}
async function loadSquadsApi(){
  const sel = window.__AURION_$('tileSquadPreset');
  if (!sel) return;
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const hid = _currentHeroIdForSquads();
  const url = hasInit ? `/api/game/squads?hero_id=${encodeURIComponent(hid)}` : `/api/game/squads?player_id=${encodeURIComponent(pid)}&hero_id=${encodeURIComponent(hid)}`;
  const r = await apiGet(url);
  const items = (r && r.status===200 && r.data && Array.isArray(r.data.items)) ? r.data.items : [];
  window.__squadItems = items;
  sel.innerHTML = '';
  if (!items.length){
    const o = document.createElement('option');
    o.value = '';
    o.textContent = '(no squads)';
    sel.appendChild(o);
    return;
  }
  for (const it of items){
    const o = document.createElement('option');
    o.value = String(it.name||'');
    o.textContent = String(it.name||'');
    sel.appendChild(o);
  }
  sel.onchange = () => { try { applySquadFromSelected(); } catch(e){} };
  applySquadFromSelected();
  try { if (typeof window.__ui_map_updateHeroReadiness === 'function') window.__ui_map_updateHeroReadiness(); } catch(e) {}

  // Keep readiness indicator in sync with spell selection.
  try {
    const sp = window.__AURION_$('tileSpell');
    if (sp) sp.onchange = () => { try { if (typeof window.__ui_map_updateHeroReadiness === 'function') window.__ui_map_updateHeroReadiness(); } catch(e){} };
  } catch(e) {}
}

function _findSquadByName(name){
  const items = Array.isArray(window.__squadItems) ? window.__squadItems : [];
  const nm = String(name||'');
  return items.find(x => x && String(x.name||'')===nm) || null;
}

function applySquadFromSelected(){
  const sel = window.__AURION_$('tileSquadPreset');
  if (!sel) return;
  const it = _findSquadByName(sel.value) || (Array.isArray(window.__squadItems) ? window.__squadItems[0] : null);
  if (!it) return;
  const s = it.squad || {};
  const mil = window.__AURION_$('tileSquadMil');
  const arch = window.__AURION_$('tileSquadArch');
  const tac = window.__AURION_$('tileTactic');
  const nameEl = window.__AURION_$('tileSquadName');
  if (mil) mil.value = String(s.militia ?? '');
  if (arch) arch.value = String(s.archer ?? '');
  if (tac) tac.value = String(it.tactic || 'raid');
  if (nameEl) nameEl.value = String(it.name||'');
}

async function saveSquadApi(){
  const pid = playerId();
  const name = String((window.__AURION_$('tileSquadName')||{}).value || '').trim();
  if (!name){ show('statusOut', {error:'missing_squad_name'}); return; }
  const mil = parseInt(String((window.__AURION_$('tileSquadMil')||{}).value||'0'),10) || 0;
  const arch = parseInt(String((window.__AURION_$('tileSquadArch')||{}).value||'0'),10) || 0;
  const tactic = String((window.__AURION_$('tileTactic')||{}).value||'raid');
  if ((mil+arch) > 8){ alert('Squad too large (max 8 units total).'); return; }
  const hero_id = _currentHeroIdForSquads();
  const r = await apiPost('/api/game/squads/save', {player_id: pid, hero_id, squad: {name, squad: {militia: mil, archer: arch}, tactic}});
  show('statusOut', r);
  await loadSquadsApi();
  const sel=window.__AURION_$('tileSquadPreset');
  if (sel) sel.value = name;
}

async function deleteSquadApi(){
  const pid = playerId();
  const name = String((window.__AURION_$('tileSquadName')||{}).value || '').trim();
  if (!name){ show('statusOut', {error:'missing_squad_name'}); return; }
  const hero_id = _currentHeroIdForSquads();
  const r = await apiPost('/api/game/squads/delete', {player_id: pid, hero_id, name});
  show('statusOut', r);
  await loadSquadsApi();
}

// --- UI onclick compatibility wrappers (must exist if referenced) ---
function castSpellFromLoadout(){
  // MVP: Loadout #1 casts the currently selected spell action.
  return castSpell();
}

async function saveDefaultDefenseTactic(){
  const pid=playerId();
  const tactic=String((window.__AURION_$('defDefenseTactic')||{}).value||'');
  const body={player_id: pid, type:'SET_DEFAULT_DEFENSE_TACTIC', payload:{tactic}, client_request_id: reqId('def_tactic_'+tactic)};
  const r=await apiPost('/api/game/command', body);
  show('statusOut', r);
  await refreshAll();
}

function saveSquadApiFromTileInputs(){
  return saveSquadApi();
}

function deleteSquadApiSelected(){
  return deleteSquadApi();
}




// --- Compact Action Bar (strategy PLAY) ---
function abBuild(){
  const sel=window.__AURION_$('abBuildSel');
  const key=sel?String(sel.value||'').trim():'';
  if (!key){ show('statusOut', {error:'select_building_first'}); return; }
  build(key);
}

// --- Village Scene (classic village-strategy): visual village + fixed building pads ---
// VILLAGE_PADS is already declared in ui_contract_stubs.js, so we use window.VILLAGE_PADS if available
if (!window.VILLAGE_PADS || !Array.isArray(window.VILLAGE_PADS) || window.VILLAGE_PADS.length === 0) {
  window.VILLAGE_PADS = [
  {id:'farm',        building:'farm',        label:'Farm',        x:480, y:250, hint:'food'},
  {id:'lumberyard',  building:'lumberyard',  label:'Lumber',      x:220, y:250, hint:'wood'},
  {id:'clay_pit',    building:'clay_pit',    label:'Clay',        x:120, y:260, hint:'clay'},
  {id:'iron_mine',   building:'iron_mine',   label:'Iron',        x:340, y:268, hint:'iron'},
  {id:'crop_field',  building:'crop_field',  label:'Crop',        x:620, y:260, hint:'food'},
  {id:'warehouse',   building:'warehouse',   label:'Warehouse',   x:730, y:250, hint:'cap'},
  {id:'barracks',    building:'barracks',    label:'Barracks',    x:560, y:190, hint:'train'},
  {id:'wall',        building:'wall',        label:'Wall',        x:480, y:315, hint:'def'},
  {id:'workshop',    building:'workshop',    label:'Workshop',    x:410, y:190, hint:'craft'},
  {id:'academy',     building:'academy',     label:'Academy',     x:330, y:190, hint:'research'},
  ];
}

function _villageFromStatus(){
  const d = window.__lastStatus;
  if(!d || typeof d !== 'object') return null;
  const v = d.village || {};
  return (v && typeof v === 'object') ? v : null;
}

function villagePadBuild(building, slotId){
  const b = String(building||'').trim();
  const sid = (slotId === null || slotId === undefined) ? '' : String(slotId||'').trim();
  if(!b){ return; }
  if (sid){ __selectedBuildSlot = sid; try{ if (typeof renderVillageBoard==='function') renderVillageBoard(); }catch(e){} }
  const out = window.__AURION_$('villageSceneOut');
  try{
    const sel = window.__AURION_$('abBuildSel');
    if (sel) sel.value = b;
  }catch(e){}
  if (out) out.textContent = sid ? `BUILD queued: ${b} @ ${sid}` : `BUILD queued: ${b}`;
  try{
    buildAtSlot(b, sid || null);
  }catch(e){
    if (out) out.textContent = `BUILD failed: ${String(e)}`;
  }
}


function renderVillageScene(){
  const slots = window.__AURION_$('villageSlots');
  const meta = window.__AURION_$('villageSceneMeta');
  const out  = window.__AURION_$('villageSceneOut');
  if (!slots) return;
  while(slots.firstChild) slots.removeChild(slots.firstChild);

  const v = _villageFromStatus();
  const d = window.__lastStatus || {};
  const w = (d && d.world) ? d.world : {};
  const vid = v ? String(v.id || v.village_id || '') : '';
  const vname = v ? String(v.name || v.village_name || 'Village') : 'Village';
  const tick = Number((w && w.tick) || 0);
  if (meta) meta.textContent = vid ? `${vname} • ${vid} • t${tick}` : `No village • t${tick}`;

  if (!v || !vid){
    if (out) out.textContent = 'No village loaded. Use New Game / Register first.';

    // Fail-closed onboarding CTA (no village means no game).
    // This does not assume any backend endpoint beyond the existing exported helpers.
    try {
      const box = document.createElement('div');
      box.style.marginTop = '10px';
      box.style.display = 'flex';
      box.style.flexWrap = 'wrap';
      box.style.gap = '10px';

      const pid = (typeof playerId === 'function') ? String(playerId() || '').trim() : '';

      // Single dominant CTA: reduce the launcher to one obvious next step.
      const b = document.createElement('button');
      b.className = 'btn primary';
      if (!pid && typeof window.newGame === 'function') {
        b.textContent = '▶ Start (Register)';
        b.onclick = () => { try { window.newGame(); } catch (_e) {} };
        box.appendChild(b);
      } else if (pid && typeof window.createVillageNow === 'function') {
        b.textContent = '▶ Continue (Create Village)';
        b.onclick = () => { try { window.createVillageNow(); } catch (_e) {} };
        box.appendChild(b);
      }

      if (box.childNodes.length) slots.appendChild(box);
    } catch (e) {}
    return;
  }
  const buildings = (v.buildings && typeof v.buildings === 'object') ? v.buildings : {};
  const layout = (v.layout && typeof v.layout === 'object') ? v.layout : {};
  const placements = (layout.placements && typeof layout.placements === 'object') ? layout.placements : {};

  // absolute overlay uses percentages against the SVG viewBox 960×360
  const pads = window.VILLAGE_PADS || [];
  for (const pad of pads){
    const lvl = Number(buildings[pad.building] || 0);
    const el = document.createElement('div');
    el.className = 'vslot';
    el.style.left = `${(pad.x/960)*100}%`;
    el.style.top  = `${(pad.y/360)*100}%`;
    el.style.transform = 'translate(-50%, -50%)';
    el.innerHTML = `<b>${escapeHtml(pad.label)}</b><div class="lvl">lvl ${lvl}</div><div class="hint">${escapeHtml(pad.hint||'build')}</div>`;
    const slotId = String((placements && placements[pad.building]) || ((layout && layout.fixed) ? layout.fixed[pad.building] : '') || '').trim();
    el.onclick = () => villagePadBuild(pad.building, slotId || null);
    slots.appendChild(el);
  }

  // Show any additional placed buildings (beyond the fixed pad set) as a compact list.
  try{
    const pads = window.VILLAGE_PADS || [];
    const fixedSet = new Set(pads.map(p => String(p.building)));
    const extra = [];
    for (const k of Object.keys(placements||{})){
      const bk = String(k);
      if (fixedSet.has(bk)) continue;
      const slotId = String(placements[bk]||'');
      extra.push({building: bk, slot_id: slotId});
    }
    extra.sort((a,b)=> (a.slot_id.localeCompare(b.slot_id) || a.building.localeCompare(b.building)));
    if (extra.length){
      const box = document.createElement('div');
      box.style.marginTop = '10px';
      box.innerHTML = `<div style="font-weight:700;margin-bottom:6px">Other buildings</div>`;
      for (const it of extra){
        const lvl = Number(buildings[it.building] || 0);
        const row = document.createElement('div');
        row.style.display='flex';
        row.style.gap='8px';
        row.style.alignItems='center';
        row.style.margin='4px 0';
        row.innerHTML = `<span style="min-width:120px">${escapeHtml(it.building)}</span><span style="opacity:.8">lvl ${lvl}</span><span style="opacity:.7">(${escapeHtml(it.slot_id)})</span>`;
        const btn = document.createElement('button');
        btn.className='btn';
        btn.textContent='Build';
        btn.onclick=()=>villagePadBuild(it.building);
        row.appendChild(btn);
        box.appendChild(row);
      }
      slots.parentElement.appendChild(box);
    }
  }catch(e){}

  try{ if (typeof renderVillageBoard === 'function') renderVillageBoard(); }catch(e){}
  if (out) out.textContent = 'Village scene ready. Click pads to build.';
}

// --- Village Board (truth-level layout): inner pads grid + build menu ---
// IMPORTANT: ui_contract_stubs.js defines `const VILLAGE_INNER_SLOTS` (and sets window.VILLAGE_INNER_SLOTS).
// Initdata may override window.VILLAGE_INNER_SLOTS *before* the UI bundle loads.
const BUILDABLE_BUILDINGS = [
  'hq','farm','barracks','warehouse','wall','scout_hut',
  'lumberyard','clay_pit','iron_mine','crop_field',
  'workshop','mafia_hq','research_lab','library','forge','armory'
];
let __selectedBuildSlot = null;

function _invertPlacements(placements){
  const inv = {};
  try{
    const ks = Object.keys(placements||{});
    ks.sort();
    for(const k of ks){
      const slot = String((placements||{})[k]||'').trim();
      if(!slot) continue;
      inv[slot] = String(k);
    }
  }catch(e){}
  return inv;
}

function _buildCandidatesForInner(v){
  // Deterministic UI-only build suggestions for inner slots.
  // Does NOT assume server schema beyond "level".
  const candidates = [
    { key: 'woodcutter', label: 'Woodcutter', unlock: 1 },
    { key: 'clay_pit', label: 'Clay Pit', unlock: 1 },
    { key: 'iron_mine', label: 'Iron Mine', unlock: 1 },
    { key: 'farm', label: 'Farm', unlock: 1 },
    { key: 'warehouse', label: 'Warehouse', unlock: 1 },
    { key: 'granary', label: 'Granary', unlock: 1 },
    { key: 'barracks', label: 'Barracks', unlock: 2 },
    { key: 'wall', label: 'Wall', unlock: 2 },
    { key: 'market', label: 'Market', unlock: 3 },
    { key: 'academy', label: 'Academy', unlock: 4 },
    { key: 'workshop', label: 'Workshop', unlock: 5 },
  ];
  const level = (v && typeof v === 'object' && v.level) ? Number(v.level) : 1;
  return candidates.filter(c => (Number(c.unlock) <= level));
}
function renderVillageBoard(){
  const box = window.__AURION_$('villageBoardCard');
  if(!box) return;
  box.innerHTML = '';
  const v = _villageFromStatus();
  if(!v){
    box.innerHTML = '<div class="small" style="opacity:.85">(no village)</div>';
    return;
  }
  const buildings = (v.buildings && typeof v.buildings === 'object') ? v.buildings : {};
  const layout = (v.layout && typeof v.layout === 'object') ? v.layout : {};
  const placements = (layout.placements && typeof layout.placements === 'object') ? layout.placements : {};
  const inv = _invertPlacements(placements);
  const cand = _buildCandidatesForInner(layout);

  const wrap = document.createElement('div');
  wrap.className = 'vboard';
  wrap.innerHTML = '<h4>Town slots</h4>';

  const grid = document.createElement('div');
  grid.className = 'vgrid';
  for(const sid of (window.VILLAGE_INNER_SLOTS || [])){
    const b = String(inv[sid]||'').trim();
    const lvl = b ? Number(buildings[b]||0) : 0;
    const cell = document.createElement('div');
    cell.className = 'vcell';
    cell.innerHTML = `<div class="sid">${escapeHtml(sid)}</div>` + (b ? `<div class="bname">${escapeHtml(b)}</div><div class="blvl">lvl ${lvl}</div>` : `<div class="bname" style="opacity:.75">(empty)</div><div class="blvl" style="opacity:.65">click to build</div>`);
    cell.onclick = () => { __selectedBuildSlot = sid; try{ renderVillageBoard(); }catch(e){} };
    // highlight selection
    if(__selectedBuildSlot && String(__selectedBuildSlot)===String(sid)){
      cell.style.borderColor = 'rgba(126,231,135,.75)';
      cell.style.boxShadow = '0 0 0 2px rgba(126,231,135,.12) inset';
    }
    grid.appendChild(cell);
  }
  wrap.appendChild(grid);

  const menu = document.createElement('div');
  menu.className = 'vbuildRow';

  const fixed = (layout && typeof layout.fixed === 'object') ? layout.fixed : {};
  const fixedSlotToBuilding = (()=>{
    const m = {};
    try{
      const ks = Object.keys(fixed||{});
      ks.sort();
      for(const k of ks){
        const sid = String((fixed||{})[k]||'').trim();
        if(!sid) continue;
        m[sid] = String(k);
      }
    }catch(e){}
    return m;
  })();

  const selSlot = String(__selectedBuildSlot||'').trim();
  const existingBuilding = selSlot ? String(inv[selSlot]||'').trim() : '';
  const fixedOnlyBuilding = selSlot ? String(fixedSlotToBuilding[selSlot]||'').trim() : '';
  const slotIsFixed = !!fixedOnlyBuilding;
  const slotIsEmpty = !existingBuilding;

  const label = document.createElement('span');
  label.className = 'small';
  label.style.opacity = '.9';
  if(!selSlot) label.textContent = 'Select a slot.';
  else if(existingBuilding) label.textContent = `Selected: ${selSlot} • ${existingBuilding} (lvl ${Number(buildings[existingBuilding]||0)})`;
  else if(slotIsFixed) label.textContent = `Selected: ${selSlot} • fixed: ${fixedOnlyBuilding}`;
  else label.textContent = `Selected: ${selSlot} • empty`;
  menu.appendChild(label);

  // Building picker: only shown when building choice exists.
  const sel = document.createElement('select');
  sel.id = 'vboardBuildSel';

  const addOpt = (val, txt)=>{
    const o=document.createElement('option');
    o.value=val; o.textContent=txt;
    sel.appendChild(o);
  };

  if(existingBuilding){
    // Upgrade path: no choice, locked to placed building.
    addOpt(existingBuilding, existingBuilding);
    sel.value = existingBuilding;
    sel.disabled = true;
    sel.title = 'Upgrade placed building';
    menu.appendChild(sel);
  }else if(slotIsFixed){
    // Fixed slot: only one allowed building.
    addOpt('', '(choose building)');
    addOpt(fixedOnlyBuilding, fixedOnlyBuilding);
    sel.value = fixedOnlyBuilding;
    menu.appendChild(sel);
  }else{
    // Inner slot: list only buildings that are not placed and not fixed.
    addOpt('', '(choose building)');
    if(cand.length===0){
      addOpt('', '(no inner-slot buildings available)');
    }else{
      for(const b of cand){ addOpt(b, b); }
    }
    menu.appendChild(sel);
  }

  const btn = document.createElement('button');
  btn.textContent = existingBuilding ? 'Upgrade on slot' : 'Build on slot';
  btn.onclick = async () => {
    const b = String((sel && sel.value) || '').trim();
    const sid = String(__selectedBuildSlot||'').trim();
    if(!sid){
      const out = window.__AURION_$('villageSceneOut');
      if(out) out.textContent = 'Pick a slot first.';
      return;
    }
    if(existingBuilding){
      await buildAtSlot(existingBuilding, sid);
      return;
    }
    if(!b){
      const out = window.__AURION_$('villageSceneOut');
      if(out) out.textContent = 'Pick a building.';
      return;
    }
    await buildAtSlot(b, sid);
  };
  menu.appendChild(btn);

  wrap.appendChild(menu);
  box.appendChild(wrap);
}

async function abTrain(){
  const unit=String((window.__AURION_$('abTrainUnit')||{}).value||'militia');
  const cnt=parseInt(String((window.__AURION_$('abTrainCount')||{}).value||'1'),10) || 1;
  const pid=playerId();
  const body={player_id: pid, type:'TRAIN', payload:{unit: unit, count: Math.max(1,cnt)}, client_request_id: reqId('train_'+unit)};
  const r=await apiPost('/api/game/command', body);
  show('statusOut', r);
  await refreshAll();
}
function openLogsDetails(){
  const d=window.__AURION_$('logsDetails');
  if (d){ try{ d.open=true; }catch(e){} try{ d.scrollIntoView({block:'start'}); }catch(e){} }
}
function _setDisabled(el, disabled, title){
  if (!el) return;
  try { el.disabled = !!disabled; } catch(e) {}
  try { if (title) el.title = title; } catch(e) {}
}
function setPlayActionsDisabled(disabled, reason){
  const msg = reason || 'create village first';
  const bar=window.__AURION_$('actionBar');
  if (bar){
    bar.querySelectorAll('button,select,input').forEach(x => {
      // allow opening logs even when gated
      const id = x.id || '';
      const txt = (x.textContent||'').toLowerCase();
      const allow = id==='abOpenLogs' || txt.includes('log');
      if (!allow) _setDisabled(x, disabled, msg);
    });
  }
  // map CTA buttons
  ['scanAreaBtn','attackFromMapBtn','enterDungeonBtn','claimBtn'].forEach(id=>_setDisabled(window.__AURION_$(id), disabled, msg));
}
function hasVillageFromStatus(d){
  try{
    const v = (d && d.village) ? d.village : {};
    const vid = String((d && d.village_id) || v.id || v.village_id || '').trim();
    return !!vid;
  }catch(e){ return false; }
}
function applyNoVillageGating(d){
  const ok = hasVillageFromStatus(d);
  // Never show NPC fallback as player home; gating is hard.
  setPlayActionsDisabled(!ok, 'create village first');
  try {
    const reg = window.__AURION_$('registerCard');
    const map = window.__AURION_$('mapCard');
    const vh = window.__AURION_$('villageHomeCard');
    const slot = window.__AURION_$('travianMapSlot');
    if (!ok){
      if (reg){ reg.style.display='block'; }
      if (map){ map.style.display='none'; }
      if (vh){ vh.style.display='none'; }
      // Ensure register card sits in the left slot (map area)
      if (reg && slot && reg.parentElement !== slot){ slot.appendChild(reg); }
    } else {
      if (map){ map.style.display='block'; }
      if (vh){ vh.style.display='block'; }
      // keep register card hidden in normal play
      if (reg){ reg.style.display='none'; }
    }
  } catch(e){}
}

function applyVerticalSliceGating(d){
  try{
    const vs = (d && d.vertical_slice && typeof d.vertical_slice === 'object') ? d.vertical_slice : {};
    const enabled = !!vs.enabled;
    const profile = String(vs.profile || '');
    const uiHide = (vs.ui_hide && typeof vs.ui_hide === 'object') ? vs.ui_hide : {};
    UI_STATE.vertical_slice = { enabled: enabled, profile: profile, ui_hide: uiHide };

    const isHidden = (k) => {
      try { return !!uiHide[String(k)]; } catch(e) { return false; }
    };

    // Hide optional surfaces in VS mode.
    const hideById = (id, hide) => {
      const el = window.__AURION_$(id);
      if (!el) return;
      el.style.display = hide ? 'none' : '';
    };

    hideById('daoSummary', isHidden('dao'));
    hideById('daoCard', isHidden('dao'));
    hideById('researchCard', isHidden('research'));
    hideById('mafiaCard', isHidden('mafia'));

    // In Vertical Slice we also hide dev-only surfaces by default.
    if (enabled){
      try {
        document.querySelectorAll('[data-dev-only="1"]').forEach(el => {
          try { el.style.display = 'none'; } catch(e) {}
        });
      } catch(e) {}
    }

    // Hide buttons in the "More" menu.
    try {
      const hideMoreBtn = (key) => {
        const btn = document.querySelector('button[data-more="'+String(key)+'"]');
        if (btn) btn.style.display = 'none';
      };
      if (enabled) hideMoreBtn('dev');
      if (enabled && isHidden('mafia')) hideMoreBtn('ops');
    } catch(e) {}

    // Banner in the ops status line.
    try {
      const line = window.__AURION_$('opsStatusLine');
      if (line && enabled){
        const tag = profile ? ('VS:'+profile) : 'Vertical Slice';
        const t = String(line.innerText || '');
        if (!t.includes(tag)){
          line.innerText = (t ? (t + ' • ') : '') + tag;
        }
      }
    } catch(e) {}
  } catch(e) {
    // never block UI
  }
}

function initActionBarSelectors(){
  const b=window.__AURION_$('abBuildSel');
  if (b && b.options.length===0){
    const items=[
      ['farm','Farm'],['scout_hut','Scout Hut'],['lumberyard','Lumberyard'],['clay_pit','Clay Pit'],['iron_mine','Iron Mine'],['crop_field','Crop Field']
    ];
    for (const it of items){ const o=document.createElement('option'); o.value=it[0]; o.textContent=it[1]; b.appendChild(o); }
  }
  const u=window.__AURION_$('abTrainUnit');
  if (u && u.options.length===0){
    [['militia','militia'],['archer','archer']].forEach(it=>{ const o=document.createElement('option'); o.value=it[0]; o.textContent=it[1]; u.appendChild(o); });
  }
}
window.addEventListener("load", () => {
  try { applyUIMode(); } catch(e){}
  try { setupTravianPlayLayout(); } catch(e){}
  try { initActionBarSelectors(); } catch(e){}
  try { abInitControls(); } catch(e){}
  try { loadSquadsApi(); } catch(e){}
});

// --- Research + Mafia (Alpha) ---

const MAFIA_ACTIONS = {
  "MAFIA_EXTORT": {
    title: "Extort",
    expected: "On resolve tick: transfer a small amount of a resource from target to you.",
    notes: "Blocked by target protection; subject to cooldown + rate limits."
  },
  "MAFIA_SABOTAGE": {
    title: "Sabotage",
    expected: "On resolve tick: apply a temporary penalty / disruption to the target.",
    notes: "Blocked by target protection; subject to cooldown + rate limits."
  },
  "MAFIA_INFILTRATE": {
    title: "Infiltrate",
    expected: "On resolve tick: gain intel / open future actions against the target.",
    notes: "Blocked by target protection; subject to cooldown + rate limits."
  }
};
async function loadResearch(){
  const r = await apiGet("/api/game/research");
  show("researchOut", r);
  if (r && r.status===200 && r.data){
    const sel=window.__AURION_$("researchTech");
    if (sel && sel.options.length===0){
      const tech=r.data.tech||{};
      for (const k of Object.keys(tech)){
        const o=document.createElement("option"); o.value=k; o.textContent=k+" – "+(tech[k].name||""); sel.appendChild(o);
      }
    }
  }
}

async function startResearch(){
  const tech_id=(window.__AURION_$("researchTech")?.value||"").trim();
  if (!tech_id){ show("researchOut", {error:"missing_tech_id"}); return; }
  const r= await apiPost("/api/game/command", {type:"RESEARCH_START", payload:{tech_id}});
  show("researchOut", r);
}

async function mafiaSend(cmdType){
  const target=(window.__AURION_$("mafiaTargetSel")?.value||"").trim();
  if (!target){ show("mafiaOut", {error:"missing_target_village_id"}); return; }
  const t=String(cmdType||"MAFIA_EXTORT");
  const r= await apiPost("/api/game/command", {type:t, payload:{target_village_id: target}});
  show("mafiaOut", r);
  try { await mafiaRefresh(); } catch(e) {}
}

async function mafiaRefresh(){
  const pid = playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? '/api/game/mafia' : `/api/game/mafia?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  // Render short action help (public-friendly)
  try {
    const h = window.__AURION_$('mafiaHelp');
    if (h) {
      const parts = [];
      for (const k of ['MAFIA_EXTORT','MAFIA_SABOTAGE','MAFIA_INFILTRATE']) {
        const it = MAFIA_ACTIONS[k];
        if (!it) continue;
        parts.push(`${it.title}: ${it.expected} (${it.notes})`);
      }
      h.textContent = parts.join(' ');
    }
  } catch(e) {}
  const box=window.__AURION_$('mafiaOpsBox');
  if (box){
    if (r && r.status===200 && r.data){
      const tick = parseInt(r.data.tick||0,10) || 0;
      const ops = Array.isArray(r.data.ops) ? r.data.ops : [];
      const pending = ops.filter(x => x && x.status==='PENDING');
      const lines = [];
      lines.push(`tick: ${tick} • pending: ${pending.length} • total: ${ops.length}`);
      if (pending.length){
        for (const op of pending.slice(0,8)){
          lines.push(`${op.type} → ${op.target_village_id} • resolve_tick=${op.resolve_tick} • op_id=${op.op_id}`);
        }
      } else {
        lines.push('(no pending ops)');
      }
      box.innerText = lines.join('\n');
    } else {
      box.innerText = '(failed to load ops)';
    }
  }
  show('mafiaOut', r);
}

// -------------------------
// Open Beta one-click UX (Phase 1)
// -------------------------

// --- Beta UI helpers (public-friendly) ---
let __betaOnbPoll = null;
let __betaOnbCurrentAckKey = null;
let __betaOnbCurId = null;
let __betaOnbCurType = null;
let __betaDevToolsShown = false;

function betaToast(msg, ms=3500) {
  const el = window.__AURION_$("betaToast");
  if (!el) return;
  el.innerText = String(msg || "");
  el.style.display = "";
  clearTimeout(el.__t);
  el.__t = setTimeout(() => { el.style.display = "none"; }, ms);
}

function betaToastFromHttp(status, obj) {
  const s = parseInt(status || 0, 10);
  if (s === 429) {
    betaToast("Rate limited (429). Try again in a moment.");
    return;
  }
  if (s === 400) {
    const err = (obj && (obj.error || obj.detail)) ? (obj.error || obj.detail) : "Bad request";
    if (obj && obj.error === "offer_locked" && obj.meta) {
      const lb = obj.meta.locked_by || "someone";
      const sa = (obj.meta.stale_after_tick !== undefined) ? ("t" + obj.meta.stale_after_tick) : "soon";
      betaToast("Offer is being taken by " + lb + ". Try again after " + sa + ".");
      return;
    }
    betaToast("Request error (400): " + err);
    return;
  }
  if (s >= 500) {
    betaToast("Server error (" + s + "). Try again.");
    return;
  }
  if (s >= 401) {
    betaToast("Unauthorized (" + s + "). Open via Telegram or enable DEV web mode.");
    return;
  }
  try {
    betaToast("HTTP " + s + ": " + JSON.stringify(obj));
  } catch(e) {
    betaToast("HTTP " + s);
  }
}

function betaToggleDevTools() {
  const box = window.__AURION_$("betaDevTools");
  if (!box) return;
  __betaDevToolsShown = !__betaDevToolsShown;
  box.style.display = __betaDevToolsShown ? "" : "none";
}

async function betaResumeSession() {
  const pid = playerId();
  if (!pid) {
    betaToast("No player_id in URL. Use Start new world.");
    return;
  }
  await betaLoadWorld();
}

async function betaRefreshOnboardingPanel() {
  const card = window.__AURION_$("betaOnboardingCard");
  if (!card) return;
  const titleEl = window.__AURION_$("betaOnbTitle");
  const hintEl = window.__AURION_$("betaOnbHint");
  const progEl = window.__AURION_$("betaOnbProgress");
  const ackBtn = window.__AURION_$("betaOnbAckBtn");
  const goRep = window.__AURION_$("betaOnbGoReports");
  const claimBox = window.__AURION_$("betaClaimNameBox");

  try {
    const pid = playerId();
    if (!pid) return;
    try { if (card) card.style.display = ''; } catch(e) {}
    const r = await fetch(apiBase() + "/api/game/onboarding/state?player_id=" + encodeURIComponent(pid), { headers: authHeaders() });
    const j = await r.json();
    if (!r.ok) {
      betaToastFromHttp(r.status, j);
      return;
    }

    const cur = (j && j.current) ? j.current : {};
    const curTitle = (cur && (cur.title || cur.id)) ? (cur.title || cur.id) : "—";
    const curHint = (cur && (cur.hint || (cur.complete_when && cur.complete_when.type === 'CLIENT_ACK' ? 'Confirm you did this.' : ''))) ? (cur.hint || "") : "";

    progEl.innerText = (j.steps_total ? ("Step " + j.step + "/" + j.steps_total) : "Onboarding") + " • " + (j.status || "");
    titleEl.innerText = curTitle;
    hintEl.innerText = curHint || "";

    __betaOnbCurId = String(cur && cur.id ? cur.id : '');
    __betaOnbCurType = String(cur && cur.type ? cur.type : (cur && cur.complete_when && cur.complete_when.type ? cur.complete_when.type : ''));

    __betaOnbCurrentAckKey = null;
    ackBtn.style.display = "none";
    goRep.style.display = "none";
    const autoBtn = window.__AURION_$('betaOnbAutoStep');
    const choices = window.__AURION_$('betaOnbChoices');
    if (autoBtn) autoBtn.style.display = 'none';
    if (choices) choices.style.display = 'none';

    const cw = (cur && cur.complete_when) ? cur.complete_when : null;
    if (cw && cw.type === 'CLIENT_ACK' && cw.key) {
      __betaOnbCurrentAckKey = String(cw.key);
      // For choose_path we render explicit choice buttons instead of generic ack.
      if (__betaOnbCurId === 'choose_path' && choices) {
        choices.style.display = '';
      } else {
        ackBtn.style.display = "";
      }
    }

    // Show safe auto-step helper on ACTION steps (farm/train/attack).
    if (autoBtn && String(cur && cur.type || '') === 'ACTION') {
      autoBtn.style.display = '';
    }

    // If onboarding reached "view_report_replay", guide player to Reports.
    if (cur && String(cur.id || '') === 'view_report_replay') {
      goRep.style.display = "";
      try { travianTab('reports'); } catch(e) {}
    }

    // Show claim name once we reach the optional step.
    let showClaim = (cur && String(cur.id || '') === 'claim_identity');

    // Also show claim UI if player has no name but onboarding is DONE.
    try {
      const rMe = await fetch(apiBase() + "/api/game/me?player_id=" + encodeURIComponent(pid), { headers: authHeaders() });
      const jMe = await rMe.json();
      const nm = (jMe && (jMe.name || (jMe.player && jMe.player.name))) ? (jMe.name || (jMe.player && jMe.player.name)) : '';
      if (!String(nm||'').trim() && String(j.status||'') === 'DONE') showClaim = true
    } catch(e) {}

    claimBox.style.display = showClaim ? "" : "none";

  } catch (e) {
    betaToast("Onboarding error: " + e);
  }
}

async function betaOnboardingAckCurrent() {
  const pid = playerId();
  const key = __betaOnbCurrentAckKey;
  if (!pid || !key) return;
  try {
    const r = await fetch(apiBase() + "/api/game/onboarding/ack", {
      method: "POST",
      headers: Object.assign({"Content-Type":"application/json"}, authHeaders()),
      body: JSON.stringify({ player_id: pid, key: key })
    });
    const j = await r.json();
    if (!r.ok) { betaToastFromHttp(r.status, j); return; }
    await betaRefreshOnboardingPanel();
  } catch (e) {
    betaToast("Ack failed: " + e);
  }
}


// Player-facing: pick an onboarding vibe (client-side), then ACK the step.
function betaOnboardingChoosePath(which) {
  try {
    const w = String(which || '').toLowerCase();
    if (w === 'eco' || w === 'war') {
      try { window.localStorage.setItem('aurion_onb_path', w); } catch(e) {}
      try { betaToast(w === 'eco' ? 'Economy path selected.' : 'War path selected.'); } catch(e) {}
    }
  } catch(e) {}
  // Complete the step (path_chosen)
  try { betaOnboardingAckCurrent(); } catch(e) {}
}

// Player-facing: if the player is registered but no village exists yet,
// push the onboarding machine forward until a village is created.
// This is a *hard* UX guard: no village means no game.
async function createVillageNow() {
  const pid = playerId();
  if (!pid) return;
  // If we don't have an auth token yet (common on first open in web mode),
  // start a proper session first.
  if (!getWebToken()) {
    const desiredName = (lsGet("aurion_desired_name") || "").trim();
    try { await ensureWebGuestSession(desiredName || ""); } catch (e) {}
  }
  try { betaToast('Creating village…'); } catch(e) {}
  try {
    // If session/start already produced a village_id, just refresh.
    const vid = String(lsGet("aurion_village_id") || "");
    if (vid) {
      setTimeout(() => { try { refreshAll(); } catch(e) {} }, 200);
      setTimeout(() => { try { if (typeof travianTab === 'function') travianTab('map'); } catch(e) {} }, 400);
      return;
    }
    if (window.__AURION_ONB_ADV_INFLIGHT) { try { betaToast("Busy…"); } catch(e) {} return; }
    window.__AURION_ONB_ADV_INFLIGHT = true;
    const r = await fetch(apiBase() + '/api/game/onboarding/advance', {
      method: 'POST',
      headers: Object.assign({'Content-Type':'application/json'}, authHeaders()),
      body: JSON.stringify({ player_id: pid, mode: 'AUTO', max_steps: 8 })
    });
    const j = await r.json();
    if (!r.ok) { betaToastFromHttp(r.status, j); return; }
    // Give ticker a moment, then refresh the world.
    setTimeout(() => { try { refreshAll(); } catch(e) {} }, 900);
    setTimeout(() => {
      try {
        // Move the player to the game board.
        if (typeof travianTab === 'function') travianTab('map');
      } catch(e) {}
    }, 1200);
  } catch(e) {
    try { window.__AURION_ONB_ADV_INFLIGHT = false; } catch(e2) {}
    betaToast('Create village failed: ' + e);
  }
}

// Export for onclick bindings from index.html (kept minimal on purpose).
window.createVillageNow = createVillageNow;

// Player-facing: safely auto-apply the current ACTION step(s) via server helper.
async function betaOnboardingAutoStep() {
  const pid = playerId();
  if (!pid) return;
  // Map current step → how many actions to apply (farm=1, train=2, attack=3).
  const id = String(__betaOnbCurId || '');
  let maxSteps = 3;
  if (id === 'build_farm') maxSteps = 1;
  else if (id === 'train_units') maxSteps = 2;
  else if (id === 'attack_npc') maxSteps = 3;
  try { betaToast('Queuing safe demo actions…'); } catch(e) {}
  try {
    if (window.__AURION_ONB_ADV_INFLIGHT) { try { betaToast("Busy…"); } catch(e) {} return; }
    window.__AURION_ONB_ADV_INFLIGHT = true;
    const r = await fetch(apiBase() + '/api/game/onboarding/advance', {
      method: 'POST',
      headers: Object.assign({'Content-Type':'application/json'}, authHeaders()),
      body: JSON.stringify({ player_id: pid, mode: 'AUTO', max_steps: maxSteps })
    });
    const j = await r.json();
    if (!r.ok) { betaToastFromHttp(r.status, j); return; }
    try { betaToast('Queued: ' + JSON.stringify(j.applied || []), 2400); } catch(e) {}
    // Give ticker a moment, then refresh UI+onboarding.
    setTimeout(() => { try { refreshAll(); } catch(e) {} }, 900);
    setTimeout(() => { try { betaRefreshOnboardingPanel(); } catch(e) {} }, 1200);
  } catch(e) {
    try { window.__AURION_ONB_ADV_INFLIGHT = false; } catch(e2) {}
    betaToast('Auto-step failed: ' + e);
  }
}

function _betaValidateName(name) {
  const n = String(name || '').trim();
  if (n.length < 2 || n.length > 20) return "bad_length";
  if (!/^[A-Za-z0-9 _\-]+$/.test(n)) return "bad_charset";
  return null;
}

async function betaClaimName() {
  const pid = playerId();
  const input = window.__AURION_$('betaNameInput');
  const out = window.__AURION_$('betaNameOut');
  if (!pid || !input || !out) return;
  const name = String(input.value || '').trim();
  const err = _betaValidateName(name);
  if (err) {
    out.innerText = "Invalid name: " + err;
    betaToast("Invalid name.");
    return;
  }
  out.innerText = "Claiming...";
  try {
    const r = await fetch(apiBase() + "/api/game/player/claim_name", {
      method: "POST",
      headers: Object.assign({"Content-Type":"application/json"}, authHeaders()),
      body: JSON.stringify({ player_id: pid, name: name })
    });
    const j = await r.json();
    if (!r.ok) {
      betaToastFromHttp(r.status, j);
      out.innerText = "ERROR: " + (j && j.error ? j.error : JSON.stringify(j));
      return;
    }
    out.innerText = "OK";
    betaToast("Name claimed: " + name);
    await betaRefreshOnboardingPanel();
    try { refreshAll(); } catch(e) {}
  } catch (e) {
    betaToast("Claim failed: " + e);
    out.innerText = "ERROR";
  }
}

async function betaLoadWorld() {
  const out = window.__AURION_$("betaStartOut");
  out.innerText = "Loading world...";
  // Poll until village exists (ticker applies REGISTER)
  let okVillage = false;
  for (let i = 0; i < 30; i++) {
    try {
      const r2 = await fetch(apiBase() + "/api/game/me?player_id=" + encodeURIComponent(playerId()), { headers: authHeaders() });
      const j2 = await r2.json();
      if (r2.ok && j2 && (j2.village_id || (j2.village && j2.village.id))) {
        okVillage = true;
        break;
      }
    } catch(e) {}
    await new Promise(res => setTimeout(res, 400));
  }

  if (!okVillage) {
    out.innerText = "Started (waiting for village...)";
  } else {
    try {
      await fetch(apiBase() + "/api/game/world_map?player_id=" + encodeURIComponent(playerId()) + "&radius=5", { headers: authHeaders() });
    } catch(e) {}
    // Show onboarding panel (player-facing).
    try {
      const onb = window.__AURION_$("betaOnboardingCard");
      if (onb) onb.style.display = "";
    } catch(e) {}

    // Start polling onboarding so player always sees the next step.
    try {
      if (__betaOnbPoll) { clearInterval(__betaOnbPoll); __betaOnbPoll = null; }
      await betaRefreshOnboardingPanel();
      __betaOnbPoll = setInterval(() => { try { betaRefreshOnboardingPanel(); } catch(e) {} }, 1200);
    } catch(e) {}

    // KROK 21: Auto-switch to Village tab and show "what to do"
    try {
      if (typeof travianTab === 'function') travianTab('village');
      const tr = window.__AURION_$('travianRoot');
      if (tr) tr.style.display = '';
      const bo = window.__AURION_$('betaOpenCard');
      if (bo) bo.style.display = 'none';
      // Show "what to do" hint
      const hintEl = window.__AURION_$('villageHint');
      if (hintEl) {
        hintEl.style.display = 'block';
        hintEl.innerHTML = '<div class="small" style="padding:8px; background:rgba(100,150,200,0.1); border-radius:4px; margin-top:6px;"><b>What to do:</b> Build a farm, train units, then attack an NPC village to get your first battle report.</div>';
      }
    } catch(e) {}

    out.innerText = "Ready: world loaded";
  }

  if (typeof refreshAll === "function") {
    refreshAll();
  }
  if (typeof travianTab === "function") {
    travianTab("village");
    const tr = window.__AURION_$("travianRoot");
    if (tr) tr.style.display = "";
    // Don't hide the launcher unless we have a session; this prevents a blank UI
    // if bootstrap/auth fails.
    try {
      const pid = (typeof playerId === 'function') ? String(playerId() || '').trim() : '';
      const bo = window.__AURION_$("betaOpenCard");
      if (bo) bo.style.display = pid ? "none" : "";
    } catch(e) {}
  }
}


async function betaUseLastSession() {
  const out = window.__AURION_$('betaStartOut');
  try {
    const pid = String(window.localStorage.getItem('aurion.last_player_id')||'').trim();
    if (!pid) { out.innerText = 'No last session saved.'; return; }
    try { window.__AURION_$('playerIdBox').innerText = playerId(); } catch(e) {}
    out.innerText = 'Resuming: player_id=' + pid;
    if (typeof refreshAll === 'function') { await refreshAll(); }
    // KROK 21: Auto-switch to Village tab and show Reports badge if new reports exist
    try {
      if (typeof travianTab === 'function') travianTab('village');
      const tr=window.__AURION_$('travianRoot'); if (tr) tr.style.display='';
      const bo=window.__AURION_$('betaOpenCard'); if (bo) bo.style.display='none';
      // Check for new reports and show badge
      try {
        const rMe = await fetch(apiBase() + "/api/game/me?player_id=" + encodeURIComponent(pid), { headers: authHeaders() });
        const jMe = await rMe.json();
        const reportsCount = (jMe && jMe.reports_count) ? Number(jMe.reports_count) : 0;
        if (reportsCount > 0) {
          const tabReports = window.__AURION_$('tab_reports');
          if (tabReports) {
            const badge = document.createElement('span');
            badge.style.cssText = 'background:#ff4444; color:#fff; border-radius:10px; padding:2px 6px; font-size:11px; margin-left:4px;';
            badge.textContent = String(reportsCount);
            badge.id = 'reportsBadge';
            if (!tabReports.querySelector('#reportsBadge')) {
              tabReports.appendChild(badge);
            } else {
              tabReports.querySelector('#reportsBadge').textContent = String(reportsCount);
            }
          }
        }
      } catch(e) {}
    } catch(e) {}
    // persist stamp
    try { window.localStorage.setItem('aurion.last_session_stamp', String(Date.now())); } catch(e) {}
  } catch (e) {
    out.innerText = 'ERROR: ' + e;
  }
}

async function betaStartNewWorld() {
  const out = window.__AURION_$("betaStartOut");
  out.innerText = "Starting...";
  try {
    // One-click start: backend is the SSOT for allocating guest id, bootstrapping
    // a clean workdir, and creating the initial village.
    // UI must NOT hard-require nickname/village_name inputs.
    const nickInput = window.__AURION_$("regNickname");
    const vnameInput = window.__AURION_$("regVillageName");
    const desiredName = (nickInput && typeof nickInput.value === "string") ? nickInput.value.trim() : "";
    const desiredVillageName = (vnameInput && typeof vnameInput.value === "string") ? vnameInput.value.trim() : "";

    const r = await fetch(apiBase() + "/api/game/session/start", {
      method: "POST",
      headers: Object.assign({"Content-Type":"application/json"}, authHeaders()),
      body: JSON.stringify({
        client: "web",
        version: (window.RELEASE_LABEL||"").toString() || null,
        desired_name: desiredName || null,
        desired_village_name: desiredVillageName || null,
      })
    });
    const j = await r.json();
    if (!r.ok) {
      betaToastFromHttp(r.status, j);
      out.innerText = "ERROR: " + (j && (j.error || j.detail) ? (j.error || j.detail) : JSON.stringify(j));
      return;
    }
    try {
      window.localStorage.setItem("aurion.last_player_id", String(j.player_id||""));
      window.localStorage.setItem("aurion.last_session_stamp", String(Date.now()));
      if (j && j.session_token) window.localStorage.setItem("aurion_session_token", String(j.session_token));
    } catch(e) {}
    {
      const el = window.__AURION_$("playerIdBox");
      if (el) el.innerText = playerId();
    }
    
    // B1: REGISTER is done by backend via /api/game/session/start, UI just refreshes state.
    // UI must stay usable even when inputs are empty.
    // C2: Visible error signals in critical paths + KROK 10: Structured Doctor log
    try {
      if (typeof uiDoctorHeader === 'function') uiDoctorHeader("betaStartNewWorld");
      const nick = desiredName;
      const vname = desiredVillageName;
      
      if (typeof uiDoctorKV === 'function') {
        uiDoctorKV("endpoint", "POST /api/game/session/start");
        uiDoctorKV("nickname", nick || "(empty)");
        uiDoctorKV("village_name", vname || "(empty)");
      }
      
      // If user did not provide names, fill deterministic placeholders so the
      // UI doesn't look "empty". This is UI-only; backend state remains SSOT.
      try {
        if (nickInput && !nickInput.value) nickInput.value = String(j.player_id || "");
        if (vnameInput && !vnameInput.value) vnameInput.value = String((j.player_id || "guest") + "_village");
      } catch(e) {}
      
      // Backend already did REGISTER via session/start, just refresh state and show UI
      await loadStatus();
      travianTab("map");
      try { if (typeof loadMap === 'function') await loadMap(); } catch(e) {}
      out.innerText = "Village created! Welcome to Aurion.";
      if (typeof uiDoctorKV === 'function') uiDoctorKV("result", "success");
      
      // Show Quest panel
      try {
        await loadQuests();
      } catch(e) {
        betaToast("Failed to load quests: " + e);
        if (typeof uiDoctorKV === 'function') uiDoctorKV("loadQuests_error", String(e).substring(0, 100));
      }
    } catch (e) {
      out.innerText = "ERROR: " + e;
      betaToast("New Game error: " + e);
      if (typeof uiDoctorKV === 'function') {
        uiDoctorKV("error", String(e).substring(0, 100));
        if (e.stack) uiDoctorKV("stack", String(e.stack).split('\n')[0]);
      }
    }
  } catch (e) {
    out.innerText = "ERROR: " + e;
  }
}

async function betaChooseSpawn() {
  const out = window.__AURION_$("betaStartOut");
  const box = window.__AURION_$("betaSpawnOptions");
  if (!box) { out.innerText = "ERROR: missing UI box"; return; }
  out.innerText = "Loading spawn options...";
  box.style.display = "none";
  box.innerHTML = "";

  try {
    const pid = playerId() || "guest";
    const r = await fetch(apiBase() + "/api/game/spawn/options?player_id=" + encodeURIComponent(pid), { headers: authHeaders() });
    const j = await r.json();
    if (!r.ok) {
      betaToastFromHttp(r.status, j);
      out.innerText = "ERROR: " + (j && (j.error || j.detail) ? (j.error || j.detail) : JSON.stringify(j));
      return;
    }
    const opts = Array.isArray(j.options) ? j.options : [];
    if (!opts.length) {
      out.innerText = "No spawn options";
      return;
    }

    box.style.display = "grid";
    for (const o of opts) {
      const card = document.createElement("div");
      card.className = "travianCard";
      const title = document.createElement("h3");
      title.textContent = `(${o.x}, ${o.y})`;
      const reason = document.createElement("div");
      reason.className = "small";
      reason.style.opacity = "0.85";
      reason.textContent = (o.reason || "").toString();
      const btn = document.createElement("button");
      btn.textContent = "Choose";
      btn.onclick = () => betaPickSpawn(String(o.id || ""));
      card.appendChild(title);
      card.appendChild(reason);
      card.appendChild(document.createElement("div"));
      card.appendChild(btn);
      box.appendChild(card);
    }
    out.innerText = "Choose your start position:";
  } catch (e) {
    betaToast("Network error: " + e);
    out.innerText = "ERROR: " + e;
  }
}

async function betaPickSpawn(optionId) {
  const out = window.__AURION_$("betaStartOut");
  if (!optionId) { out.innerText = "Missing option id"; return; }
  out.innerText = "Choosing...";
  try {
    const r2 = await fetch(apiBase() + "/api/game/spawn/choose", {
      method: "POST",
      headers: Object.assign({"Content-Type":"application/json"}, authHeaders()),
      body: JSON.stringify({ player_id: (playerId() || "guest"), option_id: optionId, desired_name: null })
    });
    const j2 = await r2.json();
    if (!r2.ok) {
      betaToastFromHttp(r2.status, j2);
      out.innerText = "ERROR: " + (j2 && (j2.error || j2.detail) ? (j2.error || j2.detail) : JSON.stringify(j2));
      return;
    }
    try {
      window.localStorage.setItem("aurion.last_player_id", String(j2.player_id||""));
      window.localStorage.setItem("aurion.last_session_stamp", String(Date.now()));
    } catch(e) {}
    {
      const el = window.__AURION_$("playerIdBox");
      if (el) el.innerText = playerId();
    }
    await betaLoadWorld();
  } catch (e) {
    betaToast("Network error: " + e);
    out.innerText = "ERROR: " + e;
  }
}


async function betaRunOnboardingAuto() {
  const out = window.__AURION_$("betaStartOut");
  const pid = playerId();
  out.innerText = "Enqueue onboarding AUTO...";
  try {
    const r = await fetch(apiBase() + "/api/game/onboarding/advance", {
      method: "POST",
      headers: Object.assign({"Content-Type":"application/json"}, authHeaders()),
      body: JSON.stringify({ player_id: pid, mode: "AUTO", max_steps: 6 })
    });
    const j = await r.json();
    if (!r.ok) {
      out.innerText = "ERROR: " + JSON.stringify(j);
      return;
    }
    out.innerText = "AUTO queued: " + JSON.stringify(j.applied || []);
    // show status shortly after
    setTimeout(betaRefreshOnboarding, 800);
  } catch (e) {
    out.innerText = "ERROR: " + e;
  }
}

async function betaRefreshOnboarding() {
  const out = window.__AURION_$("betaStartOut");
  const pid = playerId();
  try {
    const r = await fetch(apiBase() + "/api/game/onboarding/state?player_id=" + encodeURIComponent(pid), { headers: authHeaders() });
    const j = await r.json();
    if (!r.ok) {
      out.innerText = "ERROR: " + JSON.stringify(j);
      return;
    }
    const cur = (j.current && j.current.title) ? j.current.title : (j.current && j.current.id) ? j.current.id : "(unknown)";
    out.innerText = "Onboarding: step " + j.step + "/" + j.steps_total + " • current=" + cur + " • status=" + j.status;
  } catch (e) {
    out.innerText = "ERROR: " + e;
  }
}


// -------------------------
// Alliances v0 UI
// -------------------------
// KROK 26: Enhanced Alliance UX with members list, roles, and leader actions
async function loadAlliance(){
  const out=window.__AURION_$('allianceOut');
  const pid=playerId();
  if (!out) return;
  if (!pid){ out.innerText='(no player_id)'; return; }
  try{
    const r=await fetch(apiBase()+'/api/game/alliances?player_id='+encodeURIComponent(pid),{headers:authHeaders()});
    const j=await r.json();
    if (!r.ok){ betaToastFromHttp(r.status,j); out.innerText='ERROR'; return; }
    const a=j.alliance;
    if (!a){ out.innerText='Not in an alliance.'; return; }
    const mem=Array.isArray(a.members)?a.members:[];
    const role=a.role||'member';
    const membersCount=a.members_count||mem.length||0;
    const membersMap=a.members_map||{};
    const isLeader=role==='leader';
    const createdBy=a.created_by||'';
    const createdTick=a.created_tick||0;
    
    let html='<div><span class="pill">'+(a.tag||'')+'</span> <strong>'+(a.name||'')+'</strong></div>';
    html+='<div class="small" style="margin-top:6px;">Role: <strong>'+role+'</strong> | Members: '+membersCount+'</div>';
    if(createdBy) html+='<div class="small" style="opacity:.8;">Created by: '+escapeHtml(createdBy)+' | Tick: '+createdTick+'</div>';
    
    // KROK 26: Members list with roles
    html+='<div class="small" style="margin-top:8px;"><b>Members:</b></div>';
    html+='<div style="max-height:200px; overflow:auto; margin-top:4px;">';
    if(mem.length===0){
      html+='<div class="small" style="opacity:.7;">(no members)</div>';
    }else{
      for(const pid2 of mem){
        const memInfo=membersMap[pid2]||{};
        const memRole=memInfo.role||'member';
        const isMe=pid2===pid;
        html+='<div class="small" style="padding:4px; border-bottom:1px solid rgba(255,255,255,.1);">';
        html+=escapeHtml(pid2)+(isMe?' <span class="pill" style="font-size:10px;">You</span>':'');
        html+=' <span class="pill" style="font-size:10px; background:'+(memRole==='leader'?'#ffaa44':'#7ee787')+'; color:#000;">'+escapeHtml(memRole)+'</span>';
        if(isLeader && !isMe && memRole!=='leader'){
          html+=' <button style="padding:4px 8px; font-size:11px; margin-left:4px;" onclick="allianceKickMember(\''+escapeJs(pid2)+'\')">Kick</button>';
        }
        html+='</div>';
      }
    }
    html+='</div>';
    
    // KROK 26: Leader actions
    if(isLeader){
      html+='<div style="margin-top:10px; padding-top:8px; border-top:1px solid rgba(255,255,255,.2);">';
      html+='<div class="small"><b>Leader Actions</b></div>';
      html+='<div class="row" style="flex-wrap:wrap; gap:6px; margin-top:6px;">';
      html+='<input id="alRenameInput" placeholder="New name" style="max-width:180px;" />';
      html+='<button onclick="allianceRename()">Rename</button>';
      html+='</div>';
      html+='<div class="row" style="flex-wrap:wrap; gap:6px; margin-top:6px;">';
      html+='<select id="alTransferSelect" style="max-width:200px;">';
      html+='<option value="">Select member</option>';
      for(const pid2 of mem){
        if(pid2!==pid){
          const memInfo=membersMap[pid2]||{};
          if(memInfo.role!=='leader'){
            html+='<option value="'+escapeHtml(pid2)+'">'+escapeHtml(pid2)+'</option>';
          }
        }
      }
      html+='</select>';
      html+='<button onclick="allianceTransferLeader()">Transfer Leadership</button>';
      html+='</div>';
      html+='</div>';
    }
    
    out.innerHTML=html;
    
    // KROK 26: Load alliance feed (chat stub)
    try{
      await loadAllianceFeed(a.tag);
    }catch(e){}
  }catch(e){ out.innerText='ERROR: '+e; }
}

// KROK 26: Alliance feed (chat stub) - shows alliance events
async function loadAllianceFeed(tag){
  const feedBox=window.__AURION_$('allianceFeed');
  if(!feedBox || !tag) return;
  const pid=playerId();
  try{
    const r=await fetch(_apiUrl('/api/game/activity?player_id=' + encodeURIComponent(pid) + '&limit=50'),{headers:authHeaders()});
    const j=await r.json();
    if(!r.ok) return;
    const items=Array.isArray(j.items)?j.items:[];
    const allianceEvents=items.filter(ev=>{
      const type=ev.type||'';
      const payload=ev.payload||{};
      return (type.startsWith('alliance_') && payload.tag===tag);
    }).slice(0,20);
    
    if(allianceEvents.length===0){
      feedBox.innerHTML='<div class="small" style="opacity:.7;">(no alliance events yet)</div>';
    }else{
      let html='<div class="small"><b>Alliance Feed</b></div><div style="max-height:160px; overflow:auto; margin-top:6px;">';
      for(const ev of allianceEvents.reverse()){
        const type=ev.type||'event';
        const tick=ev.tick||0;
        const player=ev.player_id||'';
        const payload=ev.payload||{};
        html+='<div class="small" style="padding:4px; border-bottom:1px solid rgba(255,255,255,.1);">';
        html+='<span style="opacity:.8;">t'+tick+'</span> ';
        html+=escapeHtml(type.replace('alliance_',''))+' by '+escapeHtml(player);
        if(payload.member_id) html+=' ('+escapeHtml(payload.member_id)+')';
        if(payload.new_name) html+=' → '+escapeHtml(payload.new_name);
        html+='</div>';
      }
      html+='</div>';
      feedBox.innerHTML=html;
    }
  }catch(e){}
}

async function allianceKickMember(memberId){
  const pid=playerId();
  if(!pid || !memberId){ betaToast('missing player/member'); return; }
  if(!confirm('Kick '+memberId+' from alliance?')) return;
  try{
    const hasInit=!!(window.Telegram&&Telegram.WebApp&&Telegram.WebApp.initData);
    const url=hasInit?'/api/game/alliance/kick':'/api/game/alliance/kick?player_id='+encodeURIComponent(pid);
    const r=await fetch(apiBase()+url,{
      method:'POST',
      headers:Object.assign({'Content-Type':'application/json'},authHeaders()),
      body:JSON.stringify({player_id:pid,member_id:memberId,client_request_id:reqId('al_kick_'+memberId)})
    });
    const j=await r.json();
    if(!r.ok){ betaToastFromHttp(r.status,j); return; }
    betaToast('Member kicked');
    await loadAlliance();
    try{ await refreshAll(); }catch(e){}
  }catch(e){ betaToast('ERROR: '+e); }
}

async function allianceRename(){
  const pid=playerId();
  const newName=(window.__AURION_$('alRenameInput')?.value||'').trim();
  if(!pid || !newName){ betaToast('missing player/name'); return; }
  try{
    const hasInit=!!(window.Telegram&&Telegram.WebApp&&Telegram.WebApp.initData);
    const url=hasInit?'/api/game/alliance/rename':'/api/game/alliance/rename?player_id='+encodeURIComponent(pid);
    const r=await fetch(apiBase()+url,{
      method:'POST',
      headers:Object.assign({'Content-Type':'application/json'},authHeaders()),
      body:JSON.stringify({player_id:pid,name:newName,client_request_id:reqId('al_rename_'+newName)})
    });
    const j=await r.json();
    if(!r.ok){ betaToastFromHttp(r.status,j); return; }
    betaToast('Alliance renamed');
    if(window.__AURION_$('alRenameInput')) window.__AURION_$('alRenameInput').value='';
    await loadAlliance();
    try{ await refreshAll(); }catch(e){}
  }catch(e){ betaToast('ERROR: '+e); }
}

async function allianceTransferLeader(){
  const pid=playerId();
  const newLeaderId=(window.__AURION_$('alTransferSelect')?.value||'').trim();
  if(!pid || !newLeaderId){ betaToast('missing player/new leader'); return; }
  if(!confirm('Transfer leadership to '+newLeaderId+'?')) return;
  try{
    const hasInit=!!(window.Telegram&&Telegram.WebApp&&Telegram.WebApp.initData);
    const url=hasInit?'/api/game/alliance/transfer_leader':'/api/game/alliance/transfer_leader?player_id='+encodeURIComponent(pid);
    const r=await fetch(apiBase()+url,{
      method:'POST',
      headers:Object.assign({'Content-Type':'application/json'},authHeaders()),
      body:JSON.stringify({player_id:pid,new_leader_id:newLeaderId,client_request_id:reqId('al_transfer_'+newLeaderId)})
    });
    const j=await r.json();
    if(!r.ok){ betaToastFromHttp(r.status,j); return; }
    betaToast('Leadership transferred');
    await loadAlliance();
    try{ await refreshAll(); }catch(e){}
  }catch(e){ betaToast('ERROR: '+e); }
}

async function allianceCreate(){
  const pid=playerId();
  const tag=(window.__AURION_$('alTag')?.value||'').trim();
  const name=(window.__AURION_$('alName')?.value||'').trim();
  const out=window.__AURION_$('allianceOut');
  if (!pid){ betaToast('missing player'); return; }
  try{
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit 
      ? `/api/game/alliance/create` 
      : `/api/game/alliance/create?player_id=${encodeURIComponent(pid)}`;
    const r=await fetch(apiBase()+url,{
      method:'POST',
      headers:Object.assign({'Content-Type':'application/json'},authHeaders()),
      body:JSON.stringify({tag:tag,name:name})
    });
    const j=await r.json();
    if (!r.ok){ betaToastFromHttp(r.status,j); out.innerText='ERROR: '+(j.error||JSON.stringify(j)); return; }
    betaToast('Alliance created');
    await loadAlliance();
    try{ await refreshAll(); }catch(e){}
  }catch(e){ out.innerText='ERROR: '+e; }
}

async function allianceJoin(){
  const pid=playerId();
  const tag=(window.__AURION_$('alJoinTag')?.value||'').trim();
  const out=window.__AURION_$('allianceOut');
  if (!pid){ betaToast('missing player'); return; }
  try{
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit 
      ? `/api/game/alliance/join` 
      : `/api/game/alliance/join?player_id=${encodeURIComponent(pid)}`;
    const r=await fetch(apiBase()+url,{
      method:'POST',
      headers:Object.assign({'Content-Type':'application/json'},authHeaders()),
      body:JSON.stringify({tag:tag})
    });
    const j=await r.json();
    if (!r.ok){ betaToastFromHttp(r.status,j); out.innerText='ERROR: '+(j.error||JSON.stringify(j)); return; }
    betaToast('Joined '+tag.toUpperCase());
    await loadAlliance();
    try{ await refreshAll(); }catch(e){}
  }catch(e){ out.innerText='ERROR: '+e; }
}

async function allianceLeave(){
  const pid=playerId();
  const out=window.__AURION_$('allianceOut');
  if (!pid){ betaToast('missing player'); return; }
  try{
    const r=await fetch(apiBase()+'/api/game/alliances/leave',{
      method:'POST',
      headers:Object.assign({'Content-Type':'application/json'},authHeaders()),
      body:JSON.stringify({player_id:pid})
    });
    const j=await r.json();
    if (!r.ok){ betaToastFromHttp(r.status,j); out.innerText='ERROR'; return; }
    betaToast('Left alliance');
    await loadAlliance();
    try{ await refreshAll(); }catch(e){}
  }catch(e){ out.innerText='ERROR: '+e; }
}

// -------------------------
// Market v0 UI
// -------------------------
function _parseResMap(s){
  const out={};
  const parts=String(s||'').split(',');
  for (const p of parts){
    const t=p.trim();
    if (!t) continue;
    const kv=t.split(':');
    if (kv.length!==2) continue;
    const k=kv[0].trim();
    const v=parseInt(kv[1].trim(),10);
    if (!k) continue;
    if (!Number.isFinite(v) || v<=0) continue;
    out[k]=v;
  }
  return out;
}

async function marketCreateOffer(){
  const pid = playerId();
  const out = window.__AURION_$('marketOut');
  if (!pid){ betaToast('missing player'); return; }

  const readNum = (id) => {
    const el = window.__AURION_$(id);
    if (!el) return 0;
    const v = parseInt(String(el.value||'').trim() || '0', 10);
    return Number.isFinite(v) ? Math.max(0, v) : 0;
  };

  // Prefer the friendly numeric inputs.
  const give = {
    wood: readNum('mkGiveWood'),
    clay: readNum('mkGiveClay'),
    iron: readNum('mkGiveIron'),
    food: readNum('mkGiveFood'),
  };
  const get = {
    wood: readNum('mkGetWood'),
    clay: readNum('mkGetClay'),
    iron: readNum('mkGetIron'),
    food: readNum('mkGetFood'),
  };

  const anyNum = Object.values(give).some(x=>x>0) || Object.values(get).some(x=>x>0);
  let giveObj = {};
  let getObj = {};

  if (anyNum){
    for (const k of ['wood','clay','iron','food']){
      if (give[k] > 0) giveObj[k] = give[k];
      if (get[k] > 0) getObj[k] = get[k];
    }
  } else {
    // Fallback: advanced raw input (comma-separated key:value)
    const giveStr = (window.__AURION_$('mkGive')?.value || '').trim();
    const getStr = (window.__AURION_$('mkGet')?.value || '').trim();
    giveObj = _parseResMap(giveStr);
    getObj = _parseResMap(getStr);
  }

  out.innerText = 'Creating offer...';
  try{
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit 
      ? `/api/game/market/create_offer` 
      : `/api/game/market/create_offer?player_id=${encodeURIComponent(pid)}`;
    const r = await fetch(apiBase() + url, {
      method: 'POST',
      headers: Object.assign({'Content-Type':'application/json'}, authHeaders()),
      body: JSON.stringify({give: giveObj, get: getObj})
    });
    const j = await r.json();
    if (!r.ok){ betaToastFromHttp(r.status, j); out.innerText = 'ERROR: ' + (j.error || JSON.stringify(j)); return; }
    betaToast('Offer created');

    // Clear inputs
    for (const id of ['mkGiveWood','mkGiveClay','mkGiveIron','mkGiveFood','mkGetWood','mkGetClay','mkGetIron','mkGetFood']){
      const el = window.__AURION_$(id); if (el) el.value = '';
    }
    const a = window.__AURION_$('mkGive'); if (a) a.value = '';
    const b = window.__AURION_$('mkGet'); if (b) b.value = '';

    await marketLoadOffers();
    try{ await refreshAll(); }catch(e){}
  }catch(e){ out.innerText = 'ERROR: ' + e; }
}

// KROK 25: Enhanced Market UX with filters and detail view
async function marketLoadOffers(){
  const out=window.__AURION_$('marketOut');
  if (!out) return;
  const pid = playerId();
  out.innerText='Loading offers...';
  try{
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    // KROK 25: Add status and my_offers filters
    const statusFilter = (window.__AURION_$('marketStatusFilter')?.value || 'OPEN').toUpperCase();
    const myOffersOnly = window.__AURION_$('marketMyOffers')?.checked || false;
    let url = hasInit 
      ? `/api/game/market/list_offers?status=${encodeURIComponent(statusFilter)}&limit=50` 
      : `/api/game/market/list_offers?player_id=${encodeURIComponent(pid)}&status=${encodeURIComponent(statusFilter)}&limit=50`;
    if (myOffersOnly) {
      url += `&filter_player_id=${encodeURIComponent(pid)}`;
    }
    const r=await fetch(apiBase()+url,{headers:authHeaders()});
    const j=await r.json();
    if (!r.ok){ betaToastFromHttp(r.status,j); out.innerText='ERROR'; return; }
    const items=Array.isArray(j.offers)?j.offers:(Array.isArray(j.items)?j.items:[]);
    
    // Create or get offers container
    let box = window.__AURION_$('marketOffers');
    if (!box) {
      const marketCard = window.__AURION_$('marketCard');
      if (marketCard) {
        box = document.createElement('div');
        box.id = 'marketOffers';
        box.style.marginTop = '8px';
        marketCard.appendChild(box);
      }
    }
    
    if (box) {
      box.innerHTML='';
      if (!items.length) {
        box.innerHTML = '<div class="small" style="opacity:.7;">No offers found.</div>';
      } else {
        for (const it of items){
          const card=document.createElement('div');
          card.className='travianCard';
          card.style.marginTop='8px';
          card.style.cursor='pointer';
          const oid = it.offer_id || it.id || 'offer';
          const status = it.status || 'UNKNOWN';
          const creator = it.creator_id || '';
          const createdTick = it.created_tick || 0;
          const give = it.give || {};
          const get = it.get || {};
          
          const h=document.createElement('h3');
          h.style.marginTop='0';
          h.innerHTML=`${escapeHtml(oid)} <span class="pill" style="font-size:10px;">${escapeHtml(status)}</span>`;
          
          const d=document.createElement('div');
          d.className='small';
          d.style.marginTop='6px';
          d.innerHTML=`<div><b>Give:</b> ${_fmtRes(give)}</div><div style="margin-top:4px;"><b>Get:</b> ${_fmtRes(get)}</div>`;
          if (creator) {
            d.innerHTML += `<div style="margin-top:4px; opacity:.8;">Seller: ${escapeHtml(creator)} | Created: tick ${createdTick}</div>`;
          }
          
          // KROK 25: Offer detail view on click
          card.onclick = () => {
            const detailBox = window.__AURION_$('marketOfferDetail');
            if (!detailBox) return;
            detailBox.style.display = detailBox.style.display === 'none' ? 'block' : 'none';
            if (detailBox.style.display !== 'none') {
              detailBox.innerHTML = `
                <div class="small"><b>Offer Detail</b></div>
                <div class="small" style="margin-top:6px;">ID: ${escapeHtml(oid)}</div>
                <div class="small">Status: ${escapeHtml(status)}</div>
                <div class="small">Created: tick ${createdTick}</div>
                <div class="small">Seller: ${escapeHtml(creator)}</div>
                ${it.taken_by ? `<div class="small">Taken by: ${escapeHtml(it.taken_by)}</div>` : ''}
                ${it.taken_tick ? `<div class="small">Taken at: tick ${it.taken_tick}</div>` : ''}
                <div class="small" style="margin-top:6px;"><b>Give:</b> ${_fmtRes(give)}</div>
                <div class="small"><b>Get:</b> ${_fmtRes(get)}</div>
                <button style="margin-top:8px;" onclick="marketAcceptOffer('${escapeJs(oid)}'); window.__AURION_$('marketOfferDetail').style.display='none';">Accept Offer</button>
              `;
            }
          };
          
          const b=document.createElement('button');
          b.textContent=status === 'OPEN' ? 'Accept' : 'View';
          b.onclick=(e)=>{e.stopPropagation(); if(status==='OPEN') marketAcceptOffer(oid); else card.onclick();};
          b.style.marginTop='8px';
          
          card.appendChild(h); card.appendChild(d); card.appendChild(b);
          box.appendChild(card);
        }
      }
    }
    out.innerText='Offers: '+items.length;
  }catch(e){ out.innerText='ERROR: '+e; }
}

function _fmtRes(res) {
  if (!res || typeof res !== 'object') return '(empty)';
  const parts = [];
  for (const k of ['wood','clay','iron','food']) {
    const v = Number(res[k] || 0);
    if (v > 0) parts.push(`${k}:${_fmt(v)}`);
  }
  return parts.length ? parts.join(', ') : '(empty)';
}

async function marketAcceptOffer(offerId){
  const pid=playerId();
  const out=window.__AURION_$('marketOut');
  if (!pid){ betaToast('missing player'); return; }

  out.innerText='Accepting '+offerId+'...';
  try{
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const url = hasInit 
      ? `/api/game/market/accept_offer` 
      : `/api/game/market/accept_offer?player_id=${encodeURIComponent(pid)}`;
    const r=await fetch(apiBase()+url,{
      method:'POST',
      headers:Object.assign({'Content-Type':'application/json'},authHeaders()),
      body:JSON.stringify({offer_id:offerId, client_request_id: reqId('mk_accept_'+offerId)})
    });
    const j=await r.json();
    if (!r.ok){ betaToastFromHttp(r.status,j); out.innerText='ERROR: '+(j.error||JSON.stringify(j)); return; }
    
    // KROK 25: Enhanced before/after display
    const buyer = j.buyer || {};
    const before = buyer.before || {};
    const after = buyer.after || {};
    if (before && after && Object.keys(before).length && Object.keys(after).length) {
      const delta = {};
      for (const k of ['wood','clay','iron','food']) {
        const bv = Number(before[k] || 0);
        const av = Number(after[k] || 0);
        const d = av - bv;
        if (d !== 0) delta[k] = d;
      }
      let deltaStr = '';
      for (const k in delta) {
        const d = delta[k];
        deltaStr += `${k}: ${d > 0 ? '+' : ''}${_fmt(d)} `;
      }
      out.innerHTML = `
        <div class="small"><b>Offer accepted!</b></div>
        <div class="small" style="margin-top:6px;"><b>Before:</b> ${_fmtRes(before)}</div>
        <div class="small"><b>After:</b> ${_fmtRes(after)}</div>
        ${deltaStr ? `<div class="small" style="margin-top:4px; color:#7ee787;"><b>Delta:</b> ${deltaStr}</div>` : ''}
      `;
    } else {
      out.innerText='Accepted.';
    }
    betaToast('Offer accepted');
    await marketLoadOffers();
    try{ await refreshAll(); }catch(e){}
  }catch(e){ out.innerText='ERROR: '+e; }
}

// -------------------------
// Wallet (in-game ledger projection)
// -------------------------
async function loadWallet(){
  const out = window.__AURION_$('walletOut');
  const pid = playerId();
  if (!out) return;
  if (!pid){ out.textContent='(no player_id)'; return; }
  try{
    const r = await fetch(apiBase()+"/api/wallet/balance?player_id="+encodeURIComponent(pid), {headers: authHeaders()});
    const j = await r.json();
    if (!r.ok){ out.textContent = 'ERROR: '+String(j.error || JSON.stringify(j)); return; }
    const bal = (j && j.balance && typeof j.balance === 'object') ? j.balance : {};
    const keys = Object.keys(bal).sort();
    if (!keys.length){ out.textContent='(empty)'; return; }
    let lines = [];
    for (const k of keys){
      lines.push(String(k)+": "+String(bal[k]));
    }
    out.textContent = lines.join('\n');
  }catch(e){
    out.textContent = 'ERROR: '+String(e);
  }
}

// -------------------------
// Regions (read-only meta)
// -------------------------
async function loadRegions(){
  const out = window.__AURION_$('regionsOut');
  const pid = playerId();
  if (!out) return;
  if (!pid){ out.textContent='(no player_id)'; return; }
  try{
    const r1 = await fetch(apiBase()+"/api/game/regions?size=10&limit=30", {headers: authHeaders()});
    const j1 = await r1.json();
    if (!r1.ok){ out.textContent = 'ERROR: '+String(j1.error || JSON.stringify(j1)); return; }

    const r2 = await fetch(apiBase()+"/api/game/regions/player?player_id="+encodeURIComponent(pid)+"&size=10", {headers: authHeaders()});
    const j2 = await r2.json();
    if (!r2.ok){ out.textContent = 'ERROR: '+String(j2.error || JSON.stringify(j2)); return; }

    const items = (j1 && Array.isArray(j1.items)) ? j1.items : [];
    const regs = (j2 && Array.isArray(j2.regions)) ? j2.regions : [];
    const pen = (j2 && j2.prod_penalty_mult !== undefined) ? j2.prod_penalty_mult : 1.0;

    let lines = [];
    lines.push("YOUR_REGIONS: "+(regs.length ? regs.join(", ") : "(none)"));
    lines.push("PROD_PENALTY_MULT: "+String(pen));
    lines.push("");
    lines.push("TOP_REGIONS:");
    for (const it of items.slice(0, 20)){
      lines.push(String(it.region_id)+": "+String(it.score));
    }
    out.textContent = lines.join("\n");
  }catch(e){
    out.textContent = 'ERROR: '+String(e);
  }
}

// -------------------------
// Crafting (catalog only)
// -------------------------
async function loadCrafting(){
  const out = window.__AURION_$('craftingOut');
  if (!out) return;
  try{
    const r = await fetch(apiBase()+"/api/game/crafting", {headers: authHeaders()});
    const j = await r.json();
    if (!r.ok){ out.textContent='ERROR: '+String(j.error || JSON.stringify(j)); return; }
    const recipes = (j && j.recipes && typeof j.recipes === 'object') ? j.recipes : {};
    const keys = Object.keys(recipes).sort();
    if (!keys.length){ out.textContent='(empty)'; return; }
    let lines = [];
    for (const k of keys.slice(0, 80)){
      lines.push(k+": "+JSON.stringify(recipes[k]));
    }
    out.textContent = lines.join("\n");
  }catch(e){ out.textContent='ERROR: '+String(e); }
}

// -------------------------
// Shop (catalog only)
// -------------------------
async function loadShop(){
  const out = window.__AURION_$('shopOut');
  if (!out) return;
  try{
    const r = await fetch(apiBase()+"/api/game/shop/catalog", {headers: authHeaders()});
    const j = await r.json();
    if (!r.ok){ out.textContent='ERROR: '+String(j.error || JSON.stringify(j)); return; }
    const items = (j && Array.isArray(j.items)) ? j.items : [];
    if (!items.length){ out.textContent='(empty)'; return; }
    let lines = [];
    for (const it of items.slice(0, 80)){
      lines.push(JSON.stringify(it));
    }
    out.textContent = lines.join("\n");
  }catch(e){ out.textContent='ERROR: '+String(e); }
}

// -------------------------
// Recent activity (server feed v1)
// -------------------------
async function loadActivity(){
  const out=window.__AURION_$('activityOut');
  if (!out) return;
  const pid=playerId();
  if (!pid){ out.innerText='(no player_id)'; return; }
  try{
    const r=await fetch(apiBase()+"/api/game/activity?player_id="+encodeURIComponent(pid)+"&limit=50",{headers:authHeaders()});
    const j=await r.json();
    if (!r.ok){ out.innerText='ERROR: '+(j.error||JSON.stringify(j)); return; }
    const items=(j.items&&Array.isArray(j.items))?j.items:[];
    if (!items.length){ out.innerText='(no events yet)'; return; }
    // compact render
    const lines=items.map(ev=>{
      const t=(ev.type||'event');
      const tick=(ev.tick!==undefined)?('t'+ev.tick):'';
      const p=(ev.payload&&typeof ev.payload==='object')?JSON.stringify(ev.payload):'';
      return tick+' '+t+' '+p;
    });
    out.innerText=lines.join('\n');
  }catch(e){ out.innerText='ERROR: '+e; }
}

// KROK 35: Inbox as notifications center - loadInbox() implementation
async function loadInbox(){
  const pid=playerId();
  if (!pid) return;
  
  try{
    // Load activity feed
    const r=await fetch(apiBase()+"/api/game/activity?player_id="+encodeURIComponent(pid)+"&limit=60",{headers:authHeaders()});
    const j=await r.json();
    if (!r.ok) return;
    const items=Array.isArray(j.items)?j.items:[];
    
    // KROK 40: Map event types to inbox buckets using event taxonomy constants
    // Event type constants (matching game/mvp/event_types.py)
    const ALLIANCE_CREATED = 'alliance_created';
    const ALLIANCE_JOINED = 'alliance_join';
    const ALLIANCE_LEFT = 'alliance_leave';
    const ALLIANCE_KICKED = 'alliance_member_kicked';
    const ALLIANCE_RENAMED = 'alliance_renamed';
    const ALLIANCE_LEADER_TRANSFERRED = 'alliance_leader_transferred';
    const MARKET_OFFER_CREATED = 'market_offer_created';
    const MARKET_OFFER_ACCEPTED = 'market_offer_taken';
    const TRADE_COMMITTED = 'TRADE_ACCEPT_COMMIT';
    const TRADE_ACCEPT_REQUEST = 'TRADE_ACCEPT_REQUEST';
    const BATTLE_RESOLVED = 'BATTLE_RESOLVED';
    const BATTLE_EVENT = 'battle_event';
    const EXPEDITION_RESOLVED = 'EXPEDITION_RESOLVED';
    
    const ALLIANCE_EVENTS = new Set([ALLIANCE_CREATED, ALLIANCE_JOINED, ALLIANCE_LEFT, ALLIANCE_KICKED, ALLIANCE_RENAMED, ALLIANCE_LEADER_TRANSFERRED]);
    const MARKET_EVENTS = new Set([MARKET_OFFER_CREATED, MARKET_OFFER_ACCEPTED, TRADE_COMMITTED, TRADE_ACCEPT_REQUEST]);
    const REPORT_EVENTS = new Set([BATTLE_RESOLVED, BATTLE_EVENT, EXPEDITION_RESOLVED]);
    
    const reports=[];
    const market=[];
    const alliance=[];
    
    for(const ev of items){
      const type=String(ev.type||'');
      const payload=ev.payload||{};
      
      // Reports: battle events, expedition resolved, or has report_id
      if(REPORT_EVENTS.has(type)||payload.report_id||payload.battle_id){
        reports.push(ev);
      }
      // Market: market/trade events or has offer_id
      else if(MARKET_EVENTS.has(type)||payload.offer_id||payload.trade_id){
        market.push(ev);
      }
      // Alliance: alliance events and has tag
      else if(ALLIANCE_EVENTS.has(type)&&payload.tag){
        alliance.push(ev);
      }
    }
    
    // KROK 35: Render reports (max 10)
    const reportsBox=window.__AURION_$('inboxReportsList');
    if(reportsBox){
      const reportsList=reports.slice(0,10);
      if(reportsList.length===0){
        reportsBox.innerHTML='<div style="opacity:.7;">(no reports yet)</div>';
      }else{
        let html='';
        for(const ev of reportsList){
          const tick=ev.tick||0;
          const payload=ev.payload||{};
          const reportId=payload.report_id||payload.battle_id||payload.id||'';
          const replayRef=payload.replay_ref||null;
          const replayPath=payload.replay_path||(replayRef&&replayRef.path)||'';
          const replaySha=(replayRef&&replayRef.sha256)||'';
          const schema=String(payload.schema||'');
          const isExp=String(reportId).startsWith('expedition_')||schema.includes('expedition');
          const icon=isExp?'🧭':'⚔️';
          html+='<div style="padding:6px 4px; border-bottom:1px solid rgba(255,255,255,.1); cursor:pointer;" onclick="';
          if(reportId){
            html+='openReportById(\''+escapeJs(reportId)+'\'); ';
            if(replayPath){
              html+='selectReplay(\''+escapeJs(reportId)+'\',\''+escapeJs(replayPath)+'\',\''+escapeJs(replaySha)+'\'); loadReplay(); ';
            }
            html+='travianTab(\'reports\');';
          }
          html+='">';
          html+='<span style="opacity:.8;">t'+tick+'</span> ';
          html+=escapeHtml(icon)+' ';
          html+='<span style="opacity:.9;">'+escapeHtml(String(reportId||'event'))+'</span>';
          const tail=summarizeInboxReport(payload);
          if(tail) html+=' <span style="opacity:.75;">'+escapeHtml(tail)+'</span>';
          html+='</div>';
        }reportsBox.innerHTML=html;
      }
    }
    
    // KROK 35: Render market events (max 10)
    const marketBox=window.__AURION_$('inboxMarketList');
    if(marketBox){
      const marketList=market.slice(0,10);
      if(marketList.length===0){
        marketBox.innerHTML='<div style="opacity:.7;">(no market events yet)</div>';
      }else{
        let html='';
        for(const ev of marketList){
          const type=ev.type||'event';
          const tick=ev.tick||0;
          const payload=ev.payload||{};
          const offerId=payload.offer_id||'';
          html+='<div style="padding:4px; border-bottom:1px solid rgba(255,255,255,.1); cursor:pointer;" onclick="travianTab(\'more\'); marketLoadOffers(); refreshAll();">';
          html+='<span style="opacity:.8;">t'+tick+'</span> ';
          html+=escapeHtml(type.replace('market_','').replace('trade_',''));
          if(offerId) html+=' offer:'+escapeHtml(offerId);
          if(payload.seller_id) html+=' seller:'+escapeHtml(payload.seller_id);
          if(payload.buyer_id) html+=' buyer:'+escapeHtml(payload.buyer_id);
          html+=' <span style="opacity:.7;">(click to view market)</span>';
          html+='</div>';
        }
        marketBox.innerHTML=html;
      }
    }
    
    // KROK 35: Render alliance events (max 10)
    const allianceBox=window.__AURION_$('inboxAllianceList');
    if(allianceBox){
      const allianceList=alliance.slice(0,10);
      if(allianceList.length===0){
        allianceBox.innerHTML='<div style="opacity:.7;">(no alliance events yet)</div>';
      }else{
        let html='';
        for(const ev of allianceList){
          const type=ev.type||'event';
          const tick=ev.tick||0;
          const payload=ev.payload||{};
          html+='<div style="padding:4px; border-bottom:1px solid rgba(255,255,255,.1); cursor:pointer;" onclick="travianTab(\'more\'); loadAlliance(); refreshAll();">';
          html+='<span style="opacity:.8;">t'+tick+'</span> ';
          html+=escapeHtml(type.replace('alliance_',''));
          if(payload.tag) html+=' ['+escapeHtml(payload.tag)+']';
          if(payload.member_id) html+=' member:'+escapeHtml(payload.member_id);
          if(payload.new_name) html+=' → '+escapeHtml(payload.new_name);
          if(payload.old_name) html+=' ('+escapeHtml(payload.old_name)+')';
          html+=' <span style="opacity:.7;">(click to view alliance)</span>';
          html+='</div>';
        }
        allianceBox.innerHTML=html;
      }
    }
  }catch(e){
    console.error('loadInbox error:',e);
  }
}



async function betaLoadRecentActivity(){
  const out=window.__AURION_$("activityOut");
  const pid=playerId();
  if (!out) return;
  if (!pid){ out.innerText="(no player_id)"; return; }
  try{
    const repR=await fetch(apiBase()+"/api/game/reports?player_id="+encodeURIComponent(pid), {headers: authHeaders()});
    const repJ=await repR.json();
    const reps=((repJ&&repJ.items)||[]).slice(0,10);
    const offR=await fetch(apiBase()+"/api/game/market/offers?limit=20", {headers: authHeaders()});
    const offJ=await offR.json();
    const offs=((offJ&&offJ.items)||[]).slice(0,10);
    const alR=await fetch(apiBase()+"/api/game/alliances?player_id="+encodeURIComponent(pid), {headers: authHeaders()});
    const alJ=await alR.json();
    let html="";
    html+="<div class='small'><b>Reports</b></div>";
    for (const r of reps){
      const rid=r.report_id||r.id||"";
      const kind=r.kind||"";
      html+=`<div class="small">• ${kind} <code>${rid}</code></div>`;
    }
    html+="<div class='small' style='margin-top:8px;'><b>Market offers</b></div>";
    for (const o of offs){
      const oid=o.offer_id||"";
      html+=`<div class="small">• <code>${oid}</code> give=${JSON.stringify(o.give||{})} get=${JSON.stringify(o.get||{})}</div>`;
    }
    html+="<div class='small' style='margin-top:8px;'><b>Alliance</b></div>";
    if (alJ && alJ.alliance){
      html+=`<div class="small">• [${alJ.alliance.tag}] ${alJ.alliance.name} members=${(alJ.alliance.members||[]).length}</div>`;
    } else {
      html+="<div class='small'>• (none)</div>";
    }
    out.innerHTML=html;
  }catch(e){ out.innerText="ERROR: "+e; }
}


// wrappers for UI button names
async function loadRecentActivity(){ return await loadActivity(); }
async function marketCreate(){ return await marketCreateOffer(); }
async function marketRefresh(){ return await marketLoadOffers(); }

// Global onclick surface (UI contract): these symbols must exist on window.
// They are thin wrappers around the canonical implementations above.
try {
  window.applySquadFromSelected = applySquadFromSelected;
  window.marketCreateOffer = marketCreateOffer;
  window.marketLoadOffers = marketLoadOffers;
  window.twoPlayerPlaytest = twoPlayerPlaytest;
} catch (e) {
  // UI-only best effort
}



async function betaLoadOpsStatus(){
  const line=window.__AURION_$('opsStatusLine');
  if (!line) return;
  try{
    const r=await fetch(apiBase()+'/api/game/ops/status',{headers:authHeaders()});
    const j=await r.json();
    if (!r.ok){ line.innerText=''; return; }
    const tick=(j.tick!==undefined)?('t'+j.tick):'';
    const p=(j.players!==undefined)?('players:'+j.players):'';
    const m=(j.market&&j.market.open!==undefined)?('market:'+j.market.open+'/'+j.market.locked):'';
    const tr=(j.trades&&j.trades.pending!==undefined)?('pendingTrades:'+j.trades.pending):'';
    const pvp=(j.flags&&j.flags.pvp_experiment)?'PvP enabled (beta experiment)':'';
    line.innerText=[tick,p,m,tr,pvp].filter(x=>x).join(' • ');
	  }catch(e){ line.innerText=''; }
	}

	// -----------------------------------------------------------------------------