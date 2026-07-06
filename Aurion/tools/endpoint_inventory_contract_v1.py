"""Aurion Endpoint Inventory Contract v1.

Purpose
-------
Extract all HTTP API endpoints defined in clients/game_api/service.py and
verify that each core endpoint has at least one test referencing it.

Steps:
  1. Parse service.py with regex to collect all `path == "/api/..."` patterns
  2. Scan tests/*.py for references to each extracted path
  3. Write a structured inventory report

The contract passes if all *core* endpoints (listed in CORE_ENDPOINTS) appear
in the test suite. Non-core endpoints are inventoried but not gated.

Exit codes:
  0 — all core endpoints covered by tests
  1 — one or more core endpoints have no test coverage
  2 — exception during analysis
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SERVICE_PY = ROOT / "clients" / "game_api" / "service.py"
_ROUTE_GLOB = "clients/game_api/*_route.py"
_TESTS_DIR = ROOT / "tests"

# Core endpoints that MUST appear in the test suite.
CORE_ENDPOINTS: list[str] = [
    "/api/health",
    "/api/game/health",
    "/api/game/beta/start",
    "/api/game/profile",
    "/api/game/map",
    "/api/game/command",
    "/api/game/export",
    "/api/game/season",
    "/api/game/leaderboard",
]

_PATH_PATTERN = re.compile(r'path\s*==\s*"(/api/[^"]+)"')


def _extract_endpoints(service_path: Path) -> list[str]:
    try:
        src = service_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for m in _PATH_PATTERN.finditer(src):
        ep = m.group(1)
        if ep not in seen:
            seen.add(ep)
            found.append(ep)
    return sorted(found)


def _extract_route_module_endpoints(repo_root: Path) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for rp in sorted(repo_root.glob(_ROUTE_GLOB)):
        try:
            src = rp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in _PATH_PATTERN.finditer(src):
            ep = m.group(1)
            if ep not in seen:
                seen.add(ep)
                found.append(ep)
    return sorted(found)


def _build_test_text_index(tests_dir: Path) -> str:
    parts: list[str] = []
    for f in sorted(tests_dir.glob("test_*.py")):
        try:
            parts.append(f.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
    return "\n".join(parts)


def run_inventory(report_path: Path) -> dict[str, Any]:
    all_endpoints = sorted(set(_extract_endpoints(_SERVICE_PY) + _extract_route_module_endpoints(ROOT)))
    test_corpus = _build_test_text_index(_TESTS_DIR)

    endpoint_records: list[dict[str, Any]] = []
    uncovered_core: list[str] = []

    all_ep_set = set(all_endpoints)
    for ep in all_endpoints:
        covered = ep in test_corpus
        is_core = ep in CORE_ENDPOINTS
        if is_core and not covered:
            uncovered_core.append(ep)
        endpoint_records.append({
            "endpoint": ep,
            "core": is_core,
            "covered_by_tests": covered,
        })

    # Also check core endpoints that may not be in service.py patterns
    # (some may be served via startswith checks)
    for ep in CORE_ENDPOINTS:
        if ep not in all_ep_set:
            covered = ep in test_corpus
            if not covered:
                uncovered_core.append(ep)
            endpoint_records.append({
                "endpoint": ep,
                "core": True,
                "covered_by_tests": covered,
                "note": "not found via path== pattern; may use startswith",
            })

    covered_count = sum(1 for r in endpoint_records if r["covered_by_tests"])

    doc: dict[str, Any] = {
        "schema": "endpoint_inventory_contract_v1",
        "ok": len(uncovered_core) == 0,
        "total_endpoints": len(endpoint_records),
        "covered_count": covered_count,
        "uncovered_core": sorted(set(uncovered_core)),
        "endpoints": endpoint_records,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Endpoint Inventory Contract v1")
    parser.add_argument("--report", default=str(ROOT / "reports" / "endpoint_inventory_contract_v1.json"))
    args = parser.parse_args(argv)

    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        doc = run_inventory(report_path)
        print(f"[ENDPOINT_INV] ok={doc['ok']}  total={doc['total_endpoints']}  covered={doc['covered_count']}")
        if doc["uncovered_core"]:
            print(f"[ENDPOINT_INV] UNCOVERED CORE: {doc['uncovered_core']}")
            return 1
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[ENDPOINT_INV] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
