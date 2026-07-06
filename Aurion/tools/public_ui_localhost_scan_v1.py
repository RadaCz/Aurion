"""Public UI localhost scan (Online Operating Baseline, BLOK D).

Public-facing UI must never hardcode a local host. Online, a browser that hits
``http://127.0.0.1:8080`` reaches the *user's own* machine, not the server. So
runtime UI code must use same-origin / relative paths (and, for Studio, the
``/studio`` prefix) instead of localhost.

Allowed:
  - comment lines (``//`` not inside ``://``, ``<!-- -->``, ``/* */``, ``*`` JSDoc)
  - any line tagged ``LOCAL_DEV_ONLY``
  - developer docs / READMEs (not scanned here)

Enforced surface: all public UI (portal, studio UI, game web UI, telegram mini
app). Server code (clients/*/*.py) is NOT public UI and is out of scope.
Verdict: PUBLIC_UI_NO_LOCALHOST_PASS / _FAIL.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

FORBIDDEN = ("127.0.0.1", "localhost")
ENFORCED_ROOTS = (
    "aurion_web",
    "studio/ui",
    "clients/game_api/web_ui",
    "clients/telegram_mini_app/static",
)
SCAN_SUFFIXES = (".html", ".js")


def _js_line_comment_idx(line: str) -> int:
    """Index of a real ``//`` line comment (ignoring ``://`` in URLs), else -1."""
    j = 0
    while j < len(line) - 1:
        if line[j] == "/" and line[j + 1] == "/":
            if j == 0 or line[j - 1] != ":":
                return j
        j += 1
    return -1


def _is_allowed(line: str, token_idx: int) -> bool:
    if "LOCAL_DEV_ONLY" in line:
        return True
    stripped = line.lstrip()
    if stripped.startswith(("*", "<!--", "#")):
        return True
    before = line[:token_idx]
    if "<!--" in before or "/*" in before:
        return True
    ci = _js_line_comment_idx(line)
    if 0 <= ci < token_idx:
        return True
    return False


def scan_root(base: Path) -> list[str]:
    offenders: list[str] = []
    if not base.exists():
        return offenders
    for p in sorted(base.rglob("*"), key=lambda x: x.as_posix()):
        if not p.is_file() or p.suffix not in SCAN_SUFFIXES:
            continue
        text = p.read_text(encoding="utf-8", errors="strict")
        for i, line in enumerate(text.splitlines(), start=1):
            for tok in FORBIDDEN:
                idx = line.find(tok)
                if idx >= 0 and not _is_allowed(line, idx):
                    offenders.append(f"{p.relative_to(ROOT).as_posix()}:{i}: {tok}")
                    break
    return offenders


def run_scan(*, roots: tuple[str, ...] = ENFORCED_ROOTS,
             report_path: Optional[Path] = None) -> dict[str, Any]:
    offenders: list[str] = []
    for rel in roots:
        offenders.extend(scan_root(ROOT / rel))
    offenders.sort()
    doc: dict[str, Any] = {
        "schema": "public_ui_localhost_scan_v1",
        "ok": len(offenders) == 0,
        "verdict": "PUBLIC_UI_NO_LOCALHOST_PASS" if not offenders else "PUBLIC_UI_NO_LOCALHOST_FAIL",
        "enforced_roots": list(roots),
        "offenders": offenders,
    }
    if report_path is not None:
        safe = guard_repo_write(Path(report_path))
        safe.parent.mkdir(parents=True, exist_ok=True)
        safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    print(doc["verdict"], flush=True)
    for o in offenders:
        print(f"  {o}", flush=True)
    return doc


if __name__ == "__main__":
    out = run_scan(report_path=ROOT / "reports" / "public_ui_localhost_scan.json")
    raise SystemExit(0 if out["ok"] else 1)
