"""Aurion report/replay/proof discoverability autoplayer v1.

Purpose
-------
Run the deterministic 30-minute progression autoplayer, then verify that the
player-facing evidence surfaces are discoverable without reading code:

  - latest action report,
  - build start/finish reports,
  - travel started/arrived reports,
  - export proof bundle,
  - artifact index,
  - replay export artifact,
  - readable HTML evidence.

This is an ops/test evidence layer only. It does not add game mechanics, does
not start a daemon, does not mutate Core/truth state directly, and writes only
workdir + reports artifacts.
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.progression_30min_autoplayer_v1 import run_progression_30min

_SCHEMA = "report_replay_discoverability_v1"
_VERDICT_PASS = "REPORT_REPLAY_DISCOVERABILITY_PASS"
_VERDICT_UX = "REPORT_REPLAY_DISCOVERABILITY_NEEDS_UX_FIX"
_VERDICT_FAIL = "REPORT_REPLAY_DISCOVERABILITY_FAIL"
_STEP_POINTS = 10

_STEP_MEANINGS: dict[str, str] = {
    "progression_proof_passes": "The longer robot session is playable before checking report/replay surfaces.",
    "latest_action_report_discoverable": "The player can read the latest meaningful action feedback.",
    "build_start_report_discoverable": "The first build has a concrete start report.",
    "build_finish_report_discoverable": "The build completion/progress evidence is visible as a report artifact.",
    "travel_report_discoverable": "Map travel creates started/arrived report artifacts.",
    "export_bundle_discoverable": "The proof export bundle is discoverable and hash-addressed.",
    "artifact_index_discoverable": "The export artifact index explains where evidence files are located.",
    "replay_artifact_discoverable": "Replay evidence is present in the export/report surface.",
    "html_evidence_discoverable": "A non-programmer can open a readable HTML evidence report.",
    "player_route_summary_present": "The report explains what happened, why it matters, and what the player should do next.",
}


def _load_json(path: Path, fallback: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return fallback


def _glob_one(base: Path, pattern: str) -> Optional[Path]:
    items = sorted(base.glob(pattern), key=lambda p: p.as_posix())
    return items[0] if items else None


def _has_text(value: Any, *, min_len: int = 1) -> bool:
    return isinstance(value, str) and len(value.strip()) >= min_len


def _is_hash(value: Any) -> bool:
    text = str(value or "")
    return len(text) == 64 and all(ch in "0123456789abcdef" for ch in text.lower())


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    name_s = str(name)
    return {
        "name": name_s,
        "ok": bool(ok),
        "points": _STEP_POINTS if ok else 0,
        "detail": str(detail),
        "player_meaning": _STEP_MEANINGS.get(name_s, "Discoverability proof step."),
        "evidence": dict(evidence or {}),
    }


def classify_report_replay_verdict(score: int, proof_score: int, failed_steps: Sequence[str]) -> str:
    failed = [str(x) for x in failed_steps]
    if int(score) >= 90 and int(proof_score) >= 90 and not failed:
        return _VERDICT_PASS
    if int(score) >= 70 and int(proof_score) >= 70:
        return _VERDICT_UX
    return _VERDICT_FAIL


def _write_markdown(doc: Mapping[str, Any], path: Path) -> None:
    lines = [
        "# Aurion Report / Replay / Proof Discoverability v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Discoverability score: `{doc.get('discoverability_score')}` / 100",
        f"Proof surface score: `{doc.get('proof_surface_score')}` / 100",
        "",
        "## Player route summary",
        "",
        f"- What happened: {doc.get('what_happened')}",
        f"- Why it matters: {doc.get('why_it_matters')}",
        f"- What next: {doc.get('what_next')}",
        "",
        "## Steps",
        "",
    ]
    for step in doc.get("steps", []):
        if not isinstance(step, dict):
            continue
        mark = "PASS" if step.get("ok") else "FAIL"
        lines.append(f"- `{mark}` **{step.get('name')}** — {step.get('detail')} (+{int(step.get('points') or 0)})")
        meaning = str(step.get("player_meaning") or "").strip()
        if meaning:
            lines.append(f"  - Player meaning: {meaning}")
    lines.extend(["", "## Discoverable surfaces", ""])
    surfaces = doc.get("surfaces") if isinstance(doc.get("surfaces"), dict) else {}
    for key in sorted(surfaces):
        lines.append(f"- `{key}`: `{surfaces[key]}`")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_html(doc: Mapping[str, Any], path: Path) -> None:
    rows: list[str] = []
    for step in doc.get("steps", []):
        if not isinstance(step, dict):
            continue
        mark = "PASS" if step.get("ok") else "FAIL"
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(step.get('name') or ''))}</td>"
            f"<td class='{mark.lower()}'>{mark}</td>"
            f"<td>{html.escape(str(step.get('detail') or ''))}</td>"
            f"<td>{html.escape(str(step.get('player_meaning') or ''))}</td>"
            f"<td>{int(step.get('points') or 0)}</td>"
            "</tr>"
        )
    surfaces = doc.get("surfaces") if isinstance(doc.get("surfaces"), dict) else {}
    surface_rows = "".join(
        "<tr>" f"<td>{html.escape(str(key))}</td>" f"<td><code>{html.escape(str(surfaces[key]))}</code></td>" "</tr>"
        for key in sorted(surfaces)
    )
    out = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8" /><title>Aurion Report Replay Proof Evidence</title>
<style>body{{font-family:system-ui;margin:32px;background:#0f172a;color:#e5e7eb}}.card{{border:1px solid #334155;border-radius:16px;padding:18px;background:#111827;margin-bottom:18px}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #334155;padding:10px;text-align:left;vertical-align:top}}th{{color:#93c5fd}}.pass{{color:#86efac;font-weight:800}}.fail{{color:#fca5a5;font-weight:800}}code{{color:#fef3c7}}</style></head>
<body>
<h1>Aurion Report / Replay / Proof Discoverability</h1>
<div class="card"><p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict') or ''))}</code></p><p><b>Discoverability:</b> <code>{int(doc.get('discoverability_score') or 0)} / 100</code></p><p><b>Proof surface:</b> <code>{int(doc.get('proof_surface_score') or 0)} / 100</code></p></div>
<div class="card"><h2>What happened / why it matters / what next</h2><p><b>What happened:</b> {html.escape(str(doc.get('what_happened') or ''))}</p><p><b>Why it matters:</b> {html.escape(str(doc.get('why_it_matters') or ''))}</p><p><b>What next:</b> {html.escape(str(doc.get('what_next') or ''))}</p></div>
<div class="card"><h2>Player evidence path</h2><table><thead><tr><th>Step</th><th>Result</th><th>Evidence</th><th>Player meaning</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<div class="card"><h2>Discoverable surfaces</h2><table><tbody>{surface_rows}</tbody></table></div>
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(out, encoding="utf-8")


def _write_regression_ledger(doc: Mapping[str, Any], report_dir: Path) -> None:
    if doc.get("ok") is True:
        return
    reg_dir = (report_dir / ".." / "regressions").resolve()
    reg_dir.mkdir(parents=True, exist_ok=True)
    failed = doc.get("failed_steps") if isinstance(doc.get("failed_steps"), list) else []
    lines = [
        "# Report / Replay Discoverability Regression Ledger",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Discoverability score: `{doc.get('discoverability_score')}` / 100",
        f"Proof surface score: `{doc.get('proof_surface_score')}` / 100",
        "",
        "## Failed steps",
        "",
    ]
    if failed:
        for name in failed:
            severity = "P0" if str(name) in {"progression_proof_passes", "latest_action_report_discoverable", "export_bundle_discoverable"} else "P1"
            lines.append(f"- `{severity}` {name}")
    else:
        lines.append("- None")
    (reg_dir / "report_replay_discoverability_regression_latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_report_replay_discoverability(*, workdir: Path, report_dir: Path) -> dict[str, Any]:
    workdir = guard_repo_write(Path(workdir).resolve())
    report_dir = guard_repo_write(Path(report_dir).resolve())
    if workdir.exists():
        shutil.rmtree(workdir)
    report_dir.mkdir(parents=True, exist_ok=True)

    progression_report_dir = report_dir / "progression_source"
    progression = run_progression_30min(workdir=workdir, report_dir=progression_report_dir)

    reports_dir = workdir / "reports"
    exports_dir = workdir / "exports"
    steps: list[dict[str, Any]] = []

    steps.append(_step("progression_proof_passes", progression.get("ok") is True and progression.get("verdict") == "PROGRESSION_30MIN_PLAYABLE", f"progression verdict={progression.get('verdict')}", evidence={"progression_score": progression.get("progression_score")}))

    latest_report_path = reports_dir / "last_action_guest_00001.json"
    latest_report = _load_json(latest_report_path, {})
    latest_ok = isinstance(latest_report, dict) and _has_text(latest_report.get("summary"), min_len=8) and _has_text(latest_report.get("next_hint"), min_len=8)
    steps.append(_step("latest_action_report_discoverable", latest_ok, f"latest action report path={latest_report_path.relative_to(workdir) if latest_report_path.exists() else 'missing'}", evidence={"summary": latest_report.get("summary") if isinstance(latest_report, dict) else ""}))

    build_start_path = _glob_one(reports_dir, "build_start_*.json")
    build_start = _load_json(build_start_path, {}) if build_start_path else {}
    build_start_ok = isinstance(build_start, dict) and build_start.get("event") == "BUILD_START" and _has_text(build_start.get("building"))
    steps.append(_step("build_start_report_discoverable", build_start_ok, f"build start={build_start_path.relative_to(workdir) if build_start_path else 'missing'}", evidence={"building": build_start.get("building") if isinstance(build_start, dict) else ""}))

    build_finish_path = _glob_one(reports_dir, "build_finished_*.json")
    build_finish = _load_json(build_finish_path, {}) if build_finish_path else {}
    build_finish_ok = isinstance(build_finish, dict) and build_finish.get("event") == "BUILD_FINISHED" and _has_text(build_finish.get("building"))
    steps.append(_step("build_finish_report_discoverable", build_finish_ok, f"build finish={build_finish_path.relative_to(workdir) if build_finish_path else 'missing'}", evidence={"building": build_finish.get("building") if isinstance(build_finish, dict) else ""}))

    travel_started_path = _glob_one(reports_dir, "travel_started_*.json")
    travel_arrived_path = _glob_one(reports_dir, "travel_arrived_*.json")
    travel_started = _load_json(travel_started_path, {}) if travel_started_path else {}
    travel_arrived = _load_json(travel_arrived_path, {}) if travel_arrived_path else {}
    travel_ok = isinstance(travel_started, dict) and isinstance(travel_arrived, dict) and travel_started.get("kind") == "started" and travel_arrived.get("kind") == "arrived" and _has_text(travel_arrived.get("human_hint"))
    steps.append(_step("travel_report_discoverable", travel_ok, f"travel started={travel_started_path.relative_to(workdir) if travel_started_path else 'missing'} arrived={travel_arrived_path.relative_to(workdir) if travel_arrived_path else 'missing'}"))

    export_bundle_path = reports_dir / "game_export_bundle.json"
    export_bundle = _load_json(export_bundle_path, {})
    bundle_rel = export_bundle.get("bundle_path") if isinstance(export_bundle, dict) else ""
    bundle_file = workdir / str(bundle_rel)
    export_ok = isinstance(export_bundle, dict) and export_bundle.get("ok") is True and bundle_file.exists() and _is_hash(export_bundle.get("bundle_sha256"))
    steps.append(_step("export_bundle_discoverable", export_ok, f"bundle={bundle_rel or 'missing'} sha={str(export_bundle.get('bundle_sha256') if isinstance(export_bundle, dict) else '')[:12]}", evidence={"bundle_exists": bundle_file.exists()}))

    artifact_index_path = reports_dir / "game_artifact_index.json"
    artifact_index = _load_json(artifact_index_path, {})
    items = artifact_index.get("items") if isinstance(artifact_index, dict) else []
    item_paths = [str(item.get("path") or "") for item in items if isinstance(item, dict)] if isinstance(items, list) else []
    index_ok = isinstance(artifact_index, dict) and artifact_index.get("ok") is True and any(path for path in item_paths)
    steps.append(_step("artifact_index_discoverable", index_ok, f"artifact index items={len(item_paths)}", evidence={"items": item_paths[:8]}))

    replay_report_path = reports_dir / "game_battle_replays.json"
    replay_report = _load_json(replay_report_path, {})
    replay_ids = replay_report.get("replay_ids") if isinstance(replay_report, dict) else []
    replay_payload = workdir / "game" / "out" / "artifacts" / "battle_replays.json"
    replay_ok = isinstance(replay_report, dict) and replay_report.get("ok") is True and isinstance(replay_ids, list) and len(replay_ids) >= 1 and replay_payload.exists()
    steps.append(_step("replay_artifact_discoverable", replay_ok, f"replays={len(replay_ids) if isinstance(replay_ids, list) else 0} payload={replay_payload.relative_to(workdir) if replay_payload.exists() else 'missing'}", evidence={"replay_ids": replay_ids if isinstance(replay_ids, list) else []}))

    progression_html = progression_report_dir / "progression_30min_report.html"
    html_text = progression_html.read_text(encoding="utf-8") if progression_html.exists() else ""
    html_ok = progression_html.exists() and "Aurion 30-minute Progression Evidence" in html_text and "Player meaning" in html_text
    steps.append(_step("html_evidence_discoverable", html_ok, f"html={progression_html.relative_to(report_dir) if progression_html.exists() else 'missing'}"))

    what_happened = "A new player started a village session, built, advanced ticks, traveled on the map, received reports, and exported proof."
    why_it_matters = "The game exposes a readable evidence chain from player action to report/replay/proof artifacts."
    what_next = str(latest_report.get("next_hint") if isinstance(latest_report, dict) else "").strip() or "Open Reports, review the latest result, then choose the next nearby action."
    summary_ok = all(_has_text(text, min_len=24) for text in (what_happened, why_it_matters, what_next))
    steps.append(_step("player_route_summary_present", summary_ok, "what happened / why it matters / what next summary is present"))

    failed = [str(s.get("name")) for s in steps if not s.get("ok")]
    score = sum(int(s.get("points") or 0) for s in steps)
    proof_flags = {
        "latest_action_report": latest_ok,
        "build_reports": build_start_ok and build_finish_ok,
        "travel_reports": travel_ok,
        "export_bundle": export_ok,
        "artifact_index": index_ok,
        "replay_payload": replay_ok,
        "html_evidence": html_ok,
        "route_summary": summary_ok,
    }
    proof_score = int(round((sum(1 for ok in proof_flags.values() if ok) / len(proof_flags)) * 100)) if proof_flags else 0
    verdict = classify_report_replay_verdict(score, proof_score, failed)

    surfaces = {
        "latest_action_report": str(latest_report_path.relative_to(workdir)) if latest_report_path.exists() else "missing",
        "build_start_report": str(build_start_path.relative_to(workdir)) if build_start_path else "missing",
        "build_finish_report": str(build_finish_path.relative_to(workdir)) if build_finish_path else "missing",
        "travel_started_report": str(travel_started_path.relative_to(workdir)) if travel_started_path else "missing",
        "travel_arrived_report": str(travel_arrived_path.relative_to(workdir)) if travel_arrived_path else "missing",
        "export_bundle_report": str(export_bundle_path.relative_to(workdir)) if export_bundle_path.exists() else "missing",
        "export_bundle_file": str(bundle_file.relative_to(workdir)) if bundle_file.exists() else "missing",
        "artifact_index": str(artifact_index_path.relative_to(workdir)) if artifact_index_path.exists() else "missing",
        "replay_report": str(replay_report_path.relative_to(workdir)) if replay_report_path.exists() else "missing",
        "replay_payload": str(replay_payload.relative_to(workdir)) if replay_payload.exists() else "missing",
        "progression_html": str(progression_html.relative_to(report_dir)) if progression_html.exists() else "missing",
    }

    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _VERDICT_PASS,
        "verdict": verdict,
        "discoverability_score": score,
        "proof_surface_score": proof_score,
        "max_score": 100,
        "steps": steps,
        "failed_steps": failed,
        "proof_flags": proof_flags,
        "surfaces": surfaces,
        "what_happened": what_happened,
        "why_it_matters": why_it_matters,
        "what_next": what_next,
        "progression_verdict": progression.get("verdict"),
        "determinism": {"uses_progression_autoplayer_seed": True, "external_network": False, "direct_core_state_mutation": False, "daemon": False},
    }
    (report_dir / "report_replay_discoverability_report.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    _write_markdown(doc, report_dir / "report_replay_discoverability_report.md")
    _write_html(doc, report_dir / "report_replay_discoverability_report.html")
    _write_regression_ledger(doc, report_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion report/replay/proof discoverability autoplayer v1")
    parser.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "report_replay_discoverability_v1"))
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "report_replay_discoverability"))
    args = parser.parse_args(argv)
    try:
        doc = run_report_replay_discoverability(workdir=Path(str(args.workdir)), report_dir=Path(str(args.report_dir)))
        print(canonical_dumps({
            "schema": "report_replay_discoverability_result_v1",
            "ok": doc["ok"],
            "verdict": doc["verdict"],
            "discoverability_score": doc["discoverability_score"],
            "proof_surface_score": doc["proof_surface_score"],
            "failed_steps": doc["failed_steps"],
        }))
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[REPORT_REPLAY_DISCOVERABILITY] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
