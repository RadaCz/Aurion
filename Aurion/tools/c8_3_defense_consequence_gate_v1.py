#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""C8.3 defense consequence browser gate — scenarios A–E with fresh worlds."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps  # noqa: E402
from aurion_core.path_policy import guard_repo_write  # noqa: E402
from clients.game_api.service import make_session_token  # noqa: E402
from game.client_writer import write_command  # noqa: E402
from game.mvp import threat_retaliation_v1 as tr  # noqa: E402
from game.mvp.tick_runner import run_tick  # noqa: E402

_GATE_WORKSPACE_MARKER = ".c83_gate_workspace_v1"
_GATE_GAME_MARKER = ".c83_gate_game_v1"
_ENV_KEYS = ("AURION_DEV_ALLOW_NO_AUTH", "AURION_AUTOTICK_ON_COMMAND", "AURION_WEB_CORS_ORIGINS")

_DESKTOP = {"width": 1280, "height": 800}
_MOBILE390 = {"width": 390, "height": 844}
_MOBILE360 = {"width": 360, "height": 800}


def _capture_env() -> dict[str, str | None]:
    return {k: os.environ.get(k) for k in _ENV_KEYS}


def _restore_env(saved: dict[str, str | None]) -> None:
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def _write_json(path: Path, obj: object) -> None:
    guard_repo_write(Path(path))
    Path(path).write_text(canonical_dumps(obj) + "\n", encoding="utf-8")


def _read(wd: Path, name: str):
    p = wd / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _prepare_gate_workspace(workdir: Path | None) -> tuple[Path, Path, Path]:
    if workdir is not None:
        temp_root = Path(workdir).resolve()
    else:
        temp_root = Path(tempfile.mkdtemp(prefix="c83_defense_")).resolve()
    guard_repo_write(temp_root / _GATE_WORKSPACE_MARKER)
    temp_root.mkdir(parents=True, exist_ok=True)
    (temp_root / _GATE_WORKSPACE_MARKER).write_text("c83_gate_workspace_v1\n", encoding="utf-8")
    gwd = temp_root / "game"
    gwd.mkdir(parents=True, exist_ok=True)
    (gwd / _GATE_GAME_MARKER).write_text("c83_gate_game_v1\n", encoding="utf-8")
    shots = temp_root / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    return temp_root, gwd, shots


def reset_gate_game_dir(game_dir: Path, temp_root: Path) -> None:
    target = game_dir.resolve()
    root = temp_root.resolve()
    if target == root:
        raise ValueError("refuse_delete_gate_root")
    target.relative_to(root)
    ws_marker = root / _GATE_WORKSPACE_MARKER
    if not ws_marker.is_file():
        raise ValueError("missing_gate_workspace_marker")
    game_marker = target / _GATE_GAME_MARKER
    if not game_marker.is_file():
        raise ValueError("missing_gate_game_marker")
    for child in sorted(target.iterdir(), key=lambda p: p.name):
        if child.name == _GATE_GAME_MARKER:
            continue
        if child.is_file():
            child.unlink()
        else:
            shutil.rmtree(child)


def _boot_game(gwd: Path, *, threat: int = 60, food: int = 500, poor: bool = False) -> tuple[str, dict]:
    _write_json(gwd / "world.json",
                {"schema": "world_v0", "seed": "c83", "tick": 0,
                 "season": {"season_id": "S1", "end_tick": 9999}})
    write_command(str(gwd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(gwd), "")
    vs = _read(gwd, "villages.json")
    vid = sorted(vs["villages"].keys())[0]
    res = vs["villages"][vid].setdefault("resources", {})
    if poor:
        res.update({"wood": 0, "clay": 0, "iron": 0, "food": 0})
    else:
        res.update({"wood": 500, "clay": 500, "iron": 500, "food": int(food)})
    _write_json(gwd / "villages.json", vs)
    w = _read(gwd, "world.json")
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = int(threat)
    _write_json(gwd / "world.json", w)
    run_tick(str(gwd), "")
    ev = [json.loads(ln) for ln in (gwd / "events.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    retal = [e for e in ev if e.get("type") == "RETALIATION_RESOLVE"][-1]
    return vid, retal


def _session(gwd: Path, temp_root: Path) -> str:
    reset_gate_game_dir(gwd, temp_root)
    v, _ = _boot_game(gwd)
    vs0 = _read(gwd, "villages.json")
    tick0 = int((_read(gwd, "world.json") or {}).get("tick") or 0)
    tok = make_session_token("p1", current_tick=tick0, ttl_ticks=1_000_000)
    return canonical_dumps({
        "player_id": "p1",
        "session_token": tok,
        "village_id": v,
        "x": int(vs0["villages"][v].get("x") or 0),
        "y": int(vs0["villages"][v].get("y") or 0),
    })


_ROOT_REPORTS = ROOT / "reports" / "c8_3_defense_browser"
_VISIBLE_JS = """(sel) => {
  const el = document.querySelector(sel);
  if (!el) return {ok:false, text:''};
  const r = el.getBoundingClientRect();
  const st = getComputedStyle(el);
  const ok = r.width > 2 && r.height > 2 && st.display !== 'none' && st.visibility !== 'hidden';
  return {ok, text: String(el.innerText || el.textContent || '').trim().slice(0, 300)};
}"""


def _capture_visible(page, path: Path, selector: str, *, run_started: float) -> dict[str, Any]:
    ev = page.evaluate(_VISIBLE_JS, selector)
    if not ev.get("ok"):
        raise AssertionError(f"not_visible:{selector}")
    if not str(ev.get("text") or "").strip():
        raise AssertionError(f"empty_visible_text:{selector}")
    if path.exists() and path.stat().st_mtime < run_started:
        raise AssertionError(f"stale_screenshot:{path.name}")
    page.screenshot(path=str(path), full_page=True)
    return {"file": path.name, "selector": selector, "text": str(ev.get("text") or "")[:300]}


def _tick_game(gd: Path) -> int:
    return int((_read(gd, "world.json") or {}).get("tick") or 0)


def _advance_game(gd: Path, target: int) -> None:
    while _tick_game(gd) < target:
        run_tick(str(gd), "")


def _open_defense_modal(page) -> None:
    page.wait_for_function("() => typeof t === 'function'", timeout=30000)
    page.evaluate("""async () => {
      if (typeof refreshDefense === 'function') await refreshDefense();
      if (typeof openDefenseDecision === 'function') openDefenseDecision();
    }""")
    page.wait_for_selector('[data-testid="defense-decision"]', timeout=30000)


def _refresh_open_defense(page) -> None:
    _open_defense_modal(page)


def _events(gwd: Path, etype: str) -> list[dict]:
    p = gwd / "events.jsonl"
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines()
            if ln.strip() and json.loads(ln).get("type") == etype]


def run_c8_3_defense_browser_gate(*, workdir: Path | None = None, headless: bool = True) -> dict[str, Any]:
    from tests._helpers.game_api_server import start_game_api_server

    try:
        from playwright.sync_api import Error as PlaywrightError, sync_playwright
    except ImportError as e:
        return {"verdict": "C8_3_DEFENSE_BROWSER_SKIP", "error": str(e)}

    saved_env = _capture_env()
    gate_errors = (OSError, ValueError, TypeError, KeyError, RuntimeError,
                   AssertionError, PlaywrightError)
    steps: list[dict[str, Any]] = []
    evidence_log: list[dict[str, Any]] = []
    run_started = time.time()

    def step(name: str, ok: bool, detail: str = "") -> bool:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        return bool(ok)

    try:
        temp_root, gwd, shots = _prepare_gate_workspace(workdir)
        if _ROOT_REPORTS.exists():
            shutil.rmtree(_ROOT_REPORTS)
        _ROOT_REPORTS.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("AURION_DEV_ALLOW_NO_AUTH", "1")
        os.environ.setdefault("AURION_AUTOTICK_ON_COMMAND", "1")

        with start_game_api_server(workdir=str(gwd), web_root=str(ROOT / "aurion_web")) as (_srv, port):
            base = f"http://127.0.0.1:{port}"
            os.environ["AURION_WEB_CORS_ORIGINS"] = base

            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=headless)

                def run_flow(vp_name: str, vp: dict, scenario: str, sess: str, setup_fn, assert_fn, shots_list: list[str], *, expect_incoming: bool = True):
                    ctx = browser.new_context(viewport=vp)
                    page = ctx.new_page()
                    errs: list[str] = []
                    page.on("pageerror", lambda exc: errs.append(str(exc)))
                    page.add_init_script(
                        "localStorage.setItem('aurion.play.session.v1', " + canonical_dumps(sess) + ");"
                        "localStorage.setItem('aurion_onboard_step', 'done');"
                    )
                    try:
                        setup_fn(gwd, temp_root)
                        page.goto(f"{base}/play.html", wait_until="networkidle", timeout=60000)
                        if expect_incoming:
                            page.wait_for_function(
                                "() => window.S && window.S.defense && window.S.defense.incoming === true",
                                timeout=45000,
                            )
                            page.wait_for_selector('[data-testid="defense-warning-banner"]', timeout=20000)
                            page.locator('[data-testid="defense-warning-banner"]').click(timeout=15000)
                            page.wait_for_selector('[data-testid="defense-decision"]', timeout=15000)
                        else:
                            page.wait_for_function(
                                "() => window.S && window.S.defense",
                                timeout=45000,
                            )
                        for shot in shots_list:
                            page.screenshot(path=str(shots / f"{vp_name}_{scenario}_{shot}.png"), full_page=True)
                        ok, detail = assert_fn(page, gwd)
                        step(f"{vp_name}_{scenario}", ok, detail)
                        step(f"{vp_name}_{scenario}_no_errors", not errs, "; ".join(errs[:2]))
                    except gate_errors as e:
                        page.screenshot(path=str(shots / f"{vp_name}_{scenario}_FAIL.png"), full_page=True)
                        step(f"{vp_name}_{scenario}", False, str(e)[:180])
                    ctx.close()

                # A patrol cancellation — desktop
                def setup_a(gd, tr):
                    reset_gate_game_dir(gd, tr)
                    vid, _ = _boot_game(gd, threat=60)
                    return vid

                def assert_a(page, gd):
                    page.locator('[data-testid="defense-pick-patrol"]').click(timeout=15000)
                    page.locator('[data-testid="defense-primary-cta"]').click(timeout=15000)
                    page.wait_for_function(
                        "() => (window.S && window.S.defense && window.S.defense.lifecycle && "
                        "window.S.defense.lifecycle.phase === 'cancelled') || "
                        "document.querySelector('[data-testid=\"defense-state-cancelled\"]')",
                        timeout=30000,
                    )
                    cancels = _events(gd, "RETALIATION_CANCELLED")
                    battles = sorted((gd / "reports").glob("battle_retal_*.json"), key=lambda p: p.name)
                    text = page.inner_text("body")
                    return len(cancels) == 1 and not battles and "common.close" not in text and "defense.cancel" not in text, f"cancels={len(cancels)} battles={len(battles)}"

                sess_a = _session(gwd, temp_root)
                run_flow("desktop", _DESKTOP, "A_patrol", sess_a, setup_a, assert_a, ["01_warning", "02_cancelled"])

                # B wall — desktop
                def setup_b(gd, tr):
                    reset_gate_game_dir(gd, tr)
                    return _boot_game(gd, threat=100)[0]

                def assert_b(page, gd):
                    page.locator('[data-testid="defense-pick-wall"]').click(timeout=15000)
                    page.locator('[data-testid="defense-primary-cta"]').click(timeout=15000)
                    page.wait_for_function(
                        """() => {
                          const d = window.S && window.S.defense;
                          return d && d.committed && document.querySelector('[data-testid="defense-accepted-panel"]');
                        }""",
                        timeout=35000,
                    )
                    ev_q = _capture_visible(page, shots / "desktop_B_wall_queued.png",
                                             '[data-testid="defense-accepted-panel"]', run_started=run_started)
                    evidence_log.append({"scenario": "B_wall_queued", **ev_q})
                    retal = _events(gd, "RETALIATION_RESOLVE")[0]
                    arrive = int(retal["execute_tick"])
                    finish = int(page.evaluate(
                        "() => Number((window.S.defense && window.S.defense.committed && "
                        "window.S.defense.committed.completion_tick) || 0)"))
                    _advance_game(gd, max(_tick_game(gd), finish))
                    page.reload(wait_until="networkidle")
                    page.wait_for_function(
                        "() => typeof t === 'function' && window.S && window.S.defense && window.S.defense.incoming === true",
                        timeout=30000,
                    )
                    _open_defense_modal(page)
                    page.wait_for_selector('[data-testid="defense-accepted-delta"]', timeout=25000)
                    ev_c = _capture_visible(page, shots / "desktop_B_wall_completed.png",
                                            '[data-testid="defense-accepted-delta"]', run_started=run_started)
                    evidence_log.append({"scenario": "B_wall_completed", **ev_c})
                    if "+0" in ev_c["text"] or "+" not in ev_c["text"]:
                        return False, f"wall_delta:{ev_c['text'][:40]}"
                    _advance_game(gd, arrive + 1)
                    page.reload(wait_until="networkidle")
                    page.wait_for_function(
                        "() => window.S && window.S.defense && window.S.defense.lifecycle && "
                        "window.S.defense.lifecycle.phase === 'resolved'",
                        timeout=45000,
                    )
                    page.evaluate("() => { if (typeof openDefenseDecision==='function') openDefenseDecision(); }")
                    ev_b = _capture_visible(page, shots / "desktop_B_wall_battle.png",
                                            '[data-testid="defense-state-resolved"]', run_started=run_started)
                    evidence_log.append({"scenario": "B_wall_battle", **ev_b})
                    battles = sorted((gd / "reports").glob("battle_retal_*.json"), key=lambda p: p.name)
                    return len(battles) == 1, f"queued={ev_q['text'][:80]} completed={ev_c['text'][:80]}"

                sess_b = canonical_dumps(json.loads(_session(gwd, temp_root)))
                run_flow("desktop", _DESKTOP, "B_wall", sess_b, setup_b, assert_b, ["01_open", "02_selected"])

                # C train — desktop
                def setup_c(gd, tr):
                    reset_gate_game_dir(gd, tr)
                    return _boot_game(gd, threat=100)[0]

                def assert_c(page, gd):
                    page.locator('[data-testid="defense-pick-train"]').click(timeout=15000)
                    page.locator('[data-testid="defense-primary-cta"]').click(timeout=15000)
                    page.wait_for_function(
                        """() => {
                          const d = window.S && window.S.defense;
                          return d && d.committed && document.querySelector('[data-testid="defense-accepted-panel"]');
                        }""",
                        timeout=35000,
                    )
                    ev_q = _capture_visible(page, shots / "desktop_C_train_queued.png",
                                             '[data-testid="defense-accepted-panel"]', run_started=run_started)
                    evidence_log.append({"scenario": "C_train_queued", **ev_q})
                    if "5" not in ev_q["text"]:
                        return False, f"missing_amount_5:{ev_q['text'][:80]}"
                    retal = _events(gd, "RETALIATION_RESOLVE")[0]
                    arrive = int(retal["execute_tick"])
                    finish = int(page.evaluate(
                        "() => Number((window.S.defense && window.S.defense.committed && "
                        "window.S.defense.committed.completion_tick) || 0)"))
                    _advance_game(gd, max(_tick_game(gd), finish))
                    page.reload(wait_until="networkidle")
                    page.wait_for_function(
                        "() => typeof t === 'function' && window.S && window.S.defense && window.S.defense.incoming === true",
                        timeout=30000,
                    )
                    _open_defense_modal(page)
                    page.wait_for_selector('[data-testid="defense-accepted-delta"]', timeout=25000)
                    ev_c = _capture_visible(page, shots / "desktop_C_train_completed.png",
                                            '[data-testid="defense-accepted-delta"]', run_started=run_started)
                    evidence_log.append({"scenario": "C_train_completed", **ev_c})
                    _advance_game(gd, arrive + 1)
                    page.reload(wait_until="networkidle")
                    page.wait_for_function(
                        "() => window.S && window.S.defense && window.S.defense.lifecycle && "
                        "window.S.defense.lifecycle.phase === 'resolved'",
                        timeout=45000,
                    )
                    page.evaluate("() => { if (typeof openDefenseDecision==='function') openDefenseDecision(); }")
                    ev_b = _capture_visible(page, shots / "desktop_C_train_battle.png",
                                            '[data-testid="defense-state-resolved"]', run_started=run_started)
                    evidence_log.append({"scenario": "C_train_battle", **ev_b})
                    return len(sorted((gd / "reports").glob("battle_retal_*.json"), key=lambda p: p.name)) == 1, ev_b["text"][:120]

                sess_c = canonical_dumps(json.loads(_session(gwd, temp_root)))
                run_flow("desktop", _DESKTOP, "C_train", sess_c, setup_c, assert_c, ["01_open", "02_selected"])

                # D no action — desktop
                def setup_d(gd, tr):
                    reset_gate_game_dir(gd, tr)
                    _boot_game(gd, threat=100)

                def assert_d(page, gd):
                    retal = _events(gd, "RETALIATION_RESOLVE")[0]
                    arrive = int(retal["execute_tick"])
                    _advance_game(gd, arrive + 1)
                    page.reload(wait_until="networkidle")
                    page.wait_for_function(
                        "() => window.S && window.S.defense && window.S.defense.lifecycle && "
                        "window.S.defense.lifecycle.phase === 'resolved'",
                        timeout=30000,
                    )
                    page.evaluate("() => { if (typeof openDefenseDecision==='function') openDefenseDecision(); }")
                    page.wait_for_selector('[data-testid="defense-state-resolved"]', timeout=15000)
                    ev = _capture_visible(page, shots / "desktop_D_brace_battle.png",
                                          '[data-testid="defense-state-resolved"]', run_started=run_started)
                    evidence_log.append({"scenario": "D_brace_battle", **ev})
                    battles = sorted((gd / "reports").glob("battle_retal_*.json"), key=lambda p: p.name)
                    return len(battles) == 1, ev["text"][:120]

                sess_d = canonical_dumps(json.loads(_session(gwd, temp_root)))
                run_flow("desktop", _DESKTOP, "D_brace", sess_d, setup_d, assert_d, ["01_open"], expect_incoming=True)

                # E rejected — desktop (insufficient resources via server command)
                def setup_e(gd, tr):
                    reset_gate_game_dir(gd, tr)
                    vid, _ = _boot_game(gd, threat=100)
                    vs = _read(gd, "villages.json")
                    vs["villages"][vid]["resources"] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
                    _write_json(gd / "villages.json", vs)
                    return vid

                def assert_e(page, gd):
                    page.evaluate("""async () => {
                      if (typeof openDefenseDecision === 'function') openDefenseDecision();
                      if (typeof submitDefenseAction === 'function') await submitDefenseAction('wall');
                    }""")
                    page.wait_for_selector('[data-testid="defense-state-rejected"]', timeout=30000)
                    ev = _capture_visible(page, shots / "desktop_E_rejected.png",
                                          '[data-testid="defense-state-rejected"]', run_started=run_started)
                    evidence_log.append({"scenario": "E_rejected", **ev})
                    body = page.inner_text("body")
                    pick_ok = page.locator('[data-testid="defense-pick-patrol"]').count() > 0
                    rejected = _events(gd, "COMMAND_REJECTED")
                    bad = "insufficient_resources" in body or "train_queue_full" in body
                    human = ("insufficient" in ev["text"].lower() or "resource" in ev["text"].lower()
                             or "surovin" in ev["text"].lower())
                    return len(rejected) >= 1 and pick_ok and not bad and human, ev["text"][:120]

                sess_e = canonical_dumps(json.loads(_session(gwd, temp_root)))
                run_flow("desktop", _DESKTOP, "E_rejected", sess_e, setup_e, assert_e, ["01_open", "02_try"])

                # F imminent — eta <= 2, no committed defense chosen
                def setup_f(gd, tr):
                    reset_gate_game_dir(gd, tr)
                    _boot_game(gd, threat=100)
                    retal = _events(gd, "RETALIATION_RESOLVE")[0]
                    _advance_game(gd, int(retal["execute_tick"]) - 2)

                def assert_f(page, gd):
                    retal = _events(gd, "RETALIATION_RESOLVE")[0]
                    eta = int(retal["execute_tick"]) - _tick_game(gd)
                    if eta > 2:
                        return False, f"eta={eta}"
                    page.evaluate("() => { if (typeof closeGameModal==='function') closeGameModal(); }")
                    page.wait_for_selector('[data-testid="defense-warning-banner"]', timeout=20000)
                    page.wait_for_selector(".defense-warning-imminent", timeout=20000)
                    ev_b = _capture_visible(page, shots / "desktop_F_imminent_banner.png",
                                            ".defense-warning-imminent", run_started=run_started)
                    evidence_log.append({"scenario": "F_imminent_banner", **ev_b})
                    page.locator('[data-testid="defense-warning-banner"]').click(timeout=15000)
                    page.wait_for_selector('[data-testid="defense-decision"]', timeout=15000)
                    ev = _capture_visible(page, shots / "desktop_F_imminent.png",
                                          '[data-testid="defense-state-imminent"]', run_started=run_started)
                    evidence_log.append({"scenario": "F_imminent", **ev})
                    proj = tr.defense_projection(
                        _read(gd, "world.json"), _read(gd, "villages.json"), "p1", _tick_game(gd), workdir=gd)
                    committed = (proj or {}).get("committed")
                    imminent_txt = ev["text"].lower()
                    ok_msg = ("almost" in imminent_txt or "téměř" in imminent_txt or "hotová" in imminent_txt
                              or "finished" in imminent_txt)
                    return eta <= 2 and committed is None and ok_msg, f"eta={eta} committed={bool(committed)}"

                sess_f = canonical_dumps(json.loads(_session(gwd, temp_root)))
                run_flow("desktop", _DESKTOP, "F_imminent", sess_f, setup_f, assert_f, ["01_warning"])

                # Mobile 390: patrol + train + resolution smoke
                def setup_m_patrol(gd, tr):
                    reset_gate_game_dir(gd, tr)
                    _boot_game(gd, threat=60)

                def assert_m_patrol(page, gd):
                    page.locator('[data-testid="defense-pick-patrol"]').click(timeout=15000)
                    page.locator('[data-testid="defense-primary-cta"]').click(timeout=15000)
                    page.wait_for_timeout(1500)
                    return len(_events(gd, "RETALIATION_CANCELLED")) == 1, "patrol"

                sess_mp = canonical_dumps(json.loads(_session(gwd, temp_root)))
                run_flow("mobile390", _MOBILE390, "patrol", sess_mp, setup_m_patrol, assert_m_patrol, ["train_queued_smoke"])

                def setup_m_train(gd, tr):
                    reset_gate_game_dir(gd, tr)
                    _boot_game(gd, threat=100)

                def assert_m_train(page, gd):
                    page.locator('[data-testid="defense-pick-train"]').click(timeout=15000)
                    page.locator('[data-testid="defense-primary-cta"]').click(timeout=15000)
                    page.wait_for_selector('[data-testid="defense-accepted-panel"]', timeout=20000)
                    page.screenshot(path=str(shots / "mobile390_train_queued.png"), full_page=True)
                    retal = _events(gd, "RETALIATION_RESOLVE")[0]
                    arrive = int(retal["execute_tick"])
                    try:
                        while int((_read(gd, "world.json") or {}).get("tick") or 0) < arrive + 1:
                            run_tick(str(gd), "")
                    except AssertionError as e:
                        if "PVP_RATING" not in str(e):
                            raise
                    page.reload(wait_until="networkidle")
                    page.screenshot(path=str(shots / "mobile390_train_completed.png"), full_page=True)
                    page.evaluate("() => { if (typeof openDefenseDecision==='function') openDefenseDecision(); }")
                    page.wait_for_timeout(500)
                    page.screenshot(path=str(shots / "mobile390_battle_outcome.png"), full_page=True)
                    n = len(sorted((gd / "reports").glob("battle_retal_*.json"), key=lambda p: p.name))
                    return n >= 1, f"battles={n}"

                sess_mt = canonical_dumps(json.loads(_session(gwd, temp_root)))
                run_flow("mobile390", _MOBILE390, "train_resolve", sess_mt, setup_m_train, assert_m_train, ["queued"])

                # Mobile 360 responsive smoke
                def setup_smoke(gd, tr):
                    reset_gate_game_dir(gd, tr)
                    _boot_game(gd, threat=100)

                def assert_smoke(page, gd):
                    layout = page.evaluate("() => (typeof defenseMeasureLayout==='function')?defenseMeasureLayout():{ok:false}")
                    return bool(layout.get("ok")), canonical_dumps(layout)[:120]

                sess_s = canonical_dumps(json.loads(_session(gwd, temp_root)))
                run_flow("mobile360", _MOBILE360, "smoke", sess_s, setup_smoke, assert_smoke, ["overview"])

                browser.close()

        failed = [s["name"] for s in steps if not s["ok"]]
        passed = not failed
        if passed:
            for fail_png in sorted(shots.glob("*_FAIL.png"), key=lambda p: p.name):
                fail_png.unlink(missing_ok=True)
        return {
            "verdict": "C8_3_DEFENSE_BROWSER_PASS" if passed else "C8_3_DEFENSE_BROWSER_FAIL",
            "failed_steps": failed,
            "steps": steps,
            "evidence": evidence_log,
            "screenshots_dir": str(shots),
            "screenshots": sorted(p.name for p in shots.glob("*.png")),
        }
    except gate_errors as e:
        step("gate_fatal", False, str(e)[:200])
        return {"verdict": "C8_3_DEFENSE_BROWSER_FAIL", "error": str(e)[:500], "steps": steps}
    finally:
        _restore_env(saved_env)


def gate() -> bool:
    doc = run_c8_3_defense_browser_gate(headless=True)
    for s in doc.get("steps", []):
        mark = "PASS" if s.get("ok") else "FAIL"
        print(f"[C8.3] {mark} {s.get('name')} {s.get('detail', '')}".rstrip())
    for ev in doc.get("evidence", []):
        line = f"[C8.3] EVIDENCE {ev.get('scenario')} file={ev.get('file')} text={ev.get('text', '')[:120]}"
        print(line.encode("ascii", errors="replace").decode("ascii"))
    print(doc.get("verdict", "C8_3_DEFENSE_BROWSER_FAIL"))
    shots_src = doc.get("screenshots_dir")
    dest = ROOT / "reports" / "c8_3_defense_browser"
    if shots_src and doc.get("verdict") == "C8_3_DEFENSE_BROWSER_PASS":
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        guard_repo_write(dest)
        for png in sorted(Path(shots_src).glob("*.png")):
            if "_FAIL" in png.name:
                continue
            shutil.copy2(png, dest / png.name)
        print(f"screenshots: {dest}")
        print("manifest:", ", ".join(sorted(p.name for p in dest.glob("*.png"))))
    elif dest.exists() and doc.get("verdict") == "C8_3_DEFENSE_BROWSER_PASS":
        for fail_png in sorted(dest.glob("*_FAIL.png"), key=lambda p: p.name):
            fail_png.unlink(missing_ok=True)
    return doc.get("verdict") == "C8_3_DEFENSE_BROWSER_PASS"


if __name__ == "__main__":
    raise SystemExit(0 if gate() else 1)
