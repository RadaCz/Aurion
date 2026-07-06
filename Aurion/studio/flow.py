
"""
Studio Flow (single-command)

Goal: one deterministic command to run the whole SaaS Studio story:
  1) intake order
  2) build demo (pipeline)
  3) optionally apply payment
  4) build full (pipeline)
  5) run core verdict checks for demo/full contracts
  6) emit proof

No timestamps.
"""
import os, json
from studio.intake import create_order, confirm_payment
from studio.pipeline import process_all
from aurion.runner import run_contract
from aurion.contract_tools import save_contract
from aurion.tools.proof import create_proof

def _ensure_dir(p):
    os.makedirs(p, exist_ok=True)

def run_flow(workdir, order_id, auto_payment=False, run_dir=None):
    _ensure_dir(workdir)
    # 1) order
    order_path = create_order(workdir, order_id)

    # 2) demo pipeline
    demo_res = process_all(workdir)

    # 3) core verdict for demo (dynamic file_exists)
    c_demo = os.path.join(workdir, f"contract_demo_{order_id}.json")
    save_contract(c_demo, {
        "contract_id": f"studio_flow_demo_{order_id}",
        "goal": "studio flow demo contract",
        "invariants": ["workdir_exists"],
        "validation_set": [f"file_exists:orders/{order_id}.json", "no_timestamps:orders"],
        "success_criteria": [f"file_exists:outputs/{order_id}/demo.json"],
        "forbidden_actions": [],
        "limits": {"max_iterations": 1, "time_budget_sec": 1},
    })
    demo_verdict = run_contract(c_demo, workdir, load_defaults=True)

    # 4) payment + full pipeline
    pay_path = None
    if auto_payment:
        pay_path = confirm_payment(workdir, order_id)
    full_res = process_all(workdir)

    # 5) core verdict for full
    c_full = os.path.join(workdir, f"contract_full_{order_id}.json")
    save_contract(c_full, {
        "contract_id": f"studio_flow_full_{order_id}",
        "goal": "studio flow full contract",
        "invariants": ["workdir_exists"],
        "validation_set": [f"file_exists:payments/{order_id}.json", "no_timestamps:orders"],
        "success_criteria": [f"file_exists:outputs/{order_id}/full.json"],
        "forbidden_actions": [],
        "limits": {"max_iterations": 1, "time_budget_sec": 1},
    })
    full_verdict = run_contract(c_full, workdir, load_defaults=True)

    # 6) proof (optional)
    proof_path = None
    if run_dir is not None:
        tests_summary = {"passed": None, "failed": None, "total": None, "returncode": None}
        proof_path = create_proof(run_dir, c_full, workdir, full_verdict, tests_summary)

    return {
        "order_path": order_path,
        "payment_path": pay_path,
        "demo_pipeline": demo_res,
        "demo_verdict": demo_verdict,
        "full_pipeline": full_res,
        "full_verdict": full_verdict,
        "proof_path": proof_path,
    }
