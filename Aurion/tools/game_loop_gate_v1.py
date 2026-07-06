"""Aurion Game Loop Gate v1 (Patch 720).

Hard gate for the Game Loop Depth phase (711-719). Aggregates the clarity/loop
contracts that together prove the player loop is readable end to end:

  village → research → crafting → squad → hero → dungeon → pvp → map guidance.

Contracts:
  711 village_economy_clarity
  712 building_queue_v2
  713 research_progression
  714 crafting_loop
  715 hero_role
  716 gear_squad_training
  717 pve_dungeon_report_v2
  718 pvp_duel
  719 map_guidance

Prints GAME_LOOP_GATE_PASS or GAME_LOOP_GATE_FAIL.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_CONTRACTS = [
    ("711_village_economy",  "tools.village_economy_clarity_contract_v1"),
    ("712_building_queue",   "tools.building_queue_v2_contract_v1"),
    ("713_research",         "tools.research_progression_contract_v1"),
    ("714_crafting_loop",    "tools.crafting_loop_contract_v1"),
    ("715_hero_role",        "tools.hero_role_contract_v1"),
    ("716_gear_squad",       "tools.gear_squad_training_contract_v1"),
    ("717_dungeon_report",   "tools.pve_dungeon_report_v2_contract_v1"),
    ("718_pvp_duel",         "tools.pvp_duel_contract_v1"),
    ("719_map_guidance",     "tools.map_guidance_contract_v1"),
]


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import importlib

    workdir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []

    for slug, module_name in _CONTRACTS:
        print(f"  [game_loop_gate] running {slug} ...", flush=True)
        try:
            mod = importlib.import_module(module_name)
            doc = mod.run_contract(workdir=workdir / slug, report_path=workdir / f"{slug}.json")
            ok = bool(doc.get("ok"))
            results.append({"slug": slug, "ok": ok, "failed_checks": doc.get("failed_checks") or []})
            print(f"    {slug}: {'PASS' if ok else 'FAIL ' + str(doc.get('failed_checks'))}", flush=True)
        except (ImportError, OSError, KeyError, TypeError, ValueError,
                RuntimeError, AttributeError, ConnectionError) as exc:
            results.append({"slug": slug, "ok": False, "failed_checks": [str(exc)]})
            print(f"    {slug}: ERROR {exc}", flush=True)

    all_ok = all(r["ok"] for r in results)
    failed = [r["slug"] for r in results if not r["ok"]]

    doc: dict[str, Any] = {
        "schema": "game_loop_gate_v1",
        "ok": all_ok,
        "verdict": "GAME_LOOP_GATE_PASS" if all_ok else "GAME_LOOP_GATE_FAIL",
        "passed": sum(1 for r in results if r["ok"]),
        "total": len(results),
        "failed_slugs": failed,
        "results": results,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"\n{'='*52}", flush=True)
    print(f"  {doc['verdict']}  ({doc['passed']}/{doc['total']} contracts passed)", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*52}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "game_loop_gate_720"))
    p.add_argument("--report", default=str(ROOT / "reports" / "game_loop_gate_720.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
