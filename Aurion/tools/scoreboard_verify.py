"""tools.scoreboard_verify

Scoreboard V2 evidence orchestrator.

Goal
----
Produce a deterministic, evidence-backed truth/scoreboard.json inside a work root.

This tool is intentionally "boring":
  - no time/random/uuid
  - no network
  - no pytest execution (pytest is too heavy for tooling)

It runs deterministic collectors that write reports/*.json, then:
  1) computes computed_from = [{path, sha256}] from those reports (sorted by path)
  2) computes scoreboard base metrics (aurion.ops.scoreboard_v1)
  3) attaches cross-layer objectives (aurion.ops.progress_proof_v1)
  4) writes truth/scoreboard.json canonical

Exit code:
  0 = scoreboard written and all required report files are present and valid
  1 = scoreboard written but one or more required reports are missing/invalid

This creates a "hard runtime proof" surface without pretending to run heavy tests.
"""

from __future__ import annotations

# When executed as a script (python tools/scoreboard_verify.py), sys.path[0]
# points to the tools/ directory. Ensure repo root is on sys.path so imports
# like aurion_core.* resolve deterministically.
import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple, Optional, Set

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Compute and persist Progress Proof Scoreboard (deterministic)")
    p.add_argument(
        "--work-root",
        required=True,
        help="Work root that contains .aurion/ and truth/ directories (e.g. _aurion_work_root)",
    )
    p.add_argument("--seed", type=int, default=1, help="Deterministic seed for game funloop proof")
    p.add_argument(
        "--mode",
        choices=("dev", "ship"),
        default="dev",
        help="Scoreboard execution mode. dev=full evidence surface, ship=green ship certificate subset",
    )
    p.add_argument(
        "--pytest-junitxml",
        default="",
        help=(
            "Optional pytest JUnit XML path. If provided, scoreboard_verify imports it into "
            "work_root/.aurion/status/pytest_evidence.json before exporting reports/pytest_evidence.json. "
            "This enables green dev-mode pytest objectives without running pytest inside tooling."
        ),
    )
    return p.parse_args()


def _ship_required_objectives_v1() -> Set[str]:
    """Objectives that must be true for a clean work_root to be considered "ship green".

    Ship mode is intentionally smaller than dev mode: it excludes objectives that require
    external/manual evidence (full pytest run, paid studio order, HTTP export endpoint, etc.).
    """

    return {
        # Determinism: truth-critical blockers must be zero.
        "nondeterminism_report_ok",
        # Portal onboarding artifact must exist and sha must match.
        "portal_onboarding_present",
        # Game must be able to generate a minimal deterministic world and artifacts.
        "game_contract_ok",
        "game_artifacts_ok",
        "game_mvp_smoke_ok",
        "game_world_snapshot_ok",
        "game_mvp_ready_ok",
        # Balance guard: ship-safe deterministic sanity probe.
        "game_balance_probe_ok",
        "balance_contract_ok",
        "game_gear_law_ok",
        "game_gear_pacing_ok",
        "game_gear_drop_tables_ok",
        "game_market_law_ok",
        "game_hero_economy_ok",
        "game_hero_shard_economy_ok",
        "game_expeditions_ok",
        "ui_reasons_ok",
        "ui_map_contract_ok",
        "ui_village_contract_ok",
        "village_buildings_catalog_ok",
        "dungeon_tile_contract_ok",
        "dungeon_rewards_report_ok",
        "dungeon_rewards_catalog_ok",
        "loot_use_contract_ok",
        "research_contract_ok",
        "village_upgrade_contract_ok",
        # Studio contract evidence should be present (does not require a paid order).
        "studio_contract_ok",
        "studio_catalog_ok",
        # Trust-gate surface: product contract must validate (computed from trust_gate proof).
        "studio_product_contract_ok",
    }


def _objective_for_report_path_v1(path: str) -> Optional[str]:
    """Best-effort mapping: report -> objective key (deterministic, no IO)."""
    p = str(path or "")
    mp = {
        "reports/game_hero_economy_invariants.json": "game_hero_economy_ok",
        "reports/game_hero_shard_economy_invariants.json": "game_hero_shard_economy_ok",
        "reports/game_gear_law_proof.json": "game_gear_law_ok",
        "reports/game_gear_economy_pacing_report.json": "game_gear_pacing_ok",
        "reports/game_gear_drop_tables_proof.json": "game_gear_drop_tables_ok",
        "reports/game_market_law_proof.json": "game_market_law_ok",
        "reports/game_loot_drop_evidence.json": "game_loot_drop_ok",
        "reports/game_export_e2e_proof.json": "game_export_e2e_ok",
        "reports/game_export_endpoint_evidence.json": "game_export_endpoint_ok",
        "reports/game_mvp_ready_validation.json": "game_mvp_ready_ok",
        "reports/game_mvp_smoke_proof.json": "game_mvp_smoke_ok",
        "reports/game_world_snapshot.json": "game_world_snapshot_ok",
        "reports/nondeterminism_report.json": "nondeterminism_report_ok",
        "reports/studio_catalog_verify.json": "studio_catalog_ok",
        "reports/studio_contract_evidence.json": "studio_contract_ok",
        "reports/studio_trust_gate_proof.json": "studio_product_contract_ok",
        "reports/ui_reasons_proof.json": "ui_reasons_ok",
        "reports/ui_map_contract_proof.json": "ui_map_contract_ok",
        "reports/ui_village_contract_proof.json": "ui_village_contract_ok",
        "reports/region_control_v1.json": "game_region_control_ok",
        "reports/village_buildings_catalog_proof.json": "village_buildings_catalog_ok",
        "reports/dungeon_tile_contract_proof.json": "dungeon_tile_contract_ok",
        "reports/dungeon_rewards_report_proof.json": "dungeon_rewards_report_ok",
        "reports/dungeon_rewards_catalog_proof.json": "dungeon_rewards_catalog_ok",
        "reports/loot_use_contract_proof.json": "loot_use_contract_ok",
        "reports/research_contract_proof.json": "research_contract_ok",
        "reports/ops_events_export_proof.json": "ops_events_export_ok",
        "reports/ops_outbox_proof.json": "ops_outbox_ok",
        "reports/game_expeditions_proof.json": "game_expeditions_ok",
    }
    if p in mp:
        return mp[p]
    return None


def _compute_objective_reasons_v1(*, objectives: Dict[str, Any], reports_required_issues: List[Dict[str, Any]]) -> Dict[str, str]:
    """Return a small, deterministic explanation map for failing objectives."""
    reasons: Dict[str, str] = {}

    # 1) Map report-level failures to objectives when we can.
    for issue in list(reports_required_issues or []):
        if not isinstance(issue, dict):
            continue
        path = str(issue.get("path") or "")
        status = str(issue.get("status") or "")
        obj = _objective_for_report_path_v1(path)
        if obj and objectives.get(obj) is False:
            reasons[obj] = f"report:{path}:{status}"

    # 2) Fallback: mark any remaining False objectives with a generic code.
    for k, v in (objectives or {}).items():
        if v is False and str(k) not in reasons:
            reasons[str(k)] = "objective:false"

    return reasons


def _required_reports_for_mode(*, mode: str) -> List[Tuple[str, str]]:
    """Required reports list per mode.

    In dev mode we require the full evidence surface.
    In ship mode we require only reports that can be generated deterministically in a clean work_root.
    """

    dev_required: List[Tuple[str, str]] = [
        ("reports/nondeterminism_report.json", "nondeterminism_report_v2"),
        ("reports/pytest_evidence.json", "pytest_evidence_v2"),
        ("reports/pytest_summary.json", "pytest_summary_v1"),
        ("reports/studio_receipt_proof.json", "studio_receipt_proof_v1"),
        ("reports/studio_mvp_smoke.json", "studio_mvp_smoke_v1"),
        ("reports/studio_trust_gate_proof.json", "studio_trust_gate_proof_v2"),
        ("reports/studio_catalog_verify.json", "studio_catalog_verify_v1"),
        ("reports/game_onboarding_smoke.json", "game_onboarding_smoke_v1"),
        ("reports/game_portal_onboarding.json", "game_portal_onboarding_v1"),
        ("reports/game_mvp_ready_validation.json", "game_mvp_ready_validation_v1"),
        ("reports/game_mvp_smoke_proof.json", "game_mvp_smoke_proof_v1"),
        ("reports/game_balance_probe.json", "game_balance_probe_v1"),
        ("reports/balance_contract.json", "balance_contract_v1"),
        ("reports/game_world_snapshot.json", "game_world_snapshot_report_v1"),
        ("reports/game_artifact_index.json", "game_artifact_index_v1"),
        ("reports/game_export_bundle.json", "game_export_bundle_v1"),
        ("reports/game_contract_evidence.json", "game_contract_evidence_v1"),
        ("reports/game_gear_law_proof.json", "game_gear_law_proof_v1"),
        ("reports/game_gear_economy_pacing_report.json", "game_gear_economy_pacing_report_v1"),
        ("reports/game_gear_drop_tables_proof.json", "game_gear_drop_tables_proof_v1"),
        ("reports/game_market_law_proof.json", "game_market_law_proof_v1"),
        ("reports/game_hero_economy_invariants.json", "game_hero_economy_invariants_v1"),
        ("reports/game_hero_shard_economy_invariants.json", "game_hero_shard_economy_invariants_v1"),
        ("reports/ui_reasons_proof.json", "ui_reasons_proof_v1"),
        ("reports/ui_map_contract_proof.json", "ui_map_contract_proof_v1"),
        ("reports/ops_events_export_proof.json", "ops_events_export_proof_v1"),
        ("reports/ops_outbox_proof.json", "ops_outbox_proof_v1"),
        ("reports/region_control_v1.json", "region_control_v1"),
        ("reports/game_expeditions_proof.json", "game_expeditions_proof_v1"),
        ("reports/building_catalog_proof.json", "building_catalog_proof_v1"),
        ("reports/alchemy_recipes_proof.json", "alchemy_recipes_proof_v1"),
        ("reports/game_loot_drop_evidence.json", "game_loot_drop_evidence_v1"),
        ("reports/game_export_endpoint_evidence.json", "game_export_endpoint_evidence_v2"),
        ("reports/game_export_e2e_proof.json", "game_export_e2e_proof_v1"),
        ("reports/game_funloop_proof.json", "game_funloop_proof_v1"),
        ("reports/game_loop_10min_proof.json", "game_loop_10min_proof_v1"),
        ("reports/player_belief_summary.json", "player_belief_summary_v1"),
        ("reports/studio_commerce_proof.json", "studio_commerce_proof_v1"),
        ("reports/studio_full_order_e2e_proof.json", "studio_full_order_e2e_proof_v1"),
        ("reports/studio_contract_evidence.json", "studio_contract_evidence_v1"),
    ]

    if str(mode) == "dev":
        return dev_required

    # ship mode subset: no paid order proof, no HTTP export endpoint, no full-suite pytest pass.
    return [
        ("reports/nondeterminism_report.json", "nondeterminism_report_v2"),
        ("reports/pytest_evidence.json", "pytest_evidence_v2"),
        ("reports/pytest_summary.json", "pytest_summary_v1"),
        ("reports/studio_mvp_smoke.json", "studio_mvp_smoke_v1"),
        ("reports/studio_trust_gate_proof.json", "studio_trust_gate_proof_v2"),
        ("reports/studio_catalog_verify.json", "studio_catalog_verify_v1"),
        ("reports/studio_contract_evidence.json", "studio_contract_evidence_v1"),
        ("reports/game_portal_onboarding.json", "game_portal_onboarding_v1"),
        ("reports/game_mvp_smoke_proof.json", "game_mvp_smoke_proof_v1"),
        ("reports/game_balance_probe.json", "game_balance_probe_v1"),
        ("reports/balance_contract.json", "balance_contract_v1"),
        ("reports/game_world_snapshot.json", "game_world_snapshot_report_v1"),
        ("reports/game_artifact_index.json", "game_artifact_index_v1"),
        ("reports/game_export_bundle.json", "game_export_bundle_v1"),
        ("reports/game_contract_evidence.json", "game_contract_evidence_v1"),
        ("reports/game_gear_law_proof.json", "game_gear_law_proof_v1"),
        ("reports/game_gear_economy_pacing_report.json", "game_gear_economy_pacing_report_v1"),
        ("reports/game_gear_drop_tables_proof.json", "game_gear_drop_tables_proof_v1"),
        ("reports/game_market_law_proof.json", "game_market_law_proof_v1"),
        ("reports/game_hero_economy_invariants.json", "game_hero_economy_invariants_v1"),
        ("reports/game_hero_shard_economy_invariants.json", "game_hero_shard_economy_invariants_v1"),
        ("reports/ui_reasons_proof.json", "ui_reasons_proof_v1"),
        ("reports/ui_map_contract_proof.json", "ui_map_contract_proof_v1"),
        ("reports/ui_village_contract_proof.json", "ui_village_contract_proof_v1"),
        ("reports/village_buildings_catalog_proof.json", "village_buildings_catalog_proof_v1"),
        ("reports/dungeon_tile_contract_proof.json", "dungeon_tile_contract_proof_v1"),
        ("reports/dungeon_rewards_report_proof.json", "dungeon_rewards_report_proof_v1"),
        ("reports/dungeon_rewards_catalog_proof.json", "dungeon_rewards_catalog_proof_v1"),
        ("reports/loot_use_contract_proof.json", "loot_use_contract_proof_v1"),
        ("reports/research_contract_proof.json", "research_contract_proof_v1"),
        ("reports/village_upgrade_contract_proof.json", "village_upgrade_contract_proof_v1"),
        ("reports/game_expeditions_proof.json", "game_expeditions_proof_v1"),
        ("reports/building_catalog_proof.json", "building_catalog_proof_v1"),
        ("reports/alchemy_recipes_proof.json", "alchemy_recipes_proof_v1"),
        ("reports/game_loot_drop_evidence.json", "game_loot_drop_evidence_v1"),
        ("reports/game_mvp_ready_validation.json", "game_mvp_ready_validation_v1"),
    ]


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def _canonical_sha256_of_paths(*, paths: List[Path]) -> str:
    """Deterministic sha256 over the bytes of a sorted list of files."""
    h = hashlib.sha256()
    for p in paths:
        h.update(p.name.encode("utf-8"))
        h.update(b"\n")
        h.update(p.read_bytes())
        h.update(b"\n")
    return h.hexdigest()


def _inputs_hash_v1(*, work_root: Path) -> str:
    """Compute a deterministic inputs_hash for reports.

    Minimal contract: hash of all truth/*.json currently present under work_root.
    If none exist, sha256 of empty stream is used.
    """

    truth_dir = work_root / "truth"
    if not truth_dir.exists() or not truth_dir.is_dir():
        return hashlib.sha256(b"").hexdigest()
    # Determinism rule: exclude outputs produced by this tool itself.
    # Otherwise the second run would hash the previous scoreboard.json and change inputs_hash.
    # NOTE: determinism_mines_scan enforces "glob" is immediately wrapped by "sorted".
    paths = [
        p
        for p in sorted(truth_dir.glob("*.json"), key=lambda p: p.name)
        if p.name not in ("scoreboard.json",)
    ]
    return _canonical_sha256_of_paths(paths=paths)


def _ensure_report_meta_v2(
    *,
    work_root: Path,
    rel_path: str,
    expected_schema: str,
    generated_by: str,
    schema_version: int,
    inputs_hash: str,
) -> None:
    """Ensure a report contains required freshness fields and canonical bytes."""

    p = work_root / rel_path
    obj = _read_json(p)
    if not isinstance(obj, dict):
        obj = {"schema": str(expected_schema), "ok": False, "reason": "invalid_json"}

    # Required freshness fields (V2).
    obj["generated_by"] = str(generated_by)
    obj["schema_version"] = int(schema_version)
    obj["inputs_hash"] = str(inputs_hash)

    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(obj), encoding="utf-8")


def _write_collectors_run_status_v1(*, work_root: Path, report_paths: List[str]) -> Path:
    """Write .aurion/status/last_collectors_run.json with sha256 per report."""

    items: List[Dict[str, str]] = []
    for rel in sorted(report_paths):
        p = work_root / rel
        if p.exists() and p.is_file():
            items.append({"path": str(rel), "sha256": _sha256_bytes(p.read_bytes())})
        else:
            items.append({"path": str(rel), "sha256": ""})

    run_id = _sha256_bytes(canonical_dumps(items).encode("utf-8"))
    payload = {
        "schema": "last_collectors_run_v1",
        "run_id": str(run_id),
        "reports": items,
    }

    status_dir = work_root / ".aurion" / "status"
    status_dir.mkdir(parents=True, exist_ok=True)
    out = status_dir / "last_collectors_run.json"
    out.write_text(canonical_dumps(payload), encoding="utf-8")
    return out


def _write_report_fail(*, work_root: Path, rel_path: str, reason: str, schema: str) -> None:
    out_path = work_root / rel_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema": str(schema), "ok": False, "reason": str(reason)}
    out_path.write_text(canonical_dumps(payload), encoding="utf-8")


def _run_collectors(
    *,
    repo_root: Path,
    work_root: Path,
    seed: int,
    mode: str = "dev",
    pytest_junitxml: Optional[Path] = None,
) -> List[Tuple[str, str]]:
    """Run required collectors.

    Returns list of (report_rel_path, expected_schema).
    """

    reports: List[Tuple[str, str]] = _required_reports_for_mode(mode=str(mode))
    required_paths: Set[str] = {str(rp) for (rp, _schema) in reports}

    reports_dir = work_root / "reports"
    if reports_dir.exists() and reports_dir.is_dir():
        missing = [rel for (rel, _schema) in reports if not (work_root / rel).is_file()]
        if not missing:
            # If a report exists but has an older/newer schema than expected, we MUST
            # re-run collectors so the work_root self-heals across schema bumps.
            schema_mismatch = []
            for (rel, expected_schema) in reports:
                try:
                    obj = json.loads((work_root / rel).read_text(encoding="utf-8"))
                except (OSError, ValueError, TypeError, json.JSONDecodeError):
                    # Treat unreadable/invalid JSON as mismatch so we regenerate.
                    schema_mismatch.append(rel)
                    continue
                found_schema = str(obj.get("schema") or "")
                if found_schema != expected_schema:
                    schema_mismatch.append(rel)
            if not schema_mismatch:
                return reports

    # Collectors are pure/deterministic. Failures are surfaced as ok:false reports.
    from tools.game_funloop_proof import generate_game_funloop_proof
    from tools.game_loop_10min_proof import generate_game_loop_10min_proof
    from tools.player_belief_proof import generate_player_belief_summary
    from tools.game_onboarding_smoke import export_game_onboarding_smoke
    from tools.game_portal_onboarding_export import export_game_portal_onboarding
    from tools.game_mvp_ready_validation_proof import export_game_mvp_ready_validation_proof
    from tools.game_mvp_smoke_proof import export_game_mvp_smoke_proof
    from tools.game_balance_probe_proof import export_game_balance_probe_proof
    from tools.game_world_snapshot_export import export_game_world_snapshot
    from tools.game_artifact_index_export import export_game_artifact_index
    from tools.game_export_bundle_v1 import export_game_export_bundle_v1
    from tools.game_contract_evidence_export import export_game_contract_evidence
    from tools.game_gear_law_proof import export_game_gear_law_proof
    from tools.game_gear_economy_pacing_report import export_game_gear_economy_pacing_report
    from tools.game_gear_drop_tables_proof import write_game_gear_drop_tables_proof
    from tools.game_market_law_proof import write_game_market_law_proof
    from tools.game_hero_economy_invariants import export_game_hero_economy_invariants
    from tools.game_hero_shard_economy_invariants import export_game_hero_shard_economy_invariants
    from tools.game_expeditions_proof import export_game_expeditions_proof
    from tools.building_catalog_proof import export_building_catalog_proof
    from tools.alchemy_recipes_proof import export_alchemy_recipes_proof
    from tools.ui_reasons_proof import export_ui_reasons_proof
    from tools.ui_map_contract_proof import export_ui_map_contract_proof
    from tools.ui_village_contract_proof import export_ui_village_contract_proof
    from tools.village_buildings_catalog_proof import export_village_buildings_catalog_proof
    from tools.dungeon_tile_contract_proof import export_dungeon_tile_contract_proof
    from tools.dungeon_rewards_report_proof import export_dungeon_rewards_report_proof
    from tools.dungeon_rewards_catalog_proof import export_dungeon_rewards_catalog_proof
    from tools.loot_use_contract_proof import export_loot_use_contract_proof
    from tools.research_contract_proof import export_research_contract_proof
    from tools.village_upgrade_contract_proof import export_village_upgrade_contract_proof
    from tools.ops_events_export_proof import export_ops_events_export_proof
    from tools.ops_outbox_proof import export_ops_outbox_proof
    from tools.region_control_report_export import export_region_control_report, RegionControlReportExportError
    from tools.game_loot_drop_evidence import export_game_loot_drop_evidence
    from tools.game_export_endpoint_evidence_export import export_game_export_endpoint_evidence
    from tools.game_export_e2e_proof import export_game_export_e2e_proof
    from tools.nondeterminism_report_export import export_nondeterminism_report
    from tools.pytest_evidence_export import export_pytest_evidence
    from tools.pytest_summary_export import export_pytest_summary
    from tools.pytest_ship_evidence_bootstrap import bootstrap_pytest_ship_evidence
    from tools.pytest_fullrun_junit_import import import_pytest_fullrun_junit
    from tools.studio_receipt_proof import export_studio_receipt_proof
    from tools.studio_mvp_smoke_proof import export_studio_mvp_smoke_proof
    from tools.studio_trust_gate_proof import export_studio_trust_gate_proof
    from tools.studio_catalog_verify import export_studio_catalog_verify
    from tools.studio_commerce_proof import export_studio_commerce_proof
    from tools.studio_full_order_e2e_proof import export_studio_full_order_e2e_proof
    from tools.studio_contract_evidence_export import export_studio_contract_evidence
    from tools.studio_trust_gate_proof import verify_studio_trust_gate_v2

    if "reports/nondeterminism_report.json" in required_paths:
        try:
            export_nondeterminism_report(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/nondeterminism_report.json",
                reason="collector_failed",
                schema="nondeterminism_report_v2",
            )

    if "reports/pytest_evidence.json" in required_paths:
        # Ship bootstrap: ensure a syntactically valid pytest_evidence status exists in a clean work_root.
        try:
            bootstrap_pytest_ship_evidence(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            # Bootstrap must never crash the orchestrator; fall through to exporter which will emit defaults.
            pass

        # Optional: import a real full-run pytest JUnit XML into status evidence.
        # This is a user-provided proof; tooling still never runs pytest.
        if pytest_junitxml is not None:
            junit_path = Path(pytest_junitxml)
            if junit_path.is_file():
                try:
                    # ParseError is thrown by xml.etree.ElementTree on invalid JUnit files.
                    import xml.etree.ElementTree as _ET

                    import_pytest_fullrun_junit(work_root=work_root, junit_path=junit_path)
                except (_ET.ParseError, OSError, ValueError, TypeError, RuntimeError):
                    # Never crash orchestrator because of a bad user-provided junit file.
                    # The exporter will fall back to the existing (possibly bootstrapped) status file.
                    pass

        try:
            export_pytest_evidence(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/pytest_evidence.json",
                reason="collector_failed",
                schema="pytest_evidence_v2",
            )

    if "reports/pytest_summary.json" in required_paths:
        try:
            export_pytest_summary(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/pytest_summary.json",
                reason="collector_failed",
                schema="pytest_summary_v1",
            )


    if "reports/studio_receipt_proof.json" in required_paths:
        try:
            export_studio_receipt_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/studio_receipt_proof.json",
                reason="collector_failed",
                schema="studio_receipt_proof_v1",
            )

    if "reports/studio_mvp_smoke.json" in required_paths:
        # v225: bootstrap Studio in a clean work_root so verify does not start in collector_failed.
        # Only run when the deliverable dir is missing.
        try:
            v_pre = verify_studio_trust_gate_v2(work_root=work_root)
            if str(v_pre.get("reason") or "") == "missing_deliverable_dir":
                export_studio_mvp_smoke_proof(repo_root=repo_root, work_root=work_root, seed=int(seed))
            else:
                # Still emit the report for visibility (should be deterministic and cheap).
                export_studio_mvp_smoke_proof(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/studio_mvp_smoke.json",
                reason="collector_failed",
                schema="studio_mvp_smoke_v1",
            )

    if "reports/studio_trust_gate_proof.json" in required_paths:
        try:
            export_studio_trust_gate_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/studio_trust_gate_proof.json",
                reason="collector_failed",
                schema="studio_trust_gate_proof_v2",
            )

    if "reports/studio_catalog_verify.json" in required_paths:
        try:
            export_studio_catalog_verify(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/studio_catalog_verify.json",
                reason="collector_failed",
                schema="studio_catalog_verify_v1",
            )

    if "reports/game_onboarding_smoke.json" in required_paths:
        try:
            export_game_onboarding_smoke(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_onboarding_smoke.json",
                reason="collector_failed",
                schema="game_onboarding_smoke_v1",
            )

    if "reports/game_portal_onboarding.json" in required_paths:
        try:
            export_game_portal_onboarding(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_portal_onboarding.json",
                reason="collector_failed",
                schema="game_portal_onboarding_v1",
            )

    if "reports/game_mvp_smoke_proof.json" in required_paths:
        try:
            export_game_mvp_smoke_proof(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_mvp_smoke_proof.json",
                reason="collector_failed",
                schema="game_mvp_smoke_proof_v1",
            )

    if "reports/game_balance_probe.json" in required_paths:
        try:
            export_game_balance_probe_proof(repo_root=repo_root, work_root=work_root, battles=100)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_balance_probe.json",
                reason="collector_failed",
                schema="game_balance_probe_v1",
            )


    if "reports/balance_contract.json" in required_paths:
        try:
            from tools.game_balance_contract_proof import export_balance_contract_proof

            export_balance_contract_proof(repo_root=repo_root, work_root=work_root, battles=100)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/balance_contract.json",
                reason="collector_failed",
                schema="balance_contract_v1",
            )


    if "reports/game_world_snapshot.json" in required_paths:
        try:
            export_game_world_snapshot(repo_root=repo_root, work_root=work_root, seed=int(seed), ticks=5)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_world_snapshot.json",
                reason="collector_failed",
                schema="game_world_snapshot_report_v1",
            )

    if "reports/game_artifact_index.json" in required_paths:
        try:
            export_game_artifact_index(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_artifact_index.json",
                reason="collector_failed",
                schema="game_artifact_index_v1",
            )

    if "reports/game_export_bundle.json" in required_paths:
        try:
            export_game_export_bundle_v1(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_export_bundle.json",
                reason="collector_failed",
                schema="game_export_bundle_v1",
            )

    if "reports/game_mvp_ready_validation.json" in required_paths:
        try:
            export_game_mvp_ready_validation_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_mvp_ready_validation.json",
                reason="collector_failed",
                schema="game_mvp_ready_validation_v1",
            )

    if "reports/game_contract_evidence.json" in required_paths:
        try:
            export_game_contract_evidence(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_contract_evidence.json",
                reason="collector_failed",
                schema="game_contract_evidence_v1",
            )

    if "reports/game_gear_law_proof.json" in required_paths:
        try:
            export_game_gear_law_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_gear_law_proof.json",
                reason="collector_failed",
                schema="game_gear_law_proof_v1",
            )

    if "reports/game_gear_economy_pacing_report.json" in required_paths:
        try:
            export_game_gear_economy_pacing_report(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_gear_economy_pacing_report.json",
                reason="collector_failed",
                schema="game_gear_economy_pacing_report_v1",
            )

    if "reports/game_gear_drop_tables_proof.json" in required_paths:
        try:
            write_game_gear_drop_tables_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_gear_drop_tables_proof.json",
                reason="collector_failed",
                schema="game_gear_drop_tables_proof_v1",
            )


    if "reports/game_market_law_proof.json" in required_paths:
        try:
            write_game_market_law_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_market_law_proof.json",
                reason="collector_failed",
                schema="game_market_law_proof_v1",
            )
    if "reports/game_hero_economy_invariants.json" in required_paths:
        try:
            export_game_hero_economy_invariants(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_hero_economy_invariants.json",
                reason="collector_failed",
                schema="game_hero_economy_invariants_v1",
            )

    if "reports/game_hero_shard_economy_invariants.json" in required_paths:
        try:
            export_game_hero_shard_economy_invariants(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_hero_shard_economy_invariants.json",
                reason="collector_failed",
                schema="game_hero_shard_economy_invariants_v1",
            )

    if "reports/ui_reasons_proof.json" in required_paths:
        try:
            export_ui_reasons_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/ui_reasons_proof.json",
                reason="collector_failed",
                schema="ui_reasons_proof_v1",
            )

    if "reports/ui_map_contract_proof.json" in required_paths:
        try:
            export_ui_map_contract_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/ui_map_contract_proof.json",
                reason="collector_failed",
                schema="ui_map_contract_proof_v1",
            )

    if "reports/ui_village_contract_proof.json" in required_paths:
        try:
            export_ui_village_contract_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/ui_village_contract_proof.json",
                reason="collector_failed",
                schema="ui_village_contract_proof_v1",
            )
    

    if "reports/village_buildings_catalog_proof.json" in required_paths:
        try:
            export_village_buildings_catalog_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/village_buildings_catalog_proof.json",
                reason="collector_failed",
                schema="village_buildings_catalog_proof_v1",
            )


    if "reports/dungeon_tile_contract_proof.json" in required_paths:
        try:
            export_dungeon_tile_contract_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/dungeon_tile_contract_proof.json",
                reason="collector_failed",
                schema="dungeon_tile_contract_proof_v1",
            )

    if "reports/dungeon_rewards_report_proof.json" in required_paths:
        try:
            export_dungeon_rewards_report_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/dungeon_rewards_report_proof.json",
                reason="collector_failed",
                schema="dungeon_rewards_report_proof_v1",
            )

    if "reports/dungeon_rewards_catalog_proof.json" in required_paths:
        try:
            export_dungeon_rewards_catalog_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/dungeon_rewards_catalog_proof.json",
                reason="collector_failed",
                schema="dungeon_rewards_catalog_proof_v1",
            )

    if "reports/loot_use_contract_proof.json" in required_paths:
        try:
            export_loot_use_contract_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/loot_use_contract_proof.json",
                reason="collector_failed",
                schema="loot_use_contract_proof_v1",
            )

    if "reports/research_contract_proof.json" in required_paths:
        try:
            export_research_contract_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/research_contract_proof.json",
                reason="collector_failed",
                schema="research_contract_proof_v1",
            )

    if "reports/village_upgrade_contract_proof.json" in required_paths:
        try:
            export_village_upgrade_contract_proof(work_root=work_root, repo_root=repo_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/village_upgrade_contract_proof.json",
                reason="collector_failed",
                schema="village_upgrade_contract_proof_v1",
            )

    if "reports/ops_events_export_proof.json" in required_paths:
        try:
            export_ops_events_export_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/ops_events_export_proof.json",
                reason="collector_failed",
                schema="ops_events_export_proof_v1",
            )


    if "reports/ops_outbox_proof.json" in required_paths:
        try:
            export_ops_outbox_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/ops_outbox_proof.json",
                reason="collector_failed",
                schema="ops_outbox_proof_v1",
            )

    if "reports/region_control_v1.json" in required_paths:
        try:
            export_region_control_report(work_root=work_root, region_size=10)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError, RegionControlReportExportError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/region_control_v1.json",
                reason="collector_failed",
                schema="region_control_v1",
            )

    if "reports/game_expeditions_proof.json" in required_paths:
        try:
            export_game_expeditions_proof(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_expeditions_proof.json",
                reason="collector_failed",
                schema="game_expeditions_proof_v1",
            )

    if "reports/building_catalog_proof.json" in required_paths:
        try:
            export_building_catalog_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/building_catalog_proof.json",
                reason="collector_failed",
                schema="building_catalog_proof_v1",
            )

    if "reports/alchemy_recipes_proof.json" in required_paths:
        try:
            export_alchemy_recipes_proof(work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/alchemy_recipes_proof.json",
                reason="collector_failed",
                schema="alchemy_recipes_proof_v1",
            )

    if "reports/game_loot_drop_evidence.json" in required_paths:
        try:
            export_game_loot_drop_evidence(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_loot_drop_evidence.json",
                reason="collector_failed",
                schema="game_loot_drop_evidence_v1",
            )

    if "reports/game_export_endpoint_evidence.json" in required_paths:
        try:
            export_game_export_endpoint_evidence(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_export_endpoint_evidence.json",
                reason="collector_failed",
                schema="game_export_endpoint_evidence_v2",
            )

    if "reports/game_export_e2e_proof.json" in required_paths:
        try:
            export_game_export_e2e_proof(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_export_e2e_proof.json",
                reason="collector_failed",
                schema="game_export_e2e_proof_v1",
            )

    if "reports/game_funloop_proof.json" in required_paths:
        try:
            generate_game_funloop_proof(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_funloop_proof.json",
                reason="collector_failed",
                schema="game_funloop_proof_v1",
            )

    if "reports/game_loop_10min_proof.json" in required_paths:
        try:
            generate_game_loop_10min_proof(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/game_loop_10min_proof.json",
                reason="collector_failed",
                schema="game_loop_10min_proof_v1",
            )

    if "reports/player_belief_summary.json" in required_paths:
        try:
            generate_player_belief_summary(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/player_belief_summary.json",
                reason="collector_failed",
                schema="player_belief_summary_v1",
            )

    if "reports/studio_commerce_proof.json" in required_paths:
        try:
            export_studio_commerce_proof(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/studio_commerce_proof.json",
                reason="collector_failed",
                schema="studio_commerce_proof_v1",
            )


    if "reports/studio_full_order_e2e_proof.json" in required_paths:
        try:
            export_studio_full_order_e2e_proof(repo_root=repo_root, work_root=work_root, seed=int(seed))
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/studio_full_order_e2e_proof.json",
                reason="collector_failed",
                schema="studio_full_order_e2e_proof_v1",
            )

    if "reports/studio_contract_evidence.json" in required_paths:
        try:
            export_studio_contract_evidence(repo_root=repo_root, work_root=work_root)
        except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
            _write_report_fail(
                work_root=work_root,
                rel_path="reports/studio_contract_evidence.json",
                reason="collector_failed",
                schema="studio_contract_evidence_v1",
            )

    # V2: enforce required freshness fields on each report and write collectors-run status.
    inputs_hash = _inputs_hash_v1(work_root=work_root)
    generators = {
        "reports/nondeterminism_report.json": "tools/nondeterminism_report_export.py",
        "reports/pytest_evidence.json": "tools/pytest_evidence_export.py",
        "reports/studio_receipt_proof.json": "tools/studio_receipt_proof.py",
        "reports/studio_mvp_smoke.json": "tools/studio_mvp_smoke_proof.py",
        "reports/studio_trust_gate_proof.json": "tools/studio_trust_gate_proof.py",
        "reports/studio_catalog_verify.json": "tools/studio_catalog_verify.py",
        "reports/game_onboarding_smoke.json": "tools/game_onboarding_smoke.py",
        "reports/game_portal_onboarding.json": "tools/game_portal_onboarding_export.py",
        "reports/game_mvp_ready_validation.json": "tools/game_mvp_ready_validation_proof.py",
        "reports/game_mvp_smoke_proof.json": "tools/game_mvp_smoke_proof.py",
        "reports/game_balance_probe.json": "tools/game_balance_probe_proof.py",
        "reports/balance_contract.json": "tools/game_balance_contract_proof.py",
        "reports/game_world_snapshot.json": "tools/game_world_snapshot_export.py",
        "reports/game_artifact_index.json": "tools/game_artifact_index_export.py",
        "reports/game_export_bundle.json": "tools/game_export_bundle_v1.py",
        "reports/game_contract_evidence.json": "tools/game_contract_evidence_export.py",
        "reports/game_gear_law_proof.json": "tools/game_gear_law_proof.py",
        "reports/game_gear_economy_pacing_report.json": "tools/game_gear_economy_pacing_report.py",
        "reports/game_gear_drop_tables_proof.json": "tools/game_gear_drop_tables_proof.py",
        "reports/game_market_law_proof.json": "tools/game_market_law_proof.py",
        "reports/game_hero_economy_invariants.json": "tools/game_hero_economy_invariants.py",
        "reports/game_loot_drop_evidence.json": "tools/game_loot_drop_evidence.py",
        "reports/game_export_endpoint_evidence.json": "tools/game_export_endpoint_evidence_export.py",
        "reports/game_export_e2e_proof.json": "tools/game_export_e2e_proof.py",
        "reports/game_funloop_proof.json": "tools/game_funloop_proof.py",
        "reports/game_loop_10min_proof.json": "tools/game_loop_10min_proof.py",
        "reports/player_belief_summary.json": "tools/player_belief_proof.py",
        "reports/studio_commerce_proof.json": "tools/studio_commerce_proof.py",
        "reports/studio_full_order_e2e_proof.json": "tools/studio_full_order_e2e_proof.py",
        "reports/studio_contract_evidence.json": "tools/studio_contract_evidence_export.py",
    }
    for rel_path, schema in reports:
        _ensure_report_meta_v2(
            work_root=work_root,
            rel_path=str(rel_path),
            expected_schema=str(schema),
            generated_by=str(generators.get(str(rel_path), "tools/unknown")),
            schema_version=1,
            inputs_hash=str(inputs_hash),
        )

    _write_collectors_run_status_v1(work_root=work_root, report_paths=[rp for rp, _ in reports])

    return reports


def _compute_computed_from(*, work_root: Path) -> List[Dict[str, str]]:
    reports_dir = work_root / "reports"
    items: List[Dict[str, str]] = []
    if not reports_dir.exists() or not reports_dir.is_dir():
        return items

    for p in sorted(reports_dir.glob("*.json")):
        try:
            rel = str(p.relative_to(work_root)).replace("\\", "/")
        except ValueError:
            rel = p.name
        data = p.read_bytes()
        items.append({"path": rel, "sha256": _sha256_bytes(data)})
    return items


def _validate_required_reports(
    *,
    work_root: Path,
    required: List[Tuple[str, str]],
) -> Tuple[bool, List[Dict[str, Any]]]:
    """Return (all_ok, issues).

    Issues are deterministic dicts suitable to embed into the scoreboard.
    """

    all_ok = True
    issues: List[Dict[str, Any]] = []

    # Freshness proof: reports must match hashes recorded in last_collectors_run.json.
    status_p = work_root / ".aurion" / "status" / "last_collectors_run.json"
    status_obj = _read_json(status_p) if status_p.exists() else None
    status_map: Dict[str, str] = {}
    if isinstance(status_obj, dict) and isinstance(status_obj.get("reports"), list):
        for it in status_obj.get("reports"):
            if isinstance(it, dict) and isinstance(it.get("path"), str):
                sh = it.get("sha256")
                if isinstance(sh, str):
                    status_map[str(it.get("path"))] = str(sh)

    if len(status_map) == 0:
        all_ok = False
        issues.append({"path": "...", "schema": "last_collectors_run_v1", "status": "missing_collectors_run_status"})

    expected_generated_by: Dict[str, str] = {
        "reports/game_export_endpoint_evidence.json": "tools/game_export_endpoint_evidence_export.py",
    }

    for rel_path, schema in required:
        p = work_root / rel_path
        if not p.exists() or not p.is_file():
            all_ok = False
            issues.append({"path": rel_path, "schema": schema, "status": "missing"})
            continue

        obj = _read_json(p)
        if not isinstance(obj, dict):
            all_ok = False
            issues.append({"path": rel_path, "schema": schema, "status": "invalid_json"})
            continue

        if obj.get("schema") != schema:
            all_ok = False
            issues.append(
                {
                    "path": rel_path,
                    "schema": schema,
                    "status": "schema_mismatch",
                    "found_schema": obj.get("schema"),
                }
            )
            continue

        # V2 required freshness fields.
        if not isinstance(obj.get("generated_by"), str) or not str(obj.get("generated_by") or ""):
            all_ok = False
            issues.append({"path": rel_path, "schema": schema, "status": "missing_generated_by"})
            continue
        expected_gb = expected_generated_by.get(rel_path)
        if isinstance(expected_gb, str) and expected_gb and str(obj.get("generated_by") or "") != expected_gb:
            all_ok = False
            issues.append(
                {
                    "path": rel_path,
                    "schema": schema,
                    "status": "generated_by_mismatch",
                    "found_generated_by": obj.get("generated_by"),
                }
            )
            continue
        if not isinstance(obj.get("schema_version"), int):
            all_ok = False
            issues.append({"path": rel_path, "schema": schema, "status": "missing_schema_version"})
            continue
        ih = obj.get("inputs_hash")
        if not isinstance(ih, str) or len(ih) != 64:
            all_ok = False
            issues.append({"path": rel_path, "schema": schema, "status": "missing_inputs_hash"})
            continue

        # Freshness proof: report bytes must match last_collectors_run.json.
        expected_hash = status_map.get(rel_path)
        if not isinstance(expected_hash, str) or not expected_hash:
            all_ok = False
            issues.append({"path": rel_path, "schema": schema, "status": "missing_status_hash"})
            continue
        actual_hash = _sha256_bytes(p.read_bytes())
        if str(actual_hash) != str(expected_hash):
            all_ok = False
            issues.append({"path": rel_path, "schema": schema, "status": "hash_mismatch"})
            continue

        # Note: reports may expose an "ok" field; objectives should interpret it.
        # Required-report validation is about presence + schema + freshness only.

    return all_ok, issues


def main() -> int:
    args = _parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    queue_root = work_root

    mode = str(args.mode)
    junit_s = str(getattr(args, "pytest_junitxml", "") or "").strip()
    junit_path: Optional[Path] = None
    if junit_s:
        junit_path = Path(junit_s)
    required = _run_collectors(
        repo_root=repo_root,
        work_root=work_root,
        seed=int(args.seed),
        mode=mode,
        pytest_junitxml=junit_path,
    )
    computed_from = _compute_computed_from(work_root=work_root)
    required_ok, issues = _validate_required_reports(work_root=work_root, required=required)

    from aurion.ops.progress_proof_v1 import attach_objectives_v1, write_truth_scoreboard_v1
    from aurion.ops.scoreboard_v1 import compute_scoreboard

    scoreboard: Dict[str, Any] = compute_scoreboard(repo_root=repo_root, work_root=work_root, queue_root=queue_root)
    scoreboard["schema"] = "scoreboard_v1_2"
    scoreboard["mode"] = mode
    scoreboard["computed_from"] = computed_from
    scoreboard["reports_required_ok"] = bool(required_ok)
    scoreboard["reports_required_issues"] = issues

    scoreboard = attach_objectives_v1(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        test_results=None,
        scoreboard=scoreboard,
    )

    # Add small deterministic explanations for failing objectives (best-effort).
    scoreboard["objective_reasons"] = _compute_objective_reasons_v1(
        objectives=dict(scoreboard.get("objectives") or {}),
        reports_required_issues=list(scoreboard.get("reports_required_issues") or []),
    )

    # Ship mode: enforce a smaller, explicit objective set for exit code.
    ship_required_objectives = sorted(_ship_required_objectives_v1()) if mode == "ship" else []
    scoreboard["ship_required_objectives"] = ship_required_objectives

    ship_objectives_ok = True
    if mode == "ship":
        obj = scoreboard.get("objectives")
        if not isinstance(obj, dict):
            ship_objectives_ok = False
        else:
            for name in ship_required_objectives:
                if obj.get(name) is not True:
                    ship_objectives_ok = False
                    break
    scoreboard["ship_required_objectives_ok"] = bool(ship_objectives_ok) if mode == "ship" else None

    write_truth_scoreboard_v1(workdir=work_root, scoreboard=scoreboard)
    print(canonical_dumps(scoreboard))

    # Exit code policy (tooling contract):
    # - Objective status must be represented in the emitted JSON (ship_required_objectives_ok).
    # - The CLI must *not* fail just because objectives are false.
    # - However, missing/invalid *required reports* is a hard failure (cannot trust the scoreboard).
    return 1 if not required_ok else 0


if __name__ == "__main__":
    raise SystemExit(main())
