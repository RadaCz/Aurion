"""Phase 3: STUDIO_LOCK verification.

Verifies studio intake → order → build → deliver ZIP flow.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

# Ensure repo root on path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio.api import export_run_bundle, list_orders
from studio.e2e import run_e2e
from studio.intake import create_order_from_template


def main() -> int:
    """Verify studio lock: intake → build → deliver."""
    import argparse

    ap = argparse.ArgumentParser(description="Studio lock verification")
    ap.add_argument("--workdir", default=None, help="Workdir (default: deterministic temp)")
    args = ap.parse_args()

    if args.workdir:
        workdir = Path(args.workdir)
        workdir.mkdir(parents=True, exist_ok=True)
        cleanup = False
    else:
        # Deterministic workdir name (not random temp)
        base_temp = Path(tempfile.gettempdir())
        workdir = base_temp / "aurion_studio_phase3_verify"
        workdir.mkdir(parents=True, exist_ok=True)
        cleanup = True

    try:
        # 1) Intake: create order (fail-closed: no fallback)
        order_id = "phase3_test_001"
        template_id = "minimal"  # Use minimal template if available
        try:
            create_order_from_template(workdir, order_id, template_id, {})
        except (OSError, ValueError, TypeError, KeyError) as e:
            print(f"[FAIL] Order creation failed: {e}")
            print("[FAIL] Intake layer validation failed - cannot proceed (fail-closed)")
            return 1

        # 2) Build: run E2E (advances to FULL_READY)
        result = run_e2e(str(workdir), order_id=order_id, auto_payment=True)
        if result.get("full_verdict") != "FREEZE":
            print(f"[FAIL] E2E did not reach FREEZE: {result}")
            return 1

        # 3) Deliver: export ZIP
        if not result.get("bundle_zip"):
            print("[FAIL] No bundle ZIP produced")
            return 1

        zip_path = Path(result["bundle_zip"])
        if not zip_path.exists():
            print(f"[FAIL] ZIP not found: {zip_path}")
            return 1

        run_id = result.get("run_id")
        if not run_id:
            print("[FAIL] No run_id in E2E result")
            return 1

        # 4) Verify ZIP is deterministic (export again and compare SHA256)
        import hashlib

        def _sha256_file(p: Path) -> str:
            h = hashlib.sha256()
            with open(p, "rb") as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    h.update(chunk)
            return h.hexdigest()

        hash1 = _sha256_file(zip_path)
        print(f"[4/5] First export SHA256: {hash1[:16]}...")

        # Export again to different filename (deterministic: same stage/run_id)
        zip_path_2 = zip_path.parent / f"{zip_path.stem}_2{zip_path.suffix}"
        try:
            # Get stage from latest_run (deterministic lookup)
            from studio.api import latest_run

            latest = latest_run(str(workdir), order_id, stage="FULL_READY")
            if not latest:
                print("[FAIL] No FULL_READY run found for determinism check")
                return 1
            stage = latest.get("stage") or "FULL_READY"

            hash2_export = export_run_bundle(
                workdir=str(workdir),
                order_id=order_id,
                stage=stage,
                run_id=run_id,
                out_zip=str(zip_path_2),
            )
            hash2 = _sha256_file(zip_path_2)
            print(f"[5/5] Second export SHA256: {hash2[:16]}...")

            if hash1 != hash2:
                print(f"[FAIL] ZIP exports are not deterministic: hash1={hash1[:16]}... != hash2={hash2[:16]}...")
                return 1

            # Cleanup second ZIP
            zip_path_2.unlink(missing_ok=True)
        except (OSError, ValueError, TypeError, KeyError) as e:
            print(f"[FAIL] Determinism check failed: {e}")
            return 1

        print(f"[OK] Studio lock verified: order={order_id}, zip={zip_path.name}, deterministic={hash1[:16]}...")
        return 0
    finally:
        if cleanup:
            import shutil

            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
