"""UI runtime smoke (no browser, deterministic).

This is a cheap guard that catches the most common "Open Beta embarrassment" class:
- invalid HTML tail content (JS after </html>)
- missing ui_actions.js include
- missing `window.UI` facade

It does not execute the UI in a real browser. That is a separate, heavier gate.

Exit codes:
 0 = PASS
 2 = FAIL (contract)
 3 = FAIL (execution)
"""

from __future__ import annotations

import argparse
from pathlib import Path


def _fail(msg: str) -> int:
    print(f"FAIL {msg}")
    return 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.ui_runtime_smoke")
    ap.add_argument("--root", default="clients/telegram_mini_app/static")
    args = ap.parse_args(argv)

    repo = Path(__file__).resolve().parents[1]
    root = (repo / str(args.root)).resolve()
    idx = root / "index.html"
    actions = root / "ui_actions.js"
    if not idx.exists():
        return _fail(f"missing index.html: {idx}")
    if not actions.exists():
        return _fail(f"missing ui_actions.js: {actions}")

    html = idx.read_text(encoding="utf-8")
    lower = html.lower()
    if "</html>" in lower:
        tail = lower.split("</html>", 1)[1]
        if tail.strip():
            return _fail("index.html has non-whitespace content after </html>")

    if "ui_actions.js" not in html:
        return _fail("index.html does not include ui_actions.js")

    js = actions.read_text(encoding="utf-8")
    if "window.UI" not in js and "window.UI=" not in js:
        return _fail("ui_actions.js does not define window.UI facade")

    print("OK", {"index": str(idx), "ui_actions": str(actions)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
