// UI Layout Module: "classic village-strategy" playable layout shell
// Purpose: make Map+Village the primary surface in PLAY mode without touching game logic.

(function(){
  function _id(x) {
    try {
      if (typeof window.__AURION_$ === 'function') return window.__AURION_$(x);
    } catch(e) {}
    return document.getElementById(x);
  }

  function _ensureShell() {
    const playCard = _id('playCard');
    if (!playCard) return null;

    let shell = _id('tkShell');
    if (shell) return shell;

    shell = document.createElement('div');
    shell.id = 'tkShell';
    shell.className = 'tkShell';
    shell.innerHTML = [
      '<div id="tkLeft" class="tkCol tkLeft"></div>',
      '<div id="tkCenter" class="tkCol tkCenter"></div>',
      '<div id="tkRight" class="tkCol tkRight"></div>'
    ].join('');

    // Insert after the "Gameplay" title if present, else at top.
    const h3 = playCard.querySelector('h3');
    if (h3 && h3.parentNode) {
      h3.parentNode.insertBefore(shell, h3.nextSibling);
    } else {
      playCard.insertBefore(shell, playCard.firstChild);
    }

    return shell;
  }

  function _move(id, destId) {
    const el = _id(id);
    const dest = _id(destId);
    if (!el || !dest) return;
    if (el.parentNode === dest) return;
    dest.appendChild(el);
  }

  function _applyPlay() {
    const playCard = _id('playCard');
    if (!playCard) return;
    const shell = _ensureShell();
    if (!shell) return;

    playCard.classList.add('playLayout');

    // LEFT: your village surface (buildings + queues)
    _move('villageSceneCard', 'tkLeft');
    _move('villageHomeCard', 'tkLeft');
    _move('villagesCard', 'tkLeft');

    // CENTER: world map is king
    _move('mapCard', 'tkCenter');
    _move('dungeonNearbyBox', 'tkCenter');

    // RIGHT: selected tile actions + guidance + quests
    _move('tileActionCard', 'tkRight');
    _move('tutorialCard', 'tkRight');
    _move('dailyQuestCard', 'tkRight');
    _move('questsCard', 'tkRight');
    _move('activityCard', 'tkRight');
    _move('inboxCard', 'tkRight');

    // Secondary cards: keep available but collapsed under a single "More" drawer (no clutter).
    let more = _id('tkMoreDrawer');
    if (!more) {
      more = document.createElement('details');
      more.id = 'tkMoreDrawer';
      more.className = 'aurionMoreDrawer';
      more.innerHTML = '<summary>☰ More</summary><div id="tkMoreInner"></div>';
      const right = _id('tkRight');
      if (right) right.appendChild(more);
    }
    const moreInner = _id('tkMoreInner') || more.querySelector('#tkMoreInner');

    const stashIds = [
      'walletCard','regionsCard','craftingCard','shopCard','allianceCard','marketCard',
      'tickSummaryCard','happyPathCard','commandBuilderCard','seasonMetaCard','researchMetaCard',
      'demo60sCard','researchCard','mafiaCard','reportsCard','gearCard','pvpCard','daoCard'
    ];
    for (const sid of stashIds) {
      const el = _id(sid);
      if (!el || !moreInner) continue;
      // Don't yank map/village core; only stash secondary cards.
      if (el.id === 'mapCard' || el.id === 'villageHomeCard' || el.id === 'villageSceneCard') continue;
      // Ensure visible when inside drawer
      el.style.display = '';
      if (el.parentNode !== moreInner) moreInner.appendChild(el);
    }
  }

  function _applyDev() {
    const playCard = _id('playCard');
    if (!playCard) return;
    playCard.classList.remove('playLayout');

    const more = _id('tkMoreDrawer');
    if (more) {
      const inner = _id('tkMoreInner') || more.querySelector('#tkMoreInner');
      if (inner) {
        // Move stashed cards back to playCard bottom (keeps DOM stable enough for dev use).
        const kids = Array.from(inner.children);
        for (const k of kids) {
          try { playCard.appendChild(k); } catch(e) {}
        }
      }
      try { more.remove(); } catch(e) {}
    }

    // Ensure everything is visible in DEV mode.
    const all = playCard.querySelectorAll('.card, .travianCard, .tvCard');
    for (const el of all) {
      try { el.style.display = ''; } catch(e) {}
    }
  }

  // Public hook: called from boot (mode toggle) and can be called after refresh.
  window.__ui_applyPlayLayout = function(mode) {
    const m = String(mode || '').trim() || ((typeof uiGetMode === 'function') ? uiGetMode() : 'play');
    if (m === 'dev') {
      _applyDev();
      return;
    }
    _applyPlay();
  };

  document.addEventListener('DOMContentLoaded', function(){
    try {
      window.__ui_applyPlayLayout();
    } catch(e) {
      // no throw
    }
  });
})();
