"""Aurion Studio Payment Stub Contract v1 (Patch 667).

Verifies the Studio payment surface using the real payment adapter registry:
  1. studio.payments.adapters is importable
  2. The file-based deterministic adapter (local_marker) is registered
  3. local_marker.process() returns a PAID result dict (no network, file-based)
  4. local_marker is deterministic/idempotent (second call gives the same status)
  5. studio.payments is a proper package (__init__.py present)

Note: the registry also contains real network adapters (stripe, crypto). Those
legitimately use urllib for live payments. This contract only asserts the
stub/local path is wired and deterministic — it never calls a network adapter.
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
    import importlib

    workdir.mkdir(parents=True, exist_ok=True)
    checks: list[dict[str, Any]] = []

    # 1. Payment adapters importable
    mod = None
    try:
        mod = importlib.import_module("studio.payments.adapters")
        checks.append(_chk("payment_adapters_importable", True, "studio.payments.adapters OK"))
    except ImportError as e:
        checks.append(_chk("payment_adapters_importable", False, str(e)))

    # 2. local_marker (file-based deterministic) adapter is registered
    adapter = None
    if mod is not None:
        try:
            adapter = mod.get_adapter("local_marker")
            checks.append(_chk("has_file_based_stub_adapter", adapter is not None,
                                f"adapter_id={getattr(adapter, 'adapter_id', '?')}"))
        except (ValueError, KeyError, AttributeError) as e:
            checks.append(_chk("has_file_based_stub_adapter", False, str(e)))
    else:
        checks.append(_chk("has_file_based_stub_adapter", False, "adapters module not importable"))

    # 3. local_marker.process() returns a PAID dict (file-based, no network)
    if adapter is not None:
        try:
            result = adapter.process(str(workdir), "stub_667_order", {})
            paid = isinstance(result, dict) and result.get("status") == "PAID"
            checks.append(_chk("stub_adapter_process_returns_paid", paid,
                                f"status={result.get('status') if isinstance(result, dict) else result}"))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            checks.append(_chk("stub_adapter_process_returns_paid", False, str(e)))
    else:
        checks.append(_chk("stub_adapter_process_returns_paid", False, "no adapter"))

    # 4. Deterministic / idempotent — second call yields the same status
    if adapter is not None:
        try:
            r1 = adapter.process(str(workdir), "stub_667_idem", {})
            r2 = adapter.process(str(workdir), "stub_667_idem", {})
            idem = (isinstance(r1, dict) and isinstance(r2, dict)
                    and r1.get("status") == r2.get("status") == "PAID")
            checks.append(_chk("stub_adapter_is_deterministic", idem,
                                f"r1={r1.get('status') if isinstance(r1, dict) else r1} "
                                f"r2={r2.get('status') if isinstance(r2, dict) else r2}"))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            checks.append(_chk("stub_adapter_is_deterministic", False, str(e)))
    else:
        checks.append(_chk("stub_adapter_is_deterministic", False, "no adapter"))

    # 5. Payments module is a proper package
    init = ROOT / "studio" / "payments" / "__init__.py"
    checks.append(_chk("payments_package_has_init", init.exists(),
                        f"init={'found' if init.exists() else 'MISSING'}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "studio_payment_stub_contract_v1",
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
        workdir=guard_repo_write(
            Path(ROOT.parent / "_aurion_work_root" / "studio_payment_stub_667").resolve()
        ),
        report_path=guard_repo_write(
            Path(ROOT / "reports" / "studio_payment_stub_667.json").resolve()
        ),
    )
    print(f"[667] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
