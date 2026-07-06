// AURION v28/v34 — Game Scene Director
// UI-only layout authority for /game/. It controls presentation scenes over the legacy dashboard.
(function(){
  'use strict';

  const SCENE_KEYS = ['village','map','quests','reports','more'];
  const DEFAULT_SCENE = 'village';
  const STORAGE_KEY = 'aurion.scene_director.scene.v1';

  const SCENES = {
    village: {
      title: 'Village',
      hint: 'Build and upgrade your first village before expanding outward.',
      main: ['villageSceneCard','villageHomeCard'],
      support: ['playerFirstRewardPanel','nextStepPanel','lastActionReportPanel','exportProofPanel'],
      hide: ['mapCard','questsCard','dailyQuestCard','weeklyQuestCard','activityCard','feedWrap','reportsWrap','heroWrap','marketCard','allianceCard','tickSummaryCard','villagesCard','seasonMetaCard','researchMetaCard','walletCard','regionsCard','craftingCard','shopCard','inboxWrap','inboxCard','inventoryBox','dungeonBox','expeditionBox']
    },
    map: {
      title: 'Map',
      hint: 'Pick a nearby tile, scout or travel, then read the report.',
      main: ['mapCard'],
      support: ['nextStepPanel','lastActionReportPanel','exportProofPanel','dungeonNearbyBox'],
      hide: ['villageSceneCard','villageHomeCard','questsCard','dailyQuestCard','weeklyQuestCard','activityCard','feedWrap','reportsWrap','heroWrap','marketCard','allianceCard','tickSummaryCard','villagesCard','seasonMetaCard','researchMetaCard','walletCard','regionsCard','craftingCard','shopCard','inboxWrap','inboxCard','inventoryBox','dungeonBox','expeditionBox']
    },
    quests: {
      title: 'Quests',
      hint: 'Use quests as your first-day task list.',
      main: ['questsCard','dailyQuestCard','weeklyQuestCard'],
      support: ['nextStepPanel','playerFirstRewardPanel'],
      hide: ['villageSceneCard','villageHomeCard','mapCard','dungeonNearbyBox','inboxWrap','inboxCard','inventoryBox','dungeonBox','expeditionBox','activityCard','feedWrap','reportsWrap','heroWrap','marketCard','allianceCard','tickSummaryCard','villagesCard','seasonMetaCard','researchMetaCard','walletCard','regionsCard','craftingCard','shopCard','inboxWrap','inboxCard','inventoryBox','dungeonBox','expeditionBox']
    },
    reports: {
      title: 'Reports',
      hint: 'Read what happened, inspect proof, then choose the next action.',
      main: ['reportsWrap'],
      support: ['lastActionReportPanel','exportProofPanel','nextStepPanel','activityCard','feedWrap'],
      hide: ['villageSceneCard','villageHomeCard','mapCard','questsCard','dailyQuestCard','weeklyQuestCard','heroWrap','marketCard','allianceCard','tickSummaryCard','villagesCard','seasonMetaCard','researchMetaCard','walletCard','regionsCard','craftingCard','shopCard','inboxWrap','inboxCard','inventoryBox','dungeonBox','expeditionBox']
    },
    more: {
      title: 'More',
      hint: 'Advanced systems stay here so the first loop remains readable.',
      main: ['heroWrap','marketCard','allianceCard','tickSummaryCard'],
      support: ['villagesCard','seasonMetaCard','researchMetaCard','walletCard','regionsCard','craftingCard','shopCard','inventoryBox','dungeonBox','expeditionBox'],
      hide: ['villageSceneCard','villageHomeCard','mapCard','questsCard','dailyQuestCard','weeklyQuestCard','activityCard','feedWrap','reportsWrap','inboxWrap','inboxCard','dungeonNearbyBox']
    }
  };

  const DEV_SURFACES = ['actionBar','devConsoleBox','doctorWrap','statusOut','betaDevTools','betaDevToolsToggle'];
  const START_SURFACES = ['betaRootActions','betaOpenCard','betaOnboardingCard'];
  const TOP_SURFACES = ['travianTopbar','gameBrand'];
  const LEFTOVER_DASHBOARD_SURFACES = ['dungeonNearbyBox','inboxWrap','inboxCard','inventoryBox','dungeonBox','expeditionBox'];
  let layoutScheduled = false;

  function scheduleLayout(){
    if(layoutScheduled) return;
    layoutScheduled = true;
    const run = function(){
      layoutScheduled = false;
      applySceneLayout(getInitialScene(), {scroll:false});
    };
    if(typeof requestAnimationFrame === 'function') requestAnimationFrame(run);
    else setTimeout(run, 16);
  }

  function byId(id){ return document.getElementById(String(id || '')); }

  function toScene(value){
    const v = String(value || '').toLowerCase().trim();
    if(v === 'quest' || v === 'inbox') return 'quests';
    if(v === 'report') return 'reports';
    return SCENE_KEYS.indexOf(v) >= 0 ? v : DEFAULT_SCENE;
  }

  function hasPlayer(){
    try {
      const keys = [
        'aurion_dev_player_id',
        'aurion.last_player_id',
        'aurion_player_id',
        'aurion_session_token',
        'aurion_session_id',
        'aurion.session_id',
        'aurion_web_token'
      ];
      return keys.some(function(k){ return !!window.localStorage.getItem(k); });
    } catch(_e) {
      return false;
    }
  }

  function setVisible(id, visible, role){
    const el = byId(id);
    if(!el) return false;
    el.classList.toggle('aurion-scene-director-visible', !!visible);
    el.classList.toggle('aurion-scene-director-hidden', !visible);
    if(role) el.setAttribute('data-scene-role', String(role));
    if(visible){
      el.removeAttribute('hidden');
      el.setAttribute('aria-hidden', 'false');
    } else {
      el.setAttribute('hidden', 'hidden');
      el.setAttribute('aria-hidden', 'true');
    }
    return true;
  }

  function ensureDirectorHeader(){
    if(byId('aurionSceneDirectorHeader')) return;
    const anchor = byId('playCard') || byId('travianRoot') || document.body;
    const header = document.createElement('section');
    header.id = 'aurionSceneDirectorHeader';
    header.setAttribute('aria-label', 'Aurion scene director');
    header.innerHTML = '<div><div id="aurionSceneDirectorTitle">Village</div><div id="aurionSceneDirectorHint" class="small">Build and upgrade your first village before expanding outward.</div></div><div id="aurionSceneDirectorRule" class="small">One scene active. Advanced systems live in More.</div>';
    if(anchor.firstChild) anchor.insertBefore(header, anchor.firstChild);
    else anchor.appendChild(header);
  }



  const RUNTIME_LOOP_COPY = {
    village: {
      title: 'Village loop',
      text: 'Build result → reward → report → next click. Pick a pad, start one build, then open Map or Reports.'
    },
    map: {
      title: 'Map loop',
      text: 'Map tile → scout or travel → report result → next click. Select a nearby tile, then check Reports.'
    },
    quests: {
      title: 'Quest loop',
      text: 'Goal → action → reward → return to Village or Map. Quests keep the first day readable.'
    },
    reports: {
      title: 'Reports loop',
      text: 'Result → proof → replay → next click. Reports explain what happened, why it matters and where to continue.'
    },
    more: {
      title: 'More loop',
      text: 'Advanced systems only. Hero, Market and Alliance stay here so the main player loop stays clean.'
    }
  };

  function ensureRuntimeLoopPanel(){
    let panel = byId('aurionRuntimeSceneLoopPanel');
    if(panel) return panel;
    const anchor = byId('aurionSceneDirectorHeader') || byId('playCard') || document.body;
    panel = document.createElement('section');
    panel.id = 'aurionRuntimeSceneLoopPanel';
    panel.className = 'aurion-runtime-scene-loop-panel';
    panel.setAttribute('aria-label', 'Aurion runtime scene loop');
    panel.innerHTML = '<div id="aurionRuntimeSceneLoopTitle">Village loop</div><div id="aurionRuntimeSceneLoopText">Build result → reward → report → next click.</div>';
    if(anchor && anchor.nextSibling && anchor.parentNode) anchor.parentNode.insertBefore(panel, anchor.nextSibling);
    else if(anchor && anchor.appendChild) anchor.appendChild(panel);
    return panel;
  }

  function updateRuntimeLoopPanel(scene){
    const panel = ensureRuntimeLoopPanel();
    if(!panel) return;
    const cfg = RUNTIME_LOOP_COPY[scene] || RUNTIME_LOOP_COPY[DEFAULT_SCENE];
    const title = byId('aurionRuntimeSceneLoopTitle');
    const text = byId('aurionRuntimeSceneLoopText');
    if(title) title.textContent = cfg.title;
    if(text) text.textContent = cfg.text;
    panel.setAttribute('data-loop-scene', scene);
    panel.classList.add('aurion-scene-director-visible');
    panel.classList.remove('aurion-scene-director-hidden');
    panel.removeAttribute('hidden');
    panel.setAttribute('aria-hidden', 'false');
  }

  function forceMainPanelVisible(id){
    const el = byId(id);
    if(!el) return false;
    el.removeAttribute('hidden');
    el.setAttribute('aria-hidden', 'false');
    el.classList.add('aurion-scene-director-visible');
    el.classList.add('aurion-scene-main');
    el.classList.remove('aurion-scene-director-hidden');
    el.style.display = 'block';
    el.style.visibility = 'visible';
    el.style.opacity = '1';
    return true;
  }

  function applySceneMainHardening(scene){
    if(scene === 'village'){
      forceMainPanelVisible('villageSceneCard');
    } else if(scene === 'map'){
      forceMainPanelVisible('mapCard');
    } else if(scene === 'quests'){
      forceMainPanelVisible('questsCard');
    } else if(scene === 'reports'){
      forceMainPanelVisible('reportsWrap');
    } else if(scene === 'more'){
      ['heroWrap','marketCard','allianceCard','tickSummaryCard'].forEach(forceMainPanelVisible);
    }
  }


  function updateHeader(scene){
    const cfg = SCENES[scene] || SCENES[DEFAULT_SCENE];
    const title = byId('aurionSceneDirectorTitle');
    const hint = byId('aurionSceneDirectorHint');
    if(title) title.textContent = cfg.title;
    if(hint) hint.textContent = cfg.hint;
    const oldTitle = byId('aurionStageTitle');
    const oldHint = byId('aurionStageHint');
    if(oldTitle) oldTitle.textContent = cfg.title;
    if(oldHint) oldHint.textContent = cfg.hint;
  }

  function setScene(scene, opts){
    scene = toScene(scene);
    document.body.classList.add('aurion-scene-director');
    document.body.setAttribute('data-scene', scene);
    document.body.setAttribute('data-stage-pane', scene);
    try { window.sessionStorage.setItem(STORAGE_KEY, scene); } catch(_e) {}
    if(window.AurionStageShell && typeof window.AurionStageShell.setPane === 'function'){
      try { window.AurionStageShell.setPane(scene, {scroll:false}); } catch(_e) {}
    }
    applySceneLayout(scene, opts || {scroll:false});
  }

  function bindTabs(){
    const mapping = {
      tab_village: 'village',
      tab_map: 'map',
      tab_inbox: 'quests',
      tab_quests: 'quests',
      tab_reports: 'reports',
      tab_more: 'more'
    };
    Object.keys(mapping).forEach(function(id){
      const el = byId(id);
      if(!el || el.dataset.sceneDirectorBound === '1') return;
      el.dataset.sceneDirectorBound = '1';
      el.addEventListener('click', function(ev){
        try { ev.preventDefault(); ev.stopPropagation(); } catch(_e) {}
        setScene(mapping[id], {scroll:true});
      }, true);
    });
  }

  function markTabs(scene){
    const active = toScene(scene);
    const mapping = {
      tab_village: 'village',
      tab_map: 'map',
      tab_inbox: 'quests',
      tab_quests: 'quests',
      tab_reports: 'reports',
      tab_more: 'more'
    };
    Object.keys(mapping).forEach(function(id){
      const el = byId(id);
      if(!el) return;
      const isActive = mapping[id] === active;
      el.classList.toggle('sceneDirectorActive', isActive);
      el.classList.toggle('stageActive', isActive);
      el.setAttribute('aria-pressed', isActive ? 'true' : 'false');
    });
  }

  function applyStartAndDevLayout(){
    const started = hasPlayer();
    document.body.classList.toggle('aurion-player-started', started);
    START_SURFACES.forEach(function(id){
      const el = byId(id);
      if(!el) return;
      if(started){
        el.classList.add('aurion-scene-director-start-hidden');
        el.setAttribute('aria-hidden', 'true');
      } else {
        el.classList.remove('aurion-scene-director-start-hidden');
        el.removeAttribute('aria-hidden');
      }
    });
    const devMode = document.body.classList.contains('devMode');
    DEV_SURFACES.forEach(function(id){
      const el = byId(id);
      if(!el) return;
      el.classList.toggle('aurion-scene-director-dev-hidden', !devMode);
      if(!devMode) el.setAttribute('aria-hidden', 'true');
      else el.removeAttribute('aria-hidden');
    });
    TOP_SURFACES.forEach(function(id){
      const el = byId(id);
      if(el) el.classList.add('aurion-scene-director-top-surface');
    });
  }


  function applyLegacyLeftoverLayout(scene){
    scene = toScene(scene);
    LEFTOVER_DASHBOARD_SURFACES.forEach(function(id){
      const el = byId(id);
      if(!el) return;
      let visible = false;
      if(scene === 'map' && id === 'dungeonNearbyBox') visible = true;
      if(scene === 'more' && (id === 'inventoryBox' || id === 'dungeonBox' || id === 'expeditionBox')) visible = true;
      if(visible){
        el.classList.add('aurion-scene-director-visible');
        el.classList.remove('aurion-scene-director-hidden');
        el.removeAttribute('hidden');
        el.setAttribute('aria-hidden','false');
      } else {
        el.classList.add('aurion-scene-director-hidden');
        el.classList.remove('aurion-scene-director-visible');
        el.setAttribute('hidden','hidden');
        el.setAttribute('aria-hidden','true');
      }
    });
  }

  function uniqueIds(list){
    const seen = Object.create(null);
    return (list || []).filter(function(id){
      const key = String(id || '');
      if(!key || seen[key]) return false;
      seen[key] = true;
      return true;
    });
  }

  function applySceneLayout(scene, opts){
    scene = toScene(scene || document.body.getAttribute('data-scene'));
    const cfg = SCENES[scene] || SCENES[DEFAULT_SCENE];
    const main = uniqueIds(cfg.main || []);
    const support = uniqueIds(cfg.support || []);
    const hide = uniqueIds(cfg.hide || []);
    const visible = Object.create(null);
    main.forEach(function(id){ visible[id] = 'main'; });
    support.forEach(function(id){ if(!visible[id]) visible[id] = 'support'; });
    hide.forEach(function(id){ if(!visible[id]) visible[id] = 'hidden'; });

    Object.keys(visible).forEach(function(id){
      setVisible(id, visible[id] !== 'hidden', visible[id]);
    });
    applyLegacyLeftoverLayout(scene);

    main.concat(support).forEach(function(id){
      const el = byId(id);
      if(!el) return;
      el.classList.toggle('aurion-scene-main', main.indexOf(id) >= 0);
      el.classList.toggle('aurion-scene-support', support.indexOf(id) >= 0);
    });

    updateHeader(scene);
    markTabs(scene);
    applyStartAndDevLayout();
    updateRuntimeLoopPanel(scene);
    applySceneMainHardening(scene);

    if(opts && opts.scroll){
      const targetId = main.find(function(id){ return !!byId(id); });
      const target = targetId ? byId(targetId) : null;
      if(target && typeof target.scrollIntoView === 'function'){
        setTimeout(function(){ target.scrollIntoView({block:'start', behavior:'smooth'}); }, 20);
      }
    }
  }

  function injectCss(){
    if(byId('aurionSceneDirectorV28Css')) return;
    const style = document.createElement('style');
    style.id = 'aurionSceneDirectorV28Css';
    style.textContent = `
body.aurion-scene-director{--scene-max:1180px;background:radial-gradient(circle at 50% 0%,rgba(32,95,90,.34),rgba(7,10,18,.98) 44%,#050812 100%) !important;}
body.aurion-scene-director #travianRoot{display:block !important;}
body.aurion-scene-director #travianTopbar{position:sticky;top:0;z-index:120;background:rgba(8,13,24,.96) !important;backdrop-filter:blur(14px);border-bottom:1px solid rgba(255,255,255,.10);box-shadow:0 10px 34px rgba(0,0,0,.34);}
body.aurion-scene-director #gameBrand{display:none !important;}
body.aurion-scene-director #playCard{max-width:var(--scene-max) !important;margin:14px auto 72px auto !important;padding:16px !important;border-radius:22px !important;overflow:visible !important;}
body.aurion-scene-director #aurionStageHeader{display:none !important;}
body.aurion-scene-director #aurionSceneDirectorHeader{max-width:var(--scene-max);margin:12px auto 12px auto;padding:14px 16px;border:1px solid rgba(96,165,250,.22);border-radius:18px;background:linear-gradient(135deg,rgba(37,99,235,.17),rgba(16,185,129,.10));display:flex;align-items:flex-start;justify-content:space-between;gap:12px;box-shadow:0 14px 38px rgba(0,0,0,.26);}
body.aurion-scene-director #aurionSceneDirectorTitle{font-size:24px;font-weight:950;letter-spacing:.03em;color:#f8fafc;}
body.aurion-scene-director #aurionSceneDirectorHint,body.aurion-scene-director #aurionSceneDirectorRule{opacity:.86;}
body.aurion-scene-director .travianTabs{position:sticky;top:62px;z-index:130;max-width:var(--scene-max);margin:0 auto 12px auto !important;background:rgba(8,13,24,.97) !important;border:1px solid rgba(255,255,255,.12);border-radius:18px;padding:10px;display:flex;gap:8px;justify-content:center;box-shadow:0 14px 38px rgba(0,0,0,.32);}
body.aurion-scene-director .travianTabs button{min-width:112px;}
body.aurion-scene-director .travianTabs button.sceneDirectorActive{border-color:rgba(52,211,153,.80) !important;background:linear-gradient(135deg,rgba(16,185,129,.64),rgba(37,99,235,.44)) !important;box-shadow:0 0 0 2px rgba(52,211,153,.18),0 10px 26px rgba(16,185,129,.20) !important;color:#fff !important;}
body.aurion-scene-director .aurion-scene-director-hidden,body.aurion-scene-director .aurion-scene-director-dev-hidden,body.aurion-scene-director.aurion-player-started .aurion-scene-director-start-hidden{display:none !important;}
body.aurion-scene-director .aurion-scene-director-visible{display:block !important;visibility:visible !important;opacity:1 !important;}
body.aurion-scene-director #aurionRuntimeSceneLoopPanel{max-width:var(--scene-max);margin:8px auto 12px auto;padding:12px 14px;border:1px solid rgba(52,211,153,.25);border-radius:16px;background:linear-gradient(135deg,rgba(16,185,129,.14),rgba(37,99,235,.12));box-shadow:0 12px 30px rgba(0,0,0,.22);color:#f8fafc;}
body.aurion-scene-director #aurionRuntimeSceneLoopTitle{font-weight:950;letter-spacing:.03em;margin-bottom:4px;}
body.aurion-scene-director #aurionRuntimeSceneLoopText{font-size:13px;line-height:1.42;opacity:.90;}
body.aurion-scene-director[data-scene="map"] #mapCard,body.aurion-scene-director[data-scene="reports"] #reportsWrap,body.aurion-scene-director[data-scene="quests"] #questsCard,body.aurion-scene-director[data-scene="village"] #villageSceneCard{display:block !important;visibility:visible !important;opacity:1 !important;}
body.aurion-scene-director[data-scene="village"] #villageSceneCard{display:block !important;}
body.aurion-scene-director[data-scene="map"] #mapCard{display:block !important;}
body.aurion-scene-director[data-scene="quests"] #questsCard{display:block !important;}
body.aurion-scene-director[data-scene="reports"] #reportsWrap{display:block !important;}
body.aurion-scene-director[data-scene="reports"] #activityCard,body.aurion-scene-director[data-scene="reports"] #feedWrap{display:block !important;}
body.aurion-scene-director:not([data-scene="map"]) #dungeonNearbyBox,body.aurion-scene-director:not([data-scene="reports"]) #inboxWrap,body.aurion-scene-director:not([data-scene="reports"]) #inboxCard{display:none !important;}
body.aurion-scene-director[data-scene="village"] #mapCard,body.aurion-scene-director[data-scene="village"] #reportsWrap,body.aurion-scene-director[data-scene="village"] #inboxWrap{display:none !important;}
body.aurion-scene-director[data-scene="map"] #reportsWrap,body.aurion-scene-director[data-scene="map"] #inboxWrap,body.aurion-scene-director[data-scene="map"] #inboxCard{display:none !important;}
body.aurion-scene-director[data-scene="quests"] #mapCard,body.aurion-scene-director[data-scene="quests"] #reportsWrap,body.aurion-scene-director[data-scene="quests"] #inboxWrap{display:none !important;}
body.aurion-scene-director[data-scene="more"] #mapCard,body.aurion-scene-director[data-scene="more"] #reportsWrap,body.aurion-scene-director[data-scene="more"] #inboxWrap,body.aurion-scene-director[data-scene="more"] #dungeonNearbyBox{display:none !important;}
body.aurion-scene-director .aurion-scene-main{max-width:var(--scene-max) !important;margin:12px auto !important;border-radius:22px !important;border-color:rgba(255,255,255,.14) !important;background:linear-gradient(180deg,rgba(17,24,39,.92),rgba(10,15,26,.96)) !important;box-shadow:0 24px 70px rgba(0,0,0,.34) !important;}
body.aurion-scene-director .aurion-scene-support{max-width:var(--scene-max) !important;margin:10px auto !important;border-radius:18px !important;}
body.aurion-scene-director[data-scene="village"] #villageSceneCard{border-color:rgba(52,211,153,.34) !important;}
body.aurion-scene-director[data-scene="map"] #mapCard{border-color:rgba(96,165,250,.40) !important;min-height:72vh;}
body.aurion-scene-director[data-scene="quests"] #questsCard{border-color:rgba(250,204,21,.34) !important;}
body.aurion-scene-director[data-scene="reports"] #reportsWrap{border:1px solid rgba(255,255,255,.14);padding:14px;}
body.aurion-scene-director[data-scene="more"] #heroWrap,body.aurion-scene-director[data-scene="more"] #marketCard,body.aurion-scene-director[data-scene="more"] #allianceCard,body.aurion-scene-director[data-scene="more"] #tickSummaryCard{display:block !important;}
body.aurion-scene-director #betaRootActions,body.aurion-scene-director #betaOpenCard,body.aurion-scene-director #betaOnboardingCard{max-width:var(--scene-max) !important;margin-left:auto !important;margin-right:auto !important;}
body.aurion-scene-director #playMapGrid.aurionSqGrid{max-height:74vh;}
@media(max-width:900px){body.aurion-scene-director .travianTabs{top:0;overflow-x:auto;justify-content:flex-start}body.aurion-scene-director .travianTabs button{min-width:96px}body.aurion-scene-director #aurionSceneDirectorHeader{margin-left:8px;margin-right:8px}}
`;
    document.head.appendChild(style);
  }

  function getInitialScene(){
    try {
      const stored = window.sessionStorage.getItem(STORAGE_KEY);
      if(stored) return toScene(stored);
    } catch(_e) {}
    const existing = document.body.getAttribute('data-stage-pane') || document.body.getAttribute('data-scene');
    return toScene(existing || DEFAULT_SCENE);
  }

  function boot(){
    injectCss();
    ensureDirectorHeader();
    bindTabs();
    setScene(getInitialScene(), {scroll:false});
    if(!window.__AurionSceneDirectorInterval){
      window.__AurionSceneDirectorInterval = setInterval(function(){ applySceneLayout(getInitialScene(), {scroll:false}); }, 1000);
    }
    if(!window.__AurionSceneDirectorObserver && typeof MutationObserver !== 'undefined'){
      window.__AurionSceneDirectorObserver = new MutationObserver(function(){ scheduleLayout(); });
      window.__AurionSceneDirectorObserver.observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['style','class','hidden','data-stage-pane','data-scene']});
    }
    window.AurionSceneDirector = {
      version: 'v33-runtime-p1-repair',
      scenes: SCENE_KEYS.slice(),
      setScene: setScene,
      applySceneLayout: applySceneLayout,
      refresh: function(){ applySceneLayout(getInitialScene(), {scroll:false}); }
    };
  }

  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
