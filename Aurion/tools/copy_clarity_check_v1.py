"""Aurion Copy Clarity Check v1 (Patch 653).

Static analysis of user-facing HTML files:
- no broken encoding markers (mojibake)
- has action buttons / links
- has human-readable text (not just code)
- pages are non-empty

Checks pages: portal, game UI, studio products, TG mini app.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_PAGES = [
    ("portal_index",    ROOT / "aurion_web" / "index.html"),
    ("game_ui_index",   ROOT / "clients" / "game_api" / "web_ui" / "index.html"),
    ("studio_products", ROOT / "studio" / "ui" / "products.html"),
    ("tg_mini_app",     ROOT / "clients" / "telegram_mini_app" / "static" / "index.html"),
]

_MOJIBAKE_PATTERNS = [r"\?{2,}", r"â€™", r"â€œ", r"â€", r"Ã©", r"Ã "]
_MIN_SIZE = 500  # bytes
_ACTION_PATTERNS = [r'<a\s', r'<button', r'href=', r'onclick=']
_HUMAN_TEXT_MIN = 80  # chars of visible text (strip tags)


def _strip_tags(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html)


def _check_page(slug: str, path: Path) -> dict[str, Any]:
    issues: list[str] = []
    if not path.exists():
        return {"slug": slug, "ok": False, "issues": [f"file not found: {path}"]}

    raw = path.read_text(encoding="utf-8", errors="replace")

    if len(raw) < _MIN_SIZE:
        issues.append(f"file too small ({len(raw)} bytes < {_MIN_SIZE})")

    for pat in _MOJIBAKE_PATTERNS:
        if re.search(pat, raw):
            issues.append(f"possible mojibake: {pat}")

    has_action = any(re.search(pat, raw, re.I) for pat in _ACTION_PATTERNS)
    if not has_action:
        issues.append("no action elements (a/button/href/onclick)")

    visible = _strip_tags(raw)
    visible_words = " ".join(visible.split())
    if len(visible_words) < _HUMAN_TEXT_MIN:
        issues.append(f"very little visible text ({len(visible_words)} chars)")

    return {
        "slug": slug,
        "ok": len(issues) == 0,
        "issues": issues,
        "file_size": len(raw),
        "visible_text_len": len(visible_words),
    }


def run_check(*, report_path: Path) -> dict[str, Any]:
    results = [_check_page(slug, path) for slug, path in _PAGES]
    all_ok = all(r["ok"] for r in results)
    failed = [r["slug"] for r in results if not r["ok"]]

    doc: dict[str, Any] = {
        "schema": "copy_clarity_check_v1",
        "ok": all_ok,
        "failed": failed,
        "results": results,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    for r in results:
        status = "OK" if r["ok"] else f"FAIL({r['issues']})"
        print(f"  [{r['slug']}] {status}", flush=True)

    return doc


if __name__ == "__main__":
    doc = run_check(
        report_path=guard_repo_write(
            Path(ROOT / "reports" / "copy_clarity_653.json").resolve()
        )
    )
    print("ok=" + str(doc["ok"]), "failed=" + str(doc["failed"]))
    sys.exit(0 if doc["ok"] else 1)
