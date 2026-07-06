"""Aurion Alpha Build Metadata v1 (Patch 752).

Produces a single metadata record describing the current build:
  version, build_label, test_count, test_files, last gate verdicts.

Reads the version markers, the test manifest, and any gate reports already in
reports/. Read-only — does not start servers or mutate state.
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

_GATE_REPORTS = {
    "closed_alpha_gate": "closed_alpha_gate_v1.json",
    "game_mvp_matrix": "game_mvp_matrix_650.json",
    "game_loop_gate": "game_loop_gate_720.json",
    "game_alpha_depth": "game_alpha_depth_730.json",
    "studio_saas_matrix": "studio_saas_matrix_671.json",
    "studio_product_matrix": "studio_product_matrix_742.json",
    "studio_alpha_gate": "studio_alpha_gate_745.json",
}


def _latest_version() -> str:
    versions: list[int] = []
    for p in sorted(ROOT.glob("AURION_VERSION_V*.txt")):
        digits = p.name.replace("AURION_VERSION_V", "").replace(".txt", "")
        if digits.isdigit():
            versions.append(int(digits))
    return f"v{max(versions)}" if versions else "v0"


def _test_count() -> tuple[int, int]:
    manifest_path = ROOT / "tests" / "TEST_MANIFEST.json"
    if not manifest_path.exists():
        return 0, 0
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0, 0
    files = data.get("files") or []
    total_tests = sum(len(f.get("tests") or []) for f in files)
    return len(files), total_tests


def _gate_verdict(name: str) -> Any:
    path = ROOT / "reports" / name
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("verdict") or data.get("ok")
    except (OSError, ValueError):
        return None


def build_metadata(*, report_path: Path) -> dict[str, Any]:
    version = _latest_version()
    test_files, test_count = _test_count()
    gates = {k: _gate_verdict(v) for k, v in _GATE_REPORTS.items()}

    doc: dict[str, Any] = {
        "schema": "alpha_build_metadata_v1",
        "ok": True,
        "version": version,
        "build_label": f"aurion-{version}-closed-alpha",
        "test_files": test_files,
        "test_count": test_count,
        "gate_verdicts": gates,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(f"  [build_metadata] {version} | {test_count} tests in {test_files} files", flush=True)
    return doc


if __name__ == "__main__":
    doc = build_metadata(
        report_path=guard_repo_write(Path(ROOT / "reports" / "alpha_build_metadata_752.json").resolve())
    )
    print(f"[752] version={doc['version']} tests={doc['test_count']}")
    sys.exit(0)
