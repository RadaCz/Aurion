"""Aurion Telegram Game Flow Contract v1 (Patches 761/762/764/766).

The Telegram mini app is an MVP client, not an afterthought. This verifies the
core flow surfaces and handlers are present in the shipped client:

  - index.html exposes: profile, village, map, last action report, export proof,
    mafia, and Portal/Studio links
  - ui_reports.js wires loadLastActionReport + loadExportProof
  - ui_map.js exposes a tile-explain surface
  - ui_errors.js carries readable error states (missing/invalid/blocked/reason)

Static contract over the shipped client; no engine change.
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

_TG = ROOT / "clients" / "telegram_mini_app" / "static"


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_contract(*, report_path: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    index = _TG / "index.html"
    if not index.exists():
        checks.append(_chk("telegram_index_exists", False, "index.html missing"))
        return _finish(checks, report_path)
    checks.append(_chk("telegram_index_exists", True, "OK"))
    html = index.read_text(encoding="utf-8")

    for surface in ("profile", "village", "map", "lastActionReport", "exportProof", "mafia"):
        checks.append(_chk(f"index_has_{surface}", surface in html, f"{surface}={surface in html}"))

    checks.append(_chk("index_links_portal_and_studio",
                       "Portal" in html and "Studio" in html,
                       "both present" if ("Portal" in html and "Studio" in html) else "missing"))

    mods = _TG / "ui" / "modules"
    reports_js = mods / "ui_reports.js"
    if reports_js.exists():
        rsrc = reports_js.read_text(encoding="utf-8")
        checks.append(_chk("reports_js_loadLastActionReport", "loadLastActionReport" in rsrc, "OK"))
        checks.append(_chk("reports_js_loadExportProof", "loadExportProof" in rsrc, "OK"))
    else:
        checks.append(_chk("reports_js_loadLastActionReport", False, "ui_reports.js missing"))
        checks.append(_chk("reports_js_loadExportProof", False, "ui_reports.js missing"))

    map_js = mods / "ui_map.js"
    checks.append(_chk("map_js_has_tile_surface",
                       map_js.exists() and "tile" in map_js.read_text(encoding="utf-8").lower(),
                       "OK" if map_js.exists() else "ui_map.js missing"))

    errors_js = mods / "ui_errors.js"
    if errors_js.exists():
        esrc = errors_js.read_text(encoding="utf-8").lower()
        readable = all(w in esrc for w in ("missing", "invalid", "blocked", "reason"))
        checks.append(_chk("errors_js_has_readable_states", readable,
                            "missing/invalid/blocked/reason present" if readable else "incomplete error states"))
    else:
        checks.append(_chk("errors_js_has_readable_states", False, "ui_errors.js missing"))

    return _finish(checks, report_path)


def _finish(checks: list[dict[str, Any]], report_path: Path) -> dict[str, Any]:
    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "telegram_game_flow_contract_v1",
        "ok": len(failed) == 0,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        report_path=guard_repo_write(Path(ROOT / "reports" / "telegram_game_flow_762.json").resolve())
    )
    print(f"[762] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
