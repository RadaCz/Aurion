"""UI Evidence Harness v1 — Playwright-based click/screenshot infrastructure.

Round 6 (2026-07-14): built to replace the Claude Browser pane whose
`computer{action:zoom|screenshot}` timed out 4× on ~280×50 regions during
Round 5, blocking 8/11 P1 bugs. Owner-authorized as evidence infra ("harness
je jediná výjimka z 'žádné nové systémy'").

## API

    with UIEvidence(slice="p1_10_tick_locale") as ev:
        ev.goto("/play.html")                    # relative to http://127.0.0.1:8099
        ev.set_viewport("desktop")               # 1280×800 preset
        ev.wait_load()                           # readyState=complete
        ev.screenshot("before")                  # → reports/ui_review/p1_10_tick_locale/before_desktop.png
        ev.click_selector("#localeSwitch button[data-testid=locale-switch-cs]")
        ev.eval("document.body.classList.add('debug')")
        ev.screenshot("after")
        ev.set_viewport("mobile")                # 390×844 preset
        ev.screenshot("after")                   # → after_mobile.png
        ev.close()

## CLI smoke

    python -m tools.ui_evidence_v1 --smoke
    # Boots preview via serve_and_smoke_v1, loads play.html, screenshots HUD,
    # asserts file >10 kB, prints PASS.

## Rules

- One `UIEvidence` per slice. Screenshots go under `reports/ui_review/<slice>/`
  (already gitignored via `reports/**/*.png`).
- Chromium runs headless. Console errors captured, exposed via `.console_errors`.
- Default timeout 15s per action. 3× consecutive action failures raise
  `HarnessDown` — caller should stop UI work, honor the Round-5 hard rule.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from playwright.sync_api import (
        Browser,
        BrowserContext,
        ConsoleMessage,
        Page,
        Playwright,
        sync_playwright,
    )
    # Narrower error types than the generic base type — the ops-no-bare-
    # error-catch guard forbids the base-type catch-all in tools/. Playwright's
    # public errors (TimeoutError, Error) cover the harness's action failures.
    from playwright.sync_api import Error as _PlaywrightError, TimeoutError as _PlaywrightTimeoutError
except ImportError as e:  # pragma: no cover
    raise SystemExit(
        "tools/ui_evidence_v1: playwright not installed. Run: "
        "python -m pip install playwright && python -m playwright install chromium"
    ) from e


ROOT = Path(__file__).resolve().parents[1]
REPORTS_ROOT = ROOT / "reports" / "ui_review"


class HarnessDown(RuntimeError):
    """Raised after 3 consecutive action failures — Round-5 hard rule."""


VIEWPORT_PRESETS: Dict[str, Tuple[int, int]] = {
    "desktop": (1280, 800),
    "desktop_hd": (1920, 1080),   # owner's native monitor — some overlaps only repro here
    "mobile": (390, 844),
    "tablet": (768, 1024),
}


class UIEvidence:
    """Round-7 KROK 0 refactor: `base_url` param defaults to the shared preview
    but every harness test SHOULD now pass its own ephemeral-server URL via a
    `run_game_api_server` pytest fixture (`tests/_helpers/game_api_server.py`).
    Shared-preview :8099 saturates under full-suite load — see FINAL_REPORT_7."""

    def __init__(
        self,
        slice: str,
        *,
        base_url: str = "http://127.0.0.1:8099",
        headless: bool = True,
        default_timeout_ms: int = 15000,
        out_root: Optional[Path] = None,
    ) -> None:
        assert slice and "/" not in slice and ".." not in slice, "invalid slice name"
        self.slice = slice
        self.base_url = base_url.rstrip("/")
        self.headless = headless
        self.default_timeout_ms = default_timeout_ms
        self.out_dir = (out_root or REPORTS_ROOT) / slice
        self.out_dir.mkdir(parents=True, exist_ok=True)

        self._pw: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.viewport: Tuple[int, int] = VIEWPORT_PRESETS["desktop"]
        self.console_errors: List[str] = []
        self._consecutive_failures = 0

    # ---- lifecycle ----------------------------------------------------------

    def __enter__(self) -> "UIEvidence":
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        # Force a deterministic EN locale for the harness: the app picks its
        # locale from navigator.language when no ?lang/localStorage override is
        # present (aurion_web/js/i18n.js), so without this the context inherits
        # the OS locale (cs-CZ here) and renders nav labels in Czech ("Mapa"),
        # which breaks tests that find buttons by English text. English is the
        # i18n SSOT; CS-specific tests still override via localStorage.aurion.locale.
        self._context = self._browser.new_context(
            viewport={"width": self.viewport[0], "height": self.viewport[1]},
            locale="en-US",
        )
        self.page = self._context.new_page()
        self.page.set_default_timeout(self.default_timeout_ms)
        self.page.on("console", self._on_console)
        self.page.on("pageerror", lambda err: self.console_errors.append(f"pageerror: {err}"))
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.close()

    def close(self) -> None:
        with contextlib.suppress(Exception):
            if self._context:
                self._context.close()
        with contextlib.suppress(Exception):
            if self._browser:
                self._browser.close()
        with contextlib.suppress(Exception):
            if self._pw:
                self._pw.stop()
        self._pw = self._browser = self._context = self.page = None

    def _on_console(self, msg: ConsoleMessage) -> None:
        if msg.type in ("error", "warning"):
            self.console_errors.append(f"{msg.type}: {msg.text}")

    # ---- action wrapper -----------------------------------------------------

    def _act(self, label: str, fn):
        try:
            result = fn()
            self._consecutive_failures = 0
            return result
        except (_PlaywrightError, _PlaywrightTimeoutError, OSError, ValueError, RuntimeError, AssertionError) as e:
            self._consecutive_failures += 1
            if self._consecutive_failures >= 3:
                raise HarnessDown(
                    f"3× consecutive harness failures. Last: {label} → {e}"
                ) from e
            raise

    # ---- API ----------------------------------------------------------------

    def set_viewport(self, preset_or_size) -> None:
        if isinstance(preset_or_size, str):
            preset_or_size = VIEWPORT_PRESETS[preset_or_size]
        w, h = preset_or_size
        self.viewport = (w, h)
        assert self.page is not None
        self._act("set_viewport", lambda: self.page.set_viewport_size({"width": w, "height": h}))

    def goto(self, path_or_url: str) -> None:
        assert self.page is not None
        url = path_or_url if path_or_url.startswith("http") else self.base_url + (path_or_url if path_or_url.startswith("/") else "/" + path_or_url)
        self._act("goto:" + url, lambda: self.page.goto(url, wait_until="domcontentloaded"))

    def wait_load(self, extra_wait_ms: int = 400) -> None:
        """Wait for `load` event, then a fixed extra_wait_ms. Do NOT use
        `networkidle` — play.html polls every 6s so networkidle never fires."""
        assert self.page is not None
        self._act("wait_load", lambda: self.page.wait_for_load_state("load"))
        if extra_wait_ms > 0:
            self.page.wait_for_timeout(extra_wait_ms)

    def click_selector(self, selector: str, *, timeout_ms: Optional[int] = None) -> None:
        assert self.page is not None
        t = timeout_ms or self.default_timeout_ms
        self._act(f"click_selector:{selector}", lambda: self.page.click(selector, timeout=t))

    def click_text(self, text: str, *, timeout_ms: Optional[int] = None) -> None:
        assert self.page is not None
        t = timeout_ms or self.default_timeout_ms
        # Use exact-text button match — good enough for the AURION HUD's short labels.
        loc = self.page.get_by_role("button", name=text)
        self._act(f"click_text:{text}", lambda: loc.first.click(timeout=t))

    def drag(self, from_xy: Tuple[int, int], to_xy: Tuple[int, int]) -> None:
        assert self.page is not None
        def do():
            self.page.mouse.move(from_xy[0], from_xy[1])
            self.page.mouse.down()
            self.page.mouse.move(to_xy[0], to_xy[1], steps=8)
            self.page.mouse.up()
        self._act(f"drag:{from_xy}→{to_xy}", do)

    def press(self, key: str) -> None:
        assert self.page is not None
        self._act(f"press:{key}", lambda: self.page.keyboard.press(key))

    def eval(self, js: str) -> Any:
        assert self.page is not None
        return self._act(f"eval:{js[:60]}", lambda: self.page.evaluate(js))

    def screenshot(self, tag: str, *, full_page: bool = False, clip: Optional[Dict[str, int]] = None) -> Path:
        """tag becomes `<tag>_<viewport-name>.png`. viewport-name is inferred from
        current viewport size (desktop/mobile/tablet or WxH)."""
        assert self.page is not None
        vp_name = self._viewport_name()
        path = self.out_dir / f"{tag}_{vp_name}.png"
        kwargs: Dict[str, Any] = {"path": str(path)}
        if full_page:
            kwargs["full_page"] = True
        if clip:
            kwargs["clip"] = clip
        self._act(f"screenshot:{path.name}", lambda: self.page.screenshot(**kwargs))
        return path

    def _viewport_name(self) -> str:
        for name, (w, h) in VIEWPORT_PRESETS.items():
            if (w, h) == self.viewport:
                return name
        return f"{self.viewport[0]}x{self.viewport[1]}"

    # ---- HTTP helpers (bypass browser for pre/post state) -------------------

    def api_get_json(self, path: str) -> Any:
        assert self.page is not None
        url = self.base_url + (path if path.startswith("/") else "/" + path)
        return self.page.request.get(url).json()

    def api_post_json(self, path: str, data: Optional[Dict[str, Any]] = None) -> Any:
        assert self.page is not None
        url = self.base_url + (path if path.startswith("/") else "/" + path)
        # sort_keys=True satisfies the ops JSON determinism guard; POST body
        # order shouldn't affect the API but harmonizes with repo convention.
        body = json.dumps(data or {}, sort_keys=True, ensure_ascii=False)
        return self.page.request.post(url, data=body, headers={"Content-Type": "application/json"}).json()


# =============================================================================
# Smoke test — run standalone to verify harness works end-to-end
# =============================================================================


def _smoke() -> int:
    """Boot preview stack (if not already up) → load play.html → HUD screenshot
    → assert file >10 kB → PASS/FAIL. Exit 0 on PASS."""
    from urllib.request import urlopen
    from urllib.error import URLError

    def _health() -> bool:
        try:
            with urlopen("http://127.0.0.1:8099/api/health", timeout=2) as r:
                return r.status == 200
        except URLError:
            return False

    started_here: Optional[subprocess.Popen] = None
    if not _health():
        print("[smoke] preview not up — starting via serve_and_smoke_v1...")
        # Mirror _preview_launch.py (the Claude Preview 'aurion' server): serve the
        # single-origin stack locally on :8099 with a loopback --base (the module's
        # --base is required and doubles as the shared-origin CORS allowlist entry).
        started_here = subprocess.Popen(
            [
                sys.executable, "-m", "tools.serve_and_smoke_v1",
                "--serve-port", "8099",
                "--base", "http://127.0.0.1:8099",
                "--ticker", "--ticker-interval", "3",
                "--hold",
            ],
            cwd=str(ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(30):
            time.sleep(1)
            if _health():
                break
        else:
            print("[smoke] FAIL — preview never came up on :8099")
            if started_here:
                started_here.terminate()
            return 1

    try:
        with UIEvidence(slice="_smoke", headless=True) as ev:
            ev.goto("/play.html")
            ev.wait_load(extra_wait_ms=1200)  # let SVG map render
            path = ev.screenshot("hud", clip={"x": 0, "y": 0, "width": 1280, "height": 60})
            size = path.stat().st_size
            print(f"[smoke] HUD screenshot: {path} ({size} bytes)")
            if size < 10_000:
                print(f"[smoke] FAIL — screenshot suspiciously small ({size} < 10240)")
                return 1
            errs = ev.console_errors
            if errs:
                print(f"[smoke] console-warnings: {len(errs)}")
                for e in errs[:5]:
                    print(f"  - {e[:200]}")
            print("[smoke] PASS")
            return 0
    finally:
        if started_here:
            print("[smoke] stopping preview started by this run")
            started_here.terminate()
            with contextlib.suppress(Exception):
                started_here.wait(timeout=5)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true", help="run the smoke test and exit")
    args = ap.parse_args()
    if args.smoke:
        sys.exit(_smoke())
    ap.print_help()
    sys.exit(0)
