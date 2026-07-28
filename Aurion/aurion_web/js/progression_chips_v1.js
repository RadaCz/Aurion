"use strict";
/* ---------------- C3 PROGRESSION CHIPS (top HUD) ----------------
 * Small, always-visible arc chips so the player knows WHAT LADDER
 * they're on right now without opening any panel:
 *   🏘️ Bld Lv N     — sum of the player's village building levels
 *   ⚔️ T/3          — highest dungeon tier CLEARED (0/3 if none)
 *   🎖️ <rarity>     — best gear rarity between equipped + stash
 *   ⭐ XP N/100     — hero XP progress inside the current level
 *
 * Reads server projections only (status.progression, status.village,
 * status.hero, status.inventory). XSS-safe: every chip built via
 * createElement + textContent, never string interpolation.
 */

const _PROGRESSION_RARITY_ORDER = ["common", "uncommon", "rare", "epic", "legendary"];

function _progRarityRank(r) {
  const idx = _PROGRESSION_RARITY_ORDER.indexOf(String(r || "").toLowerCase());
  return idx < 0 ? -1 : idx;
}

function _progBestRarity(inventory) {
  let best = "";
  const eq = (inventory && inventory.equipped) || {};
  Object.keys(eq).forEach((slot) => {
    const it = eq[slot];
    if (!it || typeof it !== "object") return;
    if (_progRarityRank(it.rarity) > _progRarityRank(best)) best = it.rarity;
  });
  const stash = (inventory && Array.isArray(inventory.stash)) ? inventory.stash : [];
  stash.forEach((it) => {
    if (!it || typeof it !== "object") return;
    if (_progRarityRank(it.rarity) > _progRarityRank(best)) best = it.rarity;
  });
  return best;
}

function _progBuildingLevelsTotal(village) {
  const b = (village && village.buildings) || {};
  let sum = 0;
  Object.keys(b).forEach((k) => {
    const n = Number(b[k]) || 0;
    if (n > 0) sum += n;
  });
  return sum;
}

function _progChipEl(kind, icon, label, tone) {
  const chip = document.createElement("span");
  chip.className = "chip progression-chip" + (tone ? " progression-chip-" + tone : "");
  chip.dataset.testid = "progression-chip-" + kind;
  const ic = document.createElement("span");
  ic.className = "progression-chip-ic";
  ic.setAttribute("aria-hidden", "true");
  ic.textContent = icon;
  chip.appendChild(ic);
  const txt = document.createElement("span");
  txt.className = "progression-chip-text";
  txt.textContent = label;
  chip.appendChild(txt);
  return chip;
}

function renderProgressionChips() {
  const host = document.getElementById("progressionChipsPill");
  if (!host) return;
  const st = (window.S && S.status) || {};
  const prog = st.progression || {};
  const vill = st.village || {};
  const hero = st.hero || {};
  const inv = st.inventory || {};

  // Chip 1 — village building levels (sum). "Lv 0" for pre-village.
  const bldSum = _progBuildingLevelsTotal(vill);

  // Chip 2 — highest dungeon tier cleared / max tier.
  const maxTier = Number(prog.dungeon_tier_max || 3);
  const cleared = Number(prog.highest_dungeon_tier_cleared || 0);

  // Chip 3 — best gear rarity (equipped ∪ stash). Skip if none owned.
  const bestRarity = _progBestRarity(inv);

  // Chip 4 — hero XP progress inside current level.
  const xpInLvl = Number(prog.hero_xp_in_level || 0);
  const xpNext = Number(prog.hero_xp_to_next || (100 - xpInLvl));

  // Wipe host + rebuild deterministically.
  while (host.firstChild) host.removeChild(host.firstChild);

  const chips = [];
  chips.push(_progChipEl(
    "village-buildings", "🏘️",
    (window.t ? t("progression.buildings", {n: bldSum}) : ("Village · Lv " + bldSum)),
    bldSum > 0 ? "tone-active" : "tone-dim"
  ));
  chips.push(_progChipEl(
    "dungeon-tier", "⚔️",
    (window.t ? t("progression.dungeonTier", {n: cleared, max: maxTier})
              : (cleared + "/" + maxTier)),
    cleared >= maxTier ? "tone-cap" : (cleared > 0 ? "tone-active" : "tone-dim")
  ));
  if (bestRarity) {
    const rarityLbl = (window.t ? t("progression.rarity." + bestRarity) : String(bestRarity));
    chips.push(_progChipEl("gear-rarity", "🎖️", rarityLbl, "tone-active"));
  }
  if (hero && (hero.awakened || Number(hero.level) > 0 || Number(hero.xp) > 0)) {
    chips.push(_progChipEl(
      "hero-xp", "⭐",
      (window.t ? t("progression.heroXp", {cur: xpInLvl, next: 100})
                : (xpInLvl + "/100 XP")),
      xpNext <= 20 ? "tone-cap" : "tone-active"
    ));
  }

  chips.forEach((c) => host.appendChild(c));
  host.style.display = chips.length ? "" : "none";
}

if (typeof window !== "undefined") {
  window.renderProgressionChips = renderProgressionChips;
}
