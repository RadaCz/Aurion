"use strict";
/* ---------------- C2 HERO PERKS PANEL (Army tab) ----------------
 * Read-only surface for the 19-perk system in game/content/heroes/
 * perks_v1.json. Backend has HERO_BUY_PERK / HERO_PERK_SPEND commands
 * but no HTTP wire yet — this panel makes the hidden system VISIBLE:
 * class-gated tree, level requirements, current ranks, remaining points.
 * A spend button lands in a later slice.
 *
 * XSS-safe: catalog data (id, path, level, class_gate, effects) comes
 * from a server file we control, but the rendering still uses DOM APIs
 * (createElement + textContent) not template interpolation, matching
 * gear_panel.js and the XSS guard test.
 */

const PERKS_PATHS = ["utility", "damage", "tank"];

function _perksClassLabel(cls) {
  const key = "perks.class." + String(cls || "").toLowerCase();
  const lbl = window.t ? t(key) : key;
  return lbl === key ? String(cls || "").toLowerCase() : lbl;
}

function _perksPathLabel(pth) {
  const key = "perks.path." + String(pth || "").toLowerCase();
  const lbl = window.t ? t(key) : key;
  return lbl === key ? String(pth || "").toLowerCase() : lbl;
}

function _perksNameLabel(perkId) {
  const key = "perks.name." + String(perkId || "");
  const lbl = window.t ? t(key) : key;
  if (lbl !== key) return lbl;
  // Fallback for a brand-new perk id that doesn't yet have an i18n key
  // (guard tests will catch this in review). Humanize PERK_WARRIOR_GRIT_I
  // → "Warrior Grit I". English-only by design — the i18n key is the SSOT.
  return String(perkId || "")
    .replace(/^PERK_/, "")
    .split("_")
    .map((w) => (w ? w.charAt(0) + w.slice(1).toLowerCase() : ""))
    .join(" ");
}

function _perksLocaleEffect(i18nKey, delta) {
  // Uniform milli-delta → integer percent; delta ≥ 0 gets a "+" sign so
  // "+5% wood" reads the same shape as "-1 cooldown".
  const n = Math.floor(Math.abs(delta));
  const sign = delta >= 0 ? "+" : "-";
  if (!window.t) return sign + n + " " + i18nKey.replace(/^perks\.effect\./, "");
  const rendered = t(i18nKey, {sign: sign, n: n});
  return rendered === i18nKey ? (sign + n + " " + i18nKey.replace(/^perks\.effect\./, "")) : rendered;
}

function _perksEffectDescr(effect) {
  if (!effect || typeof effect !== "object") return "";
  const key = String(effect.key || "");
  const delta = Number(effect.delta || 0);
  const kind = String(effect.type || "");
  // Deterministic short summary. Milli deltas → integer %.
  if (kind === "village_modifier_milli") {
    if (key === "production_wood_milli") return _perksLocaleEffect("perks.effect.production_wood_milli", Math.floor(delta / 10));
    if (key === "production_clay_milli") return _perksLocaleEffect("perks.effect.production_clay_milli", Math.floor(delta / 10));
    if (key === "production_iron_milli") return _perksLocaleEffect("perks.effect.production_iron_milli", Math.floor(delta / 10));
    if (key === "production_food_milli") return _perksLocaleEffect("perks.effect.production_food_milli", Math.floor(delta / 10));
    if (key === "defense_milli") return _perksLocaleEffect("perks.effect.defense_milli", Math.floor(delta / 10));
    if (key === "cooldown_delta") return _perksLocaleEffect("perks.effect.cooldown_delta", delta);
    if (key === "scan_radius_bonus") return _perksLocaleEffect("perks.effect.scan_radius_bonus", delta);
  }
  if (kind === "spell_modifier_int") {
    if (key === "cooldown_delta") return _perksLocaleEffect("perks.effect.spell_cooldown_delta", delta);
  }
  if (kind === "player_modifier_int") {
    if (key === "scan_radius_bonus") return _perksLocaleEffect("perks.effect.scan_radius_bonus", delta);
  }
  // D3 (2026-07-29): perks can now author hero_combat_modifier_milli
  // effects — the same 4-key contract gear ships. Reuse the perks.effect.*
  // i18n keys the gear side already ships (damage_mult_milli /
  // hp_mult_milli / losses_mult_milli / loot_mult_milli). Deltas are
  // already in per-mille terms (perk +50 → +5%), same shape gear uses,
  // so no /10 or *10 adjustment here.
  if (kind === "hero_combat_modifier_milli") {
    if (key === "damage_mult_milli") return _perksLocaleEffect("perks.effect.hero_damage_mult_milli", Math.floor(delta / 10));
    if (key === "hp_mult_milli")     return _perksLocaleEffect("perks.effect.hero_hp_mult_milli",     Math.floor(delta / 10));
    if (key === "losses_mult_milli") return _perksLocaleEffect("perks.effect.hero_losses_mult_milli", Math.floor(delta / 10));
    if (key === "loot_mult_milli")   return _perksLocaleEffect("perks.effect.hero_loot_mult_milli",   Math.floor(delta / 10));
  }
  // Unknown effect shape — degrade to a raw "<key> +N" line rather than
  // hiding it entirely; a future add lands as an i18n key + this fallback
  // stays as the visible-but-untranslated evidence.
  const sign = delta >= 0 ? "+" : "";
  return key + " " + sign + delta;
}

function _perksLoadCatalog() {
  // Cache once per session. The catalog is deterministic static content —
  // no need to refetch across renderPerksPanel() calls.
  //
  // C4 review: only cache when we got a non-empty catalog. Caching an
  // empty perks map on transient network failure poisons the panel for
  // the whole session (the guard would treat `{}` as "already loaded"
  // because .perks is truthy). Refetching on empty is cheap.
  if (window.S && S._perksCatalog && S._perksCatalog.perks &&
      Object.keys(S._perksCatalog.perks).length > 0) {
    return Promise.resolve(S._perksCatalog);
  }
  return fetch("/api/game/hero/perks_catalog", { credentials: "same-origin" })
    .then((r) => (r.ok ? r.json() : { perks: {} }))
    .then((doc) => {
      const safe = (doc && doc.perks && typeof doc.perks === "object") ? doc : { perks: {} };
      if (window.S && safe.perks && Object.keys(safe.perks).length > 0) {
        S._perksCatalog = safe;
      }
      return safe;
    })
    .catch(() => ({ perks: {} }));
}

function _perksCardEl(perkId, def, state) {
  // state ∈ {"owned", "available", "locked"}
  const card = document.createElement("div");
  card.className = "perk-card perk-card-" + state;
  card.dataset.testid = "perk-card-" + String(perkId).toLowerCase();

  const head = document.createElement("div");
  head.className = "perk-card-head";

  const name = document.createElement("div");
  name.className = "perk-card-name";
  name.textContent = _perksNameLabel(perkId);
  head.appendChild(name);

  const stateChip = document.createElement("span");
  stateChip.className = "chip perk-chip perk-chip-" + state;
  if (state === "owned") {
    const rank = (S.status && S.status.hero && S.status.hero.perk_ranks && S.status.hero.perk_ranks[perkId]) || 1;
    stateChip.textContent = window.t ? t("perks.state.owned", {rank: rank}) : ("✓ Owned · " + rank);
  } else if (state === "available") {
    stateChip.textContent = window.t ? t("perks.state.available") : "◆ Available";
  } else {
    const lvlReq = Number(def && def.requires_level) || 0;
    stateChip.textContent = window.t ? t("perks.state.locked", {lvl: lvlReq}) : ("🔒 Locked · Lv " + lvlReq);
  }
  head.appendChild(stateChip);

  card.appendChild(head);

  const meta = document.createElement("div");
  meta.className = "perk-card-meta hint";
  // Effect summary (deterministic short label).
  const effects = Array.isArray(def && def.effects) ? def.effects : [];
  const effectText = effects.map(_perksEffectDescr).filter(Boolean).join(", ");
  if (effectText) {
    const eff = document.createElement("span");
    eff.textContent = effectText;
    meta.appendChild(eff);
  }
  card.appendChild(meta);

  return card;
}

function _perksSectionEl(pathName, cards) {
  const sec = document.createElement("div");
  sec.className = "perk-section perk-section-" + pathName;
  sec.dataset.testid = "perks-section-" + pathName;
  const head = document.createElement("div");
  head.className = "perk-section-head";
  const title = document.createElement("span");
  title.className = "perk-section-title";
  title.textContent = _perksPathLabel(pathName);
  head.appendChild(title);
  const count = document.createElement("span");
  count.className = "hint";
  count.textContent = "(" + cards.length + ")";
  head.appendChild(count);
  sec.appendChild(head);
  const grid = document.createElement("div");
  grid.className = "perk-grid";
  cards.forEach((c) => grid.appendChild(c));
  sec.appendChild(grid);
  return sec;
}

function renderHeroPerksPanel() {
  const st = (window.S && S.status) || {};
  const hero = st.hero || {};
  const cls = String(hero.class || "").toLowerCase();
  const lvl = Number(hero.level || 0);

  const panel = document.createElement("div");
  panel.className = "panel perks-panel typo-premium";
  panel.dataset.testid = "hero-perks-panel";

  const phead = document.createElement("div");
  phead.className = "panelhead";
  const h2 = document.createElement("h2");
  h2.style.fontSize = "15px";
  h2.textContent = window.t ? t("perks.title") : "Perks";
  phead.appendChild(h2);
  const meta = document.createElement("span");
  meta.className = "hint";
  meta.dataset.testid = "perks-meta";
  const clsLbl = cls ? _perksClassLabel(cls) : "—";
  const pAvail = Number(hero.perk_points_available || 0);
  const pTotal = Number(hero.perk_points_total || 0);
  meta.textContent = window.t
    ? t("perks.meta", {cls: clsLbl, lvl: lvl, avail: pAvail, total: pTotal})
    : (clsLbl + " · Lv " + lvl + " · " + pAvail + "/" + pTotal + " points");
  phead.appendChild(meta);
  panel.appendChild(phead);

  // A permanent placeholder until the catalog arrives — keeps the panel
  // from disappearing mid-render on a slow first fetch.
  const body = document.createElement("div");
  body.className = "perks-body";
  body.dataset.testid = "perks-body";
  const loading = document.createElement("div");
  loading.className = "hint";
  loading.textContent = window.t ? t("perks.loading") : "Loading perks…";
  body.appendChild(loading);
  panel.appendChild(body);

  _perksLoadCatalog().then((doc) => {
    // Panel may have been re-rendered by the time this resolves — write
    // into the freshest body we can find via testid.
    const live = document.querySelector('[data-testid="hero-perks-panel"] [data-testid="perks-body"]');
    if (!live) return;
    while (live.firstChild) live.removeChild(live.firstChild);

    const perks = (doc && doc.perks) || {};
    const owned = new Set((hero.perks_owned || []).map(String));
    const ranks = (hero.perk_ranks && typeof hero.perk_ranks === "object") ? hero.perk_ranks : {};

    // Group by path; within a path, sort by level required, then id (stable).
    const byPath = { utility: [], damage: [], tank: [] };
    Object.keys(perks).sort().forEach((pid) => {
      const def = perks[pid];
      if (!def || typeof def !== "object") return;
      const gate = Array.isArray(def.class_gate) ? def.class_gate : [];
      // Class gate: skip perks not for this class (fresh hero without class → show all so player sees the tree).
      if (cls && gate.length && gate.indexOf(cls) < 0) return;
      const path = String(def.path || "utility");
      const lvlReq = Number(def.requires_level) || 0;
      const isOwned = owned.has(pid) || Number(ranks[pid] || 0) > 0;
      const isEligible = lvl >= lvlReq;
      const state = isOwned ? "owned" : (isEligible ? "available" : "locked");
      const entry = { pid, def, lvlReq, state };
      (byPath[path] || byPath.utility).push(entry);
    });

    let any = false;
    PERKS_PATHS.forEach((p) => {
      const rows = byPath[p] || [];
      if (!rows.length) return;
      rows.sort((a, b) => (a.lvlReq - b.lvlReq) || (a.pid < b.pid ? -1 : a.pid > b.pid ? 1 : 0));
      const cards = rows.map((r) => _perksCardEl(r.pid, r.def, r.state));
      live.appendChild(_perksSectionEl(p, cards));
      any = true;
    });

    if (!any) {
      const empty = document.createElement("div");
      empty.className = "hint";
      empty.dataset.testid = "perks-empty";
      empty.textContent = window.t ? t("perks.emptyClass") : "No perks match this class yet.";
      live.appendChild(empty);
    }

    // Footnote: spend wire lands later — say so honestly.
    const note = document.createElement("div");
    note.className = "hint perks-footnote";
    note.dataset.testid = "perks-footnote";
    note.textContent = window.t ? t("perks.footnoteReadOnly") : "Perks unlock automatically as you level; spending is coming.";
    live.appendChild(note);
  });

  return panel;
}

if (typeof window !== "undefined") {
  window.renderHeroPerksPanel = renderHeroPerksPanel;
}
