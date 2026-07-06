from __future__ import annotations

"""Game MVP_READY Validation Proof V1.

Produces a deterministic, contract-driven proof that the MVP_READY export
surface is internally consistent and minimally meaningful.

Output:
  work_root/reports/game_mvp_ready_validation.json

Determinism:
  - No timestamps
  - No randomness
  - Canonical JSON serialization (sorted keys)
  - Sorted listings for zip members
"""

import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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


def _read_json(path: Path) -> Optional[Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def _as_posix_rel(p: Path) -> str:
    return p.as_posix()


def _zip_members_set(zip_path: Path) -> Tuple[bool, str, List[str]]:
    """Return (ok, reason, sorted_members)."""
    if not zip_path.is_file():
        return False, "bundle_missing", []
    try:
        with zipfile.ZipFile(zip_path, "r") as z:
            names = sorted([str(n) for n in z.namelist()], key=lambda s: s)
        return True, "", names
    except (OSError, zipfile.BadZipFile, ValueError):
        return False, "bundle_bad_zip", []


def export_game_mvp_ready_validation_proof(*, repo_root: Path, work_root: Path) -> Path:
    work_root.mkdir(parents=True, exist_ok=True)
    (work_root / ".aurion" / "status").mkdir(parents=True, exist_ok=True)

    contract_path = repo_root / "game" / "contracts" / "game_mvp_ready_contract_v1.json"
    tool_path = repo_root / "tools" / "game_mvp_ready_validation_proof.py"

    contract_sha256 = _sha256_file(contract_path) if contract_path.is_file() else ""
    tool_sha256 = _sha256_file(tool_path) if tool_path.is_file() else ""

    out = work_root / "reports" / "game_mvp_ready_validation.json"
    out.parent.mkdir(parents=True, exist_ok=True)

    contract_obj = _read_json(contract_path) if contract_path.is_file() else None
    required_reports: List[str] = []
    if isinstance(contract_obj, dict):
        rr = contract_obj.get("required_reports", [])
        if isinstance(rr, list):
            required_reports = [str(x) for x in rr]
    required_reports = sorted(required_reports, key=lambda s: s)

    reports_dir = work_root / "reports"
    missing_reports: List[str] = []
    required_reports_ok = True
    for rel in required_reports:
        p = work_root / rel
        if not p.is_file():
            required_reports_ok = False
            missing_reports.append(str(rel))

    # Read core reports.
    bundle_report = _read_json(reports_dir / "game_export_bundle.json")
    artifact_index_report = _read_json(reports_dir / "game_artifact_index.json")
    world_snapshot_report = _read_json(reports_dir / "game_world_snapshot.json")
    battle_replays_report = _read_json(reports_dir / "game_battle_replays.json")
    economy_ledger_report = _read_json(reports_dir / "game_economy_ledger.json")
    map_tiles_report = _read_json(reports_dir / "game_map_tiles.json")

    # Validate bundle report.
    bundle_ok = False
    bundle_reason = ""
    bundle_path_rel = ""
    bundle_sha256 = ""
    bundle_disk: Optional[Path] = None
    if isinstance(bundle_report, dict) and str(bundle_report.get("schema") or "") == "game_export_bundle_v1":
        bundle_path_rel = str(bundle_report.get("bundle_path") or "")
        bundle_sha256 = str(bundle_report.get("bundle_sha256") or "")
        if bundle_path_rel and ("\\" not in bundle_path_rel) and (not Path(bundle_path_rel).is_absolute()):
            bundle_disk = work_root / bundle_path_rel
            if bundle_disk.is_file():
                disk_sha = _sha256_file(bundle_disk)
                if disk_sha == bundle_sha256 and bool(bundle_report.get("ok") is True):
                    bundle_ok = True
                else:
                    bundle_reason = "bundle_sha_mismatch"
            else:
                bundle_reason = "bundle_missing"
        else:
            bundle_reason = "bundle_path_invalid"
    else:
        bundle_reason = "bundle_report_missing_or_schema_mismatch"

    # Validate artifact index links.
    index_ok = False
    index_reason = ""
    index_path_rel = ""
    index_sha256 = ""
    if isinstance(artifact_index_report, dict) and str(artifact_index_report.get("schema") or "") == "game_artifact_index_v1":
        index_path_rel = str(artifact_index_report.get("index_path") or "")
        index_sha256 = str(artifact_index_report.get("index_sha256") or "")
        index_disk = work_root / index_path_rel
        if index_disk.is_file():
            disk_sha = _sha256_file(index_disk)
            if disk_sha == index_sha256 and artifact_index_report.get("ok") is True:
                index_ok = True
            else:
                index_reason = "index_sha_mismatch"
        else:
            index_reason = "index_missing"
    else:
        index_reason = "index_report_missing_or_schema_mismatch"

    # Validate payload sha links for the MVP artifacts.
    payload_links_ok = True
    payload_link_issues: List[Dict[str, str]] = []

    def _check_payload_link(report_obj: Any, expected_schema: str, disk_root: Path, sha_field: str, path_field: str, label: str) -> None:
        nonlocal payload_links_ok
        if not isinstance(report_obj, dict) or str(report_obj.get("schema") or "") != expected_schema:
            payload_links_ok = False
            payload_link_issues.append({"label": label, "reason": "schema_mismatch"})
            return
        rel = str(report_obj.get(path_field) or "")
        sha = str(report_obj.get(sha_field) or "")
        if not rel or ("\\" in rel) or Path(rel).is_absolute():
            payload_links_ok = False
            payload_link_issues.append({"label": label, "reason": "path_invalid"})
            return
        fp = disk_root / rel
        if not fp.is_file():
            payload_links_ok = False
            payload_link_issues.append({"label": label, "reason": "missing"})
            return
        disk_sha = _sha256_file(fp)
        if disk_sha != sha:
            payload_links_ok = False
            payload_link_issues.append({"label": label, "reason": "sha_mismatch"})

    out_root = work_root / "game" / "out"
    _check_payload_link(world_snapshot_report, "game_world_snapshot_report_v1", work_root, "snapshot_sha256", "snapshot_path", "world_snapshot")
    _check_payload_link(battle_replays_report, "game_battle_replays_v1", out_root, "payload_sha256", "payload_path", "battle_replays")
    _check_payload_link(economy_ledger_report, "game_economy_ledger_v1", out_root, "payload_sha256", "payload_path", "economy_ledger")
    _check_payload_link(map_tiles_report, "game_map_tiles_v1", out_root, "payload_sha256", "payload_path", "map_tiles")

    # Sanity checks.
    sanity_ok = True
    sanity_issues: List[str] = []

    def _expect_int_ge(obj: Any, field: str, min_value: int, label: str) -> None:
        nonlocal sanity_ok
        if not isinstance(obj, dict):
            sanity_ok = False
            sanity_issues.append(f"{label}:{field}:missing_object")
            return
        v = obj.get(field)
        if not isinstance(v, int) or v < int(min_value):
            sanity_ok = False
            sanity_issues.append(f"{label}:{field}:invalid")

    _expect_int_ge(map_tiles_report, "tiles_total", 1, "map_tiles")
    _expect_int_ge(battle_replays_report, "replays_total", 1, "battle_replays")
    _expect_int_ge(economy_ledger_report, "total_accounts", 1, "economy_ledger")
    _expect_int_ge(world_snapshot_report, "ticks_ran", 1, "world_snapshot")

    # Zip content expectations.
    zip_ok = True
    zip_reason = ""
    zip_members: List[str] = []
    zip_contains_required = True
    zip_missing: List[str] = []

    if bundle_disk is None:
        zip_ok = False
        zip_reason = "bundle_missing"
    else:
        ok_zip, zr, members = _zip_members_set(bundle_disk)
        zip_ok = bool(ok_zip)
        zip_reason = str(zr)
        zip_members = list(members)

    # Bundle contents: keep expectations aligned with game_export_bundle_v1.
    # The bundle is a deliverable snapshot. Not every report produced in work_root
    # is packaged into the zip.
    expected_zip_paths = sorted(
        [
            "game_index.json",
            "game_world_snapshot.json",
            "artifacts/battle_replays.json",
            "artifacts/economy_ledger.json",
            "artifacts/map_tiles.json",
            "artifacts/portal_onboarding.json",
            "reports/game_battle_replays.json",
            "reports/game_economy_ledger.json",
            "reports/game_map_tiles.json",
        ],
        key=lambda s: s,
    )

    if zip_ok:
        mset = set(zip_members)
        for exp in expected_zip_paths:
            if exp not in mset:
                zip_contains_required = False
                zip_missing.append(str(exp))
    else:
        zip_contains_required = False
        for exp in expected_zip_paths:
            zip_missing.append(str(exp))

    if not zip_contains_required:
        zip_missing = sorted(zip_missing, key=lambda s: s)

    # Overall result.
    ok = bool(required_reports_ok and bundle_ok and index_ok and payload_links_ok and sanity_ok and zip_contains_required)

    reason_parts: List[str] = []
    if not required_reports_ok:
        reason_parts.append("required_reports_missing")
    if not bundle_ok:
        reason_parts.append(bundle_reason or "bundle_invalid")
    if not index_ok:
        reason_parts.append(index_reason or "index_invalid")
    if not payload_links_ok:
        reason_parts.append("payload_links_invalid")
    if not sanity_ok:
        reason_parts.append("sanity_failed")
    if not zip_contains_required:
        reason_parts.append("bundle_contents_missing")
    reason = "|".join([p for p in reason_parts if p])

    inputs_obj: Dict[str, Any] = {
        "contract_sha256": str(contract_sha256),
        "tool_sha256": str(tool_sha256),
        "bundle_report_sha256": _sha256_bytes(canonical_dumps(bundle_report or {}).encode("utf-8")) if isinstance(bundle_report, dict) else "",
        "artifact_index_report_sha256": _sha256_bytes(canonical_dumps(artifact_index_report or {}).encode("utf-8")) if isinstance(artifact_index_report, dict) else "",
        "stage": "MVP_READY",
    }
    inputs_hash = _sha256_bytes(canonical_dumps(inputs_obj).encode("utf-8"))

    payload: Dict[str, Any] = {
        "schema": "game_mvp_ready_validation_v1",
        "schema_version": 1,
        "ok": bool(ok),
        "reason": str(reason),
        "stage": "MVP_READY",
        "required_reports": list(required_reports),
        "required_reports_ok": bool(required_reports_ok),
        "missing_reports": list(missing_reports),
        "bundle_ok": bool(bundle_ok),
        "bundle_path": str(bundle_path_rel),
        "bundle_sha256": str(bundle_sha256),
        "index_ok": bool(index_ok),
        "index_path": str(index_path_rel),
        "index_sha256": str(index_sha256),
        "payload_links_ok": bool(payload_links_ok),
        "payload_link_issues": list(payload_link_issues),
        "sanity_ok": bool(sanity_ok),
        "sanity_issues": list(sanity_issues),
        "bundle_zip_ok": bool(zip_ok),
        "bundle_zip_reason": str(zip_reason),
        "bundle_contains_required": bool(zip_contains_required),
        "bundle_missing_paths": list(zip_missing),
        "inputs_hash": str(inputs_hash),
        "generated_by": "tools/game_mvp_ready_validation_proof.py",
    }

    out.write_text(canonical_dumps(payload), encoding="utf-8")
    return out


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description="Validate MVP_READY bundle surface and produce proof report")
    p.add_argument("--work-root", required=True)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_mvp_ready_validation_proof(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
