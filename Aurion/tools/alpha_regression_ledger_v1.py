"""Aurion Alpha Regression Ledger Validator v1 (Patch 702).

Enforces the rule: every P0/P1 bug marked 'fixed' in
reports/ALPHA_REGRESSION_LEDGER.md must name a regression test file that exists
under tests/.

The ledger is a markdown table:
  | bug_id | severity | title | regression_test | status |

Rows with bug_id starting 'EXAMPLE' are templates and ignored.
An empty ledger (no fixed P0/P1 rows) is valid.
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

_LEDGER = ROOT / "reports" / "ALPHA_REGRESSION_LEDGER.md"
_COLUMNS = ("bug_id", "severity", "title", "regression_test", "status")


def parse_ledger(text: str) -> list[dict[str, str]]:
    """Parse the markdown table rows into dicts. Header/separator/template rows skipped."""
    rows: list[dict[str, str]] = []
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) != len(_COLUMNS):
            continue
        # skip header row and separator row
        if cells[0].lower() == "bug_id":
            continue
        if set(cells[0]) <= {"-", ":"} and cells[0]:
            continue
        row = dict(zip(_COLUMNS, cells))
        if row["bug_id"].upper().startswith("EXAMPLE"):
            continue
        rows.append(row)
    return rows


def validate_ledger(*, report_path: Path) -> dict[str, Any]:
    errors: list[str] = []
    rows: list[dict[str, str]] = []

    if not _LEDGER.exists():
        errors.append("ALPHA_REGRESSION_LEDGER.md missing")
    else:
        text = _LEDGER.read_text(encoding="utf-8")
        rows = parse_ledger(text)
        for row in rows:
            sev = row["severity"].upper()
            status = row["status"].lower()
            if sev in ("P0", "P1") and status == "fixed":
                test_ref = row["regression_test"].strip()
                test_path = ROOT / test_ref
                if not test_ref:
                    errors.append(f"{row['bug_id']}: fixed P0/P1 has no regression_test")
                elif not test_path.exists():
                    errors.append(
                        f"{row['bug_id']}: regression_test {test_ref!r} does not exist"
                    )

    fixed_p0p1 = [
        r["bug_id"] for r in rows
        if r["severity"].upper() in ("P0", "P1") and r["status"].lower() == "fixed"
    ]

    doc: dict[str, Any] = {
        "schema": "alpha_regression_ledger_v1",
        "ok": len(errors) == 0,
        "rows": len(rows),
        "fixed_p0p1": fixed_p0p1,
        "errors": errors,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    if errors:
        for e in errors:
            print(f"  [LEDGER] {e}", flush=True)
    else:
        print(f"  [LEDGER] OK — {len(rows)} entries, {len(fixed_p0p1)} fixed P0/P1 all have tests", flush=True)
    return doc


if __name__ == "__main__":
    doc = validate_ledger(
        report_path=guard_repo_write(
            Path(ROOT / "reports" / "alpha_regression_ledger_702.json").resolve()
        )
    )
    print(f"[702] ok={doc['ok']} rows={doc['rows']} errors={doc['errors']}")
    sys.exit(0 if doc["ok"] else 1)
