"""Aurion Player Journey UI Proof v1.

Purpose
-------
Static analysis: verify that the web UI (HTML + JS files) references every
API path required for a complete single-player journey.

The proof never starts a server. It scans the source files and writes a JSON
report documenting which paths were found and which are missing.

Exit codes:
  0 — all required paths found
  1 — one or more required paths missing from UI sources
  2 — exception during scan
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

# API paths that must be reachable by the player journey UI.
REQUIRED_JOURNEY_PATHS: list[str] = [
    "/api/health",
    "/api/game/health",
    "/api/game/beta/start",
    "/api/game/profile",
    "/api/game/map",
    "/api/game/map/tile_explain",
    "/api/game/command",
    "/api/game/reports",
]

# UI source roots to scan.
_UI_ROOTS: list[Path] = [
    ROOT / "clients" / "game_api" / "web_ui",
    ROOT / "aurion_web",
]

_SCAN_EXTENSIONS = {".html", ".js", ".ts", ".jsx", ".tsx"}


def _scan_ui_sources(ui_roots: list[Path]) -> dict[str, list[str]]:
    """Return {path_string: [file_relative_paths_where_found]}."""
    results: dict[str, list[str]] = {p: [] for p in REQUIRED_JOURNEY_PATHS}

    for root in ui_roots:
        if not root.exists():
            continue
        for f in sorted(root.rglob("*")):
            if f.suffix not in _SCAN_EXTENSIONS:
                continue
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            rel = str(f.relative_to(ROOT)).replace("\\", "/")
            for api_path in REQUIRED_JOURNEY_PATHS:
                if api_path in text:
                    results[api_path].append(rel)

    return results


def run_proof(report_path: Path) -> dict[str, Any]:
    """Run the static scan and write the proof report."""
    scan_results = _scan_ui_sources(_UI_ROOTS)

    path_records: list[dict[str, Any]] = []
    missing: list[str] = []
    for api_path, files in scan_results.items():
        found = len(files) > 0
        if not found:
            missing.append(api_path)
        path_records.append({
            "api_path": api_path,
            "found": found,
            "source_files": sorted(files),
        })

    doc: dict[str, Any] = {
        "schema": "player_journey_ui_proof_v1",
        "ok": len(missing) == 0,
        "required_count": len(REQUIRED_JOURNEY_PATHS),
        "found_count": len(REQUIRED_JOURNEY_PATHS) - len(missing),
        "missing": sorted(missing),
        "paths": path_records,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Aurion Player Journey UI Proof v1"
    )
    parser.add_argument(
        "--report",
        default=str(ROOT / "reports" / "player_journey_ui_proof_v1.json"),
    )
    args = parser.parse_args(argv)

    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        doc = run_proof(report_path)
        print(f"[UI_PROOF] ok={doc['ok']}  found={doc['found_count']}/{doc['required_count']}")
        if doc["missing"]:
            print(f"[UI_PROOF] MISSING: {doc['missing']}")
            return 1
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[UI_PROOF] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
