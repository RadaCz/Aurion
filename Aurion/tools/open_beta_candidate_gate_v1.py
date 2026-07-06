"""Aurion Open Beta Candidate Gate v1 (Patches 784/785/790).

The readiness gate for an Open Beta candidate. It does NOT mean public launch —
it means the build is honest, safe, and a human outside the project can open it.

Aggregates:
  - Unified Product Alpha Gate (760): Game + Studio + Portal/Cockpit
  - Telegram Alpha Gate (770)
  - Security/abuse audit (777)
  - No-financial-promise gate (779)
  - Public demo mode (784): product demo runner + reset tools present
  - Open Beta docs present (776 scope, 778 copy, 780 privacy, 786 risk, 787 QA)

Writes reports/OPEN_BETA_READINESS_EVIDENCE_785.md and prints
OPEN_BETA_CANDIDATE_PASS or OPEN_BETA_CANDIDATE_FAIL.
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

_EVIDENCE_MD = ROOT / "reports" / "OPEN_BETA_READINESS_EVIDENCE_785.md"

_DOCS = {
    "scope_freeze_776": ROOT / "reports" / "OPEN_BETA_SCOPE_FREEZE_776.md",
    "public_copy_778": ROOT / "reports" / "PUBLIC_COPY_DRAFT_778.md",
    "privacy_note_780": ROOT / "reports" / "DATA_PRIVACY_NOTE_780.md",
    "risk_register_786": ROOT / "reports" / "OPEN_BETA_RISK_REGISTER_786.md",
    "qa_checklist_787": ROOT / "reports" / "OPEN_BETA_MANUAL_QA_CHECKLIST_787.md",
}

_DEMO_TOOLS = {
    "product_demo_runner_784": ROOT / "tools" / "product_demo_runner_v2.py",
    "reset_alpha_state_784": ROOT / "tools" / "reset_alpha_state_v2.py",
}


def _step(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _write_evidence(steps: list[dict[str, Any]]) -> None:
    ok = all(s["ok"] for s in steps)
    lines = [
        "# Open Beta Readiness Evidence (Patch 785)",
        "",
        f"**Verdict:** {'OPEN_BETA_CANDIDATE_PASS' if ok else 'OPEN_BETA_CANDIDATE_FAIL'}",
        "",
        "This is a readiness candidate, not a public launch.",
        "",
        "| Step | Status | Detail |",
        "|------|--------|--------|",
    ]
    for s in steps:
        lines.append(f"| {s['name']} | {'OK' if s['ok'] else 'FAIL'} | {s['detail'][:60]} |")
    lines += [
        "",
        "## Boundaries",
        "",
        "No token economy, no real payments, no marketplace, no public DAO with",
        "money, no unbounded AI autonomy. See `OPEN_BETA_SCOPE_FREEZE_776.md`.",
        "",
    ]
    safe = guard_repo_write(_EVIDENCE_MD)
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text("\n".join(lines), encoding="utf-8")


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []

    try:
        from tools.unified_product_alpha_gate_v1 import run_gate as unified
        u = unified(workdir=workdir / "unified", report_path=workdir / "unified.json")
        steps.append(_step("unified_product_alpha_760", bool(u.get("ok")), str(u.get("verdict"))))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("unified_product_alpha_760", False, str(e)))

    try:
        from tools.telegram_alpha_gate_v1 import run_gate as telegram
        t = telegram(workdir=workdir / "telegram", report_path=workdir / "telegram.json")
        steps.append(_step("telegram_alpha_770", bool(t.get("ok")), str(t.get("verdict"))))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("telegram_alpha_770", False, str(e)))

    try:
        from tools.security_abuse_audit_v1 import run_audit
        s = run_audit(report_path=workdir / "security.json")
        steps.append(_step("security_audit_777", bool(s.get("ok")), str(s.get("failed_checks") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("security_audit_777", False, str(e)))

    try:
        from tools.no_financial_promise_gate_v1 import run_gate as fin
        f = fin(report_path=workdir / "financial.json")
        steps.append(_step("no_financial_promise_779", bool(f.get("ok")), str(f.get("hits") or "clean")))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("no_financial_promise_779", False, str(e)))

    # 784 public demo mode — deterministic demo + reset tools present
    for slug, path in _DEMO_TOOLS.items():
        steps.append(_step(slug, path.exists(), "present" if path.exists() else "MISSING"))

    # open beta docs present
    for slug, path in _DOCS.items():
        steps.append(_step(slug, path.exists(), "present" if path.exists() else "MISSING"))

    _write_evidence(steps)
    steps.append(_step("evidence_785", _EVIDENCE_MD.exists(), _EVIDENCE_MD.name))

    all_ok = all(s["ok"] for s in steps)
    failed = [s["name"] for s in steps if not s["ok"]]

    doc: dict[str, Any] = {
        "schema": "open_beta_candidate_gate_v1",
        "ok": all_ok,
        "verdict": "OPEN_BETA_CANDIDATE_PASS" if all_ok else "OPEN_BETA_CANDIDATE_FAIL",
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
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "open_beta_790"))
    p.add_argument("--report", default=str(ROOT / "reports" / "open_beta_candidate_790.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
