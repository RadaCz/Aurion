# Patch Runner v2 — truth-capable, approval-gated, deterministic
# Applies a PatchSpec to a staging sandbox, runs verify (release gate),
# and if OK promotes patched truth into workdir with snapshot + rollback record.
from __future__ import annotations

import argparse, json, os, shutil, subprocess, sys, time, hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps
from aurion_core.patch_spec import validate_patch_dict
from aurion_core.truth import TruthContract, truth_hash, snapshot_truth, restore_truth_from_snapshot, append_epoch, next_epoch_id
from aurion_core.approval import approval_exists_for_patch
from aurion_core.backlog_spec import BacklogItem, write_backlog_item
from aurion_core.event_log import EventRecord, append_event
from aurion_core.approval import load_approval
from aurion_core.patch_migrations import apply_migrations



def _read_json(p: Path, default: Any=None) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] tools swallowed exception', str(e))
        return default

def _write_json(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(obj), encoding="utf-8")


def _backlog_reject(workdir: Path, patch_id: str, reason: str, report_rel: str = "") -> None:
    # Deterministic backlog id.
    h = hashlib.sha256((patch_id + "|" + reason + "|" + report_rel).encode('utf-8')).hexdigest()[:16]
    item = BacklogItem(
        id=f"patch_reject_{h}",
        severity="hard",
        scope="truth",
        trigger=f"patch_rejected:{patch_id}",
        acceptance_tests=["tools/release_gate.py"],
        auto_plan=[],
        dependencies=[],
        risk=f"Truth patch {patch_id} rejected: {reason}",
    )
    write_backlog_item(workdir / "backlog" / "items" / f"{item.id}.json", item)

def _copy_truth(src_wd: Path, dst_wd: Path) -> None:
    tc = TruthContract.v1()
    for rel in tc.truth_files:
        sp = src_wd / rel
        dp = dst_wd / rel
        dp.parent.mkdir(parents=True, exist_ok=True)
        if sp.exists():
            shutil.copy2(sp, dp)
        else:
            # allow missing optional truth files
            if rel in tc.optional_truth_files:
                continue
            raise FileNotFoundError(f"Missing truth file: {sp}")

def _apply_ops_allowlist(patch: dict, staging_wd: Path) -> None:
    # v2 supports truth mutations ONLY by writing/overwriting files inside truth list.
    tc = TruthContract.v1()
    allowed = set(tc.truth_files)
    ops = patch.get("operations", [])
    for op in ops:
        kind = op.get("op")
        rel = op.get("path")
        if kind not in ("write_text","write_json","copy_file"):
            raise ValueError(f"Unsupported op: {kind}")
        if not isinstance(rel, str) or rel not in allowed:
            raise ValueError(f"Truth patch op path not allowed: {rel}")
        target = staging_wd / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if kind == "write_text":
            target.write_text(op.get("content",""), encoding="utf-8")
        elif kind == "write_json":
            target.write_text(canonical_dumps(op.get("json",{})), encoding="utf-8")
        elif kind == "copy_file":
            src = staging_wd / op.get("src","")
            if not src.exists():
                raise FileNotFoundError(f"copy_file missing src: {src}")
            shutil.copy2(src, target)

def _run_release_gate(repo_root: Path, staging_wd: Path, report_path: Path) -> bool:
    # Use existing release_gate tool with determinism proof on staging workdir.
    cmd = [sys.executable, str(repo_root/"tools"/"release_gate.py"),
           "--workdir", str(staging_wd),
           "--json_report", str(report_path),
           "--determinism_proof", "1"]
    proc = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True)
    return proc.returncode == 0


def _append_truth_event(workdir: Path, epoch_id: int, event_type: str, payload: Dict[str, Any]) -> None:
    # Truth-scoped append-only event log. Fail-safe.
    try:
        rec = EventRecord(epoch_id=int(epoch_id), event_type=str(event_type), actor="patch_runner_v2", payload=dict(payload))
        append_event(str(workdir), rec)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] tools swallowed exception', str(e))
        return

def run_patch(repo_root: Path, workdir: Path, patch_path: Path) -> int:
    patch = _read_json(patch_path)
    if not isinstance(patch, dict):
        raise ValueError("Invalid patch json")
    # schema governance: validate patch shape
    validate_patch_dict(patch)
    patch_id = patch.get("patch_id") or patch_path.stem
    patch_kind = patch.get("patch_kind","feature")
    if patch_kind not in ("schema","balance","feature"):
        raise ValueError(f"patch_runner_v2 handles truth kinds only; got {patch_kind}")

    # Approval required for any truth patch
    if not approval_exists_for_patch(workdir, patch_id):
        raise PermissionError(f"Missing approval for patch_id={patch_id}")

    approval = load_approval(str(workdir), patch_id) or {}

    # Verify input hash matches current truth
    cur_hash = truth_hash(workdir)
    if patch.get("input_truth_hash") and patch["input_truth_hash"] != cur_hash:
        raise ValueError(f"input_truth_hash mismatch: patch={patch['input_truth_hash']} current={cur_hash}")

    epoch_id = int(next_epoch_id(workdir))
    _append_truth_event(workdir, epoch_id, "APPROVAL_USED", {
        "patch_id": patch_id,
        "approved_by": approval.get("approved_by"),
        "truth_hash_before": cur_hash,
    })

    staging_root = workdir / "ops" / "staging_truth"
    staging_root.mkdir(parents=True, exist_ok=True)
    staging_wd = staging_root / f"{patch_id}"
    if staging_wd.exists():
        shutil.rmtree(staging_wd)
    staging_wd.mkdir(parents=True, exist_ok=True)

    # Copy current truth into staging, apply patch ops
    _copy_truth(workdir, staging_wd)
    # Apply schema migrations (if any) before patch operations.
    if patch_kind == "schema":
        try:
            apply_migrations(staging_wd, patch.get("migrations") or {})
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            # Migration failure is a hard reject.
            try:
                _backlog_reject(workdir, patch_id, reason=f"migration_failed:{type(e).__name__}")
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                pass
            _append_truth_event(workdir, epoch_id, "PATCH_REJECTED", {
                "patch_id": patch_id,
                "patch_kind": patch_kind,
                "truth_hash_before": cur_hash,
                "reason": f"migration_failed:{type(e).__name__}",
            })
            append_epoch(
                workdir,
                epoch_id=epoch_id,
                kind="patch_reject",
                truth_hash_before=cur_hash,
                truth_hash_after=cur_hash,
                meta={
                    "patch_id": patch_id,
                    "patch_kind": patch_kind,
                    "reason": f"migration_failed:{type(e).__name__}",
                },
            )
            return 2
    _apply_ops_allowlist(patch, staging_wd)

    # Run release gate on staging
    report_path = workdir / "ops" / "patch_reports" / f"{patch_id}.release_gate_report.json"
    ok = _run_release_gate(repo_root, staging_wd, report_path)
    if not ok:
        # rejected
        try:
            _backlog_reject(workdir, patch_id, reason="release_gate_failed", report_rel=str(report_path.relative_to(workdir)).replace(os.sep, "/"))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print('[OPS_WARN] tools swallowed exception', str(e))
            pass
        _append_truth_event(workdir, epoch_id, "PATCH_REJECTED", {
            "patch_id": patch_id,
            "patch_kind": patch_kind,
            "truth_hash_before": cur_hash,
            "release_gate_report": str(report_path.relative_to(workdir)).replace(os.sep, "/"),
        })
        append_epoch(
            workdir,
            epoch_id=epoch_id,
            kind="patch_reject",
            truth_hash_before=cur_hash,
            truth_hash_after=cur_hash,
            meta={
                "patch_id": patch_id,
                "patch_kind": patch_kind,
                "release_gate_report": str(report_path.relative_to(workdir)).replace(os.sep, "/"),
            },
        )
        return 2

    # Promote: snapshot current, then copy patched truth to workdir
    prev_hash = cur_hash
    snapshot_truth(workdir)  # ensures snapshot exists for rollback
    try:
        _copy_truth(staging_wd, workdir)
        new_hash = truth_hash(workdir)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        # Roll back immediately to previous snapshot.
        try:
            restore_truth_from_snapshot(workdir, prev_hash)
            _append_truth_event(workdir, epoch_id, "ROLLBACK", {
                "patch_id": patch_id,
                "patch_kind": patch_kind,
                "truth_hash_restored": prev_hash,
            })
            append_epoch(
                workdir,
                epoch_id=epoch_id,
                kind="rollback",
                truth_hash_before=truth_hash(workdir),
                truth_hash_after=prev_hash,
                meta={"patch_id": patch_id, "patch_kind": patch_kind},
            )
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print('[OPS_WARN] tools swallowed exception', str(e))
            pass
        raise

    # Write patch history (ops) including rollback recipe.
    hist_path = workdir / "ops" / "patch_history" / f"{patch_id}.json"
    rollback_recipe = patch.get("rollback_recipe") or {"kind": "restore_snapshot", "truth_hash": prev_hash}
    _write_json(hist_path, {
        "schema": "patch_history_v1",
        "patch_id": patch_id,
        "patch_kind": patch_kind,
        "prev_truth_hash": prev_hash,
        "new_truth_hash": new_hash,
        "snapshot": f"truth_snapshots/{prev_hash}",
        "rollback_recipe": rollback_recipe,
        "release_gate_report": str(report_path.relative_to(workdir)).replace(os.sep, "/"),
    })


    # Append epoch + truth event
    _append_truth_event(workdir, epoch_id, "PATCH_VERIFIED", {
        "patch_id": patch_id,
        "patch_kind": patch_kind,
        "truth_hash_before": prev_hash,
        "truth_hash_after": new_hash,
        "release_gate_report": str(report_path.relative_to(workdir)).replace(os.sep, "/"),
    })
    append_epoch(
        workdir,
        epoch_id=epoch_id,
        kind="patch_promote",
        truth_hash_before=prev_hash,
        truth_hash_after=new_hash,
        meta={
            "patch_id": patch_id,
            "patch_kind": patch_kind,
            "release_gate_report": str(report_path.relative_to(workdir)).replace(os.sep, "/"),
        },
    )
    return 0

    


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--patch", required=True)
    args = ap.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    return run_patch(repo_root, Path(args.workdir), Path(args.patch))


if __name__ == "__main__":
    raise SystemExit(main())
