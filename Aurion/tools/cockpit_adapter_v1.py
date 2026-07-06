"""Aurion Cockpit Adapter v1 (Patch 681).

Reads status from Game + Studio + Portal layers and produces a unified JSON.
Does NOT start any servers — reads existing reports and static files.

Output schema: cockpit_status_v1
  game:    {reports_ok, key_reports, last_demo_ok}
  studio:  {catalog_ok, ui_pages_ok, admin_exists}
  portal:  {index_ok, proof_hub_ok, quick_start_ok}
  gate:    {game_mvp_matrix_ok, studio_saas_matrix_ok, closed_alpha_ok}
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_REPORTS = ROOT / "reports"


def _read_report(name: str) -> dict[str, Any] | None:
    path = _REPORTS / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"  [cockpit] could not read {name}: {e}", flush=True)
        return None


def _check_game_layer() -> dict[str, Any]:
    reports_ok: list[str] = []
    reports_missing: list[str] = []

    key_reports = [
        "beta_readiness_matrix_v1.json",
        "product_demo_632.json",
        "game_mvp_matrix_650.json",
        "closed_alpha_gate_v1.json",
    ]
    for rname in key_reports:
        r = _read_report(rname)
        if r is not None:
            reports_ok.append(rname)
        else:
            reports_missing.append(rname)

    demo_ok = False
    demo_r = _read_report("product_demo_632.json")
    if demo_r:
        demo_ok = bool(demo_r.get("ok"))

    mvp_ok = False
    mvp_r = _read_report("game_mvp_matrix_650.json")
    if mvp_r:
        mvp_ok = bool(mvp_r.get("ok"))

    return {
        "layer": "game",
        "reports_found": len(reports_ok),
        "reports_missing": reports_missing,
        "last_demo_ok": demo_ok,
        "game_mvp_matrix_ok": mvp_ok,
        "ok": len(reports_missing) == 0,
    }


def _check_studio_layer() -> dict[str, Any]:
    catalog_ok = False
    try:
        cat = json.loads((ROOT / "studio" / "catalog_v1.json").read_text(encoding="utf-8"))
        catalog_ok = len(cat.get("products", [])) > 0
    except (OSError, ValueError) as e:
        print(f"  [cockpit] catalog read failed: {e}", flush=True)

    ui_pages = ["index.html", "products.html", "orders.html", "receipt.html", "admin.html"]
    ui_ok = all((ROOT / "studio" / "ui" / p).exists() for p in ui_pages)
    missing_pages = [p for p in ui_pages if not (ROOT / "studio" / "ui" / p).exists()]

    saas_ok = False
    saas_r = _read_report("studio_saas_matrix_671.json")
    if saas_r:
        saas_ok = bool(saas_r.get("ok"))

    return {
        "layer": "studio",
        "catalog_ok": catalog_ok,
        "ui_pages_ok": ui_ok,
        "missing_pages": missing_pages,
        "admin_exists": (ROOT / "studio" / "ui" / "admin.html").exists(),
        "studio_saas_matrix_ok": saas_ok,
        "ok": catalog_ok and ui_ok,
    }


def _check_portal_layer() -> dict[str, Any]:
    index_ok = (ROOT / "aurion_web" / "index.html").exists()
    proof_hub_ok = (ROOT / "aurion_web" / "status" / "proofs.html").exists()
    status_ok = (ROOT / "aurion_web" / "status" / "index.html").exists()

    index_html = ""
    if index_ok:
        index_html = (ROOT / "aurion_web" / "index.html").read_text(encoding="utf-8")
    # Player-first start: one-click Play Now (autostart), not a dev quick-start.
    quick_start_ok = "Play Now" in index_html and "autostart=1" in index_html
    limitations_ok = "limitationsSection" in index_html

    return {
        "layer": "portal",
        "index_ok": index_ok,
        "proof_hub_ok": proof_hub_ok,
        "status_page_ok": status_ok,
        "quick_start_ok": quick_start_ok,
        "limitations_section_ok": limitations_ok,
        "ok": index_ok and proof_hub_ok and quick_start_ok,
    }


def _check_gates() -> dict[str, Any]:
    closed_alpha_r = _read_report("closed_alpha_gate_v1.json")
    closed_alpha_ok = bool((closed_alpha_r or {}).get("ok"))

    game_mvp_r = _read_report("game_mvp_matrix_650.json")
    game_mvp_ok = bool((game_mvp_r or {}).get("ok"))

    studio_r = _read_report("studio_saas_matrix_671.json")
    studio_ok = bool((studio_r or {}).get("ok"))

    return {
        "closed_alpha_gate_ok": closed_alpha_ok,
        "game_mvp_matrix_ok": game_mvp_ok,
        "studio_saas_matrix_ok": studio_ok,
        "all_gates_green": closed_alpha_ok and game_mvp_ok and studio_ok,
    }


def run_adapter(*, report_path: Path) -> dict[str, Any]:
    game = _check_game_layer()
    studio = _check_studio_layer()
    portal = _check_portal_layer()
    gates = _check_gates()

    all_ok = game["ok"] and studio["ok"] and portal["ok"]

    doc: dict[str, Any] = {
        "schema": "cockpit_status_v1",
        "ok": all_ok,
        "game": game,
        "studio": studio,
        "portal": portal,
        "gates": gates,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"  game: {'OK' if game['ok'] else 'FAIL'}", flush=True)
    print(f"  studio: {'OK' if studio['ok'] else 'FAIL'}", flush=True)
    print(f"  portal: {'OK' if portal['ok'] else 'FAIL'}", flush=True)
    print(f"  gates_green: {gates['all_gates_green']}", flush=True)
    return doc


if __name__ == "__main__":
    doc = run_adapter(
        report_path=guard_repo_write(
            Path(ROOT / "reports" / "cockpit_status_681.json").resolve()
        )
    )
    print("ok=" + str(doc["ok"]))
    sys.exit(0 if doc["ok"] else 1)
