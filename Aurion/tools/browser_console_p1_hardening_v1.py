"""Aurion Browser Console P1 Hardening Gate v1.

Deterministic static gate for browser-console regressions found during manual
ngrok/browser review:
  - map tile selection must not write innerText into a missing #selBox node;
  - health polling must prefer stable /api/game/health and /api/health before
    legacy /health, preventing avoidable /health 404 console noise;
  - public web UI must include a fallback assets/generated/manifest.json.

Optional --base-url probing is ops-only and read-only. Static mode is the proof
source used by tests and gates.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SCHEMA = "browser_console_p1_hardening_v1"
_PASS = "BROWSER_CONSOLE_P1_HARDENED"
_NEEDS = "BROWSER_CONSOLE_P1_NEEDS_POLISH"
_BLOCKED = "BROWSER_CONSOLE_P1_BLOCKED"

WEB_MAP = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"
TG_MAP = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_map.js"
UI_CORE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js"
WEB_MANIFEST = ROOT / "clients" / "game_api" / "web_ui" / "assets" / "generated" / "manifest.json"
TG_MANIFEST = ROOT / "clients" / "telegram_mini_app" / "static" / "assets" / "generated" / "manifest.json"

_STEP_POINTS: dict[str, int] = {
    "web_selbox_null_guard": 18,
    "telegram_selbox_null_guard": 12,
    "health_endpoint_order": 18,
    "health_legacy_fallback_only": 10,
    "web_asset_manifest_fallback": 18,
    "telegram_asset_manifest_fallback": 8,
    "manifest_shape": 8,
    "known_console_noise_patterns_absent": 8,
}

_BAD_SELBOX_PATTERN = 'window.__AURION_$("selBox").innerText'
_EXPECTED_HEALTH_ORDER = "const urls = [base + '/api/game/health', base + '/api/health', base + '/health'];"


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required UI file missing: {path}")
    return path.read_text(encoding="utf-8")


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"required manifest missing: {path}")
    raw = path.read_text(encoding="utf-8")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f"manifest must be a JSON object: {path}")
    return value


def _suggested_fix(name: str) -> str:
    fixes = {
        "web_selbox_null_guard": "Guard all web ui_map.js #selBox innerText writes with a local element null check.",
        "telegram_selbox_null_guard": "Keep Telegram ui_map.js parity with guarded #selBox writes.",
        "health_endpoint_order": "Probe /api/game/health first, then /api/health, then legacy /health.",
        "health_legacy_fallback_only": "Do not place legacy /health before stable API health endpoints.",
        "web_asset_manifest_fallback": "Keep clients/game_api/web_ui/assets/generated/manifest.json as a fallback manifest.",
        "telegram_asset_manifest_fallback": "Keep Telegram static fallback manifest for parity.",
        "manifest_shape": "Fallback manifests must expose schema/generated/fallback/buildings/terrain/units/meta.categories.",
        "known_console_noise_patterns_absent": "Remove direct null-unsafe #selBox writes and avoid /health-first polling.",
        "tunnel_health_probe": "Check that the supplied base URL serves stable read-only health endpoints.",
        "tunnel_asset_manifest_probe": "Check that the supplied base URL serves /game/assets/generated/manifest.json in single-domain public mode.",
    }
    return fixes.get(str(name), "Repair the browser console hardening contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_browser_console(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {"web_selbox_null_guard", "health_endpoint_order", "web_asset_manifest_fallback", "manifest_shape"}
    if int(score) >= 90 and not failed:
        return _PASS
    if failed & blockers or int(score) < 70:
        return _BLOCKED
    return _NEEDS


def _manifest_shape_ok(value: Mapping[str, Any]) -> bool:
    meta = value.get("meta")
    return (
        value.get("schema") == "aurion_asset_manifest_v1"
        and value.get("generated") is False
        and value.get("fallback") is True
        and isinstance(value.get("buildings"), dict)
        and isinstance(value.get("terrain"), dict)
        and isinstance(value.get("units"), dict)
        and isinstance(meta, dict)
        and isinstance(meta.get("categories"), dict)
    )


def _friction_points(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for step in steps:
        if bool(step.get("ok")):
            continue
        name = str(step.get("name") or "unknown")
        severity = "P1" if name not in {"known_console_noise_patterns_absent"} else "P2"
        out.append({
            "severity": severity,
            "surface": "browser_console",
            "summary": f"Browser console hardening issue: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _validate_base_url(base_url: Optional[str]) -> Optional[str]:
    if base_url is None or str(base_url).strip() == "":
        return None
    value = str(base_url).strip().rstrip("/")
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("--base-url must be an absolute http(s) URL")
    return value


def _probe_url(url: str, *, timeout: float = 2.0) -> dict[str, Any]:
    req = Request(url, headers={"User-Agent": "AurionBrowserConsoleP1Hardening/1.0"})
    try:
        with urlopen(req, timeout=timeout) as resp:  # nosec - optional read-only operator probe
            return {"url": url, "ok": 200 <= int(resp.status) < 400, "status": int(resp.status), "detail": "http response"}
    except HTTPError as exc:
        return {"url": url, "ok": False, "status": int(exc.code), "detail": "http error"}
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        return {"url": url, "ok": False, "status": None, "detail": f"{type(exc).__name__}: {exc}"}


def _optional_tunnel_steps(base_url: Optional[str]) -> list[dict[str, Any]]:
    base = _validate_base_url(base_url)
    if base is None:
        return []
    health_urls = [base + "/api/game/health", base + "/api/health"]
    health_results = [_probe_url(u) for u in health_urls]
    manifest_result = _probe_url(base + "/game/assets/generated/manifest.json")
    return [
        {
            "name": "tunnel_health_probe",
            "ok": any(bool(r.get("ok")) for r in health_results),
            "points": 0,
            "detail": "read-only health probe over supplied base URL",
            "suggested_fix": _suggested_fix("tunnel_health_probe"),
            "evidence": {"results": health_results},
        },
        {
            "name": "tunnel_asset_manifest_probe",
            "ok": bool(manifest_result.get("ok")),
            "points": 0,
            "detail": "read-only asset manifest probe over supplied base URL",
            "suggested_fix": _suggested_fix("tunnel_asset_manifest_probe"),
            "evidence": manifest_result,
        },
    ]


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "browser_console_p1_hardening_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    lines = [
        "# Aurion Browser Console P1 Hardening Gate v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('browser_console_hardening_score')}` / 100",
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
    (report_dir / "browser_console_p1_hardening_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    rows = []
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            cls = "ok" if step.get("ok") else "bad"
            rows.append("<tr>" + f"<td class='{cls}'>{html.escape('PASS' if step.get('ok') else 'FAIL')}</td>" + f"<td>{html.escape(str(step.get('name') or ''))}</td>" + f"<td>{html.escape(str(step.get('detail') or ''))}</td>" + f"<td>{int(step.get('points') or 0)}</td>" + "</tr>")
    html_doc = f"""<!doctype html><html><head><meta charset='utf-8'><title>Aurion Browser Console P1 Hardening</title><style>body{{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}}.ok{{color:#86efac}}.bad{{color:#fca5a5}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}}</style></head><body><h1>Aurion Browser Console P1 Hardening Gate v1</h1><p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p><p><b>Score:</b> <code>{int(doc.get('browser_console_hardening_score') or 0)}/100</code></p><table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table></body></html>"""
    (report_dir / "browser_console_p1_hardening_v1.html").write_text(html_doc, encoding="utf-8")


def run_browser_console_hardening(*, report_dir: Path, base_url: Optional[str] = None) -> dict[str, Any]:
    web_map = _read(WEB_MAP)
    tg_map = _read(TG_MAP)
    ui_core = _read(UI_CORE)
    web_manifest = _load_json(WEB_MANIFEST)
    tg_manifest = _load_json(TG_MANIFEST)

    web_direct_writes = web_map.count(_BAD_SELBOX_PATTERN)
    tg_direct_writes = tg_map.count(_BAD_SELBOX_PATTERN)
    health_order_pos = ui_core.find(_EXPECTED_HEALTH_ORDER)
    legacy_first_pos = ui_core.find("const urls = [base + '/health'")
    steps = [
        _step("web_selbox_null_guard", web_direct_writes == 0 and "selBoxUnknown" in web_map and "selBoxOccupied" in web_map and "selBoxRating" in web_map, "Web map selection uses null-safe #selBox guards.", evidence={"direct_writes": web_direct_writes}),
        _step("telegram_selbox_null_guard", tg_direct_writes == 0 and "selBoxUnknown" in tg_map and "selBoxOccupied" in tg_map and "selBoxRating" in tg_map, "Telegram map selection keeps #selBox null-guard parity.", evidence={"direct_writes": tg_direct_writes}),
        _step("health_endpoint_order", health_order_pos >= 0, "Health polling probes /api/game/health then /api/health then legacy /health.", evidence={"expected_order_found": health_order_pos >= 0}),
        _step("health_legacy_fallback_only", legacy_first_pos < 0 and ui_core.find("base + '/health'") > ui_core.find("base + '/api/health'"), "Legacy /health is present only after stable endpoints.", evidence={"legacy_first_pattern_found": legacy_first_pos >= 0}),
        _step("web_asset_manifest_fallback", WEB_MANIFEST.is_file(), "Web UI fallback asset manifest exists."),
        _step("telegram_asset_manifest_fallback", TG_MANIFEST.is_file(), "Telegram fallback asset manifest exists."),
        _step("manifest_shape", _manifest_shape_ok(web_manifest) and _manifest_shape_ok(tg_manifest), "Fallback manifests have the canonical minimal shape."),
        _step("known_console_noise_patterns_absent", web_direct_writes == 0 and tg_direct_writes == 0 and legacy_first_pos < 0, "Known browser console P1/P2 patterns are absent in static UI sources."),
    ]
    steps.extend(_optional_tunnel_steps(base_url))
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step["name"]) for step in steps if not bool(step.get("ok"))]
    # Optional tunnel probes are diagnostics and must not lower the static score.
    static_failed = [name for name in failed if not name.startswith("tunnel_")]
    verdict = classify_browser_console(score, static_failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS and not static_failed,
        "verdict": verdict,
        "browser_console_hardening_score": score,
        "max_score": 100,
        "failed_steps": failed,
        "static_failed_steps": static_failed,
        "friction_points": _friction_points([step for step in steps if not str(step.get("name", "")).startswith("tunnel_")]),
        "steps": steps,
        "guardrails": [
            "This gate hardens known browser console P1/P2 issues only.",
            "It cannot prove fun or visual quality.",
            "Optional tunnel probes are read-only ops diagnostics, not Core truth.",
        ],
        "determinism": {"static_mode": "deterministic", "network": "optional read-only base-url probe", "random": False, "wall_clock_used_for_truth": False, "direct_core_state_mutation": False},
        "side_effects": ["writes reports/browser_console_p1_hardening/* only"],
    }
    out_dir = guard_repo_write(Path(report_dir).resolve())
    _write_reports(doc, out_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion Browser Console P1 Hardening Gate v1")
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "browser_console_p1_hardening"))
    parser.add_argument("--base-url", default=None, help="optional read-only local/ngrok base URL probe")
    args = parser.parse_args(argv)
    try:
        doc = run_browser_console_hardening(report_dir=Path(str(args.report_dir)), base_url=args.base_url)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"BROWSER_CONSOLE_P1_BLOCKED: {type(exc).__name__}: {exc}")
        return 2
    print(f"{doc['verdict']}, score {doc['browser_console_hardening_score']}/100")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
