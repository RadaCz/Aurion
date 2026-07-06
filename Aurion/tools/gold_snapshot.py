"""Gold baseline snapshot tool.

Creates a gold snapshot with:
- repo manifest (file hashes + git state)
- config hash
- test report hash
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps
from tools.repo_manifest import build_repo_manifest


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _run_pytest_save_report(output_path: Path) -> Dict[str, Any]:
    """Run pytest and save report to JSON."""
    import tempfile

    # Run pytest (without json-report plugin, which may not be installed)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=short"],
        capture_output=True,
        text=True,
        timeout=600,
    )
    # Create minimal report from exit code and stdout
    report_data: Dict[str, Any] = {
        "pytest_exitcode": result.returncode,
        "summary": {
            "total": 0,  # Would need parsing to get real count
            "passed": 0,
            "failed": 0,
        },
        "stdout": result.stdout[:1000],  # First 1000 chars for debugging
    }
    report_text = canonical_dumps(report_data) + "\n"
    output_path.write_text(report_text, encoding="utf-8", newline="\n")
    return report_data


def _hash_config_files(root: Path) -> str:
    """Compute hash of key config files."""
    config_files = [
        "pyproject.toml",
        "setup.py",
        "requirements.txt",
        "game/contracts/game_contract_v0.json",
    ]
    hashes: list[str] = []
    for rel in config_files:
        p = root / rel
        if p.exists():
            h = hashlib.sha256()
            h.update(p.read_bytes())
            hashes.append(f"{rel}:{h.hexdigest()}")
    hashes.sort()
    return hashlib.sha256("|".join(hashes).encode("utf-8")).hexdigest()


def create_gold_snapshot(
    *,
    snapshot_id: Optional[str] = None,
    gold_dir: Optional[Path] = None,
    run_tests: bool = True,
) -> Dict[str, Any]:
    """Create a gold baseline snapshot.

    Returns snapshot metadata dict.
    """
    root = _repo_root()
    if gold_dir is None:
        gold_dir = root / "gold"
    gold_dir = gold_dir.resolve()
    gold_dir.mkdir(parents=True, exist_ok=True)

    # Generate snapshot ID if not provided (deterministic: use git hash or fail)
    if snapshot_id is None:
        # Deterministic snapshot ID: use git HEAD hash (first 12 chars)
        # If not in git repo, require explicit --snapshot-id
        import subprocess

        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                git_hash = result.stdout.strip()
                snapshot_id = f"gold_{git_hash[:12]}"
            else:
                raise SystemExit(
                    "FAIL: --snapshot-id required when not in git repo (determinism requirement)"
                )
        except (OSError, subprocess.TimeoutExpired, subprocess.SubprocessError):
            raise SystemExit(
                "FAIL: --snapshot-id required when git unavailable (determinism requirement)"
            )

    snapshot_dir = gold_dir / snapshot_id
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    # 1) Repo manifest
    manifest = build_repo_manifest(root, include_hashes=True)
    manifest_path = snapshot_dir / "repo_manifest.json"
    manifest_path.write_text(canonical_dumps(manifest) + "\n", encoding="utf-8", newline="\n")

    # 2) Config hash
    config_hash = _hash_config_files(root)
    config_path = snapshot_dir / "config_hash.txt"
    config_path.write_text(f"{config_hash}\n", encoding="utf-8", newline="\n")

    # 3) Test report
    test_report_path = snapshot_dir / "pytest_report.json"
    if run_tests:
        test_report = _run_pytest_save_report(test_report_path)
        test_exitcode = test_report.get("pytest_exitcode", 1)
        if test_exitcode != 0:
            print(f"[WARN] pytest exited with code {test_exitcode}", file=sys.stderr)
    else:
        test_report = {"status": "skipped"}
        test_report_path.write_text(canonical_dumps(test_report) + "\n", encoding="utf-8", newline="\n")

    # Compute test report hash
    test_report_hash = hashlib.sha256(test_report_path.read_bytes()).hexdigest()

    # 4) Snapshot metadata
    snapshot_meta = {
        "schema": "gold_snapshot_v1",
        "snapshot_id": snapshot_id,
        "git_head": manifest.get("git_head"),
        "git_diff_hash": manifest.get("git_diff_hash"),
        "repo_aggregate_sha256": manifest.get("aggregate_sha256"),
        "config_hash": config_hash,
        "test_report_hash": test_report_hash,
        "pytest_exitcode": test_report.get("pytest_exitcode"),
        "created_at": snapshot_id,  # Use snapshot_id as timestamp proxy
    }

    meta_path = snapshot_dir / "snapshot_meta.json"
    meta_path.write_text(canonical_dumps(snapshot_meta) + "\n", encoding="utf-8", newline="\n")

    return snapshot_meta


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Create gold baseline snapshot")
    ap.add_argument("--snapshot-id", default=None, help="Snapshot ID (default: timestamp)")
    ap.add_argument("--gold-dir", default=None, type=Path, help="Gold directory (default: gold/)")
    ap.add_argument("--skip-tests", action="store_true", help="Skip pytest (faster, less verification)")
    args = ap.parse_args()

    try:
        meta = create_gold_snapshot(
            snapshot_id=args.snapshot_id,
            gold_dir=args.gold_dir,
            run_tests=not args.skip_tests,
        )
        import json
        print(json.dumps(meta, indent=2, sort_keys=True, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
