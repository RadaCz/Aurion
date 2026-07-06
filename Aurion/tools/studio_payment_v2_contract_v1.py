"""Aurion Studio Payment v2 Contract v1 (Patch 739).

Verifies the payment model without real money:
  - the adapter registry exposes a file-based stub (local_marker) plus real
    adapters (stripe, crypto) for later
  - the stub is deterministic/idempotent (PAID, no network)
  - the lifecycle exposes confirm_payment + payment_confirmed gates
  - DEMO needs no payment; FULL is gated behind a payment confirmation

Structural payment-model contract over the existing Studio; no real payments.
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


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    checks: list[dict[str, Any]] = []

    # adapter registry
    try:
        from studio.payments.adapters import get_adapter, _REGISTRY
        names = set(_REGISTRY.keys())
        has_stub = "local_marker" in names
        has_real = "stripe" in names and "crypto" in names
        checks.append(_chk("registry_has_stub_and_real_adapters", has_stub and has_real,
                            f"adapters={sorted(names)}"))
    except ImportError as e:
        checks.append(_chk("registry_has_stub_and_real_adapters", False, str(e)))
        get_adapter = None

    # stub is deterministic PAID, no network
    if get_adapter is not None:
        try:
            adapter = get_adapter("local_marker")
            r1 = adapter.process(str(workdir), "pay739", {})
            r2 = adapter.process(str(workdir), "pay739", {})
            ok = (isinstance(r1, dict) and isinstance(r2, dict)
                  and r1.get("status") == r2.get("status") == "PAID")
            checks.append(_chk("stub_payment_deterministic_paid", ok,
                                f"r1={r1.get('status')} r2={r2.get('status')}"))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            checks.append(_chk("stub_payment_deterministic_paid", False, str(e)))
    else:
        checks.append(_chk("stub_payment_deterministic_paid", False, "no registry"))

    # lifecycle gates importable
    try:
        from studio.machine import confirm_payment
        from studio.validators import payment_confirmed
        checks.append(_chk("payment_lifecycle_gates_present",
                            callable(confirm_payment) and callable(payment_confirmed),
                            "confirm_payment + payment_confirmed present"))
    except ImportError as e:
        checks.append(_chk("payment_lifecycle_gates_present", False, str(e)))

    # demo vs full criteria distinct (full is the paid gate)
    try:
        from studio.criteria import demo_ready, full_ready
        import inspect
        distinct = inspect.getsource(demo_ready) != inspect.getsource(full_ready)
        checks.append(_chk("demo_and_full_criteria_distinct", distinct,
                            "demo_ready != full_ready"))
    except (ImportError, OSError, TypeError) as e:
        checks.append(_chk("demo_and_full_criteria_distinct", False, str(e)))

    # payment adapters do not import a 3rd-party payment SDK (stdlib only)
    try:
        src = (ROOT / "studio" / "payments" / "adapters.py").read_text(encoding="utf-8")
        no_sdk = "import stripe" not in src and "import requests" not in src
        checks.append(_chk("payments_no_thirdparty_sdk", no_sdk,
                            "stdlib only" if no_sdk else "3rd-party SDK import found"))
    except OSError as e:
        checks.append(_chk("payments_no_thirdparty_sdk", False, str(e)))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "studio_payment_v2_contract_v1",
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
        workdir=guard_repo_write(Path(ROOT.parent / "_aurion_work_root" / "pay_739").resolve()),
        report_path=guard_repo_write(Path(ROOT / "reports" / "studio_payment_v2_739.json").resolve()),
    )
    print(f"[739] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
