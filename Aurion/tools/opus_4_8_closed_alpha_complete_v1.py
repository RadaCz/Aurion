"""Aurion Opus 4.8 Closed Alpha Complete Gate v1 (Patches 793-800).

The master gate. Aggregates the whole organism and the release artifacts and
emits the final verdict OPUS_4_8_CLOSED_ALPHA_COMPLETE.

Criteria (CEO):
  - Open Beta Candidate gate green (transitively: unified product = Game + Studio
    + Portal, Telegram, security audit, no-financial-promise, demo mode, docs)
  - manifest is up to date (proxy for a green pytest gate; run pytest separately)
  - clean release pack verifies (no junk, required files present)
  - known limitations visible, tester guide exists, manual checklist exists
  - release notes + evidence index present
  - final regression: every fixed P0/P1 in the ledger has a test (regression lock)

Run `python -m pytest -n auto` separately — a gate tool must not run the suite.
"""

from __future__ import annotations

import json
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


def _manifest_fresh() -> tuple[bool, str]:
    try:
        from tools.tests_manifest import build_manifest
        expected = json.dumps(build_manifest(ROOT), sort_keys=True, ensure_ascii=False,
                              separators=(",", ":")) + "\n"
        actual = (ROOT / "tests" / "TEST_MANIFEST.json").read_text(encoding="utf-8")
        return actual == expected, "fresh" if actual == expected else "STALE — run build_manifest"
    except (ImportError, OSError, ValueError, TypeError) as e:
        return False, str(e)


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []

    # 1. Open Beta Candidate (790) — the big transitive aggregator
    try:
        from tools.open_beta_candidate_gate_v1 import run_gate as obc
        o = obc(workdir=workdir / "open_beta", report_path=workdir / "open_beta.json")
        steps.append(_step("open_beta_candidate_790", bool(o.get("ok")), str(o.get("verdict"))))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("open_beta_candidate_790", False, str(e)))

    # 2. manifest fresh (proxy for green pytest gate)
    fresh, fd = _manifest_fresh()
    steps.append(_step("manifest_up_to_date_793", fresh, fd))

    # 3. clean release pack (796)
    try:
        from tools.clean_release_pack_v1 import build_pack_manifest
        c = build_pack_manifest(report_path=workdir / "pack.json")
        steps.append(_step("clean_release_pack_796", bool(c.get("ok")),
                           f"included={c.get('included_count')} missing={c.get('missing_required')}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("clean_release_pack_796", False, str(e)))

    # 4. final regression: ledger validates (every fixed P0/P1 has a test)
    try:
        from tools.alpha_regression_ledger_v1 import validate_ledger
        r = validate_ledger(report_path=workdir / "ledger.json")
        steps.append(_step("final_regression_lock_793", bool(r.get("ok")), str(r.get("errors") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("final_regression_lock_793", False, str(e)))

    # 5. release artifacts present
    artifacts = {
        "evidence_index_791": ROOT / "reports" / "OPUS_4_8_EVIDENCE_INDEX_791.md",
        "release_notes_792": ROOT / "reports" / "OPUS_4_8_RELEASE_NOTES_792.md",
        "known_limitations": ROOT / "reports" / "KNOWN_LIMITATIONS_ALPHA.md",
        "tester_guide": ROOT / "FRIEND_TESTER_GUIDE.md",
        "manual_qa_checklist_787": ROOT / "reports" / "OPEN_BETA_MANUAL_QA_CHECKLIST_787.md",
    }
    for slug, path in artifacts.items():
        steps.append(_step(slug, path.exists(), "present" if path.exists() else "MISSING"))

    all_ok = all(s["ok"] for s in steps)
    failed = [s["name"] for s in steps if not s["ok"]]

    doc: dict[str, Any] = {
        "schema": "opus_4_8_closed_alpha_complete_v1",
        "ok": all_ok,
        "verdict": "OPUS_4_8_CLOSED_ALPHA_COMPLETE" if all_ok else "OPUS_4_8_CLOSED_ALPHA_INCOMPLETE",
        "passed": sum(1 for s in steps if s["ok"]),
        "total": len(steps),
        "failed_steps": failed,
        "steps": steps,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"\n{'='*56}", flush=True)
    print(f"  {doc['verdict']}  ({doc['passed']}/{doc['total']})", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*56}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "opus_4_8_800"))
    p.add_argument("--report", default=str(ROOT / "reports" / "opus_4_8_closed_alpha_800.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
