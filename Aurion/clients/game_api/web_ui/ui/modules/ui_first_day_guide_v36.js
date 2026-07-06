// AURION v36 — First Day Guide
// UI-only human-proxy guidance layer for the runtime-green /game/ scene flow.
// Human-proxy pain copy: what to click, why it matters, reward to look for, where to go next.
(function(){
  'use strict';

  const VERSION = 'v36';
  const GUIDE_ID = 'aurionFirstDayGuide';
  const STYLE_ID = 'aurionFirstDayGuideV36Css';
  const STORAGE_KEY = 'aurion.first_day_guide.collapsed.v1';
  const SCENES = ['village','map','quests','reports','more'];
  let scheduled = false;

  const FLOW = {
    village: {
      step: '1 / 5',
      title: 'Build your first village loop.',
      why: 'A strong first village gives resources, queue progress and a readable report trail.',
      primary: ['Choose a visible pad', 'Start one safe build', 'Open Reports after the reward'],
      reward: 'Reward to look for: resource growth, build progress, next-step hint.',
      next: 'Open Map when one build or resource goal is clear.',
      action: 'Open Map',
      actionScene: 'map'
    },
    map: {
      step: '2 / 5',
      title: 'Pick one nearby tile.',
      why: 'The map should answer one question: where can I safely go next?',
      primary: ['Select close tile', 'Scout or travel', 'Read the result in Reports'],
      reward: 'Reward to look for: discovered tile, movement result, proof/report link.',
      next: 'Open Reports to understand what changed.',
      action: 'Read Reports',
      actionScene: 'reports'
    },
    quests: {
      step: '3 / 5',
      title: 'Use quests as the first-day task list.',
      why: 'Quests should reduce choice overload and point back to the main loop.',
      primary: ['Read one goal', 'Do the linked action', 'Return to Village or Map'],
      reward: 'Reward to look for: one concrete next objective, not a wall of systems.',
      next: 'Go back to Village or Map when the goal is understood.',
      action: 'Go Village',
      actionScene: 'village'
    },
    reports: {
      step: '4 / 5',
      title: 'Read result, proof and next click.',
      why: 'Reports are the memory of the strategy loop; every click should resolve here.',
      primary: ['What happened', 'Why it mattered', 'What to click next'],
      reward: 'Reward to look for: result, proof, replay, next click.',
      next: 'Return to Map or Village with a concrete next choice.',
      action: 'Back to Map',
      actionScene: 'map'
    },
    more: {
      step: '5 / 5',
      title: 'Advanced systems stay out of the first loop.',
      why: 'Hero, Market, Alliance and deeper systems are useful later, not before the first loop is understood.',
      primary: ['Check advanced systems only when needed', 'Do not start here', 'Return to Village for the main loop'],
      reward: 'Reward to look for: optional depth without blocking the first day.',
      next: 'Return to Village when unsure.',
      action: 'Go Village',
      actionScene: 'village'
    }
  };

  function byId(id){ return document.getElementById(String(id || '')); }

  function currentScene(){
    const raw = (document.body && (document.body.getAttribute('data-scene') || document.body.getAttribute('data-stage-pane'))) || 'village';
    const scene = String(raw || '').toLowerCase();
    if(scene === 'inbox' || scene === 'quest') return 'quests';
    if(scene === 'report') return 'reports';
    return SCENES.indexOf(scene) >= 0 ? scene : 'village';
  }

  function hasPlayer(){
    try {
      return !!(
        window.localStorage.getItem('aurion_dev_player_id') ||
        window.localStorage.getItem('aurion.last_player_id') ||
        window.localStorage.getItem('aurion_player_id') ||
        window.localStorage.getItem('aurion_session_token') ||
        window.localStorage.getItem('aurion_session_id')
      );
    } catch(_e) { return false; }
  }

  function isCollapsed(){
    try { return window.sessionStorage.getItem(STORAGE_KEY) === '1'; }
    catch(_e) { return false; }
  }

  function setCollapsed(value){
    try { window.sessionStorage.setItem(STORAGE_KEY, value ? '1' : '0'); }
    catch(_e) {}
  }

  function switchScene(scene){
    const target = SCENES.indexOf(scene) >= 0 ? scene : 'village';
    if(window.AurionSceneDirector && typeof window.AurionSceneDirector.setScene === 'function'){
      try { window.AurionSceneDirector.setScene(target, {scroll:true}); return; } catch(_e) {}
    }
    if(window.AurionStageShell && typeof window.AurionStageShell.setPane === 'function'){
      try { window.AurionStageShell.setPane(target, {scroll:true}); return; } catch(_e) {}
    }
    const tabMap = {village:'tab_village', map:'tab_map', quests:'tab_inbox', reports:'tab_reports', more:'tab_more'};
    const tab = byId(tabMap[target]);
    if(tab && typeof tab.click === 'function') tab.click();
  }

  function ensureStyle(){
    if(byId(STYLE_ID)) return;
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = `
body.aurion-scene-director #aurionFirstDayGuide{max-width:1180px;margin:10px auto 12px auto;border:1px solid rgba(52,211,153,.28);border-radius:18px;background:linear-gradient(135deg,rgba(6,78,59,.34),rgba(15,23,42,.88));box-shadow:0 16px 42px rgba(0,0,0,.30);padding:13px 15px;color:#f8fafc;}
body.aurion-scene-director #aurionFirstDayGuide[data-collapsed='1'] .aurion-first-day-body{display:none !important;}
body.aurion-scene-director .aurion-first-day-top{display:flex;justify-content:space-between;align-items:flex-start;gap:14px;}
body.aurion-scene-director .aurion-first-day-kicker{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:#86efac;font-weight:950;}
body.aurion-scene-director .aurion-first-day-title{font-size:18px;font-weight:950;margin-top:3px;}
body.aurion-scene-director .aurion-first-day-why{font-size:13px;opacity:.88;margin-top:5px;line-height:1.42;max-width:820px;}
body.aurion-scene-director .aurion-first-day-body{display:grid;grid-template-columns:1.2fr .9fr;gap:12px;margin-top:12px;}
body.aurion-scene-director .aurion-first-day-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;}
body.aurion-scene-director .aurion-first-day-step{border:1px solid rgba(255,255,255,.10);border-radius:13px;background:rgba(2,6,23,.32);padding:9px;font-size:12px;line-height:1.35;}
body.aurion-scene-director .aurion-first-day-reward{border-left:4px solid rgba(250,204,21,.78);border-radius:13px;background:rgba(2,6,23,.32);padding:10px 12px;font-size:12px;line-height:1.42;}
body.aurion-scene-director .aurion-first-day-next{margin-top:6px;opacity:.88;}
body.aurion-scene-director .aurion-first-day-actions{display:flex;gap:8px;align-items:center;justify-content:flex-end;flex-wrap:wrap;}
body.aurion-scene-director .aurion-first-day-actions button{border:1px solid rgba(52,211,153,.35);border-radius:12px;background:linear-gradient(135deg,rgba(16,185,129,.38),rgba(37,99,235,.24));color:#fff;font-weight:900;padding:8px 11px;cursor:pointer;}
body.aurion-scene-director .aurion-first-day-actions button.secondary{border-color:rgba(148,163,184,.28);background:rgba(15,23,42,.62);}
body.aurion-scene-director #aurionFirstDayGuide[data-started='0'] .aurion-first-day-started{display:none;}
body.aurion-scene-director #aurionFirstDayGuide[data-started='1'] .aurion-first-day-not-started{display:none;}
@media(max-width:900px){body.aurion-scene-director .aurion-first-day-body{grid-template-columns:1fr;}body.aurion-scene-director .aurion-first-day-steps{grid-template-columns:1fr;}body.aurion-scene-director .aurion-first-day-top{flex-direction:column;}body.aurion-scene-director .aurion-first-day-actions{justify-content:flex-start;}}
`;
    document.head.appendChild(style);
  }

  function ensureGuide(){
    let panel = byId(GUIDE_ID);
    if(panel) return panel;
    panel = document.createElement('section');
    panel.id = GUIDE_ID;
    panel.setAttribute('aria-label', 'First day guide');
    const anchor = byId('aurionSceneDirectorHeader') || byId('aurionStageHeader') || byId('playCard') || document.body;
    if(anchor && anchor.parentElement){
      anchor.parentElement.insertBefore(panel, anchor.nextSibling || null);
    } else {
      document.body.insertBefore(panel, document.body.firstChild || null);
    }
    return panel;
  }

  function render(){
    ensureStyle();
    const scene = currentScene();
    const cfg = FLOW[scene] || FLOW.village;
    const panel = ensureGuide();
    const started = hasPlayer();
    const collapsed = isCollapsed();
    panel.setAttribute('data-scene', scene);
    panel.setAttribute('data-started', started ? '1' : '0');
    panel.setAttribute('data-collapsed', collapsed ? '1' : '0');
    panel.classList.add('aurion-first-day-guide-ready');

    const steps = cfg.primary.map(function(text, idx){
      return '<div class="aurion-first-day-step"><b>' + String(idx + 1) + '.</b> ' + escapeHtml(text) + '</div>';
    }).join('');

    panel.innerHTML = '' +
      '<div class="aurion-first-day-top">' +
        '<div>' +
          '<div class="aurion-first-day-kicker">First day guide · ' + escapeHtml(cfg.step) + '</div>' +
          '<div class="aurion-first-day-title">' + escapeHtml(cfg.title) + '</div>' +
          '<div class="aurion-first-day-why">' + escapeHtml(cfg.why) + '</div>' +
          '<div class="aurion-first-day-not-started aurion-first-day-why">Start Guest first, then follow one small loop: action → reward → report → next click.</div>' +
          '<div class="aurion-first-day-started aurion-first-day-why">Player started. Keep the next click obvious and ignore advanced systems until needed.</div>' +
        '</div>' +
        '<div class="aurion-first-day-actions">' +
          '<button type="button" data-first-day-action="primary">' + escapeHtml(cfg.action) + '</button>' +
          '<button type="button" class="secondary" data-first-day-action="reports">Reports</button>' +
          '<button type="button" class="secondary" data-first-day-action="toggle">' + (collapsed ? 'Show guide' : 'Collapse') + '</button>' +
        '</div>' +
      '</div>' +
      '<div class="aurion-first-day-body">' +
        '<div class="aurion-first-day-steps">' + steps + '</div>' +
        '<div class="aurion-first-day-reward"><b>' + escapeHtml(cfg.reward) + '</b><div class="aurion-first-day-next">Next: ' + escapeHtml(cfg.next) + '</div></div>' +
      '</div>';

    const primary = panel.querySelector('[data-first-day-action="primary"]');
    if(primary) primary.addEventListener('click', function(){ switchScene(cfg.actionScene); });
    const reports = panel.querySelector('[data-first-day-action="reports"]');
    if(reports) reports.addEventListener('click', function(){ switchScene('reports'); });
    const toggle = panel.querySelector('[data-first-day-action="toggle"]');
    if(toggle) toggle.addEventListener('click', function(){ setCollapsed(!isCollapsed()); schedule(); });
  }

  function escapeHtml(value){
    return String(value == null ? '' : value).replace(/[&<>"']/g, function(ch){
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch] || ch;
    });
  }

  function schedule(){
    if(scheduled) return;
    scheduled = true;
    const run = function(){ scheduled = false; render(); };
    if(typeof requestAnimationFrame === 'function') requestAnimationFrame(run);
    else setTimeout(run, 16);
  }

  function boot(){
    render();
    if(!window.__AurionFirstDayGuideInterval){
      window.__AurionFirstDayGuideInterval = setInterval(function(){ render(); }, 1500);
    }
    if(!window.__AurionFirstDayGuideObserver && typeof MutationObserver !== 'undefined'){
      window.__AurionFirstDayGuideObserver = new MutationObserver(function(){ schedule(); });
      window.__AurionFirstDayGuideObserver.observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['data-scene','data-stage-pane','class']});
    }
    window.AurionFirstDayGuide = {
      version: VERSION,
      scenes: SCENES.slice(),
      render: render,
      switchScene: switchScene,
      collapse: function(value){ setCollapsed(!!value); render(); },
      currentScene: currentScene
    };
  }

  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
