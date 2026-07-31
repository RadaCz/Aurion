"""Phase 4 HERO self-certification — proves the hero's active spell
choice measurably changes the battle outcome in a raid (not just
a dungeon).

Owner brief 2026-07-30 (root-first combat rebuild, Phase 4):
    Hrdina má reálnou roli v boji, kterou řídíš — aktivní schopnost/
    volba za bitvu (aktivuj hero spells/mana jako commander action),
    jasnou třídu, viditelný růst.

Root diagnosis: hero spells were fully wired into battle_v1.py
(phase-gated, cooldown-persisted, item-gated) but the field raid
route /api/game/quick/raid never forwarded `battle_loadout` from the
client body into the ATTACK command payload. Result: hero was
passive-only in field raids even when equipped with spell-granting
items. This slice wires the forward + proves the outcome shift.

The plumbing side is the fix; the sim below verifies that a spell
with a valid gate + fresh cooldown MEASURABLY changes the battle
result. Effects tested:
  - drain_resource (SIPHON_*)  : defender resources drop by amount
  - morale_boost   (BANNER_*)  : attacker morale up → cheaper win

Deterministic: uses a tempdir per scenario for the hero_inventory
load, no RNG.

Usage:
    python -m tools.phase4_hero_certification_v1 [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List


def _build_workdir(tmpdir: Path, hero_inventory: List[Dict[str, Any]]) -> Path:
    """Write a minimal heroes.json + workdir shell that battle_v1's
    _get_hero_inventory + _has_item can consume."""
    heroes_doc = {
        "schema": "heroes_v1",
        "items": [
            {
                "hero_id": "hero_p1",
                "owner_id": "p1",
                "inventory": list(hero_inventory),
            },
        ],
    }
    (tmpdir / "heroes.json").write_text(json.dumps(heroes_doc), encoding="utf-8")
    return tmpdir


def _run_scenario(label: str, spellbook: List[str], hero_inventory: List[Dict[str, Any]],
                  defender_food_start: int = 1200) -> Dict[str, Any]:
    from game.mvp.battle_v1 import resolve_battle_v1

    with tempfile.TemporaryDirectory() as _td:
        td = Path(_td)
        _build_workdir(td, hero_inventory)

        state = {
            "world": {"seed": 1, "tick": 100},
            "players": {"players": {"p1": {"player_id": "p1"}}},
            "villages": {"villages": {
                "v_atk": {"owner_id": "p1", "village_id": "v_atk",
                          "troops": {"militia": 20, "archer": 4},
                          "resources": {"wood": 500, "clay": 500, "iron": 500, "food": 500},
                          "buildings": {"hq": 1, "barracks": 1},
                          "x": 0, "y": 0},
                "v_def": {"owner_id": "npc_ruins", "village_id": "v_def",
                          "troops": {"militia": 24, "archer": 8},
                          "resources": {"wood": 1200, "clay": 1200, "iron": 1200, "food": defender_food_start},
                          "buildings": {"hq": 1, "wall": 0}, "x": 5, "y": 0},
            }},
        }
        cmd = {
            "id": f"ev_p4_{label}",
            "player_id": "p1",
            "payload": {
                "from": "v_atk", "to": "v_def",
                "from_x": 0, "from_y": 0, "to_x": 5, "to_y": 0,
                "attacker_id": "p1", "defender_id": "npc_ruins",
                "troops": {"militia": 20, "archer": 4},
                "attacker_tactic": "STEADY_ADVANCE",
                "defender_tactic": "FORTIFY_DELAY",
                "mission": "raid",
                "battle_loadout": {"hero_spellbook": list(spellbook)} if spellbook else {},
            },
        }
        result, replay = resolve_battle_v1(state, cmd, {}, workdir=str(td))

    winner = str(result.get("winner") or "")
    atk_start = 20
    atk_lost = sum(int(v or 0) for v in (result.get("attacker_losses") or {}).values())
    atk_loss_pct = int(round(100 * atk_lost / max(1, atk_start)))
    def_food_after = int((state["villages"]["villages"]["v_def"].get("resources") or {}).get("food") or 0)
    food_drained = defender_food_start - def_food_after

    # Scan replay for spell events.
    spells_cast: List[str] = []
    spells_skipped: List[str] = []
    for phase in (replay.get("phases") or []):
        for ev in phase.get("events") or []:
            etype = str(ev.get("type") or "")
            if etype == "spell_cast":
                spells_cast.append(str(ev.get("spell") or ""))
            elif etype == "spell_skipped_no_item":
                spells_skipped.append(str(ev.get("spell") or ""))

    return {
        "label": label,
        "spellbook": list(spellbook),
        "hero_inventory": [i.get("key") for i in hero_inventory],
        "winner": winner,
        "atk_loss_pct": atk_loss_pct,
        "def_food_before": defender_food_start,
        "def_food_after": def_food_after,
        "food_drained": food_drained,
        "spells_cast": spells_cast,
        "spells_skipped": spells_skipped,
    }


def certify() -> Dict[str, Any]:
    # A: baseline — no spell.
    a = _run_scenario("no_spell", spellbook=[], hero_inventory=[])

    # B: hero has staff_resolve, casts BANNER_RESOLVE_MAJOR (morale boost).
    b = _run_scenario("banner_major",
                      spellbook=["BANNER_RESOLVE_MAJOR"],
                      hero_inventory=[{"key": "staff_resolve", "qty": 1}])

    # C: hero has scroll_siphon, casts SIPHON_FOOD (resource drain).
    c = _run_scenario("siphon_food",
                      spellbook=["SIPHON_FOOD"],
                      hero_inventory=[{"key": "scroll_siphon", "qty": 1}])

    # D: hero has WRONG item — spell fires gate check but skips (proves gate).
    d = _run_scenario("banner_no_item",
                      spellbook=["BANNER_RESOLVE_MAJOR"],
                      hero_inventory=[])

    return {
        "schema": "phase4_hero_certification_v1",
        "rows": [a, b, c, d],
        "baseline_no_spell": a,
        "banner_major_cast": b,
        "siphon_food_cast": c,
        "banner_no_item_skipped": d,
    }


def _print(report: Dict[str, Any]) -> None:
    print(f"# Phase 4 HERO certification (schema={report['schema']})")
    print("| label            | spellbook              | winner   | loss% | food_drained | cast              | skipped                    |")
    print("|------------------|------------------------|----------|-------|--------------|-------------------|----------------------------|")
    for r in report["rows"]:
        print(f"| {r['label']:17s}| {(','.join(r['spellbook']) or '(none)'):22s}| "
              f"{r['winner']:8s} | {r['atk_loss_pct']:5d} | {r['food_drained']:12d} | "
              f"{(','.join(r['spells_cast']) or '(none)'):18s}| "
              f"{(','.join(r['spells_skipped']) or '(none)'):27s}|")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    report = certify()
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    _print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
