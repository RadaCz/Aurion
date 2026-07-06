"""Aurion UI Runtime Console P1 Repair Gate v1.

Static repair gate for the remaining v34 runtime-browser P1:
`no_console_or_page_errors`.

The Windows runtime flow gate already proved that the scene contract and report
loop were repaired, leaving console/page noise as the only blocker. This gate
verifies the known root cause and diagnostics were repaired without adding game
mechanics:

* /api/game/market/list_offers must return immediately after its 200 response,
  preventing the 200-then-404 double response seen by the browser.
* the runtime flow gate must print the captured console/page/click errors in
  its top-level JSON so the next failure is actionable without manual digging.

Layer: OPS/UI/API hardening. It does not mutate Core/truth/game state.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SCHEMA = "ui_runtime_console_p1_repair_gate_v1"
_PASS = "UI_RUNTIME_CONSOLE_P1_REPAIR_READY"
_NEEDS = "UI_RUNTIME_CONSOLE_P1_REPAIR_NEEDS_P1"
_BLOCKED = "UI_RUNTIME_CONSOLE_P1_REPAIR_BLOCKED"

SERVICE = ROOT / "clients" / "game_api" / "service.py"
MARKET_API_ROUTE = ROOT / "clients" / "game_api" / "market_api_route.py"
RUNTIME_GATE = ROOT / "tools" / "ui_runtime_flow_gate_v1.py"
WEB_CORE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js"
TG_CORE = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "ui_core_impl.js"

_STEP_POINTS: dict[str, int] = {
    "market_list_offers_handler_exists": 12,
    "market_list_offers_returns_after_success": 26,
    "runtime_gate_exports_errors": 20,
    "runtime_gate_prints_errors": 14,
    "unsafe_known_console_writes_guarded_web": 12,
    "unsafe_known_console_writes_guarded_telegram": 8,
    "no_core_or_truth_imports": 8,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required file missing: {path}")
    return path.read_text(encoding="utf-8")


def _suggested_fix(name: str) -> str:
    fixes = {
        "market_list_offers_handler_exists": "Keep /api/game/market/list_offers in market_api_route.py (or service dispatch).",
        "market_list_offers_returns_after_success": "Ensure list_offers 200 response returns immediately (no fall-through 404).",
        "runtime_gate_exports_errors": "Include runtime_errors.console_errors/page_errors/click_errors in ui_runtime_flow_gate_v1 JSON reports.",
        "runtime_gate_prints_errors": "Print runtime_errors in the RUN_UI_RUNTIME_FLOW_GATE top-level JSON output.",
        "unsafe_known_console_writes_guarded_web": "Keep known missing-DOM writes in web ui_core_impl.js guarded before assigning innerText/textContent/innerHTML.",
        "unsafe_known_console_writes_guarded_telegram": "Keep Telegram parity for the same guarded missing-DOM writes.",
        "no_core_or_truth_imports": "This repair gate must stay outside Core/truth/game-state runtime layers.",
    }
    return fixes.get(str(name), "Repair the named runtime-console hardening contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_console_p1_repair(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {
        "market_list_offers_handler_exists",
        "market_list_offers_returns_after_success",
        "runtime_gate_exports_errors",
    }
    if int(score) >= 95 and not failed:
        return _PASS
    if failed & blockers or int(score) < 75:
        return _BLOCKED
    return _NEEDS


def _friction_points(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for step in steps:
        if bool(step.get("ok")):
            continue
        name = str(step.get("name") or "unknown")
        severity = "P0" if classify_console_p1_repair(0, [name]) == _BLOCKED else "P1"
        out.append({
            "severity": severity,
            "surface": "ui_runtime_console_p1_repair",
            "summary": f"Runtime console P1 repair issue: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _market_list_offers_block(*sources: str) -> str:
    marker = 'if path == "/api/game/market/list_offers":'
    for src in sources:
        start = src.find(marker)
        if start < 0:
            continue
        next_marker = src.find('if path == "/api/game/market/accept_offer":', start)
        if next_marker < 0:
            next_marker = src.find('if path == ', start + len(marker))
        return src[start:next_marker if next_marker > start else start + 2500]
    return ""


def run_ui_runtime_console_p1_repair_gate(*, report_dir: Path) -> dict[str, Any]:
    guard_repo_write(Path(report_dir).resolve())
    service = _read(SERVICE)
    market_api = _read(MARKET_API_ROUTE) if MARKET_API_ROUTE.is_file() else ""
    runtime_gate = _read(RUNTIME_GATE)
    web_core = _read(WEB_CORE)
    tg_core = _read(TG_CORE)
    block = _market_list_offers_block(service, market_api)
    success_patterns = (
        r'(?:self|handler)\._send_json\(200, \{"ok": True, "offers": result, "status": status, "limit": limit\}\)',
    )
    return_after_success = any(
        bool(re.search(pat + r"\s*\n\s*return\b", block)) or bool(re.search(pat + r"[\s\S]{0,120}return True", block))
        for pat in success_patterns
    )
    handler_wired = (
        '"/api/game/market/list_offers"' in market_api
        and "handle_market_get_api" in service
    )

    runtime_exports = all(token in runtime_gate for token in (
        '"runtime_errors"', '"console_errors": console_errors[:20]', '"page_errors": page_errors[:20]', '"click_errors": click_errors[:20]'
    ))
    runtime_prints = '"runtime_errors": doc.get("runtime_errors")' in runtime_gate

    known_guard_tokens = (
        'var dungeonOutOk = window.__AURION_$("dungeonOut"); if (dungeonOutOk)',
        'var dungeonOutErr = window.__AURION_$("dungeonOut"); if (dungeonOutErr)',
    )
    web_guarded = all(token in web_core for token in known_guard_tokens)
    tg_guarded = all(token in tg_core for token in known_guard_tokens)

    import_lines = [line.strip() for line in Path(__file__).read_text(encoding="utf-8").splitlines() if line.strip().startswith(("import ", "from "))]
    no_core_truth_runtime_imports = not any(line.startswith("from game.") or line.startswith("import game.") or line.startswith("from clients.game_api.service") or line.startswith("import clients.game_api.service") for line in import_lines)

    steps = [
        _step("market_list_offers_handler_exists", bool(block) and handler_wired, "/api/game/market/list_offers handler is present (market_api_route + service dispatch)."),
        _step("market_list_offers_returns_after_success", return_after_success, "list_offers 200 response returns immediately and cannot fall through to a later 404.", evidence={"handler_excerpt": block[:900]}),
        _step("runtime_gate_exports_errors", runtime_exports, "Runtime flow report includes console/page/click error arrays."),
        _step("runtime_gate_prints_errors", runtime_prints, "RUN_UI_RUNTIME_FLOW_GATE output includes runtime_errors for immediate triage."),
        _step("unsafe_known_console_writes_guarded_web", web_guarded, "Known dungeonOut missing-DOM writes remain guarded in web UI."),
        _step("unsafe_known_console_writes_guarded_telegram", tg_guarded, "Known dungeonOut missing-DOM writes remain guarded in Telegram UI."),
        _step("no_core_or_truth_imports", no_core_truth_runtime_imports, "Repair gate does not import Game/Core truth runtime layers."),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step.get("name")) for step in steps if not step.get("ok")]
    verdict = classify_console_p1_repair(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "console_p1_repair_score": score,
        "failed_steps": failed,
        "steps": steps,
        "friction_points": _friction_points(steps),
        "target_runtime_failed_step": "no_console_or_page_errors",
        "determinism": {
            "core_truth_mutation": False,
            "wall_clock_truth": False,
            "random": False,
            "network": "none in this gate",
        },
        "side_effects": ["reports/ui_runtime_console_p1_repair/*"],
    }
    _write_reports(doc, Path(report_dir))
    return doc


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    safe = guard_repo_write(Path(report_dir).resolve())
    safe.mkdir(parents=True, exist_ok=True)
    (safe / "ui_runtime_console_p1_repair_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    lines = [
        "# Aurion UI Runtime Console P1 Repair Gate v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('console_p1_repair_score')}` / 100",
        "",
        "## Steps",
        "",
    ]
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            mark = "PASS" if step.get("ok") else "FAIL"
            lines.append(f"- `{mark}` **{step.get('name')}** — {step.get('detail')} (+{int(step.get('points') or 0)})")
    lines.extend(["", "## Friction points", ""])
    frictions = doc.get("friction_points") if isinstance(doc.get("friction_points"), list) else []
    if not frictions:
        lines.append("- none")
    for item in frictions:
        if isinstance(item, dict):
            lines.append(f"- `{item.get('severity')}` {item.get('summary')} — {item.get('suggested_fix')}")
    (safe / "ui_runtime_console_p1_repair_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows: list[str] = []
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            cls = "ok" if step.get("ok") else "bad"
            rows.append(
                "<tr>"
                + f"<td class='{cls}'>{html.escape('PASS' if step.get('ok') else 'FAIL')}</td>"
                + f"<td>{html.escape(str(step.get('name') or ''))}</td>"
                + f"<td>{html.escape(str(step.get('detail') or ''))}</td>"
                + f"<td>{int(step.get('points') or 0)}</td>"
                + "</tr>"
            )
    html_doc = (
        "<!doctype html><html><head><meta charset='utf-8'><title>Aurion UI Runtime Console P1 Repair Gate</title>"
        "<style>body{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}.ok{color:#86efac}.bad{color:#fca5a5}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}</style>"
        "</head><body><h1>Aurion UI Runtime Console P1 Repair Gate v1</h1>"
        f"<p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p>"
        f"<p><b>Score:</b> <code>{int(doc.get('console_p1_repair_score') or 0)}/100</code></p>"
        f"<table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        "</body></html>"
    )
    (safe / "ui_runtime_console_p1_repair_gate_v1.html").write_text(html_doc, encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion UI Runtime Console P1 Repair Gate v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "ui_runtime_console_p1_repair"))
    args = parser.parse_args(argv)
    try:
        doc = run_ui_runtime_console_p1_repair_gate(report_dir=Path(str(args.report_dir)))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[UI_RUNTIME_CONSOLE_P1_REPAIR_GATE] ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(f"{doc['verdict']}, score {doc['console_p1_repair_score']}/100")
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
