"""Aurion Synthetic Player Lab v1.

Purpose
-------
Score the public Game UI through deterministic player-proxy checks before a
human tester receives the build. Existing autoplay tools prove that API flows
are reachable. This lab proves that the UI exposes a new-player path without
requiring the tester to know Aurion internals.

This tool is deliberately not a Core/truth component. It never mutates game
state, never patches source files, and never declares that the game is fun. It
only reports player-friction proxies: visible CTA, next goal, reward surface,
report/proof discoverability, and developer-surface leakage.

Modes
-----
Static mode scans the local web UI files.
Tunnel mode optionally fetches ``<base_url>/game/`` and the main UI asset to
verify the public tunnel surface returns HTML/JS instead of JSON.

Verdicts
--------
  85-100 SYNTHETIC_PLAYER_READY
  70-84  SYNTHETIC_PLAYER_NEEDS_P1_POLISH
  0-69   SYNTHETIC_PLAYER_BLOCKED

Determinism
-----------
Static scoring is deterministic for fixed repository files. Tunnel scoring is
ops-only and deterministic for fixed HTTP responses; it is not Core truth.
"""

from __future__ import annotations

import argparse
import html
import http.client
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SCHEMA = "synthetic_player_lab_v1"
_READY = "SYNTHETIC_PLAYER_READY"
_P1 = "SYNTHETIC_PLAYER_NEEDS_P1_POLISH"
_BLOCKED = "SYNTHETIC_PLAYER_BLOCKED"

INDEX_PATH = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
UI_CORE_PATH = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js"
UI_REPORTS_PATH = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_reports.js"
UI_MAP_PATH = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"

_DEV_TOKENS = (
    "RESET WORLD",
    "AUTO 60s",
    "START 60s PLAYTEST",
    "EXPORT SEASON",
    "SUPPORT BUNDLE",
    "SMOKE (status",
)

_PLAYER_WORDS = (
    "Založit vesnici",
    "První cíl",
    "Další krok",
    "Postav farmu",
    "Prozkoumej",
    "Výprava",
    "report",
)

_REPORT_WORDS = (
    "report",
    "replay",
    "proof",
    "lastActionReportPanel",
    "uiReportModal",
)

_STEP_POINTS = {
    "primary_cta_visible": 12,
    "first_10_min_plan_visible": 12,
    "reward_panel_visible": 12,
    "next_step_panel_visible": 10,
    "report_replay_proof_discoverable": 12,
    "dev_tools_folded": 12,
    "primary_surface_not_dev_dump": 10,
    "player_copy_present": 10,
    "map_action_surface_present": 10,
}


def _read_text(path: Path) -> str:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"required UI file missing: {p}")
    return p.read_text(encoding="utf-8")


def _classify(score: int) -> str:
    if score >= 85:
        return _READY
    if score >= 70:
        return _P1
    return _BLOCKED


def _between(text: str, start: str, end: str) -> str:
    s = text.find(start)
    if s < 0:
        return ""
    e = text.find(end, s)
    if e < 0:
        return text[s:]
    return text[s:e]


def _primary_surface(index_html: str) -> str:
    # Root quickstart/player hero block. If the structure changes, fall back to
    # the first visible section rather than failing silently.
    block = _between(index_html, '<div id="betaRootActions"', '<div id="travianRoot"')
    if block:
        return block
    block = _between(index_html, '<section class="quick">', '<div id="betaOpenModal"')
    if block:
        return block
    return index_html[:20000]


def _contains_all(blob: str, needles: Sequence[str]) -> bool:
    return all(str(n) in blob for n in needles)


def _contains_any(blob: str, needles: Sequence[str]) -> bool:
    return any(str(n) in blob for n in needles)


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "evidence": dict(evidence or {}),
    }


def _static_steps(index_html: str, ui_core: str, ui_reports: str, ui_map: str) -> list[dict[str, Any]]:
    primary = _primary_surface(index_html)
    primary_before_dev = primary.split("Developer tools", 1)[0]
    lower_all = (index_html + "\n" + ui_core + "\n" + ui_reports + "\n" + ui_map).lower()

    dev_leaks = [token for token in _DEV_TOKENS if token in primary_before_dev]
    player_words_seen = [word for word in _PLAYER_WORDS if word.lower() in lower_all]
    report_words_seen = [word for word in _REPORT_WORDS if word.lower() in lower_all]

    return [
        _step(
            "primary_cta_visible",
            'id="btnStartGuest"' in index_html and "Založit vesnici" in primary,
            "New-player CTA is visible and player-facing.",
            evidence={"required_id": "btnStartGuest", "required_text": "Založit vesnici"},
        ),
        _step(
            "first_10_min_plan_visible",
            'id="first10MinPlan"' in index_html and _contains_all(index_html, ("Vesnice", "Farma", "Mapa", "Výprava")),
            "The first ten minutes are presented as a short player plan.",
            evidence={"plan_id": "first10MinPlan"},
        ),
        _step(
            "reward_panel_visible",
            'id="playerFirstRewardPanel"' in index_html and "betaPlayerSetReward" in ui_core,
            "A player reward/next-step surface exists after the first action.",
            evidence={"panel_id": "playerFirstRewardPanel", "helper": "betaPlayerSetReward"},
        ),
        _step(
            "next_step_panel_visible",
            'id="nextStepPanel"' in index_html or "next_hint" in ui_reports,
            "The UI has an explicit next-step surface.",
            evidence={"next_step_panel": 'id="nextStepPanel"' in index_html, "next_hint_in_reports": "next_hint" in ui_reports},
        ),
        _step(
            "report_replay_proof_discoverable",
            len(report_words_seen) >= 4,
            "Report/replay/proof concepts are discoverable from UI surfaces.",
            evidence={"seen": report_words_seen},
        ),
        _step(
            "dev_tools_folded",
            "Developer tools" in index_html and "data-dev-only" in index_html and "body:not(.devMode)" in index_html,
            "Developer/debug tools are present but folded away from the default public surface.",
            evidence={"developer_tools": "Developer tools" in index_html, "dev_mode_css": "body:not(.devMode)" in index_html},
        ),
        _step(
            "primary_surface_not_dev_dump",
            not dev_leaks,
            "The primary public surface is not dominated by developer/test actions.",
            evidence={"dev_leaks": dev_leaks},
        ),
        _step(
            "player_copy_present",
            len(player_words_seen) >= 4,
            "The UI contains enough player-facing action language.",
            evidence={"seen": player_words_seen},
        ),
        _step(
            "map_action_surface_present",
            "tile_explain" in ui_map and _contains_any(ui_map, ("Build your first Farm", "Scan to reveal targets", "reason_text")),
            "The map surface exposes action guidance rather than a blank grid.",
            evidence={"tile_explain": "tile_explain" in ui_map},
        ),
    ]


def _http_get_text(base_url: str, path: str) -> dict[str, Any]:
    parsed = urlparse(base_url.rstrip("/") + path)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("base_url must use http or https")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    conn_cls = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(parsed.hostname or "", int(port), timeout=20)
    request_path = (parsed.path or "/") + (("?" + parsed.query) if parsed.query else "")
    try:
        conn.request("GET", request_path, headers={"Accept": "text/html,application/javascript,*/*"})
        resp = conn.getresponse()
        raw = resp.read(512000)
        text = raw.decode("utf-8", errors="replace")
        return {
            "path": str(path),
            "status": int(resp.status),
            "content_type": str(resp.getheader("content-type") or ""),
            "bytes": len(raw),
            "text_sample": text[:240],
        }
    finally:
        conn.close()


def _tunnel_steps(base_url: Optional[str]) -> list[dict[str, Any]]:
    if not base_url:
        return []
    checks: list[dict[str, Any]] = []
    for name, path, want in (
        ("tunnel_game_html", "/game/", "html"),
        ("tunnel_game_asset_js", "/game/ui/ui_core_impl.js", "js"),
    ):
        try:
            res = _http_get_text(base_url, path)
            sample = str(res.get("text_sample") or "")
            content_type = str(res.get("content_type") or "").lower()
            if want == "html":
                ok = int(res.get("status") or 0) == 200 and ("<html" in sample.lower() or "<!doctype" in sample.lower())
                detail = "Tunnel /game/ returns HTML, not JSON."
            else:
                ok = int(res.get("status") or 0) == 200 and ("javascript" in content_type or "function" in sample or "const" in sample)
                detail = "Tunnel game UI asset returns JavaScript."
            checks.append(_step(name, ok, detail, evidence=res))
        except (OSError, http.client.HTTPException, TimeoutError, UnicodeDecodeError, ValueError) as exc:
            checks.append(_step(name, False, f"Tunnel check failed: {type(exc).__name__}: {exc}"))
    return checks


def _friction_points(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for step in steps:
        if bool(step.get("ok")):
            continue
        name = str(step.get("name") or "unknown")
        severity = "P0" if name in {"primary_cta_visible", "primary_surface_not_dev_dump", "tunnel_game_html"} else "P1"
        out.append({
            "severity": severity,
            "surface": "game_ui",
            "summary": f"Synthetic player friction: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _suggested_fix(name: str) -> str:
    fixes = {
        "primary_cta_visible": "Keep #btnStartGuest visible and label it Založit vesnici on the public start surface.",
        "first_10_min_plan_visible": "Show a short first-session plan: Vesnice → Farma → Mapa → Výprava → Další cíl.",
        "reward_panel_visible": "Render playerFirstRewardPanel and call betaPlayerSetReward after the first successful start/action.",
        "next_step_panel_visible": "Render nextStepPanel or expose next_hint prominently after each action.",
        "report_replay_proof_discoverable": "Expose report/replay/proof as a reward trail, not as hidden developer evidence.",
        "dev_tools_folded": "Fold RESET/AUTO/SMOKE/EXPORT actions behind Developer tools in public mode.",
        "primary_surface_not_dev_dump": "Move developer/test actions out of the primary hero surface.",
        "player_copy_present": "Replace API/debug words with player-facing action words.",
        "map_action_surface_present": "Ensure map/tile UI tells the player why an action is available or disabled.",
        "tunnel_game_html": "Start the Game server with web_root and verify /game/ returns HTML through the proxy/tunnel.",
        "tunnel_game_asset_js": "Verify prefix stripping allows /game/ui/ui_core_impl.js to load through proxy/tunnel.",
    }
    return fixes.get(str(name), "Inspect the named friction point and add a focused UI/copy fix.")


def _write_markdown(doc: Mapping[str, Any], path: Path) -> None:
    lines = [
        "# Aurion Synthetic Player Lab v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Engagement proxy score: `{doc.get('engagement_proxy_score')}` / 100",
        f"Ready for human playtest: `{doc.get('ready_for_human_playtest')}`",
        "",
        "## Steps",
        "",
    ]
    for step in doc.get("steps", []):
        if not isinstance(step, dict):
            continue
        mark = "PASS" if step.get("ok") else "FAIL"
        lines.append(f"- `{mark}` **{step.get('name')}** — {step.get('detail')} (+{int(step.get('points') or 0)})")
    lines.extend(["", "## Friction points", ""])
    frictions = doc.get("friction_points") if isinstance(doc.get("friction_points"), list) else []
    if not frictions:
        lines.append("- none")
    for item in frictions:
        if not isinstance(item, dict):
            continue
        lines.append(f"- `{item.get('severity')}` {item.get('summary')} — {item.get('suggested_fix')}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_html(doc: Mapping[str, Any], path: Path) -> None:
    steps = doc.get("steps") if isinstance(doc.get("steps"), list) else []
    rows = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        cls = "ok" if step.get("ok") else "bad"
        rows.append(
            "<tr>"
            f"<td class='{cls}'>{html.escape('PASS' if step.get('ok') else 'FAIL')}</td>"
            f"<td>{html.escape(str(step.get('name') or ''))}</td>"
            f"<td>{html.escape(str(step.get('detail') or ''))}</td>"
            f"<td>{int(step.get('points') or 0)}</td>"
            "</tr>"
        )
    body = "".join(rows)
    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Aurion Synthetic Player Lab</title>
<style>body{{font-family:system-ui;background:#101712;color:#edf7ef;margin:32px}}.ok{{color:#7dffb4}}.bad{{color:#ff9088}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid rgba(255,255,255,.15);padding:8px;text-align:left}}.score{{font-size:28px;font-weight:800}}</style>
</head><body>
<h1>Aurion Synthetic Player Lab v1</h1>
<div class="score">{html.escape(str(doc.get('verdict')))} — {int(doc.get('engagement_proxy_score') or 0)}/100</div>
<p>Ready for human playtest: <b>{html.escape(str(doc.get('ready_for_human_playtest')))}</b></p>
<table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{body}</tbody></table>
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_doc, encoding="utf-8")


def run_lab(*, report_dir: Path, base_url: Optional[str] = None) -> dict[str, Any]:
    index_html = _read_text(INDEX_PATH)
    ui_core = _read_text(UI_CORE_PATH)
    ui_reports = _read_text(UI_REPORTS_PATH)
    ui_map = _read_text(UI_MAP_PATH)
    steps = _static_steps(index_html, ui_core, ui_reports, ui_map)
    steps.extend(_tunnel_steps(base_url))
    max_score = sum(int(_STEP_POINTS.get(str(step.get("name")), 0)) for step in steps)
    score = sum(int(step.get("points") or 0) for step in steps)
    normalized_score = int(round((score / max_score) * 100)) if max_score else 0
    friction = _friction_points(steps)
    p0 = [item for item in friction if item["severity"] == "P0"]
    p1 = [item for item in friction if item["severity"] == "P1"]
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": not p0,
        "verdict": _classify(normalized_score),
        "engagement_proxy_score": normalized_score,
        "ready_for_human_playtest": normalized_score >= 85 and not p0,
        "steps": steps,
        "failed_steps": [str(step.get("name")) for step in steps if not bool(step.get("ok"))],
        "friction_points": friction,
        "counts": {"P0": len(p0), "P1": len(p1), "friction": len(friction)},
        "base_url": str(base_url or ""),
        "determinism": {
            "static_mode": base_url is None,
            "network": "optional_base_url" if base_url else "none",
            "random": False,
            "wall_clock_used_for_truth": False,
            "direct_core_state_mutation": False,
        },
        "guardrails": [
            "Synthetic lab cannot prove fun; it only proves reachability and player-friction proxies.",
            "LLM/persona opinions must remain advisory and cannot replace human playtest evidence.",
            "Do not fix P2 before P0/P1 friction points are clear.",
        ],
    }
    out_dir = guard_repo_write(Path(report_dir))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "synthetic_player_lab_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    _write_markdown(doc, out_dir / "synthetic_player_lab_v1.md")
    _write_html(doc, out_dir / "synthetic_player_lab_v1.html")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion synthetic new-player UI friction checks.")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "synthetic_player_lab"))
    parser.add_argument("--base-url", default="", help="Optional public/local base URL, for example https://x.ngrok-free.dev")
    ns = parser.parse_args(list(argv) if argv is not None else None)
    doc = run_lab(report_dir=Path(ns.report_dir), base_url=str(ns.base_url).strip() or None)
    print(canonical_dumps({
        "schema": "synthetic_player_lab_result_v1",
        "ok": bool(doc["ok"]),
        "verdict": doc["verdict"],
        "engagement_proxy_score": int(doc["engagement_proxy_score"]),
        "failed_steps": doc["failed_steps"],
    }))
    return 0 if doc["verdict"] in {_READY, _P1} and not doc["counts"]["P0"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
