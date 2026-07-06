#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""C8.2 defense decision browser gate — warning → decision → patrol → cancelled outcome.

Captures desktop (1280×800) and mobile (390×844, 360×800) screenshots for visual audit.
Verdict: C8_2_DEFENSE_BROWSER_PASS / C8_2_DEFENSE_BROWSER_FAIL
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps  # noqa: E402
from aurion_core.path_policy import guard_repo_write  # noqa: E402
from clients.game_api.service import make_session_token  # noqa: E402
from game.client_writer import write_command  # noqa: E402
from game.mvp.tick_runner import run_tick  # noqa: E402

_GATE_WORKSPACE_MARKER = ".c82_gate_workspace_v1"
_GATE_GAME_MARKER = ".c82_gate_game_v1"
_ENV_KEYS = ("AURION_DEV_ALLOW_NO_AUTH", "AURION_AUTOTICK_ON_COMMAND", "AURION_WEB_CORS_ORIGINS")

_VIEWPORTS = (
    ("desktop", {"width": 1280, "height": 800}),
    ("mobile", {"width": 390, "height": 844}),
    ("mobile360", {"width": 360, "height": 800}),
)

_DEFENSE_LAYOUT_JS = """() => {
  return (typeof defenseMeasureLayout === 'function') ? defenseMeasureLayout() : { ok: false, why: 'no_fn' };
}"""

_DEFENSE_CONTRAST_JS = """() => {
  return (typeof defenseCheckSecondaryContrast === 'function') ? defenseCheckSecondaryContrast() : { ok: false, why: 'no_fn' };
}"""

_DEFENSE_MODAL_TOPMOST_JS = """() => {
  const modal = document.querySelector('#gameModalRoot[data-testid="defense-decision-modal"].open');
  if (!modal) return { ok: false, why: 'no_open_defense_modal' };
  const onboard = document.getElementById('onboardOverlay');
  const onboardOn = !!(onboard && onboard.style.display !== 'none' && onboard.classList.contains('onboard-on'));
  const highlights = document.querySelectorAll('.onboard-play-highlight').length;
  const onboardCard = document.getElementById('onboardCard');
  const cardVisible = !!(onboardCard && onboardCard.offsetParent !== null && onboardCard.innerHTML.trim());
  const box = modal.querySelector('.game-modal-box');
  if (!box) return { ok: false, why: 'no_modal_box' };
  const r = box.getBoundingClientRect();
  const cx = r.left + r.width / 2;
  const cy = r.top + Math.min(r.height * 0.35, r.height - 40);
  const hit = document.elementFromPoint(cx, cy);
  const hitOk = !!(hit && (box.contains(hit) || modal.contains(hit)));
  const modalZ = parseInt(getComputedStyle(modal).zIndex || '0', 10);
  const onboardZ = onboardOn ? parseInt(getComputedStyle(onboard).zIndex || '0', 10) : 0;
  let backdrops = modal.classList.contains('open') ? 1 : 0;
  if (onboardOn && document.getElementById('onboardBackdrop')) backdrops += 1;
  return { ok: hitOk && !onboardOn && highlights === 0 && !cardVisible && modalZ > onboardZ && backdrops === 1,
           onboardOn, highlights, cardVisible, hitOk, modalZ, onboardZ, backdrops };
}"""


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
    """Return (temp_root, game_dir, screenshots_dir). Never use repo paths for tick data."""
    if workdir is not None:
        temp_root = Path(workdir).resolve()
    else:
        temp_root = Path(tempfile.mkdtemp(prefix="c82_defense_")).resolve()
    guard_repo_write(temp_root / _GATE_WORKSPACE_MARKER)
    temp_root.mkdir(parents=True, exist_ok=True)
    (temp_root / _GATE_WORKSPACE_MARKER).write_text("c82_gate_workspace_v1\n", encoding="utf-8")
    gwd = temp_root / "game"
    gwd.mkdir(parents=True, exist_ok=True)
    (gwd / _GATE_GAME_MARKER).write_text("c82_gate_game_v1\n", encoding="utf-8")
    shots = temp_root / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    return temp_root, gwd, shots


def _validate_gate_game_dir(game_dir: Path, temp_root: Path) -> Path:
    root = temp_root.resolve()
    target = game_dir.resolve()
    if target == root:
        raise ValueError("refuse_delete_gate_root")
    try:
        target.relative_to(root)
    except ValueError as e:
        raise ValueError("path_outside_gate_temp_root") from e
    ws_marker = root / _GATE_WORKSPACE_MARKER
    if not ws_marker.is_file() or ws_marker.read_text(encoding="utf-8").strip() != "c82_gate_workspace_v1":
        raise ValueError("missing_gate_workspace_marker")
    game_marker = target / _GATE_GAME_MARKER
    if not game_marker.is_file() or game_marker.read_text(encoding="utf-8").strip() != "c82_gate_game_v1":
        raise ValueError("missing_gate_game_marker")
    return target


def reset_gate_game_dir(game_dir: Path, temp_root: Path) -> None:
    """Clear gate-owned game state; refuse unmarked or out-of-root paths."""
    target = _validate_gate_game_dir(game_dir, temp_root)
    for child in sorted(target.iterdir(), key=lambda p: p.name):
        if child.name == _GATE_GAME_MARKER:
            continue
        if child.is_file():
            child.unlink()
        else:
            shutil.rmtree(child)


def _boot_game(wd: Path, *, threat: int = 60) -> tuple[str, str]:
    _write_json(wd / "world.json",
                {"schema": "world_v0", "seed": "42", "tick": 0,
                 "season": {"season_id": "S1", "end_tick": 9999}})
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), "")
    vs = _read(wd, "villages.json")
    vid = sorted(vs["villages"].keys())[0]
    vs["villages"][vid].setdefault("resources", {})["food"] = 100
    _write_json(wd / "villages.json", vs)
    w = _read(wd, "world.json")
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = int(threat)
    _write_json(wd / "world.json", w)
    run_tick(str(wd), "")
    return vid, "p1"


def _session_for_game(game_dir: Path, temp_root: Path, *, reset: bool = False) -> str:
    if reset:
        reset_gate_game_dir(game_dir, temp_root)
    v, p = _boot_game(game_dir, threat=60)
    vs0 = _read(game_dir, "villages.json")
    vx0 = int(vs0["villages"][v].get("x") or 0)
    vy0 = int(vs0["villages"][v].get("y") or 0)
    tick0 = int((_read(game_dir, "world.json") or {}).get("tick") or 0)
    tok0 = make_session_token(p, current_tick=tick0, ttl_ticks=1_000_000)
    return canonical_dumps({
        "player_id": p,
        "session_token": tok0,
        "village_id": v,
        "x": vx0,
        "y": vy0,
    })


def run_c8_2_defense_browser_gate(
    *,
    workdir: Path | None = None,
    headless: bool = True,
) -> dict[str, Any]:
    from tests._helpers.game_api_server import start_game_api_server

    try:
        from playwright.sync_api import Error as PlaywrightError, sync_playwright
    except ImportError as e:
        return {"verdict": "C8_2_DEFENSE_BROWSER_SKIP", "error": str(e)}

    saved_env = _capture_env()
    gate_errors = (OSError, ValueError, TypeError, KeyError, RuntimeError,
                   AssertionError, PlaywrightError)
    steps: list[dict[str, Any]] = []

    def step(name: str, ok: bool, detail: str = "") -> bool:
        steps.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        return bool(ok)

    try:
        temp_root, gwd, shots = _prepare_gate_workspace(workdir)
        sess = _session_for_game(gwd, temp_root)

        os.environ.setdefault("AURION_DEV_ALLOW_NO_AUTH", "1")
        os.environ.setdefault("AURION_AUTOTICK_ON_COMMAND", "1")

        with start_game_api_server(workdir=str(gwd), web_root=str(ROOT / "aurion_web")) as (_srv, port):
            base = f"http://127.0.0.1:{port}"
            os.environ["AURION_WEB_CORS_ORIGINS"] = base
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=headless)
                for vp_name, vp in _VIEWPORTS:
                    if vp_name != "desktop":
                        sess = _session_for_game(gwd, temp_root, reset=True)
                    ctx = browser.new_context(viewport=vp)
                    page = ctx.new_page()
                    errs: list[str] = []
                    page.on("pageerror", lambda exc: errs.append(str(exc)))
                    page.add_init_script(
                        "localStorage.setItem('aurion.play.session.v1', " + canonical_dumps(sess) + ");"
                        "localStorage.setItem('aurion_onboard_step', 'done');"
                    )
                    page.goto(f"{base}/play.html", wait_until="networkidle", timeout=60000)
                    try:
                        page.wait_for_function(
                            "() => window.S && window.S.defense && window.S.defense.incoming === true",
                            timeout=45000,
                        )
                        page.wait_for_selector('[data-testid="defense-warning-banner"]', timeout=15000)
                        page.screenshot(path=str(shots / f"{vp_name}_01_warning.png"), full_page=True)
                        step(f"{vp_name}_warning_visible", True)

                        page.locator('[data-testid="defense-warning-banner"]').click(timeout=15000)
                        page.wait_for_selector('[data-testid="defense-decision"]', timeout=15000)
                        topmost = page.evaluate(_DEFENSE_MODAL_TOPMOST_JS)
                        step(f"{vp_name}_decision_topmost", bool(topmost.get("ok")), canonical_dumps(topmost)[:180])
                        layout0 = page.evaluate(_DEFENSE_LAYOUT_JS)
                        step(f"{vp_name}_overview_layout", bool(layout0.get("ok")), canonical_dumps(layout0)[:180])
                        page.screenshot(path=str(shots / f"{vp_name}_02_overview.png"), full_page=True)
                        atk = page.locator('[data-testid="defense-atk-strength"]').inner_text()
                        step(f"{vp_name}_decision_open", atk.strip().isdigit(), f"atk={atk}")
                        picks = page.locator('[data-testid^="defense-pick-"]')
                        step(f"{vp_name}_three_picks_visible", picks.count() == 3)

                        for kind, shot in (("patrol", "03_patrol"), ("wall", "04_wall"), ("train", "05_train")):
                            pick = page.locator(f'[data-testid="defense-pick-{kind}"]')
                            if pick.is_disabled():
                                step(f"{vp_name}_pick_{kind}", False, "disabled")
                                continue
                            pick.click(timeout=15000)
                            page.wait_for_selector(f'[data-testid="defense-choice-{kind}"]', timeout=15000)
                            layout = page.evaluate(_DEFENSE_LAYOUT_JS)
                            step(f"{vp_name}_{kind}_layout", bool(layout.get("ok")), canonical_dumps(layout)[:160])
                            if kind != "patrol":
                                contrast = page.evaluate(_DEFENSE_CONTRAST_JS)
                                step(
                                    f"{vp_name}_{kind}_contrast",
                                    bool(contrast.get("ok") or contrast.get("skip")),
                                    canonical_dumps(contrast)[:120],
                                )
                            cta = page.locator('[data-testid="defense-primary-cta"]')
                            box = cta.bounding_box()
                            step(f"{vp_name}_{kind}_cta_visible", box is not None and box.get("height", 0) > 0)
                            if box:
                                cta.click(trial=True, timeout=5000)
                            step(f"{vp_name}_pick_{kind}", True)
                            page.screenshot(path=str(shots / f"{vp_name}_{shot}_selected.png"), full_page=True)

                        page.locator('[data-testid="defense-pick-patrol"]').click(timeout=15000)
                        cta = page.locator('[data-testid="defense-primary-cta"]')
                        page.wait_for_selector('[data-testid="defense-primary-cta"]', timeout=15000)
                        cta.click(timeout=15000)
                        page.wait_for_function(
                            "() => (window.S && window.S.defense && window.S.defense.incoming === false) "
                            "|| document.querySelector('[data-testid=\"defense-state-cancelled\"]')",
                            timeout=25000,
                        )
                        page.screenshot(path=str(shots / f"{vp_name}_06_confirmed.png"), full_page=True)
                        cancelled = page.evaluate(
                            "() => !!(document.querySelector('[data-testid=\"defense-state-cancelled\"]') "
                            "|| (window.S && window.S.defense && window.S.defense.incoming === false))"
                        )
                        step(f"{vp_name}_patrol_confirmed", cancelled)

                        if cancelled and page.locator('[data-testid="defense-report-cta"]').count():
                            page.locator('[data-testid="defense-report-cta"]').click(timeout=15000)
                            page.wait_for_timeout(400)
                        page.screenshot(path=str(shots / f"{vp_name}_07_outcome.png"), full_page=True)
                        step(f"{vp_name}_outcome_shot", True)
                        step(f"{vp_name}_no_page_errors", not errs, "; ".join(errs[:3]))
                    except gate_errors as e:
                        page.screenshot(path=str(shots / f"{vp_name}_FAIL.png"), full_page=True)
                        step(f"{vp_name}_flow", False, str(e)[:200])
                    ctx.close()
                browser.close()

        failed = [s["name"] for s in steps if not s["ok"]]
        doc = {
            "verdict": "C8_2_DEFENSE_BROWSER_PASS" if not failed else "C8_2_DEFENSE_BROWSER_FAIL",
            "failed_steps": failed,
            "steps": steps,
            "screenshots_dir": str(shots),
            "screenshots": sorted(p.name for p in shots.glob("*.png")),
        }
        return doc
    except gate_errors as e:
        step("gate_fatal", False, str(e)[:200])
        return {
            "verdict": "C8_2_DEFENSE_BROWSER_FAIL",
            "failed_steps": [s["name"] for s in steps if not s["ok"]] or ["gate_fatal"],
            "steps": steps,
            "error": str(e)[:500],
        }
    finally:
        _restore_env(saved_env)


def gate() -> bool:
    doc = run_c8_2_defense_browser_gate(headless=True)
    for s in doc.get("steps", []):
        mark = "PASS" if s.get("ok") else "FAIL"
        print(f"[C8.2] {mark} {s.get('name')} {s.get('detail', '')}".rstrip())
    print(doc.get("verdict", "C8_2_DEFENSE_BROWSER_FAIL"))
    shots_src = doc.get("screenshots_dir")
    if shots_src:
        src = Path(shots_src)
        dest = ROOT / "reports" / "c8_2_defense_browser"
        guard_repo_write(dest)
        dest.mkdir(parents=True, exist_ok=True)
        for png in sorted(src.glob("*.png")):
            shutil.copy2(png, dest / png.name)
        print(f"screenshots: {dest}")
    else:
        print(f"screenshots: {shots_src}")
    return doc.get("verdict") == "C8_2_DEFENSE_BROWSER_PASS"


if __name__ == "__main__":
    raise SystemExit(0 if gate() else 1)
