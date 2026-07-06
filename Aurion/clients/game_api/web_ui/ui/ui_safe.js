// UI Safe Utilities (Crash-guard + Click audit + No-zombie buttons)
// Contract: exposes window.__ui_safe with helpers used by boot/tab modules.
// Deterministic behavior: no random, no time-based IDs, stable ordering.
(function(){
  'use strict';

  function _str(x){ return (x === null || typeof x === 'undefined') ? '' : String(x); }

  function _errMsg(label, e){
    const base = label ? String(label) : 'UI action failed';
    const msg = (e && (e.message || e.stack)) ? String(e.message || e.stack) : String(e);
    return base + ': ' + msg;
  }

  function el(idOrEl){
    try{
      if (!idOrEl) return null;
      if (typeof idOrEl === 'string'){
        if (typeof window.__AURION_$ === 'function') return window.__AURION_$(idOrEl);
        return document.getElementById(idOrEl);
      }
      if (idOrEl && typeof idOrEl === 'object' && 'nodeType' in idOrEl) return idOrEl;
      return null;
    } catch(_e){ return null; }
  }

  function setText(idOrEl, text){
    const e = el(idOrEl);
    if (!e) return false;
    try{ e.textContent = _str(text); return true; } catch(_e){ return false; }
  }

  function setValue(idOrEl, value){
    const e = el(idOrEl);
    if (!e) return false;
    try{ e.value = _str(value); return true; } catch(_e){ return false; }
  }

  function showError(label, e){
    try{
      const msg = _errMsg(label, e);
      // Prefer existing error surface if present
      if (window.__ui_errors && typeof window.__ui_errors.showErrorFallback === 'function'){
        window.__ui_errors.showErrorFallback(msg, 0);
        return;
      }
      if (typeof window.betaToast === 'function'){
        window.betaToast(msg);
        return;
      }
      const doctor = document.getElementById('doctorOut');
      if (doctor){
        const prev = doctor.textContent || '';
        doctor.textContent = (prev && prev !== '(empty)' ? (prev + '\n') : '') + msg;
      } else {
        console.error('[UI_ERROR]', msg);
      }
    } catch(_e){
      try{ console.error('[UI_ERROR]', label, e); } catch(__e){}
    }
  }

  // ---- Crash hooks (never throw)
  function _installCrashHooks(){
    try{
      window.addEventListener('error', function(ev){
        try{
          const msg = (ev && ev.message ? ev.message : 'unknown') +
                      (ev && ev.filename ? (' @ ' + ev.filename + ':' + (ev.lineno||0)) : '');
          showError('JS_ERROR', msg);
        } catch(_e){}
      });
      window.addEventListener('unhandledrejection', function(ev){
        try{
          const reason = (ev && ev.reason) ? String(ev.reason) : 'unknown';
          showError('PROMISE_REJECTION', reason);
          // prevent noisy console default
          if (ev && typeof ev.preventDefault === 'function') ev.preventDefault();
        } catch(_e){}
      });
    } catch(_e){}
  }

  // ---- Action log (last N)
  const _log = [];
  function logAction(label){
    try{
      const s = _str(label);
      if (!s) return;
      _log.push(s);
      while (_log.length > 80) _log.shift();
      // devConsole integration if present
      if (typeof window._devConsolePush === 'function' && window._devConsole){
        try{ window._devConsolePush(window._devConsole.actions || (window._devConsole.actions=[]), s); } catch(_e){}
      }
    } catch(_e){}
  }
  function getActionLog(){ return _log.slice(); }

  // Safe async wrapper: never throws upward, always surfaces errors.
  function safeAsync(fn, label){
    return async function(){
      logAction(label || 'action');
      try{
        return await fn.apply(this, arguments);
      } catch(e){
        showError(label || 'UI action failed', e);
        return null;
      }
    };
  }

  function bindClick(idOrEl, fn, label){
    const e = el(idOrEl);
    if (!e) return false;
    try{
      e.onclick = safeAsync(fn, label || (typeof idOrEl === 'string' ? ('click:' + idOrEl) : 'click'));
      return true;
    } catch(e2){
      showError('bind click failed', e2);
      return false;
    }
  }

  // ---- Inline onclick parsing (limited, deterministic)
  function _parseCall(raw){
    const t = _str(raw).trim();
    if (!t) return null;
    // ignore multiple statements - keep first call only
    const first = t.split(';')[0].trim();
    const m = first.match(/^([A-Za-z_$][A-Za-z0-9_$]*)\s*\((.*)\)\s*$/);
    if (!m) return { kind:'unknown', raw:first };
    const fnName = String(m[1]);
    const argsRaw = String(m[2] || '').trim();
    return { kind:'call', fn: fnName, argsRaw: argsRaw, raw:first };
  }

  function _parseArgs(argsRaw){
    const s = _str(argsRaw).trim();
    if (!s) return [];
    // Only allow simple literals: 'x' "x" numbers true false null
    const parts = [];
    let cur = '';
    let inQ = null;
    for (let i=0;i<s.length;i++){
      const ch = s[i];
      if (inQ){
        cur += ch;
        if (ch === inQ && s[i-1] !== '\\') inQ = null;
        continue;
      }
      if (ch === '\'' || ch === '"'){
        inQ = ch; cur += ch; continue;
      }
      if (ch === ','){
        parts.push(cur.trim()); cur = ''; continue;
      }
      cur += ch;
    }
    if (cur.trim()) parts.push(cur.trim());

    const out = [];
    for (const p of parts){
      if (!p) continue;
      // string literal
      if ((p.startsWith('\'') && p.endsWith('\'')) || (p.startsWith('"') && p.endsWith('"'))){
        out.push(p.slice(1, -1));
        continue;
      }
      if (p === 'true'){ out.push(true); continue; }
      if (p === 'false'){ out.push(false); continue; }
      if (p === 'null'){ out.push(null); continue; }
      // number
      if (/^-?\d+(\.\d+)?$/.test(p)){ out.push(Number(p)); continue; }
      // unsupported expression -> keep raw as string marker
      out.push(p);
    }
    return out;
  }

  function _disable(elm, reason){
    try{
      if (!elm) return;
      elm.disabled = true;
      elm.dataset.disabledReason = reason || 'disabled';
      const prevTitle = elm.getAttribute('title') || '';
      const msg = 'Not available (' + _str(reason || 'disabled') + ')';
      elm.setAttribute('title', prevTitle ? (prevTitle + ' | ' + msg) : msg);
      elm.classList.add('disabled');
    } catch(_e){}
  }

  function _wrapInlineOnclick(elm){
    try{
      const raw = elm.getAttribute('onclick');
      const parsed = _parseCall(raw);
      if (!parsed) return false;
      if (parsed.kind !== 'call'){
        // unknown onclick syntax -> leave but protect from crash by converting to safe wrapper via try/catch eval
        // Deterministic decision: do not eval arbitrary code. Disable instead.
        _disable(elm, 'unsupported_onclick');
        return true;
      }
      const fnName = parsed.fn;
      const fn = window[fnName];
      if (typeof fn !== 'function'){
        _disable(elm, 'missing_endpoint_or_handler');
        return true;
      }
      const args = _parseArgs(parsed.argsRaw);
      // Replace inline handler with safe wrapper (prevents uncaught promise rejection)
      elm.onclick = safeAsync(function(){
        return fn.apply(window, args);
      }, fnName);
      // Remove attribute to avoid browser executing string handler
      elm.removeAttribute('onclick');
      return true;
    } catch(e){
      showError('wrap onclick failed', e);
      return false;
    }
  }

  // Scan clickables inside a scope (or whole document).
  function auditClicks(scopeId){
    try{
      const scope = scopeId ? el(scopeId) : document;
      if (!scope) return {wrapped:0, disabled:0};
      const nodes = Array.from(scope.querySelectorAll('button[onclick],a[onclick],input[type="button"][onclick],input[type="submit"][onclick]'));
      // stable order by DOM order (querySelectorAll already is)
      let wrapped = 0;
      let disabled = 0;
      for (const n of nodes){
        const beforeDisabled = !!n.disabled;
        const had = _wrapInlineOnclick(n);
        if (had){
          if (n.disabled && !beforeDisabled) disabled += 1;
          else wrapped += 1;
        }
      }
      return {wrapped: wrapped, disabled: disabled};
    } catch(e){
      showError('click audit failed', e);
      return {wrapped:0, disabled:0};
    }
  }

  function afterRender(){
    // run on whole document (cheap enough; deterministic)
    auditClicks(null);
    // also scan any remaining button[onclick] without wrapping (legacy)
    try{
      const btns = Array.from(document.querySelectorAll('button[onclick]'));
      for (const b of btns){
        const raw = b.getAttribute('onclick');
        const p = _parseCall(raw);
        const fnName = (p && p.kind === 'call') ? p.fn : '';
        if (fnName && typeof window[fnName] !== 'function'){
          _disable(b, 'missing_endpoint_or_handler');
        }
      }
    } catch(_e){}
  }

  _installCrashHooks();

  window.__ui_safe = {
    el: el,
    setText: setText,
    setValue: setValue,
    bindClick: bindClick,
    safeAsync: safeAsync,
    showError: showError,
    auditClicks: auditClicks,
    afterRender: afterRender,
    logAction: logAction,
    getActionLog: getActionLog,
  };
})();
