// AURION v26 — Player Stage Shell
// UI-only layer: turns the accumulated debug/dashboard surface into one readable player stage.
// It never mutates game truth-state and never sends commands.
(function(){
  'use strict';

  const PANE_KEYS = ['village','map','quests','reports','more'];
  const DEFAULT_PANE = 'village';

  function $(id){ return document.getElementById(id); }
  function hasPlayer(){
    try {
      return !!(
        localStorage.getItem('aurion_dev_player_id') ||
        localStorage.getItem('aurion.last_player_id') ||
        localStorage.getItem('aurion_player_id') ||
        localStorage.getItem('aurion_session_token')
      );
    } catch(_e){ return false; }
  }

  function normPane(p){
    p = String(p || '').toLowerCase().trim();
    if(p === 'report') return 'reports';
    if(p === 'quest') return 'quests';
    if(PANE_KEYS.indexOf(p) >= 0) return p;
    return DEFAULT_PANE;
  }

  function setPane(p, opts){
    p = normPane(p);
    document.body.classList.add('aurion-stage-shell');
    document.body.setAttribute('data-stage-pane', p);
    try { sessionStorage.setItem('aurion.stage.pane', p); } catch(_e) {}

    PANE_KEYS.forEach(function(k){
      const b = $('tab_' + k);
      if(b){
        b.classList.toggle('stageActive', k === p);
        b.setAttribute('aria-pressed', k === p ? 'true' : 'false');
      }
    });

    const title = $('aurionStageTitle');
    const hint = $('aurionStageHint');
    if(title && hint){
      const copy = {
        village: ['Village', 'Build first. Upgrade food/resources, then train units.'],
        map: ['World Map', 'Scout nearby tiles, find NPCs, dungeons and resources.'],
        quests: ['Quests', 'Follow the next objective. Claim only when complete.'],
        reports: ['Reports', 'Read outcomes, replay battles, and check proof links.'],
        more: ['More Systems', 'Advanced systems stay here so the first loop stays readable.']
      }[p];
      title.textContent = copy[0];
      hint.textContent = copy[1];
    }

    if(!opts || opts.scroll !== false){
      const target = p === 'map' ? $('mapCard') : p === 'quests' ? $('questsCard') : p === 'reports' ? $('reportsWrap') : p === 'more' ? $('heroWrap') : ($('villageSceneCard') || $('villageHomeCard'));
      if(target && typeof target.scrollIntoView === 'function'){
        setTimeout(function(){ target.scrollIntoView({block:'start', behavior:'smooth'}); }, 20);
      }
    }
  }

  function ensureStageHeader(){
    if($('aurionStageHeader')) return;
    const playCard = $('playCard');
    if(!playCard) return;
    const div = document.createElement('div');
    div.id = 'aurionStageHeader';
    div.innerHTML = '<div><div id="aurionStageTitle">Village</div><div id="aurionStageHint" class="small">Build first. Upgrade food/resources, then train units.</div></div><div id="aurionStageMiniGoal" class="small">Goal: build → train → fight → report.</div>';
    playCard.insertBefore(div, playCard.firstChild);
  }

  function bindTabs(){
    const map = {tab_map:'map', tab_village:'village', tab_quests:'quests', tab_inbox:'quests', tab_reports:'reports', tab_more:'more'};
    Object.keys(map).forEach(function(id){
      const b = $(id);
      if(!b || b.dataset.stageShellBound === '1') return;
      b.dataset.stageShellBound = '1';
      b.addEventListener('click', function(ev){
        try { ev.preventDefault(); ev.stopPropagation(); } catch(_e) {}
        setPane(map[id]);
      }, true);
    });
  }

  function refreshStartedState(){
    document.body.classList.toggle('aurion-player-started', hasPlayer());
  }

  function injectCss(){
    if($('aurionStageShellV26Css')) return;
    const style = document.createElement('style');
    style.id = 'aurionStageShellV26Css';
    style.textContent = `
/* AURION v26 — Player Stage Shell. UI-only, public-mode readability layer. */
body.aurion-stage-shell{background:radial-gradient(circle at 50% 0%,rgba(27,70,72,.42),rgba(7,10,18,.98) 46%,#050811 100%) !important;}
body.aurion-stage-shell #betaRootActions{max-width:1040px !important;}
body.aurion-stage-shell.aurion-player-started #betaRootActions{display:none !important;}
body.aurion-stage-shell #playCard{max-width:1420px;margin:16px auto 64px auto !important;padding:16px !important;border-color:rgba(96,165,250,.18) !important;background:linear-gradient(180deg,rgba(17,24,39,.93),rgba(10,15,26,.96)) !important;box-shadow:0 24px 70px rgba(0,0,0,.42) !important;}
body.aurion-stage-shell #playCard>h3{display:none !important;}
body.aurion-stage-shell #aurionStageHeader{display:flex;align-items:flex-start;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:14px;padding:12px 14px;border:1px solid rgba(255,255,255,.12);border-radius:16px;background:linear-gradient(135deg,rgba(96,165,250,.13),rgba(52,211,153,.08));}
body.aurion-stage-shell #aurionStageTitle{font-weight:950;font-size:22px;letter-spacing:.03em;color:#f8fafc;}
body.aurion-stage-shell #aurionStageHint,body.aurion-stage-shell #aurionStageMiniGoal{opacity:.86;}
body.aurion-stage-shell .travianTabs{position:sticky;top:68px;z-index:80;background:rgba(10,15,26,.96);padding:10px;border-radius:16px;border:1px solid rgba(255,255,255,.10);box-shadow:0 16px 46px rgba(0,0,0,.35);}
body.aurion-stage-shell .travianTabs button.stageActive{border-color:rgba(96,165,250,.75) !important;box-shadow:0 0 0 2px rgba(96,165,250,.20),0 10px 26px rgba(37,99,235,.22) !important;background:linear-gradient(135deg,rgba(37,99,235,.70),rgba(20,184,166,.32)) !important;color:#fff !important;}
body.aurion-stage-shell #tutorialCard,body.aurion-stage-shell #happyPathCard,body.aurion-stage-shell #commandBuilderCard,body.aurion-stage-shell #tickSummaryCard,body.aurion-stage-shell #villagesCard,body.aurion-stage-shell #allianceCard,body.aurion-stage-shell #marketCard,body.aurion-stage-shell #seasonMetaCard,body.aurion-stage-shell #researchMetaCard,body.aurion-stage-shell #walletCard,body.aurion-stage-shell #regionsCard,body.aurion-stage-shell #craftingCard,body.aurion-stage-shell #shopCard,body.aurion-stage-shell #advancedDetails,body.aurion-stage-shell #heroWrap,body.aurion-stage-shell #feedWrap,body.aurion-stage-shell #reportsWrap,body.aurion-stage-shell #activityCard,body.aurion-stage-shell #questsCard,body.aurion-stage-shell #mapCard,body.aurion-stage-shell #villageSceneCard,body.aurion-stage-shell #villageHomeCard{display:none !important;}
body.aurion-stage-shell[data-stage-pane="village"] #villageSceneCard,body.aurion-stage-shell[data-stage-pane="village"] #villageHomeCard{display:block !important;}
body.aurion-stage-shell[data-stage-pane="map"] #mapCard{display:block !important;}
body.aurion-stage-shell[data-stage-pane="quests"] #questsCard,body.aurion-stage-shell[data-stage-pane="quests"] #dailyQuestCard,body.aurion-stage-shell[data-stage-pane="quests"] #weeklyQuestCard{display:block !important;}
body.aurion-stage-shell[data-stage-pane="reports"] #activityCard,body.aurion-stage-shell[data-stage-pane="reports"] #feedWrap,body.aurion-stage-shell[data-stage-pane="reports"] #reportsWrap{display:block !important;}
body.aurion-stage-shell[data-stage-pane="more"] #heroWrap,body.aurion-stage-shell[data-stage-pane="more"] #marketCard,body.aurion-stage-shell[data-stage-pane="more"] #allianceCard,body.aurion-stage-shell[data-stage-pane="more"] #tickSummaryCard{display:block !important;}
body.aurion-stage-shell #villageSceneCard,body.aurion-stage-shell #villageHomeCard,body.aurion-stage-shell #mapCard,body.aurion-stage-shell #questsCard,body.aurion-stage-shell #reportsWrap,body.aurion-stage-shell #feedWrap,body.aurion-stage-shell #heroWrap{max-width:1120px;margin-left:auto !important;margin-right:auto !important;border-radius:18px !important;border-color:rgba(255,255,255,.13) !important;background:rgba(17,24,39,.86) !important;}
body.aurion-stage-shell #villageSceneCard{border-color:rgba(52,211,153,.30) !important;}
body.aurion-stage-shell #mapCard{border-color:rgba(96,165,250,.30) !important;min-height:70vh;}
body.aurion-stage-shell #questsCard{border-color:rgba(250,204,21,.28) !important;}
body.aurion-stage-shell #reportsWrap{border:1px solid rgba(255,255,255,.13);border-radius:18px;padding:14px;background:rgba(17,24,39,.86);}
body.aurion-stage-shell #actionBar,body.aurion-stage-shell #devConsoleBox,body.aurion-stage-shell #doctorWrap,body.aurion-stage-shell #statusOut,body.aurion-stage-shell [data-dev-only="1"]{display:none !important;}
body.aurion-stage-shell.devMode #actionBar,body.aurion-stage-shell.devMode #devConsoleBox,body.aurion-stage-shell.devMode #doctorWrap,body.aurion-stage-shell.devMode #statusOut,body.aurion-stage-shell.devMode [data-dev-only="1"]{display:block !important;}
body.aurion-stage-shell #aurionVillageScene,body.aurion-stage-shell .villageSceneWrap{max-width:760px;margin-left:auto;margin-right:auto;}
body.aurion-stage-shell #playMapGrid.aurionSqGrid{--sq-tile:30px;--sq-gap:3px;max-height:72vh;background:radial-gradient(circle at 50% 45%,rgba(52,211,153,.09),rgba(0,0,0,.20));border:1px solid rgba(255,255,255,.10);}
@media(max-width:900px){body.aurion-stage-shell #playMapGrid.aurionSqGrid{--sq-tile:24px;}body.aurion-stage-shell .travianTabs{top:0;}}
`;
    document.head.appendChild(style);
  }

  function boot(){
    injectCss();
    ensureStageHeader();
    bindTabs();
    refreshStartedState();
    let pane = DEFAULT_PANE;
    try { pane = sessionStorage.getItem('aurion.stage.pane') || DEFAULT_PANE; } catch(_e) {}
    setPane(pane, {scroll:false});
    setInterval(refreshStartedState, 1500);
    window.AurionStageShell = {setPane:setPane, refresh:boot};
  }

  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
