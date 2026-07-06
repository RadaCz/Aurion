from __future__ import annotations

"""tools.pytest_fullrun_junit_import

Purpose
-------
Import a *real* pytest full-run result into the canonical status evidence file:

  work_root/.aurion/status/pytest_evidence.json

This enables "green dev-mode" scoreboard objectives (pytest_all_passed / pass_rate)
without letting tooling lie.

Input
-----
A JUnit XML file produced by pytest itself:

  pytest --junitxml <PATH>

Determinism
-----------
No timestamps, no randomness, canonical JSON output.
"""

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Tuple

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Import pytest JUnit XML into status pytest_evidence.json")
    p.add_argument("--work-root", required=True, help="Work root that contains .aurion/status")
    p.add_argument(
        "--junit-path",
        default="",
        help=(
            "JUnit XML path. If omitted, defaults to .aurion/status/pytest_fullrun.junit.xml inside work_root"
        ),
    )
    return p.parse_args()


def _count_from_junit(*, junit_xml_path: Path) -> Tuple[int, int, int, int]:
    """Return (collected, failed, errors, skipped) from a pytest JUnit XML."""

    root = ET.fromstring(junit_xml_path.read_text(encoding="utf-8"))

    # Support both <testsuite> and <testsuites> roots.
    testcases = []
    if root.tag == "testsuite":
        testcases = list(root.iter("testcase"))
    else:
        testcases = list(root.iter("testcase"))

    collected = 0
    failed = 0
    errors = 0
    skipped = 0

    for tc in testcases:
        collected += 1
        # junitxml can represent outcomes via child nodes.
        # Count per testcase, not via suite attributes.
        has_failure = False
        has_error = False
        has_skipped = False
        for child in list(tc):
            tag = str(child.tag or "")
            if tag == "failure":
                has_failure = True
            elif tag == "error":
                has_error = True
            elif tag == "skipped":
                has_skipped = True
        if has_error:
            errors += 1
        elif has_failure:
            failed += 1
        elif has_skipped:
            skipped += 1

    return collected, failed, errors, skipped


def import_pytest_fullrun_junit(*, work_root: Path, junit_path: Path) -> Path:
    """Write work_root/.aurion/status/pytest_evidence.json from a JUnit XML."""

    work_root = work_root.resolve()
    junit_path = junit_path.resolve()

    if not junit_path.is_file():
        raise FileNotFoundError(str(junit_path))

    collected, failed, errors, skipped = _count_from_junit(junit_xml_path=junit_path)
    passed = max(0, int(collected) - int(failed) - int(errors) - int(skipped))

    status_dir = work_root / ".aurion" / "status"
    status_dir.mkdir(parents=True, exist_ok=True)
    out = status_dir / "pytest_evidence.json"

    obj: Dict[str, Any] = {
        "schema": "pytest_evidence_v2",
        "source_status_path": (Path(".aurion") / "status" / "pytest_fullrun.junit.xml").as_posix(),
        "collected": int(collected),
        "passed": int(passed),
        "failed": int(failed),
        "errors": int(errors),
        "skipped": int(skipped),
        "xfailed": 0,
        "xpassed": 0,
    }
    out.write_text(canonical_dumps(obj), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    work_root = Path(args.work_root)
    junit_path_s = str(args.junit_path or "").strip()
    if not junit_path_s:
        junit_path = work_root / ".aurion" / "status" / "pytest_fullrun.junit.xml"
    else:
        junit_path = Path(junit_path_s)

    import_pytest_fullrun_junit(work_root=work_root, junit_path=junit_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
