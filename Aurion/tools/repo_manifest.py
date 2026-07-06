"""Repo manifest generator (deterministic file hashes + git state).

Generates a canonical manifest of the repository state for gold baseline tracking.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _get_git_head(root: Path) -> Optional[str]:
    """Get git HEAD commit hash, or None if not a git repo."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired, subprocess.SubprocessError):
        pass
    return None


def _get_git_diff_hash(root: Path) -> Optional[str]:
    """Get SHA256 of git diff HEAD (uncommitted changes), or None."""
    try:
        result = subprocess.run(
            ["git", "diff", "--binary", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            diff_content = result.stdout
            if diff_content:
                return hashlib.sha256(diff_content.encode("utf-8")).hexdigest()
    except (OSError, subprocess.TimeoutExpired, subprocess.SubprocessError):
        pass
    return None


def _is_ignored(path: Path, root: Path) -> bool:
    """Check if path should be ignored (gitignore patterns, common exclusions)."""
    rel = path.relative_to(root).as_posix()
    # Common exclusions
    ignore_patterns = [
        ".git/",
        ".venv/",
        "__pycache__/",
        "*.pyc",
        ".pytest_cache/",
        "node_modules/",
        ".idea/",
        ".vscode/",
        "*.tmp",
        "*.log",
        "gold/",
        "reports/",
        "game_work",
        "game_work_",
        "studio_work",
        "*.egg-info/",
        "logs/",
        "_tmp_",
        "_tmp_freeze_check/",
    ]
    for pattern in ignore_patterns:
        if pattern.endswith("/") and rel.startswith(pattern):
            return True
        if pattern.startswith("*") and rel.endswith(pattern[1:]):
            return True
        if pattern in rel:
            return True
    return False


def build_repo_manifest(root: Optional[Path] = None, *, include_hashes: bool = True) -> Dict[str, Any]:
    """Build deterministic repo manifest.

    Returns:
        {
            "schema": "repo_manifest_v1",
            "git_head": str | None,
            "git_diff_hash": str | None,
            "file_count": int,
            "total_bytes": int,
            "aggregate_sha256": str,
            "files": List[{"path": str, "sha256": str, "bytes": int}] | None,
        }
    """
    if root is None:
        root = _repo_root()

    root = root.resolve()
    files: List[Dict[str, Any]] = []
    total_bytes = 0

    # Collect files deterministically (sorted traversal)
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        if _is_ignored(p, root):
            continue
        try:
            rel = p.relative_to(root).as_posix()
            size = p.stat().st_size
            sha = _sha256_file(p) if include_hashes else None
            files.append({"path": rel, "sha256": sha, "bytes": size})
            total_bytes += size
        except (OSError, ValueError, TypeError):
            continue

    # Sort files by path for deterministic aggregate hash
    files.sort(key=lambda x: x["path"])

    # Compute aggregate hash from sorted file entries
    if include_hashes:
        agg_lines = [f'{f["path"]}\t{f["sha256"]}\n' for f in files]
        aggregate_sha256 = hashlib.sha256("".join(agg_lines).encode("utf-8")).hexdigest()
    else:
        aggregate_sha256 = None

    git_head = _get_git_head(root)
    git_diff_hash = _get_git_diff_hash(root)

    return {
        "schema": "repo_manifest_v1",
        "git_head": git_head,
        "git_diff_hash": git_diff_hash,
        "file_count": len(files),
        "total_bytes": total_bytes,
        "aggregate_sha256": aggregate_sha256,
        "files": files if include_hashes else None,
    }


def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Generate repo manifest for gold baseline")
    ap.add_argument("--output", default=None, help="Output JSON path (default: stdout)")
    ap.add_argument("--no-hashes", action="store_true", help="Omit file hashes (faster, less detailed)")
    ap.add_argument("--root", default=None, type=Path, help="Repo root (default: auto-detect)")
    args = ap.parse_args(argv)

    root = args.root.resolve() if args.root else None
    manifest = build_repo_manifest(root, include_hashes=not args.no_hashes)

    output_text = canonical_dumps(manifest) + "\n"

    if args.output:
        from aurion_core.path_policy import guard_repo_write
        out_path = guard_repo_write(Path(args.output))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output_text, encoding="utf-8", newline="\n")
        print(f"Manifest written: {out_path}")
    else:
        sys.stdout.write(output_text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
