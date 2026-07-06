from __future__ import annotations

"""Game Contract Evidence Export V1.

Writes a deterministic report proving the game export contract surface.

Output:
  work_root/reports/game_contract_evidence.json

Determinism:
  - no timestamps
  - canonical JSON serialization
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps
from tools.game_export_bundle_v1 import compute_game_export_inputs_hash


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def export_game_contract_evidence(*, repo_root: Path, work_root: Path) -> Path:
    contract_path = repo_root / "game" / "contracts" / "game_export_contract_v1.json"
    export_tool_path = repo_root / "tools" / "game_export_bundle_v1.py"
    evidence_tool_path = repo_root / "tools" / "game_contract_evidence_export.py"

    contract_obj = _read_json(contract_path) if contract_path.is_file() else None
    contract_ok = isinstance(contract_obj, dict) and contract_obj.get("schema") == "game_export_contract_v1"

    export_tool_present = export_tool_path.is_file()
    evidence_tool_present = evidence_tool_path.is_file()

    bundle_report_path = work_root / "reports" / "game_export_bundle.json"
    bundle_zip_path = work_root / "exports" / "game_mvp_v1.zip"

    bundle_report_obj = _read_json(bundle_report_path) if bundle_report_path.is_file() else None
    bundle_report_ok = isinstance(bundle_report_obj, dict) and bundle_report_obj.get("schema") == "game_export_bundle_v1"

    bundle_sha_reported = str(bundle_report_obj.get("bundle_sha256") or "") if isinstance(bundle_report_obj, dict) else ""
    bundle_sha_actual = _sha256_file(bundle_zip_path) if bundle_zip_path.is_file() else ""
    bundle_sha_ok = bool(bundle_sha_actual) and (bundle_sha_actual == bundle_sha_reported)

    inputs_hash_reported = str(bundle_report_obj.get("inputs_hash") or "") if isinstance(bundle_report_obj, dict) else ""
    inputs_hash_actual = compute_game_export_inputs_hash(repo_root=repo_root)
    inputs_hash_ok = bool(inputs_hash_reported) and (inputs_hash_reported == inputs_hash_actual)

    ok = bool(contract_ok and export_tool_present and evidence_tool_present and bundle_report_ok and bundle_sha_ok and inputs_hash_ok)

    inputs_obj: Dict[str, str] = {
        "contract_sha256": _sha256_bytes(contract_path.read_bytes()) if contract_path.is_file() else "",
        "export_tool_sha256": _sha256_bytes(export_tool_path.read_bytes()) if export_tool_path.is_file() else "",
        "bundle_report_sha256": _sha256_bytes(bundle_report_path.read_bytes()) if bundle_report_path.is_file() else "",
        "bundle_zip_sha256": str(bundle_sha_actual),
        "computed_inputs_hash": str(inputs_hash_actual),
    }
    inputs_hash = _sha256_bytes(canonical_dumps(inputs_obj).encode("utf-8"))

    payload: Dict[str, Any] = {
        "schema": "game_contract_evidence_v1",
        "ok": ok,
        "game_export_contract_ok": bool(contract_ok),
        "export_tool_present": bool(export_tool_present),
        "bundle_report_ok": bool(bundle_report_ok),
        "bundle_sha_ok": bool(bundle_sha_ok),
        "inputs_hash_ok": bool(inputs_hash_ok),
        "inputs_hash": str(inputs_hash),
        "generated_by": "tools/game_contract_evidence_export.py",
        "schema_version": 1,
    }

    out = work_root / "reports" / "game_contract_evidence.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(canonical_dumps(payload), encoding="utf-8")
    return out


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export Game Contract Evidence report")
    p.add_argument("--work-root", required=True)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_contract_evidence(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
