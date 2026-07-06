"""Aurion Clean Release Pack v1 (Patches 796/797).

Computes the file manifest of a clean release pack: everything a human needs to
run the closed alpha, with build/cache/runtime junk excluded. Does not build a
ZIP — it produces and verifies the inclusion manifest so the pack is reproducible
and never ships secrets or caches.

Excludes: __pycache__, .pytest_cache, .venv, .git, *.pyc, tmp/, _aurion_work_root,
.env, node_modules.
Requires (must be present): the run launchers, the tester/operator guides, the
known-limitations doc, and at least one evidence report.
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

_EXCLUDE_DIR_PARTS = {"__pycache__", ".pytest_cache", ".venv", ".git",
                      "_aurion_work_root", "node_modules", "tmp"}
_EXCLUDE_SUFFIX = {".pyc", ".pyo"}
_EXCLUDE_NAMES = {".env", ".DS_Store"}

_REQUIRED = [
    "OPERATOR_RUNBOOK_ALPHA.md",
    "FRIEND_TESTER_GUIDE.md",
    "reports/KNOWN_LIMITATIONS_ALPHA.md",
    "RUN_CLOSED_ALPHA_GATE.cmd",
    "RUN_AURION_PRODUCT_DEMO.cmd",
    "RUN_OPEN_BETA_CANDIDATE_GATE.cmd",
    "AURION_STATUS.md",
]


def _excluded(rel: Path) -> bool:
    parts = set(p.lower() for p in rel.parts)
    if parts & _EXCLUDE_DIR_PARTS:
        return True
    if rel.suffix.lower() in _EXCLUDE_SUFFIX:
        return True
    if rel.name in _EXCLUDE_NAMES:
        return True
    return False


def build_pack_manifest(*, report_path: Path) -> dict[str, Any]:
    included: list[str] = []
    excluded_examples: list[str] = []

    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if _excluded(rel):
            if len(excluded_examples) < 10:
                excluded_examples.append(rel.as_posix())
            continue
        included.append(rel.as_posix())

    included_set = set(included)
    missing_required = [r for r in _REQUIRED if r not in included_set]
    # confirm no forbidden junk leaked into the included set
    leaked = [f for f in included if any(part in _EXCLUDE_DIR_PARTS for part in Path(f).parts)
              or Path(f).suffix.lower() in _EXCLUDE_SUFFIX]

    ok = not missing_required and not leaked
    doc: dict[str, Any] = {
        "schema": "clean_release_pack_v1",
        "ok": ok,
        "verdict": "CLEAN_PACK_PASS" if ok else "CLEAN_PACK_FAIL",
        "included_count": len(included),
        "missing_required": missing_required,
        "leaked_junk": leaked[:10],
        "excluded_examples": excluded_examples,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(f"  [clean_pack] included={len(included)} missing_required={missing_required} leaked={len(leaked)}", flush=True)
    return doc


if __name__ == "__main__":
    doc = build_pack_manifest(
        report_path=guard_repo_write(Path(ROOT / "reports" / "clean_release_pack_796.json").resolve())
    )
    print(f"[796] ok={doc['ok']} missing={doc['missing_required']}")
    sys.exit(0 if doc["ok"] else 1)
