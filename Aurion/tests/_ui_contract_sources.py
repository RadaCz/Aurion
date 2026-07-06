from __future__ import annotations

from pathlib import Path
import re


def read_ui_sources(repo_root: Path) -> tuple[str, str]:
    """Return (html, combined_source).

    combined_source includes:
    - index.html
    - inline <script> contents
    - local <script src="..."> file contents (relative to index.html)

    This makes UI contracts resilient to moving JS out of index.html.
    """
    html_path = repo_root / "clients" / "telegram_mini_app" / "static" / "index.html"
    html = html_path.read_text(encoding="utf-8")
    parts: list[str] = [html]

    # Inline scripts
    for m in re.finditer(r"<script>(.*?)</script>", html, flags=re.S | re.I):
        parts.append(m.group(1))

    # External scripts (local)
    for m in re.finditer(r"<script\s+[^>]*src=\"([^\"]+)\"[^>]*></script>", html, flags=re.I):
        src = m.group(1)
        if src.startswith("http"):
            continue
        p = (html_path.parent / src).resolve()
        if p.exists():
            parts.append(p.read_text(encoding="utf-8"))

    return html, "\n\n".join(parts)
