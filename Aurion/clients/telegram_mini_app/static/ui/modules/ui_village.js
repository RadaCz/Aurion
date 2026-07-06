// UI Village Module: renderVillageHome + village handlers
// Extracted from ui_core_impl.js for modularity (B4)

// KROK 7: Village home render function - full implementation
window.__ui_village_renderVillageHome = function renderVillageHome(r) {
  const out = window.__AURION_$("homeOut");
  const vbox = window.__AURION_$('villagerBox');
  const vstat = window.__AURION_$('villagerStatus');
  const fbox = window.__AURION_$('fieldsBox');
  const fout = window.__AURION_$('fieldsOut');
  const rfbox = window.__AURION_$('resourceFieldsBox');
  const rfout = window.__AURION_$('resourceFieldsOut');

  const qbox = window.__AURION_$("homeQueues");
  const lbox = window.__AURION_$("homeLastReport");
  const ebox = window.__AURION_$("homeEvents");
  if (!out || !qbox || !lbox) return;

  if (!(r && r.status === 200 && r.data)) {
    out.innerHTML = `<b>Status error</b><br/><pre>${escapeHtml(JSON.stringify(r, null, 2))}</pre>`;
    qbox.innerHTML = "";
    lbox.innerHTML = "";
    return;
  }

  const d = r.data;
  window.__lastStatus = d;
  // B2: Declare v early to avoid "used before declaration" bug
  const v = d.village || {};
  try { if (typeof window.__ui_village_renderVillageScene === 'function') window.__ui_village_renderVillageScene(d); } catch(e) {}
  try { if (typeof window.__ui_village_renderBuildBoard === 'function') window.__ui_village_renderBuildBoard(d); } catch(e) {}
  try { if (typeof window.__ui_village_renderWhatNow === 'function') window.__ui_village_renderWhatNow(d); } catch(e) {}
  
  // UI Game Mode: hide advanced panels based on quest progress (not just village)
  try {
    const hv = hasVillageFromStatus(d);
    // Quest 1 = village creation, Quest 2 = first attack, Quest 3 = leaderboard
    const q1Done = hasQuestCompleted(d, "qB4_found_village");
    const q2Done = hasQuestCompleted(d, "qB5_first_attack");
    const q3Done = hasQuestCompleted(d, "qB6_season_ready");
    
    // Unlock advanced panels only after Quest 2 (first attack done)
    const unlockAdvanced = hv && q2Done;
    setAdvancedPanelsVisible(unlockAdvanced);
    
    // Lock Dungeons/Expeditions/Hero behind quests and requirements
    try {
      const dungeonBox = window.__AURION_$("dungeonBox");
      const expeditionBox = window.__AURION_$("expeditionBox");
      const heroWrap = window.__AURION_$("heroWrap");
      
      // KROK 47: Dungeons: require barracks lvl 1 + militia >= 10 (with explanation)
      const barracksLvl = Number((v.buildings && v.buildings.barracks) || 0);
      const militiaCount = Number((d.troops && d.troops.militia) || 0);
      const dungeonsUnlocked = hv && barracksLvl >= 1 && militiaCount >= 10;
      
      if (dungeonBox) {
        if (dungeonsUnlocked) {
          dungeonBox.style.display = "";
          const lockMsg = window.__AURION_$("dungeonLockMsg");
          if (lockMsg) lockMsg.style.display = "none";
          const dungeonContent = window.__AURION_$("dungeonContent");
          if (dungeonContent) dungeonContent.style.display = "";
        } else {
          // KROK 47: Show locked explanation instead of hiding
          dungeonBox.style.display = "";
          let lockReason = "";
          if (!hv) lockReason = "Create a village first";
          else if (barracksLvl < 1) lockReason = `Build barracks level 1 (current: ${barracksLvl})`;
          else if (militiaCount < 10) lockReason = `Train at least 10 militia (current: ${militiaCount})`;
          else lockReason = "Requirements not met";
          
          const lockMsg = window.__AURION_$("dungeonLockMsg");
          if (lockMsg) {
            lockMsg.style.display = "";
            lockMsg.innerHTML = `<div style="padding:8px; border:1px solid #a33; border-radius:6px; background:rgba(255,100,100,0.1); color:#faa; font-size:12px;"><b>Locked:</b> ${escapeHtml(lockReason)}</div>`;
          }
          // Hide dungeon content but show lock message
          const dungeonContent = window.__AURION_$("dungeonContent");
          if (dungeonContent) dungeonContent.style.display = "none";
        }
      }
      
      // KROK 47: Expeditions: require hero exists + scout >= 1 (with explanation)
      const scoutCount = Number((d.troops && d.troops.scout) || 0);
      const hasHero = !!(d.hero && d.hero.hero_id);
      // Expeditions are launched from Scout Hut (not the dungeon POI).
      const scoutHutLvl = Number((v.buildings && v.buildings.scout_hut) || 0);
      const expeditionsUnlocked = hv && hasHero && scoutHutLvl >= 1 && scoutCount >= 1;
      
      if (expeditionBox) {
        if (expeditionsUnlocked) {
          expeditionBox.style.display = "";
          const expLockMsg = window.__AURION_$("expeditionLockMsg");
          if (expLockMsg) expLockMsg.style.display = "none";
          const expContent = window.__AURION_$("expeditionContent");
          if (expContent) expContent.style.display = "";
        } else {
          // KROK 47: Show locked explanation
          expeditionBox.style.display = "";
          let lockReason = "";
          if (!hv) lockReason = "Create a village first";
          else if (!hasHero) lockReason = "Get a hero first (complete Quest 1)";
          else if (scoutHutLvl < 1) lockReason = `Build scout_hut level 1 (current: ${scoutHutLvl})`;
          else if (scoutCount < 1) lockReason = `Train at least 1 scout (current: ${scoutCount})`;
          else lockReason = "Requirements not met";
          
          const expLockMsg = window.__AURION_$("expeditionLockMsg");
          if (expLockMsg) {
            expLockMsg.style.display = "";
            expLockMsg.innerHTML = `<div style="padding:8px; border:1px solid #a33; border-radius:6px; background:rgba(255,100,100,0.1); color:#faa; font-size:12px;"><b>Locked:</b> ${escapeHtml(lockReason)}</div>`;
          }
          const expContent = window.__AURION_$("expeditionContent");
          if (expContent) expContent.style.display = "none";
        }
      }
      
      // KROK 47: Hero: unlock after Quest 1 (village created) (with explanation)
      if (heroWrap) {
        if (hv && q1Done) {
          heroWrap.style.display = "";
          const heroLockMsg = window.__AURION_$("heroLockMsg");
          if (heroLockMsg) heroLockMsg.style.display = "none";
          const heroContent = window.__AURION_$("heroContent");
          if (heroContent) heroContent.style.display = "";
        } else {
          // KROK 47: Show locked explanation
          heroWrap.style.display = "";
          let lockReason = "";
          if (!hv) lockReason = "Create a village first";
          else if (!q1Done) lockReason = "Complete Quest 1: Create your village";
          else lockReason = "Requirements not met";
          
          const heroLockMsg = window.__AURION_$("heroLockMsg");
          if (heroLockMsg) {
            heroLockMsg.style.display = "";
            heroLockMsg.innerHTML = `<div style="padding:8px; border:1px solid #a33; border-radius:6px; background:rgba(255,100,100,0.1); color:#faa; font-size:12px;"><b>Locked:</b> ${escapeHtml(lockReason)}</div>`;
          }
          const heroContent = window.__AURION_$("heroContent");
          if (heroContent) heroContent.style.display = "none";
        }
      }
    } catch(e) {
      // B2: Visible error signal instead of silent catch
      betaToast("UI error: village gate failed");
    }
    
    if (!hv) {
      try { travianTab("village"); } catch(e) {}
    }
  } catch(e) {
    // B2: Visible error signal instead of silent catch
    betaToast("UI error: village gate failed");
  }
  try { applyNoVillageGating(d); } catch(e) {}
  try { applyVerticalSliceGating(d); } catch(e) {}
  try { updateTravianTopbar(); } catch(e) {}
  try { updateTravianTopFromStatus(d); } catch(e) {}
  const w = d.world || {};
  const tick = Number(w.tick ?? 0);
  const seed = w.seed;
  const frozen = !!w.frozen;

  // Spell Lab (Alchemy) - render from status.magic + hero.inventory_counts
  try { if (typeof window.__ui_village_renderSpellLab === 'function') window.__ui_village_renderSpellLab(d); } catch(e) {}
  try { if (typeof window.__ui_village_renderArmory === 'function') window.__ui_village_renderArmory(d); } catch(e) {}

  // P50.7: Fields window around the village (3x3) for classic strategy feeling.
  try {
    if (fbox && fout) {
      // Effective harvest hint from villager allocation (percent). This is UI-only; SSOT production is in v.production.
      const vv = (v && v.villagers && typeof v.villagers === 'object') ? v.villagers : null;
      let ap = { wood: 25, clay: 25, iron: 25, food: 25 };
      if (vv && vv.alloc_milli && typeof vv.alloc_milli === 'object') {
        ap = {
          wood: Math.max(0, Math.min(100, Math.floor(Number(vv.alloc_milli.wood || 0) / 10))),
          clay: Math.max(0, Math.min(100, Math.floor(Number(vv.alloc_milli.clay || 0) / 10))),
          iron: Math.max(0, Math.min(100, Math.floor(Number(vv.alloc_milli.iron || 0) / 10))),
          food: Math.max(0, Math.min(100, Math.floor(Number(vv.alloc_milli.food || 0) / 10))),
        };
      }
      const fw = v.fields;
      if (fw && fw.schema === 'fields_window_v1' && Array.isArray(fw.tiles)) {
        fbox.style.display = 'block';
        const tiles = fw.tiles;
        let html = '<div class="small" style="opacity:.9; margin-bottom:6px;">Alloc: W '+ap.wood+'% / C '+ap.clay+'% / I '+ap.iron+'% / F '+ap.food+'%</div>';
        html += '<table class="small" style="width:100%; border-collapse:collapse;">';
        for (let ry = 0; ry < tiles.length; ry++) {
          const row = tiles[ry] || [];
          html += '<tr>';
          for (let rx = 0; rx < row.length; rx++) {
            const t = row[rx] || {};
            const r = t.resources || {};
            const terr = String(t.terrain_type || '').slice(0, 3);
            const wood = Number(r.wood || 0);
            const clay = Number(r.clay || 0);
            const iron = Number(r.iron || 0);
            const food = Number(r.crop || 0);
            const ew = Math.floor((wood * ap.wood) / 100);
            const ec = Math.floor((clay * ap.clay) / 100);
            const ei = Math.floor((iron * ap.iron) / 100);
            const ef = Math.floor((food * ap.food) / 100);
            html += '<td style="border:1px solid #444; padding:4px; vertical-align:top;">';
            html += `<div style="font-weight:700;">${escapeHtml(terr)}</div>`;
            html += `<div>Base: W ${wood} / C ${clay}</div>`;
            html += `<div>Base: I ${iron} / F ${food}</div>`;
            html += `<div style="opacity:.9; margin-top:4px;">Eff: W ${ew} / C ${ec}</div>`;
            html += `<div style="opacity:.9;">Eff: I ${ei} / F ${ef}</div>`;
            html += '</td>';
          }
          html += '</tr>';
        }
        html += '</table>';
        fout.innerHTML = html;
      } else {
        fbox.style.display = 'none';
      }
    }
  } catch(e) {
    try { if (fbox) fbox.style.display = 'none'; } catch(e2) {}
  }
  // P48.1: season freeze banner (player must understand why the world stopped)
  try {
    const banner = window.__AURION_$("seasonBanner");
    const btxt = window.__AURION_$("seasonBannerText");
    const sum = window.__AURION_$("seasonSummaryOut");
    if (banner && btxt) {
      if (frozen) {
        banner.style.display = "block";
        const fr = w.freeze_reason || "season_end";
        const ft = (w.freeze_tick != null) ? String(w.freeze_tick) : String(tick);
        btxt.textContent = `Season ended at tick ${ft} (${fr}).`;
        if (sum) sum.style.display = "none";
      } else {
        banner.style.display = "none";
      }
    }
  } catch(e) {}
  const proof = w.proof_hash || w.last_proof_hash || "";
  const tickSec = Number(w.tick_interval_seconds || 0);

  const res = v.resources || {};
  const caps = v.caps || {};
  const prod = v.production || {};
  const troops = d.troops || {};

  const buildings = (v && v.buildings && typeof v.buildings === 'object') ? v.buildings : {};

  // Villagers (workers) UI: slider allocation end-to-end to VILLAGER_ALLOCATE command.
  try {
    if (vbox && vstat) {
      const vcfg = (d && d.villagers_cfg && typeof d.villagers_cfg === 'object') ? d.villagers_cfg : { enabled: false };
      const vv = (v && v.villagers && typeof v.villagers === 'object') ? v.villagers : null;
      if (vv && vcfg.enabled) {
        vbox.style.display = '';
        const total = Number(vv.total || 0);
        const prog = Number(vv.progress_milli || 0);
        const am = (vv.alloc_milli && typeof vv.alloc_milli === 'object') ? vv.alloc_milli : {};
        const w0 = Math.max(0, Math.min(100, Math.floor(Number(am.wood || 0) / 10)));
        const c0 = Math.max(0, Math.min(100, Math.floor(Number(am.clay || 0) / 10)));
        const i0 = Math.max(0, Math.min(100, Math.floor(Number(am.iron || 0) / 10)));
        const f0 = Math.max(0, Math.min(100, Math.floor(Number(am.food || 0) / 10)));
        vstat.textContent = `total=${total} progress=${prog} alloc=${w0}/${c0}/${i0}/${f0}`;

        const elW = window.__AURION_$('villAllocWood');
        const elC = window.__AURION_$('villAllocClay');
        const elI = window.__AURION_$('villAllocIron');
        const elF = window.__AURION_$('villAllocFood');
        const vW = window.__AURION_$('villAllocWoodV');
        const vC = window.__AURION_$('villAllocClayV');
        const vI = window.__AURION_$('villAllocIronV');
        const vF = window.__AURION_$('villAllocFoodV');
        const elSum = window.__AURION_$('villAllocSum');
        const elAuto = window.__AURION_$('villAllocAuto');

        const setVals = (w, c, i, f) => {
          if (elW) elW.value = String(w);
          if (elC) elC.value = String(c);
          if (elI) elI.value = String(i);
          if (elF) elF.value = String(f);
          if (vW) vW.textContent = `${w}%`;
          if (vC) vC.textContent = `${c}%`;
          if (vI) vI.textContent = `${i}%`;
          if (vF) vF.textContent = `${f}%`;
          const s = Number(w) + Number(c) + Number(i) + Number(f);
          if (elSum) elSum.textContent = `sum=${s}`;
          if (elSum) elSum.style.color = (s === 100) ? '' : '#f88';
        };

        // Initialize slider positions from SSOT when first shown.
        if (elW && elC && elI && elF && !elW.__aurionInit) {
          elW.__aurionInit = true;
          setVals(w0, c0, i0, f0);

          const normalize = (vals) => {
            // Deterministic normalize to sum=100 (floor, remainder to wood).
            const keys = ['wood','clay','iron','food'];
            const vmap = { wood: Number(vals.wood)||0, clay: Number(vals.clay)||0, iron: Number(vals.iron)||0, food: Number(vals.food)||0 };
            let s = 0;
            for (const k of keys) s += Math.max(0, Math.min(100, Math.floor(vmap[k])));
            if (s <= 0) {
              return { wood: 25, clay: 25, iron: 25, food: 25 };
            }
            let out = {
              wood: Math.floor((vmap.wood * 100) / s),
              clay: Math.floor((vmap.clay * 100) / s),
              iron: Math.floor((vmap.iron * 100) / s),
              food: Math.floor((vmap.food * 100) / s),
            };
            const rem = 100 - (out.wood + out.clay + out.iron + out.food);
            out.wood = out.wood + rem;
            return out;
          };

          const rebalanceFrom = (changedKey) => {
            const auto = !!(elAuto && elAuto.checked);
            const cur = {
              wood: Number(elW.value||0),
              clay: Number(elC.value||0),
              iron: Number(elI.value||0),
              food: Number(elF.value||0),
            };
            if (!auto) {
              setVals(cur.wood, cur.clay, cur.iron, cur.food);
              return;
            }
            // Auto-balance: keep changed slider as-is, normalize others deterministically.
            const keep = Math.max(0, Math.min(100, Math.floor(Number(cur[changedKey])||0)));
            const others = ['wood','clay','iron','food'].filter(k => k !== changedKey);
            const rest = 100 - keep;
            const base = { wood: cur.wood, clay: cur.clay, iron: cur.iron, food: cur.food };
            base[changedKey] = keep;
            const ovals = { wood: base.wood, clay: base.clay, iron: base.iron, food: base.food };
            let os = 0;
            for (const k of others) os += Math.max(0, Math.min(100, Math.floor(Number(ovals[k])||0)));
            let out = { wood: 0, clay: 0, iron: 0, food: 0 };
            out[changedKey] = keep;
            if (rest <= 0) {
              for (const k of others) out[k] = 0;
            } else if (os <= 0) {
              // Deterministic equal split.
              const each = Math.floor(rest / 3);
              let rem = rest - (each * 3);
              for (const k of others) {
                out[k] = each;
              }
              // remainder goes to first in stable order: clay, iron, food (if wood is kept) else wood first.
              for (const k of others) {
                if (rem <= 0) break;
                out[k] = out[k] + 1;
                rem -= 1;
              }
            } else {
              for (const k of others) {
                out[k] = Math.floor((Math.max(0, Math.min(100, Math.floor(Number(ovals[k])||0))) * rest) / os);
              }
              let rem = rest - (out[others[0]] + out[others[1]] + out[others[2]]);
              // deterministic remainder to first other key
              out[others[0]] = out[others[0]] + rem;
            }
            // Final safety normalize.
            out = normalize(out);
            setVals(out.wood, out.clay, out.iron, out.food);
          };

          if (elW) elW.oninput = () => rebalanceFrom('wood');
          if (elC) elC.oninput = () => rebalanceFrom('clay');
          if (elI) elI.oninput = () => rebalanceFrom('iron');
          if (elF) elF.oninput = () => rebalanceFrom('food');
          if (elAuto) elAuto.onchange = () => rebalanceFrom('wood');
        } else {
          // Keep visible values in sync with SSOT each refresh, without re-binding handlers.
          if (elW && elC && elI && elF) {
            const curSum = Number(elW.value||0) + Number(elC.value||0) + Number(elI.value||0) + Number(elF.value||0);
            if (curSum !== 100) {
              setVals(w0, c0, i0, f0);
            } else {
              if (vW) vW.textContent = `${Number(elW.value||0)}%`;
              if (vC) vC.textContent = `${Number(elC.value||0)}%`;
              if (vI) vI.textContent = `${Number(elI.value||0)}%`;
              if (vF) vF.textContent = `${Number(elF.value||0)}%`;
              if (elSum) elSum.textContent = `sum=${curSum}`;
            }
          }
        }
      } else {
        // Show the box only if village has villager state; otherwise keep hidden.
        if (vv && !vcfg.enabled) {
          vbox.style.display = '';
          vstat.textContent = 'Villagers system disabled in world_config.json (villagers.enabled=false).';
        } else {
          vbox.style.display = 'none';
        }
      }
    }
  } catch(e) {
    try { if (vbox) vbox.style.display = 'none'; } catch(e2) {}
  }

  // Resource fields (resource production buildings): end-to-end BUILD commands.
  // This is intentionally simple: one hero-led village, 4 production buildings, one build queue.
  try {
    if (rfbox && rfout) {
      const hv = hasVillageFromStatus(d);
      if (!hv) {
        rfbox.style.display = 'none';
      } else {
        rfbox.style.display = '';
        const lvl = (k) => Number((buildings && buildings[k]) || 0);
        const prod0 = (prod && typeof prod === 'object') ? prod : {};

        // Allocation from villager sliders (percent). UI-only; SSOT production is server-side.
        const vv = (v && v.villagers && typeof v.villagers === 'object') ? v.villagers : null;
        let ap = { wood: 25, clay: 25, iron: 25, food: 25 };
        if (vv && vv.alloc_milli && typeof vv.alloc_milli === 'object') {
          ap = {
            wood: Math.max(0, Math.min(100, Math.floor(Number(vv.alloc_milli.wood || 0) / 10))),
            clay: Math.max(0, Math.min(100, Math.floor(Number(vv.alloc_milli.clay || 0) / 10))),
            iron: Math.max(0, Math.min(100, Math.floor(Number(vv.alloc_milli.iron || 0) / 10))),
            food: Math.max(0, Math.min(100, Math.floor(Number(vv.alloc_milli.food || 0) / 10))),
          };
        }

        const rows = [
          { key: 'lumberyard', label: 'Wood', alloc: ap.wood, prodKey: 'wood' },
          { key: 'clay_pit', label: 'Clay', alloc: ap.clay, prodKey: 'clay' },
          { key: 'iron_mine', label: 'Iron', alloc: ap.iron, prodKey: 'iron' },
          { key: 'crop_field', label: 'Food', alloc: ap.food, prodKey: 'food' },
        ];

        let html = '<div class="small" style="opacity:.9;">Upgrade production buildings (BUILD). Allocation sliders above affect harvest focus.</div>';
        html += '<table class="small" style="width:100%; border-collapse:collapse; margin-top:8px;">';
        html += '<tr><th style="text-align:left; padding:4px 6px;">Field</th>';
        html += '<th style="text-align:right; padding:4px 6px;">Level</th>';
        html += '<th style="text-align:right; padding:4px 6px;">Alloc</th>';
        html += '<th style="text-align:right; padding:4px 6px;">Prod/tick</th>';
        html += '<th style="text-align:right; padding:4px 6px;">Action</th></tr>';
        for (const it of rows) {
          const lv = lvl(it.key);
          const p = Number(prod0[it.prodKey] || 0);
          html += '<tr>';
          html += `<td style="padding:4px 6px; border-bottom:1px solid rgba(255,255,255,.10);"><b>${escapeHtml(it.label)}</b> <span style="opacity:.7;">(${escapeHtml(it.key)})</span></td>`;
          html += `<td style="padding:4px 6px; border-bottom:1px solid rgba(255,255,255,.10); text-align:right;">${_fmt(lv)}</td>`;
          html += `<td style="padding:4px 6px; border-bottom:1px solid rgba(255,255,255,.10); text-align:right;">${_fmt(it.alloc)}%</td>`;
          html += `<td style="padding:4px 6px; border-bottom:1px solid rgba(255,255,255,.10); text-align:right;">${_fmt(p)}</td>`;
          html += `<td style="padding:4px 6px; border-bottom:1px solid rgba(255,255,255,.10); text-align:right;"><button style="padding:6px 10px;" data-ui-village-action="buildUpgrade" data-building="${escapeHtml(it.key)}">Upgrade</button></td>`;
          html += '</tr>';
        }
        html += '</table>';
        rfout.innerHTML = html;
      }
    }
  } catch (e) {
    try { if (rfbox) rfbox.style.display = 'none'; } catch (e2) {}
  }

  function _sortedKeys(obj){
    try{ return Object.keys(obj||{}).map(String).sort(); }catch(e){ return []; }
  }

  function _renderBuildingsBlock(){
    const keys=_sortedKeys(buildings);
    if(!keys.length) return '';
    
    // KROK 42: Get building effects from status
    const effects = (v && v.building_effects && typeof v.building_effects === 'object') ? v.building_effects : {};
    
    function _getEffectText(k, lvl){
      if(k === 'warehouse' && lvl > 0){
        const bonus = effects.warehouse_bonus || (lvl * 200);
        return `+${_fmt(bonus)} cap`;
      }
      if(k === 'wall' && lvl > 0){
        const bonus = effects.defense_bonus || (lvl * 2);
        return `+${_fmt(bonus)} defense`;
      }
      if(k === 'barracks' && lvl > 0){
        const mult = effects.train_speed_mult || (1.0 + lvl * 0.1);
        return `${mult.toFixed(1)}x train speed`;
      }
      if(k === 'farm' && lvl > 0){
        return 'food production';
      }
      return '';
    }
    
    let rows='';
    for(const k of keys){
      const lvl = Number(buildings[k]||0);
      const effect = _getEffectText(k, lvl);
      rows += `<tr><td style="padding:4px 6px; border-bottom:1px solid rgba(255,255,255,.10);"><b>${escapeHtml(k)}</b></td>` +
              `<td style="padding:4px 6px; border-bottom:1px solid rgba(255,255,255,.10); text-align:right;">${_fmt(lvl)}</td>` +
              `<td style="padding:4px 6px; border-bottom:1px solid rgba(255,255,255,.10); text-align:right; opacity:.85;">${escapeHtml(effect)}</td>` +
              `<td style="padding:4px 6px; border-bottom:1px solid rgba(255,255,255,.10); text-align:right;">` +
              `<button style="padding:6px 10px;" data-ui-village-action="abQuickBuild" data-building="${escapeHtml(k)}">Upgrade</button></td></tr>`;
    }
    return `<div style=\"margin-top:8px;\">`+
           `<div class=\"small\"><b>Buildings</b></div>`+
           `<table class=\"small\" style=\"width:100%; border-collapse:collapse; margin-top:6px;\">`+
           `<tr><th style=\"text-align:left; padding:4px 6px;\">Building</th>`+
           `<th style=\"text-align:right; padding:4px 6px;\">Level</th>`+
           `<th style=\"text-align:right; padding:4px 6px;\">Effect</th>`+
           `<th style=\"text-align:right; padding:4px 6px;\">Action</th></tr>`+rows+`</table></div>`;
  }

  function _renderTroopsBlock(){
    const keys=_sortedKeys(troops);
    if(!keys.length) return '';
    let lines='';
    for(const k of keys){
      const n=Number(troops[k]||0);
      if(n<=0) continue;
      lines += `<div class=\"small\">${escapeHtml(k)}: ${_fmt(n)}</div>`;
    }
    if(!lines) lines = `<div class=\"small\">(none)</div>`;
    return `<div style=\"margin-top:6px;\"><div class=\"small\"><b>Troops</b></div>${lines}</div>`;
  }

  function _renderRecommendationsBlock(){
    try {
      const recs = (d && Array.isArray(d.recommendations)) ? d.recommendations : [];
      if (!recs.length) return '';
      const top = recs.slice(0, 4);
      let rows = '';
      for (const r of top) {
        if (!r || typeof r !== 'object') continue;
        const label = String(r.label || 'Recommendation');
        const detail = String(r.detail || '');
        const target = String(r.target || '');

        // Default nav button (always present).
        let navTgt = 'map';
        if (target === 'spell_lab') navTgt = 'spell_lab';
        else if (target === 'armory') navTgt = 'armory';
        else if (target === 'inventory') navTgt = 'inventory';
        else if (target === 'map_dungeon') navTgt = 'map';

        const navBtn = `<button data-ui-village-action="gotoRec" data-target="${escapeHtml(navTgt)}">Open</button>`;

        // Action buttons (deterministic, optional)
        let actionBtns = '';
        const acts = (r.actions && Array.isArray(r.actions)) ? r.actions : [];
        for (const a of acts.slice(0, 4)) {
          if (!a || typeof a !== 'object') continue;
          const aid = String(a.id || '');
          const alab = String(a.label || aid || 'Action');
          const payload = (a.payload && typeof a.payload === 'object') ? a.payload : {};
          const recipeKey = String(payload.recipe_key || '');
          const bpId = String(payload.blueprint_id || '');
          const qty = String(payload.quantity || '');
          const mode = String(payload.mode || '');

          let attrs = ` data-ui-village-action="recAction" data-rec-action="${escapeHtml(aid)}"`;
          if (recipeKey) attrs += ` data-recipe-key="${escapeHtml(recipeKey)}"`;
          if (bpId) attrs += ` data-blueprint-id="${escapeHtml(bpId)}"`;
          if (qty) attrs += ` data-quantity="${escapeHtml(qty)}"`;
          if (mode) attrs += ` data-mode="${escapeHtml(mode)}"`;

          actionBtns += `<button${attrs}>${escapeHtml(alab)}</button>`;
        }

        const detailHtml = detail ? ` <span style="opacity:.8;">— ${escapeHtml(detail)}</span>` : '';

        rows += `<div style="margin-top:6px; padding:6px; border:1px solid rgba(255,255,255,.10); border-radius:8px;">`+
                `<div class="small" style="opacity:.95;"><b>${escapeHtml(label)}</b>${detailHtml}</div>`+
                `<div class="row" style="gap:6px; align-items:center; margin-top:6px; flex-wrap:wrap;">`+
                `${navBtn}${actionBtns}`+
                `</div>`+
                `</div>`;
      }
      return `<div style="margin-top:10px; padding:8px; border:1px solid rgba(255,255,255,.12); border-radius:8px;">`+
             `<div class="small" style="opacity:.85;"><b>Recommended</b></div>`+
             `${rows}</div>`;
    } catch (e) {
      return '';
    }
  }

  function _renderAdventureArmoryBlock(){
    const hero = (d && d.hero && typeof d.hero === 'object') ? d.hero : {};
    const shards = (d && d.salvage_shards && typeof d.salvage_shards === 'object') ? d.salvage_shards : {};
    const keysOwned = (d && d.keys_owned && typeof d.keys_owned === 'object') ? d.keys_owned : {};
    const unitgear = (d && d.unitgear_owned && typeof d.unitgear_owned === 'object') ? d.unitgear_owned : {};
    const hcls = String(hero.class || hero.hero_class || '');
    const hlvl = Number(hero.level || 0);
    const hcp = Number(hero.combat_power || 0);
    const fatigue = Number(hero.fatigue || 0);

    // Keys summary
    const keyKs = Object.keys(keysOwned || {}).map(String).sort();
    let keysLine = '(none)';
    if (keyKs.length) {
      keysLine = keyKs.map(k => `${escapeHtml(k)}×${_fmt(Number(keysOwned[k]||0))}`).join(' • ');
    }

    // Shards summary
    const shardKs = Object.keys(shards || {}).map(String).sort();
    let shardsLine = '(none)';
    if (shardKs.length) {
      shardsLine = shardKs.map(k => `${escapeHtml(k)}:${_fmt(Number(shards[k]||0))}`).join(' • ');
    }

    // Unitgear options
    const ugKs = Object.keys(unitgear || {}).map(String).sort();
    let ugOptions = '<option value="">(none)</option>';
    if (ugKs.length) {
      ugOptions = ugKs.map(k => `<option value="${escapeHtml(k)}">${escapeHtml(k)} ×${_fmt(Number(unitgear[k]||0))}</option>`).join('');
    }

    const heroLine = `<div class="small"><b>Hero</b>: ${escapeHtml(hcls || 'unknown')} lvl ${_fmt(hlvl)} • CP ${_fmt(hcp)} • fatigue ${_fmt(fatigue)}</div>`;
    const keysHtml = `<div class="small" style="margin-top:4px;"><b>Dungeon keys</b>: ${keysLine}</div>`;
    const shardsHtml = `<div class="small" style="margin-top:4px;"><b>Salvage shards</b>: ${shardsLine}</div>`;

    const equipHtml = `
      <div class="row" style="margin-top:8px; gap:6px; align-items:center; flex-wrap:wrap;">
        <div class="small" style="opacity:.9;"><b>Equip villagers</b> (unitgear → militia_gear):</div>
        <select id="villageUnitgearSel" style="min-width:260px;">${ugOptions}</select>
        <input id="villageUnitgearCount" style="width:100px;" placeholder="count" />
        <button data-ui-village-action="equipVillagers">Equip</button>
        <button data-ui-village-action="openSection" data-section="inventoryBox">Inventory</button>
        <button data-ui-village-action="openSection" data-section="dungeonBox">Dungeon</button>
        <button data-ui-village-action="openSection" data-section="expeditionBox">Expedition</button>
        <span id="villageEquipVillagersMsg" class="small" style="opacity:.85;"></span>
      </div>
    `;

    return `
      <div style="margin-top:10px; padding:8px; border:1px solid rgba(255,255,255,.14); border-radius:10px; background:rgba(255,255,255,.04);">
        <div class="small" style="opacity:.9;"><b>Adventure & Armory</b></div>
        ${heroLine}
        ${keysHtml}
        ${shardsHtml}
        ${equipHtml}
      </div>
    `;
  }
  
  // KROK 46: Render Play Checklist
  function _renderPlayChecklist(status, village){
    const b = (village && village.buildings && typeof village.buildings === 'object') ? village.buildings : {};
    const t = (status && status.troops && typeof status.troops === 'object') ? status.troops : {};
    const reports = (status && Array.isArray(status.reports_recent)) ? status.reports_recent : [];
    const events = (status && Array.isArray(status.events_recent)) ? status.events_recent : [];
    
    // Check checklist items based on real events
    const has_farm = Number(b.farm || 0) >= 1;
    const has_barracks = Number(b.barracks || 0) >= 1;
    const has_militia = Number(t.militia || 0) >= 1;
    const has_scout = Number(t.scout || 0) >= 1;
    const has_scout_hut = Number(b.scout_hut || 0) >= 1;
    
    // Check for attack events (BATTLE_RESOLVE or battle reports)
    const has_attack_t1 = reports.some(r => {
      const rep_npc_tier = r.npc_tier || (r.battle_replay && r.battle_replay.npc_tier);
      return rep_npc_tier === 1;
    }) || events.some(e => e.type === 'BATTLE_RESOLVE' || e.type === 'BATTLE_RESOLVED');
    
    const has_attack_t2 = reports.some(r => {
      const rep_npc_tier = r.npc_tier || (r.battle_replay && r.battle_replay.npc_tier);
      return rep_npc_tier === 2;
    });
    
    // Check for market events
    const has_market_create = events.some(e => e.type === 'MARKET_OFFER_CREATED' || e.type === 'MARKET_CREATE');
    const has_market_accept = events.some(e => e.type === 'MARKET_OFFER_ACCEPTED' || e.type === 'MARKET_ACCEPT');
    
    const keysOwned = (status && status.keys_owned && typeof status.keys_owned === 'object') ? status.keys_owned : {};
    const unitgearOwned = (status && status.unitgear_owned && typeof status.unitgear_owned === 'object') ? status.unitgear_owned : {};
    const itemsF = (status && status.items_fungible && typeof status.items_fungible === 'object') ? status.items_fungible : {};
    const hero = (status && status.hero && typeof status.hero === 'object') ? status.hero : {};
    const spellbook = (hero && Array.isArray(hero.spellbook)) ? hero.spellbook : [];
    const militiaGear = (village && village.militia_gear && typeof village.militia_gear === 'object') ? village.militia_gear : {};

    const has_blueprint = Object.keys(itemsF).some(k => String(k).startsWith('bp/') && Number(itemsF[k]||0) > 0);
    const has_unitgear = Object.keys(unitgearOwned).some(k => Number(unitgearOwned[k]||0) > 0);
    const has_equipped = Object.keys(militiaGear).some(k => Number(militiaGear[k]||0) > 0);
    const has_keys = Object.keys(keysOwned).some(k => Number(keysOwned[k]||0) > 0);
    const has_spell = spellbook.length > 0;

    const has_expedition_event = events.some(e => String(e.type||'').startsWith('EXPEDITION_'));
    const has_dungeon_event = events.some(e => String(e.type||'').startsWith('DUNGEON_'));
    const has_any_report = reports.length > 0;

    function _replayWatched() {
      try {
        return String(window.localStorage.getItem('aurion_replay_watched_any') || '') === '1';
      } catch (e) {
        return false;
      }
    }

    const items = [
      {text: 'Build farm', done: has_farm},
      {text: 'Build barracks', done: has_barracks},
      {text: 'Build scout hut', done: has_scout_hut},
      {text: 'Train militia', done: has_militia},
      {text: 'Train scout', done: has_scout},
      {text: 'Run an expedition (Scout Hut)', done: has_expedition_event},
      {text: 'Get a blueprint (bp/*)', done: has_blueprint},
      {text: 'Craft unit gear (unitgear/*)', done: has_unitgear},
      {text: 'Equip villagers (militia_gear)', done: has_equipped},
      {text: 'Attack NPC T1', done: has_attack_t1},
      {text: 'Get a dungeon key (key/*)', done: has_keys},
      {text: 'Run a dungeon (key-gated)', done: has_dungeon_event},
      {text: 'Discover at least one battle spell', done: has_spell},
      {text: 'Battle report exists', done: has_any_report},
      {text: 'Replay watched (local)', done: _replayWatched() || false},
      {text: 'Market: create offer', done: has_market_create},
      {text: 'Market: accept offer', done: has_market_accept},
    ];
    
    let html = '<div style="margin-top:6px;">';
    for(const item of items){
      const check = item.done ? '✅' : '☐';
      const style = item.done ? 'opacity:.7; text-decoration:line-through;' : '';
      html += `<div class="small" style="${style}">${check} ${escapeHtml(item.text)}</div>`;
    }
    html += '</div>';

    // Quick helper actions (map-first).
    const lastReportId = (reports && reports.length) ? String(reports[0].id || '') : '';
    html += `<div class="row" style="gap:6px; flex-wrap:wrap; margin-top:8px;">`+
            `<button data-ui-village-action="openSection" data-section="expeditionBox">Expedition</button>`+
            `<button data-ui-village-action="openSection" data-section="dungeonBox">Dungeon</button>`+
            `<button data-ui-village-action="openSection" data-section="spellLabBox">Spell Lab</button>`+
            `<button data-ui-village-action="openSection" data-section="armoryBox">Armory</button>`+
            (lastReportId ? `<button data-ui-village-action="openReplay" data-report-id="${escapeHtml(lastReportId)}">Replay</button>` : '')+
            `</div>`;
    return html;
  }

  // Open Beta loop checklist (player-facing, map-first).
  // Goal: teach the core loop without forcing DAO/P2E.
  function _renderOpenBetaChecklist(status, village){
    try{
      const b = (village && village.buildings && typeof village.buildings === 'object') ? village.buildings : {};
      const troops = (status && status.troops && typeof status.troops === 'object') ? status.troops : {};
      const keys = (status && status.keys_owned && typeof status.keys_owned === 'object') ? status.keys_owned : {};
      const unitgear = (status && status.unitgear_owned && typeof status.unitgear_owned === 'object') ? status.unitgear_owned : {};
      const invF = (status && status.items_fungible && typeof status.items_fungible === 'object') ? status.items_fungible : {};
      const events = (status && Array.isArray(status.events_recent)) ? status.events_recent : [];
      const reports = (status && Array.isArray(status.reports_recent)) ? status.reports_recent : [];
      const hero = (status && status.hero && typeof status.hero === 'object') ? status.hero : {};
      const spellbook = (hero && Array.isArray(hero.spellbook)) ? hero.spellbook : [];
      const militiaGear = (village && village.militia_gear && typeof village.militia_gear === 'object') ? village.militia_gear : {};

      const hasFarm = Number(b.farm||0) >= 1;
      const hasBarracks = Number(b.barracks||0) >= 1;
      const hasWorkshop = Number(b.workshop||0) >= 1;
      const hasMilitia10 = Number(troops.militia||0) >= 10;
      const hasScout1 = Number(troops.scout||0) >= 1;
      const hasScoutHut = Number(b.scout_hut||0) >= 1;

      const hasBlueprint = Object.keys(invF).some(k => String(k).startsWith('bp/') && Number(invF[k]||0) > 0);
      const hasUnitgear = Object.keys(unitgear).some(k => Number(unitgear[k]||0) > 0);
      const hasEquipped = Object.keys(militiaGear).some(k => Number(militiaGear[k]||0) > 0);
      const hasKey = Object.keys(keys).some(k => Number(keys[k]||0) > 0);
      const hasSpell = spellbook.length > 0;

      // Evidence-first: prefer real events; fallback to inventory heuristics.
      const expEv = events.some(e => String(e.type||'').startsWith('EXPEDITION_'));
      const dunEv = events.some(e => String(e.type||'').startsWith('DUNGEON_'));
      const didExp = expEv || hasBlueprint || hasUnitgear || hasSpell;
      const didDungeon = dunEv;

      const hasAnyBattle = reports.length > 0;

      function _replayWatched() {
        try {
          return String(window.localStorage.getItem('aurion_replay_watched_any') || '') === '1';
        } catch (e) {
          return false;
        }
      }

      const steps = [
        {text: 'Found village (map + village cockpit)', done: !!(status && status.village_id)},
        {text: 'Build farm (villagers growth)', done: hasFarm},
        {text: 'Build barracks (army unlock)', done: hasBarracks},
        {text: 'Build scout hut (expeditions)', done: hasScoutHut},
        {text: 'Train 10 militia (first squad)', done: hasMilitia10},
        {text: 'Train 1 scout (expeditions)', done: hasScout1},
        {text: 'Run an Expedition (ingredients / blueprints)', done: didExp},
        {text: 'Get a blueprint (bp/*)', done: hasBlueprint},
        {text: 'Craft unitgear from blueprint (workshop)', done: hasWorkshop && hasUnitgear},
        {text: 'Equip villagers (villager → unit)', done: hasEquipped},
        {text: 'Unlock 1 battle spell (alchemy)', done: hasSpell},
        {text: 'Win a fight (report exists)', done: hasAnyBattle},
        {text: 'Watch battle replay (visual)', done: _replayWatched() || false},
        {text: 'Use a dungeon key (Dungeon ≠ Expedition)', done: hasKey},
        {text: 'Run a dungeon (key-gated POI)', done: didDungeon},
      ];

      let html = '<div style="margin-top:10px; padding:8px; border:1px solid rgba(255,255,255,.14); border-radius:12px; background:rgba(255,255,255,.03);">';
      html += '<div class="small" style="opacity:.9;"><b>Open Beta Path</b> (Expedition ≠ Dungeon • villager + gear = unit • replay-first)</div>';
      html += '<div style="margin-top:6px;">';
      for(const s of steps){
        const check = s.done ? '✅' : '☐';
        const style = s.done ? 'opacity:.7; text-decoration:line-through;' : '';
        html += `<div class="small" style="${style}">${check} ${escapeHtml(String(s.text||''))}</div>`;
      }
      html += '</div>';
      html += '<div class="row" style="margin-top:8px; gap:6px; flex-wrap:wrap;">';
      html += '<button data-ui-village-action="openSection" data-section="expeditionBox">Expedition</button>';
      html += '<button data-ui-village-action="openSection" data-section="dungeonBox">Dungeon</button>';
      html += '<button data-ui-village-action="openSection" data-section="spellLabBox">Spell Lab</button>';
      html += '<button data-ui-village-action="openSection" data-section="armoryBox">Armory</button>';
      html += '<button data-ui-village-action="openSection" data-section="inventoryBox">Inventory</button>';
      html += '<button data-ui-village-action="openMore" data-kind="quests">Quests</button>';
      html += '</div>';
      html += '<div class="small" style="margin-top:6px; opacity:.8;">Expeditions = ingredients/blueprints (world travel). Dungeons = keys + high risk/high reward POIs.</div>';
      html += '</div>';
      return html;
    }catch(e){
      return '';
    }
  }

  window.abQuickBuild = function(kind){
    try{
      const sel=window.__AURION_$('abBuildSel');
      if(sel){ sel.value=String(kind); }
    }catch(e){}
    try{ abBuild(); }catch(e){}
  };

  const pills = [
    `<span class="pill">tick ${_fmt(tick)}</span>`,
    `<span class="pill">seed ${escapeHtml(String(seed ?? ""))}</span>`,
    `<span class="pill">frozen ${frozen}</span>`,
  ].join(" ");

  const proofLine = proof ? `<div class="small">proof: <code>${escapeHtml(String(proof))}</code></div>` : "";

  const advancedOn = (typeof window.__ui_isAdvancedMode === 'function') ? window.__ui_isAdvancedMode() : false;
  const advBtn = `<button data-ui-village-action="toggleAdvanced">Advanced: ${advancedOn ? 'ON' : 'OFF'}</button>`;
  const daoBtn = advancedOn ? `<button data-ui-village-action="openMore" data-kind="dao">DAO</button>` : '';

  function _renderAdventureArmoryBlock() {
    try {
      const keys = (d.keys_owned && typeof d.keys_owned === 'object') ? d.keys_owned : {};
      const shards = (d.salvage_shards && typeof d.salvage_shards === 'object') ? d.salvage_shards : {};
      const unitgear = (d.unitgear_owned && typeof d.unitgear_owned === 'object') ? d.unitgear_owned : {};
      const hero = (d.hero && typeof d.hero === 'object') ? d.hero : {};

      const keysList = Object.keys(keys).sort();
      const shardList = Object.keys(shards).sort();
      const unitgearList = Object.keys(unitgear).sort();

      let html = `<div style="margin-top:10px; padding:8px; border:1px solid rgba(255,255,255,.14); border-radius:12px; background:rgba(255,255,255,.04);">`;
      html += `<div class="small" style="opacity:.9;"><b>Adventure & Armory</b> (map-first, replay-first)</div>`;

      // Hero
      const hcls = String(hero.class || '');
      const hlvl = Number(hero.level || 0);
      const hcp = Number(hero.combat_power || 0);
      html += `<div class="small" style="margin-top:6px;">Hero: <b>${escapeHtml(hcls || '—')}</b> lvl ${_fmt(hlvl)} • CP ${_fmt(hcp)}</div>`;

      // Keys
      html += `<div class="small" style="margin-top:6px;"><b>Keys</b>: `;
      if (!keysList.length) {
        html += `<span style="opacity:.75;">none</span>`;
      } else {
        const parts = [];
        for (const k of keysList) parts.push(`${escapeHtml(k.replace('key/',''))}×${_fmt(Number(keys[k]||0))}`);
        html += parts.join(' • ');
      }
      html += `</div>`;

      // Salvage shards
      html += `<div class="small" style="margin-top:4px;"><b>Salvage shards</b>: `;
      if (!shardList.length) {
        html += `<span style="opacity:.75;">0</span>`;
      } else {
        const parts = [];
        for (const k of shardList) parts.push(`${escapeHtml(k)}×${_fmt(Number(shards[k]||0))}`);
        html += parts.join(' • ');
      }
      html += `</div>`;

      // Unitgear + equip villagers
      html += `<div class="small" style="margin-top:8px;"><b>Unit gear</b> (convert into army):</div>`;
      if (!unitgearList.length) {
        html += `<div class="small" style="opacity:.75; margin-top:2px;">No unitgear yet (get from PvE/PvP loot or craft).</div>`;
      } else {
        html += `<div class="row" style="margin-top:6px; gap:6px; align-items:center; flex-wrap:wrap;">`;
        html += `<select id="equipVillagersUnitgearSel" style="min-width:240px;">`;
        for (const k of unitgearList) {
          const q = Number(unitgear[k]||0);
          html += `<option value="${escapeHtml(k)}">${escapeHtml(k.replace('unitgear/',''))} ×${_fmt(q)}</option>`;
        }
        html += `</select>`;
        html += `<input id="equipVillagersCount" style="width:110px;" placeholder="count" />`;
        html += `<button data-ui-village-action="equipVillagers">Equip</button>`;
        html += `<span id="equipVillagersMsg" class="small" style="opacity:.85;"></span>`;
        html += `</div>`;
      }

      // Quick nav
      html += `<div class="row" style="margin-top:8px; gap:6px; flex-wrap:wrap;">`;
      html += `<button data-ui-village-action="openSection" data-section="inventoryBox">Inventory</button>`;
      html += `<button data-ui-village-action="openSection" data-section="dungeonBox">Dungeon</button>`;
      html += `<button data-ui-village-action="openSection" data-section="expeditionBox">Expedition</button>`;
      html += `</div>`;

      html += `</div>`;
      return html;
    } catch (e) {
      return '';
    }
  }

  out.innerHTML = `
    <div>${pills}</div>
    ${proofLine}
    <div class="small" style="margin-top:6px;"><b>Village</b>: <code>${escapeHtml(String(v.id || ""))}</code></div>
    <div style="margin-top:6px;">
      <div class="small"><b>Resources</b> (per tick)</div>
      <div class="small">wood ${_fmt(res.wood||0)}/${_fmt(caps.wood||0)} (+${_fmt(prod.wood||0)})</div>
      <div class="small">clay ${_fmt(res.clay||0)}/${_fmt(caps.clay||0)} (+${_fmt(prod.clay||0)})</div>
      <div class="small">iron ${_fmt(res.iron||0)}/${_fmt(caps.iron||0)} (+${_fmt(prod.iron||0)})</div>
      <div class="small">food ${_fmt(res.food||0)}/${_fmt(caps.food||0)} (+${_fmt(prod.food||0)})</div>
    </div>
    ${_renderTroopsBlock()}
    ${_renderBuildingsBlock()}
    ${_renderAdventureArmoryBlock()}
    ${_renderOpenBetaChecklist(d, v)}
    <div style="margin-top:10px; padding:8px; border:1px solid rgba(255,255,255,.12); border-radius:12px; background:rgba(255,255,255,.02);">
      <div class="small" style="opacity:.9;"><b>Play Checklist (sim parity)</b></div>
      ${_renderPlayChecklist(d, v)}
    </div>
    ${_renderRecommendationsBlock()}
    <div style="margin-top:10px;">
      <div class="small" style="opacity:.85;"><b>Command center</b></div>
      <div class="row" style="margin-top:6px; gap:6px; flex-wrap:wrap;">
        <button data-ui-village-action="openMore" data-kind="quests">Quests</button>
        <button data-ui-village-action="openMore" data-kind="research">Research</button>
        <button data-ui-village-action="openMore" data-kind="market" data-market-mode="resources">Resource Market</button>
        <button data-ui-village-action="openMore" data-kind="market" data-market-mode="items">Item Bazaar</button>
        <button data-ui-village-action="openMore" data-kind="alliance">Alliance</button>
        <button data-ui-village-action="openMore" data-kind="season">Season</button>
        ${daoBtn}${advBtn}
      </div>
      <div class="row" style="margin-top:8px; gap:6px; align-items:center; flex-wrap:wrap;">
        <div class="small" style="opacity:.85;">Default defense tactic:</div>
        <select id="villageDefaultDefenseTactic" style="width:160px;">
          <option value="">(game default)</option>
          <option value="AGGRESSIVE_PUSH">AGGRESSIVE_PUSH</option>
          <option value="FORTIFY_DELAY">FORTIFY_DELAY</option>
        </select>
        <button data-ui-village-action="saveDefaultDefenseTactic">Save</button>
        <div id="villageDefaultDefenseTacticMsg" class="small" style="opacity:.85;"></div>
      </div>
    </div>
  `;

  // Queues
  const q = d.queues || {};
  const buildQ = Array.isArray(q.build) ? q.build : [];
  const trainQ = Array.isArray(q.train) ? q.train : [];

  function _effectsSummary(eff, curProd) {
    if (!eff || typeof eff !== 'object') return '';
    const cap = (eff.resource_cap !== undefined) ? Number(eff.resource_cap || 0) : null;
    const wall = (eff.wall_level !== undefined) ? Number(eff.wall_level || 0) : null;
    const defb = (eff.defense_bonus !== undefined) ? Number(eff.defense_bonus || 0) : null;
    const barr = (eff.barracks_level !== undefined) ? Number(eff.barracks_level || 0) : null;
    const tsm = (eff.train_speed_mult !== undefined) ? Number(eff.train_speed_mult || 0) : null;
    const est = (eff.estimated_base_production_per_tick && typeof eff.estimated_base_production_per_tick === 'object')
      ? eff.estimated_base_production_per_tick
      : null;
    const parts = [];
    if (cap !== null) parts.push(`cap ${_fmt(cap)}`);
    if (wall !== null) parts.push(`wall ${_fmt(wall)}`);
    if (defb !== null) parts.push(`def ${_fmt(defb)}`);
    if (barr !== null) parts.push(`barracks ${_fmt(barr)}`);
    if (tsm !== null) parts.push(`train× ${String(Math.round(tsm * 100) / 100)}`);

    // v168: make upgrades *feel real* by showing per-tick deltas (UI-only projection).
    // SSOT production remains server-side in v.production.
    try {
      const cp = (curProd && typeof curProd === 'object') ? curProd : {};
      if (est) {
        const keys = ['wood', 'clay', 'iron', 'food'];
        const deltas = [];
        for (let i = 0; i < keys.length; i++) {
          const k = keys[i];
          const nowV = Number(cp[k] || 0);
          const afterV = Number(est[k] || 0);
          if (!Number.isFinite(nowV) || !Number.isFinite(afterV)) continue;
          const d = afterV - nowV;
          if (d === 0) continue;
          const sign = d > 0 ? '+' : '';
          const label = (k === 'food') ? 'F' : (k === 'wood') ? 'W' : (k === 'clay') ? 'C' : 'I';
          deltas.push(`${label}${sign}${_fmt(d)}/t`);
        }
        if (deltas.length) {
          parts.push(`prod ${deltas.join(' ')}`);
        }
      }
    } catch (_e) { /* UI-only */ }

    if (!parts.length) return '';
    return `<div class="small" style="opacity:.8; margin-top:2px;">after: ${escapeHtml(parts.join(' • '))}</div>`;
  }

  function renderJob(job, label) {
    const st = Number(job.started_tick ?? job.start_tick ?? tick);
    const rt = Number(job.ready_tick ?? job.finish_tick ?? job.complete_tick ?? st);
    const dur = Math.max(1, rt - st);
    const done = Math.max(0, Math.min(1, (tick - st) / dur));
    const readyIn = rt - tick;
    const etaS = (tickSec > 0) ? ` (~${_fmt(readyIn * tickSec)}s)` : "";
    const title = label;
    const eff = (job && typeof job === 'object') ? job.projected_effects : null;
    return `
      <div style="margin-top:8px;">
        <div class="small"><b>${escapeHtml(title)}</b> — ready in <b>${_fmt(readyIn)}</b> ticks${etaS}</div>
        ${_effectsSummary(eff, prod)}
        <progress value="${Math.floor(done*100)}" max="100" style="width:100%;"></progress>
      </div>
    `;
  }

  let qhtml = "<div class='small'><b>Queues</b></div>";
  if (!buildQ.length && !trainQ.length) {
    qhtml += "<div class='small' style='opacity:.8;'>no active jobs</div>";
  }
  if (buildQ.length) {
    qhtml += "<div class='small' style='margin-top:6px; opacity:.9;'><b>Build</b></div>";
    for (const j of buildQ) {
      const label = `Build: ${j.building || ""} → lvl ${j.level || j.level_to || ""}`;
      qhtml += renderJob(j, label);
    }
  }
  if (trainQ.length) {
    qhtml += "<div class='small' style='margin-top:10px; opacity:.9;'><b>Train</b></div>";
    for (const j of trainQ) {
      const label = `Train: ${j.unit || "militia"} ×${j.count || j.amount || ""}`;
      qhtml += renderJob(j, label);
    }
  }
  qbox.innerHTML = qhtml;

  // Last report preview
  const rec = Array.isArray(d.reports_recent) ? d.reports_recent : [];
  if (!rec.length) {
    lbox.innerHTML = "<div class='small'><b>Last report</b>: (none)</div>";
  } else {
    const it = rec[0];
    const bid = it.battle_id || it.id || it.report_id || "";
    const t = it.tick_resolved ?? it.tick ?? "";
    const winner = (it.outcome && it.outcome.winner) ? it.outcome.winner : (it.winner || "");
    const from = (it.from || (it.inputs && it.inputs.from) || "");
    const to = (it.to || (it.inputs && it.inputs.to) || "");
    const replayRef = it.replay_ref || (it.report && it.report.replay_ref) || null;
    const replayPath = replayRef && replayRef.path ? replayRef.path : "";
    const replaySha = replayRef && (replayRef.sha256 || replayRef.sha) ? (replayRef.sha256 || replayRef.sha) : "";
    lbox.innerHTML = `
      <div class="small"><b>Last report</b></div>
      <div class="small"><code>${escapeHtml(String(bid))}</code> tick:${escapeHtml(String(t))} winner:${escapeHtml(String(winner))}</div>
      <div class="small">${escapeHtml(String(from))} → ${escapeHtml(String(to))}</div>
      <div class="row" style="margin-top:6px;">
        <button data-ui-village-action="openReports">Open Reports</button>
        <button data-ui-village-action="openReplay" data-replay="${escapeHtml(String(replayPath || bid))}">Replay</button>
      </div>
    `;
  }
  // Last 5 events (cockpit widget)
  const evs = Array.isArray(d.events_recent) ? d.events_recent : [];
  if (ebox) {
    if (!evs.length) {
      ebox.innerHTML = "<div class='small'><b>Last events</b>: (none)</div>";
    } else {
      let h = "<div class='small'><b>Last events</b></div><ul style='margin:0; padding-left:18px;'>";
      for (const e of evs) {
        const typ = e.type || "";
        const t = (e.tick !== undefined) ? e.tick : "";
        const sum = e.summary || (e.detail && e.detail.error) || "";
        h += `<li class="small"><code>${escapeHtml(String(typ))}</code> tick:${escapeHtml(String(t))} ${escapeHtml(String(sum||""))}</li>`;
      }
      h += "</ul>";
      ebox.innerHTML = h;
    }
  }

      // KROK 14.3: Render quest panel (single step)
      try {
        if (typeof window.__ui_quests_renderQuestPanel === 'function') {
          window.__ui_quests_renderQuestPanel(d);
        }
      } catch(e) {
        if (typeof uiDoctorLog === 'function') uiDoctorLog("renderQuestPanel failed: " + e);
      }
};

// v95: Build-board renderer (classic village-strategy, card based).
// Goal: make "Village" immediately playable: see buildings → click upgrade → see queue.
window.__ui_village_renderBuildBoard = function __ui_village_renderBuildBoard(status){
  const d = status && typeof status === 'object' ? status : null;
  const hv = d ? hasVillageFromStatus(d) : false;
  const v = (d && d.village && typeof d.village === 'object') ? d.village : {};
  const buildings = (v && v.buildings && typeof v.buildings === 'object') ? v.buildings : {};
  const ui = (d && d.ui && typeof d.ui === 'object') ? d.ui : {};
  const bq = (ui && ui.build_queue && typeof ui.build_queue === 'object' && !ui.build_queue.empty) ? ui.build_queue : null;
  const hasQueue = !!(bq && String(bq.building||''));

  const board = window.__AURION_$('aurionBuildBoard');
  const primary = window.__AURION_$('aurionBuildPrimary');
  if (!board || !primary) return;

  if (!hv) {
    board.style.display = 'none';
    primary.style.display = 'none';
    // still show node levels as 0
    try { _syncVillageNodes(buildings); } catch(e) {}
    return;
  }

  function lvl(k){ return Number(buildings && buildings[k] ? buildings[k] : 0) || 0; }
  const L = {
    hq: lvl('hq'),
    farm: lvl('farm'),
    warehouse: lvl('warehouse'),
    barracks: lvl('barracks'),
    scout_hut: lvl('scout_hut'),
    wall: lvl('wall'),
    lumberyard: lvl('lumberyard'),
    clay_pit: lvl('clay_pit'),
    iron_mine: lvl('iron_mine'),
    crop_field: lvl('crop_field'),
  };

  // Minimal unlock gates (UI-only). Server remains source of truth.
  function gate(key){
    if (key === 'hq') return {ok:true, reason:''};
    if (key === 'farm') return {ok:true, reason:''};
    if (key === 'warehouse') return (L.hq >= 1) ? {ok:true, reason:''} : {ok:false, reason:'Unlock: build HQ lvl 1'};
    if (key === 'barracks') return (L.hq >= 1) ? {ok:true, reason:''} : {ok:false, reason:'Unlock: build HQ lvl 1'};
    if (key === 'scout_hut') return (L.barracks >= 1) ? {ok:true, reason:''} : {ok:false, reason:'Unlock: build Barracks lvl 1'};
    if (key === 'wall') return (L.hq >= 2) ? {ok:true, reason:''} : {ok:false, reason:'Unlock: HQ lvl 2'};
    // Resource buildings: always available.
    return {ok:true, reason:''};
  }

  const cards = [
    {k:'hq', name:'HQ', hint:'Unlocks buildings & rules'},
    {k:'farm', name:'Farm', hint:'Food growth (keeps you alive)'},
    {k:'warehouse', name:'Warehouse', hint:'Resource cap'},
    {k:'barracks', name:'Barracks', hint:'Train troops'},
    {k:'scout_hut', name:'Scout Hut', hint:'Expeditions'},
    {k:'wall', name:'Wall', hint:'Defense bonus'},

    {k:'lumberyard', name:'Lumberyard', hint:'Wood production'},
    {k:'clay_pit', name:'Clay Pit', hint:'Clay production'},
    {k:'iron_mine', name:'Iron Mine', hint:'Iron production'},
    {k:'crop_field', name:'Crop Field', hint:'Food production'},
    ];

  function mkCard(it){
    const g = gate(it.k);
    const cur = lvl(it.k);
    const div = document.createElement('div');
    const inprog = hasQueue && String(bq.building) === String(it.k);
    div.className = 'aurionBuildCard' + (!g.ok ? ' locked' : '') + (inprog ? ' inprog' : '');
    div.dataset.bld = it.k;
    const next = cur + 1;
    const btn = document.createElement('button');
    btn.textContent = `Upgrade → lvl ${next}`;
    // Server remains SSOT. UI disables upgrades while build queue is busy to prevent spam.
    btn.disabled = !g.ok || (hasQueue && !inprog);
    btn.dataset.uiVillageAction = 'abQuickBuild';
    btn.dataset.building = it.k;
    div.innerHTML = '';
    const hdr = document.createElement('div');
    hdr.className = 'hdr';
    let rightMeta = g.ok ? '' : escapeHtml(g.reason);
    if (inprog) {
      const eta = (bq.eta_ticks != null) ? `eta ${escapeHtml(String(bq.eta_ticks))}t` : 'in progress';
      rightMeta = `Building → lvl ${escapeHtml(String(bq.level_to || next))} (${eta})`;
    }
    hdr.innerHTML = `<div><div class="name">${escapeHtml(it.name)}</div><div class="meta">lvl ${escapeHtml(String(cur))}</div></div>` +
                    `<div class="meta">${rightMeta}</div>`;
    const row2 = document.createElement('div');
    row2.className = 'row2';
    const hint = document.createElement('div');
    hint.className = 'hint';
    hint.textContent = it.hint;
    row2.appendChild(hint);
    row2.appendChild(btn);
    div.appendChild(hdr);
    div.appendChild(row2);
    return div;
  }

  // Primary suggested next action (simple heuristic).
  let nextKey = 'farm';
  if (L.hq < 1) nextKey = 'hq';
  else if (L.farm < 1) nextKey = 'farm';
  else if (L.warehouse < 1) nextKey = 'warehouse';
  else if (L.barracks < 1) nextKey = 'barracks';
  else if (L.scout_hut < 1) nextKey = 'scout_hut';
  else if (L.wall < 1) nextKey = 'wall';
  else nextKey = 'lumberyard';

  const nextGate = gate(nextKey);
  const nextName = (cards.find(c=>c.k===nextKey) || {name:nextKey}).name;
  primary.style.display = '';
  let qline = '';
  if (hasQueue) {
    let etaTxt = '...';
    if (bq && bq.eta_ticks != null) {
      etaTxt = 'eta ' + escapeHtml(String(bq.eta_ticks)) + 't';
    }
    qline = "\n      <span class=\"pill\">Queue: " +
            escapeHtml(String(bq.building || '')) +
            " → lvl " +
            escapeHtml(String(bq.level_to || '')) +
            " (" + etaTxt + ")</span>";
  }
  primary.innerHTML = `
    <div class="t">Next step</div>
    <div class="s">Click one button. Server enforces all rules; this is only UI guidance.${qline}</div>
    <div class="actions">
      <button ${nextGate.ok ? '' : 'disabled'} data-ui-village-action="abQuickBuild" data-building="${escapeHtml(nextKey)}">Upgrade ${escapeHtml(nextName)}</button>
      <button data-ui-village-action="refreshVillageHome" style="background:rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.12);">Refresh</button>
    </div>
  `;

  board.style.display = '';
  board.innerHTML = '';
  for (const it of cards) board.appendChild(mkCard(it));

  // Sync the visual nodes in the village scene.
  try { _syncVillageNodes(buildings); } catch(e) {}

  // Keep popup content in sync if currently open.
  try {
    if (typeof window.__ui_village_openBuildPopup === 'function') {
      const popup = window.__AURION_$('aurionBuildPopup');
      if (popup && popup.style && popup.style.display !== 'none') {
        const k = String(popup.getAttribute('data-bld') || '').trim();
        if (k) window.__ui_village_openBuildPopup(k, true);
      }
    }
  } catch(_e) {}
};

// v101: Build popup — small upgrade menu on single click.
// - Uses build cards as SSOT for labels (no duplicated config).
// - Never uses inline onclick.
window.__ui_village_openBuildPopup = function __ui_village_openBuildPopup(key, keepOpen){
  const k = String(key || '').trim();
  const popup = window.__AURION_$('aurionBuildPopup');
  if (!popup) return;
  if (!k) { popup.style.display = 'none'; return; }
  const board = window.__AURION_$('aurionBuildBoard');
  let title = k;
  let lvl = '';
  let right = '';
  let locked = false;
  let disabled = false;

  try {
    if (board) {
      const card = board.querySelector(`.aurionBuildCard[data-bld="${k.replace(/"/g,'')}"]`);
      if (card) {
        locked = card.classList.contains('locked');
        const nm = card.querySelector('.name');
        const meta = card.querySelector('.hdr .meta');
        const metas = card.querySelectorAll('.hdr .meta');
        if (nm) title = nm.textContent.trim() || title;
        if (metas && metas.length) {
          lvl = (metas[0] && metas[0].textContent) ? metas[0].textContent.trim() : '';
          right = (metas[1] && metas[1].textContent) ? metas[1].textContent.trim() : '';
        } else if (meta) {
          lvl = meta.textContent.trim();
        }
        const btn = card.querySelector('button[data-ui-village-action="abQuickBuild"]');
        disabled = !!(btn && btn.disabled);
      }
    }
  } catch(_e) {}

  popup.setAttribute('data-bld', k);
  popup.style.display = '';
  popup.innerHTML = `
    <div class="hdr">
      <div>
        <div class="title">${escapeHtml(title)}</div>
        <div class="meta">${escapeHtml(lvl || '')}</div>
      </div>
      <button data-ui-village-action="closeBuildPopup" style="width:auto; padding:6px 10px;">✕</button>
    </div>
    <div class="row">
      <div class="pill">${escapeHtml(right || (locked ? 'Locked' : 'Ready'))}</div>
      <div style="display:flex; gap:8px; flex-wrap:wrap;">
        <button ${disabled ? 'disabled' : ''} data-ui-village-action="abQuickBuild" data-building="${escapeHtml(k)}">Upgrade</button>
        <button data-ui-village-action="refreshVillageHome" style="background:rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.12);">Refresh</button>
      </div>
    </div>
  
    

  // v107: Show build preview (cost + duration) in the popup using server endpoint.
  try {
    let curLvl = 0;
    try {
      const mm = String(lvl || '').match(/(\d+)/);
      if (mm) curLvl = Number(mm[1] || 0) || 0;
    } catch(_e) {}
    const levelTo = Math.max(1, curLvl + 1);
    (async function(){
      if (typeof window.apiGet !== 'function') return;
      const path = '/api/game/build_preview?building=' + encodeURIComponent(k) + '&level_to=' + encodeURIComponent(String(levelTo));
      const r = await window.apiGet(path);
      if (!r || r.status !== 200 || !r.data || typeof r.data !== 'object') return;
      const pop = window.__AURION_$('aurionBuildPopup');
      if (!pop) return;
      if (String(pop.getAttribute('data-bld')||'') !== String(k)) return;
      const det = pop.querySelector('#aurionBuildPopupDetails');
      if (!det) return;
      const cost = (r.data.cost && typeof r.data.cost === 'object') ? r.data.cost : {};
      const dur = (r.data.duration_ticks != null) ? Number(r.data.duration_ticks) : null;
      const w = Number(cost.wood||0) || 0;
      const c = Number(cost.clay||0) || 0;
      const i = Number(cost.iron||0) || 0;
      const f = Number(cost.food||0) || 0;
      const durTxt = (dur != null && isFinite(dur)) ? (' · Time ' + Math.max(0, Math.floor(dur)) + 't') : '';
      det.textContent = 'Cost: W ' + w + ' C ' + c + ' I ' + i + ' F ' + f + durTxt;
    })();
  } catch(_e) {}
<div class="details" id="aurionBuildPopupDetails">Loading…</div>
`;
};

function _syncVillageNodes(buildings){
  const b = buildings && typeof buildings === 'object' ? buildings : {};
  function set(id, key){
    const el = window.__AURION_$(id);
    if (!el) return;
    const v = Number(b[key] || 0) || 0;
    el.textContent = `lvl ${v}`;
  }
  set('bnode_townhall_l','hq');
  set('bnode_warehouse_l','warehouse');
  set('bnode_granary_l','farm');
  set('bnode_barracks_l','barracks');
  set('bnode_scout_l','scout_hut');
  set('bnode_lumber_l','lumberyard');
  set('bnode_clay_l','clay_pit');
  set('bnode_iron_l','iron_mine');
  set('bnode_crop_l','crop_field');
}

// v103: Village scene renderer (levels + meta + simple resources/cap line).
// This function must never throw; blank screen is not allowed.
window.__ui_village_renderVillageScene = function __ui_village_renderVillageScene(status){
  const d = status && typeof status === 'object' ? status : {};
  const v = d.village && typeof d.village === 'object' ? d.village : {};
  const b = (v.buildings && typeof v.buildings === 'object') ? v.buildings : {};
  try { _syncVillageNodes(b); } catch(_e) {}

  // v107: Mark in-progress building + show ETA badge directly on the village nodes (player-belief).
  try {
    const root = window.__AURION_$('aurionVillageScene');
    if (root) {
      // Clear state + ensure ETA badge element exists
      root.querySelectorAll('.aurionBNode').forEach(n => {
        n.classList.remove('inprog');
        let etaEl = n.querySelector('.eta');
        if (!etaEl) {
          etaEl = document.createElement('div');
          etaEl.className = 'eta';
          n.appendChild(etaEl);
        }
        etaEl.textContent = '';
      });

      const ui = (d.ui && typeof d.ui === 'object') ? d.ui : {};
      const bq = (ui.build_queue && typeof ui.build_queue === 'object') ? ui.build_queue : null;
      const key = (bq && !bq.empty) ? String(bq.building || '').trim() : '';
      const etaTicks = (bq && !bq.empty && bq.eta_ticks != null) ? Number(bq.eta_ticks) : null;

      if (key) {
        const safeKey = key.replace(/"/g, '');
        const node = root.querySelector('.aurionBNode[data-bld="' + safeKey + '"]');
        if (node) {
          node.classList.add('inprog');
          const etaEl = node.querySelector('.eta');
          if (etaEl && etaTicks != null && isFinite(etaTicks)) {
            etaEl.textContent = 'ETA ' + Math.max(0, Math.floor(etaTicks)) + 't';
          }
        }
      }
    }
  } catch (_e) {
    // UI-only best effort
  }

  const meta = window.__AURION_$('aurionVillageSceneMeta');
  if (!meta) return;

  const tick = (d.world && d.world.tick != null) ? String(d.world.tick) : '?';
  const pop = (v.population != null) ? String(v.population) : '';
  const popTxt = pop ? ('Pop ' + pop + ' · ') : '';

  // Prefer village.resources + village.caps if present; otherwise fall back to status.resources.
  const res = (v.resources && typeof v.resources === 'object') ? v.resources : ((d.resources && typeof d.resources === 'object') ? d.resources : {});
  const caps = (v.caps && typeof v.caps === 'object') ? v.caps : ((v.storage && typeof v.storage === 'object') ? v.storage : {});

  function n(x){
    const z = Number(x || 0);
    if (!isFinite(z)) return 0;
    return Math.floor(z);
  }
  const w = n(res.wood);
  const c = n(res.clay);
  const i = n(res.iron);
  const f = n(res.food ?? res.crop ?? res.crops);
  const cw = n(caps.wood ?? caps.w);
  const cc = n(caps.clay ?? caps.c);
  const ci = n(caps.iron ?? caps.i);
  const cf = n(caps.food ?? caps.crop ?? caps.f);

  const hasAny = (w||c||i||f||cw||cc||ci||cf) ? true : false;
  const line = hasAny ? (` · W ${w}/${cw||'?'} C ${c}/${cc||'?'} I ${i}/${ci||'?'} F ${f}/${cf||'?'}`) : '';
  // P157: Surface territory control bonus in the primary meta line (player-belief: "my land makes me stronger").
  let terrLine = '';
  try {
    const td = (window.__lastTerritory && typeof window.__lastTerritory === 'object') ? window.__lastTerritory : null;
    if (td && String(td.schema||'') === 'territory_summary_v1') {
      const have = Number(td.owned_tiles_capped ?? td.owned_tiles ?? 0);
      const raw = Number(td.owned_tiles ?? 0);
      const cap = Number(td.cap ?? 20);
      const bw = Math.max(0, Math.floor(isFinite(have) ? have : 0));
      const wB = bw * 1;
      const cB = bw * 1;
      const iB = bw * 1;
      const fB = bw * 2;
      const capTxt = (raw > cap) ? ` (cap ${cap})` : '';
      terrLine = ` · Terr ${Math.max(0, Math.floor(raw))}${capTxt} (+${wB}W +${cB}C +${iB}I +${fB}F/t)`;
    }
  } catch(_e) {}

// P158: Surface threat meter (pressure) in meta line.
let threatLine = '';
try {
  const hd = (window.__lastThreat && typeof window.__lastThreat === 'object') ? window.__lastThreat : null;
  if (hd && String(hd.schema||'') === 'threat_summary_v1') {
    const t = Math.max(0, Math.floor(Number(hd.threat || 0)));
    const lvl = String(hd.level || 'CALM');
    const t100 = (Number.isFinite(Number(hd.threat_100))) ? Math.max(0, Math.floor(Number(hd.threat_100))) : Math.min(100, t);
    const eta = (Number.isFinite(Number(hd.next_raid_eta_ticks))) ? Math.max(0, Math.floor(Number(hd.next_raid_eta_ticks))) : 0;
    threatLine = ` · Threat ${t100}/100 (${lvl}) · Raid ETA ${eta}t`;
  }
} catch(_e2) {}
meta.textContent = popTxt + 'Tick ' + tick + line + terrLine + threatLine;
};

// v103: Persistent What-now box (belief rail). One CTA, no thinking.
window.__ui_village_renderWhatNow = function __ui_village_renderWhatNow(status){
  const box = window.__AURION_$('aurionWhatNow');
  if (!box) return;
  const d = status && typeof status === 'object' ? status : {};
  const v = d.village && typeof d.village === 'object' ? d.village : {};
  const b = (v.buildings && typeof v.buildings === 'object') ? v.buildings : {};

  const hasVillage = hasVillageFromStatus(d);
  const qVillage = hasQuestCompleted(d, 'qB4_found_village') || hasVillage;
  const qScout = hasQuestCompleted(d, 'qB4_scout_tile') || hasQuestCompleted(d, 'qB4_first_scout') || false;
  const farm1 = Number(b.farm || 0) >= 1;

  let cta = {label:'Create village', action:'betaStartNewWorld'};
  if (!qVillage) cta = {label:'Create village', action:'betaStartNewWorld'};
  else if (!qScout) cta = {label:'Scout nearby', action:'scoutNearby'};
  else if (!farm1) cta = {label:'Upgrade Farm', action:'upgradeFarm'};
  else {
    // If pressure is high, give player a clear defensive next step.
    let tNow = 0;
    try {
      const hd = (window.__lastThreat && typeof window.__lastThreat === 'object') ? window.__lastThreat : null;
      if (hd && String(hd.schema||'') === 'threat_summary_v1') tNow = Math.floor(Number(hd.threat || 0));
    } catch(_e) {}
    if (tNow >= 60) cta = {label:'Patrol (reduce Threat)', action:'patrolThreat'};
    else cta = {label:'Claim reward', action:'claimReward'};
  }

  box.style.display = '';
  box.innerHTML = `
    <div class="t">What now</div>
    <div class="belief" id="ui_belief_line" style="margin:6px 0 10px; font-size:12px; opacity:.85;">Loading last event…</div>
    <div class="step ${qVillage ? 'done' : ''}"><span class="k">1</span><span class="v">Create village</span><span class="m">${qVillage ? '✓' : ''}</span></div>
    <div class="step ${qScout ? 'done' : ''}"><span class="k">2</span><span class="v">Scout a tile</span><span class="m">${qScout ? '✓' : ''}</span></div>
    <div class="step ${farm1 ? 'done' : ''}"><span class="k">3</span><span class="v">Build/Upgrade Farm</span><span class="m">${farm1 ? '✓' : ''}</span></div>
    <div class="step"><span class="k">4</span><span class="v">Claim reward</span><span class="m"></span></div>
    <div class="actions">
      <button data-ui-whatnow-action="${cta.action}">${escapeHtml(cta.label)}</button>
      <button data-ui-whatnow-action="refreshAll" style="background:rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.12);">Refresh</button>
    </div>
  `;

  // Player-facing belief one-liner (best-effort, read-only).
  try {
    const el = box.querySelector ? box.querySelector('#ui_belief_line') : null;
    if (el && typeof window.apiGet === 'function') {
      Promise.resolve(window.apiGet('/api/game/belief/summary')).then((obj) => {
        if (!el) return;
        if (!obj || typeof obj !== 'object') { el.textContent = 'Last event: (unavailable)'; return; }
        if ((obj.ok === false)) { el.textContent = 'Last event: (not ready)'; return; }
        const combat = (obj.combat && typeof obj.combat === 'object') ? obj.combat : null;
        const winner = combat ? String(combat.winner || 'UNKNOWN') : 'UNKNOWN';
        const loot = combat ? Number(combat.loot_total || 0) : 0;
        const next = String(obj.next_objective || obj.next || '');
        const msg = `Last event: ${winner} / Loot: ${Math.floor(loot)} / Next: ${next}`.trim();
        el.textContent = msg.length > 0 ? msg : 'Last event: (empty)';
      }).catch((_e) => {
        if (el) el.textContent = 'Last event: (unavailable)';
      });
    }
  } catch(_e) {}

};

(function(){
  function onClick(e){
    const btn = e.target && e.target.closest ? e.target.closest('button[data-ui-whatnow-action]') : null;
    if (!btn) return;
    const act = String(btn.getAttribute('data-ui-whatnow-action') || '');
    if (!act) return;

    if (act === 'betaStartNewWorld') {
      try { if (typeof window.betaStartNewWorld === 'function') window.betaStartNewWorld(); } catch(_e) {}
      return;
    }
    if (act === 'gotoMap') {
      try { if (typeof window.travianTab === 'function') window.travianTab('map'); } catch(_e) {}
      return;
    }
    if (act === 'scoutNearby') {
      try { if (typeof window.__ui_village_scoutNearby === 'function') window.__ui_village_scoutNearby(); } catch(_e) {}
      return;
    }
    if (act === 'claimReward') {
      try { if (typeof window.__ui_village_claimFirstReward === 'function') window.__ui_village_claimFirstReward(); } catch(_e) {}
      return;
    }
    if (act === 'upgradeFarm') {
      try { if (typeof window.__ui_village_openBuildPopup === 'function') window.__ui_village_openBuildPopup('farm', false); } catch(_e) {}
      return;
    }
    if (act === 'patrolThreat') {
      try { if (typeof window.__ui_threat_patrol === 'function') window.__ui_threat_patrol(); } catch(_e) {}
      return;
    }
    if (act === 'refreshAll') {
      try { if (typeof window.refreshAll === 'function') window.refreshAll(); } catch(_e) {}
      return;
    }
  }

  window.addEventListener('DOMContentLoaded', function(){
    const box = window.__AURION_$('aurionWhatNow');
    if (!box) return;
    if (box.__aurionWhatNowBound) return;
    box.__aurionWhatNowBound = true;
    box.addEventListener('click', onClick);
  });
})();


// v159: Patrol Threat (defensive action) CTA.
if (typeof window.__ui_threat_patrol !== 'function') {
  window.__ui_threat_patrol = async function __ui_threat_patrol(){
    try {
      const pid = (typeof window.uiGetPlayerId === 'function') ? window.uiGetPlayerId() : (typeof window.playerId === 'function' ? window.playerId() : '');
      const player = String(pid || '').trim();
      if (!player) {
        try { if (typeof window.betaToast === 'function') window.betaToast('No player selected.'); } catch(_e) {}
        return;
      }
      const st = (window.__lastStatus && typeof window.__lastStatus === 'object') ? window.__lastStatus : {};
      const vid = String(st.village_id || (st.village && st.village.id) || '').trim();
      if (!vid) {
        try { if (typeof window.betaToast === 'function') window.betaToast('No village found.'); } catch(_e) {}
        return;
      }
      const req = (typeof window.reqId === 'function') ? window.reqId('patrol') : 'patrol';
      const r = (typeof window.apiPost === 'function')
        ? await window.apiPost('/api/game/command', {player_id: player, type: 'PATROL', payload: {village_id: vid}, client_request_id: req})
        : null;
      try { if (typeof window.show === 'function') window.show('statusOut', r); } catch(_e2) {}
      try { if (typeof window.betaToast === 'function') window.betaToast('Patrol completed. Threat reduced.'); } catch(_e3) {}
      try { if (typeof window.refreshAll === 'function') window.refreshAll(); } catch(_e4) {}
    } catch (_e) {
      try { if (typeof window.betaToast === 'function') window.betaToast('Patrol failed.'); } catch(_e2) {}
    }
  };
}


// v95: Click-to-focus on village scene nodes.
// - single click: scroll build board + highlight the card
// - double click: attempt upgrade
(function(){
  let last = {t:0, k:''};
  function nowMs(){ return (typeof performance !== 'undefined' && performance.now) ? performance.now() : 0; }
  function onClick(e){
    const node = e.target && e.target.closest ? e.target.closest('.aurionBNode') : null;
    if (!node) return;
    const key = String(node.dataset.bld || '');
    if (!key) return;

    const t = nowMs();
    const isDbl = (last.k === key) && (t - last.t < 420);
    last = {t, k:key};

    const board = window.__AURION_$('aurionBuildBoard');
    if (board) {
      try { board.scrollIntoView({behavior:'smooth', block:'start'}); } catch(_e) {}
      try {
        board.querySelectorAll('.aurionBuildCard').forEach(c=>{
          c.style.outline = (String(c.dataset.bld||'') === key) ? '2px solid rgba(251,191,36,.45)' : 'none';
        });
      } catch(_e) {}
    }

    // Single-click always opens the build popup (menu). Double click triggers immediate upgrade.
    try { if (typeof window.__ui_village_openBuildPopup === 'function') window.__ui_village_openBuildPopup(key, false); } catch(_e) {}

    if (isDbl) {
      try { if (typeof window.abQuickBuild === 'function') window.abQuickBuild(key); } catch(_e) {}
    }
  }
  window.addEventListener('DOMContentLoaded', function(){
    const s = window.__AURION_$('aurionVillageScene');
    if (!s) return;
    if (s.__aurionNodeClickBound) return;
    s.__aurionNodeClickBound = true;
    s.addEventListener('click', onClick);
  });
})();

// Render Spell Lab (Alchemy) in Village tab (map-first, non-intrusive)
window.__ui_village_renderSpellLab = function __ui_village_renderSpellLab(status) {
  const box = window.__AURION_$('spellLabBox');
  const sel = window.__AURION_$('spellLabRecipe');
  const detail = window.__AURION_$('spellLabRecipeDetail');
  const sbBox = window.__AURION_$('spellLabSpellbook');
  const bsBox = window.__AURION_$('spellLabBattleSpells');
  const btn = window.__AURION_$('spellLabCombineBtn');
  if (!box || !sel || !detail || !btn || !sbBox || !bsBox) return;

  const st = status && typeof status === 'object' ? status : {};
  const hero = (st.hero && typeof st.hero === 'object') ? st.hero : {};
  const hid = String(hero.id || hero.hero_id || '').trim();
  const invCounts = (hero.inventory_counts && typeof hero.inventory_counts === 'object') ? hero.inventory_counts : {};
  const magic = (st.magic && typeof st.magic === 'object') ? st.magic : {};
  const recs = (magic.alchemy_recipes && typeof magic.alchemy_recipes === 'object') ? magic.alchemy_recipes : {};
  const battleSpells = (magic.battle_spells && typeof magic.battle_spells === 'object') ? magic.battle_spells : {};
  const spellbook = Array.isArray(hero.spellbook) ? hero.spellbook.map(x=>String(x||'').trim()).filter(Boolean) : [];

  const keys = Object.keys(recs || {}).sort((a, b) => String(a).localeCompare(String(b)));
  if (!hid || keys.length === 0) {
    box.style.display = 'none';
    return;
  }
  box.style.display = '';

  // Spellbook (learned spells) + quick hints for unlock items
  try {
    const sb = spellbook.slice(0).sort((a,b)=>String(a).localeCompare(String(b)));
    const invKeys = Object.keys(invCounts).sort((a,b)=>String(a).localeCompare(String(b)));
    const ownedScrolls = [];
    const ownedStaffs = [];
    for (const k of invKeys) {
      if (k.startsWith('scroll:')) ownedScrolls.push(`${k.substring(7)}×${Number(invCounts[k]||0)}`);
      if (k.startsWith('staff:')) ownedStaffs.push(`${k.substring(6)}×${Number(invCounts[k]||0)}`);
    }
    const parts = [];
    parts.push(`<b>Spellbook</b>: ${sb.length ? escapeHtml(sb.join(', ')) : '(none)'}`);
    if (ownedScrolls.length) parts.push(`<b>Scrolls</b>: ${escapeHtml(ownedScrolls.join(', '))}`);
    if (ownedStaffs.length) parts.push(`<b>Staffs</b>: ${escapeHtml(ownedStaffs.join(', '))}`);
    sbBox.innerHTML = parts.join('<br/>');
  } catch (e) {
    sbBox.textContent = '';
  }

  // Battle spells unlock status (replay-first combat menus)
  try {
    const keysB = Object.keys(battleSpells||{}).sort((a,b)=>String(a).localeCompare(String(b)));
    if (!keysB.length) {
      bsBox.innerHTML = '<b>Battle spells</b>: (none)';
    } else {
      // Map required_item -> recipe_key if any recipe outputs it
      const recipeByOut = {};
      for (const rk of Object.keys(recs||{})) {
        const spec = recs[rk] || {};
        const out = String(spec.out_scroll || '').trim();
        if (out) recipeByOut[out] = String(rk);
      }
      const unlocked = [];
      const locked = [];

      const _sourceHintsForInputs = function _sourceHintsForInputs(inputKeys) {
        // Deterministic, non-invasive hints (player-facing). Keep it generic.
        // We do not hardcode exact drop tables here.
        const keysS = Array.isArray(inputKeys) ? inputKeys.slice(0) : [];
        keysS.sort((a,b)=>String(a).localeCompare(String(b)));
        const hints = new Set();
        // Default sources
        hints.add('Expeditions');
        hints.add('Dungeons');
        // If recipe uses war-like salvage naming, also hint PvP.
        for (const k of keysS) {
          const s = String(k||'');
          if (s.includes('war') || s.includes('banner') || s.includes('blood') || s.includes('skull')) {
            hints.add('PvP');
          }
        }
        return Array.from(hints).sort((a,b)=>String(a).localeCompare(String(b)));
      };
      for (const k of keysB) {
        const cfg = battleSpells[k] || {};
        const req = String(cfg.requires_item || '').trim();
        if (!req) { unlocked.push(`${k}`); continue; }
        const have = Number(invCounts[`scroll:${req}`]||0) + Number(invCounts[`staff:${req}`]||0) + Number(invCounts[`item:${req}`]||0);
        if (have > 0) {
          unlocked.push(`${k}`);
        } else {
          const rk = recipeByOut[req] ? String(recipeByOut[req]) : '';
          let extra = '';
          if (rk && recs && recs[rk] && typeof recs[rk] === 'object') {
            const spec2 = recs[rk] || {};
            const inputs2 = (spec2.inputs && typeof spec2.inputs === 'object') ? spec2.inputs : {};
            const inputKeys = Object.keys(inputs2).sort((a,b)=>String(a).localeCompare(String(b)));
            const parts2 = [];
            for (const ik of inputKeys) {
              const need2 = Number(inputs2[ik]||0);
              const have2 = Number(invCounts[`salvage:${ik}`]||0);
              parts2.push(`${ik} ${have2}/${need2}`);
            }
            const src = _sourceHintsForInputs(inputKeys);
            extra = ` via ${rk}; inputs: ${parts2.join(', ')}; sources: ${src.join('/')}`;
          } else if (rk) {
            extra = ` via ${rk}`;
          }
          locked.push(`${k} (need ${req}${extra})`);
        }
      }
      let html = `<b>Battle spells</b>: `;
      html += unlocked.length ? escapeHtml(unlocked.join(', ')) : '(none unlocked)';
      if (locked.length) {
        html += `<br/><span style="opacity:.85;"><b>Locked</b>: ${escapeHtml(locked.join(', '))}</span>`;
      }
      bsBox.innerHTML = html;
    }
  } catch (e) {
    bsBox.textContent = '';
  }

  // Populate select if empty or mismatched
  const existing = Array.from(sel.options || []).map(o => String(o.value || ''));
  const needsRebuild = existing.length !== (keys.length + 1) || existing[0] !== '';
  if (needsRebuild) {
    sel.innerHTML = '';
    const opt0 = document.createElement('option');
    opt0.value = '';
    opt0.textContent = 'Select recipe';
    sel.appendChild(opt0);
    for (const k of keys) {
      const opt = document.createElement('option');
      opt.value = String(k);
      const spec = recs[k] || {};
      const outScroll = String(spec.out_scroll || '');
      const learn = String(spec.learn_spell || '');
      opt.textContent = `${k} → ${outScroll}${learn ? ` (+${learn})` : ''}`;
      sel.appendChild(opt);
    }
  }

  const rk = String(sel.value || '').trim();
  if (!rk || !(rk in recs)) {
    detail.textContent = 'Pick a recipe. Requires salvage items in hero inventory.';
    btn.disabled = true;
    return;
  }
  const spec = recs[rk] || {};
  const inputs = (spec.inputs && typeof spec.inputs === 'object') ? spec.inputs : {};
  const lines = [];
  let ok = true;
  const _sortedInputKeys = Object.keys(inputs).sort((a,b)=>String(a).localeCompare(String(b)));
  for (const ik of _sortedInputKeys) {
    const need = Number(inputs[ik] || 0);
    const have = Number(invCounts[`salvage:${ik}`] || 0);
    lines.push(`${ik}: ${have}/${need}`);
    if (have < need) ok = false;
  }
  // Deterministic generic hints (do not hardcode exact drop tables here).
  const srcHints = (function(){
    const hints = new Set();
    hints.add('Expeditions');
    hints.add('Dungeons');
    for (const k of _sortedInputKeys) {
      const s = String(k||'');
      if (s.includes('war') || s.includes('banner') || s.includes('blood') || s.includes('skull')) {
        hints.add('PvP');
      }
    }
    return Array.from(hints).sort((a,b)=>String(a).localeCompare(String(b)));
  })();
  const outScroll = String(spec.out_scroll || '');
  const learn = String(spec.learn_spell || '');
  const srcTxt = srcHints.length ? ` | Sources: ${srcHints.join('/')}` : '';
  detail.textContent = `Inputs: ${lines.join(' • ')} → scroll ${outScroll}${learn ? `, learn ${learn}` : ''}${srcTxt}`;
  btn.disabled = !ok;
};

// Combine selected alchemy recipe (uses ALCHEMY_COMBINE)
window.spellLabCombine = async function spellLabCombine() {
  const out = window.__AURION_$('spellLabOut');
  const sel = window.__AURION_$('spellLabRecipe');
  if (!out || !sel) return;
  if (typeof window._isWorldHardBlocked === 'function' && window._isWorldHardBlocked()) {
    out.textContent = '(World frozen)';
    return;
  }
  const st = window.__lastStatus || {};
  const hero = (st.hero && typeof st.hero === 'object') ? st.hero : {};
  const hid = String(hero.id || hero.hero_id || '').trim();
  const rk = String(sel.value || '').trim();
  if (!hid || !rk) {
    out.textContent = 'Missing hero_id or recipe.';
    return;
  }
  try {
    const pid = (typeof playerId === 'function') ? playerId() : '';
    const body = {
      player_id: pid,
      client_request_id: (typeof reqId === 'function') ? reqId('alchemy_lab') : 'alchemy_lab',
      type: 'ALCHEMY_COMBINE',
      payload: { hero_id: hid, recipe_key: rk }
    };
    const r = await apiPost('/api/game/command', body);
    show('spellLabOut', r);
    try {
      const next = window.__AURION_$('spellLabNext');
      if (next) {
        next.style.display = 'flex';
      }
    } catch(e) {}
    setTimeout(() => { try { refreshAll(); } catch(e) {} }, 250);
  } catch(e) {
    out.textContent = 'Alchemy failed.';
    try { betaToast('Alchemy failed'); } catch(e2) {}
  }
};

// Spell Lab CTA: jump back to the map (play) so player can use newly unlocked spell.
window.__ui_spelllab_goFight = function __ui_spelllab_goFight() {
  try {
    // Prefer play tab.
    if (typeof travianTab === 'function') {
      travianTab('play');
    }
    // Optional centering already exists in map module.
    if (typeof window.__ui_map_centerOnOwnVillage === 'function') {
      window.__ui_map_centerOnOwnVillage();
    }
  } catch (e) {}
};

// Render Armory (Unit Gear) in Village tab: blueprints -> craft -> equip villagers.
window.__ui_village_renderArmory = function __ui_village_renderArmory(status) {
  const box = window.__AURION_$('armoryBox');
  const out = window.__AURION_$('armoryOut');
  if (!box || !out) return;

  const st = status && typeof status === 'object' ? status : {};
  const crafting = (st.crafting && typeof st.crafting === 'object') ? st.crafting : {};
  const recs = (crafting.unitgear_recipes && typeof crafting.unitgear_recipes === 'object') ? crafting.unitgear_recipes : {};
  const fungible = (st.items_fungible && typeof st.items_fungible === 'object') ? st.items_fungible : {};
  const v = (st.village && typeof st.village === 'object') ? st.village : {};
  const buildings = (v.buildings && typeof v.buildings === 'object') ? v.buildings : {};
  const resources = (v.resources && typeof v.resources === 'object') ? v.resources : {};
  const unitgearOwned = (st.unitgear_owned && typeof st.unitgear_owned === 'object') ? st.unitgear_owned : {};

  // Player-owned unit blueprints (bp/unit_*) gate crafting.
  const ownedBps = [];
  for (const k of Object.keys(fungible).sort((a,b)=>String(a).localeCompare(String(b)))) {
    const key = String(k||'');
    if (!key.startsWith('bp/unit_')) continue;
    const qty = Number(fungible[key] || 0);
    if (qty > 0) ownedBps.push({id: key, qty: qty});
  }

  // If no recipes or no village, hide the box.
  const hasRecipes = Object.keys(recs).length > 0;
  const vid = (v.id || st.village_id) ? String(v.id || st.village_id) : '';
  if (!hasRecipes || !vid) {
    box.style.display = 'none';
    return;
  }
  box.style.display = '';

  const workshop = Number(buildings.workshop || 0);
  let html = '';

  // Blueprint selector
  html += '<div class="small" style="opacity:.9;">';
  html += '<div><b>Workshop</b>: level ' + escapeHtml(String(workshop)) + ' ' + (workshop >= 1 ? '' : '<span style="color:#ff7b72;">(build workshop first)</span>') + '</div>' ;
  html += '</div>';

  html += '<div class="row" style="flex-wrap:wrap; gap:6px; margin-top:6px;">';
  html += '<select id="armoryBpSel" style="min-width:260px;">';
  if (!ownedBps.length) {
    html += '<option value="">(no unit blueprints yet)</option>';
  } else {
    html += '<option value="">Choose blueprint…</option>';
    for (const it of ownedBps) {
      const rid = it.id;
      const rec = recs[rid];
      const outId = (rec && typeof rec === 'object') ? String(rec.output_item_id || '') : '';
      const label = outId ? `${outId}  [${rid}]  ×${it.qty}` : `${rid} ×${it.qty}`;
    html += '<option value="' + escapeHtml(rid) + '">' + escapeHtml(label) + '</option>';
    }
  }
  html += '</select>';
  html += '<input id="armoryCraftQty" placeholder="qty" style="width:90px;" value="1" />';
  html += '<button data-ui-village-action="craftUnitGear">Craft</button>';
  html += '<span id="armoryCraftMsg" class="small" style="opacity:.85;"></span>';
  html += '</div>';
  html += '<div id="armoryRecipeDetail" class="small" style="margin-top:6px; opacity:.95;"></div>';

  // Equip villagers mini-form (unitgear -> militia_gear)
  const ownedUgKeys = Object.keys(unitgearOwned).sort((a,b)=>String(a).localeCompare(String(b)));
  html += '<div style="margin-top:10px; border-top:1px solid rgba(255,255,255,.12); padding-top:8px;">';
  html += '<b>Equip villagers</b><div class="small" style="opacity:.85; margin-top:2px;">Turns unit gear into real troops (used in battles & replays).</div>';
  html += '<div class="row" style="flex-wrap:wrap; gap:6px; margin-top:6px;">';
  html += '<select id="armoryEquipUnitgearSel" style="min-width:240px;">';
  html += '<option value="">Choose unitgear…</option>';
  for (const uk of ownedUgKeys) {
    const qty = Number(unitgearOwned[uk] || 0);
    if (qty <= 0) continue;
	    html += '<option value="' + escapeHtml(uk) + '">' + escapeHtml(uk) + ' ×' + escapeHtml(String(qty)) + '</option>';
  }
  html += '</select>';
  html += '<input id="armoryEquipCount" placeholder="count" style="width:110px;" />';
  html += '<button data-ui-village-action="armoryEquipVillagers">Equip</button>';
  html += '<span id="armoryEquipMsg" class="small" style="opacity:.85;"></span>';
  html += '</div>';
  html += '</div>';

  // Hint for players without blueprints.
  if (!ownedBps.length) {
    html += '<div class="small" style="margin-top:8px; opacity:.85;">Get unit blueprints from: Dungeons / Expeditions / PvP loot.</div>';
  }

  out.innerHTML = html;

  // Render recipe detail for current selection.
  const sel = window.__AURION_$('armoryBpSel');
  const det = window.__AURION_$('armoryRecipeDetail');
  const _renderDetail = function(){
    if (!sel || !det) return;
    const bp = String(sel.value || '').trim();
    if (!bp) { det.textContent = ''; return; }
    const spec = recs[bp];
    if (!spec || typeof spec !== 'object') { det.textContent = 'Recipe not found.'; return; }
    const inputs = (spec.inputs && typeof spec.inputs === 'object') ? spec.inputs : {};
    const reqBld = (spec.requires_building && typeof spec.requires_building === 'object') ? spec.requires_building : {};
    const outId = String(spec.output_item_id || '');
    const qty = Number(spec.output_qty || 1);
    const lines = [];
    const inKeys = Object.keys(inputs).sort((a,b)=>String(a).localeCompare(String(b)));
    for (const k of inKeys) {
      const need = Number(inputs[k] || 0);
      const have = Number(resources[k] || 0);
      const ok = have >= need;
      lines.push(`${k} ${have}/${need}${ok ? '' : ' (need)'}`);
    }
    const bReqKeys = Object.keys(reqBld).sort((a,b)=>String(a).localeCompare(String(b)));
    const bReq = bReqKeys.map(k => `${k} ${Number(buildings[k]||0)}/${Number(reqBld[k]||0)}`).join(', ');
    det.textContent = `${lines.join(' • ')} → ${outId}×${qty}${bReq ? ' | Requires: ' + bReq : ''}`;
  };
  try { _renderDetail(); } catch (e) {}
  if (sel && !sel.__armoryBound) {
    sel.__armoryBound = true;
    sel.addEventListener('change', () => { try { _renderDetail(); } catch (e) {} });
  }
};

// Craft selected unit gear blueprint (truth command CRAFT_UNIT_GEAR).
window.__ui_village_craftUnitGear = async function craftUnitGear(){
  const msg = window.__AURION_$('armoryCraftMsg');
  try {
    const st = window.__lastStatus || {};
    const v = (st.village && typeof st.village === 'object') ? st.village : {};
    const vid = (v.id || st.village_id) ? String(v.id || st.village_id) : '';
    const sel = window.__AURION_$('armoryBpSel');
    const qtyEl = window.__AURION_$('armoryCraftQty');
    const bp_id = sel ? String(sel.value || '').trim() : '';
    const qty = qtyEl ? parseInt(String(qtyEl.value || '1').trim(), 10) : 1;
    if (msg) msg.textContent = '';
    if (!vid) { if (msg) msg.textContent = 'missing village'; return; }
    if (!bp_id) { if (msg) msg.textContent = 'choose blueprint'; return; }
    if (!qty || qty <= 0) { if (msg) msg.textContent = 'bad qty'; return; }
    const pid = (typeof playerId === 'function') ? playerId() : '';
    if (!pid) { if (msg) msg.textContent = 'missing player'; return; }
    if (typeof apiPost !== 'function') { if (msg) msg.textContent = 'apiPost missing'; return; }
    const crid = (typeof reqId === 'function')
      ? reqId('craft_unitgear_'+bp_id+'_'+String(qty))
      : ('craft_unitgear_'+String(pid||'')+'_'+bp_id+'_'+String(qty));
    if (msg) msg.textContent = 'crafting...';
    const r = await apiPost('/api/game/command', {player_id: pid, type: 'CRAFT_UNIT_GEAR', payload: {village_id: vid, blueprint_id: bp_id, quantity: qty}, client_request_id: crid});
    if (r && r.ok && r.data && r.data.applied) {
      if (msg) msg.textContent = 'done';
      try { if (typeof refreshAll === 'function') refreshAll(); } catch (e) {}
      return;
    }
    const detail = (r && r.data) ? JSON.stringify(r.data) : 'failed';
    if (msg) msg.textContent = 'failed: ' + detail;
  } catch (e) {
    try { if (msg) msg.textContent = 'failed'; } catch (e2) {}
  }
};

// Equip villagers from Armory form (truth command EQUIP_VILLAGERS).
window.__ui_village_armoryEquipVillagers = async function armoryEquipVillagers(){
  const msg = window.__AURION_$('armoryEquipMsg');
  try {
    const st = window.__lastStatus || {};
    const v = (st.village && typeof st.village === 'object') ? st.village : {};
    const vid = (v.id || st.village_id) ? String(v.id || st.village_id) : '';
    const sel = window.__AURION_$('armoryEquipUnitgearSel');
    const cntEl = window.__AURION_$('armoryEquipCount');
    const unitgear_id = sel ? String(sel.value || '').trim() : '';
    const count = cntEl ? parseInt(String(cntEl.value || '').trim(), 10) : 0;
    if (msg) msg.textContent = '';
    if (!vid) { if (msg) msg.textContent = 'missing village'; return; }
    if (!unitgear_id) { if (msg) msg.textContent = 'choose unitgear'; return; }
    if (!count || count <= 0) { if (msg) msg.textContent = 'bad count'; return; }
    const pid = (typeof playerId === 'function') ? playerId() : '';
    if (!pid) { if (msg) msg.textContent = 'missing player'; return; }
    if (typeof apiPost !== 'function') { if (msg) msg.textContent = 'apiPost missing'; return; }
    const crid = (typeof reqId === 'function')
      ? reqId('equip_villagers_armory_'+unitgear_id+'_'+String(count))
      : ('equip_villagers_armory_'+String(pid||'')+'_'+unitgear_id+'_'+String(count));
    if (msg) msg.textContent = 'equipping...';
    const r = await apiPost('/api/game/command', {player_id: pid, type: 'EQUIP_VILLAGERS', payload: {village_id: vid, unitgear_id: unitgear_id, count: count}, client_request_id: crid});
    if (r && r.ok && r.data && r.data.applied) {
      if (msg) msg.textContent = 'done';
      try { if (typeof refreshAll === 'function') refreshAll(); } catch (e) {}
      return;
    }
    const detail = (r && r.data) ? JSON.stringify(r.data) : 'failed';
    if (msg) msg.textContent = 'failed: ' + detail;
  } catch (e) {
    try { if (msg) msg.textContent = 'failed'; } catch (e2) {}
  }
};

// Save defender tactic into truth (players.json) so the defending player has a real default.
window.__ui_village_saveDefaultDefenseTactic = async function saveDefaultDefenseTactic(){
  try {
    const sel = window.__AURION_$('villageDefaultDefenseTactic');
    const msg = window.__AURION_$('villageDefaultDefenseTacticMsg');
    const tactic = sel ? String(sel.value || '').trim() : '';
    try { window.localStorage.setItem('aurion.default_defense_tactic', tactic); } catch (e) {}
    if (msg) { msg.textContent = 'saving...'; }
    const pid = (typeof playerId === 'function') ? playerId() : '';
    if (!pid) { if (msg) msg.textContent = 'missing player'; return; }
    if (typeof apiPost !== 'function') { if (msg) msg.textContent = 'apiPost missing'; return; }
    const crid = (typeof reqId === 'function')
      ? reqId('set_def_tac_'+String(tactic||'default'))
      : ('set_def_tac_'+String(pid||'')+'_'+String(tactic||'default'));
    const r = await apiPost('/api/game/command', {player_id: pid, type: 'SET_DEFAULT_DEFENSE_TACTIC', payload: {tactic: tactic}, client_request_id: crid});
    if (r && r.ok) {
      if (msg) msg.textContent = 'saved';
      try { if (typeof refreshAll === 'function') refreshAll(); } catch (e) {}
      return;
    }
    const detail = (r && r.data) ? JSON.stringify(r.data) : 'failed';
    if (msg) msg.textContent = 'failed: ' + detail;
  } catch (e) {
    try {
      const msg = window.__AURION_$('villageDefaultDefenseTacticMsg');
      if (msg) msg.textContent = 'failed';
    } catch (e2) {}
  }
};

// UI modules must not emit inline onclick. Centralized event delegation.
if (!window.__ui_village_action_listener_added) {
  window.__ui_village_action_listener_added = true;
  document.addEventListener('click', (ev) => {
    try {
      const t = ev.target;
      if (!t || typeof t.closest !== 'function') return;
      const btn = t.closest('button[data-ui-village-action]');
      if (!btn) return;
      const action = String(btn.getAttribute('data-ui-village-action') || '').trim();
      if (!action) return;
      ev.preventDefault();
      ev.stopPropagation();
      const ds = btn.dataset || {};
      if (action === 'buildUpgrade') {
        if (typeof window.build === 'function') window.build(String(ds.building || ''));
        return;
      }
      if (action === 'abQuickBuild') {
        if (typeof window.abQuickBuild === 'function') window.abQuickBuild(String(ds.building || ''));
        return;
      }
      if (action === 'refreshVillageHome') {
        if (typeof window.loadVillageHome === 'function') window.loadVillageHome();
        else if (typeof window.refreshAll === 'function') window.refreshAll();
        return;
      }
      if (action === 'closeBuildPopup') {
        const popup = window.__AURION_$('aurionBuildPopup');
        if (popup && popup.style) popup.style.display = 'none';
        return;
      }
      if (action === 'equipVillagers') {
        if (typeof window.__ui_village_equipVillagers === 'function') window.__ui_village_equipVillagers();
        return;
      }
      if (action === 'craftUnitGear') {
        if (typeof window.__ui_village_craftUnitGear === 'function') window.__ui_village_craftUnitGear();
        return;
      }
      if (action === 'armoryEquipVillagers') {
        if (typeof window.__ui_village_armoryEquipVillagers === 'function') window.__ui_village_armoryEquipVillagers();
        return;
      }
      if (action === 'openSection') {
        if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection(String(ds.section || ''));
        return;
      }
      if (action === 'gotoRec') {
        const tgt = String(ds.target || '');
        if (tgt === 'spell_lab') {
          if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('spellLabBox');
          return;
        }
        if (tgt === 'armory') {
          if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('armoryBox');
          return;
        }
        if (tgt === 'inventory') {
          if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('inventoryBox');
          return;
        }
        // default: back to map
        if (typeof travianTab === 'function') travianTab('map');
        return;
      }
      if (action === 'recAction') {
        const ra = String(ds.recAction || ds.recActionId || ds.rec_action || ds.recAction || btn.getAttribute('data-rec-action') || '').trim();
        const recipeKey = String(ds.recipeKey || ds.recipe_key || btn.getAttribute('data-recipe-key') || '').trim();
        const bpId = String(ds.blueprintId || ds.blueprint_id || btn.getAttribute('data-blueprint-id') || '').trim();
        const qtyS = String(ds.quantity || btn.getAttribute('data-quantity') || '').trim();
        const mode = String(ds.mode || btn.getAttribute('data-mode') || '').trim();

        // Navigation-only actions
        if (ra === 'open_spell_lab') { if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('spellLabBox'); return; }
        if (ra === 'open_armory') { if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('armoryBox'); return; }
        if (ra === 'open_inventory') { if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('inventoryBox'); return; }
        if (ra === 'open_map' || ra === 'go_pve' || ra === 'go_fight') {
          if (typeof travianTab === 'function') travianTab('map');
          return;
        }

        // Spell Lab combine
        if (ra === 'combine') {
          if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('spellLabBox');
          try {
            const sel = (typeof window.__AURION_$ === 'function') ? window.__AURION_$('spellLabRecipe') : document.getElementById('spellLabRecipe');
            if (sel && recipeKey) sel.value = recipeKey;
            if (typeof window.updateSpellLabRecipe === 'function') window.updateSpellLabRecipe();
          } catch (e) {}
          if (typeof window.spellLabCombine === 'function') window.spellLabCombine();
          return;
        }

        // Armory craft
        if (ra === 'craft') {
          if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('armoryBox');
          try {
            const sel = (typeof window.__AURION_$ === 'function') ? window.__AURION_$('armoryBpSel') : document.getElementById('armoryBpSel');
            const qel = (typeof window.__AURION_$ === 'function') ? window.__AURION_$('armoryCraftQty') : document.getElementById('armoryCraftQty');
            if (sel && bpId) sel.value = bpId;
            if (qel && qtyS) qel.value = String(qtyS);
            // Detail panel will refresh on next status refresh / select change.
          } catch (e) {}
          if (typeof window.__ui_village_craftUnitGear === 'function') window.__ui_village_craftUnitGear();
          return;
        }

        // Equip villagers prompt
        if (ra === 'equip') {
          if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('armoryBox');
          if (mode === 'equip') {
            if (typeof window.__ui_village_armoryEquipVillagers === 'function') window.__ui_village_armoryEquipVillagers();
            return;
          }
          if (typeof window.__ui_village_equipVillagers === 'function') window.__ui_village_equipVillagers();
          return;
        }

        // default fallback
        if (typeof travianTab === 'function') travianTab('map');
        return;
      }
      if (action === 'toggleAdvanced') {
        if (typeof window.__ui_toggleAdvancedMode === 'function') window.__ui_toggleAdvancedMode();
        return;
      }
      if (action === 'openMore') {
        // Allow callers to set contextual mode before opening the panel.
        try {
          if (String(ds.kind || '') === 'market') {
            const mm = String(ds.marketMode || ds.market_mode || '');
            if (mm) window.__ui_market_mode = mm;
          }
        } catch (e) {}
        if (typeof window.__ui_map_openMorePanel === 'function') {
          window.__ui_map_openMorePanel(String(ds.kind || ''));
          return;
        }
        if (typeof travianTab === 'function') travianTab('more');
        return;
      }
      if (action === 'saveDefaultDefenseTactic') {
        if (typeof window.__ui_village_saveDefaultDefenseTactic === 'function') window.__ui_village_saveDefaultDefenseTactic();
        return;
      }
      if (action === 'openReports') {
        if (typeof window.loadReports === 'function') window.loadReports(false);
        return;
      }
      if (action === 'openReplay') {
        try {
          const rid = String(ds.replay || ds.reportId || ds.report_id || '');
          try { window.localStorage.setItem('aurion_replay_watched_any', '1'); } catch (e) {}
          const el = (typeof window.__AURION_$ === 'function') ? window.__AURION_$('replayId') : document.getElementById('replayId');
          if (el) el.value = rid;
          if (typeof window.loadReplay === 'function') window.loadReplay();
        } catch (e) {}
        return;
      }
    } catch (e) {
      // UI-only
    }
  }, true);
}

// Equip villagers using unitgear items (truth command EQUIP_VILLAGERS).
window.__ui_village_equipVillagers = async function equipVillagers(){
  const msg = window.__AURION_$('villageEquipVillagersMsg');
  try {
    const st = window.__lastStatus || {};
    const vid = (st.village && (st.village.id || st.village.village_id)) ? String(st.village.id || st.village.village_id) : (st.village_id ? String(st.village_id) : '');
    const sel = window.__AURION_$('villageUnitgearSel');
    const cntEl = window.__AURION_$('villageUnitgearCount');
    const unitgear_id = sel ? String(sel.value || '').trim() : '';
    const count = cntEl ? parseInt(String(cntEl.value || '').trim(), 10) : 0;
    if (msg) msg.textContent = '';
    if (!vid) { if (msg) msg.textContent = 'missing village'; return; }
    if (!unitgear_id) { if (msg) msg.textContent = 'choose unitgear'; return; }
    if (!count || count <= 0) { if (msg) msg.textContent = 'bad count'; return; }
    const pid = (typeof playerId === 'function') ? playerId() : '';
    if (!pid) { if (msg) msg.textContent = 'missing player'; return; }
    if (typeof apiPost !== 'function') { if (msg) msg.textContent = 'apiPost missing'; return; }
    const crid = (typeof reqId === 'function')
      ? reqId('equip_villagers_'+unitgear_id+'_'+String(count))
      : ('equip_villagers_'+String(pid||'')+'_'+unitgear_id+'_'+String(count));
    if (msg) msg.textContent = 'equipping...';
    const r = await apiPost('/api/game/command', {player_id: pid, type: 'EQUIP_VILLAGERS', payload: {village_id: vid, unitgear_id: unitgear_id, count: count}, client_request_id: crid});
    if (r && r.ok && r.data && r.data.applied) {
      if (msg) msg.textContent = 'done';
      try { if (typeof refreshAll === 'function') refreshAll(); } catch (e) {}
      return;
    }
    const detail = (r && r.data) ? JSON.stringify(r.data) : 'failed';
    if (msg) msg.textContent = 'failed: ' + detail;
  } catch (e) {
    try { if (msg) msg.textContent = 'failed'; } catch (e2) {}
  }
};

// Restore selector from localStorage (UI convenience). Truth is in players.json and will be used on defend.
try {
  const v = window.localStorage.getItem('aurion.default_defense_tactic') || '';
  const sel = window.__AURION_$('villageDefaultDefenseTactic');
  if (sel && !String(sel.value||'').trim() && v) sel.value = String(v);
} catch (e) {}


// v104: What-now actions are real one-click actions (Scout / Claim) not just navigation.
if (typeof window.__ui_village_scoutNearby !== 'function') {
  window.__ui_village_scoutNearby = async function __ui_village_scoutNearby(){
    // Switch to map first.
    try { if (typeof window.travianTab === 'function') window.travianTab('map'); } catch(_e) {}

    // Ensure map is loaded (best effort).
    try { if (typeof window.loadMap === 'function') await window.loadMap(); } catch(_e) {}

    try {
      const lr = window.__ui_map_last_render;
      const tiles = (lr && Array.isArray(lr.tiles)) ? lr.tiles : [];
      const st = window.__lastStatus && typeof window.__lastStatus === 'object' ? window.__lastStatus : {};
      const v = (st.village && typeof st.village === 'object') ? st.village : {};
      const vx = Number(v.x || 0) || 0;
      const vy = Number(v.y || 0) || 0;

      const isGood = (t) => {
        if (!t || typeof t !== 'object') return false;
        if (t.claimed) return false;
        const npc = (t.village && typeof t.village === 'object' && t.village.npc) ? t.village.npc : null;
        if (npc) return false;
        if (t.poi) return false;
        return true;
      };

      let best = null;
      let bestD = 10**9;
      for (const t of tiles) {
        if (!isGood(t)) continue;
        const x = Number(t.x || 0) || 0;
        const y = Number(t.y || 0) || 0;
        const d = Math.abs(x - vx) + Math.abs(y - vy);
        if (d < bestD) { bestD = d; best = t; }
      }

      if (!best) {
        try { if (typeof window.betaToast === 'function') window.betaToast('No scoutable tile found (open Map, click a tile, then Scout).'); } catch(_e) {}
        return;
      }

      // Select tile + run scout.
      try { if (typeof window.__ui_map_onTileClick === 'function') window.__ui_map_onTileClick(best); } catch(_e) {}
      try { if (typeof window.scoutSelected === 'function') await window.scoutSelected(); } catch(_e) {}
      try { if (typeof window.refreshAll === 'function') window.refreshAll(); } catch(_e) {}
    } catch (_e) {
      try { if (typeof window.betaToast === 'function') window.betaToast('Scout failed (UI-only).'); } catch(_e2) {}
    }
  };
}

if (typeof window.__ui_village_claimFirstReward !== 'function') {
  window.__ui_village_claimFirstReward = async function __ui_village_claimFirstReward(){
    try {
      const pid = (typeof window.uiGetPlayerId === 'function') ? window.uiGetPlayerId() : (typeof window.playerId === 'function' ? window.playerId() : '');
      const player = String(pid || '').trim();
      if (!player) {
        try { if (typeof window.betaToast === 'function') window.betaToast('No player selected.'); } catch(_e) {}
        return;
      }

      const r = (typeof window.apiGet === 'function') ? await window.apiGet(`/api/game/quests?player_id=${encodeURIComponent(player)}`) : null;
      const items = (r && r.status === 200 && r.data && Array.isArray(r.data.items)) ? r.data.items : [];
      let cand = null;
      for (const q of items) {
        if (!q || typeof q !== 'object') continue;
        const done = !!q.done;
        const claimed = !!q.claimed;
        if (!done || claimed) continue;
        const qid = String(q.quest_id || '').trim();
        if (!qid) continue;
        // Prefer beta questline.
        if (qid.startsWith('qB')) { cand = qid; break; }
        if (!cand) cand = qid;
      }

      if (!cand) {
        try { if (typeof window.betaToast === 'function') window.betaToast('No reward to claim yet.'); } catch(_e) {}
        return;
      }

      if (typeof window.claimQuestReward === 'function') {
        await window.claimQuestReward(cand);
      } else if (typeof window.apiPost === 'function') {
        const req = (typeof window.reqId === 'function') ? window.reqId(`quest_${cand}`) : `quest_${cand}`;
        await window.apiPost('/api/game/quests/claim', {player_id: player, quest_id: cand, client_request_id: req});
        try { if (typeof window.refreshAll === 'function') window.refreshAll(); } catch(_e) {}
      }
    } catch (_e) {
      try { if (typeof window.betaToast === 'function') window.betaToast('Claim failed (UI-only).'); } catch(_e2) {}
    }
  };
}
