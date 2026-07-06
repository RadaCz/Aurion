"""aurion.tools.backlog_loop_cli

Deterministic backlog runner built on top of the Factory bridge.

Goal
----
Provide a small but *real* autopilot loop:

    backlog/*.json (WorkItem)
        -> Contract(JSON)
        -> aurion_core verdict
        -> move WorkItem to done/ or failed/
        -> append-only audit (no timestamps, no uuid)

Design constraints
------------------
* Deterministic selection: process backlog items by (priority DESC, filename ASC).
* No nondeterministic primitives inside truth scope (no uuid, no datetime.now, no random).
* No automatic imports from legacy code.
* Safe filesystem operations: all directory listings are sorted.

CLI
---
    python -m aurion.tools.backlog_loop_cli <backlog_dir> <work_root> [--max N]

Directory layout
----------------
backlog_dir/
  backlog/*.json
  done/
  failed/

work_root/
  runs/<contract_id>/
  .aurion/backlog_audit.jsonl
  .aurion/backlog_state.json

WorkItem extensions (optional)
-----------------------------
priority: int
    Higher priority runs first (ties broken by filename).

retries_max: int
    On FAIL/UNKNOWN verdict, keep the WorkItem in backlog until attempts > retries_max.
    Attempts are tracked in work_root/.aurion/backlog_state.json.
"""

from __future__ import annotations

import json
import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Sequence


def _enforce_progress_proof_v1(
    *,
    verdict: str,
    success_criteria: Sequence[str],
    patch_result: Any,
    delta: Any,
    touched_files: Sequence[str] = (),
) -> Tuple[str, Optional[str]]:
    """Apply Progress Proof V1 policy to a candidate verdict.

    This helper is intentionally tiny so tests can verify the wiring
    (imports/kwargs) without re-running the full backlog runner.
    """

    if str(verdict) != "FREEZE":
        return str(verdict), None
    if delta is None:
        return str(verdict), None

    # Local import keeps this helper independent from module import order.
    from aurion.ops.progress_proof_v1 import (
        anti_gaming_scoreboard_edit_violation_v1,
        reports_are_runtime_only_violation_v1,
        status_is_runtime_only_violation_v1,
        should_block_freeze_v1,
    )

    criteria = list(success_criteria)
    has_no_regressions_req = "scoreboard_no_regressions" in criteria
    has_improved_req = "scoreboard_improved" in criteria

    regressed = bool(getattr(delta, "regressed", ()))
    improved = bool(getattr(delta, "improved", ()))

    # (V213 HOTFIX) Anti-gaming must be the first enforcement decision.
    # Direct edits of truth/scoreboard.json without touching reports/* must never
    # be classified as a mere "not_improved".
    if anti_gaming_scoreboard_edit_violation_v1(touched_files=tuple(str(x) for x in touched_files)):
        return "NO_PROGRESS", "anti_gaming_scoreboard_direct_edit"

    # (V217) Runtime-only artifacts must never be patched.
    if reports_are_runtime_only_violation_v1(touched_files=tuple(str(x) for x in touched_files)):
        return "NO_PROGRESS", "reports_are_runtime_only"
    if status_is_runtime_only_violation_v1(touched_files=tuple(str(x) for x in touched_files)):
        return "NO_PROGRESS", "status_is_runtime_only"

    if has_no_regressions_req and regressed:
        return "REGRESSED", "regressed"
    if has_improved_req and (not improved):
        return "NO_PROGRESS", "not_improved"

    if patch_result is not None:
        if should_block_freeze_v1(
            patch_writes_applied=int(getattr(patch_result, "writes_applied", 0) or 0),
            patch_deletes_applied=int(getattr(patch_result, "deletes_applied", 0) or 0),
            delta_verdict=str(getattr(delta, "verdict", "")),
        ):
            return "NO_PROGRESS", "noop_without_improved"

    return str(verdict), None

from aurion.tools.factory_autopilot_cli import (
    _canonical_json_bytes,
    _sha256_hex,
    build_contract_from_work_item,
    write_generated_contract,
)

from aurion.tools.gold_freeze_snapshot import write_gold_bundle, read_gold_latest
from aurion.tools.test_profile_runner import run_profiles
from aurion.tools.work_root_resolver import resolve_work_root


def _collect_artifact_evidence(work_root: Path, success_criteria: List[str]) -> List[Dict[str, Any]]:
    """Collect artifact evidence with hash info (TASK A, ROI FIX 2: hash-based naming)."""
    import hashlib
    
    evidence_list = []
    artifact_hashes_dir = work_root / ".aurion" / "artifact_hashes"
    
    for criterion in success_criteria:
        if isinstance(criterion, str) and criterion.startswith("artifact_written:"):
            relpath = criterion.split(":", 1)[1]
            # ROI FIX 2: Use SHA256 hash of relpath for filename
            relpath_hash = hashlib.sha256(relpath.encode("utf-8")).hexdigest()[:16]
            hash_info_path = artifact_hashes_dir / (relpath_hash + ".json")
            if hash_info_path.exists():
                try:
                    hash_info = json.loads(hash_info_path.read_text(encoding="utf-8"))
                    # Verify artifact matches (safety check)
                    if hash_info.get("artifact") == relpath:
                        evidence_list.append({
                            "criterion": criterion,
                            "artifact": hash_info.get("artifact"),
                            "hash_before": hash_info.get("hash_before"),
                            "hash_after": hash_info.get("hash_after"),
                        })
                    else:
                        evidence_list.append({"criterion": criterion})
                except (OSError, json.JSONDecodeError):
                    evidence_list.append({"criterion": criterion})
            else:
                evidence_list.append({"criterion": criterion})
        else:
            evidence_list.append({"criterion": criterion})
    
    return evidence_list

def _write_roadmap_done_marker(
    work_root: Path,
    item_id: str,
    cycle_completed: Optional[int],
    run_id: str,
    evidence: List[str],
    work_item: Optional[Dict[str, Any]] = None,
) -> None:
    """Write SSOT done marker for roadmap item (deterministic, TASK A: with hash evidence).
    
    Creates work_root/.aurion/status/done/<item_id>.json with:
    - id: item_id
    - cycle_completed: cycle number (if available)
    - run_id: contract/run identifier
    - evidence: list of success_criteria with hash info for artifact_written:
    """
    done_marker_dir = work_root / ".aurion" / "status" / "done"
    done_marker_dir.mkdir(parents=True, exist_ok=True)
    done_marker_path = done_marker_dir / f"{item_id}.json"
    
    # TASK A: Collect artifact evidence with hash info
    evidence_list = _collect_artifact_evidence(work_root, evidence)
    
    marker = {
        "id": item_id,
        "run_id": run_id,
        "evidence": evidence_list,
    }
    if cycle_completed is not None:
        marker["cycle_completed"] = cycle_completed
    
    # Deterministic JSON write
    done_marker_path.write_text(
        json.dumps(marker, sort_keys=True, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )



def _write_roadmap_failed_marker(
    work_root: Path,
    item_id: str,
    cycle_failed: Optional[int],
    verdict: str,
    work_item_hash: str,
    gate_errors: Optional[List[str]] = None,
    policy_errors: Optional[List[str]] = None,
    test_failures: Optional[List[str]] = None,
) -> None:
    """Write SSOT failed marker for roadmap item (deterministic).

    Creates work_root/.aurion/status/failed/<item_id>.json.
    Fields are strictly deterministic (sorted lists, no timestamps).
    """
    failed_marker_dir = work_root / ".aurion" / "status" / "failed"
    failed_marker_dir.mkdir(parents=True, exist_ok=True)
    failed_marker_path = failed_marker_dir / f"{item_id}.json"

    marker: Dict[str, Any] = {
        "id": str(item_id),
        "verdict": str(verdict),
        "cycle_failed": cycle_failed,
        "work_item_hash": str(work_item_hash),
    }
    if gate_errors:
        marker["gate_errors"] = sorted(list(set(str(x) for x in gate_errors)))
    if policy_errors:
        marker["policy_errors"] = sorted(list(set(str(x) for x in policy_errors)))
    if test_failures:
        marker["test_failures"] = sorted(list(set(str(x) for x in test_failures)))

    failed_marker_path.write_text(
        json.dumps(marker, sort_keys=True, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

def _sha256_file_bytes(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()

def _load_gold_bundle_hashes(bundle_path: Path) -> Dict[str, str]:
    obj = _read_json_obj(bundle_path)
    files = obj.get("files", [])
    out: Dict[str, str] = {}
    if isinstance(files, list):
        for it in files:
            if not isinstance(it, dict):
                continue
            p = it.get("path")
            sha = it.get("sha256")
            if isinstance(p, str) and isinstance(sha, str):
                out[p] = sha
    return out

def _baseline_diff_for_touched_files(*, repo_root: Path, touched_files: Sequence[str] = (), baseline_hashes: Dict[str, str]) -> Dict[str, Any]:
    changed: List[str] = []
    same: List[str] = []
    missing: List[str] = []
    for rel in sorted(set(str(x) for x in touched_files)):
        if rel not in baseline_hashes:
            missing.append(rel)
            continue
        abs_path = (repo_root / Path(rel)).resolve()
        if not abs_path.exists():
            changed.append(rel)
            continue
        sha = _sha256_file_bytes(abs_path)
        if sha == baseline_hashes[rel]:
            same.append(rel)
        else:
            changed.append(rel)
    return {"changed_vs_baseline": changed, "same_as_baseline": same, "missing_in_baseline": missing}



@dataclass(frozen=True)
class BacklogPaths:
    backlog: Path
    done: Path
    failed: Path
    no_progress: Path


@dataclass(frozen=True)
class RunFilters:
    require_tags: Tuple[str, ...]
    risk_max_rank: Optional[int]
    smoke_only: bool


def _normalize_tag(tag: str) -> str:
    t = tag.strip()
    if not t:
        raise ValueError("tag must be non-empty")
    return t


def _work_item_tags(work_item: Dict[str, Any]) -> List[str]:
    v = work_item.get("tags")
    if v is None:
        return []
    return _as_str_list(v, field_name="tags", allow_empty=True)


def _work_item_risk_rank(work_item: Dict[str, Any]) -> int:
    v = work_item.get("risk_level")
    if v is None:
        return 1  # default = MEDIUM
    if not isinstance(v, str) or not v.strip():
        raise ValueError("risk_level must be non-empty string")
    return _risk_rank(v)


def _work_item_smoke(work_item: Dict[str, Any]) -> bool:
    v = work_item.get("smoke")
    if v is None:
        return False
    if isinstance(v, bool):
        return bool(v)
    raise ValueError("smoke must be bool")


def _passes_filters(work_item: Dict[str, Any], flt: RunFilters) -> bool:
    # Tags: require all tags.
    if flt.require_tags:
        tags = _work_item_tags(work_item)
        tagset = set(tags)
        for req in flt.require_tags:
            if req not in tagset:
                return False

    # Risk: allow only <= risk_max.
    if flt.risk_max_rank is not None:
        r = _work_item_risk_rank(work_item)
        if r > flt.risk_max_rank:
            return False

    # Smoke-only.
    if flt.smoke_only and (not _work_item_smoke(work_item)):
        return False

    return True


def _read_json_obj(path: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError("work_item must be a JSON object")
    return obj


def _ensure_backlog_dirs(backlog_dir: Path) -> BacklogPaths:
    backlog = backlog_dir / "backlog"
    done = backlog_dir / "done"
    failed = backlog_dir / "failed"
    no_progress = backlog_dir / "no_progress"
    backlog.mkdir(parents=True, exist_ok=True)
    done.mkdir(parents=True, exist_ok=True)
    failed.mkdir(parents=True, exist_ok=True)
    no_progress.mkdir(parents=True, exist_ok=True)
    return BacklogPaths(backlog=backlog, done=done, failed=failed, no_progress=no_progress)


def _seed_sample_backlog(*, bp: BacklogPaths, seed_n: int) -> None:
    """Create deterministic sample work items in backlog directory."""
    if seed_n == 0:
        return
    for i in range(1, seed_n + 1):
        item = {
            # Bootstrap sample: must be solvable by editing only aurion_core/.
            # Target: create a deterministic marker file inside workdir during core run.
            "goal": f"BOOTSTRAP_WORK_ITEM_{i:03d}: make aurion_core create ok.json in workdir",
            "scope": ["aurion_core/"],
            "priority": 0,
            "risk_level": "LOW",
            "smoke": True,
            "retries_max": 5,
            "constraints": {"no_nondeterminism": True, "bootstrap_ok_file": "ok.json"},
            "success_criteria": ["file_exists:ok.json"],
            "tags": ["core", "bootstrap", "sample"],
        }
        path = bp.backlog / f"sample_{i:03d}.json"
        # Deterministic, canonical params for ops output.
        path.write_text(json.dumps(item, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")



def _list_backlog_items(backlog_path: Path) -> List[Path]:
    items = [p for p in backlog_path.iterdir() if p.is_file() and p.name.lower().endswith(".json")]
    items.sort(key=lambda p: p.name)
    return items


def _work_item_priority(work_item: Dict[str, Any]) -> int:
    v = work_item.get("priority")
    if v is None:
        return 0
    if isinstance(v, int) and not isinstance(v, bool):
        return int(v)
    raise ValueError("work_item.priority must be int")


def _work_item_retries_max(work_item: Dict[str, Any]) -> int:
    v = work_item.get("retries_max")
    if v is None:
        return 0
    if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
        return int(v)
    raise ValueError("work_item.retries_max must be int >= 0")


def _as_str_list(value: Any, *, field_name: str, allow_empty: bool) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list) and all(isinstance(x, str) for x in value):
        out = list(value)
        if (not allow_empty) and (len(out) == 0):
            raise ValueError(f"{field_name} must be non-empty list[str]")
        return out
    raise ValueError(f"{field_name} must be list[str]")


def _risk_rank(level: str) -> int:
    # Lower rank = lower risk.
    v = level.strip().upper()
    if v == "LOW":
        return 0
    if v == "MEDIUM" or v == "MED":  # PART 1.2: Compatibility for legacy MED
        return 1
    if v == "HIGH":
        return 2
    raise ValueError("risk_level must be one of: LOW, MEDIUM, HIGH")


def _gate_work_item(work_item: Dict[str, Any]) -> List[str]:
    """Return list of validation errors (empty = OK).

    This is a backlog-level gate. It must be deterministic and must NOT try to infer.
    """
    errs: List[str] = []

    goal = work_item.get("goal")
    if not isinstance(goal, str) or not goal.strip():
        errs.append("goal: required non-empty string")

    try:
        _ = _as_str_list(work_item.get("scope"), field_name="scope", allow_empty=False)
    except ValueError as e:
        errs.append(str(e))

    constraints = work_item.get("constraints")
    if (constraints is not None) and (not isinstance(constraints, dict)):
        errs.append("constraints must be object")

    # Optional fields with strict typing.
    try:
        _ = _work_item_priority(work_item)
    except ValueError as e:
        errs.append(str(e))

    try:
        _ = _work_item_retries_max(work_item)
    except ValueError as e:
        errs.append(str(e))

    tags = work_item.get("tags")
    if tags is not None:
        try:
            _ = _as_str_list(tags, field_name="tags", allow_empty=True)
        except ValueError as e:
            errs.append(str(e))

    risk = work_item.get("risk_level")
    if risk is not None:
        if not isinstance(risk, str) or not risk.strip():
            errs.append("risk_level must be non-empty string")
        else:
            try:
                _ = _risk_rank(risk)
            except ValueError as e:
                errs.append(str(e))

    smoke = work_item.get("smoke")
    if (smoke is not None) and (not isinstance(smoke, bool)):
        errs.append("smoke must be bool")

    patch_bundle = work_item.get("patch_bundle")
    if (patch_bundle is not None) and (not isinstance(patch_bundle, dict)):
        errs.append("patch_bundle must be object")
    return errs


def _check_work_item_has_nontrivial_criteria(work_item: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Check if work item has nontrivial success criteria.
    
    Returns (is_nontrivial, error_messages).
    Nontrivial means:
    - success_criteria is non-empty list
    - Each criterion has explicit type (file_exists:, baseline_diff_nonempty, test_suite_pass, file_content_hash_equals)
    - No "always true" criteria (empty dict, etc.)
    """
    sc = work_item.get("success_criteria")
    errors: List[str] = []
    
    # Check if success_criteria exists and is non-empty
    try:
        criteria = _as_str_list(sc, field_name="success_criteria", allow_empty=True)
    except ValueError:
        criteria = []
    
    if not criteria:
        errors.append("criteria_empty: work item has no success_criteria")
        return False, errors
    
    # Check that each criterion has explicit type
    valid_prefixes = (
        "file_exists:",
        "baseline_diff_nonempty",
        "test_suite_pass",
        "scoreboard_improved",
        "scoreboard_no_regressions",
        "file_content_hash_equals:",
    )
    
    has_valid_criterion = False
    for criterion in criteria:
        if not isinstance(criterion, str):
            continue
        criterion = criterion.strip()
        if any(criterion.startswith(prefix) for prefix in valid_prefixes):
            has_valid_criterion = True
            break
    
    if not has_valid_criterion:
        errors.append("criteria_empty: no valid success_criteria type found (must be one of: file_exists:, baseline_diff_nonempty, test_suite_pass, file_content_hash_equals:)")
        return False, errors
    
    return True, []


def _policy_gate_work_item(work_item: Dict[str, Any]) -> List[str]:
    """Return list of policy errors (empty = OK).

    Policy gating is stricter than schema validation. It encodes operational
    safety rules that must hold for a WorkItem to be eligible for execution.

    Rules (deterministic):
      - If risk_level == HIGH: constraints.no_nondeterminism must be True.
      - If smoke == True: success_criteria must include at least one
        "file_exists:<path>" entry (explicit proof anchor).
      - Work item must have nontrivial success_criteria (NO-OP FREEZE forbidden).
    """
    errs: List[str] = []

    risk = work_item.get("risk_level")
    if isinstance(risk, str) and risk.strip().upper() == "HIGH":
        constraints = work_item.get("constraints")
        nn_ok = False
        if isinstance(constraints, dict):
            nn_val = constraints.get("no_nondeterminism")
            if isinstance(nn_val, bool) and nn_val is True:
                nn_ok = True
        if not nn_ok:
            errs.append("policy: HIGH risk requires constraints.no_nondeterminism=true")

    smoke = work_item.get("smoke")
    if isinstance(smoke, bool) and smoke is True:
        sc = work_item.get("success_criteria")
        try:
            criteria = _as_str_list(sc, field_name="success_criteria", allow_empty=True)
        except ValueError:
            criteria = []
        has_anchor = any(isinstance(x, str) and x.startswith("file_exists:") for x in criteria)
        if not has_anchor:
            errs.append("policy: smoke requires success_criteria file_exists:<path>")
    
    # NO-OP FREEZE forbidden: work item must have nontrivial success_criteria
    is_nontrivial, criteria_errors = _check_work_item_has_nontrivial_criteria(work_item)
    if not is_nontrivial:
        errs.extend(criteria_errors)

    return errs


def _sorted_backlog_items_with_priority(items: List[Path]) -> List[Path]:
    enriched: List[Tuple[int, str, Path]] = []
    for p in items:
        wi = _read_json_obj(p)
        pr = _work_item_priority(wi)
        enriched.append((pr, p.name, p))
    # priority DESC, filename ASC
    enriched.sort(key=lambda t: (-t[0], t[1]))
    return [t[2] for t in enriched]


def _select_and_sort_items(items: List[Path], flt: RunFilters) -> List[Path]:
    kept: List[Path] = []
    for p in items:
        wi = _read_json_obj(p)
        gate_errs = _gate_work_item(wi)
        policy_errs = _policy_gate_work_item(wi) if not gate_errs else []
        if gate_errs:
            # Still keep the item in the list; it will be rejected deterministically in _run_one.
            kept.append(p)
            continue
        if policy_errs:
            # Still keep the item; it will be rejected deterministically in _run_one.
            kept.append(p)
            continue
        if _passes_filters(wi, flt):
            kept.append(p)
    return _sorted_backlog_items_with_priority(kept)


def _state_path(work_root: Path) -> Path:
    d = work_root / ".aurion"
    d.mkdir(parents=True, exist_ok=True)
    return d / "backlog_state.json"


def _audit_path(work_root: Path) -> Path:
    d = work_root / ".aurion"
    d.mkdir(parents=True, exist_ok=True)
    return d / "backlog_audit.jsonl"


def _load_state(work_root: Path) -> Dict[str, Any]:
    sp = _state_path(work_root)
    if not sp.exists():
        return {"next_seq": 1, "attempts": {}}
    obj = json.loads(sp.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("backlog_state.json must be an object")
    seq = obj.get("next_seq")
    if not isinstance(seq, int) or isinstance(seq, bool) or seq <= 0:
        raise ValueError("backlog_state.next_seq must be positive int")
    attempts = obj.get("attempts")
    if attempts is None:
        attempts_obj: Dict[str, int] = {}
    elif isinstance(attempts, dict):
        attempts_obj = {}
        for k, v in attempts.items():
            if not isinstance(k, str) or not k:
                raise ValueError("backlog_state.attempts keys must be non-empty strings")
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                raise ValueError("backlog_state.attempts values must be int >= 0")
            attempts_obj[k] = int(v)
    else:
        raise ValueError("backlog_state.attempts must be an object")
    return {"next_seq": int(seq), "attempts": attempts_obj}


def _save_state(work_root: Path, state: Dict[str, Any]) -> None:
    sp = _state_path(work_root)
    sp.write_text(json.dumps(state, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def _append_audit(work_root: Path, event: Dict[str, Any]) -> None:
    ap = _audit_path(work_root)
    line = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with ap.open("a", encoding="utf-8") as f:
        f.write(line)
        f.write("\n")


def _safe_move(src: Path, dst_dir: Path, new_name: str) -> Path:
    dst = dst_dir / new_name
    # Ensure deterministic conflict resolution.
    if dst.exists():
        # Suffix with deterministic hash of src content.
        h = _sha256_hex(src.read_bytes())
        dst = dst_dir / f"{new_name}.{h[:12]}"
    src.rename(dst)
    return dst


def _make_run_workdir(work_root: Path, contract_id: str) -> Path:
    runs = work_root / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    wd = runs / contract_id
    wd.mkdir(parents=True, exist_ok=True)
    return wd


def _run_one(
    item_path: Path,
    bp: BacklogPaths,
    work_root: Path,
    seq: int,
    attempts: Dict[str, int],
) -> Tuple[str, str, Path, str]:
    work_item = _read_json_obj(item_path)
    patch_result = None
    gold = None
    gate_errs = _gate_work_item(work_item)
    policy_errs = _policy_gate_work_item(work_item) if not gate_errs else []
    gold_latest = read_gold_latest(work_root)

    # Bootstrap GOLD baseline (work_root-only) on first patch-bearing run.
    # Without this, oracle-produced candidates (which include patch_bundle) are
    # rejected before execution when gold_latest is missing.
    if (not gate_errs) and (gold_latest is None) and (work_item.get("patch_bundle") is not None):
        from aurion.tools.gold_bootstrap import ensure_bootstrap_gold

        repo_root = Path(__file__).resolve().parents[2]
        scopes_for_bootstrap = _as_str_list(work_item.get("scope"), field_name="scope", allow_empty=False)
        gold_latest = ensure_bootstrap_gold(
            work_root=work_root,
            repo_root=repo_root,
            scopes=tuple(scopes_for_bootstrap),
        )
    baseline_hashes: Dict[str, str] = {}
    if gold_latest is not None and isinstance(gold_latest.get("bundle_path"), str):
        try:
            baseline_hashes = _load_gold_bundle_hashes(work_root / Path(gold_latest["bundle_path"]))
        except FileNotFoundError:
            baseline_hashes = {}

    # Require an existing GOLD baseline for HIGH risk or any patch_bundle run.
    needs_baseline = False
    risk_lv = work_item.get("risk_level")
    if isinstance(risk_lv, str) and risk_lv.strip().upper() == "HIGH":
        needs_baseline = True
    if work_item.get("patch_bundle") is not None:
        needs_baseline = True
    if needs_baseline and gold_latest is None:
        policy_errs = list(policy_errs) + ["policy: requires existing GOLD baseline"]
    retries_max = _work_item_retries_max(work_item)
    current_attempt = int(attempts.get(item_path.name, 0))

    wi_hash = _sha256_hex(_canonical_json_bytes(work_item))

    patch_result = None
    patch_backup = None
    baseline_diff_applied = None
    rollback_result = None

    if gate_errs or policy_errs:
        verdict = "INVALID" if gate_errs else "POLICY_REJECT"
        contract_id = ("invalid_" if gate_errs else "policy_") + wi_hash[:16]
        workdir = _make_run_workdir(work_root, contract_id)

        action = "REJECTED_INVALID" if gate_errs else "REJECTED_POLICY"
        
        # PART 3.1: Write failed marker for roadmap items (SSOT to prevent re-seeding)
        item_id = work_item.get("id") or work_item.get("impulse_id")
        if item_id and "roadmap" in work_item.get("tags", []):
            # Get cycle from supervisor status if available
            cycle_failed = None
            status_path = work_root / ".aurion" / "status" / "stack_status.json"
            if status_path.exists():
                try:
                    status = json.loads(status_path.read_text(encoding="utf-8"))
                    cycle_failed = status.get("cycle")
                except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
                    cycle_failed = None

            _write_roadmap_failed_marker(
                work_root=work_root,
                item_id=str(item_id),
                cycle_failed=cycle_failed,
                verdict=verdict,
                work_item_hash=wi_hash,
                gate_errors=sorted(list(set(gate_errs))) if gate_errs else None,
                policy_errors=sorted(list(set(policy_errs))) if policy_errs else None,
                test_failures=None,
            )

        # For POLICY_REJECT, save envelope with audit reason (FIX 2)
        if verdict == "POLICY_REJECT":
            # Deterministic: sorted policy errors
            policy_errors_sorted = sorted(list(set(policy_errs)))
            envelope = {
                "verdict": "POLICY_REJECT",
                "policy_errors": policy_errors_sorted,
                "work_item": work_item,
            }
            failed_name = f"{seq:06d}_{verdict.lower()}_{item_path.name}"
            failed_path = bp.failed / failed_name
            # Handle conflicts deterministically
            if failed_path.exists():
                h = _sha256_hex(_canonical_json_bytes(envelope))
                failed_path = bp.failed / f"{failed_name}.{h[:12]}"
            failed_path.write_text(
                json.dumps(envelope, sort_keys=True, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            item_path.unlink()  # Remove original from backlog
            moved = failed_path
        else:
            # For INVALID, just move the original file
            moved = _safe_move(
                item_path,
                bp.failed,
                f"{seq:06d}_{verdict.lower()}_{item_path.name}",
            )
        moved_to = str(moved.relative_to(bp.backlog.parent)).replace("\\", "/")

        audit_event: Dict[str, Any] = {
            "seq": seq,
            "work_item_file": item_path.name,
            "priority": _work_item_priority(work_item),
            "attempt": current_attempt,
            "retries_max": retries_max,
            "action": action,
            "moved_to": moved_to,
            "work_item_hash": wi_hash,
            "contract_id": contract_id,
            "contract_hash": None,
            "workdir": str(workdir.relative_to(work_root)).replace("\\", "/"),
            "contract_path": None,
            "verdict": verdict,
        "gold": gold,
        "patch": None if patch_result is None else {
            "writes_applied": patch_result.writes_applied,
            "deletes_applied": patch_result.deletes_applied,
            "touched_files": list(patch_result.touched_files),
            "bundle_hash": patch_result.bundle_hash,
        },
            "gate_errors": list(gate_errs),
            "policy_errors": list(policy_errs),
        }
        _append_audit(work_root, audit_event)
        # Clear attempts for invalid items so retries don't churn.
        if item_path.name in attempts:
            del attempts[item_path.name]
        return verdict, contract_id, workdir, action

    # YES SOURCE OF TRUTH V1: Capture scoreboard snapshot BEFORE processing
    scoreboard_before = None
    scoreboard_before_hash = None
    try:
        from aurion.ops.scoreboard_v1 import compute_scoreboard
        from aurion.ops.progress_proof_v1 import attach_objectives_v1
        import hashlib
        from aurion_core.canonical_json import canonical_dumps
        repo_root = Path(__file__).resolve().parents[2]
        queue_root = bp.backlog.parent
        scoreboard_before = compute_scoreboard(
            repo_root=repo_root,
            work_root=work_root,
            queue_root=queue_root,
        )
        scoreboard_before = attach_objectives_v1(
            repo_root=repo_root,
            work_root=work_root,
            queue_root=queue_root,
            test_results=None,
            scoreboard=scoreboard_before,
        )
        scoreboard_before_json = canonical_dumps(scoreboard_before)
        scoreboard_before_hash = hashlib.sha256(scoreboard_before_json.encode("utf-8")).hexdigest()
    except (OSError, ImportError, ValueError, TypeError, KeyError):
        # Scoreboard computation failed, continue without it
        pass
    
    work_item_for_contract = dict(work_item)
    if gold_latest is not None:
        # Provide baseline reference for auditability; core ignores unknown keys.
        bh = gold_latest.get("bundle_hash")
        if isinstance(bh, str) and bh:
            work_item_for_contract["baseline_ref"] = bh
    contract, _ = build_contract_from_work_item(work_item_for_contract)
    contract_id = str(contract.get("contract_id"))
    workdir = _make_run_workdir(work_root, contract_id)
    contract_path = write_generated_contract(workdir, contract)

    # Optional self-delivery: apply a deterministic patch bundle to the repo before validation.
    patch_bundle = work_item.get("patch_bundle")
    patch_result = None
    patch_backup = None
    baseline_diff_applied = None
    repro_bundle = None
    def _sha256_bytes(b: bytes) -> str:
        import hashlib

        h = hashlib.sha256()
        h.update(b)
        return h.hexdigest()

    def _sha256_file_or_none(p: Path) -> Optional[str]:
        if not p.exists() or not p.is_file():
            return None
        return _sha256_bytes(p.read_bytes())

    if patch_bundle is not None:
        from aurion.tools.patch_bundle_apply import apply_patch_bundle, capture_patch_backup, rollback_patch_backup

        scopes = contract.get("scope")
        forbidden = contract.get("forbidden", [])

        # Back-compat: factory contracts may store scope/forbidden in notes.
        if not isinstance(scopes, list) or not all(isinstance(x, str) for x in scopes):
            notes = contract.get("notes", {})
            if isinstance(notes, dict):
                ns = notes.get("scope")
                if isinstance(ns, list) and all(isinstance(x, str) for x in ns):
                    scopes = ns
        if not isinstance(forbidden, list) or not all(isinstance(x, str) for x in forbidden):
            notes = contract.get("notes", {})
            if isinstance(notes, dict):
                nf = notes.get("forbidden")
                if isinstance(nf, list) and all(isinstance(x, str) for x in nf):
                    forbidden = nf

        if not isinstance(scopes, list) or not all(isinstance(x, str) for x in scopes):
            raise ValueError("contract.scope must be list[str] for patch application (or notes.scope)")
        if not isinstance(forbidden, list) or not all(isinstance(x, str) for x in forbidden):
            raise ValueError("contract.forbidden must be list[str] for patch application (or notes.forbidden)")
        repo_root = Path(__file__).resolve().parents[2]
        patch_backup = capture_patch_backup(repo_root=repo_root, bundle=patch_bundle, scopes=scopes, forbidden=forbidden)
        patch_result = apply_patch_bundle(repo_root=repo_root, bundle=patch_bundle, scopes=scopes, forbidden=forbidden)
        if baseline_hashes and patch_result is not None:
            baseline_diff_applied = _baseline_diff_for_touched_files(repo_root=repo_root, touched_files=patch_result.touched_files, baseline_hashes=baseline_hashes)

        # Repro bundle: deterministic summary of what changed (before/after hashes) without embedding full file contents.
        if patch_result is not None and patch_backup is not None:
            before_map: Dict[str, Optional[str]] = {}
            for rp, orig in patch_backup.originals:
                before_map[str(rp)] = None if orig is None else _sha256_bytes(orig)

            touched_rows: List[Dict[str, Any]] = []
            for rp in sorted(set(list(patch_result.touched_files))):
                abs_p = (repo_root / rp)
                after_h = _sha256_file_or_none(abs_p)
                before_h = before_map.get(rp)
                touched_rows.append(
                    {
                        "path": rp,
                        "before_sha256": before_h,
                        "after_sha256": after_h,
                        "before_exists": bool(before_h is not None),
                        "after_exists": bool(after_h is not None),
                    }
                )

            # Minimal intent lists (paths only, no content)
            writes_paths: List[str] = []
            deletes_paths: List[str] = []
            if isinstance(patch_bundle, dict):
                wr = patch_bundle.get("writes", [])
                dr = patch_bundle.get("deletes", [])
                if isinstance(wr, list):
                    for w in wr:
                        if isinstance(w, dict) and isinstance(w.get("path"), str):
                            writes_paths.append(str(w.get("path")).replace('\\', '/').lstrip('./'))
                if isinstance(dr, list):
                    for d in dr:
                        if isinstance(d, dict) and isinstance(d.get("path"), str):
                            deletes_paths.append(str(d.get("path")).replace('\\', '/').lstrip('./'))
            writes_paths = sorted(set(writes_paths))
            deletes_paths = sorted(set(deletes_paths))

            repro_bundle = {
                "patch_bundle_hash": patch_result.bundle_hash,
                "writes": writes_paths,
                "deletes": deletes_paths,
                "touched": touched_rows,
                "touched_manifest_hash": _sha256_hex(_canonical_json_bytes(touched_rows)),
            }



    # NO-OP FREEZE forbidden: check nontrivial criteria before execution
    is_nontrivial, criteria_errors = _check_work_item_has_nontrivial_criteria(work_item)
    if not is_nontrivial:
        # Work item lacks nontrivial success_criteria - reject before execution
        verdict = "REJECT"
        # Create audit artifact with rejection reason
        audit_event: Dict[str, Any] = {
            "seq": seq,
            "work_item_file": item_path.name,
            "priority": _work_item_priority(work_item),
            "attempt": current_attempt,
            "retries_max": retries_max,
            "action": "REJECTED_CRITERIA_EMPTY",
            "moved_to": None,
            "work_item_hash": wi_hash,
            "contract_id": contract_id,
            "contract_hash": _sha256_hex(_canonical_json_bytes(contract)),
            "workdir": str(workdir.relative_to(work_root)).replace("\\", "/"),
            "contract_path": str(contract_path.relative_to(workdir)).replace("\\", "/"),
            "verdict": verdict,
            "criteria_errors": criteria_errors,
        }
        _append_audit(work_root, audit_event)
        # Move to no_progress (not failed, but cannot proceed)
        if current_attempt < retries_max:
            attempts[item_path.name] = current_attempt + 1
            action = "RETRY"
            moved_to = None
        else:
            action = "MOVED_NO_PROGRESS"
            moved = _safe_move(
                item_path,
                bp.no_progress,
                f"{seq:06d}_{verdict.lower()}_{item_path.name}",
            )
            moved_to = str(moved.relative_to(bp.backlog.parent)).replace("\\", "/")
        return verdict, contract_id, workdir, action

    # Run via aurion.runner so dynamic validators/criteria are registered.
    # Run required test profiles (ops scope) before core verdict.
    required = contract.get("required_tests")
    test_results: Optional[List[Dict[str, Any]]] = None
    if isinstance(required, list) and all(isinstance(x, str) for x in required):
        repo_root = Path(__file__).resolve().parents[2]
        ok, results = run_profiles(repo_root=repo_root, profile_names=list(required))
        test_results = [
            {
                "name": r.name,
                "returncode": r.returncode,
                "stdout_hash": r.stdout_hash,
                "stderr_hash": r.stderr_hash,
                "failures": list(r.failures),
                "file_refs": list(r.file_refs),
                "output_excerpt": list(r.output_excerpt),
            }
            for r in results
        ]
        if not ok:
            verdict = "TEST_FAIL"
        else:
            from aurion.runner import run_contract

            verdict = str(run_contract(str(contract_path), str(workdir), load_defaults=True)).strip().upper()
    else:
        from aurion.runner import run_contract

        verdict = str(run_contract(str(contract_path), str(workdir), load_defaults=True)).strip().upper()

    action: str
    moved_to: Optional[str]

    # If a self-delivery patch was applied and the run did not FREEZE, rollback the patch deterministically.
    if patch_backup is not None and verdict != "FREEZE":
        rollback_result = rollback_patch_backup(repo_root=Path(__file__).resolve().parents[2], backup=patch_backup)

    if verdict == "FREEZE":
        # TASK A: REAL PROGRESS invariant check for studio/game items (before DONE marker)
        item_id = work_item.get("id") or work_item.get("impulse_id")
        bucket = work_item.get("bucket", "")
        is_product_item = bucket in ("studio", "game")
        
        if item_id and "roadmap" in work_item.get("tags", []) and is_product_item:
            # Check REAL PROGRESS: at least one artifact must have hash change or be new
            evidence_list = _collect_artifact_evidence(work_root, work_item.get("success_criteria", []))
            has_real_progress = False
            for ev in evidence_list:
                if ev.get("criterion", "").startswith("artifact_written:"):
                    hash_before = ev.get("hash_before")
                    hash_after = ev.get("hash_after")
                    if hash_after is not None:
                        if hash_before is None:
                            # New file
                            has_real_progress = True
                            break
                        elif hash_before != hash_after:
                            # Hash changed
                            has_real_progress = True
                            break
            
            if not has_real_progress:
                # REAL PROGRESS invariant violated: no new/changed artifact
                # Override verdict to NO_PROGRESS
                verdict = "NO_PROGRESS"
                # Continue to NO_PROGRESS handling below
        
        # YES / PROGRESS PROOF V1
        # - write scoreboard snapshots deterministically
        # - compute delta verdict IMPROVED|SAME|REGRESSED
        # - enforce scoreboard_* success criteria
        # - ban NO-OP FREEZE without progress
        scoreboard_after = None
        scoreboard_after_hash = None
        progress_delta = None
        progress_proof_err: Optional[str] = None
        try:
            from aurion.ops.scoreboard_v1 import compute_scoreboard
            from aurion.ops.progress_proof_v1 import (
                attach_objectives_v1,
                delta_to_dict_v1,
                delta_v1,
                should_block_freeze_v1,
                write_truth_scoreboard_delta_v1,
                write_truth_scoreboard_v1,
            )
            import hashlib
            from aurion_core.canonical_json import canonical_dumps

            repo_root = Path(__file__).resolve().parents[2]
            queue_root = bp.backlog.parent

            scoreboard_after = compute_scoreboard(
                repo_root=repo_root,
                work_root=work_root,
                queue_root=queue_root,
            )
            scoreboard_after = attach_objectives_v1(
                repo_root=repo_root,
                work_root=work_root,
                queue_root=queue_root,
                test_results=None,
                scoreboard=scoreboard_after,
            )
            scoreboard_after_json = canonical_dumps(scoreboard_after)
            scoreboard_after_hash = hashlib.sha256(scoreboard_after_json.encode("utf-8")).hexdigest()

            # Persist operator-visible truth artifact (workdir-local) for external verification.
            try:
                write_truth_scoreboard_v1(workdir=workdir, scoreboard=scoreboard_after)
            except (OSError, ValueError, TypeError):
                progress_proof_err = "truth_scoreboard_write_failed"

            if scoreboard_before is not None and scoreboard_after is not None:
                progress_delta = delta_v1(before=scoreboard_before, after=scoreboard_after)

                # Operator-visible deterministic truth artifact
                try:
                    write_truth_scoreboard_delta_v1(workdir=workdir, delta=delta_to_dict_v1(progress_delta))
                except (OSError, ValueError, TypeError):
                    progress_proof_err = "truth_delta_write_failed"

                # Enforce progress proof (no regressions, optional improved, ban NO-OP FREEZE).
                new_verdict, deny_reason = _enforce_progress_proof_v1(
                    verdict=str(verdict),
                    success_criteria=list(work_item.get("success_criteria", [])),
                    patch_result=patch_result,
                    delta=progress_delta,
                    touched_files=tuple(patch_result.touched_files) if patch_result is not None else (),
                )
                if new_verdict != str(verdict):
                    verdict = new_verdict
                    if deny_reason is not None:
                        gate_errs.append(f"progress_proof_deny:{deny_reason}")

        except (OSError, ImportError, ValueError, TypeError, KeyError) as e:
            progress_proof_err = f"progress_proof_error:{type(e).__name__}"

        if progress_proof_err is not None:
            gate_errs.append(progress_proof_err)

        if verdict == "FREEZE":
            action = "MOVED_DONE"
            moved = _safe_move(
                item_path,
                bp.done,
                f"{seq:06d}_{verdict.lower()}_{item_path.name}",
            )
            moved_to = str(moved.relative_to(bp.backlog.parent)).replace("\\", "/")
            # reset attempts entry (optional)
            if item_path.name in attempts:
                del attempts[item_path.name]

            # ROI TASK 1: Create SSOT done marker for roadmap items
            if item_id and "roadmap" in work_item.get("tags", []):
                # Try to get cycle from supervisor status (if available)
                cycle_completed = None
                status_path = work_root / ".aurion" / "status" / "stack_status.json"
                if status_path.exists():
                    try:
                        status = json.loads(status_path.read_text(encoding="utf-8"))
                        cycle_completed = status.get("cycle")
                    except (OSError, json.JSONDecodeError, KeyError):
                        pass
                
                # YES SOURCE OF TRUTH V1: Include scoreboard snapshots in evidence
                evidence = work_item.get("success_criteria", [])
                evidence_with_scoreboard = list(evidence)
                if scoreboard_before_hash is not None:
                    evidence_with_scoreboard.append(f"scoreboard_before_hash:{scoreboard_before_hash}")
                if scoreboard_after_hash is not None:
                    evidence_with_scoreboard.append(f"scoreboard_after_hash:{scoreboard_after_hash}")
                if progress_delta is not None:
                    evidence_with_scoreboard.append(
                        f"scoreboard_delta:{canonical_dumps(delta_to_dict_v1(progress_delta))}"
                    )
                
                _write_roadmap_done_marker(
                    work_root=work_root,
                    item_id=str(item_id),
                    cycle_completed=cycle_completed,
                    run_id=contract_id,
                    evidence=evidence_with_scoreboard,
                    work_item=work_item,
                )
    else:
        # Determine if this is NO_PROGRESS (NEED_MORE or REJECT without policy violation) vs FAILED
        # NO_PROGRESS: verdicts that indicate need for better evidence, not actual failures
        is_no_progress = False
        if verdict in ("NEED_MORE", "REJECT"):
            # REJECT is NO_PROGRESS only if it's not a policy violation
            # Policy violations (INVALID, POLICY_REJECT) are still FAILED
            if verdict == "REJECT":
                # Check if this came from evidence reasoner (not policy gate)
                # If it's REJECT from evidence reasoner, it's NO_PROGRESS
                # Policy violations are caught earlier and have verdict INVALID or POLICY_REJECT
                is_no_progress = True
        
        # Retry policy: if retries_max > current_attempt, keep in backlog.
        if current_attempt < retries_max:
            attempts[item_path.name] = current_attempt + 1
            action = "RETRY"
            moved_to = None
        else:
            if is_no_progress:
                action = "MOVED_NO_PROGRESS"
                moved = _safe_move(
                    item_path,
                    bp.no_progress,
                    f"{seq:06d}_{verdict.lower()}_{item_path.name}",
                )
            else:
                action = "MOVED_FAILED"
                moved = _safe_move(
                    item_path,
                    bp.failed,
                    f"{seq:06d}_{verdict.lower()}_{item_path.name}",
                )
            moved_to = str(moved.relative_to(bp.backlog.parent)).replace("\\", "/")

    
    # ACTION_MADE_FAILED_MARKER_V1: If roadmap item was moved to FAILED, write SSOT failed marker to prevent re-seeding.
    if action == "MOVED_FAILED":
        item_id = work_item.get("id") or work_item.get("impulse_id")
        if item_id and "roadmap" in work_item.get("tags", []):
            cycle_failed = None
            status_path = work_root / ".aurion" / "status" / "stack_status.json"
            if status_path.exists():
                try:
                    status = json.loads(status_path.read_text(encoding="utf-8"))
                    cycle_failed = status.get("cycle")
                except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
                    cycle_failed = None

            tf: List[str] = []
            if verdict == "TEST_FAIL" and isinstance(test_results, list):
                for r in test_results:
                    if not isinstance(r, dict):
                        continue
                    name = r.get("name")
                    fails = r.get("failures")
                    if isinstance(name, str) and isinstance(fails, list):
                        fail_list = sorted(str(x) for x in fails if isinstance(x, str))
                        if fail_list:
                            tf.append(f"{name}:" + ",".join(fail_list))
                        else:
                            tf.append(f"{name}:<no_failures_listed>")

            _write_roadmap_failed_marker(
                work_root=work_root,
                item_id=str(item_id),
                cycle_failed=cycle_failed,
                verdict=verdict,
                work_item_hash=wi_hash,
                gate_errors=None,
                policy_errors=None,
                test_failures=tf if tf else None,
            )

    # wi_hash already computed above.
    contract_hash = _sha256_hex(_canonical_json_bytes(contract))

    gold = None
    if verdict == "FREEZE":
        repo_root = Path(__file__).resolve().parents[2]
        gold_res = write_gold_bundle(
            work_root=work_root,
            seq=seq,
            contract_id=contract_id,
            repo_root=repo_root,
            touched_files=tuple(patch_result.touched_files) if patch_result is not None else (),
            contract=contract,
            contract_hash=contract_hash,
            work_item_hash=wi_hash,
        )
        gold = {"bundle_path": gold_res.bundle_relpath, "bundle_hash": gold_res.bundle_hash, "prev_hash": gold_res.prev_hash}

    # Oracle request generation (offline outbox): on any non-FREEZE outcome we may ask for help.
    # Baseline/repro bundles make the request higher quality, but absence of baseline must not
    # prevent first bootstrapping.
    oracle_req = None
    # Check if this is a META item
    is_meta_item = work_item.get("type") == "META_EVIDENCE_IMPROVEMENT"
    if verdict != "FREEZE" and (
        (baseline_diff_applied is not None)
        or (patch_backup is not None)
        or (test_results is not None)
        or (gold_latest is not None)
        or is_meta_item  # META items always generate oracle requests for self-diagnosis
    ):
        # Generate an offline oracle request bundle to be sent externally.
        from aurion.tools.oracle_queue import write_oracle_request

        oracle_res = write_oracle_request(
            work_root=work_root,
            seq=seq,
            contract_id=contract_id,
            verdict=str(verdict),
            baseline_hash=(None if gold_latest is None else gold_latest.get("bundle_hash")),
            baseline_diff=baseline_diff_applied,
            test_results=test_results,
            policy_errors=None,
            gate_errors=None,
            contract_scope=(contract.get("notes") or {}).get("scope"),
            contract_forbidden=[],
            repo_root=Path(__file__).resolve().parents[2],
            repro_bundle=repro_bundle,
            is_meta_item=is_meta_item,  # Pass flag to indicate META item
        )
        oracle_req = {
            "request_id": oracle_res.request_id,
            "request_path": oracle_res.request_path,
            "request_hash": oracle_res.request_hash,
        }


    audit_event: Dict[str, Any] = {
        "seq": seq,
        "work_item_file": item_path.name,
        "priority": _work_item_priority(work_item),
        "attempt": current_attempt,
        "retries_max": retries_max,
        "action": action,
        "moved_to": moved_to,
        "work_item_hash": wi_hash,
        "contract_id": contract_id,
        "contract_hash": contract_hash,
        "oracle": oracle_req,
        "baseline_used": None if gold_latest is None else gold_latest.get("bundle_hash"),
        "rejected_against_baseline": bool(baseline_hashes) and (patch_backup is not None) and (verdict != "FREEZE"),
        "baseline_diff": baseline_diff_applied if (baseline_diff_applied is not None and verdict != "FREEZE") else None,
        "workdir": str(workdir.relative_to(work_root)).replace("\\", "/"),
        "contract_path": str(contract_path.relative_to(workdir)).replace("\\", "/"),
        "required_tests": required if isinstance(required, list) else None,
        "test_results": test_results,
        "verdict": verdict,
        "patch": None if patch_result is None else {
            "writes_applied": patch_result.writes_applied,
            "deletes_applied": patch_result.deletes_applied,
            "touched_files": list(patch_result.touched_files),
            "bundle_hash": patch_result.bundle_hash,
            "rollback": None if rollback_result is None else {
                "restored_files": rollback_result.restored_files,
                "deleted_files": rollback_result.deleted_files,
                "touched_files": list(rollback_result.touched_files),
                "backup_hash": rollback_result.backup_hash,
            },
        },
    }
    _append_audit(work_root, audit_event)
    return verdict, contract_id, workdir, action


def _parse_max(argv: List[str]) -> Tuple[List[str], Optional[int]]:
    if "--max" not in argv:
        return argv, None
    idx = argv.index("--max")
    if idx + 1 >= len(argv):
        raise ValueError("--max requires integer")
    raw = argv[idx + 1]
    if not raw.isdigit():
        raise ValueError("--max requires positive integer")
    n = int(raw)
    if n <= 0:
        raise ValueError("--max must be > 0")
    filtered = argv[:idx] + argv[idx + 2 :]
    return filtered, n


def _parse_flag(argv: List[str], flag: str) -> Tuple[List[str], bool]:
    if flag not in argv:
        return argv, False
    filtered = [a for a in argv if a != flag]
    return filtered, True


def _parse_value_option(argv: List[str], opt: str) -> Tuple[List[str], Optional[str]]:
    if opt not in argv:
        return argv, None
    idx = argv.index(opt)
    if idx + 1 >= len(argv):
        raise ValueError(f"{opt} requires a value")
    value = argv[idx + 1]
    filtered = argv[:idx] + argv[idx + 2 :]
    return filtered, value


def _parse_repeat_option(argv: List[str], opt: str) -> Tuple[List[str], List[str]]:
    values: List[str] = []
    out: List[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == opt:
            if i + 1 >= len(argv):
                raise ValueError(f"{opt} requires a value")
            values.append(argv[i + 1])
            i += 2
            continue
        out.append(argv[i])
        i += 1
    return out, values


def _status_report(backlog_dir: Path, work_root: Path, flt: RunFilters) -> str:
    bp = _ensure_backlog_dirs(backlog_dir)
    state = _load_state(work_root)

    items = _list_backlog_items(bp.backlog)
    items_sorted = _select_and_sort_items(items, flt)
    sample = [p.name for p in items_sorted[:10]]
    out: Dict[str, Any] = {
        "backlog_dir": str(backlog_dir),
        "work_root": str(work_root),
        "counts": {
            "backlog": len(items_sorted),
            "done": len([p for p in bp.done.iterdir() if p.is_file()]),
            "failed": len([p for p in bp.failed.iterdir() if p.is_file()]),
            "no_progress": len([p for p in bp.no_progress.iterdir() if p.is_file()]),
        },
        "next_seq": int(state["next_seq"]),
        "next_items": sample,
        "filters": {
            "require_tags": list(flt.require_tags),
            "risk_max_rank": flt.risk_max_rank,
            "smoke_only": flt.smoke_only,
        },
    }
    return json.dumps(out, ensure_ascii=False, sort_keys=True, indent=2)


def _oracle_sync_into_backlog(backlog_dir: Path, work_root: Path) -> Dict[str, Any]:
    """Ingest oracle responses from work_root into backlog_dir/backlog.

    This is an offline synchronization step. It never calls the network.
    Deterministic ordering: inbox files are processed in sorted filename order.
    """
    from aurion.tools.oracle_queue import ingest_oracle_inbox

    res = ingest_oracle_inbox(
        queue_root=backlog_dir,
        work_root=work_root,
        default_scope=("aurion_core/",),
        # Oracle-suggested patches start as LOW risk; truth gates decide.
        # Keep required tests minimal for iteration speed; higher risk items can be
        # escalated explicitly by policy later.
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    return {
        "created": int(res.created),
        "skipped": int(res.skipped),
        "backlog_files": list(res.backlog_files),
    }

def main(argv: List[str]) -> int:
    argv, max_n = _parse_max(argv)
    argv, want_status = _parse_flag(argv, "--status")
    argv, want_oracle_sync = _parse_flag(argv, "--oracle-sync")
    argv, smoke_only = _parse_flag(argv, "--smoke-only")
    argv, risk_max_raw = _parse_value_option(argv, "--risk-max")
    argv, tags_raw = _parse_repeat_option(argv, "--require-tag")
    argv, seed_raw = _parse_value_option(argv, "--seed-sample")

    flt = RunFilters(
        require_tags=tuple(_normalize_tag(t) for t in tags_raw),
        risk_max_rank=(_risk_rank(risk_max_raw) if risk_max_raw is not None else None),
        smoke_only=smoke_only,
    )
    if len(argv) != 3:
        print(
            "Usage: python -m aurion.tools.backlog_loop_cli <backlog_dir> <work_root> [--max N] [--status] [--oracle-sync] [--smoke-only] [--risk-max LOW|MEDIUM|HIGH ] [--require-tag TAG ...] [--seed-sample N]"
        )
        return 2

    backlog_dir = Path(argv[1]).resolve()
    # Core refuses to write inside repo root; relocate deterministically if needed.
    work_root = resolve_work_root(Path(argv[2]))
    work_root.mkdir(parents=True, exist_ok=True)

    bp = _ensure_backlog_dirs(backlog_dir)
    state = _load_state(work_root)

    if want_oracle_sync:
        # Bring oracle responses into backlog before status/run.
        _oracle_sync_into_backlog(backlog_dir, work_root)

    if seed_raw is not None:
        try:
            seed_n = int(seed_raw)
        except ValueError:
            print("Invalid --seed-sample value; expected integer")
            return 2
        if seed_n < 0:
            print("Invalid --seed-sample value; expected >= 0")
            return 2
        # Only seed when backlog is empty to avoid accidental duplication.
        if not any(bp.backlog.glob("*.json")):
            _seed_sample_backlog(bp=bp, seed_n=seed_n)

    if want_oracle_sync:
        sync_res = _oracle_sync_into_backlog(backlog_dir, work_root)
        # Print a small deterministic status line for operator visibility.
        print(json.dumps({"oracle_sync": sync_res}, ensure_ascii=False, sort_keys=True))

    if want_status:
        print(_status_report(backlog_dir, work_root, flt))
        return 0

    items = _select_and_sort_items(_list_backlog_items(bp.backlog), flt)
    if not items:
        print("NO_BACKLOG (tip: add *.json into <queue>/backlog or run with --seed-sample N)")
        return 0

    state = _load_state(work_root)
    seq = int(state["next_seq"])
    attempts = state["attempts"]
    if not isinstance(attempts, dict):
        raise ValueError("state.attempts must be dict")

    processed = 0
    for item in items:
        if max_n is not None and processed >= max_n:
            break
        verdict, contract_id, workdir, action = _run_one(item, bp, work_root, seq, attempts)
        # When retrying, we want visibility distinct from FAIL.
        shown = verdict
        if action == "RETRY":
            shown = "RETRY"
        print(f"{seq:06d} {shown} {contract_id} {workdir}")
        seq += 1
        processed += 1

    state["next_seq"] = seq
    state["attempts"] = attempts
    _save_state(work_root, state)

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
