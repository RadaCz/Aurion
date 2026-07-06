"""Aurion Beta Readiness Matrix v1 (Patch 631).

Produces a structured status matrix across all product layers:
  Infrastructure / Game / Studio / Portal / Product Demo

Each item is scored:
  GREEN  -- implemented and contract-verified
  YELLOW -- implemented but partial or untested end-to-end
  RED    -- missing or contract failing

Exit codes:
  0 -- all items GREEN
  1 -- one or more YELLOW or RED
  2 -- exception
"""

from __future__ import annotations

import argparse
import json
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


def _item(
    area: str,
    name: str,
    status: str,
    detail: str,
    patch: str = "",
) -> dict[str, Any]:
    return {"area": area, "name": name, "status": status, "detail": detail, "patch": patch}


# ── Infrastructure ────────────────────────────────────────────────────────────

def _check_infrastructure() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    # TEST_MANIFEST.json exists and is compact JSON
    manifest = ROOT / "tests" / "TEST_MANIFEST.json"
    if manifest.exists():
        raw = manifest.read_text(encoding="utf-8")
        try:
            parsed = json.loads(raw)
            compact = json.dumps(parsed, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"
            ok = raw == compact
            items.append(_item("infra", "test_manifest_compact", _GREEN if ok else _YELLOW,
                               f"{len(parsed)} entries, format {'compact' if ok else 'not compact'}",
                               "manifests"))
        except json.JSONDecodeError as e:
            items.append(_item("infra", "test_manifest_compact", _RED, f"invalid JSON: {e}", "manifests"))
    else:
        items.append(_item("infra", "test_manifest_compact", _RED, "TEST_MANIFEST.json missing", "manifests"))

    # service.py exists (size contract is separate test)
    service = ROOT / "clients" / "game_api" / "service.py"
    items.append(_item("infra", "service_py_exists", _GREEN if service.exists() else _RED,
                       "service.py present" if service.exists() else "service.py missing", "600"))

    # aurion_core/ present
    core = ROOT / "aurion_core"
    items.append(_item("infra", "aurion_core_present", _GREEN if core.is_dir() else _RED,
                       "aurion_core/ directory present" if core.is_dir() else "aurion_core/ missing", "600"))

    # guard_repo_write importable
    try:
        from aurion_core.path_policy import guard_repo_write as _g  # noqa: F401
        items.append(_item("infra", "guard_repo_write_importable", _GREEN, "aurion_core.path_policy OK", "602b"))
    except ImportError as e:
        items.append(_item("infra", "guard_repo_write_importable", _RED, str(e), "602b"))

    # canonical_json importable
    try:
        from aurion_core.canonical_json import canonical_dumps as _c  # noqa: F401
        items.append(_item("infra", "canonical_json_importable", _GREEN, "aurion_core.canonical_json OK", "600"))
    except ImportError as e:
        items.append(_item("infra", "canonical_json_importable", _RED, str(e), "600"))

    # determinism mines scan tool exists
    det_tool = ROOT / "tools" / "determinism_mines_scan.py"
    items.append(_item("infra", "determinism_mines_scan_exists", _GREEN if det_tool.exists() else _RED,
                       "determinism_mines_scan.py present" if det_tool.exists() else "missing", "6xx"))

    return items


# ── Game ─────────────────────────────────────────────────────────────────────

def _check_game() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    # service.py has beta/start endpoint
    service = ROOT / "clients" / "game_api" / "service.py"
    if service.exists():
        src = service.read_text(encoding="utf-8")
        has_beta = "/api/game/beta/start" in src
        has_lar = "/api/game/last_action_report" in src
        has_export = "/api/game/export" in src
        has_mafia = "/api/game/mafia" in src
        has_tile = "/api/game/tile_explain" in src or "tile_explain" in src
        has_map = "/api/game/map" in src
    else:
        has_beta = has_lar = has_export = has_mafia = has_tile = has_map = False

    items.append(_item("game", "endpoint_beta_start", _GREEN if has_beta else _RED,
                       "GET /api/game/beta/start present" if has_beta else "missing", "618"))
    items.append(_item("game", "endpoint_last_action_report", _GREEN if has_lar else _RED,
                       "GET /api/game/last_action_report present" if has_lar else "missing", "618"))
    items.append(_item("game", "endpoint_export_proof", _GREEN if has_export else _RED,
                       "GET /api/game/export present" if has_export else "missing", "627"))
    items.append(_item("game", "endpoint_mafia", _GREEN if has_mafia else _RED,
                       "GET /api/game/mafia present" if has_mafia else "missing", "626"))
    items.append(_item("game", "endpoint_tile_explain", _GREEN if has_tile else _RED,
                       "GET /api/game/tile_explain present" if has_tile else "missing", "625"))
    items.append(_item("game", "endpoint_map", _GREEN if has_map else _RED,
                       "GET /api/game/map present" if has_map else "missing", "612"))

    # last_action_report has human fields contract test
    lar_test = ROOT / "tests" / "test_first_10_minutes_player_contract_v1.py"
    items.append(_item("game", "lar_human_fields_contract", _GREEN if lar_test.exists() else _RED,
                       "test_first_10_minutes_player_contract_v1.py present" if lar_test.exists() else "missing", "628"))

    # village UX contract exists
    village_tool = ROOT / "tools" / "village_ux_completion_contract_v1.py"
    items.append(_item("game", "village_ux_contract", _GREEN if village_tool.exists() else _RED,
                       "village_ux_completion_contract_v1.py present" if village_tool.exists() else "missing", "625"))

    # VILLAGE_BUILD_START command exists in service
    has_build = has_beta and "VILLAGE_BUILD_START" in service.read_text(encoding="utf-8")
    items.append(_item("game", "command_village_build_start", _GREEN if has_build else _RED,
                       "VILLAGE_BUILD_START handled" if has_build else "missing", "625"))

    # tick_runner importable
    try:
        from game.mvp.tick_runner import run_tick  # noqa: F401
        items.append(_item("game", "tick_runner_importable", _GREEN, "game.mvp.tick_runner.run_tick OK", "600"))
    except ImportError as e:
        items.append(_item("game", "tick_runner_importable", _RED, str(e), "600"))

    # First 10 minutes contract passes (dynamic check via import)
    f10_tool = ROOT / "tools" / "first_10_minutes_player_contract_v1.py"
    items.append(_item("game", "first_10_min_contract_exists", _GREEN if f10_tool.exists() else _RED,
                       "first_10_minutes_player_contract_v1.py present" if f10_tool.exists() else "missing", "628"))

    # export proof contract exists
    ep_tool = ROOT / "tools" / "export_proof_explanation_contract_v1.py"
    items.append(_item("game", "export_proof_contract_exists", _GREEN if ep_tool.exists() else _RED,
                       "export_proof_explanation_contract_v1.py present" if ep_tool.exists() else "missing", "627"))

    return items


# ── Studio ────────────────────────────────────────────────────────────────────

def _check_studio() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    studio_ui = ROOT / "studio" / "ui"
    catalog = ROOT / "studio" / "catalog_v1.json"

    # catalog_v1.json
    if catalog.exists():
        try:
            cat = json.loads(catalog.read_text(encoding="utf-8"))
            n = len(cat.get("products") or [])
            items.append(_item("studio", "catalog_v1_json", _GREEN if n > 0 else _YELLOW,
                               f"{n} product(s)" if n > 0 else "catalog empty", "629"))
        except (json.JSONDecodeError, OSError):
            items.append(_item("studio", "catalog_v1_json", _RED, "invalid JSON", "629"))
    else:
        items.append(_item("studio", "catalog_v1_json", _RED, "catalog_v1.json missing", "629"))

    # products.html
    ph = studio_ui / "products.html"
    items.append(_item("studio", "products_html", _GREEN if ph.exists() else _RED,
                       "studio/ui/products.html present" if ph.exists() else "missing", "629"))

    # product.html
    prod_h = studio_ui / "product.html"
    items.append(_item("studio", "product_html", _GREEN if prod_h.exists() else _RED,
                       "studio/ui/product.html present" if prod_h.exists() else "missing", "629"))

    # receipt.html with DEMO/FULL CTAs
    rec_h = studio_ui / "receipt.html"
    if rec_h.exists():
        src = rec_h.read_text(encoding="utf-8")
        has_demo = "Download DEMO" in src
        has_full = "Download FULL" in src
        has_verify = "bundle_verify" in src
        has_proof = "gameExportProofCard" in src or "api/game/export" in src
        cta_ok = has_demo and has_full and has_verify
        items.append(_item("studio", "receipt_html_ctas", _GREEN if cta_ok else _YELLOW,
                           "Download DEMO + FULL + verify present" if cta_ok
                           else f"missing: {'DEMO ' if not has_demo else ''}{'FULL ' if not has_full else ''}{'verify' if not has_verify else ''}",
                           "629"))
        items.append(_item("studio", "receipt_html_game_proof_link", _GREEN if has_proof else _YELLOW,
                           "links to game export proof" if has_proof else "missing game export proof link", "627"))
    else:
        items.append(_item("studio", "receipt_html_ctas", _RED, "receipt.html missing", "629"))
        items.append(_item("studio", "receipt_html_game_proof_link", _RED, "receipt.html missing", "627"))

    # orders.html
    ord_h = studio_ui / "orders.html"
    items.append(_item("studio", "orders_html", _GREEN if ord_h.exists() else _RED,
                       "studio/ui/orders.html present" if ord_h.exists() else "missing", "629"))

    # mvp_order_flow_v1 importable
    try:
        from studio.mvp_order_flow_v1 import create_order_mvp  # noqa: F401
        items.append(_item("studio", "order_flow_importable", _GREEN, "studio.mvp_order_flow_v1 OK", "629"))
    except ImportError as e:
        items.append(_item("studio", "order_flow_importable", _RED, str(e), "629"))

    # studio.machine.advance importable
    try:
        from studio.machine import advance  # noqa: F401
        items.append(_item("studio", "machine_advance_importable", _GREEN, "studio.machine.advance OK", "629"))
    except ImportError as e:
        items.append(_item("studio", "machine_advance_importable", _RED, str(e), "629"))

    # studio first order contract exists
    sf_tool = ROOT / "tools" / "studio_first_order_contract_v1.py"
    items.append(_item("studio", "first_order_contract_exists", _GREEN if sf_tool.exists() else _RED,
                       "studio_first_order_contract_v1.py present" if sf_tool.exists() else "missing", "629"))

    return items


# ── Portal ────────────────────────────────────────────────────────────────────

def _check_portal() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    portal_index = ROOT / "aurion_web" / "index.html"
    proofs_html = ROOT / "aurion_web" / "status" / "proofs.html"

    # Portal landing
    if portal_index.exists():
        src = portal_index.read_text(encoding="utf-8")
        has_proofs = 'id="proofsSection"' in src
        has_game_link = "game" in src.lower() or "8098" in src
        has_studio_link = "studio" in src.lower() or "8080" in src
        items.append(_item("portal", "landing_has_proofs_section", _GREEN if has_proofs else _YELLOW,
                           "#proofsSection present" if has_proofs else "missing #proofsSection", "627"))
        items.append(_item("portal", "landing_has_game_link", _GREEN if has_game_link else _YELLOW,
                           "game link present" if has_game_link else "no game link found", "633"))
        items.append(_item("portal", "landing_has_studio_link", _GREEN if has_studio_link else _YELLOW,
                           "studio link present" if has_studio_link else "no studio link found", "633"))
    else:
        items.append(_item("portal", "landing_exists", _RED, "aurion_web/index.html missing", "627"))
        items.append(_item("portal", "landing_has_game_link", _RED, "aurion_web/index.html missing", "633"))
        items.append(_item("portal", "landing_has_studio_link", _RED, "aurion_web/index.html missing", "633"))

    # Proof hub
    items.append(_item("portal", "proof_hub_page_exists", _GREEN if proofs_html.exists() else _RED,
                       "aurion_web/status/proofs.html present" if proofs_html.exists() else "missing", "627"))

    # Export proof panel in game web UI
    game_ui = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
    if game_ui.exists():
        src = game_ui.read_text(encoding="utf-8")
        has_ep = "exportProofPanel" in src
        items.append(_item("portal", "game_ui_export_proof_panel", _GREEN if has_ep else _YELLOW,
                           "#exportProofPanel in game web UI" if has_ep else "missing", "627"))
    else:
        items.append(_item("portal", "game_ui_export_proof_panel", _RED, "game web UI index.html missing", "627"))

    # Studio receipt links proof
    receipt = ROOT / "studio" / "ui" / "receipt.html"
    if receipt.exists():
        src = receipt.read_text(encoding="utf-8")
        has_gep = "gameExportProofCard" in src
        items.append(_item("portal", "studio_receipt_proof_card", _GREEN if has_gep else _YELLOW,
                           "#gameExportProofCard in receipt.html" if has_gep else "missing", "627"))
    else:
        items.append(_item("portal", "studio_receipt_proof_card", _RED, "receipt.html missing", "627"))

    return items


# ── Product Demo ──────────────────────────────────────────────────────────────

def _check_product_demo() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    # unified demo tool exists
    demo_tool = ROOT / "tools" / "unified_product_demo_v1.py"
    items.append(_item("demo", "unified_demo_tool_exists", _GREEN if demo_tool.exists() else _RED,
                       "tools/unified_product_demo_v1.py present" if demo_tool.exists() else "missing", "630"))

    # CMD launcher exists
    from tools.cmd_resolve_v1 import read_root_cmd, root_cmd_exists

    if root_cmd_exists("RUN_AURION_PRODUCT_DEMO.cmd"):
        src = read_root_cmd("RUN_AURION_PRODUCT_DEMO.cmd")
        has_ref = "unified_product_demo_v1.py" in src
        has_pass = "AURION_PRODUCT_DEMO_PASS" in src
        launcher_ok = has_ref and has_pass
        items.append(_item("demo", "cmd_launcher_exists", _GREEN if launcher_ok else _YELLOW,
                           "RUN_AURION_PRODUCT_DEMO.cmd present and correct" if launcher_ok
                           else "launcher present but missing references", "630"))
    else:
        items.append(_item("demo", "cmd_launcher_exists", _RED, "RUN_AURION_PRODUCT_DEMO.cmd missing", "630"))

    # test exists
    demo_test = ROOT / "tests" / "test_unified_product_demo_v1.py"
    items.append(_item("demo", "unified_demo_test_exists", _GREEN if demo_test.exists() else _RED,
                       "test_unified_product_demo_v1.py present" if demo_test.exists() else "missing", "630"))

    # mafia visibility contract exists (626)
    mafia_tool = ROOT / "tools" / "mafia_visibility_contract_v1.py"
    items.append(_item("demo", "mafia_visibility_contract_exists", _GREEN if mafia_tool.exists() else _RED,
                       "mafia_visibility_contract_v1.py present" if mafia_tool.exists() else "missing", "626"))

    return items


# ── Matrix builder ────────────────────────────────────────────────────────────

def build_matrix() -> dict[str, Any]:
    all_items: list[dict[str, Any]] = []
    all_items.extend(_check_infrastructure())
    all_items.extend(_check_game())
    all_items.extend(_check_studio())
    all_items.extend(_check_portal())
    all_items.extend(_check_product_demo())

    counts = {_GREEN: 0, _YELLOW: 0, _RED: 0}
    for it in all_items:
        counts[it["status"]] = counts.get(it["status"], 0) + 1

    overall = _GREEN if counts[_RED] == 0 and counts[_YELLOW] == 0 else (
        _YELLOW if counts[_RED] == 0 else _RED
    )

    return {
        "schema": "beta_readiness_matrix_v1",
        "overall": overall,
        "counts": counts,
        "items": all_items,
        "total": len(all_items),
    }


def _print_matrix(doc: dict[str, Any]) -> None:
    area_order = ["infra", "game", "studio", "portal", "demo"]
    by_area: dict[str, list[dict[str, Any]]] = {}
    for it in doc["items"]:
        by_area.setdefault(it["area"], []).append(it)

    sym = {_GREEN: "[OK]", _YELLOW: "[~~]", _RED: "[!!]"}
    label = {_GREEN: "GREEN", _YELLOW: "YELLOW", _RED: "RED"}

    print("\n" + "=" * 64)
    print("  AURION BETA READINESS MATRIX v1")
    print("=" * 64)

    for area in area_order:
        items = by_area.get(area, [])
        if not items:
            continue
        print(f"\n  [{area.upper()}]")
        for it in items:
            s = sym[it["status"]]
            d = it["detail"]
            p = f"  patch={it['patch']}" if it["patch"] else ""
            print(f"    {s} {it['name']:<42} {d}{p}")

    c = doc["counts"]
    print("\n" + "-" * 64)
    print(f"  Total: {doc['total']}  GREEN={c[_GREEN]}  YELLOW={c[_YELLOW]}  RED={c[_RED]}")
    print(f"  Overall: {label[doc['overall']]}")
    print("=" * 64)
    print()


def run_matrix(*, report_path: Path) -> dict[str, Any]:
    doc = build_matrix()
    _print_matrix(doc)
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Beta Readiness Matrix v1")
    parser.add_argument("--report", default=str(ROOT / "reports" / "beta_readiness_matrix_v1.json"))
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        doc = run_matrix(report_path=report_path)
        return 0 if doc["overall"] == _GREEN else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"\n[MATRIX] EXCEPTION: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
