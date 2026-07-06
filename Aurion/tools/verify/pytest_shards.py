from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence


def _safe_print(msg: str) -> None:
    """Print without crashing if stdout is closed (e.g., CI log truncation / pipe closed)."""
    try:
        print(msg, flush=True)
    except BrokenPipeError:
        # If the output consumer closes early, keep running shards deterministically.
        # Avoid broad except (project rule).
        try:
            sys.stdout.close()
        except OSError:
            pass



@dataclass(frozen=True)
class ShardResult:
    shard_index: int
    nodeids: tuple[str, ...]
    exit_code: int
    log_path: Path


def _run_collect_only(py_exe: str, timeout_sec: float) -> list[str]:
    # Deterministic: capture output, then filter + sort.
    cp = subprocess.run(
        [py_exe, "-m", "pytest", "--collect-only", "-q"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env={**os.environ, "PYTHONHASHSEED": "0"},
        timeout=float(timeout_sec),
    )
    lines = cp.stdout.splitlines()
    nodeids: list[str] = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if "::" in s and not s.startswith("="):
            nodeids.append(s)
    nodeids.sort()
    return nodeids


def _chunk(items: Sequence[str], chunk_size: int) -> list[list[str]]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be >= 1")
    out: list[list[str]] = []
    i = 0
    n = len(items)
    while i < n:
        out.append(list(items[i : i + chunk_size]))
        i += chunk_size
    return out


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _write_text(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _run_shard(py_exe: str, shard_index: int, nodeids: Sequence[str], logs_dir: Path, timeout_sec: float) -> ShardResult:
    _ensure_dir(logs_dir)
    log_path = logs_dir / f"pytest_shard_{shard_index:03d}.log"

    cmd: list[str] = [py_exe, "-m", "pytest", "-q", *nodeids]

    cp = subprocess.run(
        cmd,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env={**os.environ, "PYTHONHASHSEED": "0"},
        timeout=float(timeout_sec),
    )

    _write_text(log_path, cp.stdout)

    return ShardResult(
        shard_index=shard_index,
        nodeids=tuple(nodeids),
        exit_code=int(cp.returncode),
        log_path=log_path,
    )


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Run pytest in deterministic shards (batch mode).")
    ap.add_argument("--python", dest="py_exe", default=sys.executable, help="Python executable to run pytest")
    ap.add_argument("--chunk", "--shard-size", dest="chunk_size", type=int, default=16, help="Nodeids per shard")
    ap.add_argument("--logs", dest="logs_dir", default=".pytest_shards", help="Directory for shard logs")
    ap.add_argument("--from-shard", "--shard-from", dest="from_shard", type=int, default=1, help="Start from shard index (1-based)")
    ap.add_argument("--to-shard", "--shard-to", dest="to_shard", type=int, default=0, help="Stop at shard index (1-based, 0 = all)")
    ap.add_argument("--quiet", action="store_true", help="Reduce console output (still writes per-shard logs)")
    ap.add_argument("--collect-timeout-sec", type=float, default=120.0, help="Timeout for pytest collection")
    ap.add_argument("--shard-timeout-sec", type=float, default=120.0, help="Timeout for each pytest shard")
    return ap.parse_args(list(argv))


def main(argv: Sequence[str]) -> int:
    ns = _parse_args(argv)

    nodeids = _run_collect_only(ns.py_exe, float(ns.collect_timeout_sec))
    if not nodeids:
        _safe_print("No tests collected.")
        return 2

    shards = _chunk(nodeids, ns.chunk_size)
    total_shards = len(shards)

    start = ns.from_shard
    if start < 1:
        raise ValueError("from-shard must be >= 1")

    stop = ns.to_shard if ns.to_shard and ns.to_shard > 0 else total_shards
    if stop < start:
        raise ValueError("to-shard must be >= from-shard")

    logs_dir = Path(ns.logs_dir)

    any_fail = False
    if not ns.quiet:
        _safe_print(f"Collected {len(nodeids)} tests -> {total_shards} shards (chunk={ns.chunk_size}).")
        _safe_print(f"Running shards {start}..{stop} (logs: {logs_dir}).")

    for idx in range(start, stop + 1):
        node_chunk = shards[idx - 1]
        res = _run_shard(ns.py_exe, idx, node_chunk, logs_dir, float(ns.shard_timeout_sec))
        status = "OK" if res.exit_code == 0 else "FAIL"
        if not ns.quiet:
            _safe_print(f"Shard {idx}/{total_shards}: {status} (exit={res.exit_code}) -> {res.log_path}")
        if res.exit_code != 0:
            any_fail = True
            break

    return 1 if any_fail else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
