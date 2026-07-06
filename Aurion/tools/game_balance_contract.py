from __future__ import annotations

"""Balance contract (fun ranges) for multiple canonical scenarios.

This is not a balancer; it is a guardrail:
- keep winrates away from 0.0/1.0 where intended
- keep loot under deterministic caps
- keep casualties within sane bounds

No RNG, no wall-clock.
"""

import argparse
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.game_balance_probe import resolve_battle_v1, _mk_state  # type: ignore


def _loot_cap(state: Dict[str, Any]) -> int:
    v2 = (((state.get("villages") or {}).get("villages") or {}).get("v2") or {})
    res = (v2.get("resources") or {}) if isinstance(v2.get("resources"), dict) else {}
    total = 0
    for k in sorted(res.keys()):
        try:
            total += int(res.get(k) or 0)
        except (ValueError, TypeError):
            total += 0
    return int(total)


def _run_scenario(*, battles: int, troops_atk_base: int, troops_def_base: int, resources_def: int) -> Dict[str, Any]:
    loot_totals: List[int] = []
    cas_ratios: List[float] = []
    wins_att = 0
    loot_cap_exceeded = False

    tactics = ["balanced", "aggressive", "defensive"]

    for i in range(int(battles)):
        att_t = tactics[i % len(tactics)]
        def_t = tactics[(i * 3) % len(tactics)]

        troops_atk = int(troops_atk_base + (i % 3))
        troops_def = int(troops_def_base + ((i + 1) % 3))
        state = _mk_state(troops_atk=troops_atk, troops_def=troops_def, resources_def=int(resources_def))

        cmd = {
            "id": f"contract_{troops_atk_base}_{troops_def_base}_{resources_def}_{i}",
            "type": "ATTACK",
            "player_id": "p1",
            "payload": {
                "from_village_id": "v1",
                "to_village_id": "v2",
                "troops": {"militia": int(max(1, troops_atk - 2))},
                "attacker_tactic": str(att_t),
                "defender_tactic": str(def_t),
            },
            "execute_tick": 10,
        }

        res, _replay = resolve_battle_v1(state=state, attack_cmd=cmd, config={}, workdir="")
        if str(res.get("winner") or "") == "attacker":
            wins_att += 1

        loot = res.get("loot") if isinstance(res.get("loot"), dict) else {}
        loot_total = sum(int(loot.get(k) or 0) for k in sorted(loot.keys()))
        loot_totals.append(int(loot_total))
        if int(loot_total) > int(_loot_cap(state)):
            loot_cap_exceeded = True

        al = res.get("attacker_losses") if isinstance(res.get("attacker_losses"), dict) else {}
        dl = res.get("defender_losses") if isinstance(res.get("defender_losses"), dict) else {}
        cas_total = sum(int(al.get(k) or 0) for k in sorted(al.keys())) + sum(int(dl.get(k) or 0) for k in sorted(dl.keys()))
        total_units = int((cmd.get("payload") or {}).get("troops", {}).get("militia") or 0) + int(troops_def)
        ratio = float(cas_total) / float(total_units) if total_units > 0 else 0.0
        cas_ratios.append(float(ratio))

    winrate = wins_att / float(battles) if battles else 0.0
    avg_loot = sum(loot_totals) / float(len(loot_totals)) if loot_totals else 0.0
    max_loot = max(loot_totals) if loot_totals else 0

    avg_ratio = sum(cas_ratios) / float(len(cas_ratios)) if cas_ratios else 0.0
    max_ratio = max(cas_ratios) if cas_ratios else 0.0

    return {
        "battles": int(battles),
        "winrate_attacker": float(winrate),
        "avg_loot_total": float(avg_loot),
        "max_loot_total": int(max_loot),
        "avg_casualty_ratio": float(avg_ratio),
        "max_casualty_ratio": float(max_ratio),
        "loot_cap_exceeded": bool(loot_cap_exceeded),
    }


def run_balance_contract(repo_root: Path, battles: int = 100) -> Dict[str, Any]:
    scenarios: List[Tuple[str, Dict[str, Any], Dict[str, Any]]] = []

    scenarios.append(
        (
            "pvp_mirror_mid",
            {"troops_atk_base": 10, "troops_def_base": 9, "resources_def": 650},
            {"winrate_min": 0.15, "winrate_max": 0.55, "max_casualty_ratio": 0.95},
        )
    )
    scenarios.append(
        (
            "pvp_attacker_strong",
            {"troops_atk_base": 12, "troops_def_base": 9, "resources_def": 650},
            {"winrate_min": 0.20, "winrate_max": 0.60, "max_casualty_ratio": 0.95},
        )
    )
    scenarios.append(
        (
            "raid_rich_target",
            {"troops_atk_base": 11, "troops_def_base": 10, "resources_def": 1400},
            {"winrate_min": 0.15, "winrate_max": 0.60, "max_casualty_ratio": 0.98},
        )
    )

    out_scenarios: List[Dict[str, Any]] = []
    ok = True

    for name, params, bands in scenarios:
        r = _run_scenario(battles=int(battles), **params)
        reasons: List[str] = []

        wr = float(r.get("winrate_attacker") or 0.0)
        if not (float(bands["winrate_min"]) <= wr <= float(bands["winrate_max"])):
            ok = False
            reasons.append("winrate_out_of_band")

        if bool(r.get("loot_cap_exceeded")):
            ok = False
            reasons.append("loot_cap_exceeded")

        if float(r.get("max_casualty_ratio") or 0.0) > float(bands["max_casualty_ratio"]):
            ok = False
            reasons.append("casualty_ratio_too_high")

        out_scenarios.append(
            {
                "name": str(name),
                "params": dict(params),
                "bands": dict(bands),
                "result": dict(r),
                "ok": len(reasons) == 0,
                "reasons": list(reasons),
            }
        )

    return {
        "schema": "balance_contract_v1",
        "battles_per_scenario": int(battles),
        "ok": bool(ok),
        "scenarios": out_scenarios,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--battles", type=int, default=100)
    ap.add_argument("--out", default="exports/balance_contract.json")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    out_path = Path(args.out)
    guard_repo_write(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    doc = run_balance_contract(repo_root=repo_root, battles=int(args.battles))
    out_path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0 if bool(doc.get("ok")) else 2


if __name__ == "__main__":
    raise SystemExit(main())
