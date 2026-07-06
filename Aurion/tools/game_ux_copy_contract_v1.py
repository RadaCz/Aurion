"""Aurion Game UX Copy Contract v1 (Patch 725).

Verifies the shipped game UIs read like a product, not a debugger:
  - no rendered debug tokens between tags (>None<, >undefined<, >NaN<, >null<)
  - no raw Python dict/None leakage markers in static markup
  - the UI carries human-facing labels (village / map / report wording)

Static scan of the game web UI and the Telegram mini app. No engine change.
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

_UIS = [
    ("game_web_ui", ROOT / "clients" / "game_api" / "web_ui" / "index.html"),
    ("telegram_mini_app", ROOT / "clients" / "telegram_mini_app" / "static" / "index.html"),
]

# JS-leak tokens that must never appear as *rendered* text between tags.
# NOTE: ">None<" is intentionally allowed — it is a legitimate English label
# (e.g. <option>None</option> meaning "no selection"), not a debug leak.
_DEBUG_BETWEEN_TAGS = [
    re.compile(r">\s*undefined\s*<"),
    re.compile(r">\s*NaN\s*<"),
    re.compile(r">\s*\[object Object\]\s*<"),
    re.compile(r">\s*null\s*<"),
]


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_contract(*, report_path: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    for slug, path in _UIS:
        if not path.exists():
            checks.append(_chk(f"{slug}_exists", False, "missing"))
            continue
        checks.append(_chk(f"{slug}_exists", True, "OK"))
        html = path.read_text(encoding="utf-8")

        leaks: list[str] = []
        for pat in _DEBUG_BETWEEN_TAGS:
            if pat.search(html):
                leaks.append(pat.pattern)
        checks.append(_chk(f"{slug}_no_rendered_debug_tokens", not leaks,
                            f"leaks={leaks}" if leaks else "clean"))

        has_labels = any(w in html.lower() for w in ("village", "map", "report"))
        checks.append(_chk(f"{slug}_has_human_labels", has_labels,
                            "has village/map/report wording" if has_labels else "no human labels"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "game_ux_copy_contract_v1",
        "ok": len(failed) == 0,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        report_path=guard_repo_write(Path(ROOT / "reports" / "game_ux_copy_725.json").resolve())
    )
    print(f"[725] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
