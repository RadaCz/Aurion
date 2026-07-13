"use strict";
/* ---------------- D3 SQUAD WORKSHOP (Army tab) ----------------
 * Server projections only (S.status.squad_gear + GET /api/game/squad_gear
 * what-if). The client never derives combat or economic truth: per-selection
 * attack/defense deltas are fetched from the server projection, which shares
 * one formula with the battle engine (game/mvp/squad_combat_v1.py).
 * Delegated click handlers only; all dynamic strings go through textContent.
 */

const SQUAD_WS_STATE = { selectedGear: "", quantity: 1, preview: null, loading: false };

function squadWsProjection() {
  return (S.status && S.status.squad_gear) || null;
}

function squadUnitLabel(unitType) {
  const key = "squad.unit." + String(unitType || "");
  const lbl = t(key);
  return lbl === key ? String(unitType || "") : lbl;
}

function squadRoleLabel(role) {
  const key = "squad.role." + String(role || "");
  const lbl = t(key);
  return lbl === key ? String(role || "") : lbl;
}

function squadWsChip(text, testid) {
  const span = document.createElement("span");
  span.className = "chip";
  if (testid) span.dataset.testid = testid;
  span.textContent = text;
  return span;
}

async function squadWsFetchPreview() {
  const proj = squadWsProjection();
  if (!proj || !SQUAD_WS_STATE.selectedGear) {
    SQUAD_WS_STATE.preview = null;
    return;
  }
  SQUAD_WS_STATE.loading = true;
  try {
    const qs = "player_id=" + encodeURIComponent(pid())
      + "&village_id=" + encodeURIComponent(String(proj.village_id || ""))
      + "&selected_gear=" + encodeURIComponent(SQUAD_WS_STATE.selectedGear)
      + "&quantity=" + encodeURIComponent(String(Math.max(1, SQUAD_WS_STATE.quantity)));
    SQUAD_WS_STATE.preview = await apiGet("/api/game/squad_gear?" + qs);
  } catch (_e) {
    SQUAD_WS_STATE.preview = null;
  } finally {
    SQUAD_WS_STATE.loading = false;
  }
}

async function doSquadEquip() {
  const proj = squadWsProjection();
  if (!proj || !SQUAD_WS_STATE.selectedGear || S.busy) return;
  S.busy = true;
  try {
    const r = await apiPostConfirm("/api/game/command", {
      type: "EQUIP_VILLAGERS",
      payload: {
        village_id: String(proj.village_id || ""),
        unitgear_id: SQUAD_WS_STATE.selectedGear,
        count: Math.max(1, Math.floor(Number(SQUAD_WS_STATE.quantity) || 1)),
      },
    });
    if (r && r.ok !== false) {
      toast(t("squad.equippedToast", { n: SQUAD_WS_STATE.quantity }));
      SQUAD_WS_STATE.selectedGear = "";
      SQUAD_WS_STATE.quantity = 1;
      SQUAD_WS_STATE.preview = null;
      await refresh(true);
      if (S.tab === "army" && typeof renderArmy === "function") renderArmy();
    }
  } catch (e) {
    toast(rejectReasonLabel({ reason: e.message }), true);
  } finally {
    S.busy = false;
  }
}

async function doSquadCraft(bp) {
  const proj = squadWsProjection();
  if (!proj || !bp || S.busy) return;
  S.busy = true;
  try {
    // CRAFT_UNIT_GEAR is instant (no queue — the D3 crown-jewel gate stays green).
    const r = await apiPostConfirm("/api/game/command", {
      type: "CRAFT_UNIT_GEAR",
      payload: { village_id: String(proj.village_id || ""), blueprint_id: String(bp), quantity: 1 },
    });
    if (r && r.ok !== false) {
      toast(t("squad.craftedToast"));
      await refresh(true);
      if (S.tab === "army" && typeof renderArmy === "function") renderArmy();
    }
  } catch (e) {
    toast(rejectReasonLabel({ reason: e.message }), true);
  } finally {
    S.busy = false;
  }
}

function _squadWsRerender() {
  if (S.tab === "army" && typeof renderArmy === "function") renderArmy();
}

function _squadWsClick(ev) {
  const btn = ev.target && ev.target.closest ? ev.target.closest("[data-squad-action]") : null;
  if (!btn) return;
  const action = btn.dataset.squadAction;
  const proj = squadWsProjection();
  if (action === "select") {
    const gid = String(btn.dataset.gearId || "");
    SQUAD_WS_STATE.selectedGear = (SQUAD_WS_STATE.selectedGear === gid) ? "" : gid;
    SQUAD_WS_STATE.quantity = 1;
    SQUAD_WS_STATE.preview = null;
    squadWsFetchPreview().then(_squadWsRerender);
    _squadWsRerender();
  } else if (action === "qty") {
    const delta = Math.floor(Number(btn.dataset.delta) || 0);
    const gear = ((proj && proj.available_gear) || []).find(
      (g) => g.item_id === SQUAD_WS_STATE.selectedGear);
    const maxQty = gear ? Math.max(1, Math.floor(Number(gear.quantity) || 1)) : 1;
    SQUAD_WS_STATE.quantity = Math.max(1, Math.min(maxQty, SQUAD_WS_STATE.quantity + delta));
    squadWsFetchPreview().then(_squadWsRerender);
    _squadWsRerender();
  } else if (action === "equip") {
    doSquadEquip();
  } else if (action === "craft") {
    doSquadCraft(btn.dataset.bp);
  } else if (action === "goto-map") {
    if (typeof switchTab === "function") switchTab("map");
  }
}

function squadWsVillagersRow(proj) {
  const row = document.createElement("div");
  row.className = "legend";
  row.dataset.testid = "squad-ws-villagers";
  row.style.cssText = "display:flex;flex-wrap:wrap;gap:6px";
  const v = (proj.villagers && proj.villagers[0]) || {};
  row.appendChild(squadWsChip(t("squad.villagersAlive", { n: Math.floor(Number(v.alive) || 0) })));
  if (Math.floor(Number(v.wounded) || 0) > 0) {
    row.appendChild(squadWsChip(t("squad.villagersWounded", { n: Math.floor(Number(v.wounded) || 0) })));
  }
  const base = v.base_units || {};
  Object.keys(base).sort().forEach((u) => {
    row.appendChild(squadWsChip(squadUnitLabel(u) + " ×" + Math.floor(Number(base[u]) || 0)));
  });
  return row;
}

/* Owner directive 2026-07-13: server ships `available_gear[].tier` (server
   truth from squad_gear_projection_v1.py). The workshop row rendered gear as
   uniform chips — no sense of T1 basic vs. T2 mid vs. T3 elite. This helper
   returns a colour-typed tier chip; same colour-typed grammar as the army
   roster / expedition tiers / village role badges. */
function squadWsTierChip(gear) {
  const tier = Math.max(1, Math.min(3, Math.floor(Number((gear || {}).tier) || 1)));
  const chip = document.createElement("span");
  chip.className = "chip squad-ws-tier-chip squad-ws-tier-chip-t" + tier;
  chip.dataset.testid = "squad-ws-tier-chip-t" + tier;
  chip.textContent = (typeof t === "function") ? t("squad.tierLabel", { t: tier }) : ("tier " + tier);
  return chip;
}
function squadWsGearRow(gear, selected) {
  const row = document.createElement("div");
  row.className = "gear-stash-row" + (selected ? " squad-ws-selected" : "");
  row.dataset.testid = "squad-ws-gear-" + String(gear.item_id || "").replace(/[^a-z0-9_]/gi, "_");
  row.style.cssText = "display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:6px 0;"
    + "border-top:1px solid var(--line,rgba(255,255,255,.08))"
    + (selected ? ";outline:2px solid var(--gold,#e8c060);outline-offset:2px;border-radius:6px" : "");
  const name = document.createElement("b");
  name.textContent = squadUnitLabel(gear.unit_type);
  row.appendChild(name);
  row.appendChild(squadWsTierChip(gear));
  row.appendChild(squadWsChip(squadRoleLabel(gear.role)));
  row.appendChild(squadWsChip("×" + Math.floor(Number(gear.quantity) || 0)));
  row.appendChild(squadWsChip(t("squad.atkPerUnit", { n: Math.floor(Number(gear.attack_per_unit) || 0) })));
  row.appendChild(squadWsChip(t("squad.defPerUnit", { n: Math.floor(Number(gear.defense_per_unit) || 0) })));
  const spacer = document.createElement("span");
  spacer.style.cssText = "flex:1 1 auto";
  row.appendChild(spacer);
  const sel = document.createElement("button");
  sel.type = "button";
  sel.className = "btn sm" + (selected ? "" : " gold");
  sel.dataset.squadAction = "select";
  sel.dataset.gearId = String(gear.item_id || "");
  sel.dataset.testid = "squad-ws-select-" + String(gear.unit_type || "");
  sel.textContent = selected ? t("squad.deselect") : t("squad.select");
  row.appendChild(sel);
  return row;
}

function squadGearTier(id) {
  const m = String(id || "").match(/_t(\d+)/);
  return m ? parseInt(m[1], 10) : 1;
}
function squadWsPreviewBox(proj) {
  const box = document.createElement("div");
  box.className = "legend";
  box.dataset.testid = "squad-ws-preview";
  box.style.cssText = "margin-top:8px;display:flex;flex-direction:column;gap:6px";

  const active = SQUAD_WS_STATE.preview && SQUAD_WS_STATE.selectedGear
    ? SQUAD_WS_STATE.preview : proj;
  const loadout = active.loadout || {};
  const preview = active.preview || {};

  if (SQUAD_WS_STATE.selectedGear && loadout.unit_type) {
    const line1 = document.createElement("div");
    line1.dataset.testid = "squad-ws-loadout-line";
    line1.style.cssText = "display:flex;align-items:center;gap:6px;flex-wrap:wrap";
    line1.appendChild(document.createTextNode(
      t("squad.loadoutBecomes", { n: Math.floor(Number(loadout.quantity) || 0) }) + " "));
    // the resulting unit as a real figurine (napojení na figurky)
    const fig = document.createElement("span");
    fig.dataset.testid = "squad-ws-result-fig";
    fig.style.cssText = "display:inline-flex;width:28px;height:28px";
    if (typeof unitFigurineHtml === "function") fig.innerHTML = unitFigurineHtml(loadout.unit_type, { size: 28 });
    line1.appendChild(fig);
    const strongUnit = document.createElement("b");
    strongUnit.textContent = squadUnitLabel(loadout.unit_type);
    line1.appendChild(strongUnit);
    const tier = squadGearTier(loadout.unit_type || SQUAD_WS_STATE.selectedGear);
    line1.appendChild(squadWsChip(t("squad.tierLabel", { t: tier }), "squad-ws-tier"));
    line1.appendChild(document.createTextNode("· " + squadRoleLabel(loadout.role)));
    box.appendChild(line1);

    // Strength before -> after (síla před/po): the squad's attack lift from this equip.
    const dA = Math.floor(Number((preview.gear_delta || {}).attack) || 0);
    const after = Math.floor(Number(preview.attack) || 0);
    const strengthLine = document.createElement("div");
    strengthLine.dataset.testid = "squad-ws-strength";
    strengthLine.className = "hint";
    strengthLine.textContent = t("squad.strengthBeforeAfter", { before: Math.max(0, after - dA), after: after });
    box.appendChild(strengthLine);

    const qtyRow = document.createElement("div");
    qtyRow.style.cssText = "display:flex;align-items:center;gap:8px";
    const minus = document.createElement("button");
    minus.type = "button";
    minus.className = "btn sm";
    minus.dataset.squadAction = "qty";
    minus.dataset.delta = "-1";
    minus.dataset.testid = "squad-ws-qty-minus";
    minus.textContent = "−1";
    const qty = document.createElement("b");
    qty.dataset.testid = "squad-ws-qty";
    qty.textContent = String(Math.floor(Number(loadout.quantity) || SQUAD_WS_STATE.quantity));
    const plus = document.createElement("button");
    plus.type = "button";
    plus.className = "btn sm";
    plus.dataset.squadAction = "qty";
    plus.dataset.delta = "1";
    plus.dataset.testid = "squad-ws-qty-plus";
    plus.textContent = "+1";
    qtyRow.appendChild(minus);
    qtyRow.appendChild(qty);
    qtyRow.appendChild(plus);
    box.appendChild(qtyRow);
  }

  const delta = (preview.gear_delta || {});
  const totals = document.createElement("div");
  totals.style.cssText = "display:flex;flex-wrap:wrap;gap:6px";
  totals.appendChild(squadWsChip(t("squad.previewAttack", { n: Math.floor(Number(preview.attack) || 0) }), "squad-ws-attack"));
  totals.appendChild(squadWsChip(t("squad.previewDefense", { n: Math.floor(Number(preview.defense) || 0) }), "squad-ws-defense"));
  const dAtk = Math.floor(Number(delta.attack) || 0);
  const dDef = Math.floor(Number(delta.defense) || 0);
  if (dAtk > 0 || dDef > 0) {
    const chip = squadWsChip(t("squad.previewGearDelta", { a: dAtk, d: dDef }), "squad-ws-gear-delta");
    chip.style.color = "var(--good,#3fae6b)";
    totals.appendChild(chip);
  }
  box.appendChild(totals);
  return box;
}

function squadWsSquadRow(proj) {
  const outer = document.createElement("div");
  const heading = document.createElement("div");
  heading.className = "legend";
  heading.style.cssText = "margin-top:8px";
  const hb = document.createElement("b");
  hb.textContent = t("squad.equippedUnitsHeading");
  heading.appendChild(hb);
  outer.appendChild(heading);

  const wrap = document.createElement("div");
  wrap.className = "legend";
  wrap.dataset.testid = "squad-ws-squad";
  wrap.style.cssText = "margin-top:4px;display:flex;flex-wrap:wrap;gap:6px";
  const items = (proj.squad && proj.squad.gear_items) || [];
  if (!items.length) {
    const hint = document.createElement("span");
    hint.className = "hint";
    hint.textContent = t("squad.noSquadYet");
    wrap.appendChild(hint);
    outer.appendChild(wrap);
    return outer;
  }
  items.forEach((g) => {
    wrap.appendChild(squadWsChip(
      squadUnitLabel(g.unit_id) + " ×" + Math.floor(Number(g.count) || 0)
      + " (" + squadRoleLabel(g.role) + ")",
      "squad-ws-unit-" + String(g.unit_id || "")));
  });
  outer.appendChild(wrap);
  return outer;
}

function squadWsCraftBox(proj) {
  // Forge craft panel: pick a recipe -> see cost (✓/✗) -> Craft (instant) -> unitgear.
  const box = document.createElement("div");
  box.dataset.testid = "squad-ws-craft";
  box.className = "legend";
  box.style.cssText = "margin-top:8px;display:flex;flex-direction:column;gap:6px";
  const title = document.createElement("div");
  const tb = document.createElement("b");
  tb.textContent = t("squad.craftTitle");
  title.appendChild(tb);
  box.appendChild(title);
  const list = ((proj && proj.craftable) || []).filter((r) => r && r.unlocked);
  if (!list.length) {
    const hint = document.createElement("div");
    hint.className = "hint";
    hint.dataset.testid = "squad-ws-craft-none";
    hint.textContent = t("squad.craftNoRecipes");
    box.appendChild(hint);
    return box;
  }
  const res = ((S.status && S.status.village) || {}).resources || {};
  list.slice(0, 8).forEach((r) => {
    const row = document.createElement("div");
    row.className = "army-card army-card-parchment";
    row.dataset.testid = "squad-ws-craft-" + String(r.output_item_id || "").replace("unitgear/", "");
    row.style.cssText = "display:flex;flex-direction:column;gap:4px;padding:6px 8px;margin-top:4px";
    const head = document.createElement("div");
    head.style.cssText = "display:flex;align-items:center;gap:6px;flex-wrap:wrap";
    const fig = document.createElement("span");
    fig.style.cssText = "display:inline-flex;width:24px;height:24px";
    if (typeof unitFigurineHtml === "function") fig.innerHTML = unitFigurineHtml(r.unit_type, { size: 24 });
    head.appendChild(fig);
    const name = document.createElement("b");
    name.textContent = squadUnitLabel(r.unit_type);
    head.appendChild(name);
    head.appendChild(squadWsChip(t("squad.tierLabel", { t: Math.floor(Number(r.tier) || 1) })));
    row.appendChild(head);
    const cost = document.createElement("div");
    cost.className = "squad-ws-craft-cost";
    cost.style.cssText = "display:flex;flex-wrap:wrap;gap:4px";
    Object.keys(r.inputs || {}).forEach((k) => {
      const need = Math.floor(Number(r.inputs[k]) || 0);
      if (need <= 0) return;
      const have = Math.floor(Number(res[k] || 0));
      const c = squadWsChip((typeof resName === "function" ? resName(k) : k) + " " + need + (have >= need ? " ✓" : " ✗"));
      c.classList.add(have >= need ? "ok" : "short");
      cost.appendChild(c);
    });
    row.appendChild(cost);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn sm gold";
    btn.dataset.squadAction = "craft";
    btn.dataset.bp = String(r.blueprint_id || "");
    btn.dataset.testid = "squad-ws-craft-cta";
    btn.disabled = !(r.affordable && r.workshop_ok);
    btn.textContent = r.workshop_ok ? t("squad.craftCta") : t("squad.craftNeedWorkshop");
    row.appendChild(btn);
    box.appendChild(row);
  });
  return box;
}

function renderSquadWorkshop() {
  const proj = squadWsProjection();
  if (!proj || !proj.village_id) return null;

  const panel = document.createElement("div");
  panel.className = "panel squad-workshop typo-premium";
  panel.dataset.testid = "squad-workshop";
  panel.addEventListener("click", _squadWsClick);

  const head = document.createElement("div");
  head.className = "panelhead";
  const h2 = document.createElement("h2");
  h2.style.fontSize = "15px";
  h2.textContent = t("squad.title");
  const hint = document.createElement("span");
  hint.className = "hint";
  hint.dataset.testid = "squad-ws-power";
  hint.textContent = t("squad.powerHint", { n: Math.floor(Number((proj.preview || {}).power) || 0) });
  head.appendChild(h2);
  head.appendChild(hint);
  panel.appendChild(head);

  // Soft-unify framing: one story — Barracks = base units, Forge = gear units.
  const framing = document.createElement("div");
  framing.className = "hint";
  framing.dataset.testid = "squad-ws-framing";
  framing.style.cssText = "margin:-2px 0 6px;font-size:11px;opacity:.85";
  framing.textContent = t("squad.framing");
  panel.appendChild(framing);

  panel.appendChild(squadWsVillagersRow(proj));

  // Forge: craft unitgear from resources (instant) -> then equip it below.
  panel.appendChild(squadWsCraftBox(proj));

  const gearBox = document.createElement("div");
  gearBox.dataset.testid = "squad-ws-gear-list";
  const gearTitle = document.createElement("div");
  gearTitle.className = "legend";
  gearTitle.style.marginTop = "8px";
  const gearTitleB = document.createElement("b");
  gearTitleB.textContent = t("squad.gearTitle");
  gearTitle.appendChild(gearTitleB);
  gearBox.appendChild(gearTitle);
  const gearList = proj.available_gear || [];
  if (gearList.length) {
    gearList.slice(0, 12).forEach((g) => {
      gearBox.appendChild(squadWsGearRow(g, g.item_id === SQUAD_WS_STATE.selectedGear));
    });
  } else {
    const empty = document.createElement("div");
    empty.className = "hint";
    empty.dataset.testid = "squad-ws-no-gear";
    empty.textContent = t("squad.noGear");
    gearBox.appendChild(empty);
  }
  panel.appendChild(gearBox);

  panel.appendChild(squadWsPreviewBox(proj));

  // ONE dominant CTA: equip when a kit is selected, otherwise go to battle.
  const ctaRow = document.createElement("div");
  ctaRow.style.cssText = "margin-top:10px;display:flex;gap:8px;flex-wrap:wrap";
  if (SQUAD_WS_STATE.selectedGear) {
    const equip = document.createElement("button");
    equip.type = "button";
    equip.className = "btn gold";
    equip.style.cssText = "flex:1 1 auto";
    equip.dataset.squadAction = "equip";
    equip.dataset.testid = "squad-ws-equip";
    equip.textContent = t("squad.equipCta");
    ctaRow.appendChild(equip);
  } else {
    const battleReady = ((proj.actions || []).find((a) => a.id === "goto_battle") || {});
    const goto_ = document.createElement("button");
    goto_.type = "button";
    goto_.className = battleReady.enabled ? "btn gold" : "btn";
    goto_.style.cssText = "flex:1 1 auto";
    goto_.dataset.squadAction = "goto-map";
    goto_.dataset.testid = "squad-ws-goto-battle";
    goto_.disabled = !battleReady.enabled;
    goto_.textContent = battleReady.enabled
      ? t("squad.battleCta")
      : t(String(battleReady.reason_key || "squad.noSquad"));
    ctaRow.appendChild(goto_);
  }
  panel.appendChild(ctaRow);

  panel.appendChild(squadWsSquadRow(proj));
  return panel;
}

window.renderSquadWorkshop = renderSquadWorkshop;
