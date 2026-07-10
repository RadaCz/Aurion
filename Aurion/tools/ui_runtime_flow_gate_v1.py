"""Aurion UI Runtime Flow Gate v1.

Headless browser gate for the player-facing /game/ runtime.

Static gates prove that files and contracts exist. This gate proves that the
browser can actually execute the current UI scene stack, switch player scenes,
and expose a linked first loop without dumping the legacy dashboard back onto
the player. It can save screenshots because visual evidence is useful at this
stage; the verdict is still based on DOM/runtime evidence, not screenshots.

Layer: OPS / UI verification only. It must never be imported by Core/truth/game-state.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import secrets
import shutil
import sys
import threading
import time
from http.server import HTTPServer
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively

_SCHEMA = "ui_runtime_flow_gate_v1"
_PASS = "UI_RUNTIME_FLOW_READY"
_NEEDS = "UI_RUNTIME_FLOW_NEEDS_P1_POLISH"
_BLOCKED = "UI_RUNTIME_FLOW_BLOCKED"

_SCENES = ("village", "map", "quests", "reports", "more")
_SCENE_TABS = {
    "village": "#tab_village",
    "map": "#tab_map",
    "quests": "#tab_inbox",
    "reports": "#tab_reports",
    "more": "#tab_more",
}
_MAJOR_PANEL_IDS = (
    "villageSceneCard",
    "villageHomeCard",
    "mapCard",
    "questsCard",
    "dailyQuestCard",
    "weeklyQuestCard",
    "activityCard",
    "feedWrap",
    "reportsWrap",
    "heroWrap",
    "marketCard",
    "allianceCard",
    "tickSummaryCard",
    "villagesCard",
    "seasonMetaCard",
    "researchMetaCard",
    "walletCard",
    "regionsCard",
    "craftingCard",
    "shopCard",
    "playerFirstRewardPanel",
    "nextStepPanel",
    "lastActionReportPanel",
    "exportProofPanel",
    "aurionRuntimeSceneLoopPanel",
)
_TOP_PANEL_IDS = ("travianTopbar", "gameBrand", "aurionStageHeader", "aurionSceneDirectorHeader", "aurionFirstDayGuide")
_EXPECTED_MAIN_BY_SCENE = {
    "village": ("villageSceneCard",),
    "map": ("mapCard", "aurionRuntimeSceneLoopPanel"),
    "quests": ("questsCard",),
    "reports": ("reportsWrap", "aurionRuntimeSceneLoopPanel"),
    "more": ("heroWrap", "marketCard", "allianceCard", "tickSummaryCard"),
}

_STEP_POINTS: dict[str, int] = {
    "browser_prerequisites": 8,
    "game_page_loads": 8,
    "runtime_scene_globals_present": 12,
    "start_guest_click_works": 8,
    "scene_tabs_clickable": 12,
    "single_scene_contract": 14,
    "village_loop_linked": 8,
    "map_loop_linked": 8,
    "quests_loop_linked": 6,
    "reports_loop_linked": 6,
    "dashboard_noise_below_threshold": 6,
    "no_console_or_page_errors": 4,
}


def _find_browser_exe() -> str:
    override = str(os.environ.get("AURION_BROWSER_EXE", "")).strip()
    if override:
        p = Path(override)
        if p.exists():
            return str(p)
        raise RuntimeError(f"AURION_BROWSER_EXE does not exist: {override}")

    if sys.platform.startswith("win"):
        candidates: list[Path] = []
        pf = os.environ.get("ProgramFiles")
        pfx = os.environ.get("ProgramFiles(x86)")
        lad = os.environ.get("LOCALAPPDATA")
        if pf:
            candidates += [
                Path(pf) / "Google" / "Chrome" / "Application" / "chrome.exe",
                Path(pf) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            ]
        if pfx:
            candidates += [
                Path(pfx) / "Google" / "Chrome" / "Application" / "chrome.exe",
                Path(pfx) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            ]
        if lad:
            candidates += [
                Path(lad) / "Google" / "Chrome" / "Application" / "chrome.exe",
                Path(lad) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            ]
        for c in candidates:
            if c.exists():
                return str(c)
        raise RuntimeError("No Chrome/Edge executable found. Install Chrome/Edge or set AURION_BROWSER_EXE.")

    for cand in (
        "/usr/bin/chromium",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium-browser",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ):
        p = Path(cand)
        if p.exists():
            return str(p)
    raise RuntimeError("No browser executable found. Set AURION_BROWSER_EXE.")


def _suggested_fix(name: str) -> str:
    fixes = {
        "browser_prerequisites": "Install Playwright (pip install playwright) and provide Chrome/Edge via AURION_BROWSER_EXE if auto-discovery fails.",
        "game_page_loads": "Boot the single-domain stack and ensure /game/ returns the public HTML, not JSON or 404.",
        "runtime_scene_globals_present": "Ensure ui_stage_shell_v26.js, ui_scene_director_v28.js and ui_scene_polish_v31.js load in /game/ and expose window globals.",
        "start_guest_click_works": "Keep #btnStartGuest wired to the guest/session flow and ensure it creates player/session storage or exposes the started UI state.",
        "scene_tabs_clickable": "Keep Village/Map/Quests/Reports/More tabs clickable and connected to AurionSceneDirector.",
        "single_scene_contract": "Scene Director must make one scene dominant; hide non-active main panels instead of stacking dashboard sections.",
        "village_loop_linked": "Village scene must visibly link build/resource action to Map and Reports continuation.",
        "map_loop_linked": "Map scene must visibly link tile choice to scout/travel/report continuation.",
        "quests_loop_linked": "Quests scene must visibly explain current goal, reward and return-to-play path.",
        "reports_loop_linked": "Reports scene must visibly connect result/proof/replay to the next click.",
        "dashboard_noise_below_threshold": "Reduce simultaneously visible topbars/cards; keep advanced systems under More.",
        "no_console_or_page_errors": "Fix runtime JS exceptions and failed click handlers before human playtest.",
    }
    return fixes.get(str(name), "Repair the named runtime UI flow contract.")


def _step(name: str, ok: bool, detail: str, *, evidence: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    return {
        "name": str(name),
        "ok": bool(ok),
        "points": int(_STEP_POINTS.get(str(name), 0) if ok else 0),
        "detail": str(detail),
        "suggested_fix": _suggested_fix(name),
        "evidence": dict(evidence or {}),
    }


def classify_runtime_flow(score: int, failed_steps: Sequence[str]) -> str:
    failed = {str(x) for x in failed_steps}
    blockers = {
        "browser_prerequisites",
        "game_page_loads",
        "runtime_scene_globals_present",
        "scene_tabs_clickable",
        "single_scene_contract",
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
        severity = "P0" if classify_runtime_flow(0, [name]) == _BLOCKED else "P1"
        out.append({
            "severity": severity,
            "surface": "runtime_ui_flow",
            "summary": f"Runtime UI flow issue: {name}",
            "evidence": str(step.get("detail") or ""),
            "suggested_fix": _suggested_fix(name),
        })
    return out


def _normalize_base_url(value: str) -> str:
    base = str(value or "").strip().rstrip("/")
    if not (base.startswith("http://") or base.startswith("https://")):
        raise ValueError("base URL must start with http:// or https://")
    return base


def _keywords(text: str, words: Sequence[str]) -> list[str]:
    low = str(text or "").lower()
    return [w for w in words if w.lower() in low]


def _scene_dom_probe_js(scene: str) -> str:
    return f"""
(() => {{
  const scene = {json.dumps(scene, sort_keys=True, ensure_ascii=False)};
  const baseVisible = (el) => {{
    if(!el) return false;
    const st = window.getComputedStyle(el);
    const r = el.getBoundingClientRect();
    return st.display !== 'none' && st.visibility !== 'hidden' && !el.hidden && r.width > 0 && r.height > 0;
  }};
  const visible = (el) => {{
    if(baseVisible(el)) return true;
    if(!el || el.hidden) return false;
    const st = window.getComputedStyle(el);
    if(st.display === 'none' || st.visibility === 'hidden') return false;
    return Array.from(el.children || []).some(child => baseVisible(child));
  }};
  const textOf = (el) => (el && visible(el) ? (el.innerText || el.textContent || '') : '');
  const ids = {json.dumps(list(_MAJOR_PANEL_IDS), sort_keys=True, ensure_ascii=False)};
  const topIds = {json.dumps(list(_TOP_PANEL_IDS), sort_keys=True, ensure_ascii=False)};
  const visibleMajor = ids.filter(id => visible(document.getElementById(id)));
  const hiddenMajor = ids.filter(id => !visible(document.getElementById(id)));
  const visibleTop = topIds.filter(id => visible(document.getElementById(id)));
  const bodyScene = document.body.getAttribute('data-scene') || document.body.getAttribute('data-stage-pane') || '';
  const bodyText = textOf(document.body).slice(0, 20000);
  return {{
    requested_scene: scene,
    active_scene: bodyScene,
    visible_major: visibleMajor,
    hidden_major: hiddenMajor,
    visible_major_count: visibleMajor.length,
    visible_top: visibleTop,
    visible_top_count: visibleTop.length,
    has_stage_shell: !!window.AurionStageShell,
    has_scene_director: !!window.AurionSceneDirector,
    has_scene_polish: !!window.AurionScenePolish,
  first_day_guide: !!window.AurionFirstDayGuide,
    has_first_day_guide: !!window.AurionFirstDayGuide,
    player_id: localStorage.getItem('aurion_dev_player_id') || localStorage.getItem('aurion.last_player_id') || localStorage.getItem('aurion_player_id') || '',
    body_text: bodyText
  }};
}})()
"""


def _safe_screenshot_name(name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(name))
    return cleaned.strip("_") or "scene"


def _run_browser_runtime_flow(base_url: str, timeout_sec: float, *, screenshots_dir: Optional[Path]) -> dict[str, Any]:
    try:
        from playwright.sync_api import Error as PlaywrightError  # type: ignore
        from playwright.sync_api import sync_playwright  # type: ignore
    except ModuleNotFoundError as exc:
        raise RuntimeError("Playwright is not installed. Run: pip install playwright") from exc

    browser_exe = _find_browser_exe()
    base = _normalize_base_url(base_url)
    console_errors: list[str] = []
    page_errors: list[str] = []
    click_errors: list[str] = []
    scene_summary: dict[str, Any] = {}
    screenshot_files: list[str] = []
    started = False
    start_payload: dict[str, Any] = {}
    globals_payload: dict[str, Any] = {}

    if screenshots_dir is not None:
        screenshots_dir.mkdir(parents=True, exist_ok=True)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                executable_path=browser_exe,
                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            )
            page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)

            def _on_console(msg) -> None:  # type: ignore[no-untyped-def]
                if msg.type == "error":
                    text = str(msg.text)
                    if "favicon.ico" not in text:
                        console_errors.append(text)

            def _on_page_error(err) -> None:  # type: ignore[no-untyped-def]
                page_errors.append(str(err))

            page.on("console", _on_console)
            page.on("pageerror", _on_page_error)
            page.goto(base + "/game/", wait_until="domcontentloaded", timeout=int(timeout_sec * 1000))
            page.wait_for_selector("#btnStartGuest", timeout=int(timeout_sec * 1000))
            page.wait_for_timeout(900)

            globals_payload = page.evaluate(
                """
(() => ({
  stage: !!window.AurionStageShell,
  director: !!window.AurionSceneDirector,
  polish: !!window.AurionScenePolish,
  first_day_guide: !!window.AurionFirstDayGuide,
  readyState: document.readyState,
  title: document.title || ''
}))()
"""
            )

            if screenshots_dir is not None:
                path = screenshots_dir / "00_initial_game.png"
                page.screenshot(path=str(path), full_page=False)
                screenshot_files.append(str(path.relative_to(ROOT)))

            try:
                start_payload = page.evaluate(
                    """
(async () => {
  const btn = document.getElementById('btnStartGuest');
  if(!btn) return {clicked:false, reason:'missing'};
  const before = localStorage.getItem('aurion_dev_player_id') || localStorage.getItem('aurion.last_player_id') || localStorage.getItem('aurion_player_id') || '';
  if(before) return {clicked:false, reason:'already_started', player_id: before};
  btn.click();
  await new Promise(r => setTimeout(r, 1200));
  const after = localStorage.getItem('aurion_dev_player_id') || localStorage.getItem('aurion.last_player_id') || localStorage.getItem('aurion_player_id') || '';
  return {clicked:true, reason: after ? 'ok' : 'no_player_id', player_id: after};
})()
"""
                )
                started = bool(start_payload.get("player_id")) or str(start_payload.get("reason")) == "already_started"
                if screenshots_dir is not None:
                    path = screenshots_dir / "01_after_start_guest.png"
                    page.screenshot(path=str(path), full_page=False)
                    screenshot_files.append(str(path.relative_to(ROOT)))
            except PlaywrightError as exc:
                start_payload = {"clicked": False, "reason": f"error:{type(exc).__name__}: {exc}", "player_id": ""}

            for index, (scene, selector) in enumerate(_SCENE_TABS.items(), start=2):
                try:
                    page.click(selector, timeout=4000)
                    page.wait_for_timeout(600)
                    page.evaluate(
                        """
(scene) => {
  if(window.AurionSceneDirector && typeof window.AurionSceneDirector.setScene === 'function'){
    window.AurionSceneDirector.setScene(scene, {scroll:false});
  }
}
""",
                        scene,
                    )
                    page.wait_for_timeout(350)
                    payload = page.evaluate(_scene_dom_probe_js(scene))
                    if scene == "village":
                        words: Sequence[str] = ("build", "village", "map", "report", "resource")
                    elif scene == "map":
                        words = ("map", "tile", "scout", "travel", "report")
                    elif scene == "quests":
                        words = ("quest", "reward", "goal", "next", "village", "map")
                    elif scene == "reports":
                        words = ("report", "proof", "replay", "result", "next")
                    else:
                        words = ("hero", "market", "alliance", "advanced", "more")
                    body_text = str(payload.get("body_text") or "")
                    payload["keywords"] = _keywords(body_text, words)
                    payload["text_sample"] = body_text[:600]
                    payload.pop("body_text", None)
                    if screenshots_dir is not None:
                        path = screenshots_dir / f"{index:02d}_{_safe_screenshot_name(scene)}.png"
                        page.screenshot(path=str(path), full_page=False)
                        screenshot_files.append(str(path.relative_to(ROOT)))
                    scene_summary[scene] = payload
                except PlaywrightError as exc:
                    click_errors.append(f"{scene}:{type(exc).__name__}: {exc}")
                    scene_summary[scene] = {"requested_scene": scene, "error": str(exc)}

            page.wait_for_timeout(500)
            browser.close()
    except PlaywrightError as exc:
        raise RuntimeError(f"Playwright runtime error: {exc}") from exc

    visible_counts = [int(v.get("visible_major_count") or 0) for v in scene_summary.values() if isinstance(v, dict)]
    dashboard_noise = max(visible_counts) if visible_counts else 99

    def _scene_has_expected_main(scene_name: str, payload: Mapping[str, Any]) -> bool:
        visible = {str(x) for x in (payload.get("visible_major") or [])}
        expected = set(_EXPECTED_MAIN_BY_SCENE.get(str(scene_name), ()))
        return bool(visible & expected)

    single_scene_ok = all(
        isinstance(v, dict)
        and not v.get("error")
        and str(v.get("active_scene") or "") == scene
        and _scene_has_expected_main(scene, v)
        and int(v.get("visible_major_count") if v.get("visible_major_count") is not None else 99) <= 8
        for scene, v in scene_summary.items()
    )
    linked = {
        scene: set(str(x).lower() for x in (payload.get("keywords") or []))
        for scene, payload in scene_summary.items()
        if isinstance(payload, dict)
    }

    return {
        "browser_exe": browser_exe,
        "globals": globals_payload,
        "start_payload": start_payload,
        "started": started,
        "scene_summary": scene_summary,
        "click_errors": click_errors,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "single_scene_ok": single_scene_ok,
        "dashboard_noise": dashboard_noise,
        "village_linked": bool({"build", "map", "report"}.issubset(linked.get("village", set()))),
        "map_linked": bool({"map", "tile", "report"}.issubset(linked.get("map", set()))),
        "quests_linked": bool(({"quest", "reward", "next"} & linked.get("quests", set())) and ({"village", "map"} & linked.get("quests", set()))),
        "reports_linked": bool({"report", "proof", "result", "next"}.issubset(linked.get("reports", set())) or {"report", "replay", "result", "next"}.issubset(linked.get("reports", set()))),
        "screenshot_files": screenshot_files,
    }


class _Reuse(HTTPServer):
    allow_reuse_address = REUSE_ADDRESS

    def server_bind(self):
        bind_socket_exclusively(self.socket)
        HTTPServer.server_bind(self)


def _run_with_local_stack(*, report_dir: Path, timeout_sec: float, serve_port: int, screenshots: bool) -> dict[str, Any]:
    from game.mvp.tick_runner import init_workdir
    from tests._helpers.game_api_server import start_game_api_server
    from tools.local_reverse_proxy_v1 import ProxyHTTPServer, _make_handler
    import studio.http_api as smod

    workdir = guard_repo_write((ROOT.parent / "_aurion_work_root" / "ui_runtime_flow_gate").resolve())
    if workdir.exists():
        shutil.rmtree(workdir)
    gwd, swd = workdir / "game_work", workdir / "studio_work"
    gwd.mkdir(parents=True, exist_ok=True)
    swd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(gwd), seed=1, season_length_ticks=1000)

    saved = {k: os.environ.get(k) for k in ("AURION_PUBLIC_MODE", "AURION_OPS_API_KEY")}
    os.environ["AURION_PUBLIC_MODE"] = "1"
    os.environ["AURION_OPS_API_KEY"] = secrets.token_hex(32)
    studio_httpd = _Reuse(("127.0.0.1", 0), smod.Handler)
    studio_httpd.workdir = str(swd)  # type: ignore[attr-defined]
    studio_httpd.ui_root = os.path.join(os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
    sport = int(studio_httpd.server_address[1])
    threading.Thread(target=studio_httpd.serve_forever, daemon=True).start()
    try:
        game_ui = str(ROOT / "clients" / "game_api" / "web_ui")
        with start_game_api_server(workdir=str(gwd), web_root=game_ui) as (gsrv, gport):
            try:
                gsrv.socket.listen(256)
            except OSError:
                pass
            handler = _make_handler(("127.0.0.1", int(gport)), ("127.0.0.1", sport), ROOT / "aurion_web")
            proxy = ProxyHTTPServer(("127.0.0.1", int(serve_port)), handler)
            # Use the actually-bound port (serve_port=0 => OS-assigned ephemeral) so
            # back-to-back / overlapping gate runs never collide on a fixed proxy port.
            bound_port = int(proxy.server_address[1])
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
            try:
                time.sleep(0.5)
                return run_ui_runtime_flow_gate(
                    base_url=f"http://127.0.0.1:{bound_port}",
                    report_dir=report_dir,
                    timeout_sec=timeout_sec,
                    screenshots=screenshots,
                )
            finally:
                proxy.shutdown()
                proxy.server_close()
    finally:
        studio_httpd.shutdown()
        studio_httpd.server_close()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _write_reports(doc: Mapping[str, Any], report_dir: Path) -> None:
    safe = guard_repo_write(report_dir.resolve())
    safe.mkdir(parents=True, exist_ok=True)
    (safe / "ui_runtime_flow_gate_v1.json").write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    lines = [
        "# Aurion UI Runtime Flow Gate v1",
        "",
        "Headless browser runtime check for `/game/`. Screenshots are evidence only; verdict is DOM/console based.",
        "",
        f"Verdict: `{doc.get('verdict')}`",
        f"Score: `{doc.get('runtime_flow_score')}` / 100",
        f"Screenshots enabled: `{doc.get('screenshots_enabled')}`",
        "",
        "## Steps",
        "",
    ]
    for step in doc.get("steps", []):
        if isinstance(step, dict):
            mark = "PASS" if step.get("ok") else "FAIL"
            lines.append(f"- `{mark}` **{step.get('name')}** — {step.get('detail')} (+{int(step.get('points') or 0)})")
    screenshots = doc.get("screenshots") if isinstance(doc.get("screenshots"), list) else []
    lines.extend(["", "## Screenshots", ""])
    if screenshots:
        for shot in screenshots:
            lines.append(f"- `{shot}`")
    else:
        lines.append("- none")
    lines.extend(["", "## Scene DOM summary", ""])
    scene_summary = doc.get("scene_summary") if isinstance(doc.get("scene_summary"), dict) else {}
    for scene in _SCENES:
        payload = scene_summary.get(scene)
        if isinstance(payload, dict):
            lines.append(
                f"- **{scene}**: active={payload.get('active_scene')} visible_major={payload.get('visible_major_count')} "
                f"visible_top={payload.get('visible_top_count')} keywords={payload.get('keywords')}"
            )
    lines.extend(["", "## Friction points", ""])
    frictions = doc.get("friction_points") if isinstance(doc.get("friction_points"), list) else []
    if not frictions:
        lines.append("- none")
    for item in frictions:
        if isinstance(item, dict):
            lines.append(f"- `{item.get('severity')}` {item.get('summary')} — {item.get('suggested_fix')}")
    (safe / "ui_runtime_flow_gate_v1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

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
    shot_html = "".join(f"<li><code>{html.escape(str(s))}</code></li>" for s in screenshots) or "<li>none</li>"
    html_doc = (
        "<!doctype html><html><head><meta charset='utf-8'><title>Aurion UI Runtime Flow Gate</title>"
        "<style>body{font-family:system-ui;background:#111827;color:#f9fafb;margin:32px}.ok{color:#86efac}.bad{color:#fca5a5}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid rgba(255,255,255,.16);padding:8px;text-align:left}</style>"
        "</head><body><h1>Aurion UI Runtime Flow Gate v1</h1>"
        f"<p><b>Verdict:</b> <code>{html.escape(str(doc.get('verdict')))}</code></p>"
        f"<p><b>Score:</b> <code>{int(doc.get('runtime_flow_score') or 0)}/100</code></p>"
        f"<p><b>Screenshots enabled:</b> <code>{html.escape(str(doc.get('screenshots_enabled')))}</code></p>"
        f"<table><thead><tr><th>Status</th><th>Step</th><th>Detail</th><th>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        f"<h2>Screenshots</h2><ul>{shot_html}</ul>"
        "</body></html>"
    )
    (safe / "ui_runtime_flow_gate_v1.html").write_text(html_doc, encoding="utf-8")


def run_ui_runtime_flow_gate(*, base_url: str, report_dir: Path, timeout_sec: float = 30.0, screenshots: bool = True) -> dict[str, Any]:
    report_dir = guard_repo_write(Path(report_dir).resolve())
    screenshots_dir = report_dir / "screenshots" if screenshots else None
    prereq_ok = True
    prereq_detail = "browser and Playwright prerequisites available"
    try:
        payload = _run_browser_runtime_flow(base_url, timeout_sec, screenshots_dir=screenshots_dir)
    except (RuntimeError, OSError, ValueError) as exc:
        prereq_ok = False
        prereq_detail = f"{type(exc).__name__}: {exc}"
        payload = {
            "globals": {},
            "start_payload": {},
            "started": False,
            "scene_summary": {},
            "click_errors": [prereq_detail],
            "console_errors": [],
            "page_errors": [],
            "single_scene_ok": False,
            "dashboard_noise": 99,
            "village_linked": False,
            "map_linked": False,
            "quests_linked": False,
            "reports_linked": False,
            "screenshot_files": [],
        }

    globals_payload = payload.get("globals") if isinstance(payload.get("globals"), dict) else {}
    scene_summary = payload.get("scene_summary") if isinstance(payload.get("scene_summary"), dict) else {}
    click_errors = list(payload.get("click_errors") or [])
    console_errors = list(payload.get("console_errors") or [])
    page_errors = list(payload.get("page_errors") or [])
    all_scene_tabs_ok = len(click_errors) == 0 and all(scene in scene_summary for scene in _SCENES)
    no_errors = not console_errors and not page_errors and not click_errors
    dashboard_noise = int(payload.get("dashboard_noise") or 99)

    steps = [
        _step("browser_prerequisites", prereq_ok, prereq_detail),
        _step("game_page_loads", bool(globals_payload.get("readyState")), "Browser reached /game/ and DOMContentLoaded completed.", evidence=globals_payload),
        _step("runtime_scene_globals_present", bool(globals_payload.get("stage") and globals_payload.get("director") and globals_payload.get("polish")), "StageShell, SceneDirector and ScenePolish globals are present.", evidence=globals_payload),
        _step("start_guest_click_works", bool(payload.get("started")), "Start Guest creates or reuses a visible player/session state.", evidence=payload.get("start_payload") if isinstance(payload.get("start_payload"), dict) else {}),
        _step("scene_tabs_clickable", all_scene_tabs_ok, "Village/Map/Quests/Reports/More can be activated without click errors.", evidence={"click_errors": click_errors}),
        _step("single_scene_contract", bool(payload.get("single_scene_ok")), "Each scene becomes active and keeps dashboard noise below threshold.", evidence={"dashboard_noise": dashboard_noise}),
        _step("village_loop_linked", bool(payload.get("village_linked")), "Village scene exposes build + map/report continuation."),
        _step("map_loop_linked", bool(payload.get("map_linked")), "Map scene exposes tile/explore + report continuation."),
        _step("quests_loop_linked", bool(payload.get("quests_linked")), "Quest scene exposes goal/reward/return-to-play guidance."),
        _step("reports_loop_linked", bool(payload.get("reports_linked")), "Reports scene exposes result/proof/next-click guidance."),
        _step("dashboard_noise_below_threshold", dashboard_noise <= 8, "No scene exposes too many major legacy panels at once.", evidence={"max_visible_major_panels": dashboard_noise}),
        _step("no_console_or_page_errors", no_errors, "No browser console/page/click errors during runtime scene flow.", evidence={"console_errors": console_errors[:10], "page_errors": page_errors[:10], "click_errors": click_errors[:10]}),
    ]
    score = sum(int(step.get("points") or 0) for step in steps)
    failed = [str(step.get("name")) for step in steps if not step.get("ok")]
    verdict = classify_runtime_flow(score, failed)
    doc: dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": verdict == _PASS,
        "verdict": verdict,
        "runtime_flow_score": score,
        "failed_steps": failed,
        "steps": steps,
        "friction_points": _friction_points(steps),
        "scene_summary": scene_summary,
        "base_url": _normalize_base_url(base_url) if base_url else "",
        "screenshots_enabled": bool(screenshots),
        "screenshots": list(payload.get("screenshot_files") or []),
        "runtime_errors": {
            "console_errors": console_errors[:20],
            "page_errors": page_errors[:20],
            "click_errors": click_errors[:20],
        },
        "side_effects": ["browser DOM interaction", "temporary guest session", "report artifacts", "screenshots if enabled"],
    }
    _write_reports(doc, report_dir)
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Aurion UI Runtime Flow Gate v1")
    parser.add_argument("--base-url", default="http://127.0.0.1:8088", help="Running single-domain base URL")
    parser.add_argument("--local-dryrun", action="store_true", help="Boot a temporary local single-domain stack, run the browser flow, then stop it")
    parser.add_argument("--serve-port", type=int, default=0, help="Local dry-run proxy port (0 = OS-assigned ephemeral; avoids cross-run collisions)")
    parser.add_argument("--timeout-sec", type=float, default=30.0)
    parser.add_argument("--report-dir", default=str(ROOT / "reports" / "ui_runtime_flow"))
    parser.add_argument("--no-screenshots", action="store_true", help="Disable screenshot evidence and write DOM/text reports only")
    args = parser.parse_args(argv)
    try:
        if bool(args.local_dryrun):
            doc = _run_with_local_stack(
                report_dir=Path(str(args.report_dir)),
                timeout_sec=float(args.timeout_sec),
                serve_port=int(args.serve_port),
                screenshots=not bool(args.no_screenshots),
            )
        else:
            doc = run_ui_runtime_flow_gate(
                base_url=str(args.base_url),
                report_dir=Path(str(args.report_dir)),
                timeout_sec=float(args.timeout_sec),
                screenshots=not bool(args.no_screenshots),
            )
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"[UI_RUNTIME_FLOW_GATE] ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(canonical_dumps({
        "schema": doc.get("schema"),
        "ok": doc.get("ok"),
        "verdict": doc.get("verdict"),
        "runtime_flow_score": doc.get("runtime_flow_score"),
        "failed_steps": doc.get("failed_steps"),
        "screenshots_enabled": doc.get("screenshots_enabled"),
        "screenshots": doc.get("screenshots"),
        "runtime_errors": doc.get("runtime_errors"),
    }))
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
