"""Aurion Report Journal UI Contract v1.

Purpose
-------
Browserless, deterministic UI-surface audit for the report/replay/proof
journal after the automated progression proof. This is a static contract: it
verifies that the web/Telegram clients keep a visible home for action reports,
replay-first reading, proof strip, latest-action feedback, and next-step
continuity.

It does not start a server, does not write game state, does not use network,
does not add a daemon, and only writes report artifacts when requested.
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

_SCHEMA = "report_journal_ui_contract_v1"
_PASS = "REPORT_JOURNAL_UI_CONTRACT_PASS"
_FAIL = "REPORT_JOURNAL_UI_CONTRACT_FAIL"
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
        "reports_tab_is_primary_navigation",
        "open_reports",
        "clients/game_api/web_ui/index.html",
        ("tab_reports", "📜 Reports", "data-travian-tab=\"reports\""),
        "Reports are reachable from the primary player navigation, not hidden in developer tools.",
    ),
    UiContract(
        "report_journal_surface_exists",
        "read_action_journal",
        "clients/game_api/web_ui/index.html",
        ("reportsWrap", "reportsList", "reportsOut", "Replay loaded report"),
        "The player has a report journal surface with a list, readable output, and replay entry point.",
    ),
    UiContract(
        "latest_action_feedback_has_home",
        "read_latest_feedback",
        "clients/game_api/web_ui/index.html",
        ("lastActionReportPanel", "exportProofPanel", "nextStepPanel"),
        "The latest action, proof export, and next-step guidance have visible UI homes.",
    ),
    UiContract(
        "proof_strip_summarizes_recent_evidence",
        "read_recent_proof",
        "clients/game_api/web_ui/index.html",
        ("proofStripCard", "proofStripMeta", "proofStripRefresh", "Last battle/dungeon report", "One click → replay-first"),
        "A player can find the last high-value proof without hunting through raw JSON.",
    ),
    UiContract(
        "proof_strip_keeps_next_choice_visible",
        "choose_next_after_report",
        "clients/game_api/web_ui/index.html",
        ("proofStripNext", "proofStripNextMeta", "proofStripNextBtns", "Next step"),
        "After reading a proof/report, the UI keeps the next recommended choice visible.",
    ),
    UiContract(
        "proof_strip_keeps_outcome_visible",
        "understand_outcome",
        "clients/game_api/web_ui/index.html",
        ("proofStripReward", "proofStripRewardMeta", "proofStripHighlights", "Outcome"),
        "The report surface summarizes outcome/reward signals instead of forcing the player to parse raw payloads.",
    ),
    UiContract(
        "replay_panel_is_replay_first",
        "open_replay",
        "clients/game_api/web_ui/index.html",
        ("replayPanel", "replayId", "loadReplay()", "replayOutcomeOverlay", "replayShaBadge", "Hotkeys:"),
        "Replay is a first-class report-reading surface with controls, hash/proof badge, and readable outcome overlay.",
    ),
    UiContract(
        "reports_module_opens_replay_first",
        "report_to_replay",
        "clients/game_api/web_ui/ui/modules/ui_reports.js",
        ("__ui_reports_openReport", "replay_ref", "loadReplay", "replayPanel", "__ui_reports_setReplayOutcome"),
        "Opening a report prefers the replay path when replay evidence exists.",
    ),
    UiContract(
        "map_actions_link_back_to_report_proof",
        "map_action_to_report",
        "clients/game_api/web_ui/ui/modules/ui_map.js",
        ("open-report-url", "Open the report (proof)", "generate proof", "Open Reports"),
        "Map activity has a visible path back to report/proof evidence.",
    ),
    UiContract(
        "telegram_reports_surface_keeps_parity",
        "telegram_report_parity",
        "clients/telegram_mini_app/static/index.html",
        ("tab_reports", "reportsList", "reportsOut", "replayId", "replayOut", "lastActionReportPanel", "exportProofPanel"),
        "Telegram Mini App keeps the same basic report/replay/proof surfaces as the web client.",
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
        "detail": "all required report journal UI markers present" if ok else "missing: " + ", ".join(missing),
        "player_meaning": contract.player_meaning,
    }


def classify_report_journal_ui_verdict(score: int, failed_checks: Sequence[str]) -> str:
    failed = [str(x) for x in failed_checks]
    if int(score) >= 90 and not failed:
        return _PASS
    return _FAIL


def _write_markdown(doc: dict[str, Any], path: Path) -> None:
    lines = [
        "# Aurion Report Journal UI Contract v1",
        "",
        f"Verdict: `{doc['verdict']}`",
        f"Score: `{doc['report_journal_ui_score']}` / 100",
        "",
        "## Player route",
        "",
        "Action → report journal → replay/proof → outcome summary → next choice.",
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
    rows: list[str] = []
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
    out = f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8" /><title>Aurion Report Journal UI Contract</title>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;margin:32px;background:#0b1020;color:#e5e7eb}}
.card{{border:1px solid #334155;border-radius:16px;padding:18px;background:#111827;margin-bottom:18px}}
table{{border-collapse:collapse;width:100%}}th,td{{border-bottom:1px solid #334155;padding:10px;text-align:left;vertical-align:top}}th{{color:#93c5fd}}
.pass{{color:#86efac;font-weight:800}}.fail{{color:#fca5a5;font-weight:800}}code{{color:#fef3c7}}
</style></head>
<body>
<h1>Aurion Report Journal UI Contract</h1>
<div class="card"><p><b>Verdict:</b> <code>{html.escape(doc['verdict'])}</code></p><p><b>Score:</b> <code>{int(doc['report_journal_ui_score'])} / 100</code></p><p><b>Route:</b> Action → Report Journal → Replay/Proof → Outcome → Next Choice</p></div>
<div class="card"><table><thead><tr><th>Check</th><th>Player step</th><th>Result</th><th>Evidence</th><th>Player meaning</th><th>File</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(out, encoding="utf-8")


def run_contract(*, report_dir: Optional[Path] = None) -> dict[str, Any]:
    checks = [_check(contract) for contract in _CONTRACTS]
    score = sum(int(check["points"]) for check in checks)
    failed = [check["name"] for check in checks if not check["ok"]]
    verdict = classify_report_journal_ui_verdict(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "report_journal_ui_score": score,
        "max_score": 100,
        "failed_checks": failed,
        "player_route": ["action", "report_journal", "replay_or_proof", "outcome_summary", "next_choice"],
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
        (out / "report_journal_ui_contract.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
        _write_markdown(doc, out / "report_journal_ui_contract.md")
        _write_html(doc, out / "report_journal_ui_contract.html")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion Report Journal UI Contract v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "report_journal_ui_contract"))
    args = parser.parse_args(argv)
    try:
        doc = run_contract(report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({
            "schema": "report_journal_ui_contract_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "report_journal_ui_score": doc["report_journal_ui_score"],
            "failed_checks": doc["failed_checks"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"[REPORT_JOURNAL_UI_CONTRACT] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
