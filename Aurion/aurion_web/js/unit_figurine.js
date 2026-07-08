"use strict";
/* Unit figurines + weapon identity.
   Surfaces the weapon identity the backend already knows — base units from
   game/content/units/units_v1.json (spear infantry / bow ranged / recon), and
   the role upgrades from game/content/gear/gear_roles_v1.json (militia->phalanx
   spear wall or reaver sword; archer->ranger bow or assassin dagger). No new
   mechanic, no balance: we only render the existing roster as real pieces. */

/* Base weapon per playable unit (units_v1.json tags: spear_t1 base infantry,
   archer_t1 ranged, scout = recon). */
const UNIT_BASE_WEAPON = {"militia":"spear","archer":"bow","scout":"dagger"};
/* Role upgrades, weapon consistent with gear_roles_v1.json from_unit. */
const ROLE_WEAPON = {"phalanx":"spear","reaver":"sword","ranger":"bow","assassin":"dagger"};

function unitWeaponId(unitKey) {
  const k = String(unitKey || "").toLowerCase();
  return ROLE_WEAPON[k] || UNIT_BASE_WEAPON[k] || "spear";
}
function unitWeaponLabel(unitKey) {
  const key = "weapon." + unitWeaponId(unitKey);
  return (typeof t === "function" && t(key) !== key) ? t(key) : unitWeaponId(unitKey);
}
function unitSpriteSrc(unitKey, side) {
  const k = String(unitKey || "").toLowerCase();
  if (k.indexOf("arch") >= 0 || k === "ranger") return "assets/ui/unit_archer.svg";
  if (k === "scout" || k === "assassin") return "assets/ui/unit_scout.svg";
  if (k === "phalanx" || String(side || "") === "def") return "assets/ui/unit_defender.svg";
  return "assets/ui/unit_militia.svg";
}
/* A real parchment figurine. Keeps the legacy unit-sil class as a styling hook /
   graceful fallback; the SVG piece is the visible art. */
function unitFigurineHtml(unitKey, opts) {
  const o = opts || {};
  const k = String(unitKey || "").toLowerCase();
  const src = unitSpriteSrc(k, o.side);
  const sz = Math.max(16, Math.floor(Number(o.size) || 36));
  const esc = (typeof escHtml === "function") ? escHtml : (s) => String(s);
  return `<span class="unit-fig unit-sil unit-sil-${esc(k)}" data-unit="${esc(k)}" data-weapon="${esc(unitWeaponId(k))}" style="width:${sz}px;height:${sz}px" aria-hidden="true"><img class="unit-fig-img" src="${src}" alt="" loading="lazy"/></span>`;
}
function unitWeaponChipHtml(unitKey) {
  const k = String(unitKey || "").toLowerCase();
  const esc = (typeof escHtml === "function") ? escHtml : (s) => String(s);
  return `<span class="unit-weapon-chip" data-weapon="${esc(unitWeaponId(k))}" data-testid="unit-weapon-${esc(k)}">${esc(unitWeaponLabel(k))}</span>`;
}

window.unitWeaponId=unitWeaponId;
window.unitWeaponLabel=unitWeaponLabel;
window.unitSpriteSrc=unitSpriteSrc;
window.unitFigurineHtml=unitFigurineHtml;
window.unitWeaponChipHtml=unitWeaponChipHtml;
