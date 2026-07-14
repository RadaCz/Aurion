"""HTML data-i18n coverage guard (2026-07-14 arch guard).

Every `data-i18n="key"` attribute in a player-facing HTML file must have
a matching key in both `aurion_web/i18n/en.js` and `aurion_web/i18n/cs.js`
so no player ever sees the raw key string in the DOM.

A missing key today would render `<span>portal.foo</span>` for the player
(the i18n hydration in `js/i18n.js` falls back to the key string when the
translation is absent). This test prevents that at commit time instead of
at browser-load time.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

# Player-facing HTML files. Legacy web_ui + Telegram-mini-app twins are
# excluded per CLAUDE.md ("Building in the wrong UI" — maintenance-only).
PAGES = [
    WEB / "play.html",
    WEB / "onboard.html",
    WEB / "index.html",
]


def _load_keys(path: Path) -> set[str]:
    src = path.read_text(encoding="utf-8")
    return set(re.findall(r'"([a-z][a-zA-Z0-9_.]+)"\s*:', src))


def _load_html_data_i18n(path: Path) -> set[str]:
    src = path.read_text(encoding="utf-8")
    return set(re.findall(r'data-i18n="([a-z][a-zA-Z0-9_.]+)"', src))


def test_every_data_i18n_has_en_key_v1() -> None:
    en = _load_keys(WEB / "i18n" / "en.js")
    missing: list[str] = []
    for page in PAGES:
        if not page.exists():
            continue
        for key in sorted(_load_html_data_i18n(page)):
            if key not in en:
                missing.append(f"{page.name}: {key}")
    assert not missing, (
        "HTML data-i18n references without an EN i18n key — player would see the raw key string:\n  "
        + "\n  ".join(missing)
    )


def test_every_data_i18n_has_cs_key_v1() -> None:
    cs = _load_keys(WEB / "i18n" / "cs.js")
    missing: list[str] = []
    for page in PAGES:
        if not page.exists():
            continue
        for key in sorted(_load_html_data_i18n(page)):
            if key not in cs:
                missing.append(f"{page.name}: {key}")
    assert not missing, (
        "HTML data-i18n references without a CS mirror i18n key — CS player would see the raw key string:\n  "
        + "\n  ".join(missing)
    )


def test_pages_actually_use_i18n_v1() -> None:
    """Sanity — the guard is only meaningful if pages actually carry
    data-i18n attributes. Regression check against a "player-facing HTML
    silently switched to hard-coded strings" mistake."""
    total = 0
    for page in PAGES:
        if not page.exists():
            continue
        total += len(_load_html_data_i18n(page))
    assert total >= 15, (
        f"Only {total} data-i18n attributes across player HTML — "
        "did a page drop i18n hydration by accident?"
    )
