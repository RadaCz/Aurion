"use strict";
/* ---------------- D2 HERO GEAR PANEL (Army tab) ----------------
 * Server projections only. No client-side economic/combat derivation.
 * All actions use delegated click handlers — never inline onclick or
 * executable JS built from server strings (item_id, name, rarity, slot).
 */

const GEAR_SLOTS = [
  { id: "head", icon: "⛑️", key: "gear.slotHead" },
  { id: "body", icon: "🛡️", key: "gear.slotBody" },
  { id: "weapon", icon: "⚔️", key: "gear.slotWeapon" },
];

function gearHeroId() {
  const hero = (S.status && S.status.hero) || {};
  return String(hero.hero_id || hero.id || ("hero_" + pid()));
}

function gearRarityLabel(r) {
  const key = "gear.rarity." + String(r || "common");
  const lbl = t(key);
  return lbl === key ? String(r || "") : lbl;
}

function gearBonusChipEl(pct, testid) {
  const n = Math.floor(Number(pct) || 0);
  if (n <= 0) return null;
  const span = document.createElement("span");
  span.className = "chip gear-bonus-chip";
  if (testid) span.dataset.testid = testid;
  span.textContent = t("gear.bonusChip", { n });
  return span;
}

function gearCompareEl(item, equippedBySlot) {
  const slot = String(item.slot || "");
  const cur = equippedBySlot[slot];
  const mine = Math.floor(Number(item.damage_bonus_pct) || 0);
  const theirs = cur ? Math.floor(Number(cur.damage_bonus_pct) || 0) : null;
  const span = document.createElement("span");
  span.className = "hint";
  span.dataset.testid = "gear-compare";
  if (theirs === null) {
    span.textContent = t("gear.compareEmptySlot");
    return span;
  }
  const d = mine - theirs;
  if (d > 0) {
    span.style.color = "var(--good,#3fae6b)";
    span.textContent = "▲ " + t("gear.compareBetter", { n: d });
  } else if (d < 0) {
    span.style.color = "var(--bad,#d05a5a)";
    span.textContent = "▼ " + t("gear.compareWorse", { n: -d });
  } else {
    span.textContent = "= " + t("gear.compareSame");
  }
  return span;
}

function gearStatsEl(item) {
  const stats = item && item.rng_stats && typeof item.rng_stats === "object" ? item.rng_stats : {};
  const keys = Object.keys(stats).sort();
  if (!keys.length) return null;
  const row = document.createElement("div");
  row.className = "gear-stat-row";
  row.dataset.testid = "gear-stats-" + String(item.id || "equipped");
  keys.forEach((key) => {
    const chip = document.createElement("span");
    chip.className = "chip gear-stat-chip";
    chip.textContent = t("gear.stat." + key) + " +" + Math.floor(Number(stats[key]) || 0);
    row.appendChild(chip);
  });
  return row;
}

function gearActionBtn(label, action, data, testid) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "btn sm" + (action === "equip" || action === "craft" ? " gold" : "");
  b.dataset.gearAction = action;
  if (data.itemId) b.dataset.itemId = String(data.itemId);
  if (data.slot) b.dataset.slot = String(data.slot);
  if (data.name) b.dataset.itemName = String(data.name);
  if (data.rarity) b.dataset.rarity = String(data.rarity);
  if (data.salvageToken) b.dataset.salvageToken = String(data.salvageToken);
  if (data.salvageYield) b.dataset.salvageYield = String(data.salvageYield);
  if (testid) b.dataset.testid = testid;
  b.textContent = label;
  return b;
}

async function doGearCommand(body, okKey, okParams) {
  if (S.busy) return false;
  S.busy = true;
  try {
    const r = await apiPostConfirm("/api/game/command", body);
    if (r && r.ok !== false) {
      toast(t(okKey, okParams || {}));
      await refresh(true);
      if (S.tab === "army" && typeof renderArmy === "function") renderArmy();
      return true;
    }
    return false;
  } catch (e) {
    toast(rejectReasonLabel({ reason: e.message }), true);
    return false;
  } finally {
    S.busy = false;
  }
}

async function doGearEquip(itemId, slot, name) {
  // A3: capture the slot's power delta BEFORE the command (EQUIP_GEAR applies on
  // the next tick, so post-refresh power still shows the old value) — the
  // celebration must state the honest, client-known item delta.
  let deltaPct = 0;
  try {
    const inv = (S.status && S.status.inventory) || {};
    const item = (Array.isArray(inv.stash) ? inv.stash : []).find(
      (i) => i && String(i.id || "") === String(itemId)
    );
    const cur = (inv.equipped || {})[String(slot)] || null;
    deltaPct = Math.floor(Number(item && item.damage_bonus_pct) || 0)
      - Math.floor(Number(cur && cur.damage_bonus_pct) || 0);
  } catch (_e) { deltaPct = 0; }
  const ok = await doGearCommand(
    { type: "EQUIP_GEAR", payload: { item_id: String(itemId), slot: String(slot) } },
    "gear.equippedToast",
    { name }
  );
  // A3 "you got stronger" moment: one-shot badge + hero/rating pulses.
  if (ok && typeof animateGearEquip === "function") animateGearEquip(name, deltaPct);
}

function doGearUnequip(slot) {
  doGearCommand({ type: "UNEQUIP_GEAR", payload: { slot: String(slot) } }, "gear.unequippedToast");
}

function doGearSalvage(itemId, name, token, yieldAmt) {
  const msg = t("gear.salvageConfirm", {
    name: String(name || ""),
    token: t("gear.shard." + String(token || "")),
    amount: Math.floor(Number(yieldAmt) || 0),
  });
  if (typeof confirmAction === "function") {
    confirmAction(msg, () => {
      doGearCommand(
        { type: "SALVAGE_ITEM", payload: { hero_id: gearHeroId(), item_id: String(itemId) } },
        "gear.salvagedToast",
        { name }
      );
    });
    return;
  }
  if (!window.confirm(msg)) return;
  doGearCommand(
    { type: "SALVAGE_ITEM", payload: { hero_id: gearHeroId(), item_id: String(itemId) } },
    "gear.salvagedToast",
    { name }
  );
}

function doGearCraft(rarity) {
  doGearCommand(
    { type: "CRAFT_HERO_GEAR_FROM_SHARDS", payload: { hero_id: gearHeroId(), rarity: String(rarity) } },
    "gear.craftedToast",
    { rarity: gearRarityLabel(rarity) }
  );
}

function _gearPanelClick(ev) {
  const btn = ev.target && ev.target.closest ? ev.target.closest("[data-gear-action]") : null;
  if (!btn) return;
  const action = btn.dataset.gearAction;
  if (action === "equip") {
    doGearEquip(btn.dataset.itemId, btn.dataset.slot, btn.dataset.itemName);
  } else if (action === "unequip") {
    doGearUnequip(btn.dataset.slot);
  } else if (action === "salvage") {
    doGearSalvage(btn.dataset.itemId, btn.dataset.itemName, btn.dataset.salvageToken, btn.dataset.salvageYield);
  } else if (action === "craft") {
    doGearCraft(btn.dataset.rarity);
  } else if (action === "stash-cta") {
    if (typeof switchTab === "function") switchTab("map");
  }
}

function gearSlotCardEl(slotDef, equippedBySlot) {
  const card = document.createElement("div");
  card.className = "army-card army-card-parchment gear-slot-card";
  card.dataset.testid = "gear-slot-" + slotDef.id;

  const head = document.createElement("div");
  head.className = "army-card-head";
  const emoji = document.createElement("span");
  emoji.className = "army-card-emoji";
  emoji.setAttribute("aria-hidden", "true");
  emoji.textContent = slotDef.icon;
  const name = document.createElement("div");
  name.className = "army-card-name";
  name.textContent = t(slotDef.key);
  head.appendChild(emoji);
  head.appendChild(name);

  const body = document.createElement("div");
  body.className = "gear-slot-item";
  const it = equippedBySlot[slotDef.id];
  if (it) {
    const title = document.createElement("b");
    title.dataset.testid = "gear-slot-" + slotDef.id + "-name";
    title.textContent = String(it.name || "");
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = gearRarityLabel(it.rarity);
    const bonus = gearBonusChipEl(it.damage_bonus_pct, "gear-slot-" + slotDef.id + "-bonus");
    const uneq = gearActionBtn(t("gear.unequip"), "unequip", { slot: slotDef.id }, "gear-unequip-" + slotDef.id);
    body.appendChild(title);
    body.appendChild(chip);
    if (bonus) body.appendChild(bonus);
    const stats = gearStatsEl(it);
    if (stats) body.appendChild(stats);
    body.appendChild(uneq);
  } else {
    const hint = document.createElement("span");
    hint.className = "hint";
    hint.textContent = t("gear.slotEmpty");
    body.appendChild(hint);
  }

  card.appendChild(head);
  card.appendChild(body);
  return card;
}

function gearStashRowEl(item, equippedBySlot) {
  const row = document.createElement("div");
  row.className = "gear-stash-row";
  row.dataset.testid = "gear-stash-row-" + String(item.id || "");
  row.style.cssText =
    "display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:6px 0;border-top:1px solid var(--line,rgba(255,255,255,.08))";

  const title = document.createElement("b");
  title.style.cssText = "min-width:0;overflow:hidden;text-overflow:ellipsis";
  title.textContent = String(item.name || "");
  const rchip = document.createElement("span");
  rchip.className = "chip";
  rchip.textContent = gearRarityLabel(item.rarity);
  const slotHint = document.createElement("span");
  slotHint.className = "hint";
  slotHint.textContent = t("gear.slot." + String(item.slot || ""));
  const bonus = gearBonusChipEl(item.damage_bonus_pct, "gear-stash-bonus-" + String(item.id || ""));

  row.appendChild(title);
  row.appendChild(rchip);
  row.appendChild(slotHint);
  if (bonus) row.appendChild(bonus);
  const stats = gearStatsEl(item);
  if (stats) row.appendChild(stats);
  row.appendChild(gearCompareEl(item, equippedBySlot));

  const spacer = document.createElement("span");
  spacer.style.flex = "1 1 auto";
  row.appendChild(spacer);

  row.appendChild(
    gearActionBtn(t("gear.equip"), "equip", { itemId: item.id, slot: item.slot, name: item.name }, "gear-equip-" + String(item.id || ""))
  );
  if (item.can_salvage) {
    row.appendChild(
      gearActionBtn(
        t("gear.salvage"),
        "salvage",
        {
          itemId: item.id,
          name: item.name,
          salvageToken: item.salvage_token,
          salvageYield: item.salvage_yield,
        },
        "gear-salvage-" + String(item.id || "")
      )
    );
  }
  return row;
}

function gearPaperdollEl(equippedBySlot) {
  // A3 (solo-core brief): the gear lives ON the hero — a compact paper-doll row
  // (head · HERO · body · weapon) so equipping reads as dressing the commander,
  // not editing a list. Presentation over existing data; slot detail/actions
  // stay in the cards/stash below.
  const hero = (S.status && S.status.hero) || {};
  const wrap = el("div", "gear-paperdoll");
  wrap.dataset.testid = "gear-paperdoll";
  const span = (cls, text) => {
    const s = document.createElement("span");
    s.className = cls;
    s.textContent = String(text);
    return s;
  };
  const nodeFor = (sd) => {
    const it = equippedBySlot[sd.id];
    const n = el("div", "gear-doll-slot " + (it ? "gd-filled" : "gd-empty"));
    n.dataset.testid = "gear-doll-" + sd.id;
    const ic = span("gd-ic", sd.icon);
    ic.setAttribute("aria-hidden", "true");
    n.appendChild(ic);
    n.appendChild(span("gd-name", it ? String(it.name || "") : t("gear.slotEmptyShort")));
    const bonus = Math.floor(Number(it && it.damage_bonus_pct) || 0);
    if (bonus > 0) n.appendChild(span("gd-bonus", "+" + bonus + "%"));
    return n;
  };
  const fig = el("div", "gear-doll-hero");
  fig.dataset.testid = "gear-doll-hero";
  const heroIc = span("gd-hero-ic", "🧝");
  heroIc.setAttribute("aria-hidden", "true");
  fig.appendChild(heroIc);
  const nameEl = document.createElement("b");
  nameEl.className = "gd-hero-name";
  nameEl.textContent = String(hero.name || t("gear.dollCommander"));
  fig.appendChild(nameEl);
  const lvl = Math.floor(Number(hero.level) || 0);
  if (lvl >= 1) fig.appendChild(span("chip", "Lv " + lvl));
  wrap.appendChild(nodeFor(GEAR_SLOTS[0]));
  wrap.appendChild(fig);
  wrap.appendChild(nodeFor(GEAR_SLOTS[1]));
  wrap.appendChild(nodeFor(GEAR_SLOTS[2]));
  return wrap;
}

function renderHeroGearPanel() {
  const st = S.status || {};
  const inv = st.inventory || {};
  const equippedBySlot = inv.equipped || {};
  const stash = Array.isArray(inv.stash) ? inv.stash : [];
  const combat = st.gear_combat || {};
  const crafting = st.gear_crafting || {};

  const panel = el("div", "panel gear-panel typo-premium");
  panel.dataset.testid = "hero-gear-panel";
  panel.addEventListener("click", _gearPanelClick);

  const totalPct = Math.floor(Number(combat.damage_bonus_pct) || 0);
  const bonusHint = totalPct > 0 ? t("gear.dungeonBonus", { n: totalPct }) : t("gear.noBonus");
  const phead = document.createElement("div");
  phead.className = "panelhead";
  const h2 = document.createElement("h2");
  h2.style.fontSize = "15px";
  h2.textContent = t("gear.title");
  const hint = document.createElement("span");
  hint.className = "hint";
  hint.dataset.testid = "gear-total-bonus";
  hint.textContent = bonusHint;
  phead.appendChild(h2);
  phead.appendChild(hint);
  panel.appendChild(phead);

  // A3: the paper-doll leads — gear reads as ON the commander in both states.
  panel.appendChild(gearPaperdollEl(equippedBySlot));

  const slots = document.createElement("div");
  const anyEquipped = GEAR_SLOTS.some((sd) => equippedBySlot[sd.id]);
  if (anyEquipped) {
    slots.className = "army-roster gear-slots";
    GEAR_SLOTS.forEach((sd) => slots.appendChild(gearSlotCardEl(sd, equippedBySlot)));
  } else {
    // All three slots empty (the common fresh-player state): one compact
    // row instead of three full army-card cards, so the workshop below
    // isn't buried under empty vertical space. The paper-doll above already
    // shows the three empty slots, so this row carries just the guidance.
    slots.className = "gear-slots-compact";
    slots.dataset.testid = "gear-slots-compact";
    const hint = document.createElement("span");
    hint.className = "hint";
    hint.textContent = t("gear.slotEmpty");
    slots.appendChild(hint);
  }
  panel.appendChild(slots);

  const stashItems = stash.filter((i) => i && i.type === "equipment" && !i.equipped);
  const stashBox = document.createElement("div");
  stashBox.className = "gear-stash";
  stashBox.dataset.testid = "gear-stash";
  const stashLegend = document.createElement("div");
  stashLegend.className = "legend";
  stashLegend.style.marginTop = "10px";
  const stashTitle = document.createElement("b");
  stashTitle.textContent = t("gear.stashTitle");
  stashLegend.appendChild(stashTitle);
  stashLegend.appendChild(document.createTextNode(" (" + stashItems.length + ")"));
  stashBox.appendChild(stashLegend);

  if (stashItems.length) {
    stashItems.slice(0, 30).forEach((i) => stashBox.appendChild(gearStashRowEl(i, equippedBySlot)));
  } else {
    const empty = document.createElement("div");
    empty.className = "empty-state-hint";
    empty.dataset.testid = "gear-stash-empty";
    empty.style.marginTop = "6px";
    empty.textContent = t("gear.stashEmpty") + " ";
    empty.appendChild(gearActionBtn(t("gear.stashEmptyCta"), "stash-cta", {}, "gear-stash-empty-cta"));
    stashBox.appendChild(empty);
  }
  panel.appendChild(stashBox);

  const shards = crafting.shards || {};
  const recipes = Array.isArray(crafting.recipes) ? crafting.recipes : [];
  const craftBox = document.createElement("div");
  craftBox.className = "gear-craft";
  craftBox.dataset.testid = "gear-craft";
  const craftLegend = document.createElement("div");
  craftLegend.className = "legend";
  craftLegend.style.marginTop = "10px";
  const craftTitle = document.createElement("b");
  craftTitle.textContent = t("gear.craftTitle");
  craftLegend.appendChild(craftTitle);
  craftBox.appendChild(craftLegend);

  const shardRow = document.createElement("div");
  shardRow.className = "legend";
  shardRow.dataset.testid = "gear-shards";
  shardRow.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;margin-top:4px";
  const shardKeys = Object.keys(shards).sort().filter((k) => Math.floor(Number(shards[k]) || 0) > 0);
  if (shardKeys.length) {
    shardKeys.forEach((k) => {
      const chip = document.createElement("span");
      chip.className = "chip";
      chip.dataset.testid = "gear-shard-" + k;
      chip.textContent = t("gear.shard." + k) + " ×" + Math.floor(Number(shards[k]) || 0);
      shardRow.appendChild(chip);
    });
  } else {
    const nh = document.createElement("span");
    nh.className = "hint";
    nh.textContent = t("gear.noShards");
    shardRow.appendChild(nh);
  }
  craftBox.appendChild(shardRow);

  const craftable = recipes.filter((r) => r && r.craftable);
  const nextRecipe = recipes.find((r) => r && !r.craftable && Math.floor(Number(r.have) || 0) > 0);
  if (craftable.length) {
    const rows = document.createElement("div");
    rows.className = "legend";
    rows.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;margin-top:6px";
    craftable.forEach((r) => {
      rows.appendChild(
        gearActionBtn(t("gear.craftBtn", { rarity: gearRarityLabel(r.rarity) }), "craft", { rarity: r.rarity }, "gear-craft-" + String(r.rarity))
      );
    });
    craftBox.appendChild(rows);
  } else if (nextRecipe) {
    const prog = document.createElement("div");
    prog.className = "hint";
    prog.dataset.testid = "gear-craft-progress";
    prog.style.marginTop = "6px";
    prog.textContent = t("gear.craftProgress", {
      have: nextRecipe.have,
      need: nextRecipe.need,
      rarity: gearRarityLabel(nextRecipe.rarity),
    });
    craftBox.appendChild(prog);
  } else {
    const hintSalvage = document.createElement("div");
    hintSalvage.className = "hint";
    hintSalvage.style.marginTop = "6px";
    hintSalvage.textContent = t("gear.craftHintSalvage");
    craftBox.appendChild(hintSalvage);
  }
  panel.appendChild(craftBox);
  return panel;
}

window.renderHeroGearPanel = renderHeroGearPanel;
