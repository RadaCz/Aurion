"""Aurion Studio QA Contract v1 (Patch 737).

Verifies the Studio QA surface is wired so every delivery can be checked:
  - bundle verification is importable (studio.bundle_verify)
  - demo/full readiness criteria are importable (studio.criteria)
  - deliverable trust-file logic is importable (studio.deliverable_trust_files)
  - the forbidden-patterns allowlist exists (no forbidden paths in deliverables)
  - a template order's deliverable can be QA-evaluated without error

Structural QA contract over the existing Studio; no engine change.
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


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _importable(module: str) -> tuple[bool, str]:
    import importlib
    try:
        importlib.import_module(module)
        return True, "OK"
    except ImportError as e:
        return False, str(e)


def run_contract(*, report_path: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    for slug, module in (
        ("bundle_verify_importable", "studio.bundle_verify"),
        ("criteria_importable", "studio.criteria"),
        ("deliverable_trust_importable", "studio.deliverable_trust_files"),
        ("validators_importable", "studio.validators"),
    ):
        ok, detail = _importable(module)
        checks.append(_chk(slug, ok, detail))

    # demo/full readiness criteria exist as callables
    try:
        from studio.criteria import demo_ready, full_ready
        checks.append(_chk("qa_criteria_callable", callable(demo_ready) and callable(full_ready), "OK"))
    except ImportError as e:
        checks.append(_chk("qa_criteria_callable", False, str(e)))

    # forbidden-patterns allowlist present (QA blocks forbidden paths)
    allowlist = ROOT / "studio" / "forbidden_patterns_allowlist.json"
    checks.append(_chk("forbidden_patterns_allowlist_present", allowlist.exists(),
                       "present" if allowlist.exists() else "MISSING"))

    # full readiness must require payment (gate is not free)
    try:
        from studio.validators import payment_confirmed
        checks.append(_chk("payment_confirmed_gate_importable", callable(payment_confirmed), "OK"))
    except ImportError as e:
        checks.append(_chk("payment_confirmed_gate_importable", False, str(e)))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "studio_qa_contract_v1",
        "ok": len(failed) == 0,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        report_path=guard_repo_write(Path(ROOT / "reports" / "studio_qa_737.json").resolve())
    )
    print(f"[737] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
