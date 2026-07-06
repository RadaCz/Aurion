from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export deterministic Studio receipt proof report")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/studio_receipt_proof.json)")
    return p.parse_args()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(65536)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def export_studio_receipt_proof(*, repo_root: Path, work_root: Path) -> Path:
    """Write reports/studio_receipt_proof.json deterministically.

    The proof is intentionally conservative: it checks for the presence of
    key trust indicators in the Studio UI and (if present) compares manifest
    hashes for deliverables.
    """

    studio_ui = repo_root / "clients" / "portal" / "ui" / "ui_studio.js"
    ui_text = _read_text(studio_ui)

    required_markers = [
        "receipt",
        "manifest_hash",
        "download",
        "order_id",
    ]
    missing: List[str] = []
    for m in required_markers:
        if m not in ui_text:
            missing.append(m)

    # Optional deliverable manifest hash match (best effort, deterministic).
    # We only assert match if both files exist.
    manifest_match = False
    manifest_hash = ""
    receipt_hash = ""
    demo_manifest = repo_root / "studio" / "out" / "demo" / "manifest.json"
    receipt = repo_root / "studio" / "out" / "demo" / "receipt.json"
    if demo_manifest.exists() and receipt.exists():
        manifest_hash = _sha256_file(demo_manifest)
        receipt_hash = _sha256_file(receipt)
        # receipt.json itself is not the manifest, so we treat "match" as
        # "receipt contains the manifest hash" if present.
        try:
            r = json.loads(receipt.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            r = None
        if isinstance(r, dict):
            mh = r.get("manifest_hash")
            if isinstance(mh, str) and mh == manifest_hash:
                manifest_match = True

    report: Dict[str, Any] = {
        "schema": "studio_receipt_proof_v1",
        "ui_markers_ok": len(missing) == 0,
        "missing_markers": sorted(missing),
        "deliverable_manifest_present": demo_manifest.exists(),
        "receipt_present": receipt.exists(),
        "manifest_hash": manifest_hash,
        "receipt_hash": receipt_hash,
        "manifest_hash_match": bool(manifest_match),
    }

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out = reports_dir / "studio_receipt_proof.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    export_studio_receipt_proof(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
