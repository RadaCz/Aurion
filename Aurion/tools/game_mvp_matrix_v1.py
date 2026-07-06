"""Aurion Game MVP Matrix v1 (Patch 650).

Hard gate: all 9 Game MVP Depth contracts must pass.

Contracts:
  641 village_loop_contract_v1
  642 research_basic_contract_v1
  643 crafting_shards_contract_v1
  644 hero_basic_contract_v1
  645 gear_squad_contract_v1
  646 pve_dungeon_v2_contract_v1
  647 pvp_basic_contract_v1
  648 mafia_basic_contract_v1
  649 dao_basic_contract_v1

Prints GAME_MVP_MATRIX_PASS or GAME_MVP_MATRIX_FAIL.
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
    ("641_village_loop",    "tools.village_loop_contract_v1",    "run_contract"),
    ("642_research",        "tools.research_basic_contract_v1",  "run_contract"),
    ("643_crafting_shards", "tools.crafting_shards_contract_v1", "run_contract"),
    ("644_hero_basic",      "tools.hero_basic_contract_v1",      "run_contract"),
    ("645_gear_squad",      "tools.gear_squad_contract_v1",      "run_contract"),
    ("646_pve_dungeon_v2",  "tools.pve_dungeon_v2_contract_v1",  "run_contract"),
    ("647_pvp_basic",       "tools.pvp_basic_contract_v1",       "run_contract"),
    ("648_mafia_basic",     "tools.mafia_basic_contract_v1",     "run_contract"),
    ("649_dao_basic",       "tools.dao_basic_contract_v1",       "run_contract"),
]


def run_matrix(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import importlib

    workdir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []

    for slug, module_name, fn_name in _CONTRACTS:
        print(f"  [game_mvp_matrix] running {slug} ...", flush=True)
        contract_wd = workdir / slug
        contract_rp = workdir / f"{slug}_report.json"
        try:
            mod = importlib.import_module(module_name)
            fn = getattr(mod, fn_name)
            doc = fn(workdir=contract_wd, report_path=contract_rp)
            ok = bool(doc.get("ok"))
            failed = doc.get("failed_checks") or []
            results.append({
                "slug": slug,
                "ok": ok,
                "failed_checks": failed,
                "schema": doc.get("schema", ""),
            })
            status = "PASS" if ok else f"FAIL({failed})"
            print(f"    {slug}: {status}", flush=True)
        except (ImportError, OSError, KeyError, TypeError, ValueError,
                RuntimeError, AttributeError, ConnectionError) as exc:
            results.append({
                "slug": slug,
                "ok": False,
                "failed_checks": [str(exc)],
                "schema": "",
            })
            print(f"    {slug}: ERROR {exc}", flush=True)

    all_ok = all(r["ok"] for r in results)
    failed_slugs = [r["slug"] for r in results if not r["ok"]]

    doc: dict[str, Any] = {
        "schema": "game_mvp_matrix_v1",
        "ok": all_ok,
        "passed": sum(1 for r in results if r["ok"]),
        "total": len(results),
        "failed_slugs": failed_slugs,
        "results": results,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    banner = "GAME_MVP_MATRIX_PASS" if all_ok else "GAME_MVP_MATRIX_FAIL"
    print(f"\n{'='*52}", flush=True)
    print(f"  {banner}  ({doc['passed']}/{doc['total']} contracts passed)", flush=True)
    if failed_slugs:
        print(f"  Failed: {failed_slugs}", flush=True)
    print(f"{'='*52}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "game_mvp_matrix_650"))
    p.add_argument("--report", default=str(ROOT / "reports" / "game_mvp_matrix_650.json"))
    a = p.parse_args()

    doc = run_matrix(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
