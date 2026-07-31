"""LOCK (Phase 2 v2 enemy read, 2026-07-30) — the pre-fight enemy
read carries counter-relevant TYPE/TAG, not just counts.

Owner strengthen 2026-07-30: "3-way RPS, který hráč neumí přečíst,
je jen 'prohrál jsem a nevím proč'. Enemy read musí nést counter-
relevantní typ/tag, ne jen počty."

Server:
  - scout_intel_v1._enemy_archetype_from_troops picks dominant tag
    family (infantry/ranged/cavalry) and maps it to the counter tag
    that hurts it most (anti_infantry/anti_ranged/anti_cav).
  - defense_estimate.enemy_archetype carries family + counter_tag +
    counter_hint_key + family_share_pct.

Client:
  - combat.js enemyEstimateHtml renders inline archetype chip with
    icon + share % + counter hint, testid=enemy-archetype.

i18n:
  - en.js + cs.js carry combat.enemy.archetype.* and
    combat.enemy.counter.* keys.

Invariants:
  1. INFANTRY-dominant troops → family=infantry, counter=anti_infantry.
  2. RANGED-dominant → family=ranged, counter=anti_ranged.
  3. CAVALRY-dominant → family=cavalry, counter=anti_cav.
  4. Empty troops → family=unknown, counter=None.
  5. defense_estimate carries enemy_archetype field.
  6. combat.js enemyEstimateHtml renders enemy-archetype testid.
  7. en.js + cs.js carry all archetype + counter i18n keys.
"""

from __future__ import annotations

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def tags_map() -> dict:
    from game.mvp.scout_intel_v1 import _load_unit_tags_map
    return _load_unit_tags_map()


# ── server-side archetype detection ────────────────────────────────

def test_infantry_horde_reads_as_infantry_counter_v1(tags_map) -> None:
    from game.mvp.scout_intel_v1 import _enemy_archetype_from_troops
    a = _enemy_archetype_from_troops({"militia": 20}, tags_map)
    assert a["family"] == "infantry", f"expected infantry family, got {a['family']}"
    assert a["counter_tag"] == "anti_infantry"
    assert "anti_infantry" in a["counter_hint_key"]


def test_ranged_keep_reads_as_ranged_counter_v1(tags_map) -> None:
    from game.mvp.scout_intel_v1 import _enemy_archetype_from_troops
    a = _enemy_archetype_from_troops({"archer": 20, "militia": 4}, tags_map)
    assert a["family"] == "ranged"
    assert a["counter_tag"] == "anti_ranged"


def test_cavalry_horde_reads_as_cavalry_counter_v1(tags_map) -> None:
    from game.mvp.scout_intel_v1 import _enemy_archetype_from_troops
    a = _enemy_archetype_from_troops({"light_cav_t1": 15, "heavy_cav_t1": 5}, tags_map)
    assert a["family"] == "cavalry"
    assert a["counter_tag"] == "anti_cav"
    assert "anti_cav" in a["counter_hint_key"]


def test_empty_troops_returns_unknown_v1(tags_map) -> None:
    from game.mvp.scout_intel_v1 import _enemy_archetype_from_troops
    a = _enemy_archetype_from_troops({}, tags_map)
    assert a["family"] == "unknown"
    assert a["counter_tag"] is None


# ── defense_estimate wire ──────────────────────────────────────────

def test_defense_estimate_carries_enemy_archetype_v1() -> None:
    """scout_intel.build_scout_intel emits defense_estimate with the
    enemy_archetype field when the tile is scouted."""
    src = (ROOT / "game" / "mvp" / "scout_intel_v1.py").read_text(encoding="utf-8")
    assert '"enemy_archetype": archetype' in src, (
        "scout_intel_v1 no longer emits defense_estimate.enemy_archetype"
    )
    assert "_enemy_archetype_from_troops" in src


# ── client-side chip ──────────────────────────────────────────────

def test_combat_js_renders_enemy_archetype_chip_v1() -> None:
    src = (ROOT / "aurion_web" / "js" / "combat.js").read_text(encoding="utf-8")
    assert 'data-testid="enemy-archetype"' in src, (
        "combat.js no longer renders the enemy-archetype chip"
    )
    assert 'enemy_archetype' in src


# ── i18n ──────────────────────────────────────────────────────────

REQUIRED_KEYS = (
    "combat.enemy.archetype.unknown",
    "combat.enemy.archetype.infantry",
    "combat.enemy.archetype.ranged",
    "combat.enemy.archetype.cavalry",
    "combat.enemy.counter.none",
    "combat.enemy.counter.anti_infantry",
    "combat.enemy.counter.anti_ranged",
    "combat.enemy.counter.anti_cav",
)


def test_en_i18n_has_enemy_read_keys_v1() -> None:
    en = (ROOT / "aurion_web" / "i18n" / "en.js").read_text(encoding="utf-8")
    missing = [k for k in REQUIRED_KEYS if f'"{k}"' not in en]
    assert not missing, f"en.js missing archetype/counter keys: {missing}"


def test_cs_i18n_has_enemy_read_keys_v1() -> None:
    cs = (ROOT / "aurion_web" / "i18n" / "cs.js").read_text(encoding="utf-8")
    missing = [k for k in REQUIRED_KEYS if f'"{k}"' not in cs]
    assert not missing, f"cs.js missing archetype/counter keys: {missing}"
