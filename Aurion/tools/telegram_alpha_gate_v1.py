"""Aurion Telegram Alpha Gate v1 (Patch 770).

Final gate for the Telegram MVP Hardening phase (761-769). Aggregates:
  - Telegram game-flow contract (762): core surfaces + handlers present
  - Telegram parity matrix (769): feature parity with the Game web UI
  - Telegram UI carries no rendered debug tokens (765, reuses game_ux_copy scope)
  - Manual tester scenario (768) present

Prints TELEGRAM_ALPHA_PASS or TELEGRAM_ALPHA_FAIL.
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


def _step(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []

    try:
        from tools.telegram_game_flow_contract_v1 import run_contract as flow
        f = flow(report_path=workdir / "flow.json")
        steps.append(_step("telegram_game_flow_762", bool(f.get("ok")),
                           str(f.get("failed_checks") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("telegram_game_flow_762", False, str(e)))

    try:
        from tools.telegram_parity_matrix_v1 import run_matrix
        m = run_matrix(report_path=workdir / "parity.json")
        steps.append(_step("telegram_parity_769", bool(m.get("ok")),
                           f"{m.get('parity')}/{m.get('total')} gaps={m.get('gaps')}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("telegram_parity_769", False, str(e)))

    # 765: telegram UI has no rendered debug tokens (reuse game_ux_copy which scans it)
    try:
        from tools.game_ux_copy_contract_v1 import run_contract as ux
        u = ux(report_path=workdir / "ux.json")
        tg_checks = [c for c in u["checks"] if c["name"].startswith("telegram_mini_app")]
        tg_ok = all(c["ok"] for c in tg_checks)
        steps.append(_step("telegram_ui_text_765", tg_ok,
                           str([c["name"] for c in tg_checks if not c["ok"]]) if not tg_ok else "clean"))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("telegram_ui_text_765", False, str(e)))

    # 768: manual scenario doc present
    scenario = ROOT / "reports" / "TELEGRAM_MANUAL_TESTER_SCENARIO_768.md"
    steps.append(_step("manual_scenario_768", scenario.exists(),
                       "present" if scenario.exists() else "MISSING"))

    all_ok = all(s["ok"] for s in steps)
    failed = [s["name"] for s in steps if not s["ok"]]

    doc: dict[str, Any] = {
        "schema": "telegram_alpha_gate_v1",
        "ok": all_ok,
        "verdict": "TELEGRAM_ALPHA_PASS" if all_ok else "TELEGRAM_ALPHA_FAIL",
        "passed": sum(1 for s in steps if s["ok"]),
        "total": len(steps),
        "failed_steps": failed,
        "steps": steps,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"\n{'='*52}", flush=True)
    print(f"  {doc['verdict']}  ({doc['passed']}/{doc['total']})", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*52}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "telegram_alpha_770"))
    p.add_argument("--report", default=str(ROOT / "reports" / "telegram_alpha_gate_770.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
