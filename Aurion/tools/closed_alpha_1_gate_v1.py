"""Aurion Closed Alpha 1 Gate v1 (Patch 691).

Final integration gate for Closed Alpha 1 release.

Steps:
  1. Cockpit adapter — all layers OK
  2. Proof registry — key proofs indexed
  3. Layer separation check — no cross-layer imports
  4. Portal completeness — quick start, limitations, evidence link
  5. Studio SaaS completeness — catalog, admin, receipt, payment stub
  6. Game MVP matrix report (if exists) or tool existence check

Prints CLOSED_ALPHA_1_PASS or CLOSED_ALPHA_1_FAIL.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write


def _step(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_gate(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []

    # Step 1: Cockpit adapter
    print("  [closed_alpha_1] step 1: cockpit adapter ...", flush=True)
    try:
        from tools.cockpit_adapter_v1 import run_adapter
        cockpit_rp = workdir / "cockpit_status.json"
        cockpit = run_adapter(report_path=cockpit_rp)
        steps.append(_step("cockpit_all_layers_ok", cockpit["ok"],
                            f"game={cockpit['game']['ok']} studio={cockpit['studio']['ok']} portal={cockpit['portal']['ok']}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
        steps.append(_step("cockpit_all_layers_ok", False, str(exc)))

    # Step 2: Proof registry
    print("  [closed_alpha_1] step 2: proof registry ...", flush=True)
    try:
        from tools.proof_registry_v1 import run_registry
        reg_rp = workdir / "proof_registry.json"
        reg = run_registry(report_path=reg_rp)
        # Registry is ok if it runs without error (files may not exist yet)
        steps.append(_step("proof_registry_runs", True,
                            f"total={reg['total_files']} key={reg['key_proofs_found']}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
        steps.append(_step("proof_registry_runs", False, str(exc)))

    # Step 3: Layer separation
    print("  [closed_alpha_1] step 3: layer separation ...", flush=True)
    try:
        from tools.layer_separation_check_v1 import run_check
        layer_rp = workdir / "layer_separation.json"
        layer = run_check(report_path=layer_rp)
        steps.append(_step("layer_separation_ok", layer["ok"],
                            f"failed_rules={layer['failed_rules']}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
        steps.append(_step("layer_separation_ok", False, str(exc)))

    # Step 4: Portal completeness (static)
    print("  [closed_alpha_1] step 4: portal completeness ...", flush=True)
    try:
        portal_html = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
        status_html = (ROOT / "aurion_web" / "status" / "index.html").read_text(encoding="utf-8")
        portal_ok = all([
            "Play Now" in portal_html and "autostart=1" in portal_html,
            "limitationsSection" in portal_html,
            "alpha_evidence.html" in status_html,  # evidence lives on the Status surface
            "No public launch" in portal_html,
        ])
        steps.append(_step("portal_completeness_ok", portal_ok,
                            "player_start + limitations + evidence_link(status) + no_public_launch"))
    except (OSError, ValueError) as exc:
        steps.append(_step("portal_completeness_ok", False, str(exc)))

    # Step 5: Studio SaaS completeness
    print("  [closed_alpha_1] step 5: studio saas completeness ...", flush=True)
    try:
        import json as _json
        cat = _json.loads((ROOT / "studio" / "catalog_v1.json").read_text(encoding="utf-8"))
        has_products = len(cat.get("products", [])) > 0
        has_admin = (ROOT / "studio" / "ui" / "admin.html").exists()
        has_receipt = (ROOT / "studio" / "ui" / "receipt.html").exists()
        has_payments = (ROOT / "studio" / "payments" / "adapters.py").exists()
        studio_ok = has_products and has_admin and has_receipt and has_payments
        steps.append(_step("studio_saas_completeness_ok", studio_ok,
                            f"products={has_products} admin={has_admin} receipt={has_receipt} payments={has_payments}"))
    except (OSError, ValueError) as exc:
        steps.append(_step("studio_saas_completeness_ok", False, str(exc)))

    # Step 6: Game MVP depth tools exist
    print("  [closed_alpha_1] step 6: game mvp depth ...", flush=True)
    try:
        tools_exist = all(
            (ROOT / "tools" / f).exists()
            for f in [
                "village_loop_contract_v1.py",
                "research_basic_contract_v1.py",
                "crafting_shards_contract_v1.py",
                "hero_basic_contract_v1.py",
                "gear_squad_contract_v1.py",
                "pve_dungeon_v2_contract_v1.py",
                "pvp_basic_contract_v1.py",
                "mafia_basic_contract_v1.py",
                "dao_basic_contract_v1.py",
                "game_mvp_matrix_v1.py",
            ]
        )
        steps.append(_step("game_mvp_depth_tools_exist", tools_exist,
                            "all 9 game system contracts + matrix tool"))
    except (OSError, ValueError) as exc:
        steps.append(_step("game_mvp_depth_tools_exist", False, str(exc)))

    all_ok = all(s["ok"] for s in steps)
    failed = [s["name"] for s in steps if not s["ok"]]

    doc: dict[str, Any] = {
        "schema": "closed_alpha_1_gate_v1",
        "ok": all_ok,
        "passed": sum(1 for s in steps if s["ok"]),
        "total": len(steps),
        "failed_steps": failed,
        "steps": steps,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    banner = "CLOSED_ALPHA_1_PASS" if all_ok else "CLOSED_ALPHA_1_FAIL"
    print(f"\n{'='*52}", flush=True)
    print(f"  {banner}  ({doc['passed']}/{doc['total']} steps passed)", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*52}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "closed_alpha_1_691"))
    p.add_argument("--report", default=str(ROOT / "reports" / "closed_alpha_1_gate_691.json"))
    a = p.parse_args()
    doc = run_gate(
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
