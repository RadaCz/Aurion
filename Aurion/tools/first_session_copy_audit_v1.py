"""Aurion First Session Copy Audit v1.

Runs the API autoplayer and verifies that first-session player copy is not raw
command/debug text. This is an operator gate, not a daemon.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.first_session_autoplayer_v1 import run_autoplayer

_SCHEMA = "first_session_copy_audit_v1"
_FORBIDDEN_TOKENS: tuple[str, ...] = (
    "VILLAGE_BUILD_START",
    "TRAVEL_START",
    "MAP_ACTION",
    "SCOUT",
)
_FORBIDDEN_PHRASES: tuple[str, ...] = (
    " submitted",
    "open reports or continue advancing ticks",
)
_REQUIRED_SURFACES: tuple[str, ...] = ("after_build", "after_map_action")
_REQUIRED_FIELDS: tuple[str, ...] = ("summary", "next_hint")


def _text(value: Any) -> str:
    return str(value or "").strip()


def _player_copy_issues(feedback: Mapping[str, Any]) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    for surface in _REQUIRED_SURFACES:
        item = feedback.get(surface)
        if not isinstance(item, dict):
            issues.append({"severity": "P1", "surface": surface, "field": "*", "detail": "feedback surface missing"})
            continue
        for field in _REQUIRED_FIELDS:
            value = _text(item.get(field))
            if not value:
                issues.append({"severity": "P1", "surface": surface, "field": field, "detail": "player copy field is empty"})
                continue
            upper = value.upper()
            lowered = value.lower()
            for token in _FORBIDDEN_TOKENS:
                if token in upper:
                    issues.append({"severity": "P1", "surface": surface, "field": field, "detail": f"raw command token leaked: {token}"})
            for phrase in _FORBIDDEN_PHRASES:
                if phrase in lowered:
                    issues.append({"severity": "P2", "surface": surface, "field": field, "detail": f"generic/debug phrase leaked: {phrase.strip()}"})
    return issues


def verdict_from_issues(issues: Sequence[Mapping[str, Any]]) -> str:
    return "FIRST_SESSION_COPY_POLISHED" if not list(issues) else "FIRST_SESSION_COPY_NEEDS_POLISH"


def _write_md(doc: Mapping[str, Any], path: Path) -> None:
    lines = [
        "# First Session Copy Audit v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Copy OK: `{doc.get('copy_ok')}`",
        "",
        "## Player copy surfaces",
        "",
    ]
    feedback = doc.get("command_feedback") if isinstance(doc.get("command_feedback"), dict) else {}
    for surface in _REQUIRED_SURFACES:
        item = feedback.get(surface) if isinstance(feedback, dict) else {}
        item = item if isinstance(item, dict) else {}
        lines.append(f"### {surface}")
        lines.append(f"- Summary: {item.get('summary') or ''}")
        lines.append(f"- Next hint: {item.get('next_hint') or ''}")
        lines.append("")
    lines.append("## Issues")
    lines.append("")
    issues = doc.get("issues") if isinstance(doc.get("issues"), list) else []
    if not issues:
        lines.append("- None")
    else:
        for issue in issues:
            if isinstance(issue, dict):
                lines.append(f"- `{issue.get('severity')}` {issue.get('surface')}.{issue.get('field')}: {issue.get('detail')}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_html(doc: Mapping[str, Any], path: Path) -> None:
    feedback = doc.get("command_feedback") if isinstance(doc.get("command_feedback"), dict) else {}
    rows: list[str] = []
    for surface in _REQUIRED_SURFACES:
        item = feedback.get(surface) if isinstance(feedback, dict) else {}
        item = item if isinstance(item, dict) else {}
        rows.append(
            "<tr>"
            f"<td>{html.escape(surface)}</td>"
            f"<td>{html.escape(_text(item.get('summary')))}</td>"
            f"<td>{html.escape(_text(item.get('next_hint')))}</td>"
            "</tr>"
        )
    issues = doc.get("issues") if isinstance(doc.get("issues"), list) else []
    issues_html = "<p>No copy issues detected.</p>" if not issues else "<ul>" + "".join(
        f"<li>{html.escape(str(issue))}</li>" for issue in issues
    ) + "</ul>"
    out = f"""<!doctype html>
<html lang=\"en\">
<head><meta charset=\"utf-8\" /><title>Aurion First Session Copy Audit</title>
<style>body{{font-family:system-ui;margin:32px;background:#111827;color:#e5e7eb}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #374151;padding:10px;text-align:left}}code{{color:#fde68a}}</style></head>
<body>
<h1>Aurion First Session Copy Audit</h1>
<p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict') or ''))}</code></p>
<table><thead><tr><th>Surface</th><th>Summary</th><th>Next hint</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<h2>Issues</h2>{issues_html}
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(out, encoding="utf-8")




def _stable_report_dir(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return path.name

def run_copy_audit(*, workdir: Path, report_dir: Path) -> dict[str, Any]:
    workdir = guard_repo_write(Path(workdir).resolve())
    report_dir = guard_repo_write(Path(report_dir).resolve())
    report_dir.mkdir(parents=True, exist_ok=True)

    autoplay_dir = report_dir / "autoplayer"
    auto_doc = run_autoplayer(workdir=workdir, report_dir=autoplay_dir)
    feedback = auto_doc.get("command_feedback") if isinstance(auto_doc.get("command_feedback"), dict) else {}
    issues = _player_copy_issues(feedback)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": bool(auto_doc.get("ok")) and not issues,
        "verdict": verdict_from_issues(issues),
        "first_session_verdict": auto_doc.get("verdict"),
        "first_session_score": auto_doc.get("first_session_score"),
        "copy_ok": not issues,
        "issues": issues,
        "command_feedback": feedback,
        "autoplayer_report_dir": _stable_report_dir(autoplay_dir),
    }
    (report_dir / "first_session_copy_audit.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    _write_md(doc, report_dir / "first_session_copy_audit.md")
    _write_html(doc, report_dir / "first_session_copy_audit.html")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion First Session Copy Audit v1")
    parser.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "first_session_copy_audit_v1"))
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "first_session_copy_audit"))
    args = parser.parse_args(argv)
    try:
        doc = run_copy_audit(workdir=Path(str(args.workdir)), report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({
            "schema": "first_session_copy_audit_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "first_session_score": doc["first_session_score"],
            "issues": doc["issues"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[FIRST_SESSION_COPY_AUDIT] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
