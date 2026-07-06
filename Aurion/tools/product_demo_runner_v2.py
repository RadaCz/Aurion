"""Aurion Product Demo Runner v2 (Patch 632).

Runs the full product demo sequence and emits a human-readable report.

Sequence:
  1. Beta Readiness Matrix
  2. Game Journey (First 10 Minutes)
  3. Studio Journey (First Order)
  4. Portal static checks
  5. Export proof static check

Outputs:
  reports/product_demo_632.json  -- machine-readable
  reports/product_demo_632.md    -- human-readable

Exit codes:
  0 -- AURION_PRODUCT_DEMO_PASS
  1 -- AURION_PRODUCT_DEMO_FAIL
  2 -- exception
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_GREEN = "GREEN"
_YELLOW = "YELLOW"
_RED = "RED"
_PASS = "AURION_PRODUCT_DEMO_PASS"
_FAIL = "AURION_PRODUCT_DEMO_FAIL"


def _section(title: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")


def _row(ok: bool, label: str, detail: str = "") -> None:
    sym = "[OK]" if ok else "[!!]"
    sep = " -- " if detail else ""
    print(f"  {sym} {label}{sep}{detail}")


def _run_beta_readiness() -> dict[str, Any]:
    _section("STEP 1 -- Beta Readiness Matrix")
    try:
        from tools.beta_readiness_matrix_v1 import build_matrix
        doc = build_matrix()
        for it in doc["items"]:
            sym = "[OK]" if it["status"] == _GREEN else ("[~~]" if it["status"] == _YELLOW else "[!!]")
            print(f"  {sym} [{it['area']}] {it['name']}")
        c = doc["counts"]
        print(f"\n  -> Matrix: {doc['overall']}  GREEN={c[_GREEN]} YELLOW={c[_YELLOW]} RED={c[_RED]}")
        return {"ok": doc["overall"] == _GREEN, "overall": doc["overall"],
                "counts": c, "total": doc["total"]}
    except (ImportError, OSError, KeyError, TypeError, RuntimeError) as e:
        print(f"  [!!] beta_readiness_matrix raised {type(e).__name__}: {e}")
        return {"ok": False, "error": str(e)}


def _run_game_journey(workdir: Path) -> dict[str, Any]:
    _section("STEP 2 -- Game Journey (First 10 Minutes)")
    try:
        from tools.first_10_minutes_player_contract_v1 import run_contract
        doc = run_contract(workdir=workdir / "game", report_path=workdir / "game_report.json")
        for c in doc["checks"]:
            _row(c["ok"], c["name"], c["detail"])
        ok = doc["ok"]
        print(f"\n  -> Game: {'PASS' if ok else 'FAIL'}  player_id={doc['player_id']}")
        if not ok:
            print(f"     failed={doc['failed_checks']}")
        return {"ok": ok, "player_id": doc["player_id"], "failed": doc["failed_checks"],
                "checks": len(doc["checks"])}
    except (ImportError, OSError, KeyError, TypeError, RuntimeError) as e:
        print(f"  [!!] game contract raised {type(e).__name__}: {e}")
        return {"ok": False, "error": str(e)}


def _run_studio_journey(workdir: Path) -> dict[str, Any]:
    _section("STEP 3 -- Studio Journey (First Order)")
    try:
        from tools.studio_first_order_contract_v1 import run_contract
        doc = run_contract(workdir=workdir / "studio", report_path=workdir / "studio_report.json")
        for c in doc["checks"]:
            _row(c["ok"], c["name"], c["detail"])
        ok = doc["ok"]
        print(f"\n  -> Studio: {'PASS' if ok else 'FAIL'}  order_id={doc['order_id']} stage={doc['order_stage']}")
        if not ok:
            print(f"     failed={doc['failed_checks']}")
        return {"ok": ok, "order_id": doc["order_id"], "order_stage": doc["order_stage"],
                "failed": doc["failed_checks"], "checks": len(doc["checks"])}
    except (ImportError, OSError, KeyError, TypeError, RuntimeError) as e:
        print(f"  [!!] studio contract raised {type(e).__name__}: {e}")
        return {"ok": False, "error": str(e)}


def _run_portal_checks() -> dict[str, Any]:
    _section("STEP 4 -- Portal Static Checks")
    results: list[tuple[str, bool, str]] = []

    portal_index = ROOT / "aurion_web" / "index.html"
    pi_ok = portal_index.exists() and 'id="proofsSection"' in portal_index.read_text(encoding="utf-8")
    results.append(("portal_landing_has_proofs_section", pi_ok, "aurion_web/index.html #proofsSection"))

    proofs_html = ROOT / "aurion_web" / "status" / "proofs.html"
    ph_ok = proofs_html.exists()
    results.append(("proof_hub_page_exists", ph_ok, "aurion_web/status/proofs.html"))

    game_ui = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
    gui_ok = game_ui.exists() and "exportProofPanel" in game_ui.read_text(encoding="utf-8")
    results.append(("game_ui_export_proof_panel", gui_ok, "clients/game_api/web_ui/index.html"))

    tg_ui = ROOT / "clients" / "telegram_mini_app" / "static" / "index.html"
    tg_ok = tg_ui.exists() and "exportProofPanel" in tg_ui.read_text(encoding="utf-8")
    results.append(("telegram_ui_export_proof_panel", tg_ok, "clients/telegram_mini_app/static/index.html"))

    for name, ok, detail in results:
        _row(ok, name, detail)

    failed = [name for name, ok, _ in results if not ok]
    overall_ok = len(failed) == 0
    print(f"\n  -> Portal: {'PASS' if overall_ok else 'FAIL'}")
    return {"ok": overall_ok, "failed": failed, "checks": len(results)}


def _run_export_proof_check() -> dict[str, Any]:
    _section("STEP 5 -- Export Proof Static Check")

    ep_tool = ROOT / "tools" / "export_proof_explanation_contract_v1.py"
    tool_ok = ep_tool.exists()
    _row(tool_ok, "export_proof_contract_exists", str(ep_tool.relative_to(ROOT)))

    receipt = ROOT / "studio" / "ui" / "receipt.html"
    rec_ok = receipt.exists() and "gameExportProofCard" in receipt.read_text(encoding="utf-8")
    _row(rec_ok, "studio_receipt_has_proof_card", "studio/ui/receipt.html#gameExportProofCard")

    service = ROOT / "clients" / "game_api" / "service.py"
    svc_ok = service.exists() and "/api/game/export" in service.read_text(encoding="utf-8")
    _row(svc_ok, "game_export_endpoint_present", "GET /api/game/export in service.py")

    ok = tool_ok and rec_ok and svc_ok
    print(f"\n  -> Export Proof: {'PASS' if ok else 'FAIL'}")
    return {"ok": ok, "checks": 3}


def _write_md(doc: dict[str, Any], path: Path) -> None:
    lines = [
        "# Aurion Product Demo Report v2",
        "",
        f"**Verdict:** {doc['verdict']}",
        f"**Date:** {doc.get('date', 'n/a')}",
        "",
        "## Summary",
        "",
        "| Step | Status | Detail |",
        "|------|--------|--------|",
    ]
    for step in doc["steps"]:
        sym = "OK" if step["ok"] else "FAIL"
        detail = step.get("detail", "")
        lines.append(f"| {step['name']} | {sym} | {detail} |")

    lines += [
        "",
        "## Beta Readiness Matrix",
        "",
    ]
    bm = doc.get("beta_matrix", {})
    c = bm.get("counts", {})
    lines.append(f"Overall: **{bm.get('overall', 'n/a')}** "
                 f"(GREEN={c.get('GREEN', 0)} YELLOW={c.get('YELLOW', 0)} RED={c.get('RED', 0)} "
                 f"total={bm.get('total', 0)})")

    if doc.get("failed_checks"):
        lines += ["", "## Failed Checks", ""]
        for f in doc["failed_checks"]:
            lines.append(f"- {f}")

    lines += ["", "---", f"*{doc['verdict']}*", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def run_demo(*, workdir: Path, json_path: Path, md_path: Path) -> dict[str, Any]:
    import shutil
    from datetime import date

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    steps: list[dict[str, Any]] = []
    all_failed: list[str] = []

    bm = _run_beta_readiness()
    steps.append({"name": "beta_readiness_matrix", "ok": bm["ok"],
                  "detail": f"overall={bm.get('overall', 'err')}"})
    if not bm["ok"]:
        all_failed.append("beta_readiness_matrix")

    game = _run_game_journey(workdir)
    steps.append({"name": "game_journey", "ok": game["ok"],
                  "detail": f"player_id={game.get('player_id', '')} checks={game.get('checks', '?')}"})
    if not game["ok"]:
        all_failed.extend([f"game/{f}" for f in game.get("failed", [])] or ["game/error"])

    studio = _run_studio_journey(workdir)
    steps.append({"name": "studio_journey", "ok": studio["ok"],
                  "detail": f"order_id={studio.get('order_id', '')} stage={studio.get('order_stage', '')}"})
    if not studio["ok"]:
        all_failed.extend([f"studio/{f}" for f in studio.get("failed", [])] or ["studio/error"])

    portal = _run_portal_checks()
    steps.append({"name": "portal_checks", "ok": portal["ok"],
                  "detail": f"checks={portal['checks']}"})
    if not portal["ok"]:
        all_failed.extend([f"portal/{f}" for f in portal.get("failed", [])])

    export = _run_export_proof_check()
    steps.append({"name": "export_proof_check", "ok": export["ok"],
                  "detail": f"checks={export['checks']}"})
    if not export["ok"]:
        all_failed.append("export_proof/static")

    overall_ok = len(all_failed) == 0
    verdict = _PASS if overall_ok else _FAIL

    _section("VERDICT")
    if overall_ok:
        print(f"\n  {_PASS}")
    else:
        print(f"\n  {_FAIL} -- {len(all_failed)} check(s) failed:")
        for f in all_failed:
            print(f"    - {f}")
    print()

    doc: dict[str, Any] = {
        "schema": "product_demo_runner_v2",
        "verdict": verdict,
        "ok": overall_ok,
        "date": str(date.today()),
        "steps": steps,
        "beta_matrix": bm,
        "failed_checks": all_failed,
    }

    safe_json = guard_repo_write(json_path)
    safe_json.parent.mkdir(parents=True, exist_ok=True)
    safe_json.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    safe_md = guard_repo_write(md_path)
    safe_md.parent.mkdir(parents=True, exist_ok=True)
    _write_md(doc, safe_md)

    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Product Demo Runner v2")
    parser.add_argument(
        "--workdir",
        default=str(ROOT.parent / "_aurion_work_root" / "product_demo_runner_v2"),
    )
    parser.add_argument("--json", default=str(ROOT / "reports" / "product_demo_632.json"))
    parser.add_argument("--md", default=str(ROOT / "reports" / "product_demo_632.md"))
    args = parser.parse_args(argv)
    try:
        workdir = guard_repo_write(Path(str(args.workdir)).resolve())
        json_path = guard_repo_write(Path(str(args.json)).resolve())
        md_path = guard_repo_write(Path(str(args.md)).resolve())
        doc = run_demo(workdir=workdir, json_path=json_path, md_path=md_path)
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"\n[DEMO_V2] EXCEPTION: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
