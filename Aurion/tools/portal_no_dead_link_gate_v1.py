"""Aurion Portal No-Dead-Link Gate v1 (Patch 755).

Scans the portal HTML pages for internal links and verifies each target exists
on disk. Catches a real failure mode: a portal that points a human at a page or
report that isn't there.

Scope: aurion_web/*.html and aurion_web/status/*.html. Checks:
  - root-absolute links to repo files (e.g. /reports/x.md, /FRIEND_TESTER_GUIDE.md)
  - relative links to sibling pages (e.g. ./proofs.html, ../index.html)
External links (http/https), in-page anchors (#...), data: URIs, and live API
routes (/api/..., /game/, /studio/) are out of scope (runtime, not files).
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

_WEB = ROOT / "aurion_web"
_HREF_RE = re.compile(r'href="([^"]+)"')

# Runtime routes served by apps, not files on disk — skip.
_RUNTIME_PREFIXES = ("/api/", "/game", "/studio", "/status/", "/pvp", "/pve",
                     "/dao", "/governance", "/principles", "/examples")
_SKIP_EXACT = {"/", "/style.css", "/favicon.ico"}


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _is_checkable(href: str) -> bool:
    if not href or href.startswith(("http://", "https://", "#", "data:", "mailto:", "javascript:")):
        return False
    if href in _SKIP_EXACT:
        return False
    if any(href.startswith(pfx) for pfx in _RUNTIME_PREFIXES):
        return False
    return True


def _resolve(page: Path, href: str) -> Path:
    clean = href.split("?", 1)[0].split("#", 1)[0]
    if clean.startswith("/"):
        rel = clean.lstrip("/")
        # Root-absolute links are served from the repo root (e.g. /reports/*) OR from
        # aurion_web (portal pages served at "/", e.g. /play.html, /index.html).
        cand_root = ROOT / rel
        return cand_root if cand_root.exists() else (_WEB / rel)
    return (page.parent / clean)


def run_gate(*, report_path: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    dead: list[str] = []
    checked = 0

    pages = sorted(_WEB.glob("*.html")) + sorted((_WEB / "status").glob("*.html"))
    for page in pages:
        html = page.read_text(encoding="utf-8")
        for href in _HREF_RE.findall(html):
            if not _is_checkable(href):
                continue
            checked += 1
            target = _resolve(page, href)
            if not target.exists():
                dead.append(f"{page.relative_to(ROOT).as_posix()} -> {href}")

    checks.append(_chk("portal_pages_found", len(pages) >= 1, f"{len(pages)} pages"))
    checks.append(_chk("no_dead_internal_links", not dead,
                       f"checked={checked} dead={dead[:10]}" if dead else f"checked={checked} all resolve"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "portal_no_dead_link_gate_v1",
        "ok": len(failed) == 0,
        "pages": len(pages),
        "links_checked": checked,
        "dead_links": dead,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_gate(
        report_path=guard_repo_write(Path(ROOT / "reports" / "portal_no_dead_link_755.json").resolve())
    )
    print(f"[755] ok={doc['ok']} dead={doc['dead_links']}")
    sys.exit(0 if doc["ok"] else 1)
