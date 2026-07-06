from __future__ import annotations

"""Studio Contract Evidence Export V1.

Writes a deterministic report proving the Studio export contract surface.

Output:
  work_root/reports/studio_contract_evidence.json

Determinism:
  - no timestamps
  - canonical JSON serialization
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def export_studio_contract_evidence(*, repo_root: Path, work_root: Path) -> Path:
    contract_path = repo_root / "studio" / "contracts" / "order_export_contract_v1.json"
    http_api_path = repo_root / "studio" / "http_api.py"

    contract_obj = _read_json(contract_path) if contract_path.is_file() else None
    contract_ok = isinstance(contract_obj, dict) and contract_obj.get("schema") == "order_export_contract_v1"

    required_endpoints_present = False
    try:
        txt = http_api_path.read_text(encoding="utf-8")
        required_endpoints_present = ("/export" in txt) and ("/download" in txt) and ('parts[2] in ("export", "download")' in txt)
    except OSError:
        required_endpoints_present = False

    required_paths: List[str] = [
        "studio/contracts/order_export_contract_v1.json",
        "studio/http_api.py",
        "tools/scoreboard_verify.py",
    ]
    required_paths_exist = all((repo_root / Path(rp)).exists() for rp in required_paths)

    ok = bool(contract_ok and required_endpoints_present and required_paths_exist)

    inputs_obj: Dict[str, str] = {
        "contract_sha256": _sha256_bytes(contract_path.read_bytes()) if contract_path.is_file() else "",
        "http_api_sha256": _sha256_bytes(http_api_path.read_bytes()) if http_api_path.is_file() else "",
    }
    inputs_hash = _sha256_bytes(canonical_dumps(inputs_obj).encode("utf-8"))

    payload: Dict[str, Any] = {
        "schema": "studio_contract_evidence_v1",
        "ok": ok,
        "order_export_contract_ok": bool(contract_ok),
        "required_endpoints_present": bool(required_endpoints_present),
        "required_paths_exist": bool(required_paths_exist),
        "inputs_hash": str(inputs_hash),
        "generated_by": "tools/studio_contract_evidence_export.py",
        "schema_version": 1,
    }

    out = work_root / "reports" / "studio_contract_evidence.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(canonical_dumps(payload), encoding="utf-8")
    return out


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export Studio Contract Evidence report")
    p.add_argument("--work-root", required=True)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_studio_contract_evidence(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
