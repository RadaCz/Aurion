from __future__ import annotations

"""tools.studio_full_order_e2e_proof

Studio Full Order E2E Proof V1
------------------------------

Single "golden" proof report for the Studio production lane:

  order → paid → build(full) → verify(trust gate) → download(zip) → hashes

The intent is to provide a stable ship certificate surface similar to the
Game MVP export proofs.

Writes:
  reports/studio_full_order_e2e_proof.json

Determinism constraints:
  - no network
  - no timestamps
  - no randomness
  - canonical JSON serialization
"""

import argparse
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export deterministic Studio full order E2E proof report")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/studio_full_order_e2e_proof.json)")
    p.add_argument("--seed", type=int, default=1, help="Deterministic seed (reserved for future use)")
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


def _canonical_sha256_of_paths(*, paths: List[Path]) -> str:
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


def export_studio_full_order_e2e_proof(*, repo_root: Path, work_root: Path, seed: int) -> Path:
    """Write reports/studio_full_order_e2e_proof.json deterministically."""

    # First step: ensure a deterministic FULL order exists in a clean work_root.
    # This removes the "sometimes missing FULL bundle" footgun.
    from tools.studio_full_order_seed import ensure_studio_full_order_seed
    from tools.studio_trust_gate_proof import verify_studio_trust_gate_v2

    order_id, _zip_path, downloaded_zip_sha256 = ensure_studio_full_order_seed(
        repo_root=repo_root,
        work_root=work_root,
        seed=int(seed),
        # Keep the same key used by commerce proof to avoid duplicating orders across proofs.
        order_key="studio_commerce_proof",
    )

    if str(order_id).strip() == "":
        raise RuntimeError("missing_order_id")

    # Trust gate: must be OK in the current work_root (stronger than commerce report).
    trust_v = verify_studio_trust_gate_v2(work_root=work_root)
    trust_ok = bool(trust_v.get("ok"))

    # Work-root trust surface.
    demo_dir = work_root / "studio" / "out" / "demo"
    manifest_path = demo_dir / "manifest.json"
    receipt_path = demo_dir / "receipt.json"

    manifest_present = manifest_path.is_file()
    receipt_present = receipt_path.is_file()
    manifest_sha256 = _sha256_file(manifest_path) if manifest_present else ""
    receipt_sha256 = _sha256_file(receipt_path) if receipt_present else ""

    # Payment marker (work-root, deterministic). We do not require amount correctness here;
    # only that the paid marker exists for the order.
    payment_path = work_root / "payments" / f"{order_id}.json"
    payment_present = payment_path.is_file()
    payment_sha256 = _sha256_file(payment_path) if payment_present else ""

    # Deliverable zip should exist in work_root and match the expected sha.
    if len(str(downloaded_zip_sha256)) != 64:
        raise RuntimeError("missing_downloaded_zip_sha256")

    # Extract deliverable zip path from studio deliverables listing (canonical interface).
    from studio.deliverables import list_deliverables

    deliverables = list_deliverables(str(work_root))
    bundle_rel: str = ""
    bundle_stage: str = ""
    bundle_sha256_expected: str = ""
    for d in deliverables:
        if not isinstance(d, dict):
            continue
        if d.get("kind") != "bundle":
            continue
        if str(d.get("order_id") or "") != order_id:
            continue
        if str(d.get("stage") or "") != "FULL_READY":
            continue
        zip_rel = d.get("zip")
        sha = d.get("sha256")
        if isinstance(zip_rel, str) and zip_rel.strip() != "" and isinstance(sha, str) and len(sha) == 64:
            bundle_rel = zip_rel
            bundle_stage = "FULL_READY"
            bundle_sha256_expected = sha
            break

    if bundle_rel.strip() == "" or len(bundle_sha256_expected) != 64:
        raise RuntimeError("missing_full_ready_bundle_manifest")

    bundle_path = work_root / Path(bundle_rel)
    if not bundle_path.is_file():
        raise RuntimeError("missing_full_ready_bundle_zip")

    bundle_sha256_actual = _sha256_file(bundle_path)
    bundle_hash_ok = (bundle_sha256_actual == bundle_sha256_expected) and (bundle_sha256_actual == str(downloaded_zip_sha256))

    # Receipt binds manifest sha (if receipt exists). Contract is conservative:
    # we only assert binding if both files exist and receipt contains manifest sha field.
    receipt_binds_manifest = False
    if manifest_present and receipt_present:
        try:
            import json

            r_obj = json.loads(receipt_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            r_obj = None
        if isinstance(r_obj, dict):
            mh = r_obj.get("manifest_sha256")
            if isinstance(mh, str) and mh == manifest_sha256:
                receipt_binds_manifest = True

    ok = (
        trust_ok
        and payment_present
        and manifest_present
        and receipt_present
        and receipt_binds_manifest
        and bundle_hash_ok
    )

    inputs_hash = _inputs_hash_v1(work_root=work_root)

    report: Dict[str, Any] = {
        "schema": "studio_full_order_e2e_proof_v1",
        "ok": bool(ok),
        "order_id": order_id,
        "stage_transitions": list(_CANONICAL_LIFECYCLE),
        "payment_present": bool(payment_present),
        "payment_sha256": str(payment_sha256),
        "trust_gate_ok": bool(trust_ok),
        "manifest_present": bool(manifest_present),
        "receipt_present": bool(receipt_present),
        "manifest_sha256": str(manifest_sha256),
        "receipt_sha256": str(receipt_sha256),
        "receipt_binds_manifest": bool(receipt_binds_manifest),
        "bundle_stage": str(bundle_stage),
        "bundle_path": str(Path(bundle_rel).as_posix()),
        "bundle_sha256_expected": str(bundle_sha256_expected),
        "bundle_sha256_actual": str(bundle_sha256_actual),
        "downloaded_zip_sha256": str(downloaded_zip_sha256),
        "bundle_hash_ok": bool(bundle_hash_ok),
        # Required freshness fields (V2). These are re-asserted by scoreboard_verify.
        "generated_by": "tools/studio_full_order_e2e_proof.py",
        "schema_version": 1,
        "inputs_hash": str(inputs_hash),
    }

    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out = reports_dir / "studio_full_order_e2e_proof.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    export_studio_full_order_e2e_proof(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
