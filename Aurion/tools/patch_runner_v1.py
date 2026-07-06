"""Patch runner v1 (conservative).

This is a minimal, deterministic patch pipeline designed for the organism.

It supports an intentionally small operation allowlist, focused on ops/ui.
Truth-scoped patches are *not* supported for auto-promotion in v11.

Patch states live in workdir/patch_queue:
  proposed/  -> staged/ -> verified/ -> promoted/ | rejected/

Patch file format (JSON):
{
  "schema": "patch_spec_v1",
  "patch_id": "UI_001_refresh_dedupe",
  "patch_kind": "ui" | "ops" | "truth" ...,
  "input_truth_hash": "<optional>",
  "ops": [
     {"op": "write_text", "path": "ops/...", "content": "...", "encoding": "utf-8"},
     {"op": "write_json", "path": "ops/...", "content": { ... }},
     {"op": "copy_file", "src": "...", "dst": "..."}
  ],
  "verify": {
     "command": ["python", "-m", "aurion.organism", "--verify", "--workdir", "${WORKDIR}"]
  }
}

Operations are applied to a staging sandbox (<workdir>/ops/_staging_tmp).
If verify passes, ops are re-applied to the real workdir and patch is promoted.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.approval import approval_exists


ALLOWED_OPS = {"write_text", "write_json", "copy_file", "delete_path"}


def _read_patch(path: Path) -> Dict[str, Any]:
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(obj, dict) or obj.get("schema") != "patch_spec_v1":
        raise ValueError("invalid patch schema")
    return obj


def _apply_ops(workdir: Path, ops: List[Dict[str, Any]]) -> None:
    for op in ops:
        if not isinstance(op, dict):
            raise ValueError("op must be object")
        kind = str(op.get("op"))
        if kind not in ALLOWED_OPS:
            raise ValueError(f"op not allowed: {kind}")
        rel = str(op.get("path") or "").lstrip("/\\")
        if not rel:
            raise ValueError("missing op.path")
        # Enforce scope: ops/* or ui_cache/* only.
        if not (rel.startswith("ops/") or rel.startswith("ui_cache/")):
            raise ValueError(f"path outside allowed scope: {rel}")
        dst = (Path(workdir) / rel).resolve()
        # Stay within workdir
        if Path(workdir).resolve() not in dst.parents and dst != Path(workdir).resolve():
            raise ValueError(f"path escapes workdir: {rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)

        if kind == "write_text":
            enc = str(op.get("encoding") or "utf-8")
            dst.write_text(str(op.get("content") or ""), encoding=enc)
        elif kind == "write_json":
            dst.write_text(json.dumps(op.get("content"), indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        elif kind == "delete_path":
            if dst.exists() and dst.is_file():
                dst.unlink(missing_ok=True)
        elif kind == "copy_file":
            src_rel = str(op.get("src") or "").lstrip("/\\")
            if not src_rel:
                raise ValueError("missing op.src")
            src = (Path(workdir) / src_rel).resolve()
            if not src.exists():
                raise ValueError(f"src missing: {src_rel}")
            shutil.copyfile(src, dst)


def _run_verify(patch: Dict[str, Any], staging_workdir: Path, repo_root: Path) -> int:
    verify = patch.get("verify") or {}
    cmd = verify.get("command")
    if not cmd:
        # Default to organism verify.
        cmd = [sys.executable, "-m", "aurion.organism", "--verify", "--workdir", "${WORKDIR}"]
    if not isinstance(cmd, list) or not all(isinstance(x, str) for x in cmd):
        raise ValueError("verify.command must be list[str]")
    cmd2 = [x.replace("${WORKDIR}", str(staging_workdir)) for x in cmd]
    return subprocess.run(cmd2, cwd=str(repo_root)).returncode


def process_one(workdir: Path, patch_path: Path) -> int:
    repo_root = Path(__file__).resolve().parents[1]
    patch = _read_patch(patch_path)
    patch_kind = str(patch.get("patch_kind") or "ops").strip().lower()
    patch_id = str(patch.get("patch_id") or "").strip()
    if not patch_id:
        raise ValueError("missing patch_id")

    if patch_kind not in ("ops", "ui"):
        # v1 runner only supports ops/ui; anything else requires explicit approval and is rejected here.
        if not approval_exists(str(workdir), patch_id):
            raise ValueError(f"patch_kind={patch_kind} requires approval ops/approvals/{patch_id}.json")
        raise ValueError(f"patch_kind={patch_kind} not supported by patch_runner_v1 (ops/ui only)")

    ops = patch.get("ops") or []
    if not isinstance(ops, list):
        raise ValueError("patch.ops must be list")

    # Create staging copy of workdir (ops/ui_cache only) to keep it fast.
    staging = Path(tempfile.mkdtemp(prefix="aurion_patch_stage_"))
    try:
        # minimal skeleton
        (staging / "ops").mkdir(parents=True, exist_ok=True)
        (staging / "ui_cache").mkdir(parents=True, exist_ok=True)
        # copy current ops/ui_cache
        for sub in ("ops", "ui_cache"):
            src = workdir / sub
            if src.exists():
                shutil.copytree(src, staging / sub, dirs_exist_ok=True)

        _apply_ops(staging, ops)
        rc = _run_verify(patch, staging, repo_root)
        if rc != 0:
            return 3
        # promote: apply to real workdir
        _apply_ops(workdir, ops)
        return 0
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--patch", required=True, help="Path to patch JSON")
    args = ap.parse_args(argv)
    try:
        return process_one(Path(args.workdir).resolve(), Path(args.patch).resolve())
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print(f"PATCH_RUNNER_FAIL: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())