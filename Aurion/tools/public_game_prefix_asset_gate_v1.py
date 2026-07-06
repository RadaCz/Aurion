"""Aurion Public Game Prefix Asset Gate v1.

Browser-truth hardening for the single-domain /game/ route. The local reverse
proxy strips the /game prefix before forwarding to the game server. Therefore
player UI asset references inside /game/ must be prefix-safe:

  - relative ui/modules/... scripts resolve as /game/ui/modules/... publicly;
  - relative assets/generated/... manifests resolve as /game/assets/... publicly;
  - root-absolute /ui/... or /assets/... would hit the portal route and can 404.

Static mode is deterministic and is the gate source. Optional --base-url is a
read-only operator probe for an ngrok/staging URL.
"""

from __future__ import annotations

import argparse
import html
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
from tools.local_reverse_proxy_v1 import GAME, PORTAL, route

_SCHEMA = "public_game_prefix_asset_gate_v1"
_PASS = "PUBLIC_GAME_PREFIX_ASSETS_PASS"
_NEEDS = "PUBLIC_GAME_PREFIX_ASSETS_NEEDS_POLISH"
_BLOCKED = "PUBLIC_GAME_PREFIX_ASSETS_BLOCKED"

INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
WEB_MAP = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_map.js"
WEB_CORE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "ui_core_impl.js"
TG_MAP = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_map.js"
TG_CORE = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "ui_core_impl.js"
STAGE = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_stage_shell_v26.js"
WEB_MANIFEST = ROOT / "clients" / "game_api" / "web_ui" / "assets" / "generated" / "manifest.json"
TG_MANIFEST = ROOT / "clients" / "telegram_mini_app" / "static" / "assets" / "generated" / "manifest.json"

_STEP_POINTS: dict[str, int] = {
    "stage_shell_relative_script": 16,
    "stage_shell_no_root_absolute_script": 16,
    "stage_shell_file_exists": 8,
    "web_manifest_relative_fetch": 14,
    "telegram_manifest_relative_fetch": 8,
    "no_root_absolute_manifest_fetch": 14,
    "fallback_manifests_exist": 8,
    "proxy_game_asset_route_contract": 8,
    "proxy_root_asset_route_known_portal": 4,
    "console_404_patterns_guarded": 4,
}


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"required file missing: {path}")
    return path.read_text(encoding="utf-8")


def _suggested_fix(name: str) -> str:
    fixes = {
        "stage_shell_relative_script": "Load the stage shell as ui/modules/ui_stage_shell_v26.js so /game/ resolves it under the game prefix.",
        "stage_shell_no_root_absolute_script": "Do not use /ui/modules/ui_stage_shell_v26.js from /game/; it routes to the portal root in single-domain mode.",
        "stage_shell_file_exists": "Keep clients/game_api/web_ui/ui/modules/ui_stage_shell_v26.js in the game web bundle.",
        "web_manifest_relative_fetch": "Fetch assets/generated/manifest.json relatively from the web UI so /game/assets/... is requested publicly.",
        "telegram_manifest_relative_fetch": "Keep Telegram/static parity with relative assets/generated/manifest.json fetches.",
        "no_root_absolute_manifest_fetch": "Remove fetch('/assets/generated/manifest.json') and fetch(\"/assets/generated/manifest.json\") from UI sources.",
        "fallback_manifests_exist": "Keep fallback manifest.json files under both game web UI and Telegram static assets/generated/.",
        "proxy_game_asset_route_contract": "The local reverse proxy must route /game/ui/... and /game/assets/... to the game backend after prefix strip.",
        "proxy_root_asset_route_known_portal": "Root /ui/... and /assets/... are portal paths; do not depend on them for the /game/ UI.",
        "console_404_patterns_guarded": "Guard the known console 404 causes: root-absolute stage shell script and root-absolute asset manifest fetch.",
        "tunnel_stage_shell_probe": "Check the supplied base URL serves /game/ui/modules/ui_stage_shell_v26.js with 2xx/3xx.",
        "tunnel_asset_manifest_probe": "Check the supplied base URL serves /game/assets/generated/manifest.json with 2xx/3xx.",
    }
    return fixes.get(str(name), "Repair the public /game/ asset prefix contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_public_game_prefix_assets(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {
        "stage_shell_relative_script",
        "stage_shell_no_root_absolute_script",
        "stage_shell_file_exists",
        "web_manifest_relative_fetch",
        "no_root_absolute_manifest_fetch",
        "proxy_game_asset_route_contract",
    }
    if int(score) >= 90 and not failed:
        return _PASS
    if failed & blockers or int(score) < 70:
        return _BLOCKED
    return _NEEDS


def _friction_points(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for step in steps:
        if bool(step.get("ok")):
            continue
        name = str(step.get("name") or "unknown")
        severity = "P1" if name not in {"proxy_root_asset_route_known_portal"} else "P2"
        out.append({
            "severity": severity,
            "surface": "public_game_prefix_assets",
            "summary": f"/game/ public asset path issue: {name}",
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
    req = Request(url, headers={"User-Agent": "AurionPublicGamePrefixAssetGate/1.0"})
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
    stage = _probe_url(base + "/game/ui/modules/ui_stage_shell_v26.js")
    manifest = _probe_url(base + "/game/assets/generated/manifest.json")
    return [
        {
            "name": "tunnel_stage_shell_probe",
            "ok": bool(stage.get("ok")),
            "points": 0,
            "detail": "read-only /game/ stage shell asset probe over supplied base URL",
            "suggested_fix": _suggested_fix("tunnel_stage_shell_probe"),
            "evidence": stage,
        },
        {
            "name": "tunnel_asset_manifest_probe",
            "ok": bool(manifest.get("ok")),
            "points": 0,
            "detail": "read-only /game/ asset manifest probe over supplied base URL",
            "suggested_fix": _suggested_fix("tunnel_asset_manifest_probe"),
            "evidence": manifest,
        },
    ]


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "public_game_prefix_asset_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    lines = [
        "# Aurion Public Game Prefix Asset Gate v1",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('public_game_prefix_asset_score')}` / 100",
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
    (report_dir / "public_game_prefix_asset_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows = []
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
    html_doc = f"""<!doctype html><html><head><meta charset='utf-8'><title>Aurion Public Game Prefix Asset Gate</title><style>body{{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}}.ok{{color:#86efac}}.bad{{color:#fca5a5}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}}</style></head><body><h1>Aurion Public Game Prefix Asset Gate v1</h1><p>Verdict: <b>{html.escape(str(doc.get('verdict')))}</b></p><p>Score: <b>{int(doc.get('public_game_prefix_asset_score') or 0)}/100</b></p><table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table></body></html>"""
    (report_dir / "public_game_prefix_asset_gate_v1.html").write_text(html_doc, encoding="utf-8")


def run_public_game_prefix_asset_gate(*, report_dir: Path, base_url: Optional[str] = None) -> dict[str, Any]:
    guard_repo_write(report_dir)
    index = _read(INDEX)
    web_map = _read(WEB_MAP)
    web_core = _read(WEB_CORE)
    tg_map = _read(TG_MAP)
    tg_core = _read(TG_CORE)

    stage_route = route("/game/ui/modules/ui_stage_shell_v26.js")
    manifest_route = route("/game/assets/generated/manifest.json")
    root_stage_route = route("/ui/modules/ui_stage_shell_v26.js")
    root_manifest_route = route("/assets/generated/manifest.json")

    abs_stage = '/ui/modules/ui_stage_shell_v26.js' in index
    rel_stage = 'src="ui/modules/ui_stage_shell_v26.js"' in index or "src='ui/modules/ui_stage_shell_v26.js'" in index
    absolute_manifest_patterns = (
        "fetch('/assets/generated/manifest.json'",
        'fetch("/assets/generated/manifest.json"',
    )
    web_relative_manifest = "fetch('assets/generated/manifest.json'" in web_map and 'fetch("assets/generated/manifest.json"' in web_core
    tg_relative_manifest = "fetch('assets/generated/manifest.json'" in tg_map and 'fetch("assets/generated/manifest.json"' in tg_core
    absolute_manifest_hits = [
        rel for rel, src in (
            ("clients/game_api/web_ui/ui/modules/ui_map.js", web_map),
            ("clients/game_api/web_ui/ui/ui_core_impl.js", web_core),
            ("clients/telegram_mini_app/static/ui/modules/ui_map.js", tg_map),
            ("clients/telegram_mini_app/static/ui/ui_core_impl.js", tg_core),
        )
        if any(pattern in src for pattern in absolute_manifest_patterns)
    ]

    proxy_game_ok = stage_route == (GAME, "/ui/modules/ui_stage_shell_v26.js") and manifest_route == (GAME, "/assets/generated/manifest.json")
    proxy_root_portal = root_stage_route[0] == PORTAL and root_manifest_route[0] == PORTAL

    steps = [
        _step("stage_shell_relative_script", rel_stage, "index.html loads stage shell through a relative path for /game/ prefix safety."),
        _step("stage_shell_no_root_absolute_script", not abs_stage, "index.html does not load the stage shell from root-absolute /ui/... ."),
        _step("stage_shell_file_exists", STAGE.is_file(), "stage shell JS exists in the game web UI bundle."),
        _step("web_manifest_relative_fetch", web_relative_manifest, "web UI fetches assets/generated/manifest.json relatively."),
        _step("telegram_manifest_relative_fetch", tg_relative_manifest, "Telegram/static UI keeps relative asset manifest fetch parity."),
        _step("no_root_absolute_manifest_fetch", not absolute_manifest_hits, "UI sources do not fetch /assets/generated/manifest.json from portal root.", evidence={"hits": absolute_manifest_hits}),
        _step("fallback_manifests_exist", WEB_MANIFEST.is_file() and TG_MANIFEST.is_file(), "fallback manifests exist under game web UI and Telegram static paths."),
        _step("proxy_game_asset_route_contract", proxy_game_ok, "/game/ui/... and /game/assets/... route to game backend after prefix strip.", evidence={"stage_route": stage_route, "manifest_route": manifest_route}),
        _step("proxy_root_asset_route_known_portal", proxy_root_portal, "root /ui/... and /assets/... are portal paths, so player UI must not depend on them.", evidence={"root_stage_route": root_stage_route, "root_manifest_route": root_manifest_route}),
        _step("console_404_patterns_guarded", rel_stage and not abs_stage and not absolute_manifest_hits, "Known ngrok/browser 404 causes are guarded statically."),
    ]
    steps.extend(_optional_tunnel_steps(base_url))

    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step["name"]) for step in steps if not bool(step.get("ok"))]
    static_failed = [name for name in failed if not name.startswith("tunnel_")]
    verdict = classify_public_game_prefix_assets(score, static_failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS and not static_failed,
        "verdict": verdict,
        "public_game_prefix_asset_score": score,
        "max_score": 100,
        "failed_steps": failed,
        "static_failed_steps": static_failed,
        "friction_points": _friction_points([step for step in steps if not str(step.get("name", "")).startswith("tunnel_")]),
        "steps": steps,
        "guardrails": [
            "This gate proves public /game/ asset path safety, not fun.",
            "Static checks do not mutate game state or Core truth.",
            "Optional tunnel probes are read-only ops diagnostics and do not lower the static score.",
        ],
        "determinism": {
            "static_mode": "deterministic",
            "network": "none unless --base-url is supplied for read-only ops probe",
            "random": "none",
            "wall_clock_truth": False,
            "direct_core_state_mutation": False,
        },
        "side_effects": [str(report_dir.relative_to(ROOT)) if report_dir.is_relative_to(ROOT) else str(report_dir)],
    }
    _write_reports(doc, report_dir)
    return doc


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "public_game_prefix_assets"))
    parser.add_argument("--base-url", default=None)
    args = parser.parse_args()
    try:
        doc = run_public_game_prefix_asset_gate(report_dir=Path(str(args.report_dir)), base_url=args.base_url)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"PUBLIC_GAME_PREFIX_ASSETS_BLOCKED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(f"{doc['verdict']}, score {doc['public_game_prefix_asset_score']}/100")
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
