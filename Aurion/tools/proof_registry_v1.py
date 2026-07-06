"""Aurion Proof Registry v1 (Patch 683).

Indexes all proof/report JSON files in reports/ and game/out/.
For each file: records schema, ok status, file size, sha256.
Produces a canonical registry for audit/evidence purposes.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SCAN_DIRS = [
    ROOT / "reports",
]

_KEY_SCHEMAS = {
    "beta_readiness_matrix_v1",
    "closed_alpha_gate_v1",
    "game_mvp_matrix_v1",
    "studio_saas_matrix_v1",
    "cockpit_status_v1",
    "closed_alpha_evidence_638",
    "unified_product_demo_v1",
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()[:16]


def _parse_proof(path: Path) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "file": str(path.relative_to(ROOT)),
        "size": path.stat().st_size,
        "sha256_prefix": _sha256(path),
        "schema": None,
        "ok": None,
        "is_key": False,
    }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            entry["schema"] = data.get("schema")
            entry["ok"] = data.get("ok")
            entry["is_key"] = entry["schema"] in _KEY_SCHEMAS
    except (OSError, ValueError) as e:
        entry["parse_error"] = str(e)
    return entry


def build_registry(*, scan_dirs: list[Path] | None = None) -> dict[str, Any]:
    dirs = scan_dirs if scan_dirs is not None else _SCAN_DIRS
    entries: list[dict[str, Any]] = []

    for d in dirs:
        if not d.exists():
            continue
        for f in sorted(d.glob("*.json")):
            if f.is_file():
                entries.append(_parse_proof(f))

    key_entries = [e for e in entries if e["is_key"]]
    ok_count = sum(1 for e in entries if e.get("ok") is True)
    fail_count = sum(1 for e in entries if e.get("ok") is False)

    return {
        "schema": "proof_registry_v1",
        "total_files": len(entries),
        "key_proofs_found": len(key_entries),
        "ok_count": ok_count,
        "fail_count": fail_count,
        "key_proofs": key_entries,
        "entries": entries,
    }


def run_registry(*, report_path: Path) -> dict[str, Any]:
    doc = build_registry()
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"  proof_registry: {doc['total_files']} files, "
          f"{doc['key_proofs_found']} key proofs, "
          f"ok={doc['ok_count']} fail={doc['fail_count']}", flush=True)
    return doc


if __name__ == "__main__":
    doc = run_registry(
        report_path=guard_repo_write(
            Path(ROOT / "reports" / "proof_registry_683.json").resolve()
        )
    )
    print("total:", doc["total_files"], "key:", doc["key_proofs_found"])
    sys.exit(0)
