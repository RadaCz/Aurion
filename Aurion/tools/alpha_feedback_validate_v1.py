"""Aurion Closed Alpha Feedback Intake Validator v1 (Patch 701).

Validates tester feedback files in reports/alpha_feedback/ against the
alpha_feedback_v1 schema. The hard rule: no bug may be just "it doesn't work".
Every report must carry area, severity, steps, expected, actual.

Schema (alpha_feedback_v1):
  {
    "schema": "alpha_feedback_v1",
    "tester": "friend_001",
    "area": "game|studio|portal|telegram|docs",
    "severity": "P0|P1|P2|P3|P4",
    "title": "...",
    "steps": ["...", "..."],
    "expected": "...",
    "actual": "...",
    "evidence": "screenshot/log/report (optional)"
  }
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

_SCHEMA = "alpha_feedback_v1"
_AREAS = ("game", "studio", "portal", "telegram", "docs")
_SEVERITIES = ("P0", "P1", "P2", "P3", "P4")
_REQUIRED_STR = ("tester", "title", "expected", "actual")
_FEEDBACK_DIR = ROOT / "reports" / "alpha_feedback"


def validate_feedback(doc: Any) -> list[str]:
    """Return a list of validation errors for one feedback dict (empty == valid)."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["feedback is not a JSON object"]

    if doc.get("schema") != _SCHEMA:
        errors.append(f"schema must be {_SCHEMA!r}, got {doc.get('schema')!r}")

    for field in _REQUIRED_STR:
        val = doc.get(field)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"{field}: required non-empty string")

    area = doc.get("area")
    if area not in _AREAS:
        errors.append(f"area must be one of {_AREAS}, got {area!r}")

    severity = doc.get("severity")
    if severity not in _SEVERITIES:
        errors.append(f"severity must be one of {_SEVERITIES}, got {severity!r}")

    steps = doc.get("steps")
    if not isinstance(steps, list) or len(steps) < 1 or not all(
        isinstance(s, str) and s.strip() for s in steps
    ):
        errors.append("steps: required non-empty list of non-empty strings")

    # evidence is optional, but if present must be a string
    if "evidence" in doc and not isinstance(doc.get("evidence"), str):
        errors.append("evidence: must be a string when present")

    return errors


def validate_dir(*, feedback_dir: Path, report_path: Path) -> dict[str, Any]:
    """Validate every *.json under feedback_dir; write a summary report."""
    results: list[dict[str, Any]] = []

    files = sorted(feedback_dir.glob("*.json")) if feedback_dir.exists() else []
    for f in files:
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
            errs = validate_feedback(doc)
        except (OSError, ValueError) as e:
            errs = [f"unreadable: {e}"]
        results.append({
            "file": f.name,
            "ok": len(errs) == 0,
            "errors": errs,
        })

    invalid = [r["file"] for r in results if not r["ok"]]
    doc_out: dict[str, Any] = {
        "schema": "alpha_feedback_intake_v1",
        "ok": len(invalid) == 0,
        "total": len(results),
        "valid": sum(1 for r in results if r["ok"]),
        "invalid_files": invalid,
        "results": results,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc_out) + "\n", encoding="utf-8")

    for r in results:
        status = "OK" if r["ok"] else f"INVALID {r['errors']}"
        print(f"  [{r['file']}] {status}", flush=True)
    if not results:
        print("  (no feedback files yet — empty intake is valid)", flush=True)
    return doc_out


if __name__ == "__main__":
    doc = validate_dir(
        feedback_dir=_FEEDBACK_DIR,
        report_path=guard_repo_write(
            Path(ROOT / "reports" / "alpha_feedback_intake_701.json").resolve()
        ),
    )
    print(f"[701] ok={doc['ok']} total={doc['total']} invalid={doc['invalid_files']}")
    sys.exit(0 if doc["ok"] else 1)
