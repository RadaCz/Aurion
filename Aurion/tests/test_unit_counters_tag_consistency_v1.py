"""Unit-counters ↔ unit-tags consistency guard (2026-07-14 arch guard).

`counters_v1.json` defines attacker_tag / defender_tag rules. Every tag
should appear on ≥1 unit in `units_v1.json.units[*].tags` — otherwise the
rule is dead code (can never fire on a real player's attack).

Three tags are currently "reserved for future units/structures" and are
allowed to sit dead:
  - anti_siege attacker_tag (no anti-siege units yet)
  - wall defender_tag (walls are a building, not a unit)
  - defense_structures defender_tag (no combat-participant defense structures yet)

Enumerated below. If a NEW unmatched tag appears, the guard fails —
either wire it (add a unit with that tag) or add it to KNOWN_RESERVED
with a written reason. Prevents silent drift.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_COUNTERS = ROOT / "game" / "content" / "units" / "counters_v1.json"
_UNITS = ROOT / "game" / "content" / "units" / "units_v1.json"

# Rules the design deliberately keeps as reserved slots. Adding one here
# means "acknowledged dead, kept as intent for a future unit/structure."
KNOWN_RESERVED_ATTACKER_TAGS: set[str] = {
    # anti-siege: no anti-siege units shipped yet
    "anti_siege",
}
KNOWN_RESERVED_DEFENDER_TAGS: set[str] = {
    # wall/defense_structures: walls are buildings, not combat-participant
    # units. Reserved for a future "wall as target" or "defense structure
    # as target" mechanic.
    "wall",
    "defense_structures",
}


def _unit_tags() -> set[str]:
    doc = json.loads(_UNITS.read_text(encoding="utf-8"))
    units = doc.get("units", {})
    seq = units.values() if isinstance(units, dict) else (units or [])
    all_tags: set[str] = set()
    for entry in seq:
        if isinstance(entry, dict):
            for t in (entry.get("tags") or []):
                all_tags.add(str(t))
    return all_tags


def _rules() -> list[dict]:
    doc = json.loads(_COUNTERS.read_text(encoding="utf-8"))
    return [r for r in (doc.get("rules") or []) if isinstance(r, dict)]


def test_attacker_tags_covered_or_reserved_v1() -> None:
    tags = _unit_tags()
    unmatched: list[str] = []
    for r in _rules():
        at = str(r.get("attacker_tag") or "")
        if not at:
            continue
        if at in tags:
            continue
        if at in KNOWN_RESERVED_ATTACKER_TAGS:
            continue
        unmatched.append(
            f"rule '{at} -> {r.get('defender_tag')!r}': attacker_tag {at!r} on no unit "
            f"AND not in KNOWN_RESERVED_ATTACKER_TAGS"
        )
    assert not unmatched, (
        "NEW dead counter rules — wire a unit with that tag OR add the tag to "
        "KNOWN_RESERVED_ATTACKER_TAGS in this test file with a written reason:\n  "
        + "\n  ".join(unmatched)
    )


def test_defender_tags_covered_or_reserved_v1() -> None:
    tags = _unit_tags()
    unmatched: list[str] = []
    for r in _rules():
        dt = str(r.get("defender_tag") or "")
        if not dt:
            continue
        if dt in tags:
            continue
        if dt in KNOWN_RESERVED_DEFENDER_TAGS:
            continue
        unmatched.append(
            f"rule '{r.get('attacker_tag')!r} -> {dt}': defender_tag {dt!r} on no unit "
            f"AND not in KNOWN_RESERVED_DEFENDER_TAGS"
        )
    assert not unmatched, (
        "NEW dead counter rules — wire a unit with that tag OR add the tag to "
        "KNOWN_RESERVED_DEFENDER_TAGS in this test file with a written reason:\n  "
        + "\n  ".join(unmatched)
    )


def test_reserved_tag_list_stays_small_v1() -> None:
    """Sanity — if the reserved list grows past ~5 entries, the counter
    contract is drifting away from real gameplay and should be pruned."""
    total = len(KNOWN_RESERVED_ATTACKER_TAGS) + len(KNOWN_RESERVED_DEFENDER_TAGS)
    assert total <= 5, (
        f"KNOWN_RESERVED sets total {total} > 5 — too many dead rules, "
        "either wire them or cut the rules and shrink the list"
    )
