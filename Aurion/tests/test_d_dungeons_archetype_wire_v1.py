"""LOCK (D-dungeons, 2026-07-29) — the archetype wire is proven end to
end: POIs carry archetype; DUNGEON_RAID reads it; enemy squads differ
mechanically per archetype so build choice steers dungeon success.

Pre-D-dungeons gap (D1b/D2B integrity check):
  `_dungeon_poi` at map_poi_anchors_v1.py:73 emitted POIs
  `{type, key, tier, title}` with no `archetype` field, so
  `apply_dungeon_raid` (dungeon_raid.py:681) fell through to its
  `"ruins"` default for every dungeon. Phase B's narrative
  differentiation and any hope of mechanically distinct dungeons
  shipped dead.

D-dungeons wire (owner brief 2026-07-29):
  1. `_ARCHETYPE_BY_KEY` maps every shipped dungeon key to one of 6
     archetypes; `_dungeon_poi` writes `archetype` into every POI dict.
  2. `create_dungeon_enemy_squad` branches on archetype to produce
     compositions that MECHANICALLY differ:
       * ruins    — baseline, unchanged (P10 calibration pin);
       * tower    — ranged emphasis (more archers)   → punishes low HP;
       * cave     — melee swarm (militia-heavy)      → punishes low dmg;
       * beastden — heavier swarm than cave          → punishes low dmg;
       * crypt    — mid-balanced                      → generalist-friendly;
       * dragon   — pure archers (att 3.0 highest)   → punishes low HP,
                                                       rewards warden build.
  3. `dungeon_rooms_v1.json` carries flavor rooms for all 6 archetypes.
  4. Live boundary: raiding an anchored ruins vs an anchored dragon
     produces different enemy compositions in the battle payload.

These pins codify wire + mechanical distinctness. Magnitudes stay
tolerant (D5 auto-tune finalises the balance bounds).
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _archetype_by_key() -> dict:
    from game.world.map_poi_anchors_v1 import _ARCHETYPE_BY_KEY
    return dict(_ARCHETYPE_BY_KEY)


def _tier_by_key() -> dict:
    from game.world.map_poi_anchors_v1 import _TIER_BY_KEY
    return dict(_TIER_BY_KEY)


def _rooms() -> dict:
    p = ROOT / "game" / "content" / "dungeon_rooms_v1.json"
    return json.loads(p.read_text(encoding="utf-8")).get("rooms", {})


def _create_squad(tier: int, room: int, archetype: str) -> dict:
    from game.mvp.dungeon_raid import create_dungeon_enemy_squad
    return create_dungeon_enemy_squad(int(tier), int(room), str(archetype))


# --------------------------------------------------------------------- #
# Wire: POIs carry archetype.                                            #
# --------------------------------------------------------------------- #

def test_every_anchored_dungeon_key_has_archetype_v1() -> None:
    """Every key in _TIER_BY_KEY (the anchored dungeons) MUST have an
    archetype mapping. Missing = POI ships with default 'ruins' silently
    — pre-D-dungeons behaviour and the exact bug we just fixed."""
    tier_keys = set(_tier_by_key().keys())
    arch_keys = set(_archetype_by_key().keys())
    missing = tier_keys - arch_keys
    assert not missing, (
        f"D-DUNGEONS REGRESSION: {missing} anchored dungeon keys lack "
        f"archetype mapping. Every POI would default to 'ruins'."
    )


def test_dungeon_poi_writes_archetype_field_v1() -> None:
    """Regression pin: _dungeon_poi output dict must include the
    archetype field. If a future edit strips it, dungeons default to
    ruins silently."""
    from game.world.map_poi_anchors_v1 import _dungeon_poi
    for key in _tier_by_key().keys():
        poi = _dungeon_poi(key)
        assert "archetype" in poi, f"POI for {key} missing archetype field: {poi}"
        assert poi["archetype"], f"POI for {key} has empty archetype: {poi}"


def test_anchored_dungeons_cover_at_least_four_distinct_archetypes_v1() -> None:
    """Owner mandate: 5-6 archetypes dobře > 14 samey. With 5 anchored
    keys today, we want the player to encounter at least 4 distinct
    archetypes across the tier ladder (T1 ruins → T2 beastden → T2
    crypt → T3 dragon = 4). Adding tower/cave to anchor list is a
    future slice; this test pins the current variety floor."""
    tier_keys = _tier_by_key().keys()
    arch_map = _archetype_by_key()
    distinct = {arch_map.get(k) for k in tier_keys if arch_map.get(k)}
    assert len(distinct) >= 4, (
        f"D-DUNGEONS FAIL: only {len(distinct)} distinct archetypes across "
        f"anchored dungeons ({distinct}). Owner target: 4+ so the ladder "
        f"feels mechanically varied."
    )


# --------------------------------------------------------------------- #
# Rooms content covers all shipped archetypes.                           #
# --------------------------------------------------------------------- #

def test_rooms_authored_for_every_archetype_v1() -> None:
    """Every archetype in _ARCHETYPE_BY_KEY must have at least room_number
    1/2/3 authored in dungeon_rooms_v1.json — otherwise get_room_flavor_text
    falls back to hardcoded flavor and the dungeon reads generic."""
    arches = set(_archetype_by_key().values())
    rooms = _rooms()
    # Build map (archetype, room_number) → present.
    present = set()
    for r in rooms.values():
        if isinstance(r, dict):
            a = str(r.get("archetype") or "")
            n = int(r.get("room_number") or 0)
            if a and n:
                present.add((a, n))
    missing = []
    for a in sorted(arches):
        for n in (1, 2, 3):
            if (a, n) not in present:
                missing.append((a, n))
    assert not missing, (
        f"D-DUNGEONS REGRESSION: rooms missing for {missing}. Every "
        f"archetype in _ARCHETYPE_BY_KEY needs room_number 1/2/3."
    )


# --------------------------------------------------------------------- #
# Mechanical distinctness of enemy squads.                               #
# --------------------------------------------------------------------- #

def test_ruins_tier1_is_the_rps_tutorial_v1() -> None:
    """Phase 2 v4 (2026-07-31, art. 7 v2) — the tier-1 ruins baseline
    changed shape (was 6m/2a P10 calibration): the tutorial dungeon
    now teaches RPS from step one. Room 1 mixes a small militia anchor
    with cavalry defenders (via `create_dungeon_enemy_gear`) so the
    player's spear (`anti_cav`) counter is the decisive factor between a
    bare militia party (no counter → loses to raw cav stats) and a
    spear-geared corridor (counter fires → clears). Bare-fails +
    corridor-clears + arm-rail-clears are all pinned in
    test_contract_art7_calibration_v1 against this shape.
    """
    from game.mvp.dungeon_raid import create_dungeon_enemy_gear
    sq = _create_squad(1, 1, "ruins")
    gear = create_dungeon_enemy_gear(1, 1, "ruins")
    assert sq == {"militia": 2}, (
        f"art. 7 v2 REGRESSION: T1 ruins r1 militia anchor was {sq}, must "
        f"stay 2 militia."
    )
    assert gear == {"unitgear/light_cav_t1": 6}, (
        f"art. 7 v2 REGRESSION: T1 ruins r1 cavalry (spear counter target) "
        f"was {gear}, must stay 6 light_cav_t1."
    )
    # Tier 2+ ruins keeps the P10 mixed-comp baseline unchanged.
    for tier in (2, 3):
        sq2 = _create_squad(tier, 1, "ruins")
        assert "militia" in sq2 and "archer" in sq2, (
            f"tier {tier} ruins must keep the pre-Phase-2-v4 militia+archer "
            f"mix; got {sq2}"
        )


def test_dragon_archetype_is_pure_ranged_burst_v1() -> None:
    """Dragon = few high-attack archers, zero militia. Punishes low HP
    parties. The zero-militia + all-archer composition is what makes
    'take dragon without hp buffer = losses spike' true mechanically."""
    for tier in (1, 2, 3):
        for room in (1, 2, 3):
            sq = _create_squad(tier, room, "dragon")
            assert sq.get("militia", 0) == 0, (
                f"D-DUNGEONS FAIL: dragon T{tier}r{room} has militia={sq.get('militia')}, "
                f"expected 0 — the archetype's identity is 'few strong ranged'."
            )
            assert sq.get("archer", 0) > 0, (
                f"D-DUNGEONS FAIL: dragon T{tier}r{room} has no archers ({sq})."
            )


def test_swarm_archetypes_have_zero_archers_v1() -> None:
    """cave + beastden = melee swarms. Zero archers so damage is the
    axis the player must invest in (each archer would be a huge burst
    threat that shifts the tension)."""
    for arch in ("cave", "beastden"):
        for tier in (1, 2, 3):
            for room in (1, 2, 3):
                sq = _create_squad(tier, room, arch)
                assert sq.get("archer", 0) == 0, (
                    f"D-DUNGEONS FAIL: {arch} T{tier}r{room} has archer={sq.get('archer')}, "
                    f"expected 0 — swarm archetypes stay pure melee."
                )


def test_beastden_has_more_militia_than_cave_v1() -> None:
    """beastden is the HEAVIER swarm variant. If ever cave >= beastden
    on militia count, the two archetypes collapse into one."""
    for tier in (1, 2, 3):
        for room in (1, 2, 3):
            c = _create_squad(tier, room, "cave").get("militia", 0)
            b = _create_squad(tier, room, "beastden").get("militia", 0)
            assert b > c, (
                f"D-DUNGEONS FAIL: beastden T{tier}r{room} militia={b} not > "
                f"cave militia={c}. Owner brief: beastden should be the "
                f"heavier swarm."
            )


def test_tower_archer_ratio_exceeds_ruins_v1() -> None:
    """Tower's identity is ranged emphasis: MORE archers than ruins at
    the same (tier, room). Otherwise tower is just 'fewer enemies than
    ruins' and its punishment shape (burst-damage → low HP) doesn't
    read."""
    for tier in (1, 2, 3):
        for room in (1, 2, 3):
            t_arch = _create_squad(tier, room, "tower").get("archer", 0)
            r_arch = _create_squad(tier, room, "ruins").get("archer", 0)
            assert t_arch > r_arch, (
                f"D-DUNGEONS FAIL: tower T{tier}r{room} archers={t_arch} not > "
                f"ruins archers={r_arch}."
            )


def test_two_anchored_archetypes_produce_different_squads_v1() -> None:
    """Boundary: raiding the two live archetypes at different tiers must
    produce distinct enemy compositions. If bandit_camp_01 (T2 beastden)
    and cave_01 (T3 dragon) produced the same {militia, archer} shape,
    the archetype wire would be cosmetic — no mechanical distinction."""
    from game.world.map_poi_anchors_v1 import _dungeon_poi
    bandit = _dungeon_poi("bandit_camp_01")
    dragon = _dungeon_poi("cave_01")
    bandit_sq = _create_squad(bandit["tier"], 2, bandit["archetype"])
    dragon_sq = _create_squad(dragon["tier"], 2, dragon["archetype"])
    assert bandit_sq != dragon_sq, (
        f"D-DUNGEONS BOUNDARY FAIL: bandit_camp_01 (beastden T2r2)={bandit_sq} "
        f"matches cave_01 (dragon T3r2)={dragon_sq}. Different archetypes "
        f"must produce different compositions."
    )
    # And the shape matches the archetype identity.
    assert bandit_sq["archer"] == 0, f"beastden shouldn't have archers: {bandit_sq}"
    assert dragon_sq["militia"] == 0, f"dragon shouldn't have militia: {dragon_sq}"


def test_scaling_stays_monotone_within_a_tier_v1() -> None:
    """Within a single archetype AT A FIXED TIER, rooms 1→2→3 must grow
    (or stay equal). A player pushing deeper in ONE dungeon run
    shouldn't hit a softer mid-room. Cross-tier drops (T1r3 → T2r1) are
    fine — new dungeon starts fresh from room 1."""
    for arch in ("ruins", "tower", "cave", "beastden", "crypt", "dragon"):
        for tier in (1, 2, 3):
            prev = -1
            for room in (1, 2, 3):
                sq = _create_squad(tier, room, arch)
                total = int(sq.get("militia", 0)) + int(sq.get("archer", 0))
                assert total >= prev, (
                    f"D-DUNGEONS PACING FAIL: {arch} T{tier}r{room} total={total} "
                    f"< previous={prev}. Rooms 1→2→3 must not soften mid-run."
                )
                prev = total


def test_scaling_stays_monotone_across_tiers_v1() -> None:
    """At the SAME room number, tier 1 → 2 → 3 must grow. A T3 room 1
    shouldn't be easier than a T1 room 1 for the same archetype — tier
    is the primary difficulty axis."""
    for arch in ("ruins", "tower", "cave", "beastden", "crypt", "dragon"):
        for room in (1, 2, 3):
            prev = -1
            for tier in (1, 2, 3):
                sq = _create_squad(tier, room, arch)
                total = int(sq.get("militia", 0)) + int(sq.get("archer", 0))
                assert total >= prev, (
                    f"D-DUNGEONS TIER SCALING FAIL: {arch} T{tier}r{room} total="
                    f"{total} < T{tier-1}r{room}={prev}. Higher tier same room "
                    f"must not be softer."
                )
                prev = total
