from __future__ import annotations

"""Game Export Endpoint Evidence Export V2.

Writes a deterministic report proving the Game Export endpoint surface
matches its contract and is idempotent.

Output:
  work_root/reports/game_export_endpoint_evidence.json

Determinism:
  - no timestamps
  - canonical JSON serialization
  - pure w.r.t. (repo_root, work_root)
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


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


def _compute_endpoint_inputs_hash_v4(
    *,
    export_contract_sha256: str,
    export_report_sha256: str,
    bundle_sha256: str,
    world_snapshot_sha256: str,
    artifact_index_sha256: str,
    battle_replays_sha256: str,
    economy_ledger_sha256: str,
    map_tiles_sha256: str,
    stage: str,
) -> str:
    return hashlib.sha256(
        canonical_dumps(
            {
                "contract_sha256": str(export_contract_sha256),
                "export_report_sha256": str(export_report_sha256),
                "bundle_sha256": str(bundle_sha256),
                "world_snapshot_sha256": str(world_snapshot_sha256),
                "artifact_index_sha256": str(artifact_index_sha256),
                "battle_replays_sha256": str(battle_replays_sha256),
                "economy_ledger_sha256": str(economy_ledger_sha256),
                "map_tiles_sha256": str(map_tiles_sha256),
                "stage": str(stage),
            }
        ).encode("utf-8")
    ).hexdigest()


def export_game_export_endpoint_evidence(*, repo_root: Path, work_root: Path) -> Path:
    # Contracts
    endpoint_contract_path = repo_root / "game" / "contracts" / "game_export_endpoint_contract_v5.json"
    export_contract_path = repo_root / "game" / "contracts" / "game_export_contract_v1.json"

    endpoint_contract_obj = _read_json(endpoint_contract_path) if endpoint_contract_path.is_file() else None
    endpoint_contract_ok = bool(isinstance(endpoint_contract_obj, dict) and str(endpoint_contract_obj.get("schema") or "") == "game_export_endpoint_contract_v5")

    export_contract_sha256 = _sha256_file(export_contract_path) if export_contract_path.is_file() else ""
    endpoint_contract_sha256 = _sha256_file(endpoint_contract_path) if endpoint_contract_path.is_file() else ""

    # Call the same pure builder the HTTP handler uses.
    from clients.game_api.service import build_game_export_response_v1

    resp1 = build_game_export_response_v1(repo_root=repo_root, work_root=work_root, stage="MVP_READY")
    resp2 = build_game_export_response_v1(repo_root=repo_root, work_root=work_root, stage="MVP_READY")
    if not isinstance(resp1, dict) or "error" in resp1 or not isinstance(resp2, dict) or "error" in resp2:
        payload: Dict[str, Any] = {
            "schema": "game_export_endpoint_evidence_v2",
            "ok": False,
            "reason": str(
                (resp1.get("error") if isinstance(resp1, dict) else None)
                or (resp2.get("error") if isinstance(resp2, dict) else None)
                or "invalid_response"
            ),
            "game_export_endpoint_contract_ok": bool(endpoint_contract_ok),
            "immutability_ok": False,
            "stable_fields_match_ok": False,
            "bundle_sha256": "",
            "contract_path": (Path("game") / "contracts" / "game_export_contract_v1.json").as_posix(),
            "contract_sha256": str(export_contract_sha256),
            "endpoint_response_sample_sha256": "",
            "inputs_hash": "",
            "generated_by": "tools/game_export_endpoint_evidence_export.py",
            "schema_version": 2,
        }
        out = work_root / "reports" / "game_export_endpoint_evidence.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(canonical_dumps(payload), encoding="utf-8")
        return out

    # Idempotence: canonical response bytes must match across repeated calls.
    resp_bytes_1 = canonical_dumps(resp1).encode("utf-8")
    resp_bytes_2 = canonical_dumps(resp2).encode("utf-8")
    immutability_ok = resp_bytes_1 == resp_bytes_2

    # Validate response against contract enforced values.
    required_fields = (
        "schema",
        "schema_version",
        "stage",
        "bundle_path",
        "bundle_sha256",
        "world_snapshot_sha256",
        "artifact_index_sha256",
        "battle_replays_sha256",
        "economy_ledger_sha256",
        "map_tiles_sha256",
        "contract_path",
        "contract_sha256",
        "inputs_hash",
        "generated_by",
    )
    has_fields = all(k in resp1 for k in required_fields)

    schema_ok = str(resp1.get("schema") or "") == "game_export_response_v1"
    stage_ok = str(resp1.get("stage") or "") == "MVP_READY"
    bundle_path_ok = str(resp1.get("bundle_path") or "") == (Path("exports") / "game_mvp_v1.zip").as_posix()
    contract_path_ok = str(resp1.get("contract_path") or "") == (Path("game") / "contracts" / "game_export_contract_v1.json").as_posix()

    # Validate bundle sha against disk.
    bundle_sha_resp = str(resp1.get("bundle_sha256") or "")
    bundle_path_disk = work_root / (Path("exports") / "game_mvp_v1.zip")
    bundle_sha_disk = _sha256_file(bundle_path_disk) if bundle_path_disk.is_file() else ""
    bundle_sha_ok = bool(bundle_sha_disk) and (bundle_sha_disk == bundle_sha_resp)

    # Validate export report sha used by endpoint.
    export_report_path = work_root / "reports" / "game_export_bundle.json"
    export_report_sha256 = _sha256_file(export_report_path) if export_report_path.is_file() else ""

    # Validate snapshot sha against disk.
    snapshot_report_path = work_root / "reports" / "game_world_snapshot.json"
    snapshot_sha_disk = _sha256_file(snapshot_report_path) if snapshot_report_path.is_file() else ""
    snapshot_sha_resp = str(resp1.get("world_snapshot_sha256") or "")
    snapshot_sha_ok = bool(snapshot_sha_disk) and (snapshot_sha_disk == snapshot_sha_resp)

    artifact_index_report_path = work_root / "reports" / "game_artifact_index.json"
    artifact_index_sha_disk = _sha256_file(artifact_index_report_path) if artifact_index_report_path.is_file() else ""
    artifact_index_sha_resp = str(resp1.get("artifact_index_sha256") or "")
    artifact_index_sha_ok = bool(artifact_index_sha_disk) and (artifact_index_sha_disk == artifact_index_sha_resp)

    artifacts_root = work_root / "game" / "out" / "artifacts"
    battle_replays_sha_disk = _sha256_file(artifacts_root / "battle_replays.json") if (artifacts_root / "battle_replays.json").is_file() else ""
    economy_ledger_sha_disk = _sha256_file(artifacts_root / "economy_ledger.json") if (artifacts_root / "economy_ledger.json").is_file() else ""
    map_tiles_sha_disk = _sha256_file(artifacts_root / "map_tiles.json") if (artifacts_root / "map_tiles.json").is_file() else ""

    battle_replays_sha_resp = str(resp1.get("battle_replays_sha256") or "")
    economy_ledger_sha_resp = str(resp1.get("economy_ledger_sha256") or "")
    map_tiles_sha_resp = str(resp1.get("map_tiles_sha256") or "")

    battle_replays_sha_ok = bool(battle_replays_sha_disk) and (battle_replays_sha_disk == battle_replays_sha_resp)
    economy_ledger_sha_ok = bool(economy_ledger_sha_disk) and (economy_ledger_sha_disk == economy_ledger_sha_resp)
    map_tiles_sha_ok = bool(map_tiles_sha_disk) and (map_tiles_sha_disk == map_tiles_sha_resp)

    expected_inputs_hash = _compute_endpoint_inputs_hash_v4(
        export_contract_sha256=export_contract_sha256,
        export_report_sha256=export_report_sha256,
        bundle_sha256=bundle_sha_resp,
        world_snapshot_sha256=snapshot_sha_resp,
        artifact_index_sha256=artifact_index_sha_resp,
        battle_replays_sha256=battle_replays_sha_resp,
        economy_ledger_sha256=economy_ledger_sha_resp,
        map_tiles_sha256=map_tiles_sha_resp,
        stage="MVP_READY",
    )
    inputs_hash_ok = str(resp1.get("inputs_hash") or "") == expected_inputs_hash

    # Response contract SHA should match export contract SHA.
    contract_sha_ok = str(resp1.get("contract_sha256") or "") == str(export_contract_sha256)

    stable_fields = []
    if isinstance(endpoint_contract_obj, dict) and isinstance(endpoint_contract_obj.get("stable_fields"), list):
        stable_fields = [str(x) for x in endpoint_contract_obj.get("stable_fields") if isinstance(x, (str, int))]
    stable_fields_match_ok = True
    for f in stable_fields:
        if resp1.get(f) != resp2.get(f):
            stable_fields_match_ok = False
            break

    ok = bool(
        endpoint_contract_ok
        and has_fields
        and schema_ok
        and stage_ok
        and bundle_path_ok
        and contract_path_ok
        and bundle_sha_ok
        and snapshot_sha_ok
        and artifact_index_sha_ok
        and battle_replays_sha_ok
        and economy_ledger_sha_ok
        and map_tiles_sha_ok
        and inputs_hash_ok
        and contract_sha_ok
        and immutability_ok
        and stable_fields_match_ok
    )

    # Deterministic evidence inputs hash includes endpoint contract sha too.
    evidence_inputs_obj: Dict[str, str] = {
        "endpoint_contract_sha256": str(endpoint_contract_sha256),
        "export_contract_sha256": str(export_contract_sha256),
        "export_report_sha256": str(export_report_sha256),
        "bundle_sha256": str(bundle_sha_resp),
        "world_snapshot_sha256": str(snapshot_sha_resp),
        "artifact_index_sha256": str(artifact_index_sha_resp),
        "battle_replays_sha256": str(battle_replays_sha_resp),
        "economy_ledger_sha256": str(economy_ledger_sha_resp),
        "map_tiles_sha256": str(map_tiles_sha_resp),
        "expected_inputs_hash": str(expected_inputs_hash),
    }
    evidence_inputs_hash = _sha256_bytes(canonical_dumps(evidence_inputs_obj).encode("utf-8"))

    endpoint_response_sample_sha256 = _sha256_bytes(resp_bytes_1)

    payload = {
        "schema": "game_export_endpoint_evidence_v2",
        "ok": ok,
        "game_export_endpoint_contract_ok": bool(endpoint_contract_ok),
        "immutability_ok": bool(immutability_ok),
        "stable_fields_match_ok": bool(stable_fields_match_ok),
        "bundle_sha256": str(bundle_sha_resp),
        "contract_path": (Path("game") / "contracts" / "game_export_contract_v1.json").as_posix(),
        "contract_sha256": str(export_contract_sha256),
        "endpoint_response_sample_sha256": str(endpoint_response_sample_sha256),
        "inputs_hash": str(evidence_inputs_hash),
        "generated_by": "tools/game_export_endpoint_evidence_export.py",
        "schema_version": 2,
    }

    out = work_root / "reports" / "game_export_endpoint_evidence.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(canonical_dumps(payload), encoding="utf-8")
    return out


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Export Game Export Endpoint Evidence report")
    p.add_argument("--work-root", required=True)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_export_endpoint_evidence(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
