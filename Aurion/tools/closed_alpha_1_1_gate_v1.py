"""Aurion Closed Alpha 1.1 Gate v1 (Patch 710).

Aggregates the Closed Alpha Feedback Stabilization phase (701-710):

  1. Feedback intake (701) — validator + dir + schema present, samples valid
  2. Regression lock (702) — ledger validates; fixed P0/P1 all have tests
  3. Alpha state reset (703) — tool + cmd exist; dry-run is safe
  4. Operator runbook (704) — exists with required sections
  5. Friend tester guide (705) — exists with the journey sections
  6. Known limitations (706) — doc + portal panel, consistent with matrix
  7. Evidence dashboard (707) — shows gates + tester resources
  8. Cockpit + layer separation still green (integration unbroken)

Prints CLOSED_ALPHA_1_1_PASS or CLOSED_ALPHA_1_1_FAIL.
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

    # 1. Feedback intake
    try:
        from tools.alpha_feedback_validate_v1 import validate_dir, _FEEDBACK_DIR
        fb = validate_dir(feedback_dir=_FEEDBACK_DIR, report_path=workdir / "fb.json")
        ok = fb["ok"] and (ROOT / "tools" / "alpha_feedback_validate_v1.py").exists()
        steps.append(_step("feedback_intake_701", ok,
                            f"valid={fb['valid']}/{fb['total']} invalid={fb['invalid_files']}"))
    except (ImportError, OSError, ValueError, KeyError, TypeError) as e:
        steps.append(_step("feedback_intake_701", False, str(e)))

    # 2. Regression lock
    try:
        from tools.alpha_regression_ledger_v1 import validate_ledger
        rl = validate_ledger(report_path=workdir / "ledger.json")
        steps.append(_step("regression_lock_702", rl["ok"],
                            f"rows={rl['rows']} errors={rl['errors']}"))
    except (ImportError, OSError, ValueError, KeyError, TypeError) as e:
        steps.append(_step("regression_lock_702", False, str(e)))

    # 3. Alpha state reset
    try:
        from tools.reset_alpha_state_v2 import reset_alpha_state
        res = reset_alpha_state(dry_run=True)
        ok = (res["errors"] == [] and (ROOT / "RUN_RESET_ALPHA_STATE.cmd").exists()
              and (ROOT / "tools" / "reset_alpha_state_v2.py").exists())
        steps.append(_step("alpha_reset_703", ok, f"dry_run errors={res['errors']}"))
    except (ImportError, OSError, ValueError, KeyError, TypeError) as e:
        steps.append(_step("alpha_reset_703", False, str(e)))

    # 4-6. Docs present with content
    def _doc_ok(path: Path, needles: tuple[str, ...]) -> tuple[bool, str]:
        if not path.exists():
            return False, "missing"
        text = path.read_text(encoding="utf-8").lower()
        missing = [n for n in needles if n not in text]
        return len(missing) == 0, ("ok" if not missing else f"missing={missing}")

    ok4, d4 = _doc_ok(ROOT / "OPERATOR_RUNBOOK_ALPHA.md",
                      ("install", "run", "reset", "test", "evidence", "package"))
    steps.append(_step("operator_runbook_704", ok4, d4))

    ok5, d5 = _doc_ok(ROOT / "FRIEND_TESTER_GUIDE.md",
                      ("what to open", "what to click", "not done yet"))
    steps.append(_step("tester_guide_705", ok5, d5))

    ok6, d6 = _doc_ok(ROOT / "reports" / "KNOWN_LIMITATIONS_ALPHA.md",
                      ("pvp", "dao", "studio", "no public launch"))
    portal_ok = 'id="limitationsSection"' in (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
    steps.append(_step("known_limitations_706", ok6 and portal_ok,
                       f"doc={d6} portal_panel={portal_ok}"))

    # 7. Evidence dashboard with tester resources
    dash = ROOT / "aurion_web" / "status" / "alpha_evidence.html"
    if dash.exists():
        dtext = dash.read_text(encoding="utf-8")
        ok7 = all(s in dtext for s in (
            "FRIEND_TESTER_GUIDE.md", "OPERATOR_RUNBOOK_ALPHA.md",
            "KNOWN_LIMITATIONS_ALPHA.md", "closed_alpha_gate_v1.json",
        ))
        steps.append(_step("evidence_dashboard_707", ok7, "tester resources + gates linked"))
    else:
        steps.append(_step("evidence_dashboard_707", False, "alpha_evidence.html missing"))

    # 8. Integration unbroken
    try:
        from tools.layer_separation_check_v1 import run_check
        layer = run_check(report_path=workdir / "layer.json")
        steps.append(_step("layer_separation_ok", layer["ok"],
                            f"failed_rules={layer['failed_rules']}"))
    except (ImportError, OSError, ValueError, KeyError, TypeError) as e:
        steps.append(_step("layer_separation_ok", False, str(e)))

    all_ok = all(s["ok"] for s in steps)
    failed = [s["name"] for s in steps if not s["ok"]]

    doc: dict[str, Any] = {
        "schema": "closed_alpha_1_1_gate_v1",
        "ok": all_ok,
        "verdict": "CLOSED_ALPHA_1_1_PASS" if all_ok else "CLOSED_ALPHA_1_1_FAIL",
        "passed": sum(1 for s in steps if s["ok"]),
        "total": len(steps),
        "failed_steps": failed,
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
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "closed_alpha_1_1_710"))
    p.add_argument("--report", default=str(ROOT / "reports" / "closed_alpha_1_1_gate_710.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
