"""Aurion deterministic test-matrix runner.

Goals:
  - Deterministic selection: expand globs in sorted order.
  - Deterministic sharding: collect nodeids, sort, then chunk by fixed size.
  - Auditable output: write summary.json and collected_nodeids.sha256.

Design constraints (Aurion project rules):
  - No timestamps, randomness, or implicit filesystem ordering.
  - No blanket exception handling.
  - No silent skips: empty selections are reported explicitly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple


_NODEID_LINE_RE = re.compile(r".+::.+")


@dataclass(frozen=True)
class RunPlan:
    scope: str
    suite: str
    shard_size: int
    shard_from: Optional[int]
    shard_to: Optional[int]
    artifacts_dir: Path
    strict: bool
    collect_timeout_sec: float
    shard_timeout_sec: float


def _load_matrix(matrix_path: Path) -> dict:
    try:
        raw = matrix_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise SystemExit(f"matrix not found: {matrix_path}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"matrix invalid JSON: {matrix_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise SystemExit(f"matrix root must be object: {matrix_path}")
    if "scopes" not in data or not isinstance(data["scopes"], dict):
        raise SystemExit(f"matrix missing 'scopes' object: {matrix_path}")
    return data


def _expand_globs(globs: Sequence[str], repo_root: Path) -> List[Path]:
    out: List[Path] = []
    for g in globs:
        # Use pathlib glob from repo_root, deterministic sort.
        matches = sorted(repo_root.glob(g))
        out.extend(matches)
    # Deduplicate deterministically.
    seen: set[str] = set()
    uniq: List[Path] = []
    for p in sorted(out):
        s = str(p)
        if s not in seen:
            seen.add(s)
            uniq.append(p)
    return uniq


def _sha256_text(text: str) -> str:
    h = hashlib.sha256()
    h.update(text.encode("utf-8"))
    return h.hexdigest()


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _run_collect(py_exe: str, repo_root: Path, paths: Sequence[Path], timeout_sec: float) -> List[str]:
    cmd = [py_exe, "-m", "pytest", "--collect-only", "-q"]
    cmd += [str(p) for p in paths]

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(repo_root),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
            timeout=float(timeout_sec),
        )
    except FileNotFoundError as exc:
        raise SystemExit(f"python executable not found: {py_exe}") from exc

    output = proc.stdout or ""
    if proc.returncode != 0:
        raise SystemExit(f"collect failed (rc={proc.returncode}). output:\n{output}")

    nodeids: List[str] = []
    for line in output.splitlines():
        if _NODEID_LINE_RE.fullmatch(line.strip()):
            nodeids.append(line.strip())
    nodeids = sorted(set(nodeids))
    return nodeids


def _chunk(seq: Sequence[str], size: int) -> List[List[str]]:
    if size <= 0:
        raise ValueError("shard_size must be positive")
    return [list(seq[i : i + size]) for i in range(0, len(seq), size)]


def _select_shard_range(
    shards: Sequence[Sequence[str]], shard_from: Optional[int], shard_to: Optional[int]
) -> Tuple[int, int]:
    if shard_from is None and shard_to is None:
        return 1, len(shards)
    if shard_from is None or shard_to is None:
        raise ValueError("shard_from and shard_to must be provided together")
    if shard_from < 1:
        raise ValueError("shard_from must be >= 1")
    if shard_to < shard_from:
        raise ValueError("shard_to must be >= shard_from")
    if shard_from > len(shards):
        raise ValueError("shard_from out of range")
    if shard_to > len(shards):
        raise ValueError("shard_to out of range")
    return shard_from, shard_to


def _run_pytest_nodeids(
    py_exe: str,
    repo_root: Path,
    nodeids: Sequence[str],
    strict: bool,
    log_path: Path,
    timeout_sec: float,
) -> int:
    cmd = [py_exe, "-m", "pytest", "-q"]
    if strict:
        cmd += ["--maxfail=1"]
    cmd += list(nodeids)

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(repo_root),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
            timeout=float(timeout_sec),
        )
    except FileNotFoundError as exc:
        raise SystemExit(f"python executable not found: {py_exe}") from exc

    _write_text(log_path, proc.stdout or "")
    return proc.returncode


def _python_executable() -> str:
    return sys.executable


def _parse_args(argv: Optional[Sequence[str]] = None) -> RunPlan:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", required=True, choices=["all", "core", "studio", "game", "cross"])
    ap.add_argument(
        "--suite",
        required=True,
        choices=[
            "static",
            "unit",
            "integration",
            "contract",
            "e2e",
            "smoke",
            "regression",
            "performance",
            "soak",
            "chaos",
            "determinism",
            "migration",
            "packaging",
            "ui",
        ],
    )
    ap.add_argument("--shard-size", type=int, default=16)
    ap.add_argument("--shard-from", type=int, default=None)
    ap.add_argument("--shard-to", type=int, default=None)
    ap.add_argument(
        "--artifacts-dir",
        default=".artifacts/test_matrix",
        help="Artifact root dir (no timestamps; deterministic path).",
    )
    ap.add_argument("--strict", action="store_true", default=False)
    ap.add_argument("--collect-timeout-sec", type=float, default=120.0)
    ap.add_argument("--shard-timeout-sec", type=float, default=120.0)

    ns = ap.parse_args(argv)

    artifacts_dir = Path(ns.artifacts_dir).resolve()
    return RunPlan(
        scope=str(ns.scope),
        suite=str(ns.suite),
        shard_size=int(ns.shard_size),
        shard_from=ns.shard_from,
        shard_to=ns.shard_to,
        artifacts_dir=artifacts_dir,
        strict=bool(ns.strict),
        collect_timeout_sec=float(ns.collect_timeout_sec),
        shard_timeout_sec=float(ns.shard_timeout_sec),
    )


def _repo_root_from_here() -> Path:
    # tools/verify/... -> repo root is 2 parents up.
    return Path(__file__).resolve().parents[2]


def _ensure_no_abs_paths(paths: Sequence[Path], repo_root: Path) -> None:
    for p in paths:
        try:
            p.resolve().relative_to(repo_root)
        except ValueError as exc:
            raise SystemExit(f"selection path escapes repo: {p}") from exc


def _suite_globs(matrix: dict, scope: str, suite: str) -> List[str]:
    scopes = matrix.get("scopes", {})
    if scope == "all":
        out: List[str] = []
        for sc in sorted(scopes.keys()):
            suites = scopes.get(sc, {})
            spec = suites.get(suite, {})
            out.extend(spec.get("include_globs", []))
        return out

    if scope not in scopes:
        raise SystemExit(f"unknown scope in matrix: {scope}")
    suites = scopes.get(scope, {})
    if suite not in suites:
        # Suite is explicit absence.
        return []
    spec = suites.get(suite, {})
    globs = spec.get("include_globs", [])
    if not isinstance(globs, list):
        raise SystemExit(f"matrix include_globs must be list: scope={scope} suite={suite}")
    return [str(x) for x in globs]


def main(argv: Optional[Sequence[str]] = None) -> int:
    plan = _parse_args(argv)
    repo_root = _repo_root_from_here()
    matrix_path = repo_root / "tests" / "test_matrix.json"
    matrix = _load_matrix(matrix_path)

    py_exe = _python_executable()

    # Static is non-pytest suite; we only provide a placeholder summary for now.
    if plan.suite == "static":
        out_dir = plan.artifacts_dir / f"{plan.scope}_{plan.suite}"
        out_dir.mkdir(parents=True, exist_ok=True)
        summary = {
            "scope": plan.scope,
            "suite": plan.suite,
            "status": "not_implemented",
            "required_tools": ["ruff", "mypy"],
            "message": "Static lint/types are not wired yet in this repo; implement ruff/mypy gates explicitly.",
        }
        _write_text(out_dir / "summary.json", json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False))
        return 2

    globs = _suite_globs(matrix, plan.scope, plan.suite)
    selected_paths = _expand_globs(globs, repo_root)
    _ensure_no_abs_paths(selected_paths, repo_root)

    out_dir = plan.artifacts_dir / f"{plan.scope}_{plan.suite}"
    out_dir.mkdir(parents=True, exist_ok=True)

    selection_report = {
        "scope": plan.scope,
        "suite": plan.suite,
        "include_globs": globs,
        "selected_paths": [str(p.resolve().relative_to(repo_root)) for p in selected_paths],
    }
    _write_text(out_dir / "selection.json", json.dumps(selection_report, indent=2, sort_keys=True, ensure_ascii=False))

    if not selected_paths:
        summary = {
            "scope": plan.scope,
            "suite": plan.suite,
            "status": "empty_selection",
            "nodeids_total": 0,
            "shards_total": 0,
        }
        _write_text(out_dir / "summary.json", json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False))
        return 0

    nodeids = _run_collect(py_exe, repo_root, selected_paths)
    collected_text = "\n".join(nodeids) + ("\n" if nodeids else "")
    _write_text(out_dir / "collected_nodeids.txt", collected_text)
    _write_text(out_dir / "collected_nodeids.sha256", _sha256_text(collected_text) + "\n")

    shards = _chunk(nodeids, plan.shard_size) if nodeids else []
    shards_total = len(shards)

    try:
        run_from, run_to = _select_shard_range(shards, plan.shard_from, plan.shard_to)
    except ValueError as exc:
        raise SystemExit(f"bad shard range: {exc}") from exc

    shard_results = []
    overall_rc = 0
    for idx in range(run_from, run_to + 1):
        shard = shards[idx - 1]
        log_path = out_dir / f"pytest_shard_{idx:03d}.log"
        rc = _run_pytest_nodeids(py_exe, repo_root, shard, plan.strict, log_path)
        shard_results.append({"shard": idx, "rc": rc, "nodeids": len(shard), "log": log_path.name})
        if rc != 0:
            overall_rc = 1
            if plan.strict:
                break

    summary = {
        "scope": plan.scope,
        "suite": plan.suite,
        "status": "pass" if overall_rc == 0 else "fail",
        "nodeids_total": len(nodeids),
        "shards_total": shards_total,
        "shard_size": plan.shard_size,
        "ran_shards": shard_results,
    }
    _write_text(out_dir / "summary.json", json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False))
    return overall_rc


if __name__ == "__main__":
    raise SystemExit(main())
