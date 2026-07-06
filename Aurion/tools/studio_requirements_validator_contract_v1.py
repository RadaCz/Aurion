"""Aurion Studio Requirements Validator Contract v1 (Patch 733).

Studio must reject a nonsense order with a clear reason, and accept a valid one.
Exercises studio.validators.validate_order over the real order shape produced by
studio.intake.create_order_from_template.

Failure modes verified: missing order_id, missing order_data, missing specs,
wrong type. A template-built order must validate clean.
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


def _rejects(order: Any, expected_code_fragment: str) -> tuple[bool, str]:
    from studio.validators import validate_order, ValidationError
    try:
        validate_order(order)
        return False, "accepted (should have rejected)"
    except ValidationError as e:
        code = getattr(e, "code", "") or str(e)
        ok = expected_code_fragment in str(code)
        return ok, f"code={code}"


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    from studio.intake import create_order_from_template
    from studio.validators import validate_order, ValidationError

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    checks: list[dict[str, Any]] = []

    # a valid template-built order must validate clean.
    # create_order_from_template returns the path to the written order JSON.
    try:
        import json as _json
        order_path = create_order_from_template(str(workdir), "req_733_order", "python_cli", options={})
        order = _json.loads(Path(order_path).read_text(encoding="utf-8"))
        validate_order(order)
        checks.append(_chk("template_order_validates_clean", True,
                            f"order_id={order.get('order_id')}"))
    except (ValidationError, OSError, ValueError, KeyError, TypeError) as e:
        checks.append(_chk("template_order_validates_clean", False, str(e)))

    # rejections with structured reasons
    ok1, d1 = _rejects("not a dict", "order_invalid_type")
    checks.append(_chk("rejects_non_object", ok1, d1))

    ok2, d2 = _rejects({"order_data": {}}, "order_missing_order_id")
    checks.append(_chk("rejects_missing_order_id", ok2, d2))

    ok3, d3 = _rejects({"order_id": "x"}, "order_missing_order_data")
    checks.append(_chk("rejects_missing_order_data", ok3, d3))

    ok4, d4 = _rejects({"order_id": "x", "order_data": {"demo_spec": {}}}, "order_missing_specs")
    checks.append(_chk("rejects_missing_specs", ok4, d4))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "studio_requirements_validator_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "req_733").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "studio_requirements_733.json").resolve()),
    )
    print(f"[733] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
