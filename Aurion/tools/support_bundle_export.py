"""Support bundle export (deterministic, ops-safe).

Goal:
  Create a single ZIP artifact containing the minimum forensic material needed
  to debug user reports (logs + key status artifacts), without relying on time,
  randomness, or non-canonical JSON.

This tool is intentionally conservative:
  - It never rewrites existing truth.
  - It only reads from work_root and writes a new artifact under work_root/out.
  - The output filename is deterministic for a given (tick, contents digest).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class SupportBundleResult:
    ok: bool
    bundle_path: Optional[str]
    error: Optional[str]


def _read_bytes(p: Path) -> bytes:
    return p.read_bytes()


def _iter_candidate_files(work_root: Path) -> Iterable[Path]:
    """Yield a deterministic set of files to include.

    Important:
      - All iteration must be sorted.
      - We avoid huge directories by whitelisting.
    """
    aur = work_root / ".aurion"
    # Logs
    logs = aur / "logs"
    if logs.exists():
        for p in sorted(logs.rglob("*.jsonl"), key=lambda x: str(x.as_posix())):
            yield p
        for p in sorted(logs.rglob("*.log"), key=lambda x: str(x.as_posix())):
            yield p
    # Status snapshots
    status = aur / "status"
    if status.exists():
        for name in (
            "nondeterminism_report.json",
            "scoreboard_ship.json",
            "scoreboard_dev.json",
            "game_export_cache.json",
            "pytest_fullrun.junit.xml",
            "pytest_fullrun.summary.txt",
        ):
            p = status / name
            if p.exists() and p.is_file():
                yield p
        # Any additional small status json
        for p in sorted(status.glob("*.json"), key=lambda x: str(x.as_posix())):
            if p.name in {
                "nondeterminism_report.json",
                "scoreboard_ship.json",
                "scoreboard_dev.json",
                "game_export_cache.json",
            }:
                continue
            if p.is_file() and p.stat().st_size <= 2_000_000:
                yield p
    # Reports
    reports = work_root / "reports"
    if reports.exists():
        for p in sorted(reports.rglob("*.json"), key=lambda x: str(x.as_posix())):
            if p.is_file() and p.stat().st_size <= 5_000_000:
                yield p


def _bundle_digest(work_root: Path, tick: int, rel_paths: list[str]) -> str:
    h = hashlib.sha256()
    h.update(str(tick).encode("utf-8"))
    for rp in rel_paths:
        h.update(b"\n")
        h.update(rp.encode("utf-8"))
    return h.hexdigest()[:12]


def export_support_bundle(*, work_root: Path, tick: int) -> SupportBundleResult:
    try:
        work_root = work_root.resolve()
    except (OSError, RuntimeError, ValueError):
        return SupportBundleResult(ok=False, bundle_path=None, error="invalid_work_root")

    if not work_root.exists() or not work_root.is_dir():
        return SupportBundleResult(ok=False, bundle_path=None, error="work_root_not_found")

    # Deterministic file list
    files = list(_iter_candidate_files(work_root))
    rels: list[str] = []
    for p in files:
        try:
            rel = str(p.relative_to(work_root)).replace("\\", "/")
        except ValueError:
            continue
        rels.append(rel)
    rels_sorted = sorted(rels)

    dig = _bundle_digest(work_root, tick, rels_sorted)
    out_dir = work_root / "out"
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return SupportBundleResult(ok=False, bundle_path=None, error="cannot_create_out_dir")

    bundle_name = f"support_bundle_tick_{tick}_d{dig}.zip"
    out_path = out_dir / bundle_name

    # Write ZIP deterministically: sorted filenames, stable metadata.
    try:
        with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # Add a small manifest first
            manifest = {
                "schema": "support_bundle_manifest_v1",
                "tick": tick,
                "digest": dig,
                "files": rels_sorted,
            }
            manifest_bytes = canonical_dumps(manifest).encode("utf-8")
            zi = zipfile.ZipInfo("support_bundle_manifest.json")
            zi.date_time = (1980, 1, 1, 0, 0, 0)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, manifest_bytes)

            # Add files
            for rp in rels_sorted:
                p = (work_root / rp).resolve()
                try:
                    p.relative_to(work_root)
                except ValueError:
                    continue
                if not p.exists() or not p.is_file():
                    continue
                data = _read_bytes(p)
                zi2 = zipfile.ZipInfo(rp)
                zi2.date_time = (1980, 1, 1, 0, 0, 0)
                zi2.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(zi2, data)
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError):
        return SupportBundleResult(ok=False, bundle_path=None, error="zip_write_failed")

    return SupportBundleResult(ok=True, bundle_path=str(out_path), error=None)


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export deterministic support bundle")
    p.add_argument("--work-root", required=True, help="Work root directory")
    p.add_argument("--tick", required=False, default="-1", help="Tick for naming")
    return p.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    ns = _parse_args(argv)
    try:
        tick = int(str(ns.tick))
    except ValueError:
        tick = -1
    res = export_support_bundle(work_root=Path(str(ns.work_root)), tick=tick)
    if not res.ok or res.bundle_path is None:
        payload = {
            "ok": False,
            "schema": "support_bundle_result_v1",
            "error": res.error or "unknown",
        }
        print(canonical_dumps(payload))
        return 2
    payload2 = {
        "ok": True,
        "schema": "support_bundle_result_v1",
        "bundle_path": res.bundle_path,
    }
    print(canonical_dumps(payload2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
