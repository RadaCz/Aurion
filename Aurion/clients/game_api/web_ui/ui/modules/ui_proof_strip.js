// UI Proof Strip Module (v184)
// Shows "last proof" (recent report) and gives 1-click open/replay.
// UI-only: reads API and triggers existing report/replay UI.

(function () {
  const HISTORY_KEY = 'aurion.ui.proof_history.v1';
  const CACHE_KEY = 'aurion.ui.proof_cache.v1';
  const LAST_ACTION_KEY = 'aurion.ui.last_action.v1';
  const PENDING_ACTION_KEY = 'aurion.ui.pending_action.v1';
  function $(id) {
    if (typeof window.__AURION_$ === 'function') {
      return window.__AURION_$(id);
    }
    return document.getElementById(id);
  }

  function setVisible(el, on) {
    if (!el) return;
    el.style.display = on ? '' : 'none';
  }

  function safeJsonParse(s) {
    try {
      return JSON.parse(String(s || ''));
    } catch (_e) {
      return null;
    }
  }

  function loadObj(key) {
    try {
      const raw = localStorage.getItem(String(key || ''));
      const j = safeJsonParse(raw);
      return (j && typeof j === 'object') ? j : null;
    } catch (_e) {
      return null;
    }
  }

  function saveObj(key, obj) {
    try {
      localStorage.setItem(String(key || ''), JSON.stringify(obj));
    } catch (_e) {
      // no-op
    }
  }

  function clearPendingOnNewProof(reportId) {
    const rid = String(reportId || '').trim();
    if (!rid) return;
    const pending = loadObj(PENDING_ACTION_KEY);
    if (!pending || typeof pending !== 'object') return;
    try {
      localStorage.removeItem(PENDING_ACTION_KEY);
    } catch (_e) {}

    // Update last action with resolved report id (belief: action resolves into proof).
    const last = loadObj(LAST_ACTION_KEY);
    if (last && typeof last === 'object') {
      const next = {
        action: String(last.action || ''),
        label: String(last.label || ''),
        tick: intOr0(last.tick),
        resolved_report_id: rid,
      };
      saveObj(LAST_ACTION_KEY, next);
    }
  }

  function loadHistory() {
    try {
      const raw = localStorage.getItem(HISTORY_KEY);
      const j = safeJsonParse(raw);
      if (!Array.isArray(j)) return [];
      // Normalize to list of {id:string, outcome:string}
      const out = [];
      for (const it of j) {
        if (!it || typeof it !== 'object') continue;
        const id = String(it.id || '').trim();
        const outcome = String(it.outcome || '').trim();
        if (!id) continue;
        out.push({ id: id, outcome: outcome });
      }
      return out;
    } catch (_e) {
      return [];
    }
  }

  function saveHistory(items) {
    try {
      const safe = Array.isArray(items) ? items : [];
      localStorage.setItem(HISTORY_KEY, JSON.stringify(safe));
    } catch (_e) {
      // no-op
    }
  }

  function loadCache() {
    try {
      const raw = localStorage.getItem(CACHE_KEY);
      const j = safeJsonParse(raw);
      if (!j || typeof j !== 'object') return {};
      // Normalize to dict report_id -> { tick:int, meta_text:str, reward_headline:str, reward_details:str, highlights:str }
      const out = {};
      for (const k of Object.keys(j).sort()) {
        const rk = String(k || '').trim();
        if (!rk) continue;
        const it = j[k];
        if (!it || typeof it !== 'object') continue;
        out[rk] = {
          tick: intOr0(it.tick),
          meta_text: String(it.meta_text || '').trim(),
          reward_headline: String(it.reward_headline || '').trim(),
          reward_details: String(it.reward_details || '').trim(),
          highlights: String(it.highlights || '').trim(),
        };
      }
      return out;
    } catch (_e) {
      return {};
    }
  }

  function saveCache(cache) {
    try {
      const src = (cache && typeof cache === 'object') ? cache : {};
      // Keep at most 5 entries, deterministically by tick desc, then report_id.
      const rows = [];
      for (const k of Object.keys(src).sort()) {
        const it = src[k];
        if (!it || typeof it !== 'object') continue;
        rows.push({
          id: String(k),
          tick: intOr0(it.tick),
          meta_text: String(it.meta_text || ''),
          reward_headline: String(it.reward_headline || ''),
          reward_details: String(it.reward_details || ''),
          highlights: String(it.highlights || ''),
        });
      }
      rows.sort((a, b) => {
        const dt = intOr0(b.tick) - intOr0(a.tick);
        if (dt !== 0) return dt;
        return String(a.id).localeCompare(String(b.id));
      });
      const keep = rows.slice(0, 5);
      const out = {};
      // store in sorted key order for stable serialization
      for (const row of keep.sort((a, b) => String(a.id).localeCompare(String(b.id)))) {
        out[row.id] = {
          tick: intOr0(row.tick),
          meta_text: String(row.meta_text || ''),
          reward_headline: String(row.reward_headline || ''),
          reward_details: String(row.reward_details || ''),
          highlights: String(row.highlights || ''),
        };
      }
      localStorage.setItem(CACHE_KEY, JSON.stringify(out));
    } catch (_e) {
      // no-op
    }
  }

  function outcomeFromMeta(meta) {
    if (!meta || typeof meta !== 'object') return '?';
    if (meta.attacker_win === true || meta.win === true) return 'W';
    if (meta.attacker_win === false || meta.win === false) return 'L';
    return '?';
  }

  function updateHistory(existing, reportId, outcome) {
    const out = [];
    const rid = String(reportId || '').trim();
    const oc = String(outcome || '?').trim();
    if (!rid) return existing || [];

    // Keep newest first, unique by id.
    out.push({ id: rid, outcome: oc });
    const seen = new Set([rid]);

    const src = Array.isArray(existing) ? existing : [];
    for (const it of src) {
      if (!it || typeof it !== 'object') continue;
      const id = String(it.id || '').trim();
      if (!id) continue;
      if (seen.has(id)) continue;
      seen.add(id);
      out.push({ id: id, outcome: String(it.outcome || '?').trim() });
      if (out.length >= 3) break;
    }
    return out;
  }

  function momentumHint(history) {
    const h = Array.isArray(history) ? history : [];
    let w = 0;
    let l = 0;
    for (const it of h) {
      if (!it || typeof it !== 'object') continue;
      const o = String(it.outcome || '?');
      if (o === 'W') w += 1;
      else if (o === 'L') l += 1;
    }
    if (w >= 2) return 'Hot';
    if (l >= 2) return 'Caution';
    return 'Steady';
  }

  function shortHash(h) {
    const s = String(h || '').trim();
    if (s.length <= 12) return s;
    return s.slice(0, 6) + '…' + s.slice(-6);
  }

  function renderLoopMeta(loopEl, reportId, cachedTag) {
    if (!loopEl) return;
    const last = loadObj(LAST_ACTION_KEY);
    const pending = loadObj(PENDING_ACTION_KEY);
    const lastLabel = last && (last.label || last.action) ? String(last.label || last.action) : '';
    const lastTick = intOr0(last && last.tick ? last.tick : 0);
    const resolved = last && last.resolved_report_id ? String(last.resolved_report_id) : '';
    const pendAct = pending && pending.action ? String(pending.action) : '';
    const pendTick = intOr0(pending && pending.tick ? pending.tick : 0);

    const parts = [];
    if (lastLabel) parts.push('Last action: ' + lastLabel + ' @ tick ' + String(lastTick));
    if (pendAct) parts.push('PENDING @ tick ' + String(pendTick));
    if (!pendAct && resolved && String(reportId || '') === resolved) parts.push('RESOLVED');
    if (cachedTag) parts.push(String(cachedTag));
    loopEl.textContent = parts.join(' · ');
  }

  function extractFirstReportMeta(payload) {
    const data = (payload && (payload.data || payload)) || {};
    const items = data.reports || data.items || data.list || [];
    if (!Array.isArray(items) || items.length === 0) return null;
    const r0 = items[0];
    if (!r0 || typeof r0 !== 'object') return null;
    return r0;
  }

  function extractReportId(meta) {
    if (!meta || typeof meta !== 'object') return '';
    const id = meta.report_id || meta.id || meta.battle_id || meta.battleId || '';
    return String(id || '');
  }

  function buildLabel(meta) {
    if (!meta || typeof meta !== 'object') return 'Last report';
    const kind = String(meta.kind || meta.type || meta.report_type || '').trim();
    const tier = String(meta.dungeon_tier || meta.tier || '').trim();
    const room = String(meta.dungeon_room || '').trim();
    const win = (meta.attacker_win === true || meta.win === true) ? 'WIN' : ((meta.attacker_win === false || meta.win === false) ? 'LOSS' : '');
    const parts = [];
    if (kind) parts.push(kind.toUpperCase());
    if (tier) parts.push('T' + tier);
    if (room) parts.push('R' + room);
    if (win) parts.push(win);
    return parts.length ? parts.join(' · ') : 'Last report';
  }

  function fmtSigned(n) {
    const v = intOr0(n);
    return (v >= 0 ? ('+' + String(v)) : String(v));
  }

  function intOr0(x) {
    try {
      if (x === null || x === undefined) return 0;
      const v = Number(x);
      if (!Number.isFinite(v)) return 0;
      return Math.trunc(v);
    } catch (_e) {
      return 0;
    }
  }

  function normalizeDeltaDict(d) {
    if (!d || typeof d !== 'object') return {};
    const out = {};
    for (const k of Object.keys(d)) {
      const kk = String(k);
      out[kk] = intOr0(d[k]);
    }
    return out;
  }

  function compactDelta(d, maxItems) {
    const items = [];
    for (const k of Object.keys(d).sort()) {
      const v = intOr0(d[k]);
      if (v === 0) continue;
      items.push({ k: k, v: v });
    }
    if (items.length === 0) return '';
    const head = items.slice(0, Math.max(1, intOr0(maxItems) || 4));
    const parts = head.map(it => (it.k + ' ' + fmtSigned(it.v)));
    const more = items.length - head.length;
    return parts.join(' · ') + (more > 0 ? (' · +' + String(more) + ' more') : '');
  }

  function extractRewardSummary(fullReport) {
    // Try best-effort extraction across known report shapes.
    if (!fullReport || typeof fullReport !== 'object') return null;

    // Loot is the most consistent for battle reports.
    const loot = normalizeDeltaDict(fullReport.loot || (fullReport.summary && fullReport.summary.loot) || {});
    const lootText = compactDelta(loot, 4);
    const lootTotal = Object.keys(loot).reduce((a, k) => a + Math.max(0, intOr0(loot[k])), 0);

    // Losses might be present.
    const lossesAtk = normalizeDeltaDict((fullReport.losses && fullReport.losses.attacker) || (fullReport.summary && fullReport.summary.losses && fullReport.summary.losses.attacker) || {});
    const lossesDef = normalizeDeltaDict((fullReport.losses && fullReport.losses.defender) || (fullReport.summary && fullReport.summary.losses && fullReport.summary.losses.defender) || {});
    const atkLossTotal = Object.keys(lossesAtk).reduce((a, k) => a + Math.max(0, intOr0(lossesAtk[k])), 0);
    const defLossTotal = Object.keys(lossesDef).reduce((a, k) => a + Math.max(0, intOr0(lossesDef[k])), 0);

    // Some report types may have reward block.
    const reward = (fullReport.reward && typeof fullReport.reward === 'object') ? fullReport.reward : null;
    const rewardDelta = reward ? normalizeDeltaDict(reward.delta || reward.gain || reward.resources || {}) : {};
    const rewardText = compactDelta(rewardDelta, 4);

    const parts = [];
    if (lootTotal > 0 && lootText) parts.push('Loot: ' + lootText);
    if (rewardText) parts.push('Reward: ' + rewardText);
    if (atkLossTotal > 0) parts.push('Losses (you): ' + String(atkLossTotal));
    if (defLossTotal > 0) parts.push('Losses (enemy): ' + String(defLossTotal));

    if (parts.length === 0) return null;
    return {
      headline: (lootTotal > 0) ? ('Loot +' + String(lootTotal)) : 'Outcome',
      details: parts.join('  |  '),
    };
  }

  function extractHighlights(fullReport) {
    if (!fullReport || typeof fullReport !== 'object') return '';
    const loot = normalizeDeltaDict(fullReport.loot || (fullReport.summary && fullReport.summary.loot) || {});
    const reward = (fullReport.reward && typeof fullReport.reward === 'object') ? fullReport.reward : null;
    const rewardDelta = reward ? normalizeDeltaDict(reward.delta || reward.gain || reward.resources || {}) : {};

    // Merge positive deltas (loot + reward), deterministic.
    const merged = {};
    for (const k of Object.keys(loot)) merged[String(k)] = intOr0(loot[k]);
    for (const k of Object.keys(rewardDelta)) merged[String(k)] = intOr0(rewardDelta[k]) + intOr0(merged[String(k)]);

    const interesting = [];
    let maxPos = 0;
    for (const k of Object.keys(merged).sort()) {
      const kk = String(k).toLowerCase();
      const v = Math.max(0, intOr0(merged[k]));
      if (v <= 0) continue;
      if (v > maxPos) maxPos = v;
      const isRare = (
        kk.includes('shard') ||
        kk.includes('key') ||
        kk.includes('premium') ||
        kk.includes('token') ||
        kk.includes('gem')
      );
      if (isRare) interesting.push({ k: k, v: v });
    }

    const parts = [];
    for (const it of interesting) {
      parts.push(String(it.k) + ' +' + String(it.v));
    }
    // "Amazing abundance" without noise: one extra tag when a single item is a big spike.
    if (maxPos >= 500 && parts.length < 4) parts.push('Bulk spike');
    if (parts.length === 0) return '';
    return 'Highlights: ' + parts.slice(0, 4).join(' · ');
  }

  async function fetchFullReport(reportId, playerId) {
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const base = '/api/game/reports/' + encodeURIComponent(String(reportId || ''));
    const url = hasInit ? base : (base + '?player_id=' + encodeURIComponent(String(playerId || '')));
    if (typeof apiGet !== 'function') return { status: 0, data: null };
    return await apiGet(url);
  }


  function recommend(meta) {
    // Balance: 1 recommended action + 1 safe fallback.
    const kind = String((meta && (meta.kind || meta.type || meta.report_type)) || '').toLowerCase();
    const win = (meta && (meta.attacker_win === true || meta.win === true));
    const loss = (meta && (meta.attacker_win === false || meta.win === false));
    if (win) {
      if (kind.includes('dungeon')) return { primary: { label: 'Dungeon again', action: 'dungeon:raid:safe' }, secondary: { label: 'Scan', action: 'map:scan:8' } };
      if (kind.includes('npc') || kind.includes('raid') || kind.includes('battle')) return { primary: { label: 'Raid again', action: 'map:attack:npc:safe' }, secondary: { label: 'Scan', action: 'map:scan:8' } };
    }
    if (loss) {
      return { primary: { label: 'Scan', action: 'map:scan:8' }, secondary: { label: 'Markers', action: 'ui:tab:map' } };
    }
    return { primary: { label: 'Markers', action: 'ui:tab:map' }, secondary: { label: 'Reports', action: 'ui:tab:reports' } };
  }

  async function fetchRecentOne(playerId) {
    const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
    const base = '/api/game/reports/recent?limit=1';
    const url = hasInit ? base : (base + '&player_id=' + encodeURIComponent(String(playerId || '')));
    if (typeof apiGet !== 'function') return { status: 0, data: null };
    return await apiGet(url);
  }

  function tickFromStatus(status) {
    if (!status || typeof status !== 'object') return 0;
    // Best-effort extraction across known status envelopes.
    return intOr0(
      status.tick ||
      status.world_tick ||
      status.worldTick ||
      (status.world && status.world.tick) ||
      (status.world && status.worldTick) ||
      0
    );
  }

  async function refresh(status) {
    const card = $('proofStripCard');
    const metaEl = $('proofStripMeta');
    const loopEl = $('proofStripLoopMeta');
    const replayMetaEl = $('proofStripReplayMeta');
    const nextMetaEl = $('proofStripNextMeta');
    const nextBtnsEl = $('proofStripNextBtns');
    const momMetaEl = $('proofStripMomentumMeta');
    const momBodyEl = $('proofStripMomentumBody');
    const rewardMetaEl = $('proofStripRewardMeta');
    const highlightsEl = $('proofStripHighlights');
    const rewardBodyEl = $('proofStripRewardBody');
    const bodyEl = $('proofStripBody');
    if (!card || !metaEl || !bodyEl) return;

    const refreshBtn = $('proofStripRefresh');
    if (refreshBtn && !refreshBtn.__wired) {
      refreshBtn.__wired = true;
      refreshBtn.onclick = function () {
        if (typeof window.refreshAll === 'function') {
          window.refreshAll();
        } else {
          refresh(status);
        }
      };
    }

    const mode = (typeof uiGetMode === 'function') ? uiGetMode() : 'play';
    if (mode !== 'play') {
      setVisible(card, false);
      return;
    }

    const cache = loadCache();

    const pid = (typeof uiGetPlayerId === 'function') ? uiGetPlayerId() : (typeof playerId === 'function' ? playerId() : '');
    const r = await fetchRecentOne(pid);
    if (!(r && r.status === 200 && r.data)) {
      // Offline/budget fallback: show last cached proof if available.
      let lastId = '';
      try { lastId = String(localStorage.getItem('aurion.ui.last_report_id.v1') || '').trim(); } catch (_e) { lastId = ''; }
      const cached = lastId ? cache[lastId] : null;
      if (cached && typeof cached === 'object') {
        metaEl.textContent = (cached.meta_text ? (cached.meta_text + ' · Cached') : 'Cached proof');
        renderLoopMeta(loopEl, lastId, 'CACHED');

        // v191: Replay readiness badge (hotkey: R) uses stored replay-ready state.
        if (replayMetaEl) {
          let rr = null;
          try { rr = safeJsonParse(localStorage.getItem('aurion.ui.last_replay_ready.v1') || ''); } catch (_e) { rr = null; }
          if (rr && String(rr.report_id || '') === String(lastId) && String(rr.replay_ref || '') !== '') {
            replayMetaEl.textContent = 'Replay: READY (press R)';
          } else {
            replayMetaEl.textContent = '';
          }
        }
        if (rewardMetaEl) rewardMetaEl.textContent = cached.reward_headline || 'Outcome';
        if (highlightsEl) highlightsEl.textContent = cached.highlights || '';
        if (rewardBodyEl) rewardBodyEl.textContent = cached.reward_details || '';
        bodyEl.innerHTML = '';
        function mkBtn(text, onclick) {
          const b = document.createElement('button');
          b.className = 'btn';
          b.textContent = text;
          b.style.padding = '7px 10px';
          b.onclick = onclick;
          return b;
        }
        const openBtn = mkBtn('Open', function () {
          if (typeof window.__ui_reports_openReport === 'function') {
            window.__ui_reports_openReport(String(lastId));
          } else {
            if (typeof uiSetTab === 'function') uiSetTab('reports');
          }
        });
        const listBtn = mkBtn('Reports', function () {
          if (typeof uiSetTab === 'function') uiSetTab('reports');
        });
        bodyEl.appendChild(openBtn);
        bodyEl.appendChild(listBtn);
        setVisible(card, true);
        return;
      }
      setVisible(card, false);
      return;
    }

    const meta = extractFirstReportMeta(r);
    const reportId = extractReportId(meta);
    if (!reportId) {
      setVisible(card, false);
      return;
    }

    const label = buildLabel(meta);
    const h = shortHash(meta.truth_hash || meta.truthHash || meta.hash || '');
    const metaText = label + (h ? (' · ' + h) : '');
    metaEl.textContent = metaText;
    renderLoopMeta(loopEl, reportId, '');

    // v188: momentum (last 3 outcomes) is UI-only, deterministic, and uses localStorage.
    const hist0 = loadHistory();
    const hist1 = updateHistory(hist0, reportId, outcomeFromMeta(meta));
    saveHistory(hist1);
    if (momMetaEl) {
      const hint = momentumHint(hist1);
      momMetaEl.textContent = 'Last 3: ' + hist1.map(x => String(x.outcome || '?')).join(' ') + ' · ' + hint;
    }
    if (momBodyEl) {
      // Keep it calm: show ids only in abbreviated form.
      const ids = hist1.map(x => String(x.id || '')).filter(s => s).map(s => (s.length <= 8 ? s : (s.slice(0, 4) + '…' + s.slice(-2))));
      momBodyEl.textContent = ids.length ? ('IDs: ' + ids.join(' · ')) : '';
    }

    if (nextMetaEl) nextMetaEl.textContent = '—';
    if (nextBtnsEl) nextBtnsEl.innerHTML = '';

    if (momMetaEl && momMetaEl.textContent === '') momMetaEl.textContent = '—';
    if (momBodyEl && momBodyEl.textContent === '') momBodyEl.textContent = '';

    if (replayMetaEl) replayMetaEl.textContent = '';

    if (rewardMetaEl) rewardMetaEl.textContent = '—';
    if (highlightsEl) highlightsEl.textContent = '';
    if (rewardBodyEl) rewardBodyEl.textContent = '';
    if (replayMetaEl) replayMetaEl.textContent = '';

    bodyEl.innerHTML = '';

    function mkBtn(text, onclick) {
      const b = document.createElement('button');
      b.className = 'btn';
      b.textContent = text;
      b.style.padding = '7px 10px';
      b.onclick = onclick;
      return b;
    }

    const openBtn = mkBtn('Open', function () {
      if (typeof window.__ui_reports_openReport === 'function') {
        window.__ui_reports_openReport(String(reportId));
      } else {
        if (typeof uiSetTab === 'function') uiSetTab('reports');
      }
    });

    const replayBtn = mkBtn('Replay', function () {
      // ui_reports_openReport opens replay first if available.
      if (typeof window.__ui_reports_openReport === 'function') {
        window.__ui_reports_openReport(String(reportId));
      } else {
        if (typeof uiSetTab === 'function') uiSetTab('reports');
      }
    });

    const listBtn = mkBtn('Reports', function () {
      if (typeof uiSetTab === 'function') uiSetTab('reports');
    });

    bodyEl.appendChild(openBtn);
    bodyEl.appendChild(replayBtn);
    bodyEl.appendChild(listBtn);

    // Next step recommendation (UI-only).
    if (nextMetaEl && nextBtnsEl) {
      const rec = recommend(meta || {});
      nextBtnsEl.innerHTML = '';
      nextMetaEl.textContent = rec.primary.label + ' · ' + rec.primary.action;

      function runAction(act) {
        if (String(act || '').startsWith('ui:tab:')) {
          const tab = String(act).split(':').pop();
          if (typeof uiSetTab === 'function') uiSetTab(tab);
          return;
        }
        if (typeof window.__ui_map_executeCtaAction === 'function') {
          window.__ui_map_executeCtaAction(String(act));
          return;
        }
        // Fallback: show map (player can act manually).
        if (typeof uiSetTab === 'function') uiSetTab('map');
      }

      const b1 = mkBtn(rec.primary.label, function () { runAction(rec.primary.action); });
      const b2 = mkBtn(rec.secondary.label, function () { runAction(rec.secondary.action); });
      nextBtnsEl.appendChild(b1);
      nextBtnsEl.appendChild(b2);
    }

    // Tiny reward summary (UI-only): read full report by id.
    if (rewardMetaEl && rewardBodyEl) {
      try {
        const fr = await fetchFullReport(reportId, pid);
        if (fr && fr.status === 200 && fr.data && fr.data.exists !== false) {
          // v191: replay readiness + hotkey bridge (UI-only).
          // If replay ref exists, store a small stable hint so a hotkey can open it.
          // Belief key: aurion.ui.last_replay_ready.v1
          try {
            const report0 = fr.data.report || fr.data;
            const replayRef = report0.replay_ref || (report0.battle_replay && report0.battle_replay.replay_ref) || '';
            if (replayRef) {
              const payload = { report_id: String(reportId), replay_ref: String(replayRef) };
              localStorage.setItem('aurion.ui.last_replay_ready.v1', JSON.stringify(payload));
              if (replayMetaEl) replayMetaEl.textContent = 'Replay ready: press R';
            } else {
              if (replayMetaEl) replayMetaEl.textContent = '';
            }
          } catch (_e) {
            if (replayMetaEl) replayMetaEl.textContent = '';
          }

          const sum = extractRewardSummary(fr.data);
          const hi = extractHighlights(fr.data);
          if (sum) {
            rewardMetaEl.textContent = sum.headline;
            rewardBodyEl.textContent = sum.details;
          } else {
            rewardMetaEl.textContent = 'Outcome';
            rewardBodyEl.textContent = '(no summary available)';
          }
          if (highlightsEl) highlightsEl.textContent = hi;

          // v189: cache derived summary for offline/proof continuity (no wall-clock time).
          const t = tickFromStatus(status);
          const nextCache = loadCache();
          nextCache[String(reportId)] = {
            tick: intOr0(t),
            meta_text: String(metaText || ''),
            reward_headline: String(sum ? sum.headline : 'Outcome'),
            reward_details: String(sum ? sum.details : '(no summary available)'),
            highlights: String(hi || ''),
          };
          saveCache(nextCache);
        }
      } catch (_e) {
        rewardMetaEl.textContent = 'Outcome';
        rewardBodyEl.textContent = '(failed to load report details)';
      }
    }

    setVisible(card, true);

    // v190: loop glue — any new proof resolves pending action (UI-only belief layer).
    clearPendingOnNewProof(reportId);
    renderLoopMeta(loopEl, reportId, '');

    try {
      localStorage.setItem('aurion.ui.last_report_id.v1', String(reportId));
    } catch (e) {}
  }

  window.__ui_proof_strip_refresh = refresh;
})();
