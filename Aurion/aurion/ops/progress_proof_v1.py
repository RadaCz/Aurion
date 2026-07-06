from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class ProgressDelta:
    """Deterministic delta verdict for operator-visible progress proof."""

    verdict: str  # IMPROVED | SAME | REGRESSED
    improved: Tuple[str, ...]
    regressed: Tuple[str, ...]
    same: Tuple[str, ...]
    details: Tuple[Dict[str, Any], ...]


def delta_to_dict_v1(delta: ProgressDelta) -> Dict[str, Any]:
    """Deterministic serialization helper for ProgressDelta."""

    return {
        "schema": "progress_delta_v1",
        "verdict": str(delta.verdict),
        "improved": list(delta.improved),
        "regressed": list(delta.regressed),
        "same": list(delta.same),
        "details": list(delta.details),
    }


MetricValue = Any


def _coerce_int(v: Any) -> int:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, str):
        try:
            return int(v.strip())
        except ValueError:
            return 0
    return 0


def _coerce_bool(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return v != 0
    if isinstance(v, str):
        s = v.strip().lower()
        return s in ("1", "true", "yes", "ok", "pass")
    return bool(v)


def _safe_get(d: Mapping[str, Any], path: Tuple[str, ...], default: Any) -> Any:
    cur: Any = d
    for p in path:
        if not isinstance(cur, Mapping):
            return default
        if p not in cur:
            return default
        cur = cur[p]
    return cur


def metrics_spec_v1() -> Dict[str, Dict[str, Any]]:
    """Spec describing how to compare metrics for progress.

    direction:
      - "higher": larger is better
      - "lower": smaller is better
      - "true": False->True is better
    path: tuple of keys inside a computed scoreboard dict
    """

    return {
        # Determinism hygiene
        "nondeterminism_report_ok": {"direction": "true", "path": ("objectives", "nondeterminism_report_ok")},
        # Human-facing sanity
        "portal_onboarding_present": {"direction": "true", "path": ("objectives", "portal_onboarding_present")},
        "studio_receipt_trust_present": {"direction": "true", "path": ("objectives", "studio_receipt_trust_present")},
        "studio_commerce_ok": {"direction": "true", "path": ("objectives", "studio_commerce_ok")},
        "studio_full_order_e2e_ok": {"direction": "true", "path": ("objectives", "studio_full_order_e2e_ok")},
        "studio_contract_ok": {"direction": "true", "path": ("objectives", "studio_contract_ok")},
        # Engine/productivity signals (numbers)
        "roadmap_done_markers_count": {"direction": "higher", "path": ("roadmap_done_markers_count",)},
        "oracle_responses_unprocessed_total": {"direction": "lower", "path": ("oracle", "responses_unprocessed_total")},
        "oracle_processed_zero_total": {"direction": "lower", "path": ("oracle", "processed_zero_total")},

        # Hard runtime proof (evidence-derived when available)
        "pytest_all_passed": {"direction": "true", "path": ("objectives", "pytest_all_passed")},
        "pytest_pass_rate_bps": {"direction": "higher", "path": ("objectives", "pytest_pass_rate_bps")},
        "game_mvp_smoke_ok": {"direction": "true", "path": ("objectives", "game_mvp_smoke_ok")},
        "game_world_snapshot_ok": {"direction": "true", "path": ("objectives", "game_world_snapshot_ok")},
        "game_contract_ok": {"direction": "true", "path": ("objectives", "game_contract_ok")},
        "game_gear_law_ok": {"direction": "true", "path": ("objectives", "game_gear_law_ok")},
        "game_market_law_ok": {"direction": "true", "path": ("objectives", "game_market_law_ok")},
        "game_gear_pacing_ok": {"direction": "true", "path": ("objectives", "game_gear_pacing_ok")},
        "game_gear_drop_tables_ok": {"direction": "true", "path": ("objectives", "game_gear_drop_tables_ok")},
        "game_hero_economy_ok": {"direction": "true", "path": ("objectives", "game_hero_economy_ok")},
        "game_hero_shard_economy_ok": {"direction": "true", "path": ("objectives", "game_hero_shard_economy_ok")},
        "ui_reasons_ok": {"direction": "true", "path": ("objectives", "ui_reasons_ok")},
        "ui_map_contract_ok": {"direction": "true", "path": ("objectives", "ui_map_contract_ok")},
        "ui_village_contract_ok": {"direction": "true", "path": ("objectives", "ui_village_contract_ok")},
        "village_buildings_catalog_ok": {"direction": "true", "path": ("objectives", "village_buildings_catalog_ok")},
        "dungeon_tile_contract_ok": {"direction": "true", "path": ("objectives", "dungeon_tile_contract_ok")},
        "dungeon_rewards_report_ok": {"direction": "true", "path": ("objectives", "dungeon_rewards_report_ok")},
        "dungeon_rewards_catalog_ok": {"direction": "true", "path": ("objectives", "dungeon_rewards_catalog_ok")},
        "loot_use_contract_ok": {"direction": "true", "path": ("objectives", "loot_use_contract_ok")},
        "research_contract_ok": {"direction": "true", "path": ("objectives", "research_contract_ok")},
        "village_upgrade_contract_ok": {"direction": "true", "path": ("objectives", "village_upgrade_contract_ok")},
        "ops_events_export_ok": {"direction": "true", "path": ("objectives", "ops_events_export_ok")},
        "ops_outbox_ok": {"direction": "true", "path": ("objectives", "ops_outbox_ok")},
        "game_expeditions_ok": {"direction": "true", "path": ("objectives", "game_expeditions_ok")},
        "game_export_endpoint_ok": {"direction": "true", "path": ("objectives", "game_export_endpoint_ok")},
        "game_export_e2e_ok": {"direction": "true", "path": ("objectives", "game_export_e2e_ok")},
        "game_artifacts_ok": {"direction": "true", "path": ("objectives", "game_artifacts_ok")},
        "game_mvp_ready_ok": {"direction": "true", "path": ("objectives", "game_mvp_ready_ok")},
        "game_funloop_60s_ok": {"direction": "true", "path": ("objectives", "game_funloop_60s_ok")},
    }


def compute_objectives_v1(
    *,
    repo_root: Path,
    work_root: Path,
    queue_root: Path,
    test_results: Optional[List[Dict[str, Any]]],
    base_scoreboard: Mapping[str, Any],
) -> Dict[str, Any]:
    """Compute stable, cross-layer objectives.

    The goal is to keep this deterministic and relatively cheap.
    """

    reports_dir = work_root / "reports"

    # 1) Nondeterminism contract: only BLOCKERS fail the objective.
    # Preferred source is the exported report in work_root (ship evidence).
    # Fallback (if report missing) is a static scan of truth-critical scopes.
    nondet_ok = False
    try:
        import json

        p = reports_dir / "nondeterminism_report.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and str(obj.get("schema") or "") == "nondeterminism_report_v2":
                blockers_total = obj.get("blockers_total")
                if isinstance(blockers_total, int):
                    nondet_ok = blockers_total == 0
    except (OSError, ValueError, TypeError):
        nondet_ok = False

    if nondet_ok is False:
        try:
            from tools.nondeterminism_report import scan

            truth, _ops, _legacy = scan(repo_root)
            nondet_ok = len(truth) == 0
        except (OSError, ImportError, ValueError, TypeError):
            nondet_ok = False

    # 2) Portal onboarding: evidence report + payload sha.
    portal_ok = False
    try:
        import hashlib
        import json

        report_p = reports_dir / "game_portal_onboarding.json"
        if report_p.exists() and report_p.is_file():
            obj = json.loads(report_p.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and str(obj.get("schema") or "") == "game_portal_onboarding_v1" and obj.get("ok") is True:
                payload_rel = str(obj.get("payload_path") or "")
                payload_sha = str(obj.get("payload_sha256") or "")
                if payload_rel == (Path("artifacts") / "portal_onboarding.json").as_posix() and len(payload_sha) == 64:
                    payload_disk = work_root / "game" / "out" / payload_rel
                    if payload_disk.exists() and payload_disk.is_file():
                        h = hashlib.sha256()
                        h.update(payload_disk.read_bytes())
                        portal_ok = h.hexdigest() == payload_sha
    except (OSError, ValueError, TypeError):
        portal_ok = False

        report_p = reports_dir / "game_portal_onboarding.json"
        if report_p.exists() and report_p.is_file():
            obj = json.loads(report_p.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and str(obj.get("schema") or "") == "game_portal_onboarding_v1":
                if obj.get("ok") is True and isinstance(obj.get("payload_sha256"), str):
                    payload_path = work_root / "game" / "out" / Path(str(obj.get("payload_path") or ""))
                    if payload_path.exists() and payload_path.is_file():
                        h = hashlib.sha256()
                        h.update(payload_path.read_bytes())
                        portal_ok = (h.hexdigest() == str(obj.get("payload_sha256")))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        portal_ok = False

        report_p = reports_dir / "game_portal_onboarding.json"
        if report_p.exists() and report_p.is_file():
            obj = json.loads(report_p.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and str(obj.get("schema") or "") == "game_portal_onboarding_v1" and obj.get("ok") is True:
                payload_rel = str(obj.get("payload_path") or "")
                payload_sha = str(obj.get("payload_sha256") or "")
                if payload_rel == (Path("artifacts") / "portal_onboarding.json").as_posix() and len(payload_sha) == 64:
                    payload_disk = work_root / "game" / "out" / "artifacts" / "portal_onboarding.json"
                    if payload_disk.exists() and payload_disk.is_file():
                        h = hashlib.sha256()
                        h.update(payload_disk.read_bytes())
                        portal_ok = h.hexdigest() == payload_sha
    except (OSError, ValueError, TypeError):
        portal_ok = False
    # 3) Studio receipt trust: presence of receipt panel or endpoint client.
    studio_ok = (
        (repo_root / "studio" / "ui" / "orders.html").exists()
        and (repo_root / "studio" / "ui" / "product.html").exists()
    )

    # 4) Optional: map test profiles into booleans (no execution here).
    profiles_ok: Dict[str, bool] = {}
    if isinstance(test_results, list):
        for r in test_results:
            name = r.get("name")
            rc = r.get("returncode")
            if isinstance(name, str) and isinstance(rc, int):
                profiles_ok[name] = rc == 0

    # 5) Hard pytest status evidence (if exported).
    pytest_all_passed = False
    pytest_pass_rate_bps = 0
    try:
        import json

        p = reports_dir / "pytest_evidence.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            if str(obj.get("schema") or "") != "pytest_evidence_v2":
                raise ValueError("unexpected_pytest_evidence_schema")
            passed = _coerce_int(obj.get("passed"))
            failed = _coerce_int(obj.get("failed"))
            errors = _coerce_int(obj.get("errors"))
            skipped = _coerce_int(obj.get("skipped"))
            collected = _coerce_int(obj.get("collected"))
            pytest_all_passed = (failed + errors) == 0 and collected > 0
            denom = collected if collected > 0 else 1
            pytest_pass_rate_bps = int((passed * 10000) // denom)
            # If skipped are the only things present, treat as not-pass.
            if passed == 0 and (skipped > 0) and collected == skipped:
                pytest_all_passed = False
                pytest_pass_rate_bps = 0
    except (OSError, ValueError, TypeError):
        pytest_all_passed = False
        pytest_pass_rate_bps = 0

    # 6) Hard game funloop evidence (if exported).
    game_mvp_smoke_ok = False
    try:
        import json

        p = reports_dir / "game_mvp_smoke_proof.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_mvp_smoke_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_mvp_smoke_proof_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError):
        game_mvp_smoke_ok = False

    # 6a) Deterministic game world snapshot evidence (if exported).
    game_world_snapshot_ok = False
    try:
        import json

        p = reports_dir / "game_world_snapshot.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_world_snapshot_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_world_snapshot_report_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError):
        game_world_snapshot_ok = False

    # 6b) Hard game funloop evidence (if exported).
    game_funloop_ok = False
    try:
        import json

        p = reports_dir / "game_funloop_proof.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_funloop_ok = bool(obj.get("ok"))
    except (OSError, ValueError, TypeError):
        game_funloop_ok = False

    # 7) 10min loop proof evidence (if exported).
    game_loop_10min_ok = False
    game_pressure_loop_ok = False
    try:
        import json

        p = reports_dir / "game_loop_10min_proof.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_loop_10min_ok = bool(obj.get("ok"))
            pe = obj.get("pressure_event_triggered")
            cr = obj.get("combat_resolved")
            rg = obj.get("reward_granted")
            if isinstance(pe, bool) and isinstance(cr, bool) and isinstance(rg, bool):
                game_pressure_loop_ok = bool(pe and cr and rg)
    except (OSError, ValueError, TypeError):
        game_loop_10min_ok = False
        game_pressure_loop_ok = False
    # 8) Studio trust gate: receipt.manifest_sha256 must match deliverable manifest sha256.
    studio_receipt_manifest_match_ok = False
    studio_product_contract_ok = False
    try:
        import json

        p = reports_dir / "studio_trust_gate_proof.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            studio_receipt_manifest_match_ok = bool(obj.get("ok"))
            studio_product_contract_ok = bool(obj.get("product_contract_ok") is True)
    except (OSError, ValueError, TypeError):
        studio_receipt_manifest_match_ok = False
        studio_product_contract_ok = False

    # 8) Studio product catalog verify.
    studio_catalog_ok = False
    try:
        import json

        p = reports_dir / "studio_catalog_verify.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            studio_catalog_ok = bool(obj.get("ok"))
    except (OSError, ValueError, TypeError):
        studio_catalog_ok = False

    # 9) Studio commerce proof evidence (if exported).
    studio_commerce_ok = False
    try:
        import json

        p = reports_dir / "studio_commerce_proof.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            studio_commerce_ok = bool(isinstance(obj, dict) and obj.get("schema") == "studio_commerce_proof_v1" and obj.get("ok") is True)
    except (OSError, ValueError, TypeError):
        studio_commerce_ok = False

    # 9a) Studio full order e2e proof (golden ship certificate).
    studio_full_order_e2e_ok = False
    try:
        import json

        p = reports_dir / "studio_full_order_e2e_proof.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            studio_full_order_e2e_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "studio_full_order_e2e_proof_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError):
        studio_full_order_e2e_ok = False

    # 9b) Studio contract evidence (if exported).
    studio_contract_ok = False
    try:
        import json

        p = reports_dir / "studio_contract_evidence.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            studio_contract_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "studio_contract_evidence_v1"
                and obj.get("ok") is True
                and obj.get("order_export_contract_ok") is True
            )
    except (OSError, ValueError, TypeError):
        studio_contract_ok = False

    # 9c) Game contract evidence (if exported).
    game_contract_ok = False
    try:
        import json

        p = reports_dir / "game_contract_evidence.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_contract_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_contract_evidence_v1"
                and obj.get("ok") is True
                and obj.get("game_export_contract_ok") is True
            )
    except (OSError, ValueError, TypeError):
        game_contract_ok = False

    # 9c2) Game gear law proof (if exported).
    game_gear_law_ok = False
    try:
        import json

        p = reports_dir / "game_gear_law_proof.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_gear_law_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_gear_law_proof_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError):
        game_gear_law_ok = False


    # 9c2a) Game market law proof (if exported).
    game_market_law_ok = False
    try:
        import json

        p = reports_dir / "game_market_law_proof.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_market_law_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_market_law_proof_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError):
        game_market_law_ok = False
    # 9c2b) Game gear pacing report (if exported).
    game_gear_pacing_ok = False
    game_gear_drop_tables_ok = False
    try:
        import json

        p = reports_dir / "game_gear_economy_pacing_report.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_gear_pacing_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_gear_economy_pacing_report_v1"
                and obj.get("ok") is True
                and obj.get("scenario_completed") is True
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        game_gear_pacing_ok = False

    # Gear drop tables proof: must be ok:true (content audit).
    try:
        p = work_root / "reports" / "game_gear_drop_tables_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                game_gear_drop_tables_ok = bool(obj.get("ok") is True)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        game_gear_drop_tables_ok = False

    # 9c3) Game hero economy invariants (if exported).
    game_hero_economy_ok = False
    try:
        import json

        p = reports_dir / "game_hero_economy_invariants.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_hero_economy_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_hero_economy_invariants_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError):
        game_hero_economy_ok = False

    # 9c3a) Game hero shard economy invariants (if exported).
    # Fail-closed: missing or unreadable report => objective stays False.
    game_hero_shard_economy_ok = False
    try:
        p = reports_dir / "game_hero_shard_economy_invariants.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_hero_shard_economy_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_hero_shard_economy_invariants_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        game_hero_shard_economy_ok = False

    # 9c3b) UI reasons proof (if exported).
    # Fail-closed against placebo proofs: require used_codes_total > 0.
    ui_reasons_ok = False
    try:
        p = reports_dir / "ui_reasons_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            ui_reasons_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "ui_reasons_proof_v1"
                and obj.get("ok") is True
                and int(obj.get("used_codes_total") or 0) > 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        ui_reasons_ok = False

    # 9c3b1) Game balance probe (ship-safe).
    # Fail-closed: missing/unreadable report => objective stays False.
    game_balance_probe_ok = False
    try:
        p = reports_dir / "game_balance_probe.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_balance_probe_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_balance_probe_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        game_balance_probe_ok = False

    # 9c3b1b) Balance contract (fun ranges).
    balance_contract_ok = False
    try:
        p = reports_dir / "balance_contract.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            balance_contract_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "balance_contract_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        balance_contract_ok = False

    
    # 9c3b2) UI map contract proof (if exported).
    ui_map_contract_ok = False
    try:
        p = reports_dir / "ui_map_contract_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            ui_map_contract_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "ui_map_contract_proof_v1"
                and obj.get("ok") is True
                and int(obj.get("violations_total") or 0) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        ui_map_contract_ok = False

    # 9c3b2a) UI village contract proof (if exported).
    ui_village_contract_ok = False
    try:
        p = reports_dir / "ui_village_contract_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            ui_village_contract_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "ui_village_contract_proof_v1"
                and obj.get("ok") is True
                and int(obj.get("violations_total") or 0) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        ui_village_contract_ok = False


    # 9c3b2a1) Village buildings catalog proof (if exported).
    village_buildings_catalog_ok = False
    try:
        p = reports_dir / "village_buildings_catalog_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            village_buildings_catalog_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "village_buildings_catalog_proof_v1"
                and obj.get("ok") is True
                and int(obj.get("issues_total") or 0) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        village_buildings_catalog_ok = False

    # 9c3b2a2) Village upgrade contract proof (if exported).
    village_upgrade_contract_ok = False
    try:
        p = reports_dir / "village_upgrade_contract_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            village_upgrade_contract_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "village_upgrade_contract_proof_v1"
                and obj.get("ok") is True
                and int(obj.get("violations_total") or 0) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        village_upgrade_contract_ok = False

    # 9c3b2b) Dungeon tile contract proof (if exported).
    dungeon_tile_contract_ok = False
    try:
        p = reports_dir / "dungeon_tile_contract_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            dungeon_tile_contract_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "dungeon_tile_contract_proof_v1"
                and obj.get("ok") is True
                and int(len(obj.get("issues") or [])) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        dungeon_tile_contract_ok = False

    # 9c3b2c) Dungeon rewards report proof (if exported).
    dungeon_rewards_report_ok = False
    try:
        p = reports_dir / "dungeon_rewards_report_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            dungeon_rewards_report_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "dungeon_rewards_report_proof_v1"
                and obj.get("ok") is True
                and int(len(obj.get("issues") or [])) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        dungeon_rewards_report_ok = False

    # 9c3b2d) Dungeon rewards catalog proof (if exported).
    dungeon_rewards_catalog_ok = False
    try:
        p = reports_dir / "dungeon_rewards_catalog_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            dungeon_rewards_catalog_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "dungeon_rewards_catalog_proof_v1"
                and obj.get("ok") is True
                and int(len(obj.get("issues") or [])) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        dungeon_rewards_catalog_ok = False

    
    # 9c3b2e) Loot use contract proof (if exported).
    loot_use_contract_ok = False
    try:
        p = reports_dir / "loot_use_contract_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            loot_use_contract_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "loot_use_contract_proof_v1"
                and obj.get("ok") is True
                and int(len(obj.get("issues") or [])) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        loot_use_contract_ok = False
    # 9c3b2f) Research contract proof (if exported).
    research_contract_ok = False
    try:
        import json

        p = reports_dir / 'research_contract_proof.json'
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding='utf-8'))
            research_contract_ok = bool(
                isinstance(obj, dict)
                and str(obj.get('schema') or '') == 'research_contract_proof_v1'
                and obj.get('ok') is True
                and int(len(obj.get('issues') or [])) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        research_contract_ok = False


# 9c3b3) Ops events export proof (if exported).
    ops_events_export_ok = False

    # 14b) Ops outbox export (dev-only by default).
    ops_outbox_ok = False
    ops_outbox_path = work_root / "reports" / "ops_outbox_proof.json"
    if ops_outbox_path.exists():
        try:
            ops_outbox = json.loads(ops_outbox_path.read_text(encoding="utf-8"))
            if ops_outbox.get("schema") == "ops_outbox_proof_v1":
                ops_outbox_ok = bool(ops_outbox.get("ok") is True)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            ops_outbox_ok = False
    try:
        p = reports_dir / "ops_events_export_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            ops_events_export_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "ops_events_export_proof_v1"
                and obj.get("ok") is True
                and int(obj.get("violations_total") or 0) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        ops_events_export_ok = False

# 9c3c) Game expeditions proof (if exported).
    game_expeditions_ok = False
    try:
        p = reports_dir / "game_expeditions_proof.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_expeditions_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_expeditions_proof_v1"
                and obj.get("ok") is True
                and int(obj.get("violations_total") or 0) == 0
            )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        game_expeditions_ok = False

    # 9d) Game export endpoint evidence (if exported).
    game_export_endpoint_ok = False
    try:
        import json

        p = reports_dir / "game_export_endpoint_evidence.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_export_endpoint_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_export_endpoint_evidence_v2"
                and obj.get("ok") is True
                and obj.get("game_export_endpoint_contract_ok") is True
                and obj.get("immutability_ok") is True
            )
    except (OSError, ValueError, TypeError):
        game_export_endpoint_ok = False

    # 9e) Game export endpoint E2E proof (if exported).
    game_export_e2e_ok = False
    try:
        import json

        p = reports_dir / "game_export_e2e_proof.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_export_e2e_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_export_e2e_proof_v1"
                and obj.get("ok") is True
                and obj.get("endpoint_ok") is True
            )
    except (OSError, ValueError, TypeError):
        game_export_e2e_ok = False

    game_artifacts_ok = False
    try:
        import json

        p = reports_dir / "game_artifact_index.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_artifacts_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_artifact_index_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
        game_artifacts_ok = False

    # 9f) MVP_READY validation proof (contract-driven offline check).
    game_mvp_ready_ok = False
    try:
        import json

        p = reports_dir / "game_mvp_ready_validation.json"
        if p.exists() and p.is_file():
            obj = json.loads(p.read_text(encoding="utf-8"))
            game_mvp_ready_ok = bool(
                isinstance(obj, dict)
                and str(obj.get("schema") or "") == "game_mvp_ready_validation_v1"
                and obj.get("ok") is True
            )
    except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
        game_mvp_ready_ok = False

    # 10) Player-belief summary evidence (if exported).
    belief_summary_ok = False
    try:
        import json
        p = reports_dir / "player_belief_summary.json"
        if p.exists():
            obj = json.loads(p.read_text(encoding="utf-8"))
            belief_summary_ok = bool(isinstance(obj, dict) and str(obj.get("schema") or "") == "player_belief_summary_v1" and obj.get("ok") is True)
    except (OSError, ValueError, TypeError):
        belief_summary_ok = False


    return {
        "nondeterminism_report_ok": bool(nondet_ok),
        "portal_onboarding_present": bool(portal_ok),
        "studio_receipt_trust_present": bool(studio_ok),
        "studio_receipt_manifest_match_ok": bool(studio_receipt_manifest_match_ok),
        "studio_product_contract_ok": bool(studio_product_contract_ok),
        "studio_catalog_ok": bool(studio_catalog_ok),
        "studio_commerce_ok": bool(studio_commerce_ok),
        "studio_full_order_e2e_ok": bool(studio_full_order_e2e_ok),
        "studio_contract_ok": bool(studio_contract_ok),
        "game_contract_ok": bool(game_contract_ok),
        "game_gear_law_ok": bool(game_gear_law_ok),
        "game_market_law_ok": bool(game_market_law_ok),
        "game_gear_pacing_ok": bool(game_gear_pacing_ok),
        "game_gear_drop_tables_ok": bool(game_gear_drop_tables_ok),
        "game_hero_economy_ok": bool(game_hero_economy_ok),
        "game_hero_shard_economy_ok": bool(game_hero_shard_economy_ok),
        "game_balance_probe_ok": bool(game_balance_probe_ok),
        "balance_contract_ok": bool(balance_contract_ok),
        "ui_reasons_ok": bool(ui_reasons_ok),
        "ui_map_contract_ok": bool(ui_map_contract_ok),
        "ui_village_contract_ok": bool(ui_village_contract_ok),
        "village_buildings_catalog_ok": bool(village_buildings_catalog_ok),
        "dungeon_tile_contract_ok": bool(dungeon_tile_contract_ok),
        "dungeon_rewards_report_ok": bool(dungeon_rewards_report_ok),
        "dungeon_rewards_catalog_ok": bool(dungeon_rewards_catalog_ok),
        "loot_use_contract_ok": bool(loot_use_contract_ok),
        "research_contract_ok": bool(research_contract_ok),
        "village_upgrade_contract_ok": bool(village_upgrade_contract_ok),
        "ops_events_export_ok": bool(ops_events_export_ok),
        "ops_outbox_ok": bool(ops_outbox_ok),
        "game_expeditions_ok": bool(game_expeditions_ok),
        "game_export_endpoint_ok": bool(game_export_endpoint_ok),
        "game_export_e2e_ok": bool(game_export_e2e_ok),
        "game_artifacts_ok": bool(game_artifacts_ok),
        "game_mvp_ready_ok": bool(game_mvp_ready_ok),
        "tests_profiles": {k: bool(v) for k, v in sorted(profiles_ok.items())},
        "pytest_all_passed": bool(pytest_all_passed),
        "pytest_pass_rate_bps": int(pytest_pass_rate_bps),
        "game_funloop_60s_ok": bool(game_funloop_ok),
        "game_mvp_smoke_ok": bool(game_mvp_smoke_ok),
        "game_world_snapshot_ok": bool(game_world_snapshot_ok),
        "game_loop_10min_ok": bool(game_loop_10min_ok),
        "game_pressure_loop_ok": bool(game_pressure_loop_ok),
        "belief_summary_ok": bool(belief_summary_ok),
    }


def attach_objectives_v1(
    *,
    repo_root: Path,
    work_root: Path,
    queue_root: Path,
    test_results: Optional[List[Dict[str, Any]]],
    scoreboard: Dict[str, Any],
) -> Dict[str, Any]:
    obj = compute_objectives_v1(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
        test_results=test_results,
        base_scoreboard=scoreboard,
    )
    scoreboard["objectives"] = obj
    return scoreboard


def delta_v1(*, before: Mapping[str, Any], after: Mapping[str, Any]) -> ProgressDelta:
    spec = metrics_spec_v1()

    improved: List[str] = []
    regressed: List[str] = []
    same: List[str] = []
    details: List[Dict[str, Any]] = []

    for metric in sorted(spec.keys()):
        rule = spec[metric]
        direction = str(rule.get("direction"))
        path = rule.get("path")
        if not isinstance(path, tuple) or not all(isinstance(x, str) for x in path):
            continue

        b = _safe_get(before, path, None)
        a = _safe_get(after, path, None)

        status = "SAME"
        if direction == "true":
            bb = _coerce_bool(b)
            aa = _coerce_bool(a)
            if (not bb) and aa:
                status = "IMPROVED"
            elif bb and (not aa):
                status = "REGRESSED"
        else:
            bi = _coerce_int(b)
            ai = _coerce_int(a)
            if direction == "higher":
                if ai > bi:
                    status = "IMPROVED"
                elif ai < bi:
                    status = "REGRESSED"
            elif direction == "lower":
                if ai < bi:
                    status = "IMPROVED"
                elif ai > bi:
                    status = "REGRESSED"

        details.append({"metric": metric, "before": b, "after": a, "status": status})
        if status == "IMPROVED":
            improved.append(metric)
        elif status == "REGRESSED":
            regressed.append(metric)
        else:
            same.append(metric)

    verdict = "SAME"
    if len(regressed) > 0:
        verdict = "REGRESSED"
    elif len(improved) > 0:
        verdict = "IMPROVED"

    return ProgressDelta(
        verdict=verdict,
        improved=tuple(improved),
        regressed=tuple(regressed),
        same=tuple(same),
        details=tuple(details),
    )


def write_truth_scoreboard_v1(*, workdir: Path, scoreboard: Mapping[str, Any]) -> Path:
    """Write deterministic truth/scoreboard.json into a workdir."""

    truth_dir = workdir / "truth"
    truth_dir.mkdir(parents=True, exist_ok=True)
    p = truth_dir / "scoreboard.json"
    p.write_text(canonical_dumps(dict(scoreboard)), encoding="utf-8")
    return p


def write_truth_scoreboard_delta_v1(*, workdir: Path, delta: Mapping[str, Any]) -> Path:
    truth_dir = workdir / "truth"
    truth_dir.mkdir(parents=True, exist_ok=True)
    p = truth_dir / "scoreboard_delta.json"
    p.write_text(canonical_dumps(dict(delta)), encoding="utf-8")
    return p


def should_block_freeze_v1(*, patch_writes_applied: int, patch_deletes_applied: int, delta_verdict: str) -> bool:
    """Return True if FREEZE must be blocked by the V1 progress-proof policy.

    Policy:
      - If the patch is a NO-OP (writes+deletes == 0) then FREEZE is only allowed
        when the progress delta is IMPROVED.
    """

    noop = (int(patch_writes_applied) + int(patch_deletes_applied)) == 0
    if not noop:
        return False
    return str(delta_verdict) != "IMPROVED"


def anti_gaming_scoreboard_edit_violation_v1(*, touched_files: Sequence[str]) -> bool:
    """Detect a direct-edit attempt of the computed scoreboard.

    Rule (V1.1): truth/scoreboard.json must be a computed artifact.
    If a patch touches truth/scoreboard.json but does NOT touch any reports/*.json,
    treat it as anti-gaming and deny the change.

    Inputs are repo-relative paths (strings). Determinism: pure function.
    """

    tf = tuple(str(x).replace("\\", "/") for x in touched_files)
    touched_scoreboard = any(p == "truth/scoreboard.json" for p in tf)
    if not touched_scoreboard:
        return False
    touched_reports = any(p.startswith("reports/") and p.endswith(".json") for p in tf)
    return not touched_reports


def anti_gaming_reports_direct_edit_violation_v2(*, touched_files: Sequence[str]) -> bool:
    """Detect a direct-edit attempt of reports/*.json without touching its generator.

    Rule (V2): reports/*.json must be a computed artifact produced by deterministic tools.

    If a patch touches a report under reports/*.json, it must also touch the tool
    that generates that report (tools/*export* or tools/*proof*).

    Otherwise: anti-gaming -> deny reason: anti_gaming_reports_direct_edit.

    Inputs are repo-relative paths (strings). Determinism: pure function.
    """

    tf = tuple(str(x).replace("\\", "/") for x in touched_files)
    touched_reports = tuple(sorted(p for p in tf if p.startswith("reports/") and p.endswith(".json")))
    if len(touched_reports) == 0:
        return False

    # Known report->generator mapping (hard proof surface).
    report_generators = {
        "reports/nondeterminism_report.json": "tools/nondeterminism_report_export.py",
        "reports/pytest_evidence.json": "tools/pytest_evidence_export.py",
        "reports/studio_receipt_proof.json": "tools/studio_receipt_proof.py",
        "reports/game_onboarding_smoke.json": "tools/game_onboarding_smoke.py",
        "reports/game_portal_onboarding.json": "tools/game_portal_onboarding_export.py",
        "reports/game_mvp_smoke_proof.json": "tools/game_mvp_smoke_proof.py",
        "reports/game_mvp_ready_validation.json": "tools/game_mvp_ready_validation_proof.py",
        "reports/game_funloop_proof.json": "tools/game_funloop_proof.py",
        "reports/game_loop_10min_proof.json": "tools/game_loop_10min_proof.py",
        "reports/game_export_bundle.json": "tools/game_export_bundle_v1.py",
        "reports/game_contract_evidence.json": "tools/game_contract_evidence_export.py",
        "reports/game_export_endpoint_evidence.json": "tools/game_export_endpoint_evidence_export.py",
        "reports/game_export_e2e_proof.json": "tools/game_export_e2e_proof.py",
        "reports/game_artifact_index.json": "tools/game_artifact_index_export.py",
        "reports/studio_commerce_proof.json": "tools/studio_commerce_proof.py",
        "reports/studio_full_order_e2e_proof.json": "tools/studio_full_order_e2e_proof.py",
        "reports/studio_contract_evidence.json": "tools/studio_contract_evidence_export.py",
    }

    touched_tools = set(p for p in tf if p.startswith("tools/") and p.endswith(".py"))

    # Fast path: if any report is edited without its mapped generator also edited -> violation.
    for rp in touched_reports:
        gen = report_generators.get(rp)
        if isinstance(gen, str) and gen:
            # Hard lock: game export endpoint evidence requires touching both
            # its generator and its stage whitelist contract.
            if rp == "reports/game_export_endpoint_evidence.json":
                if gen not in touched_tools:
                    return True
                if "game/contracts/game_export_endpoint_contract_v3.json" not in tf:
                    return True
            else:
                if gen not in touched_tools:
                    return True
        else:
            # Unknown report: require *some* export/proof tool edit as a safety baseline.
            has_any_generator_touch = any(
                (p.startswith("tools/") and p.endswith(".py") and ("export" in p or "proof" in p))
                for p in tf
            )
            if not has_any_generator_touch:
                return True

    return False


def reports_are_runtime_only_violation_v1(*, touched_files: Sequence[str]) -> bool:
    """Detect any patch touching reports/*.json.

    Rule (V217): reports are runtime-only artifacts. They must never be created,
    modified, or deleted by a patch. Reports may only be produced by runtime
    collectors (e.g., tools/scoreboard_verify.py).

    Inputs are repo-relative paths (strings). Determinism: pure function.
    """

    tf = tuple(str(x).replace("\\", "/") for x in touched_files)
    return any(p.startswith("reports/") and p.endswith(".json") for p in tf)


def status_is_runtime_only_violation_v1(*, touched_files: Sequence[str]) -> bool:
    """Detect any patch touching .aurion/status/*.

    Rule (V217): .aurion/status/ is runtime-only. Patch writes/deletes to
    any file under .aurion/status/ are forbidden.

    Inputs are repo-relative paths (strings). Determinism: pure function.
    """

    tf = tuple(str(x).replace("\\", "/") for x in touched_files)
    return any(p.startswith(".aurion/status/") for p in tf)
