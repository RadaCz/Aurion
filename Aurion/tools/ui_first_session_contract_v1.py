"""Aurion UI First Session Contract v1.

Purpose
-------
Browserless, deterministic UI-surface audit for the first player session.
This is not a visual/screenshot test. It verifies that the web client contains
stable, player-facing surfaces for the journey proven by the API autoplayer:
start -> village -> build -> feedback -> map -> action -> reports -> next hint.

It does not start a server, does not write game state, does not use network, and
only writes report artifacts when requested by the operator/test.
"""

from __future__ import annotations

import argparse
import html
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SCHEMA = "ui_first_session_contract_v1"
_PASS = "UI_FIRST_SESSION_CONTRACT_PASS"
_FAIL = "UI_FIRST_SESSION_CONTRACT_FAIL"
_POINTS = 10


@dataclass(frozen=True)
class UiContract:
    name: str
    player_step: str
    file: str
    required: tuple[str, ...]
    player_meaning: str


_CONTRACTS: tuple[UiContract, ...] = (
    UiContract(
        "start_surface_exists",
        "start",
        "clients/game_api/web_ui/index.html",
        ("btnStartGuest", "betaStartBtn", "New Game", "Continue"),
        "A new player has an obvious entry point and a returning player can continue.",
    ),
    UiContract(
        "main_player_tabs_exist",
        "navigate",
        "clients/game_api/web_ui/index.html",
        ("tab_map", "tab_village", "tab_inbox", "tab_reports", "tab_more"),
        "The UI exposes the five player-facing surfaces: map, village, quests, reports, more.",
    ),
    UiContract(
        "next_step_panel_exists",
        "read_next_action",
        "clients/game_api/web_ui/index.html",
        ("nextStepPanel", "lastActionReportPanel"),
        "The UI has a dedicated place for next-step guidance and recent action feedback.",
    ),
    UiContract(
        "village_suggested_action_bound",
        "open_village",
        "clients/game_api/web_ui/ui/modules/ui_map.js",
        ("suggested_action", "Build your first Farm", "village-panel-cta"),
        "The village tile can surface a server-provided suggested action and a concrete build CTA.",
    ),
    UiContract(
        "map_tile_action_cta_exists",
        "open_map",
        "clients/game_api/web_ui/ui/modules/ui_map.js",
        ("Scan to reveal targets", "Travel", "data-action", "open-report-url"),
        "A map tile has player actions and a path back to reports/proof after activity.",
    ),
    UiContract(
        "disabled_actions_explain_reason",
        "blocked_action_reason",
        "clients/game_api/web_ui/ui/modules/ui_errors.js",
        ("reason_text", "reason_code", "Action rejected"),
        "Rejected or blocked actions are explained with player-grade reason text instead of silent failure.",
    ),
    UiContract(
        "missing_endpoint_buttons_are_disabled_with_reason",
        "offline_or_missing_feature",
        "clients/game_api/web_ui/ui/modules/ui_boot.js",
        ("disabledReason", "missing_endpoint_or_handler", "Not available"),
        "Unavailable surfaces are disabled with a visible reason rather than acting broken.",
    ),
    UiContract(
        "reports_surface_exists",
        "open_reports",
        "clients/game_api/web_ui/index.html",
        ("reportsList", "reportsOut", "Replay loaded report", "Open Reports"),
        "The player can find action evidence, reports, and replay access from the main UI.",
    ),
    UiContract(
        "reports_next_hint_copy_exists",
        "read_report_next_hint",
        "clients/game_api/web_ui/ui/modules/ui_reports.js",
        ("last_action_report", "what next", "next_hint"),
        "The reports module keeps next-action guidance visible after the player reads feedback.",
    ),
    UiContract(
        "tab_router_knows_reports",
        "navigate_reports",
        "clients/game_api/web_ui/ui/ui_tabs_impl.js",
        ("reports", "village", "map"),
        "The tab router can move the player between village, map, and reports without custom operator steps.",
    ),
)


def _read(rel: str) -> str:
    path = ROOT / rel
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _check(contract: UiContract) -> dict[str, Any]:
    text = _read(contract.file)
    missing = [needle for needle in contract.required if needle not in text]
    ok = bool(text) and not missing
    return {
        "name": contract.name,
        "ok": ok,
        "points": _POINTS if ok else 0,
        "file": contract.file,
        "player_step": contract.player_step,
        "required": list(contract.required),
        "missing": missing,
        "detail": "all required UI markers present" if ok else "missing: " + ", ".join(missing),
        "player_meaning": contract.player_meaning,
    }


def _write_markdown(doc: dict[str, Any], path: Path) -> None:
    lines = [
        "# Aurion UI First Session Contract v1",
        "",
        f"Verdict: `{doc['verdict']}`",
        f"Score: `{doc['ui_first_session_score']}` / 100",
        "",
        "## Checks",
        "",
    ]
    for check in doc["checks"]:
        mark = "PASS" if check["ok"] else "FAIL"
        lines.append(f"- `{mark}` **{check['name']}** — {check['detail']} (+{check['points']})")
        lines.append(f"  - Player meaning: {check['player_meaning']}")
        lines.append(f"  - File: `{check['file']}`")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_html(doc: dict[str, Any], path: Path) -> None:
    rows = []
    for check in doc["checks"]:
        mark = "PASS" if check["ok"] else "FAIL"
        rows.append(
            "<tr>"
            f"<td>{html.escape(check['name'])}</td>"
            f"<td>{html.escape(check['player_step'])}</td>"
            f"<td class='{mark.lower()}'>{mark}</td>"
            f"<td>{html.escape(check['detail'])}</td>"
            f"<td>{html.escape(check['player_meaning'])}</td>"
            f"<td><code>{html.escape(check['file'])}</code></td>"
            "</tr>"
        )
    html_doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Aurion UI First Session Contract</title>
  <style>
    body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 32px; background:#0b1020; color:#e5e7eb; }}
    .card {{ border:1px solid #334155; border-radius:16px; padding:18px; background:#111827; margin-bottom:18px; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border-bottom:1px solid #334155; padding:10px; text-align:left; vertical-align:top; }}
    th {{ color:#93c5fd; }}
    .pass {{ color:#86efac; font-weight:800; }}
    .fail {{ color:#fca5a5; font-weight:800; }}
    code {{ color:#fef3c7; }}
  </style>
</head>
<body>
  <h1>Aurion UI First Session Contract</h1>
  <div class="card">
    <p><b>Verdict:</b> <code>{html.escape(doc['verdict'])}</code></p>
    <p><b>Score:</b> <code>{int(doc['ui_first_session_score'])} / 100</code></p>
  </div>
  <div class="card">
    <table>
      <thead><tr><th>Check</th><th>Player step</th><th>Result</th><th>Evidence</th><th>Player meaning</th><th>File</th></tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
  </div>
</body>
</html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_doc, encoding="utf-8")


def run_contract(*, report_dir: Optional[Path] = None) -> dict[str, Any]:
    checks = [_check(contract) for contract in _CONTRACTS]
    score = sum(int(check["points"]) for check in checks)
    failed = [check["name"] for check in checks if not check["ok"]]
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": not failed and score >= 90,
        "verdict": _PASS if not failed and score >= 90 else _FAIL,
        "ui_first_session_score": score,
        "max_score": 100,
        "failed_checks": failed,
        "required_player_steps": [contract.player_step for contract in _CONTRACTS],
        "checks": checks,
        "determinism": {
            "wall_clock_used_for_truth": False,
            "network": "none",
            "direct_core_state_mutation": False,
        },
    }
    if report_dir is not None:
        out = guard_repo_write(Path(report_dir).resolve())
        out.mkdir(parents=True, exist_ok=True)
        (out / "ui_first_session_contract.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
        _write_markdown(doc, out / "ui_first_session_contract.md")
        _write_html(doc, out / "ui_first_session_contract.html")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion UI First Session Contract v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "ui_first_session_contract"))
    args = parser.parse_args(argv)
    try:
        doc = run_contract(report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({
            "schema": "ui_first_session_contract_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "ui_first_session_score": doc["ui_first_session_score"],
            "failed_checks": doc["failed_checks"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"[UI_FIRST_SESSION_CONTRACT] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
