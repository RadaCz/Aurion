"""Invariant Runner (v1)

Runs registered invariants over a workdir and writes a machine-readable report to ops/.

This is intended to be used by the organism orchestrator.

Usage:
  python tools/invariant_runner.py --workdir <path> [--out ops/invariant_report.json]

Current checks (MVP):
  - game HARD: tools/economy_invariants.py
  - game HARD: monotonic tick (via ops/status.json last_ok_tick)
  - studio HARD: deliverable manifest integrity (only if exports/manifest.json exists)

The registry lives in data/invariants_v1.json (severity + scope + hints).
"""

from __future__ import annotations

import argparse, json, subprocess, sys
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from aurion_core.truth import TruthContract
from aurion_core.schema_registry import validate_doc, TRUTH_SCHEMA_SPECS


def _read_json(p: Path) -> Dict[str, Any]:
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, obj: Dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_dumps(obj), encoding="utf-8")


def _run_tool(repo_root: Path, argv: List[str]) -> Dict[str, Any]:
    proc = subprocess.run(argv, cwd=str(repo_root), capture_output=True, text=True)
    return {
        "ok": proc.returncode == 0,
        "returncode": int(proc.returncode),
        "stdout_tail": (proc.stdout or "")[-2000:],
        "stderr_tail": (proc.stderr or "")[-2000:],
    }


def run(workdir: Path, out_rel: str) -> int:
    repo_root = Path(__file__).resolve().parents[1]
    ops = workdir / "ops"
    ops.mkdir(parents=True, exist_ok=True)

    status = _read_json(ops / "status.json")
    last_ok_tick = int(status.get("last_ok_tick", 0) or 0)

    report: Dict[str, Any] = {
        "schema": "invariant_report_v1",
        "hard_ok": True,
        "soft_ok": True,
        "checks": {},
        "violations": {"hard": [], "soft": []},
    }

    # 0) Truth schema governance (hard)
    try:
        contract = TruthContract.v1()
        schema_errors: List[str] = []
        for rel in contract.truth_files:
            if not rel.endswith(".json"):
                continue
            p = workdir / rel
            if not p.exists():
                continue
            try:
                doc = _read_json(p)
                validate_doc(p.name, doc)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                schema_errors.append(f"{p.name}: {type(e).__name__}")
        if schema_errors:
            report["hard_ok"] = False
            report["violations"]["hard"].append({
                "id": "INV_TRUTH_SCHEMA",
                "reason": "schema_validation_failed",
                "details": schema_errors[:25],
            })
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        report["hard_ok"] = False
        report["violations"]["hard"].append({
            "id": "INV_TRUTH_SCHEMA",
            "reason": f"schema_validation_crashed: {type(e).__name__}",
        })

    # 0.2) Truth schema registry completeness (hard)
    # Every truth JSON file defined by the Truth Contract must have a schema spec.
    try:
        contract = TruthContract.v1()
        missing_specs: List[str] = []
        for rel in contract.truth_files:
            if not rel.endswith(".json"):
                continue
            name = Path(rel).name
            if name not in TRUTH_SCHEMA_SPECS:
                missing_specs.append(name)
        if missing_specs:
            report["hard_ok"] = False
            report["violations"]["hard"].append({
                "id": "INV_TRUTH_SCHEMA_REGISTRY",
                "reason": "missing_schema_specs",
                "files": sorted(set(missing_specs)),
            })
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        report["hard_ok"] = False
        report["violations"]["hard"].append({
            "id": "INV_TRUTH_SCHEMA_REGISTRY",
            "reason": f"exception: {e}",
        })

    
    # 0.5) Truth canonical JSON bytes (hard)
    try:
        contract = TruthContract.v1()
        mismatches: List[str] = []
        for rel in contract.truth_files:
            if not rel.endswith(".json"):
                continue
            p = workdir / rel
            if not p.exists():
                continue
            raw = p.read_text(encoding="utf-8")
            try:
                doc = json.loads(raw)
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                print('[OPS_WARN] tools swallowed exception', str(e))
                continue
            canon = canonical_dumps(doc) + "\n"
            if raw.replace("\r\n", "\n") != canon:
                mismatches.append(rel)
        if mismatches:
            report["hard_ok"] = False
            report["violations"]["hard"].append({
                "id": "INV_TRUTH_CANONICAL_JSON",
                "reason": "non_canonical_json_bytes",
                "files": mismatches,
            })
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        report["hard_ok"] = False
        report["violations"]["hard"].append({
            "id": "INV_TRUTH_CANONICAL_JSON",
            "reason": f"exception: {e}",
        })

    # 0.6) Truth canonical JSONL lines (hard)
    # Commands/events/epochs/activity are replay drivers; each line must be canonical JSON.
    try:
        contract = TruthContract.v1()
        bad_lines: List[str] = []
        for rel in contract.truth_files:
            if not rel.endswith(".jsonl"):
                continue
            p = workdir / rel
            if not p.exists():
                continue
            with p.open("r", encoding="utf-8") as f:
                for i, line in enumerate(f, start=1):
                    s = line.rstrip("\n").replace("\r\n", "\n")
                    if not s.strip():
                        continue
                    try:
                        obj = json.loads(s)
                    except (ValueError, TypeError) as e:
                        bad_lines.append(f"{rel}:{i}:json_parse")
                        continue
                    canon = canonical_dumps(obj)
                    if s != canon:
                        bad_lines.append(f"{rel}:{i}:non_canonical")
                    # cap to avoid massive reports
                    if len(bad_lines) >= 50:
                        break
                if len(bad_lines) >= 50:
                    break
        if bad_lines:
            report["hard_ok"] = False
            report["violations"]["hard"].append({
                "id": "INV_TRUTH_JSONL_CANONICAL",
                "reason": "non_canonical_jsonl_lines",
                "details": bad_lines,
            })
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        report["hard_ok"] = False
        report["violations"]["hard"].append({
            "id": "INV_TRUTH_JSONL_CANONICAL",
            "reason": f"exception: {e}",
        })


    # 0.7) Ops policy completeness (soft)
    # Policy lives in ops/ (not part of truth hash), but organism relies on key fields being present.
    try:
        pol_path = ops / "policy.json"
        if pol_path.exists():
            pol = json.loads(pol_path.read_text(encoding="utf-8"))
            required = [
                "tick_enabled",
                "auto_promote_kinds",
                "freeze_after_hard_failures",
                "sleep_seconds",
                "max_service_restarts",
                "crash_window_seconds",
                "restart_backoff_seconds",
                "freeze_on_crash_loop",
                "ui_server",
                "rate_limit",
                "require_command_sig",
            ]
            missing = [k for k in required if k not in pol]
            if missing:
                report["soft_ok"] = False
                report["violations"]["soft"].append({
                    "id": "INV_OPS_POLICY_FIELDS",
                    "reason": "missing_required_policy_fields",
                    "missing": missing,
                })
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        report["soft_ok"] = False
        report["violations"]["soft"].append({
            "id": "INV_OPS_POLICY_FIELDS",
            "reason": f"exception: {e}",
        })

    # 1) Economy invariants (hard)
    # Skip on empty workdirs (no truth present). This keeps the runner usable as an ops probe.
    try:
        contract = TruthContract.v1()
        any_truth_present = False
        for rel in contract.truth_files:
            if (workdir / rel).exists():
                any_truth_present = True
                break
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError):
        any_truth_present = (workdir / "world.json").exists()

    eco_out = ops / "economy_invariants_report.json"
    if not any_truth_present:
        report["checks"]["economy_invariants"] = {"ok": True, "skipped": "no_truth_files"}
    else:
        tool_res = _run_tool(
            repo_root,
            [
                sys.executable,
                "-m",
                "tools.economy_invariants",
                "--workdir",
                str(workdir),
                "--out",
                str(eco_out),
            ],
        )
        report["checks"]["economy_invariants"] = tool_res
        if not tool_res["ok"]:
            report["hard_ok"] = False
            report["violations"]["hard"].append({
                "id": "INV_GAME_ECONOMY",
                "reason": "economy_invariants_failed",
                "report": str(eco_out.relative_to(workdir)).replace("\\", "/"),
            })

    # 2) Monotonic tick (hard, minimal)
    try:
        world = _read_json(workdir / "world.json")
        tick = int(world.get("tick", 0) or 0)
        if tick < last_ok_tick:
            report["hard_ok"] = False
            report["violations"]["hard"].append({
                "id": "INV_GAME_MONOTONIC_TICK",
                "reason": f"tick_regressed: {tick} < {last_ok_tick}",
            })
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        report["hard_ok"] = False
        report["violations"]["hard"].append({
            "id": "INV_GAME_MONOTONIC_TICK",
            "reason": f"tick_read_failed: {type(e).__name__}",
        })

    # 3) Studio deliverable manifest integrity (hard, minimal)
    # Studio outputs live outside truth; they must remain deterministic and content-addressed.
    try:
        mf_path = workdir / "exports" / "manifest.json"
        if mf_path.exists():
            raw = mf_path.read_text(encoding="utf-8")
            mf = json.loads(raw) if raw.strip() else {}
            issues: List[str] = []

            # Canonical bytes check (same rule as truth json, but this is studio scope)
            canon = canonical_dumps(mf) + "\n"
            if raw.replace("\r\n", "\n") != canon:
                issues.append("non_canonical_manifest_bytes")

            items = mf.get("deliverables")
            if not isinstance(items, list):
                issues.append("deliverables_not_list")
                items = []

            seen_sha: set[str] = set()
            for it in items:
                if not isinstance(it, dict):
                    issues.append("deliverable_not_object")
                    continue
                sha = it.get("sha256")
                if not isinstance(sha, str) or len(sha) < 16:
                    issues.append("missing_sha256")
                    continue
                if sha in seen_sha:
                    issues.append("duplicate_sha256")
                seen_sha.add(sha)
                # No timestamps in manifest (hard policy)
                for k in ("timestamp", "created_at", "updated_at", "time"):
                    if k in it:
                        issues.append(f"timestamp_field:{k}")
                        break

            report["checks"]["studio_manifest"] = {"ok": not issues, "issues": issues[:25]}
            if issues:
                report["hard_ok"] = False
                report["violations"]["hard"].append({
                    "id": "INV_STUDIO_MANIFEST",
                    "reason": "manifest_invalid",
                    "issues": issues[:25],
                })
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        report["hard_ok"] = False
        report["violations"]["hard"].append({
            "id": "INV_STUDIO_MANIFEST",
            "reason": f"exception: {type(e).__name__}",
        })

    out_path = guard_repo_write(workdir / out_rel)
    _write_json(out_path, report)
    return 0 if report["hard_ok"] else 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--out", default="ops/invariant_report.json")
    args = ap.parse_args()
    return run(Path(args.workdir), args.out)

if __name__ == "__main__":
    raise SystemExit(main())
