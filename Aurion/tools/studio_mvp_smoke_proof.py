from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps

from studio.machine import advance_to_full


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Bootstrap deterministic Studio demo deliverable in a clean work_root")
    p.add_argument("--work-root", required=True, help="Work root")
    p.add_argument("--seed", type=int, required=True, help="Deterministic seed (used for order_id)")
    return p.parse_args()


def _smoke_order_id(*, seed: int) -> str:
    # Deterministic, stable across runs for the same seed.
    return "studio_smoke_order_v1_seed_" + str(int(seed))


def export_studio_mvp_smoke_proof(*, repo_root: Path, work_root: Path, seed: int) -> Path:
    """Bootstrap a minimal Studio deliverable under work_root and write a smoke report.

    Responsibilities:
      - create demo order
      - auto-pay (sandbox)
      - generate deliverable manifest+receipt under work_root/studio/out/demo
      - verify trust gate PASS
      - write reports/studio_mvp_smoke.json
    """

    deliverable_manifest = work_root / "studio" / "out" / "demo" / "manifest.json"
    stage = "DEMO_READY"
    order_id = ""

    if deliverable_manifest.exists():
        # Idempotent behavior: if a deliverable already exists in this work_root, do not
        # create a new order. Just verify trust gate and report.
        try:
            import json

            m = json.loads(deliverable_manifest.read_text(encoding="utf-8"))
            if isinstance(m, dict):
                oid = m.get("order_id")
                if isinstance(oid, str) and oid:
                    order_id = oid
        except (OSError, ValueError) as e:
            # Back-compat: old deliverables may be unreadable or not JSON.
            # Keep deterministic output: do not include exception strings.
            order_id = ""
    else:
        order_id = _smoke_order_id(seed=seed)

        # This will create payment, set entitlements, and create trust files (machine hook).
        advance_to_full(str(work_root), order_id, auto_payment=True)

    from tools.studio_trust_gate_proof import verify_studio_trust_gate_v2

    verify = verify_studio_trust_gate_v2(work_root=work_root)
    ok = bool(isinstance(verify, dict) and verify.get("ok") is True)
    reason = ""
    if isinstance(verify, dict):
        r = verify.get("reason")
        if isinstance(r, str) and r:
            reason = r

    report: Dict[str, Any] = {
        "schema": "studio_mvp_smoke_v1",
        "ok": bool(ok),
        "seed": int(seed),
        "order_id": str(order_id),
        "stage": str(stage),
        "verify_ok": bool(ok),
        "reason": str(reason),
    }

    out_dir = work_root / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "studio_mvp_smoke.json"
    out.write_text(canonical_dumps(report), encoding="utf-8")
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    export_studio_mvp_smoke_proof(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
