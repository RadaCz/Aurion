"""Browser-driven UI smoke (Playwright + system Chromium/Chrome).

Goal
----
Catch *runtime* UI breakage that static HTML/JS contract tests cannot:
  - console errors / unhandled promise rejections
  - missing globals that only surface on click
  - basic tab navigation regressions

This tool is OPS-only and must not affect deterministic truth.

Design constraints
------------------
- Deterministic: no randomness.
- No network access beyond localhost.
- Uses a system browser executable instead of Playwright-downloaded browsers.
  (Playwright may be installed without bundled browsers.)
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional

import json


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _find_browser_exe() -> str:
    # Highest priority: explicit env override.
    override = str(os.environ.get("AURION_BROWSER_EXE", "")).strip()
    if override:
        p = Path(override)
        if p.exists():
            return str(p)
        raise SystemExit(f"AURION_BROWSER_EXE does not exist: {override}")

    if sys.platform.startswith("win"):
        candidates: List[Path] = []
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

        raise SystemExit(
            "No browser executable found. Install Chrome/Edge or set AURION_BROWSER_EXE."
        )

    # Linux/macOS: prefer chromium on PATH.
    for cand in ("/usr/bin/chromium", "/usr/bin/google-chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        p = Path(cand)
        if p.exists():
            return str(p)

    raise SystemExit("No browser executable found. Set AURION_BROWSER_EXE.")


def _wait_health(url: str, timeout_sec: float) -> None:
    import urllib.request
    import urllib.error

    deadline = time.monotonic() + float(timeout_sec)
    last_err: Optional[str] = None
    sleeper = threading.Event()
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if int(getattr(r, "status", 0) or 0) == 200:
                    return
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            last_err = f"{type(e).__name__}: {e}"
        sleeper.wait(0.2)
    raise SystemExit(f"UI smoke: health endpoint not ready: {url}. last_error={last_err}")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Aurion UI browser smoke (Playwright)")
    ap.add_argument("--mode", choices=["offline", "live"], default="offline")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8098)
    ap.add_argument("--timeout-sec", type=float, default=20.0)
    ap.add_argument("--tick-sec", type=float, default=9999.0, help="Slow ticker to reduce nondeterministic movement during smoke")
    ap.add_argument("--dry-run", action="store_true", help="Only validate prerequisites (no server/browser)")
    args = ap.parse_args(argv)

    browser_exe = _find_browser_exe()
    if args.dry_run:
        print(json.dumps({"ok": True, "browser_exe": browser_exe}, sort_keys=True, ensure_ascii=False))
        return 0

    # Playwright is an optional dependency for OPS-only browser smoke.
    # Dry-run must succeed without it (to validate browser discovery on CI/user machines).
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
        from playwright.sync_api import Error as PlaywrightError  # type: ignore
    except ModuleNotFoundError as e:
        raise SystemExit(
            "Playwright is not installed. Install it (pip install playwright) or run with --dry-run."
        ) from e

    repo = _repo_root()
    p: Optional[subprocess.Popen[str]] = None
    try:
        if args.mode == "live":
            env = os.environ.copy()
            # Ensure data dir is outside repo.
            env.setdefault("AURION_DATA_DIR", str((Path("/tmp") / "aurion_ui_smoke_data").resolve()))
            # Start play stack.
            p = subprocess.Popen(
                [
                    sys.executable,
                    str(repo / "play.py"),
                    "--host",
                    str(args.host),
                    "--port",
                    str(int(args.port)),
                    "--tick-sec",
                    str(float(args.tick_sec)),
                ],
                cwd=str(repo),
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            _wait_health(f"http://{args.host}:{int(args.port)}/api/health", float(args.timeout_sec))

        console_errors: List[str] = []
        page_errors: List[str] = []

        with sync_playwright() as pw:
            b = pw.chromium.launch(
                headless=True,
                executable_path=browser_exe,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            page = b.new_page()

            def _on_console(msg) -> None:  # type: ignore[no-untyped-def]
                if msg.type == "error":
                    console_errors.append(msg.text)

            def _on_page_error(err) -> None:  # type: ignore[no-untyped-def]
                page_errors.append(str(err))

            page.on("console", _on_console)
            page.on("pageerror", _on_page_error)

            if args.mode == "live":
                page.goto(
                    f"http://{args.host}:{int(args.port)}/",
                    wait_until="domcontentloaded",
                    timeout=int(float(args.timeout_sec) * 1000),
                )
            else:
                # Offline mode: load the HTML directly and stub fetch to avoid noisy network errors.
                html = (repo / "clients" / "telegram_mini_app" / "static" / "index.html").read_text(encoding="utf-8")
                page.add_init_script(
                    """
                    (() => {
                      const okJson = async () => ({ ok: true });
                      const resp = async () => new Response('{}', {status: 200, headers: {'Content-Type':'application/json'}});
                      window.fetch = async () => resp();
                      window.__AURION_UI_SMOKE__ = true;
                    })();
                    """
                )
                page.set_content(html, wait_until="domcontentloaded")

            # Click core tabs once; this is where most JS glue errors surface.
            for tab_id in ("#tab_map", "#tab_village", "#tab_reports", "#tab_more", "#tab_inbox"):
                try:
                    page.click(tab_id, timeout=3000)
                except PlaywrightError as e:
                    console_errors.append(f"click_failed {tab_id}: {type(e).__name__}: {e}")

            # Live mode: run a minimal deterministic "human" flow via in-page helpers.
            # This intentionally uses page.evaluate() to avoid brittle CSS selectors.
            if args.mode == "live":
                try:
                    page.wait_for_function("typeof devSeedDemo === 'function'", timeout=8000)
                    page.evaluate("devSeedDemo(true)")
                except PlaywrightError as e:
                    console_errors.append(f"devSeedDemo_failed: {type(e).__name__}: {e}")

                # Reports -> open latest -> load replay (if present).
                try:
                    page.click("#tab_reports", timeout=3000)
                    page.wait_for_function("typeof loadReports === 'function'", timeout=8000)
                    page.evaluate("loadReports()")
                    page.wait_for_timeout(400)
                    # If we have a report loaded, attempt replay.
                    page.wait_for_function("typeof replayFromLoadedReport === 'function'", timeout=8000)
                    page.evaluate("replayFromLoadedReport()")
                except PlaywrightError as e:
                    console_errors.append(f"reports_replay_flow_failed: {type(e).__name__}: {e}")

            # Give pending microtasks a moment.
            page.wait_for_timeout(400)
            b.close()

        if page_errors or console_errors:
            # Print deterministic payload.
            print(json.dumps({"ok": False, "page_errors": page_errors, "console_errors": console_errors}, sort_keys=True, ensure_ascii=False))
            return 2

        print(json.dumps({"ok": True}, sort_keys=True, ensure_ascii=False))
        return 0
    finally:
        if p is not None:
            try:
                p.terminate()
            except (OSError, RuntimeError):
                pass


if __name__ == "__main__":
    raise SystemExit(main())
