"""Aurion Game Alpha Depth Gate v1 (Patch 730).

Hard gate for the Game Loop Depth + polish phase (711-729). The game is not just
a demo but a first playable, readable loop. Aggregates:

  - the Game Loop Gate (720): 711-719 clarity/loop contracts
  - 721 map expansion
  - 723 tutorial hints
  - 725 game UX copy (no debug leakage)
  - 726 game balance probe
  - 727 save/load integrity
  - 728 export proof v2
  - 722 report journal tool present
  - 724 first session script + 729 manual tester scenario present

Prints GAME_ALPHA_DEPTH_PASS or GAME_ALPHA_DEPTH_FAIL.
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
    ("721_map_expansion",   "tools.map_expansion_contract_v1"),
    ("723_tutorial_hints",  "tools.tutorial_hints_contract_v1"),
    ("726_game_balance",    "tools.game_balance_probe_contract_v1"),
    ("727_save_load",       "tools.save_load_integrity_contract_v1"),
    ("728_export_proof_v2", "tools.export_proof_v2_contract_v1"),
]


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import importlib

    workdir.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []

    # Game Loop Gate (720) — the 711-719 bundle
    try:
        from tools.game_loop_gate_v1 import run_gate as run_loop
        loop = run_loop(workdir=workdir / "game_loop", report_path=workdir / "game_loop.json")
        steps.append({"slug": "720_game_loop_gate", "ok": bool(loop.get("ok")),
                      "detail": f"{loop.get('passed')}/{loop.get('total')}"})
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append({"slug": "720_game_loop_gate", "ok": False, "detail": str(e)})

    # individual contracts
    for slug, module_name in _CONTRACTS:
        print(f"  [game_alpha_depth] running {slug} ...", flush=True)
        try:
            mod = importlib.import_module(module_name)
            doc = mod.run_contract(workdir=workdir / slug, report_path=workdir / f"{slug}.json")
            steps.append({"slug": slug, "ok": bool(doc.get("ok")),
                          "detail": str(doc.get("failed_checks") or "ok")})
        except (ImportError, OSError, KeyError, TypeError, ValueError,
                RuntimeError, AttributeError, ConnectionError) as e:
            steps.append({"slug": slug, "ok": False, "detail": str(e)})

    # 725 game UX copy (no server)
    try:
        from tools.game_ux_copy_contract_v1 import run_contract as run_ux
        ux = run_ux(report_path=workdir / "ux_copy.json")
        steps.append({"slug": "725_game_ux_copy", "ok": bool(ux.get("ok")),
                      "detail": str(ux.get("failed_checks") or "ok")})
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append({"slug": "725_game_ux_copy", "ok": False, "detail": str(e)})

    # 722 report journal tool present + docs present (static)
    static_files = {
        "722_report_journal_tool": ROOT / "tools" / "report_journal_v1.py",
        "724_first_session_script": ROOT / "reports" / "FIRST_SESSION_SCRIPT_724.md",
        "729_manual_tester_scenario": ROOT / "reports" / "GAME_MANUAL_TESTER_SCENARIO_729.md",
    }
    for slug, path in static_files.items():
        steps.append({"slug": slug, "ok": path.exists(),
                      "detail": "present" if path.exists() else "MISSING"})

    all_ok = all(s["ok"] for s in steps)
    failed = [s["slug"] for s in steps if not s["ok"]]

    doc: dict[str, Any] = {
        "schema": "game_alpha_depth_gate_v1",
        "ok": all_ok,
        "verdict": "GAME_ALPHA_DEPTH_PASS" if all_ok else "GAME_ALPHA_DEPTH_FAIL",
        "passed": sum(1 for s in steps if s["ok"]),
        "total": len(steps),
        "failed_slugs": failed,
        "steps": steps,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"\n{'='*52}", flush=True)
    print(f"  {doc['verdict']}  ({doc['passed']}/{doc['total']} steps passed)", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*52}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "game_alpha_depth_730"))
    p.add_argument("--report", default=str(ROOT / "reports" / "game_alpha_depth_730.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
