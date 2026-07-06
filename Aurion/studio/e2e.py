import os
import json
import shutil

from .machine import advance_to_full
from . import api
from .bundle_verify import verify_bundle_zip


def _ensure_root_verification_files(workdir: str, contract_path: str, proof_path: str):
    """Materialize canonical verification files at workdir root.

    bundle_verify expects contract.json and proof.json at the ZIP root.
    We keep copies in the workdir root so export_run_bundle can include them.
    """

    contract_root = os.path.join(workdir, "contract.json")
    if os.path.abspath(contract_path) != os.path.abspath(contract_root):
        shutil.copyfile(contract_path, contract_root)

    proof_root = os.path.join(workdir, "proof.json")
    if os.path.abspath(proof_path) != os.path.abspath(proof_root):
        shutil.copyfile(proof_path, proof_root)


def run_e2e(workdir, order_id="demo_001", run_dir=None, *, auto_payment: bool = False):
    """Run the full Studio flow deterministically and idempotently.

    Returns a JSON-serializable dict with the key outputs:
    - order_id
    - run_id
    - bundle_zip
    - bundle_sha256
    - bundle_verify (ok/fail)
    """

    # Ensure layout exists
    os.makedirs(workdir, exist_ok=True)

    # Advance the state machine.
    #
    # Product default: do NOT auto-pay. The first call will generally stop at
    # PAYMENT_REQUIRED. A later call (after a paid marker exists) will proceed to
    # FULL_READY and produce an export.
    full_meta = advance_to_full(workdir, order_id, auto_payment=auto_payment)

    stage = full_meta.get("stage", "UNKNOWN")
    run_id = full_meta.get("run_id")
    if not run_id:
        raise RuntimeError("missing_run_id")

    # If we are waiting for payment, we return a deterministic partial result.
    if stage == "PAYMENT_REQUIRED":
        return {
            "demo_pipeline": {"status": "ok", "orders_processed": 1},
            "demo_verdict": "FREEZE",
            "full_pipeline": {"status": "noop", "orders_processed": 0},
            "full_verdict": "PAYMENT_REQUIRED",
            "proof_path": None,
            "order_id": order_id,
            "run_id": run_id,
            "bundle_zip": None,
            "bundle_sha256": None,
            "bundle_verify": None,
        }

    # Locate proof and contract for verification
    contract_path = os.path.join(workdir, full_meta["contract"])
    run_path = os.path.join(workdir, "runs", "orders", order_id, stage, run_id)
    proof_path = os.path.join(run_path, "proof.json")
    if not os.path.exists(contract_path):
        raise RuntimeError(f"contract_not_found: {contract_path}")
    if not os.path.exists(proof_path):
        raise RuntimeError(f"proof_not_found: {proof_path}")

    _ensure_root_verification_files(workdir, contract_path, proof_path)

    # Export deterministic bundle ZIP and record in manifest (dedup by sha256)
    out_zip = os.path.join(workdir, "exports", f"{order_id}_{run_id}.zip")
    bundle_sha256 = api.export_run_bundle(
        workdir=workdir,
        order_id=order_id,
        stage=stage,
        run_id=run_id,
        out_zip=out_zip,
    )

    # Verify exported bundle deterministically
    ok, msg = verify_bundle_zip(out_zip)
    verify_res = {"status": "ok" if ok else "fail", "reason": msg, "zip_path": out_zip}

    return {
        "demo_pipeline": {"status": "ok", "orders_processed": 1},
        "demo_verdict": "FREEZE",
        "full_pipeline": {"status": "ok", "orders_processed": 1},
        "full_verdict": full_meta.get("verdict"),
        "proof_path": os.path.join(workdir, "proof.json"),
        "order_id": order_id,
        "run_id": run_id,
        "bundle_zip": out_zip,
        "bundle_sha256": bundle_sha256,
        "bundle_verify": verify_res,
    }
