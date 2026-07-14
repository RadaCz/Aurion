"""Gear drop tables consistency guard (2026-07-14 arch guard).

`game/gear/hero_gear_drop_contract_v1.validate_content_hero_gear_drop_tables`
already implements the invariant: every dungeon-tier rarity with a
non-zero weight must have at least one template of that rarity in
gear_v1.json. It was never wired into the test suite — the validator
would only run if a manual proof tool invoked it.

This guard invokes it directly. A future edit that:
- adds a rarity_weight for a rarity with no templates, or
- removes the last template of a rarity that's still weighted,
would leave `resolve_hero_gear_drop` raising
`HeroGearDropContractError` at drop time (real player-visible crash).
The guard catches this at commit time.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_gear_drop_tables_contract_clean_v1() -> None:
    from game.gear.hero_gear_drop_contract_v1 import validate_content_hero_gear_drop_tables

    violations = validate_content_hero_gear_drop_tables(repo_root=ROOT)
    assert violations == [], (
        "gear drop tables violate content contract:\n  " + "\n  ".join(violations)
    )


def test_every_weighted_rarity_has_at_least_one_template_v1() -> None:
    """Direct assertion (in-test computation) so a failure message names
    the specific rarity/tier that lost coverage."""
    import json

    gear = json.loads(
        (ROOT / "game" / "content" / "gear_v1.json").read_text(encoding="utf-8")
    )
    gdt = json.loads(
        (ROOT / "game" / "content" / "gear_drop_tables_v1.json").read_text(encoding="utf-8")
    )
    temps_by_rarity: dict[str, int] = {}
    for t in gear.get("gear_templates", []):
        if isinstance(t, dict):
            r = str(t.get("rarity") or "")
            temps_by_rarity[r] = temps_by_rarity.get(r, 0) + 1

    hero = gdt.get("hero_gear_drops", {}).get("dungeon_tier_tables", {})
    missing = []
    for tier, table in sorted(hero.items()):
        rw = (table or {}).get("rarity_weights") or {}
        for rarity, weight in rw.items():
            if int(weight or 0) > 0 and int(temps_by_rarity.get(str(rarity), 0)) == 0:
                missing.append(
                    f"tier {tier}: rarity {rarity!r} weight={weight} but 0 templates"
                )
    assert not missing, (
        "drop tables reference rarities without any templates — player crashes on roll:\n  "
        + "\n  ".join(missing)
    )
