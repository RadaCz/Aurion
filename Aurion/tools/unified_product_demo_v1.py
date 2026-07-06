"""Aurion Unified Product Demo v1.

Runs both product journeys in sequence and prints AURION_PRODUCT_DEMO_PASS.

Game journey:
  bootstrap -> profile -> village resources -> build -> last_action_report -> map -> travel -> export proof

Studio journey:
  catalog -> create order -> receipt bundle -> advance to DEMO_READY

Portal:
  Portal landing exists with Proofs section
  Proof Hub page exists

Exit codes:
  0 -- AURION_PRODUCT_DEMO_PASS
  1 -- AURION_PRODUCT_DEMO_FAIL (gap documented, not a crash)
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


def _section(title: str) -> None:
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


def _result(label: str, ok: bool, detail: str = "") -> None:
    sym = "[OK]" if ok else "[!!]"
    sep = " -- " if detail else ""
    print(f"  {sym} {label}{sep}{detail}")


def run_demo(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    all_sections: list[dict[str, Any]] = []
    all_failed: list[str] = []

    # ── Game Journey ────────────────────────────────────────────────────────
    _section("GAME JOURNEY -- First 10 Minutes")
    try:
        from tools.first_10_minutes_player_contract_v1 import run_contract as run_game

        game_doc = run_game(
            workdir=workdir / "game",
            report_path=workdir / "game_report.json",
        )
        for c in game_doc["checks"]:
            _result(c["name"], c["ok"], c["detail"])
        game_failed = game_doc["failed_checks"]
        all_failed.extend([f"game/{f}" for f in game_failed])
        all_sections.append({"section": "game", "ok": game_doc["ok"],
                              "player_id": game_doc["player_id"],
                              "failed": game_failed})
        if game_doc["ok"]:
            print(f"\n  -> Game: PASS (player_id={game_doc['player_id']})")
        else:
            print(f"\n  -> Game: FAIL failed={game_failed}")
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        print(f"  [!!] Game contract raised {type(e).__name__}: {e}")
        all_failed.append("game/exception")
        all_sections.append({"section": "game", "ok": False, "error": str(e)})

    # ── Studio Journey ───────────────────────────────────────────────────────
    _section("STUDIO JOURNEY -- First Order")
    try:
        from tools.studio_first_order_contract_v1 import run_contract as run_studio

        studio_doc = run_studio(
            workdir=workdir / "studio",
            report_path=workdir / "studio_report.json",
        )
        for c in studio_doc["checks"]:
            _result(c["name"], c["ok"], c["detail"])
        studio_failed = studio_doc["failed_checks"]
        all_failed.extend([f"studio/{f}" for f in studio_failed])
        all_sections.append({"section": "studio", "ok": studio_doc["ok"],
                              "order_id": studio_doc["order_id"],
                              "order_stage": studio_doc["order_stage"],
                              "failed": studio_failed})
        if studio_doc["ok"]:
            print(f"\n  -> Studio: PASS (order_id={studio_doc['order_id']} stage={studio_doc['order_stage']})")
        else:
            print(f"\n  -> Studio: FAIL failed={studio_failed}")
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        print(f"  [!!] Studio contract raised {type(e).__name__}: {e}")
        all_failed.append("studio/exception")
        all_sections.append({"section": "studio", "ok": False, "error": str(e)})

    # ── Portal ───────────────────────────────────────────────────────────────
    _section("PORTAL -- Proof Hub")
    portal_checks: list[dict[str, Any]] = []
    portal_index = ROOT / "aurion_web" / "index.html"
    portal_proofs = ROOT / "aurion_web" / "status" / "proofs.html"

    pi_ok = portal_index.exists() and 'id="proofsSection"' in portal_index.read_text(encoding="utf-8")
    _result("portal_landing_has_proofs_section", pi_ok)
    portal_checks.append({"name": "portal_landing_has_proofs_section", "ok": pi_ok})

    ph_ok = portal_proofs.exists()
    _result("proof_hub_page_exists", ph_ok, str(portal_proofs.relative_to(ROOT)) if ph_ok else "missing")
    portal_checks.append({"name": "proof_hub_page_exists", "ok": ph_ok})

    portal_failed = [c["name"] for c in portal_checks if not c["ok"]]
    all_failed.extend([f"portal/{f}" for f in portal_failed])
    all_sections.append({"section": "portal", "ok": not portal_failed, "failed": portal_failed})
    if not portal_failed:
        print("\n  -> Portal: PASS")
    else:
        print(f"\n  -> Portal: FAIL failed={portal_failed}")

    # ── Final verdict ────────────────────────────────────────────────────────
    overall_ok = len(all_failed) == 0
    _section("VERDICT")
    if overall_ok:
        print("\n  AURION_PRODUCT_DEMO_PASS")
    else:
        print(f"\n  AURION_PRODUCT_DEMO_FAIL -- {len(all_failed)} check(s) failed:")
        for f in all_failed:
            print(f"    - {f}")
    print()

    doc: dict[str, Any] = {
        "schema": "unified_product_demo_v1",
        "ok": overall_ok,
        "verdict": "AURION_PRODUCT_DEMO_PASS" if overall_ok else "AURION_PRODUCT_DEMO_FAIL",
        "sections": all_sections,
        "failed_checks": all_failed,
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Unified Product Demo v1")
    parser.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "unified_product_demo_v1"))
    parser.add_argument("--report", default=str(ROOT / "reports" / "unified_product_demo_v1.json"))
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        workdir = guard_repo_write(Path(str(args.workdir)).resolve())
        doc = run_demo(workdir=workdir, report_path=report_path)
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"\n[DEMO] EXCEPTION: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
