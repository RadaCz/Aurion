// AURION v31 — Scene Polish Pack
// UI-only polish layer for Village, Map, Quests and Reports scenes.
(function(){
  'use strict';

  const VERSION = 'v31';
  const STYLE_ID = 'aurionScenePolishV31Css';
  const PANEL_IDS = [
    'aurionVillageFirstScenePolish',
    'aurionMapFirstScenePolish',
    'aurionQuestRewardPolish',
    'aurionReportRewardPolish'
  ];
  let scheduled = false;

  function byId(id){ return document.getElementById(String(id || '')); }

  function ensureStyle(){
    if(byId(STYLE_ID)) return;
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = `
body.aurion-scene-director .aurion-scene-polish-card{border:1px solid rgba(148,163,184,.22);border-radius:18px;background:linear-gradient(135deg,rgba(15,23,42,.86),rgba(30,41,59,.66));box-shadow:0 16px 40px rgba(0,0,0,.25);padding:14px 16px;margin:10px 0 14px 0;color:#f8fafc;}
body.aurion-scene-director .aurion-scene-polish-kicker{font-size:11px;text-transform:uppercase;letter-spacing:.14em;color:#93c5fd;font-weight:900;opacity:.95;}
body.aurion-scene-director .aurion-scene-polish-title{font-size:19px;font-weight:950;letter-spacing:.02em;margin-top:4px;}
body.aurion-scene-director .aurion-scene-polish-copy{font-size:13px;line-height:1.45;opacity:.88;margin-top:6px;max-width:820px;}
body.aurion-scene-director .aurion-scene-polish-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:12px;}
body.aurion-scene-director .aurion-scene-polish-step{border:1px solid rgba(255,255,255,.10);border-radius:14px;background:rgba(2,6,23,.35);padding:10px;min-height:74px;}
body.aurion-scene-director .aurion-scene-polish-step b{display:block;font-size:13px;margin-bottom:4px;}
body.aurion-scene-director .aurion-scene-polish-step span{display:block;font-size:12px;opacity:.84;line-height:1.38;}
body.aurion-scene-director .aurion-scene-polish-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;}
body.aurion-scene-director .aurion-scene-polish-actions button{width:auto;min-width:120px;padding:8px 12px;border-radius:12px;border:1px solid rgba(52,211,153,.28);background:linear-gradient(135deg,rgba(16,185,129,.26),rgba(37,99,235,.18));color:#f8fafc;font-weight:850;cursor:pointer;}
body.aurion-scene-director .aurion-scene-polish-actions button.secondary{border-color:rgba(148,163,184,.24);background:rgba(15,23,42,.68);}
body.aurion-scene-director .aurion-scene-polish-reward{border-left:4px solid rgba(52,211,153,.75);}
body.aurion-scene-director .aurion-scene-polish-map{border-left:4px solid rgba(96,165,250,.75);}
body.aurion-scene-director .aurion-scene-polish-quest{border-left:4px solid rgba(250,204,21,.80);}
body.aurion-scene-director .aurion-scene-polish-report{border-left:4px solid rgba(168,85,247,.75);}
body.aurion-scene-director[data-scene='village'] #villageSceneCard .villageSceneWrap{margin-top:14px;}
body.aurion-scene-director[data-scene='village'] #aurionBuildPrimary,body.aurion-scene-director[data-scene='village'] #aurionBuildBoard{border-radius:16px;}
body.aurion-scene-director[data-scene='map'] #mapCard{padding:16px !important;}
body.aurion-scene-director[data-scene='map'] #mapActionButtons{border:1px solid rgba(96,165,250,.18);border-radius:14px;padding:10px !important;}
body.aurion-scene-director[data-scene='quests'] #nextStepPanel,body.aurion-scene-director[data-scene='reports'] #lastActionReportPanel,body.aurion-scene-director[data-scene='reports'] #exportProofPanel{border-radius:16px !important;}
@media(max-width:900px){body.aurion-scene-director .aurion-scene-polish-steps{grid-template-columns:1fr;}body.aurion-scene-director .aurion-scene-polish-actions button{flex:1;}}
`;
    document.head.appendChild(style);
  }

  function makeStep(title, text){
    const div = document.createElement('div');
    div.className = 'aurion-scene-polish-step';
    const b = document.createElement('b');
    b.textContent = title;
    const span = document.createElement('span');
    span.textContent = text;
    div.appendChild(b);
    div.appendChild(span);
    return div;
  }

  function makeAction(label, scene, secondary){
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = label;
    btn.setAttribute('data-scene-polish-action', scene);
    if(secondary) btn.className = 'secondary';
    btn.addEventListener('click', function(){
      if(window.AurionSceneDirector && typeof window.AurionSceneDirector.setScene === 'function'){
        window.AurionSceneDirector.setScene(scene, {scroll:true});
      } else if(window.AurionStageShell && typeof window.AurionStageShell.setPane === 'function'){
        window.AurionStageShell.setPane(scene, {scroll:true});
      }
    });
    return btn;
  }

  function makePanel(id, klass, kicker, title, copy, steps, actions){
    let panel = byId(id);
    if(panel) return panel;
    panel = document.createElement('section');
    panel.id = id;
    panel.className = 'aurion-scene-polish-card ' + klass;
    panel.setAttribute('aria-label', title);

    const k = document.createElement('div');
    k.className = 'aurion-scene-polish-kicker';
    k.textContent = kicker;
    const t = document.createElement('div');
    t.className = 'aurion-scene-polish-title';
    t.textContent = title;
    const c = document.createElement('div');
    c.className = 'aurion-scene-polish-copy';
    c.textContent = copy;
    const list = document.createElement('div');
    list.className = 'aurion-scene-polish-steps';
    steps.forEach(function(step){ list.appendChild(makeStep(step[0], step[1])); });
    const row = document.createElement('div');
    row.className = 'aurion-scene-polish-actions';
    actions.forEach(function(action){ row.appendChild(makeAction(action[0], action[1], !!action[2])); });

    panel.appendChild(k);
    panel.appendChild(t);
    panel.appendChild(c);
    panel.appendChild(list);
    panel.appendChild(row);
    return panel;
  }

  function insertAfterHeader(parent, panel){
    if(!parent || !panel || panel.parentElement === parent) return;
    const row = parent.querySelector(':scope > .row') || parent.querySelector(':scope > h3');
    if(row && row.nextSibling) parent.insertBefore(panel, row.nextSibling);
    else parent.insertBefore(panel, parent.firstChild || null);
  }

  function polishVillageScene(){
    const host = byId('villageSceneCard');
    if(!host) return false;
    host.classList.add('aurion-village-first-scene-polished');
    const panel = makePanel(
      'aurionVillageFirstScenePolish',
      'aurion-scene-polish-reward',
      'Village first scene',
      'Build the village before expanding.',
      'Your first loop is simple: choose a building pad, start one resource upgrade, then read the result. The server still enforces build rules; this panel only makes the player path visible.',
      [
        ['1. Pick a pad', 'Click Farm, Lumber, Clay or Iron in the village scene.'],
        ['2. Start one build', 'Use the visible build action and let the queue/proof record the result.'],
        ['3. Continue outward', 'After the reward, open the map or reports for the next choice.']
      ],
      [
        ['Open Map', 'map', false],
        ['Read Reports', 'reports', true],
        ['See Quests', 'quests', true]
      ]
    );
    insertAfterHeader(host, panel);
    return true;
  }

  function polishMapScene(){
    const host = byId('mapCard');
    if(!host) return false;
    host.classList.add('aurion-map-first-scene-polished');
    const panel = makePanel(
      'aurionMapFirstScenePolish',
      'aurion-scene-polish-map',
      'Map first scene',
      'Explore one nearby tile.',
      'The map should be a decision surface, not a debug grid. Select a nearby tile, choose a safe action, then use the report/proof path to understand the outcome.',
      [
        ['1. Select nearby', 'Start close to your village so the next action is readable.'],
        ['2. Scout or travel', 'Use the visible tile actions instead of searching command panels.'],
        ['3. Check the outcome', 'Reports and proof explain what changed and what to do next.']
      ],
      [
        ['Read Reports', 'reports', false],
        ['Back to Village', 'village', true],
        ['Quest Goals', 'quests', true]
      ]
    );
    insertAfterHeader(host, panel);
    return true;
  }

  function polishQuestReportReward(){
    const questHost = byId('questsCard');
    const reportHost = byId('reportsWrap');
    let ok = false;
    if(questHost){
      questHost.classList.add('aurion-quest-reward-polished');
      const questPanel = makePanel(
        'aurionQuestRewardPolish',
        'aurion-scene-polish-quest',
        'Quest reward path',
        'Use quests as the first-day task list.',
        'Quests should answer one question: what should I do next? Keep the first loop focused on village, resources, map, report and reward.',
        [
          ['1. One visible goal', 'Follow the current next-step panel instead of scanning every system.'],
          ['2. Reward after action', 'Build or explore should create a readable reward/progress moment.'],
          ['3. Return to play', 'The next scene should be Village, Map or Reports, not a raw JSON panel.']
        ],
        [
          ['Go Village', 'village', false],
          ['Go Map', 'map', true],
          ['Open Reports', 'reports', true]
        ]
      );
      insertAfterHeader(questHost, questPanel);
      ok = true;
    }
    if(reportHost){
      reportHost.classList.add('aurion-report-reward-polished');
      const reportPanel = makePanel(
        'aurionReportRewardPolish',
        'aurion-scene-polish-report',
        'Report reward path',
        'Result, proof, replay and next choice.',
        'Reports are the memory of the strategy loop. They should show the result, proof, replay path and the next click.',
        [
          ['1. Result', 'Read the newest action result first.'],
          ['2. Proof / replay', 'Use proof and replay when the result needs evidence.'],
          ['3. Next click', 'Return to Village or Map with a concrete next choice.']
        ],
        [
          ['Back to Map', 'map', false],
          ['Back to Village', 'village', true],
          ['Quest Goals', 'quests', true]
        ]
      );
      insertAfterHeader(reportHost, reportPanel);
      ok = true;
    }
    return ok;
  }

  function applyScenePolish(){
    ensureStyle();
    const villageOk = polishVillageScene();
    const mapOk = polishMapScene();
    const qrOk = polishQuestReportReward();
    document.body.classList.toggle('aurion-scene-polish-ready', !!(villageOk && mapOk && qrOk));
  }

  function schedulePolish(){
    if(scheduled) return;
    scheduled = true;
    const run = function(){ scheduled = false; applyScenePolish(); };
    if(typeof requestAnimationFrame === 'function') requestAnimationFrame(run);
    else setTimeout(run, 16);
  }

  function boot(){
    applyScenePolish();
    if(!window.__AurionScenePolishInterval){
      window.__AurionScenePolishInterval = setInterval(function(){ applyScenePolish(); }, 1200);
    }
    if(!window.__AurionScenePolishObserver && typeof MutationObserver !== 'undefined'){
      window.__AurionScenePolishObserver = new MutationObserver(function(){ schedulePolish(); });
      window.__AurionScenePolishObserver.observe(document.body, {childList:true, subtree:true});
    }
    window.AurionScenePolish = {
      version: VERSION,
      panels: PANEL_IDS.slice(),
      polishVillageScene: polishVillageScene,
      polishMapScene: polishMapScene,
      polishQuestReportReward: polishQuestReportReward,
      applyScenePolish: applyScenePolish
    };
  }

  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
