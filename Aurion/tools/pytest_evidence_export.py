from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export deterministic pytest evidence report")
    p.add_argument(
        "--work-root",
        required=True,
        help="Work root (writes reports/pytest_evidence.json)",
    )
    return p.parse_args()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return None


def _coerce_nonneg_int(v: Any) -> int:
    if isinstance(v, bool):
        return 0
    if isinstance(v, int) and v >= 0:
        return int(v)
    return 0


def _load_status_evidence(*, work_root: Path) -> tuple[Dict[str, Any], str]:
    """Load the canonical status evidence.

    Source order is deterministic:
      1) .aurion/status/pytest_evidence.json (preferred)
      2) .aurion/status/pytest_summary.json (legacy bridge)
      3) empty defaults

    Returns: (status_obj, source_rel_path)
    """

    candidates = (
        (work_root / ".aurion" / "status" / "pytest_evidence.json", ".aurion/status/pytest_evidence.json"),
        (work_root / ".aurion" / "status" / "pytest_summary.json", ".aurion/status/pytest_summary.json"),
    )

    for p, rel in candidates:
        obj = _read_json(p)
        if isinstance(obj, dict):
            return obj, rel

    return {}, ""


def export_pytest_evidence(*, work_root: Path) -> Path:
    """Write reports/pytest_evidence.json deterministically.

    This collector does not run pytest. It exports a hard-evidence surface derived
    from work_root/.aurion/status/*.json, which is where external runs can write
    canonical status results.
    """

    status_obj, source_rel = _load_status_evidence(work_root=work_root)

    # Canonical v2 schema.
    out_obj: Dict[str, Any] = {
        "schema": "pytest_evidence_v2",
        "source_status_path": str(source_rel),
        "collected": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "xfailed": 0,
        "xpassed": 0,
    }

    if isinstance(status_obj, dict):
        for k in ("collected", "passed", "failed", "errors", "skipped", "xfailed", "xpassed"):
            if k in status_obj:
                out_obj[k] = _coerce_nonneg_int(status_obj.get(k))

        # Allow legacy schema name in status, but keep output schema fixed.
        # Any mismatch/garbage is normalized to non-negative ints above.

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / "pytest_evidence.json"
    out_path.write_text(canonical_dumps(out_obj), encoding="utf-8")
    return out_path


def main() -> int:
    args = _parse_args()
    work_root = Path(args.work_root).resolve()
    export_pytest_evidence(work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
