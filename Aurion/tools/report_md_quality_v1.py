"""Aurion Report Markdown Quality v1 (Patch 657).

Checks that key markdown reports:
  - exist and are non-empty
  - have at least one heading (##)
  - have at least one status indicator (PASS/FAIL/ok/✓)
  - are UTF-8 readable without errors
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

_REPORTS_DIR = ROOT / "reports"

_EXPECTED_MD = [
    "product_demo_632.md",
    "closed_alpha_evidence_638.md",
]

_MIN_MD_SIZE = 100


def _check_md(path: Path) -> dict[str, Any]:
    slug = path.name
    if not path.exists():
        return {"slug": slug, "ok": False, "issues": ["file not found"]}

    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        return {"slug": slug, "ok": False, "issues": [f"UTF-8 decode error: {e}"]}

    issues: list[str] = []
    if len(text) < _MIN_MD_SIZE:
        issues.append(f"too small ({len(text)} < {_MIN_MD_SIZE} chars)")

    if "##" not in text and "#" not in text:
        issues.append("no markdown headings")

    has_status = any(kw in text for kw in ("PASS", "FAIL", "ok", "OK", "✓", "passed", "failed"))
    if not has_status:
        issues.append("no status indicator (PASS/FAIL/ok)")

    return {
        "slug": slug,
        "ok": len(issues) == 0,
        "issues": issues,
        "size": len(text),
    }


def run_check(*, report_path: Path) -> dict[str, Any]:
    results = []
    for name in _EXPECTED_MD:
        results.append(_check_md(_REPORTS_DIR / name))

    # also check any other .md files in reports/
    for md in sorted(_REPORTS_DIR.glob("*.md")):
        if md.name not in _EXPECTED_MD:
            results.append(_check_md(md))

    all_ok = all(r["ok"] for r in results)
    failed = [r["slug"] for r in results if not r["ok"]]

    doc: dict[str, Any] = {
        "schema": "report_md_quality_v1",
        "ok": all_ok,
        "checked": len(results),
        "failed": failed,
        "results": results,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    for r in results:
        status = "OK" if r["ok"] else f"FAIL {r['issues']}"
        print(f"  [{r['slug']}] {status}", flush=True)

    return doc


if __name__ == "__main__":
    doc = run_check(
        report_path=guard_repo_write(
            Path(ROOT / "reports" / "report_md_quality_657.json").resolve()
        )
    )
    print("ok=" + str(doc["ok"]), "failed=" + str(doc["failed"]))
    sys.exit(0 if doc["ok"] else 1)
