from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Bootstrap minimal pytest status evidence in a clean work_root")
    p.add_argument(
        "--work-root",
        required=True,
        help="Work root (writes .aurion/status/pytest_evidence.json if missing)",
    )
    return p.parse_args()


def bootstrap_pytest_ship_evidence(*, work_root: Path) -> Path:
    """Create .aurion/status/pytest_evidence.json if missing.

    This is a *bootstrap*, not a test runner.
    It must never claim a passing suite; it only ensures the evidence file exists
    so tooling does not start "red" due to an absent status file.

    Contract:
      - Only writes when the file does not exist.
      - Content is canonical JSON and byte-stable.
      - No timestamps, randomness, or environment-dependent fields.
    """

    status_dir = work_root / ".aurion" / "status"
    status_dir.mkdir(parents=True, exist_ok=True)
    out = status_dir / "pytest_evidence.json"
    if out.exists():
        return out

    payload: Dict[str, Any] = {
        "schema": "pytest_evidence_v2",
        "collected": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "xfailed": 0,
        "xpassed": 0,
    }
    out.write_text(canonical_dumps(payload), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    bootstrap_pytest_ship_evidence(work_root=Path(args.work_root).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
