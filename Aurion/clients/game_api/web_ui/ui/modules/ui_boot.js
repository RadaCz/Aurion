// UI Boot Module: boot + sessions
// Extracted from ui_core_impl.js for modularity

// C1: Global crash hook - UI nikdy netichne při chybě
(function(){
  // KROK 1: Fallback helper pro crash hook (funguje i když __AURION_$ ještě neexistuje)
  function _id(x) {
    try {
      if (typeof window.__AURION_$ === 'function') return window.__AURION_$(x);
    } catch(e) {}
    return document.getElementById(x);
  }
  
  function _showCrash(msg, isPromise = false) {
    try {
      const banner = _id('uiCrashBanner');
      if (banner) banner.style.display = 'block';
      const out = _id('betaStartOut');
      if (out) {
        const prev = out.innerText || '';
        const prefix = isPromise ? 'PROMISE_REJECTION: ' : 'ERROR: ';
        out.innerText = (prev ? (prev + '\n') : '') + prefix + String(msg);
      }
      const doctor = _id('doctorOut');
      if (doctor) {
        const prev = doctor.textContent || '';
        doctor.textContent = (prev && prev !== '(empty)' ? (prev + '\n') : '') + String(msg);
      }
    } catch(e) {
      console.error('Crash handler failed:', e);
    }
  }
  
  window.addEventListener('error', function(ev) {
    const msg = (ev && ev.message ? ev.message : 'unknown') + 
                (ev && ev.filename ? ' @ ' + ev.filename + ':' + (ev.lineno||0) : '');
    _showCrash(msg, false);
  });
  
  window.addEventListener('unhandledrejection', function(ev) {
    const reason = (ev && ev.reason) ? String(ev.reason) : 'unknown';
    _showCrash(reason, true);
  });
})();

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
              try { travianTab("map"); } catch(e) { travianTab("village"); }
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

// KROK 3: Event listener installer (only event listeners, no core-dependent logic)
function uiBootInstallEventListeners() {
  const safe = (window.__ui_safe && typeof window.__ui_safe.bindClick === 'function') ? window.__ui_safe : null;
  // Wallet refresh button
  try {
    const walletRefreshBtn = document.getElementById("walletRefreshBtn");
    if (walletRefreshBtn && typeof loadWallet === 'function') {
      if (safe) safe.bindClick(walletRefreshBtn, loadWallet, 'loadWallet');
      else walletRefreshBtn.onclick = loadWallet;
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("uiBootInstallEventListeners: walletRefreshBtn setup failed: " + e);
  }
  
  // Regions refresh button
  try {
    const regionsRefreshBtn = document.getElementById("regionsRefreshBtn");
    if (regionsRefreshBtn && typeof loadRegions === 'function') {
      if (safe) safe.bindClick(regionsRefreshBtn, loadRegions, 'loadRegions');
      else regionsRefreshBtn.onclick = loadRegions;
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("uiBootInstallEventListeners: regionsRefreshBtn setup failed: " + e);
  }
  
  // Crafting refresh button
  try {
    const craftingRefreshBtn = document.getElementById("craftingRefreshBtn");
    if (craftingRefreshBtn && typeof loadCrafting === 'function') {
      if (safe) safe.bindClick(craftingRefreshBtn, loadCrafting, 'loadCrafting');
      else craftingRefreshBtn.onclick = loadCrafting;
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("uiBootInstallEventListeners: craftingRefreshBtn setup failed: " + e);
  }
  
  // Shop refresh button
  try {
    const shopRefreshBtn = document.getElementById("shopRefreshBtn");
    if (shopRefreshBtn && typeof loadShop === 'function') {
      if (safe) safe.bindClick(shopRefreshBtn, loadShop, 'loadShop');
      else shopRefreshBtn.onclick = loadShop;
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("uiBootInstallEventListeners: shopRefreshBtn setup failed: " + e);
  }
  // KROK 5: Setup event listeners instead of inline onclick
  try {
    const betaStartBtn = document.getElementById("betaStartBtn");
    if (betaStartBtn && typeof betaStartNewWorld === 'function') {
      if (safe) safe.bindClick(betaStartBtn, betaStartNewWorld, 'betaStartNewWorld');
      else betaStartBtn.onclick = betaStartNewWorld;
    }
    const betaUseLastBtn = document.getElementById("betaUseLastBtn");
    if (betaUseLastBtn && typeof betaUseLastSession === 'function') {
      if (safe) safe.bindClick(betaUseLastBtn, betaUseLastSession, 'betaUseLastSession');
      else betaUseLastBtn.onclick = betaUseLastSession;
    }

    // Player-first: enforce a single dominant CTA on the launcher.
    // If a player_id already exists, turn the primary button into "Continue"
    // and hide the secondary button to reduce choice overload.
    try {
      const pid = (typeof playerId === 'function') ? String(playerId() || '').trim() : '';
      if (betaUseLastBtn) betaUseLastBtn.style.display = 'none';
      if (betaStartBtn && typeof betaUseLastSession === 'function' && pid) {
        betaStartBtn.textContent = '▶ Continue';
        if (safe) safe.bindClick(betaStartBtn, betaUseLastSession, 'betaUseLastSession_primary');
        else betaStartBtn.onclick = betaUseLastSession;
      } else if (betaStartBtn) {
        betaStartBtn.textContent = '▶ New Game';
      }
    } catch (_e) {}
    const betaAutoBtnTop = document.getElementById("betaAutoBtnTop");
    if (betaAutoBtnTop && typeof betaRunOnboardingAuto === 'function') {
      if (safe) safe.bindClick(betaAutoBtnTop, betaRunOnboardingAuto, 'betaRunOnboardingAuto');
      else betaAutoBtnTop.onclick = betaRunOnboardingAuto;
    }
    const betaDemoNewPlayerBtn = document.getElementById("betaDemoNewPlayerBtn");
    if (betaDemoNewPlayerBtn && typeof demoNewPlayer60s === 'function') {
      if (safe) safe.bindClick(betaDemoNewPlayerBtn, demoNewPlayer60s, 'demoNewPlayer60s');
      else betaDemoNewPlayerBtn.onclick = demoNewPlayer60s;
    }

    // No-village guard CTA (player is registered, but village creation did not complete).
    const noVillageCreateBtn = document.getElementById('noVillageCreateBtn');
    if (noVillageCreateBtn && typeof window.createVillageNow === 'function') {
      if (safe) safe.bindClick(noVillageCreateBtn, window.createVillageNow, 'createVillageNow');
      else noVillageCreateBtn.onclick = window.createVillageNow;
    }
    
    // Attack panel buttons
    const atkBtn = document.getElementById("atkBtn");
    if (atkBtn && typeof sendAttack === 'function') {
      if (safe) safe.bindClick(atkBtn, sendAttack, 'sendAttack');
      else atkBtn.onclick = sendAttack;
    }
    const atkPresetScout = document.getElementById("atkPresetScout");
    if (atkPresetScout && typeof attackPreset === 'function') {
      atkPresetScout.onclick = () => attackPreset('scout');
    }
    const atkPresetRaid = document.getElementById("atkPresetRaid");
    if (atkPresetRaid && typeof attackPreset === 'function') {
      atkPresetRaid.onclick = () => attackPreset('raid');
    }
    const atkPresetAllin = document.getElementById("atkPresetAllin");
    if (atkPresetAllin && typeof attackPreset === 'function') {
      atkPresetAllin.onclick = () => attackPreset('allin');
    }
    
    // Mafia buttons
    const mafiaExtortBtn = document.getElementById("mafiaExtortBtn");
    if (mafiaExtortBtn && typeof mafiaSend === 'function') {
      mafiaExtortBtn.onclick = () => mafiaSend('MAFIA_EXTORT');
    }
    const mafiaSabotageBtn = document.getElementById("mafiaSabotageBtn");
    if (mafiaSabotageBtn && typeof mafiaSend === 'function') {
      mafiaSabotageBtn.onclick = () => mafiaSend('MAFIA_SABOTAGE');
    }
    const mafiaInfiltrateBtn = document.getElementById("mafiaInfiltrateBtn");
    if (mafiaInfiltrateBtn && typeof mafiaSend === 'function') {
      mafiaInfiltrateBtn.onclick = () => mafiaSend('MAFIA_INFILTRATE');
    }
    
    // DAO buttons
    const proposeRulesetBtn = document.getElementById("proposeRulesetBtn");
    if (proposeRulesetBtn && typeof proposeRuleset === 'function') {
      if (safe) safe.bindClick(proposeRulesetBtn, proposeRuleset, 'proposeRuleset');
      else proposeRulesetBtn.onclick = proposeRuleset;
    }
    
    // strategy tab buttons: CSP-safe binding, no inline onclick.
    const travianTabButtons = document.querySelectorAll('[data-travian-tab]');
    for (let i = 0; i < travianTabButtons.length; i++) {
      const tabBtn = travianTabButtons[i];
      const tabName = String(tabBtn.getAttribute('data-travian-tab') || '').trim();
      if (!tabName) continue;
      tabBtn.addEventListener('click', function() {
        if (typeof travianTab === 'function') {
          travianTab(tabName);
        }
      });
    }

    // KROK 13.4: Mode toggle
    const modeToggle = document.getElementById("modeToggle");
    if (modeToggle) {
      // Initialize checkbox state from localStorage
      const currentMode = (typeof uiGetMode === 'function') ? uiGetMode() : 'play';
      modeToggle.checked = (currentMode === 'dev');
      
      modeToggle.addEventListener('change', function() {
        const newMode = modeToggle.checked ? 'dev' : 'play';
        if (typeof uiSetMode === 'function') {
          uiSetMode(newMode);
        }
        // Apply visibility changes (function exists in core)
        setTimeout(() => {
          try {
            if (typeof applyModeVisibility === 'function') {
              applyModeVisibility();
            }
            // Play layout (strategy shell): reflow cards into 3-column game layout.
            if (typeof window.__ui_applyPlayLayout === 'function') {
              window.__ui_applyPlayLayout(newMode);
            }
            // KROK 13: Refresh UI after mode change
            if (typeof refreshAll === 'function') {
              refreshAll();
            }
          } catch(e) {
            if (typeof uiDoctorLog === 'function') uiDoctorLog("mode toggle: applyModeVisibility failed: " + e);
          }
        }, 0);
      });
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog("uiBootInstallEventListeners: event listener setup failed: " + e);
  }

  try { if (window.__ui_safe && typeof window.__ui_safe.afterRender === 'function') { window.__ui_safe.afterRender(); } } catch(e) {}
}

// KROK 20: Fail-closed click surface.
// If index.html contains an inline onclick handler that points to a missing global function,
// browsers throw a ReferenceError on click (and it becomes "UI crash" spam).
// This installer creates deterministic toast-only stubs for any missing handler symbols.
function uiBootEnsureOnclickGlobals() {
  const els = document.querySelectorAll('[onclick]');
  for (let i = 0; i < els.length; i++) {
    const el = els[i];
    const raw = String(el.getAttribute('onclick') || '').trim();
    if (!raw) continue;

    // Extract the first called symbol: foo(...)
    // Do not try to parse complex JS. We only cover the dominant pattern used in index.html.
    const m = raw.match(/^([A-Za-z_$][\w$]*)\s*\(/);
    if (!m) continue;
    const fn = String(m[1] || '').trim();
    if (!fn) continue;

    // If already defined, keep it.
    if (typeof window[fn] === 'function') continue;

    // Prefer disabling "zombie" buttons (better UX than "nothing happens").
    try {
      const isBtn = (el && (el.tagName === 'BUTTON' || el.getAttribute('role') === 'button'));
      if (isBtn) {
        el.disabled = true;
        el.dataset.disabledReason = 'missing_endpoint_or_handler';
        const prevTitle = el.getAttribute('title') || '';
        const reason = 'Not available (missing endpoint/handler)';
        el.setAttribute('title', prevTitle ? (prevTitle + ' | ' + reason) : reason);
      }
    } catch(e0) {}

    // Create a safe stub as a last resort (prevents runtime crashes if clicked).
    window[fn] = function () {
      try {
        if (window.__ui_safe && typeof window.__ui_safe.showError === 'function') {
          window.__ui_safe.showError('Not available', 'Missing UI handler: ' + fn);
          return;
        }
      } catch(e) {}
      try {
        if (window.__ui_toast && typeof window.__ui_toast.push === 'function') {
          window.__ui_toast.push({kind: 'warn', title: 'Not available', msg: 'Missing UI handler: ' + fn});
          return;
        }
      } catch(e2) {}
      try {
        const out = document.getElementById('doctorOut');
        if (out) {
          const prev = out.textContent || '';
          out.textContent = (prev ? (prev + '\n') : '') + ('Missing UI handler: ' + fn);
        }
      } catch(e3) {}
    };
  }

  // Extra pass: disable any remaining "zombie" buttons deterministically.
  try {
    if (window.__ui_safe && typeof window.__ui_safe.disableZombieButtons === 'function') {
      window.__ui_safe.disableZombieButtons();
    }
  } catch(e4) {}
}

// KROK 3: Export event listener installer (core boot() will call this)
window.__ui_boot_installEventListeners = uiBootInstallEventListeners;

// KROK 20: Export click-surface hardening (core boot() will call this)
window.__ui_boot_ensureOnclickGlobals = uiBootEnsureOnclickGlobals;

// Public boot helpers (game-first, minimal dev noise)
function uiBootApplyQueryModes(){
  try{
    const qs = new URLSearchParams(window.location.search);
    const dev = (qs.get('dev') === '1' || qs.get('dev') === 'true');
    if (dev) {
      document.body.classList.add('devMode');
      try { if (window.localStorage) window.localStorage.setItem('aurion_dev_mode', '1'); } catch(e) {}
    } else {
      // Keep explicit localStorage opt-in for dev cards.
      let ls = '';
      try { if (window.localStorage) ls = window.localStorage.getItem('aurion_dev_mode') || ''; } catch(e) {}
    if (ls === '1') document.body.classList.add('devMode');
    }

    // Game-first: show launcher card in side panel when session is missing.
    try {
      const hasSession = (typeof playerId === 'function' && typeof sessionToken === 'function' && playerId() && sessionToken());
      const side = document.getElementById('travianSideSlot');
      const startCard = document.getElementById('betaOpenCard');
      if (!hasSession && side && startCard) {
        startCard.style.display = 'block';
        if (startCard.parentElement !== side) {
          side.innerHTML = '';
          side.appendChild(startCard);
        }

        // One-click game: auto-start a fresh guest session once per page load.
        // This prevents the "blank UI" perception when the backend world isn't
        // initialized yet.
        try {
          const ss = window.sessionStorage;
          const key = 'aurion_autostart_once_v1';
          const already = ss ? String(ss.getItem(key) || '') : '';
          if (!already) {
            if (ss) ss.setItem(key, '1');
            setTimeout(() => {
              try {
                if (typeof window.betaStartNewWorld === 'function') window.betaStartNewWorld();
              } catch(e2) {}
            }, 80);
          }
        } catch(e3) {
          // ignore
        }
      }
    } catch(e) {
      // ignore
    }
  } catch(e) {
    if (typeof uiDoctorLog === 'function') uiDoctorLog('uiBootApplyQueryModes failed: ' + e);
  }
}

window.__ui_boot_applyQueryModes = uiBootApplyQueryModes;
