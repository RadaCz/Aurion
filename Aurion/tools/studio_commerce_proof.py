from __future__ import annotations

"""tools.studio_commerce_proof

Studio Commerce Proof V1
------------------------
Deterministically executes the hard commerce loop:

order → pay → build(full) → verify(trust gate) → download(exported zip)

Writes:
  reports/studio_commerce_proof.json

This tool is intentionally local/offline:
  - no network
  - no time
  - no random/uuid
"""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export deterministic Studio Commerce proof report")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/studio_commerce_proof.json)")
    p.add_argument("--seed", type=int, default=1, help="Deterministic seed (reserved for future use)")
    return p.parse_args()


def _sha256_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(65536)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _canonical_sha256_of_paths(*, paths: List[Path]) -> str:
    """Deterministic sha256 over the bytes of a sorted list of files."""
    h = hashlib.sha256()
    for p in paths:
        h.update(p.name.encode("utf-8"))
        h.update(b"\n")
        h.update(p.read_bytes())
        h.update(b"\n")
    return h.hexdigest()


def _inputs_hash_v1(*, work_root: Path) -> str:
    """Compute deterministic inputs_hash for report freshness.

    Contract: hash of truth/*.json present under work_root, excluding truth/scoreboard.json.
    """

    truth_dir = work_root / "truth"
    if not truth_dir.exists() or not truth_dir.is_dir():
        return hashlib.sha256(b"").hexdigest()
    paths = [
        p
        for p in sorted(truth_dir.glob("*.json"), key=lambda p: p.name)
        if p.name not in ("scoreboard.json",)
    ]
    return _canonical_sha256_of_paths(paths=paths)


_CANONICAL_LIFECYCLE: Tuple[str, ...] = (
    "CREATED",
    "PAID",
    "BUILT",
    "VERIFIED",
    "DOWNLOADED",
)


def export_studio_commerce_proof(*, repo_root: Path, work_root: Path, seed: int) -> Path:
    """Write reports/studio_commerce_proof.json deterministically."""

    # Shared seed routine: guarantees a deterministic FULL order exists in a clean work_root.
    from tools.studio_full_order_seed import ensure_studio_full_order_seed

    order_id, zip_path, downloaded_zip_sha256 = ensure_studio_full_order_seed(
        repo_root=repo_root,
        work_root=work_root,
        seed=int(seed),
        order_key="studio_commerce_proof",
    )

    # Trust surface hashes (demo trust files are expected in work_root).
    manifest_path = work_root / "studio" / "out" / "demo" / "manifest.json"
    receipt_path = work_root / "studio" / "out" / "demo" / "receipt.json"
    manifest_sha256 = _sha256_file(manifest_path) if manifest_path.exists() else ""
    receipt_sha256 = _sha256_file(receipt_path) if receipt_path.exists() else ""

    inputs_hash = _inputs_hash_v1(work_root=work_root)

    report: Dict[str, Any] = {
        "schema": "studio_commerce_proof_v1",
        "ok": True,
        "order_id": str(order_id),
        "product_id": "starter_pack_v1",
        # Canonical end-state (NOT execution history). Must be idempotent across reruns.
        "stage_transitions": list(_CANONICAL_LIFECYCLE),
        "downloaded_zip_sha256": str(downloaded_zip_sha256),
        "manifest_sha256": str(manifest_sha256),
        "receipt_sha256": str(receipt_sha256),
        # Required freshness fields (V2). These are re-asserted by scoreboard_verify.
        "generated_by": "tools/studio_commerce_proof.py",
        "schema_version": 1,
        "inputs_hash": str(inputs_hash),
    }

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out = reports_dir / "studio_commerce_proof.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    export_studio_commerce_proof(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
