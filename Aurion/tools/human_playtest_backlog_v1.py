"""Aurion Human Playtest Backlog v1.

Purpose
-------
Convert a Human Playtest Triage report into a deterministic implementation
backlog. v18 can classify a filled or blank human packet. v19 turns that
classification into concrete next actions without pretending that missing human
answers are a pass.

This tool is ops/support-only. It does not start a server, does not touch game
state, does not use network, and writes only report artifacts.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SCHEMA = "human_playtest_backlog_v1"
_WAITING = "HUMAN_PLAYTEST_BACKLOG_WAITING_FOR_INPUT"
_P0_READY = "HUMAN_PLAYTEST_BACKLOG_P0_READY"
_P1_READY = "HUMAN_PLAYTEST_BACKLOG_P1_READY"
_CLEAR = "HUMAN_PLAYTEST_BACKLOG_CLEAR_FOR_NEXT_ALPHA_STEP"
_TRIAGE_SCHEMA = "human_playtest_triage_v1"

_SEVERITY_ORDER = {"P0": 0, "P1": 1, "P2": 2}


def _clean(value: Any) -> str:
    return str(value or "").strip()


def load_triage(path: Path) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"triage file not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("triage JSON must be an object")
    if data.get("schema") != _TRIAGE_SCHEMA:
        raise ValueError(f"unsupported triage schema: {data.get('schema')}")
    return data


def _issue_items(triage: dict[str, Any]) -> list[dict[str, str]]:
    grouped = triage.get("issues_by_severity")
    if not isinstance(grouped, dict):
        return []
    items: list[dict[str, str]] = []
    for severity in ("P0", "P1", "P2"):
        raw_items = grouped.get(severity) or []
        if not isinstance(raw_items, list):
            continue
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            items.append(
                {
                    "severity": severity,
                    "surface": _clean(raw.get("surface")) or "other",
                    "summary": _clean(raw.get("summary")),
                    "evidence": _clean(raw.get("evidence")),
                    "suggested_fix": _clean(raw.get("suggested_fix")),
                }
            )
    return sorted(items, key=lambda i: (_SEVERITY_ORDER.get(i["severity"], 99), i["surface"], i["summary"]))


def _acceptance_criteria(issue: dict[str, str]) -> list[str]:
    surface = issue.get("surface", "other")
    severity = issue.get("severity", "P2")
    criteria = [
        "Re-run the filled human playtest triage and confirm the same issue is absent or downgraded.",
        "Keep first-session, second-loop, 30-minute progression, and report/replay gates green.",
        "Do not add token/NFT/DAO treasury/monetization, daemon, or Core truth-state rewrite.",
    ]
    if surface in {"report", "replay", "proof"}:
        criteria.append("Report Journal / replay / proof discoverability evidence remains visible and test-covered.")
    elif surface == "map":
        criteria.append("Map surface still exposes a clear next action and report/proof path after the fix.")
    elif surface == "village":
        criteria.append("Village surface still exposes resources, suggested action, and readable after-action feedback.")
    elif surface == "copy":
        criteria.append("Player-facing summary/next_hint contain no raw command token or generic submitted wording.")
    elif surface == "motivation":
        criteria.append("Manual replay notes must show the player knew what to do next after the repaired point.")
    else:
        criteria.append("Affected UI/API surface has a specific regression test or contract check before merge.")
    if severity == "P0":
        criteria.append("No P0 issue may be left open before any new feature patch starts.")
    return criteria


def _backlog_item(issue: dict[str, str], index: int) -> dict[str, Any]:
    severity = issue["severity"]
    title = issue["summary"] or f"{severity} human playtest issue {index}"
    return {
        "id": f"HUMAN-{severity}-{index:03d}",
        "severity": severity,
        "surface": issue["surface"],
        "title": title,
        "evidence": issue["evidence"],
        "suggested_fix": issue["suggested_fix"],
        "patch_policy": "Fix P0/P1 only before adding systems; P2 stays queued unless the fix is adjacent.",
        "acceptance_criteria": _acceptance_criteria(issue),
    }


def build_backlog(triage: dict[str, Any]) -> dict[str, Any]:
    missing = triage.get("missing_answers") if isinstance(triage.get("missing_answers"), list) else []
    issues = _issue_items(triage)
    p0 = [i for i in issues if i["severity"] == "P0"]
    p1 = [i for i in issues if i["severity"] == "P1"]
    p2 = [i for i in issues if i["severity"] == "P2"]

    if missing or triage.get("verdict") == "HUMAN_PLAYTEST_TRIAGE_INCOMPLETE":
        verdict = _WAITING
        implementation_mode = "WAIT_FOR_FILLED_MANUAL_PACKET"
        ready_for_feature_work = False
        backlog: list[dict[str, Any]] = []
        next_actions = [
            "Run `/game/` in a clean browser through local/ngrok as a human player.",
            "Fill reports/manual_playtest_packet/manual_playtest_answers_template.json or manual_playtest_notes.md.",
            "Run RUN_HUMAN_PLAYTEST_TRIAGE.cmd against the filled answers.",
            "Run this backlog tool again and fix only P0/P1 items first.",
        ]
    elif p0:
        verdict = _P0_READY
        implementation_mode = "FIX_P0_ONLY"
        ready_for_feature_work = False
        backlog = [_backlog_item(issue, idx + 1) for idx, issue in enumerate(p0)]
        next_actions = ["Create one focused patch for the first P0 item.", "Re-run human triage and all closed-alpha automation phases before touching P1/P2."]
    elif p1:
        verdict = _P1_READY
        implementation_mode = "FIX_P1_POLISH"
        ready_for_feature_work = False
        backlog = [_backlog_item(issue, idx + 1) for idx, issue in enumerate(p1)]
        next_actions = ["Create a small first-10-minutes polish patch for P1 clarity issues.", "Leave P2 items queued unless they are adjacent to the same files."]
    else:
        verdict = _CLEAR
        implementation_mode = "ALLOW_NEXT_ALPHA_STEP"
        ready_for_feature_work = True
        backlog = [_backlog_item(issue, idx + 1) for idx, issue in enumerate(p2)]
        next_actions = ["Proceed to the next alpha hardening step; do not start monetization or Web3 work."]

    return {
        "schema": _SCHEMA,
        "ok": True,
        "verdict": verdict,
        "implementation_mode": implementation_mode,
        "ready_for_feature_work": ready_for_feature_work,
        "triage_source_verdict": _clean(triage.get("verdict")),
        "missing_answers": [_clean(x) for x in missing],
        "counts": {"P0": len(p0), "P1": len(p1), "P2": len(p2), "backlog": len(backlog)},
        "backlog": backlog,
        "queued_p2": [_backlog_item(issue, idx + 1) for idx, issue in enumerate(p2)] if (p0 or p1) else [],
        "next_actions": next_actions,
        "guardrails": [
            "No token, NFT, DAO treasury, monetization, daemon, or Core truth-state rewrite.",
            "Do not grow service.py or tick_runner.py unless the patch explicitly proves necessity.",
            "Runtime/test/log evidence has priority over roadmap text.",
            "Human clarity issues must be traced to P0/P1/P2, not hidden in generic notes.",
        ],
        "determinism": {
            "wall_clock_used_for_truth": False,
            "network": "none",
            "direct_core_state_mutation": False,
            "random": False,
        },
    }


def _markdown(doc: dict[str, Any]) -> str:
    lines = [
        "# Aurion Human Playtest Backlog v1",
        "",
        f"Verdict: `{doc['verdict']}`",
        f"Implementation mode: `{doc['implementation_mode']}`",
        f"Ready for feature work: `{doc['ready_for_feature_work']}`",
        "",
        "## Next actions",
        "",
    ]
    for action in doc["next_actions"]:
        lines.append(f"- {action}")
    lines.extend(["", "## Backlog", ""])
    if not doc["backlog"]:
        lines.append("- none")
    else:
        for item in doc["backlog"]:
            lines.append(f"### {item['id']} — {item['title']}")
            lines.append(f"- severity: `{item['severity']}`")
            lines.append(f"- surface: `{item['surface']}`")
            if item.get("evidence"):
                lines.append(f"- evidence: {item['evidence']}")
            if item.get("suggested_fix"):
                lines.append(f"- suggested_fix: {item['suggested_fix']}")
            lines.append("- acceptance:")
            for criterion in item["acceptance_criteria"]:
                lines.append(f"  - {criterion}")
            lines.append("")
    if doc.get("queued_p2"):
        lines.extend(["", "## Queued P2", ""])
        for item in doc["queued_p2"]:
            lines.append(f"- {item['id']}: {item['title']} [{item['surface']}]")
    lines.extend(["", "## Guardrails", ""])
    for rule in doc["guardrails"]:
        lines.append(f"- {rule}")
    if doc.get("missing_answers"):
        lines.extend(["", "## Missing human answers", ""])
        for qid in doc["missing_answers"]:
            lines.append(f"- {qid}")
    return "\n".join(lines) + "\n"


def _html(doc: dict[str, Any]) -> str:
    if doc["backlog"]:
        rows = "".join(
            "<tr>"
            f"<td><code>{html.escape(item['id'])}</code></td>"
            f"<td>{html.escape(item['severity'])}</td>"
            f"<td>{html.escape(item['surface'])}</td>"
            f"<td>{html.escape(item['title'])}</td>"
            f"<td>{html.escape('; '.join(item['acceptance_criteria']))}</td>"
            "</tr>"
            for item in doc["backlog"]
        )
    else:
        rows = "<tr><td colspan='5'>none</td></tr>"
    actions = "".join(f"<li>{html.escape(a)}</li>" for a in doc["next_actions"])
    missing = ", ".join(doc.get("missing_answers") or []) or "none"
    return f"""<!doctype html>
<html lang=\"en\"><head><meta charset=\"utf-8\" /><title>Aurion Human Playtest Backlog</title>
<style>body{{font-family:system-ui;margin:32px;background:#0b1020;color:#e5e7eb}}.card{{border:1px solid #334155;border-radius:16px;padding:18px;background:#111827;margin-bottom:18px}}table{{border-collapse:collapse;width:100%}}th,td{{border-bottom:1px solid #334155;padding:10px;text-align:left;vertical-align:top}}th{{color:#93c5fd}}code{{color:#fef3c7}}</style></head>
<body>
<h1>Aurion Human Playtest Backlog</h1>
<div class=\"card\"><p><b>Verdict:</b> <code>{html.escape(doc['verdict'])}</code></p><p><b>Implementation mode:</b> <code>{html.escape(doc['implementation_mode'])}</code></p><p><b>Ready for feature work:</b> <code>{html.escape(str(doc['ready_for_feature_work']))}</code></p><p><b>Missing answers:</b> {html.escape(missing)}</p></div>
<div class=\"card\"><h2>Next actions</h2><ol>{actions}</ol></div>
<div class=\"card\"><table><thead><tr><th>ID</th><th>Severity</th><th>Surface</th><th>Title</th><th>Acceptance criteria</th></tr></thead><tbody>{rows}</tbody></table></div>
</body></html>
"""


def write_backlog(*, triage_path: Path, report_dir: Path) -> dict[str, Any]:
    out = guard_repo_write(Path(report_dir).resolve())
    out.mkdir(parents=True, exist_ok=True)
    doc = build_backlog(load_triage(Path(triage_path)))
    (out / "human_playtest_backlog.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    (out / "human_playtest_backlog.md").write_text(_markdown(doc), encoding="utf-8")
    (out / "human_playtest_backlog.html").write_text(_html(doc), encoding="utf-8")
    (out / "human_playtest_backlog_latest.md").write_text(_markdown(doc), encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Build a deterministic backlog from Aurion human playtest triage")
    parser.add_argument("--triage", default=str(ROOT / "reports" / "human_playtest_triage" / "human_playtest_triage.json"))
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "human_playtest_backlog"))
    args = parser.parse_args(argv)
    try:
        doc = write_backlog(triage_path=Path(str(args.triage)), report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({"schema": "human_playtest_backlog_result_v1", "ok": doc["ok"], "verdict": doc["verdict"], "implementation_mode": doc["implementation_mode"]}))
        return 0
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print(f"[HUMAN_PLAYTEST_BACKLOG] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
