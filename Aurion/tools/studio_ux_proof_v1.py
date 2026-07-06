"""Aurion Studio UX Proof v1.

Purpose
-------
Static analysis: verify that the Studio UI HTML files contain the key UX
elements required for a complete order journey (catalog display, order form,
order status, receipt).

No server is started. Pure file scan.

Exit codes:
  0 — all required elements found across Studio UI
  1 — one or more elements missing
  2 — exception during scan
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_STUDIO_UI = ROOT / "studio" / "ui"

# Each entry: (element_id, description, search_string)
REQUIRED_UX_ELEMENTS: list[tuple[str, str, str]] = [
    ("catalog_endpoint", "Studio catalog API path", "/catalog"),
    ("order_form_field", "Order form options field (JSON body)", "body: JSON.stringify"),
    ("template_id_field", "Template ID input or reference", "template_id"),
    ("order_id_field", "Order ID display or input", "order_id"),
    ("order_status_page", "Orders status page file", "orders.html"),
    ("receipt_page", "Receipt page file", "receipt.html"),
    ("intake_endpoint", "Intake/order fallback endpoint", "intake"),
]


def _scan_studio_ui(ui_root: Path) -> dict[str, list[str]]:
    """Return {element_id: [relative_file_paths_where_found]}."""
    results: dict[str, list[str]] = {eid: [] for eid, _, _ in REQUIRED_UX_ELEMENTS}

    if not ui_root.exists():
        return results

    all_files = sorted(ui_root.rglob("*"))
    for f in all_files:
        if f.suffix not in {".html", ".js", ".ts", ".css"}:
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = str(f.relative_to(ROOT)).replace("\\", "/")
        for eid, _, search in REQUIRED_UX_ELEMENTS:
            if search in text or search in f.name:
                if rel not in results[eid]:
                    results[eid].append(rel)

    # Also check for file existence (receipt.html, orders.html, etc.)
    for eid, _, search in REQUIRED_UX_ELEMENTS:
        if search.endswith(".html"):
            p = ui_root / search
            if p.exists():
                rel = str(p.relative_to(ROOT)).replace("\\", "/")
                if rel not in results[eid]:
                    results[eid].append(rel)

    return results


def run_proof(report_path: Path) -> dict[str, Any]:
    scan = _scan_studio_ui(_STUDIO_UI)

    element_records: list[dict[str, Any]] = []
    missing: list[str] = []
    for eid, desc, search in REQUIRED_UX_ELEMENTS:
        files = scan.get(eid) or []
        found = len(files) > 0
        if not found:
            missing.append(eid)
        element_records.append({
            "element_id": eid,
            "description": desc,
            "search": search,
            "found": found,
            "source_files": sorted(files),
        })

    doc: dict[str, Any] = {
        "schema": "studio_ux_proof_v1",
        "ok": len(missing) == 0,
        "required_count": len(REQUIRED_UX_ELEMENTS),
        "found_count": len(REQUIRED_UX_ELEMENTS) - len(missing),
        "missing": sorted(missing),
        "elements": element_records,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Studio UX Proof v1")
    parser.add_argument(
        "--report",
        default=str(ROOT / "reports" / "studio_ux_proof_v1.json"),
    )
    args = parser.parse_args(argv)

    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        doc = run_proof(report_path)
        print(f"[STUDIO_UX] ok={doc['ok']}  found={doc['found_count']}/{doc['required_count']}")
        if doc["missing"]:
            print(f"[STUDIO_UX] MISSING: {doc['missing']}")
            return 1
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[STUDIO_UX] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
