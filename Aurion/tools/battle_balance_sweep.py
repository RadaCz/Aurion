#!/usr/bin/env python3
"""Battle balance sweep (deterministic).

Runs a set of synthetic battles across tactics and optional battle spells,
producing a JSON report that helps tune tactics_v1 / battle_spells_v1.

No RNG. No network. File-based temp workdir only.
"""

from __future__ import annotations
import argparse, json, tempfile, os
from pathlib import Path
from typing import Any, Dict, List, Tuple

from game.mvp.battle_v1 import resolve_battle_v1, canonical_dumps

from aurion_core.path_policy import guard_repo_write

def _write_json(p: Path, obj: Any) -> None:
    # Canonical output: stable across runs and safe as an artifact.
    p.write_text(canonical_dumps(obj) + "\n", encoding="utf-8")

def _mk_state() -> Dict[str, Any]:
    return {
        "world": {"tick": 10},
        "players": {"players": {"p1": {"player_id": "p1", "name": "A"}, "p2": {"player_id": "p2", "name": "B"}}},
        "villages": {"villages": {
            "v1": {"village_id": "v1", "owner_id": "p1", "troops": {"militia": 10}, "resources": {"food": 200, "wood": 200, "iron": 200}},
            "v2": {"village_id": "v2", "owner_id": "p2", "troops": {"militia": 10}, "resources": {"food": 200, "wood": 200, "iron": 200}},
        }},
    }

def _mk_attack(att_tac: str, def_tac: str, spell: str | None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "from_village_id": "v1",
        "to_village_id": "v2",
        "troops": {"militia": 8},
        "attacker_tactic": att_tac,
        "defender_tactic": def_tac,
    }
    if spell:
        payload["battle_loadout"] = {"hero_spellbook": [spell]}
    return {"id": f"sim_{att_tac}_{def_tac}_{spell or 'none'}", "type": "ATTACK", "player_id": "p1", "payload": payload, "execute_tick": 10}

def _extract_clash_damage(replay: Dict[str, Any]) -> Tuple[int, int]:
    atk = 0
    dfd = 0
    for ph in replay.get("phases", []) or []:
        if str(ph.get("id") or "") != "clash":
            continue
        for ev in ph.get("events", []) or []:
            if not isinstance(ev, dict): 
                continue
            if ev.get("type") == "damage":
                if ev.get("side") == "attacker":
                    atk += int(ev.get("amount") or 0)
                elif ev.get("side") == "defender":
                    dfd += int(ev.get("amount") or 0)
    return atk, dfd

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="exports/battle_balance_report.json")
    ap.add_argument("--spell", default="", help="Optional spell id to include (e.g. SIPHON_FOOD)")
    args = ap.parse_args()

    out_path = guard_repo_write(Path(args.out))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # temp workdir with heroes.json
    with tempfile.TemporaryDirectory(prefix="aurion_battle_sweep_") as td:
        wd = Path(td)
        heroes = {"items": [{"hero_id": "h1", "owner_id": "p1", "inventory": [{"item_id":"sc", "type":"scroll", "key":"scroll_siphon", "qty": 99}], "spell_cooldowns": {}}]}
        _write_json(wd/"heroes.json", heroes)

        state = _mk_state()
        # tactics list from config file (loaded by resolver)
        # We read it for enumeration.
        cfg = json.loads((Path(__file__).resolve().parents[1] / "game" / "content" / "battle" / "tactics_v1.json").read_text("utf-8"))
        tactics = sorted(list((cfg.get("tactics") or {}).keys()))
        spell = args.spell.strip() or None

        rows: List[Dict[str, Any]] = []
        for att in tactics:
            for dff in tactics:
                cmd = _mk_attack(att, dff, spell)
                res, replay = resolve_battle_v1(state=_mk_state(), attack_cmd=cmd, config={}, workdir=str(wd))
                atk_d, def_d = _extract_clash_damage(replay)
                rows.append({
                    "attacker_tactic": att,
                    "defender_tactic": dff,
                    "spell": spell or "",
                    "winner": (replay.get("outcome") or {}).get("winner",""),
                    "clash_attacker_damage": atk_d,
                    "clash_defender_damage": def_d,
                })

        report = {
            "schema": "battle_balance_report_v1",
            "spell": spell or "",
            "tactics": tactics,
            "rows": rows,
        }
        _write_json(out_path, report)

    print(f"Wrote {out_path}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
