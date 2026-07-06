
"""
Studio State Machine (deterministic)

Stages:
  NEW -> PAYMENT_REQUIRED -> FULL_READY

Writes a run record per stage:
  workdir/runs/orders/<order_id>/<stage>/<run_id>/
    proof.json
    meta.json

run_id is deterministic: sha256(stage + key file hashes)[:16]
"""
import os, json, hashlib
from aurion_core.canonical_json import canonical_dumps
from studio.pipeline import process_all
from studio.intake import create_order, confirm_payment
from aurion.runner import run_contract
from aurion.contract_tools import save_contract
from aurion.tools.proof import create_proof


def _studio_entitlements_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "studio_entitlements.json")


def _set_entitlement_paid(*, workdir: str, order_id: str, paid: bool) -> None:
    """Best-effort entitlement mirror used by tests and HTTP gates.

    Entitlements are runtime-only and deterministic.
    """
    p = _studio_entitlements_path(workdir)
    try:
        if os.path.isfile(p):
            obj = _read_json(p)
        else:
            obj = {}
    except (OSError, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        obj = {}

    if not isinstance(obj, dict):
        obj = {}

    rec = {
        "paid": bool(paid),
        "stage_allowed": ["DEMO_READY", "FULL_READY"] if bool(paid) else ["DEMO_READY"],
    }
    obj[str(order_id)] = rec
    try:
        _write_json(p, obj)
    except OSError:
        return

def _read_json(path):
    # Accept both plain UTF-8 and UTF-8-with-BOM. This matters on Windows,
    # where PowerShell's `Set-Content -Encoding UTF8` often writes a BOM.
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)

def _sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

def _run_id(stage, hashes: dict):
    seed = canonical_dumps({"stage": stage, "hashes": hashes}).encode("utf-8")
    return hashlib.sha256(seed).hexdigest()[:16]

def _order_path(workdir, order_id):
    return os.path.join(workdir, "orders", f"{order_id}.json")

def _payment_path(workdir, order_id):
    return os.path.join(workdir, "payments", f"{order_id}.json")

def _stage_dir(workdir, order_id, stage, run_id):
    return os.path.join(workdir, "runs", "orders", order_id, stage, run_id)

def _load_status(workdir, order_id):
    op = _order_path(workdir, order_id)
    if not os.path.exists(op):
        return None
    return _read_json(op).get("status", "NEW")

def _make_demo_contract(workdir, order_id):
    c_demo = os.path.join(workdir, f"contract_demo_{order_id}.json")
    save_contract(c_demo, {
        "contract_id": f"studio_machine_demo_{order_id}",
        "goal": "studio machine demo contract",
        "invariants": ["workdir_exists"],
        "validation_set": [
            f"file_exists:orders/{order_id}.json",
            "no_timestamps:orders",
            f"no_timestamps:outputs/{order_id}",
            "no_timestamps:payments",
        ],
        "success_criteria": [f"file_exists:outputs/{order_id}/demo.json"],
        "forbidden_actions": [],
        "limits": {"max_iterations": 1, "time_budget_sec": 1},
    })
    return c_demo

def _make_full_contract(workdir, order_id):
    c_full = os.path.join(workdir, f"contract_full_{order_id}.json")
    save_contract(c_full, {
        "contract_id": f"studio_machine_full_{order_id}",
        "goal": "studio machine full contract",
        "invariants": ["workdir_exists"],
        "validation_set": [
            f"file_exists:payments/{order_id}.json",
            "no_timestamps:orders",
            f"no_timestamps:outputs/{order_id}",
            "no_timestamps:payments",
        ],
        "success_criteria": [f"file_exists:outputs/{order_id}/full.json"],
        "forbidden_actions": [],
        "limits": {"max_iterations": 1, "time_budget_sec": 1},
    })
    return c_full

def advance(workdir, order_id, auto_payment=False):
    os.makedirs(workdir, exist_ok=True)

    # Ensure order exists (idempotent)
    create_order(workdir, order_id, overwrite=False)

    status = _load_status(workdir, order_id) or "NEW"

    # Always run pipeline once per advance (pipeline itself is stateful and deterministic)
    pipe = process_all(workdir)

    if status == "NEW":
        # After the demo output exists, the product gate is payment.
        stage = "PAYMENT_REQUIRED"
        contract = _make_demo_contract(workdir, order_id)
        verdict = run_contract(contract, workdir, load_defaults=True)
        key_files = [f"orders/{order_id}.json", f"outputs/{order_id}/demo.json", "audit.json"]
    elif status in ("DEMO_READY", "PAYMENT_REQUIRED"):
        # Full is only permitted once payment exists.
        pay_path = os.path.join(workdir, "payments", f"{order_id}.json")
        if auto_payment and not os.path.exists(pay_path):
            confirm_payment(workdir, order_id, overwrite=False)
            # v225: mirror payment into runtime-only entitlement record
            # so HTTP export/download payment gating stays consistent with
            # studio.machine auto_payment flows used in tests.
            _set_entitlement_paid(workdir=workdir, order_id=order_id, paid=True)
        if not os.path.exists(pay_path):
            stage = "PAYMENT_REQUIRED"
            contract = _make_demo_contract(workdir, order_id)
            verdict = "PAYMENT_REQUIRED"
            key_files = [f"orders/{order_id}.json", f"outputs/{order_id}/demo.json", "audit.json"]
        else:
            stage = "FULL_READY"
            # pipeline again to make full if payment arrived
            pipe = process_all(workdir)
            contract = _make_full_contract(workdir, order_id)
            verdict = run_contract(contract, workdir, load_defaults=True)
            key_files = [f"orders/{order_id}.json", f"payments/{order_id}.json", f"outputs/{order_id}/full.json", "audit.json"]
    else:
        # FULL_READY or other terminal state
        stage = "NOOP"
        contract = _make_full_contract(workdir, order_id)
        verdict = run_contract(contract, workdir, load_defaults=True)
        key_files = [f"orders/{order_id}.json", "audit.json"]

    # Compute deterministic run_id from key file hashes (missing => None)
    hashes = {}
    for rel in key_files:
        p = os.path.join(workdir, rel)
        hashes[rel] = _sha256_file(p) if os.path.exists(p) else None
    rid = _run_id(stage, hashes)

    rdir = _stage_dir(workdir, order_id, stage, rid)
    proof_path = create_proof(rdir, contract, workdir, verdict, {"passed": None, "failed": None, "total": None, "returncode": None}, key_files=key_files)
    meta = {
        "order_id": order_id,
        "stage": stage,
        "run_id": rid,
        "verdict": verdict,
        "pipeline": pipe,
        "contract": os.path.basename(contract),
        "key_files": key_files,
    }
    _write_json(os.path.join(rdir, "meta.json"), meta)

    # v225: Ensure the Studio trust-gate deliverable exists once FULL_READY is reachable.
    if meta.get("stage") == "FULL_READY":
        try:
            from studio.deliverable_trust_files import ensure_demo_deliverable_trust_files

            ensure_demo_deliverable_trust_files(workdir=workdir, order_id=str(order_id), stage="FULL_READY", key_files=key_files)
        except (OSError, ValueError, TypeError, ImportError):
            pass

    return meta


def advance_to_full(workdir, order_id, auto_payment=False, max_steps=3):
    """
    Convenience helper: advance until FULL_READY (or until max_steps reached).
    Uses advance() which is one-step.
    """
    last = None
    for _ in range(max_steps):
        last = advance(workdir, order_id, auto_payment=auto_payment)
        if last.get("stage") == "FULL_READY":
            return last
    return last
